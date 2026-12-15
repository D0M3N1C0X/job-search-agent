#!/usr/bin/env python3
"""Render deliverables/brief.html to deliverables/brief.pdf (A4), and refuse if it runs past one page.

Run by hand after editing the brief; CI installs no browser for this. The PDF is committed with
brief.pdf.sha256, the SHA-256 of the HTML it was rendered from, so tests/test_brief.py fails when the brief
changes and the PDF is not rendered again. Playwright is a tool for this script only, not a dependency of jsa.

    python3 tools/render_brief.py        # needs playwright and a Chromium
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "deliverables" / "brief.html"
PDF = ROOT / "deliverables" / "brief.pdf"


def pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?!s)", pdf))


def main() -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # CHROMIUM=/path/to/chrome uses a browser already installed instead of Playwright's own download.
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        page = browser.new_page()
        page.goto(HTML.as_uri())
        page.wait_for_load_state("networkidle")
        pdf = page.pdf(prefer_css_page_size=True, print_background=True)
        browser.close()
    n = pages(pdf)
    if n != 1:
        print(f"brief.pdf would run to {n} pages; shorten deliverables/brief.html", file=sys.stderr)
        return 1
    PDF.write_bytes(pdf)
    PDF.with_suffix(".pdf.sha256").write_text(hashlib.sha256(HTML.read_bytes()).hexdigest() + "  brief.html\n")
    print(f"{PDF.relative_to(ROOT)}: 1 page, {len(pdf):,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
