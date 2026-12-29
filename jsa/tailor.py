"""The CV a person already has, put in the order one posting asks for.

The web app does it without a server and without a language model, so it does what a rule can: which lines of each job
answer the posting and go first, which skills the posting names, the dates and the headings in the language of the
application. It selects, orders and says again; it adds nothing. A skill the posting names and the CV does not is shown
to the person as a question, never written in, and a line left out is still on the page, one tick away.

`outline` gives the page the parts; `resume_docx` makes the Word file from what the person ended up with.
"""

from __future__ import annotations

import io
import re
from typing import Any

from .bridge import Bridge, Pair, content, same, stem
from .docx import Document
from .esco import Esco
from .letter_words import said_in, spoken, written_in
from .letters import LANGUAGES, MONTHS, _has, cv_language, letter_language, shared_skills
from .models import canonical
from .score import detect_language

# How many lines of each job start on the page, the latest job first: two pages hold about sixteen.
KEEP = (6, 5, 4, 3)
KEEP_OLDER = 2
MOST_LINES = 16
WHY = 4                     # words of the posting shown beside a line that answers it
LEFT_OUT = 8                # skills of the posting that the CV does not name, to ask about
WORDS_A_PAGE = 480

HEADINGS = {
    "en": {"summary": "Profile", "skills": "Skills", "experience": "Experience", "education": "Education",
           "languages": "Languages", "certifications": "Certificates"},
    "it": {"summary": "Profilo", "skills": "Competenze", "experience": "Esperienza", "education": "Formazione",
           "languages": "Lingue", "certifications": "Certificazioni"},
}
_NOW = {"en": "present", "it": "oggi"}
_NOW_WORDS = frozenset("""present presente now oggi today current attuale attualmente corso heute aujourd'hui actualidad
    ongoing""".split())
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?\.?")


def _month(word: str) -> int | None:
    """0 for "January", "Jan.", "gennaio" and "gen"; None for a word that is no month."""
    said = word.rstrip(".").lower()
    if len(said) < 3:
        return None
    for names in MONTHS.values():
        for i, name in enumerate(names):
            if said == name.lower() or (len(said) <= 4 and name.lower().startswith(said)):
                return i
    return None


def when(text: str, language: str) -> str:
    """A date as the CV writes it, said in the other language: "marzo 2019" is "March 2019", "presente" is "present"."""
    def say(match: re.Match[str]) -> str:
        word = match.group(0)
        if word.rstrip(".").lower() in _NOW_WORDS:
            return _NOW[language]
        month = _month(word)
        return word if month is None else MONTHS[language][month]

    said = _WORD.sub(say, re.sub(r"\b(?:in corso|ad oggi|a oggi|to date)\b", _NOW[language], text.strip(), flags=re.I))
    return said[:1].upper() + said[1:] if said and said != _NOW[language] and language == "en" else said


def _answers(line: str, asked: list[str], shared: dict[str, Pair]) -> tuple[float, list[str]]:
    """How much a line of the CV answers the posting, and with what: the skills, then the posting's own words."""
    folded = canonical(line)
    hits = [s for s in asked if _has(s, folded)]
    pairs = dict.fromkeys(shared[s] for s in content(line) if s in shared)
    said = {stem(w) for h in hits for w in canonical(h).split()}
    also = [p for p in pairs if stem(canonical(p.word)) not in said]
    points = min(sum(1 if p.sure else 0.5 for p in also), 5)
    why = dict.fromkeys(p.word for p in also if p.sure)
    return 3 * len(hits) + points + (0.25 if re.search(r"\d", line) else 0), [*hits, *why][:WHY]


def _roles(cv: dict[str, Any], posting: dict[str, Any], asked: list[str], language: str, usual: str,
           esco: Esco | None, bridge: Bridge | None) -> list[dict[str, Any]]:
    """The jobs in the CV's order, each with its lines: those that answer the posting first, the others after them."""
    text = f"{posting.get('title', '')}\n{posting.get('description', '')}"
    ours = "\n".join(str(b.get("text", "")) for role in cv.get("experience", []) for b in role.get("bullets", []))
    shared = same(ours, text, usual or language, detect_language(text) or "en", bridge)
    room, out = MOST_LINES, []
    for r, role in enumerate(cv.get("experience", [])):
        ranked = []
        for b, bullet in enumerate(role.get("bullets", [])):
            line = re.sub(r"\s+", " ", str(bullet.get("text", ""))).strip()
            if line:
                points, hits = _answers(line, asked, shared)
                ranked.append((-points, b, line, hits))
        ranked.sort(key=lambda x: x[:2])
        keep = min(KEEP[r] if r < len(KEEP) else KEEP_OLDER, room)
        lines = [{"text": line, "why": hits, "on": i < keep, "was": b,
                  "from": tongue if (tongue := written_in(line, usual) or language) != language else ""}
                 for i, (_, b, line, hits) in enumerate(ranked)]
        room -= min(keep, len(lines))
        title = spoken(str(role.get("title", "")).strip())
        tongue = written_in(title, usual) or language
        said = title if usual == language or tongue == language else said_in(esco, title, language)
        out.append({
            "title": title, "said_title": said[:1].upper() + said[1:] if said else title,
            "from": tongue if not said and tongue != language else "",
            "company": str(role.get("company", "")).strip(), "location": str(role.get("location", "")).strip(),
            "start": when(str(role.get("start", "")), language), "end": when(str(role.get("end", "")), language),
            "lines": lines,
        })
    return out


def _skills(own: list[str], confirmed: list[str], asked: list[str], usual: str, language: str,
            bridge: Bridge | None) -> list[dict[str, Any]]:
    """The CV's skills and the ones the person confirmed in the search, those the posting names first. One in the CV's
    language is said in English when it has a name there, and is marked as still to translate when it has none."""
    seen: dict[str, str] = {}
    for skill in [*own, *confirmed]:
        if (text := str(skill).strip()) and canonical(text) not in seen:
            seen[canonical(text)] = text
    first = {canonical(s) for s in asked}
    out = []
    for key, text in sorted(seen.items(), key=lambda kv: kv[0] not in first):
        foreign = usual != language and bridge is not None and (
            bridge.foreign(text, usual, language) or written_in(text) == usual)
        said = bridge.in_english(text, usual) if foreign and bridge and language == "en" else ""
        out.append({"text": text, "said": said, "from": usual if foreign and not said else "", "asked": key in first})
    return out


def _not_said(cv: dict[str, Any], breakdown: dict[str, Any], own: list[str]) -> list[str]:
    """What the posting names of the trade and the CV does not say anywhere: a question for the person, not a skill."""
    named = breakdown.get("skills") or {}
    roles = [f"{r.get('title', '')} {' '.join(str(b.get('text', '')) for b in r.get('bullets', []))}" for r in cv.get("experience", [])]
    schools = [f"{e.get('degree', '')} {e.get('detail', '')}" for e in cv.get("education", [])]
    said = canonical(" ".join([*own, *roles, *schools, *map(str, cv.get("certifications", [])), _summary(cv)]))
    asked = dict.fromkeys(str(s) for s in [*(named.get("must_have") or []), *(named.get("nice_to_have") or [])])
    return [s for s in asked if not _has(s, said)][:LEFT_OUT]


def _summary(cv: dict[str, Any]) -> str:
    return next((re.sub(r"\s+", " ", str(s)).strip() for s in (cv.get("summaries") or {}).values() if str(s).strip()), "")


def _foreign(text: str, usual: str, language: str) -> str:
    tongue = written_in(text, usual) or language
    return tongue if tongue != language else ""


def outline(cv: dict[str, Any], sender: dict[str, str], posting: dict[str, Any], breakdown: dict[str, Any],
            settings: dict[str, Any], language: str | None = None, esco: Esco | None = None,
            bridge: Bridge | None = None) -> dict[str, Any]:
    """The parts of a CV for this posting, in the order it asks for, for the person to check, change and complete."""
    lang = language if language in LANGUAGES else letter_language(posting)
    usual = cv_language(cv)
    own = [str(s) for g in (cv.get("skill_groups") or {}).values() for s in g.get("items", [])]
    confirmed = [str(s) for s in settings.get("skills") or []]
    asked = shared_skills([*own, *confirmed], posting)
    summary = _summary(cv)
    headline = spoken(str((cv.get("identity") or {}).get("headline", "")).strip())
    said = headline if not headline or not _foreign(headline, usual, lang) else said_in(esco, headline, lang)
    certificates = [str(c).strip() for c in cv.get("certifications", []) if str(c).strip()]
    schools = []
    for entry in cv.get("education", []):
        degree = str(entry.get("degree", "")).strip()
        where = ", ".join(x for x in (str(entry.get(k, "")).strip() for k in ("institution", "detail")) if x)
        if degree or where:
            schools.append({"text": degree or where, "where": where if degree else "", "grade": str(entry.get("grade", "")).strip(),
                            "date": when(str(entry.get("date", "")), lang), "from": _foreign(degree or where, usual, lang)})
    return {
        "language": lang,
        "company": str(posting.get("company", "")),
        "role": str(posting.get("title", "")),
        "sender": {k: sender.get(k, "") for k in ("name", "email", "phone", "location")},
        "has_cv": bool(cv.get("experience") or cv.get("education")),
        "headings": HEADINGS[lang],
        "headline": {"text": said[:1].upper() + said[1:] if said else headline, "from": "" if said else _foreign(headline, usual, lang)},
        "summary": {"text": summary, "from": _foreign(summary, usual, lang) if summary else ""},
        "skills": _skills(own, confirmed, asked, usual, lang, bridge),
        "not_said": _not_said(cv, breakdown, [*own, *confirmed]),
        "roles": _roles(cv, posting, asked, lang, usual, esco, bridge),
        "education": schools,
        "languages": [{"code": x["code"], "level": x["level"]} for x in settings.get("languages") or cv.get("languages", [])
                      if x.get("code") and x.get("level")],
        "certifications": [{"text": c, "from": _foreign(c, usual, lang)} for c in certificates],
        "words_a_page": WORDS_A_PAGE,
    }


def resume_docx(resume: dict[str, Any]) -> bytes:
    """The CV as a Word file, from what the person approved on the page: plain headings and lines, as the programs that
    read applications want them, with no table, no text box and no picture."""
    def text(value: Any) -> str:
        return re.sub(r"\s+", " ", str(value or "")).strip()

    language = resume.get("language") if resume.get("language") in LANGUAGES else "en"
    headings = HEADINGS[str(language)]
    name = text(resume.get("name"))
    doc = Document(title=f"CV {name}".strip(), author=name, language="it-IT" if language == "it" else "en-GB")
    if name:
        doc.name(name)
    for line in (resume.get("headline"), resume.get("contact")):
        if text(line):
            doc.contact(text(line))
    if summary := text(resume.get("summary")):
        doc.section(headings["summary"])
        doc.paragraph(summary)
    if skills := [text(s) for s in resume.get("skills") or [] if text(s)]:
        doc.section(headings["skills"])
        doc.paragraph(" · ".join(skills))
    if roles := resume.get("roles") or []:
        doc.section(headings["experience"])
        for role in roles:
            doc.role(", ".join(x for x in (text(role.get("title")), text(role.get("company"))) if x), text(role.get("dates")))
            if place := text(role.get("location")):
                doc.meta(place)
            for line in role.get("lines") or []:
                if text(line):
                    doc.bullet(text(line))
    if schools := resume.get("education") or []:
        doc.section(headings["education"])
        for school in schools:
            doc.role(text(school.get("title")), text(school.get("date")))
            if where := text(school.get("where")):
                doc.meta(where)
    if languages := [text(x) for x in resume.get("languages") or [] if text(x)]:
        doc.section(headings["languages"])
        doc.paragraph(" · ".join(languages))
    if certificates := [text(c) for c in resume.get("certifications") or [] if text(c)]:
        doc.section(headings["certifications"])
        for line in certificates:
            doc.bullet(line)
    out = io.BytesIO()
    doc.write(out)
    return out.getvalue()
