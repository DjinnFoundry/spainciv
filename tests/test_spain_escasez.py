"""Water scarcity on the hexes (build/spain_escasez.py, DECISIONS E417, E418): the hex rule, the runs, the split units,
the null areas and what check() catches, on small synthetic data; and the built file of Spain."""

import copy
import json
import unittest

from pipeline.build import spain_escasez as E
from pipeline.core.paths import ROOT

ES = ROOT / "sites/es/data"


def unit(code, scenario, hexes=0, parts=None):
    u = {"code": code, "name": code, "district": code[:5], "km2": 10, "hexes": hexes, "land_hexes": hexes or 1,
         "scenario": scenario, "index": [None] * len(scenario)}
    if parts:
        u["parts"] = parts
    return u


def doc():
    months = ["2026-09", "2026-10"]
    parts = [{"code": "ES020_0301", "name": "Tuerto", "from": "2026-09", "scenario": "23", "index": [1, 2]},
             {"code": "ES020_0302", "name": "Órbigo", "from": "2026-09", "scenario": "01", "index": [3, 4]}]
    return {"months": months, "categories": [{"id": c[0]} for c in E.CATEGORIES],
            "units": [unit("ES010_06", "33", 2), unit("ES020_03", "23", 1, parts), unit("ES030_01", "22", 1)],
            "cell_unit": [[0, 2, 0], [3, 1, 1], [4, 1, 2]], "land_in_polygons": 5}


OWNER = [0, 0, -1, 0, 0, 0]


class HexRuleTest(unittest.TestCase):
    def test_the_largest_unit_paints_a_hex_when_it_holds_half_its_land(self):
        cells = [{0: 60.0, 1: 30.0, 2: 10.0}, {0: 40.0, 1: 45.0, 2: 5.0}]
        land = [100.0, 100.0, 100.0, 0.0]
        unit_of, touched, in_polygons = E.assign(cells, land, {})
        self.assertEqual(unit_of, [0, None, None, None])  # hex 1: 45 km² is under half its land
        self.assertEqual(in_polygons, 3)
        self.assertEqual(touched[0], 3)

    def test_a_city_takes_its_hexes(self):
        unit_of, touched, _ = E.assign([{}], [10.0, 10.0], {0: [1]})
        self.assertEqual(unit_of, [None, 0])
        self.assertEqual(touched[0], 1)

    def test_runs_round_trip(self):
        values = [None, 3, 3, None, 1, 1, 2]
        self.assertEqual(E.runs(values), [[1, 2, 3], [4, 2, 1], [6, 1, 2]])
        self.assertEqual(E.unruns(E.runs(values), len(values)), values)

    def test_null_areas_name_their_agencies(self):
        provinces = [p for *_, ps in E.EXCLUDED for p in ps]
        self.assertEqual(len(provinces), len(set(provinces)))
        self.assertIn("08", provinces)
        self.assertNotIn("28", provinces)


class CheckTest(unittest.TestCase):
    def fails(self, d, owner=OWNER):
        return [m for level, m in E.check_doc(d, owner) if level == "FAIL"]

    def test_a_good_doc_passes(self):
        old = E.ANCHOR
        E.ANCHOR = ("2026-10", 2, 1)  # Limia and Tuerto in Emergencia, ES030_01 in Alerta
        try:
            self.assertEqual(self.fails(doc()), [])
        finally:
            E.ANCHOR = old

    def test_the_anchor_month_must_give_the_memorias_counts(self):
        self.assertTrue(any("memoria" in m for m in self.fails(doc())))

    def test_a_hex_off_its_units_count_fails(self):
        d = doc()
        d["cell_unit"][0] = [0, 1, 0]
        self.assertTrue(any("not their runs" in m for m in self.fails(d)))

    def test_a_unit_off_land_fails(self):
        d = doc()
        d["cell_unit"].append([2, 1, 0])
        d["units"][0]["hexes"] = 3
        self.assertTrue(any("off land" in m for m in self.fails(d)))

    def test_a_split_unit_must_be_its_worst_part(self):
        d = doc()
        d["units"][1]["scenario"] = "13"
        self.assertTrue(any("most severe" in m for m in self.fails(d)))

    def test_low_coverage_fails(self):
        d = doc()
        d["land_in_polygons"] = 50
        self.assertTrue(any("under" in m for m in self.fails(d)))

    def test_a_scenario_outside_the_four_fails(self):
        d = doc()
        d["units"][2]["scenario"] = "24"
        self.assertTrue(any("outside 0-3" in m for m in self.fails(d)))

    def test_overlapping_units_fail(self):
        square = lambda x: [[[x, 0.0], [x + 10, 0.0], [x + 10, 10.0], [x, 10.0], [x, 0.0]]]
        units = [{"code": "A", "rings": square(0)}, {"code": "B", "rings": square(5)}, {"code": "C", "rings": square(15)}]
        found = E.overlaps(units, lambda x, y: (x, y))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("A and B"))

    def test_counts_take_the_parts_where_they_have_a_scenario(self):
        d = doc()
        self.assertEqual(E.counts(d["units"], d["months"], "2026-10"), (2, 1))
        self.assertEqual(E.counts(d["units"], d["months"], "2026-09"), (1, 2))


@unittest.skipUnless((ES / "escasez.json").exists(), "escasez.json not built")
class BuiltTest(unittest.TestCase):
    def test_spains_file_passes_its_check(self):
        d = json.loads((ES / "escasez.json").read_text())
        owner = json.loads((ES / "world.json").read_text())["owner"]
        self.assertEqual([m for level, m in E.check_doc(copy.deepcopy(d), owner) if level == "FAIL"], [])
        self.assertEqual(E.counts(d["units"], d["months"], "2026-10"), (8, 13))


if __name__ == "__main__":
    unittest.main()
