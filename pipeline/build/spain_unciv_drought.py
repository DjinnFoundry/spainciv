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
  warning while one is due or its penalty runs); the AI picks at random among what it can pay, paying gold weighing
  AI_PAY_WEIGHT_PCT % more (AI_WEIGHTS, ai_odds).

The rogation (DECISIONS A228, A229, E528, E529): one more way out of the warning, offered without a desalination plant
in reserve. It costs culture (ROGATION_COSTS, on the fire brigades' era spans) and the drought, when it comes, finds rain
with RAIN_PCT % chance (no penalty, as when the dam holds) or none (the penalty and lock-out of waiting). Both are the
game's conventions. The data is INPRO's dated rogations for rain (pipeline/sources/es/inpro_rogativas.py): `rogations`
counts the records in Spain, which the Civilopedia line, the page and the README cite. INPRO dates the rogations; it
does not say whether it rained after them.

Unciv 5.0.1: the warning fires from Global uniques with <upon turn start> and <with [N]% chance>; an expression's "/"
gives 0 when it divides by zero (Operator.kt) and the result is rounded to an integer (Expressions.kt); a city is
coastal when its centre is next to the coast (City.isCoastal).
"""

from __future__ import annotations

import json
from fractions import Fraction
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import Shape, ShapeIndex
from ..core.lang import Text, tr
from ..sources.es.provinces import PROVINCES, display_name
from . import unciv
from . import game_copy as copy
from . import unciv_events as ev
from .spain_escasez import unruns
from .spain_transit import spain_holder
from .spain_unciv_fire import AI_PAY_WEIGHT_PCT, COSTS
from .spain_unciv_wonders import century, ordinal, roman

WARNING, DROUGHT = "Drought warning", "Drought"  # the events' names in Events.json
# The chain's state, hidden stockpiles (unciv_events): the turn the drought is due, the turn its penalty ends, whether
# this drought is covered and whether a desalination plant still covers the next one.
DUE, OVER, PROTECTED, RESERVE = "Drought due", "Drought over", "Drought protected", "Desalination reserve"
ROGATION = "Drought rogation"  # 1 while a rogation was held for the drought that is due
COUNTDOWN = 5  # convention: turns from the warning to the drought
PENALTY_PCT = -25  # convention: food in all cities during a drought nobody prepared for
PENALTY_TURNS = 5  # convention
PLANT_ERA = "Industrial era"
PLANT_COSTS = ((PLANT_ERA, None, 2 * COSTS[-1][2]),)  # convention: twice the dam in its last era span
SCALE = 1000  # the weights are per mille of a year
ALERT = ("2", "3")  # Alerta, Emergencia
NONE = "-"
# The rogation's conventions (E528). Rain comes in time after one rogation in three: the game's rule, since INPRO records
# when rogations were held and not whether it rained. The culture price follows the fire brigades' era spans and stays
# small next to a policy: Unciv prices the n-th policy at 25 + (3n)^2.01 culture before the city and difficulty
# modifiers (PolicyManager.getPolicyCultureCost), about 25 to 110 for the first ones, 170 to 760 mid game and 950 to
# 3,700 late, so a rogation costs from a third of an early policy down to a fifth or less of a late one.
RAIN = Fraction(1, 3)
RAIN_PCT = round(100 * RAIN)
ROGATION_COSTS = ((None, "Medieval era", 10), ("Medieval era", "Industrial era", 60), ("Industrial era", None, 200))
# INPRO rows left out though their point falls in Spain: {INPRO's place name: why}. check() warns when one no longer does.
EXCLUDE = {"Carcassonne": "INPRO gives 43.21, -2.35: the longitude's sign is flipped (Carcassonne lies at 2.35 E), and "
                          "the point falls in Azkoitia, Gipuzkoa"}
TOP = 10  # the places with most records on the page and in the README
# INPRO's names that are not the place's own: {INPRO's spelling: the municipality's name, SIANE's}.
NAMES = {"Seville": "Sevilla"}
# The AI's extra weight per warning choice (E419, A228; Unciv weighs a choice 1 + pct / 100,
# IHasUniques.getWeightForAiDecision): the gold choices AI_PAY_WEIGHT_PCT, the rogation as much as waiting.
AI_WEIGHTS = {"dam": AI_PAY_WEIGHT_PCT, "plant": AI_PAY_WEIGHT_PCT, "rogation": 0, "wait": 0}
# What a warning can offer the AI with no plant in reserve: waiting always; the rogation with the culture; the dam with
# the gold; the plant also from the Industrial era with a coastal city (it costs more than the dam).
AI_OFFERS = (("rogation", "wait"), ("dam", "wait"), ("dam", "rogation", "wait"), ("dam", "plant", "wait"),
             ("dam", "plant", "rogation", "wait"))


def ai_odds(offered) -> dict[str, Fraction]:
    """How often the AI takes each of the `offered` warning choices (AI_WEIGHTS), and, as "prepared", how often the
    drought then finds it prepared: a dam or a plant always, a rogation when it rains (RAIN)."""
    w = {k: Fraction(100 + AI_WEIGHTS[k], 100) for k in offered}
    odds = {k: v / sum(w.values()) for k, v in w.items()}
    return odds | {"prepared": sum(odds.get(k, 0) for k in ("dam", "plant")) + odds.get("rogation", 0) * RAIN}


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


def place_key(name: str) -> str:
    """INPRO's place names, grouped: spaces trimmed and collapsed, case folded («La solana», «La Solana»)."""
    return " ".join(name.split()).casefold()


def rogations(inpro: dict, municipalities: list[dict], proj) -> dict:
    """INPRO's records in Spain: a point inside a SIANE municipality or at most spain_transit.ABROAD_KM off one
    (spain_holder), less EXCLUDE. Places are INPRO's names (place_key; NAMES for an exonym), shown with their most
    common spelling, in the province of the municipality that holds most of their points; `top` the TOP with most
    records."""
    spain = ShapeIndex([Shape([[proj(lon, lat) for lon, lat in r] for r in m["rings"]]) for m in municipalities])
    excluded, outside = Counter(), 0
    places: dict[str, dict[str, Counter]] = defaultdict(lambda: {"names": Counter(), "provinces": Counter()})
    years = []
    for r in inpro["records"]:
        k = spain_holder(spain, *proj(r["lon"], r["lat"]))
        name = " ".join(r["place"].split())
        name = NAMES.get(name, name)
        if k < 0:
            outside += 1
        elif name in EXCLUDE:
            excluded[name] += 1
        else:
            p = places[place_key(name)]
            p["names"][name] += 1
            p["provinces"][municipalities[k]["state_fips"]] += 1
            years.append(r["year"])
    most = lambda c: min(c, key=lambda v: (-c[v], v))
    rows = sorted(({"place": most(p["names"]), "province": display_name(PROVINCES[most(p["provinces"])][1]),
                    "records": sum(p["names"].values())} for p in places.values()),
                  key=lambda row: (-row["records"], row["place"]))
    return {"records": len(years), "places": len(places), "first_year": min(years, default=None),
            "last_year": max(years, default=None), "excluded": dict(sorted(excluded.items())), "outside": outside,
            "top": rows[:TOP]}


def season(doc: dict, tiles: list[unciv.Tile], rogation: dict) -> dict:
    """unciv.json's summary.drought from escasez.json, the map's tiles and the rogations in Spain (rogations)."""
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
    top = rogation["top"][0] if rogation["top"] else {"place": "", "records": 0}
    numbers = {"every": copy.number_text(every), "turns": COUNTDOWN, "penalty": PENALTY_PCT,
               "penalty_turns": PENALTY_TURNS, "rain": RAIN_PCT, "rain_one_in": copy.one_in_text(RAIN),
               "records": unciv_count(rogation["records"]), "places": rogation["places"],
               "first": century_text(rogation["first_year"]), "last": century_text(rogation["last_year"]),
               "top_place": top["place"], "top_n": top["records"]}
    return {
        "first_year": doc["months"][years[0][0]], "last_year": doc["months"][years[-1][-1]], "years": len(years),
        "units": sum(r is not None for r in rates), "spain_rate": round(spain, 3), "one_in": every,
        "every_turns": every_turns(spain),
        "no_unit_tiles": sum(1 for k in spanish if not any(unit_of[c] is not None for c in tiles[k].cells
                                                           if c < len(unit_of))),
        "classes": classes, "scale": SCALE,
        "rogation": rogation | {"rain_pct": RAIN_PCT, "costs": [list(c) for c in ROGATION_COSTS]},
        "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | gold_texts(),
    }


def unciv_count(n: int) -> Text:
    """A count as Unciv shows it in each language: with a thousands separator from four digits on, also in Spanish
    (Unciv's Spanish rewrites 2824 as 2.824)."""
    return tr(f"{n:,}".replace(",", "."), f"{n:,}")


def century_text(year: int | None) -> Text:
    """The century of a year, «siglo XIV» / "14th century": a mod's text cannot carry a year (Unciv's Spanish would
    write 1949 as 1.949)."""
    c = century(year) if year else 0
    return tr(f"siglo {roman(c)}", f"{ordinal(c)} century")


def every_turns(rate: float) -> list[int]:
    """Turns between two droughts for a civilization whose chance a turn is `rate`, in the long run: the mean wait for
    the warning (1 / rate), the countdown, and the penalty's lock-out when nothing was prepared; [prepared, not]."""
    return [round(1 / rate + COUNTDOWN), round(1 / rate + COUNTDOWN + PENALTY_TURNS)]


def gold_texts() -> dict:
    """The choices' price lines: gold for the dam and the plant, culture for the rogation."""
    return (copy.gold_texts("pay", [g for *_, g in COSTS] + [g for *_, g in PLANT_COSTS], copy.pay_text)
            | copy.gold_texts("culture", [c for *_, c in ROGATION_COSTS], lambda n: copy.pay_text(n, "Culture")))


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
    "rogation": tr("Sacar el santo en rogativa", "Carry the saint out to pray for rain"),
    "rogation_spend": tr("Sale de la cultura que guardas para la próxima política.",
                         "It comes out of the culture you are saving for your next policy."),
    "rogation_rain": tr("Llueve a tiempo tras {rain_one_in} rogativas.",
                        "Rain comes in time after {rain_one_in} processions."),
    "rain": tr("Llovió a tiempo", "The rain came in time"),
    "rain_effect": tr("La procesión salió y la lluvia llegó antes que la sequía. Tus ciudades comen como siempre.",
                      "The procession went out and the rain arrived before the drought. Your cities eat as usual."),
    "dry": tr("No llovió", "No rain came"),
    "dry_effect": tr("La procesión salió, pero el cielo siguió despejado.",
                     "The procession went out, but the sky stayed clear."),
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
    # One figure a sentence here too, and centuries for the years (century_text).
    "pedia_rogation": tr("Rogativa: cuando no llovía, una ciudad podía sacar en procesión a su patrón, a su Virgen o una "
                         "reliquia para pedir lluvia (rogativa pro pluvia). La base de datos INPRO (Domínguez-Castro y "
                         "otros, de la Universidad de Zaragoza, el CSIC y otros centros) reúne {records} registros de "
                         "rogativas por lluvia en España. Son de {places} lugares. Los más "
                         "antiguos son del {first}. Los más recientes, del {last}. El lugar con más es {top_place}, con "
                         "{top_n}; cuántos hay en cada sitio depende de los archivos que se han estudiado. Los "
                         "climatólogos usan esas fechas para saber cuándo hubo sequía antes de que "
                         "existieran los pluviómetros. En el juego, la rogativa cuesta cultura y llueve a tiempo un "
                         "{rain} % de las veces. Esa probabilidad es una convención del juego: los registros dicen "
                         "cuándo se hicieron las rogativas, no si llovió después. Si no llueve, la sequía llega igual "
                         "que si hubieras esperado.",
                         "Rogation: when the rain failed, a town could carry its patron saint, its Virgin or a relic in "
                         "procession to pray for rain (a pro pluvia rogation). The INPRO database (Domínguez-Castro and "
                         "others, of the University of Zaragoza, the CSIC and other centres) gathers {records} records "
                         "of rogations for rain in Spain. They come from {places} "
                         "places. The oldest are from the {first}. The latest are from the {last}. The place with most is "
                         "{top_place}, with {top_n}; how many a place has depends on which archives have been studied. "
                         "Climatologists use these dates to tell when there was drought before rain gauges existed. In "
                         "the game, the rogation costs culture and rain comes in time {rain}% of the time. That chance "
                         "is a rule of the game: the records say when the rogations were held, not whether it rained "
                         "after them. If no rain comes, the drought arrives just as if you had waited."),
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
    """The warning (raise a dam, commission a plant, hold a rogation, wait; or rely on a plant already paid for) and the
    drought (the first available of: the plant holds and still covers the next one, the stored water holds, the plant
    holds for the last time, the rogation's rain came in time with RAIN_PCT % chance, it did not, ration the water)."""
    t = {k: v["en"] for k, v in summary["drought"]["texts"].items()}
    due = ev.due_in(DUE, COUNTDOWN)
    no_reserve, reserve = ev.equal(RESERVE, 0), ev.equal(RESERVE, 1)
    dam = ev.pay_choices(t["dam"], COSTS, conditions=(no_reserve,), ai_weight=AI_WEIGHTS["dam"],
                         extra_uniques=(due, ev.set_line(PROTECTED, 1)), effects=(t["dam_effect"],))
    plant = ev.pay_choices(t["plant"], PLANT_COSTS, first_era=PLANT_ERA, ai_weight=AI_WEIGHTS["plant"],
                           conditions=(no_reserve, ev.more_than("[Coastal] Cities", 0)),
                           extra_uniques=(due, ev.set_line(PROTECTED, 1), ev.set_line(RESERVE, 1)),
                           effects=(t["plant_effect"],))
    rogation = ev.pay_choices(t["rogation"], ROGATION_COSTS, stat="Culture", conditions=(no_reserve,),
                              ai_weight=AI_WEIGHTS["rogation"],
                              extra_uniques=(due, ev.set_line(ROGATION, 1)),
                              effects=(t["rogation_spend"], t["rogation_rain"]))
    wait = ev.free_choice(t["wait"], (ev.only_available(no_reserve), due), effects=(t["wait_effect"],))
    trust = ev.free_choice(t["trust"], (ev.only_available(reserve), due), effects=(t["trust_effect"],))
    clear = (ev.set_line(DUE, 0), ev.set_line(ROGATION, 0))  # every drought choice ends the chain's state
    held_rogation = ev.equal(ROGATION, 1)
    plant_first = ev.free_choice(t["plant_first"], (ev.only_available(ev.equal(PROTECTED, 1), reserve),
                                                    ev.set_line(PROTECTED, 0), *clear), effects=(t["plant_first_effect"],))
    held = ev.free_choice(t["held"], (ev.only_available(ev.equal(PROTECTED, 1)), ev.set_line(PROTECTED, 0), *clear),
                          effects=(t["held_effect"],))
    plant_held = ev.free_choice(t["plant_held"], (ev.only_available(reserve), ev.set_line(RESERVE, 0), *clear),
                                effects=(t["plant_held_effect"],))
    rain = ev.free_choice(t["rain"], (ev.only_available(held_rogation, f"<with [{RAIN_PCT}]% chance>"), *clear),
                          effects=(t["rain_effect"],))
    dry = ev.free_choice(t["dry"], (ev.only_available(held_rogation), *penalty(), *clear),
                         effects=(t["dry_effect"], t["hit_effect"]))
    hit = ev.free_choice(t["hit"], (*penalty(), *clear), effects=(t["hit_effect"],))
    return [{"name": WARNING, "presentation": "Alert", "text": t["event"],
             "choices": [*dam, *plant, *rogation, wait, trust]},
            {"name": DROUGHT, "presentation": "Alert", "text": t["drought_event"], "uniques": [ev.FIRST_CHOICE],
             "choices": [plant_first, held, plant_held, rain, dry, hit]}]


def penalty() -> tuple[str, str]:
    """A drought nobody prepared for, or whose rogation brought no rain: less food for a while, and no warning until it
    ends (lock_conditions)."""
    return (f"[{PENALTY_PCT}]% [Food] [in all cities] <for [{PENALTY_TURNS}] turns> {ev.HIDDEN}",
            ev.set_line(OVER, f"[turns] + {PENALTY_TURNS}"))


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("drought",)


def pedia(summary: dict) -> list[str]:
    texts = summary["drought"]["texts"]
    return [texts["pedia"]["en"], texts["pedia_rogation"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(r) for r in (DUE, OVER, PROTECTED, RESERVE, ROGATION)]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's drought: weights within 0 and SCALE, Spain's rate under a half (the popup's «one year in n»), the
    bands cover every per mille; the rogation has records in Spain, and every EXCLUDE entry still falls in Spain (else
    it can go). Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    d = json.loads(path.read_text())["summary"].get("drought")
    if d is None:
        return [("FAIL", "unciv.json: no summary.drought")]
    w = weights(d)
    if bad := {b: v for b, v in w.items() if not 0 <= v <= SCALE}:
        return [("FAIL", f"unciv.json drought: weights outside 0-{SCALE}: {bad}")]
    out = [("PASS", f"unciv.json drought: {d['units']} units over {d['years']} hydrological years, Spain "
                    f"{d['spain_rate']:.1%} a year (one in {d['one_in']}); weights {w}; {len(bands())} chance bands; "
                    f"{d['no_unit_tiles']} Spanish land tiles without a unit take Spain's mean")]
    r = d.get("rogation")
    if not r or not r["records"]:
        return out + [("FAIL", "unciv.json drought: no INPRO rogation in Spain")]
    out.append(("PASS", f"unciv.json drought rogation: {r['records']} INPRO records in Spain at {r['places']} places, "
                        f"{r['first_year']}-{r['last_year']}; {r['outside']} outside Spain, excluded {r['excluded']}; "
                        f"rain {r['rain_pct']} %"))
    return out + [("WARN", f"unciv.json drought rogation: EXCLUDE {name!r} no longer falls in Spain; the entry can go")
                  for name in EXCLUDE if not r["excluded"].get(name)]
