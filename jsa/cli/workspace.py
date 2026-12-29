"""Setting up and looking after the workspace: init, import, setup, cv, serve, demo, install, update,
uninstall, doctor, where."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from .. import __version__, config
from ..store import Store
from ..util import (read_json, write_json)
from .common import BOLD, DIM, GREEN, INSTALLER, YELLOW, colour


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.path).expanduser() if args.path else config.workspace(args.home)
    # Only a profile blocks this: `jsa install --login` creates the directory
    # early to hold serve.log, and that must not stop anyone setting it up.
    if any((target / name).exists() for name in config.PROFILE_FILES) and not args.force:
        print(f"{target} already has a profile. Use --force to overwrite it.")
        return 1
    target.mkdir(parents=True, exist_ok=True)
    for name in config.PROFILE_FILES:
        source = config.EXAMPLE_DIR / name
        if source.exists():
            shutil.copy(source, target / name)
    (target / "inbox").mkdir(exist_ok=True)
    (target / "output").mkdir(exist_ok=True)
    print(f"Workspace ready in {target}")
    print("Next: run `jsa setup` to fill it in by answering questions,\n"
          f"      or edit {target / 'profile.json'} by hand if you prefer.")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    """Start from the CV you already have instead of a blank profile."""
    from ..cvimport import UnreadableCV, parse, read_text, starting_answers, starting_profile, to_profile

    home = Path(args.path).expanduser() if args.path else config.workspace(args.home)
    target = home / "profile.json"
    if target.exists() and not args.force:
        print(f"{target} already exists. Use --force to replace it.")
        return 1

    try:
        text, how = read_text(args.cv)
    except UnreadableCV as exc:
        print(f"\n{colour('Could not read that CV', BOLD)}\n\n{exc}", file=sys.stderr)
        return 2

    draft = parse(text, how)
    tracks_file = home / "tracks.json"
    if not tracks_file.exists():
        tracks_file = config.EXAMPLE_DIR / "tracks.json"
    example = read_json(config.EXAMPLE_DIR / "profile.json")
    profile = to_profile(draft, starting_profile(example, read_json(tracks_file)["tracks"]))
    wanted = draft.experience[0]["title"] if draft.experience else draft.headline
    if wanted:
        profile["search"]["linkedin_queries"] = [{"keywords": wanted, "location": "European Union", "period": "week"}]

    home.mkdir(parents=True, exist_ok=True)
    write_json(target, profile)
    # The tracks and the companies are a start for anyone. The answers are a person's: never the example's.
    for name in ("tracks.json", "watchlist.json"):
        if not (home / name).exists():
            shutil.copy(config.EXAMPLE_DIR / name, home / name)
    answers = home / "answers.json"
    if not answers.exists() or read_json(answers) == read_json(config.EXAMPLE_DIR / "answers.json"):
        write_json(answers, starting_answers(draft))
    for folder in ("inbox", "output"):
        (home / folder).mkdir(exist_ok=True)

    found = [
        ("name", draft.name), ("headline", draft.headline), ("location", draft.location),
        ("email", draft.email), ("phone", draft.phone), ("linkedin", draft.linkedin),
    ]
    print(f"\n{colour('Read', BOLD)} {args.cv}  ({how}, {draft.characters:,} characters)\n")
    for label, value in found:
        mark = colour("✓", GREEN) if value else colour("—", YELLOW)
        print(f"  {mark} {label:<12}{value or '(not found)'}")
    print(f"  {colour('✓', GREEN) if draft.experience else colour('—', YELLOW)} "
          f"{'experience':<12}{len(draft.experience)} roles, "
          f"{sum(len(r['bullets']) for r in draft.experience)} bullets")
    print(f"  {colour('✓', GREEN) if draft.education else colour('—', YELLOW)} "
          f"{'education':<12}{len(draft.education)} entries")
    print(f"  {colour('✓', GREEN) if draft.skills else colour('—', YELLOW)} "
          f"{'skills':<12}{len(draft.skills)}")
    langs = ", ".join(f"{lang['name']} ({lang['level']})" for lang in draft.languages)
    print(f"  {colour('✓', GREEN) if draft.languages else colour('—', YELLOW)} "
          f"{'languages':<12}{langs or '(not found)'}")

    print(f"\nWritten to {colour(str(target), BOLD)}")
    if draft.missing:
        print(colour(f"\nNot recognised: {', '.join(draft.missing)}.", YELLOW))
    print("\nA CV has no schema, so read the file before trusting it — especially the")
    print("experience bullets and the dates. What the CV does not say is left empty, and")
    print(f"{answers.name} marks with TODO the answers only you can give. Then:")
    print("  jsa occupations       what your CV points to: add the jobs to search for (the tracks start with HR ones)")
    print("  jsa setup --force     answer questions instead, if the import missed too much")
    print("  jsa probe <slug> --add / jsa run")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    """Build a profile by answering questions instead of editing JSON."""
    from ..wizard import Cancelled, run

    home = Path(args.path).expanduser() if args.path else config.workspace(args.home)
    try:
        written = run(home, force=args.force)
    except Cancelled:
        print("\n\nStopped. Nothing was written.")
        return 130
    print(f"\n{colour('Done.', BOLD)} Your profile is in {written}")
    print("\nNext:")
    print("  1. jsa probe <company-slug> --add     find employers to watch")
    print("  2. jsa run                            fetch, score, and open the shortlist")
    print("\nEverything it wrote is plain JSON you can edit later — especially")
    print(f"{home / 'tracks.json'}, once you see what the scoring gets wrong.")
    return 0


def _own_workspace(cfg: config.Config) -> bool:
    """Commands that write the profile must not write into the bundled example."""
    if cfg.demo:
        print("This is the bundled demo profile. Set up your own first: "
              f"`{config.COMMAND} import <your CV>` or `{config.COMMAND} setup`.")
        return False
    return True


def cmd_cv(args: argparse.Namespace) -> int:
    """Your own CVs, and which posting each is for."""
    from .. import documents

    cfg = config.load(args.home)
    action = args.action or "list"
    if action != "list" and not _own_workspace(cfg):
        return 1
    track_ids = [t["id"] for t in cfg.tracks]

    if action == "add":
        if args.track and args.track not in track_ids:
            print(f"No track called {args.track!r}. Yours are: {', '.join(track_ids)}")
            return 1
        try:
            stored = documents.add(cfg.home, Path(args.file).expanduser(),
                                   track=args.track, company=args.company)
        except ValueError as exc:
            print(exc)
            return 1
        what = f"track {args.track}" if args.track else f"postings at {args.company}"
        print(f"{colour(stored.name, BOLD)} will be attached for {what}.")
        for problem in documents.check(stored, cfg.profile):
            print(colour(f"  but: {problem}", YELLOW))
        return 0

    if action == "remove":
        if documents.remove(cfg.home, track=args.track, company=args.company):
            print("Removed. That posting type gets the generated CV again.")
            return 0
        print("Nothing was attached for that.")
        return 1

    index = documents.load(cfg.home)
    print(colour("By track", BOLD))
    for track in cfg.tracks:
        file = index["tracks"].get(track["id"])
        print(f"  {track['id']:<24}{file or colour('generated from your profile', DIM)}")
    if index["companies"]:
        print(colour("\nBy company (wins over the track)", BOLD))
        for company, file in index["companies"].items():
            print(f"  {company:<24}{file}")
    for file in sorted(set(index["tracks"].values()) | set(index["companies"].values())):
        for problem in documents.check(documents.folder(cfg.home) / file, cfg.profile):
            print(colour(f"\n{file}: {problem}", YELLOW))
    print(f"\nAdd one: {config.COMMAND} cv add <file> --track <id>  (or --company <name>)")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from ..serve import serve

    cfg = config.load(args.home)
    if cfg.demo:
        print(colour("Running on the bundled demo profile — `jsa init` to use your own.", YELLOW))
    serve(cfg, host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Build a synthetic workspace and open the dashboard on it."""
    from ..demo import DEMO_HOME, build
    from ..serve import serve

    print("Building a demo workspace on invented data — nothing is fetched.")
    cfg = build(count=args.count)
    with Store(cfg.db_path) as store:
        counts = store.counts()
        cleared = len(store.best_scores(min_score=0, limit=999))
    print(f"{counts['jobs']} synthetic postings · {cleared} cleared the gates · "
          f"{counts['applications']} walked into the tracker")
    print(f"Workspace: {DEMO_HOME}  (delete it, or run `jsa demo` again to rebuild)\n")
    if args.no_serve:
        print(f"Open it with: JSA_HOME={DEMO_HOME} {config.COMMAND} serve")
        return 0
    serve(cfg, port=args.port, open_browser=not args.no_browser)
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    """Make the tool reachable: a `jsa` command anywhere, and an app in the Dock."""
    from ..install import install

    result = install(port=args.port, at_login=args.login, daily=args.daily, home=args.home)

    print(f"{colour('Command', BOLD)}")
    print(f"  {result['shim']}")
    if result["shim_on_path"]:
        print(f"  {colour('jsa', GREEN)} now works from any directory — try `jsa where`.")
    else:
        print(colour(f"  {result['shim'].parent} is not on your PATH.", YELLOW))
        print("  Add this line to ~/.zshrc, then open a new terminal:")
        print(f"    export PATH=\"{result['shim'].parent}:$PATH\"")

    if result["app"]:
        print(f"\n{colour('App', BOLD)}")
        print(f"  {result['app']}")
        if result["platform"] == "darwin":
            print("  Open it from Spotlight (⌘-Space, \"Job Pipeline\") or drag it to your Dock.")
        else:
            print("  Double-click it. It is on your Desktop and in the Start Menu.")
        print("  It starts the server if it is down, then opens the dashboard.")
    if result.get("agent"):
        print("\n  The server will also start automatically when you log in.")
    elif result["app"] and result["platform"] == "darwin":
        print("\n  Add `--login` to keep the server running in the background.")
    if result.get("daily"):
        print(f"\n{colour('Daily run', BOLD)}\n  every day at {args.daily} — "
              f"a notification only when something new clears the threshold, or something "
              f"is overdue.")
    if result.get("note"):
        print(f"\n  {result['note']}")
    print("\nRemove all of it with: jsa uninstall")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    """Bring the code up to date; the workspace is never touched."""
    from .. import update

    how = update.kind()
    if args.check:
        latest = update.latest_version()
        if not latest:
            print("Could not read the latest version from GitHub.")
            return 3
        if update.as_tuple(latest) > update.as_tuple(__version__):
            print(f"{colour(latest, GREEN)} is available; this is {__version__}. Run `jsa update`.")
        else:
            print(f"Up to date: {__version__}.")
        return 0
    if how == "package":
        print(update.package_hint())
        return 0
    if how == "copy":
        print("This folder was not installed by install.sh and is not a git clone, so it is not updated "
              "in place:\nchanges you made to it would be overwritten. To update, run the one-line "
              "installer, which\nputs a fresh copy in ~/job-search-agent and moves nothing of yours:\n"
              f"  curl -fsSL {INSTALLER} | bash\n"
              f"or, to update this folder anyway: touch \"{update.REPO_ROOT / update.MARKER}\" && jsa update")
        return 1
    if how == "git":
        code, output = update.update_git()
        print(output)
        if code:
            print(colour("\ngit did not update the clone; nothing was changed.", YELLOW))
        return code
    print(f"Downloading the latest version into {update.REPO_ROOT} …")
    done = update.update_download()
    if done["before"] == done["after"]:
        print(f"Reinstalled {done['after']}: the version was already current.")
    else:
        print(f"Updated {done['before']} → {colour(done['after'], GREEN)}.")
    print("Your profile, tracks and database were not touched. CHANGELOG.md says what changed.")
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    from ..install import uninstall

    removed = uninstall()
    if not removed:
        print("Nothing was installed.")
        return 0
    for path in removed:
        print(f"Removed {path}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Check the whole setup and say what to do about anything wrong."""
    from ..doctor import render, run_checks

    report = run_checks(home=args.home, port=args.port, network=not args.offline)
    print(render(report, colour=sys.stdout.isatty()))
    return 1 if report.failures else 0


def cmd_where(args: argparse.Namespace) -> int:
    """Say plainly where things are and whether the dashboard is up."""
    from ..install import APP_PATH, status

    cfg = config.load(args.home)
    state = status(args.port)
    url = f"http://127.0.0.1:{state['port']}/"
    print(f"{colour('Dashboard', BOLD)}")
    print(f"  address        {url}")
    print(f"  server         {colour('running', GREEN) if state['server_running'] else colour('not running', YELLOW)}")
    print(f"  app installed  {'yes — ' + str(APP_PATH) if state['app'] else 'no (run `jsa install`)'}")
    if state["command"]:
        note = "" if state["command_on_path"] else "  (its folder is not on your PATH)"
        print(f"  jsa command    {state['command']}{note}")
    else:
        print(f"  jsa command    not installed (run `{config.COMMAND} install`)")
    print(f"  starts at login{'  yes' if state['login_agent'] else '  no'}")
    print(f"  daily run      {'yes' if state.get('daily_agent') else 'no (jsa install --daily 08:30)'}")
    print(f"\n{colour('Files', BOLD)}")
    print(f"  profile        {cfg.home}")
    print(f"  database       {cfg.db_path}")
    print(f"  documents      {cfg.output_dir}")
    if not state["server_running"]:
        print(f"\nStart it with: {config.COMMAND} serve")
    return 0
