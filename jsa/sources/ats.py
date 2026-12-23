"""Applicant Tracking System job boards.

These are the backbone of the pipeline. Greenhouse, Lever, Ashby,
SmartRecruiters, Recruitee, Workable, Personio and Teamtailor all publish the *same*
JSON or XML their own careers pages consume: no key, no login, no scraping, and a
contract they have every reason to keep stable. That is the opposite of
screen-scraping a job portal that actively defends itself.

Each provider function takes the company's board handle and returns Jobs.
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable

from ..models import Job
from ..pay import from_ashby, from_lever
from ..util import FetchError, decode_entities, html_to_text, http_json, http_get, log

PROVIDERS: dict[str, Callable[..., list[Job]]] = {}


def provider(name: str) -> Callable[[Callable[..., list[Job]]], Callable[..., list[Job]]]:
    def wrap(fn: Callable[..., list[Job]]) -> Callable[..., list[Job]]:
        PROVIDERS[name] = fn
        return fn
    return wrap


# --------------------------------------------------------------- helpers

_COUNTRY_HINTS: dict[str, str] = {}


def _add(code: str, *names: str) -> None:
    for name in names:
        _COUNTRY_HINTS[name] = code


# Europe, country by country: the country's own names plus the cities that
# actually appear in job postings. A posting that says only "Ljubljana" has to
# resolve, because the location gate cannot judge what it cannot place.
_add("AT", "austria", "österreich", "osterreich", "vienna", "wien", "graz", "linz", "salzburg", "innsbruck")
_add("BE", "belgium", "belgique", "belgië", "belgie", "brussels", "bruxelles", "brussel",
     "antwerp", "antwerpen", "anvers", "ghent", "gent", "leuven", "liege", "liège", "charleroi", "bruges")
_add("BG", "bulgaria", "sofia", "plovdiv", "varna", "burgas", "ruse")
_add("HR", "croatia", "hrvatska", "zagreb", "split", "rijeka", "osijek", "zadar")
_add("CY", "cyprus", "nicosia", "limassol", "larnaca", "paphos")
_add("CZ", "czech", "czechia", "cesko", "prague", "praha", "brno", "ostrava", "plzen", "olomouc")
_add("DK", "denmark", "danmark", "copenhagen", "kobenhavn", "københavn", "aarhus", "arhus",
     "odense", "aalborg", "billund")
_add("EE", "estonia", "eesti", "tallinn", "tartu", "parnu")
_add("FI", "finland", "suomi", "helsinki", "espoo", "tampere", "turku", "oulu", "vantaa")
_add("FR", "france", "paris", "lyon", "marseille", "toulouse", "bordeaux", "nantes", "lille",
     "nice", "strasbourg", "montpellier", "rennes", "grenoble", "sophia antipolis", "cergy",
     "boulogne billancourt", "neuilly", "massy", "montreuil", "creteil", "la defense")
_add("DE", "germany", "deutschland", "berlin", "munich", "münchen", "munchen", "hamburg",
     "frankfurt", "cologne", "köln", "koln", "stuttgart", "dusseldorf", "düsseldorf", "leipzig",
     "dresden", "hannover", "nuremberg", "nürnberg", "nurnberg", "essen", "dortmund", "bremen",
     "karlsruhe", "mannheim", "bonn", "münster", "munster", "heidelberg", "wolfsburg")
_add("GR", "greece", "hellas", "athens", "athina", "thessaloniki", "patras", "heraklion")
_add("HU", "hungary", "magyarorszag", "magyarország", "budapest", "debrecen", "szeged", "gyor")
_add("IE", "ireland", "eire", "éire", "dublin", "cork", "galway", "limerick", "shannon")
_add("IT", "italy", "italia", "rome", "roma", "milan", "milano", "turin", "torino", "naples",
     "napoli", "bologna", "florence", "firenze", "venice", "venezia", "verona", "genoa", "genova",
     "palermo", "bari", "catania", "padova", "padua", "trieste", "brescia", "modena", "parma",
     "perugia", "gorizia", "bergamo", "vicenza", "cagliari", "como", "varese", "arezzo", "messina",
     "matera", "alessandria", "rieti")
_add("LV", "latvia", "latvija", "riga", "rīga", "daugavpils")
_add("LT", "lithuania", "lietuva", "vilnius", "kaunas", "klaipeda")
_add("LU", "luxembourg", "luxemburg", "letzebuerg")
_add("MT", "malta", "valletta", "sliema", "birkirkara", "gzira", "st julian's", "mdina", "msida")
_add("NL", "netherlands", "nederland", "holland", "amsterdam", "rotterdam", "utrecht",
     "eindhoven", "the hague", "den haag", "hague", "groningen", "tilburg", "almere",
     "breda", "nijmegen", "haarlem", "arnhem", "amstelveen", "hoofddorp", "delft")
_add("PL", "poland", "polska", "warsaw", "warszawa", "krakow", "kraków", "cracow", "wroclaw",
     "wrocław", "gdansk", "gdańsk", "poznan", "poznań", "katowice", "lodz", "łódź", "lublin",
     "szczecin", "bydgoszcz", "gdynia", "rzeszow", "bialystok", "torun", "gliwice", "sopot")
_add("PT", "portugal", "lisbon", "lisboa", "porto", "oporto", "braga", "coimbra", "faro", "aveiro")
_add("RO", "romania", "bucharest", "bucuresti", "bucurești", "cluj", "timisoara", "timișoara",
     "iasi", "iași", "brasov", "brașov", "constanta", "sibiu")
_add("SK", "slovakia", "slovensko", "bratislava", "kosice", "košice", "zilina")
_add("SI", "slovenia", "slovenija", "ljubljana", "maribor", "celje")
_add("ES", "spain", "españa", "espana", "madrid", "barcelona", "valencia", "seville", "sevilla",
     "bilbao", "malaga", "málaga", "zaragoza", "murcia", "palma", "alicante", "granada",
     "valladolid", "vigo", "san sebastian", "pozuelo", "las rozas", "a coruna", "la coruna")
_add("SE", "sweden", "sverige", "stockholm", "gothenburg", "goteborg", "göteborg", "malmo",
     "malmö", "uppsala", "lund", "linkoping", "vasteras", "solna", "sundbyberg")

# EFTA and the rest of the continent.
_add("CH", "switzerland", "schweiz", "suisse", "svizzera", "zurich", "zürich", "geneva", "geneve",
     "genève", "basel", "bern", "berne", "lausanne", "lugano", "zug", "winterthur", "st gallen")
_add("NO", "norway", "norge", "oslo", "bergen", "trondheim", "stavanger", "tromso")
_add("IS", "iceland", "island", "reykjavik", "reykjavík")
_add("LI", "liechtenstein", "vaduz", "schaan")
_add("GB", "united kingdom", "uk", "great britain", "england", "scotland", "wales",
     "northern ireland", "london", "manchester", "birmingham", "edinburgh", "glasgow", "bristol",
     "leeds", "liverpool", "sheffield", "cambridge", "oxford", "reading", "belfast", "cardiff",
     "newcastle", "nottingham", "brighton", "milton keynes", "derby", "colchester", "st albans")
_add("RS", "serbia", "srbija", "belgrade", "beograd", "novi sad", "nis")
_add("AL", "albania", "shqiperia", "tirana", "tirane", "durres", "vlore", "shkoder", "elbasan")
_add("BA", "bosnia", "herzegovina", "sarajevo", "banja luka", "mostar")
_add("ME", "montenegro", "crna gora", "podgorica", "budva", "niksic", "kotor", "tivat", "herceg novi")
_add("MK", "north macedonia", "macedonia", "skopje", "bitola")
_add("XK", "kosovo", "pristina", "prishtina")
_add("MD", "moldova", "chisinau", "chișinău", "balti", "tiraspol")
_add("UA", "ukraine", "kyiv", "kiev", "lviv", "odesa", "odessa", "kharkiv")
_add("AD", "andorra")
_add("MC", "monaco")
_add("SM", "san marino")

# Outside Europe: enough to place a posting so the location gate can reject it.
_add("US", "united states", "usa", "u.s.", "us", "new york", "chicago", "san francisco", "seattle",
     "boston", "austin", "denver", "atlanta", "los angeles", "miami", "washington", "dallas",
     "houston", "philadelphia", "phoenix", "san diego", "framingham", "mountain view",
     "palo alto", "menlo park", "redwood city", "sunnyvale", "cupertino", "santa clara", "san jose",
     "san mateo", "la jolla", "raleigh", "pittsburgh", "detroit", "minneapolis", "salt lake city",
     # Cities in states whose abbreviation is also a European country code:
     # "Wilmington, DE" is Delaware, not Germany.
     "wilmington", "dover", "newark", "huntsville", "montgomery", "indianapolis",
     "fort wayne", "baltimore", "bethesda", "rockville", "bozeman", "missoula")
_add("CA", "canada", "toronto", "vancouver", "montreal", "ottawa", "calgary")
_add("MX", "mexico", "mexico city", "guadalajara")
_add("BR", "brazil", "brasil", "sao paulo", "são paulo", "rio de janeiro", "belo horizonte")
_add("AR", "argentina", "buenos aires", "cordoba")
_add("CL", "chile", "santiago")
_add("CO", "colombia", "bogota", "bogotá", "medellin")
_add("PE", "peru", "lima")
_add("UY", "uruguay", "montevideo")
_add("IN", "india", "bangalore", "bengaluru", "hyderabad", "mumbai", "pune", "gurgaon",
     "gurugram", "chennai", "delhi", "noida")
_add("SG", "singapore")
_add("JP", "japan", "tokyo", "osaka", "kyoto")
_add("CN", "china", "shanghai", "beijing", "shenzhen", "guangzhou")
_add("HK", "hong kong")
_add("TW", "taiwan", "taipei")
_add("KR", "south korea", "seoul")
_add("AU", "australia", "sydney", "melbourne", "brisbane", "perth", "adelaide")
_add("NZ", "new zealand", "auckland", "wellington")
_add("ZA", "south africa", "johannesburg", "cape town", "durban")
_add("NG", "nigeria", "lagos", "abuja")
_add("KE", "kenya", "nairobi")
_add("EG", "egypt", "cairo", "maadi", "giza")
_add("MA", "morocco", "casablanca", "rabat")
_add("AE", "united arab emirates", "dubai", "abu dhabi")
_add("SA", "saudi", "riyadh", "jeddah")
_add("QA", "qatar", "doha")
_add("IL", "israel", "tel aviv", "jerusalem")
_add("TR", "turkey", "türkiye", "turkiye", "istanbul", "ankara", "izmir")
_add("GE", "georgia", "tbilisi")
_add("AM", "armenia", "yerevan")
_add("AZ", "azerbaijan", "baku")
_add("KZ", "kazakhstan", "almaty", "astana", "nur sultan")
_add("UZ", "uzbekistan", "tashkent")
_add("PK", "pakistan", "karachi", "lahore", "islamabad")
_add("BD", "bangladesh", "dhaka")
_add("LK", "sri lanka", "colombo")
_add("PH", "philippines", "manila", "makati", "cebu")
_add("ID", "indonesia", "jakarta")
_add("VN", "vietnam", "hanoi", "ho chi minh")
_add("TH", "thailand", "bangkok")
_add("MY", "malaysia", "kuala lumpur", "bangsar", "penang")

# The countries the product treats as Europe: the wizard's default targets.
EUROPE = frozenset("""AD AL AT BA BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LI LT LU LV
MC MD ME MK MT NL NO PL PT RO RS SE SI SK SM XK""".split())

# A remote role placed in a region rather than a country ("Home Based -
# Americas", "Remote, APAC") still says where the employer hires.
_REGION_OUTSIDE = re.compile(
    r"\b(americas|north america|latin america|latam|apac|apj|apjc|asia pacific|anz|oceania)\b")
_REGION_EUROPE = re.compile(r"\b(emea|europe|european|eu|cet|worldwide|anywhere|global)\b")


def outside_europe_region(location: str) -> str:
    """The non-European region a location names, when it names no European one; else ""."""
    folded = _fold(location)
    match = _REGION_OUTSIDE.search(folded)
    return "" if not match or _REGION_EUROPE.search(folded) else match.group(1)


# ATS location strings often end in an ISO country code ("Remote, US",
# "London, gb"). Only codes the table already knows are accepted, so an
# Italian province abbreviation is not mistaken for a country.
_ISO_CODES = set(_COUNTRY_HINTS.values())
_ISO_SUFFIX = re.compile(r",\s*([A-Za-z]{2})\s*$")
# US state abbreviations, written in capitals after a comma ("Austin, TX").
# Several are also country codes (AL Albania, DE Germany, IN India, MT Malta,
# ME Montenegro, MD Moldova), so a suffix alone cannot be trusted either way.
_US_STATES = set("""AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS
MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY""".split())


# Letters NFKD will not take apart, because they are letters in their own right
# rather than a base plus a mark. Without these, "Łódź" folds to "odz".
_LETTERS = str.maketrans({
    "ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d",
    "þ": "th", "Þ": "th", "ß": "ss", "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe",
    "ı": "i", "İ": "i",
})


def _fold(value: str) -> str:
    """Lowercase, accents removed, punctuation reduced to single spaces."""
    text = (value or "").translate(_LETTERS)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# Hints are folded once and matched on word boundaries, longest first.
# Substring matching put "Limassol" in Peru, because "lima" is inside it.
_FOLDED_HINTS = {_fold(name): code for name, code in _COUNTRY_HINTS.items()}
_HINT_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(
        re.escape(h) for h in sorted(_FOLDED_HINTS, key=len, reverse=True) if h
    ) + r")(?![a-z0-9])"
)


# "Island" is German for Iceland, but after another word it is an island:
# "Long Island, New York", "Little Island, Cork".
_SOME_ISLAND = re.compile(r"(?i)(?<=\w )island\b")
# States whose code is also a small country's. That country's towns are in the
# hints, so a town they do not know is the American one: "Mobile, AL".
_STATE_FIRST = {"AL", "MD", "ME", "MT"}


# Italian towns are often written with their province, and some provinces share a
# state's letters: "Milano, MI" is not Michigan.
_ITALIAN_PROVINCE = {
    "milano": "MI", "milan": "MI", "palermo": "PA", "catania": "CT", "cagliari": "CA", "como": "CO",
    "varese": "VA", "arezzo": "AR", "messina": "ME", "matera": "MT", "alessandria": "AL", "rieti": "RI",
}
# How a single place says it is not in Europe, whatever its town is called: "Cambridge, MA, USA",
# "Porto Alegre, Brazil", "Lake Zurich, Illinois". Not Georgia, which is a state and a country,
# nor Singapore, which is also an office in a list of offices.
_OUTSIDE_ENDINGS = {
    "united states": "US", "united states of america": "US", "usa": "US", "canada": "CA", "brazil": "BR", "brasil": "BR",
    "mexico": "MX", "argentina": "AR", "australia": "AU", "new zealand": "NZ", "india": "IN", "south africa": "ZA",
    "ontario": "CA", "british columbia": "CA", "alberta": "CA", "nova scotia": "CA", "new south wales": "AU",
    **dict.fromkeys("""alabama|arizona|arkansas|california|colorado|connecticut|delaware|florida|idaho|illinois|indiana|
iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|
nevada|new hampshire|new jersey|new mexico|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|
south carolina|south dakota|tennessee|texas|utah|vermont|virginia|west virginia|wisconsin|wyoming""".replace("\n", "")
                    .split("|"), "US"),
}
# "Cambridge, MA - Hybrid", "Dublin, OH (Virtual)": the state, then how the job is done.
_STATE_THEN_NOTE = re.compile(r",\s*([A-Z]{2})\s*(?:-\s|\().*$")


def _outside_ending(location: str) -> str:
    """The country outside Europe a single place ends with; "" for a list of places or any other ending."""
    if ";" in location or "," not in location:
        return ""
    parts = [_fold(part) for part in location.split(",")]
    code = _OUTSIDE_ENDINGS.get(parts[-1], "")
    # "Paris, London, Canada" names two offices before the last: a list, not an address.
    elsewhere = [part for part in parts[:-1] if part != "georgia" and _FOLDED_HINTS.get(part, code) != code]
    return code if len(elsewhere) < 2 else ""


def guess_country(location: str) -> str:
    """Best-effort ISO country code for a free-text location."""
    location = _SOME_ISLAND.sub("", location or "")
    outside = _outside_ending(location)
    if outside:
        return outside
    location = _STATE_THEN_NOTE.sub(lambda m: f", {m[1]}" if m[1] in _US_STATES else m[0], location)
    match = _HINT_RE.search(_fold(location))
    suffix = _ISO_SUFFIX.search(location)
    state = suffix.group(1) if suffix and suffix.group(1).isupper() else ""
    if match:
        country = _FOLDED_HINTS[match.group(1)]
        # "Birmingham, AL" and "Paris, TX": a European city name followed by
        # a different US state is the American town of the same name.
        own_province = state and _ITALIAN_PROVINCE.get(match.group(1)) == state
        if state in _US_STATES and state != country and country != "US" and not own_province:
            return "US"
        return country
    if state in _STATE_FIRST:
        return "US"
    if suffix and suffix.group(1).upper() in _ISO_CODES:
        return suffix.group(1).upper()
    return ""


def guess_remote(*fields: Any) -> str:
    blob = " ".join(str(f) for f in fields if f).lower()
    if re.search(r"\bhybrid\b|ibrido|hybryd", blob):
        return "hybrid"
    if re.search(r"\b(fully )?remote\b|work from home|smart working|telelavoro", blob):
        return "remote"
    if re.search(r"\bon[- ]?site\b|in[- ]office", blob):
        return "onsite"
    return "unknown"


def _pay(stated: dict[str, Any] | None) -> dict[str, Any]:
    """The board's own salary field, kept in `raw` so `pay.extract_pay` prefers it to the text."""
    return {"pay": stated} if stated else {}


def _mk(source: str, company: str, **kw: Any) -> Job:
    location = kw.pop("location", "") or ""
    return Job(
        source=source,
        company=company,
        location=location,
        title=decode_entities(kw.pop("title", "") or ""),
        country=kw.pop("country", "") or guess_country(location),
        remote=kw.pop("remote", "") or guess_remote(location, kw.get("title"), kw.get("description")),
        **kw,
    )


# ------------------------------------------------------------- providers

@provider("greenhouse")
def greenhouse(handle: str, company: str = "", **opts: Any) -> list[Job]:
    data = http_json(
        f"https://boards-api.greenhouse.io/v1/boards/{handle}/jobs?content=true", **opts
    )
    return parse_greenhouse(data, company or handle)


def parse_greenhouse(data: Any, company: str) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        jobs.append(_mk(
            "greenhouse", company,
            source_id=str(j.get("id", "")),
            title=j.get("title", ""),
            url=j.get("absolute_url", ""),
            location=(j.get("location") or {}).get("name", ""),
            description=html_to_text(j.get("content", "")),
            posted_at=(j.get("updated_at") or j.get("first_published") or "")[:19],
            raw={"departments": [d.get("name") for d in j.get("departments", [])]},
        ))
    return jobs


@provider("lever")
def lever(handle: str, company: str = "", **opts: Any) -> list[Job]:
    """A Lever board. Lever keeps European customers on a separate host: ``seb@eu``."""
    name, _, region = handle.partition("@")
    host = "api.eu.lever.co" if region == "eu" else "api.lever.co"
    data = http_json(f"https://{host}/v0/postings/{name}?mode=json", **opts)
    return parse_lever(data, company or handle)


def _day_of(stamp: Any) -> str:
    """The day of a Lever timestamp, which counts milliseconds since 1970."""
    try:
        return datetime.fromtimestamp(stamp / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def parse_lever(data: Any, company: str) -> list[Job]:
    jobs = []
    for j in data if isinstance(data, list) else []:
        cats = j.get("categories") or {}
        body = j.get("descriptionPlain") or html_to_text(j.get("description", ""))
        extra = "\n".join(
            f"{s.get('text', '')}\n{html_to_text(s.get('content', ''))}" for s in j.get("lists", [])
        )
        jobs.append(_mk(
            "lever", company,
            source_id=str(j.get("id", "")),
            title=j.get("text", ""),
            url=j.get("hostedUrl", "") or j.get("applyUrl", ""),
            location=cats.get("location", ""),
            description=(body + "\n" + extra).strip(),
            posted_at=_day_of(j.get("createdAt")),
            raw={"team": cats.get("team"), "commitment": cats.get("commitment"),
                 **_pay(from_lever(j.get("salaryRange")))},
        ))
    return jobs


@provider("ashby")
def ashby(handle: str, company: str = "", **opts: Any) -> list[Job]:
    data = http_json(
        f"https://api.ashbyhq.com/posting-api/job-board/{handle}?includeCompensation=true", **opts
    )
    return parse_ashby(data, company or handle)


def parse_ashby(data: Any, company: str) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        jobs.append(_mk(
            "ashby", company,
            source_id=str(j.get("id", "")),
            title=j.get("title", ""),
            url=j.get("jobUrl", ""),
            location=j.get("location", ""),
            remote="remote" if j.get("isRemote") else "",
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            posted_at=str(j.get("publishedAt", ""))[:10],
            raw={"team": j.get("team"), "employmentType": j.get("employmentType"),
                 **_pay(from_ashby(j.get("compensation")))},
        ))
    return jobs


@provider("smartrecruiters")
def smartrecruiters(handle: str, company: str = "", *, details: bool = False, **opts: Any) -> list[Job]:
    """SmartRecruiters lists postings without descriptions.

    Fetching every description here would mean one request per posting — for a
    large employer that is hundreds of calls to learn that most roles are in
    warehousing. The list is cheap, so it is fetched in full and the bodies are
    filled in later by `jsa enrich`, only for postings worth reading.
    """
    base = f"https://api.smartrecruiters.com/v1/companies/{handle}/postings"
    jobs: list[Job] = []
    offset = 0
    # A hard stop, in case a board reports a total it never reaches: paging
    # forever against someone else's API is the rudest possible bug.
    for _ in range(60):
        data = http_json(f"{base}?limit=100&offset={offset}", **opts)
        page = data.get("content", [])
        for j in page:
            loc = j.get("location") or {}
            location = ", ".join(x for x in [loc.get("city"), loc.get("country")] if x)
            description = smartrecruiters_detail(handle, str(j.get("id")), **opts) if details else ""
            jobs.append(_mk(
                "smartrecruiters", company or handle,
                source_id=str(j.get("id", "")),
                title=j.get("name", ""),
                url=f"https://jobs.smartrecruiters.com/{handle}/{j.get('id')}",
                location=location,
                country=_iso2(loc.get("countryCode") or loc.get("country")),
                description=description,
                posted_at=str(j.get("releasedDate", ""))[:10],
                raw={"department": (j.get("department") or {}).get("label"), "handle": handle},
            ))
        offset += len(page)
        if len(page) < 100 or offset >= data.get("totalFound", 0):
            break
    return jobs


def _iso2(code: Any) -> str:
    """The board's own two-letter country code, or "" when it is anything else."""
    code = str(code or "").strip().upper()
    return {"UK": "GB"}.get(code, code) if re.fullmatch(r"[A-Z]{2}", code) else ""


SMARTRECRUITERS_SECTIONS = ("companyDescription", "jobDescription", "qualifications", "additionalInformation")


def smartrecruiters_detail(handle: str, posting_id: str, *,
                           sections_wanted: tuple[str, ...] = SMARTRECRUITERS_SECTIONS, **opts: Any) -> str:
    """Full posting body for one SmartRecruiters role."""
    detail = http_json(
        f"https://api.smartrecruiters.com/v1/companies/{handle}/postings/{posting_id}", **opts
    )
    sections = (detail.get("jobAd") or {}).get("sections") or {}
    return "\n\n".join(
        html_to_text((sections.get(key) or {}).get("text", ""))
        for key in sections_wanted
    ).strip()


@provider("recruitee")
def recruitee(handle: str, company: str = "", **opts: Any) -> list[Job]:
    data = http_json(f"https://{handle}.recruitee.com/api/offers/", **opts)
    return parse_recruitee(data, company or handle)


def parse_recruitee(data: Any, company: str) -> list[Job]:
    jobs = []
    for j in data.get("offers", []):
        location = ", ".join(x for x in [j.get("city"), j.get("country")] if x)
        jobs.append(_mk(
            "recruitee", company,
            source_id=str(j.get("id", "")),
            title=j.get("title", ""),
            url=j.get("careers_url") or j.get("careers_apply_url", ""),
            location=location,
            country=(j.get("country_code") or "").upper(),
            description=html_to_text((j.get("description") or "") + (j.get("requirements") or "")),
            posted_at=str(j.get("published_at", ""))[:10],
            raw={"department": j.get("department")},
        ))
    return jobs


@provider("workable")
def workable(handle: str, company: str = "", **opts: Any) -> list[Job]:
    data = http_json(
        f"https://apply.workable.com/api/v1/widget/accounts/{handle}?details=true", **opts
    )
    return parse_workable(data, company or handle)


def parse_workable(data: Any, company: str) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        # The public widget puts the place on the posting itself, with the ISO
        # code under "locations"; older payloads nest both under "location".
        loc = j.get("location") or j
        location = ", ".join(str(x) for x in [loc.get("city"), loc.get("country")] if x)
        places = [p for p in j.get("locations") or [] if isinstance(p, dict)]
        jobs.append(_mk(
            "workable", data.get("name") or company,
            source_id=str(j.get("shortcode") or j.get("id") or ""),
            title=j.get("title", ""),
            url=j.get("url") or j.get("application_url") or j.get("shortlink", ""),
            location=location,
            country=str(places[0].get("countryCode") or "").upper() if places else "",
            remote="remote" if j.get("telecommuting") else "",
            description=html_to_text(
                (j.get("description") or "") + (j.get("requirements") or "")
            ),
            posted_at=str(j.get("published_on", ""))[:10],
            raw={"department": j.get("department")},
        ))
    return jobs


@provider("personio")
def personio(handle: str, company: str = "", *, domain: str = "jobs.personio.de", **opts: Any) -> list[Job]:
    body = http_get(f"https://{handle}.{domain}/xml", **opts)
    return parse_personio(body, company or handle, handle=handle, domain=domain)


def parse_personio(body: str, company: str, *, handle: str = "", domain: str = "jobs.personio.de") -> list[Job]:
    try:
        # Standard-library expat resolves no external entities and caps entity
        # expansion (billion laughs), which is what defusedxml exists to add.
        root = ET.fromstring(body)  # noqa: S314
    except ET.ParseError as exc:
        raise FetchError(f"personio/{handle}: malformed XML ({exc})") from exc
    jobs = []
    for pos in root.iter("position"):
        def get(tag: str, pos: ET.Element = pos) -> str:
            return (pos.findtext(tag) or "").strip()

        parts = []
        for desc in pos.iter("jobDescription"):
            parts.append(
                f"{(desc.findtext('name') or '').strip()}\n"
                f"{html_to_text(desc.findtext('value') or '')}"
            )
        office = get("office")
        jobs.append(_mk(
            "personio", company,
            source_id=get("id"),
            title=get("name"),
            url=f"https://{handle}.{domain}/job/{get('id')}",
            location=office,
            description="\n\n".join(parts).strip(),
            posted_at=get("createdAt")[:10],
            raw={"department": get("department"), "schedule": get("schedule")},
        ))
    return jobs


TEAMTAILOR_PAGE = 100       # what the feed returns when no size is asked for
TEAMTAILOR_MAX_PAGES = 20   # 2,000 postings: a stop, not a target
_TT = "{https://teamtailor.com/locations}"
_TT_REMOTE = {"fully": "remote", "hybrid": "hybrid"}


@provider("teamtailor")
def teamtailor(handle: str, company: str = "", **opts: Any) -> list[Job]:
    """The RSS feed Teamtailor documents for every careers site: /jobs.rss, paged by offset."""
    jobs: list[Job] = []
    seen: set[str] = set()
    for page in range(TEAMTAILOR_MAX_PAGES):
        body = http_get(
            f"https://{handle}.teamtailor.com/jobs.rss?per_page={TEAMTAILOR_PAGE}"
            f"&offset={page * TEAMTAILOR_PAGE}", **opts)
        found = parse_teamtailor(body, company or handle, handle=handle)
        fresh = [j for j in found if j.source_id not in seen]
        seen.update(j.source_id for j in fresh)
        jobs += fresh
        # A site that ignored the offset would answer the same page for ever.
        if len(found) < TEAMTAILOR_PAGE or not fresh:
            break
    return jobs


def parse_teamtailor(body: str, company: str, *, handle: str = "") -> list[Job]:
    try:
        root = ET.fromstring(body)  # noqa: S314 - see parse_personio
    except ET.ParseError as exc:
        raise FetchError(f"teamtailor/{handle}: malformed XML ({exc})") from exc
    if root.tag != "rss":
        raise FetchError(f"teamtailor/{handle}: not an RSS feed")
    jobs = []
    for item in root.iter("item"):
        def get(tag: str, item: ET.Element = item) -> str:
            return (item.findtext(tag) or "").strip()

        places = []
        for loc in item.iter(f"{_TT}location"):
            city = (loc.findtext(f"{_TT}city") or loc.findtext(f"{_TT}name") or "").strip()
            country = (loc.findtext(f"{_TT}country") or "").strip()
            text = ", ".join(x for x in [city, country] if x)
            places.append((text, guess_country(country) or guess_country(text)))
        # A role open in several offices is filed under its first European one.
        location, code = next((p for p in places if p[1] in _EUROPE_CODES), places[0] if places else ("", ""))
        try:
            posted = parsedate_to_datetime(get("pubDate")).date().isoformat()
        except ValueError:
            posted = ""
        jobs.append(_mk(
            "teamtailor", company,
            source_id=get("guid") or get("link"),
            title=get("title"),
            url=get("link"),
            location=location,
            country=code,
            remote=_TT_REMOTE.get(get("remoteStatus"), ""),
            description=html_to_text(get("description")),
            posted_at=posted,
            raw={"department": get(f"{_TT}department")},
        ))
    return jobs


# ------------------------------------------------------------- Workday
#
# Workday publishes no job-board API. Each employer's careers page reads its
# postings from a JSON endpoint on myworkdayjobs.com, and that is what is read
# here: the same public postings anyone sees on the site, nothing behind a
# login. Politely, because it is undocumented: one request at a time, a pause
# between pages, only European countries, and a cap per employer. Bodies are
# fetched later, one by one, only for postings worth reading (`jsa enrich`).

WORKDAY_PAGE = 20          # the most the endpoint returns per request
WORKDAY_MAX_JOBS = 2000    # per employer per run; countries go in ISO order, so a low cap loses IT, PL, SE...
WORKDAY_PAUSE = 0.4        # seconds between requests
WORKDAY_WAITS = (15, 45)   # seconds to wait when it answers 429, then the board fails
_WORKDAY_TURNS = threading.BoundedSemaphore(3)  # employers read at once: all tenants share one platform
WORKDAY_MIN_READ = 0.8     # below this share of a country's postings, the read failed
_POSTED = re.compile(r"posted\s+(today|yesterday|(\d+)\+?\s+days?\s+ago)", re.I)
_EUROPE_CODES = set("""AD AL AT BA BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LI LT LU LV
MC MD ME MK MT NL NO PL PT RO RS SE SI SK SM XK""".split())


def _workday_parts(handle: str) -> tuple[str, str, str]:
    """"tenant/wd3/Site" -> (tenant, "wd3", "Site"); a trailing "@NO" is dropped."""
    parts = handle.partition("@")[0].strip("/").split("/")
    if len(parts) != 3 or not all(parts):
        raise FetchError(f"workday handle must be tenant/wdN/site, got {handle!r}")
    return parts[0], parts[1], parts[2]


def _workday_base(handle: str) -> tuple[str, str]:
    tenant, wd, site = _workday_parts(handle)
    host = f"https://{tenant}.{wd}.myworkdayjobs.com"
    return f"{host}/wday/cxs/{tenant}/{site}", f"{host}/{site}"


def _country_facet(facets: list[dict[str, Any]]) -> tuple[str, dict[str, list[str]]] | None:
    """The facet that lists countries, as (parameter, {ISO code: [facet ids]}).

    Employers name it differently (locationCountry, locationHierarchy1, nested
    under locationMainGroup...), so it is recognised by its values: the facet
    whose entries are mostly places that resolve to a country.
    """
    best: tuple[float, str, dict[str, list[str]]] | None = None

    def walk(items: list[dict[str, Any]]) -> None:
        nonlocal best
        for facet in items:
            values = [v for v in facet.get("values", []) if isinstance(v, dict)]
            leaves = [v for v in values if "id" in v and "descriptor" in v]
            # One value is enough when the facet says it is the country: a national employer.
            if len(leaves) >= 2 or leaves and "country" in facet.get("facetParameter", "").lower():
                mapped: dict[str, list[str]] = {}
                for v in leaves:
                    code = guess_country(v["descriptor"])
                    if code:
                        mapped.setdefault(code, []).append(v["id"])
                share = sum(len(ids) for ids in mapped.values()) / len(leaves)
                # A country list beats a city list: fewer ids per country.
                name = facet.get("facetParameter", "")
                rank = share + (0.5 if "country" in name.lower() or name.endswith("Hierarchy1") else 0)
                if share >= 0.6 and (best is None or rank > best[0]):
                    best = (rank, name, mapped)
            walk([v for v in values if "values" in v])

    walk(facets)
    return (best[1], best[2]) if best else None


def _posted(text: str) -> str:
    match = _POSTED.search(text or "")
    if not match:
        return ""
    days = 0 if match.group(1).lower() == "today" else 1 if match.group(1).lower() == "yesterday" \
        else int(match.group(2))
    return (date.today() - timedelta(days=days)).isoformat()


def parse_workday(data: Any, company: str, *, handle: str, country: str = "") -> list[Job]:
    _api, public = _workday_base(handle)
    jobs = []
    for j in data.get("jobPostings", []):
        path = j.get("externalPath") or ""
        if not path:
            continue
        bullets = j.get("bulletFields") or []
        location = j.get("locationsText") or (bullets[1] if len(bullets) > 1 else "")
        if re.match(r"\d+\s+locations?$", location.strip(), re.I):
            location = ""  # "3 Locations": the country facet is the better answer
        jobs.append(_mk(
            "workday", company,
            source_id=path,
            title=j.get("title", ""),
            url=public + path,
            location=location,
            country=country or guess_country(location),
            description="",
            posted_at=_posted(j.get("postedOn", "")),
            raw={"handle": handle, "path": path, "req": bullets[0] if bullets else ""},
        ))
    return jobs


def _workday_ask(url: str, body: dict[str, Any], **opts: Any) -> Any:
    """One page. "Too many requests" means wait, not try again at once."""
    for wait in WORKDAY_WAITS:
        try:
            return http_json(url, body=body, **{**opts, "retries": 1})
        except FetchError as exc:
            if exc.status != 429:
                break
        time.sleep(wait)
    return http_json(url, body=body, **opts)


@provider("workday")
def workday(handle: str, company: str = "", **opts: Any) -> list[Job]:
    with _WORKDAY_TURNS:
        return _read_workday(handle, company, **opts)


def _read_workday(handle: str, company: str, **opts: Any) -> list[Job]:
    api, _public = _workday_base(handle)
    company = company or _workday_parts(handle)[0]
    query = {"appliedFacets": {}, "limit": WORKDAY_PAGE, "offset": 0, "searchText": ""}
    first = _workday_ask(api + "/jobs", query, **opts)
    found = _country_facet(first.get("facets") or [])
    national = handle.partition("@")[2].upper()
    if national in _EUROPE_CODES:
        # "tenant/wdN/site@NO": a national employer whose board names only towns or shops.
        found = "", {national: []}
    if not found:
        # No way to ask for Europe only: read what the first page offers and stop.
        return [j for j in parse_workday(first, company, handle=handle) if j.country in _EUROPE_CODES]
    param, by_country = found
    jobs: list[Job] = []
    for code in sorted(c for c in by_country if c in _EUROPE_CODES):
        offset, total, read, retried = 0, 0, 0, False
        while len(jobs) < WORKDAY_MAX_JOBS:
            time.sleep(WORKDAY_PAUSE)
            applied = {param: by_country[code]} if param else {}
            page = _workday_ask(api + "/jobs", {**query, "appliedFacets": applied, "offset": offset}, **opts)
            # Only the first page carries the total; later pages say 0.
            total = total or page.get("total") or 0
            # Postings listed, not postings parsed: one without a link is skipped,
            # and must not make a full page look like the last one.
            listed = len(page.get("jobPostings") or [])
            if not listed and offset < total and not retried:
                retried = True
                continue
            jobs.extend(parse_workday(page, company, handle=handle, country=code))
            read += listed
            offset += WORKDAY_PAGE
            if not listed or (offset >= total if total else listed < WORKDAY_PAGE):
                break
        if len(jobs) < WORKDAY_MAX_JOBS and read < total * WORKDAY_MIN_READ:
            # A board read by half is an error, not a shorter board.
            raise FetchError(f"workday/{handle}: {read} of {total} postings read in {code}")
    return jobs[:WORKDAY_MAX_JOBS]


def workday_detail(handle: str, path: str, **opts: Any) -> str:
    """Full posting body for one Workday role."""
    api, _public = _workday_base(handle)
    detail = http_json(api + path, **opts)
    return html_to_text((detail.get("jobPostingInfo") or {}).get("jobDescription", ""))


# ------------------------------------------------------------------ API

def fetch_company(entry: dict[str, Any], **opts: Any) -> list[Job]:
    """Fetch one watchlist entry: {"company", "provider", "handle"}."""
    fn = PROVIDERS.get(entry["provider"])
    if fn is None:
        raise FetchError(f"unknown ATS provider: {entry['provider']}")
    return fn(entry["handle"], entry.get("company", ""), **opts)


def probe(handle: str, providers: list[str] | None = None, **opts: Any) -> list[tuple[str, int]]:
    """Try a handle against every provider; return (provider, job_count) hits.

    This is how the watchlist gets built without guessing: give it a plausible
    slug and it reports which board actually answers. Providers are tried
    concurrently because most of them will simply 404.
    """
    from concurrent.futures import ThreadPoolExecutor

    # Workday handles name a tenant, a server and a site: nothing a slug can guess.
    names = providers or [p for p in PROVIDERS if p != "workday"]

    def attempt(name: str) -> tuple[str, int] | None:
        try:
            found = PROVIDERS[name](handle, retries=1, timeout=12, **opts)
        except Exception as exc:  # noqa: BLE001 - probing is best-effort by design
            log.debug("probe %s/%s: %s", name, handle, exc)
            return None
        return (name, len(found)) if found else None

    with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
        results = list(pool.map(attempt, names))
    return [r for r in results if r]
