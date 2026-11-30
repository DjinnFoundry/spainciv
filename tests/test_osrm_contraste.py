"""The OSRM comparison sample (pipeline/sources/es/osrm_contraste.py): bands, the fixed choice of pairs and the median
ratio the coverage notes give."""

import unittest

from pipeline.sources.es import health_places as hp
from pipeline.sources.es import osrm_contraste as osrm


def row(lon, metres, seconds, olon=0.0):
    return [olon, 40.0, lon, 40.0, metres, seconds]


class SampleTest(unittest.TestCase):
    def test_bands(self):
        self.assertEqual([osrm.band(m) for m in (100, 5000, 14999, 29999, 30000, 200000)], [0, 1, 1, 2, 3, 4])

    def test_sample_takes_found_routes_per_band_and_the_examples(self):
        # 1° of longitude at 40° N is 85 km: routes of 1.2 × the line, never shorter than it
        rows = [row(0.001 * (n + 1), 1020 * (n + 1) // 10, 6 * (n + 1)) for n in range(40)]  # all under 5 km
        rows += [row(0.5, None, None), row(0.5, 10, 10)]  # no route; one that stopped short
        carmona = (-5.64, 37.47)
        rows += [[*carmona, -5.6, 37.47, 40000, 3000]]  # 40 km: another band, so only the example takes it
        got = osrm.sample(rows, {"41024": carmona, "99999": (9.0, 9.0)})
        picked = [r for r, _ in got]
        self.assertIn((rows[-1], True), got)  # Carmona's route, marked as an example
        self.assertEqual(sum(1 for r, ex in got if not ex), osrm.PER_BAND)  # all the others are under 5 km
        self.assertTrue(all(r[4] is not None and r[4] > 100 for r in picked))
        self.assertEqual(got, osrm.sample(list(reversed(rows)), {"41024": carmona}))  # the order does not decide

    def test_ratio_and_lookup(self):
        lines = [{"o": [0, 40], "d": [0.1, 40], "cc": [9000, 900], "s": 600},  # 1.5: not above LONG
                 {"o": [0, 40], "d": [0.2, 40], "cc": [12000, 1200], "s": 600},  # 2.0
                 {"o": [0, 40], "d": [0.3, 40], "cc": [12000, 1200]},  # OSRM found nothing
                 {"o": [0, 40], "d": [1.0, 40], "cc": [90000, 3600], "s": 3000},  # 1.2
                 {"o": [0, 40], "d": [2.0, 40], "cc": [90000, 9000], "s": 3000, "example": True}]  # left out
        self.assertEqual(osrm.ratio(lines), (1.5, 3, 1))
        self.assertEqual(osrm.ratio([]), (None, 0, 0))
        self.assertIs(osrm.lookup(lines)[hp.pair((0, 40), (0.1, 40))], lines[0])


if __name__ == "__main__":
    unittest.main()
