"""The recetario's Wikidata graph (pipeline/sources/es/wikidata_recetas.py), on rows trimmed from the answers of
2026-12-03 and 2026-12-04 to those these tests read: paella, salmorejo, Queso Manchego (a protected name,
EUGI00000012963), Mazamorra (whose materials include sodium hypochlorite, and whose origin is Spain and Latin America),
chorizo (no material recorded) and the two eggs, with their materials, classes and taxa. The
fake query service answers each query with the fixture rows of its step whose subject is in its VALUES, so the order
of the queries and the values each one is built from are what is tested. The rules that read the graph are
spain_recetario's (tests/test_spain_recetario.py checks them there, and on this graph below)."""

import json
import re
import unittest
from collections import Counter
from pathlib import Path

from pipeline.build import spain_recetario as R
from pipeline.sources.es import wikidata_recetas as W

FIXTURE = Path(__file__).parent / "fixtures" / "wikidata_recetas" / "answers.json"
KEY = {"statements": "s", "registered": "id", "food": "item", "kinds": "item", "origin": "item"}


def fake_service():
    answers = json.loads(FIXTURE.read_text())
    asked = []

    def ask(step, sparql):
        asked.append(step)
        rows = answers[step]
        if step not in KEY:
            return rows
        values = set(re.findall(r"wd:(Q\d+)", sparql.split("}")[0])) or set(re.findall(r'"(EUGI\d+)"', sparql))
        return [b for b in rows if (W.qid(b[KEY[step]]["value"]) if step != "registered" else b["id"]["value"]) in values]
    return ask, asked


class GraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask, cls.asked = fake_service()
        cls.g = W.graph(ask, ["Q1635129", "Q23374"], ["EUGI00000012963", "EUGI00000000001"])

    def test_the_steps_in_order(self):
        order = [s for k, s in enumerate(self.asked) if not k or self.asked[k - 1] != s]
        self.assertEqual(order, ["spain", "registered", "statements", "taxa", "food", "kinds", "origin"])
        self.assertEqual(self.asked.count("statements"), W.ROUNDS + 1)  # one query per round: fewer than 200 values

    def test_recipes(self):
        # Spain's items with a material and the gastronomia_es items that have one: chorizo has none.
        self.assertEqual(self.g["spain"], ["Q72305", "Q212121", "Q1131897", "Q1635129"])
        self.assertEqual(self.g["recipes"], ["Q72305", "Q212121", "Q1131897", "Q1635129"])
        self.assertNotIn("Q23374", self.g["recipes"])
        self.assertEqual(self.g["registered"], {"EUGI00000012963": ["Q72305"]})

    def test_statements_and_labels(self):
        e = self.g["entities"]
        self.assertEqual((e["Q212121"]["es"], e["Q212121"]["en"]), ("paella", "paella"))
        self.assertIn("Q407204", e["Q1131897"]["P186"])  # sodium hypochlorite, as Wikidata has it
        self.assertEqual(e["Q15260613"]["P1582"], ["Q780"])  # hen's egg: chicken
        self.assertGreater(len(e["Q93189"]["P1582"]), 3)  # the generic egg: fish, birds, reptiles…
        self.assertEqual(e["Q23374"]["P186"], [])
        for q, x in e.items():
            for p in W.PROPS:
                self.assertEqual(x[p], sorted(x[p], key=lambda v: int(v[1:])), (q, p))

    def test_taxa_and_kinds(self):
        self.assertIn("Q184774", self.g["taxa"]["Q780"])  # chicken → Gallus gallus
        self.assertIn("cheese", self.g["kinds"]["Q72305"])
        self.assertIn("dish", self.g["kinds"]["Q212121"])

    def test_origin(self):
        self.assertEqual(self.g["origin"]["Q1131897"], ["Q29", "Q12585"])  # Spain and Latin America
        self.assertEqual(self.g["in_spain"], ["Q29"])

    def test_the_cache_name_follows_the_query(self):
        a, b = W.rel_path("statements", "SELECT 1"), W.rel_path("statements", "SELECT  1\n")
        self.assertEqual(a, b)  # whitespace does not count
        self.assertNotEqual(a, W.rel_path("statements", "SELECT 2"))
        self.assertTrue(a.startswith("statements/") and a.endswith(".json"))

    def test_the_rules_on_this_graph(self):
        g, log = self.g, Counter()
        recs, outside = R.recipes(g, {"Q1635129": ["14"]}, {"Q72305": 3}, log)
        by = {r["qid"]: r for r in recs}
        self.assertTrue(set(by["Q1635129"]["products"]) >= {"hortalizas", "olivar"})
        self.assertEqual(by["Q1635129"]["provinces"], ["14"])
        self.assertEqual(by["Q72305"]["kind"], "registered")
        self.assertEqual(by["Q72305"]["products"], ["ovejas"])  # sheep's milk → sheep
        self.assertIn("arroz", by["Q212121"]["products"])
        maz = by["Q1131897"]
        self.assertNotIn("Q407204", [i["qid"] for i in maz["ingredients"]])
        self.assertTrue(any("Q407204" in k for k in log))
        self.assertEqual(set(R.resolve("Q93189", g["entities"], g["taxa"])), set())  # the generic egg: pantry
        self.assertEqual(set(R.resolve("Q15260613", g["entities"], g["taxa"])), {"aves"})
        self.assertEqual(set(R.resolve("Q23374", g["entities"], g["taxa"])), set())  # chorizo: pantry
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
