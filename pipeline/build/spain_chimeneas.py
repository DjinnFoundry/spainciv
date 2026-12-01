"""chimeneas.json: what each industrial complex declared to have released to air in 2024 to PRTR-España, for the chimney
lenses (web/js/ext/chimeneas; DECISIONS A98, E287-E293).

* **Complexes** (sources/es/prtr.py): every complex with a release to air of CO2, NOx, SOx, PM10, NH3 or CH4. Its
  published point is kept only when it lies inside the outline of the complex's own municipality (SIANE), or within
  MUNI_KM of it; a point whose longitude only fits with the sign changed is repaired so, and says it (`repaired`).
  Any other point, and a municipality name SIANE does not have, leaves the complex unplaced (E293). The point is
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
from ..core.store import interim_dir, load_interim, load_interim_payload, web_dir as store_web_dir, write_web
from ..countries import active
from ..sources.es.health_places import Municipalities
from ..sources.es.prtr import METHODS, MIN_COMPLEXES
from .spain_clima import STATION_KM, station_cell
from .spain_wonders import place_key
from .texts_es import vintage

REQUIRES = ["_world", "siane", "miteco_prtr"]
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
MUNI_KM = 5.0  # a published point further than this outside its municipality's outline is not taken (E293)
# build() fails when more complexes than this are unplaced by their point, or when they hold more than MAX_OFF_SHARE of
# any pollutant's declared tonnes (2024: 225 complexes; NH3 4.4 %, CH4 3.3 %, PM10 1.9 %, NOx 1.4 %, CO2 1.3 %, SOx
# 0.6 %)
MAX_OFF, MAX_OFF_SHARE = 260, 0.06
# PRTR-España's municipality names that are none of SIANE's forms: an older or Castilian spelling, or a renamed
# municipality (Santa Maria de Corcó is L'Esquirol since 2007). Keyed by place_key and province; values INE codes.
MUNI_ALIASES = {
    ("santa maria de corco", "08"): "08254", ("benlloch", "12"): "12029", ("masarac", "17"): "17100",
    ("castell platja d aro", "17"): "17048", ("santa eulalia del rio", "07"): "07054", ("otura", "18"): "18149",
    ("noain valle de elorz noain elortzibar", "31"): "31088", ("egues", "31"): "31086",
    ("la lantejuela", "41"): "41052", ("alfarp", "46"): "46026", ("puig", "46"): "46204",
    ("benisano", "46"): "46067", ("algimia de alfara", "46"): "46030",
}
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
    "position": tr("La posición es la que publica PRTR-España, y solo se usa si cae dentro de su municipio o a menos de "
                   f"{MUNI_KM:g} km de su término; en algunos complejos es el centro del pueblo, no la chimenea. Si la longitud "
                   "solo cuadra con el signo cambiado, se corrige y el complejo lo dice. Los demás quedan fuera del "
                   "mapa: cuentan en los totales y el panel los dice aparte.",
                   "The position is the one PRTR-España publishes, used only when it falls inside the complex's "
                   f"municipality or less than {MUNI_KM:g} km outside it; for some complexes it is the town centre, not the "
                   "chimney. A longitude that only fits with its sign changed is corrected, and the complex says so. "
                   "The rest are left off the map: they count in the totals and the panel lists them apart."),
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


class Towns:
    """SIANE's municipalities, found by a name as PRTR-España writes it in its province (any official form, the whole
    of a bilingual name or either half, MUNI_ALIASES), and how far a point lies outside one."""

    def __init__(self, municipalities: list[dict]):
        self.munis = Municipalities(municipalities)
        self.index: dict[tuple[str, str], set[str]] = {}
        for m in municipalities:
            for form in {m["name"], *m["name"].split("/")}:
                self.index.setdefault((place_key(form), m["state_fips"]), set()).add(m["geoid"])

    def find(self, name: str, province: str) -> str | None:
        """The INE code of the one municipality of `province` called `name`, or None."""
        keys = {place_key(form) for form in {name, *name.split("/")}}
        if alias := next((MUNI_ALIASES[k, province] for k in keys if (k, province) in MUNI_ALIASES), None):
            return alias
        found = {g for k in keys for g in self.index.get((k, province), ())}
        return found.pop() if len(found) == 1 else None

    def point(self, f: dict) -> tuple[float, bool] | None:
        """(longitude, repaired) of a complex's published point when it lies within MUNI_KM of its municipality, as
        published or with the longitude's sign changed (repaired); None when neither does or the town is not found."""
        code = self.find(f["municipality"], f["province"])
        if code is None:
            return None
        return next(((lon, lon != f["lon"]) for lon in (f["lon"], -f["lon"])
                     if self.munis.outside_km(code, (lon, f["lat"])) <= MUNI_KM), None)


def place(facilities: list[dict], proj, grid: HexGrid, owner: list[int], provinces: list[str],
          towns: Towns) -> tuple[dict, dict]:
    """({code: (x, y, cell, repaired)} for each complex the map can show, {code: why} for the others: "inset" (hidden
    under the Canary inset box), "municipality" (PRTR-España's point is not in or near the complex's municipality, even
    with the longitude's sign changed, or SIANE has no municipality of that name in its province) or "province" (the
    point is not on land of the complex's province: an islet the map has no hex for). A complex is never moved to a
    place the source does not give (E293)."""
    out, off = {}, {}
    for f in facilities:
        if proj.occluded(f["lon"], f["lat"]):
            off[f["code"]] = "inset"
            continue
        if (where := towns.point(f)) is None:
            off[f["code"]] = "municipality"
            continue
        lon, repaired = where
        x, y = proj(lon, f["lat"])
        cell = station_cell(grid, owner, x, y, provinces.index(f["province"]))
        if fits(grid, owner, provinces, f["province"], x, y, cell):
            out[f["code"]] = (x, y, cell, repaired)
        else:
            off[f["code"]] = "province"
    return out, off


def off_shares(facilities: list[dict], off) -> dict[str, float]:
    """Each pollutant's share of the declared tonnes held by the complexes `off` (codes)."""
    every = {p: sum(f["r"][p][0] for f in facilities if p in f["r"]) for p in POLLUTANTS}
    lost = {p: sum(f["r"][p][0] for f in facilities if p in f["r"] and f["code"] in off) for p in POLLUTANTS}
    return {p: lost[p] / every[p] if every[p] else 0.0 for p in POLLUTANTS}


def far_from_town(facilities: list[dict], points: dict[str, tuple[float, float]], towns: Towns) -> list[str]:
    """The placed complexes (of chimeneas.json) whose point, from the interim `points` {code: (lon, lat)} with the sign
    of the longitude changed when `repaired`, is not within MUNI_KM of their municipality: check() fails on any."""
    out = []
    for f in facilities:
        lon, lat = points[f["code"]]
        code = towns.find(f["municipality"], f["province"])
        if code is None or towns.munis.outside_km(code, (-lon if f.get("repaired") else lon, lat)) > MUNI_KM:
            out.append(f["code"])
    return out


def public(f: dict) -> dict:
    """A complex as the file ships it: no name in a private sector, never the parent company."""
    keep = {"code": f["code"], "name": None if f["sector"] in PRIVATE_SECTORS else f["name"], "sector": f["sector"]}
    return keep | {k: f[k] for k in ("activity", "municipality", "province") if k in f}


def facility_doc(f: dict, where: tuple) -> dict:
    x, y, cell, repaired = where
    return public(f) | {"x": round(x, 2), "y": round(y, 2), "cell": cell, "r": f["r"]} | ({"repaired": True} if repaired else {})


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    towns = Towns(load_interim("siane")["municipalities"])
    placed, off = place(src["facilities"], proj, grid, world["owner"], world["states"], towns)
    shares = off_shares(src["facilities"] + src["unplaced"], off)
    if len(off) > MAX_OFF or max(shares.values()) > MAX_OFF_SHARE:
        raise ValueError(f"{len(off)} complexes whose published point is off their municipality or province (at most "
                         f"{MAX_OFF}), holding up to {max(shares.values()):.1%} of a pollutant (at most "
                         f"{MAX_OFF_SHARE:.0%}): {sorted(off, key=int)[:10]}")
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
    print(f"    {len(facilities)} complexes in {len({f['cell'] for f in facilities})} hexes "
          f"({sum('repaired' in f for f in facilities)} with the longitude's sign repaired), {len(unplaced)} unplaced; "
          f"{sum(f['name'] is None for f in facilities)} without a name (sector 7); off the map: "
          + ", ".join(f"{p} {v:.1%}" for p, v in shares.items()))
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
    """Every complex on Spanish land, of its province and within STATION_KM of its hex's centre, and (with the interims
    at hand, for the country's own web data) within MUNI_KM of its municipality; amounts above zero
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
    own = web_dir.resolve() == store_web_dir().resolve()
    towns_checked = own and all((interim_dir() / f"{n}.json").exists() for n in ("siane", SOURCE))
    if towns_checked:
        points = {f["code"]: (f["lon"], f["lat"]) for f in load_interim(SOURCE)["facilities"]}
        if far := far_from_town(fac, points, Towns(load_interim("siane")["municipalities"])):
            bad.append(f"{len(far)} complexes over {MUNI_KM:g} km from their municipality ({', '.join(far[:8])})")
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
    lines = [] if towns_checked else [("NOTE", f"{FILE}: interims not at hand, municipalities not checked")]
    clamps = []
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
