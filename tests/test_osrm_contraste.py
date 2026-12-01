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


class LongSampleTest(unittest.TestCase):
    def test_most_populous_of_each_peninsular_province_by_band(self):
        # one municipality per province along a parallel, 1° of longitude (85 km at 40° N) apart, plus a smaller one in
        # the first province and one in the Balearics, which never counts
        munis = [{"geoid": f"{p:02d}001", "centre": [-9.0 + k, 40.0]} for k, p in enumerate(range(1, 20))]
        munis += [{"geoid": "01002", "centre": [-8.5, 40.0]}, {"geoid": "07001", "centre": [-8.9, 40.0]}]
        pop = {m["geoid"]: 1000 for m in munis} | {"01002": 10, "07001": 10**6}
        got = osrm.long_sample(munis, pop)
        starts = {tuple(o) for o, _ in got} | {tuple(d) for _, d in got}
        self.assertNotIn((-8.5, 40.0), starts)  # the smaller town of province 01
        self.assertNotIn((-8.9, 40.0), starts)  # the Balearics
        self.assertEqual(len(got), osrm.LONG_PER_BAND * len(osrm.LONG_BANDS_KM))
        km = [round(osrm.flat_km(o, d)) for o, d in got]
        for b, (lo, hi) in enumerate(osrm.LONG_BANDS_KM):
            band = km[b * osrm.LONG_PER_BAND:(b + 1) * osrm.LONG_PER_BAND]
            self.assertTrue(all(lo <= x and (hi is None or x < hi) for x in band), (lo, hi, band))
        self.assertTrue(all(o[0] < d[0] for o, d in got))  # the province of lower code is the origin
        self.assertEqual(got, osrm.long_sample(list(reversed(munis)), pop))  # the order does not decide

    def test_long_pairs_add_the_quoted_examples_apart(self):
        munis = [{"geoid": f"{p:02d}001", "centre": [-9.0 + k, 40.0]} for k, p in enumerate(range(1, 20))]
        munis += [{"geoid": "28079", "centre": [-3.7, 40.42]}, {"geoid": "46250", "centre": [-0.38, 39.47]}]
        pop = {m["geoid"]: 1000 for m in munis} | {"28079": 1, "46250": 1}
        got = osrm.long_pairs(munis, pop)
        plain = [(o, d) for o, d, x in got if not x]
        self.assertEqual(plain, osrm.long_sample(munis, pop))
        self.assertEqual([(o, d, x) for o, d, x in got if x], [((-3.7, 40.42), (-0.38, 39.47), {"example": True})])
        self.assertEqual(osrm.long_pairs(munis[:19], pop)[-1][2], {})  # no example without its towns


if __name__ == "__main__":
    unittest.main()
