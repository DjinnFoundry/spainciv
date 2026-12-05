"""Small, dependency-free geometry helpers.

Everything on the map lives in "map km": an equal-area projection of the country (Albers for the contiguous
US, Lambert azimuthal for Spain; see pipeline/countries), shifted so the top-left of the map is (0, 0) and y
points *down* (like screen coordinates). Both the hex grid and the browser use this space.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from typing import IO, Iterable, Iterator

R_EARTH_KM = 6371.0088


class Albers:
    """Albers equal-area conic, standard USGS parameters for the lower 48."""

    def __init__(self, lat1=29.5, lat2=45.5, lat0=37.5, lon0=-96.0):
        self.params = {"lat1": lat1, "lat2": lat2, "lat0": lat0, "lon0": lon0}
        p1, p2, p0 = map(math.radians, (lat1, lat2, lat0))
        self.lon0 = math.radians(lon0)
        self.n = (math.sin(p1) + math.sin(p2)) / 2
        self.c = math.cos(p1) ** 2 + 2 * self.n * math.sin(p1)
        self.rho0 = R_EARTH_KM * math.sqrt(self.c - 2 * self.n * math.sin(p0)) / self.n

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        rho = R_EARTH_KM * math.sqrt(self.c - 2 * self.n * math.sin(math.radians(lat))) / self.n
        theta = self.n * (math.radians(lon) - self.lon0)
        return rho * math.sin(theta), self.rho0 - rho * math.cos(theta)

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """Albers km → (lon, lat)."""
        dy = self.rho0 - y
        rho = math.hypot(x, dy)
        theta = math.atan2(x, dy)
        s = (self.c - (rho * self.n / R_EARTH_KM) ** 2) / (2 * self.n)
        return math.degrees(self.lon0 + theta / self.n), math.degrees(math.asin(max(-1.0, min(1.0, s))))

    def to_web(self) -> dict:
        """The projection for the browser (web/js/geo.js), as world.json country.projection describes it."""
        return {"kind": "albers", **self.params, "radius_km": R_EARTH_KM}


class AlbersEllipsoid:
    """Ellipsoidal Albers equal-area (Snyder 1987, eqs. 14-3..14-6), output in metres.

    Defaults are EPSG:5070 (NAD83 / Conus Albers): GRS80, lat0 23, lon0 -96,
    standard parallels 29.5 and 45.5. Used to look up rasters such as NLCD.
    """

    def __init__(self, lat1=29.5, lat2=45.5, lat0=23.0, lon0=-96.0, a=6378137.0, inv_f=298.257222101):
        f = 1 / inv_f
        self.a = a
        self.e2 = f * (2 - f)
        self.e = math.sqrt(self.e2)
        self.lon0 = math.radians(lon0)
        p1, p2, p0 = map(math.radians, (lat1, lat2, lat0))
        m1, m2 = self._m(p1), self._m(p2)
        q1, q2, q0 = self._q(p1), self._q(p2), self._q(p0)
        self.n = (m1 * m1 - m2 * m2) / (q2 - q1)
        self.c = m1 * m1 + self.n * q1
        self.rho0 = a * math.sqrt(self.c - self.n * q0) / self.n

    def _m(self, phi: float) -> float:
        s = math.sin(phi)
        return math.cos(phi) / math.sqrt(1 - self.e2 * s * s)

    def _q(self, phi: float) -> float:
        s, e = math.sin(phi), self.e
        return (1 - self.e2) * (s / (1 - self.e2 * s * s) - math.log((1 - e * s) / (1 + e * s)) / (2 * e))

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        rho = self.a * math.sqrt(self.c - self.n * self._q(math.radians(lat))) / self.n
        theta = self.n * (math.radians(lon) - self.lon0)
        return rho * math.sin(theta), self.rho0 - rho * math.cos(theta)


class LambertAzimuthal:
    """Lambert azimuthal equal-area, spherical (Snyder 1987, eqs. 24-2..24-4 and 20-14..20-18), output in km.

    The map projection for countries far from the Albers belt: centred on the country, so north stays up.
    """

    def __init__(self, lat0: float, lon0: float):
        self.lat0, self.lon0 = lat0, lon0
        self._p0, self._l0 = math.radians(lat0), math.radians(lon0)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        p, dl = math.radians(lat), math.radians(lon) - self._l0
        sp0, cp0 = math.sin(self._p0), math.cos(self._p0)
        k = math.sqrt(2 / (1 + sp0 * math.sin(p) + cp0 * math.cos(p) * math.cos(dl)))
        return (
            R_EARTH_KM * k * math.cos(p) * math.sin(dl),
            R_EARTH_KM * k * (cp0 * math.sin(p) - sp0 * math.cos(p) * math.cos(dl)),
        )

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """km → (lon, lat)."""
        rho = math.hypot(x, y)
        if rho == 0:
            return self.lon0, self.lat0
        c = 2 * math.asin(min(1.0, rho / (2 * R_EARTH_KM)))
        sp0, cp0, sc, cc = math.sin(self._p0), math.cos(self._p0), math.sin(c), math.cos(c)
        lat = math.asin(max(-1.0, min(1.0, cc * sp0 + y * sc * cp0 / rho)))
        lon = self._l0 + math.atan2(x * sc, rho * cp0 * cc - y * sp0 * sc)
        return math.degrees(lon), math.degrees(lat)

    def to_web(self) -> dict:
        return {"kind": "laea", "lat0": self.lat0, "lon0": self.lon0, "radius_km": R_EARTH_KM}


class LambertAzimuthalEllipsoid:
    """Ellipsoidal Lambert azimuthal equal-area (Snyder 1987, eqs. 3-12, 24-11..24-14), output in metres.

    Defaults are EPSG:3035 (ETRS89-extended / LAEA Europe): GRS80, centre 52°N 10°E, false easting 4,321 km and
    false northing 3,210 km. Used to look up rasters published in EPSG:3035, such as CORINE Land Cover.
    """

    def __init__(self, lat0=52.0, lon0=10.0, false_e=4321000.0, false_n=3210000.0, a=6378137.0, inv_f=298.257222101):
        f = 1 / inv_f
        self.a, self.e2 = a, f * (2 - f)
        self.e = math.sqrt(self.e2)
        self.lon0, self.fe, self.fn = math.radians(lon0), false_e, false_n
        p0 = math.radians(lat0)
        self.qp = self._q(math.pi / 2)
        self.rq = a * math.sqrt(self.qp / 2)
        self.b0 = math.asin(self._q(p0) / self.qp)
        m0 = math.cos(p0) / math.sqrt(1 - self.e2 * math.sin(p0) ** 2)
        self.d = a * m0 / (self.rq * math.cos(self.b0))

    def _q(self, phi: float) -> float:
        s, e = math.sin(phi), self.e
        return (1 - self.e2) * (s / (1 - self.e2 * s * s) - math.log((1 - e * s) / (1 + e * s)) / (2 * e))

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        beta = math.asin(max(-1.0, min(1.0, self._q(math.radians(lat)) / self.qp)))
        dl = math.radians(lon) - self.lon0
        sb0, cb0 = math.sin(self.b0), math.cos(self.b0)
        b = self.rq * math.sqrt(2 / (1 + sb0 * math.sin(beta) + cb0 * math.cos(beta) * math.cos(dl)))
        x = b * self.d * math.cos(beta) * math.sin(dl)
        y = b / self.d * (cb0 * math.sin(beta) - sb0 * math.cos(beta) * math.cos(dl))
        return self.fe + x, self.fn + y

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """Metres → (lon, lat): Snyder 1987's ellipsoidal inverse (ch. 24: ρ, the angle C_e, the authalic latitude β
        and λ), then the latitude from β by the series of eq. 3-18. Under a millimetre back and forth across Spain
        (tests/test_geo.py). Used to put samples of maps published in EPSG:3035 on the map (DECISIONS A398)."""
        x, y = x - self.fe, y - self.fn
        rho = math.hypot(x / self.d, self.d * y)
        if rho == 0:
            return math.degrees(self.lon0), self._lat(self.b0)
        ce = 2 * math.asin(min(1.0, rho / (2 * self.rq)))
        sb0, cb0, sc, cc = math.sin(self.b0), math.cos(self.b0), math.sin(ce), math.cos(ce)
        beta = math.asin(max(-1.0, min(1.0, cc * sb0 + self.d * y * sc * cb0 / rho)))
        lon = self.lon0 + math.atan2(x * sc, self.d * rho * cb0 * cc - self.d * self.d * y * sb0 * sc)
        return math.degrees(lon), self._lat(beta)

    def _lat(self, beta: float) -> float:
        """Degrees of latitude of the authalic latitude `beta`: the series of Snyder 1987, eq. 3-18, then one step of
        his iteration 3-16 on q, which takes the series' millimetre down to well under a micrometre."""
        e, e2 = self.e, self.e2
        e4, e6 = e2 * e2, e2 * e2 * e2
        phi = (beta + (e2 / 3 + 31 * e4 / 180 + 517 * e6 / 5040) * math.sin(2 * beta)
               + (23 * e4 / 360 + 251 * e6 / 3780) * math.sin(4 * beta) + 761 * e6 / 45360 * math.sin(6 * beta))
        q, s = self.qp * math.sin(beta), math.sin(phi)
        w = 1 - e2 * s * s
        phi += w * w / (2 * math.cos(phi)) * (q / (1 - e2) - s / w + math.log((1 - e * s) / (1 + e * s)) / (2 * e))
        return math.degrees(phi)


@dataclass(frozen=True)
class Inset:
    """A region drawn away from where it really is (e.g. the Canary Islands in a box off the coast).

    Points inside the lon/lat window are projected and then shifted by (dx, dy) km in the base projection's
    plane (y up). `box` is the shifted window's extent in that plane, so the inverse knows which points to
    shift back. Build one with Inset.make().
    """

    name: str
    lon: tuple[float, float]
    lat: tuple[float, float]
    dx: float
    dy: float
    box: tuple[float, float, float, float]

    @classmethod
    def make(cls, base, name: str, lon: tuple[float, float], lat: tuple[float, float], dx: float, dy: float) -> "Inset":
        pts = [base(lon[0] + (lon[1] - lon[0]) * i / 20, lat[0] + (lat[1] - lat[0]) * j / 20) for i in range(21) for j in range(21)]
        xs, ys = [p[0] + dx for p in pts], [p[1] + dy for p in pts]
        return cls(name, lon, lat, dx, dy, (min(xs), min(ys), max(xs), max(ys)))

    def holds(self, lon: float, lat: float) -> bool:
        return self.lon[0] <= lon <= self.lon[1] and self.lat[0] <= lat <= self.lat[1]

    def to_dict(self) -> dict:
        return {"name": self.name, "lon": list(self.lon), "lat": list(self.lat), "dx": self.dx, "dy": self.dy, "box": list(self.box)}


class InsetProjection:
    """A base projection (km, y up) with insets: lon/lat in an inset's window is shifted into its box."""

    def __init__(self, base, insets: list[Inset]):
        self.base, self.insets = base, list(insets)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self.base(lon, lat)
        for s in self.insets:
            if s.holds(lon, lat):
                return x + s.dx, y + s.dy
        return x, y

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        for s in self.insets:
            x0, y0, x1, y1 = s.box
            if x0 <= x <= x1 and y0 <= y <= y1:
                lon, lat = self.base.inverse(x - s.dx, y - s.dy)
                if s.holds(lon, lat):
                    return lon, lat
        return self.base.inverse(x, y)

    def occluded(self, lon: float, lat: float) -> bool:
        """True for a real point outside every inset window that the projection puts inside an inset's box (the sea
        under the Canary box): data there would mix with the inset's."""
        if any(s.holds(lon, lat) for s in self.insets):
            return False
        x, y = self.base(lon, lat)
        return any(s.box[0] <= x <= s.box[2] and s.box[1] <= y <= s.box[3] for s in self.insets)

    def to_web(self) -> dict:
        return {**self.base.to_web(), "insets": [s.to_dict() for s in self.insets]}


@dataclass
class MapProjection:
    """lon/lat → map km (origin top-left, y down).

    `base` is any projection in km with y up (`__call__` and `inverse`); the default is the US Albers.
    """

    min_x: float
    max_y: float
    margin: float
    base: object = None

    def __post_init__(self):
        if self.base is None:
            self.base = Albers()

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self.base(lon, lat)
        return x - self.min_x + self.margin, self.max_y - y + self.margin

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """map km → (lon, lat)."""
        return self.base.inverse(x + self.min_x - self.margin, self.max_y + self.margin - y)

    def occluded(self, lon: float, lat: float) -> bool:
        """True when the point is hidden under an inset box (see InsetProjection.occluded)."""
        occ = getattr(self.base, "occluded", None)
        return bool(occ and occ(lon, lat))

    def to_dict(self) -> dict:
        return {"min_x": self.min_x, "max_y": self.max_y, "margin": self.margin}


def ring_contains(ring: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class EdgeBands:
    """The edges of some rings sorted into horizontal bands, for many even-odd tests: a point tests only the edges of
    its band, with ring_contains's own arithmetic and edge order, so odd(x, y) is the parity ring_contains gives summed
    over the rings (one ring: ring_contains itself). A band holds every edge whose y range meets it."""

    def __init__(self, rings: Iterable[list[tuple[float, float]]]):
        # (current, previous) point of each edge, as ring_contains pairs them; level edges never cross a point's row
        edges = [(xi, yi, xj, yj) for ring in rings for (xj, yj), (xi, yi) in zip(ring[-1:] + ring[:-1], ring) if yi != yj]
        ys = [e[1] for e in edges] + [e[3] for e in edges]
        self.y0 = min(ys, default=0.0)
        span = max(ys, default=0.0) - self.y0
        self.n = max(1, math.isqrt(len(edges)))
        self.h = span / self.n if span > 0 else 1.0
        self.bands: list[list[tuple[float, float, float, float]]] = [[] for _ in range(self.n)]
        for e in edges:
            lo, hi = (e[1], e[3]) if e[1] < e[3] else (e[3], e[1])
            for b in range(self.band(lo), self.band(hi) + 1):
                self.bands[b].append(e)

    def band(self, y: float) -> int:
        return min(self.n - 1, max(0, int((y - self.y0) / self.h)))

    def odd(self, x: float, y: float) -> bool:
        inside = False
        for xi, yi, xj, yj in self.bands[self.band(y)]:
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
        return inside


class RingIndex:
    """Which of many rings hold a point, for many points: the rings' boxes bucketed on a square grid and each ring's
    EdgeBands built the first time a point falls in its box. containing(x, y) gives what testing ring_contains on every
    ring whose box (bounds included) holds the point gives, without looking at the others."""

    def __init__(self, rings: list[list[tuple[float, float]]]):
        self.rings = rings
        self.boxes = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r))
                      for r in rings]
        x0, y0 = min((b[0] for b in self.boxes), default=0.0), min((b[1] for b in self.boxes), default=0.0)
        x1, y1 = max((b[2] for b in self.boxes), default=0.0), max((b[3] for b in self.boxes), default=0.0)
        self.cell = max(x1 - x0, y1 - y0) / max(1, math.isqrt(len(rings))) or 1.0
        self.buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, (a, b, c, d) in enumerate(self.boxes):
            for gx in range(math.floor(a / self.cell), math.floor(c / self.cell) + 1):
                for gy in range(math.floor(b / self.cell), math.floor(d / self.cell) + 1):
                    self.buckets[(gx, gy)].append(k)
        self.bands: dict[int, EdgeBands] = {}

    def containing(self, x: float, y: float) -> Iterator[int]:
        """The index of each ring that holds (x, y), in index order."""
        for k in self.buckets.get((math.floor(x / self.cell), math.floor(y / self.cell)), ()):
            a, b, c, d = self.boxes[k]
            if a <= x <= c and b <= y <= d:
                bands = self.bands.get(k)
                if bands is None:
                    bands = self.bands[k] = EdgeBands([self.rings[k]])
                if bands.odd(x, y):
                    yield k


def ring_area(ring: list[tuple[float, float]]) -> float:
    """Signed shoelace area of a ring, in its own units (positive when counter-clockwise)."""
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2


def ring_centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    """Planar centroid of a ring (its first point if it has no area). On lon/lat rings the distortion is negligible at
    the scale of a municipality."""
    a = ring_area(ring)
    if a == 0:
        return ring[0]
    cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return cx / (6 * a), cy / (6 * a)


def ring_edges(rings: Iterable[list[tuple[float, float]]]) -> Iterator[tuple[tuple, tuple]]:
    """Every edge (a, b) of the rings, each ring closed."""
    for ring in rings:
        yield from zip(ring, ring[1:] + ring[:1])


def row_crossings(rings: Iterable[list[tuple[float, float]]], dy: float, offset: float = 0.0) -> dict[int, list[float]]:
    """Scanline: for each row k (y = (k + offset)·dy) the edges cross, the sorted x of the crossings. A point of a row
    is inside (even-odd rule, holes included) when an odd number of them lie left of it. Half-open in y, like
    ring_contains, so a vertex on a row counts once."""
    rows: dict[int, list[float]] = {}
    for (x1, y1), (x2, y2) in ring_edges(rings):
        if y1 == y2:
            continue
        lo, hi = sorted((y1, y2))
        for k in range(math.ceil(lo / dy - offset), math.ceil(hi / dy - offset)):
            y = (k + offset) * dy
            rows.setdefault(k, []).append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    for xs in rows.values():
        xs.sort()
    return rows


def _sampled(ring: list[tuple[float, float]], step: float) -> bool:
    """True when a scanline sample of polygon_cells ((j + ½)·step, (k + ½)·step) falls inside the ring alone."""
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    if math.ceil(min(ys) / step - 0.5) >= math.ceil(max(ys) / step - 0.5) or \
            math.ceil(min(xs) / step - 0.5) >= math.ceil(max(xs) / step - 0.5):
        return False
    return any(math.ceil(a / step - 0.5) < math.ceil(b / step - 0.5)
               for row in row_crossings([ring], step, 0.5).values() for a, b in zip(row[::2], row[1::2]))


def polygon_cells(rings: list[list[tuple[float, float]]], area: float, grid, step_km: float) -> dict[int, float]:
    """`area` (in any unit) of a polygon shared among the grid cells it covers. The polygon is sampled on a square
    lattice every `step_km` (scanline, holes left out by the even-odd rule) and each sample weighs step_km²; a ring
    no sample falls in weighs its own area (minus it for a hole: a ring inside an odd number of the others) in the
    cell of its centroid. Each cell takes `area` × its weight ÷ the total weight, so the cells add up to `area`
    (cells off the grid are left out and the rest share their part). `rings` are in map km; `grid` is a HexGrid."""
    weights: dict[int, float] = {}
    cell = step_km * step_km
    for k, xs in row_crossings(rings, step_km, 0.5).items():
        y = (k + 0.5) * step_km
        for a, b in zip(xs[::2], xs[1::2]):
            for j in range(math.ceil(a / step_km - 0.5), math.ceil(b / step_km - 0.5)):
                c = grid.cell_at((j + 0.5) * step_km, y)
                if c >= 0:
                    weights[c] = weights.get(c, 0.0) + cell
    index = None
    for i, ring in enumerate(rings):
        if len(ring) < 3 or _sampled(ring, step_km):
            continue
        a = abs(ring_area(ring))
        c = grid.cell_at(*ring_centroid(ring))
        if a == 0 or c < 0:
            continue
        if index is None:
            index = RingIndex(rings)
        hole = sum(j != i for j in index.containing(*ring[0])) % 2
        weights[c] = weights.get(c, 0.0) + (-a if hole else a)
    weights = {c: w for c, w in weights.items() if w > 0}
    total = sum(weights.values())
    return {c: area * w / total for c, w in weights.items()} if total else {}


def simplify(ring: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """A ring (or line) with fewer points, Douglas-Peucker: the first and last points stay, and a point between two kept
    ones goes when it lies within `tol` (in the ring's units) of the segment that joins them. Iterative, so a ring of
    millions of points does not hit the recursion limit, and deterministic. A result of fewer than 4 points (no longer
    a closed ring with an area) gives the ring back unchanged. DECISIONS A135."""
    n = len(ring)
    if n < 5:
        return list(ring)
    keep = [False] * n
    keep[0] = keep[-1] = True
    tol2 = tol * tol
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = ring[a], ring[b]
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        far, at = -1.0, -1
        for i in range(a + 1, b):
            px, py = ring[i]
            if length2 == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
                d = (ax + t * dx - px) ** 2 + (ay + t * dy - py) ** 2
            if d > far:
                far, at = d, i
        if far > tol2:
            keep[at] = True
            stack += [(a, at), (at, b)]
    out = [p for p, k in zip(ring, keep) if k]
    return out if len(out) >= 4 else list(ring)


KM_PER_DEG_LAT = 110.57  # a degree of latitude, and of longitude at the equator, in km (flat-earth distances)
KM_PER_DEG_LON = 111.32


def lonlat_scale(lat: float) -> tuple[float, float]:
    """km per degree of longitude and of latitude at `lat`, for flat-earth distances over a few km."""
    return KM_PER_DEG_LON * math.cos(math.radians(lat)), KM_PER_DEG_LAT


def flat_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance in km between two lon/lat points, flat-earth at their mean latitude (fine over a few km)."""
    kx, ky = lonlat_scale((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * kx, (a[1] - b[1]) * ky)


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km between two lon/lat points on a sphere of radius R_EARTH_KM (the haversine
    formula)."""
    (lon1, lat1), (lon2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH_KM * math.asin(math.sqrt(min(1.0, h)))


def segment_distance(p: tuple[float, float], a: tuple, b: tuple, kx: float = 1.0, ky: float = 1.0) -> float:
    """Distance from p to the segment a-b, the x and y offsets scaled by kx and ky: 1 and 1 in map km, lonlat_scale
    of p's latitude for lon/lat points in km."""
    ax, ay, bx, by = (a[0] - p[0]) * kx, (a[1] - p[1]) * ky, (b[0] - p[0]) * kx, (b[1] - p[1]) * ky
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx, ay + t * dy)


def spread_mean(points: list[tuple[float, float]], limit_km: float) -> tuple[float, float] | None:
    """One place from lon/lat points that may be the same place (a thing mapped in pieces, or twice): their mean,
    rounded to 5 decimals, when they all lie within `limit_km` of each other (flat_km), else None (two places of one
    name). None for no points."""
    if not points or any(flat_km(p, q) > limit_km for p in points for q in points):
        return None
    lon, lat = (round(sum(axis) / len(points), 5) for axis in zip(*points))
    return lon, lat


class Shape:
    """A (multi)polygon as a bag of rings; even-odd rule handles holes."""

    def __init__(self, rings: Iterable[list[tuple[float, float]]]):
        self.rings = [r for r in rings if len(r) >= 3]
        xs = [p[0] for r in self.rings for p in r] or [0]
        ys = [p[1] for r in self.rings for p in r] or [0]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))
        self.edges: EdgeBands | None = None  # built on the first point inside the box

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        if self.edges is None:
            self.edges = EdgeBands(self.rings)
        return self.edges.odd(x, y)

    def distance(self, x: float, y: float, kx: float = 1.0, ky: float = 1.0) -> float:
        """0 inside; outside, the distance to the nearest edge (segment_distance, with its kx and ky)."""
        if self.contains(x, y):
            return 0.0
        return min((segment_distance((x, y), a, b, kx, ky) for a, b in ring_edges(self.rings)), default=math.inf)


class ShapeIndex:
    """Bucket shapes by coarse grid square so point lookups only test a few shapes."""

    def __init__(self, shapes: list[Shape], cell_km: float = 100.0):
        self.shapes = shapes
        self.cell = cell_km
        self.buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, s in enumerate(shapes):
            x0, y0, x1, y1 = s.bbox
            for gx in range(int(x0 // cell_km), int(x1 // cell_km) + 1):
                for gy in range(int(y0 // cell_km), int(y1 // cell_km) + 1):
                    self.buckets[(gx, gy)].append(k)

    def locate(self, x: float, y: float) -> int:
        for k in self.buckets.get((int(x // self.cell), int(y // self.cell)), ()):
            if self.shapes[k].contains(x, y):
                return k
        return -1


# --- file formats -----------------------------------------------------------

KML_NS = "{http://www.opengis.net/kml/2.2}"


def read_kml_placemarks(fileobj: IO[bytes]) -> Iterator[tuple[dict, list[list[tuple[float, float]]]]]:
    """Yield (properties, rings) for each Placemark in a Census cartographic KML."""
    for _, el in ET.iterparse(fileobj):
        if el.tag != KML_NS + "Placemark":
            continue
        props = {sd.get("name"): (sd.text or "") for sd in el.iter(KML_NS + "SimpleData")}
        rings = []
        for coords in el.iter(KML_NS + "coordinates"):
            pts = []
            for tok in (coords.text or "").split():
                lon, lat = tok.split(",")[:2]
                pts.append((round(float(lon), 5), round(float(lat), 5)))
            rings.append(pts)
        yield props, rings
        el.clear()


def geojson_rings(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in ring] for poly in polys for ring in poly]


def geojson_lines(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    lines = [c] if t == "LineString" else c if t == "MultiLineString" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in line] for line in lines]


def load_geojson(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def bbox_intersects(points: Iterable[tuple[float, float]], bbox: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = bbox
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points)
