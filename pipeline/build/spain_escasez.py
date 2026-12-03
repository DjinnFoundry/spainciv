"""escasez.json: the official monthly scarcity scenario of each Unidad Territorial de Escasez on Spain's hexes, for
the lens «Escasez de agua» (web/js/ext/escasez), the Land advisor's section, What's new and the Unciv drought
(DECISIONS A152, E417, E418).

* **Hexes** (E418): each unit's polygon (sources/es/miteco_escasez.py) is projected and its area spread over the
  hexes (geo.polygon_cells, STEP_KM). A land hex takes the unit with the most km² in it when the units together cover
  at least MIN_SHARE of the hex's land (lenses.land_km2), a convention of this map; else it is null. A unit may then
  hold a hex with less than half of it (Ciudad Real, hex 12622: Vicario has 33.4 of its 86.6 km² of land). Ceuta's and Melilla's
  units have no polygon: they take their city's hexes. `cell_unit` stores the result as runs of hex indices.
* **Months**: one scenario string per unit (a digit 0-3 per month, "-" without a value) and its index in thousandths.
  A unit the 2026 plans split (Tuerto and Órbigo, Bajo Ebro and Ciurana) has no open boundary for its parts: its
  polygon takes the most severe scenario of its parts, and `parts` keeps each part's own.
* **Names**: each unit carries the name each plan prints (`names`, by plan), and `plans` says which plan is in force
  each month, so a month shows the name its report used (Tajo Medio until May 2026, Eje del Tajo hasta Azután after).
* **Null areas**: the intracommunity demarcations, the Balearic and the Canary Islands publish their own plans; the
  file names the agency of each by province, for the tooltip, and `outside` lists the land hexes no unit's polygon
  touches. Only those name an agency; a hex the polygons touch but cover less than half of says so (`edge` tooltip).

check() fails on a scenario outside 0-3, a run off land or of an unknown unit, a split unit not the worst of its
parts, a unit's hexes that are not its runs, coverage under MIN_COVER of the land the polygons touch, two units
overlapping by more than MAX_OVERLAP of the smaller, a unit on no land hex not in EXPLAINED, and October 2026 not
giving the memoria's counts in any month it states them (miteco_escasez.memoria_totals).
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from ..core.geo import polygon_cells, ring_area, row_crossings
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.miteco_escasez import NONE, memoria_totals
from .lenses import land_km2

SOURCE = "miteco_escasez"
REQUIRES = ["_world", SOURCE]
FILE = "escasez"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
VERSION = 1

STEP_KM = 0.5  # scanline step of polygon_cells (A94)
MIN_SHARE = 0.5  # the units paint a hex when together they cover this share of its land (E418, a convention)
MIN_COVER = 0.80  # check: share of the land hexes the polygons touch that must get a unit
MAX_OVERLAP = 0.01  # check: two units may share at most this share of the smaller one
OVERLAP_STEP_KM = 1.0  # check: lattice of the overlap test
EXPLAINED: dict[str, str] = {}  # units on no land hex, by code, and why

# Ordinal, one hue (a near-neutral to a saturated rose-red), darker is more severe; checked with the dataviz validator
# (--ordinal) against the sea (#0d2a47) and the grey of land without a value (#55534d) in dark mode (E417).
CATEGORIES = [
    ("normalidad", tr("Normalidad", "Normal"), "#f3eeec",
     tr("El menos grave de los cuatro escenarios de escasez del plan especial de sequía.",
        "The mildest of the drought plan's four scarcity scenarios.")),
    ("prealerta", tr("Prealerta", "Pre-alert"), "#fbc2c6",
     tr("El segundo de los cuatro escenarios, de menos a más grave.", "The second of the four, from mildest to worst.")),
    ("alerta", tr("Alerta", "Alert"), "#fb8796",
     tr("El tercero de los cuatro escenarios, de menos a más grave.", "The third of the four, from mildest to worst.")),
    ("emergencia", tr("Emergencia", "Emergency"), "#ff2e4f",
     tr("El más grave de los cuatro escenarios de escasez.", "The worst of the four scarcity scenarios.")),
]
NULL_LABEL = tr("Sin datos en el informe estatal", "No data in the national report")
# A127: what it measures, and the lens it could be confused with, by its written title (embalses.lens.name).
NOTE = tr("Escenario oficial de cada unidad de escasez, que juzga si se podrá atender la demanda; el agua guardada "
          "por cuenca está en «Embalses». Las fronteras de las unidades son las de los planes de 2018.",
          "The official scenario of each scarcity unit, which judges whether demand can be served; the water stored "
          "per basin is in “Reservoirs”. The units' boundaries are those of the 2018 plans.")
DESCRIPTION = tr(
    "Escenario de escasez de cada Unidad Territorial de Escasez de las demarcaciones intercomunitarias, mes a mes desde "
    "enero de 2019, según los informes mensuales de seguimiento de la sequía y la escasez del Ministerio para la "
    "Transición Ecológica. Los cuatro escenarios (Normalidad, Prealerta, Alerta, Emergencia) son la expectativa de "
    "atender las demandas en los meses siguientes; el plan de cada demarcación entra y sale de cada uno con sus propias "
    "reglas, así que el índice del mes no basta para saberlo. El índice va de 0 a 1: cuanto más bajo, más escasez. Cuando las unidades cubren al "
    "menos la mitad de la tierra de un hexágono, este toma la que más ocupa (convención de este mapa). Desde junio de 2026 rigen los planes nuevos; donde parten una unidad de 2018 "
    "en dos, el hexágono toma la más grave de las dos. Las demarcaciones intracomunitarias, Baleares y Canarias no "
    "están en estos informes. Fuente: MITECO, Observatorio Nacional de la Sequía; polígonos de la Dirección General del "
    "Agua. El MITECO no avala este mapa.",
    "Scarcity scenario of each scarcity unit of the intercommunity river basin "
    "districts, month by month since January 2019, from the Ministry for the Ecological Transition's monthly drought "
    "and scarcity reports. The four scenarios (Normal, Pre-alert, Alert, Emergency) are the outlook for serving demand "
    "in the coming months; each district's plan enters and leaves them by its own rules, so the month's index alone "
    "does not tell. The index runs from 0 to 1: the lower it is, the scarcer the water. When the units cover at least half of a hex's land, the hex takes the one "
    "with most of it (a convention of this map). The new plans "
    "apply from June 2026; where they split a 2018 unit in two, the hex takes the worse of the two. The intracommunity "
    "districts, the Balearic and the Canary Islands are not in these reports. Source: MITECO, National Drought "
    "Observatory; polygons of the Directorate-General for Water. MITECO does not endorse this map.")
# Null land and who publishes its scarcity scenarios: by province (INE code); agency and url None where nobody does
# in one place. URLs from MITECO's page of drought plans (planificacion-gestion-sequias.html).
EXCLUDED = [
    ("galicia", tr("Galicia-Costa", "Galicia-Costa"), tr("Augas de Galicia", "Augas de Galicia"),
     "https://augasdegalicia.xunta.gal/seccion-tema/c/Planificacion_hidroloxica?content=/Portal-Web/Contidos_Augas_"
     "Galicia/Seccions/plan-seca/seccion.html&std=plan-seca.html", ("15", "27", "32", "36")),
    ("cataluna", tr("Cuencas internas de Cataluña", "Catalonia's internal basins"),
     tr("Agència Catalana de l'Aigua", "Agència Catalana de l'Aigua"),
     "https://aca.gencat.cat/es/plans-i-programes/pla-de-sequera/index.html", ("08", "17", "25", "43")),
    ("pais_vasco", tr("Cuencas internas del País Vasco", "The Basque Country's internal basins"),
     tr("Agencia Vasca del Agua (URA)", "Basque Water Agency (URA)"),
     "https://uragentzia.euskadi.eus/plan-especial-de-sequias-de-las-cuencas-internas-del-pais-vasco/webura00-010203"
     "plansequia/es/", ("01", "20", "48")),
    ("andalucia", tr("Cuencas intracomunitarias de Andalucía", "Andalusia's intracommunity basins"),
     tr("Junta de Andalucía", "Junta de Andalucía"),
     "https://www.juntadeandalucia.es/medioambiente/portal/areas-tematicas/agua/planificacion-hidrologica/"
     "planes-especiales-actuacion-alerta-sequia", ("04", "11", "14", "18", "21", "23", "29", "41")),
    ("baleares", tr("Illes Balears", "Balearic Islands"), tr("Govern de les Illes Balears", "Govern de les Illes Balears"),
     "https://www.caib.es/sites/aigua/es/plan_especial_de_actuacion_en_situaciones_de_alerta_y_eventual_sequia-23087/",
     ("07",)),
    ("canarias", tr("Canarias", "Canary Islands"), None, None, ("35", "38")),
]


# --- hexes -----------------------------------------------------------------------------------------------------------
def unit_cells(units: list[dict], proj, grid: HexGrid, step_km: float = STEP_KM) -> tuple[list[dict], list[float]]:
    """(per unit, {cell: km²}; per unit, its km² on the equal-area map). A city unit has none here."""
    cells, areas = [], []
    for u in units:
        if "rings" not in u:
            cells.append({})
            areas.append(0.0)
            continue
        rings = [[proj(lon, lat) for lon, lat in r] for r in u["rings"]]
        area = abs(sum(ring_area(r) for r in rings))  # esri rings: holes run the other way and subtract
        areas.append(area)
        cells.append(polygon_cells(rings, area, grid, step_km))
    return cells, areas


def assign(cells: list[dict], land: list[float], cities: dict[int, list[int]]) -> tuple[list, Counter, int, list]:
    """(per hex, its unit or None; per unit, the land hexes it touches; land hexes any polygon touches; per hex, True
    for land no polygon and no city touches). A hex takes the unit with most km² in it when the units together cover
    at least MIN_SHARE of its land; a city unit takes its hexes."""
    per_cell: list[dict[int, float]] = [{} for _ in land]
    for i, by_cell in enumerate(cells):
        for c, km2 in by_cell.items():
            if land[c] > 0:
                per_cell[c][i] = km2
    out: list = [None] * len(land)
    for c, km2 in enumerate(per_cell):
        if km2:
            if sum(km2.values()) >= MIN_SHARE * land[c]:
                out[c] = min(km2, key=lambda i: (-km2[i], i))
    touched = Counter(i for km2 in per_cell for i in km2)
    for i, hexes in cities.items():
        for c in hexes:
            out[c] = i
        touched[i] += len(hexes)
    outside = [True if land[c] > 0 and not km2 and out[c] is None else None for c, km2 in enumerate(per_cell)]
    return out, touched, sum(1 for km2 in per_cell if km2), outside


def runs(values: list) -> list[list[int]]:
    """[[start, length, value], …] of the runs of equal non-null values."""
    out: list[list[int]] = []
    for c, v in enumerate(values):
        if v is None:
            continue
        if out and out[-1][2] == v and out[-1][0] + out[-1][1] == c:
            out[-1][1] += 1
        else:
            out.append([c, 1, v])
    return out


def unruns(rs: list[list[int]], n: int) -> list:
    out: list = [None] * n
    for start, length, v in rs:
        out[start:start + length] = [v] * length
    return out


def compute(world: dict, proj, grid: HexGrid, data: dict) -> dict:
    owner, samples, states = world["owner"], world["county_samples"], world["states"]
    land = [land_km2(grid, s) if o >= 0 else 0.0 for s, o in zip(samples, owner)]
    units = data["units"]
    cells, areas = unit_cells(units, proj, grid)
    cities = {i: [c for c, o in enumerate(owner) if o >= 0 and states[o] == u["province"]]
              for i, u in enumerate(units) if "province" in u}
    unit_of, touched, in_polygons, outside = assign(cells, land, cities)
    hexes = Counter(u for u in unit_of if u is not None)
    for i, hs in cities.items():
        areas[i] = sum(land[c] for c in hs)
    return {"unit_of": unit_of, "areas": areas, "hexes": [hexes[i] for i in range(len(units))],
            "touched": [touched[i] for i in range(len(units))], "in_polygons": in_polygons, "outside": outside}


# --- the file --------------------------------------------------------------------------------------------------------
def doc(data: dict, computed: dict) -> dict:
    """escasez.json (docs/DATA_CONTRACTS.md)."""
    units = []
    for i, u in enumerate(data["units"]):
        out = {"code": u["code"], "names": u["names"], "district": u["district"], "km2": round(computed["areas"][i]),
               "hexes": computed["hexes"][i], "land_hexes": computed["touched"][i], "scenario": u["scenario"],
               "index": u["index"]}
        if "parts" in u:
            out["parts"] = [{k: p[k] for k in ("code", "name", "from", "scenario", "index")} for p in u["parts"]]
        units.append(out)
    return {
        "version": VERSION, "months": data["months"], "plans": data["plans"],
        "categories": [{"id": i, "name": n, "color": c, "description": d} for i, n, c, d in CATEGORIES],
        "null_label": NULL_LABEL, "note": NOTE, "description": DESCRIPTION, "districts": data["districts"],
        "units": units, "cell_unit": runs(computed["unit_of"]), "land_in_polygons": computed["in_polygons"],
        "outside": [[start, length] for start, length, _ in runs(computed["outside"])],
        "excluded": [{"id": k, "name": n, "agency": a, "url": url, "provinces": list(p)} for k, n, a, url, p in EXCLUDED],
        "sources": [SOURCE],
    }


def build() -> None:
    world = load_interim("_world")
    data = load_interim(SOURCE)
    computed = compute(world, active().world_projection(world), HexGrid(**world["grid"]), data)
    out = doc(data, computed)
    write_web(f"{FILE}.json", out)
    held = sum(u is not None for u in computed["unit_of"])
    print(f"    {FILE}.json: {len(out['units'])} units, {held} land hexes with a unit of "
          f"{computed['in_polygons']} the polygons touch")


# --- check -----------------------------------------------------------------------------------------------------------
def lattice(rings: list[list[tuple[float, float]]], step: float) -> set[tuple[int, int]]:
    """The points of a square lattice every `step` that fall inside the polygon (even-odd), as (row, column)."""
    out = set()
    for k, xs in row_crossings(rings, step, 0.5).items():
        for a, b in zip(xs[::2], xs[1::2]):
            out.update((k, j) for j in range(math.ceil(a / step - 0.5), math.ceil(b / step - 0.5)))
    return out


def overlaps(units: list[dict], proj, step: float = OVERLAP_STEP_KM) -> list[str]:
    """Pairs of units that share more than MAX_OVERLAP of the smaller one's lattice points."""
    pts = {u["code"]: lattice([[proj(lon, lat) for lon, lat in r] for r in u["rings"]], step)
           for u in units if "rings" in u}
    owner: dict[tuple[int, int], list[str]] = {}
    for code, ps in pts.items():
        for p in ps:
            owner.setdefault(p, []).append(code)
    shared = Counter(tuple(sorted(cs))[:2] for cs in owner.values() if len(cs) > 1)
    return [f"{a} and {b} share {n} km²" for (a, b), n in sorted(shared.items())
            if n > MAX_OVERLAP * min(len(pts[a]), len(pts[b]))]


def name_in(unit: dict, plan: str) -> str:
    """The unit's name as the plan in force prints it, else the other plan's (a unit with a scenario in one plan only:
    Trasvase ATS, the split polygons)."""
    return unit["names"].get(plan) or next(iter(unit["names"].values()))


def printed(unit: dict, k: int, plan: str) -> list[tuple[str, str]]:
    """(name, scenario digit) of a unit in month k, under `plan`, as the reports' tables print it: a split unit's
    parts once they have a scenario, else the unit itself."""
    parts = [(p["name"], p["scenario"][k]) for p in unit.get("parts", []) if p["scenario"][k] != NONE]
    return parts or [(name_in(unit, plan), unit["scenario"][k])]


def counts(d: dict, month: str) -> tuple[int, int]:
    """(units in Emergencia, units in Alerta) in a month of escasez.json `d`, each as its plan's table prints it."""
    k = d["months"].index(month)
    got = Counter(s for u in d["units"] for _, s in printed(u, k, d["plans"][k]))
    return got["3"], got["2"]


def check_doc(d: dict, owner: list[int], proj=None, interim_units: list[dict] | None = None,
              memoria: dict[str, tuple[int, int | None]] | None = None) -> list[tuple[str, str]]:
    """The checks of the module docstring; `memoria` is {month: (Emergencia, Alerta or None)}, the memorias' by
    default."""
    bad, out = [], []
    units, months = d["units"], d["months"]
    if len(d["plans"]) != len(months):
        bad.append("plans is not one per month")
    if [c["id"] for c in d["categories"]] != [c[0] for c in CATEGORIES]:
        bad.append("categories are not the four scenarios")
    for u in units:
        if len(u["scenario"]) != len(months) or set(u["scenario"]) - set("0123" + NONE):
            bad.append(f"{u['code']}: scenario string {u['scenario'][:12]}… outside 0-3")
        if "parts" in u:
            worst = "".join(max([c for c in col if c != NONE], default=NONE)
                            for col in zip(*[p["scenario"] for p in u["parts"]]))
            if any(w != NONE and w != s for w, s in zip(worst, u["scenario"])):
                bad.append(f"{u['code']}: not the most severe of its parts")
    for u in units:
        for p in u.get("parts", []):
            if (k := months.index(p["from"])) < len(months) and d["plans"][k] != "2026":
                bad.append(f"{p['code']}: a part from {p['from']}, before the 2026 plans")
    unit_of = unruns(d["cell_unit"], len(owner))
    outside = unruns([[s, n, 1] for s, n in d["outside"]], len(owner))
    if both := [c for c, v in enumerate(outside) if v and (unit_of[c] is not None or owner[c] < 0)]:
        bad.append(f"{len(both)} hexes outside every polygon but with a unit or off land ({both[:5]})")
    if wet := [c for c, u in enumerate(unit_of) if u is not None and owner[c] < 0]:
        bad.append(f"{len(wet)} hexes off land with a unit ({wet[:5]})")
    if unknown := [u for u in unit_of if u is not None and not 0 <= u < len(units)]:
        bad.append(f"runs of unknown units {unknown[:5]}")
    per = Counter(u for u in unit_of if u is not None)
    if wrong := [u["code"] for i, u in enumerate(units) if u["hexes"] != per[i]]:
        bad.append(f"units whose hexes are not their runs: {wrong[:5]}")
    held = sum(per.values())
    if held < MIN_COVER * d["land_in_polygons"]:
        bad.append(f"{held} land hexes with a unit of {d['land_in_polygons']} the polygons touch, under {MIN_COVER:.0%}")
    nowhere = [u for u in units if not u["land_hexes"]]
    label = lambda u: f"{name_in(u, '2026')} ({u['code']})"  # noqa: E731
    for u in nowhere:
        if u["code"] in EXPLAINED:
            out.append(("NOTE", f"{FILE}.json: {label(u)} on no land hex: {EXPLAINED[u['code']]}"))
    if new := [label(u) for u in nowhere if u["code"] not in EXPLAINED]:
        bad.append(f"units on no land hex and not in EXPLAINED: {new}")
    checked = []
    for month, (e, a) in sorted((memoria_totals() if memoria is None else memoria).items()):
        if month not in months:
            continue
        got = counts(d, month)
        if got[0] != e or (a is not None and got[1] != a):
            bad.append(f"{month}: {got[0]} units in Emergencia and {got[1]} in Alerta, the memoria says {e} and {a}")
        checked.append(month)
    if proj is not None and interim_units is not None and (shared := overlaps(interim_units, proj)):
        bad.append(f"overlapping units: {shared[:5]}")
    if bad:
        return out + [("FAIL", f"{FILE}.json: {m}") for m in bad]
    return out + [("PASS", f"{FILE}.json: {len(units)} units, {len(months)} months ({months[0]}…{months[-1]}); "
                           f"{held} of {d['land_in_polygons']} land hexes in the polygons with a unit; the memorias' "
                           f"counts in {len(checked)} months; no overlaps")]


def check(web_dir) -> list[tuple[str, str]]:
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_escasez)")]
    world = load_interim("_world")
    return check_doc(json.loads(path.read_text()), world["owner"], active().world_projection(world),
                     load_interim(SOURCE)["units"])
