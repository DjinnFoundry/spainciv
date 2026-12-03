"""Weighted survey ratios with households as clusters (sources/es/survey.py; DECISIONS A258): the sufficient statistics
against a direct per-household computation, strata, and the rest of a domain by subtraction."""

import math
import random
import unittest
from collections import defaultdict

from pipeline.sources.es import ecv_bienestar as ecv
from pipeline.sources.es import survey as sv


def direct(people) -> tuple[float, float]:
    """The ratio and its variance computed the long way, z_h = Σ w·(y − R) household by household."""
    total = sum(w for _, w, _ in people)
    r = sum(w * y for _, w, y in people) / total
    z: dict[str, float] = defaultdict(float)
    for h, w, y in people:
        z[h] += w * (y - r)
    m = len(z)
    return r, m / (m - 1) * sum(v * v for v in z.values()) / total ** 2


def fixture(seed: int, households: int = 40) -> list[tuple[str, float, int]]:
    rnd = random.Random(seed)
    return [(f"h{h}", rnd.uniform(500, 3000), rnd.random() < 0.3)
            for h in range(households) for _ in range(rnd.randint(1, 4))]


class SurveyTest(unittest.TestCase):
    def test_moments_give_the_direct_ratio_and_variance(self):
        people = fixture(1)
        r, v = sv.ratio(sv.moments(people))
        r0, v0 = direct(people)
        self.assertAlmostEqual(r, r0, places=12)
        self.assertAlmostEqual(v / v0, 1, places=9)

    def test_one_stratum_is_the_old_estimate(self):
        # The numbers of test_wellbeing's worked example: Σw = 10, p = 0.5, V = 0.0975.
        e = sv.estimate([("1", 2.0, 1), ("1", 1.0, 0), ("2", 3.0, 1), ("3", 4.0, 0)])
        self.assertEqual((e["share"], e["n"], e["households"]), (0.5, 4, 3))
        self.assertAlmostEqual(e["se"] ** 2, 0.0975, places=12)
        self.assertIs(ecv.estimate, sv.estimate)

    def test_strata_add_their_weighted_variances(self):
        a, b = fixture(2), fixture(3)
        est, se = sv.stratified([(4 / 7, sv.moments(a)), (3 / 7, sv.moments(b))])
        (ra, va), (rb, vb) = direct(a), direct(b)
        self.assertAlmostEqual(est, 4 / 7 * ra + 3 / 7 * rb, places=12)
        self.assertAlmostEqual(se ** 2 / ((4 / 7) ** 2 * va + (3 / 7) ** 2 * vb), 1, places=9)

    def test_the_rest_is_the_total_less_the_part(self):
        part, rest = fixture(4), [(f"r{h}", w, y) for h, w, y in fixture(5)]
        total = sv.moments(part + rest)
        got = sv.ratio(total - sv.moments(part))
        want = direct(rest)
        self.assertAlmostEqual(got[0], want[0], places=12)
        self.assertAlmostEqual(got[1] / want[1], 1, places=8)

    def test_a_vector_of_variables_is_each_variables_moments(self):
        rnd = random.Random(6)
        households = [(f"h{h}", [(rnd.uniform(500, 3000), [rnd.random() < 0.3, rnd.random() < 0.6, 0])
                                 for _ in range(rnd.randint(1, 3))]) for h in range(30)]
        vec = sv.MomentsVector(3)
        for _, people in households:
            vec.add([sum(w * y[k] for w, y in people) for k in range(3)], sum(w for w, _ in people), len(people))
        for k in range(3):
            want = sv.moments((h, w, y[k]) for h, people in households for w, y in people)
            self.assertEqual(vec[k][:2], want[:2])
            for a, b in zip(vec[k][2:], want[2:]):
                self.assertAlmostEqual(a, b, places=6)
        self.assertEqual(sv.cluster(2.0, 3.0, 2), sv.Moments(1, 2, 2.0, 3.0, 4.0, 6.0, 9.0))

    def test_one_household_is_no_estimate(self):
        with self.assertRaises(ValueError):
            sv.ratio(sv.cluster(1.0, 2.0, 2))

    def test_a_constant_has_no_variance(self):
        r, v = sv.ratio(sv.moments([("a", 1.0, 1), ("b", 2.0, 1)]))
        self.assertEqual((r, v), (1.0, 0.0))
        self.assertEqual(math.sqrt(v), 0.0)


if __name__ == "__main__":
    unittest.main()
