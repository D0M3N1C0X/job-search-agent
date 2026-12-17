#!/usr/bin/env python3
"""After a deploy to Cloudflare: is this very build what the public address serves?

    python3 tools/live_check.py _site/app/build.json --deploy-log wrangler.log

The address is the site's own domain once jsa/public_site.py names one, and until then the workers.dev
address that wrangler printed when it deployed. Three things are checked there: the home page answers, the
app's build.json carries this build's id (so it is this deploy and not an older one), and an address that
does not exist answers 404 with the site's own page. A new custom domain waits a few minutes for its
certificate, so each check is tried again for a while before it counts as failed.

Exits 0 when all three hold, 1 when one does not, 2 when there is no address to check.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa.public_site import DOMAIN  # noqa: E402

WORKERS_DEV = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.workers\.dev\b")
AGENT = "abroadway-live-check"

# (status, body) for a GET; raises OSError when there is no answer at all.
Fetch = Callable[[str], "tuple[int, bytes]"]


def address(log: str, domain: str | None = None) -> str:
    """Where the deployed site is public: the own domain, else the workers.dev address in wrangler's output."""
    domain = DOMAIN if domain is None else domain
    if domain:
        return f"https://{domain}"
    found = WORKERS_DEV.search(log)
    return found.group(0) if found else ""


def fetch(url: str) -> tuple[int, bytes]:
    if not url.startswith("https://"):
        raise ValueError(f"only https addresses are checked, not {url}")
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})  # noqa: S310 - https only
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - https only
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def checks(base: str, build_id: str, get: Fetch) -> list[str]:
    """What is wrong at `base`, one line each; empty when the site there is this build."""
    wrong = []
    status, body = get(base + "/")
    if status != 200 or b"Abroadway" not in body:
        wrong.append(f"{base}/ answered {status}, not the home page")
    status, body = get(f"{base}/app/build.json?build={build_id}")
    try:
        served = json.loads(body).get("id") if status == 200 else None
    except ValueError:
        served = None
    if served != build_id:
        wrong.append(f"{base}/app/build.json is build {served or '(none, status ' + str(status) + ')'}, not {build_id}")
    status, body = get(f"{base}/no-such-page-{build_id}")
    if status != 404 or "Pagina non trovata".encode() not in body:
        wrong.append(f"{base}/no-such-page-{build_id} answered {status}, not the site's 404 page")
    return wrong


def main(argv: list[str] | None = None, get: Fetch = fetch, sleep: Callable[[float], None] = time.sleep) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("build", type=Path, help="the build.json of the build that was deployed")
    parser.add_argument("--deploy-log", type=Path, help="what wrangler deploy printed (for the workers.dev address)")
    parser.add_argument("--tries", type=int, default=10)
    parser.add_argument("--wait", type=float, default=30.0, help="seconds between tries")
    args = parser.parse_args(argv)
    build_id = json.loads(args.build.read_text(encoding="utf-8"))["id"]
    log = args.deploy_log.read_text(encoding="utf-8") if args.deploy_log and args.deploy_log.exists() else ""
    base = address(log)
    if not base:
        print("live_check: no address to check: jsa/public_site.py names no domain and wrangler printed no "
              "workers.dev address", file=sys.stderr)
        return 2
    wrong: list[str] = []
    for attempt in range(1, args.tries + 1):
        try:
            wrong = checks(base, build_id, get)
        except OSError as error:
            wrong = [f"{base} did not answer: {error}"]
        if not wrong:
            print(f"live at {base}: build {build_id}, home page and 404 page as they should be")
            return 0
        if attempt < args.tries:
            sleep(args.wait)
    print(f"live_check: after {args.tries} tries, {base} is not this build:", file=sys.stderr)
    for line in wrong:
        print(f"  {line}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
