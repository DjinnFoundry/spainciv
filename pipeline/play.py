"""The Unciv downloads and the "Jugar en Unciv" page of a country whose build made an Unciv map (unciv.json, written by
pipeline/build/spain_unciv.py), as pipeline/site.py serves and packages them:

* unciv/<Mod>.zip: the mod, one folder with jsons/ModOptions.json, jsons/TileResources.json (its own resources and
  the hidden stockpiles of its event chains), jsons/Nations.json (the autonomous communities and cities),
  jsons/Events.json and jsons/GlobalUniques.json (the events of EVENT_FEATURES: the fire season and its aftermath,
  pipeline/build/spain_unciv_fire.py, the fiestas ladder, pipeline/build/spain_unciv_fiestas.py, the drought,
  pipeline/build/spain_unciv_drought.py, the rules of the royal drove roads, pipeline/build/spain_unciv_canadas.py,
  the blackout, pipeline/build/spain_unciv_cortes.py, the strike, pipeline/build/spain_unciv_huelgas.py, the
  earthquake, pipeline/build/spain_unciv_sismo.py, the storm on the coast, pipeline/build/spain_unciv_temporal.py,
  and the main Roman roads, pipeline/build/spain_unciv_calzadas.py),
  jsons/Buildings.json (the buildable Spanish wonders, pipeline/build/spain_unciv_wonders.py, the grain silo,
  pipeline/build/spain_unciv_silos.py, the olive mill, pipeline/build/spain_unciv_almazara.py, and the nursery school,
  pipeline/build/spain_unciv_escuela_infantil.py, and the buildings of MOD_FEATURES),
  jsons/TileImprovements.json (the coastal watchtower of the raids on the coast, pipeline/build/spain_unciv_raids.py,
  which also adds an event and tags the Mediterranean nations, and the improvements of MOD_FEATURES),
  jsons/UnitNameGroups.json (the great people's names by community, pipeline/build/spain_unciv_personajes.py),
  jsons/Policies.json (the policy branch «Gaceta de Madrid», pipeline/build/spain_unciv_leyes.py),
  jsons/translations/Spanish.properties (the Spanish of all of them),
  maps/<map name>, Images/ (each mod resource's icon, each nation's flag in NationPortraits/, each major nation's
  city-banner icon in NationIcons/, each new building's in BuildingIcons/, each new improvement's in
  ImprovementIcons/, each law's in PolicyIcons/ and its branch's in PolicyBranchIcons/) and the atlas of those images (game.atlas,
  game.png, Atlases.json), preview.png,
  README.md and LICENSE; Unciv's "Download mod from URL" takes it as is, and its contents are what the mod's GitHub
  repository holds;
* unciv/<map file>: the bare map for the base ruleset alone (without the mod's resources), for the `maps` folder of a
  desktop Unciv;
* unciv/preview.png and the game screenshots (docs/images: a game, the fire season's popup and a wonder's Civilopedia
  page), for the page;
* jugar.html (Spanish) and play.html (English): how to play it, on desktop and Android, and what on the map is real
  data and what is game convention; each links to the other.

The texts live in pipeline/templates/: the page (jugar.<lang>.html), the mod's bilingual README (unciv-readme.md), the
resources' names and sources in each language (unciv-resources.json) and the nations' texts (unciv-nations.json), as
string.Template files whose $fields come from unciv.json's summary (its texts in each language, core/lang.py). Only
Spain has an Unciv map.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from html import escape, unescape
from string import Template
from typing import Callable

from .build import spain_unciv, unciv, game_copy, unciv_events
from .build import spain_unciv_canadas as canadas
from .build import spain_unciv_calzadas as calzadas
from .build import spain_unciv_drought as drought
from .build import spain_unciv_cortes as cortes
from .build import spain_unciv_fiestas as fiestas
from .build import spain_unciv_fire as fire
from .build import spain_unciv_silos as silos
from .build import spain_unciv_wonders as wonders
from .build import spain_unciv_almazara as almazara
from .build import spain_unciv_raids as raids
from .build import spain_unciv_escuela_infantil as nursery
from .build import spain_unciv_repoblar as repoblar
from .build import spain_unciv_huelgas as huelgas
from .build import spain_unciv_sismo as sismo
from .build import spain_unciv_temporal as temporal
from .build import spain_unciv_renovables as renovables
from .build import spain_unciv_balnearios as balnearios
from .build import spain_unciv_personajes as personajes
from .build import spain_unciv_leyes as leyes
from .core.archive import zip_bytes
from .core.paths import ROOT
from .core.store import read_web
from .core.lang import and_list, num, pct, pick, tr
from .core.png import encode
from .core.raster import Canvas, circle
from .emblem import icon_links
from .countries import Country
from .build.texts_es import date_text, month_year
from .sources.es.provinces import COMMUNITY_NAMES, fold_name

TEMPLATES = ROOT / "pipeline" / "templates"
PAGES = {"es": "jugar.html", "en": "play.html"}  # the page in each language
MOD_ZIP = "unciv/Spainciv-Unciv.zip"
MAP_FILE = "unciv/espana"  # saved as the map's own name (the link's `download`), which Unciv shows in its map list
PREVIEW = "unciv/preview.png"
SCREENSHOT = ("unciv/partida.jpg", ROOT / "docs" / "images" / "es-unciv-partida.jpg")
FIRE_SHOT = {lang: (f"unciv/incendio.{lang}.jpg", ROOT / "docs" / "images" / f"{lang}-unciv-incendio.jpg")
             for lang in PAGES}  # the fire season's popup in Unciv in each language
FIESTA_SHOT = {lang: (f"unciv/fiesta.{lang}.jpg", ROOT / "docs" / "images" / f"{lang}-unciv-fiesta.jpg")
               for lang in PAGES}  # the fiesta ruling's popup in Unciv in each language
WONDER_SHOT = {lang: (f"unciv/maravilla.{lang}.jpg", ROOT / "docs" / "images" / f"{lang}-unciv-maravilla.jpg")
               for lang in PAGES}  # a buildable wonder's Civilopedia page in Unciv in each language
AUTHOR = "DjinnFoundry"
ICON = "ResourceIcons/{name}"  # a resource's region in the atlas, and its image in Images/ (.png)
PORTRAIT, NATION_ICON = "NationPortraits/{name}", "NationIcons/{name}"  # a nation's emblem and its city-banner icon
BUILDING_ICON = "BuildingIcons/{name}"  # a buildable wonder's icon, and the silo's
IMPROVEMENT_ICON = "ImprovementIcons/{name}"  # a tile improvement's icon: the coastal watchtower's and the replanting's
POLICY_ICON = "PolicyIcons/{name}"  # a law's icon (spain_unciv_leyes)
POLICY_BRANCH_ICON = "PolicyBranchIcons/{name}"  # the policy branch's icon, in the picker and the Civilopedia
ATLAS = "game"  # the atlas Atlases.json lists: game.atlas and its page game.png
ATLAS_COLUMNS = 10  # images per row of the atlas page
TEXT_LANG = "en"  # the language of the mod's own texts: Unciv's, whose translations are keyed by the English
UNCIV_LANGUAGES = {"es": "Spanish"}  # the other languages of the country → Unciv's name for its translation file
# The modules that add events to the mod (pipeline/build/unciv_events.py says what each offers); a new feature with
# events joins this tuple.
EVENT_FEATURES = (fire, fiestas, drought, cortes, canadas, raids, huelgas, sismo, temporal)
EVENT_FEATURES += (calzadas,)  # the main Roman roads' gold per connection
# The modules that add buildings, improvements, resources or json files of their own to the mod: each offers any of
# buildings(summary), improvements(summary), translations(summary, lang), icons(summary) (kind, English name, shapes)
# and json_files(summary) ((path in the mod, value) pairs), read through features(); a new one joins this tuple.
MOD_FEATURES = (sismo, renovables, balnearios, personajes)
# The modules whose numbers the page and the README show: page_fields(summary, lang), its tables under keys ending in
# TABLE (rows of cells, the first column text).
PAGE_FEATURES = (huelgas, sismo, temporal, renovables, balnearios, personajes)
TABLE = "_rows"

LICENSE = """The map in maps/, the nations in jsons/ and the images in Images/ are published under the Creative Commons
Attribution 4.0 International licence (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). Credit: spainciv
(https://spainciv.djinnfoundry.com), with data from IGN (CC BY 4.0), Copernicus CORINE Land Cover 2018 (EEA),
NOAA ETOPO1, Natural Earth, IGME-CSIC (Estadística Minera de España 2019, BDMIN), INE (Padrón, Censo Agrario 2020,
CC BY 4.0), the Ministerio de Agricultura, Pesca y Alimentación (CC BY 4.0) and the Statutes of Autonomy (BOE). The
fire season's rates come from the burnt areas of EFFIS, the European Forest Fire Information System (European
Commission JRC, Copernicus Emergency Management Service, CC BY 4.0), counted per map tile by spainciv. The chained
events count the forest planting statistics of the Ministerio para la Transición Ecológica y el Reto Demográfico
(Estadística anual de proyectos y actuaciones forestales), the lists of Fiestas de Interés Turístico of the Secretaría
de Estado de Turismo and the regional declarations of the autonomous communities, reused citing their source (Ley
37/2007). The drought's rates come from the monthly drought and scarcity reports of the Ministerio para la Transición
Ecológica y el Reto Demográfico (Observatorio Nacional de la Sequía) and the scarcity units' polygons of the Dirección
General del Agua, reused citing their source (Ley 37/2007); the rogation's records come from INPRO, the International
Pro pluvia Rogation database (Domínguez-Castro et al., Scientific Data 8, 186, 2021; dataset CC0). The roads on the
royal drove roads follow MITECO, Banco de Datos de la Naturaleza, Red General de Vías Pecuarias (2024), with the
itineraries of Real Decreto 925/2026 (BOE-A-2026-22614), reused citing their source (Ley 37/2007). The roads on the
main Roman roads follow Pau de Soto, “Roman roads from Hispania”, Itiner-e, Zenodo 2024, doi:10.5281/zenodo.14254118
(CC BY 4.0), moved onto the map's tiles. The coastal
watchtowers, the corsair raids and the great people's names come from Wikidata (CC0). The blackout's chances come from the continuity of
supply indices (TIEPI) of the Ministerio para la Transición Ecológica y el Reto Demográfico (GECOS), reused citing
their source (Ley 37/2007). The strike's chances come from the strike statistics of the Ministerio de Trabajo y Economía
Social and the Social Security's registered employees, reused citing their source; the earthquake's, from the seismic
hazard map of the Instituto Geográfico Nacional (IGN licence, Orden FOM/2807/2015, compatible with CC BY 4.0, citing
the IGN); the storm's, from AEMET's Meteoalerta warnings archive
(AEMET OpenData, reused citing AEMET as the source). The wind and the sun come from the Global Wind Atlas 4.0 (DTU and
World Bank, CC BY 4.0) and PVGIS 5.3 (European Commission JRC, CC BY 4.0), with the environmental zoning for renewable
energy of the Ministerio para la Transición Ecológica y el Reto Demográfico, reused citing their source (Ley 37/2007);
the spa waters, from annex III of the Imserso Thermal Programme's call in the BOE (BOE-A-2026-23163), reused under the
BOE's conditions. The laws of the policy branch «Gaceta de Madrid»: «Basado en datos de la Agencia Estatal
Boletín Oficial del Estado» (https://www.boe.es); their eras and effects are the mod's, not the BOE's.
"""


def load(country: Country) -> dict | None:
    """unciv.json with its texts in every language of the country (core.lang.Text), or None without an Unciv map."""
    return read_web(country.web_data_dir, "unciv.json", country.langs, optional=True)


def files(country: Country) -> dict[str, Callable[[], bytes]]:
    """The site files of the country's Unciv map, by path in the site; none without one."""
    doc = load(country)
    if doc is None:
        return {}
    pages = {PAGES[lang]: (lambda lang=lang: page_html(country, doc["summary"], lang).encode("utf-8")) for lang in country.langs}
    return {
        **pages,
        MOD_ZIP: lambda: mod_zip(country, doc),
        MAP_FILE: lambda: unciv.encode(unciv.without_mod(doc["map"], doc["bare"])),
        PREVIEW: lambda: preview(doc),
        **{path: source.read_bytes
           for path, source in (SCREENSHOT, *(shots[lang] for shots in (FIRE_SHOT, FIESTA_SHOT, WONDER_SHOT)
                                              for lang in country.langs))},
    }


def preview(doc: dict) -> bytes:
    g = doc["summary"]["grid"]
    grid = unciv.Grid(g["spacing"], g["width"], g["height"], tuple(g["centre"]))
    return unciv.preview_png(grid, unciv.tiles_from_map(doc["map"]))


# --- the mod --------------------------------------------------------------------------------------------------------------


def mod_entries(country: Country, doc: dict) -> dict[str, bytes]:
    """The mod's files, by path inside its folder (what the GitHub repository holds)."""
    summary = doc["summary"]
    options = unciv.mod_options(AUTHOR, f"https://github.com/{summary['mod']['repo']}")
    feature_icons = features("icons", summary)
    resource_icons = RESOURCE_ICONS | {name: (lambda spec=spec: resource_icon(*spec))
                                       for kind, name, spec in feature_icons if kind == "resource"}
    images = {ICON.format(name=name): resource_icons[name]() for name in unciv.MOD_RESOURCES}  # region → RGBA pixels
    for n in summary["nations"]:
        portrait, icon = flag_images(n)
        images[PORTRAIT.format(name=n["name"])] = portrait
        if not n["city_state"]:  # a city-state's banner shows its type's icon (pipeline/build/unciv.py)
            images[NATION_ICON.format(name=n["name"])] = icon
    for w in summary["buildable_wonders"]:
        if not w["base"]:
            images[BUILDING_ICON.format(name=pick(w["name"], TEXT_LANG))] = building_icon(*wonders.ICONS[w["qid"]])
    images[BUILDING_ICON.format(name=pick(summary["grain_silo"]["name"], TEXT_LANG))] = building_icon(*silos.icon_shapes())
    images[BUILDING_ICON.format(name=pick(summary["nursery_school"]["name"], TEXT_LANG))] = building_icon(
        *nursery.icon_shapes())
    images[BUILDING_ICON.format(name=almazara.MILL)] = mill_icon()
    images[IMPROVEMENT_ICON.format(name=raids.IMPROVEMENT)] = improvement_icon(*raids.icon_shapes())
    images[IMPROVEMENT_ICON.format(name=pick(summary["replant"]["name"], TEXT_LANG))] = sapling_icon()
    for kind, name, (shapes, holes) in feature_icons:
        if kind == "building":
            images[BUILDING_ICON.format(name=name)] = building_icon(shapes, holes)
        elif kind == "improvement":
            images[IMPROVEMENT_ICON.format(name=name)] = improvement_icon(shapes, holes)
    for law in summary["laws"]["laws"]:
        images[POLICY_ICON.format(name=pick(law["name"], TEXT_LANG))] = policy_icon(*leyes.icon_shapes(law["id"]))
    images[POLICY_BRANCH_ICON.format(name=summary["laws"]["branch"])] = policy_icon(*leyes.branch_icon_shapes())
    return {
        "jsons/ModOptions.json": json_bytes(options),
        "jsons/TileResources.json": json_bytes(tile_resources_json()),
        "jsons/Nations.json": json_bytes([nation_json(summary, n) for n in summary["nations"]]),
        "jsons/Events.json": json_bytes(events_json(summary)),
        "jsons/GlobalUniques.json": json_bytes(global_uniques_json(summary)),
        "jsons/Buildings.json": json_bytes(buildings_json(summary)),
        "jsons/TileImprovements.json": json_bytes(tile_improvements_json(summary)),
        **{path: json_bytes(value) for path, value in features("json_files", summary)},
        "jsons/Policies.json": json_bytes(leyes.policies_json(summary["laws"])),
        **{f"jsons/translations/{name}.properties": unciv.properties(translations(summary, lang)).encode("utf-8")
           for lang, name in UNCIV_LANGUAGES.items() if lang in country.langs},
        f"maps/{doc['map']['mapParameters']['name']}": unciv.encode(doc["map"]),
        **{f"Images/{name}.png": encode(unciv.ICON_PX, unciv.ICON_PX, px, channels=4) for name, px in images.items()},
        **icon_atlas(images),
        "preview.png": preview(doc),
        "README.md": readme(country, summary).encode("utf-8"),
        "LICENSE": LICENSE.encode("utf-8"),
    }


def features(hook: str, summary: dict, *args) -> list:
    """Everything the MOD_FEATURES modules that offer `hook` return from it, in order."""
    return [x for f in MOD_FEATURES if hasattr(f, hook) for x in getattr(f, hook)(summary, *args)]


def buildings_json(summary: dict) -> list[dict]:
    """jsons/Buildings.json: the buildable Spanish wonders, the grain silo (A177), the olive mill (A157) and the
    nursery school (A268), and those of MOD_FEATURES."""
    return (wonders.buildings_json(summary["buildable_wonders"]) + [silos.building_json(summary["grain_silo"])]
            + [almazara.building_json(summary["olive_mill"])] + [nursery.building_json(summary["nursery_school"])]
            + features("buildings", summary))


def tile_improvements_json(summary: dict) -> list[dict]:
    """jsons/TileImprovements.json: the coastal watchtower (A233), the replanting of a felled forest (E577) and the
    improvements of MOD_FEATURES."""
    return (raids.improvements(summary) + [repoblar.improvement_json(summary["replant"])]
            + features("improvements", summary))


def tile_resources_json() -> list[dict]:
    """jsons/TileResources.json: the mod's resources and the hidden stockpiles of EVENT_FEATURES."""
    return unciv.tile_resources_json() + [r for f in EVENT_FEATURES for r in f.resources()]


def events_json(summary: dict) -> list[dict]:
    """jsons/Events.json: the events of EVENT_FEATURES."""
    return [e for f in EVENT_FEATURES for e in f.events(summary)]


def global_uniques_json(summary: dict) -> dict:
    """jsons/GlobalUniques.json: the hidden lines that start the events of EVENT_FEATURES, and their rules as
    Civilopedia text."""
    return {"name": "Global Uniques", "uniques": [u for f in EVENT_FEATURES for u in f.global_uniques(summary)],
            "civilopediaText": [{"text": t} for f in EVENT_FEATURES for t in f.pedia(summary)]}


def mod_zip(country: Country, doc: dict) -> bytes:
    folder = doc["summary"]["mod"]["name"]
    return zip_bytes({f"{folder}/{path}": data for path, data in mod_entries(country, doc).items()})


def json_bytes(value) -> bytes:
    """A json file of the mod, its texts written so Unciv shows their numbers as written (unciv.kept_numbers)."""
    return json.dumps(unciv.kept_numbers_json(value), ensure_ascii=False, indent=2).encode("utf-8") + b"\n"


# --- the icons: the pig, the mod's own resource, and the wonders -------------------------------------------------------------

PIG = (58, 46, 52)  # the dark coat of the Iberian pig
OUTLINE = (243, 230, 196)  # the map's cream, so the dark pig reads on any background, and the wonders' colour


def pig_shapes(grow: float = 0.0) -> list[list[tuple[float, float]]]:
    """A pig seen from the side, facing right, in a 100 px square; `grow` widens every part (for the outline)."""
    def box(x0, y0, x1, y1):
        return [(x0 - grow, y0 - grow), (x1 + grow, y0 - grow), (x1 + grow, y1 + grow), (x0 - grow, y1 + grow)]

    def oval(cx, cy, rx, ry, n=28):
        return [(cx + (rx + grow) * math.cos(2 * math.pi * k / n), cy + (ry + grow) * math.sin(2 * math.pi * k / n))
                for k in range(n)]

    return [oval(46, 52, 31, 20), oval(77, 47, 14, 13), box(85, 44, 96, 56),
            [(68 - grow, 40), (75, 25 - grow), (82 + grow, 39)],  # ear
            box(24, 62, 32, 84), box(36, 64, 44, 86), box(54, 64, 62, 86), box(66, 62, 74, 84),  # legs
            circle(15, 44, 4 + grow, 10)]  # tail


def silhouette_icon(shapes, fill, outline, extra=(), holes=(), base=OUTLINE) -> bytes:
    """An ICON_PX square icon, RGBA pixels: `shapes` in `fill` over `base` (the cream OUTLINE), `extra` (polygons,
    colour) painted on them; opaque where the `outline` polygons cover, transparent around them and in the `holes`."""
    colour, mask = Canvas(unciv.ICON_PX, unciv.ICON_PX, base), Canvas(unciv.ICON_PX, unciv.ICON_PX)
    colour.fill(shapes, fill)
    for polygons, rgb in extra:
        colour.fill(polygons, rgb)
    mask.fill(outline, (255, 255, 255))
    if holes:
        mask.fill(holes, (0, 0, 0))
    rgba = bytearray()
    for i in range(unciv.ICON_PX * unciv.ICON_PX):
        rgba += colour.px[3 * i:3 * i + 3] + mask.px[3 * i:3 * i + 1]
    return bytes(rgba)


def pig_icon() -> bytes:
    """The icon of the Iberian pig: the coat over a cream outline, with a cream eye."""
    return silhouette_icon(pig_shapes(), PIG, pig_shapes(grow=3.0), extra=[([circle(86, 44, 1.6, 8)], OUTLINE)])


OLIVE = (66, 78, 28)  # a ripening olive's dark green
LEAF = (122, 140, 58)
OIL = (201, 162, 39)  # the gold of the oil


def oval(cx: float, cy: float, rx: float, ry: float, tilt: float = 0.0, grow: float = 0.0, n: int = 28):
    """An ellipse around (cx, cy) turned by `tilt` radians; `grow` widens it (for the outline)."""
    c, s = math.cos(tilt), math.sin(tilt)
    pts = [((rx + grow) * math.cos(2 * math.pi * k / n), (ry + grow) * math.sin(2 * math.pi * k / n)) for k in range(n)]
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]


def olives_shapes(grow: float = 0.0) -> tuple[list, list]:
    """Two olives on a twig with a leaf, in a 100 px square: (the olives, the leaf and twig)."""
    fruit = [oval(38, 60, 17, 23, -0.4, grow), oval(66, 64, 17, 23, 0.35, grow)]
    leaf = [oval(64, 24, 24, 8, -0.5, grow), [(50 - grow, 30), (54 + grow, 30), (44 + grow, 40), (40 - grow, 40)]]
    return fruit, leaf


def olives_icon() -> bytes:
    """The mod's olives: two dark olives under a leaf, over the cream outline."""
    fruit, leaf = olives_shapes()
    outline = sum(olives_shapes(grow=3.0), [])
    return silhouette_icon(fruit, OLIVE, outline, extra=[(leaf, LEAF), ([circle(33, 50, 3, 8)], OUTLINE)])


def bottle_shapes(grow: float = 0.0) -> list[list[tuple[float, float]]]:
    """An oil bottle in a 100 px square: body, shoulders, neck and cap."""
    def box(x0, y0, x1, y1):
        return [(x0 - grow, y0 - grow), (x1 + grow, y0 - grow), (x1 + grow, y1 + grow), (x0 - grow, y1 + grow)]
    return [box(34, 44, 66, 90), [(34 - grow, 46), (44 - grow, 30), (56 + grow, 30), (66 + grow, 46)],
            box(44, 16, 56, 32), box(42, 10, 58, 17)]


def oil_icon() -> bytes:
    """The mod's olive oil: a gold bottle with a cream label, over the cream outline."""
    return silhouette_icon(bottle_shapes(), OIL, bottle_shapes(grow=3.0),
                           extra=[([[(39, 58), (61, 58), (61, 74), (39, 74)]], OUTLINE)])


def mill_icon() -> bytes:
    """The olive mill's building icon: a millstone seen from above, cream, with its eye and four grooves open (Unciv
    draws a building's icon dark on its construction circle, as the wonders')."""
    stone = [circle(50, 50, 40, 48)]
    holes = [circle(50, 50, 8, 16)] + [oval(50 + 24 * math.cos(a), 50 + 24 * math.sin(a), 11, 2.2, a)
                                       for a in (0.3, 0.3 + math.pi / 2, 0.3 + math.pi, 0.3 + 3 * math.pi / 2)]
    return silhouette_icon(stone, OUTLINE, stone, holes=holes)


SAPLING = (70, 120, 52)  # the green of a young pine
EARTH = (104, 76, 50)


def grown(polygon, by: float):
    """A polygon pushed `by` px away from its centroid (an outline around it)."""
    cx, cy = sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon)
    out = []
    for x, y in polygon:
        d = math.hypot(x - cx, y - cy) or 1.0
        out.append((x + (x - cx) / d * by, y + (y - cy) / d * by))
    return out


def sapling_icon() -> bytes:
    """The replanting's improvement icon: a young green pine on a mound of brown earth, over the cream outline."""
    trunk, mound, *tiers = repoblar.icon_shapes()
    return silhouette_icon(tiers, SAPLING, [grown(p, 3.0) for p in (trunk, mound, *tiers)],
                           extra=[([trunk, mound], EARTH)])


# The mod's resources → their icon (each new mod resource needs one: mod_entries fails without it).
RESOURCE_ICONS = {"Cerdo ibérico": lambda: pig_icon(), almazara.OLIVES: lambda: olives_icon(),
                  almazara.OIL: lambda: oil_icon()}


def resource_icon(shapes, fill) -> bytes:
    """The icon of a mod resource of MOD_FEATURES: its shapes in `fill` over the cream outline."""
    return silhouette_icon(shapes, fill, [grown(p, 3.0) for p in shapes])


def building_icon(shapes, holes) -> bytes:
    """The icon of a building of the mod (a wonder's, spain_unciv_wonders.ICONS, or the grain silo's): its cream
    silhouette, open where it has openings. Unciv draws it black on its construction circle, so only the shape shows."""
    return silhouette_icon(shapes, OUTLINE, shapes, holes=holes)


BLACK = (0, 0, 0)


def improvement_icon(shapes, holes) -> bytes:
    """The icon of a tile improvement of the mod: its black silhouette, open where it has openings, as Unciv's own
    ImprovementIcons are drawn (black on transparent, in android/assets/Icons.atlas)."""
    return silhouette_icon(shapes, BLACK, shapes, holes=holes)


WHITE = (255, 255, 255)


def policy_icon(shapes, holes) -> bytes:
    """A law's icon: its white silhouette on transparent, open where it has openings, as Unciv's own policy icons; the
    picker tints it by the law's state."""
    return silhouette_icon(shapes, WHITE, shapes, holes=holes, base=WHITE)


def icon_atlas(images: dict[str, bytes]) -> dict[str, bytes]:
    """The atlas of the mod's images (region → ICON_PX square RGBA pixels), by path in the mod: one page (a PNG) with
    the images in rows of ATLAS_COLUMNS, a pixel of space around each, the atlas file and Atlases.json."""
    n, pitch = unciv.ICON_PX, unciv.ICON_PX + 2
    width = power_of_two(ATLAS_COLUMNS * pitch)
    height = power_of_two(math.ceil(len(images) / ATLAS_COLUMNS) * pitch)
    page, regions = bytearray(width * height * 4), {}
    for k, (name, px) in enumerate(images.items()):
        x0, y0 = 1 + pitch * (k % ATLAS_COLUMNS), 1 + pitch * (k // ATLAS_COLUMNS)
        for y in range(n):
            row = 4 * (width * (y0 + y) + x0)
            page[row:row + 4 * n] = px[4 * n * y:4 * n * (y + 1)]
        regions[name] = (x0, y0)
    return {f"{ATLAS}.png": encode(width, height, bytes(page), channels=4),
            f"{ATLAS}.atlas": unciv.atlas(f"{ATLAS}.png", (width, height), regions).encode("utf-8"),
            "Atlases.json": f"[{ATLAS}]\n".encode("utf-8")}


def power_of_two(n: int) -> int:
    return 1 << max(0, n - 1).bit_length()


# --- the nations: their flags and their texts -------------------------------------------------------------------------------


def flag_images(nation: dict) -> tuple[bytes, bytes]:
    """A nation's flag (its layers in unciv.json, spain_flags) as its two ICON_PX square RGBA images: the emblem, the
    flag in full colour on a disc, transparent around it; and the city-banner icon, white wherever the flag shows the
    nation's inner colour (Unciv tints it with that colour), on the same disc."""
    n, inner = unciv.ICON_PX, tuple(nation["inner"])
    colour, mask, disc = Canvas(n, n), Canvas(n, n), Canvas(n, n)
    for rgb, polygons in nation["flag"]:
        polys = [[(x * n, y * n) for x, y in p] for p in polygons]
        rgb = tuple(rgb)
        colour.fill(polys, rgb)
        mask.fill(polys, (255, 255, 255) if rgb == inner else (0, 0, 0))
    disc.fill([circle(n / 2, n / 2, n / 2 - 0.5, 96)], (255, 255, 255))
    portrait, icon = bytearray(), bytearray()
    for i in range(n * n):
        alpha = disc.px[3 * i]
        portrait += colour.px[3 * i:3 * i + 3] + bytes([alpha])
        icon += bytes([255, 255, 255, mask.px[3 * i] * alpha // 255])
    return bytes(portrait), bytes(icon)


def nation_templates(lang: str) -> dict:
    return template_json("unciv-nations.json", lang)


def nation_texts(summary: dict, nation: dict, lang: str) -> dict[str, str]:
    """A major nation's leader title, unique's name, start text, advantage and starting city in `lang`
    (unciv-nations.json), with its numbers as the language writes them. A nation that starts off its seat's tile says
    how far (the intro, game writing, only that it starts by it: game_copy); a strategic resource says the technology
    that reveals it (unciv.REVEALED_BY), before which its tiles give nothing."""
    t = nation_templates(lang)
    sub = lambda key, **fields: Template(t[key]).substitute(fields)
    name, _, word = resource_texts(summary, lang)[nation["resource"]]
    capital, off = nation["cities"][0], nation["start_off_seat"]
    distance = Template(t["tiles"][off != 1]).substitute(n=off)  # "1 casilla", "2 casillas"
    tech = unciv.REVEALED_BY.get(nation["resource"])
    fields = {"name": nation["name"], "capital": capital, "year": summary["padron_year"],
              "population": num(nation["population"], lang=lang), "municipalities": num(nation["municipalities"], lang=lang),
              "start": sub("start_near", distance=distance, capital=capital) if off else sub("start", capital=capital),
              "land_tiles": nation["land_tiles"], "resource": name, "resource_word": word,
              "resource_tiles": nation["resource_tiles"], "resource_map_tiles": nation["resource_map_tiles"],
              "hidden": sub("hidden", tech=t["techs"][tech]) if tech else "",
              "hidden_short": sub("hidden_short", tech=t["techs"][tech]) if tech else "",
              "people": capitalised(game_copy.of_people(nation["population"], lang)),
              "share": share_words(t, nation["resource_tiles"], nation["resource_map_tiles"])}
    out = {"leader": pick(nation["leader"], lang), "unique_name": sub("unique_name", **fields),
           "intro": sub("intro", **fields), "advantage": sub("advantage", **fields),
           "starts_in": sub("start_cell_near", capital=capital, distance=distance) if off else capital}
    # The traits: longevity (unciv.LONGEVITY_UNIQUE), wellbeing (WELLBEING_UNIQUE) and invention (INVENTION_UNIQUE).
    # Each adds a sentence to the intro and a clause to the advantage, and its word to the unique's name, which lists
    # them: «Tierra de caballos y de bienestar», «Tierra de caballos, de bienestar y de inventiva».
    traits = [(k, f(nation[k], lang)) for k, f in TRAIT_FIELDS.items() if k in nation]
    for key, tf in traits:
        out["intro"] += sub(f"{key}_intro", **tf)
        out["advantage"] += sub(f"{key}_advantage", **tf)
    if traits:
        out["unique_name"] = and_list([out["unique_name"], *(t["trait_words"][k] for k, _ in traits)])[lang]
    return out


def capitalised(text: str) -> str:
    """text with its first letter upper-cased, the rest as it is (str.capitalize would lower it)."""
    return text[:1].upper() + text[1:]


def share_words(templates: dict, held: int, of: int) -> str:
    """How much of the map's tiles of a resource a nation holds, in words (unciv-nations.json "shares", the first
    threshold the share reaches; "share_one" for a single tile that is not all of them)."""
    if held == 1 and of > 1:
        return templates["share_one"]
    return next(words for floor, words in templates["shares"] if held / of >= floor)


def wellbeing_fields(wellbeing: dict, lang: str) -> dict[str, str]:
    """The numbers of the wellbeing trait as `lang` writes them: the community's share of life satisfaction 7 to 10,
    its margin in points, Spain's share, the survey year and the happiness it gives."""
    return {"share": pct(wellbeing["share"], 1, lang), "margin": num(wellbeing["margin"] * 100, 1, lang),
            "spain": pct(wellbeing["spain"], 1, lang), "year": str(wellbeing["year"]),
            "happiness": str(unciv.WELLBEING_HAPPINESS)}


def wellbeing_list(summary: dict, lang: str) -> str:
    """The communities with the wellbeing trait, the highest share first, each by its name in `lang` with its share
    ("Navarra (80,0 %), Illes Balears (79,6 %)…" / "Navarre (80.0%), …"), or that there is none this year."""
    w = summary["wellbeing"]
    above = sorted(w["above"], key=lambda c: (-w["communities"][c]["share"], c))
    if not above:
        return {"es": "ninguna este año", "en": "none this year"}[lang]
    return and_list([f"{pick(COMMUNITY_NAMES[c], lang)} ({pct(w['communities'][c]['share'], 1, lang)})"
                     for c in above])[lang]


def invention_fields(invention: dict, lang: str) -> dict[str, str]:
    """The numbers of the inventive trait as `lang` writes them: the community's applications per 100,000 residents
    over the trait's years, the lower end of its interval, Spain's rate, the years and the science it gives."""
    return {"rate": num(invention["rate"], 1, lang), "lower": num(invention["lower"], 1, lang),
            "spain": num(invention["spain"], 1, lang), "years": invention_years(invention["years"], lang),
            "science": str(unciv.INVENTION_SCIENCE)}


def invention_years(years: list[int], lang: str) -> str:
    """«2024 y 2025» / «2024 and 2025»."""
    return and_list([str(y) for y in years])[lang]


def invention_list(summary: dict, lang: str) -> str:
    """The communities with the inventive trait, the highest rate first, each by its name in `lang` with its rate
    ("Comunitat Valenciana (11,1), …"), or that there is none."""
    v = summary["invention"]
    above = sorted(v["above"], key=lambda c: (-v["communities"][c]["rate"], c))
    if not above:
        return {"es": "ninguna", "en": "none"}[lang]
    return and_list([f"{pick(COMMUNITY_NAMES[c], lang)} ({num(v['communities'][c]['rate'], 1, lang)})"
                     for c in above])[lang]


def longevity_fields(longevity: dict, lang: str) -> dict[str, str]:
    """The numbers of the longevity trait as `lang` writes them: the index, Spain's, the census year (with its status
    while INE calls it provisional) and the growth."""
    status = {"es": ", datos provisionales", "en": ", provisional"}[lang] if longevity.get("provisional") else ""
    return {"index": pct(longevity["index"], 1, lang), "spain": pct(longevity["spain"], 1, lang),
            "census_year": f"{longevity['year']}{status}", "growth": str(unciv.LONGEVITY_GROWTH)}


TRAIT_FIELDS: dict[str, Callable[[dict, str], dict[str, str]]] = {
    "longevity": longevity_fields, "wellbeing": wellbeing_fields, "invention": invention_fields}


def nation_json(summary: dict, nation: dict) -> dict:
    """The Nations.json entry of a nation in unciv.json's summary, its texts in TEXT_LANG."""
    if nation["city_state"]:
        return unciv.nation_json(nation["name"], nation["outer"], nation["inner"], nation["cities"],
                                 city_state_type=nation["type"])
    t = nation_texts(summary, nation, TEXT_LANG)
    extra = (((unciv.LONGEVITY_UNIQUE.format(n=unciv.LONGEVITY_GROWTH),) if "longevity" in nation else ())
             + ((unciv.WELLBEING_UNIQUE.format(n=unciv.WELLBEING_HAPPINESS),) if "wellbeing" in nation else ())
             + ((unciv.INVENTION_UNIQUE.format(n=unciv.INVENTION_SCIENCE),) if "invention" in nation else ())
             + wonders.home_uniques(summary["buildable_wonders"], nation["name"])
             + raids.nation_uniques(summary["coast_raids"], nation["code"]))
    return unciv.nation_json(nation["name"], nation["outer"], nation["inner"], nation["cities"], leader=t["leader"],
                             start_bias=nation["start_bias"], unique_name=t["unique_name"], resource=nation["resource"],
                             intro=t["intro"], extra_uniques=extra, spy_names=tuple(nation.get("spy_names", ())))


def translations(summary: dict, lang: str) -> dict[str, str]:
    """The mod's texts (TEXT_LANG) → their `lang` version: what jsons/translations/<Language>.properties holds."""
    out = {}
    for n in summary["nations"]:
        if not n["city_state"]:
            source, target = nation_texts(summary, n, TEXT_LANG), nation_texts(summary, n, lang)
            out |= {source[k]: target[k] for k in ("leader", "unique_name", "intro") if source[k] != target[k]}
    pairs = [(text[TEXT_LANG], text[lang])  # Events.json's, by its English
             for f in EVENT_FEATURES for key in f.TEXT_KEYS for text in summary[key]["texts"].values()]
    pairs += wonders.translations(summary["buildable_wonders"], lang)  # Buildings.json's names and Civilopedia
    pairs += silos.translations(summary["grain_silo"], lang)
    pairs += almazara.translations(summary["olive_mill"], lang)  # the olives, the oil and the mill
    pairs += raids.translations(summary["coast_raids"], lang)  # the coastal watchtower
    pairs += nursery.translations(summary["nursery_school"], lang)
    pairs += repoblar.translations(summary["replant"], lang)
    pairs += features("translations", summary, lang)
    pairs += leyes.translations(summary["laws"], lang)  # Policies.json's laws and Civilopedia
    for source, target in pairs:
        if out.get(source, target) != target:
            raise ValueError(f"two translations of {source!r}")
        out[source] = target
    return out


def nation_rows(summary: dict, lang: str) -> list[tuple[str, str, str, str]]:
    """(name, where it starts, advantage, start bias) of each nation, in `lang`: the README shows the four, the page
    the first three (the start bias only counts on other maps)."""
    templates, rows = nation_templates(lang), []
    for n in summary["nations"]:
        if n["city_state"]:
            rows.append((n["name"], n["cities"][0], templates["city_state"], ""))
        else:
            bias = templates["terrains"][n["start_bias"]] if n["start_bias"] else templates["no_bias"]
            t = nation_texts(summary, n, lang)
            rows.append((n["name"], t["starts_in"], t["advantage"], bias))
    return rows


PAGE_COLUMNS = 3  # the columns of nation_rows the page shows


def unique_fallback(summary: dict, lang: str) -> str:
    """What the page adds to the unique's rule: the nations whose resource was picked by hand (UNIQUE_PICKS, "; elegido
    a mano en Galicia (Peces), …") and those that hold no resource on UNIQUE_MIN_TILES tiles (chosen among all they
    hold: "; si no llega a 2 en ninguno, entre todos: Madrid"), or nothing."""
    texts, majors = nation_templates(lang), [n for n in summary["nations"] if not n["city_state"]]
    names = resource_texts(summary, lang)
    picked = [f"{n['name']} ({names[n['resource']][2]})" for n in majors if n.get("resource_editorial")]
    low = [n["name"] for n in majors if not n.get("resource_editorial") and n["resource_tiles"] < spain_unciv.UNIQUE_MIN_TILES]
    out = Template(texts["editorial"]).substitute(names=", ".join(picked)) if picked else ""
    if low:
        out += Template(texts["fallback"]).substitute(unique_min=spain_unciv.UNIQUE_MIN_TILES, names=", ".join(low))
    return out


def n_nations(summary: dict) -> int:
    """How many major nations (not city-states) the mod has."""
    return sum(not n["city_state"] for n in summary["nations"])


def moved_starts(summary: dict) -> str:
    """The nations that start off their seat's tile, with how many tiles: "Castilla-La Mancha 1, La Rioja 2"."""
    return ", ".join(f"{n['name']} {n['start_off_seat']}" for n in summary["nations"] if n["start_off_seat"])


# --- texts ------------------------------------------------------------------------------------------------------------------


LANG_LINK = {"es": "En español", "en": "In English"}  # the link to the page in each language, in that language


def fill(template: str, **fields) -> str:
    """A file of pipeline/templates with its $fields filled in (a missing field fails)."""
    return Template((TEMPLATES / template).read_text(encoding="utf-8")).substitute(fields)


def template_json(template: str, lang: str) -> dict:
    """The `lang` part of a JSON file of texts in pipeline/templates/."""
    return json.loads((TEMPLATES / template).read_text(encoding="utf-8"))[lang]


def resource_texts(summary: dict, lang: str) -> dict[str, tuple[str, str, str]]:
    """Resource → (its name in `lang`, where it comes from, its word inside a sentence), with the summary's numbers
    filled in."""
    texts = template_json("unciv-resources.json", lang)
    numbers = {"horse_density": f"{summary['horse_density']:g}", "horse_comarcas": summary["horse_comarcas"],
               "spa_n": summary["spas"]["spas"], "spa_joined": summary["spas"]["joined"],
               "spa_unplaced": summary["spas"]["unplaced"],
               **{f"{k.key}_{f}": num(summary["renewables"][k.key][f], k.decimals, lang) for k in renovables.KINDS
                  for f in ("cutoff", "spain_mean")},
               **{f"{k.key}_times": num(k.times, 2, lang) for k in renovables.KINDS},
               **{f"{k.key}_{f}": summary["renewables"][k.key][f] for k in renovables.KINDS
                  for f in ("above", "dropped_by_zoning")},
               "cattle_density": f"{summary['cattle_density']:g}", "cattle_comarcas": summary["cattle_comarcas"],
               "cattle_comarca_tiles": summary["cattle_comarca_tiles"],
               "deer_density": f"{summary['deer']['times']:g}", "deer_provinces": len(summary["deer"]["provinces"]),
               "deer_placed": summary["deer"]["placed"]}
    for resource, crop in summary["crop_resources"].items():
        numbers |= {f"{resource.lower()}_density": f"{crop['times']:g}", f"{resource.lower()}_comarcas": crop["comarcas"]}
    return {r: (name, Template(src).substitute(numbers), word) for r, (name, src, word) in texts.items()}


def common_fields(country: Country, summary: dict, lang: str | None = None) -> dict:
    s = summary
    return {"product": country.product, "url": f"https://{country.site_url}", "page": PAGES[lang or country.lang],
            "width": s["grid"]["width"],
            "height": s["grid"]["height"], "tile_km": f"{s['tile_km']:g}", "land_tiles": s["land_tiles"],
            "national_land_tiles": s["national_land_tiles"], "release": s["unciv_release"],
            "n_starts": len(s["starts"]) - 1, "map_name": s["map_name"], "padron_year": s["padron_year"],
            "n_nations": n_nations(s), "moved": moved_starts(s), "longevity_name": s["longevity"]["name"],
            "spy_year": s["spy_names_year"],
            "growth": unciv.LONGEVITY_GROWTH, "happiness": unciv.WELLBEING_HAPPINESS,
            "wellbeing_year": s["wellbeing"]["year"], "wellbeing_table": s["wellbeing"]["table"],
            "science": unciv.INVENTION_SCIENCE,
            "olive_comarcas": s["crop_resources"][almazara.OLIVES]["comarcas"],
            "olive_tiles": s["resources"].get(almazara.OLIVES, 0),  # a comarca with no free tile gets none (E428)
            "olive_times": f"{s['olive_mill']['olive_times']:g}", "olive_campaign": s["olive_mill"]["campaign"]}


FIRE_CLASSES = {  # the fire season's tile classes in each language (Unciv's Spanish: Montaña, Colina)
    "es": {"Mountain": "Montaña", "Hill": "Colina, también con bosque", "Land": "El resto de la tierra"},
    "en": {"Mountain": "Mountain", "Hill": "Hill, wooded or not", "Land": "Any other land"},
}
FIRE_EXAMPLES = {  # the rows of the chance table: fire.EXAMPLES, then all of Spain
    "es": ("Una ciudad nueva en llano", "Imperio pequeño", "Imperio mediano", "Toda España"),
    "en": ("A new city on flat land", "Small empire", "Mid-sized empire", "All of Spain"),
}


def fire_fields(summary: dict, lang: str) -> dict:
    """The fire season's numbers for the page and the README as `lang` writes them, and its two tables as rows of
    cells: `fire_rows` per class of tile, `fire_examples` the chance per check of some empires and of all of Spain."""
    f = summary["fire_season"]
    w = fire.weights(f)
    rows = [[FIRE_CLASSES[lang][c["class"]], str(c["tiles"]), num(c["per_tile_season"], 3, lang), str(c["weight"])]
            for c in f["classes"]]
    spain = {c["class"]: c["tiles"] for c in f["classes"]}
    examples = [[name, *(str(e[k]) for k in ("Land", "Hill", "Mountain")), pct(fire.chance(fire.owned(e, w)) / 100, 0, lang)]
                for name, e in zip(FIRE_EXAMPLES[lang], (*fire.EXAMPLES, spain), strict=True)]
    ai = unciv_events.ai_share(fire.AI_PAY_WEIGHT_PCT)
    (_, _, cost_1), (_, _, cost_2), (_, _, cost_3) = fire.COSTS
    return {
        "fire_n": f["great_fires"], "fire_ha": f["threshold_ha"], "fire_from": f["years"][0], "fire_to": f["years"][1],
        "fire_seasons": f["seasons"], "fire_min": min(f["per_season"]), "fire_max": max(f["per_season"]),
        "fire_per_season": num(f["fires_per_season"], 1, lang), "fire_on_spain": num(round(f["on_spanish_tiles"]), None, lang),
        "fire_summer": pct(f["summer_share"], 1, lang), "fire_unit": num(f["unit"], None, lang),
        "fire_check": fire.CHECK_TURNS, "fire_penalty": -fire.PENALTY_PCT, "fire_penalty_turns": fire.PENALTY_TURNS,
        "fire_cost_1": cost_1, "fire_cost_2": cost_2, "fire_cost_3": cost_3,
        "fire_ai": ai.numerator, "fire_ai_of": ai.denominator,
        "fire_bands": len(fire.bands()), "fire_times": fire.rough_times(f["classes"]),
        "fire_rows": rows, "fire_examples": examples,
    }


FIESTA_RUNGS = {"es": ("Autonómica", "Nacional", "Internacional"), "en": ("Regional", "National", "International")}
FIESTA_DATA = {  # the rows of the ladder's data table: label, the summary's key, where it comes from
    "es": (("Fiestas de interés turístico autonómico", "regional", "Listas de las comunidades autónomas"),
           ("de ellas, también con declaración del Estado", "regional_with_state", "Cruce con las listas del Estado"),
           ("Municipios con alguna declaración autonómica", "municipalities_with_regional", "Listas de las comunidades"),
           ("Municipios de España", "municipalities", "IGN (SIANE)"),
           ("Fiestas de Interés Turístico Nacional", "national", "Secretaría de Estado de Turismo"),
           ("Fiestas de Interés Turístico Internacional", "international", "Secretaría de Estado de Turismo")),
    "en": (("Fiestas of regional tourist interest", "regional", "Lists of the autonomous communities"),
           ("of them, also with a State declaration", "regional_with_state", "Matched against the State's lists"),
           ("Municipalities with a regional declaration", "municipalities_with_regional", "Lists of the communities"),
           ("Municipalities of Spain", "municipalities", "IGN (SIANE)"),
           ("Fiestas of National Tourist Interest", "national", "Secretaría de Estado de Turismo"),
           ("Fiestas of International Tourist Interest", "international", "Secretaría de Estado de Turismo")),
}


def fiesta_fields(summary: dict, lang: str) -> dict:
    """The fiestas ladder's numbers for the page and the README as `lang` writes them, and its two tables as rows of
    cells: `fiesta_data` the counts, `fiesta_rungs` gold, culture and chance by rung."""
    c = summary["fiesta_chain"]
    chance = {n: pct(fiestas.chance(n, c) / 100, 0, lang) for n in (1, 4, 10)}
    data = [[label, num(c[key], None, lang), source] for label, key, source in FIESTA_DATA[lang]]
    ai = unciv_events.ai_share(fiestas.AI_APPLY_WEIGHT_PCT)
    success = lambda rung: (pct(c["success_pct"][fiestas.STATE_RUNGS[rung]] / 100, 0, lang)
                            if rung in fiestas.STATE_RUNGS else "—")  # the regional declaration always succeeds
    gold = lambda rung: " / ".join(num(g, None, lang) for _, _, g in fiestas.costs(rung))  # by era span
    rungs = [[name, gold(rung), str(sum(fiestas.CULTURE[:rung])), success(rung)]
             for rung, name in enumerate(FIESTA_RUNGS[lang], start=1)]
    return {
        "fiesta_check": fiestas.CHECK_TURNS, "fiesta_wait": fiestas.WAIT_TURNS, "fiesta_q": pct(c["q"], 1, lang),
        "fiesta_with_regional": num(c["municipalities_with_regional"], None, lang),
        "fiesta_municipalities": num(c["municipalities"], None, lang), "fiesta_regional": num(c["regional"], None, lang),
        "fiesta_communities": c["communities"], "fiesta_with_state": c["regional_with_state"],
        "fiesta_national": c["national"], "fiesta_international": c["international"], "fiesta_state": c["state"],
        "fiesta_p1": chance[1], "fiesta_p4": chance[4], "fiesta_p10": chance[10],
        "fiesta_national_pct": pct(c["success_pct"]["national"] / 100, 0, lang),
        "fiesta_international_pct": pct(c["success_pct"]["international"] / 100, 0, lang),
        "fiesta_promotions": c["promotions"]["n"], "fiesta_min_years": c["promotions"]["min_years"],
        "fiesta_max_years": c["promotions"]["max_years"],
        "fiesta_without": and_list([COMMUNITY_NAMES[fiestas.NONE_CODES[k]] for k in c["without"]])[lang],
        "fiesta_first_gold": and_list([num(row[0], None, lang) for row in fiestas.GOLD])[lang],  # first span by rung
        "fiesta_ai": ai.numerator, "fiesta_ai_of": ai.denominator, "fiesta_data": data, "fiesta_rungs": rungs,
    }


DROUGHT_TERRAINS = {  # Unciv's base terrains as each language names them (Unciv's Spanish: Pradera, Llanura…)
    "es": {"Grassland": "Pradera", "Plains": "Llanura", "Desert": "Desierto", "Tundra": "Tundra", "Snow": "Nieve",
           "Mountain": "Montaña"},
    "en": {t: t for t in ("Grassland", "Plains", "Desert", "Tundra", "Snow", "Mountain")},
}


DROUGHT_CHOICES = {  # the warning's choices as the AI table names them in its first column (drought.AI_WEIGHTS)
    "dam": tr("embalse", "dam"), "plant": tr("desaladora", "desalination plant"), "rogation": tr("rogativa", "rogation"),
    "wait": tr("esperar", "wait"),
}


def drought_ai_rows(lang: str) -> list[list[str]]:
    """The AI's odds at a warning, one row per drought.AI_OFFERS: what it can pay for (waiting is always offered), how
    often it takes each choice ("—" when not offered) and how often the drought finds it prepared."""
    def row(offered):
        odds = drought.ai_odds(offered)
        paid = capitalised(and_list([DROUGHT_CHOICES[k] for k in offered if k != "wait"])[lang])
        return [paid, *(pct(float(odds[k]), 0, lang) if k in odds else "—" for k in (*DROUGHT_CHOICES, "prepared"))]
    return [row(o) for o in drought.AI_OFFERS]


def drought_fields(summary: dict, lang: str) -> dict:
    """The drought's numbers for the page and the README as `lang` writes them, its table by terrain as rows of
    cells (`drought_rows`), and the rogation's: its prices on the fire brigades' era spans, its chance of rain, INPRO's
    counts and the places with most records (`rogation_rows`); the AI's odds (`drought_ai_rows`), and how often a drought
    finds the AI prepared with the dam alone on offer and with the rogation too."""
    d, r = summary["drought"], summary["drought"]["rogation"]
    (_, _, cost_1), (_, _, cost_2), (_, _, cost_3) = drought.ROGATION_COSTS
    return {
        "drought_turns": drought.COUNTDOWN, "drought_penalty": -drought.PENALTY_PCT,
        "drought_penalty_turns": drought.PENALTY_TURNS, "drought_plant_cost": drought.PLANT_COSTS[0][2],
        "drought_years": d["years"], "drought_from": pick(month_year(*map(int, d["first_year"].split("-"))), lang),
        "drought_to": pick(month_year(*map(int, d["last_year"].split("-"))), lang),
        "drought_spain": pct(d["spain_rate"], 1, lang), "drought_one_in": d["one_in"],
        "drought_every_lo": d["every_turns"][0], "drought_every_hi": d["every_turns"][1],
        "drought_no_unit": d["no_unit_tiles"], "drought_bands": len(drought.bands()),
        "drought_rows": [[DROUGHT_TERRAINS[lang].get(c["terrain"], c["terrain"]), str(c["tiles"]), str(c["weight"])]
                         for c in d["classes"]],
        "drought_ai_extra": drought.AI_WEIGHTS["dam"], "drought_ai_rows": drought_ai_rows(lang),
        "drought_ai_prepared": pct(float(drought.ai_odds(("dam", "wait"))["prepared"]), 0, lang),
        "drought_ai_prepared_rogation": pct(float(drought.ai_odds(("dam", "rogation", "wait"))["prepared"]), 0, lang),
        "drought_rain": r["rain_pct"], "drought_rain_one_in": game_copy.one_in(drought.RAIN, lang),
        "drought_rogation_cost_1": cost_1, "drought_rogation_cost_2": cost_2, "drought_rogation_cost_3": cost_3,
        "rogation_records": num(r["records"], None, lang), "rogation_places": r["places"],
        "rogation_from": r["first_year"], "rogation_to": r["last_year"], "rogation_top": len(r["top"]),
        "rogation_top_place": r["top"][0]["place"], "rogation_top_n": r["top"][0]["records"],
        "rogation_rows": [[t["place"], t["province"], str(t["records"])] for t in r["top"]],
    }


OF = {"es": "{n} de {total}", "en": "{n} of {total}"}  # the aftermath table's provinces with a figure


def aftermath_fields(summary: dict, lang: str) -> dict:
    """The fire aftermath's numbers for the page and the README as `lang` writes them, its table by year as rows of
    cells (`aftermath_rows`, with the provinces that have a figure that year), and the communities without a figure
    (`aftermath_unreported`) or without first and second planting (`aftermath_no_split`) by year."""
    a = summary["fire_aftermath"]
    n = lambda x: num(round(x), None, lang)
    rows = [[str(r["year"]), n(r["burnt_ha"]), n(r["protective_ha"] + r["productive_ha"]), n(r["productive_ha"]),
             n(r["protective_ha"]), OF[lang].format(n=r["provinces_with_figure"], total=a["provinces"])]
            for r in a["by_year"]]

    def by_year(key: str) -> str:
        return "; ".join(f"{r['year']}, {and_list([COMMUNITY_NAMES[c] for c in r[key]])[lang]}"
                         for r in a["by_year"] if r[key])
    odds = unciv_events.ai_probabilities(a["ai_weights"])
    (_, _, cost_1), (_, _, cost_2), (_, _, cost_3) = fire.REPLANT_COSTS
    return {
        "aftermath_from": a["years"][0], "aftermath_to": a["years"][1], "aftermath_burnt": n(a["burnt_ha"]),
        "aftermath_planted": n(a["replanted_ha"]), "aftermath_per_season": n(a["per_season_burnt"]),
        "aftermath_per_year": n(a["per_year_replanted"]), "aftermath_share": pct(a["share_replanted"], 1, lang),
        "aftermath_per100": round(100 * a["share_replanted"]), "aftermath_timber": pct(a["share_productive"], 1, lang),
        "aftermath_productive": n(a["productive_ha"]), "aftermath_protective": n(a["protective_ha"]),
        "aftermath_farmland": n(a["farmland_ha"]),
        **{f"aftermath_ai_{k}": pct(v, 1, lang) for k, v in odds.items()},
        "aftermath_cost_1": cost_1, "aftermath_cost_2": cost_2, "aftermath_cost_3": cost_3,
        "aftermath_turns": fire.REPLANT_TURNS, "aftermath_return": fire.TIMBER_RETURN,
        "aftermath_happiness": fire.PROTECTIVE_HAPPINESS, "aftermath_rows": rows,
        "aftermath_unreported": by_year("unreported"), "aftermath_no_split": by_year("no_split"),
        "aftermath_updated": a["planting_updated"],
    }


# The events' button labels the page names, from the summary's texts: the page says what the game shows.
CHOICE_LABELS = {"fire_pay": ("fire_season", "pay"), "fire_burn": ("fire_season", "burn"),
                 "aftermath_productive": ("fire_aftermath", "productive"),
                 "aftermath_protective": ("fire_aftermath", "protective"), "aftermath_natural": ("fire_aftermath", "natural"),
                 "fiesta_apply": ("fiesta_chain", "apply_regional"), "fiesta_keep": ("fiesta_chain", "keep_local"),
                 "drought_dam": ("drought", "dam"), "drought_plant": ("drought", "plant"), "drought_wait": ("drought", "wait"),
                 "drought_rogation": ("drought", "rogation"),
                 "raids_warned": ("coast_raids", "warned"), "raids_pay": ("coast_raids", "pay"),
                 "raids_keep": ("coast_raids", "keep"),
                 "cortes_schedule": ("cortes", "schedule"), "cortes_wait": ("cortes", "wait")}


def choice_labels(summary: dict, lang: str) -> dict[str, str]:
    """The page's $btn_* fields: each event button's label in `lang` (CHOICE_LABELS)."""
    return {f"btn_{key}": summary[feature]["texts"][text][lang] for key, (feature, text) in CHOICE_LABELS.items()}


UNCIV_OWN = tr("Es la de Unciv", "Unciv's own")  # the model cell of Unciv's own wonder


def wonder_rows(summary: dict, lang: str) -> list[list[str]]:
    """(wonder, where, date in Wikidata, nation with the home bonus, model, era, Standard-speed cost) of each buildable
    wonder, in `lang`."""
    return [[pick(w["name"], lang), w["municipality"], pick(w["date"], lang), w["nation"],
             pick(UNCIV_OWN, lang) if w["base"] else pick(w["model"], lang), pick(w["era"], lang), str(w["cost_standard"])]
            for w in summary["buildable_wonders"]]


ERA_RULE = {"from": tr("{era} desde el año {year}", "{era} from {year}"), "bc": tr("{year} a. C.", "{year} BC"),
            "first": tr("antes, {era}", "before that, {era}")}


def era_rule(lang: str) -> str:
    """The eras by date (spain_unciv_wonders.ERA_FROM) as `lang` writes them, the first era last ("before that")."""
    (_, first), *rest = wonders.ERA_FROM
    name = lambda era: pick(tr(wonders.ERA_NAMES[era], era), lang)
    year = lambda y: pick(ERA_RULE["bc"], lang).format(year=-y) if y < 0 else str(y)
    parts = [pick(ERA_RULE["from"], lang).format(era=name(era), year=year(y)) for y, era in rest]
    return ", ".join(parts) + "; " + pick(ERA_RULE["first"], lang).format(era=name(first))


def canadas_fields(summary: dict, lang: str) -> dict:
    """The royal drove roads' numbers for the page and the README in `lang` (spain_unciv_canadas)."""
    c = summary["canadas"]
    return {"canadas_tiles": num(c["tiles"], None, lang), "canadas_min_km": num(c["min_km"], None, lang),
            "canadas_pct": num(c["land_pct"], None, lang)}


def calzadas_fields(summary: dict, lang: str) -> dict:
    """The main Roman roads' numbers for the page and the README in `lang` (spain_unciv_calzadas)."""
    c = summary["calzadas"]
    return {"calzadas_tiles": num(c["tiles"], None, lang), "calzadas_new": num(c["new_tiles"], None, lang),
            "calzadas_min_km": num(c["min_km"], None, lang), "calzadas_roads_pct": num(c["roads_pct"], None, lang)}


def cortes_fields(summary: dict, lang: str) -> dict:
    """The blackout's numbers for the page and the README in `lang` (spain_unciv_cortes), and its table by community
    as rows of cells (`cortes_rows`), the most hours first: TIEPI of the grid's own faults in hours, against Spain's,
    chance a turn."""
    c = summary["cortes"]
    rows = [[x["name"], num(x["own_h"], 2, lang), num(x["ratio"], 2, lang), f"{x['chance']}"]
            for x in sorted(c["communities"], key=lambda x: (-x["own_h"], x["name"]))]
    return {"cortes_turns": cortes.COUNTDOWN, "cortes_penalty": -cortes.PENALTY_PCT,
            "cortes_penalty_turns": cortes.PENALTY_TURNS, "cortes_cost": cortes.COSTS[0][2],
            "cortes_base": cortes.BASE_PCT, "cortes_low": cortes.MIN_PCT, "cortes_high": cortes.MAX_PCT,
            "cortes_from": c["mean"]["from"], "cortes_to": c["mean"]["to"], "cortes_spain": num(c["spain_h"], 2, lang),
            "cortes_rows": rows}


def wonder_fields(summary: dict, lang: str) -> dict:
    """The buildable wonders' numbers and rules for the page and the README in `lang`, and their table as rows."""
    return {"wonder_n": sum(not w["base"] for w in summary["buildable_wonders"]), "wonder_pct": wonders.HOME_BONUS_PCT,
            "wonder_eras": era_rule(lang), "wonder_rows": wonder_rows(summary, lang)}


SILO_TECH = tr("Vías Férreas", "Railroads")  # Unciv's Spanish (Spanish.properties)
SILO_REQUIRES = tr("Granero", "Granary")


def silo_fields(summary: dict, lang: str) -> dict:
    """The grain silo's name, rules and FEGA's rounded figures for the page and the README in `lang`."""
    s = summary["grain_silo"]
    return {"silo_name": pick(s["name"], lang), "silo_tech": pick(SILO_TECH, lang), "silo_requires": pick(SILO_REQUIRES, lang),
            "silo_pct": s["carry_over_pct"], "silo_cost": s["cost_standard"],
            "silo_units": game_copy.rounded(s["silos"] + s["graneros"], lang),
            "silo_tonnes": game_copy.rounded(s["tonnes"], lang, True)}  # the templates follow it with «toneladas»


RAIDS_TECH = tr("Ingeniería", raids.TECH)  # Unciv's Spanish (Spanish.properties)
RAIDS_EXAMPLE = 10  # the page's example: a civilization with this many Coastal tiles


def lower_first(s: str) -> str:
    return s[:1].lower() + s[1:]


def raids_fields(summary: dict, lang: str) -> dict:
    """The raids on the coast for the page and the README in `lang`: the rules, the conventions and Wikidata's exact
    figures (the Civilopedia rounds them)."""
    r = summary["coast_raids"]
    m, (_, _, cost) = r["coastal_tiles_med"], raids.RANSOM_COSTS[0]
    ai = unciv_events.ai_share(raids.AI_PAY_WEIGHT_PCT)
    (first, first_year), (last, last_year) = r["sacks"]["first"], r["sacks"]["last"]
    return {
        "raids_name": pick(r["texts"]["name"], lang),
        "raids_tower": lower_first(pick(r["improvement"]["name"], lang)),  # inside running text
        "raids_places": pick(and_list([COMMUNITY_NAMES[c] for c in r["nations"]]), lang),
        "raids_check": r["check_turns"], "raids_food": -r["food_pct"], "raids_food_turns": r["food_turns"],
        "raids_pop": -r["pop"], "raids_cost": cost, "raids_tech": pick(RAIDS_TECH, lang), "raids_culture": r["culture"],
        "raids_ai": ai.numerator, "raids_ai_of": ai.denominator,
        "raids_date": pick(date_text(date.fromisoformat(r["retrieved"])), lang), "raids_towers": r["n_towers"],
        "raids_placed": r["n_placed"], "raids_km": num(r["coast_km"], None, lang),
        "raids_bic": pct(r["bic_share"], 1, lang), "raids_spacing": num(r["median_spacing_km"], 1, lang),
        "raids_med": pct(r["med_share"], 1, lang), "raids_sacks": r["sacks"]["n"],
        "raids_sack_km": num(r["sack_km"], None, lang), "raids_first": pick(first, lang),
        "raids_first_year": first_year, "raids_last": pick(last, lang), "raids_last_year": last_year, "raids_per_turn": num(r["raids_per_turn"], 2, lang),
        "raids_m": m, "raids_all": raids.chance(m, m), "raids_example": RAIDS_EXAMPLE,
        "raids_example_pct": raids.chance(RAIDS_EXAMPLE, m), "raids_bands": len(raids.bands(m)),
    }


def nursery_fields(summary: dict, lang: str) -> dict:
    """The nursery school's name, rules and the Ministry's rounded figures for the page and the README in `lang`."""
    s = summary["nursery_school"]
    year = s["year"] + (f", {pick(tr('avance', 'provisional'), lang)}" if s["avance"] else "")  # sits in parentheses
    return {"nursery_name": pick(s["name"], lang), "nursery_tech": pick(nursery.TECH_NAME, lang),
            "nursery_like": pick(nursery.LIKE, lang), "nursery_pct": s["growth_pct"], "nursery_cost": s["cost_standard"],
            "nursery_share": game_copy.share_words(s["nation_0_2"] / 100, lang), "nursery_year": year}


REPLANT_TECH = tr("Minería", "Mining")  # Unciv's Spanish (Spanish.properties)
REPLANT_TERRAINS = tr("sabana, pradera, tundra o colinas", "plains, grassland, tundra or hills")  # Unciv's words


def replant_fields(summary: dict, lang: str) -> dict:
    """The replanting's name, rules and MITECO's exact figures for the page and the README in `lang`."""
    r = summary["replant"]
    split = r["second_ha"] + r["first_ha"]
    return {"replant_name": pick(r["name"], lang), "replant_tech": pick(REPLANT_TECH, lang), "replant_turns": r["turns"],
            "replant_terrains": pick(REPLANT_TERRAINS, lang), "replant_from": r["years"][0], "replant_to": r["years"][1],
            "replant_second": num(r["second_ha"], None, lang), "replant_split": num(split, None, lang),
            "replant_second_pct": pct(r["second_ha"] / split, 1, lang),
            "replant_marras": num(r["replacement_ha"], None, lang)}


def feature_fields(summary: dict, lang: str, rows: Callable[[list[list[str]]], str]) -> dict:
    """The page fields of PAGE_FEATURES in `lang`, each table written by `rows`."""
    return {k: rows(v) if k.endswith(TABLE) else v for f in PAGE_FEATURES for k, v in f.page_fields(summary, lang).items()}


NO_LAW_IN_FORCE = tr("ninguna", "none")
GACETA_NO = tr("núm.", "no.")


def laws_fields(summary: dict, lang: str) -> dict:
    """The «Gaceta de Madrid» branch for the page and the README in `lang` (spain_unciv_leyes): its rules, the era
    rule, the laws in force by the BOE's consolidated legislation, and its table (`law_rows`, see law_rows)."""
    s = summary["laws"]
    later = sorted({x["era"] for x in s["laws"]} - {s["era"]})
    in_force = [x for x in s["laws"] if x["in_force"]]
    day = lambda iso: pick(date_text(date.fromisoformat(iso)), lang)
    return {"laws_branch": s["branch"], "laws_n": len(s["laws"]), "laws_first": s["laws"][0]["published"][:4],
            "laws_last": s["laws"][-1]["published"][:4], "laws_era": leyes.era_name(s["era"], lang),
            "laws_later_era": pick(and_list([leyes.era_name(e, lang) for e in later]), lang),
            "laws_later_from": min(y for y, e in wonders.ERA_FROM if e in later),  # leyes.summary: `later` is never empty
            "laws_opener": leyes.OPENER_CULTURE, "laws_complete": leyes.COMPLETE_CULTURE_PCT,
            "laws_border_left": leyes.stacked_left(leyes.BORDER_PCT, leyes.TRADITION_BORDER_PCT),
            "laws_road_left": leyes.stacked_left(leyes.ROAD_PCT, leyes.TRADE_UNIONS_ROAD_PCT),
            "laws_victory": leyes.CULTURAL_VICTORY_BRANCHES, "laws_gazeta_from": leyes.GAZETA_FROM,
            "laws_gazeta_to": leyes.GAZETA_TO, "laws_retrieved": day(s["retrieved"]),
            "laws_in_force": pick(and_list([pick(x["name"], lang) for x in in_force]) if in_force else NO_LAW_IN_FORCE,
                                  lang),
            "law_rows": law_rows(summary, lang)}


def law_rows(summary: dict, lang: str) -> list[tuple[list[str], str]]:
    """(cells, link) of each law in `lang`: name, effect (second, so that a phone shows it), the day it was published
    with the Gaceta's number, era and BOE reference, which links to the page of the published text."""
    return [([pick(x["name"], lang), pick(x["effect"], lang),
              f"{pick(date_text(date.fromisoformat(x['published'])), lang)}, {pick(GACETA_NO, lang)} {x['number']}",
              leyes.era_name(x["era"], lang), x["boe"]], x["doc_url"])
            for x in summary["laws"]["laws"]]


def law_rows_html(rows: list[tuple[list[str], str]]) -> str:
    """The page's table of laws, the reference as a link."""
    def row(cells: list[str], href: str) -> str:
        *text, ref = cells
        return ("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in text)
                + f'<td><a href="{escape(href)}">{escape(ref)}</a></td></tr>')
    return "".join(row(cells, href) for cells, href in rows)


def law_rows_markdown(rows: list[tuple[list[str], str]]) -> str:
    return markdown_rows([[*cells[:-1], f"[{cells[-1]}]({href})"] for cells, href in rows])


def markdown_rows(rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


def html_rows(rows: list[list[str]], texts: tuple[int, ...] = (0,)) -> str:
    """Table rows: the cells of the columns in `texts` (the first) as text, the rest as numbers."""
    return "".join("<tr>" + "".join(f"<td{'' if k in texts else ' class=n'}>{escape(c)}</td>" for k, c in enumerate(row))
                   + "</tr>" for row in rows)


def readme(country: Country, summary: dict) -> str:
    def rows(lang: str) -> str:
        texts = resource_texts(summary, lang)
        return "\n".join(f"| {texts[r][0]} | {n} | {texts[r][1]} |" for r, n in summary["resources"].items())

    def nations(lang: str) -> str:
        return "\n".join(f"| {' | '.join(row)} |" for row in nation_rows(summary, lang))

    def fires(lang: str) -> dict:
        f = (fire_fields(summary, lang) | aftermath_fields(summary, lang) | fiesta_fields(summary, lang)
             | drought_fields(summary, lang) | canadas_fields(summary, lang) | cortes_fields(summary, lang)
             | calzadas_fields(summary, lang)
             | raids_fields(summary, lang) | choice_labels(summary, lang))
        del f["fire_examples"], f["drought_ai_rows"]  # the page's tables only
        for table in ("fire_rows", "aftermath_rows", "fiesta_data", "fiesta_rungs", "drought_rows", "rogation_rows",
                      "cortes_rows"):
            f[table] = markdown_rows(f[table])
        f |= feature_fields(summary, lang, markdown_rows)
        return {f"{k}_{lang}": v for k, v in f.items()}

    def wonder_texts(lang: str) -> dict:
        f = (wonder_fields(summary, lang) | silo_fields(summary, lang) | nursery_fields(summary, lang)
             | replant_fields(summary, lang) | laws_fields(summary, lang))
        f["wonder_rows"] = markdown_rows(f["wonder_rows"])
        f["law_rows"] = law_rows_markdown(f["law_rows"])
        return {f"{k}_{lang}": v for k, v in f.items()}

    return fill("unciv-readme.md", rows_es=rows("es"), rows_en=rows("en"), nations_es=nations("es"),
                nations_en=nations("en"), **fires("es"), **fires("en"), page_en=PAGES["en"],
                **wonder_texts("es"), **wonder_texts("en"),
                wellbeing_es=wellbeing_list(summary, "es"), wellbeing_en=wellbeing_list(summary, "en"),
                wellbeing_spain_es=pct(summary["wellbeing"]["spain"], 1, "es"),
                wellbeing_spain_en=pct(summary["wellbeing"]["spain"], 1, "en"),
                invention_es=invention_list(summary, "es"), invention_en=invention_list(summary, "en"),
                invention_spain_es=num(summary["invention"]["spain_rate"], 1, "es"),
                invention_spain_en=num(summary["invention"]["spain_rate"], 1, "en"),
                invention_years_es=invention_years(summary["invention"]["years"], "es"),
                invention_years_en=invention_years(summary["invention"]["years"], "en"),
                **common_fields(country, summary))


NBSP_PCT = "\u00a0%"  # the page's Spanish percentages: a no-break space keeps the number and % on one line


def page_html(country: Country, summary: dict, lang: str | None = None) -> str:
    """The page in `lang` (the country's first by default), linking to its versions in the other languages."""
    s, lang = summary, lang or country.lang
    texts = resource_texts(s, lang)
    rows = "".join(f"<tr><td>{escape(texts[r][0])}</td><td class=n>{n}</td><td>{escape(texts[r][1])}</td></tr>"
                   for r, n in s["resources"].items())
    fields = {k: escape(str(v)) for k, v in common_fields(country, s, lang).items()} | {
        "zip_href": MOD_ZIP, "zip_name": MOD_ZIP.rsplit("/", 1)[1], "map_href": MAP_FILE, "shot": SCREENSHOT[0],
        "fire_shot": FIRE_SHOT[lang][0], "wonder_shot": WONDER_SHOT[lang][0],
        "mod_name": escape(s["mod"]["name"]), "mod_repo": escape(s["mod"]["repo"]),
        "starts": escape(", ".join(x["city"] for x in s["starts"][1:])),
        "gap_km": f"{s['start_gap_tiles'] * s['tile_km']:g}", "fine_km": f"{country.hex_radius_km * math.sqrt(3):g}",
        "coast_m": -unciv.COAST_DEPTH_M, "mountain_pct": round(unciv.MOUNTAIN_SHARE * 100),
        "hill_pct": round(unciv.HILL_SHARE * 100), "forest_pct": unciv.FOREST_PCT, "marsh_pct": unciv.MARSH_PCT,
        "tundra_m": unciv.TUNDRA_ELEV_M, "river_edges": s["river_edges"], "resource_rows": rows,
        "nation_rows": "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row[:PAGE_COLUMNS]) + "</tr>"
                               for row in nation_rows(s, lang)),
        "unique_fallback": escape(unique_fallback(s, lang)),
        "bias_pct": round(spain_unciv.BIAS_SHARE * 100), "unique_min": spain_unciv.UNIQUE_MIN_TILES,
        "city_gap": spain_unciv.MIN_SEAT_GAP - 1, "city_names": spain_unciv.CITY_NAMES,
        "rivals": n_nations(s) - 1,
        **{f"longevity_{k}": escape(v) for k, v in longevity_fields(s["longevity"], lang).items()},
        "e65_name": escape(s["longevity"]["e65_top"]["name"]), "e65_year": s["longevity"]["e65_top"]["year"],
        "e65_value": num(s["longevity"]["e65_top"]["value"], 2, lang),
        "wellbeing_list": escape(wellbeing_list(s, lang)), "wellbeing_spain": pct(s["wellbeing"]["spain"], 1, lang),
        "invention_list": escape(invention_list(s, lang)), "invention_spain": num(s["invention"]["spain_rate"], 1, lang),
        "invention_years": invention_years(s["invention"]["years"], lang),
        "not_placed": escape(", ".join(f"{texts[r][0].lower()} {n}" for r, n in s["not_placed"].items())),
        "designations": escape(", ".join(pick(d, lang) for d in s["not_placed_designations"])),
        "home": f"./#lang={lang}" if len(country.langs) > 1 else "./",
        "other_langs": "".join(f' · <a href="{PAGES[o]}" lang="{o}" hreflang="{o}">{LANG_LINK[o]}</a>'
                               for o in country.langs if o != lang),
    }
    fires = (fire_fields(s, lang) | aftermath_fields(s, lang) | fiesta_fields(s, lang) | wonder_fields(s, lang)
             | silo_fields(s, lang) | nursery_fields(s, lang) | replant_fields(s, lang) | drought_fields(s, lang)
             | calzadas_fields(s, lang)
             | canadas_fields(s, lang) | cortes_fields(s, lang) | raids_fields(s, lang) | choice_labels(s, lang)
             | laws_fields(s, lang))
    laws_table = law_rows_html(fires.pop("law_rows"))
    text_columns = {"fiesta_data": (0, 2), "wonder_rows": tuple(range(6)),  # the counts' sources; all but the cost
                    "rogation_rows": (0, 1)}
    tables = {k: html_rows(fires.pop(k), text_columns.get(k, (0,)))
              for k in ("fire_rows", "fire_examples", "aftermath_rows", "fiesta_data", "fiesta_rungs", "wonder_rows",
                        "drought_rows", "rogation_rows", "drought_ai_rows", "cortes_rows")}
    fields |= ({k: escape(str(v)) for k, v in fires.items()} | tables
               | {"fiesta_shot": FIESTA_SHOT[lang][0], "law_rows": laws_table})
    fields |= {k: v if k.endswith(TABLE) else escape(str(v)) for k, v in feature_fields(s, lang, html_rows).items()}
    html = with_contents(fill(f"jugar.{lang}.html", **fields).replace(" %", NBSP_PCT), lang)  # a phone would wrap «35,9» / «% de sus años»
    return social_head(html, country, lang)


def social_head(html: str, country: Country, lang: str, pages: dict[str, str] = PAGES) -> str:
    """The page's head with its link-preview cards (og:*, twitter:*, the map's card image) and its versions in the
    other languages (hreflang), after the canonical link, and the emblem's icons (pipeline/emblem.py); the cards repeat
    the page's own <title> and description, so a shared link to the Unciv page (or another page of the site, by its
    `pages` in each language) previews like the map's does."""
    url = f"https://{country.site_url}/"
    title = unescape(re.search(r"<title>([^<]*)</title>", html).group(1))
    description = unescape(re.search(r'<meta name="description" content="([^"]*)">', html).group(1))
    alt = country.page.in_lang(lang).image_alt if country.page else title
    tags = [*(f'<link rel="alternate" hreflang="{o}" href="{url}{pages[o]}">' for o in country.langs),
            *(f'<meta property="{k}" content="{escape(v)}">' for k, v in (
                ("og:type", "website"), ("og:site_name", country.product), ("og:title", title),
                ("og:description", description), ("og:url", url + pages[lang]), ("og:image", url + "og-image.png"),
                ("og:image:alt", alt))),
            *(f'<meta name="{k}" content="{escape(v)}">' for k, v in (
                ("twitter:card", "summary_large_image"), ("twitter:title", title), ("twitter:description", description),
                ("twitter:image", url + "og-image.png"), ("twitter:image:alt", alt)))]
    canonical = re.search(r'<link rel="canonical" href="[^"]*">\n', html)
    return html[:canonical.end()] + "".join(f"  {tag}\n" for tag in tags) + f"  {icon_links()}\n" + html[canonical.end():]


CONTENTS = {"es": "En esta página", "en": "On this page"}
CONTENTS_MARK = "<!-- contents -->"
HEADING = re.compile(r"<h2>([^<]+)</h2>")


def anchor(heading: str) -> str:
    """A section's anchor: its heading in lower-case ASCII, words joined by hyphens («Sequía» → sequia)."""
    return re.sub(r"[^a-z0-9]+", "-", fold_name(unescape(heading))).strip("-")


def with_contents(html: str, lang: str) -> str:
    """The page with an anchor before each section heading and, at CONTENTS_MARK under the intro, a line of links to
    them, so a section added to the template joins the list by itself."""
    heads = HEADING.findall(html)
    ids = [anchor(h) for h in heads]
    if len(set(ids)) != len(ids):
        raise ValueError(f"two sections of jugar.{lang}.html with the same anchor")
    links = " · ".join(f'<a href="#{i}">{h}</a>' for h, i in zip(heads, ids))
    html = HEADING.sub(lambda m: f'<a id="{anchor(m.group(1))}" class="anchor"></a>{m.group(0)}', html)
    return html.replace(CONTENTS_MARK, f'<nav class="toc" aria-label="{CONTENTS[lang]}"><p><b>{CONTENTS[lang]}:</b> '
                                       f"{links}</p></nav>", 1)
