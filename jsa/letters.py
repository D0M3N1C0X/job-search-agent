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
from collections.abc import Callable
from datetime import date
from typing import Any

from .cvimport import role_span, years_of_experience
from .docx import Document
from .esco import Esco
from .letter_words import destination, employer, in_a_sentence, level_apart, said_in, spoken, written_in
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

# How a CV line starts decides how it becomes a sentence. English: a past verb follows "I", and so does a present one
# ("Run a Kubernetes platform") when it cannot be a noun too, or an article follows it. Italian: a participle follows
# "ho", or "sono" for what one became. Anything else ("Payroll for 200 people", "Gestione delle paghe") is quoted as
# the work it names.
_PAST = frozenset("""led built ran wrote grew cut set won made drove taught sold brought took kept oversaw began
    spoke held found gave bought hired""".split())
_PARTICIPLE = re.compile(r"^(?!mercato|stato|risultato|candidato|contratto|supporto)\w{3,}(?:ato|ito|uto)$")
_PARTICIPLES = frozenset("""ridotto scritto svolto gestito diretto condotto prodotto introdotto aperto chiuso vinto
    raggiunto assunto redatto tradotto""".split())
_BECAME = re.compile(r"^(?:diventat|entrat|cresciut|passat|arrivat)[oa]$")
_NOT_ED = frozenset("need seed speed feed".split())
_PRESENT = frozenset("""manage run build develop coordinate maintain write prepare analyse analyze create deliver handle
    oversee provide teach supervise assist ensure organise organize conduct perform implement""".split())
_PRESENT_OR_NOUN = re.compile(r"^(?:lead|design|support|plan|test|review|audit|report|control|sell|cook|own|train|drive|help|"
                              r"answer|clean|sort|pack|load|work with|work in|work on)\s+(?:an?|the|all|our|new|up to|\d+)\b", re.I)
_PRESENTE = frozenset("""gestisco coordino seguo curo preparo realizzo elaboro redigo assisto organizzo dirigo conduco
    svolgo fornisco garantisco insegno mi sono""".split())

# A posting speaking of its employer, in the languages of the feed.
_EMPLOYER = {
    "en": re.compile(r"\b(we|our|us|founded|mission|customers|company|group)\b", re.I),
    "it": re.compile(r"\b(siamo|nostr[aeio]|fondat[ao]|azienda|gruppo|clienti|missione)\b", re.I),
    "de": re.compile(r"\b(wir|unsere?[mnrs]?|gegründet|unternehmen|gruppe|kunden)\b", re.I),
    "fr": re.compile(r"\b(nous|notre|nos|fondée?|entreprise|groupe|société|clients)\b", re.I),
    "es": re.compile(r"\b(somos|nuestr[ao]s?|fundada|empresa|grupo|clientes)\b", re.I),
    "pt": re.compile(r"\b(somos|noss[ao]s?|fundada|empresa|grupo|clientes)\b", re.I),
    "nl": re.compile(r"\b(wij|we|onze|ons|opgericht|bedrijf|organisatie|klanten)\b", re.I),
    "sv": re.compile(r"\b(vi|vår[at]?|grundades|företag|koncern|kunder)\b", re.I),
    "da": re.compile(r"\b(vi|vores|grundlagt|virksomhed|koncern|kunder)\b", re.I),
    "no": re.compile(r"\b(vi|vår[et]?|grunnlagt|selskap|konsern|kunder)\b", re.I),
    "pl": re.compile(r"\b(jesteśmy|nasz[aeiy]?|naszych|firma|grupa|klientów)\b", re.I),
}
# Said by every posting, so nothing to answer: equal opportunity, who they look for, how to apply, what the offer includes.
_BOILERPLATE = re.compile(
    r"equal opportunit|regardless of|discriminat|disabilit|cookie|privacy|gdpr|apply|appl(?:y|ication)|cv\b|"
    r"résumé|resume|benefit|salary|bonus|holiday|pension|insurance|recruit|agenc|pari opportunit|candidatur|"
    r"retribuzion|ferie|selezione|entrambi i sessi|d\.?\s?lgs|https?:|@|"
    r"looking for|seeking|hiring|join (?:us|our)|accommodat|sponsor|\bvisas?\b|divers|inclusi|inclusion|well-?being|we offer|"
    r"interview|vacanc|click|\broles?\b|responsib|onboarding|polic(?:y|ies)|please|training|cerchiamo|ricerchiamo|stiamo cercando|offriamo|"
    r"suchen|sucht\b|gesucht|bieten|bewerb|weiterbildung|verantwort|rabatt|vielfalt|behinderung|gehalt|urlaub|geschlecht|"
    r"recherch|recrut|postule|tarif|avantage|remise|offrons|handicap|salaire|rémunération|"
    r"buscamos|beneficios|oportunidad|ofrecemos|solicitud|salario|vacaciones|procuramos|oferecemos|"
    r"zoeken|bieden|gelijke kansen|sollicit|salaris|diversiteit|"
    r"søger|tilbyder|ansøg|söker|erbjuder|ansök|tilbyr|søknad|szukamy|poszukujemy|oferujemy|aplik", re.I)
# What makes a sentence about an employer worth answering: since when, how many, what they make or for whom.
_TELLS = re.compile(r"\b(?:founded|since|established|family[- ]owned|fondat[ao]|dal \d{4}|famigli\w+|gegründet|seit|familien\w+|"
                    r"fondée?|depuis|fundada|desde|opgericht|sinds|grundades|grundlagt|grunnlagt)\b", re.I)
_MAKES = re.compile(r"\b(?:makes?|builds?|produces?|develops?|designs?|manufactur\w+|provid\w+|helps?|serv(?:es?|ing)|operat\w+|"
                    r"mission|leader|leading|produc\w+|realizz\w+|svilupp\w+|aiut\w+|entwickel\w+|herstell\w+|produzier\w+|"
                    r"führend\w*|développ\w+|fabriqu\w+|accompagn\w+|desarroll\w+|ontwikkel\w+|maakt|maken)\b", re.I)
_TO_YOU = re.compile(r"\b(?:you|your|ti|tuo|tua|du|dich|dir|deine?\w*|sie|ihnen|ihre?\w*|vous|votre|vos|tu|tus|je|jij|jouw|"
                     r"dig|din|dit|deg|ditt|twoj\w*|ciebie)\b", re.I)
# A line that opens so says what the job does or who should apply, not who the employer is.
_DUTY = re.compile(r"(?:as an?|to|when|if|whether|have|either|ability|potential|experience|knowledge|manage|ensure|evolve|support|"
                   r"build|order|complete|provide|deliver|develop|maintain|lead|work|assist|help|create|drive|define|design|own|"
                   r"collaborate|coordinate|identify|monitor|prepare|perform|participate|act|take|make|report|\w+ing|"
                   r"als|sie|du|en tant que \w+ (?:h/f|f/h)|garantir|assurer)\b", re.I)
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


def as_sentence(line: str, title: str, company: str, language: str, *, again: bool = False, after: bool = False) -> str:
    """One CV line as a sentence of the letter, saying what the line says and nothing else.

    `again` is how it reads right after another line of the same job, which has already been named; `after`, right
    after the sentence that opens with that job.
    """
    said = re.sub(r"\s+", " ", line).strip().rstrip(".;,")
    first = re.sub(r"\W", "", said.split(" ", 1)[0]).lower()
    named_already = again or after
    if language == "it":
        where = ", ".join(x for x in (f"In {company}" if company else "", f"come {title}" if title else "") if x)
        where = "Nello stesso lavoro" if again else "In questo lavoro" if after else where[:1].upper() + where[1:]
        lead = "" if not where else f"{where} " if named_already else f"{where}, "
        if first == "ho" or first in _PRESENTE:
            text = f"{lead}{_lower_first(said)}"
        elif _BECAME.match(first):
            text = f"{lead}sono {_lower_first(said)}"
        elif first in _PARTICIPLES or _PARTICIPLE.match(first):
            text = f"{lead}ho {'anche ' if again else ''}{_lower_first(said)}"
        else:
            text = f"{where}: {_lower_first(said)}" if where else said
    else:
        named = " at ".join(x for x in (title, company) if x)
        where = ("In the same job" if again else "In this job" if after else "" if not named else f"As {named}" if title
                 else f"At {company}")
        lead = "" if not where else f"{where} " if named_already else f"{where}, "
        if first in _PAST or (first.endswith("ed") and first not in _NOT_ED) or first in _PRESENT or _PRESENT_OR_NOUN.match(said):
            text = f"{lead}I {'also ' if again else ''}{_lower_first(said)}"
        else:
            text = f"{where}: {_lower_first(said)}" if where else said
    return f"{text[:1].upper()}{text[1:]}."


def sentences(line: str, title: str, company: str, language: str) -> dict[str, str]:
    """The three ways a line can read in a letter: by itself, after another line of the job, after the opening."""
    return {"text": as_sentence(line, title, company, language),
            "again": as_sentence(line, title, company, language, again=True),
            "after": as_sentence(line, title, company, language, after=True)}


def cv_language(cv: dict[str, Any]) -> str:
    """The language most of a CV's roles are written in; "" when they are too few words to tell."""
    roles = cv.get("experience", [])
    written = "\n".join(str(b.get("text", "")) for r in roles for b in r.get("bullets", []))
    return detect_language(written, "") or written_in("\n".join([written, *(str(r.get("title", "")) for r in roles)]))


def _a(name: str) -> str:
    """'an electrician', 'a nurse', 'an HR manager', 'a UX designer'."""
    first = name.split(" ", 1)[0]
    if first[1:] != first[1:].lower():                      # said letter by letter: "HR" opens with a vowel, "UX" does not
        return f"{'an' if first[0] in 'AEFHILMNORSX' else 'a'} {name}"
    return f"{'an' if re.match(r'(?i)[aeio]|un(?!i)|u[^ns]', name) else 'a'} {name}"


def _listed(names: list[str], last: str) -> str:
    """'contabile, revisore ed economo': Italian puts a "d" between two "e"."""
    if len(names) < 2:
        return "".join(names)
    word = "ed" if last == "e" and names[-1][:1].lower() == "e" else last
    return f"{', '.join(names[:-1])} {word} {names[-1]}"


def opening(cv: dict[str, Any], language: str, today: str, esco: Esco | None = None,
            translated: str = "") -> dict[str, Any] | None:
    """The sentence that says who writes: "I have 7 years of experience as a care assistant, now at RSA Villa Serena."

    The job is the last one of the CV. The years are those of all its roles in the same occupation, said without the
    level when the levels differ: seven years, two of them senior, are not seven years as a senior accountant. Roles of
    that occupation by another name are named too, "as an HR generalist and HR business partner", or not counted. None for
    a CV with no job, or whose last one has no title. `translated` is that title when someone else has translated it.
    """
    day = date.fromisoformat(today[:10])
    roles = [(i, r, role_span(r, day)) for i, r in enumerate(cv.get("experience", [])) if str(r.get("title", "")).strip()]
    if not roles:
        return None
    index, role, span = max(roles, key=lambda x: ((x[2][1], x[2][0]) if x[2] else (0, 0), -x[0]))
    title, company = str(role["title"]).strip(), employer(str(role.get("company", "")))

    def job(name: str) -> object:
        plain = level_apart(name, language)[0]
        found = esco.classify(plain) if esco else []
        return found[0].occupation if found and found[0].words >= found[0].title_words else canonical(plain)

    same = [r for _, r, _ in roles if job(str(r["title"])) == job(title)]
    if len({canonical(str(r["title"])) for r in same}) > 1:
        title = level_apart(title, language)[0]
    usual = cv_language(cv)
    name = translated or (in_a_sentence(title) if usual == language else said_in(esco, title, language))
    tongue = written_in(title, usual) or language
    foreign = not name and tongue != language
    name = name or title
    # Every year is said of the job it was: the roles by another name add theirs, the latest two of them, and those that
    # no one can say in the letter's language are left out of the count.
    named = {canonical(level_apart(str(role["title"]), language)[0]): name}
    counted: list[dict[str, Any]] = []
    before: list[str] = []
    for r in sorted(same, key=lambda r: role_span(r, day) or (0, 0), reverse=True):
        plain = level_apart(str(r["title"]).strip(), language)[0]
        said = named.get(canonical(plain)) or (in_a_sentence(plain) if usual == language else said_in(esco, plain, language))
        if not said:
            continue
        # A ward nurse, "infermiera di reparto", is a nurse: nothing more to name.
        known = canonical(said) in map(canonical, (name, *before)) or language == "it" and f"{canonical(said)} ".startswith(f"{canonical(name)} ")
        if not known and len(before) < 2:
            before.append(said)
            known = True
        if known:
            counted.append(r)
    years = years_of_experience(counted, day)
    called = [*reversed(before), name]
    now = bool(span and span[1] > day.year * 12 + day.month - 1)
    if language == "it":
        at = f" {'oggi' if now else 'da ultimo'} presso {company}" if company else ""
        if years:
            text = f"Ho {'un anno' if years == 1 else f'{years} anni'} di esperienza come {_listed(called, 'e')}{',' if at else ''}{at}."
        else:
            text = f"{'Lavoro' if now else 'Ho lavorato'} come {name}{f' presso {company}' if company else ''}."
    else:
        at = f" {'now' if now else 'most recently'} at {company}" if company else ""
        if years:
            text = f"I have {'a year' if years == 1 else f'{years} years'} of experience as {_a(_listed(called, 'and'))}{',' if at else ''}{at}."
        else:
            text = f"I {'work' if now else 'have worked'} as {_a(name)}{f' at {company}' if company else ''}."
    if text.endswith(".."):                                 # "S.p.A." brings its own full stop
        text = text[:-1]
    return {"text": text, "role": index, "title": title, "said_title": name, "title_foreign": foreign,
            "from": tongue if foreign else ""}


def evidence(cv: dict[str, Any], posting: dict[str, Any], own: list[str], language: str,
             esco: Esco | None = None) -> list[dict[str, Any]]:
    """The CV's lines that answer this posting, best first: the skills they share with it, then its other words.

    A line that is not in the letter's language comes with the one it is in (`from`), so that the page can mark it and
    offer to translate it; its job is said in the letter's language where ESCO knows it, and `title` stays the CV's.
    """
    usual = cv_language(cv)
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
            found.append((-points, r, b, {
                "line": line[:400], "title": spoken(str(role.get("title", ""))), "company": employer(str(role.get("company", ""))),
                "role": r, "skills": hits,
            }))
    best = [item for *_, item in sorted(found, key=lambda f: f[:3])][:EVIDENCE]
    out = []
    for i, item in enumerate(best):
        line, job = str(item["line"]), str(item["title"])
        # An Italian CV that says "Store Manager" says it in Italian too: titles change only with the language.
        title = in_a_sentence(job) if usual == language else said_in(esco, job, language)
        tongue = written_in(line, usual) or language
        unsaid = (written_in(job, usual) or language) if job and not title else language
        out.append({**item, "id": i, "chosen": i < CHOSEN, "said_title": title or job, "title_foreign": unsaid != language,
                    "from": tongue if tongue != language else unsaid if unsaid != language else "",
                    "foreign": tongue != language, **sentences(line, title or job, str(item["company"]), language)})
    return out


def quotes(posting: dict[str, Any]) -> list[str]:
    """What the posting says of the employer, for the person to answer in their own words. Shown, never written in."""
    text = str(posting.get("description", ""))
    speaks = _EMPLOYER.get(detect_language(f"{posting.get('title', '')}\n{text}"))
    names = [w for w in canonical(str(posting.get("company", ""))).split() if len(w) > 2][:1]
    found: dict[str, tuple[int, int]] = {}
    for at, sentence in enumerate(_SENTENCE.split(text)):
        said = re.sub(r"^\W+", "", re.sub(r"\s+", " ", sentence)).strip()
        if not 50 <= len(said) <= 240 or said[-1] not in ".!" or said in found or _BOILERPLATE.search(said) or _DUTY.match(said):
            continue
        named = bool(names) and _has(names[0], canonical(said))
        if not named and not (speaks and speaks.search(said)):
            continue
        points = (2 * named + 2 * bool(_TELLS.search(said)) + bool(re.search(r"\d", said)) + bool(_MAKES.search(said))
                  - 3 * bool(_TO_YOU.search(said)))
        if points >= 1:
            found[said] = (-points, at)
    best = sorted(found, key=lambda s: found[s])[:QUOTES]
    return sorted(best, key=lambda s: found[s][1])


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


def closings(posting: dict[str, Any], city: str, language: str,
             is_town: Callable[[str, str], bool] = lambda town, country: True) -> list[dict[str, Any]]:
    """Ways to end. The last line is always fine; moving is the person's to say, so it starts unticked."""
    out = []
    if to := destination(posting, city, language, is_town):
        if language == "en":
            text = f"I live in {city} and can move {to}." if city else f"I can move {to}."
        else:
            text = f"Vivo a{'d' if city[0] in 'Aa' else ''} {city} e posso trasferirmi {to}." if city else f"Posso trasferirmi {to}."
        out.append({"id": "move", "text": text, "chosen": False})
    out.append({"id": "talk", "chosen": True,
                "text": "I would be glad to talk it through." if language == "en" else "Mi farebbe piacere parlarne con voi."})
    return out


def outline(cv: dict[str, Any], sender: dict[str, str], posting: dict[str, Any], breakdown: dict[str, Any],
            settings: dict[str, Any], today: str, language: str | None = None, esco: Esco | None = None,
            is_town: Callable[[str, str], bool] = lambda town, country: True) -> dict[str, Any]:
    """The parts of a letter for this posting, for the person to choose from, change and complete.

    `esco` says a job title in the letter's language; `is_town(name, country)` tells a town from the rest of what a
    posting calls its location. Without them titles stay as the CV writes them and any name is a town."""
    lang = language if language in LANGUAGES else letter_language(posting)
    own = list(settings.get("skills") or []) + [s for g in (cv.get("skill_groups") or {}).values() for s in g.get("items", [])]
    lines = evidence(cv, posting, own, lang, esco)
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
        # A CV in one language and a letter in another: its lines are offered as they are, and the page marks them.
        "translate": any(line["foreign"] or line["title_foreign"] for line in lines),
        "opening": opening(cv, lang, today, esco),
        "quotes": quotes(posting),
        "asks": asks([as_posted(s, posting) for s in shared_skills(own, posting)], lang),
        "evidence": lines,
        "gaps": gaps(breakdown, lang),
        "closings": closings(posting, str(settings.get("city") or "").strip(), lang, is_town),
        "empty_phrases": list(EMPTY_PHRASES[lang]),
    }


def letter_docx(letter: dict[str, Any]) -> bytes:
    """The letter as a Word file, from the text the person approved on the page."""
    name = str(letter.get("name", "")).strip()
    doc = Document(title=str(letter.get("subject", ""))[:200], author=name, base_size=11,
                   language="it-IT" if letter.get("language") == "it" else "en-GB")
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
