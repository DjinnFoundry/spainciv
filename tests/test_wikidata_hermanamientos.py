"""The twinnings of Spanish municipalities from Wikidata (pipeline/sources/es/wikidata_hermanamientos.py), on rows
trimmed from the answers of 2026-12-04: every statement of Córdoba, Las Palmas de Gran Canaria, Granada, Valdés
(through its village Luarca), Aranda de Duero and the province of Albacete, Barcelona's with Tel Aviv and Cádiz's
with Las Palmas, Villa Cisneros and El Aaiún, with their partners' names, points and countries. The fake query
service answers `places` and `countries` with the fixture rows of the partners in the query's VALUES, so the values
each query is built from are what is tested. Hand-made rows test the rules the fixture does not reach (a deprecated
statement, a normal country beside a preferred one, the label fallbacks)."""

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
        return [b for b in answers[step] if H.qid(b["s"]["value"]) in values]
    return ask, asked


def row(**kw):
    """A SPARQL binding: each keyword's value under "value", entities and ranks as URIs."""
    uri = {"m": E, "p": E, "s": E, "c": E, "rank": RANK}
    return {k: {"value": uri.get(k, "") + v} for k, v in kw.items()}


class GatherTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask, cls.asked = fake_service()
        cls.g = H.gather(ask, TODAY)
        cls.pairs = {(link["ine"], link["partner"]): link for link in cls.g["links"]}

    def test_the_steps_in_order(self):
        order = [s for k, s in enumerate(self.asked) if not k or self.asked[k - 1] != s]
        self.assertEqual(order, ["out", "in", "places", "countries"])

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
        self.assertEqual(self.g["counts"]["ended"], 2)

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

    def test_label_fallbacks(self):
        self.assertEqual(H.named({"es": None, "en": "Bukhara", "mul": "Buxoro"}), {"es": "Buxoro", "en": "Bukhara"})
        self.assertEqual(H.named({"es": "Bujará", "en": None, "mul": None}), {"es": "Bujará", "en": "Bujará"})
        self.assertIsNone(H.named({"es": None, "en": None, "mul": None}))


if __name__ == "__main__":
    unittest.main()
