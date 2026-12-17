"""End-to-end CLI behaviour: exit codes, languages, formats, defaults."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest

from moya.cli import collect_targets, main
from moya.scanners import iter_files, load_config

from helpers import FIXTURES, HERE, REAL_GITHUB, REAL_NPM, REAL_PYPI, FakeClient, fixture

REAL = REAL_NPM + REAL_PYPI + REAL_GITHUB

EXPECTED_MISSING = {
    "ai-hallucinated-ui-kit",
    "imaginary-js-pkg",
    "imaginary-doc-npm",
    "definitely-not-a-real-moya-package",
    "requests-moya-imaginary",
    "imaginary_moya_lib",
    "imaginary-doc-pypi",
    "nonexistent-org/nonexistent-action",
}


def run(argv, client=None):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(argv, client=client or FakeClient(found=REAL))
    return code, buffer.getvalue()


class BrokenFixtureTests(unittest.TestCase):
    def test_reports_every_fake_name(self):
        code, output = run([fixture("broken")])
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


class CleanFixtureTests(unittest.TestCase):
    def test_exit_zero_and_safe_message(self):
        code, output = run([fixture("clean")])
        self.assertEqual(code, 0)
        self.assertIn("✅ Safe", output)
        self.assertIn("no problems", output)

    def test_korean_safe_message(self):
        code, output = run([fixture("clean"), "--lang", "ko"])
        self.assertEqual(code, 0)
        self.assertIn("✅ 안전", output)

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
        self.assertEqual(code, 0)
        self.assertIn("checking .", output)
        self.assertIn("✅ Safe", output)

    def test_bare_path_means_scan(self):
        code, output = run([fixture("clean"), "--lang", "ko"])
        self.assertEqual(code, 0)
        self.assertIn("✅ 안전", output)

    def test_missing_folder_is_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            code, _output = run([os.path.join(FIXTURES, "does-not-exist")])
        self.assertEqual(code, 2)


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

    def test_self_scan_only_finds_real_actions(self):
        root = os.path.dirname(HERE)
        excludes = tuple(load_config(root).get("exclude", []))
        files = iter_files(root, excludes)
        targets = collect_targets(root, files, ("manifests", "imports", "docs", "workflows"), excludes)
        self.assertTrue(targets)
        self.assertEqual({target.ecosystem for target in targets}, {"github"})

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
