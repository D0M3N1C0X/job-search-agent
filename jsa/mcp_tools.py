"""What an assistant can ask Abroadway: find postings, read one, compare the countries for a job. See jsa/mcp.py.

A search reads the postings whose title names the job, in the language of each country. The web app then goes on to the
jobs next to it, which takes twice as long and brings little: an assistant can ask for those by name.

Nothing is hidden from the assistant that the web app would show the person: which occupation the title was read as, how
many postings were left out and why, which part of the feed could not be read, and how old the feed is.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import stack
from .feed import read_json_gz
from .pay import Pay
from .public_feed import PublicFeed
from .score import CEFR, REVIEW_AT, detect_language, detect_seniority
from .web import MAX_OCCUPATIONS, Engine
from .worth import worth

BATCH = 250              # postings scored between one look at whether the search is still wanted and the next
HOME = "IT"              # what the figures of "Where it pays to go" are set against
YEARS = {"intern": 0, "junior": 1, "mid": 3, "senior": 7, "head": 12}   # who is likely to ask for a title of this level
LEFT_OUT = {"language": "requires a language the person does not speak well enough", "experience": "asks for many more years",
            "seniority": "an internship or apprenticeship", "location": "hires in another country",
            "terms": "unpaid or on commission only"}
SAME_COUNTRY = {"UK": "GB", "EL": "GR"}
# Cities people name otherwise than the postings do: in English, in Italian, as they are called there.
CITIES = [set(names.split("|")) for names in (
    "munich|monaco di baviera|munchen|muenchen", "cologne|colonia|koln|koeln", "nuremberg|norimberga|nurnberg|nuernberg",
    "hanover|hannover", "frankfurt|francoforte", "hamburg|amburgo", "berlin|berlino", "stuttgart|stoccarda",
    "dusseldorf|duesseldorf", "vienna|wien", "salzburg|salisburgo", "zurich|zurigo|zuerich", "geneva|ginevra|geneve|genf",
    "basel|basilea|basle", "bern|berna|berne", "lausanne|losanna", "lucerne|lucerna|luzern", "paris|parigi", "lyon|lione",
    "marseille|marsiglia", "nice|nizza", "strasbourg|strasburgo", "brussels|bruxelles|brussel", "antwerp|anversa|antwerpen",
    "ghent|gand|gent", "the hague|l'aia|den haag|'s-gravenhage", "luxembourg|lussemburgo", "london|londra",
    "edinburgh|edimburgo", "dublin|dublino", "copenhagen|copenaghen|kobenhavn", "stockholm|stoccolma",
    "gothenburg|goteborg", "warsaw|varsavia|warszawa", "krakow|cracovia|cracow", "wroclaw|breslavia", "gdansk|danzica",
    "prague|praga|praha", "bucharest|bucarest|bucuresti", "sofia|sofija", "budapest", "belgrade|belgrado|beograd",
    "zagreb|zagabria", "ljubljana|lubiana", "athens|atene|athina", "thessaloniki|salonicco", "lisbon|lisbona|lisboa",
    "porto|oporto", "seville|siviglia|sevilla", "barcelona|barcellona", "valencia", "zaragoza|saragozza", "rome|roma",
    "milan|milano", "turin|torino", "florence|firenze", "naples|napoli", "venice|venezia", "genoa|genova",
    "padua|padova", "bologna")]

_COUNTRIES = {"type": "array", "maxItems": 45, "items": {"type": "string", "pattern": "^[A-Za-z]{2}$",
                                                       "description": "a two-letter country code such as DE"}}
_READS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_jobs",
        "title": "Search jobs in Europe",
        "description": (
            "Finds open job postings in Europe by job title, best match first. The title may be in any European language "
            "and is matched in the language of each country: \"cook\" also finds Koch, cuisinier and kucharz. Returns for "
            "each posting its id, employer, place, stated pay and the Italian pay that buys the same, why it matches, what it "
            "asks for and the employer's link; and the number found per country. Covers the job boards of about 800 employers, read nightly, so not every "
            "job there is. Does not search by company name or free text. The first search of the day downloads the feed "
            "and can take half a minute."),
        "inputSchema": {"type": "object", "additionalProperties": False, "required": ["job"], "properties": {
            "job": {"type": "string", "minLength": 2, "maxLength": 120,
                    "description": "One job title, such as \"nurse\", \"cuoco\" or \"data analyst\"."},
            "countries": {**_COUNTRIES, "description": "Two-letter codes of the countries to search (DE, NL, GB). "
                                                       "Default: all of Europe."},
            "exclude_countries": {**_COUNTRIES, "description": "Countries to leave out, such as the one to move away from."},
            "city": {"type": "string", "minLength": 2, "maxLength": 60, "description": "Only postings in this city."},
            "remote": {"type": "string", "enum": ["any", "only", "no"],
                       "description": "only: fully remote jobs. no: leaves those out. Default: any."},
            "languages": {"type": "array", "maxItems": 12, "description":
                          "Languages the person speaks. With them, postings that require another one are left out; without, "
                          "what a posting requires is shown under \"asks\".",
                          "items": {"type": "object", "additionalProperties": False, "required": ["code"], "properties": {
                              "code": {"type": "string", "pattern": "^[a-z]{2}$", "description": "a two-letter language code such as en"},
                              "level": {"type": "string", "enum": CEFR, "description": "Default: B2."}}}},
            "written_in": {"type": "array", "maxItems": 8, "items": {
                "type": "string", "pattern": "^[a-z]{2}$", "description": "a two-letter language code such as en"},
                "description": "Only postings written in one of these languages, such as [\"en\"]. "
                               "Postings listed without their text are left out."},
            "years_experience": {"type": "integer", "minimum": 0, "maximum": 50, "description":
                                 "The person's years of work. With it, postings that ask for many more are left out."},
            "skills": {"type": "array", "maxItems": 20, "items": {"type": "string", "minLength": 2, "maxLength": 40},
                       "description": "The person's skills, as postings would write them. They raise the match."},
            "min_pay_eur": {"type": "integer", "minimum": 0, "maximum": 1000000, "description":
                            "Only postings that state a pay reaching this many euros a year, gross. Most state none."},
            "posted_within_days": {"type": "integer", "minimum": 1, "maximum": 365,
                                   "description": "Only postings at most this old."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "description": "Postings to return. Default: 10."},
            "offset": {"type": "integer", "minimum": 0, "maximum": 5000,
                       "description": "Postings to skip, for the next page. Default: 0."}}},
        "annotations": {"title": "Search jobs in Europe", **_READS},
    },
    {
        "name": "get_job",
        "title": "Read one job posting",
        "description": (
            "Returns one posting in full by the id search_jobs gave: the employer's text, the pay if stated, when it was "
            "posted, when it was last seen open, and the link to apply on the employer's site."),
        "inputSchema": {"type": "object", "additionalProperties": False, "required": ["id"], "properties": {
            "id": {"type": "string", "pattern": "^([A-Z]{2}|remote)-[0-9A-Za-z]{1,64}$",
                   "description": "The posting's id, such as DE-3fe47d3cf15888a5."}}},
        "annotations": {"title": "Read one job posting", **_READS},
    },
    {
        "name": "compare_countries",
        "title": "Compare countries for a job",
        "description": (
            "Compares European countries for one of 119 common jobs, seen from Italy: average net yearly pay of that kind "
            "of work, what it buys at Italian prices, open postings and the share written in English or Italian. Pay is "
            "Eurostat's, for the group of occupations the job belongs to and for 2022; it is not an offer. For postings, "
            "use search_jobs."),
        "inputSchema": {"type": "object", "additionalProperties": False, "required": ["job"], "properties": {
            "job": {"type": "string", "minLength": 2, "maxLength": 120,
                    "description": "A job title in English or Italian, such as \"nurse\" or \"cameriere\"."}}},
        "annotations": {"title": "Compare countries for a job", **_READS},
    },
]


class ToolError(Exception):
    """Something the assistant can put right, or should tell the person."""


class Cancelled(Exception):
    """The client no longer wants the answer."""


class Asked:
    """One request: where to say how it is going, and whether it is still wanted."""

    def __init__(self, tell: Callable[[str], None] = lambda _: None, dropped: Callable[[], bool] = lambda: False) -> None:
        self._tell, self._dropped = tell, dropped

    def step(self, what: str = "") -> None:
        if self._dropped():
            raise Cancelled
        if what:
            self._tell(what)


def plain(text: str) -> str:
    """Lowercase, no accents, words apart by one space: how a name is compared with another."""
    folded = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss").replace("ø", "o").replace("ł", "l"))
    return " ".join(re.sub(r"[^\w']+", " ", "".join(c for c in folded if not unicodedata.combining(c))).split())


def city_names(city: str) -> set[str]:
    asked = plain(city)
    return next((names for names in CITIES if asked in names), {asked})


def _known(said: dict[str, Any]) -> dict[str, Any]:
    """Without what there is nothing to say of."""
    return {k: v for k, v in said.items() if v not in (None, "", [], {})}


class Tools:
    def __init__(self, feed: PublicFeed, esco_dir: Path, today: Callable[[], date] = date.today) -> None:
        self.feed = feed
        self.engine = Engine(esco_dir, feed.folder)
        self._today = today
        self._loaded: tuple[str, ...] = ()       # the lists the engine holds
        self._unread: list[str] = []             # those of them that could not be fetched
        self._last: tuple[Any, dict[str, Any]] | None = None     # the last search, for its next page

    # ------------------------------------------------------------ search

    def search_jobs(self, given: dict[str, Any], asked: Asked) -> dict[str, Any]:
        limit, offset = given.get("limit", 10), given.get("offset", 0)
        self._refresh(asked)
        key = {k: v for k, v in given.items() if k not in ("limit", "offset")}
        if self._last is None or self._last[0] != key:
            self._last = (key, self._search(key, asked))
        found = self._last[1]
        rows = found["rows"][offset:offset + limit]
        anywhere = "" if all(r["country"] for r in rows) else (
            "A remote posting with no country may hire only in some: get_job gives the text, which says so.")
        return _known({
            "read_as": found["read_as"],
            "other_jobs_it_may_mean": found["others"],
            "feed": {"date": self.feed.date, "postings": self.feed.index.get("postings")},
            "found": len(found["rows"]),
            "found_by_country": dict(Counter(r["country"] or "remote" for r in found["rows"]).most_common()),
            "left_out": found["left_out"],
            "notes": [n for n in (*found["notes"], anywhere, self.feed.stale) if n],
            "showing": f"{offset + 1} to {offset + len(rows)}" if rows else "",
            "jobs": [self._job(r) for r in rows],
            "open_in_app": found["link"],
        }) | {"found": len(found["rows"])}

    def _refresh(self, asked: Asked) -> None:
        asked.step("Looking for the latest feed" if self.feed.due else "")
        if self.feed.refresh() or self.engine.feed_dir != self.feed.folder:
            self.engine.feed_dir = self.feed.folder
            self._loaded, self._last = (), None

    def _search(self, given: dict[str, Any], asked: Asked) -> dict[str, Any]:
        engine, notes = self.engine, []
        countries = self._countries(given)
        engine.load_esco(engine._packed_languages())        # the title may be in any language
        codes, others, exact = self._read(given["job"])
        if not exact:
            notes.append(f"\"{given['job']}\" is no occupation's name: the closest one was searched.")
        level = detect_seniority(given["job"])
        engine.configure({
            "countries": countries, "remote": given.get("remote", "any") != "no", "occupations": codes, "ui": "en",
            # "Java developer": the language in the title is a skill, whether or not it is repeated among them.
            "languages": given.get("languages"), "skills": [*(given.get("skills") or []), *stack.words_in(given["job"])],
            "years": given.get("years_experience", YEARS[level])})
        self._load(countries, asked)
        if self._unread:
            notes.append(f"The postings of {', '.join(self._unread)} could not be fetched and are not counted.")
        texts = engine.texts_wanted()
        if texts:
            asked.step("Reading the texts of the likely ones")
            missing = set(self.feed.fetch_texts(texts))
            missing |= set(engine.load_texts([n for n in texts if n not in missing])["missing"])
            if missing:
                notes.append("Some postings' texts could not be fetched: those are judged by their title and place alone.")
        step: dict[str, Any] = {"done": not engine.named, "named": not engine.named}
        asked.step("Scoring them")
        while not step["done"] and not step["named"]:
            asked.step()
            step = engine.score(BATCH)
        rows, left_out = self._sift(given)
        return {"rows": rows, "left_out": left_out, "notes": notes, "read_as": self._name(codes[0]), "others": others,
                "link": self._link(given["job"], countries)}

    def _countries(self, given: dict[str, Any]) -> list[str]:
        here = self.feed.countries
        said = {k: [SAME_COUNTRY.get(c.upper(), c.upper()) for c in given.get(k, [])] for k in ("countries", "exclude_countries")}
        if strange := [c for c in said["countries"] if c not in here]:
            raise ToolError(f"No postings from {', '.join(strange)}. The feed covers {', '.join(sorted(here))}.")
        left = [c for c in said["countries"] or here if c not in said["exclude_countries"]]
        if not left:
            raise ToolError("Every country asked for is also excluded.")
        return left

    def _name(self, code: str) -> str:
        esco = self.engine._loaded()
        found = esco.find(code)
        return esco.name(found, "en") if found is not None else code

    def _read(self, job: str) -> tuple[list[str], list[str], bool]:
        """The occupations a title is searched as, the other ones it could mean, and whether it is a name of one. The
        list of common jobs comes first: a "nurse" is the one for general care, and ESCO alone would not say so."""
        if (listed := self._listed(job)) and listed[0][0] == 100:
            esco, common = self.engine._loaded(), listed[0][1]
            named = [m.occupation for m in esco.classify(str(common.get("search", {}).get("en", "")))][:1]
            codes = [c for c in common.get("codes", []) if esco.find(c) is not None]
            codes = codes or [esco.occupations[o].code for o in named]
            if codes:
                return codes[:MAX_OCCUPATIONS], [], True
        found = self.engine.find(job)
        if found:
            return [found[0]["code"]], [o["name"] for o in found[1:]], bool(found[0]["exact"])
        near = [common["en"][1] for _, common in listed][:8] or self._holding(job)
        raise ToolError(f"\"{job}\" is not a job title the European list of occupations (ESCO) knows. "
                        + (f"Titles it does know: {', '.join(near)}." if near else "Another name for the job, or its English one, may be."))

    def _holding(self, job: str) -> list[str]:
        """Occupations with a word of the title in their name: for "engineer", those with an engineer in them."""
        esco, words = self.engine._loaded(), set(plain(job).split())
        names = [esco.name(o, "en") for o in range(len(esco.occupations))]
        return sorted((n for n in names if words & set(plain(n).split())), key=lambda n: (len(n.split()), n))[:8]

    def _listed(self, job: str) -> list[tuple[int, dict[str, Any]]]:
        """The common jobs a title names, the surest first: 100 for a name, less for the beginning of its words."""
        whole = plain(job)
        words, found = whole.split(), []
        for common in self.feed.where().get("jobs", []):
            names = [plain(n) for n in (common["en"][1], common["it"][1], *common.get("also", []))]
            if whole in names:
                found.append((100, common))
            elif words and any(all(any(w.startswith(a) for w in name.split()) for a in words) for name in names):
                found.append((50, common))
        return sorted(found, key=lambda f: -f[0])

    def _load(self, countries: list[str], asked: Asked) -> None:
        shards = self.engine.shards([*countries, *(["remote"] if "remote" in self.feed.index["countries"] else [])])
        if tuple(shards) == self._loaded and not self._unread:
            return
        asked.step(f"Reading the postings of {len(countries)} {'country' if len(countries) == 1 else 'countries'}")
        missing = self.feed.fetch_shards(shards)
        self._unread = missing + self.engine.load_feed([s for s in shards if s not in missing])["missing"]
        self._loaded = tuple(shards)

    def _sift(self, given: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, int]]:
        """The postings that answer the question, and how many fit the job but not the person or the filters.

        What a posting requires counts against somebody only if the assistant said what they have."""
        excuse = {g for g, said in (("language", "languages"), ("experience", "years_experience")) if not given.get(said)}
        cities = city_names(given["city"]) if given.get("city") else set()
        left: Counter[str] = Counter()
        rows = []
        for row in self.engine.results(everything=True):
            gates = set(row["gates"])
            if row["score"] < REVIEW_AT or (row["verdict"] == "reject" and not gates):
                continue
            if gates - excuse:
                left[next((why for gate, why in LEFT_OUT.items() if gate in gates - excuse), "excluded")] += 1
                continue
            text = str(self.engine.postings[row["id"]].get("description", ""))
            row["written_in"] = detect_language(text, unsure="") if text else ""
            row["age"] = self._age(row)
            annual = max((v for v in ((row["pay"] or {}).get(k) for k in ("annual_low_eur", "annual_high_eur")) if v), default=0)
            why_not = (
                "another city" if cities and not self._in(cities, row["location"]) else
                "not fully remote" if given.get("remote") == "only" and row["remote"] != "remote" else
                "remote" if given.get("remote") == "no" and row["remote"] == "remote" else
                "text not in those languages, or not in the feed" if given.get("written_in")
                and row["written_in"] not in given["written_in"] else
                "lower pay, or none stated" if annual < given.get("min_pay_eur", 0) else
                "older" if row["age"] is not None and row["age"] > given.get("posted_within_days", row["age"]) else "")
            if why_not:
                left[why_not] += 1
            else:
                rows.append(row)
        # Among equals no employer takes the whole page, and the newest go first.
        rows.sort(key=lambda r: (-r["score"], r["age"] if r["age"] is not None else 9999, r["company"].lower(), r["id"]))
        turn: Counter[tuple[int, str]] = Counter()
        order = {}
        for r in rows:
            order[r["id"]] = turn[(r["score"], r["company"])]
            turn[(r["score"], r["company"])] += 1
        rows.sort(key=lambda r: (-r["score"], order[r["id"]]))
        return rows, dict(left.most_common())

    @staticmethod
    def _in(cities: set[str], location: str) -> bool:
        place = f" {plain(location)} "
        return any(f" {plain(c)} " in place for c in cities)

    def _age(self, posting: dict[str, Any]) -> int | None:
        for day in (posting.get("posted") or posting.get("posted_at"), posting.get("first_seen")):
            try:
                return max(0, (self._today() - date.fromisoformat(str(day)[:10])).days)
            except ValueError:
                continue
        return None

    def _job(self, row: dict[str, Any]) -> dict[str, Any]:
        asks = [self._asks(g) for g in self.engine.scores[row["id"]][0].breakdown.get("gates", [])]
        return _known({
            "id": f"{row['country'] or 'remote'}-{row['id']}", "title": row["title"], "company": row["company"],
            "location": self._place(row), "country": row["country"],
            "remote": row["remote"] if row["remote"] != "unknown" else "",
            **self._pay(row["pay"], row["country"]), "posted_days_ago": row["age"], "match": row["score"], "skills_found": row["skills"],
            "asks": asks, "written_in": row["written_in"], "url": row["url"]})

    @staticmethod
    def _place(posting: dict[str, Any]) -> str:
        """"Amsterdam, nl" is how one kind of board writes it: the country is said beside it."""
        return re.sub(rf",\s*{posting.get('country') or '-'}$", "", str(posting.get("location") or ""), flags=re.I)

    @staticmethod
    def _asks(gate: dict[str, Any]) -> str:
        """"requires German at ~C1 (profile: none)" without the profile nobody gave."""
        return re.sub(r"\s*\(profile: [^)]*\)$", "", str(gate["reason"])).replace("~", "about ")

    @staticmethod
    def _pay(pay: dict[str, Any] | None, country: str) -> dict[str, Any]:
        if not pay:
            return {}
        label = Pay(currency=str(pay.get("currency") or ""), low=pay.get("low"), high=pay.get("high"),
                    period=str(pay.get("period") or "year"), source="").label()
        annual = [v for v in (pay.get("annual_low_eur"), pay.get("annual_high_eur")) if v]
        same = worth(country, pay.get("annual_low_eur"), pay.get("annual_high_eur"), str(pay.get("basis") or ""))
        return {"pay": " ".join(filter(None, (label, pay.get("basis")))), "pay_eur_a_year": sorted(set(annual)),
                "gross_pay_in_italy_that_buys_the_same_eur": sorted({same["low"], same["high"]}) if same else None}

    def _link(self, job: str, countries: list[str]) -> str:
        to = f"&to={countries[0]}" if len(countries) == 1 else ""
        return f"{self.feed.site}app/?lang=en#job={quote(job)}{to}"

    # -------------------------------------------------------------- read

    def get_job(self, given: dict[str, Any], asked: Asked) -> dict[str, Any]:
        self._refresh(asked)
        shard, _, job_id = given["id"].partition("-")
        if shard not in self.feed.index.get("countries", {}) or self.feed.fetch_shards([shard]):
            raise ToolError(f"The postings of {shard} are not in the feed or could not be fetched.")
        listed = (read_json_gz(self.feed.folder / f"jobs-{shard}.json.gz") or {}).get("jobs", [])
        posting = next((p for p in listed if p.get("id") == job_id), None)
        if posting is None:
            raise ToolError(f"No posting {given['id']} in the feed of {self.feed.date}: the employer has taken it down, "
                            "or the id is not one search_jobs gave.")
        text, cut = str(posting.get("description") or ""), bool(posting.get("description_cut"))
        if not text and type(posting.get("text_in")) is int and not self.feed.fetch_texts([posting["text_in"]]):
            kept = (read_json_gz(self.feed.folder / "texts" / f"{posting['text_in']}.json.gz") or {}).get("texts", {})
            text, cut = str(kept.get(job_id, {}).get("text", "")), bool(kept.get(job_id, {}).get("cut"))
        fresh = posting.get("fresh") or {}
        return _known({
            "id": given["id"], "title": posting.get("title"), "company": posting.get("company"),
            "location": self._place(posting), "country": posting.get("country"),
            "remote": posting.get("remote") if posting.get("remote") != "unknown" else "",
            **self._pay(posting.get("pay"), str(posting.get("country") or "")), "posted": posting.get("posted_at"), "posted_days_ago": self._age(posting),
            "last_seen_open": posting.get("verified"), "signs_it_may_be_stale": fresh.get("flags"),
            "text_by_the_employer": text,
            "notes": [n for n in ("The text is cut here: the rest is on the employer's page." if cut else "",
                                  "" if text else "The feed has no text of this posting: it is on the employer's page.",
                                  self.feed.stale) if n],
            "url": posting.get("url")})

    # ----------------------------------------------------------- compare

    def compare_countries(self, given: dict[str, Any], asked: Asked) -> dict[str, Any]:
        self._refresh(asked)
        data = self.feed.where()
        if not data.get("jobs"):
            raise ToolError("The figures to compare countries are not on the site at the moment.")
        listed = self._listed(given["job"])
        if not listed or (listed[0][0] < 100 and len(listed) > 1):
            near = ", ".join(job["en"][1] for _, job in listed[:8])
            raise ToolError(f"\"{given['job']}\" is not one of the {len(data['jobs'])} jobs countries are compared for. "
                            + (f"Close to it: {near}." if near else "search_jobs counts postings per country for any job."))
        job = listed[0][1]
        groups = {c: v["groups"].get(job["group"], {}) for c, v in data["countries"].items()}
        rows = []
        for code, cell in job["in"].items():
            pay = groups.get(code, {})
            rows.append(_known({
                "country": code, "points": cell.get("p"), "average_net_pay_eur": pay.get("net"),
                "worth_at_italian_prices_eur": pay.get("worth"),
                "worth_compared_with_italy_percent": pay.get("vs") if code != HOME else None,
                "open_postings": cell["n"], "written_in_english_or_italian_percent": cell.get("r"),
                "median_pay_stated_in_postings_eur": (cell.get("m") or [0, None])[1],
                "eu_citizens_need_a_permit": True if code not in data.get("free", []) else None}))
        rows.sort(key=lambda r: (-r.get("points", -1), -r["open_postings"]))
        return _known({
            "job": job["en"][1], "in_italian": job["it"][1],
            "best_country": job.get("best") or "none",
            "countries": rows,
            "how_to_read": [n for n in (
                f"Pay is the average take-home pay of the group of occupations this job is in, {data.get('year')}, from "
                "Eurostat: a single person without children, full time.",
                "Managers are compared as professionals: Italy counts far fewer managers than the others."
                if job["group"] in data.get("stand_in", {}) else "",
                "Open postings are those whose title names this job and no other; search_jobs also finds less clear ones.",
                "Points, out of 100: half what the pay buys, three tenths the open postings, two tenths how many are in "
                "English or Italian. Only countries with 8 postings or more where EU citizens need no permit have them.",
                "" if job.get("best") else "No country is recommended: too few postings, or none where the pay is worth more than in Italy.",
                "The title has to be recognised in many countries before this work can start." if job.get("regulated") else "",
                self.feed.stale) if n],
            "feed": {"date": data.get("generated")},
            "page": f"{self.feed.site}where/#{job['en'][0]}"})
