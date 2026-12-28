"""Score the occupation matcher on the hand-labelled benchmarks in evaluation/.

    python3 tools/bench_occupations.py                    # development set, the packed ESCO in jsa/data/esco/
    python3 tools/bench_occupations.py --set holdout      # the held-out set, in thirteen languages
    python3 tools/bench_occupations.py --set italian      # titles and CVs as Italians write them
    python3 tools/bench_occupations.py --set postings     # titles drawn at random from the live feed
    python3 tools/bench_occupations.py --set trades       # what an Italian types, trade by trade
    python3 tools/bench_occupations.py --set feed         # a second draw from the live feed, later and wider
    python3 tools/bench_occupations.py --languages all --data DIR --json

Two measures. Titles: is the occupation named for a job title in the ISCO unit
groups its label accepts, per language. Profiles: is an accepted group among
the first three occupations `suggest` ranks for a CV. By default each case is
read with the languages a person would have loaded (a title's own language and
English; a CV's search languages), as the tool runs; `--languages all` loads
all of them at once. Writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.esco import Esco, search_languages, suggest  # noqa: E402

EVALUATION = Path(__file__).resolve().parent.parent / "evaluation"
SETS = {"dev": EVALUATION / "occupations.json", "holdout": EVALUATION / "occupations-holdout.json",
        "italian": EVALUATION / "occupations-italian.json", "postings": EVALUATION / "occupations-postings.json",
        "trades": EVALUATION / "occupations-trades.json", "feed": EVALUATION / "occupations-feed.json"}
BENCHMARK = SETS["dev"]


def run(load: Callable[[tuple[str, ...] | None], Esco], bench: dict[str, Any], languages: str = "own") -> dict[str, Any]:
    """`load(languages)` gives the ESCO to read a case with; None means every packed language."""
    cache: dict[tuple[str, ...] | None, Esco] = {}

    def esco_for(langs: Iterable[str] | None) -> Esco:
        key = None if languages == "all" or langs is None else tuple(sorted(set(langs)))
        if key not in cache:
            cache[key] = load(key)
        return cache[key]

    titles = []
    for case in bench["titles"]:
        esco = esco_for([case["lang"], "en"])
        matches = esco.classify(case["title"])
        named = esco.occupations[matches[0].occupation] if matches else None
        guesses = [] if matches else esco.guess(case["title"])
        guessed = esco.occupations[guesses[0].occupation] if guesses else None
        titles.append({**case, "named": esco.name(named.index) if named else "",
                       "code": named.code if named else "", "right": bool(named and named.isco in case["isco"]),
                       "guess": f"{esco.name(guessed.index)} {guessed.code}" if guessed else "",
                       "guess_right": bool(guessed and guessed.isco in case["isco"])})
    profiles = []
    for case in bench["profiles"]:
        esco = esco_for(search_languages(case["profile"]))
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
    any_esco = next(iter(cache.values()))
    return {"version": any_esco.index.get("version", ""), "languages": languages, "titles": titles,
            "profiles": profiles, "titles_right": sum(t["right"] for t in titles),
            "titles_named": sum(bool(t["code"]) for t in titles),
            "guesses": sum(bool(t["guess"]) for t in titles), "guesses_right": sum(t["guess_right"] for t in titles),
            "profiles_right": sum(p["right"] for p in profiles), "by_language": by_lang}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", type=Path, help="packed ESCO folder (default: jsa/data/esco)")
    parser.add_argument("--set", choices=sorted(SETS), default="dev", help="which benchmark (default: dev)")
    parser.add_argument("--languages", choices=["own", "all"], default="own",
                        help="the languages a person would load (default) or all of them")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if Esco.load(["en"], directory=args.data) is None:
        print("No packed ESCO data: run tools/build_esco.py pack first.", file=sys.stderr)
        return 1

    def load(langs: tuple[str, ...] | None) -> Esco:
        esco = Esco.load(langs, directory=args.data)
        if esco is None:
            raise SystemExit("The packed ESCO data could not be read.")
        return esco

    bench = json.loads(SETS[args.set].read_text(encoding="utf-8"))
    result = run(load, bench, args.languages)
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    n = len(result["titles"])
    print(f"ESCO {result['version']}, {args.set} set, {args.languages} languages: "
          f"titles {result['titles_right']} of {n} right, {result['titles_named']} named"
          + (f" · profiles {result['profiles_right']} of {len(result['profiles'])}" if result["profiles"] else ""))
    print(f"  guesses for titles with no name: {result['guesses_right']} of {result['guesses']} right")
    print("  by language: " + ", ".join(f"{k} {r}/{t}" for k, (r, t) in sorted(result["by_language"].items())))
    for t in result["titles"]:
        if not t["right"]:
            hint = f" [guess: {t['guess']}]" if t["guess"] else ""
            print(f"  ✗ {t['title']!r} -> {t['named'] or 'nothing'} {t['code']}{hint} (accepts {', '.join(t['isco'])})")
    for p in result["profiles"]:
        mark = "✓" if p["right"] else "✗"
        print(f"  {mark} {p['id']}: " + "; ".join(f"{x['name']} {x['code']} {int(x['score'] * 100)}%" for x in p["top"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
