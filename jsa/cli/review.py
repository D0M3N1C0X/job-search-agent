"""Reading the results: top, show, evaluate, stats, dashboard, export."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from .. import config
from ..feedback import Feedback
from ..freshness import signals
from ..models import CLOSED_STATUSES, STATUSES
from ..pay import extract_pay
from ..score import SCORER_VERSION, explain, score_all
from ..store import Store
from ..util import (safe_url,
                   spreadsheet_safe)
from .common import BOLD, RED, YELLOW, colour, emit_json, say, verdict_colour, with_workspace

# Left out of `top --json`: the full text and the raw payload. `show --json` has both.
_HEAVY = ("description", "raw")


@with_workspace
def cmd_top(args: argparse.Namespace, cfg: config.Config,
            store: Store) -> int:
    rows = store.best_scores(
        min_score=args.min_score, track=args.track, limit=args.limit,
        include_closed=args.include_closed, include_applied=not args.new_only,
        include_rejected=args.include_rejected,
    )
    if args.json:
        emit_json([{k: v for k, v in row.items() if k not in _HEAVY} for row in rows])
    if not rows:
        say("Nothing above the threshold. Try --min-score 40 or fetch more sources.", as_json=args.json)
        return 0
    if args.json:
        return 0
    print(f"{'ID':<10}{'FIT':<5}{'VERDICT':<9}{'TRACK':<17}{'COMPANY':<24}"
          f"{'ROLE':<42}{'LOCATION':<22}STATUS")
    print("-" * 146)
    for row in rows:
        gates = row["breakdown"].get("gates") or []
        note = f"gated: {gates[0]['reason']}" if gates else (row["app_status"] or "")
        print(
            f"{row['id'][:8]:<10}{row['score']:<5}"
            f"{colour(row['verdict'], verdict_colour(row['verdict'])):<9}"
            f"{row['track']:<17}{row['company'][:22]:<24}{row['title'][:40]:<42}"
            f"{(row['location'] or '')[:20]:<22}{note}"
        )
    hidden = "" if args.include_rejected else " Rejected jobs hidden (--include-rejected to see them)."
    print(f"\n{len(rows)} shown.{hidden} `jsa show <ID>` for the full breakdown.")
    return 0


@with_workspace
def cmd_show(args: argparse.Namespace, cfg: config.Config,
             store: Store) -> int:
    job = store.get_job(args.job_id)
    if job is None:
        say(f"No job matching {args.job_id!r}", as_json=args.json)
        return 1
    feedback = Feedback.from_store(store, cfg.profile)
    mark = store.feedback().get(job.id, "")
    if args.json:
        row = job.to_row()
        row["raw"] = job.raw
        pay = extract_pay(job)
        emit_json({
            "job": row,
            "pay": pay.to_dict() if pay else None,
            "freshness": signals(job, reopened=store.reopen_counts().get(job.id, 0)),
            "scores": [{"track": s.track, "score": s.score, "verdict": s.verdict, "breakdown": s.breakdown}
                       for s in score_all(job, cfg.profile, cfg.tracks, feedback)],
            "feedback": mark,
            "application": store.application(job.id),
        })
        return 0
    print(f"{colour(job.title, BOLD)}  —  {job.company}")
    print(f"{job.location or 'location n/a'} · {job.remote} · {job.source} · first seen {job.first_seen[:10]}")
    print(job.url)
    if job.closed_at:
        print(colour(f"CLOSED (no longer listed as of {job.closed_at[:10]})", RED))
    pay = extract_pay(job)
    if pay:
        year = ""
        if not (pay.currency == "EUR" and pay.period == "year") and pay.annual_low_eur:
            high = f"–{pay.annual_high_eur:,}" if pay.annual_high_eur and pay.annual_high_eur != pay.annual_low_eur else ""
            year = f"  (≈ €{pay.annual_low_eur:,}{high} a year)"
        guess = "  period estimated from the figure" if pay.period_inferred else ""
        print(f"Pay: {pay.label()}{year}{guess}  [{pay.source}]")
    fresh = signals(job, reopened=store.reopen_counts().get(job.id, 0))
    if fresh["age_days"] is not None:
        notes = {"reposted": f"reposted {fresh['reopened']} times", "evergreen": "reads as a talent pool, not a vacancy",
                 "agency": "an agency, employer not named"}
        flags = "; ".join(notes[f] for f in fresh["flags"])
        line = f"Age: {fresh['age_days']} days ({fresh['label']})" + (f" · {flags}" if flags else "")
        print(colour(line, YELLOW) if fresh["flags"] or fresh["label"] == "old" else line)
    if mark:
        print({"more": "You marked it: more like this.", "less": "You marked it: not for me."}[mark])
    print()
    for score in score_all(job, cfg.profile, cfg.tracks, feedback):
        print(explain(score))
    application = store.application(job.id)
    if application:
        print(f"\nApplication: {application['status']} (updated {application['last_update'][:10]})")
        if application.get("notes"):
            print(f"  {application['notes']}")
    if args.description:
        print("\n" + "-" * 70)
        print(job.description[:args.description])
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    """How often the scorer is right: on the labelled postings, or on your own decisions."""
    from .. import evaluate

    if args.mine:
        cfg = config.load(args.home)
        with Store(cfg.db_path) as store:
            best = {row["job_id"]: (row["score"], row["verdict"]) for row in store.db.execute(
                """SELECT s.job_id, s.score, s.verdict FROM scores s
                   WHERE s.score = (SELECT MAX(s2.score) FROM scores s2 WHERE s2.job_id = s.job_id)
                   GROUP BY s.job_id""")}
            stats = evaluate.own_decisions(store.applications(), best)
        print(json.dumps(stats, indent=2) if args.json else evaluate.report_own(stats))
        return 0

    # The labels were written for the example candidate, so the example profile scores them.
    example = config.load(config.example_home())
    postings = evaluate.load_postings(config.BENCHMARK_PATH)
    if args.set != "all":
        postings = [p for p in postings if p.get("set") == args.set]
    rows = evaluate.benchmark(postings, example.profile, example.tracks)
    if args.json:
        print(json.dumps(evaluate.summarise(rows), indent=2))
    else:
        print(colour(f"Scorer {SCORER_VERSION} on the {args.set} postings, example profile", BOLD))
        print(evaluate.report(rows, misses=not args.quiet))
    return 0


@with_workspace
def cmd_stats(args: argparse.Namespace, cfg: config.Config,
              store: Store) -> int:
    from ..dashboard import funnel_stats

    counts = store.counts()
    stats = funnel_stats(store)
    if args.json:
        emit_json({"pipeline": counts, "funnel": stats})
        return 0
    print(f"{colour('Pipeline', BOLD)}")
    for key, value in counts.items():
        print(f"  {key:<16}{value}")
    print(f"\n{colour('Funnel', BOLD)}")
    for status in STATUSES:
        n = stats["by_status"].get(status, 0)
        if n:
            print(f"  {status:<16}{n}")
    if stats["response_rate"] is not None:
        print(f"\n  response rate   {stats['response_rate']:.0%} "
              f"({stats['responded']}/{stats['submitted']} submitted)")
    if stats["median_response_days"] is not None:
        print(f"  median reply    {stats['median_response_days']} days")
    for track, data in sorted(stats["by_track"].items()):
        print(f"  {track:<16}{data['submitted']} sent · {data['responded']} replies")
    return 0


@with_workspace
def cmd_dashboard(args: argparse.Namespace, cfg: config.Config,
                  store: Store) -> int:
    from ..dashboard import build_dashboard

    out = Path(args.out or (cfg.output_dir / "dashboard.html"))
    build_dashboard(store, cfg, out)
    print(f"Dashboard written to {out}")
    return 0


@with_workspace
def cmd_export(args: argparse.Namespace, cfg: config.Config,
               store: Store) -> int:
    history = store.application_history()
    rows = []
    for row in store.applications():
        h = history.get(row["job_id"], {})
        # Where the application got to and how it ended, the two columns a funnel needs. An application
        # tracked before status events existed falls back to its current status.
        stage = h.get("furthest_stage") or (row["status"] if row["status"] not in CLOSED_STATUSES else None)
        outcome = row["status"] if row["status"] in CLOSED_STATUSES else "open"
        rows.append({**row, "furthest_stage": stage or "", "outcome": outcome,
                     "first_reply_at": h.get("first_reply_at") or ""})
    out = Path(args.out or (cfg.output_dir / "applications.csv"))
    out.parent.mkdir(parents=True, exist_ok=True)
    # The first eleven columns are the ones this file always had; the rest are for the funnel check at
    # d0m3n1c0x.github.io/recruiting-funnel-analytics/tool/job-search.html, which reads the file in the browser.
    fields = ["company", "title", "location", "track", "status", "channel",
              "created_at", "submitted_at", "last_update", "url", "notes",
              "furthest_stage", "outcome", "first_reply_at", "source", "country"]
    # Titles, companies and notes come from feeds and people; a cell starting
    # with = + - or @ is a formula to a spreadsheet, and the URL may predate
    # the check in Job. The file is for reading, so it gets neither.
    safe = [{**{k: spreadsheet_safe(v) for k, v in row.items()}, "url": safe_url(row.get("url"))}
            for row in rows]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(safe)
    print(f"{len(rows)} applications → {out}")
    return 0
