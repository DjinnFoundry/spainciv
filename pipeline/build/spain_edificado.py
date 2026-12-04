"""«Cómo creció tu pueblo»: the ground covered by today's buildings, hex by hex and year by year (`edificado.json`,
loaded the first time one of its lenses opens; DECISIONS A376-A377, E686-E688).

The five building sources (sources/es/inspire_bu.py) give m² of footprint per 0.002° lattice cell and year of
construction. Here each lattice cell goes to the hex its centre falls in; a centre at sea or abroad goes to the nearest
land hex (`cities.nearest_land`, the stations' rule of spain_tren_historia), and one more than OFF_KM from that hex's
centre is left out (`left_out.off_map`, in buildings).

* A land hex with buildings whose footprint is less than COVERAGE dated is `no_data` (a convention: most of Gipuzkoa,
  which dates half of its buildings, reads «sin datos»); the others keep their dated footprint only.
* Each kept hex is a row [cell, dated buildings, c0, d1, …, dN] in units of UNIT_M2: c0 the footprint built in FROM or
  before, dk = round(cum[FROM + k]) - round(cum[FROM + k - 1]), so any prefix sum is the rounded cumulative; trailing
  zeros are dropped (the browser pads them). A land hex in neither list has nothing built.
* `national` is Spain's residential and other hectares added each year and the buildings dated that year (index 0:
  FROM or before), over the kept hexes.
* `heaping`: the share of the footprint dated 1901–1959 that falls on 1910, 1920, 1930, 1940 or 1950, against the
  5/59 an even spread would give.
* `census`: the share of dwellings in dated buildings from before 1981, Spain and each province, beside the Censo
  2021's share of main dwellings in buildings from before 1981 (ine_censo_viviendas): `check` fails when Spain's two
  differ by more than CENSUS_POINTS (a parse that read the newest unit instead of the oldest would show it).

No year state is computed here: the year rules (cumulative at a year, the year half stood, the most added) live in
web/js/ext/edificado/model.js.
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.inspire_bu import CENSUS_SPLIT, FROM, lattice_centre
from ..sources.es.ine_censo_viviendas import BANDS
from .cities import nearest_land
from .texts_es import date_text, tr

SOURCES = ["catastro_inspire", "navarra_edificios", "bizkaia_edificios", "araba_edificios", "gipuzkoa_edificios"]
REQUIRES = ["_world", *SOURCES, "ine_censo_viviendas", "world.json"]
PRODUCES = ["edificado.json"]
COUNTRIES = ("es",)

OFF_KM = 15  # a lattice cell farther than this from its land hex's centre is off the map (the hex radius is 5.8 km)
COVERAGE = 0.9  # a hex with less of its footprint dated is no_data (convention, E687)
UNIT_M2 = 100  # the rows' unit
ROUND_YEARS = (1910, 1920, 1930, 1940, 1950)
HEAP_SPAN = (1901, 1959)
CENSUS_POINTS = 15  # check: Spain's two shares before 1981 may differ by this many points at most
MAX_BYTES = 3_000_000  # check: the file stays small enough to load on a phone


def hex_of(grid: HexGrid, owner: list[int], proj, lon: float, lat: float) -> int:
    """The land hex of a point: the one it falls in, else the nearest land hex within OFF_KM, else -1."""
    x, y = proj(lon, lat)
    c = grid.cell_at(x, y)
    if c >= 0 and owner[c] >= 0:
        return c
    near = nearest_land(grid, owner, max(c, 0), x, y, -1)
    if near < 0:
        return -1
    cx, cy = grid.center(*grid.col_row(near))
    return near if math.hypot(cx - x, cy - y) <= OFF_KM else -1


def by_hex(cells: dict[str, list], place) -> tuple[dict[int, dict[int, list]], int]:
    """({hex: {year: [residential m², other m², buildings]}}, buildings off the map) of a source's lattice cells
    ({key: [year, res, other, n, …]}); `place(lon, lat)` → hex or -1."""
    out: dict[int, dict[int, list]] = {}
    off = 0
    for key, flat in cells.items():
        h = place(*lattice_centre(key))
        if h < 0:
            off += sum(flat[3::4])
            continue
        years = out.setdefault(h, {})
        for i in range(0, len(flat), 4):
            row = years.setdefault(flat[i], [0, 0, 0])
            row[0] += flat[i + 1]
            row[1] += flat[i + 2]
            row[2] += flat[i + 3]
    return out, off


def merge_hexes(parts: list[dict[int, dict[int, list]]]) -> dict[int, dict[int, list]]:
    out: dict[int, dict[int, list]] = {}
    for part in parts:
        for h, years in part.items():
            mine = out.setdefault(h, {})
            for y, (r, o, n) in years.items():
                row = mine.setdefault(y, [0, 0, 0])
                row[0] += r
                row[1] += o
                row[2] += n
    return out


def row_of(cell: int, years: dict[int, list], to: int) -> list[int]:
    """[cell, dated buildings, c0, d1, …] in UNIT_M2 (see the module's docstring), trailing zeros dropped."""
    cum, prev, out = 0.0, 0, []
    for y in range(FROM, to + 1):
        r = years.get(y)
        cum += (r[0] + r[1]) if r else 0
        now = round(cum / UNIT_M2)
        out.append(now - prev)
        prev = now
    while len(out) > 1 and out[-1] == 0:
        out.pop()
    return [cell, sum(r[2] for y, r in years.items() if y > 0), *out]


def pack(hexes: dict[int, dict[int, list]], to: int) -> dict:
    """The kept rows, the no_data hexes, Spain's series, the dated share and the heaping of the hexes' sums."""
    rows, no_data = [], []
    n = to - FROM + 1
    res, other, count = [0.0] * n, [0.0] * n, [0] * n
    dated_all = undated_all = heap = heap_round = 0.0
    for cell in sorted(hexes):
        years = hexes[cell]
        undated = sum(years[0][:2]) if 0 in years else 0
        dated = sum(r[0] + r[1] for y, r in years.items() if y > 0)
        dated_all += dated
        undated_all += undated
        if dated + undated <= 0:
            continue
        if dated < COVERAGE * (dated + undated):
            no_data.append(cell)
            continue
        kept = {y: r for y, r in years.items() if y > 0}
        rows.append(row_of(cell, kept, to))
        for y, r in kept.items():
            res[y - FROM] += r[0]
            other[y - FROM] += r[1]
            count[y - FROM] += r[2]
            if HEAP_SPAN[0] <= y <= HEAP_SPAN[1]:
                heap += r[0] + r[1]
                heap_round += (r[0] + r[1]) if y in ROUND_YEARS else 0
    ha = lambda xs: [round(x / 1e4, 1) for x in xs]
    span = HEAP_SPAN[1] - HEAP_SPAN[0] + 1
    return {"cells": rows, "no_data": no_data, "national": {"res": ha(res), "other": ha(other), "n": count},
            "share_dated": round(dated_all / (dated_all + undated_all), 4) if dated_all + undated_all else None,
            "heaping": {"round": round(heap_round / heap, 4) if heap else None,
                        "even": round(len(ROUND_YEARS) / span, 4)}}


def census(dwellings: dict[str, list[int]], censo: dict) -> dict:
    """Spain's and each province's share of dwellings in dated buildings from before CENSUS_SPLIT, from the building
    sources, beside the Censo 2021's share of main dwellings in buildings from before it (the bands ending before
    CENSUS_SPLIT, over the dwellings with a known year)."""
    old = [k for k, (_, _, last) in enumerate(BANDS) if last < CENSUS_SPLIT]
    share = lambda c: round(sum(c["principal"][k] for k in old) / sum(c["principal"]), 4)
    ours = lambda a, b: round(a / b, 4) if b else None
    spain = [sum(a for a, _ in dwellings.values()), sum(b for _, b in dwellings.values())]
    return {"spain": [ours(*spain), share(censo["spain"])],
            "provinces": {p: [ours(*dwellings[p]), share(censo["provinces"][p])]
                          for p in sorted(dwellings) if p in censo["provinces"]}}


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    place = lambda lon, lat: hex_of(grid, owner, proj, lon, lat)
    srcs = {s: load_interim(s) for s in SOURCES}
    days = [d["updated"] for d in srcs.values()]
    to = min(int(d["updated"][:4]) for d in srcs.values())
    parts, off, left, dwellings = [], 0, {}, {}
    for s, d in srcs.items():
        part, o = by_hex(d["cells"], place)
        parts.append(part)
        off += o
        for k, v in d["left_out"].items():
            left[k] = left.get(k, 0) + v
        for p, (a, b) in d["dwellings"].items():
            mine = dwellings.setdefault(p, [0, 0])
            mine[0] += a
            mine[1] += b
    hexes = merge_hexes(parts)
    late = sum(r[2] for years in hexes.values() for y, r in years.items() if y > to)  # a source extracted after `to`
    hexes = {h: {y: r for y, r in years.items() if y <= to} for h, years in hexes.items()}
    packed = pack(hexes, to)
    doc = {
        "version": 1, "from": FROM, "to": to, "unit_m2": UNIT_M2, "coverage": COVERAGE,
        **packed,
        "left_out": {"no_year": left.get("no_year", 0), "bad_year": left.get("bad_year", 0) + late,
                     "ruin": left.get("ruin", 0), "no_geometry": left.get("no_geometry", 0), "off_map": off},
        "census": census(dwellings, load_interim("ine_censo_viviendas")),
        "sources": [{"id": s, "updated": d["updated"]} for s, d in srcs.items()],
        "vintage": tr("Edificios de la Dirección General del Catastro y de los catastros de Navarra, Bizkaia, Álava y "
                      "Gipuzkoa, publicados entre el {first} y el {last}",
                      "Buildings of the Dirección General del Catastro and of the cadastres of Navarra, Bizkaia, Álava "
                      "and Gipuzkoa, published between {first} and {last}").format(
            first=date_text(date.fromisoformat(min(days))), last=date_text(date.fromisoformat(max(days)))),
    }
    write_web("edificado.json", doc)
    c, heap = doc["census"], doc["heaping"]
    share = lambda x: "–" if x is None else f"{x:.1%}"
    print(f"    {len(doc['cells'])} hexes with buildings, {len(doc['no_data'])} under {COVERAGE:.0%} dated; "
          f"{share(doc['share_dated'])} of the footprint dated; heaping {share(heap['round'])} on round years "
          f"(even {share(heap['even'])}); left out {doc['left_out']}")
    print(f"    dwellings before {CENSUS_SPLIT}: buildings {share(c['spain'][0])}, Censo 2021 {share(c['spain'][1])}; by "
          "province (buildings / census): " + ", ".join(f"{p} {share(a)}/{share(b)}" for p, (a, b) in c["provinces"].items()))

def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "edificado.json"
    if not path.exists():
        return [("NOTE", "edificado.json not built (optional; run: build spain_edificado --country es)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in ("from", "to", "unit_m2", "cells", "no_data", "national", "share_dated", "heaping",
                           "left_out", "census", "sources", "vintage") if k not in doc]
    if missing:
        return [("FAIL", f"edificado.json lacks {missing}")]
    owner = json.loads((Path(web_dir) / "world.json").read_text(encoding="utf-8"))["owner"]
    n = doc["to"] - doc["from"] + 1
    land = lambda c: 0 <= c < len(owner) and owner[c] >= 0
    out = []
    cells = [r[0] for r in doc["cells"]]
    bad = [r for r in doc["cells"] if not (land(r[0]) and r[1] >= 0 and 1 <= len(r) - 2 <= n and all(v >= 0 for v in r[2:]))]
    if bad:
        out.append(("FAIL", f"edificado.json: {len(bad)} rows with a bad cell, count or delta, e.g. {bad[0][:6]}"))
    if len(set(cells)) != len(cells) or set(cells) & set(doc["no_data"]) or not all(map(land, doc["no_data"])):
        out.append(("FAIL", "edificado.json: a hex repeated, both kept and no_data, or no_data off land"))
    if any(len(doc["national"][k]) != n for k in ("res", "other", "n")):
        out.append(("FAIL", f"edificado.json: the national series are not {n} years long"))
    size = path.stat().st_size
    if size > MAX_BYTES:
        out.append(("FAIL", f"edificado.json is {size:,} bytes, over {MAX_BYTES:,}"))
    ours, censo = doc["census"]["spain"]
    if ours is None or abs(ours - censo) * 100 > CENSUS_POINTS:
        out.append(("FAIL", f"edificado.json: dwellings before {CENSUS_SPLIT} {ours} against the Censo 2021's {censo}, "
                            f"more than {CENSUS_POINTS} points apart"))
    if not out:
        out.append(("PASS", f"edificado.json: {len(cells)} hexes, {len(doc['no_data'])} without data, {doc['from']}–"
                            f"{doc['to']}, {size / 1e6:.1f} MB; dwellings before {CENSUS_SPLIT} {ours:.1%} (Censo 2021 "
                            f"{censo:.1%}); left out {doc['left_out']}"))
    return out
