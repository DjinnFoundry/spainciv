"""clima_futuro.json and one clima_futuro_<ssp>_<period>.json per scenario and horizon: the projected change of
Spain's climate on the hexes, for the future mode of "Clima del mes" (web/js/ext/clima/future.js).

* **Data**: Escenarios-PNACC 2024 from the AdapteCCa viewer (sources/es/adaptecca_cmip6.py): 11 CMIP6 models
  downscaled to ROCIO's grid, the ensemble mean and each model, 1971-2000 and three 30-year horizons under four SSPs.
* **Hexes**: the rule of clima.json (spain_clima.hex_members): a land hex takes the mean of the grid points inside
  it, else the nearest point within one grid spacing, else no value.
* **Change**: future minus reference of the hex means (the models' own 1971-2000, never the observed 1991-2020); for
  rain, 100 · (future − reference) / reference of the hex's mean rain, AdapteCCa's relative anomaly applied to the hex
  mean, none where the reference has under 0.1 mm a day (DRY_MM_DAY, a convention). Twelve months and the year.
* **Agreement**: a hex is hatched when at least half of its points carry AdapteCCa's "no agreement" (fewer than 80 %
  of the models agree on the sign of the change; IPCC AR6 Atlas, simple method).
* **Range**: for each model, its hex-mean annual change computed the same way; the lowest and highest of the 11.
* **Provinces and Spain**: the mean over their land hexes (every hex has the same area), rain as the ratio of the
  means; each model the same way, for the range.
* **Domains**: one per map variable, the 0.2nd-99.8th percentile of the hex changes over the 12 combinations and the
  12 months: temperature from at most 0, rain symmetric around 0, frost up to 0 and tropical nights from 0.
* **Encoding**: values are integers (value × `scale`, rain change in whole %), and the hatch is a base64 bitset per
  month in the order of the land hexes (bit k of byte k // 8, lowest bit first).
"""

from __future__ import annotations

import base64
import json
import math
from pathlib import Path

from ..core.hexgrid import HexGrid, land_cells, on_land
from ..core.lang import tr
from ..core.store import load_interim_payload, write_web
from ..countries import active
from ..sources.es.adaptecca_cmip6 import (CONTROL, CONTROL_FILTERS, CONTROL_PERIOD, CONTROL_SCENARIO, PERIODS,
                                          SCENARIOS, TIME_FILTERS)
from .lenses import percentile_domain
from .spain_clima import DOMAIN_TAIL, GAP_WARN, hex_members, hex_values

REQUIRES = ["_world", "adaptecca_cmip6"]
FILE = "clima_futuro"
VERSION = 1
COMBOS = [f"{s}_{p}" for s in SCENARIOS for p in PERIODS]
PRODUCES = [f"{FILE}.json"] + [f"{FILE}_{c}.json" for c in COMBOS]
COUNTRIES = ("es",)

YEAR = len(TIME_FILTERS) - 1  # index of the annual value
MONTHS = range(YEAR)
# spainciv's variable → its AdapteCCa source, unit (for check's lines), integer scale of the model values, kind of
# change. Rain is in mm a day with three decimals: a dry month has a few thousandths.
VARS = {
    "temp": {"source": "tmean", "unit": "°C", "scale": 10, "change": "abs"},
    "tmax": {"source": "tasmax", "unit": "°C", "scale": 10, "change": "abs"},
    "prec": {"source": "pr", "unit": "mm/day", "scale": 1000, "change": "rel"},
    "frost": {"source": "tasminNb0", "unit": "days", "scale": 10, "change": "abs"},
    "tropical": {"source": "tasminNa20", "unit": "days", "scale": 10, "change": "abs"},
}
PUBLISHED_VARS = {v: {"scale": m["scale"], "change": m["change"]} for v, m in VARS.items()}  # what the page reads
MAP_VARS = ["temp", "prec", "frost", "tropical"]  # on the map: hatching, model range, domains
CHANGE_SCALE = {v: 1 if VARS[v]["change"] == "rel" else VARS[v]["scale"] for v in VARS}
# Plausible bounds of a change (months; the year of frost and tropical nights adds up to 366 days), a unit check.
CHANGE_RANGE = {"temp": (-3, 12), "tmax": (-3, 14), "prec": (-100, 400), "frost": (-366, 31), "tropical": (-31, 366)}
REF_RANGE = {"temp": (-15, 35), "tmax": (-10, 45), "prec": (0, 30), "frost": (0, 366), "tropical": (0, 366)}
# Rain under 0.1 mm a day (about 3 mm in the month) in 1971-2000 gets no % change. Under it the hex changes run from
# -100 % to +417 % (August, SSP1-2.6, 2071-2100: 0.018 to 0.095 mm a day, 0.6 to 2.9 mm in the month), which
# say nothing; at 0.1 and over they stay between -92 % and +51 %. A spainciv convention; it leaves out 0.63 % of the
# hex-months (445 of 70,115), summer in the Canaries and the south-east.
DRY_MM_DAY = 0.1
CONTROL_FAIL, CONTROL_WARN = 0.05, 1.0  # °C or days (absolute change); percentage points (rain)
SIZE_LIMIT = 2_000_000  # bytes of a combination file

RULES = {
    "model": tr("Media de 11 modelos globales CMIP6 regionalizados a 5 km (2,5 km en Canarias): temperaturas por AEMET "
                "(método RegBA), lluvia por el IFCA, CSIC-UC (DeepESD-BA), con ajuste de sesgos a la rejilla ROCIO. Es "
                "una proyección con un escenario de emisiones: da el clima medio de 30 años, no el tiempo de ningún "
                "año.",
                "The mean of 11 CMIP6 global models downscaled to 5 km (2.5 km in the Canaries): temperatures by AEMET "
                "(RegBA method), rain by IFCA, CSIC-UC (DeepESD-BA), bias-adjusted to the ROCIO grid. It is a "
                "projection under an emissions scenario: it gives the mean climate of 30 years, not the weather of "
                "any year."),
    "change": tr("Cambio frente a 1971-2000 en los mismos modelos: futuro menos referencia; la lluvia, en % de la "
                 "referencia. spainciv lo calcula sobre la media de los puntos de la rejilla que caen en el hexágono.",
                 "Change against 1971-2000 in the same models: future minus reference; rain as a % of the reference. "
                 "spainciv computes it on the mean of the grid points inside the hex."),
    "reference": tr("Los modelos se comparan con 1971-2000. El clima observado del mapa es 1991-2020, que ya fue más "
                    "cálido. El horizonte 2011-2040 ya ha empezado.",
                    "The models are compared with 1971-2000. The map's observed climate is 1991-2020, which was "
                    "already warmer. The 2011-2040 horizon has already begun."),
    "agreement": tr("Rayado: menos del 80 % de los modelos coincide en el signo del cambio (método simple del Atlas del "
                    "IPCC AR6).",
                    "Hatched: fewer than 80 % of the models agree on the sign of the change (simple method of the IPCC "
                    "AR6 Atlas)."),
    "range": tr("Menor y mayor cambio anual de los 11 modelos, cada uno como media del hexágono.",
                "The smallest and largest annual change of the 11 models, each as the hex's mean."),
    "frost": tr("Los modelos cuentan los días con la mínima por debajo de 0 °C; la rejilla observada, los días a 0 °C o "
                "menos.",
                "The models count the days with a minimum below 0 °C; the observed grid, the days at 0 °C or less."),
    "tropical": tr("Noches tropicales: días con la mínima por encima de 20 °C.",
                   "Tropical nights: days with a minimum above 20 °C."),
    "dry": tr("Un mes que en 1971-2000 tenía menos de 0,1 mm al día (unos 3 mm en el mes) no lleva cambio en %: de casi "
              "nada a casi nada, el porcentaje no dice nada. Es una convención de spainciv.",
              "A month with under 0.1 mm a day in 1971-2000 (about 3 mm in the month) gets no % change: from almost "
              "nothing to almost nothing, a percentage says nothing. It is a spainciv convention."),
}


# --- computing ------------------------------------------------------------------------------------------------------

def series_means(regions: dict, members: list[list], pick) -> list[list]:
    """For each hex (its [(region, k)] points), the mean over its points of the per-point list `pick(region)` gives
    (one list per point: 13 time filters, or a single annual value wrapped in a list)."""
    view = {name: {"x": pick(r)} for name, r in regions.items()}
    return [hex_values(view, ms, "x", 4) for ms in members]


def change(fut: float | None, ref: float | None, kind: str) -> float | None:
    """future − reference, or for rain 100 · (future − reference) / reference, null on a nearly dry reference (under
    DRY_MM_DAY)."""
    if fut is None or ref is None:
        return None
    if kind == "rel":
        return None if ref < DRY_MM_DAY else 100 * (fut - ref) / ref
    return fut - ref


def hatched(regions: dict, members: list[list], pick) -> list[list[bool]]:
    """For each hex and time filter: at least half of its points with a value say "no agreement" ('1')."""
    out = []
    for ms in members:
        rows = []
        name0, k0 = ms[0]
        for m in range(len(pick(regions[name0])[k0])):
            marks = [pick(regions[name])[k][m] for name, k in ms]
            valid = [c for c in marks if c != "."]
            rows.append(bool(valid) and 2 * valid.count("1") >= len(valid))
        out.append(rows)
    return out


def mean(xs: list) -> float | None:
    vals = [x for x in xs if x is not None]
    return sum(vals) / len(vals) if vals else None


def area_change(ref: list, fut: list, ks: list[int], kind: str) -> float | None:
    """The change of an area made of hexes ks: of the hex means of the reference and the future (a ratio of means for
    rain)."""
    both = [k for k in ks if ref[k] is not None and fut[k] is not None]
    return change(mean([fut[k] for k in both]), mean([ref[k] for k in both]), kind)


def encode(x: float | None, scale: int) -> int | None:
    return None if x is None else round(x * scale)


def bitset(flags: list[bool]) -> str:
    """Flags as a base64 bitset: bit k is byte k // 8, bit k % 8 (lowest first)."""
    raw = bytearray((len(flags) + 7) // 8)
    for k, on in enumerate(flags):
        if on:
            raw[k // 8] |= 1 << (k % 8)
    return base64.b64encode(bytes(raw)).decode("ascii")


def unbitset(text: str, n: int) -> list[bool]:
    raw = base64.b64decode(text)
    if len(raw) != (n + 7) // 8:
        raise ValueError(f"bitset of {len(raw)} bytes for {n} cells")
    return [bool(raw[k // 8] >> (k % 8) & 1) for k in range(n)]


def domain(var: str, values: list) -> list[float]:
    """The colour scale of a map variable's change: the pooled 0.2nd-99.8th percentile, anchored as the variable
    needs."""
    lo, hi = percentile_domain(values, False, DOMAIN_TAIL)
    if var == "prec":
        a = math.ceil(max(abs(lo), abs(hi)))
        return [-a, a]
    if var == "frost":
        return [math.floor(min(lo, -1)), 0]
    if var == "tropical":
        return [0, math.ceil(max(hi, 1))]
    return [min(0, math.floor(lo)), math.ceil(hi)]


def compute(src: dict, proj, grid: HexGrid, owner: list[int], province_of: list) -> dict:
    """Everything the files hold, unencoded: cells, ref[var][k][13], change[combo][var][k][13], hatch[combo][var]
    [k][13], range[combo][var] [(min, max)] per hex, spain and provinces, control."""
    regions = src["regions"]
    cells, counts, members = hex_members(regions, proj, grid, owner)
    sv = {v: VARS[v]["source"] for v in VARS}
    ref = {v: series_means(regions, members, lambda r, s=sv[v]: r["ref"][s]) for v in VARS}
    fut = {(s, p): {v: series_means(regions, members, lambda r, s=s, p=p, a=sv[v]: r["fut"][s][p][a]) for v in VARS}
           for s in SCENARIOS for p in PERIODS}
    models = {v: src["members"][sv[v]] for v in MAP_VARS}

    def model_year(v, mdl, key):
        return [h[0] for h in series_means(regions, members, lambda r: [[x] for x in (
            r["members"][sv[v]][mdl]["ref"] if key == "ref" else r["members"][sv[v]][mdl][key[0]][key[1]])])]

    mref = {v: {mdl: model_year(v, mdl, "ref") for mdl in models[v]} for v in MAP_VARS}
    by_province: dict[str, list[int]] = {}
    for k, c in enumerate(cells):
        by_province.setdefault(province_of[c], []).append(k)
    every = list(range(len(cells)))
    out = {"cells": cells, "counts": counts, "ref": ref, "change": {}, "hatch": {}, "range": {}, "spain": {},
           "provinces": {code: {} for code in sorted(by_province)}}
    for (s, p), f in fut.items():
        combo = f"{s}_{p}"
        out["change"][combo] = {v: [[change(a, b, VARS[v]["change"]) for a, b in zip(fh, rh)]
                                    for fh, rh in zip(f[v], ref[v])] for v in VARS}
        out["hatch"][combo] = {v: hatched(regions, members, lambda r, a=sv[v]: r["hatch"][s][p][a]) for v in MAP_VARS}
        spain = {}
        for v in VARS:
            kind = VARS[v]["change"]
            rows_f, rows_r = f[v], ref[v]
            spain[v] = {"change": [area_change([h[m] for h in rows_r], [h[m] for h in rows_f], every, kind)
                                   for m in range(len(TIME_FILTERS))]}
        ranges = {}
        for v in MAP_VARS:
            kind = VARS[v]["change"]
            per_model = {mdl: model_year(v, mdl, (s, p)) for mdl in models[v]}
            hex_ch = [[change(per_model[mdl][k], mref[v][mdl][k], kind) for mdl in models[v]] for k in every]
            ranges[v] = [(min(xs), max(xs)) if (xs := [x for x in row if x is not None]) else (None, None)
                         for row in hex_ch]

            def spread(ks, v=v, kind=kind, per_model=per_model):
                xs = [x for mdl in models[v] if (x := area_change(mref[v][mdl], per_model[mdl], ks, kind)) is not None]
                return (min(xs), max(xs)) if xs else (None, None)

            spain[v]["min"], spain[v]["max"] = spread(every)
            for code, ks in by_province.items():
                lo, hi = spread(ks)
                out["provinces"][code].setdefault(combo, {})[v] = {
                    "change": area_change([h[YEAR] for h in ref[v]], [h[YEAR] for h in f[v]], ks, kind),
                    "min": lo, "max": hi}
        out["range"][combo] = ranges
        out["spain"][combo] = spain
    out["control"] = control(src, regions, members, out)
    return out


def control(src: dict, regions: dict, members: list[list], out: dict) -> dict:
    """The largest |spainciv − AdapteCCa| per anomaly layer over the hexes, AdapteCCa's own anomaly taken as the hex
    mean of its points: equal for an absolute change (a mean is linear), a little off for rain (the mean of the
    points' ratios is not the ratio of the means)."""
    combo = f"{CONTROL_SCENARIO}_{CONTROL_PERIOD}"
    layers = regions.get("spain", {}).get("control")
    res = {}
    if layers is None:
        return res
    for v, meta in VARS.items():
        for tf in CONTROL_FILTERS:
            key, m = f"{CONTROL[meta['source']]}_{tf}", TIME_FILTERS.index(tf)
            theirs = [mean([layers[key][k] for _, k in ms]) if all(name == "spain" for name, _ in ms) else None
                      for ms in members]
            mine = [row[m] for row in out["change"][combo][v]]
            diffs = [abs(a - b) for a, b in zip(mine, theirs) if a is not None and b is not None]
            res[key] = {"max_diff": round(max(diffs), 3) if diffs else None, "hexes": len(diffs),
                        "unit": "pp" if meta["change"] == "rel" else meta["unit"]}
    return res


# --- writing --------------------------------------------------------------------------------------------------------

def build() -> None:
    world = load_interim_payload("_world")["data"]
    payload = load_interim_payload("adaptecca_cmip6")
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    fips = world["states"]  # the province (INE code) of each owner index
    province_of = [fips[o] if o >= 0 else None for o in owner]
    r = compute(src, proj, grid, owner, province_of)
    cells = r["cells"]
    print(f"    {len(cells)} land hexes with a model value ({r['counts'].count(0)} from the nearest point)")

    def land(rows: list, empty) -> list:  # a row per land hex, `empty` where no model point reaches (A467)
        return on_land(rows, cells, owner, empty)
    no_value = [None] * len(TIME_FILTERS)
    rnd = lambda x, d=2: None if x is None else round(x, d)  # noqa: E731
    pool = {v: [x for c in COMBOS for row in r["change"][c][v] for x in row[:YEAR]] for v in MAP_VARS}
    write_web(f"{FILE}.json", {
        "version": VERSION, "vintage": payload["vintage"],
        "sources": ["adaptecca_cmip6", "aemet_rocio"], "reference": src["reference"],
        "horizons": dict(PERIODS), "scenarios": list(SCENARIOS), "models": len(src["members"]["tmean"]),
        "rules": RULES, "vars": PUBLISHED_VARS,
        "ref": {v: [[encode(h[m], VARS[v]["scale"]) for h in land(r["ref"][v], no_value)] for m in range(len(TIME_FILTERS))]
                for v in VARS},
        "domains": {v: domain(v, pool[v]) for v in MAP_VARS},
        "spain": {c: {v: {"change": [rnd(x) for x in d["change"]], **({"min": rnd(d["min"]), "max": rnd(d["max"])}
                                                                        if "min" in d else {})}
                      for v, d in r["spain"][c].items()} for c in COMBOS},
        "provinces": {code: {c: {v: {k: rnd(x) for k, x in d.items()} for v, d in by.items()} for c, by in p.items()}
                      for code, p in r["provinces"].items() if code is not None},
        "control": r["control"],
    })
    for c in COMBOS:
        s, p = c.split("_", 1)
        write_web(f"{FILE}_{c}.json", {
            "version": VERSION, "scenario": s, "period": p, "years": PERIODS[p],
            "change": {v: [[encode(h[m], CHANGE_SCALE[v]) for h in land(r["change"][c][v], no_value)]
                           for m in range(len(TIME_FILTERS))] for v in VARS},
            "range": {v: {"min": [encode(a, CHANGE_SCALE[v]) for a, _ in land(r["range"][c][v], (None, None))],
                          "max": [encode(b, CHANGE_SCALE[v]) for _, b in land(r["range"][c][v], (None, None))]}
                      for v in MAP_VARS},
            "hatch": {v: [bitset([h[m] for h in land(r["hatch"][c][v], [False] * len(TIME_FILTERS))])
                          for m in range(len(TIME_FILTERS))] for v in MAP_VARS},
        })


# --- check ----------------------------------------------------------------------------------------------------------

def _rows_ok(rows, n: int, count: int = len(TIME_FILTERS)) -> bool:
    return isinstance(rows, list) and len(rows) == count and all(isinstance(r, list) and len(r) == n for r in rows)


def _beyond(rows, lo: float, hi: float, scale: int) -> list:
    return [x / scale for row in rows for x in row if x is not None and not lo <= x / scale <= hi]


def combo_errors(doc: dict, n: int) -> list[str]:
    errs = []
    for v in VARS:
        rows = doc.get("change", {}).get(v)
        if not _rows_ok(rows, n):
            errs.append(f"change.{v}: not {len(TIME_FILTERS)} × {n} cells")
        elif bad := _beyond(rows, *CHANGE_RANGE[v], CHANGE_SCALE[v]):
            errs.append(f"change.{v}: {len(bad)} values outside {CHANGE_RANGE[v]} (e.g. {bad[0]})")
    for v in MAP_VARS:
        rg = doc.get("range", {}).get(v, {})
        if not _rows_ok([rg.get("min"), rg.get("max")], n, 2):
            errs.append(f"range.{v}: not min and max for {n} cells")
        elif any(a is not None and b is not None and a > b for a, b in zip(rg["min"], rg["max"])):
            errs.append(f"range.{v}: a minimum above its maximum")
        marks = doc.get("hatch", {}).get(v)
        try:
            if not isinstance(marks, list) or len(marks) != len(TIME_FILTERS):
                raise ValueError(f"{len(marks or [])} months")
            for m in marks:
                unbitset(m, n)
        except ValueError as exc:
            errs.append(f"hatch.{v}: {exc}")
    return errs


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    world_path = web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") != "es" and not path.exists():
        return []  # not Spain's map: nothing to check
    if not path.exists():
        return [("NOTE", f"{FILE}.json: missing (the future climate is off)")]
    doc = json.loads(path.read_text())
    n = len(land_cells(world.get("owner", [])))  # a row per land hex (A467)
    lines, errs = [], []
    for v in VARS:
        rows = doc.get("ref", {}).get(v)
        if not _rows_ok(rows, n):
            errs.append(f"ref.{v}: not {len(TIME_FILTERS)} × {n} cells")
        elif bad := _beyond(rows, *REF_RANGE[v], VARS[v]["scale"]):
            errs.append(f"ref.{v}: {len(bad)} values outside {REF_RANGE[v]} (e.g. {bad[0]})")
    for v in MAP_VARS:
        lo, hi = doc.get("domains", {}).get(v, [0, 0])
        if not lo < hi or (v == "prec" and lo != -hi) or (v == "frost" and hi != 0) or (v == "tropical" and lo != 0):
            errs.append(f"domains.{v}: {lo}..{hi}")
    if sorted(doc.get("spain", {})) != sorted(COMBOS):
        errs.append("spain: not the 12 scenario-horizon combinations")
    if len(doc.get("provinces", {})) != 52:
        errs.append(f"provinces: {len(doc.get('provinces', {}))}, not 52")
    for c in COMBOS:
        p = web_dir / f"{FILE}_{c}.json"
        if not p.exists():
            errs.append(f"{p.name}: missing")
            continue
        if p.stat().st_size > SIZE_LIMIT:
            lines.append(("WARN", f"{p.name}: {p.stat().st_size / 1e6:.1f} MB, over {SIZE_LIMIT / 1e6:g} MB"))
        errs += [f"{p.name}: {e}" for e in combo_errors(json.loads(p.read_text()), n)]
    if errs:
        return lines + [("FAIL", f"{FILE}.json: {e}") for e in errs[:12]]
    for key, c in sorted(doc.get("control", {}).items()):
        d = c.get("max_diff")
        if d is None:
            lines.append(("WARN", f"{FILE}.json: no hex to compare with AdapteCCa's {key}"))
        elif c["unit"] == "pp" and d > CONTROL_WARN:
            lines.append(("WARN", f"{FILE}.json: rain change up to {d} pp from AdapteCCa's {key} (the hex mean of the "
                                  "points' ratios is not the ratio of the hex means)"))
        elif c["unit"] != "pp" and d > CONTROL_FAIL:
            lines.append(("FAIL", f"{FILE}.json: change up to {d} {c['unit']} from AdapteCCa's {key}"))
    if not doc.get("control"):
        lines.append(("WARN", f"{FILE}.json: no comparison with AdapteCCa's own anomaly layers"))
    gaps = sum(all(x is None for x in col) for col in zip(*doc["ref"]["temp"]))  # land hexes no model point reaches
    if gaps > GAP_WARN * n:
        lines.append(("WARN", f"{FILE}.json: {gaps} land hexes with no model grid point within one spacing"))
    elif gaps:
        lines.append(("NOTE", f"{FILE}.json: {gaps} land hexes with no model grid point within one spacing"))
    worst = {k: c["max_diff"] for k, c in doc.get("control", {}).items()}
    lines.append(("PASS", f"{FILE}.json: {n} land hexes, {len(COMBOS)} scenario-horizon files, largest difference "
                          f"from AdapteCCa's anomaly layers {worst}"))
    return lines
