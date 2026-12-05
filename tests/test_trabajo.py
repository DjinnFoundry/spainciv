"""Labour market and wages: the SEPE registered unemployment (pipeline/sources/es/sepe_paro.py), the Social Security
affiliations (ss_afiliados.py), the residents aged 15–64 (ine.py InePadronEdad, ine_people.py IneCensoEdad), the ADRH
wage share (ine.py IneAdrhFuentes), the AEAT wages by province (aeat_mercado.py) and the lenses and month files built
from them (pipeline/build/spain_trabajo.py)."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.build import spain_trabajo as T
from pipeline.sources.es import aeat_mercado as A
from pipeline.sources.es import ine as INE
from pipeline.sources.es import sepe_paro as P
from pipeline.sources.es import ss_afiliados as S


# ------------------------------------------------------------------ SEPE

SEPE_HEAD = (";;;;PARO REGISTRADO POR MUNICIPIOS DESGLOSADO POR SEXO, TRAMOS DE EDAD Y SECTOR DE LA ACTIVIDAD "
             "ECONÓMICA;;;;;\r\nCódigo mes ;mes;Código de CA;Comunidad Autónoma;Codigo Provincia;Provincia;Codigo "
             "Municipio; Municipio;total Paro Registrado;Paro hombre edad < 25\r\n")


def sepe_csv(rows: list[str]) -> bytes:
    return (SEPE_HEAD + "".join(r + "\r\n" for r in rows)).encode("iso-8859-1")


class SepeTest(unittest.TestCase):
    def test_2006_codes_are_padded_and_latin1_read(self):
        out = P.parse(sepe_csv(["200601;Enero de 2006;1;Andalucía;4;Almería;4001;Abla;56;3",
                                "200601;Enero de 2006;1;Andalucía;4;Almería;4002;Abrucena;0;0",
                                "200602;Febrero de 2006;1;Andalucía;4;Almería;4001;Abla;60;3"]))
        self.assertEqual(out, {"2006-01": {"04001": (56, False), "04002": (0, False)}, "2006-02": {"04001": (60, False)}})

    def test_under_five_is_null_and_flagged(self):
        out = P.parse(sepe_csv(["202610;Octubre de 2026;9;Cataluña;8;Barcelona;08001;Abrera;<5;0",
                                "202610;Octubre de 2026;9;Cataluña;8;Barcelona;08002;Aguilar de Segarra;7;0"]))
        self.assertEqual(out["2026-10"], {"08001": (None, True), "08002": (7, False)})

    def test_bad_rows_fail(self):
        for bad in ["202610;Oct;9;C;8;B;08001;Abrera;n/d;0", "2026-1;Oct;9;C;8;B;08001;Abrera;5;0",
                    "202610;Oct;9;C;8;B;8x01;Abrera;5;0"]:
            with self.assertRaises(ValueError, msg=bad):
                P.parse(sepe_csv([bad]))
        with self.assertRaises(ValueError):  # the same municipality twice in a month
            P.parse(sepe_csv(["202610;O;9;C;8;B;08001;A;5;0", "202610;O;9;C;8;B;08001;A;6;0"]))
        with self.assertRaises(ValueError):  # no header line
            P.parse("202610;O;9;C;8;B;08001;A;5;0\r\n".encode("iso-8859-1"))

    def test_half_year_workbook_rows(self):
        rows = [[None, None, None, None, "PARO REGISTRADO"],
                ["Código mes ", "mes", "Código de CA", "Comunidad Autónoma", "Codigo Provincia", "Provincia",
                 "Codigo Municipio", " Municipio", "total Paro Registrado"],
                ["201307.0", "Julio de 2013", "1.0", "Andalucía", "4.0", "Almería", "4001.0", "Abla", "125.0"]]
        self.assertEqual(P.parse_rows(rows), {"2013-07": {"04001": (125, False)}})

    def test_monthly_statistics_workbook(self):
        sheet = [[], [None, "PARO REGISTRADO SEGÚN SEXO, EDAD Y SECTOR"], [],
                 [None, "CORUÑA A", None, None, "DICIEMBRE 2020"],
                 [None, "MUNICIPIOS", "TOTAL", "SEXO Y EDAD"], [],
                 ["15001.0", "ABEGONDO", "266.0"], ["15902.0", "OZA-CESURAS", " "], [None, "CORUÑA A", "266.0"]]
        book = {"PORTADA": [], "PARO A CORUÑA": sheet, "CONTRATOS CORUÑA": [["x"]]}
        self.assertEqual(P.parse_monthly(book, "2020-12"), {"15001": (266, False), "15902": (0, False)})
        with self.assertRaises(ValueError):  # another month's workbook
            P.parse_monthly(book, "2020-11")

    def test_year_files(self):
        self.assertEqual(P.year_files(2012), ["Paro_por_municipios_2012_csv.csv"])
        self.assertEqual(P.year_files(2013), ["Paro_por_municipios_primer_semestre_2013_xls.xls",
                                              "Paro_por_municipios_segundo_semestre_2013_xls.xls"])
        self.assertEqual(P.month_name("2026-10"), "octubre de 2026")


# ------------------------------------------------------------------ Seguridad Social

def xlsx(path: Path, rows: list[list[str | None]], sheet: str = S.SHEET) -> Path:
    """A one-sheet workbook with inline strings (enough for core.xlsx.sheets)."""
    m = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    cols = "ABCDEFGHIJKL"
    body = "".join(
        f'<row r="{i + 1}">' + "".join(
            f'<c r="{cols[j]}{i + 1}" t="inlineStr"><is><t>{v}</t></is></c>' for j, v in enumerate(row) if v is not None)
        + "</row>" for i, row in enumerate(rows))
    parts = {
        "xl/workbook.xml": f'<workbook {m} {r}><sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f"<worksheet {m}><sheetData>{body}</sheetData></worksheet>",
    }
    with zipfile.ZipFile(path, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return path


def ss_rows(stamp: str, header: list[str], body: list[list[str]]) -> list[list[str | None]]:
    return [[stamp], header, *body]


HEAD_2003 = ["PROVINCIA", "MUNICIPIO", "TRAB", "GENERAL", "AGRARIO", "MAR", "HOGAR", "AUTONOMOS", "CARBON", "TOTAL"]
HEAD_2026 = ["PROVINCIA", "MUNICIPIO", "TRAB", "Reg. General(1)", "R. G.- S.E.Agrario", "R. E. T. Autónomos", "TOTAL",
             "R. E. MAR"]


def provinces_rows(skip: set[str], provincial: int = 0) -> list[list[str]]:
    """A PROVINCIAL row of every province but `skip`, which the test writes itself."""
    from pipeline.sources.es.provinces import PROVINCES
    return [[f"{c} X", "PROVINCIAL", "TRAB.", "0", "0", "0", "0", "0", "0", str(provincial)] for c in PROVINCES if c not in skip]


class SeguridadSocialTest(unittest.TestCase):
    def test_2003_and_2026_headers_read_total_by_name(self):
        old = ss_rows("FECHA DE DATOS: JUNIO DE 2006", HEAD_2003, [
            ["28 MADRID", "28079 MADRID", "TRAB.", "9", "1", "0", "0", "2", "0", "1.805"],
            ["28 MADRID", "PROVINCIAL", "TRAB.", "9", "1", "0", "0", "2", "0", "1.900"],
            ["28 MADRID", "SIN DISTRIBUCIÓN (*)", "TRAB.", "0", "0", "0", "0", "50", "0", "50"],
            *provinces_rows({"28"}), ["NACIONAL", None, "TRAB.", "0", "0", "0", "0", "0", "0", "1.950"]])
        out = S.parse(old, "2006-06")
        self.assertEqual(out["municipalities"], {"28079": (1805, False, False)})
        self.assertEqual((out["provinces"]["28"], out["nation"], out["published"]), (1805, 1805, 1950))
        new = ss_rows("FECHA DE DATOS: OCTUBRE DE 2026", HEAD_2026, [
            ["08 BARCELONA", "08001 ABRERA", "TRAB.", "<5", "0", "<5", "<5", "9"],
            ["08 BARCELONA", "08002 AGUILAR DE SEGARRA", "TRAB.", "<5", "<5", "<5", ">=1.014", "<5"],
            ["08 BARCELONA", "08003 ALELLA", "TRAB.", "<5", "0", "0", " <5", "0"],
            ["08 BARCELONA", "NO DISTRIBUIDOS (*)", "TRAB.", "3", "0", "0", "3", "0"],
            ["08 BARCELONA", "PROVINCIAL", "TRAB.", "0", "0", "0", "1.100", "0"],
            *[[r[0], r[1], r[2], "0", "0", "0", r[-1], "0"] for r in provinces_rows({"08"})],
            ["NACIONAL", None, "TRAB.", "0", "0", "0", "1.103", "0"]])
        out = S.parse(new, "2026-10")
        self.assertEqual(out["municipalities"], {"08001": (None, False, True), "08002": (1014, True, False),
                                                 "08003": (None, False, True)})
        self.assertNotIn("PROVINCIAL", out["municipalities"])
        self.assertEqual(out["provinces"]["08"], 1014)

    def test_totals(self):
        self.assertEqual(S.total("805"), (805, False, False))
        self.assertEqual(S.total(">=1.014"), (1014, True, False))
        self.assertEqual(S.total(">712"), (712, True, False))
        self.assertEqual(S.total(" <5"), (None, False, True))
        self.assertEqual(S.total(">"), (None, False, True))
        for bad in ("", "1,5", "x"):
            with self.assertRaises(ValueError, msg=bad):
                S.total(bad)

    def test_municipalities_above_the_provincial_row_fail(self):
        rows = ss_rows("FECHA DE DATOS: JUNIO DE 2006", HEAD_2003, [
            ["52 MELILLA", "52001 MELILLA", "TRAB.", "0", "0", "0", "0", "0", "0", "17.351"],
            ["52 MELILLA", "PROVINCIAL", "TRAB.", "0", "0", "0", "0", "0", "0", "17.216"],
            *provinces_rows({"52"}), ["NACIONAL", None, "TRAB.", "0", "0", "0", "0", "0", "0", "17.216"]])
        with self.assertRaisesRegex(ValueError, "above the province"):
            S.parse(rows, "2006-06")

    def test_a_noted_stamp_a_province_typo_and_a_nine_digit_entity(self):
        rows = ss_rows("FECHA DE DATOS: ABRIL DE 2011 (**)", HEAD_2003, [
            ["7 BADAJOZ", "060150013 PUEBLONUEVO DEL GUADIANA", "TRAB.", "0", "0", "0", "0", "0", "0", "703"],
            ["06 BADAJOZ", "PROVINCIAL", "TRAB.", "0", "0", "0", "0", "0", "0", "800"],
            *provinces_rows({"06"}), ["NACIONAL", None, "TRAB.", "0", "0", "0", "0", "0", "0", "800"]])
        out = S.parse(rows, "2011-04")
        self.assertEqual(out["municipalities"], {"060150013": (703, False, False)})
        with self.assertRaisesRegex(ValueError, "the sheet says"):
            S.parse(rows, "2011-05")

    def test_the_workbook_is_read_by_its_sheet(self):
        rows = ss_rows("FECHA DE DATOS: MARZO DE 2026", HEAD_2003, [])
        with tempfile.TemporaryDirectory() as d:
            from pipeline.core.xlsx import sheets
            self.assertEqual(S.month_sheet(sheets(xlsx(Path(d) / "a.xlsx", rows))), rows)
            self.assertEqual(S.month_sheet(sheets(xlsx(Path(d) / "b.xlsx", rows, "Hoja1"))), rows)

    def test_index_page_takes_the_revised_file(self):
        link = ('<a href="/descarga/es/{id}" onclick="x" title="Descargar documento {t}. El documento se abrirá en una '
                'nueva ventana.">x</a>')
        page = "".join(link.format(id=i, t=t) for i, t in [
            ("Muni1026", "Octubre 2026"), ("Muni0226", "Febrero 2026"), ("Muni0226R", "Febrero 2026 Revisado"),
            ("141280", "Diciembre 2009"), ("x", "Marzo 20108")])
        self.assertEqual(S.index_links(page), {"2026-10": ("Muni1026", False), "2026-02": ("Muni0226R", True),
                                               "2009-12": ("141280", False), "2018-03": ("x", False)})
        with self.assertRaises(ValueError):
            S.index_links(link.format(id="y", t="Resumen anual"))


# ------------------------------------------------------------------ INE and AEAT

class IneTest(unittest.TestCase):
    def run_source(self, cls, table: int, text: str) -> dict:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / f"{table}.csv").write_text(text, encoding="utf-8")
            src = cls()
            with mock.patch.object(type(src), "raw_dir", new=Path(d)):
                return src.process()

    def test_padron_15_to_64(self):
        rows = ["Sexo;Municipios;Edad (grupos quinquenales);Periodo;Total"]
        for age in INE.WORKING_AGES:
            rows.append(f"Total;28079 Madrid;{INE.working_age_label(age)};1 de enero de 2008;100")
            rows.append(f"Hombres;28079 Madrid;{INE.working_age_label(age)};1 de enero de 2008;40")
        rows += ["Total;28079 Madrid;De 10 a 14 años;1 de enero de 2008;999",
                 "Total;28079 Madrid;De 65 a 69 años;1 de enero de 2008;999",
                 "Total;28079 Madrid;De 15 a 19 años;1 de enero de 2005;5",  # before the series
                 "Total;Total Nacional;De 15 a 19 años;1 de enero de 2008;7"]
        out = self.run_source(INE.InePadronEdad, 33570, "\n".join(rows))
        self.assertEqual(out["working_age"], {"2008": {"28079": 1000}})
        self.assertEqual(out["ages"], [15, 64])

    def test_padron_without_every_group_fails(self):
        with self.assertRaises(RuntimeError):
            self.run_source(INE.InePadronEdad, 33570, "Sexo;Municipios;Edad;Periodo;Total\n"
                            "Total;28079 Madrid;De 15 a 19 años;1 de enero de 2008;100")

    def test_adrh_wage_share_keeps_municipal_rows(self):
        out = self.run_source(INE.IneAdrhFuentes, 30825, "\n".join([
            "Municipios;Distritos;Secciones;Distribución por fuente de ingresos;Periodo;Total",
            "01001 Alegría-Dulantzi;;;Fuente de ingreso: salario;2024;69,5",
            "01001 Alegría-Dulantzi;;;Fuente de ingreso: salario;2023;70,6",
            "01001 Alegría-Dulantzi;;;Fuente de ingreso: pensiones;2024;..",
            "01001 Alegría-Dulantzi;0100101 Alegría-Dulantzi distrito 01;;Fuente de ingreso: salario;2024;68",
            "01002 Amurrio;;;Fuente de ingreso: salario;2024;.",
            "01003 Aramaio;;;Fuente de ingreso: salario;2024;59,4"]))
        self.assertEqual((out["year"], out["wage_share"]), (2024, {"01001": 69.5, "01003": 59.4}))

    def test_census_working_age_every_year_and_counts_unchanged(self):
        from pipeline.sources.es.ine_people import IneCensoEdad, ages_from
        head = "Total Nacional;Provincias;Municipios;Secciones;Sexo;Edad;Periodo;Total"
        rows = [head]
        for year, n in (("2025", 10), ("2026", 20)):
            for geo in (";;;", "28 Madrid;;;", "28 Madrid;28079 Madrid;;"):
                g = geo.split(";")
                row = lambda age, v: f"Total Nacional;{g[0]};{g[1]};;Total;{age};{year};{v}"  # noqa: E731
                rows += [row("Todas las edades", 1000), row("De 65 a 69 años", 100), row("De 85 a 89 años", 10),
                         row("100 y más años", 1)]
                rows += [row(INE.working_age_label(a), n) for a in INE.WORKING_AGES]
        from pipeline.sources.es.provinces import PROVINCES
        check = ["Provincias;Edad;Periodo;Total"] + [f"{c} X;{label};2026;{v}" for c in PROVINCES
                                                     for label, v in (("85 y más años", "1,10"), ("100 y más años", "0,10"))]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "65034.csv").write_text("\n".join(rows), encoding="utf-8")
            (Path(d) / "1488.csv").write_text("\n".join(check), encoding="utf-8")
            src = IneCensoEdad()
            with mock.patch.object(type(src), "raw_dir", new=Path(d)), \
                    mock.patch("pipeline.sources.es.ine.PROVINCES", {"28": PROVINCES["28"]}), \
                    mock.patch("pipeline.sources.es.ine_people.PROVINCES", {"28": PROVINCES["28"]}):
                out = src.process()
        self.assertEqual(out["working_age"]["2025"]["28079"], 100)
        self.assertEqual(out["working_age"]["2026"], {"nation": 200, "28": 200, "28079": 200})
        self.assertEqual(out["municipalities"]["28079"], {"total": 1000, "65": 100, "85": 10, "100": 1})
        self.assertEqual(ages_from(out["provinces"]["28"], 65), 111)


AEAT_PAGE = """<html><body><p>Ejercicio 2024</p><table>
<tr><th></th><th>Asalariados</th><th>Percepciones por persona</th><th>Salarios</th><th>Salario Medio Anual</th></tr>
<tr><td>Total</td><td>21.139.690</td><td>1,1</td><td>546.027.843.900</td><td>25.830</td></tr>
<tr><td>Andalucía</td><td>3.000.000</td><td>1,1</td><td>60.000.000.000</td><td>20.000</td></tr>
<tr><td>Almería</td><td>359.400</td><td>1,2</td><td>6.980.976.129</td><td>19.424</td></tr>
<tr><td>Madrid, Comunidad de</td><td>3.567.847</td><td>1,1</td><td>117.466.966.522</td><td>32.924</td></tr>
</table></body></html>"""


class AeatTest(unittest.TestCase):
    def test_parse(self):
        with mock.patch.object(A, "PROVINCES", {"04": None, "28": None, "01": None, "20": None, "31": None, "48": None}):
            out = A.parse(AEAT_PAGE)
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["nation"], {"earners": 21139690, "wages": 546027843900.0, "mean": 25830})
        self.assertEqual(sorted(out["provinces"]), ["04", "28"])  # no foral province, no community row
        self.assertEqual(out["provinces"]["04"]["mean"], 19424)

    def test_a_missing_province_or_an_unknown_row_fails(self):
        with self.assertRaisesRegex(ValueError, "provinces missing"):
            A.parse(AEAT_PAGE)  # every common-territory province is expected
        with mock.patch.object(A, "PROVINCES", {"04": None, "28": None}), self.assertRaisesRegex(ValueError, "unknown"):
            A.parse(AEAT_PAGE.replace("Almería", "Almeria"))


# ------------------------------------------------------------------ the crosswalk

def change(codigo, destino, tipo, fuente="todas"):
    return T.Change(fuente, codigo, tuple(destino.split()), tipo)


class CrosswalkTest(unittest.TestCase):
    MAP = {"15902", "18105", "18065", "46131", "28079"}

    def test_the_table_loads_and_names_real_kinds(self):
        rows = T.load_changes()
        self.assertTrue(rows)
        self.assertTrue({r.tipo for r in rows} <= T.KINDS)
        for r in rows:
            self.assertEqual(len(r.codigo) in (5, 9), True, r)
            self.assertEqual(bool(r.destino), r.tipo != "sin_destino", r)
        self.assertEqual(T.changes_for(rows, "ss") != T.changes_for(rows, "sepe"), True)

    def test_a_merger_adds_its_old_units(self):
        changes = [change("15026", "15902", "fusion"), change("15063", "15902", "fusion")]
        rows = {"15026": 30, "15063": 10, "28079": 50}
        denom = {"15026": 300, "15063": 100, "28079": 500}  # the Padrón of a year before the merger
        units = T.month_units(rows, set(), changes, self.MAP, denom, {})
        self.assertEqual(units, {"15902": (40, 400), "28079": (50, 500)})

    def test_after_a_segregation_the_parent_covers_both_until_the_new_one_has_a_row(self):
        changes = [change("18105", "18065", "segregacion")]
        pops = {"18105": 6000, "18065": 1000}
        denom = {"18105": 3000, "18065": 1000}  # the new municipality is in the Padrón already
        units = T.month_units({"18105": 400}, set(), changes, self.MAP, denom, pops)
        self.assertEqual(units["18105"], (300, 3000))
        self.assertEqual(units["18065"], (100, 1000))  # the same rate, 10 per 100
        units = T.month_units({"18105": 400}, set(), changes, self.MAP, {"18105": 4000}, pops)  # not yet
        self.assertAlmostEqual(units["18065"][0] / units["18065"][1], 0.1)
        self.assertAlmostEqual(units["18105"][1] + units["18065"][1], 4000)
        units = T.month_units({"18105": 300, "18065": 50}, set(), changes, self.MAP, denom, pops)  # its own row
        self.assertEqual((units["18105"], units["18065"]), ((300, 3000), (50, 1000)))

    def test_a_segregated_municipality_listed_before_it_existed_counts_with_its_parent(self):
        # SEPE lists 06903 Guadiana from 2006, but it has residents of its own only from its segregation (2012): until
        # then its count joins Badajoz's, whose residents include its own.
        changes = [change("06015", "06903", "segregacion")]
        pops = {"06015": 150000, "06903": 2500}
        units = T.month_units({"06015": 9000, "06903": 150}, set(), changes, {"06015", "06903"}, {"06015": 100000},
                              pops)
        self.assertAlmostEqual(units["06015"][0] / units["06015"][1], 9150 / 100000)
        self.assertAlmostEqual(units["06903"][0] / units["06903"][1], 9150 / 100000)

    def test_pueblonuevo_del_guadiana_in_the_social_security_files(self):
        # The real crosswalk: the Social Security lists Pueblonuevo (06902) as entity 060150013 from January 2011 to
        # May 2012 and as 06902 from June 2012; before 2011 its affiliations are in Badajoz's (06015).
        changes = T.changes_for(T.load_changes(), "ss")
        codes = {"06015", "06902"}
        denom = {"06015": 100000, "06902": 1440}
        june_2011 = T.month_units({"06015": 56788, "060150013": 756}, set(), changes, codes, denom, {})
        self.assertEqual(june_2011, {"06015": (56788, 100000), "06902": (756, 1440)})
        units = T.month_units({"06015": 56000}, set(), changes, codes, denom, {})  # 2008: one unit for both
        self.assertEqual(units["06015"][0] + units["06902"][0], 56000)
        self.assertAlmostEqual(units["06015"][1] + units["06902"][1], 101440)
        self.assertAlmostEqual(units["06902"][0] / units["06902"][1], 56000 / 101440)
        self.assertEqual(T.month_units({"06015": 56000, "06902": 778}, set(), changes, codes, denom, {}),
                         {"06015": (56000, 100000), "06902": (778, 1440)})

    def test_suppressed_units_and_codes_without_a_place(self):
        changes = [change("46264", "46131", "antiguo_municipio", "ss"), T.Change("ss", "22091", (), "sin_destino")]
        units = T.month_units({"46131": 100, "46264": None, "22091": 1, "28079": 5}, {"46264"}, changes, self.MAP,
                              {"46131": 1000, "28079": 50}, {})
        self.assertEqual(units, {"28079": (5, 50)})  # Gandia's group has a hidden part: out of both sums
        with self.assertRaisesRegex(ValueError, "99999"):
            T.month_units({"99999": 3}, set(), changes, self.MAP, {}, {})
        self.assertEqual(T.month_units({"99999": 0}, set(), changes, self.MAP, {}, {}), {})  # nothing to place


# ------------------------------------------------------------------ the builder

class BuilderTest(unittest.TestCase):
    # three municipalities; hex 0 holds A, hex 1 holds half of B and C, hex 2 none, hex 3 holds A and B
    GEOIDS = ["28001", "28002", "28003"]
    POPS = [100, 200, 100]
    WEIGHTS = [[(0, 100)], [(1, 100), (2, 100)], [], [(0, 0.0), (1, 100)]]

    def test_hex_rates_leave_suppressed_municipalities_out_of_both_sums(self):
        units = {"28001": (10, 50), "28002": (20, 100)}  # 28003 suppressed: no unit
        rates = T.hex_rates(units, self.GEOIDS, self.POPS, self.WEIGHTS)
        self.assertEqual(rates[0], 20.0)
        self.assertEqual(rates[1], 20.0)  # only B's half: 10 of 50
        self.assertIsNone(rates[2])
        self.assertEqual(rates[3], 20.0)

    def test_denominators_switch_to_the_census_in_2021(self):
        padron = {"working_age": {"2020": {"28001": 1}, "2021": {"28001": 2}}}
        census = {"working_age": {"2021": {"nation": 9, "28": 9, "28001": 3}, "2022": {"28001": 4}}}
        self.assertEqual(T.denominators(padron, census), {2020: {"28001": 1}, 2021: {"28001": 3}, 2022: {"28001": 4}})

    def series(self):
        months = ["2025-11", "2025-12", "2026-01", "2026-02"]
        source = {"months": months,
                  "municipalities": {"28001": [10, 12, 14, 16], "28002": [20, 22, None, 24], "28003": [5, 5, 5, 5]},
                  "suppressed": {"28002": [False, False, True, False]}}
        denom = {2025: {"28001": 100, "28002": 200, "28003": 100}, 2026: {"28001": 100, "28002": 200, "28003": 100}}
        return T.monthly(source, [], set(self.GEOIDS), denom, self.GEOIDS, self.POPS, self.WEIGHTS, decimals=1)

    def test_monthly_fixed_domain_spans_every_month(self):
        m = self.series()
        self.assertEqual(m["months"], ["2025-11", "2025-12", "2026-01", "2026-02"])
        from pipeline.build.lenses import percentile_domain
        self.assertEqual(m["domain"], percentile_domain([v for row in m["hex"] for v in row], False))
        self.assertNotEqual(m["domain"], percentile_domain(m["hex"][-1], False))  # not the last month's own
        self.assertEqual(m["nation"], [35, 39, 19, 45])  # counts: Σ of the municipalities, suppressed ones missing
        self.assertEqual(m["provinces"], {"28": [35, 39, 19, 45]})
        self.assertEqual(m["national"][0], round(100 * 35 / 400, 1))
        self.assertEqual(m["hex"][2][0], 14.0)

    def test_uncovered_lists_every_month_without_a_unit(self):
        source = {"months": ["2025-11", "2025-12", "2026-01"],
                  "municipalities": {"28001": [10, None, 12], "28002": [1, 2, 3], "28003": [None, None, 4]}}
        denom = {2025: {"28001": 100, "28002": 200, "28003": 100}, 2026: {"28001": 100, "28002": 200, "28003": 100}}
        m = T.monthly(source, [], set(self.GEOIDS), denom, self.GEOIDS, self.POPS, self.WEIGHTS, decimals=0)
        self.assertEqual(m["uncovered"], {"28001": ["2025-12", "2025-12"], "28003": ["2025-11", "2025-12"]})

    def test_residents_by_year_for_spain_and_its_provinces(self):
        denom = {2025: {"28001": 100, "28002": 200, "08001": 50}}
        self.assertEqual(T.residents(denom, [2025, 2026]),  # 2026 is not published yet: 2025's
                         {"nation": {"2025": 350, "2026": 350},
                          "provinces": {"08": {"2025": 50, "2026": 50}, "28": {"2025": 300, "2026": 300}}})

    def test_monthly_lens_texts(self):
        m = self.series()
        paro = T.monthly_lens("registered_unemployment", m, m["months"], 1000)
        aff = T.monthly_lens("affiliates", m, m["months"], 1000)
        self.assertEqual(paro["heading"]["es"], "Paro registrado · febrero de 2026")
        self.assertEqual(aff["heading"]["en"], "Affiliations · February 2026")
        # The month is in the heading, which the panel changes; the description says «the month in the title» (the
        # affiliations' one dates its example of the affiliations off the map).
        for lens in (paro, aff):
            self.assertIn("el último día del mes que dice el título", lens["description"]["es"])
            self.assertIn("panel de trabajo", lens["description"]["es"])
            self.assertNotIn("izquierda", lens["description"]["es"])
        self.assertIn("en febrero de 2026 la Seguridad Social da 1000 para España y los municipios suman 45",
                      aff["description"]["es"].replace("\u202f", "").replace(".", ""))
        self.assertIn("no lista", aff["null_label"]["es"])

    def test_the_lens_takes_the_last_month_and_the_year_files_align_to_cells(self):
        m = self.series()
        cells = [0, 1, 3]
        files = T.year_files({"registered_unemployment": m, "affiliates": m}, cells)
        self.assertEqual(sorted(files), ["trabajo_2025.json", "trabajo_2026.json"])
        y = files["trabajo_2026.json"]
        self.assertEqual(y["months"], ["2026-01", "2026-02"])
        self.assertEqual(len(y["registered_unemployment"][1]), len(cells))
        last = [round(v * 10) if v is not None else None for v in (m["hex"][-1][c] for c in cells)]
        self.assertEqual(y["registered_unemployment"][-1], last)  # paro ×10 as integers
        self.assertEqual(y["affiliates"][-1], [m["hex"][-1][c] for c in cells])

    def test_wage_share_weights_municipalities_by_gross_income(self):
        share = {"28001": 80.0, "28002": 40.0}
        gross = {"28001": 30000, "28002": 10000}
        padron = {"28001": 100, "28002": 200}
        v = T.wage_share_values(share, gross, padron, self.GEOIDS, self.POPS, self.WEIGHTS)
        self.assertEqual(v[0], 80.0)
        self.assertEqual(v[1], 40.0)  # 28003 has no share: out of both sums
        # hex 3 holds 100 residents of B only (A's weight is 0): B's share
        self.assertEqual(v[3], 40.0)

    def test_wage_by_province_and_foral_null(self):
        aeat = {"provinces": {"28": {"mean": 32924}}}
        v = T.wage_values(aeat, ["28001", "01001"], [[(0, 10)], [(1, 10)], [(0, 1), (1, 1)]])
        self.assertEqual(v, [32924, None, 32924])

    def test_lenses_only_for_spain(self):
        from pipeline.build import spain
        from pipeline.core.paths import WEB_DATA
        self.assertEqual((T.COUNTRIES, spain.COUNTRIES), (("es",), ("es",)))
        self.assertTrue(set(T.SOURCES) <= set(spain.REQUIRES))
        self.assertIn(f"{T.FILE}.json", spain.PRODUCES)
        us = {l["id"] for l in json.loads((WEB_DATA / "lenses.json").read_text())["lenses"]}
        self.assertFalse(us & {"registered_unemployment", "affiliates", "wage_share", "wage"})


class CheckTest(unittest.TestCase):
    def test_check_notes_a_map_without_the_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(T.check(Path(d)), [])

    def check_files(self, d: Path, **change):
        doc = {"months": ["2026-01", "2026-02"], "years": [2026], "suppressed_from": None,
               "domain": {"registered_unemployment": [0, 20], "affiliates": [0, 100]},
               "series": {"registered_unemployment": {"nation": [30, 31], "provinces": {"28": [10, 11], "08": [20, 20]},
                                                      "national": [7.5, 7.8]},
                          "affiliates": {"nation": [200, 210], "provinces": {"28": [100, 110], "08": [100, 100]},
                                         "national": [50, 52]}},
               "residents": {"nation": {"2026": 400}, "provinces": {"08": {"2026": 150}, "28": {"2026": 250}}},
               "published": {"affiliates": [205, 220], "registered_unemployment": {"2026-02": 31}},
               "uncovered": {"registered_unemployment": {}, "affiliates": {"48914": ["2006-01", "2026-02"]}}}
        for k, v in change.items():
            doc[k] = v
        year = {"months": ["2026-01", "2026-02"], "registered_unemployment": [[10, None], [125, 30]],
                "affiliates": [[50, None], [60, 70]]}
        lenses = {"lenses": [
            {"id": "registered_unemployment", "values": [12.5, None, 3.0], "domain": [0, 20], "period": "2026-02"},
            {"id": "affiliates", "values": [60, None, 70], "domain": [0, 100], "period": "2026-02"}]}
        (d / "world.json").write_text(json.dumps({"owner": [0, -1, 0]}))  # land hexes 0 and 2: the files' rows (A467)
        (d / "trabajo.json").write_text(json.dumps(doc))
        (d / "trabajo_2026.json").write_text(json.dumps(year))
        (d / "lenses.json").write_text(json.dumps(lenses))
        return doc, lenses

    def fails(self, d: Path) -> list[str]:
        return [msg for lvl, msg in T.check(d) if lvl == "FAIL"]

    def test_check_passes_and_catches_a_lens_off_its_last_month(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            _, lenses = self.check_files(d)
            out = T.check(d)
            self.assertEqual(self.fails(d), [], out)
            self.assertTrue(any("48914 (2006-01…2026-02)" in msg for _, msg in out))
            lenses["lenses"][1]["values"][0] = 61
            (d / "lenses.json").write_text(json.dumps(lenses))
            self.assertTrue(self.fails(d))

    def test_check_catches_totals_off_the_published_ones_and_a_rate_off_its_counts(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.check_files(d, published={"affiliates": [205, 220], "registered_unemployment": {"2026-02": 32}})
            self.assertRegex(" ".join(self.fails(d)), "SEPE's municipalities add up to 31 in 2026-02, the published total is 32")
            self.check_files(d, published={"affiliates": [205, 220], "registered_unemployment": {"2026-02": 32}},
                             suppressed_from="2026-01")  # SEPE hides some municipalities: its sum may fall short
            self.assertEqual(self.fails(d), [])
            self.check_files(d, published={"affiliates": [199, 220], "registered_unemployment": {"2026-02": 31}})
            self.assertRegex(" ".join(self.fails(d)), r"more than its NACIONAL row in \['2026-01'\]")
            doc, _ = self.check_files(d)
            doc["series"]["affiliates"]["national"] = [50, 53]
            (d / "trabajo.json").write_text(json.dumps(doc))
            self.assertRegex(" ".join(self.fails(d)), "affiliates: Spain's rate is not its counts")

if __name__ == "__main__":
    unittest.main()
