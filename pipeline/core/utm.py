"""UTM coordinates of ETRS89 (GRS80 ellipsoid, EPSG:25828–25831) to longitude and latitude and back.

The transverse Mercator of Krüger's series in the third flattening n, to n³ (Karney 2011, "Transverse Mercator with
an accuracy of a few nanometers", J. Geodesy 85: the forward series eq. 7-8 and 11, the inverse eq. 6-7 and 11-12, the
form most references reproduce): errors stay under a millimetre within 1,000 km of the central meridian, far below a 10 km hex. ETRS89 is
taken as WGS84, as the map's other sources do (they differ by under a metre in Spain).
"""

from __future__ import annotations

import math

A = 6378137.0  # GRS80 semi-major axis, metres
F = 1 / 298.257222101  # GRS80 flattening
K0 = 0.9996  # UTM scale on the central meridian
E0 = 500000.0  # false easting, metres

_n = F / (2 - F)
_A = A / (1 + _n) * (1 + _n ** 2 / 4 + _n ** 4 / 64)
_BETA = (_n / 2 - 2 * _n ** 2 / 3 + 37 * _n ** 3 / 96, _n ** 2 / 48 + _n ** 3 / 15, 17 * _n ** 3 / 480)
_ALPHA = (_n / 2 - 2 * _n ** 2 / 3 + 5 * _n ** 3 / 16, 13 * _n ** 2 / 48 - 3 * _n ** 3 / 5, 61 * _n ** 3 / 240)
_DELTA = (2 * _n - 2 * _n ** 2 / 3 - 2 * _n ** 3, 7 * _n ** 2 / 3 - 8 * _n ** 3 / 5, 56 * _n ** 3 / 15)


def utm_to_lonlat(e: float, n: float, zone: int = 30) -> tuple[float, float]:
    """(lon, lat) in degrees of easting `e` and northing `n` (metres, northern hemisphere) in UTM `zone`."""
    xi, eta = n / (K0 * _A), (e - E0) / (K0 * _A)
    xi1 = xi - sum(b * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    eta1 = eta - sum(b * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    chi = math.asin(math.sin(xi1) / math.cosh(eta1))
    lat = chi + sum(d * math.sin(2 * j * chi) for j, d in enumerate(_DELTA, 1))
    lon0 = math.radians(6 * zone - 183)
    return math.degrees(lon0 + math.atan2(math.sinh(eta1), math.cos(xi1))), math.degrees(lat)


def lonlat_to_utm(lon: float, lat: float, zone: int) -> tuple[float, float]:
    """(easting, northing) in metres in UTM `zone` (northern hemisphere) of a point in degrees; the zone is given, not
    derived from `lon`, so a point can be written in a neighbouring zone's grid."""
    phi, lam = math.radians(lat), math.radians(lon) - math.radians(6 * zone - 183)
    e = 2 * math.sqrt(_n) / (1 + _n)  # the first eccentricity
    t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
    xi1, eta1 = math.atan2(t, math.cos(lam)), math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    xi = xi1 + sum(a * math.sin(2 * j * xi1) * math.cosh(2 * j * eta1) for j, a in enumerate(_ALPHA, 1))
    eta = eta1 + sum(a * math.cos(2 * j * xi1) * math.sinh(2 * j * eta1) for j, a in enumerate(_ALPHA, 1))
    return E0 + K0 * _A * eta, K0 * _A * xi
