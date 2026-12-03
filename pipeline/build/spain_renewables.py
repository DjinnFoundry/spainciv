"""Spain's energy lenses (group "Energía"): mean wind at 100 m, yearly solar irradiation and the renewable capacity in
service, per hex.

* **Wind and irradiation** are the mean of the raster pixels under each land hex's 1 km lattice points
  (spain_lattice.land_points, 84 per hex) that fall inside a SIANE municipality, so a coastal hex does not mix in the
  sea's wind; a point takes the pixel that contains it, from the first window that has a value there. A hex whose
  points all lack a value is null (none today: the wind source reads Ceuta and Melilla at full resolution).
* **Installed renewables** add up the MW of every plant in service that powerplantmatching (OpenStreetMap on the
  Canary Islands) lists as wind, solar (PV and solar thermal), hydro without pumped storage or solid biomass, placed
  on the map as the resources builder places them (resources.Placer, offshore plants up to OFFSHORE_RINGS rings to
  the coast). Every plant counts, while the map's wind and solar icons start at spain_resources.CLUSTER_MIN per hex.
  A hex without a plant on the list is null (drawn grey), not 0, so it does not take the ramp's darkest colour. The
  Canary provinces are `partial_states`: no source lists the islands' renewables with their capacity (REE counts
  1173 MW at the end of 2025, the list 72), so the energy advisor gives them no total. `sited` are the plants
  that a map site of resources.json names alone in their hex: the tooltip leaves them out of the lens's list when it
  shows that site's line.

The builder is spain.py, which calls `lenses()` with the lattice points it shares with spain_fauna.py; SOURCES go into
its REQUIRES. Rules: DECISIONS.md E233, F95, F61-F63, A72.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.lang import Num, tr
from ..core.store import load_interim
from ..countries import active
from . import lens_files
from .lenses import places_file
from .resources import Placer
from .spain_national import hexes_mean, national
from .spain_resources import CLUSTER_MIN, OFFSHORE_RINGS, plant_name, plant_sites

SOURCES = ["global_wind_atlas", "pvgis_irradiacion", "power_plants_es"]
GROUP = "energy"
RENEWABLE = {"wind", "solar", "hydro", "biomass"}
FUEL_LABEL = {"wind": tr("eólica", "wind"), "solar": tr("solar", "solar"), "hydro": tr("hidráulica", "hydro"),
              "biomass": tr("biomasa", "biomass")}
CANARIES = {"35", "38"}
# REE's press notes on the 2025 electricity system: the Canary Islands' renewables (1173 MW), and, p. 1 of the
# national note, of 150.8 GW installed counting self-consumption, wind 22.1 % (33.3 GW), photovoltaics "casi 50 GW"
# and hydro 11.3 % (17.0 GW), with storage (pumped and batteries) apart, 3427 MW.
REE_CANARIAS = {"mw": 1173, "url": "https://www.ree.es/sites/default/files/07_SALA_PRENSA/Documentos/2026/np-canarias.pdf"}
REE_SPAIN = {"wind_gw": round(0.221 * 150.8, 1), "pv_gw": 50, "hydro_gw": round(0.113 * 150.8, 1),
             "storage_gw": round(3427 / 1000, 1), "url": "https://www.ree.es/sites/default/files/2026-03/1103_NP_ISE_2025.pdf"}
# A plant of the list whose name says it is on the Canary Islands must be placed there (two GEM rows were geocoded
# to Granada, power.PPM_FIXES).
CANARY_NAMES = ("Hierro Hidroeolico", "Arinaga", "Tenerife", "Lanzarote", "Fuerteventura", "Gomera", "Gran Canaria")
NEAR_KM, NEAR_MW, STACK = 5.0, 0.5, 3  # the check's NOTEs: likely duplicates and geocoder centroids
WIND_RANGE, GHI_RANGE = (1.5, 15.0), (1000, 2400)
MAX_NULL_WIND = 10
TOP = 5

WIND_RAMP = ["#0b1a1f", "#123a44", "#1d5f6b", "#2f8791", "#5db3b4", "#a6e0d6"]
SUN_RAMP = ["#1f1405", "#4a2e08", "#7a4b0c", "#ad6d12", "#dc9a2a", "#ffd36b"]
POWER_RAMP = ["#0c1a10", "#173a20", "#235d30", "#378446", "#5fae63", "#a9dc96"]
# The capacity lens's plant lines ({names, labels}, places_from), loaded when the lens first opens, so lenses.json and
# its English overlay stay within their budget (countries/es.py lens_files).
PLACES = "centrales_renovables"

LENSES = {
    "wind_speed": {"name": tr("Viento", "Wind"), "emoji": "🌬️", "icon": "r-wind", "source": "global_wind_atlas",
                   "format": "float", "decimals": 1, "unit": tr("m/s de media a 100 m", "m/s mean at 100 m"),
                   "higher_is": "good", "ramp": WIND_RAMP},
    "solar_ghi": {"name": tr("Irradiación solar", "Solar irradiation"), "emoji": "🔆", "icon": "r-solar",
                  "source": "pvgis_irradiacion", "format": "int",
                  "unit": tr("kWh/m² al año en horizontal", "kWh/m² a year on a horizontal plane"), "higher_is": "good",
                  "ramp": SUN_RAMP},
    "renewables_mw": {"name": tr("Potencia renovable", "Renewable capacity"), "emoji": "🔌", "icon": "l-renewables",
                      "source": "power_plants_es", "format": "float", "decimals": 1, "whole_from": 10,
                      "unit": tr("MW renovables instalados", "MW of renewables installed"), "higher_is": "neutral",
                      "ramp": POWER_RAMP},
}


# --- rasters -----------------------------------------------------------------------------------------------------

def sampler(windows: list[dict], missing=None):
    """lon, lat → the value of the first window's pixel that holds the point and has one, else None. A window's values
    may be a string, one character per pixel, with `missing` for no value (miteco_zonificacion_renovables)."""
    def at(lon: float, lat: float):
        for w in windows:
            col = math.floor((lon - w["lon0"]) / w["dlon"])
            row = math.floor((w["lat0"] - lat) / w["dlat"])
            if 0 <= col < w["width"] and 0 <= row < w["height"]:
                v = w["values"][row * w["width"] + col]
                if v is not None and v != missing:
                    return v
        return None
    return at


def lattice_mean(points: dict[int, list[tuple[float, float, int]]], windows: list[dict], size: int,
                 digits: int) -> list:
    """Per hex, the mean of the raster under its lattice points inside a municipality (index >= 0), rounded to
    `digits` (0 = whole numbers); None off land and where no such point has a value."""
    at = sampler(windows)
    values: list = [None] * size
    for cell, pts in points.items():
        got = [v for lon, lat, k in pts if k >= 0 for v in (at(lon, lat),) if v is not None]
        if got:
            mean = sum(got) / len(got)
            values[cell] = round(mean) if digits == 0 else round(mean, digits)
    return values


# --- installed capacity ------------------------------------------------------------------------------------------

def renewable_plants(plants: list[dict]) -> list[dict]:
    """The interim's plants whose fuel is in RENEWABLE (the interim keeps only those in service in its year)."""
    return [p for p in plants if p["fuel"] in RENEWABLE]


def place_plants(plants: list[dict], place) -> tuple[list[tuple[dict, int]], list[dict]]:
    """(plant, cell) of each plant on a land hex, and the plants that fall off the map. A plant on land whose hex and
    first ring are sea on the map (Formentera Solar, on the coast of a small island) gets the offshore plants' reach,
    OFFSHORE_RINGS rings, so it still counts."""
    placed, off = [], []
    for p in plants:
        _, _, cell = place(p["lon"], p["lat"], rings=OFFSHORE_RINGS if p["offshore"] else 1)
        if cell < 0 and not p["offshore"]:
            _, _, cell = place(p["lon"], p["lat"], rings=OFFSHORE_RINGS)
        (placed.append((p, cell)) if cell >= 0 else off.append(p))
    return placed, off


# A name that already says its kind ('Parque eólico Las Majas', 'Las Majas Wind Farm') is not followed by the fuel.
SAYS_FUEL = {"es": {"wind": "eólic", "solar": "solar", "hydro": "hidroeléctric", "biomass": "biomasa"},
             "en": {"wind": "wind", "solar": "solar", "hydro": "hydro", "biomass": "biomass"}}


def plant_line(p: dict):
    """'Parque eólico Las Majas (48 MW)', 'Belesar (hidráulica, 225 MW)'."""
    name, mw = plant_name(p["name"]), Num(round(p["mw"], 1))
    lines = {}
    for lang in ("es", "en"):
        fuel = None if SAYS_FUEL[lang][p["fuel"]] in name[lang].lower() else FUEL_LABEL[p["fuel"]][lang]
        lines[lang] = (f"{{name}} ({fuel}, {{mw}} MW)" if fuel else "{name} ({mw} MW)")
    return tr(lines["es"], lines["en"]).format(name=name, mw=mw)


def mw_value(mw: float) -> float:
    """A hex's MW as the lens stores it: whole from 10 MW (`whole_from`), else to 0.1 MW, halves up. The sum is first
    rounded to a millionth, so the order the plants were added in never moves it across a half."""
    mw = round(mw, 6)
    tenths = math.floor(mw * 10 + 0.5) / 10  # 12.5 MW → 13, not Python's 12
    return math.floor(mw + 0.5) if tenths >= LENSES["renewables_mw"]["whole_from"] else tenths


def sited_plants(plants: list[dict], place) -> set[tuple[int, int]]:
    """(id(plant), cell) of each plant that is the only plant of a map site (spain_resources.plant_sites)."""
    return {(id(group[0][0]), cell) for _, cell, group in plant_sites(plants, place) if len(group) == 1}


def installed(placed: list[tuple[dict, int]], owner: list[int], provinces: list[str],
              sited: set[tuple[int, int]] = frozenset()) -> dict:
    """{values, names, labels, sited, partial_states} of the installed lens: Σ MW per land hex, null where there is
    no plant; names are the plants, labels each hex's plants by MW, largest first; sited the indices of the plants a
    map site names alone; partial_states the owner indices of the Canary provinces."""
    by_cell: dict[int, list[int]] = defaultdict(list)
    for k, (_, cell) in enumerate(placed):
        by_cell[cell].append(k)
    values: list = [None] * len(owner)
    labels: list = [None] * len(owner)
    for cell, ks in by_cell.items():
        if owner[cell] >= 0:
            ks.sort(key=lambda k: (-placed[k][0]["mw"], k))
            values[cell] = mw_value(sum(placed[k][0]["mw"] for k in ks))
            labels[cell] = ks
    return {"values": values, "names": [plant_line(p) for p, _ in placed], "labels": labels,
            "sited": [k for k, (p, cell) in enumerate(placed) if (id(p), cell) in sited],
            "partial_states": sorted({o for o in owner if o >= 0 and provinces[o] in CANARIES})}


def by_fuel(placed: list[tuple[dict, int]]) -> dict[str, tuple[int, float]]:
    totals: dict[str, list] = {f: [0, 0.0] for f in sorted(RENEWABLE)}
    for p, _ in placed:
        totals[p["fuel"]][0] += 1
        totals[p["fuel"]][1] += p["mw"]
    return {f: (n, round(mw, 1)) for f, (n, mw) in totals.items()}


# --- lenses ------------------------------------------------------------------------------------------------------

def _lens(lens_id: str, values: list, description, note, **extra) -> dict:
    meta = LENSES[lens_id]
    lens = {"id": lens_id, "group": GROUP, "name": meta["name"], "icon": meta["icon"], "emoji": meta["emoji"],
            "unit": meta["unit"], "format": meta["format"], "scale": "log" if lens_id == "renewables_mw" else "linear",
            "ramp": meta["ramp"], "higher_is": meta["higher_is"], "source": meta["source"],
            "description": description, "note": note, "values": values}
    lens |= {k: meta[k] for k in ("decimals", "whole_from") if k in meta}
    return lens | extra


def wind_lens(gwa: dict, values: list) -> dict:
    return _lens("wind_speed", values, tr(
        "Velocidad media del viento a {h} m del suelo, la altura del buje de un aerogenerador, según el Global Wind "
        "Atlas 4.0 (Universidad Técnica de Dinamarca y Banco Mundial). Es la media de la vista de 1 km que trae el "
        "fichero del atlas en los puntos de tierra de cada hexágono, a 1 km unos de otros; los puntos de mar no "
        "cuentan. En Ceuta y Melilla, casi todo costa y frontera, la vista de 1 km se queda sin valores, así que se "
        "leen a resolución completa (250 m), con el fichero del atlas para Marruecos donde el de España no tiene.",
        "Mean wind speed {h} m above the ground, a wind turbine's hub height, from the Global Wind Atlas 4.0 "
        "(Technical University of Denmark and the World Bank). It is the mean of the atlas file's own 1 km view at "
        "each hex's land points, 1 km apart; sea points do not count. Ceuta and Melilla are nearly all coast and "
        "border, where the 1 km view has almost no values, so they are read at full resolution (250 m), with the "
        "atlas's file for Morocco where Spain's has none.").format(
            h=str(gwa["height_m"])),
        tr("Media modelada a la altura del buje: no descuenta zonas protegidas ni suelo urbano.",
           "A modelled mean at hub height: protected and built-up land are not left out."),
        null_label=tr("Sin valor: el Global Wind Atlas no modela esta tierra",
                      "No value: the Global Wind Atlas does not model this land"))


def solar_lens(pvgis: dict, values: list) -> dict:
    first, last = (str(y) for y in pvgis["period"])
    return _lens("solar_ghi", values, tr(
        "Irradiación global anual sobre un plano horizontal, media de {first}-{last}, según PVGIS 5.3 (Centro Común de "
        "Investigación de la Comisión Europea), calculada con la serie de satélite SARAH-3 en una rejilla de 0,05° "
        "(unos 5 km). Cada hexágono es la media en sus puntos de tierra, a 1 km unos de otros. Las horas de sol de "
        "las estaciones están en la lente de clima del mes.",
        "Yearly global irradiation on a horizontal plane, mean of {first}-{last}, from PVGIS 5.3 (the European "
        "Commission's Joint Research Centre), computed from the SARAH-3 satellite record on a 0.05° grid (about "
        "5 km). Each hex is the mean at its land points, 1 km apart. The stations' sunshine hours are in the month's "
        "climate lens.").format(first=first, last=last),
        tr("Irradiancia de satélite (SARAH-3, {first}-{last}), no horas de sol: las medidas en estaciones están en "
           "«Horas de sol» y la duración del día, en «Sol y reloj».",
           "Satellite irradiance (SARAH-3, {first}-{last}), not sunshine hours: those measured at stations are in "
           "“Sunshine hours” and the length of the day in “Sun and clock”.").format(
            first=first, last=last))


def power_lens(data: dict, totals: dict, pumped_mw: float, canary_mw: float) -> dict:
    """`totals` by fuel of the placed plants; `pumped_mw` the list's pumped storage, which the lens leaves out;
    `canary_mw` the Σ MW the lens has on the Canary Islands."""
    gw = {f: Num(round(mw / 1000, 1)) for f, (_, mw) in totals.items()}
    hydro_gap = REE_SPAIN["hydro_gw"] - round(totals["hydro"][1] / 1000, 1)
    as_hydro = round(pumped_mw / 1000, 1) - REE_SPAIN["storage_gw"]
    figures = dict(min=str(CLUSTER_MIN["wind"]), wind=gw["wind"], solar=gw["solar"], hydro=gw["hydro"],
                   bio=gw["biomass"], ree_wind=Num(REE_SPAIN["wind_gw"]), ree_pv=str(REE_SPAIN["pv_gw"]),
                   ree_hydro=Num(REE_SPAIN["hydro_gw"], 1), gap=Num(round(hydro_gap, 1), 1),
                   pumped=Num(round(pumped_mw / 1000, 1)), storage=Num(REE_SPAIN["storage_gw"]),
                   as_hydro=Num(round(as_hydro, 1)))
    partial = tr("En Canarias la lista está muy incompleta: Red Eléctrica cuenta {mw} MW renovables allí a finales de "
                 "2025 y la lista, {have} MW", "On the Canary Islands the list is far from complete: Red Eléctrica "
                 "counts {mw} MW of renewables there at the end of 2025 and the list {have} MW").format(
        mw=Num(REE_CANARIAS["mw"]), have=Num(round(canary_mw)))
    return _lens("renewables_mw", data["values"], tr(
        "Potencia de las centrales renovables en servicio en cada hexágono: eólica, solar (fotovoltaica y "
        "termosolar), hidráulica sin bombeo y biomasa sólida, según powerplantmatching (OpenStreetMap en Canarias). "
        "Cuenta todas las centrales de la lista, mientras que los iconos eólicos y solares del mapa solo salen desde "
        "{min} MW por hexágono; en gris, los hexágonos sin ninguna. En total, {wind} GW eólicos, {solar} GW solares, "
        "{hydro} GW hidráulicos y {bio} GW de biomasa. Red Eléctrica cuenta a finales de 2025 {ree_wind} GW eólicos "
        "(el 22,1 % de 150,8 GW), casi {ree_pv} GW fotovoltaicos contando el autoconsumo, que esta lista no tiene, y "
        "{ree_hydro} GW hidráulicos (el 11,3 %), {gap} GW más que la lista: esta da {pumped} GW como bombeo, que aquí no "
        "cuentan, y Red Eléctrica pone aparte solo {storage} GW de almacenamiento (bombeo y baterías), así que unos "
        "{as_hydro} GW que la lista llama bombeo son hidráulicos para Red Eléctrica. Pasa el puntero (o toca una vez) "
        "para ver las centrales del hexágono.",
        "Capacity of the renewable plants in service in each hex: wind, solar (photovoltaic and solar thermal), hydro "
        "without pumped storage and solid biomass, from powerplantmatching (OpenStreetMap on the Canary Islands). It "
        "counts every plant on the list, while the map's wind and solar icons only appear from {min} MW per hex; hexes "
        "without any are grey. In all, {wind} GW of wind, {solar} GW of solar, {hydro} GW of hydro and {bio} GW of "
        "biomass. Red Eléctrica counts at the end of 2025 {ree_wind} GW of wind (22.1 % of 150.8 GW), almost "
        "{ree_pv} GW of photovoltaics counting self-consumption, which this list leaves out, and {ree_hydro} GW of "
        "hydro (11.3 %), {gap} GW more than the list: the list files {pumped} GW as pumped storage, left out here, and "
        "Red Eléctrica sets apart only {storage} GW of storage (pumped and batteries), so about {as_hydro} GW the "
        "list calls pumped storage are hydro for Red Eléctrica. Point at a hex (or tap it once) to see its "
        "plants.").format(**figures),
        tr("Sin autoconsumo ni las centrales que la lista no tiene. {partial}.",
           "No self-consumption, and no plant the list does not have. {partial}.").format(partial=partial),
        places_from=PLACES, sited=data["sited"], partial_states=data["partial_states"],
        touch_details=True,
        null_label=tr("Ninguna central renovable en la lista", "No renewable plant on the list"),
        partial_label=partial)


def lenses(world: dict, points: dict[int, list[tuple[float, float, int]]]) -> tuple[list[dict], dict[str, dict]]:
    """The three energy lenses and the capacity lens's places_from file ({PLACES: …}). `points` are
    spain_lattice.land_points of the world's land hexes."""
    owner, provinces = world["owner"], world["states"]
    gwa, pvgis = load_interim("global_wind_atlas"), load_interim("pvgis_irradiacion")
    wind = lattice_mean(points, gwa["windows"], len(owner), 1)
    sun = lattice_mean(points, pvgis["windows"], len(owner), 0)
    plants, place = load_interim("power_plants_es")["plants"], Placer(world)
    placed, off = place_plants(renewable_plants(plants), place)
    if off:
        raise RuntimeError(f"{len(off)} renewable plants fall off the map: "
                           + ", ".join(p["name"] for p in off[:5]))
    totals = by_fuel(placed)
    pumped = sum(p["mw"] for p in plants if p["fuel"] == "pumped_storage")
    canary = sum(p["mw"] for p, cell in placed if provinces[owner[cell]] in CANARIES)
    print("    energy: " + ", ".join(f"{f} {n} plants {mw:.0f} MW" for f, (n, mw) in totals.items())
          + f"; wind null on {sum(v is None for v, o in zip(wind, owner) if o >= 0)} land hexes")
    data = installed(placed, owner, provinces, sited_plants(plants, place))
    # Spain's wind and irradiation: the mean of its land hexes, equal in area (spain_national, E204)
    wind_l = wind_lens(gwa, wind) | national(hexes_mean(wind, owner), "hexes", 1)
    sun_l = solar_lens(pvgis, sun) | national(hexes_mean(sun, owner), "hexes", 0)
    power = power_lens(data, totals, pumped, canary)
    return [wind_l, sun_l, power], {PLACES: places_file(data["names"], data["labels"])}


# --- check -------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the three energy lenses with their group, format and note; wind and irradiation within their
    plausible ranges and on (nearly) every land hex; the installed lens adding up to the placed renewable plants, none
    off the map, null exactly on the land hexes without a plant, the Canary provinces as its partial_states, and no
    plant named after a Canary place outside them. NOTEs: the windiest and sunniest hexes, the totals by technology,
    the Canary hexes with and without a value, the likely duplicates left and the points that hold several plants."""
    if active().id != "es":
        return []
    web_dir = Path(web_dir)
    by_id = lens_files.lenses_by_id(web_dir)
    bad = []
    for lens_id, meta in LENSES.items():
        lens = by_id.get(lens_id)
        if lens is None:
            bad.append(f"lens {lens_id} missing")
        elif lens.get("group") != GROUP or lens.get("format") != meta["format"] or not lens.get("note"):
            bad.append(f"lens {lens_id}: group {lens.get('group')!r}, format {lens.get('format')!r}, "
                       f"note {'present' if lens.get('note') else 'missing'}")
    if bad:
        return [("FAIL", f"energy lenses: {m}") for m in bad]
    world = load_interim("_world")
    owner, provinces = world["owner"], world["states"]
    land = [i for i, o in enumerate(owner) if o >= 0]
    wind, sun, power = (by_id[k]["values"] for k in LENSES)
    wv = [wind[i] for i in land if wind[i] is not None]
    sv = [sun[i] for i in land if sun[i] is not None]
    if any(not WIND_RANGE[0] <= v <= WIND_RANGE[1] for v in wv):
        bad.append(f"wind outside {WIND_RANGE[0]}-{WIND_RANGE[1]} m/s: {min(wv)}..{max(wv)}")
    if any(not GHI_RANGE[0] <= v <= GHI_RANGE[1] for v in sv):
        bad.append(f"irradiation outside {GHI_RANGE[0]}-{GHI_RANGE[1]} kWh/m²: {min(sv)}..{max(sv)}")
    null_wind = [i for i in land if wind[i] is None]
    if len(null_wind) > MAX_NULL_WIND:
        bad.append(f"{len(null_wind)} land hexes without wind (at most {MAX_NULL_WIND})")
    if any(sun[i] is None for i in land):
        bad.append(f"{sum(sun[i] is None for i in land)} land hexes without irradiation")
    placed, off = place_plants(renewable_plants(load_interim("power_plants_es")["plants"]), Placer(world))
    if off:
        bad.append(f"{len(off)} renewable plants off the map")
    plants_mw = sum(p["mw"] for p, _ in placed)
    per_cell: dict[int, float] = defaultdict(float)
    for p, cell in placed:
        per_cell[cell] += p["mw"]
    if wrong := [i for i in land if power[i] != (mw_value(per_cell[i]) if i in per_cell else None)]:
        bad.append(f"{len(wrong)} land hexes whose MW is not the sum of their placed plants (null without one), "
                   f"first {wrong[0]}: {power[wrong[0]]} for {per_cell.get(wrong[0])}")
    canary_states = sorted({o for o in owner if o >= 0 and provinces[o] in CANARIES})
    if by_id["renewables_mw"].get("partial_states") != canary_states:
        bad.append(f"partial_states {by_id['renewables_mw'].get('partial_states')} ≠ the Canary provinces {canary_states}")
    misplaced = [p["name"] for p, cell in placed
                 if any(n in p["name"] for n in CANARY_NAMES) and provinces[owner[cell]] not in CANARIES]
    if misplaced:
        bad.append(f"named after a Canary place but placed outside the islands: {', '.join(misplaced)}")
    if bad:
        return [("FAIL", f"energy lenses: {m}") for m in bad]
    out = [("PASS", f"energy lenses: wind {min(wv)}-{max(wv)} m/s on {len(wv)} land hexes, irradiation "
                    f"{min(sv)}-{max(sv)} kWh/m², {plants_mw:.0f} MW of renewables on {sum(bool(v) for v in power)} "
                    f"hexes")]
    names = _hex_names(world)
    for label, values in (("windiest", wind), ("sunniest", sun)):
        top = sorted((i for i in land if values[i] is not None), key=lambda i: -values[i])[:TOP]
        out.append(("NOTE", f"energy lenses: {label} hexes " + ", ".join(f"{names(i)} {values[i]}" for i in top)))
    out.append(("NOTE", "energy lenses: by technology " + ", ".join(
        f"{f} {n} plants {mw:.0f} MW" for f, (n, mw) in by_fuel(placed).items())))
    canary = [i for i in land if provinces[owner[i]] in CANARIES]
    out.append(("NOTE", f"energy lenses: Canary hexes with installed capacity {sum(power[i] is not None for i in canary)}"
                        f", without {sum(power[i] is None for i in canary)} (REE: {REE_CANARIAS['mw']} MW at the end of 2025)"))
    out += review_notes([p for p, _ in placed])
    out += pinned_files()
    return out


def km_apart(a: dict, b: dict) -> float:
    lat = math.radians((a["lat"] + b["lat"]) / 2)
    return math.hypot((a["lon"] - b["lon"]) * 111.32 * math.cos(lat), (a["lat"] - b["lat"]) * 110.57)


def near_duplicates(plants: list[dict]) -> list[tuple[dict, dict]]:
    """Pairs of the same fuel within NEAR_MW of each other and NEAR_KM apart: the shape of the Trillo row listed twice
    (power.PPM_FIXES). Most are real neighbours (50 MW solar thermal blocks, numbered GEM solar series)."""
    by_fuel_ = defaultdict(list)
    for p in plants:
        by_fuel_[p["fuel"]].append(p)
    pairs = []
    for ps in by_fuel_.values():
        ps = sorted(ps, key=lambda p: p["mw"])
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                if b["mw"] - a["mw"] > NEAR_MW:
                    break
                if km_apart(a, b) < NEAR_KM:
                    pairs.append((a, b))
    return sorted(pairs, key=lambda ab: -ab[0]["mw"])


def stacks(plants: list[dict]) -> list[list[dict]]:
    """Groups of STACK or more plants with different names on one point: a geocoder's centroid (a town, a city), so
    their MW all go to one hex."""
    at = defaultdict(list)
    for p in plants:
        at[(round(p["lon"], 4), round(p["lat"], 4))].append(p)
    return sorted((ps for ps in at.values() if len({p["name"] for p in ps}) >= STACK),
                  key=lambda ps: -sum(p["mw"] for p in ps))


def review_notes(plants: list[dict]) -> list[tuple[str, str]]:
    """NOTEs to review by hand: likely duplicates and stacked plants (power.PPM_FIXES takes the ones that are wrong)."""
    pairs, piles = near_duplicates(plants), stacks(plants)
    return [("NOTE", f"energy lenses: {len(pairs)} pairs of the same fuel and MW under {NEAR_KM:g} km apart "
                     f"({sum(a['mw'] for a, _ in pairs):.0f} MW), largest "
                     + "; ".join(f"{a['name']} / {b['name']} {a['mw']:g} MW {km_apart(a, b):.1f} km"
                                 for a, b in pairs[:TOP])),
            ("NOTE", f"energy lenses: {len(piles)} points with {STACK} or more plants: " + "; ".join(
                f"({ps[0]['lon']}, {ps[0]['lat']}) {', '.join(p['name'] for p in ps)} "
                f"{sum(p['mw'] for p in ps):.0f} MW" for ps in piles))]


def pinned_files() -> list[tuple[str, str]]:
    """A NOTE when a downloaded wind atlas file is not the one global_wind_atlas.SHA256 pins (the atlas replaced it
    upstream: the values may have moved)."""
    from ..core.fetch import read_manifest
    from ..sources.es.global_wind_atlas import FILES, SHA256
    manifest = read_manifest("global_wind_atlas")
    return [("NOTE", f"energy lenses: {file} has sha256 {manifest[file]['sha256'][:12]}…, not the pinned "
                     f"{SHA256[iso][:12]}…: the atlas changed the file upstream")
            for iso, file in FILES.items() if file in manifest and manifest[file].get("sha256") != SHA256[iso]]


def _hex_names(world: dict):
    """cell → the name of the municipality that holds most of it (SIANE), for the NOTEs."""
    munis = {m["geoid"]: m["name"] for m in load_interim("siane")["municipalities"]}
    county, geoids = world["county"], world["counties"]
    return lambda i: munis.get(geoids[county[i]], "?") if county[i] >= 0 else "?"
