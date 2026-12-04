"""INE's first names (pipeline/sources/es/ine_nombres.py): the newborn sheets laid out as INE lays them out (the cover,
TOTAL or «Total», Baleares's extra title row, the stray NOMBN/_FREQ_ row, ties, blank counts), the sheet → community
table, every ERRATA entry held against the real files and its rule exercised on toy ones, the sums against Spain, and
the workbook of names by period of birth (triples read by their first column, the abroad column, short lists only before
1930, ‰ against the cohort, the provinces against Spain)."""

import copy
import unittest

from pipeline.core.paths import RAW
from pipeline.core.xlsx import sheets
from pipeline.sources.es import ine_nombres as N
from pipeline.sources.es.provinces import COMMUNITIES, PROVINCES

BOYS = [f"B{k}" for k in range(100)]
GIRLS = [f"G{k}" for k in range(100)]


def sheet(boys: list, girls: list, total=(1000, 950), label="TOTAL", title=("Comunidad",)) -> list[list]:
    """A newborn sheet: titles, the NIÑOS / NIÑAS row, the totals, then [name, count] pairs (None pads the shorter)."""
    rows = [list(title), [None, "NIÑOS", None, None, "NIÑAS"], [label, str(total[0]), None, label, str(total[1])]]
    for k in range(max(len(boys), len(girls))):
        b = boys[k] if k < len(boys) else (None, None)
        g = girls[k] if k < len(girls) else (None, None)
        rows.append([b[0], None if b[1] is None else str(b[1]), None, g[0], None if g[1] is None else str(g[1])])
    return rows + [[None, None]]


def ranked(names, start=500):
    return [(n, start - 3 * k) for k, n in enumerate(names)]


def book(year: int = 2024, cover="Año {y}. Datos definitivos", national="TOTAL", changes=None) -> dict:
    """A whole toy workbook: Spain's 100 per sex and ten per community, the communities' totals adding up to just under
    Spain's."""
    out = {f"Año {year}": [["Instituto Nacional de Estadística"], [cover.format(y=year)], ["Nacional"]],
           national: sheet(ranked(BOYS, 5000), ranked(GIRLS, 5000), total=(19 * 1000 + 50, 19 * 950 + 40))}
    for s in N.SHEET_COMMUNITY:
        out[s] = sheet(ranked(BOYS[:10]), ranked(GIRLS[:10]))
    for s, rows in (changes or {}).items():
        out[s] = rows
    return out


class NewbornSheetTest(unittest.TestCase):
    def test_a_sheet_gives_totals_and_both_lists(self):
        got = N.parse_sheet(sheet(ranked(["MATEO", "HUGO"]), ranked(["SOFIA"])), "x")
        self.assertEqual(got, {"m": {"total": 1000, "top": [["MATEO", 500], ["HUGO", 497]]},
                               "f": {"total": 950, "top": [["SOFIA", 500]]}})

    def test_total_or_Total_and_a_title_row_more(self):
        rows = sheet(ranked(["MARC"]), ranked(["MARIA"]), label="Total", title=("Illes Balears",))
        rows.insert(1, ["Baleares"])  # Baleares's second title row
        self.assertEqual(N.parse_sheet(rows, "x")["m"]["top"], [["MARC", 500]])

    def test_the_stray_header_row_is_skipped(self):
        got = N.parse_sheet(sheet([("JULEN", 60)], [("NOMBN", "_FREQ_"), ("IRATI", 62), ("LUCIA", 55)]), "x")
        self.assertEqual(got["f"]["top"], [["IRATI", 62], ["LUCIA", 55]])

    def test_ties_past_ten_and_blank_counts(self):
        eleven = [(f"N{k}", 100 - k if k < 10 else 91) for k in range(11)]
        got = N.parse_sheet(sheet(eleven, [("MARIA", None), ("PAULA", None), ("LUCIA", 14)]), "x")
        self.assertEqual(len(got["m"]["top"]), 11)
        self.assertEqual(got["f"]["top"], [["MARIA", None], ["PAULA", None], ["LUCIA", 14]])

    def test_counts_that_rise_fail(self):
        with self.assertRaisesRegex(N.NamesError, "descending"):
            N.parse_sheet(sheet([("A", 5), ("B", 6)], []), "x")

    def test_no_header_or_totals_fail(self):
        with self.assertRaisesRegex(N.NamesError, "NIÑOS"):
            N.parse_sheet([["x"]], "x")
        rows = sheet([], [])
        rows[2][0] = "MATEO"
        with self.assertRaisesRegex(N.NamesError, "TOTAL"):
            N.parse_sheet(rows, "x")

    def test_the_cover_gives_the_year_and_its_status(self):
        self.assertEqual(N.cover([["Año 2020. Datos provisionales "]]), (2020, "provisional"))
        self.assertEqual(N.cover([["Año 2025. Datos definitivos"]]), (2025, "definitive"))
        self.assertEqual(N.cover([["Año 2003."]]), (2003, None))
        with self.assertRaises(N.NamesError):
            N.cover([["Nacimientos"]])


class BookTest(unittest.TestCase):
    def test_every_community_sheet_maps_to_one_community(self):
        self.assertEqual(sorted(N.SHEET_COMMUNITY.values()), sorted(COMMUNITIES))
        got = N.parse_book(book(), 2024)
        self.assertEqual(sorted(got["communities"]), sorted(COMMUNITIES))
        self.assertEqual((got["year"], got["status"]), (2024, "definitive"))

    def test_Total_names_the_national_sheet_too(self):
        b = book(national="Total")
        self.assertEqual(len(N.parse_book(b, 2024)["spain"]["m"]["top"]), 100)

    def test_an_unknown_sheet_or_a_missing_community_fails(self):
        b = book()
        b["ATLÁNTIDA"] = b.pop("MELILLA")
        with self.assertRaisesRegex(N.NamesError, "unknown sheet"):
            N.parse_book(b, 2024)
        b = book()
        del b["CEUTA"]
        with self.assertRaisesRegex(N.NamesError, "missing"):
            N.parse_book(b, 2024)

    def test_a_cover_of_another_year_fails(self):
        with self.assertRaisesRegex(N.NamesError, "is of 2023"):
            N.parse_book(book(2023), 2024)

    def test_a_clean_year_has_no_errata_and_fits_spain(self):
        self.assertEqual(N.apply_errata(N.parse_book(book(), 2024), errata=()), [])

    def test_a_gap_in_the_years_fails(self):
        with self.assertRaisesRegex(N.NamesError, "without a gap"):
            N.combine_newborns({2000: book(2000), 2002: book(2002)})


class ErrataRulesTest(unittest.TestCase):
    """The rules on toy years: each anomaly fails unless ERRATA lists it, and an entry fails once the file is fixed."""

    def parsed(self, **changes):
        return N.parse_book(book(changes=changes), 2024)

    def test_a_total_outside_the_band_fails_unless_listed(self):
        p = self.parsed(MURCIA=sheet(ranked(BOYS[:10]), ranked(GIRLS[:10]), total=(1000, 90202)))
        with self.assertRaisesRegex(N.NamesError, "outside"):
            N.apply_errata(copy.deepcopy(p), errata=())
        got = N.apply_errata(p, errata=((2024, "14", "f", "total", 90202),))
        self.assertEqual(got, [{"year": 2024, "community": "14", "sex": "f", "what": "total", "published": 90202}])
        self.assertIsNone(p["communities"]["14"]["f"]["total"])
        self.assertEqual(p["communities"]["14"]["m"]["total"], 1000)

    def test_a_total_entry_fails_once_the_figure_is_fixed(self):
        with self.assertRaisesRegex(N.NamesError, "no longer"):
            N.apply_errata(self.parsed(), errata=((2024, "14", "f", "total", 90202),))

    def test_a_list_with_the_other_sexs_names_fails_unless_listed(self):
        p = self.parsed(NAVARRA=sheet(ranked(GIRLS[:10]), ranked(GIRLS[:10])))
        with self.assertRaisesRegex(N.NamesError, "other sex"):
            N.apply_errata(copy.deepcopy(p), errata=())
        N.apply_errata(p, errata=((2024, "15", "m", "list", "G0"),))
        self.assertIsNone(p["communities"]["15"]["m"]["top"])

    def test_blank_counts_fail_unless_listed(self):
        p = self.parsed(**{"LA RIOJA": sheet(ranked(BOYS[:10]), [(g, None) for g in GIRLS[:9]] + [("G9", 14)])})
        with self.assertRaisesRegex(N.NamesError, "blank"):
            N.apply_errata(copy.deepcopy(p), errata=())
        N.apply_errata(p, errata=((2024, "17", "f", "counts", 9),))
        self.assertEqual(p["communities"]["17"]["f"]["top"][0], ["G0", None])

    def test_spain_below_the_communities_fails(self):
        p = self.parsed()
        p["spain"]["m"]["total"] = 18_000
        with self.assertRaisesRegex(N.NamesError, "Spain"):
            N.apply_errata(p, errata=())

    def test_spain_far_above_the_communities_fails(self):
        p = self.parsed()
        p["spain"]["f"]["total"] = 19 * 950 * 2
        with self.assertRaisesRegex(N.NamesError, "Spain"):
            N.apply_errata(p, errata=())


NEWBORN_DIR = RAW / "ine_nombres_nacidos"


@unittest.skipUnless((NEWBORN_DIR / "nomnac25.xlsx").exists(), "INE's newborn files are not downloaded")
class RealErrataTest(unittest.TestCase):
    """Every ERRATA entry against INE's own files: what it says INE published is what the file has."""

    @classmethod
    def setUpClass(cls):
        years = sorted({y for y, *_ in N.ERRATA})
        cls.parsed = {y: N.parse_book(sheets(NEWBORN_DIR / N.NEWBORN_FILE.format(yy=y % 100)), y) for y in years}

    def test_each_entry_holds(self):
        for y, code, sex, what, published in N.ERRATA:
            c = self.parsed[y]["communities"][code][sex]
            with self.subTest(year=y, community=code, sex=sex, what=what):
                if what == "total":
                    self.assertEqual(c["total"], published)
                elif what == "list":
                    self.assertEqual(c["top"][0][0], published)
                else:
                    self.assertEqual(sum(1 for _, k in c["top"] if k is None), published)

    def test_the_years_apply_cleanly(self):
        for y, p in self.parsed.items():
            got = N.apply_errata(copy.deepcopy(p))
            self.assertEqual(len(got), sum(1 for e in N.ERRATA if e[0] == y), y)


# --- names by period of birth -----------------------------------------------------------------------------------------

def triples(lists: list[list], n: int) -> list[list]:
    rows = []
    for k in range(n):
        row = [str(k + 1)]
        for top in lists:
            row += list(map(str, top[k])) if k < len(top) else [None, None, None]
        rows.append(row)
    return rows


def ranked_pm(names, cohort, start=900):
    return [[n, start - 10 * k, round((start - 10 * k) * 1000 / cohort, 1)] for k, n in enumerate(names)]


DATE = ["Censos de población anuales a fecha 01/01/2025"]
CODES = list(PROVINCES) + [N.ABROAD]
COHORT = 10_000  # every province's and abroad's, per sex and period


def period_sheet(title: str, n: int = 20, shorten: dict | None = None) -> list[list]:
    """A NACIDOS sheet: each label once in the first column of its triple and again, shifted, in the third."""
    rows = [[f"Nombres más frecuentes por Provincia de Nacimiento y Fecha de Nacimiento ({title})"], DATE]
    for block in ("Hombres", "Mujeres"):
        head = [block]
        for c in CODES:
            head += [f"{c} - {PROVINCES.get(c, ('', 'NACIDOS EN EL EXTRANJERO'))[1].upper()}", None,
                     f"{c} - OTRA GRAFÍA"]
        lists = [ranked_pm([f"{block[0]}{c}N{k}" for k in range((shorten or {}).get(c, n))], COHORT) for c in CODES]
        rows += [head, [None] + ["NOMBRE", "FRECUENCIA", "Por 1.000"] * len(CODES)] + triples(lists, n)
    return rows


def spain_sheet(sex: str, labels: list[str]) -> list[list]:
    whole = COHORT * len(CODES)
    head = [None] + [x for lab in labels for x in (lab, None, None)]
    return [["Nombres más frecuentes por Fecha de Nacimiento"], DATE, head,
            [None] + ["NOMBRE", "FRECUENCIA", "Por 1.000"] * len(labels)] + triples(
        [ranked_pm([f"S{sex}{k}" for k in range(50)], whole, 9000) for _ in labels], 50)


def decade_book(typo=True) -> dict:
    """The workbook as INE publishes it, with the women's last period labelled «2020 A 2023» (`typo`)."""
    women = ["NACIDAS ANTES DE 1930", "NACIDAS EN AÑOS 2020 A 2023" if typo else "NACIDAS EN AÑOS 2020 A 2024"]
    return {"Índice": [["x"]], "ESPAÑA_hombres": spain_sheet("m", ["NACIDOS ANTES DE 1930", "NACIDOS EN AÑOS 2020 A 2024"]),
            "ESPAÑA_mujeres": spain_sheet("f", women),
            "NACIDOS ANTES DE 1930": period_sheet("nacidos antes de 1930", shorten={"42": 3}),
            "NACIDOS EN AÑOS 2020": period_sheet("nacidos en el periodo 2020-2024")}


class PeriodTest(unittest.TestCase):
    def test_the_book_reads_spain_provinces_and_abroad(self):
        got = N.combine_periods(decade_book())
        self.assertEqual(got["date"], "2025-01-01")
        self.assertEqual(got["periods"], [{"id": "pre1930", "to": 1929}, {"id": "2020", "from": 2020, "to": 2024}])
        self.assertEqual(sorted(got["provinces"]), sorted(PROVINCES))
        self.assertEqual(got["provinces"]["44"]["f"]["2020"]["top"][0], ["M44N0", 900, 90.0])
        self.assertEqual(got["provinces"]["44"]["f"]["2020"]["cohort"], COHORT)
        self.assertEqual(len(got["provinces"]["42"]["m"]["pre1930"]["top"]), 3)  # a short list before 1930
        self.assertEqual(got["abroad"]["m"]["2020"]["top"][0][0], "H66N0")
        self.assertEqual(len(got["spain"]["f"]["2020"]["top"]), 50)

    def test_period_errata_fix_the_womens_last_label(self):
        errata = (("f", "NACIDAS EN AÑOS 2020 A 2023", "2020"),)
        self.assertEqual(sorted(N.parse_spain_periods(decade_book()["ESPAÑA_mujeres"], "f", errata)), ["2020", "pre1930"])
        with self.assertRaisesRegex(N.NamesError, "no longer"):
            N.parse_spain_periods(decade_book(typo=False)["ESPAÑA_mujeres"], "f", errata)

    def test_a_short_list_after_1930_fails(self):
        b = decade_book()
        b["NACIDOS EN AÑOS 2020"] = period_sheet("nacidos en el periodo 2020-2024", shorten={"42": 3})
        with self.assertRaisesRegex(N.NamesError, "3 names"):
            N.combine_periods(b)

    def test_a_permille_off_its_cohort_fails(self):
        b = decade_book()
        rows = b["NACIDOS EN AÑOS 2020"]
        first_data = next(k for k, r in enumerate(rows) if r and r[0] == "5")
        rows[first_data][3] = "70.5"
        with self.assertRaisesRegex(N.NamesError, "is not of"):
            N.combine_periods(b)

    def test_a_missing_province_or_abroad_fails(self):
        rows = period_sheet("nacidos en el periodo 2020-2024")
        head = next(r for r in rows if r and r[0] == "Hombres")
        k = head.index("66 - NACIDOS EN EL EXTRANJERO")
        head[k] = None
        with self.assertRaisesRegex(N.NamesError, "missing"):
            N.parse_period_sheet(rows)
        head[k] = "99 - NINGUNA"
        with self.assertRaisesRegex(N.NamesError, "not a province"):
            N.parse_period_sheet(rows)

    def test_provinces_that_do_not_add_up_to_spain_fail(self):
        b = decade_book()
        whole = COHORT * len(CODES) * 2
        b["ESPAÑA_hombres"] = spain_sheet("m", ["NACIDOS ANTES DE 1930", "NACIDOS EN AÑOS 2020 A 2024"])
        for r in b["ESPAÑA_hombres"][4:]:
            r[3] = str(round(int(r[2]) * 1000 / whole, 1))  # Spain's cohort twice the provinces'
        with self.assertRaisesRegex(N.NamesError, "add up"):
            N.combine_periods(b)


PERIOD_PATH = RAW / "ine_nombres_decada" / N.PERIOD_FILE


@unittest.skipUnless(PERIOD_PATH.exists(), "INE's names by period of birth are not downloaded")
class RealPeriodTest(unittest.TestCase):
    def test_the_real_book_passes_every_check(self):
        got = N.combine_periods(sheets(PERIOD_PATH))
        self.assertEqual(len(got["periods"]), 11)
        self.assertEqual(got["date"], "2025-01-01")
        self.assertEqual(got["spain"]["f"]["1970"]["top"][0][0], "MARIA CARMEN")


if __name__ == "__main__":
    unittest.main()
