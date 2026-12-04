"""The «Radón en casa» lens and radon.json (pipeline/build/spain_radon.py, DECISIONS A386, E695, E697) on a tiny grid
with an identity projection: the plurality rule and its tie, the share lines' rounding and cut, the order of the
tooltip lines, the lens's contract and check()'s failures; nothing on the US map."""

import copy
import unittest

from pipeline.build import spain_radon as R
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import num
from pipeline.countries import using

GRID = HexGrid(radius=10.0, cols=3, rows=1)  # centres at x = 0, 17.32, 34.64
WORLD = {"owner": [0, 0, 0], "county_samples": [[0] * 7, [0] * 7, [0] * 7]}  # three land hexes
IDENTITY = lambda x, y: (x, y)  # noqa: E731


def box(x0, x1, y0, y1):
    return [[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]


# Hex 0: «> 400» on 6 × 10 km of a 6-by-10 strip and «101-200» on a 4-by-10 one: «> 400» wins. Hex 1: «101-200» and
# «201-300» on two equal strips: the tie goes to the higher. Hex 2: no class.
RINGS = [[], [box(-5, -1, -5, 5), box(13, 17, -5, 5)], [box(17, 21, -5, 5)], [], [box(-1, 5, -5, 5)]]
CSN = {"rings": RINGS, "area_km2": [0.0, 1.0, 49.0, 0.0, 50.0]}  # as the hexes: half and half
GEOIDS = ["28047", "28001", "28002", "28003"]
CTE = {"zones": {"28047": 2, "28001": 1, "28003": 1}, "rows": 3}
NAMES = {"28047": "Collado Villalba", "28001": "Acebeda (La)", "28002": "Ajalvir", "28003": "Alameda del Valle"}
# residents of each municipality on each hex: (municipality index, people)
WEIGHTS = [[(1, 30.0), (0, 500.0), (2, 900.0)], [(3, 10.0)], [(0, 5.0)]]
POPS = [505, 30, 900, 10]


def computed(world=WORLD):
    return R.compute(world, IDENTITY, GRID, CSN)


class RuleTest(unittest.TestCase):
    def test_plurality_and_tie(self):
        got = computed()
        self.assertEqual(got["values"], [4, 2, None])
        self.assertAlmostEqual(got["shares"][0][4], 0.6)
        self.assertAlmostEqual(got["shares"][0][1], 0.4)

    def test_plurality_function(self):
        self.assertEqual(R.plurality([0.1, 0.45, 0.45, 0, 0]), 2)
        self.assertEqual(R.plurality([0, 0, 0.2, 0.1, 0.7]), 4)
        self.assertIsNone(R.plurality(None))

    def test_sea_hexes_take_nothing(self):
        got = computed({**WORLD, "owner": [-1, 0, 0]})
        self.assertIsNone(got["values"][0])
        self.assertIsNone(got["shares"][0])

    def test_share_lines_round_and_cut(self):
        self.assertEqual(R.share_lines([0.04, 0.06, 0.34, 0.56, 0.0]), [(3, 6), (2, 3), (1, 1)])
        self.assertEqual(R.share_lines([0.0, 0.5, 0.0, 0.0, 0.5]), [(4, 5), (1, 5)])  # a tie: the higher first
        self.assertEqual(R.share_lines([0.0, 1.0, 0.0, 0.0, 0.0]), [(1, 10)])
        self.assertEqual(R.rounded(0.149), 1)
        self.assertEqual(R.rounded(0.151), 2)

    def test_share_line_text(self):
        self.assertEqual(R.share_line(4, 6), {"es": "Más de 400 Bq/m³ en el 60 % de su tierra",
                                              "en": "Over 400 Bq/m³ on 60% of its land"})
        self.assertEqual(R.share_line(1, 10)["es"], "De 101 a 200 Bq/m³ en toda su tierra")


class FileTest(unittest.TestCase):
    def setUp(self):
        self.got = computed()
        self.names, self.labels = R.labels(self.got["shares"], WEIGHTS, GEOIDS, CTE["zones"], NAMES)
        self.lens = R.lens(CSN, CTE, self.got["values"], POPS, GEOIDS, 2025)
        self.doc = {"version": 1, "names": self.names, "labels": self.labels}

    def lines(self, c):
        return [self.names[i]["es"] for i in self.labels[c]]

    def test_label_order(self):
        # share lines largest first, then the listed municipalities by residents on the hex (Ajalvir is not listed)
        self.assertEqual(self.lines(0), ["Más de 400 Bq/m³ en el 60 % de su tierra",
                                         "De 101 a 200 Bq/m³ en el 40 % de su tierra",
                                         "Collado Villalba: zona II del CTE, actuación prioritaria",
                                         "Acebeda (La): zona I del CTE"])
        self.assertEqual(self.lines(1), ["De 201 a 300 Bq/m³ en el 50 % de su tierra",
                                         "De 101 a 200 Bq/m³ en el 50 % de su tierra",
                                         "Alameda del Valle: zona I del CTE"])
        self.assertIsNone(self.labels[2])
        self.assertEqual(self.names[-1]["en"], "Collado Villalba: CTE zone II, priority action")

    def test_names_order(self):
        # the share lines by class and share, then the municipalities by code
        self.assertEqual([n["es"].split(":")[0] for n in self.names[4:]],
                         ["Acebeda (La)", "Alameda del Valle", "Collado Villalba"])
        self.assertEqual(self.names[0]["es"], "De 101 a 200 Bq/m³ en el 40 % de su tierra")

    def test_at_most_eight_lines(self):
        weights = [[(k, 100.0 - k) for k in range(12)], [], []]
        geoids = [f"28{k:03d}" for k in range(12)]
        names, labels = R.labels(self.got["shares"], weights, geoids, {g: 1 for g in geoids}, {})
        self.assertEqual(len(labels[0]), R.MAX_LINES)
        self.assertEqual(len(names), 4 + R.MAX_LINES - 2)  # municipalities past the eighth line get no name

    def test_lens(self):
        lens = self.lens
        self.assertEqual((lens["id"], lens["group"], lens["format"], lens["higher_is"]),
                         ("radon", "hazards", "category", "bad"))
        self.assertEqual([c["id"] for c in lens["categories"]], ["hasta_100", "101_200", "201_300", "301_400",
                                                                 "mas_400"])
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])
        self.assertEqual((lens["source"], lens["also_sources"], lens["places_from"]),
                         ("csn_radon", ["cte_radon", "ine_padron"], "radon"))
        self.assertIn("por encima del nivel de referencia", lens["categories"][3]["description"]["es"])
        self.assertNotIn("nivel de referencia", lens["categories"][2]["description"]["es"])
        d = lens["description"]
        self.assertIn("Mapa del Potencial de Radón de España CSN, 2017", d["es"])
        self.assertIn("en ningún caso puede considerarse sustitutiva", d["es"])
        self.assertIn("505 personas, el 35 % del Padrón de 2025", d["es"])  # 505 of 1445 residents
        self.assertNotIn("«", d["en"])

    def check(self, lens=None, doc=None, owner=(0, 0, 0), got=None):
        return R.check_doc(lens or self.lens, doc or self.doc, list(owner), got or self.got, CSN, CTE)

    def test_check(self):
        out = self.check()
        self.assertEqual([lvl for lvl, _ in out], ["FAIL"], out)  # 2 of 3 land hexes: under MIN_COVER
        self.assertIn("under 99%", out[0][1])
        self.assertEqual([lvl for lvl, _ in self.check(owner=(0, 0, -1))], ["PASS"])

    def test_check_failures(self):
        sea = (0, 0, -1)
        lens = copy.deepcopy(self.lens)
        lens["values"][1] = 1
        self.assertTrue(any("recomputation" in m for _, m in self.check(lens=lens, owner=sea)))
        doc = copy.deepcopy(self.doc)
        doc["labels"][2] = [0]
        self.assertTrue(any("labels and no value" in m for _, m in self.check(doc=doc, owner=sea)))
        lens = copy.deepcopy(self.lens)
        lens["values"][2] = 0
        self.assertTrue(any("values off land" in m for _, m in self.check(lens=lens, owner=sea)))
        lens["values"][2] = 5
        self.assertTrue(any("outside 0..4" in m for _, m in self.check(lens=lens, owner=sea)))
        lens = copy.deepcopy(self.lens)
        lens["description"] = {"es": "sin cifra", "en": "no figure"}
        self.assertTrue(any("zone II" in m for _, m in self.check(lens=lens, owner=sea)))
        doc = copy.deepcopy(self.doc)
        doc["names"].append({"es": "x", "en": "x"})
        self.assertTrue(any("no hex shows" in m for _, m in self.check(doc=doc, owner=sea)))

    def test_check_drift(self):
        csn = {**CSN, "area_km2": [0.0, 10.0, 40.0, 0.0, 130.0]}  # far from the hexes' shares
        out = R.check_doc(self.lens, self.doc, [0, 0, -1], self.got, csn, CTE)
        self.assertTrue(any("drift" in m for _, m in out))

    def test_zone_count_in_description(self):
        self.assertIn(num(1, 0, "es") + " de la zona II", self.lens["description"]["es"])


class CountryTest(unittest.TestCase):
    def test_us_map_gets_nothing(self):
        with using("us"):
            self.assertEqual(R.check("/nonexistent"), [])
        self.assertEqual(R.COUNTRIES, ("es",))


if __name__ == "__main__":
    unittest.main()
