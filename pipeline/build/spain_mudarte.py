"""mudarte.json: the criteria of the «¿Dónde te mudarías?» panel (web/js/ext/mudarte; DECISIONS A84, E250), one value per
large urban area (cities.json, same order) for each of 15 criteria the visitor can weigh.

* **A criterion** names where its values are: a field of cities.json (`field`), a lens of lenses.json read at the
  area's own hex (`lens`), or its own list of 86 (`values`) built here from the interims and the other web files.
  Nothing of cities.json or lenses.json is copied; the browser reads them.
* **Per area**: the climate and the sun as the mean of the footprint's hexes weighted by each hex's urbanised land
  (CORINE, the `developed` lens), so a coast where people live outweighs the mountain above it; the train at the
  area's hex (`city.cell`), as the Hours to Madrid by train lens paints it, except a station across the sea (its province is
  neither the area's nor a land neighbour of it: Ceuta's Algeciras) and the Madrid area itself (0); the hospital and
  the mean age as the mean of the member municipalities weighted by their Padrón residents; higher education pooled
  over the members, and so is the commerce criterion (DECISIONS E432): Σ commercial properties ÷ Σ residential,
  commercial and industrial ones of the Catastro (spain_rci.CLASSES), null for the four areas whose members are all
  foral; the State's tourist-interest fiestas and the Blue Flag beaches counted in the members.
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

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, tr
from ..core.store import load_interim, load_interim_payload, load_web, write_web
from ..countries import active
from ..sources.es import health_places as hp
from . import spain_beaches, spain_health, spain_land, spain_rci
from .spain_fiesta import PER, bar_counts
from .texts_es import vintage

REQUIRES = ["cities.json", "lenses.json", "nation.json", "world.json", "clima.json", "transit.json", "fiestas.json", "aire.json",
            "ine_padron", "ine_adrh_indicadores", "fiestas_autonomicas", "ine_censo_formacion", "osm_bares", "pvgis_irradiacion", "siane",
            "_world", "catastro_municipios"] + spain_health.SOURCES + spain_beaches.REQUIRES
FILE = "mudarte.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
WINTER, SUMMER = (12, 1, 2), (6, 7, 8)
DETAIL_FIESTAS = 3  # fiesta names an area's row shows
STATE = ("internacional", "nacional")  # the State's declarations, the same everywhere in Spain; they are what counts
RANK = {"internacional": 0, "nacional": 1, "autonomica": 2}
FORMATS = {"eur", "int", "float", "pct", "duration", "years"}
DIRS = {"more", "less"}
# check(): the criteria that may miss areas cover at least this many (DECISIONS A159): the train 73 of 86 in December
# 2026, commerce all but the four areas whose members are all foral (Bilbao, Donostia, Pamplona, Vitoria).
MIN_COVERED = {"tren": 70, "comercio": 82}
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
URBAN = tr("Es la media de los hexágonos de la huella del área ponderada por la superficie construida de cada uno "
           "(la lente «Superficie construida (CORINE)»), para que cuente donde vive la gente y no el monte de al lado.",
           "It is the mean of the hexes of the area's footprint weighted by the built-up land of each (the "
           "“Built-up land (CORINE)” lens), so that where people live counts and not the hills next to it.")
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


def commerce_share(units: dict, members) -> float | None:
    """Σ commercial properties ÷ Σ residential, commercial and industrial properties of the members with a Catastro
    record (a foral member has none); None when no member has one. Fails when a common-regime member has no record,
    which would change the area's share without a word."""
    if missing := [m for m in members if m not in units and not spain_land.is_foral(m)]:
        raise RuntimeError(f"mudarte: comercio: no Catastro record for the common-regime members {missing[:5]}")
    parts = [spain_rci.class_units(units.get(m)) for m in members]
    return pooled_share((u[1], sum(u)) for u in parts if u)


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


def footprint_mean(at, footprint, weight) -> float | None:
    """Σ at(cell)·weight[cell] ÷ Σ weight[cell] over the footprint's hexes with a value and a positive weight."""
    return weighted_mean((at(x), weight[x]) for x in footprint)


def fiestas_count(fiestas: list[dict], members) -> tuple[int, list[str], int]:
    """(the State's fiestas, Internacional or Nacional, with at least one member municipality, each once; up to
    DETAIL_FIESTAS of their names, Internacional first; the communities' fiestas there, which do not count)."""
    members = set(members)
    held = [f for f in fiestas if members & set(f["municipalities"])]
    state = sorted((f for f in held if f["category"] in STATE), key=lambda f: RANK[f["category"]])
    return len(state), [f["name"] for f in state][:DETAIL_FIESTAS], len(held) - len(state)


def fiestas_detail(names: list, regional: int) -> Text | str | None:
    """An area's fiesta line: the State's names, then how many the community declared there, which do not count."""
    parts = [", ".join(names)] if names else []
    if regional:
        parts.append(tr("{plus}{n} de interés autonómico, fuera de la cuenta", "{plus}{n} of regional interest, not "
                        "counted").format(plus="+ " if names else "", n=str(regional)))
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else tr("{a} {b}", "{a} {b}").format(a=parts[0], b=parts[1])


def listed(names: list[str]) -> Text:
    """«A, B y C» / "A, B and C"."""
    head, last = ", ".join(names[:-1]), names[-1]
    return tr(f"{head} y {last}", f"{head} and {last}") if head else tr(last, last)


def hm(minutes: int) -> str:
    """Minutes as the map writes a duration (core.lens.hoursMinutes, the same in Spanish and English): 6 h 11 min."""
    h, m = divmod(round(minutes), 60)
    return f"{m} min" if not h else f"{h} h" if not m else f"{h} h {m} min"


def land_neighbours(grid: HexGrid, owner: list) -> dict[int, set[int]]:
    """Each province (owner index) → the provinces it shares a hex edge with on land; an island has none."""
    out: dict[int, set[int]] = {}
    for i, a in enumerate(owner):
        if a is None or a < 0:
            continue
        for j in grid.neighbours(i):
            b = owner[j]
            if b is not None and b >= 0 and b != a:
                out.setdefault(a, set()).add(b)
    return out


def reachable(station_province: int, area_provinces: set[int], neighbours: dict[int, set[int]]) -> bool:
    """A station counts for an area when its province is the area's or a land neighbour of it, never across the sea."""
    return station_province in area_provinces or bool(neighbours.get(station_province, set()) & area_provinces)


def beaches_count(placed: list[dict], members) -> int:
    """Blue Flag beaches with a town (spain_beaches.place) among the members; a shared beach counts once."""
    members = set(members)
    return sum(1 for b in placed if members & set(b["towns"]))


def per_thousand(count: int, people: int) -> float | None:
    """count × PER ÷ people; None for an area with no Padrón residents."""
    return PER * count / people if people else None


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


def excluded(cities: list[dict], aire: dict | None, clima: dict, bars: list) -> list[Text]:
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
        tr("Esperanza de vida: el mapa la tiene para los municipios que calcula el INE en sus Indicadores Demográficos "
           "Básicos y, para el resto, la de su provincia, así que la de un área mezclaría las dos. El INE también la "
           "publica para 126 ciudades en sus Indicadores Urbanos, con sus propias áreas urbanas funcionales, que no "
           "son las 86 de AUDES, y el mapa no descarga esa operación.",
           "Life expectancy: the map has it for the municipalities the INE works it out for in its Basic Demographic "
           "Indicators and, for the rest, their province's, so an area's would mix the two. The INE also publishes it "
           "for 126 cities in its Urban Indicators, with its own functional urban areas, which are not the 86 AUDES "
           "areas, and the map does not fetch that operation."),
        tr("Satisfacción con la vida y confianza: la Encuesta de Condiciones de Vida diseña su muestra por comunidad "
           "autónoma, así que no serían la cifra del área.",
           "Life satisfaction and trust: the Living Conditions Survey designs its sample by autonomous community, so "
           "they would not be the area's own figure."),
        tr("Delitos y proporción de nacidos fuera: ordenarían los lugares por sus delitos o por sus inmigrantes. El "
           "mapa ya deja fuera ese tipo de cifra porque estigmatiza.",
           "Crime and the share born abroad: they would rank places by their offences or by their immigrants. The map "
           "already leaves out this kind of figure because it stigmatises."),
    ]
    out.append(tr(
        "Banda ancha: entre el {lo} y el {hi} de los hogares en el hexágono de cada área; no hay diferencia que ordenar.",
        "Broadband: between {lo} and {hi} of households at each area's hex; there is no spread to rank.")
        .format(**broadband_range(cities)))
    held = [b for b in bars if b is not None] or [0.0]
    out.append(tr(
        "Bares: OpenStreetMap recoge entre {lo} y {hi} bares por 1.000 habitantes en las {n} áreas. Los mapean "
        "voluntarios y la cobertura cambia de un área a otra, así que no se sabe qué parte de la diferencia son bares "
        "y qué parte es mapeo.",
        "Bars: OpenStreetMap records between {lo} and {hi} bars per 1,000 inhabitants in the {n} areas. Volunteers map "
        "them and coverage changes from one area to another, so there is no telling how much of the difference is "
        "bars and how much is mapping.").format(lo=Num(min(held), 1), hi=Num(max(held), 1), n=len(cities)))
    sun = sum(1 for s in clima["stations"] if s.get("sun"))
    out += [
        tr("Horas de sol: solo las dan {n} estaciones de las normales de AEMET que usa el mapa. En su lugar va la "
           "irradiación de PVGIS, con el nombre «Sol (irradiación)».",
           "Sunshine hours: only {n} stations of the AEMET normals the map uses give them. PVGIS irradiation is used "
           "instead, under the name \u201cSun (irradiation)\u201d.").format(n=sun),
        tr("Esfuerzo del alquiler: sale del alquiler y la renta, que ya son criterios.",
           "Rent burden: it comes from rent and income, which are already criteria."),
        tr("Valor de la vivienda: el mapa solo lo tiene por provincia, porque la serie del Ministerio de Vivienda por "
           "municipio no se puede descargar.",
           "Home value: the map only has it by province, because the Ministry of Housing's series by municipality "
           "cannot be downloaded."),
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

    # climate and sun over the footprint, weighted by each hex's urbanised land
    lenses = {l["id"]: l for l in load_web("lenses.json")["lenses"]}
    urban = lenses["developed"]["values"]
    over = lambda at, d: [rounded(footprint_mean(at, c["footprint"], urban), d) for c in cities]
    winter = over(lambda x: season_mean(clima, x, WINTER, "mid"), 1)
    summer = over(lambda x: season_mean(clima, x, SUMMER, "tmax"), 1)
    rain = over(lambda x: season_mean(clima, x, range(1, 13), "sum"), 0)
    sun = over(lambda x: lenses["solar_ghi"]["values"][x], 0)

    # hospital: Padrón-weighted mean over the members
    munis = hp.Municipalities(lau["municipalities"])
    minutes = spain_health.municipal_minutes(munis, spain_health.destinations(munis), every)
    hospital = [rounded(weighted_mean((minutes.get(m), pop(m)) for m in ms), 0) for ms in members]

    # train to Madrid at the area's hex: not from a station across the sea; the Madrid area is the destination
    wj = load_web("world.json")
    owner = wj["owner"]
    neighbours = land_neighbours(HexGrid(**wj["grid"]), owner)
    by_abbr = {st["abbr"]: k for k, st in enumerate(wj["states"])}
    madrid = {s_["cell"] for s_ in transit["stations"] if s_.get("madrid")}
    train, station = [], []
    for c in cities:
        k = transit["lens"]["station"][c["cell"]]
        s_ = None if k is None else transit["stations"][k]
        if madrid & set(c["footprint"]):
            train.append(0)
            station.append(tr("es Madrid, el destino", "it is Madrid, the destination"))
        elif s_ is None or not reachable(owner[s_["cell"]], {by_abbr[a] for a in c["states"]}, neighbours):
            train.append(None)
            station.append(None)
        else:
            total, ride = transit["lens"]["values"][c["cell"]], s_["best"]["min"]
            train.append(total)
            station.append(tr("{s}: {ride} de tren y {walk} hasta la estación",
                              "{s}: {ride} by train and {walk} to the station")
                           .format(s=s_["name"], ride=hm(ride), walk=hm(total - ride)))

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
    cat_p = load_interim_payload("catastro_municipios")
    commerce = [rounded(commerce_share(cat_p["data"]["municipalities"], ms), 4) for ms in members]
    counted = [fiestas_count(fiestas["fiestas"], ms) for ms in members]
    no_scheme = listed([t.split(":")[0] for _, t in sorted(load_interim("fiestas_autonomicas")["none"].items())])
    placed = spain_beaches.place(load_interim("bandera_azul")["beaches"], lau["municipalities"],
                                 load_interim("wikidata_playas")["beaches"], load_interim("osm_playas")["beaches"])
    beaches = [beaches_count(placed, ms) for ms in members]
    bars_p = load_interim_payload("osm_bares")
    bar_count, _ = bar_counts(bars_p["data"]["bars"], lau["municipalities"], proj)
    # bars only for the excluded line: OpenStreetMap's coverage is too uneven to rank areas by
    bars = [rounded(per_thousand(sum(bar_count.get(m, 0) for m in ms), sum(pop(m) or 0 for m in ms)), 1)
            for ms in members]

    rocio = tr("AEMET, rejilla ROCIO, media {p}", "AEMET, ROCIO grid, {p} mean").format(p=clima["vintage"])
    access = transit["params"]["access_km"]
    criteria = [
        criterion("invierno", "clima", tr("Invierno", "Winter"), tr("Inviernos templados", "Mild winters"),
                  tr("Inviernos fríos", "Cold winters"), "more",
                  {"format": "float", "decimals": 1, "unit": "°C"}, "aemet_rocio", tr(
                      "Temperatura media de diciembre a febrero, la media de la máxima y la mínima diarias. {u}",
                      "Mean temperature from December to February, the mean of the daily maximum and minimum. {u}")
                  .format(u=URBAN), {"values": winter}, rocio, also=["corine"]),
        criterion("verano", "clima", tr("Verano", "Summer"), tr("Veranos calurosos", "Hot summers"),
                  tr("Veranos frescos", "Cool summers"), "less",
                  {"format": "float", "decimals": 1, "unit": "°C"}, "aemet_rocio", tr(
                      "Media de las máximas diarias de junio a agosto. {u}",
                      "Mean daily maximum from June to August. {u}").format(u=URBAN),
                  {"values": summer}, rocio, also=["corine"]),
        criterion("lluvia", "clima", tr("Lluvia", "Rain"), tr("Mucha lluvia", "Lots of rain"),
                  tr("Poca lluvia", "Little rain"), "less",
                  {"format": "int", "unit": tr("mm al año", "mm a year")}, "aemet_rocio", tr(
                      "Precipitación de un año medio, la suma de los doce meses. {u}",
                      "Precipitation of an average year, the twelve months added up. {u}").format(u=URBAN),
                  {"values": rain}, rocio, also=["corine"]),
        criterion("sol", "clima", tr("Sol (irradiación)", "Sun (irradiation)"), tr("Más sol", "More sun"),
                  tr("Menos sol", "Less sun"), "more",
                  {"format": "int", "unit": tr("kWh/m² al año", "kWh/m² a year")}, "pvgis_irradiacion", tr(
                      "Irradiación global anual sobre un plano horizontal, de la lente Irradiación solar. {u}",
                      "Annual global irradiation on a horizontal plane, from the Solar irradiation lens. {u}")
                  .format(u=URBAN), {"values": sun},
                  vintage(load_interim_payload("pvgis_irradiacion")["vintage"]), also=["corine"]),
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
                  tr("Hospital lejos", "Hospital far away"), tr("Hospital cerca", "Hospital nearby"), "less",
                  {"format": "duration", "unit": tr("minutos en coche", "minutes by car")}, "cnh_hospitales", tr(
                      "Minutos en coche desde la capital de cada municipio hasta el hospital general público más "
                      "cercano, como en la lente Hospital. {members} Cada municipio cuenta desde su capital, aunque "
                      "casi todos sus vecinos vivan en otro núcleo: Santa Lucía de Tirajana sale lejos porque su "
                      "capital está en el monte y no en Vecindario, en la costa.",
                      "Minutes by car from each municipality's capital to the nearest public general hospital, as in "
                      "the Hospital lens. {members} Each municipality counts from its capital, even when almost all "
                      "its residents live in another town: Santa Lucía de Tirajana comes out far because its capital "
                      "is in the hills and not in Vecindario, on the coast.").format(members=MEMBERS.format(year=str(year))),
                  {"values": hospital}, vintage(load_interim_payload("cnh_hospitales")["vintage"]),
                  also=["cartociudad_salud", "ine_padron"]),
        criterion("tren", "servicios", tr("Tren a Madrid", "Train to Madrid"),
                  tr("Madrid lejos", "Far from Madrid"), tr("Madrid cerca", "Close to Madrid"), "less",
                  {"format": "duration", "unit": tr("de viaje programado más el camino hasta la estación",
                                                    "of scheduled travel plus the way to the station")},
                  "horarios_tren", tr(
                      "El viaje en tren más corto a Madrid desde la mejor estación a {km} km o menos del centro del "
                      "hexágono del área, más el camino hasta ella en línea recta a {kmh} km/h (una convención del "
                      "mapa, no un tiempo en coche), como en la lente Horas a Madrid en tren; al lado, la estación y "
                      "las dos partes. Dos áreas con la misma estación difieren en ese camino. No cuenta una estación "
                      "al otro lado del mar: su provincia tiene que ser la del área o una vecina por tierra, y la de "
                      "Ceuta, Algeciras, no lo es. El área de Madrid es el destino y cuenta 0. {hex}",
                      "The shortest train journey to Madrid from the best station {km} km or less from the centre of "
                      "the area's hex, plus the way there in a straight line at {kmh} km/h (a convention of the map, "
                      "not a driving time), as in the Hours to Madrid by train lens; next to it, the station and the "
                      "two parts. Two areas with the same station differ by that way. A station across the sea does "
                      "not count: its province must be the area's or a land neighbour, and Ceuta's, Algeciras, is not. "
                      "The Madrid area is the destination and counts 0. "
                      "{hex}").format(km=access, kmh=transit["params"]["access_kmh"], hex=HEX),
                  {"values": train}, transit["vintage"], detail=station, null_rank="high",
                  null_text=tr("sin tren a Madrid ese día desde una estación a {km} km o menos en su lado del mar: "
                               "cuenta como el viaje más largo",
                               "no train to Madrid that day from a station {km} km away or less on its side of the "
                               "sea: it counts as the longest journey").format(km=access)),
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
                      "Fiestas de interés turístico internacional o nacional, las que declara el Estado con las mismas "
                      "reglas en toda España, que se celebran en algún municipio del área, cada una una vez. Crece "
                      "con el tamaño del área. Las de interés autonómico van al lado y no cuentan: cada comunidad "
                      "declara las suyas con sus reglas y {none} no declaran ninguna.",
                      "Fiestas of international or national tourist interest, the ones the State declares under the "
                      "same rules all over Spain, held in some municipality of the area, each once. It grows with the "
                      "area's size. Those of regional interest go next to it and do not count: each community "
                      "declares its own under its own rules, and {none} declare none.").format(none=no_scheme),
                  {"values": [n for n, _, _ in counted]}, fiestas["vintage"], also=["fiestas_autonomicas"],
                  detail=[fiestas_detail(names, regional) for _, names, regional in counted]),
        criterion("playas", "ambiente", tr("Playas con Bandera Azul en el área", "Blue Flag beaches in the area"),
                  tr("Más playas", "More beaches"), tr("Menos playas", "Fewer beaches"), "more",
                  {"format": "int", "unit": tr("playas", "beaches"), "unit_one": tr("playa", "beach")}, "bandera_azul",
                  tr("Playas con Bandera Azul cuyo municipio, según ADEAC, es del área. Crece con el tamaño del área.",
                     "Blue Flag beaches whose municipality, as ADEAC gives it, is in the area. It grows with the "
                     "area's size."),
                  {"values": beaches}, vintage(load_interim_payload("bandera_azul")["vintage"])),
    ]
    criteria.append(criterion(
        "comercio", "ambiente", tr("Comercio, oficinas y hostelería", "Shops, offices and hospitality"),
        tr("Más comercio y oficinas", "More shops and offices"), tr("Menos comercio y oficinas", "Fewer shops and offices"), "more",
        {"format": "pct", "decimals": 1, "unit": tr("de los inmuebles residenciales, comerciales e industriales",
                                                     "of the residential, commercial and industrial properties")},
        "catastro_municipios", tr(
            "Inmuebles de uso comercial, oficinas, ocio y hostelería y espectáculos ÷ inmuebles de esos usos más los "
            "residenciales e industriales, sumados en todos sus municipios (Dirección General del Catastro), como en "
            "la lente «Residencial, comercial, industrial». Cuenta inmuebles, no superficie: un piso y un local "
            "cuentan uno cada uno.",
            "Properties in commercial, office, leisure and hospitality and show use ÷ properties of those uses plus "
            "the residential and industrial ones, added up over all its municipalities (Dirección General del "
            "Catastro), as in the 'Residential, commercial, industrial' lens. It counts properties, not floor area: a "
            "flat and a shop count one each."),
        {"values": commerce}, vintage(cat_p["vintage"]),
        null_text=spain_land.FORAL))
    doc = {"version": VERSION, "cities": [c["id"] for c in cities],
           "groups": [{"id": g, "name": n} for g, n in GROUPS], "criteria": criteria,
           "excluded": excluded(cities, aire, clima, bars)}
    write_web(FILE, doc)
    covered = {c["id"]: sum(v is not None for v in c["values"]) for c in criteria if "values" in c}
    print(f"    {len(criteria)} criteria over {len(cities)} areas; with a value: {covered}")


# ------------------------------------------------------------------ check

def _sources(criterion_: dict) -> list[str]:
    return [criterion_.get("source"), *criterion_.get("also_sources", [])]


def check(web_dir) -> list[tuple[str, str]]:
    """Ids as cities.json's, each criterion with exactly one of field/lens/values naming something that exists,
    lists of 86, finite values, valid directions, every area covered (those of MIN_COVERED, at least that many)."""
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
        least = MIN_COVERED.get(cid, n)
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
    partial = "".join(f", {cid} {coverage[cid]}" for cid in MIN_COVERED if cid in coverage)
    return [("PASS", f"{FILE}: {len(coverage)} criteria over {n} areas, {full} with every area{partial}")]
