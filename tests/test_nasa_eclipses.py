"""The NASA eclipse pages (pipeline/sources/es/nasa_eclipses.py) on trimmed copies of the 2 August 2027 elements and
path pages in tests/fixtures/eclipses (Eclipse Predictions by Fred Espenak, NASA's GSFC)."""

import unittest

from pipeline.core.paths import ROOT
from pipeline.sources.es import nasa_eclipses as N

FIXTURES = ROOT / "tests" / "fixtures" / "eclipses"


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class ElementsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.el = N.parse_elements(page("SE2027Aug02Tbeselm.html"))

    def test_the_polynomials_as_printed(self):
        el = self.el
        self.assertEqual(el["kind"], "total")
        self.assertEqual(el["t0_tdt"], 10.0)
        self.assertEqual(el["x"], [-0.019645, 0.5447105, -0.0000444, -0.0000091])
        self.assertEqual(el["y"], [0.160063, -0.2111569, -0.0001217, 0.0000037])
        self.assertEqual(el["d"], [17.76247, -0.010181, -0.000004])
        self.assertEqual(el["l1"], [0.530596, 0.0000138, -0.0000128])
        self.assertEqual(el["l2"], [-0.015464, 0.0000137, -0.0000128])
        self.assertEqual(el["mu"], [328.42249, 15.002093])
        self.assertEqual((el["tan_f1"], el["tan_f2"]), (0.0046064, 0.0045834))

    def test_delta_t_window_and_greatest_eclipse(self):
        el = self.el
        self.assertEqual(el["dt_s"], 71.7)
        self.assertEqual(el["valid"], [7.0, 13.0])
        self.assertEqual((el["gamma"], el["magnitude"]), (0.1421, 1.079))
        ge = el["greatest"]
        self.assertAlmostEqual(ge["ut_s"], 10 * 3600 + 6 * 60 + 37.7, places=6)
        self.assertEqual((ge["lat"], ge["lon"]), (25.505, 33.18333))
        self.assertEqual((ge["duration_s"], ge["path_km"]), (382.6, 257.7))

    def test_the_credit_is_required(self):
        with self.assertRaisesRegex(ValueError, "credit"):
            N.parse_elements(page("SE2027Aug02Tbeselm.html").replace("Fred Espenak, NASA's GSFC", "someone"))


class PathTest(unittest.TestCase):
    def test_timed_rows_only(self):
        rows = N.parse_path(page("SE2027Aug02Tpath.html"))
        # The two «Limits» rows (the path's sunrise and sunset ends) are left out.
        self.assertEqual([r["ut_s"] // 60 for r in rows], [8 * 60 + 46, 8 * 60 + 48, 8 * 60 + 50, 11 * 60 + 48])
        r = rows[1]
        self.assertEqual(r["north"], [36.78, -5.32])
        self.assertEqual(r["south"], [34.655, -4.75])
        self.assertEqual(r["central"], [35.71833, -5.01])
        self.assertEqual(r["duration_s"], 293.8)

    def test_a_limit_off_the_earth(self):
        last = N.parse_path(page("SE2027Aug02Tpath.html"))[-1]
        self.assertIsNone(last["north"])
        self.assertEqual(last["south"], [-11.04, 83.53167])

    def test_entities_and_urls(self):
        self.assertEqual(N.plain("&Delta;T &#402;1 28&#176;"), "ΔT ƒ1 28°")
        self.assertEqual(N.elements_url("SE2027Aug02T"),
                         "https://eclipse.gsfc.nasa.gov/SEbeselm/SEbeselm2001/SE2027Aug02Tbeselm.html")
        self.assertEqual(N.path_url("SE2028Jan26A"), "https://eclipse.gsfc.nasa.gov/SEpath/SEpath2001/SE2028Jan26Apath.html")
        self.assertEqual(N.duration("06m22.6s"), 382.6)


if __name__ == "__main__":
    unittest.main()
