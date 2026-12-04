"""Roman roads (pipeline/build/spain_calzadas.py): links by class, the dedupe of roads drawn twice, the rule of the
autovías alongside, the totals and check() (DECISIONS A361, E671, E672)."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_calzadas as sc
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import pick_all

GRID = HexGrid(5.0, 8, 2)  # cells 8.66 km apart along a row
proj = lambda x, y: (x, y)  # the fixtures' "lon/lat" are map km


def owner():
    """Row 0: Spain in columns 0-5, the sea in 6, Portugal in 7. Row 1: Spain."""
    def one(i):
        col, row = GRID.col_row(i)
        return 0 if row == 1 or col <= 5 else -1 if col == 6 else -2
    return [one(i) for i in range(GRID.size)]


WORLD = {"grid": {"radius": 5.0, "cols": 8, "rows": 2}, "owner": owner()}
X0, Y0 = GRID.center(0, 0)
X5 = GRID.center(5, 0)[0]


def road(line, kind="main", cert="conjectured", name="A – B", bib=None):
    km = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    return {"name": name, "type": kind, "cert": cert, "bib": bib, "km": km, "line": [[list(p) for p in line]]}


def osm(*ways):
    """An osm_carreteras graph of the given ways: (ref, [(x, y), …], class), one edge each."""
    nodes, src = [], {"a": [], "b": [], "cls": [], "ref": [], "line": [], "refs": [""]}
    for ref, pts, *cls in ways:
        nodes += [list(pts[0]), list(pts[-1])]
        src["a"].append(len(nodes) - 2)
        src["b"].append(len(nodes) - 1)
        src["cls"].append(cls[0] if cls else sc.MOTORWAY)
        src["refs"].append(ref)
        src["ref"].append(len(src["refs"]) - 1)
        src["line"].append([v for p in pts[1:-1] for v in p])
    return src | {"nodes": nodes}


def followed(calzada, *ways):
    m = sc.measure(GRID, proj, WORLD["owner"], [calzada], sc.Motorways(proj, sc.motorway_lines(osm(*ways))))
    return dict(m["follow"][0])


class RefTest(unittest.TestCase):
    def test_the_national_number_before_a_european_route(self):
        self.assertEqual(sc.motorway_ref("A-66;E-803"), "A-66")
        self.assertEqual(sc.motorway_ref("E-90;AP-2"), "AP-2")
        self.assertIsNone(sc.motorway_ref("E-5"))
        self.assertIsNone(sc.motorway_ref(""))

    def test_only_motorways_with_a_ref(self):
        lines = sc.motorway_lines(osm(("A-2", [(0, 0), (1, 1), (2, 0)]), ("N-II", [(0, 0), (2, 0)], 2), ("", [(0, 0), (2, 0)])))
        self.assertEqual(lines, [("A-2", [(0, 0), (1, 1), (2, 0)])])


class FollowTest(unittest.TestCase):
    CALZADA = road([(X0, Y0), (X5, Y0)])  # about 43 km on Spanish land

    def test_a_parallel_motorway_within_a_km_for_five_km_counts(self):
        got = followed(self.CALZADA, ("A-66;E-803", [(X0 + 10, Y0 + 0.5), (X0 + 16, Y0 + 0.5)]))
        self.assertEqual(list(got), ["A-66"])
        self.assertAlmostEqual(got["A-66"], 6.0, delta=0.6)

    def test_four_km_is_a_touch(self):
        self.assertEqual(followed(self.CALZADA, ("A-2", [(X0 + 10, Y0 + 0.5), (X0 + 14, Y0 + 0.5)])), {})

    def test_a_crossing_is_not_following(self):
        self.assertEqual(followed(self.CALZADA, ("A-2", [(X0 + 15, Y0 - 10), (X0 + 15, Y0 + 10)])), {})

    def test_a_motorway_a_km_and_a_half_off_is_not_alongside(self):
        self.assertEqual(followed(self.CALZADA, ("A-2", [(X0 + 10, Y0 + 1.5), (X0 + 30, Y0 + 1.5)])), {})

    def test_other_roads_do_not_count(self):
        self.assertEqual(followed(self.CALZADA, ("N-II", [(X0 + 10, Y0), (X0 + 30, Y0)], 2)), {})

    def test_two_short_motorways_one_after_another_do_not_add_up(self):
        got = followed(self.CALZADA, ("A-1", [(X0 + 10, Y0 + 0.5), (X0 + 13, Y0 + 0.5)]),
                       ("A-2", [(X0 + 13, Y0 + 0.5), (X0 + 16, Y0 + 0.5)]))
        self.assertEqual(got, {})

    def test_a_long_run_counts_through_a_short_parallel_one(self):
        got = followed(self.CALZADA, ("A-1", [(X0 + 10, Y0 + 0.5), (X0 + 20, Y0 + 0.5)]),
                       ("A-2", [(X0 + 12, Y0 - 0.5), (X0 + 14, Y0 - 0.5)]))
        self.assertEqual(list(got), ["A-1"])
        self.assertAlmostEqual(got["A-1"], 10.0, delta=0.6)

    def test_runs_keep_one_ref_each_and_count_a_step_once(self):
        step = (0.25, frozenset({"A-1", "A-2"}))
        follow, km = sc.runs([step] * 24 + [(0.25, frozenset({"A-1"}))] * 4 + [None] + [(0.25, frozenset({"A-2"}))] * 8)
        self.assertEqual(follow, {"A-1": 7.0, "A-2": 6.0})  # A-2: 24 steps, then 8 after a gap (too short)
        self.assertAlmostEqual(km, 7.0)  # the 28 steps of A-1's run, A-2's inside it


class MeasureTest(unittest.TestCase):
    def test_a_road_drawn_twice_keeps_the_main_copy(self):
        secondary = road([(X0, Y0), (X0 + 20, Y0)], kind="secondary", name="S")
        main = road([(X0, Y0 + 0.1), (X0 + 20, Y0 + 0.1)], name="M")
        other = road([(X0, Y0 + 3), (X0 + 20, Y0 + 3)], kind="secondary", name="O")  # 3 km away: another road
        m = sc.measure(GRID, proj, WORLD["owner"], [secondary, main, other])
        self.assertAlmostEqual(m["km"][1], 20.0)
        self.assertAlmostEqual(m["km"][2], 20.0)
        self.assertLess(m["km"][0], 0.5)
        self.assertAlmostEqual(m["removed"], 20.0 - m["km"][0])

    def test_km_outside_spanish_land_is_set_apart(self):
        x7 = GRID.center(7, 0)[0]
        m = sc.measure(GRID, proj, WORLD["owner"], [road([(X5, Y0), (x7, Y0)])])
        self.assertAlmostEqual(m["km"][0] + m["outside"], x7 - X5)
        self.assertGreater(m["outside"], 8)

    def test_true_length_scales_the_drawn_line(self):
        r = road([(X0, Y0), (X0 + 10, Y0)]) | {"km": 12.0}
        self.assertAlmostEqual(sc.measure(GRID, proj, WORLD["owner"], [r])["km"][0], 12.0)


SRC = {"doi": "10.5281/zenodo.14254118", "attribution": "Pau de Soto, «Roman roads», Itiner-e, CC BY 4.0"}


def doc_of(roads, *ways):
    return sc.calzadas(WORLD, proj, SRC | {"roads": roads}, "2024-12-01", osm(*ways), "OSM 2026-11-30")


class FileTest(unittest.TestCase):
    def test_links_take_the_main_road_and_drop_a_foreign_end(self):
        x2, x7 = GRID.center(2, 0)[0], GRID.center(7, 0)[0]
        roads = [road([(X0, Y0 + 0.2), (x2, Y0 + 0.2)], kind="secondary", name="Long secondary"),
                 road([(X0, Y0), (GRID.center(1, 0)[0], Y0)], name="Short main"),
                 road([(X5, Y0), (x7, Y0)], kind="secondary", name="To Portugal")]
        doc = doc_of(roads)
        links = {(a, b): doc["segments"][k]["name"] for a, b, k in doc["links"]}
        self.assertEqual(links[(GRID.index(0, 0), GRID.index(1, 0))], "Short main")
        self.assertEqual(links[(GRID.index(1, 0), GRID.index(2, 0))], "Long secondary")
        self.assertNotIn((GRID.index(6, 0), GRID.index(7, 0)), links)

    def test_segments_and_totals(self):
        roads = [road([(X0, Y0), (X5, Y0)], name="Caesaraugusta – Segontia", bib="Magallón, 1991"),
                 road([(X0, Y0 + 6), (X0 + 20, Y0 + 6)], kind="secondary", cert="hypothetical")]
        doc = doc_of(roads, ("A-2", [(X0 + 5, Y0 + 0.4), (X0 + 25, Y0 + 0.4)]))
        main, sec = doc["segments"]
        self.assertEqual((main["type"], main["cert"], main["bib"]), ("main", "conjectured", "Magallón, 1991"))
        self.assertEqual(main["follow"]["ref"], "A-2")
        self.assertAlmostEqual(main["follow"]["km"], 20.0, delta=0.6)
        self.assertIsNone(sec["follow"])
        t = doc["totals"]
        self.assertAlmostEqual(t["km"], t["km_main"] + t["km_secondary"], delta=0.11)
        self.assertAlmostEqual(t["km"], t["km_certain"] + t["km_conjectured"] + t["km_hypothetical"], delta=0.11)
        self.assertAlmostEqual(t["km_hypothetical"], 20.0, delta=0.1)
        self.assertEqual((t["segments"], t["segments_followed"], t["segments_hidden"], t["km_hidden"]), (2, 1, 0, 0))
        self.assertEqual(t["km_followed"], t["km_followed_main"])
        self.assertEqual(t["follow"], {"km": 1.0, "cos": 0.9, "run_km": 5.0})
        self.assertEqual((doc["licence"], doc["vintage"], doc["osm_vintage"]), ("CC BY 4.0", "2024-12-01", "OSM 2026-11-30"))
        rules = pick_all(doc, "es")["rules"]
        self.assertIn("a 1 km o menos", rules["follow"])
        self.assertIn("unos 26°", rules["follow"])
        self.assertIn("5 km seguidos", rules["follow"])
        self.assertIn("convención", rules["follow"])
        self.assertIn("Baleares", rules["note"])
        self.assertEqual(pick_all(doc, "en")["attribution"], "Pau de Soto, “Roman roads”, Itiner-e, CC BY 4.0")

    def test_a_segment_shows_its_whole_km_and_the_totals_count_a_road_drawn_twice_once(self):
        long_ = road([(X0, Y0), (X0 + 30, Y0)], name="Long")
        part = road([(X0 + 10, Y0 + 0.1), (X0 + 40, Y0 + 0.1)], name="Partly on it")
        doc = doc_of([long_, part])
        self.assertEqual([s["km"] for s in doc["segments"]], [30.0, 30.0])
        self.assertAlmostEqual(doc["totals"]["km"], 40.0, delta=0.3)
        self.assertAlmostEqual(doc["totals"]["km_removed"], 20.0, delta=0.3)

    def test_a_segment_with_no_link_of_its_own_is_counted_apart(self):
        main = road([(X0, Y0), (X5, Y0)], name="Main")
        under = road([(X0, Y0 + 3), (GRID.center(2, 0)[0], Y0 + 3)], kind="secondary", name="Under it")
        doc = doc_of([main, under])
        self.assertEqual([s["name"] for s in doc["segments"]], ["Main"])
        t = doc["totals"]
        self.assertEqual((t["segments"], t["segments_hidden"]), (1, 1))
        self.assertAlmostEqual(t["km_hidden"], 17.3, delta=0.2)
        self.assertAlmostEqual(t["km"], t["km_main"] + t["km_hidden"], delta=0.11)


class CheckTest(unittest.TestCase):
    def write(self, doc):
        tmp = Path(tempfile.mkdtemp())
        es, en = pick_all(doc, "es"), pick_all(doc, "en")
        (tmp / "calzadas.json").write_text(json.dumps(es))
        (tmp / "calzadas.en.json").write_text(json.dumps({"rules": en["rules"]}))
        (tmp / "world.json").write_text(json.dumps({"grid": WORLD["grid"], "owner": WORLD["owner"]}))
        return tmp

    def doc(self):
        return doc_of([road([(X0, Y0), (X5, Y0)])])

    def levels(self, doc):
        return sc.check(self.write(doc))

    def test_passes_on_a_good_file(self):
        levels = [lv for lv, _ in self.levels(self.doc())]
        self.assertIn("PASS", levels)
        self.assertNotIn("FAIL", levels)

    def test_fails_on_an_empty_network(self):
        doc = self.doc()
        doc["links"] = []
        self.assertTrue(any(lv == "FAIL" and "empty" in m for lv, m in self.levels(doc)))

    def test_fails_on_a_segment_out_of_range_a_foreign_end_or_a_bad_enum(self):
        doc = self.doc()
        doc["links"].append([GRID.index(0, 1), GRID.index(1, 1), 7])
        doc["links"].append([GRID.index(6, 0), GRID.index(7, 0), 0])
        doc["segments"][0]["cert"] = "probable"
        fail = " ".join(m for lv, m in self.levels(doc) if lv == "FAIL")
        self.assertIn("links: 2 bad", fail)
        self.assertIn("type or certainty", fail)

    def test_fails_over_the_budget(self):
        with mock.patch.object(sc, "GZIP_BUDGET", 100):
            self.assertTrue(any(lv == "FAIL" and "gzipped" in m for lv, m in self.levels(self.doc())))

    def test_warns_when_an_autovía_follows_too_much(self):
        doc = self.doc()
        doc["totals"]["km_followed"] = 0.4 * doc["totals"]["km"]
        self.assertTrue(any(lv == "WARN" and "autovía" in m for lv, m in self.levels(doc)))

    def test_note_when_not_built(self):
        self.assertEqual([lv for lv, _ in sc.check(Path(tempfile.mkdtemp()))], ["NOTE"])


if __name__ == "__main__":
    unittest.main()
