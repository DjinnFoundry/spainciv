"""Years to repay the debt: the lens «Años para pagar la deuda» (`debt_years`, group «Hacienda pública», after the town
hall debt) and the figures of the Economy advisor's subsection (deuda_anos.json). DECISIONS E437-E440.

Each town hall's outstanding debt at 31 December of CONPREL's year (sources/es/deuda_viva.py, DeudaVivaCierreConprel)
over its ahorro bruto of that year: current income (chapters 1-5) less current spending (chapters 1-4) of its CONPREL
liquidation, as the Ministerio de Hacienda defines it in «Haciendas Locales en cifras». Ahorro neto would also take off
the year's repayments (chapter 9) and count them twice. The ratio explodes where the savings are near zero, so the lens
shows six classes, not a number: no debt, four bands of years (BANDS, our convention) and debt without savings.

A hex adds the debt and the savings of its municipalities with a liquidation, each split among the hexes by its
residents on them (the parts in `weights`, as spain_national.unit_residents counts them), and takes the class of the
sums; it is null when none of them has a liquidation. One tooltip line per municipality goes in a file of its own that
the map loads when the lens opens (`places_from`, PLACES), as the other municipal lenses of the group; a hex whose
municipalities fall in different classes opens its lines with MIXED. deuda_anos.json
sums the same figures for Spain and each province: sums of the town halls with a liquidation, never the ministry's
raised totals. Nothing here names a town hall outside its own tooltip line (E440). spain.py calls `build()`, writes the
lens and FILES, and puts SOURCES in its REQUIRES.
"""

from __future__ import annotations

from datetime import date

from ..core.lang import Num, Text, tr
from ..core.store import load_interim
from ..sources.es.ine_daily import province_of
from ..sources.es.provinces import PROVINCES
from .lenses import places_file
from .spain_crime import hex_units
from .spain_daily import share_text
from .spain_hacienda import COMMON, NULL, _units, check_on_map
from .spain_national import unit_residents
from .texts_es import date_text

SOURCES = ["conprel_liquidaciones", "deuda_viva_cierre_conprel"]
LENS = "debt_years"
FILE = "deuda_anos"  # web/data/deuda_anos.json, the advisor's figures by province
PLACES = "hacienda_deuda_anos"  # the tooltip lines (places_from)
FILES = [FILE, PLACES]
INCOME, SPENDING = range(1, 6), range(1, 5)  # current income and current spending chapters (ahorro bruto)
BANDS = (1, 5, 10)  # years: our cut-offs; neither the law nor Hacienda sets a deadline (E438)
CATEGORIES = [
    ("no_debt", tr("Sin deuda", "No debt"), "#f3ecd2"),
    ("under_1", tr("Menos de 1 año", "Under 1 year"), "#d9c58a"),
    ("1_5", tr("De 1 a 5 años", "1 to 5 years"), "#b9974e"),
    ("5_10", tr("De 5 a 10 años", "5 to 10 years"), "#8a6a2e"),
    ("10_plus", tr("10 años o más", "10 years or more"), "#5a3f17"),
    ("no_savings", tr("Sin ahorro en {year}", "No savings in {year}"), "#7a4b8c"),
]
MIXED = tr("Clase de la suma de estos municipios", "Class of these municipalities added up")
RAMP = [color for _, _, color in CATEGORIES]
INDEX = {c: k for k, (c, _, _) in enumerate(CATEGORIES)}


# ------------------------------------------------------------------ formulas


def gross_saving(chapters: dict) -> float:
    """Ahorro bruto: income chapters 1-5 less spending chapters 1-4 (a missing chapter is 0)."""
    return sum(chapters.get(f"I{c}", 0) for c in INCOME) - sum(chapters.get(f"G{c}", 0) for c in SPENDING)


def category(debt: float, saving: float) -> str:
    """The class of a debt and a saving: no debt, no savings (≤ 0), or the band of debt ÷ saving (half-open, so exactly
    one year is in «1 to 5»)."""
    if debt == 0:
        return "no_debt"
    if saving <= 0:
        return "no_savings"
    years = debt / saving
    return next((c for c, top in zip(("under_1", "1_5", "5_10"), BANDS) if years < top), "10_plus")


def hex_categories(geoids: list[str], weights: list, debt: dict[str, float], saving: dict[str, float]) -> list:
    """Per hex, the index in CATEGORIES of its summed debt and savings (municipalities with a liquidation, `saving`,
    each by its share of residents on the hex); None where none of them has one."""
    residents = unit_residents(weights)
    out = []
    for parts in weights:
        owed = saved = 0.0
        held = False
        for k, p in parts:
            code = geoids[k]
            if code in saving and p > 0:
                f = p / residents[k]
                owed += f * debt[code]
                saved += f * saving[code]
                held = True
        out.append(INDEX[category(owed, saved)] if held else None)
    return out


def mixed_hexes(geoids: list[str], weights: list, debt: dict[str, float], saving: dict[str, float]) -> list[bool]:
    """Per hex, whether its municipalities with a liquidation fall in different classes, so the hex's class (that of
    the sums) can differ from the line of the municipality its header names."""
    return [len({category(debt[geoids[k]], saving[geoids[k]]) for k, p in parts if p > 0 and geoids[k] in saving}) > 1
            for parts in weights]


def decimals(years: float) -> int:
    """Decimals a figure of years is shown with: one under the last band (10), whole years from there (the advisor's
    table, deudaAnos.js, follows the same rule)."""
    return 1 if years < BANDS[-1] else 0


def _euros(x: float) -> Text:
    return tr("{x} €", "€{x}").format(x=Num(x, 0))


def line(name: str, debt: float | None, saving: float | None, year: int) -> Text:
    """«Valmojado: 2,3 años (deuda de 596.909 € ÷ ahorro bruto de 261.284 € en 2024)»: one decimal under 10 years,
    whole years from there; a town hall with no debt, without savings or without a liquidation («Abla: sin liquidación
    de 2024») says so. A ratio just under a band's edge that would round up to it says «menos de N años», so the figure
    never reads as the next class (0,991 is «menos de 1 año», not «1,0 años»)."""
    y = str(year)
    if saving is None:
        return tr("{name}: sin liquidación de {y}", "{name}: no {y} liquidation").format(name=name, y=y)
    if debt == 0:
        return tr("{name}: sin deuda a 31 de diciembre de {y}", "{name}: no debt at 31 December {y}").format(name=name, y=y)
    if saving <= 0:
        how = tr("negativo", "negative") if saving < 0 else tr("de cero", "zero")
        return tr("{name}: deuda de {d} y ahorro bruto {how} en {y}", "{name}: debt of {d} and {how} gross savings in {y}"
                  ).format(name=name, d=_euros(debt), how=how, y=y)
    years = debt / saving
    if round(years, 1) == 0:
        shown = tr("menos de 0,1 años", "under 0.1 years")
    elif edge := next((e for e in BANDS if years < e <= round(years, decimals(years))), None):
        shown = tr("menos de {n} años", "under {n} years").format(n=edge) if edge > 1 else tr("menos de 1 año", "under 1 year")
    else:
        shown = tr("{n} años", "{n} years").format(n=Num(years, decimals(years)))
    return tr("{name}: {years} (deuda de {d} ÷ ahorro bruto de {s} en {y})",
              "{name}: {years} (debt of {d} ÷ gross savings of {s} in {y})").format(
        name=name, years=shown, d=_euros(debt), s=_euros(saving), y=y)


def figures(codes: list[str], debt: dict[str, float], saving: dict[str, float]) -> dict:
    """Sums over the municipalities `codes` that have a liquidation: debt, savings, years, how many report of how many,
    and how many fall in each class. `years` is None both when none reports and when the summed savings are ≤ 0;
    `no_savings_sum` tells the second apart."""
    reporting = [c for c in codes if c in saving]
    owed, saved = sum(debt[c] for c in reporting), sum(saving[c] for c in reporting)
    classes = dict.fromkeys(INDEX, 0)
    for c in reporting:
        classes[category(debt[c], saving[c])] += 1
    return {"debt": round(owed), "saving": round(saved),
            "years": round(owed / saved, 2) if reporting and saved > 0 else None,
            "no_savings_sum": bool(reporting) and saved <= 0,
            "reporting": len(reporting), "municipalities": len(codes),
            "no_debt": classes["no_debt"], "no_savings": classes["no_savings"], "classes": classes}


# ------------------------------------------------------------------ inputs


def inputs(conprel: dict, debt: dict, geoids: list[str]) -> tuple[dict[str, float], dict[str, float]]:
    """(debt, ahorro bruto) by INE code, the second only for the town halls with a liquidation; raises unless the debt
    is at the close of CONPREL's year and covers every town hall with a liquidation."""
    if debt["date"] != f"{conprel['year']}-12-31":
        raise RuntimeError(f"debt_years: debt at {debt['date']}, liquidations of {conprel['year']}")
    check_on_map(conprel["municipalities"], geoids, "CONPREL")
    check_on_map(debt["municipalities"], geoids, "Deuda viva")
    owed = debt["municipalities"]
    if missing := sorted(set(conprel["municipalities"]) - set(owed)):
        raise RuntimeError(f"debt_years: liquidations without a debt row: {missing[:10]}")
    return owed, {c: gross_saving(b["chapters"]) for c, b in conprel["municipalities"].items()}


def doc(conprel: dict, debt: dict, geoids: list[str]) -> dict:
    """web/data/deuda_anos.json: Spain's and each province's figures, for the Economy advisor."""
    owed, saving = inputs(conprel, debt, geoids)
    by_province: dict[str, list[str]] = {}
    for g in geoids:
        by_province.setdefault(province_of(g), []).append(g)
    return {"year": conprel["year"], "debt_date": debt["date"], "debt_updated": debt["updated"],
            "conprel_updated": conprel["updated"], "bands": list(BANDS), "sources": SOURCES[::-1],
            "spain": figures(geoids, owed, saving),
            "provinces": {p: figures(by_province.get(p, []), owed, saving) for p in sorted(PROVINCES)}}


# ------------------------------------------------------------------ the lens


def lens(conprel: dict, debt: dict, names: dict[str, str], geoids: list[str], weights: list) -> tuple[dict, dict]:
    """The lens and its places_from file: one tooltip line per municipality of the map."""
    owed, saving = inputs(conprel, debt, geoids)
    year = conprel["year"]
    hexes = hex_units(_units({g: None for g in geoids}), geoids, weights)
    lines = [line(names[k], owed.get(k), saving.get(k), year) for k in hexes["keys"]]
    # A mixed hex opens its lines with MIXED, so a header naming a town hall of another class does not read as its own.
    lines.append(MIXED)
    labels = [[len(lines) - 1, *ls] if mixed else ls
              for ls, mixed in zip(hexes["labels"], mixed_hexes(geoids, weights, owed, saving))]
    spain = figures(geoids, owed, saving)
    covered = sum(owed[c] for c in geoids if c in saving) / sum(owed.get(c, 0) for c in geoids)
    y = str(year)
    description = tr(
        "Deuda viva de cada ayuntamiento a {date} (Protocolo de Déficit Excesivo; Ministerio de Hacienda, fichero del "
        "{debt_updated}) dividida entre su ahorro bruto de {y}: lo que ingresó por operaciones corrientes (capítulos 1 "
        "a 5) menos lo que gastó en ellas, intereses incluidos (capítulos 1 a 4), como define el ahorro bruto Hacienda "
        "en Haciendas Locales en cifras, con la liquidación de CONPREL (base de datos del {conprel_updated}). Son los "
        "años que tardaría en pagar su deuda si dedicara a ello todo lo que le sobra, con el ahorro de {y} repetido "
        "cada año y sin pedir más préstamos. Se usa el ahorro bruto y no el neto "
        "porque el neto ya descuenta lo que se devolvió ese año. Los cortes de 1, 5 y 10 años son una convención de "
        "este mapa; ni la ley ni Hacienda fijan un plazo. La lente Deuda del ayuntamiento da euros por habitante con "
        "el fichero más reciente; esta, años, con la deuda del mismo año que el ahorro. España, sumando los {n} "
        "ayuntamientos con liquidación, que deben el {covered} de la deuda: {spain} años. CONPREL consolida el "
        "ayuntamiento con sus organismos autónomos y la deuda cuenta además otros entes dependientes; no entran los "
        "ingresos de capital (capítulos 6 y 7), y un año sin ahorro puede ser puntual. Un hexágono suma la deuda y el "
        "ahorro de sus municipios con liquidación, repartidos por población, y queda en gris si ninguno la tiene. Como "
        "la clase es la de la suma, un hexágono mixto puede esconder un ayuntamiento sin ahorro; el tooltip da la "
        "cifra de cada municipio.",
        "Each town hall's outstanding debt at {date} (Excessive Deficit Procedure; Ministerio de Hacienda, file of "
        "{debt_updated}) divided by its {y} gross savings (ahorro bruto): what it took in from current operations "
        "(chapters 1 to 5) less what it spent on them, interest included (chapters 1 to 4), as Hacienda defines "
        "ahorro bruto in its yearly report on local finances, from the CONPREL liquidation (database of {conprel_updated}). "
        "It is the years it would take to pay its debt if it put everything it has left towards it, with the {y} "
        "savings repeated every year and no new borrowing. Gross savings are "
        "used rather than net savings because the net figure already takes off what was repaid that year. The 1, 5 "
        "and 10 year cut-offs are this map's convention; neither the law nor Hacienda sets a deadline. The Town hall "
        "debt lens gives euros per inhabitant from the latest file; this one gives years, with the debt of the same "
        "year as the savings. Spain, adding the {n} town halls with a liquidation, which owe {covered} of the debt: "
        "{spain} years. CONPREL consolidates the town hall with its organismos autónomos and the debt also counts "
        "other dependent bodies; capital income (chapters 6 and 7) is left out, and a year without savings can be a "
        "one-off. A hex adds the debt and savings of its municipalities with a liquidation, split by population, and "
        "is left grey if none has one. As the class is that of the sums, a mixed hex can hide a town hall without "
        "savings; the tooltip gives each municipality's figure.").format(
        date=date_text(date.fromisoformat(debt["date"])), debt_updated=date_text(date.fromisoformat(debt["updated"])),
        conprel_updated=date_text(date.fromisoformat(conprel["updated"])), y=y, n=spain["reporting"],
        covered=share_text(covered, 1), spain=Num(spain["years"], 1))
    categories = [{"id": c, "name": name.format(year=y), "color": color} for c, name, color in CATEGORIES]
    out = {
        **COMMON, "id": LENS, "name": tr("Años para pagar la deuda", "Years to repay the debt"), "icon": "l-debt-years",
        "emoji": "🧮", "unit": tr("años de ahorro bruto para pagar la deuda", "years of gross savings to repay the debt"),
        "format": "category", "domain": [0, len(CATEGORIES) - 1], "categories": categories, "ramp": RAMP,
        "source": "deuda_viva_cierre_conprel", "also_sources": ["conprel_liquidaciones"],
        "null_label": NULL["budget"].format(year=y), "places_from": PLACES, "description": description,
        "values": hex_categories(geoids, weights, owed, saving),
    }
    return out, places_file(lines, labels)


def build(padron: dict, geoids: list[str], weights: list) -> tuple[list[dict], dict[str, dict]]:
    """[the lens] and the web data files (FILES) by name."""
    conprel, debt = (load_interim(s) for s in SOURCES)
    names = {code: m["display"] for code, m in padron["municipalities"].items()}
    out, places = lens(conprel, debt, names, geoids, weights)
    shown = doc(conprel, debt, geoids)
    s = shown["spain"]
    print(f"    debt years {conprel['year']}: Spain {s['years']} years over {s['reporting']} of {s['municipalities']} "
          "town halls; " + ", ".join(f"{c} {n}" for c, n in s["classes"].items()))
    return [out], {FILE: shown, PLACES: places}
