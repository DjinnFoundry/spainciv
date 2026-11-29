"""INE's population projections (proyecciones.json) for the projections lenses and their panel (web/js/ext/proyecciones;
DECISIONS E196, A60, F75).

* The provinces go in world.json's `states` order, so province k is the hexes whose `owner` is k: the browser paints a
  hex with its province's value and no lookup. INE projects nothing below the province.
* Populations are rounded to whole people (INE publishes decimals so its tables add up) and shares to 4 digits.
* Spain's eight scenarios (2026-2076) and the migration flows of the central one (2026-2075) go as INE gives them,
  rounded the same way.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.es.ine_proyecciones import SCENARIOS
from .texts_es import vintage

REQUIRES = ["_world", "ine_proyecciones", "ine_padron"]
FILE = "proyecciones"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

PEOPLE = ("total", "spain_born", "abroad")
SHARE_DIGITS = 4
BASE_WARN = 0.05  # a province's projected base this far from its Padrón population is probably a wrong code


def people(series: list[float]) -> list[int]:
    return [int(round(v)) for v in series]


def shares(series: list[float]) -> list[float]:
    return [round(v, SHARE_DIGITS) for v in series]


def place(p: dict) -> dict:
    return {**{k: people(p[k]) for k in PEOPLE}, "old65": shares(p["old65"])}


def document(src: dict, source_vintage: str, states: list[str], padron_year: int) -> dict:
    """proyecciones.json from the ine_proyecciones interim (and its vintage), its provinces in `states` order (INE
    codes)."""
    first, last = src["edition"]
    nat = src["national"]
    return {
        "vintage": vintage(source_vintage),
        "edition": [first, last],
        "published": src["published"],
        "base_note": tr(
            f"La proyección parte de la población provisional del INE a 1 de enero de {first} (Estadística continua de "
            f"población), no del Padrón a 1 de enero de {padron_year} del que salen la población y la densidad del mapa.",
            f"The projection starts from INE's provisional population on 1 January {first} (Estadística continua de "
            f"población), not the 1 January {padron_year} Padrón behind the map's population and density."),
        "years": src["years"],
        "provinces": [{"fips": code, **place(src["provinces"][code])} for code in states],
        "nation": place(src["nation"]),
        "national": {
            "years": nat["years"],
            "scenarios": [{"id": sid, "total": people(nat["scenarios"][sid])} for sid in SCENARIOS.values()],
            "immigration": people(nat["immigration"]),
            "emigration": people(nat["emigration"]),
        },
    }


def build() -> None:
    world = load_interim("_world")
    src = load_interim_payload("ine_proyecciones")
    doc = document(src["data"], src["vintage"], world["states"], load_interim("ine_padron")["year"])
    write_web(f"{FILE}.json", doc)
    grow = sum(p["total"][-1] > p["total"][0] for p in doc["provinces"])
    print(f"    {len(doc['provinces'])} provinces {doc['years'][0]}-{doc['years'][-1]}: {grow} grow, "
          f"{len(doc['provinces']) - grow} shrink; Spain {doc['nation']['total'][0]:,} → {doc['nation']['total'][-1]:,}")


def check(web_dir) -> list[tuple[str, str]]:
    """proyecciones.json is whole: one value per year in every series, shares within [0, 1], the rounded provinces
    within one person each of Spain; a WARN when a province's base differs from its Padrón population (states.json) by
    more than BASE_WARN, which a wrong code would do. Nothing to check on a map without the file."""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return []
    doc = json.loads(path.read_text())
    years, provs, nation, nat = doc["years"], doc["provinces"], doc["nation"], doc["national"]
    n, nn = len(years), len(nat["years"])
    bad = []
    places = [("Spain", nation)] + [(p["fips"], p) for p in provs]
    for name, p in places:
        if any(len(p.get(k) or []) != n for k in (*PEOPLE, "old65")):
            bad.append(f"{name}: a series is not {n} years long")
        elif any(not 0 <= v <= 1 for v in p["old65"]):
            bad.append(f"{name}: a share aged 65+ outside [0, 1]")
    if any(len(s["total"]) != nn for s in nat["scenarios"]) or len(nat["scenarios"]) != len(SCENARIOS) \
            or any(len(nat[k]) != nn - 1 for k in ("immigration", "emigration")):
        bad.append(f"the national series are not {nn} years ({nn - 1} for the flows) of {len(SCENARIOS)} scenarios")
    if not bad:
        for k in PEOPLE:
            for i, y in enumerate(years):
                off = sum(p[k][i] for p in provs) - nation[k][i]
                if abs(off) > len(provs):
                    bad.append(f"{k} {y}: the provinces add up to {off:+} people off Spain")
    if bad:
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:5]))]
    out = []
    states_path = web_dir / "states.json"
    if states_path.exists():
        pop = {s["fips"]: s.get("population") for s in json.loads(states_path.read_text())}
        far = [f"{p['fips']} ({p['total'][0]:,} vs {pop[p['fips']]:,})" for p in provs
               if pop.get(p["fips"]) and abs(p["total"][0] / pop[p["fips"]] - 1) > BASE_WARN]
        if far:
            out.append(("WARN", f"{FILE}.json: {len(far)} provinces whose {years[0]} base is more than "
                                f"{BASE_WARN:.0%} off their Padrón population: {', '.join(far[:5])}"))
    grow = sum(p["total"][-1] > p["total"][0] for p in provs)
    out.append(("NOTE", f"{FILE}.json: edition {doc['edition'][0]}-{doc['edition'][1]} published {doc['published']}; "
                        f"{grow} provinces grow and {len(provs) - grow} shrink by {years[-1]}"))
    out.append(("PASS", f"{FILE}.json: {len(provs)} provinces × {n} years, {len(nat['scenarios'])} scenarios × {nn} "
                        "years, the provinces add up to Spain"))
    return out
