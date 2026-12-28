"""What a letter written in one language needs to know of a CV and a posting written in others.

A CV in Italian and a posting in German make a letter in English: the job titles are said in the letter's language
where ESCO knows them, and a line that is not in it is marked, so that no one sends it as it is. The place in a posting
("GBR - SOM - BATH", "HQ Paris 4094|107 Avenue…") becomes a town a person would name, or its country.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from .esco import Esco, _bare, _said_of_a_woman, title_key
from .models import canonical
from .score import LANG_MARKERS

NAMES_FILE = Path(__file__).resolve().parent / "data" / "job_names.json"

# "I can move to …", "posso trasferirmi …": the countries of the feed, with the words that go before them.
COUNTRY = {
    "AD": ("Andorra", "ad Andorra"), "AL": ("Albania", "in Albania"), "AT": ("Austria", "in Austria"),
    "BA": ("Bosnia and Herzegovina", "in Bosnia ed Erzegovina"), "BE": ("Belgium", "in Belgio"),
    "BG": ("Bulgaria", "in Bulgaria"), "CH": ("Switzerland", "in Svizzera"), "CY": ("Cyprus", "a Cipro"),
    "CZ": ("Czechia", "in Cechia"), "DE": ("Germany", "in Germania"), "DK": ("Denmark", "in Danimarca"),
    "EE": ("Estonia", "in Estonia"), "ES": ("Spain", "in Spagna"), "FI": ("Finland", "in Finlandia"),
    "FR": ("France", "in Francia"), "GB": ("the United Kingdom", "nel Regno Unito"), "GR": ("Greece", "in Grecia"),
    "HR": ("Croatia", "in Croazia"), "HU": ("Hungary", "in Ungheria"), "IE": ("Ireland", "in Irlanda"),
    "IS": ("Iceland", "in Islanda"), "IT": ("Italy", "in Italia"), "LI": ("Liechtenstein", "in Liechtenstein"),
    "LT": ("Lithuania", "in Lituania"), "LU": ("Luxembourg", "in Lussemburgo"), "LV": ("Latvia", "in Lettonia"),
    "MC": ("Monaco", "nel Principato di Monaco"), "MD": ("Moldova", "in Moldavia"), "ME": ("Montenegro", "in Montenegro"),
    "MK": ("North Macedonia", "in Macedonia del Nord"), "MT": ("Malta", "a Malta"),
    "NL": ("the Netherlands", "nei Paesi Bassi"), "NO": ("Norway", "in Norvegia"), "PL": ("Poland", "in Polonia"),
    "PT": ("Portugal", "in Portogallo"), "RO": ("Romania", "in Romania"), "RS": ("Serbia", "in Serbia"),
    "SE": ("Sweden", "in Svezia"), "SI": ("Slovenia", "in Slovenia"), "SK": ("Slovakia", "in Slovacchia"),
    "SM": ("San Marino", "a San Marino"), "XK": ("Kosovo", "in Kosovo"),
}

# How a title says the level, and where the other language puts it. What is only a way to say "good at it" goes.
_LEVELS = (
    (re.compile(r"\bsenior\b|\bsr\b", re.I), "senior {}", "{} senior"),
    (re.compile(r"\bjunior\b|\bjr\b", re.I), "junior {}", "{} junior"),
    (re.compile(r"\bapprendista\b|\bapprentice\b", re.I), "apprentice {}", "apprendista {}"),
    (re.compile(r"\b(?:tirocinante|stagista|stage|tirocinio|intern(?:ship)?|trainee)\b", re.I), "trainee {}", "tirocinante {}"),
    (re.compile(r"\b(?:specializzat[oa]|qualificat[oa]|skilled|qualified)\b", re.I), "skilled {}", "{} con esperienza"),
)
_REMOTE = re.compile(r"[\s,;·–—(-]*\b(?:full[\s-]?|100%\s)?(?:remote|remoto|da remoto|smart working)\)?\s*$", re.I)


@lru_cache(maxsize=1)
def _everyday() -> tuple[dict[str, list[str]], dict[str, str]]:
    """The names of jobs as people say them, by ESCO code, and the English of the Italian titles ESCO has no match for."""
    try:
        data = json.loads(NAMES_FILE.read_text(encoding="utf-8"))
        titles = {_bare(title_key(it)): en for it, en in data["titles"].items()}
        return data["names"], {**{woman: en for it, en in titles.items() for woman in _said_of_a_woman(it)}, **titles}
    except (OSError, ValueError, KeyError):
        return {}, {}


# How words end in Italian and in English, for lines with none of the small words that tell a language.
_ENDS = {"it": re.compile(r"(?:zion[ei]|ment[oi]|ità|aggi[oa]?|eri[ae]|tric[ei]|tor[ei]|at[oi]|ich[ei]|enz[ae]|ur[ae])$"),
         "en": re.compile(r"(?:tions?|ings?|ments?|ness|ity|ed|ers?|ly|ship)$")}


def written_in(text: str, otherwise: str = "") -> str:
    """The language of a line of a CV, often too short for the words that tell one: `otherwise` when nothing does.

    Between Italian, English and `otherwise`, the language of the rest of the CV: "report in Power BI" has two words of
    Romanian in it and is not Romanian. Any other language needs three words of its own.
    """
    hits: Counter[str] = Counter()
    for word in re.findall(r"\w+", canonical(text)):
        hits.update(LANG_MARKERS.get(word, ()))
    # Names of tools and acronyms are nobody's words.
    words = [w.lower() for w in re.findall(r"[^\W\d_]{4,}", text) if w[1:] == w[1:].lower()]
    likely = {"it", "en", otherwise} - {""}
    for lang, ends in _ENDS.items() if otherwise in ("", "it", "en") else ():      # "réclamations" ends as English does
        hits[lang] += sum(bool(ends.search(w)) for w in words)
    counts = {lang: n for lang, n in hits.items() if n and (lang in likely or n >= 3)}
    if counts:
        best = max(counts.values())
        first = [lang for lang in (otherwise, "it", "en", *sorted(counts)) if counts.get(lang) == best]
        if best >= 2 or len(counts) == 1:
            return first[0]
    if len(words) >= 2:
        vowels = sum(w[-1] in "aeiouàèéìòù" for w in words) / len(words)
        if vowels >= 0.75:
            return otherwise if otherwise in ("es", "pt") else "it"
        if vowels <= 0.4 and otherwise in ("", "it") and len(words) > 2:
            return "en"
    return otherwise


def employer(name: str) -> str:
    """An employer's name without how the work was done: 'CloudSoft, remote'. Nothing for who worked for themselves."""
    name = _REMOTE.sub("", name.strip())
    return "" if re.fullmatch(r"(?:freelance|free lance|autonom[oa]|libero professionista|libera professionista|"
                              r"self[- ]employed|p\.?\s?iva|partita iva)", name, re.I) else name


def level_apart(title: str, language: str) -> tuple[str, str]:
    """A title without its level, and how the letter's language says one: ("cuoco", "skilled {}") for "Cuoco qualificato"."""
    for words, english, italian in _LEVELS:
        if words.search(title):
            return " ".join(words.sub(" ", title).split()), english if language == "en" else italian
    return title, "{}"


# Names of languages and tools open a title without losing their capital: "Java developer", "German teacher".
_NAMES = frozenset("""java javascript python ruby php android salesforce oracle excel linux drupal wordpress magento
    english italian german french spanish dutch portuguese polish russian chinese arabic european""".split())


# What stays in capitals when a title written all in capitals is put as one says it.
_INITIALS = frozenset("""hr it oss asa rspp aspp plc cnc qa ux ui bi sap erp crm seo sem hse qhse ehs cad bim gis sql php ios ai
    ceo cfo cto coo pmo pr uk eu usa ip tv ict nlp b2b b2c""".split())


def spoken(title: str) -> str:
    """'HR BUSINESS PARTNER', as many CVs write a role, is 'HR business partner'. Any other title is as it was."""
    if not title.isupper() or len(title) < 5:              # "OSS", "RSPP", "CEO"
        return title
    return re.sub(r"\b\w&\w\b|[^\W_]+", lambda w: w[0] if "&" in w[0] or w[0].lower() in _INITIALS else
                  w[0].capitalize() if w[0].lower() in _NAMES else w[0].lower(), title)


def in_a_sentence(title: str) -> str:
    """'Hair stylist' as it stands inside a sentence, 'hair stylist'; 'Data Analyst' and 'HR manager' as they are."""
    title = spoken(title)
    first, _, rest = title.partition(" ")
    plain = first[1:] == first[1:].lower() and rest == rest.lower() and first.lower() not in _NAMES
    return title[:1].lower() + title[1:] if plain else title


def said_in(esco: Esco | None, title: str, language: str) -> str:
    """A CV's job title in the letter's language. The title itself when it is in it already; "" when it cannot be said.

    Only a title that is all one occupation's name, but for the level, is translated: "medico in formazione
    specialistica" is not a doctor, and half of a title is not that title.
    """
    if esco is None or not title.strip():
        return ""
    plain, form = level_apart(title, language)
    names, italian = _everyday()
    if language == "en" and (said := italian.get(_bare(title_key(plain)))):
        return form.format(said)
    found = esco.classify(plain)
    if not found:
        return ""
    best = found[0]
    known = [*esco.labels(best.occupation, [language]), *esco.market_labels(best.occupation, [language])]
    if language == "it":                                    # "cameriera ai piani": ESCO has the man's form alone
        known += [woman for name in known for woman in _said_of_a_woman(name)]
    if best.label in {_bare(k) for k in known} and best.words >= len(_bare(title_key(plain)).split()):
        level = form.replace("{}", "").strip()
        return in_a_sentence(form.format(plain) if level and level not in title.lower() else title)
    if best.words < len(_bare(title_key(plain)).split()):
        return ""
    everyday = names.get(esco.occupations[best.occupation].code)
    return form.format(everyday[0 if language == "en" else 1] if everyday and language in ("en", "it")
                       else esco.name(best.occupation, language))


# Before the town, a code ("CH - Visp", "GBR - SOM - BATH", "DE Remote"); in it, what is an address or a kind of place.
_CODES = re.compile(r"^(?:[A-Z]{2,3}\s*[-–:]\s*|[A-Z]{2}\s+(?=[A-Z][a-z]))+")
_NO_TOWN = re.compile(r"\d|\b(?:remote|home|based|hybrid|onsite|anywhere|various|multiple|several|worldwide|nationwide|"
                      r"europe|emea|office|hq|headquarters?|hub|plant|site|store|workshop|region|area|county|zentrale|"
                      r"community|locations?|cities|street|road|avenue|rue|via)\b", re.I)
# What a country calls itself is no town of it: "België", "Deutschland".
_NATIVE = frozenset("""deutschland osterreich schweiz suisse svizzera belgie belgique belgien espana italia france nederland
    polska cesko ceska republika slovensko slovenija magyarorszag romania danmark sverige norge suomi island eesti latvija
    lietuva portugal eire hrvatska srbija england scotland wales northern ireland great britain uk united kingdom holland
    netherlands luxemburg turkiye albania malta kypros hellas""".split())
_SMALL = frozenset("de del della di du des la le les sur sous en am an der im bei upon on of the and y do da dos".split())


def town(location: str) -> str:
    """The town a posting's location opens with, as one writes it; "" when it opens with something else."""
    first = re.split(r"\s*[;,(|/·>]\s*", _CODES.sub("", location.strip()), maxsplit=1)[0].strip(" -–.")
    if not 2 < len(first) <= 40 or _NO_TOWN.search(first) or len(first.split()) > 5:
        return ""
    if first.isupper() or first.islower():
        first = " ".join(w if i and w in _SMALL else "-".join(p[:1].upper() + p[1:] for p in w.split("-"))
                         for i, w in enumerate(first.lower().split()))
    return first[:1].upper() + first[1:]


def destination(posting: dict[str, Any], city: str, language: str, is_town: Callable[[str, str], bool]) -> str:
    """Where one would move for a posting, with the preposition: "to Dublin", "in Germania". "" when it is no move, or
    when the posting does not say. A town counts when `is_town` knows it: else its country is said."""
    code = str(posting.get("country", ""))
    if posting.get("remote") == "remote" or re.search(r"\bremote\b", str(posting.get("location", "")), re.I):
        return ""
    place = town(str(posting.get("location", "")))
    if place and city and canonical(place) == canonical(city):
        return ""
    country = COUNTRY.get(code)
    named = canonical(place)
    whole = named in _NATIVE or any(named == canonical(c[0]) for c in COUNTRY.values()) and named not in ("luxembourg", "monaco")
    if place and not whole and is_town(place, code):
        return f"to {place}" if language == "en" else f"a{'d' if place[0] in 'AÀÁ' else ''} {place}"
    if not country or code == "IT":             # who writes lives in Italy, or knows better than we do where to go
        return ""
    return f"to {country[0]}" if language == "en" else country[1]
