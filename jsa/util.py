"""Small shared helpers. Standard library only."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import zlib
from datetime import datetime, timezone
from html import unescape as unescape_html
from pathlib import Path
from typing import Any

USER_AGENT = os.environ.get(
    "JSA_USER_AGENT",
    "job-search-agent/1.0 (personal job search; +https://github.com/D0M3N1C0X/job-search-agent)",
)

log = logging.getLogger("jsa")


class FetchError(RuntimeError):
    """Raised when a source cannot be reached or returns an unusable payload."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


# Certificate stores move around: a Homebrew or python.org interpreter on macOS
# often ships without a usable CA bundle, which makes every HTTPS call fail with
# CERTIFICATE_VERIFY_FAILED even though curl works fine. Find a real bundle once
# rather than making the user run a post-install script.
_CA_CANDIDATES = [
    "/etc/ssl/cert.pem",                       # macOS system bundle (what curl uses)
    "/etc/ssl/certs/ca-certificates.crt",      # Debian/Ubuntu
    "/etc/pki/tls/certs/ca-bundle.crt",        # Fedora/RHEL
    "/usr/local/etc/openssl@3/cert.pem",
    "/opt/homebrew/etc/openssl@3/cert.pem",
]


def _ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if context.cert_store_stats().get("x509_ca", 0):
        return context
    for candidate in [os.environ.get("SSL_CERT_FILE")] + _CA_CANDIDATES:
        if candidate and Path(candidate).exists():
            try:
                context.load_verify_locations(cafile=candidate)
            except OSError:
                continue
            if context.cert_store_stats().get("x509_ca", 0):
                log.debug("using CA bundle %s", candidate)
                return context
    try:
        import certifi  # optional; only used if the environment already has it

        context.load_verify_locations(cafile=certifi.where())
    except Exception:  # noqa: BLE001 - we simply have no better bundle to offer
        if sys.platform != "emscripten":     # in the browser (Pyodide) the engine opens no connection at all
            log.warning("no CA bundle found — HTTPS verification may fail")
    return context


_SSL = _ssl_context()
_SYSTEM_ROOTS_LOADED = False
_MAC_ROOTS = "/System/Library/Keychains/SystemRootCertificates.keychain"


def _add_system_roots() -> bool:
    """Add the macOS keychain's root certificates to the context, once.

    The PEM bundle in /etc/ssl lags the keychain on older macOS: a site using
    a root issued since (GlobalSign R46, for ec.europa.eu) fails here while
    curl, which reads the keychain, succeeds. Read lazily, on the first
    failure, so no command pays for it otherwise. True if anything was added.
    """
    global _SYSTEM_ROOTS_LOADED
    if _SYSTEM_ROOTS_LOADED or sys.platform != "darwin" or not Path(_MAC_ROOTS).exists():
        return False
    _SYSTEM_ROOTS_LOADED = True
    import subprocess

    try:
        pem = subprocess.run(["security", "find-certificate", "-a", "-p", _MAC_ROOTS],
                             capture_output=True, text=True, timeout=10, check=True).stdout
        _SSL.load_verify_locations(cadata=pem)
    except (OSError, subprocess.SubprocessError, ssl.SSLError, ValueError) as exc:
        log.debug("could not read the macOS root certificates: %s", exc)
        return False
    return True


def now() -> str:
    """Current UTC timestamp, second precision, ISO-8601."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return now()[:10]


def days_between(earlier: str | None, later: str | None = None) -> int | None:
    """Whole days between two ISO timestamps. None if either is missing."""
    if not earlier:
        return None
    try:
        a = datetime.fromisoformat(earlier)
        b = datetime.fromisoformat(later) if later else datetime.now(timezone.utc)
    except ValueError:
        return None
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    if b.tzinfo is None:
        b = b.replace(tzinfo=timezone.utc)
    return (b - a).days


_HOSTLIKE = re.compile(r"[\w-]+(\.[\w-]+)+(/|$)")


def safe_url(url: str | None) -> str:
    """The URL if it is a web link, otherwise "".

    Posting URLs come from feeds other people write, and they end up in an
    `href`, in `open` on macOS and in a browser. A `javascript:` link runs code
    in the dashboard the moment it is clicked; a `file:` URL or a bare path
    makes `open` launch whatever it names. Only http(s) survives. A scheme-less
    "www.example.com/jobs/1", which is how people paste into `jsa add`, gets
    https added rather than being thrown away.
    """
    value = (url or "").strip()
    if re.match(r"(?i)https?://\S", value):
        return value
    if _HOSTLIKE.match(value):
        return "https://" + value
    return ""


# A Greenhouse board with every description inlined is a few megabytes. Nothing
# legitimate comes close to this; a misbehaving server or a gzip bomb does.
MAX_RESPONSE = 32 * 1024 * 1024


class TruncatedResponse(OSError):
    """The connection closed before the body was complete.

    An OSError so http_get retries it like any other dropped connection. It is
    never returned, so half a JSON document is never parsed or cached.
    """


def _read_capped(resp: Any, url: str) -> bytes:
    raw: bytes = resp.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise FetchError(f"{url} -> response larger than {MAX_RESPONSE // 2**20} MB, refused")
    # read(n) returns short where read() would raise IncompleteRead.
    declared = resp.headers.get("Content-Length") or ""
    if declared.isdigit() and len(raw) < int(declared):
        raise TruncatedResponse(f"body ended after {len(raw)} of {declared} bytes")
    if resp.headers.get("Content-Encoding") != "gzip":
        return raw
    # One decompressor per gzip member, as gzip.decompress does, each capped by
    # what is left of the budget so a bomb stops at the limit, not after it.
    body, data = b"", raw
    while data:
        inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            body += inflater.decompress(data, MAX_RESPONSE + 1 - len(body))
        except zlib.error as exc:
            raise FetchError(f"{url} -> corrupt gzip body ({exc})") from exc
        if len(body) > MAX_RESPONSE or inflater.unconsumed_tail:
            raise FetchError(f"{url} -> response inflates past {MAX_RESPONSE // 2**20} MB, refused")
        if not inflater.eof:
            raise TruncatedResponse("gzip body ended mid-stream")
        data = inflater.unused_data
    return body


def _request(url: str, headers: dict[str, str], data: bytes | None, timeout: int, retries: int) -> tuple[bytes, str]:
    """The response's body and charset. Retries on 429/5xx and dropped connections, with exponential backoff."""
    # urllib also speaks file:// and ftp://; nothing this tool fetches does.
    if not re.match(r"(?i)https?://", url):
        raise FetchError(f"{url} -> only http(s) URLs are fetched")
    delay = 1.0
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            # The scheme was checked at the top: http(s) only.
            req = urllib.request.Request(url, data=data, headers=headers)  # noqa: S310
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:  # noqa: S310
                return _read_capped(resp, url), resp.headers.get_content_charset() or "utf-8"
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in (403, 404, 410):
                raise FetchError(f"{url} -> HTTP {exc.code}", status=exc.code) from exc
            if exc.code not in (408, 425, 429, 500, 502, 503, 504) or attempt == retries:
                raise FetchError(f"{url} -> HTTP {exc.code}", status=exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if "CERTIFICATE_VERIFY_FAILED" in str(exc) and _add_system_roots():
                continue  # retry at once with the keychain's roots; not a server problem
            if attempt == retries:
                raise FetchError(f"{url} -> {exc}") from exc
        log.debug("retry %s/%s for %s in %.1fs", attempt, retries, url, delay)
        time.sleep(delay)
        delay *= 2
    raise FetchError(f"{url} -> {last_error}")


def http_bytes(url: str, *, timeout: int = 30, retries: int = 3) -> bytes:
    """GET a file as it is, for what is not text: the public feed's gzipped files."""
    return _request(url, {"User-Agent": USER_AGENT, "Accept": "*/*"}, None, timeout, retries)[0]


def http_get(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    retries: int = 3,
    cache_dir: Path | None = None,
    cache_ttl: int = 900,
    body: Any = None,
) -> str:
    """GET a URL (or POST `body` as JSON) and return the decoded response.

    Retries on 429/5xx with exponential backoff. Optionally serves from an
    on-disk cache, which keeps repeated runs (and the test suite) offline-ish
    and polite to the sources.
    """
    cache_file = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        key = url if body is None else url + "\n" + json.dumps(body, sort_keys=True)
        cache_file = cache_dir / (hashlib.sha256(key.encode()).hexdigest()[:32] + ".json")
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime < cache_ttl:
            return cache_file.read_text(encoding="utf-8")

    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/xml, text/html;q=0.9, */*;q=0.8",
        "Accept-Encoding": "gzip",
        "Accept-Language": "en",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    req_headers.update(headers or {})

    raw, charset = _request(url, req_headers, data, timeout, retries)
    try:
        text = raw.decode(charset, errors="replace")
    except LookupError:  # a charset Python has never heard of
        text = raw.decode("utf-8", errors="replace")
    if cache_file is not None:
        cache_file.write_text(text, encoding="utf-8")
    return text


def http_json(url: str, **kwargs: Any) -> Any:
    body = http_get(url, **kwargs)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise FetchError(f"{url} -> response was not JSON ({exc})") from exc


_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")
_BLANKS = re.compile(r"\n{3,}")

def html_to_text(html: str) -> str:
    """Flatten an HTML job description into readable plain text.

    Entities are decoded once, after the tags are gone, and all of them: a
    short table used to leave "M&uuml;nchen" and "Krak&oacute;w" in the text,
    where neither the reader nor the location gate could recognise them, and
    decoding &amp; before &lt; turned a literal "&lt;" into a tag.
    """
    if not html:
        return ""
    # Greenhouse sends the HTML itself entity-escaped. Undo that layer first,
    # so its tags are tags and its text keeps exactly one layer of entities.
    if "<" not in html and "&lt;" in html:
        html = unescape_html(html)
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|h[1-6]|tr)>", "\n", text)
    text = re.sub(r"(?i)<li\b[^>]*>", "• ", text)
    text = _TAG.sub(" ", text)
    text = unescape_html(text).replace("\xa0", " ")
    text = _WS.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANKS.sub("\n\n", text).strip()


_ENTITY_REF = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]{1,31});")


def decode_entities(text: str) -> str:
    """Decode the entity references left in text that is already plain.

    For descriptions stored before html_to_text decoded every entity. Unlike
    html_to_text it strips nothing, and it only decodes complete references
    ending in ";": HTML also honours a few without one, which would turn a
    literal "&notice" in plain text into "¬ice".
    """
    return _ENTITY_REF.sub(lambda m: unescape_html(m.group(0)), text).replace("\xa0", " ")


def spreadsheet_safe(value: Any) -> str:
    """Text a spreadsheet shows as text rather than evaluating as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def slugify(value: str, max_length: int = 48) -> str:
    """Filesystem-safe slug, used for output filenames."""
    value = unicodedata.normalize("NFKD", value or "")
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return (value[:max_length].rstrip("_") or "item")


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)-7s %(message)s",
    )
