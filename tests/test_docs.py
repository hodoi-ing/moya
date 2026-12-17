"""Documentation install commands and workflow `uses:` lines."""

from __future__ import annotations

import unittest

from moya.scanners import doc_command_targets, looks_like_placeholder, workflow_uses_targets

README = """# Demo

Install it:

```bash
npm install express fake-doc-package
npm i -D jest
npx eslint .
```

Or with Python:

```bash
pip install flask imaginary-pypi-package
pip install -e .
pip install git+https://github.com/psf/requests.git
```

Notes: run `npm install` first. That prose line has no package after it.
"""


class DocCommandTests(unittest.TestCase):
    def test_npm_install(self):
        targets = doc_command_targets(README, "README.md")
        names = {t.name for t in targets}
        self.assertIn("express", names)
        self.assertIn("fake-doc-package", names)
        self.assertIn("jest", names)

    def test_npx(self):
        names = {t.name for t in doc_command_targets(README, "README.md")}
        self.assertIn("eslint", names)

    def test_pip_install(self):
        names = {t.name for t in doc_command_targets(README, "README.md")}
        self.assertIn("flask", names)
        self.assertIn("imaginary-pypi-package", names)

    def test_skips_editable_and_vcs_installs(self):
        names = {t.name for t in doc_command_targets(README, "README.md")}
        self.assertNotIn("requests", names)
        self.assertNotIn("github.com", names)

    def test_line_numbers_and_kind(self):
        targets = [t for t in doc_command_targets(README, "README.md") if t.name == "express"]
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0].line, 6)
        self.assertEqual(targets[0].kind, "doc")
        self.assertEqual(targets[0].ecosystem, "npm")

    def test_scoped_and_versioned_npm(self):
        text = "npm install @scope/pkg@1.2.3 lodash@4"
        names = [t.name for t in doc_command_targets(text, "README.md")]
        self.assertEqual(names, ["@scope/pkg", "lodash"])


WORKFLOW = """name: CI
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: fake-org/fake-action@v1
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - uses: ./local-action
      - uses: docker://alpine:3.19
      - uses: owner/action/subdir@main
      - uses: ${{ matrix.action }}
      - run: echo hello
"""


class WorkflowTests(unittest.TestCase):
    def test_real_and_fake_actions(self):
        targets = workflow_uses_targets(WORKFLOW, ".github/workflows/ci.yml")
        names = [t.name for t in targets]
        self.assertIn("actions/checkout", names)
        self.assertIn("actions/setup-python", names)
        self.assertIn("fake-org/fake-action", names)

    def test_skips_local_docker_and_subpaths(self):
        targets = {t.name: t for t in workflow_uses_targets(WORKFLOW, ".github/workflows/ci.yml")}
        self.assertNotIn("./local-action", targets)
        self.assertNotIn("alpine", targets)
        self.assertIn("owner/action", targets)

    def test_line_numbers(self):
        targets = {t.name: t for t in workflow_uses_targets(WORKFLOW, ".github/workflows/ci.yml")}
        self.assertEqual(targets["actions/checkout"].line, 7)
        self.assertEqual(targets["fake-org/fake-action"].line, 8)
        self.assertEqual(targets["actions/checkout"].kind, "workflow")
        self.assertEqual(targets["actions/checkout"].ecosystem, "github")


class UrlPlaceholderTests(unittest.TestCase):
    def test_placeholders_are_skipped(self):
        for url in (
            "http://localhost:3000/api",
            "https://example.com/thing",
            "https://your-domain.com/hook",
            "https://api.example.org/v1",
            "https://github.com/{owner}/{repo}",
            "https://example.invalid/",
        ):
            self.assertTrue(looks_like_placeholder(url), url)

    def test_a_bracketed_address_that_is_not_ipv6_is_skipped(self):
        # urlsplit raises on these; a README must not be able to crash a scan.
        for url in ("http://[::1]/", "https://[fe80::1"):
            self.assertTrue(looks_like_placeholder(url), url)

    def test_real_urls_are_kept(self):
        self.assertFalse(looks_like_placeholder("https://github.com/hodoi-ing/moya"))

    def test_translated_and_bare_urls_are_skipped(self):
        # A Korean README writes the example as https://github.com/내이름/내저장소,
        # and a table cell may contain a bare "https://" or an ellipsis.
        self.assertTrue(looks_like_placeholder("https://github.com/내이름/내저장소"))
        self.assertTrue(looks_like_placeholder("https://…"))
        self.assertTrue(looks_like_placeholder("https://"))


if __name__ == "__main__":
    unittest.main()
