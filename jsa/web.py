"""The web app's engine: the same scorer, run in the visitor's browser by Pyodide.

The page is static. Its worker fetches the packed ESCO files and the night's feed from the
site's own address, writes them into Pyodide's in-memory file system, and calls `Engine`.
The CV arrives as the bytes of the file the person picked and is read in memory: nothing in
this module opens a connection or writes a file, so what a CV says stays in the tab that
read it.

Every method takes and returns plain values (str, int, float, bool, list, dict), so the
worker passes them through Pyodide's converters with no glue of its own. The same methods
run under CPython, which is how the tests drive them.

    engine = Engine(esco_dir, feed_dir)
    engine.read_cv(data, "cv.pdf")            # what was read, for the person to check
    engine.configure(settings)                # countries, languages, years, occupations
    engine.load_feed(engine.shards(available))  # the shards the worker fetched
    while not engine.score(500)["done"]: ...  # in steps, so the page can show progress
    engine.results()                          # one compact row per posting worth a look, best first
    engine.detail(job_id)                     # the posting and why it scored so

The worker reaches these through `dispatch`, which takes a method's name, its arguments as JSON and,
for `read_cv`, the file's bytes, and answers JSON: only the methods named in CALLS can be called.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from . import stack, tailor
from .bridge import Bridge
from .cvimport import UnreadableCV, parse, read_bytes, skill_name, to_profile
from .esco import FOREIGN, Esco, Nearness, search_languages, suggest, title_key, track_for
from .feed import read_json_gz
from .feedback import POINTS, VALUES, Feedback
from .gaps import Gaps, Requirements, speaks
from .letter_words import spoken, town
from .interview import prepare
from .letters import letter_docx, opening, outline, sentences
from .models import Job, Score, canonical
from .score import (CEFR, LANGUAGES, REVIEW_AT, SCORER_VERSION, YEARS_REVIEW_AT, Reading, Sift, could_reach, detect_seniority,
                    job_title, languages_asked, names_the_job, score_all)
from .sources.ats import EUROPE
from .towns import AROUND_KM, Placed, Towns, together
from .words import WordIndex
from .worth import prices, usual, usual_abroad, worth

ENGINE_VERSION = 1
SUGGESTIONS = 6             # occupations offered after reading a CV
MAX_OCCUPATIONS = 4         # occupations searched at once: each is a track the scorer reads every posting with
NEAR_FILES = 120            # text files fetched for the jobs next to the ones searched, about 5 MB, or one in
NEAR_SHARE = 12             # NEAR_SHARE of all the files when that is more: the feed gains texts every night
UI_LANGUAGES = ("it", "en", "de", "fr", "es", "pl")


def base_profile() -> dict[str, Any]:
    """A profile with nothing in it but the defaults the scorer needs."""
    return {
        "identity": {},
        "years_experience": 0,
        "summaries": {"cv": ""},
        "skill_groups": {"cv": {"label": "Skills", "items": []}},
        "experience": [],
        "education": [],
        "languages": [],
        "certifications": [],
        "preferences": {
            "target_titles": [],
            "locations_preferred": [],
            "countries_allowed": [],
            "countries_blocked": [],
            "relocation": True,
            "remote_ok": True,
            "seniority_target": ["junior", "mid"],
            "seniority_reject": [],
            "language_gates": [],
            "hard_reject_keywords": [],
            "soft_reject_keywords": [],
        },
    }


def seniority_for(years: int | None) -> list[str]:
    """The levels a person with these years of experience is read against. "mid" stays in them for good: it is also what
    a title that names no level is read as, and a cook's or a nurse's never does. Of who never said how many years they
    have, only training and running the place are less likely."""
    if years is None:
        return ["junior", "mid", "senior"]
    if years < 2:
        return ["intern", "junior"]
    if years < 5:
        return ["junior", "mid"]
    if years < 10:
        return ["mid", "senior"]
    return ["mid", "senior", "head"]


def _years_asked(level: dict[str, Any]) -> list[int | None] | None:
    """[asked, the person's], when a posting asks for more years of experience than they have, or never told."""
    asked, have = level.get("years_required", 0), level.get("years_profile", 0)
    return [asked, have] if asked > (YEARS_REVIEW_AT - 1 if have is None else have) else None


def _languages_named(job: Job) -> list[dict[str, Any]]:
    """The languages a posting asks for, whoever reads it, each with its level: two codes together when either will do."""
    found: dict[tuple[str, ...], str] = {}
    for codes, level, either, if_nothing_else in languages_asked(job):
        for some in ([tuple(dict.fromkeys(codes))] if either else [(code,) for code in codes]):
            said = {code for named in found for code in named}
            if (some not in found and not (if_nothing_else and said & set(some))) or (
                    some in found and not if_nothing_else and CEFR.index(level) > CEFR.index(found[some])):
                found[some] = level
    return [{"codes": list(codes), "level": level} for codes, level in found.items()]


def _city(location: str) -> str:
    """The first part of "München, Deutschland" or "Milano · Italia"."""
    return re.split(r"\s*[,·|/(]\s*", location.strip(), maxsplit=1)[0].strip()


def _countries(settings: dict[str, Any]) -> list[str]:
    return [str(c) for c in settings.get("countries") or [] if re.fullmatch(r"[A-Z]{2}", str(c))]


def _languages(entries: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        code = str(entry.get("code", "")).lower()
        level = str(entry.get("level", ""))
        if re.fullmatch(r"[a-z]{2}", code) and code not in {e["code"] for e in out}:
            out.append({"code": code, "name": str(entry.get("name", "")) or code,
                        "level": level if level in CEFR else "B2"})
    return out


MAX_SKILLS = 20


def _skills(items: Any) -> list[str]:
    """Skills as keywords to look for: short phrases, at most MAX_SKILLS, no duplicates."""
    out: list[str] = []
    for item in items or []:
        text = skill_name(re.sub(r"\s+", " ", str(item)))
        if 2 <= len(text) <= 40 and len(text.split()) <= 4 and text.lower() not in {o.lower() for o in out}:
            out.append(text)
    return out[:MAX_SKILLS]


def _names(posting: dict[str, Any]) -> str | None:
    """The occupations the feed says a title names (`Esco.names_in`); None in a feed that does not say."""
    names = posting.get("names")
    return names if isinstance(names, str) else None


def _text_apart(posting: dict[str, Any]) -> bool:
    """Whether the posting's text is in a numbered file still to be read."""
    return type(posting.get("text_in")) is int and posting["text_in"] >= 0 and not posting.get("description")


def _job(posting: dict[str, Any]) -> Job:
    job = Job(source=str(posting.get("source", "")), company=str(posting.get("company", "")),
              title=str(posting.get("title", "")), url=str(posting.get("url", "")),
              location=str(posting.get("location", "")), country=str(posting.get("country", "")),
              remote=str(posting.get("remote", "unknown")), posted_at=str(posting.get("posted_at", "")),
              id=str(posting.get("id", "")), first_seen=str(posting.get("first_seen", "")),
              last_seen=str(posting.get("verified", "")))
    # The feed holds text already: __post_init__ would read any "<...>" in it as a tag.
    job.description = str(posting.get("description", ""))
    return job


_Stamp = tuple[int, int]
_TextFile = tuple[_Stamp, dict[str, Any]]


def _stamp(path: Path) -> _Stamp | None:
    """Which writing of a file this is; None when it is not there."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


@dataclass(frozen=True, slots=True)
class _Shard:
    """A feed file as read: which writing of it, when the feed was made, its postings."""
    stamp: _Stamp
    generated: str
    jobs: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class _Plan:
    """How a search goes through the postings."""
    sift: Sift
    named: set[str]              # those whose title names an occupation searched
    order: list[str]             # the named first, the newest before
    within: set[str] | None      # of the others, those whose words could bring them into the list; None: any of them


class Engine:
    def __init__(self, esco_dir: str | Path, feed_dir: str | Path, today: str | None = None):
        self.esco_dir = Path(esco_dir)
        self.feed_dir = Path(feed_dir)
        self.today = today or date.today().isoformat()
        self.esco: Esco | None = None
        self.bridge: Bridge | None = None
        self.esco_languages: tuple[str, ...] = ()
        self.ui = "en"
        self.profile = base_profile()     # what the scorer reads: made from the settings
        self.cv = base_profile()          # what the CV said: in memory, for the occupations and the letters
        self.sender: dict[str, str] = {}  # who signs a letter: name and contacts, in memory, asked for by letters alone
        self.occupations: list[int] = []
        self.tracks: list[dict[str, Any]] = []
        self.marks: dict[str, dict[str, str]] = {}
        self.postings: dict[str, dict[str, Any]] = {}
        self._held: dict[str, dict[str, Any]] = {}  # the postings of applications that no search has loaded
        self._shards: dict[str, _Shard] = {}        # the feed files read
        self.words = WordIndex()                    # which postings have which words, and the postings by their number in it
        self._numbered: list[dict[str, Any]] = []
        self._newest: list[str] = []                # the postings loaded, the newest first
        self._lent: list[dict[str, Any]] = []       # the postings given a text by `load_texts`, for this search alone
        self._texts: dict[int, _TextFile] = {}           # the text files of this search, and of the one before it:
        self._texts_before: dict[int, _TextFile] = {}    # a filter changed asks for the same ones
        self._readings: dict[str, Reading] = {}     # what the postings of the list say, kept while the job is the same
        self._beyond: dict[str, str] = {}           # the texts that no other filter would bring into the list
        self._made: tuple[Any, ...] = ()            # what the tracks were made from
        self._plan: _Plan | None = None
        self.nearness: Nearness | None = None   # what a title says of the job, beside the occupations searched
        self.scores: dict[str, Any] = {}
        self.low: list[str] = []            # read as far as it takes to know that they do not fit
        self.position = 0
        self._read = 0                      # how many of them were read in full
        self._lent_seen = 0                 # how many of the lent texts the scoring knows of
        self._marks: Feedback | None = None
        self.requirements = Requirements()
        self._gaps: Gaps | None = None
        self._gaps_left: list[str] = []
        self.companion: Engine | None = None        # the search of who leaves with the person, over the same postings
        self._towns: Towns | None = None

    # -------------------------------------------------------------- ESCO

    def languages_for(self, settings: dict[str, Any] | None = None, more: list[str] | None = None,
                      reading: bool = False) -> list[str]:
        """The ESCO name files to fetch: English, the person's languages, the searched countries', the page's, and the
        ones asked for besides. To read what the person wrote (`reading`) no country counts: "cashier" is a cashier, and
        in another language the one of a casino."""
        profile = self._scoring_profile(settings) if settings is not None else self.profile
        if reading and settings is not None:
            profile["preferences"]["countries_allowed"] = []
        if (settings or {}).get("ui") in UI_LANGUAGES:
            self.ui = str((settings or {})["ui"])      # names are shown in the page's language from here on
        ui = self.ui
        packed = set(self._packed_languages())
        return [lang for lang in dict.fromkeys([*search_languages(profile), ui, *(more or [])]) if lang in packed]

    def _packed_languages(self) -> list[str]:
        try:
            index = json.loads((self.esco_dir / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [n[len("labels-"):-len(".json.gz")] for n in index.get("files", {}) if n.startswith("labels-")]

    def load_esco(self, languages: list[str]) -> dict[str, Any]:
        """Read the ESCO files the worker wrote into `esco_dir` for these languages."""
        wanted = tuple(sorted(set(languages) | {"en"}))
        if self.esco is None or wanted != self.esco_languages:
            self.esco = Esco.load(wanted, directory=self.esco_dir)
            self.esco_languages = wanted if self.esco else ()
        if self.esco is None:
            return {"ok": False, "error": "esco"}
        return {"ok": True, "version": self.esco.index.get("version", ""), "languages": list(self.esco.languages)}

    def _loaded(self) -> Esco:
        if self.esco is None:
            raise RuntimeError("ESCO is not loaded: call load_esco first")
        return self.esco

    def _name(self, occupation: int) -> str:
        return self._loaded().name(occupation, self.ui)

    def _occupation(self, occupation: int) -> dict[str, Any]:
        occ = self._loaded().occupations[occupation]
        return {"code": occ.code, "isco": occ.isco, "name": self._name(occupation), "uri": occ.uri}

    # ------------------------------------------------------------- input
    #
    # What a CV says is held here, in memory, while the page is open: `suggestions` and `letter` read it.
    # Scoring reads the settings alone (countries, languages, years, city), which are all the page keeps on
    # the device: after a reload the CV is gone, and a letter asks for it again.

    def read_cv(self, data: bytes, filename: str) -> dict[str, Any]:
        """Read a CV. Returns the settings it suggests and what was read, for the person to check, or why not."""
        try:
            text, how = read_bytes(bytes(data), filename)
        except UnreadableCV as exc:
            return {"ok": False, "error": str(exc).split("\n")[0], "reason": exc.reason}
        draft = parse(text, how)
        self.cv = to_profile(draft, base_profile())
        self.sender = {k: str(self.cv["identity"].get(k) or "") for k in ("name", "email", "phone", "location")}
        self.cv["identity"] = {"headline": draft.headline} if draft.headline else {}      # a job, not a person
        self.cv["languages"] = _languages(self.cv.get("languages"))
        titles = [str(r.get("title", "")) for r in self.cv.get("experience", []) if r.get("title")]
        if draft.headline:
            titles = [part.strip() for part in draft.headline.split("|") if part.strip()] + titles
        settings = {
            "countries": [draft.country] if draft.country else [],
            "remote": True,
            "languages": self.cv["languages"],
            "years": int(self.cv.get("years_experience", 0) or 0),
            "city": _city(draft.location) if draft.location else "",
            # A "Java Developer" who does not write "Java" among the skills has said it all the same.
            "skills": _skills([*draft.skills, *(w for t in titles for w in stack.words_in(t))]),
            "has": sorted(self.requirements.named(text)),      # the papers and tools the CV names, anywhere in it
        }
        skills = [s for g in self.cv.get("skill_groups", {}).values() for s in g.get("items", [])]
        return {"ok": True, "how": how, "settings": settings,
                "read": {"titles": list(dict.fromkeys(titles))[:6], "skills": len(skills),
                         "roles": len(self.cv.get("experience", [])),
                         "missing": [m for m in draft.missing if m not in ("name", "email", "phone", "location")]}}

    def from_title(self, title: str) -> dict[str, Any]:
        """No CV at hand: a job title is enough to start from. The programming languages it names are the first skills."""
        self.cv, self.sender = base_profile(), {}
        self.cv["preferences"]["target_titles"] = [title.strip()[:120]]
        return {"ok": True, "skills": stack.words_in(title[:120])}

    def forget_cv(self) -> None:
        self.cv, self.sender = base_profile(), {}
        self.companion = None

    # ------------------------------------------------------- occupations

    def suggestions(self, limit: int = SUGGESTIONS) -> list[dict[str, Any]]:
        """The occupations the CV (or the typed title) points to, best first, each with the words that earned it."""
        if self.esco is None:
            return []
        out: list[dict[str, Any]] = []
        for s in suggest(self.esco, self.cv, limit=limit):
            titles = list(dict.fromkeys(title for title, _ in s.titles))
            own = self._own_name(s.occupation, titles)
            # "Autista" is a van's driver and a lorry's: the word goes to the first, or the two would read the same.
            out.append({**self._occupation(s.occupation), "score": s.score, "own": "" if any(o["own"] == own for o in out) else own,
                        "titles": titles[:3], "skills": s.skills[:6]})
        return out

    def occupations_of(self, codes: str) -> list[dict[str, Any]]:
        """The same for the occupations the feed read in a posting's title (`Esco.names_in`), the best first: "offers
        like this one" asks for them, and a title in German needs no German names here."""
        esco = self._loaded()
        found = dict.fromkeys(esco.find(code) for code in codes.lstrip("?").split())
        known = [o for o in found if o is not None][:SUGGESTIONS]
        return [{**self._occupation(o), "score": len(known) - i, "own": "", "titles": [], "skills": []} for i, o in enumerate(known)]

    def _own_name(self, occupation: int, titles: list[str]) -> str:
        """The person's own word for the occupation, when it is one of its names and nothing else: "mulettista", where
        the classification says "operatore di carrelli elevatori a forcella"."""
        esco = self._loaded()

        def bare(key: str) -> str:
            """Without the last letter of its words: "infermiera" is said of the same job as "infermiere"."""
            return " ".join(word[:-1] if len(word) > 5 else word for word in key.split())

        names = {bare(name) for name in (*esco.labels(occupation), *esco.market_labels(occupation))}
        return next((spoken(t.strip()) for t in titles if len(t) <= 60 and bare(title_key(t)) in names), "")

    def find(self, title: str, limit: int = 5) -> list[dict[str, Any]]:
        """Occupations a typed job title names, in any loaded language; labelled guesses when none does."""
        if self.esco is None or not title.strip():
            return []
        matches = self.esco.classify(title[:120])
        exact = bool(matches)
        if not exact:
            meant = self.esco.respelled(title[:120])            # "infermeire", before what merely shares a word
            matches = self.esco.classify(meant) or self.esco.guess(title[:120]) or self.esco.guess(meant)
        seen = list(dict.fromkeys(m.occupation for m in matches))
        return [{**self._occupation(o), "own": self._own_name(o, [title]), "exact": exact} for o in seen[:limit]]

    # ---------------------------------------------------------- settings

    def _scoring_profile(self, settings: dict[str, Any]) -> dict[str, Any]:
        """The profile the scorer reads, made from the settings alone."""
        profile = base_profile()
        prefs = profile["preferences"]
        # No country named is all of Europe, and the same search as naming them all: the titles in every country's
        # language, no country "outside the targets", and no remote job that hires on another continent only.
        prefs["countries_allowed"] = _countries(settings) or sorted(EUROPE)
        prefs["remote_ok"] = bool(settings.get("remote", True))
        city = str(settings.get("city") or "").strip()[:60]
        prefs["locations_preferred"] = [city] if city else []
        profile["languages"] = _languages(settings.get("languages"))
        # A job title alone says nothing of the years behind it: "years" is then missing or null, and no posting is
        # turned down for asking some.
        try:
            years = int(settings["years"]) if settings.get("years") not in (None, "") else None
        except (TypeError, ValueError):
            years = 0
        profile["years_experience"] = None if years is None else max(0, min(50, years))
        prefs["seniority_target"] = seniority_for(profile["years_experience"])
        profile["skills"] = _skills(settings.get("skills"))
        profile["has"] = [str(x) for x in settings.get("has") or [] if isinstance(x, str)][:200]
        return profile

    def configure(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Apply what the person chose: countries, remote, languages, years, city, occupations, marks.
        Scores start over."""
        if settings.get("ui") in UI_LANGUAGES:
            self.ui = settings["ui"]
        self.profile = self._scoring_profile(settings)
        self.marks = {str(k): v for k, v in (settings.get("marks") or {}).items()
                      if isinstance(v, dict) and v.get("value") in VALUES}
        if self.esco is not None:
            found = [self.esco.find(str(code)) for code in settings.get("occupations") or []]
            self.occupations = [o for o in dict.fromkeys(found) if o is not None][:MAX_OCCUPATIONS]
        jobs = (id(self.esco), self.esco_languages, tuple(self.occupations))
        made = (*jobs, tuple(search_languages(self.profile)), tuple(self.profile.get("skills", [])), self.ui)
        if made != self._made:             # the same job in another country, or with more years, is the same track
            if jobs != self._made[:3]:
                self.nearness = Nearness(self.esco, self.occupations) if self.esco is not None and self.occupations else None
                self._readings.clear()
            self._made, self.tracks = made, self._tracks()
            self._beyond.clear()
            for reading in self._readings.values():
                reading.other_tracks()
        self.restart()
        return {"ok": bool(self.tracks), "tracks": [
            {"label": t["label"], "code": t["esco"]["occupations"][0], "usual": usual_abroad(self._loaded().occupations[at].isco)}
            for t, at in zip(self.tracks, self.occupations, strict=True)]}

    def _tracks(self) -> list[dict[str, Any]]:
        if self.esco is None:
            return []
        langs = [lang for lang in dict.fromkeys(["en", *search_languages(self.profile)]) if lang in self.esco.languages]
        tracks = []
        skills = self.profile.get("skills", [])
        for occ in self.occupations:
            track = track_for(self.esco, [occ], langs)
            track["label"] = self._name(occ)
            # ESCO names skills as an occupation needs them ("hire people"); postings rarely write them so.
            # The person's own skills, as they confirmed them, are what a posting is looked for first.
            # One skill counts once: "IFRS" from the CV and "ifrs" among ESCO's are the same word in a posting.
            own = {canonical(s) for s in skills}
            for wanted in ("must_have_any", "nice_to_have", "domain"):
                track[wanted] = [k for k in track[wanted] if canonical(k) not in own]
            track["must_have_any"] = [*skills, *track["must_have_any"]]
            track["esco"]["skills_from_person"] = len(skills)
            stack.onto(track, skills)
            tracks.append(track)
        return tracks

    def shards(self, available: list[str], settings: dict[str, Any] | None = None) -> list[str]:
        """The feed files to fetch for these settings: the chosen countries' and, when remote is fine, remote."""
        prefs = (self.profile if settings is None else self._scoring_profile(settings)).get("preferences", {})
        wanted = set(prefs.get("countries_allowed") or [s for s in available if s != "remote"])
        if prefs.get("remote_ok", True):
            wanted.add("remote")
        return [s for s in available if s in wanted]

    # ------------------------------------------------------------- feed

    def read_shard(self, shard: str) -> bool:
        """Read a shard the worker wrote into `feed_dir`, once: the page asks for them while the person is still
        checking what the CV said, and a second search finds them read. A file written again is read again."""
        path = self.feed_dir / f"jobs-{shard}.json.gz"
        stamp = _stamp(path)
        if stamp is None:
            return False
        if shard not in self._shards or self._shards[shard].stamp != stamp:
            self._shards.pop(shard, None)
            data = read_json_gz(path)
            if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
                return False
            jobs = [p for p in data["jobs"] if isinstance(p, dict) and p.get("id")]
            self._shards[shard] = _Shard(stamp, str(data.get("generated", "")), jobs)
            for p in jobs:
                self.words.add(job_title(str(p.get("title", ""))), *(str(p.get(k, "")) for k in
                                                                     ("title", "company", "location", "description")))
            self._numbered += jobs
        return True

    def load_feed(self, shards: list[str]) -> dict[str, Any]:
        """The postings of these shards, to be searched. A shard that cannot be read is reported, not hidden."""
        self.postings = {}
        for posting in self._lent:         # a search reads the same texts whatever was searched before it
            posting["description"], posting["description_cut"] = "", False
        self._lent = []
        self._texts, self._texts_before = {}, self._texts
        missing: list[str] = []
        generated = ""
        for shard in shards:
            if not self.read_shard(shard):
                missing.append(shard)
                continue
            generated = max(generated, self._shards[shard].generated)
            for posting in self._shards[shard].jobs:
                self.postings.setdefault(str(posting["id"]), posting)
        self._newest = sorted(self.postings, key=lambda i: (str(self.postings[i].get("verified", "")), i), reverse=True)
        self.restart()
        return {"ok": not missing, "postings": len(self.postings), "missing": missing, "generated": generated}

    def hold(self, job_id: str, shard: str = "") -> bool:
        """Whether the posting of an application is at hand: loaded by a search, or found now in this shard. On a device
        the person's copy was just brought to there is an interview to prepare and no search yet."""
        if not self._posting(job_id) and shard and self.read_shard(shard):
            found = next((p for p in self._shards[shard].jobs if str(p["id"]) == job_id), None)
            if found is not None:
                self._held[job_id] = found
        return self._posting(job_id) is not None

    def _posting(self, job_id: str) -> dict[str, Any] | None:
        return self.postings.get(job_id) or self._held.get(job_id)

    def texts_wanted(self, job_ids: list[str] | None = None) -> list[int]:
        """The numbered text files to fetch. Most boards' lists come without the postings' texts, which together are too
        heavy to send: the feed keeps them apart, forty to a file, and a posting says in which (`text_in`). Wanted are
        those of the postings whose title names an occupation searched, or of the postings asked for."""
        chosen = [p for i in (self.named if job_ids is None else job_ids) if (p := self._posting(i)) is not None]
        return sorted({p["text_in"] for p in chosen if _text_apart(p)})

    def texts_near(self) -> list[int]:
        """The files to fetch next, once the jobs whose title names the occupation are on the page: those with the jobs
        next to it, which only their text can bring into the list. The nearest first, `NEAR_FILES` or one in `NEAR_SHARE` at most."""
        near: dict[int, float] = {}
        if self.nearness is not None:
            for posting in self.postings.values():
                if _text_apart(posting):
                    how = self.nearness.of(job_title(str(posting.get("title", ""))), _names(posting))
                    if how >= FOREIGN:
                        near[posting["text_in"]] = max(how, near.get(posting["text_in"], 0.0))
        files = 1 + max((p["text_in"] for p in self.postings.values() if type(p.get("text_in")) is int), default=-1)
        return sorted(sorted(near, key=lambda n: (-near[n], n))[:max(NEAR_FILES, files // NEAR_SHARE)])

    def load_texts(self, files: list[int]) -> dict[str, Any]:
        """Give the postings loaded the texts of these files, which the worker wrote into `feed_dir`/texts. One already
        scored is scored again, now that there is something to read. A file that cannot be read is reported."""
        missing: list[int] = []
        read = 0
        for number in files:
            texts = self._text_file(int(number))
            if texts is None:
                missing.append(number)
                continue
            for job_id, row in texts.items():
                posting = self._posting(job_id)
                if posting is None or posting.get("description") or not isinstance(row, dict) or not row.get("text"):
                    continue
                posting["description"], posting["description_cut"] = str(row["text"]), bool(row.get("cut"))
                self._lent.append(posting)
                read += 1
                if job_id in self.scores:
                    self.scores[job_id] = self._score(job_id)
        return {"ok": not missing, "read": read, "missing": missing}

    def _text_file(self, number: int) -> dict[str, Any] | None:
        """The texts of a file, read once for this search and the next."""
        path = self.feed_dir / "texts" / f"{number}.json.gz"
        stamp = _stamp(path)
        kept = self._texts.get(number) or self._texts_before.pop(number, None)
        if kept is None or kept[0] != stamp:            # another night's file has the same number
            data = read_json_gz(path)
            texts = data.get("texts") if isinstance(data, dict) else None
            if stamp is None or not isinstance(texts, dict):
                return None
            kept = stamp, texts
        self._texts[number] = kept
        return kept[1]

    def restart(self) -> None:
        """Back to the first posting."""
        self._plan = None
        self.scores = {}
        self.low = []
        self.position = self._read = self._lent_seen = 0
        self._gaps, self._gaps_left = None, []

    @property
    def plan(self) -> _Plan:
        """The postings whose title names the occupation come first, the newest before: they are nearly all of what the
        list will show, and the person sees them while the rest is read. Made when first asked for."""
        if self._plan is None:
            sift = Sift(self.tracks)
            named = {i for i in self._ids(sift.naming(self.words))
                     if names_the_job(str(self.postings[i].get("title", "")), self.tracks)}
            lift = POINTS if self.marks else 0        # the person's own marks lift a posting above what its words give
            able = sift.within(REVIEW_AT - lift, self.words)
            within = None if able is None else {*self._ids(able), *(str(p["id"]) for p in self._lent)}
            self.words.forget()
            order = [i for i in self._newest if i in named]
            order += [i for i in self._newest if i not in named]
            self._plan = _Plan(sift, named, order, within)
        return self._plan

    @property
    def named(self) -> set[str]:
        return self.plan.named

    @property
    def order(self) -> list[str]:
        return self.plan.order

    def _ids(self, numbers: set[int] | None) -> Iterable[str]:
        """The postings loaded with these numbers in the index; all of them when it cannot say."""
        if numbers is None:
            return self.postings
        found = (self._numbered[n] for n in numbers)
        return (str(p["id"]) for p in found if self.postings.get(str(p["id"])) is p)

    # ------------------------------------------------------------ score

    def _feedback(self) -> Feedback | None:
        if not self.marks:
            return None
        marks = [(Job(source="", company=str(m.get("company", "")), title=str(m.get("title", "")), url="",
                      id=job_id), str(m["value"])) for job_id, m in self.marks.items()]
        return Feedback(marks, self.esco)

    def _score(self, job_id: str, floor: int = 0) -> list[Score]:
        """The rules' score, and what they cannot know: a posting that got into the list by its text alone, while its
        title names a job ESCO knows and that has nothing to do with the ones searched, is that job."""
        posting, named = self.postings[job_id], job_id in self.named
        text = str(posting.get("description", ""))
        by_words = bool(floor) and not named and self._marks is None    # the person's marks lift a posting above its words
        if by_words and self._beyond.get(job_id) == text:
            return []
        reading = self._readings.get(job_id)
        if reading is None or reading.job.description != text:
            reading = Reading(_job(posting))
        if floor and not named:
            # What the title names is asked before the text is read: most of the postings that share a file with the ones
            # searched are plainly other jobs, and their text would not change it.
            if self.nearness is not None and self.nearness.another(reading.title, _names(posting)) is not None:
                return []
            if by_words and (self.plan.sift.out_of_reach(floor, reading.title, reading.text)
                             or not could_reach(floor, reading, self.tracks)):
                self._beyond[job_id] = text
                return []
        ranked = score_all(reading.job, self.profile, self.tracks, self._marks, floor,
                           self.plan.sift if floor and not named else None, reading)
        if ranked or floor:                  # with other filters it may be in the list
            reading.rest()
            self._readings[job_id] = reading
        if ranked and ranked[0].score >= REVIEW_AT and not named and self.esco and self.nearness:
            other = self.nearness.another(reading.title, _names(posting))
            if other is not None:
                name = self.esco.name(other, self.ui)
                for s in ranked:
                    s.verdict = "reject"
                    s.breakdown["gates"] = [*s.breakdown.get("gates", []),
                                            {"gate": "another_job", "reason": f"the title names another job: {name}", "job": name}]
        return ranked

    def score(self, batch: int = 500) -> dict[str, Any]:
        """Score the next `batch` postings. Call until "done"; the page shows "scored" of "total" meanwhile. A batch ends
        with the last posting whose title names the occupation, and "named" says so: time to fetch `texts_near`. How far
        the work is, "read" of "near" says: the postings to be read in full, which are what takes the time.

        All of Europe is forty thousand postings, and nearly all of them are other jobs: those are set aside as soon as
        their title and skills show that they cannot reach the list. `score_low` gives them their score if asked."""
        if not self.tracks:
            return {"done": True, "scored": 0, "total": len(self.order), "error": "no occupation"}
        if self.position == 0:
            self._marks = self._feedback()
        order, named, within = self.plan.order, len(self.plan.named), self.plan.within
        if within is not None:
            # The texts lent since, by this search or by the one beside it, are not in the index: they are to be read.
            within.update(str(p["id"]) for p in self._lent[self._lent_seen:])
            self._lent_seen = len(self._lent)
        stop = named if self.position < named else len(order)
        read = 0
        while self.position < stop and read < max(1, batch):
            job_id = order[self.position]
            self.position += 1
            if self.position > named and within is not None and job_id not in within:
                self.low.append(job_id)
                continue
            read += 1
            self._read += 1
            ranked = self._score(job_id, REVIEW_AT)
            if ranked:
                self.scores[job_id] = ranked
            else:
                self.low.append(job_id)
        near = named + (len(order) - named if within is None else len(within.difference(self.plan.named)))
        return {"done": self.position >= len(order), "scored": self.position, "total": len(order),
                "read": self._read, "near": max(near, self._read), "named": self.position >= named}

    def score_low(self, batch: int = 500) -> dict[str, Any]:
        """The full score of the next postings `score` set aside, for whoever asks to see those too."""
        for job_id in self.low[:max(1, batch)]:
            self.scores[job_id] = self._score(job_id)
        self.low = self.low[max(1, batch):]
        return {"done": not self.low, "scored": len(self.scores), "total": len(self.scores) + len(self.low)}

    def results(self, everything: bool = False) -> list[dict[str, Any]]:
        """One compact row per posting that fits or is worth a look, best first: what the list and its filters need.
        With `everything`, the rejected ones that have a score are in it too."""
        rows = [self._row(job_id, ranked[0]) for job_id, ranked in self.scores.items()
                if everything or ranked[0].verdict != "reject"]
        # Three skills in common are full marks, so many postings share a score: the one that names more of the person's
        # skills comes first, and only then the employer's name.
        mine = set(self.profile.get("skills", []))
        shared = {i: len(mine.intersection((ranked[0].breakdown.get("skills") or {}).get("must_have", [])))
                  for i, ranked in self.scores.items() if ranked}
        rows.sort(key=lambda r: (-r["score"], -shared[r["id"]], r["company"].lower(), r["id"]))
        return rows

    def _row(self, job_id: str, best: Any) -> dict[str, Any]:
        p = self.postings[job_id]
        pay = p.get("pay") or None
        fresh = p.get("fresh") or {}
        skills = best.breakdown.get("skills") or {}
        hits = list(dict.fromkeys([*skills.get("must_have", []), *skills.get("nice_to_have", [])]))
        mine = set(self.profile.get("skills", []))
        own = [s for s in hits if s in mine]
        gates = best.breakdown.get("gates", [])
        level = best.breakdown.get("seniority") or {}
        return {
            "id": job_id,
            "title": p.get("title", ""),
            "company": p.get("company", ""),
            "location": p.get("location", ""),
            "country": p.get("country", ""),
            "remote": p.get("remote", "unknown"),
            "url": p.get("url", ""),
            "posted": p.get("posted_at", ""),
            "verified": p.get("verified", ""),
            "first_seen": p.get("first_seen", ""),
            "pay": {k: pay.get(k) for k in ("currency", "low", "high", "period", "annual_low_eur",
                                            "annual_high_eur", "basis")} if pay else None,
            "age": fresh.get("age_days"),
            "flags": fresh.get("flags", []),
            "score": best.score,
            "verdict": best.verdict,
            "track": next((i for i, t in enumerate(self.tracks) if t["id"] == best.track), 0),
            "gates": sorted({g["gate"] for g in gates}),
            # Why it fits and what stands in the way, as the card says it: the person's skills the posting names
            # (or, when it names none, the occupation's), and the first gate the posting puts up.
            "skills": (own or hits)[:4],
            "own": bool(own),
            "gate": next(iter(gates), None),
            "language": self._written(p, str(best.breakdown.get("language", ""))),
            "written": self._foreign(p, str(best.breakdown.get("language", ""))),
            # Asked for more years than the person has, where it is no gate: said on the card all the same. Of who never
            # said how many they have, the years that would have stood in a beginner's way.
            "years": _years_asked(level),
            # The Italian pay that buys the same, for an offer abroad that states its own.
            "worth": worth(p.get("country", ""), pay.get("annual_low_eur"), pay.get("annual_high_eur"),
                           pay.get("basis") or "") if pay else None,
            "mark": self.marks.get(job_id, {}).get("value", ""),
        }

    @staticmethod
    def _written(posting: dict[str, Any], language: str) -> str:
        """The language a posting is written in. Of one without its text only the title is known, which says nothing:
        half of Europe's titles are English."""
        return language if posting.get("description") and language in LANGUAGES else ""

    def _foreign(self, posting: dict[str, Any], language: str) -> str:
        """The same, when the person does not speak it: they should know before opening it."""
        levels = {x["code"]: x["level"] for x in self.profile.get("languages", [])}
        written = self._written(posting, language)
        return written if written and not speaks(levels.get(written, "")) else ""

    def gaps(self, batch: int = 200) -> dict[str, Any]:
        """What would open more jobs (jsa/gaps.py), counted over a finished search. Call until "done": then the
        languages and the papers and tools, each with the postings behind its number, and the rows of those postings
        the list leaves out."""
        if self._gaps is None:
            self._gaps = Gaps(self.requirements, {x["code"]: x["level"] for x in self.profile.get("languages", [])},
                              self.profile["skills"], self.profile["has"])
            self._gaps_left = list(self.scores)
        for job_id in self._gaps_left[:max(1, batch)]:
            best, posting = self.scores[job_id][0], self.postings[job_id]
            if best.verdict != "reject":
                self._gaps.shown(job_id, posting, str(best.breakdown.get("language", "")))
            elif best.score >= REVIEW_AT:
                self._gaps.set_aside(job_id, posting, best.breakdown.get("gates", []))
        self._gaps_left = self._gaps_left[max(1, batch):]
        if self._gaps_left:
            return {"done": False}
        languages = self._gaps.languages()
        return {"done": True, "languages": languages, "asked": self._gaps.asked(self.ui), "read": self._gaps.read,
                "rows": [self._row(i, self.scores[i][0]) for g in languages for i in g["asked"]]}

    # ------------------------------------------------------ two people

    def other(self, method: str, args: list[Any]) -> Any:
        """A call to the search of who leaves with the person: their job, languages and years, over the postings already
        read. It is an engine of its own, so that neither search changes the other's list."""
        if method not in OTHERS:
            raise ValueError(f"no such call: {method}")
        if self.companion is None:
            self.companion = Engine(self.esco_dir, self.feed_dir, self.today)
        theirs = self.companion
        theirs.ui, theirs.esco, theirs.esco_languages = self.ui, self.esco, self.esco_languages
        if method == "configure":
            # A new search, on the postings as they are now. The texts lent to them are one list for both: whoever loads
            # the feed again takes them all back.
            for name in ("postings", "words", "_shards", "_numbered", "_newest", "_lent", "_texts", "_texts_before"):
                setattr(theirs, name, getattr(self, name))
        return getattr(theirs, method)(*args)

    def together(self, mine: list[str], theirs: list[str]) -> dict[str, Any]:
        """Where both would find work: the countries and, in each, the towns with these postings of the one and those of
        the other, a town with the ones around it. `placed` is how many of them name their town."""
        if self._towns is None:
            self._towns = Towns()
        find = self._towns.find
        first, second = ([Placed(i, str(p.get("country", "")), find(str(p.get("location", "")), str(p.get("country", ""))))
                          for i in ids if (p := self.postings.get(i)) is not None] for ids in (mine, theirs))
        return {"countries": together(first, second, self.ui), "around": AROUND_KM,
                "placed": [sum(p.town is not None for p in side) for side in (first, second)]}

    def holds(self, job_ids: list[str]) -> list[str]:
        """Which of these postings the search has read: the page can open them, in the list or not."""
        return [i for i in job_ids if i in self.postings]

    def _ranked(self, job_id: str) -> Any:
        """The scores of a posting, read now in full if it had been set aside."""
        if job_id not in self.scores and job_id in self.postings and self.tracks:
            return self._score(job_id)
        return self.scores.get(job_id)

    def detail(self, job_id: str) -> dict[str, Any] | None:
        """The posting as the drawer shows it, with the breakdown of its best occupation and the others' scores."""
        posting = self.postings.get(job_id)
        ranked = self._ranked(job_id)
        if not ranked or posting is None:
            return None
        labels = {t["id"]: t["label"] for t in self.tracks}
        best = ranked[0]
        # An apprentice or an intern is not paid what the job pays.
        learning = detect_seniority(str(posting.get("title", "")), str(posting.get("description", ""))) == "intern"
        return {
            "posting": posting,
            "row": self._row(job_id, best),
            # Without a pay of its own, what jobs of the kind searched are worth there on average.
            "usual": None if posting.get("pay") or learning else self._usual(posting.get("country", ""), best.track),
            "score": best.score,
            "verdict": best.verdict,
            "track": labels.get(best.track, best.track),
            "breakdown": best.breakdown,
            "others": [{"track": labels.get(s.track, s.track), "score": s.score} for s in ranked[1:]],
            "scorer": SCORER_VERSION,
        }

    def compare(self, job_ids: list[str]) -> list[dict[str, Any]]:
        """Postings side by side, in the order asked, with what their cards leave out: the net pay in Italy too, what life
        costs there, every language asked for and the years, also the ones the person has. One no longer in the list is
        left out."""
        out = []
        for job_id in job_ids:
            said = self.detail(job_id)
            if said is None:
                continue
            posting, country = said["posting"], str(said["posting"].get("country", ""))
            pay = posting.get("pay") or {}
            out.append({
                "row": said["row"], "usual": said["usual"], "prices": prices(country),
                "worth": worth(country, pay.get("annual_low_eur"), pay.get("annual_high_eur"), pay.get("basis") or "", at_home=True),
                "asks": _languages_named(_job(posting)),
                "years": (said["breakdown"].get("seniority") or {}).get("years_required") or None,
            })
        return out

    def _usual(self, country: str, track: str) -> dict[str, Any] | None:
        at = next((i for i, t in enumerate(self.tracks) if t["id"] == track), None)
        if at is None:
            return None
        said = usual(country, self._loaded().occupations[self.occupations[at]].isco)
        return said and {**said, "kind": self._loaded().group_name(said["group"], self.ui)}

    # ---------------------------------------------------------- letters

    def letter(self, job_id: str, settings: dict[str, Any], language: str | None = None) -> dict[str, Any] | None:
        """The parts of a cover letter for one posting, from the CV in memory: see jsa/letters.py."""
        ranked = self._ranked(job_id)
        posting = self.postings.get(job_id)
        if not ranked or posting is None:
            return None
        return outline(self.cv, self.sender, posting, ranked[0].breakdown, settings, date.today().isoformat(), language,
                       self.esco, self._is_town)

    def letter_line(self, line: str, title: str, company: str, language: str) -> dict[str, str]:
        """A line of the CV that has been translated, as the sentences it makes in the letter."""
        return sentences(line, title, company, language)

    def letter_opening(self, title: str, language: str) -> dict[str, Any] | None:
        """The sentence that opens the letter, with a title that has been translated."""
        return opening(self.cv, language, date.today().isoformat(), self.esco, title)

    def _is_town(self, name: str, country: str) -> bool:
        """Whether two employers of a country have postings at a place of this name: one alone may name a building."""
        said, employers = name.casefold(), set()
        for posting in self.postings.values():
            where = str(posting.get("location", ""))
            if posting.get("country") == country and said in where.casefold() and town(where).casefold() == said:
                employers.add(posting.get("company"))
                if len(employers) > 1:
                    return True
        return False

    def letter_file(self, letter: dict[str, Any]) -> str:
        """The finished letter as a Word file, base64: what `dispatch` answers is JSON."""
        return base64.b64encode(letter_docx(letter)).decode("ascii")

    # ------------------------------------------------------- the CV for one posting

    def resume(self, job_id: str, settings: dict[str, Any], language: str | None = None) -> dict[str, Any] | None:
        """The CV in memory in the order one posting asks for: see jsa/tailor.py."""
        ranked = self._ranked(job_id)
        posting = self.postings.get(job_id)
        if not ranked or posting is None:
            return None
        return tailor.outline(self.cv, self.sender, posting, ranked[0].breakdown, settings, language, self.esco,
                              self._bridge())

    def _bridge(self) -> Bridge | None:
        """ESCO's names as pairs of words, of the names now loaded."""
        if self.esco is not None and (self.bridge is None or self.bridge.esco is not self.esco):
            self.bridge = Bridge(self.esco)
        return self.bridge

    def resume_file(self, resume: dict[str, Any]) -> str:
        """The finished CV as a Word file, base64: what `dispatch` answers is JSON."""
        return base64.b64encode(tailor.resume_docx(resume)).decode("ascii")

    # ------------------------------------------------------- interviews

    def interview(self, job_id: str, settings: dict[str, Any], job: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """What an interview for one posting is likely to ask: see jsa/interview.py. `job` is what the device kept of an
        application whose posting is no longer in the list."""
        posting = self._posting(job_id) or job
        if posting is None:
            return None
        ranked = self._ranked(job_id) if job_id in self.postings else None
        at = next((i for i, t in enumerate(self.tracks) if ranked and t["id"] == ranked[0].track), None)
        found = self.esco.classify(str(posting.get("title", ""))) if self.esco and at is None else []
        occupation = self.occupations[at] if at is not None else found[0].occupation if found else None
        levels = {x["code"]: x["level"] for x in self.profile.get("languages", [])}
        return prepare(self.cv, posting, ranked[0].breakdown if ranked else {}, settings, date.today().isoformat(),
                       self.esco.occupations[occupation].isco if self.esco and occupation is not None else "",
                       esco=self.esco, requirements=self.requirements, language=self.ui, is_known=lambda code: speaks(levels.get(code, "")))

    # ----------------------------------------------------------- export

    def export(self) -> dict[str, Any]:
        """The occupations searched, as the desktop app's tracks.json holds them."""
        return {"_comment": "Made by the job-search-agent web app from ESCO. Add these to profile/tracks.json "
                            "to score the same way on the desktop.", "tracks": self.tracks}


# The calls the page's worker may make, by name.
CALLS = frozenset({"languages_for", "load_esco", "read_cv", "from_title", "occupations_of", "forget_cv",
                   "suggestions", "find", "configure", "shards", "read_shard", "load_feed", "texts_wanted", "texts_near",
                   "load_texts", "score", "score_low", "results", "gaps", "holds", "detail", "compare", "letter",
                   "letter_line", "letter_opening", "letter_file", "resume", "resume_file", "interview", "export", "other",
                   "together", "hold"})
# What the second search answers: everything but reading the feed and the names of the jobs, which both share.
OTHERS = CALLS - {"load_esco", "read_shard", "load_feed", "languages_for", "shards", "other", "together", "export"}


def dispatch(engine: Engine, method: str, args: str, data: Any = None) -> str:
    """The worker's one way in: a method, its arguments as JSON, and a file's bytes when there is one.

    `data` is the CV as Pyodide hands over a JavaScript Uint8Array (it has `to_bytes`), or bytes."""
    if method not in CALLS:
        raise ValueError(f"no such call: {method}")
    params = json.loads(args)
    if data is not None:
        raw = data.to_bytes() if hasattr(data, "to_bytes") else bytes(data)
        params = [params[0], [raw, *params[1]]] if method == "other" else [raw, *params]
    return json.dumps(getattr(engine, method)(*params), ensure_ascii=False)
