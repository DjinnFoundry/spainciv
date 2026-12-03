"""Deer in the Unciv mod (DECISIONS E448): the base ruleset's Deer (Bonus, on Forest or Tundra, worked by a Camp) in
the provinces where most deer are hunted. spain_unciv.py places them after the livestock, on the tiles still free, and
puts the counts in unciv.json's summary; pipeline/play.py writes the resource's line on the jugar page. No build(): a
helper of spain_unciv, not a builder.

* Data: the red deer, roe deer and fallow deer hunted in each province (miteco_caza, Anuario de Estadística Forestal
  2024) per km² of the province (spain_cazador.province_km2), and Spain's figure over the provinces with any of them
  (spain_cazador.harvest_density). A blank species counts as none in a province that has the others.
* Convention: a province with CERVID_DENSITY times Spain's figure or more gets one Deer, on the free Forest or Tundra
  tile holding most of its fine hexes whose centre lies in a 10 km square where the 2007 atlas (bdn_ieet) records roe
  deer or red deer (spain_cazador.utm_code). A province with no such tile gets none. Hunting counts what was shot, not
  how many animals live there; the play page says so.
* Wild boar gets no resource: the ruleset has none, and a resource of the mod's own would need an icon for little play
  (the cheese's rule, spain_unciv's docstring).
"""

from __future__ import annotations

from collections import Counter

from ..core.hexgrid import HexGrid
from . import unciv
from .spain_cazador import SOURCES as CAZADOR_SOURCES, harvest_density, utm_code

SOURCES = CAZADOR_SOURCES  # spain_unciv's REQUIRES
RESOURCE = "Deer"
CERVIDS = ("ciervo", "corzo", "gamo")  # hunted, for the density
ATLAS = ("corzo", "ciervo")  # recorded in the atlas, for the tile
CERVID_DENSITY = 2.0  # times Spain's cervids hunted per km²: a convention (DECISIONS E448)


def dense_provinces(caza: dict, km2: dict[str, float], times: float | None = None) -> tuple[list[str], float]:
    """(INE codes of the provinces with `times` (CERVID_DENSITY by default) Spain's cervids hunted per km² or more,
    densest first; Spain's figure)."""
    times = CERVID_DENSITY if times is None else times
    per, spain = harvest_density({c: p["hunted"] for c, p in caza["provinces"].items()}, km2, CERVIDS)
    return sorted((c for c, d in per.items() if d >= times * spain), key=lambda c: (-per[c], c)), spain


def deer_areas(world: dict, grid: unciv.Grid, fine: HexGrid, proj, caza: dict, ieet: dict, km2: dict[str, float]
               ) -> tuple[dict[str, Counter], float]:
    """({province code: Counter of Unciv tile → its fine hexes in an atlas square of roe or red deer}, densest province
    first; Spain's cervids hunted per km²). `world` is world.json (owner, states), `proj` the map's projection."""
    dense, spain = dense_provinces(caza, km2)
    squares = {tuple(ieet["squares"][code]) for sp in ATLAS for code in ieet["species"][sp]["cells"]}
    index = {(s["fips"] if isinstance(s, dict) else s): k for k, s in enumerate(world["states"])}
    wanted = {index[c]: c for c in dense if c in index}
    out = {c: Counter() for c in dense}
    for cell, o in enumerate(world["owner"]):
        if o not in wanted:
            continue
        x, y = fine.center(*fine.col_row(cell))
        t = grid.locate(x, y)
        if t >= 0 and utm_code(*proj.inverse(x, y)) in squares:
            out[wanted[o]][t] += 1
    return out, spain
