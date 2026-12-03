"""How long each town hall takes to pay its suppliers: the lens «Pago a proveedores» (`payment_period`, group «Hacienda
pública», after the town hall debt) and the figures of the Economy advisor's «Pago a proveedores» table (pmp.json).

Each town hall's average payment period (PMP, RD 635/2014 art. 5) as it reports it to the ministry
(sources/es/pmp_eell.py): the month for the 106 cities of the «modelo de cesión», the quarter for every other one; both
end on the same day. A hex shows the population-weighted mean of its municipalities that reported a figure with some
operation; a town hall that paid nothing and owed nothing gets a PMP of 0 from the ministry, which here is no figure
(its tooltip line says why). Nothing is estimated for those that did not report. The legend marks the 30-day legal
limit (`reference`, DECISIONS A101), and the colours turn from green to orange there (DOMAIN, RAMP). There is no Spain
figure (`national`): the two periods differ and the ministry publishes none for town halls alone; its own aggregates,
which add every local entity, go in the description.

One tooltip line per municipality, in a file of its own loaded when the lens opens (`places_from`, as the other
municipal lenses of the group: spain_hacienda). pmp.json counts, for Spain and each province, how many town halls
there are, how many reported, how many of those had no operations and how many went over 30 and over 60 days: counts
of town halls, whatever period each one reports, never an average across them. spain.py calls `build()`, writes the
lens and FILES, and puts SOURCES in its REQUIRES.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim
from ..sources.es.ine_daily import province_of
from ..sources.es.pmp_eell import no_operations
from ..sources.es.provinces import PROVINCES
from . import lens_files
from .lenses import _spread, places_file
from .spain_crime import hex_units
from .spain_daily import SPREAD, by_municipality, share_text
from .spain_hacienda import COMMON, _units, check_on_map, coverage, coverage_text, pops_of
from .texts_es import EN_MONTHS, MONTHS, date_text, month_year

SOURCES = ["pmp_entidades_locales"]
LENS = "payment_period"
FILE = "pmp"  # web/data/pmp.json, the advisor's counts
PLACES = "hacienda_pmp"  # the tooltip lines (places_from)
FILES = [FILE, PLACES]
LIMIT = 30  # days to pay from the approval of the invoice (Ley 9/2017 art. 198.4)
WITHHOLD = 60  # over the limit by more than 30 days: LO 2/2012 art. 18.5's threshold for the alert and, after the
# measures, the withholding (the cesión cities only)
UNREPORTED_NAMED = 5  # the description names this many of the most populous town halls that did not report
# A log scale fixed so the legal limit falls on a stop: 30 ÷ 1.2 = 25 = (150 ÷ 30)², so 30 days sits at 2/3 of the
# ramp, its 5th stop of 7 (the pale one). Greens below, orange and red above; the 6th stop is 67 days, near WITHHOLD.
# Three hexes in four are under 30 days: on a linear scale they took the two darkest colours and the limit hid at the
# left end.
DOMAIN = [1.2, 150]
RAMP = ["#0d3b2e", "#1b6146", "#3d8a5c", "#86b77a", "#efe3a6", "#e0873a", "#b33a2a"]
QUARTERS = {q: tr(f"{q}.º trimestre", f"{q}{suffix} quarter")
            for q, suffix in zip((1, 2, 3, 4), ("st", "nd", "rd", "th"))}
FIGURE = re.compile(r": \d[\d.]*,\d días( en \w+)?$")  # a tooltip line with a figure (line()), in Spanish
COUNTS = ("municipalities", "reporting", "no_operations", "over_limit", "over_60", "residents", "residents_reporting")


def value(m: dict | None) -> float | None:
    """The PMP of a town hall that reported with some operation; None otherwise."""
    return None if m is None or no_operations(m) else m["pmp"]


def quarter_text(pmp: dict) -> Text:
    """«3.º trimestre de 2026» / «3rd quarter of 2026»: the Almanac's vintage form (texts_es._ES_QUARTER)."""
    return QUARTERS[pmp["quarter"]] + tr(" de {y}", " of {y}").format(y=str(pmp["year"]))


def line(name: str, m: dict | None, month: int) -> Text:
    """«Abla: 209,9 días»; a cesión city adds its month («… en septiembre»); one that did not report or had no
    operation says so."""
    if m is None:
        return tr("{name}: no remitió su periodo medio de pago", "{name}: sent no average payment period").format(
            name=name)
    if no_operations(m):
        return tr("{name}: sin pagos ni facturas pendientes", "{name}: no payments or pending invoices").format(
            name=name)
    out = tr("{name}: {d} días", "{name}: {d} days").format(name=name, d=Num(m["pmp"], 1))
    if m["model"] == "cesion":
        out += tr(" en {m}", " in {m}").format(m=tr(MONTHS[month - 1], EN_MONTHS[month - 1]))
    return out


def figures(codes: list[str], munis: dict, pops: dict[str, int]) -> dict:
    """Counts of the town halls `codes`: on the map, that reported, that reported no operation, and with operations
    over LIMIT and over WITHHOLD days (both strictly), with the residents of all and of those that reported."""
    reporting = [c for c in codes if c in munis]
    paid = [munis[c]["pmp"] for c in reporting if value(munis[c]) is not None]
    return {"municipalities": len(codes), "reporting": len(reporting), "no_operations": len(reporting) - len(paid),
            "over_limit": sum(1 for d in paid if d > LIMIT), "over_60": sum(1 for d in paid if d > WITHHOLD),
            "residents": sum(pops.get(c, 0) for c in codes),
            "residents_reporting": sum(pops.get(c, 0) for c in reporting)}


def pmp_doc(pmp: dict, geoids: list[str], pops: dict[str, int]) -> dict:
    """web/data/pmp.json: Spain's and each province's counts, for the Economy advisor."""
    munis = pmp["municipalities"]
    by_province: dict[str, list[str]] = {}
    for g in geoids:
        by_province.setdefault(province_of(g), []).append(g)
    return {"source": SOURCES[0], "year": pmp["year"], "quarter": pmp["quarter"], "month": pmp["month"],
            "updated": pmp["updated"], "limit": LIMIT, "aggregates": pmp["aggregates"],
            "spain": figures(geoids, munis, pops),
            "provinces": {p: figures(by_province.get(p, []), munis, pops) for p in sorted(PROVINCES)}}


def description(pmp: dict, names: dict[str, str], pops: dict[str, int], year: int, geoids: list[str],
                doc: dict) -> Text:
    """The lens's description; `pops` is the Padrón of 1 January `year`."""
    munis, spain = pmp["municipalities"], doc["spain"]
    month, quarter = month_year(pmp["year"], pmp["month"]), quarter_text(pmp)
    unreported = sorted((g for g in geoids if g not in munis), key=lambda g: -pops.get(g, 0))[:UNREPORTED_NAMED]
    paying = spain["reporting"] - spain["no_operations"]
    agg = pmp["aggregates"]
    cesion = sum(1 for m in munis.values() if m["model"] == "cesion")
    cesion_text = (tr("La ciudad del modelo de cesión da el de {month}", "The one city of the «modelo de cesión» "
                      "gives that of {month}") if cesion == 1 else
                   tr("Las {n} ciudades del modelo de cesión dan el de {month}", "The {n} cities of the «modelo de "
                      "cesión» give that of {month}")).format(n=str(cesion), month=month)
    noops = spain["no_operations"]
    noops_text = (tr("", "") if noops == 0 else
                  tr(" Otro no pagó nada ni tenía facturas pendientes en el periodo: el ministerio le pone un 0, que "
                     "aquí no cuenta como cifra.", " Another one paid nothing and owed no invoice in the period: the "
                     "ministry gives it a 0, which here is no figure.") if noops == 1 else
                  tr(" Otros {n} no pagaron nada ni tenían facturas pendientes en el periodo: el ministerio les pone "
                     "un 0, que aquí no cuenta como cifra.", " Another {n} paid nothing and owed no invoice in the "
                     "period: the ministry gives them a 0, which here is no figure.").format(n=str(noops)))
    return tr(
        "Periodo medio de pago a proveedores de cada ayuntamiento, en días, tal como lo comunica al Ministerio de "
        "Hacienda (fichero del {updated}). {cesion}; los demás ayuntamientos, el del {quarter}. Los dos periodos "
        "acaban el mismo día, así que las facturas pendientes se cuentan en la misma fecha. "
        "El periodo medio de pago sale de la fórmula del Real Decreto 635/2014, artículo 5: (ratio de operaciones "
        "pagadas × importe pagado + ratio de operaciones pendientes × importe pendiente) ÷ (importe pagado + importe "
        "pendiente). Los días cuentan, por lo general, desde que el ayuntamiento aprueba la factura o la "
        "certificación (o desde que entra en el registro cuando no hace falta aprobarla), no desde que se presta el "
        "servicio. Es así desde el Real Decreto 1040/2017, con los datos de abril de 2018 en adelante, y por eso no "
        "puede ser negativo: el método de 2014 contaba desde el día 30 y daba cifras negativas. Un 0 es pagar el "
        "mismo día en que empieza la cuenta ({zeros} ayuntamientos). "
        "Comunicaron su periodo medio de pago {n} de los {total} ayuntamientos y ciudades autónomas ({share} de los "
        "residentes, Padrón de 1 de enero de {year}); no se estima nada en lugar de los que faltan, y un hexágono "
        "sin ninguno queda en blanco. {low} Entre los mayores que no lo comunicaron: {big}.{noops} "
        "El plazo legal es de 30 días (Ley 9/2017, artículo 198.4). En las ciudades del modelo de cesión, si el "
        "periodo medio de pago lo pasa en más de 30 días (más de 60 en total) dos meses seguidos, la intervención "
        "debe avisar a quien tiene la tutela financiera, que puede imponer medidas de gasto, ingreso o cobro; si aun "
        "así sigue más de 30 días por encima, el Estado puede retener la participación del ayuntamiento en sus "
        "tributos para pagar a los proveedores (Ley Orgánica 2/2012, artículo 18.5). Pasan de 30 días {over} de "
        "los {paying} ayuntamientos con pagos, y de 60, {over60}. "
        "Las cifras son las que comunica cada ayuntamiento. Las del ministerio suman además diputaciones, "
        "mancomunidades y otras entidades locales: modelo de cesión, {month}, {a1} días; modelo de variables, "
        "{quarter}, {a2} días; todas las entidades locales, {quarter}, {a3} días. "
        "Los colores van en escala logarítmica de 1,2 a 150 días, con los 30 días del plazo legal en el tono claro: "
        "verdes por debajo, naranjas y rojos por encima; las cifras de fuera toman el color del extremo. {spread}",
        "Each town hall's average payment period to suppliers, in days, as it reports it to the ministry "
        "(Ministerio de Hacienda, file of {updated}). {cesion}; every other town hall, that of the {quarter}. Both "
        "periods end on the same day, so pending invoices are counted on the same date. "
        "The average payment period is the formula of Real Decreto 635/2014, article 5: (ratio of operations paid "
        "× amount paid + ratio of operations pending × amount pending) ÷ (amount paid + amount pending). Days count, "
        "as a rule, from the town hall's approval of the invoice or certificate (or from its entry in the register "
        "when it needs no approval), not from the delivery of the service. It has been so since Real Decreto "
        "1040/2017, with the data from April 2018 on, which is why it cannot be negative: the 2014 method counted "
        "from day 30 and gave negative figures. A 0 is paying on the day the count starts ({zeros} town halls). "
        "{n} of the {total} town halls and autonomous cities reported their average payment period ({share} of "
        "residents, Padrón of 1 January {year}); nothing is estimated in place of the missing ones, and a hex with "
        "none is left blank. {low} Among the largest that did not report: {big}.{noops} "
        "The legal limit is 30 days (Ley 9/2017, article 198.4). In the cities of the «modelo de cesión», if the "
        "average payment period exceeds it by more than 30 days (over 60 in all) for two months in a row, the "
        "comptroller must alert the authority in charge of the town's finances, which may impose measures on "
        "spending, revenue or collection; if it still stays more than 30 days over, the State may withhold the town "
        "hall's share of state taxes to pay its suppliers (Ley Orgánica 2/2012, article 18.5). {over} of the "
        "{paying} town halls with payments are over 30 days, and {over60} over 60. "
        "The figures are what each town hall reports. The ministry's also add provincial councils, mancomunidades "
        "and other local entities: cesión model, {month}, {a1} days; variables model, {quarter}, {a2} days; every "
        "local entity, {quarter}, {a3} days. "
        "The colours follow a log scale from 1.2 to 150 days, with the 30-day legal limit at the pale shade: greens "
        "below, orange and red above; figures beyond take the end colour. {spread}").format(
        updated=date_text(date.fromisoformat(pmp["updated"])),
        cesion=cesion_text, month=month, quarter=quarter,
        zeros=sum(1 for m in munis.values() if value(m) == 0), n=spain["reporting"], total=spain["municipalities"],
        share=share_text(spain["residents_reporting"] / spain["residents"]), year=str(year),
        low=coverage_text(coverage(munis, geoids)), big=and_list([names[g] for g in unreported]),
        noops=noops_text, over=spain["over_limit"], over60=spain["over_60"], paying=paying,
        a1=Num(agg["cesion_month"], 2), a2=Num(agg["variables_quarter"], 2), a3=Num(agg["eell_quarter"], 2),
        spread=SPREAD)


def lens(pmp: dict, names: dict[str, str], pops: dict[str, int], year: int, geoids: list[str], weights: list,
         doc: dict) -> tuple[dict, dict]:
    """The lens and its places_from file."""
    munis = pmp["municipalities"]
    hexes = hex_units(_units({g: None for g in geoids}), geoids, weights)
    lines = [line(names[k], munis.get(k), pmp["month"]) for k in hexes["keys"]]
    out = {
        **COMMON, "scale": "log", "domain": DOMAIN, "higher_is": "bad", "id": LENS,
        "name": tr("Pago a proveedores", "Paying suppliers"),
        "icon": "l-town-pay", "emoji": "⏳", "format": "float", "decimals": 1,
        "unit": tr("días de periodo medio de pago", "days of average payment period"),  # «48,3 días de …»
        "ramp": RAMP, "source": SOURCES[0], "places_from": PLACES,
        "null_label": tr("Ningún ayuntamiento del hexágono comunicó un periodo medio de pago con operaciones en el "
                         "{q}", "No town hall of this hex reported an average payment period with operations in "
                         "the {q}").format(q=quarter_text(pmp)),
        "note": tr("Plazo legal: 30 días (Ley 9/2017, art. 198.4). Cuenta, por lo general, desde que se aprueba la "
                   "factura o la certificación (o desde que entra en el registro cuando no hace falta aprobarla), no "
                   "desde que se presta el servicio.",
                   "Legal limit: 30 days (Ley 9/2017, art. 198.4). It counts, as a rule, from the approval of the "
                   "invoice or certificate (or from its entry in the register when it needs no approval), not from "
                   "the delivery of the service."),
        "reference": {"value": LIMIT, "label": tr("plazo legal", "legal limit")},
        "description": description(pmp, names, pops, year, geoids, doc),
        "values": _spread(weights, by_municipality(geoids, lambda g: value(munis.get(g))), 1),
    }
    return out, places_file(lines, hexes["labels"])


def build(padron: dict, geoids: list[str], weights: list) -> tuple[list[dict], dict[str, dict]]:
    """The lens and the web data files (FILES) by name."""
    pmp = load_interim(SOURCES[0])
    check_on_map(pmp["municipalities"], geoids, "PMP")
    pops = pops_of(padron, padron["year"])
    names = {code: m["display"] for code, m in padron["municipalities"].items()}
    doc = pmp_doc(pmp, geoids, pops)
    one, places = lens(pmp, names, pops, padron["year"], geoids, weights, doc)
    return [one], {FILE: doc, PLACES: places}


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """pmp.json: Spain the sum of its provinces and each count within the one before it; the lens: a hex has a value
    exactly when one of its tooltip lines gives a figure. Nothing to check on a map without the file. (The places file's
    shape is checked with every other by spain_hacienda.check.)"""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return []
    doc = json.loads(path.read_text())
    out = []
    summed = {k: sum(p[k] for p in doc["provinces"].values()) for k in COUNTS}
    if summed != {k: doc["spain"][k] for k in COUNTS}:
        out.append(("FAIL", f"{FILE}.json: Spain {doc['spain']} is not the sum of its provinces {summed}"))
    order = ("over_60", "over_limit", "paying", "reporting", "municipalities")
    for where, c in [("Spain", doc["spain"]), *doc["provinces"].items()]:
        chain = [c[k] if k != "paying" else c["reporting"] - c["no_operations"] for k in order]
        if any(a > b for a, b in zip(chain, chain[1:])) or c["no_operations"] < 0 or \
                c["residents_reporting"] > c["residents"]:
            out.append(("FAIL", f"{FILE}.json {where}: counts out of order {dict(zip(order, chain))}"))
    lenses, places = web_dir / "lenses.json", web_dir / f"{PLACES}.json"
    the_lens = next((l for l in lens_files.load(web_dir)["lenses"] if l["id"] == LENS), None) \
        if lenses.exists() else None
    if the_lens is None or not places.exists():
        out.append(("FAIL", f"{FILE}.json: no {LENS} lens in lenses.json or no {PLACES}.json"))
    else:
        lines = json.loads(places.read_text())
        figured = [any(FIGURE.search(lines["names"][k]) for k in (ks or ())) for ks in lines["labels"]]
        if len(figured) != len(the_lens["values"]):
            out.append(("FAIL", f"{LENS}: {len(the_lens['values'])} hexes, {len(figured)} in {PLACES}.json"))
        elif odd := [i for i, (v, f) in enumerate(zip(the_lens["values"], figured)) if (v is not None) != f]:
            out.append(("FAIL", f"{LENS}: {len(odd)} hexes whose value and tooltip lines disagree on having a "
                                f"figure, first {odd[:5]}"))
    if not any(level == "FAIL" for level, _ in out):
        s = doc["spain"]
        out.append(("PASS", f"{FILE}.json: {s['reporting']} of {s['municipalities']} town halls reported, "
                            f"{s['over_limit']} over {doc['limit']} days"))
    return out
