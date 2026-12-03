"""MAPA's SIMO olive oil report (pipeline/sources/es/simo_aceite.py): provinces and groups to INE codes in the layouts of
2024/25 and 2025/26, unknown names, the national totals, the closing date and the bottlers, on synthetic workbooks."""

import tempfile
import unittest
from pathlib import Path

from pipeline.core.xlsx import sheets
from pipeline.sources.es import simo_aceite as S
from tests.test_calidad_aire import xlsx

COVER = [[None, None, "CAMPAÑA 2024/25"],
         [None, None, "Datos a 30 de septiembre de 2025 con fecha de cierre a 7 de mayo de 2026"]]
MILLS_HEAD = [[None, None, "COMUNIDAD AUTÓNOMA", "PROVINCIA", "ALMAZARAS", None, None, "EXISTENCIAS", "ENTRADAS"],
              [None, None, None, None, "*Nº TOTAL", "**Nº DATOS", "**DATOS (-%)", None, "PRODUCCIÓN"]]
BOTTLER_HEAD = [[None, None, "COMUNIDAD AUTÓNOMA", "PROVINCIA", "ENVASADORAS"],
                [None, None, None, None, "CON ALMAZARA", "SIN ALMAZARA", "TOTAL"]]
TYPE_HEAD = [[None, None, None, None, None, None, "TOTALES", "COOPERATIVAS", None, "INDUSTRIALES"],
             [None, None, None, None, "COMUNIDAD AUTÓNOMA", "PROVINCIA", "Nº", "Nº", "%", "Nº", "%", "Toneladas",
              "Toneladas", "%", "Toneladas", "%"]]
MONTHS = ["OCTUBRE", "NOVIEMBRE", "DICIEMBRE", "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
          "AGOSTO", "SEPTIEMBRE"]


def mill(community, province, n, tons, reporting=None):
    reporting = n if reporting is None else reporting
    return [None, None, community, province, str(n), str(reporting), str(reporting / n if n else 1), "0", str(tons)]


def bottler(community, province, n):
    return [None, None, community, province, str(n), " ", str(n)]


def balance(monthly=10.0):
    return ([[None, "MES", "EXIST. INICIALES", "PRODUCCION", "IMPORTACIONES", "CONSUMO INTERIOR", "EXPORTACIONES"]]
            + [[None, m, "1", "1", "1", "1", str(monthly)] for m in MONTHS]
            + [[None, None, None, "12", "12", "12", str(monthly * 12)]])


def book(mill_rows, bottler_rows, total_mills, total_t, large=49, operators=64, cover=COVER, reporting=None):
    reporting = total_mills if reporting is None else reporting
    bottlers = sum(int(r[6]) for r in bottler_rows if r[3] and not r[3].startswith("TOTAL"))
    return {
        "INFORME CAMPAÑA 24-25": cover,
        S.BALANCE: balance(),
        S.MILLS: MILLS_HEAD + mill_rows + [[None, None, "TOTAL NACIONAL", None, str(total_mills), str(reporting), "1", "0",
                                            str(total_t)]],
        S.BY_TYPE: TYPE_HEAD + [[None, None, None, None, "TOTAL NACIONAL", None, "1", "1", "1", "1", "1",
                                 str(total_t), str(total_t * 0.6), "0.6", str(total_t * 0.4), "0.4"]],
        S.BOTTLERS: BOTTLER_HEAD + bottler_rows + [
            [None, None, "TOTAL", None, "0", "0", str(bottlers)],
            [None, None, "GRANDES ENVASADORAS*", None, None, None, str(large)],
            [None, None, "OPERADORES", None, None, None, str(operators)],
            [None, None, "TOTAL NACIONAL", None, None, None, str(bottlers + large + operators)]],
    }


# The shape of 2024/25: Castilla y León names Ávila, Salamanca and Soria, «OTRAS» are the other six; Galicia «TODAS».
MILLS_2425 = [mill("ANDALUCÍA", "JAÉN", 332, 563094, 325), mill(None, "TOTAL: ", 332, 563094, 325),
              mill("CASTILLA Y LEÓN", "ÁVILA", 11, 806.2), mill(None, "SALAMANCA", 5, 206.3),
              mill(None, "SORIA", 1, 0.4), mill(None, "OTRAS", 3, 414.6), mill(None, "TOTAL:", 20, 1427.5),
              mill("GALICIA", "TODAS", 3, 7.4), mill(None, "TOTAL:", 3, 7.4),
              mill("CANARIAS", "STA. CRUZ DE TENERIFE", 2, 1.4)]
# Bottlers name Burgos, which the mills put in «OTRAS»: both go to the mills' group.
BOTTLERS_2425 = [bottler("ANDALUCÍA", "JAÉN", 264), bottler("CASTILLA Y LEÓN", "ÁVILA", 10),
                 bottler(None, "BURGOS", 1), bottler(None, "SALAMANCA", 6), bottler(None, "SORIA", 1),
                 bottler(None, "OTRAS", 6), bottler("GALICIA", "TODAS", 2),
                 bottler(None, "TOTAL: ", 2)]


class ProvinceTest(unittest.TestCase):
    def test_2024_25_groups(self):
        out = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350))
        by = {u["label"]: u for u in out["units"]}
        self.assertEqual(by["JAÉN"]["provinces"], ["23"])
        self.assertIsNone(by["JAÉN"]["grouped"])
        self.assertEqual(by["OTRAS"]["provinces"], ["09", "24", "34", "40", "47", "49"])
        self.assertEqual(by["OTRAS"]["grouped"], "otras")
        self.assertEqual(by["TODAS"]["provinces"], ["15", "27", "32", "36"])
        self.assertEqual(by["STA. CRUZ DE TENERIFE"]["provinces"], ["38"])
        self.assertEqual(by["OTRAS"]["bottlers"], 7)  # Burgos 1 + the sheet's own OTRAS 6

    def test_2025_26_names_leon(self):
        rows = [mill("CASTILLA Y LEÓN", "ÁVILA", 11, 1609.1), mill(None, "LEÓN", 1, 1.2), mill(None, "SORIA", 1, 0.3),
                mill(None, "SALAMANCA", 4, 100), mill(None, "OTRAS", 4, 270.4), mill(None, "TOTAL:", 21, 1981),
                mill("PAÍS VASCO", "TODAS", 5, 120.8)]
        out = S.parse(book(rows, [bottler("CASTILLA Y LEÓN", "LEÓN", 1)], 26, 2101.8))
        by = {u["label"]: u for u in out["units"]}
        self.assertEqual(by["LEÓN"]["provinces"], ["24"])
        self.assertEqual(by["OTRAS"]["provinces"], ["09", "34", "40", "47", "49"])
        self.assertEqual(by["TODAS"]["provinces"], ["01", "20", "48"])

    def test_an_unknown_name_fails(self):
        with self.assertRaisesRegex(ValueError, "unknown province 'BIERZO'"):
            S.parse(book([mill("CASTILLA Y LEÓN", "BIERZO", 1, 1)], [], 1, 1))
        with self.assertRaisesRegex(ValueError, "unknown community"):
            S.parse(book([mill("LEVANTE", "VALENCIA", 1, 1)], [], 1, 1))

    def test_a_province_of_another_community_fails(self):
        with self.assertRaisesRegex(ValueError, "unknown province 'JAÉN'"):
            S.parse(book([mill("GALICIA", "JAÉN", 1, 1)], [], 1, 1))

    def test_todas_beside_a_named_province_fails(self):
        rows = [mill("GALICIA", "LUGO", 1, 1), mill(None, "TODAS", 1, 1)]
        with self.assertRaisesRegex(ValueError, "group TODAS"):
            S.parse(book(rows, [], 2, 2))


class TotalsTest(unittest.TestCase):
    def test_units_add_up_to_the_national_row(self):
        with self.assertRaisesRegex(ValueError, "do not add up to TOTAL NACIONAL"):
            S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 600000, reporting=350))
        with self.assertRaisesRegex(ValueError, "do not add up to TOTAL NACIONAL"):
            S.parse(book(MILLS_2425, BOTTLERS_2425, 358, 564530.3, reporting=350))

    def test_spain(self):
        spain = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350))["spain"]
        self.assertEqual((spain["mills"], spain["mills_reporting"], spain["oil_t"]), (357, 350, 564530.3))
        self.assertEqual(spain["exported_t"], 120000.0)  # 12 months of 10 kt
        self.assertAlmostEqual(spain["cooperative_t"] + spain["industrial_t"], 564530.3, places=0)

    def test_mills_that_declared(self):
        out = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350))
        self.assertEqual({u["label"]: (u["mills"], u["mills_reporting"]) for u in out["units"]}["JAÉN"], (332, 325))
        with self.assertRaisesRegex(ValueError, "do not add up to TOTAL NACIONAL"):  # «**Nº DATOS» must add up too
            S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=357))
        rows = [mill("CASTILLA-LA MANCHA", "TOLEDO", 110, 10.0, reporting=111)]  # as SIMO writes Toledo in 2024/25
        self.assertEqual(S.parse(book(rows, [], 110, 10.0, reporting=111))["units"][0]["mills_reporting"], 111)

    def test_bottlers_with_large_bottlers_and_operators_apart(self):
        out = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, large=49, operators=64, reporting=350))
        self.assertEqual(out["spain"]["bottlers"], 290)
        self.assertEqual((out["spain"]["bottlers_large"], out["spain"]["operators"]), (49, 64))
        self.assertEqual(sum(u["bottlers"] for u in out["units"]), 290)
        self.assertEqual({u["label"]: u["bottlers"] for u in out["units"]}["JAÉN"], 264)

    def test_a_province_without_mills_is_absent_not_zero(self):
        out = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350))
        provinces = {p for u in out["units"] for p in u["provinces"]}
        self.assertNotIn("33", provinces)  # Asturias: no row
        self.assertNotIn("51", provinces)


class VintageTest(unittest.TestCase):
    def test_closing_date_and_campaign(self):
        out = S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350))
        self.assertEqual((out["campaign"], out["data_to"], out["updated"]), ("2024/25", "2025-09-30", "2026-05-07"))

    def test_a_monthly_report_without_closing_fails(self):
        cover = [[None, "Datos a 30 de septiembre de 2026"], [None, "CAMPAÑA 2025/26"]]
        with self.assertRaisesRegex(ValueError, "final report"):
            S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, cover=cover, reporting=350))

    def test_another_campaign_fails(self):
        cover = [[None, "CAMPAÑA 2025/26"], [None, COVER[1][2].replace("2025", "2026")]]
        with self.assertRaisesRegex(ValueError, "CAMPAIGN is 2024/25"):
            S.parse(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, cover=cover, reporting=350))


class WorkbookTest(unittest.TestCase):
    def test_read_through_an_xlsx(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / S.FILE
            path.write_bytes(xlsx(book(MILLS_2425, BOTTLERS_2425, 357, 564530.3, reporting=350)))
            out = S.parse(sheets(path))
        self.assertEqual(len(out["units"]), 7)
        self.assertEqual(out["spain"]["mills"], 357)


if __name__ == "__main__":
    unittest.main()
