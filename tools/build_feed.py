"""Build the public nightly feed from the employer catalogue.

    python3 tools/build_feed.py --out feed --previous previous-feed
    python3 tools/build_feed.py --out /tmp/feed --limit 20      # a quick look, a few boards

`--previous` is last night's feed (the workflow checks out the `feed` branch
there): it carries first-seen dates, reposts and the postings of boards that
fail tonight. Exit status 1 means the night is not fit to publish, and the
previous feed stays up.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.config import load_catalogue  # noqa: E402
from jsa.esco import Esco  # noqa: E402
from jsa.feed import FeedError, build, summary  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--limit", type=int, help="read only the first N boards of the catalogue")
    parser.add_argument("--boards", help="comma-separated provider/handle pairs to read instead")
    parser.add_argument("--report", type=Path, help="append a Markdown report here (the workflow's step summary)")
    parser.add_argument("--text-minutes", type=float, default=0, metavar="N",
                        help="spend up to N minutes reading the texts that board lists leave out")
    parser.add_argument("--sample-pay", type=int, default=0, metavar="N",
                        help="print N postings with the pay read from them, to check the reading by eye")
    args = parser.parse_args(argv)

    boards = load_catalogue()
    if not boards:
        print("the catalogue is empty or unreadable", file=sys.stderr)
        return 1
    if args.boards:
        wanted = set(args.boards.split(","))
        boards = [b for b in boards if f"{b['provider']}/{b['handle']}" in wanted]
    if args.limit:
        boards = boards[: args.limit]
    try:
        index = build(args.out, boards, previous=args.previous, text_seconds=args.text_minutes * 60,
                      esco=Esco.load())
    except FeedError as exc:
        print(f"feed: {exc}", file=sys.stderr)
        if args.report:
            with args.report.open("a", encoding="utf-8") as handle:
                handle.write(f"## Feed not published\n\n{exc}\n")
        return 1
    for line in summary(index):
        print(line)
    sources = json.loads((args.out / "sources.json").read_text(encoding="utf-8"))
    if args.report:
        write_report(args.report, index, sources)
    for board in sources["boards"]:
        if board["state"] != "ok":
            print(f"  {board['state']:<5} {board['board']}  {board['error'][:140]}")
    for code, info in sorted(index["countries"].items(), key=lambda kv: -kv[1]["jobs"]):
        print(f"  {code:<6} {info['jobs']:>6} postings  {info['with_pay']:>5} with pay  "
              f"{info['with_text']:>6} with text  {info['bytes'] // 1024:>6} KB")
    if args.sample_pay:
        print_pay_sample(args.out, index, args.sample_pay)
    return 0


def print_pay_sample(out: Path, index: dict, count: int) -> None:
    """A seeded sample of what was read as pay, with the words it was read from."""
    import random

    from jsa.feed import read_json_gz

    found = []
    for info in index["countries"].values():
        for posting in (read_json_gz(out / info["file"]) or {}).get("jobs", []):
            if posting.get("pay"):
                found.append(posting)
    random.Random(7).shuffle(found)
    print(f"\npay sample: {min(count, len(found))} of {len(found)}")
    for posting in found[:count]:
        pay = posting["pay"]
        print(f"- [{posting['country'] or '--'}] {pay['currency']} {pay['low']}–{pay['high']} / {pay['period']}"
              f"{' (period guessed)' if pay['period_inferred'] else ''} = €{pay['annual_low_eur']}–{pay['annual_high_eur']}"
              f" [{pay['source']}] « {pay['snippet'][:150]} »")


def write_report(path: Path, index: dict, sources: dict) -> None:
    """What a maintainer reads in the run: the totals, then every board that did not answer with roles."""
    lines = ["## Feed", "", *(f"- {line}" for line in summary(index)), "",
             "| Country | Postings | With pay | With text | Size |", "|---|---:|---:|---:|---:|"]
    for code, info in sorted(index["countries"].items(), key=lambda kv: -kv[1]["jobs"]):
        lines.append(f"| {code} | {info['jobs']} | {info['with_pay']} | {info['with_text']} | {info['bytes'] // 1024} KB |")
    problems = [b for b in sources["boards"] if b["state"] != "ok"]
    if problems:
        lines += ["", "| Board | State | Error |", "|---|---|---|"]
        lines += [f"| {b['board']} | {b['state']} | {b['error'].replace('|', '/')[:160]} |" for b in problems]
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
