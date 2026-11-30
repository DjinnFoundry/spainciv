"""Road traffic (`traffic.json`): the average daily traffic (IMD) of 2024 on the state road network and Navarra's main
roads, on hexes and hex links (DECISIONS E166, E167).

* **Stretches**: the Ministry's Mapa de Tráfico (mapa_trafico) and Navarra's counts (aforos_navarra), without the
  Navarra stretches of a road the state map already has there (the AP-68). A stretch with no count stays null.
* **Cells and links of a stretch**: its line projected and snapped to hex links by the rule of the map's roads layer
  (infrastructure.line_links: sampled every SAMPLE_KM, a link with no land end or a foreign end left out). Its cells
  are the land ends of its links; a part too short for a link marks the land hexes its points fall in, and a stretch
  that only crosses hexes the map draws as sea or as a neighbouring country (a coast or border road) the nearest
  Spanish land hex within COAST_RINGS.
* **Hex value**: the highest IMD (total, or heavy vehicles) of the stretches in the hex, not a mean: a mean of an
  autovía and a side road is no road's traffic. Hexes with no stretch are null.
* **Links**: each link keeps the stretch with the highest total IMD and the one with the most heavy vehicles, which
  the browser draws in four width bands; a link with only uncounted stretches is drawn as "no count".
* **Odd heavy shares** (`odd_heavy`): a station whose heavy share is more than ODD_HEAVY times that of the stations on
  either side of it on the same road, as the A-7's MA-49-2 in Málaga (50 % against 9 % and 4 %). The number stays as
  the source gives it; the tooltip says so and the commerce advisor's list leaves the stretch out.
* **Totals** (the commerce advisor): the state network's length as the Ministry gives it, and its km and vehicle-km
  of 2024, Σ IMD × km × DAYS: our sum, of the form the Ministry uses for its accident rates (longitud × IMD × 365,
  Criterios técnicos §5.7) with the 366 days of 2024.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, write_web
from ..countries import active
from .cities import nearest_land
from .infrastructure import SAMPLE_KM, line_links
from .lenses import percentile_domain

REQUIRES = ["_world", "mapa_trafico", "aforos_navarra", "world.json"]
PRODUCES = ["traffic.json"]
COUNTRIES = ("es",)

YEAR = 2024
DAYS = 366  # 2024 is a leap year
STATE_KM = 26524.524  # the Ministry's length of the Red de Carreteras del Estado at 31 December 2024 (api/Summary)
STATE_KM_TOLERANCE = 0.01  # check: the stretches' km may differ from STATE_KM by this share
STATE_SHARE, STATE_HEAVY_SHARE = 53, 65.5  # % of Spain's road traffic and heavy traffic on that network (api/Summary)
ALL_ROADS_KM = 165756  # every road in Spain at 31 December 2024 (api/Summary)
# Land with no state roads and no open 2024 stretch counts: País Vasco (Álava, Gipuzkoa, Bizkaia), Illes Balears and
# Canarias (Las Palmas, Santa Cruz de Tenerife), by INE province code.
OUT_PROVINCES = {"01", "20", "48", "07", "35", "38"}
RAMP_TOTAL = ["#fcfdbf", "#fdb67e", "#f6705c", "#c63c73", "#7c2382", "#2c115f"]
RAMP_HEAVY = ["#f7f4d9", "#e8d38e", "#cf9e4a", "#a8662a", "#713b1c", "#3d1f10"]
SOURCES = ["mapa_trafico", "aforos_navarra"]
COAST_RINGS = 1  # a stretch whose hexes are all sea or abroad marks the nearest Spanish land hex this close
ODD_HEAVY = 3  # a station's heavy share above this many times both neighbours' is flagged (DECISIONS E166)
# The columns of a stretch in traffic.json (docs/DATA_CONTRACTS.md; web/js/ext/traffic/model.js reads the same).
ROAD, PROV, PK_A, PK_B, KM, IMD, HEAVY, STATION, STYPE, SRC = range(10)


# ------------------------------------------------------------------ stretches


def merge(rce: dict, nav: dict) -> tuple[list[dict], int]:
    """The state stretches then Navarra's; Navarra's stretches of a road that the state map has in Navarra are dropped
    (their count)."""
    state_roads = {s["road"] for s in rce["segments"] if s["prov"] == "Navarra"}
    kept = [s for s in nav["segments"] if s["road"] not in state_roads]
    return list(rce["segments"]) + kept, len(nav["segments"]) - len(kept)


def odd_heavy(rows: list[list]) -> list[list[int]]:
    """[stretch, a stretch of the station before, one of the station after] for each counted stretch whose station's
    heavy share is more than ODD_HEAVY times that of the stations on either side of it on the same road and network,
    in pk order. Stretches in a row with the same station are one station."""
    by_road = defaultdict(list)
    for k, s in enumerate(rows):
        if s[IMD] is not None:
            by_road[(s[ROAD], s[SRC])].append(k)
    out = []
    for ks in by_road.values():
        ks.sort(key=lambda k: (min(rows[k][PK_A], rows[k][PK_B]), k))
        runs = []
        for k in ks:
            if runs and rows[runs[-1][-1]][STATION] == rows[k][STATION]:
                runs[-1].append(k)
            else:
                runs.append([k])
        share = lambda run: rows[run[0]][HEAVY] / rows[run[0]][IMD]
        for before, run, after in zip(runs, runs[1:], runs[2:]):
            if share(run) > ODD_HEAVY * max(share(before), share(after)):
                out += [[k, before[-1], after[0]] for k in run]
    return sorted(out)


def stretch_cells(grid: HexGrid, proj, owner: list[int], line: list) -> tuple[list[int], list[tuple[int, int]]]:
    """(cells, links) of a stretch's lon/lat line parts: the links of the roads layer's rule, in order and without
    repeats, and the land cells at their ends; a part too short for a link gives the land cells of its points, and a
    stretch with no land cell at all the nearest land cell within COAST_RINGS of its first point."""
    cells, links = {}, {}
    for part in line:
        found = list(line_links(grid, proj, owner, [part]))
        for a, b in found:
            links[(a, b)] = True
            for c in (a, b):
                if owner[c] >= 0:
                    cells[c] = True
        if not found:
            for lon, lat in part:
                c = grid.cell_at(*proj(lon, lat))
                if c >= 0 and owner[c] >= 0:
                    cells[c] = True
    if not cells and line and line[0]:  # a coast or border stretch: only hexes the map draws as sea or abroad
        x, y = proj(*line[0][0])
        c = grid.cell_at(x, y)
        if c >= 0 and (land := nearest_land(grid, owner, c, x, y, -1, COAST_RINGS)) >= 0:
            cells[land] = True
    if links:  # keep the cells in the order the line runs
        order = [c for a, b in links for c in (a, b) if c in cells]
        cells = dict.fromkeys(order) | cells
    return list(cells), list(links)


def _rank(v):
    return -1 if v is None else v


def layers(grid: HexGrid, proj, owner: list[int], segs: list[dict]) -> dict:
    """Per cell: the stretches busiest first, the highest total and heavy IMD; per link: [a, b, the stretch with the
    highest total, the one with the most heavy vehicles]; and the stretches that mark no cell."""
    by_cell, by_link = defaultdict(list), defaultdict(list)
    unplaced = []
    for k, s in enumerate(segs):
        cells, links = stretch_cells(grid, proj, owner, s["line"])
        if not cells:
            unplaced.append(k)
        for c in cells:
            by_cell[c].append(k)
        for ab in links:
            by_link[ab].append(k)
    n = grid.size
    cells, total, heavy = [None] * n, [None] * n, [None] * n
    for c, ks in by_cell.items():
        ks = sorted(set(ks), key=lambda k: (-_rank(segs[k]["imd"]), k))
        cells[c] = ks
        vals = [segs[k]["imd"] for k in ks if segs[k]["imd"] is not None]
        hv = [segs[k]["heavy"] for k in ks if segs[k]["heavy"] is not None]
        total[c], heavy[c] = (max(vals) if vals else None), (max(hv) if hv else None)
    best = lambda ks, key: max(ks, key=lambda k: (_rank(segs[k][key]), -k))
    out_links = [[a, b, best(ks, "imd"), best(ks, "heavy")] for (a, b), ks in sorted(by_link.items())]
    return {"cells": cells, "total": total, "heavy": heavy, "links": out_links, "unplaced": unplaced}


def out_cells(owner: list[int], states: list[str]) -> list[int]:
    """Land cells of the provinces with no state roads (OUT_PROVINCES): their tooltip says so, after the stretches of
    a neighbouring province that may cross them."""
    return [i for i, o in enumerate(owner) if o >= 0 and states[o] in OUT_PROVINCES]


def totals(segs: list[dict]) -> dict:
    """The state network's length (the Ministry's), the km of its stretches, its vehicle-km and heavy vehicle-km in
    YEAR (Σ IMD × km × DAYS), and the counts."""
    state = [s for s in segs if s["src"] == 0]
    counted = [s for s in state if s["imd"] is not None]
    return {"network_km": STATE_KM, "km": round(sum(s["km"] for s in state), 1),
            "veh_km": sum(s["imd"] * s["km"] * DAYS for s in counted),
            "heavy_veh_km": sum((s["heavy"] or 0) * s["km"] * DAYS for s in counted),
            "segments": len(state), "null_segments": len(state) - len(counted),
            "navarra": len(segs) - len(state), "navarra_km": round(sum(s["km"] for s in segs if s["src"] == 1), 1)}


# ------------------------------------------------------------------ texts


def unplaced_text(segs: list[dict], unplaced: list[int]) -> Text | None:
    """The stretches with no line, by road: «28 tramos, todos de la A-43 (171 km), no traen trazado…»."""
    if not unplaced:
        return None
    roads = Counter(segs[k]["road"] for k in unplaced)
    km = defaultdict(float)
    for k in unplaced:
        km[segs[k]["road"]] += segs[k]["km"]
    n = len(unplaced)
    if len(roads) == 1:
        (road, _), = roads.items()
        return tr(f"{n} tramos, todos de la {road} ({round(km[road])} km), no traen trazado en la capa del Ministerio y "
                  "no se dibujan.",
                  f"{n} stretches, all of the {road} ({round(km[road])} km), have no line in the Ministry's layer and are "
                  "not drawn.")
    listed = ", ".join(f"{r} ({c})" for r, c in roads.most_common())
    return tr(f"{n} tramos no traen trazado en la capa del Ministerio y no se dibujan: {listed}.",
              f"{n} stretches have no line in the Ministry's layer and are not drawn: {listed}.")


def texts(unplaced: Text | None) -> dict:
    imd = tr(
        f"IMD: vehículos de un día medio de {YEAR}, en los dos sentidos; pesados, los de más de 6 m (en Navarra, los "
        "que ella cuenta como tales). Las estaciones permanentes cuentan todos los días y las de peaje dan los datos "
        "diarios de la concesionaria; las semipermanentes, primarias y secundarias cuentan parte del año y se "
        "completan con una permanente afín; las de cobertura cuentan 2 días y sus pesados se estiman con una estación "
        "fija afín (Criterios técnicos del Mapa de Tráfico, §4 y §5.2).",
        f"IMD: vehicles on an average day of {YEAR}, both directions; heavy vehicles are those over 6 m (in "
        "Navarre, those it counts as such). Permanent stations count every day and toll stations give the concession "
        "company's daily figures; semi-permanent, primary and secondary stations count part of the year and are "
        "completed from a similar permanent one; coverage stations count 2 days and their heavy share is borrowed "
        "from a similar fixed station (Criterios técnicos del Mapa de Tráfico, §4 and §5.2).")
    note = tr(
        "Cada hexágono toma su tramo más cargado, no la media. Las líneas van en cuatro grosores, con cortes en 5.000, "
        "20.000 y 50.000 vehículos al día (1.000, 3.000 y 8.000 pesados); a trazos grises, los tramos sin aforo. La "
        "red del Estado ({km} de los {all} km de carreteras) lleva el {share} % del tráfico y el {heavy} % del pesado "
        f"(Ministerio, {YEAR}): un hexágono sin color puede tener carreteras autonómicas o locales. En Navarra, su red "
        "foral principal. Fuera: País Vasco, Baleares y Canarias, sin carreteras del Estado ni aforos abiertos por "
        "tramo.",
        "Each hex takes its busiest stretch, not the mean. The lines come in four widths, with cuts at 5,000, 20,000 "
        "and 50,000 vehicles a day (1,000, 3,000 and 8,000 heavy ones); dashed grey, stretches without a count. The "
        "state network ({km} of Spain's {all} km of roads) carries {share}% of the traffic and {heavy}% of the heavy "
        f"traffic (the Ministry, {YEAR}): a hex without colour may have regional or local roads. In Navarre, its "
        "main foral network. Left out: the Basque Country, the Balearic and Canary Islands, with no state roads and "
        "no open stretch counts.",
    ).format(km=round(STATE_KM), all=ALL_ROADS_KM, share=STATE_SHARE, heavy=STATE_HEAVY_SHARE)
    note = imd + " " + note + (" " + unplaced if unplaced else "")
    common = {"null_label": tr("Sin carretera aforada de las redes incluidas", "No counted road of the networks included"),
              "out_label": tr("País Vasco, Baleares y Canarias: sin carreteras del Estado ni aforos abiertos por tramo",
                              "Basque Country, Balearic and Canary Islands: no state roads and no open stretch counts"),
              "note": note}
    lenses = {
        "road_traffic": {
            "unit": tr("vehículos al día", "vehicles a day"),
            "description": tr(
                f"Vehículos al día en {YEAR} (IMD) en el tramo más cargado de cada hexágono, en la red del Estado o "
                "en la red principal de Navarra.",
                f"Vehicles a day in {YEAR} (IMD) on each hex's busiest stretch, on the state network or Navarre's "
                "main network."),
            **common},
        "road_trucks": {
            "unit": tr("vehículos pesados al día", "heavy vehicles a day"),
            "description": tr(
                f"Vehículos pesados al día en {YEAR} en el tramo con más pesados de cada hexágono, en la red del "
                "Estado o en la red principal de Navarra.",
                f"Heavy vehicles a day in {YEAR} on each hex's stretch with the most of them, on the state network "
                "or Navarre's main network."),
            **common},
    }
    vintage = tr(f"Mapa de Tráfico {YEAR} (Ministerio de Transportes) y aforos de Navarra {YEAR}",
                 f"Traffic Map {YEAR} (Ministry of Transport) and Navarre's {YEAR} counts")
    return {"lenses": lenses, "vintage": vintage}


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    rce, nav = load_interim("mapa_trafico"), load_interim("aforos_navarra")
    segs, dropped = merge(rce, nav)
    lay = layers(grid, proj, owner, segs)
    tot = totals(segs)
    updated = {"mapa_trafico": rce["updated"], "aforos_navarra": nav["updated"]}
    tx = texts(unplaced_text(segs, lay["unplaced"]))
    provinces = sorted({s["prov"] for s in segs})
    rows = [[s["road"], provinces.index(s["prov"]), s["pk"][0], s["pk"][1], s["km"], s["imd"], s["heavy"],
             s["station"], s["stype"], s["src"]] for s in segs]
    odd = odd_heavy(rows)
    valued = {i for i, v in enumerate(lay["total"]) if v is not None}
    land_vals = lambda vals: [v for i, v in enumerate(vals) if owner[i] >= 0]
    lenses = {}
    for lid, key, ramp in (("road_traffic", "total", RAMP_TOTAL), ("road_trucks", "heavy", RAMP_HEAVY)):
        lenses[lid] = {"format": "int", "scale": "log", "domain": percentile_domain(land_vals(lay[key]), True),
                       "ramp": ramp, "higher_is": "neutral", **tx["lenses"][lid], "values": lay[key]}
    doc = {
        "version": 1, "year": YEAR, "vintage": tx["vintage"], "sources": SOURCES, "updated": updated,
        "provinces": provinces,
        "segments": rows,
        "odd_heavy": odd,
        "links": lay["links"],
        "cells": lay["cells"],
        "lenses": lenses,
        "out_cells": out_cells(owner, world["states"]),
        "totals": tot,
    }
    write_web("traffic.json", doc)
    land = sum(1 for o in owner if o >= 0)
    print(f"    {len(segs)} stretches ({tot['segments']} state, {tot['navarra']} Navarra after dropping {dropped}), "
          f"{len(segs) - len(lay['unplaced'])} placed; {len(odd)} with an odd heavy share; {len(lay['links'])} links; {len(valued)}/{land} land hexes with a value; "
          f"state network {tot['km']:,.1f} km, {tot['veh_km'] / 1e9:,.1f} bn vehicle-km, "
          f"{tot['heavy_veh_km'] / tot['veh_km']:.1%} heavy")


# ------------------------------------------------------------------ check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "traffic.json"
    if not path.exists():
        return [("NOTE", "traffic.json not built (optional; run: build spain_traffic --country es)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in ("version", "segments", "links", "cells", "lenses", "totals") if k not in doc]
    if missing:
        return [("FAIL", f"traffic.json lacks {missing}")]
    wpath = Path(web_dir) / "world.json"
    if not wpath.exists():
        return [("NOTE", "traffic.json: world.json unavailable, cell checks skipped")]
    world = json.loads(wpath.read_text(encoding="utf-8"))
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    n, segs, out = grid.size, doc["segments"], []
    ns = len(segs)
    lenses = doc["lenses"]
    arrays = {"cells": doc["cells"], **{f"lenses.{k}.values": lenses.get(k, {}).get("values") or []
                                        for k in ("road_traffic", "road_trucks")}}
    for key, arr in arrays.items():
        if len(arr) != n:
            out.append(("FAIL", f"traffic.json {key} has {len(arr)} cells, the grid {n}"))
    if out:
        return out

    is_int = lambda v, least: isinstance(v, int) and not isinstance(v, bool) and v >= least
    bad = [k for k, s in enumerate(segs)
           if not ((s[IMD] is None and s[HEAVY] is None) or (is_int(s[IMD], 1) and is_int(s[HEAVY], 0)))]
    if bad:
        out.append(("FAIL", f"traffic.json: {len(bad)} stretches whose IMD is not a positive count with a heavy count "
                            f"of 0 or more, or null with null, e.g. {segs[bad[0]][:STATION]}"))
        return out
    over = [k for k, s in enumerate(segs) if s[IMD] is not None and s[HEAVY] > s[IMD]]
    if over:
        out.append(("FAIL", f"traffic.json: {len(over)} stretches with more heavy vehicles than vehicles"))
    neg = [k for k, s in enumerate(segs) if not (isinstance(s[KM], (int, float)) and s[KM] >= 0)]
    if neg:
        out.append(("FAIL", f"traffic.json: {len(neg)} stretches with a negative length"))

    def bad_link(link):
        a, b, st, sh = link
        if not (isinstance(a, int) and isinstance(b, int) and 0 <= a < b < n):
            return "order/range"
        if b not in grid.neighbours(a):
            return "not neighbours"
        if owner[a] == -2 or owner[b] == -2 or (owner[a] < 0 and owner[b] < 0):
            return "no land end or a foreign end"
        if not all(isinstance(k, int) and 0 <= k < ns for k in (st, sh)):
            return "stretch out of range"
        return None

    probs = [(l, why) for l in doc["links"] if (why := bad_link(l))]
    if probs:
        out.append(("FAIL", f"traffic.json links: {len(probs)} bad links, e.g. {probs[:2]}"))
    cells = doc["cells"]
    off = [i for i, ks in enumerate(cells) if ks is not None and not all(isinstance(k, int) and 0 <= k < ns for k in ks)]
    if off:
        out.append(("FAIL", f"traffic.json: {len(off)} cells with a stretch index out of range, e.g. cell {off[0]}"))
    else:
        for lid, col in (("road_traffic", IMD), ("road_trucks", HEAVY)):
            vals = lenses[lid]["values"]
            wrong = []
            for i, v in enumerate(vals):
                found = [segs[k][col] for k in cells[i] or [] if segs[k][col] is not None]
                want = max(found) if found and owner[i] >= 0 else None
                if v != want:
                    wrong.append(i)
            if wrong:
                out.append(("FAIL", f"traffic.json {lid}: {len(wrong)} hexes whose value is not the highest of their "
                                    f"stretches on land, e.g. cell {wrong[0]}"))
    odd = odd_heavy(segs)
    if doc.get("odd_heavy") != odd:
        out.append(("FAIL", f"traffic.json odd_heavy is not the stretches whose station's heavy share is over "
                            f"{ODD_HEAVY}× both neighbours' ({len(odd)} expected)"))
    km = doc["totals"].get("km") or 0
    if abs(km - STATE_KM) > STATE_KM_TOLERANCE * STATE_KM:
        out.append(("FAIL", f"traffic.json: the state stretches add up to {km:,.1f} km, the Ministry's network is "
                            f"{STATE_KM:,.1f} km"))
    if doc["totals"].get("network_km") != STATE_KM:
        out.append(("FAIL", f"traffic.json totals.network_km is not the Ministry's {STATE_KM} km"))
    if not any(lv == "FAIL" for lv, _ in out):
        out.append(("PASS", f"traffic.json: {ns} stretches, {len(doc['links'])} links, {km:,.1f} km of state network"))
    land = sum(1 for o in owner if o >= 0)
    covered = sum(1 for v in lenses["road_traffic"]["values"] if v is not None)
    out.append(("NOTE", f"traffic.json: {covered} of {land} land hexes ({covered / land:.0%}) with a counted road"))
    nulls = [s for s in segs if s[IMD] is None]
    prov = lambda s: doc["provinces"][s[PROV]] if doc.get("provinces") else s[PROV]
    out.append(("NOTE", f"traffic.json: {len(nulls)} stretches without a count, e.g. "
                        f"{[(s[ROAD], prov(s)) for s in nulls[:4]]}"))
    stations = {}
    for k, before, after in odd:
        s, b, a = segs[k], segs[before], segs[after]
        stations[s[STATION]] = (f"{s[ROAD]} {s[STATION]} {s[HEAVY] / s[IMD]:.0%} against {b[HEAVY] / b[IMD]:.0%} and "
                                f"{a[HEAVY] / a[IMD]:.0%}")
    if stations:
        out.append(("NOTE", f"traffic.json: {len(stations)} stations whose heavy share is over {ODD_HEAVY}× both "
                            f"neighbours' on their road (flagged, kept as the source gives them): "
                            f"{'; '.join(stations.values())}"))
    out.append(("NOTE", f"traffic.json is {path.stat().st_size / 1e3:.0f} kB (loaded when a traffic lens opens)"))
    return out
