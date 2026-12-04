"""sources/es/oepm_invenciones.py: the real 2025 sheets of both workbooks and the utility models' 2026 sheet of the
November 2026 edition (rows as core/xlsx returns them, tests/fixtures/oepm/), their identities and the totals the OEPM
prints in «La OEPM en cifras 2025», the errors a broken sheet must raise, the provisional year, the one TOTAL cell the
OEPM got wrong, the newest edition winning, link discovery on a snippet of the evolution page, an HTML body rejected,
the archive of editions; and, when downloaded, the archived editions themselves."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core.paths import RAW
from pipeline.sources.es import oepm_invenciones as O
from pipeline.sources.es.provinces import PROVINCES

FIXTURES = Path(__file__).parent / "fixtures" / "oepm"
PAT = json.loads((FIXTURES / "patentes.json").read_text())
MU = json.loads((FIXTURES / "modelos_utilidad.json").read_text())
PAGE = (FIXTURES / "page_patentes.html").read_text()


def row_of(rows, name, start=0):
    return next(k for k in range(start, len(rows)) if len(rows[k]) > 1 and rows[k][1] == name)


def bump(rows, name, col=2, by=1):
    """A copy of `rows` with one more in `name`'s first month (province block), so its Totales no longer agree."""
    out = copy.deepcopy(rows)
    k = row_of(out, name)
    out[k][col] = str(int(out[k][col]) + by)
    return out


class SheetTest(unittest.TestCase):
    def test_the_2025_figures_are_the_annual_reports(self):
        # «La OEPM en cifras 2025»: patents 1.450 (1.273 from residents), utility models 2.923 (2.704); Madrid 299
        for rows, kind, total, residents in ((PAT["2025"], "patentes", 1450, 1273),
                                            (MU["2025"], "modelos_utilidad", 2923, 2704)):
            e = O.parse_sheet(rows, "2025")
            self.assertEqual(e["kind"], kind)
            self.assertFalse(e["provisional"])
            self.assertEqual(e["months"], 12)
            self.assertEqual(sorted(e["provinces"]), sorted(PROVINCES))
            self.assertEqual(sum(e["total"]), total)
            self.assertEqual(sum(sum(v) for v in e["provinces"].values()), residents)
            self.assertEqual(sum(e["non_resident"]), total - residents)
            self.assertNotIn("errata", e)
        self.assertEqual(sum(O.parse_sheet(PAT["2025"], "2025")["provinces"]["28"]), 299)

    def test_the_year_under_way_is_provisional_and_covers_january_to_october(self):
        e = O.parse_sheet(MU["2026"], "2026")
        self.assertTrue(e["provisional"])
        self.assertEqual(e["months"], 10)
        self.assertEqual(e["total"][10:], [None, None])
        self.assertTrue(all(v[10:] == [None, None] for v in e["provinces"].values()))
        self.assertEqual(sum(e["total"][:10]), 2466)
        # the patents' 2026 title and note (the fixture keeps only the sheet's head)
        self.assertEqual((O.kind_of(PAT["2026"]), O.is_provisional(PAT["2026"])), ("patentes", True))

    def test_the_one_wrong_total_cell_is_replaced_and_recorded(self):
        # August's TOTAL prints 186; its provinces, the community block and the row's Totales (2.466) say 189
        e = O.parse_sheet(MU["2026"], "2026")
        self.assertEqual(e["errata"], [{"month": 8, "published": 186, "used": 189}])
        self.assertEqual(e["total"][7], 189)

    def test_a_total_cell_wrong_without_the_other_two_agreeing_fails(self):
        rows = copy.deepcopy(MU["2026"])
        k = row_of(rows, "TOTAL", row_of(rows, "CCAA"))
        rows[k][9] = "186"  # the community block's August now agrees with the wrong cell
        with self.assertRaisesRegex(ValueError, "community row «TOTAL»|community block's TOTAL"):
            O.parse_sheet(rows, "2026")

    def test_two_wrong_total_cells_fail(self):
        # ERRATUM covers one cell: a second TOTAL cell that disagrees with its provinces (and nothing else) fails
        rows = copy.deepcopy(MU["2026"])
        k = row_of(rows, "TOTAL")
        rows[k][2] = str(int(rows[k][2]) + 1)  # January, besides August's printed 186
        rows[k][3] = str(int(rows[k][3]) - 1)  # February, so the row still adds up to its Totales
        with self.assertRaisesRegex(ValueError, "TOTAL differs from its provinces in 3 months"):
            O.parse_sheet(rows, "2026")

    def test_a_blank_year_sheet_is_skipped_and_named(self):
        # a «2027» sheet added before January's data: no month filled, Totales 0 or blank
        blank = copy.deepcopy(MU["2026"])
        for r in blank:
            for j in range(2, min(len(r), 15)):
                if (r[j] or "").strip().isdigit():
                    r[j] = "0" if j == 14 else None  # the months blank, the Totales column 0
        skipped = []
        kind, years = O.parse_book({"2026": MU["2026"], "2027": blank}, "x.xlsx", skipped)
        self.assertEqual((kind, sorted(years), skipped), ("modelos_utilidad", ["2026"], ["2027 (x.xlsx)"]))
        self.assertEqual(sorted(O.parse_book({"2026": MU["2026"], "2027": blank}, "x.xlsx")[1]), ["2026"])
        with self.assertRaisesRegex(ValueError, "kinds"):  # a book of blank sheets only has no year
            O.parse_book({"2027": blank}, "x.xlsx")

    def test_a_province_that_does_not_add_up_fails(self):
        with self.assertRaisesRegex(ValueError, "Madrid's months add up"):
            O.parse_sheet(bump(PAT["2025"], "Madrid"), "2025")

    def test_a_province_one_more_everywhere_but_its_community_fails(self):
        rows = bump(PAT["2025"], "Madrid")
        k = row_of(rows, "Madrid")
        rows[k][14] = str(int(rows[k][14]) + 1)  # its Totales agree, the community and TOTAL do not
        with self.assertRaisesRegex(ValueError, "community 13|TOTAL"):
            O.parse_sheet(rows, "2025")

    def test_an_unknown_name_fails(self):
        rows = copy.deepcopy(PAT["2025"])
        rows[row_of(rows, "Soria")][1] = "Sorya"
        with self.assertRaisesRegex(ValueError, "unknown row «Sorya»"):
            O.parse_sheet(rows, "2025")
        rows = copy.deepcopy(PAT["2025"])
        rows[row_of(rows, "ARAGON")][1] = "ARAGONIA"
        with self.assertRaisesRegex(ValueError, "unknown community row"):
            O.parse_sheet(rows, "2025")

    def test_a_duplicate_province_fails(self):
        rows = copy.deepcopy(PAT["2025"])
        rows[row_of(rows, "Soria")][1] = "Segovia"
        with self.assertRaisesRegex(ValueError, "province 40 twice"):
            O.parse_sheet(rows, "2025")

    def test_a_month_filled_in_only_some_provinces_fails(self):
        rows = copy.deepcopy(MU["2026"])
        rows[row_of(rows, "Madrid")][12] = "0"  # November
        with self.assertRaisesRegex(ValueError, "month 11 is filled in only some"):
            O.parse_sheet(rows, "2026")

    def test_short_month_headers_are_months(self):
        self.assertEqual([O.month_of(c) for c in ("Enero", "Ene", "Diciembre", "Dic", "Totales", "En", None)],
                         [1, 1, 12, 12, None, None, None])

    def test_a_book_of_mixed_kinds_fails(self):
        with self.assertRaisesRegex(ValueError, "kinds"):
            O.parse_book({"2025": PAT["2025"], "2024": MU["2025"]}, "x.xlsx")


class EditionsTest(unittest.TestCase):
    def test_the_newest_edition_wins(self):
        old = O.parse_book({"2025": PAT["2025"]}, "a")
        mu = O.parse_book({"2025": MU["2025"]}, "c")
        revised = copy.deepcopy(old)  # a later edition that revises Madrid's January
        revised[1]["2025"]["provinces"]["28"][0] += 1
        merged = O.merge({"Prov_CCAA_Patentes-2026-11-10.xlsx": revised, "Prov_CCAA_Patentes-2026-02-09.xlsx": old,
                          "Prov_CCAA_ModUtil-2026-02-09.xlsx": mu})
        y = merged["patentes"]["years"]["2025"]
        self.assertEqual(y["edition"], "Prov_CCAA_Patentes-2026-11-10.xlsx")
        self.assertEqual(y["provinces"]["28"][0], old[1]["2025"]["provinces"]["28"][0] + 1)
        self.assertEqual(merged["modelos_utilidad"]["years"]["2025"]["edition"], "Prov_CCAA_ModUtil-2026-02-09.xlsx")
        # a second download on the same day sorts after the first
        self.assertLess(O.edition_key("Prov_CCAA_ModUtil-2026-11-10.xlsx"), O.edition_key("Prov_CCAA_ModUtil-2026-11-10-1.xlsx"))
        with self.assertRaisesRegex(ValueError, "no edition of modelos_utilidad"):
            O.merge({"Prov_CCAA_Patentes-2026-02-09.xlsx": old})

    def test_vintage_names_the_years_and_the_update(self):
        kinds = {"patentes": {"years": {"2024": {}, "2026": {}}}, "modelos_utilidad": {"years": {"2025": {}}}}
        self.assertEqual(O.vintage(kinds, "2026-11-10"),
                         "OEPM, solicitudes por provincias y CCAA, 2024-2026; actualizado el 10 de noviembre de 2026")


class FetchTest(unittest.TestCase):
    def test_the_link_is_found_on_the_page(self):
        self.assertEqual(O.workbook_link(PAGE, "patentes"), O.SITE + "/export/sites/portal/comun/documentos_relacionados/"
                         "XLSX/Graficos-Evolucion-Solicitudes/Prov_CCAA_Patentes.xlsx")
        with self.assertRaisesRegex(ValueError, "0 Prov_CCAA"):
            O.workbook_link("<html>moved</html>", "patentes")
        with self.assertRaisesRegex(ValueError, "2 Prov_CCAA"):
            O.workbook_link(PAGE + PAGE.replace("Prov_CCAA_Patentes", "Prov_CCAA_Otras"), "patentes")

    def test_an_html_body_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            page, html = Path(tmp) / "p.html", Path(tmp) / "w.xlsx"
            page.write_text(PAGE)
            html.write_text("<!DOCTYPE html><html><body>410 Gone</body></html>")
            src = O.OepmInvenciones()
            with mock.patch.object(src, "download", side_effect=lambda url, name, **kw: page if name.endswith(".html") else html), \
                    mock.patch.object(src, "discard") as discard:
                with self.assertRaisesRegex(ValueError, "not a workbook"):
                    src.fetch()
            discard.assert_called_once_with("Prov_CCAA_Patentes.xlsx")

    def test_a_new_download_is_archived_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "Prov_CCAA_Patentes.xlsx").write_bytes(O.ZIP + b"edition one")
            manifest = {"Prov_CCAA_Patentes.xlsx": {"last_modified": "Tue, 10 Nov 2026 02:42:17 PST",
                                                    "retrieved": "2026-12-03T21:58:34+00:00"}}
            adopted = []

            def adopt(sid, url, rel, *, sha256, last_modified, note):
                adopted.append(rel)
                manifest[rel] = {"sha256": sha256}

            src = O.OepmInvenciones()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(O, "read_manifest", return_value=manifest), mock.patch.object(O, "adopt", side_effect=adopt):
                src.archive("u", "Prov_CCAA_Patentes.xlsx")
                src.archive("u", "Prov_CCAA_Patentes.xlsx")  # the same bytes: nothing new
                (raw / "Prov_CCAA_Patentes.xlsx").write_bytes(O.ZIP + b"edition two, same day")
                src.archive("u", "Prov_CCAA_Patentes.xlsx")
            self.assertEqual(adopted, ["archive/Prov_CCAA_Patentes-2026-11-10.xlsx",
                                       "archive/Prov_CCAA_Patentes-2026-11-10-1.xlsx"])
            self.assertEqual((raw / adopted[0]).read_bytes(), O.ZIP + b"edition one")

    def test_a_download_without_last_modified_is_not_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "Prov_CCAA_Patentes.xlsx").write_bytes(O.ZIP)
            src = O.OepmInvenciones()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(O, "read_manifest", return_value={}):
                with self.assertRaisesRegex(RuntimeError, "Last-Modified"):
                    src.archive("u", "Prov_CCAA_Patentes.xlsx")


@unittest.skipUnless((RAW / "oepm_invenciones" / O.ARCHIVE).exists(), "the OEPM workbooks are not downloaded")
class DownloadedTest(unittest.TestCase):
    def test_the_archived_editions_process(self):
        d = O.OepmInvenciones().process()
        for kind in O.KINDS:
            years = d["kinds"][kind]["years"]
            self.assertIn("2025", years)
            self.assertTrue(years[max(years)]["provisional"] or years[max(years)]["months"] == 12)
        self.assertEqual(sum(d["kinds"]["patentes"]["years"]["2025"]["total"]), 1450)
        self.assertRegex(d["updated"], r"^\d{4}-\d{2}-\d{2}$")


if __name__ == "__main__":
    unittest.main()
