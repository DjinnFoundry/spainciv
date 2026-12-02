"""Spain's crops and irrigation lenses (group "land"), from the INE's Censo Agrario 2020 (sources/es/censo_cultivos.py)
and CORINE Land Cover 2018 (sources/es/corine.py).

* **Crops** (`crops`): the census gives the hectares of each crop of every agricultural comarca, not where in the
  comarca they are. Each comarca's hectares of a crop group (GROUPS) are shared among its hexes in proportion to the
  CORINE points (one per km², `hex_lattice` at 1 km) of the classes that can hold that group: olive groves in 223,
  vineyards in 221, citrus, fruit and nuts in 222, rice in 213, herbaceous crops and fallow in arable land (211, 212),
  and any of them in the agricultural mosaics (241-243). A comarca with no point of the group's classes falls back to
  any cropland point (211-243), then to any land point. A hex shows the group with the most hectares (ties in GROUPS
  order), or none when what it gets is under MIN_SHARE of its land. Every hex is labelled with its comarca, whose
  tooltip gives the census shares, not the modelled split.
* **Irrigation** (`irrigable`): the comarca's irrigable area ÷ its open-air SAU without kitchen gardens, the land the
  census asks about irrigation for (methodology §5.17), in whole percents so the hex and the comarca line of the
  tooltip read the same. Every hex of a comarca carries the comarca's figure. Greenhouses are outside both terms; the
  tooltip gives their hectares apart, because the greenhouse comarcas (Campo Dalías, Níjar) would otherwise read dry.

A hex's comarca is that of the municipality holding most of it (world["county"]), through the census's own list of the
municipalities of each comarca (ine_censo_agrario, table 75479). A holding counts in the municipality where most of its
land lies (methodology §5.2), so some hectares sit in the neighbouring municipality; at comarca level that mostly
evens out. The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. Rules: DECISIONS.md E151,
E152, F60.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import LambertAzimuthalEllipsoid
from ..core.hexgrid import HexGrid
from ..core.lang import Text, join_texts, pct, pick, tr
from ..core.store import load_interim
from ..countries import active
from ..sources.es.censo_cultivos import SAU
from ..sources.es.corine import CHAR, CLC, NO_DATA
from ..sources.es.provinces import PROVINCES, display_name
from .lenses import places_file
from .spain_lens_units import comarca_units
from .spain_national import national
from .world import hex_lattice
from .world_inputs import raster_lookup

SOURCES = ["ine_censo_cultivos", "ine_censo_agrario", "corine"]
GROUP = "land"
# The tooltip lines of the crops and irrigation lenses, one per comarca ({names, labels}, places_from): files the map
# loads when the lens first opens, so lenses.json stays within its budget (spain_hacienda.LENSES_GZIP_BUDGET).
FILES = ("cultivos_comarcas", "regadio_comarcas")
MIN_SHARE = 0.05  # a hex whose crop hectares are under this share of its land reads "Hardly any crops"
HA_PER_POINT = 100  # each lattice point stands for 1 km² = 100 ha
CONSERVATION = 0.005  # allocated hectares of a comarca may differ from its census hectares by this share at most
TOP = 3  # crops named in a comarca's tooltip

OPEN_AIR = "1 SAU al aire libre"
GARDENS = "1.5 Huertos para consumo propio"
GREENHOUSE = "2 SAU en invernadero o abrigo alto accesible"

HERBACEOUS = {211, 212, 241, 242, 243}
ORCHARD = {222, 241, 242, 243}
CROPLAND = {c for c in CLC if 211 <= c <= 243 and c != 231}  # farmland but pastures (231) and dehesas (244)
LAND_CLASSES = {c for c in CLC if c < 500}

# The crop groups, in legend order (and the tie order): each adds the hectares of its INE labels and subtracts those of
# `sub`; `clc` are the CORINE classes that can hold it. This is the one place the crop vocabulary lives.
GROUPS = [
    {"id": "cereal", "name": tr("Cereales", "Cereals"), "color": "#e3c04f",
     "description": tr("Cereales para grano salvo el arroz: trigo, cebada, maíz, avena, centeno…",
                       "Grain cereals other than rice: wheat, barley, maize, oats, rye…"),
     "add": ["1.1.1 Cereales para grano"], "sub": ["1.1.1.7 Arroz"], "clc": HERBACEOUS},
    {"id": "fallow", "name": tr("Barbecho", "Fallow"), "color": "#c8b48f",
     "description": tr("Tierra de labor que esa campaña descansa o se siembra para abono en verde.",
                       "Arable land left to rest that season or sown as green manure."),
     "add": ["1.2 Barbechos  (incluye las tierras sembradas para abono en verde)"], "clc": HERBACEOUS},
    {"id": "forage", "name": tr("Forrajes", "Fodder crops"), "color": "#79b851",
     "description": tr("Cultivos cosechados en verde: praderas sembradas, alfalfa, maíz forrajero…",
                       "Crops harvested green: sown grassland, alfalfa, silage maize…"),
     "add": ["1.1.4 Cultivos cosechados en verde"], "clc": HERBACEOUS},
    {"id": "legumes", "name": tr("Legumbres", "Pulses"), "color": "#a47a4a",
     "description": tr("Leguminosas secas para grano: guisantes, habas, garbanzos, lentejas…",
                       "Dry pulses: peas, broad beans, chickpeas, lentils…"),
     "add": ["1.1.2 Leguminosas y proteaginosas secas para grano"], "clc": HERBACEOUS},
    {"id": "oilseeds", "name": tr("Girasol y otras oleaginosas", "Sunflower and other oilseeds"), "color": "#f6d23a",
     "description": tr("Girasol, colza, soja y lino oleaginoso.", "Sunflower, rapeseed, soya and linseed."),
     "add": ["1.1.5.2 Cultivos oleaginosos"], "clc": HERBACEOUS},
    {"id": "industrial", "name": tr("Industriales y tubérculos", "Industrial crops and tubers"), "color": "#d8d2c4",
     "description": tr("Patata, remolacha, algodón, tabaco, lúpulo, aromáticas y cultivos energéticos.",
                       "Potato, sugar beet, cotton, tobacco, hops, aromatic plants and energy crops."),
     "add": ["1.1.3 Raíces y Tubérculos", "1.1.5 Cultivos industriales"], "sub": ["1.1.5.2 Cultivos oleaginosos"],
     "clc": HERBACEOUS},
    {"id": "rice", "name": tr("Arroz", "Rice"), "color": "#8fd1bf",
     "description": tr("Arrozales.", "Rice paddies."), "add": ["1.1.1.7 Arroz"], "clc": {213}},
    {"id": "vegetables", "name": tr("Hortalizas e invernaderos", "Vegetables and greenhouses"), "color": "#d9577a",
     "description": tr("Hortalizas, melones y fresas al aire libre, y todo lo que crece en invernadero.",
                       "Vegetables, melons and strawberries in the open, and everything grown under glass or plastic."),
     "add": ["1.1.6 Hortalizas, melones y fresas (excluidas semillas y plántulas)",
             GREENHOUSE], "clc": HERBACEOUS},
    {"id": "olive", "name": tr("Olivar", "Olive groves"), "color": "#6f7f2e",
     "description": tr("Olivar de aceituna de almazara y de mesa.", "Olive groves, for oil and for the table."),
     "add": ["1.3.7 Olivar"], "clc": {223, 241, 242, 243}},
    {"id": "vineyard", "name": tr("Viñedo", "Vineyards"), "color": "#7b2d5a",
     "description": tr("Uva de vinificación, de mesa y para pasas.", "Grapes for wine, for the table and for raisins."),
     "add": ["1.3.8 Viñedo"], "clc": {221, 241, 242, 243}},
    {"id": "nuts", "name": tr("Frutos secos", "Nut trees"), "color": "#b97b3c",
     "description": tr("Frutales de fruto seco, sobre todo almendro.", "Nut trees, mostly almond."),
     "add": ["1.3.6 Frutales de fruto seco"], "clc": ORCHARD},
    {"id": "fruit", "name": tr("Frutales", "Fruit trees"), "color": "#e8875a",
     "description": tr("Frutales de pepita y de hueso, subtropicales (plátano, aguacate, mango…) y bayas.",
                       "Pome and stone fruit, subtropical fruit (banana, avocado, mango…) and berries."),
     "add": ["1.3.2 Frutales originarios de clima templado, de pepita",
             "1.3.3 Frutales originarios de clima templado, de hueso",
             "1.3.4 Frutales originarios de clima tropical y subtropical",
             "1.3.5 Bayas (excluidas las fresas y bayas silvestres)"], "clc": ORCHARD},
    {"id": "citrus", "name": tr("Cítricos", "Citrus"), "color": "#f39a1e",
     "description": tr("Naranjo, mandarino, limonero y pomelo.", "Orange, mandarin, lemon and grapefruit."),
     "add": ["1.3.1 Cítricos"], "clc": ORCHARD},
]
LENS_NAME = tr("Cultivos", "Crops")
NULL_LABEL = tr("Casi sin cultivos", "Hardly any crops")
NOTE = tr("Reparto modelado: el censo da las hectáreas de cada comarca agraria y CORINE dice qué hexágonos pueden "
          "tenerlas.",
          "A modelled split: the census gives the hectares of each agricultural comarca, and CORINE says which hexes "
          "can hold them.")
IRRIGABLE_NOTE = tr("Por comarca agraria: todos los hexágonos de una comarca llevan su cifra.",
                    "By agricultural comarca: every hex of a comarca carries its figure.")
# From pale sand (dry farmland, still read as land) to deep blue: most comarcas are under 10 %.
RAMP_IRRIGABLE = ["#efe3c2", "#cfe0cf", "#93c6d6", "#4f9cc8", "#2667a8", "#123a7a"]


def lower_first(t: Text) -> Text:
    return t.map(lambda s, _l: s[:1].lower() + s[1:])


def pct_text(x: float) -> Text:
    """A share as each language writes it ("21 %", "21%")."""
    return Text(es=pct(x, 0, "es"), en=pct(x, 0, "en"))


def check_labels(labels: list[str]) -> None:
    """Every INE label GROUPS names, and those of the irrigation denominator, must be in the census table."""
    known = set(labels)
    named = {x for g in GROUPS for x in g["add"] + g.get("sub", [])} | {OPEN_AIR, GARDENS, GREENHOUSE, SAU}
    missing = sorted(named - known)
    if missing:
        raise RuntimeError(f"spain_crops: INE labels not in the Censo Agrario table: {missing}")


def group_ha(ha: dict[str, float]) -> list[float]:
    """A comarca's (or Spain's) hectares of each group, in GROUPS order, from its hectares by INE label."""
    return [max(0.0, sum(ha.get(x) or 0 for x in g["add"]) - sum(ha.get(x) or 0 for x in g.get("sub", [])))
            for g in GROUPS]


def irrigable_share(comarca: dict) -> float | None:
    """Irrigable ÷ (open-air SAU − kitchen gardens) in whole percents, half up (0.185 → 0.19, as the browser writes
    it), so the hex's value and the comarca's line say the same; None for a secret comarca or one with no such land."""
    ha, irrigable = comarca.get("ha"), comarca.get("irrigable")
    if not ha or irrigable is None:
        return None
    land = (ha.get(OPEN_AIR) or 0) - (ha.get(GARDENS) or 0)
    return math.floor(round(min(1.0, irrigable / land) * 100, 6) + 0.5) / 100 if land > 0 else None


def clc_lookup(corine: dict, laea=None):
    """lon, lat → CLC class (0 for no data), from the corine interim, whose own legend maps to NLCD codes."""
    legend = {CHAR[code]: code for code in CLC} | {NO_DATA: 0}
    return raster_lookup({**corine, "legend": legend}, laea or LambertAzimuthalEllipsoid())


def class_points(world: dict, proj, grid: HexGrid, clc_at) -> dict[int, Counter]:
    """For each land hex, a Counter of the CORINE classes of its points on the 1 km lattice (84 per hex)."""
    lattice = hex_lattice(grid.radius, 1.0)
    out = {}
    for i, o in enumerate(world["owner"]):
        if o < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        out[i] = Counter(clc_at(*proj.inverse(cx + ox, cy + oy)) for ox, oy in lattice)
    return out


def hex_comarcas(world: dict, comarca_of: dict[str, str]) -> dict[int, str]:
    """Land hex → the comarca of the municipality holding most of it."""
    out = {}
    for i, (o, county) in enumerate(zip(world["owner"], world["county"])):
        if o >= 0 and county >= 0 and (comarca := comarca_of.get(world["counties"][county])):
            out[i] = comarca
    return out


def allocate(hexes: dict[str, list[int]], comarca_ha: dict[str, list[float]], points: dict[int, Counter]
             ) -> tuple[dict[int, list[float]], Counter]:
    """Each comarca's hectares of each group spread over its hexes in proportion to the points of the group's classes;
    else of any cropland class; else of any land class. Returns (hex → hectares by group, fallbacks used by level).
    Fails if a comarca's allocated hectares differ from its census hectares by more than CONSERVATION."""
    out: dict[int, list[float]] = {}
    fallbacks: Counter = Counter()
    for comarca, ha in comarca_ha.items():
        cells = hexes.get(comarca, [])
        for c in cells:
            out.setdefault(c, [0.0] * len(GROUPS))
        for k, (g, amount) in enumerate(zip(GROUPS, ha)):
            if amount <= 0:
                continue
            for level, classes in (("group", g["clc"]), ("cropland", CROPLAND), ("land", LAND_CLASSES)):
                weights = [sum(n for code, n in points.get(c, {}).items() if code in classes) for c in cells]
                total = sum(weights)
                if total:
                    fallbacks[level] += 1
                    for c, w in zip(cells, weights):
                        out[c][k] += amount * w / total
                    break
        census, given = sum(ha), sum(sum(out[c]) for c in cells)
        if census and abs(given - census) > CONSERVATION * census:
            raise RuntimeError(f"spain_crops: comarca {comarca} gets {given:,.0f} ha of {census:,.0f}")
    return out, fallbacks


def dominant(ha: list[float], land_points: int) -> int | None:
    """The group with the most hectares (the first in GROUPS on a tie), or None when the hex's crop hectares are under
    MIN_SHARE of its land."""
    if not land_points or sum(ha) < MIN_SHARE * land_points * HA_PER_POINT:
        return None
    return max(range(len(ha)), key=lambda k: (ha[k], -k))


def comarca_name(code: str, name: str) -> Text:
    """'Mancha (comarca agraria de Ciudad Real)': several provinces have a comarca of the same name."""
    province = display_name(PROVINCES[code[:2]][1]) if code[:2] in PROVINCES else ""
    return tr("{name} (comarca agraria de {province})", "{name} (agricultural comarca, {province})").format(
        name=name, province=province)


def crops_name(code: str, comarca: dict) -> Text:
    """The tooltip of a comarca: its TOP crop groups as shares of its crop hectares."""
    head = comarca_name(code, comarca["name"])
    if not comarca["ha"]:
        return head + tr(": secreto estadístico", ": statistical secret")
    ha = group_ha(comarca["ha"])
    total = sum(ha)
    if not total:
        return head + tr(": sin cultivos", ": no crops")
    top = sorted((k for k in range(len(GROUPS)) if ha[k] > 0), key=lambda k: -ha[k])[:TOP]
    parts = [lower_first(GROUPS[k]["name"]).map(lambda s, lang, k=k: f"{s} {pct(ha[k] / total, 0, lang)}") for k in top]
    return head + Text(es=": ", en=": ") + join_texts(parts)


def irrigable_name(code: str, comarca: dict) -> Text:
    head = comarca_name(code, comarca["name"])
    share = irrigable_share(comarca)
    if share is None:
        return head + tr(": secreto estadístico", ": statistical secret")
    text = head + tr(": {ha} ha regables, {share} de su SAU al aire libre",
                     ": {ha} ha irrigable, {share} of its open-air farmland").format(
        ha=round(comarca["irrigable"]), share=pct_text(share))
    greenhouse = round(comarca["ha"].get(GREENHOUSE) or 0)
    if greenhouse:
        text += tr("; además, {ha} ha de invernadero, fuera de la cifra",
                   "; plus {ha} ha under greenhouse, not in the figure").format(ha=greenhouse)
    return text


def lenses(world: dict, proj, grid: HexGrid, laea=None) -> tuple[list[dict], dict[str, dict]]:
    """([crops, irrigable], their places_from files by name: FILES). `laea` replaces EPSG:3035 in tests."""
    census, agrario = load_interim("ine_censo_cultivos"), load_interim("ine_censo_agrario")
    check_labels(census["labels"])
    comarcas = census["comarcas"]
    codes = sorted(comarcas)
    index = {c: k for k, c in enumerate(codes)}
    of_hex = hex_comarcas(world, agrario["comarca_of"])
    hexes: dict[str, list[int]] = defaultdict(list)
    for c, comarca in sorted(of_hex.items()):
        hexes[comarca].append(c)
    points = class_points(world, proj, grid, clc_lookup(load_interim("corine"), laea))
    comarca_ha = {c: group_ha(v["ha"]) for c, v in comarcas.items() if v["ha"]}
    ha, fallbacks = allocate(hexes, comarca_ha, points)
    size = len(world["owner"])
    values: list[int | None] = [None] * size
    for c, counts in points.items():
        if c in ha:
            values[c] = dominant(ha[c], sum(n for code, n in counts.items() if code in LAND_CLASSES))
    labels: list[list[int] | None] = [None] * size
    irrigable: list[float | None] = [None] * size
    for c, comarca in of_hex.items():
        if comarca in index:
            labels[c] = [index[comarca]]
            irrigable[c] = irrigable_share(comarcas[comarca])
    shown = Counter(v for v in values if v is not None)
    print(f"    crops: {sum(shown.values())} hexes, " + ", ".join(f"{GROUPS[k]['id']} {n}" for k, n in shown.most_common())
          + f"; {values.count(None) - sum(o < 0 for o in world['owner'])} hardly any; allocation levels {dict(fallbacks)}")
    nation = group_ha(census["nation"]["ha"])
    categories = [{"id": g["id"], "name": g["name"], "color": g["color"], "description": g["description"],
                   "ha": round(nation[k])} for k, g in enumerate(GROUPS)]
    crops_share = sum(nation) / census["nation"]["ha"][SAU]
    description = tr(
        "El cultivo con más hectáreas en el hexágono. El Censo Agrario 2020 del INE (campaña de octubre de 2019 a "
        "septiembre de 2020) da las hectáreas de cada cultivo por comarca agraria; cada explotación cuenta en el "
        "municipio donde tiene la mayor parte de sus tierras. Las hectáreas de cada cultivo de una comarca se reparten "
        "entre sus hexágonos según los puntos de CORINE 2018 (uno por km²) de la clase que puede tenerlo: el olivar en "
        "olivares, el viñedo en viñedos, cítricos, frutales y frutos secos en frutales, el arroz en arrozales, y "
        "herbáceos y barbecho en tierras de labor; los mosaicos agrícolas admiten cualquiera. Si la comarca no tiene "
        "ningún punto de esa clase, van a cualquier tierra de cultivo de la comarca. Los pastos permanentes no cuentan; "
        "los grupos suman el {share} de la superficie agrícola utilizada de España. «Casi sin cultivos»: lo repartido "
        "no llega al {min} de su tierra. Pasa el ratón por un hexágono para ver los cultivos de su comarca según el "
        "censo.",
        "The crop with the most hectares in the hex. INE's Censo Agrario 2020 (the season from October 2019 to "
        "September 2020) gives the hectares of each crop by agricultural comarca; each holding counts in the "
        "municipality where most of its land lies. A comarca's hectares of each crop are shared among its hexes by the "
        "CORINE 2018 points (one per km²) of the class that can hold it: olive in olive groves, vines in vineyards, "
        "citrus, fruit and nuts in orchards, rice in paddies, and field crops and fallow on arable land; the "
        "agricultural mosaics take any of them. Where the comarca has no point of that class, they go to any of its "
        "cropland. Permanent pasture is left out; the groups add up to {share} of Spain's utilised agricultural area. "
        "«Hardly any crops»: what the hex gets is under {min} of its land. Hover a hex to see its comarca's crops as "
        "the census counts them.",
    ).format(share=pct_text(crops_share),
             min=pct_text(MIN_SHARE))
    crops = {
        "id": "crops", "group": GROUP, "name": LENS_NAME, "icon": "l-crops", "emoji": "🌾",
        "unit": tr("cultivo con más hectáreas", "crop with the most hectares"), "format": "category",
        "scale": "linear", "domain": [0, len(GROUPS) - 1], "ramp": [g["color"] for g in GROUPS], "higher_is": "neutral",
        "source": "ine_censo_cultivos", "also_sources": ["corine"], "categories": categories, "hide_empty": True,
        "null_label": NULL_LABEL, "touch_details": True, "note": NOTE, "description": description,
        # The hexes of a secret comarca (Ceuta, Melilla) read "No data", not "Hardly any crops".
        "no_data": sorted(c for c, comarca in of_hex.items() if comarca in comarcas and not comarcas[comarca]["ha"]),
        "values": values, "places_from": FILES[0],
    }
    spain_share = census["nation"]["irrigable"] / (census["nation"]["ha"][OPEN_AIR] - census["nation"]["ha"][GARDENS])
    irrigation = {
        "id": "irrigable", "group": GROUP, "name": tr("Regadío", "Irrigation"), "icon": "l-irrigable", "emoji": "💦",
        "unit": tr("de la SAU al aire libre, regable", "of the open-air farmland, irrigable"), "format": "pct",
        "decimals": 0, "unit_in_value": True, "scale": "linear", "ramp": RAMP_IRRIGABLE, "higher_is": "neutral",
        "source": "ine_censo_cultivos", "note": IRRIGABLE_NOTE,
        "description": tr(
            "La parte de la superficie agrícola al aire libre de la comarca agraria (sin los huertos para consumo "
            "propio) que es regable: la que la explotación podría regar con el agua y los equipos de que dispone "
            "normalmente, se riegue o no esa campaña (Censo Agrario 2020 del INE). Todos los hexágonos de una comarca "
            "llevan su cifra; en España, el {spain}. El censo pregunta el riego solo de la tierra al aire libre, así que "
            "los invernaderos (el Poniente almeriense, Níjar, Huelva) no están en la cifra: el tooltip da sus hectáreas "
            "aparte. Ceuta y Melilla son secreto estadístico.",
            "The share of the agricultural comarca's open-air farmland (without kitchen gardens) that is irrigable: "
            "land the holding could irrigate with the water and equipment it normally has, whether or not it was "
            "irrigated that season (INE's Censo Agrario 2020). Every hex of a comarca carries its figure; Spain: "
            "{spain}. The census asks about irrigation only for open-air land, so greenhouses (western Almería, Níjar, "
            "Huelva) are not in the figure: the tooltip gives their hectares apart. Ceuta and Melilla are statistical "
            "secrets.",
        ).format(spain=pct_text(spain_share)),
        "values": irrigable, "places_from": FILES[1],
        **national(spain_share, "source", 2),  # whole percents, as the comarcas'
        "units": comarca_units({c: irrigable_share(comarcas[c]) for c in codes}, {c: comarcas[c]["name"] for c in codes},
                               hexes, 2),
    }
    return [crops, irrigation], {
        FILES[0]: places_file([crops_name(c, comarcas[c]) for c in codes], labels),
        FILES[1]: places_file([irrigable_name(c, comarcas[c]) for c in codes], labels)}


# check(): facts any reader can check against the census, by province code (INE).
ANCHORS = {"olive": "23", "citrus": ("46", "12"), "rice": "41", "forage": "15"}


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both lenses, with indices into the categories and values on land only, and the split puts the
    crops where the census says they are: olive leads in most of Jaén, citrus in Valencia and Castellón, rice in
    Sevilla, forage in A Coruña. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    world = json.loads((web / "world.json").read_text())
    owner, fips = world["owner"], [s["fips"] for s in world["states"]]
    bad = [f"lens {i} missing" for i in ("crops", "irrigable") if i not in by_id]
    if bad:
        return [("FAIL", f"crops: {m}") for m in bad]
    crops, irrigation = by_id["crops"], by_id["irrigable"]
    ids = [c["id"] for c in crops["categories"]]
    for lens in (crops, irrigation):
        if any(v is not None and owner[c] < 0 for c, v in enumerate(lens["values"])):
            bad.append(f"lens {lens['id']}: values off land")
    if any(v is not None and not (isinstance(v, int) and 0 <= v < len(ids)) for v in crops["values"]):
        bad.append("lens crops: an index out of range")
    if bad:  # the anchors below read the values as indices
        return [("FAIL", f"crops: {m}") for m in bad]

    def province(code):
        return [crops["values"][c] for c, o in enumerate(owner) if o >= 0 and fips[o] in code
                and crops["values"][c] is not None]

    jaen = province(ANCHORS["olive"])
    olive = sum(ids[v] == "olive" for v in jaen)
    citrus = sum(ids[v] == "citrus" for v in province(ANCHORS["citrus"]))
    rice = sum(ids[v] == "rice" for v in province(ANCHORS["rice"]))
    coruna = Counter(ids[v] for v in province(ANCHORS["forage"]))
    if olive * 2 <= len(jaen):
        bad.append(f"olive leads in {olive} of Jaén's {len(jaen)} hexes, not most")
    if citrus < 20:
        bad.append(f"only {citrus} citrus hexes in Valencia and Castellón")
    if rice < 1:
        bad.append("no rice hex in Sevilla")
    if not coruna or coruna.most_common(1)[0][0] != "forage":
        bad.append(f"forage does not lead in A Coruña: {dict(coruna)}")
    if bad:
        return [("FAIL", f"crops: {m}") for m in bad]
    out = [("PASS", f"crops: olive leads in {olive} of Jaén's {len(jaen)} hexes, {citrus} citrus hexes in Valencia and "
                    f"Castellón, {rice} rice in Sevilla, forage leads in A Coruña ({coruna['forage']})")]
    food = by_id.get("food")
    if food:
        families = {n["name"]: n["family"] for n in load_interim("calidad_diferenciada")["names"]}
        wine = {k for k, n in enumerate(food["names"]) if families.get(pick(n, "es")) == "Vinos"}
        vines = [c for c, v in enumerate(crops["values"]) if v is not None and ids[v] == "vineyard"]
        inside = sum(any(k in wine for k in (food["labels"][c] or ())) for c in vines)
        out.append(("NOTE", f"crops: {inside} of {len(vines)} vineyard hexes lie in a wine DO area"))
    return out
