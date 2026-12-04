"""Power cuts by province (build/spain_cortes.py, DECISIONS A284, E584): a row from GECOS's entry, the five-year mean,
a zone a province lacks, each zone's colour scale, the English zone names, the community pools by installed power
against hand numbers and against GECOS's community figures, what check() catches, and the built file of Spain."""

import copy
import json
import unittest

from pipeline.build import spain_cortes as C
from pipeline.core.paths import ROOT

ES = ROOT / "sites/es/data"


def entry(mva, own, programmed=0.0, force=0.0, supplies=100):
    causes = {"p_transport": 0.0, "p_distribution": programmed, "i_generation": 0.0, "i_transport": 0.0,
              "i_third": 0.0, "i_force": force, "i_own": own}
    total = own + programmed + force
    return {"mva": mva, "supplies": supplies, "tiepi": causes, "tiepi_total": total, "niepi": causes,
            "niepi_total": 1.5}


YEARS = [2016, 2017, 2018, 2019, 2020, 2021]


def interim():
    """Two provinces: Madrid (28) with U and T, Ceuta (51) with U and T but no RD; Spain with T. Madrid's T is 1 h in
    2017-2020 and 2 h in 2021; Ceuta's is 3 h every year but 2018 (no rows)."""
    prov = {"28": {}, "51": {}}
    for y in YEARS:
        h = 2.0 if y == 2021 else 1.0
        prov["28"][str(y)] = {"U": entry(10, h), "T": entry(10, h, programmed=0.5)}
        if y != 2018:
            prov["51"][str(y)] = {"U": entry(5, 3.0), "T": entry(5, 3.0)}
    spain = {str(y): {"T": entry(15, 1.5)} for y in YEARS}
    return {"years": YEARS, "offered": YEARS, "provinces": prov, "spain": spain, "communities": communities(prov)}


def communities(prov):
    """GECOS's community figures of the fixture: Madrid (13) is province 28; Ceuta (18) is 51. Other communities have
    no provinces here, so no figures."""
    return {c: {y: {"T": zones["T"]} for y, zones in prov[p].items()} for c, p in (("13", "28"), ("18", "51"))}


class RowsTest(unittest.TestCase):
    def test_a_row(self):
        e = entry(180.42, 0.86, programmed=0.31, force=0.23, supplies=56191)
        e["tiepi"]["i_third"], e["tiepi"]["i_generation"], e["tiepi"]["i_transport"] = 0.52, 0.01, 0.02
        e["tiepi_total"] = 1.95
        self.assertEqual(C.row(e), [1.95, 0.31, 0.86, 0.23, 0.52, 0.03, 1.5, 180.42, 56191])
        self.assertAlmostEqual(C.unplanned(C.row(e)), 1.64)

    def test_the_mean_of_the_last_five_years(self):
        d = C.doc(interim())
        self.assertEqual(d["mean"], {"from": 2017, "to": 2021})
        madrid = d["data"]["28"]["T"]
        self.assertEqual(madrid["mean"][0], 1.7)  # (4 × 1.5 + 2.5) / 5
        self.assertEqual(madrid["2021"][0], 2.5)
        self.assertEqual(madrid["2016"][0], 1.5)  # the years before the mean stay
        self.assertNotIn("mean", d["data"]["51"]["T"])  # a year of the mean missing: no mean
        self.assertNotIn("RD", d["data"]["51"])  # a zone the province does not have
        self.assertEqual(d["spain"]["T"]["mean"][0], 1.5)
        self.assertEqual([z["id"] for z in d["zones"]], ["U", "S", "RC", "RD", "T"])
        self.assertEqual({z["id"]: z.get("limit_h") for z in d["zones"]}, {"U": 1.5, "S": 3.5, "RC": 6, "RD": 9, "T": None})

    def test_each_zone_scale_ends_at_its_legal_reference(self):
        d = C.doc(interim())
        self.assertEqual({z["id"]: z["scale_max_min"] for z in d["zones"]},
                         {"U": 90, "S": 210, "RC": 360, "RD": 540, "T": C.SCALE_ALL_MIN})
        self.assertEqual(C.SCALE_ALL_MIN, 270)  # all zones: a convention (E584)
        self.assertNotIn("scale_max_min", d)

    def test_the_english_zone_names_have_no_comma(self):
        for z, name in C.ZONE_NAMES.items():
            with self.subTest(zone=z):
                self.assertNotIn(",", name["en"])
        self.assertEqual(C.ZONE_NAMES["RD"]["en"], "Rural scattered")

    def test_supplies_mean_is_null_when_a_year_lacks_them(self):
        rows = [C.row(entry(10, 1.0, supplies=s)) for s in (100, 200, None, 100, 100)]
        self.assertIsNone(C.mean_row(rows)[-1])
        self.assertEqual(C.mean_row(rows[:2])[-1], 150)
        self.assertIsNone(C.mean_row([rows[0], None]))


class PoolTest(unittest.TestCase):
    def test_a_community_pools_its_provinces_by_installed_power_year_by_year(self):
        # Two provinces of Canarias: 35 with 300 MVA at 1 h unplanned, 38 with 100 MVA at 5 h; 2 h planned do not count
        data = {"35": {"T": {str(y): C.row(entry(300, 1.0, programmed=2.0)) for y in range(2017, 2022)}},
                "38": {"T": {str(y): C.row(entry(100, 5.0 if y == 2021 else 1.0)) for y in range(2017, 2022)}}}
        got = C.community_pools(data, list(range(2017, 2022)))["05"]
        # 2017-2020: (300 + 100) / 400 = 1; 2021: (300 + 500) / 400 = 2; mean (4 + 2) / 5 = 1.2
        self.assertAlmostEqual(got, 1.2)

    def test_the_own_faults_leave_force_majeure_out(self):
        # 38 has a volcano year: 6 h of force majeure in 2021 on top of 1 h of its own faults
        data = {"35": {"T": {str(y): C.row(entry(300, 1.0)) for y in range(2017, 2022)}},
                "38": {"T": {str(y): C.row(entry(100, 1.0, force=6.0 if y == 2021 else 0.0)) for y in range(2017, 2022)}}}
        years = list(range(2017, 2022))
        self.assertAlmostEqual(C.community_pools(data, years, C.own)["05"], 1.0)
        self.assertAlmostEqual(C.community_pools(data, years)["05"], 1.3)  # 2021: (300 + 700) / 400 = 2.5; (4 + 2.5) / 5

    def test_the_pools_against_gecos_community_figures(self):
        it = interim()
        it["provinces"]["51"]["2018"] = {"U": entry(5, 3.0), "T": entry(5, 3.0)}
        d = C.doc(it)
        pub = communities(it["provinces"])
        self.assertEqual(C.community_problems(d["data"], pub), [])
        pub["13"]["2021"]["T"]["tiepi"]["i_own"] = 1.9  # Madrid's own faults 2 h in the provinces
        got = C.community_problems(d["data"], pub)
        self.assertTrue(any(m.startswith("Madrid, Comunidad de 2021: pooled own 2.0 h, GECOS 1.90 h") for m in got), got)
        del pub["18"]
        self.assertIn("Ceuta: no GECOS community figures", C.community_problems(d["data"], pub))
        self.assertEqual(C.community_problems(d["data"], None)[0][:40], "the interim has no community figures (pr")


class CheckTest(unittest.TestCase):
    OWNER = [0, 0, -1, 1]
    STATES = ["28", "51"]

    def setUp(self):
        self.it = interim()
        self.it["provinces"]["51"]["2018"] = {"U": entry(5, 3.0), "T": entry(5, 3.0)}
        self.doc = json.loads(json.dumps(C.doc(self.it)))

    def check(self, d, owner=None):
        return C.check_doc(d, owner or self.OWNER, self.STATES, self.it)

    def test_a_community_off_gecos_fails(self):
        self.it["communities"]["13"]["2019"]["T"]["tiepi"]["i_own"] = 5.0
        self.assertTrue(any("Madrid, Comunidad de 2019: pooled own" in m for _, m in self.check(self.doc)))

    def test_pass(self):
        got = self.check(self.doc)
        self.assertEqual([k for k, _ in got], ["PASS"], got)

    def test_a_land_province_without_its_mean_fails(self):
        d = copy.deepcopy(self.doc)
        del d["data"]["51"]["T"]["mean"]
        self.assertIn("land provinces without a mean TOTAL row: ['51']", self.check(d)[0][1])

    def test_a_wrong_mean_fails(self):
        d = copy.deepcopy(self.doc)
        d["data"]["28"]["T"]["mean"][0] = 1.5
        got = self.check(d)
        self.assertTrue(any("28 T: the mean" in m for _, m in got), got)

    def test_spain_not_the_national_file_fails(self):
        d = copy.deepcopy(self.doc)
        d["spain"]["T"]["2021"][0] = 1.4
        d["spain"]["T"]["2021"][2] = 1.4
        self.assertTrue(any("Spain 2021 T: not the national file's row" in m for _, m in self.check(d)))

    def test_hours_out_of_bounds_and_causes_off_fail(self):
        d = copy.deepcopy(self.doc)
        d["data"]["28"]["U"]["2016"] = [-1, 0, -1, 0, 0, 0, 1, 10, 100]
        d["data"]["28"]["U"]["2017"][0] = 2.0  # the causes add up to 1
        got = " ".join(m for _, m in self.check(d))
        self.assertIn("hours outside", got)
        self.assertIn("causes 1.000 ≠ TIEPI 2.0", got)

    def test_a_newer_year_offered_is_a_note(self):
        d = copy.deepcopy(self.doc)
        d["offered"] = [*YEARS, 2022]
        got = self.check(d)
        self.assertEqual(got[0][0], "NOTE")
        self.assertIn("[2022]", got[0][1])


@unittest.skipUnless((ES / "cortes.json").exists(), "cortes.json not built")
class BuiltTest(unittest.TestCase):
    def test_spain(self):
        d = json.loads((ES / "cortes.json").read_text())
        minutes = lambda p: round(d["data"][p]["T"]["mean"][0] * 60)  # noqa: E731
        self.assertEqual(len(d["data"]), 52)
        self.assertEqual(d["mean"], {"from": 2017, "to": 2021})
        self.assertAlmostEqual(minutes("28"), 30, delta=1)  # Madrid
        self.assertAlmostEqual(minutes("38"), 244, delta=1)  # Santa Cruz de Tenerife
        self.assertEqual(round(d["data"]["38"]["T"]["2021"][0] * 60), 404)
        self.assertNotIn("2010", d["data"]["51"]["T"])
        en = json.loads((ES / "cortes.en.json").read_text())
        self.assertIn("MITECO does not endorse", en["description"])


if __name__ == "__main__":
    unittest.main()
