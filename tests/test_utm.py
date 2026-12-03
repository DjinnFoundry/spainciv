"""UTM (ETRS89) to lon/lat and back (pipeline/core/utm.py), against pairs that publishers give for the same point."""

import math
import unittest

from pipeline.core.utm import lonlat_to_utm, utm_to_lonlat


def metres(a, b):
    """Distance in metres between two nearby (lon, lat) points."""
    lat = math.radians((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * 111320 * math.cos(lat), (a[1] - b[1]) * 110574)


class UtmTest(unittest.TestCase):
    PAIRS = [
        # IDENA, INFRAE_Lin_AforoTrafico_DT feature 8000077 (A-12, Mañeru), first vertex: the layer's shapefile
        # (EPSG:25830) and its WFS in EPSG:4326, near the central meridian (3° W).
        ((595245.7417, 4724437.4638), (-1.8377329, 42.66651288)),
        # Ministerio de Transportes, station L-200-0 (A-2 pk 517.85, Lleida): the 2024 station shapefile and the
        # 2022 viewer's lon/lat, 4.3° east of the central meridian.
        ((854367.5618505246, 4623728.484716077), (1.25759378, 41.68644531)),
    ]

    def test_official_pairs_within_a_metre(self):
        for (e, n), want in self.PAIRS:
            got = utm_to_lonlat(e, n, 30)
            self.assertLess(metres(got, want), 0.05, (e, n, got, want))

    def test_central_meridian_and_zone(self):
        lon, lat = utm_to_lonlat(500000, 0, 30)
        self.assertAlmostEqual(lon, -3.0, places=9)
        self.assertAlmostEqual(lat, 0.0, places=9)
        self.assertAlmostEqual(utm_to_lonlat(500000, 4428236.0, 31)[0], 3.0, places=9)

    def test_forward_official_pairs_within_a_centimetre(self):
        for (e, n), (lon, lat) in self.PAIRS:
            got = lonlat_to_utm(lon, lat, 30)
            self.assertLess(math.hypot(got[0] - e, got[1] - n), 0.05, (lon, lat, got, (e, n)))

    def test_forward_central_meridian(self):
        e, n = lonlat_to_utm(-3.0, 0.0, 30)
        self.assertAlmostEqual(e, 500000, places=6)
        self.assertAlmostEqual(n, 0, places=6)

    def test_round_trip_under_a_millimetre(self):
        # Spain's zones and the Canaries', a point in a neighbouring zone's grid (Galicia written in zone 30).
        for lon, lat, zone in [(-8.5, 42.9, 29), (-3.7, 40.4, 30), (2.2, 41.4, 31), (-15.4, 28.1, 28), (-17.9, 27.7, 27),
                               (-8.5, 42.9, 30), (4.3, 39.9, 31)]:
            e, n = lonlat_to_utm(lon, lat, zone)
            back = utm_to_lonlat(e, n, zone)
            self.assertLess(metres(back, (lon, lat)), 0.001, (lon, lat, zone, back))


if __name__ == "__main__":
    unittest.main()
