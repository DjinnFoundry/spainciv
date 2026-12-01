"""The railway network year by year (`tren_historia.json`, loaded the first time one of its lenses opens): every
section of track and every station of the Universitat de Lleida's historical railway GIS, packed for the browser
(DECISIONS E265–E268, A90).

* **Sections** are grouped by gauge class, LINE_CODE, LINE, SECTION and years (opening, closure, reopening): pieces
  of one stretch that opened and closed together are one row. Each row carries its ground km (sources/es/
  ferrocarril_historico.ground_km, from the full geometry) and its hex links: the lines snapped with the map's rail
  rule (`infrastructure.line_links`, a sample every SAMPLE_KM; a link with a foreign end or no land end is left out,
  so Figueres–France stops at the border).
* **Stations** take the nearest land hex (`spain_wonders.Placer`, several per hex): a station on the coast or the
  border whose own hex is sea or France (Cádiz, Núria) moves to it. One more than OFF_KM from that hex's centre would
  be off the map: it is left out and counted (none in version 1.0; the farthest, San Severiano in Cádiz, is 13 km).
* No year state is computed here: the year rule ("open at the end of year Y") lives only in
  web/js/ext/railHistory/model.js, and the km per year, the hex categories and the arrival year are derived there.
* `left_out.no_section` and `left_out.inconsistent` count stations that are kept but whose LINE_CODE + SECTION has no
  section of their gauge, or whose sections all open after them (the dataset's own validation rule: a station is not
  open on track that is not): told, not fixed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.ferrocarril_historico import CLASSES, name_text
from .infrastructure import line_links
from .spain_wonders import Placer
from .texts_es import tr

REQUIRES = ["_world", "ferrocarril_historico", "world.json", "cities.json"]
PRODUCES = ["tren_historia.json"]
COUNTRIES = ("es",)

OFF_KM = 15  # a station farther than this from its land hex's centre is off the map (the hex radius is 5.8 km)
SPAN = (1848, 2023)  # the data covers the network to the end of 2023 (collected until November 2023)
# indices of a section row and a station row (docs/DATA_CONTRACTS.md)
S_LINE, S_SECTION, S_CLASS, S_OPEN, S_CLOSE, S_REOPEN, S_KM10, S_LINKS = range(8)
T_NAME, T_LINE, T_X, T_Y, T_CELL, T_CLASS, T_OPEN, T_CLOSE, T_REOPEN = range(9)


def pack_sections(lines: list[dict], links_of) -> tuple[list, list, dict[str, int]]:
    """(line names, section rows, LINE string → its index) from the source's line records; `links_of(parts)` →
    the hex links (a, b) of lon/lat parts."""
    names: list = []
    index: dict[str, int] = {}

    def line_idx(s: str) -> int | None:
        if not (s or "").strip():
            return None
        if s not in index:
            index[s] = len(names)
            names.append(name_text(s))
        return index[s]

    groups: dict[tuple, dict] = {}
    for r in lines:
        key = (CLASSES.index(r["cls"]), r["code"], r["line"], r["section"], r["open"], r["close"], r["reopen"])
        g = groups.setdefault(key, {"km": 0.0, "links": set(), "rec": r})
        g["km"] += r["km"]
        g["links"].update(links_of(r["parts"]))
    rows = []
    for (cls, _code, line, section, op, cl, re_), g in sorted(groups.items(), key=lambda kv: (kv[0][4], kv[0][0], kv[0][1], kv[0][3])):
        rows.append([line_idx(line), name_text(section), cls, op, cl, re_, round(g["km"] * 10),
                     [c for ab in sorted(g["links"]) for c in ab]])
    return names, rows, index


def unmatched(lines: list[dict], stations: list[dict]) -> dict[str, int]:
    """Stations kept but told apart: `no_section`, whose gauge + LINE_CODE + SECTION names no section of the lines
    layers (mostly the same stretch spelt otherwise, or the line "Intermodal/Término"), and `inconsistent`, whose
    sections all open after the station (the dataset's own validation rule)."""
    first: dict[tuple, int] = {}
    for r in lines:
        k = (r["cls"], r["code"], r["section"])
        first[k] = min(first.get(k, r["open"]), r["open"])
    keys = [(s["cls"], s["code"], s["section"]) for s in stations]
    return {"no_section": sum(1 for k in keys if k not in first),
            "inconsistent": sum(1 for k, s in zip(keys, stations) if k in first and first[k] > s["open"])}


def pack_stations(stations: list[dict], placer, line_index: dict[str, int]) -> tuple[list, int]:
    """(station rows, number left off the map)."""
    rows, off = [], 0
    for s in stations:
        p = placer.place(*s["lonlat"], unique=False)
        cx, cy = placer.grid.center(*placer.grid.col_row(p["cell"]))
        if math.hypot(cx - p["x"], cy - p["y"]) > OFF_KM:
            off += 1
            continue
        rows.append([s["name"], line_index.get(s["line"]), p["x"], p["y"], p["cell"], CLASSES.index(s["cls"]),
                     s["open"], s["close"], s["reopen"]])
    rows.sort(key=lambda r: (r[T_OPEN], r[T_CLASS], r[T_NAME]))
    return rows, off


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    src = load_interim("ferrocarril_historico")
    lines, stations = src["lines"], src["stations"]

    names, sections, line_index = pack_sections(lines, lambda parts: set(line_links(grid, proj, owner, parts)))
    placer = Placer(world)
    st_rows, off = pack_stations(stations, placer, line_index)
    corrections = [{"line": line_index.get(c["line"]), "section": name_text(c["section"]), "class": CLASSES.index(c["cls"]),
                    "station": c["station"], "field": c["field"], "from": c["from"], "to": c["to"], "source": c["source"]}
                   for c in src["corrections"]]
    doc = {
        "version": 1,
        "vintage": tr("Railways of Spain GIS (1848-2023), versión 1.0, con datos hasta noviembre de 2023",
                      "Railways of Spain GIS (1848-2023), version 1.0, data up to November 2023"),
        "sources": ["ferrocarril_historico"],
        "span": {"from": SPAN[0], "to": SPAN[1]},
        "rule": "end_of_year",
        "classes": list(CLASSES),
        "lines": names,
        "sections": sections,
        "stations": st_rows,
        "left_out": {**src["left_out"], "stations_off_map": off, **unmatched(lines, stations)},
        "corrections": corrections,
    }
    write_web("tren_historia.json", doc)
    links = {(s[S_LINKS][i], s[S_LINKS][i + 1]) for s in sections for i in range(0, len(s[S_LINKS]), 2)}
    cells = {c for ab in links for c in ab} | {r[T_CELL] for r in st_rows}
    km = sum(s[S_KM10] for s in sections) / 10
    print(f"    {len(sections)} sections from {len(lines)} records ({km:,.0f} km ever built, on the ground), "
          f"{len(names)} lines, {len(links)} hex links, {len(cells)} hexes with track or a station; "
          f"{len(st_rows)} stations ({off} off the map; {doc['left_out']['no_section']} whose section the lines do not "
          f"name, {doc['left_out']['inconsistent']} opening before it); {len(corrections)} corrections")


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "tren_historia.json"
    if not path.exists():
        return [("NOTE", "tren_historia.json not built (optional; run: build spain_tren_historia --country es)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in ("version", "span", "classes", "lines", "sections", "stations", "left_out", "corrections") if k not in doc]
    if missing:
        return [("FAIL", f"tren_historia.json lacks {missing}")]
    world = json.loads((Path(web_dir) / "world.json").read_text(encoding="utf-8"))
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    lo, hi = doc["span"]["from"], doc["span"]["to"]
    nl, nc, out = len(doc["lines"]), len(doc["classes"]), []
    year_ok = lambda o, c, r: lo <= o <= hi and (c == 0 or o <= c <= hi) and (r == 0 or (c and c < r <= hi))
    bad = [s for s in doc["sections"] if not (
        (s[S_LINE] is None or 0 <= s[S_LINE] < nl) and 0 <= s[S_CLASS] < nc and year_ok(s[S_OPEN], s[S_CLOSE], s[S_REOPEN])
        and s[S_KM10] >= 0 and len(s[S_LINKS]) % 2 == 0
        and all(a < b and b in grid.neighbours(a) for a, b in zip(s[S_LINKS][0::2], s[S_LINKS][1::2])))]
    if bad:
        out.append(("FAIL", f"tren_historia.json: {len(bad)} sections with a bad line, class, years, km or link, e.g. {bad[0][:7]}"))
    bad = [t for t in doc["stations"] if not (
        (t[T_LINE] is None or 0 <= t[T_LINE] < nl) and 0 <= t[T_CELL] < grid.size and owner[t[T_CELL]] >= 0
        and 0 <= t[T_CLASS] < nc and year_ok(t[T_OPEN], t[T_CLOSE], t[T_REOPEN]))]
    if bad:
        out.append(("FAIL", f"tren_historia.json: {len(bad)} stations with a bad line, cell, class or years, e.g. {bad[0]}"))
    if not out:
        out.append(("PASS", f"tren_historia.json: {len(doc['sections'])} sections and {len(doc['stations'])} stations, "
                            f"{lo}–{hi}; left out {doc['left_out']}"))
    return out
