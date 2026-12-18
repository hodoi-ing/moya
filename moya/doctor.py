"""``moya doctor`` — a whole-project health check in one pass.

Think of it as a checkup at the doctor's office for a project folder.  Four
exams run, each one read-only and confined to the folder:

1. **AI rule and prompt files** — every ``CLAUDE.md``, ``AGENTS.md``,
   ``.cursorrules``, ``.github/copilot-instructions.md`` and friends is read
   by the detectors already behind ``moya prompt``.
2. **MCP config files** — ``.mcp.json``, ``.cursor/mcp.json``,
   ``claude_desktop_config.json`` and similar are checked for unencrypted
   ``http://`` servers, risky shell commands and hardcoded API keys.  Every
   secret value is masked (``sk-12***``) before it reaches any report.
3. **Packages, manifests and trap packages** — the existing scanners collect
   names from manifests, imports, docs, workflows, Docker files and CDN tags.
   Online (the default) every unique name is looked up in parallel through
   the local cache and judged by :mod:`moya.traps`; ``--offline`` skips the
   network and runs only structure, typo and lookalike-pattern checks.
4. **Secret files and ``.gitignore``** — a ``.env``, ``*.pem``, ``id_rsa`` or
   ``credentials.json`` that sits in the folder while ``.gitignore`` does not
   cover it is a one-push leak.  Every finding comes with the exact one-line
   command to ignore it.

Nothing here writes to disk, runs a program or follows a symlink out of the
folder.  Reads go through :func:`moya.scanners.read_text`, which already
refuses escapes, pipes, devices and oversized files.
"""

from __future__ import annotations

import json
import os
import re
import stat
import textwrap
import time
import tomllib
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fnmatch import fnmatch

from . import __version__
from . import traps
from .cache import DEFAULT_TTL as CACHE_TTL, LocalCache
from .messages import (
    LANGUAGES,
    reasons_message,
    risk_advice,
    risk_message,
    suggestion_message,
    text,
)
from .prompts import inspect_text, is_prompt_file, safe_text
from .registries import RegistryClient
from .scanners import iter_files, load_config, read_text
from .similar import POPULAR, similar_names, suggest

#: Upper bound on worker threads, matching the scanner.
MAX_JOBS = 64
#: Everything the package exam reads; ``prompts`` has its own exam above.
PACKAGE_KINDS = ("manifests", "imports", "docs", "workflows", "docker", "cdn")

GRADES = ("HEALTHY", "WARN", "CRITICAL")
STATUSES = ("PASS", "WARN", "FAIL")

#: Extra instruction files an agent reads, beyond :func:`prompts.is_prompt_file`.
AI_RULE_NAMES = frozenset(
    {
        "claude.md",
        "agents.md",
        "gemini.md",
        "copilot-instructions.md",
        ".cursorrules",
        ".windsurfrules",
        ".clinerules",
        ".aider.conf.yml",
        "skill.md",
        ".clinerules.md",
    }
)
AI_RULE_DIRS = (
    ".cursor/rules/",
    ".claude/commands/",
    ".github/instructions/",
    ".windsurf/rules/",
)
AI_RULE_SUFFIXES = (".md", ".mdc", ".txt")

#: Config files used by MCP clients (Claude Desktop, Cursor, VS Code, Cline…).
MCP_FILENAMES = frozenset(
    {
        ".mcp.json",
        "mcp.json",
        "claude_desktop_config.json",
        "cline_mcp_settings.json",
        "mcp_config.json",
        "mcp-config.json",
    }
)

#: Files that usually hold a credential.  ``.env.example`` and friends are not.
SECRET_FILE_NAMES = frozenset(
    {
        ".env",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "credentials.json",
        "secrets.json",
        ".npmrc",
        ".netrc",
        ".pypirc",
        "kubeconfig",
    }
)
SECRET_FILE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".ppk")
SAFE_ENV_SUFFIXES = (".example", ".sample", ".template", ".dist", ".defaults")

#: Token shapes people paste into MCP configs by mistake.  Specific shapes first.
CREDENTIAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("github", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("slack", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("stripe", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("npm", re.compile(r"\bnpm_[A-Za-z0-9]{20,}\b")),
    ("gitlab", re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}\b")),
    ("huggingface", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")),
    ("openai", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{16,}\b")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----")),
)
ASSIGNED_CREDENTIAL = re.compile(
    r"(?i)(?P<key>\"?[A-Za-z0-9_.-]*"
    r"(?:api[_-]?key|secret|token|password|passwd|access[_-]?key|private[_-]?key)"
    r"[A-Za-z0-9_.-]*\"?)\s*[:=]\s*(?P<quote>[\"'])(?P<value>[^\"'\r\n]{8,256})(?P=quote)"
)
PLACEHOLDER_VALUE = re.compile(
    r"(?i)^(?:\$\{?[A-Za-z_][\w.-]*\}?|<[^>]+>|%[A-Za-z_]+%|"
    r"your[_-].*|changeme|change[_-]?me|replace[_-]?me|example.*|placeholder.*|"
    r"todo|none|null|true|false|\.{3,}|x{3,}|\*{3,})$"
)
URL_PATTERN = re.compile(r"""https?://[^\s"'<>\\]+""", re.IGNORECASE)
SHELL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "curl | sh",
        re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]{0,400}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"),
    ),
    (
        "sh -c $(curl …)",
        re.compile(r"(?i)\b(?:bash|sh)\s+-c\s+[\"']?\$\(\s*(?:curl|wget)\b"),
    ),
    (
        "bash -c",
        re.compile(r"(?i)\b(?:bash|sh|zsh|dash)\s+-c\b"),
    ),
    (
        "powershell -c",
        re.compile(r"(?i)\b(?:powershell|pwsh)(?:\.exe)?\b[^\n]{0,120}\b(?:-c|-command|-enc|-encodedcommand)\b"),
    ),
    ("cmd /c", re.compile(r"(?i)\bcmd(?:\.exe)?\s+/c\b")),
    (
        "base64 | sh",
        re.compile(r"(?i)\bbase64\b[^\n|]{0,120}\|\s*(?:sudo\s+)?(?:ba|z)?sh\b"),
    ),
    ("eval/exec", re.compile(r"(?i)\b(?:eval|exec)\s*\(")),
)

DOCTOR_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "title": "moya v{version} · 🩺 moya doctor — whole-project health check",
        "scope": "checking {root} · {files} files · {mode}",
        "mode_online": "online — registry checks use the local cache",
        "mode_offline": "offline — no network, local checks only",
        "score_line": "Health score {score}/100 · grade {grade}",
        "grade_healthy": "HEALTHY — nothing needs fixing.",
        "grade_warn": "WARN — a few things are worth a look.",
        "grade_critical": "CRITICAL — fix the FAIL items before you push.",
        "summary": "{fails} FAIL · {warns} WARN · {passes} PASS · {elapsed}s",
        "axis_ai": "① AI rule & prompt files",
        "axis_mcp": "② MCP config files",
        "axis_packages": "③ Packages, manifests & trap packages",
        "axis_secrets": "④ Secret files & .gitignore",
        "axis_clean": "No problems found.",
        "axis_score": "{score}/25",
        "axis_checked": "{count} checked",
        "offline_note": "Offline mode: only manifest structure, typo hints and lookalike patterns ran; registry lookups were skipped.",
        "skipped_unknown": "{count} name(s) could not be checked (network or rate limit) — not counted as a problem.",
        "footer": "moya doctor only read files. Nothing was installed or changed.",
        "cred_label_anthropic": "Anthropic key",
        "cred_label_github_pat": "GitHub token",
        "cred_label_github": "GitHub token",
        "cred_label_aws": "AWS access key",
        "cred_label_google": "Google API key",
        "cred_label_slack": "Slack token",
        "cred_label_stripe": "Stripe key",
        "cred_label_npm": "npm token",
        "cred_label_gitlab": "GitLab token",
        "cred_label_huggingface": "Hugging Face token",
        "cred_label_openai": "OpenAI-style key",
        "cred_label_private_key": "private key header",
        "msg_mcp_insecure_http": "MCP config has an unencrypted http:// address ({detail}) — tool calls and prompts can be read on the way",
        "adv_mcp_insecure_http": "Change it to an https:// address, or remove the server if you do not trust it.",
        "msg_mcp_local_http": "MCP config talks to localhost over http:// ({detail}) — fine on one machine, risky if the port is open to the network",
        "adv_mcp_local_http": "Prefer https, or make sure the server listens only on 127.0.0.1.",
        "msg_mcp_shell_exec": "MCP config runs a risky shell command ({detail}) — an AI using this server could run arbitrary commands",
        "adv_mcp_shell_exec": "Remove that server, or replace it with one that does not download and pipe scripts into a shell.",
        "msg_mcp_credential": "MCP config has what looks like a hardcoded secret ({detail}) — anyone who sees this file gets the key",
        "adv_mcp_credential": "Delete the key and read it from an environment variable such as ${API_KEY}; if the file was ever pushed, revoke and re-issue the key.",
        "msg_mcp_invalid_json": "MCP config is not valid JSON ({detail}) — a broken file is ignored or misread by the client",
        "adv_mcp_invalid_json": 'Fix the JSON syntax (commas, quotes). You can ask your AI: "fix this JSON and keep every server".',
        "msg_mcp_invalid_shape": "MCP config should be a JSON object at the top level — this file is not",
        "adv_mcp_invalid_shape": "Restore the file from your MCP client's example, or wrap the settings in { }.",
        "msg_package_missing": "“{name}” is not on {registry} — most likely a name an AI invented. Do not install or use it.",
        "adv_package_missing": 'Remove that line or replace it with a real name. Tell your AI: "moya says {name} does not exist on {registry}. Replace it with a real one."',
        "msg_docker_tag": "Docker Hub has the image “{name}”, but not the tag “{tag}” — `docker build` stops at this line",
        "adv_docker_tag": "Use a tag that exists, or drop the tag to get the default one.",
        "msg_cdn_dead": "CDN file or link does not answer — {name} ({reason})",
        "adv_cdn_dead": "Open the address in a browser; if nothing loads, ask your AI for the correct address or serve the file from your own project.",
        "msg_package_trap": "“{name}” exists, but looks like a trap: {reasons}",
        "adv_package_trap": "Do not install it until you are sure. Ask your AI to use a well-known real package instead.",
        "msg_package_deprecated": "“{name}” is marked deprecated — nobody maintains it any more",
        "adv_package_deprecated": "Plan to move to a maintained alternative.",
        "msg_typo_suspect": "“{name}” looks one or two letters away from the popular package {names} — check whether it is a typo",
        "adv_typo_suspect": "If you really meant {name}, keep it; if not, use {names}. Ask your AI to check the spelling.",
        "msg_trap_lookalike": "“{name}” copies the popular package “{base}” with a suffix — names like this are often parked to catch you",
        "adv_trap_lookalike": "Use the real “{base}” package instead, or confirm the author before installing.",
        "msg_manifest_invalid": "This manifest could not be parsed ({detail}) — package checks skipped it",
        "adv_manifest_invalid": 'Fix the JSON/TOML syntax. You can ask your AI: "find and fix the syntax error in this file".',
        "msg_cred_unignored": "`{path}` may hold secret values, but .gitignore does not cover it — pushing it to GitHub exposes it",
    },
    "ko": {
        "title": "moya v{version} · 🩺 moya doctor — 프로젝트 종합 건강검진",
        "scope": "{root} 확인 중 · 파일 {files}개 · {mode}",
        "mode_online": "온라인 — 로컬 캐시를 쓰며 저장소를 확인합니다",
        "mode_offline": "오프라인 — 네트워크 없이 로컬 검사만 합니다",
        "score_line": "건강 점수 {score}/100 · 등급 {grade}",
        "grade_healthy": "HEALTHY — 고칠 것이 없습니다.",
        "grade_warn": "WARN — 한 번쯤 살펴볼 항목이 있습니다.",
        "grade_critical": "CRITICAL — push 전에 FAIL 항목을 고치세요.",
        "summary": "FAIL {fails} · WARN {warns} · PASS {passes} · {elapsed}초",
        "axis_ai": "① AI 규칙·프롬프트 파일 보안 검진",
        "axis_mcp": "② MCP 설정 파일 검진",
        "axis_packages": "③ 패키지·매니페스트·함정 패키지 검진",
        "axis_secrets": "④ 비밀키 파일·.gitignore 실수 방지",
        "axis_clean": "문제를 찾지 못했습니다.",
        "axis_score": "{score}/25",
        "axis_checked": "{count}개 확인",
        "offline_note": "오프라인 모드: 매니페스트 구조, 오타 의심, 흉내 낸 이름 패턴만 검사했고 저장소 조회는 건너뛰었습니다.",
        "skipped_unknown": "이름 {count}개는 확인하지 못했습니다 (네트워크·요청 제한) — 문제로 세지 않았습니다.",
        "footer": "moya doctor는 파일을 읽기만 했습니다. 설치하거나 바꾼 것은 없습니다.",
        "cred_label_anthropic": "Anthropic 키",
        "cred_label_github_pat": "GitHub 토큰",
        "cred_label_github": "GitHub 토큰",
        "cred_label_aws": "AWS 액세스 키",
        "cred_label_google": "Google API 키",
        "cred_label_slack": "Slack 토큰",
        "cred_label_stripe": "Stripe 키",
        "cred_label_npm": "npm 토큰",
        "cred_label_gitlab": "GitLab 토큰",
        "cred_label_huggingface": "Hugging Face 토큰",
        "cred_label_openai": "OpenAI 형식 키",
        "cred_label_private_key": "개인키 헤더",
        "msg_mcp_insecure_http": "MCP 설정에 암호화되지 않은 http:// 주소가 있습니다 ({detail}) — 도구 호출과 프롬프트가 평문으로 오갑니다",
        "adv_mcp_insecure_http": "https:// 주소로 바꾸거나, 믿을 수 없는 서버라면 지우세요.",
        "msg_mcp_local_http": "MCP 설정이 localhost로 http://를 씁니다 ({detail}) — 같은 PC 안이라 괜찮지만, 포트가 네트워크에 열려 있으면 위험합니다",
        "adv_mcp_local_http": "가능하면 https를 쓰고, 로컬 서버는 127.0.0.1에만 열어 두세요.",
        "msg_mcp_shell_exec": "MCP 설정에 위험한 셸 실행이 있습니다 ({detail}) — 이 서버를 쓰는 AI가 임의의 명령을 실행할 수 있습니다",
        "adv_mcp_shell_exec": "그 서버를 지우거나, 스크립트를 내려받아 셸로 넘기지 않는 서버로 바꾸세요.",
        "msg_mcp_credential": "MCP 설정에 API 키·토큰으로 보이는 값이 그대로 있습니다 ({detail}) — 이 파일을 보는 사람은 누구나 키를 가집니다",
        "adv_mcp_credential": "키를 지우고 ${API_KEY} 같은 환경변수에서 읽게 바꾸세요. 이미 올린 적이 있다면 그 키를 폐기하고 다시 발급하세요.",
        "msg_mcp_invalid_json": "MCP 설정이 올바른 JSON이 아닙니다 ({detail}) — 깨진 파일은 무시되거나 잘못 읽힙니다",
        "adv_mcp_invalid_json": "JSON 문법(쉼표, 따옴표)을 고치세요. AI에게 \"이 JSON 문법을 고치고 서버 목록은 그대로 둬\"라고 해도 됩니다.",
        "msg_mcp_invalid_shape": "MCP 설정은 맨 바깥이 JSON 객체여야 하는데 이 파일은 아닙니다",
        "adv_mcp_invalid_shape": "MCP 클라이언트의 예시 파일에서 다시 가져오거나, 설정을 { } 안에 넣으세요.",
        "msg_package_missing": "“{name}”이(가) {registry}에 없습니다 — AI가 지어낸 이름일 가능성이 큽니다. 설치하거나 쓰지 마세요.",
        "adv_package_missing": "그 줄을 지우거나 실제로 있는 이름으로 바꾸세요. AI에게 \"moya가 {name}이(가) {registry}에 없다고 합니다. 실제 패키지로 바꿔 주세요\"라고 하면 됩니다.",
        "msg_docker_tag": "Docker Hub에 “{name}” 이미지는 있지만 “{tag}” 태그가 없습니다 — `docker build`가 이 줄에서 멈춥니다",
        "adv_docker_tag": "실제로 있는 태그로 바꾸거나, 태그를 빼서 기본 태그를 쓰세요.",
        "msg_cdn_dead": "CDN 파일·링크가 응답하지 않습니다 — {name} ({reason})",
        "adv_cdn_dead": "브라우저에서 주소를 한 번 열어 보세요. 아무것도 안 나오면 AI에게 정확한 주소를 묻거나 내 프로젝트에서 직접 제공하세요.",
        "msg_package_trap": "“{name}”은(는) 있긴 한데 함정 의심: {reasons}",
        "adv_package_trap": "확실히 알기 전에는 설치하지 마세요. AI에게 널리 쓰이는 실제 패키지로 바꿔 달라고 하세요.",
        "msg_package_deprecated": "“{name}”은(는) 더 이상 관리되지 않는다고 표시되어 있습니다",
        "adv_package_deprecated": "관리되고 있는 대체 패키지로 옮길 계획을 세우세요.",
        "msg_typo_suspect": "“{name}”이(가) 인기 패키지 {names}와(과) 한두 글자 차이입니다 — 오타인지 확인하세요",
        "adv_typo_suspect": "정말 {name}을(를) 쓰려던 것이면 그대로 두고, 아니면 {names}(으)로 바꾸세요. AI에게 철자를 확인해 달라고 하세요.",
        "msg_trap_lookalike": "“{name}”은(는) 인기 패키지 “{base}” 뒤에 꼬리표를 붙인 이름입니다 — 이렇게 생긴 이름은 사람을 속이려고 잡아 둔 경우가 많습니다",
        "adv_trap_lookalike": "진짜 “{base}” 패키지를 쓰거나, 설치 전에 만든 사람을 확인하세요.",
        "msg_manifest_invalid": "매니페스트를 읽지 못했습니다 ({detail}) — 패키지 검사가 이 파일을 건너뛰었습니다",
        "adv_manifest_invalid": "JSON·TOML 문법을 고치세요. AI에게 \"이 파일의 문법 오류를 찾아서 고쳐 줘\"라고 해도 됩니다.",
        "msg_cred_unignored": "`{path}`에 비밀 값이 들어갈 수 있는데 .gitignore가 막고 있지 않습니다 — 커밋하면 GitHub에 그대로 올라갑니다",
    },
}


def t(lang: str, key: str, **values) -> str:
    """One doctor message in the requested language (English if missing)."""

    table = DOCTOR_TEXTS.get(lang) or DOCTOR_TEXTS["en"]
    template = table.get(key) or DOCTOR_TEXTS["en"].get(key, "")
    if not values:
        return template
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return template


# ---------------------------------------------------------------------------
# masking and sanitising
# ---------------------------------------------------------------------------


def mask_secret(value: str) -> str:
    """``sk-12***`` — enough to recognise the key, never enough to use it."""

    value = (value or "").strip()
    if len(value) < 8:
        return "***"
    return value[:5] + "***"


def redact_secrets(value: str) -> str:
    """Mask every known token shape inside an arbitrary string."""

    if not isinstance(value, str) or not value:
        return ""
    result = value
    for _label, pattern in CREDENTIAL_PATTERNS:
        result = pattern.sub(lambda match: mask_secret(match.group(0)), result)
    return result


def _quote_shell(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


# ---------------------------------------------------------------------------
# report types
# ---------------------------------------------------------------------------


@dataclass
class DoctorIssue:
    severity: str  # fail | warn
    code: str
    path: str
    line: int
    message: str
    advice: str
    detail: str = ""
    hint: str = ""

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "path": self.path,
            "line": self.line,
            "location": self.location,
            "detail": self.detail,
            "message": self.message,
            "advice": self.advice,
            "hint": self.hint,
        }


def _issue(
    severity: str,
    code: str,
    path: str,
    line: int,
    message: str,
    advice: str,
    *,
    detail: str = "",
    hint: str = "",
) -> DoctorIssue:
    """Build an issue whose every text field is sanitised and secret-masked."""

    return DoctorIssue(
        severity=severity,
        code=code,
        path=redact_secrets(safe_text(str(path), 240)),
        line=int(line or 0),
        detail=redact_secrets(safe_text(str(detail), 120)),
        message=redact_secrets(safe_text(str(message), 500)),
        advice=redact_secrets(safe_text(str(advice), 500)),
        hint=redact_secrets(safe_text(str(hint), 200)),
    )


@dataclass
class DoctorAxis:
    id: str
    title: str
    issues: list[DoctorIssue] = field(default_factory=list)
    examined: list[str] = field(default_factory=list)
    checked: int = 0
    skipped_unknown: int = 0

    @property
    def status(self) -> str:
        if any(issue.severity == "fail" for issue in self.issues):
            return "FAIL"
        if any(issue.severity == "warn" for issue in self.issues):
            return "WARN"
        return "PASS"

    @property
    def score(self) -> int:
        penalty = sum(25 if issue.severity == "fail" else 5 for issue in self.issues)
        return max(0, 25 - penalty)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "score": self.score,
            "max_score": 25,
            "checked": self.checked,
            "examined": self.examined[:100],
            "skipped_unknown": self.skipped_unknown,
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass
class DoctorReport:
    root: str
    lang: str
    offline: bool
    elapsed: float
    files: int
    axes: list[DoctorAxis]

    @property
    def issues(self) -> list[DoctorIssue]:
        return [issue for axis in self.axes for issue in axis.issues]

    @property
    def score(self) -> int:
        return sum(axis.score for axis in self.axes)

    @property
    def grade(self) -> str:
        if any(axis.status == "FAIL" for axis in self.axes):
            return "CRITICAL"
        if any(axis.status == "WARN" for axis in self.axes):
            return "WARN"
        return "HEALTHY"

    @property
    def counts(self) -> dict[str, int]:
        issues = self.issues
        return {
            "fail": sum(1 for issue in issues if issue.severity == "fail"),
            "warn": sum(1 for issue in issues if issue.severity == "warn"),
            "pass": sum(1 for axis in self.axes if axis.status == "PASS"),
            "issues": len(issues),
        }


# ---------------------------------------------------------------------------
# filesystem helpers (read-only, confined to root)
# ---------------------------------------------------------------------------


def _settings(root: str) -> dict:
    config = load_config(root)
    excludes = config.get("exclude") or config.get("excludes") or []
    ignores = config.get("ignore") or []
    if isinstance(excludes, str):
        excludes = [excludes]
    if isinstance(ignores, str):
        ignores = [ignores]
    return {
        "excludes": tuple(str(item) for item in excludes if isinstance(item, (str, int, float))),
        "ignores": tuple(str(item) for item in ignores if isinstance(item, (str, int, float))),
        "jobs": _as_int(config.get("jobs"), 8),
        "timeout": _as_float(config.get("timeout"), 10.0),
        "no_cache": bool(config.get("no_cache") or config.get("no-cache") or False),
    }


def _as_int(value, default: int) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value, default: float) -> float:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _regular_inside(root: str, rel_path: str) -> bool:
    """True when ``rel_path`` is a regular file whose real path stays in root."""

    full = os.path.join(root, rel_path)
    try:
        real_root = os.path.realpath(root)
        real_file = os.path.realpath(full)
        if real_file != real_root and not real_file.startswith(real_root + os.sep):
            return False
        info = os.stat(real_file)
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(info.st_mode)


# ---------------------------------------------------------------------------
# ① AI rule and prompt files
# ---------------------------------------------------------------------------


def is_ai_rule_file(rel_path: str) -> bool:
    """Every file an AI coding agent may read as standing instructions."""

    if is_prompt_file(rel_path):
        return True
    normalized = rel_path.replace(os.sep, "/").lower()
    base = os.path.basename(normalized)
    if base in AI_RULE_NAMES:
        return True
    if normalized.startswith(AI_RULE_DIRS) and normalized.endswith(AI_RULE_SUFFIXES):
        return True
    return False


def _axis_ai_rules(root: str, files: list[str], lang: str) -> DoctorAxis:
    axis = DoctorAxis(id="ai_rules", title=t(lang, "axis_ai"))
    for rel in files:
        if not is_ai_rule_file(rel):
            continue
        if not _regular_inside(root, rel):
            continue
        axis.checked += 1
        axis.examined.append(rel)
        body = read_text(root, rel)
        if not body:
            continue
        for finding in inspect_text(body, rel):
            severity = "warn" if finding.kind in ("shortlink", "homoglyph") else "fail"
            code = f"prompt_{finding.kind}"
            axis.issues.append(
                _issue(
                    severity,
                    code,
                    finding.path or rel,
                    finding.line,
                    risk_message(lang, finding.kind, finding.detail, finding.path or rel),
                    risk_advice(lang, finding.kind, finding.detail, finding.path or rel),
                    detail=finding.detail,
                )
            )
    axis.issues.sort(key=lambda issue: (issue.path, issue.line, issue.code))
    return axis


# ---------------------------------------------------------------------------
# ② MCP config files
# ---------------------------------------------------------------------------


def is_mcp_config_file(rel_path: str) -> bool:
    base = os.path.basename(rel_path.replace(os.sep, "/")).lower()
    return base in MCP_FILENAMES


def _url_host(url: str) -> str:
    rest = url.split("://", 1)[1] if "://" in url else url
    host = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    if host.startswith("["):
        end = host.find("]")
        host = host[: end + 1] if end != -1 else host
    elif ":" in host:
        host = host.split(":", 1)[0]
    return host.strip().lower()


def _is_local_host(host: str) -> bool:
    local = {
        "localhost",
        "127.0.0.1",
        "[::1]",
        "::1",
        "0.0.0.0",  # nosec B104 — a check name, never a socket bind
    }
    return host in local or host.startswith("127.")


def _looks_like_placeholder_value(value: str) -> bool:
    return bool(PLACEHOLDER_VALUE.match(value.strip()))


def _mcp_line_issues(rel: str, line_no: int, line: str, lang: str) -> list[DoctorIssue]:
    issues: list[DoctorIssue] = []

    # 1. unencrypted remote addresses
    seen_urls: set[str] = set()
    for match in URL_PATTERN.finditer(line):
        url = match.group(0).rstrip(".,;:!?*_~\"'")
        if not url.lower().startswith("http://") or url in seen_urls:
            continue
        seen_urls.add(url)
        host = _url_host(url)
        detail = safe_text(url, 80)
        if _is_local_host(host):
            issues.append(
                _issue(
                    "warn",
                    "mcp_local_http",
                    rel,
                    line_no,
                    t(lang, "msg_mcp_local_http", detail=detail),
                    t(lang, "adv_mcp_local_http"),
                    detail=detail,
                )
            )
        else:
            issues.append(
                _issue(
                    "fail",
                    "mcp_insecure_http",
                    rel,
                    line_no,
                    t(lang, "msg_mcp_insecure_http", detail=detail),
                    t(lang, "adv_mcp_insecure_http"),
                    detail=detail,
                )
            )

    # 2. risky shell execution patterns
    seen_shell: set[str] = set()
    for label, pattern in SHELL_PATTERNS:
        if label in seen_shell or not pattern.search(line):
            continue
        seen_shell.add(label)
        issues.append(
            _issue(
                "fail",
                "mcp_shell_exec",
                rel,
                line_no,
                t(lang, "msg_mcp_shell_exec", detail=label),
                t(lang, "adv_mcp_shell_exec"),
                detail=label,
            )
        )

    # 3. hardcoded secrets — the raw value never leaves this function
    taken: list[tuple[int, int]] = []
    for label, pattern in CREDENTIAL_PATTERNS:
        for match in pattern.finditer(line):
            start, end = match.span()
            if any(start < other_end and end > other_start for other_start, other_end in taken):
                continue
            taken.append((start, end))
            masked = f"{t(lang, 'cred_label_' + label)} {mask_secret(match.group(0))}"
            issues.append(
                _issue(
                    "fail",
                    "mcp_secret",
                    rel,
                    line_no,
                    t(lang, "msg_mcp_credential", detail=masked),
                    t(lang, "adv_mcp_credential"),
                    detail=masked,
                )
            )
    for match in ASSIGNED_CREDENTIAL.finditer(line):
        start, end = match.span()
        if any(start < other_end and end > other_start for other_start, other_end in taken):
            continue
        raw_value = match.group("value")
        if _looks_like_placeholder_value(raw_value) or raw_value.lower().startswith(("http://", "https://")):
            continue
        taken.append((start, end))
        key = match.group("key").strip("\"'")
        key = safe_text(key, 40) or "secret"
        masked = f"{key}={mask_secret(raw_value)}"
        issues.append(
            _issue(
                "fail",
                "mcp_secret",
                rel,
                line_no,
                t(lang, "msg_mcp_credential", detail=masked),
                t(lang, "adv_mcp_credential"),
                detail=masked,
            )
        )
    return issues


def _axis_mcp(root: str, files: list[str], lang: str) -> DoctorAxis:
    axis = DoctorAxis(id="mcp", title=t(lang, "axis_mcp"))
    for rel in files:
        if not is_mcp_config_file(rel) or not _regular_inside(root, rel):
            continue
        axis.checked += 1
        axis.examined.append(rel)
        body = read_text(root, rel)
        if not body.strip():
            continue
        try:
            data = json.loads(body)
        except ValueError as exc:
            detail = safe_text(str(exc), 100)
            axis.issues.append(
                _issue(
                    "warn",
                    "mcp_invalid_json",
                    rel,
                    1,
                    t(lang, "msg_mcp_invalid_json", detail=detail),
                    t(lang, "adv_mcp_invalid_json"),
                    detail=detail,
                )
            )
        else:
            if not isinstance(data, dict):
                axis.issues.append(
                    _issue(
                        "warn",
                        "mcp_invalid_shape",
                        rel,
                        1,
                        t(lang, "msg_mcp_invalid_shape"),
                        t(lang, "adv_mcp_invalid_shape"),
                    )
                )
        for line_no, line in enumerate(body.splitlines(), start=1):
            axis.issues.extend(_mcp_line_issues(rel, line_no, line, lang))
    axis.issues.sort(key=lambda issue: (issue.path, issue.line, issue.code, issue.detail))
    return axis


# ---------------------------------------------------------------------------
# ③ packages, manifests and trap packages
# ---------------------------------------------------------------------------


def _manifest_line(error: Exception) -> int:
    match = re.search(r"line (\d+)", str(error))
    if match:
        return int(match.group(1))
    lineno = getattr(error, "lineno", None)
    return int(lineno) if isinstance(lineno, int) and lineno > 0 else 1


def _structure_issues(root: str, files: list[str], lang: str) -> list[DoctorIssue]:
    issues: list[DoctorIssue] = []
    for rel in files:
        base = os.path.basename(rel).lower()
        if base not in ("package.json", "pyproject.toml") or not _regular_inside(root, rel):
            continue
        body = read_text(root, rel)
        if not body.strip():
            continue
        try:
            if base == "package.json":
                json.loads(body)
            else:
                tomllib.loads(body)
        except ValueError as exc:
            detail = f"{rel}: {safe_text(str(exc), 80)}"
            issues.append(
                _issue(
                    "warn",
                    "manifest_invalid",
                    rel,
                    _manifest_line(exc),
                    t(lang, "msg_manifest_invalid", detail=safe_text(str(exc), 100)),
                    t(lang, "adv_manifest_invalid"),
                    detail=detail,
                )
            )
    return issues


def _offline_target_issues(targets, lang: str) -> list[DoctorIssue]:
    """Typos and lookalike names judged from the curated popular list alone."""

    issues: list[DoctorIssue] = []
    seen: set[tuple[str, str]] = set()
    for target in targets:
        ecosystem = target.ecosystem
        if ecosystem not in ("npm", "pypi"):
            continue
        key = (ecosystem, target.name.lower())
        if key in seen:
            continue
        seen.add(key)
        name = target.name
        if traps.is_verified_popular(name, ecosystem):
            continue
        near = similar_names(name, ecosystem, limit=2)
        if near:
            names = [item for _distance, item in near]
            issues.append(
                _issue(
                    "warn",
                    "typo_suspect",
                    target.path,
                    target.line,
                    t(lang, "msg_typo_suspect", name=name, names=", ".join(f"“{n}”" for n in names)),
                    t(lang, "adv_typo_suspect", name=name, names=names[0]),
                    detail=name,
                    hint=suggestion_message(lang, names),
                )
            )
            continue
        core = name.rsplit("/", 1)[-1].lower()
        for suffix in traps.LOOKALIKE_SUFFIXES:
            if not core.endswith(suffix) or len(core) - len(suffix) < 3:
                continue
            base = core[: -len(suffix)]
            popular = {item.lower() for item in POPULAR.get(ecosystem, ())}
            if base in popular:
                issues.append(
                    _issue(
                        "warn",
                        "trap_lookalike",
                        target.path,
                        target.line,
                        t(lang, "msg_trap_lookalike", name=name, base=base),
                        t(lang, "adv_trap_lookalike", name=name, base=base),
                        detail=name,
                    )
                )
            break
    return issues


def _target_key(target) -> tuple[str, str, str]:
    ecosystem = target.ecosystem
    name = target.name
    if ecosystem in ("npm", "pypi", "github", "docker"):
        name = name.strip().lower()
    return (ecosystem, name, target.tag)


def _lookup_one(client, ecosystem: str, name: str, tag: str = ""):
    if ecosystem == "npm":
        method = getattr(client, "npm_meta", None)
        return method(name) if callable(method) else client.npm(name)
    if ecosystem == "pypi":
        method = getattr(client, "pypi_meta", None)
        return method(name) if callable(method) else client.pypi(name)
    if ecosystem == "github":
        return client.github_repo(name)
    if ecosystem == "docker":
        return client.docker(name, tag)
    return client.url(name)


def _registry_label(ecosystem: str) -> str:
    return {
        "npm": "npm",
        "pypi": "PyPI",
        "github": "GitHub",
        "docker": "Docker Hub",
    }.get(ecosystem, ecosystem)


def _online_target_issues(
    client,
    targets,
    lang: str,
    jobs: int,
) -> tuple[list[DoctorIssue], int, int]:
    """Look every unique name up in parallel; returns (issues, checked, unknown)."""

    groups: dict[tuple[str, str, str], list] = {}
    for target in targets:
        groups.setdefault(_target_key(target), []).append(target)
    if not groups:
        return [], 0, 0

    workers = max(1, min(jobs, len(groups), MAX_JOBS))
    results: dict[tuple[str, str, str], object] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_lookup_one, client, key[0], key[1], key[2]): key for key in groups
        }
        for future, key in futures.items():
            results[key] = future.result()
    flush = getattr(client, "flush_cache", None)
    if callable(flush):
        flush()

    issues: list[DoctorIssue] = []
    unknown = 0
    for key, occurrences in groups.items():
        result = results[key]
        ecosystem, name, _tag = key
        verdict = None
        if ecosystem in ("npm", "pypi") and getattr(result, "meta", None) is not None:
            verdict = traps.assess(name, ecosystem, result.meta)
        for target in occurrences:
            if getattr(result, "missing", False):
                if target.ecosystem in ("cdn", "url"):
                    reason = getattr(result, "reason", "") or "no answer"
                    issues.append(
                        _issue(
                            "fail",
                            "cdn_dead",
                            target.path,
                            target.line,
                            t(lang, "msg_cdn_dead", name=target.name, reason=reason),
                            t(lang, "adv_cdn_dead"),
                            detail=target.name,
                        )
                    )
                    continue
                if getattr(result, "kind", "") == "docker-tag":
                    issues.append(
                        _issue(
                            "fail",
                            "docker_tag_missing",
                            target.path,
                            target.line,
                            t(lang, "msg_docker_tag", name=target.name, tag=target.tag or "latest"),
                            t(lang, "adv_docker_tag"),
                            detail=f"{target.name}:{target.tag}",
                        )
                    )
                    continue
                registry = _registry_label(target.ecosystem)
                names = suggest(target.name, target.ecosystem) if target.ecosystem in ("npm", "pypi") else []
                issues.append(
                    _issue(
                        "fail",
                        "package_missing",
                        target.path,
                        target.line,
                        t(lang, "msg_package_missing", name=target.name, registry=registry),
                        t(lang, "adv_package_missing", name=target.name, registry=registry),
                        detail=target.name,
                        hint=suggestion_message(lang, names) if names else "",
                    )
                )
                continue
            if getattr(result, "found", False) and verdict is not None:
                if verdict.suspect:
                    reasons = reasons_message(lang, traps.describe(verdict))
                    issues.append(
                        _issue(
                            "fail",
                            "package_trap",
                            target.path,
                            target.line,
                            t(lang, "msg_package_trap", name=name, reasons=reasons),
                            t(lang, "adv_package_trap", name=name),
                            detail=name,
                        )
                    )
                elif any(signal.code == "deprecated" for signal in verdict.notes):
                    issues.append(
                        _issue(
                            "warn",
                            "package_deprecated",
                            target.path,
                            target.line,
                            t(lang, "msg_package_deprecated", name=name),
                            t(lang, "adv_package_deprecated"),
                            detail=name,
                        )
                    )
                continue
            if getattr(result, "unknown", False):
                unknown += 1
    return issues, len(groups), unknown


def _axis_packages(
    root: str,
    files: list[str],
    lang: str,
    offline: bool,
    client,
    settings: dict,
    jobs: int | None,
) -> DoctorAxis:
    axis = DoctorAxis(id="packages", title=t(lang, "axis_packages"))
    excludes = settings["excludes"]
    ignores = settings["ignores"]

    from .cli import _ignored, collect_targets

    targets = collect_targets(root, files, PACKAGE_KINDS, excludes)
    targets = [target for target in targets if not _ignored(target, ignores)]

    axis.issues.extend(_structure_issues(root, files, lang))

    if offline:
        axis.issues.extend(_offline_target_issues(targets, lang))
        axis.checked = len({_target_key(target)[:2] for target in targets})
        axis.issues.sort(key=lambda issue: (issue.path, issue.line, issue.code))
        return axis

    active = client
    if active is None:
        env_no_cache = os.environ.get("MOYA_NO_CACHE", "").strip().lower() not in ("", "0", "false", "no")
        use_cache = not (settings["no_cache"] or env_no_cache)
        token = os.environ.get("MOYA_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
        active = RegistryClient(
            timeout=settings["timeout"],
            github_token=token,
            cache=LocalCache(None, ttl=CACHE_TTL) if use_cache else None,
        )
    worker_count = max(1, min(jobs if jobs is not None else settings["jobs"], MAX_JOBS))
    online_issues, checked, unknown = _online_target_issues(active, targets, lang, worker_count)
    axis.issues.extend(online_issues)
    axis.checked = checked
    axis.skipped_unknown = unknown
    axis.issues.sort(key=lambda issue: (issue.path, issue.line, issue.code))
    return axis


# ---------------------------------------------------------------------------
# ④ secret files and .gitignore
# ---------------------------------------------------------------------------


def is_secret_file(rel_path: str) -> bool:
    base = os.path.basename(rel_path.replace(os.sep, "/")).lower()
    if base == ".env" or base.startswith(".env."):
        return not any(base.endswith(suffix) for suffix in SAFE_ENV_SUFFIXES)
    if base in SECRET_FILE_NAMES:
        return True
    if base.endswith(SECRET_FILE_SUFFIXES):
        return True
    if base.startswith("service-account") and base.endswith(".json"):
        return True
    return False


def parse_gitignore(body: str) -> list[tuple[str, bool]]:
    rules: list[tuple[str, bool]] = []
    for raw in body.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        negate = line.startswith("!")
        pattern = line[1:] if negate else line
        pattern = pattern.strip()
        if not pattern or pattern == "/":
            continue
        rules.append((pattern, negate))
    return rules


def _gitignore_rule_matches(target: str, pattern: str) -> bool:
    pat = pattern.replace("\\", "/")
    anchored = pat.startswith("/")
    if anchored:
        pat = pat[1:]
    directory_only = pat.endswith("/")
    if directory_only:
        pat = pat[:-1]
    if not pat:
        return False
    parts = target.split("/")
    if directory_only:
        parents = parts[:-1]
        if not parents:
            return False
        if "/" in pat or anchored:
            parent_path = "/".join(parents)
            return (
                parent_path == pat
                or parent_path.startswith(pat + "/")
                or fnmatch(parent_path, pat)
                or fnmatch(parent_path, pat + "/*")
            )
        return any(fnmatch(part, pat) for part in parents)
    if "/" in pat or anchored:
        return fnmatch(target, pat)
    return any(fnmatch(part, pat) for part in parts)


def gitignore_ignores(rel_path: str, entries: list[tuple[str, list[tuple[str, bool]]]]) -> bool:
    """Git's last-match-wins rule, applied over every ``.gitignore`` above ``rel_path``."""

    ignored = False
    for directory, rules in entries:
        if directory:
            prefix = directory + "/"
            if not rel_path.startswith(prefix):
                continue
            target = rel_path[len(prefix) :]
        else:
            target = rel_path
        for pattern, negate in rules:
            if _gitignore_rule_matches(target, pattern):
                ignored = not negate
    return ignored


def _gitignore_entries(root: str, files: list[str]) -> list[tuple[str, list[tuple[str, bool]]]]:
    entries: list[tuple[str, list[tuple[str, bool]]]] = []
    for rel in files:
        if os.path.basename(rel) != ".gitignore" or not _regular_inside(root, rel):
            continue
        body = read_text(root, rel)
        if not body:
            continue
        directory = os.path.dirname(rel).replace(os.sep, "/")
        entries.append((directory, parse_gitignore(body)))
    entries.sort(key=lambda item: (item[0].count("/") if item[0] else -1, item[0]))
    return entries


def _axis_secrets(root: str, files: list[str], lang: str) -> DoctorAxis:
    axis = DoctorAxis(id="secrets", title=t(lang, "axis_secrets"))
    entries = _gitignore_entries(root, files)
    for rel in files:
        if not is_secret_file(rel) or not _regular_inside(root, rel):
            continue
        axis.checked += 1
        axis.examined.append(rel)
        if gitignore_ignores(rel, entries):
            continue
        command = f"echo {_quote_shell(rel)} >> .gitignore"
        axis.issues.append(
            _issue(
                "fail",
                "secret_unignored",
                rel,
                0,
                t(lang, "msg_cred_unignored", path=rel),
                command,
                detail=rel,
            )
        )
    return axis


# ---------------------------------------------------------------------------
# running and reporting
# ---------------------------------------------------------------------------


def run_doctor(
    path: str = ".",
    *,
    lang: str = "ko",
    offline: bool = False,
    client=None,
    jobs: int | None = None,
) -> DoctorReport:
    """Run all four exams on ``path`` without changing anything."""

    started = time.perf_counter()
    if lang not in LANGUAGES:
        lang = "en"
    root = os.path.abspath(path or ".")
    if not os.path.isdir(root):
        raise FileNotFoundError(f"no such folder: {path}")
    settings = _settings(root)
    files = iter_files(root, settings["excludes"])
    axes = [
        _axis_ai_rules(root, files, lang),
        _axis_mcp(root, files, lang),
        _axis_packages(root, files, lang, offline, client, settings, jobs),
        _axis_secrets(root, files, lang),
    ]
    return DoctorReport(
        root=root,
        lang=lang,
        offline=offline,
        elapsed=time.perf_counter() - started,
        files=len(files),
        axes=axes,
    )


def doctor_payload(report: DoctorReport) -> dict:
    counts = report.counts
    return {
        "tool": "moya",
        "version": __version__,
        "command": "doctor",
        "root": report.root,
        "lang": report.lang,
        "offline": report.offline,
        "status": report.grade,
        "grade": report.grade,
        "score": report.score,
        "elapsed_seconds": round(report.elapsed, 2),
        "summary": {
            "score": report.score,
            "grade": report.grade,
            "fail": counts["fail"],
            "warn": counts["warn"],
            "pass": counts["pass"],
            "issues": counts["issues"],
            "files": report.files,
        },
        "axes": [axis.to_dict() for axis in report.axes],
        "issues": [
            {"axis": axis.id, **issue.to_dict()} for axis in report.axes for issue in axis.issues
        ],
    }


def _display_width(value: str) -> int:
    return sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in value)


def _wrap(prefix: str, value: str, lang: str) -> list[str]:
    width = 54 if lang == "ko" else 96
    indent = " " * _display_width(prefix)
    return textwrap.wrap(
        prefix + value,
        width=width,
        subsequent_indent=indent,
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


def _seconds_text(value: float) -> str:
    return f"{value:.2f}" if value < 10 else f"{value:.1f}"


def render_doctor(report: DoctorReport) -> str:
    lang = report.lang
    lines: list[str] = [
        t(lang, "title", version=__version__),
        t(
            lang,
            "scope",
            root=_display_root(report.root),
            files=report.files,
            mode=t(lang, "mode_offline" if report.offline else "mode_online"),
        ),
        "",
    ]
    lines.extend(_wrap("", t(lang, "score_line", score=report.score, grade=report.grade), lang))
    lines.append(t(lang, f"grade_{report.grade.lower()}"))
    lines.append("")

    for axis in report.axes:
        lines.append(f"[{axis.status}] {axis.title} · {t(lang, 'axis_score', score=axis.score)}")
        if axis.id == "packages" and report.offline:
            lines.extend(_wrap("   ", t(lang, "offline_note"), lang))
        for issue in axis.issues:
            mark = "❌" if issue.severity == "fail" else "⚠️"
            lines.extend(_wrap(f"   {mark} ", issue.message, lang))
            if issue.hint:
                lines.extend(_wrap("      ↳ ", issue.hint, lang))
            lines.extend(_wrap("      ", f"{text(lang, 'where')}: {issue.location}", lang))
            lines.extend(_wrap("      ", f"{text(lang, 'next')}: {issue.advice}", lang))
        if not axis.issues:
            lines.append("   ✅ " + t(lang, "axis_clean"))
        if axis.checked and axis.id != "secrets":
            lines.append("   " + t(lang, "axis_checked", count=axis.checked))
        if axis.skipped_unknown:
            lines.extend(_wrap("   ", t(lang, "skipped_unknown", count=axis.skipped_unknown), lang))
        lines.append("")

    counts = report.counts
    lines.append(
        "👉 "
        + t(
            lang,
            "summary",
            fails=counts["fail"],
            warns=counts["warn"],
            passes=counts["pass"],
            elapsed=_seconds_text(report.elapsed),
        )
    )
    lines.append(t(lang, "footer"))
    return "\n".join(lines)
