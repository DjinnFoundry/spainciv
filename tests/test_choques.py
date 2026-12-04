"""choques_animales.json (pipeline/build/spain_choques.py, DECISIONS A392): a crash placed between the kilometre posts
of its road in its province, or at a post within 1 km; the 3 km gap; ambiguous posts; the same road name in another
province; the hex through the projection (a hidden point is left out, a sea or unpublished hex goes to the nearest
published land within one ring); the species groups from the DGT's own labels; and every rule of check()."""

import json
import unittest

from pipeline.build import spain_choques as sc
from pipeline.core.geo import flat_km
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data"
LAT = 40.0
KM_LON = 1 / flat_km((0.0, LAT), (1.0, LAT))  # degrees of longitude per km at LAT


def post(name, km, at_km, lat=LAT):
    """A post of `name` at km `km`, standing `at_km` km east of longitude 0."""
    return [name, km, at_km * KM_LON, lat]


def posts(*rows, prov="28"):
    return sc.Posts(list(rows), lambda p: prov)


class PlaceTest(unittest.TestCase):
    def test_between_two_posts(self):
        p = posts(post("N-1", 10, 0.0), post("N-1", 11, 1.0))
        (lon, lat), why = p.place("N-1", "28", 10.25)
        self.assertIsNone(why)
        self.assertAlmostEqual(lon / KM_LON, 0.25, places=4)

    def test_names_are_normalised(self):
        p = posts(post("N-1", 10, 0.0), post("N-1", 11, 1.0))
        self.assertIsNone(p.place("n 1", "28", 10.5)[1])
        self.assertIsNone(p.place("N.1", "28", 10.0)[1])
        self.assertEqual(sc.norm("CL-626 "), "CL626")

    def test_a_gap_over_3_km_leaves_it_out(self):
        p = posts(post("A", 10, 0.0), post("A", 11, 5.0))
        self.assertEqual(p.place("A", "28", 10.3), (None, "gap"))
        self.assertIsNone(p.place("A", "28", 10.0)[1])  # on a post: no line to draw

    def test_ambiguous_neighbours(self):
        p = posts(post("A", 10, 0.0), post("A", 11, 1.0))
        p.at[("A", "28", 10)] = p.AMBIGUOUS
        self.assertIsNone(p.place("A", "28", 10.5)[1])  # km 11 is within 1 km
        p.at[("A", "28", 11)] = p.AMBIGUOUS
        self.assertEqual(p.place("A", "28", 10.5), (None, "ambiguous"))

    def test_nearest_post_within_1_km(self):
        p = posts(post("A", 12, 2.0))
        self.assertIsNone(p.place("A", "28", 11.2)[1])  # km 12 is 0.8 km away
        self.assertEqual(p.place("A", "28", 10.9), (None, "nopost"))  # 1.1 km away

    def test_ambiguous_posts(self):
        p = posts(post("A", 5, 0.0), post("A", 5, 10.0))
        self.assertEqual(p.at[("A", "28", 5)], p.AMBIGUOUS)
        self.assertEqual(p.place("A", "28", 5.0), (None, "ambiguous"))
        close = posts(post("B", 5, 0.0), post("B", 5, 1.0))  # 0.5 km from their mean: one point
        self.assertIsInstance(close.at[("B", "28", 5)], tuple)

    def test_same_road_name_in_another_province(self):
        p = sc.Posts([post("N-1", 10, 0.0), post("N-1", 10, 50.0, lat=41.0)],
                     lambda pt: "28" if pt[1] == LAT else "09")
        (lon, _), _ = p.place("N-1", "09", 10.0)
        self.assertAlmostEqual(lon / KM_LON, 50.0, places=4)
        self.assertEqual(p.place("N-1", "45", 10.0), (None, "noname"))

    def test_reasons(self):
        p = posts(post("A", 1, 0.0))
        self.assertEqual(p.place(None, "28", 1.0), (None, "noroad"))
        self.assertEqual(p.place("B", "28", 1.0), (None, "noname"))
        out = sc.Posts([post("A", 1, 0.0)], lambda pt: None)
        self.assertEqual(out.outside, 1)


class Proj:
    """Lon/lat as map km; points south of 30° go 100 km east (an inset), those in `hidden` are under its box."""

    def __init__(self, hidden=()):
        self.hidden = set(hidden)

    def __call__(self, lon, lat):
        return (lon + 100, lat) if lat < 30 else (lon, lat)

    def occluded(self, lon, lat):
        return (lon, lat) in self.hidden


class CellTest(unittest.TestCase):
    def setUp(self):
        self.grid = HexGrid(1.0, 200, 60)
        self.owner = [-1] * self.grid.size
        self.land = self.grid.cell_at(10.0, 40.0)
        self.owner[self.land] = 0

    def test_own_hex(self):
        self.assertEqual(sc.to_cell(self.grid, Proj(), self.owner, self.owner, (10.0, 40.0), 0), self.land)

    def test_canary_inset(self):
        g, owner = self.grid, self.owner
        inset = g.cell_at(110.0, 20.0)
        owner[inset] = 1
        self.assertEqual(sc.to_cell(g, Proj(), owner, owner, (10.0, 20.0), 1), inset)  # drawn in the inset
        self.assertEqual(owner[g.cell_at(10.0, 20.0)], -1)  # not where its lon/lat would fall

    def test_sea_to_land_within_one_ring(self):
        g, owner = self.grid, self.owner
        sea = g.neighbours(self.land)[0]
        x, y = g.center(*g.col_row(sea))
        self.assertEqual(sc.to_cell(g, Proj(), owner, owner, (x, y), 0), self.land)
        far = g.cell_at(x + 6, y)
        fx, fy = g.center(*g.col_row(far))
        self.assertEqual(sc.to_cell(g, Proj(), owner, owner, (fx, fy), 0), -1)

    def test_unpublished_province_moves_to_its_neighbour(self):
        g, owner = self.grid, list(self.owner)
        out = g.neighbours(self.land)[0]
        owner[out] = 5  # Cataluña, say
        allowed = [-1 if o == 5 else o for o in owner]
        x, y = g.center(*g.col_row(out))
        self.assertEqual(sc.to_cell(g, Proj(), owner, allowed, (x, y), 0), self.land)

    def test_hidden_under_the_inset_box(self):
        self.assertEqual(sc.to_cell(self.grid, Proj(hidden=[(10.0, 40.0)]), self.owner, self.owner, (10.0, 40.0), 0), -1)


class GroupsTest(unittest.TestCase):
    SPECIES = {"0": {"label": "Animal no identificado", "kind": "unknown"}, "1": {"label": "Ave", "kind": "wild"},
               "3": {"label": "Ciervo", "kind": "wild"}, "5": {"label": "Corzo", "kind": "wild"},
               "8": {"label": "Jabalí", "kind": "wild"}, "17": {"label": "Zorro", "kind": "wild"},
               "19": {"label": "Ave", "kind": "domestic"}, "20": {"label": "Canino", "kind": "domestic"},
               "26": {"label": "Vacuno", "kind": "domestic"}}

    def test_groups_from_labels_and_kinds(self):
        got = {g["id"]: (g["codes"], g["kind"]) for g in sc.groups(self.SPECIES)}
        self.assertEqual(got, {"jabali": ([8], "wild"), "corzo": ([5], "wild"), "ciervo": ([3], "wild"),
                               "perro": ([20], "domestic"), "otros_silv": ([1, 17], "wild"),
                               "otros_dom": ([19, 26], "domestic"), "sin_id": ([0], "unknown")})

    def test_a_missing_label_fails(self):
        with self.assertRaises(ValueError):
            sc.groups({k: v for k, v in self.SPECIES.items() if v["label"] != "Corzo"})


def doc(cells, prov, sp=None, agreement=(10, 9, 1, 0, 0)):
    n = len(cells)
    return {
        "species": [{"id": "a"}, {"id": "b"}],
        "crashes": {"prov": prov, "cell": cells, "sp": sp or [0] * n, "month": [1] * n, "hour": [0] * n,
                    "road": [0] * n, "km": [0] * n},
        "unplaced": {"nopost": sum(c < 0 for c in cells)},
        "agreement": dict(zip(("with_muni", "inside", "within2", "within5", "beyond5"), agreement)),
    }


class ProblemsTest(unittest.TestCase):
    OWNER = [0, 0, 1, 2, 3]  # province 3 is unpublished; 0 and 1 are neighbours, 2 is far away
    NEIGHBOURS = {0: {1}, 1: {0, 2}, 2: {1}}

    def check(self, d, total=None, gz=1000):
        return sc.problems(d, total if total is not None else len(d["crashes"]["cell"]), self.OWNER, self.NEIGHBOURS,
                           {3}, gz)

    def test_good(self):
        self.assertEqual(self.check(doc([0] * 19 + [-1], [0] * 20)), [])

    def test_each_rule(self):
        cases = {
            "the source": (doc([0] * 20, [0] * 20), {"total": 21}),
            "species": (doc([0] * 20, [0] * 20, sp=[0] * 19 + [5]), {}),
            "placed": (doc([0] * 18 + [-1, -1], [0] * 20), {}),
            "agreement": (doc([0] * 20, [0] * 20, agreement=(100, 90, 7, 2, 1)), {}),
            "neighbours": (doc([0] * 19 + [3], [2] * 20), {}),
            "Cataluña": (doc([4] * 20, [3] * 20), {}),
            "range": (doc([0] * 19 + [99], [0] * 20), {}),
            "gzipped": (doc([0] * 20, [0] * 20), {"gz": sc.GZIP_BUDGET + 1}),
        }
        for name, (d, kw) in cases.items():
            with self.subTest(name):
                self.assertTrue(self.check(d, **kw), name)
        bad = doc([0] * 20, [0] * 20)
        bad["crashes"]["km"] = bad["crashes"]["km"][:-1]
        self.assertIn("crash columns of different lengths", self.check(bad))
        bad = doc([0] * 19 + [-1], [0] * 20)
        bad["unplaced"] = {"nopost": 2}
        self.assertIn("unplaced reasons do not add up", self.check(bad))


@unittest.skipUnless((DATA / "choques_animales.json").exists(), "choques_animales.json not built")
class ShippedTest(unittest.TestCase):
    def test_the_file_passes_its_check(self):
        results = sc.check(DATA)
        self.assertFalse([m for s, m in results if s == "FAIL"], results)
        self.assertTrue((DATA / "choques_animales.en.json").exists())

    def test_cataluna_and_pais_vasco_are_out(self):
        d = json.loads((DATA / "choques_animales.json").read_text())
        world = json.loads((DATA / "world.json").read_text())
        out = {k for k, s in enumerate(world["states"]) if s["fips"] in ("08", "17", "25", "43", "01", "20", "48")}
        self.assertEqual(set(d["out_cells"]), {i for i, o in enumerate(world["owner"]) if o in out})
        self.assertEqual({k for k, p in enumerate(d["provinces"]) if p is None}, out)


if __name__ == "__main__":
    unittest.main()
