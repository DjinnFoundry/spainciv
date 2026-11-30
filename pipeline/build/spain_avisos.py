"""avisos.json: days with an orange or red AEMET warning in force, by warning zone and year, for the warnings lens
(web/js/ext/avisos; DECISIONS E240-E244, A80-A81).

* **Count** (sources/es/aemet_avisos.py, E240): a zone-day counts when an orange or red Meteoalerta warning was in
  force for the zone on that local calendar day, by the latest issuance at each moment. A phenomenon group's days are
  the union of its phenomena's days, «todos» the union of all; red is the subset with a red warning.
* **Zones to hexes** (E242): AEMET's land-zone polygons (2 decimals; every ring of a zone with exclaves or islands)
  in map km; a land hex goes to the zone holding its centre, else to the nearest one within SNAP_KM
  (spain_embalses.basin_cells). A coastal zone (code + "C", the sea strip of the land zone with the same code) paints
  the hexes of its land twin that touch the sea (a water hex, not a foreign one), and only under the «costeros» chip,
  which holds every phenomenon AEMET issues for coastal zones. Zones with no hex are listed (`unplaced`) with their
  counts.
* **Years** (E243): from the first issuance's year (2018, from 18 June) to END's (2026, to 29 November); the first and
  last are partial. The default is the latest complete year. `domain` is one scale for every year: the 2nd and 98th
  percentiles of the complete years pooled (of all years when none is complete), so a colour means the same days in
  every year; when that leaves a top of 1 day while some zone has more, the top is the most days of any zone.
"""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

from ..core.fetch import read_manifest
from ..core.hexgrid import HexGrid
from ..core.lang import Num, tr
from ..core.paths import RAW
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es import aemet_avisos as SRC
from .spain_embalses import basin_cells
from .texts_es import vintage
from .world import WATER

REQUIRES = ["_world", "aemet_avisos"]
FILE = "avisos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SOURCE = "aemet_avisos"
SNAP_KM = 10.0  # a land hex outside every zone polygon (they have 2 decimals) joins the nearest zone this close
TOP_DAYS = 5  # dates of a year with the most zones of a group in orange or red (or in red)
PCT = (2, 98)  # the colour domain's percentiles over the complete years (E243)
ANCHOR = ("774602", "PR", date(2024, 10, 29))  # check(): the DANA's red day on the north coast of Valencia

# The panel's phenomenon chips (E241): AEMET's phenomenon codes, grouped. The chip names are ours; each code's name
# in Spanish is the CAP files' own (interim "phenomena"), its English ours, worded as AEMET's en-GB `event`.
GROUPS = [
    ("lluvias", ("PR",), tr("Lluvias", "Rain")),
    ("tormentas", ("TO",), tr("Tormentas", "Thunderstorms")),
    ("viento", ("VI",), tr("Viento", "Wind")),
    ("nieve", ("NE",), tr("Nieve", "Snow")),
    ("calor", ("AT",), tr("Calor (máximas)", "Heat (maximum temperatures)")),
    ("frio", ("BT",), tr("Frío (mínimas)", "Cold (minimum temperatures)")),
    ("costeros", ("CO", "RI", "GA"), tr("Costeros", "Coastal")),
    ("otros", ("NI", "VS", "AL", "DH"), tr("Otros", "Other")),
]
ALL = "todos"
COASTAL_GROUP = "costeros"  # the only group painted with the coastal zones, and the only one with their codes (E242)
LEVEL_COL = {"o": 0, "r": 1}
CODE_EN = {"PR": "Rain", "TO": "Thunderstorms", "VI": "Wind", "NE": "Snow", "AT": "Maximum temperatures",
           "BT": "Minimum temperatures", "CO": "Coastal events", "NI": "Fog", "VS": "Dust", "AL": "Avalanches",
           "DH": "Thaw", "GA": "Galerna", "RI": "Rissaga"}

LENS_NOTE = tr("Cuenta avisos emitidos por AEMET, no fenómenos ocurridos. Cada zona tiene sus propios umbrales.",
               "A count of warnings AEMET issued, not of events that happened. Each zone has its own thresholds.")
PLAN_URL = "https://www.aemet.es/documentos/es/eltiempo/prediccion/avisos/plan_meteoalerta/plan_meteoalerta.pdf"


def _day(iso: str):
    """'29 de noviembre de 2026' / '29 November 2026'."""
    return vintage(SRC.long_day(date.fromisoformat(iso[:10])))


def rules(src: dict, retrieved: str) -> dict:
    gaps = len(src["gaps"])
    return {
        "count": tr(
            "Un día cuenta en una zona si AEMET tenía en vigor un aviso naranja o rojo para ella en algún momento de "
            "ese día (hora peninsular; hora canaria en Canarias): basta con que el aviso esté en vigor unos minutos. "
            "Manda siempre el último boletín emitido: un aviso previsto que AEMET retiró antes de empezar no cuenta. "
            "Un día rojo también es naranja o rojo. «Todos» cuenta, en las zonas de tierra, los días con algún aviso, "
            "no la suma de los fenómenos; los avisos de las zonas marítimas van aparte, en «Costeros».",
            "A day counts for a zone when AEMET had an orange or red warning in force for it at some time that day "
            "(mainland time; Canary time in the Canaries): a few minutes in force are enough. The latest issuance "
            "always rules: a forecast warning AEMET withdrew before it began does not count. A red day is also an "
            "orange-or-red day. «All» counts, in the land zones, the days with any warning, not the sum of the "
            "phenomena; the warnings of the sea zones are apart, under «Coastal»."),
        "thresholds": tr(
            "Los umbrales son de cada zona: se fijan por lo poco o muy poco frecuente que es el fenómeno allí (Plan "
            "Meteoalerta, §4.2.3). Naranja es un riesgo importante y rojo uno extraordinario (§4.2.2). Dos zonas con "
            "los mismos días no tuvieron por eso necesariamente el mismo tiempo.",
            "Thresholds are set per zone, by how rare the phenomenon is there (Plan Meteoalerta, §4.2.3). Orange means "
            "an important risk and red an extraordinary one (§4.2.2). Two zones with the same number of days did not "
            "necessarily have the same weather."),
        "plan": tr(
            "El archivo empieza con la versión 7 del plan (18-06-2018), que trajo el formato CAP. La versión 8 "
            "(26-05-2022) cambió criterios de tormentas, costeros, temperaturas y rachas en Baleares, y nieve en la "
            "Comunitat Valenciana, y los umbrales de los anexos pueden cambiar cada año (§3): los años de antes y de "
            "después de un cambio no se comparan del todo. Plan vigente: versión 9 (10-01-2025).",
            "The archive starts with version 7 of the plan (18-06-2018), which brought the CAP format. Version 8 "
            "(26-05-2022) changed the criteria for storms, coastal events, temperatures and gusts in the Balearics, "
            "and snow in Valencia, and the annexes' thresholds may change every year (§3): years before and after a "
            "change are not fully comparable. Plan in force: version 9 (10-01-2025)."),
        "plan_link": tr("Plan Meteoalerta (PDF de AEMET)", "Plan Meteoalerta (AEMET's PDF, in Spanish)"),
        "plan_url": PLAN_URL,
        "archive": (tr("Archivo de AEMET OpenData desde el primer boletín ({first}, {hour} UTC) hasta el {end}: {n} "
                       "boletines. No falta ningún tramo de más de {h} horas.",
                       "AEMET OpenData archive from the first issuance ({first}, {hour} UTC) to {end}: {n} issuances. "
                       "No stretch longer than {h} hours is missing.") if not gaps else
                    tr("Archivo de AEMET OpenData desde el primer boletín ({first}, {hour} UTC) hasta el {end}: {n} "
                       "boletines. Faltan {gaps} tramos de más de {h} horas (abajo). En ellos sigue mandando el último "
                       "boletín de antes: los avisos que AEMET emitiera durante la laguna no cuentan y los que retirara "
                       "siguen contando, así que una laguna puede bajar o subir la cuenta.",
                       "AEMET OpenData archive from the first issuance ({first}, {hour} UTC) to {end}: {n} issuances. "
                       "{gaps} stretches longer than {h} hours are missing (below). In them the last issuance before "
                       "still rules: warnings AEMET issued during the gap are missed and warnings it withdrew keep "
                       "counting, so a gap can lower or raise a count.")).format(
            first=_day(src["first_snapshot"]), hour=src["first_snapshot"][11:16], end=_day(src["end"]),
            n=Num(src["snapshots"]), gaps=Num(gaps), h=SRC.GAP_HOURS),
        "source": tr("Fuente: AEMET (Meteoalerta, archivo de avisos CAP de AEMET OpenData), descargado el {day}. "
                     "Elaboración propia; AEMET no avala este mapa.",
                     "Source: AEMET (Meteoalerta, CAP warnings archive of AEMET OpenData), downloaded on {day}. "
                     "Our own work; AEMET does not endorse this map.").format(day=_day(retrieved)),
    }


def shore_cells(grid: HexGrid, owner: list[int], cells: list[int]) -> list[int]:
    """The `cells` next to a water hex. A hex next to a foreign one (Portugal, France, Andorra) or at the grid's edge
    is not shore: a rough-sea warning there would say something false (E242)."""
    return [c for c in cells if any(owner[n] == WATER for n in grid.neighbours(c))]


def assign(grid: HexGrid, owner: list[int], codes: list[str], zones: dict, proj) -> tuple[dict, dict, dict]:
    """{land zone: [cells]}, {coastal zone: [shore cells of its land twin]}, stats."""
    from ..core.geo import Shape

    land = sorted(z for z, v in zones.items() if not v["coastal"])
    shapes = [Shape([[proj(lon, lat) for lon, lat in ring] for ring in zones[z]["polygons"]]) for z in land]
    owned, stats = basin_cells(grid, owner, codes, shapes, snap_km=SNAP_KM, off=frozenset())
    cells: dict[str, list[int]] = {z: [] for z in land}
    for c, k in enumerate(owned):
        if k >= 0:
            cells[land[k]].append(c)
    coast = {z: shore_cells(grid, owner, cells.get(z[:-1], [])) for z, v in zones.items() if v["coastal"]}
    return cells, coast, stats


def year_span(year: int, first: date, end: date) -> tuple[date, date]:
    return max(date(year, 1, 1), first), min(date(year, 12, 31), end)


def group_days(days: dict, zone: str, codes: tuple[str, ...] | None) -> tuple[set[int], set[int]]:
    """The zone's orange-or-red and red days (ordinals) of the phenomena `codes` (None: all), as unions."""
    o, r = set(), set()
    for p, v in days.get(zone, {}).items():
        if codes is None or p in codes:
            o.update(v["o"])
            r.update(v["r"])
    return o, r


def percentile(values: list[int], q: float) -> int:
    """Nearest-rank percentile (0 for no values)."""
    if not values:
        return 0
    s = sorted(values)
    return s[max(0, min(len(s) - 1, round(q / 100 * (len(s) - 1))))]


def scale(pooled: list[int], every: list[int]) -> list[int]:
    """[lo, hi] of the colour key: the PCT percentiles of `pooled`, hi at least lo + 1; a top of 1 day while some zone
    of `every` year has more would turn the map into yes / no, so then hi is that most."""
    lo = percentile(pooled, PCT[0])
    hi = max(percentile(pooled, PCT[1]), lo + 1)
    top = max(every, default=0)
    return [lo, top if hi <= 1 < top else hi]


def tally(days: dict, zones: list[str], painted: dict[str, list[bool]], years: list[int], complete: list[int],
          first: date, end: date) -> tuple[dict, dict, dict]:
    """counts {group: {year: [[o, r] per zone]}}, spain {group: {year: [days with a zone o, with a zone r]}} over the
    zones each group paints, and domain {group: {o: [lo, hi], r: [lo, hi]}} over the complete years (all years when
    none is complete)."""
    counts, spain, domain = {}, {}, {}
    spans = {y: year_span(y, first, end) for y in years}
    pool_years = complete or years
    for gid, codes in [(ALL, None)] + [(g, c) for g, c, _ in GROUPS]:
        per_zone = [group_days(days, z, codes) for z in zones]
        counts[gid], spain[gid] = {}, {}
        pooled, every = {"o": [], "r": []}, {"o": [], "r": []}
        for y in years:
            a, b = (d.toordinal() for d in spans[y])
            row, any_o, any_r = [], set(), set()
            for k, (o, r) in enumerate(per_zone):
                oy, ry = {d for d in o if a <= d <= b}, {d for d in r if a <= d <= b}
                row.append([len(oy), len(ry)])
                if painted[gid][k]:
                    any_o |= oy
                    any_r |= ry
                    every["o"].append(len(oy))
                    every["r"].append(len(ry))
                    if y in pool_years:
                        pooled["o"].append(len(oy))
                        pooled["r"].append(len(ry))
            counts[gid][str(y)] = row
            spain[gid][str(y)] = [len(any_o), len(any_r)]
        domain[gid] = {lv: scale(pooled[lv], every[lv]) for lv in pooled}
    return counts, spain, domain


def top_days(days: dict, zones: list[str], painted: dict[str, list[bool]], years: list[int], first: date,
             end: date) -> dict:
    """{group: {level: {year: [{date, zones_o, zones_r, zones: [idx]}]}}}: for each group, of the zones it paints, the
    TOP_DAYS dates with most zones in orange or red (level "o") or in red ("r"); `zones` are those of the level."""
    out = {}
    for gid, codes in [(ALL, None)] + [(g, c) for g, c, _ in GROUPS]:
        on: dict[str, dict[int, list[int]]] = {"o": {}, "r": {}}
        for k, z in enumerate(zones):
            if not painted[gid][k]:
                continue
            for lv, ds in zip("or", group_days(days, z, codes)):
                for d in ds:
                    on[lv].setdefault(d, []).append(k)
        out[gid] = {}
        for lv, by_day in on.items():
            out[gid][lv] = {}
            for y in years:
                a, b = (d.toordinal() for d in year_span(y, first, end))
                ranked = sorted((d for d in by_day if a <= d <= b), key=lambda d: (-len(by_day[d]), d))[:TOP_DAYS]
                out[gid][lv][str(y)] = [{"date": date.fromordinal(d).isoformat(), "zones_o": len(on["o"].get(d, [])),
                                         "zones_r": len(on["r"].get(d, [])), "zones": sorted(by_day[d])}
                                        for d in ranked]
    return out


def phenomena(src: dict) -> list[dict]:
    """The chips, each with its codes and their names (Spanish from the CAP files, English ours)."""
    seen = set(src["phenomena"])
    known = {c for _, codes, _ in GROUPS for c in codes}
    if unknown := sorted(seen - known):
        raise ValueError(f"AEMET phenomena without a chip: {unknown} (add them to GROUPS and CODE_EN)")
    return [{"id": gid, "name": name, "codes": [{"code": c, "name": tr(src["phenomena"][c], CODE_EN[c])}
                                                for c in codes if c in seen]}
            for gid, codes, name in GROUPS]


def group_of(code: str) -> str | None:
    return next((g for g, codes, _ in GROUPS if code in codes), None)


def unpainted(src: dict) -> list[str]:
    """'zone phenomenon' pairs with days that no chip paints: a phenomenon with no group, or whose group paints the
    other kind of zone (a coastal code on a land zone, or a land code on a coastal zone, code + "C")."""
    return [f"{z} {p}" for z, ph in src["days"].items() for p, v in ph.items()
            if v["o"] and (group_of(p) is None or (group_of(p) == COASTAL_GROUP) != z.endswith("C"))]


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    phenomena(src)  # every code has a chip
    if lost := unpainted(src):
        raise ValueError(f"warning days no chip paints: {lost[:10]} (move the code to the group of its zone kind)")
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    first, end = date.fromisoformat(src["first_snapshot"][:10]), date.fromisoformat(src["end"])
    cells, coast, stats = assign(grid, owner, world["states"], src["zones"], proj)
    zones = sorted(src["zones"])
    land = [not src["zones"][z]["coastal"] for z in zones]
    print(f"    hexes: {stats['inside']} inside a zone, {stats['snapped']} within {SNAP_KM:g} km of one, "
          f"{stats['outside']} without one")
    years = list(range(first.year, end.year + 1))
    partial = {str(y): [a.isoformat(), b.isoformat()] for y in years
               for a, b in [year_span(y, first, end)] if (a, b) != (date(y, 1, 1), date(y, 12, 31))}
    complete = [y for y in years if str(y) not in partial]
    painted = {gid: [(not land[k]) if gid == COASTAL_GROUP else land[k] for k in range(len(zones))]
               for gid in [ALL] + [g for g, _, _ in GROUPS]}
    counts, spain, domain = tally(src["days"], zones, painted, years, complete, first, end)
    zone_docs = [{"code": z, "name": src["zones"][z]["name"], "coastal": not land[k],
                  "cells": cells.get(z, []) if land[k] else coast.get(z, [])} for k, z in enumerate(zones)]
    unplaced = [k for k, zd in enumerate(zone_docs) if not zd["cells"]]
    print(f"    {sum(land)} land zones, {len(zones) - sum(land)} coastal; without a hex: "
          f"{', '.join(zone_docs[k]['code'] for k in unplaced) or 'none'}")
    manifest = read_manifest(SOURCE)
    retrieved = max((m["retrieved"] for m in manifest.values()), default="")[:10]
    write_web(FILE, {
        "version": VERSION, "sources": [SOURCE], "vintage": vintage(payload["vintage"]),
        "years": years, "partial": partial, "default_year": max(complete) if complete else years[-1],
        "phenomena": phenomena(src), "coastal_group": COASTAL_GROUP,
        "zones": zone_docs, "unplaced": unplaced,
        "counts": counts, "spain": spain, "domain": domain,
        "top_days": top_days(src["days"], zones, painted, years, first, end),
        "gaps": src["gaps"], "note": LENS_NOTE, "rules": rules(src, retrieved), "retrieved": retrieved,
    })


def _leaks(web_dir: Path) -> list[str]:
    """Files that hold the value of AEMET_API_KEY (when it is set): the raw manifests and the web file."""
    key = os.environ.get(SRC.KEY_ENV, "").strip()
    if not key:
        return []
    files = list((RAW / SOURCE).glob("*.json")) + list((RAW / SOURCE / "archivo").glob("*.json")) + \
        list(Path(web_dir).glob("avisos*.json"))
    return [f.name for f in files if key.encode() in f.read_bytes()]


def check(web_dir) -> list[tuple[str, str]]:
    """Counts consistent (red within orange-or-red, at most the days of the year, «todos» at least each group), years
    contiguous, every land zone named, the DANA's red day of 774602 on 29-10-2024 in the interim, and no API key in
    the files. NOTEs for the zones with no hex and the archive's gaps."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the warnings lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    out, bad = [], []
    years = doc["years"]
    if years != list(range(years[0], years[-1] + 1)):
        bad.append("years are not contiguous")
    n = len(doc["zones"])
    if off := sorted(g for g, by_year in doc["counts"].items() if sorted(by_year) != sorted(map(str, years))):
        return out + [("FAIL", f"{FILE}: counts of {', '.join(off)} are not by the file's years {years}")]
    for y in years:
        a, b = (date.fromisoformat(d) for d in doc["partial"].get(str(y), [f"{y}-01-01", f"{y}-12-31"]))
        span = (b - a).days + 1
        for gid, by_year in doc["counts"].items():
            row = by_year[str(y)]
            if len(row) != n:
                bad.append(f"{gid} {y}: {len(row)} rows for {n} zones")
                continue
            if any(o < r or o > span or r < 0 for o, r in row):
                bad.append(f"{gid} {y}: a zone with red over orange-or-red, or more days than {span}")
        for gid in doc["counts"]:
            if gid == "todos":
                continue
            if any(t[0] < g[0] or t[1] < g[1] for t, g in zip(doc["counts"]["todos"][str(y)], doc["counts"][gid][str(y)])):
                bad.append(f"{y}: «todos» below {gid} in a zone")
    if nameless := [z["code"] for z in doc["zones"] if not z["coastal"] and not z["name"]]:
        bad.append(f"land zones without a name: {nameless[:5]}")
    for gid, by_lv in doc.get("domain", {}).items():
        for lv, (lo, hi) in by_lv.items():
            painted = [v[LEVEL_COL[lv]] for k, z in enumerate(doc["zones"]) for row in doc["counts"].get(gid, {}).values()
                       for v in [row[k]] if (gid == doc.get("coastal_group")) == z["coastal"]]
            if hi <= 1 < max(painted, default=0):
                bad.append(f"the {gid} {lv} key tops at {hi} day while a zone has {max(painted)}")
    try:
        src = load_interim(SOURCE)
    except FileNotFoundError:
        src = None
    if src is None:
        out.append(("NOTE", f"{FILE}: no {SOURCE} interim; the DANA anchor not checked"))
    else:
        zone, phen, day = ANCHOR
        if day.toordinal() not in src["days"].get(zone, {}).get(phen, {}).get("r", []):
            bad.append(f"zone {zone} has no red {phen} day on {day} (the DANA)")
        if lost := unpainted(src):
            bad.append(f"days no chip paints: {lost[:5]}")
    if leaks := _leaks(web_dir):
        bad.append(f"the value of {SRC.KEY_ENV} is in {', '.join(leaks)}")
    for k in doc["unplaced"]:
        z = doc["zones"][k]
        out.append(("NOTE", f"{FILE}: zone {z['code']} ({z['name']}) has no hex; the panel lists it"))
    for g in doc["gaps"]:
        out.append(("NOTE", f"{FILE}: no issuance from {g['from']} to {g['to']} ({g['hours']} h)"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad[:8]))]
    land = sum(not z["coastal"] for z in doc["zones"])
    return out + [("PASS", f"{FILE}: {land} land and {n - land} coastal zones, {years[0]}–{years[-1]}, "
                           f"{len(doc['counts'])} phenomenon groups, red ≤ orange-or-red ≤ days, «todos» ≥ each")]
