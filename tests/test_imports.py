"""Import scanners: Python AST and JS/TS import specifiers."""

from __future__ import annotations

import unittest

from moya.scanners import (
    first_party_names,
    is_standard_library,
    js_import_targets,
    js_package_name,
    python_import_names,
    python_import_targets,
)

PY_SOURCE = """import os
import requests
from flask import Flask
from . import sibling
from .helpers import thing
import totally_invented_module
from collections import OrderedDict
from myproject.sub import widget
import yaml
"""


class PythonImportTests(unittest.TestCase):
    def test_extracts_top_level_modules(self):
        found = python_import_names(PY_SOURCE)
        modules = [name for name, _line in found]
        self.assertIn("os", modules)
        self.assertIn("requests", modules)
        self.assertIn("flask", modules)
        self.assertIn("totally_invented_module", modules)
        self.assertIn("myproject", modules)

    def test_relative_imports_are_ignored(self):
        modules = [name for name, _line in python_import_names(PY_SOURCE)]
        self.assertNotIn("sibling", modules)
        self.assertNotIn("helpers", modules)

    def test_line_numbers(self):
        found = dict(python_import_names(PY_SOURCE))
        self.assertEqual(found["requests"], 2)
        self.assertEqual(found["totally_invented_module"], 6)

    def test_syntax_error_is_not_fatal(self):
        self.assertEqual(python_import_names("def broken(:\n"), [])

    def test_stdlib_detection(self):
        self.assertTrue(is_standard_library("json"))
        self.assertTrue(is_standard_library("__future__"))
        self.assertFalse(is_standard_library("requests"))

    def test_targets_filter_stdlib_and_first_party(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "app.py"), "w", encoding="utf-8") as handle:
                handle.write(PY_SOURCE)
            with open(os.path.join(folder, "myproject.py"), "w", encoding="utf-8") as handle:
                handle.write("")
            files = ["app.py", "myproject.py"]
            local = first_party_names(folder, files)
            targets = python_import_targets(folder, files, local)
        names = [t.name for t in targets]
        self.assertEqual(local, {"app", "myproject"})
        self.assertIn("requests", names)
        self.assertIn("flask", names)
        self.assertIn("totally_invented_module", names)
        self.assertNotIn("os", names)
        self.assertNotIn("collections", names)
        self.assertNotIn("myproject", names)
        self.assertNotIn("sibling", names)

    def test_sibling_module_in_the_same_folder_is_not_reported(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "svc"))
            with open(os.path.join(folder, "svc", "app.py"), "w", encoding="utf-8") as handle:
                handle.write("from utils import thing\nimport requests\n")
            with open(os.path.join(folder, "svc", "utils.py"), "w", encoding="utf-8") as handle:
                handle.write("thing = 1\n")
            targets = python_import_targets(folder, ["svc/app.py", "svc/utils.py"], set())
        self.assertEqual([t.name for t in targets], ["requests"])

    def test_import_alias_maps_to_real_distribution(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "app.py"), "w", encoding="utf-8") as handle:
                handle.write("import yaml\nfrom PIL import Image\n")
            targets = python_import_targets(folder, ["app.py"], set())
        by_name = {t.name: t for t in targets}
        self.assertIn("pyyaml", by_name)
        self.assertEqual(by_name["pyyaml"].origin, "yaml")
        self.assertIn("pillow", by_name)


class JavascriptImportTests(unittest.TestCase):
    def test_package_name_extraction(self):
        self.assertEqual(js_package_name("express"), "express")
        self.assertEqual(js_package_name("lodash/fp"), "lodash")
        self.assertEqual(js_package_name("@scope/pkg/sub/path"), "@scope/pkg")
        self.assertIsNone(js_package_name("./local"))
        self.assertIsNone(js_package_name("../up"))
        self.assertIsNone(js_package_name("@/alias"))
        self.assertIsNone(js_package_name("~/alias"))
        self.assertIsNone(js_package_name("node:fs"))
        self.assertIsNone(js_package_name("https://esm.sh/react"))

    def test_all_import_forms(self):
        source = """
const a = require('express');
const b = require('./relative');
const c = require('node:fs');
import React from 'react';
import { useState } from 'react';
import '@scope/fake-pkg';
import 'side-effect-only';
const d = await import('totally-fake-npm-package');
export * from 'another-missing-package';
"""
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "index.ts"), "w", encoding="utf-8") as handle:
                handle.write(source)
            targets = js_import_targets(folder, ["index.ts"])
        names = {t.name for t in targets}
        self.assertEqual(
            names,
            {
                "express",
                "react",
                "@scope/fake-pkg",
                "side-effect-only",
                "totally-fake-npm-package",
                "another-missing-package",
            },
        )
        # a name imported on two lines is reported on both
        react_lines = [t.line for t in targets if t.name == "react"]
        self.assertEqual(len(react_lines), 2)


if __name__ == "__main__":
    unittest.main()
