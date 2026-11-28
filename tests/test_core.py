"""Tests for the ShredIt core. Run with: python -m pytest -q"""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from shredit import core
from shredit.core import ShredOptions


class BaseCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "secret.txt"
        self.target.write_bytes(b"TOP SECRET DATA " * 100)
        self.original = self.target.read_bytes()

    def tearDown(self):
        self._tmp.cleanup()


class PlanTests(BaseCase):
    def test_plan_of_a_single_file(self):
        items = core.plan_shred(self.target)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].kind, "file")
        self.assertEqual(items[0].size, len(self.original))

    def test_plan_records_the_hash(self):
        items = core.plan_shred(self.target)
        expected = hashlib.sha256(self.original).hexdigest()
        self.assertEqual(items[0].sha256_before, expected)

    def test_plan_of_a_folder(self):
        folder = self.root / "docs"
        folder.mkdir()
        (folder / "a.txt").write_bytes(b"a")
        (folder / "sub").mkdir()
        (folder / "sub" / "b.txt").write_bytes(b"b")
        items = core.plan_shred(folder)
        files = [i for i in items if i.kind == "file"]
        folders = [i for i in items if i.kind == "dir"]
        self.assertEqual(len(files), 2)
        self.assertEqual(len(folders), 2)

    def test_folders_come_after_files(self):
        folder = self.root / "docs"
        folder.mkdir()
        (folder / "a.txt").write_bytes(b"a")
        items = core.plan_shred(folder)
        kinds = [i.kind for i in items]
        self.assertEqual(kinds.index("file"), 0)
        self.assertEqual(kinds[-1], "dir")

    def test_missing_target(self):
        with self.assertRaises(FileNotFoundError):
            core.plan_shred(self.root / "nope.txt")

    def test_zero_passes_is_rejected(self):
        with self.assertRaises(ValueError):
            core.plan_shred(self.target, ShredOptions(passes=0))

    def test_hidden_files_are_skipped(self):
        hidden = self.root / ".secret"
        hidden.write_bytes(b"x")
        items = core.plan_shred(self.root)
        names = [i.path.name for i in items]
        self.assertNotIn(".secret", names)
        items = core.plan_shred(self.root, ShredOptions(include_hidden=True))
        names = [i.path.name for i in items]
        self.assertIn(".secret", names)


class ShredTests(BaseCase):
    def test_file_is_overwritten_and_removed(self):
        items = core.plan_shred(self.target)
        summary, audit = core.execute_shred(items)
        self.assertEqual(summary.get("shredded", 0), 1)
        self.assertFalse(self.target.exists())
        self.assertTrue(audit is not None and audit.exists())

    def test_content_is_really_overwritten(self):
        options = ShredOptions(delete_after=False, passes=1, zero_pass=False)
        items = core.plan_shred(self.target, options)
        core.execute_shred(items, options)
        self.assertTrue(self.target.exists())
        new_data = self.target.read_bytes()
        self.assertEqual(len(new_data), len(self.original))
        self.assertNotEqual(new_data, self.original)

    def test_zero_pass_leaves_only_zero_bytes(self):
        options = ShredOptions(delete_after=False, passes=1, zero_pass=True)
        # one random pass, then the zero pass -> the file ends up all zeros
        items = core.plan_shred(self.target, options)
        core.execute_shred(items, options)
        self.assertEqual(set(self.target.read_bytes()), {0})

    def test_shred_file_reports_bytes_written(self):
        written, digest = core.shred_file(self.target, passes=2, zero_pass=False,
                                          delete_after=False)
        self.assertEqual(written, len(self.original) * 2)
        self.assertEqual(len(digest), 64)

    def test_rename_before_delete_leaves_no_trace(self):
        items = core.plan_shred(self.target)
        core.execute_shred(items)
        leftovers = [p.name for p in self.root.iterdir()]
        self.assertEqual(leftovers, [])

    def test_folder_is_wiped_empty(self):
        folder = self.root / "docs"
        folder.mkdir()
        (folder / "a.txt").write_bytes(b"a")
        (folder / "sub").mkdir()
        (folder / "sub" / "b.txt").write_bytes(b"b")
        items = core.plan_shred(folder)
        summary, _ = core.execute_shred(items)
        self.assertEqual(summary.get("shredded", 0), 4)   # 2 files + 2 folders
        self.assertFalse(folder.exists())

    def test_dry_run_changes_nothing(self):
        items = core.plan_shred(self.target)
        summary, audit = core.execute_shred(items, dry_run=True)
        self.assertIsNone(audit)
        self.assertTrue(self.target.exists())
        self.assertEqual(self.target.read_bytes(), self.original)

    def test_audit_log_is_written(self):
        items = core.plan_shred(self.target)
        summary, audit = core.execute_shred(items)
        import json
        data = json.loads(audit.read_text(encoding="utf-8"))
        self.assertEqual(data["app"], "ShredIt")
        self.assertEqual(len(data["items"]), 1)
        self.assertIn("irreversible", data["note"])

    def test_missing_file_is_skipped(self):
        items = core.plan_shred(self.target)
        self.target.unlink()
        summary, _ = core.execute_shred(items)
        self.assertEqual(summary.get("skipped", 0), 1)


class HelperTests(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(core.human_size(0), "0 B")
        self.assertEqual(core.human_size(1024), "1.0 KB")

    def test_estimate_time(self):
        options = ShredOptions(passes=1, zero_pass=False)
        items = [core.ShredItem(path=Path("x"), kind="file", size=100 * 1024 * 1024)]
        self.assertGreater(core.estimate_time(items, options), 0)

    def test_version(self):
        self.assertEqual(core.VERSION, "1.0.0")
        self.assertIn("shredit", core.PROJECT_URL)


if __name__ == "__main__":
    unittest.main()
