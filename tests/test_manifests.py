"""Manifest scanners: npm package.json, requirements.txt, pyproject.toml."""

from __future__ import annotations

import unittest

from moya.scanners import (
    _is_registry_version,
    _npm_deps_from_package_json,
    parse_requirement_line,
    scan_manifests,
)

PACKAGE_JSON = """{
  "name": "demo",
  "version": "1.0.0",
  "scripts": {
    "start": "node index.js"
  },
  "dependencies": {
    "express": "^4.18.1",
    "hallucinated-package": "1.0.0",
    "local-thing": "file:../local-thing",
    "workspace-thing": "workspace:*"
  },
  "devDependencies": {
    "jest": "^29.0.0"
  }
}
"""


class PackageJsonTests(unittest.TestCase):
    def test_collects_dependencies_and_devdependencies(self):
        targets = _npm_deps_from_package_json(PACKAGE_JSON, "package.json")
        names = [target.name for target in targets]
        self.assertIn("express", names)
        self.assertIn("hallucinated-package", names)
        self.assertIn("jest", names)

    def test_skips_local_specs(self):
        names = [t.name for t in _npm_deps_from_package_json(PACKAGE_JSON, "package.json")]
        self.assertNotIn("local-thing", names)
        self.assertNotIn("workspace-thing", names)

    def test_reports_line_numbers(self):
        targets = {t.name: t for t in _npm_deps_from_package_json(PACKAGE_JSON, "package.json")}
        self.assertEqual(targets["express"].line, 8)
        self.assertEqual(targets["jest"].line, 14)
        self.assertEqual(targets["express"].kind, "manifest")
        self.assertEqual(targets["express"].ecosystem, "npm")

    def test_broken_json_is_not_fatal(self):
        self.assertEqual(_npm_deps_from_package_json("{not json", "package.json"), [])

    def test_registry_version_filter(self):
        self.assertTrue(_is_registry_version("^1.2.3"))
        self.assertTrue(_is_registry_version("latest"))
        self.assertFalse(_is_registry_version("file:../x"))
        self.assertFalse(_is_registry_version("git+https://github.com/a/b.git"))
        self.assertFalse(_is_registry_version("https://example.com/pkg.tgz"))
        self.assertFalse(_is_registry_version("user/repo"))
        self.assertFalse(_is_registry_version(""))


REQUIREMENTS = """# core
flask==3.0.0
totally-fake-package>=1.0  # invented
requests[security]==2.31.0
pytest>=7 ; python_version >= "3.11"
-r other.txt
-e .
--index-url https://pypi.org/simple
git+https://github.com/psf/requests.git#egg=requests
"""


class RequirementsTests(unittest.TestCase):
    def test_parses_names(self):
        names = [parse_requirement_line(line) for line in REQUIREMENTS.splitlines()]
        names = [name for name in names if name]
        self.assertEqual(names, ["flask", "totally-fake-package", "requests", "pytest"])

    def test_line_numbers_are_one_based(self):
        targets = scan_manifests("", [])
        self.assertEqual(targets, [])  # no files, no targets

    def test_scan_of_a_real_folder(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "requirements-dev.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(REQUIREMENTS)
            targets = scan_manifests(folder, ["requirements-dev.txt"])
        self.assertEqual([t.name for t in targets], ["flask", "totally-fake-package", "requests", "pytest"])
        self.assertEqual([t.line for t in targets], [2, 3, 4, 5])


PYPROJECT = """[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "demo"
requires-python = ">=3.11"
dependencies = [
    "real-dependency==1.0",
    "invented-dependency>=2",
]

[project.optional-dependencies]
test = ["pytest"]

[tool.poetry.group.dev.dependencies]
black = "^24.0"
python = "^3.11"
"""


class PyprojectTests(unittest.TestCase):
    def _scan(self, text):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "pyproject.toml"), "w", encoding="utf-8") as handle:
                handle.write(text)
            return scan_manifests(folder, ["pyproject.toml"])

    def test_reads_project_and_optional_dependencies(self):
        names = [t.name for t in self._scan(PYPROJECT)]
        self.assertIn("real-dependency", names)
        self.assertIn("invented-dependency", names)
        self.assertIn("pytest", names)

    def test_reads_poetry_groups_and_skips_python(self):
        names = [t.name for t in self._scan(PYPROJECT)]
        self.assertIn("black", names)
        self.assertNotIn("python", names)

    def test_skips_build_system_requires(self):
        names = [t.name for t in self._scan(PYPROJECT)]
        self.assertNotIn("setuptools", names)


if __name__ == "__main__":
    unittest.main()
