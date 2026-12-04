"""The «Radón en casa» lens and radon.json (pipeline/build/spain_radon.py, DECISIONS A386, E695, E697) on a tiny grid
with an identity projection: the plurality rule and its tie, the share lines' largest-remainder rounding and cut, the
place every listed municipality gets, the order of the tooltip lines, the lens's contract and check()'s failures;
nothing on the US map."""

import copy
import unittest
from unittest import mock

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
CSN = {"rings": RINGS, "area_km2": [0.0, 80.0, 40.0, 0.0, 60.0]}  # as the rings spread over the hexes
GEOIDS = ["28047", "28001", "28002", "28003"]
CTE = {"zones": {"28047": 2, "28001": 1, "28003": 1}, "rows": 3}
NAMES = {"28047": "Collado Villalba", "28001": "Acebeda (La)", "28002": "Ajalvir", "28003": "Alameda del Valle"}
# residents of each municipality on each hex: (municipality index, people)
WEIGHTS = [[(1, 30.0), (0, 500.0), (2, 900.0)], [(3, 10.0)], [(0, 5.0)]]
POPS = [505, 30, 900, 10]
SOURCES = [{"id": "csn_radon", "vintage": "CSN, 2017"}, {"id": "cte_radon", "vintage": "RD 732/2019"},
           {"id": "ine_padron", "vintage": "INE Padrón 2025"}]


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
        self.assertEqual(R.share_lines([0.04, 0.06, 0.34, 0.56, 0.0]), [(3, 6, False), (2, 3, False), (1, 1, False)])
        self.assertEqual(R.share_lines([0.0, 0.5, 0.0, 0.0, 0.5]), [(4, 5, False), (1, 5, False)])  # tie: higher first
        self.assertEqual(R.share_lines([0.0, 1.0, 0.0, 0.0, 0.0]), [(1, 10, True)])

    def test_share_lines_never_add_up_to_over_100(self):
        # rounded each on its own, 0.45/0.45/0.10 gave 50 % + 50 % + 10 %; A Pastoriza showed 70 + 30 + 10
        got = R.share_lines([0.0, 0.45, 0.45, 0.10, 0.0])
        self.assertEqual(sum(t for _, t, _ in got), 10)
        self.assertEqual(got, [(2, 5, False), (1, 4, False), (3, 1, False)])  # the remainder tie goes to the higher
        got = R.share_lines([0.0, 0.26, 0.66, 0.0, 0.08])
        self.assertEqual(sum(t for _, t, _ in got), 10)
        for shares in ([0.15, 0.15, 0.15, 0.15, 0.40], [0.05, 0.05, 0.05, 0.05, 0.80], [0.33, 0.33, 0.34, 0, 0]):
            self.assertLessEqual(sum(t for _, t, _ in R.share_lines(shares)), 10, shares)

    def test_all_only_when_whole(self):
        # 0.96 with 4 % of another class is «casi toda», never «toda»
        got = R.share_lines([0.0, 0.04, 0.0, 0.0, 0.96])
        self.assertEqual(got, [(4, 10, False)])
        self.assertEqual(R.share_line(*got[0])["es"], "Más de 400 Bq/m³ en casi toda el área cartografiada")
        self.assertNotIn("toda el", R.share_line(*R.share_lines([0.0, 0.0, 0.0, 0.06, 0.94])[0])["es"])
        whole = R.share_lines([0.0, 0.003, 0.0, 0.0, 0.997])
        self.assertEqual(R.share_line(*whole[0])["es"], "Más de 400 Bq/m³ en toda el área cartografiada")

    def test_a_shown_class_rounded_to_nothing(self):
        got = R.share_lines([0.05, 0.0, 0.0, 0.37, 0.58])  # floors 0, 3, 5; the two tenths go to 0.8 and 0.7
        self.assertEqual(got, [(4, 6, False), (3, 4, False), (0, 0, False)])
        self.assertEqual(R.share_line(*got[2])["es"], "Menos de 100 Bq/m³ en menos del 10 % del área cartografiada")

    def test_share_line_text(self):
        self.assertEqual(R.share_line(4, 6), {"es": "Más de 400 Bq/m³ en el 60 % del área cartografiada",
                                              "en": "Over 400 Bq/m³ on 60% of the mapped area"})
        self.assertEqual(R.share_line(1, 10, True)["es"], "De 101 a 200 Bq/m³ en toda el área cartografiada")


class FileTest(unittest.TestCase):
    def setUp(self):
        # two hexes cannot match the CSN's shares by class within MAX_DRIFT: test_check_drift tests it on its own
        drift = mock.patch.object(R, "MAX_DRIFT", 1.0)
        drift.start()
        self.addCleanup(drift.stop)
        self.got = computed()
        self.names, self.labels, self.zone_lines = R.labels(self.got["shares"], WEIGHTS, GEOIDS, CTE["zones"], NAMES)
        self.lens = R.lens(CSN, CTE, self.got["values"], POPS, GEOIDS, 2025)
        self.doc = {"version": 1, "names": self.names, "labels": self.labels}

    def lines(self, c):
        return [self.names[i]["es"] for i in self.labels[c]]

    def test_label_order(self):
        # share lines largest first, then zone II and zone I, each by residents on the hex (Ajalvir is not listed)
        self.assertEqual(self.lines(0), ["Más de 400 Bq/m³ en el 60 % del área cartografiada",
                                         "De 101 a 200 Bq/m³ en el 40 % del área cartografiada",
                                         "Zona II del CTE, actuación prioritaria: Collado Villalba",
                                         "Zona I del CTE: Acebeda (La)"])
        self.assertEqual(self.lines(1), ["De 201 a 300 Bq/m³ en el 50 % del área cartografiada",
                                         "De 101 a 200 Bq/m³ en el 50 % del área cartografiada",
                                         "Zona I del CTE: Alameda del Valle"])
        self.assertIsNone(self.labels[2])
        self.assertEqual(self.names[-1]["en"], "CTE zone II, priority action: Collado Villalba")
        self.assertEqual(self.zone_lines, [[1, ["28001"]], [1, ["28003"]], [2, ["28047"]]])

    def test_names_order(self):
        # the share lines by class and share, then the zone lines by zone and codes
        self.assertEqual([n["es"] for n in self.names[4:]], ["Zona I del CTE: Acebeda (La)",
                                                             "Zona I del CTE: Alameda del Valle",
                                                             "Zona II del CTE, actuación prioritaria: Collado Villalba"])
        self.assertEqual(self.names[0]["es"], "De 101 a 200 Bq/m³ en el 40 % del área cartografiada")

    def test_every_listed_municipality_of_a_crowded_hex(self):
        # twelve listed municipalities on one hex all show, in one line per zone, by residents
        weights = [[(k, 100.0 - k) for k in range(12)], [], []]
        geoids = [f"28{k:03d}" for k in range(12)]
        zones = {g: 1 + k % 2 for k, g in enumerate(geoids)}
        names, labels, zone_lines = R.labels(self.got["shares"], weights, geoids, zones, {})
        self.assertEqual(len(labels[0]), 4)
        self.assertEqual(names[labels[0][2]]["es"], "Zona II del CTE, actuación prioritaria: "
                         "28001, 28003, 28005, 28007, 28009, 28011")
        self.assertEqual(names[labels[0][3]]["es"], "Zona I del CTE: 28000, 28002, 28004, 28006, 28008, 28010")
        self.assertEqual(sorted(c for _, codes in zone_lines for c in codes), geoids)

    def test_at_most_max_lines(self):
        self.assertEqual(R.MAX_LINES, len(R.CATEGORIES) + len(R.ZONE_LINE))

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
        # the CSN's FAQ, quoted with its own subject («la información de los mapas»)
        self.assertIn("preguntas frecuentes", d["es"])
        self.assertIn("la información de los mapas es «únicamente orientativa y en ningún caso puede considerarse "
                      "sustitutiva", d["es"])
        self.assertIn("edificios nuevos y en algunas obras en edificios existentes", d["es"])
        self.assertIn("new buildings and in some works on existing ones", d["en"])
        # measuring and zone II come before the method
        self.assertLess(d["es"].index("ISO 17025"), d["es"].index("MARNA"))
        self.assertLess(d["es"].index("actuación prioritaria"), d["es"].index("MARNA"))
        self.assertIn("505 personas, el 35 % del Padrón de 2025", d["es"])  # 505 of 1445 residents
        self.assertNotIn("«", d["en"])

    def check(self, lens=None, doc=None, owner=(0, 0, 0), got=None, inhabited=None, sources=None):
        return R.check_doc(lens or self.lens, doc or self.doc, list(owner), got or self.got, CSN, CTE,
                           zone_lines=self.zone_lines, names=NAMES,
                           inhabited=set(CTE["zones"]) if inhabited is None else inhabited,
                           sources=SOURCES if sources is None else sources)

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
        doc["names"].insert(0, {"es": "x", "en": "x"})
        doc["labels"] = [[i + 1 for i in ls] if ls else ls for ls in doc["labels"]]
        self.assertTrue(any("no hex shows" in m for _, m in self.check(doc=doc, owner=sea)))

    def test_check_content(self):
        sea = (0, 0, -1)
        doc = copy.deepcopy(self.doc)
        doc["labels"][0][:2] = doc["labels"][0][1::-1]  # the share lines swapped
        self.assertTrue(any("share lines differ" in m for _, m in self.check(doc=doc, owner=sea)))
        doc = copy.deepcopy(self.doc)
        doc["names"][-1] = {"es": "Zona I del CTE: Collado Villalba", "en": "x"}  # wrong zone
        self.assertTrue(any("another name or zone" in m for _, m in self.check(doc=doc, owner=sea)))
        doc = copy.deepcopy(self.doc)
        doc["names"][-1] = {"es": "Zona II del CTE, actuación prioritaria: Collado", "en": "x"}  # wrong name
        self.assertTrue(any("another name or zone" in m for _, m in self.check(doc=doc, owner=sea)))
        doc = copy.deepcopy(self.doc)
        doc["labels"][1] = doc["labels"][1][:2]  # Alameda del Valle on no hex
        out = self.check(doc=doc, owner=sea)
        self.assertTrue(any("listed municipalities with residents that no hex shows (['28003'])" in m for _, m in out))
        out = self.check(doc=doc, owner=sea, inhabited={"28047", "28001"})  # without residents, nothing to show
        self.assertFalse(any("with residents" in m for _, m in out), out)

    def test_check_vintage(self):
        sources = [s for s in SOURCES if s["id"] != "cte_radon"] + [{"id": "cte_radon", "vintage": None}]
        out = self.check(owner=(0, 0, -1), sources=sources)
        self.assertTrue(any("cte_radon has no vintage" in m for _, m in out), out)

    def test_check_drift(self):
        R.MAX_DRIFT = 0.02
        out = self.check(owner=(0, 0, -1))  # the hexes' land is half «> 400», half «201-300»; the CSN's is not
        self.assertTrue(any("drift" in m for _, m in out))
        csn = {**CSN, "area_km2": [0.0, 80.0, 40.0, 0.0, 70.0]}  # 10 km² more «> 400» than the rings
        out = R.check_doc(self.lens, self.doc, [0, 0, -1], self.got, csn, CTE, zone_lines=self.zone_lines,
                          names=NAMES, inhabited=set(), sources=SOURCES)
        self.assertTrue(any("km² spread over the hexes" in m and "mas_400" in m for _, m in out), out)

    def test_zone_count_in_description(self):
        self.assertIn(num(1, 0, "es") + " de la zona II", self.lens["description"]["es"])


class CountryTest(unittest.TestCase):
    def test_us_map_gets_nothing(self):
        with using("us"):
            self.assertEqual(R.check("/nonexistent"), [])
        self.assertEqual(R.COUNTRIES, ("es",))


if __name__ == "__main__":
    unittest.main()
