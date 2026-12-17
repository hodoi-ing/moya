"""``moya init`` — idempotent, non-destructive, and stuck inside the project."""

from __future__ import annotations

import os
import tempfile
import unittest

from moya.agentfiles import BEGIN, BLOCK, END, TARGET_FILES, init, write_block


class InitTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, ignore_errors=True))

    def read(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as handle:
            return handle.read()

    def test_all_writes_the_three_agent_files(self):
        results = init(self.root, "all")
        self.assertEqual({result.path for result in results}, {"AGENTS.md", "CLAUDE.md", ".cursorrules"})
        self.assertEqual({result.action for result in results}, {"created"})
        for name in ("AGENTS.md", "CLAUDE.md", ".cursorrules"):
            content = self.read(name)
            self.assertEqual(content.count(BEGIN), 1, name)
            self.assertEqual(content.count(END), 1, name)
            self.assertIn("moya check .", content)

    def test_the_block_is_bilingual_and_agent_readable(self):
        self.assertIn("모야", BLOCK)
        self.assertIn("moya check .", BLOCK)
        self.assertIn("--lang ko", BLOCK)
        self.assertTrue(BLOCK.startswith(BEGIN))
        self.assertTrue(BLOCK.strip().endswith(END))

    def test_one_target_at_a_time(self):
        for target, names in TARGET_FILES.items():
            results = init(self.root, target)
            self.assertEqual([result.path for result in results], list(names))

    def test_second_run_changes_nothing(self):
        init(self.root, "all")
        before = {name: self.read(name) for names in TARGET_FILES.values() for name in names}
        results = init(self.root, "all")
        self.assertEqual({result.action for result in results}, {"unchanged"})
        after = {name: self.read(name) for names in TARGET_FILES.values() for name in names}
        self.assertEqual(before, after)

    def test_existing_content_is_preserved(self):
        path = os.path.join(self.root, "AGENTS.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("# House rules\n\nDo not touch production.\n")
        self.assertEqual(write_block(path), "updated")
        content = self.read("AGENTS.md")
        self.assertTrue(content.startswith("# House rules\n\nDo not touch production.\n"))
        self.assertIn(BEGIN, content)

    def test_an_empty_file_becomes_the_block(self):
        path = os.path.join(self.root, "CLAUDE.md")
        open(path, "w", encoding="utf-8").close()
        self.assertEqual(write_block(path), "created")
        self.assertTrue(self.read("CLAUDE.md").startswith(BEGIN))

    def test_a_block_written_without_a_trailing_newline_keeps_one_blank_line(self):
        path = os.path.join(self.root, "AGENTS.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("no newline at the end")
        write_block(path)
        content = self.read("AGENTS.md")
        self.assertTrue(content.startswith("no newline at the end\n\n" + BEGIN), repr(content[:80]))

    def test_an_unknown_target_writes_nothing(self):
        self.assertEqual(init(self.root, "not-an-agent"), [])
        self.assertEqual(os.listdir(self.root), [])

    def test_a_path_cannot_escape_the_project(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(outside, ignore_errors=True))
        target = os.path.join(outside, "AGENTS.md")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("original\n")
        link = os.path.join(self.root, "AGENTS.md")
        os.symlink(target, link)

        results = init(self.root, "codex")
        self.assertEqual([result.action for result in results], ["blocked"])
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "original\n")
        self.assertFalse(os.path.exists(os.path.join(self.root, "README.md")))

    def test_a_symlinked_folder_outside_the_project_is_refused(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(outside, ignore_errors=True))
        os.symlink(outside, os.path.join(self.root, "agent-dir"))
        self.assertEqual(write_block(os.path.join(self.root, "agent-dir", "AGENTS.md"), root=self.root), "blocked")


if __name__ == "__main__":
    unittest.main()
