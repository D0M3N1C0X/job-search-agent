"""What an interview for a posting is likely to ask, and what of the CV answers it.

The web app prepares interviews the way it writes letters: without a server and without a language model. By rule:
which questions the posting itself raises (the skills it names, the papers it wants, the language and the years it
asks for), which lines of the CV answer them, and what the posting leaves unsaid, to ask back. To the person: the
answers. No employer has said they will ask any of this, and the page says so.

`prepare` names the questions and orders them; their words, in Italian and English, are in docs/app/interview.json,
with the questions typical of each kind of job.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any

from .esco import Esco
from .gaps import Requirements, language_asked
from .letters import as_posted, evidence, letter_language, opening, quotes, shared_skills
from .models import canonical
from .score import detect_language

SKILLS = 3                  # questions on what the person can do and the posting names
NAMED = 2                   # when there is none: on what the trade does and the posting names
PAPERS = 2                  # on a paper or a tool it names and the person has not said they have
LINES = 3                   # CV lines offered for one question

# What a posting says when it says it, in the languages of the feed. A miss offers a question already answered, no more.
_CONTRACT = re.compile(
    r"\b(?:permanent|fixed[- ]term|temporary|indefinite|open[- ]ended|unbefristet\w*|befristet\w*|festanstellung|cdi|cdd|"
    r"indeterminato|determinato|vast contract|vaste aanstelling|onbepaalde|bepaalde tijd|tijdelijk\w*|indefinido|temporal|"
    r"sem termo|a termo|efetivo|tillsvidare\w*|visstid\w*|fastansæt\w*|tidsbegrænset|fast stilling|vikariat|"
    r"umowa o pracę|umowę o pracę|czas nieokreślony|czas określony|vakituinen|määräaikainen|hpp|határozatlan)\b", re.I)
_HELP = re.compile(
    r"\brelocat\w+|\baccommodation\b|\bhousing\b|\bumzug\w*|\bunterkunft\b|\bwohnung\w*|\blogement\b|\brelogement\b|\balloggio\b|"
    r"\btrasferimento\b|\bhuisvesting\b|\balojamiento\b|\breubicaci\w+|\balojamento\b|\bbolig\b|\bflytt\w*|\bzakwaterowani\w+", re.I)
_SHIFTS = re.compile(
    r"\bshifts?\b|\brota\b|\bschicht\w*|\bdienstplan\w*|\bturn[io]\b|\bturnos?\b|\bhoraires?\b|\bpostes? en 3x8\b|\bploeg\w*|\bdiensten\b|"
    r"\bskift\w*|\bvagter?\b|\bzmian\w*|\bvuoro\w*|\bműszak\w*|\bsměn\w*", re.I)
# Work done in turns, by ISCO-08 group; the rest is done at a desk, where the question is how many days at home.
_IN_TURNS = re.compile(r"22[126]|32|5|61|7|8|9|3434|4224|313")
_AT_A_DESK = re.compile(r"1[123]|2[1456]|33|35|4[134]|243")


def unsaid(posting: dict[str, Any], isco: str) -> list[str]:
    """What the posting leaves out and is worth asking, most useful first."""
    text = f"{posting.get('title', '')}\n{posting.get('description', '') or ''}"
    out = []
    if not posting.get("pay"):
        out.append("range")
    if not _CONTRACT.search(text):
        out.append("contract")
    if _IN_TURNS.match(isco) and not _SHIFTS.search(text):
        out.append("shifts")
    if _AT_A_DESK.match(isco) and posting.get("remote") in (None, "", "unknown", "hybrid"):
        out.append("mode")
    if not _HELP.search(text):
        out.append("help")
    return out


def _written(term: str, text: str) -> str:
    """A word of the trade as the posting writes it: 'PowerShell' for 'powershell', 'réanimation' for 'reanimation'."""
    folded, at = [], []
    for i, ch in enumerate(text):
        for bare in unicodedata.normalize("NFKD", ch).casefold():
            if not unicodedata.combining(bare):
                folded.append(bare)
                at.append(i)
    plain = "".join(c for c in unicodedata.normalize("NFKD", term).casefold() if not unicodedata.combining(c))
    found = re.search(rf"\b{re.escape(plain)}\b", "".join(folded))
    return text[at[found.start()]:at[found.end() - 1] + 1] if found else ""


def _named(posting: dict[str, Any], breakdown: dict[str, Any]) -> list[str]:
    """What the trade does and the posting names, in its own words. What the title says already is the job itself."""
    title = str(posting.get("title", "")).casefold()
    named = breakdown.get("skills") or {}
    terms = [t for t in dict.fromkeys([*named.get("must_have", ()), *named.get("nice_to_have", ())]) if t.casefold() not in title]
    return [w for w in (_written(t, str(posting.get("description", "") or "")) for t in terms) if w]


def prepare(cv: dict[str, Any], posting: dict[str, Any], breakdown: dict[str, Any], settings: dict[str, Any], today: str,
            isco: str = "", home: str = "IT", esco: Esco | None = None, requirements: Requirements | None = None,
            language: str = "it", is_known: Callable[[str], bool] = lambda code: False) -> dict[str, Any]:
    """The questions for this posting, in the order they tend to come, each with the CV lines that answer it.

    A question is {"id"} with what it needs to be said: "what", the thing asked about, in Italian and in English when
    it has a name in both; "asked" and "have", for the years; "lines", places in the list of CV lines. `is_known(code)`
    tells whether the person speaks a language well enough to be interviewed in it. An application whose posting is gone
    has only its title and its country: then the questions are the ones every interview asks.
    """
    text = f"{posting.get('title', '')}\n{posting.get('description', '') or ''}"
    own = list(settings.get("skills") or []) + [s for g in (cv.get("skill_groups") or {}).values() for s in g.get("items", [])]
    written = detect_language(text, "") if posting.get("description") else ""
    lines = evidence(cv, posting, own, letter_language(posting), esco)
    questions: list[dict[str, Any]] = [{"id": "you", "lines": [line["id"] for line in lines[:1]]}, {"id": "why"}]

    mine = [as_posted(s, posting) for s in shared_skills(own, posting)[:SKILLS]]
    for name in mine:
        hits = [line["id"] for line in lines if any(canonical(s) == canonical(name) for s in line["skills"])]
        questions.append({"id": f"skill:{canonical(name)}", "what": {"it": name, "en": name}, "lines": hits[:LINES]})
    if not mine:
        questions += [{"id": f"named:{canonical(w)}", "what": {"it": w, "en": w}} for w in _named(posting, breakdown)[:NAMED]]
    questions.append({"id": "trade"})

    needs = requirements or Requirements()
    asked = {canonical(q["what"]["en"]) for q in questions if "what" in q}
    lacking = [r for r in needs.listed if r["id"] in needs.named(text) - needs.held(own)
               and not any(canonical(t) in asked for t in r["terms"])]
    lacking.sort(key=lambda r: r["kind"] != "paper")
    questions += [{"id": f"{'paper' if r['kind'] == 'paper' else 'tool'}:{r['id']}", "what": {"it": r["it"], "en": r["en"]}}
                  for r in lacking[:PAPERS]]

    spoken = ""
    for gate in breakdown.get("gates", []):
        if gate.get("gate") == "language" and (found := language_asked(str(gate.get("reason", "")))) and not spoken:
            spoken = found[0]
            questions.append({"id": f"language:{spoken}", "need": found[1]})
    if written and written not in (spoken, language, "en") and not is_known(written):
        questions.append({"id": f"written:{written}"})

    level = breakdown.get("seniority") or {}
    years, have = int(level.get("years_required") or 0), int(level.get("years_profile") or 0)
    if years > have > 0:
        questions.append({"id": "years", "asked": years, "have": have})
    questions.append({"id": "hard"})
    country = str(posting.get("country") or "")
    if country and country != home:
        questions.append({"id": "move"})
    if country == "GB":
        questions.append({"id": "permit"})
    questions.append({"id": "pay"})
    return {
        "isco": isco,
        "written": written,
        "questions": questions,
        "lines": [{k: line[k] for k in ("id", "line", "title", "company")} for line in lines],
        "has_cv": bool(cv.get("experience")),
        "opening": opening(cv, "it" if language == "it" else "en", today, esco),
        "quotes": quotes(posting),
        "posting": posting.get("description") or "",
        "back": [*unsaid(posting, isco), "tongue", "first", "next"] if posting.get("description") else ["range", "contract", "help", "tongue", "first", "next"],
    }
