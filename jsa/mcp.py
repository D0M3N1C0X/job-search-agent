"""Abroadway inside an AI assistant: `jsa mcp`, a server of the Model Context Protocol on standard input and output.

An assistant that speaks the protocol (Claude, Cursor, VS Code and others) starts this program on the person's own
computer and can then search the public feed, read one posting and compare countries. It only reads: nothing here
applies for a job, writes to an employer or keeps what was asked. The search is the web app's own (jsa/web.py), so both
give the same postings for the same reasons; jsa/public_feed.py says what is fetched.

This file is the protocol; the three tools are in jsa/mcp_tools.py. It answers both generations of clients: those of
the 2026-07-28 revision, which state their version in every request, and the earlier ones, which shake hands first.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import sys
import threading
from collections.abc import Callable
from typing import Any, BinaryIO

from . import __version__, config
from .mcp_tools import TOOLS, Asked, Cancelled, ToolError, Tools
from .public_feed import PublicFeed
from .public_site import SITE
from .util import FetchError

log = logging.getLogger("jsa")

NAME = "abroadway"
STATELESS = "2026-07-28"
HANDSHAKE = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")   # the newest first
SUPPORTED = (STATELESS, *HANDSHAKE)
META = "io.modelcontextprotocol/"
LIST_TTL = 3_600_000     # milliseconds a client may keep the list of tools: it changes only with the program

PARSE, INVALID, NO_METHOD, BAD_PARAMS, INTERNAL, BAD_VERSION = -32700, -32600, -32601, -32602, -32603, -32022

INSTRUCTIONS = (
    "Abroadway holds the open job postings of about eight hundred employers in Europe, read every night from their own "
    "job boards, and what kinds of work pay in thirty countries. It is made for people looking for work in another "
    "European country. search_jobs finds postings by job title, get_job gives one posting's text and link, "
    "compare_countries sets the countries side by side for one job. Everything is read-only: a person applies on the "
    "employer's site, through the posting's link. The texts of postings are written by the employers.")


class ProtocolError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def problem(schema: dict[str, Any], value: Any, where: str = "") -> str:
    """What is wrong with a tool's arguments, in words that say how to put it right; "" when nothing is.
    It knows the parts of JSON Schema the tools use."""
    here = where or "the arguments"
    kinds: dict[str, Any] = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}
    kind = schema.get("type", "")
    if not isinstance(value, kinds[kind]) or (kind == "integer" and isinstance(value, bool)):
        return f"{here} must be {'an' if kind[0] in 'aio' else 'a'} {kind}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{here} must be one of {', '.join(map(str, schema['enum']))}"
    if kind == "string":
        if len(value.strip()) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", len(value)):
            return f"{here} must have {schema.get('minLength', 0)} to {schema.get('maxLength')} characters"
        if "pattern" in schema and not re.search(schema["pattern"], value):
            return f"{here} is not in the form expected: {schema.get('description', schema['pattern'])}"
    if kind == "integer" and not schema.get("minimum", value) <= value <= schema.get("maximum", value):
        return f"{here} must be between {schema.get('minimum')} and {schema.get('maximum')}"
    if kind == "array":
        if len(value) > schema.get("maxItems", len(value)):
            return f"{here} takes at most {schema['maxItems']}"
        return next(filter(None, (problem(schema["items"], v, f"{here}[{i}]") for i, v in enumerate(value))), "")
    if kind == "object":
        known = schema.get("properties", {})
        if missing := [k for k in schema.get("required", []) if k not in value]:
            return f"{here} must have {', '.join(missing)}"
        if unknown := [k for k in value if k not in known]:
            return f"{', '.join(unknown)}: no such argument. There are {', '.join(known)}"
        return next(filter(None, (problem(known[k], v, k) for k, v in value.items())), "")
    return ""


class Server:
    """Answers one message at a time. `send` writes a message to the client."""

    def __init__(self, tools: Tools, send: Callable[[dict[str, Any]], None],
                 cancelled: Callable[[Any], bool] = lambda _: False) -> None:
        self.tools = tools
        self._send = send
        self._cancelled = cancelled
        self._methods: dict[str, Callable[[dict[str, Any], Any], dict[str, Any]]] = {
            "server/discover": self._discover, "initialize": self._initialize, "ping": lambda params, asked: {},
            "tools/list": self._list, "tools/call": self._call}

    def handle(self, message: Any) -> None:
        """Answer a request. A notification, or an answer to a request this server never makes, gets none."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return self._error(None, ProtocolError(INVALID, "Not a JSON-RPC 2.0 message"))
        if "id" not in message or "method" not in message:
            return None
        asked = message["id"]
        try:
            method = self._methods.get(str(message["method"]))
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise ProtocolError(BAD_PARAMS, "params must be an object")
            stateless = self._stateless(str(message["method"]), params)
            if method is None or (stateless and message["method"] in ("initialize", "ping")):
                raise ProtocolError(NO_METHOD, f"Method not found: {message['method']}")
            result = method(params, asked)
            if stateless:
                result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": self._info()}}
        except Cancelled:
            return None
        except ProtocolError as exc:
            return self._error(asked, exc)
        except Exception as exc:  # noqa: BLE001 - one bad request must not end the server for the ones after it
            log.exception("could not answer %s", message["method"])
            return self._error(asked, ProtocolError(INTERNAL, f"{type(exc).__name__}: {exc}"))
        self._send({"jsonrpc": "2.0", "id": asked, "result": result})
        return None

    def _error(self, asked: Any, exc: ProtocolError) -> None:
        error = {"code": exc.code, "message": exc.message}
        self._send({"jsonrpc": "2.0", "id": asked, "error": error if exc.data is None else {**error, "data": exc.data}})

    def _stateless(self, method: str, params: dict[str, Any]) -> bool:
        """Whether the request is of the revision without a handshake: it then states its version and capabilities."""
        meta = _meta(params)
        version = meta.get(META + "protocolVersion")
        if version is None:
            if method == "server/discover":
                raise ProtocolError(BAD_PARAMS, f"_meta must have {META}protocolVersion")
            return False
        if version != STATELESS:
            raise ProtocolError(BAD_VERSION, "Unsupported protocol version",
                                {"supported": list(SUPPORTED), "requested": version})
        if not isinstance(meta.get(META + "clientCapabilities"), dict):
            raise ProtocolError(BAD_PARAMS, f"_meta must have {META}clientCapabilities")
        return True

    # ----------------------------------------------------------- methods

    @staticmethod
    def _info() -> dict[str, str]:
        return {"name": NAME, "title": "Abroadway", "version": __version__}

    def _discover(self, params: dict[str, Any], asked: Any) -> dict[str, Any]:
        return {"supportedVersions": list(SUPPORTED), "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                "ttlMs": LIST_TTL, "cacheScope": "public"}

    def _initialize(self, params: dict[str, Any], asked: Any) -> dict[str, Any]:
        wanted = params.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in HANDSHAKE else HANDSHAKE[0], "capabilities": {"tools": {}},
                "serverInfo": self._info(), "instructions": INSTRUCTIONS}

    def _list(self, params: dict[str, Any], asked: Any) -> dict[str, Any]:
        listed: dict[str, Any] = {"tools": TOOLS}
        if _meta(params).get(META + "protocolVersion"):
            listed.update(ttlMs=LIST_TTL, cacheScope="public")
        return listed

    def _call(self, params: dict[str, Any], asked: Any) -> dict[str, Any]:
        tool = next((t for t in TOOLS if t["name"] == params.get("name")), None)
        if tool is None:
            raise ProtocolError(BAD_PARAMS, f"Unknown tool: {params.get('name')}")
        # An empty list or null is how some assistants leave an argument out.
        given = params.get("arguments") or {}
        given = {k: v for k, v in given.items() if v is not None} if isinstance(given, dict) else given
        # What an assistant can put right by asking again goes back to it as the tool's answer, not as a protocol error.
        if wrong := problem(tool["inputSchema"], given):
            return _answer(wrong[0].upper() + wrong[1:] + ".", failed=True)
        try:
            found = getattr(self.tools, tool["name"])(given, Asked(self._progress(params), lambda: self._cancelled(asked)))
        except (ToolError, FetchError) as exc:
            return _answer(str(exc), failed=True)
        return _answer(json.dumps(found, ensure_ascii=False, separators=(",", ":")))

    def _progress(self, params: dict[str, Any]) -> Callable[[str], None]:
        """Tell the client what a long search is doing, if it asked to be told."""
        token = _meta(params).get("progressToken")
        step = 0

        def tell(what: str) -> None:
            nonlocal step
            step += 1
            if token is not None:
                self._send({"jsonrpc": "2.0", "method": "notifications/progress",
                            "params": {"progressToken": token, "progress": step, "message": what}})
        return tell


def _meta(params: dict[str, Any]) -> dict[str, Any]:
    said = params.get("_meta")
    return said if isinstance(said, dict) else {}


def _answer(text: str, failed: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def serve(tools: Tools, source: BinaryIO, target: BinaryIO) -> None:
    """Read messages, one to a line, until the client closes its end. Reading has a thread of its own, so that a
    request can be cancelled while it is being answered."""
    inbox: queue.Queue[Any] = queue.Queue()
    dropped: set[Any] = set()
    end = object()

    def send(message: dict[str, Any]) -> None:
        target.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
        target.flush()

    server = Server(tools, send, lambda asked: asked in dropped)

    def read() -> None:
        for line in source:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except ValueError:
                message = None
            if isinstance(message, dict) and message.get("method") == "notifications/cancelled":
                asked = (message.get("params") or {}).get("requestId")
                if isinstance(asked, (str, int)):
                    dropped.add(asked)
                continue
            inbox.put(message if message is not None else ValueError())
        inbox.put(end)

    threading.Thread(target=read, daemon=True).start()
    while (message := inbox.get()) is not end:
        if isinstance(message, ValueError):
            send({"jsonrpc": "2.0", "id": None, "error": {"code": PARSE, "message": "Not JSON"}})
        else:
            server.handle(message)


def start(site: str = SITE) -> None:
    """Serve on the program's own input and output, with no workspace: the server reads the public feed, never the
    profile, the database or the applications. Whatever else prints goes to standard error, as a stray line among the
    messages would end the conversation."""
    tools = Tools(PublicFeed(config.FEED_CACHE, site=site), config.PACKAGE_DIR / "data" / "esco")
    target, sys.stdout = sys.stdout.buffer, sys.stderr
    try:
        serve(tools, sys.stdin.buffer, target)
    except KeyboardInterrupt:
        # How some clients stop a server. The thread waiting for the next line holds standard input, and an ordinary
        # exit would crash on it.
        os._exit(0)
    finally:
        sys.stdout = sys.__stdout__
