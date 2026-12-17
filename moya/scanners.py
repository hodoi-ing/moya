"""Scanners — find every name worth checking, and where it came from.

Each scanner is a pure function over the files of a repository.  They return
:class:`Target` objects (what to look up, and the file/line that mentions it);
the network work happens later, once per unique name.
"""

from __future__ import annotations

import ast
import json
import os
import re
import stat
import sys
import tomllib
import urllib.parse
from dataclasses import dataclass

MAX_FILE_BYTES = 1_500_000

# Directories that never contain first-party source worth checking.
EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".idea",
        ".vscode",
        ".venv",
        ".tox",
        ".nox",
        ".eggs",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "node_modules",
        "bower_components",
        "site-packages",
        "venv",
        "env",
        "build",
        "dist",
        ".next",
        ".nuxt",
        ".output",
        "vendor",
        "target",
    }
)

# Common "the import name is not the package name" cases.  moya maps these to
# the real distribution so a perfectly fine `import yaml` is not reported.
IMPORT_ALIASES = {
    "yaml": "pyyaml",
    "cv2": "opencv-python",
    "pil": "pillow",
    "bs4": "beautifulsoup4",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "dotenv": "python-dotenv",
    "jwt": "pyjwt",
    "dateutil": "python-dateutil",
    "pkg_resources": "setuptools",
    "crypto": "pycryptodome",
    "openssl": "pyopenssl",
    "magic": "python-magic",
    "serial": "pyserial",
    "usb": "pyusb",
    "git": "gitpython",
    "attr": "attrs",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "fitz": "pymupdf",
    "psycopg2": "psycopg2-binary",
    "mysqldb": "mysqlclient",
    "win32api": "pywin32",
    "win32com": "pywin32",
    "speech_recognition": "speechrecognition",
    "socketio": "python-socketio",
    "slugify": "python-slugify",
    "telegram": "python-telegram-bot",
    "multipart": "python-multipart",
    "zmq": "pyzmq",
    "tables": "tables",
    "lxml": "lxml",
}

NODE_BUILTINS = frozenset(
    {
        "assert",
        "async_hooks",
        "buffer",
        "child_process",
        "cluster",
        "console",
        "constants",
        "crypto",
        "dgram",
        "diagnostics_channel",
        "dns",
        "domain",
        "events",
        "fs",
        "http",
        "http2",
        "https",
        "inspector",
        "module",
        "net",
        "os",
        "path",
        "perf_hooks",
        "process",
        "punycode",
        "querystring",
        "readline",
        "repl",
        "stream",
        "string_decoder",
        "sys",
        "test",
        "timers",
        "tls",
        "trace_events",
        "tty",
        "url",
        "util",
        "v8",
        "vm",
        "wasi",
        "worker_threads",
        "zlib",
    }
)


@dataclass(frozen=True)
class Target:
    """One name to verify, plus the place that mentions it."""

    ecosystem: str  # npm | pypi | github | url | docker | cdn
    name: str  # package name, owner/repo, image name, or link
    path: str  # repository-relative file
    line: int  # 1-based line number, 0 when unknown
    kind: str  # manifest | import | doc | workflow | url | dockerfile | compose | cdn-*
    origin: str = ""  # original spelling when it differs from `name`
    tag: str = ""  # image tag for ecosystem == "docker"

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


# ---------------------------------------------------------------------------
# walking
# ---------------------------------------------------------------------------


def _matches_exclude(rel_path: str, patterns: tuple[str, ...]) -> bool:
    from fnmatch import fnmatch

    candidate = rel_path.replace(os.sep, "/")
    stripped = candidate.rstrip("/")
    for pattern in patterns:
        pat = pattern.replace(os.sep, "/").strip()
        if not pat:
            continue
        pat = pat.rstrip("/")
        if stripped == pat:
            return True
        if stripped.startswith(pat + "/"):
            return True
        if fnmatch(candidate, pat) or fnmatch(stripped, pat):
            return True
    return False


def iter_files(root: str, excludes: tuple[str, ...] = ()) -> list[str]:
    """All checkable files under ``root``, relative and sorted."""

    root = os.path.abspath(root)
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        keep = []
        for name in sorted(dirnames):
            if name in EXCLUDED_DIRS:
                continue
            rel_sub = f"{rel_dir}/{name}" if rel_dir else name
            if _matches_exclude(rel_sub, excludes):
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if _matches_exclude(rel, excludes):
                continue
            found.append(rel)
    return found


def read_text(root: str, rel_path: str) -> str:
    """Read one file inside ``root``.

    Safety rules, because the repository being scanned is not trusted:

    * a path that resolves outside ``root`` is not read at all, so a symlink
      to ``/etc/passwd`` (or ``../../.ssh/id_rsa``) in a scanned repository
      stays unread;
    * only regular files are read, so a named pipe or a device node cannot
      make moya hang;
    * nothing larger than :data:`MAX_FILE_BYTES` is read.
    """

    full = os.path.join(root, rel_path)
    try:
        real_root = os.path.realpath(root)
        real_file = os.path.realpath(full)
        if real_file != real_root and not real_file.startswith(real_root + os.sep):
            return ""
        info = os.stat(real_file)
    except (OSError, ValueError):
        return ""
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
        return ""
    try:
        with open(real_file, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read(MAX_FILE_BYTES)
    except OSError:
        return ""


def _line_of(text: str, needle: str, start: int = 0) -> int:
    index = text.find(needle, start)
    if index < 0:
        return 0
    return text.count("\n", 0, index) + 1


# ---------------------------------------------------------------------------
# ecosystem 1: dependency manifests
# ---------------------------------------------------------------------------


def _is_registry_version(spec: str) -> bool:
    """False for specs that point somewhere other than the public registry."""

    value = spec.strip()
    if not value:
        return False
    if "://" in value:
        return False
    lowered = value.lower()
    for prefix in (
        "file:",
        "link:",
        "portal:",
        "workspace:",
        "patch:",
        "git:",
        "git+",
        "github:",
        "gitlab:",
        "bitbucket:",
        "npm:",
        "ssh:",
        "http:",
        "https:",
        "jsr:",
    ):
        if lowered.startswith(prefix):
            return False
    if re.match(r"^[\w.-]+/[\w.-]+", value):  # "user/repo" GitHub shorthand
        return False
    if value.startswith((".", "/", "~/")):
        return False
    return True


def _npm_deps_from_package_json(text: str, rel_path: str) -> list[Target]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []

    targets: list[Target] = []
    sections = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
    for section in sections:
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        section_start = text.find(f'"{section}"')
        for name, spec in deps.items():
            if not isinstance(name, str) or not isinstance(spec, str):
                continue
            if not _is_registry_version(spec):
                continue
            line = _line_of(text, f'"{name}"', max(section_start, 0))
            targets.append(Target("npm", name, rel_path, line, "manifest"))
    return targets


REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def parse_requirement_line(line: str) -> str | None:
    """Pull the distribution name out of one requirements.txt style line."""

    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    raw = re.split(r"\s+#", raw, maxsplit=1)[0].strip()
    if not raw:
        return None
    if raw.startswith("-"):
        # -r other.txt, -e ., --index-url ... : not a package name
        return None
    if "://" in raw or raw.startswith(("git+", "hg+", "svn+", "bzr+")):
        return None
    if " @ " in raw:
        return REQUIREMENT_NAME.match(raw.split(" @ ", 1)[0]).group(1) if REQUIREMENT_NAME.match(raw.split(" @ ", 1)[0]) else None
    match = REQUIREMENT_NAME.match(raw)
    if not match:
        return None
    name = match.group(1)
    if name.lower() in {"python"}:
        return None
    return name


def _pypi_targets_from_requirements(text: str, rel_path: str) -> list[Target]:
    targets: list[Target] = []
    for number, line in enumerate(text.splitlines(), start=1):
        name = parse_requirement_line(line)
        if name:
            targets.append(Target("pypi", name, rel_path, number, "manifest"))
    return targets


def _pypi_targets_from_pyproject(text: str, rel_path: str) -> list[Target]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []

    found: list[tuple[str, str]] = []  # (name, original spec or "")
    project = data.get("project")
    if isinstance(project, dict):
        for spec in project.get("dependencies", []) or []:
            if isinstance(spec, str):
                name = parse_requirement_line(spec)
                if name:
                    found.append((name, spec))
        for specs in (project.get("optional-dependencies") or {}).values():
            for spec in specs or []:
                if isinstance(spec, str):
                    name = parse_requirement_line(spec)
                    if name:
                        found.append((name, spec))

    tool = data.get("tool") if isinstance(data.get("tool"), dict) else {}
    for section_name in ("poetry", "pdm"):
        section = tool.get(section_name) if isinstance(tool.get(section_name), dict) else {}
        tables = []
        for key in ("dependencies", "dev-dependencies"):
            if isinstance(section.get(key), dict):
                tables.append(section[key])
        groups = section.get("group")
        if isinstance(groups, dict):
            for group in groups.values():
                if isinstance(group, dict) and isinstance(group.get("dependencies"), dict):
                    tables.append(group["dependencies"])
        for table in tables:
            for name in table:
                if name.lower() == "python":
                    continue
                found.append((str(name), ""))

    targets: list[Target] = []
    seen: set[tuple[str, int]] = set()
    for name, spec in found:
        line = _line_of(text, f'"{spec}"') if spec else 0
        if not line:
            line = _line_of(text, f'"{name}"') or _line_of(text, f"'{name}'")
        key = (name.lower(), line)
        if key in seen:
            continue
        seen.add(key)
        targets.append(Target("pypi", name, rel_path, line, "manifest"))
    return targets


def scan_manifests(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        base = os.path.basename(rel)
        if base == "package.json":
            targets += _npm_deps_from_package_json(read_text(root, rel), rel)
        elif base == "pyproject.toml":
            targets += _pypi_targets_from_pyproject(read_text(root, rel), rel)
        elif base.startswith("requirements") and base.endswith((".txt", ".in")):
            targets += _pypi_targets_from_requirements(read_text(root, rel), rel)
    return targets


# ---------------------------------------------------------------------------
# ecosystem 2: imports in source code
# ---------------------------------------------------------------------------


def first_party_names(root: str, files: list[str]) -> set[str]:
    """Module names that live in this repository (so imports of them are fine)."""

    names: set[str] = set()
    for rel in files:
        parts = rel.split("/")
        stem, ext = os.path.splitext(parts[-1])
        if len(parts) == 1 and ext in (".py", ".pyi", ".so", ".pyd"):
            names.add(stem)
        if parts[-1] in ("__init__.py", "__init__.pyi") and len(parts) > 1:
            names.add(parts[-2])
        if parts[0] == "src" and len(parts) > 2 and parts[-1] in ("__init__.py",):
            names.add(parts[1])
        if parts[0] == "src" and len(parts) == 2 and ext == ".py":
            names.add(stem)
    return names


def python_import_names(source: str) -> list[tuple[str, int]]:
    """Top-level modules imported by a Python file, with line numbers."""

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import: same repository
                continue
            module = node.module or ""
            if not module:
                continue
            found.append((module.split(".")[0], node.lineno))
    return found


def is_standard_library(name: str) -> bool:
    return name in sys.stdlib_module_names or name == "__future__"


def modules_by_folder(files: list[str]) -> dict[str, set[str]]:
    """Module names importable from each folder (sibling files and sub-packages)."""

    by_folder: dict[str, set[str]] = {}
    for rel in files:
        parts = rel.split("/")
        folder = "/".join(parts[:-1])
        stem, extension = os.path.splitext(parts[-1])
        if extension in (".py", ".pyi"):
            by_folder.setdefault(folder, set()).add(stem)
            if stem == "__init__" and len(parts) > 1:
                parent = "/".join(parts[:-2])
                by_folder.setdefault(parent, set()).add(parts[-2])
    return by_folder


def python_import_targets(root: str, files: list[str], local: set[str]) -> list[Target]:
    targets: list[Target] = []
    by_folder = modules_by_folder(files)
    for rel in files:
        if not rel.endswith((".py", ".pyi")):
            continue
        folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
        scoped = local | by_folder.get(folder, set())
        for module, line in python_import_names(read_text(root, rel)):
            if is_standard_library(module) or module in scoped or module.startswith("_"):
                continue
            package = IMPORT_ALIASES.get(module.lower())
            if package:
                targets.append(Target("pypi", package, rel, line, "import", origin=module))
            else:
                targets.append(Target("pypi", module, rel, line, "import"))
    return targets


JS_FROM_IMPORT = re.compile(r"""\bfrom\s*['"]([^'"\n]+)['"]""")
JS_SIDE_EFFECT_IMPORT = re.compile(r"""(?:^|[;\n{}(])\s*import\s*['"]([^'"\n]+)['"]""")
JS_REQUIRE = re.compile(r"""\brequire\s*\(\s*['"]([^'"\n]+)['"]\s*\)""")
JS_DYNAMIC_IMPORT = re.compile(r"""\bimport\s*\(\s*['"]([^'"\n]+)['"]\s*\)""")


JS_PACKAGE_NAME = re.compile(r"^(?:@[A-Za-z0-9][\w.~-]*/)?[A-Za-z0-9][\w.~-]*$")


def js_package_name(specifier: str) -> str | None:
    """Package name behind a JS import specifier, or None if it is not one."""

    spec = specifier.strip()
    if not spec:
        return None
    if spec.startswith((".", "/", "#", "~/", "@/", "~", "file:", "data:", "node:")):
        return None
    if "://" in spec:
        return None
    if spec.startswith("@"):
        parts = spec.split("/")
        if len(parts) < 2 or not parts[1]:
            return None
        candidate = f"{parts[0]}/{parts[1]}"
        return candidate if JS_PACKAGE_NAME.match(candidate) else None
    name = spec.split("/")[0]
    if name in NODE_BUILTINS:
        return None
    if not JS_PACKAGE_NAME.match(name):
        return None
    return name


def js_import_targets(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    extensions = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte")
    for rel in files:
        if not rel.endswith(extensions):
            continue
        text = read_text(root, rel)
        if not text:
            continue
        seen: set[tuple[str, int]] = set()
        for pattern in (JS_FROM_IMPORT, JS_REQUIRE, JS_DYNAMIC_IMPORT, JS_SIDE_EFFECT_IMPORT):
            for match in pattern.finditer(text):
                package = js_package_name(match.group(1))
                if not package:
                    continue
                line = text.count("\n", 0, match.start()) + 1
                key = (package, line)
                if key in seen:
                    continue
                seen.add(key)
                targets.append(Target("npm", package, rel, line, "import"))
    return targets


# ---------------------------------------------------------------------------
# ecosystem 3: install commands written in documentation
# ---------------------------------------------------------------------------

DOC_PIP = re.compile(r"\bpip3?\s+install\s+([^\n`]+)")
DOC_NPM = re.compile(r"\bnpm\s+(?:install|i|add)\s+([^\n`]+)")
DOC_NPX = re.compile(r"\bnpx\s+((?:--?[\w-]+\s+)*)([^\s`]+)")


def _strip_pip_args(arguments: str) -> list[str]:
    names: list[str] = []
    tokens = arguments.replace("\\\n", " ").split()
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token.startswith("-"):
            if token in ("-r", "--requirement", "-c", "--constraint", "-e", "--editable", "-t", "--target", "-i", "--index-url", "--extra-index-url", "-f", "--find-links"):
                skip_next = True
            continue
        if token in ("&&", "|", ">", ">>", ";", "#"):
            break
        if "://" in token or token.startswith((".", "/", "git+", "~")):
            continue
        name = parse_requirement_line(token)
        if name:
            names.append(name)
    return names


def strip_version(token: str) -> str:
    """`lodash@4.17.21` -> `lodash`, `@scope/pkg@1` -> `@scope/pkg`."""

    if token.startswith("@"):
        parts = token.split("@")
        return "@" + parts[1] if len(parts) >= 3 else token
    return token.split("@")[0]


def _strip_npm_args(arguments: str) -> list[str]:
    names: list[str] = []
    tokens = arguments.replace("\\\n", " ").split()
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token.startswith("-"):
            if token in ("--prefix", "--registry", "-C", "--cache", "--workspace", "-w"):
                skip_next = True
            continue
        if token in ("&&", "|", ">", ">>", "#"):
            break
        name = js_package_name(strip_version(token))
        if name:
            names.append(name)
    return names


def _npx_package(token: str) -> str | None:
    return js_package_name(strip_version(token))


def doc_command_targets(text: str, rel_path: str) -> list[Target]:
    targets: list[Target] = []
    for match in DOC_PIP.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        for name in _strip_pip_args(match.group(1)):
            targets.append(Target("pypi", name, rel_path, line, "doc"))
    for match in DOC_NPM.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        for name in _strip_npm_args(match.group(1)):
            targets.append(Target("npm", name, rel_path, line, "doc"))
    for match in DOC_NPX.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        name = _npx_package(match.group(2))
        if name:
            targets.append(Target("npm", name, rel_path, line, "doc"))
    return targets


def scan_docs(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        if not rel.lower().endswith((".md", ".mdx", ".markdown", ".rst")):
            continue
        targets += doc_command_targets(read_text(root, rel), rel)
    return targets


# ---------------------------------------------------------------------------
# ecosystem 4: GitHub Actions `uses:`
# ---------------------------------------------------------------------------

USES_LINE = re.compile(r"""^\s*(?:-\s*)?uses:\s*['"]?([^'"\s#]+)['"]?""", re.MULTILINE)


def workflow_uses_targets(text: str, rel_path: str) -> list[Target]:
    targets: list[Target] = []
    for match in USES_LINE.finditer(text):
        value = match.group(1).strip()
        if not value or value.startswith(("./", "docker://", ".\\")):
            continue
        if "${{" in value or "{" in value:
            continue
        if "@" not in value:
            continue
        slug = value.split("@", 1)[0]
        parts = [part for part in slug.split("/") if part]
        if len(parts) < 2:
            continue
        name = f"{parts[0]}/{parts[1]}"
        line = text.count("\n", 0, match.start()) + 1
        targets.append(Target("github", name, rel_path, line, "workflow"))
    return targets


def scan_workflows(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        if not rel.startswith(".github/workflows/"):
            continue
        if not rel.endswith((".yml", ".yaml")):
            continue
        targets += workflow_uses_targets(read_text(root, rel), rel)
    return targets


# ---------------------------------------------------------------------------
# optional: links in docs and comments
# ---------------------------------------------------------------------------

URL_PATTERN = re.compile(r"""https?://[^\s<>"'`\]\)]+""")
#: Hosts that mean "an example, not a real address". The third entry is a
#: host name in this skip list, never a socket bind, which is what B104 reads
#: a bare "0.0.0.0" literal as.
URL_SKIP_HOSTS = (
    "localhost",
    "127.0.0.1",
    "0.0.0.0",  # nosec B104
    "example.com",
    "example.org",
    "example.net",
    "example.invalid",
    "your-domain",
    "yourdomain",
)
COMMENT_LINE = re.compile(r"(?m)(?:^|[ \t])(?:#|//)[^\n]*")


def looks_like_placeholder(url: str) -> bool:
    lowered = url.lower()
    if any(ord(char) > 127 for char in url):
        # A real URL never carries raw non-ASCII characters; this is a
        # translated placeholder (https://github.com/내이름/내저장소) or an ellipsis.
        return True
    try:
        host = urllib.parse.urlsplit(url).netloc
    except ValueError:
        # A bracketed address that is not valid IPv6 — ``http://[::1]/`` quoted
        # as text, or a half-written one — is not a link anyone can follow, and
        # urlsplit refuses it. Treat it like any other example, so one odd
        # string in a README cannot stop a scan.
        return True
    if not host or "." not in host.split(":")[0]:
        # "https://" written as an example, or a bare host we cannot query.
        return True
    if any(host in lowered for host in URL_SKIP_HOSTS):
        return True
    if ".example" in lowered or "example." in lowered:
        return True
    if any(token in lowered for token in ("{", "}", "<", ">", "your-", "your_", "xxx", "placeholder", "$")):
        return True
    return False


def _clean_url(url: str) -> str:
    return url.rstrip(".,;:!?*_~")


def _url_targets_in(text: str, rel_path: str) -> list[Target]:
    targets: list[Target] = []
    for match in URL_PATTERN.finditer(text):
        url = _clean_url(match.group(0))
        if not url or looks_like_placeholder(url):
            continue
        line = text.count("\n", 0, match.start()) + 1
        targets.append(Target("url", url, rel_path, line, "url"))
    return targets


def scan_urls(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        lowered = rel.lower()
        if lowered.endswith((".md", ".mdx", ".markdown", ".rst", ".html", ".htm")):
            targets += _url_targets_in(read_text(root, rel), rel)
        elif lowered.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".yml", ".yaml", ".toml")):
            text = read_text(root, rel)
            if not text:
                continue
            for comment in COMMENT_LINE.finditer(text):
                targets += _url_targets_in(comment.group(0), rel)
    return targets


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------


def load_config(root: str) -> dict:
    """Read ``[tool.moya]`` from the repository's pyproject.toml, if present."""

    path = os.path.join(root, "pyproject.toml")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            data = tomllib.loads(handle.read())
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    tool = data.get("tool")
    if not isinstance(tool, dict):
        return {}
    config = tool.get("moya")
    return config if isinstance(config, dict) else {}
