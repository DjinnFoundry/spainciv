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

    def test_a_reversed_first_stage_is_turned_before_the_chain(self):
        fs = features()
        line = by_id(fs, "ES01a", "01a")["geometry"]["coordinates"]
        line.reverse()
        self.assertEqual(C.main_stages(fs, stages=3), C.main_stages(features(), stages=3))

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


def page(stage: str, km: str, towns: list[tuple]) -> str:
    """A FEAACS stage page cut to what parse_page reads: «ES01c-33a» heading and the town table, each row (name, km to
    Santiago[, km to the next town, «1,000» when left out])."""
    rows = "".join(f'<h6>[ {(rest or ["1,000"])[0]} ] <a href="pobficha.asp?x">{name} </a>  [ {left}  Kms. a Santiago ]</h6>\n'
                   for name, left, *rest in towns)
    return f"<H6>Etapa {stage[:5]}-{stage[5:]}.- De A a B ( {km} Km. )</H6>\n{rows}"


class PageTest(unittest.TestCase):
    def test_reads_the_heading_km_and_the_town_table(self):
        got = C.parse_page(page("ES01c33a", "30,230", [("Amenal", "16,530"), ("Santiago de Compostela", "0,000")]),
                           "ES01c33a")
        self.assertEqual(got, {"km": 30.23, "towns": [("Amenal", 16.53, 1.0), ("Santiago de Compostela", 0.0, 1.0)]})
        self.assertEqual(C.parse_page(page("ES01a01a", "1.024,390", [("X", "784,320")]), "ES01a01a")["km"], 1024.39)

    def test_each_town_keeps_the_walk_to_the_next_one(self):
        # ES01c13a, Burgos-Hontanas, as its FEAACS page writes its first rows (read on 2026-12-03).
        got = C.parse_page(page("ES01c13a", "30,850", [("Villalbilla de Burgos", "476,740", "4,290"),
                                                       ("Tardajos", "472,450", "1,680"), ("Hontanas", "452,450", "5,750")]),
                           "ES01c13a")
        self.assertEqual(got["towns"][0], ("Villalbilla de Burgos", 476.74, 4.29))
        self.assertEqual([x[2] for x in got["towns"]], [4.29, 1.68, 5.75])

    def test_another_stage_s_page_or_an_empty_one_fails(self):
        with self.assertRaisesRegex(RuntimeError, "is stage ES01c32a"):
            C.parse_page(page("ES01c32a", "18,430", [("X", "1,0")]), "ES01c33a")
        with self.assertRaisesRegex(RuntimeError, "no stage heading"):
            C.parse_page("<html></html>", "ES01c33a")
        with self.assertRaisesRegex(RuntimeError, "no town table"):
            C.parse_page(page("ES01c33a", "30,230", []), "ES01c33a")

    PAGES = [{"km": 8.25, "towns": [("Roncesvalles", 28.5, 2.72)]},
             {"km": 8.15, "towns": [("Pedrouzo (Arca-O Pino)", 20.19, 3.5)]},
             {"km": 8.0, "towns": [("Santiago de Compostela", 0.0, 0.0)]}]

    def test_km_are_the_pages_headings(self):
        got = C.with_page_km(C.main_stages(features(), stages=3), self.PAGES)
        self.assertEqual([s["km"] for s in got], [8.25, 8.15, 8.0])
        self.assertTrue(all("listed_km" not in s for s in got))

    def test_a_retraced_stage_takes_the_difference_of_the_town_tables(self):
        stages = C.main_stages(features(), stages=3)
        stages[2]["retraced"] = True
        last = C.with_page_km(stages, self.PAGES)[2]
        self.assertEqual(last["km"], 20.19)  # Pedrouzo, the previous page's last town, is 20.19 km from Santiago
        self.assertEqual(last["listed_km"], 8.0)
        self.assertEqual(last["line_km"], 8.1)

    def test_a_page_far_from_the_layer_fails(self):
        pages = [dict(p) for p in self.PAGES]
        pages[1]["km"] = 9.0
        with self.assertRaisesRegex(RuntimeError, "ES01c05a: its page gives 9.0 km"):
            C.with_page_km(C.main_stages(features(), stages=3), pages)


class CaminoJsonTest(unittest.TestCase):
    def test_the_town_tables_do_not_reach_camino_json(self):
        # The interim keeps each page's town table for peregrino.json (F213); spain_camino copies named keys only, so
        # camino.json is the same with or without it.
        from pipeline.build import spain_camino
        from pipeline.core.hexgrid import HexGrid

        stages = C.with_page_km(C.main_stages(features(), stages=3), PageTest.PAGES)
        grid = HexGrid.covering(200, 100, 10)
        proj = lambda lon, lat: ((lon + 2.5) * 80, (43.5 - lat) * 100)  # noqa: E731
        owner = [0] * grid.size
        box = [{"geoid": "15078", "rings": [[(-3, 42), (0, 42), (0, 44), (-3, 44)]]}]
        plain = spain_camino.build_stages(grid, proj, owner, stages, box)
        towns = [{**s, "towns": [list(x) for x in p["towns"]]} for s, p in zip(stages, PageTest.PAGES)]
        self.assertEqual(json.dumps(spain_camino.build_stages(grid, proj, owner, towns, box)), json.dumps(plain))


class NameTest(unittest.TestCase):
    def test_two_names_are_corrected(self):
        self.assertEqual(C.split_name("Saint Jean Pied de Port-Roncesvalles"), ("Saint-Jean-Pied-de-Port", "Roncesvalles"))
        self.assertEqual(C.split_name("El Burgo Raneros-Mansilla de las Mulas"), ("El Burgo Ranero", "Mansilla de las Mulas"))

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
