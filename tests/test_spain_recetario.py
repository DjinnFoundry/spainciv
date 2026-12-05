"""The recetario's builder (pipeline/build/spain_recetario.py; DECISIONS E520-E523): how an ingredient resolves to the
products of the land (ROOTS, taxa that must agree, materials together, classes that must agree, the pantry), which
items count as Spanish, what a comarca stands out in, the sea, and what check() refuses; on the real interims, that
the staple food of every product resolves to it and how few recipes a first city finds."""

import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.build import spain_recetario as R
from pipeline.core.hexgrid import HexGrid, land_cells
from pipeline.core.store import read_web
from pipeline.countries import COUNTRIES


INTERIM = COUNTRIES["es"].interim_dir / "wikidata_recetas.json"
WEB = COUNTRIES["es"].web_data_dir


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
    "Q20634": ["Q30046"], "Q30046": ["Q1378990"], "Q191019": ["Q17302499"],  # V. vinifera subsp. vinifera, V. vinifera, Vitis
    "Q13187": ["Q13099531"],  # Cocos nucifera → Cocoseae: nothing in ROOTS
    "Q787": ["Q58697"],  # pig → Sus scrofa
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
    "Q10978": ent("uva", "grape", P1582=["Q20634", "Q30046", "Q191019"]),
    "Q3320037": ent("fruto seco", "nut"),
    "Q3342808": ent("coco", "coconut", P1582=["Q13187"], P279=["Q3320037"]),  # a nut by class, a palm by taxon
    "Q503": ent("plátano", "banana", P1582=["Q8666090", "Q75195775"]),  # Musa, and «banana tree», no taxon
    "Q15260613": ent("huevo de gallina", "chicken egg", P1582=["Q780"]),
    "Q10988133": ent("leche de vaca", "cow's milk", P1582=["Q830"]),
    "Q7802": ent("pan", "bread", P186=["Q8495", "Q15260613"], P31=["Q19861951"]),  # a type of food
    "Q10943": ent("queso", "cheese", P186=["Q8495", "Q10988133"], P31=["Q19861951"]),
    "Q2255703": ent("rabo de cerdo", "pig's tail", P186=["Q98058768"], P1582=["Q787"]),
    "Q98058768": ent(None, "pig's tail", P279=["Q13415392"]),
}


def resolve(q):
    return set(R.resolve(q, ENTS, TREE))


def graph_of(recipes, kinds=None, origin=None, in_spain=("Q29",), **extra):
    """A wikidata_recetas graph of ENTS (and `extra` entities) with these recipes, all from Spain unless `origin`
    says otherwise."""
    return {"entities": {**ENTS, **extra}, "taxa": TREE, "food": ["Q11002", "Q8495"], "recipes": recipes,
            "kinds": kinds or {}, "registered": {}, "origin": origin if origin is not None else {q: ["Q29"] for q in recipes},
            "in_spain": list(in_spain)}


class ResolveTest(unittest.TestCase):
    def test_roots(self):
        self.assertEqual(resolve("Q37083"), {"olivar"})
        self.assertEqual(resolve("Q11575"), {"maiz"})  # a ROOTS taxon as an ingredient

    def test_the_taxa_must_agree(self):
        self.assertEqual(resolve("Q93189"), set())  # fish and birds: the pantry
        self.assertEqual(resolve("Q100"), {"aves"})
        self.assertEqual(resolve("Q8495"), set())  # milk of no stated species
        self.assertEqual(resolve("Q10978"), {"vinedo"})  # the grape: the subspecies, the species and the genus agree

    def test_taxa_decide_alone(self):
        # Coconut's palm is in no census line: its «nut» class does not make it an almond orchard.
        self.assertEqual(resolve("Q3342808"), set())
        self.assertEqual(resolve("Q3320037"), {"frutos_secos"})

    def test_a_p1582_value_that_is_no_taxon_is_left_out(self):
        self.assertEqual(resolve("Q503"), {"subtropicales"})

    def test_a_type_of_food_does_not_lend_its_materials(self):
        # Wikidata lists hen's egg and milk among bread's materials, and cow's milk among cheese's: true of some breads
        # and cheeses, not of the one in a gazpacho or a flaó.
        self.assertEqual(resolve("Q7802"), set())
        self.assertEqual(resolve("Q10943"), set())
        self.assertEqual(resolve("Q10988133"), {"vacas"})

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
        graph = graph_of(["Q113", "Q103"], kinds={"Q103": ["sweet", "dish"]})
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
        graph = graph_of(["Q114", "Q115"], Q114=ent("sobao", "sobao", P186=["Q11002"]), Q115=ent(P186=["Q93165"]))
        recs, outside = R.recipes(graph, {}, {}, Counter())
        self.assertEqual(recs, [])
        self.assertEqual([(o["qid"], o["reason"]) for o in outside], [("Q115", "no_label"), ("Q114", "unassigned")])

    def test_a_recipe_takes_its_own_taxa(self):
        # Rabo de cerdo: its only material is a «pig's tail» of no taxon, but the dish itself is a product of the pig.
        recs, outside = R.recipes(graph_of(["Q2255703"]), {}, {}, Counter())
        self.assertEqual((recs[0]["products"], outside), (["cerdos"], []))

    def test_a_protected_name_is_made_by_its_zone(self):
        graph = graph_of(["Q72305"], kinds={"Q72305": ["cheese"]},
                         Q72305=ent("queso manchego", "Manchego cheese", P186=["Q8495"]))
        recs, _ = R.recipes(graph, {}, {"Q72305": 7}, Counter())
        self.assertEqual((recs[0]["kind"], recs[0]["zone"], recs[0]["products"]), ("registered", 7, []))

    def test_only_spanish_items(self):
        # Spain or a region of it (Catalonia, Q5705) among the countries of origin, or none and a province's cuisine.
        origin = {"Q103": ["Q29", "Q142"], "Q113": ["Q142"], "Q114": ["Q5705"]}
        graph = graph_of(["Q103", "Q113", "Q114", "Q116", "Q117"], origin=origin, in_spain=["Q29", "Q5705"],
                         Q114=ent("pa amb tomàquet", None, P186=["Q101"]), Q116=ent("talo", None, P186=["Q11575"]),
                         Q117=ent("broa", None, P186=["Q11575"]))
        recs, _ = R.recipes(graph, {"Q113": ["17"], "Q116": ["31"]}, {}, Counter())
        self.assertEqual(sorted(r["qid"] for r in recs), ["Q103", "Q114", "Q116"])  # Q113 is French, Q117 unlisted

    def test_labels_fall_back(self):
        self.assertEqual(R.label(ent("paella", "paella")), "paella")
        self.assertEqual(R.label(ent("salmorejo", None)), "salmorejo")
        self.assertEqual(R.label(ent(None, "Sobao")), "Sobao")
        self.assertEqual(dict(R.label(ent("huevo", "egg"))), {"es": "huevo", "en": "egg"})
        self.assertEqual(dict(R.label(ent("caracoles", "snail as food"))), {"es": "caracoles", "en": "snail"})
        self.assertIsNone(R.label(ent()))


class LandTest(unittest.TestCase):
    @staticmethod
    def ha(**v):
        return {f"{k.replace('_', '.')} x": n for k, n in v.items()}

    def test_amounts_and_floors(self):
        amount, floor = R.amounts(self.ha(SAU=1000, **{"1_1_1_1": 60, "1_1_1_2": 40, "1_1_6": 50, "2_1": 30}),
                                  {"colmenas": {"heads": 500, "holdings": 9}, "porcino": {"heads": 20, "holdings": 10}})
        self.assertEqual((amount["SAU"], amount["trigo"], amount["hortalizas"]), (1000, 100, 80))  # lines add up
        self.assertEqual((amount["colmenas"], amount["cerdos"]), (500, 20))
        self.assertEqual(floor, {"trigo", "cerdos"})  # 100 ha, 10 holdings; vegetables and hives under the floors
        # "1.1.5.3. Tabaco" must not count as sunflower (1.1.5.3.1).
        self.assertEqual(R.amounts({"1.1.5.3. Tabaco": 500}, None)[0]["girasol"], 0)

    def test_what_a_comarca_stands_out_in(self):
        spain = {"SAU": 1000, "trigo": 100, "olivar": 100, "cerdos": 50}
        amount = {"SAU": 100, "trigo": 30, "olivar": 29, "cerdos": 40}
        self.assertEqual(R.comarca_products(amount, {"trigo", "olivar", "cerdos"}, spain), {"trigo", "cerdos"})  # 3×, 8×
        self.assertEqual(R.comarca_products(amount, {"olivar"}, spain), {"olivar"})  # none reaches 3×: the closest
        self.assertEqual(R.comarca_products(amount, set(), spain), set())
        many = {"SAU": 100, "trigo": 50, "olivar": 40, "cerdos": 40, "aves": 10}
        self.assertEqual(R.comarca_products(many, set(many) - {"SAU"}, {**spain, "aves": 10}),
                         {"aves", "cerdos", "trigo"})  # 10×, 8×, 5×; olives (4×) make a fourth
        self.assertEqual(R.comarca_products({**amount, "SAU": 0}, {"trigo"}, spain), set())
        self.assertEqual(R.spain_amounts([({"SAU": 1, "trigo": 2}, set()), ({"SAU": 3, "trigo": 0}, set())]),
                         {"SAU": 4, "trigo": 2})

    def test_the_sea(self):
        # Three rows of three: land on the left column, ocean in the middle row's right, a lake top right.
        grid = HexGrid(1.0, 3, 3)
        owner = [0, 0, -1, 0, 0, -1, 0, 0, 0]
        water = [0, 0, 3, 0, 0, 1, 0, 0, 0]
        coast = R.coast_cells(owner, water, grid)
        self.assertEqual(coast, {c for c in range(9) if owner[c] >= 0 and 5 in grid.neighbours(c)})
        self.assertNotIn(1, coast - {c for c in coast if 5 in grid.neighbours(c)})  # the lake is not the sea

    def test_masks(self):
        masks = R.cell_masks([0, 1, 2], {0: "a", 1: "b"}, {"a": {"olivar"}, "b": set()}, {0, 2})
        self.assertEqual(masks, [R.mask({"olivar", "mar"}), 0, R.mask({"mar"})])
        self.assertLess(max(1 << k for k in range(len(R.PRODUCTS))), 2 ** 31)  # safe for JS | and &


@unittest.skipUnless(INTERIM.exists() and (WEB / R.FILE).exists(), "no wikidata_recetas interim or recetario.json")
class RealDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        g = json.loads(INTERIM.read_text())["data"]
        cls.ents, cls.tree = g["entities"], g["taxa"]
        cls.doc = json.loads((WEB / R.FILE).read_text())

    def test_the_staple_of_every_product_resolves_to_it(self):
        # A taxon that drops out of ROOTS (the genus Vitis did, and the grape went to the pantry) fails here.
        staples = {"Q10978": "vinedo", "Q2249305": "trigo", "Q5090": "arroz", "Q61505177": "legumbres",
                   "Q21156930": "legumbres", "Q94787": "girasol", "Q25434": "aromaticas", "Q20638126": "hortalizas",
                   "Q93165": "olivar", "Q184357": "frutos_secos", "Q1093742": "citricos", "Q89": "pepita",
                   "Q196": "hueso", "Q503": "subtropicales", "Q10988133": "vacas", "Q2736146": "ovejas",
                   "Q1418287": "cabras", "Q191768": "cerdos", "Q15260613": "aves", "Q9394": "conejos",
                   "Q10987": "colmenas", "Q5141254": "mar"}
        got = {q: sorted(R.resolve(q, self.ents, self.tree)) for q in staples}
        self.assertEqual(got, {q: [p] for q, p in staples.items()})
        # Bread and generic cheese are pantry (types of food); pork ribs too, as Wikidata gives them no animal.
        for q in ("Q7802", "Q10943", "Q1526944"):
            self.assertEqual(R.resolve(q, self.ents, self.tree), frozenset(), q)

    def test_product_names_in_both_languages(self):
        # The recipes are Wikidata's labels (test_i18n leaves them out); the product names are ours, checked here.
        doc = read_web(WEB, R.FILE, ("es", "en"))
        self.assertEqual([dict(p["name"]) for p in doc["products"]], [dict(p["name"]) for p in R.PRODUCTS])
        self.assertEqual(self.doc["products"][R.BIT["aves"]]["name"], "aves de corral")

    def test_bread_asks_for_no_poultry(self):
        gazpacho = next(r for r in self.doc["recipes"] if r["name"] == "gazpacho")
        self.assertNotIn("aves", gazpacho["products"])
        self.assertEqual([i["products"] for i in gazpacho["ingredients"] if i["qid"] == "Q7802"], [[]])

    def test_a_first_city_finds_few(self):
        # E520's measure: the first ring (radius 1) of every tenth land hex, and the median of what it makes.
        world = json.loads((WEB / "world.json").read_text())
        grid = HexGrid(**world["grid"])
        cells = land_cells(world["owner"])  # the file's rows (A467)
        at = dict(zip(cells, self.doc["masks"]))
        bit = {p["id"]: k for k, p in enumerate(self.doc["products"])}
        need = [sum(1 << bit[p] for p in r["products"]) for r in self.doc["recipes"] if r["zone"] is None]
        counts = []
        for c in cells[::10]:
            m = at[c]
            for j in grid.neighbours(c):
                m |= at.get(j, 0)
            counts.append(sum(1 for n in need if not n & ~m))
        counts.sort()
        self.assertLessEqual(counts[len(counts) // 2], 15)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.grid = HexGrid(1.0, 3, 3)
        self.owner = [0, 0, -1, 0, 0, -1, 0, 0, 0]
        self.water = [0, 0, 3, 0, 0, 1, 0, 0, 0]
        self.cells = land_cells(self.owner)  # the file's rows (A467)
        coast = R.coast_cells(self.owner, self.water, self.grid)
        sea = R.mask({"mar"})
        self.labels = [[0] if c == 0 else None for c in range(9)]
        self.doc = {"masks": [sea if c in coast else 0 for c in self.cells],
                    "products": [{"id": p["id"]} for p in R.PRODUCTS],
                    "recipes": [{"qid": "Q1", "products": ["mar"], "zone": None}, {"qid": "Q2", "products": [], "zone": 0}]}

    def bad(self, **change):
        return R.problems({**self.doc, **change}, self.owner, self.water, self.grid, self.labels)

    def test_a_good_file_passes(self):
        self.assertEqual(self.bad(), [])

    def test_failures(self):
        self.assertTrue(self.bad(masks=self.doc["masks"][:-1]))
        self.assertTrue(self.bad(masks=self.doc["masks"] + [0]))  # a row more than the land hexes
        self.assertTrue(self.bad(masks=[1 << len(R.PRODUCTS)] + self.doc["masks"][1:]))
        self.assertTrue(self.bad(masks=[0] * len(self.doc["masks"])))  # the sea bits are gone
        sea = R.mask({"mar"})
        self.assertTrue(self.bad(masks=[sea] * len(self.doc["masks"])))  # the sea far from the coast
        inland = [sea if c in (0, *R.coast_cells(self.owner, self.water, self.grid)) else 0 for c in self.cells]
        self.assertTrue(self.bad(masks=inland))  # cell 0 lies in a protected area, which gives no product
        self.assertTrue(self.bad(recipes=[{"qid": "Q3", "products": [], "zone": None}]))
        self.assertTrue(self.bad(recipes=[{"qid": "Q4", "products": [], "zone": 5}]))  # a zone in no cell

    def test_a_missing_file_is_a_note(self):
        with TemporaryDirectory() as d:
            self.assertEqual(R.check(d), [])
            (Path(d) / "partida.json").write_text("{}")
            self.assertEqual([k for k, _ in R.check(d)], ["NOTE"])


if __name__ == "__main__":
    unittest.main()
