"""rci.json (pipeline/build/spain_rci.py, DECISIONS E429–E431) on hand-made municipalities and hexes: the pooled
shares, Spain's totals, the location quotient's «Qué destaca», the foral hexes, the guards, the leaders and check()."""

import json
import statistics
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_rci as R
from pipeline.core.lang import pick_all
from pipeline.sources.es.catastro import USES


def rec(r, c=0, i=0, almacen=0, oficinas=0, value=None):
    """A Catastro record: r residential, c commercial (+ oficinas), i industrial, almacen storage; 1 of no use."""
    uses = dict.fromkeys(USES, 0) | {"residencial": r, "comercial": c, "industrial": i, "almacen": almacen,
                                     "oficinas": oficinas}
    vals = {u: (None if n < 3 else (value or 1000) * n) for u, n in uses.items()}
    hidden = {u: (n if vals[u] is None else 0) for u, n in uses.items()}
    return {"uses": uses, "use_values": vals, "hidden_units": hidden, "units": sum(uses.values()) + 1}


# Four municipalities on four land hexes and one sea hex (owner -1):
#   A (28001, 100 residents): 80 R, 10 C, 10 I, all on hex 0
#   B (28002, 200 residents): 50 R, 50 C, 0 I, half on hex 0 and half on hex 1
#   C (31001, foral, 50 residents): on hex 2 alone, and a tenth of it on hex 3
#   D (28003, 50 residents, 400 of them below 1000 so not a leader): 10 R, 0 C, 90 I, on hex 3
CODES = ["28001", "28002", "31001", "28003"]
RECS = [rec(80, 10, 10), rec(50, 50, 0), None, rec(10, 0, 90)]
POPS = [100, 200, 50, 50]
WEIGHTS = [[(0, 100), (1, 100)], [(1, 100)], [(2, 45)], [(3, 50), (2, 5)], []]
OWNER = [0, 0, 1, 0, -1]
RESIDENTS = [1500, 2000, 50, 400]
NAMES = ["A", "B", "C", "D"]


def doc(recs=RECS, pops=POPS, weights=WEIGHTS):
    munis = {c: r for c, r in zip(CODES, recs) if r}
    return R.document(CODES, recs, pops, weights, OWNER, RESIDENTS, NAMES, munis, 2026, "Catastro 2026")


class PoolingTest(unittest.TestCase):
    def test_shares_are_the_pooled_units_over_the_three_classes(self):
        d = doc()
        # hex 0: A whole (80, 10, 10) + half of B (25, 25, 0) = (105, 35, 10) of 150
        self.assertEqual([d["share"][k][0] for k in "rci"], [0.7, 0.233, 0.067])
        # hex 1: half of B alone
        self.assertEqual([d["share"][k][1] for k in "rci"], [0.5, 0.5, 0.0])

    def test_spain_counts_a_split_municipality_once(self):
        d = doc()
        # A + B + D = (140, 60, 100) of 300, whatever hexes they are split over
        self.assertEqual(d["national"], {"r": 0.4667, "c": 0.2, "i": 0.3333})

    def test_a_foral_only_hex_is_null_and_a_mixed_hex_leaves_the_foral_part_out(self):
        d = doc()
        self.assertEqual([d["share"][k][2] for k in "rci"], [None, None, None])
        self.assertIsNone(d["top"][2])
        self.assertEqual([d["share"][k][3] for k in "rci"], [0.1, 0.0, 0.9])  # D alone
        self.assertEqual([d["share"][k][4] for k in "rci"], [None, None, None])  # the sea

    def test_the_guard_raises_when_a_municipality_is_lost(self):
        with self.assertRaisesRegex(RuntimeError, "a municipality lost"):
            doc(pops=[100, 200, 50, None])  # D without residents: its units reach no hex

    def test_the_guard_raises_on_a_null_land_hex_that_is_not_foral(self):
        recs = [RECS[0], RECS[1], None, rec(0)]  # D has no property of the three uses: hex 3 would be null
        with self.assertRaisesRegex(RuntimeError, "not all foral"):
            doc(recs)

    def test_the_others_and_the_values(self):
        recs = [rec(80, 10, 10, almacen=40), RECS[1], None, RECS[3]]
        d = doc(recs)
        self.assertEqual(d["others"], {"almacen": 40, "solar": 0, "publicos": 0, "otros": 3, "total": 343})
        # every value is 1000 € a property, except the classes with fewer than 3 in a municipality (hidden): none here
        self.assertEqual(d["value_share"]["hidden_units"], 0)
        self.assertAlmostEqual(d["value_share"]["r"], 140 / 300, places=4)

    def test_the_hidden_units_are_the_source_s_and_published_values_count(self):
        # a merger whose oficinas value one part publishes (2 000 €) and another hides (2 properties)
        merged = rec(80, 10, 10, oficinas=4)
        merged["use_values"]["oficinas"], merged["hidden_units"]["oficinas"] = 2000, 2
        d = doc([merged, RECS[1], None, RECS[3]])
        self.assertEqual(d["value_share"]["hidden_units"], 2)
        # value: R (80 + 50 + 10) × 1000, C (10 + 50) × 1000 + 2000, I (10 + 90) × 1000
        self.assertAlmostEqual(d["value_share"]["c"], 62 / 302, places=4)


class TopTest(unittest.TestCase):
    def test_the_location_quotient_picks_what_stands_out(self):
        nat = [0.87, 0.07, 0.06]
        plain = len(R.CLASSES)
        self.assertEqual(R.top_of([0.8, 0.05, 0.15], nat), 2)  # 2.5 × Spain's I; plain argmax would say R
        self.assertEqual(R.top_of([0.7, 0.2, 0.1], nat), 1)  # C 2.9 × beats I 1.7 ×
        self.assertEqual(R.top_of([0.98, 0.01, 0.01], nat), plain)  # R cannot double Spain's 87 %
        self.assertEqual(R.top_of([0.85, 0.05, 0.1], nat), plain)  # I 1.7 ×: more than Spain, not twice
        self.assertEqual(R.top_of([0.82, 0.06, 0.12], nat), 2)  # I exactly twice stands out
        self.assertIsNone(R.top_of([None, None, None], nat))

    def test_ties_go_to_r_then_c_then_i(self):
        self.assertEqual(R.top_of([0.0, 0.5, 0.5], [0.5, 0.25, 0.25]), 1)
        self.assertEqual(R.top_of([0.5, 0.5, 0.0], [0.25, 0.25, 0.5]), 0)

    def test_the_doc_s_top_follows_the_shares(self):
        d = doc()
        # hex 0: R 0.7 / 0.4667 = 1.5 and C 0.233 / 0.2 = 1.2, neither twice Spain's; hex 1: C 0.5 / 0.2 = 2.5
        self.assertEqual(d["top"][:2], [3, 1])
        self.assertEqual(d["top"][3], 2)  # I 0.9 / 0.3333
        self.assertEqual((d["plain"]["id"], d["stands_out"]), ("n", 2))
        self.assertIn("Ninguno destaca", str(d["plain"]["name"]))
        self.assertIn("cuando llega al doble de la de España", str(d["description"]))  # STANDS_OUT, said in words

    def test_the_view_names_the_registry_s_use_and_the_description_counts_each_category(self):
        d = doc()
        self.assertEqual([c["stands"] for c in pick_all(d, "es")["classes"]][1:],
                         ["Mucho uso comercial en el Catastro", "Mucho uso industrial en el Catastro"])
        # hexes 0..4: plain, C, foral, I, sea; hex 1 is on the islands
        d = R.document(CODES, RECS, POPS, WEIGHTS, OWNER, RESIDENTS, NAMES, {c: r for c, r in zip(CODES, RECS) if r},
                       2026, "Catastro 2026", [False, True, False, False, False])
        self.assertEqual(d["count"], {"r": 0, "c": 1, "i": 1, "n": 1, "c_islands": 1})
        self.assertIn("En el mapa, 1 hexágonos tienen mucho uso industrial, 1 no destacan en nada y 1 tienen mucho uso "
                      "comercial; 1 de estos últimos están en Baleares y Canarias.", str(d["description"]))
        self.assertEqual(doc()["count"]["c_islands"], 0)  # without the islands list


class MunicipalTest(unittest.TestCase):
    def test_each_county_s_own_shares_and_null_for_the_foral(self):
        d = doc()
        self.assertEqual([d["municipal"][k][0] for k in "rci"], [0.8, 0.1, 0.1])  # A on its own
        self.assertEqual([d["municipal"][k][2] for k in "rci"], [None, None, None])  # C, foral
        # hex 0 mixes A and half of B: its pooled figure is not A's own
        self.assertNotEqual([d["share"][k][0] for k in "rci"], [d["municipal"][k][0] for k in "rci"])

    def test_the_note_says_what_it_counts_first(self):
        note = pick_all(doc(), "es")["note"]
        self.assertTrue(note.startswith("Cuenta los inmuebles"), note)
        self.assertNotIn("No es", note)
        self.assertTrue(pick_all(doc(), "en")["note"].startswith("Counts the properties"))


class LeadersTest(unittest.TestCase):
    def test_leaders_need_the_floor_of_residents(self):
        d = doc()
        self.assertEqual([x["code"] for x in d["leaders"]["i"]], ["28001", "28002"])  # D's 90 % is below FLOOR
        self.assertEqual(d["leaders"]["c"][0], {"code": "28002", "name": "B", "share": 0.5, "residents": 2000})

    def test_the_small_towns_median(self):
        self.assertEqual(doc()["small_industry"], 0.9)  # D is the only one under SMALL residents

    def test_the_stated_small_towns_share_is_reached_by_half_of_them(self):
        # the 2026 median, 0.28994, would round to 29 % and only 49.99 % of the towns reach 0.29
        for shares in ([0.2, 0.28994, 0.3], [0.1, 0.29, 0.5, 0.6], [0.123, 0.456], [0.5]):
            stated = R.small_pct(statistics.median(shares))
            self.assertGreaterEqual(sum(s * 100 >= stated for s in shares) * 2, len(shares), shares)
        self.assertEqual(R.small_pct(0.28994), 28)
        self.assertEqual(R.small_pct(0.29), 29)
        self.assertIn("el 90 % o más", str(doc()["description"]))

    def test_classes_and_left_out_hold_the_thirteen_uses_once(self):
        held = [u for c in R.CLASSES for u in c["uses"]] + [u for us in R.LEFT_OUT.values() for u in us]
        self.assertEqual(sorted(held), sorted(USES))


class CheckTest(unittest.TestCase):
    def run_check(self, mutate=lambda d: None, country="es", sources=("catastro_municipios",)):
        d = pick_all(doc(), "es")
        mutate(d)
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "world.json").write_text(json.dumps({"country": {"id": country}, "owner": OWNER}))
            (web / "sources.json").write_text(json.dumps([{"id": s} for s in sources]))
            (web / R.FILE).write_text(json.dumps(d))
            return R.check(web)

    def test_passes(self):
        [(status, msg)] = self.run_check()
        self.assertEqual(status, "PASS", msg)

    def test_fails(self):
        def short(d):
            d["share"]["r"] = d["share"]["r"][:-1]

        def unsummed(d):
            d["share"]["r"][0] = 0.9

        def wrong_top(d):
            d["top"][0] = 2

        def other_threshold(d):
            d["stands_out"] = 1.5

        def miscount(d):
            d["count"]["i"] += 1

        def half_muni(d):
            d["municipal"]["r"][2] = 0.5

        def off_land(d):
            for k in "rci":
                d["share"][k][4] = 0.5 if k != "i" else 0.0
            d["top"][4] = R.top_of([0.5, 0.5, 0.0], [d["national"][k] for k in "rci"])

        cases = {"one per grid cell": short, "add up to 1": unsummed, "location quotient": wrong_top,
                 "off the land": off_land, "stands_out": other_threshold, "count does not tally": miscount,
                 "half null": half_muni}
        for what, mutate in cases.items():
            [(status, msg)] = self.run_check(mutate)
            self.assertEqual(status, "FAIL", what)
            self.assertIn(what, msg)
        [(status, msg)] = self.run_check(sources=())
        self.assertEqual(status, "FAIL")
        self.assertIn("sources.json", msg)
        with mock.patch.object(R, "GZIP_BUDGET", 10):
            [(status, msg)] = self.run_check()
        self.assertIn("gzipped", msg)

    def test_missing_on_spain_is_a_note_and_the_us_is_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "world.json").write_text(json.dumps({"country": {"id": "es"}, "owner": OWNER}))
            self.assertEqual(R.check(web)[0][0], "NOTE")
            (web / "world.json").write_text(json.dumps({"country": {"id": "us"}, "owner": OWNER}))
            (web / R.FILE).write_text("{}")
            self.assertEqual(R.check(web), [])


if __name__ == "__main__":
    unittest.main()
