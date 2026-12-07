"""Occupations, in any of Europe's languages: what a posting is, and what a CV has been.

Reads the ESCO files in `jsa/data/esco/` (made by `tools/build_esco.py pack`).
Three uses, all deterministic:

* `classify(title)` names the ESCO occupation a job title is, from the longest
  run of its words that is a name of an occupation in any loaded language:
  "Senior Personalreferent (m/w/d)" and "HR Officer" are the same occupation.
* `suggest(profile)` ranks the occupations a CV points to, from its job titles
  and the skills it names, each with the words that earned it.
* `track_for(...)` writes a positioning track for chosen occupations: their
  names in every language the search covers as titles, their essential and
  optional skills as keywords. It is a track like any hand-written one, so the
  scorer and its explanations are unchanged.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .feed import read_json_gz
from .models import canonical, normalize_title

DATA_DIR = Path(__file__).resolve().parent / "data" / "esco"

# The languages a country's postings are written in, as ESCO names them. English everywhere is added by callers.
COUNTRY_LANGUAGES: dict[str, tuple[str, ...]] = {
    "AT": ("de",), "BE": ("nl", "fr", "de"), "BG": ("bg",), "CH": ("de", "fr", "it"), "CY": ("el",),
    "CZ": ("cs",), "DE": ("de",), "DK": ("da",), "EE": ("et",), "ES": ("es",), "FI": ("fi", "sv"),
    "FR": ("fr",), "GB": ("en",), "GR": ("el",), "HR": ("hr",), "HU": ("hu",), "IE": ("en", "ga"),
    "IS": ("is",), "IT": ("it",), "LI": ("de",), "LT": ("lt",), "LU": ("fr", "de"), "LV": ("lv",),
    "MT": ("mt",), "NL": ("nl",), "NO": ("no",), "PL": ("pl",), "PT": ("pt",), "RO": ("ro",),
    "SE": ("sv",), "SI": ("sl",), "SK": ("sk",), "UA": ("uk",),
}
# A skill that one occupation in twenty asks for ("work in teams", "English") says nothing about which one.
GENERIC_SHARE = 0.05
KEYWORD_MAX_WORDS = 4
# A skill (as against knowledge) is named by what one does, "manage employee grievances": postings rarely
# write it so. Its short names ("HR policy", "debugging") are kept.
SKILL_MAX_WORDS = 2
TITLE_MAX_WORDS = 8
_GENDER = re.compile(r"\b(?:m w d|w m d|m f d|f m d|f m x|m f x|h f|f h|m w|m f|w m|d f m|all genders?)\b")


def _stem(phrase: str) -> str:
    """A plain plural off every word of four letters or more: 'dashboards' meets 'dashboard'."""
    return " ".join(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in phrase.split())


def ngrams(text: str, longest: int) -> Iterable[str]:
    """Every run of one to `longest` words of an already canonical text."""
    words = text.split()
    for n in range(1, longest + 1):
        for start in range(len(words) - n + 1):
            yield " ".join(words[start:start + n])


def split_label(label: str) -> list[str]:
    """'Personalreferent/Personalreferentin' -> both; ESCO writes gendered forms with a slash."""
    return [part.strip() for part in label.split("/") if part.strip()]


def title_key(text: str) -> str:
    """The form both a job title and an occupation's name take before they are compared."""
    return " ".join(_GENDER.sub(" ", normalize_title(text).replace("/", " ")).split())


@dataclass(frozen=True)
class Occupation:
    index: int
    uuid: str
    code: str          # ESCO's own code, e.g. 2423.3
    isco: str          # the ISCO-08 unit group, e.g. 2423
    parent: int        # position of the broader ESCO occupation, -1 when it hangs from an ISCO group
    essential: tuple[int, ...]
    optional: tuple[int, ...]

    @property
    def uri(self) -> str:
        return "http://data.europa.eu/esco/occupation/" + self.uuid


@dataclass
class Match:
    occupation: int
    label: str          # the name that matched, as compared
    words: int          # how many of the title's words it covers
    title_words: int
    preferred: bool

    @property
    def confidence(self) -> float:
        return round(self.words / max(1, self.title_words), 2)


@dataclass
class Suggestion:
    occupation: int
    score: float
    titles: list[tuple[str, str]] = field(default_factory=list)    # (CV title, name it matched)
    skills: list[str] = field(default_factory=list)


class Esco:
    def __init__(self, core: dict[str, Any], names: dict[str, dict[str, Any]], index: dict[str, Any]):
        self.index = index
        self.languages = tuple(sorted(names))
        self.occupations = [Occupation(i, row[0], row[1], row[2], row[3], tuple(row[4]), tuple(row[5]))
                            for i, row in enumerate(core["occupations"])]
        self.skill_types = [row[1] for row in core["skills"]]
        self.groups: list[str] = core["groups"]
        self.names = names
        uses = [0] * len(self.skill_types)
        for occ in self.occupations:
            for s in set(occ.essential + occ.optional):
                uses[s] += 1
        limit = max(3, GENERIC_SHARE * len(self.occupations))
        self.generic = {s for s, n in enumerate(uses) if n > limit}
        self._titles: dict[str, list[tuple[int, bool]]] | None = None
        self._skills: dict[str, set[int]] | None = None
        self._by_uuid = {o.uuid: o.index for o in self.occupations}
        self._by_isco: dict[str, list[int]] = {}
        for occ in self.occupations:
            self._by_isco.setdefault(occ.isco, []).append(occ.index)

    @classmethod
    def load(cls, languages: Iterable[str] | None = None, directory: Path | None = None) -> Esco | None:
        """The packed ESCO files, with the names of these languages (all packed ones by default); None if absent."""
        directory = directory or DATA_DIR
        try:
            index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        core = read_json_gz(directory / "core.json.gz")
        if not isinstance(core, dict) or not core.get("occupations"):
            return None
        available = sorted(n[len("labels-"):-len(".json.gz")] for n in index.get("files", {}) if n.startswith("labels-"))
        wanted = [lang for lang in (languages or available) if lang in available]
        names = {lang: data for lang in wanted
                 if isinstance(data := read_json_gz(directory / f"labels-{lang}.json.gz"), dict)}
        return cls(core, names, index)

    # ------------------------------------------------------------ names

    def name(self, occupation: int, language: str = "en") -> str:
        """The preferred name, in this language if it has one, else in English, else in any."""
        for lang in (language, "en", *self.languages):
            names = self.names.get(lang, {}).get("occupations", [])
            if occupation < len(names) and names[occupation]:
                return str(split_label(names[occupation][0])[0])
        return self.occupations[occupation].code

    def labels(self, occupation: int, languages: Iterable[str] | None = None) -> list[str]:
        """Every name of an occupation in these languages, gendered forms apart, preferred ones first."""
        out: list[str] = []
        for lang in languages or self.languages:
            for label in self.names.get(lang, {}).get("occupations", [])[occupation:occupation + 1]:
                for text in label:
                    out += [part for part in split_label(text) if part not in out]
        return out

    def skill_labels(self, skill: int, languages: Iterable[str] | None = None) -> list[str]:
        out: list[str] = []
        for lang in languages or self.languages:
            for label in self.names.get(lang, {}).get("skills", [])[skill:skill + 1]:
                out += [text for text in label if text not in out]
        return out

    def group_name(self, isco: str, language: str = "en") -> str:
        for lang in (language, "en"):
            names = self.names.get(lang, {}).get("groups", [])
            if isco in self.groups and self.groups.index(isco) < len(names) and names[self.groups.index(isco)]:
                return str(names[self.groups.index(isco)])
        return isco

    def find(self, key: str) -> int | None:
        """An occupation by its ESCO code ("2423.3"), UUID or URI."""
        key = key.strip().rsplit("/", 1)[-1]
        if key in self._by_uuid:
            return self._by_uuid[key]
        return next((o.index for o in self.occupations if o.code == key), None)

    # ------------------------------------------------------------ what a title is

    def _title_index(self) -> dict[str, list[tuple[int, bool]]]:
        if self._titles is None:
            index: dict[str, list[tuple[int, bool]]] = {}
            for lang in self.languages:
                for occ, label in enumerate(self.names[lang].get("occupations", [])):
                    for rank, text in enumerate(label):
                        for part in split_label(text):
                            key = title_key(part)
                            if len(key) < 3 or len(key.split()) > TITLE_MAX_WORDS:
                                continue
                            entries = index.setdefault(key, [])
                            if all(o != occ for o, _ in entries):
                                entries.append((occ, rank == 0))
            self._titles = index
        return self._titles

    def classify(self, title: str) -> list[Match]:
        """The occupations a job title names, best first: the longest run of its words that is a name of one."""
        words = title_key(title).split()
        index = self._title_index()
        for n in range(min(len(words), TITLE_MAX_WORDS), 0, -1):
            found: list[Match] = []
            for start in range(len(words) - n + 1):
                phrase = " ".join(words[start:start + n])
                for occ, preferred in index.get(phrase, []):
                    if all(m.occupation != occ for m in found):
                        found.append(Match(occ, phrase, n, len(words), preferred))
            if found:
                return sorted(found, key=lambda m: (not m.preferred, self.occupations[m.occupation].code))
        return []

    def proximity(self, a: int, b: int) -> float:
        """1 for the same occupation, then by how much of the ISCO code and the ESCO tree they share."""
        if a == b:
            return 1.0
        oa, ob = self.occupations[a], self.occupations[b]
        if oa.parent == b or ob.parent == a:
            return 0.9
        for digits, value in ((4, 0.75), (3, 0.5), (2, 0.25)):
            if oa.isco[:digits] == ob.isco[:digits] and len(oa.isco) >= digits:
                return value
        return 0.0

    def siblings(self, occupation: int) -> list[int]:
        """The other occupations of the same ISCO unit group, its own narrower ones apart."""
        return [o for o in self._by_isco.get(self.occupations[occupation].isco, [])
                if o != occupation and self.occupations[o].parent != occupation]

    def children(self, occupation: int) -> list[int]:
        return [o.index for o in self.occupations if o.parent == occupation]

    def skills_named(self, text: str) -> dict[int, str]:
        """The skills a canonical text names, generic ones left out, each with the words that named it."""
        if self._skills is None:
            index: dict[str, set[int]] = {}
            for skill in range(len(self.skill_types)):
                for key in self.keywords([skill], self.languages):
                    index.setdefault(_stem(key), set()).add(skill)
            self._skills = index
        found: dict[int, str] = {}
        for phrase in ngrams(text, KEYWORD_MAX_WORDS):
            for skill in self._skills.get(_stem(phrase), ()):
                found.setdefault(skill, phrase)
        return found

    def keywords(self, skills: Iterable[int], languages: Iterable[str]) -> list[str]:
        """Skill names short enough to appear in a posting as written, generic skills left out."""
        langs = list(languages)
        out: list[str] = []
        for skill in skills:
            if skill in self.generic:
                continue
            longest = KEYWORD_MAX_WORDS if self.skill_types[skill] == "knowledge" else SKILL_MAX_WORDS
            for label in self.skill_labels(skill, langs):
                key = canonical(label)
                if len(key) >= 3 and len(key.split()) <= longest and key not in out:
                    out.append(key)
        return out


# ---------------------------------------------------------------- a CV, read as occupations


def _cv_titles(profile: dict[str, Any]) -> list[tuple[str, float]]:
    """The job titles a profile claims, with a weight: what it targets and its latest role weigh most."""
    titles: list[tuple[str, float]] = []
    for title in (profile.get("preferences", {}).get("target_titles") or []):
        titles.append((str(title), 1.2))
    for part in str(profile.get("identity", {}).get("headline", "")).split("|"):
        if part.strip():
            titles.append((part.strip(), 1.0))
    weight = 1.0
    for role in profile.get("experience", []):
        if role.get("title"):
            titles.append((str(role["title"]), weight))
            weight = max(0.3, weight * 0.75)
    return titles


def _cv_text(profile: dict[str, Any]) -> str:
    parts: list[str] = [str(s) for s in profile.get("summaries", {}).values()]
    for group in profile.get("skill_groups", {}).values():
        parts += [str(item) for item in group.get("items", [])]
    projects = profile.get("projects") or {}
    items = projects.get("items", []) if isinstance(projects, dict) else projects
    for role in [*profile.get("experience", []), *items]:
        if not isinstance(role, dict):
            continue
        parts += [str(role.get("title", "")), str(role.get("stack", ""))]
        parts += [str(b.get("text", "") if isinstance(b, dict) else b) for b in role.get("bullets", [])]
    parts += [str(c) for c in profile.get("certifications", [])]
    return canonical(" \n ".join(parts))


def suggest(esco: Esco, profile: dict[str, Any], limit: int = 8) -> list[Suggestion]:
    """The occupations a CV points to, best first, each with the titles and skills that earned it.

    Titles weigh 65%: each CV title adds its weight times the share of its
    words the occupation's name covers. Skills weigh 35%: two points for an
    essential skill the CV names, one for an optional one, eight points for
    the full share. Generic skills earn nothing.
    """
    found: dict[int, Suggestion] = {}
    title_points: dict[int, float] = {}
    for title, weight in _cv_titles(profile):
        for match in esco.classify(title)[:3]:
            title_points[match.occupation] = title_points.get(match.occupation, 0.0) + weight * match.confidence
            found.setdefault(match.occupation, Suggestion(match.occupation, 0.0)).titles.append((title, match.label))
    names_of = esco.skills_named(_cv_text(profile))
    named = set(names_of)
    for occ in esco.occupations:
        essential = named.intersection(occ.essential)
        optional = named.intersection(occ.optional) - essential
        skill_share = min(1.0, (2 * len(essential) + len(optional)) / 8)
        title_share = min(1.0, title_points.get(occ.index, 0.0))
        if not title_share and len(essential) + len(optional) < 3:
            continue
        entry = found.setdefault(occ.index, Suggestion(occ.index, 0.0))
        entry.score = round(0.65 * title_share + 0.35 * skill_share, 3)
        entry.skills = sorted({names_of[s] for s in essential | optional})
    ranked = sorted(found.values(), key=lambda s: (-s.score, esco.occupations[s.occupation].code))
    return [s for s in ranked if s.score > 0][:limit]


def search_languages(profile: dict[str, Any]) -> list[str]:
    """English, the languages the profile speaks, and those of the countries it searches."""
    langs = ["en"] + [str(lang.get("code", "")) for lang in profile.get("languages", []) if isinstance(lang, dict)]
    for country in profile.get("preferences", {}).get("countries_allowed") or []:
        langs += COUNTRY_LANGUAGES.get(str(country).upper(), ())
    return list(dict.fromkeys(lang for lang in langs if re.fullmatch(r"[a-z]{2}", lang)))


def track_for(esco: Esco, occupations: list[int], languages: Iterable[str],
              base: dict[str, Any] | None = None) -> dict[str, Any]:
    """A positioning track for these occupations, in the shape of tracks.json.

    Titles: the occupations' names and their narrower occupations' (strong),
    the rest of their ISCO unit group (good). Keywords: short names of their
    essential skills (must-have) and optional skills (nice-to-have); the
    knowledge their unit group shares is the domain. `base` lends the parts
    that are about the CV, not the occupation (sections, skill groups).
    """
    langs = list(dict.fromkeys(["en", *languages]))
    main = occupations[0]
    own = list(dict.fromkeys(o for occ in occupations for o in [occ, *esco.children(occ)]))
    near = [o for occ in occupations for o in esco.siblings(occ) if o not in own]
    strong = list(dict.fromkeys(title_key(t) for o in own for t in esco.labels(o, langs) if len(title_key(t)) >= 3))
    good = [t for t in dict.fromkeys(title_key(x) for o in near for x in esco.labels(o, langs))
            if len(t) >= 3 and t not in strong]
    essential = [s for o in occupations for s in esco.occupations[o].essential]
    optional = [s for o in occupations for s in esco.occupations[o].optional]
    group_knowledge = [s for o in [*own, *near] for s in esco.occupations[o].essential
                       if esco.skill_types[s] == "knowledge"]
    must = esco.keywords(essential, langs)
    nice = [k for k in esco.keywords(optional, langs) if k not in must]
    domain = [k for k in esco.keywords(group_knowledge, langs) if k not in must]
    base = base or {}
    slug = re.sub(r"[^a-z0-9]+", "_", canonical(esco.name(main))).strip("_")[:40]
    return {
        "id": f"esco_{slug}",
        "label": esco.name(main).capitalize(),
        "summary_key": base.get("summary_key", ""),
        "sections": base.get("sections", ["summary", "skills", "experience", "projects", "education",
                                          "additional", "languages"]),
        "skill_groups": base.get("skill_groups", []),
        "cover_angle": base.get("cover_angle", ""),
        "titles": {"strong": strong, "good": good, "weak": [], "avoid": []},
        "must_have_any": must,
        "must_have_target": 3,
        "nice_to_have": nice,
        "nice_to_have_target": 4,
        "domain": domain,
        "domain_target": 2,
        "anti": [],
        "esco": {"occupations": [esco.occupations[o].code for o in occupations],
                 "uris": [esco.occupations[o].uri for o in occupations],
                 "languages": langs, "version": esco.index.get("version", ""),
                 "built": esco.index.get("built", "")},
    }
