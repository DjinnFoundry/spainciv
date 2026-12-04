"""Spa waters on the Unciv map (DECISIONS A314): a mod luxury, «Aguas de balneario» / "Spa Waters", where the spas of
the Imserso Thermal Programme are, and the improvement that works it, «Balneario» / "Thermal Spa". unciv.py merges
MOD_RESOURCES into its own; spain_unciv.py places it (`points`, then spain_unciv.place_points) and writes
summary.spas; pipeline/play.py writes the improvement, the icons and the translations (MOD_FEATURES). No build(): a
helper of spain_unciv.

What is data and what is convention:
* Data (balnearios.json, annex III of the Imserso call, BOE): the spas with places in the programme, each at its
  municipality's centre (the lens's `cell`). It is the only open list of spas with a place, and it is not every spa in
  Spain: the Civilopedia says so. Like any point resource, several spas on one tile or next to one already placed make
  one (spain_unciv.place_points).
* Conventions: the resource is a luxury on any land but mountains and snow (TERRAINS), placed last on the tiles every
  other resource left free; the improvement's technology (Construction, for the Roman baths), turns and culture.

Unciv 5.0.1: a luxury only counts once its improvement is built (Tile.providesResources needs the resource's
`improvement`), and "Can only be built to improve a resource" keeps the spa off every other tile.
"""

from __future__ import annotations

import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, pick, tr
from ..core.store import read_web
from .spain_unciv_renovables import NOT_NATURAL, UNIQUE
from .spain_unciv_repoblar import BASE_IMPROVEMENTS
from .spain_unciv_silos import LANGS

SPA_WATERS, SPA = "Spa Waters", "Thermal Spa"
NAMES = (tr("Aguas de balneario", SPA_WATERS), tr("Balneario", SPA))
TERRAINS = ["Plains", "Grassland", "Hill", "Desert", "Tundra", "Forest", "Marsh", "Flood plains"]  # convention
TECH = "Construction"  # convention: the Roman baths
TECH_NAME = tr("Construcción", TECH)  # Unciv's Spanish (Spanish.properties)
CULTURE = 1  # convention
TURNS = 8  # convention: the Pasture's

MOD_RESOURCES = {SPA_WATERS: {"resourceType": "Luxury", "terrainsCanBeFoundOn": TERRAINS, "improvement": SPA,
                              "improvementStats": {"culture": CULTURE}, "uniques": [NOT_NATURAL]}}


def points(doc: dict, fine: HexGrid) -> list[tuple[float, float]]:
    """Each spa's position: the centre of its hex (balnearios.json `cell`, its municipality's centre)."""
    return [fine.center(*fine.col_row(s["cell"])) for s in doc["spas"]]


def summary(doc: dict, placed: int, unplaced: int) -> dict:
    """unciv.json's summary.spas: the BOE, the spas, how many tiles got one (the rest joined a neighbour or found no
    tile) and the improvement's Civilopedia."""
    n = len(doc["spas"])
    return {"boe": doc["boe"], "published": doc["published"], "spas": n, "placed": placed, "unplaced": unplaced,
            "joined": n - placed - unplaced, "tech": TECH, "resource": NAMES[0], "improvement": NAMES[1],
            "pedia": pedia(n)}


def pedia(n: int) -> list[Text]:
    """The improvement's Civilopedia lines, one figure a line (A128)."""
    return [
        tr("Se construye en una casilla con aguas de balneario y da {c} de cultura.",
           "It is built on a tile with spa waters and gives {c} culture.").format(c=str(CULTURE)),
        tr("Hay aguas de balneario donde están los {n} balnearios del programa de termalismo del Imserso, en el centro "
           "de su municipio.",
           "Spa waters are where the {n} spas of the Imserso Thermal Programme are, at their municipality's "
           "centre.").format(n=str(n)),
        tr("La lista solo trae los balnearios del programa, no todos los de España.",
           "The list only has the programme's spas, not every spa in Spain."),
        tr("La tecnología, la de las termas romanas, y la cultura son una convención del juego.",
           "The technology, that of the Roman baths, and the culture are a convention of the game."),
        tr("Fuente: Imserso, programa de termalismo, anexo III de la convocatoria publicada en el BOE.",
           "Source: Imserso, Thermal Programme, annex III of the call published in Spain's official gazette (BOE)."),
    ]


# --- the feature, as pipeline/play.py's MOD_FEATURES reads it ------------------------------------------------------------


def buildings(summary: dict) -> list[dict]:
    return []


def improvements(summary: dict) -> list[dict]:
    return [{"name": SPA, "turnsToBuild": TURNS, "techRequired": TECH, "uniques": [UNIQUE],
             "civilopediaText": [{"text": pick(line, "en")} for line in summary["spas"]["pedia"]]}]


def translations(summary: dict, lang: str) -> list[tuple[str, str]]:
    return [(pick(t, "en"), pick(t, lang)) for t in (*NAMES, *summary["spas"]["pedia"])]


WATER_RGB = (92, 170, 214)


def icons(summary: dict) -> list[tuple[str, str, tuple]]:
    """A pool with three wisps of steam: black for the improvement, blue for the resource."""
    shapes, holes = spa_shapes()
    return [("improvement", SPA, (shapes, holes)), ("resource", SPA_WATERS, (shapes, WATER_RGB))]


def spa_shapes() -> tuple[list, list]:
    """(shapes, holes) in a 100 px square: a basin seen from the side and three wavy wisps of steam above it."""
    basin = [(8, 62), (92, 62), (84, 92), (16, 92)]
    wisps = []
    for x0 in (30, 50, 70):
        left = [(x0 - 3 + 5 * math.sin(y / 7), y) for y in range(54, 8, -4)]
        right = [(x + 6, y) for x, y in reversed(left)]
        wisps.append(left + right)
    rim = [[(20, 70), (80, 70), (78, 74), (22, 74)]]
    return [basin, *wisps], rim


def page_fields(summary: dict, lang: str) -> dict:
    s = summary["spas"]
    return {"spa_n": s["spas"], "spa_placed": s["placed"], "spa_joined": s["joined"], "spa_unplaced": s["unplaced"],
            "spa_boe": s["boe"], "spa_tech": pick(TECH_NAME, lang), "spa_culture": CULTURE,
            "spa_resource": pick(NAMES[0], lang), "spa_improvement": pick(NAMES[1], lang)}


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's spas: the improvement's name is no base one's and every spa is placed, joined or counted as not
    placed. Nothing without an Unciv map."""
    doc = read_web(Path(web_dir), "unciv.json", LANGS, optional=True)
    if doc is None:
        return []
    s = doc["summary"].get("spas")
    if not s:
        return [("FAIL", "unciv.json: no summary.spas")]
    if SPA in BASE_IMPROVEMENTS or s["placed"] + s["joined"] + s["unplaced"] != s["spas"] or s["joined"] < 0:
        return [("FAIL", f"unciv.json spas: {s['placed']} placed, {s['joined']} joined, {s['unplaced']} not placed of "
                         f"{s['spas']}")]
    return [("PASS", f"unciv.json spas: {s['spas']} spas ({s['boe']}) → {s['placed']} tiles, {s['joined']} joined a "
                     f"neighbour, {s['unplaced']} without a tile")]
