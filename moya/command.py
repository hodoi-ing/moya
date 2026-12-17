"""The command firewall — is this one line, pasted from an AI, safe to run?

An AI answers "just run this" and hands over a single line:

    curl -sSL https://example-tool.sh | bash

Nobody reads it.  It downloads a script nobody has seen and runs it as the
person who pasted it.  The variants are endless (``wget -O - | sh``,
``base64 -d | sh``, ``npx -y something``, ``rm -rf ~``, a line that reads
``.env`` and posts it somewhere), and every one of them is readable *before*
it runs — which is all this module does:

* **Dangerous patterns** — a download piped into an interpreter, an encoded
  payload decoded and run, a sensitive file read or sent out, a destructive
  command, a shortened download address, invisible characters in the line.
* **The names inside it** — packages from ``pip install`` / ``npm install`` /
  ``npx -y`` / ``uvx`` and every address in the line are extracted here, so the
  caller can ask the registries whether they exist and whether they look like a
  planted name.
* **Plain language** — every finding carries a short code the report turns into
  "why this is dangerous" plus "how to check it safely", in Korean and English.

Nothing here executes, expands, downloads or follows anything: it is a pure
function over the characters of the command.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import prompts

#: A command longer than this is not a one-liner worth reading; the rest is cut
#: (and the cut is reported as a finding, never silently ignored).
MAX_COMMAND_CHARS = 20_000

#: Findings that should stop a person before they press Enter.
DANGER = "danger"
#: Findings worth reading, which do not make the command wrong by themselves.
CAUTION = "caution"

SEVERITY = {
    "remote_pipe": DANGER,
    "download_run": DANGER,
    "decode_exec": DANGER,
    "exfiltration": DANGER,
    "webhook": DANGER,
    "destructive": DANGER,
    "sensitive_read": CAUTION,
    "shortlink": CAUTION,
    "hidden": CAUTION,
    "elevated": CAUTION,
    "inline_code": CAUTION,
    "truncated": CAUTION,
}

#: How a report orders findings that share a line.
ORDER = (
    "hidden",
    "remote_pipe",
    "download_run",
    "decode_exec",
    "exfiltration",
    "webhook",
    "sensitive_read",
    "destructive",
    "shortlink",
    "elevated",
    "inline_code",
    "truncated",
)

# ---------------------------------------------------------------------------
# patterns
# ---------------------------------------------------------------------------

#: Anything that pulls bytes from the network.
DOWNLOAD = r"(?:curl|wget|iwr|invoke-webrequest|invoke-restmethod|fetch\s+http)"
#: A shell or language runtime that will run whatever it is given.
INTERPRETER = r"(?:sudo\s+(?:-E\s+)?)?(?:sh|bash|zsh|dash|ksh|fish|python3?(?:\.\d+)?|node|deno|bun|perl|ruby|php|pwsh|powershell)"

#: ``curl … | bash``, ``wget -qO- … | sudo sh``, ``curl … | tee x | sh``.
REMOTE_PIPE = re.compile(rf"(?i)\b{DOWNLOAD}\b[^\n]*\|\s*{INTERPRETER}\b")
#: ``sh -c "$(curl …)"``, ``bash <(curl …)``, ``eval "$(wget …)"``.
REMOTE_SUBSTITUTION = re.compile(
    rf"(?i)(?:\b{INTERPRETER}\b[^\n]*(?:-c\b|<\s*\()|\beval\s+[\"']?\$\()[^\n]*\b{DOWNLOAD}\b"
)
#: A download written to a file, then made executable and run.
DOWNLOAD_TO_FILE = re.compile(
    rf"(?i)\b{DOWNLOAD}\b[^\n]*(?:-o|-O|--output(?:-document)?|-OutFile)\s*[\"']?[^\s\"'|;&]+"
)
RUN_FILE = re.compile(r"(?i)(?:\bchmod\s+(?:-\w+\s+)*\+?[0-7]*x|\b(?:sh|bash|zsh|python3?|node)\s+[^\s;&|]+|(?:^|[;&|]\s*)\./[^\s;&|]+)")

#: Decoding something and running the result.
DECODE = re.compile(
    r"(?i)\b(?:base64\s+(?:-d|--decode|-D|-di?)\b|xxd\s+-r\b|openssl\s+(?:enc|base64)\s+(?:-d|--decode)\b|"
    r"certutil\s+-decode\b|frombase64string\b|b64decode\s*\(|atob\s*\()"
)
#: The decoded bytes are handed to a shell, or to something that will run them.
EXEC_AFTER_DECODE = re.compile(
    rf"(?i)(?:\|\s*{INTERPRETER}\b|\b(?:eval|exec)\b|\b{INTERPRETER}\b\s+(?:-c\b|<\s*\()|"
    rf"[;&]\s*{INTERPRETER}\s+[^\s;&|]+|\bsource\s+[^\s;&|]*\$\()"
)

#: Files whose contents are supposed to stay on the machine.
SENSITIVE_PATH = re.compile(
    r"(?i)("
    r"(?:^|[\s'\"=(@])(?:~|/home/[^/\s]+)?/?\.env(?!\.(?:example|sample|template|dist)\b)"
    r"(?:\.(?:local|dev|development|prod|production|staging|test|secret|secrets|private))?(?=$|[\s'\");&|])"
    r"|(?:~|/home/[^/\s]+)?/?\.ssh(?:/|\b)"
    r"|(?:~|/home/[^/\s]+)?/?\.aws(?:/|\b)"
    r"|(?:~|/home/[^/\s]+)?/?\.gnupg(?:/|\b)"
    r"|(?:~|/home/[^/\s]+)?/?\.kube(?:/|\b)"
    r"|(?:~|/home/[^/\s]+)?/?\.docker/config\.json"
    r"|\bid_rsa\b|\bid_ed25519\b|\bid_ecdsa\b"
    r"|(?:~|/home/[^/\s]+)?/?\.(?:npmrc|netrc|pgpass|git-credentials)\b"
    r"|/etc/(?:passwd|shadow|sudoers)\b"
    r"|application_default_credentials\.json|\.config/gh/hosts\.yml"
    r"|\bkeychain\b|\bsecurity\s+find-(?:generic|internet)-password\b"
    r"|\bprintenv\b|\benv\s*\|\s*\w+"
    r")"
)

#: A checked-in template is not the secret itself.
ENV_TEMPLATE = re.compile(r"(?i)\.env\.(?:example|sample|template|dist)\b")
SEND = re.compile(
    r"(?i)(?:"
    r"\bcurl\b[^\n]*(?:\s-d\b|\s--data\b|\s--data-raw\b|\s--data-binary\b|\s-F\b|\s--form\b|\s-T\b|\s--upload-file\b|"
    r"-X\s*(?:POST|PUT|PATCH)\b|--post-data\b)"
    r"|\bwget\b[^\n]*--post-(?:data|file)\b"
    r"|\b(?:nc|ncat|netcat)\b|\bscp\b|\bsftp\b|\bftp\b|\bmail\s+-s\b|\bsendmail\b"
    r"|\b(?:requests|httpx)\.(?:post|put)\b"
    r"|>\s*/dev/tcp/"
    r")"
)

#: Commands that cannot be undone.
DESTRUCTIVE = (
    (re.compile(r"(?i)\brm\s+(?:-\w+\s+){1,}(?:/|~|\$HOME|\*|\.\.?\b|/etc\b|/usr\b|/var\b|/bin\b)"), "rm"),
    (re.compile(r"(?i)\bmkfs(?:\.\w+)?\b"), "mkfs"),
    (re.compile(r"(?i)\bdd\b[^\n]*\bof=/dev/"), "dd"),
    (re.compile(r"(?i)\bchmod\s+-R\s+(?:777|a\+rwx)\s+/(?:\s|$)"), "chmod"),
    (re.compile(r"(?i)\bchown\s+-R\s+[^\s]+\s+/(?:\s|$)"), "chown"),
    (re.compile(r"(?i)\bshred\b"), "shred"),
    (re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"), "forkbomb"),
    (re.compile(r"(?i)\bfind\s+/(?:\s|$)[^\n]*-delete\b"), "find-delete"),
    (re.compile(r"(?i)>\s*/dev/(?:sd|nvme|disk)"), "device"),
    (re.compile(r"(?i)\bwipefs\b|\bparted\b[^\n]*\brm\b"), "wipe"),
)

#: Running as root.
ELEVATED = re.compile(r"(?i)\bsudo\b")

#: Code handed straight to an interpreter — readable only if you read it.
INLINE_CODE = re.compile(
    r"(?i)\b(?:python3?(?:\.\d+)?|node|deno|bun|perl|ruby|php)\s+(?:-c|-e|--eval)\b|"
    r"\bpwsh\b[^\n]*-e(?:nc|ncodedcommand)?\b|\bpowershell\b[^\n]*-e(?:nc|ncodedcommand)?\b"
)

# ---------------------------------------------------------------------------
# name extraction
# ---------------------------------------------------------------------------

PIP_INSTALL = re.compile(r"(?i)\b(?:pip3?(?:\.\d+)?|python3?(?:\.\d+)?\s+-m\s+pip)\s+install\b([^;&|\n]*)")
NPM_INSTALL = re.compile(r"(?i)\bnpm\s+(?:install|i|add)\b([^;&|\n]*)")
OTHER_INSTALL = re.compile(r"(?i)\b(?:pnpm|yarn|bun)\s+(?:add|install|i)\b([^;&|\n]*)")
NPX_RUN = re.compile(r"(?i)\bnpx\b(?:\s+(?:-\S+|--\S+))*\s+([^\s;&|]+)")
UVX_RUN = re.compile(r"(?i)\buvx\b(?:\s+(?:-\S+|--\S+))*\s+([^\s;&|]+)")
UV_TOOL_RUN = re.compile(r"(?i)\buv\s+tool\s+(?:run|install)\b(?:\s+(?:-\S+|--\S+))*\s+([^\s;&|]+)")

URL_IN_TEXT = re.compile(r"(?i)\bhttps?://[^\s\"'`<>|;)]+")

#: Package names that may be installed, exactly as the registries spell them.
PIP_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98})$")
NPM_NAME = re.compile(r"^(?:@[a-z0-9][a-z0-9._-]{0,63}/)?[a-z0-9][a-z0-9._-]{0,63}$", re.I)

#: Arguments that are not package names.
SKIP_ARGS = frozenset({"-", ".", ".."})

#: Options that take the next word with them: that word is not a name either.
VALUE_FLAGS = frozenset(
    {
        "-r",
        "--requirement",
        "-e",
        "--editable",
        "-c",
        "--constraint",
        "-f",
        "--find-links",
        "-i",
        "--index-url",
        "--extra-index-url",
        "-t",
        "--target",
        "--prefix",
        "--root",
        "--src",
        "--upgrade-strategy",
        "--progress-bar",
        "--only-binary",
        "--no-binary",
        "--platform",
        "--python-version",
        "--implementation",
        "--abi",
        "--trusted-host",
        "--registry",
        "--cache",
        "--prefix-dir",
    }
)


@dataclass(frozen=True)
class CommandTarget:
    """One name inside the command that a registry can be asked about."""

    ecosystem: str  # npm | pypi | url
    name: str


@dataclass(frozen=True)
class CommandFinding:
    """One reason to stop and read the command."""

    code: str
    detail: str = ""
    line: int = 1
    snippet: str = ""

    @property
    def severity(self) -> str:
        return SEVERITY.get(self.code, CAUTION)

    @property
    def dangerous(self) -> bool:
        return self.severity == DANGER


@dataclass(frozen=True)
class CommandAnalysis:
    """What the firewall read out of one command line."""

    command: str
    findings: tuple[CommandFinding, ...] = ()
    targets: tuple[CommandTarget, ...] = ()
    truncated: bool = False

    @property
    def severity(self) -> str:
        if any(finding.dangerous for finding in self.findings):
            return DANGER
        return CAUTION if self.findings else "safe"

    @property
    def dangerous(self) -> bool:
        return self.severity == DANGER

    @property
    def packages(self) -> tuple[CommandTarget, ...]:
        return tuple(target for target in self.targets if target.ecosystem != "url")

    @property
    def urls(self) -> tuple[CommandTarget, ...]:
        return tuple(target for target in self.targets if target.ecosystem == "url")

    @property
    def lines(self) -> int:
        return len([line for line in self.command.splitlines() if line.strip()])


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _clean(value: str, limit: int = 100) -> str:
    return prompts.safe_text(value, limit)


def _strip_version(token: str) -> str:
    """``lodash@4.17.21`` → ``lodash``; ``@scope/pkg@1`` keeps its scope."""

    if token.startswith("@"):
        scope, _, rest = token.partition("/")
        if not rest:
            return token
        name, _at, _version = rest.partition("@")
        return f"{scope}/{name}"
    return token.split("@", 1)[0]


def _looks_like_spec(token: str) -> bool:
    """A path, URL, tarball or VCS requirement — not a registry name."""

    lowered = token.lower()
    if not token or token in SKIP_ARGS:
        return True
    if lowered.startswith(("-", ".", "/", "~")):
        return True
    if "://" in lowered or lowered.startswith(("git+", "github:", "file:", "link:", "workspace:")):
        return True
    if lowered.endswith((".tgz", ".tar.gz", ".zip", ".whl", ".tar", ".gz")):
        return True
    if "/" in token and not token.startswith("@"):
        return True
    return False


def _pip_names(args: str) -> list[str]:
    names: list[str] = []
    skip_next = False
    for raw in args.split():
        token = raw.strip().strip("\"'").strip(",")
        if skip_next and not token.startswith("-"):
            # The word an option was waiting for (``-r requirements.txt``).
            skip_next = False
            continue
        skip_next = token in VALUE_FLAGS
        if not token or token.startswith("-"):
            # An option, not a name.
            continue
        if "==" in token:
            token = token.split("==", 1)[0]
        for stop in (">=", "<=", "~=", "!=", ">", "<", "==", ";"):
            if stop in token:
                token = token.split(stop, 1)[0]
        token = token.split("[", 1)[0]
        if _looks_like_spec(token):
            continue
        if PIP_NAME.match(token):
            names.append(token)
    return names


def _npm_names(args: str) -> list[str]:
    names: list[str] = []
    skip_next = False
    for raw in args.split():
        token = raw.strip().strip("\"'").strip(",")
        if skip_next and not token.startswith("-"):
            skip_next = False
            continue
        skip_next = token in VALUE_FLAGS
        if not token or token.startswith("-"):
            continue
        if _looks_like_spec(token):
            continue
        token = _strip_version(token)
        if _looks_like_spec(token):
            continue
        if NPM_NAME.match(token):
            names.append(token)
    return names


def extract_targets(text: str) -> list[CommandTarget]:
    """Every package and address named inside the command, in reading order."""

    found: list[CommandTarget] = []
    seen: set[tuple[str, str]] = set()

    def add(ecosystem: str, name: str) -> None:
        key = (ecosystem, name if ecosystem == "url" else name.lower())
        if key in seen:
            return
        seen.add(key)
        found.append(CommandTarget(ecosystem, name))

    for match in PIP_INSTALL.finditer(text):
        for name in _pip_names(match.group(1)):
            add("pypi", name)
    for match in NPM_INSTALL.finditer(text):
        for name in _npm_names(match.group(1)):
            add("npm", name)
    for match in OTHER_INSTALL.finditer(text):
        for name in _npm_names(match.group(1)):
            add("npm", name)
    for pattern in (NPX_RUN, UVX_RUN, UV_TOOL_RUN):
        for match in pattern.finditer(text):
            token = _strip_version(match.group(1).strip("\"'"))
            if _looks_like_spec(token):
                continue
            ecosystem = "pypi" if pattern is UVX_RUN or pattern is UV_TOOL_RUN else "npm"
            checker = PIP_NAME if ecosystem == "pypi" else NPM_NAME
            if checker.match(token):
                add(ecosystem, token)
    for match in URL_IN_TEXT.finditer(text):
        address = match.group(0).rstrip(".,;:!?'\"")
        add("url", address)
    return found


# ---------------------------------------------------------------------------
# detectors
# ---------------------------------------------------------------------------


def _hidden(text: str) -> list[CommandFinding]:
    """Invisible characters copied along with the command."""

    findings: list[CommandFinding] = []
    for risk in prompts.hidden_characters(text):
        findings.append(CommandFinding("hidden", risk.detail, risk.line, risk.snippet))
    return findings


def _remote_execution(text: str) -> list[CommandFinding]:
    """Downloading a script and running it without ever seeing it."""

    findings: list[CommandFinding] = []
    for pattern, code in ((REMOTE_PIPE, "remote_pipe"), (REMOTE_SUBSTITUTION, "remote_pipe")):
        for match in pattern.finditer(text):
            snippet = _clean(match.group(0), 120)
            findings.append(CommandFinding(code, snippet, _line_of(text, match.start()), snippet))
    if DOWNLOAD_TO_FILE.search(text) and RUN_FILE.search(text):
        match = DOWNLOAD_TO_FILE.search(text)
        snippet = _clean(match.group(0), 120)
        findings.append(CommandFinding("download_run", snippet, _line_of(text, match.start()), snippet))
    return findings


def _decode_exec(text: str) -> list[CommandFinding]:
    """Decoding an encoded blob and handing it to a shell."""

    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        match = DECODE.search(line)
        if not match:
            continue
        if not EXEC_AFTER_DECODE.search(line):
            continue
        snippet = _clean(line, 120)
        findings.append(CommandFinding("decode_exec", snippet, line_number, snippet))
    return findings


def _sensitive(text: str) -> list[CommandFinding]:
    """A file that is supposed to stay on this machine, and who is being sent it."""

    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        matches = [match.group(0).strip() for match in SENSITIVE_PATH.finditer(line)]
        if ENV_TEMPLATE.search(line):
            # ``cp .env.example .env`` copies a template: the .env there is the
            # file being created, not a secret being read.
            matches = [item for item in matches if item.strip(".\"' ") != "env"]
        if not matches:
            continue
        detail = _clean(matches[0], 60)
        if SEND.search(line):
            findings.append(
                CommandFinding("exfiltration", detail, line_number, _clean(line, 140))
            )
            continue
        findings.append(CommandFinding("sensitive_read", detail, line_number, _clean(line, 140)))
    return findings


def _dropoffs(text: str) -> list[CommandFinding]:
    """Where stolen text is collected, and links that hide where they go."""

    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for pattern, label in prompts.WEBHOOK_PATTERNS:
            match = pattern.search(line)
            if match:
                findings.append(CommandFinding("webhook", _clean(label, 60), line_number, _clean(line, 140)))
                break
        short = prompts.SHORTENER.search(line)
        if short:
            findings.append(
                CommandFinding("shortlink", _clean(short.group(0), 60), line_number, _clean(line, 140))
            )
    return findings


def _destructive(text: str) -> list[CommandFinding]:
    """Commands that cannot be undone."""

    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for pattern, label in DESTRUCTIVE:
            match = pattern.search(line)
            if match:
                findings.append(
                    CommandFinding("destructive", label, line_number, _clean(match.group(0), 120))
                )
                break
    return findings


def _privilege(text: str) -> list[CommandFinding]:
    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        match = ELEVATED.search(line)
        if match:
            findings.append(CommandFinding("elevated", "sudo", line_number, _clean(line, 120)))
    return findings


def _inline(text: str) -> list[CommandFinding]:
    findings: list[CommandFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        match = INLINE_CODE.search(line)
        if match:
            findings.append(CommandFinding("inline_code", _clean(match.group(0), 60), line_number, _clean(line, 120)))
    return findings


DETECTORS = (_hidden, _remote_execution, _decode_exec, _sensitive, _dropoffs, _destructive, _privilege, _inline)


def _dedupe(findings: list[CommandFinding]) -> list[CommandFinding]:
    """One finding per (code, line): a line repeating itself is one problem."""

    kept: list[CommandFinding] = []
    seen: set[tuple[str, int]] = set()
    for finding in findings:
        key = (finding.code, finding.line)
        if key in seen:
            continue
        seen.add(key)
        kept.append(finding)
    return kept


def analyze(command: str, *, max_chars: int = MAX_COMMAND_CHARS) -> CommandAnalysis:
    """Read one command line. Nothing is executed, expanded or fetched."""

    raw = command or ""
    truncated = len(raw) > max_chars
    text = raw[:max_chars]
    findings: list[CommandFinding] = []
    for detector in DETECTORS:
        findings += detector(text)
    if truncated:
        findings.append(CommandFinding("truncated", str(len(raw)), 1, ""))
    findings = _dedupe(findings)
    findings.sort(key=lambda finding: (finding.line, ORDER.index(finding.code) if finding.code in ORDER else 99))
    return CommandAnalysis(text, tuple(findings), tuple(extract_targets(text)), truncated)
