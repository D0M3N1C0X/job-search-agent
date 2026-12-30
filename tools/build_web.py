#!/usr/bin/env python3
"""Put the public site together: the pages in docs/, and the web app with everything it runs on.

GitHub Pages and Cloudflare serve what this writes; .github/workflows/site.yml runs it every night
after the feed, and on every change to the site or the engine:

    python3 tools/build_web.py --out _site --pyodide path/to/pyodide/package --feed path/to/feed

    docs/                  -> _site/                    the landing page, countries, demo, as committed
    docs/app/              -> _site/app/                the app's page, script and styles
    jsa/                   -> _site/app/engine.zip      the engine: the same Python the desktop app runs
    jsa/data/esco/         -> _site/app/esco/           ESCO, packed; the page fetches one language at a time
    jsa/data/towns.json.gz -> _site/app/towns.json.gz   Europe's towns, for a search of two people; fetched by it alone
    relocation/            -> _site/app/plan.json      what moving to each country asks, for the moving plan
                                                        (tools/build_plan.py); fetched when a plan is opened
    the Pyodide package    -> _site/app/pyodide/        Python for the browser, pinned to PYODIDE_VERSION
    the night's feed       -> _site/app/feed/           index.json, sources.json, one file per country
    a search per job       -> _site/app/feed/board.json the first screen's board: jobs people look for, and how many are
                                                        open (tools/build_board.py)
    all of them, counted   -> _site/app/feed/where.json the figures of docs/dove/ (tools/build_where.py)
                              _site/lavoro/             a page per job, per country and per job in a country, in Italian
                                                        (tools/jobs_page.py), linked from the others (tools/jobs_links.py)
                              _site/app/build.json      what went in, for the page and for anyone checking

Every page also says where it lives (a canonical address and og:url, the other language's page as a full
address), and robots.txt and sitemap.xml list the pages for search engines: all from jsa/public_site.py,
which names GitHub Pages until the site has its own domain, so both hosts point at the same one.

With --count CODE (the repository variable GOATCOUNTER_CODE in the workflow) every page also carries one
image that asks GoatCounter to count a visit to that page's path: no script, no cookie, nothing but the
path, and the app's Content-Security-Policy opened to that one address. Without it nothing is counted.

At run time the app fetches from this site and nowhere else. Without --feed (or with a folder that has
no index.json) the app says the jobs are not ready yet, rather than showing an empty list.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import jobs_links  # noqa: E402
import jobs_page  # noqa: E402
from build_board import write_board  # noqa: E402
from build_bundle import bundle  # noqa: E402
from build_plan import write_plan  # noqa: E402
from build_where import count as count_jobs  # noqa: E402
from build_where import save as save_where  # noqa: E402
from build_where import write_where  # noqa: E402

from jsa.public_site import SITE, page_path  # noqa: E402
from jsa.score import SCORER_VERSION  # noqa: E402
from jsa.web import ENGINE_VERSION  # noqa: E402

DOCS = ROOT / "docs"
PACKAGE = ROOT / "jsa"
BUNDLE = "abroadway.mcpb"        # the server for AI assistants, ready for Claude Desktop: docs/assistants.md
ESCO = PACKAGE / "data" / "esco"
TOWNS = PACKAGE / "data" / "towns.json.gz"
PYODIDE_VERSION = "314.0.8"
# The npm tarball's integrity, as the registry publishes it; the workflow checks the download against it.
PYODIDE_INTEGRITY = "sha512-74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=="
PYODIDE_FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
# Parts of the package the browser never runs.
ENGINE_SKIP = ("cli/", "cloud/", "data/esco/", "assets/", "__pycache__/", "mcp.py", "mcp_tools.py", "public_feed.py")
STAMP = (2026, 1, 1, 0, 0, 0)        # one date for every file in the zip: an unchanged engine is unchanged bytes
# A GoatCounter site code, as its sign-up page allows: it becomes part of an address in every page.
COUNT_CODE = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")
NOT_COUNTED = ("social-preview.html",)   # drawn to be screenshotted for the social card, never visited
# Pages that are not for search engines: the social card's drawing, and the page for an address that is not there.
NOT_INDEXED = ("social-preview.html", "404.html")
NOINDEX = '<meta name="robots" content="noindex">'
HREFLANG = re.compile(r'(<link rel="alternate" hreflang="[a-z]{2}" href=")([^"]+)(">)')
CSP = re.compile(r'(<meta http-equiv="Content-Security-Policy" content=")([^"]*)(")')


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
    # The texts kept apart from the postings, forty to a numbered file: the page fetches the few it needs.
    for path in sorted((source / "texts").glob("*.json.gz")):
        if re.fullmatch(r"\d+\.json\.gz", path.name):
            (target / "texts").mkdir(exist_ok=True)
            shutil.copyfile(path, target / "texts" / path.name)
    return index


def count_visits(out: Path, code: str) -> str:
    """One image per page asking GoatCounter to count a visit to that page; the address the pages count at.

    The image carries the page's path and nothing else: not the query, not what was typed, no referrer.
    GoatCounter keeps no cookie and no IP address (it holds a hash of IP and browser for up to 8 hours to
    tell visits apart). Where a page has a Content-Security-Policy, images from exactly that address are
    allowed and nothing more.
    """
    if not COUNT_CODE.fullmatch(code):
        raise BuildError(f"{code!r} is not a GoatCounter site code (lower-case letters, digits, hyphens)")
    endpoint = f"https://{code}.goatcounter.com/count"

    def allow(match: re.Match[str]) -> str:
        rules = [r.strip() for r in match.group(2).split(";") if r.strip()]
        images = [i for i, r in enumerate(rules) if r.split()[0] == "img-src"]
        if images:
            rules[images[0]] += f" {endpoint}"
        else:
            rules.append(f"img-src {endpoint}")
        return match.group(1) + "; ".join(rules) + match.group(3)

    for page in sorted(out.rglob("*.html")):
        rel = page.relative_to(out).as_posix()
        if rel in NOT_COUNTED:
            continue
        path = page_path(rel)
        html = page.read_text(encoding="utf-8")
        head, body_end, tail = html.rpartition("</body>")
        if not body_end:
            raise BuildError(f"{rel} has no </body> to put the visit count before")
        image = (f'<img src="{endpoint}?p={quote(path, safe="/")}" alt="" width="1" height="1" hidden '
                 'referrerpolicy="no-referrer">\n')
        html = head + image + body_end + tail

        page.write_text(CSP.sub(allow, html, count=1), encoding="utf-8")
    return endpoint


def absolute(site: str, rel: str, href: str) -> str:
    """A link written in the page at `rel`, as the full address of the page it points to."""
    target = urljoin(site + "/" + rel, href)
    return site + page_path(target[len(site) + 1:])


def addresses(out: Path, site: str, fresh: str = "") -> list[str]:
    """Tell search engines where each page lives, at `site`; the addresses listed in sitemap.xml.

    A page that asks to stay out of search is left out. The pages of jobs are written anew from each night's feed, so
    the sitemap gives them its day, `fresh`; for the others it says nothing, since a build does not know when they changed.

    Each page gets a canonical link and og:url, and its link to the page in the other language becomes a full
    address, as search engines want it. robots.txt points at the sitemap. On GitHub Pages under its
    project path these files are not at the root, so search engines only read them on the own domain.
    """
    listed: list[str] = []
    days: dict[str, str] = {}
    # The home page first in the sitemap, then the rest by path.
    for page in sorted(out.rglob("*.html"), key=lambda p: (p.relative_to(out).as_posix() != "index.html", p)):
        rel = page.relative_to(out).as_posix()
        if rel in NOT_INDEXED:
            continue
        here = site + page_path(rel)
        html = page.read_text(encoding="utf-8")
        if 'rel="canonical"' in html:
            raise BuildError(f"{rel} already has a canonical link: this build writes them")
        head, head_end, tail = html.partition("</head>")
        if not head_end:
            raise BuildError(f"{rel} has no </head> to say its address in")
        if NOINDEX in head:
            continue
        head, pairs = HREFLANG.subn(lambda m, rel=rel: m.group(1) + absolute(site, rel, m.group(2)) + m.group(3), head)
        lang = re.search(r'<html lang="([a-z]{2})"', head)
        if pairs and lang:   # each language version names itself too, as search engines ask
            head += f'<link rel="alternate" hreflang="{lang.group(1)}" href="{here}">\n'
        head += f'<link rel="canonical" href="{here}">\n<meta property="og:url" content="{here}">\n'
        page.write_text(head + head_end + tail, encoding="utf-8")
        listed.append(here)
        days[here] = f"<lastmod>{fresh}</lastmod>" if fresh and rel.startswith(f"{jobs_page.FOLDER}/") else ""
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{xml_escape(u)}</loc>{days[u]}</url>\n" for u in listed) + "</urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n", encoding="utf-8")
    return listed


def write_jobs(out: Path, index: dict) -> None:
    """What the night's postings say job by job: the comparison's figures, and a page for each job, country and both."""
    feed = out / "app" / "feed"
    tally = count_jobs(feed, index)
    where = write_where(feed, index, tally)
    site = jobs_page.write(out, tally, where) if tally else None
    if site:
        jobs_links.mark(where, site)
        save_where(feed, where)
    jobs_links.fill(out, site)


def commit() -> str:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def stamp_shell(app: Path) -> str:
    """The app's pages as a device keeps them for when there is no network (sw.js): the script that keeps them says what
    they are, so that a browser takes a new copy when one changes, and not for a new night's postings."""
    script = app / "sw.js"
    text = script.read_text(encoding="utf-8")
    listed = re.search(r"const SHELL = \[(.*?)\];", text, re.S)
    if listed is None or text.count("const BUILD = 'dev';") != 1:
        raise ValueError("sw.js does not say what it keeps")
    digest = hashlib.sha256()
    for name in re.findall(r"'([^']+)'", listed[1]):
        digest.update(name.encode() + (app / name).read_bytes())
    stamp = digest.hexdigest()[:12]
    script.write_text(text.replace("const BUILD = 'dev';", f"const BUILD = '{stamp}';"), encoding="utf-8")
    return stamp


def build(out: Path, pyodide: Path | None, feed: Path | None, count: str | None = None, site: str = SITE) -> dict:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(DOCS, out)
    app = out / "app"
    index = copy_feed(feed, app / "feed")
    write_jobs(out, index)
    addresses(out, site, str(index.get("generated", ""))[:10])
    counted_at = count_visits(out, count) if count else ""
    engine = engine_zip()
    (app / "engine.zip").write_bytes(engine)
    shutil.copytree(ESCO, app / "esco")
    shutil.copyfile(TOWNS, app / TOWNS.name)
    write_plan(app / "plan.json")
    if pyodide is not None:
        copy_pyodide(pyodide, app / "pyodide")
    write_board(app / "feed", index)
    (out / BUNDLE).write_bytes(bundle())
    esco = json.loads((ESCO / "index.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(engine)
    digest.update(TOWNS.read_bytes())
    for name in ("app.js", "worker.js", "i18n.js", "map.js", "routes.js", "ticket.js", "plan.js", "plan.json", "money.js", "interview.js", "interview.json", "resume.js",
                 "phone.js", "app.css", "index.html"):
        digest.update((app / name).read_bytes())
    stamp_shell(app)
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
        "count": counted_at,
        "site": site,
    }
    (app / "build.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="folder to write the site into (replaced)")
    parser.add_argument("--pyodide", type=Path, help=f"the unpacked npm package pyodide@{PYODIDE_VERSION}")
    parser.add_argument("--feed", type=Path, help="the feed folder, as the Feed workflow publishes it")
    parser.add_argument("--count", metavar="CODE", help="GoatCounter site code: count visits, by page path only")
    args = parser.parse_args(argv)
    if args.pyodide is None:
        print("note: no --pyodide, the app will not start (fine for checking the rest)", file=sys.stderr)
    try:
        manifest = build(args.out, args.pyodide, args.feed, args.count)
    except BuildError as exc:
        print(f"build_web: {exc}", file=sys.stderr)
        return 1
    print(f"site in {args.out}: build {manifest['id']}, feed {manifest['feed'] or 'missing'} "
          f"({manifest['postings']} postings), ESCO {manifest['esco']}, Pyodide {manifest['pyodide'] or 'none'}, "
          f"visits {'counted at ' + manifest['count'] if manifest['count'] else 'not counted'}, at {manifest['site']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
