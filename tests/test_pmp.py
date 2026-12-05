"""Supplier payment time of each town hall (PMP): the ministry's workbook and the lens, tooltip lines and advisor
figures built from it.

The workbook is made up here as rows in memory, laid out like the real «Informe Ejecutivo PMP Completo» (sheet names,
the lines above the header, the header text with its line breaks, names padded with spaces, the trailing empty column
of `Variables`, the total row, the kinds listed twice in `Desagregado por tipo`), with numbers easy to check by hand.
"""

from __future__ import annotations

import copy
import json
import math
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from pipeline.build import spain_pmp as B
from pipeline.build.texts_es import SOURCES as TEXTS_ES
from pipeline.core.lang import pick
from pipeline.core.paths import ROOT
from pipeline.sources.es import pmp_eell as P
from pipeline.core.store import read_web

from lines_js import NODE, both, lines, no_counties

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

    def test_the_period_and_the_quarter_follow_the_month(self):
        self.assertEqual((P.PERIOD, P.QUARTER), (P.PERIODS[P.MONTH - 1], (P.MONTH + 2) // 3))
        self.assertEqual(P.PERIODS[1::3], ["febrero", "Mayo", "Agosto", "Noviembre"])  # the page's «febrero»

    def test_the_spanish_title_names_the_files_quarter_and_year(self):
        title = TEXTS_ES["pmp_entidades_locales"]["title"]
        self.assertTrue(title.endswith(f"{P.ORDINAL[P.QUARTER].lower()} trimestre de {P.YEAR}"), title)
        self.assertIn(f"Q{P.QUARTER} {P.YEAR}", P.PmpEntidadesLocales.info.title)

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


# ------------------------------------------------------------------ the lens and the advisor's counts

def town(model: str, pmp: float, paid: float = 100.0, pending: float = 0.0) -> dict:
    return {"model": model, "pmp": pmp, "paid": paid, "pending": pending}


GEOIDS = ["11020", "04001", "23019", "07036", "04013"]
# Hex 0: Jerez; hex 1: Abla and Marratxí (which did not report); hex 2: Campillo de Arenas (no operations); hex 3:
# Marratxí alone; hex 4: Abla and Almería, 1:3; hex 5: no municipality.
WEIGHTS = [[(0, 100.0)], [(1, 10.0), (3, 90.0)], [(2, 50.0)], [(3, 100.0)], [(1, 100.0), (4, 300.0)], []]
NAMES = {"11020": "Jerez de la Frontera", "04001": "Abla", "23019": "Campillo de Arenas", "07036": "Marratxí",
         "04013": "Almería"}
POPS = {"11020": 213000, "04001": 1300, "23019": 1800, "07036": 40000, "04013": 200000}
PMP = {"year": 2026, "month": 9, "quarter": 3, "updated": "2026-11-17",
       "municipalities": {"11020": town("cesion", 65.97, 9008310.04, 20181673.83), "04001": town("variables", 209.88),
                          "23019": town("variables", 0.0, 0.0, 0.0), "04013": town("variables", 10.0)},
       "existing": {"AA": 8130, "ZZ": 2}, "reporting": {"AA": 6441, "ZZ": 2},
       "aggregates": {"cesion_month": 28.92, "variables_quarter": 30.86, "eell_quarter": 27.15}}


def padron() -> dict:
    return {"year": 2025, "municipalities": {c: {"display": n, "pop": {"2025": POPS[c]}} for c, n in NAMES.items()}}


def built(pmp: dict = PMP):
    with unittest.mock.patch.object(B, "load_interim", return_value=copy.deepcopy(pmp)), no_counties():
        return B.build(padron(), GEOIDS, WEIGHTS)


@unittest.skipUnless(NODE, "node is not installed")
class Lines(unittest.TestCase):
    def test_the_four_lines_in_both_languages(self):
        m = PMP["municipalities"]
        cases = [("Abla", m["04001"], "Abla: 209,9 días", "Abla: 209.9 days"),
                 ("Jerez de la Frontera", m["11020"], "Jerez de la Frontera: 66,0 días en septiembre",
                  "Jerez de la Frontera: 66.0 days in September"),
                 ("Marratxí", None, "Marratxí: no remitió su periodo medio de pago",
                  "Marratxí: sent no average payment period"),
                 ("Campillo de Arenas", m["23019"], "Campillo de Arenas: sin pagos ni facturas pendientes",
                  "Campillo de Arenas: no payments or pending invoices")]
        for name, town_, es, en in cases:
            with self.subTest(name=name):
                self.assertEqual(both("pmp", B.line(name, town_), month=9), (es, en))

    def test_quarter_text(self):
        q = B.quarter_text(PMP)
        self.assertEqual((pick(q, "es"), pick(q, "en")), ("3.º trimestre de 2026", "3rd quarter of 2026"))


class Lens(unittest.TestCase):
    def test_hexes_take_the_mean_of_the_town_halls_that_reported_with_operations(self):
        (lens,), files = built()
        # hex 1: Abla alone, Marratxí did not report; hex 2: no operations; hex 4: (209.88 + 3 × 10) ÷ 4
        self.assertEqual(lens["values"], [66.0, 209.9, None, None, 60.0, None])
        self.assertEqual(set(files), {B.FILE, B.PLACES})
        places = files[B.PLACES]
        self.assertEqual(len(places["rows"]), len(GEOIDS))
        # keys in code order: Abla, Almería, Marratxí, Jerez, Campillo; the most populous first in a hex
        self.assertEqual(places["labels"], [[3], [2, 0], [4], [2], [1, 0], None])
        self.assertEqual((places["rows"][2], places["vars"]), (["not_sent", "Marratxí"], {"month": 9}))
        if NODE:
            self.assertEqual(lines(places)[0][2], "Marratxí: no remitió su periodo medio de pago")

    def test_the_lens_marks_the_legal_limit_and_has_no_spain_figure(self):
        (lens,), _ = built()
        self.assertEqual((lens["id"], lens["group"], lens["higher_is"], lens["format"], lens["decimals"]),
                         ("payment_period", "hacienda", "bad", "float", 1))
        self.assertEqual(lens["reference"]["value"], 30)
        self.assertEqual(pick(lens["reference"]["label"], "en"), "legal limit")
        self.assertEqual((lens["places_from"], "names" in lens, "national" in lens), (B.PLACES, False, False))
        self.assertIn("Ley 9/2017, art. 198.4", pick(lens["note"], "es"))
        self.assertIn("Cuenta, por lo general, desde que se aprueba la factura o la certificación (o desde que entra "
                      "en el registro cuando no hace falta aprobarla), no desde que se presta el servicio.",
                      pick(lens["note"], "es"))
        self.assertIn("It counts, as a rule, from the approval", pick(lens["note"], "en"))
        self.assertEqual(pick(lens["null_label"], "es"), "Ningún ayuntamiento del hexágono comunicó un periodo medio "
                                                         "de pago con operaciones en el 3.º trimestre de 2026")

    def test_the_log_scale_puts_the_legal_limit_on_the_pale_stop(self):
        (lens,), _ = built()
        (lo, hi), ramp = lens["domain"], lens["ramp"]
        self.assertEqual((lens["scale"], lo, hi, len(ramp)), ("log", 1.2, 150, 7))
        t = math.log(B.LIMIT / lo) / math.log(hi / lo)
        self.assertAlmostEqual(t * (len(ramp) - 1), 4)
        self.assertEqual(ramp[4], "#efe3a6")

    def test_one_term_in_english(self):
        (lens,), files = built()
        texts = [pick(lens[k], "en") for k in ("description", "note", "null_label", "unit")]
        self.assertFalse([x for x in texts if "period of payment" in x])
        self.assertTrue(all("average payment period" in x for x in texts if "average" in x))

    def test_the_description_gives_the_numbers_of_the_data(self):
        (lens,), _ = built()
        es, en = pick(lens["description"], "es"), pick(lens["description"], "en")
        self.assertIn("La ciudad del modelo de cesión da el de septiembre de 2026; los demás ayuntamientos, el "
                      "del 3.º trimestre de 2026", es)
        self.assertIn("Comunicaron su periodo medio de pago 4 de los 5 ayuntamientos", es)
        self.assertIn("Entre los mayores que no lo comunicaron: Marratxí.", es)
        self.assertIn("Marratxí. Otro no pagó nada ni tenía facturas pendientes en el periodo: el ministerio le pone "
                      "un 0", es)
        self.assertIn("Another one paid nothing and owed no invoice in the period: the ministry gives it a 0", en)
        self.assertIn("Pasan de 30 días 2 de los 3 ayuntamientos con pagos, y de 60, 2.", es)
        self.assertIn("modelo de cesión, septiembre de 2026, 28,92 días", es)
        self.assertIn("(fichero del 17 de noviembre de 2026)", es)
        self.assertIn("A 0 is paying on the day the count starts (0 town halls)", en)
        self.assertIn("every local entity, 3rd quarter of 2026, 27.15 days", en)

    def test_plurals(self):
        doc = copy.deepcopy(PMP)
        doc["municipalities"]["04001"]["model"] = "cesion"
        doc["municipalities"]["04013"] = town("variables", 0.0, 0.0, 0.0)
        (lens,), _ = built(doc)
        es, en = pick(lens["description"], "es"), pick(lens["description"], "en")
        self.assertIn("Las 2 ciudades del modelo de cesión dan el de septiembre de 2026", es)
        self.assertIn("The 2 cities of the «modelo de cesión» give that of September 2026", en)
        self.assertIn("Otros 2 no pagaron nada ni tenían facturas pendientes en el periodo: el ministerio les pone", es)
        self.assertIn("Another 2 paid nothing", en)

    def test_the_law_on_late_payment_step_by_step(self):
        (lens,), _ = built()
        es, en = pick(lens["description"], "es"), pick(lens["description"], "en")
        self.assertIn("En las ciudades del modelo de cesión, si el periodo medio de pago lo pasa en más de 30 días (más "
                      "de 60 en total) dos meses seguidos, la intervención debe avisar a quien tiene la tutela "
                      "financiera, que puede imponer medidas de gasto, ingreso o cobro; si aun así sigue más de 30 días "
                      "por encima, el Estado puede retener la participación del ayuntamiento en sus tributos para pagar "
                      "a los proveedores (Ley Orgánica 2/2012, artículo 18.5).", es)
        self.assertIn("the comptroller must alert the authority in charge of the town's finances, which may impose "
                      "measures on spending, revenue or collection; if it still stays more than 30 days over, the "
                      "State may withhold", en)
        self.assertIn("Los días cuentan, por lo general, desde que el ayuntamiento aprueba la factura o la "
                      "certificación (o desde que entra en el registro cuando no hace falta aprobarla), no desde que "
                      "se presta el servicio.", es)

    def test_a_town_hall_off_the_map_fails(self):
        doc = copy.deepcopy(PMP)
        doc["municipalities"]["99999"] = town("variables", 1.0)
        with self.assertRaisesRegex(RuntimeError, "PMP: municipalities not on the map"):
            built(doc)


class Counts(unittest.TestCase):
    def test_over_the_limits_is_strictly_over_and_no_operations_do_not_count_as_payments(self):
        munis = {"a": town("variables", 30.0), "b": town("variables", 30.01), "c": town("variables", 60.0),
                 "d": town("variables", 60.5), "e": town("variables", 0.0, 0.0, 0.0), "f": town("cesion", 0.0)}
        got = B.figures(["a", "b", "c", "d", "e", "f", "g"], munis, {"a": 10, "g": 5})
        self.assertEqual(got, {"municipalities": 7, "reporting": 6, "no_operations": 1, "over_limit": 3, "over_60": 1,
                               "residents": 15, "residents_reporting": 10})

    def test_the_advisors_doc(self):
        _, files = built()
        doc = files[B.FILE]
        self.assertEqual(doc["spain"], {"municipalities": 5, "reporting": 4, "no_operations": 1, "over_limit": 2,
                                        "over_60": 2, "residents": 456100, "residents_reporting": 416100})
        self.assertEqual(doc["provinces"]["07"]["reporting"], 0)
        self.assertEqual(doc["provinces"]["28"]["municipalities"], 0)
        self.assertEqual((doc["limit"], doc["month"], doc["quarter"]), (30, 9, 3))


class Check(unittest.TestCase):
    def run_check(self, change=None, lens_values=None, places=True):
        (lens,), files = built()
        doc = copy.deepcopy(files[B.FILE])
        if change:
            change(doc)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pmp.json").write_text(json.dumps(doc))
            values = lens["values"] if lens_values is None else lens_values
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": [{"id": B.LENS, "values": values}]}))
            if places:
                (Path(d) / f"{B.PLACES}.json").write_text(json.dumps(files[B.PLACES]))
            return B.check(d)

    def test_a_good_file_passes_and_a_map_without_it_has_nothing_to_check(self):
        self.assertEqual([lv for lv, _ in self.run_check()], ["PASS"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(B.check(d), [])

    def test_failures(self):
        def more_over_60(doc):  # in Spain and its province alike, so the sums still agree
            for counts in (doc["spain"], doc["provinces"]["04"]):
                counts["over_60"] = counts["over_limit"] + 1

        cases = {
            "Spain is not the sum": (lambda doc: doc["spain"].update(reporting=5), None, "not the sum"),
            "over 60 above over 30": (more_over_60, None, "out of order"),
            # hex 2 holds only a town hall with no operations, hex 1 Abla's figure
            "a value with no figure in its lines": (None, [66.0, 209.9, 5.0, None, 60.0, None], "disagree"),
            "no value with a figure in its lines": (None, [66.0, None, None, None, 60.0, None], "disagree"),
            "lines for fewer hexes": (None, [66.0], "hexes"),
        }
        for what, (change, values, message) in cases.items():
            with self.subTest(what=what):
                out = self.run_check(change, values)
                self.assertTrue([m for lv, m in out if lv == "FAIL" and message in m], out)
        with self.subTest(what="no places file"):
            out = self.run_check(places=False)
            self.assertTrue([m for lv, m in out if lv == "FAIL" and B.PLACES in m], out)


@unittest.skipUnless((ROOT / "sites/es/data/pmp.json").exists(), "Spain's site is not built")
class Built(unittest.TestCase):
    def test_the_published_counts(self):
        doc = json.loads((ROOT / "sites/es/data/pmp.json").read_text())
        spain = doc["spain"]
        self.assertEqual((spain["reporting"], spain["no_operations"], spain["municipalities"] - spain["reporting"]),
                         (6443, 56, 1689))
        interim = ROOT / "data/interim/es/pmp_entidades_locales.json"
        if interim.exists():
            towns = json.loads(interim.read_text())["data"]["municipalities"].values()
            self.assertEqual(sum(1 for m in towns if m["model"] == "cesion"), 106)
        lens = next(l for l in read_web(ROOT / "sites/es/data", "lenses.json")["lenses"]
                    if l["id"] == B.LENS)
        self.assertEqual(lens["reference"], {"value": 30, "label": "plazo legal"})


if __name__ == "__main__":
    unittest.main()
