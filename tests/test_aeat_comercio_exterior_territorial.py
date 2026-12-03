"""The AEAT's monthly territorial customs files (pipeline/sources/es/aeat_comercio_exterior_territorial.py): exports
only, olive oil and pomace oil apart, lines with no province, cents to euros, the header check, and the twelve months of
the campaign, on fixed-width lines written as the AEAT writes them."""

import io
import re
import unittest
import zipfile

from pipeline.sources.es import aeat_comercio_exterior_territorial as A

HEAD = "AA F AD PR PA POSICION T  PESO (KG.)   UNIDADES    V.ESTADISTI  DF"


def line(flow="E", prov="23", cn8="15092000", kg=1000, cents=500000, year="24"):
    """One line in the file's columns: year, flow, customs, province of origin, country, NC8, transport, kg, units,
    value in cents, tax province."""
    return f"{year} {flow} 23 {prov:2} IT {cn8} 3 {kg:012d} {0:012d} {cents:012d} 23"


class LineTest(unittest.TestCase):
    def test_the_columns_are_where_the_header_says(self):
        l = line()
        self.assertEqual((l[0:2], l[3], l[8:10], l[14:22], l[25:37], l[51:63]),
                         ("24", "E", "23", "15092000", "000000001000", "000000500000"))
        A.check_header(HEAD)
        A.check_header("AA F AD PR PA POSICION T  PESO (KG)    UNIDADES    V ESTADISTI  DF")  # the 2025 spelling

    def test_another_header_fails(self):
        with self.assertRaisesRegex(ValueError, "unexpected header"):
            A.check_header("AA F PR AD PA POSICION T  PESO (KG.)   UNIDADES    V.ESTADISTI  DF")
        with self.assertRaisesRegex(ValueError, "unexpected header"):
            A.parse_lines(["AA F AD PR PA POSICION T PESO", line()], 2024)

    def test_only_exports(self):
        out = A.parse_lines([HEAD, line(), line(flow="I", kg=5000)], 2024)
        self.assertEqual(out["provinces"]["23"]["olive_t"], 1.0)

    def test_olive_and_pomace_apart_and_other_goods_out(self):
        out = A.parse_lines([HEAD, line(cn8="15099000", kg=2000), line(cn8="15101000", kg=3000, cents=100),
                             line(cn8="15200000", kg=9000), line(cn8="20057000", kg=9000)], 2024)
        p = out["provinces"]["23"]
        self.assertEqual((p["olive_t"], p["pomace_t"]), (2.0, 3.0))
        self.assertEqual(out["olive_by_cn8"], {"15099000": 2.0})

    def test_a_blank_province_goes_to_unassigned(self):
        out = A.parse_lines([HEAD, line(prov="  ", kg=4000, cents=200), line(prov="  ", cn8="15100000", kg=1000)],
                            2024)
        self.assertEqual(out["provinces"], {})
        self.assertEqual((out["unassigned_t"], out["unassigned_pomace_t"], out["unassigned_eur"]), (4.0, 1.0, 2.0))

    def test_cents_to_euros(self):
        out = A.parse_lines([HEAD, line(cents=123456)], 2024)
        self.assertEqual(out["provinces"]["23"]["olive_eur"], 1234.56)

    def test_a_line_of_another_year_or_province_fails(self):
        with self.assertRaisesRegex(ValueError, "year 23"):
            A.parse_lines([HEAD, line(year="23")], 2024)
        with self.assertRaisesRegex(ValueError, "unknown province"):
            A.parse_lines([HEAD, line(prov="99")], 2024)

    def test_the_zip_holds_one_latin1_file(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("tr24oc24", "\n".join([HEAD, line()]).encode("latin-1"))
        self.assertEqual(A.read_zip(buf.getvalue()), [HEAD, line()])


class CampaignTest(unittest.TestCase):
    def test_the_months_run_october_to_september(self):
        A.check_months(A.MONTHS)
        self.assertEqual([A.month_key(y, f) for y, f, _ in (A.MONTHS[0], A.MONTHS[-1])], ["2024-10", "2025-09"])
        with self.assertRaisesRegex(ValueError, "October to September"):
            A.check_months(A.MONTHS[1:] + A.MONTHS[:1])
        with self.assertRaisesRegex(ValueError, "October to September"):
            A.check_months(A.MONTHS[:5] + A.MONTHS[6:] + [(2025, "octubre", "oc")])

    def test_the_month_codes_match_the_urls(self):
        codes = {"octubre": "oc", "noviembre": "nv", "diciembre": "dc", "enero": "en", "febrero": "fb", "marzo": "mz",
                 "abril": "ab", "mayo": "my", "junio": "jn", "julio": "jl", "agosto": "ag", "septiembre": "sp"}
        for year, folder, code in A.MONTHS:
            self.assertEqual(code, codes[folder])
            u = A.url(year, folder, code)
            self.assertRegex(u, rf"/territoriales_mens/{year}/{folder}/tr{year % 100:02d}{code}24\.zip$")
            self.assertTrue(u.endswith(A.file_name(year, code)))
        self.assertEqual(A.url(2024, "octubre", "oc"), A.BASE + "/2024/octubre/tr24oc24.zip")

    def test_definitive_through_is_a_month_of_the_window(self):
        self.assertIn(A.DEFINITIVE_THROUGH, [A.month_key(y, f) for y, f, _ in A.MONTHS])
        self.assertRegex(A.DEFINITIVE_THROUGH, re.compile(r"^\d{4}-\d{2}$"))

    def test_combine_adds_the_months(self):
        a = A.parse_lines([HEAD, line(kg=1000, cents=100), line(prov="41", kg=3000), line(prov="  ", kg=500)], 2024)
        b = A.parse_lines([HEAD, line(kg=2000, cents=300, year="25")], 2025)
        out = A.combine([("2024-10", a), ("2025-01", b)])
        self.assertEqual(out["provinces"]["23"], {"olive_t": 3.0, "olive_eur": 4.0, "pomace_t": 0.0})
        self.assertEqual(out["spain"]["olive_t"], 6.5)
        self.assertEqual(out["unassigned_t"], 0.5)
        self.assertEqual([m["olive_t"] for m in out["months"]], [4.5, 2.0])


if __name__ == "__main__":
    unittest.main()
