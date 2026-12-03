"""The fiestas ladder of the Unciv mod: a major civilization's fiesta climbs from local to regional, national and
international tourist interest, by the rules of Orden ICT/851/2019 (BOE-A-2019-11573), with chances and counts from
the official lists. spain_unciv.py measures it (chain) into unciv.json's summary; pipeline/play.py writes the events
from that summary (EVENT_FEATURES). No build(): it is a helper of spain_unciv, not a builder.

The rules (Orden ICT/851/2019): a fiesta may ask for the national declaration once its regional one is five years old
(art. 2), with 20 reports in national media and at least 10 % of its budget spent on promotion (art. 4); for the
international one once its national one is five years old (art. 5), with 10 reports in media of other countries
(art. 7); the Ministry rules within three months (art. 12).

What is data and what is convention (DECISIONS E262, E367):
* Data: the regional declarations of the communities (fiestas_autonomicas: 1,162 fiestas in 929 of SIANE's 8,132
  municipalities; four communities declare none), those that also hold a State declaration (120), the State's lists
  (fiestas_interes_turistico: 164 national, 90 international) and the promotions they date (6 to 25 years).
* Conventions: a city counts as a municipality, so every CHECK_TURNS turns a civilization with no declared fiesta
  gets one with p = 1 - (1 - q)^cities, q the share of municipalities with a regional declaration; one turn is one
  year (E95), so the waits are WAIT_TURNS turns and the ruling comes RULING_TURNS turn later; the Ministry grants with
  today's stock ratios (regional fiestas with a State declaration, State fiestas that are international), which are
  not approval rates (no source publishes those); CULTURE (E45's fiesta points 0.5 / 1 / 2, doubled); the gold of an
  application (costs), GOLD by rung and era span, rising with the rung (the user's decision, E367); AI civilizations
  apply AI_APPLY_WEIGHT_PCT % more often than they wait, when they can pay; every civilization can climb, also where the
  real community declares no fiestas (the Civilopedia line says which).

The state lives in hidden stockpiles (unciv_events): RUNG (0 none, 1 regional, 2 national, 3 international), SINCE
(the turn the rung was reached) and RULING_DUE (the turn of the ruling). The ruling event offers only its first
available choice: granted with the rung's chance (<with [N]% chance> on the choice), else refused. Unciv seeds the
chance with the turn, the unique and the civilization (Conditionals.getStateBasedRandom), so the popup and the click
agree within a turn.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import and_list, tr
from ..sources.es.provinces import COMMUNITY_NAMES
from . import spain_unciv_fire as fire
from . import unciv_copy as copy
from . import unciv_events as ev

ENTRY, NATIONAL, INTERNATIONAL = ("A fiesta of tourist interest", "National tourist interest application",
                                  "International tourist interest application")
RULING = "Ministry ruling"
RUNG, SINCE, RULING_DUE = "Fiesta rung", "Fiesta rung since", "Fiesta ruling due"
CHECK_TURNS = fire.CHECK_TURNS  # turns between checks, as the fire season's
WAIT_TURNS = 5  # arts. 2 and 5: five years with the rung below
RULING_TURNS = 1  # art. 12: three months
SPANS = tuple((start, end) for start, end, _ in fire.COSTS)  # the brigades' era spans
# The gold of one application by rung (regional, national, international) and era span, times the game speed (E367):
# 30, 75 and 200 in the first span by the user's decision, each row growing from span to span as the regional one does.
GOLD = ((30, 75, 200), (75, 188, 500), (200, 500, 1333))
CULTURE = (1, 1, 2)  # culture a turn in the capital each rung adds (convention): 1, 2 and 4 in all
STATE_RUNGS = {2: "national", 3: "international"}  # the rungs the Ministry grants → their key in success_pct
AI_APPLY_WEIGHT_PCT = 100  # convention: AI civs apply twice as often as they wait, when they can pay
# The communities fiestas_autonomicas lists as declaring none → their code in provinces.COMMUNITY_NAMES.
NONE_CODES = {"balears": "04", "euskadi": "16", "ceuta": "18", "melilla": "19"}


def chain(state: dict, regional: dict, siane: dict) -> dict:
    """unciv.json's summary.fiesta_chain from load_interim("fiestas_interes_turistico"), ("fiestas_autonomicas")
    and ("siane")."""
    fiestas = regional["fiestas"]
    national = sum(f["category"] == "nacional" for f in state["fiestas"])
    international = sum(f["category"] == "internacional" for f in state["fiestas"])
    with_state = sum(bool(f["state_same"]) for f in fiestas)
    with_regional = len({m for f in fiestas for m in f["municipalities"]})
    years = [p["international_year"] - p["national_year"] for p in state["promotions"]]
    unknown = set(regional["none"]) - set(NONE_CODES)
    if unknown:
        raise RuntimeError(f"fiestas_autonomicas: communities without declarations not in NONE_CODES: {unknown}")
    out = {
        "regional": len(fiestas), "communities": len({f["community"] for f in fiestas}), "without": list(regional["none"]),
        "regional_with_state": with_state, "national": national, "international": international,
        "state": national + international, "municipalities": len(siane["municipalities"]),
        "municipalities_with_regional": with_regional,
        "q": round(with_regional / len(siane["municipalities"]), 4),
        "success_pct": {"national": round(100 * with_state / len(fiestas)),
                        "international": round(100 * international / (national + international))},
        "promotions": {"n": len(years), "min_years": min(years), "max_years": max(years)},
    }
    numbers = {k: v for k, v in out.items() if isinstance(v, int)} | {
        k: v for k, v in out["promotions"].items() if k != "n"} | {
        "promotions": out["promotions"]["n"], "wait": WAIT_TURNS, "k": CHECK_TURNS,
        "without": and_list([COMMUNITY_NAMES[NONE_CODES[c]] for c in out["without"]]),
        "share_regional": copy.one_in_text(with_regional / len(siane["municipalities"]), feminine=False),
        "share_national": copy.one_in_text(with_state / len(fiestas)),
        "share_international": copy.one_in_text(international / (national + international)),
        "national_pct": out["success_pct"]["national"], "international_pct": out["success_pct"]["international"]} | {
        f"gold_{rung}": row[0] for rung, row in enumerate(GOLD, start=1)}
    culture = {"culture_1": CULTURE_TEXTS["first"].format(n=CULTURE[0])} | {
        f"culture_{rung}": CULTURE_TEXTS["more"].format(more=CULTURE[rung - 1], total=sum(CULTURE[:rung]))
        for rung in (2, 3)}
    gold = copy.gold_texts("pay", (g for row in GOLD for g in row), copy.pay_text)
    return {**out, "texts": {key: text.format(**numbers) for key, text in TEXTS.items()} | culture | gold}


# The game's texts (DECISIONS E364-E366): the popups carry one rounded share (unciv_copy.one_in); the counts, the
# communities and the order's articles go to the Civilopedia line (pedia), the README and the jugar page.
TEXTS = {
    "entry_name": tr("Una fiesta de interés turístico", ENTRY),
    "entry": tr("El alcalde de una de tus ciudades entra con el programa de fiestas bajo el brazo mientras fuera "
                "ensaya la banda: quiere que su fiesta se declare de interés turístico. En España tiene una así "
                "{share_regional} municipios.",
                "The mayor of one of your cities walks in with the fiesta programme under one arm while the band "
                "rehearses outside: the town wants its fiesta declared of tourist interest. In Spain, "
                "{share_regional} municipalities has one."),
    "apply_regional": tr("Pedir la declaración a la comunidad", "Apply to the regional government"),
    "keep_local": tr("Que siga siendo la fiesta del pueblo", "Keep it a town fiesta"),
    "keep_local_effect": tr("No pagas nada. Puede que la ciudad vuelva a pedirlo más adelante.",
                            "It costs nothing. The town may ask again later."),
    "national_name": tr("Solicitud de interés turístico nacional", NATIONAL),
    "national": tr("El secretario del ayuntamiento entra con una carpeta que ya no cierra: recortes de la prensa "
                   "nacional, facturas de los carteles y años de sellos de la comunidad. La declaración nacional solo "
                   "la tiene {share_national} fiestas autonómicas.",
                   "The town clerk comes in with a folder that no longer shuts: national press cuttings, invoices for "
                   "the posters and years of regional stamps. Of the regional fiestas, only {share_national} holds "
                   "the national declaration."),
    "submit": tr("Presentar la solicitud", "Submit the application"),
    "national_effect": tr("El oro no se devuelve si te la deniegan. El Ministerio resuelve el turno siguiente y la "
                          "concede con un {national_pct} % de probabilidad.",
                          "The gold is not returned if it is refused. The Ministry rules next turn and grants it with "
                          "a {national_pct}% chance."),
    "international_effect": tr("El oro no se devuelve si te la deniegan. El Ministerio resuelve el turno siguiente y "
                               "la concede con un {international_pct} % de probabilidad.",
                               "The gold is not returned if it is refused. The Ministry rules next turn and grants it "
                               "with a {international_pct}% chance."),
    "wait": tr("Todavía no", "Not yet"),
    "wait_effect": tr("No pagas nada. La ocasión vuelve dentro de {k} turnos.",
                      "It costs nothing. The chance comes round again in {k} turns."),
    "international_name": tr("Solicitud de interés turístico internacional", INTERNATIONAL),
    "international": tr("Llegan autobuses de turistas de otros países y el secretario recorta ahora periódicos en "
                        "idiomas que nadie entiende en el ayuntamiento. La declaración internacional la tiene "
                        "{share_international} fiestas con declaración del Estado.",
                        "Coachloads of foreign visitors arrive, and the clerk is now clipping newspapers in languages "
                        "nobody at the town hall can read. Of the fiestas with a State declaration, "
                        "{share_international} holds the international one."),
    "ruling_name": tr("Resolución del Ministerio", RULING),
    "ruling": tr("Llega un sobre del Ministerio con la resolución de tu solicitud.",
                 "An envelope from the Ministry arrives with the ruling on your application."),
    "granted_national": tr("Declarada Fiesta de Interés Turístico Nacional",
                           "Declared a Fiesta of National Tourist Interest"),
    "granted_international": tr("Declarada Fiesta de Interés Turístico Internacional",
                                "Declared a Fiesta of International Tourist Interest"),
    "refused": tr("Solicitud denegada", "Application refused"),
    "again": tr("El oro no se devuelve. Puedes volver a intentarlo más adelante.",
                "The gold is not returned. You can try again later."),
    "pedia": tr("Fiestas de interés turístico: cada {k} turnos una de tus ciudades puede pedir la declaración "
                "autonómica, con más probabilidad cuantas más ciudades tienes. Con {wait} turnos de autonómica puedes "
                "pedir la nacional, y con {wait} de nacional la internacional; el Ministerio resuelve al turno "
                "siguiente. Cada declaración da cultura en la capital. Cada solicitud se paga en oro una sola vez, "
                "también si te la deniegan: a velocidad Normal y antes de la Edad Media, {gold_1} la autonómica, "
                "{gold_2} la nacional y {gold_3} la internacional, y más en las eras siguientes. Sale de las listas "
                "oficiales: {regional} fiestas autonómicas en {municipalities_with_regional} de los {municipalities} "
                "municipios, declaradas por {communities} comunidades ({without} no han declarado ninguna), de las "
                "que {regional_with_state} tienen también declaración del Estado; y {national} fiestas nacionales y "
                "{international} internacionales en las listas de la Secretaría de Estado de Turismo.",
                "Fiestas of tourist interest: every {k} turns one of your cities can apply for the regional "
                "declaration, more likely the more cities you have. After {wait} turns as regional you can apply for "
                "the national one, and after {wait} as national for the international one; the Ministry rules the "
                "next turn. Each declaration gives culture in the capital. Each application is paid in gold once, "
                "also when it is refused: at Standard speed and before the Medieval era, {gold_1} for the regional "
                "one, {gold_2} for the national one and {gold_3} for the international one, and more in later eras. "
                "It comes from the official lists: {regional} regional fiestas in {municipalities_with_regional} of "
                "the {municipalities} municipalities, declared by {communities} communities ({without} have declared "
                "none), {regional_with_state} of them also with a State declaration; and {national} national and "
                "{international} international fiestas on the lists of the Secretaría de Estado de Turismo."),
}
CULTURE_TEXTS = {  # the culture a declaration adds in the capital, as its choice says it
    "first": tr("A partir de ahora tu capital gana +{n} de cultura cada turno.",
                "From now on your capital gets +{n} culture every turn."),
    "more": tr("Tu capital gana +{more} de cultura más cada turno: +{total} en total.",
               "Your capital gets +{more} more culture every turn: +{total} in all."),
}


def chance(cities: int, summary: dict) -> int:
    """The check's chance in whole percent for a civilization with this many cities: 1 - (1 - q)^cities, q the share
    of municipalities with a regional declaration (from the counts, not the rounded q)."""
    q = summary["municipalities_with_regional"] / summary["municipalities"]
    return round(100 * (1 - (1 - q) ** cities))


def bands(summary: dict) -> list[tuple[int, int, int | None]]:
    """(chance %, fewest cities, most cities) of each chance, up to the first city count that makes it 100."""
    top = next(c for c in range(10_000) if chance(c, summary) == 100)
    return ev.chance_bands(lambda c: chance(c, summary), range(top + 1))


def costs(rung: int) -> tuple[tuple[str | None, str | None, int], ...]:
    """(from era, before era, gold) of one application for `rung` (1 regional, 2 national, 3 international), gold
    times the game speed: GOLD's row for the rung."""
    return tuple((start, end, gold) for (start, end), gold in zip(SPANS, GOLD[rung - 1], strict=True))


def granted(summary: dict, rung: int, key: str) -> dict:
    """The ruling's choice that grants `rung` (2 national, 3 international) with its success chance."""
    t = summary["texts"]
    return ev.free_choice(t[f"granted_{key}"]["en"],
                          (ev.only_available(ev.equal(RUNG, rung - 1), f"<with [{summary['success_pct'][key]}]% chance>"),
                           ev.set_line(RUNG, rung), ev.set_line(SINCE, "[turns]"), ev.set_line(RULING_DUE, 0)),
                          effects=(t[f"culture_{rung}"]["en"],))


def events_json(summary: dict) -> list[dict]:
    """jsons/Events.json's ladder: the regional declaration, the two applications and the Ministry's ruling."""
    t = {k: v["en"] for k, v in summary["texts"].items()}
    apply = lambda rung, text, extra, effect: ev.pay_choices(text, costs(rung), extra_uniques=extra,
                                                             ai_weight=AI_APPLY_WEIGHT_PCT, effects=(effect,))
    submit = (ev.due_in(RULING_DUE, RULING_TURNS),)
    wait = ev.free_choice(t["wait"], effects=(t["wait_effect"],))
    return [
        {"name": ENTRY, "presentation": "Alert", "text": t["entry"],
         "choices": [*apply(1, t["apply_regional"], (ev.set_line(RUNG, 1), ev.set_line(SINCE, "[turns]")), t["culture_1"]),
                     ev.free_choice(t["keep_local"], effects=(t["keep_local_effect"],))]},
        {"name": NATIONAL, "presentation": "Alert", "text": t["national"],
         "choices": [*apply(2, t["submit"], submit, t["national_effect"]), wait]},
        {"name": INTERNATIONAL, "presentation": "Alert", "text": t["international"],
         "choices": [*apply(3, t["submit"], submit, t["international_effect"]), wait]},
        {"name": RULING, "presentation": "Alert", "text": t["ruling"], "uniques": [ev.FIRST_CHOICE],
         "choices": [granted(summary, 2, "national"), granted(summary, 3, "international"),
                     ev.free_choice(t["refused"], (ev.set_line(RULING_DUE, 0),), effects=(t["again"],))]},
    ]


def global_uniques_json(summary: dict) -> list[str]:
    """The Global lines: the entry check in bands of cities, the two applications once the wait is over and no ruling
    is pending, the ruling when due, and the culture of each rung in the capital."""
    every = f"<upon turn start> <every [{CHECK_TURNS}] turns> {ev.MAJOR}"
    entry = [f"Triggers a [{ENTRY}] event {every} <with [{p}]% chance> {ev.band_condition('Cities', lo, hi)} "
             f"{ev.equal(RUNG, 0)} {ev.HIDDEN}" for p, lo, hi in bands(summary)]
    climb = [f"Triggers a [{event}] event {every} {ev.equal(RUNG, rung)} "
             f"{ev.more_than('turns', f'[{SINCE}] + {WAIT_TURNS - 1}')} {ev.equal(RULING_DUE, 0)} {ev.HIDDEN}"
             for event, rung in ((NATIONAL, 1), (INTERNATIONAL, 2))]
    culture = [f"[+{c} Culture] [in capital] {ev.more_than(RUNG, rung)} {ev.HIDDEN}" for rung, c in enumerate(CULTURE)]
    return [*entry, *climb, ev.due_trigger(RULING, RULING_DUE), *culture]


# --- the feature, as pipeline/play.py's EVENT_FEATURES reads it (unciv_events) ------------------------------------------

TEXT_KEYS = ("fiesta_chain",)


def events(summary: dict) -> list[dict]:
    return events_json(summary["fiesta_chain"])


def global_uniques(summary: dict) -> list[str]:
    return global_uniques_json(summary["fiesta_chain"])


def pedia(summary: dict) -> list[str]:
    return [summary["fiesta_chain"]["texts"]["pedia"]["en"]]


def resources() -> list[dict]:
    return [ev.hidden_stockpile(r) for r in (RUNG, SINCE, RULING_DUE)]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's fiesta ladder: its ratios follow from its counts. Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    c = json.loads(path.read_text())["summary"].get("fiesta_chain")
    if c is None:
        return [("FAIL", "unciv.json: no summary.fiesta_chain")]
    expected = {"q": round(c["municipalities_with_regional"] / c["municipalities"], 4),
                "national": round(100 * c["regional_with_state"] / c["regional"]),
                "international": round(100 * c["international"] / c["state"])}
    got = {"q": c["q"], **c["success_pct"]}
    if got != expected or c["state"] != c["national"] + c["international"]:
        return [("FAIL", f"unciv.json fiesta chain: ratios {got} do not follow from the counts ({expected})")]
    return [("PASS", f"unciv.json fiesta chain: {c['regional']} regional fiestas in {c['communities']} communities "
                     f"(none in {', '.join(c['without'])}), {c['municipalities_with_regional']} of {c['municipalities']} "
                     f"municipalities (q {c['q']}); granted {c['success_pct']['national']} % national, "
                     f"{c['success_pct']['international']} % international; {len(bands(c))} entry bands")]
