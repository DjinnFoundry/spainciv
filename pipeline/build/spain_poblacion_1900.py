"""Who lived where in 1900, and in each census up to 1991, on today's hexes (DECISIONS A352, E662-E664): the lens
«Habitantes: 1900 y hoy» (`poblacion_1900`, group people, right after the density) and partida_1900.json, the data of
the scenario «Tres ciudades en 1900» (web/js/ext/game/partida.js).

* **Units per census** (E662). INE publishes each census's figures for the municipalities as they were then
  (pipeline/sources/es/ine_poblacion_censos.py). For each census, spain_elecciones.units (E121) takes the codes with a
  figure that year to today's municipalities along the chains of absorptions, mergers and splits, the census date
  standing for the election day; the events are this source's (from the census of 1910 on) and ine_alteraciones'
  (its yearly pages: Pueblonuevo del Guadiana in 2000, Usansolo in 2023). A part of a municipality's land that moved to
  another one, both still there today (TRANSFIERE / RECIBE, «incorpora parte de»), joins the two units for the
  censuses before the move, so every unit's figure is a sum INE published. Units with no municipality of today (a
  village under a reservoir) are `left_out`, listed with their residents.
* **Figures** (E664). Población de derecho, the residents, the concept nearest to the Padrón's; where a page gives only
  the población de hecho for that census, that one, and the code is listed in `hecho_used`. Spain's total of a census
  is the sum of INE's province totals (Ceuta and Melilla, without a province page, their own).
* **Hexes**. Each unit is spread over its hexes with the Padrón weights every municipal lens uses
  (spain.population_weights, as E121): pop_hex(Y) = Σ_u pop_u(Y) × part_u(hex), part_u(hex) = Σ_{m∈u} w(m, hex) ÷
  Σ_{m∈u} w(m). The integers are rounded by largest remainder to the units' sum.
* **Lens** (E663): today's residents ÷ those of 1900 on each hex, Σ_u Padrón_u × part_u ÷ Σ_u pop1900_u × part_u, on a
  diverging log scale centred on 1 (as many as in 1900). Spain's figure (`national`) is the Padrón ÷ Spain's 1900
  total. One tooltip line per unit (`places_from`).
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.lang import Num, Text, tr
from ..core.store import load_interim, load_interim_payload, read_web, write_web
from ..countries import active
from ..sources.es.ine_poblacion_censos import YEARS, province_gaps
from . import spain_elecciones
from .lenses import places_file
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .texts_es import vintage

LENS = "poblacion_1900"
AFTER = "density"  # the lens goes right after it
PLACES = "poblacion_1900_municipios"  # the tooltip lines (places_from)
FILE = "partida_1900.json"
SCENARIO = "1900"
VERSION = 1
SOURCES = ["ine_poblacion_censos", "ine_alteraciones", "ine_padron"]
REQUIRES = ["_world", "siane", *SOURCES, "world.json"]
PRODUCES = [FILE]
COUNTRIES = ("es",)
BASE_YEAR = YEARS[0]
# The date of each census (INE's methodology): 31 December up to 1970, 1 March in 1981 and 1991.
CENSUS_DATES = {y: (f"{y}-03-01" if y >= 1981 else f"{y}-12-31") for y in YEARS}
NAMED = 4  # a tooltip line names this many municipalities of a unit, then how many more
CENTURY_GAP = 2  # the «Adivina el hexágono» clue: twice or half the 1900 residents or more (a convention, E664)
SIZE_MAX = 600_000  # bytes partida_1900.json may take, raw (check)
# Diverging, centred on 1 (as many residents as in 1900): rust where the place emptied, teal where it filled; the
# middle stop is light enough for both themes' sea and dark enough for the light theme's land.
RAMP = ["#7d2f1e", "#b65a35", "#dca277", "#ece0c6", "#93c4bb", "#3f8f94", "#1d4c66"]

NOTES = {
    "derecho": tr("Las cifras de cada censo son la población de derecho, los residentes, que es lo más parecido al "
                  "Padrón de hoy. Si un municipio solo tiene población de hecho en ese censo, se usa esa.",
                  "Each census's figures are the resident population, the nearest thing to today's "
                  "Padrón. Where a municipality has only the population present on the census day, that "
                  "one is used."),
    "units": tr("Cada censo da los municipios tal como eran. Los que después se unieron o se separaron se cuentan "
                "juntos en todos los censos, y su gente se reparte entre sus hexágonos según cómo vive hoy.",
                "Each census gives the municipalities as they were. Those that later merged or split are counted "
                "together in every census, and their people are shared among their hexes by where people live today."),
    "off": tr("En 1900 no hay cifras por municipio de empleo, investigación ni producción, así que en este escenario "
              "solo puntúan los habitantes. Comida, Producción, Ciencia, Cultura, el entorno, el oro y la victoria por "
              "Patrimonio no cuentan, y las listas de bienes de interés cultural y museos son de hoy.",
              "In 1900 there are no figures per municipality for jobs, research or output, so in this scenario only "
              "the residents score. Food, Production, Science, Culture, the entorno, gold and the Heritage victory do "
              "not count, and the lists of protected heritage and museums are today's."),
}


# --- units ----------------------------------------------------------------------------------------------------------

def pop_of(m: dict, year: int) -> tuple[int | None, bool]:
    """(a municipality's residents in `year`, whether the figure is the población de hecho)."""
    y = str(year)
    if m["derecho"].get(y) is not None:
        return m["derecho"][y], False
    if m["hecho"].get(y) is not None:
        return m["hecho"][y], True
    return None, False


def all_events(censos: dict, alteraciones: dict) -> list[dict]:
    """This source's events and ine_alteraciones' (the same change once: its yearly pages carry a date of effect)."""
    seen, out = set(), []
    for e in sorted(censos["events"] + alteraciones["events"], key=lambda e: e.get("effective") is None):
        key = (e["code"], e["kind"], tuple(e.get("into", e.get("from", []))))
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


def census_units(munis: dict, current: list[str], events: list[dict], transfers: list[dict], year: int) -> dict:
    """The units of census `year` on today's municipalities: {units: [{codes, current, pop}], left_out: [{code, name,
    pop}], no_unit: today's codes without one, joined: how many transfers joined two units, hecho: codes whose figure
    is the población de hecho}. spain_elecciones.units does the chains; a transfer recorded after this census joins
    the units of its two municipalities."""
    figure, hecho = {}, []
    for code, m in munis.items():
        v, is_hecho = pop_of(m, year)
        if v is not None:
            figure[code] = v
            if is_hecho:
                hecho.append(code)
    made = spain_elecciones.units(set(figure), current, events, CENSUS_DATES[year])
    groups = [{"codes": list(u["codes"]), "current": list(u["current"])} for u in made["units"]]
    where = {c: k for k, u in enumerate(groups) for c in u["codes"] + u["current"]}
    joined, ds = 0, spain_elecciones.DisjointSet()
    for t_ in transfers:
        if year >= t_["between_censuses"][1]:
            continue  # this census already counts the land where it is today
        a, b = where.get(t_["code"]), where.get(t_["other"])
        if a is not None and b is not None and ds.find(a) != ds.find(b):
            ds.union(a, b)
            joined += 1
    merged: dict[int, dict] = {}
    for k, u in enumerate(groups):
        m = merged.setdefault(ds.find(k), {"codes": [], "current": []})
        m["codes"] += u["codes"]
        m["current"] += u["current"]
    out = [{"codes": sorted(m["codes"]), "current": sorted(m["current"]),
            "pop": sum(figure[c] for c in m["codes"])} for m in merged.values()]
    out.sort(key=lambda u: u["current"][0])
    left = [{"code": c, "name": munis[c]["name"], "pop": figure[c]} for c in made["left_out"]]
    return {"units": out, "left_out": left, "no_unit": made["no_result"], "joined": joined, "hecho": sorted(hecho)}


def spain_total(censos: dict, year: int) -> int:
    """Spain's residents in census `year`: INE's province totals, Ceuta's and Melilla's own figures (they have no
    province page)."""
    y = str(year)
    total = 0
    for p in (f"{k:02d}" for k in range(1, 53)):
        prov = censos["provinces"].get(p)
        if prov is not None:
            total += prov["derecho"].get(y) or prov["hecho"][y]
        else:
            total += pop_of(censos["municipalities"][f"{p}001"], year)[0]
    return total


# --- hexes ----------------------------------------------------------------------------------------------------------

def unit_parts(units: list[dict], counties: list[str], weights: list) -> list[dict[int, float]]:
    """Each unit's {cell: part}: Σ_{m∈u} w(m, cell) ÷ Σ_{m∈u} w(m); {} for a unit with no weight on the map."""
    index = {g: k for k, g in enumerate(counties)}
    cells_of: dict[int, list] = defaultdict(list)
    for i, parts in enumerate(weights):
        for k, p in parts:
            cells_of[k].append((i, p))
    out = []
    for u in units:
        spread: dict[int, float] = defaultdict(float)
        for c in u["current"]:
            if c in index:
                for i, p in cells_of[index[c]]:
                    spread[i] += p
        whole = sum(spread.values())
        out.append({i: p / whole for i, p in spread.items()} if whole else {})
    return out


def hex_people(units: list[dict], parts: list[dict], n: int) -> list[float]:
    """Σ_u pop_u × part_u(cell) for each of the n cells."""
    out = [0.0] * n
    for u, part in zip(units, parts):
        for i, f in part.items():
            out[i] += u["pop"] * f
    return out


def rounded(values: list[float], cells: list[int]) -> list[int]:
    """The land cells' figures as whole numbers that add up to their rounded sum (largest remainder)."""
    from .spain_partida import largest_remainder  # spain_partida imports spain, which imports this module

    got = [values[c] for c in cells]
    return largest_remainder(got, round(sum(got)))


# --- the lens -------------------------------------------------------------------------------------------------------

def ratios(today: list[float], then: list[float]) -> list[float | None]:
    """Today's residents ÷ those of 1900 per hex, None where 1900 has nobody."""
    return [None if not b else (round(a / b, 2) if a / b < 10 else round(a / b, 1)) for a, b in zip(today, then)]


def log_domain(values: list) -> list[float]:
    """[1/d, d], d the power of two above the 98th percentile of |log2(value)|."""
    logs = sorted(abs(math.log2(v)) for v in values if v)
    p98 = logs[min(len(logs) - 1, int(0.98 * len(logs)))]
    d = 2 ** max(1, math.ceil(p98))
    return [1 / d, d]


def ratio_decimals(r: float) -> int:
    """Decimals a ratio is written with: two below 1 (0,25), one up to 100 (6,5), none above."""
    return 2 if r < 1 else 1 if r < 100 else 0


def names_text(names: list[str]) -> str:
    """«A, B, C, D…» past NAMED names."""
    return ", ".join(names[:NAMED]) + ("…" if len(names) > NAMED else "")


def unit_line(u: dict, munis: dict, display: dict[str, str], padron: dict[str, int], year: int) -> Text:
    """A tooltip line: «Cercedilla: 1122 habitantes en 1900, 7315 en 2025 (6,5 veces)». A unit of several
    municipalities names today's and those of 1900."""
    today = sorted(u["current"], key=lambda c: -padron.get(c, 0))
    then = sorted(u["codes"], key=lambda c: -pop_of(munis[c], BASE_YEAR)[0])
    now = sum(padron.get(c, 0) for c in today)
    r = now / u["pop"] if u["pop"] else None
    lead = display.get(today[0], today[0])
    names_now = [display.get(c, c) for c in today]
    names_then = [munis[c]["name"] for c in then]
    if len(today) == 1 and len(then) == 1:
        who = tr("{a}", "{a}").format(a=lead)
    elif len(today) == 1:
        others = [n for c, n in zip(then, names_then) if c != today[0]]
        who = tr("{a}, con {b} (municipios en 1900)", "{a}, with {b} (municipalities in 1900)").format(
            a=lead, b=names_text(others))
    else:
        who = tr("{a} (un solo municipio en 1900: {b})", "{a} (one municipality in 1900: {b})").format(
            a=names_text(names_now), b=names_text(names_then)) if len(then) == 1 else \
            tr("{a} (en 1900, {b})", "{a} (in 1900, {b})").format(a=names_text(names_now), b=names_text(names_then))
    figures = tr("{n} habitantes en 1900, {m} en {y}", "{n} residents in 1900, {m} in {y}").format(
        n=u["pop"], m=now, y=str(year))
    times = tr(" ({r} veces)", " ({r} times)").format(r=Num(r, ratio_decimals(r))) if r else ""
    return who + tr(": ", ": ") + figures + times


def description(year: int, spain_then: int, spain_now: int, n_units: int, joined: int, left: list[dict]) -> Text:
    left_pop = sum(x["pop"] for x in left)
    moved = ("" if not joined else
             tr(" Una de esas uniones se debe a un trozo de término que pasó de un municipio a otro.",
                " One of those joins comes from a part of a municipality's land that moved to another.") if joined == 1
             else tr(" {n} de esas uniones se deben a trozos de término que pasaron de un municipio a otro.",
                     " {n} of those joins come from parts of a municipality's land that moved to another.").format(n=joined))
    return tr(
        "Cuántas personas viven hoy en cada hexágono por cada una que vivía allí en 1900. Por encima de 1, el sitio se "
        "ha llenado; por debajo, se ha vaciado. Las cifras de 1900 son la población de derecho del censo del 31 de "
        "diciembre de 1900 para cada municipio tal como era entonces (INE, «Alteraciones de los municipios en los "
        "Censos de Población desde 1842»). Las de hoy son las del Padrón del 1 de enero de {year}. Los municipios que "
        "se han unido o separado desde 1900 se cuentan juntos: hay {units} unidades, y cada línea del recuadro las "
        "nombra.{joined} La gente de cada unidad se reparte entre sus hexágonos según dónde vive hoy, así que dentro de"
        " una unidad todos los hexágonos tienen la misma cifra. España tenía {then} habitantes en 1900 y {now} en "
        "{year}. {left} habitantes de 1900 vivían en municipios que no tienen sucesor hoy, como pueblos bajo un "
        "embalse, y quedan fuera del mapa. Un censo y un padrón no cuentan igual: el censo cuenta a la gente en un día,"
        " el padrón es un registro.",
        "How many people live on each hex today for each one who lived there in 1900. Above 1, the place has filled; "
        "below, it has emptied. The 1900 figures are the resident population of the census of 31 "
        "December 1900 for each municipality as it was then (INE, «Alteraciones de los municipios en los Censos de "
        "Población desde 1842»). Today's are the Padrón of 1 January {year}. Municipalities that have merged or split "
        "since 1900 are counted together: there are {units} units, and each line of the box names them.{joined} Each "
        "unit's people are shared among its hexes by where people live today, so within a unit every hex has the same "
        "figure. Spain had {then} residents in 1900 and {now} in {year}. {left} residents of 1900 lived in "
        "municipalities with no successor today, such as villages under a reservoir, and are left off the map. A census"
        " and a register do not count the same way: the census counts people on one day, the Padrón is a register.").format(
        year=str(year), units=n_units, joined=moved, then=spain_then, now=spain_now, left=left_pop)


def lens(world: dict, weights: list, padron: dict) -> tuple[dict, dict]:
    """The lens (spain.py puts it right after the density) and its places_from file."""
    censos, alt = load_interim("ine_poblacion_censos"), load_interim("ine_alteraciones")
    year, munis = padron["year"], censos["municipalities"]
    padron_now = {c: m["pop"][str(year)] for c, m in padron["municipalities"].items() if m["pop"].get(str(year))}
    current = sorted(padron_now)
    made = census_units(munis, current, all_events(censos, alt), censos["transfers"], BASE_YEAR)
    counties, n = world["counties"], len(weights)
    parts = unit_parts(made["units"], counties, weights)
    then = hex_people(made["units"], parts, n)
    today = hex_people([{**u, "pop": sum(padron_now.get(c, 0) for c in u["current"])} for u in made["units"]], parts, n)
    values = ratios(today, then)
    display = {c: m["display"] for c, m in padron["municipalities"].items()}
    lines = [unit_line(u, munis, display, padron_now, year) for u in made["units"]]
    held: list[list[int]] = [[] for _ in range(n)]
    for k, p in enumerate(parts):
        for i in p:
            held[i].append(k)
    labels = [sorted(ks, key=lambda k: -parts[k][i] * made["units"][k]["pop"]) or None for i, ks in enumerate(held)]
    spain_then, spain_now = spain_total(censos, BASE_YEAR), padron["nation"][str(year)]
    single = {u["current"][0]: sum(padron_now.get(c, 0) for c in u["current"]) / u["pop"]
              for u in made["units"] if len(u["current"]) == 1 and u["pop"]}
    out = {
        "id": LENS, "group": "people", "name": tr("Habitantes: 1900 y hoy", "Residents: 1900 and today"),
        "icon": "l-people", "emoji": "🕰️", "format": "float", "max_decimals": 2, "scale": "log",
        "unit": tr("veces los habitantes de 1900", "times the residents of 1900"),
        "ramp": RAMP, "domain": log_domain(values), "higher_is": "neutral",
        "reference": {"value": 1, "label": tr("como en 1900", "as in 1900")},
        "source": "ine_poblacion_censos", "also_sources": ["ine_padron", "ine_alteraciones"],
        "places_from": PLACES, "touch_details": True,
        "note": tr("Censo de 1900 (población de derecho) frente al Padrón de {y}.",
                   "Census of 1900 (resident population) against the Padrón of {y}.").format(y=str(year)),
        "description": description(year, spain_then, spain_now, len(made["units"]), made["joined"], made["left_out"]),
        "values": values, **national(spain_now / spain_then, "source", 2),
        "units": unit_figures("municipality", single, 2),
    }
    return out, places_file(lines, labels)


# --- partida_1900.json ------------------------------------------------------------------------------------------------

def model_id(doc_: dict, world: dict) -> str:
    """Six base-36 characters of a sha256 over the game's inputs (A131): this file's figures and the grid."""
    from .spain_partida import short_id  # spain_partida imports spain, which imports this module

    return short_id({"file": {k: doc_[k] for k in ("years", "cells", "pop", "spain_pop")},
                     "world": [world["owner"], world["grid"]]})


def doc(world: dict, weights: list, padron: dict, censos: dict, alt: dict, vintages: dict) -> tuple[dict, dict]:
    """(the file without its id, the build's report per census)."""
    owner, counties = world["owner"], world["counties"]
    cells = [c for c, o in enumerate(owner) if o >= 0]
    year = padron["year"]
    current = sorted(c for c, m in padron["municipalities"].items() if m["pop"].get(str(year)))
    events = all_events(censos, alt)
    pop, placed, left, hecho, report = {}, {}, {}, set(), {}
    for y in YEARS:
        made = census_units(censos["municipalities"], current, events, censos["transfers"], y)
        parts = unit_parts(made["units"], counties, weights)
        on_map = [u for u, p in zip(made["units"], parts) if p]
        pop[str(y)] = rounded(hex_people(made["units"], parts, len(owner)), cells)
        placed[str(y)] = sum(u["pop"] for u in on_map)
        left[str(y)] = made["left_out"] + [{"code": c, "name": censos["municipalities"][c]["name"],
                                            "pop": pop_of(censos["municipalities"][c], y)[0]}
                                           for u, p in zip(made["units"], parts) if not p for c in u["codes"]]
        hecho |= set(made["hecho"])
        report[y] = made
    out = {
        "version": VERSION, "scenario": SCENARIO, "sources": SOURCES, "vintage": vintages,
        "years": list(YEARS), "census_dates": {str(y): d for y, d in CENSUS_DATES.items()}, "cells": cells,
        "pop": pop, "spain_pop": {str(y): spain_total(censos, y) for y in YEARS}, "placed": placed,
        "left_out": left, "hecho_used": sorted(hecho), "notes": NOTES,
    }
    return out, report


def build() -> None:
    from .spain import population_weights

    world = load_interim("_world")
    lau = load_interim("siane")
    padron_p = load_interim_payload("ine_padron")
    censos_p = load_interim_payload("ine_poblacion_censos")
    alt = load_interim("ine_alteraciones")
    censos = censos_p["data"]
    if bad := reconcile(censos):
        raise ValueError("ine_poblacion_censos does not add up to INE's province totals: " + "; ".join(bad[:10]))
    proj = active().world_projection(world)
    _, _, weights, _ = population_weights(world, proj, lau, padron_p["data"])
    vintages = {"censos": vintage(censos_p["vintage"]), "padron": vintage(padron_p["vintage"])}
    out, report = doc(world, weights, padron_p["data"], censos, alt, vintages)
    web_world = read_web(active().web_data_dir, "world.json")
    out = {"version": out.pop("version"), "id": model_id(out, web_world), **out}
    for y, made in report.items():
        big = max(made["units"], key=lambda u: len(u["codes"]))
        print(f"    {y}: {len(made['units'])} units, placed {out['placed'][str(y)]:,} of {out['spain_pop'][str(y)]:,}; "
              f"{made['joined']} transfers joined; left out {sum(x['pop'] for x in out['left_out'][str(y)]):,} "
              f"({len(out['left_out'][str(y)])} codes); largest unit {big['current'][0]} with {len(big['codes'])} "
              f"codes; {len(made['no_unit'])} of today's municipalities without a unit")
    print(f"    id {out['id']}; {len(out['hecho_used'])} codes counted by their población de hecho")
    write_web(FILE, out)


# --- checks ---------------------------------------------------------------------------------------------------------

def reconcile(censos: dict) -> list[str]:
    """The province totals against their municipalities (ine_poblacion_censos.province_gaps)."""
    return province_gaps(censos["municipalities"], censos["provinces"])


def problems(doc_: dict, owner: list[int]) -> list[str]:
    out = []
    land = [c for c, o in enumerate(owner) if o >= 0]
    if doc_.get("cells") != land:
        out.append(f"cells must be the {len(land)} land cells in order")
    if doc_.get("years") != list(YEARS):
        out.append(f"years must be {list(YEARS)}")
    if doc_.get("scenario") != SCENARIO:
        out.append(f"scenario must be {SCENARIO!r}")
    for y in map(str, YEARS):
        row = doc_.get("pop", {}).get(y)
        if not isinstance(row, list) or len(row) != len(land) or any(not isinstance(v, int) or v < 0 for v in row):
            out.append(f"pop {y}: one whole number ≥ 0 per land cell")
            continue
        placed, spain = doc_["placed"].get(y), doc_["spain_pop"].get(y)
        if sum(row) != placed:
            out.append(f"pop {y}: the hexes hold {sum(row):,}, the placed units {placed:,}")
        left = sum(x["pop"] for x in doc_["left_out"].get(y, []))
        if placed is None or spain is None or placed + left > spain:
            out.append(f"pop {y}: placed {placed} and left out {left} exceed Spain's {spain}")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """partida_1900.json against the grid, its id and size; the lens's place and Spain figure; and, with the interims,
    the province reconciliation."""
    web = Path(web_dir)
    path = web / FILE
    if not path.exists():
        return []
    doc_ = json.loads(path.read_text())
    world = read_web(web, "world.json")
    bad = problems(doc_, world["owner"])
    if doc_.get("id") != (want := model_id(doc_, world)):
        bad.append(f"id {doc_.get('id')} is not the one its inputs give ({want})")
    if (size := path.stat().st_size) > SIZE_MAX:
        bad.append(f"{size:,} bytes, over {SIZE_MAX:,}")
    lenses = [l["id"] for l in read_web(web, "lenses.json")["lenses"]]
    if LENS not in lenses or lenses.index(LENS) != lenses.index(AFTER) + 1:
        bad.append(f"the {LENS} lens must come right after {AFTER}")
    else:
        the = next(l for l in read_web(web, "lenses.json")["lenses"] if l["id"] == LENS)
        try:
            padron = load_interim("ine_padron")
        except FileNotFoundError:
            padron = None
        if padron is not None:
            want_n = round(padron["nation"][str(padron["year"])] / doc_["spain_pop"][str(BASE_YEAR)], 2)
            if the.get("national") != want_n:
                bad.append(f"{LENS}: national {the.get('national')}, Padrón ÷ 1900 gives {want_n}")
    try:
        censos = load_interim("ine_poblacion_censos")
    except FileNotFoundError:
        censos = None
    gaps = reconcile(censos) if censos else []
    out = [("FAIL", f"{FILE}: {m}") for m in bad] + [("FAIL", f"ine_poblacion_censos: {g}") for g in gaps]
    if out:
        return out
    left = {y: sum(x["pop"] for x in v) for y, v in doc_["left_out"].items()}
    shares = ", ".join(f"{y}: {doc_['placed'][y] / doc_['spain_pop'][y]:.3%}" for y in map(str, YEARS))
    return [("PASS", f"{FILE}: {len(doc_['cells'])} land hexes, censuses {YEARS[0]}-{YEARS[-1]} placed on them "
                     f"({shares} of Spain), left out {left}, {len(doc_['hecho_used'])} by hecho, id {doc_['id']}"
                     + ("; every province adds up to INE's total" if censos else ""))]
