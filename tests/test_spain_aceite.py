"""The olive oil chain lens and aceite.json (pipeline/build/spain_aceite.py, DECISIONS A156, E425, E426): the category
edges, grouped provinces (their own category under the group's oil) and absent ones, the tooltip lines in both
languages, check()'s failures and notes, and nothing for the US."""

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import builders_for
from pipeline.build import spain_aceite as A
from pipeline.countries import using


def unit(community, provinces, mills, oil, bottlers=1, grouped=None, reporting=None):
    return {"community": community, "label": "X", "provinces": provinces, "grouped": grouped, "mills": mills,
            "mills_reporting": mills if reporting is None else reporting, "oil_t": oil, "bottlers": bottlers}


SIMO = {"campaign": "2024/25", "updated": "2026-05-07",
        "units": [unit("01", ["23"], 332, 563094.0, 264, reporting=325), unit("01", ["41"], 92, 111876.4, 78),
                  unit("12", ["15", "27", "32", "36"], 3, 7.4, 2, grouped="todas"),
                  unit("05", ["35"], 2, 0.0, 3), unit("07", ["42"], 1, 0.4, 1)],
        "spain": {"mills": 430, "mills_reporting": 423, "oil_t": 674977.8, "bottlers": 347, "bottlers_large": 49, "operators": 64,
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


CODES = ["23", "41", "15", "27", "32", "36", "33", "35", "51", "52", "42"]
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

    def test_no_oil_made(self):
        self.assertEqual(A.category(0, 1500), 2)  # exports and no oil made
        self.assertEqual(A.category(None, 500), 3)
        self.assertIsNone(A.category(0, 0))
        self.assertIsNone(A.category(None, None))

    def test_no_ratio_under_the_floor(self):
        self.assertEqual(A.ratio(563094.0, 88987.8), 0.158)  # four decimals in the file; the texts print two
        self.assertEqual(A.ratio(1822.0, 4.2), 0.0023)  # Huesca: kept, not 0
        self.assertIsNone(A.ratio(7.4, 18218.0))
        self.assertIsNone(A.ratio(0.0, 146.3))


class DocTest(unittest.TestCase):
    def test_units_and_provinces(self):
        d = doc()
        jaen = d["units"][0]
        self.assertEqual((jaen["olive_ha"], jaen["exported_t"], jaen["ratio"], jaen["category"]),
                         (567640, 88987.8, 0.158, 0))
        self.assertEqual(d["provinces"]["23"], {"unit": 0, "olive_ha": 567640, "exported_t": 88987.8,
                                                "exported_eur": 400000000, "category": 0, "category_by": "unit"})
        self.assertEqual(len(d["provinces"]), 52)

    def test_a_grouped_province_takes_its_own_category_under_the_groups_oil(self):
        d = doc()
        galicia = d["units"][2]
        self.assertTrue(galicia["grouped"])
        self.assertEqual(galicia["exported_t"], 18171.4)  # 86.2 + 18,085.2: Lugo and Pontevedra shipped nothing
        self.assertEqual(galicia["category"], 2)
        # The group made 7.4 t, a ceiling on each province's oil: Ourense's 18,085 t abroad are «vende» whatever it
        # made; A Coruña, Lugo and Pontevedra made and shipped under 1,000 t, «poco», not the group's «vende».
        got = {c: (d["provinces"][c]["unit"], d["provinces"][c]["category"], d["provinces"][c]["category_by"])
               for c in ("15", "27", "32", "36")}
        self.assertEqual(got, {"15": (2, 3, "bound"), "27": (2, 3, "bound"), "32": (2, 2, "bound"),
                               "36": (2, 3, "bound")})
        self.assertEqual(d["provinces"]["32"]["exported_t"], 18085.2)  # its own exports, beside the group's

    def test_the_group_decides_when_its_oil_cannot(self):
        group = {"grouped": True, "oil_t": 5000.0, "category": 1}
        self.assertEqual(A.province_category(300.0, group), (1, "group"))  # it may have made 0 or 5,000 t
        self.assertEqual(A.province_category(9000.0, group), (1, "group"))  # 9,000 ÷ 5,000 < 2
        self.assertEqual(A.province_category(10000.0, group), (2, "bound"))  # twice the whole group's oil
        self.assertEqual(A.province_category(10.0, {"grouped": False, "category": 0}), (0, "unit"))
        self.assertEqual(A.province_category(10.0, None), (3, "exports"))

    def test_bounded_category(self):
        self.assertEqual(A.bounded_category(999.0, 999.0), 3)
        self.assertIsNone(A.bounded_category(1000.0, 999.0))
        self.assertEqual(A.bounded_category(0.0, 1000.0), 2)
        self.assertIsNone(A.bounded_category(600.0, 1100.0))  # 1,100 ÷ 600 < 2
        self.assertEqual(A.bounded_category(500.0, 1100.0), 2)

    def test_the_exports_window_is_the_campaign(self):
        aeat = copy.deepcopy(AEAT) | {"window": ["2025-10", "2026-09"]}
        with self.assertRaisesRegex(ValueError, "not SIMO's campaign 2024/25"):
            A.make_doc(copy.deepcopy(SIMO), aeat, copy.deepcopy(CENSUS))

    def test_an_absent_province_has_no_unit_and_its_own_category(self):
        d = doc()
        self.assertEqual(d["provinces"]["33"], {"unit": None, "olive_ha": 0, "exported_t": 374.9, "exported_eur": 0,
                                                "category": 3, "category_by": "exports"})
        self.assertIsNone(d["provinces"]["52"]["category"])  # nothing made, nothing shipped
        self.assertIsNone(d["provinces"]["51"]["olive_ha"])  # INE hides Ceuta

    def test_spain(self):
        s = doc()["spain"]
        self.assertEqual((s["olive_ha"], s["exported_t"], s["exported_t_simo"], s["unassigned_t"], s["mills_reporting"]),
                         (819123, 440000.0, 440000.0, 1192.6, 423))


class TooltipTest(unittest.TestCase):
    def test_lines(self):
        d = doc()
        self.assertEqual(A.tooltip("23", d)["es"],
                         "Jaén: 567.640 ha de olivar (censo 2020); 332 almazaras (325 con datos) produjeron 563.094 t "
                         "de aceite en la campaña 2024/25; 264 envasadoras con datos; salieron al extranjero 88.988 t, 0,16 por "
                         "cada tonelada producida")
        self.assertEqual(A.tooltip("23", d)["en"],
                         "Jaén: 567,640 ha of olive grove (2020 census); 332 mills (325 with data) made 563,094 t of "
                         "oil in the 2024/25 campaign; 264 bottlers reporting; 88,988 t went abroad, 0.16 for each tonne made")
        self.assertIn("; 92 almazaras produjeron", A.tooltip("41", d)["es"])  # all declared: no «con datos»
        ourense = A.tooltip("32", d)
        self.assertIn("Galicia (todas sus provincias)", ourense["es"])
        self.assertIn("18.085 t desde Ourense y 18.171 t desde todo el grupo", ourense["es"])
        self.assertTrue(ourense["es"].endswith("; Ourense sacó fuera al menos el doble de lo que pudo producir, porque "
                                               "todo el grupo hizo 7,4 t"), ourense["es"])
        self.assertTrue(ourense["en"].endswith("; Ourense shipped abroad at least twice what it could have made, since "
                                               "the whole group made 7.4 t"), ourense["en"])
        self.assertTrue(A.tooltip("27", d)["es"].endswith("; poco aceite: todo el grupo hizo menos de 1.000 t y desde "
                                                          "Lugo salieron menos de 1.000"))
        self.assertNotIn("por cada tonelada", ourense["es"])  # 7.4 t made: no ratio
        self.assertIn("ninguna almazara registrada", A.tooltip("33", d)["es"])
        self.assertIn("sin dato publicado", A.tooltip("51", d)["es"])

    def test_one_mill_and_one_bottler_are_singular(self):
        soria = A.tooltip("42", doc())
        self.assertIn("; 1 almazara produjo 0,4 t de aceite", soria["es"])
        self.assertIn("; 1 envasadora con datos;", soria["es"])
        self.assertIn("; 1 mill made 0.4 t of oil", soria["en"])
        self.assertIn("; 1 bottler reporting;", soria["en"])
        self.assertNotIn("1 almazaras", soria["es"])
        self.assertNotIn("1 envasadoras", soria["es"])

    def test_the_figure_is_oil_never_milled(self):
        # SIMO's PRODUCCIÓN is tonnes of oil; the olives milled are another figure (sheet 11), about five times larger.
        d = doc()
        milled = re.compile(r"\b(mol(ieron|ió|ido|ida|idas|idos)|muele|muelen|milled)\b", re.I)
        texts = [A.tooltip(c, d) for c in CODES] + [A.description(d), A.NAME, A.UNIT, A.NOTE]
        texts += [t for _, name, _, desc in A.CATEGORIES for t in (name, desc)]
        for text in texts:
            for lang in ("es", "en"):
                self.assertIsNone(milled.search(text[lang]), text[lang])

    def test_description_reads_the_groups_and_the_campaign(self):
        desc = A.description(doc())
        self.assertIn("campaña 2024/25", desc["es"])
        self.assertIn("El SIMO da juntas las provincias de Galicia.", desc["es"])

    def test_communities_read_with_their_article_in_a_sentence(self):
        d = doc()
        d["units"].append({**d["units"][2], "community": "16", "provinces": ["01", "20", "48"]})
        self.assertIn("provinces of Galicia and the Basque Country together", A.description(d)["en"])
        self.assertIn("provincias de Galicia y el País Vasco.", A.description(d)["es"])

    def test_near_zero_figures_are_not_zero(self):
        self.assertEqual(A.tons(0.003), {"es": "menos de 0,1", "en": "under 0.1"})
        line = A.RATIO.format(ratio=A.small(0.0023, 2))
        self.assertEqual(line, {"es": ", menos de 0,01 por cada tonelada producida",
                                "en": ", under 0.01 for each tonne made"})
        self.assertEqual(A.OUT.format(exported=A.tons(0.003))["es"], "; salieron al extranjero menos de 0,1 t")
        self.assertEqual(A.OUT.format(exported=A.tons(0.0))["es"], "; salieron al extranjero 0 t")  # a true zero
        self.assertEqual(A.OUT.format(exported=A.tons(0.25))["es"], "; salieron al extranjero 0,3 t")

    def test_no_simo_export_total(self):
        d = doc()
        d["spain"]["exported_t_simo"] = 0.0
        desc = A.description(d)
        self.assertNotIn("balance del SIMO", desc["es"])
        self.assertNotIn("SIMO's balance", desc["en"])

    def test_half_up_as_the_browser(self):
        self.assertEqual(A.half_up(1037360.5), 1037361.0)
        self.assertEqual(A.half_up(0.25, 1), 0.3)
        d = doc()
        d["spain"]["exported_t"] = 1037360.5
        self.assertIn("(1.037.361 t)", A.description(d)["es"])

    def test_no_spanish_in_the_english(self):
        d = doc()
        spanish = re.compile(r"\b(de|del|almazaras?|produjeron|envasadoras?|salieron|campaña|olivar|ninguna|desde|"
                             r"todas|por cada)\b")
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
        self.assertEqual(lens["values"], [0, 2, 3, 3, 2, 3, 3, 3, None, None, 3, None])
        self.assertEqual((lens["values_by"], lens["labels_by"], lens["group"]), ("state", "state", "land"))
        self.assertEqual(len(lens["names"]), len(CODES))
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])
        self.assertEqual(lens["also_sources"], [A.AEAT, A.CENSUS])
        # Each ratio class names its cut-offs, so a label never contradicts the province's own figure (Navarra, 1.45)
        self.assertEqual([c["name"]["es"] for c in lens["categories"]],
                         ["Sale fuera menos de la mitad de lo que produce", "Sale fuera entre la mitad y el doble",
                          "Sale fuera el doble o más de lo que produce", "Poco aceite"])
        self.assertEqual([c["name"]["en"] for c in lens["categories"]],
                         ["Ships abroad under half of what it makes", "Ships abroad between half and twice",
                          "Ships abroad twice or more what it makes", "Little oil"])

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
        d["provinces"]["27"]["category"] = 2  # Lugo painted with its group's «vende»
        self.assertIn("FAIL", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])
        d = doc()
        d["provinces"]["27"]["category_by"] = "group"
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

    def test_check_reports_without_a_simo_export_total(self):
        d = doc()
        d["spain"]["exported_t_simo"] = 0.0
        out = self.check(self.compact(self.lens()), d)
        self.assertEqual([lvl for lvl, _ in out], ["WARN", "PASS"], out)
        self.assertIn("SIMO gives no exports", out[0][1])
        self.assertTrue(out[1][1].endswith("exports AEAT/SIMO n/a"), out[1][1])

    def test_check_warns_when_the_export_totals_drift(self):
        d = doc()
        d["spain"]["exported_t_simo"] = 400000.0
        self.assertIn("WARN", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])

    def test_a_state_without_hexes_may_have_no_value(self):
        lens = self.compact(self.lens())
        owner = [k for k in WORLD["owner"] if k != 6]  # Asturias has no hex
        lens["values"][6] = None
        self.assertEqual([lvl for lvl, _ in A.check_doc(lens, doc(), CODES, owner)], ["PASS"])

    def test_check_notes_when_the_next_year_should_be_final(self):
        d = doc()
        d["exports_updated"] = "2027-02-01"  # files fetched after 2025 should have turned final
        notes = [m for lvl, m in self.check(self.compact(self.lens()), d) if lvl == "NOTE"]
        self.assertEqual(len(notes), 1)
        self.assertIn("DEFINITIVE_THROUGH", notes[0])
        d["exports_updated"] = "2027-01-31"
        self.assertNotIn("NOTE", [lvl for lvl, _ in self.check(self.compact(self.lens()), d)])

    def test_check_reads_values_from_a_lens_file(self):
        with using("es"), tempfile.TemporaryDirectory() as d:
            web = Path(d)
            lens = self.compact(self.lens())
            values = lens.pop("values")
            lens["values_from"] = f"lenses/{A.LENS_ID}"
            (web / "lenses").mkdir()
            (web / "lenses" / f"{A.LENS_ID}.json").write_text(json.dumps({"values": values}))
            (web / "lenses.json").write_text(json.dumps({"lenses": [lens]}))
            (web / "world.json").write_text(json.dumps(WORLD))
            (web / "aceite.json").write_text(json.dumps(doc(), default=dict))
            self.assertEqual([lvl for lvl, _ in A.check(web)], ["PASS"])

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
