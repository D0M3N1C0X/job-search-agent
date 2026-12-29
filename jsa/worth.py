"""What the pay of an offer abroad is worth in Italy.

42,000 euros in Munich and 42,000 euros in Lisbon are different lives. For someone who leaves from Italy the question
is which Italian salary buys the same, and it takes three steps:

1. the net: what that country's income tax and employee contributions leave of the gross, for a single person without
   children. Straight lines between the pay levels Eurostat publishes, or the published rules for the United Kingdom;
2. the prices: the net divided by the country's price level, next to Italy's;
3. the way back: the Italian gross that leaves that net, on the Italian line.

A posting that does not state its pay gets no figure of its own, only how jobs of its kind pay there on average
(`usual`), and the page says which of the two it is showing. A country without the figures gets nothing: no guess.

The figures are in data/pay_abroad.json, written by tools/pay_levels.py; sources and gaps in relocation/PAY_LEVELS.md.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

FIGURES = Path(__file__).resolve().parent / "data" / "pay_abroad.json"
HOME = "IT"
Points = list[tuple[float, float]]


def net_at(gross: float, points: Points) -> float:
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


@lru_cache(maxsize=1)
def _figures() -> dict[str, Any]:
    data = json.loads(FIGURES.read_text(encoding="utf-8"))
    for country in data["countries"].values():
        country["points"] = [(float(gross), float(net)) for gross, net in country["points"]]
    return dict(data)


def prices(country: str) -> dict[str, int] | None:
    """How much dearer life is there than in Italy, in percent (`vs`), and the year it was measured; None without the
    figures."""
    data = _figures()
    there = data["countries"].get(country)
    if there is None:
        return None
    return {"vs": round((there["prices"] / data["countries"][HOME]["prices"] - 1) * 100), "year": data["prices_year"]}


def worth(country: str, low: float | None, high: float | None, basis: str = "", *, at_home: bool = False) -> dict[str, Any] | None:
    """The Italian gross that buys what this pay (euros a year) buys there, to the thousand; None when it cannot be said.

    `net`: what is left there, both ends. `prices`: how much dearer life is than in Italy, in percent. `year`: whose
    taxes. `rough`: an end lies beyond the pay the figures cover, where the last tax rate is carried on.

    An offer in Italy has nothing to be compared with, unless it stands beside others (`at_home`): its own pay, then."""
    data = _figures()
    there, home = data["countries"].get(country), data["countries"][HOME]
    ends = [end for end in (low or high, high or low) if end]
    if (country == HOME and not at_home) or there is None or not ends:
        return None
    # The way back is the same line read from the net to the gross.
    back = [(net, gross) for gross, net in home["points"]]
    nets = [end if basis == "net" else net_at(end, there["points"]) for end in ends]
    same = [net * home["prices"] / there["prices"] for net in nets]
    gross = [net_at(net, back) for net in same]
    return {
        "low": int(round(gross[0], -3)), "high": int(round(gross[1], -3)),
        "net": [int(round(net, -2)) for net in nets],
        "prices": round((there["prices"] / home["prices"] - 1) * 100),
        "year": there["year"], "prices_year": data["prices_year"],
        "rough": nets[1] > there["points"][-1][1] or same[1] > home["points"][-1][1],
    }


def usual_abroad(isco: str) -> dict[str, Any] | None:
    """What `usual` says of every country that has the figure: {"vs": {"AT": 15, …}, "group", "year"}."""
    data = _figures()
    group = data["stand_in"].get(isco[:1], isco[:1])
    vs = {country: groups[group] for country, groups in data["usual"].items() if group in groups}
    return {"vs": vs, "group": group, "year": data["usual_year"]} if vs else None


def usual(country: str, isco: str) -> dict[str, Any] | None:
    """What jobs of this ISCO major group are worth there next to Italy, in percent: an average, not this offer.

    `group` is the one the figure is of: managers are read as professionals, as the country comparison does."""
    data = _figures()
    group = data["stand_in"].get(isco[:1], isco[:1])
    vs = data["usual"].get(country, {}).get(group)
    return None if vs is None else {"vs": vs, "group": group, "year": data["usual_year"]}
