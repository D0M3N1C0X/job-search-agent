"""Score the occupation matcher on the hand-labelled benchmark in evaluation/occupations.json.

    python3 tools/bench_occupations.py                  # the packed ESCO in jsa/data/esco/
    python3 tools/bench_occupations.py --data DIR --json

Two measures. Titles: is the occupation named for a job title in the ISCO unit
groups its label accepts, per language. Profiles: is an accepted group among
the first three occupations `suggest` ranks for a CV. Writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.esco import Esco, suggest  # noqa: E402

BENCHMARK = Path(__file__).resolve().parent.parent / "evaluation" / "occupations.json"


def run(esco: Esco, bench: dict[str, Any]) -> dict[str, Any]:
    titles = []
    for case in bench["titles"]:
        matches = esco.classify(case["title"])
        named = esco.occupations[matches[0].occupation] if matches else None
        titles.append({**case, "named": esco.name(named.index) if named else "",
                       "code": named.code if named else "", "right": bool(named and named.isco in case["isco"])})
    profiles = []
    for case in bench["profiles"]:
        ranked = suggest(esco, case["profile"], limit=3)
        top = [{"code": esco.occupations[s.occupation].code, "name": esco.name(s.occupation), "score": s.score}
               for s in ranked]
        right = any(esco.occupations[s.occupation].isco in case["isco"] for s in ranked)
        profiles.append({"id": case["id"], "top": top, "right": right})
    by_lang: dict[str, list[int]] = {}
    for t in titles:
        by_lang.setdefault(t["lang"], [0, 0])
        by_lang[t["lang"]][0] += t["right"]
        by_lang[t["lang"]][1] += 1
    return {"version": esco.index.get("version", ""), "titles": titles, "profiles": profiles,
            "titles_right": sum(t["right"] for t in titles), "titles_named": sum(bool(t["code"]) for t in titles),
            "profiles_right": sum(p["right"] for p in profiles), "by_language": by_lang}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", type=Path, help="packed ESCO folder (default: jsa/data/esco)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    esco = Esco.load(directory=args.data)
    if esco is None:
        print("No packed ESCO data: run tools/build_esco.py pack first.", file=sys.stderr)
        return 1
    bench = json.loads(BENCHMARK.read_text(encoding="utf-8"))
    result = run(esco, bench)
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    n = len(result["titles"])
    print(f"ESCO {result['version']}: titles {result['titles_right']} of {n} right, "
          f"{result['titles_named']} named · profiles {result['profiles_right']} of {len(result['profiles'])}")
    print("  by language: " + ", ".join(f"{k} {r}/{t}" for k, (r, t) in sorted(result["by_language"].items())))
    for t in result["titles"]:
        if not t["right"]:
            print(f"  ✗ {t['title']!r} -> {t['named'] or 'nothing'} {t['code']} (accepts {', '.join(t['isco'])})")
    for p in result["profiles"]:
        mark = "✓" if p["right"] else "✗"
        print(f"  {mark} {p['id']}: " + "; ".join(f"{x['name']} {x['code']} {int(x['score'] * 100)}%" for x in p["top"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
