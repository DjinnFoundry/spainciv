"""What households take home to eat and drink: the Ministerio de Agricultura, Pesca y Alimentación's «Panel de consumo
alimentario en hogares», one workbook a year (DECISIONS F165).

The panel is a sample of 12.500 households of the Peninsula, Balears and Canarias (no Ceuta or Melilla) that scan
every food and drink they bring home, own harvest and gifts included; bars, restaurants, canteens, tourists and
companies are outside it (metodologia-panel-hogares-2021.pdf). Each annual workbook has a sheet `CONSUMOXCÁPITA` with
kilos or litres per person for Spain and the 17 communities, one row per product, and a sheet `VOLUMEN` with the
thousands of kilos or litres. Only the years on the Censo 2021 base are read (YEARS): earlier years use another base
and are not mixed in.

The 2025 file sits under a path with a hash and MAPA re-uploads revised files under new names (`_v2`,
`_actualizado`), so the links are found on the series page by name (`links`). `process` reads the 13 rows of
ROWS and checks them: the columns are the 17 communities and Spain, each row appears once, every value is positive,
Spain lies between its lowest and highest community, and the population each column implies (VOLUMEN × 1000 ÷
CONSUMOXCÁPITA) is the same on every row, which catches a shifted column.
"""

from __future__ import annotations

import re
import urllib.parse

from ...core.fetch import http_date, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

ID = "mapa_panel_hogares"
SERIES = ("https://www.mapa.gob.es/es/alimentacion/temas/consumo-tendencias/panel-de-consumo-alimentario/"
          "series-anuales")
METHOD = ("https://www.mapa.gob.es/dam/mapa/contenido/alimentacion/temas/consumo-y-tendencias-en-alimentacion/"
          "panel-de-consumo-alimentario/metodologia/metodologia-panel-hogares-2021.pdf")
PAGE = "series-anuales.html"
YEARS = (2022, 2023, 2024, 2025)
PER_CAPITA, VOLUME = "CONSUMOXCÁPITA", "VOLUMEN"
NATION = "nation"
# MAPA's column names → INE community codes (provinces.COMMUNITIES); Spain's column is NATION.
PANEL = {
    "T.ESPAÑA": NATION, "ANDALUCÍA": "01", "ARAGÓN": "02", "PRINCIPADO DE ASTURIAS": "03", "ILLES BALEARS": "04",
    "CANARIAS": "05", "CANTABRIA": "06", "CASTILLA Y LEÓN": "07", "CASTILLA - LA MANCHA": "08", "CATALUÑA": "09",
    "COMUNITAT VALENCIANA": "10", "EXTREMADURA": "11", "GALICIA": "12", "COMUNIDAD DE MADRID": "13",
    "REGIÓN DE MURCIA": "14", "C. FORAL DE NAVARRA": "15", "PAIS VASCO": "16", "LA RIOJA": "17",
}
# The rows read and their unit as MAPA's report gives it: kg, litres (l) or units (u, eggs).
ROWS = {
    "TOTAL PESCA": "kg", "LEGUMBRES": "kg", "T.FRUTAS FRESCAS": "kg", "T.HORTALIZAS FRESCAS": "kg",
    "TOTAL CARNE": "kg", "PAN": "kg", "T.HUEVOS UNDS.": "u", "TOTAL LECHE LIQUIDA": "l", "TOTAL ACEITES OLIVA": "l",
    "TOTAL VINOS": "l", "CERVEZAS": "l", "SIDRAS": "l", "AGUA DE BEBIDA ENVAS.": "l",
}
TOLERANCE = 1e-6  # relative: the implied population of a column must agree to this across the rows
LINK = r'[^"\s]*/{year}-datos-anuales-panel-consumo-hogares-base2021[^/"\s]*\.xlsx'


def links(html: str, year: int) -> list[str]:
    """The distinct links of `year`'s annual workbook on the Censo 2021 base, absolute."""
    found = re.findall(r'href="(' + LINK.format(year=year) + r')"', html)
    return sorted({urllib.parse.urljoin(SERIES, h) for h in found})


def link(html: str, year: int) -> str:
    """The one link of `year`'s workbook; raises on none or several."""
    found = links(html, year)
    if len(found) != 1:
        raise RuntimeError(f"{ID}: {len(found)} base-2021 annual workbooks for {year} on the series page ({found})")
    return found[0]


def latest_published(html: str) -> int | None:
    """The newest year with a base-2021 annual workbook linked on the page."""
    years = [int(y) for y in re.findall(r'href="' + LINK.format(year=r"(\d{4})") + '"', html)]
    return max(years, default=None)


def file_name(url: str) -> str:
    return urllib.parse.unquote(url.rsplit("/", 1)[1])


def table(rows: list[list[str | None]], sheet: str) -> tuple[list[str], dict[str, list[float]]]:
    """(column codes, {label: values in column order}) of the ROWS of a sheet. Raises on an unknown or missing column,
    a label of ROWS missing or repeated, or a value that is not a positive number."""
    head = next((i for i, r in enumerate(rows) if len(r) > 1 and (r[1] or "").strip() == "T.ESPAÑA"), None)
    if head is None:
        raise RuntimeError(f"{ID} {sheet}: no header row with T.ESPAÑA")
    names = [(c or "").strip() for c in rows[head][1:]]
    while names and not names[-1]:
        names.pop()
    unknown = [n for n in names if n not in PANEL]
    if unknown or sorted(names) != sorted(PANEL):
        raise RuntimeError(f"{ID} {sheet}: columns {unknown or names} are not MAPA's 17 communities and Spain")
    out: dict[str, list[float]] = {}
    for r in rows[head + 1:]:
        label = (r[0] or "").strip() if r else ""
        if label not in ROWS:
            continue
        if label in out:
            raise RuntimeError(f"{ID} {sheet}: row {label!r} twice")
        try:
            values = [float(r[1 + k]) for k in range(len(names))]
        except (TypeError, ValueError, IndexError):
            raise RuntimeError(f"{ID} {sheet}: row {label!r} has a cell that is not a number") from None
        if any(not v > 0 for v in values):
            raise RuntimeError(f"{ID} {sheet}: row {label!r} has a value that is not positive")
        out[label] = values
    if missing := [label for label in ROWS if label not in out]:
        raise RuntimeError(f"{ID} {sheet}: rows {missing} missing")
    return [PANEL[n] for n in names], out


def year_figures(per_capita: list[list], volume: list[list], year: int) -> dict[str, dict[str, float]]:
    """{label: {code: kg or l per person}} of one year's workbook, checked (module docstring)."""
    cols, pc = table(per_capita, PER_CAPITA)
    vcols, vol = table(volume, VOLUME)
    if vcols != cols:
        raise RuntimeError(f"{ID} {year}: VOLUMEN and CONSUMOXCÁPITA list the columns in another order")
    for k, code in enumerate(cols):
        implied = [vol[label][k] * 1000 / pc[label][k] for label in ROWS]
        if max(implied) / min(implied) - 1 > TOLERANCE:
            raise RuntimeError(f"{ID} {year}: column {code} implies populations from {min(implied):,.0f} to "
                               f"{max(implied):,.0f}: a shifted column?")
    out = {}
    for label in ROWS:
        by = dict(zip(cols, pc[label]))
        comms = [v for c, v in by.items() if c != NATION]
        if not min(comms) <= by[NATION] <= max(comms):
            raise RuntimeError(f"{ID} {year} {label}: Spain {by[NATION]} outside its communities "
                               f"({min(comms)}-{max(comms)})")
        out[label] = by
    return out


def interim(by_year: dict[int, dict[str, dict[str, float]]]) -> dict:
    """{label: {unit, nation: {year: v}, communities: {code: {year: v}}}}, rounded to 2 decimals."""
    rows = {}
    for label, unit in ROWS.items():
        nation, comms = {}, {}
        for year, figures in sorted(by_year.items()):
            for code, v in sorted(figures[label].items()):
                (nation if code == NATION else comms.setdefault(code, {}))[str(year)] = round(v, 2)
        rows[label] = {"unit": unit, "nation": nation, "communities": dict(sorted(comms.items()))}
    return rows


class MapaPanelHogares(Source):
    info = SourceInfo(
        id=ID,
        title="Household food consumption panel: the food and drink households take home, per person, by "
        "autonomous community, 2022-2025",
        publisher="Ministerio de Agricultura, Pesca y Alimentación (MAPA)",
        homepage=SERIES,
        license="Public-sector information, reuse without express authorisation citing the source and keeping the "
        "update date (Law 37/2007; the ministry's legal notice)",
        description="Kilos or litres per person a year of each food and drink bought or brought home, for Spain and "
        "its 17 autonomous communities, from a panel of 12.500 households that scan everything they take home (own "
        "harvest and gifts included; no bars, restaurants, tourists, companies or collective housing; no Ceuta or "
        "Melilla). Annual workbooks on the Censo 2021 base. Methodology: " + METHOD,
        used_for=["Pantry lens and its panel", "Prosperity advisor, household pantry section", "Expeditions"],
    )

    def files(self, html: str) -> list[str]:
        return [PAGE, *(file_name(link(html, y)) for y in YEARS)]

    def fetch(self, force=False):
        page = self.download(SERIES, PAGE, force=not self.offline)  # the links change when MAPA revises a file
        html = page.read_text(encoding="utf-8", errors="replace")
        for year in YEARS:
            url = link(html, year)
            self.download(url, file_name(url), force=force, expect_binary=True)

    def process(self):
        html = (self.raw_dir / PAGE).read_text(encoding="utf-8", errors="replace")
        manifest = read_manifest(self.id)
        by_year, updated = {}, {}
        for year in YEARS:
            name = file_name(link(html, year))
            got = sheets(self.raw_dir / name, {PER_CAPITA, VOLUME})
            by_year[year] = year_figures(got[PER_CAPITA], got[VOLUME], year)
            modified = manifest.get(name, {}).get("last_modified")
            updated[str(year)] = http_date(modified) if modified else None
        rows = interim(by_year)
        fish = rows["TOTAL PESCA"]["nation"][str(YEARS[-1])]
        print(f"    panel de consumo {YEARS[0]}-{YEARS[-1]}: {len(rows)} rows × {len(PANEL) - 1} communities; "
              f"Spain {YEARS[-1]} fish {fish} kg per person")
        return {
            "vintage": f"MAPA, Panel de consumo alimentario en hogares {YEARS[0]}-{YEARS[-1]} (base Censo 2021)",
            "_files": self.files(html),
            "years": list(YEARS),
            "updated": updated,
            "latest_published": latest_published(html) or YEARS[-1],
            "rows": rows,
        }
