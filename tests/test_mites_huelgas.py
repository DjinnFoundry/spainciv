"""sources/es/mites_huelgas.py: the index page's editions, the sheet layouts (a column per month; the accumulated
block with the Ministry's ratio, with and without it) on rows made up here in the workbooks' layout, the identities, a
blank province, the Ministry's provisional note, a workbook written byte by byte, fetch and process; the real sheets of
May 2026 (accumulated by territorial effect) and of the annual table by community of 2020; and, when it has been
downloaded, the October 2026 edition."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.core.paths import RAW
from pipeline.sources.es import mites_huelgas as H
from pipeline.sources.es.provinces import COMMUNITIES, PROVINCES, display_name
from tests.test_xls import cell_head, compound, rec, workbook, xl_string
from pipeline.core import xls

FIXTURES = Path(__file__).parent / "fixtures" / "huelgas"
MONTHS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
          "Noviembre", "Diciembre"]
# How the workbooks write the one-province communities and two province names that changed between editions.
ONE = {"33": "ASTURIAS (PRINCIPADO DE)", "07": "BALEARS (ILLES)", "39": "CANTABRIA ", "28": "MADRID (COMUNIDAD DE)",
       "30": "MURCIA (REGIÓN DE)", "31": "NAVARRA (C. FORAL DE)", "26": "RIOJA (LA)", "51": "Ceuta", "52": "Melilla"}
SPELLING = {"20": "Guipúzcoa", "38": "S.C.Tenerife", "35": "Las Palmas", "03": "Alicante"}
MULTI_NAMES = {"01": "ANDALUCÍA", "02": "ARAGÓN", "05": "CANARIAS", "07": "CASTILLA Y LEÓN", "08": "CASTILLA-LA MANCHA",
               "09": "CATALUÑA", "10": "COMUNITAT VALENCIANA", "11": "EXTREMADURA", "12": "GALICIA", "16": "PAÍS VASCO"}


def days_of(code: str) -> int:
    return int(code) * 10  # a province's days in the made-up sheets


def body(per_province, blank=(), drop=(), extra=()):
    """[(name, [figures])] in the workbooks' order: TOTAL, then each community and its provinces. A province's
    figures are per_province(code); a blank one has none; the communities and TOTAL add them up (blank ones too,
    as the Ministry's totals do)."""
    rows, total = [], 0
    for comm, (_, provs) in COMMUNITIES.items():
        if len(provs) == 1:
            p = provs[0]
            figs = per_province(p)
            total += sum(figs)
            if p not in drop:
                rows.append((f"   {ONE[p]}", [] if p in blank else figs))
            continue
        sums = [sum(x) for x in zip(*[per_province(p) for p in provs])]
        total += sum(sums)
        rows.append((f"   {MULTI_NAMES[comm]}", sums))
        for p in provs:
            if p not in drop:
                indent = "  " if p == "20" else "     "  # odd indentation, as Gipuzkoa's in 2025
                rows.append((indent + SPELLING.get(p, display_name(PROVINCES[p][1])), [] if p in blank else per_province(p)))
    return [("   TOTAL", [total])] + rows + list(extra)


def monthly_sheet(year=2025, months=12, **kw):
    """A sheet in the layout of HUE-SS-4-II: the year's days by month (all in the first month)."""
    per = lambda p: [days_of(p)] + [0] * (months - 1)  # noqa: E731
    rows = [["HUELGAS Y CIERRES PATRONALES"], [], ["HUE-SS-4-II. JORNADAS NO TRABAJADAS SEGÚN PROVINCIA Y COMUNIDAD "
            "AUTÓNOMA DE COTIZACIÓN (1)"], [], [f"{year}(*)"], ["COMUNIDADES AUTÓNOMAS Y PROVINCIAS", "JORNADAS NO TRABAJADAS"],
            [None] + MONTHS[:months], []]
    for name, figs in body(per, **kw):
        if name.strip() == "TOTAL":
            figs = [figs[0]] + [0] * (months - 1)
        rows.append([name] + [f"{v}.0" for v in figs])
    return rows + [[], [f"(*) Incluye las huelgas generales. Datos actualizados a día 5 de Marzo de {year + 1}."]]


def accumulated_sheet(year=2026, to="Octubre", **kw):
    """A sheet in the layout of HUE-SS-5: the month's and the accumulated participants, days and ratio."""
    rows = [["HUELGAS Y CIERRES PATRONALES"], [], ["HUE-SS-5. TRABAJADORES PARTICIPANTES, JORNADAS NO TRABAJADAS Y "
            "JORNADAS NO TRABAJADAS POR CADA 1000 AFILIADOS SEGÚN SEXO, NACIONALIDAD, EDAD, TIPO DE CONTRATO, CCAA Y "
            "PROVINCIA"], [], [f"{year} (*) "],
            [None, None, None, to, None, None, None, None, None, f"Acumulado Enero-{to}"],
            [None, None, None, " PARTICIPANTES", None, "JORNADAS NO TRABAJADAS", None,
             "JORNADAS NO TRABAJADAS POR CADA 1000 AFILIADOS (1)", None, " PARTICIPANTES", None,
             "JORNADAS NO TRABAJADAS", None, "JORNADAS NO TRABAJADAS POR CADA 1000 AFILIADOS (1)"], []]
    lines = body(lambda p: [days_of(p)], **kw)
    line = lambda name, figs: [name, None, None, "1.0", None, "1.0", None, "0.5", None, "9.0", None,  # noqa: E731
                               *( [f"{figs[0]}.0", None, f"{figs[0] / 100}"] if figs else [] )]
    rows.append(line("TOTAL", lines[0][1]))
    rows += [[], ["SEXO"], [None, "Hombres ", None, "1.0", None, "1.0", None, "0.1", None, "5.0", None, "5.0", None, "0.1"], []]
    rows.append(["COMUNIDADES AUTÓNOMAS Y PROVINCIAS"])
    rows += [line(name, figs) for name, figs in lines[1:]]
    return rows + [[], [f"(*) Datos provisionales. Incluye las huelgas generales. Actualizados a día 7 de noviembre de {year}."]]


class EditionsTest(unittest.TestCase):
    PAGE = " ".join(f'<a href="{H.BASE}hue{y}{m}publicacion/hue_SS_{n:02d}_{y}.xls">' for y, ms in
                    ((19, [(11, "nov"), (12, "dic")]), (20, [(12, "dic")]), (21, [(1, "ene"), (2, "feb")])) for n, m in ms)

    def test_december_of_each_year_and_the_latest_of_the_year_under_way(self):
        got = H.editions(self.PAGE, date(2021, 3, 10))
        self.assertEqual(got, {2019: H.BASE + "hue19dicpublicacion/hue_SS_12_19.xls",
                               2020: H.BASE + "hue20dicpublicacion/hue_SS_12_20.xls",
                               2021: H.BASE + "hue21febpublicacion/hue_SS_02_21.xls"})

    def test_a_year_without_december_before_the_last_fails(self):
        page = self.PAGE.replace("hue20dicpublicacion/hue_SS_12_20", "hue20novpublicacion/hue_SS_11_20")
        with self.assertRaisesRegex(ValueError, "no December edition of 2020"):
            H.editions(page, date(2021, 3, 10))

    def test_an_xlsx_link_fails_and_is_never_cut_to_xls(self):
        page = self.PAGE + f' <a href="{H.BASE}hue21marpublicacion/hue_SS_03_21.xlsx">'
        self.assertEqual([m[0] for m in H.LINK.finditer(page)][-1], "hue21febpublicacion/hue_SS_02_21.xls")
        with self.assertRaisesRegex(ValueError, r"hue_SS_03_21\.xlsx; core/xls reads only \.xls"):
            H.editions(page, date(2021, 4, 10))

    def test_a_link_naming_two_months_fails(self):
        with self.assertRaisesRegex(ValueError, "two different months"):
            H.editions(self.PAGE + f' {H.BASE}hue21marpublicacion/hue_SS_04_21.xls', date(2021, 5, 1))


class MonthlyTest(unittest.TestCase):
    def test_reads_every_province_with_spellings_and_indentation(self):
        e = H.parse_months(monthly_sheet())
        self.assertEqual(e["year"], 2025)
        self.assertEqual(e["to"], "2025-12")
        self.assertEqual(e["updated"], "2026-03-05")  # «5 de Marzo»: the month's capital letter
        self.assertFalse(e["provisional"])  # the note does not say «Datos provisionales»
        self.assertEqual(e["provinces"], {c: days_of(c) for c in PROVINCES})
        self.assertEqual(e["total"], sum(days_of(c) for c in PROVINCES))
        self.assertEqual(e["blank"], [])

    def test_one_province_communities_are_their_province(self):
        e = H.parse_months(monthly_sheet())
        for code in ("26", "28", "33", "51"):
            self.assertEqual(e["provinces"][code], days_of(code))

    def test_a_partial_year_ends_at_its_last_month_column(self):
        self.assertEqual(H.parse_months(monthly_sheet(year=2026, months=4))["to"], "2026-04")

    def test_a_blank_province_is_reported_and_left_out(self):
        e = H.parse_months(monthly_sheet(year=2020, blank=("26",)))
        self.assertEqual(e["blank"], ["26"])
        self.assertNotIn("26", e["provinces"])
        self.assertEqual(e["total"] - sum(e["provinces"].values()), days_of("26"))

    def test_a_blank_province_in_a_multi_province_community(self):
        e = H.parse_months(monthly_sheet(blank=("20",)))
        self.assertEqual(e["blank"], ["20"])
        self.assertEqual(e["total"] - sum(e["provinces"].values()), days_of("20"))

    def test_two_blank_rows_fail_as_such(self):
        # one top-level (La Rioja) and one in a multi-province community (Gipuzkoa)
        with self.assertRaisesRegex(ValueError, r"2 province rows without figures \['20', '26'\]"):
            H.parse_months(monthly_sheet(blank=("26", "20")))

    def test_a_missing_or_repeated_province_fails(self):
        with self.assertRaisesRegex(ValueError, r"provinces missing \['04'\]"):
            H.parse_months(monthly_sheet(drop=("04",)))
        with self.assertRaisesRegex(ValueError, "two rows for province 20"):
            H.parse_months(monthly_sheet(extra=[("     Gipuzkoa", [1])]))

    def test_identities_that_do_not_hold_fail(self):
        rows = monthly_sheet()
        k = next(i for i, r in enumerate(rows) if r and (r[0] or "").strip() == "TOTAL")
        rows[k][1] = str(float(rows[k][1]) + 1)
        with self.assertRaisesRegex(ValueError, "TOTAL is"):
            H.parse_months(rows)
        rows = monthly_sheet()
        k = next(i for i, r in enumerate(rows) if r and (r[0] or "").strip() == "Almería")
        rows[k][1] = "1.0"
        with self.assertRaisesRegex(ValueError, "community 01"):
            H.parse_months(rows)

    def test_an_unknown_row_with_figures_fails(self):
        with self.assertRaisesRegex(ValueError, "unknown row «Atlántida»"):
            H.parse_months(monthly_sheet(extra=[("   Atlántida", [3])]))


class AccumulatedTest(unittest.TestCase):
    def test_reads_days_and_ratio_by_header_text(self):
        e = H.parse_accumulated(accumulated_sheet())
        self.assertEqual((e["year"], e["to"], e["updated"], e["provisional"]), (2026, "2026-10", "2026-11-07", True))
        self.assertEqual(e["provinces"], {c: days_of(c) for c in PROVINCES})
        self.assertEqual(e["ratio"]["04"], days_of("04") / 100)
        self.assertEqual(e["ratio"]["ES"], e["total"] / 100)
        self.assertEqual(len(e["ratio"]), 53)

    def test_the_ratio_column_is_optional(self):
        rows = [[c if c is None or "1000" not in c else "OTRA COSA" for c in r] if k == 6 else r
                for k, r in enumerate(accumulated_sheet())]
        e = H.parse_accumulated(rows)
        self.assertNotIn("ratio", e)
        self.assertEqual(e["provinces"], {c: days_of(c) for c in PROVINCES})

    def test_parse_book_prefers_the_sheet_with_the_ratio(self):
        book = {"HUE-SS-4-II": monthly_sheet(year=2026, months=10), "HUE-SS-5": accumulated_sheet()}
        self.assertIn("ratio", H.parse_book(book))
        self.assertNotIn("ratio", H.parse_book({"X": monthly_sheet()}))
        with self.assertRaisesRegex(ValueError, "no sheet"):
            H.parse_book({"X": [["nada"]]})

    def test_the_real_rows_of_october_2026(self):
        rows = json.loads((FIXTURES / "hue_ss5_2026_excerpt.json").read_text())["rows"]
        # the excerpt lacks most provinces, so only the identity-free parts are read here: the columns and the notes
        self.assertEqual(H.sheet_year(rows), 2026)
        self.assertEqual(H.updated(rows), "2026-11-07")
        with self.assertRaisesRegex(ValueError, "provinces missing"):
            H.parse_accumulated(rows)


class TerritorialTest(unittest.TestCase):
    ROWS = json.loads((FIXTURES / "hue_ss4_2026_05.json").read_text())["rows"]

    def test_the_real_sheet_of_may_2026(self):
        # an edition with no HUE-SS-5 and no HUE-SS-4-II: only the accumulated days by territorial effect
        e = H.parse_book({"Indice": [["Trabajadores participantes en huelgas y jornadas no trabajadas, según "
                                      "repercusión territorial de las huelgas"]], "HUE-SS-4": self.ROWS})
        self.assertEqual((e["year"], e["to"], e["updated"], e["provisional"]), (2026, "2026-05", "2026-06-05", True))
        self.assertEqual((e["total"], len(e["provinces"]), e["blank"]), (649576, 52, []))
        self.assertEqual((e["provinces"]["20"], e["provinces"]["26"], e["provinces"]["51"]), (49178, 2703, 148))
        self.assertNotIn("ratio", e)

    def test_the_days_column_is_the_accumulated_one_under_the_days_header(self):
        rows = [list(r) for r in self.ROWS]
        k = next(i for i, r in enumerate(rows) if r and (r[0] or "").strip() == "TOTAL")
        rows[k][2] = "1.0"  # the participants' accumulated column: not read
        self.assertEqual(H.parse_territorial(rows)["total"], 649576)
        rows[k][4] = "1.0"
        with self.assertRaisesRegex(ValueError, "TOTAL is 1"):
            H.parse_territorial(rows)


class AnnualTest(unittest.TestCase):
    def test_the_annual_table_of_2020_gives_la_rioja(self):
        rows = json.loads((FIXTURES / "hue_r3_2020.json").read_text())["rows"]
        got = H.annual_days(rows)
        self.assertEqual(got["26"], 85)
        self.assertEqual(got["28"], 25945)
        self.assertEqual(sorted(got), sorted(["33", "07", "39", "28", "30", "31", "26"]))  # Ceuta and Melilla share a row

    def test_parse_book_adds_it_for_a_blank_one_province_community(self):
        r3 = json.loads((FIXTURES / "hue_r3_2020.json").read_text())["rows"]
        e = H.parse_book({"HUE-SS-R3": r3, "HUE-SS-4-II": monthly_sheet(year=2020, blank=("26",))})
        self.assertEqual(e["annual"], {"26": 85})
        self.assertNotIn("annual", H.parse_book({"HUE-SS-R3": r3, "HUE-SS-4-II": monthly_sheet(year=2020)}))


def write_book(rows) -> bytes:
    """A one-sheet .xls workbook (HUE-SS-4-II) with `rows` as text cells."""
    cells = b""
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            if v is not None:
                cells += rec(xls.LABEL, cell_head(r, c) + xl_string(v, wide=True))
    return compound(workbook([("HUE-SS-4-II", False, cells)]))


class WorkbookTest(unittest.TestCase):

    def test_a_workbook_written_here_and_an_html_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp) / "a.xls", Path(tmp) / "b.xls"
            good.write_bytes(write_book(monthly_sheet()))
            bad.write_bytes(b"<!DOCTYPE html><html>error</html>")
            self.assertTrue(H.is_workbook(good))
            self.assertFalse(H.is_workbook(bad))
            self.assertEqual(H.parse_book(xls.sheets(good))["total"], sum(days_of(c) for c in PROVINCES))

    def test_fetch_fails_with_the_url_on_an_html_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            index, page = Path(tmp) / "index.html", Path(tmp) / "x.xls"
            index.write_text(EditionsTest.PAGE)
            page.write_text("<html>Página no encontrada</html>")
            src = H.MitesHuelgas()
            with mock.patch.object(src, "download", side_effect=lambda url, name, **kw: index if name == H.INDEX_FILE else page), \
                    mock.patch.object(src, "discard") as discard:
                with self.assertRaisesRegex(ValueError, r"hue19dicpublicacion/hue_SS_12_19\.xls is not a workbook"):
                    src.fetch()
            discard.assert_called_once_with("hue_SS_12_19.xls")

    def test_fetch_force_downloads_every_edition_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            index, book = Path(tmp) / "index.html", Path(tmp) / "x.xls"
            index.write_text(EditionsTest.PAGE)
            book.write_bytes(write_book(monthly_sheet()))
            src = H.MitesHuelgas()
            calls = []
            def download(url, name, **kw):
                calls.append((name, kw.get("force")))
                return index if name == H.INDEX_FILE else book
            with mock.patch.object(src, "download", side_effect=download), \
                    mock.patch.object(H, "date", wraps=date) as d:
                d.today.return_value = date(2021, 3, 10)
                src.fetch(force=True)
                self.assertEqual(calls, [(H.INDEX_FILE, True), ("hue_SS_12_19.xls", True), ("hue_SS_12_20.xls", True),
                                         ("hue_SS_02_21.xls", True)])
                calls.clear()
                src.fetch()
                self.assertTrue(all(force is False for _, force in calls))

    def test_process_says_fetch_again_for_a_missing_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / H.INDEX_FILE).write_text(EditionsTest.PAGE)
            src = H.MitesHuelgas()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(tmp)), \
                    mock.patch.object(H, "date", wraps=date) as d:
                d.today.return_value = date(2021, 3, 10)
                with self.assertRaisesRegex(ValueError, r"missing or not a workbook \(fetch it again from .*hue_SS_12_19\.xls\)"):
                    src.process()


class VintageTest(unittest.TestCase):
    def test_names_the_editions(self):
        eds = {str(y): {"to": f"{y}-12", "updated": f"{y + 1}-03-07"} for y in range(2019, 2026)}
        eds["2026"] = {"to": "2026-10", "updated": "2026-11-07"}
        self.assertEqual(H.vintage(eds), "avances de diciembre de los años 2019 a 2025 y el avance de octubre de 2026; "
                                         "actualizado el 7 de noviembre de 2026")
        from pipeline.build.texts_es import vintage
        self.assertEqual(vintage(H.vintage(eds))["en"], "December releases of 2019 to 2025 and the release of "
                                                        "October 2026; updated 7 November 2026")
        del eds["2026"]
        self.assertEqual(vintage(H.vintage({"2019": eds["2019"]}))["en"], "December release of 2019; updated 7 March 2020")


@unittest.skipUnless((RAW / "mites_huelgas" / "hue_SS_10_26.xls").exists(), "the October 2026 edition is not downloaded")
class RealTest(unittest.TestCase):
    def test_october_2026(self):
        e = H.parse_book(xls.sheets(RAW / "mites_huelgas" / "hue_SS_10_26.xls"))
        self.assertEqual((e["to"], e["total"], e["blank"]), ("2026-10", 1445751, []))
        self.assertAlmostEqual(e["ratio"]["ES"], 77.52999282498823)


if __name__ == "__main__":
    unittest.main()
