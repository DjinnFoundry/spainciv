"""Tourists per resident: the lens «Turistas por vecino» (lenses.json) and turistas.json, the counts of each month
that the browser lens «Turistas del mes» and its panel read (web/js/ext/turistas; DECISIONS
A379-A381, E689-E691, F293). A helper of spain.py, which calls `lenses` and writes the file.

* The counts are INE's tourist trips of each month of 2025, by municipality of main destination
  (sources/es/ine_turismo_moviles.py): residents of Spain who come from another province (`domestic`) and foreign
  visitors (`foreign`). INE does not say in which month a trip that spans two counts. A trip is not a person on a
  given night: the copy says the trips INE counted, never «hay» (A380).
* A hex takes its share of each municipality's count by the residents it holds of it (spain_fiesta.hex_totals, the
  rule of «Viviendas turísticas»), so its ratio is the population-weighted mean of its municipalities'. A municipality
  or month INE leaves out (a hidden cell) counts 0 (E691).
* turistas.json holds counts and residents only, a row per land hex in world.json's order (A467); a hex without
  residents has null residents and no ratio. The ratio of a month and tab is computed in the browser
  (web/js/ext/turistas/model.js). The annual lens is the twelve months of both components over the same residents, so
  the two agree (a test ties them). Counts under 100 keep one decimal, the rest are whole, so a hex with few residents
  keeps its ratio.
* `top` lists the five municipalities with the most tourists per resident of each month and tab, among those with
  spain_expediciones.FLOOR residents or more; `domain` is the 1st-99th percentile of the hexes' non-zero ratios over
  every month and tab, rounded outward to 1, 2 or 5 × 10ⁿ (a display convention, E690). A row of a municipality in
  PASSAGE carries its kind, and the panel marks it (E691).
"""

from __future__ import annotations

import calendar
import json
import math
from pathlib import Path

from ..core.hexgrid import land_cells
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, read_web
from ..countries import active
from ..sources.es.ine_turismo_moviles import TABLES, YEAR
from ..sources.es.provinces import PROVINCES, display_name
from .fiesta_days import easter
from .spain_expediciones import FLOOR
from .spain_fiesta import hex_totals
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .texts_es import vintage

SOURCE = "ine_turismo_moviles"
SOURCES = [SOURCE]
FILE = "turistas"
COUNTRIES = ("es",)
LENS_ID = "turistas"
AFTER = "tourist_homes"
COMPONENTS = tuple(TABLES)  # ("domestic", "foreign")
TABS = ("all", "domestic", "foreign")
TOP = 5
TAIL = 0.01  # the colour scale spans the 1st-99th percentile of the hexes' non-zero ratios
SIZE_LIMIT_KB = 1000
SUM_TOLERANCE = 0.005  # the hexes of a month may differ from its municipalities by this share (rounding, off-map ones)
# Municipalities with a road border crossing ("border") or a motorway service area ("road") that lead some lists or
# expedition cards: a phone that spends its only night of a trip there counts as a trip with its main destination
# there, and the data does not say whether it was on its way elsewhere. A fact about the place, sourced in E691; the
# panel marks their rows and says the rule, the ranking stays INE's.
PASSAGE = {
    "17086": "border",  # La Jonquera: Le Perthus crossing (AP-7, N-II)
    "25059": "border",  # Bossòst: Portilhon pass to Bagnères-de-Luchon
    "37140": "border",  # Fuentes de Oñoro: Vilar Formoso crossing (A-62)
    "32053": "border",  # Oímbra: borders Chaves (Portugal)
    "20022": "road",    # Berastegi: A-15 (Leitzaran) rest area
    "31189": "road",    # Olazti/Olazagutía: A-1 service station, km 396
}
RAMP = ["#14213d", "#1f4e79", "#2a7f9e", "#57b3a0", "#b9d98c", "#f4e8a4", "#f2b05e"]


def keep(v: float) -> float:
    """A count as the file keeps it: one decimal under 100, whole from 100 up."""
    return round(v) if v >= 100 else round(v, 1)


def step(x: float, up: bool) -> float:
    """x > 0 rounded outward to 1, 2 or 5 × 10ⁿ (0.37 → 0.2 down, 0.5 up)."""
    e = math.floor(math.log10(x))
    marks = [m * 10 ** k for k in (e - 1, e, e + 1) for m in (1, 2, 5)]
    pick = min(v for v in marks if v >= x * (1 - 1e-12)) if up else max(v for v in marks if v <= x * (1 + 1e-12))
    return float(f"{pick:.6g}")


def tab_counts(doc: dict, tab: str, m: int) -> list[float]:
    """The counts of month index `m` (0-11) on each cell of the file for a tab: one component or both."""
    if tab == "all":
        return [a + b for a, b in zip(doc["domestic"][m], doc["foreign"][m])]
    return doc[tab][m]


def ratios(doc: dict, tab: str, m: int) -> list[float | None]:
    """Tourists per resident on each row of the file for a month and tab (what model.js paints), None without
    residents."""
    return [c / r if r else None for c, r in zip(tab_counts(doc, tab, m), doc["residents"])]


def annual(doc: dict) -> list[float | None]:
    """Each row's tourists of the year (both components) per resident, None without residents."""
    totals = [0.0] * len(doc["residents"])
    for comp in COMPONENTS:
        for month in doc[comp]:
            totals = [t + c for t, c in zip(totals, month)]
    return [t / r if r else None for t, r in zip(totals, doc["residents"])]


def domain(doc: dict) -> list[float]:
    vals = sorted(v for tab in TABS for m in range(12) for v in ratios(doc, tab, m) if v)
    lo, hi = vals[int(TAIL * (len(vals) - 1))], vals[int((1 - TAIL) * (len(vals) - 1))]
    return [step(lo, False), step(hi, True)]


def municipality_cells(weights: list) -> dict[int, list[int]]:
    """Index into world["counties"] → the hexes holding some of its residents."""
    out: dict[int, list[int]] = {}
    for cell, parts in enumerate(weights):
        for k, w in parts:
            if w > 0:
                out.setdefault(k, []).append(cell)
    return out


def top_lists(munis: dict, geoids: list[str], pops: list, cells_of: dict, names: dict[str, str]) -> dict:
    """{tab: [[≤5 rows] × 12]}: the municipalities with FLOOR residents or more and the most tourists per resident of
    each month, ties by name."""
    rows = [(k, g, p) for k, (g, p) in enumerate(zip(geoids, pops)) if p and p >= FLOOR and g in munis]
    out = {}
    for tab in TABS:
        comps = COMPONENTS if tab == "all" else (tab,)
        out[tab] = []
        for m in range(12):
            ranked = sorted(rows, key=lambda r: (-sum(munis[r[1]][c][m] for c in comps) / r[2], names.get(r[1], r[1])))
            out[tab].append([{"code": g, "name": names.get(g, g), "province": display_name(PROVINCES[g[:2]][1]),
                              "residents": p, "domestic": munis[g]["domestic"][m], "foreign": munis[g]["foreign"][m],
                              "cells": cells_of.get(k, []), **({"passage": PASSAGE[g]} if g in PASSAGE else {})}
                             for k, g, p in ranked[:TOP] if sum(munis[g][c][m] for c in comps) > 0])
    return out


def notes() -> dict:
    return {
        "interprovincial": tr(
            "Los viajes de residentes en España solo cuentan si van a otra provincia: el INE no publica los que se quedan "
            "en la suya. Los vecinos de Alicante que pasan el fin de semana en Benidorm no están; tampoco quien salta de "
            "una isla a otra dentro de Baleares o de una provincia canaria.",
            "Trips by residents of Spain count only when they go to another province: INE does not publish those that "
            "stay in their own. Residents of Alicante who spend the weekend in Benidorm are not in it, nor is anyone who "
            "hops between islands inside the Balearics or inside one Canary province."),
        "main_destination": tr(
            "Cada viaje cuenta una vez, en su destino principal: el municipio donde el teléfono pasó más noches (una "
            "noche es un teléfono visto entre las 22:00 y las 6:00). Por eso los municipios suman el total de España.",
            "Each trip counts once, in its main destination: the municipality where the phone spent most nights (a "
            "night is a phone seen between 22:00 and 06:00). That is why the municipalities add up to Spain."),
        "month": tr(
            "El INE da los viajes de cada mes y no dice en qué mes cuenta un viaje que empieza en uno y acaba en otro. "
            "Tres viajes de la misma persona en un mes cuentan tres veces (proyecto técnico del turismo receptor, "
            "apartado 4.1). La cifra dice cuántos viajes contó el INE, no cuánta gente había una noche cualquiera.",
            "INE gives the trips of each month and does not say in which month a trip that starts in one and ends in "
            "the next counts. Three trips by one person in a month count three times (technical project of inbound "
            "tourism, section 4.1). The figure is how many trips INE counted, not how many people were there on any "
            "night."),
        "phones": tr(
            "Se cuentan teléfonos móviles, no personas: dos teléfonos cuentan dos veces y quien viaja sin teléfono no "
            "cuenta. Los teléfonos extranjeros se cuentan a través de las operadoras españolas.",
            "Phones are counted, not people: two phones count twice and anyone travelling without one does not count. "
            "Foreign phones are counted through the Spanish operators."),
        "hidden": tr(
            "El INE oculta las cifras menores de 30 y las que se podrían deducir por diferencia; aquí cuentan 0. Lo "
            "oculto de toda España en el mes está en la tabla de arriba.",
            "INE hides figures under 30 and those that could be worked out by difference; here they count 0. What is "
            "hidden for all of Spain in the month is in the table above."),
        "weights": tr(
            "Un hexágono toma de cada municipio la parte de sus viajes que corresponde a los vecinos que tiene de él, "
            "así que su cifra es la media de sus municipios ponderada por población (la regla de «Viviendas "
            "turísticas»).",
            "A hex takes from each municipality the part of its trips that matches the residents it holds of it, so its "
            "figure is the population-weighted mean of its municipalities (the rule of “Tourist dwellings”)."),
        "domain": tr(
            "Los colores van del percentil 1 al 99 de los hexágonos con turistas, el mismo tramo para todos los meses y "
            "pestañas, redondeado a 1, 2 o 5; lo que queda fuera se pinta con el color del extremo. Es una convención de "
            "este mapa.",
            "The colours run from the 1st to the 99th percentile of the hexes with tourists, the same span for every "
            "month and tab, rounded to 1, 2 or 5; anything beyond takes the end colour. It is a convention of this "
            "map."),
        "border": tr(
            "Un teléfono que pasa en un municipio la única noche de su viaje cuenta como un viaje con destino principal "
            "en él, aunque siguiera camino a otro sitio. Los municipios con un paso de frontera (La Jonquera, Fuentes de "
            "Oñoro, Bossòst, Oímbra) o un área de servicio de autovía (Berastegi en la A-15, Olazti en la A-1) salen "
            "como los publica el INE y van marcados en las listas; el dato no dice a qué fue cada viaje.",
            "A phone that spends the only night of its trip in a municipality counts as a trip with its main destination "
            "there, even if it was on its way elsewhere. Municipalities with a border crossing (La Jonquera, Fuentes de "
            "Oñoro, Bossòst, Oímbra) or a motorway service area (Berastegi on the A-15, Olazti on the A-1) appear as INE "
            "publishes them and are marked in the lists; the data does not say what each trip was for."),
    }


def lenses(world: dict, weights: list, pops: list, padron_year: int) -> tuple[list[dict], dict]:
    """([the «Turistas por vecino» lens], {"turistas": turistas.json})."""
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    geoids = world["counties"]
    zeros = {c: [0] * 12 for c in COMPONENTS}
    munis = {g: src["municipalities"].get(g, zeros) for g, p in zip(geoids, pops) if p}
    padron = load_interim("ine_padron")["municipalities"]
    names = {g: padron[g]["display"] for g in munis if g in padron}

    # the hexes' counts of each month and component; the residents are the same for all of them (every municipality
    # with residents has a count, 0 where INE gives none)
    per: dict[str, list[list]] = {c: [] for c in COMPONENTS}
    residents = None
    for c in COMPONENTS:
        for m in range(12):
            totals = hex_totals({g: v[c][m] for g, v in munis.items()}, geoids, pops, weights)
            per[c].append(totals)
            residents = residents or totals
    cells = land_cells(world["owner"])  # the file's rows, which it leaves out (A467)
    people = [round(residents[i][1], 1) if residents[i] is not None else 0 for i in cells]
    year = src["year"]
    doc = {
        "version": 1, "source": SOURCE, "vintage": vintage(payload["vintage"]), "year": year,
        "padron_year": padron_year,
        "tables": src["tables"], "days": [calendar.monthrange(year, m)[1] for m in range(1, 13)],
        "easter_month": easter(year).month,
        "residents": [p or None for p in people],
        **{c: [[keep(per[c][m][i][0]) if p else 0 for i, p in zip(cells, people)] for m in range(12)] for c in COMPONENTS},
        "nation": src["nation"], "hidden": src["hidden"], "floor": FLOOR,
    }
    doc["domain"] = domain(doc)
    doc["top"] = top_lists(munis, geoids, pops, municipality_cells(weights), names)
    doc["notes"] = notes()

    values: list = [None] * len(world["owner"])
    for i, v in zip(cells, annual(doc)):
        if v is not None:
            values[i] = round(v, 2)
    spain_people = sum(p for p in pops if p)
    trips = sum(sum(src["nation"][c]) for c in COMPONENTS)
    rates = {g: sum(sum(munis[g][c]) for c in COMPONENTS) / p for g, p in zip(geoids, pops) if p and g in munis}
    lens = {
        "id": LENS_ID, "group": "life", "name": tr("Turistas por vecino", "Tourists per resident"),
        "icon": "l-tourist-homes", "emoji": "🧭",
        "unit": tr("viajes turísticos al año por vecino", "tourist trips a year per resident"),
        "format": "float", "decimals": 1, "scale": "log", "higher_is": "neutral", "ramp": RAMP, "source": SOURCE,
        "also_sources": ["ine_padron"],
        "description": tr(
            "Viajes turísticos de {year} con destino principal en el municipio, por cada vecino del "
            "Padrón ({padron}): los de residentes en España que llegan de otra provincia y los de visitantes "
            "extranjeros, medidos por el INE con teléfonos móviles (estadística experimental). Un viaje no es una "
            "persona: tres viajes en un año cuentan tres veces, y los que no salen de su provincia no cuentan. Quien "
            "pasa la única noche de su viaje en un paso de frontera o un área de servicio de autovía cuenta como un "
            "viaje a ese municipio. En un hexágono, la media de sus municipios ponderada por población.",
            "Tourist trips of {year} with the municipality as main destination, per resident in the Padrón "
            "({padron}): trips by residents of Spain who come from another province and by foreign visitors, measured "
            "by INE from mobile phones (experimental statistic). A trip is not a person: three trips in a year count "
            "three times, and trips that stay in their own province do not count. Anyone who spends the only night of "
            "a trip at a border crossing or a motorway service area counts as a trip to that municipality. In a hex, "
            "the population-weighted mean of its municipalities.").format(year=str(year), padron=str(padron_year)),
        "note": tr(
            "Las cifras menores de 30 que el INE oculta cuentan 0. Encabezan algunas listas municipios con un paso de "
            "frontera o un área de servicio de autovía (La Jonquera, Fuentes de Oñoro, Oímbra, Berastegi, "
            "Olazti): el dato no dice si esos viajes siguieron camino. Mes a mes, en «Turistas del mes».",
            "The figures under 30 that INE hides count 0. Some lists are led by municipalities with a border crossing "
            "or a motorway service area (La Jonquera, Fuentes de Oñoro, Oímbra, Berastegi, Olazti): "
            "the data does not say whether those trips went on elsewhere. Month by month, in “Tourists by month”."),
        "values": values, **national(trips / spain_people, "source", 2),
        "units": unit_figures("municipality", rates, 2),
    }
    return [lens], {FILE: doc}


def insert(lenses_list: list[dict], ours: list[dict]) -> None:
    """Put the lens right after «Viviendas turísticas»."""
    at = next(k for k, lens in enumerate(lenses_list) if lens["id"] == AFTER) + 1
    lenses_list[at:at] = ours


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """turistas.json against the land hexes and its own sums. Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build --country es)")]
    world = json.loads((Path(web_dir) / "world.json").read_text())
    lenses_doc = read_web(Path(web_dir), "lenses.json")  # with the values each lens keeps in its own file
    lens = next((l for l in lenses_doc["lenses"] if l["id"] == LENS_ID), None)
    return check_doc(json.loads(path.read_text()), world["owner"], path.stat().st_size, lens)


def check_doc(d: dict, owner: list[int], size: int = 0, lens: dict | None = None) -> list[tuple[str, str]]:
    """Twelve months of each component on every land hex (the file's rows, A467), residents positive or null (then
    every count 0), the hexes of each month adding up to its municipalities (Spain less the hidden cells) within
    SUM_TOLERANCE, the top lists above the floor and sorted, the annual lens equal to the file's twelve months and the
    size budget."""
    bad = []
    cells = land_cells(owner)
    n, people = len(cells), d.get("residents") or []
    if len(people) != n or any(r is not None and r <= 0 for r in people):
        bad.append("residents are not one positive figure or null per land hex")
    if d.get("days") != [calendar.monthrange(d.get("year", 2001), m)[1] for m in range(1, 13)]:
        bad.append(f"days are not {d.get('year')}'s")
    for c in COMPONENTS:
        months = d.get(c)
        if not (isinstance(months, list) and len(months) == 12 and all(len(m) == n for m in months)):
            bad.append(f"{c}: not twelve months of {n} land hexes")
            continue
        if len(people) == n and any(v for month in months for v, r in zip(month, people) if r is None):
            bad.append(f"{c}: a count on a hex without residents")
        for m in range(12):
            want = d["nation"][c][m] - d["hidden"][c][m]
            got = sum(months[m])
            if abs(got - want) > SUM_TOLERANCE * want:
                bad.append(f"{c} month {m + 1}: the hexes add up to {got:,.0f}, the municipalities to {want:,}")
    lo, hi = (d.get("domain") or [0, 0])
    if not 0 < lo < hi:
        bad.append(f"domain {d.get('domain')}")
    for tab in TABS:
        for m, rows in enumerate((d.get("top") or {}).get(tab) or [[]] * 12):
            comps = COMPONENTS if tab == "all" else (tab,)
            r = [sum(x[c] for c in comps) / x["residents"] for x in rows]
            if len(rows) > TOP or r != sorted(r, reverse=True) or any(x["residents"] < d.get("floor", FLOOR) for x in rows):
                bad.append(f"top {tab} month {m + 1}: more than {TOP}, unsorted or under the floor")
    if lens is not None and not bad:
        off = [i for i, v in zip(cells, annual(d)) if (lens["values"][i] is None) != (v is None)
               or v is not None and abs(lens["values"][i] - v) > 0.006]
        if off:
            bad.append(f"the lens {LENS_ID} differs from the file's twelve months on {len(off)} hexes")
    if size > SIZE_LIMIT_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_LIMIT_KB} kB")
    if bad:
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:5]))]
    return [("PASS", f"{FILE}.json: {d['year']}, {sum(1 for r in people if r)} hexes with residents × 12 months × {len(COMPONENTS)} components add up to the "
                     f"municipalities; {size / 1e3:.0f} kB")]
