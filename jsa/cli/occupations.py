"""`jsa occupations`: what a CV points to, what a title is, and a track written from an occupation."""

from __future__ import annotations

import argparse
from typing import Any

from .. import config, stack
from ..esco import Esco, search_languages, suggest, track_for
from ..store import Store
from ..util import read_json, write_json
from .common import BOLD, DIM, colour, emit_json, say, with_workspace

MISSING = ("The ESCO data is not in this copy (jsa/data/esco/), or was packed for another version. "
           "Update with `jsa update`, or, in a clone, pull the latest main.")


def _label(esco: Esco, occupation: int) -> str:
    occ = esco.occupations[occupation]
    return f"{esco.name(occupation)}  {colour(occ.code, DIM)}"


def add_tracks(cfg: config.Config, esco: Esco, codes: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Write one track per occupation into tracks.json, replacing a track of the same id. Unknown codes are returned."""
    chosen = [(code, esco.find(code)) for code in codes]
    unknown = [code for code, found in chosen if found is None]
    languages = search_languages(cfg.profile)
    base = cfg.tracks[0] if cfg.tracks else None
    made = [track_for(esco, [found], languages, base) for _, found in chosen if found is not None]
    for track in made:
        stack.onto(track, [s for g in cfg.profile.get("skill_groups", {}).values() for s in g.get("items", [])])
    path = cfg.home / "tracks.json"
    data = read_json(path)
    tracks = [t for t in data.get("tracks", []) if t.get("id") not in {m["id"] for m in made}]
    data["tracks"] = tracks + made
    if made:
        write_json(path, data)
    return made, unknown


@with_workspace
def cmd_occupations(args: argparse.Namespace, cfg: config.Config, store: Store) -> int:
    # A title can be in any language; a CV is read, and a track written, in the languages the search covers.
    esco = Esco.load(None if args.title else search_languages(cfg.profile))
    if esco is None:
        say(MISSING, as_json=args.json)
        return 1
    if args.add:
        if cfg.demo:
            say("This is the bundled demo profile. Set up your own first: "
                f"`{config.COMMAND} import <your CV>` or `{config.COMMAND} setup`.", as_json=args.json)
            return 1
        made, unknown = add_tracks(cfg, esco, args.add)
        for code in unknown:
            say(f"No ESCO occupation with the code {code!r}: `{config.COMMAND} occupations` lists codes.",
                as_json=args.json)
        if args.json:
            emit_json({"added": [{"id": t["id"], "occupations": t["esco"]["occupations"]} for t in made],
                       "unknown": unknown})
        for track in made:
            say(f"Track {colour(track['id'], BOLD)} written to {cfg.home / 'tracks.json'}: "
                f"{len(track['titles']['strong'])} titles in {len(track['esco']['languages'])} languages, "
                f"{len(track['must_have_any'])} must-have and {len(track['nice_to_have'])} nice-to-have skills.",
                as_json=args.json)
        if made:
            say(f"Next: `{config.COMMAND} score` rescores every posting with it.", as_json=args.json)
        return 0 if made and not unknown else 1
    if args.title:
        matches = esco.classify(args.title)
        guesses = [] if matches else esco.guess(args.title)
        if args.json:
            emit_json([{"code": esco.occupations[m.occupation].code, "name": esco.name(m.occupation),
                        "matched": m.label, "confidence": m.confidence, "exact": m.exact}
                       for m in matches or guesses])
            return 0 if matches else 1
        for m in matches[:5]:
            print(f"{_label(esco, m.occupation)}   matched {m.label!r}, {int(m.confidence * 100)}% of the title")
        if matches:
            return 0
        print(f"No ESCO occupation is named in {args.title!r}.")
        if guesses:
            print("Occupations whose names share its rarer words (a hint, often wrong):")
            for m in guesses[:3]:
                print(f"  {_label(esco, m.occupation)}   shares {m.label!r}")
        return 1

    ranked = suggest(esco, cfg.profile, limit=args.limit)
    tracked = {code for t in cfg.tracks for code in t.get("esco", {}).get("occupations", [])}
    if args.json:
        emit_json([{"code": esco.occupations[s.occupation].code, "name": esco.name(s.occupation),
                    "score": s.score, "titles": [{"cv": cv, "matched": name} for cv, name in s.titles],
                    "skills": s.skills, "tracked": esco.occupations[s.occupation].code in tracked}
                   for s in ranked])
        return 0
    if not ranked:
        print("Nothing in the profile names an ESCO occupation: no job title or skill it knows. "
              "Add your past job titles to profile.json, or try `jsa occupations \"<a job title>\"`.")
        return 1
    print(colour(f"What your CV points to (ESCO {esco.index.get('version', '')}):", BOLD))
    for rank, s in enumerate(ranked, start=1):
        code = esco.occupations[s.occupation].code
        mark = colour("  ✓ track", DIM) if code in tracked else ""
        print(f"{rank:>2}. {_label(esco, s.occupation)}  {int(s.score * 100)}%{mark}")
        if s.titles:
            print("      titles: " + "; ".join(f"{cv} → {name}" for cv, name in s.titles[:3]))
        if s.skills:
            print("      skills: " + ", ".join(s.skills[:8]))
    first = esco.occupations[ranked[0].occupation].code
    print(f"\nWrite a track for one: `{config.COMMAND} occupations --add {first}` (several codes are fine).")
    print(colour("This service uses the ESCO classification of the European Commission.", DIM))
    return 0
