"""The public feed: every catalogue board, read once a night for everybody.

The web app scores postings in the visitor's browser, against a CV that never
leaves it. What it scores comes from here: static files, one per country,
rebuilt each night by a scheduled workflow and served as they are, with no
server and no account behind them.

    python3 tools/build_feed.py --out feed --previous previous-feed

What goes in is what the product promises:

- **only employers' own boards.** Every posting comes from a board in the
  catalogue, the applicant tracking system the employer publishes itself; no
  aggregator, no scraped portal.
- **only open postings.** A posting is published while its board still lists
  it. When a board cannot be read one night, its postings from the night before
  are kept for up to `CARRY_DAYS`, with the date they were last seen, rather
  than vanishing: a failed request is not a closed vacancy.
- **every board accounted for.** `sources.json` gives each board's state, ok,
  empty or error, with the error. A night when too many boards fail is a failed
  build: nothing is published and the previous feed stays up.
- **the facts a person needs before an hour of work**: the pay the posting
  states, how old it is, when it was last seen, whether it keeps coming back.
"""

from __future__ import annotations

import gzip
import io
import json
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable

from .freshness import signals
from .models import Job
from .pay import REFERENCE_RATES, RATES_NOTE, extract_pay, parse_ecb_rates
from .sources import ats
from .sources.ats import EUROPE, _REGION_EUROPE, _fold
from .util import FetchError, http_get, log

FEED_VERSION = 1
DESCRIPTION_CHARS = 3500     # what the browser scores on; the full text stays on the employer's page
CARRY_DAYS = 3               # a board that fails keeps its postings this long
KEEP_STATE_DAYS = 120        # closed postings remembered this long, to notice them coming back
MIN_BOARDS_OK = 0.6          # below this share of boards answering, the night is a failed build
WORKERS = 8
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
REMOTE = "remote"            # the shard for remote roles placed in Europe but in no one country

Fetch = Callable[[dict[str, Any]], list[Job]]


class FeedError(RuntimeError):
    """The night's build is not fit to publish."""


# --------------------------------------------------------------- reading

def board_key(entry: dict[str, Any]) -> str:
    return f"{entry.get('provider', '')}/{entry.get('handle', '')}"


def _fetch(entry: dict[str, Any]) -> list[Job]:
    return ats.fetch_company(entry, retries=2, timeout=30)


def read_boards(boards: list[dict[str, Any]], fetch: Fetch = _fetch,
                workers: int = WORKERS) -> tuple[list[tuple[str, Job]], list[dict[str, Any]]]:
    """Every board once. Returns (board key, job) pairs and one status row per board."""

    def one(entry: dict[str, Any]) -> tuple[dict[str, Any], list[Job]]:
        started = time.monotonic()
        status = {"board": board_key(entry), "company": entry.get("company", ""), "state": "ok",
                  "count": 0, "error": ""}
        try:
            jobs = fetch(entry)
        except Exception as exc:  # noqa: BLE001 - every failure becomes a recorded state, never an empty list
            status.update(state="error", error=f"{type(exc).__name__}: {exc}"[:300])
            jobs = []
        else:
            status.update(count=len(jobs), state="ok" if jobs else "empty")
        status["seconds"] = round(time.monotonic() - started, 1)
        return status, jobs

    pairs: list[tuple[str, Job]] = []
    statuses: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for status, jobs in pool.map(one, boards):
            statuses.append(status)
            pairs.extend((status["board"], job) for job in jobs)
    return pairs, statuses


def shard_for(job: Job) -> str:
    """The country file a posting belongs in; "" when it is not a European role."""
    if job.country in EUROPE:
        return job.country
    if job.country:
        return ""
    if job.remote == "remote" or _REGION_EUROPE.search(_fold(job.location)):
        return REMOTE if not ats.outside_europe_region(job.location) else ""
    return ""


def ecb_rates(get: Callable[..., str] = http_get) -> tuple[dict[str, float], str]:
    """Today's ECB reference rates, or the built-in ones with a note saying so."""
    try:
        rates = parse_ecb_rates(get(ECB_URL, timeout=20, retries=2))
        if len(rates) > 10:
            return rates, f"ECB reference rates, {date.today().isoformat()}"
    except (FetchError, ValueError) as exc:
        log.warning("ECB rates unavailable (%s): using the built-in ones", exc)
    return dict(REFERENCE_RATES), RATES_NOTE


# ----------------------------------------------------------------- state

def read_json_gz(path: Path) -> Any:
    """A gzipped JSON file, or the same JSON already unzipped (a web server may serve it so); None if unreadable."""
    try:
        raw = path.read_bytes()
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
    except (OSError, ValueError, EOFError, zlib.error):
        return None


def write_json_gz(path: Path, data: Any) -> int:
    """Deterministic gzip (no timestamp in the header), so an unchanged night changes no bytes."""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0, compresslevel=9) as handle:
        handle.write(raw)
    path.write_bytes(buffer.getvalue())
    return len(buffer.getvalue())


def previous_postings(previous: Path | None) -> dict[str, dict[str, Any]]:
    """Last night's published postings, by id, for carrying over boards that fail tonight."""
    out: dict[str, dict[str, Any]] = {}
    if not previous or not previous.is_dir():
        return out
    for path in sorted(previous.glob("jobs-*.json.gz")):
        shard = read_json_gz(path)
        for posting in (shard or {}).get("jobs", []):
            if isinstance(posting, dict) and posting.get("id"):
                out[posting["id"]] = posting
    return out


def merge_state(today: str, seen: dict[str, str], failed_boards: set[str],
                state: dict[str, dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Tonight's sightings folded into the record of every posting met before.

    `seen` maps job id to its board. A posting not seen tonight is closed,
    unless its board failed, in which case nothing is known and nothing changes.
    """
    counts = {"new": 0, "seen": 0, "reopened": 0, "closed": 0}
    out: dict[str, dict[str, Any]] = {}
    for job_id, board in seen.items():
        row = dict(state.get(job_id) or {})
        if not row:
            counts["new"] += 1
            row = {"first_seen": today, "reopened": 0}
        else:
            counts["seen"] += 1
            if row.get("closed_at"):
                counts["reopened"] += 1
                row["reopened"] = int(row.get("reopened", 0)) + 1
                row.pop("closed_at", None)
        row.update(board=board, last_seen=today)
        out[job_id] = row
    cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_STATE_DAYS)).isoformat()
    for job_id, row in state.items():
        if job_id in out:
            continue
        row = dict(row)
        if not row.get("closed_at") and row.get("board") not in failed_boards:
            row["closed_at"] = today
            counts["closed"] += 1
        if (row.get("closed_at") or row.get("last_seen") or today) >= cutoff:
            out[job_id] = row
    return out, counts


# ----------------------------------------------------------------- build

def posting(job: Job, row: dict[str, Any], rates: dict[str, float], today: str) -> dict[str, Any]:
    """One posting as the browser receives it."""
    job.first_seen = row.get("first_seen") or today
    job.last_seen = row.get("last_seen") or today
    pay = extract_pay(job, rates)
    fresh = signals(job, reopened=int(row.get("reopened", 0)), today=today)
    return {
        "id": job.id,
        "company": job.company,
        "title": job.title,
        "url": job.url,
        "location": job.location,
        "country": job.country,
        "remote": job.remote,
        "source": job.source,
        "posted_at": job.posted_at[:10],
        "first_seen": job.first_seen[:10],
        "verified": job.last_seen[:10],
        "description": job.description[:DESCRIPTION_CHARS],
        "description_cut": len(job.description) > DESCRIPTION_CHARS,
        "pay": pay.to_dict() if pay else None,
        "fresh": {k: fresh[k] for k in ("age_days", "label", "reopened", "flags")},
    }


def build(out: Path, boards: list[dict[str, Any]], *, previous: Path | None = None,
          fetch: Fetch = _fetch, rates: tuple[dict[str, float], str] | None = None,
          today: str | None = None, min_ok: float = MIN_BOARDS_OK) -> dict[str, Any]:
    """Read every board, write the feed into `out`, return the index. Raises FeedError, writing nothing,
    when the night is not fit to publish."""
    today = today or date.today().isoformat()
    rate_table, rates_note = rates or ecb_rates()
    pairs, statuses = read_boards(boards, fetch)

    answered = sum(1 for s in statuses if s["state"] != "error")
    if boards and answered / len(boards) < min_ok:
        raise FeedError(f"only {answered} of {len(boards)} boards answered: not publishing tonight")

    failed = {s["board"] for s in statuses if s["state"] == "error"}
    jobs: dict[str, tuple[str, Job]] = {}
    for board, job in pairs:
        jobs.setdefault(job.id, (board, job))

    state_file = previous / "state.json.gz" if previous else None
    state = (read_json_gz(state_file) if state_file else None) or {}
    state, counts = merge_state(today, {job_id: board for job_id, (board, _) in jobs.items()}, failed,
                                state.get("postings", {}) if isinstance(state, dict) else {})

    shards: dict[str, list[dict[str, Any]]] = {}
    outside = 0
    for job_id, (_, job) in jobs.items():
        shard = shard_for(job)
        if not shard:
            outside += 1
            continue
        shards.setdefault(shard, []).append(posting(job, state[job_id], rate_table, today))

    # Boards that failed tonight: last night's postings, as they were, while they are recent enough.
    carried = 0
    oldest = (date.fromisoformat(today) - timedelta(days=CARRY_DAYS)).isoformat()
    for job_id, old in previous_postings(previous).items():
        row = state.get(job_id) or {}
        if job_id in jobs or row.get("board") not in failed or (old.get("verified") or "") < oldest:
            continue
        shard = str(old["country"]) if old.get("country") in EUROPE else REMOTE
        shards.setdefault(shard, []).append(old)
        carried += 1

    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("jobs-*.json.gz"):
        stale.unlink()
    countries: dict[str, dict[str, Any]] = {}
    for shard, items in sorted(shards.items()):
        items.sort(key=lambda p: (p["company"].lower(), p["title"].lower(), p["id"]))
        name = f"jobs-{shard}.json.gz"
        size = write_json_gz(out / name, {"version": FEED_VERSION, "generated": today, "shard": shard,
                                          "jobs": items})
        countries[shard] = {"file": name, "jobs": len(items), "bytes": size,
                            "with_pay": sum(1 for p in items if p.get("pay"))}
    write_json_gz(out / "state.json.gz", {"version": FEED_VERSION, "postings": state})
    sources = sorted(statuses, key=lambda s: (s["state"] != "error", s["state"] != "empty", s["board"]))
    (out / "sources.json").write_text(json.dumps({"generated": today, "boards": sources},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    index = {
        "version": FEED_VERSION,
        "generated": today,
        "rates": {"note": rates_note, "eur_per": {k: v for k, v in sorted(rate_table.items())}},
        "boards": {state_name: sum(1 for s in statuses if s["state"] == state_name)
                   for state_name in ("ok", "empty", "error")},
        "postings": sum(c["jobs"] for c in countries.values()),
        "outside_europe": outside,
        "carried_over": carried,
        "changes": counts,
        "countries": countries,
    }
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index


def summary(index: dict[str, Any]) -> Iterable[str]:
    boards = index["boards"]
    yield (f"{index['postings']} postings in {len(index['countries'])} files · boards: {boards['ok']} ok, "
           f"{boards['empty']} empty, {boards['error']} failed · {index['carried_over']} carried over")
    changes = index["changes"]
    yield (f"new {changes['new']} · still open {changes['seen']} · back again {changes['reopened']} · "
           f"closed {changes['closed']} · outside Europe {index['outside_europe']}")
    yield f"rates: {index['rates']['note']}"
