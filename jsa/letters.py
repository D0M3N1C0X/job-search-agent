"""A cover letter put together from what is true: the CV's own lines, the posting, and the person's words.

The web app writes letters without a server and without a language model, so it does the part that can be done
by rule and leaves the rest, marked, to the person. By rule: which lines of the CV answer this posting, the
skills it asks for that the person has, what it asks for that they lack, the shape of the letter and its
language. To the person: why this employer. Nothing here states a fact that is not in the CV, in the posting or
in the choices the person confirmed; a sentence that could be false (moving there, for one) is offered, never
written in.

`outline` gives the page the parts; `letter_docx` makes the Word file from what the person ended up with.
"""

from __future__ import annotations

import io
import re
from typing import Any

from .docx import Document
from .models import canonical
from .score import detect_language

LANGUAGES = ("en", "it")
EVIDENCE = 6                # CV lines offered; the best of them start chosen
CHOSEN = 2
QUOTES = 3                  # sentences of the posting about the employer, to write the first paragraph from

MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
    "it": ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"),
}
GREETING = {"en": "Dear Hiring Team,", "it": "Gentile team di selezione,"}
SIGN_OFF = {"en": "Kind regards,", "it": "Cordiali saluti,"}
SUBJECT = {"en": "Application: {role}", "it": "Candidatura: {role}"}

# Sentences that could be anyone's. The page points at them while the person writes; it never blocks.
EMPTY_PHRASES = {
    "en": ("passionate", "team player", "hard-working", "hardworking", "results-driven", "dynamic", "fast learner",
           "perfect fit", "dream job", "think outside the box", "go-getter", "i am writing to apply"),
    "it": ("appassionato", "appassionata", "dinamico", "dinamica", "motivato", "motivata", "solare", "spiccate doti",
           "problem solving", "lavoro in team", "azienda leader", "con la presente", "candidato ideale",
           "candidata ideale"),
}

LANGUAGE_NAMES = {
    "it": {"english": "l’inglese", "german": "il tedesco", "french": "il francese", "dutch": "l’olandese",
           "polish": "il polacco", "spanish": "lo spagnolo", "italian": "l’italiano", "portuguese": "il portoghese",
           "swedish": "lo svedese", "danish": "il danese", "czech": "il ceco", "hungarian": "l’ungherese",
           "romanian": "il rumeno", "finnish": "il finlandese", "greek": "il greco", "norwegian": "il norvegese",
           "russian": "il russo", "turkish": "il turco", "ukrainian": "l’ucraino"},
}
_LANGUAGE_GATE = re.compile(r"requires (.+?) at ~(\w+) \(profile: (.+?)\)")

# How a CV line starts decides how it becomes a sentence. English: a past verb follows "I". Italian: a participle
# follows "ho". Anything else ("Payroll for 200 people", "Gestione delle paghe") is quoted as the work it names.
_PAST = frozenset("""led built ran wrote grew cut set won made drove taught sold brought took kept oversaw began
    spoke held found gave bought hired""".split())
_PARTICIPLE = re.compile(r"^(?!mercato|stato|risultato|candidato|contratto|supporto)\w{3,}(?:ato|ito|uto)$")
_PARTICIPLES = frozenset("""ridotto scritto svolto gestito diretto condotto prodotto introdotto aperto chiuso vinto
    raggiunto assunto redatto tradotto""".split())
_NOT_ED = frozenset("need seed speed feed".split())

_EMPLOYER = {
    "en": re.compile(r"\b(we|our|us|founded|mission|customers)\b", re.I),
    "it": re.compile(r"\b(siamo|nostr[aeio]|fondat[ao]|azienda|clienti|missione)\b", re.I),
}
# Said by every posting, so nothing to answer: equal opportunity, how to apply, what the offer includes.
_BOILERPLATE = re.compile(
    r"equal opportunit|regardless of|discriminat|disabilit|cookie|privacy|gdpr|apply|appl(?:y|ication)|cv\b|"
    r"résumé|resume|benefit|salary|bonus|holiday|pension|insurance|recruit|agenc|pari opportunit|candidatur|"
    r"retribuzion|ferie|selezione|entrambi i sessi|d\.?\s?lgs|https?:|@", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def letter_language(posting: dict[str, Any]) -> str:
    """Italian for a posting in Italian, English for any other: the two languages the app can write in."""
    found = detect_language(f"{posting.get('title', '')}\n{posting.get('description', '')}")
    return found if found in LANGUAGES else "en"


def long_date(iso: str, language: str) -> str:
    year, month, day = (int(part) for part in iso[:10].split("-"))
    return f"{day} {MONTHS[language][month - 1]} {year}"


def listed(items: list[str], language: str) -> str:
    """'Python, SQL and dbt', 'Python, SQL e dbt'."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {'and' if language == 'en' else 'e'} {items[-1]}"


def _has(term: str, text: str) -> bool:
    """A term inside a text, both canonical, on word boundaries."""
    folded = canonical(term)
    return bool(folded) and f" {folded} " in f" {text} "


def shared_skills(own: list[str], posting: dict[str, Any]) -> list[str]:
    """The person's skills the posting names, in the person's order and spelling."""
    text = canonical(f"{posting.get('title', '')} {posting.get('description', '')}")
    return [s for s in dict.fromkeys(own) if _has(s, text)]


def as_posted(skill: str, posting: dict[str, Any]) -> str:
    """A skill as the posting writes it inside a sentence: 'recruitment' there, 'Python' there, and not 'Recruitment'."""
    if skill[1:] != skill[1:].lower():
        return skill
    inside = re.search(rf"(?<=[\w,;/(] ){re.escape(skill.lower())}\b", str(posting.get("description", "")))
    return skill.lower() if inside else skill


def _lower_first(text: str) -> str:
    """'Built models' continues a sentence as 'built models'; 'SQL models' and 'Python' stay as they are."""
    word = text.split(" ", 1)[0]
    return text if word[1:] != word[1:].lower() else text[:1].lower() + text[1:]


def as_sentence(line: str, title: str, company: str, language: str, *, again: bool = False) -> str:
    """One CV line as a sentence of the letter, saying what the line says and nothing else.

    `again` is how it reads right after another line of the same job, which has already been named.
    """
    said = re.sub(r"\s+", " ", line).strip().rstrip(".;,")
    first = re.sub(r"\W", "", said.split(" ", 1)[0]).lower()
    if language == "it":
        where = ", ".join(x for x in (f"In {company}" if company else "", f"come {title}" if title else "") if x)
        where = "Nello stesso lavoro" if again else where[:1].upper() + where[1:]
        lead = "" if not where else f"{where} " if again else f"{where}, "
        if first == "ho":
            text = f"{lead}{_lower_first(said)}"
        elif first in _PARTICIPLES or _PARTICIPLE.match(first):
            text = f"{lead}ho {'anche ' if again else ''}{_lower_first(said)}"
        else:
            text = f"{where}: {_lower_first(said)}" if where else said
    else:
        named = " at ".join(x for x in (title, company) if x)
        where = "In the same job" if again else "" if not named else f"As {named}" if title else f"At {company}"
        lead = "" if not where else f"{where} " if again else f"{where}, "
        if first in _PAST or (first.endswith("ed") and first not in _NOT_ED):
            text = f"{lead}I {'also ' if again else ''}{_lower_first(said)}"
        else:
            text = f"{where}: {_lower_first(said)}" if where else said
    return f"{text[:1].upper()}{text[1:]}."


def evidence(cv: dict[str, Any], posting: dict[str, Any], own: list[str], language: str) -> list[dict[str, Any]]:
    """The CV's lines that answer this posting, best first: the skills they share with it, then its other words."""
    text = canonical(f"{posting.get('title', '')} {posting.get('description', '')}")
    words = {w for w in text.split() if len(w) > 4}
    skills = shared_skills(own, posting)
    found = []
    for r, role in enumerate(cv.get("experience", [])):
        for b, bullet in enumerate(role.get("bullets", [])):
            line = str(bullet.get("text", "")).strip()
            folded = canonical(line)
            if len(line) < 12:
                continue
            hits = [s for s in skills if _has(s, folded)]
            common = len(words & set(folded.split()))
            # A recent job says more than an old one, and a line with a figure says more than one without.
            points = 3 * len(hits) + min(common, 4) + (1 if re.search(r"\d", line) else 0) - min(r, 3) * 0.5
            title, company, said = str(role.get("title", "")), str(role.get("company", "")), line[:400]
            found.append((-points, r, b, {
                "line": said, "title": title, "company": company, "role": r, "skills": hits,
                "text": as_sentence(said, title, company, language),
                "again": as_sentence(said, title, company, language, again=True),
            }))
    best = [item for *_, item in sorted(found, key=lambda f: f[:3])][:EVIDENCE]
    return [{**item, "id": i, "chosen": i < CHOSEN} for i, item in enumerate(best)]


def quotes(posting: dict[str, Any]) -> list[str]:
    """What the posting says of the employer, for the person to answer in their own words. Shown, never written in."""
    language = letter_language(posting)
    out: list[str] = []
    for sentence in _SENTENCE.split(str(posting.get("description", ""))):
        said = re.sub(r"\s+", " ", sentence).strip(" •-–*")
        if 50 <= len(said) <= 240 and _EMPLOYER[language].search(said) and not _BOILERPLATE.search(said) and said not in out:
            out.append(said)
        if len(out) == QUOTES:
            break
    return out


def gaps(breakdown: dict[str, Any], language: str) -> list[dict[str, str]]:
    """What the posting asks for that the person lacks, as plain sentences: a language's level, years of work."""
    out: list[dict[str, str]] = []
    for gate in breakdown.get("gates", []):
        m = _LANGUAGE_GATE.search(str(gate.get("reason", ""))) if gate.get("gate") == "language" else None
        if not m:
            continue
        name, need, have = m.groups()
        if language == "it":
            lang = LANGUAGE_NAMES["it"].get(name.lower(), name)
            need = "madrelingua" if need == "native" else need
            text = f"Chiedete {lang} a livello {need}; " + ("io non lo parlo ancora." if have == "none" else f"il mio è {have}.")
        else:
            need = "native level" if need == "native" else need
            text = f"You ask for {name} at {need}; " + ("I do not speak it yet." if have == "none" else f"mine is {have}.")
        out.append({"id": "language", "text": text})
    seniority = breakdown.get("seniority") or {}
    asked, have_years = int(seniority.get("years_required") or 0), int(seniority.get("years_profile") or 0)
    if asked > have_years > 0:
        if language == "it":
            text = f"Chiedete {asked} anni di esperienza; io ne ho {have_years if have_years > 1 else 'uno'}."
        else:
            text = f"You ask for {asked} years of experience; I have {have_years}."
        out.append({"id": "years", "text": text})
    return out


def asks(shared: list[str], language: str) -> str:
    """The sentence that opens the evidence: what they ask for that the person's CV or choices list as a skill."""
    if not shared:
        return ""
    names = listed(shared[:4], language)
    if language == "it":
        return f"Nell’annuncio chiedete {names}: {'competenze' if len(shared) > 1 else 'una competenza'} che ho."
    return f"You ask for {names}: {'skills' if len(shared) > 1 else 'a skill'} I have."


def closings(posting: dict[str, Any], city: str, language: str) -> list[dict[str, Any]]:
    """Ways to end. The last line is always fine; moving is the person's to say, so it starts unticked."""
    place = str(posting.get("location", "")).split(",")[0].strip()
    out = []
    if place and posting.get("remote") != "remote" and canonical(place) != canonical(city) and not re.search(r"\bremote\b", place, re.I):
        base = {"en": f"I live in {city} and" if city else "I", "it": f"Vivo a {city} e" if city else ""}[language]
        text = f"{base} can move to {place}." if language == "en" else f"{base} posso trasferirmi a {place}.".strip()
        out.append({"id": "move", "text": text[:1].upper() + text[1:], "chosen": False})
    out.append({"id": "talk", "chosen": True,
                "text": "I would be glad to talk it through." if language == "en" else "Mi farebbe piacere parlarne con voi."})
    return out


def outline(cv: dict[str, Any], sender: dict[str, str], posting: dict[str, Any], breakdown: dict[str, Any],
            settings: dict[str, Any], today: str, language: str | None = None) -> dict[str, Any]:
    """The parts of a letter for this posting, for the person to choose from, change and complete."""
    lang = language if language in LANGUAGES else letter_language(posting)
    own = list(settings.get("skills") or []) + [s for g in (cv.get("skill_groups") or {}).values() for s in g.get("items", [])]
    lines = evidence(cv, posting, own, lang)
    written = " ".join(str(b.get("text", "")) for r in cv.get("experience", []) for b in r.get("bullets", []))
    cv_language = detect_language(written) if written else ""
    return {
        "language": lang,
        "company": str(posting.get("company", "")),
        "role": str(posting.get("title", "")),
        "date": long_date(today, lang),
        "subject": SUBJECT[lang].format(role=posting.get("title", "")),
        "greeting": GREETING[lang],
        "sign_off": SIGN_OFF[lang],
        "sender": {k: sender.get(k, "") for k in ("name", "email", "phone", "location")},
        "has_cv": bool(cv.get("experience")),
        # A CV in one language and a letter in another: its lines are offered as they are, and the page says so.
        "translate": bool(lines) and cv_language != lang,
        "quotes": quotes(posting),
        "asks": asks([as_posted(s, posting) for s in shared_skills(own, posting)], lang),
        "evidence": lines,
        "gaps": gaps(breakdown, lang),
        "closings": closings(posting, str(settings.get("city") or ""), lang),
        "empty_phrases": list(EMPTY_PHRASES[lang]),
    }


def letter_docx(letter: dict[str, Any]) -> bytes:
    """The letter as a Word file, from the text the person approved on the page."""
    name = str(letter.get("name", "")).strip()
    doc = Document(title=str(letter.get("subject", ""))[:200], author=name, base_size=11)
    if name:
        doc.name(name)
    if contact := str(letter.get("contact", "")).strip():
        doc.contact(contact)
    doc.spacer(10)
    for line in (letter.get("company", ""), letter.get("date", "")):
        if line:
            doc.paragraph(str(line))
    doc.spacer(6)
    doc.paragraph(str(letter.get("subject", "")), style="RoleLine")
    doc.spacer(4)
    doc.paragraph(str(letter.get("greeting", "")))
    for paragraph in letter.get("paragraphs", []):
        if str(paragraph).strip():
            doc.paragraph(str(paragraph).strip())
    doc.spacer(6)
    doc.paragraph(str(letter.get("sign_off", "")))
    if name:
        doc.paragraph(name)
    out = io.BytesIO()
    doc.write(out)
    return out.getvalue()
