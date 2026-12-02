"""playa.json: how far each land hex is from the sea, for the lens «¿A cuánto la playa?» (web/js/ext/playa; DECISIONS
A109, E317-E320, F131, F132).

* **Coastline** (F131): the edges of the SIANE province rings (municipalities and condominios, 5 decimals as the
  source stores them) that only one ring uses are Spain's outer boundary. An outer edge is a land border when its
  midpoint lies within BORDER_KM of the Natural Earth polygon of a neighbour (NEIGHBOURS) and it does not face the sea:
  no sea hex of the map lies SIDE_KM or twice that out from it (Melilla's whole outline lies within 3 km of Morocco's).
  Walking each loop of the boundary in order, a stretch of other edges shorter than GAP_KM between two border
  stretches of the same neighbour is border too (Natural Earth's generalised border strays up to 5 km from SIANE's in
  the Arribes del Duero), unless half of it and at least SHORE_KM face the sea. A loop whose centroid lies inside
  another loop is a hole among the outlines, not a shore, and is dropped. The rest is coast: the sea and the Mar
  Menor, which SIANE leaves out of the land (E319); lakes, reservoirs and rivers lie inside the municipalities.
* **Distance** (F132): from each land hex's centre (its real lon/lat) to the nearest coast segment, found in Lambert
  azimuthal equal-area km (the map's for the peninsula, the Balearics, Ceuta and Melilla; one centred on the Canary
  Islands for them), reported as the great-circle distance to the foot of that segment, whole km.
* **The coast's place**: the municipality whose outline holds that segment; a condominio, its province.
* **By road** (E318): a multi-source Dijkstra over the hops of rutas.json, from the departure points of the hexes that
  hold a coast segment (a hex with no departure point of its own uses the one it borrows): per hex, the minutes, the
  road km and the coastal departure point reached first. No traffic, rutas.json's speeds.
"""

from __future__ import annotations

import gzip
import heapq
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Callable

from ..core.geo import LambertAzimuthal, flat_km, haversine_km, ring_contains, segment_distance
from ..core.hexgrid import HexGrid
from ..core.lang import Num, tr
from ..core.store import load_interim, load_interim_payload, load_web, write_web
from ..countries import active
from .spain_named import shore_cell
from .spain_rutas import place_name
from .texts_es import vintage
from .world import WATER

REQUIRES = ["_world", "siane", "natural_earth_es", "rutas.json"]
FILE = "playa.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
NEIGHBOURS = {"Portugal": tr("Portugal", "Portugal"), "France": tr("Francia", "France"),
              "Andorra": tr("Andorra", "Andorra"), "Morocco": tr("Marruecos", "Morocco"),
              "Gibraltar": tr("Gibraltar", "Gibraltar")}
BORDER_KM = 3.0  # an outer edge this close to a neighbour's Natural Earth polygon is a land border
SIDE_KM = 3.0  # ... unless the point this far or twice as far out across it is on a sea hex of the map
SHORE_KM = 2.0  # ... unless at least this much of it, and half its length, faces the sea
GAP_KM = 25.0  # a stretch shorter than this between two border stretches of one neighbour is border too
CANARIAS_LON = -12.0  # west of this, the Canary Islands (as solar.js zoneOf)
CANARIAS_CENTRE = (28.3, -15.8)  # lat, lon of their own equal-area plane
BUCKET_KM = 10.0
# check(): the CIA World Factbook's land borders of Spain, 1,952.7 km in all (Portugal 1,224, France 646, Andorra 63,
# Gibraltar 1.2, Ceuta 8 and Melilla 10.5 with Morocco), and its tolerances.
FACTBOOK_KM = 1952.7
FACTBOOK = {"Portugal": 1224.0, "France": 646.0, "Andorra": 63.0, "Morocco": 18.5, "Gibraltar": 1.2}
COAST_KM = (5000, 6500)
SHORE_MAX_KM = 15  # a land hex next to a sea hex
MAX_KM = 400
MADRID = ("28079", 290, 320)  # the Madrid hex's km, within these
ISLAND_MAX_KM = 60
ROAD_SLACK_KM = 15  # drive_km at least km minus this (the departure points lie a few km from the centre and the shore)
ISLANDS = {"07", "35", "38"}  # Balearics and the Canaries (province codes)
GZIP_BUDGET = 60_000

Point = tuple[float, float]
Edge = tuple[Point, Point]


# ------------------------------------------------------------------ the coastline


def outer_edges(rings: list[list[Point]]) -> list[Edge]:
    """The edges only one ring uses, in the direction that ring runs: the outer boundary of the union of the rings
    (shared edges are interior). Zero-length edges are left out."""
    count: dict[Edge, int] = defaultdict(int)
    first: dict[Edge, Edge] = {}
    for ring in rings:
        for a, b in zip(ring, ring[1:] + ring[:1]):
            if a == b:
                continue
            key = (a, b) if a < b else (b, a)
            count[key] += 1
            first.setdefault(key, (a, b))
    return [first[k] for k, c in count.items() if c == 1]


def loops(edges: list[Edge]) -> list[list[Edge]]:
    """The edges as closed walks, each edge once, each walk in order (a vertex where two loops touch is left by the
    first unused edge, which still gives closed walks)."""
    out_of: dict[Point, list[int]] = defaultdict(list)
    for k, (a, b) in enumerate(edges):
        out_of[a].append(k)
        out_of[b].append(k)
    used = [False] * len(edges)
    walks = []
    for k0 in range(len(edges)):
        if used[k0]:
            continue
        used[k0] = True
        walk, start, here = [edges[k0]], edges[k0][0], edges[k0][1]
        while here != start:
            nxt = next((k for k in out_of[here] if not used[k]), None)
            if nxt is None:
                break
            used[nxt] = True
            a, b = edges[nxt]
            walk.append((a, b) if a == here else (b, a))
            here = walk[-1][1]
        walks.append(walk)
    return walks


def drop_holes(walks: list[list[Edge]]) -> list[list[Edge]]:
    """The walks whose centroid lies inside no other walk: a gap among the municipal outlines is not a shore."""
    rings = [[a for a, _ in w] for w in walks]
    boxes = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)) for r in rings]

    def centre(r):
        return sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)

    keep = []
    for i, r in enumerate(rings):
        x, y = centre(r)
        inside = any(j != i and boxes[j][0] <= x <= boxes[j][2] and boxes[j][1] <= y <= boxes[j][3]
                     and ring_contains(rings[j], x, y) for j in range(len(rings)))
        if not inside:
            keep.append(walks[i])
    return keep


class SegmentIndex:
    """Segments in a plane bucketed by BUCKET_KM; nearest(x, y) → (distance, segment id, t along it)."""

    def __init__(self, segments: list[Edge], bucket: float = BUCKET_KM):
        self.segments, self.bucket = segments, bucket
        self.cells: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, ((ax, ay), (bx, by)) in enumerate(segments):
            for i in range(math.floor(min(ax, bx) / bucket), math.floor(max(ax, bx) / bucket) + 1):
                for j in range(math.floor(min(ay, by) / bucket), math.floor(max(ay, by) / bucket) + 1):
                    self.cells[i, j].append(k)
        self.span = max((max(abs(i), abs(j)) for i, j in self.cells), default=0) * 2 + 2

    def nearest(self, x: float, y: float) -> tuple[float, int, float] | None:
        ci, cj = math.floor(x / self.bucket), math.floor(y / self.bucket)
        best: tuple[float, int, float] | None = None
        for r in range(self.span + 1):
            # Everything in ring r is at least (r - 1) buckets away.
            if best and best[0] <= (r - 1) * self.bucket:
                break
            for i in range(ci - r, ci + r + 1):
                for j in range(cj - r, cj + r + 1):
                    if max(abs(i - ci), abs(j - cj)) != r:
                        continue
                    for k in self.cells.get((i, j), ()):
                        (ax, ay), (bx, by) = self.segments[k]
                        d = segment_distance((x, y), (ax, ay), (bx, by))
                        if not best or d < best[0] or (d == best[0] and k < best[1]):
                            dx, dy = bx - ax, by - ay
                            ll = dx * dx + dy * dy
                            t = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ll))
                            best = (d, k, t)
        return best


SEA = object()  # classify_borders: near a neighbour's outline, but the probe across the edge is in the sea


def classify_borders(walks: list[list[Edge]], neighbours: dict[str, list[list[Point]]], at_sea: Callable[[Point], bool],
                     border_km: float = BORDER_KM, gap_km: float = GAP_KM, side_km: float = SIDE_KM,
                     shore_km: float = SHORE_KM) -> list[list[str | None]]:
    """Per walk, per edge: the neighbour it borders, or None for coast. An edge borders a neighbour when its midpoint
    lies within `border_km` of that neighbour's outline and does not face the sea: it does when the point `side_km` or
    twice that out from its midpoint, on the walk's outer side (right of the edge on a counter-clockwise walk), is
    `at_sea` (the map's sea hexes: 10 km hexes never take the sliver between Spain's border and Natural Earth's
    generalised one, up to 5 km apart in the Arribes del Duero, for sea). Melilla's whole outline lies within 3 km of
    Morocco's. Then each stretch of None shorter than `gap_km` between two
    stretches of one neighbour (two different stretches, not the two ends of a single one) takes that neighbour, unless
    at least half its length and `shore_km` of it face the sea: such a gap is a misaligned bit of the border (the Arribes
    del Duero, a lone edge at a hairpin of the Miño's tributaries), the other a shore between two stray border edges
    (Melilla)."""
    segs, names = [], []
    for name, rings in neighbours.items():
        for ring in rings:
            for a, b in zip(ring, ring[1:] + ring[:1]):
                segs.append((a, b))
                names.append(name)
    step = border_km / 111.0 * 2  # buckets of about two border distances, in degrees
    index: dict[tuple[int, int], list[int]] = defaultdict(list)
    for k, (a, b) in enumerate(segs):
        for i in range(math.floor(min(a[0], b[0]) / step), math.floor(max(a[0], b[0]) / step) + 1):
            for j in range(math.floor(min(a[1], b[1]) / step), math.floor(max(a[1], b[1]) / step) + 1):
                index[i, j].append(k)

    def label(a: Point, b: Point, ccw: bool) -> str | None:
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        kx, ky = flat_km(m, (m[0] + 1, m[1])), flat_km(m, (m[0], m[1] + 1))
        ci, cj = math.floor(m[0] / step), math.floor(m[1] / step)
        best = (border_km, None)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for k in index.get((i, j), ()):
                    d = segment_distance(m, segs[k][0], segs[k][1], kx, ky)
                    if d < best[0]:
                        best = (d, names[k])
        if best[1] is None:
            return None
        dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
        ln = math.hypot(dx, dy) or 1.0
        sign = 1 if ccw else -1  # the right-hand normal of a counter-clockwise walk points out of the land
        probes = [(m[0] + sign * dy / ln * d / kx, m[1] - sign * dx / ln * d / ky) for d in (side_km, 2 * side_km)]
        return SEA if any(at_sea(q) for q in probes) else best[1]

    out = []
    for walk in walks:
        ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in walk) > 0
        found = [label(a, b, ccw) for a, b in walk]
        sea = [x is SEA for x in found]
        lab = [None if x is SEA else x for x in found]
        n = len(lab)
        if any(lab) and not all(lab):
            start = next(i for i in range(n) if lab[i] is not None and lab[i - 1] != lab[i])
            runs: list[list] = []  # [label, [edge indices]]
            for s in range(n):
                i = (start + s) % n
                if runs and runs[-1][0] == lab[i]:
                    runs[-1][1].append(i)
                else:
                    runs.append([lab[i], [i]])
            for r, (name, idx) in enumerate(runs):
                if name is not None:
                    continue
                before, after = runs[r - 1], runs[(r + 1) % len(runs)]
                km = sum(flat_km(*walk[i]) for i in idx)
                if (before is not after and before[0] is not None and before[0] == after[0] and km < gap_km
                        and not (2 * (seaward := sum(flat_km(*walk[i]) for i in idx if sea[i])) >= km and seaward >= shore_km)):
                    for i in idx:
                        lab[i] = before[0]
        out.append(lab)
    return out


# ------------------------------------------------------------------ distances


def planes() -> tuple[LambertAzimuthal, LambertAzimuthal]:
    """The equal-area planes: the map's (peninsula, Balearics, Ceuta, Melilla) and the Canary Islands'."""
    base = active().base_projection()
    return getattr(base, "base", base), LambertAzimuthal(*CANARIAS_CENTRE)


def coast_distance(points: list[Point], coast: list[Edge]) -> list[tuple[float, int] | None]:
    """For each lon/lat point, (great-circle km to the foot of the nearest coast edge, that edge's index), the edge
    found in equal-area km of the point's plane (planes()); None when its plane has no coast."""
    main, canarias = planes()
    groups = {False: [], True: []}
    for k, (a, b) in enumerate(coast):
        groups[(a[0] + b[0]) / 2 < CANARIAS_LON].append(k)
    indexes = {}
    for west, ids in groups.items():
        proj = canarias if west else main
        indexes[west] = (proj, ids, SegmentIndex([(proj(*coast[k][0]), proj(*coast[k][1])) for k in ids]) if ids else None)
    out = []
    for p in points:
        proj, ids, index = indexes[p[0] < CANARIAS_LON]
        hit = index.nearest(*proj(*p)) if index else None
        if hit is None:
            out.append(None)
            continue
        _, s, t = hit
        a, b = coast[ids[s]]
        # The foot in lon/lat: t along the edge (edges are under 10 km long, so the plane's t is the sphere's).
        foot = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        out.append((haversine_km(p, foot), ids[s]))
    return out


# ------------------------------------------------------------------ by road


def drive_to_coast(doc: dict, sources: set[int]) -> tuple[list[float], list[float], list[int]]:
    """Multi-source Dijkstra over rutas.json's hops (both ways): from the departure points `sources` (indices of
    doc["cells"]), seconds and hectometres to each index and the source it is reached from (-1 when none)."""
    n = len(doc["cells"])
    adj: list[list[tuple[int, int, int]]] = [[] for _ in range(n)]
    k = 0
    for i, count in enumerate(doc["hops"]["n"]):
        for _ in range(count):
            j, s, hm = doc["hops"]["to"][k], doc["hops"]["s"][k], doc["hops"]["hm"][k]
            adj[i].append((j, s, hm))
            adj[j].append((i, s, hm))
            k += 1
    dist, hms, origin = [math.inf] * n, [math.inf] * n, [-1] * n
    heap = []
    for src in sorted(sources):
        dist[src], hms[src], origin[src] = 0, 0, src
        heap.append((0, src))
    heapq.heapify(heap)
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, s, hm in adj[u]:
            if d + s < dist[v]:
                dist[v], hms[v], origin[v] = d + s, hms[u] + hm, origin[u]
                heapq.heappush(heap, (dist[v], v))
    return dist, hms, origin


def anchor_index(doc: dict) -> dict[int, int]:
    """Each land hex with a departure point, own or borrowed → its index in doc["cells"] (rutas model.js anchorOf)."""
    index = {c: k for k, c in enumerate(doc["cells"])}
    out = dict(index)
    for c, b in doc.get("borrowed", {}).items():
        if b in index:
            out[int(c)] = index[b]
    return out


# ------------------------------------------------------------------ build


def coastline(siane: dict, ne: dict, at_sea: Callable[[Point], bool]) -> tuple[list[Edge], dict[str, float], float]:
    """(coast edges, km of border by neighbour, km of coast) from the interims; `at_sea(lon/lat)`: on a sea hex."""
    rings = [[tuple(p) for p in r] for prov in siane["provinces"] for r in prov["rings"]]
    walks = drop_holes(loops(outer_edges(rings)))
    neighbours = {c["name"]: [[tuple(p) for p in r] for r in c["rings"]] for c in ne["countries"] if c["name"] in NEIGHBOURS}
    labels = classify_borders(walks, neighbours, at_sea)
    coast, borders = [], defaultdict(float)
    for walk, lab in zip(walks, labels):
        for e, name in zip(walk, lab):
            if name is None:
                coast.append(e)
            else:
                borders[name] += flat_km(*e)
    return coast, dict(borders), sum(flat_km(*e) for e in coast)


def sea_hex(grid: HexGrid, owner: list[int], xy: Point) -> bool:
    """Is the map point on a sea hex (off the grid counts as sea)? Lakes and reservoirs are land on the map."""
    c = grid.cell_at(*xy)
    return c < 0 or owner[c] == WATER


def edge_owners(siane: dict) -> dict[Edge, str]:
    """Each undirected edge of a municipality ring → the place it names ("Sagunto/Sagunt (Valencia/València)"); the
    edges of the condominios, absent from the municipalities, → their province's name."""
    provinces = {p["fips"]: p["name"] for p in siane["provinces"]}
    out: dict[Edge, str] = {}

    def add(rings, name):
        for ring in rings:
            for a, b in zip(ring, ring[1:] + ring[:1]):
                a, b = tuple(a), tuple(b)
                out.setdefault((a, b) if a < b else (b, a), name)

    for m in siane["municipalities"]:
        add(m["rings"], place_name(m["name"], provinces[m["state_fips"]]))
    for p in siane["provinces"]:
        add(p["rings"], p["name"])
    return out


def build() -> None:
    world = load_interim("_world")
    siane_payload = load_interim_payload("siane")
    siane, ne = siane_payload["data"], load_interim("natural_earth_es")
    doc = load_web("rutas.json", texts=True)
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    coast, borders, coast_km = coastline(siane, ne, lambda p: sea_hex(grid, owner, proj(*p)))
    print(f"    coast {coast_km:.0f} km; borders " + ", ".join(f"{k} {v:.0f} km" for k, v in sorted(borders.items())))
    owners = edge_owners(siane)
    land = [c for c in range(grid.size) if owner[c] >= 0]
    centres = [proj.inverse(*grid.center(*grid.col_row(c))) for c in land]
    near = coast_distance(centres, coast)
    places: list[str] = []
    place_of: dict[str, int] = {}

    def place(name: str) -> int:
        if name not in place_of:
            place_of[name] = len(places)
            places.append(name)
        return place_of[name]

    km, coast_at = [None] * grid.size, [None] * grid.size
    for c, hit in zip(land, near):
        if hit is not None:
            a, b = coast[hit[1]]
            km[c] = round(hit[0])
            coast_at[c] = place(owners[(a, b) if a < b else (b, a)])
    # By road: from the departure points of the hexes holding a coast edge.
    anchors = anchor_index(doc)
    shore = {shore_cell(grid, owner, *proj((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for a, b in coast} - {-1}
    sources = {anchors[c] for c in shore if c in anchors}
    dist, hms, origin = drive_to_coast(doc, sources)
    drive_min, drive_km, drive_to = [None] * grid.size, [None] * grid.size, [None] * grid.size
    for c in land:
        k = anchors.get(c)
        if k is None or origin[k] < 0:
            continue
        drive_min[c], drive_km[c] = round(dist[k] / 60), round(hms[k] / 10)
        drive_to[c] = place(doc["places"][doc["place"][origin[k]]])
    top = max(v for v in km if v is not None)
    border_total = sum(borders.values())
    named = sorted(((k, v) for k, v in borders.items() if round(v)), key=lambda kv: -kv[1])
    unseen = [k for k in NEIGHBOURS if k not in dict(named)]
    border_list = None
    for k, v in named:
        part = tr("{name} {km}", "{name} {km}").format(name=NEIGHBOURS[k], km=round(v))
        border_list = part if border_list is None else border_list + ", " + part
    note = tr(
            "Costa: {coast} km. Fronteras: {borders} km ({list}); el CIA World Factbook da {factbook} km. Una arista "
            "del contorno exterior de España es frontera si queda a menos de {bkm} km del país vecino en Natural Earth "
            "1:10m y no mira al mar (ni a {side} ni a {side2} km hacia fuera hay un hexágono de mar del mapa), o si "
            "es un tramo de menos de {gap} km entre dos de frontera con el mismo país; el resto es costa. "
            "El Mar Menor cuenta como mar; embalses, lagos y ríos, no (quedan dentro de los municipios). Distancia "
            "por la superficie de la Tierra hasta el punto más cercano de esa costa; el máximo es {top} km. En coche: "
            "hasta el punto de salida de un hexágono de costa, no hasta la arena.",
            "Coast: {coast} km. Borders: {borders} km ({list}); the CIA World Factbook gives {factbook} km. An edge of "
            "Spain's outer outline is a border when it lies within {bkm} km of the neighbouring country in Natural "
            "Earth 1:10m and does not face the sea (no sea hex of the map lies {side} or {side2} km out from it), or "
            "when it is a stretch under {gap} km between two border stretches with the same country; the rest is "
            "coast. The Mar Menor counts as sea; reservoirs, lakes and rivers do not (they lie inside "
            "the municipalities). Distance over the Earth's surface to the nearest point of that coast; the most is "
            "{top} km. By car: to the departure point of a coastal hex, not to the sand.",
        ).format(coast=round(coast_km), borders=round(border_total), factbook=Num(FACTBOOK_KM, 1), bkm=round(BORDER_KM),
                 side=round(SIDE_KM), side2=round(2 * SIDE_KM), gap=round(GAP_KM), top=top, list=border_list)
    for k in unseen:
        note = note + tr(" La frontera con {name} ({km} km en el Factbook) no se ve a esta escala y cuenta como costa.",
                         " The border with {name} ({km} km in the Factbook) does not show at this scale and counts as "
                         "coast.").format(name=NEIGHBOURS[k], km=Num(FACTBOOK[k], 1))
    write_web(FILE, {
        "version": VERSION,
        "vintage": vintage(siane_payload["vintage"]) + " · " + doc["vintage"],
        "sources": ["siane", "natural_earth_es", "osm_carreteras"],
        "km": km, "coast": coast_at, "shore": sorted(shore), "drive_min": drive_min, "drive_km": drive_km, "drive_to": drive_to,
        "places": places, "coast_km": round(coast_km), "borders_km": {k: round(v) for k, v in named},
        "description": tr(
            "Los kilómetros en línea recta desde el centro de cada hexágono hasta la orilla del mar más cercana, la "
            "misma costa que dibuja el mapa: el contorno de los municipios del IGN (SIANE, 1:3 millones) menos las "
            "fronteras terrestres. Mide el mar, no una playa concreta. Al "
            "pasar el ratón, el municipio de esa costa y el tiempo en coche hasta el primer pueblo de la costa al que "
            "se llega, sin tráfico (las reglas de «En coche desde»).",
            "Kilometres in a straight line from the centre of each hex to the nearest seashore, the same coast the map "
            "draws: the outline of the IGN's municipalities (SIANE, 1:3 million) minus the land borders. It measures the "
            "sea, not a particular beach. On hover, the "
            "municipality of that shore and the driving time to the first coastal town reached, without traffic (the "
            "rules of «Driving from»)."),
        "note": note,
    })


# ------------------------------------------------------------------ check


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / FILE
    world_path = web_dir / "world.json"
    is_es = world_path.exists() and json.loads(world_path.read_text()).get("country", {}).get("id") == "es"
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the lens «¿A cuánto la playa?» is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads(world_path.read_text())
    grid = HexGrid(**world["grid"])
    owner, states = world["owner"], world["states"]
    km, n_places = doc["km"], len(doc["places"])
    bad = []
    lo, hi = COAST_KM
    if not lo <= doc["coast_km"] <= hi:
        bad.append(f"coast {doc['coast_km']} km, outside {lo}–{hi}")
    total = sum(doc["borders_km"].values())
    if abs(total - FACTBOOK_KM) > 0.03 * FACTBOOK_KM:
        bad.append(f"borders {total} km, not within 3% of the Factbook's {FACTBOOK_KM}")
    for name, ref in FACTBOOK.items():
        got = doc["borders_km"].get(name, 0)
        if abs(got - ref) > (20 if ref < 30 else 0.1 * ref):
            bad.append(f"border with {name} {got} km against the Factbook's {ref}")
    lens_keys = ("km", "coast", "drive_min", "drive_km", "drive_to")
    if any(len(doc[k]) != grid.size for k in lens_keys):
        bad.append("arrays not one per grid cell")
    land = [c for c in range(grid.size) if owner[c] >= 0]
    if missing := [c for c in land if km[c] is None]:
        bad.append(f"{len(missing)} land hexes without km: {missing[:6]}")
    if off := [c for c in range(grid.size) if owner[c] < 0 and any(doc[k][c] is not None for k in lens_keys)]:
        bad.append(f"{len(off)} hexes off land with values: {off[:6]}")
    shore = [c for c in land if km[c] is not None and any(owner[n] == WATER for n in grid.neighbours(c))]
    if far := [c for c in shore if km[c] > SHORE_MAX_KM]:
        bad.append(f"{len(far)} hexes next to the sea more than {SHORE_MAX_KM} km from it: "
                   + ", ".join(f"{c} ({km[c]} km)" for c in far[:6]))
    top = max((v for v in km if v is not None), default=0)
    if top >= MAX_KM:
        bad.append(f"the farthest hex is {top} km from the sea, {MAX_KM} or more")
    code, mlo, mhi = MADRID
    cities = json.loads((web_dir / "cities.json").read_text()) if (web_dir / "cities.json").exists() else []
    madrid = next((c["cell"] for c in cities if c.get("id") == code), None)
    if madrid is not None and not (km[madrid] is not None and mlo <= km[madrid] <= mhi):
        bad.append(f"Madrid's hex {km[madrid]} km from the sea, outside {mlo}–{mhi}")
    fips = lambda c: states[owner[c]].get("fips")  # noqa: E731
    if isle := [c for c in land if fips(c) in ISLANDS and km[c] is not None and km[c] >= ISLAND_MAX_KM]:
        bad.append(f"{len(isle)} island hexes {ISLAND_MAX_KM} km or more from the sea: {isle[:6]}")
    rutas = web_dir / "rutas.json"
    if rutas.exists():
        anchors = anchor_index(json.loads(rutas.read_text()))
        if noroad := [c for c in land if c in anchors and doc["drive_min"][c] is None]:
            bad.append(f"{len(noroad)} hexes with a road and no driving time: {noroad[:6]}")
    coastal = {c for c in land if any(owner[n] == WATER for n in grid.neighbours(c))}
    zero = sum(1 for c in coastal if doc["drive_min"][c] == 0)
    if moved := [c for c in doc["shore"] if doc["drive_min"][c] not in (0, None)]:
        bad.append(f"{len(moved)} hexes on the coast with a driving time to it: {moved[:6]}")
    if inland := [c for c in doc["shore"] if not 0 <= c < grid.size or owner[c] < 0]:
        bad.append(f"shore cells off land: {inland[:6]}")
    if short := [c for c in land if doc["drive_km"][c] is not None and km[c] is not None
                             and doc["drive_km"][c] < km[c] - ROAD_SLACK_KM]:
        bad.append(f"{len(short)} hexes whose road km is shorter than the straight line minus {ROAD_SLACK_KM}: "
                   + ", ".join(f"{c} ({doc['drive_km'][c]} < {km[c]})" for c in short[:6]))
    for k in ("coast", "drive_to"):
        if any(v is not None and not 0 <= v < n_places for v in doc[k]):
            bad.append(f"{k} indices out of range")
    size = _gz(path)
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:8]) + (f" (+{len(bad) - 8})" if len(bad) > 8 else ""))]
    return [("PASS", f"{FILE}: coast {doc['coast_km']} km, borders {total} km (Factbook {FACTBOOK_KM}), every land hex "
                     f"measured (farthest {top} km, Madrid {km[madrid] if madrid is not None else '?'} km), hexes by the "
                     f"sea within {SHORE_MAX_KM} km, {len(doc['shore'])} hexes on the coast (driving time 0), {zero} of the "
                     f"{len(coastal)} next to a sea hex, "
                     f"{size / 1e3:.0f} kB gzipped")]
