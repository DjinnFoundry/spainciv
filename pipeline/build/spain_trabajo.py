"""Spain's labour market and wages: four lenses in the Prosperity group, and the month files of the two monthly ones
for web/js/ext/trabajo (DECISIONS E141-E144).

* **Registered unemployment** (`registered_unemployment`): SEPE's job seekers registered as unemployed at the end of
  each month (sources/es/sepe_paro.py) per 100 residents aged 15–64 on 1 January of that year. A proxy: SEPE counts
  people aged 16 and over, the denominator includes the 15-year-olds (INE publishes the population by municipality in
  five-year groups), and it is neither the EPA rate nor the census rate the panels show.
* **Affiliations** (`affiliates`): Social Security affiliations on the last day of each month
  (sources/es/ss_afiliados.py), per 100 residents aged 15–64. Employees count where their employer's contribution
  account is and the self-employed where they live, so head-office towns pass 100; someone with two jobs counts twice;
  a `>=N` total counts N, the least the Social Security publishes.
* **Residents aged 15–64**: the Padrón by five-year group (table 33570) until 2020, the Annual Population Census (table
  65034) from 2021 (`CENSUS_FROM`). A month takes its year's 1 January.
* **Codes** (E144, sources/es/data/municipios_cambios.csv): each month the source's codes are joined into units: a code
  that is a map municipality, an old code with the map municipalities it became (a merger adds its old units), and a
  parent with a municipality segregated from it while that one has no row of its own (nor an old code recoded to it)
  or no residents of its own in that year's denominators.
  A unit's rate is its counts ÷
  its residents aged 15–64 (every code of the unit in that year's Padrón or census) and goes to every map municipality
  in it. A unit with a hidden part (`<5`) has no rate. A code that is neither a map municipality nor in the table and
  has figures fails the build; a map municipality without a unit has no rate, and `uncovered` lists it with the first
  and last month it had none.
* **Hexes**: Σ counts ÷ Σ residents aged 15–64 over each hex's share of its municipalities' residents (spain_fiesta's
  hex_totals, E107), so a municipality without a rate is left out of both sums. The colour scale (`domain`) is fixed
  over every month, so a colour reads the same in any month.
* **Wage share** (`wage_share`): INE ADRH table 30825, wages as a share of residents' gross income. A hex is Σ wages ÷
  Σ gross income of its municipalities: each one's gross income is its Padrón residents of the ADRH year × its gross
  income per person (table 30824), its wages that × its share.
* **Mean wage** (`wage`): the AEAT's mean wage per wage earner by province of residence (sources/es/aeat_mercado.py);
  every municipality takes its province's, the rule of the home lens (E49). The foral provinces have none.

spain.py calls lenses() with its hex weights and writes the files it returns (trabajo.json and one trabajo_YYYY.json
a year): the weights are the ones every municipal lens uses, made once there.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from ..core.lang import Num, tr
from ..core.store import load_interim_payload
from ..sources.es.sepe_paro import month_name
from . import lens_files
from .lenses import _spread, percentile_domain
from .spain_fiesta import hex_totals
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .texts_es import vintage

SOURCES = ["sepe_paro", "ss_afiliados_municipios", "ine_padron_edad", "ine_censo_edad", "ine_adrh", "ine_adrh_fuentes",
           "aeat_mercado_trabajo"]
COUNTRIES = ("es",)
FILE = "trabajo"
PRODUCES = [f"{FILE}.json"]  # and trabajo_<YYYY>.json for each year of the series
CHANGES = Path(__file__).resolve().parent.parent / "sources" / "es" / "data" / "municipios_cambios.csv"
KINDS = frozenset({"fusion", "segregacion", "recodificacion", "antiguo_municipio", "entidad", "sin_destino"})
CENSUS_FROM = 2021  # the first year of residents aged 15–64 from the census (65034); the Padrón (33570) before
PER = 100
PARO_SCALE = 10  # the month files keep the unemployment rate × 10 as integers (one decimal)
MONTHLY = {"registered_unemployment": ("sepe_paro", 1), "affiliates": ("ss_afiliados_municipios", 0)}  # lens → (source, decimals)
RAMPS = {
    "registered_unemployment": ["#123a2c", "#2f6b46", "#8c9a4a", "#d0a347", "#e0723b", "#b8323a"],
    "affiliates": ["#2c2a5a", "#3d4f9a", "#3f86b8", "#4fb3b8", "#9bd8b0", "#eef5c8"],
    "wage_share": ["#2a1b3d", "#55306b", "#8a4f86", "#c27a8e", "#e8b29a", "#fbe7c6"],
    "wage": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
}


class Change(NamedTuple):
    fuente: str  # "todas", "sepe" or "ss"
    codigo: str  # the source's code (a segregation's parent)
    destino: tuple[str, ...]  # the map municipalities it becomes (a segregation's new municipality); () for sin_destino
    tipo: str
    fecha: str = ""  # the change's date (YYYY-MM-DD), "" when the file gives none


def load_changes(path: Path = CHANGES) -> list[Change]:
    """The code crosswalk (municipios_cambios.csv); a kind not in KINDS, or a destination missing or present against
    its kind, fails."""
    out = []
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ch = Change(r["fuente"], r["codigo"], tuple(r["destino"].split()), r["tipo"], r["fecha"])
            if ch.tipo not in KINDS or ch.fuente not in ("todas", "sepe", "ss") or bool(ch.destino) == (ch.tipo == "sin_destino"):
                raise ValueError(f"{path.name}: bad row {r}")
            out.append(ch)
    return out


def changes_for(changes: list[Change], source: str) -> list[Change]:
    """The rows that apply to a source ("sepe" or "ss")."""
    return [c for c in changes if c.fuente in ("todas", source)]


def month_units(rows: dict[str, int | None], hidden: set[str], changes: list[Change], map_codes: set[str],
                denom: dict[str, int], pops: dict[str, float]) -> dict[str, tuple[float, float]]:
    """One month of a source → {map municipality: (count, residents aged 15–64)} (module docstring, Codes). `rows`: the
    source's figure of each code it lists that month (None when hidden, its code in `hidden`); `denom`: that year's
    residents aged 15–64 by code; `pops`: the map's residents by municipality, which split a unit of several map
    municipalities when the year's denominators lack one of them."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    dropped = {c.codigo for c in changes if c.tipo == "sin_destino"}
    own = set(rows) | {d for c in changes if c.tipo == "recodificacion" and c.codigo in rows for d in c.destino}
    known = map_codes | {c.codigo for c in changes}
    unknown = sorted(c for c, v in rows.items() if c not in known and (v or c in hidden))
    if unknown:
        raise ValueError(f"codes neither on the map nor in {CHANGES.name}: {', '.join(unknown[:10])}")
    for code in rows:
        if code in known and code not in dropped:
            find(code)
    for c in changes:
        if c.tipo == "sin_destino" or c.codigo not in rows:
            continue
        if c.tipo == "segregacion":
            # the new municipality has no row of its own yet, or no residents of its own that year (SEPE lists some
            # under their new code before they existed; their residents are still the parent's)
            if c.destino[0] not in own or c.destino[0] not in denom:
                union(c.destino[0], c.codigo)
        else:
            for d in c.destino:
                union(c.codigo, d)
    groups: dict[str, list[str]] = defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    out: dict[str, tuple[float, float]] = {}
    for members in groups.values():
        listed = [x for x in members if x in rows]
        if any(x in hidden for x in listed):
            continue
        mapped = sorted(x for x in members if x in map_codes)
        residents = sum(denom.get(x, 0) for x in members)
        if not mapped or not residents:
            continue
        count = sum(rows[x] or 0 for x in listed)
        if len(mapped) == 1:
            out[mapped[0]] = (count, residents)
            continue
        share = [denom.get(m) for m in mapped]
        if any(s is None for s in share):
            share = [pops.get(m) or 0 for m in mapped]
        total = sum(share)
        for m, s in zip(mapped, share):
            if total and s:
                out[m] = (count * s / total, residents * s / total)
    return out


def hex_rates(units: dict[str, tuple[float, float]], geoids: list[str], pops: list, weights: list,
              decimals: int | None = None) -> list:
    """Per 100 residents aged 15–64 on each hex: Σ counts ÷ Σ residents of its share of each municipality (hex_totals),
    null where none of its municipalities has a unit."""
    counts = hex_totals({g: u[0] for g, u in units.items()}, geoids, pops, weights)
    people = hex_totals({g: u[1] for g, u in units.items()}, geoids, pops, weights)
    return [None if c is None or not p[0] else rounded(PER * c[0] / p[0], decimals) for c, p in zip(counts, people)]


def rounded(x: float, decimals: int | None) -> float | int:
    """x to `decimals` places, an integer without them."""
    return round(x, decimals) if decimals else round(x)


def denominators(padron: dict, census: dict) -> dict[int, dict[str, int]]:
    """Residents aged 15–64 by municipality code and year: the Padrón before CENSUS_FROM, the census from then."""
    out = {int(y): v for y, v in padron["working_age"].items() if int(y) < CENSUS_FROM}
    out |= {int(y): {c: n for c, n in v.items() if len(c) == 5} for y, v in census["working_age"].items()}
    return dict(sorted(out.items()))


def year_denominator(denom: dict[int, dict[str, int]], year: int) -> dict[str, int]:
    """A year's residents aged 15–64; a year after the last published takes the last (printed by monthly())."""
    if year in denom:
        return denom[year]
    earlier = [y for y in denom if y < year]
    if not earlier:
        raise ValueError(f"no residents aged 15–64 for {year} or before")
    return denom[max(earlier)]


def monthly(source: dict, changes: list[Change], map_codes: set[str], denom: dict[int, dict[str, int]],
            geoids: list[str], pops: list, weights: list, decimals: int) -> dict:
    """A monthly source → {months, hex: [[value per grid cell] per month], domain, nation and provinces (counts per
    month, Σ of what the source lists), national (Spain's rate per month), uncovered ({map municipality: [first, last
    month]} it had no unit, hidden ones aside)}."""
    months = source["months"]
    munis, hidden = source["municipalities"], source.get("suppressed", {})
    dropped = {c.codigo for c in changes if c.tipo == "sin_destino"}
    pop_of = dict(zip(geoids, pops))
    late = sorted({int(m[:4]) for m in months} - set(denom))
    if late:
        print(f"    NOTE: no residents aged 15–64 for {late}: those months use {max(denom)}'s")
    hexes, national, provinces = [], [], defaultdict(lambda: [0] * len(months))
    uncovered: dict[str, list[str]] = {}
    for i, month in enumerate(months):
        shut = {c for c, v in hidden.items() if v[i]}
        rows = {c: v[i] for c, v in munis.items() if v[i] is not None or c in shut}
        year = year_denominator(denom, int(month[:4]))
        units = month_units(rows, shut, changes, map_codes, year, pop_of)
        hexes.append(hex_rates(units, geoids, pops, weights, decimals))
        for c, v in rows.items():
            if v is not None and c not in dropped:
                provinces[c[:2]][i] += v
        national.append(rounded(PER * sum(p[i] for p in provinces.values()) / sum(year.values()), decimals))
        for m in map_codes - set(units):
            if not hidden_unit(m, shut, changes):
                uncovered.setdefault(m, [month, month])[1] = month
    provinces = dict(sorted(provinces.items()))
    nation = [sum(p[i] for p in provinces.values()) for i in range(len(months))]
    return {"months": months, "hex": hexes, "domain": percentile_domain([v for row in hexes for v in row], False),
            "nation": nation, "provinces": provinces, "national": national, "uncovered": dict(sorted(uncovered.items()))}


def residents(denom: dict[int, dict[str, int]], years: list[int]) -> dict:
    """The denominators trabajo.json carries, so the panel and check() can work out rates: {nation: {year: residents
    aged 15–64}, provinces: {province: {year: …}}}, a year after the last published taking the last."""
    out = {"nation": {}, "provinces": defaultdict(dict)}
    for y in years:
        d = year_denominator(denom, y)
        out["nation"][str(y)] = sum(d.values())
        for c, n in d.items():
            out["provinces"][c[:2]][str(y)] = out["provinces"][c[:2]].get(str(y), 0) + n
    out["provinces"] = dict(sorted(out["provinces"].items()))
    return out


def hidden_unit(code: str, hidden: set[str], changes: list[Change]) -> bool:
    """Is a map municipality without a unit one that the source hides (`<5`), under its own code or an old one?"""
    return code in hidden or any(c.codigo in hidden and code in c.destino for c in changes)


def encode(lens: str, values: list) -> list:
    """A month's hex values as the month files keep them: the unemployment rate × PARO_SCALE as integers."""
    if lens == "registered_unemployment":
        return [None if v is None else round(v * PARO_SCALE) for v in values]
    return values


def year_files(series: dict[str, dict], cells: list[int]) -> dict[str, dict]:
    """trabajo_<YYYY>.json for each year: {months, <lens>: [[value per cell of `cells`] per month]}."""
    months = next(iter(series.values()))["months"]
    out: dict[str, dict] = {}
    for i, month in enumerate(months):
        doc = out.setdefault(f"{FILE}_{month[:4]}.json", {"months": [], **{k: [] for k in series}})
        doc["months"].append(month)
        for lens, s in series.items():
            row = s["hex"][i]
            doc[lens].append(encode(lens, [row[c] for c in cells]))
    return out


def wage_share_values(share: dict[str, float], gross: dict[str, float], residents: dict[str, int],
                      geoids: list[str], pops: list, weights: list) -> list:
    """% of gross income from wages on each hex: Σ wages ÷ Σ gross income (module docstring)."""
    income = {g: residents[g] * gross[g] for g in share if gross.get(g) and residents.get(g)}
    wages = {g: income[g] * share[g] / 100 for g in income}
    w = hex_totals(wages, geoids, pops, weights)
    i = hex_totals(income, geoids, pops, weights)
    return [None if a is None or not b[0] else round(100 * a[0] / b[0], 1) for a, b in zip(w, i)]


def wage_values(aeat: dict, geoids: list[str], weights: list) -> list:
    """The AEAT mean wage of each hex's municipalities' provinces, population-weighted."""
    by_province = {c: p["mean"] for c, p in aeat["provinces"].items()}
    return _spread(weights, [by_province.get(g[:2]) for g in geoids], 0)


# ------------------------------------------------------------------ the lenses and files

def _domain_note(first: str, last: str):
    return tr(" Los colores abarcan del percentil 2 al 98 de los hexágonos de todos los meses, de {first} a {last}, para "
              "que un color diga lo mismo en cualquier mes; los valores de fuera se pintan con el color del extremo.",
              " Colours span the 2nd–98th percentile of hexes over every month, {first} to {last}, so a colour means "
              "the same in any month; values beyond are drawn at the end colours.").format(
        first=vintage(month_name(first)), last=vintage(month_name(last)))


def lenses(world: dict, weights: list, pops: list) -> tuple[list[dict], dict[str, dict]]:
    """The four lenses (Prosperity, after the home lens) and the files spain.py writes: trabajo.json and the year files."""
    geoids = world["counties"]
    map_codes = set(geoids)
    changes = load_changes()
    payload = {k: load_interim_payload(k) for k in SOURCES}
    data = {k: p["data"] for k, p in payload.items()}
    denom = denominators(data["ine_padron_edad"], data["ine_censo_edad"])
    for year in (2021, 2022):  # the Padrón and the census overlap here: the size of the break in the denominator
        padron_y = sum(data["ine_padron_edad"]["working_age"].get(str(year), {}).values())
        print(f"    residents aged 15–64 on 1 January {year}: Padrón {padron_y:,}, census {sum(denom[year].values()):,}")
    series = {}
    for lens, (src, decimals) in MONTHLY.items():
        series[lens] = monthly(data[src], changes_for(changes, "sepe" if src == "sepe_paro" else "ss"), map_codes,
                               denom, geoids, pops, weights, decimals)
    months = series["registered_unemployment"]["months"]
    if series["affiliates"]["months"] != months:
        raise ValueError(f"SEPE has {months[0]}…{months[-1]}, the Social Security "
                         f"{series['affiliates']['months'][0]}…{series['affiliates']['months'][-1]}")
    cells = [c for c, o in enumerate(world["owner"]) if o >= 0]
    files = year_files(series, cells)
    sepe, ss = data["sepe_paro"], data["ss_afiliados_municipios"]
    years = sorted({int(m[:4]) for m in months})
    doc = {
        "vintage": {"registered_unemployment": vintage(payload["sepe_paro"]["vintage"]),
                    "affiliates": vintage(payload["ss_afiliados_municipios"]["vintage"])},
        "months": months, "years": years, "cells": cells,
        "denominator_break": f"{CENSUS_FROM}-01", "suppressed_from": sepe["suppressed_from"],
        "lower_bound_from": next((m for i, m in enumerate(months) if any(v[i] for v in ss["lower_bound"].values())), None),
        "domain": {k: s["domain"] for k, s in series.items()},
        "series": {k: {"nation": s["nation"], "provinces": s["provinces"], "national": s["national"]}
                   for k, s in series.items()},
        "residents": residents(denom, years),
        # Spain's totals as published: the NACIONAL row of every month (with the affiliations of no municipality), and
        # SEPE's total in the months of sepe_paro.PUBLISHED
        "published": {"affiliates": ss["published"], "registered_unemployment": sepe["published"]},
        "uncovered": {k: s["uncovered"] for k, s in series.items()},
    }
    sizes = [len(json.dumps(v, separators=(",", ":"))) for v in files.values()]
    print(f"    {len(months)} months {months[0]}…{months[-1]} on {len(cells)} land hexes: {len(files)} year files, "
          f"{sum(sizes) / 1e6:.1f} MB in all, the largest {max(sizes) / 1e6:.2f} MB")
    for k, s in series.items():
        gaps = [f"{c} {a}…{b}" for c, (a, b) in s["uncovered"].items()]
        print(f"    {k}: domain {s['domain']}, Spain {s['national'][-1]} in {months[-1]}; no unit for "
              f"{len(gaps)} map municipalities in some month ({', '.join(gaps[:12])})")

    out = [monthly_lens(k, series[k], months, ss["published"][-1]) for k in MONTHLY]
    out += wage_lenses(data, payload, geoids, pops, weights, world)
    return out, {f"{FILE}.json": doc, **files}


def monthly_lens(lens: str, s: dict, months: list[str], published_last: int) -> dict:
    """A monthly lens with the last month's values. Its heading names the month (the panel changes it with the month),
    so the description says none."""
    period = vintage(month_name(months[-1]))  # «octubre de 2026», "October 2026"
    common = {"id": lens, "group": "prosperity", "format": "float", "decimals": MONTHLY[lens][1], "scale": "linear",
              "ramp": RAMPS[lens], "values": s["hex"][-1], "domain": s["domain"],
              **national(s["national"][-1], "source", MONTHLY[lens][1]),
              "period": months[-1], "source": MONTHLY[lens][0]}
    note = _domain_note(months[0], months[-1])
    if lens == "registered_unemployment":
        name = tr("Paro registrado", "Registered unemployment")
        return {**common, "name": name, "heading": tr("{n} · {p}", "{n} · {p}").format(n=name, p=period),
                "icon": "unemployment", "emoji": "📉", "higher_is": "bad",
                "unit": tr("parados registrados por cada 100 residentes de 15 a 64 años",
                           "registered unemployed per 100 residents aged 15–64"),
                "null_label": tr("Menos de 5 parados registrados: el SEPE no publica la cifra",
                                 "Fewer than 5 registered unemployed: SEPE does not publish the figure"),
                "description": tr(
                    "Demandantes de empleo inscritos como parados en las oficinas públicas de empleo el último día del "
                    "mes que dice el título, por cada 100 residentes de 15 a 64 años (SEPE; residentes del Padrón hasta "
                    "2020 y del Censo anual de población desde 2021, a 1 de enero de cada año). Es una aproximación: no "
                    "es la tasa de paro de la EPA ni la del censo que dan las fichas de ciudades y provincias. El SEPE "
                    "cuenta a los inscritos de 16 años o más, y el denominador incluye a los de 15 porque el INE publica "
                    "la población por municipio en grupos de cinco años. Desde 2022 el SEPE no da la cifra de los "
                    "municipios con menos de 5 parados; esos hexágonos quedan sin color. El panel de trabajo recorre "
                    "los meses desde enero de 2006.{note}",
                    "Job seekers registered as unemployed at the public employment offices on the last day of the month "
                    "in the title, per 100 residents aged 15–64 (SEPE; residents from the Padrón until 2020 and from the "
                    "Annual Population Census from 2021, on 1 January of each year). It is a proxy: neither the EPA "
                    "unemployment rate nor the census rate in the city and province panels. SEPE counts registrants "
                    "aged 16 and over, and the denominator includes 15-year-olds because INE publishes the population "
                    "by municipality in five-year groups. Since 2022 SEPE gives no figure for municipalities with fewer "
                    "than 5 unemployed; those hexes stay uncoloured. The labour panel steps through the months since "
                    "January 2006.{note}").format(note=note)}
    name = tr("Afiliaciones", "Affiliations")
    gap = dict(total=Num(published_last, 0), munis=Num(s["nation"][-1], 0), period=period)
    return {**common, "name": name, "heading": tr("{n} · {p}", "{n} · {p}").format(n=name, p=period),
            "icon": "i-professional", "emoji": "💼", "higher_is": "good",
            "unit": tr("afiliaciones a la Seguridad Social por cada 100 residentes de 15 a 64 años",
                       "Social Security affiliations per 100 residents aged 15–64"),
            "null_label": tr("Menos de 5 afiliaciones, o un municipio que la Seguridad Social no lista",
                             "Fewer than 5 affiliations, or a municipality the Social Security does not list"),
            "description": tr(
                "Afiliaciones a la Seguridad Social el último día del mes que dice el título, todos los regímenes, por "
                "cada 100 residentes de 15 a 64 años (Seguridad Social; residentes del Padrón hasta 2020 y del Censo "
                "anual desde 2021). Los asalariados cuentan donde está la cuenta de cotización de su empresa y los "
                "autónomos donde viven, así que los municipios con sedes, polígonos o grandes centros de trabajo pasan "
                "de 100. Son afiliaciones, no personas: quien tiene dos empleos cuenta dos veces. La Seguridad Social "
                "publica «<5» en las casillas de menos de 5 y «>=N» en los totales que las suman; el mapa toma ese "
                "mínimo N, y un municipio con el total en «<5», o que la Seguridad Social no lista, queda sin color. "
                "Las afiliaciones que no asigna a ningún municipio (sobre todo cuidadores no profesionales) quedan "
                "fuera del mapa: en {period} la Seguridad Social da {total} para España y los municipios suman "
                "{munis}. El panel de trabajo recorre los meses desde enero de 2006.{note}",
                "Social Security affiliations on the last day of the month in the title, all schemes, per 100 residents "
                "aged 15–64 (Seguridad Social; residents from the Padrón until 2020 and from the Annual Census from "
                "2021). Employees count where their employer's contribution account is and the self-employed where "
                "they live, so municipalities with head offices, industrial estates or large workplaces go over 100. "
                "They are affiliations, not people: someone with two jobs counts twice. The Social Security publishes "
                "«<5» in cells under 5 and «>=N» in the totals that include them; the map takes that minimum N, and a "
                "municipality whose total is «<5», or that the Social Security does not list, stays uncoloured. "
                "Affiliations it assigns to no municipality (mostly non-professional carers) are left off the map: in "
                "{period} the Social Security gives {total} for Spain and the municipalities add up to {munis}. The "
                "labour panel steps through the months since January 2006.{note}").format(note=note, **gap)}


def wage_lenses(data: dict, payload: dict, geoids: list[str], pops: list, weights: list, world: dict) -> list[dict]:
    fuentes, adrh, aeat = data["ine_adrh_fuentes"], data["ine_adrh"], data["aeat_mercado_trabajo"]
    year = fuentes["year"]
    if adrh["year"] != year:
        raise ValueError(f"ADRH: the wage share is of {year}, the gross income per person of {adrh['year']}")
    padron = load_interim_payload("ine_padron")["data"]["municipalities"]
    residents = {g: padron.get(g, {}).get("pop", {}).get(str(year)) for g in geoids}
    gross = {g: (m or {}).get("gross_per_person") for g, m in adrh["municipalities"].items()}
    share = wage_share_values(fuentes["wage_share"], gross, residents, geoids, pops, weights)
    income = {g: residents[g] * gross[g] for g in fuentes["wage_share"] if gross.get(g) and residents.get(g)}
    spain_share = sum(income[g] * fuentes["wage_share"][g] for g in income) / sum(income.values())
    nation = aeat["nation"]
    return [{
        "id": "wage_share", "group": "prosperity", "name": tr("Peso del salario", "Wage share of income"), "icon": "l-income-eur",
        "emoji": "🧾",
        "unit": tr("% de la renta bruta de los residentes", "% of residents' gross income"), "format": "float",
        "decimals": 1, "scale": "linear", "higher_is": "neutral", "ramp": RAMPS["wage_share"], "source": "ine_adrh_fuentes",
        "also_sources": ["ine_adrh"], **national(spain_share, "source", 1),
        "null_label": tr("El INE no publica la cifra de este municipio (pequeño o con secreto estadístico)",
                         "INE does not publish this municipality's figure (small, or under statistical confidentiality)"),
        "description": tr(
            "Parte de la renta bruta de los residentes que llega en salarios, {year} (Atlas de Distribución de Renta de "
            "los Hogares del INE, tabla 30825: registros tributarios cruzados con el Padrón, la renta contada donde "
            "vive quien la cobra). El resto son pensiones, prestaciones por desempleo, otras prestaciones y otros "
            "ingresos. Un hexágono suma los salarios y la renta bruta de sus municipios: la de cada uno es su "
            "población por su renta bruta media por persona (tabla 30824). El INE no lo publica para algunos municipios, "
            "pequeños o con secreto estadístico. No es un salario medio: ningún dato abierto da el salario por trabajador de cada "
            "municipio.",
            "Share of residents' gross income that comes from wages, {year} (INE Household Income Distribution Atlas, "
            "table 30825: tax records matched to the Padrón, income counted where the earner lives). The rest is "
            "pensions, unemployment benefits, other benefits and other income. A hex adds up the wages and gross "
            "income of its municipalities: each one's is its population times its mean gross income per person "
            "(table 30824). INE leaves out some municipalities, small ones or under statistical confidentiality. "
            "It is not a mean "
            "wage: no open data gives the wage per worker of each municipality.").format(year=str(year)),
        "values": share, "units": unit_figures("municipality", {g: fuentes["wage_share"][g] for g in income}, 1),
    }, {
        "id": "wage", "group": "prosperity", "name": tr("Salario medio", "Mean wage"), "icon": "y-gold", "emoji": "💶",
        "unit": tr("salario medio anual por asalariado, €", "mean annual wage per wage earner, €"), "format": "eur",
        "scale": "linear", "higher_is": "good", "ramp": RAMPS["wage"], "source": "aeat_mercado_trabajo",
        "null_label": tr("La AEAT no cubre los territorios forales", "The AEAT does not cover the foral territories"),
        "description": tr(
            "Salario medio anual por asalariado de la provincia donde vive, {year}: los salarios entre los "
            "asalariados de las retenciones que declaran las empresas (modelo 190), según la Agencia Tributaria "
            "(Mercado de trabajo y pensiones en las fuentes tributarias). Cuenta a todo el que cobró un salario en el "
            "año, también por unos meses o a tiempo parcial, así que queda por debajo del de un empleo a jornada "
            "completa todo el año. Territorio fiscal común (sin País Vasco ni Navarra): {nation} €. Cada hexágono lleva el de su provincia. Álava, Gipuzkoa, "
            "Bizkaia y Navarra tienen hacienda propia y la AEAT no las cubre.",
            "Mean annual wage per wage earner in the province where they live, {year}: wages over wage earners in the "
            "withholding returns employers file (modelo 190), from the Agencia Tributaria (Labour market and "
            "pensions in the tax sources). Everyone paid a wage during the year counts, also for a few months "
            "or part time, so it is below the wage of a full-time job all year. Common tax territory (without the Basque Country and "
            "Navarre): €{nation}. Each hex takes its "
            "province's. Álava, Gipuzkoa, Bizkaia and Navarra have their own tax treasuries and the AEAT does not "
            "cover them.").format(year=str(aeat["year"]), nation=Num(nation["mean"], 0)),
        "values": wage_values(aeat, geoids, weights),
    }]


# ------------------------------------------------------------------ check

def check(web_dir) -> list[tuple[str, str]]:
    """trabajo.json against its year files and lenses.json: every year file has its months and a value per cell, the
    monthly lenses are the last month and share its domain, SEPE's municipal sum is its published total where it hides
    nothing, the Social Security's is at most its NACIONAL row, and Spain's rate is its counts ÷ the year's residents
    aged 15–64; the map municipalities without a figure are listed. Nothing to check on a map without the file."""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return []
    doc = json.loads(path.read_text())
    months, cells, out, bad = doc["months"], doc["cells"], [], []
    got: list[str] = []
    last = {}
    for year in doc["years"]:
        f = web_dir / f"{FILE}_{year}.json"
        if not f.exists():
            bad.append(f"{f.name} missing")
            continue
        y = json.loads(f.read_text())
        got += y["months"]
        for lens in doc["domain"]:
            if len(y[lens]) != len(y["months"]) or any(len(row) != len(cells) for row in y[lens]):
                bad.append(f"{f.name}: {lens} is not {len(y['months'])} months × {len(cells)} cells")
            last[lens] = y[lens][-1]
    if got != months:
        bad.append("the year files' months are not trabajo.json's")
    lenses = lens_files.lenses_by_id(web_dir) \
        if (web_dir / "lenses.json").exists() else {}
    for lens, row in last.items():
        l = lenses.get(lens)
        if l is None:
            bad.append(f"lenses.json has no {lens} lens")
            continue
        want = [None if v is None else v / PARO_SCALE if lens == "registered_unemployment" else v for v in row]
        if [l["values"][c] for c in cells] != want or l["domain"] != doc["domain"][lens] or l["period"] != months[-1]:
            bad.append(f"the {lens} lens is not the last month ({months[-1]}) of the year files")
    sepe = doc["published"]["registered_unemployment"]
    for m, n in sepe.items():  # before 2022 SEPE hides no municipality: its sum is the published total
        got_n = doc["series"]["registered_unemployment"]["nation"][months.index(m)]
        if m < (doc["suppressed_from"] or "9999") and got_n != n:
            bad.append(f"SEPE's municipalities add up to {got_n:,} in {m}, the published total is {n:,}")
    if not sepe:
        bad.append("no published SEPE total to check the municipal sum against")
    ss = doc["published"]["affiliates"]
    over = [m for m, a, b in zip(months, doc["series"]["affiliates"]["nation"], ss) if a > b]
    if over:  # the NACIONAL row adds the affiliations of no municipality to the municipalities'
        bad.append(f"the Social Security's municipalities add up to more than its NACIONAL row in {over[:6]}")
    nation_res = doc["residents"]["nation"]
    for lens, s in doc["series"].items():
        want = [rounded(PER * n / nation_res[m[:4]], MONTHLY[lens][1]) for m, n in zip(months, s["nation"])]
        if s["national"] != want:
            bad.append(f"{lens}: Spain's rate is not its counts ÷ the year's residents aged 15–64")
        if doc.get("uncovered", {}).get(lens):
            out.append(("NOTE", f"{FILE}.json: {lens} has no figure for map municipalities "
                                + ", ".join(f"{c} ({a}…{b})" for c, (a, b) in doc["uncovered"][lens].items())
                                + f" (no row and no entry in {CHANGES.name})"))
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}.json: {len(months)} months {months[0]}…{months[-1]} in {len(doc['years'])} year "
                           f"files of {len(cells)} cells; the monthly lenses are the last month")]
