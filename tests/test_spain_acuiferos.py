"""The groundwater lens and acuiferos.json (pipeline/build/spain_acuiferos.py, DECISIONS A136, A137, E383-E385) on a
tiny grid with an identity projection: superimposed bodies, the MIN_SHARE rule and its fallback, null hexes, labels
by km², the file's contract and check()'s failures."""

import copy
import unittest
from unittest import mock

from pipeline.build import spain_acuiferos as A
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(radius=10.0, cols=3, rows=1)  # centres at x = 0, 17.32, 34.64
HEX_KM2 = 1.5 * 3 ** 0.5 * 100  # 259.8
WORLD = {"owner": [0, 0, 0], "county_samples": [[0] * 7, [0] * 7, [0] * 7]}  # three land hexes


def box(x0, x1, y0, y1):
    return [[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]


def body(name, quant, chem, rings, district="ES040"):
    return {"code": name, "name": name, "district": district, "quant": quant, "chem": chem, "quant_conf": 2,
            "chem_conf": 3, "quant_year": "2018", "chem_year": "2015-2019", "quant_target": "2022-2027",
            "chem_target": "2016-2021", "extraction_impact": False, "saline_impact": False, "rings": rings}


# Hex 0: a deep body poor in quantity and a shallow one poor in chemistry, both over the whole of it (superimposed),
# and a sliver poor in both. Hex 1: only a sliver of a good body (under MIN_SHARE). Hex 2: nothing.
BODIES = [
    body("Profundo", "malo", "bueno", [box(-7, 7, -7, 7)]),  # 196 km² in hex 0
    body("Somero", "bueno", "malo", [box(-6, 6, -6, 6)]),  # 144 km²
    body("Borde", "malo", "malo", [box(-8, -7, -1, 1)]),  # 2 km² in hex 0
    body("Esquina", "bueno", "bueno", [box(15, 20, -2, 2)]),  # 20 km² in hex 1
]
DATA = {"plan": "2022-2027", "updated": "2025-06-15", "bodies": BODIES,
        "districts": {"ES040": {"es": "Guadiana", "en": "Guadiana"}}}


def computed():
    return A.compute(WORLD, lambda x, y: (x, y), GRID, DATA)


class RuleTest(unittest.TestCase):
    def test_superimposed_bodies_count_separately(self):
        got = computed()
        self.assertEqual(got["labels"][0], [0, 1])  # by km²; the sliver is under MIN_SHARE
        self.assertEqual(got["values"][0], 3)  # quantitative from one body, chemical from the other

    def test_the_largest_body_counts_alone_under_min_share(self):
        got = computed()
        self.assertEqual(got["labels"][1], [3])
        self.assertEqual(got["values"][1], 0)
        self.assertEqual(got["fallbacks"], [1])

    def test_no_body_is_null(self):
        got = computed()
        self.assertIsNone(got["values"][2])
        self.assertIsNone(got["labels"][2])

    def test_hexes_and_touched(self):
        got = computed()
        self.assertEqual(got["hexes"], [1, 1, 0, 1])
        self.assertEqual(got["touched"], [1, 1, 1, 1])
        self.assertAlmostEqual(got["areas"][0], 196.0)

    def test_sea_hexes_take_nothing(self):
        got = A.compute({**WORLD, "owner": [-1, 0, 0]}, lambda x, y: (x, y), GRID, DATA)
        self.assertEqual(got["values"][0], None)
        self.assertEqual(got["touched"], [0, 0, 0, 1])

    def test_unknown_status_fails(self):
        data = {**DATA, "bodies": [body("X", None, "bueno", [box(-7, 7, -7, 7)])]}
        with self.assertRaisesRegex(ValueError, "unknown status"):
            A.compute(WORLD, lambda x, y: (x, y), GRID, data)

    def test_categories(self):
        self.assertEqual([A.category(BODIES, c) for c in ([3], [1], [0], [2], [0, 1])], [0, 1, 2, 3, 3])


class FileTest(unittest.TestCase):
    def setUp(self):
        self.got = computed()
        self.lens = A.lens(DATA, self.got, WORLD["owner"])
        self.doc = A.doc(DATA, self.got)

    def test_lens_and_file(self):
        self.assertEqual([c["id"] for c in self.lens["categories"]], ["bueno", "quimico", "cuantitativo", "ambos"])
        self.assertEqual(self.lens["places_from"], A.FILE)
        self.assertEqual(self.doc["names"][0], {"es": "Profundo (Guadiana): cuantitativo malo, químico bueno",
                                                "en": "Profundo (Guadiana): quantitative poor, chemical good"})
        self.assertEqual(self.doc["bodies"][2]["hexes"], 0)
        self.assertEqual(self.doc["bodies"][2]["land_hexes"], 1)
        self.assertIn("Ministerio para la Transición Ecológica y el Reto Demográfico", self.lens["description"]["es"])
        # the file carries what the advisor reads, nothing more
        self.assertEqual(set(self.doc["bodies"][0]), {"code", "name", "district", "quant", "chem", "quant_conf",
                                                      "quant_target", "km2", "hexes", "land_hexes"})

    def test_the_description_quotes_the_legend(self):
        for lang, (open_q, close_q) in (("es", "«»"), ("en", "“”")):
            with self.subTest(lang=lang):
                d = self.lens["description"][lang]
                self.assertIn(open_q + A.CATEGORIES[3][1][lang] + close_q, d)
                self.assertIn(open_q + A.NULL_LABEL[lang] + close_q, d)
                if lang == "en":
                    self.assertNotIn("«", d)

    def check(self, lens=None, doc=None, owner=(0, 0, 0)):
        return A.check_doc(lens or self.lens, doc or self.doc, list(owner), BODIES)

    def test_check_passes(self):
        out = self.check()
        self.assertEqual([lvl for lvl, _ in out], ["FAIL"], out)  # 2 of 3 land hexes: under MIN_COVER
        self.assertIn("under 80%", out[0][1])
        doc = copy.deepcopy(self.doc)
        lens = copy.deepcopy(self.lens)
        doc["labels"][2], lens["values"][2] = [3], 0
        doc["bodies"][3]["hexes"], doc["bodies"][3]["land_hexes"] = 2, 2
        self.assertEqual([lvl for lvl, _ in self.check(lens, doc)], ["PASS"])

    def test_check_catches_a_tampered_category_and_labels(self):
        lens = copy.deepcopy(self.lens)
        lens["values"][0] = 1
        self.assertTrue(any("not that of their bodies" in m for _, m in self.check(lens=lens)))
        doc = copy.deepcopy(self.doc)
        doc["labels"][0] = [0]  # the chemical body dropped: category 2, not 3
        self.assertTrue(any("not that of their bodies" in m for _, m in self.check(doc=doc)))
        doc = copy.deepcopy(self.doc)
        doc["labels"][2] = [3]
        self.assertTrue(any("labels and no value" in m for _, m in self.check(doc=doc)))
        lens = copy.deepcopy(self.lens)
        lens["values"][2] = 4
        self.assertTrue(any("outside 0..3" in m for _, m in self.check(lens=lens)))

    def test_check_counts_and_explained(self):
        doc = copy.deepcopy(self.doc)
        doc["bodies"][0]["quant"] = "bueno"
        self.assertTrue(any("the interim" in m for _, m in self.check(doc=doc)))
        doc = copy.deepcopy(self.doc)
        doc["bodies"][3]["land_hexes"] = 0
        doc["bodies"][3]["hexes"] = 0
        self.assertTrue(any("not in EXPLAINED" in m for _, m in self.check(doc=doc)))
        # EXPLAINED goes by code: the same name in another district is not excused
        with mock.patch.dict(A.EXPLAINED, {"Esquina": "test"}, clear=True):
            notes = self.check(doc=doc)
            self.assertIn(("NOTE", "acuiferos: Esquina (Esquina) falls on no land hex: test"), notes)
            doc["bodies"][3]["code"] = "ES999"
            self.assertTrue(any("not in EXPLAINED" in m for _, m in self.check(doc=doc)))
        lens = copy.deepcopy(self.lens)
        lens["categories"] = lens["categories"][:3]
        self.assertTrue(any("categories" in m for _, m in self.check(lens=lens)))


if __name__ == "__main__":
    unittest.main()
