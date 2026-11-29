"""SEPE's registered unemployment by municipality, month by month since January 2006 (datos abiertos del SEPE).

* **Yearly CSVs**, `Paro_por_municipios_<YYYY>_csv.csv`: ISO-8859-1, `;`-separated, a title on line 1 and the header
  on line 2, then one row per municipality and month (`Código mes` 200601, `Codigo Municipio` and `total Paro
  Registrado`). The 2006 files write the codes without their leading zero (`4001`), so they are padded to five digits.
* **2013**: its CSV stops in April. The same dataset publishes the year in two half-year workbooks
  (`Paro_por_municipios_{primer,segundo}_semestre_2013_xls.xls`, the CSV's columns), which are read instead.
* **December 2020** is in no file of the dataset (the 2020 CSV and its second half-year workbook stop in November).
  It comes from SEPE's monthly statistics by municipality for that month (`ESTADISTICA_MUNICIPIOS.xls`, linked from the
  month's page): a sheet per province, `PARO <PROVINCIA>`, the municipality code in the first column and its total
  under `TOTAL`. That workbook leaves a zero blank (the same municipalities have 0 in the CSV the month before and the
  month after); its national sum is the published 3,888,137.
* Since 2022 a figure under 5 is published as `<5`: it stays null, with its flag in `suppressed` (DECISIONS E141).

The codes are the ones SEPE uses, which keep some municipalities that have since merged (Cesuras and Oza dos Ríos,
Cerdedo and Cotobade): the builder maps them with pipeline/sources/es/data/municipios_cambios.csv (E144).
"""

from __future__ import annotations

import csv
import io
import re
import urllib.error
import urllib.parse
from datetime import date

from ...core.source import Source, SourceInfo
from ...core.xls import sheets as xls_sheets
from .aemet_normales import MONTHS  # Spanish month names, lower case

BASE = "https://sede.sepe.gob.es/es/portaltrabaja/resources/sede/datos_abiertos/datos/"
SERIES_FROM = 2006  # the first year SEPE publishes by municipality
MIN_ROWS = 8100  # a month with fewer municipality rows is a broken file
SUPPRESSED = "<5"
# Years whose CSV is incomplete: read from the dataset's half-year workbooks instead.
HALF_YEARS = {2013: ("primer_semestre", "segundo_semestre")}
# Months in no file of the dataset: SEPE's monthly statistics by municipality, the page that links the workbook.
MONTHLY = {"2020-12": "https://www.sepe.es/HomeSepe/que-es-el-sepe/estadisticas/datos-estadisticos/municipios/2020/diciembre.html"}
MONTHLY_LINK = re.compile(r'href="([^"]+/ESTADISTICA_MUNICIPIOS\.xls)"')
# Spain's registered unemployment as the ministry published it for a few months, to check the municipal sum against
# (build check): February 2013, 5,040,222 (inclusion.gob.es, «El paro registrado sube en 59.444 personas en febrero»,
# 4 March 2013); December 2019, 3,163,605 (lamoncloa.gob.es, notas de prensa de Trabajo, 3 January 2020); December
# 2020, 3,888,137 (the national sum of ESTADISTICA_MUNICIPIOS.xls, as published for that month).
PUBLISHED = {"2013-02": 5_040_222, "2019-12": 3_163_605, "2020-12": 3_888_137}
LICENSE = ("SEPE legal notice (RD 1495/2011 general conditions): commercial and non-commercial reuse, citing «Origen "
           "de los datos: SEPE» and the date of the last update, without distorting the data or implying endorsement")


def month_name(month: str) -> str:
    """'2026-10' → 'octubre de 2026' (a Spanish vintage, which texts_es.vintage gives its English)."""
    return f"{MONTHS[int(month[5:]) - 1]} de {month[:4]}"


def year_files(year: int) -> list[str]:
    """The files of a year's months: its CSV, or its two half-year workbooks (HALF_YEARS)."""
    if year in HALF_YEARS:
        return [f"Paro_por_municipios_{half}_{year}_xls.xls" for half in HALF_YEARS[year]]
    return [f"Paro_por_municipios_{year}_csv.csv"]


def monthly_files(month: str) -> tuple[str, str]:
    """(the page, the workbook) of a month in MONTHLY."""
    tag = month.replace("-", "_")
    return f"municipios_{tag}.html", f"estadistica_municipios_{tag}.xls"


def count(text: str) -> int | None:
    """'56' → 56; '<5' → None (published as under five)."""
    t = text.strip()
    if t == SUPPRESSED:
        return None
    if not t.isdigit():
        raise ValueError(f"SEPE: {text!r} is not a count")
    return int(t)


def _cell(v) -> str:
    """A workbook cell as the CSV writes it: '4001.0' → '4001', None → ''."""
    t = "" if v is None else str(v).strip()
    return t[:-2] if re.fullmatch(r"\d+\.0", t) else t


def parse_rows(rows) -> dict[str, dict[str, tuple[int | None, bool]]]:
    """The rows of a yearly CSV or half-year workbook → {month 'YYYY-MM': {municipality code: (count or None,
    suppressed)}}. The header is found by its `Código mes` column and the columns by name, so the title line and a
    reordered file both read right."""
    header = None
    out: dict[str, dict[str, tuple[int | None, bool]]] = {}
    for r in rows:
        cells = [_cell(c) for c in r]
        if header is None:
            if cells and cells[0].startswith("Código mes"):
                header = {c: k for k, c in enumerate(cells)}
                col_month, col_code, col_total = (header["Código mes"], header["Codigo Municipio"],
                                                  header["total Paro Registrado"])
            continue
        if len(cells) <= col_total or not cells[col_month]:
            continue
        ym, code = cells[col_month], cells[col_code].zfill(5)
        if len(ym) != 6 or not ym.isdigit() or len(code) != 5 or not code.isdigit():
            raise ValueError(f"SEPE: bad month or code in {cells[:8]}")
        month = f"{ym[:4]}-{ym[4:]}"
        v = cells[col_total]
        if code in out.setdefault(month, {}):
            raise ValueError(f"SEPE: two rows for {code} in {month}")
        out[month][code] = (count(v), v == SUPPRESSED)
    if header is None:
        raise ValueError("SEPE: no header row (Código mes)")
    return out


def parse(raw: bytes) -> dict[str, dict[str, tuple[int | None, bool]]]:
    """A yearly CSV (ISO-8859-1) → parse_rows."""
    return parse_rows(csv.reader(io.StringIO(raw.decode("iso-8859-1")), delimiter=";"))


def parse_monthly(book: dict[str, list[list]], month: str) -> dict[str, tuple[int | None, bool]]:
    """SEPE's monthly statistics by municipality (one `PARO <PROVINCIA>` sheet per province) → {code: (count, False)}.
    Each sheet must say the month («DICIEMBRE 2020»); a blank total is 0."""
    stamp = f"{MONTHS[int(month[5:]) - 1]} {month[:4]}".upper()
    out: dict[str, tuple[int | None, bool]] = {}
    paro = {name: rows for name, rows in book.items() if name.startswith("PARO ")}
    if not paro:
        raise ValueError(f"SEPE {month}: no PARO sheets")
    for name, rows in paro.items():
        if not any(_cell(c).upper() == stamp for r in rows[:6] for c in r):
            raise ValueError(f"SEPE {month}: sheet {name!r} is not {stamp}")
        head = next((k for k, r in enumerate(rows[:10]) if "MUNICIPIOS" in [_cell(c) for c in r]), None)
        if head is None or "TOTAL" not in (cols := [_cell(c) for c in rows[head]]):
            raise ValueError(f"SEPE {month}: sheet {name!r} has no MUNICIPIOS / TOTAL header")
        col_total = cols.index("TOTAL")
        for r in rows[head + 1:]:
            code = _cell(r[0]) if r else ""
            if not code.isdigit():
                continue  # blank rows and the province's total, which has no code
            code = code.zfill(5)
            if code in out:
                raise ValueError(f"SEPE {month}: two rows for {code}")
            v = _cell(r[col_total]) if len(r) > col_total else ""
            out[code] = (count(v) if v else 0, False)
    return out


class SepeParo(Source):
    info = SourceInfo(
        id="sepe_paro",
        title="Registered unemployment by municipality, monthly since 2006 (SEPE open data)",
        publisher="Servicio Público de Empleo Estatal (SEPE)",
        homepage="https://datos.gob.es/es/catalogo/ea0041513-paro-registrado-por-municipio",
        license=LICENSE,
        description="Job seekers registered as unemployed at the public employment services on the last working day of "
        "each month, by the municipality where they live, aged 16 and over, from January 2006. Since 2022 SEPE "
        "publishes a municipality with fewer than 5 as «<5», which the map leaves without a figure. The yearly CSVs, "
        "except 2013, which comes from the same dataset's two half-year workbooks (its CSV stops in April), and December "
        "2020, which is in no file of the dataset and comes from SEPE's monthly statistics by municipality. SEPE still "
        "lists a few municipalities under the codes they had before merging, which the map assigns to the merged one.",
        used_for=["Registered unemployment lens (per 100 residents aged 15–64, month by month)"],
    )

    def years(self) -> list[int]:
        return list(range(SERIES_FROM, date.today().year + 1))

    def fetch(self, force=False):
        this_year = date.today().year
        for year in self.years():
            for name in year_files(year):
                try:  # the past years' files do not change; --force reads this year's again
                    self.download(BASE + name, name, force=force and year == this_year, expect_binary=True)
                except urllib.error.HTTPError as e:
                    if year != this_year or e.code != 404:
                        raise
                    print(f"    {year}: not published yet")  # January, before SEPE's first file of the year
        for month, page_url in MONTHLY.items():
            page, book = monthly_files(month)
            html = self.download(page_url, page).read_text(encoding="utf-8", errors="replace")
            link = MONTHLY_LINK.search(html)
            if not link:
                raise ValueError(f"SEPE {month}: no ESTADISTICA_MUNICIPIOS.xls on {page_url}")
            self.download(urllib.parse.urljoin(page_url, link[1]), book, expect_binary=True)

    def read_month_files(self) -> tuple[list[str], dict[str, dict[str, tuple[int | None, bool]]]]:
        """(the files read, {month: {code: (count, suppressed)}}); a month in two files fails."""
        files: list[str] = []
        by_month: dict[str, dict[str, tuple[int | None, bool]]] = {}

        def add(name: str, months: dict) -> None:
            files.append(name)
            for month, rows in months.items():
                if month in by_month:
                    raise ValueError(f"SEPE: {month} in two files")
                by_month[month] = rows

        for year in self.years():
            for name in year_files(year):
                path = self.raw_dir / name
                if not path.exists():
                    continue
                add(name, parse_rows(next(iter(xls_sheets(path).values()))) if name.endswith(".xls")
                    else parse(path.read_bytes()))
        for month in MONTHLY:
            _, book = monthly_files(month)
            add(book, {month: parse_monthly(xls_sheets(self.raw_dir / book), month)})
        return files, by_month

    def process(self):
        files, by_month = self.read_month_files()
        months = sorted(by_month)
        if not months or months[0] != f"{SERIES_FROM}-01":
            raise ValueError(f"SEPE: the series must start in January {SERIES_FROM} (got {months[:1]})")
        expected = [f"{y}-{m:02d}" for y in range(SERIES_FROM, int(months[-1][:4]) + 1) for m in range(1, 13)]
        expected = expected[:expected.index(months[-1]) + 1]
        if months != expected:
            raise ValueError(f"SEPE: months missing: {sorted(set(expected) - set(months))[:6]}")
        short = [m for m in months if len(by_month[m]) < MIN_ROWS]
        if short:
            raise ValueError(f"SEPE: fewer than {MIN_ROWS} municipalities in {short[:6]}")
        codes = sorted({c for rows in by_month.values() for c in rows})
        munis = {c: [by_month[m].get(c, (None, False))[0] for m in months] for c in codes}
        hidden = {c: [by_month[m].get(c, (None, False))[1] for m in months] for c in codes}
        first = next((m for m in months if any(hide for _, hide in by_month[m].values())), None)
        return {
            "vintage": f"SEPE, Paro registrado por municipios, {month_name(months[0])}–{month_name(months[-1])}",
            "_files": files,
            "months": months,
            "suppressed_from": first,
            "published": {m: n for m, n in PUBLISHED.items() if m in by_month},  # Spain's total in those months
            # None without its flag in `suppressed`: SEPE gave no row for that municipality that month
            "municipalities": munis,
            "suppressed": {c: v for c, v in hidden.items() if any(v)},
        }
