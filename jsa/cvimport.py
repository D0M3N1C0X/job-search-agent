"""Read an existing CV and turn it into a profile draft.

Nobody wants to retype their career. This reads the CV someone already has —
.docx, .pdf or plain text — and fills in as much of the profile as it can
recognise, then says plainly what it could not work out so a human can finish
the job.

Everything here is heuristic and admits it. A CV has no schema: the same
section is called Experience, Professional Experience or Esperienza, dates sit
anywhere, and half the layout meaning is carried by a font size this module
cannot see. So the parser aims to be *useful and honest* rather than complete —
it reports its own gaps instead of quietly inventing structure.
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .docx import extract_text as docx_text
from .models import canonical
from .pdftext import extract_bytes as pdf_bytes
from .pdftext import legibility
from .sources.ats import guess_country

# Section headings in the languages CVs across Europe are written in. Matched on a whole line,
# compared without accents, spaces or punctuation: "Doświadczenie zawodowe" is "doswiadczeniezawodowe".
SECTIONS: dict[str, list[str]] = {
    "summary": ["profile", "summary", "professional summary", "about", "about me", "profilo",
                "sommario", "chi sono", "profil", "kurzprofil", "zusammenfassung", "uber mich",
                "resume", "a propos", "perfil", "perfil profesional", "resumen", "sobre mi",
                "podsumowanie", "o mnie", "profiel", "samenvatting", "over mij", "resumo", "sobre mim"],
    "experience": ["experience", "professional experience", "work experience",
                   "employment", "employment history", "work history", "esperienza", "esperienze",
                   "esperienza professionale", "esperienze lavorative", "esperienze professionali",
                   "berufserfahrung", "erfahrung", "beruflicher werdegang", "werdegang", "praxiserfahrung",
                   "experience professionnelle", "experiences professionnelles", "parcours professionnel",
                   "experiencia", "experiencia profesional", "experiencia laboral", "doswiadczenie",
                   "doswiadczenie zawodowe", "przebieg kariery", "werkervaring", "ervaring", "loopbaan",
                   "experiencia profissional"],
    "education": ["education", "academic background", "formazione", "istruzione",
                  "formazione accademica", "ausbildung", "bildung", "bildungsweg", "studium",
                  "formation", "education et formation", "etudes", "educacion", "formacion",
                  "formacion academica", "estudios", "wyksztalcenie", "edukacja", "opleiding",
                  "opleidingen", "educacao", "formacao", "formacao academica"],
    "skills": ["skills", "core skills", "technical skills", "key skills", "competenze",
               "competenze tecniche", "competenze chiave", "kenntnisse", "fahigkeiten", "kompetenzen",
               "fachkenntnisse", "it kenntnisse", "competences", "competences techniques", "habilidades",
               "competencias", "conocimientos", "umiejetnosci", "kompetencje", "vaardigheden",
               "competenties", "competencias tecnicas"],
    "languages": ["languages", "languages & certifications", "languages and certifications",
                  "lingue", "lingue e certificazioni", "sprachen", "sprachkenntnisse", "langues",
                  "idiomas", "jezyki", "jezyki obce", "znajomosc jezykow", "talen", "talenkennis",
                  "linguas"],
    "certifications": ["certifications", "certificates", "certificazioni", "attestati", "zertifikate",
                       "zertifizierungen", "certificats", "certificaciones", "certificados", "certyfikaty",
                       "certificaten", "certificeringen", "certificacoes"],
    "projects": ["projects", "portfolio", "progetti", "people analytics projects", "projekte", "projets",
                 "proyectos", "projekty", "projecten", "projetos"],
    "research": ["research", "publications", "research & publications", "pubblicazioni",
                 "ricerca e pubblicazioni", "publikationen", "forschung", "publicaciones", "publikacje"],
    "additional": ["additional experience", "other experience", "altre esperienze",
                   "esperienze aggiuntive", "volunteering", "ehrenamt", "benevolat", "voluntariado",
                   "wolontariat", "vrijwilligerswerk"],
}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"\+?\d[\d\s().\-/]{7,}\d")
LINKEDIN = re.compile(r"(?:https?://)?(?:[\w-]+\.)?linkedin\.com/in/[\w%-]+", re.I)
GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w.-]+", re.I)

# Month names and abbreviations in English, Italian, German, French, Spanish, Polish, Dutch and Portuguese.
MONTH = (r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec"
         r"|Gen|Mag|Giu|Lug|Ago|Set|Ott|Dic"
         r"|Mär|Mrz|Mai|Okt|Dez|Janv|Févr|Fév|Avr|Juin|Juil|Août|Déc|Ene|Abr|Sty|Lut|Kwi|Maj|Cze|Lip|Sie|Wrz"
         r"|Paź|Lis|Gru|Mrt|Mei|Fev|Out|Dez)\w*\.?")
PRESENT = (r"Presente|Present|Current|Now|Attuale|Today|oggi|heute|aktuell|derzeit|jetzt|bis heute|présent"
           r"|aujourd'hui|actuel|actualidad|actual|obecnie|nadal|heden|nu|atual|hoje")
_WHEN = rf"(?:(?:{MONTH}\s*|\d{{1,2}}\s*[./]\s*)?\d{{4}}|{MONTH})"
# "Apr 2026 – Present", "2021 – 2025", "Nov 2025 - Jan 2026", "May – Oct 2025", "03/2019 – 06/2022",
# "seit 2021" is not a range and is not read.
DATE_RANGE = re.compile(
    rf"({_WHEN})\s*(?:[–—−-]|\b(?:to|until|bis|à|al|do|tot|até)\b)\s*({_WHEN}|{PRESENT})",
    re.I,
)
# Levels as CVs write them, in the same languages; what they mean in CEFR terms is in LEVEL_MEANS.
LEVEL = re.compile(
    r"\b(A1|A2|B1|B2|C1|C2|native(?: speaker)?|madrelingua|mother ?tongue|first language|fluent|bilingual"
    r"|muttersprache|muttersprachlich|langue maternelle|natif|native|nativo|nativa|lengua materna|ojczysty"
    r"|moedertaal|língua materna|fließend|fliessend|verhandlungssicher|courant|fluido|fluida|fluente|biegły"
    r"|vloeiend|advanced|avanzato|avancé|avanzado|zaawansowany|gevorderd|intermediate|intermedio"
    r"|intermédiaire|średniozaawansowany|basic|base|elementary|grundkenntnisse|notions|básico|podstawowy"
    r"|basis)\b", re.I)
LEVEL_MEANS = {
    "native": ("native", "native speaker", "madrelingua", "mother tongue", "first language", "bilingual",
               "muttersprache", "muttersprachlich", "langue maternelle", "natif", "nativo", "nativa",
               "lengua materna", "ojczysty", "moedertaal", "lingua materna"),
    "C1": ("fluent", "fliessend", "verhandlungssicher", "courant", "fluido", "fluida", "fluente", "biegly",
           "vloeiend", "advanced", "avanzato", "avance", "avanzado", "zaawansowany", "gevorderd"),
    "B1": ("intermediate", "intermedio", "intermediaire", "sredniozaawansowany"),
    "A2": ("basic", "base", "elementary", "grundkenntnisse", "notions", "basico", "podstawowy", "basis"),
}
# A language's name in English, Italian, its own tongue, German, French, Spanish, Polish, Dutch, Portuguese.
LANGUAGE_NAMES = {
    "en": "english inglese englisch anglais ingles angielski engels",
    "it": "italian italiano italienisch italien wloski italiaans",
    "de": "german tedesco deutsch allemand aleman niemiecki duits alemao",
    "fr": "french francese franzosisch francais frances francuski frans",
    "es": "spanish spagnolo spanisch espagnol espanol castellano hiszpanski spaans espanhol",
    "pt": "portuguese portoghese portugiesisch portugais portugues portugalski portugees",
    "nl": "dutch flemish olandese fiammingo niederlandisch neerlandais neerlandes holenderski nederlands vlaams",
    "pl": "polish polacco polnisch polonais polaco polski pools",
    "ro": "romanian rumeno rumanisch roumain rumano rumunski roemeens romana",
    "cs": "czech ceco tschechisch tcheque checo czeski tsjechisch cestina",
    "sk": "slovak slovacco slowakisch slovaque eslovaco slowacki slowaaks slovencina",
    "hu": "hungarian ungherese ungarisch hongrois hungaro wegierski hongaars magyar",
    "el": "greek greco griechisch grec griego grecki grieks",
    "sv": "swedish svedese schwedisch suedois sueco szwedzki zweeds svenska",
    "da": "danish danese danisch danois danes dunski deens dansk",
    "fi": "finnish finlandese finnisch finnois finlandes finski fins suomi",
    "no": "norwegian norvegese norwegisch norvegien noruego norweski noors norsk",
    "bg": "bulgarian bulgaro bulgarisch bulgare bulgarski bulgaars",
    "hr": "croatian croato kroatisch croate croata chorwacki hrvatski",
    "sr": "serbian serbo serbisch serbe serbio serbski",
    "sl": "slovenian slovene sloveno slowenisch esloveno slowenski sloveens",
    "lt": "lithuanian lituano litauisch lituanien litewski litouws",
    "lv": "latvian lettone lettisch letton leton lotewski lets",
    "et": "estonian estone estnisch estonien estonio estonski ests",
    "ga": "irish gaelic irlandese",
    "mt": "maltese",
    "uk": "ukrainian ucraino ukrainisch ukrainien ucraniano ukrainski oekraiens",
    "ru": "russian russo russisch russe ruso rosyjski",
    "tr": "turkish turco turkisch turc turecki turks",
    "ar": "arabic arabo arabisch arabe arabski",
    "zh": "chinese mandarin cinese chinesisch chinois chino chinski chinees",
    "ja": "japanese giapponese japanisch japonais japones japonski japans",
    "ko": "korean coreano koreanisch coreen koreanski",
    "hi": "hindi",
}
LANGUAGE_CODES = {name: code for code, names in LANGUAGE_NAMES.items() for name in names.split()}
SPLIT = re.compile(r"\s*[·•|;]\s*|\s{3,}")
# A list of skills or languages, where most CVs separate with commas too: "Go, Python (Django, FastAPI)".
# A comma inside brackets stays, and so do the commas of a place, which SPLIT is used for.
LIST = re.compile(r"\s*(?:[·•|;]|,(?![^()]*\)))\s*|\s{3,}")
BULLET = re.compile(r"^\s*[•·▪◦\-–—*]\s*")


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
REASONS = ("missing", "too_large", "docx_broken", "pdf_unreadable", "unsupported", "too_short", "unreadable")


def read_text(path: str | Path) -> tuple[str, str]:
    """Return (text, how it was read). Raises UnreadableCV when it is hopeless."""
    file = Path(path).expanduser()
    if not file.exists():
        raise UnreadableCV(f"{file} does not exist.", "missing")
    if file.stat().st_size > MAX_CV_BYTES:
        raise UnreadableCV(f"{file.name} is {file.stat().st_size // 2**20} MB — too large to be a CV.", "too_large")
    if file.suffix.lower() not in READABLE:
        raise UnreadableCV(f"I cannot read {file.suffix.lower() or 'that file'}. Supported: .docx, .pdf, .txt",
                           "unsupported")
    return read_bytes(file.read_bytes(), file.name)


READABLE = (".docx", ".pdf", ".txt", ".md", ".text")


def read_bytes(data: bytes, name: str) -> tuple[str, str]:
    """`read_text` for a CV already in memory, as the web app holds it: `name` says what kind of file it is."""
    suffix = Path(name).suffix.lower()
    if len(data) > MAX_CV_BYTES:
        raise UnreadableCV(f"{name} is {len(data) // 2**20} MB — too large to be a CV.", "too_large")
    if suffix == ".docx":
        try:
            text, how = docx_text(io.BytesIO(data)), "docx"
        except (zipfile.BadZipFile, KeyError, ValueError, zlib.error, EOFError,
                NotImplementedError) as exc:
            # Usually an old .doc renamed to .docx, or a file still syncing.
            raise UnreadableCV(
                f"{name} is not a readable .docx ({type(exc).__name__}: {exc}).\n"
                "  Open it in Word or Pages and save it again as .docx, or export it as PDF.",
                "docx_broken",
            ) from exc
    elif suffix == ".pdf":
        text, how = pdf_bytes(data), "pdf"
        quality = legibility(text)
        if not text or quality < 0.85:
            raise UnreadableCV(
                f"{name} did not yield readable text ({quality:.0%} usable characters).\n"
                "  This happens with scanned PDFs and with some exporters that embed fonts\n"
                "  without a character map. Export the same CV as .docx and import that, or\n"
                "  paste the text into a .txt file and import that instead.",
                "pdf_unreadable",
            )
    elif suffix in READABLE:
        text, how = data.decode("utf-8", errors="replace"), "text"
    else:
        raise UnreadableCV(
            f"I cannot read {suffix or 'that file'}. Supported: .docx, .pdf, .txt", "unsupported"
        )
    if len(text.strip()) < 200:
        raise UnreadableCV(f"{name} contains almost no text ({len(text.strip())} characters).", "too_short")
    return text, how


def _folded(text: str) -> str:
    """Letters only, without accents: how headings and level words are compared."""
    return re.sub(r"[^a-z]", "", canonical(text))


_HEADINGS = {_folded(label): section for section, labels in SECTIONS.items() for label in labels}


def _heading(line: str) -> str | None:
    """Which section a line announces, if any.

    Spaces are stripped before comparing, because designers letter-space
    headings ("P R O F E S S I O N A L  S U M M A R Y") and a PDF preserves
    that faithfully.
    """
    if len(line) > 60:
        return None
    cleaned = _folded(line)
    if not cleaned or len(cleaned) > 42:
        return None
    return _HEADINGS.get(cleaned)


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"_header": []}
    current = "_header"
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        found = _heading(line)
        if found:
            current = found
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _identity(header: list[str], draft: Draft) -> None:
    blob = "\n".join(header)
    if m := EMAIL.search(blob):
        draft.email = m.group(0)
    if m := LINKEDIN.search(blob):
        draft.linkedin = m.group(0).replace("https://", "").replace("http://", "")
    if m := GITHUB.search(blob):
        draft.github = m.group(0).replace("https://", "").replace("http://", "")
    for line in header:
        if m := PHONE.search(line):
            candidate = m.group(0).strip()
            if 8 <= len(re.sub(r"\D", "", candidate)) <= 15:
                draft.phone = candidate
                break

    if header:
        draft.name = header[0].strip()
        # A CV headline is the line under the name, usually with separators.
        for line in header[1:4]:
            if SPLIT.search(line) and not EMAIL.search(line) and not PHONE.search(line):
                if guess_country(line):
                    # "Berlin, Germany ·" when a narrow column wraps the e-mail to the next line.
                    place = [p for p in SPLIT.split(line) if p.strip() and not EMAIL.search(p) and not PHONE.search(p)]
                    draft.location, draft.country = " · ".join(place) or line, guess_country(line)
                elif not draft.headline:
                    draft.headline = line
            elif not draft.headline and _title_alone(line):
                draft.headline = line.strip()
        if not draft.location:
            for line in header[1:5]:
                if code := guess_country(line):
                    # "Milano, Italia · elena@example.org · +39 …": the place, without the contact details.
                    place = [p for p in SPLIT.split(line) if p.strip() and not EMAIL.search(p) and not PHONE.search(p)]
                    draft.location, draft.country = " · ".join(place) or line, code
                    break


_LEVEL_OF = {_folded(word): level for level, words in LEVEL_MEANS.items() for word in words}


def _title_alone(line: str) -> bool:
    """A job title on its own line under the name: "Senior Backend Engineer". Not an address, a
    contact detail or a place: no digit, no @, no link, a few words, no country named."""
    words = line.split()
    return (1 <= len(words) <= 8 and len(line) <= 70 and not re.search(r"[\d@/]|www\.|https?:", line)
            and not guess_country(line))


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


def _languages(lines: list[str], draft: Draft) -> None:
    seen = {lang["code"] for lang in draft.languages}
    for line in _unwrapped(lines):
        for piece in LIST.split(line):
            piece = piece.strip()
            levels = [m.group(1) for m in LEVEL.finditer(piece)] if piece else []
            if not levels:
                continue
            # "German (fluent, C1)": the CEFR level when there is one, "native" over anything else.
            cefr = [lv for lv in levels if re.fullmatch(r"[ABC][12]", lv, re.I)]
            native = [lv for lv in levels if _LEVEL_OF.get(_folded(lv)) == "native"]
            level = (native or cefr or levels)[0]
            name = piece
            for word in levels:
                name = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", name)
            name = re.sub(r"[(),:]", " ", name).strip(" -–—:")
            name = re.sub(r"\s+", " ", name)
            if not 2 <= len(name) <= 24:
                continue
            code = language_code(name)
            if code and code in seen:
                continue
            normalised = level.upper() if re.fullmatch(r"[ABC][12]", level, re.I) else _LEVEL_OF.get(_folded(level), "C1")
            seen.add(code)
            draft.languages.append({"code": code, "name": name.title(), "level": normalised})


def _skills(lines: list[str], draft: Draft) -> None:
    for line in _unwrapped(lines):
        body = re.sub(r"^[A-Za-zÀ-ÿ &]{3,28}:\s*", "", BULLET.sub("", line))
        for piece in LIST.split(body):
            piece = piece.strip(" .,")
            if 2 <= len(piece) <= 60:
                draft.skills.append(piece)


# What marks a line as the employer rather than the role, when a CV puts them on lines of their own.
COMPANY = re.compile(
    r"\b(?:Inc|Ltd|LLC|LLP|plc|GmbH|AG|KG|SE|S\.?p\.?A|S\.?r\.?l|SRL|SAS|SARL|SA|S\.A|BV|B\.V|NV|N\.V|AB|A/S|ASA|Oy"
    r"|Sp\.? z o\.?o|Corp|Corporation|Company|Group|Gruppe|Groupe|Holding|Bank|Banca|Bancaria|University|Universit\w*"
    r"|Hospital|Ospedale|Klinikum|Agency|Foundation|Fondazione|Stiftung)\b\.?", re.I)
# What marks it as the role: the head nouns of job titles in the languages read here.
ROLE = re.compile(
    r"\b(?:engineer|developer|manager|analyst|designer|scientist|specialist|consultant|director|lead|head"
    r"|officer|assistant|associate|coordinator|executive|partner|intern|trainee|nurse|recruiter|architect"
    r"|administrator|advisor|adviser|accountant|representative|technician|teacher|researcher|editor|writer"
    r"|owner|founder|operator|agent|clerk|controller|auditor|buyer|planner|producer|programmer|tester"
    r"|responsabile|addett[oa]|impiegat[oa]|specialista|tecnico|sviluppatore|ingegnere|consulente|direttore"
    r"|referent\w*|sachbearbeiter\w*|leiter\w*|entwickler\w*|berater\w*|ingenieur\w*|charg[ée]e?|responsable"
    r"|d[ée]veloppeu\w*|ing[ée]nieur\w*|desarrollador\w*|ingeniero\w*|t[ée]cnico|especialista|jefe|analista"
    r"|specjalista|kierownik|asystent\w*|programista)\b", re.I)
_AT = re.compile(r"\s+(?:at|@|presso|bei|chez)\s+", re.I)


def _role_and_company(pieces: list[str]) -> tuple[str, str]:
    """Which of the lines (or pieces of a line) written with a role is the title, and which the employer.
    The written order when nothing says otherwise, since most templates put the title first."""
    pieces = [p for p in pieces if p]
    if len(pieces) == 1 and len(parts := _AT.split(pieces[0], maxsplit=1)) == 2:
        pieces = parts
    if len(pieces) < 2:
        return (pieces[0] if pieces else ""), ""
    first, second = pieces[0], pieces[1]
    if (COMPANY.search(first) and not COMPANY.search(second)) or (ROLE.search(second) and not ROLE.search(first)):
        first, second = second, first
    return first, second


def _heads_a_role(line: str) -> bool:
    """A title or an employer, not a sentence: short, and no full stop after five words ("Inc." is fine)."""
    return len(line) <= 70 and not (line.endswith(".") and len(line.split()) > 4 and not COMPANY.search(line))


def _experience(lines: list[str], draft: Draft) -> None:
    """Roles and their dates. A role's title and employer can sit on the line of its dates (before or
    after them, split by "|", "·" or "at"), on the lines above the dates, or, as Europass does, on the
    lines below them; bullets follow."""
    entry: dict[str, Any] | None = None
    loose: list[str] = []  # lines with no bullet and no dates since the last bullet: a role's heading, maybe

    def settle() -> None:
        """Lines that turned out not to head a role: the employer if the role has none, else bullets."""
        if entry is None:
            loose.clear()
            return
        for line in loose:
            if not entry["company"] and not entry["bullets"] and len(line) < 110:
                parts = [p.strip() for p in SPLIT.split(line) if p.strip()]
                if not entry["title"]:
                    entry["title"], entry["company"] = _role_and_company(parts[:2] if len(parts) > 1 else [line])
                    continue
                entry["company"] = parts[0] if parts else line
                entry["location"] = " · ".join(parts[1:]) if len(parts) > 1 else ""
            else:
                entry["bullets"].append({"text": BULLET.sub("", line), "tracks": ["*"]})
        loose.clear()

    def close() -> None:
        if entry:
            # Dates with nothing readable around them still count for the years; the title says so.
            entry["title"] = entry["title"] or f"{entry['start']} – {entry['end']}"
            draft.experience.append(entry)

    for line in lines:
        match = DATE_RANGE.search(line)
        if match and len(line) < 160:
            around = line[:match.start()].strip(" ,–—-·|()[]") or line[match.end():].strip(" ,–—-·|()[]")
            pieces = [p.strip() for p in SPLIT.split(around) if p.strip()]
            heading: list[str] = []
            # The lines just above bare dates head the role: short, and not a sentence of the last one.
            while not pieces and loose and len(heading) < 2 and _heads_a_role(loose[-1]):
                heading.insert(0, loose.pop())
            settle()
            close()
            title, company = _role_and_company(pieces or heading)
            entry = {"title": title, "company": company, "location": "",
                     "start": match.group(1).strip(), "end": match.group(2).strip(), "bullets": []}
            continue
        if BULLET.match(line) or len(line) >= 110:
            settle()
            if entry is not None:
                entry["bullets"].append({"text": BULLET.sub("", line), "tracks": ["*"]})
            continue
        if entry is not None and entry["title"] and entry["company"] and not entry["bullets"] and not loose:
            # A line under a role that already has both: its place, or its first bullet without a mark.
            entry["bullets"].append({"text": line, "tracks": ["*"]})
            continue
        loose.append(line)
    settle()
    close()


_MONTHS = [
    "jan gen ene sty janv", "feb fev lut fevr", "mar mrz mrt", "apr abr avr kwi",
    "may mag mai maj mei", "jun giu juin cze", "jul lug juil lip", "aug ago aout sie",
    "sep set wrz sept", "oct ott okt out paz", "nov lis", "dec dic dez gru",
]


def _month(word: str) -> int:
    folded = canonical(word)[:4]
    for number, names in enumerate(_MONTHS, start=1):
        if any(folded.startswith(name) for name in names.split()):
            return number
    return 0


def _point(text: str, today: date, *, end: bool) -> int | None:
    """A date of a range as months since year 0; the present when it says so, None when unreadable."""
    if re.fullmatch(PRESENT, text.strip(), re.I):
        return today.year * 12 + today.month - 1
    year = re.search(r"\d{4}", text)
    if not year:
        return None
    month = 0
    if number := re.match(r"\s*(\d{1,2})\s*[./]", text):
        month = int(number.group(1)) if 1 <= int(number.group(1)) <= 12 else 0
    elif word := re.match(r"\s*([^\W\d]+)", text):
        month = _month(word.group(1))
    # A year alone covers the whole year: "2019 – 2021" is three calendar years, at most.
    month = month or (12 if end else 1)
    return int(year.group(0)) * 12 + month - 1


def years_of_experience(experience: list[dict[str, Any]], today: date | None = None) -> int:
    """Whole years the roles of a CV cover, overlaps counted once. 0 when no role has readable dates."""
    today = today or date.today()
    spans: list[tuple[int, int]] = []
    for role in experience:
        start = _point(str(role.get("start", "")), today, end=False)
        stop = _point(str(role.get("end", "")), today, end=True)
        if start is None or stop is None or stop < start:
            continue
        spans.append((start, stop + 1))
    months, reach = 0, -1
    for start, stop in sorted(spans):
        start = max(start, reach)
        if stop > start:
            months += stop - start
            reach = stop
    return min(50, months // 12)


def _education(lines: list[str], draft: Draft) -> None:
    entry: dict[str, str] | None = None
    for line in lines:
        match = DATE_RANGE.search(line) or re.search(r"\b(19|20)\d{2}\b", line)
        looks_like_degree = re.search(
            r"\b(BSc|MSc|BA|MA|MBA|PhD|Laurea|Master|Diploma|Bachelor|Degree|LM-\d+|L-\d+)\b",
            line, re.I)
        if looks_like_degree or (match and entry is None):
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


def parse(text: str, source: str = "") -> Draft:
    draft = Draft(source=source, characters=len(text))
    sections = split_sections(text)

    _identity(sections.get("_header", []), draft)
    if summary := sections.get("summary"):
        draft.summary = " ".join(summary)
    if skills := sections.get("skills"):
        _skills(skills, draft)
    if langs := sections.get("languages"):
        _languages(langs, draft)
        draft.certifications += [l for l in langs if not LEVEL.search(l) and len(l) > 12]
    if certs := sections.get("certifications"):
        draft.certifications += certs
    if exp := sections.get("experience"):
        _experience(exp, draft)
    if edu := sections.get("education"):
        _education(edu, draft)

    for label, value in (("name", draft.name), ("email", draft.email), ("phone", draft.phone),
                         ("location", draft.location), ("summary", draft.summary),
                         ("skills", draft.skills), ("languages", draft.languages),
                         ("experience", draft.experience), ("education", draft.education)):
        if not value:
            draft.missing.append(label)
    return draft


def to_profile(draft: Draft, base: dict[str, Any]) -> dict[str, Any]:
    """Merge a draft into the example profile's shape, keeping its defaults."""
    import copy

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
