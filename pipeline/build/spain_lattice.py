"""The 1 km lattice points of Spain's land hexes, located once for the builders that sample something under each hex
(spain_fauna.py: the EEA 10 km squares; spain_renewables.py: the wind and irradiation rasters). spain_parque.py asks
for a finer lattice (`step_km`).

`world.hex_lattice(radius, 1.0)` gives 84 points per 10 km hex (0.5 km, 348). Each point carries its real lon/lat
(`proj.inverse`, which undoes the Canary inset's shift) and the index of the SIANE municipality it falls in, -1 for
none (sea, or abroad).
"""

from __future__ import annotations

from ..core.geo import Shape, ShapeIndex
from ..core.hexgrid import HexGrid
from .world import hex_lattice

STEP_KM = 1.0


def land_points(owner: list[int], proj, grid: HexGrid, municipalities: list[dict], step_km: float = STEP_KM
                ) -> dict[int, list[tuple[float, float, int]]]:
    """For each land hex, its lattice points (every `step_km`) as (lon, lat, municipality index or -1), in lattice
    order."""
    index = ShapeIndex([Shape([[proj(lon, lat) for lon, lat in r] for r in m["rings"]]) for m in municipalities],
                       cell_km=20)
    lattice = hex_lattice(grid.radius, step_km)
    out = {}
    for i, o in enumerate(owner):
        if o < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        points = []
        for ox, oy in lattice:
            x, y = cx + ox, cy + oy
            points.append((*proj.inverse(x, y), index.locate(x, y)))
        out[i] = points
    return out
