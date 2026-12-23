#!/usr/bin/env python3
"""The first screen's departures board: a few real postings from each country, in files a phone opens at once.

A country's whole file can weigh more than a megabyte, too much for someone who has only just arrived.
tools/build_web.py calls `write_board` on the night's feed, and the app gets:

    feed/board.json          one short row per posting, the countries by size, an order for "all Europe"
    feed/board/<XX>.json     the texts of that country's postings, fetched when one of them is opened

Which postings: rules, no judgement. Recent, posted once, with a place and a text; a title that is an
occupation's own name (so that "more jobs like this" searches the right one); one per employer and one per kind
of work, so that the board shows how much there is and not how much sales there is. Those written in a language of
the page come first, because whoever moves abroad starts from those; then those that say what they pay: it is what
most people look for, and what most postings leave out.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.esco import COUNTRY_LANGUAGES, Esco  # noqa: E402
from jsa.feed import read_json_gz  # noqa: E402
from jsa.score import detect_language  # noqa: E402

PER_COUNTRY = 6
LONGEST_TITLE = 60
SHORTEST_TEXT = 400
OLDEST_DAYS = 60
NAMES = ("en", "it")            # the languages the page speaks (docs/app/i18n.js)
COVERED = 0.5                   # the least of a title's words the occupation's name must cover
MIX = 36                        # how many rows "all Europe" turns through: the page shows a few at a time
# A place outside Europe in the title or the location ("Sales Specialist (Fort Myers, FL territory)", "Mobile, AL"):
# the country is a slip, and a first screen is no place for it. "City, XX" reads as a US state unless XX is the
# country the posting is filed under and its name is there too.
ELSEWHERE = re.compile(r"\b(?:USA?|United States|New York|Canada|India|Australia|Singapore|APAC|LATAM)\b"
                       r"|, (?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKNR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b")


def fits(posting: dict[str, Any]) -> bool:
    """Whether a posting can stand on the board: what the row shows is there and is what it seems."""
    fresh = posting.get("fresh") or {}
    title = str(posting.get("title", ""))
    return bool(
        8 <= len(title) <= LONGEST_TITLE and title.upper() != title and not ELSEWHERE.search(title)
        and posting.get("location") and not ELSEWHERE.search(str(posting["location"])) and re.match(r"https?://", str(posting.get("url", "")))
        and len(str(posting.get("description", ""))) >= SHORTEST_TEXT
        and not fresh.get("flags") and not fresh.get("reopened")
        and isinstance(fresh.get("age_days"), int) and fresh["age_days"] <= OLDEST_DAYS)


def pay_of(posting: dict[str, Any]) -> dict[str, Any] | None:
    pay = posting.get("pay") or {}
    kept = {k: pay[k] for k in ("annual_low_eur", "annual_high_eur") if pay.get(k)}
    return kept or None


def row(posting: dict[str, Any], occupation: int, esco: Esco) -> dict[str, Any]:
    return {"id": posting["id"], "title": posting["title"], "company": posting.get("company", ""),
            "location": posting["location"], "country": posting.get("country", ""), "remote": posting.get("remote", "unknown"),
            "url": posting["url"], "pay": pay_of(posting), "age": posting["fresh"]["age_days"], "posted_at": posting.get("posted_at", ""),
            "verified": posting.get("verified", ""), "source": posting.get("source", ""),
            "trade": {lang: esco.name(occupation, lang) for lang in NAMES}, "kind": kind(occupation, esco)}


def kind(occupation: int, esco: Esco) -> str:
    """The kind of work: ESCO's code down to its ISCO minor group ("251" for software, "222" for nursing)."""
    return esco.occupations[occupation].code[:3]


def choose(postings: list[dict[str, Any]], esco: Esco, limit: int = PER_COUNTRY) -> list[tuple[dict[str, Any], int]]:
    """The postings for one country's board, with the occupation each one names."""
    ready = sorted((p for p in postings if fits(p)),
                   key=lambda p: (detect_language(p["description"]) not in NAMES, pay_of(p) is None, p["fresh"]["age_days"], str(p["id"])))
    chosen: list[tuple[dict[str, Any], int]] = []
    employers: set[str] = set()
    kinds: set[str] = set()
    for posting in ready:
        if len(chosen) == limit:
            break
        employer = str(posting.get("company", "")).casefold()
        if employer in employers:
            continue
        matches = esco.classify(posting["title"])
        if not matches or not matches[0].preferred or matches[0].confidence < COVERED:
            continue
        if kind(matches[0].occupation, esco) in kinds:
            continue
        employers.add(employer)
        kinds.add(kind(matches[0].occupation, esco))
        chosen.append((posting, matches[0].occupation))
    return chosen


def mix(boards: dict[str, list[dict[str, Any]]], order: list[str]) -> list[str]:
    """All Europe's order: each country's first, the largest countries before, then each one's second, and so on.

    A kind of work or an employer that has just gone by waits for a later turn, so that one screen shows different
    work in different places; the same posting open in five countries goes by once."""
    waiting = [r for turn in range(PER_COUNTRY) for code in order for r in boards[code][turn:turn + 1]]
    out: list[dict[str, Any]] = []
    said: set[tuple[str, str]] = set()
    while waiting and len(out) < MIX:
        last = out[-5:]
        recent = {r["company"].casefold() for r in last} | {r["kind"] for r in last} | {r["country"] for r in last}
        pick = next((r for r in waiting if not recent & {r["company"].casefold(), r["kind"], r["country"]}), waiting[0])
        waiting.remove(pick)
        same = (pick["company"].casefold(), pick["title"].casefold())
        if same not in said:
            said.add(same)
            out.append(pick)
    return [r["id"] for r in out]


def with_texts(postings: list[dict[str, Any]], archive: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The postings, each with the text the feed keeps apart (`feed/texts/`) when its employer's list left it out."""
    out = []
    for p in postings:
        apart = archive.get(str(p.get("id"))) if not p.get("description") else None
        out.append({**p, "description": str(apart.get("text", "")), "description_cut": bool(apart.get("cut"))} if apart else p)
    return out


def write_board(feed: Path, index: dict[str, Any]) -> dict[str, Any]:
    """Write the board's files beside the feed's in `feed`; the board, empty when nothing can stand on it."""
    codes = [c for c in index.get("countries", {}) if c != "remote"]
    languages = {*NAMES, *(lang for c in codes for lang in COUNTRY_LANGUAGES.get(c, ()))}
    esco = Esco.load(sorted(languages)) if codes else None
    boards: dict[str, list[dict[str, Any]]] = {}
    if esco is not None:
        (feed / "board").mkdir(parents=True, exist_ok=True)
        archive: dict[str, dict[str, Any]] = {}
        for path in sorted((feed / "texts").glob("*.json.gz")):
            archive.update((read_json_gz(path) or {}).get("texts") or {})
        for code in codes:
            data = read_json_gz(feed / f"jobs-{code}.json.gz")
            chosen = choose(with_texts(data["jobs"], archive), esco) if isinstance(data, dict) else []
            if not chosen:
                continue
            boards[code] = [row(p, occupation, esco) for p, occupation in chosen]
            texts = {p["id"]: {"text": p["description"], "cut": bool(p.get("description_cut"))} for p, _ in chosen}
            (feed / "board" / f"{code}.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    order = sorted(boards, key=lambda c: (-int(index["countries"][c]["jobs"]), c))
    board = {"version": 1, "generated": index.get("generated", ""), "postings": index.get("postings", 0),
             "employers": int((index.get("boards") or {}).get("ok", 0)),
             "countries": {c: {"jobs": index["countries"][c]["jobs"], "rows": boards[c]} for c in order}, "mix": mix(boards, order)}
    (feed / "board.json").write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return board
