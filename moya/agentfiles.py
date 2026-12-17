"""``moya init`` — tell the AI that writes your code that it will be checked.

An instruction file is the only reliable place: the agent reads it at the
start of every session, before it has a chance to invent a package name.
moya writes one short block, between two markers, so running ``init`` twice is
harmless and a project that already has its own ``AGENTS.md`` keeps every
word that was there.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

BEGIN = "<!-- moya:begin -->"
END = "<!-- moya:end -->"

#: ``codex``, ``claude`` and ``cursor`` read these files automatically.
TARGET_FILES: dict[str, tuple[str, ...]] = {
    "codex": ("AGENTS.md",),
    "claude": ("CLAUDE.md",),
    "cursor": (".cursorrules",),
}

TARGETS = tuple(TARGET_FILES) + ("all",)

BLOCK = f"""{BEGIN}
## Check names with moya before you install anything (모야)

This project is checked by **moya** (모야). It asks npm, PyPI, Docker Hub, GitHub
and the CDNs whether a name really exists, so an invented name is caught here
instead of at 2 a.m. in front of the user.

- Before you add a dependency, run `moya check .` in the project root
  (or `python -m moya check .` when moya is not installed).
- `moya check . --lang ko` prints the same report in Korean.
- If the report says ❌, that name does not exist. Do not install it: replace it
  with a real package, or remove the code that needs it.
- ❌ lines also print a "next:" sentence — that sentence is written for you.
- 💡 lines were skipped (offline, rate limit), not failed. Do not change code
  because of them.

This is a question of honesty, not style: never invent a package, image, action
or link, and never guess a version or a CDN path.
{END}
"""


@dataclass(frozen=True)
class InitResult:
    """What happened to one instruction file."""

    path: str
    action: str  # created | updated | unchanged | blocked
    lang: str = "en"


def _files_for(target: str) -> list[str]:
    if target == "all":
        files: list[str] = []
        for names in TARGET_FILES.values():
            files.extend(names)
        return files
    return list(TARGET_FILES.get(target, ()))


def _inside(root: str, path: str) -> bool:
    """Is ``path`` (after resolving symlinks) inside ``root``?"""

    real_root = os.path.realpath(root)
    real_path = os.path.realpath(path)
    return real_path == real_root or real_path.startswith(real_root + os.sep)


def write_block(path: str, block: str = BLOCK, root: str | None = None) -> str:
    """Add ``block`` to ``path`` once.  Returns created / updated / unchanged / blocked."""

    full = os.path.abspath(path)
    if root is not None and not _inside(root, full):
        return "blocked"
    folder = os.path.dirname(full)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)

    existing = ""
    if os.path.exists(full):
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as handle:
                existing = handle.read()
        except OSError:
            existing = ""
        if BEGIN in existing:
            return "unchanged"

    if existing.strip():
        separator = "\n\n" if existing.endswith("\n") else "\n\n"
        content = existing.rstrip("\n") + separator + block
        action = "updated"
    else:
        content = block
        action = "created"

    with open(full, "w", encoding="utf-8") as handle:
        handle.write(content)
    return action


def init(root: str, target: str = "all", block: str = BLOCK) -> list[InitResult]:
    """Write the instruction block into ``root`` for ``target``."""

    results: list[InitResult] = []
    for name in _files_for(target):
        if os.path.basename(name) not in {
            candidate for names in TARGET_FILES.values() for candidate in names
        }:
            continue  # only the three known files, never an arbitrary path
        action = write_block(os.path.join(root, name), block, root=root)
        results.append(InitResult(path=name, action=action))
    return results
