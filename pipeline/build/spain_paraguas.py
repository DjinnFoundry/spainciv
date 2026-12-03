"""«Paraguas sí o no»: the days a year with 1 mm of precipitation or more on Spain's hexes, 1991-2020 (DECISIONS A110,
E323-E326).

One categorical lens in the group "land": each hex's value is the index of its verdict, a step of our convention by
the hex's days (VERDICTS, E325), and `days` holds those days. A hex's days are the sum of its twelve monthly means of
wet days, rounded with halves up (the annual figure as the advisors' requests read clima.json: the sum of the monthly
normals). Each monthly mean is
spainciv's count over AEMET's daily ROCIO grid (sources/es/aemet_rocio.py, `wet`), averaged over the grid points inside
the hex, or taken from the nearest point within one grid spacing, as Clima del mes takes them (spain_clima.hex_members).
A land hex with neither stays null.

The 83 stations of AEMET's WMO 1991-2020 normals count the same days (sources/es/omm_normales.py, parameter 2). They
go in the lens as `stations` ([{cell, name, days}], the hex holding each by Clima del mes's rule): the tooltip of a
station's hex gives both figures (web/js/ext/paraguas). The grid counts more wet days than the stations; `station_gap`
holds the median and range of hex − station over the stations, the median relative gap, the median gap in each verdict
band of the stations' days, and the Pearson and Spearman correlations of hex and station; the description says them
(E324).

The categories are the five verdicts from the fewest days up, each with its `min` (the step holds the days from its
`min` to the next one's) and its `answer`, the verdict without the cut; the legend writes the cuts in their names. The
tooltip gives the hex's days and, on a station's hex where the station's own figure would give another verdict, that
one too. `year_days` is the year «uno de cada N días» divides. The lens's `note` names «Lluvia» of Clima del mes, which
counts millimetres a month (web/js/ext/clima names this lens back).

spain.py calls `lenses()` for lenses.json; SOURCES go into its REQUIRES. check() reads lenses.json.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, num, tr
from ..core.store import load_interim, load_interim_payload
from ..countries import active
from .spain_apellidos import half_up
from .spain_daily import share_text
from .spain_clima import hex_members, hex_values, station_cell

SOURCES = ["aemet_rocio", "omm_normales_es"]
SOURCE, STATIONS_SOURCE = SOURCES
LENS_ID = "paraguas"
VAR = "wet"  # the monthly mean wet days of aemet_rocio's regions and of omm_normales_es's stations
YEAR_DAYS = 365.25  # «uno de cada N días» = YEAR_DAYS ÷ the hex's days (E325)
# Our convention for the verdict (E325), decided by the user on 2026-12-03: five steps by days a year with 1 mm or more,
# cut at round day counts, from the fewest days up: (min, id, answer, colour). A step holds its min to the next min − 1.
VERDICTS = [
    (0, "ni_lo_saques", tr("Ni lo saques", "Leave it at home"), "#ead9a8"),
    (40, "no", tr("No", "No"), "#a9cfae"),
    (60, "segun_el_dia", tr("Según el día", "Depends on the day"), "#6aaeba"),
    (90, "si", tr("Sí", "Yes"), "#3a75ac"),
    (130, "no_salgas_sin_el", tr("No salgas sin él", "Don't go out without it"), "#233f82"),
]  # dry sand to wet blue
MINS = [v[0] for v in VERDICTS]
MIN_COVER = 0.99  # share of the land hexes that must have a value
GAP_WARN = 35  # days: a station this far from its hex is worth a look
# Stations beyond GAP_WARN whose reason is known: check() prints a NOTE with it, and fails when one no longer is beyond.
EXPLAINED = {
    "Sta.Cruz de Tenerife": "the station is at 36 m on the coast; its hex averages 202 m (world.json elev), up the "
                            "slope behind the city (E324)",
}
GAP_DIGITS = 1
CORR_DIGITS = 2

NAME = tr("Paraguas sí o no", "Umbrella or not")
UNIT = tr("días al año con 1 mm o más", "days a year with 1 mm or more")
# How it differs from «Lluvia» of Clima del mes, which build lenses cannot see (A127): its title as web/js/i18n writes it
NOTE = tr("Cuenta días de lluvia al año; los milímetros de cada mes están en «Lluvia» (Clima del mes).",
          "Counts rainy days a year; the millimetres of each month are in “Rainfall” (Climate this month).")
NULL_LABEL = tr("Sin punto de la rejilla cerca", "No grid point nearby")
ORIGIN = tr(" Fuente: AEMET, rejilla diaria ROCIO 1991-2020 (recuento y medias de spainciv) y normales OMM 1991-2020 "
            "de sus estaciones (archivadas por NCEI).",
            " Source: AEMET, ROCIO daily grid 1991-2020 (counts and means by spainciv) and the WMO 1991-2020 normals of "
            "its stations (archived by NCEI).")


def step(days: float | None) -> int | None:
    """The index of the verdict of `days`: the last step whose min the days reach; None without days."""
    if days is None:
        return None
    return max(k for k, m in enumerate(MINS) if days >= m)


def step_name(k: int) -> Text:
    """A step's name with its cut, as the legend writes it: «Ni lo saques (menos de 40 días)», «No (40-59 días)»,
    «No salgas sin él (130 días o más)»."""
    lo, answer = MINS[k], VERDICTS[k][2]
    if k == 0:
        cut = tr("menos de {hi} días", "under {hi} days").format(hi=MINS[1])
    elif k == len(MINS) - 1:
        cut = tr("{lo} días o más", "{lo} days or more").format(lo=lo)
    else:
        cut = tr("{lo}-{hi} días", "{lo}-{hi} days").format(lo=lo, hi=MINS[k + 1] - 1)
    return answer + " (" + cut + ")"


def categories() -> list[dict]:
    """The five verdicts as the lens's categories, from the fewest days up."""
    return [{"id": i, "name": step_name(k), "color": color, "min": m, "answer": answer}
            for k, (m, i, answer, color) in enumerate(VERDICTS)]


def annual(months: list) -> int | None:
    """A year's days from twelve monthly means (one decimal each): their sum, rounded with halves up; None when a month
    is missing."""
    if len(months) != 12 or any(m is None for m in months):
        return None
    return int(half_up(round(sum(months), 1), 0))


def hex_days(regions: dict, proj, grid: HexGrid, owner: list[int]) -> list[int | None]:
    """Each hex's wet days a year from the grid (null off the land and on a land hex without a grid point)."""
    cells, _, members = hex_members(regions, proj, grid, owner)
    out: list[int | None] = [None] * grid.size
    for c, ms in zip(cells, members):
        out[c] = annual(hex_values(regions, ms, VAR))
    return out


def station_rows(stations: list[dict], proj, grid: HexGrid, owner: list[int], provinces: list[str]) -> list[dict]:
    """The stations with twelve months of wet days: {cell, name, days}, days the sum of the months (the annual figure
    the WMO file gives, which the months add up to)."""
    out = []
    for s in stations:
        if not s.get(VAR) or any(m is None for m in s[VAR]):
            continue
        cell = station_cell(grid, owner, *proj(s["lon"], s["lat"]), provinces.index(s["province"]))
        out.append({"cell": cell, "name": s["name"], "days": round(sum(s[VAR]), 1)})
    return out


def ranks(xs: list[float]) -> list[float]:
    """1-based ranks, ties sharing their mean rank (for Spearman's correlation)."""
    order = sorted(range(len(xs)), key=xs.__getitem__)
    out = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = (i + j) / 2 + 1
        i = j + 1
    return out


def correlation(xs: list[float], ys: list[float]) -> float | None:
    """Pearson's r, or None with fewer than three pairs or a constant side."""
    try:
        return statistics.correlation(xs, ys) if len(xs) >= 3 else None
    except statistics.StatisticsError:
        return None


def station_gap(values: list, stations: list[dict]) -> dict | None:
    """Hex − station days over the stations whose hex has a value: {median, min, max, n, relative (the median of hex ÷
    station − 1), bands ([{min, median, n}] by the station's days, one per verdict, empty bands left out), pearson,
    spearman}; None without any station."""
    pairs = [(values[s["cell"]], s["days"]) for s in stations if values[s["cell"]] is not None]
    if not pairs:
        return None
    gaps = [h - d for h, d in pairs]
    # halves up from the sum's decimal value (12.15, not the float 12.149999…), as the description writes them
    rnd = lambda x, d=GAP_DIGITS: None if x is None else half_up(round(x, 6), d)  # noqa: E731
    rel = [h / d - 1 for h, d in pairs if d > 0]
    bands = []
    for k, lo in enumerate(MINS):
        band = [h - d for h, d in pairs if step(d) == k]
        if band:
            bands.append({"min": lo, "median": rnd(statistics.median(band)), "n": len(band)})
    hexes, days = [h for h, _ in pairs], [d for _, d in pairs]
    return {"median": rnd(statistics.median(gaps)), "min": rnd(min(gaps)), "max": rnd(max(gaps)), "n": len(gaps),
            "relative": rnd(statistics.median(rel) if rel else None, 2),
            "bands": bands,
            "pearson": rnd(correlation(hexes, days), CORR_DIGITS),
            "spearman": rnd(correlation(ranks(hexes), ranks(days)), CORR_DIGITS)}


def days_num(x: float) -> Num:
    return Num(x, GAP_DIGITS)


def band_text(band: dict, first: bool) -> Text:
    """A verdict band of the stations' days with its median gap: «7,9 días en las estaciones con menos de 40» for the
    first band listed, «12,2 en las de 60 a 89» for the next ones."""
    k = MINS.index(band["min"])
    hi = MINS[k + 1] if k + 1 < len(MINS) else None
    lead = tr("{g} días en las estaciones", "{g} days at the stations") if first else tr("{g} en las", "{g} at those")
    if k == 0:
        rng = tr(" con menos de {hi}", " with under {hi}")
    elif hi is None:
        rng = tr(" de {lo} o más", " of {lo} or more")
    else:
        rng = tr(" de {lo} a {hi_1}", " of {lo} to {hi_1}")
    return lead.format(g=days_num(band["median"])) + rng.format(lo=band["min"], hi=hi or 0, hi_1=(hi or 1) - 1)


def joined(texts: list[Text]) -> Text:
    """«a, b y c» / «a, b and c»."""
    if len(texts) == 1:
        return texts[0]
    head = texts[0]
    for t in texts[1:-1]:
        head = head + ", " + t
    return head + tr(" y ", " and ") + texts[-1]


def verdicts_text() -> Text:
    """The steps in a sentence: ««Ni lo saques» por debajo de 40, «No» de 40 a 59, … y «No salgas sin él» desde 130»."""
    parts = []
    for k, (lo, _, answer, _) in enumerate(VERDICTS):
        q = tr("«", "“") + answer + tr("»", "”")
        if k == 0:
            parts.append(q + tr(" por debajo de {hi}", " under {hi}").format(hi=MINS[1]))
        elif k == len(VERDICTS) - 1:
            parts.append(q + tr(" desde {lo}", " from {lo}").format(lo=lo))
        else:
            parts.append(q + tr(" de {lo} a {hi}", " from {lo} to {hi}").format(lo=lo, hi=MINS[k + 1] - 1))
    return joined(parts)


def description(gap: dict, stations: int) -> Text:
    """What the lens counts, how a hex gets its value, how the grid and the stations differ (from `gap`, the
    station_gap), and the conventions."""
    out = tr(
        "Los días al año con 1 mm de precipitación o más, de media en 1991-2020. Cada hexágono suma sus doce medias "
        "mensuales: las de los puntos de la rejilla diaria ROCIO de AEMET que caen en él (cada 5 km; 2,5 km en "
        "Canarias), o la del punto más cercano a menos de una celda. El día de lluvia va de las 07 h a las 07 h. Las "
        "{stations} estaciones de AEMET con normal OMM 1991-2020 cuentan los mismos días; en sus hexágonos, la rejilla "
        "da una mediana de {median} días más que la estación (de {min} a {max}).",
        "The days a year with 1 mm of precipitation or more, on average over 1991-2020. Each hex adds up its twelve "
        "monthly means: those of the points of AEMET's ROCIO daily grid inside it (every 5 km; 2.5 km in the "
        "Canaries), or that of the nearest point within one cell. A rain day runs from 07 h to 07 h. AEMET's "
        "{stations} stations with a WMO 1991-2020 normal count the same days; on their hexes, the grid gives a median "
        "of {median} days more than the station (from {min} to {max}).").format(
        stations=stations, median=days_num(gap["median"]), min=days_num(gap["min"]), max=days_num(gap["max"]))
    if gap.get("relative") is not None:
        out += tr(" En proporción, una mediana de un {r} más.", " In proportion, a median of {r} more.").format(r=share_text(gap["relative"], 0))
    if len(gap.get("bands", [])) > 1:
        out += tr(" La diferencia es mayor donde más llueve: una mediana de ",
                  " The gap is larger where it rains more: a median of ") + joined(
            [band_text(b, k == 0) for k, b in enumerate(gap["bands"])]) + "."
    if gap.get("pearson") is not None and gap.get("spearman") is not None:
        out += tr(" El orden de los lugares coincide: la correlación entre hexágono y estación es {p} (Pearson) y {s} "
                  "por rangos (Spearman). La rejilla sirve para comparar lugares; su cifra va alta.",
                  " The order of places agrees: the correlation of hex and station is {p} (Pearson) and {s} by ranks "
                  "(Spearman). The grid is good for comparing places; its figure runs high.").format(p=Num(gap["pearson"], CORR_DIGITS), s=Num(gap["spearman"], CORR_DIGITS))
    return out + tr(
        " Una explicación probable, que no hemos medido: al interpolar cada día, una lluvia débil medida en una "
        "estación se reparte por las celdas de alrededor. El recuadro de un hexágono con estación da las dos cifras y, si la de la estación "
        "daría otro veredicto, también ese. «Uno de cada N días» es {year} ÷ los días del hexágono. El veredicto es una "
        "convención nuestra, cortada en cifras redondas de días al año: ",
        " A likely explanation, which we have not measured: interpolating each day spreads a light rain measured at "
        "one station over the cells around it. The tooltip of a hex with a station gives both figures and, if the station's would give "
        "another verdict, that one too. «One day in N» is {year} ÷ the hex's days. The verdict is our convention, cut at "
        "round numbers of days a year: ").format(year=Num(YEAR_DAYS, 2)) + verdicts_text() + "." + ORIGIN


def lenses(world: dict, proj, grid: HexGrid, rocio: dict | None = None, omm: dict | None = None) -> list[dict]:
    """The lens. `rocio` and `omm` are the interims of SOURCES (loaded when omitted)."""
    rocio = load_interim_payload(SOURCE)["data"] if rocio is None else rocio
    omm = load_interim(STATIONS_SOURCE) if omm is None else omm
    owner = world["owner"]
    days = hex_days(rocio["regions"], proj, grid, owner)
    stations = station_rows(omm["stations"], proj, grid, owner, world["states"])
    gap = station_gap(days, stations)
    if gap is None:
        raise ValueError("paraguas: no station on a hex with a grid value")
    cats = categories()
    return [{
        "id": LENS_ID, "group": "land", "name": NAME, "icon": "l-umbrella", "emoji": "☂️", "unit": UNIT,
        "format": "category", "categories": cats, "ramp": [c["color"] for c in cats], "scale": "linear",
        "domain": [0, len(cats) - 1], "higher_is": "neutral", "touch_details": True,
        "source": SOURCE, "also_sources": [STATIONS_SOURCE],
        "null_label": NULL_LABEL, "note": NOTE,
        "description": description(gap, len(stations)),
        "values": [step(d) for d in days],
        "days": days,
        "stations": stations, "station_gap": gap,
        "year_days": YEAR_DAYS,
    }]


# --- check -------------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """The lens in lenses.json: `days` are days in a year and cover the land, each value is its days' verdict, the
    categories are VERDICTS, the stations sit on land hexes, the gap the description quotes is the one the days and
    stations give, and a station far from its hex is a warning, or a NOTE when EXPLAINED gives its reason (a FAIL when
    an explained station is no longer far). The PASS line counts the land hexes in each step. A NOTE on Spain without
    the lens; nothing on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    path = web / "lenses.json"
    if not path.exists():
        return [("NOTE", f"{LENS_ID}: no lenses.json")]
    lens = next((l for l in json.loads(path.read_text())["lenses"] if l["id"] == LENS_ID), None)
    if lens is None:
        return [("NOTE", f"{LENS_ID}: not in lenses.json (process aemet_rocio and omm_normales_es)")]
    owner = json.loads((web / "world.json").read_text())["owner"]
    values = lens.get("days") or []
    bad, lines = [], []
    land = [c for c, o in enumerate(owner) if o >= 0]
    if not len(values) == len(lens["values"]) == len(owner):
        return [("FAIL", f"{LENS_ID}: {len(values)} days and {len(lens['values'])} values for {len(owner)} hexes")]
    if out := [c for c, v in enumerate(values) if v is not None and not (isinstance(v, int) and 0 <= v <= 366)]:
        bad.append(f"{len(out)} days that are not whole days of a year ({out[:5]})")
    elif off := [c for c, v in enumerate(values) if lens["values"][c] != step(v)]:
        bad.append(f"{len(off)} hexes whose value is not the verdict of their days ({off[:5]})")
    if [(c.get("min"), c.get("id")) for c in lens.get("categories", [])] != [(m, i) for m, i, *_ in VERDICTS]:
        bad.append(f"categories {[c.get('id') for c in lens.get('categories', [])]} are not the verdicts")
    held = sum(values[c] is not None for c in land)
    if held < MIN_COVER * len(land):
        bad.append(f"{held} of {len(land)} land hexes with a value, under {MIN_COVER:.0%}")
    stations = lens.get("stations", [])
    if off := [s["name"] for s in stations if not 0 <= s["cell"] < len(owner) or owner[s["cell"]] < 0]:
        bad.append(f"stations off the land: {', '.join(off)}")
    elif (gap := station_gap(values, stations)) != lens.get("station_gap"):
        bad.append(f"station_gap {lens.get('station_gap')} is not the values' {gap}")
    elif f"{num(gap['median'], GAP_DIGITS)} días más" not in lens["description"]:
        bad.append(f"the description does not quote the median gap, {num(gap['median'], GAP_DIGITS)} días")
    if bad:
        return [("FAIL", f"{LENS_ID}: {m}") for m in bad]
    far = {s["name"]: f"{s['name']} ({values[s['cell']]} vs {s['days']:g})" for s in stations
           if values[s["cell"]] is not None and abs(values[s["cell"]] - s["days"]) > GAP_WARN}
    if gone := [name for name in EXPLAINED if name not in far]:
        return [("FAIL", f"{LENS_ID}: {', '.join(gone)} in EXPLAINED but not more than {GAP_WARN} days from its hex")]
    for name, reason in EXPLAINED.items():
        lines.append(("NOTE", f"{LENS_ID}: {far.pop(name)}, more than {GAP_WARN} days from its hex: {reason}"))
    if far:
        lines.append(("WARN", f"{LENS_ID}: stations more than {GAP_WARN} days from their hex: {'; '.join(far.values())}"))
    g = lens["station_gap"]
    per = Counter(lens["values"][c] for c in land if lens["values"][c] is not None)
    steps = ", ".join(f"{i} {per[k]}" for k, (_, i, *_) in enumerate(VERDICTS))
    lines.append(("PASS", f"{LENS_ID}: {held} of {len(land)} land hexes ({steps}), {len(stations)} stations, hex − "
                          f"station median {g['median']:+g} days ({g['min']:+g} to {g['max']:+g})"))
    return lines
