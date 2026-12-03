"""What each town hall owes: the Ministerio de Hacienda's «Deuda viva de las Entidades Locales» at 31 December.

Outstanding debt in the sense of the Excessive Deficit Procedure (PDE), from the Banco de España's credit register
(CIRBE) crossed with the Inventario de Entes del Sector Público Local; bodies classified as non-financial
corporations are left out (the method note of the year's report). One row per municipality, every ayuntamiento
included (the foral ones too), in thousands of euros; a zero is a town hall with no debt. A footer row gives the
reconciliation difference with the Banco de España, which is not assigned to any town, and the total.
"""

from __future__ import annotations

from decimal import Decimal

from ...core.fetch import http_date, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from . import conprel

PAGE = "https://www.hacienda.gob.es/es-ES/CDI/Paginas/SistemasFinanciacionDeuda/InformacionEELLs/DeudaViva.aspx"
FOLDER = "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/informacioneells"
SHEET = "Datos"
RECONCILIATION = "Diferencias de conciliacion con el Banco de España"
TOLERANCE = Decimal("0.5")  # thousand €: the rows plus the reconciliation must give the published total to this


def url(date: str) -> tuple[str, str]:
    """(URL, file name) of the workbook of the debt at `date` (YYYY-12-31): every year's file sits in a folder of its
    year and is named after the year and month."""
    name = f"deuda-viva-ayuntamientos-{date[:4]}{date[5:7]}.xlsx"
    return f"{FOLDER}/{date[:4]}/{name}", name


def source_info(source_id: str, date: str, used_for: list[str]) -> SourceInfo:
    return SourceInfo(
        id=source_id,
        title="Deuda viva de las Entidades Locales: outstanding debt of every town hall at 31 December " + date[:4],
        publisher="Ministerio de Hacienda, Secretaría General de Financiación Autonómica y Local",
        homepage=PAGE,
        license="Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update "
        "date (Ley 37/2007; aviso legal of hacienda.gob.es)",
        description="Outstanding debt of every ayuntamiento (País Vasco and Navarra included) at the end of the "
        "year, in the sense of the Excessive Deficit Procedure, from the Banco de España's credit register (CIRBE) "
        "crossed with the Inventario de Entes del Sector Público Local; dependent bodies classified as non-financial "
        "corporations are left out. A reconciliation difference with the Banco de España is given apart.",
        used_for=used_for,
    )


def read(rows: list[list[str | None]], year: str) -> dict:
    """{"municipalities": {INE code: debt in €}, "reconciliation": €, "total": €} of the sheet's rows; raises unless
    the rows and the reconciliation add up to the total."""
    municipalities: dict[str, Decimal] = {}
    reconciliation = total = None
    for r in rows:
        cells = [(c or "").strip() for c in r]
        if len(cells) > 7 and cells[0] == year and cells[3].isdigit() and cells[5].isdigit():
            code = cells[3] + cells[5]
            if code in municipalities:
                raise RuntimeError(f"deuda_viva_ayuntamientos: {code} twice")
            municipalities[code] = Decimal(cells[7])
        elif RECONCILIATION in cells:
            reconciliation = Decimal(cells[7])
        elif "TOTAL" in cells:
            total = Decimal(cells[7])
    if reconciliation is None or total is None or not municipalities:
        raise RuntimeError(f"deuda_viva_ayuntamientos: {len(municipalities)} rows, reconciliation {reconciliation}, "
                           f"total {total}")
    added = sum(municipalities.values()) + reconciliation
    if abs(added - total) > TOLERANCE:
        raise RuntimeError(f"deuda_viva_ayuntamientos: rows and reconciliation add up to {added} k€, total {total} k€")

    def euros(k: Decimal) -> float:
        return float(round(k * 1000, 2))
    return {"municipalities": {c: euros(v) for c, v in sorted(municipalities.items())},
            "reconciliation": euros(reconciliation), "total": euros(total)}


class DeudaVivaAyuntamientos(Source):
    """The latest year-end debt: the town hall debt lens and the advisor's debt figures."""
    DATE = "2025-12-31"
    info = source_info("deuda_viva_ayuntamientos", DATE, ["Town hall debt lens", "Economy advisor, public finance section"])

    def files(self) -> list[str]:
        return [url(self.DATE)[1]]

    def fetch(self, force=False):
        self.download(*url(self.DATE), force=force, expect_binary=True)

    def process(self):
        xlsx = url(self.DATE)[1]
        data = read(sheets(self.raw_dir / xlsx, {SHEET})[SHEET], self.DATE[:4])
        modified = read_manifest(self.id).get(xlsx, {}).get("last_modified")
        print(f"    deuda viva {self.DATE}: {len(data['municipalities'])} municipalities, "
              f"{sum(1 for v in data['municipalities'].values() if v == 0)} with no debt; total "
              f"{data['total'] / 1e9:.3f} bn € ({data['reconciliation'] / 1e6:.1f} M€ not assigned)")
        return {
            "vintage": "Hacienda, outstanding debt, 31 December " + self.DATE[:4],  # short: the advisor prints it unbroken
            "_files": self.files(),
            "date": self.DATE,
            "updated": http_date(modified) if modified else None,
            **data,
        }


class DeudaVivaCierreConprel(DeudaVivaAyuntamientos):
    """The debt at the close of CONPREL's year, so a town hall's debt and its savings are of the same year (the years
    to repay the debt lens, DECISIONS A162); it moves with conprel.YEAR."""
    DATE = f"{conprel.YEAR}-12-31"
    info = source_info("deuda_viva_cierre_conprel", DATE, ["Years to repay the debt lens",
                                                     "Economy advisor, years to repay the debt"])
