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
* **Totals** (the commerce advisor): the state network's km and vehicle-km of 2024, Σ IMD × km × DAYS, the same
  arithmetic as the viewer's own vehicle-km.
"""

from __future__ import annotations

import json
from collections import defaultdict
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

# The classes of road as the sources name them, in English.
CLASS_EN = {
    "Autopista de peaje": "Toll motorway",
    "Autovía": "Autovía (toll-free dual carriageway)",
    "Convencional": "Single carriageway road",
    "Multicarril": "Multi-lane road",
    "Autopista libre": "Toll-free motorway",
    "Autopista libre de peaje para movimientos internos": "Motorway toll-free for internal trips",
    "Autopista con peaje bonificado": "Motorway with discounted tolls",
    "Autopistas": "Motorway",
    "Autovías": "Autovía (toll-free dual carriageway)",
    "Vías desdobladas": "Dualled road",
    "Carreteras de altas prestaciones": "High-capacity road",
    "Interés General": "Road of general interest",
}


def class_text(name: str, src: int) -> Text:
    """A class name in both languages; Navarra's say they are the foral network's."""
    if src == 0:
        return tr(name, CLASS_EN[name])
    return tr(f"{name} (red foral de Navarra)", f"{CLASS_EN[name]} (Navarre's network)")


# ------------------------------------------------------------------ stretches


def merge(rce: dict, nav: dict) -> tuple[list[dict], list[str], int]:
    """The state stretches then Navarra's, with one list of class names; Navarra's stretches of a road that the state
    map has in Navarra are dropped (their count)."""
    state_roads = {s["road"] for s in rce["segments"] if s["prov"] == "Navarra"}
    off = len(rce["classes"])
    kept = [s for s in nav["segments"] if s["road"] not in state_roads]
    segs = list(rce["segments"]) + [{**s, "cls": s["cls"] + off} for s in kept]
    return segs, list(rce["classes"]) + list(nav["classes"]), len(nav["segments"]) - len(kept)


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
    highest total, the one with the most heavy vehicles]."""
    by_cell, by_link = defaultdict(list), defaultdict(list)
    placed = 0
    for k, s in enumerate(segs):
        cells, links = stretch_cells(grid, proj, owner, s["line"])
        placed += bool(cells)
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
    return {"cells": cells, "total": total, "heavy": heavy, "links": out_links, "placed": placed}


def out_cells(owner: list[int], states: list[str], valued: set[int]) -> list[int]:
    """Land cells of the provinces with no state roads (OUT_PROVINCES) that have no value of their own."""
    return [i for i, o in enumerate(owner) if o >= 0 and states[o] in OUT_PROVINCES and i not in valued]


def totals(segs: list[dict]) -> dict:
    """The state network's km, vehicle-km and heavy vehicle-km in YEAR (Σ IMD × km × DAYS), and the counts."""
    state = [s for s in segs if s["src"] == 0]
    counted = [s for s in state if s["imd"] is not None]
    return {"km": round(sum(s["km"] for s in state), 1),
            "veh_km": sum(s["imd"] * s["km"] * DAYS for s in counted),
            "heavy_veh_km": sum((s["heavy"] or 0) * s["km"] * DAYS for s in counted),
            "segments": len(state), "null_segments": len(state) - len(counted),
            "navarra": len(segs) - len(state), "navarra_km": round(sum(s["km"] for s in segs if s["src"] == 1), 1)}


# ------------------------------------------------------------------ texts


def texts(tot: dict, dropped: int, placed: int, n: int, updated: dict) -> dict:
    net = tr(
        f"La Red de Carreteras del Estado ({{km}} km, Mapa de Tráfico {YEAR} del Ministerio de Transportes) y, en "
        "Navarra, cuyas carreteras son forales, sus autopistas, autovías, vías desdobladas, carreteras de altas "
        "prestaciones y de interés general (Gobierno de Navarra), la red que hace allí el papel de la del Estado; se "
        "quitan {dropped} tramos navarros de la AP-68, que ya está en el mapa del Estado. El País Vasco, Baleares y "
        "Canarias no tienen carreteras del Estado ni aforos abiertos por tramo de {year}, y quedan fuera.",
        f"The Red de Carreteras del Estado ({{km}} km, the Ministry of Transport's {YEAR} Traffic Map) and, in "
        "Navarre, whose roads are its own, its motorways, autovías, dualled roads, high-capacity roads and roads of "
        "general interest (Gobierno de Navarra), the network that plays the State's role there; {dropped} Navarre "
        "stretches of the AP-68, already on the state map, are left out. The Basque Country, the Balearic and Canary "
        "Islands have no state roads and no open stretch counts for {year}, and are left out.",
    ).format(km=round(tot["km"]), dropped=dropped, year=YEAR)
    rules = {
        "network": net,
        "imd": tr(
            "IMD: los vehículos que pasan por un tramo en un día medio del año, sumando los dos sentidos; pesados, los "
            "de más de 6 m. Cada tramo toma la cifra de su estación de aforo: las permanentes cuentan todos los días, "
            "las de cobertura dos días al año y el resto se estima con una permanente afín (Criterios técnicos del "
            "Mapa de Tráfico, §4).",
            "IMD (average daily traffic): the vehicles that pass a stretch on an average day of the year, both "
            "directions together; heavy vehicles are those over 6 m. Each stretch takes the figure of its counting "
            "station: permanent stations count every day, coverage stations two days a year, and the rest are "
            "estimated from a similar permanent one (Criterios técnicos del Mapa de Tráfico, §4)."),
        "cells": tr(
            f"Cada tramo se muestrea cada {SAMPLE_KM:g} km y se ajusta a enlaces entre hexágonos, como las carreteras "
            "del mapa; marca los hexágonos de tierra de sus enlaces, o, si es más corto que un enlace, el hexágono en "
            "que cae. Un hexágono toma la IMD más alta de sus tramos, no la media.",
            f"Each stretch is sampled every {SAMPLE_KM:g} km and snapped to links between hexes, like the map's "
            "roads; it marks the land hexes of its links, or, when shorter than a link, the hex it falls in. A hex "
            "takes the highest IMD of its stretches, not the mean."),
        "links": tr(
            "Cada enlace se dibuja con el tramo más cargado que pasa por él, en cuatro grosores; los enlaces con "
            "solo tramos sin aforo van en gris discontinuo.",
            "Each link is drawn with the busiest stretch on it, in four widths; links with only uncounted stretches "
            "are dashed grey."),
    }
    attribution = tr(
        "Origen de los datos: Ministerio de Transportes y Movilidad Sostenible (capas del {mt}). Información "
        "geográfica propiedad del Gobierno de Navarra (CC BY 4.0, {nav}).",
        "Origen de los datos: Ministerio de Transportes y Movilidad Sostenible (layers of {mt}). Información "
        "geográfica propiedad del Gobierno de Navarra (CC BY 4.0, {nav}).",
    ).format(mt=updated["mapa_trafico"], nav=updated["aforos_navarra"])
    share = tr(
        "La red del Estado mide {km} km de los {all} km de carreteras de España y lleva el {share} % del tráfico y el "
        "{heavy} % del tráfico pesado (cifras del Ministerio para {year}): un hexágono sin color puede tener "
        "carreteras autonómicas o locales, que no están aquí.",
        "The state network is {km} km of Spain's {all} km of roads and carries {share}% of its traffic and {heavy}% "
        "of its heavy traffic (the Ministry's figures for {year}): a hex without colour can still have regional or "
        "local roads, which are not here.",
    ).format(km=round(STATE_KM), all=ALL_ROADS_KM, share=STATE_SHARE, heavy=STATE_HEAVY_SHARE, year=YEAR)
    placed_note = tr(
        " {n} tramos no traen trazado en la capa del Ministerio y no se dibujan.",
        " {n} stretches have no line in the Ministry's layer and are not drawn.",
    ).format(n=n - placed) if n > placed else ""
    note = rules["imd"] + " " + tr(
        "El mapa toma el tramo más cargado de cada hexágono, no la media: la media de una autovía y una carretera "
        "secundaria no es el tráfico de ninguna de las dos. ",
        "The map takes the busiest stretch of each hex, not the mean: a mean of an autovía and a side road is "
        "neither road's traffic. ") + share + placed_note + " " + net + " " + attribution
    common = {"null_label": tr("Sin carretera aforada de las redes incluidas", "No counted road of the networks included"),
              "out_label": tr("País Vasco, Baleares y Canarias: sin carreteras del Estado ni aforos abiertos por tramo",
                              "Basque Country, Balearic and Canary Islands: no state roads and no open stretch counts"),
              "note": note}
    lenses = {
        "road_traffic": {
            "unit": tr("vehículos al día", "vehicles a day"),
            "description": tr(
                f"Intensidad media diaria (IMD) de {YEAR} del tramo más cargado de la red del Estado, o de la red "
                "principal de Navarra, que cruza cada hexágono: los vehículos de un día medio del año.",
                f"Average daily traffic (IMD) in {YEAR} of the busiest stretch of the state network, or of Navarre's "
                "main network, that crosses each hex: the vehicles of an average day of the year."),
            **common},
        "road_trucks": {
            "unit": tr("vehículos pesados al día", "heavy vehicles a day"),
            "description": tr(
                f"Vehículos pesados (de más de 6 m: camiones, autobuses) de un día medio de {YEAR} en el tramo con más "
                "pesados de la red del Estado, o de la red principal de Navarra, que cruza cada hexágono.",
                f"Heavy vehicles (over 6 m: lorries, buses) on an average day of {YEAR} on the stretch with the most "
                "of them of the state network, or of Navarre's main network, that crosses each hex."),
            **common},
    }
    vintage = tr(f"Mapa de Tráfico {YEAR} (Ministerio de Transportes) y aforos de Navarra {YEAR}",
                 f"Traffic Map {YEAR} (Ministry of Transport) and Navarre's {YEAR} counts")
    return {"rules": rules, "lenses": lenses, "vintage": vintage}


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    rce, nav = load_interim("mapa_trafico"), load_interim("aforos_navarra")
    segs, classes, dropped = merge(rce, nav)
    lay = layers(grid, proj, owner, segs)
    tot = totals(segs)
    updated = {"mapa_trafico": rce["updated"], "aforos_navarra": nav["updated"]}
    tx = texts(tot, dropped, lay["placed"], len(segs), updated)
    provinces = sorted({s["prov"] for s in segs})
    src_of_class = {k: (0 if k < len(rce["classes"]) else 1) for k in range(len(classes))}
    rows = [[s["road"], provinces.index(s["prov"]), s["pk"][0], s["pk"][1], s["km"], s["cls"], s["imd"], s["heavy"],
             s["station"], s["stype"], s["src"]] for s in segs]
    valued = {i for i, v in enumerate(lay["total"]) if v is not None}
    land_vals = lambda vals: [v for i, v in enumerate(vals) if owner[i] >= 0]
    lenses = {}
    for lid, key, ramp in (("road_traffic", "total", RAMP_TOTAL), ("road_trucks", "heavy", RAMP_HEAVY)):
        lenses[lid] = {"format": "int", "scale": "log", "domain": percentile_domain(land_vals(lay[key]), True),
                       "ramp": ramp, "higher_is": "neutral", **tx["lenses"][lid], "values": lay[key]}
    doc = {
        "version": 1, "year": YEAR, "vintage": tx["vintage"], "sources": SOURCES, "updated": updated,
        "rules": tx["rules"],
        "classes": [class_text(c, src_of_class[k]) for k, c in enumerate(classes)],
        "provinces": provinces,
        "segments": rows,
        "links": lay["links"],
        "cells": lay["cells"],
        "lenses": lenses,
        "out_cells": out_cells(owner, world["states"], valued),
        "totals": tot,
    }
    write_web("traffic.json", doc)
    land = sum(1 for o in owner if o >= 0)
    print(f"    {len(segs)} stretches ({tot['segments']} state, {tot['navarra']} Navarra after dropping {dropped}), "
          f"{lay['placed']} placed; {len(lay['links'])} links; {len(valued)}/{land} land hexes with a value; "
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
    bad = [k for k, s in enumerate(segs) if not ((s[6] is None and s[7] is None) or (is_int(s[6], 1) and is_int(s[7], 0)))]
    if bad:
        out.append(("FAIL", f"traffic.json: {len(bad)} stretches whose IMD is not a positive count with a heavy count "
                            f"of 0 or more, or null with null, e.g. {segs[bad[0]][:8]}"))
    over = [k for k, s in enumerate(segs) if isinstance(s[6], int) and isinstance(s[7], int) and s[7] > s[6]]
    if over:
        out.append(("FAIL", f"traffic.json: {len(over)} stretches with more heavy vehicles than vehicles"))
    neg = [k for k, s in enumerate(segs) if not (isinstance(s[4], (int, float)) and s[4] >= 0)]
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
        for lid, col in (("road_traffic", 6), ("road_trucks", 7)):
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
    km = doc["totals"].get("km") or 0
    if abs(km - STATE_KM) > STATE_KM_TOLERANCE * STATE_KM:
        out.append(("FAIL", f"traffic.json: the state stretches add up to {km:,.1f} km, the Ministry's network is "
                            f"{STATE_KM:,.1f} km"))
    if not any(lv == "FAIL" for lv, _ in out):
        out.append(("PASS", f"traffic.json: {ns} stretches, {len(doc['links'])} links, {km:,.1f} km of state network"))
    land = sum(1 for o in owner if o >= 0)
    covered = sum(1 for v in lenses["road_traffic"]["values"] if v is not None)
    out.append(("NOTE", f"traffic.json: {covered} of {land} land hexes ({covered / land:.0%}) with a counted road"))
    nulls = [s for s in segs if s[6] is None]
    out.append(("NOTE", f"traffic.json: {len(nulls)} stretches without a count, e.g. "
                        f"{[(s[0], doc.get('provinces', [None] * 99)[s[1]] if doc.get('provinces') else s[1]) for s in nulls[:4]]}"))
    out.append(("NOTE", f"traffic.json is {path.stat().st_size / 1e3:.0f} kB (loaded when a traffic lens opens)"))
    return out
