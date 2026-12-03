"""The olive oil chain lens and aceite.json (pipeline/build/spain_aceite.py, DECISIONS A156, E425, E426): the category
edges, grouped and absent provinces, the tooltip lines in both languages, check()'s failures, and nothing for the US."""

import copy
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import builders_for
from pipeline.build import spain_aceite as A
from pipeline.countries import using


def unit(community, provinces, mills, milled, bottlers=1, grouped=None):
    return {"community": community, "label": "X", "provinces": provinces, "grouped": grouped, "mills": mills,
            "milled_t": milled, "bottlers": bottlers}


SIMO = {"campaign": "2024/25", "updated": "2026-05-07",
        "units": [unit("01", ["23"], 332, 563094.0, 264), unit("01", ["41"], 92, 111876.4, 78),
                  unit("12", ["15", "27", "32", "36"], 3, 7.4, 2, grouped="todas"),
                  unit("05", ["35"], 2, 0.0, 3)],
        "spain": {"mills": 429, "milled_t": 674977.8, "bottlers": 347, "bottlers_large": 49, "operators": 64,
                  "cooperative_t": 400000.0, "industrial_t": 274977.8, "exported_t": 440000.0}}


def exports(t, eur=0.0):
    return {"olive_t": t, "olive_eur": eur, "pomace_t": 0.0}


AEAT = {"window": ["2024-10", "2025-09"], "definitive_through": "2024-12", "updated": "2026-01-27",
        "provinces": {"23": exports(88987.8, 4e8), "41": exports(332277.8), "32": exports(18085.2), "15": exports(86.2),
                      "33": exports(374.9), "35": exports(146.3)},
        "unassigned_t": 1192.6, "spain": {"olive_t": 440000.0, "olive_eur": 5e9, "pomace_t": 1000.0,
                                          "olive_by_cn8": {"15092000": 440000.0}}}
CENSUS = {"comarcas": {"2301": {"ha": {A.OLIVE: 500000.0}}, "2302": {"ha": {A.OLIVE: 67640.0}},
                       "4101": {"ha": {A.OLIVE: 251427.0}}, "3201": {"ha": {A.OLIVE: 56.0}}, "3301": {"ha": {"SAU": 1.0}},
                       "5101": {"ha": {}}}}


def doc():
    return A.make_doc(copy.deepcopy(SIMO), copy.deepcopy(AEAT), copy.deepcopy(CENSUS))


CODES = ["23", "41", "15", "27", "32", "36", "33", "35", "51", "52"]
WORLD = {"states": CODES, "owner": list(range(len(CODES))) + [-1]}  # one hex per province, then sea


class CategoryTest(unittest.TestCase):
    def test_edges(self):
        self.assertEqual(A.category(10000, 4999), 0)
        self.assertEqual(A.category(10000, 5000), 1)  # exactly a half: «Parecido»
        self.assertEqual(A.category(10000, 19999), 1)
        self.assertEqual(A.category(10000, 20000), 2)  # exactly twice
        self.assertEqual(A.category(999, 999), 3)
        self.assertEqual(A.category(400, 1000), 2)  # 1,000 t shipped leaves «Poco aceite»
        self.assertEqual(A.category(1000, 0), 0)

    def test_nothing_milled(self):
        self.assertEqual(A.category(0, 1500), 2)  # exports and no oil milled
        self.assertEqual(A.category(None, 500), 3)
        self.assertIsNone(A.category(0, 0))
        self.assertIsNone(A.category(None, None))

    def test_no_ratio_under_the_floor(self):
        self.assertEqual(A.ratio(563094.0, 88987.8), 0.16)
        self.assertIsNone(A.ratio(7.4, 18218.0))
        self.assertIsNone(A.ratio(0.0, 146.3))


class DocTest(unittest.TestCase):
    def test_units_and_provinces(self):
        d = doc()
        jaen = d["units"][0]
        self.assertEqual((jaen["olive_ha"], jaen["exported_t"], jaen["ratio"], jaen["category"]),
                         (567640, 88987.8, 0.16, 0))
        self.assertEqual(d["provinces"]["23"], {"unit": 0, "olive_ha": 567640, "exported_t": 88987.8,
                                                "exported_eur": 400000000, "category": 0})
        self.assertEqual(len(d["provinces"]), 52)

    def test_a_grouped_unit_takes_the_sum_and_paints_every_province(self):
        d = doc()
        galicia = d["units"][2]
        self.assertTrue(galicia["grouped"])
        self.assertEqual(galicia["exported_t"], 18171.4)  # 86.2 + 18,085.2: Lugo and Pontevedra shipped nothing
        self.assertEqual(galicia["category"], 2)
        for code in ("15", "27", "32", "36"):
            self.assertEqual((d["provinces"][code]["unit"], d["provinces"][code]["category"]), (2, 2))
        self.assertEqual(d["provinces"]["32"]["exported_t"], 18085.2)  # its own exports, beside the group's

    def test_an_absent_province_has_no_unit_and_its_own_category(self):
        d = doc()
        self.assertEqual(d["provinces"]["33"], {"unit": None, "olive_ha": 0, "exported_t": 374.9, "exported_eur": 0,
                                                "category": 3})
        self.assertIsNone(d["provinces"]["52"]["category"])  # nothing milled, nothing shipped
        self.assertIsNone(d["provinces"]["51"]["olive_ha"])  # INE hides Ceuta

    def test_spain(self):
        s = doc()["spain"]
        self.assertEqual((s["olive_ha"], s["exported_t"], s["exported_t_simo"], s["unassigned_t"]),
                         (819123, 440000.0, 440000.0, 1192.6))


class TooltipTest(unittest.TestCase):
    def test_lines(self):
        d = doc()
        self.assertEqual(A.tooltip("23", d)["es"],
                         "Jaén: 567.640 ha de olivar (censo 2020); 332 almazaras molieron 563.094 t en la campaña "
                         "2024/25; 264 envasadoras; salieron al extranjero 88.988 t, 0,16 por cada tonelada molida")
        self.assertEqual(A.tooltip("23", d)["en"],
                         "Jaén: 567,640 ha of olive grove (2020 census); 332 mills made 563,094 t in the 2024/25 "
                         "campaign; 264 bottlers; 88,988 t went abroad, 0.16 for each tonne milled")
        ourense = A.tooltip("32", d)
        self.assertIn("Galicia (todas sus provincias)", ourense["es"])
        self.assertIn("18.085 t desde Ourense y 18.171 t desde todo el grupo", ourense["es"])
        self.assertNotIn("por cada tonelada", ourense["es"])  # 7.4 t milled: no ratio
        self.assertIn("ninguna almazara registrada", A.tooltip("33", d)["es"])
        self.assertIn("sin dato publicado", A.tooltip("51", d)["es"])

    def test_no_spanish_in_the_english(self):
        d = doc()
        spanish = re.compile(r"\b(de|del|almazaras?|molieron|envasadoras|salieron|campaña|olivar|ninguna|desde|todas|"
                             r"por cada)\b")
        for code in CODES:
            self.assertIsNone(spanish.search(A.tooltip(code, d)["en"]), code)
        self.assertIsNone(spanish.search(A.description(d)["en"].replace("Ministerio de Agricultura", "")))
        for _, name, _, desc in A.CATEGORIES:
            self.assertIsNone(spanish.search(name["en"] + " " + desc["en"]))

    def test_no_separator_inside_a_line(self):
        for code in CODES:
            self.assertNotIn(" · ", A.tooltip(code, doc())["es"])


class LensTest(unittest.TestCase):
    def lens(self):
        return A.lens(WORLD, doc())

    def test_lens(self):
        lens = self.lens()
        self.assertEqual(lens["values"], [0, 2, 2, 2, 2, 2, 3, 3, None, None, None])
        self.assertEqual((lens["values_by"], lens["labels_by"], lens["group"]), ("state", "state", "land"))
        self.assertEqual(len(lens["names"]), len(CODES))
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])
        self.assertEqual(lens["also_sources"], [A.AEAT, A.CENSUS])

    def check(self, lens, d=None):
        return A.check_doc(lens, d or doc(), CODES, WORLD["owner"])

    def compact(self, lens):
        lens = dict(lens)
        lens["values"] = lens["values"][:len(CODES)]  # what lenses.compact_by_state writes: one value per state
        return lens

    def test_check_passes(self):
        out = self.check(self.compact(self.lens()))
        self.assertEqual([lvl for lvl, _ in out], ["PASS"], out)

    def test_check_fails_on_a_tampered_value_and_a_group(self):
        lens = self.compact(self.lens())
        lens["values"][0] = 1
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(lens)])
        d = doc()
        d["provinces"]["27"]["category"] = 3
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])
        d = doc()
        d["units"][2]["exported_t"] = 1.0  # a group whose figure is not its provinces'
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])
        lens = self.compact(self.lens())
        lens["values"][1] = 7
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(lens)])

    def test_check_fails_on_the_contract(self):
        lens = self.compact(self.lens())
        lens["ramp"] = lens["ramp"][::-1]
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(lens)])
        lens = self.compact(self.lens())
        lens["domain"] = [0, 4]
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(lens)])

    def test_check_warns_when_the_export_totals_drift(self):
        d = doc()
        d["spain"]["exported_t_simo"] = 400000.0
        self.assertIn("WARN", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])

    def test_a_state_without_hexes_may_have_no_value(self):
        lens = self.compact(self.lens())
        owner = [k for k in WORLD["owner"] if k != 6]  # Asturias has no hex
        lens["values"][6] = None
        self.assertEqual([lvl for lvl, _ in A.check_doc(lens, doc(), CODES, owner)], ["PASS"])

    def test_check_notes_a_missing_file(self):
        with using("es"), tempfile.TemporaryDirectory() as d:
            self.assertEqual([lvl for lvl, _ in A.check(Path(d))], ["NOTE"])


class CountryTest(unittest.TestCase):
    def test_nothing_for_the_us(self):
        self.assertNotIn("spain_aceite", builders_for("us"))
        self.assertIn("spain_aceite", builders_for("es"))
        with using("us"), tempfile.TemporaryDirectory() as d:
            self.assertEqual(A.check(Path(d)), [])

    def test_only_spain_adds_the_lens(self):
        from pipeline.build import spain
        self.assertIn(A.SIMO, spain.REQUIRES)
        with mock.patch.object(A, "load_doc", side_effect=AssertionError("loaded")):
            self.assertEqual(A.lenses(WORLD, doc())[0]["id"], A.LENS_ID)


if __name__ == "__main__":
    unittest.main()
