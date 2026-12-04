"""pipeline/build/first_load.py: the gzipped sum of the first paint's data files against the country's budget
(DECISIONS A309)."""

import gzip
import tempfile
import unittest
from pathlib import Path

from pipeline import countries, site
from pipeline.build import first_load
from pipeline.core.paths import ROOT


class FirstLoadTest(unittest.TestCase):
    def folder(self, size: int = 100) -> Path:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in site.FIRST_DATA:
            (tmp / f"{name}.json").write_bytes(bytes(range(256)) * (size // 256 + 1))  # barely compressible
        return tmp

    def gz(self, folder: Path) -> int:
        return sum(len(gzip.compress((folder / f"{n}.json").read_bytes(), 9)) for n in site.FIRST_DATA)

    def test_within_and_over_the_budget(self):
        tmp = self.folder()
        total = self.gz(tmp)
        with countries.using("es", first_load_gzip=total):
            (level, msg), = first_load.check(tmp)
        self.assertEqual(level, "PASS")
        for name in site.FIRST_DATA:
            self.assertIn(name, msg)
        with countries.using("es", first_load_gzip=total - 1):
            self.assertEqual(first_load.check(tmp)[0][0], "FAIL")

    def test_a_missing_file_is_a_note(self):
        tmp = self.folder()
        (tmp / "sources.json").unlink()
        with countries.using("es", first_load_gzip=10**9):
            self.assertEqual(first_load.check(tmp), [("NOTE", "data of the first paint: sources not built; the budget is not checked")])

    def test_no_budget_no_check(self):
        with countries.using("us"):
            self.assertEqual(first_load.check(self.folder()), [])

    @unittest.skipUnless((ROOT / "sites" / "es" / "data" / "world.json").exists(), "Spain's data is not built")
    def test_spain_is_within_its_budget(self):
        with countries.using("es"):
            self.assertEqual(first_load.check(ROOT / "sites" / "es" / "data")[0][0], "PASS")


if __name__ == "__main__":
    unittest.main()
