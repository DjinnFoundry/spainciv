"""The earthquake of the Unciv mod, «Tiembla la tierra» / "The earth shakes", and the building that spares a city its
penalty, «Construcción sismorresistente» / "Seismic-resistant Construction" (DECISIONS A312). spain_unciv.py writes
the figures into unciv.json's summary.earthquakes; pipeline/play.py writes the event (EVENT_FEATURES) and the building
(MOD_FEATURES). No build(): a helper of spain_unciv.

What is data and what is convention:
* Data (sismo.json, the IGN's seismic hazard map of 2016, spain_sismo): each community's mean peak ground acceleration
  (PGA, 475-year return period) over its land hexes, each hex in the community of its unit's province (`unit_of`,
  `units[].province`), against Spain's mean over every land hex. A hazard, not a frequency: the intensity-VII catalogue
  has too few quakes on land to tell communities apart, and the Civilopedia names one (Lorca, intensity VII) only as an
  example. Nothing here crosses the PGA with the age of the houses (A273) or names a building code (E572).
* Conventions (spain_unciv_alerts.Rule): every CHECK_TURNS turns the chance is BASE_PCT × the community's PGA ÷ Spain's,
  rounded and within [MIN, MAX]; every other major civilization takes BASE_PCT. Rebuilding quickly costs the fire
  brigades' price of the era and FAST_PCT % production for FAST_TURNS turns; rebuilding with what there is costs
  SLOW_PCT % for SLOW_TURNS turns. A city with the building loses nothing. No earthquake comes while a penalty runs. The
  building's technology (Steel), maintenance and cost (its column's) are conventions too.

Unciv 5.0.1: `<every [5] turns>` is ConditionalEveryTurns; `<in cities without a [building]>` is
ConditionalCityWithoutBuilding, checked on a city. A timed unique from an event choice skips its conditions when it is
added (Unique.conditionalsApply: isTimedTriggerable) and Civilization.getMatchingUniques reads the temporary uniques with
the city's context, so the penalty should only reach cities without the building; that was read in the source, not yet
played.
"""

from __future__ import annotations

from collections import defaultdict

from ..core.lang import Text, num, pick, tr
from ..sources.es.provinces import COMMUNITY_OF
from . import game_copy as copy
from . import spain_unciv_alerts as alerts
from . import unciv_events as ev
from .spain_unciv_fire import AI_PAY_WEIGHT_PCT, COSTS

EVENT = "The earth shakes"  # the event's name in Events.json
OVER = "Earthquake over"  # the turn the running penalty ends, a hidden stockpile
RULE = alerts.Rule(base=5, low=0, high=15)  # convention: in whole percent, each check
CHECK_TURNS = 5  # convention
FAST_PCT, FAST_TURNS = -10, 2  # convention: production in the cities without the building, after paying
SLOW_PCT, SLOW_TURNS = -25, 5  # convention: without paying
BUILDING = tr("Construcción sismorresistente", "Seismic-resistant Construction")
TECH = "Steel"  # Techs.json, column 6 (buildingCost 160)
TECH_NAME = tr("Acero", "Steel")  # Unciv's Spanish (Spanish.properties)
COST_STANDARD = 160  # the column's buildingCost: the building has no "cost" of its own
MAINTENANCE = 1
EXAMPLE_ID = "1060340"  # the quake the Civilopedia names: Lorca, 11 May 2011, intensity VII (IGN catalogue)
G_PCT = 1000 / 100  # sismo.json holds thousandths of g: this many make one percent of g


def mean_pga(doc: dict) -> tuple[dict[str, float], float]:
    """(community → mean PGA in thousandths of g over its land hexes, Spain's over every land hex)."""
    sums, counts = defaultdict(float), defaultdict(int)
    for cell, pga in enumerate(doc["pga"]):
        unit = doc["unit_of"][cell]
        if pga is None or unit is None:
            continue
        code = COMMUNITY_OF[doc["units"][unit]["province"]]
        sums[code] += pga
        counts[code] += 1
    return {c: sums[c] / counts[c] for c in sums}, sum(sums.values()) / sum(counts.values())


def g_pct(pga: float) -> int:
    """A PGA in thousandths of g as a whole percent of g (the Civilopedia's figure: no decimals in a mod text)."""
    return round(pga / G_PCT)


def summary(doc: dict, nations: list[dict]) -> dict:
    """unciv.json's summary.earthquakes from sismo.json and the mod's nations (spain_unciv.nations)."""
    values, spain = mean_pga(doc)
    comms = alerts.communities(nations, values, spain, RULE, "pga", 1)
    top = max((c for c in comms if c["pga"] is not None), key=lambda c: c["pga"])
    example = next(q for q in doc["quakes"] if q["id"] == EXAMPLE_ID)
    numbers = {"base": RULE.base, "high": RULE.high, "every": CHECK_TURNS, "fast": FAST_PCT, "fast_turns": FAST_TURNS,
               "slow": SLOW_PCT, "slow_turns": SLOW_TURNS, "intensity": example["int"]}
    return {"spain_pga": round(spain, 1), "every": CHECK_TURNS, "base": RULE.base, "min": RULE.low, "max": RULE.high,
            "penalties": {"fast": [FAST_PCT, FAST_TURNS], "slow": [SLOW_PCT, SLOW_TURNS]},
            "building": {"name": BUILDING, "tech": TECH, "maintenance": MAINTENANCE, "cost_standard": COST_STANDARD,
                         "pedia": building_pedia(spain, top)},
            "example": {"id": example["id"], "date": example["date"], "int": example["int"]},
            "communities": comms,
            "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | gold_texts()}


def gold_texts() -> dict:
    return copy.gold_texts("pay", [g for *_, g in COSTS], copy.pay_text)


TEXTS = {
    "name": tr("Tiembla la tierra", EVENT),
    "event": tr("Un terremoto sacude tu territorio y deja casas y talleres dañados.",
                "An earthquake shakes your land and leaves houses and workshops damaged."),
    "fast": tr("Reconstruir deprisa", "Rebuild quickly"),
    "fast_effect": tr("Las ciudades sin construcción sismorresistente tienen {fast} % de producción. Dura {fast_turns} "
                      "turnos.",
                      "Cities without seismic-resistant construction get {fast}% production. It lasts {fast_turns} "
                      "turns."),
    "slow": tr("Reconstruir con lo que hay", "Rebuild with what you have"),
    "slow_effect": tr("Las ciudades sin construcción sismorresistente tienen {slow} % de producción. Dura {slow_turns} "
                      "turnos.",
                      "Cities without seismic-resistant construction get {slow}% production. It lasts {slow_turns} "
                      "turns."),
    "pedia": tr("Terremoto: cada {every} turnos puede haber uno. La probabilidad de una comunidad autónoma es {base} % "
                "por la aceleración del suelo que el IGN calcula para su tierra frente a la de España, hasta {high} %; "
                "las demás civilizaciones llevan {base} %. Mide la sacudida que puede llegar, no cuántos terremotos hay: "
                "el de Lorca llegó a intensidad {intensity}. Las ciudades con construcción sismorresistente no pierden "
                "producción. La probabilidad, el precio y el castigo son una convención del juego. Mientras dura un "
                "castigo no llega otro terremoto.",
                "Earthquake: every {every} turns one can strike. An autonomous community's chance is {base}% times the "
                "ground acceleration the IGN computes for its land against Spain's, up to {high}%; every other "
                "civilization takes {base}%. It measures the shaking that can come, not how many earthquakes there are: "
                "the one in Lorca reached intensity {intensity}. Cities with seismic-resistant construction lose no "
                "production. The chance, the price and the penalty are a convention of the game. While a penalty runs, "
                "no other earthquake comes."),
    "source": tr("Fuente: Instituto Geográfico Nacional, mapa de peligrosidad sísmica y catálogo de terremotos.",
                 "Source: Spain's National Geographic Institute (IGN), seismic hazard map and earthquake catalogue."),
}


def building_pedia(spain: float, top: dict) -> list[Text]:
    """The building's Civilopedia lines: what it does, one figure a line (A128), the convention and the source."""
    return [
        tr("Edificios pensados para aguantar un terremoto: cuando tiembla la tierra, la ciudad no pierde producción.",
           "Buildings designed to withstand an earthquake: when the earth shakes, the city loses no production."),
        tr("El IGN calcula la aceleración del suelo que se alcanza de media una vez cada 475 años.",
           "The IGN computes the ground acceleration reached on average once every 475 years."),
        tr("En España es el {p} % de la gravedad.", "In Spain it is {p}% of gravity.").format(p=g_pct(spain)),
        tr("En {name}, la comunidad con la cifra más alta, el {p} %.",
           "In {name}, the community with the highest figure, {p}%.").format(
            name=top["name"], p=g_pct(top["pga"])),
        tr("Que la ciudad no pierda nada, la tecnología y el coste son una convención del juego: el mapa no sabe cómo "
           "está hecha cada casa.",
           "The city losing nothing, the technology and the cost are a convention of the game: the map does not know "
           "how each house is built."),
        tr("Fuente: Instituto Geográfico Nacional, mapa de peligrosidad sísmica de 2016.",
           "Source: Spain's National Geographic Institute (IGN), seismic hazard map of 2016."),
    ]


def without_building(name: str) -> str:
    return f" <in cities without a [{name}]>"


def global_uniques(summary: dict) -> list[str]:
    return alerts.triggers(EVENT, summary["earthquakes"]["communities"], RULE, f" {alerts.lock(OVER)}", CHECK_TURNS)


def events(summary: dict) -> list[dict]:
    """The earthquake: rebuild quickly (the brigades' price, a short penalty) or with what there is (a longer one),
    both only in the cities without the building."""
    s = summary["earthquakes"]
    t = {k: v["en"] for k, v in s["texts"].items()}
    where = without_building(pick(s["building"]["name"], "en"))
    fast = ev.pay_choices(t["fast"], COSTS, ai_weight=AI_PAY_WEIGHT_PCT,
                          extra_uniques=alerts.penalty(FAST_PCT, "Production", "in all cities", FAST_TURNS, OVER, where),
                          effects=(t["fast_effect"],))
    slow = ev.free_choice(t["slow"], alerts.penalty(SLOW_PCT, "Production", "in all cities", SLOW_TURNS, OVER, where),
                          effects=(t["slow_effect"],))
    return [{"name": EVENT, "presentation": "Alert", "text": t["event"], "choices": [*fast, slow]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES and MOD_FEATURES read it --------------------------------------

TEXT_KEYS = ("earthquakes",)


def pedia(summary: dict) -> list[str]:
    t = summary["earthquakes"]["texts"]
    return [t["pedia"]["en"], t["source"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(OVER)]


def buildings(summary: dict) -> list[dict]:
    """jsons/Buildings.json's entry: no effect of its own; the earthquake's penalty skips the cities that have it."""
    b = summary["earthquakes"]["building"]
    return [{"name": pick(b["name"], "en"), "maintenance": b["maintenance"], "hurryCostModifier": 25,
             "requiredTech": b["tech"], "civilopediaText": [{"text": pick(line, "en")} for line in b["pedia"]]}]


def translations(summary: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the building's name and Civilopedia (the event's texts go through TEXT_KEYS)."""
    b = summary["earthquakes"]["building"]
    return [(pick(t, "en"), pick(t, lang)) for t in (b["name"], *b["pedia"])]


def icons(summary: dict) -> list[tuple[str, str, tuple]]:
    """("building", English name, (shapes, holes)): a three-storey block braced with crosses, on a wide footing."""
    return [("building", pick(summary["earthquakes"]["building"]["name"], "en"), icon_shapes())]


def icon_shapes() -> tuple[list, list]:
    body = [(22, 14), (78, 14), (78, 86), (22, 86)]
    footing = [(10, 86), (90, 86), (90, 96), (10, 96)]
    holes = []
    for y0 in (20, 42, 64):  # each storey: two triangles left open by its cross brace
        y1 = y0 + 18
        holes += [[(28, y0), (72, y0), (50, (y0 + y1) / 2)], [(28, y1), (72, y1), (50, (y0 + y1) / 2)]]
    return [body, footing], holes


def page_fields(summary: dict, lang: str) -> dict:
    """The earthquake's numbers for the page and the README in `lang`, and its table by community (`quake_rows`: PGA in
    % of g)."""
    s = summary["earthquakes"]
    top = max(s["communities"], key=lambda c: c["chance"])
    return {"quake_base": RULE.base, "quake_high": RULE.high, "quake_every": CHECK_TURNS, "quake_cost_1": COSTS[0][2],
            "quake_cost_2": COSTS[1][2], "quake_cost_3": COSTS[2][2], "quake_fast": -FAST_PCT,
            "quake_fast_turns": FAST_TURNS, "quake_slow": -SLOW_PCT, "quake_slow_turns": SLOW_TURNS,
            "quake_spain": num(s["spain_pga"] / G_PCT, 1, lang), "quake_building": pick(s["building"]["name"], lang),
            "quake_tech": pick(TECH_NAME, lang), "quake_cost": COST_STANDARD, "quake_maintenance": MAINTENANCE,
            "quake_top": top["chance"], "quake_top_name": top["name"],
            "quake_per100": round(top["chance"] / CHECK_TURNS),  # checks in 100 turns × the top community's chance
            "btn_quake_fast": s["texts"]["fast"][lang], "btn_quake_slow": s["texts"]["slow"][lang],
            "quake_rows": alerts.chance_rows(s["communities"], "pga", lambda v: num(v / G_PCT, 1, lang), lang)}


def check(web_dir) -> list[tuple[str, str]]:
    return alerts.check_alert(web_dir, "earthquakes", RULE, "PGA")
