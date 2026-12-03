"""Drove roads (`canadas.json`, loaded when the lens or the map switch first opens): the km of vía pecuaria in each hex
for the lens «Vías pecuarias», and the fifteen great itineraries of the Red Nacional on hex links for the switch
«Cañadas reales», from MITECO's Red General de Vías Pecuarias (2024) and Real Decreto 925/2026 (DECISIONS A174,
E461, E462).

* **Km per hex**: every road's simplified line is cut into steps of STEP_KM along the map projection, each step
  counted at its midpoint's hex and scaled so the piece adds up to its true length. A road drawn twice counts once:
  a run of RUN_MIN_KM or more of steps that each lie within DEDUPE_KM of a step of an earlier piece (by id_cod_vp, then
  the layer's order) and run parallel to it (|cos| ≥ PARALLEL_COS) does not count. Pieces that meet end to end (the
  layer splits each road by municipality) or at a junction or crossing share a few steps at most, never a parallel run
  that long, and keep their length; two roads that cross at under about 25° and stay that close for RUN_MIN_KM count
  once there. The associated places (type LA: descansaderos, abrevaderos and the like, often
  drawn as a closed ring) are not road and are left out.
* **Coverage**: a province is covered when the layer holds COVERED_MIN_KM_PER_HEX or more of road per land hex of
  it; the hexes of the others have no value, never 0. That leaves out the communities the layer does not carry
  (Galicia, Asturias, Cantabria, the Basque Country, the islands, Ceuta and Melilla: nothing or slivers at a border)
  and the provinces of covered communities that sent almost nothing (Zamora, Barcelona, Girona, Lleida in 2024).
* **Itineraries**: the pieces with an itinerary (spain sources' `decode`) on hex links with the rule of the map's roads
  and rail (infrastructure.line_links, which drops a link with a foreign end); each link takes the itinerary with the
  most length on it and, of that itinerary's pieces, the local name with the most length. Their length in the layer,
  deduplicated among the itinerary's own pieces, is set against the length Anexo I of RD 925/2026 gives (RD_KM).
"""

from __future__ import annotations

import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, and_list, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, PROVINCES, display_name
from .infrastructure import line_links
from .lenses import percentile_domain

FILE = "canadas"
LENS = "vias_pecuarias"
SOURCE = "miteco_vias_pecuarias"
REQUIRES = ["_world", SOURCE, "world.json"]
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 1
STEP_KM = 0.025  # a piece is counted in steps this long
DEDUPE_KM = 0.030  # a step this close to a parallel step of an earlier piece may be the same road drawn twice
PARALLEL_COS = 0.9  # |cos| of the angle between two steps' directions for them to run parallel (about 25°)
RUN_MIN_KM = 0.1  # a parallel run this long (drawn km) is a road drawn twice; shorter is a join or a junction
COVERED_MIN_KM_PER_HEX = 7  # km of road per land hex a province needs to count as covered (about 0.08 km/km²)
PLACES = ("LA",)  # associated places (descansadero, abrevadero…): areas, not road length
TYPE_CLASSES = (("CA",), ("COR",), ("VE",), ("CO", "OV"))  # cañada, cordel, vereda, colada and other roads
GZIP_BUDGET = 100_000  # canadas.json and its English overlay, gzipped: 75 kB with the 2024 layer (A174)
RD_ROUNDING_KM = 0.015  # how far the fifteen lengths may add up from the decree's total
RD_WARN = 1.5  # an itinerary drawn longer than this times its length in the decree is worth a look

RD = {"title": tr("Real Decreto 925/2026, de 28 de octubre, por el que se desarrolla la Red Nacional de Vías Pecuarias "
                  "(BOE núm. 269, de 29 de octubre de 2026), Anexo I",
                  "Royal Decree 925/2026 of 28 October, which sets out the Red Nacional de Vías Pecuarias (BOE no. 269, "
                  "29 October 2026), Annex I"),
      "url": "https://www.boe.es/boe/dias/2026/10/29/pdfs/BOE-A-2026-22614.pdf", "date": "2026-10-29"}
# Anexo I of RD 925/2026: each itinerary's approximate length in km, as the decree prints it.
RD_KM = {1: 1043.90, 2: 1079.88, 3: 919.57, 4: 857.13, 5: 749.14, 6: 406.75, 7: 393.71, 8: 1065.91, 9: 906.19,
         10: 240.00, 11: 212.86, 12: 1156.21, 13: 1012.87, 14: 215.29, 15: 1133.69}
RD_TOTAL_KM = 11393.09  # the decree's total: its fifteen lengths add up to 11,393.10, a cent of rounding
GROUP = tr("Vías pecuarias", "Drove roads")
# The itineraries as Anexo I of RD 925/2026 names them (the layer's data dictionary, ID_CAÑADA, differs only in 11,
# «de Cuenca o Cartagena»): the cañadas reales are proper names; the groups 12-15 are described, and the description
# is translated.
ITINERARY_NAMES: dict[int, Text | str] = {
    1: "Cañada Real de la Plata o Zamorana", 2: "Cañada Real Leonesa Occidental", 3: "Cañada Real Leonesa Oriental",
    4: "Cañada Real Burgalesa", 5: "Cañada Real Segoviana", 6: "Cañada Real Galiana",
    7: "Cañada Real Soriana Occidental", 8: "Cañada Real Soriana Oriental", 9: "Cañada Real Conquense",
    10: "Cañada Real de los Serranos", 11: "Cañada Real de Cuenca a Cartagena",
    12: tr("Vías pecuarias del Pirineo Occidental-Valle del Ebro-Sistema Ibérico Occidental",
           "Drove roads of the Western Pyrenees, the Ebro valley and the western Iberian System"),
    13: tr("Vías pecuarias del Pirineo Central-Tierras Bajas", "Drove roads of the Central Pyrenees and the lowlands"),
    14: tr("Vías pecuarias del Pirineo Oriental-La Marina", "Drove roads of the Eastern Pyrenees and La Marina"),
    15: tr("Vías pecuarias de la cuenca mediterránea", "Drove roads of the Mediterranean basin"),
}
GREAT = range(1, 12)  # the cañadas reales; 12-15 are groups of roads
TEXTS = {
    # {missing}: what has no value, from the coverage (missing_text)
    "description": tr(
        "Kilómetros de vía pecuaria en cada hexágono (unos 87 km²), medidos sobre el trazado de la Red General de Vías "
        "Pecuarias del Ministerio (2024). Un camino que dos municipios dibujaron cada uno en su linde cuenta una vez. "
        "Los descansaderos y abrevaderos no cuentan: son lugares, no camino. Un 0 quiere decir que la capa no trae "
        "ningún tramo en el hexágono, no que allí no haya vía pecuaria. La cifra de España es la media de los "
        "hexágonos de las provincias que la capa cubre. {missing} salen sin dato porque la capa no trae sus vías "
        "pecuarias o trae muy pocas, y eso no quiere decir que no las tengan.",
        "Kilometres of drove road in each hex (about 87 km²), measured along the Ministry's Red General de Vías "
        "Pecuarias (2024). A road two municipalities each drew on their common boundary counts once. Resting places "
        "and watering places do not count: they are places, not road. A 0 means the layer has no piece in the hex, not "
        "that there is no drove road there. Spain's figure is the mean of the hexes of the provinces the layer covers. "
        "{missing} show no data because the layer carries none or very few of their drove "
        "roads, which does not mean they have none."),
    "note": tr(
        "Anchura máxima por la Ley 3/1995, art. 4: cañada, 75 m; cordel, 37,5 m; vereda, 20 m. La de una colada la "
        "fija su clasificación.",
        "Greatest width under Ley 3/1995, art. 4: cañada, 75 m; cordel, 37.5 m; vereda, 20 m. A colada's is set when "
        "it is classified."),
    "layer": tr(
        "Los quince itinerarios de la Red Nacional de Vías Pecuarias (Real Decreto 925/2026, Anexo I) por los tramos "
        "que la capa del Ministerio de 2024 marca con su itinerario. Cada enlace entre hexágonos lleva el itinerario "
        "que más recorre por él y el nombre local del tramo más largo.",
        "The fifteen itineraries of the Red Nacional de Vías Pecuarias (Royal Decree 925/2026, Annex I), along the "
        "pieces the Ministry's 2024 layer tags with their itinerary. Each link between hexes carries the itinerary "
        "that runs furthest along it and the local name of its longest piece."),
    "gaps": tr(
        "Algunas comunidades no marcaron el itinerario en todos los tramos, así que una cañada puede cortarse durante "
        "decenas de kilómetros donde el camino sigue. La Cañada Real de la Plata se corta en Zamora, de la que la capa "
        "casi no trae tramos. En León, Salamanca y Zamora la capa numera del 10 al 13 las rutas de la Cañada Real de la "
        "Plata del decreto, que no son los itinerarios 10 a 13 de la tabla, y el mapa las dibuja como parte de ella. "
        "Por eso, cerca de Fuenterroble de Salvatierra (Salamanca), unos tramos que allí se llaman Cañada Real Soriana "
        "Occidental salen como la Plata: por allí pasa la ruta del decreto de Guijuelo a Los Santos. En algunos "
        "itinerarios la capa marca más kilómetros que el decreto; la capa es anterior a él y cada comunidad decidió qué "
        "tramos marcaba. El grupo del Pirineo Oriental (14) casi no sale porque la capa trae muy poco de Girona y "
        "Barcelona.",
        "Some communities did not tag the itinerary on every piece, so a cañada can break off for tens of kilometres "
        "where the road goes on. The Cañada Real de la Plata breaks off in Zamora, of which the layer carries almost "
        "nothing. In León, Salamanca and Zamora the layer numbers the decree's routes of the Cañada Real de la Plata "
        "10 to 13, which are not the itineraries 10 to 13 of the table, and the map draws them as part of it. So near "
        "Fuenterroble de Salvatierra (Salamanca) some pieces called Cañada Real Soriana Occidental there show as the "
        "Plata: the decree's route from Guijuelo to Los Santos runs there. On some itineraries the layer tags more "
        "kilometres than the decree gives; the layer predates it and each community chose which pieces it tagged. The "
        "Eastern Pyrenees group (14) barely shows because the layer carries very little of Girona and Barcelona."),
    "bands": tr(
        "Las cañadas reales 1 a 11 van en banda ancha; los grupos del Pirineo y del Mediterráneo (12 a 15), en banda "
        "estrecha.",
        "Cañadas reales 1 to 11 are drawn as a wide band; the Pyrenean and Mediterranean groups (12 to 15) as a narrow "
        "one."),
}


# ------------------------------------------------------------------ names


SMALL_WORDS = {"a", "al", "con", "d", "de", "del", "dels", "e", "el", "en", "i", "l", "la", "las", "les", "lo", "los",
               "o", "ó", "por", "u", "y"}
ROMAN = set("IVXL")
UNNAMED = re.compile(r"\s*(REVISAR\b|$)", re.IGNORECASE)  # the source's QA placeholders («REVISAR - 22048000003»)


def named(name: str | None) -> str | None:
    """A piece's name, or None for an empty name or a placeholder of the source's QA."""
    return None if name is None or UNNAMED.match(name) else name


def _cap(word: str) -> str:
    """The first letter of a word upper case (after any opening bracket or quote), the rest as given."""
    for k, ch in enumerate(word):
        if ch.isalpha():
            return word[:k] + ch.upper() + word[k + 1:]
    return word


def display_name(name: str) -> str:
    """A road's name as the map shows it: the layer writes nearly all of them in capitals («CAÑADA REAL DE LA PLATA»),
    so those take Spanish title case («Cañada Real de la Plata»: particles in lower case, an elided article as
    «l'Alt», Roman numerals kept, each part after a hyphen or a slash its own word); a name in mixed case is shown as
    written."""
    name = " ".join(name.split())
    if name != name.upper():
        return name
    out = []
    for k, word in enumerate(name.split(" ")):
        if word and set(word) <= ROMAN and len(word) > 1:
            out.append(word)
            continue
        parts = []
        for part in re.split(r"([-/])", word.lower()):
            head, sep, tail = part.partition("'")
            if part in ("-", "/", ""):
                parts.append(part)
            elif sep and head in SMALL_WORDS:
                parts.append(head + sep + _cap(tail))
            else:
                parts.append(part if part in SMALL_WORDS else _cap(part))
        joined = "".join(parts)
        out.append(_cap(joined) if k == 0 else joined)
    return " ".join(out)


# ------------------------------------------------------------------ km per hex


def type_class(code: str) -> int:
    return next(k for k, codes in enumerate(TYPE_CLASSES) if code in codes)


def steps(pts: list[tuple[float, float]], step: float = STEP_KM):
    """(x, y, length, ux, uy) of the pieces of a projected line cut every `step` km: each piece at its midpoint, the
    last one shorter, with the unit direction from its start to its end; the lengths add up to the line's."""
    carry = 0.0  # length of the line already walked into the current piece
    start = None

    def piece(ex, ey, km):
        dx, dy = ex - start[0], ey - start[1]
        d = math.hypot(dx, dy) or 1.0
        return (start[0] + ex) / 2, (start[1] + ey) / 2, km, dx / d, dy / d

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg == 0:
            continue
        ux, uy = (x1 - x0) / seg, (y1 - y0) / seg
        at = 0.0
        if start is None:
            start = (x0, y0)
        while carry + (seg - at) >= step:
            take = step - carry
            ex, ey = x0 + ux * (at + take), y0 + uy * (at + take)
            yield piece(ex, ey, step)
            at += take
            carry, start = 0.0, (ex, ey)
        carry += seg - at
    if start is not None and carry > 0:
        yield piece(*pts[-1], carry)


class Seen:
    """The steps of earlier pieces (point and direction) in buckets of DEDUPE_KM, to ask whether a step lies within
    DEDUPE_KM of one that runs parallel to it."""

    def __init__(self, radius: float = DEDUPE_KM):
        self.r, self.buckets = radius, defaultdict(list)

    def along(self, x: float, y: float, ux: float, uy: float) -> bool:
        bx, by = math.floor(x / self.r), math.floor(y / self.r)
        r2 = self.r * self.r
        for i in (bx - 1, bx, bx + 1):
            for j in (by - 1, by, by + 1):
                for px, py, vx, vy in self.buckets.get((i, j), ()):
                    if (px - x) ** 2 + (py - y) ** 2 <= r2 and abs(ux * vx + uy * vy) >= PARALLEL_COS:
                        return True
        return False

    def add(self, pts) -> None:
        for x, y, ux, uy in pts:
            self.buckets[(math.floor(x / self.r), math.floor(y / self.r))].append((x, y, ux, uy))


def ordered(roads: list[dict]) -> list[dict]:
    """The pieces in the order the dedupe reads them: by id_cod_vp, then the layer's order (ids repeat)."""
    return [r for _, r in sorted(enumerate(roads), key=lambda kr: (kr[1]["id"], kr[0]))]


def ways(roads: list[dict]) -> list[dict]:
    """The pieces that are road: all but the associated places (PLACES)."""
    return [r for r in roads if r["type"] not in PLACES]


def counted_steps(proj, roads: list[dict]):
    """(road, x, y, km) of every step that counts, in dedupe order, and the km left out as drawn twice: the runs of
    RUN_MIN_KM or more along a parallel step of an earlier piece."""
    seen, removed = Seen(), 0.0
    out = []
    for r in ordered(roads):
        lines = [[proj(lon, lat) for lon, lat in part] for part in r["line"]]
        drawn = sum(math.dist(a, b) for pts in lines for a, b in zip(pts, pts[1:]))
        if drawn == 0:
            continue
        scale = r["m"] / 1000 / drawn  # the simplified line, scaled to the piece's true length
        mine = []
        for pts in lines:
            run: list[tuple[float, float, float]] = []  # the steps in a row along an earlier piece

            def close():
                nonlocal removed
                if sum(km for *_, km in run) >= RUN_MIN_KM:
                    removed += sum(km for *_, km in run) * scale
                else:
                    out.extend((r, x, y, km * scale) for x, y, km in run)
                run.clear()

            for x, y, km, ux, uy in steps(pts):
                mine.append((x, y, ux, uy))
                if seen.along(x, y, ux, uy):
                    run.append((x, y, km))
                else:
                    close()
                    out.append((r, x, y, km * scale))
            close()
        seen.add(mine)
    return out, removed


def province_of_cell(world: dict) -> list[str | None]:
    """The province code of each hex on the country's land, None elsewhere."""
    return [world["states"][o] if o >= 0 else None for o in world["owner"]]


def hex_km(grid: HexGrid, counted) -> tuple[dict[int, list[float]], dict[int, Counter]]:
    """{cell: km by TYPE_CLASSES} and {cell: km by road name, the unnamed left out} of the counted steps."""
    by_type: dict[int, list[float]] = defaultdict(lambda: [0.0] * len(TYPE_CLASSES))
    by_name: dict[int, Counter] = defaultdict(Counter)
    for r, x, y, km in counted:
        c = grid.cell_at(x, y)
        if c < 0:
            continue
        by_type[c][type_class(r["type"])] += km
        if name := named(r["name"]):
            by_name[c][name] += km
    return by_type, by_name


def province_density(world: dict, by_type) -> dict[str, float]:
    """{province: km of road per land hex}, for every province on the map."""
    km, hexes = Counter(), Counter()
    for c, prov in enumerate(province_of_cell(world)):
        if prov is not None:
            hexes[prov] += 1
            km[prov] += sum(by_type.get(c, ()))
    return {prov: km[prov] / n for prov, n in sorted(hexes.items())}


def uncovered(density: dict[str, float]) -> set[str]:
    """The provinces with less than COVERED_MIN_KM_PER_HEX of road per land hex."""
    return {prov for prov, d in density.items() if d < COVERED_MIN_KM_PER_HEX}


# ------------------------------------------------------------------ itineraries


def itinerary_links(grid: HexGrid, proj, owner: list[int], roads: list[dict]) -> list[tuple[int, int, int, str]]:
    """[(a, b, itinerary, name | None)]: each link the pieces with an itinerary run along, with the itinerary that has
    the most length on it and that itinerary's local name with the most length (ties: the lower itinerary, the first
    name in sort order; None when no piece of it there has a name)."""
    weight: dict[tuple[int, int], Counter] = defaultdict(Counter)
    names: dict[tuple[int, int, int], Counter] = defaultdict(Counter)
    for r in roads:
        if not r["itinerary"]:
            continue
        links = list(line_links(grid, proj, owner, r["line"]))
        for a, b in links:
            w = r["m"] / len(links)
            weight[(a, b)][r["itinerary"]] += w
            if name := named(r["name"]):
                names[(a, b, r["itinerary"])][name] += w
    out = []
    for (a, b), by_it in sorted(weight.items()):
        it = min(by_it, key=lambda k: (-by_it[k], k))
        nm = names[(a, b, it)]
        out.append((a, b, it, min(nm, key=lambda n: (-nm[n], n)) if nm else None))
    return out


def itinerary_km(proj, roads: list[dict]) -> dict[int, float]:
    """km of each itinerary in the layer, its pieces deduplicated among themselves."""
    out = {}
    by_it = defaultdict(list)
    for r in roads:
        if r["itinerary"]:
            by_it[r["itinerary"]].append(r)
    for it, rs in by_it.items():
        counted, _ = counted_steps(proj, rs)
        out[it] = sum(km for *_, km in counted)
    return out


# ------------------------------------------------------------------ the file


def missing_text(outside: set[str], present: set[str]) -> Text:
    """What has no value, for the description: the communities with every province on the map (`present`) outside,
    then the provinces outside in communities that have others («Galicia, …, Melilla y las provincias de Zamora y
    Barcelona»)."""
    whole = [code for code, (_, provs) in COMMUNITIES.items() if set(provs) & present and set(provs) & present <= outside]
    some = [p for code, (_, provs) in COMMUNITIES.items() if code not in whole for p in provs if p in outside]
    the = {"04", "05", "16"}  # the Balearic Islands, the Canary Islands, the Basque Country
    items = [tr(COMMUNITY_NAMES[c]["es"], ("the " if c in the else "") + COMMUNITY_NAMES[c]["en"]) for c in whole]
    if some:
        names = and_list([display_name(PROVINCES[p][1]) for p in some])
        items.append(tr(f"las provincias de {names['es']}", f"the provinces of {names['en']}") if len(some) > 1
                     else tr(f"la provincia de {names['es']}", f"the province of {names['en']}"))
    out = and_list(items)
    return tr(out["es"][0].upper() + out["es"][1:], out["en"][0].upper() + out["en"][1:])


def lens_block(world: dict, grid: HexGrid, by_type, longest: dict[int, str], names_idx: dict[str, int],
               outside: set[str]) -> dict:
    """values (km per hex, one decimal; null off the country's land and in the provinces the layer does not cover),
    the Spain figure (the mean over the covered land hexes, basis `hexes_covered`: E204), the colour domain, km by type ×10 and the longest road's
    name per hex."""
    prov = province_of_cell(world)
    values, types, name_idx = [], [], []
    for c in range(grid.size):
        if prov[c] is None or prov[c] in outside:
            values.append(None)
            types.append(None)
            name_idx.append(None)
            continue
        t = [round(10 * k) for k in by_type.get(c, [0.0] * len(TYPE_CLASSES))]
        values.append(sum(t) / 10)  # the parts as the tooltip writes them add up to the value
        types.append(t)
        name_idx.append(names_idx[longest[c]] if c in longest else None)
    land = [v for v in values if v is not None]
    missing = missing_text(outside, {p for p in prov if p is not None})
    description = tr(*(TEXTS["description"][lang].format(missing=missing[lang]) for lang in ("es", "en")))
    return {"id": LENS, "source": SOURCE, "higher_is": "neutral", "description": description,
            "note": TEXTS["note"], "values": values, "national": round(sum(land) / len(land), 1),
            "national_basis": "hexes_covered",
            "domain": percentile_domain(values, False), "outside": sorted(outside), "by_type": types,
            "name_idx": name_idx}


def canadas(world: dict, proj, src: dict) -> tuple[dict, dict]:
    """canadas.json and some figures for the build's log."""
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    roads = ways(src["roads"])
    counted, removed = counted_steps(proj, roads)
    by_type, by_name = hex_km(grid, counted)
    links = itinerary_links(grid, proj, owner, roads)
    by_comm = src["totals"]["by_community"]
    density = province_density(world, by_type)
    outside = uncovered(density)
    longest = {c: min(nm, key=lambda n: (-nm[n], n)) for c, nm in by_name.items()}
    names = sorted(set(longest.values()) | {l[3] for l in links if l[3] is not None})
    idx = {n: k for k, n in enumerate(names)}
    lens = lens_block(world, grid, by_type, longest, idx, outside)
    layer_km = itinerary_km(proj, roads)
    doc = {
        "version": VERSION, "source": SOURCE, "vintage": src["layer_date"], "attribution": src["attribution"],
        "rd": RD, "rules": {k: TEXTS[k] for k in ("layer", "gaps", "bands")}, "lens": lens,
        "names": [display_name(n) for n in names],
        "itineraries": [{"id": it, "name": ITINERARY_NAMES[it], "great": it in GREAT, "rd_km": RD_KM[it],
                         "layer_km": round(layer_km.get(it, 0.0), 1)} for it in sorted(RD_KM)],
        "links": [[a, b, it, None if n is None else idx[n]] for a, b, it, n in links],
        "totals": {"km": src["totals"]["km"], "km_dedup": round(sum(km for *_, km in counted), 1),
                   "km_places": round(sum(r["m"] for r in src["roads"] if r["type"] in PLACES) / 1000, 1),
                   "by_community": by_comm, "by_type": src["totals"]["by_type"]},
    }
    return doc, {"removed": removed, "steps": len(counted), "hexes": sum(1 for v in lens["values"] if v),
                 "density": density}


def build() -> None:
    world = load_interim("_world")
    proj = active().world_projection(world)
    src = load_interim_payload(SOURCE)["data"]
    doc, log = canadas(world, proj, src)
    write_web(f"{FILE}.json", doc)
    t = doc["totals"]
    low = {p: round(d, 2) for p, d in log["density"].items() if p in doc["lens"]["outside"]}
    print(f"    {t['km']:,.0f} km in the layer, {t['km_places']:,.0f} of places left out, {t['km_dedup']:,.0f} counted "
          f"({log['removed']:,.0f} km drawn twice left out); km per land hex of the uncovered provinces {low}; "
          f"{log['hexes']} hexes with roads, Spain {doc['lens']['national']} km per covered hex; "
          f"{len(doc['links'])} itinerary links, {len(doc['names'])} names; outside {doc['lens']['outside']}")


# ------------------------------------------------------------------ check


def gzip_size(web_dir: Path) -> int:
    return sum(len(gzip.compress(p.read_bytes(), 9)) for p in sorted(Path(web_dir).glob(f"{FILE}*.json")))


def problems(doc: dict, world: dict, states: list[dict]) -> list[str]:
    """What canadas.json must hold against world.json and states.json."""
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    lens, bad = doc["lens"], []
    n, nnames = grid.size, len(doc["names"])
    for key in ("values", "by_type", "name_idx"):
        if len(lens[key]) != n:
            bad.append(f"lens.{key}: {len(lens[key])} hexes, {n} expected")
    if bad:
        return bad
    outside = set(lens["outside"])
    prov = [states[o]["fips"] if o >= 0 else None for o in owner]
    wrong = [c for c in range(n) if (lens["values"][c] is None) != (prov[c] is None or prov[c] in outside)]
    if wrong:
        bad.append(f"lens: {len(wrong)} hexes whose null does not match land and coverage (e.g. {wrong[:3]})")
    off = [c for c in range(n) if lens["values"][c] is not None
           and (lens["by_type"][c] is None or sum(lens["by_type"][c]) / 10 != lens["values"][c])]
    if off:
        bad.append(f"lens: {len(off)} hexes whose km by type do not add up to the value (e.g. {off[:3]})")
    if any(i is not None and not 0 <= i < nnames for i in lens["name_idx"]):
        bad.append("lens.name_idx: an index outside names")
    links = doc["links"]
    linkbad = [l for l in links if not (0 <= l[0] < l[1] < n and l[1] in grid.neighbours(l[0])
                                        and -2 not in (owner[l[0]], owner[l[1]]) and l[2] in RD_KM
                                        and (l[3] is None or 0 <= l[3] < nnames))]
    if linkbad:
        bad.append(f"links: {len(linkbad)} bad (not neighbours, a foreign end, an unknown itinerary or name), "
                   f"e.g. {linkbad[:2]}")
    if len({tuple(l[:2]) for l in links}) != len(links):
        bad.append("links: a pair of hexes twice")
    if [i["id"] for i in doc["itineraries"]] != sorted(RD_KM):
        bad.append("itineraries: not the fifteen of RD 925/2026")
    if any(i["rd_km"] != RD_KM[i["id"]] for i in doc["itineraries"]):
        bad.append("itineraries: rd_km differs from RD_KM")
    return bad


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json not built (Spain only; run: build spain_canadas --country es)")]
    read = lambda name: json.loads((web_dir / name).read_text(encoding="utf-8"))
    doc = read(f"{FILE}.json")
    out = []
    if abs(sum(RD_KM.values()) - RD_TOTAL_KM) > RD_ROUNDING_KM:
        out.append(("FAIL", f"RD_KM adds up to {sum(RD_KM.values()):.2f} km, the decree says {RD_TOTAL_KM}"))
    if bad := problems(doc, read("world.json"), read("states.json")):
        out.append(("FAIL", f"{FILE}.json: " + "; ".join(bad)))
    size = gzip_size(web_dir)
    if size > GZIP_BUDGET:
        out.append(("FAIL", f"{FILE}.json: {size / 1e3:.0f} kB gzipped with its overlay, over {GZIP_BUDGET / 1e3:.0f} kB"))
    for it in doc["itineraries"]:
        if it["layer_km"] > RD_WARN * it["rd_km"]:
            out.append(("WARN", f"{FILE}.json: itinerary {it['id']} drawn {it['layer_km']:.0f} km, over {RD_WARN} × "
                                f"the decree's {it['rd_km']:.0f}"))
    if not any(lv == "FAIL" for lv, _ in out):
        t, lens = doc["totals"], doc["lens"]
        out.append(("PASS", f"{FILE}.json: {t['km_dedup']:,.0f} of the layer's {t['km']:,.0f} km counted, "
                            f"{len(doc['links'])} itinerary links, provinces outside {lens['outside']}, "
                            f"{size / 1e3:.0f} kB gzipped"))
    drawn = sum(i["layer_km"] for i in doc["itineraries"])
    out.append(("NOTE", f"{FILE}.json: the layer tags {drawn:,.0f} km with an itinerary against the decree's "
                        f"{RD_TOTAL_KM:,.0f} km of Red Nacional"))
    return out
