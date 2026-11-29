"""Spain's own figure for a lens, `national`, and how it was arrived at, `national_basis` (DECISIONS E196).

The legend marks it on the histogram and names it under the ramp (web/js/ext/compare). Each figure comes from the
lens's own source and vintage, in the lens's units:

* `source`: Spain's figure as a whole: the source's national row, or Spain's total over Spain's total (residents born
  abroad ÷ residents, offences ÷ Padrón residents).
* `hexes_land`: the people on the hexes ÷ the land of those hexes (density). That land is the hex grid's, not Spain's
  published area, so the figure is not the Padrón total over that area, and the legend says how it was made.
* `residents`: the mean per resident of the municipalities with a figure, each weighted by the residents the lens
  itself weights it by (lenses.spread_population). ADRH has no national row, so this is how income, poverty and age
  get one; it is not INE's survey figure for Spain.
* `hexes`: the plain mean of the land hexes with a value (land cover, wildlife squares), which on equal hexes is the
  share of Spain's land.

Count lenses (monuments, museums, fiestas per hex) have none: a mean per hex would depend on the hex's size. Spain-only:
the US lenses are untouched.
"""

from __future__ import annotations

import math

from ..check import NATIONAL_BASES as BASES


def national(value: float | None, basis: str, digits: int) -> dict:
    """The lens keys of Spain's figure: {"national", "national_basis"}, rounded to `digits`; {} without a figure."""
    if basis not in BASES:
        raise ValueError(f"unknown national basis {basis!r} (one of {BASES})")
    if value is None or not math.isfinite(value):
        return {}
    return {"national": round(value, digits), "national_basis": basis}


def unit_residents(weights: list) -> dict[int, float]:
    """Residents of each unit (index into world["counties"]) on the hexes: its parts in every hex's weights."""
    out: dict[int, float] = {}
    for parts in weights:
        for k, p in parts:
            out[k] = out.get(k, 0.0) + p
    return out


def residents_mean(by_code: dict[str, float | None], geoids: list[str], weights: list) -> float | None:
    """Σ value × residents ÷ Σ residents over the municipalities with a value, weighted as the lens weights them."""
    num = den = 0.0
    for k, people in unit_residents(weights).items():
        v = by_code.get(geoids[k])
        if v is not None and people > 0:
            num += v * people
            den += people
    return num / den if den else None


def hexes_mean(values: list, owner: list[int]) -> float | None:
    """The plain mean of the land hexes' values (null ones left out)."""
    vals = [v for v, o in zip(values, owner) if v is not None and o >= 0]
    return sum(vals) / len(vals) if vals else None
