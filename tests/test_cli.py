"""End-to-end CLI behaviour: exit codes, languages, formats, defaults."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from moya.cli import collect_targets, main
from moya.scanners import iter_files, load_config

from helpers import (
    FIXTURES,
    HERE,
    REAL_CDN,
    REAL_DOCKER,
    REAL_GITHUB,
    REAL_NPM,
    REAL_PYPI,
    FakeClient,
    fixture,
)

REAL = REAL_NPM + REAL_PYPI + REAL_GITHUB + REAL_DOCKER + REAL_CDN

CDN_CSS = "https://cdn.jsdelivr.net/npm/invented-moya-cdn-css@1/dist/style.css"
CDN_JS = "https://unpkg.com/invented-moya-cdn-script@1/dist/index.js"

EXPECTED_MISSING = {
    "ai-hallucinated-ui-kit",
    "imaginary-js-pkg",
    "imaginary-doc-npm",
    "definitely-not-a-real-moya-package",
    "requests-moya-imaginary",
    "imaginary_moya_lib",
    "imaginary-doc-pypi",
    "nonexistent-org/nonexistent-action",
    "imaginary-moya/base-image",
    "invented-moya-compose-image",
    CDN_CSS,
    CDN_JS,
}


def run(argv, client=None):
    buffer = io.StringIO()
    environment = {key: value for key, value in os.environ.items() if key != "GITHUB_STEP_SUMMARY"}
    with contextlib.redirect_stdout(buffer), mock.patch.dict(os.environ, environment, clear=True):
        code = main(argv, client=client or FakeClient(found=REAL))
    return code, buffer.getvalue()


class BrokenFixtureTests(unittest.TestCase):
    def test_reports_every_fake_name(self):
        code, _output = run([fixture("broken")])
        self.assertEqual(code, 1)
        payload = json.loads(run([fixture("broken"), "--format", "json"])[1])
        self.assertEqual({entry["name"] for entry in payload["problems"]}, EXPECTED_MISSING)

    def test_beginner_friendly_english(self):
        _code, output = run([fixture("broken")])
        self.assertIn("❌ Not found — most likely invented by an AI", output)
        self.assertIn("Ask your AI:", output)
        self.assertIn("where:", output)
        self.assertIn("next:", output)
        self.assertIn("Nothing was installed or changed.", output)

    def test_korean_output(self):
        _code, output = run([fixture("broken"), "--lang", "ko"])
        self.assertIn("❌ 찾을 수 없음", output)
        self.assertIn("AI에게 이렇게 말해보세요", output)
        self.assertIn("위치:", output)
        self.assertIn("다음:", output)

    def test_json_format(self):
        code, output = run([fixture("broken"), "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(output)
        self.assertEqual(payload["status"], "problems")
        self.assertEqual(payload["summary"]["problems"], len(EXPECTED_MISSING))
        entry = payload["problems"][0]
        for key in ("status", "ecosystem", "name", "path", "line", "message", "advice"):
            self.assertIn(key, entry)

    def test_github_annotations(self):
        code, output = run([fixture("broken"), "--format", "github"])
        self.assertEqual(code, 1)
        self.assertTrue(output.startswith("::error file="), output[:80])
        self.assertIn("title=moya", output)

    def test_ignore_hides_a_known_ok_name(self):
        code, output = run(
            [
                fixture("broken"),
                "--ignore",
                "imaginary-doc-npm",
                "--ignore",
                "github:nonexistent-org/nonexistent-action",
            ]
        )
        self.assertEqual(code, 1)
        self.assertNotIn("imaginary-doc-npm", output)
        self.assertNotIn("nonexistent-org/nonexistent-action", output)

    def test_only_manifests(self):
        _code, output = run([fixture("broken"), "--only", "manifests", "--json"])
        payload = json.loads(output)
        kinds = {entry["kind"] for entry in payload["problems"]}
        self.assertEqual(kinds, {"manifest"})
        self.assertIn("ai-hallucinated-ui-kit", {entry["name"] for entry in payload["problems"]})
        self.assertNotIn("imaginary-js-pkg", {entry["name"] for entry in payload["problems"]})

    def test_only_docker(self):
        _code, output = run([fixture("broken"), "--only", "docker", "--json"])
        payload = json.loads(output)
        self.assertEqual(
            {entry["name"] for entry in payload["problems"]},
            {"imaginary-moya/base-image", "invented-moya-compose-image"},
        )
        tags = {entry["name"]: entry["tag"] for entry in payload["problems"]}
        self.assertEqual(tags["imaginary-moya/base-image"], "9.9.9")

    def test_only_cdn(self):
        _code, output = run([fixture("broken"), "--only", "cdn", "--json"])
        payload = json.loads(output)
        self.assertEqual({entry["name"] for entry in payload["problems"]}, {CDN_CSS, CDN_JS})
        kinds = {entry["kind"] for entry in payload["problems"]}
        self.assertEqual(kinds, {"cdn-script", "cdn-style"})

    def test_docker_problem_speaks_docker_hub(self):
        _code, output = run([fixture("broken"), "--only", "docker"])
        self.assertIn("Docker image “imaginary-moya/base-image” is not on Docker Hub", output)

    def test_a_real_image_with_a_wrong_tag_is_reported_as_a_tag(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        with open(os.path.join(folder, "Dockerfile"), "w", encoding="utf-8") as handle:
            handle.write("FROM python:9.9.9-slim\n")
        code, output = run([folder, "--only", "docker"])
        self.assertEqual(code, 1, output)
        self.assertIn("but not the tag “9.9.9-slim”", output)

    def test_dead_cdn_link_is_explained(self):
        _code, output = run([fixture("broken"), "--only", "cdn"])
        self.assertIn("CDN file does not load", output)


class HintTests(unittest.TestCase):
    """The "did you mean?" hint only ever appears for a name that is missing."""

    def _project(self, text):
        folder = tempfile.mkdtemp()
        with open(os.path.join(folder, "requirements.txt"), "w", encoding="utf-8") as handle:
            handle.write(text)
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        return folder

    def test_a_typo_gets_a_hint_in_english(self):
        folder = self._project("reqeusts==2.31.0\n")
        code, output = run([folder])
        self.assertEqual(code, 1)
        self.assertIn("did you mean “requests”?", output)

    def test_a_typo_gets_a_hint_in_korean(self):
        folder = self._project("reqeusts==2.31.0\n")
        _code, output = run([folder, "--lang", "ko"])
        self.assertIn("혹시 “requests” 오타 아니에요?", output)

    def test_the_hint_is_in_the_json_payload(self):
        folder = self._project("reqeusts==2.31.0\n")
        payload = json.loads(run([folder, "--json"])[1])
        self.assertEqual(payload["problems"][0]["suggestion"], ["requests"])
        self.assertIn("did you mean", payload["problems"][0]["hint"])

    def test_a_real_package_never_gets_a_hint(self):
        folder = self._project("requests==2.31.0\n")
        payload = json.loads(run([folder, "--json"])[1])
        self.assertEqual(payload["problems"], [])


class CleanFixtureTests(unittest.TestCase):
    def test_exit_zero_and_safe_message(self):
        code, output = run([fixture("clean")])
        self.assertEqual(code, 0, output)
        self.assertIn("✅ Safe", output)
        self.assertIn("no problems", output)

    def test_korean_safe_message(self):
        code, output = run([fixture("clean"), "--lang", "ko"])
        self.assertEqual(code, 0, output)
        self.assertIn("✅ 안전", output)

    def test_docker_and_cdn_are_checked_too(self):
        payload = json.loads(run([fixture("clean"), "--json"])[1])
        self.assertEqual(payload["problems"], [])
        self.assertGreaterEqual(payload["summary"]["checked"], 8)

    def test_unknown_is_not_a_failure_unless_strict(self):
        client = FakeClient(found=REAL, unknown=[("npm", "express")])
        code, output = run([fixture("clean"), "--strict"], client=client)
        self.assertEqual(code, 1)
        self.assertIn("💡", output)

    def test_unknown_alone_is_fine(self):
        client = FakeClient(found=REAL, unknown=[("npm", "express")])
        code, _output = run([fixture("clean")], client=client)
        self.assertEqual(code, 0)


class DefaultCommandTests(unittest.TestCase):
    def test_no_arguments_scans_current_folder(self):
        previous = os.getcwd()
        try:
            os.chdir(fixture("clean"))
            code, output = run([])
        finally:
            os.chdir(previous)
        self.assertEqual(code, 0, output)
        self.assertIn("checking .", output)
        self.assertIn("✅ Safe", output)

    def test_bare_path_means_scan(self):
        code, output = run([fixture("clean"), "--lang", "ko"])
        self.assertEqual(code, 0, output)
        self.assertIn("✅ 안전", output)

    def test_check_is_the_same_command(self):
        code, output = run(["check", fixture("clean")])
        self.assertEqual(code, 0, output)
        self.assertIn("✅ Safe", output)

    def test_missing_folder_is_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            code, _output = run([os.path.join(FIXTURES, "does-not-exist")])
        self.assertEqual(code, 2)

    def test_help_is_not_an_error(self):
        with contextlib.redirect_stdout(io.StringIO()) as buffer:
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main(["--help"])
        self.assertIn("moya", buffer.getvalue())


class InitCommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))

    def test_init_writes_three_instruction_files(self):
        code, output = run(["init", self.folder])
        self.assertEqual(code, 0, output)
        for name in ("AGENTS.md", "CLAUDE.md", ".cursorrules"):
            path = os.path.join(self.folder, name)
            self.assertTrue(os.path.exists(path), name)
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertIn("moya check .", content)
            self.assertIn("<!-- moya:begin -->", content)

    def test_init_is_idempotent(self):
        run(["init", self.folder, "--target", "codex"])
        with open(os.path.join(self.folder, "AGENTS.md"), encoding="utf-8") as handle:
            first = handle.read()
        code, output = run(["init", self.folder, "--target", "codex"])
        self.assertEqual(code, 0, output)
        self.assertIn("already has the moya block", output)
        with open(os.path.join(self.folder, "AGENTS.md"), encoding="utf-8") as handle:
            second = handle.read()
        self.assertEqual(first, second)
        self.assertEqual(second.count("<!-- moya:begin -->"), 1)

    def test_init_keeps_existing_text_and_language_of_messages(self):
        path = os.path.join(self.folder, "CLAUDE.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("# My project rules\n\nBe kind.\n")
        code, _output = run(["init", self.folder, "--target", "claude", "--lang", "ko"])
        self.assertEqual(code, 0)
        with open(path, encoding="utf-8") as handle:
            content = handle.read()
        self.assertIn("# My project rules", content)
        self.assertIn("Be kind.", content)
        self.assertIn("moya", content)

    def test_init_does_not_create_the_other_files(self):
        run(["init", self.folder, "--target", "cursor"])
        self.assertTrue(os.path.exists(os.path.join(self.folder, ".cursorrules")))
        self.assertFalse(os.path.exists(os.path.join(self.folder, "AGENTS.md")))


class SummaryTests(unittest.TestCase):
    def test_step_summary_is_written_when_the_runner_asks(self):
        handle, path = tempfile.mkstemp()
        os.close(handle)
        self.addCleanup(os.unlink, path)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": path}):
            main([fixture("broken"), "--format", "github"], client=FakeClient(found=REAL))
        with open(path, encoding="utf-8") as stream:
            summary = stream.read()
        self.assertIn("## 모야 moya", summary)
        self.assertIn("| # | What is wrong | Where | Next |", summary)
        self.assertIn("imaginary-moya/base-image", summary)

    def test_no_summary_without_the_environment_variable(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), mock.patch.dict(
            os.environ, {key: value for key, value in os.environ.items() if key != "GITHUB_STEP_SUMMARY"}, clear=True
        ):
            main([fixture("clean")], client=FakeClient(found=REAL))


class SelfScanTests(unittest.TestCase):
    """The repo must pass its own scan without network access."""

    def test_fixtures_are_excluded_by_config(self):
        root = os.path.dirname(HERE)
        config = load_config(root)
        excludes = tuple(config.get("exclude", []))
        self.assertIn("tests/fixtures", excludes)
        files = iter_files(root, excludes)
        self.assertFalse([name for name in files if name.startswith("tests/fixtures")])
        targets = collect_targets(root, files, ("manifests", "imports", "workflows"), excludes)
        self.assertEqual([t.location for t in targets if t.path.startswith("tests/fixtures")], [])

    def test_self_scan_only_names_real_things(self):
        """Our own docs ship install *examples*; every name in one is real.

        moya has no runtime dependencies, so the only names a scan of this
        repository may find are the GitHub Actions CI uses and the packages
        whose install commands appear in the documentation. A new example has
        to be a real package and be added here on purpose.
        """

        examples = {
            ("pypi", "requests"),
            ("pypi", "flask"),
            ("npm", "left-pad"),
            # docs/SECURITY_AUDIT.md: the audit tool, installed in a throwaway venv
            ("pypi", "bandit"),
        }
        root = os.path.dirname(HERE)
        excludes = tuple(load_config(root).get("exclude", []))
        files = iter_files(root, excludes)
        targets = collect_targets(root, files, ("manifests", "imports", "docs", "workflows", "docker", "cdn"), excludes)
        self.assertTrue(targets)
        found = {(target.ecosystem, target.name.lower()) for target in targets if target.ecosystem != "github"}
        self.assertEqual(found - examples, set(), "a new name in our own docs must be real (and listed here)")

    def test_no_fake_names_left_in_tracked_files(self):
        root = os.path.dirname(HERE)
        excludes = tuple(load_config(root).get("exclude", []))
        files = iter_files(root, excludes)
        targets = collect_targets(root, files, ("manifests", "imports", "workflows"), excludes)
        names = {target.name.lower() for target in targets}
        for fake in ("ai-hallucinated-ui-kit", "imaginary-js-pkg", "nonexistent-org/nonexistent-action"):
            self.assertNotIn(fake, names)


if __name__ == "__main__":
    unittest.main()
