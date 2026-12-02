"""parecidos.json: pairs of lenses whose province figures rise and fall together, and what is left of each likeness
among provinces of similar population density (the Explorer's «Parecido no es causa» section; DECISIONS A114, A115,
E333-E338, F137, F138).

No lens has a figure per province, so this builder makes one from what the map already shows, with the source, vintage
and licence of the lens itself:

* `residents`: Σ value × residents ÷ Σ residents over the province's hexes with a value, the residents being
  habitantes.json (the Padrón spread the population lens uses). When a hex's value is the residents-weighted mean of its
  municipalities, this is the residents-weighted mean of the province's municipalities.
* `hexes`: the plain mean of the province's land hexes with a value (land cover, wind, sun).
* `per_100k`: Σ the hexes' counts ÷ their residents × 100,000 (the Wikidata point counts).

A province has a figure only when its hexes with a value hold COVERAGE of its residents (of its land hexes, on the
`hexes` basis), so a few border hexes never stand for a province. AGREEMENT measures the method against six province
figures the sources publish themselves; the file carries the errors and the page states them.

Each pair is compared on the provinces with a figure in both lenses, Ceuta and Melilla left out (each is one hex, and
their densities are far beyond any province's). Figures spanning LOG_SPAN times or more, all positive, are compared in
log10. The control is log10 of density (residents of the province's land hexes ÷ their land, lenses.land_km2):

* r: Pearson (statistics.correlation);
* partial r on log density: (r_ab − r_az·r_bz) / √((1 − r_az²)(1 − r_bz²)), on the pair's own provinces;
* 95 % intervals: tanh(atanh(r) ± Z95 / √(n − 3)), and n − 4 for the partial (Fisher 1921, 1924).

Lenses that cannot give a fair province figure are left out with their reason (`left_out`), and pairs that look alike
by construction (same source, one derived from the other, the same thing twice, a shared numerator) are never tested
(`trivial`). Spain-only; it reads the built web files and writes no lens.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from statistics import StatisticsError, correlation, linear_regression, median

from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_web, write_web
from .lenses import land_km2
from .spain_daily import religious_share, works_elsewhere

FILE = "parecidos"
CRIME_PER = 1000  # the crime lens counts offences per 1,000 residents (spain_crime.PER)
# lens id → (its source, the source's own province figure from the interim's province row): see agreement()
AGREEMENT = {
    "crime": ("balance_criminalidad", None),  # offences ÷ the Padrón residents of the province: needs ine_padron
    "life_expectancy": ("ine_esperanza_vida", lambda row: row),
    "foreign_born": ("ine_censo_nacimiento", lambda row: row["abroad"] / row["total"] if row.get("total") else None),
    "commuters": ("ine_censo_lugar_trabajo", works_elsewhere),
    "religious_weddings": ("ine_matrimonios", religious_share),
    "wage": ("aeat_mercado_trabajo", lambda row: row.get("mean")),
}
REQUIRES = ["lenses.json", "states.json", "world.json", "habitantes.json", "_world", "ine_padron",
            *(src for src, _ in AGREEMENT.values())]
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

CONTROL = "density"
OUT = ("51", "52")  # Ceuta and Melilla
MIN_N = 40  # provinces a lens, and a pair, needs
COVERAGE = 0.95  # of the province's residents (or land hexes) its hexes with a value must hold
TIES = 10  # a lens with this many provinces on one figure is left out
LOG_SPAN = 10  # max ÷ min from which a lens is compared in log10
Z95 = 1.959964
RESIDUAL_TOL = 0.02  # check: r of the residuals vs the stored partial
CHECK_TOL = 1e-3  # check: r and partial recomputed from the file
AGREE_MEDIAN, AGREE_MAX = 0.01, 0.15  # check: hex-made province figures vs the published ones
SIG = 4  # significant digits of the values

# The province figure of each lens: its basis and, for a ratio, what it counts on top (two lenses with the same
# numerator look alike by construction: see trivial_groups).
LENSES = {
    **{k: ("residents", None) for k in (
        "income", "poverty", "age", "foreign_born", "bachelors", "homeownership", "home", "tourist_homes", "bars",
        "broadband", "commuters", "hospital", "urgent_care", "surgery_wait", "specialist_wait", "religious_weddings",
        "life_expectancy", "oldest_old", "centenarians", "life_expectancy_65", "crime", "municipal_spending",
        "municipal_taxes", "municipal_debt", "payment_period", "registered_unemployment", "affiliates", "land_value",
        "ponencia_age", "plan_age", "participacion", "fragmentacion", "apellidos_diez")},
    "irpf": ("residents", "irpf_quota"), "irpf_share": ("residents", "irpf_quota"),
    "wage": ("residents", "wages"), "wage_share": ("residents", "wages"),
    **{k: ("hexes", None) for k in (
        "forest", "farmland", "developed", "wind_speed", "solar_ghi", "irrigable", "livestock", "suelo_urbano",
        "suelo_urbanizable", "rural_value", "wildfires", "lynx", "bear", "wolf", "imperial_eagle", "bearded_vulture")},
    **{k: ("per_100k", None) for k in ("heritage", "museums", "castles", "bullrings", "beaches")},
}

# Lenses left out by decision, each with its reason.
DECLARED = {
    "party": tr("Es un índice nuestro hecho con bares, viviendas turísticas y fiestas: compararlo con esas lentes sería "
                "compararlo consigo mismo.",
                "It is our own index made of bars, tourist homes and fiestas: comparing it with those lenses would "
                "compare it with itself."),
    "apellido": tr("Cambia con el apellido que escribe quien mira el mapa.",
                   "It changes with the surname the visitor types."),
    "food": tr("Las zonas de las denominaciones se solapan, así que sus recuentos por hexágono no se suman por "
               "provincia.",
               "The areas of the designations overlap, so their counts per hex do not add up by province."),
    "dishes": tr("Mide lo que Wikipedia ha escrito sobre la cocina de cada provincia tanto como la cocina misma.",
                 "It measures what Wikipedia has written about each province's cooking as much as the cooking itself."),
    "fiestas": tr("Cada comunidad declara sus fiestas de interés turístico con sus propias reglas.",
                  "Each autonomous community declares its fiestas of tourist interest by its own rules."),
    "great_people": tr("Cuenta nacimientos de muchos siglos, y dividirlos entre los residentes de hoy no da una tasa.",
                       "It counts births over many centuries, and dividing them by today's residents gives no rate."),
    "renewables_mw": tr("Una sola central de cientos de MW decide la cifra de una provincia.",
                        "A single plant of hundreds of MW decides a province's figure."),
}

RULES = {
    "category": tr("Es una categoría, no una cifra.", "It is a category, not a number."),
    "control": tr("Es la densidad de población, la cifra frente a la que se mide lo que queda de cada parecido.",
                  "It is population density, the figure each likeness is measured against."),
    "community": tr("Todas las provincias de una misma comunidad tienen la misma cifra: el dato es de la comunidad, no "
                    "de la provincia.",
                    "Every province of an autonomous community has the same figure: the data belong to the community, "
                    "not to the province."),
    "ties": tr("{n} provincias tienen la misma cifra, y con tantos empates el coeficiente de Pearson diría poco.",
               "{n} provinces share the same figure, and with that many ties Pearson's coefficient would say little."),
    "coverage": tr("Solo {n} provincias tienen dato en el {cover} de sus residentes o de sus hexágonos, y hacen falta "
                   "{min}.",
                   "Only {n} provinces have a value over {cover} of their residents or hexes, and {min} are needed."),
    "undeclared": tr("Es una lente nueva y aún no se ha decidido cómo hacer su cifra por provincia.",
                     "It is a new lens, and how to make its province figure has not been decided yet."),
}

# Pairs that look alike by construction. Kinds: same_source, derived, same_thing (same_numerator comes from LENSES).
TRIVIAL = [
    ("same_source", ["income", "poverty", "wage_share", "irpf", "irpf_share", "wage"],
     tr("Salen de las mismas declaraciones de la renta: el Atlas de renta del INE se hace con datos de la AEAT, y el IRPF "
        "y los salarios, con las mismas declaraciones y retenciones.",
        "They come from the same tax returns: INE's income atlas is made from AEAT data, and IRPF and wages from the "
        "same returns and withholdings.")),
    ("same_source", ["land_value", "ponencia_age", "rural_value"],
     tr("Salen de la misma estadística del Catastro por municipio.",
        "They come from the same Catastro statistics by municipality.")),
    ("same_source", ["suelo_urbano", "suelo_urbanizable", "plan_age"],
     tr("Salen del mismo Sistema de Información Urbana.", "They come from the same Urban Information System (SIU).")),
    ("same_source", ["life_expectancy", "life_expectancy_65"],
     tr("Salen de las mismas tablas de mortalidad del INE.", "They come from the same INE mortality tables.")),
    ("same_source", ["oldest_old", "centenarians"],
     tr("Cuentan a los mayores en el mismo censo por edad.", "They count older residents in the same census by age.")),
    ("same_source", ["participacion", "fragmentacion"],
     tr("Salen de los mismos resultados electorales.", "They come from the same election results.")),
    ("same_source", ["forest", "farmland", "developed"],
     tr("Son partes de un mismo todo en CORINE: el suelo que es bosque no es cultivo ni suelo urbano.",
        "They are shares of one whole in CORINE: land that is forest is neither farmland nor built-up.")),
    ("same_source", ["municipal_spending", "municipal_taxes"],
     tr("Salen de las mismas liquidaciones de los presupuestos municipales, donde ingresos y gastos se cuadran.",
        "They come from the same settled municipal budgets, where revenue and spending balance.")),
    ("same_source", ["heritage", "museums", "castles", "bullrings"],
     tr("Son recuentos de la misma base, Wikidata, y todos los castillos de España son Bien de Interés Cultural por ley.",
        "They are counts from the same database, Wikidata, and every castle in Spain is protected by law as a site of "
        "cultural interest (BIC).")),
    ("derived", ["hospital", "urgent_care"],
     tr("Los puntos de urgencias incluyen los hospitales públicos de la lente de hospitales.",
        "The urgent care points include the public hospitals of the hospital lens.")),
    ("same_thing", ["developed", "suelo_urbano"],
     tr("Las dos miden suelo urbano, una con imágenes de satélite (CORINE) y otra con los planes de urbanismo (SIU).",
        "Both measure urban land, one from satellite images (CORINE) and one from the town plans (SIU).")),
]
SAME_NUMERATOR = tr(
    "Son dos cocientes con el mismo numerador, y eso solo ya tiende a hacer que se parezcan aunque sus denominadores no "
    "tengan nada que ver (el argumento de Pearson, 1897, para un denominador común).",
    "They are two ratios with the same numerator, which on its own tends to make them look alike even when their "
    "denominators have nothing in common (Pearson's 1897 argument for a shared denominator).")

EXCLUDED = tr(
    "{name} ocupa un solo hexágono del mapa, así que las cifras de suelo no dicen nada de ella, y su densidad (unos "
    "{density} habitantes por km²) queda muy lejos de la de cualquier provincia.",
    "{name} covers a single hex of the map, so the land figures say nothing about it, and its density (some {density} "
    "residents per km²) is far beyond any province's.")
EXCLUDED_NAMES = {"51": tr("Ceuta", "Ceuta"), "52": tr("Melilla", "Melilla")}

COLUMNS = ["a", "b", "n", "r", "lo", "hi", "pr", "plo", "phi"]


# --- pure functions -------------------------------------------------------------------------------------------------

def sig(v: float | None, digits: int = SIG) -> float | None:
    return None if v is None else float(f"{v:.{digits}g}")


def province_figures(values: list, owner: list[int], people: list, basis: str, n_prov: int) -> list:
    """One figure per province (index into world["states"]) from the hexes' values: see the module doc. None where the
    hexes with a value hold less than COVERAGE of the province's residents (of its land hexes on the `hexes` basis)."""
    num, den, have, total = ([0.0] * n_prov for _ in range(4))
    for v, o, p in zip(values, owner, people):
        if o < 0:
            continue
        w = 1.0 if basis == "hexes" else float(p or 0)
        total[o] += w
        if v is None:
            continue
        have[o] += w
        if basis == "hexes":
            num[o] += v
            den[o] += 1
        elif basis == "residents":
            num[o] += v * w
            den[o] += w
        elif basis == "per_100k":
            num[o] += v
            den[o] += w
        else:
            raise ValueError(f"unknown basis {basis!r}")
    scale = 1e5 if basis == "per_100k" else 1.0
    return [num[i] / den[i] * scale if total[i] and den[i] and have[i] / total[i] >= COVERAGE else None
            for i in range(n_prov)]


def province_density(owner: list[int], people: list, land: list, n_prov: int) -> list:
    """Residents of each province's land hexes ÷ the land of those hexes (lenses.land_km2), per km²."""
    pop, km2 = [0.0] * n_prov, [0.0] * n_prov
    for o, p, a in zip(owner, people, land):
        if o >= 0:
            pop[o] += p or 0
            km2[o] += a
    return [pop[i] / km2[i] if km2[i] else None for i in range(n_prov)]


def in_sample(fips: list[str]) -> list[bool]:
    return [f not in OUT for f in fips]


def copied_from_community(figs: list, community: list, keep: list[bool]) -> bool:
    """True when, in every community with two or more provinces with a figure (and at least two such communities), all
    its provinces share one figure: the data are the community's."""
    by: dict[str, set] = {}
    count: Counter = Counter()
    for v, c, k in zip(figs, community, keep):
        if k and v is not None:
            by.setdefault(c, set()).add(sig(v))
            count[c] += 1
    multi = [c for c in by if count[c] >= 2]
    return len(multi) >= 2 and all(len(by[c]) == 1 for c in multi)


def most_tied(figs: list, keep: list[bool]) -> int:
    """How many provinces share the most common figure."""
    c = Counter(sig(v) for v, k in zip(figs, keep) if k and v is not None)
    return max(c.values()) if c else 0


def eligible(lens: dict, figs: list, community: list, keep: list[bool]) -> tuple[str | None, dict]:
    """(None, {}) when the lens is compared, else (the rule that leaves it out, the values of its reason)."""
    lid = lens["id"]
    if "categories" in lens or lens.get("format") == "category":
        return "category", {}
    if lid == CONTROL:
        return "control", {}
    if lid in DECLARED:
        return "declared", {}
    if lid not in LENSES:
        return "undeclared", {}
    n = sum(1 for v, k in zip(figs, keep) if k and v is not None)
    if n < MIN_N:
        return "coverage", {"n": n, "min": MIN_N, "cover": f"{COVERAGE:.0%}".replace("%", " %")}
    if copied_from_community(figs, community, keep):
        return "community", {}
    tied = most_tied(figs, keep)
    if tied >= TIES:
        return "ties", {"n": tied}
    return None, {}


def use_log(vals: list[float]) -> bool:
    """log10 when every figure is positive and they span LOG_SPAN times or more."""
    return bool(vals) and min(vals) > 0 and max(vals) / min(vals) >= LOG_SPAN


def transform(vals: list, log: bool) -> list:
    return [None if v is None else math.log10(v) if log else v for v in vals]


def partial(r_ab: float, r_az: float, r_bz: float) -> float:
    """The correlation of a and b with z held fixed (first-order partial correlation)."""
    return (r_ab - r_az * r_bz) / math.sqrt((1 - r_az ** 2) * (1 - r_bz ** 2))


def interval(r: float, n: int, controls: int = 0) -> tuple[float, float]:
    """The 95 % interval of a correlation from Fisher's z: tanh(atanh(r) ± Z95 / √(n − 3 − controls))."""
    z, se = math.atanh(r), 1 / math.sqrt(n - 3 - controls)
    return math.tanh(z - Z95 * se), math.tanh(z + Z95 * se)


def residuals(x: list, z: list) -> list:
    """What each value has over the least-squares line of x on z (over the entries where both exist)."""
    idx = [i for i, (a, b) in enumerate(zip(x, z)) if a is not None and b is not None]
    slope, icept = linear_regression([z[i] for i in idx], [x[i] for i in idx])
    out = [None] * len(x)
    for i in idx:
        out[i] = x[i] - (icept + slope * z[i])
    return out


def pair_stats(xa: list, xb: list, z: list) -> dict | None:
    """r, partial r on z and their intervals over the entries where all three exist (None below MIN_N)."""
    idx = [i for i, (a, b, c) in enumerate(zip(xa, xb, z)) if a is not None and b is not None and c is not None]
    n = len(idx)
    if n < MIN_N:
        return None
    a, b, c = ([v[i] for i in idx] for v in (xa, xb, z))
    try:
        r, r_az, r_bz = correlation(a, b), correlation(a, c), correlation(b, c)
    except StatisticsError:
        return None
    pr = partial(r, r_az, r_bz)
    lo, hi = interval(r, n)
    plo, phi = interval(pr, n, 1)
    return {"n": n, "r": r, "lo": lo, "hi": hi, "pr": pr, "plo": plo, "phi": phi}


def trivial_groups(ids: list[str], lenses: dict = LENSES, declared: list = TRIVIAL) -> list[tuple[str, list[str], object]]:
    """The declared trivial groups plus one per numerator shared by two or more of `ids` (kind same_numerator)."""
    by_num: dict[str, list[str]] = {}
    for lid in ids:
        numerator = lenses.get(lid, (None, None))[1]
        if numerator:
            by_num.setdefault(numerator, []).append(lid)
    return list(declared) + [("same_numerator", group, SAME_NUMERATOR) for group in by_num.values() if len(group) > 1]


def trivial_pairs(groups) -> set[frozenset]:
    return {frozenset((a, b)) for _, g, _ in groups for i, a in enumerate(g) for b in g[i + 1:]}


def pairs(ids: list[str], tx: dict[str, list], z: list, groups) -> list[list]:
    """Every pair of `ids` that is not trivial and has MIN_N provinces: rows of COLUMNS, sorted by |r| descending."""
    skip = trivial_pairs(groups)
    rows = []
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            b = ids[j]
            if frozenset((a, b)) in skip:
                continue
            s = pair_stats(tx[a], tx[b], z)
            if s:
                rows.append([i, j, s["n"], *(round(s[k], 3) for k in ("r", "lo", "hi", "pr", "plo", "phi"))])
    rows.sort(key=lambda row: (-abs(row[3]), row[0], row[1]))
    return rows


def r_crit(n: int) -> float:
    """|r| that pure noise passes 5 times in 100 with n provinces."""
    return math.tanh(Z95 / math.sqrt(n - 3))


def relative_errors(made: dict[str, float], published: dict[str, float]) -> dict | None:
    """{median, max, worst} of |made − published| ÷ published over the provinces with both."""
    errs = {f: abs(made[f] - p) / p for f, p in published.items() if p and made.get(f) is not None}
    if not errs:
        return None
    worst = max(errs, key=errs.get)
    return {"median": round(median(errs.values()), 4), "max": round(errs[worst], 4), "worst": worst}


# --- build ----------------------------------------------------------------------------------------------------------

def published_figures(lid: str, padron: dict) -> dict[str, float]:
    """The source's own figure of each province for an AGREEMENT lens."""
    source, fn = AGREEMENT[lid]
    data = load_interim(source)
    if lid == "crime":
        year = str(data["year"])
        pops: Counter = Counter()
        for code, m in padron["municipalities"].items():
            pops[code[:2]] += m["pop"].get(year) or 0
        return {p: row["total"] * CRIME_PER / pops[p] for p, row in data["provinces"].items() if pops[p]}
    return {p: v for p, row in data["provinces"].items() if (v := fn(row)) is not None}


def document(lens_list: list[dict], fips: list[str], community: list, owner: list[int], people: list,
             land: list, published: dict[str, dict]) -> dict:
    """The parecidos.json document (texts as lang.Text)."""
    n_prov = len(fips)
    keep = in_sample(fips)
    density = province_density(owner, people, land, n_prov)
    z = [math.log10(d) if k and d else None for d, k in zip(density, keep)]
    figs = {lens["id"]: province_figures(lens["values"], owner, people, LENSES[lens["id"]][0], n_prov)
            for lens in lens_list if lens["id"] in LENSES and "categories" not in lens}
    left_out, ids = [], []
    for lens in lens_list:
        rule, values = eligible(lens, figs.get(lens["id"], []), community, keep)
        if rule is None:
            ids.append(lens["id"])
        else:
            reason = DECLARED[lens["id"]] if rule == "declared" else RULES[rule].format(**values)
            left_out.append({"id": lens["id"], "rule": rule, "reason": reason})
    out_lenses, tx = [], {}
    for lid in ids:
        vals = [v if k else None for v, k in zip(figs[lid], keep)]
        log = use_log([v for v in vals if v is not None])
        tx[lid] = transform(vals, log)
        res = residuals(tx[lid], z)
        both = [i for i, (a, b) in enumerate(zip(tx[lid], z)) if a is not None and b is not None]
        out_lenses.append({
            "id": lid, "basis": LENSES[lid][0], "log": log,
            "values": [sig(v) for v in figs[lid]],
            "resid": [sig(v) for v in res],
            "r_control": round(correlation([tx[lid][i] for i in both], [z[i] for i in both]), 3),
            "n": len(both),
        })
    groups = trivial_groups(ids)
    rows = pairs(ids, tx, z, groups)
    n_max = max((row[2] for row in rows), default=sum(keep))
    agreement = []
    for lid, (source, _) in AGREEMENT.items():
        if lid not in figs:
            continue
        made = {f: v for f, v, k in zip(fips, figs[lid], keep) if k and v is not None}
        e = relative_errors(made, {f: v for f, v in published[lid].items() if f not in OUT})
        if e:
            agreement.append({"lens": lid, "source": source, **e})
    return {
        "version": 1,
        "provinces": fips,
        "excluded_provinces": {f: EXCLUDED.format(name=EXCLUDED_NAMES[f], density=int(round(density[fips.index(f)] or 0, -1)))
                               for f in OUT if f in fips},
        "control": {"lens": CONTROL, "basis": "hexes_land", "values": [sig(d) for d in density], "log": True},
        "lenses": out_lenses,
        "left_out": left_out,
        "trivial": [{"kind": k, "lenses": group, "reason": reason} for k, group, reason in groups],
        "pairs": {"columns": COLUMNS, "rows": rows},
        "tested": len(rows),
        "r_crit": round(r_crit(n_max), 3),
        "agreement": agreement,
    }


def build() -> None:
    lens_list = load_web("lenses.json", texts=True)["lenses"]
    world = load_web("world.json")
    states = load_web("states.json")
    people = load_web("habitantes.json")["people"]
    samples = load_interim("_world")["county_samples"]
    padron = load_interim("ine_padron")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    land = [land_km2(grid, s) if o >= 0 else 0.0 for s, o in zip(samples, owner)]
    fips = [s["fips"] for s in world["states"]]
    by_fips = {s["fips"]: s for s in states}
    community = [(by_fips.get(f, {}).get("community") or {}).get("code") for f in fips]
    published = {lid: published_figures(lid, padron) for lid in AGREEMENT}
    doc = document(lens_list, fips, community, owner, people, land, published)
    names = {lens["id"]: lens["name"] for lens in lens_list}
    print(f"    {len(doc['lenses'])} lenses compared, {len(doc['left_out'])} left out; {doc['tested']} pairs; "
          f"r_crit {doc['r_crit']}")
    for row in doc["pairs"]["rows"][:3]:
        a, b = doc["lenses"][row[0]]["id"], doc["lenses"][row[1]]["id"]
        print(f"      {names[a]['es']} · {names[b]['es']}: r {row[3]:+.3f}, partial {row[6]:+.3f} (n {row[2]})")
    for a in doc["agreement"]:
        print(f"      {a['lens']}: median {a['median']:.2%}, max {a['max']:.2%} ({a['worst']})")
    write_web(f"{FILE}.json", doc)


# --- check ----------------------------------------------------------------------------------------------------------

CHECK_PAIRS = (("bachelors", "income"), ("home", "developed"))


def recompute(doc: dict, a: str, b: str) -> dict | None:
    """pair_stats of lenses a and b from the file's own values (Ceuta and Melilla out)."""
    by = {lens["id"]: lens for lens in doc["lenses"]}
    keep = in_sample(doc["provinces"])
    ctl = doc["control"]
    z = transform([v if k else None for v, k in zip(ctl["values"], keep)], ctl["log"])
    xa, xb = (transform([v if k else None for v, k in zip(by[x]["values"], keep)], by[x]["log"]) for x in (a, b))
    return pair_stats(xa, xb, z)


def problems(doc: dict) -> list[str]:
    """What is wrong with a parecidos.json (empty when nothing is)."""
    out = []
    if doc.get("version") != 1 or not isinstance(doc.get("provinces"), list):
        return ["missing version or provinces"]
    n_prov = len(doc["provinces"])
    if n_prov != 52:
        out.append(f"{n_prov} provinces, expected 52")
    lenses = doc.get("lenses", [])
    ids = [lens["id"] for lens in lenses]
    for lens in lenses:
        if len(lens["values"]) != n_prov or len(lens["resid"]) != n_prov:
            out.append(f"{lens['id']}: values/resid must have {n_prov} entries")
    if len(doc["control"]["values"]) != n_prov:
        out.append(f"control: values must have {n_prov} entries")
    if CONTROL in ids:
        out.append(f"{CONTROL} is the control and cannot be compared")
    if doc["pairs"]["columns"] != COLUMNS:
        out.append(f"pairs columns {doc['pairs']['columns']} != {COLUMNS}")
    col = {c: i for i, c in enumerate(COLUMNS)}
    skip = trivial_pairs([(t["kind"], t["lenses"], None) for t in doc.get("trivial", [])])
    rows = doc["pairs"]["rows"]
    if doc.get("tested") != len(rows):
        out.append(f"tested {doc.get('tested')} but {len(rows)} pairs")
    stored = {}
    for row in rows:
        a, b = ids[row[col["a"]]], ids[row[col["b"]]]
        if row[col["n"]] < MIN_N:
            out.append(f"{a}–{b}: n {row[col['n']]} < {MIN_N}")
        if frozenset((a, b)) in skip:
            out.append(f"{a}–{b} is a trivial pair")
        stored[frozenset((a, b))] = row
    for a, b in CHECK_PAIRS:
        row = stored.get(frozenset((a, b)))
        if row is None:
            out.append(f"{a}–{b}: missing from pairs")
            continue
        got = recompute(doc, ids[row[col["a"]]], ids[row[col["b"]]])
        if not got or abs(got["r"] - row[col["r"]]) > CHECK_TOL or abs(got["pr"] - row[col["pr"]]) > CHECK_TOL:
            out.append(f"{a}–{b}: stored r {row[col['r']]}, partial {row[col['pr']]} but the file's values give "
                       f"{got and round(got['r'], 3)}, {got and round(got['pr'], 3)}")
    by = {lens["id"]: lens for lens in lenses}
    worst = 0.0
    for row in rows:
        ra, rb = by[ids[row[col["a"]]]]["resid"], by[ids[row[col["b"]]]]["resid"]
        idx = [i for i, (x, y) in enumerate(zip(ra, rb)) if x is not None and y is not None]
        try:
            rr = correlation([ra[i] for i in idx], [rb[i] for i in idx])
        except StatisticsError:
            continue
        worst = max(worst, abs(rr - row[col["pr"]]))
    if worst > RESIDUAL_TOL:
        out.append(f"the residuals' r strays {worst:.3f} from a stored partial (tolerance {RESIDUAL_TOL})")
    for a in doc.get("agreement", []):
        if a["median"] > AGREE_MEDIAN or a["max"] > AGREE_MAX:
            out.append(f"agreement {a['lens']}: median {a['median']:.1%}, max {a['max']:.1%} ({a['worst']}) beyond "
                       f"{AGREE_MEDIAN:.0%} / {AGREE_MAX:.0%}")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """parecidos.json, on a map that has it: shape, 52 provinces, pairs of MIN_N provinces or more, no trivial pair and no
    density among them, two pairs recomputed from the file's own values, the residuals against the partials, and the
    hex-made province figures against the published ones."""
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return []
    doc = json.loads(path.read_text())
    bad = problems(doc)
    if bad:
        return [("FAIL", f"{FILE}.json: {m}") for m in bad]
    out = [("PASS", f"{FILE}.json: {len(doc['lenses'])} lenses, {doc['tested']} pairs, r_crit {doc['r_crit']}")]
    undeclared = [x["id"] for x in doc["left_out"] if x["rule"] == "undeclared"]
    if undeclared:
        out.append(("WARN", f"{FILE}.json: lenses with no province basis in spain_parecidos.LENSES: {undeclared}"))
    return out
