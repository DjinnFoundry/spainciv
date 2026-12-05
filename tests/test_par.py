"""tests/par.py, the parallel runner: which modules --since picks, which files count as changed, and the skip count."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import par


class Affected(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mods = par.modules()

    def test_a_short_named_module_selects_the_tests_that_import_it(self):
        # ine.py's stem has 3 letters, too short for the text match; the import graph finds its users.
        picked = par.affected(self.mods, ["pipeline/sources/es/ine.py"])
        self.assertIn("test_ine_dirce", picked)  # imports pipeline.sources.es.ine directly
        self.assertIn("test_countries", picked)

    def test_imports_are_followed_through_other_pipeline_modules(self):
        # geo.py is reached only through ine_dirce and the modules it imports in turn.
        self.assertIn("test_ine_dirce", par.affected(self.mods, ["pipeline/core/geo.py"]))

    def test_an_unrelated_python_file_selects_nothing_through_imports(self):
        picked = par.affected(self.mods, ["pipeline/sources/es/no_such_module_xyz.py"])
        self.assertNotIn("test_ine_dirce", picked)
        self.assertNotIn("test_countries", picked)

    def test_a_changed_test_module_is_picked(self):
        self.assertIn("test_par", par.affected(self.mods, ["tests/test_par.py"]))


class ChangedSince(unittest.TestCase):
    def test_new_untracked_files_count_as_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)  # noqa: E731
            git("init", "-q")
            git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
            (root / ".gitignore").write_text("ignored.py\n")
            (root / "new_test.py").write_text("")
            (root / "ignored.py").write_text("")
            with mock.patch.object(par, "ROOT", root):
                changed = par.changed_since("HEAD")
        self.assertIn("new_test.py", changed)
        self.assertNotIn("ignored.py", changed)


class Summary(unittest.TestCase):
    def test_skips_on_a_passing_module(self):
        out = "....s.s\n------\nRan 21 tests in 8.581s\n\nOK (skipped=6)\n"
        self.assertEqual(par.summary(out), ("21 tests in 8.581s", 21, 6))

    def test_skips_on_a_failing_module(self):
        out = "Ran 4 tests in 0.1s\n\nFAILED (failures=1, skipped=2)\n"
        self.assertEqual(par.summary(out)[1:], (4, 2))

    def test_no_skips(self):
        self.assertEqual(par.summary("Ran 3 tests in 0.0s\n\nOK\n")[1:], (3, 0))

    def test_output_without_a_ran_line(self):
        self.assertEqual(par.summary("ImportError: boom\n"), ("?", 0, 0))


if __name__ == "__main__":
    unittest.main()
