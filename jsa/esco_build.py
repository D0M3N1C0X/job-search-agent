"""The ESCO occupations and skills, read from the European Commission's web service.

ESCO is the EU's classification of occupations and skills: about three thousand
occupations, each with its ISCO-08 code, its names in the 28 ESCO languages and
the skills it needs. It is what lets a CV written in Italian find a posting
titled "Personalreferent": both are the same occupation.

Two steps, so the network is needed once:

* `crawl` walks the web service from the ten ISCO major groups down every
  `narrower…` link to the occupations, then reads their skills, and keeps
  everything in one dump. It runs on GitHub Actions (`.github/workflows/esco.yml`).
* `pack` shapes the dump into the small files the matcher reads
  (`jsa/data/esco/`), offline, as often as the shaping changes.

The web service documents little of its responses, so every field is read
defensively, and the first response of each kind is kept in the dump to show
what was actually returned.
"""

from __future__ import annotations

import logging
import re
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .feed import write_json_gz

log = logging.getLogger("jsa")

API = "https://ec.europa.eu/esco/api"
# The service still answers with v1.0.9 unless asked for a newer version.
VERSION = "v1.2.0"
LANGUAGES = ("ar", "bg", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "ga", "hr", "hu", "is", "it",
             "lt", "lv", "mt", "nl", "no", "pl", "pt", "ro", "sk", "sl", "sv", "uk")
ISCO_PREFIX = "http://data.europa.eu/esco/isco/C"
OCCUPATION_PREFIX = "http://data.europa.eu/esco/occupation/"
SKILL_PREFIX = "http://data.europa.eu/esco/skill/"
# Two occupations known to exist (call centre agent, contact centre supervisor): the probe asks for both in one call.
PROBE = (OCCUPATION_PREFIX + "0ededdc2-050a-4ec3-8e70-6295105fcd19",
         OCCUPATION_PREFIX + "9d2aae3e-cbfe-409f-86cc-7cef9cd0435a")
BATCH = 40
WORKERS = 4
# ISCO-08 has 619 groups and ESCO about 3,000 occupations and 13,900 skills; far fewer means the crawl broke.
EXPECT_MIN = {"groups": 500, "occupations": 2500, "skills": 8000}
MAX_ERROR_SHARE = 0.02
SAMPLE_CHARS = 4000
ATTRIBUTION = "This service uses the ESCO classification of the European Commission."

Fetch = Callable[[str], Any]


class CrawlError(RuntimeError):
    """The crawl read too little, or failed too often, to be used."""


# ---------------------------------------------------------------- reading one response


def _texts(value: Any) -> list[str]:
    """Every string in a label value, whatever its shape: "x", ["x", "y"], {"label": "x"}, [{"literal": "x"}]."""
    if isinstance(value, str):
        text = " ".join(value.split())
        return [text] if text else []
    if isinstance(value, list):
        return [t for item in value for t in _texts(item)]
    if isinstance(value, dict):
        for key in ("label", "literal", "value"):
            if key in value:
                return _texts(value[key])
    return []


def labels(resource: dict[str, Any], language: str = "en") -> dict[str, list[str]]:
    """Names per language, the preferred one first, without repeats.

    Read from `preferredLabel` / `alternativeLabel` (objects keyed by language),
    `preferredTerm` / `alternativeTerm` where those are given instead, and, when
    nothing else is there, `title` in the language asked.
    """
    out: dict[str, list[str]] = {}

    def add(lang: str, texts: Iterable[str]) -> None:
        if not re.fullmatch(r"[a-z]{2}", lang or ""):
            return
        names = out.setdefault(lang, [])
        for text in texts:
            if text not in names:
                names.append(text)

    for key in ("preferredLabel", "preferredTerm", "alternativeLabel", "alternativeTerm"):
        value = resource.get(key)
        if isinstance(value, dict):
            for lang, texts in value.items():
                add(str(lang), _texts(texts))
    if not out.get(language):
        add(language, _texts(resource.get("title")))
    return {lang: names for lang, names in out.items() if names}


def links(resource: dict[str, Any], *keys: str, prefix: str = "") -> list[dict[str, Any]]:
    """The link objects under `_links` with one of these keys, or any key starting with `prefix`."""
    found: list[dict[str, Any]] = []
    for key, value in (resource.get("_links") or {}).items():
        if key in keys or (prefix and key.startswith(prefix)):
            items = value if isinstance(value, list) else [value]
            found += [item for item in items if isinstance(item, dict) and isinstance(item.get("uri"), str)]
    return found


def resources(payload: Any) -> list[dict[str, Any]]:
    """The resources in a response: one resource, or several under `_embedded` (a list or an object by URI)."""
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("uri"), str):
        return [payload]
    embedded = payload.get("_embedded")
    if isinstance(embedded, dict):
        embedded = list(embedded.values())
    if isinstance(embedded, list):
        return [r for r in embedded if isinstance(r, dict) and isinstance(r.get("uri"), str)]
    return []


def isco_code(uri: str) -> str:
    """'http://data.europa.eu/esco/isco/C2423' -> '2423'."""
    return uri[len(ISCO_PREFIX):] if uri.startswith(ISCO_PREFIX) else ""


def kind_of(uri: str) -> str:
    if uri.startswith(ISCO_PREFIX):
        return "group"
    if uri.startswith(OCCUPATION_PREFIX):
        return "occupation"
    if uri.startswith(SKILL_PREFIX):
        return "skill"
    return ""


def parse_group(resource: dict[str, Any], language: str = "en") -> dict[str, Any]:
    return {"code": isco_code(resource["uri"]), "labels": labels(resource, language)}


def parse_occupation(resource: dict[str, Any], language: str = "en") -> dict[str, Any]:
    code = resource.get("code") if isinstance(resource.get("code"), str) else ""
    broader = links(resource, "broaderIscoGroup", "broaderOccupation", "broaderConcept")
    return {
        "code": code,
        "labels": labels(resource, language),
        "broader": sorted({b["uri"] for b in broader}),
        "essential": sorted({s["uri"] for s in links(resource, "hasEssentialSkill")}),
        "optional": sorted({s["uri"] for s in links(resource, "hasOptionalSkill")}),
    }


def parse_skill(resource: dict[str, Any], language: str = "en") -> dict[str, Any]:
    types = [t["uri"].rstrip("/").rsplit("/", 1)[-1] for t in links(resource, "hasSkillType")]
    return {"labels": labels(resource, language), "type": types[0] if types else ""}


def children(resource: dict[str, Any]) -> list[str]:
    """Every narrower group or occupation this resource links to."""
    return sorted({c["uri"] for c in links(resource, prefix="narrower") if kind_of(c["uri"]) in ("group", "occupation")})


# ---------------------------------------------------------------- the crawl


def resource_url(endpoint: str, uris: list[str], *, version: str = VERSION, language: str = "en",
                 api: str = API) -> str:
    key = "uris" if len(uris) > 1 else "uri"
    query = [(key, u) for u in uris] + [("language", language)]
    if version:
        query.append(("selectedVersion", version))
    return f"{api}/resource/{endpoint}?{urllib.parse.urlencode(query)}"


def _sample(payload: Any) -> str:
    import json

    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True)
    return text if len(text) <= SAMPLE_CHARS else text[:SAMPLE_CHARS] + "\n…"


@dataclass
class Crawl:
    fetch: Fetch
    version: str = VERSION
    api: str = API
    batch: int = BATCH
    workers: int = WORKERS
    groups: dict[str, dict[str, Any]] = field(default_factory=dict)
    occupations: dict[str, dict[str, Any]] = field(default_factory=dict)
    skills: dict[str, dict[str, Any]] = field(default_factory=dict)
    samples: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    calls: int = 0
    warnings: list[str] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    endpoints: dict[str, str] = field(default_factory=lambda: {"group": "concept", "occupation": "occupation",
                                                                "skill": "skill"})

    def get(self, endpoint: str, uris: list[str]) -> list[dict[str, Any]]:
        url = resource_url(endpoint, uris, version=self.version, api=self.api)
        with self.lock:
            self.calls += 1
        payload = self.fetch(url)
        found = resources(payload)
        kind = kind_of(uris[0])
        with self.lock:
            if found and kind not in self.samples:
                self.samples[kind] = f"GET {url}\n{_sample(payload)}"
        return found

    def probe(self) -> None:
        """Decide how to ask: which version the service accepts, where ISCO groups live, and whether
        several URIs fit in one call."""
        first_group = ISCO_PREFIX + "2"
        for version in dict.fromkeys((self.version, "")):
            self.version = version
            for endpoint in ("concept", "occupation"):
                try:
                    found = self.get(endpoint, [first_group])
                except Exception as exc:  # noqa: BLE001 - try the next endpoint, then report
                    log.info("ISCO groups via /resource/%s (version %r) failed: %s", endpoint, version, exc)
                    continue
                if found:
                    self.endpoints["group"] = endpoint
                    if version != VERSION:
                        self.warnings.append(f"{VERSION} refused: read the service's default version")
                    self._probe_batch()
                    return
        raise CrawlError("neither /resource/concept nor /resource/occupation returned the ISCO group C2")

    def _probe_batch(self) -> None:
        try:
            got = {r["uri"] for r in self.get("occupation", list(PROBE))}
        except Exception as exc:  # noqa: BLE001 - any failure here means: ask one at a time
            log.info("probe for several URIs per call failed: %s", exc)
            got = set()
        if not set(PROBE) <= got:
            log.info("the service answers one URI per call (probe got %d of %d)", len(got), len(PROBE))
            self.batch = 1

    def read(self, uris: list[str]) -> list[dict[str, Any]]:
        """All these URIs (of one kind), in batches, in parallel; a failed batch is retried one URI at a time."""
        if not uris:
            return []
        endpoint = self.endpoints[kind_of(uris[0])]
        chunks = [uris[i:i + self.batch] for i in range(0, len(uris), self.batch)]

        def one(chunk: list[str]) -> list[dict[str, Any]]:
            try:
                return self.get(endpoint, chunk)
            except Exception as exc:  # noqa: BLE001 - recorded, then retried singly or counted
                if len(chunk) == 1:
                    with self.lock:
                        self.errors.append(f"{chunk[0]}: {exc}")
                    return []
                return [r for u in chunk for r in one([u])]

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            return [r for found in pool.map(one, chunks) for r in found]

    def run(self) -> None:
        started = time.monotonic()
        self.probe()
        pending = [ISCO_PREFIX + str(d) for d in range(10)]
        seen: set[str] = set()
        while pending:
            batch = sorted(set(pending) - seen)
            seen.update(batch)
            pending = []
            for kind in ("group", "occupation"):
                for resource in self.read([u for u in batch if kind_of(u) == kind]):
                    uri = resource["uri"]
                    if kind_of(uri) == "group":
                        self.groups[uri] = parse_group(resource)
                    elif kind_of(uri) == "occupation":
                        self.occupations[uri] = parse_occupation(resource)
                    pending += children(resource)
            log.info("%d groups, %d occupations so far, %d calls, %.0fs", len(self.groups),
                     len(self.occupations), self.calls, time.monotonic() - started)
        wanted = sorted({s for occ in self.occupations.values() for s in occ["essential"] + occ["optional"]})
        for resource in self.read(wanted):
            if kind_of(resource["uri"]) == "skill":
                self.skills[resource["uri"]] = parse_skill(resource)
        log.info("%d skills, %d calls, %d errors, %.0fs", len(self.skills), self.calls, len(self.errors),
                 time.monotonic() - started)

    def check(self) -> list[str]:
        """What makes the crawl unusable, if anything: too few of a kind, or too many failed calls."""
        problems = [f"only {len(getattr(self, kind))} {kind} (expected at least {least})"
                    for kind, least in EXPECT_MIN.items() if len(getattr(self, kind)) < least]
        if self.calls and len(self.errors) > MAX_ERROR_SHARE * self.calls:
            problems.append(f"{len(self.errors)} failed calls of {self.calls}")
        return problems

    def dump(self, built: str) -> dict[str, Any]:
        return {"source": self.api, "version": self.version, "built": built, "attribution": ATTRIBUTION,
                "calls": self.calls, "batch": self.batch, "endpoints": self.endpoints,
                "warnings": self.warnings, "errors": self.errors[:200], "samples": self.samples,
                "groups": self.groups, "occupations": self.occupations, "skills": self.skills}


# ---------------------------------------------------------------- packing for the matcher

PACK_VERSION = 2


def pack(dump: dict[str, Any], out: Path, languages: Iterable[str] = LANGUAGES) -> dict[str, Any]:
    """Write `core.json.gz`, one `labels-<lang>.json.gz` per language, and `index.json`.

    The core file holds the structure, by position: occupations as
    [uuid, ESCO code, ISCO group, parent position or -1, essential skill
    positions, optional skill positions], skills as their type, groups as
    their ISCO code. A language file holds, at the same positions, each
    occupation's preferred name to show, its names as the matcher compares
    them (`title_key`: [from the preferred name], [from the others]), each
    skill's names in `canonical` form, and each group's name; a browser loads
    only the languages it needs, and loading does no text work.

    Only the names the matcher can use are kept: occupation names short
    enough to be a job title, skill names short enough to be written in a
    posting as they are. `index.json` records `TITLE_KEYS`, and a few names
    with their keys so the tests can tell when the packed keys are stale.
    """
    import json

    from .esco import KEYWORD_MAX_WORDS, SKILL_MAX_WORDS, TITLE_KEYS, TITLE_MAX_WORDS, split_label, title_key
    from .models import canonical

    def keys(names: list[str]) -> list[str]:
        out = [title_key(part) for name in names for part in split_label(name)]
        return list(dict.fromkeys(k for k in out if len(k) >= 3 and len(k.split()) <= TITLE_MAX_WORDS))

    def titles(names: list[str]) -> list[list[str]]:
        preferred = keys(names[:1])
        return [preferred, [k for k in keys(names[1:]) if k not in preferred]]

    def keywords(names: list[str], kind: str) -> list[str]:
        longest = KEYWORD_MAX_WORDS if kind == "knowledge" else SKILL_MAX_WORDS
        return list(dict.fromkeys(k for n in names if len(k := canonical(n)) >= 3 and len(k.split()) <= longest))

    out.mkdir(parents=True, exist_ok=True)
    occ_uris = sorted(dump["occupations"], key=lambda u: (dump["occupations"][u]["code"], u))
    skill_uris = sorted(dump["skills"])
    group_codes = sorted(isco_code(u) for u in dump["groups"])
    occ_pos = {u: i for i, u in enumerate(occ_uris)}
    skill_pos = {u: i for i, u in enumerate(skill_uris)}

    def parent(occ: dict[str, Any]) -> int:
        ups = [occ_pos[b] for b in occ.get("broader", []) if b in occ_pos]
        return ups[0] if ups else -1

    occupations = []
    for uri in occ_uris:
        occ = dump["occupations"][uri]
        occupations.append([uri.rsplit("/", 1)[-1], occ["code"], occ["code"].split(".")[0], parent(occ),
                            [skill_pos[s] for s in occ["essential"] if s in skill_pos],
                            [skill_pos[s] for s in occ["optional"] if s in skill_pos]])
    skills = [dump["skills"][u].get("type", "") for u in skill_uris]   # by position; their URIs are in the dump
    groups_by_code = {isco_code(u): g for u, g in dump["groups"].items()}
    files: dict[str, int] = {"core.json.gz": write_json_gz(out / "core.json.gz", {
        "occupations": occupations, "skills": skills, "groups": group_codes})}
    counts: dict[str, dict[str, int]] = {}
    sample: dict[str, list[str]] = {}
    def shown(names: list[str]) -> str:
        return (split_label(names[0]) or [""])[0] if names else ""

    for lang in languages:
        names: dict[str, list[Any]] = {
            "occupations": [shown(dump["occupations"][u]["labels"].get(lang, [])) for u in occ_uris],
            "titles": [titles(dump["occupations"][u]["labels"].get(lang, [])) for u in occ_uris],
            "skills": [keywords(dump["skills"][u]["labels"].get(lang, []), dump["skills"][u].get("type", ""))
                       for u in skill_uris],
            "groups": [(groups_by_code[c]["labels"].get(lang) or [""])[0] for c in group_codes],
        }
        counts[lang] = {kind: sum(1 for n in names[kind] if n) for kind in ("occupations", "skills", "groups")}
        for at in (0, len(occ_uris) // 2, len(occ_uris) - 1):      # spot checks for the tests: name -> keys
            label = dump["occupations"][occ_uris[at]]["labels"].get(lang, [])
            if label:
                sample[f"{lang}:{label[0]}"] = keys(label[:1])
        name = f"labels-{lang}.json.gz"
        files[name] = write_json_gz(out / name, names)
    index = {"pack": PACK_VERSION, "title_keys": TITLE_KEYS, "sample": sample,
             "source": dump.get("source", API), "version": dump.get("version", ""),
             "built": dump.get("built", ""), "attribution": dump.get("attribution", ATTRIBUTION),
             "counts": {"occupations": len(occupations), "skills": len(skills), "groups": len(group_codes)},
             "named": counts, "files": files}
    (out / "index.json").write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return index
