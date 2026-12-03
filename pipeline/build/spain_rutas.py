"""rutas.json: driving times between neighbouring hexes over OpenStreetMap's roads, for the route lens «En coche desde»
and the panel «De A a B» (web/js/ext/rutas; DECISIONS A86, A87, E255-E258).

* **Departure point** of a land hex (A87): the capital of the municipality with the most residents (Padrón) whose SIANE
  capital lies in the hex, moved to the nearest node of the road graph (osm_carreteras) within SNAP_KM; without one,
  the node in the hex nearest its centre, named «término de» the municipality at the hex's centre; no two hexes share
  a node (the most populous capitals choose first, then the hexes without one); without a node,
  the hex borrows the departure point of the nearest hex that has one (hex distance, then km from the hex's centre to
  that departure point: a hex whose only node holds a neighbour's capital borrows that neighbour's). Only
  nodes of the road component with the most nodes of each land mass count (at least MIN_COMPONENT_KM of road), so a
  stretch of minor roads joined to the rest only by streets or tracks the graph leaves out is never a start.
* **Hops**: one Dijkstra per departure point on the real graph, stopped once every departure point of the same
  component within RING hexes is settled (or at HOP_MAX_S). Each pair is stored once (from < to), with its seconds,
  hectometres, the ref with the most metres on the path and `via`: the hexes the path crosses, as neighbour directions
  (HexGrid.neighbour) from the first hex to the second. The browser runs Dijkstra over these hops.
* **Contrast** (E258), in the note's numbers and nowhere else: the real graph against OSRM (both fixed samples of
  osrm_contraste) and against every CartoCiudad route of cartociudad_salud, with origin and destination moved to the
  nearest node within CONTRAST_SNAP_KM; and the hex graph against the real graph, between departure points, from
  HEXGRAPH_SOURCES hexes picked by SHA-1. The CartoCiudad routes more than GAP_RATIO times the model's time and
  GAP_S over it go to the `_rutas` interim, which check() lists in a NOTE.
"""

from __future__ import annotations

import gzip
import hashlib
import heapq
import json
import math
import multiprocessing
import os
import statistics
from collections import Counter, deque
from datetime import date
from pathlib import Path

from ..core.geo import flat_km
from ..core.hexgrid import HexGrid, components
from ..core.lang import Num, long_day, tr
from ..core.stats import percentile
from ..core.store import load_interim, load_interim_payload, save_interim, write_web
from ..countries import active
from ..sources.es import health_places as hp
from ..sources.es import osm_carreteras as SRC
from .infrastructure import chain_of, hex_distance, sample_cells
from .texts_es import vintage

REQUIRES = ["_world", "osm_carreteras", "siane", "ine_padron", "cartociudad_salud", "osrm_contraste"]
FILE = "rutas.json"
INTERIM = "_rutas"
PRODUCES = [FILE, INTERIM]
COUNTRIES = ("es",)

VERSION = 1
RING = 7  # hops reach every departure point this many hexes away (A87)
SNAP_KM = 3.0  # a capital farther than this from every node does not anchor its hex
MIN_COMPONENT_KM = 10.0
HOP_MAX_S = 3 * 3600  # a departure point not reached in this time is not a hop (the other hops route round)
CONTRAST_SNAP_KM = 0.5
HEXGRAPH_SOURCES = 40
HEXGRAPH_MIN_S = 600  # the hex graph is compared on pairs at least this far apart on the real graph
CC_BANDS_MIN = [(0, 30), (30, 60), (60, 120), (120, None)]  # CartoCiudad time bands, minutes
GAP_RATIO, GAP_S = 2.0, 1200  # a CartoCiudad time this many times the model's and this much over it (E235, E258)
LIMITS = (1.04, 1.12)  # hex graph ÷ real graph: (median, p90) at most; with RING 3 or less, LIMITS_R3
LIMITS_R3 = (1.06, 1.15)
GZIP_BUDGET = 1_200_000
EN_BUDGET = 30_000
ISLANDS = {"07", "35", "38", "51", "52"}  # Balearics, the Canaries, Ceuta, Melilla: not the peninsula's component
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 2))


# ------------------------------------------------------------------ the road graph


class Graph:
    """The osm_carreteras graph: nodes in lon/lat and map km, undirected edges with seconds, metres, ref and inner
    points, connected components and a bucket index of the nodes of the components that count. With `region(x, y)`
    (the land mass of a map point, -1 off land), a component counts only when it has the most nodes of some land mass:
    a few km of minor roads that reach the rest only by streets or tracks the graph leaves out never hold a departure
    point. Without it, every component of MIN_COMPONENT_KM counts."""

    BUCKET_KM = 2.0

    def __init__(self, src: dict, proj, region=None):
        self.ll = src["nodes"]
        self.xy = [proj(lon, lat) for lon, lat in self.ll]
        self.a, self.b, self.s, self.m = src["a"], src["b"], src["s"], src["m"]
        self.ref, self.line, self.refs = src["ref"], src["line"], src["refs"]
        self.adj: list[list[tuple[int, float, int]]] = [[] for _ in self.ll]
        for e, (a, b, s) in enumerate(zip(self.a, self.b, self.s)):
            self.adj[a].append((b, s, e))
            self.adj[b].append((a, s, e))
        self.comp = [-1] * len(self.ll)
        km: list[float] = []
        for start in range(len(self.ll)):
            if self.comp[start] >= 0:
                continue
            k, total, queue = len(km), 0.0, deque([start])
            self.comp[start] = k
            while queue:
                u = queue.popleft()
                for v, _, e in self.adj[u]:
                    if u == self.a[e]:
                        total += self.m[e] / 1000
                    if self.comp[v] < 0:
                        self.comp[v] = k
                        queue.append(v)
            km.append(total)
        self.comp_km = km
        self.main = {k for k, v in enumerate(km) if v >= MIN_COMPONENT_KM}
        if region is not None:
            per: dict[int, Counter] = {}
            for n, (x, y) in enumerate(self.xy):
                r = region(x, y)
                if r >= 0:
                    per.setdefault(r, Counter())[self.comp[n]] += 1
            self.main &= {min(c, key=lambda k: (-c[k], k)) for c in per.values()}
        self.buckets: dict[tuple[int, int], list[int]] = {}
        for n, (x, y) in enumerate(self.xy):
            if self.counts(n):
                self.buckets.setdefault(self._bucket(x, y), []).append(n)

    def counts(self, n: int) -> bool:
        """Is node n in a component that counts?"""
        return self.comp[n] in self.main

    def _bucket(self, x: float, y: float) -> tuple[int, int]:
        return int(x // self.BUCKET_KM), int(y // self.BUCKET_KM)

    def nearest(self, x: float, y: float, max_km: float, taken=frozenset()) -> tuple[int, float] | None:
        """The counting node nearest the map point (x, y) within max_km, and its distance; a node in `taken` is
        skipped."""
        bx, by = self._bucket(x, y)
        reach = math.ceil(max_km / self.BUCKET_KM)
        best = None
        for i in range(bx - reach, bx + reach + 1):
            for j in range(by - reach, by + reach + 1):
                for n in self.buckets.get((i, j), ()):
                    if n in taken:
                        continue
                    d = math.hypot(self.xy[n][0] - x, self.xy[n][1] - y)
                    if d <= max_km and (best is None or (d, n) < best[::-1]):
                        best = (n, d)
        return best

    def dijkstra(self, src: int, targets=(), cutoff: float = math.inf) -> tuple[dict, dict]:
        """Seconds from src ({node: s}, settled nodes only) and the predecessor edge of each ({node: (prev, edge)}).
        With targets, it stops once all are settled; it never settles a node past `cutoff`."""
        dist, pred, done = {src: 0.0}, {}, {}
        left = set(targets) - {src}
        heap = [(0.0, src)]
        stop = bool(left)
        while heap:
            d, u = heapq.heappop(heap)
            if u in done:
                continue
            if d > cutoff:
                break
            done[u] = d
            if stop:
                left.discard(u)
                if not left:
                    break
            for v, s, e in self.adj[u]:
                nd = d + s
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    pred[v] = (u, e)
                    heapq.heappush(heap, (nd, v))
        return done, pred

    def path(self, pred: dict, src: int, dst: int) -> list[tuple[int, int, int]]:
        """[(from node, to node, edge)] of the settled path src → dst."""
        out = []
        while dst != src:
            u, e = pred[dst]
            out.append((u, dst, e))
            dst = u
        return out[::-1]

    def points(self, path: list[tuple[int, int, int]]) -> list[tuple[float, float]]:
        """The lon/lat points of a path, its inner edge points included, in order."""
        if not path:
            return []
        pts = [tuple(self.ll[path[0][0]])]
        for u, v, e in path:
            inner = list(zip(self.line[e][0::2], self.line[e][1::2]))
            pts += inner if u == self.a[e] else inner[::-1]
            pts.append(tuple(self.ll[v]))
        return pts

    def main_ref(self, path: list[tuple[int, int, int]]) -> str:
        """The ref with the most metres on the path ("" when it has none); a ref "A-2;E-90" counts as its first."""
        km = Counter()
        for _, _, e in path:
            ref = self.refs[self.ref[e]].split(";")[0].strip()
            if ref:
                km[ref] += self.m[e]
        return min(km, key=lambda r: (-km[r], r)) if km else ""


# ------------------------------------------------------------------ departure points


def rings_around(grid: HexGrid, cell: int, ring: int) -> list[int]:
    """The cells within `ring` steps of `cell`, itself left out."""
    seen, frontier = {cell}, [cell]
    for _ in range(ring):
        frontier = [n for f in frontier for n in grid.neighbours(f) if n not in seen and not seen.add(n)]
    return sorted(seen - {cell})


def place_name(name: str, province: str) -> str:
    """'Calatayud (Zaragoza)'; a municipality named as its province, alone."""
    return name if name == province else f"{name} ({province})"


def land_cell(grid: HexGrid, owner: list[int], x: float, y: float) -> int:
    """The land hex of a map point: its own, or, on a hex the map draws as sea or as another country (a capital on the
    shore, as Barcelona's or Santander's), the neighbouring land hex whose centre is nearest; -1 for none."""
    c = grid.cell_at(x, y)
    if c < 0:
        return -1
    if owner[c] >= 0:
        return c
    near = [n for n in grid.neighbours(c) if owner[n] >= 0]
    return min(near, key=lambda n: (math.hypot(grid.center(*grid.col_row(n))[0] - x,
                                               grid.center(*grid.col_row(n))[1] - y), n)) if near else -1


def departures(grid: HexGrid, proj, owner: list[int], county: list[int], counties: list[str], munis: list[dict],
               provinces: dict, graph: Graph) -> dict:
    """{anchor: {cell: node}, place: {cell: (name, INE code or "", is a término)}, snap: {cell: km}, borrowed:
    {cell: anchored cell}} for the land cells (owner >= 0). `munis` are SIANE's municipalities with `pop`.

    No two hexes share a node: the hexes with a capital go first, the one with the most populous capital first, and a
    capital whose nearest node another hex already holds takes the next nearest within SNAP_KM; a hex without a
    capital then takes the free node nearest its centre, or borrows."""
    by_cell: dict[int, list[dict]] = {}
    for m in munis:
        c = land_cell(grid, owner, *proj(*m["centre"]))
        if c >= 0:
            by_cell.setdefault(c, []).append(m)
    node_cell: dict[int, list[int]] = {}
    for n, (x, y) in enumerate(graph.xy):
        if graph.counts(n):
            node_cell.setdefault(grid.cell_at(x, y), []).append(n)
    named = {m["geoid"]: m for m in munis}
    land = [c for c in range(grid.size) if owner[c] >= 0]
    anchor, place, snap, taken = {}, {}, {}, set()
    tops = {c: sorted(by_cell[c], key=lambda m: (-m["pop"], m["geoid"])) for c in land if by_cell.get(c)}
    for c in sorted(tops, key=lambda c: (-tops[c][0]["pop"], c)):
        for m in tops[c]:
            hit = graph.nearest(*proj(*m["centre"]), SNAP_KM, taken)
            if hit:
                anchor[c], snap[c] = hit
                taken.add(hit[0])
                place[c] = (place_name(m["name"], provinces[m["geoid"][:2]]), m["geoid"], False)
                break
    for c in land:
        free = [n for n in node_cell.get(c, ()) if n not in taken]
        if c in anchor or not free:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        n = min(free, key=lambda n: (math.hypot(graph.xy[n][0] - cx, graph.xy[n][1] - cy), n))
        anchor[c], snap[c] = n, 0.0
        taken.add(n)
        m = named.get(counties[county[c]]) if county[c] >= 0 else None
        m = m or min(munis, key=lambda m: (math.hypot(proj(*m["centre"])[0] - cx, proj(*m["centre"])[1] - cy), m["geoid"]))
        place[c] = (place_name(m["name"], provinces[m["geoid"][:2]]), "", True)
    at = {a: graph.xy[n] for a, n in anchor.items()}
    borrowed = {c: borrow(grid, c, at) for c in land if c not in anchor}
    return {"anchor": anchor, "place": place, "snap": snap, "borrowed": {c: b for c, b in borrowed.items() if b >= 0}}


def borrow(grid: HexGrid, cell: int, at: dict) -> int:
    """The anchored cell nearest `cell` ({anchored cell: departure point in map km}): fewest hex steps, then fewest km
    from the centre of `cell` to its departure point, then lowest id (-1: none)."""
    seen, frontier = {cell}, [cell]
    while frontier:
        frontier = [n for f in frontier for n in grid.neighbours(f) if n not in seen and not seen.add(n)]
        hits = [n for n in frontier if n in at]
        if hits:
            cx, cy = grid.center(*grid.col_row(cell))
            return min(hits, key=lambda n: (math.hypot(at[n][0] - cx, at[n][1] - cy), n))
    return -1


# ------------------------------------------------------------------ hops


def direction(grid: HexGrid, u: int, v: int) -> int:
    return next(d for d in range(6) if grid.neighbour(u, d) == v)


def unloop(chain: list[int]) -> list[int]:
    """The chain with every loop cut out: from a cell met again, back to its first visit."""
    out, at = [], {}
    for c in chain:
        if c in at:
            for x in out[at[c] + 1:]:
                del at[x]
            del out[at[c] + 1:]
        else:
            at[c] = len(out)
            out.append(c)
    return out


def via_of(grid: HexGrid, xy: list[tuple[float, float]], a: int, b: int) -> str:
    """The cells a line in map km crosses, from cell a to cell b, as neighbour directions ('' when a == b)."""
    mid = [c for run in sample_cells(grid, xy) for c in run]
    chain = unloop(chain_of(grid, [a, *mid, b]))
    return "".join(str(direction(grid, u, v)) for u, v in zip(chain, chain[1:]))


_STATE: dict = {}  # what the worker processes share (fork): graph, grid, proj, cells, anchor nodes, targets


def _hops_from(i: int) -> list[tuple]:
    """The hops from cells[i] to the departure points of higher index: (j, seconds, metres, ref, via). A hop whose
    path goes through the departure point of a third hex within RING of both ends is left out: it is exactly the sum
    of the two hops through that point, so the hex graph loses nothing (A87)."""
    g, grid, proj = _STATE["graph"], _STATE["grid"], _STATE["proj"]
    cells, node, targets, at = _STATE["cells"], _STATE["node"], _STATE["targets"][i], _STATE["at"]
    if not targets:
        return []
    want = {node[j] for j in targets}
    done, pred = g.dijkstra(node[i], want, HOP_MAX_S)
    out = []
    for j in targets:
        t = node[j]
        if t not in done:
            continue
        path = g.path(pred, node[i], t)
        if any(0 < done[v] < done[t] and k not in (i, j) and hex_distance(grid, cells[k], cells[i]) <= RING
               and hex_distance(grid, cells[k], cells[j]) <= RING for _, v, _ in path[:-1] for k in at.get(v, ())):
            continue
        metres = sum(g.m[e] for _, _, e in path)
        xy = [proj(lon, lat) for lon, lat in g.points(path)]
        out.append((j, round(done[t]), round(metres), g.main_ref(path), via_of(grid, xy, cells[i], cells[j])))
    return out


def _run(fn, items: list, workers: int) -> list:
    """fn over items, in order: in this process, or in `workers` forked processes sharing _STATE."""
    if workers <= 1 or len(items) < 2:
        return [fn(x) for x in items]
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        return pool.map(fn, items, chunksize=max(1, len(items) // (workers * 16)))


def hop_table(grid: HexGrid, proj, graph: Graph, anchor: dict, workers: int = WORKERS) -> tuple[list[int], dict]:
    """cells (ascending) and hops {n, to, s, hm, ref (strings), via}, each pair once (from < to)."""
    cells = sorted(anchor)
    index = {c: k for k, c in enumerate(cells)}
    node = [anchor[c] for c in cells]
    targets = [[index[n] for n in rings_around(grid, c, RING)
                if n in index and index[n] > k and graph.comp[node[index[n]]] == graph.comp[node[k]]]
               for k, c in enumerate(cells)]
    at: dict[int, list[int]] = {}
    for k, v in enumerate(node):
        at.setdefault(v, []).append(k)
    _STATE.update(graph=graph, grid=grid, proj=proj, cells=cells, node=node, targets=targets, at=at)
    rows = _run(_hops_from, list(range(len(cells))), workers)
    hops = {"n": [], "to": [], "s": [], "hm": [], "ref": [], "via": []}
    for row in rows:
        hops["n"].append(len(row))
        for j, s, m, ref, via in row:
            hops["to"].append(j)
            hops["s"].append(s)
            hops["hm"].append(round(m / 100))
            hops["ref"].append(ref)
            hops["via"].append(via)
    return cells, hops


def adjacency(hops: dict, n: int) -> list[list[tuple[int, int]]]:
    """The hop graph both ways: [[(neighbour index, seconds)]] per cell index."""
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    k = 0
    for i, count in enumerate(hops["n"]):
        for _ in range(count):
            j, s = hops["to"][k], hops["s"][k]
            adj[i].append((j, s))
            adj[j].append((i, s))
            k += 1
    return adj


def anchor_index(doc: dict) -> dict[int, int]:
    """Each land hex with a departure point, own or borrowed → its index in doc["cells"] (rutas model.js anchorOf)."""
    index = {c: k for k, c in enumerate(doc["cells"])}
    out = dict(index)
    for c, b in doc.get("borrowed", {}).items():
        if b in index:
            out[int(c)] = index[b]
    return out


def round_minutes(seconds: float) -> int:
    """The minutes the map shows for a time: whole minutes under an hour, rounded to 5 from an hour up, halves up
    (model.js roundMinutes, which uses Math.round; Python's round() would round halves to even)."""
    m = seconds / 60
    return math.floor(m + 0.5) if m < 59.5 else 5 * math.floor(m / 5 + 0.5)


def hex_dijkstra(adj: list[list[tuple[int, int]]], src: int) -> list[float]:
    dist = [math.inf] * len(adj)
    dist[src] = 0
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, s in adj[u]:
            if d + s < dist[v]:
                dist[v] = d + s
                heapq.heappush(heap, (d + s, v))
    return dist


# ------------------------------------------------------------------ contrast


def _times_from(job: tuple) -> list[tuple]:
    """For one origin node and its destination nodes: [(destination, seconds, metres) or None]."""
    g = _STATE["graph"]
    src, dsts = job
    want = {d for d in dsts if d is not None and g.comp[d] == g.comp[src]}
    done, pred = g.dijkstra(src, want) if want else ({}, {})
    out = []
    for d in dsts:
        if d not in done:
            out.append(None)
        else:
            out.append((round(done[d]), sum(g.m[e] for _, _, e in g.path(pred, src, d))))
    return out


def pair_times(graph: Graph, proj, pairs: list[tuple], workers: int = WORKERS) -> list[tuple | None]:
    """For each (origin lon/lat, destination lon/lat): (model seconds, model metres, origin snap km, destination snap
    km), or None when an end is farther than CONTRAST_SNAP_KM from a node or no road joins them."""
    snapped = {}
    for o, d in pairs:
        for p in (o, d):
            if p not in snapped:
                snapped[p] = graph.nearest(*proj(*p), CONTRAST_SNAP_KM)
    jobs: dict[int, list[int]] = {}
    for o, d in pairs:
        if snapped[o] and snapped[d]:
            jobs.setdefault(snapped[o][0], []).append(snapped[d][0])
    origins = sorted(jobs)
    _STATE["graph"] = graph
    results = dict(zip(origins, _run(_times_from, [(o, jobs[o]) for o in origins], workers)))
    seen: dict[int, int] = Counter()
    out = []
    for o, d in pairs:
        if not (snapped[o] and snapped[d]):
            out.append(None)
            continue
        on = snapped[o][0]
        r = results[on][seen[on]]
        seen[on] += 1
        out.append(None if r is None else (r[0], r[1], snapped[o][1], snapped[d][1]))
    return out


def ratio_stats(ratios: list[float]) -> dict:
    return {"median": round(statistics.median(ratios), 2) if ratios else None,
            "p10": round(percentile(ratios, 10), 2) if ratios else None,
            "p90": round(percentile(ratios, 90), 2) if ratios else None, "n": len(ratios)}


def osrm_contrast(graph: Graph, proj, lines: list[dict], workers: int = WORKERS) -> dict:
    """Model ÷ OSRM time over a sample of osrm_contraste (examples left out)."""
    lines = [x for x in lines if x.get("s") and not x.get("example")]
    got = pair_times(graph, proj, [(tuple(x["o"]), tuple(x["d"])) for x in lines], workers)
    ratios = [r[0] / x["s"] for x, r in zip(lines, got) if r and x["s"] > 0]
    return {**ratio_stats(ratios), "of": len(lines)}


def cartociudad_contrast(graph: Graph, proj, rows: list[list], workers: int = WORKERS) -> tuple[dict, list]:
    """Model ÷ CartoCiudad time over every found route of the cartociudad_salud cache, overall and by CC_BANDS_MIN of
    CartoCiudad time; and the gaps (E258): [o lon, o lat, d lon, d lat, CC metres, CC seconds, model metres, model
    seconds] where CartoCiudad takes GAP_RATIO times the model's time and GAP_S more."""
    found = [r for r in rows if r[4] is not None and hp.route_value(hp.pair(r[:2], r[2:4]), r[4], r[5]) and r[5] > 0]
    got = pair_times(graph, proj, [(tuple(r[:2]), tuple(r[2:4])) for r in found], workers)
    pairs = [(r, g) for r, g in zip(found, got) if g]
    out = ratio_stats([g[0] / r[5] for r, g in pairs])
    out["bands"] = []
    for lo, hi in CC_BANDS_MIN:
        sub = [g[0] / r[5] for r, g in pairs if r[5] >= lo * 60 and (hi is None or r[5] < hi * 60)]
        out["bands"].append({"from_min": lo, "to_min": hi, **ratio_stats(sub)})
    out["of"] = len(found)
    gaps = [[*r[:6], g[1], g[0]] for r, g in pairs if r[5] > GAP_RATIO * g[0] and r[5] - g[0] > GAP_S]
    out["gaps"] = len(gaps)
    return out, sorted(gaps, key=lambda x: x[5] - x[7], reverse=True)


def _hexgraph_from(k: int) -> list[float]:
    g, cells, node, adj = _STATE["graph"], _STATE["cells"], _STATE["node"], _STATE["adj"]
    done, _ = g.dijkstra(node[k])
    hexd = hex_dijkstra(adj, k)
    return [hexd[j] / done[node[j]] for j in range(len(cells))
            if j != k and node[j] in done and done[node[j]] >= HEXGRAPH_MIN_S and hexd[j] < math.inf]


def hexgraph_contrast(graph: Graph, cells: list[int], anchor: dict, hops: dict, workers: int = WORKERS) -> dict:
    """Hex graph ÷ real graph between departure points, from the HEXGRAPH_SOURCES cells of lowest SHA-1."""
    picks = sorted(range(len(cells)), key=lambda k: hashlib.sha1(str(cells[k]).encode()).hexdigest())[:HEXGRAPH_SOURCES]
    _STATE.update(graph=graph, cells=cells, node=[anchor[c] for c in cells], adj=adjacency(hops, len(cells)))
    ratios = [r for rs in _run(_hexgraph_from, picks, workers) for r in rs]
    return {"median": round(statistics.median(ratios), 3) if ratios else None,
            "p90": round(percentile(ratios, 90), 3) if ratios else None,
            "max": round(max(ratios), 3) if ratios else None, "n": len(ratios), "sources": len(picks)}


# ------------------------------------------------------------------ texts


def pct_over(x: float | None) -> Num:
    return Num(100 * (x - 1) if x else 0, 1)


def class_kmh(src: dict, cls: str) -> float | None:
    """The average speed of a road class over the graph (its km ÷ its hours), None when the graph has none of it."""
    k = SRC.CLASSES.index(cls)
    m = s = 0.0
    for c, mm, ss in zip(src.get("cls", ()), src["m"], src["s"]):
        if c == k:
            m, s = m + mm, s + ss
    return round(m / s * 3.6, 1) if s else None


def speeds_table() -> list[dict]:
    names = {"motorway": tr("Autopista o autovía", "Motorway"), "motorway_link": tr("Enlace de autopista", "Motorway link"),
             "trunk": tr("Vía rápida", "Trunk road"), "trunk_link": tr("Enlace de vía rápida", "Trunk link"),
             "primary": tr("Carretera principal", "Primary road"), "primary_link": tr("Enlace de principal", "Primary link"),
             "secondary": tr("Carretera secundaria", "Secondary road"),
             "secondary_link": tr("Enlace de secundaria", "Secondary link"),
             "tertiary": tr("Carretera local", "Tertiary road"), "tertiary_link": tr("Enlace de local", "Tertiary link"),
             "unclassified": tr("Carretera sin clasificar", "Unclassified road")}
    return [{"cls": c, "kmh": SRC.SPEEDS[c], "name": names[c]} for c in SRC.CLASSES]


def rules(contrast: dict, day: str, motorway_kmh: float | None) -> dict:
    hg, cc = contrast["hexgraph"], contrast["cartociudad"]
    f = SRC.MAXSPEED_FACTOR
    return {
        "model": tr(
            "Tiempos sin tráfico ni paradas, por las carreteras de OpenStreetMap a las velocidades del perfil de coche "
            "de OSRM: el límite de cada tramo por {f}, o la velocidad de su tipo de vía cuando no tiene límite "
            "(tabla). En una autovía con límite 120 son {v} km/h; la media de las autopistas y autovías del mapa es "
            "de {avg} km/h. No se cuentan giros, semáforos ni sentidos únicos.",
            "Times without traffic or stops, over OpenStreetMap's roads at the speeds of OSRM's car profile: each "
            "stretch's limit × {f}, or the speed of its road type when it has none (table). On a motorway with a 120 "
            "limit that is {v} km/h; the map's motorways average {avg} km/h. Turns, traffic "
            "lights and one-way streets are not counted.").format(
            f=Num(f, 1), v=Num(120 * f, 0), avg=Num(motorway_kmh or 0, 1)),
        "points": tr(
            "La ruta sale y llega a la capital del municipio con más habitantes de cada hexágono (Padrón). Un "
            "hexágono sin capital sale del cruce más cercano a su centro que no use otro hexágono; uno sin carretera, "
            "del hexágono más cercano que la tenga.",
            "A route leaves from and arrives at the capital of the most populous municipality in each hex (Padrón). A "
            "hex without a capital leaves from the junction nearest its centre that no other hex uses; one without a "
            "road, from the nearest hex that has one."),
        "hexgraph": tr(
            "El mapa encadena tramos de hasta {ring} hexágonos entre esos puntos de salida: frente a la ruta directa, "
            "eso alarga el tiempo una mediana del {med} % (p90 {p90} %).",
            "The map chains stretches of up to {ring} hexes between those departure points: against the direct "
            "route, that adds a median of {med} % (p90 {p90} %) to the time.").format(ring=RING, med=pct_over(hg["median"]), p90=pct_over(hg["p90"])),
        "contrast": tr(
            "Por la misma red y sin esas paradas, el tiempo es una mediana de {osrm} veces el de OSRM, un enrutador "
            "sobre OpenStreetMap sin tráfico ({n_osrm} rutas de muestra), y {long} en trayectos largos ({n_long}); y "
            "{cc} veces el del servicio de rutas de CartoCiudad que usa la lente Hospital ({n_cc} rutas).",
            "Over the same network and without those stops, the time is a median of {osrm} times OSRM's, a router "
            "over OpenStreetMap without traffic ({n_osrm} sample routes), and {long} on long trips ({n_long}); and {cc} "
            "times that of the CartoCiudad router the Hospital lens uses ({n_cc} routes).").format(
            osrm=Num(contrast["osrm"]["median"] or 0, 2), n_osrm=contrast["osrm"]["n"],
            long=Num(contrast["osrm_long"]["median"] or 0, 2), n_long=contrast["osrm_long"]["n"],
            cc=Num(cc["median"] or 0, 2), n_cc=cc["n"]),
        "limits": tr(
            "Sin barcos: entre islas, o entre la península y las islas, Ceuta o Melilla, no hay ruta.",
            "No ferries: there is no route between islands, or between the peninsula and the islands, Ceuta or "
            "Melilla."),
        "rounding": tr(
            "El tiempo se da en minutos por debajo de una hora y redondeado a 5 minutos desde una hora; la escala del "
            "mapa acaba en 8 horas. Son convenciones del mapa.",
            "The time is in minutes under an hour and rounded to 5 minutes from an hour up; the map's scale ends at 8 "
            "hours. These are the map's conventions."),
        "credit": tr("© colaboradores de OpenStreetMap (ODbL), extractos de Geofabrik a {day}.",
                     "© OpenStreetMap contributors (ODbL), Geofabrik extracts of {day}.").format(day=vintage(day)),
    }


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload("osm_carreteras")
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    print(f"    graph: {len(src['nodes'])} nodes, {len(src['a'])} edges")
    owner = world["owner"]
    land = components([c for c in range(grid.size) if owner[c] >= 0], grid.neighbours)
    mass = {c: k for k, cells in enumerate(land) for c in cells}
    graph = Graph(src, proj, lambda x, y: mass.get(grid.cell_at(x, y), -1))
    siane = load_interim("siane")
    padron = load_interim("ine_padron")
    year = str(padron["year"])
    munis = [{**m, "pop": (padron["municipalities"].get(m["geoid"], {}).get("pop", {}).get(year) or 0)}
             for m in siane["municipalities"]]
    provinces = {p["fips"]: p["name"] for p in siane["provinces"]}
    dep = departures(grid, proj, world["owner"], world["county"], world["counties"], munis, provinces, graph)
    anchor = dep["anchor"]
    print(f"    departure points: {len(anchor)} hexes ({sum(p[2] for p in dep['place'].values())} without a capital), "
          f"{len(dep['borrowed'])} borrow one")
    cells, hops = hop_table(grid, proj, graph, anchor)
    print(f"    hops: {len(hops['to'])} (ring {RING})")
    osrm = load_interim("osrm_contraste")
    contrast = {
        "osrm": osrm_contrast(graph, proj, osrm["routes"]),
        "osrm_long": osrm_contrast(graph, proj, osrm.get("long", [])),
    }
    contrast["cartociudad"], gaps = cartociudad_contrast(graph, proj, load_interim("cartociudad_salud")["routes"])
    contrast["hexgraph"] = hexgraph_contrast(graph, cells, anchor, hops)
    for k, v in contrast.items():
        print(f"    {k}: {({x: y for x, y in v.items() if x != 'bands'})}")
    refs = [""] + sorted({r for r in hops["ref"] if r})
    ref_index = {r: k for k, r in enumerate(refs)}
    names = sorted({dep["place"][c][:2] for c in cells})
    place_index = {p: k for k, p in enumerate(names)}
    snaps = sorted(dep["snap"].values())
    motorway_kmh = class_kmh(src, "motorway")
    day = payload["vintage"].rsplit(", ", 1)[-1]
    write_web(FILE, {
        "version": VERSION, "vintage": vintage(f"OpenStreetMap (Geofabrik), {long_day(date.fromisoformat(day))}"),
        "sources": ["osm_carreteras", "osrm_contraste", "cartociudad_salud"], "ring": RING,
        "speeds": speeds_table(), "maxspeed_factor": SRC.MAXSPEED_FACTOR, "motorway_kmh": motorway_kmh,
        "cells": cells, "place": [place_index[dep["place"][c][:2]] for c in cells],
        "places": [n for n, _ in names], "codes": [code for _, code in names],
        "term": [k for k, c in enumerate(cells) if dep["place"][c][2]],
        "at": [round(v, 4) for c in cells for v in graph.ll[anchor[c]]],
        "borrowed": {str(c): b for c, b in sorted(dep["borrowed"].items())},
        "refs": refs,
        "hops": {**hops, "ref": [ref_index[r] for r in hops["ref"]]},
        "contrast": contrast, "rules": rules(contrast, long_day(date.fromisoformat(day)), motorway_kmh),
    })
    save_interim(INTERIM, {
        "snap_km": {"median": round(statistics.median(snaps), 3) if snaps else None,
                    "p90": round(percentile(snaps, 90), 3) if snaps else None, "max": round(max(snaps, default=0), 3)},
        "borrowed": sorted(dep["borrowed"]), "gaps": gaps,
        "components": len(graph.comp_km), "loose_km": round(sum(v for k, v in enumerate(graph.comp_km) if k not in graph.main), 1),
    }, vintage=payload["vintage"])


# ------------------------------------------------------------------ check


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9)) if path.exists() else 0


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the route lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads((web_dir / "world.json").read_text())
    grid = HexGrid(**world["grid"])
    out, bad = [], []
    cells, hops, at = doc["cells"], doc["hops"], doc["at"]
    k = 0
    adj: list[set[int]] = [set() for _ in cells]
    for i, count in enumerate(hops["n"]):
        for _ in range(count):
            j, s, hm, via = hops["to"][k], hops["s"][k], hops["hm"][k], hops["via"][k]
            k += 1
            if j <= i:
                bad.append(f"hop {cells[i]}→{cells[j]} not from a lower index")
                continue
            line = flat_km(at[2 * i:2 * i + 2], at[2 * j:2 * j + 2])
            if s < line / 130 * 3600 - 1 or hm * 100 < line * 1000 * 0.98 - 50:
                bad.append(f"hop {cells[i]}→{cells[j]}: {s} s, {hm} hm for {line:.1f} km in a straight line")
            c = cells[i]
            for d in via:
                c = grid.neighbour(c, int(d))
            if c != cells[j]:
                bad.append(f"hop {cells[i]}→{cells[j]}: via {via} ends at {c}")
            adj[i].add(j)
            adj[j].add(i)
    points = Counter(zip(at[0::2], at[1::2]))
    if twice := [cells[i] for i in range(len(cells)) if points[(at[2 * i], at[2 * i + 1])] > 1]:
        bad.append(f"{len(twice)} departure points share their place with another hex's: {', '.join(map(str, twice[:6]))}")
    if k != len(hops["to"]):
        bad.append(f"hops.n adds to {k}, not {len(hops['to'])}")
    states = world.get("states") or []
    owner = world.get("owner") or []

    def province(c):
        return states[owner[c]]["fips"] if owner and 0 <= owner[c] < len(states) and "fips" in states[owner[c]] else None

    peninsula = [i for i, c in enumerate(cells) if province(c) not in ISLANDS]
    groups = components(peninsula, lambda i: adj[i])
    if len(groups) > 1:
        small = sorted(groups, key=len)[:-1]
        bad.append(f"the peninsula's departure points are {len(groups)} groups; apart: "
                   f"{', '.join(str(cells[g[0]]) for g in small[:5])}")
    med, p90 = LIMITS_R3 if doc["ring"] <= 3 else LIMITS
    hg = doc["contrast"]["hexgraph"]
    if hg["median"] is None or hg["median"] > med or hg["p90"] > p90:
        bad.append(f"hex graph ÷ real graph median {hg['median']}, p90 {hg['p90']} (limits {med}, {p90})")
    size, size_en = _gz(path), (web_dir / "rutas.en.json").stat().st_size if (web_dir / "rutas.en.json").exists() else 0
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e6:.2f} MB gzipped, over {GZIP_BUDGET / 1e6:.1f} MB")
    if size_en > EN_BUDGET:
        bad.append(f"rutas.en.json {size_en / 1e3:.0f} kB, over {EN_BUDGET / 1e3:.0f} kB")
    for name, x in (("osrm", doc["contrast"]["osrm"]), ("osrm_long", doc["contrast"]["osrm_long"])):
        if x["median"] is not None and not 0.9 <= x["median"] <= 1.1:
            out.append(("NOTE", f"{FILE}: model ÷ OSRM ({name}) median {x['median']}, outside 0.9–1.1"))
    try:
        extra = load_interim(INTERIM)
    except FileNotFoundError:
        extra = None
    if extra:
        if extra["borrowed"]:
            out.append(("NOTE", f"{FILE}: {len(extra['borrowed'])} land hexes have no departure point of their own "
                                f"and borrow one: {', '.join(map(str, extra['borrowed'][:20]))}"))
        if extra["gaps"]:
            ex = "; ".join(f"({g[0]}, {g[1]}) → ({g[2]}, {g[3]}) {g[5] // 60} min, {g[4] / 1000:.1f} km against "
                           f"{g[7] // 60} min, {g[6] / 1000:.1f} km" for g in extra["gaps"][:3])
            out.append(("NOTE", f"{FILE}: {len(extra['gaps'])} CartoCiudad routes (Hospital, Urgencias) take more than "
                                f"{GAP_RATIO:g}× the model's time and {GAP_S // 60} min more, as {ex}"))
        out.append(("NOTE", f"{FILE}: departure points moved to the road by a median of {extra['snap_km']['median']} km "
                            f"(p90 {extra['snap_km']['p90']}, max {extra['snap_km']['max']})"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad[:8]) + (f" (+{len(bad) - 8})" if len(bad) > 8 else ""))]
    return out + [("PASS", f"{FILE}: {len(cells)} departure points, {len(hops['to'])} hops within {doc['ring']} hexes, "
                           f"each slower than 130 km/h and longer than its line, via chains contiguous, no two in one place, the peninsula "
                           f"one network, hex graph ÷ real graph median {hg['median']} (p90 {hg['p90']}), "
                           f"{size / 1e6:.2f} MB gzipped")]
