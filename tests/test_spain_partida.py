"""partida.json, the data of «Tres ciudades» (pipeline/build/spain_partida.py; DECISIONS A130, E374-E376, E381): the
remainder split, the gap fill of the Padrón, the largest-remainder rounding and the checks, on figures worked by hand;
then the built file against nation.json, habitantes.json and the Padrón."""

import json
import unittest

from pipeline.build import spain_partida as SP
from pipeline.core.paths import ROOT

WEB = ROOT / "sites" / "es" / "data"


class RemainderTest(unittest.TestCase):
    """A province of 1,000 employed: two detailed municipalities (600 and 300), two small ones, one of them blank."""

    PROVINCE = {"total": 1000, "A": 100, "B": 0, "C": 200, "F": 50, "J": 30, "M": 20, "R": 10}
    DETAILED = {"99001": {"total": 600, "A": 40, "C": 150, "F": 30, "J": 20, "M": 15, "R": 5},
                "99002": {"total": 300, "A": 20, "C": 40, "F": 15, "J": 8, "M": 4, "R": 4}}

    def test_known_employed_first_then_the_rest_by_residents(self):
        # Remainder: 100 employed; A 40, C 10, F 5, J 2, M 1, R 1. 99003 has 60 employed; 99004 is blank and gets
        # what is left, 100 - 60 = 40. So 99003 takes 60 % and 99004 40 %.
        got = SP.remainder_sections(self.PROVINCE, self.DETAILED, ["99003", "99004"], {"99003": 60, "99004": None},
                                    {"99003": 150, "99004": 90})
        self.assertAlmostEqual(got["99003"]["A"], 24)
        self.assertAlmostEqual(got["99004"]["A"], 16)
        self.assertAlmostEqual(got["99003"]["C"], 6)
        self.assertAlmostEqual(got["99004"]["F"], 2)
        for s in SP.SECTIONS:  # the province's remainder, shared out whole
            want = self.PROVINCE.get(s, 0) - sum(v.get(s, 0) for v in self.DETAILED.values())
            self.assertAlmostEqual(got["99003"][s] + got["99004"][s], want)

    def test_two_blank_ones_split_what_is_left_by_residents(self):
        # 100 employed left, none known: 99003 has 300 residents and 99004 100, so 75 % and 25 %.
        got = SP.remainder_sections(self.PROVINCE, self.DETAILED, ["99003", "99004"], {}, {"99003": 300, "99004": 100})
        self.assertAlmostEqual(got["99003"]["A"], 30)
        self.assertAlmostEqual(got["99004"]["A"], 10)

    def test_no_small_municipality_no_remainder(self):
        self.assertEqual(SP.remainder_sections(self.PROVINCE, self.DETAILED, [], {}, {}), {})


class FillYearTest(unittest.TestCase):
    EVENTS = [
        {"code": "36011", "kind": "absorbed", "into": ["36902"]},
        {"code": "36012", "kind": "absorbed", "into": ["36902"]},
        {"code": "36902", "kind": "split", "from": ["36011"]},
        {"code": "18916", "kind": "split", "from": ["18140"]},
        {"code": "18917", "kind": "split", "from": ["18140"]},
    ]
    POP = {"36011": {"2016": 1781}, "36012": {"2016": 4290}, "36902": {"2017": 5900},
           "18140": {"2016": 1000, "2020": 700}, "18916": {"2020": 250}, "18917": {"2020": 50}}
    HITS = {"36902": 20, "18140": 6, "18916": 2}  # 18917 is too small to be sampled

    def test_an_absorption_adds_up_the_absorbed(self):
        self.assertEqual(SP.fill_year("36902", 2016, self.POP, self.EVENTS, self.HITS), 6071)
        self.assertEqual(SP.fill_year("36902", 2017, self.POP, self.EVENTS, self.HITS), 5900)

    def test_a_split_shares_the_parent_by_area(self):
        # 2016: the parent's 1,000 over parent (6 hits), 18916 (2) and 18917 (0).
        self.assertEqual(SP.fill_year("18916", 2016, self.POP, self.EVENTS, self.HITS), 250)
        self.assertEqual(SP.fill_year("18917", 2016, self.POP, self.EVENTS, self.HITS), 0)
        self.assertEqual(SP.parent_share("18140", 2016, self.POP, self.EVENTS, self.HITS), 750)
        # Once the children have their own figure, the parent keeps its own.
        self.assertEqual(SP.parent_share("18140", 2020, self.POP, self.EVENTS, self.HITS), 700)
        self.assertEqual(SP.fill_year("18916", 2020, self.POP, self.EVENTS, self.HITS), 250)

    def test_nothing_to_fill_from(self):
        self.assertIsNone(SP.fill_year("99999", 2016, self.POP, self.EVENTS, self.HITS))


class LargestRemainderTest(unittest.TestCase):
    def test_sums_to_the_target(self):
        self.assertEqual(SP.largest_remainder([1.5, 1.5, 1.0], 4), [2, 1, 1])  # a tie goes to the lower index
        self.assertEqual(SP.largest_remainder([0.4, 0.3, 0.3], 1), [1, 0, 0])
        self.assertEqual(SP.largest_remainder([2.9, 0.05, 0.05], 3), [3, 0, 0])
        vals = [k * 0.37 for k in range(100)]
        self.assertEqual(sum(SP.largest_remainder(vals, round(sum(vals)))), round(sum(vals)))

    def test_an_unreachable_target_fails(self):
        with self.assertRaises(ValueError):
            SP.largest_remainder([1.2, 1.2], 7)


def tiny_doc(**change):
    """A valid file for a map of three cells, two of them land."""
    d = {"years": list(range(2016, 2026)), "cells": [0, 2],
         "yields": {"food": [3, 2], "production": [5, 5], "science": [1, None], "culture": [0, 1]},
         "modelled": {"food": [1, 0], "production": [0, 0], "science": [0, 0], "culture": [0, 0]},
         "pop": {str(y): [60, 40] for y in range(2016, 2025)},
         "spain_pop": {str(y): 100 for y in range(2016, 2026)}, "gdp_pc": {"01": {"2016": 20000}}}
    d.update(change)
    return d


class ProblemsTest(unittest.TestCase):
    OWNER = [0, -1, 1]
    NATION = {"food": 5, "production": 10, "culture": 1}
    PEOPLE = [60, None, 40]

    def problems(self, d, rd=1):
        return SP.problems(d, self.OWNER, self.NATION, rd, self.PEOPLE)

    def test_a_good_file_passes(self):
        self.assertEqual(self.problems(tiny_doc()), [])

    def test_each_fault_is_caught(self):
        cases = {
            "cells must be": tiny_doc(cells=[0, 1]),
            "food adds up to 6": tiny_doc(yields={**tiny_doc()["yields"], "food": [4, 2]}),
            "science adds up to 1, not 2": tiny_doc(),
            "modelled above the yield": tiny_doc(modelled={**tiny_doc()["modelled"], "culture": [1, 0]}),
            "pop 2018: the hexes add up to 90": tiny_doc(pop={**tiny_doc()["pop"], "2018": [50, 40]}),
            "must not be repeated": tiny_doc(pop={**tiny_doc()["pop"], "2025": [60, 40]}),
            "one value per land cell": tiny_doc(yields={**tiny_doc()["yields"], "culture": [1]}),
            "gdp_pc is empty": tiny_doc(gdp_pc={}),
            "years must run": tiny_doc(years=[2016]),
        }
        for want, d in cases.items():
            rd = 2 if want.startswith("science") else 1
            got = self.problems(d, rd)
            self.assertTrue(any(want in m for m in got), (want, got))


@unittest.skipUnless((WEB / SP.FILE).exists(), "partida.json not built")
class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        read = lambda n: json.loads((WEB / n).read_text())
        cls.doc = read(SP.FILE)
        cls.nation = read("nation.json")["nation"]
        cls.people = read("habitantes.json")["people"]
        cls.world = read("world.json")
        cls.en = read("partida.en.json")

    def test_yields_add_up_exactly(self):
        for key in ("food", "production", "culture"):
            self.assertEqual(sum(self.doc["yields"][key]), self.nation["yields"][key], key)
        science = sum(v for v in self.doc["yields"]["science"] if v is not None)
        # INE's communities add up to 310,150.7 R&D workers (Ceuta and Melilla are secret); the nation, 310,336.2.
        self.assertEqual(science, 310151)
        self.assertLess(science, self.nation["yields"]["science"])

    def test_ceuta_and_melilla_have_no_science(self):
        states = self.world["states"]
        for k, c in enumerate(self.doc["cells"]):
            in_cm = states[self.world["owner"][c]]["fips"] in ("51", "52")
            self.assertEqual(self.doc["yields"]["science"][k] is None, in_cm, c)

    def test_residents_each_year_within_the_tolerance_and_2025_from_habitantes(self):
        self.assertNotIn("2025", self.doc["pop"])
        for y in map(str, range(2016, 2025)):
            got, ref = sum(self.doc["pop"][y]), self.doc["spain_pop"][y]
            self.assertLess(abs(got - ref), 0.0001 * ref, y)  # far inside spain_habitantes.TOLERANCE
        got = sum(self.people[c] for c in self.doc["cells"])
        self.assertLess(abs(got - self.doc["spain_pop"]["2025"]), 0.0001 * self.doc["spain_pop"]["2025"])

    def test_the_id_is_its_inputs(self):
        inputs = SP.model_inputs(WEB)
        self.assertEqual(self.doc["id"], SP.model_id(self.doc, *inputs))
        self.assertRegex(self.doc["id"], r"^[0-9a-z]{6}$")
        other = {**self.doc, "cells": self.doc["cells"][:-1]}
        self.assertNotEqual(self.doc["id"], SP.model_id(other, *inputs))

    def test_the_id_covers_the_rivers_and_the_sea_of_the_entorno(self):
        # The entorno (E504) reads world.json's rivers and water, so they are inputs of the id too (A131, A204).
        people, lenses, wonders, world, nation = SP.model_inputs(WEB)
        self.assertEqual(world["rivers"], self.world["rivers"])
        self.assertEqual(world["water"], self.world["water"])
        rivers = [dict(r) for r in world["rivers"]]
        rivers[0]["pts"] = [rivers[0]["pts"][0] + 1, *rivers[0]["pts"][1:]]
        water = [*world["water"]]
        water[0] = 0 if water[0] else 1
        for changed in ({**world, "rivers": rivers}, {**world, "water": water}):
            self.assertNotEqual(self.doc["id"], SP.model_id(self.doc, people, lenses, wonders, changed, nation))

    def test_the_check_passes(self):
        self.assertEqual([lvl for lvl, _ in SP.check(WEB)], ["PASS"])

    def test_gold_is_provincial_and_reaches_the_last_published_year(self):
        self.assertEqual(len(self.doc["gdp_pc"]), 52)
        # INE's 2025 advance estimate (Regional Accounts) covers only the single-province communities: Illes Balears,
        # La Rioja, Madrid, Murcia, Navarra, Asturias, Cantabria, Ceuta and Melilla.
        with_2025 = {"07", "26", "28", "30", "31", "33", "39", "51", "52"}
        for fips, row in self.doc["gdp_pc"].items():
            want = range(2016, 2026 if fips in with_2025 else 2025)
            self.assertEqual(sorted(row), [str(y) for y in want], fips)
        # Madrid 2025: 337,216,162,000 € over 7,137,031 residents on 1 January 2025 (Padrón).
        self.assertEqual(self.doc["gdp_pc"]["28"]["2025"], round(337216162000 / 7137031))
        self.assertEqual(self.doc["gdp_stage"]["2025"], "avance")
        self.assertEqual(self.en["gdp_stage"]["2025"], "advance estimate")

    def test_the_notes_are_in_english_too(self):
        self.assertEqual(set(self.en["notes"]), set(self.doc["notes"]))
        for k, v in self.en["notes"].items():
            self.assertNotEqual(v, self.doc["notes"][k])
