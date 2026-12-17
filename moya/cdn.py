"""Front-end CDN tags — the ``<script src>`` and ``<link href>`` of an HTML file.

This is the HTML version of the same hallucination: an AI writes
``<script src="https://cdn.jsdelivr.net/npm/react-icons-ai@1/dist/index.min.js"></script>``,
the package never existed, and the page silently loads nothing.  A beginner
sees a blank screen and has no idea which of the twelve tags is the problem.

moya asks the CDN itself (a plain HTTP request, the same one the browser
makes), so a wrong package *or* a wrong file path inside a real package is
caught.  Only four well-known CDNs are recognised; anything else is left
alone rather than guessed at.
"""

from __future__ import annotations

import re
import urllib.parse

from .scanners import Target, read_text

CDN_HOSTS = (
    "cdn.jsdelivr.net",
    "unpkg.com",
    "esm.sh",
    "cdnjs.cloudflare.com",
)

SCRIPT_SRC = re.compile(
    r"""(?is)<script\b[^>]{0,4000}?\bsrc\s*=\s*(?P<quote>["'])(?P<url>.{0,2000}?)(?P=quote)"""
)
LINK_HREF = re.compile(
    r"""(?is)<link\b[^>]{0,4000}?\bhref\s*=\s*(?P<quote>["'])(?P<url>.{0,2000}?)(?P=quote)"""
)
LINK_REL = re.compile(r"""(?is)\brel\s*=\s*(?P<quote>["'])(?P<rel>.{0,200}?)(?P=quote)""")

#: A page with more tags than this is not a hand-written page any more; the
#: cap keeps a hostile file from making the scan slow.
MAX_TAGS_PER_FILE = 2000

STYLE_REL = ("stylesheet", "preload", "prefetch", "modulepreload", "icon", "manifest")
PACKAGE_VERSION = re.compile(r"^(?P<name>@?[^@/]+(?:/[^@/]+)?)(?:@(?P<version>[^/]+))?$")


def cdn_host(url: str) -> str:
    """Host of a CDN URL, or ``""`` when the URL is not on a known CDN."""

    candidate = url.strip()
    if not candidate:
        return ""
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    parsed = urllib.parse.urlsplit(candidate)
    host = parsed.netloc.split(":")[0].lower()
    if host.startswith("www."):
        host = host[4:]
    return host if host in CDN_HOSTS else ""


def normalise_url(url: str) -> str:
    candidate = url.strip()
    if candidate.startswith("//"):
        return "https:" + candidate
    return candidate


def _spec_from(parts: list[str], start: int) -> str:
    """`package`, `@scope/package` and the `@version` that follows them."""

    spec = parts[start] if start < len(parts) else ""
    if spec.startswith("@") and start + 1 < len(parts):
        spec = f"{spec}/{parts[start + 1]}"
    return spec


def cdn_package(url: str) -> tuple[str, str] | None:
    """The npm package a CDN path points at, for the "did you mean?" hint."""

    host = cdn_host(url)
    path = urllib.parse.urlsplit(normalise_url(url)).path
    parts = [part for part in path.split("/") if part]
    if not parts:
        return None

    if host == "cdn.jsdelivr.net":
        if parts[0] == "npm" and len(parts) >= 2:
            spec = _spec_from(parts, 1)
        elif parts[0] == "gh":
            return None  # a GitHub repository, not an npm package
        else:
            spec = _spec_from(parts, 0)
    elif host in ("unpkg.com", "esm.sh"):
        spec = _spec_from(parts, 0)
    else:
        return None  # cdnjs libraries are not npm package names

    match = PACKAGE_VERSION.match(spec)
    if not match:
        return None
    name = match.group("name")
    if not name or name.startswith("."):
        return None
    return "npm", name


def _targets_from_regex(text: str, rel_path: str, pattern: re.Pattern[str], kind: str) -> list[Target]:
    targets: list[Target] = []
    for match in pattern.finditer(text):
        raw = match.group("url").strip()
        if not cdn_host(raw):
            continue
        url = normalise_url(raw)
        if not urllib.parse.urlsplit(url).path.strip("/"):
            continue
        line = text.count("\n", 0, match.start()) + 1
        targets.append(Target("cdn", url, rel_path, line, kind))
        if len(targets) >= MAX_TAGS_PER_FILE:
            break
    return targets


def cdn_targets(text: str, rel_path: str) -> list[Target]:
    """CDN tags in one HTML file, each with its line number."""

    targets = _targets_from_regex(text, rel_path, SCRIPT_SRC, "cdn-script")
    for match in LINK_HREF.finditer(text):
        if len(targets) >= MAX_TAGS_PER_FILE:
            break
        raw = match.group("url").strip()
        if not cdn_host(raw):
            continue
        rel_match = LINK_REL.search(text, match.start(), match.end())
        relation = rel_match.group("rel").lower() if rel_match else ""
        if any(word in relation.split() for word in STYLE_REL) or not relation:
            url = normalise_url(raw)
            if not urllib.parse.urlsplit(url).path.strip("/"):
                continue
            line = text.count("\n", 0, match.start()) + 1
            targets.append(Target("cdn", url, rel_path, line, "cdn-style"))

    seen: set[tuple[str, int]] = set()
    unique: list[Target] = []
    for target in targets:
        key = (target.name, target.line)
        if key in seen:
            continue
        seen.add(key)
        unique.append(target)
    unique.sort(key=lambda target: (target.line, target.name))
    return unique


def scan_cdn(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        lowered = rel.lower()
        if not lowered.endswith((".html", ".htm")):
            continue
        text = read_text(root, rel)
        if not text:
            continue
        targets += cdn_targets(text, rel)
    return targets
