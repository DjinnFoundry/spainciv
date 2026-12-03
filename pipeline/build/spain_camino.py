"""The Camino Francés on the hex map (`camino.json`, loaded by the game's Camino tab, web/js/ext/game/camino.js;
DECISIONS A146, A147, E405-E408).

Each of the 33 FEAACS main stages (sources/es/caminos_santiago.py) is projected with the world projection, sampled
every infrastructure.SAMPLE_KM and snapped to a chain of neighbouring hexes (sample_cells, chain_of), the rule of the
map's roads and rail. Only land hexes are kept: stage 1 starts in France, so it begins at its first Spanish hex (E406).
A stage's `end` is the hex of its oriented end point, and its `municipality` and `province` are the SIANE municipality
that holds that point (spain_unciv_wonders.municipality_at); a point in no municipality (or in two) stops the build, naming the stage. Stage
km are the federation's (each stage's FEAACS page, or its town tables for a stage whose line retraced itself), never
the hex chain's; such a stage also carries its page's `listed_km` and the line's `line_km` for its fold (E405).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.geo import Shape
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from .infrastructure import chain_of, sample_cells
from .spain_unciv_wonders import municipality_at
from .texts_es import vintage

REQUIRES = ["_world", "caminos_santiago", "siane"]
PRODUCES = ["camino.json"]
COUNTRIES = ("es",)

FILE = "camino.json"
STAGES = 33
SANTIAGO = "15078"  # INE code of Santiago de Compostela
ATTRIBUTION = "Obra derivada de Rutas de Caminos de Santiago 2020-2026 CC-BY 4.0 FEAACS"
ATTRIBUTION_URL = "https://www.caminosantiago.org/cpperegrino/comun/inicio.asp"
HOLY_YEAR_SOURCE = ("https://www.caminodesantiago.gal/es/descubre/origenes-y-evolucion/el-ano-santo-compostelano")


def stage_cells(grid: HexGrid, proj, owner: list[int], line: list) -> list[int]:
    """The land hexes of a lon/lat line, in order, as a chain of neighbours (foreign and sea hexes left out)."""
    pts = [proj(lon, lat) for lon, lat in line]
    cells: list[int] = []
    for run in sample_cells(grid, pts):
        for c in chain_of(grid, run):
            if owner[c] >= 0 and (not cells or cells[-1] != c):
                cells.append(c)
    if not cells:  # a stage inside one hex: its end point's
        c = grid.cell_at(*pts[-1])
        cells = [c] if c >= 0 and owner[c] >= 0 else []
    return cells


def build_stages(grid: HexGrid, proj, owner: list[int], stages: list[dict], municipalities: list[dict]) -> list[dict]:
    shapes = [(Shape(m["rings"]), m) for m in municipalities]
    out = []
    for n, s in enumerate(stages, 1):
        cells = stage_cells(grid, proj, owner, s["line"])
        lon, lat = s["line"][-1]
        end = grid.cell_at(*proj(lon, lat))
        try:
            muni = municipality_at(shapes, lon, lat)
        except RuntimeError as err:
            raise RuntimeError(f"{s['id']}: its end is not in one SIANE municipality ({err})") from err
        stage = {"n": n, "id": s["id"], "from": s["from"], "to": s["to"], "km": s["km"], "url": s["url"],
                 "cells": cells, "end": end, "municipality": muni["geoid"], "province": muni["geoid"][:2]}
        stage.update({k: s[k] for k in ("listed_km", "line_km") if k in s})
        out.append(stage)
    return out


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    src = load_interim_payload("caminos_santiago")
    stages = build_stages(grid, proj, owner, src["data"]["stages"], load_interim("siane")["municipalities"])
    doc = {
        "version": 1,
        "route": {"id": "ES01", "name": tr("Camino Francés", "French Way")},
        "source": "caminos_santiago",
        "vintage": vintage(src["vintage"]),
        "attribution": ATTRIBUTION,
        "attribution_url": ATTRIBUTION_URL,
        "holy_year_source": HOLY_YEAR_SOURCE,
        "km": round(sum(s["km"] for s in stages), 2),
        "stages": stages,
    }
    write_web(FILE, doc)
    print(f"    {len(stages)} stages, {doc['km']} km, {sum(len(s['cells']) for s in stages)} stage hexes, "
          f"ends in {stages[-1]['municipality']}")


def check(web_dir) -> list[tuple[str, str]]:
    """33 stages, each starting where the previous one ends (its name, and its land hexes in a chain of neighbours on
    or next to the previous stage's last hex), an `end` on land, the last stage ending in Santiago de Compostela, and
    `km` the sum of the stages."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the game's Camino tab is off)")] if is_es else []
    doc = json.loads(path.read_text(encoding="utf-8"))
    world = json.loads((web_dir / "world.json").read_text(encoding="utf-8"))
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    stages = doc.get("stages", [])
    out = []
    if len(stages) != STAGES:
        out.append(("FAIL", f"{FILE}: {len(stages)} stages, not {STAGES}"))
    prev = prev_to = None
    for s in stages:
        cells = s["cells"]
        if not cells:
            out.append(("FAIL", f"{FILE}: stage {s['n']} has no hex"))
            continue
        if any(not (0 <= c < grid.size) or owner[c] < 0 for c in cells) or not (0 <= s["end"] < grid.size) or owner[s["end"]] < 0:
            out.append(("FAIL", f"{FILE}: stage {s['n']} has a hex off Spain's land"))
        if any(b not in grid.neighbours(a) for a, b in zip(cells, cells[1:])):
            out.append(("FAIL", f"{FILE}: stage {s['n']}'s hexes are not a chain of neighbours"))
        if prev is not None and cells[0] != prev and cells[0] not in grid.neighbours(prev):
            out.append(("FAIL", f"{FILE}: stage {s['n']} does not start where stage {s['n'] - 1} ends"))
        if prev_to is not None and s["from"] != prev_to:
            out.append(("FAIL", f"{FILE}: stage {s['n']} starts at {s['from']!r}, stage {s['n'] - 1} ends at {prev_to!r}"))
        prev, prev_to = cells[-1], s["to"]
    if stages and stages[-1]["municipality"] != SANTIAGO:
        out.append(("FAIL", f"{FILE}: the last stage ends in {stages[-1]['municipality']}, not Santiago ({SANTIAGO})"))
    if abs(sum(s["km"] for s in stages) - doc.get("km", -1)) > 0.005:
        out.append(("FAIL", f"{FILE}: km {doc.get('km')} is not the sum of the stages"))
    if not out:
        out.append(("PASS", f"{FILE}: {len(stages)} stages, {doc['km']} km, {sum(len(s['cells']) for s in stages)} hexes"))
    return out
