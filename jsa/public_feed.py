"""The public feed, read from the project's site: the postings the web app searches, for whoever has no browser at hand.

`jsa mcp` searches it. What is fetched are the same files the web app fetches: a country's list of postings, and the
numbered files with their texts. The site therefore learns which files were asked for, and never the job, the languages
or the skills somebody searched with: the search runs here.

Each night's feed has a folder of its own in the cache, named after its date and its index, so that a list and the texts
it points to are always of the same night. Without a connection the last one fetched is used, and `stale` says so.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .feed import read_json_gz
from .public_site import SITE
from .util import FetchError, http_bytes

log = logging.getLogger("jsa")

RECHECK = 3600        # seconds before the site is asked again whether there is a newer feed
KEPT = 2              # nights kept on disk: another program may still be reading the one before
WORKERS = 8
_NIGHT = re.compile(r"\d{4}-\d{2}-\d{2}-[0-9a-f]{12}")
_SHARD = re.compile(r"[A-Z]{2}|remote")

Get = Callable[[str], bytes]


class PublicFeed:
    def __init__(self, cache: Path, site: str = SITE, get: Get = http_bytes, clock: Callable[[], float] = time.time) -> None:
        self.cache = cache
        self.site = site.rstrip("/") + "/"
        self.index: dict[str, Any] = {}
        self.folder = cache
        self.stale = ""              # why the feed on disk is used instead of the site's, "" when it is the site's
        self._get = get
        self._clock = clock
        self._checked: float | None = None

    # ------------------------------------------------------------- index

    @property
    def due(self) -> bool:
        """Whether it is time to ask the site for a newer feed."""
        return self._checked is None or self._clock() - self._checked >= RECHECK

    def refresh(self) -> bool:
        """Read the feed's index, from the site when it is time to. True when the feed is not the one read before."""
        if not self.due:
            return False
        before = self.folder
        try:
            raw = self._get(self.site + "app/feed/index.json")
            index = json.loads(raw)
            if not isinstance(index, dict) or not index.get("countries"):
                raise FetchError(f"{self.site} has no feed at the moment")
            night = f"{str(index.get('generated', ''))[:10]}-{hashlib.sha256(raw).hexdigest()[:12]}"
            if not _NIGHT.fullmatch(night):
                raise FetchError(f"{self.site} has a feed without a date")
            self.folder, self.index, self.stale = self.cache / night, index, ""
            _write(self.folder / "index.json", raw)
            self._drop_old()
        except (FetchError, ValueError) as exc:
            if not self.index and not self._last_on_disk():
                raise FetchError(f"The feed cannot be reached and none was fetched before: {exc}") from exc
            log.warning("the feed cannot be reached, using the one of %s: %s", self.date, exc)
            self.stale = f"The site could not be reached: this is the feed of {self.date}, fetched before."
        self._checked = self._clock()
        return self.folder != before

    def _nights(self) -> list[Path]:
        """The feeds on disk, the last fetched first."""
        found = [p for p in self.cache.glob("*") if p.is_dir() and _NIGHT.fullmatch(p.name) and (p / "index.json").is_file()]
        return sorted(found, key=lambda p: ((p / "index.json").stat().st_mtime, p.name), reverse=True)

    def _last_on_disk(self) -> bool:
        for folder in self._nights():
            try:
                index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(index, dict) and index.get("countries"):
                self.folder, self.index = folder, index
                return True
        return False

    def _drop_old(self) -> None:
        for folder in [p for p in self._nights() if p != self.folder][KEPT - 1:]:
            shutil.rmtree(folder, ignore_errors=True)

    # ------------------------------------------------------------- files

    @property
    def date(self) -> str:
        return str(self.index.get("generated", ""))

    @property
    def countries(self) -> list[str]:
        """The countries the feed has postings of. "remote" is not one: it holds those of no single country."""
        return [c for c in self.index.get("countries", {}) if c != "remote" and _SHARD.fullmatch(c)]

    def fetch_shards(self, shards: Iterable[str]) -> list[str]:
        """Have these countries' lists on disk. Returns those that could not be fetched."""
        names = {s: f"jobs-{s}.json.gz" for s in shards if _SHARD.fullmatch(s)}
        return self._fetch(names)

    def fetch_texts(self, numbers: Iterable[int]) -> list[int]:
        """Have these files of texts on disk. Returns those that could not be fetched."""
        return self._fetch({int(n): f"texts/{int(n)}.json.gz" for n in numbers})

    def where(self) -> dict[str, Any]:
        """One job, every country: the figures of the page "Where it pays to go". Empty when they are not there."""
        if self._fetch({"where": "where.json"}):
            return {}
        data = read_json_gz(self.folder / "where.json")
        return data if isinstance(data, dict) else {}

    def _fetch(self, names: dict[Any, str]) -> list[Any]:
        wanted = [(key, name) for key, name in names.items() if not (self.folder / name).is_file()]

        def one(item: tuple[Any, str]) -> Any:
            key, name = item
            try:
                _write(self.folder / name, self._get(f"{self.site}app/feed/{name}"))
                return None
            except (FetchError, OSError) as exc:
                log.warning("%s could not be fetched: %s", name, exc)
                return key

        if not wanted:
            return []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return [key for key in pool.map(one, wanted) if key is not None]


def _write(path: Path, raw: bytes) -> None:
    """The whole file or nothing: another program may be reading the same cache."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.{os.getpid()}")
    partial.write_bytes(raw)
    os.replace(partial, path)
