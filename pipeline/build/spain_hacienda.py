"""Spain's public finance lenses (group «Hacienda pública») and the data of the Economy advisor's section.

* **Income tax per return** (`irpf`): the AEAT's «cuota resultante de la autoliquidación» ÷ its number of returns,
  per municipality over 1,000 inhabitants; every smaller one takes its province's group of small municipalities,
  which the AEAT publishes itself (sources/es/aeat_irpf.py). Null in the foral territories, which the statistic
  does not cover.
* **Income tax as a share of gross income** (`irpf_share`): the same cuota ÷ the gross income of the returns.
* **Town hall spending** (`municipal_spending`): CONPREL's consolidated recognised obligations, chapters 1-7, ÷ the
  Padrón of 1 January of the budget's year. How each town hall's spending and income split, per €100, is
  spain_cien.py's lens «Cada 100 € del ayuntamiento» (an extension, web/js/ext/cien) and the advisor's «Cada 100 €»,
  for Spain and each province.
* **Local taxes and fees** (`municipal_taxes`): the recognised rights of income chapters 1-3, same denominator.
* **Town hall debt** (`municipal_debt`): outstanding debt at 31 December (Excessive Deficit Procedure) ÷ the Padrón
  of 1 January of that year (the latest there is), for every ayuntamiento.

Each lens is spread to hexes like the income lens (the population-weighted mean of the hex's municipalities with a
figure). The two IRPF lenses share one tooltip line per municipality or group, and the three municipal lenses one per
municipality. Those lines are about 11,000 and would make lenses.json, which every visit downloads, half as big again,
so they go in two files of their own that the map loads when one of these lenses first opens (`places_from`,
`PLACES`). `hacienda_doc` sums the same figures by province for the advisor: sums of the municipalities that report,
never the ministry's population-raised estimates. The builder is spain.py, which calls `build()` and writes the lenses
and the FILES; SOURCES go into its REQUIRES.
"""

from __future__ import annotations

import gzip
import json
from datetime import date
from pathlib import Path

from ..core.lang import Num, Text, join_texts, pct, tr
from ..core.store import load_interim
from ..sources.es.aeat_irpf import FORAL
from ..sources.es.conprel import NON_FINANCIAL
from . import spain_cien
from ..sources.es.ine_daily import province_of
from ..sources.es.provinces import PROVINCES, display_name
from .lenses import _spread, places_file
from .spain_crime import hex_units
from .spain_daily import SPREAD, by_municipality, listed_or_rest
from .spain_longevity import PLACES as CENTENARIANS_PLACES
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .spain_transit import date_text

SOURCES = ["aeat_irpf_municipios", "conprel_liquidaciones", "deuda_viva_ayuntamientos"]
GROUP = {"id": "hacienda", "name": tr("Hacienda pública", "Public finance")}
FILE = "hacienda"  # web/data/hacienda.json, the advisor's figures by province
# The tooltip lines of the lenses ({names, labels}, places_from): one file for the IRPF lenses, one for the municipal.
PLACES = {"irpf": "hacienda_irpf", "municipal": "hacienda_municipios"}
FILES = [FILE, *PLACES.values(), *spain_cien.FILES]
# lenses.json and its English overlay, gzipped, the first download of every visit (check): 487 and 67 kB before this
# group, 550 and 69 kB with its five lenses of values, and a little room; raised to 750 kB when the energy lenses
# added 26 kB of values alone (716 kB). The land zoning lenses took it to 774 kB with values alone, and the centenarians'
# 3,400 lines went out to their own file (730 kB). A lens with many tooltip lines takes them out to a file of its own
# (places_from, names_from) rather than raise this.
LENSES_GZIP_BUDGET = {"lenses.json": 750_000, "lenses.en.json": 90_000}
# places_from files whose lines name only some of the hexes with a value (check): the centenarians lens has a value in
# every hex (Spain's rate where nobody is 100) and a line only where a municipality has centenarians. Their check is the
# other way round: no line in a hex without a value.
PARTIAL_PLACES = {CENTENARIANS_PLACES}
# The AEAT group of a province's small municipalities may count fewer than the map: in 2024 Guadalajara (2), Soria,
# Teruel and Toledo (1 each) have municipalities of 6 to 10 inhabitants it does not count. Allowed per province: this
# many municipalities and inhabitants (check_irpf).
GROUP_GAP = {"municipalities": 2, "inhabitants": 25}
SMALL_MAX = 1000  # the AEAT lists every municipality over this many inhabitants (Padrón of 1 January after the year)
SPENDING = [f"G{c}" for c in NON_FINANCIAL]  # non-financial spending
TAXES = {"I1": tr("directos", "direct"), "I2": tr("indirectos", "indirect"),
         "I3": tr("tasas y otros", "fees and other")}  # CONPREL's income chapters 1-3, as the tooltip names them
LOW_COVERAGE = 6  # the description names this many provinces with the smallest share of liquidations
NULL = {
    "irpf": tr("Régimen foral: el IRPF lo gestionan las haciendas forales, fuera de esta estadística de la AEAT",
               "Foral regime: income tax is managed by the foral treasuries, outside this AEAT statistic"),
    "budget": tr("Sin liquidación de {year} en el Ministerio de Hacienda", "No {year} liquidation at the Ministerio de "
                 "Hacienda"),
}
COMMON = {"group": "hacienda", "scale": "linear", "higher_is": "neutral"}
EUROS = {"format": "eur", "decimals": 0}  # whole euros in the tooltip: "1049 €", not "1 mil €" over lines of 1042
RAMPS = {
    "irpf": ["#0d1b2a", "#1b3a5c", "#2f6690", "#3a9bb8", "#8fd3d1", "#e8f8f0"],
    "irpf_share": ["#1a0f2e", "#3b1f5c", "#6b3b8f", "#a35fa8", "#d99ac5", "#f8e1f0"],
    "municipal_spending": ["#1c1206", "#4a2c0c", "#7d4d15", "#b37d2a", "#e0b55a", "#fbeab0"],
    "municipal_taxes": ["#0a1f14", "#174a2c", "#2a7a46", "#55a868", "#9dd49a", "#e6f7d8"],
    "municipal_debt": ["#101626", "#24304f", "#3d4f7c", "#6276a6", "#97a8cf", "#dfe6f5"],
}


# ------------------------------------------------------------------ formulas


def per_return(c: dict) -> float | None:
    """Income tax due per return; None under statistical secrecy."""
    return c["tax"] / c["declarations"] if c.get("tax") is not None and c.get("declarations") else None


def tax_share(c: dict) -> float | None:
    """Income tax due ÷ gross income of the returns."""
    return c["tax"] / c["gross_income"] if c.get("tax") is not None and c.get("gross_income") else None


def spending(b: dict) -> float:
    return sum(b["chapters"].get(k, 0) for k in SPENDING)


def taxes(b: dict) -> float:
    return sum(b["chapters"].get(k, 0) for k in TAXES)


def per_capita(amount: float | None, residents: int | None) -> float | None:
    return amount / residents if amount is not None and residents else None


def pops_of(padron: dict, year: int) -> dict[str, int]:
    """The Padrón of 1 January `year` of every municipality that has one."""
    return {c: m["pop"][str(year)] for c, m in padron["municipalities"].items() if m["pop"].get(str(year))}


# ------------------------------------------------------------------ checks


def check_irpf(irpf: dict, pops_next: dict[str, int], geoids: list[str]) -> None:
    """Raise unless every listed municipality is on the map with the inhabitants its page counts, the Padrón of
    1 January after the tax year (a page under a wrong code, aeat_irpf.CODE_FIXES, would fail here), and unless each
    province's group of small municipalities is the map's unlisted ones: none over SMALL_MAX inhabitants (one missing
    from the AEAT menus would otherwise take the group's figure unseen), and the group's count and inhabitants those
    of the unlisted municipalities, short by at most GROUP_GAP."""
    on_map, listed = set(geoids), irpf["municipalities"]
    year = irpf["year"] + 1
    if missing := sorted(set(listed) - on_map):
        raise RuntimeError(f"IRPF: listed municipalities not on the map: {missing[:10]}")
    if odd := [(c, m.get("name"), m["inhabitants"], pops_next.get(c)) for c, m in listed.items()
               if m["inhabitants"] != pops_next.get(c)]:
        raise RuntimeError(f"IRPF: inhabitants unlike the Padrón of {year}: {odd[:10]}")
    unlisted: dict[str, list[str]] = {}
    for g in geoids:
        if g not in listed and province_of(g) not in FORAL:
            unlisted.setdefault(province_of(g), []).append(g)
    if big := sorted((c, pops_next[c]) for codes in unlisted.values() for c in codes if pops_next.get(c, 0) > SMALL_MAX):
        raise RuntimeError(f"IRPF: municipalities over {SMALL_MAX} inhabitants in {year} with no page: {big[:10]}")
    for p, codes in sorted(unlisted.items()):
        group = irpf["rest_of_province"].get(p)
        gap = {"municipalities": len(codes) - (group or {}).get("municipalities", 0),
               "inhabitants": sum(pops_next.get(c, 0) for c in codes) - (group or {}).get("inhabitants", 0)}
        if group is None or not all(0 <= gap[k] <= GROUP_GAP[k] for k in GROUP_GAP):
            raise RuntimeError(f"IRPF: province {p}'s group of small municipalities is not its {len(codes)} unlisted "
                               f"ones (short by {gap})")


def check_on_map(codes, geoids: list[str], what: str) -> None:
    if missing := sorted(set(codes) - set(geoids)):
        raise RuntimeError(f"{what}: municipalities not on the map: {missing[:10]}")


# ------------------------------------------------------------------ tooltip lines
# One line per place, shared by the lenses that show the same places (labels_from): the IRPF line by both IRPF
# lenses, the municipal line by the three budget and debt lenses. Short, so lenses.json stays within its budget.


def small_name(province: str) -> Text:
    """'Toledo, municipios de hasta 1.000 hab.' (AEAT's group of the small municipalities of a province)."""
    return tr("{p}, municipios de hasta 1.000 hab.", "{p}, municipalities of up to 1,000").format(
        p=display_name(PROVINCES[province][1]))


def _pct(x: float, decimals: int = 1) -> Text:
    return tr(pct(x, decimals, "es"), pct(x, decimals, "en"))


def irpf_line(name, c: dict) -> Text:
    """'Zarzalejo: 4218 €/decl., 13,7 % de la renta bruta, 949 decl.'."""
    if per_return(c) is None:
        return tr("{name}: secreto estadístico", "{name}: statistical secrecy").format(name=name)
    return tr("{name}: {eur} €/decl., {share} de la renta bruta, {n} decl.",
              "{name}: €{eur}/return, {share} of gross income, {n} returns").format(
        name=name, eur=Num(per_return(c), 0), share=_pct(tax_share(c)), n=c["declarations"])


def municipal_line(name, budget: dict | None, pop_budget: int | None, debt: float | None, pop_debt: int | None,
                   year: int, debt_year: int) -> Text:
    """'Zarzalejo, €/hab.: gasto 1187, impuestos 471, deuda 102 (1946 hab. en 2025)': spending and taxes per resident
    of the budget's year, the debt per resident of the debt's, whose count goes next to it; a town hall without a
    liquidation or without debt says so."""
    out = tr("{name}, €/hab.: ", "{name}, € per inh.: ").format(name=name)
    if budget and pop_budget:
        out += tr("gasto {s}, impuestos {t}, ", "spending {s}, taxes {t}, ").format(
            s=Num(spending(budget) / pop_budget, 0), t=Num(taxes(budget) / pop_budget, 0))
    else:
        out += tr("sin liquidación de {year}, ", "no {year} liquidation, ").format(year=str(year))
    if debt is None or not pop_debt:
        return out + tr("deuda sin dato", "debt: no figure")
    residents = tr(" ({pop} hab. en {year})", " ({pop} inh. in {year})").format(pop=pop_debt, year=str(debt_year))
    if debt == 0:
        return out + tr("sin deuda", "no debt") + residents
    return out + tr("deuda {d}", "debt {d}").format(d=Num(debt / pop_debt, 0)) + residents


# ------------------------------------------------------------------ the lenses


def _units(municipalities: dict, rest: dict | None = None) -> dict:
    """The shape of spain_crime.hex_units and spain_daily.listed_or_rest: listed municipalities and, per province, the
    rest."""
    return {"municipalities": municipalities, "rest_of_province": rest or {}, "unit_of": province_of}


def percentile(values: list[float], q: float) -> float:
    vals = sorted(values)
    return vals[round(q * (len(vals) - 1))]


def coverage(budgets: dict, geoids: list[str]) -> dict[str, tuple[int, int]]:
    """(municipalities with a liquidation, municipalities on the map) by province."""
    out: dict[str, list[int]] = {}
    for g in geoids:
        c = out.setdefault(province_of(g), [0, 0])
        c[0] += g in budgets
        c[1] += 1
    return {p: (a, b) for p, (a, b) in sorted(out.items())}


def coverage_text(cov: dict[str, tuple[int, int]]) -> Text:
    """'Las provincias con menos: Araba/Álava 0 de 51, …; en los demás territorios forales: Gipuzkoa 80 de 88, …': the
    LOW_COVERAGE provinces with the smallest share of municipalities with a liquidation, then the foral provinces
    not among them (the advisor names Álava and Navarra)."""
    def one(p: str) -> Text:
        return tr("{p} {a} de {b}", "{p} {a} of {b}").format(p=display_name(PROVINCES[p][1]), a=cov[p][0], b=cov[p][1])

    low = sorted(cov, key=lambda p: (cov[p][0] / cov[p][1], p))[:LOW_COVERAGE]
    out = tr("Las provincias con menos: ", "The provinces with fewest: ") + join_texts([one(p) for p in low])
    if foral := [p for p in FORAL if p in cov and p not in low]:
        out += tr("; en los demás territorios forales: ", "; in the other foral territories: ") + \
            join_texts([one(p) for p in foral])
    return out + "."


def irpf_lenses(irpf: dict, names: dict[str, str], geoids: list[str], weights: list) -> tuple[list[dict], dict]:
    """The two IRPF lenses and their places_from file."""
    units = _units(irpf["municipalities"], irpf["rest_of_province"])
    hexes = hex_units(units, geoids, weights)
    named = [(names[k], units["municipalities"][k]) if k in units["municipalities"] else
             (small_name(k), units["rest_of_province"][k]) for k in hexes["keys"]]
    year, spain = irpf["year"], irpf["spain"]

    def spread(fn, digits: int) -> list:
        return _spread(weights, by_municipality(geoids, listed_or_rest(units, fn)), digits)

    source = tr(
        "Estadística de los declarantes del IRPF por municipios de la AEAT, ejercicio {year}, páginas del {updated}",
        "AEAT, Estadística de los declarantes del IRPF por municipios, tax year {year}, pages of {updated}").format(
        year=str(year), updated=date_text(date.fromisoformat(irpf["updated"])))
    how = tr(
        "Los {n} municipios de más de 1.000 habitantes (Padrón de 1 de enero de {next}) tienen su propia cifra; cada "
        "uno de los demás toma la del grupo de municipios de hasta 1.000 habitantes de su provincia, que la AEAT "
        "publica aparte, así que en el campo se ve sobre todo la cifra de ese grupo, un color por provincia. "
        "La cuota suma la parte estatal y la autonómica del impuesto, así que cada comunidad pesa "
        "también por su propia tarifa; en Ceuta y Melilla es la que queda tras la deducción del 60 % del artículo "
        "68.4 de la Ley del IRPF. La estadística cubre el régimen fiscal común: en el País Vasco y Navarra el IRPF lo "
        "gestionan las haciendas forales y sus hexágonos quedan en blanco. El tooltip da de cada municipio o grupo "
        "las dos cifras y el número de declaraciones (decl.).",
        "The {n} municipalities over 1,000 inhabitants (Padrón of 1 January {next}) have their own figure; every "
        "other one takes that of its province's group of municipalities of up to 1,000 inhabitants, which the AEAT "
        "publishes separately, so the countryside mostly shows that group's figure, one colour per province. "
        "The cuota adds the state and the regional parts of the tax, so each community also "
        "weighs by its own brackets; in Ceuta and Melilla it is what remains after the 60% deduction of article 68.4 "
        "of the income tax law. The statistic covers the common tax regime: in the Basque Country and Navarre the "
        "foral treasuries manage income tax and their hexes are left blank. The tooltip gives both figures and the "
        "number of returns of each municipality or group.").format(n=len(irpf["municipalities"]), next=str(year + 1))
    common_regime = tr("El territorio de régimen fiscal común (sin el País Vasco ni Navarra), con los no residentes",
                       "The common tax regime (without the Basque Country and Navarre), non-residents included")
    lenses = [
        {**COMMON, **EUROS, "id": "irpf", "name": tr("IRPF por declaración", "Income tax per return"), "icon": "l-irpf",
         "emoji": "🧾", "unit": tr("cuota del IRPF por declaración, €", "income tax due per return, €"),
         "ramp": RAMPS["irpf"], "source": "aeat_irpf_municipios", "null_label": NULL["irpf"],
         "description": tr(
             "Cuota resultante de la autoliquidación del IRPF dividida por el número de declaraciones ({source}). Es "
             "por declaración, no por persona: una declaración conjunta cuenta una vez. {regime}: {spain} € por "
             "declaración. {how} {spread}",
             "Income tax due on the return («cuota resultante de la autoliquidación») divided by the number of "
             "returns ({source}). It is per return, not per person: a joint return counts once. {regime}: €{spain} "
             "per return. {how} {spread}").format(
             source=source, regime=common_regime, spain=Num(per_return(spain), 0), how=how, spread=SPREAD),
         "values": spread(per_return, 0)},
        {**COMMON, "id": "irpf_share", "name": tr("IRPF sobre la renta bruta", "Income tax as a share of gross income"),
         "icon": "l-irpf-share", "emoji": "📊",
         "unit": tr("cuota del IRPF ÷ renta bruta declarada", "income tax due ÷ declared gross income"),
         "format": "pct", "decimals": 1, "ramp": RAMPS["irpf_share"], "source": "aeat_irpf_municipios",
         "null_label": NULL["irpf"],
         "description": tr(
             "Cuota resultante de la autoliquidación dividida por la renta bruta de las mismas declaraciones: un "
             "cociente nuestro entre dos cifras de la AEAT ({source}). La renta bruta es, como la define la AEAT, la "
             "renta antes de impuestos de los declarantes, sin reducciones fiscales y con la renta exenta, así que un "
             "municipio con muchas rentas exentas (el ingreso mínimo vital, una indemnización por despido) sale con un "
             "porcentaje más bajo también por eso. Sale de los mismos registros que la renta del INE de la lente de "
             "Renta, que por eso no se repite aquí. {regime}: {spain}. {how} {spread}",
             "Income tax due on the return divided by the gross income of the same returns: our ratio of two AEAT "
             "figures ({source}). Gross income is, as the AEAT defines it, the declarants' income before tax, without "
             "tax allowances and with exempt income, so a municipality with much exempt income (the minimum living "
             "income, severance pay) also gets a lower share for that reason. It comes from the same records as INE's "
             "income in the Income lens, which is why it is not repeated here. {regime}: {spain}. {how} "
             "{spread}").format(
             source=source, regime=common_regime, spain=_pct(tax_share(spain)), how=how, spread=SPREAD),
         "values": spread(tax_share, 3)},
    ]
    for lens in lenses:
        lens["places_from"] = PLACES["irpf"]
    return lenses, places_file([irpf_line(n, c) for n, c in named], hexes["labels"])


def municipal_lenses(conprel: dict, debt: dict, names: dict[str, str], pops_b: dict[str, int],
                     pops_d: dict[str, int], geoids: list[str], weights: list) -> tuple[list[dict], dict]:
    """Town hall spending, local taxes and town hall debt, per inhabitant, and their places_from file: one tooltip line
    per municipality."""
    year, debt_year = conprel["year"], int(debt["date"][:4])
    budgets = {c: b for c, b in conprel["municipalities"].items() if pops_b.get(c)}
    owed = debt["municipalities"]
    units = _units({g: None for g in geoids})
    hexes = hex_units(units, geoids, weights)
    lines = [municipal_line(names[k], budgets.get(k), pops_b.get(k), owed.get(k), pops_d.get(k), year, debt_year)
             for k in hexes["keys"]]

    def spread(fn) -> list:
        return _spread(weights, by_municipality(geoids, lambda c: fn(budgets[c]) / pops_b[c] if c in budgets else None),
                       0)

    def own(fn) -> dict:
        return unit_figures("municipality", {c: fn(b) / pops_b[c] for c, b in budgets.items()}, 0)

    cov = coverage(budgets, geoids)
    per_head = {c: spending(b) / pops_b[c] for c, b in budgets.items()}
    top = max(per_head, key=per_head.get)
    source = tr(
        "liquidación de {year} del presupuesto consolidado de cada ayuntamiento con sus organismos autónomos "
        "(CONPREL, Ministerio de Hacienda, base de datos del {updated}), por habitante del Padrón de 1 de enero de "
        "{year}",
        "{year} liquidation of each town hall's consolidated budget with its organismos autónomos (CONPREL, "
        "Ministerio de Hacienda, database of {updated}), per Padrón inhabitant of 1 January {year}").format(
        year=str(year), updated=date_text(date.fromisoformat(conprel["updated"])))
    reported = tr(
        "Hacienda tiene la liquidación de {n} de los {total} ayuntamientos y ciudades autónomas, y no se estima nada "
        "en lugar de las que faltan: un hexágono con municipios sin liquidación muestra la media de los que la tienen, "
        "y queda en blanco solo si no tiene ninguno. {low} Son cifras de cada ayuntamiento, no los totales de España "
        "que el ministerio eleva a toda la población.",
        "Hacienda has the liquidation of {n} of the {total} ayuntamientos and autonomous cities, and nothing is "
        "estimated in place of the missing ones: a hex with municipalities without one shows the mean of those that "
        "have it, and is left blank only if none has. {low} These are each town hall's own figures, not the "
        "ministry's national totals raised to the whole population.").format(
        n=len(budgets), total=len(geoids), low=coverage_text(cov))
    small = tr(
        "En los municipios muy pequeños la cifra por habitante puede ser extrema, porque se divide entre pocos "
        "vecinos: entre el percentil 1 y el 99 va de {p1} a {p99} € por habitante, y la mayor es de {max} € en un "
        "municipio de {pop} habitantes. El hexágono pondera por población.",
        "In very small municipalities the figure per inhabitant can be extreme, as it is divided among few "
        "residents: from the 1st to the 99th percentile it goes from €{p1} to €{p99} per inhabitant, and the highest "
        "is €{max} in a municipality of {pop} inhabitants. The hex weighs by population.").format(
        p1=Num(percentile(list(per_head.values()), 0.01), 0), p99=Num(percentile(list(per_head.values()), 0.99), 0),
        max=Num(per_head[top], 0), pop=pops_b[top])
    tooltip = tr(
        "El tooltip da de cada municipio del hexágono su gasto, sus impuestos y tasas y su deuda por habitante, y "
        "junto a la deuda los habitantes por los que se divide (Padrón de 1 de enero de {debt_year}).",
        "The tooltip gives, for each municipality of the hex, its spending, its taxes and fees and its debt per "
        "inhabitant, and next to the debt the inhabitants it is divided by (Padrón of 1 January {debt_year})."
    ).format(debt_year=str(debt_year))
    print(f"    CONPREL {year}: {len(budgets)} of {len(geoids)} municipalities on the map have a liquidation; by "
          "province " + ", ".join(f"{p} {a}/{b}" for p, (a, b) in cov.items()))
    null = NULL["budget"].format(year=str(year))
    when = date.fromisoformat(debt["date"])
    residents = sum(pops_d.get(c, 0) for c in owed)
    lenses = [
        {**COMMON, **EUROS, "id": "municipal_spending", "name": tr("Gasto del ayuntamiento", "Town hall spending"),
         "icon": "l-town-spending", "emoji": "🏛️",
         "unit": tr("gasto no financiero por habitante, €", "non-financial spending per inhabitant, €"),
         "ramp": RAMPS["municipal_spending"], "source": "conprel_liquidaciones", "null_label": null,
         "description": tr(
             "Obligaciones reconocidas netas de los capítulos 1 a 7 de gastos (personal, bienes y servicios, "
             "intereses, transferencias, fondo de contingencia e inversiones: el gasto no financiero) de la {source}. "
             "En qué se va cada 100 € de ese gasto y de dónde sale cada 100 € del ingreso, de cada ayuntamiento, está "
             "en la lente «Cada 100 € del ayuntamiento», y de España y de cada provincia, en el consejero de Economía. "
             "{reported} {small} {tooltip} {spread}",
             "Net recognised obligations of spending chapters 1 to 7 (staff, goods and services, interest, transfers, "
             "contingency fund and investment: non-financial spending) of the {source}. Where each €100 of that "
             "spending goes and where each €100 of income comes from is in the lens “Every €100 of the town hall” for "
             "each town hall, and in the Economy advisor for Spain and each province. "
             "{reported} {small} {tooltip} {spread}").format(source=source, reported=reported, small=small, tooltip=tooltip,
                                         spread=SPREAD),
         "note": tr("Cuánto gasta por habitante; en qué lo gasta, de cada 100 €, en «Cada 100 € del ayuntamiento».",
                    "How much it spends per inhabitant; what on, of every €100, in “Every €100 of the town hall”."),
         "values": spread(spending), "units": own(spending)},
        {**COMMON, **EUROS, "id": "municipal_taxes", "name": tr("Impuestos y tasas locales", "Local taxes and fees"),
         "icon": "l-town-taxes", "emoji": "💶",
         "unit": tr("impuestos, tasas y otros ingresos por habitante, €",
                    "taxes, fees and other income per inhabitant, €"),
         "ramp": RAMPS["municipal_taxes"], "source": "conprel_liquidaciones", "null_label": null,
         "description": tr(
             "Derechos reconocidos netos de los capítulos 1 a 3 de ingresos, como los llama CONPREL: impuestos "
             "directos (como el IBI), impuestos indirectos y tasas, precios públicos y otros ingresos, de la "
             "{source}. Las devoluciones pueden dejar un capítulo en negativo y se dejan como se publican. No incluye "
             "lo que el ayuntamiento recibe del Estado o de su comunidad (capítulo 4). {reported} {tooltip} {spread}",
             "Net recognised rights of income chapters 1 to 3, as CONPREL names them: direct taxes (such as the "
             "property tax, IBI), indirect taxes, and fees, public prices and other income, of the {source}. Refunds "
             "can leave a chapter negative and are kept as published. It leaves out what the town hall receives "
             "from the State or its community (chapter 4). {reported} {tooltip} {spread}"
         ).format(source=source, reported=reported, tooltip=tooltip, spread=SPREAD),
         "values": spread(taxes), "units": own(taxes)},
        {**COMMON, **EUROS, "id": "municipal_debt", "name": tr("Deuda del ayuntamiento", "Town hall debt"),
         "icon": "l-town-debt", "emoji": "🏦",
         "unit": tr("deuda viva por habitante, €", "outstanding debt per inhabitant, €"),
         "ramp": RAMPS["municipal_debt"], "source": "deuda_viva_ayuntamientos",
         "description": tr(
             "Deuda viva de cada ayuntamiento a {date} en términos del Protocolo de Déficit Excesivo (Ministerio de "
             "Hacienda, con los datos de la Central de Información de Riesgos del Banco de España; fichero del "
             "{updated}), por habitante del Padrón de 1 de enero de {year}. Están los {n} ayuntamientos, también los "
             "del País Vasco y Navarra; un cero es un ayuntamiento sin deuda ({zeros} de ellos). Quedan fuera los "
             "entes dependientes clasificados como sociedades no financieras y {unassigned} millones de euros de "
             "diferencias de conciliación con el Banco de España que no se asignan a ningún municipio. España: {spain} "
             "€ por habitante. {tooltip} {spread}",
             "Outstanding debt of each town hall at {date} in the sense of the Excessive Deficit Procedure (Ministerio "
             "de Hacienda, from the Banco de España's credit register; file of {updated}), per Padrón inhabitant of 1 "
             "January {year}. All {n} town halls are in, the Basque and Navarrese ones too; a zero is a town hall with "
             "no debt ({zeros} of them). Left out: dependent bodies classified as non-financial corporations, and "
             "€{unassigned} million of reconciliation differences with the Banco de España that no municipality is "
             "given. Spain: €{spain} per inhabitant. {tooltip} {spread}").format(
             date=date_text(when), updated=date_text(date.fromisoformat(debt["updated"])), year=str(when.year),
             n=len(owed), zeros=sum(1 for v in owed.values() if v == 0), unassigned=Num(debt["reconciliation"] / 1e6, 1),
             spain=Num(sum(owed.values()) / residents, 0), tooltip=tooltip, spread=SPREAD),
         "values": _spread(weights, by_municipality(geoids, lambda c: per_capita(owed.get(c), pops_d.get(c))), 0)},
    ]
    # Spain's figure (DECISIONS E204): the reporting town halls' total over their residents, as the texts give it.
    reporting = sum(pops_b[c] for c in budgets)
    spain = {"municipal_spending": sum(spending(b) for b in budgets.values()) / reporting,
             "municipal_taxes": sum(taxes(b) for b in budgets.values()) / reporting,
             "municipal_debt": sum(owed.values()) / residents}
    for lens in lenses:
        lens["places_from"] = PLACES["municipal"]
        lens |= national(spain[lens["id"]], "source", 0)
    return lenses, places_file(lines, hexes["labels"])


def build(padron: dict, geoids: list[str], weights: list) -> tuple[list[dict], dict[str, dict]]:
    """The five lenses of the group, in the order the lens list shows them, and the web data files (FILES) by name."""
    irpf, conprel, debt = (load_interim(s) for s in SOURCES)
    names = {code: m["display"] for code, m in padron["municipalities"].items()}
    check_irpf(irpf, pops_of(padron, irpf["year"] + 1), geoids)
    check_on_map(conprel["municipalities"], geoids, "CONPREL")
    check_on_map(debt["municipalities"], geoids, "Deuda viva")
    tax, tax_places = irpf_lenses(irpf, names, geoids, weights)
    town, town_places = municipal_lenses(conprel, debt, names, pops_of(padron, conprel["year"]),
                                         pops_of(padron, int(debt["date"][:4])), geoids, weights)
    cien_cov = coverage_text(coverage(conprel["municipalities"], geoids))
    null = NULL["budget"].format(year=str(conprel["year"]))
    return [*tax, *town], {FILE: hacienda_doc(padron, geoids), PLACES["irpf"]: tax_places,
                           PLACES["municipal"]: town_places,
                           spain_cien.FILE: spain_cien.cien_doc(conprel, geoids, weights, cien_cov, null),
                           spain_cien.MUNICIPIOS: spain_cien.municipios_doc(conprel, geoids,
                                                                            pops_of(padron, conprel["year"]))}


# ------------------------------------------------------------------ the advisor's figures


def irpf_figures(c: dict | None) -> dict | None:
    if not c:
        return None
    return {"declarations": c["declarations"], "tax": c["tax"], "gross_income": c["gross_income"],
            "per_return": _round(per_return(c)), "share": _round(tax_share(c), 4)}


def _round(x: float | None, digits: int = 0):
    return None if x is None else round(x, digits) if digits else round(x)


def budget_figures(codes: list[str], budgets: dict, pops: dict[str, int]) -> dict:
    """Sums over the municipalities `codes`: spending (chapters 1-7) and taxes (income chapters 1-3) of those that
    report, their residents and everyone's, how many report of how many, and where each 100 € goes and comes from
    (spain_cien.figures, chapters 1-9)."""
    reporting = [c for c in codes if c in budgets]
    return {"spending": round(sum(spending(budgets[c]) for c in reporting)),
            "taxes": round(sum(taxes(budgets[c]) for c in reporting)),
            "residents_reporting": sum(pops.get(c, 0) for c in reporting), "residents": sum(pops.get(c, 0) for c in codes),
            "reporting": len(reporting), "municipalities": len(codes),
            "cien": spain_cien.figures(reporting, budgets)}


def debt_figures(codes: list[str], owed: dict, pops: dict[str, int]) -> dict:
    total, residents = sum(owed.get(c, 0) for c in codes), sum(pops.get(c, 0) for c in codes)
    return {"debt": round(total), "residents": residents, "per_capita": _round(per_capita(total, residents))}


def hacienda_doc(padron: dict, geoids: list[str]) -> dict:
    """web/data/hacienda.json: Spain's and each province's figures, for the Economy advisor."""
    irpf, conprel, debt = (load_interim(s) for s in SOURCES)
    by_province: dict[str, list[str]] = {}
    for g in geoids:
        by_province.setdefault(province_of(g), []).append(g)
    provinces = sorted(PROVINCES)
    pops_b, pops_d = pops_of(padron, conprel["year"]), pops_of(padron, int(debt["date"][:4]))
    budgets = {c: b for c, b in conprel["municipalities"].items() if pops_b.get(c)}
    return {
        "irpf": {"year": irpf["year"], "updated": irpf["updated"], "source": "aeat_irpf_municipios",
                 "spain": irpf_figures(irpf["spain"]),
                 "provinces": {p: irpf_figures(irpf["provinces"].get(p)) for p in provinces}},
        "budgets": {"year": conprel["year"], "updated": conprel["updated"], "source": "conprel_liquidaciones",
                    "sides": spain_cien.sides_doc(),
                    "spain": budget_figures(geoids, budgets, pops_b),
                    "provinces": {p: budget_figures(by_province.get(p, []), budgets, pops_b) for p in provinces}},
        "debt": {"date": debt["date"], "updated": debt["updated"], "source": "deuda_viva_ayuntamientos",
                 "spain": {**debt_figures(geoids, debt["municipalities"], pops_d),
                           "unassigned": round(debt["reconciliation"])},
                 "provinces": {p: debt_figures(by_province.get(p, []), debt["municipalities"], pops_d)
                               for p in provinces}},
    }


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The places_from files (these and every other builder's) against the lenses that name from them (one line per
    name, a label per hex, indices in range), and lenses.json within LENSES_GZIP_BUDGET. Nothing to check on a map
    without such lenses."""
    web_dir = Path(web_dir)
    path = web_dir / "lenses.json"
    if not path.exists():
        return []
    lenses = [l for l in json.loads(path.read_text())["lenses"] if l.get("places_from")]
    if not lenses:
        return []
    out = []
    n = len(json.loads((web_dir / "world.json").read_text())["owner"])
    for name in sorted({l["places_from"] for l in lenses}):
        users = sorted(l["id"] for l in lenses if l["places_from"] == name)
        f = web_dir / f"{name}.json"
        if not f.exists():
            out.append(("FAIL", f"{name}.json: missing, and {users} name from it"))
            continue
        doc = json.loads(f.read_text())
        names, labels = doc.get("names"), doc.get("labels")
        if not (isinstance(names, list) and isinstance(labels, list) and len(labels) == n):
            out.append(("FAIL", f"{name}.json: needs names and one label per hex ({n})"))
        elif bad := [k for k, cell in enumerate(labels) if cell is not None and not (
                cell and all(isinstance(i, int) and 0 <= i < len(names) for i in cell))]:
            out.append(("FAIL", f"{name}.json: {len(bad)} hexes with labels that are not indices into names"))
        elif name not in PARTIAL_PLACES and (empty := [l["id"] for l in lenses if l["places_from"] == name and any(
                v is not None and labels[k] is None for k, v in enumerate(l["values"]))]):
            out.append(("FAIL", f"{name}.json: hexes with a value of {empty} and no line"))
        elif name in PARTIAL_PLACES and (stray := [l["id"] for l in lenses if l["places_from"] == name and any(
                v is None and labels[k] is not None for k, v in enumerate(l["values"]))]):
            out.append(("FAIL", f"{name}.json: hexes with a line and no value of {stray}"))
        else:
            out.append(("PASS", f"{name}.json: {len(names)} lines for {users}"))
    for file, budget in LENSES_GZIP_BUDGET.items():
        if (web_dir / file).exists():
            size = len(gzip.compress((web_dir / file).read_bytes(), 9))
            out.append(("PASS" if size <= budget else "FAIL",
                        f"{file}: {size / 1e3:.0f} kB gzipped, budget {budget / 1e3:.0f} kB"))
    return out
