"""Which town a posting is in, and where two people would both find work.

Boards write a place as they please: "München, de", "Germany - Osnabrueck", "LS Berlin, Berlin, Germany", "NL - Geleen".
`Towns.find` reads it against Europe's towns (data/towns.json.gz, made by tools/build_towns.py from GeoNames and Natural
Earth), under the names the languages around it give them. What names no town, "Remote - UK" or "Germany", gives none:
a posting is never put somewhere by guess.

`together` takes the postings that fit each of two people and says, country by country, which towns have work for both.
Two people can live in one town and work in two, so a town takes in the ones around it, `AROUND_KM` as the crow flies.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOWNS_FILE = Path(__file__).resolve().parent / "data" / "towns.json.gz"
AROUND_KM = 30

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
A_COUNTRY = frozenset(" ".join(ALSO_WRITTEN.values()).split()) | {"luxemburg", "italy", "israel", "usa", "united-states", "turkey", "ukraine"}
_COUNTRY_FIRST = re.compile(rf"^(?:{'|'.join(sorted(A_COUNTRY, key=len, reverse=True))})-(?=.)")
# Regions and departments that open with a town's name: "Brandenburg" is the one around Berlin before it is the town.
A_REGION = frozenset("""baden-wurttemberg baden-wuerttemberg brandenburg provence normandie bretagne sachsen-anhalt schleswig-holstein
    mecklenburg-vorpommern rheinland-pfalz nordrhein-westfalen north-rhine-westphalia ain aisne allier ardeche ardennes ariege aube aude
    aveyron calvados cantal charente cher correze creuse dordogne doubs drome essonne eure finistere gard gers gironde herault indre isere
    jura landes loire loiret lozere manche marne mayenne meuse morbihan moselle nievre nord oise orne rhone sarthe savoie somme tarn var
    vaucluse vendee vienne vosges yonne yvelines""".split())
OF_A_TOWN = re.compile(r"\s+(?:offices?|hq|store|outlet|city|area)$", re.I)
_LETTERS = str.maketrans({"ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "ß": "ss", "æ": "ae", "đ": "d"})
# "ä" is written "ae" where a keyboard has none, and "å" "aa", or left without its ring.
_SPELLED = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "Ø": "Oe"})
_RINGED = str.maketrans({"å": "aa", "Å": "Aa"})
# "CH - Visp", "GBR - SOM - BATH", "DE Remote": a code before the town.
_CODES = re.compile(r"^(?:[A-Z]{2,3}\s*[-–:]\s*|[A-Z]{2}\s+(?=[A-Z][a-z]))+")
_SEVERAL = re.compile(r";|\bor\b|\band\b")
_PARTS = re.compile(r",|/|>|\s[-–]\s|\s?\|\s?|[():]")
# "Baden bei Wien", "Altdorf b. Nürnberg": the town, and the one everybody knows.
_BY = re.compile(r"\s+(?:bei|b\.|nahe|near|nr|bij|pr[eè]s de|cerca de|vicino a)\s.*", re.I)
_BIG = 50        # thousands of people: a town this big is known by its name among other words, "Frankfurt Taunusanlage 12"
_OPENS = frozenset("saint sankt san santa santo sao bad new nova novi nove stara stary velika villa ville castel monte la le los las el den the "
                   "great north south east west upper lower royal real port porto puerto alt neu mont grand grande".split())


def plain(text: str) -> str:
    """Lower case, no accents, hyphens for what is not a letter: how names are compared here."""
    text = unicodedata.normalize("NFKD", text.translate(_LETTERS)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def spellings(name: str) -> set[str]:
    """A name as it is compared: without its accents, and with the letters that stand for them."""
    spelled = name.translate(_SPELLED)
    return {plain(name), plain(spelled), plain(spelled.translate(_RINGED))} - {""}


@dataclass(frozen=True, slots=True)
class Town:
    country: str
    italian: str
    english: str
    lat: float
    lon: float
    people: int              # in thousands

    def name(self, language: str) -> str:
        return self.italian if language == "it" else self.english

    def km_to(self, other: Town) -> float:
        """As the crow flies."""
        a, b = math.radians(self.lat), math.radians(other.lat)
        h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(other.lon - self.lon) / 2) ** 2
        return 12742 * math.asin(math.sqrt(h))


class Towns:
    """Europe's towns by the names postings give them, each country read when it is first asked for."""

    def __init__(self, path: Path = TOWNS_FILE):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            self._written: dict[str, list[str]] = json.load(f)["towns"]
        self._named: dict[str, dict[str, Town]] = {}
        self._short: dict[str, dict[str, Town]] = {}
        self._found: dict[tuple[str, str], Town | None] = {}

    def of(self, country: str) -> dict[str, Town]:
        """The towns of a country by name. Of two with the same name, the one with more people."""
        if country not in self._named:
            named: dict[str, Town] = {}
            short: dict[str, list[Town]] = {}
            for line in self._written.get(country, []):           # the most people first
                italian, english, also, lat, lon, people = line.split("|")
                town = Town(country, italian, english or italian, float(lat), float(lon), int(people))
                keys = spellings(town.italian) | spellings(town.english) | set(filter(None, also.split(",")))
                for key in sorted(keys):
                    named.setdefault(key, town)
                    first = key.split("-")[0]
                    if "-" in key and len(first) > 3 and first not in _OPENS and town not in short.get(first, []):
                        short.setdefault(first, []).append(town)
            # "Marburg" for "Marburg an der Lahn", when one town alone opens with the word or is far the biggest.
            self._short[country] = {first: towns[0] for first, towns in short.items()
                                    if len(towns) == 1 or towns[0].people > 3 * towns[1].people}
            self._named[country] = named
        return self._named[country]

    def find(self, location: str, country: str) -> Town | None:
        """The town a board's place names, or None. Of a posting open in several, the first."""
        asked = location.strip(), country
        if asked not in self._found:
            self._found[asked] = self._look(*asked)
        return self._found[asked]

    def _look(self, location: str, country: str) -> Town | None:
        named = self.of(country)
        if not named:
            return None
        for place in _SEVERAL.split(location):
            parts = [OF_A_TOWN.sub("", part.strip()) for part in _PARTS.split(_CODES.sub("", place.strip()))]
            keys = [_COUNTRY_FIRST.sub("", key) for part in parts for key in dict.fromkeys((plain(part), plain(_BY.sub("", part))))]
            keys = [k for k in keys if k and k != country.lower() and k not in A_COUNTRY]
            for key in keys:
                if key in named:
                    return named[key]
            keys = [k for k in keys if k not in A_REGION]
            if keys and keys[0] in self._short[country]:
                return self._short[country][keys[0]]
            for key in keys:
                words = key.split("-")
                for size in range(len(words) - 1, 0, -1):
                    for at in range(len(words) - size + 1):
                        some = "-".join(words[at:at + size])
                        if len(some) > 3 and some in named and named[some].people >= _BIG:
                            return named[some]
        return None


@dataclass(frozen=True, slots=True)
class Placed:
    """A posting that fits one of the two people: where it is."""
    id: str
    country: str
    town: Town | None


def _hubs(mine: list[Placed], theirs: list[Placed]) -> list[tuple[Town, list[Placed], list[Placed]]]:
    """The towns with work for both, each with the ones around it. The biggest takes in its neighbours first, so each
    posting counts in one place, and that is the town people know."""
    left = {p.town for p in (*mine, *theirs) if p.town is not None}
    hubs = []
    for town in sorted(left, key=lambda t: (-t.people, t.english)):
        if town not in left:
            continue
        near = {t for t in left if town.km_to(t) <= AROUND_KM}
        left -= near
        ours = [p for p in mine if p.town in near], [p for p in theirs if p.town in near]
        if all(ours):
            hubs.append((town, *ours))
    return hubs


def together(mine: Iterable[Placed], theirs: Iterable[Placed], language: str = "en") -> list[dict[str, Any]]:
    """The countries with work for both, best first: the one of the two who finds less there decides. In each, the towns
    where both would work, with the postings of each, and how many towns around it they are in."""
    sides: list[dict[str, list[Placed]]] = []
    for side in (mine, theirs):
        by_country: dict[str, list[Placed]] = {}
        for posting in side:
            if posting.country:
                by_country.setdefault(posting.country, []).append(posting)
        sides.append(by_country)
    out: list[dict[str, Any]] = []
    for country in sides[0].keys() & sides[1].keys():
        ours = sides[0][country], sides[1][country]
        hubs = sorted(_hubs(*ours), key=lambda h: (-min(len(h[1]), len(h[2])), -len(h[1]) - len(h[2]), h[0].name(language)))
        towns = [{"name": town.name(language), "around": len({p.town for p in (*a, *b)}) - 1,
                  "mine": [p.id for p in a], "theirs": [p.id for p in b]} for town, a, b in hubs]
        out.append({"country": country, "mine": len(ours[0]), "theirs": len(ours[1]), "towns": towns})
    out.sort(key=lambda c: (not c["towns"], -min(c["mine"], c["theirs"]), -c["mine"] - c["theirs"], c["country"]))
    return out
