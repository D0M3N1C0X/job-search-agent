"""Working an application: daily, notify, apply, autoprepare, next, brief, docs, status, due."""

from __future__ import annotations

import argparse
from typing import Any
import json
import sys
from pathlib import Path
from .. import config
from ..models import STATUSES
from ..packet import build_packet
from ..render import Overlay, ats_check, build_cover, build_cv, output_name
from ..util import slugify
from ..score import score_all
from ..store import Store
from ..util import (days_between, now, read_json, today, write_json)
from .common import BOLD, DIM, RED, YELLOW, colour, with_workspace
from .pipeline import cmd_enrich, cmd_fetch, cmd_score
from .workspace import _own_workspace


@with_workspace
def cmd_daily(args: argparse.Namespace, cfg: config.Config, store: Store) -> int:
    """Run the pipeline, then speak only if there is a reason to."""
    from ..daily import (LAST_RUN, message, notify, phone_text, prepare_best, quiet_repeats,
                        recheck_unsent, send_phone, summarise, write_digest)

    if not args.no_fetch:
        def ns(**kw: Any) -> argparse.Namespace:
            return argparse.Namespace(home=args.home, **kw)

        cmd_fetch(ns(source=args.source, company=None, pages=2, fast=True, cache_ttl=900))
        cmd_enrich(ns(min_score=30, limit=120))
        cmd_score(ns(rescore=False))
        closed = recheck_unsent(store)
        if closed:
            print(f"{closed} posting(s) you had not sent yet stopped taking applications")

    prepared = [] if args.no_prepare else prepare_best(cfg, store)
    for done in prepared:
        print(f"Prepared  {done['job'].title} — {done['job'].company}  →  {done['folder']}")
    summary = summarise(store, cfg, args.min_score)
    digest = write_digest(summary, cfg.output_dir / "digest.md", prepared)
    # The digest keeps every overdue item; the interruptions give each one once a day.
    alert = quiet_repeats(summary, store) if not args.quiet else summary
    said = message(alert, prepared)

    print(f"\n{colour('Daily digest', BOLD)}  {digest}")
    if said is None:
        print("Nothing new and nothing overdue — staying quiet.")
    else:
        text, subtitle = said
        print(f"  {text}")
        if not args.quiet:
            notify("job-search-agent", text, subtitle)
            phone = phone_text(alert, prepared)
            if phone and send_phone(cfg.home, phone):
                print("  Sent to your phone.")
    store.set_meta(LAST_RUN, now())
    return 0


def cmd_notify(args: argparse.Namespace) -> int:
    """Connect a Telegram bot so the daily round reaches the phone."""
    import getpass
    import json as _json
    import time

    from ..daily import phone_settings, send_phone, telegram

    cfg = config.load(args.home)
    path = cfg.home / "notify.json"
    if args.action == "test":
        if not phone_settings(cfg.home):
            print(f"No phone set up yet. Run `{config.COMMAND} notify telegram`.")
            return 1
        ok = send_phone(cfg.home, "job-search-agent: test message. Notifications reach this chat.")
        print("Sent." if ok else "Telegram did not accept the message — check the bot token.")
        return 0 if ok else 1
    if args.action == "off":
        path.unlink(missing_ok=True)
        print("Phone notifications removed.")
        return 0

    print("1. In Telegram, open @BotFather, send /newbot and follow the two questions.")
    print("2. BotFather replies with a token. Paste it here (it is not shown, and stays on this Mac).")
    token = getpass.getpass("Bot token: ").strip()
    if not token:
        return 1
    try:
        me = telegram(token, "getMe")
    except (OSError, ValueError):
        print("Telegram did not recognise that token.")
        return 1
    name = me.get("result", {}).get("username", "your bot")
    print(f"3. Now open @{name} in Telegram and send it any message. Waiting up to two minutes…")
    chat: str | None = None
    for _ in range(24):
        updates = telegram(token, "getUpdates", {"timeout": 0}).get("result", [])
        for update in reversed(updates):
            message = update.get("message") or {}
            if message.get("chat", {}).get("type") == "private":
                chat = str(message["chat"]["id"])
                break
        if chat:
            break
        time.sleep(5)
    if not chat:
        print("No message arrived. Send one to the bot and run this again.")
        return 1
    path.write_text(_json.dumps({"telegram": {"token": token, "chat_id": chat}}), encoding="utf-8")
    path.chmod(0o600)
    ok = send_phone(cfg.home, "job-search-agent is connected. New jobs and ready packets will arrive here.")
    print("Connected — check your phone." if ok else "Saved, but the test message failed.")
    return 0 if ok else 1


@with_workspace
def cmd_apply(args: argparse.Namespace, cfg: config.Config, store: Store) -> int:
    """Posting to sendable folder, in one command.

    This exists because the multi-step flow was the reason nothing left the
    house: seven roles sat shortlisted for a fortnight while the documents
    waited on a session that never happened.
    """
    from ..apply import prepare_packet

    job = store.get_job(args.job_id)
    if job is None:
        print(f"No job matching {args.job_id!r}")
        return 1

    overlay_data = read_json(args.overlay) if args.overlay else {}
    done = prepare_packet(cfg, store, job, track_id=args.track, overlay_data=overlay_data,
                          generated_cv=args.generated_cv)
    best, report, answers = done["score"], done["report"], done["answers"]
    folder, page = done["folder"], done["page"]

    print(f"{colour(job.title, BOLD)} — {job.company}")
    print(f"{best.score}/100 · {best.track} · {job.location or 'location n/a'}\n")
    if done["own_cv"] is not None:
        print(f"CV      your own: {done['own_cv'].name}")
    elif done["cv_pdf"] is None:
        print(colour("CV      .docx only — no Chrome, Edge or Chromium found to print the PDF", YELLOW))
    print(report.render())
    if done["letter_drafted"]:
        print(colour(f"\n{done['letter_note']}", YELLOW))
    if done["letter_todo"]:
        print(colour(f"The cover letter has {done['letter_todo']} part(s) marked [[WRITE: …]] "
                     "to write before sending.", YELLOW))
    todo = [k for k, v in answers.items() if isinstance(v, str) and v.startswith("TODO")]
    if todo:
        print(colour(f"Still TODO in answers.json: {', '.join(todo)}", YELLOW))
    print(f"\nPacket  {folder}")
    print(f"Helper  {page}")

    if not args.no_open and sys.platform == "darwin":
        import subprocess

        subprocess.run(["open", str(page)], check=False)
        if job.url:
            subprocess.run(["open", job.url], check=False)
    else:
        print("\nOpen the helper page in a browser, then the posting.")
    return 0


def cmd_autoprepare(args: argparse.Namespace) -> int:
    """How many of the best postings `jsa daily` prepares on its own each week."""
    cfg = config.load(args.home)
    prefs = cfg.profile.get("preferences", {}).get("prepare") or {}
    if args.off or args.min_score is not None or args.per_week is not None:
        if not _own_workspace(cfg):
            return 1
        path = cfg.home / "profile.json"
        data = read_json(path)
        current = data.setdefault("preferences", {}).get("prepare") or {}
        prefs = {"min_score": args.min_score if args.min_score is not None else current.get("min_score", 80),
                 "per_week": 0 if args.off else (args.per_week if args.per_week is not None
                                                  else current.get("per_week", 5))}
        data["preferences"]["prepare"] = prefs
        write_json(path, data)
    if not prefs.get("per_week"):
        print("Off: `jsa daily` finds and scores, and leaves the packets to you.")
        print(f"Turn it on: {config.COMMAND} autoprepare --min-score 80 --per-week 5")
        return 0
    print(f"`jsa daily` prepares up to {prefs['per_week']} packet(s) a week for postings scoring "
          f"{prefs['min_score']} or more. You read each one and press send.")
    return 0


@with_workspace
def cmd_next(args: argparse.Namespace, cfg: config.Config, store: Store) -> int:
    """The single next thing to do. One, not a list.

    Forty-seven postings above 75 is not a shortlist, it is a reason to do
    nothing. This picks one.
    """
    ready = [a for a in store.applications(open_only=True) if a["status"] in ("ready", "drafted")]
    if ready and not args.skip_ready:
        app = ready[0]
        print(f"{colour('Finish this one first', BOLD)}\n")
        print(f"  {app['company']} — {app['title']}")
        print(f"  {app['status']} since {app['last_update'][:10]}")
        folder = cfg.output_dir / f"{slugify(app['company'])}_{slugify(app['title'], 32)}"
        if (folder / "apply.html").exists():
            print(f"\n  open {folder / 'apply.html'}")
        else:
            print(f"\n  jsa apply {app['job_id'][:8]}")
        print("\n  Or skip it: jsa next --skip-ready")
        return 0

    rows = store.best_scores(min_score=args.min_score, limit=1, include_applied=False)
    if not rows:
        print("Nothing untouched above the threshold. `jsa run` to look for more.")
        return 0
    row = rows[0]
    breakdown = row["breakdown"]
    print(f"{colour('Apply to this one', BOLD)}\n")
    print(f"  {colour(row['title'], BOLD)}")
    print(f"  {row['company']} · {row['location'] or 'location n/a'} · {row['score']}/100 "
          f"· {row['track']}\n")
    skills = breakdown.get("skills", {})
    matched = (skills.get("must_have", []) + skills.get("nice_to_have", []))[:6]
    if matched:
        print(f"  Matches: {', '.join(matched)}")
    print(f"  {row['url']}\n")
    print(f"  {colour('jsa apply ' + row['id'][:8], BOLD)}")
    return 0


@with_workspace
def cmd_brief(args: argparse.Namespace, cfg: config.Config,
              store: Store) -> int:
    """Everything needed to tailor an application, as JSON on stdout.

    This is the hand-off point between the deterministic engine and the model:
    the engine decides *which* job and *why*, the model writes the words.
    """
    job = store.get_job(args.job_id)
    if job is None:
        print(f"No job matching {args.job_id!r}", file=sys.stderr)
        return 1
    scores = score_all(job, cfg.profile, cfg.tracks)
    best = scores[0]
    track = cfg.track(args.track or best.track)
    brief = {
        "job": {
            "id": job.id, "company": job.company, "title": job.title, "url": job.url,
            "location": job.location, "remote": job.remote, "country": job.country,
            "posted_at": job.posted_at, "description": job.description,
        },
        "recommended_track": track["id"],
        "track": track,
        "scores": [{"track": s.track, "score": s.score, "verdict": s.verdict,
                    "breakdown": s.breakdown} for s in scores],
        "posting_language": best.breakdown.get("language", "en"),
        "profile": cfg.profile,
        "overlay_schema": {
            "track": "one of " + ", ".join(t["id"] for t in cfg.tracks),
            "summary": "optional replacement profile paragraph — factual only",
            "select": {"<company or project name>": ["exact bullet text from the profile"]},
            "skill_groups": "optional list of skill group keys to show, in order",
            "sections": "optional section order override",
            "extra_skills": "skills already true of the profile, surfaced for this posting",
        },
    }
    output = json.dumps(brief, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Brief written to {args.out}")
    else:
        print(output)
    return 0


@with_workspace
def cmd_docs(args: argparse.Namespace, cfg: config.Config,
             store: Store) -> int:
    job = store.get_job(args.job_id)
    if job is None:
        print(f"No job matching {args.job_id!r}")
        return 1
    cfg.only_own()
    overlay_data = read_json(args.overlay) if args.overlay else {}
    overlay = Overlay.from_dict(overlay_data)
    track_id = args.track or overlay.track or score_all(job, cfg.profile, cfg.tracks)[0].track
    track = cfg.track(track_id)

    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    cv_path = cfg.output_dir / output_name("CV", job.company, job.title)
    build_cv(cfg.profile, track, overlay=overlay, path=cv_path)
    print(f"CV        {cv_path}")

    cover_path = None
    letter = overlay_data.get("cover_letter")
    if letter:
        letter.setdefault("company", job.company)
        letter.setdefault("role", job.title)
        letter.setdefault("date", today())
        cover_path = cfg.output_dir / output_name("Cover", job.company, job.title)
        build_cover(cfg.profile, letter, path=cover_path)
        print(f"Cover     {cover_path}")

    report = ats_check(cv_path, cfg.profile, job.description, job.company)
    print()
    print(report.render())

    folder = build_packet(
        cfg, job, cv_path=cv_path, cover_path=cover_path, track=track,
        ats_report=report, notes=overlay_data.get("notes", ""),
    )
    print(f"\nPacket    {folder}/  (SUBMIT.md has the checklist and your standard answers)")
    if overlay.rejected:
        print(colour(f"\n{len(overlay.rejected)} overlay bullet(s) rejected — not in the profile:", RED))
        for bullet in overlay.rejected:
            print(f"  - {bullet[:100]}")
    store.set_status(
        job.id, "drafted", track=track_id,
        cv_path=str(cv_path), cover_path=str(cover_path) if cover_path else None,
    )
    return 0


@with_workspace
def cmd_status(args: argparse.Namespace, cfg: config.Config,
               store: Store) -> int:
    job = store.get_job(args.job_id)
    if job is None:
        print(f"No job matching {args.job_id!r}")
        return 1
    if args.status not in STATUSES:
        print(f"Unknown status. Use one of: {', '.join(STATUSES)}")
        return 1
    follow_up = None
    if args.status == "submitted":
        days = cfg.profile.get("preferences", {}).get("follow_up_days", 10)
        follow_up = f"in {days} days"
    store.set_status(
        job.id, args.status, channel=args.channel, notes=args.note,
        next_action_at=args.next_action,
    )
    print(f"{job.company} — {job.title}: {colour(args.status, BOLD)}")
    if follow_up:
        print(f"Follow up {follow_up} (`jsa due` will remind you).")
    return 0


FEEDBACK_WORDS = {"more": "more", "less": "less", "clear": ""}


@with_workspace
def cmd_feedback(args: argparse.Namespace, cfg: config.Config, store: Store) -> int:
    """Mark a posting "more like this" or "not for me"; the next scoring reads it."""
    job = store.get_job(args.job_id)
    if job is None:
        print(f"No job matching {args.job_id!r}")
        return 1
    store.set_feedback(job.id, FEEDBACK_WORDS[args.mark])
    said = {"more": "more like this", "less": "not for me", "clear": "mark taken back"}[args.mark]
    print(f"{job.company} — {job.title}: {colour(said, BOLD)}")
    print(f"`{config.COMMAND} score` applies it to every posting; `{config.COMMAND} show <id>` says what it moved.")
    return 0


@with_workspace
def cmd_due(args: argparse.Namespace, cfg: config.Config,
            store: Store) -> int:
    """What needs a nudge today — the discipline layer."""
    prefs = cfg.profile.get("preferences", {})
    follow_up_days = prefs.get("follow_up_days", 10)
    ghost_days = prefs.get("ghost_after_days", 28)
    rows = store.applications(open_only=True)
    overdue, waiting = [], []
    for row in rows:
        age = days_between(row.get("submitted_at") or row["last_update"])
        if age is None:
            continue
        if row["status"] in ("shortlisted", "drafted", "ready"):
            if age >= 3:
                overdue.append((age, row, f"not sent yet — {age}d in {row['status']}"))
            else:
                waiting.append((age, row, f"{row['status']} {age}d ago"))
        elif row["status"] in ("submitted", "screening", "interview"):
            if age >= ghost_days:
                overdue.append((age, row, f"silent {age}d — mark ghosted?"))
            elif age >= follow_up_days:
                overdue.append((age, row, f"follow up ({age}d since update)"))
            else:
                waiting.append((age, row, f"{row['status']}, {age}d — follow up at {follow_up_days}d"))
    if not overdue and not waiting:
        print("Nothing in the tracker yet. `jsa top` to pick something, "
              "then `jsa status <id> shortlisted`.")
        return 0
    by_age = lambda item: item[0]  # noqa: E731
    for _age, row, why in sorted(overdue, key=by_age, reverse=True):
        print(f"{colour('!', YELLOW)} {row['company'][:24]:<26}{row['title'][:38]:<40}{why}")
    for _age, row, why in sorted(waiting, key=by_age, reverse=True):
        print(f"  {row['company'][:24]:<26}{row['title'][:38]:<40}{colour(why, DIM)}")
    if not overdue:
        print(f"\n{len(waiting)} open, nothing overdue.")
    return 0
