"""mudarte.json: the criteria of the «¿Dónde te mudarías?» panel (web/js/ext/mudarte; DECISIONS A82, E245), one value per
large urban area (cities.json, same order) for each of 15 criteria the visitor can weigh.

* **A criterion** names where its values are: a field of cities.json (`field`), a lens of lenses.json read at the
  area's own hex (`lens`), or its own list of 86 (`values`) built here from the interims and the other web files.
  Nothing of cities.json or lenses.json is copied; the browser reads them.
* **Per area**: the climate and the train at the area's hex (`city.cell`), as the map's own lenses paint it; the
  hospital and the mean age as the mean of the member municipalities weighted by their Padrón residents; higher
  education pooled over the members; fiestas, Blue Flag beaches and bars counted in the members.
* **Scoring** happens in the browser (ext/mudarte/model.js): percentiles among the 86 weighted by importance, so a
  change never rebuilds anything.
* **Left out** (`excluded`): the figures the panel does not offer and why, with the counts that make the case
  computed here from the files they come from.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..core.lang import Num, Text, tr
from ..core.store import load_interim, load_interim_payload, load_web, write_web
from ..countries import active
from ..sources.es import health_places as hp
from . import spain_beaches, spain_health
from .spain_fiesta import PER, bar_counts
from .texts_es import vintage

REQUIRES = ["cities.json", "lenses.json", "nation.json", "clima.json", "transit.json", "fiestas.json", "aire.json",
            "ine_padron", "ine_adrh_indicadores", "ine_censo_formacion", "osm_bares", "pvgis_irradiacion", "siane",
            "_world"] + spain_health.SOURCES + spain_beaches.REQUIRES
FILE = "mudarte.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
WINTER, SUMMER = (12, 1, 2), (6, 7, 8)
DETAIL_FIESTAS = 3  # fiesta names an area's row shows
RANK = {"internacional": 0, "nacional": 1, "autonomica": 2}
FORMATS = {"eur", "int", "float", "pct", "duration", "years"}
DIRS = {"more", "less"}
TREN_MIN = 70  # check(): the train covers at least this many areas (74 of 86 in December 2026)
ID = re.compile(r"^[a-z]+$")

GROUPS = [
    ("clima", tr("Clima", "Climate")),
    ("dinero", tr("Dinero", "Money")),
    ("servicios", tr("Servicios", "Services")),
    ("gente", tr("Gente", "People")),
    ("ambiente", tr("Ambiente", "Atmosphere")),
]
HEX = tr("Es el valor del hexágono del área, el mismo que pinta la lente del mapa, no una media de toda el área.",
         "It is the value of the area's hex, the one the map's lens paints, not a mean over the whole area.")
MEMBERS = tr("Media de sus municipios ponderada por sus vecinos del Padrón ({year}).",
             "Mean of its municipalities weighted by their Padrón residents ({year}).")


# ------------------------------------------------------------------ helpers (pure)

def weighted_mean(rows) -> float | None:
    """Σ value·weight ÷ Σ weight over the (value, weight) rows that have both and a positive weight; None without any."""
    held = [(v, w) for v, w in rows if v is not None and w]
    total = sum(w for _, w in held)
    return sum(v * w for v, w in held) / total if total else None


def pooled_share(rows) -> float | None:
    """Σ part ÷ Σ whole over the (part, whole) rows that have both; None without any."""
    held = [(p, w) for p, w in rows if p is not None and w]
    total = sum(w for _, w in held)
    return sum(p for p, _ in held) / total if total else None


def season_mean(clima: dict, cell: int, months, how: str) -> float | None:
    """A season at a hex of clima.json's grid: `how` "mid" is the mean of (tmax + tmin) / 2 over the months, "tmax"
    the mean daily maximum, "sum" the precipitation added up. Months are 1-12 (December–February crosses the year)."""
    try:
        k = clima["cells"].index(cell)
    except ValueError:
        return None
    g = clima["grid"]
    if how == "sum":
        return sum(g["prec"][m - 1][k] for m in months)
    if how == "tmax":
        return sum(g["tmax"][m - 1][k] for m in months) / len(months)
    if how == "mid":
        return sum((g["tmax"][m - 1][k] + g["tmin"][m - 1][k]) / 2 for m in months) / len(months)
    raise ValueError(f"season_mean: unknown how {how!r}")


def fiestas_count(fiestas: list[dict], members) -> tuple[int, list[str]]:
    """(the fiestas with at least one member municipality, each once; up to DETAIL_FIESTAS of their names, Internacional
    first, then Nacional, then the communities')."""
    members = set(members)
    held = [f for f in fiestas if members & set(f["municipalities"])]
    names = [f["name"] for f in sorted(held, key=lambda f: RANK.get(f["category"], len(RANK)))]
    return len(held), names[:DETAIL_FIESTAS]


def beaches_count(placed: list[dict], members) -> int:
    """Blue Flag beaches with a town (spain_beaches.place) among the members; a shared beach counts once."""
    members = set(members)
    return sum(1 for b in placed if members & set(b["towns"]))


def rounded(x: float | None, d: int) -> float | int | None:
    return None if x is None else (round(x) if d == 0 else round(x, d))


# ------------------------------------------------------------------ the document

def criterion(cid: str, group: str, name: Text, more: Text, less: Text, dir_: str, fmt: dict, source: str,
              rule: Text, where: dict, vintage_: Text | str | None = None, also: list[str] | None = None,
              **extra) -> dict:
    out = {"id": cid, "group": group, "name": name, "more": more, "less": less, "dir": dir_, **fmt, "source": source}
    if also:
        out["also_sources"] = also
    if vintage_ is not None:
        out["vintage"] = vintage_
    return out | {"rule": rule, **where, **extra}


def excluded(cities: list[dict], aire: dict | None, clima: dict) -> list[Text]:
    """What the panel leaves out and why; the counts come from the files they describe."""
    out = []
    if aire:
        cells = [set(c["footprint"]) for c in cities]
        any_ = sum(1 for f in cells if any(s["cell"] in f for s in aire["stations"]))
        bg = sum(1 for f in cells if any(s["cell"] in f and s["kind"] == "fondo" for s in aire["stations"]))
        out.append(tr(
            "Calidad del aire: solo {bg} de las {n} áreas tienen una estación de fondo en su huella ({any} tienen alguna "
            "estación), y la de tráfico mide su calle, no el área.",
            "Air quality: only {bg} of the {n} areas have a background station in their footprint ({any} have any "
            "station), and a traffic station measures its street, not the area.").format(bg=bg, any=any_, n=len(cities)))
    out += [
        tr("Esperanza de vida, satisfacción con la vida y confianza: se publican por provincia o comunidad, así que no "
           "serían la cifra del área.",
           "Life expectancy, life satisfaction and trust: they are published by province or community, so they would "
           "not be the area's own figure."),
        tr("Delitos y proporción de nacidos fuera: ordenarían los lugares por sus delitos o por sus inmigrantes. El "
           "mapa ya deja fuera ese tipo de cifra porque estigmatiza.",
           "Crime and the share born abroad: they would rank places by their offences or by their immigrants. The map "
           "already leaves out this kind of figure because it stigmatises."),
    ]
    out.append(tr(
        "Banda ancha: entre el {lo} y el {hi} de los hogares en el hexágono de cada área; no hay diferencia que ordenar.",
        "Broadband: between {lo} and {hi} of households at each area's hex; there is no spread to rank.")
        .format(**broadband_range(cities)))
    sun = sum(1 for s in clima["stations"] if s.get("sun"))
    out += [
        tr("Horas de sol: solo las miden {n} estaciones de AEMET. En su lugar va la irradiación de PVGIS, con el nombre "
           "«Sol (irradiación)».",
           "Sunshine hours: only {n} AEMET stations measure them. PVGIS irradiation is used instead, under the name "
           "«Sun (irradiation)».").format(n=sun),
        tr("Esfuerzo del alquiler: sale del alquiler y la renta, que ya son criterios.",
           "Rent burden: it comes from rent and income, which are already criteria."),
        tr("Valor de la vivienda: solo es provincial.", "Home value: it is only provincial."),
    ]
    return out


def broadband_range(cities: list[dict]) -> dict:
    lens = next(l for l in load_web("lenses.json")["lenses"] if l["id"] == "broadband")
    vals = [lens["values"][c["cell"]] for c in cities if lens["values"][c["cell"]] is not None]
    pct_ = lambda x: tr("{v} %", "{v}%").format(v=Num(x * 100, 0))
    return {"lo": pct_(min(vals)), "hi": pct_(max(vals))}


def build() -> None:
    cities = load_web("cities.json")
    clima = load_web("clima.json", texts=True)
    transit = load_web("transit.json", texts=True)
    fiestas = load_web("fiestas.json", texts=True)
    aire = load_web("aire.json", optional=True)
    padron = load_interim("ine_padron")
    year = padron["year"]
    pop = lambda c, y=year: padron["municipalities"].get(c, {}).get("pop", {}).get(str(y))
    lau = load_interim("siane")
    world = load_interim("_world")
    proj = active().world_projection(world)
    members = [c["counties"] for c in cities]
    every = sorted({m for ms in members for m in ms})

    # climate at the area's hex
    winter = [rounded(season_mean(clima, c["cell"], WINTER, "mid"), 1) for c in cities]
    summer = [rounded(season_mean(clima, c["cell"], SUMMER, "tmax"), 1) for c in cities]
    rain = [rounded(season_mean(clima, c["cell"], range(1, 13), "sum"), 0) for c in cities]

    # hospital: Padrón-weighted mean over the members
    munis = hp.Municipalities(lau["municipalities"])
    minutes = spain_health.municipal_minutes(munis, spain_health.destinations(munis), every)
    hospital = [rounded(weighted_mean((minutes.get(m), pop(m)) for m in ms), 0) for ms in members]

    # train to Madrid at the area's hex
    lens = transit["lens"]
    train = [lens["values"][c["cell"]] for c in cities]
    station = [None if lens["station"][c["cell"]] is None else transit["stations"][lens["station"][c["cell"]]]["name"]
               for c in cities]

    # people
    adrh_p = load_interim_payload("ine_adrh_indicadores")
    adrh = adrh_p["data"]
    age_year = adrh["years"]["mean_age"]
    age = [rounded(weighted_mean((adrh["mean_age"].get(m), pop(m, age_year)) for m in ms), 1) for ms in members]
    school_p = load_interim_payload("ine_censo_formacion")
    school = school_p["data"]["municipalities"]
    higher = [rounded(pooled_share((school.get(m, {}).get("higher"), school.get(m, {}).get("total")) for m in ms), 4)
              for ms in members]

    # atmosphere
    counted = [fiestas_count(fiestas["fiestas"], ms) for ms in members]
    placed = spain_beaches.place(load_interim("bandera_azul")["beaches"], lau["municipalities"],
                                 load_interim("wikidata_playas")["beaches"], load_interim("osm_playas")["beaches"])
    beaches = [beaches_count(placed, ms) for ms in members]
    bars_p = load_interim_payload("osm_bares")
    bar_count, _ = bar_counts(bars_p["data"]["bars"], lau["municipalities"], proj)
    bars = [rounded(PER * sum(bar_count.get(m, 0) for m in ms) / sum(pop(m) or 0 for m in ms), 1) for ms in members]

    rocio = tr("AEMET, rejilla ROCIO, media {p}", "AEMET, ROCIO grid, {p} mean").format(p=clima["vintage"])
    access = transit["params"]["access_km"]
    criteria = [
        criterion("invierno", "clima", tr("Invierno", "Winter"), tr("Inviernos templados", "Mild winters"),
                  tr("Inviernos fríos", "Cold winters"), "more",
                  {"format": "float", "decimals": 1, "unit": "°C"}, "aemet_rocio", tr(
                      "Temperatura media de diciembre a febrero, la media de la máxima y la mínima diarias. {hex} En "
                      "Canarias el hexágono sube por las laderas y sale más frío que la costa.",
                      "Mean temperature from December to February, the mean of the daily maximum and minimum. {hex} In "
                      "the Canaries the hex climbs the slopes and comes out colder than the coast.").format(hex=HEX),
                  {"values": winter}, rocio),
        criterion("verano", "clima", tr("Verano", "Summer"), tr("Veranos calurosos", "Hot summers"),
                  tr("Veranos frescos", "Cool summers"), "less",
                  {"format": "float", "decimals": 1, "unit": "°C"}, "aemet_rocio", tr(
                      "Media de las máximas diarias de junio a agosto. {hex}",
                      "Mean daily maximum from June to August. {hex}").format(hex=HEX),
                  {"values": summer}, rocio),
        criterion("lluvia", "clima", tr("Lluvia", "Rain"), tr("Mucha lluvia", "Lots of rain"),
                  tr("Poca lluvia", "Little rain"), "less",
                  {"format": "int", "unit": tr("mm al año", "mm a year")}, "aemet_rocio", tr(
                      "Precipitación de un año medio, la suma de los doce meses. {hex}",
                      "Precipitation of an average year, the twelve months added up. {hex}").format(hex=HEX),
                  {"values": rain}, rocio),
        criterion("sol", "clima", tr("Sol (irradiación)", "Sun (irradiation)"), tr("Más sol", "More sun"),
                  tr("Menos sol", "Less sun"), "more",
                  {"format": "int", "unit": tr("kWh/m² al año", "kWh/m² a year")}, "pvgis_irradiacion", tr(
                      "Irradiación global anual sobre un plano horizontal, de la lente Irradiación solar. {hex}",
                      "Annual global irradiation on a horizontal plane, from the Solar irradiation lens. {hex}")
                  .format(hex=HEX), {"lens": "solar_ghi"},
                  vintage(load_interim_payload("pvgis_irradiacion")["vintage"])),
        criterion("alquiler", "dinero", tr("Alquiler", "Rent"), tr("Alquiler caro", "Expensive rent"),
                  tr("Alquiler barato", "Cheap rent"), "less",
                  {"format": "eur", "decimals": 0, "unit": tr("€ al mes", "€ a month"), "per": tr("mes", "month")},
                  "serpavi", tr("Alquiler mensual mediano de la vivienda colectiva del área (SERPAVI), el de su ficha.",
                                "Median monthly rent of the area's flats (SERPAVI), the one on its card."),
                  {"field": "median_rent"}),
        criterion("renta", "dinero", tr("Renta", "Income"), tr("Más renta", "Higher income"),
                  tr("Menos renta", "Lower income"), "more",
                  {"format": "eur", "decimals": 0, "unit": tr("€ por hogar al año", "€ per household a year"),
                   "per": tr("hogar", "household")},
                  "ine_adrh", tr("Renta neta media por hogar del área (Atlas de Distribución de Renta de los Hogares "
                                 "del INE), la de su ficha.",
                                 "Mean net income per household of the area (INE Household Income Distribution "
                                 "Atlas), the one on its card."), {"field": "median_income"}),
        criterion("paro", "dinero", tr("Paro", "Unemployment"), tr("Más paro", "More unemployment"),
                  tr("Menos paro", "Less unemployment"), "less",
                  {"format": "pct", "decimals": 1, "unit": tr("de la población activa", "of the labour force")},
                  "ine_censo_actividad", tr("Tasa de paro del Censo anual de población, la de la ficha del área.",
                                            "Unemployment rate of the Annual Population Census, the one on the "
                                            "area's card."), {"field": "unemployment"}),
        criterion("hospital", "servicios", tr("Hospital", "Hospital"),
                  tr("Hospital lejos", "Hospital far"), tr("Hospital cerca", "Hospital near"), "less",
                  {"format": "duration", "unit": tr("minutos en coche", "minutes by car")}, "cnh_hospitales", tr(
                      "Minutos en coche desde la capital de cada municipio hasta el hospital general público más "
                      "cercano, como en la lente Hospital. {members}",
                      "Minutes by car from each municipality's capital to the nearest public general hospital, as in "
                      "the Hospital lens. {members}").format(members=MEMBERS.format(year=str(year))),
                  {"values": hospital}, vintage(load_interim_payload("cnh_hospitales")["vintage"]),
                  also=["cartociudad_salud", "ine_padron"]),
        criterion("tren", "servicios", tr("Tren a Madrid", "Train to Madrid"),
                  tr("Madrid lejos", "Madrid far"), tr("Madrid cerca", "Madrid near"), "less",
                  {"format": "duration", "unit": tr("de viaje programado", "of scheduled travel")}, "horarios_tren", tr(
                      "El viaje en tren más corto a Madrid desde la mejor estación a {km} km o menos, como en la lente "
                      "Tren a Madrid; al lado, la estación. {hex}",
                      "The shortest train journey to Madrid from the best station {km} km away or less, as in the "
                      "Train to Madrid lens; next to it, the station. {hex}").format(km=access, hex=HEX),
                  {"values": train}, transit["vintage"], detail=station, null_rank="high",
                  null_text=tr("sin tren a Madrid ese día a {km} km o menos: cuenta como el viaje más largo",
                               "no train to Madrid that day within {km} km: it counts as the longest journey")
                  .format(km=access)),
        criterion("edad", "gente", tr("Edad media", "Mean age"), tr("Gente mayor", "Older people"),
                  tr("Gente más joven", "Younger people"), "less",
                  {"format": "years", "decimals": 1, "unit": tr("años", "years")}, "ine_adrh_indicadores", tr(
                      "Edad media de los residentes ({y}). {members}",
                      "Mean age of the residents ({y}). {members}").format(
                      y=str(age_year), members=MEMBERS.format(year=str(age_year))),
                  {"values": age}, vintage(adrh_p["vintage"]), also=["ine_padron"]),
        criterion("estudios", "gente", tr("Estudios superiores", "Higher education"),
                  tr("Más estudios superiores", "More higher education"),
                  tr("Menos estudios superiores", "Less higher education"), "more",
                  {"format": "pct", "decimals": 1, "unit": tr("de 15 años o más", "aged 15 or over")},
                  "ine_censo_formacion", tr(
                      "Residentes de 15 años o más con estudios superiores terminados ÷ residentes de 15 años o más, "
                      "sumados en todos sus municipios.",
                      "Residents aged 15 or over with completed higher education ÷ residents aged 15 or over, added up "
                      "over all its municipalities."),
                  {"values": higher}, vintage(school_p["vintage"])),
        criterion("tamano", "gente", tr("Tamaño", "Size"), tr("Ciudad grande", "Big city"),
                  tr("Ciudad pequeña", "Small city"), "more",
                  {"format": "int", "unit": tr("habitantes", "inhabitants")}, "ine_padron", tr(
                      "Habitantes del área en el Padrón, los de su ficha.",
                      "The area's inhabitants in the Padrón, those on its card."), {"field": "population"}),
        criterion("fiestas", "ambiente", tr("Fiestas en el área", "Fiestas in the area"), tr("Más fiestas", "More fiestas"),
                  tr("Menos fiestas", "Fewer fiestas"), "more",
                  {"format": "int", "unit": tr("fiestas", "fiestas"), "unit_one": tr("fiesta", "fiesta")},
                  "fiestas_interes_turistico", tr(
                      "Fiestas de interés turístico (internacional, nacional o autonómico) que se celebran en algún "
                      "municipio del área, cada una una vez. Crece con el tamaño del área.",
                      "Fiestas of tourist interest (international, national or regional) held in some municipality of "
                      "the area, each once. It grows with the area's size."),
                  {"values": [n for n, _ in counted]}, fiestas["vintage"], also=["fiestas_autonomicas"],
                  detail=[", ".join(names) or None for _, names in counted]),
        criterion("playas", "ambiente", tr("Playas con Bandera Azul en el área", "Blue Flag beaches in the area"),
                  tr("Más playas", "More beaches"), tr("Menos playas", "Fewer beaches"), "more",
                  {"format": "int", "unit": tr("playas", "beaches"), "unit_one": tr("playa", "beach")}, "bandera_azul",
                  tr("Playas con Bandera Azul cuyo municipio, según ADEAC, es del área. Crece con el tamaño del área.",
                     "Blue Flag beaches whose municipality, as ADEAC gives it, is in the area. It grows with the "
                     "area's size."),
                  {"values": beaches}, vintage(load_interim_payload("bandera_azul")["vintage"])),
        criterion("bares", "ambiente", tr("Bares", "Bars"), tr("Más bares", "More bars"),
                  tr("Menos bares", "Fewer bars"), "more",
                  {"format": "float", "decimals": 1, "unit": tr("por 1.000 habitantes", "per 1,000 inhabitants")},
                  "osm_bares", tr(
                      "Bares y pubs de OpenStreetMap en los municipios del área ÷ sus habitantes del Padrón ({year}), "
                      "× 1.000. Lo mapean voluntarios y la cobertura es desigual: un área bien mapeada sale por "
                      "encima de una que no lo está.",
                      "OpenStreetMap bars and pubs in the area's municipalities ÷ their Padrón inhabitants ({year}), "
                      "× 1,000. Volunteers map them and coverage is uneven: a well-mapped area comes out above one "
                      "that is not.").format(year=str(year)),
                  {"values": bars}, vintage(bars_p["vintage"]), also=["ine_padron"]),
    ]
    doc = {"version": VERSION, "cities": [c["id"] for c in cities],
           "groups": [{"id": g, "name": n} for g, n in GROUPS], "criteria": criteria,
           "excluded": excluded(cities, aire, clima)}
    write_web(FILE, doc)
    covered = {c["id"]: sum(v is not None for v in c["values"]) for c in criteria if "values" in c}
    print(f"    {len(criteria)} criteria over {len(cities)} areas; with a value: {covered}")


# ------------------------------------------------------------------ check

def _sources(criterion_: dict) -> list[str]:
    return [criterion_.get("source"), *criterion_.get("also_sources", [])]


def check(web_dir) -> list[tuple[str, str]]:
    """Ids as cities.json's, each criterion with exactly one of field/lens/values naming something that exists,
    lists of 86, finite values, valid directions, every area covered (the train ≥ TREN_MIN)."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the «¿Dónde te mudarías?» panel is off)")] if is_es else []
    doc = json.loads(path.read_text())
    cities = json.loads((web_dir / "cities.json").read_text())
    lenses = json.loads((web_dir / "lenses.json").read_text())
    lens_by = {l["id"]: l for l in lenses["lenses"]}
    n, bad = len(cities), []
    if doc.get("cities") != [c["id"] for c in cities]:
        bad.append("ids differ from cities.json")
    groups = {g["id"] for g in doc.get("groups", [])}
    seen, coverage = set(), {}
    for c in doc.get("criteria", []):
        cid = c.get("id", "")
        if not isinstance(cid, str) or not ID.match(cid) or cid in seen:
            bad.append(f"criterion id {cid!r} is not [a-z]+ or repeats")
            continue
        seen.add(cid)
        where = [k for k in ("field", "lens", "values") if k in c]
        if len(where) != 1:
            bad.append(f"{cid}: has {where or 'none'} of field/lens/values, not exactly one")
            continue
        if c.get("group") not in groups:
            bad.append(f"{cid}: unknown group {c.get('group')!r}")
        if c.get("dir") not in DIRS:
            bad.append(f"{cid}: dir {c.get('dir')!r}")
        if c.get("format") not in FORMATS:
            bad.append(f"{cid}: format {c.get('format')!r}")
        if "null_rank" in c and c["null_rank"] != "high":
            bad.append(f"{cid}: null_rank {c['null_rank']!r}")
        if where == ["field"]:
            if any(c["field"] not in city for city in cities):
                bad.append(f"{cid}: cities.json has no field {c['field']!r}")
                continue
            vals = [city[c["field"]] for city in cities]
        elif where == ["lens"]:
            lens = lens_by.get(c["lens"])
            if lens is None:
                bad.append(f"{cid}: lenses.json has no lens {c['lens']!r}")
                continue
            vals = [lens["values"][city["cell"]] for city in cities]
        else:
            vals = c["values"]
            if not isinstance(vals, list) or len(vals) != n:
                bad.append(f"{cid}: values is not a list of {n}")
                continue
        if "detail" in c and (not isinstance(c["detail"], list) or len(c["detail"]) != n):
            bad.append(f"{cid}: detail is not a list of {n}")
        if any(v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v))
               for v in vals):
            bad.append(f"{cid}: a value that is not a finite number")
            continue
        coverage[cid] = sum(v is not None for v in vals)
        least = TREN_MIN if cid == "tren" else n
        if coverage[cid] < least:
            bad.append(f"{cid}: {coverage[cid]} of {n} areas have a value (at least {least})")
    sources = {s["id"] for s in json.loads((web_dir / "sources.json").read_text())} \
        if (web_dir / "sources.json").exists() else None
    if sources is not None:
        if missing := sorted({s for c in doc.get("criteria", []) for s in _sources(c) if s and s not in sources}):
            bad.append(f"sources not in sources.json: {missing}")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:8]))]
    full = sum(v == n for v in coverage.values())
    return [("PASS", f"{FILE}: {len(coverage)} criteria over {n} areas, {full} with every area"
                     f"{', tren ' + str(coverage['tren']) if 'tren' in coverage else ''}")]
