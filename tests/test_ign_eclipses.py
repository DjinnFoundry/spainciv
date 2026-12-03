"""IGN's per-municipality eclipse table (pipeline/sources/es/ign_eclipses.py) on four rows of the 26 January 2028 page
in tests/fixtures/eclipses (© Observatorio Astronómico Nacional. Instituto Geográfico Nacional, 2025)."""

import unittest

from pipeline.core.paths import ROOT
from pipeline.sources.es import ign_eclipses as I

PAGE = (ROOT / "tests" / "fixtures" / "eclipses" / "ign_2028.html").read_text(encoding="utf-8")


def hms(h, m, s, offset):
    return h * 3600 + m * 60 + s - offset * 3600


class ParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = I.parse(PAGE, "2028-01-26")

    def test_keyed_by_ine_code_header_skipped(self):
        self.assertEqual(sorted(self.rows), ["01001", "07001", "07002", "38001"])
        self.assertEqual(self.rows["01001"]["name"], "Alegría-Dulantzi")
        self.assertEqual(self.rows["38001"]["province"], "Santa Cruz de Tenerife")

    def test_partial_with_the_sunset_before_the_end(self):
        r = self.rows["01001"]  # 16:36:46, -, 17:54:50, -, «Puesta de Sol a las 18:14:21»; CET in January
        self.assertEqual(r["c1"], hms(16, 36, 46, 1))
        self.assertIsNone(r["c2"])
        self.assertEqual(r["max"], hms(17, 54, 50, 1))
        self.assertIsNone(r["c3"])
        self.assertIsNone(r["c4"])
        self.assertEqual(r["set"], hms(18, 14, 21, 1))
        self.assertEqual((r["mag"], r["alt"]), (0.85, 3))

    def test_central_and_cut_by_the_sunset(self):
        r = self.rows["07001"]  # Alaró: the ring from 17:54:46 to 18:00:16, the Sun sets at 18:00:43
        self.assertEqual((r["c2"], r["c3"]), (hms(17, 54, 46, 1), hms(18, 0, 16, 1)))
        self.assertIsNone(r["c4"])
        self.assertEqual(r["set"], hms(18, 0, 43, 1))
        self.assertEqual(r["mag"], 0.91)  # in a central row, the Moon's diameter over the Sun's

    def test_sun_down_before_the_maximum(self):
        r = self.rows["07002"]  # Alaior: «Puesta de Sol» from the second contact on, «Sol por debajo del horizonte»
        self.assertEqual(r["c1"], hms(16, 42, 15, 1))
        self.assertEqual([r[k] for k in ("c2", "max", "c3", "c4")], [None] * 4)
        self.assertEqual(r["set"], hms(17, 54, 47, 1))
        self.assertIsNone(r["alt"])

    def test_the_canaries_an_hour_behind(self):
        r = self.rows["38001"]  # Adeje on WET (UTC) in January
        self.assertEqual((r["c1"], r["max"], r["c4"]), (hms(15, 18, 9, 0), hms(16, 49, 29, 0), hms(18, 7, 52, 0)))

    def test_summer_time_in_august(self):
        rows = I.parse(PAGE, "2027-08-02")
        self.assertEqual(rows["01001"]["c1"], hms(16, 36, 46, 2))
        self.assertEqual(rows["38001"]["c1"], hms(15, 18, 9, 1))

    def test_a_short_clock_and_unknown_cells(self):
        self.assertEqual(I.utc_seconds("21:3:00", 2), hms(21, 3, 0, 2))
        with self.assertRaisesRegex(ValueError, "unexpected cell"):
            I.parse(PAGE.replace("16:36:46", "nublado"), "2028-01-26")
        with self.assertRaisesRegex(ValueError, "no rows"):
            I.parse("<table></table>", "2028-01-26")


if __name__ == "__main__":
    unittest.main()
