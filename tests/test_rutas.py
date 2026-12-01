"""The route builder (pipeline/build/spain_rutas.py) on a fixture grid: the departure point of each hex (the most
populous capital, the centre fallback, a borrowed one), hops only within the ring and once per pair, contiguous `via`
chains, the contrast samples, check()'s rules and budget, the data contract, and nothing for the US."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_rutas as R
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

GRID = HexGrid(radius=10 / 3 ** 0.5, cols=12, rows=6)  # hexes 10 km across; centres x = 10 (col + row % 2 / 2)
def PROJ(lon, lat):
    """The fixture's "lon/lat" are map km."""
    return lon, lat


def centre(c):
    return GRID.center(*GRID.col_row(c))


def make_src(points, links, loose=()):
    """An osm_carreteras graph: nodes at `points` (map km), an edge per (i, j) at 90 km/h with its length, and `loose`
    short pieces (a road fragment of a few hundred metres, too small to count)."""
    nodes = [list(p) for p in points]
    a, b, s, m = [], [], [], []
    for i, j in links:
        d = ((nodes[i][0] - nodes[j][0]) ** 2 + (nodes[i][1] - nodes[j][1]) ** 2) ** 0.5
        a.append(i), b.append(j), m.append(round(d * 1000)), s.append(round(d / 90 * 3600, 1))
    for p, q in loose:
        nodes += [list(p), list(q)]
        a.append(len(nodes) - 2), b.append(len(nodes) - 1), m.append(300), s.append(12.0)
    n = len(a)
    return {"nodes": nodes, "a": a, "b": b, "s": s, "m": m, "ref": [1] * n, "line": [[] for _ in range(n)],
            "refs": ["", "N-1;E-5"], "cls": [R.SRC.CLASSES.index("motorway")] * n}


def row_road(row, cols):
    """Nodes at the centres of `cols` in `row`, joined in order."""
    pts = [centre(GRID.index(c, row)) for c in cols]
    return pts, [(k, k + 1) for k in range(len(pts) - 1)]


class Fixture:
    """Rows 1 and 2 carry roads from column 0 to 11 joined at column 5; row 4, columns 9–11, an island road; a
    300 m fragment in cell (2, 4); land everywhere but row 0 and row 5."""

    def __init__(self):
        p1, l1 = row_road(1, range(12))
        p2, l2 = row_road(2, range(12))
        p4, l4 = row_road(4, range(9, 12))
        points = p1 + p2 + p4
        links = l1 + [(i + 12, j + 12) for i, j in l2] + [(i + 24, j + 24) for i, j in l4] + [(5, 17)]
        x, y = centre(GRID.index(2, 4))
        self.src = make_src(points, links, loose=[((x, y), (x + 0.3, y))])
        self.graph = R.Graph(self.src, PROJ)
        self.owner = [0 if 1 <= GRID.col_row(c)[1] <= 4 else -1 for c in range(GRID.size)]
        self.county = [c if self.owner[c] >= 0 else -1 for c in range(GRID.size)]
        self.counties = [f"28{c:03d}" for c in range(GRID.size)]
        cx, cy = centre(GRID.index(3, 1))
        self.munis = [
            {"geoid": "28003", "name": "Grande", "centre": [cx + 1, cy], "pop": 5000},
            {"geoid": "28004", "name": "Chico", "centre": [cx - 1, cy], "pop": 50},
            {"geoid": "28079", "name": "Madrid", "centre": list(centre(GRID.index(6, 2))), "pop": 3_000_000},
        ] + [{"geoid": f"28{c:03d}", "name": f"M{c}", "centre": [-99, -99], "pop": 1} for c in range(GRID.size)]
        self.provinces = {"28": "Madrid"}

    def departures(self):
        return R.departures(GRID, PROJ, self.owner, self.county, self.counties, self.munis, self.provinces, self.graph)


class DeparturesTest(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.dep = self.f.departures()

    def test_most_populous_capital_centre_fallback_and_borrowed(self):
        c = GRID.index(3, 1)
        self.assertEqual(self.dep["place"][c], ("Grande (Madrid)", "28003", False))
        self.assertEqual(self.dep["anchor"][c], 3)  # the node at the hex's centre, 1 km from the capital
        self.assertAlmostEqual(self.dep["snap"][c], 1.0, places=6)
        self.assertEqual(self.dep["place"][GRID.index(6, 2)], ("Madrid", "28079", False))  # named as its province
        c = GRID.index(8, 1)
        self.assertEqual(self.dep["place"][c], ("M" + str(c) + " (Madrid)", "", True))  # no capital: término
        loose = GRID.index(2, 4)  # its 300 m fragment does not count: it borrows like a hex with no road
        self.assertNotIn(loose, self.dep["anchor"])
        self.assertIn(loose, self.dep["borrowed"])
        for cell, b in self.dep["borrowed"].items():
            self.assertIn(b, self.dep["anchor"])
            near = min(R.hex_distance(GRID, cell, a) for a in self.dep["anchor"])
            self.assertEqual(R.hex_distance(GRID, cell, b), near)
        land = {c for c in range(GRID.size) if self.f.owner[c] >= 0}
        self.assertEqual(set(self.dep["anchor"]) | set(self.dep["borrowed"]), land)

    def test_a_capital_on_a_sea_hex_goes_to_the_nearest_land_hex(self):
        f = self.f
        sea = GRID.index(4, 0)  # row 0 is sea; its land neighbours are on row 1
        x, y = centre(sea)
        f.munis.append({"geoid": "28100", "name": "Puerto", "centre": [x + 2, y + 1], "pop": 10**6})
        with mock.patch.object(R, "SNAP_KM", 10.0):  # the fixture's roads run through the hex centres only
            dep = f.departures()
        here = R.land_cell(GRID, f.owner, x + 2, y + 1)
        self.assertEqual(GRID.col_row(here)[1], 1)
        self.assertEqual(dep["place"][here][1], "28100")
        self.assertEqual(R.land_cell(GRID, f.owner, -500, -500), -1)

    def test_no_two_hexes_share_a_node(self):
        """A capital that snaps to the only node of a neighbouring hex without a capital keeps it; that hex borrows
        the capital's hex, whose departure point lies inside it."""
        f = self.f
        term = GRID.index(3, 2)  # a «término» hex: its only node is its centre's
        near = next(n for n in GRID.neighbours(term) if GRID.col_row(n)[1] == 3)  # row 3 has no road
        (x0, y0), (x1, y1) = centre(term), centre(near)
        f.munis.append({"geoid": "28200", "name": "Vecino", "centre": [x0 + 0.6 * (x1 - x0), y0 + 0.6 * (y1 - y0)],
                        "pop": 100})
        self.assertEqual(GRID.cell_at(*f.munis[-1]["centre"]), near)
        with mock.patch.object(R, "SNAP_KM", 10.0):
            dep = f.departures()
        self.assertEqual(dep["place"][near][1], "28200")
        self.assertEqual(GRID.cell_at(*f.graph.xy[dep["anchor"][near]]), term)
        self.assertNotIn(term, dep["anchor"])
        self.assertEqual(dep["borrowed"][term], near)
        self.assertEqual(len(set(dep["anchor"].values())), len(dep["anchor"]))

    def test_the_most_populous_capital_keeps_a_node_two_want(self):
        f = self.f
        term = GRID.index(3, 2)
        n1, n2 = [n for n in GRID.neighbours(term) if GRID.col_row(n)[1] == 3]  # row 3 has no road
        x0, y0 = centre(term)
        for geoid, cell, pop in (("28201", n1, 100), ("28202", n2, 200)):
            x1, y1 = centre(cell)
            f.munis.append({"geoid": geoid, "name": geoid, "centre": [x0 + 0.6 * (x1 - x0), y0 + 0.6 * (y1 - y0)],
                            "pop": pop})
        with mock.patch.object(R, "SNAP_KM", 10.0):
            dep = f.departures()
        node = f.graph.nearest(x0, y0, 0.1)[0]
        self.assertEqual(dep["anchor"][n2], node)  # 200 residents choose before 100
        self.assertNotEqual(dep["anchor"][n1], node)
        self.assertEqual(len(set(dep["anchor"].values())), len(dep["anchor"]))

    def test_a_capital_far_from_every_road_does_not_anchor(self):
        f = self.f
        far = GRID.index(1, 3)
        f.munis.append({"geoid": "28999", "name": "Lejos", "centre": list(centre(far)), "pop": 10})
        dep = f.departures()
        self.assertNotIn(far, dep["anchor"])


class HopsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = Fixture()
        cls.f, cls.dep = f, f.departures()
        cls.cells, cls.hops = R.hop_table(GRID, PROJ, f.graph, cls.dep["anchor"], workers=1)

    def test_hops_within_the_ring_once_per_pair_with_contiguous_vias(self):
        k = 0
        seen = set()
        for i, count in enumerate(self.hops["n"]):
            for _ in range(count):
                j, via = self.hops["to"][k], self.hops["via"][k]
                k += 1
                a, b = self.cells[i], self.cells[j]
                self.assertLess(i, j)
                self.assertLessEqual(R.hex_distance(GRID, a, b), R.RING)
                self.assertNotIn((i, j), seen)
                seen.add((i, j))
                c = a
                for d in via:
                    c = GRID.neighbour(c, int(d))
                self.assertEqual(c, b, (a, b, via))
                walk = [a]
                for d in via:
                    walk.append(GRID.neighbour(walk[-1], int(d)))
                self.assertEqual(len(set(walk)), len(walk))  # no loops
        self.assertEqual(k, len(self.hops["to"]))
        self.assertTrue(all(r == "N-1" for r in self.hops["ref"]))  # "N-1;E-5" counts as its first ref

    def test_the_island_has_no_hop_to_the_mainland_and_times_are_symmetric(self):
        island = {self.cells.index(GRID.index(c, 4)) for c in range(9, 12)}
        adj = R.adjacency(self.hops, len(self.cells))
        for i in island:
            self.assertTrue(all(j in island for j, _ in adj[i]))
        g, node = self.f.graph, [self.dep["anchor"][c] for c in self.cells]
        a, b = node[0], node[-1]
        da, _ = g.dijkstra(a)
        db, _ = g.dijkstra(b)
        for k in range(len(node)):
            if node[k] in da:
                self.assertAlmostEqual(da[node[k]], g.dijkstra(node[k])[0][a], places=6)

    def test_hex_graph_equals_the_real_graph_where_roads_run_through_the_points(self):
        hg = R.hexgraph_contrast(self.f.graph, self.cells, self.dep["anchor"], self.hops, workers=1)
        self.assertEqual((hg["median"], hg["max"]), (1.0, 1.0))

    def test_pruning_loses_nothing(self):
        """A hop through a third departure point within the ring of both ends is left out (A87), and the hex graph
        still gives the real graph's time for every pair within the ring."""
        g, node = self.f.graph, [self.dep["anchor"][c] for c in self.cells]
        in_ring = [(i, j) for i in range(len(node)) for j in range(i + 1, len(node))
                   if R.hex_distance(GRID, self.cells[i], self.cells[j]) <= R.RING and g.comp[node[i]] == g.comp[node[j]]]
        self.assertLess(len(self.hops["to"]), len(in_ring))  # some were pruned
        adj = R.adjacency(self.hops, len(node))
        for i in range(len(node)):
            real, _ = g.dijkstra(node[i])
            hexd = R.hex_dijkstra(adj, i)
            for a, j in in_ring:
                if a == i:
                    # each hop keeps whole seconds: a chain of hops can be off by half a second a hop
                    self.assertAlmostEqual(hexd[j], real[node[j]], delta=R.RING / 2, msg=(self.cells[i], self.cells[j]))

    def test_workers_give_the_same_table(self):
        cells, hops = R.hop_table(GRID, PROJ, self.f.graph, self.dep["anchor"], workers=2)
        self.assertEqual((cells, hops), (self.cells, self.hops))


class ContrastTest(unittest.TestCase):
    def test_pair_times_snap_and_skip(self):
        f = Fixture()
        p = centre(GRID.index(0, 1))
        q = centre(GRID.index(4, 1))
        far = (p[0], p[1] + 5)  # 5 km from any node
        got = R.pair_times(f.graph, PROJ, [(p, q), (p, far), (q, p)], workers=1)
        self.assertAlmostEqual(got[0][0], 40 / 90 * 3600, delta=1)
        self.assertEqual(got[0][1], 40000)
        self.assertIsNone(got[1])
        self.assertEqual(got[2][:2], got[0][:2])

    def test_cartociudad_ratios_bands_and_gaps(self):
        f = Fixture()
        p, q = centre(GRID.index(0, 1)), centre(GRID.index(4, 1))  # 40 km, 1600 s in the model
        rows = [[*p, *q, 45000, 1600], [*p, *q, 46000, 2000], [*p, *q, 200000, 4000], [*p, *q, None, None]]
        # the fixture's "lon/lat" are km, so CartoCiudad's own short-route filter (in degrees) is left out here
        with mock.patch.object(R.hp, "route_value", side_effect=lambda key, m, s: None if m is None else (m, s)):
            out, gaps = R.cartociudad_contrast(f.graph, PROJ, rows, workers=1)
        self.assertEqual(out["n"], 3)
        self.assertEqual(out["of"], 3)
        self.assertEqual(out["median"], 0.8)
        self.assertEqual([b["n"] for b in out["bands"]], [1, 1, 1, 0])  # 27, 33 and 67 min
        self.assertEqual(out["gaps"], 1)
        self.assertEqual(gaps[0][5], 4000)


def good_doc():
    """A rutas.json of three departure points in a row of Spain (province 28) and their hops."""
    return {"version": 1, "ring": 4, "cells": [GRID.index(1, 1), GRID.index(2, 1), GRID.index(3, 1)],
            "at": [-3.0, 40.0, -2.9, 40.0, -2.8, 40.0], "place": [0, 1, 2], "places": ["a", "b", "c"],
            "codes": ["", "", ""], "term": [], "borrowed": {}, "refs": [""],
            "hops": {"n": [2, 1, 0], "to": [1, 2, 2], "s": [600, 1200, 600], "hm": [100, 200, 100],
                     "ref": [0, 0, 0], "via": ["0", "00", "0"]},
            "contrast": {"osrm": {"median": 0.97, "n": 50}, "osrm_long": {"median": 0.95, "n": 40},
                         "cartociudad": {"median": 0.8, "n": 10}, "hexgraph": {"median": 1.02, "p90": 1.07}}}


class CheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        owner = [0 if GRID.col_row(c)[1] == 1 else -1 for c in range(GRID.size)]
        self.world = {"grid": GRID.to_dict(), "owner": owner, "states": [{"fips": "28"}], "country": {"id": "es"}}
        (self.dir / "world.json").write_text(json.dumps(self.world))
        p = mock.patch.object(R, "load_interim", side_effect=FileNotFoundError)
        p.start()
        self.addCleanup(p.stop)

    def check(self, doc, en=b"{}"):
        (self.dir / R.FILE).write_text(json.dumps(doc))
        (self.dir / "rutas.en.json").write_bytes(en)
        return R.check(self.dir)

    def failures(self, doc, **kw):
        return " ".join(m for lv, m in self.check(doc, **kw) if lv == "FAIL")

    def test_passes(self):
        out = self.check(good_doc())
        self.assertEqual([lv for lv, _ in out], ["PASS"])

    def test_failures(self):
        d = good_doc()
        d["hops"]["s"][0] = 100  # 8.5 km in 100 s: faster than 130 km/h
        self.assertIn("in a straight line", self.failures(d))
        d = good_doc()
        d["hops"]["hm"][1] = 100  # 17 km apart, 10 km of road
        self.assertIn("in a straight line", self.failures(d))
        d = good_doc()
        d["hops"]["via"][1] = "01"
        self.assertIn("ends at", self.failures(d))
        d = good_doc()
        d["hops"] = {"n": [1, 0, 0], "to": [1], "s": [600], "hm": [100], "ref": [0], "via": ["0"]}
        self.assertIn("2 groups", self.failures(d))
        d = good_doc()
        d["at"][2:4] = d["at"][0:2]  # two hexes leave from one point
        self.assertIn("2 departure points share their place", self.failures(d))
        d = good_doc()
        d["contrast"]["hexgraph"] = {"median": 1.05, "p90": 1.07}
        self.assertIn("hex graph", self.failures(d))
        d["ring"], d["contrast"]["hexgraph"] = 3, {"median": 1.05, "p90": 1.14}
        self.assertEqual(self.failures(d), "")  # R=3 has wider limits
        self.assertIn("over", self.failures(good_doc(), en=b"x" * (R.EN_BUDGET + 1)))
        with mock.patch.object(R, "GZIP_BUDGET", 10):
            self.assertIn("gzipped", self.failures(good_doc()))

    def test_notes_from_the_interim(self):
        extra = {"borrowed": [7, 8], "gaps": [[-0.25, 42.6, -0.32, 42.6, 167757, 14372, 20962, 1345]],
                 "snap_km": {"median": 0.2, "p90": 0.8, "max": 2.9}}
        d = good_doc()
        d["contrast"]["osrm"]["median"] = 0.85
        with mock.patch.object(R, "load_interim", return_value=extra):
            notes = " ".join(m for lv, m in self.check(d) if lv == "NOTE")
        self.assertIn("2 land hexes have no departure point", notes)
        self.assertIn("1 CartoCiudad routes", notes)
        self.assertIn("239 min, 167.8 km against 22 min", notes)
        self.assertIn("outside 0.9–1.1", notes)

    def test_nothing_for_the_us(self):
        (self.dir / "world.json").write_text(json.dumps({**self.world, "country": {"id": "us"}}))
        self.assertEqual(R.check(self.dir), [])
        self.assertEqual(R.COUNTRIES, ("es",))


class BuildTest(unittest.TestCase):
    """build() on the fixture: the data contract of docs/DATA_CONTRACTS.md."""

    def test_contract(self):
        f = Fixture()
        world = {"grid": GRID.to_dict(), "owner": f.owner, "county": f.county, "counties": f.counties}
        interims = {
            "_world": world, "siane": {"municipalities": [{k: v for k, v in m.items() if k != "pop"} for m in f.munis],
                                       "provinces": [{"fips": "28", "name": "Madrid"}]},
            "ine_padron": {"year": 2025, "municipalities": {m["geoid"]: {"pop": {"2025": m["pop"]}} for m in f.munis}},
            "osrm_contraste": {"routes": [], "long": []}, "cartociudad_salud": {"routes": []},
        }
        written, saved = {}, {}
        country = mock.Mock(world_projection=lambda w: PROJ)
        with mock.patch.object(R, "load_interim", side_effect=lambda n: interims[n]), \
             mock.patch.object(R, "load_interim_payload", return_value={"data": f.src, "vintage": "OpenStreetMap (Geofabrik), 2026-11-30"}), \
             mock.patch.object(R, "write_web", side_effect=lambda n, d: written.update({n: d})), \
             mock.patch.object(R, "save_interim", side_effect=lambda n, d, **kw: saved.update({n: d})), \
             mock.patch.object(R, "active", return_value=country), mock.patch.object(R, "WORKERS", 1), \
             mock.patch("sys.stdout"):
            R.build()
        doc = written[R.FILE]
        for key in ("version", "vintage", "sources", "ring", "speeds", "maxspeed_factor", "motorway_kmh", "cells", "place", "places",
                    "codes", "term", "at", "borrowed", "refs", "hops", "contrast", "rules"):
            self.assertIn(key, doc)
        n = len(doc["cells"])
        self.assertEqual(doc["cells"], sorted(doc["cells"]))
        self.assertEqual((len(doc["place"]), len(doc["at"]), len(doc["hops"]["n"])), (n, 2 * n, n))
        self.assertEqual(len(doc["places"]), len(doc["codes"]))
        self.assertTrue(all(0 <= p < len(doc["places"]) for p in doc["place"]))
        self.assertTrue(all(0 <= r < len(doc["refs"]) for r in doc["hops"]["ref"]))
        self.assertEqual(doc["refs"][0], "")
        self.assertEqual({s["cls"] for s in doc["speeds"]}, set(R.SRC.SPEEDS))
        self.assertEqual(set(doc["contrast"]), {"osrm", "osrm_long", "cartociudad", "hexgraph"})
        self.assertIn("Madrid", doc["places"])
        self.assertIn("28079", doc["codes"])
        self.assertEqual(set(saved[R.INTERIM]), {"snap_km", "borrowed", "gaps", "components", "loose_km"})
        self.assertIn("Geofabrik", doc["rules"]["credit"]["es"])
        self.assertEqual(doc["motorway_kmh"], 90.0)  # the fixture's roads are all motorway at 90 km/h
        self.assertIn("96 km/h", doc["rules"]["model"]["es"])
        self.assertIn("90,0 km/h", doc["rules"]["model"]["es"])
        self.assertNotIn("Llívia", doc["rules"]["limits"]["es"])


class SpainFileTest(unittest.TestCase):
    PATH = ROOT / "sites/es/data/rutas.json"

    @unittest.skipUnless(PATH.exists(), "rutas.json not built")
    def test_budget_and_madrid(self):
        doc = json.loads(self.PATH.read_text())
        self.assertLessEqual(len(gzip.compress(self.PATH.read_bytes(), 9)), R.GZIP_BUDGET)
        self.assertIn("28079", doc["codes"])
        self.assertIn("46250", doc["codes"])

    def test_no_us_file(self):
        self.assertFalse((ROOT / "web/data/rutas.json").exists())


if __name__ == "__main__":
    unittest.main()
