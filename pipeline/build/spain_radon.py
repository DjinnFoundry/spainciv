"""«Radón en casa»: the CSN's radon potential on Spain's hexes, with the building code's zone of each municipality
(DECISIONS A386, A387, E695-E697).

* **Lens** (`lenses()`, called by spain.py with its population weights): one categorical lens in the group "hazards".
  Each of the CSN's five classes (sources/es/csn_radon.py) is projected and its area spread over the hexes
  (geo.polygon_cells, STEP_KM). A land hex takes the class that covers most of the area the CSN maps in it, in km² on
  the map; on a tie the higher class (A386). A land hex no class touches is null.
* **radon.json** (written by `lenses()`, a `places_from` file): the tooltip lines. Per hex, first the classes at or over
  MIN_LINE of the mapped area, largest first, in tens of percent by largest remainder so they never add up to more
  than 100 % (share_lines); then the hex's municipalities that the Código Técnico de la Edificación lists in zone I or
  II (sources/es/cte_radon.py), one line per zone with all of them, by residents on the hex, most first, so every
  listed municipality with residents shows on each hex where it has them. Names are SIANE's, as the tooltip's header
  writes them. The file is written here, not by a builder of its own, so the polygons are spread over
  the hexes once and the municipalities come from spain.py's weights.
* **INTERIM** (`_radon`): each class's km² per hex and the zone and INE codes of each zone line, so check() verifies
  the lens and every line without spreading the polygons again (that took about 150 s).

check() fails on a value or a line that disagrees with the interims, a value off land, a label without a value, a
class's km² that drift from the CSN's own areas, a land share of a class that drifts from them, coverage under
MIN_COVER, a listed municipality with residents that no hex shows, or a source of the lens without a vintage.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.geo import polygon_cells, ring_area
from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, num, tr
from ..core.store import load_interim, read_web, save_interim, write_web
from ..countries import active
from . import lens_files
from .lenses import land_km2, places_file
from .spain_daily import share_text

SOURCE = "csn_radon"
CTE = "cte_radon"
SOURCES = [SOURCE, CTE]  # what spain.py needs for the lens (ine_padron and siane are already there)
FILE = "radon"
INTERIM = "_radon"
PRODUCES = [f"{FILE}.json", INTERIM]
COUNTRIES = ("es",)
LENS_ID = "radon"

STEP_KM = 0.5  # scanline step of polygon_cells (A94)
ROUND = 0.1  # the share lines are in tens of percent
MIN_LINE = 0.05  # a class under this share of a hex's mapped area gets no line
WHOLE = 0.995  # a class on at least this share is «en toda el área cartografiada»
MAX_LINES = 7  # five share lines and two zone lines at most
CELL_DIGITS = 5  # km² per hex and class in INTERIM
MIN_COVER = 0.99  # check: share of the land hexes that must have a class
MAX_DRIFT = 0.02  # check: each class's share of the hexes' land may differ from the CSN's by this much
AREA_TOLERANCE = 0.01  # check: each class's km² over the hexes may differ from the CSN's Shape_Area by this much
REFERENCE = 300  # Bq/m³, the reference level of RD 1029/2022 and the CTE

# The five classes in the order of the CSN's table (csn_radon.CATEGORIES): (id, name, colour, low, high).
# A 5-step ramp of one warm hue, pale to deep orange, validated with the dataviz validator against the sea and the grey
# land of the dark map (E695).
_HIGH = tr(", por encima del nivel de referencia de 300 Bq/m³", ", above the reference level of 300 Bq/m³")
CATEGORIES = [
    ("hasta_100", tr("Menos de 100 Bq/m³", "Under 100 Bq/m³"), "#ffeec7", None, 100),
    ("101_200", tr("De 101 a 200 Bq/m³", "101 to 200 Bq/m³"), "#feca84", 101, 200),
    ("201_300", tr("De 201 a 300 Bq/m³", "201 to 300 Bq/m³"), "#f8a34d", 201, 300),
    ("301_400", tr("De 301 a 400 Bq/m³", "301 to 400 Bq/m³"), "#ec7e22", 301, 400),
    ("mas_400", tr("Más de 400 Bq/m³", "Over 400 Bq/m³"), "#da6100", 400, None),
]
NAME = tr("Radón en casa", "Radon at home")
UNIT = tr("nivel que supera uno de cada diez edificios (Bq/m³)", "level that one building in ten exceeds (Bq/m³)")
NULL_LABEL = tr("Fuera del mapa del CSN", "Outside the CSN map")
# A127: what it measures, where the CTE zone is, and the panel that could be confused with it, by its written title
# (aire.mode)
NOTE = tr("Estimación por zonas a partir de medidas en viviendas, no la medida de tu casa. El tooltip da la zona del "
          "CTE de los municipios del hexágono; el aire de la calle está en «Calidad del aire».",
          "An estimate by zones from measurements in homes, not the measurement of your home. The tooltip gives the "
          "CTE zone of the hex's municipalities; outdoor air is in “Air quality”.")
CITATION = "Mapa del Potencial de Radón de España CSN, 2017"
FAQ = "https://www.csn.es/preguntas-frecuentes-sobre-el-radon-en-viviendas"
# «de lo cartografiado», not «de su tierra»: the share is of the km² the CSN maps in the hex, which on the coast can
# take in what the map draws as sea (A386).
LINE = tr("{cls} en el {share} del área cartografiada", "{cls} on {share} of the mapped area")
LINE_UNDER = tr("{cls} en menos del {share} del área cartografiada", "{cls} on under {share} of the mapped area")
LINE_MOST = tr("{cls} en casi toda el área cartografiada", "{cls} on almost all the mapped area")
LINE_ALL = tr("{cls} en toda el área cartografiada", "{cls} on all the mapped area")
ZONE_LINE = {1: tr("Zona I del CTE: {names}", "CTE zone I: {names}"),
             2: tr("Zona II del CTE, actuación prioritaria: {names}", "CTE zone II, priority action: {names}")}


def category_description(k: int) -> Text:
    lo, hi = CATEGORIES[k][3], CATEGORIES[k][4]
    if lo is None:
        out = tr("Nueve de cada diez edificios de la zona quedan por debajo de {hi} Bq/m³.",
                 "Nine buildings in ten in the area stay below {hi} Bq/m³.")
    elif hi is None:
        out = tr("Uno de cada diez edificios de la zona pasa de {lo} Bq/m³{high}.",
                 "One building in ten in the area exceeds {lo} Bq/m³{high}.")
    else:
        out = tr("Uno de cada diez edificios de la zona pasa de un nivel entre {lo} y {hi} Bq/m³{high}; nueve de cada "
                 "diez quedan por debajo.",
                 "One building in ten in the area exceeds a level between {lo} and {hi} Bq/m³{high}; nine in ten stay "
                 "below it.")
    high = _HIGH if (lo or 0) > REFERENCE else ""
    return out.format(lo=str(lo), hi=str(hi), high=high)


def class_cells(rings_by_class: list[list], proj, grid: HexGrid, step_km: float = STEP_KM) -> list[dict[int, float]]:
    """Per class, {hex: km² of the class in it}, on the map (equal-area)."""
    out = []
    for rings in rings_by_class:
        projected = [[proj(lon, lat) for lon, lat in r] for r in rings]
        area = abs(sum(ring_area(r) for r in projected))
        out.append(polygon_cells(projected, area, grid, step_km))
    return out


def hex_shares(cells: list[dict[int, float]], land: list[float]) -> list[list[float] | None]:
    """Per hex, each class's share of the area the CSN maps in it (None off land or where no class falls)."""
    out: list = [None] * len(land)
    for k, by_cell in enumerate(cells):
        for c, km2 in by_cell.items():
            if land[c] > 0 and km2 > 0:
                if out[c] is None:
                    out[c] = [0.0] * len(cells)
                out[c][k] += km2
    for c, km2 in enumerate(out):
        if km2:
            total = sum(km2)
            out[c] = [x / total for x in km2]
    return out


def plurality(shares: list[float] | None) -> int | None:
    """The class covering most of the hex; on a tie, the higher."""
    if not shares:
        return None
    return max(range(len(shares)), key=lambda k: (shares[k], k))


def share_lines(shares: list[float]) -> list[tuple[int, int, bool]]:
    """(class, tens of percent, whole) of each class at or over MIN_LINE, largest share first (the higher class on a
    tie). The tens are a largest-remainder rounding of the shown classes to their total rounded half up, so they add
    up to 10 at most; whole is True only for a class on WHOLE or more of the mapped area."""
    shown = [k for k in range(len(shares)) if shares[k] >= MIN_LINE]
    tens = {k: math.floor(shares[k] / ROUND) for k in shown}
    target = min(10, math.floor(sum(shares[k] for k in shown) / ROUND + 0.5))
    for k in sorted(shown, key=lambda k: (-(shares[k] / ROUND - tens[k]), -k))[:max(0, target - sum(tens.values()))]:
        tens[k] += 1
    order = sorted(shown, key=lambda k: (-shares[k], -k))
    return [(k, tens[k], shares[k] >= WHOLE) for k in order]


def share_line(k: int, tens: int, whole: bool = False) -> Text:
    cls = CATEGORIES[k][1]
    if whole:
        return LINE_ALL.format(cls=cls)
    if tens >= 10:
        return LINE_MOST.format(cls=cls)
    if tens == 0:
        return LINE_UNDER.format(cls=cls, share=share_text(ROUND, 0))
    return LINE.format(cls=cls, share=share_text(tens * ROUND, 0))


def compute(world: dict, proj, grid: HexGrid, csn: dict) -> dict:
    """Each class's km² per hex (rounded to CELL_DIGITS, as INTERIM keeps them, so check() recomputes the same
    shares), the values and the per-hex shares."""
    cells = [{c: round(km2, CELL_DIGITS) for c, km2 in by.items()} for by in class_cells(csn["rings"], proj, grid)]
    return {**from_cells(world, grid, cells), "cells": cells}


def from_cells(world: dict, grid: HexGrid, cells: list[dict[int, float]]) -> dict:
    owner, samples = world["owner"], world["county_samples"]
    land = [land_km2(grid, s) if o >= 0 else 0.0 for s, o in zip(samples, owner)]
    shares = hex_shares(cells, land)
    return {"values": [plurality(s) for s in shares], "shares": shares, "land": land}


def labels(shares: list, weights: list, geoids: list[str], zones: dict[str, int], names: dict[str, str]) \
        -> tuple[list[Text], list, list[list]]:
    """(names, labels, zone_lines) of radon.json: the share lines that occur (by class, then share), then the zone
    lines that occur (by zone, then codes); zone_lines gives each one's [zone, [INE codes]]. Per hex, its share lines,
    then one line per zone with every listed municipality that has residents on the hex, by residents, most first. A
    line per municipality did not fit: spread_population puts a small municipality's residents on one hex, and some
    hexes of the Maresme or Gipuzkoa hold a dozen listed ones."""
    per_hex_shares = [share_lines(s) if s else None for s in shares]
    used_shares = sorted({x for ls in per_hex_shares if ls for x in ls})
    per_hex_zones: list[list[tuple[int, tuple[str, ...]]]] = []
    for c, s in enumerate(shares):
        people: dict[int, float] = {}
        if s:
            for k, n in weights[c]:
                if geoids[k] in zones and n > 0:
                    people[k] = people.get(k, 0.0) + n
        ms = sorted(people, key=lambda k: (-people[k], geoids[k]))
        per_hex_zones.append([(z, codes) for z in sorted(ZONE_LINE, reverse=True)
                              if (codes := tuple(geoids[k] for k in ms if zones[geoids[k]] == z))])
    used_zones = sorted({x for zs in per_hex_zones for x in zs})
    out_names = [share_line(*x) for x in used_shares] + [zone_line(z, codes, names) for z, codes in used_zones]
    at = {x: i for i, x in enumerate(used_shares)} | {x: len(used_shares) + i for i, x in enumerate(used_zones)}
    out_labels = [None if not ls else [at[x] for x in ls] + [at[x] for x in zs]
                  for ls, zs in zip(per_hex_shares, per_hex_zones)]
    return out_names, out_labels, [[z, list(codes)] for z, codes in used_zones]


def zone_line(zone: int, codes, names: dict[str, str]) -> Text:
    return ZONE_LINE[zone].format(names=", ".join(names.get(c, c) for c in codes))


def land_shares(values: list, land: list[float]) -> list[float]:
    """Each class's share of the land of the hexes with a value, weighted by each hex's land km²."""
    by = [0.0] * len(CATEGORIES)
    for v, km2 in zip(values, land):
        if v is not None:
            by[v] += km2
    total = sum(by) or 1.0
    return [x / total for x in by]


def residents(pops: list, geoids: list[str], zones: dict[str, int], zone: int | None = None) -> int:
    """Residents of the listed municipalities in `zone` (all residents when zone is None)."""
    return sum(p or 0 for g, p in zip(geoids, pops) if zone is None or zones.get(g) == zone)


def description(csn: dict, cte: dict, zone2_people: int, all_people: int, year: int) -> Text:
    total = sum(csn["area_km2"])
    zones = list(cte["zones"].values())
    by_class = [share_text(a / total, 0) for a in csn["area_km2"]]
    return tr(
        "El radón es un gas radiactivo natural que sale del suelo, de la cadena de desintegración del uranio-238; hay "
        "más donde el terreno es permeable o rico en radio-226 (Consejo de Seguridad Nuclear, CSN). Según el «Plan "
        "Nacional contra el Radón» (Ministerio de Sanidad, 2024), es la segunda causa de cáncer de pulmón después del "
        "tabaco y la primera en quien no fuma. "
        "El potencial de radón de una zona es el nivel que supera uno de cada diez edificios, medido en planta baja o "
        "primera. Es una estimación por zonas: en sus preguntas frecuentes sobre el radón en viviendas, el CSN "
        "advierte que la información de los mapas es «únicamente orientativa y en ningún caso puede considerarse "
        "sustitutiva de las medidas directas en su vivienda», y recomienda medir con un laboratorio acreditado según "
        "la norma ISO 17025. "
        "El Código Técnico de la Edificación (Real Decreto 732/2019) pide protección frente al radón en los edificios "
        "nuevos y en algunas obras en edificios existentes de {z1} municipios de la zona I y {z2} de la zona II, con "
        "los nombres de hoy; la Instrucción IS-47 del CSN (2025) llama a la zona II «términos municipales de "
        "actuación prioritaria». En los de la zona II viven {people} personas, el {people_share} del Padrón de {year}. "
        "El tooltip da la zona de los municipios del hexágono; la lista entera está en el apéndice B del DB HS 6 "
        "(BOE-A-2019-18528). El color de un hexágono puede no coincidir con la zona de su municipio: el CTE mira "
        "cuánta superficie edificada está sobre más de 300 Bq/m³, y esta lente mira el área cartografiada. "
        "El CSN hizo el mapa en 2017 con su base de datos de medidas en viviendas, el mapa MARNA de radiación gamma "
        "natural y el mapa litoestratigráfico (preámbulo de la Instrucción IS-47). De la superficie de España, según "
        "las áreas del propio mapa: {c0} con menos de 100 Bq/m³, {c1} de 101 a 200, {c2} de 201 a 300, {c3} de 301 a "
        "400 y {c4} con más de 400. Cada hexágono toma la clase que más área cubre en él; el tooltip da el reparto. "
        "El mapa se consulta en la página «Mapa del potencial de radón» de csn.es. «{citation}».",
        "Radon is a natural radioactive gas that comes out of the ground, from the decay chain of uranium-238; there "
        "is more where the ground is permeable or rich in radium-226 (“Consejo de Seguridad Nuclear”, CSN). According "
        "to the “Plan Nacional contra el Radón” (Ministry of Health, 2024), it is the second cause of lung cancer "
        "after tobacco and the first in people who do not smoke. "
        "The radon potential of an area is the level that one building in ten exceeds, measured on the ground or "
        "first floor. It is an estimate by zones: in its frequently asked questions on radon in homes, the CSN warns "
        "that the information in the maps is “únicamente orientativa y en ningún caso puede considerarse sustitutiva "
        "de las medidas directas en su vivienda” (only a guide, and never a substitute for direct measurement in a "
        "home), and advises measuring with a laboratory accredited to ISO 17025. "
        "The building code (“Código Técnico de la Edificación”, Royal Decree 732/2019) asks for protection against "
        "radon in new buildings and in some works on existing ones in {z1} municipalities in zone I and {z2} in zone "
        "II, by today's names; the CSN's Instruction IS-47 (2025) calls zone II the municipalities of priority action. "
        "{people} people live in the zone II municipalities, {people_share} of the {year} Padrón. The tooltip gives "
        "the zone of the hex's municipalities; the full list is appendix B of DB HS 6 (BOE-A-2019-18528). A hex's "
        "colour may differ from its municipality's zone: the code looks at how much of the built-up area sits on more "
        "than 300 Bq/m³, and this lens looks at the mapped area. "
        "The CSN made the map in 2017 from its database of measurements in homes, the MARNA map of natural gamma "
        "radiation and the lithostratigraphic map (preamble of Instruction IS-47). Of Spain's land, by the map's own "
        "areas: {c0} under 100 Bq/m³, {c1} 101 to 200, {c2} 201 to 300, {c3} 301 to 400 and {c4} over 400. Each hex "
        "takes the class that covers most of it; the tooltip gives the split. The map is on the page “Mapa del "
        "potencial de radón” of csn.es. “{citation}”.",
    ).format(c0=by_class[0], c1=by_class[1], c2=by_class[2], c3=by_class[3], c4=by_class[4],
             z1=Num(zones.count(1)), z2=Num(zones.count(2)), people=Num(zone2_people),
             people_share=share_text(zone2_people / all_people, 0), year=str(year), citation=CITATION)


def lens(csn: dict, cte: dict, values: list, pops: list, geoids: list[str], year: int) -> dict:
    return {
        "id": LENS_ID, "group": "hazards", "name": NAME, "icon": None, "emoji": "🪨", "unit": UNIT,
        "format": "category", "scale": "linear", "domain": [0, len(CATEGORIES) - 1],
        "ramp": [c[2] for c in CATEGORIES], "higher_is": "bad", "source": SOURCE, "also_sources": [CTE, "ine_padron"],
        "categories": [{"id": c[0], "name": c[1], "color": c[2], "description": category_description(k)}
                       for k, c in enumerate(CATEGORIES)],
        "null_label": NULL_LABEL, "touch_details": True, "note": NOTE,
        "description": description(csn, cte, residents(pops, geoids, cte["zones"], 2), residents(pops, geoids, {}),
                                   year),
        "values": values, "places_from": FILE,
    }


def siane_names() -> dict[str, str]:
    """INE code → SIANE's name, as the tooltip's header writes it («el Puig de Santa Maria»)."""
    return {m["geoid"]: m["name"] for m in load_interim("siane")["municipalities"]}


def lenses(world: dict, weights: list, geoids: list[str], pops: list, proj, grid: HexGrid) -> list[dict]:
    """[the radon lens]; writes radon.json, its tooltip lines, and INTERIM."""
    csn, cte, padron = load_interim(SOURCE), load_interim(CTE), load_interim("ine_padron")
    computed = compute(world, proj, grid, csn)
    line_names, line_labels, zone_lines = labels(computed["shares"], weights, geoids, cte["zones"], siane_names())
    write_web(f"{FILE}.json", {"version": 1, **places_file(line_names, line_labels)})
    save_interim(INTERIM, {"cells": [sorted([c, km2] for c, km2 in by.items()) for by in computed["cells"]],
                           "zone_lines": zone_lines})
    values = computed["values"]
    held = sum(v is not None for v in values)
    land = sum(o >= 0 for o in world["owner"])
    print(f"    radon: {held} of {land} land hexes with a class; by class "
          + ", ".join(f"{c[0]} {values.count(k)}" for k, c in enumerate(CATEGORIES))
          + f"; {len({c for _, codes in zone_lines for c in codes})} listed municipalities on some hex")
    return [lens(csn, cte, values, pops, geoids, padron["year"])]


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The lens and radon.json agree with the interims (A386). Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    web = Path(web_dir)
    by_id = lens_files.lenses_by_id(web)
    if LENS_ID not in by_id:
        return [("FAIL", f"{LENS_ID}: lens missing from lenses.json")]
    path = web / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain)")]
    world, saved = load_interim("_world"), load_interim(INTERIM)
    csn, cte, padron = load_interim(SOURCE), load_interim(CTE), load_interim("ine_padron")
    cells = [{c: km2 for c, km2 in by} for by in saved["cells"]]
    computed = {**from_cells(world, HexGrid(**world["grid"]), cells), "cells": cells}
    year = str(padron["year"])
    inhabited = {code for code, m in padron["municipalities"].items() if (m["pop"].get(year) or 0) > 0}
    return check_doc(by_id[LENS_ID], json.loads(path.read_text()), world["owner"], computed, csn, cte,
                     zone_lines=saved["zone_lines"], names=siane_names(), inhabited=inhabited,
                     sources=read_web(web, "sources.json"))


def _es(text) -> str:
    return text.get("es", "") if isinstance(text, dict) else text


def check_doc(lens: dict, doc: dict, owner: list[int], computed: dict, csn: dict, cte: dict, *, zone_lines: list,
              names: dict[str, str], inhabited: set[str], sources: list[dict]) -> list[tuple[str, str]]:
    bad = []
    ids = [c["id"] for c in lens.get("categories", [])]
    if ids != [c[0] for c in CATEGORIES]:
        bad.append(f"categories {ids}, expected {[c[0] for c in CATEGORIES]}")
    values, labels_ = lens["values"], doc["labels"]
    if not len(values) == len(labels_) == len(owner):
        return [("FAIL", f"{LENS_ID}: {len(values)} values and {len(labels_)} labels for {len(owner)} hexes")]
    if out_of := [c for c, v in enumerate(values)
                  if v is not None and not (isinstance(v, int) and 0 <= v < len(CATEGORIES))]:
        bad.append(f"{len(out_of)} values outside 0..{len(CATEGORIES) - 1} ({out_of[:5]})")
    if wet := [c for c, v in enumerate(values) if v is not None and owner[c] < 0]:
        bad.append(f"{len(wet)} values off land ({wet[:5]})")
    if off := [c for c, (v, ls) in enumerate(zip(values, labels_)) if (v is None) != (ls is None)]:
        bad.append(f"{len(off)} hexes with labels and no value or a value and no labels ({off[:5]})")
    if wrong := [c for c, (v, w) in enumerate(zip(values, computed["values"])) if v != w]:
        bad.append(f"{len(wrong)} values differ from a recomputation from the interims ({wrong[:5]})")
    if overflow := [c for c, ls in enumerate(labels_) if ls and (len(ls) > MAX_LINES
                                                                 or any(not 0 <= i < len(doc["names"]) for i in ls))]:
        bad.append(f"{len(overflow)} hexes with over {MAX_LINES} lines or a line out of range ({overflow[:5]})")
    land = sum(o >= 0 for o in owner)
    held = sum(v is not None for v in values)
    if held < MIN_COVER * land:
        bad.append(f"{held} of {land} land hexes with a class, under {MIN_COVER:.0%}")
    total = sum(csn["area_km2"])
    spread = [sum(by.values()) for by in computed["cells"]]
    if gap := [f"{CATEGORIES[k][0]} {s:,.0f} km² vs {a:,.0f}" for k, (s, a) in enumerate(zip(spread, csn["area_km2"]))
               if abs(s - a) > AREA_TOLERANCE * a]:
        bad.append(f"the km² spread over the hexes differ from the CSN's areas by over {AREA_TOLERANCE:.0%}: {gap}")
    shares = land_shares(computed["values"], computed["land"])  # the file's values are compared above
    if drift := [f"{CATEGORIES[k][0]} {s:.1%} vs {a / total:.1%}"
                 for k, (s, a) in enumerate(zip(shares, csn["area_km2"])) if abs(s - a / total) > MAX_DRIFT]:
        bad.append(f"land shares of the hexes drift from the CSN's areas by over {MAX_DRIFT:.0%}: {drift}")
    z2 = sum(z == 2 for z in cte["zones"].values())
    if num(z2, 0, "es") not in _es(lens.get("description", "")):
        bad.append(f"the description does not give the {z2} zone II municipalities of the interim")
    bad += check_lines(doc, computed["shares"], cte["zones"], zone_lines, names, inhabited)
    for sid in [lens.get("source"), *lens.get("also_sources", [])]:
        src = next((s for s in sources if s.get("id") == sid), None)
        if not src or not src.get("vintage"):
            bad.append(f"source {sid} has no vintage in sources.json (the legend would show another source's)")
    used = {i for ls in labels_ if ls for i in ls}
    if unused := sorted(set(range(len(doc["names"]))) - used):
        bad.append(f"{len(unused)} tooltip lines no hex shows ({unused[:5]})")
    if bad:
        return [("FAIL", f"{LENS_ID}: {m}") for m in bad]
    out = []
    if nulls := [c for c, (v, o) in enumerate(zip(values, owner)) if v is None and o >= 0]:
        out.append(("NOTE", f"{LENS_ID}: {len(nulls)} land hexes outside every CSN polygon (the map draws them as "
                            f"land, the CSN's coastline leaves them out): {nulls[:10]}"))
    return out + [("PASS", f"{LENS_ID}: {held} of {land} land hexes ({held / land:.1%}) with a class; land shares "
                  + ", ".join(f"{CATEGORIES[k][0]} {s:.1%}" for k, s in enumerate(shares))
                  + f"; {len(doc['names'])} tooltip lines")]


def check_lines(doc: dict, shares: list, zones: dict[str, int], zone_lines: list, names: dict[str, str],
                inhabited: set[str]) -> list[str]:
    """Each hex's share lines are share_lines() of its recomputed shares, followed only by zone lines; each zone line
    names its codes' SIANE names, all of them listed in its zone; every listed municipality with residents is on some
    hex."""
    bad = []
    texts = [_es(n) for n in doc["names"]]
    first = len(texts) - len(zone_lines)
    if first < 0:
        return [f"{len(zone_lines)} zone lines in the interim and {len(texts)} lines in {FILE}.json"]
    if wrong := [codes[:3] for i, (zone, codes) in enumerate(zone_lines)
                 if any(zones.get(c) != zone for c in codes) or texts[first + i] != _es(zone_line(zone, codes, names))]:
        bad.append(f"{len(wrong)} zone lines with another name or zone than the interims ({wrong[:3]})")
    off = []
    for c, (s, ls) in enumerate(zip(shares, doc["labels"])):
        if not ls:
            continue
        want = [_es(share_line(*x)) for x in share_lines(s)] if s else []
        if [texts[i] for i in ls[:len(want)]] != want or any(i < first for i in ls[len(want):]):
            off.append(c)
    if off:
        bad.append(f"{len(off)} hexes whose share lines differ from their recomputed shares ({off[:5]})")
    shown = {code for ls in doc["labels"] if ls for i in ls if first <= i < len(texts) for code in zone_lines[i - first][1]}
    if missing := sorted(c for c in zones if c in inhabited and c not in shown):
        bad.append(f"{len(missing)} listed municipalities with residents that no hex shows ({missing[:5]})")
    return bad
