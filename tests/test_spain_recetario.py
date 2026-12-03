"""The recetario's builder (pipeline/build/spain_recetario.py; DECISIONS E520-E523): how an ingredient resolves to the
products of the land (ROOTS, taxa that must agree, materials together, classes that must agree, the pantry), the
census thresholds, the sea, the Ministry families that stand for one product, and what check() refuses."""

import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.build import spain_recetario as R
from pipeline.core.hexgrid import HexGrid
from pipeline.countries import COUNTRIES


CD = COUNTRIES["es"].interim_dir / "calidad_diferenciada.json"


def ent(es=None, en=None, **props):
    return {"es": es, "en": en, "mul": None, **{p: props.get(p, []) for p in ("P186", "P279", "P1582", "P171", "P31")}}


# A small graph with Wikidata's real QIDs where ROOTS reads them.
TREE = {
    "Q1380": ["Q201959"],  # Capsicum annuum → Capsicum (ROOTS: hortalizas)
    "Q23400": ["Q49391"],  # Allium sativum → Allium (hortalizas)
    "Q780": ["Q184774"],  # chicken → Gallus gallus (both aves)
    "Q5113": ["Q3239179"],  # birds → Ornithurae: nothing in ROOTS
    "Q2857311": ["Q310436"], "Q310436": ["Q184238"], "Q184238": ["Q127282"],  # trout → Salmo → Salmonidae → fish
    "Q9000": ["Q39918"], "Q39918": ["Q190545"],  # a marcona almond → Prunus dulcis → Prunus
}
ENTS = {
    "Q93189": ent("huevo", "egg as food", P1582=["Q152", "Q5113"]),  # the generic egg: fish and birds
    "Q100": ent("huevo de gallina", "chicken egg", P1582=["Q780"]),
    "Q101": ent("pimiento", "pepper", P1582=["Q1380"]),
    "Q93165": ent("aceite de oliva", "olive oil", P1582=["Q37083"]),
    "Q102": ent("ajo", "garlic", P1582=["Q23400"]),
    "Q103": ent("alioli", "aioli", P186=["Q93165", "Q102", "Q11002"]),
    "Q11002": ent("azúcar", "sugar"),
    "Q104": ent("trucha", "trout", P1582=["Q2857311"]),
    "Q105": ent("almendra marcona", "Marcona almond", P1582=["Q9000"]),
    "Q106": ent("salsa", "sauce", P279=["Q101", "Q107"]),  # one class that resolves, one that does not
    "Q107": ent("condimento", "condiment"),
    "Q108": ent("mezcla", "mix", P279=["Q101", "Q93165"]),  # classes that disagree
    "Q109": ent("a", "a", P186=["Q110"]), "Q110": ent("b", "b", P186=["Q111"]),
    "Q111": ent("c", "c", P186=["Q93165"]),  # olive oil three materials below Q109
    "Q8495": ent("leche", "milk", P1582=["Q7377"]),  # mammals: nothing in ROOTS
    "Q112": ent("hipoclorito de sodio", "sodium hypochlorite"),
    "Q113": ent("mazamorra", "mazamorra", P186=["Q11575", "Q112", "Q11002"]),
    "Q11575": ent("maíz", "maize", P171=["Q542456"]),
}


def resolve(q):
    return set(R.resolve(q, ENTS, TREE))


class ResolveTest(unittest.TestCase):
    def test_roots(self):
        self.assertEqual(resolve("Q37083"), {"olivar"})
        self.assertEqual(resolve("Q11575"), {"maiz"})  # a ROOTS taxon as an ingredient

    def test_the_taxa_must_agree(self):
        self.assertEqual(resolve("Q93189"), set())  # fish and birds: the pantry
        self.assertEqual(resolve("Q100"), {"aves"})
        self.assertEqual(resolve("Q8495"), set())  # milk of no stated species

    def test_the_p171_walk_takes_the_nearest(self):
        self.assertEqual(resolve("Q101"), {"hortalizas"})  # Capsicum annuum → Capsicum
        self.assertEqual(resolve("Q105"), {"frutos_secos"})  # Prunus dulcis before Prunus
        self.assertEqual(resolve("Q104"), set())  # Salmonidae stops the walk before the fish class

    def test_materials_add_up(self):
        self.assertEqual(resolve("Q103"), {"olivar", "hortalizas"})  # sugar is pantry and blocks nothing

    def test_materials_go_two_levels_down(self):
        self.assertEqual(resolve("Q110"), {"olivar"})
        self.assertEqual(resolve("Q109"), set())

    def test_classes_must_agree(self):
        self.assertEqual(resolve("Q106"), {"hortalizas"})
        self.assertEqual(resolve("Q108"), set())

    def test_non_food_materials_are_dropped_and_logged(self):
        graph = {"entities": {**ENTS, "Q113": ENTS["Q113"]}, "taxa": TREE, "food": ["Q11002"], "recipes": ["Q113", "Q103"],
                 "kinds": {"Q103": ["sweet", "dish"]}, "registered": {}}
        log = Counter()
        recs, outside = R.recipes(graph, {"Q103": ["03"]}, {}, log)
        maz = next(r for r in recs if r["qid"] == "Q113")
        self.assertEqual([i["qid"] for i in maz["ingredients"]], ["Q11575", "Q11002"])  # the hypochlorite is gone
        self.assertEqual(maz["products"], ["maiz"])
        self.assertEqual(list(log), ["hipoclorito de sodio (Q112) in mazamorra (Q113)"])
        ali = next(r for r in recs if r["qid"] == "Q103")
        self.assertEqual((ali["kind"], ali["products"], ali["provinces"]), ("sweet", ["hortalizas", "olivar"], ["03"]))
        self.assertEqual(outside, [])

    def test_an_item_with_only_pantry_goes_outside(self):
        graph = {"entities": {**ENTS, "Q114": ent("sobao", "sobao", P186=["Q11002"]), "Q115": ent(P186=["Q93165"])},
                 "taxa": TREE, "food": ["Q11002"], "recipes": ["Q114", "Q115"], "kinds": {}, "registered": {}}
        recs, outside = R.recipes(graph, {}, {}, Counter())
        self.assertEqual(recs, [])
        self.assertEqual([(o["qid"], o["reason"]) for o in outside], [("Q115", "no_label"), ("Q114", "pantry_only")])

    def test_a_protected_name_is_made_by_its_zone(self):
        graph = {"entities": {**ENTS, "Q72305": ent("queso manchego", "Manchego cheese", P186=["Q8495"])}, "taxa": TREE,
                 "food": ["Q8495"], "recipes": ["Q72305"], "kinds": {"Q72305": ["cheese"]}, "registered": {}}
        recs, _ = R.recipes(graph, {}, {"Q72305": 7}, Counter())
        self.assertEqual((recs[0]["kind"], recs[0]["zone"], recs[0]["products"]), ("registered", 7, []))

    def test_labels_fall_back(self):
        self.assertEqual(R.label(ent("paella", "paella")), "paella")
        self.assertEqual(R.label(ent("salmorejo", None)), "salmorejo")
        self.assertEqual(R.label(ent(None, "Sobao")), "Sobao")
        self.assertEqual(dict(R.label(ent("huevo", "egg"))), {"es": "huevo", "en": "egg"})
        self.assertIsNone(R.label(ent()))


class LandTest(unittest.TestCase):
    def test_thresholds(self):
        ha = lambda **v: {f"{k.replace('_', '.')} x": n for k, n in v.items()}
        self.assertEqual(R.comarca_products(ha(**{"1_3_7": 99}), None), set())
        self.assertEqual(R.comarca_products(ha(**{"1_3_7": 100}), None), {"olivar"})
        self.assertEqual(R.comarca_products(ha(**{"1_1_1_1": 60, "1_1_1_2": 40}), None), {"trigo"})  # lines add up
        self.assertEqual(R.comarca_products(ha(**{"1_1_6": 50, "2_1": 50}), None), {"hortalizas"})  # greenhouses too
        stock = lambda n: {"colmenas": {"heads": 500, "holdings": n, "ugt": 0}}
        self.assertEqual(R.comarca_products(None, stock(9)), set())
        self.assertEqual(R.comarca_products(None, stock(10)), {"colmenas"})

    def test_line_codes_do_not_overlap(self):
        # "1.1.5.3. Tabaco" must not count as sunflower (1.1.5.3.1).
        self.assertEqual(R.comarca_products({"1.1.5.3. Tabaco": 500}, None), set())
        self.assertEqual(R.comarca_products({"1.1.5.3.1 Girasol": 500}, None), {"girasol"})

    def test_the_sea(self):
        # Three rows of three: land on the left column, ocean in the middle row's right, a lake top right.
        grid = HexGrid(1.0, 3, 3)
        owner = [0, 0, -1, 0, 0, -1, 0, 0, 0]
        water = [0, 0, 3, 0, 0, 1, 0, 0, 0]
        coast = R.coast_cells(owner, water, grid)
        self.assertEqual(coast, {c for c in range(9) if owner[c] >= 0 and 5 in grid.neighbours(c)})
        self.assertNotIn(1, coast - {c for c in coast if 5 in grid.neighbours(c)})  # the lake is not the sea

    def test_masks(self):
        masks = R.cell_masks([0, 1, 2], {0: "a", 1: "b"}, {"a": {"olivar"}, "b": set()}, {2}, [[0], [0], None],
                             {0: {"vinedo"}})
        self.assertEqual(masks, [R.mask({"olivar", "vinedo"}), R.mask({"vinedo"}), R.mask({"mar"})])
        self.assertLess(max(1 << k for k in range(len(R.PRODUCTS))), 2 ** 31)  # safe for JS | and &


class FamilyTest(unittest.TestCase):
    def test_a_name_without_an_item_takes_a_single_product_family(self):
        names = [{"id": "E1", "family": "Vinos"}, {"id": "E2", "family": "Quesos y Mantequillas"},
                 {"id": "E3", "family": "Mieles"}, {"id": "E4", "family": "Aceites de Oliva Virgen"}]
        got = R.registered_products(names, {"E4": ["Q93165"]}, ENTS, TREE)
        self.assertEqual(got, {"E1": {"vinedo"}, "E2": set(), "E3": {"colmenas"}, "E4": {"olivar"}})

    @unittest.skipUnless(CD.exists(), "no calidad_diferenciada interim")
    def test_every_name_of_a_family_is_its_product(self):
        names = json.loads(CD.read_text())["data"]["names"]
        by = {}
        for n in names:
            by.setdefault(n["family"], []).append(n["name"].split(" (")[0])
        # Every name of each family FAMILY stands for, listed whole (wines apart: all 149 are wines by their EU type).
        self.assertEqual(sorted(by["Vinagres"]), ["Vinagre de Jerez", "Vinagre de Montilla-Moriles",
                                                  "Vinagre del Condado de Huelva"])
        self.assertEqual(sorted(by["Aceitunas"]), ["Aceituna de Mallorca", "Aloreña de Málaga"])
        self.assertEqual(sorted(by["Sidra"]), ["Sidra de Asturias o Sidra d'Asturies"])
        self.assertEqual(sorted(by["Jamones"]), ["Cerdo de Teruel", "Dehesa de Extremadura", "Guijuelo", "Jabugo",
                                                 "Jamón de Serón", "Jamón de Teruel", "Jamón de Trévelez",
                                                 "Los Pedroches", "Pernil Cerretà"])
        self.assertEqual(sorted(by["Mieles"]), ["Miel Villuercas-Ibores", "Miel de Asturias", "Miel de Galicia",
                                                "Miel de Granada", "Miel de Ibiza o Mel d'Eivissa", "Miel de La Alcarria",
                                                "Miel de Liébana", "Miel de Málaga", "Miel de Tenerife"])
        self.assertEqual(sorted(by["Legumbres"]), ["Alubia de Anguiano", "Alubia de La Bañeza-León", "Faba Asturiana",
                                                   "Faba de Lourenza", "Fesols de Santa Pau", "Garbanzo de Escacena",
                                                   "Garbanzo de Fuentesauco", "Judión de La Granja",
                                                   "Judías de El Barco de Ávila", "Lenteja Pardina de Tierra de Campos",
                                                   "Lenteja de La Armuña", "Mongeta del Ganxet"])
        self.assertEqual(sorted(by["Pescados, Moluscos, Crustáceos"]), [
            "Caballa de Andalucía", "Melva de Andalucía", "Mexillón de Galicia o Mejillón de Galicia",
            "Mojama de Barbate", "Mojama de Isla Cristina"])
        self.assertEqual(len(by["Aceites de Oliva Virgen"]), 36)  # olive oils by their family and EU class
        self.assertEqual({n["type"] for n in names if n["family"] == "Vinos"}, {"PDO Wine", "PGI Wine"})
        self.assertEqual(set(R.FAMILY), {"Vinos", "Vinagres", "Aceites de Oliva Virgen", "Aceitunas", "Legumbres",
                                         "Jamones", "Mieles", "Pescados, Moluscos, Crustáceos", "Sidra"})
        # The families left to Wikidata hold more than one product: «Patata de Galicia» is an Hortaliza in the Ministry
        # list, but potatoes are their own census line.
        self.assertIn("Patata de Galicia", by["Hortalizas"])
        self.assertNotIn("Hortalizas", R.FAMILY)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.grid = HexGrid(1.0, 3, 3)
        self.owner = [0, 0, -1, 0, 0, -1, 0, 0, 0]
        self.water = [0, 0, 3, 0, 0, 1, 0, 0, 0]
        cells = [c for c, o in enumerate(self.owner) if o >= 0]
        coast = R.coast_cells(self.owner, self.water, self.grid)
        sea = R.mask({"mar"})
        self.labels = [[0] if c == 0 else None for c in range(9)]
        self.doc = {"cells": cells, "masks": [sea if c in coast else 0 for c in cells],
                    "products": [{"id": p["id"]} for p in R.PRODUCTS],
                    "recipes": [{"qid": "Q1", "products": ["mar"], "zone": None}, {"qid": "Q2", "products": [], "zone": 0}]}

    def bad(self, **change):
        return R.problems({**self.doc, **change}, self.owner, self.water, self.grid, self.labels)

    def test_a_good_file_passes(self):
        self.assertEqual(self.bad(), [])

    def test_failures(self):
        self.assertTrue(self.bad(masks=self.doc["masks"][:-1]))
        self.assertTrue(self.bad(cells=self.doc["cells"][1:]))
        self.assertTrue(self.bad(masks=[1 << len(R.PRODUCTS)] + self.doc["masks"][1:]))
        self.assertTrue(self.bad(masks=[0] * len(self.doc["masks"])))  # the sea bits are gone
        sea = R.mask({"mar"})
        self.assertTrue(self.bad(masks=[sea] * len(self.doc["masks"])))  # the sea far from the coast and from any area
        zoned = [sea if c in (0, *R.coast_cells(self.owner, self.water, self.grid)) else 0 for c in self.doc["cells"]]
        self.assertEqual(self.bad(masks=zoned), [])  # cell 0 lies in a protected area that gives the sea
        self.assertTrue(self.bad(recipes=[{"qid": "Q3", "products": [], "zone": None}]))
        self.assertTrue(self.bad(recipes=[{"qid": "Q4", "products": [], "zone": 5}]))  # a zone in no cell

    def test_a_missing_file_is_a_note(self):
        with TemporaryDirectory() as d:
            self.assertEqual(R.check(d), [])
            (Path(d) / "partida.json").write_text("{}")
            self.assertEqual([k for k, _ in R.check(d)], ["NOTE"])


if __name__ == "__main__":
    unittest.main()
