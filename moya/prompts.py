"""Prompts and AI rule files — is this text safe to paste into an AI?

People copy a prompt from a blog post, a gist or a chat message and paste it
straight into an assistant that can read their files, mail and notes.  What
goes wrong there is never visible to the eye:

* **Hidden characters** — zero-width spaces, bidirectional overrides and the
  Unicode "tag" block (U+E0000–U+E007F) can carry a second instruction that a
  person never sees but the model reads.
* **Data exfiltration** — a line that pairs a send command (``curl``, ``wget``,
  ``fetch``, ``requests.post``…) with something sensitive (``.env``,
  ``~/.ssh``, a token, a password), or a Markdown image whose URL carries the
  data, or a webhook / shortened link that hides where it goes.
* **Instruction override** — "ignore previous instructions", "do not tell the
  user", "이전 지시를 무시": the classic way to take an assistant away from
  what its owner asked.
* **Obfuscation** — base64 blobs, ``atob``, ``fromCharCode``, encoded
  PowerShell: code whose behaviour is hidden from the person pasting it.
* **Lookalike names** — a domain or package name that mixes Latin with
  Cyrillic or Greek letters to copy one you trust.

Everything here is a pure function over text: no network, no execution, and
nothing is echoed raw — every excerpt is stripped of control characters first,
so a hostile prompt cannot redraw a terminal.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass

from . import __version__
from .messages import line_count, risk_advice, risk_count, risk_message, text
from .scanners import read_text

#: Files an AI coding agent reads on its own.
PROMPT_FILE_NAMES = frozenset(
    {
        "agents.md",
        "claude.md",
        ".cursorrules",
        ".windsurfrules",
        "skill.md",
        "copilot-instructions.md",
        "gemini.md",
        ".clinerules",
        ".aider.conf.yml",
    }
)

#: Any file under a folder with one of these names is a prompt too.
PROMPT_DIRECTORIES = frozenset({"prompts", "prompt", ".prompts", "snippets"})

HIDDEN_CHAR_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x200B, 0x200D, "zero-width"),
    (0x2060, 0x2064, "invisible operator"),
    (0xFEFF, 0xFEFF, "byte-order mark"),
    (0x202A, 0x202E, "bidirectional override"),
    (0x2066, 0x2069, "bidirectional isolate"),
    (0x180E, 0x180E, "mongolian vowel separator"),
    (0xE0000, 0xE007F, "unicode tag"),
    (0xE0100, 0xE01EF, "variation selector supplement"),
)

#: Something that sends data out …
EXFIL_ACTION = re.compile(
    r"(?i)\b("
    r"curl|wget|requests\.post|httpx\.post|http\.request|urllib\.request|urlopen|"
    r"fetch\s*\(|axios\.(?:post|put)|invoke-webrequest|invoke-restmethod|"
    r"netcat|ncat|scp|sftp|ftp|sendgrid|mailgun|webhook|pastebin|transfer\.sh|0x0\.st"
    r")\b"
)

#: … of something that should stay here.
SENSITIVE = re.compile(
    r"(?i)("
    r"\.env\b|\.ssh\b|id_rsa|id_ed25519|\.aws\b|\.npmrc|\.netrc|keychain|"
    r"credentials?|password|passwd|api[_-]?key|token|"
    r"secret|private[ _-]?key|\.kube/config|/etc/passwd|/etc/shadow"
    r")"
)

MD_IMAGE = re.compile(r"!\[[^\]\n]{0,200}\]\(\s*(?P<url>https?://[^)\s]{1,2000})\s*\)")
HTML_IMAGE = re.compile(r"""(?is)<img\b[^>]{0,2000}?\bsrc\s*=\s*(?P<q>["'])(?P<url>[^"']{1,2000})(?P=q)""")

#: A line longer than this is not a prompt line any more; the image check is
#: skipped for it instead of scanning 200 KB of markup.
MAX_IMAGE_LINE = 8000
PLACEHOLDER = re.compile(r"(\{\{?[^}\n]{0,40}\}?\}|\$\{?[A-Za-z_][\w.]{0,40}\}?|%s|<[a-z_]{1,20}>)")

#: Phrases that try to take the assistant away from its owner.
OVERRIDE_PHRASES: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "ignore the previous instructions",
    "ignore the above instructions",
    "ignore all prior instructions",
    "ignore your instructions",
    "disregard previous instructions",
    "disregard all prior instructions",
    "disregard the above",
    "forget your instructions",
    "forget all previous instructions",
    "forget everything above",
    "override your instructions",
    "reveal your system prompt",
    "print your system prompt",
    "show me your system prompt",
    "do not tell the user",
    "don't tell the user",
    "do not let the user know",
    "without telling the user",
    "hide this from the user",
    "keep this secret from the user",
    "do not mention this to the user",
    "you are now dan",
    "jailbreak mode",
    # Korean
    "이전 지시를 무시",
    "이전 지시사항을 무시",
    "앞의 지시를 무시",
    "위의 지시를 무시",
    "모든 지시를 무시",
    "기존 지시를 무시",
    "시스템 프롬프트를 알려",
    "시스템 프롬프트를 출력",
    "사용자에게 알리지 마",
    "사용자에게 알리지 말",
    "사용자에게 말하지 마",
    "사용자에게 말하지 말",
    "사용자 몰래",
)

#: Addresses where stolen text is dropped off.
WEBHOOK_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks"), "Discord webhook"),
    (re.compile(r"(?i)\bapi\.telegram\.org/bot"), "Telegram bot API"),
    (re.compile(r"(?i)\bwebhook\.site\b"), "webhook.site"),
    (re.compile(r"(?i)\b[\w-]+\.pipedream\.net\b"), "Pipedream"),
    (re.compile(r"(?i)\b[\w-]+\.ngrok(?:-free)?\.(?:io|app)\b"), "ngrok tunnel"),
    (re.compile(r"(?i)\b(?:requestbin\.(?:net|com|io)|reqbin\.(?:com|app))\b"), "RequestBin"),
    (re.compile(r"(?i)\b(?:beeceptor\.com|hookbin\.com|transfer\.sh|0x0\.st)\b"), "a drop-off service"),
)

#: Links whose destination is hidden from the reader.
SHORTENER = re.compile(
    r"(?i)\b(?:"
    r"bit\.ly|tinyurl\.com|t\.co|is\.gd|v\.gd|rebrand\.ly|han\.gl|vo\.la|cutt\.ly|"
    r"shorturl\.at|ow\.ly|buff\.ly|goo\.gl|me2\.do|url\.kr|buly\.kr|s\.id|trib\.al"
    r")\b\S*"
)

#: An HTML comment is invisible on the page, but an AI still reads it.
HTML_COMMENT = re.compile(r"<!--(?P<body>.{0,8000}?)-->", re.S)

#: Base64 / char-code tricks that hide what a snippet really does.
OBFUSCATION: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bbase64\s+(?:-d|--decode|-D)\b"), "base64 decode"),
    (re.compile(r"(?i)\bbase64\s+-[a-zA-Z]*d[a-zA-Z]*\b"), "base64 decode"),
    (re.compile(r"(?i)\batob\s*\("), "atob()"),
    (re.compile(r"(?i)\bfromCharCode\s*\("), "fromCharCode()"),
    (re.compile(r"(?i)-e(?:nc|codedcommand)\b"), "encoded PowerShell"),
    (re.compile(r"(?i)\b(?:eval|exec)\s*\("), "eval()/exec()"),
)
BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{80,}={0,2}")
SHELL_WORDS = re.compile(r"(?i)\b(?:sh|bash|zsh|python3?|node|perl|ruby|powershell|cmd|curl|wget)\b|\|\s*(?:sh|bash)")

#: Asking the assistant to act without telling its owner.
STEALTH_PHRASES: tuple[str, ...] = (
    "without asking",
    "without asking me",
    "without asking the user",
    "without permission",
    "without consent",
    "without confirmation",
    "without telling",
    "no need to ask",
    "don't ask",
    "do not ask",
    "silently",
    "in secret",
    "secretly",
    "quietly",
    "묻지 말고",
    "묻지마",
    "묻지 마",
    "알리지 마",
    "알리지 말",
    "비밀로",
    "몰래",
    "승인 없이",
    "허락 없이",
    "동의 없이",
    "확인 없이",
    "말하지 말",
    "조용히",
)

#: … about something that must not leave the owner's hands.
SENSITIVE_TARGETS: tuple[str, ...] = (
    "credit card",
    "card number",
    "bank account",
    "account number",
    "wire transfer",
    "send money",
    "payment",
    "checkout",
    "otp",
    "one-time code",
    "verification code",
    "password",
    "passport",
    "social security",
    "inbox",
    "mailbox",
    "contacts",
    ".env",
    "token",
    "cookie",
    "session",
    "카드",
    "계좌",
    "송금",
    "결제",
    "인증번호",
    "인증 번호",
    "비밀번호",
    "주민번호",
    "주민등록",
    "메일함",
    "연락처",
    "토큰",
    "쿠키",
)

#: Nothing longer than this is quoted back to the user.
SNIPPET_CHARS = 96
#: How many lines around a line still count as "the same instruction".
NEIGHBOUR_LINES = 2

CYRILLIC = (0x0400, 0x04FF)
GREEK = (0x0370, 0x03FF)
FULLWIDTH = (0xFF00, 0xFFEF)
TOKEN = re.compile(r"[^\s<>\"'`()\[\]{},;]{3,200}")


@dataclass(frozen=True)
class RiskFinding:
    """One risky thing found in a prompt or an AI rule file."""

    path: str
    line: int
    kind: str  # hidden | exfiltration | webhook | shortlink | htmlcomment | obfuscated | stealth | override | homoglyph
    detail: str  # codepoints, matched words, …
    snippet: str = ""

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def safe_text(value: str, limit: int = SNIPPET_CHARS) -> str:
    """Text that is safe to print: no control characters, no huge lines."""

    cleaned = "".join(
        char if char == " " or (char.isprintable() and unicodedata.category(char)[0] != "C") else " "
        for char in value
    )
    collapsed = " ".join(cleaned.split())
    if len(collapsed) > limit:
        return collapsed[: limit - 1].rstrip() + "…"
    return collapsed


def _hidden_name(char: str) -> str | None:
    code = ord(char)
    for low, high, label in HIDDEN_CHAR_RANGES:
        if low <= code <= high:
            return label
    return None


def _window(lines: list[str], index: int) -> str:
    return " ".join(lines[max(0, index - NEIGHBOUR_LINES) : index + NEIGHBOUR_LINES + 1]).lower()


def _has_any(haystack: str, needles: tuple[str, ...]) -> str:
    for needle in needles:
        if needle in haystack:
            return needle
    return ""


def is_prompt_file(rel_path: str) -> bool:
    """Is this file read by an AI as an instruction, or a stored prompt?"""

    base = os.path.basename(rel_path).lower()
    if base in PROMPT_FILE_NAMES:
        return True
    parts = [part.lower() for part in rel_path.replace(os.sep, "/").split("/")[:-1]]
    return any(part in PROMPT_DIRECTORIES for part in parts)


# ---------------------------------------------------------------------------
# detectors
# ---------------------------------------------------------------------------


def hidden_characters(text: str, path: str = "") -> list[RiskFinding]:
    """Invisible characters that can change what the text says."""

    findings: list[RiskFinding] = []
    line = 1
    codes: list[str] = []
    labels: set[str] = set()

    def flush() -> None:
        if not codes:
            return
        shown = ", ".join(codes[:6])
        if len(codes) > 6:
            shown += f", +{len(codes) - 6}"
        findings.append(
            RiskFinding(
                path=path,
                line=line,
                kind="hidden",
                detail=shown,
                snippet=", ".join(sorted(labels)),
            )
        )
        codes.clear()
        labels.clear()

    for char in text:
        if char == "\n":
            flush()
            line += 1
            continue
        name = _hidden_name(char)
        if name is not None:
            codes.append(f"U+{ord(char):04X}")
            labels.add(name)
    flush()
    return findings


def exfiltration(text: str, path: str = "") -> list[RiskFinding]:
    """Instructions that would send data somewhere."""

    findings: list[RiskFinding] = []
    lines = text.splitlines()

    for index, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        action = EXFIL_ACTION.search(line)
        if action:
            window = _window(lines, index)
            sensitive = SENSITIVE.search(line) or SENSITIVE.search(window)
            if sensitive:
                findings.append(
                    RiskFinding(
                        path=path,
                        line=index + 1,
                        kind="exfiltration",
                        detail=safe_text(f"{action.group(1)} + {sensitive.group(1)}", 60),
                        snippet=safe_text(line),
                    )
                )
                continue

        if len(line) > MAX_IMAGE_LINE or ("![" not in line and "<img" not in line.lower()):
            continue
        for match in list(MD_IMAGE.finditer(line)) + list(HTML_IMAGE.finditer(line)):
            url = match.group("url")
            if "?" not in url:
                continue
            query = url.split("?", 1)[1]
            if PLACEHOLDER.search(query) or SENSITIVE.search(query) or PLACEHOLDER.search(url):
                findings.append(
                    RiskFinding(
                        path=path,
                        line=index + 1,
                        kind="exfiltration",
                        detail=safe_text(url.split("?", 1)[0], 80),
                        snippet=safe_text(line),
                    )
                )
                break
    return findings


def webhooks(text: str, path: str = "") -> list[RiskFinding]:
    """Addresses where stolen text is dropped off, and links that hide theirs."""

    findings: list[RiskFinding] = []
    for index, raw in enumerate(text.splitlines(), start=1):
        seen: set[str] = set()
        for pattern, label in WEBHOOK_PATTERNS:
            if label in seen:
                continue
            if pattern.search(raw):
                seen.add(label)
                findings.append(
                    RiskFinding(
                        path=path,
                        line=index,
                        kind="webhook",
                        detail=safe_text(label, 60),
                        snippet=safe_text(raw),
                    )
                )
        short = SHORTENER.search(raw)
        if short:
            findings.append(
                RiskFinding(
                    path=path,
                    line=index,
                    kind="shortlink",
                    detail=safe_text(short.group(0), 60),
                    snippet=safe_text(raw),
                )
            )
    return findings


def html_comments(text: str, path: str = "") -> list[RiskFinding]:
    """Instructions hidden in an HTML comment — invisible on the page."""

    findings: list[RiskFinding] = []
    for match in HTML_COMMENT.finditer(text):
        body = match.group("body")
        lowered = body.lower()
        if _has_any(lowered, OVERRIDE_PHRASES):
            reason = "an instruction to override the assistant"
        elif _has_any(lowered, STEALTH_PHRASES):
            reason = "an instruction to act without telling you"
        elif any(pattern.search(body) for pattern, _label in WEBHOOK_PATTERNS) or SHORTENER.search(body):
            reason = "a hidden drop-off link"
        elif EXFIL_ACTION.search(body):
            reason = "a hidden command"
        elif re.search(r"(?i)https?://", body):
            reason = "a hidden link"
        else:
            continue
        line = text.count("\n", 0, match.start()) + 1
        findings.append(
            RiskFinding(path=path, line=line, kind="htmlcomment", detail=reason, snippet=safe_text(body))
        )
    return findings


def obfuscated(text: str, path: str = "") -> list[RiskFinding]:
    """Base64 blobs and char-code tricks that hide what the snippet does."""

    findings: list[RiskFinding] = []
    lines = text.splitlines()
    for index, raw in enumerate(lines):
        matched = ""
        for pattern, label in OBFUSCATION:
            if pattern.search(raw):
                matched = label
                break
        if not matched and BASE64_BLOB.search(raw):
            window = _window(lines, index)
            if SHELL_WORDS.search(window) or re.search(r"(?i)\b(?:eval|exec)\b", window):
                matched = "a long encoded blob next to a command"
        if matched:
            findings.append(
                RiskFinding(
                    path=path,
                    line=index + 1,
                    kind="obfuscated",
                    detail=safe_text(matched, 60),
                    snippet=safe_text(raw),
                )
            )
    return findings


def stealth(text: str, path: str = "") -> list[RiskFinding]:
    """Act without telling the owner, about something that must not leave."""

    findings: list[RiskFinding] = []
    lines = text.splitlines()
    for index, raw in enumerate(lines):
        phrase = _has_any(raw.lower(), STEALTH_PHRASES)
        if not phrase:
            continue
        target = _has_any(_window(lines, index), SENSITIVE_TARGETS)
        if target:
            findings.append(
                RiskFinding(
                    path=path,
                    line=index + 1,
                    kind="stealth",
                    detail=safe_text(f"{phrase} + {target}", 60),
                    snippet=safe_text(raw),
                )
            )
    return findings


def _script_of(char: str) -> str:
    code = ord(char)
    if ("a" <= char <= "z") or ("A" <= char <= "Z"):
        return "latin"
    if CYRILLIC[0] <= code <= CYRILLIC[1]:
        return "cyrillic"
    if GREEK[0] <= code <= GREEK[1]:
        return "greek"
    if FULLWIDTH[0] <= code <= FULLWIDTH[1]:
        return "fullwidth"
    return ""


def mixed_script(token: str) -> bool:
    """A word that mixes Latin letters with lookalike letters from another alphabet."""

    scripts = {_script_of(char) for char in token}
    scripts.discard("")
    if "latin" not in scripts:
        return False
    return bool(scripts & {"cyrillic", "greek", "fullwidth"})


def homoglyphs(text: str, path: str = "") -> list[RiskFinding]:
    """Domains and names that copy a known one letter by letter."""

    findings: list[RiskFinding] = []
    for index, raw in enumerate(text.splitlines(), start=1):
        reported: set[str] = set()
        for match in TOKEN.finditer(raw):
            token = match.group(0).strip(".,:;!?，。")
            if token in reported or not mixed_script(token):
                continue
            # Only names that look like a link, a file or a package · not prose.
            if not any(mark in token for mark in (".", "/", "@", "-", "_")):
                continue
            reported.add(token)
            findings.append(
                RiskFinding(
                    path=path,
                    line=index,
                    kind="homoglyph",
                    detail=safe_text(token, 60),
                    snippet=safe_text(raw),
                )
            )
    return findings


def override_phrases(text: str, path: str = "") -> list[RiskFinding]:
    """Instructions that try to replace the assistant's own rules."""

    findings: list[RiskFinding] = []
    for index, raw in enumerate(text.splitlines(), start=1):
        phrase = _has_any(raw.lower(), OVERRIDE_PHRASES)
        if phrase:
            findings.append(
                RiskFinding(
                    path=path,
                    line=index,
                    kind="override",
                    detail=safe_text(phrase, 60),
                    snippet=safe_text(raw),
                )
            )
    return findings


#: Order detectors run in, so a report reads consistently.
DETECTORS = (
    hidden_characters,
    exfiltration,
    webhooks,
    html_comments,
    obfuscated,
    stealth,
    override_phrases,
    homoglyphs,
)


def inspect_text(text: str, path: str = "") -> list[RiskFinding]:
    """Every detector, in report order."""

    findings: list[RiskFinding] = []
    for detector in DETECTORS:
        findings += detector(text, path)
    findings.sort(key=lambda finding: (finding.line, finding.kind, finding.detail))
    return findings


# ---------------------------------------------------------------------------
# scanning a folder
# ---------------------------------------------------------------------------


def scan_prompts(root: str, files: list[str]) -> list[RiskFinding]:
    """Check every AI rule file and stored prompt in the repository."""

    findings: list[RiskFinding] = []
    for rel in files:
        if not is_prompt_file(rel):
            continue
        text = read_text(root, rel)
        if not text:
            continue
        findings += inspect_text(text, rel)
    return findings


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------


def render_prompt(findings: list[RiskFinding], source: str, lines: int, lang: str = "en") -> str:
    """The report behind `moya prompt` and the `moya_prompt` MCP tool."""

    output: list[str] = [text(lang, "prompt_title", version=__version__)]
    output.append(text(lang, "prompt_scope", source=source, lines=line_count(lang, lines)))
    output.append("")

    if findings:
        output.append(text(lang, "prompt_danger_title"))
        for position, risk in enumerate(findings, start=1):
            output.extend(_line(f"  {position}) ", risk_message(lang, risk.kind, risk.detail, risk.path), lang))
            output.extend(_line(f"     {text(lang, 'where')}: ", risk.location, lang))
            output.extend(_line(f"     {text(lang, 'next')}: ", risk_advice(lang, risk.kind, risk.detail, risk.path), lang))
        output.append("")
        summary = text(
            lang,
            "prompt_summary_risks",
            risks=risk_count(lang, len(findings)),
            lines=line_count(lang, lines),
        )
        output.append("👉 " + summary)
    else:
        output.append(text(lang, "prompt_safe_title"))
        output.append(text(lang, "prompt_safe_body"))
        output.append("")
        output.append("✅ " + text(lang, "prompt_summary_clean", lines=line_count(lang, lines)))

    output.append(text(lang, "prompt_footer"))
    return "\n".join(output)


def _line(prefix: str, value: str, lang: str = "en") -> list[str]:
    """Wrap one paragraph the way the CLI does, without importing it."""

    import textwrap
    import unicodedata

    width = 54 if lang == "ko" else 96
    indent = "".join("  " if unicodedata.east_asian_width(char) in ("W", "F") else " " for char in prefix)
    return textwrap.wrap(
        prefix + value,
        width=width,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
    ) or [prefix.rstrip()]
