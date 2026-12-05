"""Years to repay the debt (Spain): each town hall's outstanding debt at the close of the CONPREL year over its ahorro
bruto of that year (pipeline/build/spain_deuda_anos.py, DECISIONS E437-E440) and the debt file that moves with CONPREL
(pipeline/sources/es/deuda_viva.py, A162). The numbers are made up here, easy to check by hand."""

from __future__ import annotations

import unittest

from pipeline.build import spain_deuda_anos as Y
from pipeline.build import spain_hacienda as H
from pipeline.core.lang import pick
from pipeline.sources.es import conprel as C
from pipeline.sources.es import deuda_viva as D

from lines_js import NODE, both, lines

# Hex 0: Zarzalejo only; hex 1: Zarzalejo and La Acebeda, 1:3 by population (Zarzalejo's residents split 100 and 100
# between hexes 0 and 1, so half of its debt and savings goes to each); hex 2: Álava, no liquidation; hex 3: Madrid;
# hex 4: no municipality.
GEOIDS = ["28183", "28001", "01001", "28079"]
WEIGHTS = [[(0, 100.0)], [(0, 100.0), (1, 300.0)], [(2, 50.0)], [(3, 1000.0)], []]
NAMES = {"28183": "Zarzalejo", "28001": "Acebeda, La", "01001": "Alegría-Dulantzi", "28079": "Madrid"}
DEBT = {"28183": 1000.0, "28001": 0.0, "01001": 50.0, "28079": 3000.0}
SAVING = {"28183": 500.0, "28001": 1000.0, "28079": -10.0}  # no liquidation for 01001


def budget(saving: float) -> dict:
    """A liquidation whose ahorro bruto is `saving`: income chapter 1 minus spending chapter 1, plus capital and
    financial chapters that must not count."""
    return {"name": "x", "chapters": {"I1": saving + 100.0, "G1": 100.0, "I7": 999.0, "G6": 777.0, "G9": 555.0},
            "areas": {}}


def conprel() -> dict:
    return {"year": 2024, "updated": "2025-12-16", "municipalities": {c: budget(s) for c, s in SAVING.items()}}


def debt_doc() -> dict:
    return {"date": "2024-12-31", "updated": "2025-08-07", "municipalities": DEBT, "reconciliation": 7.0,
            "total": sum(DEBT.values()) + 7.0}


class GrossSaving(unittest.TestCase):
    def test_current_income_less_current_spending(self):
        chapters = {f"I{c}": 10.0 * c for c in range(1, 10)} | {f"G{c}": float(c) for c in range(1, 10)}
        # I1..I5 = 10+20+30+40+50 = 150; G1..G4 = 1+2+3+4 = 10; I6-I9 and G5-G9 ignored
        self.assertEqual(Y.gross_saving(chapters), 140.0)

    def test_missing_chapters_count_as_zero(self):
        self.assertEqual(Y.gross_saving({"I3": 5.0, "G2": 7.0}), -2.0)
        self.assertEqual(Y.gross_saving({}), 0.0)


class Classes(unittest.TestCase):
    def test_edges(self):
        self.assertEqual(Y.category(0, 100), "no_debt")
        self.assertEqual(Y.category(0, -5), "no_debt")
        self.assertEqual(Y.category(10, 0), "no_savings")
        self.assertEqual(Y.category(10, -1), "no_savings")
        self.assertEqual(Y.category(999, 1000), "under_1")
        self.assertEqual(Y.category(1000, 1000), "1_5")
        self.assertEqual(Y.category(5000, 1000), "5_10")
        self.assertEqual(Y.category(10000, 1000), "10_plus")

    def test_six_classes_in_order_with_their_colours(self):
        self.assertEqual([c for c, _, _ in Y.CATEGORIES],
                         ["no_debt", "under_1", "1_5", "5_10", "10_plus", "no_savings"])
        self.assertEqual(Y.BANDS, (1, 5, 10))
        self.assertEqual(len(Y.RAMP), len(Y.CATEGORIES))


class HexRule(unittest.TestCase):
    def setUp(self):
        self.values = Y.hex_categories(GEOIDS, WEIGHTS, DEBT, SAVING)
        self.index = {c: k for k, (c, _, _) in enumerate(Y.CATEGORIES)}

    def test_a_split_municipality_is_apportioned_by_its_residents(self):
        # hex 0: half of Zarzalejo, 500 ÷ 250 = 2 years
        self.assertEqual(self.values[0], self.index["1_5"])

    def test_a_mixed_hex_takes_the_class_of_its_sums(self):
        # hex 1: half of Zarzalejo (500, 250) and all of La Acebeda (0, 1000): 500 ÷ 1250 = 0.4 years, the class of
        # neither member (2 years and no debt)
        self.assertEqual(self.values[1], self.index["under_1"])

    def test_no_liquidation_or_no_municipality_is_null(self):
        self.assertIsNone(self.values[2])
        self.assertIsNone(self.values[4])

    def test_debt_without_savings(self):
        self.assertEqual(self.values[3], self.index["no_savings"])


@unittest.skipUnless(NODE, "node is not installed")
class Lines(unittest.TestCase):
    def both(self, row: list) -> tuple[str, str]:
        return both("debt_years", row, year=2024)

    def test_years_with_the_sum_in_each_language(self):
        self.assertEqual(self.both(Y.line("Villaejemplo", 484877.4, 150120.2)), (
            "Villaejemplo: 3,2 años (deuda de 484.877 € ÷ ahorro bruto de 150.120 € en 2024)",
            "Villaejemplo: 3.2 years (debt of €484,877 ÷ gross savings of €150,120 in 2024)"))

    def test_a_ratio_just_under_a_band_edge_never_reads_as_the_next_class(self):
        # 249,595 ÷ 251,762 = 0.991: «Menos de 1 año» on the map, so not «1,0 años»
        self.assertEqual(self.both(Y.line("X", 249_595, 251_762)), (
            "X: menos de 1 año (deuda de 249.595 € ÷ ahorro bruto de 251.762 € en 2024)",
            "X: under 1 year (debt of €249,595 ÷ gross savings of €251,762 in 2024)"))
        self.assertEqual(Y.category(249_595, 251_762), "under_1")
        self.assertEqual(self.both(Y.line("X", 4_970, 1_000))[0].split(" (")[0], "X: menos de 5 años")
        self.assertEqual(self.both(Y.line("X", 9_960, 1_000))[0].split(" (")[0], "X: menos de 10 años")
        # off the edge, or at it, the plain figure
        self.assertEqual(self.both(Y.line("X", 9_940, 1_000))[0].split(" (")[0], "X: 9,9 años")
        self.assertEqual(self.both(Y.line("X", 1_000, 1_000))[0].split(" (")[0], "X: 1,0 años")
        self.assertEqual(self.both(Y.line("X", 10_400, 1_000))[0].split(" (")[0], "X: 10 años")

    def test_whole_years_from_ten_and_a_tiny_ratio(self):
        self.assertEqual(self.both(Y.line("X", 1_234_000, 100_000))[0],
                         "X: 12 años (deuda de 1.234.000 € ÷ ahorro bruto de 100.000 € en 2024)")
        self.assertEqual(self.both(Y.line("X", 10, 100_000)), (
            "X: menos de 0,1 años (deuda de 10 € ÷ ahorro bruto de 100.000 € en 2024)",
            "X: under 0.1 years (debt of €10 ÷ gross savings of €100,000 in 2024)"))

    def test_no_debt(self):
        self.assertEqual(self.both(Y.line("Abrucena", 0, 5000)), (
            "Abrucena: sin deuda a 31 de diciembre de 2024", "Abrucena: no debt at 31 December 2024"))

    def test_debt_and_no_savings(self):
        self.assertEqual(self.both(Y.line("Barbate", 87_012_345, -1000)), (
            "Barbate: deuda de 87.012.345 € y ahorro bruto negativo en 2024",
            "Barbate: debt of €87,012,345 and negative gross savings in 2024"))
        self.assertEqual(self.both(Y.line("X", 5, 0)), (
            "X: deuda de 5 € y ahorro bruto de cero en 2024", "X: debt of €5 and zero gross savings in 2024"))

    def test_no_liquidation(self):
        self.assertEqual(self.both(Y.line("X", 50, None)), ("X: sin liquidación de 2024", "X: no 2024 liquidation"))


class AdvisorDoc(unittest.TestCase):
    def setUp(self):
        self.doc = Y.doc(conprel(), debt_doc(), GEOIDS)

    def test_spain_sums_the_town_halls_with_a_liquidation(self):
        s = self.doc["spain"]
        self.assertEqual((s["debt"], s["saving"]), (4000, 1490))
        self.assertEqual(s["years"], round(4000 / 1490, 2))
        self.assertEqual((s["reporting"], s["municipalities"], s["no_debt"], s["no_savings"]), (3, 4, 1, 1))
        self.assertEqual(sum(s["classes"].values()), s["reporting"])
        self.assertEqual(s["classes"], {"no_debt": 1, "under_1": 0, "1_5": 1, "5_10": 0, "10_plus": 0, "no_savings": 1})

    def test_a_province_without_liquidations_has_no_years(self):
        alava = self.doc["provinces"]["01"]
        self.assertEqual((alava["reporting"], alava["municipalities"], alava["years"]), (0, 1, None))
        self.assertEqual(sum(alava["classes"].values()), 0)
        self.assertEqual(self.doc["provinces"]["28"]["reporting"], 3)
        self.assertIn("52", self.doc["provinces"])  # every province, as hacienda.json

    def test_header(self):
        self.assertEqual((self.doc["year"], self.doc["debt_date"], self.doc["bands"]), (2024, "2024-12-31", [1, 5, 10]))
        self.assertEqual((self.doc["debt_updated"], self.doc["conprel_updated"]), ("2025-08-07", "2025-12-16"))
        self.assertEqual(self.doc["sources"], ["deuda_viva_cierre_conprel", "conprel_liquidaciones"])

    def test_debt_and_savings_of_different_years_fail(self):
        with self.assertRaisesRegex(RuntimeError, "2023"):
            Y.doc(conprel(), {**debt_doc(), "date": "2023-12-31"}, GEOIDS)

    def test_liquidation_without_debt_row_fails(self):
        owed = {c: v for c, v in DEBT.items() if c != "28183"}
        with self.assertRaisesRegex(RuntimeError, "28183"):
            Y.doc(conprel(), {**debt_doc(), "municipalities": owed}, GEOIDS)

    def test_a_code_off_the_map_fails(self):
        with self.assertRaisesRegex(RuntimeError, "99999"):
            Y.doc(conprel(), {**debt_doc(), "municipalities": {**DEBT, "99999": 1.0}}, GEOIDS)

    def test_reported_savings_that_add_up_negative_are_not_missing_data(self):
        # Madrid alone: 3,000 of debt and -10 of savings
        f = Y.figures(["28079"], DEBT, SAVING)
        self.assertEqual((f["years"], f["no_savings_sum"], f["reporting"]), (None, True, 1))
        alava = self.doc["provinces"]["01"]
        self.assertEqual((alava["years"], alava["no_savings_sum"]), (None, False))
        self.assertFalse(self.doc["spain"]["no_savings_sum"])


class LensContract(unittest.TestCase):
    def setUp(self):
        self.lens, self.places = Y.lens(conprel(), debt_doc(), NAMES.get, GEOIDS, WEIGHTS)

    def test_shape(self):
        lens = self.lens
        self.assertEqual((lens["id"], lens["group"], lens["format"], lens["domain"]), ("debt_years", "hacienda", "category", [0, 5]))
        self.assertEqual(len(lens["ramp"]), len(lens["categories"]))
        self.assertEqual([c["color"] for c in lens["categories"]], lens["ramp"])
        self.assertEqual(lens["places_from"], Y.PLACES)
        self.assertEqual((lens["source"], lens["also_sources"]), ("deuda_viva_cierre_conprel", ["conprel_liquidaciones"]))
        self.assertEqual(lens["higher_is"], "neutral")
        self.assertNotIn("national", lens)
        self.assertEqual(lens["null_label"], H.NULL["budget"].format(year="2024"))
        self.assertEqual(len(lens["values"]), len(WEIGHTS))

    def test_one_line_per_municipality_and_every_hex_with_a_value_has_lines(self):
        names, labels = self.places["rows"], self.places["labels"]
        self.assertEqual(len(names), len(GEOIDS) + 1)  # and the mixed-hex hint, last
        self.assertEqual(names[-1], Y.MIXED)
        self.assertEqual(self.places["vars"], {"year": 2024})
        self.assertEqual(len(labels), len(WEIGHTS))
        for v, ls in zip(self.lens["values"], labels):
            if v is not None:
                self.assertTrue(ls)
        # hex 1 mixes 1-5 years (Zarzalejo) and no debt (La Acebeda): the hint, then both, the most populous first
        if NODE:
            es = lines(self.places)[0]
            self.assertEqual([es[i].split(":")[0] for i in labels[1]],
                             ["Clase de la suma de estos municipios", "Acebeda, La", "Zarzalejo"])
        # hex 0 has Zarzalejo alone and hex 3 Madrid alone: no hint
        self.assertNotIn(len(names) - 1, labels[0])
        self.assertNotIn(len(names) - 1, labels[3])

    def test_mixed_hexes(self):
        self.assertEqual(Y.mixed_hexes(GEOIDS, WEIGHTS, DEBT, SAVING), [False, True, False, False, False])

    def test_spain_figure_in_the_description(self):
        self.assertIn("2,7 años", pick(self.lens["description"], "es"))
        self.assertIn("2.7 years", pick(self.lens["description"], "en"))


class Source(unittest.TestCase):
    def test_the_closing_debt_moves_with_conprel(self):
        self.assertEqual(D.DeudaVivaCierreConprel.DATE, f"{C.YEAR}-12-31")
        self.assertEqual(D.DeudaVivaCierreConprel.info.id, "deuda_viva_cierre_conprel")
        url, name = D.url(D.DeudaVivaCierreConprel.DATE)
        self.assertEqual(name, f"deuda-viva-ayuntamientos-{C.YEAR}12.xlsx")
        self.assertEqual(url, "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/informacioneells/"
                              f"{C.YEAR}/deuda-viva-ayuntamientos-{C.YEAR}12.xlsx")

    def test_the_existing_source_is_unchanged(self):
        s = D.DeudaVivaAyuntamientos
        self.assertEqual((s.info.id, s.DATE), ("deuda_viva_ayuntamientos", "2025-12-31"))
        self.assertEqual(s().files(), ["deuda-viva-ayuntamientos-202512.xlsx"])
        self.assertEqual(D.url(s.DATE)[0], "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/"
                                           "informacioneells/2025/deuda-viva-ayuntamientos-202512.xlsx")
        self.assertEqual(s.info.title, "Deuda viva de las Entidades Locales: outstanding debt of every town hall at 31 "
                                       "December 2025")

    def test_the_spanish_title_moves_with_conprel(self):
        from pipeline.build.texts_es import SOURCES
        self.assertIn(f"31 de diciembre de {C.YEAR}", SOURCES["deuda_viva_cierre_conprel"]["title"])


if __name__ == "__main__":
    unittest.main()
