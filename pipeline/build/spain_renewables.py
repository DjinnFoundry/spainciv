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
  A Canary hex without an OpenStreetMap renewable plant is null, not 0: neither source lists the islands'
  renewables with their capacity (REE counts 1,173 MW at the end of 2025, OpenStreetMap about 64).

The builder is spain.py, which calls `lenses()` with the lattice points it shares with spain_fauna.py; SOURCES go into
its REQUIRES. Rules: DECISIONS.md E151, F60-F62.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.lang import Num, tr
from ..core.store import load_interim
from ..countries import active
from .resources import Placer
from .spain_resources import CLUSTER_MIN, OFFSHORE_RINGS, plant_name

SOURCES = ["global_wind_atlas", "pvgis_irradiacion", "power_plants_es"]
GROUP = "energy"
RENEWABLE = {"wind", "solar", "hydro", "biomass"}
FUEL_LABEL = {"wind": tr("eólica", "wind"), "solar": tr("solar", "solar"), "hydro": tr("hidráulica", "hydro"),
              "biomass": tr("biomasa", "biomass")}
CANARIES = {"35", "38"}
# REE's press notes on the 2025 electricity system: the Canary Islands' renewables (1,173 MW), and Spain's wind,
# 22.1 % of 150.8 GW installed counting self-consumption, i.e. 33.3 GW, and photovoltaics, "casi 50 GW" with it.
REE_CANARIAS = {"mw": 1173, "url": "https://www.ree.es/sites/default/files/07_SALA_PRENSA/Documentos/2026/np-canarias.pdf"}
REE_SPAIN = {"wind_gw": round(0.221 * 150.8, 1), "pv_gw": 50,
             "url": "https://www.ree.es/sites/default/files/2026-03/1103_NP_ISE_2025.pdf"}
WIND_RANGE, GHI_RANGE = (1.5, 15.0), (1000, 2400)
MAX_NULL_WIND = 10
MW_TOLERANCE = 1.0
TOP = 5

WIND_RAMP = ["#0b1a1f", "#123a44", "#1d5f6b", "#2f8791", "#5db3b4", "#a6e0d6"]
SUN_RAMP = ["#1f1405", "#4a2e08", "#7a4b0c", "#ad6d12", "#dc9a2a", "#ffd36b"]
POWER_RAMP = ["#0c1a10", "#173a20", "#235d30", "#378446", "#5fae63", "#a9dc96"]

LENSES = {
    "wind_speed": {"name": tr("Viento", "Wind"), "emoji": "🌬️", "icon": "r-wind", "source": "global_wind_atlas",
                   "format": "float", "decimals": 1, "unit": tr("m/s de media a 100 m", "m/s mean at 100 m"),
                   "higher_is": "good", "ramp": WIND_RAMP},
    "solar_ghi": {"name": tr("Irradiación solar", "Solar irradiation"), "emoji": "🔆", "icon": "r-solar",
                  "source": "pvgis_irradiacion", "format": "int",
                  "unit": tr("kWh/m² al año en horizontal", "kWh/m² a year on a horizontal plane"), "higher_is": "good",
                  "ramp": SUN_RAMP},
    "renewables_mw": {"name": tr("Potencia renovable", "Renewable capacity"), "emoji": "🔌", "icon": "l-renewables",
                      "source": "power_plants_es", "format": "float", "decimals": 1,
                      "unit": tr("MW renovables instalados", "MW of renewables installed"), "higher_is": "neutral",
                      "ramp": POWER_RAMP},
}


# --- rasters -----------------------------------------------------------------------------------------------------

def sampler(windows: list[dict]):
    """lon, lat → the value of the first window's pixel that holds the point and has one, else None."""
    def at(lon: float, lat: float):
        for w in windows:
            col = math.floor((lon - w["lon0"]) / w["dlon"])
            row = math.floor((w["lat0"] - lat) / w["dlat"])
            if 0 <= col < w["width"] and 0 <= row < w["height"]:
                v = w["values"][row * w["width"] + col]
                if v is not None:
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


def plant_line(p: dict):
    return tr("{name} ({fuel}, {mw} MW)", "{name} ({fuel}, {mw} MW)").format(
        name=plant_name(p["name"]), fuel=FUEL_LABEL[p["fuel"]], mw=Num(round(p["mw"], 1)))


def installed(placed: list[tuple[dict, int]], owner: list[int], provinces: list[str]) -> dict:
    """{values, names, labels} of the installed lens: Σ MW per land hex (0 where there is none), null on a Canary hex
    with no plant; names are the plants, labels each hex's plants by MW, largest first."""
    by_cell: dict[int, list[int]] = defaultdict(list)
    for k, (_, cell) in enumerate(placed):
        by_cell[cell].append(k)
    values: list = [None] * len(owner)
    labels: list = [None] * len(owner)
    for cell, o in enumerate(owner):
        if o < 0:
            continue
        ks = sorted(by_cell.get(cell, []), key=lambda k: (-placed[k][0]["mw"], k))
        if ks:
            values[cell] = round(sum(placed[k][0]["mw"] for k in ks), 1)
            labels[cell] = ks
        elif provinces[o] not in CANARIES:
            values[cell] = 0
    return {"values": values, "names": [plant_line(p) for p, _ in placed], "labels": labels}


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
    if "decimals" in meta:
        lens["decimals"] = meta["decimals"]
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
        tr("Irradiancia de satélite (SARAH-3, {first}-{last}), no horas de sol medidas en estaciones.",
           "Satellite irradiance (SARAH-3, {first}-{last}), not sunshine hours measured at stations.").format(
            first=first, last=last))


def power_lens(data: dict, totals: dict) -> dict:
    gw = {f: Num(round(mw / 1000, 1)) for f, (_, mw) in totals.items()}
    return _lens("renewables_mw", data["values"], tr(
        "Potencia de las centrales renovables en servicio en cada hexágono: eólica, solar (fotovoltaica y "
        "termosolar), hidráulica sin bombeo y biomasa sólida, según powerplantmatching (OpenStreetMap en Canarias). "
        "Cuenta todas las centrales de la lista, mientras que los iconos eólicos y solares del mapa solo salen desde "
        "{min} MW por hexágono. En total, {wind} GW eólicos, {solar} GW solares, {hydro} GW hidráulicos y {bio} GW de "
        "biomasa. Red Eléctrica cuenta a finales de 2025 {ree_wind} GW eólicos (el 22,1 % de 150,8 GW) y casi "
        "{ree_pv} GW fotovoltaicos contando el autoconsumo, que esta lista no tiene. Pasa el puntero (o toca una vez) "
        "para ver las centrales del hexágono.",
        "Capacity of the renewable plants in service in each hex: wind, solar (photovoltaic and solar thermal), hydro "
        "without pumped storage and solid biomass, from powerplantmatching (OpenStreetMap on the Canary Islands). It "
        "counts every plant on the list, while the map's wind and solar icons only appear from {min} MW per hex. In "
        "all, {wind} GW of wind, {solar} GW of solar, {hydro} GW of hydro and {bio} GW of biomass. Red Eléctrica counts "
        "{ree_wind} GW of wind at the end of 2025 (22.1 % of 150.8 GW) and almost {ree_pv} GW of photovoltaics "
        "counting self-consumption, which this list leaves out. Point at a hex (or tap it once) to see its "
        "plants.").format(min=str(CLUSTER_MIN["wind"]), wind=gw["wind"], solar=gw["solar"], hydro=gw["hydro"],
                          bio=gw["biomass"], ree_wind=Num(REE_SPAIN["wind_gw"]), ree_pv=str(REE_SPAIN["pv_gw"])),
        tr("Sin autoconsumo. En Canarias solo las centrales de OpenStreetMap con potencia.",
           "No self-consumption. On the Canary Islands, only OpenStreetMap's plants with a stated capacity."),
        names=data["names"], labels=data["labels"], touch_details=True,
        null_label=tr("Sin dato: ni powerplantmatching ni OpenStreetMap dan las renovables de Canarias con su potencia "
                      "(Red Eléctrica cuenta {mw} MW renovables en Canarias a finales de 2025)",
                      "No data: neither powerplantmatching nor OpenStreetMap lists the Canary Islands' renewables with "
                      "their capacity (Red Eléctrica counts {mw} MW of renewables there at the end of 2025)").format(
            mw=Num(REE_CANARIAS["mw"])))


def lenses(world: dict, points: dict[int, list[tuple[float, float, int]]]) -> list[dict]:
    """The three energy lenses. `points` are spain_lattice.land_points of the world's land hexes."""
    owner, provinces = world["owner"], world["states"]
    gwa, pvgis = load_interim("global_wind_atlas"), load_interim("pvgis_irradiacion")
    wind = lattice_mean(points, gwa["windows"], len(owner), 2)
    sun = lattice_mean(points, pvgis["windows"], len(owner), 0)
    placed, off = place_plants(renewable_plants(load_interim("power_plants_es")["plants"]), Placer(world))
    if off:
        raise RuntimeError(f"{len(off)} renewable plants fall off the map: "
                           + ", ".join(p["name"] for p in off[:5]))
    totals = by_fuel(placed)
    print("    energy: " + ", ".join(f"{f} {n} plants {mw:.0f} MW" for f, (n, mw) in totals.items())
          + f"; wind null on {sum(v is None for v, o in zip(wind, owner) if o >= 0)} land hexes")
    return [wind_lens(gwa, wind), solar_lens(pvgis, sun), power_lens(installed(placed, owner, provinces), totals)]


# --- check -------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the three energy lenses with their group, format and note; wind and irradiation within their
    plausible ranges and on (nearly) every land hex; the installed lens adding up to the placed renewable plants, none
    off the map, and null only on the Canary Islands. NOTEs: the windiest and sunniest hexes, the totals by
    technology and the Canary hexes with and without a value."""
    if active().id != "es":
        return []
    web_dir = Path(web_dir)
    by_id = {l["id"]: l for l in json.loads((web_dir / "lenses.json").read_text())["lenses"]}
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
    lens_mw, plants_mw = sum(v for v in power if v), sum(p["mw"] for p, _ in placed)
    if abs(lens_mw - plants_mw) > MW_TOLERANCE:
        bad.append(f"Σ renewables_mw {lens_mw:.1f} MW ≠ Σ placed plants {plants_mw:.1f} MW")
    outside = [i for i in land if power[i] is None and provinces[owner[i]] not in CANARIES]
    if outside:
        bad.append(f"{len(outside)} hexes without installed capacity outside the Canary Islands")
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
    out += pinned_files()
    return out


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
