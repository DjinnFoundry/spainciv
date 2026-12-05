"""parque.json: how much of each land hex MITECO's environmental zoning puts in each class of sensitivity, for a wind
farm and for a solar plant, for the lens and panel «Pon tu parque» (web/js/ext/parque; DECISIONS A237, E536-E538,
F218, F219).

* **Points**: spain_lattice.land_points every STEP_KM (348 per hex), each with its real lon/lat (the Canary inset
  undone) and kept only inside a SIANE municipality, as the energy lenses do (E233): the sea and Gibraltar, which the
  zoning gives a class, drop out.
* **Classes**: the class of the interim's 0.005° cell under each point (spain_renewables.sampler), counted per hex
  and technology, in the order of CLASSES (Máxima first), a row per land hex in world.json's order (DECISIONS A467):
  a land hex with no point counts zero in every class.
* **Spain's shares**: the classes of all the points, to one decimal.

Wind, irradiation and the MW already installed are not copied here: the browser reads them from the lenses
wind_speed, solar_ghi and renewables_mw, so each figure has one source. The rule of the game (who beats whom, the
frontier) is the browser's too (web/js/ext/parque/model.js), and `rule` says it in words.
"""

from __future__ import annotations

import gzip
import json
import math
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ..core.hexgrid import HexGrid, land_cells, on_land
from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.miteco_zonificacion import CLASSES, FILES, MISSING, SHA256, SUMMARY
from . import spain_lattice
from .spain_renewables import sampler

REQUIRES = ["_world", "siane", "miteco_zonificacion_renovables"]
FILE = "parque.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)
VERSION = 1
STEP_KM = 0.5
SOURCES = ["miteco_zonificacion_renovables", "global_wind_atlas", "pvgis_irradiacion", "power_plants_es"]
TECHS = ("eolica", "solar")
RESOURCE = {"eolica": ("wind_speed", 1), "solar": ("solar_ghi", 0)}  # the lens and its decimals, as model.js shows them
# The five classes as MITECO names them, with our own colours: one hue (OKLCH 38°), the lightest for Máxima, as
# the lens ramp paints a hex that is all Máxima (ordinal check of the dataviz validator against the panel, E536).
CLASS_NAMES = {"maxima": tr("Máxima (no recomendado)", "Highest (not recommended)"),
               "muy_alta": tr("Muy alta", "Very high"), "alta": tr("Alta", "High"),
               "moderada": tr("Moderada", "Moderate"), "baja": tr("Baja", "Low")}
CLASS_COLORS = {"maxima": "#ffcfbd", "muy_alta": "#ffa285", "alta": "#e28061", "moderada": "#af6d58",
                "baja": "#7d5a4f"}
NOTE = tr(
    "Orientativo, como dice el propio Ministerio: no sustituye a la evaluación ambiental de cada proyecto ni recoge la "
    "planificación que aprueban las comunidades autónomas. Las cinco clases agrupan su índice de sensibilidad "
    "ambiental por cortes naturales de Jenks (modelo 2024), y el Ministerio las da para leer el territorio a escala "
    "estatal o regional. El porcentaje de cada hexágono sale de contar la clase en un punto cada 500 m de su tierra; "
    "contra el mapa completo de 25 m se desvía alrededor de un punto.",
    "Indicative, in the Ministry's own words: it does not replace each project's environmental assessment, nor does "
    "it include the planning the autonomous communities approve. The five classes group its index of environmental "
    "sensitivity by Jenks natural breaks (model 2024), and the Ministry gives them for reading the land at the scale "
    "of the State or a region. Each hex's percentage comes from counting the class at one point every 500 m of its "
    "land; against the full 25 m map it is off by about one point.")
RULE = tr(
    "Una regla de juego nuestra, no del Ministerio: un hexágono le gana a otro si tiene tanto recurso o más y tanta "
    "tierra desaconsejada o menos, y es mejor en una de las dos al menos. Se comparan las cifras tal como se ven: el "
    "viento con un decimal, la irradiación y el porcentaje en enteros. La frontera son los hexágonos a los que no gana "
    "ninguno. No hay pesos ni nota combinada.",
    "A game rule of ours, not the Ministry's: one hex beats another if it has as much of the resource or more and as "
    "much discouraged land or less, and is better on at least one of the two. The figures are compared as shown: wind "
    "to one decimal, irradiation and the percentage as whole numbers. The frontier is the hexes no other hex beats. "
    "There are no weights and no combined score.")
# check()
ENCLAVES = ("35", "38", "51", "52")  # Las Palmas, Santa Cruz de Tenerife, Ceuta, Melilla: every land hex has data
MAX_MISSING = 0.005  # of the land hexes, at most this share without data
GZIP_BUDGET = 80_000


def counts(points: dict[int, list[tuple[float, float, int]]], windows: list[dict]) -> dict[int, list[int]]:
    """Per land hex, how many of its points inside a municipality (index >= 0) fall on each class, Máxima first; a
    hex without any is left out."""
    at = sampler(windows, missing=MISSING)
    out = {}
    for cell, pts in points.items():
        c = [0] * len(CLASSES)
        for lon, lat, k in pts:
            if k >= 0 and (v := at(lon, lat)) is not None:
                c[int(v)] += 1
        if any(c):
            out[cell] = c
    return out


def shares(per_cell: dict[int, list[int]]) -> list[float]:
    """The classes' shares of all the points, in %, to one decimal."""
    total = [sum(c[k] for c in per_cell.values()) for k in range(len(CLASSES))]
    n = sum(total) or 1
    return [round(100 * t / n, 1) for t in total]


def document(per_tech: dict[str, dict[int, list[int]]], owner: list[int]) -> dict:
    """parque.json from the counts of each technology, five per land hex (zero where neither has a point)."""
    empty = [0] * len(CLASSES)
    return {
        "version": VERSION,
        "sources": SOURCES,
        "step_km": STEP_KM,
        "classes": [{"id": k, "name": CLASS_NAMES[k], "color": CLASS_COLORS[k]} for k in CLASSES],
        "counts": {t: [v for row in on_land(list(per_tech[t].values()), list(per_tech[t]), owner, empty) for v in row]
                   for t in TECHS},
        "spain": {t: shares(per_tech[t]) for t in TECHS},
        "note": NOTE,
        "summary_url": SUMMARY,
        "rule": RULE,
    }


def build() -> None:
    world = load_interim("_world")
    munis = load_interim("siane")["municipalities"]
    zoning = load_interim("miteco_zonificacion_renovables")
    if zoning["classes"] != CLASSES:
        raise ValueError(f"miteco_zonificacion_renovables: classes {zoning['classes']}, expected {CLASSES}")
    proj, grid = active().world_projection(world), HexGrid(**world["grid"])
    points = spain_lattice.land_points(world["owner"], proj, grid, munis, step_km=STEP_KM)
    per_tech = {t: counts(points, zoning["tech"][t]) for t in TECHS}
    land = sum(o >= 0 for o in world["owner"])
    print(f"    parque: {sum(map(len, points.values()))} points on {len(points)} land hexes; "
          + ", ".join(f"{t} {len(c)} hexes, Máxima {shares(c)[0]} %" for t, c in per_tech.items())
          + f" (of {land})")
    write_web(FILE, document(per_tech, world["owner"]))


# --- check -------------------------------------------------------------------------------------------------------

def pinned_files() -> list[tuple[str, str]]:
    """A NOTE when a downloaded zoning zip is not the one miteco_zonificacion.SHA256 pins (MITECO replaced it)."""
    from ..core.fetch import read_manifest
    manifest = read_manifest("miteco_zonificacion_renovables")
    return [("NOTE", f"{FILE}: {file} has sha256 {manifest[file]['sha256'][:12]}…, not the pinned "
                     f"{SHA256[tech][:12]}…: MITECO changed the file")
            for tech, file in FILES.items() if file in manifest and manifest[file].get("sha256") != SHA256[tech]]


def js_round(x: float) -> int:
    """JavaScript's Math.round: the nearest whole number, a half up."""
    r = math.floor(x)
    return r + 1 if x - r >= 0.5 else r


def js_fixed(x: float, decimals: int) -> float:
    """+x.toFixed(decimals): the exact binary value rounded, a half up."""
    return float(Decimal(x).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def frontier(players: list[tuple[float, int]]) -> int:
    """How many players (resource, % Máxima) nobody beats, by the rule of model.js (≥ and ≤, better on one)."""
    out, best = 0, math.inf
    groups: dict[float, list[int]] = {}
    for r, s in players:
        groups.setdefault(r, []).append(s)
    for r in sorted(groups, reverse=True):
        low = min(groups[r])
        if low < best:
            out += groups[r].count(low)
        best = min(best, low)
    return out


def frontier_sizes(web_dir) -> dict[str, int] | None:
    """The size of the frontier the panel draws for each technology, from parque.json, world.json and the lens files,
    with the figures rounded as the browser rounds them; None without the files."""
    web_dir = Path(web_dir)
    paths = [web_dir / FILE, web_dir / "world.json"] + [web_dir / "lenses" / f"{lens}.json" for lens, _ in RESOURCE.values()]
    if not all(p.exists() for p in paths):
        return None
    doc, cells = json.loads(paths[0].read_text()), land_cells(json.loads(paths[1].read_text())["owner"])
    n = len(CLASSES)
    out = {}
    for t, (lens, decimals) in RESOURCE.items():
        values = json.loads((web_dir / "lenses" / f"{lens}.json").read_text())["values"]
        counts = doc["counts"][t]
        players = []
        for k, c in enumerate(cells):
            cs = counts[k * n:(k + 1) * n]
            if sum(cs) and values[c] is not None:
                players.append((js_fixed(values[c], decimals), js_round(100 * cs[0] / sum(cs))))
        out[t] = frontier(players)
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """parque.json has five non-negative counts per land hex and technology, a hex with points in one technology has
    points in the other, every land hex of the Canary Islands, Ceuta and Melilla has points, and at most MAX_MISSING of
    the land hexes has none; a NOTE when a zip is not the pinned one."""
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    is_es = world_path.exists() and json.loads(world_path.read_text()).get("country", {}).get("id") == "es"
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the lens «Pon tu parque» is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads(world_path.read_text())
    owner, states = world["owner"], world["states"]
    land, n = land_cells(owner), len(CLASSES)  # the file's rows (A467)
    bad = []
    rows = {}  # tech → its counts per land hex
    for t in TECHS:
        values = doc.get("counts", {}).get(t)
        if not isinstance(values, list) or len(values) != n * len(land):
            bad.append(f"{t}: not {n} counts per land hex")
        elif any(not isinstance(v, int) or v < 0 for v in values):
            bad.append(f"{t}: a count that is not a whole number ≥ 0")
        else:
            rows[t] = [values[k * n:(k + 1) * n] for k in range(len(land))]
        if len(doc.get("spain", {}).get(t, [])) != n:
            bad.append(f"{t}: Spain's shares are not {n}")
    if len(rows) < len(TECHS):
        return [("FAIL", f"{FILE}: " + "; ".join(bad))] + pinned_files()
    pointed = [[any(rows[t][k]) for t in TECHS] for k in range(len(land))]
    if any(any(p) and not all(p) for p in pointed):
        bad.append("a hex with points in one technology and not the other")
    have = {c for c, p in zip(land, pointed) if any(p)}
    if gaps := [c for c in land if c not in have and states[owner[c]].get("fips") in ENCLAVES]:
        bad.append(f"{len(gaps)} land hexes of the Canary Islands, Ceuta or Melilla without data: {gaps[:6]}")
    missing = [c for c in land if c not in have]
    if len(missing) > MAX_MISSING * len(land):
        bad.append(f"{len(missing)} of {len(land)} land hexes without data (at most {MAX_MISSING:.1%})")
    size = len(gzip.compress(path.read_bytes()))
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad))] + pinned_files()
    spain = ", ".join(f"{t} Máxima {doc['spain'][t][0]} %, Baja {doc['spain'][t][-1]} %" for t in TECHS)
    front = frontier_sizes(web_dir)
    front = "; frontier " + ", ".join(f"{t} {k}" for t, k in front.items()) if front else ""
    return [("PASS", f"{FILE}: {len(have)} of {len(land)} land hexes ({len(missing)} without data); {spain}"
                     f"{front}; {size / 1e3:.0f} kB gzipped")] + pinned_files()
