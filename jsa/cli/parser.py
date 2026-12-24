"""The argument parser: every command, its options, and the function that runs it."""

from __future__ import annotations

import argparse
from .. import __version__
from ..models import STATUSES
from ..public_site import SITE
from .applications import cmd_apply, cmd_autoprepare, cmd_brief, cmd_daily, cmd_docs, cmd_due, cmd_feedback, cmd_next, cmd_notify, cmd_status
from .assistant import cmd_mcp
from .common import WORKSPACE_HELP
from .occupations import cmd_occupations
from .pipeline import cmd_add, cmd_enrich, cmd_fetch, cmd_probe, cmd_reindex, cmd_run, cmd_score
from .review import cmd_dashboard, cmd_evaluate, cmd_export, cmd_show, cmd_stats, cmd_top
from .workspace import cmd_cv, cmd_demo, cmd_doctor, cmd_import, cmd_init, cmd_install, cmd_serve, cmd_setup, cmd_uninstall, cmd_update, cmd_where


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jsa", description="job-search-agent — find, score, apply, track.")
    parser.add_argument("--version", action="version", version=f"job-search-agent {__version__}")
    parser.add_argument("--home", help="profile directory (default: $JSA_HOME, else ./profile "
                                       "in a clone or ~/.jsa when installed; `jsa where` shows it)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="fetch, enrich, score and refresh the dashboard — the daily command")
    p.add_argument("--source", choices=["all", "ats", "feeds", "linkedin", "mailbox"], default="all")
    p.add_argument("--min-score", type=int, default=65, help="threshold for the shortlist it prints")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--pages", type=int, default=2)
    p.add_argument("--fast", action="store_true", help="skip LinkedIn description fetches")
    p.add_argument("--cache-ttl", type=int, default=900)
    p.add_argument("--enrich-min-score", type=int, default=30)
    p.add_argument("--enrich-limit", type=int, default=120)
    p.add_argument("--rescore", action="store_true")
    p.add_argument("--serve", action="store_true", help="open the editable dashboard when done")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("serve", help="editable dashboard on localhost (writes back to the database)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("demo", help="see it working on synthetic data, without fetching anything")
    p.add_argument("--count", type=int, default=90, help="how many synthetic postings to generate")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--no-serve", action="store_true", help="build the workspace and stop")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("install", help="put the dashboard in the Dock as a macOS app")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--login", action="store_true", help="also keep the server running from login")
    p.add_argument("--daily", metavar="HH:MM[,HH:MM…]",
                   help="also run the pipeline every day at these times and notify if it matters")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("update", help="bring the code up to date (your profile is never touched)")
    p.add_argument("--check", action="store_true", help="only say whether a newer version exists")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("uninstall", help="remove the app and the login agent")
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser("doctor", help="check the setup and explain anything wrong")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--offline", action="store_true", help="skip the network check")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("where", help="where everything lives and whether the dashboard is up")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_where)

    p = sub.add_parser("init", help="create a profile workspace from the example")
    p.add_argument("path", nargs="?", help=WORKSPACE_HELP)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("import", help="build your profile from a CV you already have")
    p.add_argument("cv", help="path to a .docx, .pdf or .txt CV")
    p.add_argument("path", nargs="?", help=WORKSPACE_HELP)
    p.add_argument("--force", action="store_true", help="overwrite an existing profile")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("setup", help="build your profile by answering questions")
    p.add_argument("path", nargs="?", help=WORKSPACE_HELP)
    p.add_argument("--force", action="store_true", help="overwrite an existing profile")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("occupations", help="what your CV points to, in the EU's list of occupations (ESCO)")
    p.add_argument("title", nargs="?", help="a job title to look up instead, in any EU language")
    p.add_argument("--add", action="append", metavar="CODE",
                   help="write a track for this ESCO occupation into tracks.json (repeatable)")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    p.set_defaults(func=cmd_occupations)

    p = sub.add_parser("mcp", help="search the public feed from an AI assistant (Model Context Protocol)")
    p.add_argument("--site", default=SITE, help="where the feed is read from (default: the project's site)")
    p.set_defaults(func=cmd_mcp)

    p = sub.add_parser("probe", help="discover which ATS a company uses")
    p.add_argument("handles", nargs="+", help="candidate board slugs, e.g. revolut monzo")
    p.add_argument("--provider", action="append", help="restrict to one provider")
    p.add_argument("--add", action="store_true", help="add hits to the watchlist")
    p.add_argument("--company", help="display name when adding")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("fetch", help="pull jobs from every configured source")
    p.add_argument("--source", choices=["all", "ats", "feeds", "linkedin", "mailbox"], default="all")
    p.add_argument("--company", help="only boards whose company name contains this")
    p.add_argument("--no-catalogue", action="store_true",
                   help="only your own watchlist, not the shared employer catalogue")
    p.add_argument("--pages", type=int, default=2, help="LinkedIn pages per query")
    p.add_argument("--fast", action="store_true", help="skip LinkedIn description fetches")
    p.add_argument("--cache-ttl", type=int, default=900)
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("score", help="score jobs against every track")
    p.add_argument("--rescore", action="store_true", help="re-score everything, not just new jobs")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("reindex", help="recompute country/remote on stored jobs")
    p.set_defaults(func=cmd_reindex)

    p = sub.add_parser("enrich", help="fetch descriptions for promising postings, then rescore")
    p.add_argument("--min-score", type=int, default=30, help="title-only score needed to spend a request")
    p.add_argument("--limit", type=int, default=120)
    p.set_defaults(func=cmd_enrich)

    p = sub.add_parser("top", help="ranked shortlist")
    p.add_argument("--min-score", type=int, default=60)
    p.add_argument("--track")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--new-only", action="store_true", help="hide jobs already in the tracker")
    p.add_argument("--include-closed", action="store_true")
    p.add_argument("--include-rejected", action="store_true",
                   help="also show jobs a hard gate rejected")
    p.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    p.set_defaults(func=cmd_top)

    p = sub.add_parser("show", help="full score breakdown for one job")
    p.add_argument("job_id")
    p.add_argument("--description", type=int, nargs="?", const=2000, default=0,
                   help="also print the first N characters of the posting")
    p.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("add", help="add a posting by hand")
    p.add_argument("--company", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--url")
    p.add_argument("--location")
    p.add_argument("--text", help="posting text")
    p.add_argument("--file", help="file containing the posting text")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("notify", help="send the daily round to your phone (Telegram)")
    p.add_argument("action", choices=["telegram", "test", "off"], nargs="?", default="telegram")
    p.set_defaults(func=cmd_notify)

    p = sub.add_parser("daily", help="run the pipeline and notify only if it matters")
    p.add_argument("--min-score", type=int, default=75)
    p.add_argument("--source", choices=["all", "ats", "linkedin", "mailbox"], default="ats")
    p.add_argument("--no-fetch", action="store_true", help="summarise what is already stored")
    p.add_argument("--quiet", action="store_true", help="write the digest, send no notification")
    p.add_argument("--no-prepare", action="store_true", help="do not prepare any packets this run")
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("apply", help="one command: documents, packet and form helper")
    p.add_argument("job_id")
    p.add_argument("--track")
    p.add_argument("--overlay", help="a tailored overlay, if you wrote one")
    p.add_argument("--no-open", action="store_true", help="do not open anything")
    p.add_argument("--generated-cv", action="store_true",
                   help="build the CV from the profile even if you attached your own")
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("cv", help="your own CVs: which one is attached for which postings")
    cv_sub = p.add_subparsers(dest="action")
    for name, text in (("add", "attach a CV for a track or a company"),
                       ("remove", "stop attaching it")):
        q = cv_sub.add_parser(name, help=text)
        if name == "add":
            q.add_argument("file", help="a .pdf or .docx")
        which = q.add_mutually_exclusive_group(required=True)
        which.add_argument("--track", help="a positioning track id (see `jsa cv`)")
        which.add_argument("--company", help="a company it was written for")
    cv_sub.add_parser("list", help="what is attached for what (the default)")
    p.set_defaults(func=cmd_cv)

    p = sub.add_parser("autoprepare",
                       help="let `jsa daily` prepare the best packets on its own, up to a weekly cap")
    p.add_argument("--min-score", type=int)
    p.add_argument("--per-week", type=int)
    p.add_argument("--off", action="store_true")
    p.set_defaults(func=cmd_autoprepare)

    p = sub.add_parser("next", help="the single next thing to do")
    p.add_argument("--min-score", type=int, default=70)
    p.add_argument("--skip-ready", action="store_true",
                   help="ignore packets already prepared and pick a new posting")
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("brief", help="dump everything needed to tailor an application (JSON)")
    p.add_argument("job_id")
    p.add_argument("--track")
    p.add_argument("--out")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("docs", help="generate CV (+ cover letter) for a job")
    p.add_argument("job_id")
    p.add_argument("--overlay", help="tailoring overlay JSON")
    p.add_argument("--track")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("status", help="move an application along the funnel")
    p.add_argument("job_id")
    p.add_argument("status", choices=STATUSES)
    p.add_argument("--note")
    p.add_argument("--channel")
    p.add_argument("--next-action")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("feedback", help="mark a posting 'more like this' or 'not for me'")
    p.add_argument("job_id")
    p.add_argument("mark", choices=["more", "less", "clear"],
                   help="more: more like this · less: not for me · clear: take the mark back")
    p.set_defaults(func=cmd_feedback)

    p = sub.add_parser("due", help="what needs a follow-up")
    p.set_defaults(func=cmd_due)

    p = sub.add_parser("stats", help="pipeline and funnel numbers")
    p.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("evaluate", help="how often the scorer is right, measured")
    p.add_argument("--mine", action="store_true",
                   help="against your own decisions: what you pursued and what you dismissed")
    p.add_argument("--set", choices=["all", "development", "held-out"], default="held-out",
                   help="which labelled postings (default: the ones the rules were never tuned on)")
    p.add_argument("--quiet", action="store_true", help="the summary only, without the postings scored differently")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("dashboard", help="export the dashboard as a static HTML file")
    p.add_argument("--out")
    p.set_defaults(func=cmd_dashboard)

    p = sub.add_parser("export", help="applications as CSV")
    p.add_argument("--out")
    p.set_defaults(func=cmd_export)

    return parser
