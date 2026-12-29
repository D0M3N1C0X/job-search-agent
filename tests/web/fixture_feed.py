#!/usr/bin/env python3
"""A feed for the browser test: made from the hand-written postings in evaluation/, never from real ones.

    python3 tests/web/fixture_feed.py OUT [--copies N]

Each benchmark posting is placed in several countries and work modes, under made-up company names, so the
app has a few thousand postings to read: enough to time it, the same every run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from jsa.esco import Esco  # noqa: E402
from jsa.feed import name_jobs, write_json_gz  # noqa: E402
from jsa.sources.ats import guess_country  # noqa: E402

COUNTRIES = ["IT", "DE", "NL", "PL", "ES", "FR"]
TEXTS_PER_FILE = 8
MODES = ["onsite", "hybrid", "remote", "unknown"]
# Other trades than HR, one posting each in every country.
TRADES = [("Software developer", "Gatto Nero Software"), ("Accountant", "Contabile & Daughters"), ("Graphic designer", "Studio Lampone"),
          ("Civil engineer", "Ponte Lungo Works")]
# The first screen's board counts the jobs people look for and needs ten results for each (tools/build_board.py): two
# postings of these in every country, so that there are more rows than it shows at once. No cook: e2e.mjs needs a job
# with none.
ON_BOARD = [("Baker", "Forno Due Lune"), ("Butcher", "Macelleria Finta"), ("Translator", "Parole Prestate"), ("Plumber", "Tubi & Figlie"),
            ("Lawyer", "Studio Codicillo")]
TRADES += [(title, f"{company} {n}") for title, company in ON_BOARD for n in (1, 2)]
TRADE_TEXT = """{title} wanted at {company}, an employer that does not exist.
What you will do:
- Take on the everyday work of a {trade}, from the first request to the finished job
- Talk with the people who asked for it, and tell them early when something has to change
- Leave notes that the next person can follow without asking
What we are looking for:
- Some years in the same work, wherever you did them
- A clear way of writing and the patience to explain
This posting was written by hand for a test: nobody is hiring, and there is nothing to answer to.
"""
# One posting in four asks for a paper the test CV does not name: "What you lack" has it to count.
# What a posting says of its employer, which the letter shows to whoever writes one.
EMPLOYER = " was founded in 1998 and runs forty sites across Europe."
LICENCE = "\nA driving licence is needed to visit the other offices."
FRENCH_TEXT = """Les Ateliers Nordlune n'existent pas : cette annonce a été écrite pour un essai et personne ne recrute.
Vos missions :
- Vous conseillez les responsables sur toutes les questions du personnel et vous accompagnez les changements
- Vous préparez avec la direction les besoins en recrutement de chaque équipe
Votre profil :
- Une expérience en employee relations et en workforce planning
- Le goût du travail avec les autres et une langue claire
"""
CITIES = {"IT": "Milano, Italia", "DE": "Berlin, Deutschland", "NL": "Amsterdam, Netherlands",
          "PL": "Kraków, Polska", "ES": "Madrid, España", "FR": "Paris, France"}


def build(out: Path, copies: int = 3) -> dict:
    postings = json.loads((ROOT / "evaluation" / "postings.json").read_text(encoding="utf-8"))
    shards: dict[str, list[dict]] = {}
    n = 0
    for copy in range(copies):
        for i, p in enumerate(postings):
            n += 1
            home = guess_country(p.get("location", ""))
            country = home if copy == 0 and home in COUNTRIES else COUNTRIES[(i + copy) % len(COUNTRIES)]
            remote = MODES[(i + copy) % len(MODES)]
            shard = "remote" if remote == "remote" and copy == 2 else country
            pay = None
            if i % 3 == 0:
                low = 38000 + (i % 7) * 4000
                pay = {"currency": "EUR", "low": low, "high": low + 9000, "period": "year", "source": "text",
                       "period_inferred": False, "basis": "gross", "annual_low_eur": low, "annual_high_eur": low + 9000,
                       "snippet": ""}
            shards.setdefault(shard, []).append({
                "id": f"fx{n:05d}", "company": f"{p['company']} {copy + 1}", "title": p["title"],
                "url": f"https://jobs.example.org/{n}", "location": CITIES[country] if shard != "remote" else "Remote, Europe",
                "country": country if shard != "remote" else "", "remote": remote, "source": "greenhouse",
                "posted_at": f"2026-11-{1 + n % 28:02d}", "first_seen": "2026-12-08" if copy == 1 else "2026-11-01",
                "verified": "2026-12-08",
                "description": f"{p['description']}\n{p['company']}{EMPLOYER}{LICENCE if i % 4 == 0 else ''}",
                "description_cut": False, "pay": pay,
                "fresh": {"age_days": 8 + n % 30, "label": "recent", "reopened": 0, "flags": []},
            })
    for i, (title, company) in enumerate(TRADES):
        for j, country in enumerate(COUNTRIES):
            low = 41000 + 3000 * i + 500 * j
            pay = {"currency": "EUR", "low": low, "high": low + 8000, "period": "year", "source": "text", "period_inferred": False,
                   "basis": "gross", "annual_low_eur": low, "annual_high_eur": low + 8000, "snippet": ""} if (i + j) % 2 else None
            shards.setdefault(country, []).append({
                "id": f"tr{i}{country}", "company": f"{company} {country}", "title": title, "url": f"https://jobs.example.org/trade/{i}{country}",
                "location": CITIES[country], "country": country, "remote": MODES[(i + j) % 3], "source": "lever",
                "posted_at": "2026-12-01", "first_seen": "2026-11-01", "verified": "2026-12-08",
                "description": TRADE_TEXT.format(title=title, company=company, trade=title.lower()), "description_cut": False, "pay": pay,
                "fresh": {"age_days": 7, "label": "recent", "reopened": 0, "flags": []},
            })
    # One job in three towns: the list gives it one card. The title carries the town, as employers write it.
    partner = next(p for p in postings if "HR Business Partner" in p["title"])
    for j, town in enumerate(("Hamburg", "Köln", "Leipzig")):
        shards["DE"].append({
            "id": f"hb{j}", "company": "Drei Städte Werke", "title": f"HR Business Partner (m/w/d) - {town}", "url": f"https://jobs.example.org/towns/{j}",
            "location": f"{town}, Deutschland", "country": "DE", "remote": "onsite", "source": "lever", "posted_at": "2026-12-01",
            "first_seen": "2026-11-01", "verified": "2026-12-08", "description": partner["description"], "description_cut": False, "pay": None,
            "fresh": {"age_days": 7, "label": "recent", "reopened": 0, "flags": []},
        })
    # One posting in French, a language the test CV does not name: its card says so.
    shards["FR"].append({
        "id": "fr0", "company": "Ateliers Nordlune", "title": "HR Business Partner", "url": "https://jobs.example.org/french",
        "location": CITIES["FR"], "country": "FR", "remote": "onsite", "source": "lever", "posted_at": "2026-12-01",
        "first_seen": "2026-11-01", "verified": "2026-12-08", "description": FRENCH_TEXT, "description_cut": False, "pay": None,
        "fresh": {"age_days": 7, "label": "recent", "reopened": 0, "flags": []},
    })
    name_jobs([p for items in shards.values() for p in items], Esco.load())
    out.mkdir(parents=True, exist_ok=True)
    # Every other posting has its text apart, as most of the real feed does: similar titles together, a few to a file. The
    # trades have files of their own, which an HR search has no reason to fetch.
    apart = sorted((p for items in shards.values() for p in items if int(p["id"][-1:], 36) % 2), key=lambda p: (p["title"], p["id"]))
    (out / "texts").mkdir(exist_ok=True)
    kinds = [[p for p in apart if p["id"].startswith("tr") is trade] for trade in (False, True)]
    blocks = [kind[start:start + TEXTS_PER_FILE] for kind in kinds for start in range(0, len(kind), TEXTS_PER_FILE)]
    for file, block in enumerate(blocks):
        write_json_gz(out / "texts" / f"{file}.json.gz", {"version": 1, "generated": "2026-12-08", "texts": {
            p["id"]: {"text": p["description"], "cut": False} for p in block}})
        for p in block:
            p.update(description="", text_in=file)
    countries = {}
    for shard, items in sorted(shards.items()):
        name = f"jobs-{shard}.json.gz"
        size = write_json_gz(out / name, {"version": 1, "generated": "2026-12-08", "shard": shard, "jobs": items})
        countries[shard] = {"file": name, "jobs": len(items), "bytes": size,
                            "with_pay": sum(1 for x in items if x["pay"])}
    index = {"version": 1, "generated": "2026-12-08", "boards": {"ok": 120, "empty": 4, "error": 2},
             "postings": sum(c["jobs"] for c in countries.values()), "outside_europe": 0, "carried_over": 0,
             "changes": {}, "rates": {"note": "test", "eur_per": {}}, "countries": countries}
    (out / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--copies", type=int, default=3)
    args = parser.parse_args()
    index = build(args.out, args.copies)
    print(f"{index['postings']} postings in {len(index['countries'])} files")
