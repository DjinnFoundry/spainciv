"""The drought of the Unciv mod: a warning that a drought is coming, paid for or waited out, and the drought that
arrives some turns later (DECISIONS A153, E419). spain_unciv.py measures it (season) into unciv.json's summary;
pipeline/play.py writes the files from that summary. No build(): a helper of spain_unciv, not a builder.

What is data and what is convention (E419):
* Data (escasez.json: MITECO's monthly scarcity scenarios, the complete hydrological years of the series, October to
  September): each scarcity unit's yearly rate is the share of its years with data in which some month was in Alerta
  or Emergencia (a split unit counts its worst part, as the lens paints it). A map tile takes the rate of the unit
  holding most of its fine hexes; a tile with no unit (the intracommunity basins, the islands, land outside Spain)
  takes Spain's mean over the hexes with a unit. Unciv counts tiles only by what is on them, so each base terrain
  takes the mean rate of Spain's land tiles of that terrain (weights per mille; a terrain Spain lacks, Spain's mean), and a civilization's chance a
  turn is the mean over its land tiles: Σ weight × owned tiles of that terrain ÷ owned land tiles, in bands of whole
  percent (unciv_events.chance_bands).
* Conventions: the warning's chance each turn is the data's share of years, but a turn is not a year: with the
  COUNTDOWN and the penalty's lock-out, a civilization at Spain's mean gets a drought about every `every_turns` turns
  (1/rate + COUNTDOWN when prepared, + PENALTY_TURNS when not), fewer than the data's years in alert; how many droughts
  a game has is the game's, and the page and the README say so. The drought arrives COUNTDOWN turns after the warning; a drought
  nobody prepared for costs PENALTY_PCT % food in all cities for PENALTY_TURNS turns; raising a dam costs the fire
  brigades' COSTS, a desalination plant twice the Industrial era's price, from that era and with a coastal city
  (Unciv's `[Coastal] Cities` countable), and it covers this drought and the next one; one drought at a time (no
  warning while one is due or its penalty runs); the AI pays when it can (AI_PAY_WEIGHT_PCT).

Unciv 5.0.1: the warning fires from Global uniques with <upon turn start> and <with [N]% chance>; an expression's "/"
gives 0 when it divides by zero (Operator.kt) and the result is rounded to an integer (Expressions.kt); a city is
coastal when its centre is next to the coast (City.isCoastal).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..core.lang import tr
from . import unciv
from . import game_copy as copy
from . import unciv_events as ev
from .spain_escasez import unruns
from .spain_unciv_fire import AI_PAY_WEIGHT_PCT, COSTS

WARNING, DROUGHT = "Drought warning", "Drought"  # the events' names in Events.json
# The chain's state, hidden stockpiles (unciv_events): the turn the drought is due, the turn its penalty ends, whether
# this drought is covered and whether a desalination plant still covers the next one.
DUE, OVER, PROTECTED, RESERVE = "Drought due", "Drought over", "Drought protected", "Desalination reserve"
COUNTDOWN = 5  # convention: turns from the warning to the drought
PENALTY_PCT = -25  # convention: food in all cities during a drought nobody prepared for
PENALTY_TURNS = 5  # convention
PLANT_ERA = "Industrial era"
PLANT_COSTS = ((PLANT_ERA, None, 2 * COSTS[-1][2]),)  # convention: twice the dam in its last era span
SCALE = 1000  # the weights are per mille of a year
ALERT = ("2", "3")  # Alerta, Emergencia
NONE = "-"


def hydro_years(months: list[str]) -> list[list[int]]:
    """The month indices of each complete hydrological year (October to September) in `months`."""
    out = []
    for k, m in enumerate(months):
        if m.endswith("-10") and k + 11 < len(months):
            out.append(list(range(k, k + 12)))
    return out


def unit_rates(doc: dict) -> list[float | None]:
    """Each unit's share of hydrological years with data in which some month was in Alerta or Emergencia (None
    without a year of data)."""
    years = hydro_years(doc["months"])
    out = []
    for u in doc["units"]:
        s = u["scenario"]  # a split unit's is already the worst of its parts (spain_escasez)
        with_data = [y for y in years if any(s[k] != NONE for k in y)]
        out.append(sum(any(s[k] in ALERT for k in y) for y in with_data) / len(with_data) if with_data else None)
    return out


def tile_rates(tiles: list[unciv.Tile], unit_of: list, rates: list[float | None]) -> tuple[list[float | None], float]:
    """(each land tile's rate, None for water: the rate of the unit holding most of its fine hexes, else Spain's mean;
    Spain's mean over the fine hexes with a unit and a rate)."""
    rated = [rates[u] for u in unit_of if u is not None and rates[u] is not None]
    spain = sum(rated) / len(rated)
    out = []
    for t in tiles:
        if not t.is_land:
            out.append(None)
            continue
        held = Counter(unit_of[c] for c in t.cells if c < len(unit_of) and unit_of[c] is not None
                       and rates[unit_of[c]] is not None)
        out.append(rates[min(held, key=lambda u: (-held[u], u))] if held else spain)
    return out, spain


def season(doc: dict, tiles: list[unciv.Tile]) -> dict:
    """unciv.json's summary.drought from escasez.json and the map's tiles."""
    unit_of = unruns(doc["cell_unit"], max(c for t in tiles for c in t.cells) + 1)
    rates = unit_rates(doc)
    per_tile, spain = tile_rates(tiles, unit_of, rates)
    spanish = [k for k, t in enumerate(tiles) if t.is_land and t.national]
    by_base: dict[str, list[float]] = {t.base: [] for t in tiles if t.is_land}  # every land terrain on the map
    for k in spanish:
        by_base[tiles[k].base].append(per_tile[k])
    classes = [{"terrain": b, "tiles": len(v), "weight": round(SCALE * (sum(v) / len(v) if v else spain))}
               for b, v in sorted(by_base.items())]
    years = hydro_years(doc["months"])
    every = copy.one_in_count(spain)
    numbers = {"every": copy.number_text(every), "turns": COUNTDOWN, "penalty": PENALTY_PCT,
               "penalty_turns": PENALTY_TURNS}
    return {
        "first_year": doc["months"][years[0][0]], "last_year": doc["months"][years[-1][-1]], "years": len(years),
        "units": sum(r is not None for r in rates), "spain_rate": round(spain, 3), "one_in": every,
        "every_turns": every_turns(spain),
        "no_unit_tiles": sum(1 for k in spanish if not any(unit_of[c] is not None for c in tiles[k].cells
                                                           if c < len(unit_of))),
        "classes": classes, "scale": SCALE,
        "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | gold_texts(),
    }


def every_turns(rate: float) -> list[int]:
    """Turns between two droughts for a civilization whose chance a turn is `rate`, in the long run: the mean wait for
    the warning (1 / rate), the countdown, and the penalty's lock-out when nothing was prepared; [prepared, not]."""
    return [round(1 / rate + COUNTDOWN), round(1 / rate + COUNTDOWN + PENALTY_TURNS)]


def gold_texts() -> dict:
    return copy.gold_texts("pay", [g for *_, g in COSTS] + [g for *_, g in PLANT_COSTS], copy.pay_text)


# The game's texts (DECISIONS E364-E366, A128): English is Events.json's text and the key of its Spanish line. One
# figure a sentence; the exact figures go to the Civilopedia line, the page and the README.
TEXTS = {
    "name": tr("Se acerca la sequía", WARNING),
    "event": tr("Los embalses bajan y los regantes miran al cielo: se acerca una sequía. En España, de media, cada "
                "unidad de escasez pasa por alerta o emergencia un año de cada {every}.",
                "The reservoirs are falling and the farmers watch the sky: a drought is coming. In Spain, on average, "
                "each scarcity unit goes into alert or emergency one year in {every}."),
    "dam": tr("Recrecer un embalse", "Raise a dam"),
    "dam_effect": tr("Cuando llegue la sequía, el agua guardada bastará.",
                     "When the drought comes, the stored water will be enough."),
    "plant": tr("Encargar una desaladora", "Commission a desalination plant"),
    "plant_effect": tr("Cubre esta sequía y la siguiente. Se puede desde la era industrial, con una ciudad en la costa.",
                       "It covers this drought and the next one. Available from the Industrial era, with a city on "
                       "the coast."),
    "wait": tr("Esperar a que llueva", "Wait for rain"),
    "wait_effect": tr("No pagas nada. En {turns} turnos llega la sequía y tus ciudades tendrán menos comida.",
                      "It costs nothing. In {turns} turns the drought comes and your cities will have less food."),
    "trust": tr("Confiar en la desaladora", "Rely on the desalination plant"),
    "trust_effect": tr("La desaladora que encargaste cubre esta sequía.",
                       "The desalination plant you commissioned covers this drought."),
    "drought_name": tr("Llega la sequía", DROUGHT),
    "drought_event": tr("Ha pasado otro invierno casi sin lluvia y la sequía ya está aquí.",
                        "Another winter has gone by with hardly any rain, and the drought is here."),
    "held": tr("El agua guardada aguanta", "The stored water holds"),
    "held_effect": tr("Tus ciudades comen como siempre.", "Your cities eat as usual."),
    "plant_first": tr("La desaladora aguanta", "The desalination plant holds"),
    "plant_first_effect": tr("Tus ciudades comen como siempre. La desaladora cubre también la próxima sequía.",
                             "Your cities eat as usual. The plant also covers the next drought."),
    "plant_held": tr("La desaladora aguanta", "The desalination plant holds"),
    "plant_held_effect": tr("Tus ciudades comen como siempre. Era la última sequía que cubría la desaladora.",
                            "Your cities eat as usual. It was the last drought the plant covered."),
    "hit": tr("Racionar el agua", "Ration the water"),
    "hit_effect": tr("Todas tus ciudades tienen {penalty} % de comida. Dura {penalty_turns} turnos.",
                     "All your cities get {penalty}% food. It lasts {penalty_turns} turns."),
    "pedia": tr("Sequía: cada turno puede anunciarse una sequía, que llega {turns} turnos después. La probabilidad es "
                "la proporción media de años en alerta o emergencia de las unidades de escasez de tu territorio, según "
                "los informes de sequía y escasez del Ministerio para la Transición Ecológica. Unciv cuenta las "
                "casillas por terreno, así que cada terreno lleva la media de las casillas de España de ese terreno, y "
                "las casillas sin unidad estatal llevan la media de España. Un turno no es un año: con la espera y el "
                "castigo, las sequías llegan menos a menudo que los años de alerta de los datos, y cuántas hay en una "
                "partida es una convención del juego. Mientras una sequía está anunciada o en curso no se anuncia otra.",
                "Drought: any turn a drought can be announced, and it arrives {turns} turns later. The chance is the "
                "mean share of years in alert or emergency of the scarcity units on your land, from the Ministry for "
                "the Ecological Transition's drought and scarcity reports. Unciv counts tiles by terrain, so each "
                "terrain takes the mean of Spain's tiles of that terrain, and tiles with no national unit take Spain's "
                "mean. A turn is not a year: with the wait and the penalty, droughts come less often than the data's "
                "years in alert, and how many a game has is a convention of the game. While a drought is announced or "
                "under way, no other one is announced."),
}


def weights(d: dict) -> dict[str, int]:
    return {c["terrain"]: c["weight"] for c in d["classes"]}


def expression(w: dict[str, int]) -> str:
    """Unciv's countable for the mean rate over the owned land tiles, per mille."""
    return "(" + " + ".join(f"[Owned [{b}] Tiles] * {v}" for b, v in sorted(w.items())) + ") / [Owned [Land] Tiles]"


def chance(x: int) -> int:
    """The warning's chance in whole percent for a mean rate of x per mille."""
    return round(100 * min(x, SCALE) / SCALE)


def bands() -> list[tuple[int, int, int | None]]:
    return ev.chance_bands(chance, range(SCALE + 1))


def lock_conditions() -> str:
    """No warning while a drought is due or its penalty runs."""
    return f"{ev.equal(DUE, 0)} {ev.more_than('turns', f'[{OVER}] - 1')}"


def global_uniques(summary: dict) -> list[str]:
    d = summary["drought"]
    expr = expression(weights(d))
    lines = [f"Triggers a [{WARNING}] event <upon turn start> {ev.MAJOR} <with [{p}]% chance> "
             f"{ev.band_condition(expr, lo, hi)} {lock_conditions()} {ev.HIDDEN}" for p, lo, hi in bands()]
    return [*lines, ev.due_trigger(DROUGHT, DUE)]


def events(summary: dict) -> list[dict]:
    """The warning (raise a dam, commission a plant, wait; or rely on a plant already paid for) and the drought (the
    first available of: the plant holds and still covers the next one, the stored water holds, the plant holds for
    the last time, ration the water)."""
    t = {k: v["en"] for k, v in summary["drought"]["texts"].items()}
    due = ev.due_in(DUE, COUNTDOWN)
    no_reserve, reserve = ev.equal(RESERVE, 0), ev.equal(RESERVE, 1)
    dam = ev.pay_choices(t["dam"], COSTS, conditions=(no_reserve,), ai_weight=AI_PAY_WEIGHT_PCT,
                         extra_uniques=(due, ev.set_line(PROTECTED, 1)), effects=(t["dam_effect"],))
    plant = ev.pay_choices(t["plant"], PLANT_COSTS, first_era=PLANT_ERA, ai_weight=AI_PAY_WEIGHT_PCT,
                           conditions=(no_reserve, ev.more_than("[Coastal] Cities", 0)),
                           extra_uniques=(due, ev.set_line(PROTECTED, 1), ev.set_line(RESERVE, 1)),
                           effects=(t["plant_effect"],))
    wait = ev.free_choice(t["wait"], (ev.only_available(no_reserve), due), effects=(t["wait_effect"],))
    trust = ev.free_choice(t["trust"], (ev.only_available(reserve), due), effects=(t["trust_effect"],))
    clear = ev.set_line(DUE, 0)
    plant_first = ev.free_choice(t["plant_first"], (ev.only_available(ev.equal(PROTECTED, 1), reserve),
                                                    ev.set_line(PROTECTED, 0), clear), effects=(t["plant_first_effect"],))
    held = ev.free_choice(t["held"], (ev.only_available(ev.equal(PROTECTED, 1)), ev.set_line(PROTECTED, 0), clear),
                          effects=(t["held_effect"],))
    plant_held = ev.free_choice(t["plant_held"], (ev.only_available(reserve), ev.set_line(RESERVE, 0), clear),
                                effects=(t["plant_held_effect"],))
    hit = ev.free_choice(t["hit"], (f"[{PENALTY_PCT}]% [Food] [in all cities] <for [{PENALTY_TURNS}] turns> {ev.HIDDEN}",
                                    ev.set_line(OVER, f"[turns] + {PENALTY_TURNS}"), clear), effects=(t["hit_effect"],))
    return [{"name": WARNING, "presentation": "Alert", "text": t["event"], "choices": [*dam, *plant, wait, trust]},
            {"name": DROUGHT, "presentation": "Alert", "text": t["drought_event"], "uniques": [ev.FIRST_CHOICE],
             "choices": [plant_first, held, plant_held, hit]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("drought",)


def pedia(summary: dict) -> list[str]:
    return [summary["drought"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(r) for r in (DUE, OVER, PROTECTED, RESERVE)]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's drought: weights within 0 and SCALE, Spain's rate under a half (the popup's «one year in n»), the
    bands cover every per mille. Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    d = json.loads(path.read_text())["summary"].get("drought")
    if d is None:
        return [("FAIL", "unciv.json: no summary.drought")]
    w = weights(d)
    if bad := {b: v for b, v in w.items() if not 0 <= v <= SCALE}:
        return [("FAIL", f"unciv.json drought: weights outside 0-{SCALE}: {bad}")]
    return [("PASS", f"unciv.json drought: {d['units']} units over {d['years']} hydrological years, Spain "
                     f"{d['spain_rate']:.1%} a year (one in {d['one_in']}); weights {w}; {len(bands())} chance bands; "
                     f"{d['no_unit_tiles']} Spanish land tiles without a unit take Spain's mean")]
