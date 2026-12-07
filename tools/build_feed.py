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
from jsa.feed import FeedError, build, summary  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--limit", type=int, help="read only the first N boards of the catalogue")
    parser.add_argument("--boards", help="comma-separated provider/handle pairs to read instead")
    parser.add_argument("--report", type=Path, help="append a Markdown report here (the workflow's step summary)")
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
        index = build(args.out, boards, previous=args.previous)
    except FeedError as exc:
        print(f"feed: {exc}", file=sys.stderr)
        if args.report:
            with args.report.open("a", encoding="utf-8") as handle:
                handle.write(f"## Feed not published\n\n{exc}\n")
        return 1
    for line in summary(index):
        print(line)
    if args.report:
        write_report(args.report, index, json.loads((args.out / "sources.json").read_text(encoding="utf-8")))
    return 0


def write_report(path: Path, index: dict, sources: dict) -> None:
    """What a maintainer reads in the run: the totals, then every board that did not answer with roles."""
    lines = ["## Feed", "", *(f"- {line}" for line in summary(index)), "",
             "| Country | Postings | With pay | Size |", "|---|---:|---:|---:|"]
    for code, info in sorted(index["countries"].items(), key=lambda kv: -kv[1]["jobs"]):
        lines.append(f"| {code} | {info['jobs']} | {info['with_pay']} | {info['bytes'] // 1024} KB |")
    problems = [b for b in sources["boards"] if b["state"] != "ok"]
    if problems:
        lines += ["", "| Board | State | Error |", "|---|---|---|"]
        lines += [f"| {b['board']} | {b['state']} | {b['error'].replace('|', '/')[:160]} |" for b in problems]
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
