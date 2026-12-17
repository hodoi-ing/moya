"""Dockerfile and compose scanners."""

from __future__ import annotations

import unittest

from moya.containers import (
    compose_targets,
    dockerfile_targets,
    is_checkable,
    is_container_file,
    scan_containers,
    split_image,
)

from helpers import fixture

DOCKERFILE = """# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 python:3.12-slim AS base
WORKDIR /app
COPY . .
FROM base AS build
RUN pip install -r requirements.txt
FROM node:20-alpine
FROM ${BASE_IMAGE}
FROM scratch
FROM ghcr.io/someone/private:1
FROM registry.local:5000/team/app:2
FROM nginx@sha256:6f0c1a4f2b1e0d9c8b7a6f5e4d3c2b1a0f9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c
FROM python:${PYTHON_VERSION}-slim
"""


class SplitImageTests(unittest.TestCase):
    def test_official_image(self):
        ref = split_image("nginx")
        self.assertEqual((ref.name, ref.tag, ref.registry), ("nginx", "", ""))
        self.assertEqual(ref.hub_path, "library/nginx")

    def test_tag_and_namespace(self):
        ref = split_image("bitnami/nginx:1.25")
        self.assertEqual((ref.name, ref.tag), ("bitnami/nginx", "1.25"))
        self.assertEqual(ref.hub_path, "bitnami/nginx")

    def test_registry_with_port_is_not_hub(self):
        ref = split_image("registry.local:5000/team/app:2")
        self.assertEqual(ref.registry, "registry.local:5000")
        self.assertEqual((ref.name, ref.tag), ("team/app", "2"))
        self.assertFalse(ref.on_docker_hub)

    def test_digest(self):
        ref = split_image("nginx@sha256:abc123")
        self.assertEqual((ref.name, ref.digest), ("nginx", "sha256:abc123"))
        self.assertEqual(ref.tag, "")

    def test_docker_io_prefix(self):
        ref = split_image("docker.io/library/nginx:1.25")
        self.assertEqual((ref.registry, ref.name, ref.tag), ("docker.io", "library/nginx", "1.25"))
        self.assertTrue(ref.on_docker_hub)

    def test_checkable_rules(self):
        self.assertTrue(is_checkable(split_image("nginx:1.25")))
        self.assertFalse(is_checkable(split_image("scratch")))
        self.assertFalse(is_checkable(split_image("ghcr.io/owner/image:1")))
        self.assertFalse(is_checkable(split_image("${SOME_IMAGE}")))


class DockerfileTests(unittest.TestCase):
    def setUp(self):
        self.targets = dockerfile_targets(DOCKERFILE, "Dockerfile")
        self.by_line = {target.line: target for target in self.targets}

    def test_line_and_tag_of_first_image(self):
        target = self.by_line[2]
        self.assertEqual(target.ecosystem, "docker")
        self.assertEqual(target.kind, "dockerfile")
        self.assertEqual(target.name, "python")
        self.assertEqual(target.tag, "3.12-slim")

    def test_build_stage_alias_is_skipped(self):
        self.assertNotIn(5, self.by_line)  # FROM base AS build
        self.assertEqual({target.name for target in self.targets}, {"python", "node", "nginx"})

    def test_platform_flag_is_ignored(self):
        self.assertNotIn("--platform=linux/amd64", {target.name for target in self.targets})

    def test_variable_scratch_and_other_registries_are_skipped(self):
        names = {target.name for target in self.targets}
        self.assertNotIn("${BASE_IMAGE}", names)
        self.assertNotIn("scratch", names)
        self.assertNotIn("someone/private", names)
        self.assertNotIn("team/app", names)

    def test_a_tag_built_from_a_variable_is_skipped(self):
        # FROM python:${PYTHON_VERSION}-slim cannot be verified, so it is left alone.
        self.assertNotIn(13, self.by_line)

    def test_digest_pinned_image_is_checked_without_a_tag(self):
        target = self.by_line[12]
        self.assertEqual((target.name, target.tag), ("nginx", ""))

    def test_comments_and_other_instructions_are_ignored(self):
        targets = dockerfile_targets("# FROM nothing\nRUN echo FROM x:1\n", "Dockerfile")
        self.assertEqual(targets, [])

    def test_lowercase_from_is_understood(self):
        targets = dockerfile_targets("from alping:3.19\n", "Dockerfile")
        self.assertEqual([target.name for target in targets], ["alping"])


COMPOSE = """services:
  web:
    image: nginx:1.25
    ports:
      - "8080:80"
  quoted:
    image: "postgres:16"
    # a comment, not an image
  single:
    image: 'redis:7'
  env:
    image: ${IMAGE}
  local:
    image: ./build/image
  built:
    build: .
"""


class ComposeTests(unittest.TestCase):
    def test_images_with_line_numbers(self):
        targets = compose_targets(COMPOSE, "docker-compose.yml")
        self.assertEqual(
            [(target.line, target.name, target.tag) for target in targets],
            [(3, "nginx", "1.25"), (7, "postgres", "16"), (10, "redis", "7")],
        )
        self.assertEqual({target.kind for target in targets}, {"compose"})

    def test_variables_local_paths_and_comment_lines_are_skipped(self):
        names = {target.name for target in compose_targets(COMPOSE, "compose.yml")}
        self.assertNotIn("${IMAGE}", names)
        self.assertNotIn("./build/image", names)
        self.assertNotIn("a", names)  # from the "# a comment, not an image" line

    def test_inline_comment_is_dropped(self):
        targets = compose_targets("services:\n  x:\n    image: nginx:1.25 # pinned\n", "compose.yml")
        self.assertEqual([(target.name, target.tag) for target in targets], [("nginx", "1.25")])


class FileDetectionTests(unittest.TestCase):
    def test_recognises_the_usual_names(self):
        for name in (
            "Dockerfile",
            "dockerfile",
            "Dockerfile.dev",
            "app.Dockerfile",
            "ops/docker/Dockerfile",
            "docker-compose.yml",
            "docker-compose.yaml",
            "docker-compose.override.yml",
            "compose.yml",
            "compose.yaml",
            "infra/compose.prod.yaml",
        ):
            self.assertIsNotNone(is_container_file(name), name)

    def test_leaves_other_files_alone(self):
        for name in ("README.md", "index.js", "package.json", "Dockerfile.md", "composes.yml", "compose.json"):
            self.assertIsNone(is_container_file(name), name)

    def test_scan_of_a_folder(self):
        broken = {target.name for target in scan_containers(fixture("broken"), ["Dockerfile", "docker-compose.yml"])}
        self.assertEqual(broken, {"python", "imaginary-moya/base-image", "nginx", "invented-moya-compose-image"})
        clean = {target.name for target in scan_containers(fixture("clean"), ["Dockerfile", "docker-compose.yml"])}
        self.assertEqual(clean, {"python", "nginx", "postgres", "redis"})


if __name__ == "__main__":
    unittest.main()
