"""«Cada 100 € del ayuntamiento»: of every 100 euros the town halls spend, how many go to each slice, and of every 100
they take in, where they come from (DECISIONS A160, E433-E435). A helper of spain_hacienda.py, without build().

The slices group CONPREL's detail (sources/es/conprel.py) by the codes of Orden EHA/3565/2008 (BOE-A-2008-19916,
amended by Orden HAP/419/2014): spending by programme group, income by article, and the property tax by the concepts of
article 11. A code belongs to the slice of the longest code in SLICES that starts it, so 338 (fiestas populares) goes to
its own slice and the rest of policy 33 to culture. The base is chapters 1 to 9 on both sides, as the liquidation
publishes them: loans taken are income and their repayment is spending.

A hex's share pools the money of its municipalities: each town hall's euros are split over its hexes by the share of
its territory in each (f = its weight in the hex ÷ its whole weight, from spain.py's weights, which spread each Padrón
evenly over the municipality's land, lenses.spread_population), and the hex's value is Σ f·slice ÷ Σ f·total over the
municipalities that have a liquidation, in euros of every 100. Null where none has one.

Two lazy files, loaded by web/js/ext/cien when the lens first opens (docs/DATA_CONTRACTS.md):

* `hacienda_cien.json`: the slices, Spain's figures, each land hex's municipalities and each slice's value per land
  hex (tenths of a euro), a row per land hex in world.json's order (DECISIONS A467), and its colour domain, and the
  lens's texts.
* `hacienda_cien_municipios.json`: one row per town hall with a liquidation: its slices (hundredths of a euro of every
  100, so the panel's fold can give two decimals), its totals in euros and its residents (Padrón).

The Economy advisor gets Spain's and each province's figures through hacienda.json (`figures`).
"""

from __future__ import annotations

import gzip
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..core.hexgrid import land_cells
from ..core.lang import Text, tr
from ..core.stats import percentile
from ..sources.es.conprel import PROPERTY
from .spain_transit import date_text

SOURCE = "conprel_liquidaciones"
FILE = "hacienda_cien"
MUNICIPIOS = "hacienda_cien_municipios"
FILES = [FILE, MUNICIPIOS]
SIDES = ("gasto", "ingreso")
DOMAIN_Q = 98  # each slice's colour domain runs from 0 to this percentile of its hexes, rounded up to a whole euro
# Both files gzipped (check): measured 2026-12-03 at 230 and 322 kB, plus 10 %. Only a visit that opens the lens or
# the advisor's button to it downloads them, never the first load.
CIEN_GZIP_BUDGET = {f"{FILE}.json": 254_000, f"{MUNICIPIOS}.json": 355_000}


# In the Basque Country and Navarre the share of taxes reaches the town halls through the Concierto and the Convenio
# Económico: from the diputación foral (income article 46) or the Gobierno de Navarra (article 45), not from the State
# (E433). One sentence on the slice; the description gives the articles and the cession model.
FORAL_STATE = tr("en el País Vasco y Navarra sale casi a cero, porque allí la participación en los tributos llega de la "
                 "diputación foral o del Gobierno de Navarra",
                 "in the Basque Country and Navarre it is close to zero, because there the share of taxes comes from "
                 "the diputación foral or the Gobierno de Navarra")


@dataclass(frozen=True)
class Slice:
    id: str
    name: Text
    codes: tuple[str, ...]  # programme groups, policies or areas (spending); concepts, articles or chapters (income)
    note: Text | None = None


SLICES: dict[str, tuple[Slice, ...]] = {
    "gasto": (
        Slice("seguridad", tr("Policía, tráfico y bomberos", "Police, traffic and fire service"), ("13",)),
        Slice("basura", tr("Basura y limpieza de calles", "Rubbish and street cleaning"), ("162", "163")),
        Slice("agua_luz", tr("Agua, alcantarillado, alumbrado y cementerios",
                             "Water, sewers, street lighting and cemeteries"), ("160", "161", "164", "165")),
        Slice("urbanismo", tr("Calles, urbanismo y vivienda", "Streets, planning and housing"), ("15",)),
        Slice("parques", tr("Parques y medio ambiente", "Parks and environment"), ("17",)),
        Slice("social", tr("Servicios sociales y empleo", "Social services and jobs"), ("2",),
              tr("con pensiones y otras prestaciones a sus empleados (21, 22)",
                 "with pensions and other benefits to its staff (21, 22)")),
        Slice("cultura", tr("Cultura", "Culture"), ("33",),
              tr("sin el 338, las fiestas populares, que van aparte", "without 338, popular festivities, shown apart")),
        Slice("fiestas", tr("Fiestas populares", "Popular festivities"), ("338",),
              tr("un ayuntamiento que anota sus fiestas en otro programa, como el 334, promoción cultural, sale aquí a "
                 "cero", "a town hall that books its festivities under another programme, such as 334, cultural "
                 "promotion, shows zero here")),
        Slice("deporte", tr("Deporte", "Sport"), ("34",)),
        Slice("educacion", tr("Educación y sanidad", "Education and health"), ("31", "32")),
        Slice("economia", tr("Actividad económica, transporte y carreteras", "Business, transport and roads"), ("4",)),
        Slice("gobierno", tr("Gobierno y administración", "Government and administration"), ("9",),
              tr("incluye las transferencias a mancomunidades, consorcios y otras administraciones (94)",
                 "includes transfers to mancomunidades, consortia and other administrations (94)")),
        Slice("deuda", tr("Intereses y devolución de deuda", "Debt interest and repayment"), ("0",)),
    ),
    "ingreso": (
        Slice("ibi", tr("IBI", "Property tax (IBI)"), ("112", "113", "114")),
        Slice("estado", tr("Del Estado", "From the State"), ("10", "21", "22", "42", "72"), FORAL_STATE),
        Slice("impuestos", tr("Otros impuestos: vehículos, plusvalía, IAE, ICIO…",
                              "Other taxes: vehicles, land value gains, business tax, building tax…"), ("1", "2")),
        Slice("tasas", tr("Tasas, precios públicos y otros ingresos", "Fees, charges and other income"), ("3",)),
        Slice("comunidad", tr("De la comunidad autónoma", "From the regional government"), ("45", "75"),
              tr("en Navarra incluye la participación en los tributos que reparte el Gobierno de Navarra (Convenio "
                 "Económico), que en el resto de España llega del Estado",
                 "in Navarre it includes the share of taxes the Gobierno de Navarra hands out (Convenio Económico), "
                 "which elsewhere in Spain comes from the State")),
        Slice("local", tr("De la diputación, cabildo o consell y otros entes locales",
                          "From the provincial council and other local bodies"), ("46", "76"),
              tr("en el País Vasco incluye la participación en los tributos que reparte la diputación foral (Concierto "
                 "Económico), que en el resto de España llega del Estado",
                 "in the Basque Country it includes the share of taxes the diputación foral hands out (Concierto "
                 "Económico), which elsewhere in Spain comes from the State")),
        Slice("prestamos", tr("Préstamos", "Loans"), ("9",)),
        Slice("otros", tr("Otros: patrimonio, venta de terrenos…", "Other: property income, land sales…"),
              ("4", "5", "6", "7", "8"),
              tr("con lo que llega directamente del exterior (49, 79); los fondos europeos que pasan por el Estado, como "
                 "los del Mecanismo de Recuperación (42, 72), cuentan en «Del Estado»",
                 "with what comes straight from abroad (49, 79); EU funds paid through the State, such as those of the "
                 "Recovery and Resilience Facility (42, 72), count as “From the State”")),
    ),
}
SIDE_NAMES = {
    "gasto": {"name": tr("En qué gasta", "What it spends on"),
              "base": tr("obligaciones reconocidas netas de los capítulos 1 a 9, por grupo de programas",
                         "net recognised obligations of chapters 1 to 9, by programme group")},
    "ingreso": {"name": tr("De dónde saca", "Where it comes from"),
                "base": tr("derechos reconocidos netos de los capítulos 1 a 9, por artículo",
                           "net recognised rights of chapters 1 to 9, by article")},
}


def ids(side: str) -> list[str]:
    return [s.id for s in SLICES[side]]


def slice_of(side: str, code: str) -> str:
    """The slice of a programme group (spending) or an article or concept (income): that of the longest code in SLICES
    that starts it. Raises for a code no slice takes."""
    best = max(((len(c), s.id) for s in SLICES[side] for c in s.codes if code.startswith(c)), default=None)
    if best is None:
        raise RuntimeError(f"CONPREL: {side} code {code} is in no slice")
    return best[1]


def leaves(budget: dict, side: str) -> list[tuple[str, float]]:
    """The finest codes of one side of a budget, which add up to its chapters 1-9: the programme groups, or the income
    articles with article 11 replaced by its concepts."""
    if side == "gasto":
        return list(budget["programmes"].items())
    return [(k, v) for k, v in budget["income"].items() if k != PROPERTY]


def slices_of(budget: dict) -> dict[str, dict[str, float]]:
    """A budget's euros by slice, every slice present: {side: {id: €}}."""
    out = {side: dict.fromkeys(ids(side), 0.0) for side in SIDES}
    for side in SIDES:
        for code, euros in leaves(budget, side):
            out[side][slice_of(side, code)] += euros
    return out


def share(part: float, total: float, digits: int) -> float | None:
    """Euros of every 100, rounded; None when the total is not positive."""
    return round(100 * part / total, digits) if total > 0 else None


def figures(codes, budgets: dict) -> dict[str, dict[str, float]]:
    """Euros of every 100 by slice, two decimals, over the town halls of `codes` with a liquidation (their euros added,
    never a mean of shares); empty sides where none has one."""
    sums = {side: dict.fromkeys(ids(side), 0.0) for side in SIDES}
    for c in codes:
        if c in budgets:
            for side, by in slices_of(budgets[c]).items():
                for k, v in by.items():
                    sums[side][k] += v
    out = {}
    for side, by in sums.items():
        total = sum(by.values())
        out[side] = {k: share(v, total, 2) for k, v in by.items()} if total > 0 else {}
    return out


def hex_values(budgets: dict, geoids: list[str], weights: list, owner: list[int]) -> dict:
    """{parts, hex}, a row per land hex (land_cells, A467): its municipalities, [county index, residents] (most first,
    those without a liquidation too; none for a land hex without one), and per side and slice the hex's euros of every
    100 in tenths (None without any liquidation): Σ f·slice ÷ Σ f·total, f the share of each municipality's territory
    in the hex (its Padrón spread evenly over its land, so `residents` is that spread, not a count of who lives
    there). Raises ValueError when a hex off the land holds a municipality."""
    whole = [0.0] * len(geoids)
    for parts in weights:
        for k, p in parts:
            whole[k] += p
    by_county = {k: slices_of(budgets[g]) for k, g in enumerate(geoids) if g in budgets}
    if off := [i for i, parts in enumerate(weights) if parts and owner[i] < 0]:
        raise ValueError(f"{FILE}: municipalities in {len(off)} hexes off the land ({off[:6]})")
    cells = land_cells(owner)
    hexes = {side: {k: [] for k in ids(side)} for side in SIDES}
    for i in cells:
        mine = [(k, p / whole[k]) for k, p in weights[i] if k in by_county and whole[k] > 0]
        for side in SIDES:
            total = sum(f * sum(by_county[k][side].values()) for k, f in mine)
            for s in ids(side):
                v = share(sum(f * by_county[k][side][s] for k, f in mine), total, 1) if mine else None
                hexes[side][s].append(None if v is None else round(v * 10))
    parts = [sorted(([k, round(p)] for k, p in weights[i]), key=lambda kp: (-kp[1], kp[0])) for i in cells]
    return {"parts": parts, "hex": hexes}


def domains(hexes: dict) -> dict:
    """Each slice's colour domain: 0 to the DOMAIN_Q percentile of its hexes, rounded up to a whole euro (at least 1)."""
    return {side: {s: [0, max(1, math.ceil(percentile([v / 10 for v in vals if v is not None], DOMAIN_Q)))]
                   for s, vals in by.items()} for side, by in hexes.items()}


def sides_doc() -> dict:
    """The two sides and their slices, as the files and hacienda.json give them."""
    def one(s: Slice) -> dict:
        return {"id": s.id, "name": s.name, "codes": list(s.codes), **({"note": s.note} if s.note else {})}
    return {side: {**SIDE_NAMES[side], "slices": [one(s) for s in SLICES[side]]} for side in SIDES}


def cien_doc(conprel: dict, geoids: list[str], weights: list, owner: list[int], coverage: Text, null_label: Text) -> dict:
    """hacienda_cien.json. `coverage` names the provinces with fewest liquidations (spain_hacienda.coverage_text)."""
    on_map = set(geoids)
    budgets = {c: b for c, b in conprel["municipalities"].items() if c in on_map}
    computed = hex_values(budgets, geoids, weights, owner)
    year, updated = conprel["year"], date.fromisoformat(conprel["updated"])
    description = tr(
        "De cada 100 euros que gastan los ayuntamientos, cuántos van a cada partida, y de cada 100 que ingresan, de "
        "dónde salen. Es la liquidación de {year} del presupuesto consolidado de cada ayuntamiento con sus organismos "
        "autónomos (CONPREL, Ministerio de Hacienda, base de datos del {updated}): el gasto son las obligaciones "
        "reconocidas netas por grupo de programas y el ingreso, los derechos reconocidos netos por artículo, de los "
        "capítulos 1 a 9. Los capítulos 8 y 9 son activos y pasivos financieros, así que el gasto incluye lo que se "
        "devuelve de los préstamos y el ingreso, los préstamos nuevos: un ayuntamiento que refinancia su deuda en el "
        "año muestra a la vez un préstamo en sus ingresos y una devolución en su gasto. Cada ayuntamiento decide bajo "
        "qué programa anota cada gasto (Orden EHA/3565/2008): unas fiestas pueden ir en el 338, fiestas populares, o "
        "en el 334, promoción cultural. «Del Estado» suma la participación en los tributos del Estado (artículos 42 "
        "y 72 de ingresos) y, en las capitales de provincia o de comunidad y los municipios de más de 75.000 "
        "habitantes, la parte del IRPF, el IVA y los impuestos especiales que el Estado les cede (artículos 10, 21 y "
        "22). En el País Vasco y Navarra la participación en los tributos llega a los ayuntamientos de la diputación "
        "foral (artículo 46 de ingresos) o del Gobierno de Navarra (artículo 45 de ingresos), por el Concierto y el "
        "Convenio Económico, y no del Estado. Cada ayuntamiento reparte su dinero entre sus hexágonos según la "
        "parte de su término que cae en cada uno, y cada hexágono suma lo que le toca de cada ayuntamiento, así que "
        "da la parte del gasto o del ingreso de sus ayuntamientos, no una media de porcentajes. Hacienda tiene la liquidación de {n} de los {total} ayuntamientos y ciudades "
        "autónomas, y no se estima nada en lugar de las que faltan: un hexágono queda en blanco solo si ninguno de "
        "los suyos la tiene. {coverage} Son cifras de cada ayuntamiento, no los totales de España que el ministerio "
        "eleva a toda la población. Las devoluciones y los ajustes de consolidación pueden dejar una partida en "
        "negativo, y se dejan como se publican.",
        "Of every 100 euros the town halls spend, how many go to each slice, and of every 100 they take in, where they "
        "come from. It is the {year} liquidation of each town hall's consolidated budget with its organismos autónomos "
        "(CONPREL, Ministerio de Hacienda, database of {updated}): spending is the net recognised obligations by "
        "programme group and income the net recognised rights by article, of chapters 1 to 9. Chapters 8 and 9 are "
        "financial assets and liabilities, so spending includes repaying loans and income the new loans: a town hall "
        "that refinances its debt in the year shows both a loan in its income and a repayment in its spending. Each "
        "town hall decides which programme it books each expense under (Orden EHA/3565/2008): a festival may go under "
        "338, popular festivities, or under 334, cultural promotion. “From the State” adds up the share of State taxes "
        "(income articles 42 and 72) and, in provincial and regional capitals and municipalities over 75,000 "
        "inhabitants, the part of income tax, VAT and excise duties the State cedes to them (articles 10, 21 and 22). "
        "In the Basque Country and Navarre the share of taxes reaches the town halls from the diputación foral (income "
        "article 46) or the Gobierno de Navarra (income article 45), under the Concierto and the Convenio Económico, "
        "not from the State. Each town hall's money is split over its hexes "
        "by the share of its territory in each, and each hex adds up what it gets from each town hall, so it gives "
        "the share of its town halls' spending or income, not a mean of percentages. Hacienda has the liquidation of {n} of the {total} ayuntamientos and "
        "autonomous cities, and nothing is estimated in place of the missing ones: a hex is left blank only if none of "
        "its own has one. {coverage} These are each town hall's own figures, not the ministry's national totals raised "
        "to the whole population. Refunds and consolidation adjustments can leave a slice negative, and are kept as "
        "published.").format(year=str(year), updated=date_text(updated), n=len(budgets), total=len(geoids),
                             coverage=coverage)
    # The legend's note, one per side: what swells that side in a year of refinancing, and on spending the programme
    # caveat, which says nothing about income.
    note = {"gasto": tr("Capítulos 1 a 9: un año de refinanciación hincha «Intereses y devolución de deuda». Cada "
                        "ayuntamiento elige el programa de cada gasto.",
                        "Chapters 1 to 9: a year of refinancing swells “Debt interest and repayment”. Each town hall "
                        "picks the programme of each expense."),
            "ingreso": tr("Capítulos 1 a 9: un año de refinanciación hincha «Préstamos».",
                          "Chapters 1 to 9: a year of refinancing swells “Loans”.")}
    return {
        "year": year, "updated": conprel["updated"], "source": SOURCE, "sides": sides_doc(),
        "spain": figures(geoids, budgets), **computed, "domain": domains(computed["hex"]),
        "reporting": {"municipalities": len(budgets), "of": len(geoids)},
        "description": description, "note": note, "null_label": null_label,
    }


def municipios_doc(conprel: dict, geoids: list[str], pops: dict[str, int]) -> dict:
    """hacienda_cien_municipios.json: per town hall with a liquidation, its county index (world.json counties), its
    slices in hundredths of a euro of every 100 (None where its side adds up to nothing or less), its spending and
    income in euros and its residents (Padrón of the budget's year, None without one)."""
    budgets = conprel["municipalities"]
    columns = ["county", *(f"{side}.{s}" for side in SIDES for s in ids(side)), "spending", "income", "residents"]
    rows = []
    for k, g in enumerate(geoids):
        if g not in budgets:
            continue
        by = slices_of(budgets[g])
        totals = {side: sum(by[side].values()) for side in SIDES}
        cents = [None if (v := share(by[side][s], totals[side], 2)) is None else round(v * 100)
                 for side in SIDES for s in ids(side)]
        rows.append([k, *cents, round(totals["gasto"]), round(totals["ingreso"]), pops.get(g)])
    return {"columns": columns, "rows": rows}


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The two files against world.json: one value per land hex for every slice of SLICES, parts and rows naming
    counties of the map, the municipal columns, and each file within CIEN_GZIP_BUDGET. Nothing on a map without
    them."""
    web_dir = Path(web_dir)
    path, munis = web_dir / f"{FILE}.json", web_dir / f"{MUNICIPIOS}.json"
    if not path.exists() and not munis.exists():
        return []
    if not (path.exists() and munis.exists()):
        return [("FAIL", f"{FILE}.json and {MUNICIPIOS}.json go together; one is missing")]
    world = json.loads((web_dir / "world.json").read_text())
    doc, rows = json.loads(path.read_text()), json.loads(munis.read_text())
    n_counties = len(world["counties"])
    bad = []
    cells = land_cells(world["owner"])  # the file's rows (A467)
    if len(doc["parts"]) != len(cells) or any(not 0 <= k < n_counties for parts in doc["parts"] for k, _ in parts):
        bad.append("parts not one list per land hex of county indices")
    for side in SIDES:
        if [s["id"] for s in doc["sides"][side]["slices"]] != ids(side) or sorted(doc["hex"][side]) != sorted(ids(side)):
            bad.append(f"{side}: slices are not SLICES")
        elif any(len(v) != len(cells) for v in doc["hex"][side].values()):
            bad.append(f"{side}: a slice without one value per land hex")
        elif sorted(doc["domain"][side]) != sorted(ids(side)) or sorted(doc["spain"][side]) != sorted(ids(side)):
            bad.append(f"{side}: domain or Spain's figures not one per slice")
    want = ["county", *(f"{side}.{s}" for side in SIDES for s in ids(side)), "spending", "income", "residents"]
    if rows["columns"] != want:
        bad.append(f"{MUNICIPIOS}.json: columns are not {want}")
    elif any(len(r) != len(want) or not 0 <= r[0] < n_counties for r in rows["rows"]):
        bad.append(f"{MUNICIPIOS}.json: rows not of the columns' length, or naming no county")
    if len(rows["rows"]) != doc["reporting"]["municipalities"]:
        bad.append(f"{MUNICIPIOS}.json: {len(rows['rows'])} rows for {doc['reporting']['municipalities']} reporting")
    out = [("FAIL", f"{FILE}: {b}") for b in bad] or [
        ("PASS", f"{FILE}: {len(cells)} land hexes, {doc['reporting']['municipalities']} of {doc['reporting']['of']} "
                 f"town halls")]
    for file, budget in CIEN_GZIP_BUDGET.items():
        size = len(gzip.compress((web_dir / file).read_bytes(), 9))
        out.append(("PASS" if size <= budget else "FAIL",
                    f"{file}: {size / 1e3:.0f} kB gzipped, budget {budget / 1e3:.0f} kB"))
    return out
