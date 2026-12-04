"""The coast, the distances and the driving times of «¿A cuánto la playa?» (pipeline/build/spain_playa.py) on small
made-up shapes, and its check() on a made-up web folder."""

import json
import math
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_playa as P
from pipeline.build.world import COAST, LAKE, LAND, OCEAN, WATER
from pipeline.core.hexgrid import HexGrid
from pipeline.core.geo import R_EARTH_KM, flat_km, haversine_km

STEP = 0.05  # degrees between the vertices of the made-up outlines (about 4 to 5.5 km at 40° N)


def rect(x0, y0, x1, y1, step=STEP):
    """A counter-clockwise ring with a vertex every `step` degrees along each side."""
    def run(a, b, n):
        return [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    nx, ny = max(1, round((x1 - x0) / step)), max(1, round((y1 - y0) / step))
    return [*run((x0, y0), (x1, y0), nx), *run((x1, y0), (x1, y1), ny), *run((x1, y1), (x0, y1), nx),
            *run((x0, y1), (x0, y0), ny)]


def in_box(p, box):
    return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


def total_km(edges):
    return sum(flat_km(*e) for e in edges)


class CoastlineTest(unittest.TestCase):
    def test_shared_edges_are_inside_and_holes_are_dropped(self):
        # Two municipalities side by side (one shared side), and a sliver no municipality covers inside the first.
        a, b = rect(0, 40, 0.5, 40.5), rect(0.5, 40, 1, 40.5)
        sliver = [(0.2, 40.2), (0.2, 40.22), (0.22, 40.22), (0.22, 40.2)]
        edges = P.outer_edges([a, b, sliver])
        self.assertEqual(len(edges), 2 * len(a) - 2 * round(0.5 / STEP) + 4)  # the shared side's 10 edges go, twice
        self.assertFalse(any(e[0][0] == e[1][0] == 0.5 for e in edges))
        walks = P.loops(edges)
        self.assertEqual(sorted(len(w) for w in walks), [4, 2 * len(a) - 2 * round(0.5 / STEP)])
        for w in walks:  # each walk is closed and in order
            self.assertEqual(w[-1][1], w[0][0])
            self.assertTrue(all(x[1] == y[0] for x, y in zip(w, w[1:])))
        kept = P.drop_holes(walks)
        self.assertEqual([len(w) for w in kept], [2 * len(a) - 2 * round(0.5 / STEP)])

    def test_borders_the_gap_rule_and_the_sea(self):
        # Spain: lon 0..1, lat 40..40.5, sea to the north, east and south. The neighbour to the west has a notch
        # 0.05° (4.3 km) deep between 40.15 and 40.35: Spain's two edges between 40.2 and 40.3 lie more than 3 km
        # from every side of it, but between two stretches of the same border (11 km < GAP_KM), so they are border
        # too. The north and south
        # edges by the corners lie within 3 km of the neighbour's corner, but face the sea.
        spain = rect(0, 40, 1, 40.5)
        west = [(-1, 40), (0, 40), (0, 40.15), (-0.05, 40.15), (-0.05, 40.35), (0, 40.35), (0, 40.5), (-1, 40.5)]

        def at_sea(p):
            return p[0] > 1 or p[1] > 40.5 or p[1] < 40

        walks = P.loops(P.outer_edges([spain]))
        lab = P.classify_borders(walks, {"Portugal": [west]}, at_sea)[0]
        border = [e for e, l in zip(walks[0], lab) if l == "Portugal"]
        self.assertTrue(all(a[0] == b[0] == 0 for a, b in border))
        self.assertAlmostEqual(total_km(border), flat_km((0, 40), (0, 40.5)), delta=0.01)
        # Without the gap rule the notch is coast; the rule fills it.
        no_gap = P.classify_borders(walks, {"Portugal": [west]}, at_sea, gap_km=0)[0]
        self.assertEqual(sum(1 for l in no_gap if l) + 2, len(border))

    def test_a_small_exclave_keeps_its_shore(self):
        # A Melilla: 2.6 × 3.3 km, the neighbour to its west and south, the sea to its north and east, all of it
        # within 3 km of the neighbour's outline. The north side's middle edge has its probes on land (a stray), so
        # it is border; the shore between it and the rest of the border (east side and first north edge, 4 km) stays
        # coast, but the last north edge (0.85 km) is a gap shorter than SHORE_KM and becomes border.
        town = rect(5, 40, 5.03, 40.03, step=0.01)
        neighbour = [(4.9, 39.9), (5.1, 39.9), (5.1, 40.0), (5.0, 40.0), (5.0, 40.1), (4.9, 40.1)]
        stray = (5.012, 40.05, 5.018, 40.1)  # above the middle of the north side

        def at_sea(p):
            return not (in_box(p, (4.9, 39.9, 5.1, 40.0)) or in_box(p, (4.9, 39.9, 5.0, 40.1))
                        or in_box(p, (5, 40, 5.03, 40.03)) or in_box(p, stray))

        walk = P.loops(P.outer_edges([town]))[0]
        lab = P.classify_borders([walk], {"Morocco": [neighbour]}, at_sea)[0]
        side = lambda e: ("S" if e[0][1] == e[1][1] == 40 else "N" if e[0][1] == e[1][1] == 40.03  # noqa: E731
                          else "W" if e[0][0] == e[1][0] == 5 else "E")
        got = {}
        for e, l in zip(walk, lab):
            got.setdefault(side(e), []).append(l)
        self.assertEqual(set(got["S"]), {"Morocco"})
        self.assertEqual(set(got["W"]), {"Morocco"})
        self.assertEqual(set(got["E"]), {None})
        north = [l for e, l in sorted(zip(walk, lab), key=lambda x: -x[0][0][0]) if side(e) == "N"]  # east to west
        self.assertEqual(north, [None, "Morocco", "Morocco"])


class ForeignCoastTest(unittest.TestCase):
    def test_a_neighbours_shore_away_from_spain(self):
        # A neighbour west of lon -1 (lat 40..41) with the sea west of lon -2 and Spain east of lon -1: its west side
        # is shore, its east side (the border) is not, nor are its north and south sides (land on both sides); an
        # edge of its west side within 3 km of Spain's outline would go too, but none is.
        country = {"name": "Portugal", "rings": [rect(-2, 40, -1, 41)]}
        other = {"name": "Algeria", "rings": [rect(-2, 39, -1, 40)]}  # not a neighbour that can be nearest

        def on_sea(p):
            return p[0] < -2

        spain = P.loops(P.outer_edges([rect(-1, 40, 0, 41)]))[0]
        with countries.using("es"):
            got = P.foreign_coast({"countries": [country, other]}, on_sea, spain)
        self.assertTrue(got)
        self.assertTrue(all(name == "Portugal" and a[0] == b[0] == -2 for (a, b), name in got))
        self.assertAlmostEqual(total_km([e for e, _ in got]), flat_km((-2, 40), (-2, 41)), delta=0.01)
        # Spain right across a narrow sea: the shore within BORDER_KM of its outline is left to the Spanish coast.
        near = P.loops(P.outer_edges([rect(-2.03, 40, -2.02, 41)]))[0]
        with countries.using("es"):
            self.assertEqual(P.foreign_coast({"countries": [country]}, on_sea, near), [])

    def test_only_inside_the_window(self):
        far = {"name": "France", "rings": [rect(2, 48, 3, 49)]}  # Paris: off the window
        with countries.using("es"):
            self.assertEqual(P.foreign_coast({"countries": [far]}, lambda p: True, [((0, 0), (0, 0.1))]), [])


class DistanceTest(unittest.TestCase):
    def test_haversine(self):
        # One degree along a meridian is R·π/180; a quarter of the equator, R·π/2.
        self.assertAlmostEqual(haversine_km((-3.7, 40), (-3.7, 41)), R_EARTH_KM * math.pi / 180, places=6)
        self.assertAlmostEqual(haversine_km((0, 0), (90, 0)), R_EARTH_KM * math.pi / 2, places=6)
        self.assertEqual(haversine_km((2.17, 41.38), (2.17, 41.38)), 0)

    def test_nearest_coast_in_each_plane(self):
        # A shore along 41.4° N in the peninsula and one along 28.0° N in the Canaries: a point in Madrid measures to
        # the first (one degree of latitude, as the haversine), a point on Gran Canaria to the second, never across.
        peninsula = [((-4.2, 41.4), (-3.7, 41.4)), ((-3.7, 41.4), (-3.2, 41.4))]
        canarias = [((-15.6, 28.0), (-15.4, 28.0))]
        with countries.using("es"):
            got = P.coast_distance([(-3.7, 40.4), (-15.5, 28.1), (-3.7, 41.4)], peninsula + canarias)
        self.assertAlmostEqual(got[0][0], R_EARTH_KM * math.pi / 180, delta=0.05)
        self.assertIn(got[0][1], (0, 1))
        self.assertEqual(got[1][1], 2)
        self.assertAlmostEqual(got[1][0], haversine_km((-15.5, 28.1), (-15.5, 28.0)), delta=0.05)
        self.assertAlmostEqual(got[2][0], 0, places=6)
        with countries.using("es"):
            self.assertEqual(P.coast_distance([(-15.5, 28.1)], peninsula), [None])

    def test_segment_index_finds_the_nearest(self):
        segs = [((0, 0), (10, 0)), ((0, 50), (10, 50)), ((200, 200), (210, 200))]
        index = P.SegmentIndex(segs)
        d, k, t = index.nearest(5, 20)
        self.assertEqual((round(d, 6), k, round(t, 6)), (20, 0, 0.5))
        d, k, t = index.nearest(205, 150)
        self.assertEqual((round(d, 6), k), (50, 2))


# rutas.json in small: departure points in hexes 10, 11, 12, 13 on a road, 20 on an island; hex 14 has none and
# borrows 12's. Hops: 10–11 60 s 10 hm, 11–12 120 s 20 hm, 12–13 60 s 10 hm, 10–13 600 s 90 hm.
RUTAS = {
    "cells": [10, 11, 12, 13, 20], "place": [0, 1, 2, 3, 4], "places": ["A", "B", "C", "D", "Isla"],
    "borrowed": {"14": 12},
    "hops": {"n": [2, 1, 1, 0, 0], "to": [1, 3, 2, 3], "s": [60, 600, 120, 60], "hm": [10, 90, 20, 10]},
}


class DriveTest(unittest.TestCase):
    def test_multi_source_dijkstra(self):
        # Coast at 10 and on the island (20): 13 is nearer by 12 (240 s) than straight from 10 (600 s).
        dist, hm, origin = P.drive_to_coast(RUTAS, {0, 4})
        self.assertEqual(dist, [0, 60, 180, 240, 0])
        self.assertEqual(hm, [0, 10, 30, 40, 0])
        self.assertEqual(origin, [0, 0, 0, 0, 4])
        # Coast also at 13: 12 now comes from there.
        dist, _, origin = P.drive_to_coast(RUTAS, {0, 3, 4})
        self.assertEqual((dist[2], origin[2]), (60, 3))
        # Without a source on the island, it has no way to the coast.
        dist, _, origin = P.drive_to_coast(RUTAS, {0})
        self.assertEqual((dist[4], origin[4]), (math.inf, -1))

    def test_borrowed_departure_points(self):
        self.assertEqual(P.anchor_index(RUTAS), {10: 0, 11: 1, 12: 2, 13: 3, 20: 4, 14: 2})

    def test_departure_points(self):
        self.assertEqual(P.departure_points({"cells": [10, 11], "at": [-3.7, 40.4, 2.17, 41.38]}),
                         [(-3.7, 40.4), (2.17, 41.38)])


class CheckTest(unittest.TestCase):
    """check() on a web folder with a 4 × 3 grid: row 0 sea, rows 1–2 land of a peninsula province (hexes 4–11).
    `lake` turns those land hexes into a lake (owner WATER, water LAKE) with no values."""

    def folder(self, d, lake=(), **changes):
        n, land = 12, [c for c in range(4, 12) if c not in lake]
        owner = [WATER if c < 4 or c in lake else 0 for c in range(n)]
        water = [COAST] * 4 + [LAKE if c in lake else LAND for c in range(4, n)]
        world = {"grid": {"radius": 5.773502691896258, "cols": 4, "rows": 3}, "owner": owner, "water": water,
                 "states": [{"fips": "28", "name": "Madrid"}], "country": {"id": "es"}}
        km = [None] * 4 + [3, 5, 8, 2, 20, 25, 30, 22]
        doc = {"km": km, "coast": [None] * 4 + [0] * 8,
               "drive_min": [None] * 4 + [0, 0, 0, 0, 15, 20, 25, 18],
               "drive_km": [None] * 4 + [0, 0, 0, 0, 18, 24, 29, 21], "drive_to": [None] * 4 + [0] * 8,
               "drive_from": [None] * 4 + [0] * 8, "drive_term": [9],
               "places": ["Costa"], "coast_km": 5800,
               "borders_km": {"Portugal": 1210, "France": 640, "Andorra": 60, "Morocco": 15}}
        doc.update(changes)
        assert len(doc["km"]) == n and all(owner[c] >= 0 for c in land)
        Path(d, "world.json").write_text(json.dumps(world))
        Path(d, "playa.json").write_text(json.dumps(doc))
        Path(d, "cities.json").write_text("[]")
        return P.check(d)

    def test_a_good_file_passes(self):
        with tempfile.TemporaryDirectory() as d:
            got = self.folder(d)
        self.assertEqual(got[0][0], "PASS", got)

    def test_failures(self):
        with tempfile.TemporaryDirectory() as d:
            got = self.folder(d, km=[None] * 4 + [3, None, 40, 2, 20, 25, 30, 410], drive_to=[None] * 4 + [0] * 7 + [3],
                              borders_km={"Portugal": 900, "France": 640, "Andorra": 60, "Morocco": 15},
                              drive_min=[None] * 4 + [0, 0, 0, 0, 15, 20, 25, 18])
        level, text = got[0]
        self.assertEqual(level, "FAIL")
        for part in ("borders 1615 km", "border with Portugal", "1 land hexes without km", "next to the sea more than 15",
                     "410 km from the sea", "more than 9 km from the sea with a driving time of 0",
                     "drive_to indices out of range"):
            self.assertIn(part, text)

    def test_land_beside_a_lake_is_not_shore(self):
        # Hex 11 a reservoir: hex 10 beside it is 30 km from the sea, and that is no shore 30 km from the sea.
        def lens(*land):  # values for hexes 4-10, none for the sea and the lake
            return [None] * 4 + list(land) + [None]

        with tempfile.TemporaryDirectory() as d:
            got = self.folder(d, lake=(11,), km=lens(3, 5, 8, 2, 20, 25, 30), coast=lens(*[0] * 7),
                              drive_min=lens(0, 0, 0, 0, 15, 20, 25), drive_km=lens(0, 0, 0, 0, 18, 24, 29),
                              drive_to=lens(*[0] * 7), drive_from=lens(*[0] * 7))
        self.assertEqual(got[0][0], "PASS", got)

    def test_sea_cells_and_points(self):
        grid = HexGrid(radius=5.773502691896258, cols=4, rows=3)
        owner, water = [WATER, WATER, -2, 0], [OCEAN, LAKE, LAND, LAND]
        self.assertEqual([P.sea_cell(owner, water, c) for c in range(4)], [True, False, False, False])
        owner, water = [WATER] * 4 + [0] * 8, [OCEAN, COAST, LAKE, LAKE] + [LAND] * 8
        on = [P.sea_hex(grid, owner, water, grid.center(*grid.col_row(c))) for c in range(4)]
        self.assertEqual(on, [True, True, False, False])
        self.assertTrue(P.sea_hex(grid, owner, water, (-1e6, -1e6)))  # off the grid counts as sea

    def test_the_road_shorter_than_the_straight_line(self):
        with tempfile.TemporaryDirectory() as d:
            got = self.folder(d, drive_km=[None] * 4 + [0, 0, 0, 0, 10, 24, 29, 21])
        self.assertIn("1 hexes whose road km is shorter than the straight line minus 9: 8 (10 < 20)", got[0][1])

    def test_small_borders(self):
        # Morocco (Ceuta and Melilla, 18.5 km in the Factbook) has its own band, 10-25 km; Gibraltar is not checked.
        for morocco, level in ((0, "FAIL"), (9, "FAIL"), (13, "PASS"), (26, "FAIL")):
            with self.subTest(morocco=morocco), tempfile.TemporaryDirectory() as d:
                borders = {"Portugal": 1210, "France": 640, "Andorra": 60, "Morocco": morocco}
                got = self.folder(d, borders_km={k: v for k, v in borders.items() if v})
                self.assertEqual(got[0][0], level, got)
                if level == "FAIL":
                    self.assertIn("border with Morocco", got[0][1])

    def test_other_countries_are_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "world.json").write_text(json.dumps({"grid": {}, "owner": []}))
            self.assertEqual(P.check(d), [])
            Path(d, "world.json").write_text(json.dumps({"country": {"id": "es"}}))
            self.assertEqual(P.check(d)[0][0], "NOTE")


DATA = Path(__file__).resolve().parent.parent / "sites" / "es" / "data"


@unittest.skipUnless((DATA / "playa.json").exists(), "sites/es/data/playa.json is not built")
class BuiltFileTest(unittest.TestCase):
    """The committed playa.json against the numbers the docs quote (DECISIONS F132, CHANGELOG)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "playa.json").read_text())
        cls.en = json.loads((DATA / "playa.en.json").read_text())
        rutas = json.loads((DATA / "rutas.json").read_text())
        cls.cell = {rutas["codes"][rutas["place"][k]]: c for k, c in enumerate(rutas["cells"])}
        cls.cell.update({c["id"]: c["cell"] for c in json.loads((DATA / "cities.json").read_text()) if "id" in c})

    def at(self, code):
        c = self.cell[code]
        return self.doc["km"][c], self.doc["places"][self.doc["coast"][c]]

    def test_the_samples_in_the_docs(self):
        samples = {"28079": 304, "45168": 317, "37274": 255, "47186": 190, "06015": 155, "42173": 171, "16078": 168,
                   "50297": 163, "44216": 103, "32054": 63, "10203": 158, "17141": 96}
        self.assertEqual({k: self.at(k)[0] for k in samples}, samples)
        self.assertEqual(max(v for v in self.doc["km"] if v is not None), 359)

    def test_the_neighbours_shores(self):
        # Valencia de Alcántara measures to Portugal's coast (Huelva's is 242 km away), Puigcerdà to France's.
        km, place = self.at("10203")
        self.assertLess(km, 170)
        self.assertEqual(place, "Portugal")
        self.assertEqual(self.at("17141")[1], "Francia")
        self.assertEqual(self.en["places"][str(self.doc["places"].index("Francia"))], "France")

    def test_the_road_goes_to_spains_coast(self):
        # Every driving destination is a Spanish municipality, never a neighbour.
        foreign = {k for k, p in enumerate(self.doc["places"]) if p in ("Portugal", "Francia", "Marruecos", "Gibraltar")}
        self.assertFalse(foreign & {v for v in self.doc["drive_to"] if v is not None})


if __name__ == "__main__":
    unittest.main()
