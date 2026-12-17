"""The GitHub Actions job summary — a table a non-developer can read."""

from __future__ import annotations

import os
import tempfile
from unittest import mock
import unittest

from moya.cli import Finding, Report, render_step_summary, write_step_summary
from moya.registries import RegistryResult
from moya.scanners import Target


def report_with(lang="en", missing=(), dead=(), unknown=(), strict=False):
    # A display-only root: no filesystem path, so this is not a temp directory.
    report = Report(root="demo-project", files=3, checked=5, elapsed=0.2, lang=lang, strict=strict)
    for target in missing:
        report.missing.append(Finding(target, RegistryResult(False, "not found", 404)))
    for target in dead:
        report.dead.append(Finding(target, RegistryResult(False, "HTTP 404", 404)))
    for target in unknown:
        report.unknown.append(Finding(target, RegistryResult(None, "no response", None)))
    return report


class SummaryRenderTests(unittest.TestCase):
    def test_clean_project(self):
        summary = render_step_summary(report_with())
        self.assertIn("## 모야 moya", summary)
        self.assertIn("✅ Safe", summary)
        self.assertIn("`5` checks", summary)
        self.assertNotIn("| # |", summary)

    def test_problems_become_a_table(self):
        report = report_with(
            missing=[
                Target("npm", "imaginary-js-pkg", "package.json", 6, "manifest"),
                Target("docker", "imaginary-moya/base-image", "Dockerfile", 3, "dockerfile", tag="9.9.9"),
            ]
        )
        summary = render_step_summary(report)
        self.assertIn("**❌ 2 thing(s)", summary)
        self.assertIn("| # | What is wrong | Where | Next |", summary)
        self.assertIn("| 1 | npm package “imaginary-js-pkg”", summary)
        self.assertIn("`package.json:6`", summary)
        self.assertIn("Docker Hub", summary)
        self.assertIn("Ask your AI", summary)

    def test_korean_summary(self):
        report = report_with(lang="ko", missing=[Target("pypi", "reqeusts", "requirements.txt", 1, "manifest")])
        summary = render_step_summary(report)
        self.assertIn("**❌ 이 저장소의 1건이", summary)
        self.assertIn("| 무엇이 문제인가요 |", summary)
        self.assertIn("오타 아니에요", summary)

    def test_pipes_in_a_message_cannot_break_the_table(self):
        report = report_with(missing=[Target("url", "https://example.org/a|b", "README.md", 2, "url")])
        summary = render_step_summary(report)
        row = [line for line in summary.splitlines() if line.startswith("| 1 |")][0]
        self.assertIn("\\|", row)

    def test_a_hint_is_shown_with_the_problem(self):
        report = report_with(missing=[Target("pypi", "reqeusts", "requirements.txt", 1, "manifest")])
        self.assertIn("did you mean “requests”?", render_step_summary(report))

    def test_skipped_checks_are_noted_separately(self):
        report = report_with(unknown=[Target("npm", "weird-name", "package.json", 2, "manifest")])
        summary = render_step_summary(report)
        self.assertIn("could not be checked", summary)
        self.assertIn("✅ Safe", summary)


class SummaryWriteTests(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp()
        os.close(handle)
        self.addCleanup(os.unlink, self.path)

    def test_appends_to_the_runner_file(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("earlier step\n")
        self.assertTrue(write_step_summary(report_with(), self.path))
        with open(self.path, encoding="utf-8") as handle:
            content = handle.read()
        self.assertTrue(content.startswith("earlier step\n"))
        self.assertIn("## 모야 moya", content)

    def test_no_file_means_no_write(self):
        self.assertFalse(write_step_summary(report_with(), ""))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(write_step_summary(report_with(), None))

    def test_an_unwritable_path_is_not_fatal(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        self.assertFalse(write_step_summary(report_with(), folder))


if __name__ == "__main__":
    unittest.main()
