"""pipeline/build/first_load.py: the gzipped sum of the first paint's data files, and of their overlays in each other
language, and of the scripts main.js imports statically, against the country's budgets (DECISIONS A309, A438)."""

import gzip
import tempfile
import unittest
from pathlib import Path

from pipeline import countries, site
from pipeline.build import first_load
from pipeline.core.paths import ROOT, WEB


class FirstLoadTest(unittest.TestCase):
    @staticmethod
    def es(**fields):
        """Spain without the scripts' budget: the data's lines alone (the scripts' line has its own tests below)."""
        return countries.using("es", first_load_js_gzip=None, **fields)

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
        with self.es(first_load_gzip=total, first_load_overlay_gzip=None, first_load_raw=None):
            (level, msg), = first_load.check(tmp)
        self.assertEqual(level, "PASS")
        for name in site.FIRST_DATA:
            self.assertIn(name, msg)
        with self.es(first_load_gzip=total - 1):
            self.assertEqual(first_load.check(tmp)[0][0], "FAIL")

    def test_the_overlays_have_their_own_budget(self):
        # Only the overlays that exist count: here lenses.en.json and resources.en.json.
        tmp = self.folder()
        for name in ("lenses", "resources"):
            (tmp / f"{name}.en.json").write_bytes(bytes(range(256)) * 4)
        overlays = sum(len(gzip.compress((tmp / f"{n}.en.json").read_bytes(), 9)) for n in ("lenses", "resources"))
        with self.es(first_load_gzip=10**9, first_load_overlay_gzip=overlays, first_load_raw=None):
            (base, _), (level, msg) = first_load.check(tmp)
        self.assertEqual((base, level), ("PASS", "PASS"))
        self.assertTrue(msg.startswith(f"data of the first paint, en overlays: {overlays / 1e3:.0f} kB gzipped"))
        self.assertIn("lenses.en", msg)
        self.assertNotIn("world.en", msg)
        with self.es(first_load_gzip=10**9, first_load_overlay_gzip=overlays - 1, first_load_raw=None):
            self.assertEqual(first_load.check(tmp)[1][0], "FAIL")

    def test_the_unpacked_bytes_have_their_own_budget(self):
        # gzip takes lenses.json from 5 MB to 275 kB; JSON.parse reads the 5 MB.
        tmp = self.folder()
        raw = sum((tmp / f"{n}.json").stat().st_size for n in site.FIRST_DATA)
        with self.es(first_load_gzip=10**9, first_load_overlay_gzip=None, first_load_raw=raw):
            (_, _), (level, msg) = first_load.check(tmp)
        self.assertEqual(level, "PASS")
        self.assertTrue(msg.startswith(f"data of the first paint: {raw / 1e3:.0f} kB unpacked"))
        with self.es(first_load_gzip=10**9, first_load_overlay_gzip=None, first_load_raw=raw - 1):
            self.assertEqual(first_load.check(tmp)[1][0], "FAIL")

    def test_a_missing_file_is_a_note(self):
        tmp = self.folder()
        (tmp / "states.json").unlink()
        with self.es(first_load_gzip=10**9):
            self.assertEqual(first_load.check(tmp), [("NOTE", "data of the first paint: states not built; the budget is not checked")])

    def test_no_budget_no_check(self):
        with countries.using("us"):
            self.assertEqual(first_load.check(self.folder()), [])

    @unittest.skipUnless((ROOT / "sites" / "es" / "data" / "world.json").exists(), "Spain's data is not built")
    def test_spain_is_within_its_budget(self):
        with countries.using("es"):
            self.assertEqual([level for level, _ in first_load.check(ROOT / "sites" / "es" / "data")], ["PASS"] * 4)


class FirstLoadJsTest(unittest.TestCase):
    def site(self) -> Path:
        """main.js → a.js → b.js (and back to a.js, a cycle), with an import() of lazy.js that is not counted."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        files = {"js/main.js": 'import { a } from "./a.js";\nconst lazy = import("./lazy.js");\n',
                 "js/a.js": 'export * from "./sub/b.js";\nexport const a = 1;\n',
                 "js/sub/b.js": "import '../a.js';\n// import x from './nowhere.js'\nexport const b = 2;\n",
                 "js/lazy.js": "export const lazy = 3;\n" * 50}
        for rel, text in files.items():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(text)
        return tmp

    def test_the_static_graph_and_its_gzipped_sum(self):
        tmp = self.site()
        total = sum(len(gzip.compress((tmp / rel).read_bytes(), 9)) for rel in ("js/main.js", "js/a.js", "js/sub/b.js"))
        level, msg = first_load.js_line(tmp, total)
        self.assertEqual(level, "PASS")
        self.assertTrue(msg.startswith(f"scripts of the first load: 3 modules, {total / 1e3:.0f} kB gzipped"), msg)
        self.assertNotIn("lazy", msg)
        self.assertEqual(first_load.js_line(tmp, total - 1)[0], "FAIL")

    def test_check_starts_with_the_scripts(self):
        with countries.using("es", first_load_js_gzip=10**9, first_load_gzip=None):
            (level, msg), = first_load.check(ROOT / "sites" / "es" / "data")
        self.assertEqual(level, "PASS")
        self.assertIn("main.js", msg)

    def test_spains_scripts_are_within_their_budget(self):
        with countries.using("es"):
            level, msg = first_load.js_line(WEB, countries.active().first_load_js_gzip)
        self.assertEqual(level, "PASS", msg)


if __name__ == "__main__":
    unittest.main()
