"""migration.json: who moved where in Spain in one year, from INE's Estadística de Migraciones y Cambios de Residencia
(sources/es/migraciones.py; DECISIONS E211, E212).

* **Rates** (lenses migration_internal and migration_abroad): a place's balance of moves (arrivals minus departures)
  with the other Spanish municipalities, and with other countries, per 1,000 residents. The residents are the mean of
  the Padrón of 1 January of the year and of the next one. Municipalities of MIN_RESIDENTS or more on the Padrón of 1
  January of the year carry their own balance; the others of a province are pooled into its rest (the signed sum of
  their balances and of their residents), and each takes its unit's rate, as spain_daily's `listed_or_rest` does. A
  hex shows the population-weighted mean of its municipalities' rates, with the density lens's weights
  (spain.population_weights). The two lenses share one symmetric scale, [-m, m] with m the 98th percentile of |rate|
  over both lenses' land hexes, rounded up, so they can be compared.
* **Flows** (lens migration_flows, built in the browser): the moves between every pair of provinces, in the order of
  world.states, with each province's arrivals, departures, residents and balances (Spanish and foreign nationality).

The browser (web/js/ext/migration) builds the lenses from this file; docs/DATA_CONTRACTS.md has its contract.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.lang import Num, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import PROVINCES
from .lenses import _spread, nice
from .spain import population_weights
from .texts_es import vintage

REQUIRES = ["_world", "siane", "ine_padron", "ine_migraciones"]
PRODUCES = ["migration.json"]
COUNTRIES = ("es",)

FILE = "migration.json"
VERSION = 2
PER = 1000
# A municipality carries its own balance from this many residents (our cut-off). From one year to the next the
# interior balance of a municipality of about 5,000 residents changes by a median of 5.6 per 1,000, one of about
# 1,000 residents by 13 (69767, 2021-2024; DECISIONS E211): below it, a year's colour would be mostly chance.
MIN_RESIDENTS = 5000
CELL_UNITS = 3  # units a hex's tooltip lists, the most residents first
DOMAIN_TAIL = 0.02  # the share of |rate| over both lenses' land hexes beyond the scale's ends
# The lenses' colours are the browser's (web/js/ext/migration/model.js RAMPS), so the picker shows them before this file
# loads; the descriptions below name them: brown = the place lost people, teal = it gained.
RATES = ("internal", "abroad")
LENS_ID = {"internal": "migration_internal", "abroad": "migration_abroad"}
SOURCES = ["ine_migraciones", "ine_padron", "siane"]


def residents(padron: dict, codes, year: int) -> dict[str, float]:
    """Mean Padrón residents of 1 January `year` and `year` + 1 of each code (municipality or province); a code
    without both fails, so a year of EMCR published before the next Padrón stops the build instead of falling back."""
    out, missing = {}, []
    for code in codes:
        pop = (padron["municipalities"] if len(code) == 5 else padron["provinces"]).get(code, {}).get("pop", {})
        a, b = pop.get(str(year)), pop.get(str(year + 1))
        if a is None or b is None:
            missing.append(code)
        else:
            out[code] = (a + b) / 2
    if missing:
        raise RuntimeError(f"Padrón of 1 January {year} and {year + 1} missing for {len(missing)} places, e.g. "
                           f"{missing[:5]}: the rates need both")
    return out


def units_of(mig: dict, padron: dict, names: dict[str, str], year: int) -> tuple[list[dict], dict[str, int]]:
    """(units, municipality code → unit index): each municipality of MIN_RESIDENTS or more on 1 January `year`, named
    as the map names it (`names`, SIANE's), then the rest of each province (code None), its balances and residents
    the signed sums of its other municipalities. A province whose municipalities are all large has no rest."""
    pops = residents(padron, mig["municipalities"], year)
    units, index, rest = [], {}, {}
    for code, m in sorted(mig["municipalities"].items()):
        on_jan = padron["municipalities"][code]["pop"][str(year)]
        if on_jan >= MIN_RESIDENTS:
            index[code] = len(units)
            units.append({"code": code, "name": names[code], "province": code[:2],
                          "internal": m["internal"], "abroad": m["abroad"], "residents": round(pops[code])})
        else:
            r = rest.setdefault(code[:2], {"members": [], "internal": 0, "abroad": 0, "residents": 0.0})
            r["members"].append(code)
            for k in RATES:
                r[k] += m[k]
            r["residents"] += pops[code]
    for prov, r in sorted(rest.items()):
        for code in r["members"]:
            index[code] = len(units)
        units.append({"code": None, "name": None, "province": prov, "internal": r["internal"], "abroad": r["abroad"],
                      "residents": round(r["residents"])})
    return units, index


def rate(unit: dict, kind: str) -> float:
    return unit[kind] * PER / unit["residents"]


def cell_units(weights: list, geoids: list[str], index: dict[str, int]) -> list:
    """Per hex, the indices of the units its municipalities are in (up to CELL_UNITS, the most residents first)."""
    out = []
    for parts in weights:
        held: dict[int, float] = {}
        for k, w in parts:
            u = index.get(geoids[k])
            if u is not None and w > 0:
                held[u] = held.get(u, 0) + w
        out.append(sorted(held, key=lambda u: (-held[u], u))[:CELL_UNITS] or None)
    return out


def shared_domain(values: list[list], owner: list[int]) -> list[float]:
    """[-m, m]: m the (1 - DOMAIN_TAIL) percentile of |value| over the land hexes of every list, rounded up."""
    mags = sorted(abs(v) for vals in values for i, v in enumerate(vals) if v is not None and owner[i] >= 0)
    m = nice(mags[int((1 - DOMAIN_TAIL) * (len(mags) - 1))], True)
    return [-m, m]


def texts(year: int, n_own: int, share: float, m: float, spain: dict) -> dict:
    """The lenses' unit, descriptions and notes (Text)."""
    how = tr(
        "Datos del INE (Estadística de Migraciones y Cambios de Residencia, {year}): llegadas menos salidas por cada "
        "1.000 habitantes, con la media del Padrón a 1 de enero de {year} y de {next}. Los {n} municipios de {min} "
        "habitantes o más tienen su propio saldo ({share} de los residentes); los demás de cada provincia se suman en "
        "el resto de la provincia, que da su tasa a todos ellos. Un hexágono muestra la media de sus municipios "
        "ponderada por población. Las dos lentes de tasas usan la misma escala, de {lo} a +{m} por 1.000: los valores "
        "de fuera se pintan con los colores de los extremos.",
        "INE data (Estadística de Migraciones y Cambios de Residencia, {year}): arrivals minus departures per 1,000 "
        "inhabitants, over the mean of the Padrón of 1 January {year} and {next}. The {n} municipalities of {min} "
        "inhabitants or more have their own balance ({share} of residents); the others of each province are pooled "
        "into the rest of the province, which gives its rate to all of them. A hex shows the population-weighted mean "
        "of its municipalities. Both rate lenses use the same scale, from {lo} to +{m} per 1,000: values beyond are "
        "drawn at the end colours.",
    ).format(year=str(year), next=str(year + 1), n=n_own, min=MIN_RESIDENTS, m=Num(m, 1), lo=signed(-m, 1),
             share=tr(f"{share * 100:.0f} %", f"{share * 100:.0f}%"))
    small = tr("Un año de un municipio pequeño varía mucho: por eso los de menos de {min} habitantes van juntos.",
               "One year of a small municipality swings a lot: that is why those under {min} inhabitants are pooled.",
               ).format(min=MIN_RESIDENTS)
    return {
        "unit": tr("personas por 1.000 habitantes", "people per 1,000 inhabitants"),
        "internal": {
            "description": tr(
                "Saldo de los cambios de residencia con otros municipios de España: los que llegaron de otro municipio "
                "menos los que se fueron a otro. Marrón, la zona perdió gente; verde azulado, la ganó. En España "
                "suman cero: solo reparten a la gente. ",
                "Balance of changes of residence with other Spanish municipalities: people who came from another "
                "municipality minus those who left for another. Brown, the area lost people; teal, it gained. Across "
                "Spain they add up to zero: they only reshuffle people. ") + how,
            "note": tr("Cuenta también las mudanzas a otro municipio de la misma provincia, que el saldo de la provincia "
                       "con otras provincias no ve. ", "It also counts moves to another municipality of the same "
                       "province, which the province's balance with other provinces does not see. ") + small,
        },
        "abroad": {
            "description": tr(
                "Saldo de los cambios de residencia con el extranjero: los que llegaron de otro país menos los que se "
                "fueron a otro. En España, {net} personas en {year} ({rate} por 1.000). ",
                "Balance of changes of residence with other countries: people who came from abroad minus those who "
                "left for abroad. Spain: {net} people in {year} ({rate} per 1,000). ").format(
                net=signed(spain["abroad"]), year=str(year), rate=signed(spain["abroad"] * PER / spain["residents"], 1))
            + how,
            "note": tr("Cuenta los cambios de residencia que llegan al Padrón: quien se muda sin empadronarse no "
                       "cuenta. ", "It counts the changes of residence that reach the Padrón: people who move without "
                       "registering are left out. ") + small,
        },
        "flows": {
            "description": tr(
                "Personas que cambiaron su residencia de una provincia a otra en {year}, según el INE (Estadística de "
                "Migraciones y Cambios de Residencia): {total} en toda España. Elige una provincia (un clic en el "
                "mapa o la lista): las demás se pintan por cuántos llegaron de cada una, cuántos se fueron a cada una "
                "o el saldo, y los arcos la unen con sus ocho mayores. Llegan de y Se van a, en escala logarítmica, "
                "del color claro (pocos) al oscuro (muchos); Saldo, de marrón (la elegida perdió gente con esa provincia) a verde azulado (la ganó).",
                "People who moved their residence from one province to another in {year}, according to INE "
                "(Estadística de Migraciones y Cambios de Residencia): {total} across Spain. Pick a province (a "
                "click on the map or the list): the others are coloured by how many came from each, how many went "
                "to each, or the net, and arcs join it to its eight largest. Came from and Went to, on a log scale "
                "from light (few) to dark (many); Net, from brown (the chosen province lost people to that one) to teal (it gained).",
            ).format(year=str(year), total=spain["moves"]),
            "note": tr("Solo las mudanzas entre provincias: las de dentro de una provincia y las del extranjero no "
                       "salen en estos arcos.", "Moves between provinces only: those within a province and those "
                       "from or to abroad are not in these arcs."),
        },
    }


def signed(x: float, decimals: int | None = None):
    """'+1.394' / '−12.993' in each language (num, with a sign; 0 without one)."""
    t = tr("{v}", "{v}").format(v=Num(abs(x), decimals))
    return t.map(lambda s, _l: ("+" if x > 0 else "−" if x < 0 else "") + s)


def build() -> None:
    world = load_interim("_world")
    lau = load_interim("siane")
    padron = load_interim("ine_padron")
    mig_p = load_interim_payload("ine_migraciones")
    mig = mig_p["data"]
    year = mig["year"]
    geoids, owner, states = world["counties"], world["owner"], world["states"]
    unknown = sorted(set(mig["municipalities"]) - (set(padron["municipalities"]) & set(geoids)
                                                   & {m["geoid"] for m in lau["municipalities"]}))
    if unknown:
        raise RuntimeError(f"EMCR {year}: {len(unknown)} municipality codes not in the Padrón or SIANE, e.g. "
                           f"{unknown[:5]} (a new or merged municipality?)")
    if set(states) != set(PROVINCES):
        raise RuntimeError("world.states are not the 52 provinces")
    proj = active().world_projection(world)
    _, _, weights, _ = population_weights(world, proj, lau, padron)
    units, index = units_of(mig, padron, {m["geoid"]: m["name"] for m in lau["municipalities"]}, year)
    by_code = [index.get(g) for g in geoids]
    values = {k: _spread(weights, [None if u is None else rate(units[u], k) for u in by_code], 1) for k in RATES}
    for k in RATES:  # a hex on land with no municipality weight (none today) would read as no data
        values[k] = [v if owner[i] >= 0 else None for i, v in enumerate(values[k])]
    domain = shared_domain(list(values.values()), owner)
    prov_res = residents(padron, states, year)
    flows = [[mig["flows"][o][d] for d in states] for o in states]
    provinces = [{"fips": p, "in": sum(row[i] for row in flows), "out": sum(flows[i]), "residents": round(prov_res[p]),
                  "internal": mig["provinces"][p]["internal"], "abroad": mig["provinces"][p]["abroad"]}
                 for i, p in enumerate(states)]
    own = [u for u in units if u["code"]]
    total_res = sum(u["residents"] for u in units)
    spain = {"abroad": sum(p["abroad"]["total"] for p in provinces), "residents": sum(prov_res.values()),
             "moves": sum(map(sum, flows))}
    tx = texts(year, len(own), sum(u["residents"] for u in own) / total_res, domain[1], spain)
    lenses = {LENS_ID[k]: {"unit": tx["unit"], **tx[k], "domain": domain, "values": values[k]}
              for k in RATES}
    lenses["migration_flows"] = tx["flows"]
    doc = {
        "version": VERSION, "year": year, "vintage": vintage(mig_p["vintage"]), "sources": SOURCES,
        "min_residents": MIN_RESIDENTS, "provinces": provinces, "flows": flows, "units": units,
        "cell_units": cell_units(weights, geoids, index), "lenses": lenses,
    }
    write_web(FILE, doc)
    print(f"    {year}: {len(own)} municipalities of {MIN_RESIDENTS}+ ({len(units) - len(own)} provincial rests), "
          f"{spain['moves']} moves between provinces; rate scale ±{domain[1]} per 1,000")
    if (big := next((p for p in provinces if p["fips"] == "28"), None)) is not None:
        print(f"    Madrid: in {big['in']}, out {big['out']}, internal {rate_of(big, 'internal'):.2f}‰, "
              f"abroad {rate_of(big, 'abroad'):.2f}‰")


def rate_of(province: dict, kind: str) -> float:
    return province[kind]["total"] * PER / province["residents"]


# ------------------------------------------------------------------ check


def shape_errors(doc: dict, owner: list[int]) -> list[str]:
    """What breaks the contract of migration.json (docs/DATA_CONTRACTS.md), for a grid of len(owner) cells."""
    errs = []
    provinces, flows, units = doc.get("provinces") or [], doc.get("flows") or [], doc.get("units") or []
    n = len(provinces)
    if n != len(PROVINCES) or len(flows) != n or any(len(row) != n for row in flows):
        return [f"the flow matrix is not {len(PROVINCES)}×{len(PROVINCES)} ({len(flows)} rows, {n} provinces)"]
    if any(not isinstance(v, int) or v < 0 for row in flows for v in row):
        errs.append("a flow that is not a whole number ≥ 0")
    if any(flows[i][i] for i in range(n)):
        errs.append("moves from a province to itself (the diagonal is not 0)")
    for i, p in enumerate(provinces):
        if sum(flows[i]) != p["out"] or sum(row[i] for row in flows) != p["in"]:
            errs.append(f"{p['fips']}: row or column sum ≠ out/in")
        if p["in"] - p["out"] != p["internal"]["total"]:
            errs.append(f"{p['fips']}: in − out ≠ internal total")
        for k in RATES:
            if p[k]["spanish"] + p[k]["foreign"] != p[k]["total"]:
                errs.append(f"{p['fips']}: Spanish + foreign {k} ≠ total")
    if sum(p["internal"]["total"] for p in provinces):
        errs.append("the provinces' interior balances do not add up to 0")
    cells = doc.get("cell_units") or []
    if len(cells) != len(owner):
        errs.append(f"cell_units has {len(cells)} cells, the grid {len(owner)}")
    elif any(u is not None and (not isinstance(u, int) or not 0 <= u < len(units)) for us in cells for u in us or []):
        errs.append("a cell_units index out of range")
    for lid in LENS_ID.values():
        lens = (doc.get("lenses") or {}).get(lid) or {}
        vals, dom = lens.get("values") or [], lens.get("domain") or []
        if len(vals) != len(owner):
            errs.append(f"{lid}: {len(vals)} values, the grid has {len(owner)}")
            continue
        if land_nulls := sum(1 for i, v in enumerate(vals) if owner[i] >= 0 and v is None):
            errs.append(f"{lid}: {land_nulls} land hexes without a value")
        if any(v is not None and owner[i] < 0 for i, v in enumerate(vals)):
            errs.append(f"{lid}: values off land")
        if len(dom) != 2 or dom[0] != -dom[1] or dom[1] <= 0:
            errs.append(f"{lid}: domain {dom} is not symmetric about 0")
        if len(cells) == len(owner) and not errs:
            kind = lid.removeprefix("migration_")
            wrong = [i for i, us in enumerate(cells) if us and len(us) == 1 and vals[i] is not None
                     and abs(vals[i] - round(rate(units[us[0]], kind), 1)) > 0.051]
            if wrong:
                errs.append(f"{lid}: {len(wrong)} hexes held by one unit whose value is not that unit's rate "
                            f"(e.g. cell {wrong[0]})")
    return errs


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in (None, "es") and not path.exists():
        return []  # not Spain's map
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the migration lenses are off)")]
    doc = json.loads(path.read_text())
    if errs := shape_errors(doc, world.get("owner", [])):
        return [("FAIL", f"{FILE}: {e}") for e in errs[:10]]
    size = path.stat().st_size
    gz = len(gzip.compress(path.read_bytes()))
    own = sum(1 for u in doc["units"] if u["code"])
    return [("PASS", f"{FILE}: {doc['year']}, {sum(map(sum, doc['flows']))} moves between provinces, {own} "
                     f"municipalities of {doc['min_residents']}+ and {len(doc['units']) - own} provincial rests, rate "
                     f"scale ±{doc['lenses']['migration_internal']['domain'][1]}"),
            ("NOTE", f"{FILE} is {size / 1e3:.0f} kB ({gz / 1e3:.0f} kB gzipped; loaded when the panel opens)")]
