"""The Camino Francés source (pipeline/sources/es/caminos_santiago.py, DECISIONS E405, F156): what is kept, how each
stage is oriented, and the checks that stop the processing, on a small fixture."""

import copy
import json
import unittest

from pipeline.core.paths import ROOT
from pipeline.sources.es import caminos_santiago as C

FIXTURE = ROOT / "tests" / "fixtures" / "caminos_santiago" / "mini.geojson"


def features():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["features"]


def by_id(fs, camino, etapa):
    return next(f for f in fs if f["properties"]["id_camino"] == camino and f["properties"]["id_etapa"] == etapa)


class MainStagesTest(unittest.TestCase):
    def test_keeps_the_main_stages_in_order_and_drops_variants_and_the_aragonese_branch(self):
        got = C.main_stages(features(), stages=3)
        self.assertEqual([s["id"] for s in got], ["ES01a01a", "ES01c05a", "ES01c33a"])
        self.assertEqual([s["km"] for s in got], [8.2, 8.2, 8.1])

    def test_a_reversed_stage_is_oriented_by_chaining(self):
        a, b, c = C.main_stages(features(), stages=3)
        self.assertEqual(b["line"][0], a["line"][-1])
        self.assertEqual(b["line"][-1], [-2.0, 43.0])
        self.assertEqual(c["line"][0], b["line"][-1])

    def test_a_multilinestring_becomes_one_line(self):
        c = C.main_stages(features(), stages=3)[-1]
        self.assertEqual(c["line"], [[-2.0, 43.0], [-1.95, 43.0], [-1.9, 43.0]])
        self.assertFalse(c["retraced"])

    def test_a_gap_over_half_a_km_fails(self):
        fs = features()
        by_id(fs, "ES01c", "33a")["geometry"]["coordinates"][0][0] = [-1.99, 43.0]  # about 0.8 km off
        with self.assertRaisesRegex(RuntimeError, "ES01c33a: starts"):
            C.main_stages(fs, stages=3)

    def test_a_line_that_retraces_itself_is_cut_where_the_previous_stage_ends(self):
        fs = features()
        # Starts far away, passes through the previous end (-2.0, 43.0), and comes back over itself.
        by_id(fs, "ES01c", "33a")["geometry"] = {"type": "LineString", "coordinates": [
            [-1.9, 43.0], [-1.95, 43.0], [-2.0, 43.0], [-1.97, 43.0005], [-1.96, 43.0]]}
        c = C.main_stages(fs, stages=3)[-1]
        self.assertTrue(c["retraced"])
        self.assertEqual(c["line"], [[-2.0, 43.0], [-1.95, 43.0], [-1.9, 43.0]])

    def test_a_km_sum_off_its_road_length_fails(self):
        fs = features()
        by_id(fs, "ES01c", "33a")["properties"]["longitud_etapa"] = 8.3
        with self.assertRaisesRegex(RuntimeError, "ES01c: the stages add up"):
            C.main_stages(fs, stages=3)

    def test_a_wrong_number_of_stages_fails(self):
        with self.assertRaisesRegex(RuntimeError, "3 main stages"):
            C.main_stages(features())


class NameTest(unittest.TestCase):
    def test_splits_at_the_one_hyphen_outside_parentheses(self):
        self.assertEqual(C.split_name("Pedrouzo (Arca-O Pino)-Santiago de Compostela"),
                         ("Pedrouzo (Arca-O Pino)", "Santiago de Compostela"))
        self.assertEqual(C.split_name("Burgos-Hontanas"), ("Burgos", "Hontanas"))

    def test_no_hyphen_or_two_fail(self):
        for name in ("Burgos", "Burgos-Tardajos-Hontanas"):
            with self.assertRaisesRegex(RuntimeError, "top-level hyphens"):
                C.split_name(name)

    def test_a_bad_name_stops_the_stages(self):
        fs = copy.deepcopy(features())
        by_id(fs, "ES01a", "01a")["properties"]["nombre_etapa"] = "Saint Jean Pied de Port"
        with self.assertRaises(RuntimeError):
            C.main_stages(fs, stages=3)


if __name__ == "__main__":
    unittest.main()
