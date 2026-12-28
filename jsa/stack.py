"""Which programming languages a job is written in, and which ones a person writes.

"Java Developer" and "Python Developer" are one occupation in ESCO, and the tools around the two are the same: Docker, Git
and a cloud are in both postings. The language is what decides, and the title names it. A posting whose title names languages,
none of them the person's, is another job in all but the name; so, less surely, is a developer's posting whose text
names only languages that are not theirs. Someone who lists no language at all is not judged by one.

Frameworks stand for their language: Django is Python, Spring Boot is Java, Angular is JavaScript.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

# How a language is called when the engine explains a score.
NAMES = {
    "java": "Java", "dotnet": ".NET", "python": "Python", "php": "PHP", "javascript": "JavaScript", "cpp": "C++",
    "go": "Go", "ruby": "Ruby", "rust": "Rust", "scala": "Scala", "kotlin": "Kotlin", "android": "Android", "ios": "iOS",
    "flutter": "Flutter", "cobol": "COBOL", "abap": "ABAP", "salesforce": "Salesforce", "servicenow": "ServiceNow",
}
_WRITTEN = (*NAMES.values(), "Spring Boot", "ASP.NET", "C#", "F#", "Django", "FastAPI", "Symfony", "Laravel", "Drupal",
            "Magento", "WordPress", "TypeScript", "React", "React Native", "React.js", "Angular", "AngularJS", "Vue.js",
            "Node.js", "Next.js", "C/C++", "Golang", "Swift", "SwiftUI", "Mainframe")
# Unmistakable wherever they stand, a title or a page of text.
_ANYWHERE = {
    "java": r"\bjava\b(?!\s?script)|\bj2ee\b|\bjee\b|\bspring[ -]?boot\b",
    "dotnet": r"(?<!\w)(?:asp|vb|ado)?\.net\b(?!\w|\.)|\bdotnet\b|(?<!\w)[cf]#(?!\w)",
    "python": r"\bpython\b|\bdjango\b|\bfastapi\b",
    "php": r"\bphp\b|\bsymfony\b|\blaravel\b|\bdrupal\b|\bmagento\b",
    "javascript": r"\bjavascript\b|\btypescript\b|\breact(?:\.?js| native)\b|\bangular(?:js)?\b|\b(?:vue|node|next)\.?js\b",
    "cpp": r"(?<!\w)(?:c/)?c\+\+(?!\w)",
    "go": r"\bgolang\b",
    "ruby": r"\bruby\b",
    "rust": r"(?-i:\bRust\b)",          # the word is what iron does
    "scala": r"\bscala\b",
    "kotlin": r"\bkotlin\b",
    "cobol": r"\bcobol\b",
    "abap": r"\babap\b",
}
# Ordinary words in a text ("react to change", "a mobile phone, Android or not"), a language in a title.
_IN_A_TITLE = {
    "javascript": r"\breact\b|\bfront[ -]?end\b(?! engineering design)(?!.*\bback[ -]?end\b)",
    "android": r"\bandroid\b",
    "ios": r"\bios\b|\bswift(?:ui)?\b(?=.*\b(?:engineer|develop|entwickl|développ|svilupp|desarroll))",
    "flutter": r"\bflutter\b(?! uki)",
    "cobol": r"\bmainframe\b",
    "php": r"\bwordpress\b",
}
# Platforms many jobs are about (sales, support, consulting): a language only for who programs them.
_PLATFORMS = {"salesforce": r"\bsalesforce\b", "servicenow": r"\bservicenow\b"}
_PROGRAMS = re.compile(r"\b(?<!business )(?:develop|entwickl|software|engineer|program|d[ée]velopp|svilupp|desarroll|desenvolv|ontwikkel)", re.I)
# "Go" the language has a capital and no "to market" after it; "GO/TCE" is a French building site.
_GO = re.compile(r"\bGo\b(?![ -]?(?:[Tt]o|[Ll]ive)\b)(?!/TCE)")
# A person's skill is a whole phrase, so the short names can be read too.
_SKILLS = {
    "net": "dotnet", "net core": "dotnet", "net framework": "dotnet", "entity framework": "dotnet", "blazor": "dotnet",
    "spring": "java", "hibernate": "java", "maven": "java", "jakarta ee": "java", "java ee": "java", "flask": "python",
    "pandas": "python", "numpy": "python", "pyspark": "python", "react": "javascript", "vue": "javascript", "node": "javascript",
    "svelte": "javascript", "jquery": "javascript", "nestjs": "javascript", "js": "javascript", "wordpress": "php", "c": "cpp",
    "embedded c": "cpp", "qt": "cpp", "go": "go", "rails": "ruby", "ruby on rails": "ruby", "swift": "ios", "swiftui": "ios",
    "objective c": "ios", "ios": "ios", "android": "android", "jetpack compose": "android", "flutter": "flutter", "dart": "flutter",
    "mainframe": "cobol", "apex": "salesforce", "salesforce": "salesforce", "servicenow": "servicenow",
}
# Who writes the first can answer for the second: Kotlin runs beside Java, and an Android app is written in it.
_NEAR = {"java": {"kotlin"}, "kotlin": {"java", "android"}, "android": {"kotlin"}}

# The occupations whose work is writing code, by ESCO code: software, blockchain, user interface, cloud, IoT, games, web,
# application, embedded, mobile and industrial mobile developers.
WRITE_CODE = frozenset("""
    2512.4 2512.4.1 2512.5 2512.8 2512.9 2513.1 2513.5 2514.2 2514.2.1 2514.2.2 2514.3
""".split())

_TEXT = {k: re.compile(p, re.I) for k, p in _ANYWHERE.items()}
_TITLE = {k: re.compile("|".join(p for p in (_ANYWHERE.get(k), _IN_A_TITLE.get(k)) if p), re.I)
          for k in [*_ANYWHERE, *(k for k in _IN_A_TITLE if k not in _ANYWHERE)]}
_PLATFORM = {k: re.compile(p, re.I) for k, p in _PLATFORMS.items()}
# What a text that names the language has in it for certain: looked for first, a hundred times faster than the pattern.
_HAS = {
    "java": ("java", "j2ee", "jee", "spring"), "dotnet": (".net", "dotnet", "c#", "f#"), "python": ("python", "django", "fastapi"),
    "php": ("php", "symfony", "laravel", "drupal", "magento"), "javascript": ("script", "react", "angular", "js"),
    "cpp": ("c++",), "go": ("golang",), "ruby": ("ruby",), "rust": ("rust",), "scala": ("scala",), "kotlin": ("kotlin",),
    "cobol": ("cobol",), "abap": ("abap",),
}


def written_by(skills: Iterable[str]) -> list[str]:
    """The languages a person writes, by their skills. Empty when they name none.

    Apex is written for Salesforce and nothing else, and JavaScript is what its pages are made of: who lists both is a
    Salesforce developer, and a list of React jobs is not theirs.
    """
    found: set[str] = set()
    apex = False
    for skill in skills:
        short = " ".join(re.sub(r"[.\-_]+", " ", skill.lower()).split())
        found |= {_SKILLS[short]} if short in _SKILLS else set(in_title(skill))
        apex = apex or short == "apex"
    return ["salesforce"] if apex else sorted(found)


@lru_cache(maxsize=16_384)
def in_title(title: str) -> tuple[str, ...]:
    """The languages a title names, in the order of `NAMES`."""
    found = {k for k, p in _TITLE.items() if p.search(title)}
    if _GO.search(title):
        found.add("go")
    if _PROGRAMS.search(title):
        found |= {k for k, p in _PLATFORM.items() if p.search(title)}
    return tuple(k for k in NAMES if k in found)


def words_in(title: str) -> list[str]:
    """The languages and frameworks a job title names, as skills: "java developer" is "Java", "React Developer" is "React".
    "Frontend Developer" names none: which one is for the person to say."""
    out: dict[str, str] = {}
    for key in in_title(title):
        pattern = _GO if key == "go" and _GO.search(title) else _TITLE.get(key) or _PLATFORM[key]
        for match in pattern.finditer(title):
            word = match.group(0)
            if not word.lower().startswith("front"):
                known = next((n for n in _WRITTEN if n.lower() == word.lower()), word)
                out.setdefault(known.lower(), known)
    return list(out.values())


def onto(track: dict[str, Any], skills: Iterable[str]) -> None:
    """Tell a track made from an occupation which languages the person writes, and whether the job is writing code."""
    track["stack"] = written_by(skills)
    track["writes_code"] = not WRITE_CODE.isdisjoint(track["esco"]["occupations"])


def in_text(text: str) -> tuple[str, ...]:
    """The languages a posting's text names, in the order of `NAMES`."""
    low = text.lower()
    return tuple(k for k in NAMES if k in _TEXT and any(has in low for has in _HAS[k]) and _TEXT[k].search(text))


def others(named: Iterable[str], mine: Iterable[str]) -> list[str]:
    """The languages named, when none of them is one of the person's; nothing when one is, or when there is none."""
    known = set(mine)
    known = known.union(*(_NEAR.get(k, set()) for k in known)) if known else known
    named = list(named)
    return named if known and named and known.isdisjoint(named) else []
