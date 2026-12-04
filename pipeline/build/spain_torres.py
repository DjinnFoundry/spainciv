"""The coastal watchtowers and the corsair raids on Spain's coast (the `_torres` interim), for the lens «Torres de la
costa» (lenses(), which spain.py adds to lenses.json) and the Unciv mod's raid event (spain_unciv_raids.py; DECISIONS
A232, E532, E533, F216, F217). The source is Wikidata (pipeline/sources/es/torres.py, wikidata_torres).

* **Coastal towers** (E532): a Wikidata watchtower whose point lies COAST_KM or less from Spain's coastline, the
  coastline and the distance being those of the beach lens (spain_playa.coastline and coast_distance: SIANE's outer
  boundary less the land borders, great-circle km to the nearest coast segment). An item with several points counts
  at the one nearest the coast. Each tower goes to the land hex at its point, or the nearest one next to it when the
  point falls on a sea hex (spain_named.shore_cell); its community is that of the SIANE municipality that holds the
  point (the hex's owner where none does, a tower on a rock off the shore).
* **Raids** (E533): a sack or slave raid with a corsair participant (CORSAIRS) whose point lies SACK_KM or less from
  the coast; its point is its own, or else its place's (P276), the one nearest the coast. Its name is its Spanish label
  and its English one (the Spanish where Wikidata has none), both without the year they may carry. The raids are a
  sample that volunteers have entered, never a record: the lens lists them in the tooltip and never counts them.
* **Hexes near the coast** (`near_cells`): the land hexes whose centre lies COAST_KM plus a hex's circumradius or less
  from the coast, the only ones where a coastal tower can stand; the lens leaves every other hex null (NULL_LABEL), so
  an inland hex never reads «none» for towers the rule never looked for.
* **Left out** (`left_out`, counts and QIDs by reason): `no_point` (a tower whose only point is "unknown value"),
  `inland` (a tower farther than COAST_KM), `no_hex` (a coastal tower or raid on land the map draws as sea, with no
  land hex beside it: Formentera, too small for a 10 km hex, and the city of Cádiz on its isthmus), `sack_not_corsair`
  (no participant in CORSAIRS), `sack_far` (farther than SACK_KM, or without any point).
* **Figures** for the lens's description and the Unciv Civilopedia: the coastal towers, the share of them that are Bien
  de Interés Cultural, the median distance from a coastal tower to its nearest neighbour (haversine) and the towers by
  community.

The lens counts towers per land hex near the coast in four categories (0, 1, 2, 3 or more), with spots (A181, A188),
and names the raids and then the towers of each hex in its tooltip (spain_named.named_counts, with the raids put first
in `labels`, so the tooltip's cut never hides one, and never in `values`).
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import date
from pathlib import Path

from ..core.geo import haversine_km
from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim, load_interim_payload, save_interim
from ..countries import active
from ..sources.es.provinces import COMMUNITY_OF
from . import lens_files
from .lenses import places_file
from .spain_named import named_counts, shore_cell
from .spain_personajes import Placer
from .spain_playa import coast_distance, coastline, sea_hex
from .texts_es import date_text

SOURCE = "wikidata_torres"
REQUIRES = ["_world", "siane", "natural_earth_es", SOURCE]
INTERIM = "_torres"
PRODUCES = [INTERIM]
COUNTRIES = ("es",)
LENS_ID = "torres"
# The tooltip lines (over 500 towers and raids, 17 kB of English) go to a file the map loads when the lens first opens
# (`places_from`, A46), so they stay out of lenses.json and its English layer (A297).
FILE = "torres_lugares"

COAST_KM = 5.0  # a watchtower this close to the sea or closer is a coastal one (E532)
SACK_KM = 10.0  # a raid this close to the sea or closer is on the coast (E533)
# The participants (P710) that make a sack a corsair raid (F217): the Ottoman Empire, the Regency of Algiers, the
# Hafsid dynasty, pirate, Barbary pirates.
CORSAIRS = {"Q12560": "Ottoman Empire", "Q3045696": "Regencia de Argel", "Q752662": "Hafsid dynasty",
            "Q10729326": "pirata", "Q899359": "Barbary pirates"}
REASONS = ("no_point", "inland", "no_hex", "sack_not_corsair", "sack_far")
TOP = 3  # the last category: three towers or more in a hex
# check()'s anchors: two towers on the very shore of Alicante, Torre del Gerro (Dénia) and Torre Punta del Cavall
# (Benidorm): each on a hex of the province (a hex carries the name of one municipality, which on this coast may be a
# neighbour's: Benidorm's shore hex is Polop's) and within ANCHOR_KM of the sea.
ANCHORS = (("Q11704653", "03"), ("Q6150247", "03"))
ANCHOR_KM = 0.5

NAME = tr("Torres de la costa", "Coastal watchtowers")
HEADING = tr("Torres de vigilancia a 5 km o menos del mar", "Watchtowers 5 km or less from the sea")
UNIT = tr("torres de vigilancia", "watchtowers")
UNIT_ONE = tr("torre de vigilancia", "watchtower")
COUNT = (tr("ninguna", "none"), tr("1 torre", "1 tower"), tr("2 torres", "2 towers"), tr("3 o más", "3 or more"))
# Night sea to the glow of a beacon fire (OKLCH hue 60° from L 0.32 to 0.85), used by no other heritage lens. The 0 is a
# dim slate so the few hexes with a tower stand out at the national view.
RAMP = ["#2b333d", "#9a4f22", "#e07a2e", "#ffc46b"]
# The map's tooltip joins a hex's lines with " · ", so a line uses none of its own.
TOWER_LINE = tr("{name} ({bic}{where})", "{name} ({bic}{where})")
DISTANCE = tr("a {km} km del mar", "{km} km from the sea")
SHORE = tr("en la orilla", "on the shore")  # a coast_km that rounds to 0.0
BIC_WORD = tr("BIC, ", "BIC heritage, ")
SACK_LINE = tr("{name}, {year}", "{name}, {year}")  # «Saqueo de Cullera, 1550» / «Sack of Cullera, 1550»
NULL_LABEL = tr("Lejos de la costa: la lente no cuenta las torres de interior",
                "Away from the coast: the lens leaves inland towers out")
NO_HEX = tr(" El mapa no muestra {n}, las de {places}, porque allí no tiene hexágonos de tierra.",
            " The map leaves out {n}, those of {places}, because it has no land hexes there.")
NOTE = tr("Solo las torres que Wikidata sitúa a 5 km o menos de la costa. Los saqueos se nombran, no se cuentan.",
          "Only the towers Wikidata places 5 km or less from the coast. Raids are named, not counted.")
DESCRIPTION = tr(
    "Torres de vigilancia de cada hexágono: los elementos de Wikidata de la clase torre de vigilancia (o de una de sus "
    "subclases) cuyo punto está a {km} km o menos de la línea de costa de España, la misma que usa la lente de la "
    "playa. Son {n} de los {items} elementos que Wikidata tiene en España; {bic} de ellas son Bien de Interés Cultural. "
    "Algunos faros y castillos que conservan una torre antigua cuentan porque Wikidata también los clasifica como torres "
    "de vigilancia. Entre una "
    "torre y la más cercana suele haber unos {spacing} km (mediana).{no_hex} Una torre con varios puntos cuenta en el más "
    "cercano al mar; si el punto cae en el agua, va al hexágono de tierra de al lado. El tooltip nombra también los "
    "saqueos de corsarios que Wikidata recoge a {sack_km} km o menos de la costa ({sacks}, de {first} a {last}): "
    "saqueos o incursiones esclavistas con participación del Imperio otomano, la Regencia de Argel, los hafsíes o "
    "piratas berberiscos. Esos saqueos son una muestra, no un registro, y no se cuentan. Lo editan voluntarios: la "
    "costa valenciana parece más vacía de lo que está porque Wikidata clasifica algunas de sus torres como torres "
    "fortificadas, otra clase; quedan fuera {inland} torres de interior y {blank} sin coordenadas conocidas. Fuente: "
    "Wikidata, consulta del {retrieved}.",
    "Watchtowers in each hex: the Wikidata items of the class watchtower (or one of its subclasses) whose point lies "
    "{km} km or less from Spain's coastline, the same the beach lens uses. That is {n} of the {items} items Wikidata has "
    "in Spain; {bic} of them are Bienes de Interés Cultural (BIC, Spain's highest heritage protection). Some lighthouses "
    "and castles that keep an old tower count because Wikidata also types them as watchtowers. From one tower to the "
    "nearest there are usually about {spacing} km (median).{no_hex} A tower with several points counts at the one nearest the sea; if the point falls in the water, it goes to the land hex beside it. The tooltip also names the corsair raids "
    "Wikidata records {sack_km} km or less from the coast ({sacks}, from {first} to {last}): sacks or slave raids with "
    "the Ottoman Empire, the Regency of Algiers, the Hafsids or Barbary pirates among the participants. Those raids are "
    "a sample, not a record, and are not counted. Volunteer-edited: the Valencian coast looks emptier than it is, "
    "because Wikidata types some of its towers as fortified towers, another class; {inland} inland towers and {blank} "
    "without known coordinates are left out. Source: Wikidata, queried on {retrieved}.")


def nearest(points: list, hits: list) -> tuple[tuple[float, float], float] | None:
    """(the point nearest the coast, its km) among an item's points and their coast_distance hits; None if none."""
    pairs = [(p, h[0]) for p, h in zip(points, hits) if h is not None]
    return min(pairs, key=lambda ph: ph[1]) if pairs else None


def sack_name(name: str) -> str:
    """«Saqueo de Cullera»: the label with a capital and without the year it may carry, which the lens and the
    Civilopedia write apart: at its end in Spanish («(1550)», «de 1531»), at its start or end in English («1587 Portmán
    raid», «Sack of X (1550)», «… of 1531»)."""
    base = re.sub(r"^\d{4}\s+|\s*(?:\(\d{4}\)|(?:de|of) \d{4})$", "", name).strip()
    return base[:1].upper() + base[1:]


def sack_title(s: dict) -> Text:
    """A raid of the interim's name in both languages."""
    return tr(s["name"], s["name_en"])


def is_corsair(sack: dict) -> bool:
    return any(p in CORSAIRS for p in sack["participants"])


def spacing_km(points: list[tuple[float, float]]) -> float | None:
    """The median great-circle distance from each point to its nearest other point."""
    if len(points) < 2:
        return None
    return statistics.median(min(haversine_km(p, q) for k, q in enumerate(points) if k != j) for j, p in enumerate(points))


def compute(data: dict, distance, place, community, near_cells=()) -> dict:
    """The `_torres` interim from the wikidata_torres interim. `distance(points)` is coast_distance against the coast
    (a hit (km, edge) or None per point), `place(lon, lat)` the hex (-1 for none), `community(lon, lat, cell)` the
    community's code and `near_cells` the land hexes near the coast. A coastal tower without a hex stays in `towers`
    with cell None, counted in the figures and left out of the lens (`left_out.no_hex`). Fails with the cause when no
    corsair raid or fewer than two coastal towers are left: the lens and the Unciv event need both."""
    left = {r: [] for r in REASONS}
    towers = []
    for t in data["towers"]:
        best = nearest(t["points"], distance(t["points"])) if t["points"] else None
        if best is None:
            left["no_point"].append(t["qid"])
            continue
        (lon, lat), km = best
        if km > COAST_KM:
            left["inland"].append(t["qid"])
            continue
        cell = place(lon, lat)
        if cell < 0:
            left["no_hex"].append(t["qid"])
        if not t["name"]:
            raise ValueError(f"{t['qid']} has no label: add it in Wikidata, or the lens cannot name it")
        towers.append({"qid": t["qid"], "name": t["name"], "lon": lon, "lat": lat, "coast_km": round(km, 1),
                       "cell": cell if cell >= 0 else None, "community": community(lon, lat, cell),
                       "municipality": t["municipality"],
                       "bic": t["bic"], "wiki": t["wiki"]})
    sacks = []
    for s in data["sacks"]:
        if not is_corsair(s):
            left["sack_not_corsair"].append(s["qid"])
            continue
        best = nearest(s["points"], distance(s["points"])) if s["points"] else None
        if best is None or best[1] > SACK_KM:
            left["sack_far"].append(s["qid"])
            continue
        (lon, lat), km = best
        cell = place(lon, lat)
        if cell < 0:
            left["no_hex"].append(s["qid"])
            continue
        if s["year"] is None or not s["name"]:
            raise ValueError(f"{s['qid']} ({s['name']}): a corsair raid without a year or a label")
        sacks.append({"qid": s["qid"], "name": sack_name(s["name"]), "name_en": sack_name(s["en"] or s["name"]),
                      "year": s["year"], "lon": lon,
                      "lat": lat, "coast_km": round(km, 1), "cell": cell,
                      "participants": [p for p in s["participants"] if p in CORSAIRS]})
    sacks.sort(key=lambda s: (s["year"], int(s["qid"][1:])))
    by_community = Counter(t["community"] for t in towers)
    spacing = spacing_km([(t["lon"], t["lat"]) for t in towers])
    if not sacks:
        raise ValueError(f"{SOURCE}: no corsair raid within {SACK_KM:g} km of the coast (left out: "
                         f"{len(left['sack_not_corsair'])} without a corsair participant, {len(left['sack_far'])} too far)")
    if spacing is None:
        raise ValueError(f"{SOURCE}: {len(towers)} coastal towers; the spacing between neighbours needs two or more")
    return {
        "towers": towers, "sacks": sacks,
        "rules": {"coast_km": COAST_KM, "sack_km": SACK_KM, "corsairs": sorted(CORSAIRS, key=lambda q: int(q[1:]))},
        "figures": {"n_coastal": len(towers), "n_placed": sum(t["cell"] is not None for t in towers),
                    "n_with_point": len(data["towers"]) - len(left["no_point"]),
                    "n_items": len(data["towers"]),
                    "bic_share": round(sum(t["bic"] for t in towers) / len(towers), 3) if towers else None,
                    "median_spacing_km": round(spacing, 1),
                    "by_community": dict(sorted(by_community.items()))},
        "left_out": {r: {"n": len(q), "qids": q} for r, q in left.items()},
        "near_cells": sorted(near_cells),
        "retrieved": data["retrieved"],
    }


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    siane = load_interim_payload("siane")["data"]
    coast, _ = coastline(siane, load_interim("natural_earth_es"), lambda p: sea_hex(grid, owner, world["water"], proj(*p)))
    municipalities = siane["municipalities"]
    placer = Placer(proj, grid, owner, municipalities)

    def community(lon: float, lat: float, cell: int) -> str | None:
        k = placer.index.locate(*proj(lon, lat))
        province = municipalities[k]["state_fips"] if k >= 0 else world["states"][owner[cell]] if cell >= 0 else None
        return COMMUNITY_OF.get(province)

    land = [c for c, o in enumerate(owner) if o >= 0]
    centres = coast_distance([proj.inverse(*grid.center(*grid.col_row(c))) for c in land], coast)
    near = [c for c, hit in zip(land, centres) if hit is not None and hit[0] <= COAST_KM + grid.radius]
    doc = compute(load_interim(SOURCE), lambda pts: coast_distance([tuple(p) for p in pts], coast),
                  lambda lon, lat: shore_cell(grid, owner, *proj(lon, lat)), community, near)
    save_interim(INTERIM, doc)
    f = doc["figures"]
    print(f"    {f['n_coastal']} coastal towers of {f['n_items']} items ({f['bic_share']:.0%} BIC, median spacing "
          f"{f['median_spacing_km']} km); {len(doc['sacks'])} corsair raids; left out "
          + ", ".join(f"{k} {v['n']}" for k, v in doc["left_out"].items()))


# ------------------------------------------------------------------ lens


def no_hex_text(doc: dict) -> Text | str:
    """The description's sentence on the coastal towers the map cannot show (NO_HEX), or nothing."""
    off = [t for t in doc["towers"] if t["cell"] is None]
    if not off:
        return ""
    return NO_HEX.format(n=len(off), places=and_list(sorted({t["municipality"] or t["name"] for t in off})))


def placed(doc: dict) -> list[dict]:
    """The coastal towers on a land hex of the map, in the interim's order: the lens's first names."""
    return [t for t in doc["towers"] if t["cell"] is not None]


def tower_line(t: dict) -> Text:
    where = SHORE if t["coast_km"] < 0.1 else DISTANCE.format(km=Num(t["coast_km"], 1))
    return TOWER_LINE.format(name=t["name"], bic=BIC_WORD if t["bic"] else "", where=where)


def hex_values(labels: list, n_towers: int, near: set[int]) -> list[int | None]:
    """Each hex's value: its towers (the labels below n_towers) capped at TOP, on a hex near the coast or one that
    names something; null at sea and on the other land hexes."""
    return [None if ls is None or (c not in near and not ls) else min(sum(k < n_towers for k in ls), TOP)
            for c, ls in enumerate(labels)]


def categories() -> list[dict]:
    return [{"id": k, "name": name, "color": RAMP[k]} for k, name in enumerate(COUNT)]


def lens(doc: dict, owner: list[int]) -> dict:
    """The lens «Torres de la costa» from the `_torres` interim: towers per land hex near the coast in categories 0 to
    TOP (TOP or more), the raids named and then the towers (labels only, never in values)."""
    sacks, f = doc["sacks"], doc["figures"]
    towers = placed(doc)
    named = named_counts([tower_line(t) for t in towers], [[t["cell"]] for t in towers], owner)
    names = named["names"] + [SACK_LINE.format(name=sack_title(s), year=str(s["year"])) for s in sacks]
    labels = named["labels"]
    raids: dict[int, list[int]] = {}
    for k, s in enumerate(sacks, start=len(towers)):
        raids.setdefault(s["cell"], []).append(k)
    for cell, ks in raids.items():
        labels[cell] = ks + labels[cell]
    left = doc["left_out"]
    description = DESCRIPTION.format(
        km=Num(COAST_KM), n=f["n_coastal"], items=f["n_items"], bic=sum(t["bic"] for t in doc["towers"]),
        no_hex=no_hex_text(doc),
        spacing=Num(round(f["median_spacing_km"]), None), sack_km=Num(SACK_KM), sacks=len(sacks),
        first=str(sacks[0]["year"]), last=str(sacks[-1]["year"]),  # years, never «1,397»
        inland=left["inland"]["n"], blank=left["no_point"]["n"],
        retrieved=retrieved_text(doc["retrieved"]))
    cats = categories()
    return {
        "id": LENS_ID, "group": "heritage", "name": NAME, "heading": HEADING, "icon": "l-torre", "emoji": "🗼",
        "unit": UNIT, "unit_one": UNIT_ONE, "format": "category", "scale": "linear", "domain": [0, len(cats) - 1],
        "ramp": [c["color"] for c in cats], "categories": cats, "spots": True, "higher_is": "neutral",
        "touch_details": True, "null_label": NULL_LABEL,
        "source": SOURCE, "also_sources": ["siane", "natural_earth_es"], "note": NOTE, "description": description,
        "values": hex_values(labels, len(towers), set(doc["near_cells"])), "names": names, "labels": labels,
    }


def retrieved_text(iso: str) -> Text:
    return date_text(date.fromisoformat(iso))


def lenses(world: dict) -> tuple[list[dict], dict]:
    """([the coastal watchtowers lens, its lines in FILE], {FILE: its places_from file}), for spain.py."""
    full = lens(load_interim(INTERIM), world["owner"])
    names, labels = full.pop("names"), full.pop("labels")
    # a places_from file has a hex's indices or null (spain_hacienda.check); a land hex with no tower is null there too
    return [{**full, "places_from": FILE}], {FILE: places_file(names, [ls or None for ls in labels])}


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The lens counts every coastal tower of the interim once, on its hex, and no raid; its values are those counts
    capped at TOP; the anchors sit on the shore of their province; every raid lies SACK_KM or less from the coast.
    NOTE lines for what was left out. Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    web = Path(web_dir)
    by_id = lens_files.lenses_by_id(web)
    if LENS_ID not in by_id:
        return [("FAIL", f"{LENS_ID}: lens missing from lenses.json")]
    try:
        doc = load_interim(INTERIM)
    except FileNotFoundError:
        return [("NOTE", f"{LENS_ID}: no {INTERIM} interim; the lens is not checked against it")]
    world = json.loads((web / "world.json").read_text())
    path = web / f"{by_id[LENS_ID].get('places_from')}.json"
    if not path.exists():
        return [("FAIL", f"{LENS_ID}: no {path.name} for its tooltip lines")]
    places = json.loads(path.read_text())
    labels = [ls if ls is not None or o < 0 else [] for ls, o in zip(places["labels"], world["owner"])]  # land: []
    return check_lens({**by_id[LENS_ID], "names": places["names"], "labels": labels}, doc, [world["states"][o]["fips"] if o >= 0 else None for o in world["owner"]])


def check_lens(lens: dict, doc: dict, province: list[str | None]) -> list[tuple[str, str]]:
    """check() on a lens and the interim; `province` is each hex's province code (None off Spain)."""
    towers, sacks, labels, values = placed(doc), doc["sacks"], lens["labels"], lens["values"]
    n = len(towers)
    bad = []
    if len(lens["names"]) != n + len(sacks):
        bad.append(f"{len(lens['names'])} names for {n} towers and {len(sacks)} raids")
    counted = [None if ls is None else sum(k < n for k in ls) for ls in labels]
    if sum(c or 0 for c in counted) != n:
        bad.append(f"the hexes list {sum(c or 0 for c in counted)} towers, not the {n} placed")
    if off := [c for c, (v, w) in enumerate(zip(values, hex_values(labels, n, set(doc["near_cells"])))) if v != w]:
        bad.append(f"{len(off)} hexes whose value is not their towers capped at {TOP} ({off[:5]})")
    if misplaced := [t["qid"] for k, t in enumerate(towers) if k not in (labels[t["cell"]] or [])]:
        bad.append(f"towers not on their hex: {misplaced[:5]}")
    if misplaced := [s["qid"] for k, s in enumerate(sacks, start=n) if k not in (labels[s["cell"]] or [])]:
        bad.append(f"raids not on their hex: {misplaced[:5]}")
    by_qid = {t["qid"]: t for t in towers}
    for q, code in ANCHORS:
        t = by_qid.get(q)
        if t is None or province[t["cell"]] != code or t["coast_km"] > ANCHOR_KM:
            bad.append(f"{q} is not on the shore of province {code}")
    if far := [s["qid"] for s in sacks if s["coast_km"] > SACK_KM]:
        bad.append(f"raids farther than {SACK_KM:g} km from the coast: {far}")
    out = [("NOTE", f"{LENS_ID}: left out " + ", ".join(f"{k} {v['n']}" for k, v in doc["left_out"].items())
                    + f"; raids left out as too far: {', '.join(doc['left_out']['sack_far']['qids']) or 'none'}")]
    if bad:
        return out + [("FAIL", f"{LENS_ID}: {m}") for m in bad]
    hexes = sum(1 for c in counted if c)
    return out + [("PASS", f"{LENS_ID}: {n} coastal towers in {hexes} hexes, {len(sacks)} raids named; "
                           + ", ".join(f"{q} on the shore of {code}" for q, code in ANCHORS))]
