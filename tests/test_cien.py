"""«Cada 100 € del ayuntamiento» (pipeline/build/spain_cien.py): the slices, a hex's pooled share, Spain's and a
province's figures, the two files and their check. Budgets made up here, with numbers easy to check by hand."""

from __future__ import annotations

import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from pipeline.build import spain_cien as K
from pipeline.core.lang import Text, pick, pick_all, tr

# The programme groups of tb_cuentasProgramas in CONPREL 2024 (every one of 3 digits), and the income articles of
# tb_cuentasEconomica with the consolidation adjustments 4t and 7t.
GROUPS = """011 130 132 133 134 135 136 150 151 152 153 160 161 162 163 164 165 170 171 172 211 221 231 241 311 312 320 321
322 323 324 325 326 327 330 332 333 334 336 337 338 340 341 342 410 412 414 415 419 420 422 423 425 430 431 432 433 439
440 441 442 443 450 452 453 454 459 462 463 491 492 493 912 920 922 923 924 925 926 929 931 932 933 934 941 942 943
944""".split()
ARTICLES = """10 11 13 16 17 18 19 21 22 26 27 28 29 30 31 32 33 34 35 36 38 39 40 41 42 43 44 45 46 47 48 49 4t 50 51 52 53
54 55 59 60 61 68 70 71 72 73 74 75 76 77 78 79 7t 80 81 82 83 84 85 86 87 90 91 92 93 94""".split()


def budget(programmes: dict, income: dict) -> dict:
    return {"name": "x", "chapters": {}, "programmes": programmes, "income": income}


# Zarzalejo spends 100: 8 on fiestas, 12 on the rest of culture, 80 on government; takes in 200: 50 of IBI (article 11
# holds 60, 10 of them vehicles), 150 from the State. Madrid spends 1000, all on police, and takes in 1000 of fees.
ZARZALEJO = budget({"338": 8.0, "330": 12.0, "920": 80.0}, {"11": 60.0, "113": 50.0, "115": 10.0, "42": 140.0})
MADRID = budget({"132": 1000.0}, {"34": 1000.0})
GEOIDS = ["28183", "28079", "01001"]
# Cell 0: Zarzalejo; cell 1: Zarzalejo (100 of its 200 residents) and Madrid (100 of its 1000); cell 2: Álava, no
# liquidation; cell 3: Madrid's other 900; cell 4: nobody.
WEIGHTS = [[(0, 100.0)], [(0, 100.0), (1, 100.0)], [(2, 50.0)], [(1, 900.0)], []]
OWNER = [0, 1, 2, 1, -1]  # cell 4 is sea: the files have a row for each of the four land hexes (A467)


class Slices(unittest.TestCase):
    def test_every_programme_group_and_income_article_falls_in_exactly_one_slice(self):
        for side, codes in (("gasto", GROUPS), ("ingreso", ARTICLES + ["112", "113", "114", "115", "116", "117"])):
            for code in codes:
                hits = [s.id for s in K.SLICES[side] for c in s.codes if code.startswith(c)]
                self.assertTrue(hits, (side, code))
                longest = max(len(c) for s in K.SLICES[side] for c in s.codes if code.startswith(c))
                self.assertEqual(len([1 for s in K.SLICES[side] for c in s.codes
                                      if code.startswith(c) and len(c) == longest]), 1, (side, code))

    def test_the_longest_code_decides(self):
        self.assertEqual([K.slice_of("gasto", c) for c in ("338", "334", "162", "160", "011", "231", "453")],
                         ["fiestas", "cultura", "basura", "agua_luz", "deuda", "social", "economia"])
        self.assertEqual([K.slice_of("ingreso", c) for c in ("113", "115", "10", "21", "42", "4t", "46", "91", "87")],
                         ["ibi", "impuestos", "estado", "estado", "estado", "otros", "local", "prestamos", "otros"])
        with self.assertRaisesRegex(RuntimeError, "in no slice"):
            K.slice_of("gasto", "512")

    def test_slices_add_up_to_the_total_and_article_11_counts_once(self):
        got = K.slices_of(ZARZALEJO)
        self.assertEqual(sorted(got["gasto"]), sorted(K.ids("gasto")))
        self.assertEqual((got["gasto"]["fiestas"], got["gasto"]["cultura"], got["gasto"]["gobierno"]), (8.0, 12.0, 80.0))
        self.assertEqual((got["ingreso"]["ibi"], got["ingreso"]["impuestos"], got["ingreso"]["estado"]), (50.0, 10.0, 140.0))
        self.assertEqual((sum(got["gasto"].values()), sum(got["ingreso"].values())), (100.0, 200.0))

    def test_a_negative_slice_is_kept(self):
        b = budget({"920": 100.0}, {"42": 120.0, "4t": -20.0})
        self.assertEqual(K.slices_of(b)["ingreso"]["otros"], -20.0)
        self.assertEqual(K.figures(["x"], {"x": b})["ingreso"]["otros"], -20.0)

    def test_every_slice_and_side_is_bilingual(self):
        for side in K.SIDES:
            self.assertIsInstance(K.SIDE_NAMES[side]["name"], Text)
            for s in K.SLICES[side]:
                self.assertEqual(set(s.name), {"es", "en"}, s.id)
                self.assertTrue(s.note is None or set(s.note) == {"es", "en"}, s.id)

    def test_the_foral_route_of_the_share_of_taxes_is_said_where_it_misleads(self):
        # In the Basque Country and Navarre the share of taxes comes from the diputación foral or the Gobierno de
        # Navarra: «Del Estado» is near zero there and «local» or «comunidad» large (E433).
        notes = {s.id: s.note for s in K.SLICES["ingreso"]}
        for sid, es, en in (("estado", "diputación foral", "diputación foral"),
                            ("comunidad", "Gobierno de Navarra", "Gobierno de Navarra"),
                            ("local", "diputación foral", "diputación foral")):
            self.assertIn(es, notes[sid]["es"], sid)
            self.assertIn(en, notes[sid]["en"], sid)
        self.assertIn("Gobierno de Navarra", notes["estado"]["es"])
        self.assertEqual(notes["estado"]["es"].count("."), 0)  # one sentence where the map is read; the rest in the description
        doc = K.cien_doc(CONPREL, GEOIDS, WEIGHTS, OWNER, tr("Pocas.", "Few."), tr("Sin liquidación", "No liquidation"))
        # the articles are those of the income classification, not of the Concierto or the Convenio
        self.assertIn("diputación foral (artículo 46 de ingresos) o del Gobierno de Navarra (artículo 45 de ingresos)",
                      pick(doc["description"], "es"))
        self.assertIn("(income article 46)", pick(doc["description"], "en"))
        self.assertIn("75.000 habitantes", pick(doc["description"], "es"))  # the cession model, out of the slice note

    def test_a_zero_under_fiestas_is_explained_where_it_shows(self):
        fiestas = next(s for s in K.SLICES["gasto"] if s.id == "fiestas")
        self.assertIn("334", fiestas.note["es"])
        self.assertIn("334", fiestas.note["en"])

    def test_slices_whose_names_hide_part_of_their_codes_say_it(self):
        gasto = {s.id: s for s in K.SLICES["gasto"]}
        self.assertIn("(94)", gasto["gobierno"].note["es"])
        self.assertIn("(21, 22)", gasto["social"].note["es"])
        otros = next(s for s in K.SLICES["ingreso"] if s.id == "otros")
        self.assertNotIn("fondos europeos", otros.name["es"])
        self.assertIn("«Del Estado»", otros.note["es"])
        self.assertIn("“From the State”", otros.note["en"])


class Hexes(unittest.TestCase):
    def test_a_shared_hex_pools_the_euros_of_its_town_halls(self):
        got = K.hex_values({"28183": ZARZALEJO, "28079": MADRID}, GEOIDS, WEIGHTS, OWNER)
        self.assertNotIn("cells", got)
        self.assertEqual(got["parts"], [[[0, 100]], [[0, 100], [1, 100]], [[2, 50]], [[1, 900]]])
        # cell 1: half of Zarzalejo (50 spent, 4 on fiestas) and a tenth of Madrid (100 spent): 4 of 150, 2,7 €
        self.assertEqual(got["hex"]["gasto"]["fiestas"], [80, 27, None, 0])
        self.assertEqual(got["hex"]["gasto"]["seguridad"], [0, 667, None, 1000])
        self.assertEqual(got["hex"]["ingreso"]["ibi"], [250, 125, None, 0])  # 25 of 200 (100 + 100)

    def test_a_row_for_every_land_hex_and_none_off_the_land(self):
        land = OWNER[:4] + [0]  # cell 4 on land, with nobody: an empty row
        got = K.hex_values({"28183": ZARZALEJO, "28079": MADRID}, GEOIDS, WEIGHTS, land)
        self.assertEqual((got["parts"][4], got["hex"]["gasto"]["fiestas"][4]), ([], None))
        with self.assertRaisesRegex(ValueError, "off the land"):
            K.hex_values({}, GEOIDS, WEIGHTS, [-1] + OWNER[1:])  # Zarzalejo's cell 0 at sea

    def test_domains_run_from_zero_to_a_whole_euro_at_least_one(self):
        got = K.domains({"gasto": {"fiestas": [80, 27, None, 0], "deuda": [0, 0, None, 0]}})
        self.assertEqual(got, {"gasto": {"fiestas": [0, 8], "deuda": [0, 1]}})


class Figures(unittest.TestCase):
    def test_spain_and_a_province_add_euros_not_shares(self):
        budgets = {"28183": ZARZALEJO, "28079": MADRID}
        spain = K.figures(GEOIDS, budgets)
        self.assertEqual(spain["gasto"]["fiestas"], round(800 / 1100, 2))  # 8 of 1100, not the mean of 8 and 0
        self.assertEqual(spain["ingreso"]["tasas"], round(100000 / 1200, 2))
        self.assertEqual(K.figures(["01001"], budgets), {"gasto": {}, "ingreso": {}})


def write_site(d: Path, conprel: dict) -> None:
    (d / "world.json").write_text(json.dumps({"owner": OWNER,
                                              "counties": [{"geoid": g, "name": g} for g in GEOIDS]}))
    doc = K.cien_doc(conprel, GEOIDS, WEIGHTS, OWNER, tr("Pocas.", "Few."), tr("Sin liquidación", "No liquidation"))
    (d / f"{K.FILE}.json").write_text(json.dumps(pick_all(doc, "es")))
    (d / f"{K.MUNICIPIOS}.json").write_text(json.dumps(K.municipios_doc(conprel, GEOIDS, {"28183": 200})))


CONPREL = {"year": 2024, "updated": "2025-12-16", "municipalities": {"28183": ZARZALEJO, "28079": MADRID}}


class Files(unittest.TestCase):
    def test_the_doc_says_its_base_and_coverage_in_both_languages(self):
        doc = K.cien_doc(CONPREL, GEOIDS, WEIGHTS, OWNER, tr("Pocas.", "Few."), tr("Sin liquidación", "No liquidation"))
        self.assertEqual(doc["reporting"], {"municipalities": 2, "of": 3})
        self.assertEqual([s["id"] for s in doc["sides"]["gasto"]["slices"]], K.ids("gasto"))
        es, en = pick(doc["description"], "es"), pick(doc["description"], "en")
        for text in ("capítulos 1 a 9", "refinancia", "Orden EHA/3565/2008", "2 de los 3", "Pocas.", "16 de diciembre",
                     "País Vasco y Navarra", "parte de su término"):
            self.assertIn(text, es)
        for text in ("chapters 1 to 9", "refinances", "Orden EHA/3565/2008", "2 of the 3", "Few.",
                     "Basque Country and Navarre", "share of its territory"):
            self.assertIn(text, en)
        self.assertNotIn("dónde viven", es)  # the weights spread each Padrón over the land, not where people live
        # the legend's note per side: the programme caveat is about spending, «Préstamos» about income
        self.assertEqual(set(doc["note"]), {"gasto", "ingreso"})
        self.assertIn("programa", pick(doc["note"]["gasto"], "es"))
        self.assertNotIn("Préstamos", pick(doc["note"]["gasto"], "es"))
        self.assertIn("Préstamos", pick(doc["note"]["ingreso"], "es"))
        self.assertNotIn("programa", pick(doc["note"]["ingreso"], "es"))
        self.assertEqual(doc["spain"]["gasto"]["seguridad"], round(100000 / 1100, 2))

    def test_municipal_rows_in_hundredths_with_totals_and_residents(self):
        got = K.municipios_doc(CONPREL, GEOIDS, {"28183": 200})
        col = got["columns"]
        self.assertEqual(col[0], "county")
        self.assertEqual(col[-3:], ["spending", "income", "residents"])
        self.assertEqual([r[0] for r in got["rows"]], [0, 1])  # Álava has no row
        z = dict(zip(col, got["rows"][0]))
        self.assertEqual((z["gasto.fiestas"], z["ingreso.ibi"], z["spending"], z["income"], z["residents"]),
                         (800, 2500, 100, 200, 200))
        self.assertIsNone(dict(zip(col, got["rows"][1]))["residents"])

    def test_check_passes_good_files_and_says_nothing_without_them(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(K.check(d), [])
            write_site(Path(d), CONPREL)
            out = K.check(d)
        self.assertEqual([level for level, _ in out], ["PASS", "PASS", "PASS"])

    def test_check_fails_wrong_slices_lengths_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            write_site(Path(d), CONPREL)
            path = Path(d) / f"{K.FILE}.json"
            doc = json.loads(path.read_text())
            doc["hex"]["gasto"]["fiestas"].pop()
            path.write_text(json.dumps(doc))
            self.assertIn("one value per land hex", K.check(d)[0][1])
            doc["sides"]["ingreso"]["slices"].pop()
            path.write_text(json.dumps(doc))
            self.assertIn("ingreso: slices are not SLICES", " ".join(m for _, m in K.check(d)))
            (Path(d) / f"{K.MUNICIPIOS}.json").unlink()
            self.assertEqual(K.check(d)[0][0], "FAIL")
        with tempfile.TemporaryDirectory() as d:
            write_site(Path(d), CONPREL)
            with unittest.mock.patch.dict(K.CIEN_GZIP_BUDGET, {f"{K.FILE}.json": 10}):
                out = K.check(d)
        self.assertEqual(out[1][0], "FAIL")
        self.assertIn("budget", out[1][1])


if __name__ == "__main__":
    unittest.main()
