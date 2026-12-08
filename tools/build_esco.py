"""Read ESCO from the European Commission's web service, then pack it for the matcher.

    python3 tools/build_esco.py crawl --out esco-dump.json.gz       # needs network; GitHub Actions runs it
    python3 tools/build_esco.py pack --dump esco-dump.json.gz --out jsa/data/esco

`crawl` exits 1 when it read too little to be used; the dump is written all the
same, so the run shows what came back. `pack` is offline.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.esco_build import LANGUAGES, VERSION, Crawl, CrawlError, pack  # noqa: E402
from jsa.feed import read_json_gz, write_json_gz  # noqa: E402
from jsa.util import http_json, setup_logging, today  # noqa: E402


def crawl(args: argparse.Namespace) -> int:
    run = Crawl(fetch=lambda url: http_json(url, timeout=60, retries=4), version=args.version)
    status = 0
    try:
        run.run()
    except CrawlError as exc:
        print(f"esco: {exc}", file=sys.stderr)
        status = 1
    problems = run.check()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    size = write_json_gz(args.out, run.dump(today()))
    print(f"{len(run.groups)} ISCO groups, {len(run.occupations)} occupations, {len(run.skills)} skills; "
          f"{run.calls} calls ({run.batch} per call), {len(run.errors)} failed; {size // 1024} KB -> {args.out}")
    for warning in run.warnings:
        print(f"warning: {warning}")
    for error in run.errors[:10]:
        print(f"failed: {error[:200]}")
    for kind, sample in sorted(run.samples.items()):
        print(f"\n--- first {kind} response ---\n{sample}")
    named = {lang: sum(1 for o in run.occupations.values() if o["labels"].get(lang)) for lang in LANGUAGES}
    print("\noccupations named per language: " + ", ".join(f"{k} {v}" for k, v in named.items()))
    for problem in problems:
        print(f"esco: {problem}", file=sys.stderr)
    if args.report:
        with args.report.open("a", encoding="utf-8") as handle:
            handle.write(f"## ESCO crawl\n\n- {len(run.groups)} ISCO groups, {len(run.occupations)} occupations, "
                         f"{len(run.skills)} skills\n- {run.calls} calls, {len(run.errors)} failed\n"
                         + "".join(f"- **{p}**\n" for p in problems + run.warnings))
    return 1 if problems else status


def pack_dump(args: argparse.Namespace) -> int:
    dump = read_json_gz(args.dump)
    if not isinstance(dump, dict) or not dump.get("occupations"):
        print(f"esco: {args.dump} is not a crawl dump", file=sys.stderr)
        return 1
    languages = args.languages.split(",") if args.languages else LANGUAGES
    index = pack(dump, args.out, languages)
    print(f"{index['counts']} -> {args.out}")
    for name, size in sorted(index["files"].items()):
        print(f"  {name:<22} {size // 1024:>6} KB")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-v", "--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("crawl", help="read the web service into one dump")
    one.add_argument("--out", type=Path, required=True)
    one.add_argument("--version", default=VERSION, help=f"ESCO version to ask for (default {VERSION})")
    one.add_argument("--report", type=Path, help="append a Markdown summary here (the workflow's step summary)")
    two = commands.add_parser("pack", help="shape a dump into the matcher's files")
    two.add_argument("--dump", type=Path, required=True)
    two.add_argument("--out", type=Path, required=True)
    two.add_argument("--languages", help="comma-separated language codes (default: all 28)")
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    return crawl(args) if args.command == "crawl" else pack_dump(args)


if __name__ == "__main__":
    sys.exit(main())
