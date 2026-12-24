#!/usr/bin/env python3
"""The data behind "where is it worth going" (docs/dove/): one job, every country, three figures.

tools/build_web.py calls `write_where` on the night's feed, and the page gets one file, feed/where.json:

    offers      how many of tonight's postings name this job in their title
    readable    how many of those with a text are written in English or Italian
    pay         what the job's group takes home there next to Italy (tools/pay_levels.py, from Eurostat)

The order is a rule, the same for every job and written on the page: half is what the salary buys, three tenths how
many offers there are, two tenths how many an Italian can read. Only countries where an EU citizen works without a
permit are ranked; the others are shown apart, with their offers. With too few offers there is no verdict: the page
says so instead of naming a winner.

The jobs are a list written by hand, relocation/where_jobs.json: the ones people look for, under the names they use,
each with the ESCO occupations that count as it. Left to itself ESCO would offer three thousand, some with names
nobody types ("shopkeeper of a service station") and some that only a title read wrong would fill.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.esco import COUNTRY_LANGUAGES, Esco, title_key, told  # noqa: E402
from jsa.feed import read_json_gz  # noqa: E402
from jsa.score import detect_language  # noqa: E402

PAY = ROOT / "relocation" / "pay_levels.json"
JOBS = ROOT / "relocation" / "where_jobs.json"
HOME = "IT"
READS = ("en", "it")
# Where a citizen of the Union works without a permit: the Union, the rest of the EEA and Switzerland.
FREE = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO CH".split())
WEIGHTS = {"pay": 0.5, "offers": 0.3, "readable": 0.2}
PAY_SPAN = (-20, 80)     # the difference from Italy, in percent, that scores nothing and the one that scores in full
ENOUGH = 8               # offers a country needs to be ranked
FEW = 5                  # texts a country needs for a share of its own; below it, the country's usual one
MIN_PAID = 5             # postings that state their pay before their median is shown
# Part-time work, an intern's allowance or a figure read wrong: less than this share of what the lowest-paid kind of job
# (ISCO 9, a year, full time, net) brings home there. Eurostat has no such figure for the United Kingdom: a full-time year
# on its legal minimum wage stands in, about 28,000 euros.
PART_TIME = 0.85
LEGAL_MINIMUM = {"GB": 28_000}


def rank(offers: dict[str, int], shares: dict[str, float], pay: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Each country's points out of 100, for those that can be ranked."""
    able = [c for c, n in offers.items() if c in FREE and c != HOME and n >= ENOUGH and c in pay]
    most = max((offers[c] for c in able), default=0)
    low, high = PAY_SPAN
    points = {}
    for c in able:
        parts = {"pay": min(1.0, max(0.0, (pay[c]["vs"] - low) / (high - low))),
                 "offers": math.log1p(offers[c]) / math.log1p(most), "readable": shares.get(c, 0.0)}
        points[c] = round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()))
    return points


def full_time(country: str, pay: dict[str, Any]) -> float:
    """The least a posting's yearly pay can be there to stand beside the others; 0 where nothing tells."""
    lowest = pay["countries"].get(country, {}).get("groups", {}).get("9", {}).get("net") or LEGAL_MINIMUM.get(country, 0)
    return PART_TIME * float(lowest)


def verdict(offers: dict[str, int], points: dict[str, int], pay: dict[str, dict[str, Any]]) -> str:
    """The country worth going to: the first of the ranked, among those where the pay is worth at least Italy's. "" when
    there is none: leaving to earn less is a choice, not a piece of advice."""
    good = [c for c in points if pay[c]["vs"] >= 0]
    return max(good, key=lambda c: (points[c], offers[c], c)) if good else ""


class Listed:
    """The jobs people look for (relocation/where_jobs.json), and which of them a posting's title names.

    First by its occupation, when the title says one for sure; then by the job's own words, because a longer title says
    the job in one ("Infirmier en neurologie", "Elektriker im Sondermaschinenbau") and one word alone is not enough for
    ESCO, which knows thousands. A title can name two jobs ("Elektriker / Mechaniker") and counts for both."""

    def __init__(self, esco: Esco, listed: list[dict[str, Any]]) -> None:
        self.esco = esco
        self.jobs = listed
        self._by_occupation: dict[int, list[int]] = defaultdict(list)
        for i, job in enumerate(listed):
            for occupation in filter(None, map(esco.find, job["codes"])):
                self._by_occupation[occupation].append(i)
        self._words = [[f" {w} " for w in (*job.get("words", ()), *job.get("unless", ()))] for job in listed]
        self._not = [[f" {w} " for w in job.get("not", ())] for job in listed]
        self._unless = [[f" {w} " for w in job.get("unless", ())] for job in listed]
        self._read: dict[str, tuple[int, ...]] = {}

    def of(self, title: str) -> tuple[int, ...]:
        if title not in self._read:
            key = f" {title_key(title)} "
            able = [i for i, others in enumerate(self._not)
                    if not any(w in key for w in others) or any(w in key for w in self._unless[i])]
            occupation = told(self.esco.classify(title))
            by_code = [i for i in self._by_occupation.get(-1 if occupation is None else occupation, ()) if i in able]
            self._read[title] = tuple(by_code or [i for i in able if any(w in key for w in self._words[i])])
        return self._read[title]


class Tally:
    """What tonight's postings say of each listed job in each country."""

    def __init__(self, listed: Listed) -> None:
        self.listed = listed
        self.offers: dict[int, Counter[str]] = defaultdict(Counter)
        self.texts: dict[int, Counter[str]] = defaultdict(Counter)
        self.readable: dict[int, Counter[str]] = defaultdict(Counter)
        self.paid: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        # Every posting that names a listed job, once: what a country's postings are usually written in.
        self.all_texts: Counter[str] = Counter()
        self.all_readable: Counter[str] = Counter()
        # The postings themselves, each with the language it is written in ("" when its text does not say).
        self.postings: dict[int, dict[str, list[tuple[dict[str, Any], str]]]] = defaultdict(lambda: defaultdict(list))

    def add(self, country: str, posting: dict[str, Any], text: str) -> None:
        named = self.listed.of(str(posting.get("title", "")))
        if not named:
            return
        language = detect_language(text, unsure="") if text else ""
        if text:
            self.all_texts[country] += 1
            self.all_readable[country] += language in READS
        pay = posting.get("pay") or {}
        low, high = pay.get("annual_low_eur"), pay.get("annual_high_eur")
        for job in named:
            self.offers[job][country] += 1
            self.postings[job][country].append((posting, language))
            if text:
                self.texts[job][country] += 1
                self.readable[job][country] += language in READS
            if low or high:
                self.paid[job][country].append(round(((low or high) + (high or low)) / 2))


def slug(name: str) -> str:
    """The job as the page's address says it: "ingegnere-dell-automazione"."""
    plain = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def jobs(tally: Tally, pay: dict[str, Any]) -> list[dict[str, Any]]:
    """One entry for each listed job, in the list's order."""
    esco = tally.listed.esco
    usual = {c: tally.all_readable[c] / n for c, n in tally.all_texts.items() if n >= FEW}
    out = []
    for i, job in enumerate(tally.listed.jobs):
        offers, texts, readable = tally.offers[i], tally.texts[i], tally.readable[i]
        shares = {c: readable[c] / texts[c] if texts[c] >= FEW else usual.get(c, 0.0) for c in offers}
        group = job["codes"][0][0]
        groups = {c: v["groups"][group] for c, v in pay["countries"].items() if group in v["groups"]}
        points = rank(offers, shares, groups)
        cells = {}
        for c, n in sorted(offers.items(), key=lambda kv: (-kv[1], kv[0])):
            paid = [v for v in tally.paid[i].get(c, []) if v >= full_time(c, pay)]
            cell: dict[str, Any] = {"n": n}
            if texts[c] >= FEW:
                cell["r"] = round(100 * shares[c])
            if c in points:
                cell["p"] = points[c]
            if len(paid) >= MIN_PAID:
                cell["m"] = [len(paid), int(round(statistics.median(paid), -2))]
            cells[c] = cell
        first = esco.find(job["codes"][0])
        out.append({"it": [slug(job["it"]), job["it"]], "en": [slug(job["en"]), job["en"]], "also": job["also"],
                    "codes": job["codes"],
                    **({"regulated": True} if job.get("regulated") else {}),
                    "search": {lang: esco.name(first, lang) for lang in READS if first is not None},
                    "group": group, "best": verdict(offers, points, groups), "in": cells})
    return out


def count(feed: Path, index: dict[str, Any]) -> Tally | None:
    """Tonight's postings, job by job and country by country; None when there is no feed."""
    codes = [c for c in index.get("countries", {}) if c != "remote"]
    if not codes:
        return None
    esco = Esco.load(sorted({"en", "it", *(lang for c in codes for lang in COUNTRY_LANGUAGES.get(c, ()))}))
    texts: dict[str, str] = {}
    for path in sorted((feed / "texts").glob("*.json.gz")):
        texts.update({k: str(t.get("text", "")) for k, t in ((read_json_gz(path) or {}).get("texts") or {}).items()})
    tally = Tally(Listed(esco, json.loads(JOBS.read_text(encoding="utf-8"))["jobs"]))
    for code in codes:
        for posting in (read_json_gz(feed / f"jobs-{code}.json.gz") or {}).get("jobs", []):
            tally.add(code, posting, str(posting.get("description") or texts.get(str(posting.get("id")), "")))
    return tally


def write_where(feed: Path, index: dict[str, Any], tally: Tally | None = None) -> dict[str, Any]:
    """Write feed/where.json beside the feed; with no jobs in it when there is no feed."""
    tally = tally or count(feed, index)
    pay = json.loads(PAY.read_text(encoding="utf-8"))
    where = {"version": 1, "generated": index.get("generated", ""), "postings": index.get("postings", 0), "year": pay["year"],
             "free": sorted(FREE), "stand_in": pay["stand_in"], "countries": pay["countries"], "jobs": jobs(tally, pay) if tally else []}
    save(feed, where)
    return where


def save(feed: Path, where: dict[str, Any]) -> None:
    (feed / "where.json").write_text(json.dumps(where, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
