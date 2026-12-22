#!/usr/bin/env python3
"""The notes of one version, from its section of CHANGELOG.md, as GitHub should show them.

GitHub turns every newline of a release note into a line break, so a changelog
wrapped at eighty columns comes out ragged: here each paragraph and each list
item is put back on one line. Code blocks and tables keep their lines.

    python3 tools/release_notes.py 1.4.0 > notes.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
_STARTS_A_LINE = re.compile(r"\s*([-*+] |\d+\. |#|\||>|```)")


def section(changelog: str, version: str) -> str:
    """What stands under the version's heading, up to the next version or the links at the end."""
    found = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", changelog, re.M | re.S)
    return found[1].strip() if found else ""


def unwrap(text: str) -> str:
    lines: list[str] = []
    fenced = False
    for line in text.split("\n"):
        fence = line.lstrip().startswith("```")
        goes_on = (lines and lines[-1].strip() and line.strip() and not fenced and not fence
                   and not _STARTS_A_LINE.match(line) and not lines[-1].lstrip().startswith(("#", "|", "```")))
        if goes_on:
            lines[-1] += " " + line.strip()
        else:
            lines.append(line)
        fenced ^= fence
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    notes = section(CHANGELOG.read_text(encoding="utf-8"), argv[0].removeprefix("v")) if argv else ""
    if not notes:
        print("no such version in CHANGELOG.md", file=sys.stderr)
        return 1
    print(unwrap(notes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
