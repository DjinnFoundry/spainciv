"""huelgas.json (pipeline/build/spain_huelgas.py) on made-up interims: the rates, the partial year, a provisional
December edition, the residual rule for a blank province and the Ministry's annual figure, the domain from complete
years only, the Ministry's ratio, and check() on broken files; and, when it has been built, Spain's file."""

import copy
import json
import unittest

from pipeline.build import spain_huelgas as B
from pipeline.core.paths import ROOT
from pipeline.sources.es.provinces import PROVINCES

CODES = sorted(PROVINCES)
BUILT = ROOT / "sites/es/data/huelgas.json"


def months(y0, y1, last=12):
    return [f"{y}-{m:02d}" for y in range(y0, y1 + 1) for m in range(1, 13) if y < y1 or m <= last]


def employees(y0=2019, y1=2021, last=12):
    ms = months(y0, y1, last)
    emp = {c: [10_000 * (int(c) + k % 3) for k in range(len(ms))] for c in CODES}
    emp["ES"] = [sum(emp[c][k] for c in CODES) for k in range(len(ms))]
    return {"months": ms, "employees": emp}


def edition(year, to=12, days=lambda c, y: int(c) * (y - 2000), blank=(), ratio=None, annual=None,
            updated=None, provisional=None, previous=None):
    provs = {c: days(c, year) for c in CODES}
    out = {"file": f"hue_SS_{to:02d}_{year % 100}.xls", "to": f"{year}-{to:02d}",
           "updated": updated or f"{year + 1}-03-01", "provisional": provisional,
           "total": sum(provs.values()), "provinces": {c: v for c, v in provs.items() if c not in blank},
           "blank": sorted(blank)}
    if ratio is not None:
        out["ratio"] = ratio
    if annual is not None:
        out["annual"] = annual
    if previous is not None:
        out["previous"] = previous
    return out


def strikes(*eds):
    return {"editions": {e["to"][:4]: e for e in eds}}


def mean(emp, code, year, to=12):
    ms = emp["months"]
    return sum(emp["employees"][code][ms.index(f"{year}-{m:02d}")] for m in range(1, to + 1)) / to


class ComputeTest(unittest.TestCase):
    def test_rates_are_days_over_the_mean_employees(self):
        emp = employees()
        got = B.compute(strikes(edition(2019), edition(2020), edition(2021)), emp)
        self.assertEqual(got["years"], [2019, 2020, 2021])
        self.assertEqual(got["partial"], {})
        self.assertEqual(got["provisional"], {})
        self.assertEqual(got["default_year"], 2021)
        want = 28 * 19 / mean(emp, "28", 2019) * 1000
        self.assertEqual(got["provinces"]["28"]["rate"][0], round(want, 2))
        self.assertEqual(got["provinces"]["28"]["employees"][0], round(mean(emp, "28", 2019)))
        self.assertEqual(got["spain"]["days"][1], sum(int(c) * 20 for c in CODES))
        self.assertEqual(got["derived"], [])
        self.assertEqual(got["scale"], "log")

    def test_a_partial_last_year_uses_its_months_and_stays_out_of_the_domain(self):
        emp = employees(y1=2021, last=4)
        huge = lambda c, y: 10 ** 9 if y == 2021 else int(c) * 5  # noqa: E731
        got = B.compute(strikes(edition(2019, days=huge), edition(2020, days=huge), edition(2021, to=4, days=huge)), emp)
        self.assertEqual(got["partial"], {"2021": {"from": "2021-01", "to": "2021-04", "updated": "2022-03-01"}})
        self.assertEqual(got["default_year"], 2020)
        self.assertEqual(got["provinces"]["04"]["employees"][2], round(mean(emp, "04", 2021, 4)))
        rates = [got["provinces"][c]["rate"][k] for c in CODES for k in (0, 1)]
        self.assertLess(got["domain"][1], 10 * max(rates))  # the partial year's huge values are not in it
        self.assertEqual(got["domain"][0], B.floor1(B.percentile(rates, B.DOMAIN_LOW_PERCENTILE)))
        self.assertLess(got["domain"][0], got["domain"][1])

    def test_the_floor_has_one_significant_digit(self):
        self.assertEqual([B.floor1(v) for v in (3.32, 0.47, 18.9, 7.0)], [3, 0.4, 10, 7])

    def test_a_december_edition_before_the_final_data_is_provisional(self):
        # the source says so (the index's «Avance» or the note's «Datos provisionales»); without a word from the source,
        # an update before March of the next year
        for kw in ({"provisional": True}, {"provisional": True, "updated": "2021-04-09"}, {"updated": "2021-02-05"}):
            with self.subTest(kw):
                got = B.compute(strikes(edition(2019), edition(2020, **kw)), employees(y1=2020))
                self.assertEqual(list(got["provisional"]), ["2020"])
                self.assertEqual(got["partial"], {})
                self.assertEqual(got["default_year"], 2020)
                self.assertIn("2020", B.notes(got)["provisional"]["es"])
        for kw in ({"updated": "2021-03-03"}, {"provisional": False, "updated": "2021-02-05"}):
            with self.subTest(kw):  # a late update, or an early final release the index already calls final
                got = B.compute(strikes(edition(2019), edition(2020, **kw)), employees(y1=2020))
                self.assertEqual(got["provisional"], {})
                self.assertNotIn("provisional", B.notes(got))

    def test_a_partial_year_carries_the_same_months_of_the_year_before(self):
        emp = employees(last=4)
        e = edition(2021, to=4, previous={"total": sum(int(c) * 21 for c in CODES), "days": 1234})
        got = B.compute(strikes(edition(2019), edition(2020), e), emp)
        prev = got["partial"]["2021"]["previous"]
        want = mean(emp, "ES", 2020, 4)
        self.assertEqual(prev, {"year": 2020, "days": 1234, "employees": round(want), "rate": round(1234 / want * 1000, 2)})
        self.assertEqual(B.check_doc(got, strikes(edition(2019), edition(2020), e))[-1][0], "PASS")
        bad = copy.deepcopy(got)
        bad["partial"]["2021"]["previous"]["rate"] = 1.0
        self.assertTrue(any("same period" in m for k, m in B.check_doc(bad, strikes(edition(2019), edition(2020), e))))
        far = edition(2021, to=4, previous={"total": 10, "days": 1234})
        with self.assertRaisesRegex(ValueError, "table by community gives 10 days"):
            B.compute(strikes(edition(2019), edition(2020), far), emp)

    def test_a_partial_year_that_is_not_the_last_fails(self):
        with self.assertRaisesRegex(ValueError, "only the last"):
            B.compute(strikes(edition(2019, to=6), edition(2020)), employees())

    def test_years_must_be_contiguous(self):
        with self.assertRaisesRegex(ValueError, "not contiguous"):
            B.compute(strikes(edition(2019), edition(2021)), employees())

    def test_one_blank_province_takes_the_residual(self):
        got = B.compute(strikes(edition(2019), edition(2020, blank=("26",))), employees())
        self.assertEqual(got["derived"], [{"province": "26", "year": 2020, "days": 26 * 20}])
        self.assertEqual(got["provinces"]["26"]["days"][1], 26 * 20)

    def test_the_residual_against_the_ministrys_annual_figure(self):
        near = edition(2020, blank=("26",), annual={"26": 26 * 20 - 1})  # La Rioja 2020: 86 against 85
        got = B.compute(strikes(edition(2019), near), employees())
        self.assertEqual(got["derived"], [{"province": "26", "year": 2020, "days": 520, "annual": 519}])
        n = B.notes(got)
        self.assertIn("519", n["derived"]["es"])
        self.assertIn("519", n["derived"]["en"])
        with self.assertRaisesRegex(ValueError, "annual table gives 500"):
            B.compute(strikes(edition(2019), edition(2020, blank=("26",), annual={"26": 500})), employees())

    def test_two_blank_provinces_fail(self):
        with self.assertRaisesRegex(ValueError, "2 blank provinces"):
            B.compute(strikes(edition(2019), edition(2020, blank=("26", "28"))), employees())

    def test_the_ministrys_ratio_must_match(self):
        emp = employees(last=10)
        ok = {c: int(c) * 21 / mean(emp, c, 2021, 10) * 1000 for c in CODES}
        ok["ES"] = sum(int(c) * 21 for c in CODES) / mean(emp, "ES", 2021, 10) * 1000
        B.compute(strikes(edition(2019), edition(2020), edition(2021, to=10, ratio=ok)), emp)
        wrong = {**ok, "04": ok["04"] * 1.001}
        with self.assertRaisesRegex(ValueError, "2021 04"):
            B.compute(strikes(edition(2019), edition(2020), edition(2021, to=10, ratio=wrong)), emp)

    def test_missing_employee_months_fail(self):
        with self.assertRaisesRegex(ValueError, "no employees for"):
            B.compute(strikes(edition(2019), edition(2020), edition(2021)), employees(last=6))

    def test_notes_name_the_partial_year_and_the_derived_province(self):
        got = B.compute(strikes(edition(2019), edition(2020, blank=("26",)), edition(2021, to=4)), employees(last=4))
        n = B.notes(got)
        self.assertTrue(n["partial"]["es"].startswith("2021 llega hasta abril, con datos provisionales"))
        self.assertTrue(n["partial"]["en"].startswith("2021 runs to April, with provisional data"))
        self.assertIn("escala de colores", n["partial"]["es"])
        self.assertIn("La Rioja", n["derived"]["es"])
        self.assertIn("520", n["derived"]["en"])


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.strikes = strikes(edition(2019), edition(2020, blank=("26",)), edition(2021))
        self.doc = B.compute(self.strikes, employees())

    def fails(self, doc, strikes=None):
        return [m for k, m in B.check_doc(doc, strikes or self.strikes) if k == "FAIL"]

    def test_a_good_file_passes(self):
        got = B.check_doc(self.doc, self.strikes, 12_000)
        self.assertEqual([k for k, _ in got], ["NOTE", "PASS"])

    def test_each_broken_invariant(self):
        cases = {
            "arrays of": lambda d: d["provinces"]["04"]["rate"].pop(),
            "negative": lambda d: d["provinces"]["04"]["days"].__setitem__(0, -1),
            "employees ≤ 0": lambda d: d["provinces"]["04"]["employees"].__setitem__(0, 0),
            "not days ÷ employees": lambda d: d["provinces"]["04"]["rate"].__setitem__(0, 99.0),
            "provinces add up": lambda d: d["spain"]["days"].__setitem__(0, 1),
            "not the 52": lambda d: d["provinces"].pop("52"),
            "not contiguous": lambda d: d.__setitem__("years", [2019, 2020, 2022]),
            "only the last": lambda d: d.__setitem__("partial", {"2019": {}}),
            "provisional years": lambda d: d.__setitem__("provisional", {"2030": {}}),
            "provisional in the interim": lambda d: d.__setitem__("provisional", {"2019": {}}),
        }
        for words, breaks in cases.items():
            with self.subTest(words):
                d = copy.deepcopy(self.doc)
                breaks(d)
                self.assertTrue(any(words in m for m in self.fails(d)), self.fails(d))

    def test_derived_entries_must_be_blank_in_the_interim(self):
        s = copy.deepcopy(self.strikes)
        s["editions"]["2020"]["blank"] = []
        self.assertTrue(any("not blank in the interim" in m for m in self.fails(self.doc, s)))

    def test_the_annual_figure_of_the_interim(self):
        s = copy.deepcopy(self.strikes)
        s["editions"]["2020"]["annual"] = {"26": 519}
        self.assertTrue(any("annual figure" in m for m in self.fails(self.doc, s)))
        d = B.compute(s, employees())
        self.assertEqual(self.fails(d, s), [])
        d["derived"][0]["annual"] = 400
        s["editions"]["2020"]["annual"] = {"26": 400}
        self.assertTrue(any("too far" in m for m in self.fails(d, s)))

    def test_the_ratio_of_the_interim(self):
        s = copy.deepcopy(self.strikes)
        s["editions"]["2021"]["ratio"] = {"04": 1.0}
        self.assertTrue(any("2021 04" in m for m in self.fails(self.doc, s)))

    def test_size_budget(self):
        self.assertTrue(any("over the budget" in m for m in
                            [m for k, m in B.check_doc(self.doc, self.strikes, 10 ** 6) if k == "FAIL"]))


@unittest.skipUnless(BUILT.exists(), "huelgas.json not built")
class BuiltTest(unittest.TestCase):
    def test_spains_file(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual(d["years"][0], 2019)
        self.assertEqual(sorted(d["provinces"]), CODES)
        k = d["years"].index(2025)
        self.assertEqual(d["spain"]["days"][k], 762208)
        self.assertAlmostEqual(d["spain"]["rate"][k], 42.0, delta=0.1)
        self.assertIn({"province": "26", "year": 2020, "days": 86, "annual": 85}, d["derived"])
        self.assertNotIn("2025", d["provisional"])  # «Año 2025 (Enero-diciembre)» on the index, 9 April 2026
        if "2026" in d["partial"] and d["partial"]["2026"]["to"] == "2026-10":
            self.assertEqual(d["partial"]["2026"]["previous"]["days"], 597325)  # January to October 2025
        self.assertEqual(d["domain"][0], 3)


if __name__ == "__main__":
    unittest.main()
