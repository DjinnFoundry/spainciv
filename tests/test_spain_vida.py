"""vida.json and its province files (pipeline/build/spain_vida.py; DECISIONS A355, E665): the doc's shape, the integer
encoding and its way back, the build's check, and that only Spain builds them."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline.build import builders_for, spain_vida as B
from pipeline.core.lang import Text
from pipeline.core.paths import ROOT
from tests.test_ine_vida import FIXTURES, process

SITE = ROOT / "sites" / "es" / "data"


class MakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = process(FIXTURES)
        # The interim as the builder reads it: saved as JSON, so years are strings.
        cls.data = json.loads(json.dumps(data))
        cls.doc, cls.files = B.make({"data": cls.data})

    def test_doc_shape(self):
        d = self.doc
        self.assertEqual((d["version"], d["source"], d["first"], d["last"], d["folder"]), (1, "ine_vida", 1985, 1987, "vida"))
        self.assertEqual(d["provinces"], ["02", "51"])
        self.assertEqual(d["filled"], {"02": [1986]})
        self.assertEqual(d["ages"], {"mar": [14, 60], "fer": [15, 49]})
        self.assertIsInstance(d["vintage"], Text)
        self.assertEqual(d["tables"]["mortality_1991"]["url"], "https://www.ine.es/jaxiT3/Tabla.htm?t=27155")
        self.assertTrue(all(isinstance(t["title"], Text) for t in d["tables"].values()))

    def test_one_numbers_file_per_province(self):
        self.assertEqual(sorted(self.files), ["02", "51"])
        f = self.files["51"]
        self.assertEqual(sorted(f), ["fer", "ind", "mar", "mort"])
        self.assertEqual([len(f["mar"]["f"]), len(f["fer"]["4"]), len(f["mort"]["m"])], [3, 3, 3])
        self.assertEqual([len(f["mar"]["f"][0]), len(f["fer"]["1"][0])], [47, 35])
        self.assertTrue(all(isinstance(v, int) for row in f["mar"]["m"] for v in row))

    def test_encoding_round_trip(self):
        p, f = self.data["provinces"]["02"], self.files["02"]
        for k, rates in enumerate(f["fer"]["2"]):
            src = p["fer"]["2"][str(1985 + k)]
            self.assertTrue(all(abs(v / B.RATE_SCALE - x) <= 0.5 / B.RATE_SCALE for v, x in zip(rates, src)))
        row, src = f["mort"]["f"][1], p["mort"]["f"]["1986"]
        self.assertEqual(len(row), len(src["q"]) + 1)
        self.assertAlmostEqual(row[-1] / B.Q_SCALE, src["m"] / 1000, places=6)
        self.assertAlmostEqual(f["ind"]["e0"]["f"][0] / B.RATE_SCALE, p["mort"]["f"]["1985"]["e0"], delta=0.005)
        self.assertIsNone(f["ind"]["mat_age"]["1"][1])  # INE has no 1986 order figure for Albacete


class CheckTest(unittest.TestCase):
    def copy(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copy(SITE / B.FILE, tmp)
        shutil.copy(SITE / "world.json", tmp)
        shutil.copytree(SITE / B.FOLDER, tmp / B.FOLDER)
        return tmp

    def levels(self, web: Path) -> set[str]:
        return {level for level, _ in B.check(web)}

    @unittest.skipUnless((SITE / B.FILE).exists(), "Spain's vida.json is not built")
    def test_the_built_files_pass(self):
        out = B.check(SITE)
        self.assertNotIn("FAIL", {level for level, _ in out}, out)
        self.assertIn("PASS", {level for level, _ in out})

    @unittest.skipUnless((SITE / B.FILE).exists(), "Spain's vida.json is not built")
    def test_missing_extra_and_tampered_files_fail(self):
        web = self.copy()
        (web / B.FOLDER / "49.json").unlink()
        self.assertIn("FAIL", self.levels(web))
        web = self.copy()
        shutil.copy(web / B.FOLDER / "49.json", web / B.FOLDER / "99.json")
        self.assertIn("FAIL", self.levels(web))
        web = self.copy()
        f = json.loads((web / B.FOLDER / "49.json").read_text())
        f["mar"]["f"][10] = [v * 2 for v in f["mar"]["f"][10]]
        (web / B.FOLDER / "49.json").write_text(json.dumps(f))
        self.assertIn("FAIL", self.levels(web))
        web = self.copy()
        f = json.loads((web / B.FOLDER / "49.json").read_text())
        f["mort"]["m"].pop()  # a year short
        (web / B.FOLDER / "49.json").write_text(json.dumps(f))
        self.assertIn("FAIL", self.levels(web))

    def test_the_us_site_has_nothing_to_check(self):
        self.assertEqual(B.check(ROOT / "web" / "data"), [])


class CountriesTest(unittest.TestCase):
    def test_only_spain_builds_it(self):
        self.assertEqual(B.COUNTRIES, ("es",))
        self.assertIn("spain_vida", builders_for("es"))
        self.assertNotIn("spain_vida", builders_for("us"))


if __name__ == "__main__":
    unittest.main()
