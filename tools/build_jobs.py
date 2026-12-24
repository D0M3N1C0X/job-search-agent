"""The pages "Infermiere in Svizzera": for each job and country, the night's real postings, the pay and the language.

tools/build_web.py has tools/jobs_page.py write them from the postings tools/build_where.py has already counted, and the
site gets, in Italian because they are for Italians who move:

    lavoro/                       every job, by area
    lavoro/<mestiere>/            one job, the countries hiring for it compared
    lavoro/<mestiere>/<paese>/    its postings there, each linked to the employer's own page

They are for whoever types "lavoro infermiere Svizzera" into a search engine, so what they hold is what that person
wants to know and no other page repeats: the openings, who has them and where, the language they are written in, what
the pay is worth. A pair with almost nothing to say gets no page; one with little (`LISTED`) gets a page that search
engines are asked to leave out. This file decides what is on them; tools/jobs_page.py how it is written and drawn.
"""
from __future__ import annotations

import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import groupby, zip_longest
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

from build_where import FREE, HOME, READS, Tally, full_time, slug  # noqa: E402

from jsa.score import detect_seniority  # noqa: E402

FEWEST = 3        # different postings a page needs to exist
LISTED = 8        # and to be offered to search engines, from at least two employers: below it says too little
EMPLOYERS = 2
ROWS = 40         # postings written on a page; the app has them all
MOST_PAY = 400_000   # a yearly figure above this was read wrong

# Italian names, and how one says "in": every country the feed can have a page for.
COUNTRIES = {
    "AT": "in Austria", "BE": "in Belgio", "BG": "in Bulgaria", "CH": "in Svizzera", "CY": "a Cipro", "CZ": "in Cechia",
    "DE": "in Germania", "DK": "in Danimarca", "EE": "in Estonia", "ES": "in Spagna", "FI": "in Finlandia", "FR": "in Francia",
    "GB": "nel Regno Unito", "GR": "in Grecia", "HR": "in Croazia", "HU": "in Ungheria", "IE": "in Irlanda", "IS": "in Islanda",
    "LI": "in Liechtenstein", "LT": "in Lituania", "LU": "in Lussemburgo", "LV": "in Lettonia", "MT": "a Malta",
    "NL": "nei Paesi Bassi", "NO": "in Norvegia", "PL": "in Polonia", "PT": "in Portogallo", "RO": "in Romania", "RS": "in Serbia",
    "SE": "in Svezia", "SI": "in Slovenia", "SK": "in Slovacchia",
}
# How employers' boards write each country, to tell it from the town beside it. The two-letter code is known already.
ALSO_WRITTEN = {
    "AT": "austria osterreich aut", "BE": "belgium belgie belgique bel", "BG": "bulgaria bgr", "CH": "switzerland schweiz suisse che",
    "CY": "cyprus cyp", "CZ": "czechia czech-republic cze", "DE": "germany deutschland deu ger", "DK": "denmark danmark dnk",
    "EE": "estonia eesti est", "ES": "spain espana esp", "FI": "finland suomi fin", "FR": "france fra",
    "GB": "united-kingdom uk gbr great-britain england scotland wales northern-ireland", "GR": "greece hellas grc", "HR": "croatia hrvatska hrv",
    "HU": "hungary magyarorszag hun", "IE": "ireland irl", "IS": "iceland isl", "LI": "liechtenstein lie", "LT": "lithuania lietuva ltu",
    "LU": "lux", "LV": "latvia lva", "MT": "malta mlt", "NL": "netherlands the-netherlands nederland nld holland", "NO": "norway norge nor",
    "PL": "poland polska pol", "PT": "portugal prt", "RO": "romania rou", "RS": "serbia srb", "SE": "sweden sverige swe",
    "SI": "slovenia svn", "SK": "slovakia slovak-republic svk",
}
_A_COUNTRY = frozenset(" ".join(ALSO_WRITTEN.values()).split()) | {"luxemburg", "italy", "israel", "usa", "united-states", "turkey", "ukraine"}
# Towns an Italian knows by another name, under the ways postings write them. A town of another country on the list of a
# posting open in several is left out of this country's page.
TOWNS = {
    "AT": {"Vienna": "wien vienna", "Salisburgo": "salzburg"},
    "BE": {"Bruxelles": "brussel brussels bruxelles", "Anversa": "antwerpen antwerp anvers", "Gand": "gent ghent", "Liegi": "liege", "Lovanio": "leuven"},
    "BG": {"Sofia": "sofia"},
    "CH": {"Ginevra": "geneve geneva genf", "Zurigo": "zurich", "Basilea": "basel bale", "Berna": "bern berne", "Losanna": "lausanne",
           "Lucerna": "luzern lucerne", "San Gallo": "st-gallen sankt-gallen", "Friburgo": "fribourg"},
    "CZ": {"Praga": "praha prague"},
    "DE": {"Monaco di Baviera": "munchen munich muenchen", "Berlino": "berlin", "Amburgo": "hamburg", "Colonia": "koln cologne koeln",
           "Francoforte": "frankfurt frankfurt-am-main frankfurt-main", "Stoccarda": "stuttgart", "Norimberga": "nurnberg nuremberg nuernberg",
           "Dresda": "dresden", "Lipsia": "leipzig", "Brema": "bremen", "Düsseldorf": "dusseldorf duesseldorf", "Hannover": "hannover hanover",
           "Augusta": "augsburg", "Friburgo in Brisgovia": "freiburg freiburg-im-breisgau freiburg-i-b"},
    "DK": {"Copenaghen": "kobenhavn copenhagen"},
    "ES": {"Barcellona": "barcelona", "Siviglia": "sevilla seville", "Saragozza": "zaragoza", "Malaga": "malaga", "Madrid": "madrid"},
    "FI": {"Helsinki": "helsinki"},
    "FR": {"Parigi": "paris", "Lione": "lyon", "Marsiglia": "marseille", "Tolosa": "toulouse", "Nizza": "nice", "Strasburgo": "strasbourg", "Lilla": "lille"},
    "GB": {"Londra": "london", "Edimburgo": "edinburgh"},
    "GR": {"Atene": "athens athina", "Salonicco": "thessaloniki"},
    "HR": {"Zagabria": "zagreb"},
    "HU": {"Budapest": "budapest"},
    "IE": {"Dublino": "dublin"},
    "LT": {"Vilnius": "vilnius"},
    "LU": {"Lussemburgo": "luxembourg"},
    "NL": {"L’Aia": "den-haag the-hague s-gravenhage", "Amsterdam": "amsterdam"},
    "NO": {"Oslo": "oslo"},
    "PL": {"Varsavia": "warszawa warsaw", "Cracovia": "krakow cracow", "Breslavia": "wroclaw", "Danzica": "gdansk"},
    "PT": {"Lisbona": "lisboa lisbon", "Porto": "porto"},
    "RO": {"Bucarest": "bucuresti bucharest"},
    "RS": {"Belgrado": "beograd belgrade"},
    "SE": {"Stoccolma": "stockholm", "Göteborg": "goteborg gothenburg", "Malmö": "malmo"},
    "SI": {"Lubiana": "ljubljana"},
    # Outside the pages, but on the list of many postings open everywhere.
    "IT": {"Milano": "milano milan", "Roma": "roma rome", "Torino": "torino turin"},
}
_ITALIAN = {way: (country, name) for country, names in TOWNS.items() for name, ways in names.items() for way in ways.split()}
# What a board puts where the town goes: how one works there, or the name of a shop, an office, a cost centre.
_NO_TOWN = re.compile(r"\d|\b(?:remote|hybrid|home[- ]?office|offsite|flexible|field|worldwide|emea|europe|eu|nationwide|multiple|various|"
                      r"several|locations?|headquarters?|community|region)\b", re.I)
_OF_A_TOWN = re.compile(r"\s+(?:offices?|hq|store|outlet|city|area)$", re.I)
# "(m/w/d)", "H/F", "[F/H/X]": for whom the job is open, which is everyone.
_MARK = r"(?:[mwfhdvxnbgka]|gn|nb|div|divers|div\.)"
_OPEN_TO_ALL = re.compile(rf"\s*[(\[]\s*(?:{_MARK}(?:\s*[/|,*\-–:]\s*{_MARK})+|all genders?|gn|mwd)\s*[)\]]"
                          rf"|\s*[-–,|]?\s*(?<![\w/])[MWFHDVX]\s*/\s*[MWFHDVX](?:\s*/\s*{_MARK})?(?![\w/])", re.I)
NOT_LINKED = ("Chef",)   # counted on docs/dove/, but its postings are the cook's: one page for both


def plain(text: str) -> str:
    """Lower case, no accents, hyphens for what is not a letter: how names are compared here."""
    text = text.translate(str.maketrans({"ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "ß": "ss", "æ": "ae", "đ": "d"}))
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def town(place: str, country: str) -> str:
    """The town in one place a board wrote ("Germany - Osnabrueck", "LS Berlin, Berlin, Germany"); "" when it names none."""
    parts = [_OF_A_TOWN.sub("", p.strip()) for p in re.split(r",|/|\s[-–]\s|\s?\|\s?|[()]", place)]
    parts = [p for p in parts if plain(p) and plain(p) not in _A_COUNTRY and plain(p) != country.lower() and not _NO_TOWN.search(p)]
    longer = [p for p in parts if not re.fullmatch(r"[A-Z]{1,3}", p)]
    if not longer:
        return ""
    first = longer[0]
    # A shop's or an office's name, then its town: "SSI Berlin, Berlin".
    first = next((p for p in longer[1:] if plain(p) in plain(first)), first)
    if len(first) > 34 or len(first.split()) > 5:
        return ""
    where, known = _ITALIAN.get(plain(first), (country, ""))
    return "" if where != country else known or (first.title() if first.isupper() or first.islower() else first)


def towns(location: str, country: str) -> list[str]:
    return list(dict.fromkeys(filter(None, (town(p, country) for p in re.split(r";|\bor\b|\band\b", location)))))


def readable_title(title: str) -> str:
    """The title as the employer wrote it, without the marks that say it is open to all."""
    return re.sub(r"\s{2,}", " ", _OPEN_TO_ALL.sub("", title)).strip(" -–|,:") or title.strip()


@dataclass
class Offer:
    """One posting, or the same one an employer has open in several towns."""

    title: str
    company: str
    url: str
    posted: str                     # ISO date, "" when the board does not say
    language: str                   # "" when there is no text to tell from
    pay: tuple[int | None, int | None] | None    # euros a year, gross: from, to; None where the posting gives only the other
    training: bool                  # an apprenticeship or an internship
    towns: list[str] = field(default_factory=list)


def _pay(posting: dict[str, Any], least: float) -> tuple[int | None, int | None] | None:
    pay = posting.get("pay") or {}
    low, high = pay.get("annual_low_eur"), pay.get("annual_high_eur")
    most = high or low
    return (low and round(low), high and round(high)) if most and least <= most <= MOST_PAY else None


def offers(postings: Iterable[tuple[dict[str, Any], str]], country: str, least: float = 0) -> list[Offer]:
    """The different postings, newest first: one row for a title an employer has open in many towns.

    `least`: a pay under this is a part-time one, and written as a year's it would mislead. A trainee's is what it is."""
    found: dict[tuple[str, str], Offer] = {}
    for posting, language in sorted(postings, key=lambda p: (str(p[0].get("posted_at") or ""), str(p[0].get("id"))), reverse=True):
        url = str(posting.get("url") or "")
        if not re.match(r"https?://", url):
            continue
        title, company = readable_title(str(posting["title"])), str(posting.get("company") or "").strip()
        training = detect_seniority(title) == "intern"
        pay = _pay(posting, 0 if training else least)
        offer = found.setdefault((plain(company), plain(title)), Offer(
            title, company, url, str(posting.get("posted_at") or "")[:10], language, pay, training))
        offer.towns += [t for t in towns(str(posting.get("location") or ""), country) if t not in offer.towns]
        offer.language, offer.pay = offer.language or language, offer.pay or pay
    return list(found.values())


def arrange(listed: list[Offer]) -> list[Offer]:
    """Who is seen first: jobs before apprenticeships, what an Italian can read before the rest, employers in turn."""
    def tier(o: Offer) -> tuple[bool, bool]:
        return o.training, o.language not in READS

    out: list[Offer] = []
    for _, same in groupby(sorted(listed, key=tier), key=tier):    # sorted() keeps the newest first within each
        by_employer: dict[str, list[Offer]] = {}
        for o in same:
            by_employer.setdefault(o.company, []).append(o)
        out += [o for turn in zip_longest(*by_employer.values()) for o in turn if o]
    return out


@dataclass
class Page:
    """One job in one country."""

    job: dict[str, Any]             # its entry in feed/where.json
    country: str
    count: int                      # every posting, the same number docs/dove/ gives
    offers: list[Offer]             # the different ones, as `arrange` orders them
    languages: Counter[str]
    towns: Counter[str]
    employers: Counter[str]

    @property
    def cell(self) -> dict[str, Any]:
        return dict(self.job["in"][self.country])

    @property
    def path(self) -> str:
        return f"{self.job['it'][0]}/{path_of(self.country)}"

    @property
    def listed(self) -> bool:
        """Whether there is enough here for someone who arrives from a search engine."""
        return len(self.offers) >= LISTED and len(self.employers) >= EMPLOYERS


def name(country: str) -> str:
    return COUNTRIES[country].split(" ", 1)[1]


def path_of(country: str) -> str:
    return slug(name(country))


def pages(tally: Tally, jobs: list[dict[str, Any]], pay: dict[str, Any]) -> list[Page]:
    """Every page the night's postings can fill: `jobs` are where.json's, in the order `tally` counted them, and `pay`
    what relocation/pay_levels.json says."""
    out = []
    for i, job in enumerate(jobs):
        if job["it"][1] in NOT_LINKED:
            continue
        for country, postings in tally.postings[i].items():
            if country == HOME or country not in COUNTRIES:
                continue
            different = offers(postings, country, full_time(country, pay))
            if len(different) < FEWEST:
                continue
            out.append(Page(job, country, len(postings), arrange(different),
                            Counter(language for _, language in postings if language),
                            Counter(t for p, _ in postings for t in towns(str(p.get("location") or ""), country)),
                            Counter(str(p.get("company") or "").strip() for p, _ in postings)))
    return out


def needs_permit(country: str) -> bool:
    return country not in FREE
