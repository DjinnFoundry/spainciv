"""clima_futuro.json and its 12 scenario-horizon files (pipeline/build/spain_clima_futuro.py): hex means shared with
clima.json, the change (absolute, and relative for rain), the hatch rule, the 11-model range, province and Spain
means, the integer and bitset encoding, the colour domains and check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_clima as C
from pipeline.build import spain_clima_futuro as F
from pipeline.sources.es.adaptecca_cmip6 import CONTROL, MAP_VARS, PERIODS, SCENARIOS, TIME_FILTERS, VARS
from tests.test_clima import GRID, Flat, centre

NT = len(TIME_FILTERS)
COMBOS = [(s, p) for s in SCENARIOS for p in PERIODS]
MODELS = ["A", "B"]


def source() -> dict:
    """Three grid points: two in hex 20 (province 09), one in hex 21 (province 28). Temperature-like variables are
    10, 12 and 20 in 1971-2000 and 1 + combo / 10 warmer in each future; rain is 2, 4 and 1 mm/day, 10 % more on the
    first two points and 50 % more on the third. Model A warms 1 and model B 3 in the year."""
    (x0, y0), (x1, y1) = centre(20), centre(21)
    base = {"pr": [2.0, 4.0, 1.0]}
    ref = {v: [[base.get(v, [10.0, 12.0, 20.0])[k]] * NT for k in range(3)] for v in VARS}

    def future(ci):
        out = {}
        for v in VARS:
            if v == "pr":
                out[v] = [[2.2] * NT, [4.4] * NT, [1.5] * NT]
            else:
                out[v] = [[r[0] + 1 + ci / 10] * NT for r in ref[v]]
        return out

    fut = {s: {p: future(COMBOS.index((s, p))) for p in PERIODS} for s in SCENARIOS}
    hatch = {s: {p: {v: ["1" * NT, "0" * NT, "0" * NT] for v in MAP_VARS} for p in PERIODS} for s in SCENARIOS}
    members = {v: {m: {"ref": [r[-1] for r in ref[v]],
                       **{s: {p: [r[-1] * (1 + d / 10) if v == "pr" else r[-1] + d for r in ref[v]] for p in PERIODS}
                          for s in SCENARIOS}}
                   for m, d in (("A", 1), ("B", 3))} for v in MAP_VARS}
    ci = COMBOS.index(("ssp245", "medium_future"))
    control = {f"{CONTROL[v]}_{tf}": [10.0 if v == "pr" else 1 + ci / 10] * 3 for v in VARS for tf in ("Jul", "year")}
    spain = {"lon": [x0 - 3, x0 + 3, x1], "lat": [y0, y0, y1], "spacing_km": 5.56, "ref": ref, "fut": fut,
             "hatch": hatch, "members": members, "control": control}
    return {"regions": {"spain": spain}, "members": {v: MODELS for v in MAP_VARS}, "reference": "1971-2000"}


class ComputeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner = [-1] * GRID.size
        cls.owner[20], cls.owner[21] = 0, 1
        cls.province_of = [None if o < 0 else ["09", "28"][o] for o in cls.owner]
        cls.r = F.compute(source(), Flat(), GRID, cls.owner, cls.province_of)

    def test_hexes_come_from_the_shared_clima_rule(self):
        regions = source()["regions"]
        self.assertEqual(self.r["cells"], C.hex_members(regions, Flat(), GRID, self.owner)[0])
        self.assertEqual(self.r["cells"], [20, 21])
        self.assertEqual(self.r["ref"]["temp"][0], [11.0] * NT)  # mean of 10 and 12

    def test_absolute_and_relative_change(self):
        ci = COMBOS.index(("ssp585", "far_future"))
        ch = self.r["change"]["ssp585_far_future"]
        self.assertAlmostEqual(ch["temp"][0][6], 1 + ci / 10)
        self.assertAlmostEqual(ch["prec"][0][6], 10.0)  # (2.2 + 4.4) / 2 against (2 + 4) / 2
        self.assertAlmostEqual(ch["prec"][1][NT - 1], 50.0)

    def test_a_nearly_dry_reference_has_no_rain_percentage(self):
        self.assertIsNone(F.change(0.0947, 0.0183, "rel"))  # +417 %: 0.6 to 2.9 mm in an August (a real hex)
        self.assertIsNone(F.change(0.3, F.DRY_MM_DAY - 0.01, "rel"))
        self.assertAlmostEqual(F.change(0.15, F.DRY_MM_DAY, "rel"), 50.0)
        self.assertAlmostEqual(F.change(0.04, 0.004, "abs"), 0.036)  # temperatures and days are not touched

    def test_spain_takes_the_ratio_of_the_hex_means_for_rain(self):
        sp = self.r["spain"]["ssp245_medium_future"]
        self.assertAlmostEqual(sp["prec"]["change"][0], 20.0)  # (3.3 + 1.5) / 2 against (3 + 1) / 2, not (10 + 50) / 2
        self.assertEqual(len(sp["temp"]["change"]), NT)
        self.assertAlmostEqual(sp["temp"]["min"], 1.0)
        self.assertAlmostEqual(sp["temp"]["max"], 3.0)
        prov = self.r["provinces"]["28"]["ssp245_medium_future"]["prec"]
        self.assertAlmostEqual(prov["change"], 50.0)
        self.assertAlmostEqual(prov["min"], 10.0)
        self.assertAlmostEqual(prov["max"], 30.0)

    def test_hatch_needs_half_of_the_points(self):
        h = self.r["hatch"]["ssp126_near_future"]["temp"]
        self.assertEqual(h[0], [True] * NT)  # one point of two
        self.assertEqual(h[1], [False] * NT)
        regions = {"x": {"h": ["1", "0", "0", "."]}}
        self.assertEqual(F.hatched(regions, [[("x", 0), ("x", 1), ("x", 2)]], lambda r: [[c] for c in r["h"]]),
                         [[False]])
        self.assertEqual(F.hatched(regions, [[("x", 0), ("x", 3)]], lambda r: [[c] for c in r["h"]]), [[True]])

    def test_the_range_is_over_the_models(self):
        self.assertEqual(self.r["range"]["ssp370_far_future"]["temp"][0], (1.0, 3.0))

    def test_control_compares_with_the_viewer(self):
        c = self.r["control"]
        self.assertEqual(c["tmean_anom_Jul"]["max_diff"], 0.0)
        self.assertEqual(c["pr_relanom_year"]["unit"], "pp")
        self.assertAlmostEqual(c["pr_relanom_year"]["max_diff"], 40.0)  # 50 % against the viewer's 10 %


class EncodingTest(unittest.TestCase):
    def test_bitset_round_trip(self):
        flags = [k % 3 == 0 for k in range(21)]
        self.assertEqual(F.unbitset(F.bitset(flags), 21), flags)
        self.assertEqual(F.bitset([True, False, False, False, False, False, False, False, True]), "AQE=")
        with self.assertRaises(ValueError):
            F.unbitset(F.bitset(flags), 30)

    def test_integers(self):
        self.assertEqual(F.encode(2.649, 10), 26)
        self.assertEqual(F.encode(-12.5, 1), -12)  # round half to even
        self.assertIsNone(F.encode(None, 10))
        self.assertIsNone(F.change(1.0, 0.0, "rel"))

    def test_domains(self):
        """The 0.2nd-99.8th percentile: one value in a thousand at each end falls beyond the scale."""
        def pooled(lo, hi):
            return [lo] + [lo + (hi - lo) * k / 997 for k in range(998)] + [hi * 3]
        self.assertEqual(F.domain("prec", pooled(-30.2, 12.0)), [-31, 31])  # symmetric around 0
        self.assertEqual(F.domain("frost", pooled(-40.3, 0.5)), [-41, 0])  # up to 0
        self.assertEqual(F.domain("tropical", pooled(0.0, 17.2)), [0, 18])  # from 0
        self.assertEqual(F.domain("temp", pooled(0.4, 5.3)), [0, 6])
        self.assertEqual(F.domain("temp", pooled(-0.4, 5.3)), [-1, 6])


def good_files(n=3, owner_land=3) -> dict:
    """The files on a map of `owner_land` land hexes, a row each (A467): `n` with a model value, the rest null (no
    model point within one spacing)."""
    gap = [None] * (owner_land - n)
    tf = [[10] * n + gap] * NT
    doc = {"version": 1, "ref": {v: tf for v in F.VARS},
           "domains": {"temp": [0, 6], "prec": [-30, 30], "frost": [-40, 0], "tropical": [0, 20]},
           "spain": {c: {} for c in F.COMBOS}, "provinces": {f"{k:02d}": {} for k in range(1, 53)},
           "control": {"tmean_anom_Jul": {"max_diff": 0.01, "hexes": n, "unit": "°C"},
                       "pr_relanom_Jul": {"max_diff": 0.4, "hexes": n, "unit": "pp"}}}
    combo = {"change": {v: tf for v in F.VARS},
             "range": {v: {"min": [1] * n + gap, "max": [2] * n + gap} for v in F.MAP_VARS},
             "hatch": {v: [F.bitset([False] * owner_land)] * NT for v in F.MAP_VARS}}
    world = {"country": {"id": "es"}, "owner": [-1] + [0] * owner_land}
    return {"doc": doc, "combo": combo, "world": world}


class CheckTest(unittest.TestCase):
    def run_check(self, files, drop=None):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "world.json").write_text(json.dumps(files["world"]))
            (p / f"{F.FILE}.json").write_text(json.dumps(files["doc"]))
            for c in F.COMBOS:
                if c != drop:
                    (p / f"{F.FILE}_{c}.json").write_text(json.dumps(files["combo"]))
            return F.check(p)

    def levels(self, lines):
        return [lvl for lvl, _ in lines]

    def test_good_files_pass(self):
        lines = self.run_check(good_files())
        self.assertEqual(self.levels(lines), ["PASS"], lines)

    def test_a_missing_combo_fails(self):
        lines = self.run_check(good_files(), drop="ssp370_near_future")
        self.assertIn("FAIL", self.levels(lines))
        self.assertIn("ssp370_near_future", lines[0][1])

    def test_wrong_lengths_and_values_fail(self):
        f = good_files()
        f["combo"]["change"]["temp"] = [[10] * 2] * NT
        self.assertIn("change.temp", self.run_check(f)[0][1])
        f = good_files()
        f["combo"]["change"]["temp"] = [[500] * 3] * NT  # 50 °C: a unit slip
        self.assertIn("outside", self.run_check(f)[0][1])
        f = good_files()
        f["combo"]["hatch"]["prec"] = [F.bitset([False] * 9)] * NT
        self.assertIn("hatch.prec", self.run_check(f)[0][1])
        f = good_files()
        f["doc"]["domains"]["prec"] = [-20, 30]
        self.assertIn("domains.prec", self.run_check(f)[0][1])

    def test_control_mismatch_fails_for_temperature_and_warns_for_rain(self):
        f = good_files()
        f["doc"]["control"]["tmean_anom_Jul"]["max_diff"] = 0.2
        self.assertIn("FAIL", self.levels(self.run_check(f)))
        f = good_files()
        f["doc"]["control"]["pr_relanom_Jul"]["max_diff"] = 2.5
        self.assertEqual(self.levels(self.run_check(f)), ["WARN", "PASS"])

    def test_hexes_without_a_value_warn_beyond_one_percent(self):
        self.assertEqual(self.levels(self.run_check(good_files(owner_land=200))), ["WARN", "PASS"])

    def test_spain_only(self):
        self.assertEqual(F.COUNTRIES, ("es",))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "world.json").write_text(json.dumps({"country": {"id": "us"}}))
            self.assertEqual(F.check(d), [])


class BuiltFilesTest(unittest.TestCase):
    def test_built_files_when_present(self):
        from pipeline.countries import COUNTRIES
        web = COUNTRIES["es"].web_data_dir
        if not (web / f"{F.FILE}.json").exists():
            self.skipTest("clima_futuro.json not built")
        doc = json.loads((web / f"{F.FILE}.json").read_text())
        self.assertEqual(doc["models"], 11)
        self.assertEqual(len(doc["provinces"]), 52)
        self.assertEqual(doc["vars"], F.PUBLISHED_VARS)  # no untranslated unit: the page has its own
        self.assertTrue(doc["vintage"].startswith("Escenarios-PNACC 2024 · visor AdapteCCa "), doc["vintage"])
        en = json.loads((web / f"{F.FILE}.en.json").read_text())
        self.assertNotIn("vars", en)
        self.assertNotIn("vintage", en)
        for c in F.COMBOS:
            p = web / f"{F.FILE}_{c}.json"
            self.assertLess(p.stat().st_size, F.SIZE_LIMIT, p.name)
            self.assertEqual(json.loads((web / f"{F.FILE}_{c}.en.json").read_text()), {})
        sp = doc["spain"]
        # More warming with more emissions and later, in Spain's annual mean.
        far = [sp[f"{s}_far_future"]["temp"]["change"][-1] for s in SCENARIOS]
        self.assertEqual(far, sorted(far))
        self.assertLess(sp["ssp245_near_future"]["temp"]["change"][-1], sp["ssp245_far_future"]["temp"]["change"][-1])
        self.assertEqual([lvl for lvl, _ in F.check(web)][-1], "PASS")


if __name__ == "__main__":
    unittest.main()
