"""The figure each source publishes for the units a Spanish lens is made from: a municipality, a province, a community
or an agricultural comarca (DECISIONS E363). The hexes of a lens mix their units (a population-weighted mean), so a
sentence that names one unit and quotes a figure must quote that unit's own figure: the expedition cards
(spain_expediciones) read them from here, never from a hex.

A lens builder adds `"units": units(level, values, digits)` to a lens whose values it spreads from one level of units;
spain.py takes them out of the lenses (`take`) before it writes lenses.json and keeps them in the interim INTERIM, with
the Padrón residents and the hexes of every municipality. `values` holds only the units with a figure of their own: a
municipality that takes the rest of its province's figure is left out.
"""

from __future__ import annotations

from ..sources.es.provinces import PROVINCES, display_name

INTERIM = "_lens_units"
KEY = "units"
LEVELS = ("municipality", "province", "community", "comarca")


def units(level: str, values: dict, digits: int, names: dict | None = None, cells: dict | None = None) -> dict:
    """The units of a lens: {level, values: code → figure at the lens's `digits`, names?, cells?}. A comarca brings its
    names and hexes; the other levels are named and placed from the map's own files."""
    if level not in LEVELS:
        raise ValueError(f"unknown unit level {level!r}")
    rounded = {c: (round(v) if digits == 0 else round(v, digits)) for c, v in values.items() if v is not None}
    return {"level": level, "values": rounded, **({"names": names} if names else {}), **({"cells": cells} if cells else {})}


def comarca_units(values: dict[str, float | None], names: dict[str, str], cells: dict[str, list[int]],
                   digits: int) -> dict:
    """The units of a comarca lens: each comarca on the map (with hexes) named 'Terra Chá (Lugo)', the province left
    out where it has the comarca's name (Ceuta)."""
    def label(code: str) -> str:
        province = display_name(PROVINCES[code[:2]][1])
        return names[code] if province == names[code] else f"{names[code]} ({province})"
    on_map = [c for c in values if cells.get(c)]
    return units("comarca", {c: values[c] for c in on_map}, digits, {c: label(c) for c in on_map},
                 {c: sorted(cells[c]) for c in on_map})


def municipality_cells(world: dict, weights: list) -> dict[str, list[int]]:
    """Each municipality's land hexes: those it holds most of (world["county"]); one that holds most of none, the hex
    with most of its residents (`weights`, lenses.spread_population)."""
    geoids, owner = world["counties"], world["owner"]
    out: dict[str, list[int]] = {}
    for c, k in enumerate(world["county"]):
        if k >= 0 and owner[c] >= 0:
            out.setdefault(geoids[k], []).append(c)
    best: dict[str, tuple[float, int]] = {}
    for c, parts in enumerate(weights):
        if owner[c] < 0:
            continue
        for k, p in parts:
            g = geoids[k]
            if p > 0 and g not in out and (g not in best or p > best[g][0]):
                best[g] = (p, c)
    return out | {g: [c] for g, (_, c) in best.items()}


def take(lenses: list[dict], world: dict, weights: list, pops: list, year: int) -> dict:
    """Pop every lens's units and return the INTERIM document: {year (the Padrón's), residents: code → Padrón residents,
    cells: code → hexes, lenses: lens id → units}."""
    return {"year": year, "residents": {g: p for g, p in zip(world["counties"], pops) if p is not None},
            "cells": municipality_cells(world, weights),
            "lenses": {lens["id"]: lens.pop(KEY) for lens in lenses if KEY in lens}}
