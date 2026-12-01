"""How long each town hall takes to pay its suppliers: the Ministerio de Hacienda's «Periodo medio de pago a
proveedores» (PMP) of the local entities, «Informe Ejecutivo PMP Completo».

One workbook per quarter (March, June, September, December) with both models of local financing: sheet `Cesión`, the
106 large cities of the «modelo de cesión», which report every month (this file has the last month of the quarter),
and sheet `Variables`, every other local entity, which reports every quarter (RD 635/2014 art. 5.4). Only the entities
that sent their figure are listed; `Desagregado por tipo` counts, per kind of entity, how many sent it («Firmados»)
of how many exist («Existentes»), and the `Resumen*` sheet gives the ministry's own aggregates.

Each row: the entity's code `CC-PP-MMM-T-T-NNN` (community, INE province and municipality, kind), the ratio of the
operations paid and of those pending (days) and their amounts (€), and the PMP, which is RD 635/2014 art. 5's mean of
the two ratios weighted by the amounts. Since RD 1040/2017 (data from April 2018) the days count from the approval of
the invoice or certificate (from its entry in the register when it needs none), so no figure can be negative. Only
ayuntamientos (A-A) and Ceuta and Melilla (Z-Z) are kept: their INE code is PP+MMM. The other kinds (diputaciones,
mancomunidades, EATIM, comarcas…) are not municipalities.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

YEAR = 2026
MONTH = 9  # the last month of the quarter; to update, bump YEAR and MONTH (the Spanish title follows: texts_es)
# The months as the consulta page spells them in its URLs (checked 2026-12-01: «febrero» in lower case, the rest not).
PERIODS = ["Enero", "febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
           "Noviembre", "Diciembre"]
PERIOD = PERIODS[MONTH - 1]
QUARTER = (MONTH - 1) // 3 + 1
HOME = "https://www.hacienda.gob.es/es-ES/CDI/Paginas/PeriodoMedioPago/InformacionAAPPs/PMPdelasAAPP.aspx"
PAGE = "https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PMP_NET/aspx/consulta/consulta.aspx?tipoPublicacion=2"
URL = ("https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PMP_NET/aspx/consulta/descarga.aspx"
       f"?ejercicio={YEAR}&periodo={PERIOD}&tipoPublicacion=2&fichero=fichero2")
FILE = f"pmp-eell-{YEAR}-{MONTH:02d}.xlsx"
TOLERANCE = 0.02  # days: the formula of RD 635/2014 art. 5 must give the published PMP to this
KEEP = {"AA": "ayuntamiento", "ZZ": "ciudad autónoma"}
MODELS = {"Cesión": "cesion", "Variables": "variables"}
ORDINAL = {1: "PRIMER", 2: "SEGUNDO", 3: "TERCER", 4: "CUARTO"}  # the sheets' «PERIODO: TERCER TRIMESTRE»
CODE = re.compile(r"^(\d{2})-(\d{2})-(\d{3})-([A-Z])-([A-Z])-(\d{3})$")
HEADERS = {"code": "Código de Entidad", "paid_ratio": "Ratio de Operaciones Pagadas",
           "paid": "Importe de Pagos Realizados", "pending_ratio": "Ratio de Operaciones Pendientes de Pago",
           "pending": "Importe de Pagos Pendientes", "pmp": "Periodo Medio de Pago"}


def _clean(cell) -> str:
    """A cell's text with its line breaks and runs of spaces as one space (headers break inside the cell)."""
    return " ".join(str(cell or "").split())


def _number(cell, what: str) -> float:
    try:
        x = float(_clean(cell))
    except ValueError:
        raise RuntimeError(f"pmp_entidades_locales: {what} is not a number: {cell!r}") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise RuntimeError(f"pmp_entidades_locales: {what} is not a number: {cell!r}")
    return x


def expected_period(model: str) -> str:
    """The sheet's «PERIODO:» line: the month for the cesión model, the quarter for the variables one."""
    return PERIOD.upper() if model == "cesion" else f"{ORDINAL[QUARTER]} TRIMESTRE"


def formula(paid_ratio: float, paid: float, pending_ratio: float, pending: float) -> float | None:
    """RD 635/2014 art. 5: the ratios weighted by their amounts; None with no amount at all."""
    total = paid + pending
    return (paid_ratio * paid + pending_ratio * pending) / total if total else None


def no_operations(m: dict) -> bool:
    """A town hall that paid nothing and owes no invoice in the period: the ministry prints a PMP of 0 for it."""
    return m["paid"] == 0 and m["pending"] == 0


def read_model(rows: list[list], model: str) -> dict[str, dict]:
    """{INE code: {model, pmp, paid, pending, kind}} of a Cesión or Variables sheet's ayuntamientos and autonomous
    cities (kind AA or ZZ)."""
    header = next((k for k, r in enumerate(rows) if HEADERS["code"] in map(_clean, r)), None)
    if header is None:
        raise RuntimeError(f"pmp_entidades_locales: no «{HEADERS['code']}» header in the {model} sheet")
    lines = {c.split(":")[0]: c.split(":", 1)[1].strip() for c in (_clean(x) for r in rows[:header] for x in r)
             if c.startswith(("EJERCICIO:", "PERIODO:"))}
    if lines.get("EJERCICIO") != str(YEAR) or lines.get("PERIODO") != expected_period(model):
        raise RuntimeError(f"pmp_entidades_locales: the {model} sheet is {lines}, expected {YEAR} "
                           f"{expected_period(model)}")
    names = [_clean(c) for c in rows[header]]
    if missing := [h for h in HEADERS.values() if h not in names]:
        raise RuntimeError(f"pmp_entidades_locales: the {model} sheet has no column {missing}")
    col = {k: names.index(h) for k, h in HEADERS.items()}
    out: dict[str, dict] = {}
    for r in rows[header + 1:]:
        cell = lambda k: r[col[k]] if col[k] < len(r) else None  # noqa: E731
        code = _clean(cell("code"))
        if not code:
            continue  # the total row (EELL modelo …) and blank rows
        m = CODE.match(code)
        if not m:
            raise RuntimeError(f"pmp_entidades_locales: odd entity code {code!r} in the {model} sheet")
        kind = m.group(4) + m.group(5)
        if kind not in KEEP:
            continue
        ine = m.group(2) + m.group(3)
        if ine in out:
            raise RuntimeError(f"pmp_entidades_locales: {ine} twice in the {model} sheet")
        v = {k: _number(cell(k), f"{code} {k}") for k in HEADERS if k != "code"}
        if neg := [k for k, x in v.items() if x < 0]:
            raise RuntimeError(f"pmp_entidades_locales: {code} has negative {neg}: the count from approval (RD "
                               "1040/2017) cannot give one")
        expected = formula(v["paid_ratio"], v["paid"], v["pending_ratio"], v["pending"])
        if expected is None and v["pmp"] != 0:
            raise RuntimeError(f"pmp_entidades_locales: {code} has no amounts and a PMP of {v['pmp']}")
        if expected is not None and abs(expected - v["pmp"]) > TOLERANCE:
            raise RuntimeError(f"pmp_entidades_locales: {code} publishes a PMP of {v['pmp']}, its amounts give "
                               f"{expected:.4f}")
        out[ine] = {"model": model, "pmp": round(v["pmp"], 2), "paid": round(v["paid"], 2),
                    "pending": round(v["pending"], 2), "kind": kind}
    return out


def read_kinds(rows: list[list]) -> dict[str, dict[str, int]]:
    """{"reporting": {kind: n}, "existing": {kind: n}} of `Desagregado por tipo` (a kind listed twice must agree)."""
    header = next((k for k, r in enumerate(rows) if {"Firmados", "Existentes"} <= set(map(_clean, r))), None)
    if header is None:
        raise RuntimeError("pmp_entidades_locales: no Firmados/Existentes header in «Desagregado por tipo»")
    names = [_clean(c) for c in rows[header]]
    kind_col, signed, existing = names.index("Tipo de Entidad") + 1, names.index("Firmados"), names.index("Existentes")
    out: dict[str, tuple[int, int]] = {}
    for r in rows[header + 1:]:
        kind = _clean(r[kind_col]) if kind_col < len(r) else ""
        if not re.fullmatch(r"[A-Z]{2}", kind):
            continue
        pair = (int(_number(r[signed], f"{kind} Firmados")), int(_number(r[existing], f"{kind} Existentes")))
        if out.setdefault(kind, pair) != pair:
            raise RuntimeError(f"pmp_entidades_locales: kind {kind} listed twice with {out[kind]} and {pair}")
    if missing := sorted(set(KEEP) - set(out)):
        raise RuntimeError(f"pmp_entidades_locales: «Desagregado por tipo» has no {missing}")
    return {"reporting": {k: out[k][0] for k in KEEP}, "existing": {k: out[k][1] for k in KEEP}}


def read_summary(rows: list[list]) -> dict[str, float]:
    """The ministry's aggregates on the summary sheet: the cesión model in the month, the variables model in the
    quarter and every local entity in the quarter («TOTAL EELL»)."""
    month = f"{PERIOD} {YEAR}".lower()
    found: dict[str, set[float]] = {}
    col = None
    for r in rows:
        cells = [_clean(c) for c in r]
        if "Modelo" in cells and HEADERS["pmp"] in cells:
            col = {"period": cells.index("Modelo") - 1, "model": cells.index("Modelo"), "pmp": cells.index(HEADERS["pmp"])}
            continue
        if col is None or len(cells) <= col["pmp"] or not cells[col["pmp"]]:
            continue
        period, model = cells[col["period"]], cells[col["model"]]
        key = ("cesion_month" if period.lower() == month and model == "Cesión" else
               "variables_quarter" if "trimestre" in period.lower() and model == "Variables" else
               "eell_quarter" if period == "TOTAL EELL" else None)
        if key:
            found.setdefault(key, set()).add(_number(cells[col["pmp"]], f"summary {key}"))
    keys = ("cesion_month", "variables_quarter", "eell_quarter")
    if bad := [k for k in keys if len(found.get(k, ())) != 1]:
        raise RuntimeError(f"pmp_entidades_locales: the summary sheet has no single figure for {bad}: {found}")
    return {k: found[k].pop() for k in keys}


def read(book: dict[str, list[list]]) -> dict:
    """The interim data (less vintage, files and update date) of the workbook's sheets; raises on anything unexpected
    rather than guess."""
    summary = [n for n in book if n.startswith("Resumen")]
    if len(summary) != 1 or not all(n in book for n in (*MODELS, "Desagregado por tipo")):
        raise RuntimeError(f"pmp_entidades_locales: unexpected sheets {sorted(book)}")
    municipalities: dict[str, dict] = {}
    for sheet, model in MODELS.items():
        rows = read_model(book[sheet], model)
        if twice := sorted(set(rows) & set(municipalities)):
            raise RuntimeError(f"pmp_entidades_locales: {twice[:10]} in both models")
        municipalities |= rows
    kinds = read_kinds(book["Desagregado por tipo"])
    got = dict.fromkeys(KEEP, 0)
    for m in municipalities.values():
        got[m.pop("kind")] += 1
    if got != kinds["reporting"]:
        raise RuntimeError(f"pmp_entidades_locales: rows {got}, «Desagregado por tipo» Firmados {kinds['reporting']}")
    return {"year": YEAR, "month": MONTH, "quarter": QUARTER, "municipalities": dict(sorted(municipalities.items())),
            **kinds, "aggregates": read_summary(book[summary[0]])}


def modified(path) -> str | None:
    """The workbook's own last-modified date (docProps/core.xml): the server sends no Last-Modified."""
    with zipfile.ZipFile(path) as z:
        if "docProps/core.xml" not in z.namelist():
            return None
        el = ET.fromstring(z.read("docProps/core.xml")).find("{http://purl.org/dc/terms/}modified")
    return el.text[:10] if el is not None and el.text else None


class PmpEntidadesLocales(Source):
    info = SourceInfo(
        id="pmp_entidades_locales",
        title=f"Periodo medio de pago a proveedores de las Entidades Locales: each town hall's average payment period "
        f"to suppliers, Q{QUARTER} {YEAR}",
        publisher="Ministerio de Hacienda, Secretaría General de Financiación Autonómica y Local",
        homepage=PAGE,
        license="Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update "
        "date (Ley 37/2007; aviso legal of hacienda.gob.es)",
        description="Average payment period to suppliers (RD 635/2014) that each local entity sends the ministry: "
        "the large cities of the «modelo de cesión» every month, every other town hall every quarter. Days count, "
        "as a rule, from the approval of the invoice or certificate (RD 1040/2017). Only the entities that sent their figure "
        "are listed, with the amounts paid and pending.",
        used_for=["Paying suppliers lens", "Economy advisor, public finance section"],
    )

    def files(self) -> list[str]:
        return [FILE]

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        path = self.raw_dir / FILE
        data = read(sheets(path))
        m = data["municipalities"]
        print(f"    PMP {YEAR}-{MONTH:02d}: {len(m)} town halls ({sum(1 for x in m.values() if x['model'] == 'cesion')} "
              f"cesión), {sum(1 for x in m.values() if no_operations(x))} with no operations; of "
              f"{sum(data['existing'].values())} existing")
        return {"vintage": f"Hacienda, periodo medio de pago de las entidades locales, {QUARTER}.º trimestre de {YEAR}",
                "_files": self.files(), **data, "updated": modified(path)}
