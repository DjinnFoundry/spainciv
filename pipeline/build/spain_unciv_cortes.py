"""The blackout of the Unciv mod: once a civilization has Electricity, the grid can ask to be serviced; paying
schedules the cut and covers it, leaving it for later brings a blackout some turns later (DECISIONS A285, E586). spain_unciv.py measures it (season) into unciv.json's summary; pipeline/play.py writes the files from that
summary. No build(): a helper of spain_unciv, not a builder.

What is data and what is convention (E586):
* Data (cortes.json: MITECO's GECOS, the TIEPI of every province; spain_cortes.py): each community's TIEPI of the
  distributors' own faults («Propias», the cause servicing the grid addresses; force majeure, third parties,
  transmission and generation are left out) is the mean, over the mean years of cortes.json, of Σ MVA × own hours ÷
  Σ MVA over its provinces (spain_cortes.community_pools: the TIEPI definition pools by installed power); Spain's is
  the national file's. With every unplanned cause, a volcano or an island-wide transmission failure would make the
  grid "need servicing" (Canarias 8 % instead of 4 %); DECISIONS E586 keeps that choice open.
* Conventions: the chance a turn is BASE_PCT × the community's TIEPI ÷ Spain's, rounded and clipped to [MIN_PCT,
  MAX_PCT]; every major civilization that is not one of the 17 communities takes BASE_PCT (Spain's). A turn is not a
  year, and how many blackouts a game has is the game's. Servicing costs the fire brigades' price from the Industrial
  era on (spain_unciv_fire.COSTS); the blackout comes COUNTDOWN turns after the warning and costs PENALTY_PCT %
  production in every city for PENALTY_TURNS turns; one chain at a time; the AI pays when it can
  (AI_PAY_WEIGHT_PCT).

Unciv 5.0.1 (core/src/com/unciv): `<for [civFilter] Civilizations>` (UniqueType.ConditionalCivFilter) tests
Civilization.matchesFilter, which falls to Nation.matchesSingleFilter: "Major", or the nation's name; MultiFilter reads
`{a} {b}` as "and" and `non-[a]` as "not" (logic/MultiFilter.kt), and the parameters keep nested brackets
(getPlaceholderParameters). So each community's line names its nation, and the last line is `{Major} {non-[A]} …` for
every other major civilization. `<after discovering [Electricity]>` is ConditionalTech, and Electricity is an
Industrial era technology in the base rulesets.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import tr
from . import game_copy as copy
from . import unciv_events as ev
from .spain_cortes import MEAN, community_pools, own
from .spain_unciv_fire import AI_PAY_WEIGHT_PCT
from .spain_unciv_fire import COSTS as FIRE_COSTS

WARNING, BLACKOUT = "The grid needs servicing", "Blackout"  # the events' names in Events.json
DUE, OVER = "Blackout due", "Blackout over"  # the chain's state, hidden stockpiles (unciv_events)
TECH, ERA = "Electricity", "Industrial era"
BASE_PCT = 4  # convention: Spain's chance a turn, in whole percent
MIN_PCT, MAX_PCT = 1, 10  # convention: a community's chance stays within these
COUNTDOWN = 5  # convention: turns from the warning to the blackout
PENALTY_PCT = -25  # convention: production in all cities during a blackout
PENALTY_TURNS = 5  # convention
COSTS = tuple(c for c in FIRE_COSTS if c[0] == ERA)  # the brigades' price from the era of Electricity


def chance(h: float, spain_h: float) -> int:
    """A community's chance a turn in whole percent for its TIEPI of own faults `h` (Spain's `spain_h`)."""
    return max(MIN_PCT, min(MAX_PCT, round(BASE_PCT * h / spain_h)))


def season(doc: dict, nations: list[dict]) -> dict:
    """unciv.json's summary.cortes from cortes.json and the mod's nations (spain_unciv.nations: the communities by
    INE code, with their names)."""
    mean_years = list(range(doc["mean"]["from"], doc["mean"]["to"] + 1))
    spain_h = own(doc["spain"]["T"][MEAN])
    pools = community_pools(doc["data"], mean_years, own)
    communities = [{"code": n["code"], "name": n["name"], "own_h": round(pools[n["code"]], 3),
                    "ratio": round(pools[n["code"]] / spain_h, 2), "chance": chance(pools[n["code"]], spain_h)}
                   for n in nations if not n["city_state"]]
    minutes = tr(copy.rounded(spain_h * 60, "es"), copy.rounded(spain_h * 60, "en"))
    numbers = {"minutes": minutes, "turns": COUNTDOWN, "penalty": PENALTY_PCT, "penalty_turns": PENALTY_TURNS,
               "base": BASE_PCT, "low": MIN_PCT, "high": MAX_PCT, "years": copy.number_text(len(mean_years))}
    return {"spain_h": round(spain_h, 3), "base_pct": BASE_PCT, "countdown": COUNTDOWN, "penalty_pct": PENALTY_PCT,
            "penalty_turns": PENALTY_TURNS, "mean": doc["mean"], "communities": communities,
            "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | gold_texts()}


def gold_texts() -> dict:
    return copy.gold_texts("pay", [g for *_, g in COSTS], copy.pay_text)


# The game's texts (DECISIONS E364-E366, A128): English is Events.json's text and the key of its Spanish line. One
# figure a sentence; the communities' figures go to the page and the README.
TEXTS = {
    "name": tr("La red pide revisión", WARNING),
    "event": tr("Los técnicos de la compañía eléctrica avisan: la red necesita una revisión antes de que falle. En "
                "España, las averías de la propia red dejan sin luz de media {minutes} minutos al año.",
                "The power company's engineers warn that the grid needs servicing before it fails. In Spain, faults in "
                "the grid itself leave it without power for {minutes} minutes a year on average."),
    "schedule": tr("Programar el corte", "Schedule the outage"),
    "schedule_effect": tr("Cortas la luz un rato con aviso y la red queda revisada: esta vez no habrá apagón.",
                          "You cut the power for a while with notice and the grid is serviced: no blackout this time."),
    "wait": tr("Dejarlo para más adelante", "Leave it for later"),
    "wait_effect": tr("No pagas nada. En {turns} turnos llega el apagón y tus ciudades producirán menos.",
                      "It costs nothing. In {turns} turns the blackout comes and your cities will produce less."),
    "blackout_name": tr("Apagón", BLACKOUT),
    "blackout_event": tr("La red que nadie revisó ha fallado y las ciudades se han quedado a oscuras.",
                         "The grid nobody serviced has failed and the cities are in the dark."),
    "repair": tr("Sacar las brigadas de averías", "Send out the repair crews"),
    "repair_effect": tr("Todas tus ciudades tienen {penalty} % de producción. Dura {penalty_turns} turnos.",
                        "All your cities get {penalty}% production. It lasts {penalty_turns} turns."),
    "pedia": tr("Apagón: desde la Electricidad, cada turno la red puede pedir una revisión; si no se paga, el apagón "
                "llega {turns} turnos después. La probabilidad de una comunidad autónoma es {base} % por el tiempo sin "
                "luz por averías propias de su red frente al de España (TIEPI, media de los {years} últimos años con datos, del "
                "Ministerio para la Transición Ecológica), entre {low} % y {high} %; las demás civilizaciones llevan {base} %. Un turno no "
                "es un año, y cuántos apagones hay en una partida es una convención del juego. Mientras un apagón está "
                "anunciado o en curso no se anuncia otro.",
                "Blackout: from Electricity on, any turn the grid can ask to be serviced; if nobody pays, the blackout "
                "comes {turns} turns later. An autonomous community's chance is {base}% times the time without power "
                "from faults in its own grid against Spain's (TIEPI, mean of the last {years} years with data, from the "
                "Ministry for the Ecological Transition), between {low}% and {high}%; every other civilization takes {base}%. A turn is not a "
                "year, and how many blackouts a game has is a convention of the game. While a blackout is announced or "
                "under way, no other one is announced."),
}


def lock_conditions() -> str:
    """No warning while a blackout is due or its penalty runs."""
    return f"{ev.equal(DUE, 0)} {ev.more_than('turns', f'[{OVER}] - 1')}"


def civ_filter(name: str) -> str:
    return f"<for [{name}] Civilizations>"


def others_filter(names: list[str]) -> str:
    """Every major civilization but the named nations (MultiFilter: `{Major} {non-[A]} …`)."""
    return civ_filter(" ".join(["{Major}", *(f"{{non-[{n}]}}" for n in names)]))


def trigger(filter_: str, pct: int) -> str:
    return (f"Triggers a [{WARNING}] event <upon turn start> {filter_} <with [{pct}]% chance> "
            f"<after discovering [{TECH}]> {lock_conditions()} {ev.HIDDEN}")


def global_uniques(summary: dict) -> list[str]:
    comms = summary["cortes"]["communities"]
    return ([trigger(civ_filter(c["name"]), c["chance"]) for c in comms]
            + [trigger(others_filter([c["name"] for c in comms]), BASE_PCT), ev.due_trigger(BLACKOUT, DUE)])


def events(summary: dict) -> list[dict]:
    """The warning (schedule the outage, by era; or leave it) and the blackout (one choice: the penalty)."""
    t = {k: v["en"] for k, v in summary["cortes"]["texts"].items()}
    schedule = ev.pay_choices(t["schedule"], COSTS, first_era=ERA, ai_weight=AI_PAY_WEIGHT_PCT,
                              effects=(t["schedule_effect"],))
    wait = ev.free_choice(t["wait"], (ev.due_in(DUE, COUNTDOWN),), effects=(t["wait_effect"],))
    repair = ev.free_choice(t["repair"], (f"[{PENALTY_PCT}]% [Production] [in all cities] <for [{PENALTY_TURNS}] turns> "
                                          f"{ev.HIDDEN}", ev.set_line(OVER, f"[turns] + {PENALTY_TURNS}"),
                                          ev.set_line(DUE, 0)), effects=(t["repair_effect"],))
    return [{"name": WARNING, "presentation": "Alert", "text": t["event"], "choices": [*schedule, wait]},
            {"name": BLACKOUT, "presentation": "Alert", "text": t["blackout_event"], "choices": [repair]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("cortes",)


def pedia(summary: dict) -> list[str]:
    return [summary["cortes"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(r) for r in (DUE, OVER)]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's blackout: every community with a chance within [MIN_PCT, MAX_PCT] that is its formula's. Nothing
    without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    d = json.loads(path.read_text())["summary"].get("cortes")
    if d is None:
        return [("FAIL", "unciv.json: no summary.cortes")]
    bad = [c["name"] for c in d["communities"] if c["chance"] != chance(c["own_h"], d["spain_h"])
           or not MIN_PCT <= c["chance"] <= MAX_PCT]
    if bad or len(d["communities"]) != 17:
        return [("FAIL", f"unciv.json cortes: {len(d['communities'])} communities; chances off their formula: {bad}")]
    by = ", ".join(f"{c['name']} {c['chance']}" for c in sorted(d["communities"], key=lambda c: -c["chance"]))
    return [("PASS", f"unciv.json cortes: Spain {d['spain_h']} h of own faults a year → {BASE_PCT} %; {by} %")]
