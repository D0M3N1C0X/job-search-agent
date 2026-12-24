#!/usr/bin/env python3
"""How well the CV reader does on evaluation/cvs.json: 40 invented CVs, laid out as people in Italy write them.

    python3 tools/bench_cvs.py            the figures, per round, and what was read wrong
    python3 tools/bench_cvs.py 1-europass  one CV, with everything that was read

A field is right when it is all right: every job title in order, every employer, every language with its level.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.cvimport import parse, years_of_experience  # noqa: E402
from jsa.web import _city  # noqa: E402

CVS = ROOT / "evaluation" / "cvs.json"
FIELDS = ("name", "city", "titles", "companies", "years", "languages")


def read(text: str, today: date) -> dict[str, Any]:
    """What the reader makes of a CV, in the shape of the labels."""
    draft = parse(text, "text")
    return {"name": draft.name, "city": _city(draft.location) if draft.location else "",
            "titles": [r["title"] for r in draft.experience], "companies": [r["company"] for r in draft.experience],
            "years": years_of_experience(draft.experience, today),
            "languages": {lang["code"]: lang["level"] for lang in draft.languages}}


def wrong(cv: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """The fields read otherwise than a person reads them. Capitals do not count."""
    def same(field: str) -> bool:
        if field == "years":
            low, high = cv["years"]
            return bool(low <= got["years"] <= high)
        return bool(json.dumps(got[field], ensure_ascii=False, sort_keys=True).lower()
                    == json.dumps(cv[field], ensure_ascii=False, sort_keys=True).lower())
    return [field for field in FIELDS if not same(field)]


def main(argv: list[str]) -> int:
    data = json.loads(CVS.read_text("utf-8"))
    today = date.fromisoformat(data["today"])
    cvs = [cv for cv in data["cvs"] if not argv or cv["id"] in argv]
    if not cvs:
        print("No such CV. There are:", ", ".join(cv["id"] for cv in data["cvs"]), file=sys.stderr)
        return 2
    for number in sorted({cv["round"] for cv in cvs}):
        mine = [cv for cv in cvs if cv["round"] == number]
        misses = {cv["id"]: wrong(cv, read(cv["text"], today)) for cv in mine}
        figures = "  ".join(f"{f} {sum(f not in m for m in misses.values())}" for f in FIELDS)
        print(f"round {number}, {len(mine)} CVs right in:  {figures}")
        for cv in mine:
            got = read(cv["text"], today)
            for field in misses[cv["id"]] if not argv else FIELDS:
                print(f"  {cv['id']}  {field}: {got[field]!r}" + (f"  instead of {cv[field]!r}" if field in misses[cv["id"]] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
