"""Drove roads (pipeline/build/spain_canadas.py): km per hex with the border dedupe, no value in the communities the
layer does not cover, itinerary links, the decree's lengths, the names and check() (DECISIONS A174, E461, E462)."""

import json
import math
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_canadas as sc
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import pick_all

GRID = HexGrid(5.0, 8, 2)  # cells 8.66 km apart along a row
proj = lambda x, y: (x, y)  # the fixtures' "lon/lat" are map km
# Row 0: Castilla y León (Soria, 42) in columns 0-3, Galicia (Lugo, 27) in 4-5, the sea in 6, Portugal in 7.
# Row 1: Castilla y León.
STATES = ["42", "27"]


def owner():
    def one(i):
        col, row = GRID.col_row(i)
        if row == 1:
            return 0
        return 0 if col <= 3 else 1 if col <= 5 else -1 if col == 6 else -2
    return [one(i) for i in range(GRID.size)]


WORLD = {"grid": {"radius": 5.0, "cols": 8, "rows": 2}, "owner": owner(), "states": STATES}


def centre(col, row=0):
    return GRID.center(col, row)


def road(id_, line, kind="CA", itinerary=None, name="CAÑADA REAL", community="07", m=None):
    km = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    return {"id": id_, "name": name, "type": kind, "itinerary": itinerary, "sub": None, "province": "42",
            "community": community, "m": 1000 * km if m is None else m, "line": [[list(p) for p in line]]}


def source(roads, by_community=None):
    km = sum(r["m"] for r in roads) / 1000
    return {"layer_date": "2024-12-05", "attribution": "MITECO", "roads": roads,
            "totals": {"km": km, "by_community": by_community or {"07": 500.0, "12": 0.4}, "by_type": {}}}


class StepsTest(unittest.TestCase):
    def test_steps_add_up_to_the_line(self):
        pts = [(0, 0), (0.1, 0), (0.1, 0.0375)]
        got = list(sc.steps(pts))
        self.assertAlmostEqual(sum(s[2] for s in got), 0.1375)
        self.assertEqual(len(got), 6)  # five whole steps and the rest
        self.assertAlmostEqual(got[0][0], 0.0125)

    def test_a_line_shorter_than_a_step_is_one_piece(self):
        self.assertEqual(list(sc.steps([(0, 0), (0.01, 0)])), [(0.005, 0, 0.01)])


class KmTest(unittest.TestCase):
    def test_a_border_drawn_twice_counts_once(self):
        x, y = centre(1)
        a = road("2", [(x - 1, y), (x + 1, y)])
        b = road("1", [(x - 1, y + 0.02), (x + 1, y + 0.02)])  # 20 m away: the same road, drawn by the neighbour
        c = road("3", [(x - 1, y + 0.5), (x + 1, y + 0.5)])  # 500 m away: another road
        counted, removed = sc.counted_steps(proj, [a, b, c])
        self.assertAlmostEqual(removed, 2.0)
        self.assertEqual({r["id"] for r, *_ in counted}, {"1", "3"})  # the lower id keeps the road

    def test_true_length_scales_the_simplified_line(self):
        x, y = centre(1)
        counted, _ = sc.counted_steps(proj, [road("1", [(x - 1, y), (x + 1, y)], m=2500)])
        self.assertAlmostEqual(sum(km for *_, km in counted), 2.5)

    def test_km_per_hex_by_type_and_the_longest_name(self):
        x, y = centre(1)
        roads = [road("1", [(x - 2, y), (x + 2, y)], kind="VE", name="VEREDA LARGA"),
                 road("2", [(x, y + 1), (x + 1, y + 1)], kind="LA", name="DESCANSADERO")]
        doc, _ = sc.canadas(WORLD, proj, source(roads))
        cell = GRID.index(1, 0)
        lens = doc["lens"]
        self.assertEqual(lens["values"][cell], 5.0)
        self.assertEqual(lens["by_type"][cell], [0, 0, 40, 10])
        self.assertEqual(doc["names"][lens["name_idx"][cell]], "Vereda Larga")
        self.assertEqual(lens["values"][GRID.index(0, 0)], 0)  # covered, no road: 0
        self.assertIsNone(lens["name_idx"][GRID.index(0, 0)])

    def test_communities_the_layer_does_not_cover_have_no_value(self):
        x, y = centre(4)
        doc, _ = sc.canadas(WORLD, proj, source([road("1", [(x - 1, y), (x + 1, y)], community="12")]))
        lens = doc["lens"]
        self.assertIn("12", lens["outside"])
        self.assertNotIn("07", lens["outside"])
        self.assertIsNone(lens["values"][GRID.index(4, 0)])  # Galicia: no data, not 0
        self.assertIsNone(lens["values"][GRID.index(6, 0)])  # the sea
        self.assertIsNone(lens["values"][GRID.index(7, 0)])  # Portugal
        land = [v for v in lens["values"] if v is not None]
        self.assertEqual(lens["national"], round(sum(land) / len(land), 1))


class LinksTest(unittest.TestCase):
    def test_links_take_the_itinerary_with_most_length_and_no_foreign_end(self):
        (x0, y0), (x3, _), (x7, _) = centre(0), centre(3), centre(7)
        roads = [road("1", [(x0, y0), (x3, y0)], itinerary=5, name="CAÑADA REAL SEGOVIANA"),
                 road("2", [(x0, y0 + 0.3), (centre(1)[0], y0 + 0.3)], itinerary=6, name="CAÑADA GALIANA", m=100),
                 road("3", [(x3, y0), (x7, y0)], itinerary=5, name="CAÑADA A PORTUGAL")]
        doc, _ = sc.canadas(WORLD, proj, source(roads))
        links = {(a, b): (it, doc["names"][n]) for a, b, it, n in doc["links"]}
        self.assertEqual(links[(GRID.index(0, 0), GRID.index(1, 0))], (5, "Cañada Real Segoviana"))
        self.assertNotIn((GRID.index(6, 0), GRID.index(7, 0)), links)  # Portugal
        self.assertTrue(all(WORLD["owner"][c] != -2 for a, b, *_ in doc["links"] for c in (a, b)))
        self.assertEqual([i["id"] for i in doc["itineraries"]], list(range(1, 16)))
        self.assertEqual(doc["itineraries"][4]["layer_km"], round(sum(r["m"] for r in roads if r["itinerary"] == 5) / 1000, 1))


class NamesTest(unittest.TestCase):
    def test_capitals_take_spanish_title_case(self):
        for raw, want in (("CAÑADA REAL DE LA PLATA", "Cañada Real de la Plata"),
                          ("ASSAGADOR DEL BARRANC DE L'INFERN", "Assagador del Barranc de l'Infern"),
                          ("CORDEL DE  LA MESTA", "Cordel de la Mesta"), ("VEREDA DE FELIPE II", "Vereda de Felipe II"),
                          ("COLADA DE LOS (CABALLOS)", "Colada de los (Caballos)"),
                          ("CAÑADA PIRINEO-EBRO", "Cañada Pirineo-Ebro"), ("Camí Ramader", "Camí Ramader")):
            self.assertEqual(sc.display_name(raw), want)


class DecreeTest(unittest.TestCase):
    def test_the_decrees_lengths_add_up_to_its_total(self):
        # Anexo I prints 11.393,09 km; its fifteen lengths add up to 11.393,10 (rounding in the decree)
        self.assertEqual(round(sum(sc.RD_KM.values()), 2), 11393.10)
        self.assertLessEqual(abs(sum(sc.RD_KM.values()) - sc.RD_TOTAL_KM), sc.RD_ROUNDING_KM)
        self.assertEqual(set(sc.RD_KM), set(sc.ITINERARY_NAMES))


class CheckTest(unittest.TestCase):
    def write(self, doc):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "canadas.json").write_text(json.dumps(doc))
        (tmp / "world.json").write_text(json.dumps({"grid": WORLD["grid"], "owner": WORLD["owner"]}))
        states = [{"fips": "42", "community": {"code": "07"}}, {"fips": "27", "community": {"code": "12"}}]
        (tmp / "states.json").write_text(json.dumps(states))
        return tmp

    def doc(self):
        (x0, y0), (x3, _) = centre(0), centre(3)
        doc, _ = sc.canadas(WORLD, proj, source([road("1", [(x0, y0), (x3, y0)], itinerary=5)]))
        return pick_all(doc, "es")

    def test_passes_on_a_good_file(self):
        levels = [lv for lv, _ in sc.check(self.write(self.doc()))]
        self.assertIn("PASS", levels)
        self.assertNotIn("FAIL", levels)

    def test_fails_on_a_zero_in_an_uncovered_community_and_a_foreign_link(self):
        doc = self.doc()
        doc["lens"]["values"][GRID.index(4, 0)] = 0
        doc["links"].append([GRID.index(6, 0), GRID.index(7, 0), 5, 0])
        fail = " ".join(m for lv, m in sc.check(self.write(doc)) if lv == "FAIL")
        self.assertIn("null does not match", fail)
        self.assertIn("foreign end", fail)

    def test_fails_over_the_budget(self):
        doc = self.doc()
        doc["names"] = [f"{k:x}{k * 7919:x}" for k in range(40000)]
        self.assertTrue(any(lv == "FAIL" and "gzipped" in m for lv, m in sc.check(self.write(doc))))


if __name__ == "__main__":
    unittest.main()
