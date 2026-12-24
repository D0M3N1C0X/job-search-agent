"""`jsa mcp`: the public feed inside an AI assistant."""

from __future__ import annotations

import argparse
import sys

from ..mcp import start

GUIDE = "https://github.com/D0M3N1C0X/job-search-agent/blob/main/docs/assistants.md"


def cmd_mcp(args: argparse.Namespace) -> int:
    if sys.stdin.isatty():
        print("This command is started by an AI assistant, which then talks to it: there is nothing to type here.\n"
              f"How to add it to yours: {GUIDE}", file=sys.stderr)
        return 0
    start(args.site)
    return 0
