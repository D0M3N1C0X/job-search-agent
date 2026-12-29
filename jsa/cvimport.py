"""Read an existing CV and turn it into a profile draft.

Nobody wants to retype their career. This reads the CV someone already has —
.docx, .pdf, .odt, .rtf, an old .doc or plain text — and fills in as much of the profile as it can
recognise, then says plainly what it could not work out so a human can finish
the job.

Everything here is heuristic and admits it. A CV has no schema: the same
section is called Experience, Professional Experience or Esperienza, dates sit
anywhere, and half the layout meaning is carried by a font size this module
cannot see. So the parser aims to be *useful and honest* rather than complete —
it reports its own gaps instead of quietly inventing structure.
"""

from __future__ import annotations

import copy
import io
import re
import struct
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .cvfiles import Protected, doc_text, html_text, kind, odt_text, plain_text, rtf_text
from .cvwords import (
    COMPANY,
    ITALIAN_TOWNS,
    LANGUAGE_CODES,
    LEVEL,
    LEVEL_KEY,
    LEVEL_MEANS,
    MONTH,
    MONTHS,
    NOISE,
    PERSONAL,
    PRESENT,
    PROVINCES,
    ROLE,
    ROLE_FIELDS,
    SEASON,
    SEASONS,
    SECTIONS,
    STEMS,
    SURE_LEVEL,
    TELLING,
    TITLE_OF_A_CV,
)
from .docx import extract_text as docx_text
from .models import canonical
from .pdftext import extract_bytes as pdf_bytes
from .pdftext import legibility
from .score import detect_language
from .sources.ats import guess_country

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"\+?\d[\d\s().\-/]{7,}\d")
LINKEDIN = re.compile(r"(?:https?://)?(?:[\w-]+\.)?linkedin\.com/in/[\w%-]+", re.I)
GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w.-]+", re.I)

_YEAR = r"(?<!\d)(?:19|20)\d{2}(?!\d)"
# "settembre 2019", "1° settembre 2019", "01/09/2019", "09/2019", "09.2019", "2019", "09/19"
_WHEN = (rf"(?:(?:(?<!\d)\d{{1,2}}\s*[°º.]?\s+)?{MONTH}\s*(?:del\s+|de\s+|,\s*)?{_YEAR}"
         rf"|(?<!\d)\d{{1,2}}\s*[./-]\s*\d{{1,2}}\s*[./-]\s*{_YEAR}|(?<!\d)\d{{1,2}}\s*[./]\s*{_YEAR}|{_YEAR}"
         r"|(?<![\d/])(?:0?[1-9]|1[0-2])/\d{2}(?![\d/]))")
_FROM = r"(?:da|dal|dall['’]|from|since|von|vom|seit|ab|du|de|del|depuis|od|van|sinds|vanaf|desde)"
# "Apr 2026 – Present", "2021 – 2025", "May – Oct 2025", "Da settembre 2019 ad oggi", "dal 05/2021 al 10/2026",
# "01/2021 – ad oggi", "06/2023 / oggi", "2018 - in corso".
DATE_RANGE = re.compile(
    rf"(?:\b{_FROM}\s*)?({_WHEN}|{MONTH})"
    r"\s*(?:[–—−‐‑-]|→|/(?=\s|\d{4}|[^\W\d_])|\b(?:to|until|till|bis|à|au|al|do|tot|até|ad|a|hasta|fino)\b)"
    r"\s*(?:(?:fino\s+)?(?:ad|all['’]|al|a|to|till|until)\s*(?=\S))?"
    rf"({_WHEN}|{PRESENT})", re.I)
# "da ottobre 2022", "since March 2020", "seit 2021", "01/2020 –": still going on. Only where nothing but a separator
# parts it from the rest of the line: "lavoro come cuoco dal 2019" is a sentence.
OPEN_RANGE = re.compile(rf"(?:^|(?<=[,;:(|·–—-])\s*|(?<=\s-)\s*){_FROM}\s*({_WHEN})\s*(?=$|[):,;|·–—-])"
                        rf"|(?:^|(?<=[,;:(|·–—\s-]))({_WHEN})\s*[–—-]\s*$", re.I)
# One date for a whole role, "Estate 2022: cameriere": at an end of the line, and only beside a job or a season.
ONE_DATE = re.compile(rf"^((?:{SEASON})?{_WHEN})\s*(?=$|[:,|·–—-])|(?<=[,;:(|·–—-])\s*((?:{SEASON})?{_WHEN})\s*\)?$", re.I)
# "(2 anni 3 mesi)", as LinkedIn's export writes beside the dates.
_LENGTH = r"\d+\s*(?:anni|anno|mesi|mese|years?|yrs?|months?|mos?|jahre?|monate?|ans?|mois|años?|meses)\b"
DURATION = re.compile(rf"\(?\s*(?<!\d){_LENGTH}(?:\s*(?:e|and|,)?\s*{_LENGTH})?\s*\)?", re.I)

SPLIT = re.compile(r"\s*[·•|;]\s*|\s{3,}|\t")
# A list of skills or languages, where most CVs separate with commas too: "Go, Python (Django, FastAPI)".
# A comma inside brackets stays, and so do the commas of a place, which SPLIT is used for.
LIST = re.compile(r"\s*(?:[·•|;]|,(?![^()]*\)))\s*|\s{3,}|\t|\s+/\s+")
_DASH = re.compile(r"\s+[–—−-]+\s*|\s*[–—]\s+")
_COMMA = re.compile(r"\s*,\s*(?![^()]*\))")
BULLET = re.compile("^\\s*[•·▪◦●○■□►▶➢➤✓✔❖§»‣\uf0b7\uf0a7\uf0d8–—*-]\\s*")


@dataclass
class Draft:
    """What the parser managed to recognise, and what it did not."""

    name: str = ""
    headline: str = ""
    location: str = ""
    country: str = ""
    email: str = ""
    phone: str = ""
    linkedin: str = ""
    github: str = ""
    summary: str = ""
    skills: list[str] = field(default_factory=list)
    languages: list[dict[str, str]] = field(default_factory=list)
    experience: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, str]] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    source: str = ""
    characters: int = 0


# A CV with photos is a few megabytes. Anything this size is something else.
MAX_CV_BYTES = 50 * 1024 * 1024


class UnreadableCV(Exception):
    """The file was opened but no usable text came out.

    `reason` names the case in one word, so a page in another language can say it in its own words
    instead of showing this English message: one of `REASONS`."""

    def __init__(self, message: str, reason: str = "unreadable"):
        super().__init__(message)
        self.reason = reason


# Every reason a CV can be refused for. The web app has a sentence for each, in every language.
REASONS = ("missing", "too_large", "broken", "protected", "pdf_unreadable", "unsupported", "too_short", "unreadable")
SUPPORTED = "Supported: .pdf, .docx, .doc, .odt, .rtf, .txt"


def read_text(path: str | Path) -> tuple[str, str]:
    """Return (text, how it was read). Raises UnreadableCV when it is hopeless."""
    file = Path(path).expanduser()
    if not file.exists():
        raise UnreadableCV(f"{file} does not exist.", "missing")
    if file.stat().st_size > MAX_CV_BYTES:
        raise UnreadableCV(f"{file.name} is {file.stat().st_size // 2**20} MB — too large to be a CV.", "too_large")
    if file.suffix.lower() not in READABLE:
        raise UnreadableCV(f"I cannot read {file.suffix.lower() or 'that file'}. {SUPPORTED}", "unsupported")
    return read_bytes(file.read_bytes(), file.name)


READABLE = (".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".text")
_PLAIN = (".txt", ".md", ".text")
# What a damaged file, or one that is not what it says, makes these readers raise.
_DAMAGED = (zipfile.BadZipFile, KeyError, IndexError, ValueError, struct.error, zlib.error, EOFError, NotImplementedError,
            RuntimeError)


def _document_text(data: bytes, how: str) -> str:
    """The words of a document that is not a PDF. `how` is what `cvfiles.kind` found it to be."""
    if how == "docx":
        return docx_text(io.BytesIO(data))
    reader = {"odt": odt_text, "rtf": rtf_text, "doc": doc_text, "html": html_text}.get(how)
    if reader is None:
        raise ValueError("nothing in it says what it is")
    return reader(data)


def read_bytes(data: bytes, name: str) -> tuple[str, str]:
    """`read_text` for a CV already in memory, as the web app holds it. The bytes say what the file is, and its name
    only when they do not: a .doc that is really an .rtf or a .docx reads like any other."""
    suffix = Path(name).suffix.lower()
    if len(data) > MAX_CV_BYTES:
        raise UnreadableCV(f"{name} is {len(data) // 2**20} MB — too large to be a CV.", "too_large")
    if suffix not in READABLE:
        raise UnreadableCV(f"I cannot read {suffix or 'that file'}. {SUPPORTED}", "unsupported")
    how = kind(data) or ("text" if suffix in _PLAIN else suffix[1:])
    if how == "text":
        text = plain_text(data)
    elif how == "pdf":
        text = pdf_bytes(data)
        quality = legibility(text)
        if not text or quality < 0.85:
            raise UnreadableCV(
                f"{name} did not yield readable text ({quality:.0%} usable characters).\n"
                "  This happens with scanned PDFs and with some exporters that embed fonts\n"
                "  without a character map. Export the same CV as .docx and import that, or\n"
                "  paste the text into a .txt file and import that instead.",
                "pdf_unreadable",
            )
    else:
        try:
            text = _document_text(data, how)
        except Protected as exc:
            raise UnreadableCV(
                f"{name} opens only with a password.\n"
                "  Open it, save a copy without the password, and import that.", "protected") from exc
        except _DAMAGED as exc:
            # Damaged, still syncing, or written by a Word older than 97.
            raise UnreadableCV(
                f"{name} does not open as a {suffix} ({type(exc).__name__}: {exc}).\n"
                "  Open it in the program you wrote it in and save it again as .docx, or export it as PDF.",
                "broken") from exc
    if len(text.strip()) < 200:
        raise UnreadableCV(f"{name} contains almost no text ({len(text.strip())} characters).", "too_short")
    return text, how


def _folded(text: str) -> str:
    """Letters only, without accents: how headings and level words are compared."""
    return re.sub(r"[^a-z]", "", canonical(text))


_HEADINGS = {_folded(label): section for section, labels in SECTIONS.items() for label in labels}
_TELLING = {_folded(label): section for label, section in TELLING.items()}


def _heading(line: str) -> str | None:
    """Which section a line announces, if any.

    Spaces are stripped before comparing, because designers letter-space
    headings ("P R O F E S S I O N A L  S U M M A R Y") and a PDF preserves
    that faithfully. A heading in capitals that no list has ("LE MIE
    ESPERIENZE NEL SETTORE") is read by its first two words.
    """
    if len(line) > 60:
        return None
    cleaned = _folded(line)
    if not cleaned or len(cleaned) > 42:
        return None
    if found := _HEADINGS.get(cleaned):
        return found
    words = [_folded(w) for w in line.split()]
    if mine := re.fullmatch(r"(?:le|la|i|il)?(?:mie|mia|miei|mio|my|meine|mes|mis)(.+)", cleaned):
        return _HEADINGS.get(mine.group(1))
    if line.isupper() and len(words) <= 6 and not re.search(r"[\d,|@]", line) and not ROLE.search(line):
        for section, stems in STEMS:
            if any(word.startswith(stem) for word in words[:3] for stem in stems):
                return section
    return None


_INLINE = re.compile(r"^\W*([^\W\d_][^:]{2,40}?)\s*:\s*(\S.*)$")


def _inline_section(line: str) -> tuple[str, str] | None:
    """A short section on one line: "Lingue: italiano madrelingua, inglese B2", "Patenti: B, C"."""
    if not (m := _INLINE.match(line)):
        return None
    section = _HEADINGS.get(_folded(m.group(1)))
    if section == "experience" and DATE_RANGE.search(m.group(2)):
        return section, m.group(2)
    if section in ("languages", "certifications") or (section == "skills" and LIST.search(m.group(2))):
        # "Languages: Python, Go" on a developer's CV is not about those.
        if section != "languages" or _LANGUAGE.search(_flat(m.group(2))):
            return section, m.group(2)
    return None


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"_header": []}
    current = "_header"
    for raw in text.split("\n"):
        line = raw.strip()
        if not line or NOISE.search(line):
            continue
        found = _heading(line)
        if found:
            current = "_header" if found == "personal" else found
            sections.setdefault(current, [])
            continue
        if telling := _TELLING.get(_folded(line)):
            current = telling
        if current not in ("experience", "languages") and (inline := _inline_section(line)):
            sections.setdefault(inline[0], []).append(inline[1])
            continue
        sections.setdefault(current, []).append(line)
    return sections


# ------------------------------------------------------------------ who the CV is about


def _labels(fields: tuple[tuple[str, str], ...]) -> re.Pattern[str]:
    named = "|".join(f"(?P<{name}>{words})" for name, words in fields)
    return re.compile(rf"^\W*(?:{named})\s*(?:[:.]+\s*|\t\s*|\s{{2,}}|$)(?P<value>.*)$", re.I)


_PERSONAL = _labels(PERSONAL)
_BORN = re.compile(r"^\W*(?:nat[oa]\s+(?:a|il|nel)|born\s+(?:in|on)|geboren)\b", re.I)
_LIVES = re.compile(r"^\W*(?:residente|domiciliat[oa]|resident|living|based)\s+(?:a|in)\s+(.+)$", re.I)
_STREET = re.compile(r"^(?:via|viale|vicolo|v\.le|corso|c\.so|piazza|p\.za|piazzale|largo|strada|localit[àa]|contrada|salita"
                     r"|street|road|avenue|rue|calle)\b", re.I)
_ITALY = re.compile(r"\b(?:Italien|Italie|Italië|Włochy|Itália)\b")
_CAP = re.compile(r"(?:\b(?:I-)?\d{5}\b\s*[-–,]?\s*)")
_PROVINCE = re.compile(r"\(([A-Z]{2})\)|(?<=\s)([A-Z]{2})$")
# The little drawings templates put before a phone or a place, as emoji or as an icon font's own characters.
_PICTOGRAMS = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\ue000-\uf8ff\ufe0f]+")
_TITLES = re.compile(r"^(?:(?:dott\.?(?:\s?ssa)?|dr\.?(?:ssa)?|ing\.?|arch\.?|avv\.?|geom\.?|prof\.?(?:ssa)?|rag\.?|mr\.?|mrs\.?|ms\.?)\s+)+"
                     r"|,?\s+(?:ph\.?d\.?|mba|m\.?sc\.?|b\.?sc\.?|cpa)$", re.I)
_FORMER = re.compile(r"\(\s*(?:ex|già|former)\b[^)]*\)", re.I)


def _facts(line: str) -> list[str]:
    """The parts of a line at the top of a CV, contact details left out: "Bari - 349 0000000 - a@b.it" is "Bari"."""
    parts: list[str] = []
    for part in (p for piece in SPLIT.split(line) for p in _DASH.split(piece)):
        for bit in re.split(r"\s+/\s+", part):
            pieces = [bit]
            if EMAIL.search(bit) or _phone(bit):
                bare = EMAIL.sub(" , ", bit)
                pieces = _COMMA.split(bare.replace(number, " , ") if (number := _phone(bare)) else bare)
            kept = [p for p in pieces if p.strip() and not EMAIL.search(p) and not _phone(p)
                    and not re.search(r"https?:|www\.|\.(?:com|it|net|org|io|dev)\b", p, re.I)]
            if text := ", ".join(p.strip() for p in kept).strip(" ,.-–—·|/"):
                parts.append(text)
    return parts


def _phone(line: str) -> str:
    """The phone number in a line, and not its dates: "12/03/1992" and "2019 - 2021" have eight digits too."""
    for m in PHONE.finditer(line):
        text = m.group(0).strip()
        if 8 <= len(re.sub(r"\D", "", text)) <= 15 and not re.search(rf"[./-]\s*{_YEAR}\s*$|^{_YEAR}\s*[-–/]", text):
            return text
    return ""


def _italian_town(text: str) -> str:
    """The Italian town a part of an address names, "" when none: "80100 Napoli", "Castel San Giovanni (PC)"."""
    province = _PROVINCE.search(text)
    coded = bool(province and (province.group(1) or province.group(2)) in PROVINCES)
    bare = _CAP.sub("", _PROVINCE.sub("", text) if coded else text).strip(" ,.-–")
    if canonical(bare) in ITALIAN_TOWNS or (bare and not re.search(r"\d", bare) and (coded or _CAP.match(text))):
        return bare
    return ""


def _place(text: str) -> tuple[str, str]:
    """(where, country code) of a part of the CV that names a place; both "" when it names none."""
    text = _ITALY.sub("Italia", text)
    text = re.sub(r"\((?![A-Z]{2}\))[^)]*\)", lambda m: f", {m[0][1:-1]}" if guess_country(m[0]) else "", text)
    parts = [p for p in (p.strip().rstrip(".") for p in _COMMA.split(text)) if p]
    here = [p for p in parts if not _STREET.match(p) and not re.fullmatch(r"(?:n\.?\s*)?\d{1,4}\s*\w?|\d{5}", p)]
    if not here or ROLE.search(text):
        return "", ""
    for i, part in enumerate(here):
        if town := _italian_town(part):
            return ", ".join([town, *here[i + 1:i + 2]]) if guess_country(" ".join(here[i + 1:i + 2])) else town, "IT"
    if code := guess_country(", ".join(here)):
        return ", ".join(_CAP.sub("", p).strip() or p for p in here), code
    return "", ""


def _is_place(line: str) -> bool:
    """A line that is a place and nothing else: "Milano, Italia". Not "Adecco Italia", an employer."""
    parts = [p.strip() for p in re.split(r"[,·|()]|\s[-–—]\s", line) if p.strip()]
    if not parts or len(line) > 60 or ROLE.search(line) or COMPANY.search(line):
        return False
    for part in parts:
        words = part.split()
        known = _italian_town(part) or guess_country(part)
        if re.fullmatch(r"remot[oe]|hybrid|ibrido|smart working|[A-Z]{2}", part, re.I):
            continue
        if not known or (len(words) > 1 and not _italian_town(part) and guess_country(words[-1])
                         and not guess_country(words[0])):
            return False
    return True


def _identity(header: list[str], draft: Draft) -> None:
    """Name, contacts, place and headline, from the lines above the first section and the block of personal details."""
    blob = "\n".join(header)
    if m := EMAIL.search(blob):
        draft.email = m.group(0)
    if m := LINKEDIN.search(blob):
        draft.linkedin = m.group(0).replace("https://", "").replace("http://", "")
    if m := GITHUB.search(blob):
        draft.github = m.group(0).replace("https://", "").replace("http://", "")

    lines: list[str] = []
    for line in header:
        # "Nazionalità: italiana | Indirizzo: Via Balbi 3, Genova": a line of labelled facts is as many lines.
        pieces = [p for p in SPLIT.split(_PICTOGRAMS.sub(" | ", line)) if p.strip()]
        lines += pieces if any(_PERSONAL.match(p) for p in pieces[1:]) else [" | ".join(pieces)]
    names: dict[str, str] = {}
    open_lines: list[str] = []      # what no label explains, in the order written
    label = ""                      # a label alone on its line: its value is the next one
    for raw in lines:
        line = TITLE_OF_A_CV.sub("", raw, count=1).strip()
        if not line or _BORN.match(line):
            continue
        kind = ""
        if m := _PERSONAL.match(line):
            kind, line = str(m.lastgroup if m.lastgroup != "value" else ""), m.group("value").strip()
            kind = kind or next(k for k, _ in PERSONAL if m.group(k))
            label = "" if line else kind
            if not line:
                continue
        elif label:
            kind, label = label, ""
        if kind == "skip":
            continue
        if not draft.phone:
            draft.phone = _phone(line)
        if kind in ("name", "surname"):
            names.setdefault(kind, line)
        elif kind == "headline" and not draft.headline:
            draft.headline = line
        elif kind == "contact":
            # "Tel. 333 1234567 - Napoli": what follows the number may be the place.
            open_lines += [f for f in _facts(line) if _place(f)[1]]
        else:
            lives = _LIVES.match(line)
            open_lines.append(lives.group(1) if lives else line)
            if (kind == "place" or lives) and not draft.location:
                named = open_lines.pop()
                draft.location, draft.country = next((p for f in _facts(named) if (p := _place(f))[1]), ("", ""))
    draft.name = _TITLES.sub("", " ".join(names[k] for k in ("name", "surname") if k in names))

    for number, line in enumerate(open_lines):
        facts = _facts(line)
        if not facts:
            continue
        if not draft.name and not re.search(r"\d", facts[0]) and len(facts[0].split()) > 1:
            # "Pietro Gallo, panettiere"
            draft.name, *rest = _COMMA.split(_TITLES.sub("", _TITLES.sub("", facts.pop(0))), maxsplit=1)
            facts = [r for r in rest if ROLE.search(r) or " " in r] + facts
        kept: list[str] = []
        for fact in facts:
            where, country = _place(fact)
            if country and not draft.country:
                draft.location, draft.country = where, country
            elif not country:
                kept.append(_FORMER.sub("", fact).strip())
        # A CV headline is the line under the name: a job, a few words, no sentence.
        if kept and not draft.headline and number < 5 and all(_title_alone(k) for k in kept):
            draft.headline = " | ".join(kept)
        elif not draft.summary and len(line) > 110:
            draft.summary = line


_LEVEL_OF = {_folded(word): level for level, words in LEVEL_MEANS.items() for word in words}


def _title_alone(text: str) -> bool:
    """A job title under the name: "Senior Backend Engineer". Not an address or a contact detail: no digit,
    no link, a few words, no full stop."""
    return (1 <= len(text.split()) <= 9 and len(text) <= 80 and not text.endswith(".")
            and not re.search(r"[\d@]|www\.|https?:", text) and not _STREET.match(text))


def language_code(name: str) -> str:
    """The ISO 639-1 code of a language named in any of the CV languages read here; "" if unknown."""
    words = canonical(name).split()
    for word in words:
        if word in LANGUAGE_CODES:
            return LANGUAGE_CODES[word]
    return ""


_LIST_END = re.compile(r"[,·•|;]\s*$")
_LABEL = re.compile(r"^[A-Za-zÀ-ÿ &]{3,28}:")


def _unwrapped(lines: list[str]) -> list[str]:
    """A list as written, before a narrow column or page edge broke it: in a PDF "Python, SQL, machine"
    and "learning, A/B testing," are one list, so "machine learning" is one skill and "German" keeps
    its "(B2)". A line continues the one above when that one ends with a separator, when it opens
    with a bracket, or when it opens in lower case after a line that is itself a list. A bullet or a
    "Label:" starts a new line; so does a capital after a line with no separator, which may be a list
    of one per line."""
    out: list[str] = []
    for line in lines:
        text = line.strip()
        if out and text and not BULLET.match(line) and not _LABEL.match(text) and (
                _LIST_END.search(out[-1])
                or text[0] == "(" or (LIST.search(out[-1]) and text[0].islower())):
            out[-1] = f"{out[-1].rstrip()} {text}"
        else:
            out.append(line)
    return out


def _flat(text: str) -> str:
    """Lowercase without accents, letter for letter: a position in it is a position in the text."""
    return "".join(unicodedata.normalize("NFD", ch)[0] for ch in text.translate(_STROKES)).lower()


_STROKES = str.maketrans("łŁøØßđ", "lLoOsd")
_LANGUAGE = re.compile(r"(?<![a-z])(" + "|".join(sorted(LANGUAGE_CODES, key=lambda n: (-len(n), n))) + r")(?![a-z])")


def _cefr(words: list[str]) -> str:
    """What the level words written with one language come to: "native" over anything else, then the European
    scale, then an adjective. Of several grades the middle one: Europass gives five, one a skill."""
    means = [w.upper() if re.fullmatch(r"[ABC][12]", w, re.I) else _LEVEL_OF.get(_folded(w), "C1") for w in words]
    if "native" in means:
        return "native"
    grades = sorted(m for m, w in zip(means, words, strict=True) if re.fullmatch(r"[ABC][12]", w, re.I)) or sorted(means)
    return grades[(len(grades) - 1) // 2] if grades else ""


def _languages(lines: list[str], draft: Draft) -> None:
    """The languages named and the level written with each: after it ("Inglese: B2"), before it ("Lingua madre:
    italiano", "fluent English"), or on the lines below, as the Europass table has it."""
    order: list[str] = []
    shared: dict[str, str] = {}     # "Francese e wolof: madrelingua": the first has the level of the second
    levels: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    waiting: list[str] = []         # "Lingua madre" alone on its line speaks of the next one
    for line in _unwrapped(lines):
        if LEVEL_KEY.search(line):
            continue
        mentions = list(_LANGUAGE.finditer(_flat(line)))
        if not mentions:
            found = [m.group(1) for m in LEVEL.finditer(line)]
            if found and (not order or (levels[order[-1]] and _LEVEL_OF.get(_folded(line)) == "native")):
                waiting = found
            elif found:
                levels[order[-1]] += found
            continue
        edges = [0, *(m.start() for m in mentions), len(line)]
        # what is written between one language and the next, the first piece being what comes before them all
        between = [[m.group(1) for m in LEVEL.finditer(line[a:b])] for a, b in zip(edges, edges[1:], strict=False)]
        before = bool(between[0]) and not between[-1]
        for i, mention in enumerate(mentions):
            code = LANGUAGE_CODES[mention.group(1)]
            mine = (between[i] or (between[0] if i and not any(between[1:i + 1]) else [])) if before else (
                between[i + 1] or between[0] or waiting)
            if code not in levels:
                order.append(code)
                levels[code] = []
                names[code] = line[mention.start():mention.end()].title()
            if not levels[code]:
                levels[code] = list(mine)
            following = line[mention.end():mentions[i + 1].start()] if i + 1 < len(mentions) else ""
            if not mine and re.fullmatch(r"\s*(?:e|ed|and|und|et|y|i|en|&|\+|/)\s*", following):
                shared[code] = LANGUAGE_CODES[mentions[i + 1].group(1)]
        waiting = []
    known = {lang["code"] for lang in draft.languages}
    for code in order:
        if code not in known:
            level = _cefr(levels[code] or levels.get(shared.get(code, ""), []))
            draft.languages.append({"code": code, "name": names[code], "level": level})


def _languages_elsewhere(sections: dict[str, list[str]], draft: Draft) -> None:
    """A CV with no section for them: "Inglese fluente" among the skills, "English C1" at the top."""
    for section in ("_header", "summary", "skills", "additional", "certifications"):
        for line in sections.get(section, []):
            pieces = [p for p in LIST.split(line) if p]
            for piece, following in zip(pieces, [*pieces[1:], ""], strict=True):
                if len(piece) <= 60 and _LANGUAGE.search(_flat(piece)):
                    if not SURE_LEVEL.search(piece) and SURE_LEVEL.fullmatch(following):
                        piece = f"{piece} {following}"          # "Altra lingua: inglese, B2"
                    if SURE_LEVEL.search(piece):
                        _languages([piece], draft)


def skill_name(text: str) -> str:
    """A skill without the punctuation around it. The dot of ".NET" is its name, not a bullet."""
    text = text.strip(" ,;:-–·").rstrip(" .,")
    return text if re.match(r"\.[A-Za-z]", text) else text.lstrip(" .,")


def _skills(lines: list[str], draft: Draft) -> None:
    for line in _unwrapped(lines):
        body = re.sub(r"^[A-Za-zÀ-ÿ &]{3,28}:\s*", "", BULLET.sub("", line))
        for piece in LIST.split(body):
            piece = skill_name(piece)
            if 2 <= len(piece) <= 60:
                draft.skills.append(piece)


_AT = re.compile(r"\s+(?:at|presso|bei|chez|c/o|con(?=\s+(?:ditta|impresa|azienda)\b))\s+|\s*@\s*", re.I)
_SUFFIX = re.compile(r"(?:Inc|Ltd|LLC|LLP|plc|GmbH|S\.?p\.?A|S\.?r\.?l|S\.?n\.?c|S\.?a\.?s|S\.?A)\.?", re.I)


def _by_commas(text: str) -> list[str]:
    """"Capocantiere, Italcantieri SpA, Roma" in three. "Acme, Inc." is one name, and so is what goes on in small
    letters: "Responsabile acquisti, logistica e magazzino"."""
    out: list[str] = []
    for piece in (p for p in _COMMA.split(text) if p):
        if out and (_SUFFIX.fullmatch(piece) or piece[0].islower()):
            out[-1] += f", {piece}"
        else:
            out.append(piece)
    return out


def _parts(text: str) -> list[str]:
    """The title, the employer and the place written on one line, by whatever separates them."""
    parts = [p.strip() for p in SPLIT.split(text) if p.strip()]
    if len(parts) != 1:
        return parts
    for split in (lambda t: _AT.split(t, maxsplit=1), _DASH.split, _by_commas):
        found = [p.strip(" ,") for p in split(parts[0]) if p.strip(" ,")]
        if len(found) > 1:
            return found
    return parts


def _heading_of(lines: list[str]) -> tuple[str, str, str]:
    """(title, employer, place) from the text beside a role's dates, or the one or two lines above or below them.
    The written order when nothing says otherwise, since most templates put the title first."""
    parts = [p for p in lines if p]
    if len(parts) == 1:
        parts = _parts(parts[0])
    if len(parts) < 2:
        return (parts[0] if parts else ""), "", ""
    first, second, rest = parts[0], parts[1], parts[2:]
    role_first, role_second = bool(ROLE.search(first)), bool(ROLE.search(second))
    if (role_second and not role_first) or (role_first == role_second and _employer_line(first)
                                            and not COMPANY.search(second)):
        first, second = second, first
    elif rest and not COMPANY.search(second) and COMPANY.search(rest[0]):
        # "Dirigente medico, Medicina interna, Ospedale San Martino, Genova"
        first, second, rest = f"{first}, {second}", rest[0], rest[1:]
    employer, where = _employer(second)
    return first, employer, where or ", ".join(rest)


def _employer(text: str) -> tuple[str, str]:
    """"Hotel Miramare, Rimini", "Meccanica Lombarda Srl - Brescia": who, and where."""
    parts = [p.strip() for p in SPLIT.split(text) if p.strip()]
    if len(parts) == 1:
        parts = _DASH.split(parts[0])
    if len(parts) == 1:
        parts = _by_commas(parts[0])
    return (parts[0], ", ".join(parts[1:])) if parts else ("", "")


def _complete(line: str) -> bool:
    """A line that names both the job and the employer."""
    parts = _parts(line)
    return len(parts) > 1 and bool(ROLE.search(parts[0]) or (ROLE.search(parts[1]) and _names_employer(parts[0])))


# An employer that has no name, or gives none: "impresa familiare", "privati".
_NAMELESS = re.compile(r"(?:presso\s+)?(?:impresa|ditta|azienda|societ[àa]|famigli[ae]|privat[oi]|studio|cooperativa|negozio"
                       r"|ristorante|bar|hotel|albergo|cantiere|freelance|libera professione|lavoratore autonomo)\b", re.I)


def _names_employer(line: str) -> bool:
    """An employer's line: a word employers have in their name, or capitals throughout. Not "Modelli di previsione"."""
    words = [w for w in re.findall(r"[^\W\d_][\w'’.-]*", line) if len(w) > 3]
    return bool(COMPANY.search(line) or _NAMELESS.match(line)
                or (len(line.split()) <= 8 and not line.endswith(".") and all(w[0].isupper() for w in words)))


def _employer_line(line: str) -> bool:
    """Surely an employer: a word only employers have in their name, or a name followed by its place."""
    parts = _parts(line)
    return bool(COMPANY.search(line)) or (len(parts) > 1 and not ROLE.search(line) and _names_employer(parts[0])
                                          and _is_place(", ".join(parts[1:])))


def _describes(line: str) -> bool:
    """What someone did, not what they were: a sentence, or a list of duties."""
    if (_NAMELESS.match(line) and len(line) <= 60) or _employer_line(line):
        return False
    return bool(line[:1].islower() or (line.endswith(".") and len(line.split()) > 4 and not COMPANY.search(line))
                or (len(_COMMA.split(line)) > 2 and not ROLE.search(line) and not COMPANY.search(line)))


def _heads_a_role(line: str) -> bool:
    """A title or an employer, not a sentence: short, and no full stop after five words ("Inc." is fine)."""
    return len(line) <= 90 and not _describes(line)


@dataclass
class _Dates:
    """The dates found in a line, and what is written around them."""

    start: str
    end: str
    before: str
    after: str


def _dates(line: str) -> _Dates | None:
    """The dates of a role, when a line has them: a range, one still open, or a single date beside a job."""
    text = BULLET.sub("", line) if BULLET.match(line) else line
    if len(text) > 220:
        return None

    def around(m: re.Match[str]) -> tuple[str, str]:
        trim = " ,;:–—-·|()[]/"
        return (DURATION.sub(" ", text[:m.start()]).strip(trim), DURATION.sub(" ", text[m.end():]).strip(trim))

    if m := DATE_RANGE.search(text):
        before, after = around(m)
        # In the middle of a sentence it dates what was done, not the role: "- grew sales from 2019 to 2021 by a third".
        if before and after and (BULLET.match(line) or len(text) > 110):
            return None
        return _Dates(m.group(1).strip(), m.group(2).strip(), before, after)
    if BULLET.match(line) or len(text) > 120:
        return None
    if m := OPEN_RANGE.search(text):
        return _Dates((m.group(1) or m.group(2)).strip(), "present", *around(m))
    if m := ONE_DATE.search(text):
        when = (m.group(1) or m.group(2)).strip()
        before, after = around(m)
        if (ROLE.search(before or after) and not DEGREE.match(before or after)) or re.match(SEASON, when, re.I):
            return _Dates(when, when, before, after)
    return None


_SENTENCE_END = re.compile(r"(?<=[^\W\d_]{4})\.\s+(?=[A-ZÀ-Ý])")
_WHERE_LINE = re.compile(r"^\W*(?:citt[àa]|city|paese|country|indirizzo|localit[àa]|luogo|sede)\s*:", re.I)


def _whole(lines: list[str]) -> list[str]:
    """The lines with what a PDF's margin cut off put back: "(CE)" alone belongs to the town above it."""
    out: list[str] = []
    for line in lines:
        if out and re.fullmatch(r"\([^()]{1,30}\)", line):
            out[-1] = f"{out[-1].rstrip()} {line}"
        else:
            out.append(line)
    return out


def _experience(lines: list[str], draft: Draft) -> None:
    """Roles and their dates. A role's title and employer can sit on the line of its dates (before or
    after them, split by "|", "·", ",", " - " or "at"), on the lines above the dates, or, as Europass does, on
    the lines below them; bullets follow."""
    if labelled := _form(lines):
        draft.experience += labelled
        return
    lines = _whole(lines)
    entry: dict[str, Any] | None = None
    loose: list[str] = []  # lines with no bullet and no dates since the last bullet: a role's heading, maybe
    group = ""             # the employer LinkedIn's export writes once, above several roles
    # "Elettrosud Srl, Marcianise", its dates, and the job under them: the first role tells the order of the others.
    first = _dates(lines[1]) if len(lines) > 2 and _employer_line(lines[0]) and not ROLE.search(lines[0]) else None
    job_below = bool(first and not first.before and not first.after and ROLE.search(lines[2]) and _heads_a_role(lines[2]))

    def bullet(line: str) -> None:
        if entry is not None and (text := BULLET.sub("", line).strip()):
            entry["bullets"].append({"text": text, "tracks": ["*"]})

    def settle() -> None:
        """Lines that turned out not to head the next role: the title and employer this one lacks, else bullets."""
        if entry is not None:
            if not entry["title"] and loose:
                if not entry["company"]:
                    head = [loose.pop(0)]
                    if not _complete(head[0]) and loose and _heads_a_role(loose[0]) and not _is_place(loose[0]) and (
                            _names_employer(loose[0]) or not ROLE.search(head[0])):
                        head.append(loose.pop(0))
                    entry["title"], entry["company"], entry["location"] = _heading_of(head)
                elif _heads_a_role(loose[0]) and ROLE.search(loose[0]):
                    entry["title"] = loose.pop(0)
                else:                                   # what stands beside the dates was the job after all
                    entry["title"], entry["company"] = entry["company"], ""
            for line in loose:
                parts = [p.strip() for p in SPLIT.split(line) if p.strip()]
                if entry["company"] and not entry["bullets"] and canonical(parts[0]) == canonical(entry["company"]):
                    entry["location"] = " · ".join(parts[1:]) or entry["location"]
                elif not entry["location"] and not entry["bullets"] and _is_place(line):
                    entry["location"] = line
                elif not entry["company"] and not entry["bullets"] and _heads_a_role(line) and _names_employer(line):
                    entry["company"], entry["location"] = _employer(line)
                else:
                    bullet(line)
        loose.clear()

    def close() -> None:
        if entry:
            # Dates with nothing readable around them still count for the years; the title says so.
            if not entry["title"]:
                entry["title"], entry["company"] = entry["company"] or f"{entry['start']} – {entry['end']}", ""
            draft.experience.append(entry)

    def above() -> str:
        """The line just above, when it can head a role."""
        return loose[-1] if loose and _heads_a_role(loose[-1]) and not _is_place(loose[-1]) else ""

    for line in lines:
        if DURATION.fullmatch(line):
            group = loose[-1] if loose else group
            continue
        if _WHERE_LINE.match(line):
            if entry is not None and not entry["location"]:
                entry["location"] = ", ".join(v for p in SPLIT.split(line) if (v := p.partition(":")[2].strip()))
            continue
        if found := _dates(line):
            beside, told, where = found.before, "", ""
            if not beside or (found.after and len(_parts(beside)) == 1 and not _describes(found.after)):
                beside = " | ".join(p for p in (beside, found.after) if p)
            elif found.after:
                told = found.after
            sentences = _SENTENCE_END.split(beside, maxsplit=1)
            if len(sentences) == 1 and len(at := beside.split(": ", 1)) == 2 and _complete(at[0]):
                sentences = at                          # "Autista CE, Sicil Trasporti, Catania: linea Italia - Germania"
            if len(sentences) == 2 and not COMPANY.search(sentences[0].split()[-1]):
                beside, told = sentences
            if beside and _is_place(beside):
                beside, where = "", beside
            heading = [beside] if beside else []
            if entry is not None and not entry["title"] and not job_below:
                pass                    # dates come first in this CV: the lines above belong to the last role
            elif beside and entry is not None and not entry["company"] and not entry["bullets"] and len(loose) == 1:
                pass                    # "Specialista, 2019 – oggi" with its employer below: the line is the last role's
            elif beside and above():
                if not ROLE.search(beside) and ROLE.search(above()) and not _complete(above()):
                    heading.insert(0, loose.pop())              # "Saldatore" above "Fincantieri, 2022 – oggi"
                elif ROLE.search(beside) and not COMPANY.search(beside) and _employer_line(above()):
                    heading.append(loose.pop())                 # "Studio Tosti — Roma" above "Praticante, 2019 – 2021"
            elif not beside:
                # The lines just above bare dates head the role: short, and not a sentence of the last one.
                if len(loose) > 1 and _is_place(loose[-1]):
                    where = loose.pop()
                if above() and job_below and _employer_line(above()):
                    company, place = _employer(loose.pop())
                    settle()
                    close()
                    entry = {"title": "", "company": company, "location": where or place,
                             "start": found.start, "end": found.end, "bullets": []}
                    continue
                if above():
                    heading = [loose.pop()]
                    if (ROLE.search(heading[0]) and len(loose) > 1 and _is_place(loose[-1]) and _names_employer(loose[-2])
                            and not _complete(heading[0])):
                        where = loose.pop()             # "Studio Kappa", "Milano", "Marketing Assistant", the dates
                    if not _complete(heading[0]) and above() and (
                            _names_employer(above()) or not ROLE.search(heading[0])):
                        heading.insert(0, loose.pop())
            settle()
            close()
            parts = _parts(beside) if len(heading) == 1 else []
            if parts and beside and not ROLE.search(beside) and (len(parts) == 1 or _employer_line(beside)):
                title, (company, place) = "", _employer(beside)          # the job is on the next line, if anywhere
            else:
                title, company, place = _heading_of(heading)
            if title and not company:
                company = group
            elif canonical(company) != canonical(group):
                group = ""
            entry = {"title": title, "company": company, "location": where or place,
                     "start": found.start, "end": found.end, "bullets": []}
            if told:
                bullet(told)
            continue
        if BULLET.match(line) or len(line) >= 110:
            settle()
            bullet(line)
            continue
        loose.append(line)
    settle()
    close()


_ROLE_FIELD = _labels(ROLE_FIELDS)
# The labels of the old "formato europeo" that are followed by their value with nothing in between.
_ROLE_FORM = re.compile(r"^\W*(?:(?P<dates>date\s*\(\s*da\s*[–-]\s*a\s*\))|(?P<company>nome e (?:indirizzo|tipo)[^:]*datore di lavoro)"
                        r"|(?P<skip>tipo di (?:azienda|attivit[àa]) o settore)|(?P<title>tipo di impiego|lavoro o posizione ricopert[aei])"
                        r"|(?P<duties>principali (?:mansioni|attivit[àa]) e responsabilit[àa]))\s*:?\s*(?P<value>.*)$", re.I)


def _form(lines: list[str]) -> list[dict[str, Any]]:
    """Roles written as a form, a label for each fact: the old European format ("Date (da – a)", "Tipo di
    impiego", "Nome e indirizzo del datore di lavoro") and CVs with "Ruolo:" and "Azienda:". [] for any other CV."""
    roles: list[dict[str, list[str]]] = []
    kind = ""
    for line in lines:
        if m := _ROLE_FORM.match(line) or _ROLE_FIELD.match(line):
            kind = next(k for k, v in m.groupdict().items() if k != "value" and v)
            if not roles or (kind in ("dates", "title", "company") and kind in roles[-1]):
                roles.append({})
            roles[-1].setdefault(kind, [])
            line = m.group("value").strip()
        if line and kind and roles:
            roles[-1][kind].append(line)
    out = []
    for role in roles:
        found = _dates(" ".join(role.get("dates", []))) if role.get("dates") else None
        if not found or not (role.get("title") or role.get("company")):
            continue
        company, where = _employer(" ".join(role.get("company", [])))
        out.append({"title": " ".join(role.get("title", [])) or company, "company": company,
                    "location": " ".join(role.get("place", [])) or where, "start": found.start, "end": found.end,
                    "bullets": [{"text": BULLET.sub("", t), "tracks": ["*"]} for t in role.get("duties", [])]})
    return out


def _month(word: str) -> int:
    folded = canonical(word)[:4]
    for number, names in enumerate(MONTHS, start=1):
        if any(folded.startswith(name) for name in names.split()):
            return number
    return 0


def _point(text: str, today: date, *, end: bool) -> int | None:
    """A date of a range as months since year 0; the present when it says so, None when unreadable."""
    text = text.strip()
    if re.fullmatch(PRESENT, text, re.I):
        return today.year * 12 + today.month - 1
    if m := re.search(r"\d{4}", text):
        year = int(m.group(0))
    elif m := re.fullmatch(r"\d{1,2}/(\d{2})", text):        # "09/19"
        year = 2000 + int(m.group(1)) if int(m.group(1)) <= today.year % 100 else 1900 + int(m.group(1))
    else:
        return None
    month = 0
    if number := re.match(r"(?:\d{1,2}\s*[./-]\s*)?(\d{1,2})\s*[./-]", text):      # the month follows the day
        month = int(number.group(1)) if 1 <= int(number.group(1)) <= 12 else 0
    elif season := next((months for words, months in SEASONS if words.search(text)), None):
        month = season[1 if end else 0]
    elif word := re.search(r"[^\W\d_]+", text):
        month = _month(word.group(0))
    # A year alone covers the whole year: "2019 – 2021" is three calendar years, at most.
    month = month or (12 if end else 1)
    return year * 12 + month - 1


def role_span(role: dict[str, Any], today: date) -> tuple[int, int] | None:
    """The first month of a role and the one after its last, as months since year 0; None when its dates cannot be read."""
    begun, ended = str(role.get("start", "")), str(role.get("end", ""))
    if _month(begun) and not re.search(r"\d", begun) and (year := re.search(_YEAR, ended)):
        begun = f"{begun} {year.group(0)}"                  # "May – Oct 2025"
    start = _point(begun, today, end=False)
    stop = _point(ended, today, end=True)
    return None if start is None or stop is None or stop < start else (start, stop + 1)


def years_of_experience(experience: list[dict[str, Any]], today: date | None = None) -> int:
    """Whole years the roles of a CV cover, overlaps counted once. 0 when no role has readable dates."""
    today = today or date.today()
    spans = [span for role in experience if (span := role_span(role, today))]
    months, reach = 0, -1
    for start, stop in sorted(spans):
        start = max(start, reach)
        if stop > start:
            months += stop - start
            reach = stop
    return min(50, months // 12)


DEGREE = re.compile(r"\b(BSc|MSc|BA|MA|MBA|PhD|Laurea|Master|Diploma|Bachelor|Degree|LM-\d+|L-\d+|Dottorato|Specializzazione"
                    r"|Qualifica|Perito|Licenza media|Maturità|Attestato|Abilitazione|Bootcamp)\b", re.I)


# The labels of the old European format; what follows the last three is not a title or a school.
_SCHOOL_FORM = re.compile(r"^\W*(?:date\s*\(\s*da\s*[–-]\s*a\s*\)|qualifica\s+(?:o certificato )?conseguit[ao]|titolo della qualifica rilasciata"
                          r"|nome e tipo (?:di|d['’])\s*(?:istituto|organizzazione)[^:]{0,60}"
                          r"|(?P<skip>principali (?:materie|tematiche)[^:]{0,80}|livello nella classificazione[^:]{0,40}"
                          r"|livello isced.*))\s*:?\s*(?P<value>.*)$", re.I)


def _education(lines: list[str], draft: Draft) -> None:
    entry: dict[str, str] | None = None
    skip = False
    for line in lines:
        if m := _SCHOOL_FORM.match(line):
            skip, line = bool(m.group("skip")), m.group("value").strip()
        if skip or not line:
            continue
        match = DATE_RANGE.search(line) or re.search(r"\b(19|20)\d{2}\b", line)
        looks_like_degree = DEGREE.search(line)
        if looks_like_degree and not match and entry and not entry["degree"]:
            entry["degree"] = line                  # the date came first, on a line of its own
        elif looks_like_degree or (match and entry is None):
            if entry:
                draft.education.append(entry)
            date = match.group(0) if match else ""
            grade = g.group(0) if (g := re.search(r"\b\d{2,3}\s*/\s*110\b", line)) else ""
            degree = line.replace(date, "").replace(grade, "").strip(" —–-·,|")
            entry = {"degree": degree, "institution": "", "date": date.strip(),
                     "grade": grade, "detail": "", "thesis": ""}
        elif entry is not None and not entry["institution"]:
            entry["institution"] = SPLIT.split(line)[0].strip()
            rest = SPLIT.split(line)[1:]
            entry["detail"] = " · ".join(r.strip() for r in rest)
    if entry:
        draft.education.append(entry)


def _name_on_top(text: str) -> str:
    """A PDF with a side column gives that column first: contacts, skills and languages, then the name, the headline
    and the place, as LinkedIn's "Save to PDF" does. Put back on top, they read as any CV does. The name is the line
    that the e-mail address or the LinkedIn address spells."""
    keys = [_folded(m.group(0).split("@")[0]) for m in [EMAIL.search(text)] if m]
    keys += [_folded(m.group(0).rsplit("/", 1)[-1]) for m in [LINKEDIN.search(text)] if m]
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    for i, line in enumerate(lines):
        words = [_folded(w) for w in line.split()]
        if not 2 <= len(words) <= 5 or re.search(r"[@\d:/]", line):
            continue
        if any(len(w) > 1 and all(x in key for x in w) for key in keys for w in [{words[0], words[-1]} - {""}]):
            if not any(_heading(above) for above in lines[:i]):
                return text
            end = next((n for n in range(i + 1, min(i + 8, len(lines))) if _heading(lines[n])), i + 1)
            return "\n".join([*lines[i:end], *lines[:i], *lines[end:]])
    return text


def _undeclared_experience(sections: dict[str, list[str]]) -> list[str]:
    """The roles of a CV whose heading was not recognised: they sit in the section before it, dates and all."""
    for section in ("_header", "summary", "skills", "additional"):
        lines = sections.get(section, [])
        dated = [i for i, line in enumerate(lines) if DATE_RANGE.search(line) and _dates(line)]
        if dated:
            roles = []
            for line in lines[max(1 if section == "_header" else 0, dated[0] - 2):]:
                if DEGREE.match(line):
                    sections.setdefault("education", []).append(line)
                elif len(line) <= 60 and _LANGUAGE.search(_flat(line)) and LEVEL.search(line):
                    sections.setdefault("languages", []).append(line)
                else:
                    roles.append(line)
            return roles
    return []


# A short CV has too few words of its own to tell its language by ("ticket", "Active Directory"); its headings do.
_ITALIAN_HEADING = re.compile(r"^\W*(?:esperienz[ae]|istruzione|formazione|competenze|lingue)\b.{0,30}$", re.I)


def parse(text: str, source: str = "") -> Draft:
    draft = Draft(source=source, characters=len(text))
    sections = split_sections(_name_on_top(text))

    _identity(sections.get("_header", []), draft)
    if exp := sections.get("experience") or _undeclared_experience(sections):
        _experience(exp, draft)
    if summary := sections.get("summary"):
        draft.summary = " ".join(summary)
    if skills := sections.get("skills"):
        _skills(skills, draft)
    if langs := sections.get("languages"):
        _languages(langs, draft)
        draft.certifications += [l for l in langs if not LEVEL.search(l) and not LEVEL_KEY.search(l) and not _LANGUAGE.search(_flat(l)) and len(l) > 12]
    if not draft.languages:
        _languages_elsewhere(sections, draft)
    headings = sum(1 for line in text.split("\n") if _ITALIAN_HEADING.match(line))
    written_in = "it" if headings > 1 else detect_language(text, "")
    for lang in draft.languages:
        # Listed with no level: the language of the CV is the person's own, another one a working knowledge. Both are
        # shown to the person, who can correct them before the search.
        lang["level"] = lang["level"] or ("native" if lang["code"] == written_in else "B2")
    if written_in == "it" and "it" not in {lang["code"] for lang in draft.languages}:
        # Few Italians list Italian on a CV written in it.
        other = any(lang["level"] == "native" for lang in draft.languages)
        draft.languages.insert(0, {"code": "it", "name": "Italiano", "level": "C1" if other else "native"})
    if certs := sections.get("certifications"):
        draft.certifications += certs
    if edu := sections.get("education"):
        _education(edu, draft)

    for label, value in (("name", draft.name), ("email", draft.email), ("phone", draft.phone),
                         ("location", draft.location), ("summary", draft.summary),
                         ("skills", draft.skills), ("languages", draft.languages),
                         ("experience", draft.experience), ("education", draft.education)):
        if not value:
            draft.missing.append(label)
    return draft


TODO = "TODO — yours to write."


def starting_profile(example: dict[str, Any], tracks: list[dict[str, Any]]) -> dict[str, Any]:
    """A profile with the example's settings and nothing of its person, for a CV to be read into.

    The example is somebody invented. Whatever says who they are, what they did or where they would live starts empty,
    so that what a CV does not say stays unsaid instead of being theirs."""
    settings = {k: copy.deepcopy(v) for k, v in example["preferences"].items() if k not in ("locations_preferred", "language_gates")}
    # The CV's skills go under one heading, one that every track shows.
    shown = [t.get("skill_groups") or [] for t in tracks]
    group = next((k for k in (shown[0] if shown else []) if all(k in keys for keys in shown)), "hr_core")
    return {
        "identity": {k: "" for k in ("name", "headline", "location", "citizenship", "relocation", "phone", "email", "linkedin", "github")},
        "years_experience": None,
        "summaries": {t.get("summary_key", t["id"]): "" for t in tracks},
        "skill_groups": {group: {"label": "Skills", "items": []}},
        "experience": [], "projects": {"note": "", "items": []}, "education": [], "research": [], "additional_experience": [],
        "languages": [], "certifications": [],
        "preferences": {"locations_preferred": [], **settings, "language_gates": []},
        "search": {**copy.deepcopy(example["search"]), "linkedin_queries": []},
    }


def starting_answers(draft: Draft) -> dict[str, Any]:
    """The questions every application form asks: answered where the CV answers them, and still to write where not."""
    return {
        "_comment": "Written by `jsa import`. What starts with TODO the CV does not say: write it once, and it is in every packet.",
        "work_authorisation": TODO,
        "current_location": draft.location or TODO,
        "relocation": TODO,
        "remote_preference": TODO,
        "notice_period": TODO,
        "salary_expectation": TODO,
        "earliest_start": TODO,
        "languages": ", ".join(f"{lang['name']} ({lang['level']})" for lang in draft.languages) or TODO,
        "driving_licence": TODO,
        "why_this_company": "AUTO — written per application; see the cover letter.",
        "linkedin": draft.linkedin,
        "github": draft.github,
        "references": "Available on request.",
    }


def to_profile(draft: Draft, base: dict[str, Any]) -> dict[str, Any]:
    """What the CV says, written into `base`. What it does not say stays as `base` has it: pass one that is nobody's."""
    profile = copy.deepcopy(base)
    profile["_comment"] = ("Imported from a CV by `jsa import`, then edited by hand. "
                           "Factual only — the tailoring overlay may select and reorder "
                           "what is here, never invent.")
    identity = profile.setdefault("identity", {})
    for key, value in (("name", draft.name), ("headline", draft.headline),
                       ("location", draft.location), ("email", draft.email),
                       ("phone", draft.phone), ("linkedin", draft.linkedin),
                       ("github", draft.github)):
        if value:
            identity[key] = value

    if draft.summary:
        profile["summaries"] = {key: draft.summary for key in profile.get("summaries", {})} or \
                               {"hr_advisory": draft.summary}
    if draft.skills:
        groups = profile.setdefault("skill_groups", {})
        first = next(iter(groups), "hr_core")
        groups.setdefault(first, {"label": "Skills", "items": []})
        groups[first]["items"] = draft.skills
    if draft.languages:
        profile["languages"] = draft.languages
    if draft.experience:
        profile["experience"] = draft.experience
        if years := years_of_experience(draft.experience):
            profile["years_experience"] = years
    if draft.education:
        profile["education"] = draft.education
    if draft.certifications:
        profile["certifications"] = draft.certifications
    if draft.country:
        allowed = profile.setdefault("preferences", {}).setdefault("countries_allowed", [])
        if draft.country not in allowed:
            allowed.append(draft.country)
    return profile
