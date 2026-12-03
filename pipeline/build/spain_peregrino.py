"""peregrino.json: the Camino Francés stage by stage as the Camino tab's «Andar en agosto» walks it: the towns, the
mapped drinking-water points and the August heat along each stage (web/js/ext/game/agosto.js; DECISIONS A224, E524-E527,
F212, F213).

* **Stages**: the 33 FEAACS main stages of the Camino tab (sources/es/caminos_santiago.py, the ids and km of
  camino.json), on their oriented and untangled lines.
* **Towns** (E526): each stage page's town table, «[ km to the next town ] Name [ km to Santiago ]», read two ways: the
  chain of leading figures, starting with the previous page's last row (the walk from the stage's start to its first
  town), and the differences of the Santiago column from the previous page's last row. Stage 1's first row is its own
  start. The chain whose end is nearer the stage's FEAACS km wins (the leading one on a tie; `towns_from`); when even
  that one is more than CHAIN_TOLERANCE off, it is scaled to the stage's km (`chain_km`, `scale`, `scaled`), and a
  scale outside SCALE_RANGE stops the build. The last row is the stage's end and takes camino.json's name. The others
  keep the federation's spelling (E405) with runs of spaces made one, two misspellings corrected (SPELLING), and the
  accents of an INE municipality within NEAR_MUNICIPALITY_KM whose name is the same without them (`spelling`).
* **Fountains** (E527): every osm_fuentes point within BUFFER_KM of the stage's line, at the fraction of the line where
  it projects, times the stage's km (the line is generalised to about 100 m, F156, so its own length is not the walk's).
  `x`, `y` are the point in world units, for the tab's map overlay.
* **Heat** (E525): the line sampled every SAMPLE_KM, each sample on its hex; consecutive samples on one hex make a run
  with that hex's August mean maximum and minimum (1991-2020), from AEMET's ROCIO grid as clima.json averages it
  (spain_clima.hex_members, hex_values), or AEMET's province normal for a hex with no grid value. A sample off Spain's
  land (stage 1's French km) takes the stage's first Spanish hex.
* **at**: the line's midpoint, where the browser works out the 15 August sunrise and sunset (ext/sun/solar.js).
* **track**: the line in world units every SAMPLE_KM of the stage's km (the last point its end), for the overlay's
  line and the walker's marker at a km.
"""

from __future__ import annotations

import json
import math
import unicodedata
from pathlib import Path

from ..core.geo import haversine_km
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.caminos_santiago import ATTRIBUTION
from . import spain_camino
from .spain_clima import hex_members, hex_values
from .texts_es import vintage

REQUIRES = ["_world", "caminos_santiago", "osm_fuentes", "aemet_rocio", "aemet_normales_provincias", "siane"]
PRODUCES = ["peregrino.json"]
COUNTRIES = ("es",)

FILE = "peregrino.json"
VERSION = 1
AUGUST = 7  # 0-based month
BUFFER_KM = 0.25  # a fountain this near the stage's line is on the way (E527)
SAMPLE_KM = 0.5  # the heat runs' sampling step along a stage
CHAIN_TOLERANCE = 0.05  # a town chain ending this near the stage's km is used as it is (E526)
SCALE_RANGE = (0.95, 1.05)  # a town chain scaled beyond this is a wrong table, not a rounding (E526)
SCALE_NOTE = 0.02  # a stage whose chain is scaled more than this is `scaled`: check() names it, the fold says it
DRY_LISTED = 3  # check() names this many of the longest stretches without a mapped fountain
NEAR_MUNICIPALITY_KM = 10.0  # a municipality whose centre is this near a town's point may lend it its accents
# Plain misspellings in the FEAACS tables (E526): the INE municipality Villamayor de Monjardín (31255) and the abbey of
# Santa María de Benevívere, as Carrión de los Condes's council writes it.
SPELLING = {"Villamayor de Mojardin": "Villamayor de Monjardín",
            "Abadía de Santa María de Benevivede": "Abadía de Santa María de Benevívere"}
OSM_CREDIT = tr("© colaboradores de OpenStreetMap (ODbL)", "© OpenStreetMap contributors (ODbL)")
OSM_URL = "https://www.openstreetmap.org/copyright"
AEMET_CREDIT = "AEMET"
SOURCES = ["osm_fuentes", "caminos_santiago", "aemet_rocio", "aemet_normales_provincias"]


# --- geometry -------------------------------------------------------------------------------------------------------

def _local(line: list) -> tuple[list[tuple[float, float]], float, float]:
    """The line in km on a plane tangent at its mean latitude (equirectangular, as caminos_santiago._near_line; a stage
    spans a few tens of km), with the factors (kx, ky) that put a lon/lat there."""
    lat0 = sum(p[1] for p in line) / len(line)
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    return [(x * kx, y * ky) for x, y in line], kx, ky


def _cumulative(xy: list) -> list[float]:
    cum = [0.0]
    for a, b in zip(xy, xy[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    return cum


def fountains_on(line: list, points: list, km: float, buffer_km: float = BUFFER_KM) -> list[tuple[float, list]]:
    """The points ([lon, lat, …]) within `buffer_km` of a stage's lon/lat line, each with its km: the distance along the
    line to where it projects, as a fraction of the line's length, times the stage's `km` (rounded to 0.01). Sorted by
    km: [(km, point)]."""
    xy, kx, ky = _local(line)
    cum = _cumulative(xy)
    length = cum[-1]
    xs, ys = [p[0] for p in xy], [p[1] for p in xy]
    x0, x1, y0, y1 = min(xs) - buffer_km, max(xs) + buffer_km, min(ys) - buffer_km, max(ys) + buffer_km
    out = []
    for p in points:
        q = (p[0] * kx, p[1] * ky)
        if not (x0 <= q[0] <= x1 and y0 <= q[1] <= y1):
            continue
        best, along = math.inf, 0.0
        for k, (a, b) in enumerate(zip(xy, xy[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            seg2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / seg2)) if seg2 else 0.0
            d = math.dist(q, (a[0] + t * dx, a[1] + t * dy))
            if d < best:
                best, along = d, cum[k] + t * math.sqrt(seg2)
        if best <= buffer_km:
            out.append((round(along / length * km, 2) if length else 0.0, p))
    return sorted(out, key=lambda f: (f[0], f[1][0], f[1][1]))


def point_at(line: list, fraction: float) -> list[float]:
    """The lon/lat point at `fraction` (0..1) of a line's length."""
    cum = [0.0]
    for a, b in zip(line, line[1:]):
        cum.append(cum[-1] + haversine_km(a, b))
    target = max(0.0, min(1.0, fraction)) * cum[-1]
    for k in range(len(line) - 1):
        if cum[k + 1] >= target:
            seg = cum[k + 1] - cum[k]
            t = (target - cum[k]) / seg if seg else 0.0
            a, b = line[k], line[k + 1]
            return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
    return list(line[-1])


# --- towns ----------------------------------------------------------------------------------------------------------

def _bare(name: str) -> str:
    """A name without its accents and diaereses, lower case; the ñ stays (Liñares is not Linares)."""
    return "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c) or c == "\u0303").lower()


def spelling(name: str, at: list, municipalities: list) -> str:
    """A town's name as shown (module docstring): spaces made one, SPELLING, then the name of a municipality whose
    centre is within NEAR_MUNICIPALITY_KM of `at` (lon, lat) and that differs from it only in accents."""
    name = " ".join(name.split())
    name = SPELLING.get(name, name)
    bare = _bare(name)
    for m in municipalities:
        if m["name"] != name and _bare(m["name"]) == bare and haversine_km(at, m["centre"]) <= NEAR_MUNICIPALITY_KM:
            return unicodedata.normalize("NFC", m["name"])
    return name


def town_positions(stage: dict, prev_towns: list | None) -> dict:
    """A stage's towns on its FEAACS km (module docstring): {towns: [{name, km}], towns_from, chain_km, scale, scaled}.
    `stage` has id, to, km and towns ([name, km to Santiago, km to the next town] rows); `prev_towns` is the previous
    stage's rows, or None for the first stage, whose first row is its own start (left out: the walk starts there)."""
    rows = stage["towns"]
    at, leading = (prev_towns[-1][2] if prev_towns else 0.0), []
    for row in rows:
        leading.append(at)
        at += row[2]
    base = prev_towns[-1][1] if prev_towns else rows[0][1]
    santiago = [base - row[1] for row in rows]
    off = lambda chain: round(abs(chain[-1] - stage["km"]), 2)
    towns_from, positions = ("santiago", santiago) if off(santiago) < off(leading) else ("next", leading)
    chain = positions[-1]
    if chain <= 0 or any(b <= a for a, b in zip(positions, positions[1:])):
        raise RuntimeError(f"{stage['id']}: its town table does not run forward ({towns_from} chain {positions})")
    scale = 1.0 if off(positions) <= CHAIN_TOLERANCE else stage["km"] / chain
    if not SCALE_RANGE[0] <= scale <= SCALE_RANGE[1]:
        raise RuntimeError(f"{stage['id']}: its town table gives {chain:.2f} km for a {stage['km']} km stage "
                           f"(scale {scale:.3f}, outside {SCALE_RANGE[0]}..{SCALE_RANGE[1]})")
    towns = [{"name": row[0], "km": round(p * scale, 2)} for row, p in zip(rows[:-1], positions) if p > 0]
    towns.append({"name": stage["to"], "km": stage["km"]})
    return {"towns": towns, "towns_from": towns_from, "chain_km": round(chain, 2), "scale": round(scale, 4),
            "scaled": abs(scale - 1) > SCALE_NOTE}


# --- heat -----------------------------------------------------------------------------------------------------------

def heat_runs(line: list, km: float, cell_of, temps) -> list[dict]:
    """The stage's August heat by stretch (module docstring): [{km (where the stretch starts), cell, tmin, tmax, from}].
    cell_of(lon, lat) is the land hex of a point (or -1 off Spain's land); temps(cell) its (tmin, tmax, "grid" |
    "province")."""
    steps = max(1, math.ceil(km / SAMPLE_KM))
    samples = [(min(km, k * SAMPLE_KM), cell_of(*point_at(line, min(1.0, k * SAMPLE_KM / km)))) for k in range(steps + 1)]
    first = next((c for _, c in samples if c >= 0), -1)
    if first < 0:
        raise RuntimeError("a stage with no sample on Spain's land")
    runs: list[dict] = []
    for at, c in samples[:-1]:  # the last sample is the stage's end: it starts no stretch
        c = c if c >= 0 else first
        if runs and runs[-1]["cell"] == c:
            continue
        tmin, tmax, src = temps(c)
        runs.append({"km": round(at, 2), "cell": c, "tmin": tmin, "tmax": tmax, "from": src})
    return runs


def august_temps(world: dict, proj, grid: HexGrid) -> callable:
    """temps(cell) for heat_runs: the hex's ROCIO August mean (tmin, tmax, "grid") as clima.json has it, else its
    province's AEMET normal (…, "province")."""
    regions = load_interim("aemet_rocio")["regions"]
    official = load_interim("aemet_normales_provincias")["provinces"]
    owner, states = world["owner"], world["states"]
    cells, _, members = hex_members(regions, proj, grid, owner)
    by_cell = dict(zip(cells, members))
    cache: dict[int, tuple] = {}

    def temps(c: int) -> tuple:
        if c not in cache:
            ms = by_cell.get(c)
            tmin = hex_values(regions, ms, "tmin")[AUGUST] if ms else None
            tmax = hex_values(regions, ms, "tmax")[AUGUST] if ms else None
            if tmin is None or tmax is None:
                p = official[states[owner[c]]]
                cache[c] = (p["tmin"][AUGUST], p["tmax"][AUGUST], "province")
            else:
                cache[c] = (tmin, tmax, "grid")
        return cache[c]

    return temps


# --- build ----------------------------------------------------------------------------------------------------------

def build_stages(stages: list[dict], points: list, proj, cell_of, temps, municipalities: list = ()) -> list[dict]:
    out, prev = [], None
    for n, s in enumerate(stages, 1):
        line = s["line"]
        fountains = [{"km": k, "x": round(x, 1), "y": round(y, 1)}
                     for k, p in fountains_on(line, points, s["km"]) for x, y in [proj(p[0], p[1])]]
        at = point_at(line, 0.5)
        steps = max(1, math.ceil(s["km"] / SAMPLE_KM))
        track = [[round(v, 1) for v in proj(*point_at(line, min(1.0, k * SAMPLE_KM / s["km"])))] for k in range(steps + 1)]
        towns = town_positions(s, prev)
        for x in towns["towns"][:-1]:
            x["name"] = spelling(x["name"], point_at(line, x["km"] / s["km"]), municipalities)
        out.append({"n": n, "id": s["id"], "from": s["from"], "to": s["to"], "km": s["km"],
                    "at": [round(at[0], 4), round(at[1], 4)], **towns, "fountains": fountains,
                    "heat": heat_runs(line, s["km"], cell_of, temps), "track": track})
        prev = s["towns"]
    return out


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    camino = load_interim_payload("caminos_santiago")
    osm = load_interim_payload("osm_fuentes")
    rocio = load_interim_payload("aemet_rocio")
    stages = camino["data"]["stages"]
    if len(stages) != spain_camino.STAGES:
        raise RuntimeError(f"{len(stages)} Camino stages, not {spain_camino.STAGES}")

    def cell_of(lon: float, lat: float) -> int:
        c = grid.cell_at(*proj(lon, lat))
        return c if c >= 0 and owner[c] >= 0 else -1

    municipalities = load_interim("siane")["municipalities"]
    out = build_stages(stages, osm["data"]["points"], proj, cell_of, august_temps(world, proj, grid), municipalities)
    write_web(FILE, {
        "version": VERSION, "sources": SOURCES,
        "osm_vintage": vintage(osm["vintage"]), "rocio_vintage": vintage(rocio["vintage"]),
        "attribution": {"openstreetmap": OSM_CREDIT, "osm_url": OSM_URL, "feaacs": ATTRIBUTION,
                        "feaacs_url": spain_camino.ATTRIBUTION_URL, "aemet": AEMET_CREDIT},
        "buffer_km": BUFFER_KM, "track_km": SAMPLE_KM, "stages": out,
    })
    print(f"    {len(out)} stages, {sum(len(s['fountains']) for s in out)} stage fountains, "
          f"{sum(len(s['towns']) for s in out)} towns, {sum(len(s['heat']) for s in out)} heat stretches")


# --- check ----------------------------------------------------------------------------------------------------------

def dry_stretches(doc: dict) -> list[tuple[float, int, str, str]]:
    """Every stage's longest stretch without a mapped fountain, as (km, stage n, from km, to km), the longest first."""
    out = []
    for s in doc["stages"]:
        marks = [0.0, *(f["km"] for f in s["fountains"]), s["km"]]
        gap, a, b = max((b - a, a, b) for a, b in zip(marks, marks[1:]))
        out.append((round(gap, 1), s["n"], a, b))
    return sorted(out, reverse=True)


def stage_errors(s: dict, width: float, height: float) -> list[str]:
    errs, km = [], s["km"]
    for f in s["fountains"]:
        if not 0 <= f["km"] <= km:
            errs.append(f"a fountain at km {f['km']} outside 0..{km}")
        if not (0 <= f["x"] <= width and 0 <= f["y"] <= height):
            errs.append(f"a fountain at ({f['x']}, {f['y']}) outside the world box")
    if [f["km"] for f in s["fountains"]] != sorted(f["km"] for f in s["fountains"]):
        errs.append("fountains not sorted by km")
    towns = [t["km"] for t in s["towns"]]
    if not towns or any(not 0 <= x <= km for x in towns):
        errs.append(f"a town outside 0..{km}")
    if any(b <= a for a, b in zip(towns, towns[1:])):
        errs.append("towns not increasing")
    if not towns or towns[-1] != km or s["towns"][-1]["name"] != s["to"]:
        errs.append("the last town is not the stage's end")
    track = s.get("track", [])
    if len(track) != max(1, math.ceil(km / SAMPLE_KM)) + 1:
        errs.append(f"a track of {len(track)} points, not one every {SAMPLE_KM} km")
    if any(not (0 <= x <= width and 0 <= y <= height) for x, y in track):
        errs.append("a track point outside the world box")
    heat = s["heat"]
    if not heat or heat[0]["km"] != 0 or any(b["km"] <= a["km"] for a, b in zip(heat, heat[1:])) or heat[-1]["km"] >= km:
        errs.append(f"heat stretches do not cover 0..{km}")
    if any(h["tmin"] >= h["tmax"] for h in heat):
        errs.append("a heat stretch with tmin ≥ tmax")
    return errs


def check(web_dir) -> list[tuple[str, str]]:
    """33 stages with camino.json's ids; towns, fountains and heat stretches inside each stage, in order, covering it;
    fountains inside the world box. NOTEs: the stages whose town chain was scaled more than SCALE_NOTE, and the longest
    stretches without a mapped fountain."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    world_path = web_dir / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8")) if world_path.exists() else {}
    if not path.exists():
        is_es = world.get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the Camino tab's August walk is off)")] if is_es else []
    doc = json.loads(path.read_text(encoding="utf-8"))
    stages = doc.get("stages", [])
    out = []
    if len(stages) != spain_camino.STAGES:
        out.append(("FAIL", f"{FILE}: {len(stages)} stages, not {spain_camino.STAGES}"))
    camino_path = web_dir / spain_camino.FILE
    if camino_path.exists():
        ids = [s["id"] for s in json.loads(camino_path.read_text(encoding="utf-8"))["stages"]]
        if [s["id"] for s in stages] != ids:
            out.append(("FAIL", f"{FILE}: stage ids differ from {spain_camino.FILE}'s"))
    width, height = world.get("width", math.inf), world.get("height", math.inf)
    for s in stages:
        out += [("FAIL", f"{FILE}: stage {s['n']}: {e}") for e in stage_errors(s, width, height)]
    if any(r[0] == "FAIL" for r in out):
        return out
    scaled = [f"{s['n']} ({s['scale']:.3f})" for s in stages if s["scaled"]]
    if scaled:
        out.append(("NOTE", f"{FILE}: town tables scaled to the stage km by more than {SCALE_NOTE:.0%}: "
                            f"stages {', '.join(scaled)}"))
    dry = dry_stretches(doc)[:DRY_LISTED]
    out.append(("NOTE", f"{FILE}: longest stretches without a mapped fountain: "
                        + "; ".join(f"{g} km in stage {n} (km {a}-{b})" for g, n, a, b in dry)))
    out.append(("PASS", f"{FILE}: {len(stages)} stages, {sum(len(s['fountains']) for s in stages)} stage fountains, "
                        f"{sum(len(s['towns']) for s in stages)} towns"))
    return out
