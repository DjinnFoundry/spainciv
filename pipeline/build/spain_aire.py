"""aire.json: air pollution at MITECO's measuring stations (NO2, PM2.5, ozone days) for the air lenses (web/js/ext/aire).

* **Stations** (sources/es/calidad_aire.py): every station with a 2025 value for NO2, PM2.5 or ozone, projected with
  the map's projection (the Canaries into their inset; a point the inset box hides is left out) and placed with the
  climate stations' rule (spain_clima.station_cell): the hex holding it when that hex is of its province, else the
  nearest land hex, a hex of its province first. `x, y` is the station's own position in map km, so the markers keep
  the spread of the stations inside a city.
* **Values**: the 2025 figure of each pollutant as the source selected it, the 2019 value (NO2, PM2.5) when the station
  had at least 75 % of data that year, and the ozone figures (days above 120 µg/m³ in 2025, the legal 3-year value).
  The browser builds the lens values (the highest station of each hex, never spread to other hexes; DECISIONS E181)
  and every count of the panel from this file.
* **Reference values**: the WHO 2021 guidelines and the EU limits (2008/50/EC as today, 2024/2881 from 2030), constants
  here with their citation in `rules`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.calidad_aire import BASELINE_CAPTURE, MIN_STATIONS
from .spain_clima import STATION_KM, station_cell
from .texts_es import vintage

REQUIRES = ["_world", "miteco_calidad_aire"]
FILE = "aire.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SOURCE = "miteco_calidad_aire"
POLLUTANTS = ("no2", "pm25", "o3")
NEAREST_KM = 40  # the hex tooltip names the nearest station this close, a map convention (E182)
WHO = {"no2": 10, "pm25": 5}  # µg/m³, annual: WHO global air quality guidelines 2021
EU = {"no2": 40, "pm25": 25, "o3_days": 25}  # Directive 2008/50/EC, RD 102/2011
EU2030 = {"no2": 20, "pm25": 10}  # Directive (EU) 2024/2881, from 2030
RANGES = {"no2": (0, 200), "pm25": (0, 100), "o3": (0, 366)}  # check(): a value outside is an error

RULES = {
    "hex": tr("Cada hexágono con estación toma el valor más alto de las suyas, como el MITECO clasifica cada zona por "
              "su peor estación. Los demás hexágonos quedan sin color: no se interpola entre estaciones, y sin estación "
              "no hay medida.",
              "A hex with stations takes the highest of their values, as MITECO classes each zone by its worst station. "
              "The other hexes stay uncoloured: nothing is interpolated between stations, and without a station there "
              "is no measurement."),
    "nearest": tr("En un hexágono sin estación, la pista da la más cercana a menos de {km} km: es otro lugar, y su "
                  "valor no vale para este. Canarias y la península no se miran entre sí.",
                  "On a hex without a station, the tooltip names the nearest one within {km} km: it is another place, "
                  "and its value does not hold here. The Canaries and the mainland are never compared.").format(
                      km=NEAREST_KM),
    "who": tr("Guías de la OMS de calidad del aire de 2021 (ISBN 978-92-4-003422-8): media anual de NO₂ {no2} µg/m³ y "
              "de PM2,5 {pm25} µg/m³.",
              "WHO global air quality guidelines 2021 (ISBN 978-92-4-003422-8): annual mean NO₂ {no2} µg/m³ and PM2.5 "
              "{pm25} µg/m³.").format(**WHO),
    "eu": tr("Límites de la UE (Directiva 2008/50/CE, RD 102/2011): media anual de NO₂ {no2} µg/m³ y de PM2,5 {pm25} "
             "µg/m³. Desde 2030 (Directiva (UE) 2024/2881): {no2_30} y {pm25_30} µg/m³.",
             "EU limits (Directive 2008/50/EC, RD 102/2011): annual mean NO₂ {no2} µg/m³ and PM2.5 {pm25} µg/m³. From "
             "2030 (Directive (EU) 2024/2881): {no2_30} and {pm25_30} µg/m³.").format(
                 no2=EU["no2"], pm25=EU["pm25"], no2_30=EU2030["no2"], pm25_30=EU2030["pm25"]),
    "o3": tr("Ozono: días del año con la máxima diaria de las medias móviles de 8 horas por encima de 120 µg/m³ (el "
             "objetivo a largo plazo de la UE es ninguno). El valor objetivo legal es de {days} días al año como media "
             "de tres años; la pista da esa media y los años que usa. La guía de la OMS (100 µg/m³ en 8 horas) cuenta "
             "otra cosa y no se compara aquí.",
             "Ozone: days of the year whose maximum daily 8-hour mean was above 120 µg/m³ (the EU's long-term "
             "objective is none). The legal target is {days} days a year averaged over three years; the tooltip gives "
             "that average and the years it uses. The WHO guideline (100 µg/m³ over 8 hours) counts something else and "
             "is not compared here.").format(days=EU["o3_days"]),
    "method": tr("Medición fija, indicativa (menos días al año) o, solo en PM2,5, por muestreo aleatorio de algunos días; "
                 "no se usan modelos ni campañas cortas. Un hexágono con estación de tráfico puede tener al lado una de "
                 "fondo más limpia: los marcadores y el filtro por tipo las separan.",
                 "Fixed, indicative (fewer days a year) or, for PM2.5 only, random sampling on some days; models and "
                 "short campaigns are not used. A hex with a traffic station can have a cleaner background one next "
                 "to it: the markers and the type filter tell them apart."),
}


def lens_notes(year: int) -> dict:
    """The legend note of each lens: what it shows and that a hex without a station is not clean. How many stations
    are on the map depends on the panel's type filter, so the panel's summary counts them, not the note."""
    blank = tr(" Un hexágono sin estación no está limpio: allí no se mide.",
               " A hex without a station is not clean air: nothing is measured there.")
    what = {
        "no2": tr("Media anual de {year} en las estaciones del MITECO.", "{year} annual mean at MITECO's stations."),
        "pm25": tr("Media anual de {year} en las estaciones del MITECO, sin descontar el polvo sahariano.",
                   "{year} annual mean at MITECO's stations, Saharan dust not discounted."),
        "o3": tr("Días de {year} sobre 120 µg/m³ (máxima de 8 horas) en las estaciones del MITECO.",
                 "Days of {year} above 120 µg/m³ (8-hour maximum) at MITECO's stations."),
    }
    return {f"aire_{k}": {"note": what[k].format(year=str(year)) + blank} for k in POLLUTANTS}


def place(stations: dict[str, dict], proj, grid: HexGrid, owner: list[int], provinces: list[str]) -> tuple[dict, list]:
    """{EOI: (x, y, cell)} for each station the map can show, and the EOI codes it cannot (under the inset box)."""
    out, hidden = {}, []
    for eoi, s in stations.items():
        if proj.occluded(s["lon"], s["lat"]):
            hidden.append(eoi)
            continue
        x, y = proj(s["lon"], s["lat"])
        out[eoi] = (x, y, station_cell(grid, owner, x, y, provinces.index(s["province"])))
    return out, hidden


def station_doc(eoi: str, s: dict, where: tuple, values: dict, base: dict) -> dict:
    x, y, cell = where
    entry = {"eoi": eoi, "name": s["name"], "municipality": s["municipality"], "province": s["province"],
             "kind": s["kind"], "area": s["area"], "rural": s["rural"], "x": round(x, 2), "y": round(y, 2), "cell": cell}
    for k in ("no2", "pm25"):
        v = values[k].get(eoi)
        entry[k] = None if v is None else {"v": v["v"], "capture": v["capture"], "method": v["method"],
                                           "v2019": base[k].get(eoi)}
    o = values["o3"].get(eoi)
    entry["o3"] = None if o is None else {key: o[key] for key in ("days", "legal", "legal_years", "capture", "method")}
    return entry


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    placed, hidden = place(src["stations"], proj, grid, world["owner"], world["states"])
    if hidden:
        print(f"    left out, hidden under the Canary inset box: {', '.join(hidden)}")
    stations = [station_doc(eoi, src["stations"][eoi], placed[eoi], src["values"], src["baseline_values"])
                for eoi in sorted(placed)]
    counts = {k: sum(s[k] is not None for s in stations) for k in POLLUTANTS}
    print(f"    {len(stations)} stations in {len({s['cell'] for s in stations})} hexes: NO2 {counts['no2']} "
          f"({len({s['cell'] for s in stations if s['no2']})} hexes), PM2.5 {counts['pm25']}, O3 {counts['o3']}")
    write_web(FILE, {
        "version": VERSION, "year": src["year"], "baseline": src["baseline"], "vintage": vintage(payload["vintage"]),
        "sources": [SOURCE], "rules": RULES, "lenses": lens_notes(src["year"]), "nearest_km": NEAREST_KM,
        "baseline_capture": BASELINE_CAPTURE, "stations": stations,
        "reference": {"who": WHO, "eu": EU, "eu2030": EU2030}})


def check(web_dir) -> list[tuple[str, str]]:
    """Every station on Spanish land, of its province and within STATION_KM of its hex's centre; values in range;
    as many stations as the source's minimums; a province without an NO2 station is a warning."""
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in (None, "es") and not path.exists():
        return []  # not Spain's map
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the air lenses are off)")]
    if "grid" not in world:
        return [("FAIL", f"{FILE}: world.json is missing or has no grid, so the stations cannot be checked")]
    doc = json.loads(path.read_text())
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    fips = [s["fips"] for s in world["states"]]
    st = doc["stations"]
    bad = []
    stray = [s["eoi"] for s in st
             if not 0 <= s["cell"] < len(owner) or owner[s["cell"]] < 0 or fips[owner[s["cell"]]] != s["province"]
             or math.dist((s["x"], s["y"]), grid.center(*grid.col_row(s["cell"]))) > STATION_KM]
    if stray:
        bad.append(f"{len(stray)} stations off Spanish land, outside their province or over {STATION_KM:g} km from "
                   f"their hex ({', '.join(stray[:8])})")
    out_of = []
    for s in st:
        for k, (lo, hi) in RANGES.items():
            if (e := s.get(k)) is None:
                continue
            vals = [e["days"], e["legal"]] if k == "o3" else [e["v"], e["v2019"]]
            if any(v is not None and not lo <= v <= hi for v in vals):
                out_of.append(f"{s['eoi']} {k}")
    if out_of:
        bad.append(f"values out of range: {', '.join(out_of[:8])}")
    counts = {k: sum(s[k] is not None for s in st) for k in POLLUTANTS}
    if few := {k: n for k, n in counts.items() if n < MIN_STATIONS[k]}:
        bad.append(f"too few stations {few} (at least {MIN_STATIONS})")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad))]
    lines = []
    if missing := sorted(set(fips) - {s["province"] for s in st if s["no2"]}):
        lines.append(("WARN", f"{FILE}: provinces without an NO2 station: {', '.join(missing)}"))
    return lines + [("PASS", f"{FILE}: {len(st)} stations on their province's hexes (NO2 {counts['no2']}, PM2.5 "
                             f"{counts['pm25']}, O3 {counts['o3']}), {len({s['cell'] for s in st})} station hexes")]
