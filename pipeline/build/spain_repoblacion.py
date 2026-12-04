"""«El monte que se replanta»: the hectares planted per 100 ha burnt in each province (DECISIONS E576), one lens in
the hazards group, right after the burnt area of `wildfires` (spain_daily).

* **Years**: the run of years both MITECO's planting by province (miteco_repoblaciones, Anuario de Estadística Forestal)
  and EFFIS's burnt perimeters (effis_incendios) cover, computed from the two interims (2016-2024 when written).
* **Province-years**: a province counts only in the years it has a planting figure (a row with figures in the
  yearbook). A year without one adds neither planting nor fires, never a 0, and the province's tooltip line names it.
* **Planted**: protective plus productive planting, Σ over those years, the base of the Unciv aftermath (E263); the
  afforestation of farmland is left out.
* **Burnt**: the area of the EFFIS fires of those years in the province EFFIS places each one in (its PROVINCE
  attribute, the islands to their province: effis.province_code). Not the burnt hexes: on ~10 km hexes a fire near a
  border lands on the neighbour's hex (Balmaseda 2022, 665 ha, would leave Bizkaia).
* **The value**: planted ÷ burnt × 100, one per province (`values_by: "state"`, log scale, neutral colour: where little
  burns, felling and replanting for timber drive it into the thousands). A province whose rows all say 0 planted keeps
  its 0 (the yearbook's figure) and its line says so. Null for a province with no planting figure in any of the years,
  or no hectare burnt in its years (Ceuta and Melilla have neither), with `null_label`. Spain's figure is the same sum
  over every province-year with a figure, so it is not the aftermath's (all of Spain's planting over all of its fires).

The builder is spain.py, which inserts `lenses()` after `wildfires`; SOURCES go into its REQUIRES. `check()` is found
by pipeline/check.py.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from ..core.lang import Text, and_list, pick, tr
from ..core.store import load_interim
from ..countries import active
from ..sources.es.effis import province_code
from ..sources.es.provinces import PROVINCES, display_name
from . import game_copy, lens_files
from .spain_lens_units import units
from .spain_national import national

SOURCES = ["miteco_repoblaciones", "effis_incendios"]
LENS_ID = "repoblacion"
AFTER = "wildfires"  # the lens it follows in the picker
PER = 100  # hectares planted per this many burnt
DECIMALS, WHOLE_FROM = 2, 10  # two decimals under 10, whole from 10, as the lens writes it
RAMP = ["#0f1a12", "#1d3a22", "#2e5a31", "#477d3f", "#6ea350", "#a9d273"]
MIN_PROVINCES = 45  # check(): provinces with a value (2016-2024: 50)

NAME = tr("Repoblado por cada 100 ha quemadas", "Planted per 100 ha burnt")
UNIT = tr("ha repobladas por cada 100 quemadas", "ha planted per 100 burnt")
NULL_LABEL = tr("Sin cifra en el anuario", "No figure in the yearbook")
NOTE = tr("Compara totales de {first} a {last}: no dice si se plantó donde ardió ni si lo plantado arraigó. Lo quemado "
          "de cada hexágono está en «{burnt_lens}».",
          "It compares totals from {first} to {last}: it does not say whether the planting was where the fire was, nor "
          "whether it took. What burnt in each hex is in “{burnt_lens}”.")
NOTE_AFTER = tr(" El anuario llega a {last}, así que los incendios de {after} no cuentan aquí.",
                " The yearbook stops at {last}, so the fires of {after} do not count here.")
DESCRIPTION = tr(
    "Hectáreas de repoblación protectora y productora que declararon las comunidades autónomas de {first} a {last} "
    "(Anuario de Estadística Forestal del Ministerio para la Transición Ecológica), por cada 100 ha que el EFFIS "
    "cartografió quemadas en la provincia esos mismos años. Cada provincia cuenta solo los años en que tiene cifra de "
    "repoblación: un año sin ella no suma ni lo plantado ni sus incendios, y la línea de la provincia dice cuál. El "
    "EFFIS pone cada incendio en una provincia y recoge los de unas 30 ha o más (desde 2021, con Sentinel-2, también "
    "muchos menores), en cualquier suelo, también el agrícola. En España, con las provincias y años que tienen cifra, "
    "{spain}. De lo repoblado con desglose, unas {tenths} de cada diez hectáreas se plantaron donde ya había bosque, "
    "aunque estuviera sin árboles tras un incendio, una corta o un temporal (segunda repoblación), y el resto en suelo "
    "sin árboles; varias comunidades lo declaran todo de un solo tipo, así que el reparto dice también cómo clasifica "
    "cada una. La forestación de tierras agrícolas no cuenta.",
    "Hectares of protective and productive planting the autonomous communities reported from {first} to {last} "
    "(Anuario de Estadística Forestal, Spain's Ministry for the Ecological Transition), per 100 ha EFFIS mapped burnt "
    "in the province in the same years. Each province counts only the years it has a planting figure: a year without "
    "one adds neither the planting nor its fires, and the province's line says which. EFFIS places each fire in a "
    "province and records fires of about 30 ha or more (since 2021, with Sentinel-2, many smaller ones too), on any "
    "land, farmland included. Spain, over the provinces and years with a figure: {spain}. Of the planting split by "
    "type, about {tenths} hectares in ten went where there was already forest, even if a fire, a felling or a storm "
    "had left it bare (second planting), and the rest on treeless land; several communities report all of it under "
    "one type, so the split also shows how each one classifies it. The afforestation of farmland does not count.")
LINE = tr("{name}: {planted} ha repobladas ({second} sobre monte que ya era bosque{no_split}) y {burnt} ha quemadas, "
          "{years}",
          "{name}: {planted} ha planted ({second} on land that was already forest{no_split}) and {burnt} ha burnt, "
          "{years}")
ZERO = tr("{name}: el anuario da 0 ha repobladas en {years}, con {burnt} ha quemadas esos años",
          "{name}: the yearbook gives 0 ha planted in {years}, with {burnt} ha burnt in those years")
NO_SPLIT = tr("; sin desglose en {years}", "; not split in {years}")
NO_FIGURE = tr("; sin cifra de repoblación en {years}, cuyos incendios no cuentan",
               "; no planting figure in {years}, whose fires do not count")
NO_FIGURE_AT_ALL = tr("{name}: sin cifra de repoblación de {first} a {last}; {burnt} ha quemadas",
                      "{name}: no planting figure from {first} to {last}; {burnt} ha burnt")
NOTHING_BURNT = tr("{name}: {planted} ha repobladas y ninguna hectárea quemada en el EFFIS, {years}",
                   "{name}: {planted} ha planted and no hectare burnt in EFFIS, {years}")


def overlap(planting_years, effis_years: list[int]) -> list[int]:
    """The years both sources cover, which must be a run: planting's keys (strings) within EFFIS's [first, last]."""
    first, last = effis_years
    years = sorted(int(y) for y in planting_years if first <= int(y) <= last)
    if not years or years != list(range(years[0], years[-1] + 1)):
        raise RuntimeError(f"EFFIS {first}-{last} and MITECO {sorted(planting_years)} share no run of years")
    return years


def planted_by_province(provinces: dict, years: list[int]) -> dict[str, dict]:
    """INE code → {planted, second, rows: the years with a planting figure, no_split: those without first and second
    planting} over `years`, for every province with a figure in at least one of them (interim provinces[y][code])."""
    out: dict[str, dict] = {}
    for y in years:
        for code, p in provinces[str(y)].items():
            if p is None or p["total_ha"] is None:  # an empty row, or only reposición de marras
                continue
            o = out.setdefault(code, {"planted": 0.0, "second": 0.0, "rows": [], "no_split": []})
            o["planted"] += p["protective_ha"] + p["productive_ha"]
            o["rows"].append(y)
            if p["second_ha"] is None:
                o["no_split"].append(y)
            else:
                o["second"] += p["second_ha"]
    return out


def burnt_by_province(fires: list[dict]) -> dict[str, dict[int, float]]:
    """INE code → {year: hectares of the EFFIS fires EFFIS places in the province that year}."""
    out: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for f in fires:
        out[province_code(f)][f["year"]] += f["area_ha"]
    return {code: dict(by_year) for code, by_year in out.items()}


def burnt_in(by_year: dict[int, float] | None, years: list[int]) -> float:
    """A province's burnt hectares (burnt_by_province) summed over `years`."""
    return sum((by_year or {}).get(y, 0.0) for y in years)


def ratio(planted: float, burnt: float) -> float:
    """Planted per PER burnt, at the precision the lens shows."""
    v = planted / burnt * PER
    return round(v, DECIMALS) if v < WHOLE_FROM else round(v)


def year_list(years: list[int]) -> Text:
    """Years as runs: "2016-2019 y 2022" / "2016-2019 and 2022"."""
    runs: list[list[int]] = []
    for y in years:
        if runs and y == runs[-1][-1] + 1:
            runs[-1].append(y)
        else:
            runs.append([y])
    return and_list([f"{r[0]}-{r[-1]}" if len(r) > 1 else str(r[0]) for r in runs])


def line(code: str, p: dict | None, burnt: dict[int, float] | None, years: list[int]) -> Text:
    """The province's tooltip line: what it planted (and on forest land) and what burnt in its years with a figure,
    and the years without one."""
    name, (first, last) = display_name(PROVINCES[code][1]), (str(years[0]), str(years[-1]))
    if p is None:
        return NO_FIGURE_AT_ALL.format(name=name, first=first, last=last, burnt=round(burnt_in(burnt, years)))
    ha, rows = burnt_in(burnt, p["rows"]), year_list(p["rows"])
    if ha <= 0:
        text = NOTHING_BURNT.format(name=name, planted=round(p["planted"]), years=rows)
    elif p["planted"] == 0:
        text = ZERO.format(name=name, years=rows, burnt=round(ha))
    else:
        no_split = NO_SPLIT.format(years=year_list(p["no_split"])) if p["no_split"] else ""
        text = LINE.format(name=name, planted=round(p["planted"]), second=round(p["second"]), no_split=no_split,
                           burnt=round(ha), years=rows)
    missing = [y for y in years if y not in p["rows"]]
    return text + NO_FIGURE.format(years=year_list(missing)) if missing else text


def second_share(provinces: dict, years: list[int]) -> float:
    """Second planting's share of the planting that has the split (interim years[y], Spain's sums)."""
    second = sum(provinces[str(y)][k]["second_ha"] for y in years for k in provinces[str(y)]
                 if provinces[str(y)][k] and provinces[str(y)][k]["second_ha"] is not None)
    first = sum(provinces[str(y)][k]["first_ha"] for y in years for k in provinces[str(y)]
                if provinces[str(y)][k] and provinces[str(y)][k]["first_ha"] is not None)
    return second / (second + first)


def lens(codes: list[str], owner: list[int], planted: dict, burnt: dict, years: list[int], rep: dict,
         effis_years: list[int]) -> dict:
    """The lens from the provinces' sums (planted_by_province, burnt_by_province) over each province's years."""
    burnt_rows = {c: burnt_in(burnt.get(c), p["rows"]) for c, p in planted.items()}
    by_code = {c: ratio(planted[c]["planted"], burnt_rows[c]) if burnt_rows.get(c, 0) > 0 else None for c in codes}
    spain = ratio(sum(p["planted"] for p in planted.values()), sum(burnt_rows.values()))
    first, last = str(years[0]), str(years[-1])
    burnt_lens = tr("Superficie quemada {first}-{last}", "Area burnt {first}-{last}").format(
        first=str(effis_years[0]), last=str(effis_years[1]))
    note = NOTE.format(first=first, last=last, burnt_lens=burnt_lens)
    if effis_years[1] > years[-1]:
        note += NOTE_AFTER.format(last=last, after=year_list(list(range(years[-1] + 1, effis_years[1] + 1))))
    tenths = round(10 * second_share(rep["provinces"], years))
    description = DESCRIPTION.format(
        first=first, last=last, tenths=game_copy.number_text(tenths),
        spain=tr("{v} ha repobladas por cada 100 quemadas", "{v} ha planted per 100 burnt").format(v=spain))
    return {
        "id": LENS_ID, "group": "hazards", "name": NAME, "icon": "l-forest", "emoji": "🌱", "ramp": RAMP, "unit": UNIT,
        "format": "float", "decimals": DECIMALS, "whole_from": WHOLE_FROM, "scale": "log", "higher_is": "neutral",
        "source": "miteco_repoblaciones", "also_sources": ["effis_incendios"],
        "note": note, "null_label": NULL_LABEL,
        "description": description, "touch_details": True,
        "values": [by_code[codes[o]] if o >= 0 else None for o in owner],  # spain.py writes them per province
        "values_by": "state", "labels_by": "state",
        "names": [line(c, planted.get(c), burnt.get(c), years) for c in codes],
        **national(spain, "source", DECIMALS),  # already at the lens's precision (ratio)
        "units": units("province", by_code, DECIMALS),
    }


def lenses(world: dict, rep: dict | None = None, effis: dict | None = None) -> list[dict]:
    """[the planted per burnt lens]. `world` is the _world interim; the interims load when not given."""
    rep = load_interim("miteco_repoblaciones") if rep is None else rep
    effis = load_interim("effis_incendios") if effis is None else effis
    years = overlap(rep["years"], effis["years"])
    codes = [s["fips"] if isinstance(s, dict) else s for s in world["states"]]
    planted = planted_by_province(rep["provinces"], years)
    burnt = burnt_by_province([f for f in effis["fires"] if years[0] <= f["year"] <= years[-1]])
    out = lens(codes, world["owner"], planted, burnt, years, rep, effis["years"])
    shown = sum(v is not None for v in out["units"]["values"].values())
    print(f"    repoblacion {years[0]}-{years[-1]}: {shown} provinces, Spain {out['national']} planted per 100 burnt")
    return [out]


def problems(got: dict | None, want: dict, want_values: list, ids: list[str]) -> list[str]:
    """What is wrong with the lens of lenses.json (`got`, values per province) against the one the interims give now
    (`want`, and `want_values` per province): its place after AFTER, each province's value, MIN_PROVINCES of them, the
    years of the overlap in its note, and Spain's figure."""
    if got is None:
        return [f"lens {LENS_ID} missing"]
    bad = []
    if ids.index(LENS_ID) != ids.index(AFTER) + 1:
        bad.append(f"not right after {AFTER}")
    if got.get("values_by") != "state" or got["values"] != want_values:
        bad.append("its province values are not planted ÷ burnt of the interims")
    if sum(v is not None for v in got["values"]) < MIN_PROVINCES:
        bad.append(f"{sum(v is not None for v in got['values'])} provinces with a value, fewer than {MIN_PROVINCES}")
    if got["note"] != pick(want["note"], "es"):
        bad.append("its note does not say the years both sources cover")
    if got.get("national") != want["national"]:
        bad.append(f"national {got.get('national')} is not Σ planted ÷ Σ burnt ({want['national']})")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the lens right after `wildfires`, and its values, note and Spain's figure are what the interims
    give over the years both cover (the lens rebuilt here: Σ planted ÷ Σ burnt per province and for Spain). Nothing to
    check on another country's map."""
    if active().id != "es":
        return []
    world = load_interim("_world")
    (want,) = lenses(world)
    codes = [s["fips"] if isinstance(s, dict) else s for s in world["states"]]
    all_lenses = lens_files.load(Path(web_dir))["lenses"]
    ids = [l["id"] for l in all_lenses]
    got = next((l for l in all_lenses if l["id"] == LENS_ID), None)
    bad = problems(got, want, [want["units"]["values"].get(c) for c in codes], ids)
    if bad:
        return [("FAIL", f"repoblacion: {m}") for m in bad]
    shown = sum(v is not None for v in got["values"])
    return [("PASS", f"repoblacion: after {AFTER}, {shown} provinces with a value, Spain {got['national']} planted "
                     "per 100 burnt, as the interims give them")]
