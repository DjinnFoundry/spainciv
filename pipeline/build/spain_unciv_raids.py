"""Raiders on the coast: an Unciv event that can put corsairs ashore in a Mediterranean civilization, and the tile
improvement that warns of them, «Torre almenara» / "Coastal watchtower" (DECISIONS A233-A235, E534, E535).
spain_unciv.py measures it (summary) into unciv.json's summary.coast_raids from the `_torres` interim
(spain_torres.py); pipeline/play.py writes Events.json, GlobalUniques.json, TileImprovements.json, the tag on the
nations, the icon and the Spanish from that summary. No build(): a helper of spain_unciv, like spain_unciv_fire.

What is data and what is convention:
* Data (Wikidata, CC0, through spain_torres): the watchtowers 5 km or less from the sea, the share of them that are
  Bien de Interés Cultural, the usual distance between neighbouring towers, where they stand (almost all on the
  Mediterranean, the Balearics and the Gulf of Cádiz: the gate below) and the corsair raids Wikidata records, which
  give the event its words and never its rates.
* Conventions: the raid's window (MEDIEVAL to before INDUSTRIAL), its frequency (RAIDS_PER_TURN over the whole
  Mediterranean shore, shared by the Coastal tiles each civilization owns, checked every CHECK_TURNS turns), the
  ransom (RANSOM_COSTS gold), the harvest lost when warned (FOOD_PCT food for FOOD_TURNS turns in the coastal cities),
  the people lost when not (POP in each coastal city; Unciv never takes a city below 1), the AI's leaning to pay
  (AI_PAY_WEIGHT_PCT) and the improvement's technology and culture.

The gate (E534): Unciv cannot tell one sea from another on a tile, so the raid is for the civilizations tagged
NATION_TAG, the communities with a Mediterranean shore (MEDITERRANEAN); summary() fails unless nearly all coastal
towers stand in them (MED_SHARE_MIN). Only those civilizations can build the Coastal watchtower too: elsewhere it
would be culture for nothing. The warning: a civilization with at least one unpillaged Coastal watchtower per coastal
city gets the warned choice only; any other gets the ransom (while it can pay) and refusing it.

Unciv 5.0.1 (core/src/com/unciv): `Owned [Coastal] Tiles` counts owned land tiles next to a Coast tile
(Tile.isAdjacentToCoast); `Owned [Coastal watchtower] Tiles` the tiles with that improvement unpillaged
(Tile.matchesSingleFilter); `[Coastal] Cities` the coastal cities (City.matchesFilter); a nation's unique with no
type is a tag (Nation.matchesFilter → hasTagUnique), and `<hidden from users>` keeps it off the nation's page; an
improvement's `Only available` with `<for [...] Civilizations>` keeps it from every other civilization
(TileImprovementFunctions).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..core.lang import Text, and_list, pick, tr
from ..sources.es.provinces import COMMUNITY_NAMES
from . import game_copy as copy
from . import spain_unciv_fire as fire
from . import unciv
from . import unciv_events as ev
from .spain_torres import sack_title
from .texts_es import date_text

EVENT = "Raiders on the coast"  # the event's name in Events.json
IMPROVEMENT = "Coastal watchtower"  # the improvement's name in TileImprovements.json
NATION_TAG = "Mediterranean shore"  # the tag unique of the nations the raid can reach
CHECK_TURNS = 10  # turns between checks
RAIDS_PER_TURN = 0.25  # raids a turn over the whole Mediterranean shore, shared by its Coastal tiles (convention)
MEDIEVAL, INDUSTRIAL = "Medieval era", "Industrial era"  # the window: from the first, before the second
# the ransom: the fire brigades' price for the eras of the window
RANSOM_COSTS = tuple(c for c in fire.COSTS if c[0] == MEDIEVAL and c[1] == INDUSTRIAL)
FOOD_PCT = -25  # food in the coastal cities when warned in time (the harvest burns)
FOOD_TURNS = 5
POP = -1  # population in each coastal city when the ransom is not paid
AI_PAY_WEIGHT_PCT = fire.AI_PAY_WEIGHT_PCT  # AI civilizations lean to pay as they do for the brigades
TECH = "Engineering"  # the Fort's technology
CULTURE = 1
TURNS_TO_BUILD = 5
MEDITERRANEAN = ("01", "04", "09", "10", "14")  # Andalucía, Illes Balears, Cataluña, Comunitat Valenciana, Murcia
MED_SHARE_MIN = 0.95  # summary() fails if fewer of the coastal towers stand in MEDITERRANEAN
COASTAL = "Owned [Coastal] Tiles"
TOWERS = f"Owned [{IMPROVEMENT}] Tiles"
ONLY_TAGGED = f"<for [{NATION_TAG}] Civilizations>"
COASTAL_CITIES = "[Coastal] Cities"
WARNED = ev.more_than(TOWERS, f"[{COASTAL_CITIES}] - 1")  # at least one tower per coastal city
UNWARNED = f"<when number of [{TOWERS}] is less than [{COASTAL_CITIES}]>"
DLE = "https://dle.rae.es/almenara"
WIKIDATA = "https://www.wikidata.org/wiki/Q947103"
# Unciv 5.0.1's base improvements (Civ V - Gods & Kings/TileImprovements.json): a mod improvement with one of these
# names would replace it.
BASE_IMPROVEMENTS = frozenset({
    "Farm", "Lumber mill", "Mine", "Trading post", "Camp", "Oil well", "Offshore Platform", "Pasture", "Plantation",
    "Quarry", "Fishing Boats", "Fort", "Road", "Railroad", "Remove Forest", "Remove Jungle", "Remove Fallout",
    "Remove Marsh", "Remove Road", "Remove Railroad", "Cancel improvement order", "Repair", "Academy", "Landmark",
    "Manufactory", "Customs house", "Holy site", "Citadel", "Moai", "Terrace farm", "Polder", "Ancient ruins",
    "City ruins", "City center", "Barbarian encampment"})

# The game's texts (E364-E366): English is the json's text and the key of its Spanish line. The popup carries one
# rounded number; the Civilopedia one rounded figure a line (A128, A129); the exact figures go to the jugar page's fold.
TEXTS = {
    "name": tr("Desembarco en la costa", EVENT),
    "event": tr("Al amanecer hay velas que nadie esperaba frente a la playa y una galeota ya ha echado gente a tierra. "
                "Wikidata recoge {sacks} saqueos de corsarios en la costa de España.",
                "At dawn there are sails nobody expected off the beach, and a galliot has already put men ashore. "
                "Wikidata records {sacks} corsair raids on Spain's coast."),
    "warned": tr("La almenara dio la alarma y todos corrieron tras los muros",
                 "The beacon gave the alarm and everyone ran behind the walls"),
    "warned_effect": tr("Los corsarios queman lo que hay en el campo: tus ciudades de la costa tienen {food} % de comida "
                        "durante {turns} turnos.",
                        "The corsairs burn what is in the fields: your coastal cities get {food}% food for {turns} "
                        "turns."),
    "pay": tr("Pagar el rescate de los cautivos", "Pay the captives' ransom"),
    "pay_effect": tr("Los cautivos vuelven a casa.", "The captives come home."),
    "keep": tr("No pagar", "Refuse to pay"),
    "keep_effect": tr("Cada ciudad de la costa pierde {pop} de población.", "Each coastal city loses {pop} population."),
    "pedia": tr("Desembarco en la costa: desde la Edad Media y hasta la Edad Industrial, cada {k} turnos pueden "
                "desembarcar corsarios en {places}, si tienen alguna ciudad en la costa, y es más probable cuanto más "
                "costa tienen.",
                "Raiders on the coast: from the Medieval era until the Industrial era, every {k} turns corsairs may "
                "land in {places}, if they have a coastal city, and the more coast they hold the likelier it is."),
}
# The improvement's name and Civilopedia lines, in order (jsons/TileImprovements.json, which writes its numbers as
# kept_numbers says, so its years stay years), and the link of some.
IMPROVEMENT_NAME = tr("Torre almenara", IMPROVEMENT)
IMPROVEMENT_TEXTS = {
    "improvement_warn": tr("Si tienes al menos una torre almenara por cada ciudad de la costa, el aviso llega a tiempo.",
                           "With at least one coastal watchtower for each coastal city, the warning comes in time."),
    "improvement_who": tr("Solo pueden construirla {places}, las comunidades a las que llega el desembarco.",
                          "Only {places} can build it, the communities the raid can reach."),
    "improvement_convention": tr("Frecuencia, alcance y efectos son una convención del juego.",
                                 "Frequency, reach and effects are a game convention."),
    "improvement_towers": tr("Wikidata sitúa {towers} torres de vigilancia a {km} km o menos del mar.",
                             "Wikidata places {towers} watchtowers {km} km or less from the sea."),
    "improvement_where": tr("Casi todas miran al Mediterráneo, a Baleares o al golfo de Cádiz.",
                            "Almost all of them face the Mediterranean, the Balearics or the Gulf of Cádiz."),
    "improvement_spacing": tr("Entre una torre y la más cercana suele haber {spacing} kilómetros.",
                              "From one tower to the nearest there are usually {spacing} kilometres."),
    "improvement_sacks": tr("El saqueo más antiguo que recoge es “{first}”, en {first_year}; el último, “{last}”, en "
                            "{last_year}.",
                            "The oldest raid it records is “{first}”, in {first_year}; the latest, “{last}”, in "
                            "{last_year}."),
    "improvement_almenara": tr("Almenara: “fuego que se hacía en las atalayas o torres para dar aviso de algo, como de "
                               "tropas enemigas o de la llegada de embarcaciones” (Diccionario de la lengua española).",
                               "Almenara, in the Spanish Academy's dictionary: a fire lit on watchtowers or towers to "
                               "warn of something, such as enemy troops or ships arriving."),
    "improvement_culture": tr("{bic} de las torres de la costa son Bien de Interés Cultural: por eso da cultura; "
                              "tecnología y efecto son una convención.",
                              "{bic} of the coastal towers are Bienes de Interés Cultural: that is why it gives "
                              "culture; technology and effect are a convention."),
    "improvement_source": tr("Fuente: Wikidata (CC0), consulta del {date}.", "Source: Wikidata (CC0), queried on {date}."),
}
LINKS = {"improvement_almenara": DLE, "improvement_source": WIKIDATA}


def coastal_tiles(grid: unciv.Grid, tiles: list[unciv.Tile]) -> list[int]:
    """The land tiles next to a Coast tile: Unciv's Coastal tile filter (Tile.isAdjacentToCoast)."""
    return [t for t, tile in enumerate(tiles)
            if tile.is_land and any(tiles[n].base == "Coast" for n in grid.neighbours(t).values())]


def summary(torres: dict, grid: unciv.Grid, tiles: list[unciv.Tile], of_tile: dict[int, str]) -> dict:
    """unciv.json's summary.coast_raids from the `_torres` interim and the map: M, the Coastal tiles of the
    MEDITERRANEAN communities at the start (`of_tile`: tile → community code), the figures for the Civilopedia and
    the texts."""
    f, sacks = torres["figures"], torres["sacks"]
    med = sum(f["by_community"].get(c, 0) for c in MEDITERRANEAN)
    share = med / f["n_coastal"]
    if share < MED_SHARE_MIN:
        raise RuntimeError(f"only {share:.1%} of the coastal towers stand in {MEDITERRANEAN}: the gate and the "
                           "Civilopedia's «almost all» need another look")
    m = sum(1 for t in coastal_tiles(grid, tiles) if of_tile.get(t) in MEDITERRANEAN)
    first, last = sack_title(sacks[0]), sack_title(sacks[-1])
    first_year, last_year = str(sacks[0]["year"]), str(sacks[-1]["year"])  # years, never with a thousands separator
    numbers = {
        "sacks": copy.approx_text(len(sacks)), "food": FOOD_PCT, "turns": FOOD_TURNS, "pop": -POP, "k": CHECK_TURNS,
        "places": and_list([COMMUNITY_NAMES[c] for c in MEDITERRANEAN]),
        "towers": in_both(lambda lang: copy.rounded(f["n_coastal"], lang)),
        "km": torres["rules"]["coast_km"],
        "spacing": in_both(lambda lang: copy.approx(f["median_spacing_km"], lang, near=copy.ROUND_TOLERANCE)),
        "first": first, "first_year": first_year, "last": last, "last_year": last_year,
        "bic": in_both(lambda lang: copy.rounded_pct(f["bic_share"], lang)).map(lambda s, _: s[:1].upper() + s[1:]),
        "date": date_text(date.fromisoformat(torres["retrieved"])),
    }
    return {
        "n_towers": f["n_coastal"], "n_placed": f["n_placed"], "coast_km": torres["rules"]["coast_km"],
        "sack_km": torres["rules"]["sack_km"], "bic_share": f["bic_share"], "median_spacing_km": f["median_spacing_km"],
        "sacks": {"n": len(sacks), "first": [first, sacks[0]["year"]], "last": [last, sacks[-1]["year"]]},
        "med_share": round(share, 3), "coastal_tiles_med": m, "check_turns": CHECK_TURNS,
        "raids_per_turn": RAIDS_PER_TURN, "ransom_costs": [list(c) for c in RANSOM_COSTS], "food_pct": FOOD_PCT,
        "food_turns": FOOD_TURNS, "pop": POP, "tech": TECH, "culture": CULTURE, "nations": list(MEDITERRANEAN),
        "retrieved": torres["retrieved"],
        "texts": {k: t.format(**numbers) for k, t in TEXTS.items()} | gold_texts(),
        "improvement": {"name": IMPROVEMENT_NAME, "pedia": [t.format(**numbers) for t in IMPROVEMENT_TEXTS.values()]},
    }


def in_both(text_in) -> Text:
    """`text_in(lang)` in Spanish and English."""
    return tr(text_in("es"), text_in("en"))


def gold_texts() -> dict:
    """The ransom's gold lines (game_copy.gold_texts)."""
    return copy.gold_texts("pay", (gold for _, _, gold in RANSOM_COSTS), copy.pay_text)


def chance(x: int, m: int) -> int:
    """The check's chance in whole percent for a civilization owning x Coastal tiles, M those of the whole shore."""
    return ev.share_chance(x, m, CHECK_TURNS, RAIDS_PER_TURN)


def bands(m: int) -> list[tuple[int, int, int | None]]:
    """(chance %, fewest Coastal tiles, most) of each whole percent; the last band holds for every larger count."""
    return ev.chance_bands(lambda x: chance(x, m), range(m + 1))


def triggers(s: dict) -> list[str]:
    """The hidden Global lines: every CHECK_TURNS turns, for the tagged civilizations with a coastal city, inside the
    window, one line per percent of chance on their Coastal tiles."""
    window = ev.era_conditions(MEDIEVAL, INDUSTRIAL) + " " + ev.more_than(COASTAL_CITIES, 0)
    return ev.band_triggers(EVENT, COASTAL, bands(s["coastal_tiles_med"]), CHECK_TURNS,
                            civs=ONLY_TAGGED, extra=window)


def events_json(s: dict) -> list[dict]:
    """jsons/Events.json's raid: the warned choice, or the ransom (one per era span, while it can be paid) and
    refusing it. The two sets exclude each other (WARNED, UNWARNED), so a civilization always sees one of them."""
    t = {k: v["en"] for k, v in s["texts"].items()}
    warned = ev.free_choice(t["warned"], (ev.only_available(WARNED),
                                          f"[{FOOD_PCT}]% [Food] [in all coastal cities] <for [{FOOD_TURNS}] turns> "
                                          f"{ev.HIDDEN}"), effects=(t["warned_effect"],))
    pay = ev.pay_choices(t["pay"], RANSOM_COSTS, ai_weight=AI_PAY_WEIGHT_PCT, conditions=(UNWARNED,),
                         effects=(t["pay_effect"],), first_era=MEDIEVAL, before_era=INDUSTRIAL)
    keep = ev.free_choice(t["keep"], (ev.only_available(UNWARNED), f"[{POP}] population [in all coastal cities] {ev.HIDDEN}"),
                          effects=(t["keep_effect"],))
    return [{"name": EVENT, "presentation": "Alert", "text": t["event"], "choices": [warned, *pay, keep]}]


def improvement_json(s: dict) -> dict:
    """The improvement's entry in jsons/TileImprovements.json (TileImprovement.kt fields): on Coastal land, only for
    the tagged civilizations (the others never see it offered), with Engineering, +CULTURE culture, never replaced by
    automated workers; its Civilopedia lines, two with a link."""
    links = {k: LINKS[key] for k, key in enumerate(IMPROVEMENT_TEXTS) if key in LINKS}
    return {"name": IMPROVEMENT, "terrainsCanBeBuiltOn": ["Land"], "turnsToBuild": TURNS_TO_BUILD,
            "techRequired": TECH, "culture": CULTURE,
            "uniques": ["Can only be built on [Coastal] tiles", ev.only_available(ONLY_TAGGED),
                        "Will not be replaced by automated units"],
            "civilopediaText": [{"text": pick(line, "en"), **({"link": links[k]} if k in links else {})}
                                for k, line in enumerate(s["improvement"]["pedia"])]}


def translations(s: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the improvement's name and Civilopedia lines (the event's go with its texts)."""
    i = s["improvement"]
    return [(pick(text, "en"), pick(text, lang)) for text in (i["name"], *i["pedia"])]


def nation_uniques(s: dict, code: str) -> tuple[str, ...]:
    """The tag a nation carries when the raid can reach it, hidden from its page."""
    return (f"{NATION_TAG} {ev.HIDDEN}",) if code in s["nations"] else ()


def icon_shapes() -> tuple[list, list]:
    """The improvement's icon in a 100 px square (y down), as (shapes, holes): a round tower wider at the foot, its
    parapet and a beacon fire on top, the door high up the wall open."""
    flame = [(50, 4), (57, 14), (62, 24), (60, 32), (54, 36), (46, 36), (40, 32), (38, 24), (43, 14)]
    parapet = [(28, 38), (72, 38), (72, 48), (28, 48)]
    body = [(34, 48), (66, 48), (72, 96), (28, 96)]
    door = [(45, 66), (55, 66), (55, 78), (45, 78)]
    return [flame, parapet, body], [door]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("coast_raids",)


def events(summary: dict) -> list[dict]:
    return events_json(summary["coast_raids"])


def global_uniques(summary: dict) -> list[str]:
    return triggers(summary["coast_raids"])


def pedia(summary: dict) -> list[str]:
    return [summary["coast_raids"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return []  # the event keeps no state


def improvements(summary: dict) -> list[dict]:
    return [improvement_json(summary["coast_raids"])]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's raid: its towers nearly all on the Mediterranean shore; M above 0. Nothing without an Unciv
    map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    s = json.loads(path.read_text())["summary"].get("coast_raids")
    if not s:
        return [("FAIL", "unciv.json: no summary.coast_raids")]
    fails = []
    if s["med_share"] < MED_SHARE_MIN:
        fails.append(f"{s['med_share']:.1%} of the towers on the Mediterranean shore")
    if s["coastal_tiles_med"] <= 0:
        fails.append("no Coastal tiles on the Mediterranean shore")
    if fails:
        return [("FAIL", f"unciv.json coast raids: {'; '.join(fails)}")]
    m = s["coastal_tiles_med"]
    return [("PASS", f"unciv.json coast raids: {s['n_towers']} coastal towers, {s['med_share']:.1%} on the "
                     f"Mediterranean shore; M = {m} Coastal tiles, {len(bands(m))} chance bands, "
                     f"{chance(m, m)}% for all of it; {s['sacks']['n']} raids from {s['sacks']['first'][1]} to "
                     f"{s['sacks']['last'][1]}")]
