"""«Despensa»: what households take home to eat and drink, per person, by autonomous community (MAPA's household
consumption panel, sources/es/mapa_panel_hogares.py; DECISIONS F165, E441-E444).

One lens, `despensa` in the group "food", shows one food at a time: each hex takes its community's kilos or litres
per person of the latest year (hex → province → community), written once per province (`values_by: "state"`); the
panel covers no Ceuta or Melilla, whose hexes are null with a label that says so. The lens of lenses.json shows
DEFAULT, the food the picker, the daily game and the expeditions read; the extension web/js/ext/despensa swaps the
food in the browser from `despensa.json` (FILE), which holds the 13 foods of FOODS with their 2022-2025 series.

Each food's colours run from its lowest to its highest community in the latest year, the only year the map paints
(our convention); the tooltip gives the earlier years in figures. Spain's figure is the panel's own national column (`national`, basis
"source").

This module is a builder (writes FILE) and spain.py calls `lens()`; `check()` tests the lens against the `despensa`
block it carries and, for the country's own map, against the interim.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..check import cell_values
from ..core.lang import Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir, write_web
from ..countries import active
from ..sources.es.mapa_panel_hogares import ID as SOURCE, METHOD, NATION, ROWS
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, COMMUNITY_OF
from . import lens_files
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .spain_wellbeing import cell_communities

SOURCES = [SOURCE]
REQUIRES = SOURCES
FILE = "despensa"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
LENS_ID = "despensa"
DEFAULT = "pescado"  # the food of lenses.json: the expedition sentences (expedicion.say.despensa.*) name it
DIGITS = 1  # decimals the lens and the units show
SMALL = 2  # per person: below it a food's figures show two decimals (decimals())
# Warm browns to cream: a pantry's shelves. Not the ramp of any other food lens.
RAMP = ["#2a1a12", "#5b3420", "#8f5429", "#bf7f3a", "#e2b462", "#f6e2a8"]
PANEL_COMMUNITIES = [c for c in COMMUNITIES if c not in ("18", "19")]  # the panel has no Ceuta or Melilla

# The lens's unit line, under a heading that names the food: short enough for the lens card's one line.
UNIT_TEXT = {
    "kg": tr("kg por persona y año", "kg per person a year"),
    "l": tr("litros por persona y año", "litres per person a year"),
    "u": tr("huevos por persona y año", "eggs per person a year"),
}


def food(id_: str, row: str, es: str, en: str, emoji: str) -> dict:
    name = tr(es, en)
    return {"id": id_, "row": row, "name": name, "unit": ROWS[row], "emoji": emoji,
            "unit_text": UNIT_TEXT[ROWS[row]]}


FOODS = [
    food("pescado", "TOTAL PESCA", "pescado y marisco", "fish and seafood", "🐟"),
    food("legumbres", "LEGUMBRES", "legumbres", "pulses", "🫘"),
    food("fruta", "T.FRUTAS FRESCAS", "fruta fresca", "fresh fruit", "🍊"),
    food("hortalizas", "T.HORTALIZAS FRESCAS", "hortalizas frescas", "fresh vegetables", "🥬"),
    food("carne", "TOTAL CARNE", "carne", "meat", "🥩"),
    food("pan", "PAN", "pan", "bread", "🥖"),
    food("huevos", "T.HUEVOS UNDS.", "huevos", "eggs", "🥚"),
    food("leche", "TOTAL LECHE LIQUIDA", "leche líquida", "liquid milk", "🥛"),
    food("aceite", "TOTAL ACEITES OLIVA", "aceite de oliva", "olive oil", "🫒"),
    food("vino", "TOTAL VINOS", "vino", "wine", "🍷"),
    food("cerveza", "CERVEZAS", "cerveza", "beer", "🍺"),
    food("sidra", "SIDRAS", "sidra", "cider", "🍏"),
    food("agua", "AGUA DE BEBIDA ENVAS.", "agua envasada", "bottled water", "💧"),
]
FOOD_BY_ID = {f["id"]: f for f in FOODS}

NAME = tr("Despensa", "Pantry")
NULL_LABEL = tr("Sin dato: el panel del MAPA no cubre Ceuta ni Melilla",
                "No data: MAPA's panel does not cover Ceuta or Melilla")


def domain(rows: dict, f: dict, year: int) -> list[int]:
    """[floor of the lowest, ceil of the highest] community figure of the food in `year`, the one the map paints
    (E441)."""
    vals = [series[str(year)] for series in rows[f["row"]]["communities"].values()]
    return [math.floor(min(vals)), math.ceil(max(vals))]


def decimals(rows: dict, f: dict) -> int:
    """Decimals the browser shows for a food: eggs are whole; a food under SMALL per person (cider, 0,12 to 1,55 l)
    takes two, or most communities would read 0,2 or 0,4; the rest take DIGITS."""
    if f["unit"] == "u":
        return 0
    top = max(v for series in rows[f["row"]]["communities"].values() for v in series.values())
    return 2 if top < SMALL else DIGITS


def heading(f: dict, year: int) -> Text:
    return tr("Despensa · {food} · {year}", "Pantry · {food} · {year}").format(food=f["name"], year=str(year))


def note(data: dict) -> Text:
    return tr(
        "Una cifra por comunidad autónoma: el panel del MAPA no publica nada más fino ni da su error de muestreo. Es "
        "lo que los hogares compran o llevan a casa, no lo que se come fuera.",
        "One figure per autonomous community: MAPA's panel publishes nothing finer and no sampling error. It is what "
        "households buy or take home, not what is eaten out.")


def description(data: dict) -> Text:
    """What is counted, how, what is left out and our colour convention (E441-E443)."""
    first, last = data["years"][0], data["years"][-1]
    return tr(
        "Kilos, litros o huevos por habitante y año de cada alimento o bebida que los hogares compran o llevan a casa, por "
        "comunidad autónoma, tal como los publica el Ministerio de Agricultura, Pesca y Alimentación en su Panel de "
        "consumo alimentario en hogares ({last}). Cuenta lo que entra en casa, también lo que viene del huerto propio "
        "o de un regalo; no cuenta bares, restaurantes, comedores, turistas ni empresas. El panel es una muestra de "
        "12.500 hogares de toda España que registran todo lo que llevan a casa; el MAPA no publica el error de cada "
        "comunidad, y en las pequeñas la cifra se mueve de un año a otro: la ficha de cada hexágono da la serie "
        "{first}-{last}. No cubre Ceuta ni Melilla. La serie empieza en {first} porque los años anteriores usan otra "
        "base de población. Los colores de cada alimento van de la comunidad más baja a la más alta de {last}, "
        "una convención nuestra. «Platos regionales» dice qué se cocina en cada provincia y «Denominaciones de "
        "origen» qué se produce con sello; esta lente mide cuánto entra en casa.",
        "Kilos, litres or eggs per inhabitant a year of each food and drink households buy or take home, by autonomous "
        "community, as published by the Ministry of Agriculture, Fisheries and Food in its household food "
        "consumption panel ({last}). It counts what comes into the home, including what comes from one's own garden "
        "or as a gift; it does not count bars, restaurants, canteens, tourists or companies. The panel is a sample of "
        "12,500 households across Spain that record everything they take home; MAPA publishes no error for each "
        "community, and in the small ones the figure moves from year to year: each hex's tooltip gives the "
        "{first}-{last} series. It does not cover Ceuta or Melilla. The series starts in {first} because earlier "
        "years use another population base. Each food's colours run from the lowest to the highest community of "
        "{last}, a convention of ours. «Regional dishes» says what is cooked in each province and "
        "«Designations of origin» what is produced under a label; this lens measures how much comes into the "
        "home.").format(first=str(first), last=str(last))


def figures(data: dict, f: dict) -> tuple[list[float], dict[str, list[float]]]:
    """Spain's series and each community's, in the order of data["years"]."""
    r, years = data["rows"][f["row"]], [str(y) for y in data["years"]]
    return ([r["nation"][y] for y in years],
            {c: [r["communities"][c][y] for y in years] for c in PANEL_COMMUNITIES})


def lens(world: dict, data: dict | None = None) -> dict:
    """The lens of lenses.json, on DEFAULT."""
    data = load_interim(SOURCE) if data is None else data
    f, year = FOOD_BY_ID[DEFAULT], data["years"][-1]
    spain, series = figures(data, f)
    latest = {c: s[-1] for c, s in series.items()}
    return {
        "id": LENS_ID, "group": "food", "name": NAME, "heading": heading(f, year), "icon": None,
        "emoji": "🧺", "format": "float", "decimals": DIGITS, "unit": f["unit_text"], "scale": "linear",
        "higher_is": "neutral", "ramp": RAMP, "domain": domain(data["rows"], f, year), "source": SOURCE,
        "null_label": NULL_LABEL, "note": note(data), "description": description(data),
        **national(spain[-1], "source", DIGITS),
        "values": [latest.get(c) if c else None for c in cell_communities(world)], "values_by": "state",
        "units": unit_figures("community", latest, DIGITS),
        # What check() needs, so it reads the map's own file.
        "despensa": {"year": year, "latest_published": data["latest_published"], "food": DEFAULT, "nation": spain[-1],
                     "communities": latest},
    }


def doc(data: dict) -> dict:
    """despensa.json: every food with its series, Spain's and each community's (E442, E443)."""
    foods = []
    for f in FOODS:
        spain, series = figures(data, f)
        foods.append({"id": f["id"], "emoji": f["emoji"], "name": f["name"],
                      "label": f["name"].map(lambda s, _: s[:1].upper() + s[1:]), "unit": f["unit"],
                      "unit_text": f["unit_text"], "decimals": decimals(data["rows"], f),
                      "heading": heading(f, data["years"][-1]),
                      "domain": domain(data["rows"], f, data["years"][-1]), "spain": spain, "values": series})
    return {
        "source": SOURCE, "years": data["years"], "year": data["years"][-1], "updated": data["updated"],
        "method": METHOD, "default": DEFAULT, "communities": PANEL_COMMUNITIES,
        "names": {c: COMMUNITY_NAMES[c] for c in PANEL_COMMUNITIES},
        "community_of": {p: c for p, c in COMMUNITY_OF.items() if c in PANEL_COMMUNITIES},
        "foods": foods,
    }


def build():
    write_web(f"{FILE}.json", doc(load_interim(SOURCE)))


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the lens with its despensa block, every hex carrying its community's figure (null in Ceuta and
    Melilla), Spain's figure as `national`, and despensa.json with every food and community; for the country's own map
    both match the interim. A NOTE when MAPA's page links a newer year than the map shows. Nothing to check on another
    country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    lenses = lens_files.load(web, optional=True)
    if lenses is None:
        return [("NOTE", "pantry lens: no lenses.json yet")]
    lens_ = next((l for l in lenses["lenses"] if l["id"] == LENS_ID), None)
    if lens_ is None or "despensa" not in lens_:
        return [("FAIL", f"pantry lens: lens {LENS_ID} or its despensa block missing")]
    world = json.loads((web / "world.json").read_text())
    s, bad, out = lens_["despensa"], [], []
    comms = s["communities"]
    if sorted(comms) != PANEL_COMMUNITIES:
        bad.append(f"the block has communities {sorted(comms)}")
    of_cell = cell_communities(world)
    values = cell_values(lens_, world["owner"])
    off = [i for i, (v, c) in enumerate(zip(values, of_cell)) if v != (comms.get(c) if c else None)]
    if len(values) != len(of_cell) or off:
        bad.append(f"{len(off)} hexes whose value is not their community's figure ({off[:5]})")
    if lens_.get("national") != round(s["nation"], DIGITS) or lens_.get("national_basis") != "source":
        bad.append(f"national {lens_.get('national')} is not the panel's Spain {s['nation']}")
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    data = load_interim(SOURCE) if own else None
    if data is not None:
        row = data["rows"][FOOD_BY_ID[s["food"]]["row"]]
        y = str(s["year"])
        if s["nation"] != row["nation"][y] or comms != {c: v[y] for c, v in row["communities"].items()}:
            bad.append("the despensa block differs from the interim")
    if s.get("latest_published", s["year"]) > s["year"]:
        out.append(("NOTE", f"pantry lens: MAPA links a {s['latest_published']} workbook; the map shows {s['year']} "
                            "(mapa_panel_hogares.YEARS)"))
    path = web / f"{FILE}.json"
    if not path.exists():
        bad.append(f"no {FILE}.json")
    else:
        d = json.loads(path.read_text())
        n = len(d.get("years", []))
        if [f["id"] for f in d.get("foods", [])] != [f["id"] for f in FOODS] or d.get("default") != DEFAULT:
            bad.append(f"{FILE}.json does not list the {len(FOODS)} foods with {DEFAULT} by default")
        elif any(sorted(f["values"]) != PANEL_COMMUNITIES or len(f["spain"]) != n
                 or any(len(v) != n for v in f["values"].values()) for f in d["foods"]):
            bad.append(f"{FILE}.json: a food without {len(PANEL_COMMUNITIES)} communities × {n} years")
    if bad:
        return out + [("FAIL", f"pantry lens: {m}") for m in bad]
    return out + [("PASS", f"pantry lens: {s['food']} {s['year']}, Spain {s['nation']}, {len(comms)} communities")]
