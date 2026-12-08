#!/usr/bin/env python3
"""Put the public site together: the pages in docs/, and the web app with everything it runs on.

GitHub Pages serves what this writes; .github/workflows/site.yml runs it every night after the feed,
and on every change to the site or the engine:

    python3 tools/build_web.py --out _site --pyodide path/to/pyodide/package --feed path/to/feed

    docs/                  -> _site/                    the landing page, countries, demo, as committed
    docs/app/              -> _site/app/                the app's page, script and styles
    jsa/                   -> _site/app/engine.zip      the engine: the same Python the desktop app runs
    jsa/data/esco/         -> _site/app/esco/           ESCO, packed; the page fetches one language at a time
    the Pyodide package    -> _site/app/pyodide/        Python for the browser, pinned to PYODIDE_VERSION
    the night's feed       -> _site/app/feed/           index.json, sources.json, one file per country
                              _site/app/build.json      what went in, for the page and for anyone checking

At run time the app fetches from this site and nowhere else. Without --feed (or with a folder that has
no index.json) the app says the jobs are not ready yet, rather than showing an empty list.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.score import SCORER_VERSION  # noqa: E402
from jsa.web import ENGINE_VERSION  # noqa: E402

DOCS = ROOT / "docs"
PACKAGE = ROOT / "jsa"
ESCO = PACKAGE / "data" / "esco"
PYODIDE_VERSION = "314.0.8"
# The npm tarball's integrity, as the registry publishes it; the workflow checks the download against it.
PYODIDE_INTEGRITY = "sha512-74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=="
PYODIDE_FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
# Parts of the package the browser never runs.
ENGINE_SKIP = ("cloud/", "data/esco/", "assets/", "__pycache__/")
STAMP = (2026, 1, 1, 0, 0, 0)        # one date for every file in the zip: an unchanged engine is unchanged bytes


class BuildError(RuntimeError):
    pass


def engine_zip() -> bytes:
    """The jsa package as Pyodide unpacks it: its Python files and its small data files, in a fixed order."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(PACKAGE.rglob("*")):
            rel = path.relative_to(PACKAGE).as_posix()
            if not path.is_file() or any(rel.startswith(s) or f"/{s}" in rel for s in ENGINE_SKIP):
                continue
            if path.suffix not in (".py", ".json"):
                continue
            info = zipfile.ZipInfo(f"jsa/{rel}", STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, path.read_bytes())
    return buffer.getvalue()


def copy_pyodide(source: Path, target: Path) -> None:
    package = json.loads((source / "package.json").read_text(encoding="utf-8"))
    if package.get("version") != PYODIDE_VERSION:
        raise BuildError(f"Pyodide {package.get('version')} in {source}, the app is pinned to {PYODIDE_VERSION}")
    target.mkdir(parents=True, exist_ok=True)
    for name in PYODIDE_FILES:
        if not (source / name).is_file():
            raise BuildError(f"{source / name} is missing")
        shutil.copyfile(source / name, target / name)
    (target / "NOTICE.md").write_text(
        f"# Pyodide {PYODIDE_VERSION}\n\nUnmodified files of the npm package `pyodide@{PYODIDE_VERSION}`, "
        "published by the Pyodide project under the Mozilla Public License 2.0. Source: "
        "https://github.com/pyodide/pyodide\n", encoding="utf-8")


def copy_feed(source: Path | None, target: Path) -> dict:
    """The night's feed, the files its index names; an index saying "missing" when there is no feed."""
    target.mkdir(parents=True, exist_ok=True)
    index_file = source / "index.json" if source else None
    if index_file is None or not index_file.is_file():
        index = {"version": 1, "postings": 0, "countries": {}, "missing": True}
        (target / "index.json").write_text(json.dumps(index), encoding="utf-8")
        return index
    index = json.loads(index_file.read_text(encoding="utf-8"))
    for shard, info in index.get("countries", {}).items():
        name = str(info.get("file", ""))
        if name != f"jobs-{shard}.json.gz" or not (source / name).is_file():
            raise BuildError(f"the feed's index names {name!r} for {shard}, which is not there")
        shutil.copyfile(source / name, target / name)
    for name in ("index.json", "sources.json"):
        if (source / name).is_file():
            shutil.copyfile(source / name, target / name)
    return index


def commit() -> str:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def build(out: Path, pyodide: Path | None, feed: Path | None) -> dict:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(DOCS, out)
    app = out / "app"
    engine = engine_zip()
    (app / "engine.zip").write_bytes(engine)
    shutil.copytree(ESCO, app / "esco")
    if pyodide is not None:
        copy_pyodide(pyodide, app / "pyodide")
    index = copy_feed(feed, app / "feed")
    esco = json.loads((ESCO / "index.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(engine)
    for name in ("app.js", "worker.js", "i18n.js", "app.css", "index.html"):
        digest.update((app / name).read_bytes())
    digest.update(json.dumps(index, sort_keys=True).encode())
    manifest = {
        "id": digest.hexdigest()[:16],
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": commit(),
        "engine": ENGINE_VERSION,
        "scorer": SCORER_VERSION,
        "pyodide": PYODIDE_VERSION if pyodide is not None else "",
        "esco": esco.get("version", ""),
        "feed": index.get("generated", ""),
        "postings": index.get("postings", 0),
    }
    (app / "build.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="folder to write the site into (replaced)")
    parser.add_argument("--pyodide", type=Path, help=f"the unpacked npm package pyodide@{PYODIDE_VERSION}")
    parser.add_argument("--feed", type=Path, help="the feed folder, as the Feed workflow publishes it")
    args = parser.parse_args(argv)
    if args.pyodide is None:
        print("note: no --pyodide, the app will not start (fine for checking the rest)", file=sys.stderr)
    try:
        manifest = build(args.out, args.pyodide, args.feed)
    except BuildError as exc:
        print(f"build_web: {exc}", file=sys.stderr)
        return 1
    print(f"site in {args.out}: build {manifest['id']}, feed {manifest['feed'] or 'missing'} "
          f"({manifest['postings']} postings), ESCO {manifest['esco']}, Pyodide {manifest['pyodide'] or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
