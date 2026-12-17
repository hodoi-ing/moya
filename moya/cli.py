"""Command line interface — `moya`, `moya scan .`, `moya --lang ko`.

Beginner rules baked in:

* `moya` with no arguments checks the current folder (no usage error).
* Every finding is printed with a plain-language status and a "next:" line
  that can be pasted straight into an AI assistant.
* An unknown result (offline, rate limit) is never a failure.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import textwrap
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fnmatch import fnmatch

from . import __version__
from .messages import LANGUAGES, advice_message, kind_message, text
from .registries import RegistryClient, RegistryResult
from .scanners import (
    Target,
    doc_command_targets,
    first_party_names,
    iter_files,
    js_import_targets,
    load_config,
    python_import_targets,
    read_text,
    scan_docs,
    scan_manifests,
    scan_urls,
    scan_workflows,
)

SCAN_KINDS = ("manifests", "imports", "docs", "workflows", "urls")
FORMATS = ("text", "json", "github")


# ---------------------------------------------------------------------------
# findings and reports
# ---------------------------------------------------------------------------


@dataclass
class Finding:
    target: Target
    result: RegistryResult

    @property
    def status(self) -> str:
        if self.result.found:
            return "found"
        if self.result.missing:
            return "dead" if self.target.ecosystem == "url" else "missing"
        return "unknown"

    @property
    def kind_key(self) -> str:
        if self.status == "unknown":
            return "unknown"
        target = self.target
        if target.ecosystem == "github":
            return "github"
        if target.ecosystem == "url":
            return "url"
        return f"{target.ecosystem}-{target.kind}"

    def values(self) -> dict:
        reason = self.result.reason or "unknown reason"
        return {"name": self.target.name, "path": self.target.path, "reason": reason}

    def message(self, lang: str) -> str:
        suffix = text(lang, "aliases", origin=self.target.origin) if self.target.origin else ""
        return kind_message(lang, self.kind_key, **self.values()) + suffix

    def advice(self, lang: str) -> str:
        return advice_message(lang, self.kind_key, **self.values())


@dataclass
class Report:
    root: str
    files: int
    checked: int
    elapsed: float
    lang: str
    missing: list[Finding] = field(default_factory=list)
    dead: list[Finding] = field(default_factory=list)
    unknown: list[Finding] = field(default_factory=list)
    ignored: int = 0
    scanned_nothing: bool = False
    strict: bool = False

    @property
    def problems(self) -> list[Finding]:
        return self.missing + self.dead

    @property
    def failed(self) -> bool:
        if self.problems:
            return True
        return self.strict and bool(self.unknown)


# ---------------------------------------------------------------------------
# scanning
# ---------------------------------------------------------------------------


def _ignored(target: Target, patterns: tuple[str, ...]) -> bool:
    name = target.name.lower()
    key = f"{target.ecosystem}:{name}"
    for pattern in patterns:
        candidate = pattern.strip().lower()
        if not candidate:
            continue
        if candidate == name or candidate == key:
            return True
        if fnmatch(key, candidate) or fnmatch(name, candidate):
            return True
    return False


def _check_one(client: RegistryClient, ecosystem: str, name: str) -> RegistryResult:
    if ecosystem == "npm":
        return client.npm(name)
    if ecosystem == "pypi":
        return client.pypi(name)
    if ecosystem == "github":
        return client.github_repo(name)
    if ecosystem == "url":
        return client.url(name)
    raise ValueError(f"unknown ecosystem: {ecosystem}")


def collect_targets(
    root: str,
    files: list[str],
    kinds: tuple[str, ...],
    excludes: tuple[str, ...],
) -> list[Target]:
    targets: list[Target] = []
    if "manifests" in kinds:
        targets += scan_manifests(root, files)
    if "imports" in kinds:
        local = first_party_names(root, files)
        targets += python_import_targets(root, files, local)
        targets += js_import_targets(root, files)
    if "docs" in kinds:
        targets += scan_docs(root, files)
    if "workflows" in kinds:
        targets += scan_workflows(root, files)
    if "urls" in kinds:
        targets += scan_urls(root, files)
    return targets


def scan(
    root: str,
    *,
    kinds: tuple[str, ...] = ("manifests", "imports", "docs", "workflows"),
    excludes: tuple[str, ...] = (),
    ignores: tuple[str, ...] = (),
    lang: str = "en",
    jobs: int = 8,
    strict: bool = False,
    client: RegistryClient | None = None,
) -> Report:
    """Scan ``root`` and return a report (no printing)."""

    started = time.perf_counter()
    root = os.path.abspath(root)
    files = iter_files(root, excludes)
    targets = collect_targets(root, files, kinds, excludes)
    targets = [target for target in targets if not _ignored(target, ignores)]

    groups: dict[tuple[str, str], list[Target]] = {}
    for target in targets:
        groups.setdefault((target.ecosystem, target.name), []).append(target)

    client = client or RegistryClient()
    results: dict[tuple[str, str], RegistryResult] = {}
    if groups:
        workers = max(1, min(jobs, len(groups)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_check_one, client, ecosystem, name): (ecosystem, name)
                for (ecosystem, name) in groups
            }
            for future, key in futures.items():
                results[key] = future.result()

    report = Report(
        root=root,
        files=len(files),
        checked=len(groups),
        elapsed=time.perf_counter() - started,
        lang=lang,
        strict=strict,
        scanned_nothing=not groups,
    )
    for key, occurrences in groups.items():
        result = results[key]
        for target in occurrences:
            finding = Finding(target, result)
            if finding.status == "missing":
                report.missing.append(finding)
            elif finding.status == "dead":
                report.dead.append(finding)
            elif finding.status == "unknown":
                report.unknown.append(finding)

    def order(finding: Finding):
        return (finding.target.path, finding.target.line, finding.target.name)

    report.missing.sort(key=order)
    report.dead.sort(key=order)
    report.unknown.sort(key=order)
    return report


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------


def _display_width(value: str) -> int:
    """Approximate terminal columns (Korean characters take two)."""

    return sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in value)


WRAP_WIDTH = {"en": 96, "ko": 54}


def _paragraph(prefix: str, value: str, lang: str = "en") -> list[str]:
    return textwrap.wrap(
        prefix + value,
        width=WRAP_WIDTH.get(lang, 96),
        subsequent_indent=" " * _display_width(prefix),
        break_long_words=False,
        break_on_hyphens=False,
    ) or [prefix.rstrip()]


def _wrap(indent: str, label: str, value: str, lang: str = "en") -> list[str]:
    prefix = f"{indent}{label}: "
    return textwrap.wrap(
        prefix + value,
        width=WRAP_WIDTH.get(lang, 96),
        subsequent_indent=" " * _display_width(prefix),
        break_long_words=False,
        break_on_hyphens=False,
    ) or [prefix.rstrip()]


def _display_root(root: str) -> str:
    relative = os.path.relpath(root)
    if relative == ".":
        return "."
    if relative.startswith(".."):
        return root
    return relative


def render_text(report: Report, *, quiet: bool = False) -> str:
    lang = report.lang
    lines: list[str] = []
    version_line = text(lang, "title", version=__version__)
    root_display = _display_root(report.root)
    scope = text(lang, "checking", root=root_display, files=report.files)

    if quiet:
        summary = _summary_line(report)
        return f"{version_line}\n{summary}"

    lines.append(version_line)
    lines.append(scope)
    lines.append("")

    if report.scanned_nothing:
        lines.append(text(lang, "nothing"))
        lines.append("")
        lines.append(_summary_line(report))
        return "\n".join(lines)

    index = 0
    for key, findings in (("status_missing", report.missing), ("status_dead", report.dead)):
        if not findings:
            continue
        lines.append(text(lang, key))
        for finding in findings:
            index += 1
            lines.extend(_paragraph(f"  {index}) ", finding.message(lang), lang))
            lines.extend(_wrap("     ", text(lang, "where"), finding.target.location, lang))
            lines.extend(_wrap("     ", text(lang, "next"), finding.advice(lang), lang))
        lines.append("")

    if report.unknown:
        # Skipped checks are not a problem: keep them to one compact line each.
        lines.append(text(lang, "status_unknown"))
        for finding in report.unknown:
            lines.append(f"  · {finding.target.name} ({finding.target.location})")
        lines.append("")

    if not report.problems:
        lines.append(text(lang, "clean_title"))
        lines.append(text(lang, "clean_body"))
        lines.append("")

    lines.append(_summary_line(report))
    if report.problems:
        lines.append(text(lang, "footer_fix"))
    if report.unknown:
        lines.append(text(lang, "footer_unknown"))
    lines.append(text(lang, "footer"))
    return "\n".join(line for line in lines if line is not None)


def _summary_line(report: Report) -> str:
    lang = report.lang
    elapsed = f"{report.elapsed:.1f}"
    if report.problems:
        return "👉 " + text(
            lang,
            "summary_problems",
            problems=len(report.problems),
            files=report.files,
            checked=report.checked,
            elapsed=elapsed,
        )
    return "✅ " + text(
        lang,
        "summary_clean",
        checked=report.checked,
        files=report.files,
        elapsed=elapsed,
    )


def report_payload(report: Report) -> dict:
    lang = report.lang

    def entry(finding: Finding) -> dict:
        return {
            "status": finding.status,
            "ecosystem": finding.target.ecosystem,
            "name": finding.target.name,
            "kind": finding.target.kind,
            "path": finding.target.path,
            "line": finding.target.line,
            "origin": finding.target.origin,
            "message": finding.message(lang),
            "advice": finding.advice(lang),
            "http_status": finding.result.status,
            "reason": finding.result.reason,
        }

    return {
        "tool": "moya",
        "version": __version__,
        "root": report.root,
        "lang": lang,
        "status": "problems" if report.failed else "clean",
        "summary": {
            "files": report.files,
            "checked": report.checked,
            "problems": len(report.problems),
            "missing": len(report.missing),
            "dead_links": len(report.dead),
            "unknown": len(report.unknown),
            "elapsed_seconds": round(report.elapsed, 2),
        },
        "problems": [entry(finding) for finding in report.problems],
        "unknown": [entry(finding) for finding in report.unknown],
    }


def _gh_escape(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def render_github(report: Report) -> str:
    """Workflow annotations: red lines in the PR and the Actions summary."""

    lang = report.lang
    lines: list[str] = []
    for finding in report.problems:
        level = "error" if finding.status == "missing" else "warning"
        title = "moya: not found" if finding.status == "missing" else "moya: dead link"
        message = f"{finding.message(lang)} → {finding.advice(lang)}"
        lines.append(
            f"::{level} file={_gh_escape(finding.target.path)},"
            f"line={finding.target.line or 1},"
            f"title={_gh_escape(title)}::{_gh_escape(message)}"
        )
    for finding in report.unknown:
        lines.append(
            f"::notice file={_gh_escape(finding.target.path)},"
            f"line={finding.target.line or 1},"
            f"title={_gh_escape('moya: skipped')}::{_gh_escape(finding.message(lang))}"
        )
    lines.append(_summary_line(report))
    if not report.failed:
        lines.append(text(lang, "clean_title"))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# arguments
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moya",
        description="모야 (moya) — check that the packages, GitHub Actions and links "
        "an AI wrote into your project actually exist.",
        epilog="Run `moya` with no arguments to check the folder you are in. "
        "Report a bug: https://github.com/hodoi-ing/moya/issues",
    )
    parser.add_argument("-V", "--version", action="version", version=f"moya {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    scan_parser = subparsers.add_parser("scan", help="check a folder (this is also the default)")
    scan_parser.add_argument("path", nargs="?", default=".", help="folder to check (default: .)")
    scan_parser.add_argument(
        "--lang",
        default=None,
        metavar="en|ko",
        help="language of the report: en (default) or ko",
    )
    scan_parser.add_argument(
        "--format",
        default="text",
        choices=FORMATS,
        help="text (default), json, or github annotations",
    )
    scan_parser.add_argument("--json", action="store_true", help="shortcut for --format json")
    scan_parser.add_argument(
        "--check-urls",
        action="store_true",
        help="also test links found in docs and comments (slower)",
    )
    scan_parser.add_argument(
        "--only",
        default=None,
        metavar="LIST",
        help="comma list of: " + ", ".join(SCAN_KINDS),
    )
    scan_parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATH",
        help="skip a file or folder, glob allowed (repeatable)",
    )
    scan_parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="NAME",
        help="allow a name you know is fine: name, npm:name, pypi:name, github:owner/repo (repeatable)",
    )
    scan_parser.add_argument("--timeout", type=float, default=None, help="seconds per request (default: 10)")
    scan_parser.add_argument("--jobs", type=int, default=8, help="parallel checks (default: 8)")
    scan_parser.add_argument(
        "--strict",
        action="store_true",
        help="also fail when a name could not be checked (offline, rate limit)",
    )
    scan_parser.add_argument("--quiet", action="store_true", help="print only the summary line")
    scan_parser.add_argument(
        "--github-token",
        default=None,
        help="GitHub token for higher rate limits (default: $GITHUB_TOKEN)",
    )
    return parser


def _with_default_command(argv: list[str]) -> list[str]:
    """`moya`, `moya .`, `moya --lang ko` all mean `moya scan …`."""

    if not argv:
        return ["scan", "."]
    top_level = {"scan", "-h", "--help", "--version", "-V"}
    if argv[0] in top_level:
        return argv
    return ["scan"] + argv


def _only_kinds(raw: str | None, check_urls: bool) -> tuple[str, ...]:
    if raw:
        wanted = {item.strip().lower() for item in raw.split(",") if item.strip()}
        return tuple(kind for kind in SCAN_KINDS if kind in wanted)
    kinds = ["manifests", "imports", "docs", "workflows"]
    if check_urls:
        kinds.append("urls")
    return tuple(kinds)


def main(argv: list[str] | None = None, *, client: RegistryClient | None = None) -> int:
    raw_argv = list(sys.argv[1:]) if argv is None else list(argv)
    parser = build_parser()
    args = parser.parse_args(_with_default_command(raw_argv))
    if args.command != "scan":
        parser.print_help()
        return 0

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"moya: no such folder: {args.path}", file=sys.stderr)
        return 2

    config = load_config(root)
    config_excludes = config.get("exclude") or config.get("excludes") or []
    config_ignores = config.get("ignore") or []
    if isinstance(config_excludes, str):
        config_excludes = [config_excludes]
    if isinstance(config_ignores, str):
        config_ignores = [config_ignores]

    lang = args.lang or config.get("lang") or "en"
    if lang not in LANGUAGES:
        lang = "en"

    check_urls = bool(args.check_urls or config.get("check_urls") or config.get("check-urls"))
    kinds = _only_kinds(args.only, check_urls)
    excludes = tuple(str(item) for item in config_excludes) + tuple(args.exclude)
    ignores = tuple(str(item) for item in config_ignores) + tuple(args.ignore)
    timeout = args.timeout or float(config.get("timeout") or 10)
    token = args.github_token or os.environ.get("MOYA_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")

    client = client or RegistryClient(timeout=timeout, github_token=token)
    report = scan(
        root,
        kinds=kinds,
        excludes=excludes,
        ignores=ignores,
        lang=lang,
        jobs=max(1, args.jobs),
        strict=args.strict,
        client=client,
    )

    output_format = "json" if args.json else args.format
    if output_format == "json":
        print(json.dumps(report_payload(report), ensure_ascii=False, indent=2))
    elif output_format == "github":
        print(render_github(report))
    else:
        print(render_text(report, quiet=args.quiet))

    return 1 if report.failed else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
