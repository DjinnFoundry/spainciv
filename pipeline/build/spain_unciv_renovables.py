"""Wind and sun on the Unciv map (DECISIONS A314): two mod resources, «Recurso eólico» / "Wind Resource" and «Recurso
solar» / "Solar Resource", on the windiest and sunniest tiles, and the improvements that work them, «Parque eólico» /
"Wind Farm" and «Huerto solar» / "Solar Farm". unciv.py merges MOD_RESOURCES into its own; spain_unciv.py places them
(place) and writes summary.renewables; pipeline/play.py writes the improvements, the icons and the translations
(MOD_FEATURES). No build(): a helper of spain_unciv.

What is data and what is convention:
* Data: each Unciv tile's mean of its land hexes in the lenses wind_speed (Global Wind Atlas 4.0, mean wind at 100 m,
  CC BY 4.0) and solar_ghi (PVGIS 5.3 SARAH-3, global horizontal irradiation, CC BY 4.0); Spain's mean is the mean of
  every land hex with a value, as the lenses compute theirs. MITECO's environmental zoning for renewables (parque.json:
  points every 500 m in each sensitivity class, per hex and technology) gives each tile its share in the «máxima»
  class, which MITECO does not recommend; MITECO calls the zoning guidance only, and the Civilopedia says so.
* Conventions: a tile gets the resource when its mean reaches TIMES × Spain's mean and less than MAX_ZONED of its
  zoned points are in «máxima»; the resource only stands on Unciv's open land terrains (TERRAINS) and is placed last,
  on the tiles every other resource left free, the windiest or sunniest first (one resource a tile: wind before sun).
  The technologies (Electricity for wind; Ecology, the one of Unciv's own Solar Plant, for the sun), the turns and the
  production the farm gives are conventions.

Unciv 5.0.1 (TileResource.kt): `revealedBy` hides the resource until the technology, and `improvement` with
`improvementStats` gives the farm's yield on it; "Can only be built to improve a resource" (UniqueType
.CanOnlyImproveResource) keeps the farms off every other tile. Their names have two words: Unciv's Spanish file has
a line for "Sun", and a one-word key of the mod would replace the game's translation of that word.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.hexgrid import HexGrid, land_cells
from ..core.lang import Text, num, pick, tr
from ..core.store import read_web
from .spain_unciv_repoblar import BASE_IMPROVEMENTS
from .spain_unciv_silos import LANGS

if TYPE_CHECKING:  # unciv.py imports MOD_RESOURCES from here
    from .unciv import Grid

WIND, SUN = "Wind Resource", "Solar Resource"
WIND_FARM, SOLAR_FARM = "Wind Farm", "Solar Farm"
TERRAINS = ["Plains", "Grassland", "Hill", "Desert", "Tundra"]  # convention: open land
PRODUCTION = 2  # convention: the farm's production on its resource
TURNS = 8  # convention: a worker's turns, the Pasture's
MAX_ZONED = 0.5  # convention: a tile with this share or more of its zoned points in «máxima» gets no resource
MAXIMA = 0  # parque.json's classes, «máxima» first
UNIQUE = "Can only be built to improve a resource"
NOT_NATURAL = "Doesn't generate naturally"


@dataclass(frozen=True)
class Kind:
    key: str  # unciv.json's summary.renewables key
    resource: str
    improvement: str
    lens: str
    zoning: str  # parque.json's technology
    times: float  # convention: the cut-off against Spain's mean
    tech: str
    decimals: int  # as the lens shows its values
    names: tuple[Text, Text]  # the resource's and the improvement's
    tech_name: Text  # Unciv's Spanish of the technology (Spanish.properties)


KINDS = (Kind("wind", WIND, WIND_FARM, "wind_speed", "eolica", 1.25, "Electricity", 1,
              (tr("Recurso eólico", WIND), tr("Parque eólico", WIND_FARM)), tr("Electricidad", "Electricity")),
         Kind("sun", SUN, SOLAR_FARM, "solar_ghi", "solar", 1.10, "Ecology", 0,
              (tr("Recurso solar", SUN), tr("Huerto solar", SOLAR_FARM)), tr("Ecología", "Ecology")))

MOD_RESOURCES = {k.resource: {"resourceType": "Bonus", "terrainsCanBeFoundOn": TERRAINS, "revealedBy": k.tech,
                              "improvement": k.improvement, "improvementStats": {"production": PRODUCTION},
                              "uniques": [NOT_NATURAL]} for k in KINDS}


def tile_means(values: list, fine: HexGrid, grid: Grid) -> dict[int, float]:
    """Unciv tile → the mean of the values of its fine hexes that have one (the lenses give none to the sea)."""
    sums, counts = defaultdict(float), defaultdict(int)
    for cell, v in enumerate(values):
        if v is None:
            continue
        t = grid.locate(*fine.center(*fine.col_row(cell)))
        if t >= 0:
            sums[t] += v
            counts[t] += 1
    return {t: sums[t] / counts[t] for t in sums}


def tile_zoned(parque: dict, owner: list[int], tech: str, fine: HexGrid, grid: Grid) -> dict[int, float]:
    """Unciv tile → the share of its zoned points in «máxima» for `tech` (parque.json, a row per land hex of `owner`)."""
    n = len(parque["classes"])
    counts = parque["counts"][tech]
    maxima, total = defaultdict(int), defaultdict(int)
    for k, cell in enumerate(land_cells(owner)):
        t = grid.locate(*fine.center(*fine.col_row(cell)))
        if t >= 0:
            row = counts[n * k:n * (k + 1)]
            maxima[t] += row[MAXIMA]
            total[t] += sum(row)
    return {t: maxima[t] / total[t] for t in total if total[t]}


def place(lenses: dict, parque: dict, owner: list[int], fine: HexGrid, grid: Grid, tiles) -> dict:
    """Put the wind and the sun on the tiles that reach their cut-off and are not mostly «máxima», on the tiles still
    free, the highest first; summary.renewables (without its texts) with what was placed and what was not."""
    from .unciv import place_first  # unciv.py imports MOD_RESOURCES from here
    by_id = {lens["id"]: lens for lens in lenses["lenses"]}
    out = {}
    for k in KINDS:
        values = by_id[k.lens]["values"]
        land = [v for v in values if v is not None]
        spain = sum(land) / len(land)
        cutoff = k.times * spain
        means, zoned = tile_means(values, fine, grid), tile_zoned(parque, owner, k.zoning, fine, grid)
        above = sorted((t for t, m in means.items() if m >= cutoff and tiles[t].is_land), key=lambda t: (-means[t], t))
        dropped = [t for t in above if zoned.get(t, 0.0) >= MAX_ZONED]
        placed = [t for t in above if t not in dropped and place_first(k.resource, tiles, [t]) >= 0]
        out[k.key] = {"times": k.times, "spain_mean": round(spain, k.decimals + 1), "cutoff": round(cutoff, k.decimals + 1),
                      "above": len(above), "dropped_by_zoning": len(dropped), "tiles": len(placed),
                      "max_zoned": MAX_ZONED, "tech": k.tech, "zoning_spain_pct": parque["spain"][k.zoning][MAXIMA]}
    return out


def summary(placed: dict) -> dict:
    """unciv.json's summary.renewables: `placed` (place) with each kind's names and Civilopedia lines."""
    return {k.key: placed[k.key] | {"resource": k.names[0], "improvement": k.names[1], "pedia": pedia(k, placed[k.key])}
            for k in KINDS}


def pedia(k: Kind, s: dict) -> list[Text]:
    """The improvement's Civilopedia lines: the rule with one figure a line (A128), the zoning, the convention and the
    sources."""
    cut_es, cut_en = num(s["cutoff"], k.decimals, "es"), num(s["cutoff"], k.decimals, "en")
    where = (Text(es=f"Hay recurso eólico en las casillas cuyo viento medio a la altura de un aerogenerador llega a "
                     f"{cut_es} m/s.",
                  en=f"The wind resource is on the tiles whose mean wind at a turbine's height reaches {cut_en} m/s.")
             if k.key == "wind" else
             Text(es=f"Hay recurso solar en las casillas cuya irradiación solar llega a {cut_es} kWh/m² al año.",
                  en=f"The solar resource is on the tiles whose solar irradiation reaches {cut_en} kWh/m² a year."))
    return [
        tr("Se construye en una casilla con {r} y da {p} de producción.",
           "It is built on a tile with the {r} and gives {p} production.").format(
            r=tr(pick(k.names[0], "es").lower(), pick(k.names[0], "en").lower()), p=str(PRODUCTION)),
        where,
        Text(es=f"Es {num(k.times, 2, 'es')} veces la media de España.",
             en=f"That is {num(k.times, 2, 'en')} times Spain's mean."),
        tr("Se deja sin él una casilla con la mitad o más de su tierra en la clase de sensibilidad ambiental máxima de "
           "la zonificación del Ministerio para la Transición Ecológica, que el Ministerio da como orientativa.",
           "A tile with half or more of its land in the highest class of environmental sensitivity of the Ministry for "
           "the Ecological Transition's zoning goes without it; the Ministry gives the zoning as guidance only."),
        tr("El corte, la regla de la zonificación, la tecnología y la producción son una convención del juego.",
           "The cut-off, the zoning rule, the technology and the production are a convention of the game."),
        (tr("Fuente: Global Wind Atlas 4.0 (Universidad Técnica de Dinamarca y Banco Mundial); Ministerio para la "
            "Transición Ecológica, zonificación ambiental para energías renovables.",
            "Source: Global Wind Atlas 4.0 (Technical University of Denmark and World Bank); Ministry for the "
            "Ecological Transition, environmental zoning for renewable energy.") if k.key == "wind" else
         tr("Fuente: PVGIS 5.3 (Centro Común de Investigación de la Comisión Europea); Ministerio para la Transición "
            "Ecológica, zonificación ambiental para energías renovables.",
            "Source: PVGIS 5.3 (European Commission Joint Research Centre); Ministry for the Ecological Transition, "
            "environmental zoning for renewable energy.")),
    ]


# --- the feature, as pipeline/play.py's MOD_FEATURES reads it ------------------------------------------------------------


def improvements(summary: dict) -> list[dict]:
    """jsons/TileImprovements.json's farms."""
    s = summary["renewables"]
    return [{"name": k.improvement, "turnsToBuild": TURNS, "techRequired": k.tech, "uniques": [UNIQUE],
             "civilopediaText": [{"text": pick(line, "en")} for line in s[k.key]["pedia"]]} for k in KINDS]


def translations(summary: dict, lang: str) -> list[tuple[str, str]]:
    s = summary["renewables"]
    return [(pick(t, "en"), pick(t, lang)) for k in KINDS for t in (*k.names, *s[k.key]["pedia"])]


def icons(summary: dict) -> list[tuple[str, str, tuple]]:
    """("improvement" | "resource", name, shapes): a wind turbine and a solar panel, black as Unciv's improvements; the
    resources in colour (play.resource_icon)."""
    return [("improvement", WIND_FARM, (turbine_shapes(), [])), ("improvement", SOLAR_FARM, panel_shapes()),
            ("resource", WIND, (turbine_shapes(), WIND_RGB)), ("resource", SUN, (sun_shapes(), SUN_RGB))]


WIND_RGB = (214, 226, 232)  # a turbine's pale grey
SUN_RGB = (236, 178, 38)


def turbine_shapes() -> list[list[tuple[float, float]]]:
    """A three-bladed wind turbine on its tower, in a 100 px square (y down)."""
    hub = (50, 34)
    tower = [(47, 36), (53, 36), (56, 96), (44, 96)]
    blades = [[(hub[0] - 3, hub[1]), (hub[0], 4), (hub[0] + 4, hub[1])],  # up
              [(hub[0], hub[1] - 3), (hub[0] + 30, hub[1] + 20), (hub[0] - 1, hub[1] + 4)],  # down right
              [(hub[0], hub[1] - 3), (hub[0] - 30, hub[1] + 20), (hub[0] + 1, hub[1] + 4)]]  # down left
    return [tower, *blades, [(44, 28), (56, 28), (56, 40), (44, 40)]]


def panel_shapes() -> tuple[list, list]:
    """A tilted solar panel on a post, its cells open (shapes, holes)."""
    panel = [(8, 62), (30, 18), (92, 18), (70, 62)]
    post = [(46, 62), (54, 62), (54, 92), (46, 92)]
    base = [(30, 90), (70, 90), (70, 96), (30, 96)]
    holes = []
    for row in range(2):
        for col in range(3):
            y0, y1 = 24 + 18 * row, 38 + 18 * row
            x = lambda y, c: 30 + (18 - y) * 0.5 + c * 20 + 4  # the panel leans: x shifts with y
            holes.append([(x(y0, col), y0), (x(y0, col) + 14, y0), (x(y1, col) + 14, y1), (x(y1, col), y1)])
    return [panel, post, base], holes


def sun_shapes() -> list[list[tuple[float, float]]]:
    """A sun: a disc and eight rays, in a 100 px square."""
    disc = [(50 + 24 * math.cos(2 * math.pi * k / 32), 50 + 24 * math.sin(2 * math.pi * k / 32)) for k in range(32)]
    rays = []
    for k in range(8):
        a = 2 * math.pi * k / 8
        c, s = math.cos(a), math.sin(a)
        rays.append([(50 + 30 * c - 5 * s, 50 + 30 * s + 5 * c), (50 + 46 * c, 50 + 46 * s),
                     (50 + 30 * c + 5 * s, 50 + 30 * s - 5 * c)])
    return [disc, *rays]


def page_fields(summary: dict, lang: str) -> dict:
    """The wind and the sun for the page and the README in `lang`."""
    s, out = summary["renewables"], {}
    for k in KINDS:
        r = s[k.key]
        out |= {f"{k.key}_times": num(k.times, 2, lang), f"{k.key}_spain": num(r["spain_mean"], k.decimals, lang),
                f"{k.key}_cutoff": num(r["cutoff"], k.decimals, lang), f"{k.key}_above": r["above"],
                f"{k.key}_dropped": r["dropped_by_zoning"], f"{k.key}_tiles": r["tiles"],
                f"{k.key}_zoning_pct": num(r["zoning_spain_pct"], 0, lang),
                f"{k.key}_tech": pick(k.tech_name, lang), f"{k.key}_resource": pick(k.names[0], lang),
                f"{k.key}_farm": pick(k.names[1], lang)}
    return out | {"renew_production": PRODUCTION, "renew_turns": TURNS, "renew_zoned": round(100 * MAX_ZONED)}


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's renewables: the farms' names are no base improvement's, the cut-off is the convention times Spain's
    mean, and no more tiles are placed than reach it. Nothing without an Unciv map."""
    doc = read_web(Path(web_dir), "unciv.json", LANGS, optional=True)
    if doc is None:
        return []
    s = doc["summary"].get("renewables")
    if not s:
        return [("FAIL", "unciv.json: no summary.renewables")]
    fails, parts = [], []
    for k in KINDS:
        r = s[k.key]
        if k.improvement in BASE_IMPROVEMENTS:
            fails.append(f"{k.improvement} would replace Unciv's own improvement")
        if abs(r["cutoff"] - k.times * r["spain_mean"]) > 10 ** -k.decimals:
            fails.append(f"{k.key}: cut-off {r['cutoff']} is not {k.times} × {r['spain_mean']}")
        if not r["tiles"] <= r["above"] - r["dropped_by_zoning"] or not r["tiles"]:
            fails.append(f"{k.key}: {r['tiles']} tiles of {r['above']} above the cut-off, {r['dropped_by_zoning']} dropped")
        parts.append(f"{k.key} ≥ {r['cutoff']} on {r['tiles']} tiles ({r['dropped_by_zoning']} dropped by zoning)")
    if fails:
        return [("FAIL", f"unciv.json renewables: {'; '.join(fails)}")]
    return [("PASS", f"unciv.json renewables: {'; '.join(parts)}")]
