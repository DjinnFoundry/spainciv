"""The storm on the coast of the Unciv mod, «Temporal en la costa» / "Storm on the coast" (DECISIONS A313): a civilization
with coastal cities can get a storm that keeps the boats in port, and a city with Unciv's own Harbor rides it out.
spain_unciv.py writes the figures into unciv.json's summary.coastal_storms; pipeline/play.py writes the event
(EVENT_FEATURES). No build(): a helper of spain_unciv.

What is data and what is convention:
* Data (avisos.json, AEMET's Meteoalerta archive, spain_avisos): the days a year with an orange or red warning of
  coastal phenomena («costeros») in force in each of the 51 coastal zones, averaged over the complete years (the first
  and the last are partial), then over each community's zones; Spain's figure is the mean zone. A zone belongs to the
  community holding most of its hexes (world.json's province of each hex): its code would leave the Balearic and Canary
  zones out. These are warnings issued, not storms observed, and every zone has its own thresholds: the Civilopedia says
  both, as the lens does.
* Conventions (spain_unciv_alerts.Rule): the chance a turn is BASE_PCT × the community's days ÷ Spain's, rounded and
  between LOW (a community with a coast has storms, however few its warnings) and MAX; a community without a coastal
  zone has none, and every other major civilization takes BASE_PCT, only while it
  has a coastal city. The penalty is PENALTY_PCT % gold in the coastal cities without a Harbor for PENALTY_TURNS turns,
  and no storm comes while one runs.

Unciv 5.0.1: `[[Coastal] Cities]` is the FilteredCities countable (Countables.kt) and "in all coastal cities" a city
filter (City.matchesFilter: isCoastal); `<in cities without a [Harbor]>` is ConditionalCityWithoutBuilding, as the
earthquake's (spain_unciv_sismo). The Harbor is Gods & Kings' own (Compass, "Must be next to [Coast]").
"""

from __future__ import annotations

from collections import Counter, defaultdict

from ..core.lang import num, tr
from ..sources.es.provinces import COMMUNITY_OF
from . import game_copy as copy
from . import spain_unciv_alerts as alerts
from . import unciv_events as ev

EVENT = "Storm on the coast"  # the event's name in Events.json
OVER = "Storm over"  # the turn the running penalty ends, a hidden stockpile
RULE = alerts.Rule(base=2, low=1, high=6)  # convention, in whole percent a turn
PENALTY_PCT, PENALTY_TURNS = -25, 3  # convention: gold in the coastal cities without a Harbor
HARBOR = "Harbor"  # Unciv's own building (Gods & Kings Buildings.json)
HARBOR_NAME = tr("Puerto", HARBOR)  # Unciv's Spanish (Spanish.properties)
COASTAL_CITIES = "[Coastal] Cities"
GROUP = "costeros"  # avisos.json's group of coastal phenomena
ORANGE = 0  # avisos.json's counts: [orange or red, red]


def zone_days(doc: dict, owner: list[int], fips: list[str]) -> tuple[list[int], dict[str, list[float]]]:
    """(complete years, community → the mean days a year of each of its coastal zones). A zone's community is the one
    holding most of its hexes."""
    years = [y for y in doc["years"] if str(y) not in doc["partial"]]
    out = defaultdict(list)
    for k, zone in enumerate(doc["zones"]):
        if not zone["coastal"]:
            continue
        votes = Counter(COMMUNITY_OF[fips[owner[c]]] for c in zone["cells"] if owner[c] >= 0)
        if not votes:
            raise RuntimeError(f"coastal zone {zone['code']} has no hex in Spain")
        code = min(votes, key=lambda c: (-votes[c], c))
        out[code].append(sum(doc["counts"][GROUP][str(y)][k][ORANGE] for y in years) / len(years))
    return years, out


def summary(doc: dict, world: dict, nations: list[dict]) -> dict:
    """unciv.json's summary.coastal_storms from avisos.json, world.json (each hex's province) and the mod's nations."""
    years, zones = zone_days(doc, world["owner"], [s["fips"] for s in world["states"]])
    every = [d for ds in zones.values() for d in ds]
    spain = sum(every) / len(every)
    days = {c: sum(ds) / len(ds) for c, ds in zones.items()}
    extra = {c: {"zones": len(zones.get(c, ()))} for c in {n["code"] for n in nations}}
    numbers = {"base": RULE.base, "low": RULE.low, "high": RULE.high, "penalty": PENALTY_PCT, "turns": PENALTY_TURNS,
               "years": copy.number_text(len(years))}
    return {"years": [years[0], years[-1]], "zones": len(every), "spain_days": round(spain, 1), "base": RULE.base,
            "max": RULE.high, "penalty_pct": PENALTY_PCT, "turns": PENALTY_TURNS,
            "communities": alerts.communities(nations, days, spain, RULE, "days", 1, extra),
            "texts": {key: text.format(**numbers) for key, text in TEXTS.items()}}


TEXTS = {
    "name": tr("Temporal en la costa", EVENT),
    "event": tr("Un temporal azota tu costa y los barcos no pueden salir a faenar ni a comerciar.",
                "A storm lashes your coast and the boats cannot go out to fish or trade."),
    "moor": tr("Amarrar en puerto", "Stay moored"),
    "moor_effect": tr("Las ciudades de la costa sin puerto tienen {penalty} % de oro. Dura {turns} turnos.",
                      "Coastal cities without a harbor get {penalty}% gold. It lasts {turns} turns."),
    "pedia": tr("Temporal: si tienes ciudades en la costa, cada turno puede llegar uno. La probabilidad de una comunidad "
                "autónoma es {base} % por los días al año con aviso naranja o rojo por fenómenos costeros en sus zonas "
                "de costa frente a la zona media de España (media de los {years} últimos años completos), entre {low} % y "
                "{high} %; una comunidad sin costa no tiene temporales y las demás civilizaciones llevan {base} %. Son avisos "
                "emitidos, no temporales observados, y cada zona tiene sus propios umbrales. Una ciudad con puerto no "
                "pierde oro. La probabilidad y el castigo son una convención del juego. Mientras dura un castigo no "
                "llega otro temporal.",
                "Storm: if you have coastal cities, any turn one can come. An autonomous community's chance is {base}% "
                "times the days a year with an orange or red warning for coastal phenomena in its coastal zones against "
                "Spain's mean zone (mean of the last {years} complete years), between {low}% and {high}%; a community "
                "without a coast has no storms and every other civilization takes {base}%. These are warnings issued, not storms "
                "observed, and every zone has its own thresholds. A city with a harbor loses no gold. The chance and "
                "the penalty are a convention of the game. While a penalty runs, no other storm comes."),
    "source": tr("Fuente: AEMET, archivo de avisos Meteoalerta de AEMET OpenData.",
                 "Source: AEMET, Spain's State Meteorological Agency, Meteoalerta warnings archive on AEMET OpenData."),
}


def global_uniques(summary: dict) -> list[str]:
    extra = f" {ev.more_than(COASTAL_CITIES, 0)} {alerts.lock(OVER)}"
    return alerts.triggers(EVENT, summary["coastal_storms"]["communities"], RULE, extra)


def events(summary: dict) -> list[dict]:
    """The storm: one choice, the penalty in the coastal cities without a Harbor."""
    t = {k: v["en"] for k, v in summary["coastal_storms"]["texts"].items()}
    moor = ev.free_choice(t["moor"], alerts.penalty(PENALTY_PCT, "Gold", "in all coastal cities", PENALTY_TURNS, OVER,
                                                    f" <in cities without a [{HARBOR}]>"), effects=(t["moor_effect"],))
    return [{"name": EVENT, "presentation": "Alert", "text": t["event"], "choices": [moor]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("coastal_storms",)


def pedia(summary: dict) -> list[str]:
    t = summary["coastal_storms"]["texts"]
    return [t["pedia"]["en"], t["source"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(OVER)]


def page_fields(summary: dict, lang: str) -> dict:
    """The storm's numbers for the page and the README in `lang`, and its table by community (`storm_rows`)."""
    s = summary["coastal_storms"]
    return {"storm_base": RULE.base, "storm_low": RULE.low, "storm_high": RULE.high, "storm_penalty": -PENALTY_PCT, "storm_turns": PENALTY_TURNS,
            "storm_from": s["years"][0], "storm_to": s["years"][1], "storm_zones": s["zones"],
            "storm_spain": num(s["spain_days"], 1, lang), "storm_harbor": HARBOR_NAME[lang],
            "btn_storm_moor": s["texts"]["moor"][lang],
            "storm_rows": alerts.chance_rows(s["communities"], "days", lambda v: num(v, 1, lang), lang)}


def check(web_dir) -> list[tuple[str, str]]:
    return alerts.check_alert(web_dir, "coastal_storms", RULE, "coastal warning days")
