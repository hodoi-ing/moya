"""Docker images — the ``FROM`` lines of a Dockerfile and ``image:`` in compose.

An AI writing a Dockerfile invents image names just as happily as it invents
package names (``FROM node:22-alpine3.20-python``), and a compose file copied
from a tutorial keeps referring to an image that was renamed three years ago.

The scanner is deliberately careful, because a wrong line in a Dockerfile is
expensive for a beginner:

* ``scratch``, build-stage aliases (``FROM builder``), ``--platform=`` flags and
  anything that depends on an ``ARG``/environment variable are skipped.
* Only Docker Hub images are checked.  ``ghcr.io``, ``quay.io`` and a private
  registry cannot be asked, so they are left alone instead of warned about.
* A digest-pinned reference (``@sha256:…``) is checked for the image only: the
  digest is what the user chose, not something to second-guess.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .scanners import Target, read_text

COMPOSE_NAME = re.compile(r"(?i)^(docker-)?compose([.-][\w.-]+)?\.ya?ml$")
DOCKERFILE_NAME = re.compile(r"(?i)^(dockerfile([.-][\w.-]+)?|[\w.-]+\.dockerfile)$")

FROM_LINE = re.compile(r"(?i)^\s*FROM\s+(?P<value>.+)$")
AS_ALIAS = re.compile(r"(?i)\s+AS\s+(?P<alias>[A-Za-z0-9_.-]+)\s*$")
COMPOSE_IMAGE = re.compile(r"""(?im)^[ \t]*-?[ \t]*image:[ \t]*(?P<value>[^\n]*)$""")

DOC_SUFFIXES = (".md", ".markdown", ".mdx", ".rst", ".txt", ".html")

# Docker Hub reachable only; everything else is someone else's registry.
DOCKER_HUB = ("docker.io", "index.docker.io", "registry-1.docker.io", "registry.hub.docker.com")


@dataclass(frozen=True)
class ImageRef:
    """The pieces of a Docker image reference that matter to moya."""

    name: str  # "nginx" or "bitnami/nginx" (no registry, no tag)
    tag: str  # "1.25" or "" when the reference uses no explicit tag
    digest: str  # "sha256:…" or ""
    registry: str  # "" for Docker Hub, otherwise "ghcr.io" and friends

    @property
    def display(self) -> str:
        if self.tag:
            if self.name.startswith("library/"):
                return f"{self.name[len('library/'):]}:{self.tag}"
            return f"{self.name}:{self.tag}"
        return self.name

    @property
    def on_docker_hub(self) -> bool:
        return self.registry in ("", *DOCKER_HUB)

    @property
    def hub_path(self) -> str:
        """``nginx`` → ``library/nginx``; ``bitnami/nginx`` stays as it is."""

        name = self.name
        if name.startswith("library/"):
            return name
        if "/" not in name:
            return f"library/{name}"
        return name


def split_image(reference: str) -> ImageRef:
    """Break ``registry/tag/digest`` apart.  Never raises."""

    ref = reference.strip()
    digest = ""
    if "@" in ref:
        ref, digest = ref.split("@", 1)
    registry = ""
    name = ref
    if "/" in ref:
        first, rest = ref.split("/", 1)
        if "." in first or ":" in first or first == "localhost":
            registry, name = first, rest
    tag = ""
    if ":" in name:
        name, tag = name.rsplit(":", 1)
    return ImageRef(name=name, tag=tag.strip(), digest=digest.strip(), registry=registry)


def is_checkable(ref: ImageRef) -> bool:
    """Is this a reference moya can actually verify?"""

    if not ref.name or ref.name.lower() == "scratch":
        return False
    if "$" in ref.name or "$" in ref.tag or "$" in ref.digest:
        return False
    if not ref.on_docker_hub:
        return False
    if not re.match(r"^[a-z0-9][a-z0-9._/-]*$", ref.name.lower()):
        return False
    return True


def dockerfile_targets(text: str, rel_path: str) -> list[Target]:
    """Images named by ``FROM`` in one Dockerfile."""

    targets: list[Target] = []
    stages: set[str] = set()

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = FROM_LINE.match(line)
        if not match:
            continue
        value = match.group("value").strip()
        alias_match = AS_ALIAS.search(value)
        alias = ""
        if alias_match:
            alias = alias_match.group("alias")
            value = value[: alias_match.start()].strip()
        image = ""
        for token in value.split():
            if token.startswith("--"):
                continue  # --platform=linux/amd64
            image = token
            break
        if alias:
            stages.add(alias.lower())
        if not image or image.lower() in stages:
            continue  # FROM builder — a stage defined earlier in this file
        ref = split_image(image)
        if not is_checkable(ref):
            continue
        targets.append(Target("docker", ref.name, rel_path, number, "dockerfile", tag=ref.tag))
    return targets


def _clean_compose_value(value: str) -> str:
    cleaned = value.split("#", 1)[0].strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "\"'":
        cleaned = cleaned[1:-1]
    return cleaned.strip()


def compose_targets(text: str, rel_path: str) -> list[Target]:
    """Images named by ``image:`` in one compose file."""

    targets: list[Target] = []
    for match in COMPOSE_IMAGE.finditer(text):
        value = _clean_compose_value(match.group("value"))
        if not value or value.startswith((".", "/", "~")):
            continue
        ref = split_image(value)
        if not is_checkable(ref):
            continue
        line = text.count("\n", 0, match.start()) + 1
        targets.append(Target("docker", ref.name, rel_path, line, "compose", tag=ref.tag))
    return targets


def is_container_file(rel_path: str) -> tuple[str, str] | None:
    """``("dockerfile" | "compose", basename)`` for a file moya should read."""

    base = os.path.basename(rel_path)
    if base.lower().endswith(DOC_SUFFIXES):
        return None  # Dockerfile.md and friends are documentation, not a build
    if COMPOSE_NAME.match(base):
        return "compose", base
    if DOCKERFILE_NAME.match(base):
        return "dockerfile", base
    return None


def scan_containers(root: str, files: list[str]) -> list[Target]:
    targets: list[Target] = []
    for rel in files:
        kind = is_container_file(rel)
        if kind is None:
            continue
        text = read_text(root, rel)
        if not text:
            continue
        if kind[0] == "compose":
            targets += compose_targets(text, rel)
        else:
            targets += dockerfile_targets(text, rel)
    return targets
