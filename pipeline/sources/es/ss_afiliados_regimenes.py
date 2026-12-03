"""Social Security affiliates on the last day of each month by province and scheme (Seguridad Social, PXWeb, keyless
saved query; DECISIONS F160): the denominator of the strikes lens.

* **Table**: «03f. Por sexo, provincia y regimen (Ultimo dia)», folder «Afiliados en alta laboral / Afiliados Fin de
  mes» of the Seguridad Social's PXWeb (FOLDER). The saved query (URL) selects every period, every province plus
  «Total Nacional», every scheme and every sex, as a `;`-separated CSV in cp1252. It was saved through the open PXWeb
  interface and is not in the datos.gob.es catalogue: if it stops answering, or stops growing, open FOLDER, pick
  that table, select all of each variable, and save the query as CSV (semicolon) again.
* **Employees** (asalariados) of a province and month are its affiliates of all schemes less the self-employed:
  TODOS LOS REGÍMENES − R.E.AUTONOMOS (NO SETA) − REG.E. AUTONOMOS (SETA) − R.E.MAR(C. PROPIA), both sexes. That is
  the Ministerio de Trabajo's denominator for «jornadas no trabajadas por cada 1000 afiliados» (sources/es/
  mites_huelgas.py: «afiliados a último día del mes, excluyendo los del RETA y los del Régimen Especial del Mar por
  cuenta propia»). The municipal files of ss_afiliados_municipios cannot give it: their sea column joins employees and
  the self-employed.
* Columns are found by their header names; a missing one, a month missing from FIRST_MONTH on, a province that is not
  exactly one of the 52, or provinces that do not add up to Total Nacional, fail.
"""

from __future__ import annotations

import csv
import io
import re

from ...core.source import Source, SourceInfo
from .provinces import PROVINCES
from .sepe_paro import month_name
from .ss_afiliados import LICENSE

FOLDER = ("https://w6.seg-social.es/PXWeb/pxweb/es/Afiliados%20en%20alta%20laboral/"
          "Afiliados%20en%20alta%20laboral__Afiliados%20Fin%20de%20mes/")
URL = "https://w6.seg-social.es/PXWeb/sq/3eca8526-6472-49a4-9bbf-4d3e1c4ec4cb"
FILE = "afiliados_fin_mes_provincia_regimen.csv"
FIRST_MONTH = "2019-01"
SPAIN = "ES"
ALL = "TODOS LOS REGÍMENES Total Sexo"
SELF_EMPLOYED = ("R.E.AUTONOMOS (NO SETA) Total Sexo", "REG.E. AUTONOMOS (SETA) Total Sexo",
                 "R.E.MAR(C. PROPIA) Total Sexo")
RULE = ("TODOS LOS REGÍMENES − R.E.AUTONOMOS (NO SETA) − REG.E. AUTONOMOS (SETA) − R.E.MAR(C. PROPIA), Total Sexo, "
        "último día del mes")


def geo(label: str) -> str | None:
    """'Total Nacional' → 'ES'; '12. Castellón/Castelló' → '12'; anything else → None."""
    if label.strip() == "Total Nacional":
        return SPAIN
    m = re.match(r"(\d{1,2})\. ", label.strip())
    return f"{int(m[1]):02d}" if m else None


def month_range(first: str, last: str) -> list[str]:
    y, m = int(first[:4]), int(first[5:])
    out = []
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


def rows_of(text: str) -> list[tuple[str, str, int]]:
    """The CSV's text → [(month "YYYY-MM", place code, employees)], row by row; columns found by header name."""
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=";") if r]
    head = next((k for k, r in enumerate(rows) if r[:2] == ["Periodo", "Provincia"]), None)
    if head is None:
        raise ValueError("Seguridad Social PXWeb: no «Periodo;Provincia» header")
    cols = {name: k for k, name in enumerate(rows[head])}
    if missing := [c for c in (ALL, *SELF_EMPLOYED) if c not in cols]:
        raise ValueError(f"Seguridad Social PXWeb: columns missing {missing}")
    out = []
    for r in rows[head + 1:]:
        if not re.fullmatch(r"\d{6}", r[0]):
            continue
        month = f"{r[0][:4]}-{r[0][4:]}"
        code = geo(r[1])
        if code is None or code != SPAIN and code not in PROVINCES:
            raise ValueError(f"Seguridad Social PXWeb {month}: unknown province «{r[1]}»")
        try:
            out.append((month, code, int(r[cols[ALL]]) - sum(int(r[cols[c]]) for c in SELF_EMPLOYED)))
        except (ValueError, IndexError):
            raise ValueError(f"Seguridad Social PXWeb {month} {r[1]}: a figure is not a number") from None
    return out


def parse(text: str, first: str = FIRST_MONTH) -> dict:
    """The CSV's text → {months: ["YYYY-MM", …], employees: {code | "ES": [int × months]}} from `first` on."""
    by: dict[str, dict[str, int]] = {}
    for month, code, value in rows_of(text):
        if month < first:
            continue
        place = by.setdefault(month, {})
        if code in place:
            raise ValueError(f"Seguridad Social PXWeb {month}: two rows for {code}")
        place[code] = value
    if not by:
        raise ValueError(f"Seguridad Social PXWeb: no month from {first}")
    months = month_range(first, max(by))
    if gap := [m for m in months if m not in by]:
        raise ValueError(f"Seguridad Social PXWeb: months missing {gap[:6]}")
    for m in months:
        if set(by[m]) != set(PROVINCES) | {SPAIN}:
            raise ValueError(f"Seguridad Social PXWeb {m}: provinces {sorted(set(PROVINCES) ^ (set(by[m]) - {SPAIN}))} "
                             "missing or unknown, or no Total Nacional")
        if (s := sum(by[m][c] for c in PROVINCES)) != by[m][SPAIN]:
            raise ValueError(f"Seguridad Social PXWeb {m}: provinces add up to {s}, Total Nacional {by[m][SPAIN]}")
    codes = sorted(PROVINCES) + [SPAIN]
    return {"months": months, "employees": {c: [by[m][c] for m in months] for c in codes}}


class SsAfiliadosRegimenes(Source):
    info = SourceInfo(
        id="ss_afiliados_regimenes",
        title="Social Security affiliates on the last day of the month by province and scheme (PXWeb table 03f)",
        publisher="Tesorería General de la Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones)",
        homepage=FOLDER,
        license=LICENSE,
        description="Workers affiliated to the Social Security on the last day of each month, by province, scheme and "
        "sex, from the Seguridad Social's open PXWeb (table «03f. Por sexo, provincia y regimen (Ultimo dia)»). The "
        "map keeps the employees: all schemes less the self-employed (RETA, with and without its agrarian system) and "
        "the self-employed of the sea scheme, the denominator the Ministry of Labour uses for days not worked due to "
        "strikes per 1,000 affiliates. Counted in the province of the contribution account.",
        used_for=["Strikes lens: the employees each province's days not worked are divided by"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        out = parse((self.raw_dir / FILE).read_bytes().decode("cp1252"))
        last = out["months"][-1]
        return {"vintage": f"Seguridad Social, afiliados a último día del mes, {month_name(FIRST_MONTH)}–{month_name(last)}",
                "_files": [FILE], **out, "rule": RULE}
