"""Abroadway for Claude Desktop, in one file to open: abroadway.mcpb.

    python3 tools/build_bundle.py --out abroadway.mcpb

An .mcpb is a zip with a manifest that says how to start the server in it. This one is of the kind "uv": Claude Desktop
brings its own Python, so nothing has to be installed first. Inside are the parts of the package the server needs, ESCO
and no dependency; the postings are fetched when somebody searches. tools/build_web.py puts the file on the site.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from modulefinder import ModuleFinder
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa import __version__  # noqa: E402
from jsa.mcp import INSTRUCTIONS, NAME  # noqa: E402
from jsa.mcp_tools import TOOLS  # noqa: E402
from jsa.public_site import url  # noqa: E402

REPO = "https://github.com/D0M3N1C0X/job-search-agent"
DATA = ("market_titles.json", "requirements.json", "esco/*")
STAMP = (2026, 1, 1, 0, 0, 0)        # one date for every file: an unchanged server is unchanged bytes
START = '''"""Starts Abroadway's server, which Claude Desktop then talks to. The code is in jsa/mcp.py."""

from jsa.mcp import start

start()
'''


def manifest() -> dict:
    return {
        "manifest_version": "0.4",
        "name": NAME,
        "display_name": "Abroadway",
        "version": __version__,
        "description": "Search open jobs across Europe and compare countries, from a conversation.",
        "long_description": INSTRUCTIONS + "\n\nThe search runs on this computer. No account, no key, and nothing asked is "
                            "sent to Abroadway: only the public files with the postings are downloaded.",
        "author": {"name": "Domenico Perroni", "url": "https://github.com/D0M3N1C0X"},
        "repository": {"type": "git", "url": REPO},
        "homepage": url("index.en.html"),
        "documentation": f"{REPO}/blob/main/docs/assistants.md",
        "support": f"{REPO}/issues",
        "icon": "icon.png",
        "server": {"type": "uv", "entry_point": "server.py",
                   "mcp_config": {"command": "uv", "args": ["run", "--directory", "${__dirname}", "server.py"]}},
        "tools": [{"name": t["name"], "description": t["description"]} for t in TOOLS],
        "keywords": ["jobs", "europe", "relocation", "italy"],
        "license": "MIT",
        "privacy_policies": [url("privacy.en.html")],
        "compatibility": {"platforms": ["darwin", "win32", "linux"], "runtimes": {"python": ">=3.10"}},
    }


def project() -> str:
    return (f'[project]\nname = "{NAME}"\nversion = "{__version__}"\n'
            'description = "Abroadway inside an AI assistant"\nrequires-python = ">=3.10"\ndependencies = []\n')


def package() -> list[Path]:
    """The files of the package the server can come to use: every module it imports, wherever it does, and its data."""
    finder = ModuleFinder(path=[str(ROOT)])
    finder.import_hook("jsa.mcp")
    code = [Path(m.__file__) for name, m in finder.modules.items() if name.split(".")[0] == "jsa" and m.__file__]
    return sorted(code) + sorted(p for pattern in DATA for p in (ROOT / "jsa" / "data").glob(pattern) if p.is_file())


def bundle() -> bytes:
    files = {"manifest.json": json.dumps(manifest(), indent=2, ensure_ascii=False).encode(), "pyproject.toml": project().encode(),
             "server.py": START.encode(), "LICENSE": (ROOT / "LICENSE").read_bytes(),
             "icon.png": (ROOT / "docs" / "brand" / "icon-512.png").read_bytes()}
    files |= {p.resolve().relative_to(ROOT).as_posix(): p.read_bytes() for p in package()}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path("abroadway.mcpb"))
    args = parser.parse_args(argv)
    raw = bundle()
    args.out.write_bytes(raw)
    print(f"{args.out}: Abroadway {__version__}, {len(raw) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
