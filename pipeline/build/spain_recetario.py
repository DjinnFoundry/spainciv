"""recetario.json: the products of every land hex and the Spanish recipes they make, for the recetario of «Tres
ciudades» (web/js/ext/game/recetario.js; DECISIONS A220-A223, E520-E523, F210, F211).

* **Products** (E520, game conventions): 23 products of the land, each a set of lines of the INE's Censo Agrario 2020
  (PRODUCTS). A hex has a crop when the agricultural comarca of its municipality (the rule of spain_crops and
  spain_livestock) has at least THRESHOLD_HA hectares of its lines, and a species when the comarca has at least
  THRESHOLD_HOLDINGS holdings with it. A hex inside the area of a protected name (the `food` lens) also has that name's
  products (`registered_products`), and a land hex next to the sea has "mar", a convention about access to a port.
  Each land hex's products are one int, bit k for PRODUCTS[k] (`masks`), so the browser only ORs and ANDs them.
* **Recipes** (E521, E522): the Spanish foods Wikidata records a material for (wikidata_recetas). Each ingredient
  resolves to the products of the land it comes from (`resolve`): a taxon or food class of ROOTS, else its taxa
  (P1582, then up the P171 tree), else its materials (P186), else its classes (P279); one that resolves to none is
  pantry (salt, sugar, generic milk), which never blocks a recipe. A recipe is made when the territory has all its
  products. One that is itself a protected name is made when its area covers a hex of the territory (`zone`, the
  index in the food lens). An item with no product and no area goes to `outside`, with a link to Wikidata, where it
  can be completed.

Wikidata is volunteer-edited: what it gets wrong is fixed there, never here. The build prints the materials dropped
for being neither food nor a taxon, and per community the recipes its whole territory would make.
"""

from __future__ import annotations

import json
from collections import Counter, deque
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, pick, tr
from ..core.store import load_interim, load_interim_payload, read_web, web_dir, write_web
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_OF
from . import lens_files
from .spain_livestock import comarca_cells
from .texts_es import vintage

SOURCES = ["wikidata_recetas", "gastronomia_es", "calidad_diferenciada", "ine_censo_cultivos", "ine_censo_agrario"]
REQUIRES = [*SOURCES, "_world", "lenses.json", "world.json"]
FILE = "recetario.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
THRESHOLD_HA = 100  # one lattice point of spain_crops: 1 km²
THRESHOLD_HOLDINGS = 10
DEPTH = 2  # levels of materials (P186) and classes (P279) below an ingredient
FOOD_LENS = "food"
SEA, COAST = 1, 2  # world.json water: ocean, coast

# The products, in bit order. `census`: the INE lines whose hectares add up (crops) or the species of the census's
# livestock table (livestock); `lens`: the map lens that shows it.
PRODUCTS = [
    {"id": "trigo", "name": tr("trigo", "wheat"), "emoji": "🌾", "kind": "crop", "census": ["1.1.1.1", "1.1.1.2"]},
    {"id": "maiz", "name": tr("maíz", "maize"), "emoji": "🌽", "kind": "crop", "census": ["1.1.1.6"]},
    {"id": "arroz", "name": tr("arroz", "rice"), "emoji": "🍚", "kind": "crop", "census": ["1.1.1.7"]},
    {"id": "legumbres", "name": tr("legumbres", "pulses"), "emoji": "🫘", "kind": "crop", "census": ["1.1.2"]},
    {"id": "patata", "name": tr("patata", "potatoes"), "emoji": "🥔", "kind": "crop", "census": ["1.1.3.1"]},
    {"id": "girasol", "name": tr("girasol", "sunflower"), "emoji": "🌻", "kind": "crop", "census": ["1.1.5.3.1"]},
    {"id": "aromaticas", "name": tr("aromáticas y especias", "herbs and spices"), "emoji": "🌿", "kind": "crop",
     "census": ["1.1.5.5"]},
    {"id": "hortalizas", "name": tr("hortalizas", "vegetables"), "emoji": "🍅", "kind": "crop",
     "census": ["1.1.6", "2.1"]},
    {"id": "olivar", "name": tr("olivar", "olive groves"), "emoji": "🫒", "kind": "crop", "census": ["1.3.7"]},
    {"id": "vinedo", "name": tr("viñedo", "vineyards"), "emoji": "🍇", "kind": "crop", "census": ["1.3.8"]},
    {"id": "frutos_secos", "name": tr("frutos secos", "nut trees"), "emoji": "🌰", "kind": "crop", "census": ["1.3.6"]},
    {"id": "citricos", "name": tr("cítricos", "citrus"), "emoji": "🍊", "kind": "crop", "census": ["1.3.1"]},
    {"id": "pepita", "name": tr("frutales de pepita", "pome fruit"), "emoji": "🍐", "kind": "crop",
     "census": ["1.3.2"]},
    {"id": "hueso", "name": tr("frutales de hueso", "stone fruit"), "emoji": "🍑", "kind": "crop", "census": ["1.3.3"]},
    {"id": "subtropicales", "name": tr("frutales subtropicales", "subtropical fruit"), "emoji": "🍌", "kind": "crop",
     "census": ["1.3.4"]},
    {"id": "vacas", "name": tr("vacas", "cattle"), "emoji": "🐄", "kind": "livestock", "census": ["bovino"]},
    {"id": "ovejas", "name": tr("ovejas", "sheep"), "emoji": "🐑", "kind": "livestock", "census": ["ovino"]},
    {"id": "cabras", "name": tr("cabras", "goats"), "emoji": "🐐", "kind": "livestock", "census": ["caprino"]},
    {"id": "cerdos", "name": tr("cerdos", "pigs"), "emoji": "🐖", "kind": "livestock", "census": ["porcino"]},
    {"id": "aves", "name": tr("aves de corral", "poultry"), "emoji": "🐔", "kind": "livestock", "census": ["aves"]},
    {"id": "conejos", "name": tr("conejos", "rabbits"), "emoji": "🐇", "kind": "livestock", "census": ["conejas"]},
    {"id": "colmenas", "name": tr("colmenas", "beehives"), "emoji": "🐝", "kind": "livestock", "census": ["colmenas"]},
    {"id": "mar", "name": tr("mar", "sea"), "emoji": "🐟", "kind": "coast", "census": None},
]
LENS = {"crop": "crops", "livestock": "livestock_main", "coast": None}
BIT = {p["id"]: k for k, p in enumerate(PRODUCTS)}
PANTRY = ""  # a ROOTS value that stops the walk: the item is pantry

# Wikidata item → product. The taxa are those the census line names (its comment), or the genus that holds them; the
# food classes say the product themselves. A taxon walks up P171 to the nearest one listed here.
ROOTS = {
    "Q12106": "trigo",  # Triticum: 1.1.1.1 trigo blando, 1.1.1.2 trigo duro
    "Q11575": "maiz",  # Zea mays: 1.1.1.6 maíz en grano
    "Q690633": "arroz",  # Oryza: 1.1.1.7 arroz
    "Q81375": "legumbres",  # Cicer arietinum: 1.1.2.2 garbanzos
    "Q148983": "legumbres",  # Lens (Lens culinaris, Lens esculenta): 1.1.2.2 lentejas
    "Q310438": "legumbres",  # Phaseolus: 1.1.2.2 judías secas
    "Q131342": "legumbres",  # Vicia faba: 1.1.2.1 habas
    "Q25237": "legumbres",  # Pisum sativum: 1.1.2.1 guisantes
    "Q162093": "legumbres",  # Lathyrus sativus (almorta): 1.1.2.2 «y otras»
    "Q145909": "legumbres",  # legumbre (food class): 1.1.2
    "Q10998": "patata",  # Solanum tuberosum: 1.1.3.1 patata
    "Q171497": "girasol",  # Helianthus annuus: 1.1.5.3.1 girasol
    "Q15041677": "aromaticas",  # Crocus sativus (azafrán): 1.1.5.5 aromáticas, medicinales y especias
    "Q28692": "aromaticas",  # Pimpinella anisum (anís): 1.1.5.5
    "Q131224": "aromaticas",  # Thymus (tomillo): 1.1.5.5
    "Q171892": "aromaticas",  # Lavandula: 1.1.5.5
    "Q1865680": "aromaticas",  # Rosmarinus: 1.1.5.5
    "Q102240169": "aromaticas",  # Salvia rosmarinus (romero): 1.1.5.5
    "Q205265": "aromaticas",  # Origanum (orégano): 1.1.5.5
    "Q47859": "aromaticas",  # Mentha (menta, hierbabuena): 1.1.5.5
    "Q43511": "aromaticas",  # Foeniculum vulgare (hinojo): 1.1.5.5
    "Q132624": "aromaticas",  # Cuminum cyminum (comino): 1.1.5.5
    "Q41611": "aromaticas",  # Coriandrum sativum (cilantro): 1.1.5.5
    "Q11004": "hortalizas",  # verdura (food class): 1.1.6 hortalizas, melones y fresas
    "Q23501": "hortalizas",  # Solanum lycopersicum (tomate): 1.1.6
    "Q7540": "hortalizas",  # Solanum melongena (berenjena): 1.1.6
    "Q201959": "hortalizas",  # Capsicum (pimiento): 1.1.6
    "Q49391": "hortalizas",  # Allium (cebolla, ajo, puerro): 1.1.6
    "Q148758": "hortalizas",  # Cucumis (pepino, melón): 1.1.6
    "Q5339301": "hortalizas",  # Cucurbita (calabaza, calabacín): 1.1.6
    "Q17507129": "hortalizas",  # Citrullus lanatus (sandía): 1.1.6
    "Q30056": "hortalizas",  # Daucus carota (zanahoria): 1.1.6
    "Q146212": "hortalizas",  # Brassica oleracea (col, coliflor): 1.1.6
    "Q83193": "hortalizas",  # Lactuca sativa (lechuga): 1.1.6
    "Q28298": "hortalizas",  # Apium graveolens (apio): 1.1.6
    "Q81464": "hortalizas",  # Spinacia oleracea (espinaca): 1.1.6
    "Q7186137": "hortalizas",  # Cynara cardunculus (alcachofa, cardo): 1.1.6
    "Q745": "hortalizas",  # Fragaria (fresa): 1.1.6
    "Q37083": "olivar",  # Olea europaea: 1.3.7 olivar
    "Q30046": "vinedo",  # Vitis vinifera: 1.3.8 viñedo
    "Q39918": "frutos_secos",  # Prunus dulcis (almendro): 1.3.6 frutales de fruto seco
    "Q15545507": "frutos_secos",  # Prunus amygdalus (almendro): 1.3.6
    "Q145889": "frutos_secos",  # Corylus (avellano): 1.3.6
    "Q46871": "frutos_secos",  # Juglans regia (nogal): 1.3.6
    "Q129324": "frutos_secos",  # Castanea (castaño): 1.3.6
    "Q36071": "frutos_secos",  # Pistacia vera (pistacho): 1.3.6
    "Q3320037": "frutos_secos",  # fruto seco (food class): 1.3.6
    "Q81513": "citricos",  # Citrus: 1.3.1 cítricos
    "Q2574750": "citricos",  # cítrico (food class): 1.3.1
    "Q104819": "pepita",  # Malus (manzano): 1.3.2.1
    "Q434": "pepita",  # Pyrus (peral): 1.3.2.2
    "Q13418162": "pepita",  # Cydonia (membrillo): 1.3.2.3
    "Q13189": "hueso",  # Prunus persica (melocotonero, nectarino): 1.3.3.2, 1.3.3.3
    "Q37453": "hueso",  # Prunus armeniaca (albaricoquero): 1.3.3.1
    "Q165137": "hueso",  # Prunus avium (cerezo): 1.3.3.4
    "Q131517": "hueso",  # Prunus cerasus (guindo): 1.3.3.4
    "Q2946681": "hueso",  # Prunus subg. Cerasus (cerezo, guindo): 1.3.3.4
    "Q129018": "hueso",  # Prunus spinosa (endrino): 1.3.3.4
    "Q41505": "hueso",  # Eriobotrya japonica (níspero japonés): 1.3.3.4
    "Q8666090": "subtropicales",  # Musa (plátano): 1.3.4 frutales tropicales y subtropicales
    "Q37153": "subtropicales",  # Persea americana (aguacate): 1.3.4
    "Q3919027": "subtropicales",  # Mangifera indica (mango): 1.3.4
    "Q158986": "subtropicales",  # Annona cherimola (chirimoyo): 1.3.4
    "Q830": "vacas",  # cattle: bovino
    "Q19610691": "vacas",  # Bos taurus: bovino
    "Q11748378": "vacas",  # cow: bovino
    "Q7368": "ovejas",  # sheep: ovino
    "Q22724": "ovejas",  # Ovis: ovino
    "Q29350771": "ovejas",  # Ovis aries: ovino
    "Q2934": "cabras",  # goat: caprino
    "Q172923": "cabras",  # Capra: caprino
    "Q45320358": "cabras",  # Capra hircus: caprino
    "Q787": "cerdos",  # pig (Sus scrofa domesticus): porcino; the wild boar above it is game, not stock
    "Q125459958": "cerdos",  # Sus domesticus: porcino
    "Q780": "aves",  # chicken (Gallus gallus domesticus): aves
    "Q184774": "aves",  # Gallus gallus: aves
    "Q9394": "conejos",  # rabbit: conejas madres
    "Q25851": "conejos",  # Oryctolagus cuniculus: conejas madres
    "Q30034": "colmenas",  # Apis mellifera: colmenas
    "Q102857": "colmenas",  # Apis: colmenas
    "Q152": "mar",  # fish: the coast
    "Q127282": "mar",  # Actinopterygii: the coast
    "Q25326": "mar",  # Mollusca: the coast
    "Q25364": "mar",  # Crustacea: the coast
    "Q192935": "mar",  # producto del mar (food class): the coast
    "Q6501235": "mar",  # mariscos (food class): the coast
    "Q184238": PANTRY,  # Salmonidae (trout): river fish, not the coast
    "Q972302": PANTRY,  # Stylommatophora (land snails): molluscs, not the coast
}

# A protected name whose Wikidata item resolves to nothing gets its products from the Ministry family, only for the
# families whose every name is that one product (tests/test_spain_recetario.py lists them).
FAMILY = {
    "Vinos": "vinedo", "Vinagres": "vinedo", "Aceites de Oliva Virgen": "olivar", "Aceitunas": "olivar",
    "Legumbres": "legumbres", "Jamones": "cerdos", "Mieles": "colmenas", "Pescados, Moluscos, Crustáceos": "mar",
    "Sidra": "pepita",
}

# A recipe's kind, the first of these its classes reach (wikidata_recetas.KINDS), else "other"; a protected name is
# "registered" whatever its classes.
KIND_ORDER = ("cheese", "sausage", "sweet", "bread", "drink", "dish")

NOTES = {
    "rules": tr(
        "Un hexágono da un cultivo cuando su comarca agraria tiene al menos 100 hectáreas de él en el Censo Agrario "
        "del INE de 2020. Da una especie cuando la crían al menos 10 explotaciones de la comarca. Los dos umbrales son "
        "convenciones del juego, y las recetas no suman puntos.",
        "A hex gives a crop when its agricultural comarca has at least 100 hectares of it in INE's agricultural "
        "census of 2020. It gives a species when at least 10 holdings of the comarca keep it. Both thresholds are game "
        "conventions, and recipes score no points."),
    "pantry": tr(
        "Lo que no sale de ningún cultivo ni ganado del censo (sal, azúcar, leche sin especie, harina) es de la "
        "despensa y nunca falta.",
        "What comes from no crop or stock of the census (salt, sugar, milk of no stated species, flour) is in the "
        "pantry and is never missing."),
    "coast": tr(
        "Un hexágono junto al mar da pescado y marisco: es una convención sobre el acceso a un puerto, no sobre lo que "
        "se pesca allí.",
        "A hex by the sea gives fish and seafood: a convention about access to a port, not about what is fished "
        "there."),
    "wikidata": tr(
        "Los ingredientes son los que Wikidata registra para cada plato con la propiedad «hecho de material». Si "
        "falta uno, se completa en Wikidata con una fuente.",
        "The ingredients are those Wikidata records for each dish with its property \"made from material\". A "
        "missing one is added on Wikidata, with a source."),
}


# --- resolution (E522) -----------------------------------------------------------------------------------------------

def taxon_product(t: str, tree: dict[str, list[str]]) -> str | None:
    """The product of the nearest taxon of ROOTS at or above `t` in the P171 tree (PANTRY when that one is); None
    when none is, or when two at the same distance disagree."""
    seen, level = {t}, [t]
    while level:
        hits = {ROOTS[q] for q in level if q in ROOTS}
        if hits:
            return hits.pop() if len(hits) == 1 else None
        nxt = []
        for q in level:
            for p in tree.get(q, ()):
                if p not in seen:
                    seen.add(p)
                    nxt.append(p)
        level = nxt
    return None


def resolve(q: str, ents: dict[str, dict], tree: dict[str, list[str]], depth: int = 0) -> frozenset[str]:
    """The products an item comes from (empty: pantry), by the first rule that applies (E522):
    1. ROOTS; 2. its taxa, P1582 or the item itself when it is a taxon, each to its nearest ROOTS taxon: if any
    resolves, all must and must agree, else pantry (a PANTRY taxon makes it pantry); 3. its materials (P186), DEPTH levels at most, every material's
    products together; 4. its classes (P279), DEPTH levels at most, those that resolve, which must all agree."""
    if q in ROOTS:
        return frozenset() if ROOTS[q] == PANTRY else frozenset([ROOTS[q]])
    e = ents.get(q)
    if not e:
        return frozenset()
    taxa = e["P1582"] or ([q] if e["P171"] else [])
    got = [taxon_product(t, tree) for t in taxa]
    if PANTRY in got:
        return frozenset()
    if any(got):
        return frozenset(got) if len(set(got)) == 1 else frozenset()
    if depth >= DEPTH:
        return frozenset()
    made = frozenset().union(*(resolve(m, ents, tree, depth + 1) for m in e["P186"])) if e["P186"] else frozenset()
    if made:
        return made
    parents = {r for p in e["P279"] if (r := resolve(p, ents, tree, depth + 1))}
    return parents.pop() if len(parents) == 1 else frozenset()


def is_food(q: str, ents: dict[str, dict], food: set[str], tree: dict[str, list[str]]) -> bool:
    """A material counts when it is a food or a drink (wikidata_recetas' class filter), a taxon or the natural product
    of one (P1582: Wikidata files the cherry under drupes, not foods)."""
    e = ents.get(q) or {}
    return q in food or bool(e.get("P171") or e.get("P1582")) or q in tree or "Q16521" in e.get("P31", ())


def ordered(products) -> list[str]:
    return sorted(products, key=BIT.__getitem__)


def mask(products) -> int:
    out = 0
    for p in products:
        out |= 1 << BIT[p]
    return out


# --- the land (E520) -------------------------------------------------------------------------------------------------

def line_code(label: str) -> str:
    """'1.1.1.1 Trigo blando y escanda' → '1.1.1.1'."""
    return label.split(" ", 1)[0]


def comarca_products(crops: dict | None, livestock: dict | None) -> set[str]:
    """The products of one comarca: {census label: ha} of ine_censo_cultivos and {species: {holdings…}} of
    ine_censo_agrario (None when INE hides it)."""
    by_code: dict[str, float] = {}
    for label, ha in (crops or {}).items():
        by_code[line_code(label)] = by_code.get(line_code(label), 0) + (ha or 0)
    out = set()
    for p in PRODUCTS:
        if p["kind"] == "crop" and sum(by_code.get(c, 0) for c in p["census"]) >= THRESHOLD_HA:
            out.add(p["id"])
        elif p["kind"] == "livestock" and livestock and (livestock.get(p["census"][0]) or {}).get("holdings", 0) >= THRESHOLD_HOLDINGS:
            out.add(p["id"])
    return out


def coast_cells(owner: list[int], water: list[int], grid: HexGrid) -> set[int]:
    """Land cells with a sea or coast neighbour."""
    return {c for c, o in enumerate(owner) if o >= 0
            and any(owner[j] == -1 and water[j] in (SEA, COAST) for j in grid.neighbours(c))}


def zone_index(food_names: list) -> dict[str, int]:
    """{registered name as calidad_diferenciada writes it: index in the food lens's names}."""
    return {pick(n, "es"): k for k, n in enumerate(food_names)}


def registered_products(names: list[dict], items: dict[str, list[str]], ents: dict, tree: dict) -> dict[str, set[str]]:
    """{eAmbrosia id: its products}: those of its Wikidata items (P9854), else its Ministry family's (FAMILY), else
    none."""
    out = {}
    for n in names:
        got = set().union(*(resolve(q, ents, tree) for q in items.get(n["id"], ())))
        if not got and n["family"] in FAMILY:
            got = {FAMILY[n["family"]]}
        out[n["id"]] = got
    return out


def cell_masks(cells: list[int], cell_comarca: dict[int, str], comarca_prods: dict[str, set[str]], coast: set[int],
               food_labels: list, zone_prods: dict[int, set[str]]) -> list[int]:
    """One int per land cell: its comarca's products, those of the protected areas over it and the sea."""
    out = []
    for c in cells:
        prods = set(comarca_prods.get(cell_comarca.get(c), ()))
        for k in food_labels[c] or ():
            prods |= zone_prods.get(k, set())
        if c in coast:
            prods.add("mar")
        out.append(mask(prods))
    return out


# --- the recipes (E521, E522) ----------------------------------------------------------------------------------------

def label(e: dict | None) -> Text | str | None:
    """An item's name in both languages, each falling back to the other and then to the multilingual label; None
    with no label."""
    e = e or {}
    es, en = e.get("es") or e.get("en") or e.get("mul"), e.get("en") or e.get("es") or e.get("mul")
    if not es:
        return None
    return es if es == en else tr(es, en)


def kind_of(kinds: list[str]) -> str:
    return next((k for k in KIND_ORDER if k in kinds), "other")


def recipes(graph: dict, provinces: dict[str, list[str]], zones: dict[str, int], log: Counter) -> tuple[list[dict], list[dict]]:
    """(recipes, outside). `provinces`: {QID: INE codes} of gastronomia_es; `zones`: {QID: food lens index} of the
    items that are protected names. `log` counts the materials dropped for being neither food nor a taxon."""
    ents, tree, food = graph["entities"], graph["taxa"], set(graph["food"])
    out, outside = [], []
    for q in graph["recipes"]:
        name = label(ents.get(q))
        if name is None:
            outside.append({"qid": q, "name": q, "reason": "no_label"})
            continue
        ingredients = []
        for m in ents[q]["P186"]:
            prods = ordered(resolve(m, ents, tree))
            if not prods and not is_food(m, ents, food, tree):
                log[f"{pick(label(ents.get(m)) or m, 'es')} ({m}) in {pick(name, 'es')} ({q})"] += 1
                continue
            ingredients.append({"qid": m, "name": label(ents.get(m)) or m, "products": prods})
        zone = zones.get(q)
        products = ordered({p for i in ingredients for p in i["products"]})
        if zone is not None:
            products = ordered(resolve(q, ents, tree)) or products
        if not products and zone is None:
            outside.append({"qid": q, "name": name, "reason": "pantry_only"})
            continue
        out.append({"qid": q, "name": name, "kind": "registered" if zone is not None else kind_of(graph["kinds"].get(q, [])),
                    "products": products, "ingredients": ingredients, "zone": zone,
                    "provinces": sorted(provinces.get(q, []))})
    out.sort(key=lambda r: (pick(r["name"], "es").casefold(), r["qid"]))
    outside.sort(key=lambda r: (pick(r["name"], "es").casefold(), r["qid"]))
    return out, outside


def doc(graph: dict, gastronomia: list[dict], cd_names: list[dict], food_lens: dict, world: dict, world_web: dict,
        crops: dict, livestock: dict, vintages: dict, log: Counter | None = None) -> dict:
    """recetario.json from the interims, the food lens (names and labels, Text names), the interim world (municipal
    codes) and world.json (owner, water, grid)."""
    log = Counter() if log is None else log
    owner, water = world_web["owner"], world_web["water"]
    grid = HexGrid(**world_web["grid"])
    cells = [c for c, o in enumerate(owner) if o >= 0]
    by_comarca = comarca_cells(world["counties"], world["county"], livestock["comarca_of"])
    cell_comarca = {c: code for code, hexes in by_comarca.items() for c in hexes}
    comarca_prods = {code: comarca_products((crops["comarcas"].get(code) or {}).get("ha"),
                                            (livestock["comarcas"].get(code) or {}).get("livestock"))
                     for code in by_comarca}
    zone_of = zone_index(food_lens["names"])
    reg = registered_products(cd_names, graph["registered"], graph["entities"], graph["taxa"])
    zone_prods = {zone_of[n["name"]]: reg[n["id"]] for n in cd_names if n["name"] in zone_of}
    masks = cell_masks(cells, cell_comarca, comarca_prods, coast_cells(owner, water, grid), food_lens["labels"],
                       zone_prods)
    zones = {q: zone_of[n["name"]] for n in cd_names if n["name"] in zone_of for q in graph["registered"].get(n["id"], ())}
    provinces = {d["qid"]: d["provinces"] for d in gastronomia}
    recs, outside = recipes(graph, provinces, zones, log)
    return {
        "version": VERSION, "sources": SOURCES, "vintage": vintages,
        "thresholds": {"ha": THRESHOLD_HA, "holdings": THRESHOLD_HOLDINGS},
        "products": [{"id": p["id"], "name": p["name"], "emoji": p["emoji"], "kind": p["kind"], "census": p["census"],
                      "lens": LENS[p["kind"]]} for p in PRODUCTS],
        "cells": cells, "masks": masks, "recipes": recs, "outside": outside, "notes": NOTES,
    }


# --- checks ----------------------------------------------------------------------------------------------------------

def problems(doc_: dict, owner: list[int], water: list[int], grid: HexGrid, food_labels: list | None) -> list[str]:
    """What is wrong with a recetario.json against world.json (and the food lens's labels, None to skip the zones)."""
    out = []
    land = [c for c, o in enumerate(owner) if o >= 0]
    cells, masks = doc_.get("cells"), doc_.get("masks")
    if cells != land:
        out.append(f"cells must be the {len(land)} land cells in order")
    if not isinstance(masks, list) or len(masks) != len(cells or []):
        out.append("masks: one int per cell")
        return out
    ids = [p["id"] for p in doc_.get("products", [])]
    if ids != [p["id"] for p in PRODUCTS]:
        out.append("products are not PRODUCTS")
    full = (1 << len(ids)) - 1
    if bad := [k for k, m in enumerate(masks) if not isinstance(m, int) or isinstance(m, bool) or m < 0 or m & ~full]:
        out.append(f"masks: {len(bad)} with a bit beyond the {len(ids)} products (cell {cells[bad[0]]})")
    if "mar" in ids and not bad:
        sea = 1 << ids.index("mar")
        coast = coast_cells(owner, water, grid)
        # Every coast hex has the sea; an inland one only through a protected name (Mojama de Barbate's area).
        zoned = (lambda c: bool(food_labels[c])) if food_labels is not None else (lambda c: True)
        if wrong := [c for c, m in zip(cells, masks) if (c in coast and not m & sea) or (m & sea and c not in coast
                                                                                          and not zoned(c))]:
            out.append(f"masks: the sea bit of {len(wrong)} cells disagrees with world.json (cell {wrong[0]})")
    zones_seen = {k for c in cells for k in ((food_labels[c] or ()) if food_labels else ())}
    for r in doc_.get("recipes", []):
        if not r.get("products") and r.get("zone") is None:
            out.append(f"recipe {r.get('qid')}: no products and no zone")
        if unknown := [p for p in r.get("products", []) if p not in ids]:
            out.append(f"recipe {r.get('qid')}: unknown products {unknown}")
        z = r.get("zone")
        if z is not None and food_labels is not None and z not in zones_seen:
            out.append(f"recipe {r.get('qid')}: zone {z} is in no cell of the food lens")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """recetario.json, on a map that has it: the cells and masks against world.json, the sea bit against the coast,
    every recipe made by products or a zone of the food lens."""
    web = Path(web_dir)
    if not (web / FILE).exists():
        return [("NOTE", f"{FILE}: not built")] if (web / "partida.json").exists() else []
    doc_ = json.loads((web / FILE).read_text())
    world = read_web(web, "world.json")
    food = next((l for l in lens_files.load(web)["lenses"] if l["id"] == FOOD_LENS), None)
    bad = problems(doc_, world["owner"], world["water"], HexGrid(**world["grid"]), food["labels"] if food else None)
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    zones = sum(1 for r in doc_["recipes"] if r["zone"] is not None)
    return [("PASS", f"{FILE}: {len(doc_['cells'])} land hexes, {len(doc_['products'])} products, "
                     f"{len(doc_['recipes'])} recipes ({zones} by a protected area), {len(doc_['outside'])} outside")]


def upper_bounds(doc_: dict, owner: list[int], states: list[str], food_labels: list) -> dict[str, int]:
    """{community code: the recipes a territory of the whole community would make}."""
    have: dict[str, int] = {}
    zones: dict[str, set[int]] = {}
    for c, m in zip(doc_["cells"], doc_["masks"]):
        code = COMMUNITY_OF[states[owner[c]]]
        have[code] = have.get(code, 0) | m
        zones.setdefault(code, set()).update(food_labels[c] or ())
    out = {}
    for code in COMMUNITIES:
        h = have.get(code, 0)
        out[code] = sum(1 for r in doc_["recipes"] if (r["zone"] in zones.get(code, ()) if r["zone"] is not None
                                                       else not mask(r["products"]) & ~h))
    return out


def build() -> None:
    graph_p = load_interim_payload("wikidata_recetas")
    crops_p = load_interim_payload("ine_censo_cultivos")
    cd = load_interim("calidad_diferenciada")
    web = web_dir()
    world_web = read_web(web, "world.json")
    lenses = lens_files.load(texts=True)["lenses"]
    food = next(l for l in lenses if l["id"] == FOOD_LENS)
    log: Counter = Counter()
    out = doc(graph_p["data"], load_interim("gastronomia_es")["dishes"], cd["names"], food, load_interim("_world"),
              world_web, crops_p["data"], load_interim("ine_censo_agrario"),
              {"wikidata": vintage(graph_p["vintage"]), "census": vintage(crops_p["vintage"])}, log)
    zones = sum(1 for r in out["recipes"] if r["zone"] is not None)
    print(f"    {len(out['recipes'])} recipes ({zones} by a protected area), {len(out['outside'])} outside; "
          f"{sum(1 for m in out['masks'] if m)} of {len(out['cells'])} land hexes give a product")
    bounds = upper_bounds(out, world_web["owner"], [s["fips"] for s in world_web["states"]], food["labels"])
    print("    a whole community makes: " + ", ".join(f"{COMMUNITIES[c][0]} {n}" for c, n in bounds.items()))
    if log:
        print(f"    {len(log)} materials dropped as neither food nor a taxon: " + "; ".join(sorted(log)))
    write_web(FILE, out)
