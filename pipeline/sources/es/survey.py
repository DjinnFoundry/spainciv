"""Weighted survey ratios and their standard errors, with households as clusters (DECISIONS A258).

Shared by the surveys that publish microdata: the Encuesta de Condiciones de Vida (ecv_bienestar) and the Encuesta de
Empleo del Tiempo (ine_eet).

A ratio is R = Σ w·y / Σ w over the people of a domain (a share when y is 0 or 1, a mean otherwise). Its variance is
the with-replacement ultimate-cluster variance of the linearised ratio: each cluster h (a household) adds
z_h = Σ_{i∈h} w_i·(y_i − R), and with m clusters V = m / (m − 1) · Σ z_h² / (Σ w)². Σ z_h² only needs five sums over
the clusters, so a domain's `Moments` are enough, and the moments of "everyone but one region" are the total's less the
region's, with no second pass over the people:

    Σ z_h² = Σ Y_h² − 2R·Σ Y_h·W_h + R²·Σ W_h²     with Y_h = Σ_{i∈h} w_i·y_i and W_h = Σ_{i∈h} w_i

A survey that samples days or seasons apart (strata t) and publishes their weighted mean, Σ_t a_t·R_t with fixed shares
a_t (the time-use survey's average day: four sevenths Monday to Thursday, a seventh each Friday, Saturday and Sunday),
has V = Σ_t a_t²·V_t, the strata being independent samples (`stratified`).
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Iterable, NamedTuple

Z = 1.96  # a 95 % margin is Z standard errors


class Moments(NamedTuple):
    """The sums over the clusters of a domain that its ratio and variance need: the clusters (m), the people (n),
    Σ Y_h, Σ W_h, Σ Y_h², Σ Y_h·W_h, Σ W_h²."""
    m: int = 0
    n: int = 0
    y: float = 0.0
    w: float = 0.0
    yy: float = 0.0
    yw: float = 0.0
    ww: float = 0.0

    def __add__(self, other: "Moments") -> "Moments":  # type: ignore[override]
        return Moments(*(a + b for a, b in zip(self, other)))

    def __sub__(self, other: "Moments") -> "Moments":
        return Moments(*(a - b for a, b in zip(self, other)))


class MomentsVector:
    """The Moments of K variables over the same clusters at once: m, n, Σ W_h and Σ W_h² are shared, Σ Y_h, Σ Y_h² and
    Σ Y_h·W_h are kept per variable. `add` takes one cluster; `[k]` is variable k's Moments. The one place where a
    cluster's sums are defined (`cluster` is its one-variable case)."""

    __slots__ = ("m", "n", "w", "ww", "y", "yy", "yw")

    def __init__(self, k: int):
        self.m = self.n = 0
        self.w = self.ww = 0.0
        self.y, self.yy, self.yw = [0.0] * k, [0.0] * k, [0.0] * k

    def add(self, ys, w: float, n: int = 1) -> "MomentsVector":
        """One cluster: its Y_h = Σ w·y of each variable and its W_h = Σ w over its `n` people."""
        self.m += 1
        self.n += n
        self.w += w
        self.ww += w * w
        y_, yy, yw = self.y, self.yy, self.yw
        for i, y in enumerate(ys):
            if y:
                y_[i] += y
                yy[i] += y * y
                yw[i] += y * w
        return self

    def __getitem__(self, k: int) -> Moments:
        return Moments(self.m, self.n, self.y[k], self.w, self.yy[k], self.yw[k], self.ww)


def cluster(y: float, w: float, n: int = 1) -> Moments:
    """One cluster's moments, from its Y_h = Σ w·y and W_h = Σ w over its `n` people."""
    return MomentsVector(1).add((y,), w, n)[0]


def moments(people: Iterable[tuple[str, float, float]]) -> Moments:
    """The moments of (cluster, weight, y) triples."""
    by: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0])
    for key, w, y in people:
        c = by[key]
        c[0] += w * y
        c[1] += w
        c[2] += 1
    total = Moments()
    for y, w, n in by.values():
        total += cluster(y, w, n)
    return total


def ratio(m: Moments) -> tuple[float, float]:
    """(R, V) of a domain: the ratio and its variance. Raises with fewer than two clusters."""
    if m.m < 2:
        raise ValueError(f"an estimate needs two households or more, got {m.m}")
    r = m.y / m.w
    z2 = max(0.0, m.yy - 2 * r * m.yw + r * r * m.ww)  # never below 0 by rounding
    return r, m.m / (m.m - 1) * z2 / m.w ** 2


def stratified(parts: Iterable[tuple[float, Moments]]) -> tuple[float, float]:
    """(estimate, standard error) of Σ_t a_t·R_t over independent strata, from (a_t, moments of stratum t)."""
    est = var = 0.0
    for a, m in parts:
        r, v = ratio(m)
        est += a * r
        var += a * a * v
    return est, math.sqrt(var)


def estimate(people) -> dict:
    """The weighted share of people with y = 1 (or the weighted mean of any y) and its standard error, from (household,
    weight, y) triples: {share, se, n (people), households}."""
    m = moments(people)
    share, se = stratified([(1.0, m)])
    return {"share": share, "se": se, "n": m.n, "households": m.m}
