#!/usr/bin/env python3
"""Make the list of Europe's towns that tells which town a posting is in: jsa/data/towns.json.gz.

    python3 tools/build_towns.py [--sources folder]

The towns with a thousand people or more, where they are and how many live there, are GeoNames' (geonames.org, CC BY 4.0),
as the npm package all-the-cities packs them. The names other languages give the bigger ones, "Munich" and "Monaco di
Baviera" for "München", are Natural Earth's (public domain) and, for the towns Italians write about most, the job
pages' own (build_jobs.TOWNS). Both sources are pinned to a commit and checked. Run it again only to change the list: the
result is committed.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from build_jobs import TOWNS  # noqa: E402

from jsa.towns import TOWNS_FILE, spellings  # noqa: E402
from jsa.sources.ats import EUROPE  # noqa: E402

SOURCES = {
    "cities.pbf": ("https://raw.githubusercontent.com/zeke/all-the-cities/9a66605669cd0f116b8d2a767c82f8d3422c1c28/cities.pbf",
                   "24284582eb1844c783b5065b380e97ecf803dab19f9efdbc3d1a7a9d286a97ab"),
    "ne_10m_populated_places.geojson": (
        "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson/ne_10m_populated_places.geojson",
        "9b8e3de09048ef00dfc70357dbb9fa324493f214b5e0ae4daf1aa79a8d10116b"),
}
CREDIT = ("Towns: GeoNames (geonames.org), CC BY 4.0, through all-the-cities; their names in other languages: Natural Earth, public domain. "
          "Each: Italian name|English name, when another|other names|latitude|longitude|thousands of people")
LEAST = 1000                                       # people
LANGUAGES = ("EN", "DE", "ES", "FR", "IT", "NL", "PL", "PT", "SV", "HU")
# Natural Earth's Italian for these is a name nobody uses today, or another town's.
ITALIAN = {
    "GR": {"Heraklion": "Heraklion", "Volos": "Volos", "Ioannina": "Ioannina", "Chalkida": "Calcide", "Kalamata": "Kalamata", "Chania": "Chania",
           "Alexandroupoli": "Alessandropoli", "Kos": "Kos", "Chios": "Chios"},
    "HR": {"Dubrovnik": "Dubrovnik"},
    "HU": {"Szeged": "Szeged"},
    "IE": {"Shannon": "Shannon", "Donegal": "Donegal"},
    "NL": {"Groningen": "Groningen"},
    "NO": {"Hamar": "Hamar"},
}
# What postings call some places, and no list does: a new municipality, an airport, a town under its short name.
ALSO = {
    "AT": {"Fuschl am See": "fuschl"},
    "DE": {"Garching bei München": "garching"},
    "DK": {"Copenhagen": "hellerup"},
    "ES": {"Ibiza": "eivissa"},
    "FR": {"Cherbourg-Octeville": "cherbourg-en-cotentin cherbourg", "Saint-Ouen": "saint-ouen-sur-seine", "Kaysersberg": "kaysersberg-vignoble",
           "Roissy-en-France": "roissy"},
    "GB": {"Kingston upon Thames": "kingston", "Newcastle upon Tyne": "newcastle", "Stansted Mountfitchet": "stansted stansted-airport",
           "Horley": "gatwick gatwick-airport"},
    "GR": {"Maroúsi": "maroussi marousi"},
    "IE": {"Shannon": "shannon-airport"},
    "IT": {"Reggio nell'Emilia": "reggio-emilia", "Fiumicino-Isola Sacra": "fiumicino"},
    "NL": {"Almere Stad": "almere", "Hoofddorp": "schiphol schiphol-rijk"},
    "NO": {"Oslo": "fornebu lysaker"},
}


def fetch(name: str, folder: Path | None) -> bytes:
    url, digest = SOURCES[name]
    if folder is not None:
        data = (folder / name).read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 - https, pinned
            data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"{name} is not the file this list was made from")
    return data


def cities(data: bytes) -> Iterator[dict[str, Any]]:
    """The records of all-the-cities' protocol buffer: each place's coordinates are written as steps from the one before."""
    at = lon = lat = 0

    def number() -> int:
        nonlocal at
        value = shift = 0
        while True:
            byte = data[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    def signed(value: int) -> int:
        return (value >> 1) ^ -(value & 1)

    while at < len(data):
        end = number()
        end += at
        city: dict[str, Any] = {"people": 0}
        while at < end:
            key = number()
            field, kind = key >> 3, key & 7
            if kind == 2:
                size = number()
                if field in (2, 3):
                    city["name" if field == 2 else "country"] = data[at:at + size].decode("utf-8")
                at += size
            elif kind == 0:
                value = number()
                if field == 1:
                    city["id"] = signed(value)
                elif field == 9:
                    city["people"] = value
                elif field == 10:
                    lon += signed(value)
                    city["lon"] = lon / 1e5
                elif field == 11:
                    lat += signed(value)
                    city["lat"] = lat / 1e5
            else:
                raise SystemExit(f"cities.pbf: a field of kind {kind}")
        yield city


def lines(folder: Path | None = None) -> dict[str, list[str]]:
    known = {p["GEONAMESID"]: p for p in (f["properties"] for f in json.loads(fetch("ne_10m_populated_places.geojson", folder))["features"])
             if p["ISO_A2"] in EUROPE}
    here = [c for c in cities(fetch("cities.pbf", folder)) if c["country"] in EUROPE and c["people"] >= LEAST]
    here.sort(key=lambda c: (-c["people"], c["id"]))
    out: dict[str, list[str]] = {}
    given: dict[tuple[str, str], str] = {}          # (country, a name): what an Italian calls the town
    for country, names in TOWNS.items():
        for name, ways in names.items():
            given |= {(country, way): name for way in ways.split()}
    named: set[tuple[str, str]] = set()
    unused = {(country, name) for country, names in ALSO.items() for name in names}
    for c in here:
        place = known.get(c["id"], {})
        others = {str(place[f"NAME_{code}"]) for code in LANGUAGES if place.get(f"NAME_{code}")} | {c["name"], str(place.get("NAME") or c["name"])}
        keys = set().union(*(spellings(n) for n in others))
        if (c["country"], c["name"]) in unused:                  # the biggest of that name
            unused.remove((c["country"], c["name"]))
            keys |= set(ALSO[c["country"]][c["name"]].split())
        ours = next((given[c["country"], k] for k in sorted(keys) if (c["country"], k) in given and given[c["country"], k] not in
                     {n for code, n in named if code == c["country"]}), "")
        if ours:
            named.add((c["country"], ours))
            keys |= {k for (code, k), name in given.items() if (code, name) == (c["country"], ours)}
        english = str(place.get("NAME_EN") or c["name"])
        italian = ours or ITALIAN.get(c["country"], {}).get(english) or str(place.get("NAME_IT") or c["name"])
        keys -= spellings(italian) | spellings(english)
        out.setdefault(c["country"], []).append("|".join([
            italian, "" if english == italian else english, ",".join(sorted(keys)), f"{c['lat']:.2f}", f"{c['lon']:.2f}", str(round(c["people"] / 1000))]))
    missing = {(country, name) for country, names in TOWNS.items() for name in names} - named
    if missing or unused:
        raise SystemExit(f"no town for {sorted(missing | unused)}")
    return dict(sorted(out.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--sources", type=Path, help="a folder with the two sources, instead of fetching them")
    parser.add_argument("--out", type=Path, default=TOWNS_FILE)
    args = parser.parse_args()
    towns = lines(args.sources)
    text = json.dumps({"about": CREDIT, "towns": towns}, ensure_ascii=False, separators=(",", ":"))
    args.out.write_bytes(gzip.compress(text.encode("utf-8"), 9, mtime=0))
    print(f"{sum(map(len, towns.values())):,} towns in {len(towns)} countries, {args.out.stat().st_size / 1000:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
