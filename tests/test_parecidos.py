"""Pairs of lenses by province (pipeline/build/spain_parecidos.py): the province figures, which lenses and pairs are
compared, the statistics on numbers worked out by hand, and the file's check."""

from __future__ import annotations

import copy
import json
import math
import random
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from pipeline.build import builders_for
from pipeline.build import spain_parecidos as P


class HandPairTest(unittest.TestCase):
    """x = [1, 2, 3, 4, 5], y = [2, 1, 4, 3, 5], z = [1, 1, 2, 2, 3].

    Deviations: dx = [-2, -1, 0, 1, 2], dy = [-1, -2, 1, 0, 2], dz = [-0.8, -0.8, 0.2, 0.2, 1.2].
    Σdx·dy = 2 + 2 + 0 + 0 + 4 = 8 and Σdx² = Σdy² = 10, so r_xy = 8 / 10 = 0.8.
    Σdx·dz = Σdy·dz = 5 and Σdz² = 2.8, so r_xz = r_yz = 5 / √28.
    Partial: (0.8 − 25/28) / (1 − 25/28) = (−0.092857…) / (0.107142…) = −13/15: a positive r that turns negative once
    z is held fixed.
    Intervals: atanh(0.8) = 1.0986 ± 1.959964/√2 → tanh(−0.2873), tanh(2.4845) = −0.2796, 0.9862; the partial at
    n − 4 = 1: atanh(−13/15) = −1.3170 ± 1.959964 → −0.9972, 0.5652.
    """

    X, Y, Z = [1, 2, 3, 4, 5], [2, 1, 4, 3, 5], [1, 1, 2, 2, 3]

    def test_partial_correlation(self):
        rz = 5 / math.sqrt(28)
        self.assertAlmostEqual(P.partial(0.8, rz, rz), -13 / 15, places=12)

    def test_fisher_intervals(self):
        lo, hi = P.interval(0.8, 5)
        self.assertAlmostEqual(lo, -0.2796, places=4)
        self.assertAlmostEqual(hi, 0.9862, places=4)
        plo, phi = P.interval(-13 / 15, 5, 1)
        self.assertAlmostEqual(plo, -0.9972, places=4)
        self.assertAlmostEqual(phi, 0.5652, places=4)

    def test_pair_stats(self):
        with unittest.mock.patch.object(P, "MIN_N", 5):
            s = P.pair_stats(self.X, self.Y, self.Z)
        self.assertEqual(s["n"], 5)
        self.assertAlmostEqual(s["r"], 0.8, places=12)
        self.assertAlmostEqual(s["pr"], -13 / 15, places=12)
        self.assertGreater(s["r"], 0)
        self.assertLess(s["pr"], 0)

    def test_pair_stats_needs_min_n_and_skips_missing(self):
        self.assertIsNone(P.pair_stats(self.X, self.Y, self.Z))  # 5 < MIN_N
        with unittest.mock.patch.object(P, "MIN_N", 4):
            s = P.pair_stats(self.X + [None], self.Y + [7], self.Z + [1])
        self.assertEqual(s["n"], 5)

    def test_residuals_correlate_as_the_partial(self):
        rx, ry = P.residuals(self.X, self.Z), P.residuals(self.Y, self.Z)
        from statistics import correlation
        self.assertAlmostEqual(correlation(rx, ry), -13 / 15, places=12)

    def test_critical_r(self):
        self.assertAlmostEqual(P.r_crit(50), math.tanh(1.959964 / math.sqrt(47)), places=12)
        self.assertAlmostEqual(P.r_crit(50), 0.278, places=3)


class ProvinceFigureTest(unittest.TestCase):
    """Two provinces on a toy grid. Cells 0-2 are province 0, cells 3-4 province 1, cell 5 is sea.

    residents   100   300     0 |  50   950 | None
    land km²      2     2     1 |   5     5 |    0
    """

    OWNER = [0, 0, 0, 1, 1, -1]
    PEOPLE = [100, 300, 0, 50, 950, None]
    LAND = [2.0, 2.0, 1.0, 5.0, 5.0, 0.0]

    def figs(self, values, basis):
        return P.province_figures(values, self.OWNER, self.PEOPLE, basis, 2)

    def test_residents(self):
        # province 0: (10·100 + 20·300) / 400 = 17.5 (cell 2 has no value but no residents either: coverage 100 %);
        # province 1: (4·50 + 8·950) / 1000 = 7.8. The sea cell's 99 counts for nothing.
        self.assertEqual(self.figs([10, 20, None, 4, 8, 99], "residents"), [17.5, 7.8])

    def test_residents_coverage_cut(self):
        # province 0: the cell with a value holds 100 of 400 residents (25 %) → no figure;
        # province 1: 950 of 1000 (95 %, exactly COVERAGE) → 8.
        self.assertEqual(self.figs([10, None, 5, None, 8, None], "residents"), [None, 8.0])

    def test_hexes(self):
        # province 0: 2 of 3 land hexes have a value (67 %) → no figure; province 1: (0.5 + 0.7) / 2 = 0.6.
        got = self.figs([0.2, 0.4, None, 0.5, 0.7, 9], "hexes")
        self.assertIsNone(got[0])
        self.assertAlmostEqual(got[1], 0.6)

    def test_per_100k(self):
        # province 0: (1 + 2 + 0) / 400 × 100,000 = 750; province 1: (0 + 3) / 1000 × 100,000 = 300.
        self.assertEqual(self.figs([1, 2, 0, 0, 3, 5], "per_100k"), [750.0, 300.0])

    def test_density(self):
        # province 0: 400 residents / 5 km² = 80; province 1: 1000 / 10 = 100.
        self.assertEqual(P.province_density(self.OWNER, self.PEOPLE, self.LAND, 2), [80.0, 100.0])

    def test_unknown_basis(self):
        with self.assertRaises(ValueError):
            self.figs([1, 1, 1, 1, 1, 1], "per_km2")


def lens(lid, **kw):
    return {"id": lid, "format": "float", **kw}


class EligibleTest(unittest.TestCase):
    N = 50
    KEEP = [True] * N

    def spread(self):
        return [float(i + 1) for i in range(self.N)]

    def test_compared(self):
        self.assertEqual(P.eligible(lens("income"), self.spread(), [str(i) for i in range(self.N)], self.KEEP), (None, {}))

    def test_category_control_declared_undeclared(self):
        figs, com = self.spread(), [str(i) for i in range(self.N)]
        self.assertEqual(P.eligible(lens("crops", categories=[]), figs, com, self.KEEP)[0], "category")
        self.assertEqual(P.eligible(lens("density"), figs, com, self.KEEP)[0], "control")
        self.assertEqual(P.eligible(lens("party"), figs, com, self.KEEP)[0], "declared")
        self.assertEqual(P.eligible(lens("a_new_lens"), figs, com, self.KEEP)[0], "undeclared")

    def test_minimum_n(self):
        figs = self.spread()[:39] + [None] * 11
        rule, values = P.eligible(lens("income"), figs, [str(i) for i in range(self.N)], self.KEEP)
        self.assertEqual((rule, values["n"], values["min"]), ("coverage", 39, 40))
        # Ceuta and Melilla do not count towards the 40.
        figs = self.spread()[:40] + [None] * 10
        keep = [True] * 38 + [False, False] + [True] * 10
        self.assertEqual(P.eligible(lens("income"), figs, [str(i) for i in range(self.N)], keep)[0], "coverage")

    def test_copied_from_community(self):
        # 25 communities of two provinces each, both with the community's figure.
        com = [str(i // 2) for i in range(self.N)]
        figs = [float(i // 2 + 1) for i in range(self.N)]
        self.assertEqual(P.eligible(lens("surgery_wait"), figs, com, self.KEEP)[0], "community")
        figs[1] += 1  # one province differs: the data are the province's
        self.assertIsNone(P.eligible(lens("surgery_wait"), figs, com, self.KEEP)[0])

    def test_one_province_communities_are_not_evidence(self):
        com = [str(i) for i in range(self.N)]  # every community has a single province
        self.assertIsNone(P.eligible(lens("income"), self.spread(), com, self.KEEP)[0])

    def test_ties(self):
        figs = [0.0] * 10 + self.spread()[10:]
        rule, values = P.eligible(lens("lynx"), figs, [str(i) for i in range(self.N)], self.KEEP)
        self.assertEqual((rule, values["n"]), ("ties", 10))
        figs = [0.0] * 9 + self.spread()[9:]
        self.assertIsNone(P.eligible(lens("lynx"), figs, [str(i) for i in range(self.N)], self.KEEP)[0])

    def test_every_rule_and_declared_lens_has_a_reason(self):
        self.assertEqual(set(P.RULES), {"category", "control", "community", "ties", "coverage", "undeclared"})
        for lid, reason in P.DECLARED.items():
            self.assertEqual(set(reason), {"es", "en"}, lid)
            self.assertNotIn(lid, P.LENSES)

    def test_log_rule(self):
        self.assertTrue(P.use_log([1, 5, 10]))
        self.assertFalse(P.use_log([1, 5, 9.9]))
        self.assertFalse(P.use_log([0, 5, 100]))
        self.assertFalse(P.use_log([-1, 5, 100]))


class TrivialTest(unittest.TestCase):
    def setUp(self):
        rng = random.Random(7)
        self.z = [rng.uniform(0, 3) for _ in range(45)]
        base = [rng.gauss(0, 1) for _ in range(45)]
        # Five lenses that all follow `base`, so every pair would be tested if it were not trivial.
        self.tx = {k: [b + rng.gauss(0, 0.1) for b in base] for k in "abcde"}

    def compared(self, groups):
        ids = list(self.tx)
        return {frozenset((ids[r[0]], ids[r[1]])) for r in P.pairs(ids, self.tx, self.z, groups)}

    def test_each_kind_excludes_its_pairs(self):
        everything = self.compared([])
        self.assertEqual(len(everything), 10)
        for kind in ("same_source", "derived", "same_thing", "same_numerator"):
            got = self.compared([(kind, ["a", "b", "c"], None)])
            self.assertEqual(everything - got, {frozenset("ab"), frozenset("ac"), frozenset("bc")}, kind)

    def test_shared_numerator_is_found_from_the_lens_table(self):
        table = {"a": ("residents", "wages"), "b": ("residents", "wages"), "c": ("residents", None),
                 "d": ("hexes", "rain"), "e": ("residents", None)}
        groups = P.trivial_groups(list(self.tx), table, declared=[])
        self.assertEqual([(k, g) for k, g, _ in groups], [("same_numerator", ["a", "b"])])
        self.assertNotIn(frozenset("ab"), self.compared(groups))

    def test_rows_are_sorted_by_absolute_r(self):
        ids = list(self.tx)
        self.tx["e"] = [-v for v in self.tx["e"]]
        rows = P.pairs(ids, self.tx, self.z, [])
        self.assertEqual([abs(r[3]) for r in rows], sorted((abs(r[3]) for r in rows), reverse=True))

    def test_declared_groups_name_known_lenses(self):
        for kind, group, reason in P.TRIVIAL:
            self.assertIn(kind, ("same_source", "derived", "same_thing"))
            self.assertTrue(set(group) <= set(P.LENSES), group)
            self.assertEqual(set(reason), {"es", "en"})


def fixture_doc() -> dict:
    """A parecidos document for 52 one-hex provinces: income and bachelors close, home following density."""
    rng = random.Random(3)
    fips = [f"{i:02d}" for i in range(1, 53)]
    people = [rng.randint(5_000, 2_000_000) for _ in fips]
    land = [rng.uniform(1_000, 20_000) for _ in fips]
    dens = [math.log10(p / a) for p, a in zip(people, land)]
    income = [12_000 + 3_000 * rng.gauss(0, 1) + 800 * d for d in dens]
    bachelors = [0.1 + (x - 12_000) / 40_000 + rng.gauss(0, 0.01) for x in income]
    home = [500 * 10 ** (0.5 * d + rng.gauss(0, 0.1)) for d in dens]
    developed = [0.002 * 10 ** (0.9 * d + rng.gauss(0, 0.1)) for d in dens]
    lenses = [lens("density", values=[0] * 52)] + [lens(k, values=v) for k, v in (
        ("income", income), ("bachelors", bachelors), ("home", home), ("developed", developed))]
    published = {lid: {} for lid in P.AGREEMENT}
    doc = P.document(lenses, fips, [str(i) for i in range(52)], list(range(52)), people, land, published)
    return json.loads(json.dumps(doc))  # as written: Texts become plain dicts


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.doc = fixture_doc()

    def ids(self):
        return [x["id"] for x in self.doc["lenses"]]

    def row(self, a, b):
        ids = self.ids()
        return next(r for r in self.doc["pairs"]["rows"] if {ids[r[0]], ids[r[1]]} == {a, b})

    def test_the_fixture_is_what_it_says(self):
        self.assertEqual(self.ids(), ["income", "bachelors", "home", "developed"])
        self.assertEqual(self.doc["left_out"][0]["rule"], "control")
        self.assertEqual(sorted(self.doc["excluded_provinces"]), ["51", "52"])
        for lid in ("home", "developed"):
            self.assertTrue(next(x for x in self.doc["lenses"] if x["id"] == lid)["log"])
        # None of the six pairs is trivial. home and developed both follow density only, so their partial falls.
        self.assertEqual(self.doc["tested"], 6)
        r = self.row("home", "developed")
        self.assertGreater(abs(r[3]) - abs(r[6]), 0.3)
        self.assertEqual(self.doc["r_crit"], round(P.r_crit(50), 3))

    def test_passes(self):
        self.assertEqual(P.problems(self.doc), [])
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "parecidos.json").write_text(json.dumps(self.doc))
            self.assertEqual([s for s, _ in P.check(tmp)], ["PASS"])

    def test_no_file_no_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(P.check(tmp), [])

    def test_fails_on_a_tampered_r(self):
        self.row("bachelors", "income")[3] += 0.01
        self.assertTrue(any("bachelors–income" in m or "income–bachelors" in m for m in P.problems(self.doc)))

    def test_fails_on_a_trivial_pair(self):
        self.doc["trivial"].append({"kind": "same_thing", "lenses": ["home", "developed"], "reason": "x"})
        self.assertTrue(any("trivial" in m for m in P.problems(self.doc)))

    def test_fails_on_density_in_pairs_and_small_n(self):
        doc = copy.deepcopy(self.doc)
        doc["lenses"][0]["id"] = "density"
        doc["pairs"]["rows"][0][2] = 12
        got = " ".join(P.problems(doc))
        self.assertIn("control", got)
        self.assertIn("< 40", got)

    def test_fails_on_poor_agreement(self):
        self.doc["agreement"] = [{"lens": "crime", "source": "balance_criminalidad", "median": 0.02, "max": 0.05,
                                  "worst": "44"}]
        self.assertTrue(any("agreement crime" in m for m in P.problems(self.doc)))

    def test_relative_errors(self):
        got = P.relative_errors({"01": 101.0, "02": 50.0, "03": 10.0}, {"01": 100.0, "02": 50.0, "03": 8.0, "04": 1.0})
        self.assertEqual(got, {"median": 0.01, "max": 0.25, "worst": "03"})


class RegistryTest(unittest.TestCase):
    def test_spain_only(self):
        self.assertIn("spain_parecidos", builders_for("es"))
        self.assertNotIn("spain_parecidos", builders_for("us"))

    def test_runs_after_the_files_it_reads(self):
        order = list(builders_for("es"))
        self.assertLess(order.index("spain"), order.index("spain_parecidos"))


if __name__ == "__main__":
    unittest.main()
