"""``moya mcp`` — a minimal Model Context Protocol server over stdio.

MCP is how Codex, Claude Code, Cursor and friends call a tool that is not
built into them: newline-delimited JSON-RPC 2.0 on stdin/stdout.  This server
is deliberately tiny and dependency-free — it exposes exactly the two tools
that make moya useful while an agent is writing code:

* ``moya_check`` — check a folder, get the beginner report back.
* ``moya_scan``  — the same, with the checks and link testing under control.

Nothing else is printed on stdout (protocol only); diagnostics go to stderr.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, Iterable

from . import __version__
from .prompts import inspect_text, render_prompt

SERVER_NAME = "moya"
PROTOCOL_VERSION = "2025-06-18"

#: One JSON-RPC message may not exceed this many bytes; a longer line is
#: refused instead of being parsed, so a broken client cannot exhaust memory.
MAX_MESSAGE_BYTES = 1_000_000

#: The text handed to ``moya_prompt`` is capped for the same reason.
MAX_TEXT_CHARS = 200_000

#: ``runner(path, lang, only, check_urls) -> (exit code, report text)``
Runner = Callable[..., "tuple[int, str]"]

TOOLS: list[dict[str, Any]] = [
    {
        "name": "moya_check",
        "description": (
            "Check that everything this project names actually exists before installing anything: "
            "npm and PyPI packages, Docker images (Dockerfile FROM, compose image:), front-end CDN "
            "script/link tags, GitHub Actions and links. Returns a plain-language report where every "
            "problem line comes with a 'next:' step. Use it right after you add dependencies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": 'Folder to check, relative to the project root (default ".").',
                },
                "lang": {
                    "type": "string",
                    "enum": ["en", "ko"],
                    "description": 'Language of the report: "en" (default) or "ko".',
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "moya_scan",
        "description": (
            "Same check as moya_check with more control: pick which kinds to inspect and whether to "
            "test links over HTTP. Kinds: manifests, imports, docs, workflows, docker, cdn, urls."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": 'Folder to check (default ".").'},
                "lang": {"type": "string", "enum": ["en", "ko"], "description": "Report language."},
                "only": {
                    "type": "string",
                    "description": 'Comma list of kinds, e.g. "manifests,imports,docker". Empty means the default set.',
                },
                "check_urls": {
                    "type": "boolean",
                    "description": "Also test links found in docs and comments (slower).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "moya_prompt",
        "description": (
            "Check text before it is pasted into an AI assistant or saved as an agent rule: hidden "
            "Unicode (zero-width, bidi overrides, tag characters), data-exfiltration commands, webhooks "
            "and shortened links, HTML comments hiding instructions, base64/obfuscated payloads, "
            "'act without telling the user' phrasing, instruction overrides and lookalike names. "
            "Answers ✅ safe, or ❌ dangerous with a next step."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The prompt text to check."},
                "lang": {"type": "string", "enum": ["en", "ko"], "description": "Report language."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = {tool["name"] for tool in TOOLS}


def default_runner(path: str = ".", lang: str = "en", only: str | None = None, check_urls: bool = False):
    """Run the real check; imported here so ``mcp`` stays importable on its own."""

    from .cli import tool_runner

    return tool_runner(path, lang, only, check_urls)


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _initialise(params: dict[str, Any]) -> dict[str, Any]:
    requested = params.get("protocolVersion")
    version = requested if isinstance(requested, str) and requested else PROTOCOL_VERSION
    return {
        "protocolVersion": version,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "version": __version__},
        "instructions": (
            "Run moya_check after you add or change dependencies, Docker images, CDN tags, GitHub "
            "Actions or links. Fix every item marked ❌ before telling the user you are done."
        ),
    }


def _call_tool(params: dict[str, Any], runner: Runner) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    name = params.get("name")
    if not isinstance(name, str) or name not in TOOL_NAMES:
        return None, _error(None, -32602, f"Unknown tool: {name!r}")
    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return None, _error(None, -32602, "`arguments` must be an object")

    path = arguments.get("path") or "."
    lang = arguments.get("lang") or "en"
    if not isinstance(path, str):
        return None, _error(None, -32602, "`path` must be a string")
    if lang not in ("en", "ko"):
        lang = "en"
    only = arguments.get("only")
    if only is not None and not isinstance(only, str):
        return None, _error(None, -32602, "`only` must be a string")
    check_urls = bool(arguments.get("check_urls", False))

    if name == "moya_prompt":
        body = arguments.get("text")
        if not isinstance(body, str):
            return None, _error(None, -32602, "`text` must be a string")
        prompt_text = body[:MAX_TEXT_CHARS]
        findings = inspect_text(prompt_text, "moya_prompt")
        report = render_prompt(findings, "moya_prompt", len(prompt_text.splitlines()), lang)
        return {"content": [{"type": "text", "text": report}], "isError": False}, None

    try:
        _code, report = runner(path, lang, only, check_urls)
    except Exception as exc:  # never let a scan crash the agent's session
        return {
            "content": [{"type": "text", "text": f"moya could not run: {exc}"}],
            "isError": True,
        }, None
    return {"content": [{"type": "text", "text": report}], "isError": False}, None


def handle(request: Any, runner: Runner | None = None) -> dict[str, Any] | None:
    """One JSON-RPC message in, one response out (``None`` for notifications)."""

    runner = runner or default_runner
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid Request")

    method = request.get("method")
    is_notification = "id" not in request
    request_id = request.get("id")
    params = request.get("params")
    if not isinstance(params, dict):
        params = {}

    if not isinstance(method, str):
        return None if is_notification else _error(request_id, -32600, "Invalid Request")

    if method == "initialize":
        return None if is_notification else _result(request_id, _initialise(params))
    if method in ("notifications/initialized", "notifications/cancelled", "exit"):
        return None
    if method == "ping":
        return None if is_notification else _result(request_id, {})
    if method == "tools/list":
        return None if is_notification else _result(request_id, {"tools": TOOLS})
    if method == "tools/call":
        payload, failure = _call_tool(params, runner)
        if failure is not None:
            failure["id"] = request_id
            return None if is_notification else failure
        return None if is_notification else _result(request_id, payload)

    return None if is_notification else _error(request_id, -32601, f"Method not found: {method}")


def _write(stream, payload: Any) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False) + "\n")
    stream.flush()


def serve(instream: Iterable[str], outstream, runner: Runner | None = None) -> int:
    """Read JSON-RPC lines until stdin closes or the client says ``exit``."""

    runner = runner or default_runner
    for line in instream:
        if len(line) > MAX_MESSAGE_BYTES:
            _write(outstream, _error(None, -32600, f"Request too large (limit {MAX_MESSAGE_BYTES} bytes)"))
            continue
        text = line.strip()
        if not text:
            continue
        try:
            request = json.loads(text)
        except (ValueError, RecursionError):
            _write(outstream, _error(None, -32700, "Parse error"))
            continue

        if isinstance(request, list):
            if not request:
                _write(outstream, _error(None, -32600, "Invalid Request"))
                continue
            responses = [item for item in (handle(entry, runner) for entry in request) if item is not None]
            if responses:
                _write(outstream, responses)
            if any(isinstance(entry, dict) and entry.get("method") == "exit" for entry in request):
                break
            continue

        if not isinstance(request, dict):
            _write(outstream, _error(None, -32600, "Invalid Request"))
            continue

        response = handle(request, runner)
        if response is not None:
            _write(outstream, response)
        if request.get("method") == "exit":
            break
    return 0


def main() -> int:  # pragma: no cover - exercised through the CLI
    """Run the server on this process's stdin/stdout."""

    try:
        return serve(sys.stdin, sys.stdout)
    except KeyboardInterrupt:
        return 0
