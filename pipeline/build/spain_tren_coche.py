"""tren_coche.json: «¿Tren o coche?», which gets there first, the fastest train of the day or the car without traffic
(web/js/ext/trenCoche, the train row and the game of web/js/ext/rutas; DECISIONS A150, A151, E413-E416, F158).

* **Train to Madrid** (`train_to`, `to_station`): the lens «Horas a Madrid en tren» (E101), the same computation as
  spain_transit and equal to transit.json's lens, cell by cell (check). A hex whose best station is one of Madrid's
  (`near_to`) has no train journey, only the straight line to that station: no verdict, a category of its own.
* **Train from Madrid** (`train_from`, `from_station`): the mirror rule. A profile Connection Scan over the reversed
  timetable (csa.reversed_connections) gives the shortest journey of the day from any stop of the municipality of
  Madrid to every stop; a hex takes the best station within ACCESS_KM plus the straight line at ACCESS_KMH from it
  (`near_from` as `near_to`).
* **Car** (`car`): rutas.json's hop graph from Madrid's departure point, the time of the «En coche» lens; a hex without
  a road of its own takes its borrowed departure point's time, as the route panel does. Roads run both ways, so one
  array serves both directions. `car_contrast`: that hex-graph time against OSRM over osrm_contraste's long trips.
* **Lens**: the two figures as the map shows them (rutas round_minutes) and their difference in TIE_MIN and WIDE_MIN
  bands, both map conventions; a hex with a road but no station with a train to Madrid within ACCESS_KM is «only car».
* **Urban areas** (`areas`): those of cities.json with a station of transit.json inside the SIANE outline of their
  core municipality. **Pairs**: for every other area B, the shortest journey of the day to any stop of B's
  municipality, from the best station within ACCESS_KM of area A's hex (E101's hex rule) that is not one of B's and is
  nearer A's hex than B's, Madrid left out (it has the per-hex arrays). Every pair is a real train journey that starts
  on A's side.

Nothing is routed in the browser: it reads these arrays and, for the car between two areas, rutas.json's model.
"""

from __future__ import annotations

import gzip
import json
import math
from datetime import date
from pathlib import Path

from ..core.csa import profile, reversed_connections, reversed_journey
from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, tr
from ..core.store import load_interim, load_web, write_web
from ..countries import active
from . import spain_rutas as R
from .cities import nearest_land
from . import spain_transit as T

REQUIRES = ["_world", "siane", "horarios_tren", "osrm_contraste", "transit.json", "rutas.json", "cities.json"]
FILE = "tren_coche.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

TIE_MIN, WIDE_MIN = 15, 60  # the lens's bands, minutes (map conventions, E413)
GAME_MARGIN = 0.2  # the game's winner beats the other by at least this share of the slower time (E415)
GAME_KM = 60  # the game's areas are farther apart than this in a straight line (rutas/model.js GAME_MIN_KM)
GZIP_BUDGET, EN_BUDGET = 200_000, 20_000
# Train ahead (blues), about even (sand), car ahead (ochres), only the car (grey), next to Madrid (lilac).
COLORS = ["#1f5f86", "#7fb3c8", "#efe4c6", "#e3a66e", "#a4512b", "#8f877f", "#b7a6cf"]
ONLY_CAR, NEAR = 5, 6


def category(train_min: int | None, car_s: float | None, near: bool = False) -> int | None:
    """The lens's category of a hex from its train minutes and car seconds, compared as the map shows them; NEAR when
    its best station is one of Madrid's (no train journey to compare)."""
    if car_s is None:
        return None
    if near:
        return NEAR
    if train_min is None:
        return ONLY_CAR
    d = R.round_minutes(car_s) - R.round_minutes(train_min * 60)  # > 0: the train gets there first
    if abs(d) < TIE_MIN:
        return 2
    wide = abs(d) > WIDE_MIN
    return (0 if wide else 1) if d > 0 else (4 if wide else 3)


def ahead(train_s: float, car_s: float) -> str | None:
    """'train' or 'car' when one beats the other by GAME_MARGIN of the slower time or more (shown figures), else None."""
    t, c = R.round_minutes(train_s), R.round_minutes(car_s)
    slow = max(t, c)
    if slow <= 0 or (slow - min(t, c)) < GAME_MARGIN * slow:
        return None
    return "train" if t < c else "car"


# ------------------------------------------------------------------ car


def _roads(rutas: dict) -> tuple[dict[int, int], list]:
    """rutas.json's departure point of each hex (anchor_index) and its hop graph both ways."""
    return R.anchor_index(rutas), R.adjacency(rutas["hops"], len(rutas["cells"]))


def car_seconds(rutas: dict, size: int, owner: list[int], home: int) -> list[int | None]:
    """Seconds by road from the departure point of hex `home` to that of every land hex (own or borrowed); null without a
    road from there."""
    anchors, adj = _roads(rutas)
    dist = R.hex_dijkstra(adj, anchors[home])
    out = [None] * size
    for c in range(size):
        k = anchors.get(c)
        if owner[c] >= 0 and k is not None and not math.isinf(dist[k]):
            out[c] = round(dist[k])
    return out


def borrowed_places(rutas: dict) -> dict[str, list]:
    """{cells, places, term}: the hexes without a road of their own, the place of the departure point each borrows, as
    rutas.json names it, and 1 when that place is a «término de» (the tooltip says where the car leaves from)."""
    index, terms = {c: k for k, c in enumerate(rutas["cells"])}, set(rutas["term"])
    rows = [(int(c), index[b]) for c, b in rutas["borrowed"].items() if b in index]
    return {"cells": [c for c, _ in sorted(rows)], "places": [rutas["places"][rutas["place"][k]] for _, k in sorted(rows)],
            "term": [int(k in terms) for _, k in sorted(rows)]}


def area_car(rutas: dict, cells: list[int]) -> dict[tuple[int, int], float]:
    """{(i, j): seconds} by road between the departure points of hexes cells[i] and cells[j], when joined."""
    anchors, adj = _roads(rutas)
    out = {}
    for i, a in enumerate(cells):
        if a not in anchors:
            continue
        dist = R.hex_dijkstra(adj, anchors[a])
        for j, b in enumerate(cells):
            if i != j and b in anchors and not math.isinf(dist[anchors[b]]):
                out[(i, j)] = dist[anchors[b]]
    return out


def car_contrast(rutas: dict, grid: HexGrid, owner: list[int], proj, trips: list[dict]) -> dict:
    """The lens's car (the hex graph between departure points) ÷ OSRM's time over osrm_contraste's long trips (examples
    left out): each end goes to its nearest land hex with a departure point, as a city does."""
    anchors, adj = _roads(rutas)
    runs, ratios = {}, []
    for x in trips:
        if x.get("example") or not x.get("s"):
            continue
        ends = [nearest_land(grid, owner, max(grid.cell_at(*p), 0), *p, -1) for p in (proj(*x["o"]), proj(*x["d"]))]
        if any(e not in anchors for e in ends):
            continue
        a, b = (anchors[e] for e in ends)
        if a not in runs:
            runs[a] = R.hex_dijkstra(adj, a)
        if not math.isinf(runs[a][b]):
            ratios.append(runs[a][b] / x["s"])
    return {**R.ratio_stats(ratios), "max_off": round(max(abs(r - 1) for r in ratios), 2) if ratios else None,
            "of": len(trips)}


def game_pool(doc: dict, rutas: dict, cities: list[dict]) -> list[tuple[int, int, str]]:
    """The game's ordered pairs (area a, area b, winner): both areas with a station, more than GAME_KM apart in a
    straight line, joined by road, a train journey between them and a winner by GAME_MARGIN (trenCoche/model.js
    gamePair draws from the same rule)."""
    at = {c["id"]: (c["x"], c["y"]) for c in cities}
    areas = doc["areas"]
    car = area_car(rutas, [a["cell"] for a in areas])
    p = doc["pairs"]
    out = []
    for a, b, m in zip(p["a"], p["b"], p["min"]):
        if not car.get((a, b)) or math.dist(at[areas[a]["id"]], at[areas[b]["id"]]) <= GAME_KM:
            continue
        if w := ahead(m * 60, car[(a, b)]):
            out.append((a, b, w))
    return out


# ------------------------------------------------------------------ journeys


def station_journey(stops_of: list[str], best: dict, targets: set[str], back: bool = False):
    """The shortest journey of a station (its stops), as transit.json's `best`; a journey of the reversed scan is turned
    forward (it starts in Madrid). None for a station with a stop among the targets: a hex that picks it has no train
    journey, only the way to it."""
    if any(s in targets for s in stops_of):
        return None
    js = [(reversed_journey(best[s], s) if back else best[s]) for s in stops_of if best.get(s)]
    return min(js, key=lambda j: (j.duration, j.dep)) if js else None


def journey_row(j, trips: list, stops: dict, ref, madrid_end) -> list | None:
    """[minutes, departure clock, arrival clock, changes, Madrid's station, legs] of a station's journey; stations as
    `ref` writes them."""
    if j is None:
        return None
    rec = T.journey_record(j, trips, stops, ref)
    return [rec["min"], rec["dep"], rec["arr"], rec["changes"], ref(madrid_end(j)), rec["legs"]]


# ------------------------------------------------------------------ texts


def texts(day: date, n_areas: int, contrast: dict, transit_vintage: Text, rutas_vintage: Text) -> dict:
    when = T.day_text(day)
    params = dict(access=T.ACCESS_KM, accesskmh=T.ACCESS_KMH, tie=TIE_MIN, wide=WIDE_MIN, n=n_areas - 1,
                  margin=round(GAME_MARGIN * 100), km=GAME_KM)
    vs = dict(med=Num(contrast["median"] or 0, 2), p10=Num(contrast["p10"] or 0, 2), p90=Num(contrast["p90"] or 0, 2),
              routes=contrast["n"], off=round(100 * (contrast["max_off"] or 0)))
    names = [
        tr("El tren, por más de una hora", "The train, by more than an hour"),
        tr("El tren, por 15 a 60 minutos", "The train, by 15 to 60 minutes"),
        tr("Casi igual (menos de 15 minutos)", "About even (under 15 minutes)"),
        tr("El coche, por 15 a 60 minutos", "The car, by 15 to 60 minutes"),
        tr("El coche, por más de una hora", "The car, by more than an hour"),
        tr("Solo coche: sin tren a Madrid a {access} km", "Car only: no train to Madrid within {access} km").format(
            **params),
        tr("Junto a Madrid: su estación ya es de Madrid", "Next to Madrid: its station is Madrid's"),
    ]
    descs = [
        tr("El tren llega a Madrid más de una hora antes que el coche.",
           "The train reaches Madrid more than an hour before the car."),
        tr("El tren llega entre 15 y 60 minutos antes.", "The train arrives 15 to 60 minutes earlier."),
        tr("Entre el tren y el coche hay menos de 15 minutos.", "The train and the car are less than 15 minutes apart."),
        tr("El coche llega entre 15 y 60 minutos antes.", "The car arrives 15 to 60 minutes earlier."),
        tr("El coche llega a Madrid más de una hora antes que el tren.",
           "The car reaches Madrid more than an hour before the train."),
        tr("Ese día no sale de aquí cerca ningún tren que llegue a Madrid: solo queda el coche.",
           "That day no train that reaches Madrid leaves from near here: only the car is left."),
        tr("La mejor estación a {access} km o menos ya está en Madrid: no hay viaje en tren que comparar con el coche.",
           "The best station within {access} km is already in Madrid: there is no train journey to set against the "
           "car.").format(**params),
    ]
    rules = {
        "compare": tr(
            "Se comparan las dos cifras como las enseña el mapa: en minutos por debajo de la hora y de 5 en 5 desde la "
            "hora. Con menos de {tie} minutos de diferencia es casi un empate. El tren acaba en cualquier estación del "
            "municipio de llegada, sin contar el camino desde ella; el coche, en el punto de salida del hexágono de "
            "llegada.",
            "The two figures are compared as the map shows them: in minutes under an hour and in steps of 5 from an "
            "hour up. Less than {tie} minutes apart is about even. The train ends at any station of the destination "
            "municipality, without the way on from it; the car, at the departure point of the destination hex.",
        ).format(**params),
        "train": tr(
            "Hacia Madrid, el tren es el de la lente «Horas a Madrid en tren»: el viaje más corto del {when} desde la "
            "mejor estación a {access} km o menos del hexágono, más el camino hasta ella en línea recta a {accesskmh} "
            "km/h. Desde Madrid, el viaje más corto del día desde cualquier estación del término de Madrid hasta la "
            "mejor estación a {access} km o menos, más el camino desde ella a la misma velocidad. Si esa estación ya "
            "es de Madrid, no hay tren que comparar. Entre dos de las otras áreas urbanas con estación en su "
            "municipio, el de la mejor estación a {access} km o menos del hexágono de salida, más cerca de él que "
            "del de llegada y fuera del municipio de llegada, hasta cualquier estación de ese municipio. Cada sentido "
            "se calcula aparte: un tren de ida puede no tener vuelta ese día. Fuera de esos casos, el mapa no da "
            "tiempo en tren.",
            "Towards Madrid, the train is that of the lens «Hours to Madrid by train»: the shortest journey on {when} "
            "from the best station within {access} km of the hex, plus the way there in a straight line at "
            "{accesskmh} km/h. From Madrid, the shortest journey of the day from any station of the municipality of "
            "Madrid to the best station within {access} km, plus the way on from it at the same speed. If that "
            "station is already Madrid's, there is no train to compare. Between two of the other urban areas with a "
            "station in their municipality, that from the best station within {access} km of the departure hex, "
            "nearer to it than to the destination hex and outside the destination municipality, to any station of "
            "that municipality. Each direction is worked out on its own: a train there may have no train back that "
            "day. Outside these cases the map gives no train time.",
        ).format(when=when, **params),
        "car": tr(
            "El coche es el de la lente «En coche»: sin tráfico ni paradas, por las carreteras de OpenStreetMap, entre "
            "los puntos de salida de los dos hexágonos. Se ha contrastado con OSRM, un enrutador sin tráfico, en "
            "{routes} trayectos largos de muestra. El coche del mapa tarda una mediana de {med} veces lo que OSRM, y "
            "en ocho de cada diez trayectos entre {p10} y {p90} veces. El tren es el más rápido del día y no cuenta "
            "la espera hasta su salida.",
            "The car is that of the lens «By car»: without traffic or stops, over OpenStreetMap's roads, between the "
            "departure points of the two hexes. It was checked against OSRM, a router without traffic, on {routes} "
            "sample long trips. The map's car takes a median of {med} times OSRM's time, and on eight trips out of "
            "ten between {p10} and {p90} times. The train is the fastest of the day and the wait until it leaves is "
            "not counted.",
        ).format(**vs),
        "game": tr(
            "Dos de las {n} áreas urbanas con estación en su municipio, sin contar Madrid, a más de {km} km en línea "
            "recta y con carretera entre ellas. Solo salen parejas en que uno de los dos llega al menos un {margin} % "
            "antes que el otro: es una regla del juego. En los trayectos largos contrastados con OSRM, el coche del "
            "mapa se aparta como mucho un {off} %, menos que ese margen. La cuenta no se guarda.",
            "Two of the {n} urban areas with a station in their municipality, Madrid apart, more than {km} km apart in "
            "a straight line and joined by road. Only pairs where one of the two arrives at least {margin}% earlier "
            "come up: that is a rule of the game. On the long trips checked against OSRM, the map's car strays by "
            "{off}% at most, less than that margin. The tally is not kept.").format(off=vs["off"], **params),
        "credit": tr(
            "Horarios: «Origen de los datos: Renfe Operadora», ficheros GTFS de data.renfe.com (CC BY 4.0); Ouigo, "
            "del Punto de Acceso Nacional, «Powered by MITRAMS»; Iryo, recopilación no oficial (CC BY 4.0). "
            "Carreteras: © colaboradores de OpenStreetMap (ODbL), extractos de Geofabrik.",
            "Timetables: «Origen de los datos: Renfe Operadora», GTFS files from data.renfe.com (CC BY 4.0); Ouigo, "
            "from the National Access Point, «Powered by MITRAMS»; Iryo, unofficial compilation (CC BY 4.0). Roads: "
            "© OpenStreetMap contributors (ODbL), Geofabrik extracts."),
    }
    lens = {
        "description": tr(
            "Qué llega antes a Madrid desde cada hexágono: el tren más rápido del día, con el camino hasta la estación, "
            "o el coche sin tráfico.",
            "Which gets to Madrid first from each hex: the fastest train of the day, with the way to the station, or "
            "the car without traffic."),
        # Short, so the phone's legend leaves room for the map; the rules and the contrast go in the panel's fold.
        "note": tr(
            "El tren es el del {when} y suma el camino hasta la estación en línea recta a {accesskmh} km/h; el coche "
            "va sin tráfico. Los cortes de {tie} y {wide} minutos son convenciones del mapa.",
            "The train is that of {when} and adds the way to the station in a straight line at {accesskmh} km/h; the "
            "car runs without traffic. The cuts at {tie} and {wide} minutes are map conventions.").format(
            when=when, **params),
        "null_label": tr("Sin carretera a Madrid", "No road to Madrid"),
    }
    return {"names": names, "descs": descs, "rules": rules, "lens": lens,
            "vintage": transit_vintage + tr("; carreteras: ", "; roads: ") + rutas_vintage}


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    tt = load_interim("horarios_tren")
    munis = load_interim("siane")["municipalities"]
    transit = load_web("transit.json", texts=True)
    rutas = load_web("rutas.json", texts=True)
    cities = load_web("cities.json")
    stops, trips = tt["stops"], tt["trips"]
    xy = {s: proj(v[1], v[2]) for s, v in stops.items()}
    stations = transit["stations"]
    station_of = {stop: k for k, s in enumerate(stations) for stop in s["stops"]}
    ref = lambda s: station_of.get(s, stops[s][0])  # noqa: E731  # a shown station's index, else the stop's name
    conns = T.connections(trips)
    rev = reversed_connections(conns)
    walks = T.stop_walks(stops)
    scan = lambda cs, targets: profile(cs, targets, T.CHANGE_MIN * 60, walks)  # noqa: E731

    madrid = T.municipal_stops(munis, proj, xy, T.MADRID)
    fwd = scan(conns, madrid)
    best_to = {s: fwd.best(s) for s in fwd.stops()}
    train_to, to_station = T.hex_values(grid, owner, T.station_points(xy, station_of, madrid, best_to))
    back = scan(rev, madrid)
    best_from = {s: back.best(s) for s in back.stops()}
    train_from, from_station = T.hex_values(grid, owner, T.station_points(xy, station_of, madrid, best_from))
    madrid_to = [journey_row(station_journey(s["stops"], best_to, madrid), trips, stops, ref, lambda j: j.to)
                 for s in stations]
    madrid_from = [journey_row(station_journey(s["stops"], best_from, madrid, back=True), trips, stops, ref,
                               lambda j: j.legs[0].frm) for s in stations]
    # A hex whose best station is one of Madrid's: only the straight line to it, no train to compare.
    in_madrid = {station_of[s] for s in madrid if s in station_of}
    near_to = [c for c, k in enumerate(to_station) if k in in_madrid]
    near_from = [c for c, k in enumerate(from_station) if k in in_madrid]

    home = next(c["cell"] for c in cities if c["id"] == T.MADRID)
    car = car_seconds(rutas, grid.size, owner, home)
    near = set(near_to)
    values = [category(train_to[c], car[c], c in near) for c in range(grid.size)]

    areas, targets = [], []
    for c in cities:
        tg = T.municipal_stops(munis, proj, xy, c["id"])
        st = sorted({station_of[s] for s in tg if s in station_of})
        if st:
            areas.append({"id": c["id"], "cell": c["cell"], "stations": st})
            targets.append(tg)
    pairs = {k: [] for k in ("a", "b", "min", "dep", "arr", "changes", "board", "alight", "legs")}
    for bi, (b, tg) in enumerate(zip(areas, targets)):
        if b["id"] == T.MADRID:
            continue
        p = scan(conns, tg)
        best = {s: p.best(s) for s in p.stops()}
        # B's own stations are left out: from one of them there is no train to B, only the way to it.
        buckets = T.access_buckets([(*xy[s], best[s].duration, s) for s in station_of
                                    if station_of[s] not in b["stations"] and best.get(s)])
        for ai, a in enumerate(areas):
            if ai == bi or a["id"] == T.MADRID:
                continue
            (ax, ay), (bx, by) = (grid.center(*grid.col_row(x["cell"])) for x in (a, b))
            # A station nearer B than A is no train from A: the straight line would do the trip.
            hit = T.best_access(buckets, ax, ay, lambda x, y: math.hypot(x - ax, y - ay) < math.hypot(x - bx, y - by))
            if hit is None:
                continue
            secs, stop = hit
            rec = T.journey_record(best[stop], trips, stops, ref)
            for k, v in (("a", ai), ("b", bi), ("min", round(secs / 60)), ("dep", rec["dep"]), ("arr", rec["arr"]),
                         ("changes", rec["changes"]), ("board", station_of[stop]),
                         ("alight", rec["to"]), ("legs", rec["legs"])):
                pairs[k].append(v)

    day = date.fromisoformat(tt["date"])
    contrast = car_contrast(rutas, grid, owner, proj, load_interim("osrm_contraste").get("long", []))
    tx = texts(day, len(areas), contrast, transit["vintage"], rutas["vintage"])
    doc = {
        "version": 1, "vintage": tx["vintage"], "sources": ["horarios_tren", "osm_carreteras", "osrm_contraste", "siane"],
        "date": tt["date"],
        "params": {"access_km": T.ACCESS_KM, "access_kmh": T.ACCESS_KMH, "change_min": T.CHANGE_MIN,
                   "walk_km": T.WALK_KM, "tie_min": TIE_MIN, "wide_min": WIDE_MIN, "game_margin": GAME_MARGIN,
                   "game_km": GAME_KM},
        "madrid": home,
        "lens": {"format": "category",
                 "categories": [{"id": k, "name": tx["names"][k], "color": COLORS[k], "description": tx["descs"][k]}
                                for k in range(len(COLORS))],
                 **tx["lens"], "values": values},
        "train_to": train_to, "to_station": to_station, "train_from": train_from, "from_station": from_station,
        "near_to": near_to, "near_from": near_from, "car": car, "car_contrast": contrast,
        "borrowed": borrowed_places(rutas),
        "stations": [s["name"] for s in stations], "madrid_to": madrid_to, "madrid_from": madrid_from,
        "areas": areas, "pairs": pairs, "rules": tx["rules"],
    }
    write_web(FILE, doc)
    pool = game_pool(doc, rutas, cities)
    counts = [values.count(k) for k in range(len(COLORS))]
    print(f"    {sum(counts)} land hexes: {counts} by category; {len(areas)} areas with a station, "
          f"{len(pairs['a'])} pairs with a train; game pool {len(pool)} "
          f"(train {sum(w == 'train' for *_, w in pool)}, car {sum(w == 'car' for *_, w in pool)})")


# ------------------------------------------------------------------ check


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the lens «¿Tren o coche?» is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads((web_dir / "world.json").read_text())
    n, owner = HexGrid(**world["grid"]).size, world["owner"]
    out, bad = [], []
    cells = ("train_to", "to_station", "train_from", "from_station", "car")
    for key in cells:
        if len(doc[key]) != n:
            bad.append(f"{key} has {len(doc[key])} cells, the grid {n}")
    if len(doc["lens"]["values"]) != n:
        bad.append(f"lens.values has {len(doc['lens']['values'])} cells, the grid {n}")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad))]
    transit = json.loads((web_dir / "transit.json").read_text())
    if doc["train_to"] != transit["lens"]["values"] or doc["to_station"] != transit["lens"]["station"]:
        bad.append("train_to / to_station differ from transit.json's lens")
    if doc["car"][doc["madrid"]] != 0:
        bad.append(f"Madrid's hex is {doc['car'][doc['madrid']]} s from Madrid by car")
    values = doc["lens"]["values"]
    near = set(doc["near_to"])
    wrong = [c for c in range(n) if values[c] != category(doc["train_to"][c], doc["car"][c], c in near)]
    if wrong:
        bad.append(f"{len(wrong)} hexes whose category disagrees with their times, e.g. {wrong[:4]}")
    if blank := [c for c in range(n) if owner[c] >= 0 and doc["car"][c] is not None and values[c] is None]:
        bad.append(f"{len(blank)} land hexes with a car time and no category")
    ns, na = len(doc["stations"]), len(doc["areas"])
    if any(v is not None and not 0 <= v < ns for v in doc["to_station"] + doc["from_station"]):
        bad.append("a station index out of range")
    if any((doc["train_from"][c] is None) != (doc["from_station"][c] is None) for c in range(n)):
        bad.append("train_from and from_station disagree on which hexes have a value")
    p = doc["pairs"]
    if any(not 0 <= v < na for v in p["a"] + p["b"]) or any(not 0 <= v < ns for v in p["board"]):
        bad.append("a pair index out of range")
    if len({len(v) for v in p.values()}) != 1:
        bad.append("the pairs' columns differ in length")
    if any(v is None for v in p["dep"]):
        bad.append(f"{sum(v is None for v in p['dep'])} pairs without a train journey")
    if bad:  # the rest reads through these indices
        return [("FAIL", f"{FILE}: " + "; ".join(bad))]
    if any(len(r or []) != 6 for r in doc["madrid_to"] + doc["madrid_from"] if r is not None) or \
            len(doc["madrid_to"]) != ns or len(doc["madrid_from"]) != ns:
        bad.append("madrid_to / madrid_from are not one row of 6 per station")
    bad += _journeys_against_hexes(doc)
    cities = json.loads((web_dir / "cities.json").read_text())
    by_id = {c["id"]: c for c in cities}
    order = [c["id"] for c in cities]
    ids = [a["id"] for a in doc["areas"]]
    if ids != sorted(ids, key=lambda i: order.index(i) if i in by_id else -1) or any(i not in by_id for i in ids) \
            or any(a["cell"] != by_id[a["id"]]["cell"] for a in doc["areas"] if a["id"] in by_id) \
            or any(not a["stations"] or any(not 0 <= s < ns for s in a["stations"]) for a in doc["areas"]) \
            or T.MADRID not in ids:
        bad.append("areas are not cities of cities.json, in its order, each with a station, Madrid among them")
    bad += _areas_against_siane(doc, transit, cities)
    fast = _too_fast(doc, transit)
    if fast:
        bad.append(f"{len(fast)} journeys faster than {T.FASTEST_KMH} km/h in a straight line, e.g. {fast[:3]}")
    size = _gz(path)
    en = web_dir / "tren_coche.en.json"
    size_en = en.stat().st_size if en.exists() else 0
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    if size_en > EN_BUDGET:
        bad.append(f"tren_coche.en.json {size_en / 1e3:.0f} kB, over {EN_BUDGET / 1e3:.0f} kB")
    counts = [values.count(k) for k in range(len(doc["lens"]["categories"]))]
    out.append(("NOTE", f"{FILE}: land hexes by category (train by > 1 h, train by 15-60 min, even, car by 15-60 min, "
                        f"car by > 1 h, car only, next to Madrid): {counts}"))
    cc = doc["car_contrast"]
    out.append(("NOTE", f"{FILE}: the car ÷ OSRM over {cc['n']} long trips: median {cc['median']}, p10-p90 "
                        f"{cc['p10']}-{cc['p90']}, {cc['max_off']} off at most"))
    rutas_path = web_dir / "rutas.json"
    if rutas_path.exists():
        pool = game_pool(doc, json.loads(rutas_path.read_text()), cities)
        out.append(("NOTE", f"{FILE}: {len(p['a'])} area pairs with a train journey, game pool {len(pool)} (train wins "
                            f"{sum(w == 'train' for *_, w in pool)}, car wins {sum(w == 'car' for *_, w in pool)})"))
    gaps = [(abs(a - b), c) for c, (a, b) in enumerate(zip(doc["train_to"], doc["train_from"]))
            if a is not None and b is not None]
    if gaps:
        g, c = max(gaps)
        out.append(("NOTE", f"{FILE}: the largest gap between the train to Madrid and from Madrid is {g} min (hex {c}: "
                            f"{doc['train_to'][c]} min there, {doc['train_from'][c]} min back)"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}: train to Madrid equal to transit.json's lens, categories agree with the times, "
                           f"{na} urban areas with a station, {len(p['a'])} pairs, no journey beats "
                           f"{T.FASTEST_KMH} km/h, {size / 1e3:.0f} kB gzipped")]


def _journeys_against_hexes(doc: dict) -> list[str]:
    """Each hex with a train to or from Madrid: a hex of near_to / near_from has a station of Madrid's (no journey
    row); any other has its station's journey, and its time is that journey plus at most the way to the station."""
    reach = math.ceil(T.ACCESS_KM / T.ACCESS_KMH * 60) + 1  # minutes, a minute of slack for the rounding
    out = []
    for way, rows in (("to", doc["madrid_to"]), ("from", doc["madrid_from"])):
        near, mins, station = set(doc[f"near_{way}"]), doc[f"train_{way}"], doc[f"{way}_station"]
        if any(mins[c] is None for c in near):
            out.append(f"near_{way} lists a hex without a train value")
        odd = [c for c, (m, k) in enumerate(zip(mins, station)) if m is not None and
               ((rows[k] is not None) == (c in near) or (c not in near and not 0 <= m - rows[k][0] <= reach))]
        if odd:
            out.append(f"{len(odd)} hexes whose train {way} Madrid is not their station's journey plus the way to "
                       f"it, e.g. {odd[:4]}")
    return out


def _too_fast(doc: dict, transit: dict) -> list[str]:
    """Journeys (Madrid's rows, the pairs) shorter than the straight line between their ends at FASTEST_KMH, a minute
    of slack for the clock's rounding."""
    st = transit["stations"]
    at = lambda k: (st[k]["x"], st[k]["y"])  # noqa: E731
    madrid = [at(k) for k, s in enumerate(st) if s.get("madrid")]
    out = []

    def slow_enough(minutes, a, ends):
        return not ends or minutes * 60 >= min(math.dist(a, e) for e in ends) / T.FASTEST_KMH * 3600 - 60

    for key in ("madrid_to", "madrid_from"):
        for k, r in enumerate(doc[key]):
            if r is not None and not slow_enough(r[0], at(k), madrid):
                out.append(f"{key} {st[k]['name']} {r[0]} min")
    p, areas = doc["pairs"], doc["areas"]
    for a, b, dep, arr, board in zip(p["a"], p["b"], p["dep"], p["arr"], p["board"]):
        if not slow_enough(_minutes(arr) - _minutes(dep), at(board), [at(s) for s in areas[b]["stations"]]):
            out.append(f"pair {areas[a]['id']}→{areas[b]['id']} {_minutes(arr) - _minutes(dep)} min")
    return out


def _areas_against_siane(doc: dict, transit: dict, cities: list[dict]) -> list[str]:
    """The areas against the cities with a station of transit.json inside their SIANE municipality, when the interims
    are at hand (a web folder alone cannot place a station in a municipality)."""
    try:
        world = load_interim("_world")
        munis = load_interim("siane")["municipalities"]
        stops = load_interim("horarios_tren")["stops"]
    except FileNotFoundError:
        return []
    proj = active().world_projection(world)
    xy = {s: proj(v[1], v[2]) for s, v in stops.items()}
    station_of = {stop: k for k, s in enumerate(transit["stations"]) for stop in s["stops"]}
    want = [c["id"] for c in cities if any(s in station_of for s in T.municipal_stops(munis, proj, xy, c["id"]))]
    got = [a["id"] for a in doc["areas"]]
    return [] if got == want else [f"areas {sorted(set(got) ^ set(want))} differ from the cities with a station"]
