"""Dataclasses shared across the pipeline."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from functools import lru_cache
from typing import Any

from .util import html_to_text, now, safe_url

# Application lifecycle. Order matters: it drives the funnel chart.
STATUSES = [
    "shortlisted",   # worth a look, nothing drafted yet
    "drafted",       # CV + cover letter generated
    "ready",         # reviewed by a human, waiting to be sent
    "submitted",     # sent
    "screening",     # recruiter call / assessment
    "interview",     # interview stage(s)
    "offer",
    "rejected",
    "withdrawn",
    "ghosted",       # no reply past the follow-up horizon
]
OPEN_STATUSES = {"shortlisted", "drafted", "ready", "submitted", "screening", "interview"}
CLOSED_STATUSES = {"offer", "rejected", "withdrawn", "ghosted"}

_WS = re.compile(r"\s+")
# An ASCII character as canonical text writes it: letters lower case, digits, "+", "#" and "/" kept, a space for the rest.
_ASCII = "".join(c if c.isalnum() or c in "+#/" else " " for c in map(chr, range(128))).lower()
_NOT_WORD = re.compile(r"[^\w+#/ ]+|_+")
# Latin letters that Unicode does not decompose into a base letter and an accent.
_LETTERS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "Ae", "œ": "oe", "Œ": "Oe",
                          "ß": "ss", "ẞ": "Ss", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th",
                          "ı": "i", "ħ": "h", "Ħ": "H", "ŀ": "l", "Ŀ": "L"})
_NOISE = re.compile(
    r"\b(m/f/d|f/m/d|w/m/d|m/w/d|all genders|remote|hybrid|onsite|full[- ]time|part[- ]time|"
    r"contract|permanent|temporary|fixed[- ]term|internship|maternity cover|\d{4})\b",
    re.I,
)


_NON_ASCII = re.compile(r"[^\x00-\x7f]+")


def _no_marks(match: re.Match[str]) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", match.group(0)) if not unicodedata.combining(c))


def fold_marks(value: str) -> str:
    """NFKD, combining marks dropped. Only the non-ASCII stretches are decomposed: ASCII decomposes to
    itself and every mark is dropped wherever it sits, so the result is the same as for the whole
    string, without a Python-level step for every letter of a long posting."""
    return value if value.isascii() else _NON_ASCII.sub(_no_marks, value)


@lru_cache(maxsize=4096)
def _stretch(value: str) -> str:
    """A non-ASCII stretch in canonical form, its case aside. Few are different: "ü", "é" and "–" come back all the time."""
    # Accents off ("é" is "e" plus an accent), then the letters that carry no accent to take off ("ł", "ß").
    # Other scripts keep their letters: "Счетоводител" and "Λογιστής" are words, not punctuation.
    return _NOT_WORD.sub(" ", fold_marks(value.translate(_LETTERS)).replace("&", " and "))


@lru_cache(maxsize=4096)
def canonical(value: str | None) -> str:
    """Lowercase, punctuation-light form used for matching and dedup.

    Cached: scoring asks for the same description once per track and rule
    family, a dozen times a posting."""
    if not value:
        return ""
    if not value.isascii():
        value = _NON_ASCII.sub(lambda m: _stretch(m.group(0)), value)
    value = value.replace("&", " and ")
    if value.isascii():
        return " ".join(value.translate(_ASCII).split())
    return _WS.sub(" ", _NOT_WORD.sub(" ", value.lower())).strip()


# How a posting adds the other gender to a word: "Chargé(e)", "Infirmier·ère", "Techniker:in", "Impiegato/a". Taken
# away, the title has the words the occupation's name has.
_BOTH_GENDERS = re.compile(
    r"(?<=[^\W\d_]{2})(?:\(-?(?:{e})\)|(?:[·•∙.:*_]|/-?)(?:{e})(?![^\W\d_])(?:[·•∙.]s\b)?|-(?:{long})(?![^\W\d_]))"
    .replace("{long}", "ère|ière|trice|euse|innen")
    .replace("{e}", "e|ne|se|le|te|ve|fe|ffe|ère|ere|ière|iere|trice|rice|euse|in|innen|r|n|a|o|as|os|ora|ă|ka"), re.I)


def one_gender(title: str) -> str:
    """A title without the endings that add the other gender: "Technicien·ne" is "Technicien"."""
    return _BOTH_GENDERS.sub("", title)


def normalize_title(title: str | None) -> str:
    """Strip the boilerplate that makes the same role look like two roles."""
    t = canonical(title)
    t = _NOISE.sub(" ", t)
    t = re.sub(r"\(.*?\)", " ", t)
    return _WS.sub(" ", t).strip()


@dataclass(slots=True)
class Job:
    source: str
    company: str
    title: str
    url: str
    source_id: str = ""
    location: str = ""
    country: str = ""
    remote: str = "unknown"          # onsite | hybrid | remote | unknown
    description: str = ""
    posted_at: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    id: str = ""
    first_seen: str = ""
    last_seen: str = ""
    closed_at: str = ""

    def __post_init__(self) -> None:
        if "<" in self.description and ">" in self.description:
            self.description = html_to_text(self.description)
        self.title = (self.title or "").strip()
        self.company = (self.company or "").strip()
        self.url = safe_url(self.url)
        if not self.id:
            self.id = self.fingerprint()
        stamp = now()
        self.first_seen = self.first_seen or stamp
        self.last_seen = self.last_seen or stamp

    def fingerprint(self) -> str:
        """Stable identity across sources.

        Company + normalised title + city is deliberately URL-independent: the
        same role posted on Greenhouse, LinkedIn and an email alert collapses
        into one row instead of three.
        """
        city = canonical(self.location).split(",")[0].strip()
        key = "|".join([canonical(self.company), normalize_title(self.title), city])
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def text(self) -> str:
        """Everything a scorer should read."""
        return "\n".join([self.title, self.company, self.location, self.description])

    def to_row(self) -> dict[str, Any]:
        row = asdict(self)
        row["raw"] = json.dumps(self.raw, ensure_ascii=False)
        # SQL treats "" and NULL differently; `closed_at` is queried with
        # IS NULL, so an empty string would silently hide every open job.
        row["closed_at"] = self.closed_at or None
        return row

    @classmethod
    def from_row(cls, row: Any) -> "Job":
        data: dict[str, Any] = dict(row)
        raw = data.get("raw") or "{}"
        try:
            data["raw"] = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            data["raw"] = {}
        allowed = {f for f in cls.__dataclass_fields__}
        fields: dict[str, Any] = {k: (v if v is not None else "") for k, v in data.items() if k in allowed}
        job = cls(**fields)
        # What is stored is already text. __post_init__ would take any "<...>"
        # in it for a tag and strip it, every time the job is read back.
        job.description = data.get("description") or ""
        return job


@dataclass(slots=True)
class Score:
    job_id: str
    track: str
    score: int
    verdict: str                      # pass | review | reject
    breakdown: dict[str, Any] = field(default_factory=dict)
    scored_at: str = ""
    scorer_version: str = ""

    def __post_init__(self) -> None:
        self.scored_at = self.scored_at or now()
