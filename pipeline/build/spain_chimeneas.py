"""chimeneas.json: what each industrial complex declared to have released to air in 2024 to PRTR-España, for the chimney
lenses (web/js/ext/chimeneas; DECISIONS A98, E287-E293).

* **Complexes** (sources/es/prtr.py): every complex with a release to air of CO2, NOx, SOx, PM10, NH3 or CH4,
  projected with the map's projection (the Canaries into their inset; a point the inset box hides is left out) and
  placed with the climate stations' rule (spain_clima.station_cell): the hex holding it when that hex is of its
  province, else the nearest land hex, a hex of its province first. `x, y` is the complex's own position in map km.
* **Amounts**: tonnes, 4 significant figures, with the source's method letter (M measured, C calculated, E estimated).
  The browser sums them per hex (masses add up; nothing is interpolated, no pollutant is added to another) and builds
  every figure of the panel from this file.
* **Names**: the complex's registered name, except in sector 7 (intensive livestock and aquaculture), where it is
  often a private person's and is left out (null). The parent company is never shipped.
* **Domains**: the log scale of each lens, whole decades chosen from the 2024 distribution of the hex sums: a map
  convention (E287), checked here for how many hexes fall outside it.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.prtr import METHODS, MIN_COMPLEXES
from .spain_clima import STATION_KM, station_cell
from .texts_es import vintage

REQUIRES = ["_world", "miteco_prtr"]
FILE = "chimeneas.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SOURCE = "miteco_prtr"
POLLUTANTS = ("co2", "nox", "sox", "pm10", "nh3", "ch4")
SHORT = {"co2": "CO₂", "nox": "NOx", "sox": "SOx", "pm10": "PM10", "nh3": "NH₃", "ch4": "CH₄"}
# t/year per hex, log scale: whole decades from the 2024 hex sums (E287). A value outside takes the end colour.
DOMAINS = {"co2": [1, 1e6], "nox": [1e-3, 1e3], "sox": [1e-3, 1e4], "pm10": [1e-4, 100], "nh3": [0.1, 1e3], "ch4": [1e-3, 1e4]}
PRIVATE_SECTORS = frozenset({"7"})  # names left out (E291)
MAX_OFF = 40  # build() fails when more published points than this are off their province
CLAMP_WARN = 0.05  # check(): a lens with more of its hexes outside the domain than this is a warning
# E-PRTR sectors: Spanish from PRTR-España's activities page, English from Regulation (EC) 166/2006, Annex I.
SECTORS = {
    "1": tr("Energía", "Energy sector"),
    "2": tr("Producción y transformación de metales", "Production and processing of metals"),
    "3": tr("Industrias minerales", "Mineral industry"),
    "4": tr("Industria química", "Chemical industry"),
    "5": tr("Gestión de residuos y aguas residuales", "Waste and waste water management"),
    "6": tr("Fabricación y transformación de papel y madera", "Paper and wood production and processing"),
    "7": tr("Ganadería y acuicultura intensiva", "Intensive livestock production and aquaculture"),
    "8": tr("Productos de origen animal y vegetal de la industria alimentaria y de las bebidas",
            "Animal and vegetable products from the food and beverage sector"),
    "9": tr("Otras actividades", "Other activities"),
}
NAMES = {
    "co2": tr("Dióxido de carbono", "Carbon dioxide"),
    "nox": tr("Óxidos de nitrógeno (como NO₂)", "Nitrogen oxides (as NO₂)"),
    "sox": tr("Óxidos de azufre (como SO₂)", "Sulphur oxides (as SO₂)"),
    "pm10": tr("Partículas PM10", "Particulate matter PM10"),
    "nh3": tr("Amoniaco", "Ammonia"),
    "ch4": tr("Metano", "Methane"),
}

WHAT = tr("Toneladas que cada complejo industrial declaró haber emitido al aire en {year} al Registro PRTR-España.",
          "Tonnes each industrial complex declared to have released to air in {year} to Spain's PRTR register.")
RULES = {
    "scope": tr("Solo declaran los complejos de las actividades del anexo I del RD 508/2007 que superan su umbral de "
                "capacidad: faltan el tráfico, las calefacciones, casi todo el campo y la industria pequeña. Un "
                "hexágono sin chimenea declarada no está libre de emisiones.",
                "Only complexes in the activities of Annex I of RD 508/2007 above their capacity threshold report: "
                "traffic, home heating, most farming and small industry are missing. A hex with no declared chimney "
                "is not emission-free."),
    "air": tr("Esto es lo que sale, no lo que se respira: eso lo miden las estaciones de las lentes de calidad del aire.",
              "This is what comes out, not what people breathe: the air-quality lenses' stations measure that."),
    "since2017": tr("Desde 2017 se publican todas las cantidades declaradas mayores que cero, también las que no llegan "
                    "al umbral de notificación de la sustancia.",
                    "Since 2017 every declared amount above zero is published, also those below the substance's "
                    "reporting threshold."),
    "position": tr("La posición es la que publica PRTR-España; en algunos complejos es el centro del municipio, no la "
                   "chimenea.",
                   "The position is the one PRTR-España publishes; for some complexes it is the town centre, not the "
                   "chimney."),
    "hex": tr("Cada hexágono suma las toneladas declaradas por sus complejos del sector elegido. No se interpola, no se "
              "suman contaminantes distintos y no hay CO₂ equivalente: haría falta un potencial de calentamiento que la "
              "fuente no da.",
              "Each hex adds up the tonnes declared by its complexes of the chosen sector. Nothing is interpolated, "
              "different pollutants are never added together and there is no CO₂ equivalent: that would need warming "
              "potentials the source does not give."),
    "privacy": tr("Las granjas intensivas (sector 7) se registran a menudo a nombre de una persona: su nombre no se "
                  "muestra.",
                  "Intensive farms (sector 7) are often registered under a person's name: it is not shown."),
    "method": tr("Cada cifra lleva cómo se obtuvo, según el complejo: M medida, C calculada, E estimada.",
                 "Each figure carries how the complex obtained it: M measured, C calculated, E estimated."),
}


def lens_notes(year: int) -> dict:
    """The legend note of every lens: what it is, what is missing and that it is not air quality."""
    note = tr(" ".join([WHAT["es"].format(year=year), RULES["scope"]["es"], RULES["air"]["es"]]),
              " ".join([WHAT["en"].format(year=year), RULES["scope"]["en"], RULES["air"]["en"]]))
    return {f"chimeneas_{p}": {"note": note} for p in POLLUTANTS}


def fits(grid: HexGrid, owner: list[int], provinces: list[str], province: str, x: float, y: float, cell: int) -> bool:
    """The hex is land of the complex's province and within STATION_KM of its point (check() asks the same)."""
    return (0 <= cell < len(owner) and owner[cell] >= 0 and provinces[owner[cell]] == province
            and math.dist((x, y), grid.center(*grid.col_row(cell))) <= STATION_KM)


def place(facilities: list[dict], proj, grid: HexGrid, owner: list[int], provinces: list[str]) -> tuple[dict, dict]:
    """({code: (x, y, cell)} for each complex the map can show, {code: why} for the others: "inset" (hidden under the
    Canary inset box) or "province" (PRTR-España's point is not on land of the complex's province: a wrong longitude,
    a neighbouring town, an islet the map has no hex for). A complex is never moved to a place the source does not
    give (E293)."""
    out, off = {}, {}
    for f in facilities:
        if proj.occluded(f["lon"], f["lat"]):
            off[f["code"]] = "inset"
            continue
        x, y = proj(f["lon"], f["lat"])
        cell = station_cell(grid, owner, x, y, provinces.index(f["province"]))
        if fits(grid, owner, provinces, f["province"], x, y, cell):
            out[f["code"]] = (x, y, cell)
        else:
            off[f["code"]] = "province"
    return out, off


def public(f: dict) -> dict:
    """A complex as the file ships it: no name in a private sector, never the parent company."""
    keep = {"code": f["code"], "name": None if f["sector"] in PRIVATE_SECTORS else f["name"], "sector": f["sector"]}
    return keep | {k: f[k] for k in ("activity", "municipality", "province") if k in f}


def facility_doc(f: dict, where: tuple) -> dict:
    x, y, cell = where
    return public(f) | {"x": round(x, 2), "y": round(y, 2), "cell": cell, "r": f["r"]}


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    placed, off = place(src["facilities"], proj, grid, world["owner"], world["states"])
    if len(off) > MAX_OFF:
        raise ValueError(f"{len(off)} complexes whose published point is off their province (at most {MAX_OFF}): "
                         f"{sorted(off, key=int)[:10]}")
    by_code = {f["code"]: f for f in src["facilities"]}
    for code in sorted(off, key=int):
        f = by_code[code]
        print(f"    unplaced ({off[code]}): {code} {f['municipality']} ({f['province']}) at {f['lat']}, {f['lon']}")
    facilities = [facility_doc(by_code[c], placed[c]) for c in sorted(placed, key=int)]
    unplaced = sorted([public(f) | {"why": "match", "r": f["r"]} for f in src["unplaced"]]
                      + [public(by_code[c]) | {"why": why, "r": by_code[c]["r"]} for c, why in off.items()],
                      key=lambda f: int(f["code"]))
    pollutants = {p: {"name": NAMES[p], "short": SHORT[p], "domain": DOMAINS[p], "total_t": src["totals"][p]["t"],
                      "facilities": src["totals"][p]["facilities"]} for p in POLLUTANTS}
    print(f"    {len(facilities)} complexes in {len({f['cell'] for f in facilities})} hexes, {len(unplaced)} unplaced; "
          f"{sum(f['name'] is None for f in facilities)} without a name (sector 7)")
    write_web(FILE, {
        "version": VERSION, "year": src["year"], "vintage": vintage(payload["vintage"]), "sources": [SOURCE],
        "rules": {"what": tr(WHAT["es"].format(year=src["year"]), WHAT["en"].format(year=src["year"])), **RULES},
        "lenses": lens_notes(src["year"]), "pollutants": pollutants, "sectors": SECTORS,
        "unplaced": unplaced, "facilities": facilities})


def hex_sums(facilities: list[dict], p: str) -> dict[int, float]:
    out: dict[int, float] = {}
    for f in facilities:
        if p in f["r"]:
            out[f["cell"]] = out.get(f["cell"], 0) + f["r"][p][0]
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """Every complex on Spanish land, of its province and within STATION_KM of its hex's centre; amounts above zero
    with a method letter; no name in a private sector; each pollutant's total the sum of its placed and unplaced
    complexes; at least the source's minimum of complexes. The share of hexes outside each lens's domain is a note,
    or a warning above CLAMP_WARN."""
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in (None, "es") and not path.exists():
        return []  # not Spain's map
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the chimney lenses are off)")]
    if "grid" not in world:
        return [("FAIL", f"{FILE}: world.json is missing or has no grid, so the complexes cannot be checked")]
    doc = json.loads(path.read_text())
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    fips = [s["fips"] for s in world["states"]]
    fac, unplaced = doc["facilities"], doc["unplaced"]
    bad = []
    stray = [f["code"] for f in fac
             if not 0 <= f["cell"] < len(owner) or owner[f["cell"]] < 0 or fips[owner[f["cell"]]] != f["province"]
             or math.dist((f["x"], f["y"]), grid.center(*grid.col_row(f["cell"]))) > STATION_KM]
    if stray:
        bad.append(f"{len(stray)} complexes off Spanish land, outside their province or over {STATION_KM:g} km from "
                   f"their hex ({', '.join(stray[:8])})")
    wrong = [f"{f['code']} {p}" for f in fac + unplaced for p, (t, m) in f["r"].items()
             if p not in POLLUTANTS or not t > 0 or m not in METHODS]
    if wrong:
        bad.append(f"amounts not above zero or without a method: {', '.join(wrong[:8])}")
    if named := [f["code"] for f in fac + unplaced if f["sector"] in PRIVATE_SECTORS and f["name"] is not None]:
        bad.append(f"names shipped for sector 7: {', '.join(named[:8])}")
    for p in POLLUTANTS:
        rows = [f["r"][p][0] for f in fac + unplaced if p in f["r"]]
        info = doc["pollutants"][p]
        # each amount is rounded to 4 significant figures: the sum may move by up to 0.05 % of the total
        if len(rows) != info["facilities"] or not math.isclose(sum(rows), info["total_t"], rel_tol=5e-4):
            bad.append(f"{p}: {len(rows)} complexes adding up to {sum(rows):,.1f} t, the source says "
                       f"{info['facilities']} and {info['total_t']:,.1f} t")
    if len(fac) + len(unplaced) < MIN_COMPLEXES:
        bad.append(f"{len(fac) + len(unplaced)} complexes (at least {MIN_COMPLEXES})")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad))]
    lines, clamps = [], []
    for p in POLLUTANTS:
        sums = hex_sums(fac, p)
        lo, hi = doc["pollutants"][p]["domain"]
        out = sum(not lo <= v <= hi for v in sums.values())
        if sums:
            clamps.append((p, out, len(sums)))
    summary = ", ".join(f"{p} {o}/{n} ({o / n:.1%})" for p, o, n in clamps)
    level = "WARN" if any(o > CLAMP_WARN * n for _, o, n in clamps) else "NOTE"
    lines.append((level, f"{FILE}: hexes outside their lens's domain, which take the end colour: {summary}"))
    return lines + [("PASS", f"{FILE}: {len(fac)} complexes on their province's hexes in {len({f['cell'] for f in fac})} "
                             f"hexes, {len(unplaced)} unplaced; totals match the source")]
