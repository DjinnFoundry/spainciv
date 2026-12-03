"""The State's wheat silos as a building a city can build in the Unciv mod, «Silo del trigo» / "Grain silo" (DECISIONS
A177, E468). spain_unciv.py puts its figures (summary) into unciv.json's summary.grain_silo; pipeline/play.py writes
it into jsons/Buildings.json next to the wonders, its icon into the atlas and its texts into the translations. No
build(): a helper of spain_unciv, like spain_unciv_wonders; its check() reads the summary back (pipeline check).

What is data and what is convention:
* Data (FEGA's page «Silos y parcelas», pipeline/sources/es/silos.py, fega_silos): how many silos and granaries the
  State built and their capacity in tonnes, given rounded in the Civilopedia (game_copy.rounded, A129). The hopper
  wagon trains that joined the silos from 1953 are in Spanish Wikipedia's article on the network, which the line
  links to.
* Conventions: the technology (Railroads, because the trains made the silos a network), the Granary it requires, its
  cost (none given, so Unciv takes its technology column's buildingCost, like the Granary) and its effect, part of the
  food carried over when the city grows (UniqueType.CarryOverFood in Unciv 5.0.1, "[amount]% Food is carried over
  after population increases [cityFilter]"). Pre-placed tile improvements were left out: the units would fall on
  hundreds of the map's land tiles of 25 km, each one barring a farm.

Unciv 5.0.1 (android/assets/jsons/Civ V - Gods & Kings/Buildings.json and Techs.json): a mod building with a base
building's name replaces it (Ruleset.add), so the name is checked against all of them (BASE_BUILDINGS and
spain_unciv_wonders.BASE_WONDERS); its image is BuildingIcons/<name>, drawn black on the construction circle, so only
its shape shows.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import Text, pick, tr
from ..core.store import read_web
from . import game_copy
from .spain_unciv_wonders import BASE_WONDERS, box

NAME = tr("Silo del trigo", "Grain silo")
# Unciv 5.0.1's base buildings that are not World Wonders (Civ V - Gods & Kings/Buildings.json): no mod building may
# take one of these names, nor a wonder's.
BASE_BUILDINGS = frozenset({
    "Palace", "Monument", "Stele", "Granary", "Shrine", "Pyramid", "Stone Works", "Library", "Paper Maker", "Circus",
    "Water Mill", "Floating Gardens", "Walls", "Walls of Babylon", "Barracks", "Krepost", "Lighthouse", "Stable",
    "Circus Maximus", "Courthouse", "Colosseum", "Temple", "Burial Tomb", "Mud Pyramid Mosque", "National College",
    "Amphitheater", "National Epic", "Market", "Bazaar", "Mint", "Aqueduct", "Heroic Epic", "Garden", "Grand Temple",
    "National Treasury", "Workshop", "Longhouse", "Forge", "Harbor", "University", "Wat", "Oxford University",
    "Castle", "Mughal Fort", "Ironworks", "Armory", "Observatory", "Opera House", "Ceilidh Hall", "Bank",
    "Satrap's Court", "Constabulary", "Hanse", "Theatre", "Seaport", "Hermitage", "Windmill", "Coffee House",
    "Arsenal", "Museum", "Public School", "Factory", "Military Academy", "Hospital", "Stock Exchange", "Hydro Plant",
    "Police Station", "Stadium", "Broadcast Tower", "National Intelligence Agency", "Military Base", "Research Lab",
    "Medical Lab", "Manhattan Project", "Solar Plant", "Recycling Center", "Nuclear Plant", "Apollo Program",
    "Bomb Shelter", "Spaceship Factory", "Utopia Project", "Cathedral", "Monastery", "Mosque", "Pagoda"})
TECH = "Railroads"  # Techs.json column 11, buildingCost 500
COST_STANDARD = 500  # the column's buildingCost: the building has no "cost" of its own, as the Granary has none
CARRY_OVER_PCT = 15
CARRY_OVER = "[{pct}]% Food is carried over after population increases [in this city]"  # UniqueType.CarryOverFood
FIELDS = {"maintenance": 1, "hurryCostModifier": 25, "requiredBuilding": "Granary", "requiredTech": TECH,
          "uniques": [CARRY_OVER.format(pct=CARRY_OVER_PCT)]}  # the Granary's maintenance and hurry cost
ARTICLE = "https://es.wikipedia.org/wiki/Red_Nacional_de_Silos_y_Graneros"
SOURCE_PAGE = "https://www.fega.gob.es/es/el-fega/silos-parcelas"
LANGS = ("es", "en")  # unciv.json's languages: Spain's only Unciv map


def summary(fega: dict) -> dict:
    """unciv.json's summary.grain_silo from the fega_silos interim (load_interim): FEGA's figures, the conventions
    and the Civilopedia lines in each language."""
    p = fega["page"]
    units = p["silos"] + p["graneros"]
    return {"name": NAME, "silos": p["silos"], "graneros": p["graneros"], "tonnes": p["tonnes"], "from": p["from"],
            "to": p["to"], "updated": p["updated"], "tech": TECH, "cost_standard": COST_STANDARD,
            "carry_over_pct": CARRY_OVER_PCT, "pedia": pedia(units, p["tonnes"], p["updated"])}


def pedia(units: int, tonnes: int, updated: str) -> list[Text]:
    """The Civilopedia lines, one rounded figure each (A129): the network, its capacity, why it needs Railroads, what
    is convention, and the source."""
    r = lambda x, lang, feminine=False: game_copy.rounded(x, lang, feminine)
    return [
        Text(es=f"El Estado levantó {r(units, 'es')} silos y graneros para guardar el trigo.",
             en=f"The State built {r(units, 'en')} silos and granaries to store its wheat."),
        Text(es=game_copy.de_millions(f"Entre todos cabían {r(tonnes, 'es', True)} toneladas."),
             en=f"Together they held {r(tonnes, 'en')} tonnes."),
        tr("Los trenes de vagones tolva unían unos silos con otros desde 1953: por eso este pide Vías Férreas.",
           "Hopper wagon trains linked one silo to another from 1953: that is why this one needs Railroads."),
        tr("Tecnología, coste y efecto son una convención del juego: como la red con el trigo, la ciudad guarda parte "
           "de la comida cuando crece.",
           "Technology, cost and effect are a game convention: as the network did with wheat, the city keeps part of "
           "its food when it grows."),
        tr(f"Cifras: FEGA, “Silos y parcelas”, {updated}.", f"Figures: FEGA, “Silos y parcelas”, {updated}."),
    ]


def building_json(s: dict) -> dict:
    """The building's entry in jsons/Buildings.json: its fields and its Civilopedia lines, the third linking to the
    network's article and the last to FEGA's page."""
    links = {2: ARTICLE, len(s["pedia"]) - 1: SOURCE_PAGE}
    return {"name": pick(s["name"], "en"), **FIELDS,
            "civilopediaText": [{"text": pick(line, "en"), **({"link": links[k]} if k in links else {})}
                                for k, line in enumerate(s["pedia"])]}


def translations(s: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the building's name and Civilopedia lines."""
    return [(pick(text, "en"), pick(text, lang)) for text in (s["name"], *s["pedia"])]


def icon_shapes() -> tuple[list, list]:
    """The icon in a 100 px square (y down), as (shapes, holes): two round storage cells beside a taller elevator
    tower with a pitched roof, its windows and door open."""
    cell = lambda x0, x1, top: [(x0, 94), (x0, top + 6), (x0 + 3, top + 1), ((x0 + x1) / 2, top - 2), (x1 - 3, top + 1),
                                (x1, top + 6), (x1, 94)]
    shapes = [cell(6, 30, 40), cell(32, 56, 34), box(58, 22, 94, 94), [(56, 24), (76, 6), (96, 24)]]
    holes = [*(box(70, y, 82, y + 7) for y in (32, 48, 64)), box(71, 80, 81, 94)]
    return shapes, holes


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's grain silo: its name is no base building's, the building it requires is a base one, and its
    figures are FEGA's as the silos lens shows them (silos.json). Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    s = read_web(Path(web_dir), "unciv.json", LANGS)["summary"].get("grain_silo")
    if not s:
        return [("FAIL", "unciv.json: no summary.grain_silo")]
    en, fails = pick(s["name"], "en"), []
    if en in BASE_BUILDINGS | BASE_WONDERS:
        fails.append(f"{en} would replace Unciv's own building of that name")
    if FIELDS["requiredBuilding"] not in BASE_BUILDINGS:
        fails.append(f"requires {FIELDS['requiredBuilding']}, not a base building")
    silos = Path(web_dir) / "silos.json"
    if silos.exists():
        f = json.loads(silos.read_text())["fega"]
        if (s["silos"], s["graneros"], s["tonnes"]) != (f["silos"], f["graneros"], f["tonnes"]):
            fails.append("its figures are not silos.json's")
    if fails:
        return [("FAIL", f"unciv.json grain silo: {'; '.join(fails)}")]
    return [("PASS", f"unciv.json grain silo: «{en}», {s['tech']}, {s['carry_over_pct']}% food carried over, "
                     f"{s['silos'] + s['graneros']} units and {s['tonnes']} t from FEGA")]
