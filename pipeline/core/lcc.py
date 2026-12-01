"""Lambert Conic Conformal with two standard parallels (EPSG method 9802) on an ellipsoid, forward and inverse.

The formulas of Snyder (1987), "Map Projections: A Working Manual", USGS Professional Paper 1395, pp. 107–109, in
the form of IOGP Publication 373-7-2 (Geomatics Guidance Note 7, part 2, September 2019, §3.1.1.1), whose worked
example (NAD27 / Texas South Central) tests/test_lcc.py reproduces. The inverse iterates the conformal latitude until
it moves less than 1e-12 rad. Units follow the semi-major axis: metres for EPSG3034.

EPSG3034 is ETRS89 / LCC Europe (GRS80), the projection of the Universitat de Lleida's historical railway shapefiles
(sources/es/ferrocarril_historico.py). ETRS89 is taken as WGS84, as in core/utm.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

GRS80_A = 6378137.0
GRS80_F = 1 / 298.257222101
_ITERATIONS = 20


@dataclass(frozen=True)
class LambertConformal2SP:
    a: float  # semi-major axis
    f: float  # flattening
    lat0: float  # latitude of false origin, degrees
    lon0: float  # longitude of false origin, degrees
    lat1: float  # first standard parallel, degrees
    lat2: float  # second standard parallel, degrees
    fe: float = 0.0  # easting at false origin
    fn: float = 0.0  # northing at false origin
    _k: tuple = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        e = math.sqrt(2 * self.f - self.f ** 2)
        m1, m2 = self._m(math.radians(self.lat1), e), self._m(math.radians(self.lat2), e)
        t1, t2 = self._t(math.radians(self.lat1), e), self._t(math.radians(self.lat2), e)
        if self.lat1 == self.lat2:
            n = math.sin(math.radians(self.lat1))
        else:
            n = (math.log(m1) - math.log(m2)) / (math.log(t1) - math.log(t2))
        big_f = m1 / (n * t1 ** n)
        r0 = self.a * big_f * self._t(math.radians(self.lat0), e) ** n
        object.__setattr__(self, "_k", (e, n, big_f, r0))

    @staticmethod
    def _m(phi: float, e: float) -> float:
        return math.cos(phi) / math.sqrt(1 - (e * math.sin(phi)) ** 2)

    @staticmethod
    def _t(phi: float, e: float) -> float:
        es = e * math.sin(phi)
        return math.tan(math.pi / 4 - phi / 2) / ((1 - es) / (1 + es)) ** (e / 2)

    def forward(self, lon: float, lat: float) -> tuple[float, float]:
        """(easting, northing) of lon/lat in degrees."""
        e, n, big_f, r0 = self._k
        r = self.a * big_f * self._t(math.radians(lat), e) ** n
        theta = n * math.radians(lon - self.lon0)
        return self.fe + r * math.sin(theta), self.fn + r0 - r * math.cos(theta)

    def scale(self, lat: float) -> float:
        """The point scale factor at a latitude in degrees (the same along the parallel and the meridian)."""
        e, n, big_f, _ = self._k
        phi = math.radians(lat)
        return self.a * big_f * self._t(phi, e) ** n * n / (self.a * self._m(phi, e))

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """(lon, lat) in degrees of an easting and northing."""
        e, n, big_f, r0 = self._k
        dx, dy = x - self.fe, r0 - (y - self.fn)
        r = math.copysign(math.hypot(dx, dy), n)
        theta = math.atan2(dx, dy) if n > 0 else math.atan2(-dx, -dy)
        t = (r / (self.a * big_f)) ** (1 / n)
        phi = math.pi / 2 - 2 * math.atan(t)
        for _ in range(_ITERATIONS):
            es = e * math.sin(phi)
            nxt = math.pi / 2 - 2 * math.atan(t * ((1 - es) / (1 + es)) ** (e / 2))
            if abs(nxt - phi) < 1e-12:
                phi = nxt
                break
            phi = nxt
        return self.lon0 + math.degrees(theta / n), math.degrees(phi)


# ETRS89 / LCC Europe (EPSG:3034): GRS80, false origin 52°N 10°E, standard parallels 35°N and 65°N.
EPSG3034 = LambertConformal2SP(GRS80_A, GRS80_F, 52.0, 10.0, 35.0, 65.0, 4_000_000.0, 2_800_000.0)
