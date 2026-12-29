#!/usr/bin/env python3
"""The first screen's board: jobs people look for, each with how many are open tonight.

A tap on a row searches that job, so the number on the board has to be the number of results: each job is searched here
with the app's own engine (jsa/web.py), set as the app sets it for somebody who typed the job and nothing else. The page
in Italian looks everywhere in Europe but Italy, the one in English everywhere in Europe: hence two numbers.

Written as feed/board.json, a few kilobytes the page reads before the engine, by tools/build_web.py:

    {"version": 2, "generated": "2026-12-28", "postings": 92659, "employers": 879,
     "it": [["Cuoco", 966], ...], "en": [["Cook", 1013], ...]}
"""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jsa.web import Engine  # noqa: E402

ESCO = ROOT / "jsa" / "data" / "esco"
HOME = "IT"             # what the page in Italian leaves out
LEAST = 10              # fewer jobs than this and the row is not worth a tap
FLAPS = 12              # letters a row of the board has room for
SECOND = 0.6            # the app also searches a second occupation this close to the best (`offer` in docs/app/app.js)

# In the order of the board: the first page mixes trades that hire abroad in numbers, the others follow. Each name is
# what the app is given to search, so it has to name an occupation, and to fit the flaps: some do in one language only.
JOBS: tuple[tuple[str, str], ...] = (
    ("Cuoco", "Cook"), ("Infermiere", "Nurse"), ("Commesso", ""), ("Contabile", "Accountant"),
    ("Meccanico", "Mechanic"), ("Cameriere", "Waiter"),
    ("Sviluppatore", "Programmer"), ("Elettricista", "Electrician"), ("Avvocato", "Lawyer"), ("Magazziniere", ""),
    ("Receptionist", "Receptionist"), ("Data analyst", "Data analyst"),
    ("Cassiere", "Cashier"), ("Medico", "Physician"), ("Autista", "Driver"), ("Buyer", "Buyer"),
    ("Panettiere", "Baker"), ("Traduttore", "Translator"),
    ("Macellaio", "Butcher"), ("Recruiter", "Recruiter"), ("Barman", "Bartender"), ("Segretario", "Secretary"),
    ("Idraulico", "Plumber"), ("Ricercatore", "Researcher"),
)

Search = tuple[str, str, list[str]]      # a job, the page's language, the occupations it names

_engine: Engine | None = None       # one for each worker, with the night's postings in it from its first search on
_shards: list[str] = []


def _open(feed: str, shards: list[str]) -> None:
    global _engine, _shards
    _engine, _shards = Engine(ESCO, feed), shards


def _settings(language: str, countries: list[str], occupations: list[str]) -> dict[str, Any]:
    """The app's, for somebody who has said nothing but a job."""
    return {"countries": countries, "remote": True, "languages": [], "years": None, "city": "", "skills": [], "has": [],
            "occupations": occupations, "marks": {}, "ui": language}


def searches(jobs: tuple[tuple[str, str], ...]) -> list[Search]:
    """Each job of the board, in each language, with the occupations the app would search for it: none if it names none."""
    found: list[Search] = []
    for place, language in enumerate(("it", "en")):
        engine = Engine(ESCO, "")
        engine.load_esco(engine.languages_for(_settings(language, [], []), [], True))
        for title in (pair[place] for pair in jobs if pair[place]):
            engine.from_title(title)
            meant = engine.suggestions()
            found.append((title, language, [s["code"] for i, s in enumerate(meant)
                                            if i == 0 or (i == 1 and s["score"] >= meant[0]["score"] * SECOND)]))
    return found


def count(search: Search) -> int:
    """How many results the app gives for this job, typed on the first screen in this language."""
    title, language, occupations = search
    engine = _engine
    if engine is None or not occupations:
        return 0
    settings = _settings(language, [c for c in _shards if c not in (HOME, "remote")] if language == "it" else [], occupations)
    engine.from_title(title)
    engine.load_esco(engine.languages_for(settings))
    engine.configure(settings)
    engine.load_feed(engine.shards(_shards))
    engine.load_texts(engine.texts_wanted())
    near = False
    while True:
        step = engine.score(5000)
        if step["done"]:
            return len(engine.results())
        if step["named"] and not near:
            near = True
            engine.load_texts(engine.texts_near())


def write_board(feed: Path, index: dict[str, Any], jobs: tuple[tuple[str, str], ...] = JOBS, least: int = LEAST,
                workers: int | None = None) -> dict[str, Any]:
    """Search every job of the board and write the numbers. An empty feed gives an empty board, and no row."""
    shards = list(index.get("countries") or {})
    asked = searches(jobs) if shards else []
    found: list[int] = []
    if asked:
        with ProcessPoolExecutor(workers or min(4, os.cpu_count() or 1), initializer=_open, initargs=(str(feed), shards)) as pool:
            found = list(pool.map(count, asked))
    board: dict[str, Any] = {"version": 2, "generated": str(index.get("generated", ""))[:10],
                             "postings": index.get("postings", 0), "employers": int((index.get("boards") or {}).get("ok", 0))}
    for language in ("it", "en"):
        board[language] = [[name, n] for (name, spoken, _), n in zip(asked, found) if spoken == language and n >= least]
    (feed / "board.json").write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return board
