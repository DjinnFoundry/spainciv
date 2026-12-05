"""tests/par.py, the parallel runner: which modules --since picks, which files count as changed, and the skip count."""
from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()
