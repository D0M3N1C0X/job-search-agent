#!/usr/bin/env python3
"""What a pay leaves in each country, and what that buys next to Italy: for a kind of job, and for one offer.

**A kind of job.** The "where is it worth going" page (tools/build_where.py) compares countries for one job. Few postings state their
pay, so the comparison stands on Eurostat instead, in three steps that anyone can repeat:

1. the group's full-time gross salary: what a full-time employee earns on average in that country, times how the
   group's hourly pay compares with everyone's there. Both come from the Structure of Earnings Survey, the one survey
   that asks every country the same questions about pay by occupation (ISCO major groups);
2. the net at that salary: the gross less the income tax and the employee's contributions, at the six levels of pay
   Eurostat publishes, joined by straight lines;
3. the net divided by the country's price level, next to the same sum for Italy.

The same three steps at the average pay of all full-time employees give each country's one figure ("all"), for the home
page and the moving guides (tools/relocation.py): a country's average and its kinds of job are counted the same way.

Everything is of 2022, the survey's latest round. Newer wages and taxes exist, but not for every country, and the
series they come from changes level between 2023 and 2024 (Italy's average wage rises by 13% in a year while Germany's
falls by 7%), so mixing years would compare definitions rather than countries.

It is an estimate for a single person without children in a group as wide as "professionals", not an offer. A country
without one of the series is left out: nothing is filled in.

**One offer.** A posting that states its pay needs no average wage, so jsa/worth.py can use the newest taxes and prices
of each country, whatever the year: written to jsa/data/pay_abroad.json. Eurostat's net pay for the United Kingdom
stops at 2019: its taxes are worked out from the rates and thresholds the government publishes.

Net is always gross less tax and contributions, never Eurostat's own "net earning": since 2024 that one also counts
benefits a person may claim on a low pay (in Ireland it is above the gross), which are not what an employer pays.

    python3 tools/pay_levels.py        writes relocation/pay_levels.json, jsa/data/pay_abroad.json and
                                       relocation/PAY_LEVELS.md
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
from jsa.worth import FIGURES, HOME, Points, net_at  # noqa: E402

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
SINCE = "2022"                             # the oldest taxes and prices still used for one offer
# Income tax and employee National Insurance (category A), 6 April 2026 to 5 April 2027: England, Wales and Northern
# Ireland. Scotland has its own bands. Read on 24 December 2026.
BRITISH_YEAR = 2026
BRITISH_SOURCES = ("https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027",
                   "https://www.gov.uk/income-tax-rates")
# The pay at which a rate changes, so straight lines between them are exact, and one well beyond.
BRITISH_POINTS = (12_570, 50_270, 100_000, 125_140, 200_000)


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


def taken_home(cells: dict[tuple[str, ...], float], cases: list[str]) -> Points | None:
    """(gross, net) at each level of pay, the net being gross less tax and contributions; None if a level is missing."""
    try:
        return [(cells[case, "GRS"], cells[case, "GRS"] - cells[case, "TAX"] - cells[case, "SOC"]) for case in cases]
    except KeyError:
        return None


def british_net(gross: float) -> float:
    """What income tax and National Insurance leave of a British yearly pay, in pounds, by the rules above."""
    allowance = max(0.0, 12_570 - max(0.0, gross - 100_000) / 2)
    taxed = max(0.0, gross - allowance)
    tax = 0.20 * min(taxed, 37_700) + 0.40 * max(0.0, min(taxed, 125_140) - 37_700) + 0.45 * max(0.0, taxed - 125_140)
    insurance = 0.08 * max(0.0, min(gross, 50_270) - 12_570) + 0.02 * max(0.0, gross - 50_270)
    return gross - tax - insurance


def estimate(salaries: dict[str, dict[str, float]], taxes: dict[str, Points], prices: dict[str, float],
             average: dict[str, float]) -> tuple[dict[str, Any], list[str]]:
    """The table by country, and the register of what is missing. `average`: the pay of all full-time employees."""
    out: dict[str, Any] = {}
    register = []
    series = (("pay by occupation", salaries), ("net wages", taxes), ("price level", prices))
    for country in COUNTRIES:
        lacking = [what for what, table in series if country not in table]
        if lacking:
            register.append(f"| {country} | left out: Eurostat has no {' and no '.join(lacking)} |")
            continue

        def figure(mine: float, italy: float, country: str = country) -> dict[str, int]:
            net, at_home = net_at(mine, taxes[country]), net_at(italy, taxes["IT"])
            worth = net / prices[country] * prices["IT"]
            return {"net": int(round(net, -2)), "worth": int(round(worth, -2)), "vs": round((worth / at_home - 1) * 100)}

        groups = {}
        for group in GROUPS:
            read_as = STAND_IN.get(group, group)
            mine, italy = salaries[country].get(read_as), salaries["IT"].get(read_as)
            if mine is None or italy is None:
                register.append(f"| {country} | group {group}: not published |")
                continue
            groups[group] = figure(mine, italy)
        out[country] = {"prices": round((prices[country] / prices["IT"] - 1) * 100), "level": prices[country],
                        "all": {"gross": int(round(average[country], -2)), **figure(average[country], average["IT"])},
                        "groups": groups}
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
    net, dims, url, updated = read("earn_nt_net", currency="EUR", estruct=["GRS", "TAX", "SOC"], ecase=cases,
                                   sinceTimePeriod=SINCE)
    sources.append(("Gross pay, tax and contributions at six levels of pay", "earn_nt_net", updated, url))
    curves: dict[str, dict[str, Points]] = {}       # country -> year -> (gross, net)
    for country, cells in by_country(net, dims, "time", "ecase", "estruct").items():
        for year in {key[0] for key in cells}:
            points = taken_home({key[1:]: value for key, value in cells.items() if key[0] == year}, cases)
            if points:
                curves.setdefault(country, {})[year] = points

    level, dims, url, updated = read("prc_ppp_ind", na_item="PLI_EU27_2020", ppp_cat="A01", sinceTimePeriod=SINCE)
    sources.append(("Price level of household consumption", "prc_ppp_ind", updated, url))
    prices = {country: {year: value for (year,), value in cells.items()}
              for country, cells in by_country(level, dims, "time").items()}

    url = API + "ert_bil_eur_a?" + urlencode({"format": "JSON", "lang": "EN", "currency": "GBP", "statinfo": "AVG",
                                              "unit": "NAC", "lastTimePeriod": 1})
    rate = http_json(url, retries=2, timeout=60)
    sources.append(("Pounds per euro, average of the year", "ert_bil_eur_a", rate["updated"][:10], url))
    pounds = float(next(iter(rate["value"].values())))

    countries, register = estimate(salaries, {c: years[YEAR] for c, years in curves.items() if YEAR in years},
                                   {c: years[YEAR] for c, years in prices.items() if YEAR in years}, full_time)
    prices_year = max(prices[HOME])
    abroad, unknown = {}, []
    for country in COUNTRIES:
        if country == "GB":
            year, points = str(BRITISH_YEAR), [(gross / pounds, british_net(gross) / pounds) for gross in BRITISH_POINTS]
        elif country in curves:
            year = max(curves[country])
            points = curves[country][year]
        else:
            unknown.append(f"| {country} | no figure for an offer: Eurostat has no net wages since {SINCE} |")
            continue
        if prices_year not in prices.get(country, {}):
            unknown.append(f"| {country} | no figure for an offer: no price level for {prices_year} |")
            continue
        abroad[country] = {"year": int(year), "prices": prices[country][prices_year],
                           "points": [[round(gross), round(left)] for gross, left in points]}
    older = [f"{c} {x['year']}" for c, x in abroad.items() if x["year"] < abroad[HOME]["year"]]
    managers = {c: round(r["1"], 1) for c, r in ratios.items() if "1" in r}
    others = sorted(v for c, v in managers.items() if c != "IT")
    (OUT / "pay_levels.json").write_text(json.dumps({
        "_comment": "Generated by tools/pay_levels.py from Eurostat. How each figure is made, every query and every gap: PAY_LEVELS.md.",
        "retrieved": date.today().isoformat(), "year": int(YEAR), "stand_in": STAND_IN, "countries": countries,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    FIGURES.write_text(json.dumps({
        "_comment": "Generated by tools/pay_levels.py for jsa/worth.py. points: gross and net in euros a year. prices: EU "
                    "average = 100. usual: what a kind of job (ISCO major group) is worth next to Italy, in percent. "
                    "Sources, queries and gaps: relocation/PAY_LEVELS.md.",
        "retrieved": date.today().isoformat(), "prices_year": int(prices_year), "usual_year": int(YEAR), "stand_in": STAND_IN,
        "countries": abroad,
        "usual": {c: {g: v["vs"] for g, v in x["groups"].items()} for c, x in countries.items() if c != HOME},
    }, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"') + "\n", encoding="utf-8")
    (OUT / "PAY_LEVELS.md").write_text("\n".join([
        "# What a job is worth abroad: sources and checks", "",
        f"Read from Eurostat on {date.today().isoformat()} with `python3 tools/pay_levels.py`, which explains the three steps "
        f"from these series to the figures. `pay_levels.json` is what a kind of job is worth in each country, all of {YEAR}: the "
        "page that shows it is `docs/dove/`; its `all` is the average of every job, for the home page and the guides. That average can pass every group by a little (France: 4% against 1% at most), where more people do the better paid jobs than in Italy. `jsa/data/pay_abroad.json` is for one offer that states its pay (`jsa/worth.py`): "
        f"the taxes of {abroad[HOME]['year']}, or of the last year published ({', '.join(older)}), and the prices of "
        f"{prices_year}.", "",
        "| Series | Dataset | Updated by Eurostat | Query |", "|---|---|---|---|",
        *(f"| {name} | `{ds}` | {updated} | [query]({url}) |" for name, ds, updated, url in sources), "",
        "The net is the gross less income tax and the employee's contributions. Eurostat's own \"net earning\" is not used: "
        "since 2024 it also counts benefits a person may claim on a low pay, and in Ireland it is above the gross.", "",
        f"The United Kingdom, whose net pay Eurostat stopped publishing in 2019, follows the rates and thresholds of tax year "
        f"{BRITISH_YEAR} to {BRITISH_YEAR + 1} for England, Wales and Northern Ireland (Scotland has its own bands), read on "
        f"24 December 2026: {', '.join(f'[{u.rsplit(chr(47), 1)[1]}]({u})' for u in BRITISH_SOURCES)}.", "",
        "## What the figures are not", "",
        "- **An offer.** They are for a whole ISCO major group (all \"professionals\" together), so a nurse and a software "
        "developer of the same country share one figure.",
        "- **Everyone's net.** They are for a single person without children and without special schemes for newcomers.",
        "- **All that is paid from the net.** In Switzerland health insurance and the employee's share of the pension fund "
        "(compulsory above a yearly pay the law sets) are paid apart; in the Netherlands basic health insurance is, and in "
        "many sectors a share of the workplace pension. The pages say so where they show these two countries.",
        "- **Prices where the job is.** A price level is a country's average: its big cities cost more.",
        f"- **Today's pay.** Wages and prices have moved since {YEAR}. One offer uses newer taxes and prices, but not today's.",
        f"- **Managers.** The Italian survey counts far fewer of them, at {managers['IT']} times the average pay against a "
        f"median of {others[len(others) // 2]} in the other countries. The two groups are not the same people, so jobs in "
        "ISCO group 1 are compared as professionals (group 2).", "",
        "## Gaps", "", "| Country | Outcome |", "|---|---|", *(register + unknown or ["| — | none |"]), "",
    ]), encoding="utf-8")
    print(f"  relocation/pay_levels.json  {len(countries)} countries, {len(register)} gaps")
    print(f"  jsa/data/pay_abroad.json    {len(abroad)} countries, {len(unknown)} without figures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
