"""Deterministic fit scoring.

Why deterministic: an LLM asked "is this a good fit?" gives a different answer
on Tuesday than on Monday, and cannot be tested. Here the score is a pure
function of (job, profile, track) — same input, same number, every time, with
a breakdown that says exactly which words earned which points. The language
model is still used, but downstream: for judgement calls the rules cannot
make (nuance, tailoring, cover letters), on a shortlist this has already
narrowed and explained.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from typing import TYPE_CHECKING, Any

from . import stack
from .models import Job, Score, canonical, fold_marks, normalize_title, one_gender
from .sources.ats import EUROPE, outside_europe_region
from .words import WordIndex

if TYPE_CHECKING:
    from .feedback import Feedback

SCORER_VERSION = "1.7.0"

# Points available per dimension. They sum to 100.
WEIGHTS: dict[str, float] = {
    "title": 30,
    "skills": 30,
    "domain": 15,
    "location": 15,
    "seniority": 10,
}

# Off a developer's posting in languages the person does not list: enough, with the title and the skills full, to leave
# the good matches when the title says so, and to come after the postings in the person's own language when the text does.
LANGUAGE_IN_TITLE = 30.0
LANGUAGE_IN_TEXT = 15.0

PASS_AT = 70
REVIEW_AT = 45

SENIORITY_PATTERNS = [
    ("junior", r"\b(junior|jr\.?|entry[- ]level|graduate|trainees?|associate i\b)\b"),
    ("mid", r"\b(mid[- ]level|specialist|analyst|advisor|consultant|associate|officer|coordinator|partner)\b"),
    ("senior", r"\b(senior|sr\.?|lead\b|principal|expert|manager)\b"),
    ("head", r"\b(head of|director|vp\b|vice president|chief|cxo|c-level|partner \(equity\))\b"),
]
SENIORITY_ORDER = ["intern", "junior", "mid", "senior", "head"]

# A posting for someone still learning the job: an internship, an apprenticeship, a student's job, a thesis. The title
# says so in the language of the place, and it says so whatever else is in it: "Stage - Assistant Manager" is no
# manager. Not the person who runs them ("Internship Coordinator"), nor the other stages ("Stage Manager").
_TRAINING = re.compile(
    r"\b(?:interns?|internships?|traineeships?|apprentices?|apprenticeships?|working student|werkstudent\w*"
    r"|student(?:in)? (?:assistant|job|marketeer|worker)|(?:masters?|master s|bachelors?|bachelor s|diploma|degree) thes[ie]s\w*"
    r"|thesis (?:intern|student|work|project)\w*|summer (?:jobs?|students?)"
    r"|(?:industrial|student|summer|undergraduate|year) placements?|placement (?:years?|students?|\d+)"
    r"|(?<!early )(?<!late )(?<!later )(?<!next )(?<!final )(?<!growth )(?<!multi )(?<!upper )stages?"
    r"(?! (?:hands?|technicians?|crew|design\w*|director|engineer|separation|gate))"                      # fr, it, nl
    r"|stagiaires?|alternan\w+|apprentie?s?|apprentissage|contrat (?:de )?pro(?:fessionnalisation)?"    # French
    r"|reconversion|pfe|(?<=^ )#?(?:vie|v i e)(?! scolaire| a )|vie contract|contrat vie"
    r"|stagist\w+|tirocini\w*|tirocinant\w+|apprendist\w+"                                             # Italian
    r"|becari\w+|becas?|practicas|formacion dual|aprendiz\w*|estagi\w+"                                                # Spanish, Portuguese
    r"|(?<!leiter )(?<!leiterin )(?<!leitung )(?<!referent )(?<!referentin )ausbildung(?:splatz)?"
    r"|(?:berufs|lehr)ausbildung|auszubildend\w*|\w*zubis?|umschulung|(?:studenten|ferien)job\w*"       # German
    r"|lehrstellen?|\w*lehrlinge?|lernende[nr]?|(?<=^ )lehre|doppellehre|\w*handelslehre|dual\w* stud\w+|studentische\w* \w+"
    r"|\w*praktik(?:ant\w*|um\w*|a)|(?:master|bachelor|abschluss|diplom)arbeit\w*"
    r"|stagiairs?|leerling\w*|bbl|leerwerk\w*|werk leerplek|jobstudent\w*|studentenbaan|vakantie(?:werk|kracht)"                                            # Dutch
    r"|praktyk[ia]|praktykan\w+|staz\w{0,2}|stazys\w+"                                                  # Polish, Czech
    r"|praktik(?:plats)?|\w*larling\w*|\w*laerling\w*|elev|examensarbete\w*|sommarjobb\w*|sommerjobb?"     # Nordic
    r"|\w*harjoittel[iu]\w*|kesaty\w+"
    r"|gyakornok\w*|stagiar\w*|πρακτικη ασκηση)\b"                                                     # Hungarian, Romanian, Greek
    r"(?! (?:program(?:me)? )?(?:managers?|coordinators?|leads?|leaders?|officers?|advis[eo]rs?|recruiters?|supervisors?|partners?)\b)")
# The first job after the studies, whatever it leads to: "Store Manager Trainee", "Nachwuchsführungskraft".
_FIRST_JOB = re.compile(r"\b(?:trainees?|nachwuchs\w+|neolaureat\w+|jeunes? diplome\w*|recien graduad\w+"
                        r"|(?:hochschul)?absolvent(?:in|en|innen)?)\b")
# In the body the same words are mostly about something else ("at every stage", "our apprentices").
_TRAINING_BODY = re.compile(
    r"\bthis (?:internship|traineeship|apprenticeship)\b|\bdieses? praktikums?\b|\b(?:ce|deze|questo) stage\b"
    r"|\bstage (?:extra)?curriculare\b")

_RUN = re.compile(r"\w+")

# Rough language identification, enough to pick the cover letter's language and the first screen's jobs: the words
# a text in each language cannot do without, accents folded as `canonical` writes them.
_LANGUAGE_WORDS = {
    "it": "e di il la per con del della dei nostro azienda ricerca candidato candidati requisiti offriamo",
    "pl": "i w na do oraz firma praca wymagania oferujemy stanowisko umowa zespo",
    "es": "y de la el para con empresa puesto requisitos ofrecemos",
    "fr": "et de du des le la les une au aux dans sur est vous nous votre vos notre pour avec entreprise poste exigences "
          "offrons",
    "en": "and the for with you we role team experience requirements responsibilities",
    "de": "und der die das mit fur wir sie ist ein einn einm einr eins eine einen einem einer eines dein deine ihr ihre "
          "zum zur bei auf von",
    "nl": "de het een en van voor met je jij jouw wij onze bij aan naar wordt",
    "pt": "e de do da dos das para com um uma os em nossa voce empresa experiencia sao nao",
    "sv": "och att som med for du vi ar en ett till av pa din hos kommer",
    "da": "og at som med for du vi er en et til af pa din hos bliver",
    "no": "og a som med for du vi er en et til av pa din hos blir",
    "fi": "ja on etta tai seka sinulla meilla olet tyo myos ovat kanssa",
    "cs": "a v na se je pro s si nebo jsme prace pozice nabizime pozadujeme",
    "ro": "si de in cu pentru la din sau este un experienta echipa oferim",
    "hu": "a az es egy hogy vagy nem valamint munka kinalunk elvarasok",
}
# word -> the languages it is a marker of
LANG_MARKERS: dict[str, tuple[str, ...]] = {
    word: tuple(lang for lang, words in _LANGUAGE_WORDS.items() if word in words.split())
    for words in _LANGUAGE_WORDS.values() for word in words.split()}

# Years of experience asked for. A number of years is a requirement only when
# the sentence says so: "25 years in business" and "in the past 3 years our
# headcount tripled" are the employer talking about itself. A range counts
# from its lower end, and the numbers one to fifteen may be written out.
_NUMBER_WORDS = {w: i for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split(), start=1)}
_NUM = r"(\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")"
_UNIT = r"(?:years?|yrs?|anni|lata?|jahren?|ans|anos|jaar)"
# Where a text speaks of years at all: found first, at a tenth of the cost, and the numbers are looked for around it.
_UNIT_AT = re.compile(_UNIT + r"\b")
_AROUND_YEARS = 60, 90
_YEARS = re.compile(
    _NUM + r"\s*(\+|\s+or\s+more|\s+or\s+above|\s+plus)?\s*(?:(?:-|–|to|bis|a|do)\s*(?:\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")\s*)?(\+)?\s*"
    + _UNIT + r"\b([^.;\n]{0,70})", re.I)
_YEARS_LEAD = re.compile(
    r"(at least|minimum( of)?|min\.?|more than|over|mindestens|almeno|au moins|al menos|minimaal|co najmniej)\s*$", re.I)
_YEARS_CONTEXT = re.compile(
    r"\b(experience|experienced|erfahrung|berufserfahrung|esperienza|experiencia|expérience|experience|ervaring|"
    r"doświadczeni\w*|doswiadczeni\w*|in an?\b|in hr\b|in the field|as an?\b|of hr\b|of which|working|"
    r"background|track record|in a similar|in similar)", re.I)

# More years asked than the profile has: beyond the first figure the posting is
# read but cannot pass; beyond the second it is not a serious application.
YEARS_REVIEW_AT = 3
YEARS_REJECT_AT = 5
# The years a title asks for by its own word when the text states none. "(Senior) Consultant" and "Scientist / Senior
# Scientist" are open to who comes before, and a "Senior" level said only in the text asks for nothing.
_LEVEL_YEARS = (
    (8, re.compile(r"\b(?:head of|(?<!assistant )vice president|[se]?vp|managing director|chief \w+(?: \w+)? officer)\b")),
    (5, re.compile(r"\b(?:senior|sr|principal|starsz[yae])\b")),
)
_OPEN_LEVEL = re.compile(r"[(\[]\s*(?:senior|sr\.?|principal)\s*[)\]]|(?:/|\bor\b|\bto\b|\bbis\b|\boder\b|\bou\b|\bo\b)\s*"
                         r"(?:senior|sr\b)|(?:senior|sr\.?)\s*(?:/|\bor\b|\boder\b)\s*(?:junior|mid\b|regular|professional)"
                         r"|\bjunior\b|\bjr\b|\bmid\b(?![ -]?(?:market|office|cap))|\ball levels\b", re.I)
# From this much experience on, an internship is not a role to apply to.
INTERN_UNTIL_YEARS = 2


@lru_cache(maxsize=64)
def detect_language(text: str, unsure: str = "en") -> str:
    """Best-guess language of a posting, used to choose the cover-letter language; `unsure` when no language's words
    are there three times."""
    sample = canonical((text or "")[:4000])
    if not sample:
        return unsure
    hits = dict.fromkeys(_LANGUAGE_WORDS, 0)
    for word, times in Counter(filter(LANG_MARKERS.__contains__, _RUN.findall(sample))).items():
        for lang in LANG_MARKERS[word]:
            hits[lang] += times
    best = max(hits, key=lambda k: hits[k])
    return best if hits[best] >= 3 else unsure


# "Reporting to the Head of HR", "you will report to the Director of People":
# the level named is the manager's, not the role's.
_REPORTING_LINE = re.compile(
    r"\b(report(s|ing)?( directly)?( in)? ?to|reporting line|supported by|working (closely )?with|"
    r"coaching from|partner(s|ing)? with|on behalf of)\b[^.;\n]*", re.I)


@lru_cache(maxsize=64)
def detect_seniority(title: str, description: str = "") -> str:
    """The level of the role: from the title, or failing that from the posting's opening. Training is not a level of
    the job it trains for, so it comes before all others.

    The body can say the role is senior or junior, never that it is a head of
    function: such a job says so in its title, and a body that names a director
    is usually naming the person the role reports to.
    """
    blob = f" {canonical(title)} "
    if _TRAINING.search(blob):
        return "intern"
    if _FIRST_JOB.search(blob):
        return "junior"
    for level, pattern in reversed(SENIORITY_PATTERNS):  # most senior wins
        if re.search(pattern, blob):
            return level
    body = canonical(_REPORTING_LINE.sub(" ", (description or "")[:1500]))
    for level, pattern in reversed(SENIORITY_PATTERNS[:-1]):
        if re.search(pattern, body):
            return level
    return "intern" if _TRAINING_BODY.search(body) else "mid"


def level_years(title: str) -> int:
    """The years of experience the level in a title stands for, 0 when it names none or is open to a lower one."""
    if _OPEN_LEVEL.search(title):
        return 0
    named = canonical(title)
    return next((years for years, word in _LEVEL_YEARS if word.search(named)), 0)


def _around(pattern: re.Pattern[str], text: str, places: Iterable[int], before: int, after: int) -> Iterator[re.Match[str]]:
    """What `pattern` finds in `text`, looked for only from `before` letters ahead of each place to `after` past it. A
    stretch is cut at a space, so that no word is read in half."""
    start = stop = -1
    for place in places:
        if stop >= 0 and place - before <= stop:
            stop = max(stop, place + after)
            continue
        if stop >= 0:
            yield from pattern.finditer(text, start, _space(text, stop))
        start, stop = text.rfind(" ", 0, max(0, place - before)) + 1, place + after
    if stop >= 0:
        yield from pattern.finditer(text, start, _space(text, stop))


def _space(text: str, at: int) -> int:
    end = text.find(" ", at)
    return len(text) if end < 0 else end


_DECADE = re.compile(r"\b(?:a|one) decade\b([^.;\n]{0,70})", re.I)


@lru_cache(maxsize=64)
def required_years(text: str) -> int:
    """Highest 'N years of experience' figure the posting asks for; a range counts from its lower end."""
    text = text or ""
    low = text.lower()
    asked = 10 if "decade" in low and any(_YEARS_CONTEXT.search(m.group(1)) for m in _DECADE.finditer(text)) else 0
    if len(low) != len(text):                   # "İ" is two letters in lower case: places in one are not places in the other
        low = text
    for match in _around(_YEARS, text, (m.start() for m in _UNIT_AT.finditer(low)), *_AROUND_YEARS):
        raw = match.group(1).lower()
        number = int(raw) if raw.isdigit() else _NUMBER_WORDS[raw]
        if number > 25:
            continue
        plus = bool(match.group(2) or match.group(3))
        lead = _YEARS_LEAD.search(text[max(0, match.start() - 24):match.start()])
        if plus or lead or _YEARS_CONTEXT.search(match.group(4)):
            asked = max(asked, number)
    return asked


# Keyword lists are reused across thousands of postings, and searching term by term meant hundreds of scans of every
# description. `_alternation` says what is found in one scan, the longest term first: "mécanicien poids lourds" before
# "mécanicien". `_matches` gets the same answer faster: a term can only be where the posting has every word of it, so each
# list is indexed by one word per term, the one the list's other terms share least ("magazzino", not "gestione"), and the
# terms whose word is nowhere in the posting are never looked for; most postings share no such word with most lists. The
# regex itself runs only for the rare list with a term that has no letter or digit at all.

# A keyword of four letters or more also matches its plain plural: "dashboard"
# finds "dashboards" and "hr policy" finds "hr policies". Shorter ones do not,
# because "hr" must not find "hrs".
_PLURAL_FROM = 4

# A term as it is looked for: how long, whether its plural counts, how it is written, its other words.
_Entry = tuple[int, bool, str, frozenset[str]]
_Matcher = tuple[dict[str, str], dict[str, list[_Entry]], bool]
_MATCHERS: dict[tuple[str, ...], _Matcher] = {}
# The same, by where the list is in memory, with a copy to tell whether it still says the same: a list of a thousand terms
# is asked of every posting, and hashing it each time took longer than looking for the terms.
_RECENT: dict[int, tuple[list[str], _Matcher]] = {}


def _needles(terms: Iterable[str]) -> dict[str, str]:
    """The terms as they are written in a canonicalised text, each with the term it stands for."""
    needles: dict[str, str] = {}
    for term in terms:
        needle = canonical(term)
        if needle:
            needles.setdefault(needle, term)
            last = needle.rsplit(" ", 1)[-1]
            if len(last) >= _PLURAL_FROM and last.endswith("y") and last[-2] not in "aeiou":
                needles.setdefault(needle[:-1] + "ies", term)
    return needles


def _has_plural(needle: str) -> bool:
    return len(needle.rsplit(" ", 1)[-1]) >= _PLURAL_FROM and not needle.endswith("s")


def _alternation(terms: Iterable[str], haystack: str) -> set[str]:
    """Which of `terms` appear in `haystack`, by a regular expression."""
    needles = _needles(terms)
    if not needles:
        return set()
    longest = sorted(needles, key=len, reverse=True)
    pattern = "|".join(re.escape(n) + ("(?:s|es)?" if _has_plural(n) else "") for n in longest)
    found = {m.group() for m in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", haystack)}
    return {needles[next(n for n in longest if text == n or _has_plural(n) and text in (n + "s", n + "es"))] for text in found}


def _matcher(terms: list[str]) -> _Matcher:
    recent = _RECENT.get(id(terms))
    if recent is not None and recent[0] == terms:
        return recent[1]
    key = tuple(terms)
    if key not in _MATCHERS:
        needles = _needles(terms)
        index: dict[str, list[_Entry]] = {}
        shared = Counter(word for needle in needles for word in set(_RUN.findall(needle)))
        regex_only = False
        for needle in needles:
            words = _RUN.findall(needle)
            if not words:
                regex_only = True
                continue
            word = min(words, key=lambda w: (len(w) < _PLURAL_FROM, shared[w], -len(w)))
            plural = _has_plural(needle)
            ends = plural and word == words[-1] and needle.endswith(word)    # the word may be there as its plural
            rest = frozenset(words[:-1] if plural else words) - {word}
            for form in ((word, word + "s", word + "es") if ends else (word,)):
                index.setdefault(form, []).append((len(needle), plural, needle, rest))
        _MATCHERS[key] = (needles, index, regex_only)
    if len(_RECENT) >= 256:
        _RECENT.clear()
    _RECENT[id(terms)] = (list(terms), _MATCHERS[key])
    return _MATCHERS[key]


@lru_cache(maxsize=16)
def _words(haystack: str) -> frozenset[str]:
    """The words of a recent haystack: every list of every track is asked of the same few."""
    return frozenset(_RUN.findall(haystack))


def _boundary(text: str, at: int) -> bool:
    """No letter, digit or underscore at `at`."""
    return at >= len(text) or not (text[at].isalnum() or text[at] == "_")


def _matches(terms: list[str], haystack: str) -> list[str]:
    """Which of `terms` appear in `haystack` (already canonicalised)."""
    needles, index, regex_only = _matcher(terms)
    if not needles:
        return []
    if regex_only:
        hits = _alternation(terms, haystack)
        return [term for term in terms if term in hits]
    hits = set()
    found: list[tuple[int, int, str, int]] = []
    words = _words(haystack)
    for word in index.keys() & words:
        for length, plural, needle, rest in index[word]:
            if not rest <= words:
                continue
            at = haystack.find(needle)
            while at >= 0:
                end = at + length
                if plural and haystack.startswith("s", end) and _boundary(haystack, end + 1):
                    end += 1
                elif plural and haystack.startswith("es", end) and _boundary(haystack, end + 2):
                    end += 2
                if (at == 0 or _boundary(haystack, at - 1)) and _boundary(haystack, end):
                    found.append((at, -length, needle, end))
                at = haystack.find(needle, at + 1)
    if not found:
        return []
    reached = 0
    for at, _, needle, end in sorted(found):
        if at >= reached:
            hits.add(needles[needle])
            reached = end
    return [term for term in terms if term in hits]


# ---------------------------------------------------- languages asked for
# A posting that asks for a language is read the same way whatever the profile
# says about gates: the sixteen languages below are recognised when they are
# required, in English and in the language itself, and compared with the level
# the profile declares. A language the profile does not list is one it lacks.
CEFR = ["A1", "A2", "B1", "B2", "C1", "C2", "native"]
LANGUAGES: dict[str, tuple[str, str]] = {
    # code: (the name as English writes it, how the language asks for itself; accents folded, lower case)
    "en": ("English", ""),
    "de": ("German",
           r"(fliessend|fließend|verhandlungssicher|sehr gut|ausgezeichnet|muttersprach)\w*\s+(es\s+)?deutsch"
           r"|deutsch\w*\s+(in wort und schrift|fliessend|fließend|verhandlungssicher)"
           r"|deutschkenntnisse\s+(sind\s+)?(erforderlich|voraussetzung|zwingend)"),
    "fr": ("French",
           r"francais\s+(courant|indispensable|exige|obligatoire|natif)"
           r"|(maitrise|pratique)\s+(parfaite\s+|courante\s+)?(du|de la langue)\s+francais"
           r"|langue\s+maternelle\s+francais"),
    "nl": ("Dutch",
           r"vloeiend\w*\s+(in\s+)?(het\s+)?nederlands|nederlandse?\s+taal\s+vloeiend"
           r"|beheers\w*\s+(van\s+)?(de\s+|het\s+)?nederlands|uitstekend\w*\s+nederlands"
           r"|nederlands\s+is\s+(een\s+)?(must|vereist|verplicht)"),
    "pl": ("Polish",
           r"(bieg[łl]|bardzo dobr)\w*\s+znajomo\w+\s+(jezyka\s+)?polskiego"
           r"|jezyk\s+polski\s+(biegle|na poziomie (c1|c2|ojczystym))|polski\s+ojczysty"),
    "es": ("Spanish",
           r"(espanol|castellano)\s+(nativo|fluido|bilingue|alto)"
           r"|(nivel\s+alto|dominio)\s+(de|del)\s+(espanol|castellano)|lengua\s+materna\s+(espanol|castellan)"),
    "it": ("Italian",
           r"(ottima|eccellente|perfetta|fluente|approfondita)\s+(conoscenza|padronanza)\s+(della lingua\s+italiana|dell\W?italiano)"
           r"|(conoscenza|padronanza)\s+(fluente|ottima|eccellente|perfetta)\s+(della lingua\s+italiana|dell\W?italiano)"
           r"|italiano\s+(fluente|madrelingua|ottimo)|madrelingua\s+italian|lingua\s+italiana\s+fluente"),
    "pt": ("Portuguese", r"portugues\s+(fluente|nativo)|fluencia\s+em\s+portugues"),
    "sv": ("Swedish", ""), "da": ("Danish", ""), "cs": ("Czech", ""), "hu": ("Hungarian", ""),
    "ro": ("Romanian", ""), "fi": ("Finnish", ""), "el": ("Greek", ""), "no": ("Norwegian", ""),
    # Outside Europe: enough to read "Japanese speaking" or "fluent Mandarin" as a requirement.
    "ja": ("Japanese", ""), "zh": ("Chinese", ""), "cmn": ("Mandarin", ""), "ko": ("Korean", ""),
    "ar": ("Arabic", ""), "he": ("Hebrew", ""), "tr": ("Turkish", ""), "ru": ("Russian", ""),
    "uk": ("Ukrainian", ""), "hi": ("Hindi", ""),
}
# How a requirement is worded, in English. The language name keeps its
# capital, which is what tells "Polish" from "polish our handbook"; everything
# around it is matched in any case.
_STRONG = r"fluent|fluency|native|near[- ]native|mother[- ]tongue|bilingual|c1|c2"
_SOLID = r"proficient|proficiency|advanced|excellent|very good|strong"
_NAMES = {name: code for code, (name, _own) in LANGUAGES.items()}
_NAMES_LOWER = tuple(name.lower() for name in _NAMES)
# "Dutch employment law", "the German market": the country, not the language.
_NOT_A_LANGUAGE = (
    r"(?!\s+(?:employment|labour|labor|law|legislation|market|entit|payroll|tax|social|compan|team|office|"
    r"business|client|customer|colleague|subsidiar|branch|operation|store|site|plant|workforce|population|"
    r"employee|staff|works council|regulat|provider|lawyer|adviser|advisor|collective))"
)
_NAME = r"\b(?:" + "|".join(f"{n}|{n.upper()}" for n in _NAMES) + r")\b" + _NOT_A_LANGUAGE
# "German", "German and French", "Dutch or German", "English, Dutch and French"
_CHAIN = rf"({_NAME}(?:\s*(?:,|/|&|\+|(?i:and|or|und|oder))\s*{_NAME})*)"
_BETWEEN = (r"(?:\s+level)?(?:\s+(?:in|of))?\s+(?:both\s+)?"
            r"(?:(?:written|spoken|verbal|business)(?:\s+and\s+(?:written|spoken))?\s+)?")
_MUST = (r"(?:\s+(?:language|skills|language skills))?\s+(?:(?:is|are)\s+)?(?:both\s+)?(?:an?\s+)?(?:absolute\s+)?"
         r"(?:must|required|mandatory|essential|necessary|needed|prerequisite|requirement)\b")
_REQUIREMENT = re.compile(
    rf"\b(?i:(?P<strong>{_STRONG})|(?P<solid>{_SOLID}))(?i:{_BETWEEN}){_CHAIN}"         # fluent Dutch and French
    rf"|{_CHAIN}(?i:{_MUST})"                                                          # Dutch is a must
    rf"|{_CHAIN}\s*[:(–-]\s*(?i:(?P<after>{_STRONG})|(?P<after_solid>{_SOLID}))\b"     # Dutch (fluent), Dutch: native
    rf"|{_CHAIN}\s+(?i:(?P<trail>mother[- ]tongue|native speakers?|native level|fluently|"
    rf"at (?:an? )?(?:native|fluent|c1|c2) level))\b"                                 # French mother tongue
    rf"|{_CHAIN}(?i:(?P<speaking>[- ]speak(?:ing|er)s?))\b"                            # German-speaking
    # German and English, both at business level, are a must
    rf"|{_CHAIN}(?i:,?\s+(?:both\s+|each\s+)?at\s+(?:an?\s+)?(?:(?P<level_strong>native|fluent|c1|c2|mother[- ]tongue)|"
    rf"(?P<level_solid>business|professional|working|full professional|advanced|b2))(?:\s+proficiency)?\s+level)"
    # you must be able to work in French every day; ability to communicate in German
    rf"|(?i:\b(?P<duty>must|need to|required to|have to|expected to|ability to|able to)\s+(?:be able to\s+)?"
    rf"(?:work|communicate|speak|write|converse|deal with \w+|liaise)\s+(?:fluently\s+|confidently\s+)?in\s+){_CHAIN}"
)
_NAME_WORD = re.compile(r"(?:" + "|".join(f"{n}|{n.upper()}" for n in _NAMES) + r")\b")
_MUST_AFTER = re.compile(r"\b(must|required|mandatory|essential|necessary|needed|prerequisite|requirement)\b", re.I)
_MUST_BEFORE = re.compile(r"\b(must|required|requires?|mandatory|essential|need|needed|expected|you will need)\b", re.I)
_TITLE_LANGUAGE = re.compile(rf"\b(?i:with|mit|con|avec)\s+({_NAME})|\(({_NAME})\)|({_NAME})(?i:[- ]speak)")
_EITHER = re.compile(r"/|\b(?:or|oder)\b", re.I)
# What turns a requirement into a wish, when it follows the language in the same clause.
_SOFT = re.compile(
    r"\b(plus|bonus|advantage|advantageous|asset|nice to have|desirable|desired|beneficial|preferred|preferably|"
    r"ideally|helpful|welcome|optional|appreciated|would be|not (required|needed|necessary|essential|mandatory)|"
    r"lessons|classes|course|von vorteil|wunschenswert|un plus|un atout|souhaite|gradit[oa]|preferibile|"
    r"valorable|mile widzian\w+|een pre)\b", re.I)
_SOFT_BEFORE = re.compile(r"\b(preferably|ideally|nice to have|bonus|plus|optional\w*|desirable)\W*$", re.I)
_CLAUSE_END = re.compile(r"[.;!?\n]")
_OWN: dict[str, re.Pattern[str]] = {code: re.compile(own) for code, (_n, own) in LANGUAGES.items() if own}
# What each of those patterns has in every one of its forms: looked for first, being much the cheaper of the two.
_STEMS = {"de": ("deutsch",), "fr": ("francais",), "nl": ("nederlands",), "pl": ("polski",), "es": ("espanol", "castellan"),
          "it": ("italian",), "pt": ("portugues",)}


# A CEFR level stated in the same clause as a language, in any of the languages postings are written in: "Deutsch und
# Englisch, jeweils mindestens auf C1-Niveau", "francais niveau C1", "German (B2 or above)". Names as each language
# writes the others, accents folded, lower case; English names are matched capitalised by _NAME_WORD.
_LOCAL_NAMES: dict[str, str] = {
    "de": r"deutsch(?!land)\w*|allemand|aleman|tedesco|niemieck\w*|duits",
    "en": r"englisch\w*|anglais|ingles|inglese|angielsk\w*|engels",
    "fr": r"franzosisch\w*|francais|frances|francese|francusk\w*|frans",
    "es": r"spanisch\w*|espagnol|espanol|castellano|spagnolo|hiszpansk\w*|spaans",
    "it": r"italienisch\w*|italien|italiano|italiana|italiaans",
    "nl": r"niederlandisch\w*|neerlandais|neerlandes|olandese|nederlands|niderlandzk\w*",
    "pl": r"polnisch\w*|polonais|polaco|polacco|polski\w*|pools",
    "pt": r"portugiesisch\w*|portugais|portugues|portoghese|portugalsk\w*",
}
_LOCAL_RE = {code: re.compile(rf"\b(?:{pat})\b") for code, pat in _LOCAL_NAMES.items()}
_NAME_LANGUAGE = re.compile(_NAME)            # the language, not "the German team"
_CEFR_TOKEN = re.compile(r"\b(b2|c1|c2)\b")
_EITHER_ANY = re.compile(r"/|\b(?:or|oder|ou|o|oppure|lub|of)\b")


def _cefr_requirements(text: str) -> list[tuple[list[str], str, bool]]:
    """Clauses that name one or more languages and a CEFR level: [(codes, level, either)]. A clause that softens the
    requirement ("von Vorteil", "a plus") asks for nothing."""
    out = []
    for clause in re.split(r"[.;!?\n]", text):
        low = clause.lower()
        levels = [m.group(1).upper() for m in _CEFR_TOKEN.finditer(low)]
        if not levels or _SOFT.search(low):
            continue
        codes = {code for code, rx in _LOCAL_RE.items() if rx.search(low)}
        codes |= {_NAMES[m.group(0).capitalize()] for m in _NAME_LANGUAGE.finditer(clause)}
        if codes:
            out.append((sorted(codes), max(levels, key=CEFR.index), bool(_EITHER_ANY.search(low))))
    return out


def _folded(value: str) -> str:
    """Accents folded, case kept: language names are told from ordinary words by their capital."""
    return fold_marks(value or "")


# A language asked for, as a posting says it: which ones, the level, whether either of them will do, and whether it counts
# only when nothing else in the posting has asked for that language.
_Asked = tuple[tuple[str, ...], str, bool, bool]
# The longest way from a language's name to the ends of a phrase `_REQUIREMENT` reads, and more.
_AROUND_NAMES = 160, 160


def languages_asked(job: Job) -> list[_Asked]:
    """The languages a posting requires, whoever reads it.

    A requirement is a sentence, not a word: "Dutch is a plus", "free Dutch
    lessons" and "our Dutch and German entities" ask for nothing.
    """
    text = _folded(job.text())
    lowered = text.lower()
    asked: list[_Asked] = []
    names = [m.start() for m in _NAME_LANGUAGE.finditer(text)] if any(name in lowered for name in _NAMES_LOWER) else []
    for match in _around(_REQUIREMENT, text, names, *_AROUND_NAMES):
        start = max((m.end() for m in _CLAUSE_END.finditer(text, 0, match.start())), default=0)
        stop = _CLAUSE_END.search(text, match.end())
        after = text[match.end():stop.start() if stop else len(text)]
        if _SOFT.search(re.split(r"\b(?:and|but)\b", after)[0]) or _SOFT_BEFORE.search(text[start:match.start()]):
            continue
        chain = next(g for g in match.groups() if g and _NAME_WORD.match(g))
        codes = tuple(_NAMES[n.capitalize()] for n in re.findall("|".join(_NAMES), chain, re.I))
        if match.group("level_solid") and not _MUST_AFTER.search(after) and not _MUST_BEFORE.search(
                text[start:match.start()]):
            continue                  # "English at business level" alone states a level, not a requirement
        if match.group("duty") and match.group("duty").lower() in ("ability to", "able to") \
                and not _MUST_BEFORE.search(text[start:match.start()] + " " + match.group(0)):
            continue
        strong = (match.group("strong") or match.group("after") or match.group("trail") or match.group("speaking")
                  or match.group("level_strong"))
        asked.append((codes, "C1" if strong else "B2", bool(_EITHER.search(chain)), False))
    if any(token in lowered for token in ("b2", "c1", "c2")):
        asked += [(tuple(codes), level, either, False) for codes, level, either in _cefr_requirements(text)]
    for code, own in _OWN.items():
        if any(stem in lowered for stem in _STEMS[code]) and own.search(lowered):
            asked.append(((code,), "C1", False, True))
    for match in _TITLE_LANGUAGE.finditer(_folded(job.title)):
        name = next(g for g in match.groups() if g)
        asked.append(((_NAMES[name.capitalize()],), "B2", False, True))
    return asked


def languages_missing(asked: list[_Asked], levels: dict[str, str]) -> list[tuple[str, str]]:
    """Of the languages asked for, those above the level in `levels`: [(code, level asked)]. "Fluent German or English"
    is met by either; "fluent English and Dutch" asks for both."""
    need: dict[str, str] = {}

    def has(code: str, level: str) -> bool:
        have = levels.get(code, "")
        return have in CEFR and CEFR.index(have) >= CEFR.index(level)

    for codes, level, either, if_nothing_else in asked:
        if either and any(has(c, level) for c in codes):
            continue                                   # either of them, and the profile has one
        for code in codes:
            if code not in need or (not if_nothing_else and CEFR.index(level) > CEFR.index(need[code])):
                need[code] = level
    return [(code, level) for code, level in need.items() if not has(code, level)]


def language_requirements(job: Job, levels: dict[str, str]) -> list[tuple[str, str]]:
    """Languages the posting requires above the level in `levels`: [(code, level asked)]."""
    return languages_missing(languages_asked(job), levels)


# What each rule about the work says of a posting: its points and the detail the breakdown shows.
_Said = tuple[float, dict[str, Any]]


class Reading:
    """A posting as the rules read it, each thing once and only when a rule asks.

    What it says depends on the posting alone (its level, the years and the languages it asks for) or on the posting and a
    track (its title, skills and domain). None of it depends on the person's years, languages, countries or marks: kept
    from one search to the next, a changed filter is only a sum done again."""

    def __init__(self, job: Job):
        self.job = job
        self.title = job_title(job.title)
        self._text: str | None = None
        self._tracks: dict[int, dict[str, _Said]] = {}

    @property
    def text(self) -> str:
        if self._text is None:
            job = self.job              # each part apart: the description alone is asked for again, to tell its language
            self._text = " ".join(filter(None, map(canonical, (job.title, job.company, job.location, job.description))))
        return self._text

    @cached_property
    def level(self) -> str:
        return detect_seniority(self.job.title, self.job.description)

    @cached_property
    def years(self) -> int:
        return required_years(self.job.description)

    @cached_property
    def languages(self) -> list[_Asked]:
        return languages_asked(self.job)

    @cached_property
    def language(self) -> str:
        return detect_language(self.job.description or self.job.title)

    @cached_property
    def written_in(self) -> tuple[str, ...]:
        return stack.in_text(self.job.description or "")

    @cached_property
    def unpaid(self) -> bool:
        return not _UNPAID_WORDS.isdisjoint(_words(self.text)) and _UNPAID.search(self.text) is not None

    def says(self, rule: str, track: dict[str, Any]) -> _Said:
        """The points and the detail of the `rule` "title", "skills" or "domain" on this track. The detail is the caller's."""
        said = self._tracks.setdefault(id(track), {})
        if rule not in said:
            if rule == "title":
                said[rule] = title_rule(self.title, self.text, track, title_parts(self.job.title, self.job.company),
                                        _places(self.job.location))
            else:
                said[rule] = (skills_rule if rule == "skills" else domain_rule)(self.text, track)
        points, detail = said[rule]
        return points, dict(detail)

    def rest(self) -> None:
        """Let go of the text, which takes the most room. It is read again if a rule asks."""
        self._text = None

    def other_tracks(self) -> None:
        """The tracks have changed: what the posting says to the old ones is of no use."""
        self._tracks.clear()


@dataclass(slots=True)
class Gate:
    """A hard rule. Failing one rejects the job whatever the score."""

    name: str
    reason: str


_PATTERNS: dict[str, re.Pattern[str]] = {}


def _plain(value: str) -> str:
    """Lowercase, accents folded, punctuation kept."""
    return fold_marks(value or "").lower()


def _compiled(pattern: str) -> re.Pattern[str]:
    if pattern not in _PATTERNS:
        _PATTERNS[pattern] = re.compile(pattern, re.I)
    return _PATTERNS[pattern]


# Match the terms of employment, not any mention of the words. "Volunteer"
# on its own appears in the benefits section of well-paid jobs — offering
# volunteering days is a perk, and treating it as a red flag rejected 671
# perfectly good postings before anyone noticed.
_UNPAID = re.compile(
    r"\b(commission[- ]only|100% commission|no basic salary|no salary|no (fixed|base) (salary|pay)"
    r"|(your )?income is (your |entirely |only )?commission|paid (only )?(per|on) (closed|successful) (client|deal|sale)s?"
    r"|unpaid (internship|position|role|placement|work)"
    r"|volunteer (position|role|opportunity|basis|placement)"
    r"|on a voluntary basis|without remuneration)\b")
_UNPAID_WORDS = frozenset(("commission", "salary", "pay", "paid", "unpaid", "volunteer", "voluntary", "remuneration"))


def _years(profile: dict[str, Any]) -> int | None:
    """The person's years of experience; None when they never said, which is not the same as having none."""
    told = profile.get("years_experience", 0)
    return None if told is None else int(told)


def check_gates(job: Job, profile: dict[str, Any], reading: Reading | None = None) -> list[Gate]:
    prefs = profile.get("preferences", {})
    reading = reading or Reading(job)
    failures: list[Gate] = []

    # Language: a role that demands a language above the candidate's level is
    # not a fit, however good everything else looks.
    levels = {l["code"]: l.get("level", "") for l in profile.get("languages", [])}
    order = CEFR
    gated: set[str] = set()
    if prefs.get("language_gates_builtin", True):
        for code, need in languages_missing(reading.languages, levels):
            gated.add(code)
            failures.append(Gate(
                "language",
                f"requires {LANGUAGES[code][0]} at ~{need} (profile: {levels.get(code) or 'none'})",
            ))
    # The profile's own rules: patterns written for a language or a phrasing
    # the built-in reading does not cover.
    rules = [r for r in prefs.get("language_gates", []) if r["code"] not in gated]
    # Language rules read the posting with its punctuation kept: the canonical
    # text has no full stops, so "excellent communication. ...our Polish
    # entities" read as one phrase and rejected roles that never asked for Polish.
    plain = _plain(job.text()) if rules else ""
    for rule in rules:
        code = rule["code"]
        # `word` is an optional cheap test (the language's name): most postings
        # never mention Swedish, and the full pattern is not worth running on them.
        if rule.get("word") and not _compiled(rule["word"]).search(plain):
            continue
        if not _compiled(rule["pattern"]).search(plain):
            continue
        have = levels.get(code, "")
        need = rule.get("min_level", "C1")
        have_i = order.index(have) if have in order else -1
        need_i = order.index(need) if need in order else len(order)
        if have_i < need_i:
            failures.append(Gate(
                "language",
                f"requires {code.upper()} at ~{need} (profile: {have or 'none'})",
            ))

    blocked = [canonical(c) for c in prefs.get("countries_blocked", [])]
    if job.country and canonical(job.country) in blocked:
        failures.append(Gate("location", f"country {job.country} is excluded"))

    allowed = prefs.get("countries_allowed") or []
    if allowed and job.country and job.country not in allowed:
        # "Remote" almost never means "remote from anywhere": a role listed as
        # remote in Bangalore or New York is still hiring in that country. Only
        # a posting whose country cannot be determined gets the benefit of the
        # doubt.
        failures.append(Gate("location", f"{job.country} outside target countries"))
    elif allowed and not job.country and set(allowed) <= EUROPE and (region := outside_europe_region(f"{job.location} / {job.title}")):
        # "Home Based - Americas" names no country, but it does name where the employer hires;
        # so does "HR Operations Specialist, APAC" listed as "Hybrid".
        failures.append(Gate("location", f"hires in {region.upper() if len(region) <= 5 else region.title()}, "
                                         "outside target countries"))

    for term in prefs.get("hard_reject_keywords", []):
        if _matches([term], reading.text):
            failures.append(Gate("keyword", f"posting mentions '{term}'"))

    seniority = reading.level
    years_have = _years(profile)
    if seniority in prefs.get("seniority_reject", []):
        failures.append(Gate("seniority", f"role reads as '{seniority}'"))
    elif (seniority == "intern" and "intern" not in prefs.get("seniority_target", ["junior", "mid"])
          and years_have is not None and years_have >= INTERN_UNTIL_YEARS):
        # Training is for who starts; nobody with years of work behind them is its audience.
        failures.append(Gate("seniority", f"an internship or an apprenticeship (profile: {years_have} years of experience)"))

    if years_have is not None and reading.years - years_have >= YEARS_REJECT_AT:
        failures.append(Gate(
            "experience",
            f"asks {reading.years} years (profile: {years_have})",
        ))

    if reading.unpaid:
        failures.append(Gate("terms", "unpaid or commission-only"))

    return failures


# --------------------------------------------------------------- the rules
#
# Each rule reads the posting against one part of the track or the profile and
# returns its points with the detail the breakdown shows. score_job adds them up
# and decides the verdict; nothing else happens there, so each rule can be
# tested, and read, on its own.


@lru_cache(maxsize=1 << 17)
def job_title(title: str) -> str:
    """A posting's title as the title rule reads it."""
    return normalize_title(one_gender(title or ""))


# What stands between the parts of a title, and the words that add nothing to a job's name: the level, the contract, the
# gender. No comma: "Architect, Database Systems" is one name, turned round.
_TITLE_PARTS = re.compile(r"[()\[\]{}|/;:•·*]+|\s[-–—‒]+|[-–—‒]+\s")
_PREFIX = re.compile(r"\((\w+)\)(?=\w)")                       # "(Ober)Bauleiter"
_WHERE = re.compile(r"\b(?:at|for|with|fur|bei|im|chez|pour|para|per|presso|hos|till|voor|bij|dla)\b")
_ADDS_NOTHING = frozenset("""
    senior junior sr jr snr jnr medior mid experienced erfahrener erfahrene confirme confirmee experimente experimentee
    debutant debutante mlodszy mlodsza starszy starsza i ii iii iv 1 2 3 4 5
    m f w d x h v k e gn div mf fm mw wm hf fh mfd fmd mwd wmd all genders gender
    cdi cdd interim stage stagiaire alternance tirocinio full part time fulltime parttime vollzeit teilzeit
    remote hybrid onsite freelance permanent temporary contract tempo indeterminato determinato new job
""".split())


@lru_cache(maxsize=256)
def title_parts(title: str, company: str = "") -> frozenset[str]:
    """The parts of a posting's title that could be a job's name by themselves, without level, contract and gender:
    "Senior Architekt (m/w/d) für Wohnungsbau" has "architekt" in it, "Solution Architect" only "solution architect".
    Nor the employer's name: "Business Development Executive - Gartner" is no gardener's."""
    parts = set()
    for part in _TITLE_PARTS.split(_PREFIX.sub(r"\1", one_gender(title or ""))):
        name = _WHERE.split(canonical(part), maxsplit=1)[0]
        parts.add(" ".join(w for w in name.split() if w not in _ADDS_NOTHING and not w.isdigit()))
    return frozenset(parts - {"", canonical(company)})


@lru_cache(maxsize=256)
def _places(location: str) -> frozenset[str]:
    """The names of the place a posting is at: a title often ends with them, and some are a job's name in another
    language. Oss is a Dutch town, an "OSS" an Italian care worker; Tata is a Hungarian one, a "tata" a nanny."""
    return frozenset(canonical(part) for part in re.split(r"[,;/|()]|\s[-–—]\s", location or "")) - {""}


def _named(terms: list[str], title_c: str, titles: dict[str, Any], parts: frozenset[str],
           places: frozenset[str] = frozenset()) -> list[str]:
    """The names of a job found in a title. Not those that are a piece of another job's longer name, nor the words that
    are in too many jobs' names to say one ("alone": architect, assistant) unless a part of the title is just that, nor
    the name of the town."""
    hits = _still_there(_matches(terms, title_c), title_c, titles.get("others", []))
    if hits and places:
        hits = [h for h in hits if canonical(h) not in places]
    alone = titles.get("alone")
    return [h for h in hits if h not in alone or h in parts or f"{h}s" in parts] if hits and alone else hits


def _still_there(hits: list[str], title_c: str, others: list[str]) -> list[str]:
    """The names found in a title that are not only a piece of another job's longer name: "chef" is found in "Chef de
    projet" and "steward" in "Data Steward", and neither posting is for one."""
    longer = [canonical(o) for o in _matches(others, title_c)] if hits and others else []
    if not longer:
        return hits
    rest = title_c
    for name in sorted(longer, key=len, reverse=True):
        rest = re.sub(rf"(?<!\w){re.escape(name)}(?:s|es)?(?!\w)", "|", rest)
    return [h for h in hits if _matches([h], rest) or not any(f" {canonical(h)} " in f" {name} " for name in longer)]


def title_rule(title_c: str, text: str, track: dict[str, Any],
               parts: frozenset[str] = frozenset(), places: frozenset[str] = frozenset()) -> tuple[float, dict[str, Any]]:
    """How well the title names the job. A title that names another job ("Payroll & HR Administrator",
    "Customer Success Manager, HR Tech") is that job, whatever HR vocabulary follows. `parts`: see `title_parts`; `places`:
    see `_places`."""
    titles = track.get("titles", {})
    parts = parts or frozenset((title_c,))
    avoid = _matches(titles.get("avoid", []), title_c)
    strong, good, weak = (_named(titles.get(how, []), title_c, titles, parts, places) for how in ("strong", "good", "weak"))
    if strong:
        points = WEIGHTS["title"]
    elif good:
        points = WEIGHTS["title"] * 0.7
    elif weak:
        points = WEIGHTS["title"] * 0.4
    else:
        # Nothing in the title, but the body may still describe the job.
        body_hits = set(_matches(titles.get("strong", []) + titles.get("good", []), text)).difference(titles.get("alone", []))
        points = WEIGHTS["title"] * 0.2 if body_hits else 0.0
    if avoid and not strong:
        points = 0.0
    return points, {"points": round(points, 1), "max": WEIGHTS["title"],
                    "strong": strong, "good": good, "weak": weak, "avoid": avoid}


def _title_hits(title: dict[str, Any]) -> bool:
    return bool(title["strong"] or title["good"] or title["weak"])


def names_the_job(title: str, tracks: list[dict[str, Any]]) -> bool:
    """Whether a posting's title has a title of one of the tracks in it."""
    title_c, parts = job_title(title), title_parts(title)
    return any(_named(titles.get(how, []), title_c, titles, parts)
               for titles in (t.get("titles", {}) for t in tracks) for how in ("strong", "good", "weak"))


def skills_rule(text: str, track: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """Must-have terms weigh 70%, nice-to-have 30%, each against the number the track calls enough."""
    must_hits = _matches(track.get("must_have_any", []), text)
    nice_hits = _matches(track.get("nice_to_have", []), text)
    must_ratio = min(1.0, len(must_hits) / max(1, track.get("must_have_target", 3)))
    nice_ratio = min(1.0, len(nice_hits) / max(1, track.get("nice_to_have_target", 5)))
    points = WEIGHTS["skills"] * (0.7 * must_ratio + 0.3 * nice_ratio)
    return points, {"points": round(points, 1), "max": WEIGHTS["skills"],
                    "must_have": must_hits, "nice_to_have": nice_hits}


def domain_rule(text: str, track: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    hits = _matches(track.get("domain", []), text)
    points = WEIGHTS["domain"] * min(1.0, len(hits) / max(1, track.get("domain_target", 3)))
    return points, {"points": round(points, 1), "max": WEIGHTS["domain"], "matched": hits}


def location_rule(job: Job, prefs: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """Remote or a preferred city scores in full; a target country partly; elsewhere little."""
    preferred = [canonical(c) for c in prefs.get("locations_preferred", [])]
    loc_c = canonical(job.location)
    full = WEIGHTS["location"]
    if job.remote == "remote" and prefs.get("remote_ok", True):
        points, why = full, "remote"
    elif any(city and city in loc_c for city in preferred):
        points, why = full, "preferred city"
    elif job.country in (prefs.get("countries_allowed") or []):
        points = full * (0.8 if prefs.get("relocation") else 0.5) + (full * 0.1 if job.remote == "hybrid" else 0)
        why = f"target country ({job.country})"
    elif not job.country:
        points, why = full * 0.5, "location unknown"
    else:
        points, why = full * 0.2, f"outside targets ({job.country})"
    return points, {"points": round(points, 1), "max": full,
                    "why": why, "value": job.location or "-", "remote": job.remote}


def seniority_rule(reading: Reading, profile: dict[str, Any]) -> tuple[float, dict[str, Any], bool]:
    """Distance from the target levels, less 1.5 points per year asked beyond the profile's.

    The third value is the cap: asking clearly more years than the profile has
    keeps a posting out of the passes whatever else it scores: it is read, not
    prepared. A text that states no years asks for those its title stands for.
    Years the person never told count for nothing either way.
    """
    prefs = profile.get("preferences", {})
    seniority = reading.level
    targets = prefs.get("seniority_target", ["junior", "mid"])
    years_needed = reading.years
    told = _years(profile)
    years_have = max(years_needed, level_years(reading.job.title)) if told is None else told
    if seniority in targets:
        points = WEIGHTS["seniority"]
    else:
        distance = abs(SENIORITY_ORDER.index(seniority) - SENIORITY_ORDER.index(targets[-1]))
        points = max(0.0, WEIGHTS["seniority"] - 4.0 * distance)
    stretch = max(0, years_needed - years_have)
    points = max(0.0, points - min(6.0, 1.5 * stretch))
    detail = {"points": round(points, 1), "max": WEIGHTS["seniority"],
              "detected": seniority, "years_required": years_needed, "years_profile": told}
    above = 0 if years_needed else level_years(reading.job.title) - years_have
    return points, detail, max(stretch, above) >= YEARS_REVIEW_AT


def penalty_rule(reading: Reading, track: dict[str, Any],
                 prefs: dict[str, Any]) -> tuple[float, dict[str, Any] | None]:
    """Six points per unwanted term in the posting, twelve more when it is in the title, at most 25.

    In the title the term names the job itself ("Software Engineer, HR Tech"),
    not something the posting mentions in passing.
    """
    anti = track.get("anti", []) + prefs.get("soft_reject_keywords", [])
    if not anti:
        return 0.0, None
    hits = _matches(anti, reading.text)
    in_title = _matches(anti, reading.title)
    penalty = min(25.0, 6.0 * len(hits) + 12.0 * len(in_title))
    if not hits:
        return penalty, None
    detail: dict[str, Any] = {"points": -round(penalty, 1), "matched": hits}
    if in_title:
        detail["in_title"] = in_title
    return penalty, detail


def language_rule(reading: Reading, track: dict[str, Any], names_the_job: bool) -> tuple[float, list[str], str]:
    """Points off a posting written in programming languages the person does not list: which ones, and where it says so.

    `track["stack"]` has the person's languages, when they list any (see `stack.written_by`). A title that names others only
    is another job, whatever tools the two share; a developer's posting that names others only in its text probably is."""
    mine = track.get("stack")
    if not mine:
        return 0.0, [], ""
    titled = stack.in_title(reading.job.title)
    if titled:
        theirs = stack.others(titled, mine)
        return (LANGUAGE_IN_TITLE, theirs, "title") if theirs else (0.0, [], "")
    if names_the_job and track.get("writes_code"):
        theirs = stack.others(reading.written_in, mine)
        if theirs:
            return LANGUAGE_IN_TEXT, theirs, "text"
    return 0.0, [], ""


def verdict_for(final: int, *, gated: bool, names_another_job: bool, capped: bool,
                turned_down: bool = False) -> str:
    """Gates reject; so does a title the track avoids, or a posting the person marked not for them;
    otherwise the score decides, with the years cap."""
    if gated or names_another_job or turned_down:
        return "reject"
    if final >= PASS_AT:
        return "review" if capped else "pass"
    return "review" if final >= REVIEW_AT else "reject"


def score_job(job: Job, profile: dict[str, Any], track: dict[str, Any],
              reading: Reading | None = None, gates: list[Gate] | None = None,
              feedback: tuple[float, dict[str, Any] | None, bool] | None = None) -> Score:
    """Score one job against one positioning track.

    `reading` is what the posting says; `score_all` makes it once and
    passes it in, since reading a long description again for every track is
    the difference between scoring five thousand postings in seconds or in
    minutes.
    """
    reading = reading or Reading(job)
    prefs = profile.get("preferences", {})
    breakdown: dict[str, Any] = {}

    title_points, breakdown["title"] = reading.says("title", track)
    skill_points, breakdown["skills"] = reading.says("skills", track)
    domain_points, breakdown["domain"] = reading.says("domain", track)
    if track.get("esco") and domain_points and not breakdown["skills"]["must_have"] and not _title_hits(breakdown["title"]):
        # In a track made from an occupation the domain is ESCO's optional knowledge, which says where the job is done,
        # not what it is: alone, with neither the title nor one skill the job needs, it made a support post at an
        # accounting school an accountant's. In a track written by hand the domain is what the person asked for.
        domain_points = breakdown["domain"]["points"] = 0.0
        breakdown["domain"]["alone"] = True
    location_points, breakdown["location"] = location_rule(job, prefs)
    sen_points, breakdown["seniority"], capped = seniority_rule(reading, profile)
    penalty, penalties = penalty_rule(reading, track, prefs)
    off, languages, where = language_rule(reading, track, bool(breakdown["title"]["strong"] or breakdown["title"]["good"]))
    if languages:
        penalty += off
        penalties = penalties or {"points": 0.0, "matched": []}
        names = [stack.NAMES[k] for k in languages]
        penalties = {**penalties, "points": round(penalties["points"] - off, 1), "matched": [*penalties["matched"], *names],
                     "languages": names, "languages_in": where}
    if penalties:
        breakdown["penalties"] = penalties
    total = title_points + skill_points + domain_points + location_points + sen_points - penalty
    feedback_points, feedback_detail, turned_down = feedback or (0.0, None, False)
    if feedback_detail:
        breakdown["feedback"] = feedback_detail
        total += feedback_points

    if gates is None:
        gates = check_gates(job, profile, reading)
    if gates:
        breakdown["gates"] = [{"gate": g.name, "reason": g.reason} for g in gates]

    final = max(0, min(100, round(total)))
    title = breakdown["title"]
    # "Senior Security Engineer" at an HR-tech company scores on skills, domain and location alone,
    # often into review; the track's own avoid list says it is not this job.
    names_another_job = bool(title["avoid"]) and not (title["strong"] or title["good"])
    verdict = verdict_for(final, gated=bool(gates), names_another_job=names_another_job, capped=capped,
                          turned_down=turned_down)
    if not gates and names_another_job:
        title["names_another_job"] = True
    elif not gates and final >= PASS_AT and capped and breakdown["seniority"]["years_required"]:
        breakdown["seniority"]["capped"] = True

    breakdown["language"] = reading.language
    breakdown["total"] = final
    return Score(
        job_id=job.id, track=track["id"], score=final, verdict=verdict,
        breakdown=breakdown, scorer_version=SCORER_VERSION,
    )


_Shares = dict[str, list[tuple[frozenset[str], float]]]


class Sift:
    """The most a posting can score on a track by the words it has, looked up and not searched for.

    A term can only be where all its words are, so the terms with every word in the posting are at least as many as the
    terms found in it. Nearly every posting is another job and stops here, at a tenth of the cost."""

    _TITLES = (("strong", 1.0), ("good", 0.7), ("weak", 0.4))
    _TERMS = (("must_have_any", "must_have_target", 3, 0.7 * WEIGHTS["skills"]),
              ("nice_to_have", "nice_to_have_target", 5, 0.3 * WEIGHTS["skills"]),
              ("domain", "domain_target", 3, float(WEIGHTS["domain"])))

    def __init__(self, tracks: list[dict[str, Any]]):
        self.tracks = [self._read(t) for t in tracks]

    @classmethod
    def _read(cls, track: dict[str, Any]) -> tuple[_Shares, list[tuple[_Shares, float]], bool]:
        """What each term is worth, by its word in the index: the titles', then each list's with the most it can give."""
        whole = True                       # every term has a letter or a digit in it: the words tell all

        def shares(terms: list[str], worth: float, into: _Shares) -> _Shares:
            nonlocal whole
            needles, index, regex_only = _matcher(terms)
            whole = whole and not regex_only
            times = Counter(terms)         # a term listed twice counts twice, here as in the rules
            for word, entries in index.items():
                into.setdefault(word, []).extend((rest, worth * times[needles[needle]]) for _, _, needle, rest in entries)
            return into

        titles: _Shares = {}
        for how, share in cls._TITLES:
            shares(track.get("titles", {}).get(how, []), share * WEIGHTS["title"], titles)
        lists = [(shares(track.get(key, []), most / max(1, track.get(target, usual)), {}), most)
                 for key, target, usual, most in cls._TERMS]
        return titles, lists, whole

    def may_name(self, title_c: str) -> bool:
        """Whether a title could have a title of one of the tracks in it: when not, `names_the_job` says no too."""
        words = frozenset(_RUN.findall(title_c))
        return any(not whole or any(rest <= words for word in words & titles.keys() for rest, _ in titles[word])
                   for titles, _, whole in self.tracks)

    def most(self, number: int, title_c: str, text: str) -> float:
        """The title's, the skills' and the domain's points on track `number`: never less than the rules give."""
        titles, lists, whole = self.tracks[number]
        if not whole:
            return float(WEIGHTS["title"] + WEIGHTS["skills"] + WEIGHTS["domain"])
        words = _words(text)
        in_title = frozenset(_RUN.findall(title_c))
        points = max((worth for word in in_title & titles.keys() for rest, worth in titles[word] if rest <= in_title),
                     default=0.0)
        if not points and not words.isdisjoint(titles):
            points = 0.2 * WEIGHTS["title"]           # not in the title, but perhaps in the body
        for terms, most in lists:
            points += min(most, sum(worth for word in words & terms.keys() for rest, worth in terms[word] if rest <= words))
        return points + 1e-6

    def within(self, floor: float, words: WordIndex) -> set[int] | None:
        """The postings of the index that could reach `floor`, those `out_of_reach` would not turn away; None when only
        reading can tell. The same sum as `most`, made term by term: the words of nearly every posting are never looked at."""
        within: set[int] = set()
        least = floor - WEIGHTS["location"] - WEIGHTS["seniority"] - 0.5
        for titles, lists, whole in self.tracks:
            if not whole or least <= 0:
                return None
            points: dict[int, float] = {}
            worth_of: dict[float, set[int]] = {}
            for word in titles.keys() & words.titles.keys():
                for rest, worth in titles[word]:
                    worth_of.setdefault(worth, set()).update(words.having(word, rest, True))
            # Not in the title, but perhaps in the body.
            points.update(dict.fromkeys(set().union(*(words.texts[w] for w in titles.keys() & words.texts.keys())),
                                        0.2 * WEIGHTS["title"]))
            for worth in sorted(worth_of):
                points.update(dict.fromkeys(worth_of[worth], worth))
            for terms, most in lists:
                found: dict[float, Counter[int]] = {}
                for word in terms.keys() & words.texts.keys():
                    for rest, worth in terms[word]:
                        found.setdefault(worth, Counter()).update(words.having(word, rest, False))
                share: dict[int, float] = {}
                for worth, times in found.items():
                    for number, n in times.items():
                        share[number] = share.get(number, 0.0) + worth * n
                for number, sum_ in share.items():
                    points[number] = points.get(number, 0.0) + min(most, sum_)
            within.update(number for number, sum_ in points.items() if sum_ + 1e-6 >= least)
        return within

    def naming(self, words: WordIndex) -> set[int] | None:
        """The postings of the index whose title `may_name` the job; None when only reading can tell."""
        if not all(whole for _, _, whole in self.tracks):
            return None
        return {number for titles, _, _ in self.tracks for word in titles.keys() & words.titles.keys()
                for rest, _ in titles[word] for number in words.having(word, rest, True)}

    def out_of_reach(self, floor: int, title_c: str, text: str) -> bool:
        """Whether a posting stays under `floor` on every track with full marks for its place and its level."""
        rest = WEIGHTS["location"] + WEIGHTS["seniority"]
        return all(round(rest + self.most(i, title_c, text)) < floor for i in range(len(self.tracks)))


def could_reach(floor: int, reading: Reading, tracks: list[dict[str, Any]]) -> bool:
    """Whether a posting can score `floor` for anyone who looks for this job with these skills, wherever they look and
    whatever years and languages they have: with full marks for the place and the level."""
    return any(_reaches(floor, reading, t, float(WEIGHTS["location"] + WEIGHTS["seniority"])) for t in tracks)


def _reaches(floor: int, reading: Reading, track: dict[str, Any], start: float) -> bool:
    """Whether the posting can score `floor` on this track, with full marks for what has not been read yet: the level
    and the years are in `start`. Cheapest first: the title and the skills already say that most are another job."""
    title, detail = reading.says("title", track)
    if detail["avoid"] and not (detail["strong"] or detail["good"]):
        return False                                       # another job by name: rejected whatever it scores
    best = start + title
    if round(best + WEIGHTS["skills"] + WEIGHTS["domain"]) < floor:
        return False
    best += reading.says("skills", track)[0]
    return round(best + WEIGHTS["domain"]) >= floor and round(best + reading.says("domain", track)[0]) >= floor


def score_all(job: Job, profile: dict[str, Any], tracks: list[dict[str, Any]],
              feedback: Feedback | None = None, floor: int = 0, sift: Sift | None = None,
              reading: Reading | None = None) -> list[Score]:
    """Score a job against every track. The best track is the one to apply on.

    With a `floor`, a posting that cannot reach it on any track is not read to the end and gets no score at all:
    an empty list. Every other posting scores as it would without. `sift`, made from the same tracks, is only faster, and
    so is a `reading` of this job kept from an earlier search."""
    reading = reading or Reading(job)
    # The person's marks depend on the posting and the profile, never on the track, and so do the gates: read once.
    marks = feedback.adjust(job) if feedback is not None else None
    if floor:
        start = WEIGHTS["seniority"] + max(0.0, marks[0] if marks else 0.0) + location_rule(job, profile.get("preferences", {}))[0]
        if not any((sift is None or round(start + sift.most(i, reading.title, reading.text)) >= floor)
                   and _reaches(floor, reading, t, start) for i, t in enumerate(tracks)):
            return []
    gates = check_gates(job, profile, reading)
    return sorted(
        (score_job(job, profile, t, reading, gates, marks) for t in tracks),
        key=lambda s: s.score, reverse=True,
    )


def explain(score: Score) -> str:
    """Human-readable one-screen justification of a score."""
    b = score.breakdown
    lines = [f"{score.track}: {score.score}/100 → {score.verdict.upper()}"]
    for dim in ("title", "skills", "domain", "location", "seniority"):
        if dim not in b:
            continue
        d = b[dim]
        detail = ""
        if dim == "title":
            hits = d["strong"] + d["good"] + d["weak"]
            detail = ", ".join(hits[:4]) or "no title keyword"
            if d.get("avoid") and not d["strong"]:
                detail = f"names another job: {', '.join(d['avoid'][:3])}"
                if d.get("names_another_job"):
                    detail += " — rejected on this track"
        elif dim == "skills":
            detail = ", ".join((d["must_have"] + d["nice_to_have"])[:6]) or "no skill overlap"
        elif dim == "domain":
            detail = ", ".join(d["matched"][:5]) or "no domain signal"
        elif dim == "location":
            detail = f"{d['value']} — {d['why']}"
        elif dim == "seniority":
            detail = f"{d['detected']}, {d['years_required']}y required"
            if d.get("capped"):
                detail += f" against {d['years_profile']}: read it, at most"
        lines.append(f"  {dim:<10} {d['points']:>5}/{d['max']:<3} {detail}")
    if "penalties" in b:
        lines.append(f"  {'penalty':<10} {b['penalties']['points']:>5}     {', '.join(b['penalties']['matched'])}")
    for value, word in (("more", "like"), ("less", "unlike")):
        mark = b.get("feedback", {}).get(value)
        if mark:
            lines.append(f"  {'feedback':<10} {b['feedback']['points']:>5}     {word} {mark['title']} at "
                         f"{mark['company']}: {mark['how']}")
    for gate in b.get("gates", []):
        lines.append(f"  GATE       {gate['gate']}: {gate['reason']}")
    return "\n".join(lines)
