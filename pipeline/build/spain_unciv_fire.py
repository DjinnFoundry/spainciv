"""The fire season of the Unciv mod: an event that can put a great fire on a major civilization's land, where EFFIS
saw great fires burn in Spain, and the files that make it (Events.json, GlobalUniques.json and their Spanish).
spain_unciv.py measures it (season) into unciv.json's summary; pipeline/play.py writes the files from that summary.
No build(): it is a helper of spain_unciv, not a builder.

What is data and what is convention (DECISIONS E95):
* Data (EFFIS 2016-2025, CC BY 4.0): each fire of GREAT_FIRE_HA or more is shared among the 25 km tiles its perimeter
  covers (spain_daily.burnt_cells on the map's fine hexes, each hex in the tile that holds its centre). Over Spain's
  land tiles that gives each class of tile, as Unciv's tile filters count them (CLASSES), its great fires per tile per
  season, λ, and its share of Spain's great fires, s = λ / Σ λ·N; the weight is s in UNIT parts.
* Conventions: a turn is one fire season; each season Spain's great fire lands on a civilization with the share of
  Spain it owns, P = Σ s·owned (all of Spain: one a season, against EFFIS's fires_per_season); the check runs every
  CHECK_TURNS turns with 1 - (1 - P)^CHECK_TURNS; brigades cost COSTS gold by era; letting it burn costs PENALTY_PCT %
  production for PENALTY_TURNS turns. Land outside Spain has no EFFIS data and counts with Spain's rates for its class.

After the fire (DECISIONS E263): each fire choice makes AFTERMATH due the next turn, which offers replanting for
timber, replanting to protect the soil (both REPLANT_COSTS gold by era, one planting pending at a time) or letting
the land regrow; a planting brings FOREST REPLANT_TURNS turns later, timber for TIMBER_RETURN times its cost or
PROTECTIVE_HAPPINESS happiness in every city for FOREST_TURNS turns. Data (aftermath): over the seasons both EFFIS and
MITECO's planting statistics cover, the hectares of protective and productive planting against the hectares EFFIS
mapped burnt, and the timber share of that planting (the afforestation of farmland, planting on former crop land, is
left out of both); the AI picks each choice in those proportions (unciv_events.weights_for) when it can choose
freely. It compares totals: the statistic does not say where the planting was. Costs, delays and rewards are
conventions.

Unciv 5.0.1 (core/src/com/unciv): the event fires from Global uniques with <upon turn start> (TurnManager.startTurn);
<with [N]% chance> takes an integer, so the chance comes in bands of the countable expression, one Global unique per
percent (bands); <every [N] turns> is turns % N == 0 (Conditionals.kt); "is between" includes both ends.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..core.lang import tr
from ..sources.es.repoblaciones import PROVINCE_LIST
from . import unciv
from . import game_copy as copy
from . import unciv_events as ev
from .spain_daily import burnt_cells

EVENT = "Fire season"  # the event's name in Events.json, the key the Global uniques trigger
GREAT_FIRE_HA = 500  # MITECO's threshold for a gran incendio forestal (of forest land; EFFIS counts all land)
CHECK_TURNS = 5  # turns between checks
PENALTY_PCT = -25  # production in every city while the fire burns
PENALTY_TURNS = CHECK_TURNS  # as long as the gap between checks, so two penalties never add up
UNIT = 100_000  # Spain as a whole in the weights: the countable expression is P × UNIT
SUMMER = (6, 7, 8, 9)  # June to September
CLASSES = ("Mountain", "Hill", "Land")  # Unciv's tile filters: Mountain base terrain, Hill feature, any land
# (from era, before era, gold) of the brigades, all three times the game speed's gold cost modifier (Speeds.json).
COSTS = ((None, "Medieval era", 60), ("Medieval era", "Industrial era", 150), ("Industrial era", None, 400))
AI_PAY_WEIGHT_PCT = 100  # AI civs pick paying twice as often as letting it burn, when they can pay
AFTERMATH, FOREST = "After the fire", "The replanted forest"  # the follow-up events
# The chain's state, hidden stockpiles (unciv_events): the turn AFTERMATH is due, the turn FOREST is due and what the
# pending planting is for (KINDS).
AFTERMATH_DUE, REPLANT_DUE, REPLANT_KIND = "Fire aftermath due", "Replanting due", "Replanting kind"
KINDS = {"productive": 1, "protective": 2}
REPLANT_TURNS = 20  # convention: turns until a planting is a forest
REPLANT_COSTS = tuple((start, end, gold // 2) for start, end, gold in COSTS)  # convention: half the brigades
TIMBER_RETURN = 2  # convention: the timber sells for twice what planting costs in the current era
PROTECTIVE_HAPPINESS = 1  # convention: happiness in every city from a protective forest
FOREST_TURNS = REPLANT_TURNS  # convention: and for as many turns as it took to grow
WEIGHT_TOLERANCE = 0.01  # check: the AI's odds reproduce the data's shares within 1 point
# Empires to show the chance with, tiles by class: a new city on flat land, a small and a middling empire.
EXAMPLES = ({"Land": 7, "Hill": 0, "Mountain": 0}, {"Land": 24, "Hill": 6, "Mountain": 2},
            {"Land": 100, "Hill": 22, "Mountain": 8})


def tile_class(tile: unciv.Tile) -> str:
    """The class a land tile counts in: Mountain (base terrain), Hill (feature, wooded hills too) or plain Land."""
    return "Mountain" if tile.base == "Mountain" else "Hill" if "Hill" in tile.features else "Land"


def season(effis: dict, tiles: list[unciv.Tile], fine, proj) -> dict:
    """unciv.json's summary.fire_season from EFFIS's fires (load_interim("effis_incendios")) and the map's tiles
    (`fine` is world.json's HexGrid, `proj` the lon/lat → km projection)."""
    spanish = [t for t, tile in enumerate(tiles) if tile.is_land and tile.national]
    tiles_in = Counter(tile_class(tiles[t]) for t in spanish)
    if set(tiles_in) != set(CLASSES):
        raise RuntimeError(f"Spain's land tiles lack a class: {dict(tiles_in)}")
    class_of = {c: tile_class(tiles[t]) for t in spanish for c in tiles[t].cells}
    fires = effis["fires"]
    great = [f for f in fires if f["area_ha"] >= GREAT_FIRE_HA]
    shares = Counter()
    for fire in great:
        cells = burnt_cells([fire], proj, fine)
        total = sum(cells.values())
        for c, ha in cells.items():
            if c in class_of:
                shares[class_of[c]] += ha / total
    first, last = effis["years"]
    seasons = last - first + 1
    rate = {k: shares[k] / (seasons * tiles_in[k]) for k in CLASSES}  # great fires per tile per season
    per_season = sum(shares.values()) / seasons
    classes = [{"class": k, "tiles": tiles_in[k], "per_tile_season": round(rate[k], 4),
                "weight": round(UNIT * rate[k] / per_season)} for k in CLASSES]
    summer = sum(f["area_ha"] for f in fires if f["month"] in SUMMER) / sum(f["area_ha"] for f in fires)
    by_season = Counter(f["year"] for f in great)
    numbers = {"n": len(great), "ha": GREAT_FIRE_HA, "seasons": seasons,
               "times": rough_times(classes), "k": CHECK_TURNS, "per": copy.approx_text(len(great) / seasons),
               "penalty": PENALTY_PCT, "turns": PENALTY_TURNS}
    return {
        "threshold_ha": GREAT_FIRE_HA, "years": [first, last], "great_fires": len(great),
        "per_season": [by_season[y] for y in range(first, last + 1)],
        "on_spanish_tiles": round(sum(shares.values()), 1), "summer_share": round(summer, 3), "seasons": seasons,
        "fires_per_season": round(per_season, 1), "classes": classes, "unit": UNIT,
        "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | season_gold_texts(),
    }


def season_gold_texts() -> dict:
    """The fire season's gold lines (game_copy.gold_texts): the brigades' cost in each era."""
    return copy.gold_texts("pay", (gold for _, _, gold in COSTS), copy.pay_text)


def rough_times(classes: list[dict]) -> int:
    """How many times as many great fires a hill or mountain tile has as any other land tile, rounded."""
    by = {c["class"]: c for c in classes}
    rough = [by[k] for k in ("Hill", "Mountain")]
    per_tile = sum(c["per_tile_season"] * c["tiles"] for c in rough) / sum(c["tiles"] for c in rough)
    return round(per_tile / by["Land"]["per_tile_season"])


# The game's texts (DECISIONS E364-E366): English is Events.json's text and the key of its Spanish line (translations).
# The popup carries one rounded number (game_copy); the exact figures and their source go to the Civilopedia line
# (pedia), the README and the jugar page. Text.format writes numbers as each language does (104,896 / 104.896).
TEXTS = {
    "name": tr("Temporada de incendios", EVENT),
    "event": tr("Huele a humo desde el amanecer y a mediodía la columna ya se ve desde la plaza: arde el monte. En "
                "España arden de media {per} grandes incendios al año.",
                "There has been a smell of smoke since dawn, and by noon the column can be seen from the square: the "
                "hills are on fire. Spain has {per} great fires a year on average."),
    "pay": tr("Enviar a las brigadas", "Send in the fire crews"),
    "pay_effect": tr("Las brigadas lo apagan antes de que haga más daño.",
                     "The crews put it out before it does more damage."),
    "burn": tr("Dejar que se apague solo", "Let it burn itself out"),
    "burn_effect": tr("No pagas nada, pero todas tus ciudades tienen {penalty} % de producción durante {turns} turnos.",
                      "It costs nothing, but all your cities get {penalty}% production for {turns} turns."),
    "pedia": tr("Temporada de incendios: cada {k} turnos puede declararse un gran incendio en tu territorio, más "
                "probable cuanto más territorio tienes, y en colinas y montañas unas {times} veces más por casilla que "
                "en el llano. Sale de los {n} incendios de {ha} ha o más que el EFFIS cartografió en España en {seasons} "
                "temporadas.",
                "Fire season: every {k} turns a great fire can break out on your land, more likely the more land you "
                "own, and about {times} times as likely per tile in hills and mountains as on flat land. It comes from "
                "the {n} fires of {ha} ha or more that EFFIS mapped in Spain in {seasons} seasons."),
}


def weights(summary: dict) -> dict[str, int]:
    """Class → weight, from unciv.json's summary.fire_season."""
    return {c["class"]: c["weight"] for c in summary["classes"]}


def owned(tiles_by_class: dict[str, int], w: dict[str, int]) -> int:
    """The countable expression's value for an empire with these land tiles by class."""
    return sum(w[k] * tiles_by_class.get(k, 0) for k in CLASSES)


def chance(x: int) -> int:
    """The check's chance in whole percent for a civilization whose land adds up to x (UNIT is all of Spain)."""
    p_season = min(x, UNIT) / UNIT
    return round(100 * (1 - (1 - p_season) ** CHECK_TURNS))


def bands(top: int = UNIT) -> list[tuple[int, int, int | None]]:
    """(chance %, lowest x, highest x) of each whole percent from 1 to 100, x being the countable expression (the
    last band has no top). x = 0 to the first band's start gives no chance and no line."""
    return ev.chance_bands(chance, range(top + 1))


def expression(w: dict[str, int]) -> str:
    """Unciv's countable for Σ weight × owned tiles: Land counts every land tile, so Hill and Mountain add the rest."""
    land = w["Land"]
    return (f"[Owned [Land] Tiles] * {land} + [Owned [Hill] Tiles] * {w['Hill'] - land}"
            f" + [Owned [Mountain] Tiles] * {w['Mountain'] - land}")


def global_uniques_json(summary: dict) -> dict:
    """jsons/GlobalUniques.json: one hidden line per percent of chance, and the rule in a line of Civilopedia text."""
    expr = expression(weights(summary))
    lines = []
    for p, lo, hi in bands():
        lines.append(f"Triggers a [{EVENT}] event <upon turn start> <every [{CHECK_TURNS}] turns> {ev.MAJOR} "
                     f"<with [{p}]% chance> {ev.band_condition(expr, lo, hi)} {ev.HIDDEN}")
    return {"name": "Global Uniques", "uniques": lines, "civilopediaText": [{"text": summary["texts"]["pedia"]["en"]}]}


def events_json(summary: dict) -> list[dict]:
    """jsons/Events.json's fire season, with one brigades choice per era span and letting it burn; either makes
    AFTERMATH due the next turn.

    A choice is offered only while its conditions hold, so a civilization with too little gold only sees "let it
    burn". The gold bound is the cost itself, both times the game speed (Conditionals.checkResourceOrStatAmount and
    OneTimeGainStat use the same gold cost modifier): "more than cost" never lets the treasury go below zero."""
    texts = {k: t["en"] for k, t in summary["texts"].items()}
    after = ev.due_in(AFTERMATH_DUE, 1)
    pay = ev.pay_choices(texts["pay"], COSTS, extra_uniques=(after,), ai_weight=AI_PAY_WEIGHT_PCT,
                         effects=(texts["pay_effect"],))
    burn = ev.free_choice(texts["burn"], (f"[{PENALTY_PCT}]% [Production] [in all cities] <for [{PENALTY_TURNS}] turns> "
                                          f"{ev.HIDDEN}", after), effects=(texts["burn_effect"],))
    return [{"name": EVENT, "presentation": "Alert", "text": texts["event"], "choices": [*pay, burn]}]


# --- after the fire -----------------------------------------------------------------------------------------------------


def aftermath(effis: dict, repoblaciones: dict) -> dict:
    """unciv.json's summary.fire_aftermath from EFFIS's fires (load_interim("effis_incendios")) and MITECO's planting
    (load_interim("miteco_repoblaciones")), over the years both cover."""
    burnt = Counter()
    for f in effis["fires"]:
        burnt[f["year"]] += f["area_ha"]
    first, last = effis["years"]
    planted = repoblaciones["years"]
    years = [y for y in range(first, last + 1) if str(y) in planted]
    if not years or years != list(range(years[0], years[-1] + 1)):
        raise RuntimeError(f"EFFIS {first}-{last} and MITECO {sorted(planted)} share no run of years")
    rows = [{"year": y, "burnt_ha": round(burnt[y]),
             **{k: planted[str(y)][k] for k in ("total_ha", "protective_ha", "productive_ha", "farmland_ha",
                                                "unreported", "no_split")},
             "provinces_with_figure": len(PROVINCE_LIST) - len(planted[str(y)]["unreported_provinces"]),
             **({"rows_minus_total": planted[str(y)]["rows_minus_total"]} if "rows_minus_total" in planted[str(y)] else {})}
            for y in years]
    if any(r["protective_ha"] is None or r["productive_ha"] is None for r in rows):
        raise RuntimeError("MITECO: a year without protective or productive planting")
    total = lambda k: sum(r[k] or 0 for r in rows)
    burnt_ha, protective, productive = total("burnt_ha"), total("protective_ha"), total("productive_ha")
    replanted = protective + productive  # the base of both shares: farmland afforestation is not replanting
    share, timber = replanted / burnt_ha, productive / replanted
    odds = {"natural": 1 - share, "productive": share * timber, "protective": share * (1 - timber)}
    n = len(years)
    numbers = {"seasons": n, "burnt": round(burnt_ha / n), "planted": round(replanted / n), "timber": round(100 * timber), "turns": REPLANT_TURNS, "forest": FOREST_TURNS,
               "happy": PROTECTIVE_HAPPINESS, "return": RETURN_WORDS[TIMBER_RETURN],
               "every": copy.number_text(copy.one_in_count(share))}
    return {
        "years": [years[0], years[-1]], "planting_updated": repoblaciones["updated"], "burnt_ha": round(burnt_ha),
        "provinces": len(PROVINCE_LIST),
        "replanted_ha": round(replanted),
        "protective_ha": round(protective), "productive_ha": round(productive), "farmland_ha": round(total("farmland_ha")),
        "per_season_burnt": round(burnt_ha / n), "per_year_replanted": round(replanted / n),
        "share_replanted": round(share, 3), "share_productive": round(timber, 3),
        "odds": {k: round(v, 4) for k, v in odds.items()}, "ai_weights": ev.weights_for(odds), "by_year": rows,
        "texts": {key: text.format(**numbers) for key, text in AFTERMATH_TEXTS.items()} | aftermath_gold_texts(),
    }


def aftermath_gold_texts() -> dict:
    """The aftermath's gold lines (game_copy.gold_texts): a planting's cost and the timber's price in each era."""
    return (copy.gold_texts("pay", (gold for _, _, gold in REPLANT_COSTS), copy.pay_text)
            | copy.gold_texts("gain", (TIMBER_RETURN * gold for _, _, gold in REPLANT_COSTS), copy.gain_text))


RETURN_WORDS = {2: tr("el doble", "twice")}  # TIMBER_RETURN as the texts say it
AFTERMATH_TEXTS = {
    "name": tr("Después del incendio", AFTERMATH),
    "event": tr("El fuego se ha apagado y queda una ladera negra; los vecinos quieren saber qué vas a hacer con ella. "
                "En España, por cada {every} hectáreas que arden se repuebla más o menos una, aunque no siempre en el "
                "mismo sitio.",
                "The fire is out and a blackened hillside is left; people want to know what you will do with it. In "
                "Spain, for every {every} hectares that burn, roughly one is replanted, though not always in the same "
                "place."),
    "productive": tr("Repoblar para madera", "Replant for timber"),
    "productive_effect": tr("En {turns} turnos el monte habrá crecido y venderás la madera por {return} de lo que "
                            "cueste repoblar entonces.",
                            "In {turns} turns the forest will have grown and you will sell the timber for {return} "
                            "what replanting costs by then."),
    "protective": tr("Repoblar para sujetar el suelo", "Replant to hold the soil"),
    "protective_effect": tr("En {turns} turnos el monte habrá crecido y dará +{happy} de felicidad en todas tus "
                            "ciudades durante {forest} turnos.",
                            "In {turns} turns the forest will have grown, giving +{happy} happiness in all your cities "
                            "for {forest} turns."),
    "natural": tr("Dejar que el monte se recupere solo", "Let the land recover on its own"),
    "natural_effect": tr("No pagas nada y no recibes nada a cambio.", "It costs nothing and gives nothing back."),
    "forest_name": tr("El monte repoblado", FOREST),
    "forest_event": tr("El monte que repoblaste tras el incendio ya ha crecido: vuelve a haber sombra donde todo era "
                       "ceniza.",
                       "The forest you planted after the fire has grown: there is shade again where there was only "
                       "ash."),
    "cut": tr("Cortar la madera", "Fell the timber"),
    "enjoy": tr("Dejar el bosque en pie", "Leave the forest standing"),
    "enjoy_effect": tr("+{happy} de felicidad en todas tus ciudades durante {forest} turnos.",
                       "+{happy} happiness in all your cities for {forest} turns."),
    "pedia": tr("Después del incendio: el turno siguiente a un gran incendio puedes repoblar para madera o para "
                "sujetar el suelo, o dejar que el monte se recupere solo; lo repoblado crece en {turns} turnos. En las "
                "{seasons} temporadas que cubren a la vez el EFFIS y la estadística forestal del Ministerio, el EFFIS "
                "cartografió unas {burnt} ha quemadas por temporada (incendios de unas 30 ha o más en cualquier suelo) "
                "y las comunidades autónomas declararon unas {planted} ha de repoblación protectora o productora al "
                "año, el {timber} % para madera; es una comparación de totales, no lo que se repobló en lo quemado. "
                "Cuando puede elegir con libertad, la IA elige cada opción en esa proporción.",
                "After the fire: the turn after a great fire you can replant for timber or to hold the soil, or let "
                "the land recover on its own; a planting grows in {turns} turns. In the {seasons} seasons that both "
                "EFFIS and the Ministry's forest statistics cover, EFFIS mapped about {burnt} ha burnt a season (fires "
                "of about 30 ha or more on any land) and the autonomous communities reported about {planted} ha of "
                "protective or productive planting a year, {timber}% of it for timber; that compares totals, not what "
                "was planted on burnt land. When it can choose freely, the AI picks each option in that proportion."),
}


def aftermath_events_json(a: dict) -> list[dict]:
    """jsons/Events.json's AFTERMATH and FOREST, from unciv.json's summary.fire_aftermath.

    AFTERMATH: two plantings, each one choice per era span (unciv_events.pay_choices) offered only while no planting
    is pending, and letting the land regrow, always offered; every choice clears AFTERMATH_DUE. FOREST offers only its
    first available choice: the timber (a productive planting, in the current era's span) or else the forest's
    happiness; both clear the planting."""
    t, w = {k: v["en"] for k, v in a["texts"].items()}, a["ai_weights"]
    clear = ev.set_line(AFTERMATH_DUE, 0)

    def plant(kind: str) -> list[dict]:
        return ev.pay_choices(t[kind], REPLANT_COSTS, ai_weight=w[kind], conditions=(ev.equal(REPLANT_DUE, 0),),
                              extra_uniques=(ev.due_in(REPLANT_DUE, REPLANT_TURNS), ev.set_line(REPLANT_KIND, KINDS[kind]),
                                             clear), effects=(t[f"{kind}_effect"],))

    natural = ev.free_choice(t["natural"], (*([ev.weight_line(w["natural"])] if w["natural"] else []), clear),
                             effects=(t["natural_effect"],))
    cleared = (ev.set_line(REPLANT_DUE, 0), ev.set_line(REPLANT_KIND, 0))
    cut = [ev.free_choice(t["cut"], (f"Gain [{TIMBER_RETURN * gold}] [Gold] {ev.SPEED} {ev.HIDDEN}",
                                     ev.only_available(ev.equal(REPLANT_KIND, KINDS["productive"])
                                                       + ev.era_conditions(start, end)), *cleared),
                          effects=(t[f"gain_{TIMBER_RETURN * gold}"],))
           for start, end, gold in REPLANT_COSTS]
    enjoy = ev.free_choice(t["enjoy"], (f"[+{PROTECTIVE_HAPPINESS} Happiness] [in all cities] <for [{FOREST_TURNS}] turns> "
                                        f"{ev.HIDDEN}", *cleared), effects=(t["enjoy_effect"],))
    return [{"name": AFTERMATH, "presentation": "Alert", "text": t["event"],
             "choices": [*plant("productive"), *plant("protective"), natural]},
            {"name": FOREST, "presentation": "Alert", "text": t["forest_event"], "uniques": [ev.FIRST_CHOICE],
             "choices": [*cut, enjoy]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("fire_season", "fire_aftermath")


def events(summary: dict) -> list[dict]:
    return events_json(summary["fire_season"]) + aftermath_events_json(summary["fire_aftermath"])


def global_uniques(summary: dict) -> list[str]:
    return [*global_uniques_json(summary["fire_season"])["uniques"], ev.due_trigger(AFTERMATH, AFTERMATH_DUE),
            ev.due_trigger(FOREST, REPLANT_DUE)]


def pedia(summary: dict) -> list[str]:
    return [summary[k]["texts"]["pedia"]["en"] for k in TEXT_KEYS]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(r) for r in (AFTERMATH_DUE, REPLANT_DUE, REPLANT_KIND)]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's fire season: the class weights over Spain add up to UNIT within 1 %; its aftermath: the AI's odds
    reproduce the data's shares within WEIGHT_TOLERANCE, and the communities without a planting figure are listed.
    Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    summary = json.loads(path.read_text())["summary"]
    return season_check(summary.get("fire_season")) + aftermath_check(summary.get("fire_aftermath"))


def season_check(fire: dict | None) -> list[tuple[str, str]]:
    if fire is None:
        return [("FAIL", "unciv.json: no summary.fire_season")]
    total = sum(c["weight"] * c["tiles"] for c in fire["classes"])
    w = ", ".join(f"{c['class']} {c['weight']}" for c in fire["classes"])
    off = 1 - fire["on_spanish_tiles"] / fire["great_fires"]  # islands without a land tile, coastal hexes at sea
    if abs(total - fire["unit"]) > fire["unit"] / 100:
        return [("FAIL", f"unciv.json fire season: weights over Spain add up to {total}, not {fire['unit']} ({w})")]
    return [("PASS", f"unciv.json fire season: {fire['great_fires']} fires of {fire['threshold_ha']} ha or more, "
                     f"{fire['fires_per_season']} a season on Spanish tiles ({off:.1%} off them); weights {w} "
                     f"(Spain {total}); {len(bands())} chance bands")]


def aftermath_check(a: dict | None) -> list[tuple[str, str]]:
    if a is None:
        return [("FAIL", "unciv.json: no summary.fire_aftermath")]
    got = ev.ai_probabilities(a["ai_weights"])
    off = {k: round(got[k] - p, 4) for k, p in a["odds"].items() if abs(got[k] - p) > WEIGHT_TOLERANCE}
    if off:
        return [("FAIL", f"unciv.json fire aftermath: the AI weights {a['ai_weights']} miss the data's odds by {off}")]
    first, last = a["years"]
    out = [("PASS", f"unciv.json fire aftermath {first}-{last}: {a['replanted_ha']} ha of protective and productive "
                    f"planting against {a['burnt_ha']} ha burnt ({a['share_replanted']:.1%}), {a['share_productive']:.1%} "
                    f"of it for timber; AI weights {a['ai_weights']}")]
    for key, what in (("unreported", "without a planting figure"), ("no_split", "without first and second planting")):
        gaps = {r["year"]: r[key] for r in a["by_year"] if r[key]}
        if gaps:
            out.append(("NOTE", f"unciv.json fire aftermath: communities (INE codes) {what}: "
                                + "; ".join(f"{y} {', '.join(c)}" for y, c in gaps.items())))
    return out
