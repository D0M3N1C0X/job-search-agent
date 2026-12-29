#!/usr/bin/env python3
"""app/plan.json: what moving to each country asks of whoever leaves from Italy, for the app's moving plan.

    relocation/plans/general.json   the steps that do not depend on the country
    relocation/guides/*.json        the 21 countries that have a guide page: the same facts, read here too
    relocation/plans/<code>.json    the countries the app has a plan for and the site no guide yet
    relocation/plans/sources.json   the sources' names in English; a source missing there stops the build

One file for every country, fetched when a plan is opened: whoever serves the page cannot tell which country it was for.

A fact with something to do about it carries `do`, a list of steps:

    id      what the device remembers it by, next to the country: never reuse one for another step
    it, en  the step, in the imperative
    when    "before" leaving, on "arrival", or "later", in the first months
    by      the last day for it, counted from a date the person gives: {"from": "arrival" | "home" | "work",
            "months": 3, "days": 14, "workdays": 10, "before": "work"}. "before" keeps it ahead of another of the
            dates, when that comes first. In doubt between two readings of a rule, the earlier day.

A fact with `deposit` is the country's rule on the deposit of a rented home, and says how many months' rent the budget
counts (docs/app/money.js): the rule's figure, or three where the law allows more or sets none.

docs/app/plan.js counts the days and draws the screen.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.pay import LOCAL_CURRENCY, REFERENCE_RATES  # noqa: E402
from jsa.worth import FIGURES, HOME  # noqa: E402

GUIDES = ROOT / "relocation" / "guides"
PLANS = ROOT / "relocation" / "plans"
TOPICS = ("before", "registration", "tax", "health", "home")
WHEN = ("before", "arrival", "later")
DATES = ("arrival", "home", "work")
# The countries the European Union's own pages speak of: a fact marked "only": "eu" holds there.
EU = frozenset("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split())
STEP_ID = re.compile(r"[a-z][a-z-]{1,19}")


class PlanError(ValueError):
    pass


def read(path: Path) -> dict:
    """The file, with the apostrophes as the pages write them: dell'azienda becomes dell\u2019azienda."""
    return json.loads(re.sub(r"(?<=\w)'(?=\w)", "\u2019", path.read_text(encoding="utf-8")))


def checked_step(step: dict, where: str) -> dict:
    """A step as the page expects it; anything else is a mistake to find here, not on someone's phone."""
    if set(step) - {"id", "it", "en", "when", "by"} or not STEP_ID.fullmatch(step["id"]):
        raise PlanError(f"{where}: {step}")
    if not (step["it"].strip() and step["en"].strip() and step["when"] in WHEN):
        raise PlanError(f"{where}: {step}")
    by = step.get("by")
    if by is not None:
        numbers = {k: v for k, v in by.items() if k not in ("from", "before")}
        if by.get("from") not in DATES or by.get("before", "work") not in DATES or set(numbers) - {"months", "days", "workdays"} \
                or not all(isinstance(v, int) for v in numbers.values()):
            raise PlanError(f"{where}: {by}")
    return step


def in_english(source: str) -> str:
    names = read(PLANS / "sources.json")
    if source not in names["names"] and source not in names["same"]:
        raise PlanError(f"no English name for the source {source!r}: add it to relocation/plans/sources.json")
    return names["names"].get(source, source)


def facts(source: dict, country: str, skip: tuple[str, ...] | list[str] = (), own: frozenset[str] = frozenset(),
          skip_steps: tuple[str, ...] | list[str] = ()) -> list[dict]:
    """The facts of one file that hold for `country`, each with its topic, its source and the day it was read."""
    out = []
    for topic in TOPICS:
        for fact in [] if topic in skip else source.get(topic, []):
            if (fact.get("only") == "eu" and country not in EU) or fact.get("unless") in own:
                continue
            steps = [checked_step(s, f"{country} {topic}") for s in fact.get("do", []) if s["id"] not in skip_steps]
            if fact.get("do") and not steps:
                continue
            kept = {"topic": topic, "it": fact["text"], "en": fact["en"], "do": steps}
            if "deposit" in fact:
                if topic != "home" or not 0 < fact["deposit"] <= 3:
                    raise PlanError(f"{country} {topic}: a deposit of {fact['deposit']} months")
                kept["deposit"] = fact["deposit"]
            if not fact.get("advice"):
                kept |= {"source": fact["source"], "source_en": in_english(fact["source"]), "url": fact["url"], "checked": fact.get("checked", source["checked"])}
            out.append(kept)
    return out


def country_plan(code: str, country: dict | None, general: dict, common: dict) -> dict:
    """The facts for one country, its own first; `country` is None for a country nothing has been verified for yet."""
    mine = country or {"checked": general["checked"]}
    own = frozenset(t for t in TOPICS if mine.get(t))
    listed = facts(mine, code) if country else []
    # The pages the common facts are written from speak of the European Union.
    shared = facts(common, code, mine.get("skip_common", ()) if code in EU else ("health", "home"))
    listed += shared + facts(general, code, own=own, skip_steps=mine.get("skip_steps", ()))
    ids = [s["id"] for f in listed for s in f["do"]]
    if len(ids) != len(set(ids)):
        raise PlanError(f"{code}: a step's id is there twice: {sorted(ids)}")
    return {"facts": listed, "gaps": {"it": mine.get("gaps", []) + general["gaps"], "en": mine.get("gaps_en", []) + general["gaps_en"]}}


def pay_levels() -> dict:
    """What the budget needs to know of a country's pay and prices, from the same figures as "What it is worth in Italy"."""
    data = json.loads(FIGURES.read_text(encoding="utf-8"))
    return {
        "home": data["countries"][HOME]["prices"], "prices_year": data["prices_year"],
        "countries": {code: {"points": sorted(c["points"]), "prices": c["prices"], "year": c["year"]} for code, c in sorted(data["countries"].items()) if code != HOME},
        "currency": {code: cur for code, cur in sorted(LOCAL_CURRENCY.items()) if cur != "EUR" and code != "UK"},
        # Units per euro, for when the night's postings bring none of their own.
        "rates": REFERENCE_RATES,
    }


def plans() -> dict:
    general, common = read(PLANS / "general.json"), read(GUIDES / "common.json")
    files = [p for p in [*sorted(GUIDES.glob("*.json")), *sorted(PLANS.glob("*.json"))] if p.stem not in ("common", "general", "sources")]
    countries: dict[str, dict] = {}
    for path in files:
        country = read(path)
        if country["country"] in countries:
            raise PlanError(f"{path.name}: {country['country']} has a file already")
        if len(country.get("gaps", [])) != len(country.get("gaps_en", [])):
            raise PlanError(f"{path.name}: gaps and gaps_en do not match")
        countries[country["country"]] = country_plan(country["country"], country, general, common)
    return {
        "v": 1,
        "countries": dict(sorted(countries.items())),
        # Anywhere else: what does not depend on the country, in the Union and out of it.
        "eu": country_plan("MT", None, general, common),
        "other": country_plan("", None, general, common),
        "union": sorted(EU),
        "money": pay_levels(),
    }


def packed(made: dict) -> dict:
    """The same with every fact written once: most hold for many countries, which then name it by its place in `facts`."""
    table: dict[str, int] = {}

    def places(plan: dict) -> dict:
        return {**plan, "facts": [table.setdefault(json.dumps(f, ensure_ascii=False), len(table)) for f in plan["facts"]]}

    small = {**made, "countries": {code: places(plan) for code, plan in made["countries"].items()}, "eu": places(made["eu"]), "other": places(made["other"])}
    return {**small, "facts": [json.loads(f) for f in table]}


def write_plan(target: Path) -> dict:
    made = plans()
    target.write_text(json.dumps(packed(made), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return made


if __name__ == "__main__":
    made = plans()
    for code, plan in made["countries"].items():
        steps = [s for f in plan["facts"] for s in f["do"]]
        dated = sum("by" in s for s in steps)
        print(f"  {code}  {len(steps):2} steps, {dated} with a date, {len(plan['facts'])} facts, {len(plan['gaps']['it'])} gaps")
    print(f"  {len(json.dumps(packed(made), ensure_ascii=False, separators=(',', ':')).encode()):,} bytes")
