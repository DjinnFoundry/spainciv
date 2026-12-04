"""Replanting the forest as a worker's improvement in the Unciv mod, «Repoblar el monte» / "Replant forest" (DECISIONS
E577). In Unciv a felled forest never comes back; with this, a worker can plant it again. spain_unciv.py puts its
figures into unciv.json's summary.replant; pipeline/play.py writes jsons/TileImprovements.json, its icon into the atlas
and its texts into the translations. No build(): a helper of spain_unciv, like spain_unciv_silos; its check() reads
the summary back (pipeline check).

What is data and what is convention:
* Data (miteco_repoblaciones, Anuario de Estadística Forestal, over the years EFFIS also covers, as the lens
  `repoblacion`): the share of the planting split by type that went where there was already forest (segunda
  repoblación; several communities report all of theirs under one type, and the line says so), and the yearly area
  where dead plants were replaced on protective and productive planting (reposición de marras, of that year's planting
  or an earlier one; not a survival rate), each said rounded in its own Civilopedia line (A128). Planted is protective
  plus productive, the lens's and the aftermath's base; the afforestation of farmland and its marras are left out.
* Conventions: the TURNS a worker spends (the Remove Forest it undoes takes 4 with Mining, so replanting is slower
  than felling), the technology (Mining, the one that fells), the tiles (Forest's `occursOn` in Unciv's Gods & Kings
  Terrains.json: plains, grassland, tundra and hills; desert and snow hills refused) and that the tile is forest as
  soon as the work ends. Felling it again gives the city production like any forest: replanting and felling can be
  repeated, 14 worker turns a round, an accepted loop (E577).

Unciv 5.0.1, read in its source (core/src/com/unciv): TileImprovementFunctions.setImprovement runs an improvement's
triggerable uniques on its tile when it is built (triggerImprovementUniques; UniqueTarget.Improvement inherits
Triggerable); UniqueType.OneTimeChangeTerrain, "Turn this tile into a [terrainName] tile", adds a terrain feature when
the tile's last terrain is in its occursOn, and TileNormalizer.normalizeToRuleset then clears an improvement that can
no longer stand there (Forest is "unbuildable"), so the tile is left with Forest and no improvement. A tile that already
has Forest, Jungle or Marsh is refused (CannotBuildOnTile): otherwise a worker would remove the feature first, and on
a forest that would give the felling's production and plant it back in one order.
"""

from __future__ import annotations

from pathlib import Path

from ..core.lang import Text, pick, tr
from ..core.store import read_web
from . import game_copy

NAME = tr("Repoblar el monte", "Replant forest")
TURNS = 10
TECH = "Mining"  # Techs.json: the technology of Remove Forest (4 turns)
FOREST_OCCURS_ON = ("Tundra", "Plains", "Grassland", "Hill")  # Terrains.json, Forest
TERRAINS = ["Plains", "Grassland", "Tundra", "Hill"]
# Removable features (a worker would remove them first), then the hills Forest does not grow on in the base game.
REFUSED = ("Forest", "Jungle", "Marsh", "Desert", "Snow")
CHANGE = "Turn this tile into a [Forest] tile"  # UniqueType.OneTimeChangeTerrain
UNIQUES = [CHANGE, *(f"Cannot be built on [{f}] tiles" for f in REFUSED)]  # UniqueType.CannotBuildOnTile
# Unciv 5.0.1's Gods & Kings improvements (TileImprovements.json): the mod's must not take one of these names.
BASE_IMPROVEMENTS = frozenset({
    "Farm", "Lumber mill", "Mine", "Trading post", "Camp", "Oil well", "Offshore Platform", "Pasture", "Plantation",
    "Quarry", "Fishing Boats", "Fort", "Road", "Railroad", "Remove Forest", "Remove Jungle", "Remove Fallout",
    "Remove Marsh", "Remove Road", "Remove Railroad", "Cancel improvement order", "Repair", "Academy", "Landmark",
    "Manufactory", "Customs house", "Holy site", "Citadel", "Moai", "Terrace farm", "Polder", "Ancient ruins",
    "City ruins", "City center", "Barbarian encampment"})
# Unciv 5.0.1's Gods & Kings technologies of the Ancient era (Techs.json, columns 0-2): TECH is one of them.
ANCIENT_TECHS = frozenset({"Agriculture", "Pottery", "Animal Husbandry", "Archery", "Mining", "Sailing", "Calendar",
                           "Writing", "Trapping", "The Wheel", "Masonry", "Bronze Working"})
LANGS = ("es", "en")  # unciv.json's languages: Spain's only Unciv map


def summary(rep: dict, years: list[int]) -> dict:
    """unciv.json's summary.replant from the miteco_repoblaciones interim (load_interim) over `years` (the lens's:
    those EFFIS also covers): MITECO's sums, the conventions and the Civilopedia lines in each language."""
    y = [rep["years"][str(k)] for k in years]
    second, first = sum(v["second_ha"] for v in y), sum(v["first_ha"] for v in y)
    planted = sum(v["protective_ha"] + v["productive_ha"] for v in y)
    replaced = sum(v["replacement_forest_ha"] for v in y)
    return {"name": NAME, "years": [years[0], years[-1]], "second_ha": round(second), "first_ha": round(first),
            "planted_ha": round(planted), "replacement_ha": round(replaced), "turns": TURNS, "tech": TECH,
            "terrains": TERRAINS, "pedia": pedia(second / (second + first), replaced / len(years))}


def pedia(second_share: float, replaced_a_year: float) -> list[Text]:
    """The Civilopedia lines, one rounded figure each (A128): what it does, where Spain replants, how much is planted
    again each year, what is convention, and the source."""
    return [
        tr("Planta árboles en sabana, pradera, tundra o colinas sin bosque (no de desierto ni de nieve); al acabar, la "
           "casilla vuelve a ser bosque.",
           "Plants trees on plains, grassland, tundra or hills with no forest (not desert or snow hills); when the "
           "work ends, the tile is forest again."),
        Text(es=f"En España, {game_copy.rounded_pct(second_share, 'es')} de lo repoblado con desglose se planta donde "
                "ya había bosque, aunque estuviera sin árboles tras un incendio, una corta o un temporal; varias "
                "comunidades lo declaran todo de un solo tipo.",
             en=f"In Spain, {game_copy.rounded_pct(second_share, 'en')} of the planting split by type goes where there "
                "was forest, even if a fire, a felling or a storm had left it bare; several communities report all of "
                "theirs as one type."),
        Text(es=f"Cada año se reponen además las plantas que no arraigaron, de ese año o de otros, en "
                f"{game_copy.rounded(replaced_a_year, 'es', True)} ha de monte protector o productor.",
             en=f"Each year, plants that did not take, that year or earlier, are also replaced on "
                f"{game_copy.rounded(replaced_a_year, 'en')} ha of protective or productive forest."),
        tr("Los turnos, la tecnología y que el bosque esté al terminar son una convención del juego: en el monte, un "
           "árbol plantado tarda años en ser bosque y no siempre arraiga.",
           "The turns, the technology and the forest being there when the work ends are a game convention: on a real "
           "hillside a planted tree takes years to become forest, and not every one takes."),
        tr("Cifras: Ministerio para la Transición Ecológica, Anuario de Estadística Forestal.",
           "Figures: Spain's Ministry for the Ecological Transition, Anuario de Estadística Forestal."),
    ]


def improvement_json(s: dict) -> dict:
    """The improvement's entry in jsons/TileImprovements.json: its fields and its Civilopedia lines."""
    return {"name": pick(s["name"], "en"), "terrainsCanBeBuiltOn": s["terrains"], "turnsToBuild": s["turns"],
            "techRequired": s["tech"], "uniques": UNIQUES,
            "civilopediaText": [{"text": pick(line, "en")} for line in s["pedia"]]}


def translations(s: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the improvement's name and Civilopedia lines."""
    return [(pick(text, "en"), pick(text, lang)) for text in (s["name"], *s["pedia"])]


def icon_shapes() -> list[list[tuple[float, float]]]:
    """The icon in a 100 px square (y down): a young pine, its trunk and three tiers of branches, on a mound of earth
    (trunk, mound, tiers)."""
    trunk = [(45, 60), (55, 60), (55, 82), (45, 82)]
    mound = [(12, 94), (20, 82), (38, 76), (62, 76), (80, 82), (88, 94)]
    tiers = [[(50, 6), (68, 32), (32, 32)], [(50, 20), (76, 48), (24, 48)], [(50, 34), (84, 66), (16, 66)]]
    return [trunk, mound, *tiers]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's replanting: its name is no base improvement's, its tiles are where Forest grows, its technology is
    a Gods & Kings one, and its shares are within 0..1. Nothing without an Unciv map."""
    s = read_web(Path(web_dir), "unciv.json", LANGS, optional=True)
    if s is None:
        return []
    s = s["summary"].get("replant")
    if not s:
        return [("FAIL", "unciv.json: no summary.replant")]
    en, fails = pick(s["name"], "en"), []
    if en in BASE_IMPROVEMENTS:
        fails.append(f"{en} would replace Unciv's own improvement of that name")
    if not set(s["terrains"]) <= set(FOREST_OCCURS_ON):
        fails.append(f"terrains {s['terrains']} outside Forest's occursOn {FOREST_OCCURS_ON}")
    if s["tech"] not in ANCIENT_TECHS:
        fails.append(f"technology {s['tech']} is not a Gods & Kings one")
    if not 0 < s["replacement_ha"] < s["planted_ha"] or not 0 < s["second_ha"]:  # marras on forest planting only
        fails.append("its figures are not MITECO's sums")
    if fails:
        return [("FAIL", f"unciv.json replant forest: {'; '.join(fails)}")]
    return [("PASS", f"unciv.json replant forest: «{en}», {s['tech']}, {s['turns']} turns on {', '.join(s['terrains'])}; "
                     f"{s['second_ha']} of {s['second_ha'] + s['first_ha']} ha planted on forest land, "
                     f"{s['years'][0]}-{s['years'][1]}")]
