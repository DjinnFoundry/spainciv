"""The main Roman roads in the Unciv mod (DECISIONS E673): the 25 km tiles a main road of the Itiner-e atlas crosses
start with a road, and from the Classical era each city connected to the capital earns one more gold. spain_unciv.py
puts the roads on its tiles after the drove roads' (`place`) and keeps the summary in unciv.json; pipeline/play.py
writes the rule from it (EVENT_FEATURES). No build(): it is a helper of spain_unciv, not a builder.

What is data and what is convention:
* Data: where the main roads run. A tile takes a road when spain_unciv_canadas.ROAD_MIN_KM or more of main road lies
  in it (Pau de Soto's «Roman roads from Hispania», Itiner-e, CC BY 4.0, measured and deduplicated as spain_calzadas
  does). Only the tiles the drove roads would take (spain_unciv_canadas.fits): Spanish passable land, never a Mountain
  nor the natural wonder. The secondary roads stay on the web map: with them roads would cover about four fifths of
  Spain's land.
* Convention: from the Classical era, a city connected to the capital (Unciv's "Trade Route", by road or harbour)
  earns +1 Gold. It applies to every connection, the drove roads' and the harbours' included, and the Civilopedia says
  so. Road upkeep follows the drove roads' rule (free before The Wheel, half after it). The balance has not been tuned
  by autoplay.

The bare map (unciv.without_mod) carries no roads: they belong to the mod, as its rules do.
"""

from __future__ import annotations

from collections import Counter

from ..core.hexgrid import HexGrid, components
from ..core.lang import tr
from . import spain_calzadas, spain_unciv_canadas, unciv

ROAD_MIN_KM = spain_unciv_canadas.ROAD_MIN_KM  # km of main road in a 25 km tile for it to start with a road
GOLD = "[+1 Gold] from each Trade Route <starting from the [Classical era]>"

TEXTS = {
    "pedia": tr(
        "Calzadas romanas: las casillas con {min_km} km o más de una calzada principal de Hispania empiezan con "
        "camino. Dónde van es dato: el atlas “Itiner-e” (Pau de Soto, UAB), CC BY 4.0, con sus líneas pasadas a las "
        "casillas. Lo demás es convención del juego: desde la Edad Clásica, cada ciudad unida a la capital cobra 1 de "
        "oro más por la conexión. Vale para cualquier conexión, también las cañadas y los puertos.",
        "Roman roads: the tiles with {min_km} km or more of a main road of Hispania start with a road. Where they run "
        "is data: the “Itiner-e” atlas (Pau de Soto, UAB), CC BY 4.0, its lines moved onto the tiles. The rest is a "
        "game convention: from the Classical era, each city connected to the capital earns 1 more Gold for the "
        "connection. It applies to any connection, the drove roads and the harbours too."),
}


def tile_km(grid: unciv.Grid, world: dict, proj, roads: list[dict]) -> Counter:
    """km of main road in each Unciv tile, measured on the map's hexes as spain_calzadas measures it (Spanish land
    only, roads drawn twice counted once)."""
    main = [r for r in roads if r["type"] == "main"]
    m = spain_calzadas.measure(HexGrid(**world["grid"]), proj, world["owner"], main)
    km = Counter()
    for _, x, y, step in m["steps"]:
        t = grid.locate(x, y)
        if t >= 0:
            km[t] += step
    return km


def place(grid: unciv.Grid, tiles: list[unciv.Tile], world: dict, proj, src: dict) -> dict:
    """Put a road on every tile that fits with ROAD_MIN_KM of main road (after the drove roads, whose tiles count as
    `shared`); the summary of what was placed."""
    km = tile_km(grid, world, proj, src["roads"])
    chosen = sorted(t for t, k in km.items() if k >= ROAD_MIN_KM and spain_unciv_canadas.fits(tiles[t]))
    shared = sum(1 for t in chosen if tiles[t].road)
    for t in chosen:
        tiles[t].road = True
    stretches = components(chosen, grid.ring)
    land = sum(1 for t in tiles if t.national and t.is_land)
    return {"tiles": len(chosen), "new_tiles": len(chosen) - shared, "shared": shared, "min_km": ROAD_MIN_KM,
            "land_pct": round(100 * len(chosen) / land),
            "roads_pct": round(100 * sum(1 for t in tiles if t.road and t.national and t.is_land) / land),
            "km": round(sum(km[t] for t in chosen), 1),
            "stretches": len(stretches), "longest_stretch": max((len(s) for s in stretches), default=0),
            "texts": {k: v.format(min_km=ROAD_MIN_KM) for k, v in TEXTS.items()}}


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("calzadas",)


def events(summary: dict) -> list[dict]:
    return []


def global_uniques(summary: dict) -> list[str]:
    return [GOLD]


def pedia(summary: dict) -> list[str]:
    return [summary["calzadas"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return []
