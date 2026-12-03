"""A solar eclipse's local circumstances from its polynomial Besselian elements (NASA, pipeline/sources/es/nasa_eclipses.py):
the only astronomy of the repository besides the sun lens's solar.js (DECISIONS A170, E453).

The method is the classical one (Explanatory Supplement to the Astronomical Almanac, ch. 8; Meeus, Elements of Solar
Eclipses): the observer's place on the fundamental plane (ξ, η, ζ) against the shadow axis (x, y); the maximum is
where the axis is nearest, found by Newton's method; the contacts where that distance equals the penumbra's radius L1
(first and fourth) or the umbra's |L2| (second and third), each refined by Newton from the maximum, MAX_PASSES times.
The observer is at sea level (height 0, as the sun lens: E84) on the WGS 84 ellipsoid (b/a = FLATTENING). Times are
UTC seconds from 00:00 of the eclipse's date: TDT minus NASA's ΔT as published (`dt_s`; IERS gives about 69 s for
2026, so the map runs a couple of seconds ahead of an observed ΔT; see E456).

The covered share of the Sun is the area two discs overlap, the Sun's radius (L1 + L2) / 2 and the Moon's
(L1 − L2) / 2 at the observer, over the Sun's area. The Sun's altitude comes from the same elements (d and the hour
angle μ + λ − 1.002738 · 15″ · ΔT); sunrise and sunset are when the Sun's centre is SUN_ALTITUDE below a sea-level
horizon (NOAA's convention, the sun lens's). The visible maximum is the maximum, or the sunset when the Sun sets
first; the visible central duration is the central phase clipped to the Sun above the horizon.

No build(): a helper of spain_eclipses.py and tests/test_besselian.py.
"""

from __future__ import annotations

import math

RAD = math.pi / 180
FLATTENING = 0.99664719  # b/a of the WGS 84 ellipsoid
HOUR_ANGLE_DT = 0.00417807  # degrees of hour angle per second of ΔT (1.002738 × 15 / 3600)
SUN_ALTITUDE = -0.833  # degrees: the Sun's centre at sunrise and sunset (refraction and semi-diameter)
MAX_PASSES = 8  # Newton steps for the maximum and for each contact
BISECT_PASSES = 40  # for sunrise and sunset, to well under a second


def poly(c: list[float], t: float) -> float:
    return sum(a * t ** i for i, a in enumerate(c))


def dpoly(c: list[float], t: float) -> float:
    return sum(i * a * t ** (i - 1) for i, a in enumerate(c) if i)


def at(e: dict, t: float) -> dict:
    """The elements at t hours from t0 (TDT) and their hourly rates: x, y, d (deg), l1, l2, mu (deg), dx, dy, dd (rad
    per hour), dmu (rad per hour)."""
    out = {k: poly(e[k], t) for k in ("x", "y", "d", "l1", "l2", "mu")}
    out.update(dx=dpoly(e["x"], t), dy=dpoly(e["y"], t), dd=dpoly(e["d"], t) * RAD, dmu=e["mu"][1] * RAD)
    return out


def utc(e: dict, t: float) -> float:
    """t hours from t0 (TDT) → UTC seconds from 00:00 of the date."""
    return (e["t0_tdt"] + t) * 3600 - e["dt_s"]


def hours(e: dict, s: float) -> float:
    """UTC seconds from 00:00 of the date → hours from t0 (TDT)."""
    return (s + e["dt_s"]) / 3600 - e["t0_tdt"]


class Observer:
    """A place at sea level: latitude and longitude in degrees (east positive)."""

    def __init__(self, lat: float, lon: float):
        u = math.atan(FLATTENING * math.tan(lat * RAD))
        self.lat, self.lon = lat, lon
        self.rs, self.rc = FLATTENING * math.sin(u), math.cos(u)

    def state(self, e: dict, t: float) -> dict:
        """The shadow against the observer at t: u, v (axis minus observer), a, b (their rates), L1, L2 (the cones'
        radii at the observer) and the Sun's altitude in degrees."""
        el = at(e, t)
        h = (el["mu"] + self.lon - HOUR_ANGLE_DT * e["dt_s"]) * RAD
        d = el["d"] * RAD
        xi = self.rc * math.sin(h)
        eta = self.rs * math.cos(d) - self.rc * math.sin(d) * math.cos(h)
        zeta = self.rs * math.sin(d) + self.rc * math.cos(d) * math.cos(h)
        dxi = el["dmu"] * self.rc * math.cos(h)
        deta = el["dmu"] * xi * math.sin(d) - zeta * el["dd"]
        alt = math.asin(math.sin(d) * math.sin(self.lat * RAD) + math.cos(d) * math.cos(self.lat * RAD) * math.cos(h))
        return {"u": el["x"] - xi, "v": el["y"] - eta, "a": el["dx"] - dxi, "b": el["dy"] - deta,
                "L1": el["l1"] - zeta * e["tan_f1"], "L2": el["l2"] - zeta * e["tan_f2"], "alt": alt / RAD}


def obscuration(m: float, l1: float, l2: float) -> float:
    """The share of the Sun's disc the Moon covers: the discs' overlap over the Sun's area, with the Sun's radius
    (L1 + L2) / 2, the Moon's (L1 − L2) / 2 and their centres m apart."""
    rs, rm = (l1 + l2) / 2, (l1 - l2) / 2
    if m >= rs + rm:
        return 0.0
    if m <= abs(rm - rs):
        return 1.0 if rm >= rs else (rm / rs) ** 2
    a = rs * rs * math.acos((m * m + rs * rs - rm * rm) / (2 * m * rs))
    b = rm * rm * math.acos((m * m + rm * rm - rs * rs) / (2 * m * rm))
    c = 0.5 * math.sqrt((-m + rs + rm) * (m + rs - rm) * (m - rs + rm) * (m + rs + rm))
    return min(1.0, (a + b - c) / (math.pi * rs * rs))


def _maximum(e: dict, o: Observer) -> float:
    t = 0.0
    for _ in range(MAX_PASSES):
        s = o.state(e, t)
        t -= (s["u"] * s["a"] + s["v"] * s["b"]) / (s["a"] ** 2 + s["b"] ** 2)
    return t


def _contact(e: dict, o: Observer, radius: str, sign: int, t: float) -> float | None:
    """The contact on the `radius` cone ("L1" or "L2") before (sign −1) or after (+1) the maximum t; None when the
    shadow never reaches that radius."""
    for _ in range(MAX_PASSES):
        s = o.state(e, t)
        n = math.hypot(s["a"], s["b"])
        r = abs(s[radius])
        q = (s["a"] * s["v"] - s["u"] * s["b"]) / (n * r)
        if abs(q) > 1:
            return None
        t += -(s["u"] * s["a"] + s["v"] * s["b"]) / n ** 2 + sign * r / n * math.sqrt(1 - q * q)
    return t


def _crossing(e: dict, o: Observer, t0: float, t1: float) -> float:
    """The hour between t0 and t1 at which the Sun's altitude crosses SUN_ALTITUDE (one sign change between them)."""
    f = lambda t: o.state(e, t)["alt"] - SUN_ALTITUDE  # noqa: E731
    lo, hi, flo = t0, t1, f(t0)
    for _ in range(BISECT_PASSES):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def local(e: dict, lat: float, lon: float) -> dict | None:
    """The eclipse at a place at sea level, or None when it is not eclipsed there at all:
    {c1, c2, max, c3, c4: UTC seconds (c2, c3 None outside the central path), mag (at the maximum, (L1 − m) /
    (L1 + L2)), obs (covered share at the maximum), alt (Sun's altitude at the maximum, degrees), rise, set (UTC
    seconds when the Sun rises or sets between the first and the fourth contact, else None), up (whether the Sun is
    above the horizon at some moment of the eclipse), vmax (the visible maximum: the maximum, or the sunset or sunrise
    nearest it while the Sun is up), vobs (covered share at vmax), dur (central seconds with the Sun up)}."""
    o = Observer(lat, lon)
    tm = _maximum(e, o)
    s = o.state(e, tm)
    m = math.hypot(s["u"], s["v"])
    if m >= s["L1"]:
        return None
    t1, t4 = _contact(e, o, "L1", -1, tm), _contact(e, o, "L1", +1, tm)
    t2 = t3 = None
    if m < abs(s["L2"]):
        t2, t3 = _contact(e, o, "L2", -1, tm), _contact(e, o, "L2", +1, tm)
    alt_of = lambda t: o.state(e, t)["alt"] - SUN_ALTITUDE  # noqa: E731
    a1, a4 = alt_of(t1), alt_of(t4)
    rise = _crossing(e, o, t1, t4) if a1 < 0 <= a4 else None
    sset = _crossing(e, o, t1, t4) if a1 >= 0 > a4 else None
    up = a1 >= 0 or a4 >= 0
    lo, hi = (rise if rise is not None else t1), (sset if sset is not None else t4)
    vmax = min(max(tm, lo), hi)
    sv = o.state(e, vmax)
    dur = 0.0
    if t2 is not None and t3 is not None and up:
        dur = max(0.0, min(t3, hi) - max(t2, lo)) * 3600
    return {
        "c1": utc(e, t1), "c2": None if t2 is None else utc(e, t2), "max": utc(e, tm),
        "c3": None if t3 is None else utc(e, t3), "c4": utc(e, t4),
        "mag": (s["L1"] - m) / (s["L1"] + s["L2"]), "obs": obscuration(m, s["L1"], s["L2"]), "alt": s["alt"],
        "rise": None if rise is None else utc(e, rise), "set": None if sset is None else utc(e, sset), "up": up,
        "vmax": utc(e, vmax), "vobs": obscuration(math.hypot(sv["u"], sv["v"]), sv["L1"], sv["L2"]) if up else 0.0,
        "dur": dur,
    }


def sun_set(e: dict, lat: float, lon: float, s0: float, s1: float) -> float | None:
    """The sunset between UTC seconds s0 and s1 at a place at sea level, or None (for tests against IGN's)."""
    o = Observer(lat, lon)
    t0, t1 = hours(e, s0), hours(e, s1)
    if not (o.state(e, t0)["alt"] >= SUN_ALTITUDE > o.state(e, t1)["alt"]):
        return None
    return utc(e, _crossing(e, o, t0, t1))


def central(e: dict, lat: float, lon: float) -> bool:
    """Whether the place lies inside the central path (the umbra or antumbra reaches it at the maximum), Sun up or not."""
    o = Observer(lat, lon)
    s = o.state(e, _maximum(e, o))
    return math.hypot(s["u"], s["v"]) < abs(s["L2"])


EDGE_DIRECTIONS = 16
KM_PER_DEG = 111.2


def edge_km(e: dict, lat: float, lon: float, top: int = 30) -> float:
    """The radius, in whole km up to `top`, of the smallest circle around the place on which some point lies on the
    other side of the central path's limit (EDGE_DIRECTIONS points per circle); infinity when none does."""
    inside = central(e, lat, lon)
    for r in range(1, top + 1):
        for k in range(EDGE_DIRECTIONS):
            a = 2 * math.pi * k / EDGE_DIRECTIONS
            dlat = r / KM_PER_DEG * math.cos(a)
            dlon = r / (KM_PER_DEG * math.cos(lat * RAD)) * math.sin(a)
            if central(e, lat + dlat, lon + dlon) != inside:
                return float(r)
    return math.inf
