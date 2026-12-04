"""The strike of the Unciv mod, «Convocatoria de huelga» / "Strike called" (DECISIONS A311): from the Industrial era,
the unions can call a strike; negotiating costs gold, holding firm costs production for a few turns. spain_unciv.py
writes its figures into unciv.json's summary.strikes; pipeline/play.py writes the event from them (EVENT_FEATURES).
No build(): a helper of spain_unciv, like spain_unciv_cortes.

What is data and what is convention:
* Data (huelgas.json, MITES's statistics of members on strike, spain_huelgas): each community's strike days per 1,000
  employees, pooled over its provinces and the complete years (Σ days ÷ Σ employees; the partial year is left out), and
  Spain's, pooled the same way. Each worker counts in the province of the employer's contribution account, and general
  strikes are included: the Civilopedia says both, as the lens does.
* Conventions (spain_unciv_alerts.Rule): the chance a turn is BASE_PCT × the community's rate ÷ Spain's, rounded and
  within [MIN_PCT, MAX_PCT]; every major civilization that is not a community takes BASE_PCT. Negotiating costs the fire
  brigades' price from the Industrial era (spain_unciv_fire.COSTS) and the AI leans to it as it does to the brigades
  (AI_PAY_WEIGHT_PCT); holding firm costs PENALTY_PCT % production in every city for PENALTY_TURNS turns, and no strike
  is called while one runs.

Unciv 5.0.1: `<starting from the [Industrial era]>` is ConditionalStartingFromEra; the rest is the blackout's
(spain_unciv_cortes): ConditionalCivFilter, ConditionalChance, StatPercentBonusCities with a timed modifier, and
OneTimeSetStockpile with ConditionalCountableMoreThan for the lock.
"""

from __future__ import annotations

from collections import defaultdict

from ..core.lang import num, tr
from ..sources.es.provinces import COMMUNITY_OF
from . import game_copy as copy
from . import spain_unciv_alerts as alerts
from . import unciv_events as ev
from .spain_unciv_fire import AI_PAY_WEIGHT_PCT
from .spain_unciv_fire import COSTS as FIRE_COSTS

EVENT = "Strike called"  # the event's name in Events.json
OVER = "Strike over"  # the turn the running strike ends, a hidden stockpile (unciv_events)
ERA = "Industrial era"
RULE = alerts.Rule(base=3, low=1, high=8)  # convention: Spain's chance a turn and the bounds, in whole percent
PENALTY_PCT = -15  # convention: production in all cities while the strike runs
PENALTY_TURNS = 3  # convention
PER = 1000  # the figure is strike days per this many employees
COSTS = tuple(c for c in FIRE_COSTS if c[0] == ERA)  # the brigades' price from the Industrial era


def pooled(doc: dict) -> tuple[list[int], dict[str, float], float]:
    """(complete years, community → strike days per PER employees, Spain's) from huelgas.json: Σ days ÷ Σ employees
    over the provinces and the years that are not partial."""
    keep = [k for k, y in enumerate(doc["years"]) if str(y) not in doc["partial"]]
    days, employees = defaultdict(float), defaultdict(float)
    for province, v in doc["provinces"].items():
        code = COMMUNITY_OF[province]
        for k in keep:
            days[code] += v["days"][k]
            employees[code] += v["employees"][k]
    spain = sum(doc["spain"]["days"][k] for k in keep) / sum(doc["spain"]["employees"][k] for k in keep) * PER
    return [doc["years"][k] for k in keep], {c: days[c] / employees[c] * PER for c in days}, spain


def summary(doc: dict, nations: list[dict]) -> dict:
    """unciv.json's summary.strikes from huelgas.json and the mod's nations (spain_unciv.nations)."""
    years, rates, spain = pooled(doc)
    numbers = {"base": RULE.base, "low": RULE.low, "high": RULE.high, "penalty": PENALTY_PCT, "turns": PENALTY_TURNS,
               "years": copy.number_text(len(years))}
    return {"years": [years[0], years[-1]], "spain_rate": round(spain, 1), "base": RULE.base, "min": RULE.low,
            "max": RULE.high, "era": ERA, "penalty_pct": PENALTY_PCT, "penalty_turns": PENALTY_TURNS,
            "communities": alerts.communities(nations, rates, spain, RULE, "rate", 1),
            "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | gold_texts()}


def gold_texts() -> dict:
    return copy.gold_texts("pay", [g for *_, g in COSTS], copy.pay_text)


# The game's texts (E364-E366, A128): English is Events.json's text and the key of its Spanish line.
TEXTS = {
    "name": tr("Convocatoria de huelga", EVENT),
    "event": tr("Los sindicatos convocan una huelga en tus fábricas y oficinas. Si no hay acuerdo, el paro frenará la "
                "producción de tus ciudades.",
                "The unions call a strike in your factories and offices. Without an agreement, the stoppage will slow "
                "your cities' production."),
    "negotiate": tr("Sentarse a negociar", "Sit down and negotiate"),
    "negotiate_effect": tr("Se firma un acuerdo y no hay huelga.", "An agreement is signed and there is no strike."),
    "hold": tr("No ceder", "Hold firm"),
    "hold_effect": tr("Todas tus ciudades tienen {penalty} % de producción. Dura {turns} turnos.",
                      "All your cities get {penalty}% production. It lasts {turns} turns."),
    "pedia": tr("Huelga: desde la Era Industrial, cada turno los sindicatos pueden convocar una huelga. La probabilidad "
                "de una comunidad autónoma es {base} % por sus jornadas de huelga al año por asalariado frente a las de "
                "España "
                "(media de los {years} últimos años completos), entre {low} % y {high} %; las demás civilizaciones "
                "llevan {base} %. Cada trabajador cuenta en la provincia de la cuenta de cotización de su empresa, y las "
                "huelgas generales cuentan. Un turno no es un año: cuántas huelgas hay en una partida, el precio y el "
                "castigo son una convención del juego. Mientras dura una huelga no se convoca otra.",
                "Strike: from the Industrial era on, any turn the unions can call a strike. An autonomous community's "
                "chance is {base}% times its strike days a year per employee against Spain's (mean of the last {years} "
                "complete years), between {low}% and {high}%; every other civilization takes {base}%. Each worker "
                "counts in the province of the employer's contribution account, and general strikes count. A turn is "
                "not a year: how many strikes a game has, the price and the penalty are a convention of the game. "
                "While a strike runs, no other one is called."),
    "source": tr("Fuente: Ministerio de Trabajo y Economía Social, Estadística de Huelgas, con los afiliados a la "
                 "Seguridad Social.",
                 "Source: Spain's Ministry of Labour and Social Economy, strike statistics, with the Social Security's "
                 "registered employees."),
}


def global_uniques(summary: dict) -> list[str]:
    extra = f" <starting from the [{ERA}]> {alerts.lock(OVER)}"
    return alerts.triggers(EVENT, summary["strikes"]["communities"], RULE, extra)


def events(summary: dict) -> list[dict]:
    """The call: negotiate (the brigades' price by era) or hold firm (the penalty)."""
    t = {k: v["en"] for k, v in summary["strikes"]["texts"].items()}
    negotiate = ev.pay_choices(t["negotiate"], COSTS, first_era=ERA, ai_weight=AI_PAY_WEIGHT_PCT,
                               effects=(t["negotiate_effect"],))
    hold = ev.free_choice(t["hold"], alerts.penalty(PENALTY_PCT, "Production", "in all cities", PENALTY_TURNS, OVER),
                          effects=(t["hold_effect"],))
    return [{"name": EVENT, "presentation": "Alert", "text": t["event"], "choices": [*negotiate, hold]}]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("strikes",)


def pedia(summary: dict) -> list[str]:
    t = summary["strikes"]["texts"]
    return [t["pedia"]["en"], t["source"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(OVER)]


def page_fields(summary: dict, lang: str) -> dict:
    """The strike's numbers for the page and the README in `lang`, and its table by community (`strike_rows`)."""
    s = summary["strikes"]
    return {"strike_base": RULE.base, "strike_low": RULE.low, "strike_high": RULE.high, "strike_cost": COSTS[0][2],
            "strike_penalty": -PENALTY_PCT, "strike_turns": PENALTY_TURNS, "strike_from": s["years"][0],
            "strike_to": s["years"][1], "strike_spain": num(s["spain_rate"], 1, lang),
            "btn_strike_negotiate": s["texts"]["negotiate"][lang], "btn_strike_hold": s["texts"]["hold"][lang],
            "strike_rows": alerts.chance_rows(s["communities"], "rate", lambda v: num(v, 1, lang), lang)}


def check(web_dir) -> list[tuple[str, str]]:
    return alerts.check_alert(web_dir, "strikes", RULE, "strike days per employee")
