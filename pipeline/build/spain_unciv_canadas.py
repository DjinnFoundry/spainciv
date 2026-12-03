"""The royal drove roads in the Unciv mod (DECISIONS E463): the 25 km tiles the itineraries of the Red Nacional de
Vías Pecuarias cross start with a road, and two rules make them pay. spain_unciv.py puts the roads on its tiles and
measures them (`place`) into unciv.json's summary; pipeline/play.py writes the rules from that summary
(EVENT_FEATURES). No build(): it is a helper of spain_unciv, not a builder.

What is data and what is convention:
* Data: where the cañadas run. A tile takes a road when ROAD_MIN_KM or more of the itineraries' geometry lies in it
  (MITECO's Red General de Vías Pecuarias, 2024, with the itineraries of Real Decreto 925/2026; spain_canadas reads
  both, and its dedupe of roads drawn twice applies here too). Only Spanish land, never a Mountain (Unciv builds no
  road there) nor the natural wonder.
* Conventions: a Pasture with a road gives +1 Food, and roads cost no gold to keep up before The Wheel. Before The
  Wheel no civilization can build a road, so in practice the roads that cost nothing are the cañadas.

The bare map (unciv.without_mod) carries no roads: they belong to the mod, as its rules do.
"""

from __future__ import annotations

from collections import Counter

from ..core.hexgrid import components
from ..core.lang import tr
from . import spain_canadas, unciv

ROAD_MIN_KM = 5  # km of itinerary in a 25 km tile (about 540 km²) for it to start with a road
FOOD = "[+1 Food] from [{Pasture} {Road}] tiles [in all cities]"
UPKEEP = "[-100]% maintenance on road & railroads <before discovering [The Wheel]>"

TEXTS = {
    "pedia": tr(
        "Cañadas reales: las casillas por las que pasan los itinerarios de la Red Nacional de Vías Pecuarias empiezan "
        "con camino. Dónde van es dato: el trazado de la capa de vías pecuarias del Ministerio con los itinerarios del "
        "real decreto que los enumera; una casilla lleva camino si tiene {min_km} km o más de cañada. Lo demás es "
        "convención del juego: un pasto con camino da +1 de comida, y los caminos no cuestan oro hasta que descubres "
        "la Rueda, así que hasta entonces las cañadas se mantienen solas.",
        "Royal drove roads: the tiles the itineraries of the Red Nacional de Vías Pecuarias cross start with a road. "
        "Where they run is data: the Ministry's drove roads layer with the itineraries of the royal decree that lists "
        "them; a tile takes a road with {min_km} km or more of cañada in it. The rest is a game convention: a "
        "Pasture with a road gives +1 Food, and roads cost no gold until you discover The Wheel, so until then the "
        "cañadas keep themselves."),
}


def tile_km(grid: unciv.Grid, proj, roads: list[dict]) -> Counter:
    """km of the itineraries' geometry in each Unciv tile, roads drawn twice counted once (spain_canadas)."""
    counted, _ = spain_canadas.counted_steps(proj, [r for r in roads if r["itinerary"]])
    km = Counter()
    for _, x, y, step in counted:
        t = grid.locate(x, y)
        if t >= 0:
            km[t] += step
    return km


def fits(tile: unciv.Tile) -> bool:
    return bool(tile.national) and tile.passable_land


def place(grid: unciv.Grid, tiles: list[unciv.Tile], proj, src: dict) -> dict:
    """Put a road on every Spanish land tile with ROAD_MIN_KM of itinerary; the summary of what was placed."""
    km = tile_km(grid, proj, src["roads"])
    chosen = sorted(t for t, k in km.items() if k >= ROAD_MIN_KM and fits(tiles[t]))
    for t in chosen:
        tiles[t].road = True
    stretches = components(chosen, grid.ring)
    return {"tiles": len(chosen), "min_km": ROAD_MIN_KM, "km": round(sum(km[t] for t in chosen), 1),
            "km_all": round(sum(km.values()), 1), "stretches": len(stretches),
            "longest_stretch": max((len(s) for s in stretches), default=0),
            "texts": {k: v.format(min_km=ROAD_MIN_KM) for k, v in TEXTS.items()}}


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("canadas",)


def events(summary: dict) -> list[dict]:
    return []


def global_uniques(summary: dict) -> list[str]:
    return [FOOD, UPKEEP]


def pedia(summary: dict) -> list[str]:
    return [summary["canadas"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return []
