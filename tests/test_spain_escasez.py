"""Water scarcity on the hexes (build/spain_escasez.py, DECISIONS E417, E418): the hex rule, the runs, the split units,
the null areas and what check() catches, on small synthetic data; and the built file of Spain."""

import copy
import json
import unittest

from pipeline.build import spain_escasez as E
from pipeline.core.paths import ROOT

ES = ROOT / "sites/es/data"


def unit(code, scenario, hexes=0, parts=None):
    u = {"code": code, "names": {"2026": code}, "district": code[:5], "km2": 10, "hexes": hexes, "land_hexes": hexes or 1,
         "scenario": scenario, "index": [None] * len(scenario)}
    if parts:
        u["parts"] = parts
    return u


def doc():
    months = ["2026-09", "2026-10"]
    parts = [{"code": "ES020_0301", "name": "Tuerto", "from": "2026-09", "scenario": "23", "index": [1, 2]},
             {"code": "ES020_0302", "name": "Órbigo", "from": "2026-09", "scenario": "01", "index": [3, 4]}]
    return {"months": months, "plans": ["2026", "2026"], "categories": [{"id": c[0]} for c in E.CATEGORIES],
            "units": [unit("ES010_06", "33", 2), unit("ES020_03", "23", 1, parts), unit("ES030_01", "22", 1)],
            "cell_unit": [[0, 2, 0], [3, 1, 1], [4, 1, 2]], "land_in_polygons": 5, "outside": [[5, 1]]}


OWNER = [0, 0, -1, 0, 0, 0]


class HexRuleTest(unittest.TestCase):
    def test_the_largest_unit_paints_a_hex_when_the_units_hold_half_its_land(self):
        cells = [{0: 60.0, 1: 30.0, 2: 10.0}, {0: 40.0, 1: 45.0, 2: 5.0}]
        land = [100.0, 100.0, 100.0, 0.0]
        cells = [{**c, 4: 1.0} if k == 0 else c for k, c in enumerate(cells)] + [{}]
        land = [100.0, 100.0, 100.0, 0.0, 100.0, 100.0]
        unit_of, touched, in_polygons, outside = E.assign(cells, land, {})
        # hex 1: unit 1 has 45 km², under half, but the two hold 75; hexes 2 and 4: the units hold under half
        self.assertEqual(unit_of, [0, 1, None, None, None, None])
        self.assertEqual(in_polygons, 4)
        self.assertEqual(touched[0], 4)
        # only land no polygon touches is outside: not hexes 2 and 4 (touched, null by the half rule), not the sea
        self.assertEqual(outside, [None, None, None, None, None, True])

    def test_ciudad_real_takes_vicario_though_no_unit_holds_half(self):
        # hex 12622 (Ciudad Real): 86.6 km² of land; Vicario 33.4, Mancha Occidental 21.3, Guadiana-Los Montes 20.8,
        # Jabalón-Azuer 10.7. Before the plurality rule it was null and read «no data in the national report».
        cells = [{0: 21.3}, {0: 33.4}, {0: 20.8}, {0: 10.7}]
        unit_of, _, _, outside = E.assign(cells, [86.6], {})
        self.assertEqual(unit_of, [1])
        self.assertEqual(outside, [None])

    def test_a_city_takes_its_hexes(self):
        unit_of, touched, _, outside = E.assign([{}], [10.0, 10.0], {0: [1]})
        self.assertEqual(unit_of, [None, 0])
        self.assertEqual(touched[0], 1)
        self.assertEqual(outside, [True, None])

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
    MEMORIA = {"2026-10": (2, 1), "2026-09": (1, None)}  # Limia and Tuerto in Emergencia, ES030_01 in Alerta

    def fails(self, d, owner=OWNER, memoria=MEMORIA):
        return [m for level, m in E.check_doc(d, owner, memoria=memoria) if level == "FAIL"]

    def test_a_good_doc_passes(self):
        self.assertEqual(self.fails(doc()), [])

    def test_the_memorias_counts_must_match(self):
        self.assertTrue(any("memoria" in m for m in self.fails(doc(), memoria={"2026-10": (8, 13)})))
        self.assertTrue(any("2026-09" in m for m in self.fails(doc(), memoria={"2026-09": (2, None)})))

    def test_a_part_before_the_2026_plans_fails(self):
        d = doc()
        d["plans"] = ["2018", "2026"]
        self.assertTrue(any("before the 2026 plans" in m for m in self.fails(d)))

    def test_an_outside_hex_with_a_unit_fails(self):
        d = doc()
        d["outside"] = [[0, 1]]
        self.assertTrue(any("outside every polygon" in m for m in self.fails(d)))

    def test_a_hex_off_its_units_count_fails(self):
        d = doc()
        d["cell_unit"][0] = [0, 1, 0]
        self.assertTrue(any("not their runs" in m for m in self.fails(d)))

    def test_a_unit_off_land_fails(self):
        d = doc()
        d["cell_unit"].append([2, 1, 0])
        d["units"][0]["hexes"] = 3
        self.assertTrue(any("off land" in m for m in self.fails(d)))

    def test_a_unit_on_no_land_hex_is_named_explained_or_not(self):
        d = doc()
        d["units"][2]["land_hexes"] = 0
        self.assertTrue(any("not in EXPLAINED: ['ES030_01 (ES030_01)']" in m for m in self.fails(d)))
        E.EXPLAINED["ES030_01"] = "a test"
        try:
            notes = [m for level, m in E.check_doc(d, OWNER, memoria=self.MEMORIA) if level == "NOTE"]
            self.assertEqual(notes, ["escasez.json: ES030_01 (ES030_01) on no land hex: a test"])
            self.assertEqual(self.fails(d), [])
        finally:
            del E.EXPLAINED["ES030_01"]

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
        self.assertEqual(E.counts(d, "2026-10"), (2, 1))
        self.assertEqual(E.counts(d, "2026-09"), (1, 2))

    def test_names_follow_the_plan_in_force(self):
        u = {"names": {"2018": "Tajo Medio", "2026": "Eje del Tajo hasta Azután"}, "scenario": "00"}
        self.assertEqual(E.printed(u, 0, "2018"), [("Tajo Medio", "0")])
        self.assertEqual(E.printed(u, 1, "2026"), [("Eje del Tajo hasta Azután", "0")])
        self.assertEqual(E.name_in({"names": {"2018": "Trasvase ATS"}}, "2026"), "Trasvase ATS")


@unittest.skipUnless((ES / "escasez.json").exists(), "escasez.json not built")
class BuiltTest(unittest.TestCase):
    def test_spains_file_passes_its_check(self):
        d = json.loads((ES / "escasez.json").read_text())
        owner = json.loads((ES / "world.json").read_text())["owner"]
        self.assertEqual([m for level, m in E.check_doc(copy.deepcopy(d), owner) if level == "FAIL"], [])
        self.assertEqual(E.counts(d, "2026-10"), (8, 13))
        self.assertEqual(E.counts(d, "2026-09")[0], 6)  # the memoria of November 2026: «se mantienen»
        self.assertEqual(E.counts(d, "2026-05"), (1, 1))  # the last month of the 2018 plans (June 2026 report)
        k = d["months"].index("2025-11")  # the 2018 units until May 2026: 128 of them, none split yet
        self.assertEqual(sum(1 for u in d["units"] if u["scenario"][k] != "-"), 128)
        self.assertTrue(all(p["from"] == "2026-06" for u in d["units"] for p in u.get("parts", [])))
        vicario = E.unruns(d["cell_unit"], len(owner))[12622]  # Ciudad Real: its supply, by the plurality rule
        self.assertEqual(d["units"][vicario]["names"]["2026"], "Vicario")
        tajo = next(u for u in d["units"] if u["code"] == "ES030_07")
        self.assertEqual(tajo["names"], {"2018": "Tajo Medio", "2026": "Eje del Tajo hasta Azután"})


if __name__ == "__main__":
    unittest.main()
