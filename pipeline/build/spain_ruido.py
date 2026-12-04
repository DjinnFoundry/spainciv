"""ruido.json: the share of each hex where the official strategic noise maps give 55 dB or more at night, the units
(agglomerations, road stretches, railway lines, airports) whose maps reach it and their official counts of people, and
where Spain has no map, for the lens «Ruido de noche» (web/js/ext/ruido; DECISIONS A398, E707-E709, F299).

* **The lattice** (A398): sica_ruido keeps each map as spans of samples on one fixed 50 m lattice in EPSG:3035, so the
  maps of different authorities line up sample for sample. The union of every unit's spans counts a sample once, however
  many maps reach it (a city's own road map, the State's motorway and the airport). Each sample centre goes through
  core.geo.LambertAzimuthalEllipsoid.inverse to lon/lat, then through the map's projection (the Canaries' inset
  included) to its hex (`Lattice`, which looks a 500 m block up once when its four corners share a hex).
* **The share** of a hex: samples × 0.0025 km² ÷ the hex's area × 100, of the whole hex, land or sea, capped at 100
  (a full hex can count a few samples more than its area at its edges). `by` gives each source's own share; they
  overlap, so they may add up to more than the total. The all-sources maps of some agglomerations are left out of the
  area (not every authority made one) and used only for their people.
* **Null and 0** (E707): a land hex no Lnight contour of any band reaches has no value (`mapped` lists the others); a
  mapped hex without a sample at 55 dB or more is 0.
* **Units** (E708): each unit keeps its official people per band at 55 dB or more and their sum, and the hexes its
  loud samples fall in. Units are never added up: one figure per unit, in the tooltip and the panel. A unit the maps
  show but the exposure table does not count has `people_55` null.
* **Sin mapa**: the agglomerations SICA's API lists for the round with no map used here; the road and rail
  institutions the API lists with no file used; the municipalities of 100,000 Padrón residents or more of which
  agglomeration maps reach less than 2 km² (their SIANE boundary on the same lattice; COVERED_KM2, a convention, as a
  neighbour's map may cross the boundary a little).

check() holds Madrid's agglomeration at 337,200 people at 55 dB or more (road map), Zaragoza's at 137,449 (all
sources) and Madrid's road area at 55 dB or more to 104.3 km² ± 0.5; shares in [0, 100]; every hex with a share mapped
and on land; every unit line pointing to a unit; and gives a NOTE when SICA's page has files the pinned list does not.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..core.geo import LambertAzimuthalEllipsoid
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.provinces import PROVINCES
from ..sources.es.sica_ruido import BANDS, CATEGORIES, PHASE, STEP_M, THRESHOLD_DB, YEAR, spans

SOURCE = "sica_ruido"
REQUIRES = ["_world", SOURCE, "ine_padron", "aena_airports", "siane"]
FILE = "ruido"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
VERSION = 1
SAMPLE_KM2 = (STEP_M / 1000) ** 2
BLOCK = 10  # samples a side of a lookup block (500 m)
BIG = 100_000  # Padrón residents: the END's agglomeration size (Ley 37/2003, art. 3)
# A big municipality has a map when agglomeration maps reach 2 km² of it (a convention, E708): a neighbour's map
# crosses a boundary by up to about 1 km² (Rivas-Vaciamadrid, 1.1), a city's own map covers 3.9 km² or more (Barakaldo).
COVERED_KM2 = 2.0
DECIMALS = 3
HOME = "https://sicaweb.miteco.gob.es/"
ANCHORS = {  # (unit key, what, value, tolerance): measured when this was written (docs/SPAIN.md, Night noise)
    "madrid_people": ("ag_madrid:Ag_MAD_08", "people_55", 337_200, 0),
    "zaragoza_people": ("ag_zaragoza:AG_ES_24_50297", "people_55", 137_449, 0),
    "madrid_road_km2": ("ag_madrid:Ag_MAD_08", "road_km2", 104.3, 0.5),
}
KIND_ORDER = ("agglomeration", "road", "rail", "airport")

RULES = {
    "threshold": tr(
        "55 dB de noche es el objetivo de calidad acústica que fija España para las zonas residenciales que ya existen "
        "(Real Decreto 1367/2007, anexo II, tabla A: Ln 55 dB(A)). La OMS recomienda menos: 45 dB de noche para el "
        "tráfico, 44 para el tren y 40 para los aviones (Environmental Noise Guidelines for the European Region, 2018). "
        "Los mapas oficiales empiezan en 50 dB, así que no permiten pintar los valores de la OMS.",
        "55 dB at night is the acoustic quality target Spain sets for existing residential areas (Real Decreto "
        "1367/2007, annex II, table A: Ln 55 dB(A)). The WHO recommends less: 45 dB at night for road traffic, 44 for "
        "rail and 40 for aircraft (Environmental Noise Guidelines for the European Region, 2018). The official maps start "
        "at 50 dB, so they cannot paint the WHO's values."),
    "share": tr(
        "Cada hexágono da la parte de su superficie, tierra y mar, donde algún mapa oficial da 55 dB o más de noche. Los "
        "mapas se leen en una malla de puntos cada 50 metros y un punto cuenta una vez aunque lo alcancen varios mapas. "
        "Se suman las carreteras, el tren, los aviones y la industria de cada mapa por separado; el mapa de todas las "
        "fuentes juntas, que solo hacen algunas ciudades, no entra en la superficie. Los tramos de color de la leyenda "
        "son una convención de este mapa.",
        "Each hex gives the part of its area, land and sea, where some official map gives 55 dB or more at night. The "
        "maps are read on a lattice of points every 50 metres, and a point counts once however many maps reach it. "
        "Roads, rail, aircraft and industry of each map count separately; the all-sources map, which only some cities "
        "make, is left out of the area. The colour steps of the legend are a convention of this map."),
    "units": tr(
        "Las personas son las cifras oficiales de cada mapa: las que viven en casas cuya fachada más expuesta pasa de "
        "55 dB de noche. No hay cifra por hexágono, y las de mapas distintos no se suman: una casa junto a dos carreteras "
        "cuenta una vez en cada una.",
        "The people are each map's official figures: those living in homes whose most exposed facade gets over 55 dB at "
        "night. There is no figure per hex, and figures of different maps are not added up: a home next to two roads "
        "counts once on each."),
    "missing": tr(
        "Un hexágono sin color no está en silencio: allí no hay mapa. La ley pide mapas de las aglomeraciones de más de "
        "100.000 habitantes, de las carreteras con más de tres millones de vehículos al año, de las vías con más de "
        "30.000 trenes y de los aeropuertos con más de 50.000 movimientos, y no todas las administraciones los han "
        "entregado.",
        "A hex without colour is not quiet: there is no map there. The law asks for maps of agglomerations over 100,000 "
        "residents, roads with over three million vehicles a year, railways with over 30,000 trains and airports with "
        "over 50,000 movements, and not every authority has delivered them."),
}
DESCRIPTION = tr(
    "La parte de cada hexágono donde los mapas estratégicos de ruido de la {phase}.ª fase (situación de {year}) dan "
    "55 dB o más de noche (Lnight, de 23 a 7 h), sumando carreteras, tren, aviones e industria. Fuente: MITECO, SICA, "
    "mapas estratégicos de ruido, {phase}.ª fase, hechos por cada ayuntamiento, comunidad, diputación, el Ministerio de "
    "Transportes, Adif y los operadores. El MITECO no avala este mapa.",
    "The part of each hex where the {phase}th-round strategic noise maps (the situation in {year}) give 55 dB or more at "
    "night (Lnight, 11 pm to 7 am), with roads, rail, aircraft and industry together. Source: MITECO, SICA, strategic "
    "noise maps, round {phase}, made by each town council, region, provincial council, the Ministry of Transport, Adif "
    "and the operators. MITECO does not endorse this map.")


# --- the lattice ------------------------------------------------------------------------------------------------------
def rows_of(flat: dict[str, list[int]]) -> dict[int, list[tuple[int, int]]]:
    return {int(k): [(v[i], v[i + 1]) for i in range(0, len(v), 2)] for k, v in flat.items()}


def union(parts) -> dict[int, list[tuple[int, int]]]:
    """The samples of all `parts` ({row: spans} each), each once: every row's spans sorted and joined."""
    rows: dict[int, list[tuple[int, int]]] = {}
    for p in parts:
        for k, row in p.items():
            rows.setdefault(k, []).extend(row)
    out = {}
    for k, row in rows.items():
        row.sort()
        joined = [list(row[0])]
        for a, b in row[1:]:
            if a <= joined[-1][1]:
                joined[-1][1] = max(joined[-1][1], b)
            else:
                joined.append([a, b])
        out[k] = [tuple(s) for s in joined]
    return out


def size(rows) -> int:
    return sum(b - a for row in rows.values() for a, b in row)


class Lattice:
    """The hex of each lattice sample: EPSG:3035 metres → lon/lat → map km → grid cell (-1 off the grid)."""

    def __init__(self, grid, project, step: float = STEP_M, block: int = BLOCK):
        self.grid, self.project, self.step, self.block = grid, project, step, block
        self.laea = LambertAzimuthalEllipsoid()
        self._blocks: dict[tuple[int, int], int | None] = {}

    def at(self, x: float, y: float) -> int:
        return self.grid.cell_at(*self.project(*self.laea.inverse(x, y)))

    def sample(self, k: int, j: int) -> int:
        return self.at((j + 0.5) * self.step, (k + 0.5) * self.step)

    def block_cell(self, bk: int, bj: int) -> int | None:
        """The hex every sample of a block lies in when its four outer corners share one (a hex is convex and the
        projections are smooth over 500 m), else None."""
        key = (bk, bj)
        if key not in self._blocks:
            side = self.block * self.step
            x0, y0 = bj * side, bk * side
            cells = {self.at(x0 + dx, y0 + dy) for dx in (0, side) for dy in (0, side)}
            self._blocks[key] = cells.pop() if len(cells) == 1 else None
        return self._blocks[key]

    def count(self, rows) -> dict[int, int]:
        """{cell: samples} of {row: spans}; samples off the grid are left out."""
        out: dict[int, int] = {}
        b = self.block
        for k, row in rows.items():
            bk = k // b
            for j0, j1 in row:
                j = j0
                while j < j1:
                    bj = j // b
                    end = min(j1, (bj + 1) * b)
                    c = self.block_cell(bk, bj)
                    if c is not None:
                        out[c] = out.get(c, 0) + end - j
                    else:
                        for jj in range(j, end):
                            cc = self.sample(k, jj)
                            out[cc] = out.get(cc, 0) + 1
                    j = end
        out.pop(-1, None)
        return out


# --- units ------------------------------------------------------------------------------------------------------------
ROAD_CODE = re.compile(r"^C_[A-Z]{3}_(\d\d)_(.+?)(?:_(\d{3}[A-Z]?))?$")


def road_name(code: str) -> tuple[str, str | None]:
    """(road, province code) of a road stretch's code: 'C_AGE_42_A-2_003' → ('A-2', '42'); (code, None) when it does
    not follow SICA's pattern."""
    m = ROAD_CODE.match(code)
    if not m or m.group(1) not in PROVINCES:
        return code, None
    return m.group(2).replace("_", " "), m.group(1)


def clean(name: str) -> str:
    """An API line name as the map writes it: underscores as spaces, no stretch number, no soft hyphens."""
    name = re.sub(r"_\d{3}$", "", name.replace("­", ""))
    return " ".join(name.replace("_", " ").split())


def unit_name(f: dict, uid: str, api_names: dict, airports: dict) -> dict:
    """The fields that name a unit: `name` plus `road` and `province` (a road stretch, the province's INE code) or `icao`
    (an airport)."""
    kind = f["kind"]
    if not uid:  # contours that name no unit: the file's own
        return {"name": f["name"]}
    if kind == "agglomeration":
        return {"name": f["label"]}
    if kind == "road":
        road, prov = road_name(uid)
        return {"name": road, "road": road, **({"province": prov} if prov else {})}  # the map's own province names
    if kind == "airport":
        return {"name": airports.get(uid) or clean(api_names.get(uid, uid)), "icao": uid}
    return {"name": clean(api_names.get(uid, uid))}


def doc(interim: dict, world: dict, padron: dict, airports: dict, municipalities: list[dict]) -> dict:
    grid = HexGrid(**world["grid"])
    proj = active().world_projection(world)
    lattice = Lattice(grid, proj)
    hex_km2 = 1.5 * math.sqrt(3) * grid.radius ** 2
    land = [o >= 0 for o in world["owner"]]
    api_names = {u["code"]: u["name"] for kind in interim["api"].values() for u in kind["units"]}
    air_names = {a["id"]: a["name"] for a in airports["airports"]}

    units, loud_by_cat, mapped_parts, agg_parts = [], {c: [] for c in CATEGORIES}, [], []
    for f in interim["files"]:
        mapped = rows_of(f["mapped"])
        mapped_parts.append(mapped)
        if f["kind"] == "agglomeration":
            agg_parts.append(mapped)
        for uid, u in sorted(f["units"].items()):
            loud = {c: rows_of(s) for c, s in u["loud"].items()}
            for c, s in loud.items():
                loud_by_cat[c].append(s)
            mine = lattice.count(union(loud.values()))
            units.append({
                "key": f"{f['key']}:{uid}", "kind": f["kind"], **unit_name(f, uid, api_names, air_names),
                "author": f["author"], "source": u["source"],
                "people": u["people"], "people_55": u["people_55"], "municipalities": u["municipalities"],
                "_cells": {c: n for c, n in mine.items() if land[c]},
                "_road_km2": round(size(loud.get("road", {})) * SAMPLE_KM2, 1),
            })
    units.sort(key=lambda u: (KIND_ORDER.index(u["kind"]), u["name"].lower(), u["key"]))

    share = lambda n: min(100.0, round(n * SAMPLE_KM2 / hex_km2 * 100, DECIMALS))  # noqa: E731
    by_cat = {c: lattice.count(union(parts)) for c, parts in loud_by_cat.items()}
    total = lattice.count(union(s for parts in loud_by_cat.values() for s in parts))
    mapped_cells = {c for c in lattice.count(union(mapped_parts)) if land[c]}

    cells = {}
    for c, n in sorted(total.items()):
        if not land[c]:
            continue
        here = sorted(((u["_cells"][c], i) for i, u in enumerate(units) if c in u["_cells"]), key=lambda p: (-p[0], p[1]))
        cells[str(c)] = {"share": share(n), "by": {k: share(v[c]) for k, v in by_cat.items() if v.get(c)},
                         "units": [i for _, i in here]}
    out_units = []
    for u in units:
        cell_list = sorted(u.pop("_cells"))
        u.pop("_road_km2")
        out_units.append({**u, "cells": cell_list})

    missing = missing_lists(interim, padron, municipalities, union(agg_parts))
    road_rail = sorted({f["author"] for f in interim["files"] if f["kind"] in ("road", "rail")})
    return {
        "version": VERSION, "source": SOURCE, "phase": PHASE, "year": YEAR, "retrieved": interim["retrieved"],
        "indicator": "Lnight", "threshold_db": THRESHOLD_DB, "step_m": STEP_M, "categories": list(CATEGORIES),
        "bands": list(BANDS), "mapped": sorted(mapped_cells), "cells": cells, "units": out_units,
        "coverage": {"agglomerations": sum(u["kind"] == "agglomeration" for u in out_units),
                     "airports": sum(u["kind"] == "airport" for u in out_units), "authorities": len(road_rail)},
        "missing": missing,
        "skipped": [{"file": r["file"], "reason": r["reason"]} for r in interim["pinned"] if r["use"] == "skip"],
        "rules": RULES, "description": DESCRIPTION.format(phase=str(PHASE), year=str(YEAR)), "home": HOME,
        "vintage": f"MITECO, SICA, {PHASE}.ª fase",
    }


def overlap(a, b) -> int:
    """The samples two {row: merged spans} share."""
    n = 0
    for k, row in a.items():
        other = b.get(k)
        if not other:
            continue
        i = j = 0
        while i < len(row) and j < len(other):
            lo, hi = max(row[i][0], other[j][0]), min(row[i][1], other[j][1])
            n += max(0, hi - lo)
            if row[i][1] < other[j][1]:
                i += 1
            else:
                j += 1
    return n


def municipality_spans(rings: list) -> dict[int, list[tuple[int, int]]]:
    """A municipality's lon/lat rings as lattice spans (EPSG:3035)."""
    laea = LambertAzimuthalEllipsoid()
    return union([spans([[laea(lon, lat) for lon, lat in r] for r in rings])])


def missing_lists(interim: dict, padron: dict, municipalities: list[dict], agg) -> dict:
    """Where Spain has no map: the API's agglomerations without a used file, its road and rail institutions without
    one, and the municipalities of BIG residents or more of which agglomeration maps reach less than COVERED_KM2 (their
    SIANE boundary on the lattice). `agg`: the agglomeration maps' samples, {row: merged spans}."""
    used = [r for r in interim["pinned"] if r["use"] == "use"]
    have_ume = {r["ume"].lower() for r in used if r["ume"]}
    aggs = sorted(u["name"] for u in interim["api"]["agglomeration"]["units"] if u["code"].lower() not in have_ume)
    authorities = []
    for kind in ("road", "rail", "airport"):
        have = {r["institution"] for r in used if r["kind"] == kind and r["institution"]}
        authorities += [{"kind": kind, "name": i["name"]} for i in interim["api"][kind]["institutions"]
                        if i["name"] not in have]
    year = str(padron["year"])
    shapes = {m["geoid"]: m["rings"] for m in municipalities}
    big = []
    for code, m in sorted(padron["municipalities"].items()):
        if (m["pop"].get(year) or 0) < BIG:
            continue
        if code not in shapes:
            raise RuntimeError(f"municipality {code} ({m['display']}) has no SIANE boundary")
        mine = municipality_spans(shapes[code])
        if overlap(mine, agg) * SAMPLE_KM2 < COVERED_KM2:
            big.append({"ine": code, "name": m["display"], "population": m["pop"][year]})
    return {"agglomerations": aggs, "authorities": sorted(authorities, key=lambda a: (a["kind"], a["name"])),
            "big_municipalities": big, "padron_year": int(year)}


def build() -> None:
    out = doc(load_interim(SOURCE), load_interim("_world"), load_interim("ine_padron"), load_interim("aena_airports"),
              load_interim("siane")["municipalities"])
    write_web(f"{FILE}.json", out)
    print(f"    {FILE}.json: {len(out['mapped'])} hexes mapped, {len(out['cells'])} with 55 dB or more, "
          f"{len(out['units'])} units")


# --- check -----------------------------------------------------------------------------------------------------------
def anchor_values(interim: dict) -> dict[str, float]:
    """The anchors' values in the interim: a unit's people_55, or its road area at 55 dB or more in km²."""
    out = {}
    for name, (key, what, _, _) in ANCHORS.items():
        file_key, uid = key.split(":", 1)
        f = next((f for f in interim["files"] if f["key"] == file_key and uid in f["units"]), None)
        if f is None:
            continue
        u = f["units"][uid]
        out[name] = u["people_55"] if what == "people_55" else size(rows_of(u["loud"].get("road", {}))) * SAMPLE_KM2
    return out


def check_doc(d: dict, owner: list[int], interim: dict | None = None) -> list[tuple[str, str]]:
    bad, out = [], []
    mapped = set(d["mapped"])
    n_units = len(d["units"])
    for c, e in d["cells"].items():
        if not 0 < e["share"] <= 100 or any(not 0 < v <= 100 for v in e["by"].values()):
            bad.append(f"hex {c}: share {e['share']} or {e['by']} outside (0, 100]")
        if int(c) not in mapped:
            bad.append(f"hex {c}: a share but not mapped")
        if owner[int(c)] < 0:
            bad.append(f"hex {c}: off land")
        if any(not 0 <= i < n_units for i in e["units"]):
            bad.append(f"hex {c}: a unit line pointing nowhere")
    if any(owner[c] < 0 for c in mapped):
        bad.append("mapped hexes off land")
    for u in d["units"]:
        if u["people"] is not None and sum(u["people"].values()) != u["people_55"]:
            bad.append(f"{u['key']}: people_55 is not the sum of its bands")
    if interim is not None:
        got = anchor_values(interim)
        for name, (key, _, want, tol) in ANCHORS.items():
            if name not in got or abs(got[name] - want) > tol:
                bad.append(f"anchor {name} ({key}): {got.get(name)}, expected {want} ± {tol}")
        for what, files in interim.get("pin_diff", {}).items():
            for f in files:
                out.append(("NOTE", f"{FILE}.json: SICA's page {'offers' if what == 'new' else 'no longer offers'} "
                                    f"{f}; update pipeline/sources/es/data/sica_ruido_4f.csv"))
    if bad:
        return out + [("FAIL", f"{FILE}.json: {m}") for m in bad[:10]]
    return out + [("PASS", f"{FILE}.json: {len(mapped)} hexes mapped, {len(d['cells'])} with 55 dB or more at night, "
                           f"{n_units} units; shares in (0, 100], every hex with a share mapped and on land"
                           + ("; Madrid 337,200 and Zaragoza 137,449 people, Madrid's road area 104.3 km²"
                              if interim is not None else ""))]


def check(web_dir) -> list[tuple[str, str]]:
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_ruido)")]
    return check_doc(json.loads(path.read_text()), load_interim("_world")["owner"], load_interim(SOURCE))
