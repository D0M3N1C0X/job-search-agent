#!/usr/bin/env python3
"""What each group of occupations takes home in each country, and what that buys next to Italy.

The "where is it worth going" page (tools/build_where.py) compares countries for one job. Few postings state their
pay, so the comparison stands on Eurostat instead, in three steps that anyone can repeat:

1. the group's full-time gross salary: what a full-time employee earns on average in that country, times how the
   group's hourly pay compares with everyone's there. Both come from the Structure of Earnings Survey, the one survey
   that asks every country the same questions about pay by occupation (ISCO major groups);
2. the net at that salary, from the six levels of gross and net Eurostat publishes, joined by straight lines;
3. the net divided by the country's price level, next to the same sum for Italy.

Everything is of 2022, the survey's latest round. Newer wages and taxes exist, but not for every country, and the
series they come from changes level between 2023 and 2024 (Italy's average wage rises by 13% in a year while Germany's
falls by 7%), so mixing years would compare definitions rather than countries.

It is an estimate for a single person without children in a group as wide as "professionals", not an offer. A country
without one of the series is left out: nothing is filled in.

    python3 tools/pay_levels.py        writes relocation/pay_levels.json and relocation/PAY_LEVELS.md
"""
from __future__ import annotations

import json
import sys
from datetime import date
from itertools import product
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.util import http_json  # noqa: E402

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
OUT = ROOT / "relocation"
# Every country of the feed that Eurostat may cover, by the code the feed uses.
COUNTRIES = ("AL AT BA BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LT LU LV ME MK MT NL NO PL PT RO RS SE SI "
             "SK").split()
EUROSTAT = {"GB": "UK", "GR": "EL"}
GROUPS = {"1": "OC1", "2": "OC2", "3": "OC3", "4": "OC4", "5": "OC5", "6": "OC6", "7": "OC7", "8": "OC8", "9": "OC9"}
# Italy counts as managers a far narrower group than the others (see PAY_LEVELS.md): a comparison would say that every
# manager loses by leaving. Managers are compared as professionals, and the page says so.
STAND_IN = {"1": "2"}
LEVELS = (50, 67, 80, 100, 125, 167)       # percent of the average wage at which Eurostat publishes gross and net
YEAR = "2022"


def read(dataset: str, **filters: Any) -> tuple[dict[tuple[str, ...], float], list[str], str, str]:
    """Every value of a query by its codes, the names of the dimensions, the address and Eurostat's update stamp."""
    geo = [EUROSTAT.get(c, c) for c in COUNTRIES]
    url = API + dataset + "?" + urlencode({"format": "JSON", "lang": "EN", "geo": geo, **filters}, doseq=True)
    data = http_json(url, retries=2, timeout=60)
    codes = [sorted(data["dimension"][d]["category"]["index"].items(), key=lambda kv: kv[1]) for d in data["id"]]
    values = {}
    for place, key in enumerate(product(*([c for c, _ in dim] for dim in codes))):
        value = data["value"].get(str(place))
        if value is not None:
            values[key] = float(value)
    return values, data["id"], url, data.get("updated", "")[:10]


def net_at(gross: float, points: list[tuple[float, float]]) -> float:
    """The net for a gross salary, on straight lines through the published (gross, net) points.

    Below the first point the share that stays is the first point's; above the last, each further euro is taxed as
    between the last two."""
    points = sorted(points)
    if gross <= points[0][0]:
        return gross * points[0][1] / points[0][0]
    for (g0, n0), (g1, n1) in zip(points, points[1:]):
        if gross <= g1 or (g1, n1) == points[-1]:
            return n0 + (n1 - n0) * (gross - g0) / (g1 - g0)
    raise AssertionError("unreachable: the last segment takes every gross above it")


def estimate(salaries: dict[str, dict[str, float]], taxes: dict[str, list[tuple[float, float]]],
             prices: dict[str, float]) -> tuple[dict[str, Any], list[str]]:
    """The table by country, and the register of what is missing."""
    out: dict[str, Any] = {}
    register = []
    series = (("pay by occupation", salaries), ("net wages", taxes), ("price level", prices))
    for country in COUNTRIES:
        lacking = [what for what, table in series if country not in table]
        if lacking:
            register.append(f"| {country} | left out: Eurostat has no {' and no '.join(lacking)} |")
            continue
        groups = {}
        for group in GROUPS:
            read_as = STAND_IN.get(group, group)
            mine, italy = salaries[country].get(read_as), salaries["IT"].get(read_as)
            if mine is None or italy is None:
                register.append(f"| {country} | group {group}: not published |")
                continue
            net, at_home = net_at(mine, taxes[country]), net_at(italy, taxes["IT"])
            worth = net / prices[country] * prices["IT"]
            groups[group] = {"net": int(round(net, -2)), "worth": int(round(worth, -2)), "vs": round((worth / at_home - 1) * 100)}
        out[country] = {"prices": round((prices[country] / prices["IT"] - 1) * 100), "groups": groups}
    return out, register


def by_country(values: dict[tuple[str, ...], float], dims: list[str], *keys: str) -> dict[str, dict[tuple[str, ...], float]]:
    back = {v: k for k, v in EUROSTAT.items()}
    out: dict[str, dict[tuple[str, ...], float]] = {}
    for key, value in values.items():
        named = dict(zip(dims, key))
        out.setdefault(back.get(named["geo"], named["geo"]), {})[tuple(named[k] for k in keys)] = value
    return out


def main() -> int:
    sources = []
    pay, dims, url, updated = read("earn_ses22_14", indic_se="ERN", age="TOTAL", sex="T", unit="EUR", sizeclas="GE10",
                                   isco08=["TOTAL", *GROUPS.values()])
    sources.append(("Hourly pay by occupation", "earn_ses22_14", updated, url))
    hourly = by_country(pay, dims, "isco08")
    pay, dims, url, updated = read("earn_ses_annual", nace_r2="B-S_X_O", worktime="FT", age="TOTAL", sex="T",
                                   indic_se="MEAN_E_EUR", isco08="TOTAL", time=YEAR)
    sources.append(("Yearly pay of full-time employees", "earn_ses_annual", updated, url))
    full_time = {country: cells["TOTAL",] for country, cells in by_country(pay, dims, "isco08").items()}
    ratios = {country: {g: cells[oc,] / cells["TOTAL",] for g, oc in GROUPS.items() if (oc,) in cells}
              for country, cells in hourly.items() if ("TOTAL",) in cells}
    salaries = {country: {g: r * full_time[country] for g, r in groups.items()}
                for country, groups in ratios.items() if groups and country in full_time}

    cases = [f"P1_NCH_AW{level}" for level in LEVELS]
    net, dims, url, updated = read("earn_nt_net", currency="EUR", estruct=["GRS", "NET"], ecase=cases, time=YEAR)
    sources.append(("Gross and net at six levels of pay", "earn_nt_net", updated, url))
    taxes = {country: [(cells[case, "GRS"], cells[case, "NET"]) for case in cases]
             for country, cells in by_country(net, dims, "ecase", "estruct").items() if len(cells) == 2 * len(cases)}

    level, dims, url, updated = read("prc_ppp_ind", na_item="PLI_EU27_2020", ppp_cat="A01", time=YEAR)
    sources.append(("Price level of household consumption", "prc_ppp_ind", updated, url))
    prices = {country: cells[YEAR,] for country, cells in by_country(level, dims, "time").items()}

    countries, register = estimate(salaries, taxes, prices)
    managers = {c: round(r["1"], 1) for c, r in ratios.items() if "1" in r}
    others = sorted(v for c, v in managers.items() if c != "IT")
    (OUT / "pay_levels.json").write_text(json.dumps({
        "_comment": "Generated by tools/pay_levels.py from Eurostat. How each figure is made, every query and every gap: PAY_LEVELS.md.",
        "retrieved": date.today().isoformat(), "year": int(YEAR), "stand_in": STAND_IN, "countries": countries,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "PAY_LEVELS.md").write_text("\n".join([
        "# What a job is worth abroad: sources and checks", "",
        f"Read from Eurostat on {date.today().isoformat()} with `python3 tools/pay_levels.py`, which explains the three steps "
        "from these series to the figures in `pay_levels.json`. Every series is of 2022. The page that shows them is `docs/dove/`.", "",
        "| Series | Dataset | Updated by Eurostat | Query |", "|---|---|---|---|",
        *(f"| {name} | `{ds}` | {updated} | [query]({url}) |" for name, ds, updated, url in sources), "",
        "## What the figures are not", "",
        "- **An offer.** They are for a whole ISCO major group (all \"professionals\" together), so a nurse and a software "
        "developer of the same country share one figure.",
        "- **Everyone's net.** They are for a single person without children and without special schemes for newcomers.",
        "- **Today's pay.** Wages and prices have moved since 2022.",
        f"- **Managers.** The Italian survey counts far fewer of them, at {managers['IT']} times the average pay against a "
        f"median of {others[len(others) // 2]} in the other countries. The two groups are not the same people, so jobs in "
        "ISCO group 1 are compared as professionals (group 2).", "",
        "## Gaps", "", "| Country | Outcome |", "|---|---|", *(register or ["| — | none |"]), "",
    ]), encoding="utf-8")
    print(f"  relocation/pay_levels.json  {len(countries)} countries, {len(register)} gaps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
