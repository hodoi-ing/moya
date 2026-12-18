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
from . import agentfiles
from . import cdn
from . import command as firewall
from . import doctor as project_doctor
from . import install as installer
from . import mcp as mcp_server
from . import similar
from . import traps
from .cache import DEFAULT_TTL as CACHE_TTL, LocalCache
from .containers import scan_containers
from .messages import (
    LANGUAGES,
    advice_message,
    kind_message,
    line_count,
    reasons_message,
    risk_advice as _risk_advice,
    risk_message as _risk_message,
    suggestion_message,
    text,
    trap_message,
)
from .prompts import (
    RiskFinding,
    clean_payload,
    clean_prompt_text,
    inspect_text,
    render_clean,
    render_prompt,
    scan_prompts,
)
from .registries import RegistryClient, RegistryResult
from .scanners import (
    Target,
    first_party_names,
    iter_files,
    js_import_targets,
    load_config,
    python_import_targets,
    scan_docs,
    scan_manifests,
    scan_urls,
    scan_workflows,
)

SCAN_KINDS = ("manifests", "imports", "docs", "workflows", "docker", "cdn", "prompts", "urls")
DEFAULT_KINDS = ("manifests", "imports", "docs", "workflows", "docker", "cdn", "prompts")
FORMATS = ("text", "json", "github")
#: Upper bound on worker threads, whatever --jobs or the config says.
MAX_JOBS = 64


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
        if target.ecosystem == "cdn":
            return "cdn"
        if target.ecosystem == "docker":
            return self.result.kind or "docker-image"
        return f"{target.ecosystem}-{target.kind}"

    def values(self) -> dict:
        reason = self.result.reason or "unknown reason"
        return {
            "name": self.target.name,
            "path": self.target.path,
            "reason": reason,
            "tag": self.target.tag or "latest",
        }

    @property
    def suggestion(self) -> list[str]:
        """Popular names this missing name is probably a typo of."""

        if self.status != "missing":
            return []
        ecosystem = self.target.ecosystem
        if ecosystem in ("npm", "pypi"):
            return similar.suggest(self.target.name, ecosystem)
        if ecosystem == "cdn":
            package = cdn.cdn_package(self.target.name)
            if package:
                return similar.suggest(package[1], package[0])
        return []

    def message(self, lang: str) -> str:
        suffix = text(lang, "aliases", origin=self.target.origin) if self.target.origin else ""
        return kind_message(lang, self.kind_key, **self.values()) + suffix

    def hint(self, lang: str) -> str:
        names = self.suggestion
        return suggestion_message(lang, names) if names else ""

    def advice(self, lang: str) -> str:
        return advice_message(lang, self.kind_key, **self.values())


def risk_message(lang: str, risk: RiskFinding) -> str:
    return _risk_message(lang, risk.kind, risk.detail, risk.path)


def risk_advice(lang: str, risk: RiskFinding) -> str:
    return _risk_advice(lang, risk.kind, risk.detail, risk.path)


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
    risks: list[RiskFinding] = field(default_factory=list)
    ignored: int = 0
    scanned_nothing: bool = False
    strict: bool = False
    cache_hits: int = 0

    @property
    def problems(self) -> list[Finding]:
        return self.missing + self.dead

    @property
    def failed(self) -> bool:
        if self.problems or self.risks:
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


def _target_key(target: Target) -> tuple[str, str, str]:
    """One lookup identity per distinct name, so duplicates are asked once.

    Package registries and GitHub are case-insensitive, so ``Express`` and
    ``express`` share a lookup.  URLs keep their exact spelling (paths are
    case-sensitive).
    """

    ecosystem = target.ecosystem
    name = target.name
    if ecosystem in ("npm", "pypi", "github", "docker"):
        name = name.strip().lower()
    return (ecosystem, name, target.tag)


def _check_one(client: RegistryClient, ecosystem: str, name: str, tag: str = "") -> RegistryResult:
    if ecosystem == "npm":
        return client.npm(name)
    if ecosystem == "pypi":
        return client.pypi(name)
    if ecosystem == "github":
        return client.github_repo(name)
    if ecosystem == "url":
        return client.url(name)
    if ecosystem == "docker":
        return client.docker(name, tag)
    if ecosystem == "cdn":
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
    if "docker" in kinds:
        targets += scan_containers(root, files)
    if "cdn" in kinds:
        targets += cdn.scan_cdn(root, files)
    if "urls" in kinds:
        targets += scan_urls(root, files)
    return targets


def scan(
    root: str,
    *,
    kinds: tuple[str, ...] = DEFAULT_KINDS,
    excludes: tuple[str, ...] = (),
    ignores: tuple[str, ...] = (),
    lang: str = "en",
    jobs: int = 8,
    strict: bool = False,
    client: RegistryClient | None = None,
) -> Report:
    """Scan ``root`` and return a report (no printing).

    Lookups run in parallel on a bounded thread pool.  Duplicate targets (the
    same package or link mentioned in several files) are merged before any
    request is made, and findings are sorted by file, line and name afterwards
    so the output is the same on every run regardless of which answer came
    back first.
    """

    started = time.perf_counter()
    root = os.path.abspath(root)
    files = iter_files(root, excludes)
    targets = collect_targets(root, files, kinds, excludes)
    targets = [target for target in targets if not _ignored(target, ignores)]

    groups: dict[tuple[str, str, str], list[Target]] = {}
    for target in targets:
        groups.setdefault(_target_key(target), []).append(target)

    client = client or RegistryClient()
    hits_before = int(getattr(client, "cache_hits", 0) or 0)
    results: dict[tuple[str, str, str], RegistryResult] = {}
    if groups:
        workers = max(1, min(jobs, len(groups), MAX_JOBS))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {}
            for key in groups:
                ecosystem, name, tag = key
                futures[pool.submit(_check_one, client, ecosystem, name, tag)] = key
            for future, key in futures.items():
                results[key] = future.result()
    flush = getattr(client, "flush_cache", None)
    if callable(flush):
        flush()
    hits_after = int(getattr(client, "cache_hits", 0) or 0)

    report = Report(
        root=root,
        files=len(files),
        checked=len(groups),
        elapsed=time.perf_counter() - started,
        lang=lang,
        strict=strict,
        scanned_nothing=not groups,
        cache_hits=max(0, hits_after - hits_before),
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
    if "prompts" in kinds:
        report.risks = scan_prompts(root, files)
    return report


def _prepare(root: str) -> dict:
    """Shared settings: config file first, command line on top."""

    config = load_config(root)
    excludes = config.get("exclude") or config.get("excludes") or []
    ignores = config.get("ignore") or []
    if isinstance(excludes, str):
        excludes = [excludes]
    if isinstance(ignores, str):
        ignores = [ignores]
    return {
        "config": config,
        "lang": config.get("lang") or "en",
        "check_urls": bool(config.get("check_urls") or config.get("check-urls")),
        "excludes": tuple(str(item) for item in excludes),
        "ignores": tuple(str(item) for item in ignores),
        "timeout": float(config.get("timeout") or 10),
        "jobs": int(config.get("jobs") or 8),
        "strict": bool(config.get("strict") or False),
        "no_cache": bool(config.get("no_cache") or config.get("no-cache") or False),
    }


def run_check(
    path: str = ".",
    *,
    lang: str | None = None,
    only: str | None = None,
    check_urls: bool | None = None,
    excludes: tuple[str, ...] = (),
    ignores: tuple[str, ...] = (),
    jobs: int | None = None,
    strict: bool | None = None,
    timeout: float | None = None,
    token: str | None = None,
    client: RegistryClient | None = None,
    no_cache: bool = False,
    clear_cache: bool = False,
    cache_path: str | None = None,
    cache_ttl: float | None = None,
) -> Report:
    """Scan a folder exactly the way the command line would."""

    root = os.path.abspath(path or ".")
    if not os.path.isdir(root):
        raise FileNotFoundError(f"no such folder: {path}")
    settings = _prepare(root)

    chosen_lang = lang or settings["lang"]
    if chosen_lang not in LANGUAGES:
        chosen_lang = "en"
    urls = settings["check_urls"] if check_urls is None else check_urls
    kinds = _only_kinds(only, bool(urls))
    github_token = token or os.environ.get("MOYA_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")

    if clear_cache:
        LocalCache(cache_path).clear()
    env_no_cache = os.environ.get("MOYA_NO_CACHE", "").strip().lower() not in ("", "0", "false", "no")
    use_cache = not (no_cache or settings["no_cache"] or env_no_cache)
    local_cache = (
        LocalCache(cache_path, ttl=cache_ttl if cache_ttl is not None else CACHE_TTL) if use_cache else None
    )
    active_client = client or RegistryClient(
        timeout=timeout if timeout is not None else settings["timeout"],
        github_token=github_token,
        cache=local_cache,
    )
    return scan(
        root,
        kinds=kinds,
        excludes=settings["excludes"] + tuple(excludes),
        ignores=settings["ignores"] + tuple(ignores),
        lang=chosen_lang,
        jobs=max(1, jobs if jobs is not None else settings["jobs"]),
        strict=settings["strict"] if strict is None else strict,
        client=active_client,
    )


def tool_runner(
    path: str = ".",
    lang: str = "en",
    only: str | None = None,
    check_urls: bool = False,
    *,
    client: RegistryClient | None = None,
) -> tuple[int, str]:
    """The ``moya_check`` / ``moya_scan`` MCP tools: (exit code, report text)."""

    report = run_check(path, lang=lang, only=only, check_urls=check_urls, client=client)
    return (1 if report.failed else 0), render_text(report)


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

    if report.scanned_nothing and not report.risks:
        lines.append(text(lang, "nothing"))
        lines.append(text(lang, "clean_body"))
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
            hint = finding.hint(lang)
            if hint:
                lines.extend(_paragraph("     ↳ ", hint, lang))
            lines.extend(_wrap("     ", text(lang, "where"), finding.target.location, lang))
            lines.extend(_wrap("     ", text(lang, "next"), finding.advice(lang), lang))
        lines.append("")

    if report.risks:
        lines.append(text(lang, "status_risk"))
        for position, risk in enumerate(report.risks, start=1):
            lines.extend(_paragraph(f"  {position}) ", risk_message(lang, risk), lang))
            lines.extend(_wrap("     ", text(lang, "where"), risk.location, lang))
            lines.extend(_wrap("     ", text(lang, "next"), risk_advice(lang, risk), lang))
        lines.append("")

    if report.unknown:
        # Skipped checks are not a problem: keep them to one compact line each.
        lines.append(text(lang, "status_unknown"))
        for finding in report.unknown:
            lines.append(f"  · {finding.target.name} ({finding.target.location})")
        lines.append("")

    if not report.problems and not report.risks:
        lines.append(text(lang, "clean_title"))
        lines.append(text(lang, "clean_body"))
        lines.append("")

    lines.append(_summary_line(report))
    if report.problems and report.risks:
        lines.append(text(lang, "summary_risks", risks=len(report.risks)))
    if report.problems:
        lines.append(text(lang, "footer_fix"))
    if report.unknown:
        lines.append(text(lang, "footer_unknown"))
    lines.append(text(lang, "footer"))
    return "\n".join(line for line in lines if line is not None)


def _seconds_text(value: float) -> str:
    """``0.04`` for quick runs, ``12.3`` once seconds get long."""

    return f"{value:.2f}" if value < 10 else f"{value:.1f}"


def _summary_line(report: Report) -> str:
    lang = report.lang
    elapsed = _seconds_text(report.elapsed)
    if report.problems:
        line = "👉 " + text(
            lang,
            "summary_problems",
            problems=len(report.problems),
            files=report.files,
            checked=report.checked,
            elapsed=elapsed,
        )
    elif report.risks:
        line = text(lang, "summary_risks", risks=len(report.risks))
    else:
        line = "✅ " + text(
            lang,
            "summary_clean",
            checked=report.checked,
            files=report.files,
            elapsed=elapsed,
        )
    if report.cache_hits:
        line += text(lang, "summary_cache", hits=report.cache_hits)
    return line


def report_payload(report: Report) -> dict:
    lang = report.lang

    def entry(finding: Finding) -> dict:
        return {
            "status": finding.status,
            "ecosystem": finding.target.ecosystem,
            "name": finding.target.name,
            "tag": finding.target.tag,
            "kind": finding.target.kind,
            "path": finding.target.path,
            "line": finding.target.line,
            "origin": finding.target.origin,
            "message": finding.message(lang),
            "hint": finding.hint(lang),
            "suggestion": finding.suggestion,
            "advice": finding.advice(lang),
            "http_status": finding.result.status,
            "reason": finding.result.reason,
        }

    def risk_entry(risk: RiskFinding) -> dict:
        return {
            "status": "risk",
            "kind": risk.kind,
            "path": risk.path,
            "line": risk.line,
            "detail": risk.detail,
            "snippet": risk.snippet,
            "message": risk_message(lang, risk),
            "advice": risk_advice(lang, risk),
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
            "risks": len(report.risks),
            "unknown": len(report.unknown),
            "elapsed_seconds": round(report.elapsed, 2),
            "elapsed_ms": round(report.elapsed * 1000),
            "cache_hits": report.cache_hits,
        },
        "problems": [entry(finding) for finding in report.problems],
        "risks": [risk_entry(risk) for risk in report.risks],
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
        hint = finding.hint(lang)
        detail = finding.message(lang)
        if hint:
            detail = f"{detail} ({hint})"
        detail = f"{detail} → {finding.advice(lang)}"
        lines.append(
            f"::{level} file={_gh_escape(finding.target.path)},"
            f"line={finding.target.line or 1},"
            f"title={_gh_escape(title)}::{_gh_escape(detail)}"
        )
    for finding in report.unknown:
        lines.append(
            f"::notice file={_gh_escape(finding.target.path)},"
            f"line={finding.target.line or 1},"
            f"title={_gh_escape('moya: skipped')}::{_gh_escape(finding.message(lang))}"
        )
    for risk in report.risks:
        level = "error" if risk.kind in ("exfiltration", "webhook", "stealth") else "warning"
        lines.append(
            f"::{level} file={_gh_escape(risk.path)},"
            f"line={risk.line or 1},"
            f"title={_gh_escape('moya: risky instruction')}::"
            f"{_gh_escape(risk_message(lang, risk) + ' → ' + risk_advice(lang, risk))}"
        )
    lines.append(_summary_line(report))
    if not report.failed:
        lines.append(text(lang, "clean_title"))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# GitHub Actions job summary
# ---------------------------------------------------------------------------


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def render_step_summary(report: Report) -> str:
    """A Markdown table a non-developer can read on the Actions summary page."""

    lang = report.lang
    lines: list[str] = [text(lang, "summary_md_title", version=__version__), ""]

    if report.problems:
        lines.append(text(lang, "summary_md_problems", problems=len(report.problems)))
        lines.append("")
        lines.append(text(lang, "summary_md_head"))
        for index, finding in enumerate(report.problems, start=1):
            what = finding.message(lang)
            hint = finding.hint(lang)
            if hint:
                what = f"{what} ({hint})"
            lines.append(
                text(
                    lang,
                    "summary_md_row",
                    index=index,
                    what=_md_cell(what),
                    where=finding.target.location,
                    next=_md_cell(finding.advice(lang)),
                )
            )
    else:
        lines.append(text(lang, "summary_md_clean"))

    if report.risks:
        lines.append("")
        lines.append(text(lang, "summary_md_risks"))
        for index, risk in enumerate(report.risks, start=1):
            lines.append(
                text(
                    lang,
                    "summary_md_row",
                    index=index,
                    what=_md_cell(risk_message(lang, risk)),
                    where=risk.location,
                    next=_md_cell(risk_advice(lang, risk)),
                )
            )

    lines.append("")
    counts_line = text(
        lang,
        "summary_md_counts",
        checked=report.checked,
        files=report.files,
        elapsed=_seconds_text(report.elapsed),
    )
    if report.cache_hits:
        counts_line += text(lang, "summary_cache", hits=report.cache_hits)
    lines.append(counts_line)
    if report.unknown:
        lines.append("")
        lines.append(text(lang, "summary_md_unknown", count=len(report.unknown)))
    lines.append("")
    lines.append(text(lang, "summary_md_footer"))
    lines.append("")
    return "\n".join(lines)


def write_step_summary(report: Report, path: str | None = None) -> bool:
    """Append the summary to ``$GITHUB_STEP_SUMMARY`` when the runner set it."""

    target = path if path is not None else os.environ.get("GITHUB_STEP_SUMMARY", "")
    if not target:
        return False
    try:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(render_step_summary(report))
    except OSError:
        return False
    return True


# ---------------------------------------------------------------------------
# moya cmd / moya install — checked names inside a command and before an install
# ---------------------------------------------------------------------------


@dataclass
class CheckedTarget:
    """One package or address, and what the registry said about it."""

    target: firewall.CommandTarget
    result: RegistryResult | None = None
    verdict: traps.TrapVerdict | None = None

    @property
    def registry(self) -> str:
        if self.target.ecosystem == "npm":
            return "npm"
        if self.target.ecosystem == "pypi":
            return "PyPI"
        return self.target.name

    @property
    def status(self) -> str:
        if self.result is None:
            return "unknown"
        if self.result.missing:
            return "dead" if self.target.ecosystem == "url" else "missing"
        if self.verdict is not None and self.verdict.suspect:
            return "trap"
        if self.result.found:
            return "found"
        return "unknown"

    @property
    def blocking(self) -> bool:
        return self.status in ("missing", "trap", "dead")

    def reasons(self, lang: str) -> str:
        if self.verdict is None:
            return ""
        return reasons_message(lang, traps.describe(self.verdict))


def _lookup(client, target: firewall.CommandTarget) -> RegistryResult:
    """One lookup, using the metadata variant when the client has it."""

    if target.ecosystem == "npm":
        method = getattr(client, "npm_meta", None)
        return method(target.name) if callable(method) else client.npm(target.name)
    if target.ecosystem == "pypi":
        method = getattr(client, "pypi_meta", None)
        return method(target.name) if callable(method) else client.pypi(target.name)
    return client.url(target.name)


def check_targets(client, targets, jobs: int = 8) -> list[CheckedTarget]:
    """Look every name up in parallel and judge the trap signals."""

    checked = [CheckedTarget(target) for target in targets]
    if not checked:
        return checked
    workers = max(1, min(jobs, len(checked), MAX_JOBS))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_lookup, client, item.target): item for item in checked}
        for future, item in futures.items():
            item.result = future.result()
            if item.target.ecosystem in ("npm", "pypi"):
                item.verdict = traps.assess(item.target.name, item.target.ecosystem, item.result.meta)
    flush = getattr(client, "flush_cache", None)
    if callable(flush):
        flush()
    return checked


def _new_client(settings: dict, args) -> RegistryClient:
    """A registry client with the same cache and token rules as `moya scan`."""

    env_no_cache = os.environ.get("MOYA_NO_CACHE", "").strip().lower() not in ("", "0", "false", "no")
    use_cache = not (getattr(args, "no_cache", False) or settings["no_cache"] or env_no_cache)
    token = getattr(args, "github_token", None) or os.environ.get("MOYA_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    timeout = getattr(args, "timeout", None)
    return RegistryClient(
        timeout=timeout if timeout is not None else settings["timeout"],
        github_token=token,
        cache=LocalCache(None, ttl=CACHE_TTL) if use_cache else None,
    )


def _jobs(args, settings: dict) -> int:
    value = getattr(args, "jobs", None)
    return max(1, min(value if value is not None else settings["jobs"], MAX_JOBS))


def _status_mark(status: str) -> str:
    return {"found": "  ✅", "missing": "  ⛔", "trap": "  ⚠️", "dead": "  ⚠️"}.get(status, "  💡")


def render_command(report: "CommandReport") -> str:
    """The `moya cmd` report: what is dangerous, then what the names really are."""

    lang = report.lang
    analysis = report.analysis
    lines = [
        text(lang, "cmd_title", version=__version__),
        text(lang, "cmd_scope", lines=line_count(lang, analysis.lines), chars=len(analysis.command)),
        "",
    ]
    if not analysis.command.strip():
        lines.append(text(lang, "cmd_empty"))
        return "\n".join(lines)

    blocking = [item for item in report.checked if item.blocking]
    if analysis.findings:
        # The headline counts what it says: dangerous parts when it is a danger,
        # every part when the command is only worth reading.
        dangerous = sum(1 for finding in analysis.findings if finding.dangerous)
        count = dangerous if analysis.dangerous else len(analysis.findings)
        key = "cmd_danger_title" if analysis.dangerous else "cmd_caution_title"
        if count == 1:
            key += "_one"
        lines.append(text(lang, key, count=count))
        for position, finding in enumerate(analysis.findings, start=1):
            lines.append(f"  {position}) {text(lang, f'cmd_k_{finding.code}')}")
            lines.extend(
                _wrap("     ", text(lang, "why"), text(lang, f"cmd_m_{finding.code}", detail=finding.detail), lang)
            )
            lines.extend(_wrap("     ", text(lang, "where"), text(lang, "cmd_line", n=finding.line), lang))
            lines.extend(_wrap("     ", text(lang, "next"), text(lang, f"cmd_a_{finding.code}"), lang))
        lines.append("")
    elif blocking:
        lines.append(text(lang, "cmd_name_title", count=len(blocking)))
        lines.append("")
    else:
        lines.append(text(lang, "cmd_safe_title"))
        lines.append(text(lang, "cmd_safe_body"))
        lines.append("")

    packages = [item for item in report.checked if item.target.ecosystem != "url"]
    if packages:
        lines.append(text(lang, "cmd_packages_title"))
        for item in packages:
            lines.extend(_package_line(item, lang))
        lines.append("")

    addresses = [item for item in report.checked if item.target.ecosystem == "url"]
    if addresses:
        lines.append(text(lang, "cmd_urls_title"))
        for item in addresses:
            lines.extend(_address_line(item, lang))
        lines.append("")

    elapsed = _seconds_text(report.elapsed)
    template = "cmd_summary" if analysis.findings else "cmd_summary_safe"
    summary = "👉 " + text(
        lang,
        template,
        findings=len(analysis.findings),
        packages=len(packages),
        urls=len(addresses),
        elapsed=elapsed,
    )
    if blocking:
        summary += text(lang, "cmd_summary_note", n=len(blocking))
    lines.append(summary)
    lines.append(text(lang, "cmd_footer"))
    return "\n".join(lines)


def _package_line(item: CheckedTarget, lang: str) -> list[str]:
    status = item.status
    if status == "found":
        body = text(lang, "cmd_pkg_ok", registry=item.registry)
        reasons = item.reasons(lang)
        if reasons:
            body = f"{body} ({reasons})"
        return [f"{_status_mark(status)} {item.target.name} — {body}"]
    if status == "trap":
        return [
            f"{_status_mark(status)} {item.target.name} — "
            + text(lang, "cmd_pkg_trap", reasons=item.reasons(lang))
        ]
    if status == "missing":
        out = [f"{_status_mark(status)} {item.target.name} — {text(lang, 'cmd_pkg_missing', registry=item.registry)}"]
        names = similar.suggest(item.target.name, item.target.ecosystem)
        if names:
            out.append("     " + suggestion_message(lang, names))
        return out
    reason = (item.result.reason if item.result else "") or "?"
    return [f"{_status_mark(status)} {item.target.name} — {text(lang, 'cmd_pkg_unknown', reason=reason)}"]


def _address_line(item: CheckedTarget, lang: str) -> list[str]:
    status = item.status
    if status == "found":
        return [f"{_status_mark('found')} {item.target.name} — {text(lang, 'cmd_url_ok')}"]
    if status == "dead":
        reason = (item.result.reason if item.result else "") or "?"
        return [f"{_status_mark('dead')} {item.target.name} — {text(lang, 'cmd_url_dead', reason=reason)}"]
    reason = (item.result.reason if item.result else "") or "?"
    return [f"{_status_mark('unknown')} {item.target.name} — {text(lang, 'cmd_url_unknown', reason=reason)}"]


@dataclass
class CommandReport:
    analysis: firewall.CommandAnalysis
    checked: list[CheckedTarget]
    lang: str
    elapsed: float

    @property
    def failed(self) -> bool:
        return self.analysis.dangerous or any(item.blocking for item in self.checked)


def command_payload(report: CommandReport) -> dict:
    lang = report.lang

    def finding_entry(finding: firewall.CommandFinding) -> dict:
        return {
            "code": finding.code,
            "severity": finding.severity,
            "line": finding.line,
            "detail": finding.detail,
            "snippet": finding.snippet,
            "message": text(lang, f"cmd_m_{finding.code}", detail=finding.detail),
            "advice": text(lang, f"cmd_a_{finding.code}"),
        }

    def target_entry(item: CheckedTarget) -> dict:
        return {
            "name": item.target.name,
            "ecosystem": item.target.ecosystem,
            "status": item.status,
            "reason": item.result.reason if item.result else "",
            "http_status": item.result.status if item.result else None,
            "traps": [
                {"code": signal.code, "detail": signal.detail, "message": trap_message(lang, signal)}
                for signal in (traps.describe(item.verdict) if item.verdict else [])
            ],
            "hint": similar.suggest(item.target.name, item.target.ecosystem)
            if item.target.ecosystem in ("npm", "pypi")
            else [],
        }

    return {
        "tool": "moya",
        "version": __version__,
        "command": report.analysis.command,
        "lang": lang,
        "status": report.analysis.severity,
        "findings": [finding_entry(finding) for finding in report.analysis.findings],
        "packages": [target_entry(item) for item in report.checked if item.target.ecosystem != "url"],
        "addresses": [target_entry(item) for item in report.checked if item.target.ecosystem == "url"],
        "summary": {
            "findings": len(report.analysis.findings),
            "packages": sum(1 for item in report.checked if item.target.ecosystem != "url"),
            "addresses": sum(1 for item in report.checked if item.target.ecosystem == "url"),
            "elapsed_seconds": round(report.elapsed, 2),
        },
    }


def _run_cmd(args, settings: dict, client: RegistryClient | None = None) -> int:
    lang = args.lang if args.lang in LANGUAGES else settings["lang"]
    if lang not in LANGUAGES:
        lang = "en"
    raw = " ".join(args.command_text) if args.command_text else ""
    if raw == "-":
        raw = sys.stdin.read(firewall.MAX_COMMAND_CHARS + 1)
    started = time.perf_counter()
    analysis = firewall.analyze(raw)
    active = client or _new_client(settings, args)
    checked = check_targets(active, analysis.targets, _jobs(args, settings))
    report = CommandReport(analysis, checked, lang, time.perf_counter() - started)

    if args.json:
        print(json.dumps(command_payload(report), ensure_ascii=False, indent=2))
    else:
        print(render_command(report))
    return 1 if report.failed else 0


# -- moya install -----------------------------------------------------------


@dataclass
class InstallReport:
    ecosystem: str
    lang: str
    checked: list[CheckedTarget]
    accepted: list[str]
    invalid: list[installer.NameProblem]
    force: bool = False
    dry_run: bool = False
    command: installer.InstallCommand | None = None
    elapsed: float = 0.0
    ran: bool = False
    exit_code: int | None = None

    @property
    def problems(self) -> list[CheckedTarget]:
        return [item for item in self.checked if item.status in ("missing", "trap")]

    @property
    def missing(self) -> list[CheckedTarget]:
        return [item for item in self.checked if item.status == "missing"]

    @property
    def suspect(self) -> list[CheckedTarget]:
        return [item for item in self.checked if item.status == "trap"]

    @property
    def blocked(self) -> bool:
        if self.invalid:
            return True
        blocked = self.missing + ([] if self.force else self.suspect)
        return bool(blocked)

    @property
    def status(self) -> str:
        if self.blocked:
            return "blocked"
        if self.exit_code not in (None, 0):
            return "failed"
        if self.dry_run:
            return "dry-run"
        return "installed" if self.ran else "ready"


def render_install(report: InstallReport, *, tail: bool = True) -> str:
    """What was checked, what was blocked, and what is about to run."""

    lang = report.lang
    lines = [
        text(lang, "install_title", version=__version__),
        text(lang, "install_scope", ecosystem=report.ecosystem, count=len(report.accepted)),
        "",
    ]

    if report.invalid:
        lines.append(text(lang, "install_invalid_title"))
        for problem in report.invalid:
            lines.append(text(lang, "install_invalid", name=problem.name, reason=text(lang, problem.message_key)))
        lines.append("")

    for item in report.checked:
        lines.extend(_install_line(item, lang))
    if report.checked:
        lines.append("")

    if report.invalid or report.blocked:
        if report.invalid:
            # Already spelled out above; nothing is installed while one argument
            # is not a package name.
            pass
        elif report.missing and report.suspect:
            lines.append(text(lang, "install_blocked", missing=len(report.missing), traps=len(report.suspect)))
        elif report.missing:
            lines.append(text(lang, "install_blocked_missing", missing=len(report.missing)))
        else:
            lines.append(text(lang, "install_blocked_trap", traps=len(report.suspect)))
        if not tail:
            return "\n".join(lines)
        lines.append("")
        lines.append(_install_summary(report))
        lines.append(text(lang, "install_footer"))
        return "\n".join(lines)

    if report.force and report.suspect:
        lines.append(text(lang, "install_force", count=len(report.suspect)))
    if report.dry_run:
        lines.append(text(lang, "install_dry_run", command=report.command.display if report.command else ""))
    elif report.command is not None:
        lines.append(text(lang, "install_running", tool=report.command.tool, command=report.command.display))
    if not tail:
        return "\n".join(lines)

    lines.append("")
    lines.append(_install_summary(report))
    lines.append(text(lang, "install_footer"))
    return "\n".join(lines)


def render_install_tail(report: InstallReport) -> str:
    """The result of the installer, after its own output has been printed."""

    lang = report.lang
    lines: list[str] = []
    if report.command is not None and report.exit_code is not None:
        if report.exit_code == 0:
            lines.append(text(lang, "install_done", tool=report.command.tool, code=0))
        else:
            lines.append(text(lang, "install_failed", tool=report.command.tool, code=report.exit_code))
    lines.append(_install_summary(report))
    lines.append(text(lang, "install_footer"))
    return "\n".join(lines)


def _install_summary(report: InstallReport) -> str:
    lang = report.lang
    blocked = len(report.problems) + len(report.invalid)
    template = "install_summary_blocked" if (report.blocked or report.invalid) else "install_summary_clean"
    return "👉 " + text(
        lang,
        template,
        count=len(report.accepted) + len(report.invalid),
        blocked=blocked,
        elapsed=_seconds_text(report.elapsed),
    )


def _install_line(item: CheckedTarget, lang: str) -> list[str]:
    status = item.status
    if status == "found":
        lines = [f"  ✅ {item.target.name} — {text(lang, 'cmd_pkg_ok', registry=item.registry)}"]
        reasons = item.reasons(lang)
        if reasons:
            lines.append(f"     └ {reasons}")
        return lines
    if status == "trap":
        return ["  ⚠️ " + text(lang, "install_status_trap", name=item.target.name, reasons=item.reasons(lang))]
    if status == "missing":
        lines = ["  ⛔ " + text(lang, "install_status_missing", name=item.target.name, registry=item.registry)]
        names = similar.suggest(item.target.name, item.target.ecosystem)
        if names:
            lines.append("     " + suggestion_message(lang, names))
        return lines
    reason = (item.result.reason if item.result else "") or "?"
    return ["  💡 " + text(lang, "install_status_unknown", name=item.target.name, reason=reason)]


def install_payload(report: InstallReport) -> dict:
    lang = report.lang
    return {
        "tool": "moya",
        "version": __version__,
        "lang": lang,
        "ecosystem": report.ecosystem,
        "status": report.status,
        "force": report.force,
        "dry_run": report.dry_run,
        "command": list(report.command.argv) if report.command else [],
        "exit_code": report.exit_code,
        "packages": [
            {
                "name": item.target.name,
                "status": item.status,
                "reason": item.result.reason if item.result else "",
                "traps": [
                    {"code": signal.code, "detail": signal.detail, "message": trap_message(lang, signal)}
                    for signal in (traps.describe(item.verdict) if item.verdict else [])
                ],
                "hint": similar.suggest(item.target.name, item.target.ecosystem),
            }
            for item in report.checked
        ],
        "invalid": [
            {"name": problem.name, "reason": problem.code, "message": text(lang, problem.message_key)}
            for problem in report.invalid
        ],
    }


def _run_install(args, settings: dict, client: RegistryClient | None = None, runner=None) -> int:
    lang = args.lang if args.lang in LANGUAGES else settings["lang"]
    if lang not in LANGUAGES:
        lang = "en"
    ecosystem = args.ecosystem or installer.detect_ecosystem()
    if ecosystem not in installer.ECOSYSTEMS:
        print(text(lang, "install_ecosystem_unknown", name=ecosystem), file=sys.stderr)
        return 2

    accepted, invalid = installer.check_names(list(args.packages), ecosystem)
    started = time.perf_counter()
    if not accepted:
        if not invalid:
            print(text(lang, "install_empty"), file=sys.stderr)
            return 2
        report = InstallReport(ecosystem, lang, [], [], invalid, force=args.force, dry_run=args.dry_run)
        report.elapsed = time.perf_counter() - started
        print(
            json.dumps(install_payload(report), ensure_ascii=False, indent=2)
            if args.json
            else render_install(report)
        )
        return 1

    active = client or _new_client(settings, args)
    targets = [firewall.CommandTarget(ecosystem, name) for name in accepted]
    checked = check_targets(active, targets, _jobs(args, settings))
    report = InstallReport(
        ecosystem=ecosystem,
        lang=lang,
        checked=checked,
        accepted=accepted,
        invalid=invalid,
        force=args.force,
        dry_run=args.dry_run,
        command=None,
    )
    # A blocked install has no command: nothing will be handed to pip or npm.
    if not report.blocked:
        report.command = installer.build_command(ecosystem, accepted)
    report.elapsed = time.perf_counter() - started

    if report.blocked or args.dry_run:
        print(
            json.dumps(install_payload(report), ensure_ascii=False, indent=2)
            if args.json
            else render_install(report)
        )
        return 1 if report.blocked else 0

    if not installer.installer_available(ecosystem):
        tool = "npm" if ecosystem == "npm" else "pip"
        hint = text(lang, "install_no_npm" if ecosystem == "npm" else "install_no_pip")
        print(text(lang, "install_no_tool", tool=tool, hint=hint), file=sys.stderr)
        return 2

    if args.json:
        report.ran = True
        report.exit_code = installer.run(report.command, runner=runner)
        print(json.dumps(install_payload(report), ensure_ascii=False, indent=2))
        return 0 if report.exit_code == 0 else 1

    # Say what will run first, let the installer print its own output, then
    # close with the result. The report never claims success on its own.
    print(render_install(report, tail=False))
    sys.stdout.flush()
    report.ran = True
    report.exit_code = installer.run(report.command, runner=runner)
    print(render_install_tail(report))
    return 0 if report.exit_code == 0 else 1


# ---------------------------------------------------------------------------
# arguments
# ---------------------------------------------------------------------------


def _add_scan_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", nargs="?", default=".", help="folder to check (default: .)")
    parser.add_argument(
        "--lang",
        default=None,
        metavar="en|ko",
        help="language of the report: en (default) or ko",
    )
    parser.add_argument(
        "--format",
        default="text",
        choices=FORMATS,
        help="text (default), json, or github annotations",
    )
    parser.add_argument("--json", action="store_true", help="shortcut for --format json")
    parser.add_argument(
        "--check-urls",
        action="store_true",
        help="also test links found in docs and comments (slower)",
    )
    parser.add_argument(
        "--only",
        default=None,
        metavar="LIST",
        help="comma list of: " + ", ".join(SCAN_KINDS),
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATH",
        help="skip a file or folder, glob allowed (repeatable)",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="NAME",
        help="allow a name you know is fine: name, npm:name, pypi:name, github:owner/repo (repeatable)",
    )
    parser.add_argument("--timeout", type=float, default=None, help="seconds per request (default: 10)")
    parser.add_argument("--jobs", type=int, default=None, help="parallel checks (default: 8, max: 64)")
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="ignore the local TTL cache and ask every registry again (also: $MOYA_NO_CACHE=1)",
    )
    parser.add_argument(
        "--clear-cache",
        action="store_true",
        help="delete the local TTL cache (~/.cache/moya/cache.json) before scanning",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        default=None,
        help="also fail when a name could not be checked (offline, rate limit)",
    )
    parser.add_argument("--quiet", action="store_true", help="print only the summary line")
    parser.add_argument(
        "--github-token",
        default=None,
        help="GitHub token for higher rate limits (default: $GITHUB_TOKEN)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moya",
        description="모야 (moya) — check that the packages, Docker images, CDN scripts, "
        "GitHub Actions and links an AI wrote into your project actually exist.",
        epilog="Run `moya` with no arguments to check the folder you are in. "
        "Report a bug: https://github.com/hodoi-ing/moya/issues",
    )
    parser.add_argument("-V", "--version", action="version", version=f"moya {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    scan_parser = subparsers.add_parser("scan", help="check a folder (this is also the default)")
    _add_scan_arguments(scan_parser)

    check_parser = subparsers.add_parser("check", help="same as `moya scan` (the command AI agents are told to run)")
    _add_scan_arguments(check_parser)

    init_parser = subparsers.add_parser(
        "init",
        help="add a short instruction block so your AI assistant checks names before installing",
    )
    init_parser.add_argument("path", nargs="?", default=".", help="project folder (default: .)")
    init_parser.add_argument(
        "--target",
        default="all",
        choices=agentfiles.TARGETS,
        help="which agent instruction file to write: codex (AGENTS.md), claude (CLAUDE.md), "
        "cursor (.cursorrules) or all (default)",
    )
    init_parser.add_argument("--lang", default=None, metavar="en|ko", help="language of the messages: en or ko")

    subparsers.add_parser("mcp", help="run a Model Context Protocol server on stdin/stdout (for Codex, Claude Code, Cursor)")

    cmd_parser = subparsers.add_parser(
        "cmd",
        help="read a command an AI gave you before you run it (curl … | bash, pip install …)",
    )
    # Not "command": that name is the subcommand dest, and a positional of the
    # same name would overwrite it with the argument list.
    cmd_parser.add_argument(
        "command_text",
        nargs="*",
        help="the command itself in quotes, or - to read it from stdin",
    )
    cmd_parser.add_argument("--lang", default=None, metavar="en|ko", help="language of the report: en or ko")
    cmd_parser.add_argument("--json", action="store_true", help="machine-readable output")
    cmd_parser.add_argument("--timeout", type=float, default=None, help="seconds per request (default: 10)")
    cmd_parser.add_argument("--jobs", type=int, default=None, help="parallel checks (default: 8, max: 64)")
    cmd_parser.add_argument("--no-cache", action="store_true", help="ignore the local TTL cache")
    cmd_parser.add_argument(
        "--github-token",
        default=None,
        help="GitHub token for higher rate limits (default: $GITHUB_TOKEN)",
    )

    install_parser = subparsers.add_parser(
        "install",
        help="check names first, then install them with pip or npm (blocked names are never installed)",
    )
    install_parser.add_argument("packages", nargs="*", help="package names, one or more")
    install_parser.add_argument(
        "--ecosystem",
        default=None,
        choices=installer.ECOSYSTEMS,
        help="pypi or npm (default: guessed from the folder)",
    )
    install_parser.add_argument(
        "--force",
        action="store_true",
        help="install a name moya suspects is a trap (never installs a name that does not exist)",
    )
    install_parser.add_argument("--dry-run", action="store_true", help="check and print the plan, install nothing")
    install_parser.add_argument("--lang", default=None, metavar="en|ko", help="language of the report: en or ko")
    install_parser.add_argument("--json", action="store_true", help="machine-readable output")
    install_parser.add_argument("--timeout", type=float, default=None, help="seconds per request (default: 10)")
    install_parser.add_argument("--jobs", type=int, default=None, help="parallel checks (default: 8, max: 64)")
    install_parser.add_argument("--no-cache", action="store_true", help="ignore the local TTL cache")
    install_parser.add_argument(
        "--github-token",
        default=None,
        help="GitHub token for higher rate limits (default: $GITHUB_TOKEN)",
    )

    prompt_parser = subparsers.add_parser(
        "prompt",
        help="check a copied prompt before you paste it into an AI (file, --text, or stdin with `-`)",
    )
    prompt_parser.add_argument(
        "source",
        nargs="?",
        default="-",
        help="a .txt/.md file, or - to read the text from stdin (default: stdin)",
    )
    prompt_parser.add_argument("--text", default=None, metavar="TEXT", help="the prompt text itself, in quotes")
    prompt_parser.add_argument("--lang", default=None, metavar="en|ko", help="language of the report: en or ko")
    prompt_parser.add_argument("--json", action="store_true", help="machine-readable output")
    prompt_parser.add_argument(
        "--clean",
        action="store_true",
        help="remove the risky parts and print the clean prompt you can paste instead",
    )

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="one-pass project health check: AI rule files, MCP configs, packages and secret files",
    )
    doctor_parser.add_argument("path", nargs="?", default=".", help="project folder (default: .)")
    doctor_parser.add_argument("--json", action="store_true", help="machine-readable output")
    doctor_parser.add_argument(
        "--lang", default=None, metavar="ko|en", help="language of the report: ko (default) or en"
    )
    doctor_parser.add_argument(
        "--offline",
        action="store_true",
        help="skip registry lookups and run only the local structure, typo and trap-pattern checks",
    )
    return parser


def _with_default_command(argv: list[str]) -> list[str]:
    """`moya`, `moya .`, `moya --lang ko` all mean `moya scan …`."""

    if not argv:
        return ["scan", "."]
    top_level = {
        "scan",
        "check",
        "init",
        "mcp",
        "prompt",
        "cmd",
        "install",
        "doctor",
        "-h",
        "--help",
        "--version",
        "-V",
    }
    if argv[0] in top_level:
        return argv
    return ["scan"] + argv


def _only_kinds(raw: str | None, check_urls: bool) -> tuple[str, ...]:
    if raw:
        wanted = {item.strip().lower() for item in raw.split(",") if item.strip()}
        return tuple(kind for kind in SCAN_KINDS if kind in wanted)
    kinds = list(DEFAULT_KINDS)
    if check_urls:
        kinds.append("urls")
    return tuple(kinds)


# ---------------------------------------------------------------------------
# subcommands
# ---------------------------------------------------------------------------


def _run_init(args) -> int:
    lang = args.lang if args.lang in LANGUAGES else "en"
    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"moya: no such folder: {args.path}", file=sys.stderr)
        return 2
    if args.target not in agentfiles.TARGETS:
        print(text(lang, "init_unknown", target=args.target), file=sys.stderr)
        return 2

    print(text(lang, "init_title", version=__version__))
    print(text(lang, "init_target", target=args.target))
    print("")
    blocked = 0
    for result in agentfiles.init(root, args.target):
        if result.action == "blocked":
            blocked += 1
        print("  " + text(lang, f"init_{result.action}", path=result.path))
    print("")
    print(text(lang, "init_next"))
    return 1 if blocked else 0


def _run_mcp() -> int:
    if sys.stdin.isatty():  # a person typed `moya mcp`: say what is happening
        print(text("en", "mcp_ready", version=__version__), file=sys.stderr)
    return mcp_server.serve(sys.stdin, sys.stdout, runner=tool_runner)


MAX_PROMPT_BYTES = 1_500_000


def _read_prompt(source: str, lang: str) -> tuple[str, str]:
    """``(text, where it came from)`` for `moya prompt`."""

    if source == "-":
        data = sys.stdin.read(MAX_PROMPT_BYTES + 1)
        return data[:MAX_PROMPT_BYTES], text(lang, "prompt_source_stdin")
    path = os.path.abspath(source)
    if not os.path.isfile(path):
        raise FileNotFoundError(source)
    if os.path.getsize(path) > MAX_PROMPT_BYTES:
        raise ValueError("too large")
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read(MAX_PROMPT_BYTES), source


def render_prompt_report(findings: list[RiskFinding], source: str, lines: int, lang: str) -> str:
    """Kept as a thin wrapper so the CLI and tests read naturally."""

    return render_prompt(findings, source, lines, lang)


def _run_doctor(args, client: RegistryClient | None = None) -> int:
    lang = args.lang if args.lang in LANGUAGES else "ko"
    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"moya: no such folder: {args.path}", file=sys.stderr)
        return 2
    try:
        report = project_doctor.run_doctor(root, lang=lang, offline=args.offline, client=client)
    except FileNotFoundError:
        print(f"moya: no such folder: {args.path}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(project_doctor.doctor_payload(report), ensure_ascii=False, indent=2))
    else:
        print(project_doctor.render_doctor(report))
    return 0 if report.grade == "HEALTHY" else 1


def _run_prompt(args) -> int:
    lang = args.lang if args.lang in LANGUAGES else "en"
    if args.text is not None:
        body, source = args.text[:MAX_PROMPT_BYTES], text(lang, "prompt_source_text")
    else:
        try:
            body, source = _read_prompt(args.source, lang)
        except FileNotFoundError:
            print(f"moya: no such file: {args.source}", file=sys.stderr)
            return 2
        except (OSError, ValueError) as exc:
            print(f"moya: cannot read {args.source}: {exc}", file=sys.stderr)
            return 2

    findings = inspect_text(body, source)
    lines = len(body.splitlines())
    clean = clean_prompt_text(body, source) if getattr(args, "clean", False) else None
    if args.json:
        payload = {
            "tool": "moya",
            "version": __version__,
            "source": source,
            "status": "dangerous" if findings else "safe",
            "lines": lines,
            "risks": [
                {
                    "kind": risk.kind,
                    "line": risk.line,
                    "detail": risk.detail,
                    "snippet": risk.snippet,
                    "message": risk_message(lang, risk),
                    "advice": risk_advice(lang, risk),
                }
                for risk in findings
            ],
        }
        if clean is not None:
            payload["status"] = "review" if clean.needs_manual_review else "clean"
            payload["clean"] = clean_payload(clean)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif clean is not None:
        print(render_clean(clean, findings, source, lines, lang))
    else:
        print(render_prompt(findings, source, lines, lang))
    if clean is not None:
        return 1 if clean.needs_manual_review else 0
    return 1 if findings else 0


def main(argv: list[str] | None = None, *, client: RegistryClient | None = None, runner=None) -> int:
    raw_argv = list(sys.argv[1:]) if argv is None else list(argv)
    parser = build_parser()
    args = parser.parse_args(_with_default_command(raw_argv))

    if args.command == "init":
        return _run_init(args)
    if args.command == "mcp":
        return _run_mcp()
    if args.command == "prompt":
        return _run_prompt(args)
    if args.command == "doctor":
        return _run_doctor(args, client)
    if args.command == "cmd":
        return _run_cmd(args, _prepare(os.getcwd()), client)
    if args.command == "install":
        return _run_install(args, _prepare(os.getcwd()), client, runner)
    if args.command not in ("scan", "check"):
        parser.print_help()
        return 0

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"moya: no such folder: {args.path}", file=sys.stderr)
        return 2

    token = args.github_token
    report = run_check(
        root,
        lang=args.lang,
        only=args.only,
        check_urls=True if args.check_urls else None,
        excludes=tuple(args.exclude),
        ignores=tuple(args.ignore),
        jobs=args.jobs,
        strict=args.strict,
        timeout=args.timeout,
        token=token,
        client=client,
        no_cache=args.no_cache,
        clear_cache=args.clear_cache,
    )

    output_format = "json" if args.json else args.format
    if output_format == "json":
        print(json.dumps(report_payload(report), ensure_ascii=False, indent=2))
    elif output_format == "github":
        print(render_github(report))
    else:
        print(render_text(report, quiet=args.quiet))

    write_step_summary(report)
    return 1 if report.failed else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
