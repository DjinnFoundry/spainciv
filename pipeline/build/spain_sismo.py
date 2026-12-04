"""sismo.json: how hard the ground can shake and when the houses were built, side by side, for the lenses «Aceleración
sísmica» and «Viviendas anteriores a…» and the panel «¿Aguanta tu casa?» (web/js/ext/sismo; DECISIONS A272-A273,
E572-E575, F236-F237).

A lazy file that only the extension reads; nothing in lenses.json or world.json changes, and no figure mixes the two
measures (A273).

* **PGA** (E572): each land hex takes the IGN calculator's PGA at its centre (sources/es/ign_peligrosidad.pga_at; the
  Canaries keep their real lon/lat through the inset projection), in thousandths of g; null when one of the four
  grid nodes around it is missing. `provinces[code].pga` is [min, median, max] over the province's land hexes.
* **Houses** (E573): main dwellings by the year their building was built (INE, Census 2021). The units are the 151
  municipalities INE lists and the rest of each province (the province minus its listed municipalities,
  ine_daily.rest_of_provinces); a hex takes the unit of the municipality at its centre (world `county`). A listed
  municipality at the centre of no hex claims one near it (claims()); the few that find none stay in their province's
  rest (FOLDED). A unit with no dwellings of known year has no entry and its hexes no value. The default cut is the first band edge at
  which Spain's main dwellings built before it reach half of those with a known year.
* **Earthquakes** (E574): the catalogue's rows of intensity VII or more, each on the hex of its epicentre when that
  hex is Spanish land; the others count in `left_out` (abroad: outside the grid, on foreign land or hidden under the
  Canary inset; sea: a water hex).
"""

from __future__ import annotations

import gzip
import json
import math
import statistics
from collections import Counter
from datetime import date
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es import ign_peligrosidad as pga_src, ign_terremotos as quake_src
from ..sources.es.ine_censo_viviendas import HOMEPAGES
from ..sources.es.ine_daily import rest_of_provinces
from ..sources.es.provinces import PROVINCES, display_name
from .texts_es import date_text
from .world import WATER

PGA, QUAKES, HOMES = "ign_peligrosidad", "ign_terremotos", "ine_censo_viviendas"
SOURCES = [PGA, QUAKES, HOMES]
REQUIRES = ["_world", "siane", *SOURCES]
FILE = "sismo.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)
VERSION = 1
MILLI = 1000
PGA_RANGE = (0.0, 0.3)  # g: every node of the grid must be inside
MIN_COVER = 0.99  # share of land hexes with a PGA
CLAIM_KM = 10.0  # map units are km: a listed municipality without a hex may claim one whose centre is this close
# Land hexes allowed without a PGA, with why.
EXPLAINED: dict[int, str] = {
    23326: "El Hierro's west end (Frontera, 38048): the IGN grid has no node at 18.0 W 27.9 N, one of the four around "
           "the hex's centre, so the calculator gives no value there",
}
# Listed municipalities left in the rest of their province (claims() finds no hex for them), with why.
FOLDED: dict[str, str] = {
    **{code: f"{name}: every land hex within {CLAIM_KM:g} km is the only hex of another listed municipality (Barcelona, "
             "Sant Boi, Sabadell, Sant Cugat) or went to a neighbour with fewer options"
       for code, name in (("08101", "L'Hospitalet de Llobregat"), ("08169", "El Prat de Llobregat"),
                          ("08245", "Santa Coloma de Gramenet"), ("08266", "Cerdanyola del Vallès"),
                          ("08301", "Viladecans"))},
    "11012": "Cádiz: the hex over the city is sea on this map and the nearest land hex of the province is 13 km away",
    "29025": "Benalmádena: its one hex within reach went to Fuengirola, which had the same single option and more "
             "dwellings",
}
# check()'s anchors: nodes of the grid recomputed through pga_at (a point on a node takes the node's value).
ANCHORS = [("Lorca", -1.7, 37.7, 0.19203), ("Granada", -3.6, 37.2, 0.25824), ("Madrid", -3.7, 40.4, 0.01533)]
QUAKE_ANCHORS = [("1979", "18", "Arenas del Rey 1884"), ("1060340", "30", "Lorca 2011")]
NODE_COUNT = (7047, 0.01)  # the grid's node count when this was written, and the change check() lets pass
SIZE_LIMIT_KB = 60  # gzip
BANDS = {"es": ("Antes de {to}", "De {a} a {b}"), "en": ("Before {to}", "{a} to {b}")}
# The floor of 0.04 g: nodes in these boxes (lon10, lat10) are in the Balearics or the Canaries.
ISLAND_BOXES = [(-185, 270, -130, 300), (10, 380, 45, 410)]


# --- PGA -------------------------------------------------------------------------------------------------------------

def land_cells(world: dict) -> list[int]:
    return [i for i, o in enumerate(world["owner"]) if o >= 0]


def centres(world: dict, cells: list[int]) -> list[tuple[float, float]]:
    """(lon, lat) of each hex's centre."""
    proj, grid = active().world_projection(world), HexGrid(**world["grid"])
    return [proj.inverse(*grid.center(*grid.col_row(c))) for c in cells]


def pga_cells(world: dict, nodes: dict) -> list[int | None]:
    """Each hex's PGA in thousandths of g (E572): None off land or without the four nodes."""
    out: list[int | None] = [None] * len(world["owner"])
    cells = land_cells(world)
    for c, (lon, lat) in zip(cells, centres(world, cells)):
        v = pga_src.pga_at(nodes, lon, lat)
        out[c] = None if v is None else round(v * MILLI)
    return out


def province_pga(world: dict, pga: list[int | None]) -> dict[str, dict]:
    """{province: {"pga": [min, median, max]}} over its land hexes with a value."""
    by: dict[str, list[int]] = {}
    for c, o in enumerate(world["owner"]):
        if o >= 0 and pga[c] is not None:
            by.setdefault(world["states"][o], []).append(pga[c])
    return {p: {"pga": [min(v), round(statistics.median(v)), max(v)]} for p, v in sorted(by.items())}


def on_island(lon10: int, lat10: int) -> bool:
    return any(x0 <= lon10 <= x1 and y0 <= lat10 <= y1 for x0, y0, x1, y1 in ISLAND_BOXES)


# --- houses ----------------------------------------------------------------------------------------------------------

def flat(c: dict) -> dict[str, int]:
    """A unit's counts as one flat dict, for rest_of_provinces."""
    return {**{f"b{k}": v for k, v in enumerate(c["principal"])}, "no_consta": c["no_consta"], "total": c["total"]}


def unflat(d: dict[str, int], n: int) -> dict:
    return {"principal": [d[f"b{k}"] for k in range(n)], "no_consta": d["no_consta"], "total": d["total"]}


def band_names(bands: list[dict]) -> list[Text]:
    def one(b, lang):
        before, between = BANDS[lang]
        return before.format(to=b["to"] + 1) if b["from"] is None else between.format(a=b["from"], b=b["to"])
    return [Text(es=one(b, "es"), en=one(b, "en")) for b in bands]


def default_cut(principal: list[int], bands: list[dict]) -> int:
    """The first band edge (a band's first year) at which the dwellings built before it reach half of those with a
    known year (E573)."""
    total, acc = sum(principal), 0
    for k, v in enumerate(principal[:-1]):
        acc += v
        if 2 * acc >= total:
            return bands[k + 1]["from"]
    return bands[-1]["from"]


def rest_name(province: str) -> Text:
    """'Resto de la provincia de Murcia' (the unit's `rest_of` lists the municipalities it leaves out)."""
    return tr("Resto de la provincia de {name}", "Rest of the province of {name}").format(
        name=display_name(PROVINCES[province][1]))


def claims(world: dict, listed: dict[str, int], points: dict[str, tuple[float, float]]) -> tuple[dict[int, str], list[str]]:
    """Hexes for the listed municipalities that own none (E573): ({cell: code}, the codes left without one).

    `listed` maps each listed municipality to its main dwellings and `points` to its SIANE centre in map units. A
    municipality without a hex claims a land hex of its province: the one where most of the hex's seven county samples
    fall in it, else the nearest whose centre is within CLAIM_KM of its own. It never takes a hex another one claimed,
    nor the last hex of another listed municipality. The one with the fewest such hexes chooses first, then the one
    with more dwellings. One that finds none stays in the rest of its province (`folded`)."""
    grid, owner, county, counties = HexGrid(**world["grid"]), world["owner"], world["county"], world["counties"]
    samples = world.get("county_samples") or [[] for _ in owner]
    code_of = lambda c: counties[county[c]] if county[c] is not None and county[c] >= 0 else None  # noqa: E731
    land = [c for c, o in enumerate(owner) if o >= 0]
    hexes = Counter(code_of(c) for c in land)
    index = {code: k for k, code in enumerate(counties)}

    def options(code: str) -> list[int]:
        """The hexes `code` may claim, best first."""
        mine = [c for c in land if world["states"][owner[c]] == code[:2]]
        k = index.get(code)
        hits = {c: sum(x == k for x in samples[c]) for c in mine} if k is not None else {}
        x0, y0 = points.get(code, (math.inf, math.inf))
        dist = {c: math.dist(grid.center(*grid.col_row(c)), (x0, y0)) for c in mine}
        pool = [c for c in mine if (hits.get(c) or dist[c] <= CLAIM_KM)
                and not (code_of(c) in listed and hexes[code_of(c)] <= 1)]
        return sorted(pool, key=lambda c: (-hits.get(c, 0), dist[c], c))

    pools = {m: options(m) for m in listed if not hexes[m]}
    taken: dict[int, str] = {}
    folded: list[str] = []
    for code in sorted(pools, key=lambda m: (len(pools[m]), -listed[m], m)):  # the fewest options first
        for c in pools[code]:
            cur = code_of(c)
            if c in taken or (cur in listed and hexes[cur] <= 1):
                continue
            taken[c] = code
            hexes[cur] -= 1
            hexes[code] += 1
            break
        else:
            folded.append(code)
    return taken, sorted(folded)


def units(homes: dict, names: dict[str, str] | None = None, folded: list[str] = ()) -> list[dict]:
    """The listed municipalities that have a hex, then the rest of each province that has dwellings of known year left
    (E573). A listed municipality in `folded` (no hex for it, see claims) stays in its province's rest, which names it
    in `with`; `rest_of` names those taken out. A municipality is named as the map names it (`names`, SIANE's, by INE
    code), else as INE writes it."""
    names = names or {}
    n = len(homes["bands"])
    munis = {code: m for code, m in homes["municipalities"].items() if code not in folded}
    provinces = {p: flat(c) for p, c in homes["provinces"].items()}
    rest = rest_of_provinces(provinces, {code: flat(c) for code, c in munis.items()})
    name = lambda code, m: names.get(code) or display_name(m["name"])  # noqa: E731
    out = [{"code": code, "name": name(code, m), "province": code[:2],
            **{k: m[k] for k in ("principal", "no_consta", "total")}} for code, m in sorted(munis.items())]
    for p, r in sorted(rest.items()):
        c = unflat(r, n)
        if sum(c["principal"]) == 0:
            continue
        inside = [name(code, homes["municipalities"][code]) for code in folded if code[:2] == p]
        out.append({"code": f"{p}r", "name": rest_name(p), "province": p, **c,
                    "rest_of": sorted(code for code in munis if code[:2] == p), **({"with": inside} if inside else {})})
    return out


def unit_of_cells(world: dict, units_: list[dict], claimed: dict[int, str] | None = None) -> list[int | None]:
    """Each land hex's unit (index into units_): the municipality that claimed it, else its municipality's when INE
    lists it, else its province's rest."""
    index = {u["code"]: k for k, u in enumerate(units_)}
    claimed = claimed or {}
    out: list[int | None] = [None] * len(world["owner"])
    for c, o in enumerate(world["owner"]):
        k = world["county"][c]
        if o < 0 or k is None or k < 0:
            continue
        code = claimed.get(c) or world["counties"][k]
        out[c] = index.get(code, index.get(f"{code[:2]}r"))
    return out


# --- earthquakes -----------------------------------------------------------------------------------------------------

def place(world: dict, proj, grid: HexGrid, lon: float, lat: float) -> int | str:
    """The Spanish land hex of an epicentre, or 'abroad' / 'sea'."""
    if proj.occluded(lon, lat):
        return "abroad"
    c = grid.cell_at(*proj(lon, lat))
    if c < 0:
        return "abroad"
    o = world["owner"][c]
    if o >= 0:
        return c
    return "sea" if o == WATER else "abroad"


def quakes(world: dict, events: list[dict]) -> tuple[list[dict], dict[str, int]]:
    proj, grid = active().world_projection(world), HexGrid(**world["grid"])
    left = {"abroad": 0, "sea": 0}
    out = []
    for e in events:
        at = place(world, proj, grid, e["lon"], e["lat"])
        if isinstance(at, str):
            left[at] += 1
            continue
        q = {"id": e["id"], "date": e["date"], "int": e["int"], "int_n": e["int_n"], "place": e["place"], "cell": at,
             "province": world["states"][world["owner"][at]]}
        if e["mag"] is not None:
            q["mag"] = e["mag"]
            if e["mag_type"]:
                label, estimate = quake_src.MAG_TYPES[e["mag_type"]]
                q["mag_type"] = label
                if estimate:
                    q["mag_est"] = True
        out.append(q)
    return out, left


# --- texts -----------------------------------------------------------------------------------------------------------

def texts(floor: int, islands: int, rows: int, left: dict) -> tuple[Text, dict[str, Text]]:
    rules = tr(
        "Suelo: la aceleración máxima del suelo (PGA, en g) para un periodo de retorno de 475 años que calcula el IGN "
        "(mapa de 2016 propuesto en el Anejo Nacional del Eurocódigo 8). Cada hexágono de tierra toma el valor de la "
        "calculadora del IGN en su centro, con su misma fórmula: los cuatro nodos de la rejilla de 0,1° que lo rodean, "
        "pesados por el inverso de la distancia. Casas: las viviendas principales del Censo de 2021 del INE por año de "
        "construcción del edificio. El INE publica el municipio solo para las capitales de provincia y los de más de "
        "50.000 habitantes; el resto de cada provincia es la provincia menos esos municipios. Cada hexágono toma la "
        "unidad del municipio que está en su centro. Un municipio publicado que no está en el centro de ningún "
        "hexágono toma uno de su provincia: el que más ocupa o, si no, el más cercano a menos de 10 km, sin quitarle a "
        "otro municipio publicado su único hexágono. Los que no encuentran ninguno se quedan en el resto de su "
        "provincia. Las viviendas sin año («No consta») no entran en los "
        "porcentajes. Terremotos: los del catálogo del IGN con intensidad VII o más desde 1370, cada uno en el "
        "hexágono de su epicentro si es tierra española.",
        "Ground: the peak ground acceleration (PGA, in g) for a 475-year return period that the IGN computes (2016 "
        "map proposed in the Spanish National Annex to Eurocode 8). Each land hex takes the IGN calculator's value at "
        "its centre, with the same formula: the four nodes of the 0.1° grid around it, weighted by the inverse of the "
        "distance. Houses: the main dwellings of INE's 2021 Census by the year their building was built. INE "
        "publishes municipalities only for the provincial capitals and those of more than 50,000 inhabitants; the rest "
        "of each province is the province minus those municipalities. Each hex takes the unit of the municipality at its "
        "centre. A published municipality at the centre of no hex takes one of its province: the one it covers most "
        "or, failing that, the nearest within 10 km, without taking the only hex of another published municipality. "
        "Those that find none stay in the rest of their province. Dwellings without a year (INE: \"No consta\") are "
        "left out of the shares. Earthquakes: those of "
        "the IGN catalogue with intensity VII or more since 1370, each on the hex of its epicentre when it is Spanish "
        "land.")
    notes = {
        "no_index": tr(
            "Sumar o cruzar estas dos medidas no da el riesgo de una casa. Este mapa no sabe cómo está hecha cada una "
            "ni sobre qué suelo está.",
            "Adding or crossing these two measures does not give a house's risk. This map does not know how each one "
            "is built or what ground it stands on."),
        "pga": tr(
            "Cuánto puede moverse el suelo según el IGN; no dice nada de los edificios. La edad de las casas está en "
            "«Viviendas anteriores a…».",
            "How much the ground can move according to the IGN; it says nothing about buildings. The age of the houses "
            "is in \"Homes built before…\"."),
        "floor": tr(
            "En la rejilla del IGN, {n} nodos valen exactamente 0,04 g; {islands} de ellos están en Baleares y "
            "Canarias. El mapa los muestra tal cual.",
            "In the IGN grid, {n} nodes are exactly 0.04 g; {islands} of them are in the Balearics and the Canaries. "
            "The map shows them as they are.").format(n=floor, islands=islands),
        "units": tr(
            "Un hexágono mide 10 km y toma una sola unidad, así que una ciudad pequeña junto a otra grande puede no "
            "tener hexágono propio.",
            "A hex is 10 km across and takes a single unit, so a small city next to a big one may have no hex of its "
            "own."),
        "intensity": tr(
            "La intensidad mide lo que se sintió y los daños en un lugar, en números romanos; la magnitud mide la "
            "energía y falta en la mayoría de los terremotos antiguos. El umbral de VII es una convención de este "
            "mapa.",
            "Intensity measures what was felt and the damage in a place, in Roman numerals; magnitude measures the "
            "energy and is missing for most old earthquakes. The threshold of VII is a convention of this map."),
        "before_1370": tr(
            "De {rows} terremotos de intensidad VII o más en la zona de búsqueda (latitud 26 a 45, longitud −20 a 6), "
            "{abroad} tienen el epicentro fuera de la tierra española del mapa (hexágonos de 10 km) y {sea} en el mar. "
            "Los anteriores a 1370 están en un documento aparte del IGN y no entran.",
            "Of {rows} earthquakes of intensity VII or more in the search area (latitude 26 to 45, longitude −20 to "
            "6), {abroad} have their epicentre off the map's Spanish land (10 km hexes) and {sea} at sea. Those before "
            "1370 are in a separate IGN document and are not included.").format(rows=rows, abroad=left["abroad"], sea=left["sea"]),
    }
    return rules, notes


LINKS = {"pga": pga_src.HOMEPAGE, "book": pga_src.BOOK_DOI, "catalogue": quake_src.DOI,
         "intensity": quake_src.INTENSITY_URL, "magnitude": quake_src.MAGNITUDE_TYPES_URL,
         "ine_prov": HOMEPAGES["provinces"], "ine_muni": HOMEPAGES["municipalities"]}


# --- build -----------------------------------------------------------------------------------------------------------

def compose(world: dict, grid_src: dict, catalogue: dict, homes: dict, siane: list[dict]) -> dict:
    nodes = {(x, y): p for x, y, p in grid_src["nodes"]}
    pga = pga_cells(world, nodes)
    proj = active().world_projection(world)
    listed = {code: sum(m["principal"]) for code, m in homes["municipalities"].items()}
    points = {m["geoid"]: proj(*m["centre"]) for m in siane if m["geoid"] in listed}
    claimed, folded = claims(world, listed, points)
    us = units(homes, {m["geoid"]: m["name"] for m in siane}, folded)
    qs, left = quakes(world, catalogue["events"])
    floor_islands = sum(on_island(x, y) for x, y, p in grid_src["nodes"] if round(p * MILLI, 6) == pga_src.FLOOR)
    rules, notes = texts(grid_src["floor_nodes"], floor_islands, catalogue["rows"], left)
    bands = homes["bands"]
    band_text = band_names(bands)
    land = [v for c, v in enumerate(pga) if world["owner"][c] >= 0 and v is not None]
    return {
        "version": VERSION, "sources": SOURCES, "vintage": vintage_text(catalogue["retrieved"]),
        "pga": pga, "pga_domain": [0, max(land)], "pga_floor_nodes": grid_src["floor_nodes"],
        "bands": [{"id": str(b["from"] or 0), "from": b["from"], "to": b["to"], "name": band_text[k]}
                  for k, b in enumerate(bands)],
        "cuts": [b["from"] for b in bands[1:]], "default_cut": default_cut(homes["spain"]["principal"], bands),
        "spain": homes["spain"], "units": us, "unit_of": unit_of_cells(world, us, claimed), "folded": folded,
        "provinces": province_pga(world, pga), "quakes": qs, "left_out": left, "rows": catalogue["rows"],
        "min_intensity": quake_src.MIN_INTENSITY, "first_year": quake_src.FIRST_YEAR,
        "rules": rules, "notes": notes, "links": LINKS,
    }


def vintage_text(retrieved: str) -> Text:
    """The three sources' editions: the 2016 hazard map, the catalogue on the day it was searched, the 2021 census."""
    return tr("IGN, peligrosidad sísmica de 2016 y catálogo de terremotos a {day} · INE, Censo de Población y Viviendas "
              "2021", "IGN, 2016 seismic hazard map and earthquake catalogue as of {day} · INE, 2021 Population and "
              "Housing Census").format(day=date_text(date.fromisoformat(retrieved)))


def build() -> None:
    world = load_interim("_world")
    doc = compose(world, *(load_interim(s) for s in SOURCES), load_interim("siane")["municipalities"])
    print(f"    {sum(v is not None for v in doc['pga'])} hexes with a PGA (max {doc['pga_domain'][1]} mg), "
          f"{len(doc['units'])} housing units ({len(doc['folded'])} listed municipalities without a hex: "
          f"{', '.join(doc['folded'])}), default cut {doc['default_cut']}, {len(doc['quakes'])} earthquakes on "
          f"land; left out {doc['left_out']}")
    write_web(FILE, doc)


# --- check -----------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """sismo.json against its invariants and the interims (section 5 of the plan). Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / FILE
    if not path.exists():
        return [("FAIL", f"{FILE} not built (run: build spain_sismo)")]
    try:
        grid_src, catalogue, homes = [load_interim(s) for s in SOURCES]
    except FileNotFoundError as e:
        return [("FAIL", f"{FILE}: {e}")]
    world = load_interim("_world")
    size = len(gzip.compress(path.read_bytes()))
    return check_doc(json.loads(path.read_text()), world, grid_src, catalogue, homes, size)


def check_doc(d: dict, world: dict, grid_src: dict, catalogue: dict, homes: dict, gz_size: int = 0) -> list[tuple[str, str]]:
    bad, out = [], []
    nodes = {(x, y): p for x, y, p in grid_src["nodes"]}
    if off := [n for n, p in nodes.items() if not PGA_RANGE[0] <= p <= PGA_RANGE[1]]:
        bad.append(f"{len(off)} grid nodes outside {PGA_RANGE} g")
    expected, tolerance = NODE_COUNT
    if abs(len(nodes) - expected) > tolerance * expected:
        bad.append(f"the grid has {len(nodes)} nodes, not about {expected}: the IGN file changed")
    for name, lon, lat, want in ANCHORS:
        got = pga_src.pga_at(nodes, lon, lat)
        if got is None or abs(got - want) > 1e-9:
            bad.append(f"PGA at {name} ({lon}, {lat}) is {got}, not {want}")
    owner = world["owner"]
    land = [c for c, o in enumerate(owner) if o >= 0]
    missing = [c for c in land if d["pga"][c] is None and c not in EXPLAINED]
    if missing:
        bad.append(f"{len(missing)} land hexes without a PGA ({missing[:5]})")
    if sum(d["pga"][c] is not None for c in land) < MIN_COVER * len(land):
        bad.append(f"fewer than {MIN_COVER:.0%} of land hexes have a PGA")
    if d["pga_floor_nodes"] != grid_src["floor_nodes"]:
        bad.append(f"pga_floor_nodes {d['pga_floor_nodes']} is not the interim's {grid_src['floor_nodes']}")
    if len(homes["provinces"]) != len(PROVINCES) or len(homes["municipalities"]) != 151:
        bad.append(f"{len(homes['provinces'])} provinces and {len(homes['municipalities'])} municipalities, not 52 and 151")
    for u in d["units"] + [{"code": "ES", **d["spain"]}]:
        if sum(u["principal"]) != u["total"] - u["no_consta"]:
            bad.append(f"{u['code']}: the bands do not add up to its total less «No consta»")
    for k in range(len(d["bands"])):
        if sum(p["principal"][k] for p in homes["provinces"].values()) != d["spain"]["principal"][k]:
            bad.append(f"the provinces do not add up to Spain in band {k}")
    own = {u["code"] for u in d["units"] if "rest_of" not in u}
    with_hex = {d["units"][k]["code"] for k in d["unit_of"] if k is not None}
    if no_hex := sorted(set(homes["municipalities"]) - (own & with_hex) - (set(d["folded"]) & set(FOLDED))):
        bad.append(f"{len(no_hex)} listed municipalities without a hex and not in FOLDED ({', '.join(no_hex[:6])})")
    if stale := sorted(set(FOLDED) - set(d["folded"])):
        bad.append(f"FOLDED lists {', '.join(stale)}, which now have a hex")
    if d["default_cut"] != default_cut(d["spain"]["principal"], homes["bands"]):
        bad.append(f"default_cut {d['default_cut']} is not the half rule's")
    if len(d["quakes"]) + sum(d["left_out"].values()) != catalogue["rows"] or d["rows"] != catalogue["rows"]:
        bad.append(f"{len(d['quakes'])} earthquakes and {d['left_out']} left out do not add up to {catalogue['rows']} rows")
    by_id = {q["id"]: q for q in d["quakes"]}
    for qid, prov, label in QUAKE_ANCHORS:
        q = by_id.get(qid)
        if not q or owner[q["cell"]] < 0 or world["states"][owner[q["cell"]]] != prov:
            bad.append(f"{label} (event {qid}) is not on a hex of province {prov}")
    if gz_size > SIZE_LIMIT_KB * 1000:
        bad.append(f"{gz_size / 1e3:.0f} kB gzipped, above {SIZE_LIMIT_KB} kB")
    out.append(("NOTE", f"{FILE}: {grid_src['floor_nodes']} grid nodes at exactly 0.04 g; left out {d['left_out']}; "
                        f"{len(d['folded'])} listed municipalities without a hex stay in their province's rest "
                        f"({', '.join(d['folded'])})"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad))]
    with_pga = sum(d["pga"][c] is not None for c in land)
    return out + [("PASS", f"{FILE}: {with_pga} of {len(land)} land hexes with a PGA (max {d['pga_domain'][1]} mg), {len(d['units'])} "
                           f"housing units, default cut {d['default_cut']}, {len(d['quakes'])} earthquakes on land, "
                           f"{gz_size / 1e3:.0f} kB gzipped")]
