"""A small made-up Spain for «¿Tren o coche?» (tests/test_tren_coche.py, tests/test_tren_coche_js.py): a strip of hexes
10 km across, four municipalities, five stations, six trains and a road on every land link. build(folder) runs the
real builders spain_transit, spain_tren_coche and spain_primer_ultimo on it and writes their files into `folder`, as
write_web would.

    rows 1-3 are land, columns 0-13 the mainland and column 15 an island (column 14 sea)
    Madrid (cols 0-2) · Toledo (col 4, station X) · València (cols 5-7) · Barcelona (cols 8-10, no station) · Sevilla
    (cols 11-13, its station in 13)
    trains: M→X→V 08:00-08:15 (the AVE), V→M 18:00-19:30, V→S 10:00-11:30 and 12:00-12:40, S→V 07:00-09:30,
            S→M 06:00-07:00, X→M 07:00-08:30 (slow); the next day, X→M 00:30-01:30 (`night`, the last train of X)
    car: 15 minutes a hop between neighbouring land hexes; hex (3, 1) has no road and borrows (3, 2)
"""

import json
import math
from pathlib import Path
from unittest import mock

from pipeline.build import spain_primer_ultimo as PU
from pipeline.build import spain_transit as T
from pipeline.build import spain_tren_coche as TC
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import split, tr
from pipeline.core.store import read_web

GRID = HexGrid(radius=10 / 3 ** 0.5, cols=16, rows=5)
K = 2 * math.pi * 6371.0088 / 360  # km per degree: the fixture's lon/lat are map km ÷ K, near the equator
LANGS = ("es", "en")
HOP_S = 15 * 60


def PROJ(lon, lat):
    return lon * K, lat * K


def cell(col, row=2):
    return GRID.index(col, row)


def centre(c):
    return GRID.center(*GRID.col_row(c))


def lonlat(c):
    x, y = centre(c)
    return x / K, y / K


def owner():
    return [0 if 1 <= GRID.col_row(c)[1] <= 3 and GRID.col_row(c)[0] != 14 else -1 for c in range(GRID.size)]


def muni(code, name, x0, x1):
    y0, y1 = 0, 50
    return {"geoid": code, "name": name, "rings": [[(x0 / K, y0 / K), (x1 / K, y0 / K), (x1 / K, y1 / K), (x0 / K, y1 / K)]]}


MUNIS = [muni("28079", "Madrid", -1, 26), muni("45168", "Toledo", 33, 46), muni("46250", "València", 50, 77), muni("08019", "Barcelona", 82, 105),
         muni("41091", "Sevilla", 112, 138), muni("07040", "Palma", 145, 170),
         muni("16078", "Resto", -5, 175)]  # the rest of the land, so that X is in Spain (listed last: found last)
STOPS = {"M": cell(1), "X": cell(4), "V": cell(6), "S": cell(13)}
NAMES = {"M": "Madrid-Puerta de Atocha", "X": "Equis", "V": "València-Joaquín Sorolla", "S": "Sevilla-Santa Justa"}


def hm(h, m=0):
    return h * 3600 + m * 60


def trip(number, kind, route, *calls):
    return ["renfe_av_ld", kind, route, number, number, [[s, t, t, 1, 1] for s, t in calls]]


TRIPS = [
    trip("01", "ld", "AVE", ("M", hm(8)), ("X", hm(8, 5)), ("V", hm(8, 15))),
    trip("02", "ld", "AVE", ("V", hm(18)), ("M", hm(19, 30))),
    trip("03", "md", "Regional", ("V", hm(10)), ("S", hm(11, 30))),
    trip("04", "md", "Regional", ("S", hm(7)), ("V", hm(9, 30))),
    trip("05", "ld", "AVE", ("S", hm(6)), ("M", hm(7))),
    trip("06", "md", "Regional", ("X", hm(7)), ("M", hm(8, 30))),
    trip("07", "ld", "AVE", ("V", hm(12)), ("S", hm(12, 40))),
]
NIGHT = [trip("08", "md", "Regional", ("X", hm(0, 30)), ("M", hm(1, 30)))]  # the next day's, before 03:00
CITIES = [{"id": code, "name": name, "cell": c, "x": round(centre(c)[0], 1), "y": round(centre(c)[1], 1)}
          for code, name, c in (("28079", "Madrid", cell(1)), ("45168", "Toledo", cell(4)), ("46250", "València", cell(6)),
                                ("08019", "Barcelona", cell(9)), ("41091", "Sevilla", cell(13)),
                                ("07040", "Palma", cell(15)))]
BORROWER, LENDER = cell(3, 1), cell(3, 2)


def rutas_doc() -> dict:
    """rutas.json of the fixture: a departure point on every land hex but BORROWER, a hop on every land link."""
    own = owner()
    cells = [c for c in range(GRID.size) if own[c] >= 0 and c != BORROWER]
    index = {c: k for k, c in enumerate(cells)}
    by_from = {k: [] for k in range(len(cells))}
    for c in cells:
        for d in range(6):
            n = GRID.neighbour(c, d)
            if n in index and index[n] > index[c]:
                by_from[index[c]].append((index[n], str(d)))
    codes = {cty["cell"]: cty["id"] for cty in CITIES}
    hops = {"n": [len(by_from[k]) for k in range(len(cells))], "to": [j for k in range(len(cells)) for j, _ in by_from[k]],
            "via": [v for k in range(len(cells)) for _, v in by_from[k]]}
    h = len(hops["to"])
    hops |= {"s": [HOP_S] * h, "hm": [100] * h, "ref": [0] * h}
    return {"version": 1, "vintage": tr("OpenStreetMap (Geofabrik), 30 de noviembre de 2026",
                                       "OpenStreetMap (Geofabrik), 30 November 2026"),
            "cells": cells, "place": list(range(len(cells))),
            "places": [next((x["name"] for x in CITIES if x["cell"] == c), f"Pueblo {c} (Madrid)") for c in cells],
            "codes": [codes.get(c, "") for c in cells], "term": [index[cell(2, 1)]],
            "at": [round(v, 4) for c in cells for v in lonlat(c)], "borrowed": {str(BORROWER): LENDER},
            "refs": [""], "hops": hops,
            "contrast": {"osrm": {"median": 0.94, "p10": 0.65, "p90": 1.14, "n": 42, "of": 50}}}


def interims() -> dict:
    stops = {s: [NAMES[s], *lonlat(c), "renfe_av_ld"] for s, c in STOPS.items()}
    return {
        "_world": {"grid": {"radius": GRID.radius, "cols": GRID.cols, "rows": GRID.rows}, "owner": owner()},
        "siane": {"municipalities": MUNIS},
        "horarios_tren": {"date": "2026-12-09", "week": ["2026-12-07", "2026-12-13"],
                          "window": ["2026-12-01", "2026-12-20"], "stops": stops, "trips": TRIPS, "skipped": [],
                          "night": NIGHT, "night_date": "2026-12-10",
                          "feeds": [{"id": "renfe_av_ld", "trains": len(TRIPS), "window": ["2026-12-01", "2026-12-31"],
                                     "file_date": "2026-11-27", "unofficial": False}]},
        "osm_ferrocarril": {"ways": []},
        # Two long trips timed by "OSRM": Madrid → Sevilla 5 % faster than the map's car, València → Madrid equal; the
        # example is left out of the contrast.
        "osrm_contraste": {"routes": [], "long": [
            {"o": list(lonlat(cell(1))), "d": list(lonlat(cell(13))), "m": 120000, "s": round(car_reference()[cell(13)] / 1.05)},
            {"o": list(lonlat(cell(6))), "d": list(lonlat(cell(1))), "m": 50000, "s": car_reference()[cell(6)]},
            {"o": list(lonlat(cell(6))), "d": list(lonlat(cell(13))), "m": 70000, "s": 1, "example": True}]},
    }


def write(folder: Path, name: str, data) -> None:
    """write_web into `folder`: the Spanish file and its English overlay."""
    base, overlays = split(data, LANGS)
    (folder / name).write_text(json.dumps(base, separators=(",", ":")))
    (folder / name.replace(".json", ".en.json")).write_text(json.dumps(overlays["en"], separators=(",", ":")))


def patched(module, folder: Path):
    """The patches that make a builder read the fixture and write into `folder`."""
    data = interims()
    country = mock.Mock(world_projection=lambda w: PROJ)
    patches = [mock.patch.object(module, "load_interim", side_effect=lambda n: data[n]),
               mock.patch.object(module, "active", return_value=country)]
    if hasattr(module, "write_web"):
        patches.append(mock.patch.object(module, "write_web", side_effect=lambda n, d: write(folder, n, d)))
    if hasattr(module, "load_web"):
        patches.append(mock.patch.object(module, "load_web", side_effect=lambda n, optional=False, texts=False:
                                         read_web(folder, n, LANGS if texts else ())))
    return patches


def run(module, folder: Path, fn=None):
    """module.build() (or fn()) with the fixture's patches, quietly."""
    ps = patched(module, folder) + [mock.patch("sys.stdout")]
    for p in ps:
        p.start()
    try:
        return (fn or module.build)()
    finally:
        for p in reversed(ps):
            p.stop()


def build(folder: Path) -> dict:
    """transit.json, tren_coche.json, primer_ultimo.json and ida_vuelta.json of the fixture in `folder` (with
    world.json, cities.json and rutas.json); returns tren_coche.json as the browser reads it in Spanish."""
    folder = Path(folder)
    run(T, folder)
    write(folder, "world.json", {"country": {"id": "es"}, "grid": {"radius": GRID.radius, "cols": GRID.cols,
                                                                    "rows": GRID.rows}, "owner": owner()})
    write(folder, "cities.json", CITIES)
    write(folder, "rutas.json", rutas_doc())
    run(TC, folder)
    run(PU, folder)
    return json.loads((folder / "tren_coche.json").read_text())


def car_reference() -> list:
    """Seconds from Madrid's hex to every land hex, counted apart from the builder: HOP_S per step of a breadth-first
    walk over the land hexes with a road (BORROWER takes LENDER's)."""
    own = owner()
    steps, queue = {cell(1): 0}, [cell(1)]
    for c in queue:
        for d in range(6):
            n = GRID.neighbour(c, d)
            if n >= 0 and own[n] >= 0 and n != BORROWER and n not in steps:
                steps[n] = steps[c] + 1
                queue.append(n)
    steps[BORROWER] = steps[LENDER]
    return [steps[c] * HOP_S if c in steps else None for c in range(GRID.size)]
