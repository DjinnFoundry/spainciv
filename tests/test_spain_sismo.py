"""sismo.json's builder (pipeline/build/spain_sismo.py) on a toy world: the rest of a province, a hex's unit, the
default cut, where an epicentre falls, and check_doc() on a file built from the toy. No network, no interims."""

import copy
import unittest
from unittest import mock

from pipeline.build import spain_sismo as B
from pipeline.build.world import FOREIGN, WATER
from pipeline.core.lang import Text
from pipeline.core.hexgrid import HexGrid

BANDS = [{"label": "Antes de 1900", "from": None, "to": 1899}] + [
    {"label": f"De {a} a {b}", "from": a, "to": b} for a, b in
    ((1900, 1920), (1921, 1940), (1941, 1950), (1951, 1960), (1961, 1970), (1971, 1980), (1981, 1990), (1991, 2000),
     (2001, 2010), (2011, 2020))]


def counts(principal, no_consta=0):
    return {"principal": principal, "no_consta": no_consta, "total": sum(principal) + no_consta}


MURCIA = [1] * 11
LORCA = [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]
HOMES = {
    "bands": BANDS,
    "spain": counts([10, 10, 10, 10, 10, 10, 30, 30, 30, 10, 10], 5),
    "provinces": {"30": counts([3] * 11, 2), "51": counts([1] * 11)},
    "municipalities": {"30024": {"name": "Lorca", **counts(LORCA, 1)},
                       "51001": {"name": "Ceuta", **counts([1] * 11)}},
}
# Six hexes: water, Lorca, another Murcian municipality, foreign land, Ceuta, Lorca again.
WORLD = {"owner": [WATER, 0, 0, FOREIGN, 1, 0], "county": [-1, 0, 1, -1, 2, 0],
         "counties": ["30024", "30030", "51001"], "states": ["30", "51"]}


class UnitsTest(unittest.TestCase):
    def test_rest_of_province_and_empty_rests_dropped(self):
        us = B.units(HOMES)
        self.assertEqual([u["code"] for u in us], ["30024", "51001", "30r"])  # Ceuta's rest has nothing left
        rest = us[2]
        self.assertEqual(rest["principal"], [3, 3, 3, 3, 3, 3, 2, 3, 3, 3, 3])
        self.assertEqual((rest["no_consta"], rest["total"], rest["rest_of"]), (1, 33, ["30024"]))
        self.assertEqual(rest["name"], Text(es="Resto de la provincia de Murcia", en="Rest of the province of Murcia"))

    def test_a_hex_takes_its_municipality_or_the_rest(self):
        us = B.units(HOMES)
        self.assertEqual(B.unit_of_cells(WORLD, us), [None, 0, 2, None, 1, 0])

    def test_a_listed_municipality_with_more_than_its_province_fails(self):
        bad = copy.deepcopy(HOMES)
        bad["municipalities"]["30024"] = {"name": "Lorca", **counts([9] * 11)}
        with self.assertRaises(RuntimeError):
            B.units(bad)

    def test_default_cut_is_the_half_edge(self):
        # Spain: 60 of 170 before 1971, 90 before 1981 (half is 85): 1981
        self.assertEqual(B.default_cut(HOMES["spain"]["principal"], BANDS), 1981)
        self.assertEqual(B.default_cut([10] + [0] * 10, BANDS), 1900)
        self.assertEqual(B.default_cut([0] * 10 + [5], BANDS), 2011)

    def test_band_names(self):
        names = B.band_names(BANDS)
        self.assertEqual(names[0], Text(es="Antes de 1900", en="Before 1900"))
        self.assertEqual(names[-1], Text(es="De 2011 a 2020", en="2011 to 2020"))


class PlaceTest(unittest.TestCase):
    class Proj:
        def __init__(self, occluded=()):
            self.hidden = set(occluded)

        def __call__(self, lon, lat):
            return lon, lat

        def occluded(self, lon, lat):
            return (lon, lat) in self.hidden

    def test_land_sea_abroad_and_under_the_inset(self):
        grid = HexGrid(1.0, 3, 2)
        world = {"owner": [0, WATER, FOREIGN, 0, 0, 0], "states": ["30"]}
        at = lambda lon, lat, proj=self.Proj(): B.place(world, proj, grid, lon, lat)  # noqa: E731
        cx = lambda c: grid.center(*grid.col_row(c))  # noqa: E731
        self.assertEqual(at(*cx(0)), 0)
        self.assertEqual(at(*cx(1)), "sea")
        self.assertEqual(at(*cx(2)), "abroad")
        self.assertEqual(at(-50, -50), "abroad")  # off the grid
        self.assertEqual(at(*cx(0), proj=self.Proj([cx(0)])), "abroad")  # hidden under the Canary inset


class ClaimsTest(unittest.TestCase):
    # Four hexes of province 30 in a row, 10 km apart: 30030 (listed) owns the first two, two small municipalities the
    # others. Lorca's samples fall in hex 2; Cartagena's centre is 1 km from hex 1, Molina's 1 km from hex 0.
    WORLD = {"grid": {"radius": 10 / 3 ** 0.5, "cols": 4, "rows": 1}, "owner": [0, 0, 0, 0], "states": ["30"],
             "county": [0, 0, 1, 2], "counties": ["30030", "30900", "30901", "30024"],
             "county_samples": [[0] * 7, [0] * 7, [1, 1, 1, 1, 3, 3, 3], [2] * 7]}
    LISTED = {"30030": 50, "30024": 10, "30016": 9, "30027": 8}
    POINTS = {"30030": (5, 0), "30024": (500, 0), "30016": (9, 0), "30027": (1, 0)}

    def test_a_municipality_without_a_hex_claims_one_near_it(self):
        taken, folded = B.claims(self.WORLD, self.LISTED, self.POINTS)
        self.assertEqual(taken, {2: "30024", 1: "30016"})  # Lorca by its samples, Cartagena by distance
        self.assertEqual(folded, ["30027"])  # hex 0 is 30030's last; hex 1 went to Cartagena; hex 2 is 19 km away

    def test_the_fewest_options_choose_first(self):
        listed = {**self.LISTED, "30027": 99}  # Molina is bigger, but both have two options: it now chooses first
        taken, folded = B.claims(self.WORLD, listed, self.POINTS)
        self.assertEqual((taken, folded), ({2: "30024", 0: "30027"}, ["30016"]))

    def test_folded_municipalities_stay_in_the_rest(self):
        homes = copy.deepcopy(HOMES)
        homes["municipalities"]["30016"] = {"name": "Cartagena", **counts([1] + [0] * 10)}
        us = B.units(homes, {"30016": "Cartagena"}, folded=["30016"])
        self.assertEqual([u["code"] for u in us], ["30024", "51001", "30r"])
        rest = us[2]
        self.assertEqual((rest["rest_of"], rest["with"]), (["30024"], ["Cartagena"]))
        self.assertEqual(rest["principal"][0], 3)  # Cartagena's dwelling stays in the rest

    def test_a_claimed_hex_takes_the_claimant(self):
        us = B.units(HOMES)
        self.assertEqual(B.unit_of_cells(WORLD, us, {2: "30024"}), [None, 0, 0, None, 1, 0])


class CheckTest(unittest.TestCase):
    # WORLD plus a hex of Granada (18) for Arenas del Rey 1884.
    WORLD = {"owner": WORLD["owner"] + [2], "county": WORLD["county"] + [3], "counties": WORLD["counties"] + ["18900"],
             "states": ["30", "51", "18"]}
    FAKES = [f"30{k:03d}" for k in range(900, 1049)]  # 149 listed municipalities without a hex, to reach 151

    def setUp(self):
        patch = mock.patch.dict(B.FOLDED, {code: "toy" for code in self.FAKES}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def toy(self):
        nodes = [[round(lon * 10), round(lat * 10), v] for _, lon, lat, v in B.ANCHORS] + [[30, 400, 0.04]]
        nodes += [[i, 0, 0.01] for i in range(B.NODE_COUNT[0] - len(nodes))]
        grid_src = {"nodes": nodes, "floor_nodes": 1}
        land = [c for c, o in enumerate(self.WORLD["owner"]) if o >= 0]
        quakes = [{"id": "1979", "cell": 6, "province": "18"}, {"id": "1060340", "cell": 1, "province": "30"}]
        catalogue = {"rows": 4}
        homes = copy.deepcopy(HOMES)
        homes["provinces"] = {f"{p:02d}": counts([0] * 11) for p in range(1, 53)}
        homes["provinces"]["30"] = counts([3] * 11, 2)
        homes["provinces"]["51"] = counts([1] * 11)
        homes["spain"] = counts([4] * 11, 2)
        homes["municipalities"].update({code: {"name": code, **counts([0] * 11)} for code in self.FAKES})
        us = B.units(homes, folded=self.FAKES)
        doc = {"pga": [None if c not in land else 100 for c in range(len(self.WORLD["owner"]))], "pga_domain": [0, 100],
               "pga_floor_nodes": 1, "bands": BANDS, "spain": homes["spain"], "units": us,
               "unit_of": B.unit_of_cells(self.WORLD, us), "folded": self.FAKES,
               "default_cut": B.default_cut(homes["spain"]["principal"], BANDS), "quakes": quakes,
               "left_out": {"abroad": 1, "sea": 1}, "rows": 4}
        return doc, grid_src, catalogue, homes

    def test_a_toy_passes(self):
        doc, grid_src, catalogue, homes = self.toy()
        got = B.check_doc(doc, self.WORLD, grid_src, catalogue, homes)
        self.assertEqual(got[-1][0], "PASS", got[-1][1])

    def test_each_rule_fails(self):
        def lose_lorca(d, g, c, h):
            d["unit_of"] = [None if u == 0 else u for u in d["unit_of"]]

        cases = {
            "default_cut": lambda d, g, c, h: d.update(default_cut=1951),
            "add up to 9 rows": lambda d, g, c, h: c.update(rows=9),
            "pga_floor_nodes": lambda d, g, c, h: d.update(pga_floor_nodes=7),
            "without a PGA": lambda d, g, c, h: d["pga"].__setitem__(1, None),
            "fewer than 99%": lambda d, g, c, h: (B.EXPLAINED.update({1: "toy"}), d["pga"].__setitem__(1, None)),
            "PGA at Lorca": lambda d, g, c, h: g["nodes"].__setitem__(0, [-17, 377, 0.29]),
            "outside": lambda d, g, c, h: g["nodes"].append([1, 1, 0.31]),
            "151": lambda d, g, c, h: h["municipalities"].pop("30900"),
            "total less": lambda d, g, c, h: d["units"][0]["principal"].__setitem__(0, 99),
            "do not add up to Spain": lambda d, g, c, h: h["provinces"]["51"]["principal"].__setitem__(0, 2),
            "Lorca 2011": lambda d, g, c, h: d["quakes"][1].update(cell=4),
            "Arenas del Rey": lambda d, g, c, h: d["quakes"][0].update(cell=1),
            "without a hex and not in FOLDED (30024)": lose_lorca,
            "FOLDED lists 30016": lambda d, g, c, h: B.FOLDED.update({"30016": "toy"}),
            "gzipped": None,
        }
        for word, change in cases.items():
            with self.subTest(word=word), mock.patch.dict(B.EXPLAINED), mock.patch.dict(B.FOLDED):
                doc, grid_src, catalogue, homes = self.toy()
                size = 0
                if change:
                    change(doc, grid_src, catalogue, homes)
                else:
                    size = 61_000
                got = B.check_doc(doc, self.WORLD, grid_src, catalogue, homes, size)
                self.assertEqual(got[-1][0], "FAIL", word)
                self.assertIn(word, got[-1][1])


if __name__ == "__main__":
    unittest.main()
