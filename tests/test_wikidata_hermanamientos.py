"""The twinnings of Spanish municipalities from Wikidata (pipeline/sources/es/wikidata_hermanamientos.py), on rows
trimmed from the answers of 2026-12-04: every statement of Córdoba, Las Palmas de Gran Canaria, Granada, Valdés
(through its village Luarca), Aranda de Duero and the province of Albacete, Barcelona's with Tel Aviv and Cádiz's
with Las Palmas, Villa Cisneros and El Aaiún, with their partners' names, points and countries. The fake query
service answers `places` and `countries` with the fixture rows of the partners in the query's VALUES, so the values
each query is built from are what is tested. Hand-made rows test the rules the fixture does not reach (a deprecated
statement, a normal country beside a preferred one, the label fallbacks, a pact signed again, a pact recorded on a city
and on its municipality, two namesakes, a partner in Spain without an INE code)."""

import json
import re
import unittest
from pathlib import Path

from pipeline.sources.es import wikidata_hermanamientos as H

FIXTURE = Path(__file__).parent / "fixtures" / "wikidata_hermanamientos" / "answers.json"
TODAY = "2026-12-04"
RANK = "http://wikiba.se/ontology#"
E = "http://www.wikidata.org/entity/"


def fake_service():
    answers = json.loads(FIXTURE.read_text())
    asked = []

    def ask(step, sparql):
        asked.append(step)
        if step in ("out", "in"):
            return answers[step]
        values = set(re.findall(r"wd:(Q\d+)", sparql.split("}")[0]))
        return [b for b in answers.get(step, []) if H.qid(b["s"]["value"]) in values]
    return ask, asked


def row(**kw):
    """A SPARQL binding: each keyword's value under "value", entities and ranks as URIs."""
    uri = {"m": E, "p": E, "s": E, "c": E, "o": E, "r": E, "rank": RANK}
    return {k: {"value": uri.get(k, "") + v} for k, v in kw.items()}


class GatherTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask, cls.asked = fake_service()
        cls.g = H.gather(ask, TODAY)
        cls.pairs = {(link["ine"], link["partner"]): link for link in cls.g["links"]}

    def test_the_steps_in_order(self):
        order = [s for k, s in enumerate(self.asked) if not k or self.asked[k - 1] != s]
        # the fixture has no partner in Spain without a code and no two partners of a town whose names overlap
        self.assertEqual(order, ["out", "in", "places", "countries"])
        self.assertEqual((self.g["merged"], self.g["counts"]["merged"]), ([], 0))

    def test_both_sides_count_once_each(self):
        self.assertEqual(len(self.pairs), len(self.g["links"]))  # one link per municipality and partner
        self.assertEqual(self.pairs[("14021", "Q4361")]["from"], ["out"])  # Curitiba: only on Córdoba's item
        self.assertEqual(self.pairs[("14021", "Q131575588")]["from"], ["in"])  # Saint-Denis: only on its own
        self.assertEqual(self.pairs[("14021", "Q44210")]["from"], ["in", "out"])
        self.assertEqual(self.pairs[("14021", "Q44210")]["start"], 1969)  # Córdoba (Argentina), P580

    def test_a_spanish_pair_is_a_link_of_each_town(self):
        self.assertIn(("11012", "Q11974"), self.pairs)  # Cádiz → Las Palmas
        self.assertIn(("35016", "Q15682"), self.pairs)  # Las Palmas → Cádiz
        self.assertEqual(self.g["places"]["Q15682"]["ine"], "11012")

    def test_ended_pacts_are_left_out_whichever_side_ends_them(self):
        self.assertNotIn(("14021", "Q160506"), self.pairs)  # Córdoba-Saint-Denis, ended 2024
        self.assertNotIn(("08019", "Q33935"), self.pairs)  # Barcelona-Tel Aviv, ended 2023 on both items
        self.assertEqual(self.g["counts"]["ended_pairs"], 2)

    def test_a_village_goes_to_its_municipality_and_a_province_is_left_out(self):
        luarca = self.pairs[("33034", "Q984872")]  # Luarca (33034090000), a village of Valdés
        self.assertEqual((luarca["local"], luarca["local_name"]), ("Q1872807", "Luarca"))
        self.assertFalse(any(ine == "02" for ine, _ in self.pairs))
        self.assertEqual(self.g["counts"]["provinces"], 1)
        # Aranda's pact is on an 11-digit item of the same name: the source keeps the name, spain_hermanados drops a
        # village name that is the municipality's
        self.assertEqual(self.pairs[("09018", "Q373475")]["local_name"], "Aranda de Duero")

    def test_countries_now(self):
        places = self.g["places"]
        # Villa Cisneros: the Spanish Sahara (to 1976) and Mauritania (to 1979) ended; Morocco and Western Sahara both
        # preferred, both kept
        self.assertEqual(places["Q345204"]["countries"], ["Q1028", "Q6250"])
        self.assertEqual(places["Q5776"]["countries"], ["Q219060"])  # Bethlehem: Palestine, preferred
        self.assertEqual(self.g["countries"]["Q6250"], {"es": "Sahara Occidental", "en": "Western Sahara"})

    def test_names_points_and_codes(self):
        p = self.g["places"]["Q2090"]
        self.assertEqual((p["es"], p["en"], p["ine"]), ("Núremberg", "Nuremberg", None))
        self.assertEqual(p["coord"], (11.0775, 49.45389))


class RulesTest(unittest.TestCase):
    def test_deprecated_statements_are_not_counted(self):
        stmts = H.statements([row(m="Q1", ine="28079", p="Q90", rank="DeprecatedRank"),
                              row(m="Q1", ine="28079", p="Q64", rank="NormalRank", start="1995-01-01T00:00:00Z")], "out")
        links, counts = H.pairs(stmts, TODAY)
        self.assertEqual([(x["partner"], x["start"]) for x in links], [("Q64", 1995)])
        self.assertEqual(counts["deprecated"], 1)

    def test_a_pact_signed_again_holds(self):
        ended = row(m="Q1", ine="28079", p="Q64", rank="NormalRank", start="1990-01-01T00:00:00Z", end="2000-01-01T00:00:00Z")
        again = row(m="Q1", ine="28079", p="Q64", rank="NormalRank", start="2010-01-01T00:00:00Z")
        undated = row(m="Q1", ine="28079", p="Q64", rank="NormalRank")
        links, counts = H.pairs(H.statements([ended, again], "out"), TODAY)
        self.assertEqual([(x["partner"], x["start"]) for x in links], [("Q64", 1990)])
        # an open statement with no start beside an ended one is the same pact, recorded without its end
        links, counts = H.pairs(H.statements([ended, undated], "out"), TODAY)
        self.assertEqual((links, counts["ended_pairs"], counts["rows"]), ([], 1, 2))

    def test_an_end_in_the_future_still_holds(self):
        stmts = H.statements([row(m="Q1", ine="28079", p="Q64", rank="NormalRank", end="2030-01-01T00:00:00Z")], "out")
        self.assertEqual(len(H.pairs(stmts, TODAY)[0]), 1)

    def test_preferred_countries_over_normal_and_ended_ones_dropped(self):
        rows = [row(s="Q7", c="Q1", rank="NormalRank", es="Uno"), row(s="Q7", c="Q2", rank="PreferredRank", es="Dos"),
                row(s="Q8", c="Q3", rank="NormalRank", end="1990-01-01T00:00:00Z", es="Tres"),
                row(s="Q8", c="Q4", rank="NormalRank", es="Cuatro"), row(s="Q8", c="Q5", rank="NormalRank", es="Cinco"),
                row(s="Q9", c="Q6", rank="DeprecatedRank")]
        where, names = H.countries_of(rows, TODAY)
        self.assertEqual(where, {"Q7": ["Q2"], "Q8": ["Q4", "Q5"]})
        self.assertEqual(names["Q4"], {"es": "Cuatro", "en": "Cuatro"})

    def test_a_city_and_its_municipality_are_one_twinning(self):
        # Huéscar with Kolding the municipality (Q21101, 1982) and Kolding the city in it (Q27119, from the other side);
        # and with Kolding in Kolding the river (an item in the same country that is no part of it): kept apart
        links = [{"ine": "18098", "partner": "Q21101", "start": 1982, "local": None, "local_name": None, "from": ["out"]},
                 {"ine": "18098", "partner": "Q27119", "start": 1985, "local": None, "local_name": None, "from": ["in"]},
                 {"ine": "18098", "partner": "Q900", "start": None, "local": None, "local_name": None, "from": ["out"]},
                 {"ine": "28079", "partner": "Q21101", "start": 1990, "local": None, "local_name": None, "from": ["out"]}]
        places = {"Q21101": {"es": "Kolding", "ine": None, "countries": ["Q35"]},
                  "Q27119": {"es": "Kolding", "ine": None, "countries": ["Q35"]},
                  "Q900": {"es": "Río Kolding", "ine": None, "countries": ["Q35"]}}
        self.assertEqual(H.overlapping(links, places), [("Q900", "Q21101"), ("Q900", "Q27119"), ("Q21101", "Q27119")])
        inside = H.inside_of([row(s="Q27119", o="Q21101"), row(s="Q27119", o="Q35"), row(s="Q21101", o="Q35")])
        merged, groups = H.merge(links, places, inside)
        self.assertEqual(groups, [["18098", "Q27119", "Q21101"]])  # the city, which lies in the municipality, stays
        got = {(x["ine"], x["partner"]): (x["start"], x["from"]) for x in merged}
        self.assertEqual(got, {("18098", "Q27119"): (1982, ["in", "out"]), ("18098", "Q900"): (None, ["out"]),
                               ("28079", "Q21101"): (1990, ["out"])})

    def test_a_partner_in_spain_without_a_code_is_asked_whether_it_is_a_settlement(self):
        answers = {"out": [row(m="Q2", ine="20030", p="Q12402224", rank="NormalRank")], "in": [],
                   "places": [row(s="Q12402224", es="Vilariño", coord="Point(-7.63751 42.19941)")],
                   "countries": [row(s="Q12402224", c="Q29", rank="NormalRank", es="España")],
                   "kinds": [{"s": {"value": E + "Q12402224"}, "ok": {"value": "true"}}]}
        asked = []

        def ask(step, sparql):
            asked.append((step, re.findall(r"wd:(Q\d+)", sparql.split("}")[0])))
            return answers.get(step, [])
        g = H.gather(ask, TODAY)
        self.assertEqual(g["places"]["Q12402224"]["settled"], True)
        self.assertIn(("kinds", ["Q12402224"]), asked)
        self.assertNotIn("parts", [step for step, _ in asked])

    def test_namesakes_and_their_regions(self):
        links = [{"ine": "41091", "partner": q, "start": None, "local": None, "local_name": None, "from": ["out"]}
                 for q in ("Q41819", "Q486472", "Q1")]
        places = {"Q41819": {"es": "Kansas City", "ine": None, "countries": ["Q30"]},
                  "Q486472": {"es": "Kansas City", "ine": None, "countries": ["Q30"]},
                  "Q1": {"es": "Kansas City", "ine": None, "countries": ["Q96"]}}
        self.assertEqual(H.namesakes(links, places), ["Q41819", "Q486472"])  # the one in Mexico is no namesake here
        regions = H.regions_of([row(s="Q41819", r="Q1581", es="Misuri", en="Missouri"),
                                row(s="Q486472", r="Q1558", es="Kansas", en="Kansas"),
                                row(s="Q486472", r="Q9", es="Otra", en="Other")])
        self.assertEqual(regions, {"Q41819": {"es": "Misuri", "en": "Missouri"}})  # one in two divisions: none

    def test_label_fallbacks(self):
        self.assertEqual(H.named({"es": None, "en": "Bukhara", "mul": "Buxoro"}), {"es": "Buxoro", "en": "Bukhara"})
        self.assertEqual(H.named({"es": "Bujará", "en": None, "mul": None}), {"es": "Bujará", "en": "Bujará"})
        self.assertIsNone(H.named({"es": None, "en": None, "mul": None}))


if __name__ == "__main__":
    unittest.main()
