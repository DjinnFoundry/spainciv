"""The coast, the distances and the driving times of «¿A cuánto la playa?» (pipeline/build/spain_playa.py) on small
made-up shapes, and its check() on a made-up web folder."""

import json
import math
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_playa as P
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


class CheckTest(unittest.TestCase):
    """check() on a web folder with a 4 × 3 grid: row 0 sea, rows 1–2 land of a peninsula province (hexes 4–11)."""

    def folder(self, d, **changes):
        n, land = 12, list(range(4, 12))
        owner = [-1] * 4 + [0] * 8
        world = {"grid": {"radius": 5.773502691896258, "cols": 4, "rows": 3}, "owner": owner,
                 "states": [{"fips": "28", "name": "Madrid"}], "country": {"id": "es"}}
        km = [None] * 4 + [3, 5, 8, 2, 20, 25, 30, 22]
        doc = {"km": km, "coast": [None] * 4 + [0] * 8, "shore": [4, 5, 6, 7],
               "drive_min": [None] * 4 + [0, 0, 0, 0, 15, 20, 25, 18],
               "drive_km": [None] * 4 + [0, 0, 0, 0, 18, 24, 29, 21], "drive_to": [None] * 4 + [0] * 8,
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
                              drive_min=[None] * 4 + [0, 0, 9, 0, 15, 20, 25, 18])
        level, text = got[0]
        self.assertEqual(level, "FAIL")
        for part in ("borders 1615 km", "border with Portugal", "1 land hexes without km", "next to the sea more than 15",
                     "410 km from the sea", "on the coast with a driving time", "drive_to indices out of range"):
            self.assertIn(part, text)

    def test_other_countries_are_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "world.json").write_text(json.dumps({"grid": {}, "owner": []}))
            self.assertEqual(P.check(d), [])
            Path(d, "world.json").write_text(json.dumps({"country": {"id": "es"}}))
            self.assertEqual(P.check(d)[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()
