"""The elections on the hexes (pipeline/build/spain_elecciones.py, DECISIONS E121–E124): units across municipality
changes, votes and census carried to the hexes without loss, the most voted list and its tie, the effective number of
parties, the pooled domain, the party table, and check() on the files the build writes."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_elecciones as E
from pipeline.core.paths import ROOT

PARTIES = [{"clave": "A", "siglas": ["A", "A."], "nombres": [], "color": "#1D84CE", "fuente": "u"},
           {"clave": "B", "siglas": ["B"], "nombres": [], "color": "#EF1C27", "fuente": "u"},
           {"clave": "C", "siglas": ["C"], "nombres": [], "color": "#63BE21", "fuente": "u"}]
# The two views of the blocs (E611): C is territorial, and of the centre by its European family.
BLOCS = {"territorial": {"A": "derecha", "B": "izquierda", "C": "territorial"},
         "familia": {"A": "derecha", "B": "izquierda", "C": "centro"}}


def muni(census, votes, blank=0, null=0, name="X"):
    return {"name": name, "census_ine": census, "census": census, "voters": sum(votes.values()) + blank + null,
            "blank": blank, "null": null, "votes": votes}


def election(eid, munis, official=True, national=None):
    """An interim election: candidacy heads h1 (A), h2 (B), h3 (C), h4 (Z, no party row), and l2 (B-L), a list that
    counts with h2; `munis` {code: muni(...)} with votes by candidacy."""
    lists = sum(sum(m["votes"].values()) for m in munis.values())
    blank = sum(m["blank"] for m in munis.values())
    voters = sum(m["voters"] for m in munis.values())
    census = sum(m["census"] for m in munis.values())
    top = {}
    for m in munis.values():
        for c, n in m["votes"].items():
            h = "h2" if c == "l2" else c
            top[h] = top.get(h, 0) + n
    nat = national or {"census_ine": census + 10, "census": census + 10, "voters": voters + 5, "blank": blank,
                       "null": 0, "lists": lists, "valid": lists + blank, "lists_08": lists}
    return {"id": eid, "date": f"{eid}-15", "official": official, "file": f"02{eid[:4]}{eid[5:]}_MUNI.zip",
            "last_modified": "x", "mismatch": {"municipalities": 0, "votes": 0},
            "candidacies": {"h1": {"siglas": "A.", "name": "Lista A", "head": "h1"},
                            "h2": {"siglas": "B", "name": "Lista B", "head": "h2"},
                            "h3": {"siglas": "C", "name": "Lista C", "head": "h3"},
                            "h4": {"siglas": "Z", "name": "Lista Z", "head": "h4"},
                            "l2": {"siglas": "B-L", "name": "Lista B local", "head": "h2"}},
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
    LISTS = {"h1": 0, "h2": 1, "h3": 2, "h4": 3, "l2": 4}
    HEADS = [0, 1, 2, 3, 1]  # l2 counts with h2

    def run_once(self, munis):
        result = election("2023-07", munis)
        made = E.units(set(munis), self.COUNTIES, [], result["date"])
        return E.aggregate(result, made, self.COUNTIES, self.WEIGHTS, self.LISTS), result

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
        got = E.measures(agg["cells"], self.HEADS)
        self.assertEqual(got["winner"][0], 0)
        self.assertEqual(got["winner"][2], E.TIE_HEAD)  # 01002 alone: h2 = h3, a tie
        self.assertEqual(got["turnout"][0], round(615 / 1000, 3))
        self.assertEqual(got["fragmentation"][2], 2.0)
        self.assertEqual(got["top"][0], [[0, round(1000 * 400 / 610)], [1, round(1000 * 200 / 610)]])  # ‰
        self.assertTrue(all(v is None or 0 < v <= 1 for v in got["turnout"]))
        self.assertIsNone(got["winner"][3])

    def test_a_list_counts_with_its_head_and_names_it_where_it_has_most_votes(self):
        """01002's l2 (the local list of h2, like PSC of PSOE) and 01001's h2 lead together on hex 1."""
        agg, _ = self.run_once({"01001": muni(1000, {"h1": 300, "h2": 200}), "01002": muni(800, {"l2": 500, "h3": 100})})
        got = E.measures(agg["cells"], self.HEADS)
        self.assertEqual(got["winner"][1], 1)  # h2's 200 / 4 + l2's 500 / 4 beat h1's 300 / 4
        self.assertEqual(got["top"][1][0][0], 4)  # named by l2, its list with most votes there
        self.assertEqual(got["top"][0][1][0], 1)  # hex 0 has only 01001: named by h2
        self.assertEqual(got["fragmentation"][2], round(E.effective_parties([500, 100]), 2))

    def test_the_cells_a_row_over_its_census_reaches(self):
        agg, _ = self.run_once({"01001": muni(1000, {"h1": 400}), "01002": muni(100, {"h2": 150})})
        self.assertEqual(agg["reach"], {"01002": [1, 2]})


class BuildTest(unittest.TestCase):
    COUNTIES = ["01001", "01002"]
    WEIGHTS = [[(0, 300.0)], [(0, 100.0), (1, 50.0)], [(1, 150.0)], []]
    WORLD = {"counties": COUNTIES, "owner": [0, 0, 0, -1]}

    def data(self):
        old = election("1977-06", {"01001": muni(500, {"h2": 300, "h1": 100}), "01002": muni(400, {"h3": 200})},
                       official=False)
        new = election("2023-07", {"01001": muni(1000, {"h1": 400, "h2": 200}, blank=10, null=5),
                                   "01002": muni(800, {"l2": 300, "h3": 100})})
        return {"elections": [old, new]}

    def made(self, data=None, parties=PARTIES, blocs=BLOCS, sections=None):
        return E.make(data or self.data(), [], self.WORLD, self.WEIGHTS, {"01001": "Uno", "01002": "Dos"}, parties,
                      sections, blocs)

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

    def test_the_lists_are_the_heads_then_the_other_lists_with_their_head(self):
        lists = self.made()["doc"]["elections"][-1]["lists"]
        self.assertEqual([l["siglas"] for l in lists], ["B", "A.", "C", "B-L"])  # h2 has 500 nationally
        self.assertEqual((lists[3]["head"], lists[3]["party"]), (0, lists[0]["party"]))
        self.assertNotIn("head", lists[0])

    def test_the_lenses_carry_the_latest_election_and_the_files_the_others(self):
        made = self.made()
        lenses = {l["id"]: l for l in E.lens_set(made, 2025)}
        latest = made["elections"][-1]
        self.assertEqual(lenses["elecciones"]["values"], latest["winner"])
        self.assertEqual(lenses["participacion"]["values"], latest["turnout"])
        self.assertEqual(lenses["fragmentacion"]["values"], latest["fragmentation"])
        self.assertEqual(made["doc"]["elections"][-1]["id"], "2023-07")
        self.assertEqual(lenses["participacion"]["national"], made["doc"]["elections"][-1]["national"]["turnout_cer"])
        self.assertEqual(lenses["participacion"]["note"], made["doc"]["elections"][-1]["note"])
        self.assertTrue(all(l["group"] == "government" for l in lenses.values()))
        # elecciones_votos.json: every election but the latest, on the three land cells
        old = made["elections"][0]
        self.assertEqual([e["id"] for e in made["votes"]["elections"]], ["1977-06"])
        self.assertEqual(made["votes"]["elections"][0]["turnout"], old["turnout"][:3])
        self.assertEqual(len(made["votes"]["elections"][0]["top"]), 3 * 2 * E.TOP)
        self.assertEqual(made["doc"]["elections"][-1]["top"], E.pack_top(latest["top"], [0, 1, 2]))
        self.assertNotIn("top", made["doc"]["elections"][0])

    def test_packing(self):
        self.assertEqual(E.pack_top([[[2, 600], [0, 300]], None], [0, 1]), [2, 600, 0, 300, -1, -1] + [-1] * 6)
        with self.assertRaisesRegex(ValueError, "without an owner"):
            E.pack([1, None, 3], [0, 1], "x")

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

    def test_more_voters_than_census_is_kept_and_listed_with_the_hexes_it_reaches(self):
        data = self.data()
        data["elections"][0]["municipalities"]["01002"] = muni(100, {"h3": 150})
        made = self.made(data)
        self.assertEqual(made["doc"]["elections"][0]["coverage"]["over_census"],
                         [{"code": "01002", "name": "Dos", "census": 100, "voters": 150, "cells": [1, 2]}])
        self.assertGreater(made["votes"]["elections"][0]["turnout"][2], 1)

    def test_the_national_line(self):
        nat = self.made()["doc"]["elections"][-1]["national"]
        self.assertEqual((nat["census_cer"], nat["voters_cer"]), (1800, 1015))
        self.assertEqual(nat["turnout_cer"], round(1015 / 1800, 4))
        self.assertEqual(nat["top"][0]["votes"], 500)  # h2: 200 + l2's 300
        self.assertEqual(nat["top"][0]["share"], round(500 / 1010, 4))
        self.assertEqual(nat["fragmentation"], round(E.effective_parties([400, 500, 100]), 2))  # the municipal rows
        self.assertTrue(nat["cera_consistent"])  # 10 abroad on the census, 5 voted

    def test_a_national_row_that_does_not_reconcile_gives_no_turnout_with_cera(self):
        """1982: the national row has fewer voters than the municipal rows; 1979: more voters abroad than census."""
        for census, voters in ((1800 - 5, 1015 - 3), (1800 + 10, 1015 + 20)):
            data = self.data()
            data["elections"][1]["national"] |= {"census": census, "voters": voters}
            made = self.made(data)
            meta = made["doc"]["elections"][-1]
            self.assertFalse(meta["national"]["cera_consistent"], (census, voters))
            lens = {l["id"]: l for l in E.lens_set(made, 2025)}["participacion"]
            self.assertIn("no cuadra", lens["note"]["es"])
            self.assertNotIn("%", lens["note"]["es"])

    def test_el_robledo_has_its_own_1986_unit(self):
        """The 1986 file has EL ROBLEDO as 13099; it is INE's 13901, and not part of Porzuna (13065)."""
        data = {"elections": [election("1986-06", {"13065": muni(500, {"h1": 300}), "13099": muni(400, {"h2": 300})})]}
        world = {"counties": ["13065", "13901"], "owner": [0, 0, 0, -1]}
        events = [{"code": "13901", "kind": "split", "from": ["13065"], "effective": None, "between_censuses": [1981, 1991]}]
        made = E.make(data, events, world, self.WEIGHTS, {"13065": "Porzuna", "13901": "El Robledo"}, PARTIES,
                      blocs=BLOCS)
        cov = made["doc"]["elections"][0]["coverage"]
        self.assertEqual((cov["left_out"], cov["merged"], cov["units"]), ([], [], 2))
        with self.assertRaisesRegex(ValueError, "alias"):
            E.aliased(election("1986-06", {"13099": muni(1, {}), "13901": muni(1, {})}))

    def test_names_are_today_s_or_the_file_s_in_title_case(self):
        self.assertEqual(E.title_case("PEDROSA DEL REY"), "Pedrosa del Rey")
        self.assertEqual(E.title_case("ROBLEDO (EL)"), "Robledo (el)")
        self.assertEqual([E.tidy(s) for s in ("PODEMOS-IU-", '"EN COMÚ PODEM"', "P.S.O.E.")],
                         ["PODEMOS-IU", "EN COMÚ PODEM", "P.S.O.E."])

    def test_candidacies_that_share_siglas_are_named_in_the_description(self):
        data = self.data()
        data["elections"][0]["candidacies"]["h5"] = {"siglas": "C", "name": "Otra lista C", "head": "h5"}
        data["elections"][0]["municipalities"]["01001"]["votes"] = {"h5": 900}
        cats = {c["id"]: c for c in self.made(data)["categories"]}
        self.assertEqual(cats["C"]["description"]["es"],
                         "Candidaturas distintas a las que el fichero da las mismas siglas: Lista C; Otra lista C")


class PartiesTest(unittest.TestCase):
    def write(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "p.csv"
        p.write_text("clave,siglas,color,fuente,wikipedia,nombres\n" + text, encoding="utf-8")
        return p

    def test_the_table_loads_and_every_row_is_cited(self):
        rows = E.load_parties()
        self.assertGreater(len(rows), 50)
        self.assertTrue(all(r["fuente"] for r in rows))
        index = E.party_index(rows)
        self.assertEqual(rows[E.find_party(index, "P.P.", "PARTIDO POPULAR")]["clave"], "PP")
        self.assertEqual(rows[E.find_party(index, "PODEMOS-COM", "COMPROMÍS-PODEMOS-ÉS EL MOMENT")]["clave"],
                         "PODEMOS-COM-2015")
        self.assertEqual(rows[E.find_party(index, "PODEMOS-COM", "COMPROMÍS-PODEMOS-EUPV: A LA VALENCIANA")]["clave"],
                         "PODEMOS-COM")
        self.assertIsNone(E.find_party(index, "PODEMOS-COM", "OTRA"))

    def test_a_spelling_in_two_rows_fails_unless_they_name_their_candidacies_apart(self):
        with self.assertRaisesRegex(ValueError, "in both"):
            E.load_parties(self.write("A,X;Y,#000000,u,,\nB,Y,#111111,u,,\n"))
        rows = E.load_parties(self.write("A,Y,#000000,u,,Lista uno\nB,Y,#111111,u,,Lista dos;Lista tres\n"))
        self.assertEqual(E.find_party(E.party_index(rows), "Y", "Lista tres"), 1)
        with self.assertRaisesRegex(ValueError, "in both"):
            E.load_parties(self.write("A,Y,#000000,u,,Lista uno\nB,Y,#111111,u,,Lista uno\n"))

    def test_colours_too_close(self):
        """A row of four hexes: categories 0 and 1 lead hexes next to each other, 2 leads one four hexes away."""
        grid = E.HexGrid(1.0, 8, 1)
        colors = ["#197E36", "#049456", "#1DB083", "#EF1C27"]
        self.assertEqual(E.close_colours([0, 1, None, None, None, 2, None, None], colors, grid),
                         [(0, 1, E.delta_e(colors[0], colors[1]))])
        self.assertEqual(E.close_colours([0, None, None, None, None, 2, None, None], colors, grid), [])  # 16: far
        self.assertEqual(E.close_colours([0, None, None, None, None, None, None, 3], ["#000000"] * 4, grid),
                         [(0, 3, 0.0)])  # 0 apart: under COLOUR_MIN anywhere
        self.assertAlmostEqual(E.delta_e("#C2CE0C", "#B5CF18"), 6.3, places=1)  # PRC and EH Bildu, Wikipedia's


class CheckTest(unittest.TestCase):
    WORLD = {"owner": [0, 0, 0, -1], "grid": {"radius": 1.0, "cols": 4, "rows": 1}}

    def write(self, d, made, lenses, mutate=None):
        doc, votes = json.loads(json.dumps(made["doc"], default=str)), json.loads(json.dumps(made["votes"]))
        lens_doc = {"lenses": json.loads(json.dumps(lenses, default=str))}
        shares = json.loads(json.dumps(made["shares"]))
        if mutate:
            mutate(doc, votes, lens_doc, shares) if mutate.__code__.co_argcount == 4 else mutate(doc, votes, lens_doc)
        for name, obj in (("elecciones", doc), ("elecciones_votos", votes), ("lenses", lens_doc), ("world", self.WORLD)):
            (Path(d) / f"{name}.json").write_text(json.dumps(obj))
        (Path(d) / E.SHARES).mkdir()
        for eid, obj in shares.items():
            (Path(d) / E.SHARES / f"{eid}.json").write_text(json.dumps(obj))

    def levels(self, mutate=None):
        made = BuildTest().made()
        with tempfile.TemporaryDirectory() as d:
            self.write(d, made, E.lens_set(made, 2025), mutate)
            return E.check(d)

    def test_a_good_build_passes(self):
        got = self.levels()
        self.assertEqual(got[-1][0], "PASS", got)

    def test_an_official_file_whose_national_row_does_not_reconcile_fails(self):
        def bump(doc, votes, lens_doc):
            doc["elections"][-1]["national"] |= {"voters": 10, "cera_consistent": False}
        self.assertEqual(self.levels(bump)[-1][0], "FAIL")

    def test_a_non_official_one_is_a_note(self):
        def bump(doc, votes, lens_doc):
            doc["elections"][0]["national"] |= {"voters": 10, "cera_consistent": False}
        got = self.levels(bump)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "not official" in m for lv, m in got))

    def test_the_cera_flag_must_say_what_the_figures_say(self):
        def lie(doc, votes, lens_doc):
            doc["elections"][0]["national"]["voters"] = 10
        self.assertIn("cera_consistent", self.levels(lie)[-1][1])

    def test_too_much_census_left_out_fails_and_what_is_left_out_is_listed(self):
        def leave(doc, votes, lens_doc):
            doc["elections"][0]["coverage"]["left_out"] = [{"code": "24111", "name": "Pedrosa del Rey", "census": 4}]
        got = self.levels(leave)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "Pedrosa del Rey" in m for lv, m in got))

        def lose(doc, votes, lens_doc):
            doc["elections"][0]["coverage"]["left_out"] = [{"code": "24111", "name": "X", "census": 100}]
        self.assertEqual(self.levels(lose)[-1][0], "FAIL")

    def test_a_hex_over_100_needs_a_row_with_more_voters_than_census_that_reaches_it(self):
        def over(doc, votes, lens_doc):
            votes["elections"][0]["turnout"][0] = 1.2
        self.assertIn("over 100 %", self.levels(over)[-1][1])

        def elsewhere(doc, votes, lens_doc):
            over(doc, votes, lens_doc)
            doc["elections"][0]["coverage"]["over_census"] = [{"code": "18167", "name": "Purullena", "census": 1331,
                                                               "voters": 2012, "cells": [2]}]
        self.assertIn("over 100 %", self.levels(elsewhere)[-1][1])

        def explained(doc, votes, lens_doc):
            elsewhere(doc, votes, lens_doc)
            doc["elections"][0]["coverage"]["over_census"][0]["cells"] = [0]
        got = self.levels(explained)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any(lv == "NOTE" and "Purullena" in m for lv, m in got))

    def test_colours_a_reader_cannot_tell_apart_fail(self):
        def grey(doc, votes, lens_doc):
            for c in doc["parties"]:
                c["color"] = "#808080"
        self.assertIn("colours too close", self.levels(grey)[-1][1])

    def test_the_votes_file_has_every_election_but_the_latest(self):
        def more(doc, votes, lens_doc):
            votes["elections"].append({**votes["elections"][0], "id": "2023-07"})
        self.assertIn("every election but the latest", self.levels(more)[-1][1])

    def test_the_lens_must_be_the_latest_election(self):
        def swap(doc, votes, lens_doc):
            for l in lens_doc["lenses"]:
                if l["id"] == "participacion":
                    l["election_date"] = "1977-06-15"
        self.assertIn("latest", self.levels(swap)[-1][1])


    def test_the_vote_share_files_are_checked(self):
        def drop(doc, votes, lens_doc, shares):
            shares.pop("1977-06")
        self.assertIn("elecciones_cuotas/1977-06.json missing", self.levels(drop)[-1][1])

        def hole(doc, votes, lens_doc, shares):
            shares["1977-06"]["shares"][0][0] = None
        self.assertIn("no result", self.levels(hole)[-1][1])

        def big(doc, votes, lens_doc, shares):
            shares["2023-07"]["shares"][0][0] = 1001
        self.assertIn("outside 0-1000", self.levels(big)[-1][1])

        def stale(doc, votes, lens_doc, shares):
            for l in lens_doc["lenses"]:
                if l["id"] == "voto":
                    l["values"][0] = 0.999
        self.assertIn("first option", self.levels(stale)[-1][1])

    def test_the_two_views_of_the_blocs_must_split_the_same_votes(self):
        got = self.levels()
        self.assertIn(("NOTE", "elecciones.json: the territorial and familia views of the blocs hold the same votes in 2 "
                               "elections: 1977-06 600; 2023-07 1,000"), got)

        def keys(doc):
            return [o["key"] for o in doc["elections"][-1]["options"]]

        def overflow(doc, votes, lens_doc, shares):
            shares["2023-07"]["shares"][keys(doc).index("familia:centro")][0] = 1000
        msg = self.levels(overflow)[-1][1]
        self.assertIn("the familia options add up to more than the valid vote in a hex", msg)
        self.assertIn("the blocs of the territorial and familia views hold different votes in a hex", msg)

        def apart(doc, votes, lens_doc, shares):
            row = shares["2023-07"]["shares"][keys(doc).index("familia:centro")]
            row[1] = max(0, row[1] - 5)
        msg = self.levels(apart)[-1][1]
        self.assertNotIn("familia options add up", msg)
        self.assertIn("hold different votes in a hex", msg)

        def unequal(doc, votes, lens_doc):
            doc["elections"][0]["bloc_votes"]["familia"] -= 1
        self.assertIn("1977-06: the views of the blocs do not hold the same votes ({'territorial': 600, "
                      "'familia': 599})", self.levels(unequal)[-1][1])

        def missing(doc, votes, lens_doc):
            del doc["elections"][0]["bloc_votes"]
        self.assertIn("1977-06: the views of the blocs do not hold the same votes (none given)",
                      self.levels(missing)[-1][1])

    def test_an_election_by_section_must_add_up(self):
        def off(doc, votes, lens_doc):
            doc["elections"][-1]["base"] = {"kind": "secciones", "file": "x", "municipalities": 2, "sections": 3,
                                            "votes": 900, "left": 99, "municipal": 1000, "off": ["01002"]}
        msg = self.levels(off)[-1][1]
        self.assertIn("not the 1,000 of their municipalities", msg)
        self.assertIn("sections of 1 municipalities do not add up", msg)


class VoteShareTest(unittest.TestCase):
    """The vote-share lens (E590-E592) on BuildTest's two elections: 2023, 01001 votes A 400, B 200 (blank 10) and 01002
    B-L 300 (counting with B), C 100; nationally B 500, A 400, C 100 of a valid vote of 1,010."""

    def test_options_are_the_lists_with_enough_vote_then_the_blocs_then_the_rest(self):
        made = BuildTest().made()
        opts = made["doc"]["elections"][-1]["options"]
        self.assertEqual([(o["key"], o["kind"], o.get("view")) for o in opts],
                         [("B", "list", None), ("A", "list", None), ("C", "list", None),
                          ("bloc:izquierda", "bloc", "territorial"), ("bloc:derecha", "bloc", "territorial"),
                          ("bloc:territorial", "bloc", "territorial"), ("familia:izquierda", "bloc", "familia"),
                          ("familia:derecha", "bloc", "familia"), ("familia:centro", "bloc", "familia"),
                          ("otros", "other", None)])
        b, a, c = round(500 / 1010, 4), round(400 / 1010, 4), round(100 / 1010, 4)
        self.assertEqual([o["share"] for o in opts], [b, a, c, b, a, c, b, a, c, 0])
        self.assertEqual(made["doc"]["elections"][-1]["bloc_votes"], {"territorial": 1000, "familia": 1000})
        # A list says its bloc in each view, so the panel can show where it goes when the view changes (E612).
        self.assertEqual([o["blocs"] for o in opts[:3]],
                         [{"territorial": "bloc:izquierda", "familia": "familia:izquierda"},
                          {"territorial": "bloc:derecha", "familia": "familia:derecha"},
                          {"territorial": "bloc:territorial", "familia": "familia:centro"}])
        lost = BuildTest().made(blocs={view: {**b, "C": E.NO_BLOC} for view, b in BLOCS.items()})
        self.assertEqual(lost["doc"]["elections"][-1]["options"][2]["blocs"], {})

    def test_the_familia_view_names_and_colours_its_blocs(self):
        made = BuildTest().made()
        voto = made["doc"]["voto"]
        self.assertEqual([v["id"] for v in voto["views"]], ["territorial", "familia"])
        self.assertEqual([(b["key"], b["view"]) for b in voto["blocs"]][3:5],
                         [("bloc:territorial", "territorial"), ("familia:izquierda", "familia")])
        names = {b["key"]: b["name"] for b in voto["blocs"]}
        self.assertEqual(names["familia:centro"]["es"], "Centro (por familia europea)")
        self.assertEqual(names["familia:sin"]["es"], "Nacionalistas y regionalistas sin familia europea")
        short = {b["key"]: b["short"]["es"] for b in voto["blocs"]}
        self.assertEqual((short["familia:centro"], short["familia:sin"], short["bloc:territorial"]),
                         ("Centro", "Sin familia europea", "Nacionalistas y regionalistas"))
        self.assertEqual(made["styles"]["familia:centro"]["color"], E.BLOC_COLORS["centro"])
        self.assertEqual(made["styles"]["bloc:territorial"]["color"], E.BLOC_COLORS["territorial"])
        self.assertEqual(E.option_name({"kind": "bloc", "view": "familia", "bloc": "izquierda"}, [], []),
                         E.FAMILY_NAMES["izquierda"])
        sin = BuildTest().made(blocs={**BLOCS, "familia": {**BLOCS["familia"], "C": "sin"}})
        self.assertEqual(sin["styles"]["familia:sin"]["color"], E.VIEW_COLORS["familia"]["sin"])
        self.assertNotIn("familia:centro", sin["styles"])

    def test_a_view_that_loses_a_party_s_votes_fails_the_build(self):
        lost = {**BLOCS, "familia": {**BLOCS["familia"], "C": E.NO_BLOC}}
        with self.assertRaisesRegex(ValueError, r"2023-07: in X \(01002\) the views of the blocs hold different"):
            BuildTest().made(data={"elections": [BuildTest().data()["elections"][1]]}, blocs=lost)

    def test_a_list_below_both_thresholds_goes_to_the_rest(self):
        data = BuildTest().data()
        data["elections"][1]["municipalities"]["01001"]["votes"] = {"h1": 9000, "h2": 900, "h3": 20}
        data["elections"][1]["municipalities"]["01002"]["votes"] = {"h1": 8000, "h2": 1000, "h3": 80}
        opts = BuildTest().made(data)["doc"]["elections"][-1]["options"]
        self.assertEqual([o["key"] for o in opts if o["kind"] == "list"], ["A", "B"])  # C: 0.5 % of Spain, 0.9 % of 01
        self.assertEqual(opts[-1], {"key": "otros", "kind": "other", "share": round(100 / 19000, 4)})

    def test_a_province_is_enough(self):
        data = BuildTest().data()
        data["elections"][1]["municipalities"] = {"01001": muni(1000, {"h1": 9000, "h2": 900}),
                                                  "02001": muni(1000, {"h1": 200, "h3": 30})}
        lists = election_lists_keys(BuildTest().made(data))
        self.assertIn("C", lists)  # 0.3 % of Spain, 13 % of province 02

    def test_a_kept_list_without_a_party_row_fails(self):
        data = BuildTest().data()
        data["elections"][1]["municipalities"]["01002"]["votes"] = {"h4": 50, "h3": 300}
        with self.assertRaisesRegex(ValueError, "an option of the vote-share lens"):
            BuildTest().made(data)

    def test_shares_per_hex_in_permille(self):
        made = BuildTest().made()
        e = made["elections"][-1]
        # hex 0: all 01001 (A 400, B 200, blank 10 of 610 valid) × 300/400 of it
        self.assertEqual([a[0] for a in e["shares"][:3]], [round(1000 * 200 / 610), round(1000 * 400 / 610), 0])
        self.assertEqual(e["shares"][-1], [0, 0, 0, None])  # no others; hex 3 has nobody
        self.assertEqual(e["shares"][3], e["shares"][0])  # the left bloc is B alone
        self.assertEqual(made["shares"]["2023-07"]["shares"][0], e["shares"][0][:3])

    def test_the_lens_shows_the_latest_election_s_first_option_with_its_style(self):
        made = BuildTest().made()
        lens = {l["id"]: l for l in E.lens_set(made, 2025)}["voto"]
        e = made["elections"][-1]
        self.assertEqual(lens["option"], "B")
        self.assertEqual(lens["values"], [None if v is None else v / 1000 for v in e["shares"][0]])
        self.assertEqual(lens["ramp"], E.share_ramp("#EF1C27"))
        self.assertEqual(lens["domain"], made["styles"]["B"]["domain"])
        self.assertEqual(lens["national"], round(500 / 1010, 4))
        self.assertEqual(lens["domain"][0], 0)

    def test_blocs_must_cover_every_party_row(self):
        with self.assertRaisesRegex(ValueError, "missing \\['C'\\]"):
            E.load_blocs(PARTIES, write_csv("clave,bloque,criterio\nA,derecha,x\nB,izquierda,y\n"))
        with self.assertRaisesRegex(ValueError, "bad row"):
            E.load_blocs(PARTIES, write_csv("clave,bloque,criterio\nA,arriba,x\nB,izquierda,y\nC,centro,z\n"))
        with self.assertRaisesRegex(ValueError, "needs its blocs"):
            BuildTest().made(blocs=None)

    def test_a_territorial_row_needs_its_family_and_only_it_has_one(self):
        head = "clave,bloque,criterio,familia,criterio_familia,fuente_familia\nA,derecha,x,,,\nB,ninguno,y,,,\n"
        good = E.load_blocs(PARTIES, write_csv(head + "C,territorial,z,sin,w,https://efaparty.eu/x\n"))
        self.assertEqual(good, {"territorial": {"A": "derecha", "B": "ninguno", "C": "territorial"},
                                "familia": {"A": "derecha", "B": "ninguno", "C": "sin"}})
        for row, msg in (("C,territorial,z,,,", "needs its familia"), ("C,territorial,z,centro,w,", "needs its familia"),
                         ("C,territorial,z,centro,,u", "needs its familia"),
                         ("C,territorial,z,arriba,w,u", "needs its familia"),
                         ("C,territorial,z,territorial,w,u", "needs its familia")):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, msg):
                E.load_blocs(PARTIES, write_csv(head + row + "\n"))
        with self.assertRaisesRegex(ValueError, "'A' is not territorial"):
            E.load_blocs(PARTIES, write_csv(head.replace("A,derecha,x,,,", "A,derecha,x,centro,,") +
                                            "C,territorial,z,sin,w,u\n"))

    def test_the_real_blocs_cover_the_real_party_table(self):
        parties = E.load_parties()
        blocs = E.load_blocs(parties)["territorial"]
        self.assertEqual(set(blocs), {p["clave"] for p in parties})
        self.assertEqual(blocs["PSOE"], "izquierda")
        self.assertEqual(blocs["PP"], "derecha")
        self.assertEqual(blocs["Cs"], "centro")
        self.assertEqual(blocs["BNG"], "territorial")
        self.assertEqual(blocs["PACMA"], E.NO_BLOC)

    def test_the_real_table_by_european_family(self):
        """E611: a territorial party by its European family (the EP group of its MEPs or its European party, then
        ParlGov), the rest as in the territorial view."""
        parties = E.load_parties()
        blocs = E.load_blocs(parties)
        t, f = blocs["territorial"], blocs["familia"]
        expected = {"ERC": "izquierda", "EH Bildu": "izquierda", "BNG": "izquierda", "PNV": "centro", "CiU": "centro",
                    "CC": "centro", "HB": "sin", "JxCAT-JUNTS": "derecha", "U.P.N.": "derecha", "PRC": "sin",
                    "CHA": "sin", "NC-bc": "sin", "PAR": "izquierda"}
        self.assertEqual({k: f[k] for k in expected}, expected)
        self.assertEqual({k: t[k] for k in expected}, dict.fromkeys(expected, "territorial"))
        self.assertEqual((t["PACMA"], f["PACMA"]), (E.NO_BLOC, E.NO_BLOC))
        self.assertEqual((t["PSOE"], f["PSOE"]), ("izquierda", "izquierda"))
        self.assertEqual({k for k, b in t.items() if b != f[k]}, {k for k, b in t.items() if b == "territorial"})

    def test_every_family_source_is_one_the_rule_cites(self):
        """E611: EP MEP records, the EFA list and ParlGov decide; Wikipedia only documents a party's history (a rename,
        a joint list), so a row never rests on it alone."""
        rows = family_rows()
        self.assertEqual(len(rows), sum(b == "territorial" for b in E.load_blocs(E.load_parties())["territorial"].values()))
        for r in rows:
            urls = r["fuente_familia"].split(";")
            for url in urls:
                with self.subTest(clave=r["clave"], url=url):
                    self.assertTrue(url.startswith(FAMILY_SOURCES + (WIKIPEDIA,)), url)
            with self.subTest(clave=r["clave"]):
                self.assertTrue(any(u.startswith(FAMILY_SOURCES) for u in urls), urls)

    def test_the_mep_claims_hold_in_the_ep_table(self):
        """eurodiputados_pe.csv (pipeline/sources/es/tools/eurodiputados_pe.py) is the EP's records of Spain's MEPs:
        every MEP a row cites is in it, and a row that says no MEP was elected under its name has no `partido` label
        equal to its clave there."""
        import csv
        with open(MEP_TABLE, encoding="utf-8") as f:
            meps = list(csv.DictReader(l for l in f if not l.startswith("#")))
        ids = {m["eurodiputado"] for m in meps}
        labels = {m["etiqueta"].casefold() for m in meps if m["tipo"] == "partido"}
        self.assertGreater(len(ids), 300)
        for r in family_rows():
            with self.subTest(clave=r["clave"]):
                cited = [u[len(EP_MEP) + 1:].split("?")[0] for u in r["fuente_familia"].split(";")
                         if u.startswith(EP_MEP + "/")]
                self.assertLessEqual(set(cited), ids)
                if "ningún eurodiputado con sus siglas" in r["criterio_familia"] and r["clave"] not in LABEL_CLASHES:
                    self.assertNotIn(r["clave"].casefold(), labels)
        # The clashes are other parties' labels: Coalición por Europa (CEU) is CiU's 2009 and 2014 list.
        self.assertEqual({m["eurodiputado"] for m in meps if m["etiqueta"] in LABEL_CLASHES}, {"97203", "111018"})

    def test_the_decisions_annex_is_the_table(self):
        """DECISIONS.md's annex to E611 is bloques.csv's territorial rows, one source of truth: a row changed in one
        place and not in the other fails here, with the table as it should be."""
        text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
        start = text.index(ANNEX)
        table = [l for l in text[start:].splitlines() if l.startswith("| ")][1:]
        expected = [annex_row(r) for r in family_rows()]
        self.assertEqual(table, expected, "\n" + "\n".join(expected))

    def test_a_share_ramp_runs_from_the_base_to_a_tint_of_the_colour(self):
        self.assertEqual(E.mix("#000000", "#ffffff", 0.5), "#808080")
        ramp = E.share_ramp("#EF1C27")
        self.assertEqual((ramp[0], ramp[3], len(ramp)), (E.SHARE_BASE, "#EF1C27", 5))


class SectionTest(unittest.TestCase):
    """2023 by section (E594): 01001 on hexes 0 and 1 (AggregateTest's weights) in two sections, 0100101001 wholly on
    hex 1 and 0100101002 on hexes 0 and 2 (hex 2 is not 01001's, so all of it goes to hex 0)."""

    MESAS = {"id": "2023-07", "file": "02202307_MESA.zip", "sections": {
        "0100101001": {"census": 400, "blank": 10, "null": 5, "votes": {"h1": 100, "h2": 200}},
        "0100101002": {"census": 600, "blank": 0, "null": 0, "votes": {"h1": 300}},
        "0100201001": {"census": 800, "blank": 0, "null": 0, "votes": {"l2": 300, "h3": 99}}}}
    CELLS = {"0100101001": {1: 1.0}, "0100101002": {0: 0.5, 2: 0.5}, "0100201001": {1: 0.2, 2: 0.8}}

    def made(self):
        return BuildTest().made(sections={"mesas": self.MESAS, "cells": self.CELLS})

    def test_sections_that_add_up_place_their_votes_where_they_are(self):
        made = self.made()
        e = made["elections"][-1]
        self.assertEqual(e["base"]["kind"], "secciones")
        self.assertEqual(e["base"]["off"], ["01002"])  # its sections have 99 votes for C, the file 100
        # 01001: section 1 (A 100, B 200) on hex 1, section 2 (A 300) on hex 0; nothing left to spread
        votes = made_votes(BuildTest(), self.MESAS, self.CELLS)
        self.assertEqual(votes[:3], [300.0, 100.0, 0.0])  # A: section 2 on hex 0, section 1 on hex 1
        self.assertEqual((e["base"]["municipalities"], e["base"]["sections"], e["base"]["left"]), (1, 2, 0))
        self.assertEqual(e["base"]["votes"] + e["base"]["left"], e["base"]["municipal"])

    def test_the_other_elections_stay_by_municipality(self):
        self.assertEqual(self.made()["elections"][0]["base"], {"kind": "municipios"})

    def test_section_totals_match_the_municipal_file_or_are_left_out(self):
        result = election("2023-07", BuildTest().data()["elections"][1]["municipalities"])
        totals, off = E.section_totals(self.MESAS, result)
        self.assertEqual(list(totals), ["01001"])
        self.assertEqual(off, {"municipalities": ["01002"]})
        self.assertEqual(totals["01001"][0][1]["voters"], 315)


def made_votes(build, mesas, cells):
    """The 2023 votes by list on each hex, by section."""
    data = build.data()
    result = E.aliased(data["elections"][1])
    made_units = E.units(E.reported(result), build.COUNTIES, [], result["date"])
    lists, list_of = E.election_lists(result, E.party_index(PARTIES))
    totals, _ = E.section_totals(mesas, result)
    agg = E.aggregate(result, made_units, build.COUNTIES, build.WEIGHTS, list_of, {"totals": totals, "cells": cells})
    E.conserved(agg, "2023-07")
    return [round(sum(v for k, v in (c or {}).items() if lists[k]["siglas"] == "A."), 6) for c in agg["cells"]["votes"]]


ANNEX = "## Anexo E611"
# The sources the E611 rule cites: the European Parliament's MEP records, the European Free Alliance's members and
# ParlGov 2024 (doi:10.7910/DVN/2VZ5ZC).
EP_MEP = "https://data.europarl.europa.eu/api/v2/meps"
EFA = "https://efaparty.eu/who-we-are/members"
PARLGOV = "https://doi.org/10.7910/DVN/2VZ5ZC"
FAMILY_SOURCES = (EP_MEP, EFA, PARLGOV)
WIKIPEDIA = "https://es.wikipedia.org/wiki/"
MEP_TABLE = E.DATA / "eurodiputados_pe.csv"
# Claves of bloques.csv that are some other party's label in the EP's records: CEU, Partido Ceuta Unida here, is the
# Coalición por Europa there.
LABEL_CLASHES = {"CEU"}


def family_rows():
    import csv
    with open(E.BLOCS, encoding="utf-8") as f:
        return [r for r in csv.DictReader(l for l in f if not l.startswith("#")) if r["bloque"] == "territorial"]


def annex_row(r):
    """A territorial row of bloques.csv as DECISIONS.md's annex writes it: clave, family, why, the sources as links."""
    def link(url):
        if url.startswith(EP_MEP + "?"):
            return f"[PE, eurodiputados de España]({url})"
        if url.startswith(EP_MEP + "/"):
            return f"[PE {url[len(EP_MEP) + 1:].split('?')[0]}]({url})"
        if url.startswith(WIKIPEDIA):
            return f"[Wikipedia]({url})"
        return f"[{'EFA' if url == EFA else 'ParlGov'}]({url})"
    links = ", ".join(link(u) for u in r["fuente_familia"].split(";"))
    return f"| {r['clave']} | {r['familia']} | {r['criterio_familia']} | {links} |"


def election_lists_keys(made):
    return [o["key"] for o in made["doc"]["elections"][-1]["options"] if o["kind"] == "list"]


def write_csv(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return Path(f.name)


if __name__ == "__main__":
    unittest.main()
