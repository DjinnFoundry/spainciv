"""The Camino Francés as built for Spain (sites/es/data/camino.json, pipeline/build/spain_camino.py; DECISIONS E405,
E406): the 33 FEAACS stages, their hexes chained from Navarra to Santiago, and the build's own check."""

import json
import unittest

from pipeline.build import spain_camino as C
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data"


class CaminoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "camino.json").read_text(encoding="utf-8"))
        world = json.loads((DATA / "world.json").read_text(encoding="utf-8"))
        g = world["grid"]
        cls.grid, cls.owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
        cls.stages = cls.doc["stages"]

    def test_thirty_three_stages_and_the_federation_s_km(self):
        self.assertEqual(len(self.stages), 33)
        self.assertEqual([s["n"] for s in self.stages], list(range(1, 34)))
        self.assertEqual(self.doc["km"], 773.73)
        self.assertAlmostEqual(sum(s["km"] for s in self.stages), 773.73, places=2)
        self.assertEqual(self.stages[0]["from"], "Saint Jean Pied de Port")
        self.assertEqual(self.stages[-1]["to"], "Santiago de Compostela")

    def test_hexes_are_chained_neighbours_from_stage_to_stage(self):
        prev = None
        for s in self.stages:
            cells = s["cells"]
            self.assertTrue(cells, s["n"])
            for a, b in zip(cells, cells[1:]):
                self.assertIn(b, self.grid.neighbours(a), s["n"])
            if prev is not None:
                self.assertTrue(cells[0] == prev or cells[0] in self.grid.neighbours(prev), s["n"])
            prev = cells[-1]

    def test_every_end_is_a_land_hex(self):
        for s in self.stages:
            self.assertGreaterEqual(self.owner[s["end"]], 0, s["n"])
            self.assertTrue(all(self.owner[c] >= 0 for c in s["cells"]), s["n"])

    def test_it_starts_in_navarra_and_ends_in_santiago(self):
        self.assertEqual(self.stages[0]["province"], "31")
        self.assertEqual(self.stages[-1]["municipality"], "15078")
        self.assertEqual(self.stages[-1]["province"], "15")

    def test_names_as_the_source_writes_them(self):
        self.assertEqual(self.stages[16]["to"], "El Burgo Ranero")
        self.assertEqual(self.stages[17]["from"], "El Burgo Raneros")

    def test_only_the_retraced_stage_has_a_measured_length(self):
        self.assertEqual([s["n"] for s in self.stages if "line_km" in s], [33])
        self.assertLess(self.stages[-1]["line_km"], self.stages[-1]["km"])

    def test_the_build_check_passes(self):
        self.assertEqual([m for level, m in C.check(DATA) if level == "FAIL"], [])


if __name__ == "__main__":
    unittest.main()
