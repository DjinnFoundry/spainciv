"""«Casas vacías» and «Casas de poco uso»: the share of each municipality's dwellings that used almost no
electricity in 2020, and the share that used what a home lived in from a fortnight to about three months would, from the 2021 census (INE table 59531,
sources/es/ine_viviendas_consumo.py; DECISIONS E692-E694, A382, F294).

Two lenses in the group "life", right after «Vivienda en propiedad» (`AFTER`), on INE's own classes:

* `casas_vacias`: INE's empty dwellings (no electricity contract, or less than an average home of the municipality
  would use in 15 days) ÷ all dwellings;
* `casas_semanas`: INE's very low use (from that threshold to 250 kWh) plus sporadic use (251 to 750 kWh) ÷ all
  dwellings. INE equates 250 kWh with about a month of use and 750 kWh with about three.

INE lists the municipalities of more than 1,000 inhabitants and gives the smaller ones of each province together (the
rest, PP999). A listed municipality takes its own share; any other takes its province's rest; a municipality created
after the census takes the one it split from (`split_parents`, from ine_alteraciones: 48916 Usansolo takes 48036
Galdakao). A hex takes the population-weighted mean of its municipalities, as every municipal lens does (a mean
weighted by dwellings is out of reach: INE pools the small municipalities). INE's median consumption is not shown:
the table does not say which dwellings it covers (E693).

The tooltip is one file for both lenses (`FILE`, places_from): one line per listed municipality or rest, the most
populous of the hex first (spain_crime.hex_units). `units` lists only the listed municipalities, so an expedition card
never names a pooled rest.

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. `check()` tests the lenses and the file
against the interim.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import Num, Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir
from ..countries import active
from ..sources.es.ine_daily import province_of
from ..sources.es.ine_viviendas_consumo import ID as SOURCE, OBSERVATORIO, REFERENCE
from ..sources.es.provinces import PROVINCES, display_name
from . import lens_files
from .lenses import _spread, places_file
from .spain_crime import hex_units
from .spain_daily import SPREAD, by_municipality, share_text
from .spain_lens_units import units as unit_figures
from .spain_national import national

SOURCES = [SOURCE, "ine_alteraciones"]
FILE = "casas"
AFTER = "homeownership"  # both lenses go right after «Vivienda en propiedad», in its group
GROUP = "life"
DIGITS = 4
VACIAS, SEMANAS = "casas_vacias", "casas_semanas"
IDS = (VACIAS, SEMANAS)
# Ramps no other lens uses: night blue to sand for empty homes, dark brown to straw for little-used homes.
RAMPS = {VACIAS: ["#12141c", "#2c3044", "#4f5068", "#80768a", "#b9a7a8", "#ecdcc8"],
         SEMANAS: ["#2a1410", "#5a2a1c", "#8e4a2a", "#c27a3c", "#e7b25e", "#fbe7a6"]}
EMOJI = {VACIAS: "🔌", SEMANAS: "🧳"}
NAMES = {VACIAS: tr("Casas vacías", "Empty homes"),
         SEMANAS: tr("Casas de poco uso", "Little-used homes")}
ANOMALOUS = ("27", "32")  # Lugo and Ourense, the provinces OBSERVATORIO calls anomalous (DECISIONS E693)
UNITS = {VACIAS: tr("viviendas vacías según su consumo eléctrico", "dwellings empty by their electricity use"),
         SEMANAS: tr("viviendas de muy bajo consumo o uso esporádico", "dwellings of very low or sporadic use")}


def vacias(c: dict) -> float | None:
    return c["vacias"] / c["total"] if c["total"] else None


def semanas(c: dict) -> float | None:
    return (c["bajo"] + c["esporadico_251_500"] + c["esporadico_501_750"]) / c["total"] if c["total"] else None


SHARE = {VACIAS: vacias, SEMANAS: semanas}


def after_census(e: dict) -> bool:
    """An ine_alteraciones event that is, or may be, after the census: in force from REFERENCE on, or undated with a
    period (`between_dates`, or `between_censuses`) that ends after it."""
    if e.get("effective"):
        return e["effective"] >= REFERENCE
    dates, censuses = e.get("between_dates"), e.get("between_censuses")
    return bool(dates and dates[1] > REFERENCE) or bool(censuses and censuses[1] > int(REFERENCE[:4]))


def split_parents(events: list[dict]) -> dict[str, str]:
    """{new municipality: the one it split from} for the changes after the census (`after_census`). Any other kind of
    change after the census fails: its dwellings could be anywhere."""
    out = {}
    for e in events:
        if not after_census(e):
            continue
        if e["kind"] != "split" or len(e.get("from", [])) != 1:
            raise RuntimeError(f"{SOURCE}: {e['code']} changed after the 2021 census ({e['kind']}), and the lenses only "
                               "know how to follow a split")
        out[e["code"]] = e["from"][0]
    return out


def census_units(data: dict, parents: dict[str, str]) -> dict:
    """The units of spain_crime.hex_units: the listed municipalities, each province's rest (keyed by province) and
    `unit_of`, the unit a municipality is in (the listed municipality it split from, or its province). A municipality
    split from one in its province's rest stays in that rest."""
    listed = data["municipalities"]
    parents = {c: p for c, p in parents.items() if p in listed}

    def unit_of(code: str) -> str:
        return parents.get(code) or province_of(code)
    return {"municipalities": listed, "rest_of_province": data["rest_of_province"], "unit_of": unit_of,
            "parents": parents}


def counts_of(units: dict, code: str) -> dict:
    """A map municipality's counts: its own, its parent's, or its province's rest; fails for one with none."""
    listed, rest = units["municipalities"], units["rest_of_province"]
    found = listed.get(code) or listed.get(units["parents"].get(code)) or rest.get(province_of(code))
    if found is None:
        raise RuntimeError(f"{SOURCE}: municipality {code} is not listed, did not split from a listed one, and its "
                           "province has no rest")
    return found


def unit_name(units: dict, key: str, names: dict[str, str]) -> Text | str:
    """A listed municipality by its Padrón name (with the municipalities split from it, as in 2021); a rest as the
    small municipalities of its province."""
    if key in units["municipalities"]:
        name = names.get(key) or units["municipalities"][key]["name"]
        children = sorted(names.get(c, c) for c, p in units["parents"].items() if p == key)
        if not children:
            return name
        return tr("{n} (con {c}, como en 2021)", "{n} (with {c}, as in 2021)").format(n=name, c=", ".join(children))
    return tr("Municipios de menos de 1.000 hab. de la provincia de {p}, juntos (el INE no los da por separado)",
              "Municipalities under 1,000 inhabitants in the province of {p}, together (INE does not give them one by "
              "one)").format(p=display_name(PROVINCES[key][1]))


def line(name, c: dict) -> Text:
    """'Abla: 21 % vacías, 23 % de poco uso'."""
    return tr("{n}: {v} vacías, {s} de poco uso", "{n}: {v} empty, {s} little used").format(
        n=name, v=share_text(vacias(c), 0), s=share_text(semanas(c), 0))


def updated_text(data: dict) -> str:
    y, m, d = data["updated"].split("-")
    return f"{int(d)}/{int(m)}/{y}"


def splits_text(units: dict, names: dict[str, str]) -> Text | str:
    """'Usansolo, segregado después del censo, lleva la cifra de Galdakao.' for each split; empty without any."""
    parts = [tr("{c}, segregado después del censo, lleva la cifra de {p}.",
                "{c}, split off after the census, carries {p}'s figure.").format(
        c=names.get(c, c), p=names.get(p) or units["municipalities"][p]["name"])
        for c, p in sorted(units["parents"].items())]
    if not parts:
        return ""
    return Text(**{lang: " ".join(t[lang] for t in parts) for lang in ("es", "en")})


def description(lens_id: str, data: dict, units: dict, names: dict[str, str]) -> Text:
    """What the lens counts, on INE's thresholds; the year; the pooled small municipalities; the spread; for the
    empty homes, what «vacía» leaves out; and the table's update."""
    spain = data["spain"]
    common = tr(
        "Censo de Población y Viviendas 2021 del INE (tabla 59531, «Viviendas según su intensidad de uso»): cada vivienda "
        "contada a 1 de enero de 2021, clasificada por la electricidad que gastó en {y}, según las declaraciones de las "
        "eléctricas a Hacienda (modelo 159). {y} fue el año de la pandemia.",
        "INE's 2021 Population and Housing Census (table 59531, «Viviendas según su intensidad de uso»): every dwelling "
        "counted on 1 January 2021, classed by the electricity it used in {y}, from the electricity companies' "
        "returns to the tax agency (form 159). {y} was the pandemic year.").format(y=str(data["consumption_year"]))
    if lens_id == VACIAS:
        what = tr(
            "Proporción de viviendas que el INE cuenta como vacías: sin contrato de luz, o con un consumo en todo el año "
            "menor que el de una vivienda media de su municipio ocupada 15 días. En España, {s} ({n} de {t}).",
            "Share of dwellings INE counts as empty: no electricity contract, or a year's consumption below what an "
            "average home of its municipality would use in 15 days. Spain: {s} ({n} of {t}).").format(
            s=share_text(vacias(spain), 1), n=Num(spain["vacias"], 0), t=Num(spain["total"], 0))
        lugo, ourense = (share_text(vacias(data["provinces"][p]), 1) for p in ANOMALOUS)
        caveat = tr(
            "El INE cuenta como vacía la vivienda sin contrato de luz propio, también la que tiene un contrato "
            "comunitario. El Observatorio Vasco de la Vivienda llama «anómalas» las tasas de las provincias de Lugo y "
            "Ourense ({l} y {o} en esta tabla) en «{src}» (2023; el enlace está en las fuentes).",
            "INE counts as empty a dwelling without an electricity contract of its own, also one on a communal "
            "contract. The Observatorio Vasco de la Vivienda calls the rates of the provinces of Lugo and Ourense "
            "«anómalas», anomalous ({l} and {o} in this table), in «{src}» (2023; the link is in the sources).").format(
            l=lugo, o=ourense, src=OBSERVATORIO["title"])
    else:
        sem = spain["bajo"] + spain["esporadico_251_500"] + spain["esporadico_501_750"]
        what = tr(
            "Proporción de viviendas que el INE cuenta como de muy bajo consumo (del umbral de los 15 días hasta 250 kWh "
            "al año) o de uso esporádico (de 251 a 750 kWh). El INE equipara 250 kWh a cerca de un mes de uso y 750 kWh "
            "a unos tres meses. En España, {s} ({n} de {t}).",
            "Share of dwellings INE counts as of very low use (from the 15-day threshold up to 250 kWh a year) or "
            "sporadic use (251 to 750 kWh). INE equates 250 kWh with about a month of use and 750 kWh with about three "
            "months. Spain: {s} ({n} of {t}).").format(
            s=share_text(semanas(spain), 1), n=Num(sem, 0), t=Num(spain["total"], 0))
        caveat = None
    pooled = tr(
        "El INE publica por separado los {n} municipios de más de 1.000 habitantes y agrupa por provincia los menores: "
        "sus hexágonos llevan la cifra conjunta de su provincia. {splits} {spread} La ficha da, por municipio o grupo, "
        "las dos proporciones. Datos de la tabla actualizados por el INE el {u}.",
        "INE publishes the {n} municipalities of more than 1,000 inhabitants one by one and pools the smaller ones by "
        "province: their hexes carry their province's pooled figure. {splits} {spread} The tooltip gives, per "
        "municipality or group, both shares. Table data updated by INE on {u}.").format(
        n=Num(len(units["municipalities"]), 0), splits=splits_text(units, names), spread=SPREAD,
        u=updated_text(data)).map(lambda t, _l: t.replace("  ", " "))
    parts = [what, common] + ([caveat] if caveat else []) + [pooled]
    return Text(**{lang: " ".join(p[lang] for p in parts) for lang in ("es", "en")})


def note(lens_id: str) -> Text | None:
    if lens_id != VACIAS:
        return tr("Cuenta la luz que gastó cada vivienda en 2020, no quién vive en ella ni si es una segunda residencia.",
                  "It counts the electricity each home used in 2020, not who lives there or whether it is a second "
                  "home.")
    return tr("«Vacía» quiere decir que la vivienda casi no gastó luz en 2020. No dice si está en venta, en ruinas o "
              "atada en una herencia.",
              "«Empty» means the home used almost no electricity in 2020. It does not say whether it is for sale, in "
              "ruins or tied up in an inheritance.")


def lenses(geoids: list[str], weights: list, names: dict[str, str], data: dict | None = None,
           events: list[dict] | None = None) -> tuple[list[dict], dict]:
    """The two lenses and their places_from file. `names` are the Padrón display names by INE code; `data` and
    `events` the interims of SOURCE and ine_alteraciones (loaded when omitted)."""
    data = load_interim(SOURCE) if data is None else data
    events = load_interim("ine_alteraciones")["events"] if events is None else events
    units = census_units(data, split_parents(events))
    per_muni = by_municipality(geoids, lambda code: counts_of(units, code))
    hexes = hex_units(units, geoids, weights)
    every = {**units["municipalities"], **units["rest_of_province"]}
    lines = [line(unit_name(units, k, names), every[k]) for k in hexes["keys"]]
    heading_year = tr("{n} · censo 2021 (luz de 2020)", "{n} · 2021 census (2020 electricity)")
    out = []
    for lens_id in IDS:
        share = SHARE[lens_id]
        out.append({
            "id": lens_id, "group": GROUP, "name": NAMES[lens_id],
            "heading": heading_year.format(n=NAMES[lens_id]), "icon": None, "emoji": EMOJI[lens_id],
            "format": "pct", "decimals": 1, "unit": UNITS[lens_id], "scale": "linear", "higher_is": "neutral",
            "ramp": RAMPS[lens_id], "source": SOURCE, "touch_details": True, "note": note(lens_id),
            "description": description(lens_id, data, units, names),
            "values": _spread(weights, [share(c) for c in per_muni], DIGITS),
            **national(share(data["spain"]), "source", DIGITS),
            "places_from": FILE,
            "units": unit_figures("municipality", {c: share(v) for c, v in units["municipalities"].items()}, DIGITS),
        })
    return out, places_file(lines, hexes["labels"])


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both lenses with values in [0, 1] and their places_from file with a label per hex that points
    into its names; for the country's own map, `national` is the interim's Spain. Nothing to check elsewhere."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    doc = lens_files.load(web, optional=True)
    if doc is None:
        return [("NOTE", "empty homes lenses: no lenses.json yet")]
    by_id = {l["id"]: l for l in doc["lenses"]}
    missing = [i for i in IDS if i not in by_id]
    if missing:
        return [("FAIL", f"empty homes lenses: {missing} missing")]
    bad = []
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    spain = load_interim(SOURCE)["spain"] if own else None
    for lens_id in IDS:
        lens = by_id[lens_id]
        off = [v for v in lens["values"] if v is not None and not 0 <= v <= 1]
        if off:
            bad.append(f"{lens_id}: {len(off)} values outside [0, 1] ({off[:3]})")
        if spain is not None and lens.get("national") != round(SHARE[lens_id](spain), DIGITS):
            bad.append(f"{lens_id}: national {lens.get('national')} is not the interim's Spain")
        if lens.get("places_from") != FILE:
            bad.append(f"{lens_id}: places_from is not {FILE}")
    path = web / f"{FILE}.json"
    if not path.exists():
        bad.append(f"no {FILE}.json")
    else:
        places = json.loads(path.read_text(encoding="utf-8"))
        cells = len(by_id[VACIAS]["values"])
        if len(places["labels"]) != cells:
            bad.append(f"{FILE}.json has {len(places['labels'])} labels for {cells} hexes")
        n = len(places["names"])
        if any(k < 0 or k >= n for held in places["labels"] if held for k in held):
            bad.append(f"{FILE}.json has labels outside its {n} names")
    if bad:
        return [("FAIL", f"empty homes lenses: {m}") for m in bad]
    return [("PASS", f"empty homes lenses: Spain {by_id[VACIAS].get('national')} empty, "
                     f"{by_id[SEMANAS].get('national')} little used; {len(by_id[VACIAS]['values'])} hexes")]
