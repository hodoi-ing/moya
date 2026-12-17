"""``moya install`` — check the names, then hand them to pip or npm.

Installing is the moment a planted name becomes code that runs. So this module
does two things in a fixed order, and never mixes them:

1. **Validate every name as a name.** A package argument is refused if it
   starts with ``-`` (an option), contains whitespace, a shell character, a
   path separator, a version specifier or anything a registry name cannot
   contain. Nothing is quoted, escaped or interpreted on the way to the
   installer: the names go to pip/npm as an argument *list*.
2. **Run the installer with ``shell=False``.** The executable and its
   arguments are a list, so no part of a name can become a command, a pipe or
   a second statement — there is no shell to interpret it.

That second step is why this is the one module in the package that imports
``subprocess``: a package called ``-—upgrade`` cannot escape a list. The
static test suite allows it here and nowhere else.
"""

from __future__ import annotations

import os
import shutil
# The one module in the package allowed to start a program, and only as an
# argument list with shell=False (see the module docstring).
import subprocess  # nosec B404
import sys
from dataclasses import dataclass

from .command import NPM_NAME, PIP_NAME

ECOSYSTEMS = ("pypi", "npm")
#: A single install naming more packages than this is a mistake, not a request.
MAX_PACKAGES = 40
#: Registry limits: PyPI allows 100 characters, npm 214 for the whole name.
MAX_NAME_CHARS = 100
MAX_NPM_NAME_CHARS = 214

#: Characters that mean something to a shell. Not one of them is a package name.
SHELL_CHARS = frozenset(";|&$`><*?!()[]{}'\"")
#: Version syntax: the name is what moya checks, so a version is refused.
VERSION_MARKERS = ("==", "===", ">=", "<=", "~=", "!=", "[", "]")


@dataclass(frozen=True)
class NameProblem:
    """Why one argument is not a package name."""

    name: str
    code: str  # empty | dash | space | shell | path | version | long | charset

    @property
    def message_key(self) -> str:
        return f"install_reason_{self.code}"


@dataclass(frozen=True)
class InstallCommand:
    """What would be run, as an argument list (never a shell string)."""

    tool: str  # pip | npm
    argv: tuple[str, ...]

    @property
    def display(self) -> str:
        return " ".join(self.argv)


def check_name(name: str, ecosystem: str) -> NameProblem | None:
    """``None`` when this really is a package name, else the reason it is not."""

    raw = name if isinstance(name, str) else ""
    text = raw.strip()
    if not text:
        return NameProblem(raw, "empty")
    if text.startswith("-"):
        # The classic option injection: ``moya install --index-url http://…``
        return NameProblem(text, "dash")
    if any(character.isspace() for character in text):
        return NameProblem(text, "space")
    # Version syntax is checked before shell characters: ``requests>=2`` is a
    # version request, not an attempt to write to a file.
    for marker in VERSION_MARKERS:
        if marker in text:
            return NameProblem(text, "version")
    if any(character in SHELL_CHARS for character in text):
        return NameProblem(text, "shell")
    if "\x00" in text or "\x7f" in text or any(ord(character) < 0x20 for character in text):
        return NameProblem(text, "shell")
    if ecosystem == "npm" and text.startswith("@"):
        scope, _, rest = text.partition("/")
        if not scope or not rest or "/" in rest:
            return NameProblem(text, "path")
        if "@" in rest:
            return NameProblem(text, "version")
        if len(text) > MAX_NPM_NAME_CHARS:
            return NameProblem(text, "long")
        return None if NPM_NAME.match(text) else NameProblem(text, "charset")
    if "/" in text or "\\" in text:
        return NameProblem(text, "path")
    if "@" in text:
        return NameProblem(text, "version")
    limit = MAX_NPM_NAME_CHARS if ecosystem == "npm" else MAX_NAME_CHARS
    if len(text) > limit:
        return NameProblem(text, "long")
    checker = NPM_NAME if ecosystem == "npm" else PIP_NAME
    if not checker.match(text):
        return NameProblem(text, "charset")
    return None


def check_names(names: list[str], ecosystem: str) -> tuple[list[str], list[NameProblem]]:
    """``(accepted, refused)`` — order kept, duplicates dropped."""

    accepted: list[str] = []
    refused: list[NameProblem] = []
    seen: set[str] = set()
    for name in names[:MAX_PACKAGES]:
        problem = check_name(name, ecosystem)
        if problem is not None:
            refused.append(problem)
            continue
        key = name if ecosystem == "npm" else name.lower()
        if key in seen:
            continue
        seen.add(key)
        accepted.append(name)
    return accepted, refused


def detect_ecosystem(folder: str = ".") -> str:
    """Guess the ecosystem from what the current folder builds with.

    A folder with a Python manifest is a Python project; a folder with only a
    ``package.json`` is an npm one; anything else defaults to PyPI, because
    ``moya install requests`` is the common beginner case.
    """

    python_markers = ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile", "uv.lock")
    if any(os.path.isfile(os.path.join(folder, marker)) for marker in python_markers):
        return "pypi"
    if os.path.isfile(os.path.join(folder, "package.json")):
        return "npm"
    return "pypi"


def build_command(ecosystem: str, names: list[str]) -> InstallCommand:
    """The exact argument list for this ecosystem. No shell, no quoting."""

    if ecosystem == "npm":
        executable = shutil.which("npm") or "npm"
        return InstallCommand("npm", (executable, "install", *names))
    return InstallCommand("pip", (sys.executable or "python3", "-m", "pip", "install", *names))


def installer_available(ecosystem: str) -> bool:
    """Is there something to run? (Checked before the network work is printed.)"""

    if ecosystem == "npm":
        return shutil.which("npm") is not None
    return bool(sys.executable)


def run(command: InstallCommand, runner=None) -> int:
    """Run the installer. ``runner`` exists so tests never install anything."""

    if runner is not None:
        return int(runner(list(command.argv)))
    # An argument list, never a shell string: every name was validated as a
    # registry name first (no dash-prefixed option, no shell character, no path,
    # no version specifier), so nothing in it can become a second command.
    completed = subprocess.run(list(command.argv), shell=False, check=False)  # nosec B603
    return int(getattr(completed, "returncode", 1))
