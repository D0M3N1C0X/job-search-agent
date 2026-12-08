"""Finding and scoring postings: probe, fetch, score, reindex, enrich, add, run."""

from __future__ import annotations

import argparse
import time
import json
from typing import Any, Callable
import os
from pathlib import Path
from .. import config
from ..feedback import Feedback
from ..models import Job
from ..score import explain, score_all
from ..sources import ats as ats_sources
from ..sources import feeds, linkedin, mailbox
from ..store import Store
from ..util import (FetchError, decode_entities, log, read_json, today, write_json)
from .common import BOLD, DIM, FETCH_WORKERS, GREEN, RED, WRITE_SLICE, YELLOW, colour, with_workspace
from .review import cmd_top


def cmd_probe(args: argparse.Namespace) -> int:
    """Find which ATS a company uses, without guessing."""
    for handle in args.handles:
        hits = ats_sources.probe(handle, args.provider)
        if not hits:
            print(f"{handle:<28} {colour('no board found', DIM)}")
            continue
        for provider, count in hits:
            print(f"{handle:<28} {colour(provider, GREEN):<22} {count} open roles")
            if args.add:
                _watchlist_add(args, handle, provider, count)
    return 0


def _watchlist_add(args: argparse.Namespace, handle: str, provider: str, count: int) -> None:
    cfg = config.load(args.home)
    path = cfg.home / "watchlist.json"
    data = read_json(path) if path.exists() else {"companies": []}
    company = args.company or handle.replace("-", " ").title()
    entry = {"company": company, "provider": provider, "handle": handle, "verified": today(), "open_roles": count}
    data["companies"] = [c for c in data["companies"]
                         if not (c["provider"] == provider and c["handle"] == handle)]
    data["companies"].append(entry)
    data["companies"].sort(key=lambda c: c["company"].lower())
    write_json(path, data)
    print(f"  added to watchlist: {company} ({provider}/{handle})")


TROUBLE_AFTER = 3  # rounds in a row before a watchlist board is reported broken


def board_trouble(cfg: config.Config, store: Store, entry: dict[str, Any], *,
                  probe: Callable[..., Any] | None = None) -> str:
    """A watchlist board that failed or went empty: find where it moved, else count the rounds.

    Companies change ATS without notice; the old board then answers 404, or 200
    with nothing in it. When exactly one other provider answers under the same
    handle, the watchlist entry is moved there, and the next round reads it.
    Otherwise the rounds are counted, and from TROUBLE_AFTER on the board is
    listed in the `boards:trouble` meta, which a front end can turn into one
    message. Probing costs a request per provider, so it runs on the first bad
    round, on the third and then every ninth, not on each.
    """
    if probe is None:
        probe = ats_sources.probe if os.environ.get("JSA_REPAIR") != "off" else (lambda handle: [])
    key = f"trouble:{entry['provider']}:{entry['handle']}"
    rounds = int(store.get_meta(key) or 0) + 1
    store.set_meta(key, str(rounds))
    if rounds in (1, TROUBLE_AFTER) or rounds % 9 == 0:
        hits = [h for h in probe(entry["handle"]) if h[0] != entry["provider"]]
        if len(hits) == 1:
            provider, count = hits[0]
            path = cfg.home / "watchlist.json"
            data = read_json(path) if path.exists() else {"companies": []}
            for c in data["companies"]:
                if c.get("provider") == entry["provider"] and c.get("handle") == entry["handle"]:
                    c.update(provider=provider, verified=today(), open_roles=count, moved_from=entry["provider"])
            write_json(path, data)
            store.set_meta(key, "")
            return f"moved to {provider} ({count} open) — watchlist updated"
    return f"{rounds} round{'s' if rounds > 1 else ''} in a row"


def record_trouble(store: Store, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The watchlist boards broken for TROUBLE_AFTER rounds or more, saved for the front ends."""
    broken = []
    for e in entries:
        if e.get("catalogue"):
            continue
        rounds = int(store.get_meta(f"trouble:{e['provider']}:{e['handle']}") or 0)
        if rounds >= TROUBLE_AFTER:
            broken.append({"company": e["company"], "provider": e["provider"], "handle": e["handle"],
                           "rounds": rounds})
    store.set_meta("boards:trouble", json.dumps(broken))
    return broken


def warn_about(cfg: config.Config) -> None:
    for warning in cfg.warnings:
        print(colour(f"note: {warning}", YELLOW))


def fetch_feeds(cfg: config.Config, store: Store, totals: dict[str, int], *, cache_ttl: int = 900) -> None:
    """Arbeitnow and Adzuna: many employers in one feed, kept only where a track and a country match."""
    search = cfg.profile.get("search", {})
    terms = feeds.title_terms(cfg.tracks)
    countries = cfg.profile.get("preferences", {}).get("countries_allowed") or []
    runs: list[tuple[str, str, Any]] = []
    if search.get("arbeitnow", True):
        runs.append(("Arbeitnow", "arbeitnow", lambda: feeds.arbeitnow(
            pages=int(search.get("arbeitnow_pages", 3)), terms=terms, countries=countries,
            cache_dir=cfg.cache_dir, cache_ttl=cache_ttl, retries=2)))
    if search.get("adzuna"):
        def adzuna_run() -> tuple[list[Job], int]:
            app_id, app_key = feeds.adzuna_keys(cfg.home)
            return feeds.adzuna(queries=search["adzuna"], app_id=app_id, app_key=app_key,
                                terms=terms, countries=countries, cache_dir=cfg.cache_dir,
                                cache_ttl=cache_ttl, retries=2)
        runs.append(("Adzuna", "adzuna", adzuna_run))
    for name, source, run in runs:
        try:
            found, read = run()
        except feeds.MissingKey as exc:
            print(f"{name:<32} {source:<16} " + colour(f"skipped — {exc}"[:120], YELLOW))
            continue
        except Exception as exc:  # noqa: BLE001 - a feed is one source among many
            totals["failed"] += 1
            reason = str(exc).split(" -> ", 1)[-1]
            print(f"{name:<32} {source:<16} " + colour(f"failed — {type(exc).__name__}: {reason}"[:100], RED))
            continue
        counts = {"new": 0, "seen": 0}
        for job in found:
            counts[store.upsert_job(job)] += 1
        totals["new"] += counts["new"]
        totals["seen"] += counts["seen"]
        # Say how many were read, not only kept: "0 listed" from a feed that read
        # 900 postings is a filter at work, not a source that went quiet.
        print(f"{name:<32} {source:<16} {len(found):>3} listed  "
              f"{colour('+' + str(counts['new']), GREEN if counts['new'] else DIM)}"
              + colour(f"  (of {read} read, kept where a track and a country match)", DIM))


@with_workspace
def cmd_fetch(args: argparse.Namespace, cfg: config.Config,
              store: Store) -> int:
    warn_about(cfg)
    if cfg.demo:
        print(colour("Running on the bundled demo profile — `jsa init` to use your own.", YELLOW))
    wanted = args.source
    totals = {"new": 0, "seen": 0, "failed": 0, "quiet": 0}

    if wanted in ("all", "ats"):
        entries = cfg.boards()
        if args.company:
            needle = args.company.lower()
            entries = [e for e in entries if needle in e["company"].lower()]
        if getattr(args, "no_catalogue", False):
            entries = [e for e in entries if not e.get("catalogue")]
        shared = {"boards": 0, "listed": 0, "new": 0, "failed": 0}

        def fetch(entry: dict[str, Any]) -> tuple[dict[str, Any], list[Job] | None, Exception | None]:
            try:
                return entry, ats_sources.fetch_company(
                    entry, cache_dir=cfg.cache_dir, cache_ttl=args.cache_ttl), None
            except Exception as exc:  # noqa: BLE001 - one bad board must not end the run
                return entry, None, exc

        # Boards are fetched in parallel and written here, one at a time:
        # SQLite has a single writer, the network has no such limit.
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            for entry, jobs, exc in pool.map(fetch, entries):
                quietly = bool(entry.get("catalogue"))
                if exc is not None:
                    totals["failed"] += 1
                    if quietly:
                        shared["failed"] += 1
                        continue
                    # FetchError reads "<url> -> <reason>"; the company and board are
                    # already on the line, and a truncated URL used to hide the reason.
                    reason = str(exc).split(" -> ", 1)[-1]
                    print(f"{entry['company']:<32} {entry['provider']:<16} "
                          + colour(f"failed — {type(exc).__name__}: {reason}"[:100], RED))
                    print(f"{'':<49}" + colour(board_trouble(cfg, store, entry), YELLOW))
                    continue
                if jobs is None:  # fetch() returns a list whenever it returns no exception
                    continue
                # What this board listed on its last successful fetch, else what
                # `jsa probe` counted when it was added. Keyed by board, not by
                # company name: Workable, for one, names jobs after its own account.
                listed_key = f"listed:{entry['provider']}:{entry['handle']}"
                last = store.get_meta(listed_key)
                known = int(last) if last.isdigit() else entry.get("open_roles", 0)
                counts = {"new": 0, "seen": 0}
                for job in jobs:
                    counts[store.upsert_job(job)] += 1
                store.mark_closed(jobs, entry["provider"])
                store.set_meta(listed_key, str(len(jobs)))
                totals["new"] += counts["new"]
                totals["seen"] += counts["seen"]
                if quietly:
                    shared["boards"] += 1
                    shared["listed"] += len(jobs)
                    shared["new"] += counts["new"]
                    continue
                trouble = store.get_meta(f"trouble:{entry['provider']}:{entry['handle']}")
                if not jobs and (known or trouble):
                    # A board that changed shape answers 200 with nothing in it,
                    # which looks exactly like a company that stopped hiring. The
                    # summary says so once; the rounds after only count.
                    totals["quiet"] += 1 if known else 0
                    print(f"{entry['company']:<32} {entry['provider']:<16}   0 listed  "
                          + colour((f"had {known} open — " if known else "still empty — ")
                                   + board_trouble(cfg, store, entry), YELLOW))
                    continue
                if jobs and trouble:
                    store.set_meta(f"trouble:{entry['provider']}:{entry['handle']}", "")
                marker = colour(f"+{counts['new']}", GREEN) if counts["new"] else colour("+0", DIM)
                print(f"{entry['company']:<32} {entry['provider']:<16} {len(jobs):>3} listed  {marker}")
        if not args.company:  # a partial run would forget the boards it skipped
            record_trouble(store, entries)
        if shared["boards"] or shared["failed"]:
            failed = colour(f"  ({shared['failed']} did not answer)", YELLOW) if shared["failed"] else ""
            print(f"{'Shared catalogue':<32} {str(shared['boards']) + ' boards':<16} "
                  f"{shared['listed']:>3} listed  "
                  f"{colour('+' + str(shared['new']), GREEN if shared['new'] else DIM)}{failed}")

    if wanted in ("all", "linkedin"):
        queries = cfg.profile.get("search", {}).get("linkedin_queries", [])
        if queries:
            try:
                found = list(linkedin.search(queries=queries, pages=args.pages,
                                             with_descriptions=not args.fast, retries=1))
                counts = {"new": 0, "seen": 0}
                for job in found:
                    counts[store.upsert_job(job)] += 1
                totals["new"] += counts["new"]
                totals["seen"] += counts["seen"]
                print(f"{'LinkedIn (guest)':<32} {'linkedin':<16} {len(found):>3} listed  "
                      f"{colour('+' + str(counts['new']), GREEN)}")
            except Exception as exc:  # noqa: BLE001 - secondary source, best effort
                totals["failed"] += 1
                reason = str(exc).split(" -> ", 1)[-1]
                print(f"{'LinkedIn (guest)':<32} {'linkedin':<16} "
                      + colour(f"unavailable — {type(exc).__name__}: {reason}"[:100], YELLOW))

    if wanted in ("all", "feeds"):
        fetch_feeds(cfg, store, totals, cache_ttl=args.cache_ttl)

    if wanted in ("all", "mailbox"):
        try:
            found = list(mailbox.scan(path=cfg.inbox_dir))
            counts = {"new": 0, "seen": 0}
            for job in found:
                counts[store.upsert_job(job)] += 1
            totals["new"] += counts["new"]
            totals["seen"] += counts["seen"]
            print(f"{'Alert emails':<32} {'mailbox':<16} {len(found):>3} listed  "
                  f"{colour('+' + str(counts['new']), GREEN)}")
        except Exception as exc:  # noqa: BLE001 - a malformed mailbox is not fatal
            totals["failed"] += 1
            print(f"{'Alert emails':<32} "
                  f"{colour(f'unreadable — {type(exc).__name__}: {exc}'[:80], YELLOW)}")

    print()
    failed = (colour(f"{totals['failed']} sources failed", RED) if totals["failed"]
              else "0 sources failed")
    quiet = (" · " + colour(f"{totals['quiet']} boards suddenly empty", YELLOW)) if totals["quiet"] else ""
    print(f"{colour(str(totals['new']), BOLD)} new · {totals['seen']} already known · {failed}{quiet}")
    if totals["new"]:
        print(f"Next: `{config.COMMAND} score` then `{config.COMMAND} top`")
    return 0


@with_workspace
def cmd_score(args: argparse.Namespace, cfg: config.Config,
              store: Store) -> int:
    feedback = Feedback.from_store(store, cfg.profile)
    fingerprint = store.feedback_fingerprint()
    rescore = args.rescore or fingerprint != store.get_meta("scored_feedback", "0:0")
    if rescore and not args.rescore:
        print("Your marks (more like this / not for me) changed since the last scoring: rescoring every posting.")
    jobs = store.jobs() if rescore else [
        j for j in store.jobs() if not store.db.execute(
            "SELECT 1 FROM scores WHERE job_id = ?", (j.id,)).fetchone()
    ]
    verdicts = {"pass": 0, "review": 0, "reject": 0}
    # Commit on a clock, not a count. SQLite allows one writer at a time, so a
    # long batch shuts out everyone else: the dashboard saving a status, a
    # `jsa apply`, the daily run. Every 500 jobs used to mean several seconds of
    # lock, which grew past the busy timeout once a fourth track was added.
    last = time.monotonic()
    for job in jobs:
        scores = score_all(job, cfg.profile, cfg.tracks, feedback)
        for score in scores:
            store.save_score(score, commit=False)
        verdicts[scores[0].verdict] += 1
        if time.monotonic() - last > WRITE_SLICE:
            store.commit()
            last = time.monotonic()
    store.commit()
    store.set_meta("scored_feedback", fingerprint)
    print(f"Scored {len(jobs)} job(s): "
          f"{colour(str(verdicts['pass']) + ' pass', GREEN)} · "
          f"{colour(str(verdicts['review']) + ' review', YELLOW)} · "
          f"{verdicts['reject']} reject")
    return 0


@with_workspace
def cmd_reindex(args: argparse.Namespace, cfg: config.Config,
                store: Store) -> int:
    """Recompute derived fields on stored jobs.

    Country and remote-ness are inferred from free-text locations. When that
    table improves, jobs already in the database should benefit too — otherwise
    a gate fixed today only applies to postings found tomorrow. The same goes
    for descriptions stored while only a dozen HTML entities were decoded: a
    posting that still reads "M&uuml;nchen" is cleaned here, not on refetch.
    """
    cleaned = 0
    stale = store.db.execute("SELECT id, description FROM jobs WHERE description LIKE '%&%;%'").fetchall()
    for row in stale:
        text = decode_entities(row["description"])
        if text != row["description"]:
            store.db.execute("UPDATE jobs SET description = ? WHERE id = ?", (text, row["id"]))
            cleaned += 1
    changed = 0
    last = time.monotonic()
    for job in store.jobs():
        country = ats_sources.guess_country(job.location)
        remote = ats_sources.guess_remote(job.location, job.title, job.description)
        if country != job.country or remote != job.remote:
            store.db.execute(
                "UPDATE jobs SET country = ?, remote = ? WHERE id = ?",
                (country, remote, job.id),
            )
            changed += 1
        if time.monotonic() - last > WRITE_SLICE:   # see cmd_score
            store.commit()
            last = time.monotonic()
    store.commit()
    print(f"Updated location fields on {changed} job(s) and decoded leftover HTML entities in "
          f"{cleaned} description(s). Run `{config.COMMAND} score --rescore` next.")
    return 0


@with_workspace
def cmd_enrich(args: argparse.Namespace, cfg: config.Config,
               store: Store) -> int:
    """Fetch full descriptions for postings worth reading.

    Some boards list roles without bodies. Rather than pulling hundreds of
    descriptions blind, jobs are first scored on their title and location
    alone; only the plausible ones get a second request, and are then rescored
    on the full text.
    """
    candidates = [j for j in store.jobs() if not j.description and not j.closed_at]
    ranked = sorted(
        ((score_all(j, cfg.profile, cfg.tracks)[0].score, j) for j in candidates),
        key=lambda pair: -pair[0],
    )
    picked = [job for score, job in ranked if score >= args.min_score][:args.limit]
    feedback = Feedback.from_store(store, cfg.profile) if picked else None
    print(f"{len(candidates)} postings without a description · {len(picked)} worth fetching")

    filled = 0
    for job in picked:
        try:
            if job.source == "smartrecruiters":
                handle = job.raw.get("handle")
                if not handle:
                    continue
                job.description = ats_sources.smartrecruiters_detail(
                    handle, job.source_id, cache_dir=cfg.cache_dir)
            elif job.source == "workday":
                handle, path = job.raw.get("handle"), job.raw.get("path")
                if not handle or not path:
                    continue
                job.description = ats_sources.workday_detail(
                    handle, path, cache_dir=cfg.cache_dir, cache_ttl=86400)
            elif job.source in ("linkedin", "email:linkedin"):
                job.description = linkedin.fetch_description(job.source_id, retries=1)
            else:
                continue
        except FetchError as exc:
            log.debug("enrich %s: %s", job.id[:8], exc)
            continue
        if not job.description:
            continue
        store.upsert_job(job)
        for score in score_all(job, cfg.profile, cfg.tracks, feedback):
            store.save_score(score)
        filled += 1
    print(f"Filled {filled} description(s) and rescored them.")
    return 0


@with_workspace
def cmd_add(args: argparse.Namespace, cfg: config.Config,
            store: Store) -> int:
    """Manually add a posting — the always-works fallback."""
    description = args.text or ""
    if args.file:
        description = Path(args.file).read_text(encoding="utf-8")
    job = Job(
        source="manual", company=args.company, title=args.title,
        url=args.url or "", location=args.location or "", description=description,
    )
    state = store.upsert_job(job)
    for score in score_all(job, cfg.profile, cfg.tracks):
        store.save_score(score)
    print(f"{state}: {job.id[:8]}  {job.title} @ {job.company}")
    print(explain(score_all(job, cfg.profile, cfg.tracks)[0]))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """The whole loop in one command.

    Fetch, fill in the descriptions worth fetching, score, refresh the
    dashboard. This is what you run on a Monday morning; every other command
    exists for when you want a piece of it on its own.
    """
    def ns(**kw: Any) -> argparse.Namespace:
        return argparse.Namespace(home=args.home, **kw)


    print(colour("1/4  Fetching", BOLD))
    cmd_fetch(ns(source=args.source, company=None, pages=args.pages,
                 fast=args.fast, cache_ttl=args.cache_ttl))

    print(colour("\n2/4  Filling in descriptions", BOLD))
    cmd_enrich(ns(min_score=args.enrich_min_score, limit=args.enrich_limit))

    print(colour("\n3/4  Scoring", BOLD))
    cmd_score(ns(rescore=args.rescore))

    print(colour("\n4/4  Shortlist", BOLD))
    cmd_top(ns(min_score=args.min_score, track=None, limit=args.limit,
               new_only=False, include_closed=False, include_rejected=False, json=False))

    cfg = config.load(args.home)
    out = cfg.output_dir / "dashboard.html"
    from ..dashboard import build_dashboard

    with Store(cfg.db_path) as store:
        build_dashboard(store, cfg, out)
    print(f"\nDashboard  {out}")
    if args.serve:
        from ..serve import serve

        serve(cfg, port=args.port)
    else:
        print(f"Open it, or run `{config.COMMAND} serve` for the editable version.")
    return 0
