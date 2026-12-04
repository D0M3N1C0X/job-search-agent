"""Shared by every command: opening the workspace, colour, and constants."""

from __future__ import annotations

import argparse
import functools
import json
import sys
from typing import Callable

from .. import config
from ..store import Store


GREEN, YELLOW, RED, DIM, BOLD, OFF = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"


# Longest a bulk write may hold SQLite's single write lock before yielding it.
WRITE_SLICE = 0.5


# Boards fetched at once. Each is a different company's server; eight keeps
# a run of hundreds of boards to minutes without leaning on any one of them.
FETCH_WORKERS = 8


Command = Callable[[argparse.Namespace, config.Config, Store], int]


def emit_json(data: object) -> None:
    """Data for another program on stdout, and nothing else there: `jsa top --json | jq ...` must parse."""
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def say(text: str, *, as_json: bool = False) -> None:
    """A message for the person. With --json it goes to stderr, so stdout stays machine-readable."""
    print(text, file=sys.stderr if as_json else sys.stdout)


def with_workspace(fn: Command) -> Callable[[argparse.Namespace], int]:
    """Open the workspace for a command, and close it however the command ends.

    Commands return early all over the place — no such job, nothing above the
    threshold, a bad status — and every one of those paths used to leak the
    SQLite handle with whatever transaction was open on it. A decorator closes
    it on the way out, including when an exception is on its way up.
    """
    @functools.wraps(fn)
    def wrapper(args: argparse.Namespace) -> int:
        cfg = config.load(args.home)
        store = Store(cfg.db_path)
        try:
            return fn(args, cfg, store)
        finally:
            store.close()

    return wrapper


def colour(text: str, code: str) -> str:
    return text if not sys.stdout.isatty() else f"{code}{text}{OFF}"


def verdict_colour(verdict: str) -> str:
    return {"pass": GREEN, "review": YELLOW}.get(verdict, RED)


INSTALLER = "https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/install.sh"


WORKSPACE_HELP = "where to write it (default: the workspace every other command reads — see --home)"


ISSUES = "https://github.com/D0M3N1C0X/job-search-agent/issues"
