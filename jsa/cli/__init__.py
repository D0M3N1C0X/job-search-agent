"""Command line interface: `python3 -m jsa <command>`.

One module per area of work, re-exported here so `jsa.cli.cmd_fetch` and friends keep working;
`parser` maps each command name to the function that runs it."""

from __future__ import annotations

import sys

from .. import config
from ..config import ConfigError
from ..sources import ats as ats_sources
from ..util import FetchError, setup_logging
from .applications import cmd_apply, cmd_autoprepare, cmd_brief, cmd_daily, cmd_docs, cmd_due, cmd_feedback, cmd_next, cmd_notify, cmd_status
from .assistant import cmd_mcp
from .common import BOLD, DIM, FETCH_WORKERS, GREEN, INSTALLER, ISSUES, OFF, RED, WORKSPACE_HELP, WRITE_SLICE, YELLOW, colour, verdict_colour, with_workspace
from .occupations import cmd_occupations
from .parser import build_parser
from .pipeline import TROUBLE_AFTER, board_trouble, cmd_add, cmd_enrich, cmd_fetch, cmd_probe, cmd_reindex, cmd_run, cmd_score, fetch_feeds, record_trouble, warn_about
from .review import cmd_dashboard, cmd_evaluate, cmd_export, cmd_show, cmd_stats, cmd_top
from .workspace import cmd_cv, cmd_demo, cmd_doctor, cmd_import, cmd_init, cmd_install, cmd_serve, cmd_setup, cmd_uninstall, cmd_update, cmd_where

__all__ = [
    "BOLD",
    "ConfigError",
    "DIM",
    "FETCH_WORKERS",
    "FetchError",
    "GREEN",
    "INSTALLER",
    "ISSUES",
    "OFF",
    "RED",
    "TROUBLE_AFTER",
    "WORKSPACE_HELP",
    "WRITE_SLICE",
    "YELLOW",
    "ats_sources",
    "board_trouble",
    "build_parser",
    "cmd_add",
    "cmd_apply",
    "cmd_autoprepare",
    "cmd_brief",
    "cmd_cv",
    "cmd_daily",
    "cmd_dashboard",
    "cmd_demo",
    "cmd_docs",
    "cmd_doctor",
    "cmd_due",
    "cmd_enrich",
    "cmd_evaluate",
    "cmd_export",
    "cmd_feedback",
    "cmd_fetch",
    "cmd_import",
    "cmd_init",
    "cmd_install",
    "cmd_mcp",
    "cmd_next",
    "cmd_notify",
    "cmd_occupations",
    "cmd_probe",
    "cmd_reindex",
    "cmd_run",
    "cmd_score",
    "cmd_serve",
    "cmd_setup",
    "cmd_show",
    "cmd_stats",
    "cmd_status",
    "cmd_top",
    "cmd_uninstall",
    "cmd_update",
    "cmd_where",
    "colour",
    "config",
    "fetch_feeds",
    "main",
    "record_trouble",
    "verdict_colour",
    "warn_about",
    "with_workspace",
]


def main(argv: list[str] | None = None) -> int:
    """Run a command, and make sure a failure reads like a sentence.

    A stack trace tells you where the code was standing; it almost never tells
    you what to do. Everything expected is caught and explained here, and
    anything unexpected still says which command failed and how to report it.
    """
    args = build_parser().parse_args(argv)
    setup_logging(args.verbose)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except BrokenPipeError:  # `jsa top | head` is a normal thing to do
        return 0
    except ConfigError as exc:
        print(f"\n{colour('Cannot read your workspace', BOLD)}\n", file=sys.stderr)
        print(exc.render(), file=sys.stderr)
        return 2
    except FetchError as exc:
        print(f"\n{colour('A source could not be reached', BOLD)}\n", file=sys.stderr)
        print(f"{exc}\n", file=sys.stderr)
        print("If you are online and this persists, the board may have changed shape.\n"
              f"Please report it: {ISSUES}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"\n{colour('A file could not be read or written', BOLD)}\n", file=sys.stderr)
        print(f"{exc}", file=sys.stderr)
        return 4
    except Exception as exc:  # noqa: BLE001 - the point is that nothing escapes raw
        if args.verbose:
            raise
        print(f"\n{colour(f'`jsa {args.command}` hit an unexpected problem', BOLD)}\n",
              file=sys.stderr)
        print(f"  {type(exc).__name__}: {exc}\n", file=sys.stderr)
        print(f"Run the same command with -v for the full detail.\n"
              f"If it looks like a bug, please report it: {ISSUES}", file=sys.stderr)
        return 1
