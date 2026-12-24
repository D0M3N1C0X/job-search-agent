"""What stands between a person and more jobs: the languages and the papers and tools that postings ask for.

A search shows what fits. The same postings say what would make more of them fit, and this module counts it: which
language opens the most jobs, and which licence, certificate or program the postings keep naming that the person
has not said they have. Nothing is inferred from the job itself: every figure is a number of postings, and the page
can list them.

`jsa/data/requirements.json` holds the papers and tools, in the words postings use for them in each language.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .models import canonical
from .score import CEFR, LANGUAGES, _matches

DATA = Path(__file__).resolve().parent / "data" / "requirements.json"
SPEAKS = "B1"               # from this level on, a posting written in the language is one the person can read and answer
MOST_LANGUAGES = 4
MOST_ASKED = 12
LEAST_POSTINGS = 5          # fewer postings than this say nothing about a job
LEAST_EMPLOYERS = 3         # one employer's template is not what the market asks for
LEAST_SHARE = 0.05
PER_EMPLOYER = 10           # postings of one employer that weigh in the order: a chain hiring 300 is one voice

_REASON = re.compile(r"requires (.+?) at ~(\w+) \(profile: (.+?)\)")
_CODES = {names[0].lower(): code for code, names in LANGUAGES.items()} | {code: code for code in LANGUAGES}


def language_asked(reason: str) -> tuple[str, str] | None:
    """The language and level a language gate names: "requires German at ~C1 (profile: none)" is ("de", "C1")."""
    m = _REASON.match(reason)
    code = _CODES.get(m[1].lower()) if m else None
    return (code, m[2]) if m and code else None


def speaks(level: str) -> bool:
    return level in CEFR and CEFR.index(level) >= CEFR.index(SPEAKS)


class Requirements:
    """The papers and tools of the data file, and which of them a text names."""

    def __init__(self, listed: list[dict[str, Any]] | None = None) -> None:
        self.listed = listed if listed is not None else json.loads(DATA.read_text(encoding="utf-8"))["requirements"]
        self._of: dict[str, str] = {}
        for r in self.listed:
            self._of.update({canonical(t): r["id"] for t in r["terms"]})
            self._of.update({canonical(t): "" for t in r.get("not", ())})
        self._terms = list(self._of)

    def named(self, text: str) -> set[str]:
        """The ids of the requirements a text names."""
        return {self._of[t] for t in _matches(self._terms, canonical(text))} - {""}

    def held(self, skills: Iterable[str]) -> set[str]:
        """The ids of those a person's skills cover: a name as this file writes it, or any of its terms."""
        said = [str(s) for s in skills]
        names = {canonical(s) for s in said}
        return {r["id"] for r in self.listed if canonical(r["it"]) in names or canonical(r["en"]) in names}.union(
            *(self.named(s) for s in said))

    def name(self, ident: str, language: str) -> str:
        """The requirement's name, in Italian or in English."""
        return next(str(r["it" if language == "it" else "en"]) for r in self.listed if r["id"] == ident)


class Gaps:
    """The count, one posting at a time. `languages` and `asked` read it."""

    def __init__(self, requirements: Requirements, levels: dict[str, str], skills: Iterable[str] = (),
                 has: Iterable[str] = ()) -> None:
        self.requirements = requirements
        self.levels = levels
        self.held = requirements.held(skills)
        self.has = set(has)
        self.written: dict[str, list[str]] = defaultdict(list)
        self.blocked: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.countries: dict[str, Counter[str]] = defaultdict(Counter)
        self.read = 0
        self._postings: dict[str, list[str]] = defaultdict(list)
        self._employers: dict[str, Counter[str]] = defaultdict(Counter)
        self._all: Counter[str] = Counter()

    def shown(self, job_id: str, posting: dict[str, Any], language: str) -> None:
        """A posting the list shows: the language it is written in, and what its text names. One without its text, of
        which only the title is known, says neither."""
        text = str(posting.get("description") or "")
        if not text:
            return
        if language in LANGUAGES and not speaks(self.levels.get(language, "")):
            self.written[language].append(job_id)
            self.countries[language][str(posting.get("country", ""))] += 1
        employer = str(posting.get("company", "")).casefold()
        self.read += 1
        self._all[employer] += 1
        for ident in self.requirements.named(text):
            self._postings[ident].append(job_id)
            self._employers[ident][employer] += 1

    def set_aside(self, job_id: str, posting: dict[str, Any], gates: list[dict[str, Any]]) -> bool:
        """A posting left out of the list. It counts when one language is all that stands in its way."""
        asked = {language_asked(str(g.get("reason", ""))) if g.get("gate") == "language" else None for g in gates}
        if len(asked) != 1 or None in asked:
            return False
        [(code, level)] = [a for a in asked if a]
        self.blocked[code].append((level, job_id))
        self.countries[code][str(posting.get("country", ""))] += 1
        return True

    def languages(self) -> list[dict[str, Any]]:
        """The languages that would open the most jobs, first. `written` are postings the list shows, in a language the
        person did not say they read; `asked` are those left out because they ask for it, at `level` for most."""
        out = []
        for code in self.written.keys() | self.blocked.keys():
            asked = [job_id for _, job_id in self.blocked[code]]
            level = Counter(level for level, _ in self.blocked[code]).most_common(1)
            out.append({"code": code, "have": self.levels.get(code, ""), "level": level[0][0] if level else "",
                        "written": self.written[code], "asked": asked,
                        "countries": [c for c, _ in self.countries[code].most_common(3) if c]})
        out.sort(key=lambda g: (-len(g["written"]) - len(g["asked"]), g["code"]))
        return [g for g in out if len(g["written"]) + len(g["asked"]) >= LEAST_POSTINGS][:MOST_LANGUAGES]

    def asked(self, language: str) -> list[dict[str, Any]]:
        """The papers and tools named most often that are not among the person's skills, first. Those the person said
        they have, one by one, are there too, marked: the page lets them take that back."""
        weight = sum(min(n, PER_EMPLOYER) for n in self._all.values())
        out = []
        for ident, ids in self._postings.items():
            by = self._employers[ident]
            share = sum(min(n, PER_EMPLOYER) for n in by.values()) / weight
            if ident not in self.held and len(ids) >= LEAST_POSTINGS and len(by) >= LEAST_EMPLOYERS and share >= LEAST_SHARE:
                out.append((share, {"id": ident, "name": self.requirements.name(ident, language), "ids": ids,
                                    "have": ident in self.has}))
        ranked = [g for _, g in sorted(out, key=lambda x: (-x[0], x[1]["id"]))]
        lacked = [g["id"] for g in ranked if not g["have"]][:MOST_ASKED]
        return [g for g in ranked if g["have"] or g["id"] in lacked]
