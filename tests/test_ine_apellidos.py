"""INE's most frequent surnames (pipeline/sources/es/ine_apellidos.py): the parsers on rows laid out as the two INE
workbooks lay them out (a header that repeats merged labels, three columns per province, `..` for figures INE does not
publish, the two hidden helper columns), every check that makes them fail, and process() on tiny BIFF8 workbooks
written with the helpers of tests/test_xls.py."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import ine_apellidos as ia
from pipeline.sources.es.provinces import PROVINCES
from test_xls import compound, number, rec, workbook, xl_string, cell_head
from pipeline.core import xls

DATE_ROW = ["Censos de población anuales a fecha 01/01/2025"]
PEOPLE = 1_000_000  # residents of every synthetic province


def surnames(code: str, n: int) -> list[list]:
    """n ranked surnames of a province, the first GARCIA, counts falling by 100 from 20,000, ‰ of PEOPLE."""
    names = ["GARCIA", "NEL·LO", "D'ACOSTA"] + [f"S{code}X{k}" for k in range(3, n)]
    return [[names[k], 20_000 - 100 * k, (20_000 - 100 * k) * 1000 / PEOPLE] for k in range(n)]


def province_rows(codes: list[str], n: int = ia.PER_PROVINCE, top=surnames) -> list[list]:
    """PROVINCIAS_RESIDENCIA as INE lays it out: a title, the date, a blank row, the header with each province named
    in the first column of its triple and the merged label repeated (with another spelling) in the third, the column
    titles, then the ranks."""
    header, titles = ["Orden"], [None]
    for code in codes:
        header += [f"{code} - {PROVINCES[code][1].upper()}", None, f"{code} - OTRA GRAFÍA"]
        titles += ["PRIMER APELLIDO", "FRECUENCIA", "Por 1.000"]
    lists = {c: top(c, n) for c in codes}
    rows = [["Apellidos más frecuentes por Provincia de Residencia"], DATE_ROW, [], header, titles]
    for k in range(n):
        row = [f"{k + 1}.0"]
        for c in codes:
            s, cnt, pm = lists[c][k]
            row += [s, f"{cnt}.0", repr(pm)]
        rows.append(row)
    return rows


def spain_rows(n: int = ia.SPAIN_TOP, population: int = PEOPLE * 52) -> list[list]:
    rows = [["Apellidos más frecuentes"], DATE_ROW, [], ["Orden", "ESPAÑA"], [None, "PRIMER APELLIDO", "FRECUENCIA", "Por 1.000"]]
    for k in range(n):
        cnt = 1_040_000 - 1000 * k
        rows.append([f"{k + 1}.0", "GARCIA" if k == 0 else f"N{k}", f"{cnt}.0", repr(cnt * 1000 / population)])
    return rows


def all_book(rows: list[list]) -> dict:
    """apellidos_frecuencia.xls: its two sheets, the rows split at the first count under 100, with the hidden columns
    5 and 6 (copies, 9999999 for a missing figure)."""
    head = [["Frecuencias de apellidos"], ["Apellidos con frecuencia …"],
            ["Datos procedentes de Censos de población anuales a fecha 01/01/2025"],
            ["", None, "Apellido 1º", "Apellido 2º", "Ambos apellidos"], ["Orden", "Apellido", "Total", "Total", "Total"]]
    out = {s: [r[:] for r in head] for s in ia.ALL_SHEETS}
    for k, (s, first, second, both) in enumerate(rows):
        cell = lambda x: ".." if x is None else f"{x}.0"
        sheet = ia.ALL_SHEETS[0] if first >= 100 else ia.ALL_SHEETS[1]
        out[sheet].append([f"{k + 1}.0", s, f"{first}.0", cell(second), cell(both), "9999999.0" if both is None
                           else f"{both}.0", "9999999.0" if second is None else f"{second}.0"])
    return out


class ParseTest(unittest.TestCase):
    def test_provinces_read_each_triple_by_its_first_column(self):
        got = ia.parse_provinces(province_rows(list(PROVINCES)))
        self.assertEqual(list(got), sorted(PROVINCES))
        self.assertEqual(len(got["44"]), ia.PER_PROVINCE)
        self.assertEqual(got["44"][:2], [["GARCIA", 20000, 20.0], ["NEL·LO", 19900, 19.9]])
        self.assertEqual(got["44"][2][0], "D'ACOSTA")

    def test_a_label_that_is_not_a_province_fails(self):
        rows = province_rows(list(PROVINCES))
        rows[3][1] = "99 - NINGUNA"
        with self.assertRaisesRegex(ValueError, "not a province"):
            ia.parse_provinces(rows)

    def test_a_missing_province_fails(self):
        with self.assertRaisesRegex(ValueError, "51 provinces"):
            ia.parse_provinces(province_rows([c for c in PROVINCES if c != "52"]))

    def test_a_province_twice_fails(self):
        rows = province_rows(list(PROVINCES))
        rows[3][4] = rows[3][1]
        with self.assertRaisesRegex(ValueError, "twice"):
            ia.parse_provinces(rows)

    def test_fewer_than_fifty_rows_fail(self):
        with self.assertRaisesRegex(ValueError, "49 rows"):
            ia.parse_provinces(province_rows(list(PROVINCES), n=49))

    def test_counts_that_rise_fail(self):
        rows = province_rows(list(PROVINCES))
        rows[6][2] = "99999.0"  # the second surname of the first province above the first
        with self.assertRaisesRegex(ValueError, "descending"):
            ia.parse_provinces(rows)

    def test_spain_top(self):
        got = ia.parse_spain_top(spain_rows())
        self.assertEqual(len(got), 100)
        self.assertEqual(got[0][:2], ["GARCIA", 1040000])

    def test_vintage_reads_the_date_of_the_heading(self):
        self.assertEqual(ia.vintage(spain_rows()), "2025-01-01")
        with self.assertRaisesRegex(ValueError, "a fecha"):
            ia.vintage([["Apellidos"], ["sin fecha"]])

    def test_the_national_list_keeps_not_published_as_none_and_ignores_the_hidden_columns(self):
        got = ia.parse_all(all_book([["GARCIA", 1440, 1460, 74], ["NEL·LO", 120, None, None], ["ZRAOULA", 20, 7, None]]))
        self.assertEqual(got, [["GARCIA", 1440, 1460, 74], ["NEL·LO", 120, None, None], ["ZRAOULA", 20, 7, None]])

    def test_a_missing_sheet_fails(self):
        book = all_book([["GARCIA", 1440, 1460, 74]])
        del book[ia.ALL_SHEETS[1]]
        with self.assertRaisesRegex(ValueError, "lacks the sheet"):
            ia.parse_all(book)

    def test_a_gap_in_the_ranks_fails(self):
        book = all_book([["GARCIA", 1440, 1460, 74], ["PEREZ", 1000, 900, 10]])
        book[ia.ALL_SHEETS[0]][-1][0] = "3.0"
        with self.assertRaisesRegex(ValueError, "rank 3.0"):
            ia.parse_all(book)


def combined(**changes) -> tuple[dict, dict]:
    """Both workbooks' sheets for every province, every province surname on the national list."""
    provs = province_rows(list(PROVINCES))
    names = {r[c] for r in provs[5:] for c in range(1, len(r), 3)} - {"GARCIA"}
    spain = spain_rows()
    national = [["GARCIA", 1_040_000, 1_000_000, 50_000]] + [[r[1], int(float(r[2])), None, None] for r in spain[6:]]
    national += [[s, 150, 120, None] for s in sorted(names)]
    top = {ia.SPAIN_SHEET: spain, ia.PROVINCES_SHEET: provs}
    book = all_book(national)
    for k, v in changes.items():
        (top if k in top else book)[k] = v
    return top, book


class CombineTest(unittest.TestCase):
    def test_the_interim(self):
        got = ia.combine(*combined())
        self.assertEqual(got["date"], "2025-01-01")
        self.assertEqual(got["population"], PEOPLE * 52)
        self.assertEqual({p["population"] for p in got["provinces"].values()}, {PEOPLE})
        self.assertEqual(got["all"][0], ["GARCIA", 1_040_000, 1_000_000, 50_000])

    def test_a_permille_off_its_province_fails(self):
        top, book = combined()
        top[ia.PROVINCES_SHEET][10][3] = "30.0"  # 6th surname of Álava: 19,500 people at 30 ‰ is not of a million
        with self.assertRaisesRegex(ValueError, "not of 1,000,000 residents"):
            ia.combine(top, book)

    def test_workbooks_of_different_dates_fail(self):
        top, book = combined()
        top[ia.SPAIN_SHEET][1] = ["Censos de población anuales a fecha 01/01/2024"]
        with self.assertRaisesRegex(ValueError, "different dates"):
            ia.combine(top, book)

    def test_a_province_surname_missing_from_the_national_list_fails(self):
        top, book = combined()
        book[ia.ALL_SHEETS[0]] = [r for r in book[ia.ALL_SHEETS[0]] if r[1:2] != ["NEL·LO"]]
        for k, r in enumerate(row for row in book[ia.ALL_SHEETS[0]] if row and row[0] and row[0][0].isdigit()):
            r[0] = f"{k + 1}.0"
        with self.assertRaisesRegex(ValueError, "NEL·LO"):
            ia.combine(top, book)

    def test_provinces_that_do_not_add_up_to_spain_fail(self):
        with self.assertRaisesRegex(ValueError, "add up"):
            ia.combine(*combined(**{ia.SPAIN_SHEET: spain_rows(population=PEOPLE * 50)}))


def sheet_cells(rows: list[list]) -> bytes:
    """A sheet's cells: numbers as NUMBER records, text as LABEL records (UTF-16 when it is not Latin-1)."""
    out = b""
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            if v is None or v == "":
                continue
            try:
                out += number(r, c, float(v))
            except ValueError:
                wide = any(ord(ch) > 255 for ch in v)
                out += rec(xls.LABEL, cell_head(r, c) + xl_string(v, wide=wide))
    return out


class ProcessTest(unittest.TestCase):
    """process() on two tiny workbooks: two provinces with two surnames each, Spain's three."""

    def test_process_reads_both_workbooks(self):
        provs = {"44": PROVINCES["44"], "51": PROVINCES["51"]}
        tiny = lambda code, n: [["GARCIA", 2000, 2.0], [f"S{code}", 1500, 1.5]]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ia, "PROVINCES", provs), \
                mock.patch.object(ia, "PER_PROVINCE", 2), mock.patch.object(ia, "SPAIN_TOP", 3), \
                mock.patch.object(ia.IneApellidos, "raw_dir", new=property(lambda self: Path(d))):
            top = {ia.SPAIN_SHEET: spain_rows(3, population=PEOPLE * 2),
                   ia.PROVINCES_SHEET: province_rows(list(provs), 2, tiny)}
            national = [["GARCIA", 1_040_000, 1_000_000, None], ["N1", 1_039_000, 5, 1], ["N2", 1_038_000, None, None],
                        ["S44", 1500, 3, None], ["S51", 1500, 2, None]]
            for name, sheets in ((ia.TOP_FILE, top), (ia.ALL_FILE, all_book(national))):
                stream = workbook([(s, any(ord(ch) > 255 for ch in s), sheet_cells(rows)) for s, rows in sheets.items()])
                (Path(d) / name).write_bytes(compound(stream))
            got = ia.IneApellidos().process()
        self.assertEqual(got["vintage"], "INE Apellidos y nombres más frecuentes (Censo anual de población), 1 January 2025")
        self.assertEqual(got["_files"], [ia.TOP_FILE, ia.ALL_FILE])
        self.assertEqual(sorted(got["provinces"]), ["44", "51"])
        self.assertEqual(got["provinces"]["44"]["top"], [["GARCIA", 2000, 2.0], ["S44", 1500, 1.5]])
        self.assertEqual(got["all"][1], ["N1", 1_039_000, 5, 1])


if __name__ == "__main__":
    unittest.main()
