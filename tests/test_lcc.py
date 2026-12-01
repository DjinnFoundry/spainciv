"""Lambert Conic Conformal 2SP (pipeline/core/lcc.py): the worked example of IOGP Publication 373-7-2 (Guidance Note 7
part 2, September 2019, §3.1.1.1, NAD27 / Texas South Central, in US survey feet) and roundtrips over Spain in
EPSG:3034 (DECISIONS A91)."""

import math
import unittest

from pipeline.core.lcc import EPSG3034, LambertConformal2SP

US_FT = 1200 / 3937  # metres per US survey foot
DMS = lambda d, m=0, s=0.0: d + m / 60 + s / 3600

# Clarke 1866, a = 20925832.16 US survey feet as the note gives it (6378206.400 m), 1/f = 294.97870.
TEXAS = LambertConformal2SP(6378206.400 / US_FT, 1 / 294.97870, DMS(27, 50), -99.0, DMS(28, 23), DMS(30, 17),
                            2_000_000.0, 0.0)


class IogpExample(unittest.TestCase):
    def test_forward(self):
        e, n = TEXAS.forward(-96.0, DMS(28, 30))
        self.assertAlmostEqual(e, 2963503.91, delta=0.01)  # US survey feet
        self.assertAlmostEqual(n, 254759.80, delta=0.01)

    def test_inverse(self):
        lon, lat = TEXAS.inverse(2963503.91, 254759.80)
        # the note prints 28°30'00.000"N 96°00'00.000"W for the rounded easting and northing (0.01 ft ≈ 3e-8°)
        self.assertAlmostEqual(lat, 28.5, delta=1e-7)
        self.assertAlmostEqual(lon, -96.0, delta=1e-7)
        lon, lat = TEXAS.inverse(*TEXAS.forward(-96.0, 28.5))
        self.assertAlmostEqual(lat, 28.5, delta=1e-9)
        self.assertAlmostEqual(lon, -96.0, delta=1e-9)


class Spain(unittest.TestCase):
    def test_roundtrip_over_the_bounding_box(self):
        for lat in (35.0, 36.5, 38.0, 40.0, 42.0, 43.8):
            for lon in (-9.5, -7.0, -4.0, -1.0, 1.5, 4.4):
                lo, la = EPSG3034.inverse(*EPSG3034.forward(lon, lat))
                self.assertAlmostEqual(lo, lon, delta=1e-9)
                self.assertAlmostEqual(la, lat, delta=1e-9)

    def test_false_origin(self):
        x, y = EPSG3034.forward(10.0, 52.0)
        self.assertAlmostEqual(x, 4_000_000.0, delta=1e-6)
        self.assertAlmostEqual(y, 2_800_000.0, delta=1e-6)

    def test_scale_is_one_on_the_standard_parallels_and_short_between(self):
        self.assertAlmostEqual(EPSG3034.scale(35.0), 1.0, places=12)
        self.assertAlmostEqual(EPSG3034.scale(65.0), 1.0, places=12)
        for lat in (36.0, 40.0, 43.0):
            self.assertLess(EPSG3034.scale(lat), 1.0)

    def test_scale_matches_a_short_step(self):
        # 1 km east at 40°N: the projected step over the ellipsoid's parallel arc is the scale factor
        a, f, lat = 6378137.0, 1 / 298.257222101, 40.0
        e2 = 2 * f - f * f
        nu = a / math.sqrt(1 - e2 * math.sin(math.radians(lat)) ** 2)
        dlon = math.degrees(1000 / (nu * math.cos(math.radians(lat))))
        (x0, y0), (x1, y1) = EPSG3034.forward(-3.0, lat), EPSG3034.forward(-3.0 + dlon, lat)
        self.assertAlmostEqual(math.hypot(x1 - x0, y1 - y0) / 1000, EPSG3034.scale(lat), places=5)


if __name__ == "__main__":
    unittest.main()
