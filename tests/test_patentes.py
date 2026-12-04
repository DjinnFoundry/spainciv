"""pipeline/build/spain_patentes.py: patentes.json from made-up interims (rates per 100,000, Spain without the
non-residents, the linear domains, the year under way against the same months of the year before), the exact Poisson
lower bound against tabulated values, the trait's rule, check_doc on broken files, and the built file when present."""

import copy
import json
import unittest

from pipeline.build import spain_patentes as P
from pipeline.core.paths import ROOT
from pipeline.sources.es.provinces import COMMUNITIES, PROVINCES

BUILT = ROOT / "sites/es/data/patentes.json"
CODES = sorted(PROVINCES)


def months(total: int, n: int = 12) -> list:
    """`total` in January, the rest of the n months 0, null after them."""
    return [total] + [0] * (n - 1) + [None] * (12 - n)


def entry(per: dict, n: int = 12, non_resident: int = 5, provisional: bool = False) -> dict:
    provinces = {c: months(per.get(c, 1), n) for c in CODES}
    nr = months(non_resident, n)
    total = [None if v is None else sum(p[m] for p in provinces.values()) + nr[m] for m, v in enumerate(nr)]
    return {"edition": "x.xlsx", "provisional": provisional, "months": n, "provinces": provinces,
            "non_resident": nr, "total": total}


def oepm(madrid=(100, 200), partial=True) -> dict:
    """Two complete years (2024, 2025) and 2026 to October: every province 1 application of each kind a year but
    Madrid (28) and Valencia (46), which file more."""
    years = lambda k: {  # noqa: E731
        "2024": entry({"28": madrid[0], "46": 30}), "2025": entry({"28": madrid[1], "46": 40}),
        **({"2026": entry({"28": 50}, n=10, provisional=True)} if partial else {})}
    return {"updated": "2026-11-10", "kinds": {k: {"years": years(k)} for k in P.KINDS}}


def padron(people: int = 100_000, nation: int | None = None) -> dict:
    provinces = {c: {"pop": {"2024": people, "2025": people}} for c in CODES}
    total = nation or people * len(CODES)
    return {"provinces": provinces, "nation": {"2024": total, "2025": total}}


class ComputeTest(unittest.TestCase):
    def test_rates_spain_and_domains(self):
        d = P.compute(oepm(), padron())
        self.assertEqual(d["years"], [2024, 2025])
        self.assertEqual(d["default_year"], 2025)
        m = d["provinces"]["28"]
        self.assertEqual(m["patentes"], [100, 200])
        self.assertEqual(m["rate"], {"invenciones": [200.0, 400.0], "patentes": [100.0, 200.0],
                                     "modelos_utilidad": [100.0, 200.0]})
        # Spain: the 52 provinces only; the non-residents apart
        spain_2025 = 200 + 40 + 50
        self.assertEqual(d["spain"]["patentes"][1], spain_2025)
        self.assertEqual(d["spain"]["non_resident"]["patentes"], [5, 5])
        self.assertEqual(d["spain"]["rate"]["patentes"][1], round(spain_2025 / (100_000 * 52) * 100_000, 2))
        # communities: the sums of their provinces
        self.assertEqual(d["communities"]["10"]["patentes"], [1 + 1 + 30, 1 + 1 + 40])
        self.assertEqual(d["communities"]["10"]["residents"], [300_000, 300_000])
        # linear domains from 0, nice(p98) of the complete years pooled
        self.assertEqual(d["domain"]["patentes"][0], 0)
        self.assertEqual(d["domain"]["patentes"][1], P.nice(P.percentile(
            [v for p in d["provinces"].values() for v in p["rate"]["patentes"]], 98), True))

    def test_the_year_under_way_is_spain_only_against_the_same_months(self):
        d = P.compute(oepm(), padron())
        p = d["partial"]["2026"]
        self.assertEqual((p["to"], p["provisional"]), (10, True))
        self.assertEqual(p["patentes"], 50 + 51)
        self.assertEqual(p["previous"], {"year": 2025, "patentes": 200 + 40 + 50, "modelos_utilidad": 200 + 40 + 50})
        self.assertNotIn(2026, d["years"])
        self.assertNotIn("rate", p)

    def test_a_complete_year_without_padron_is_left_out(self):
        pad = padron()
        for c in CODES:
            del pad["provinces"][c]["pop"]["2025"]
        with self.assertRaisesRegex(ValueError, "trait needs 2"):
            P.compute(oepm(), pad)  # 2024 alone: too few for the trait, but the year was left out first

    def test_the_kinds_must_cover_the_same_years(self):
        o = oepm()
        del o["kinds"]["patentes"]["years"]["2024"]
        with self.assertRaisesRegex(ValueError, "different years"):
            P.compute(o, padron())


class GarwoodTest(unittest.TestCase):
    def test_tabulated_lower_bounds(self):
        # the exact 95 % interval's lower ends (chi-square tables: χ²(0.025; 2k) / 2)
        self.assertEqual(P.garwood_lower(0), 0)
        self.assertAlmostEqual(P.garwood_lower(1), 0.0253, places=4)
        self.assertAlmostEqual(P.garwood_lower(10), 4.7954, places=4)
        self.assertAlmostEqual(P.garwood_lower(100), 81.3639, places=3)


class TraitTest(unittest.TestCase):
    def test_above_spain_beyond_chance(self):
        d = P.compute(oepm(), padron())
        t = d["trait"]
        self.assertEqual(t["years"], [2024, 2025])
        # Madrid: 600 in 200,000 resident-years against Spain's ~5; Valencia's 70 extra spread over three provinces
        self.assertIn("13", t["above"])
        self.assertEqual(sorted(t["communities"]), sorted(COMMUNITIES))  # Ceuta and Melilla rated, no trait
        for code in P.CITY_STATES:
            self.assertEqual(t["communities"][code], {"count": 4, "residents": 200_000, "rate": 2.0, "city_state": True})
        self.assertTrue(all("above" in v and "lower" in v for c, v in t["communities"].items() if c not in P.CITY_STATES))
        self.assertEqual(t["science"], P.INVENTION_SCIENCE)
        c = t["communities"]["13"]
        self.assertEqual((c["count"], c["residents"]), (600, 200_000))
        self.assertAlmostEqual(c["lower"], round(P.garwood_lower(600) / 200_000 * 100_000, 2))

    def test_a_rate_above_spain_within_chance_does_not_count(self):
        d = P.compute(oepm(madrid=(2, 2)), padron())
        t = d["trait"]
        madrid = t["communities"]["13"]
        self.assertGreater(madrid["rate"], t["spain_rate"])
        self.assertLessEqual(madrid["lower"], t["spain_rate"])
        self.assertNotIn("13", t["above"])


class TextTest(unittest.TestCase):
    def test_the_small_note_counts_the_provinces_and_the_vintage_names_each_padron(self):
        d = P.compute(oepm(), padron())
        # every province but Madrid and Valencia files 1 + 1 a year; Valencia 30 and 40 patents (≤ 5: 50 in both
        # years), 31 and 41 of both kinds (≤ 10: 50)
        n = P.notes(d, "2026-11-10")["small"]
        self.assertTrue(n["es"].startswith("Entre 2024 y 2025, 50 de las 52 provincias pidieron cada año cinco "
                                           "solicitudes de patente o menos, y 50, diez o menos"), n["es"])
        self.assertTrue(n["en"].startswith("From 2024 to 2025, 50 of the 52 provinces"), n["en"])
        self.assertEqual(P.span(13, 16), {"es": "de 13 a 16", "en": "13 to 16"})
        self.assertEqual(P.padron_years([2024, 2025]),
                         {"es": "INE Padrón, 1 de enero de 2024 y 2025", "en": "INE Padrón, 1 January 2024 and 2025"})
        self.assertEqual(P.padron_years([2025])["es"], "INE Padrón, 1 de enero de 2025")


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.o = oepm()
        self.d = P.compute(self.o, padron())

    def fails(self, d):
        return [m for level, m in P.check_doc(d, self.o) if level == "FAIL"]

    def test_a_good_file_passes(self):
        self.assertEqual(self.fails(self.d), [])

    def test_broken_files_fail(self):
        cases = {
            "rate": lambda d: d["provinces"]["28"]["rate"]["patentes"].__setitem__(0, 1.0),
            "province": lambda d: d["provinces"].pop("28"),
            "spain": lambda d: d["spain"]["patentes"].__setitem__(0, 1),
            "community": lambda d: d["communities"]["10"]["patentes"].__setitem__(0, 0),
            "partial": lambda d: d["partial"]["2026"].__setitem__("patentes", 1),
            "domain": lambda d: d["domain"]["patentes"].__setitem__(0, 1),
            "trait": lambda d: d["trait"].__setitem__("above", ["01"]),
            "trait rate": lambda d: d["trait"]["communities"]["01"].__setitem__("rate", 99.0),
            "trait lower": lambda d: d["trait"]["communities"]["13"].__setitem__("lower", 1.0),
            "trait count": lambda d: d["trait"]["communities"]["02"].__setitem__("count", 1),
            "trait residents": lambda d: d["trait"]["communities"]["02"].__setitem__("residents", 1),
            "trait years": lambda d: d["trait"].__setitem__("years", [2025]),
            "trait science": lambda d: d["trait"].__setitem__("science", 15),
            "trait city-state": lambda d: d["trait"]["communities"].pop("18"),
        }
        for name, breaks in cases.items():
            with self.subTest(name):
                d = copy.deepcopy(self.d)
                breaks(d)
                self.assertTrue(self.fails(d), name)

    def test_an_erratum_is_noted(self):
        o = copy.deepcopy(self.o)
        o["kinds"]["modelos_utilidad"]["years"]["2025"]["errata"] = [{"month": 8, "published": 186, "used": 189}]
        notes = [m for level, m in P.check_doc(self.d, o) if level == "NOTE"]
        self.assertIn("patentes: OEPM erratum, modelos_utilidad 2025 month 8: TOTAL 186 published, 189 used (the sum "
                      "of its provinces)", notes)

    def test_a_left_out_year_warns(self):
        d = copy.deepcopy(self.d)
        o = copy.deepcopy(self.o)
        for k in P.KINDS:
            o["kinds"][k]["years"]["2023"] = copy.deepcopy(o["kinds"][k]["years"]["2024"])
        self.assertTrue(any(level == "WARN" for level, _ in P.check_doc(d, o)))


@unittest.skipUnless(BUILT.exists(), "patentes.json not built")
class BuiltTest(unittest.TestCase):
    def test_the_built_file_passes_and_gives_the_four_communities(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual(sorted(d["provinces"]), CODES)
        self.assertEqual(set(d["communities"]), set(COMMUNITIES))
        if d["trait"]["years"] == [2024, 2025]:
            self.assertEqual(d["trait"]["above"], ["10", "13", "14", "15"])
            self.assertEqual(d["trait"]["spain_rate"], 7.79)
        from pipeline.core.paths import DATA
        interim = DATA / "interim" / "es" / f"{P.SOURCE}.json"
        if interim.exists():
            o = json.loads(interim.read_text())["data"]
            self.assertEqual([m for level, m in P.check_doc(d, o, BUILT.stat().st_size) if level == "FAIL"], [])


if __name__ == "__main__":
    unittest.main()
