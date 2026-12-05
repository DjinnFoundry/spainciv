"""pipeline/build/first_load.py: the gzipped sum of the first paint's data files, and of their overlays in each other
language, against the country's budgets (DECISIONS A309)."""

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
        with countries.using("es", first_load_gzip=total, first_load_overlay_gzip=None, first_load_raw=None):
            (level, msg), = first_load.check(tmp)
        self.assertEqual(level, "PASS")
        for name in site.FIRST_DATA:
            self.assertIn(name, msg)
        with countries.using("es", first_load_gzip=total - 1):
            self.assertEqual(first_load.check(tmp)[0][0], "FAIL")

    def test_the_overlays_have_their_own_budget(self):
        # Only the overlays that exist count: here lenses.en.json and sources.en.json.
        tmp = self.folder()
        for name in ("lenses", "sources"):
            (tmp / f"{name}.en.json").write_bytes(bytes(range(256)) * 4)
        overlays = sum(len(gzip.compress((tmp / f"{n}.en.json").read_bytes(), 9)) for n in ("lenses", "sources"))
        with countries.using("es", first_load_gzip=10**9, first_load_overlay_gzip=overlays, first_load_raw=None):
            (base, _), (level, msg) = first_load.check(tmp)
        self.assertEqual((base, level), ("PASS", "PASS"))
        self.assertTrue(msg.startswith(f"data of the first paint, en overlays: {overlays / 1e3:.0f} kB gzipped"))
        self.assertIn("lenses.en", msg)
        self.assertNotIn("world.en", msg)
        with countries.using("es", first_load_gzip=10**9, first_load_overlay_gzip=overlays - 1, first_load_raw=None):
            self.assertEqual(first_load.check(tmp)[1][0], "FAIL")

    def test_the_unpacked_bytes_have_their_own_budget(self):
        # gzip takes lenses.json from 5 MB to 275 kB; JSON.parse reads the 5 MB.
        tmp = self.folder()
        raw = sum((tmp / f"{n}.json").stat().st_size for n in site.FIRST_DATA)
        with countries.using("es", first_load_gzip=10**9, first_load_overlay_gzip=None, first_load_raw=raw):
            (_, _), (level, msg) = first_load.check(tmp)
        self.assertEqual(level, "PASS")
        self.assertTrue(msg.startswith(f"data of the first paint: {raw / 1e3:.0f} kB unpacked"))
        with countries.using("es", first_load_gzip=10**9, first_load_overlay_gzip=None, first_load_raw=raw - 1):
            self.assertEqual(first_load.check(tmp)[1][0], "FAIL")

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
            self.assertEqual([level for level, _ in first_load.check(ROOT / "sites" / "es" / "data")], ["PASS"] * 3)


if __name__ == "__main__":
    unittest.main()
