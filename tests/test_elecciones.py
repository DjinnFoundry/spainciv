"""The elections on the hexes (pipeline/build/spain_elecciones.py, DECISIONS E121–E124): units across municipality
changes, votes and census carried to the hexes without loss, the most voted list and its tie, the effective number of
parties, the pooled domain, the party table, and check() on the files the build writes."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_elecciones as E

PARTIES = [{"clave": "A", "siglas": ["A", "A."], "color": "#111111", "fuente": "u"},
           {"clave": "B", "siglas": ["B"], "color": "#222222", "fuente": "u"},
           {"clave": "C", "siglas": ["C"], "color": "#333333", "fuente": "u"}]


def muni(census, votes, blank=0, null=0, name="X"):
    return {"name": name, "census_ine": census, "census": census, "voters": sum(votes.values()) + blank + null,
            "blank": blank, "null": null, "votes": votes}


def election(eid, munis, official=True, national=None):
    """An interim election: candidacy heads h1 (A), h2 (B), h3 (C); `munis` {code: muni(...)}."""
    lists = sum(sum(m["votes"].values()) for m in munis.values())
    blank = sum(m["blank"] for m in munis.values())
    voters = sum(m["voters"] for m in munis.values())
    census = sum(m["census"] for m in munis.values())
    top = {}
    for m in munis.values():
        for h, n in m["votes"].items():
            top[h] = top.get(h, 0) + n
    nat = national or {"census_ine": census + 10, "census": census + 10, "voters": voters + 5, "blank": blank,
                       "null": 0, "lists": lists, "valid": lists + blank, "lists_08": lists}
    return {"id": eid, "date": f"{eid}-15", "official": official, "file": f"02{eid[:4]}{eid[5:]}_MUNI.zip",
            "last_modified": "x", "mismatch": {"municipalities": 0, "votes": 0},
            "candidacies": {"h1": {"siglas": "A.", "name": "Lista A", "head": "h1"},
                            "h2": {"siglas": "B", "name": "Lista B", "head": "h2"},
                            "h3": {"siglas": "C", "name": "Lista C", "head": "h3"},
                            "h4": {"siglas": "Z", "name": "Lista Z", "head": "h4"}},
            "municipalities": munis, "national": nat,
            "national_top": sorted(([h, v] for h, v in top.items()), key=lambda hv: -hv[1])}


class UnitsTest(unittest.TestCase):
    def test_same_codes_are_one_unit_each(self):
        got = E.units({"01001", "01002"}, ["01001", "01002"], [], "2023-07-23")
        self.assertEqual(got, {"units": [{"codes": ["01001"], "current": ["01001"]},
                                         {"codes": ["01002"], "current": ["01002"]}],
                               "left_out": [], "no_result": [], "merged": []})

    def test_a_merger_joins_its_old_municipalities_into_today_s(self):
        """1977: Bergüenda and Salcedo, merged into Lantarón (01902) between the 1970 and 1981 censuses."""
        events = [{"code": "01015", "kind": "merged", "into": ["01902"], "effective": None, "between_censuses": [1970, 1981]},
                  {"code": "01048", "kind": "merged", "into": ["01902"], "effective": None, "between_censuses": [1970, 1981]}]
        got = E.units({"01015", "01048"}, ["01902"], events, "1977-06-15")
        self.assertEqual(got["units"], [{"codes": ["01015", "01048"], "current": ["01902"]}])
        self.assertEqual(got["merged"], [{"into": "01902", "codes": ["01015", "01048"]}])

    def test_an_absorption_follows_the_chain(self):
        events = [{"code": "05001", "kind": "absorbed", "into": ["05900"], "effective": "1985-01-01"},
                  {"code": "05900", "kind": "absorbed", "into": ["05002"], "effective": "1990-01-01"}]
        got = E.units({"05001", "05002"}, ["05002"], events, "1982-10-28")
        self.assertEqual(got["units"], [{"codes": ["05001", "05002"], "current": ["05002"]}])

    def test_a_split_after_the_election_joins_its_parent(self):
        """2023: Usansolo (48916) split from Galdakao (48036) in December 2023, after the July election."""
        events = [{"code": "48916", "kind": "split", "from": ["48036"], "effective": "2023-12-22"}]
        got = E.units({"48036"}, ["48036", "48916"], events, "2023-07-23")
        self.assertEqual(got["units"], [{"codes": ["48036"], "current": ["48036", "48916"]}])
        self.assertEqual(got["merged"], [{"into": "48036", "codes": ["48916"]}])

    def test_a_split_before_the_election_with_no_row_has_no_result(self):
        events = [{"code": "48916", "kind": "split", "from": ["48036"], "effective": "2023-12-22"}]
        got = E.units({"48036"}, ["48036", "48916"], events, "2024-06-09")
        self.assertEqual((got["no_result"], got["merged"]), (["48916"], []))

    def test_a_census_dated_change_may_be_after_an_election_between_the_censuses(self):
        events = [{"code": "30902", "kind": "split", "from": ["30035", "30037"], "effective": None,
                   "between_censuses": [1981, 1991]}]
        self.assertEqual(E.units({"30035", "30037"}, ["30035", "30037", "30902"], events, "1982-10-28")["units"],
                         [{"codes": ["30035", "30037"], "current": ["30035", "30037", "30902"]}])
        self.assertEqual(E.units({"30035", "30037"}, ["30035", "30037", "30902"], events, "1993-06-06")["no_result"],
                         ["30902"])

    def test_a_municipality_absorbed_and_back_joins_the_one_it_was_part_of(self):
        """Marchamalo (19171): absorbed into Guadalajara (19130) in the 1970s, a municipality again since 1999."""
        events = [{"code": "19171", "kind": "absorbed", "into": ["19130"], "effective": None,
                   "between_censuses": [1970, 1981]}]
        got = E.units({"19130"}, ["19130", "19171"], events, "1986-06-22")
        self.assertEqual(got["units"], [{"codes": ["19130"], "current": ["19130", "19171"]}])

    def test_what_reaches_no_municipality_of_today_is_left_out(self):
        events = [{"code": "24111", "kind": "gone", "into": [], "effective": None, "between_censuses": [1981, 1991]}]
        got = E.units({"24111", "24130"}, ["24130"], events, "1986-06-22")
        self.assertEqual((got["left_out"], got["no_result"]), (["24111"], []))
        self.assertEqual(E.units({"99999"}, ["24130"], [], "1986-06-22")["left_out"], ["99999"])

    def test_an_absorption_into_two_municipalities_joins_them(self):
        events = [{"code": "24072", "kind": "absorbed", "into": ["24064", "24169"], "effective": None,
                   "between_censuses": [1981, 1991]}]
        got = E.units({"24072", "24064", "24169"}, ["24064", "24169"], events, "1986-06-22")
        self.assertEqual(got["units"], [{"codes": ["24064", "24072", "24169"], "current": ["24064", "24169"]}])


class MeasuresTest(unittest.TestCase):
    def test_effective_number_of_parties(self):
        self.assertEqual(E.effective_parties([50, 50]), 2.0)
        self.assertEqual(E.effective_parties([7]), 1.0)
        self.assertAlmostEqual(E.effective_parties([1, 1, 1, 1]), 4.0)
        self.assertIsNone(E.effective_parties([]))

    def test_leader_and_tie(self):
        self.assertEqual(E.leader({0: 10, 1: 7}, -1), 0)
        self.assertEqual(E.leader({0: 10, 1: 10.0 + 1e-12}, -1), -1)
        self.assertIsNone(E.leader({0: 0}, -1))


class AggregateTest(unittest.TestCase):
    """Two municipalities on four hexes: 01001 has 300 people on hex 0 and 100 on hex 1, 01002 has 50 on hex 1 and 150
    on hex 2, and nobody lives on hex 3."""

    COUNTIES = ["01001", "01002"]
    WEIGHTS = [[(0, 300.0)], [(0, 100.0), (1, 50.0)], [(1, 150.0)], []]

    def run_once(self, munis):
        result = election("2023-07", munis)
        made = E.units(set(munis), self.COUNTIES, [], result["date"])
        key_of = {"h1": 0, "h2": 1, "h3": 2, "h4": 3}
        return E.aggregate(result, made, self.COUNTIES, self.WEIGHTS, key_of, 99), result

    def test_votes_and_census_are_conserved(self):
        agg, _ = self.run_once({"01001": muni(1000, {"h1": 400, "h2": 200}, blank=10, null=5),
                                "01002": muni(800, {"h2": 300, "h3": 100})})
        E.conserved(agg, "2023-07")
        cells = agg["cells"]
        self.assertAlmostEqual(cells["census"][0], 750)  # 300 / 400 of 01001
        self.assertAlmostEqual(cells["census"][1], 250 + 200)  # 100 / 400 of 01001 + 50 / 200 of 01002
        self.assertAlmostEqual(sum(cells["census"][:3]), 1800)
        self.assertIsNone(cells["census"][3])

    def test_conservation_fails_when_a_hex_loses_votes(self):
        agg, _ = self.run_once({"01001": muni(1000, {"h1": 400}), "01002": muni(800, {"h2": 300})})
        agg["cells"]["votes"][0] = {0: 1.0}
        with self.assertRaisesRegex(ValueError, "the hexes hold"):
            E.conserved(agg, "2023-07")

    def test_measures_per_hex(self):
        agg, _ = self.run_once({"01001": muni(1000, {"h1": 400, "h2": 200}, blank=10, null=5),
                                "01002": muni(800, {"h2": 300, "h3": 300})})
        got = E.measures(agg["cells"], [0, 1, 2, None], 3)
        self.assertEqual(got["winner"][0], 0)
        self.assertEqual(got["winner"][2], 3)  # 01002 alone: h2 = h3, a tie
        self.assertEqual(got["turnout"][0], round(615 / 1000, 3))
        self.assertEqual(got["fragmentation"][2], 2.0)
        self.assertEqual(got["top"][0], [[0, round(400 / 610, 3)], [1, round(200 / 610, 3)]])
        self.assertTrue(all(v is None or 0 < v <= 1 for v in got["turnout"]))
        self.assertIsNone(got["winner"][3])


class BuildTest(unittest.TestCase):
    COUNTIES = ["01001", "01002"]
    WEIGHTS = [[(0, 300.0)], [(0, 100.0), (1, 50.0)], [(1, 150.0)], []]
    WORLD = {"counties": COUNTIES, "owner": [0, 0, 0, -1]}

    def data(self):
        old = election("1977-06", {"01001": muni(500, {"h2": 300, "h1": 100}), "01002": muni(400, {"h3": 200})},
                       official=False)
        new = election("2023-07", {"01001": muni(1000, {"h1": 400, "h2": 200}, blank=10, null=5),
                                   "01002": muni(800, {"h2": 300, "h3": 100})})
        return {"elections": [old, new]}

    def made(self, data=None, parties=PARTIES):
        return E.make(data or self.data(), [], self.WORLD, self.WEIGHTS, {"01001": "Uno", "01002": "Dos"}, parties)

    def test_categories_are_the_leading_parties_in_table_order_then_the_tie(self):
        made = self.made()
        self.assertEqual([c["id"] for c in made["categories"]], ["A", "B", "C", "empate"])
        self.assertEqual([c["id"] for c in made["doc"]["parties"]], ["A", "B", "C", "empate"])
        self.assertEqual(made["categories"][0]["name"], "A")  # the table's first spelling
        self.assertEqual(made["categories"][0]["description"], "Lista A")

    def test_a_leading_list_without_a_party_row_fails(self):
        data = self.data()
        data["elections"][1]["municipalities"]["01002"]["votes"] = {"h4": 900}
        with self.assertRaisesRegex(ValueError, "partidos.csv has no row for 'Z'"):
            self.made(data)

    def test_the_lenses_carry_the_latest_election(self):
        made = self.made()
        lenses = {l["id"]: l for l in E.lens_set(made, 2025)}
        latest = made["votes"]["elections"][-1]
        self.assertEqual(lenses["elecciones"]["values"], latest["winner"])
        self.assertEqual(lenses["participacion"]["values"], latest["turnout"])
        self.assertEqual(lenses["fragmentacion"]["values"], latest["fragmentation"])
        self.assertEqual(made["doc"]["elections"][-1]["id"], "2023-07")
        self.assertEqual(lenses["participacion"]["national"], made["doc"]["elections"][-1]["national"]["turnout_cer"])
        self.assertTrue(all(l["group"] == "government" for l in lenses.values()))

    def test_the_domain_is_pooled_across_elections(self):
        made = self.made()
        pooled = [v for e in made["elections"] for v in e["turnout"] if v is not None]
        self.assertEqual(made["domains"]["participacion"], E.percentile_domain(pooled, False))
        latest = [v for v in made["elections"][-1]["turnout"] if v is not None]
        self.assertNotEqual(made["domains"]["participacion"], E.percentile_domain(latest, False))

    def test_a_row_with_no_census_and_no_voters_is_no_result(self):
        data = self.data()
        data["elections"][0]["municipalities"]["01002"] = muni(0, {})
        cov = self.made(data)["doc"]["elections"][0]["coverage"]
        self.assertEqual(cov["no_result"], [{"code": "01002", "name": "Dos"}])
        self.assertEqual(cov["municipalities"], 2)

    def test_more_voters_than_census_is_kept_and_listed(self):
        data = self.data()
        data["elections"][0]["municipalities"]["01002"] = muni(100, {"h3": 150})
        made = self.made(data)
        self.assertEqual(made["doc"]["elections"][0]["coverage"]["over_census"],
                         [{"code": "01002", "name": "X", "census": 100, "voters": 150}])
        self.assertGreater(made["votes"]["elections"][0]["turnout"][2], 1)

    def test_the_national_line(self):
        nat = self.made()["doc"]["elections"][-1]["national"]
        self.assertEqual((nat["census_cer"], nat["voters_cer"]), (1800, 1015))
        self.assertEqual(nat["turnout_cer"], round(1015 / 1800, 4))
        self.assertEqual(nat["top"][0]["votes"], 500)  # h2: 200 + 300
        self.assertEqual(nat["top"][0]["share"], round(500 / 1010, 4))


class PartiesTest(unittest.TestCase):
    def test_the_table_loads_and_every_row_is_cited(self):
        rows = E.load_parties()
        self.assertGreater(len(rows), 50)
        self.assertTrue(all(r["fuente"] for r in rows))
        self.assertIn("P.P.", E.siglas_index(rows))

    def test_a_spelling_in_two_rows_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "p.csv"
            p.write_text("clave,siglas,color,fuente,wikipedia\nA,X;Y,#000000,u,\nB,Y,#111111,u,\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "in both"):
                E.load_parties(p)


class CheckTest(unittest.TestCase):
    def write(self, d, made, lenses, mutate=None):
        doc, votes = json.loads(json.dumps(made["doc"], default=str)), json.loads(json.dumps(made["votes"]))
        lens_doc = {"lenses": json.loads(json.dumps(lenses, default=str))}
        if mutate:
            mutate(doc, votes, lens_doc)
        for name, obj in (("elecciones", doc), ("elecciones_votos", votes), ("lenses", lens_doc)):
            (Path(d) / f"{name}.json").write_text(json.dumps(obj))

    def levels(self, mutate=None):
        made = BuildTest().made()
        with tempfile.TemporaryDirectory() as d:
            self.write(d, made, E.lens_set(made, 2025), mutate)
            return E.check(d)

    def test_a_good_build_passes(self):
        got = self.levels()
        self.assertEqual(got[-1][0], "PASS", got)

    def test_an_official_file_with_more_municipal_voters_than_its_national_row_fails(self):
        def bump(doc, votes, lens_doc):
            doc["elections"][-1]["national"]["voters"] = 10
        self.assertEqual(self.levels(bump)[-1][0], "FAIL")

    def test_a_non_official_one_is_a_note(self):
        def bump(doc, votes, lens_doc):
            doc["elections"][0]["national"]["voters"] = 10
        got = self.levels(bump)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "not official" in m for lv, m in got))

    def test_too_much_census_left_out_fails_and_what_is_left_out_is_listed(self):
        def leave(doc, votes, lens_doc):
            doc["elections"][0]["coverage"]["left_out"] = [{"code": "24111", "name": "PEDROSA DEL REY", "census": 4}]
        got = self.levels(leave)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "PEDROSA DEL REY" in m for lv, m in got))

        def lose(doc, votes, lens_doc):
            doc["elections"][0]["coverage"]["left_out"] = [{"code": "24111", "name": "X", "census": 100}]
        self.assertEqual(self.levels(lose)[-1][0], "FAIL")

    def test_a_turnout_over_100_needs_a_municipality_with_more_voters_than_census(self):
        def over(doc, votes, lens_doc):
            votes["elections"][0]["turnout"][0] = 1.2
        self.assertIn("over 100 %", self.levels(over)[-1][1])

        def explained(doc, votes, lens_doc):
            votes["elections"][0]["turnout"][0] = 1.2
            doc["elections"][0]["coverage"]["over_census"] = [{"code": "18167", "name": "PURULLENA", "census": 1331,
                                                               "voters": 2012}]
        got = self.levels(explained)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "PURULLENA" in m for lv, m in got))

    def test_the_lens_must_be_the_latest_election(self):
        def swap(doc, votes, lens_doc):
            for l in lens_doc["lenses"]:
                if l["id"] == "participacion":
                    l["values"] = votes["elections"][0]["turnout"]
        self.assertIn("latest", self.levels(swap)[-1][1])


if __name__ == "__main__":
    unittest.main()
