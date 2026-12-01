"""Supplier payment time of each town hall (PMP): the ministry's workbook and the lens, tooltip lines and advisor
figures built from it.

The workbook is made up here as rows in memory, laid out like the real «Informe Ejecutivo PMP Completo» (sheet names,
the lines above the header, the header text with its line breaks, names padded with spaces, the trailing empty column
of `Variables`, the total row, the kinds listed twice in `Desagregado por tipo`), with numbers easy to check by hand.
"""

from __future__ import annotations

import unittest

from pipeline.sources.es import pmp_eell as P

HEADER = [None, "Comunidad Autónoma", "Provincia", "Código de Entidad", "Tipo de Entidad", "Entidad",
          "Ratio de \nOperaciones \nPagadas", "Importe de \nPagos \nRealizados",
          "Ratio de \nOperaciones \nPendientes de \nPago", "Importe de \nPagos \nPendientes", "Periodo Medio \nde Pago"]


def row(code: str, name: str, paid_ratio, paid, pending_ratio, pending, pmp, kind="Ayuntamiento") -> list:
    return [None, "Andalucía", "Almería", code, kind, name.ljust(70), *(str(x) for x in
                                                                       (paid_ratio, paid, pending_ratio, pending, pmp))]


def model_sheet(model: str, period: str, rows: list, trailing: bool = False) -> list:
    total = [None, None, None, None, f"EELL modelo {model.lower()}", None, "1", "1", "1", "1", "1"]
    return [["PERIODO MEDIO DE PAGO A PROVEEDORES"], [None, f"MODELO DE {model.upper()}"],
            [None, f"EJERCICIO: {P.YEAR}"], [None, f"PERIODO: {period}"],
            [None] * 10 + ["En días"], HEADER + ([None] if trailing else []), *rows, total]


def kinds(aa: int, zz: int = 0) -> list:
    return [["PERIODO MEDIO DE PAGO A PROVEEDORES"], [None, "Tipo de Entidad", None, "Firmados", "Existentes",
                                                      "Porcentaje"],
            [None, "Ayuntamiento", "AA", str(aa), "8130", "0.79"], [None, "Mancomunidad", "MM", "432", "941", "0.45"],
            [None, "Ciudad Autónoma", "ZZ", str(zz), "2", "1"], [None, "Ciudad Autónoma", "ZZ", str(zz), "2", "1"],
            [None, "EATIM", "AE", "437", "3679", "0.11"]]


def summary() -> list:
    head = [None, "Periodo 2026T3", "Modelo", "Ratio de \nOperaciones \nPagadas", "Importe de \nPagos \nRealizados",
            "Ratio de \nOperaciones \nPendientes de \nPago", "Importe de \nPagos \nPendientes",
            "Periodo Medio \nde Pago"]
    return [["PERIODO MEDIO DE PAGO A PROVEEDORES"], [None] * 7 + ["En días"], head,
            [None, "Tercer Trimestre 2026", "Cesión", "19", "5", "42", "1", "23.56"],
            [None, "Tercer Trimestre 2026", "Variables", "18", "5", "76", "1", "30.86"],
            [None, "TOTAL EELL", None, "18", "10", "60", "2", "27.15"],
            [None] * 7 + ["En días"], [*head[:1], "Periodo", *head[2:7], "Periodo Medio \nde Pago "],
            [None, "Julio 2026", "Cesión", "19", "2", "39", "1", "26.48"],
            [None, "Septiembre 2026", "Cesión", "19", "1", "42", "1", "28.92"],
            [None, "Tercer Trimestre 2026", None, "19", "5", "42", "1", "23.56"]]


CESION = [row("01-11-020-A-A-000", "Jerez de la Frontera", 74.81, 9008310.04, 62.03, 20181673.83, 65.97)]
VARIABLES = [
    row("01-04-001-A-A-000", "Abla", 10, 300, 40, 100, 17.5),  # (10 × 300 + 40 × 100) ÷ 400
    row("01-04-904-A-E-001", "Una EATIM", 1, 1, 1, 1, 1, kind="Entidades de ámbito inferior al municipio"),
    row("01-04-500-D-D-000", "Diputación", 1, 1, 1, 1, 1, kind="Diputación"),
    row("13-30-012-M-M-000", "Mc. Noroeste", 0, 0, 838, 25.68, 838, kind="Mancomunidad"),
    row("01-23-019-A-A-000", "Campillo de Arenas", 0, 0, 0, 0, 0),
    row("18-51-001-Z-Z-000", "Ceuta", 20, 100, 20, 100, 20, kind="Ciudad Autónoma"),
]


def book(cesion=None, variables=None, aa=3, zz=1, summary_name="Resumen_T3", period=None) -> dict:
    return {summary_name: summary(),
            "Cesión": model_sheet("Cesión", period or "SEPTIEMBRE", CESION if cesion is None else cesion),
            "Variables": model_sheet("Variables", "TERCER TRIMESTRE", VARIABLES if variables is None else variables,
                                     trailing=True),
            "Desagregado por tipo": kinds(aa, zz)}


class Source(unittest.TestCase):
    def test_ayuntamientos_and_autonomous_cities_by_ine_code(self):
        got = P.read(book())
        self.assertEqual(sorted(got["municipalities"]), ["04001", "11020", "23019", "51001"])
        self.assertEqual(got["municipalities"]["11020"], {"model": "cesion", "pmp": 65.97, "paid": 9008310.04,
                                                          "pending": 20181673.83})
        self.assertEqual(got["municipalities"]["04001"]["model"], "variables")
        self.assertEqual((got["reporting"], got["existing"]), ({"AA": 3, "ZZ": 1}, {"AA": 8130, "ZZ": 2}))
        self.assertEqual((got["year"], got["month"], got["quarter"]), (P.YEAR, P.MONTH, P.QUARTER))

    def test_the_header_is_found_by_name_with_the_trailing_empty_column(self):
        rows = model_sheet("Variables", "TERCER TRIMESTRE", VARIABLES, trailing=True)
        self.assertIsNone(rows[5][-1])
        self.assertEqual(sorted(P.read_model(rows, "variables")), ["04001", "23019", "51001"])

    def test_columns_are_mapped_by_their_header_not_their_position(self):
        rows = model_sheet("Variables", "TERCER TRIMESTRE", VARIABLES)
        rows = [[r[0], r[5], *r[1:5], *r[6:]] if len(r) > 5 else r for r in rows]  # «Entidad» moved to column B
        self.assertEqual(P.read_model(rows, "variables")["04001"]["pmp"], 17.5)

    def test_codes_and_padded_names(self):
        self.assertEqual(P.CODE.match("01-04-013-A-A-000").group(2, 3), ("04", "013"))
        self.assertEqual(P._clean("Abla" + " " * 60), "Abla")
        self.assertEqual(P._clean("Periodo Medio \nde Pago "), "Periodo Medio de Pago")

    def test_zero_amounts_with_a_zero_pmp_are_kept_as_no_operations(self):
        m = P.read(book())["municipalities"]["23019"]
        self.assertEqual(m, {"model": "variables", "pmp": 0.0, "paid": 0.0, "pending": 0.0})
        self.assertTrue(P.no_operations(m))
        self.assertFalse(P.no_operations(P.read(book())["municipalities"]["04001"]))

    def test_zero_amounts_with_a_pmp_fail(self):
        with self.assertRaisesRegex(RuntimeError, "no amounts"):
            P.read(book(variables=[*VARIABLES[:4], row("01-23-019-A-A-000", "Campillo", 0, 0, 0, 0, 3),
                                   VARIABLES[5]]))

    def test_a_code_twice_fails(self):
        with self.assertRaisesRegex(RuntimeError, "twice"):
            P.read(book(variables=[*VARIABLES, VARIABLES[0]], aa=4))
        with self.assertRaisesRegex(RuntimeError, "both models"):
            P.read(book(cesion=[*CESION, VARIABLES[0]], aa=4))

    def test_a_cell_without_a_number_fails(self):
        for bad in ("Sin Datos", ""):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError, "not a number"):
                P.read(book(variables=[row("01-04-001-A-A-000", "Abla", 10, 300, 40, bad, 17.5), *VARIABLES[1:]]))

    def test_a_negative_value_fails(self):
        with self.assertRaisesRegex(RuntimeError, "negative"):
            P.read(book(variables=[row("01-04-001-A-A-000", "Abla", -10, 300, 40, 100, 7.0), *VARIABLES[1:]]))

    def test_the_formula_must_give_the_published_pmp(self):
        ok = P.read(book(variables=[row("01-04-001-A-A-000", "Abla", 10, 300, 40, 100, 17.512), *VARIABLES[1:]]))
        self.assertEqual(ok["municipalities"]["04001"]["pmp"], 17.51)
        with self.assertRaisesRegex(RuntimeError, "its amounts give 17.5000"):
            P.read(book(variables=[row("01-04-001-A-A-000", "Abla", 10, 300, 40, 100, 17.53), *VARIABLES[1:]]))

    def test_counts_must_be_the_signed_ones(self):
        with self.assertRaisesRegex(RuntimeError, "Firmados"):
            P.read(book(aa=4))
        with self.assertRaisesRegex(RuntimeError, "Firmados"):
            P.read(book(zz=2))

    def test_a_kind_listed_twice_must_agree(self):
        doc = book()
        doc["Desagregado por tipo"][5][3] = "2"
        with self.assertRaisesRegex(RuntimeError, "listed twice"):
            P.read(doc)

    def test_another_period_fails(self):
        with self.assertRaisesRegex(RuntimeError, "expected 2026 SEPTIEMBRE"):
            P.read(book(period="AGOSTO"))

    def test_aggregates_from_any_summary_sheet(self):
        expected = {"cesion_month": 28.92, "variables_quarter": 30.86, "eell_quarter": 27.15}
        self.assertEqual(P.read(book())["aggregates"], expected)
        self.assertEqual(P.read(book(summary_name="Resumen_T4"))["aggregates"], expected)
        with self.assertRaisesRegex(RuntimeError, "unexpected sheets"):
            P.read({k: v for k, v in book().items() if not k.startswith("Resumen")})

    def test_the_formula(self):
        self.assertEqual(P.formula(10, 300, 40, 100), 17.5)
        self.assertIsNone(P.formula(0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
