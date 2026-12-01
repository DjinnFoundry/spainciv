"""Forest planting by autonomous community and year: MITECO's Estadística anual de proyectos y actuaciones forestales,
summary tables 2005-2022 (one sheet per year).

The communities report what they planted (repoblaciones), by aim: protective (protectoras: soil, water, landscape)
and productive (productoras: timber), with the afforestation of farmland and the replacement of failed plants
(reposición de marras) apart, and their sum as "Superficie total repoblada por CC.AA.". Each sheet has a header row
that starts "Comunidad Autónoma", one row per community and a TOTAL row. The column set changed in 2014 (2005-2013
have a CAP column and no farmland one), so columns are found by their header text; the workbook keeps 2016 after 2017
and 2020 after 2021, so sheets are read by name. "…", "s.d." or an empty cell is a community without a figure: it
stays None. A community is listed as unreported for a year when its protective, productive, farmland and total cells
all have no figure, and as without a total when only its total has none (its parts still count in the TOTAL row);
both lists are in INE code order.

The vintage carries the workbook's update date, the server's Last-Modified (the licence asks to keep it), and
`process` fails without it.

Every year's TOTAL row is MITECO's own figure, and it must equal the sum of the community rows (a missing figure as
0) within TOLERANCE_HA, or `process` fails. EXPLAINED lists the years where it does not, with the reason; each such
year keeps its differences in the interim, and a listed year that adds up fails too, so the list never goes stale.
"""

from __future__ import annotations

import re
import unicodedata

from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

PAGE = "https://www.miteco.gob.es/es/biodiversidad/estadisticas/forestal_anual_proyectos_actuaciones.html"
URL = ("https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/estadisticas/proyectos-actuaciones-forestales/"
       "PROYECTOS-ACTUACIONES-FORESTALES-Tablas-resumen-2005-2022.xlsx")
FILE = "tablas-resumen-2005-2022.xlsx"
# interim key → the start of its column's header (the 2014-2022 sheets spell "tierrras" with three r's).
COLUMNS = {"protective_ha": "Protectoras", "productive_ha": "Productoras", "farmland_ha": "Forestación de tierr",
           "total_ha": "Superficie total repoblada", "replacement_ha": "Superficie de reposición de marras"}
OPTIONAL = {"farmland_ha"}  # missing from the 2005-2013 sheets
NO_FIGURE = {"", "…", "...", "s.d."}
REPORTED = ("protective_ha", "productive_ha", "farmland_ha", "total_ha")  # a community with none of these is unreported
TOLERANCE_HA = 1.0
# The sheets' community names, as letters only (they spell Castilla-La Mancha three ways) → INE community code
# (provinces.COMMUNITY_NAMES). A name not here fails `process`.
CODES = {"andalucia": "01", "aragon": "02", "principadodeasturias": "03", "islasbaleares": "04", "canarias": "05",
         "cantabria": "06", "castillayleon": "07", "castillalamancha": "08", "cataluna": "09",
         "comunidadvalenciana": "10", "extremadura": "11", "galicia": "12", "comunidaddemadrid": "13",
         "regiondemurcia": "14", "comunidadforaldenavarra": "15", "paisvasco": "16", "larioja": "17"}
# Years whose TOTAL row is not the sum of the community rows, and why (read in the sheets).
EXPLAINED = {
    "2020": "the TOTAL row adds an estimate for Asturias, which has no figure (the sheet's note): 506.80 ha of "
            "protective and productive planting; its total also adds Canarias's protective and farmland planting "
            "(175.74 ha), whose own total is 's.d.'",
    "2022": "the TOTAL row leaves out Aragón's 288 ha of total planting, which has no type, and its protective "
            "planting is 2 ha above the rows",
}


def value(cell: str | None) -> float | None:
    """A cell in hectares, or None for no figure."""
    text = (cell or "").strip()
    if text in NO_FIGURE:
        return None
    return float(text)


def code(name: str) -> str:
    """A sheet's community name → its INE community code."""
    key = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode())
    if key not in CODES:
        raise RuntimeError(f"repoblaciones: unknown community {name!r}")
    return CODES[key]


def year_table(name: str, rows: list[list[str | None]]) -> dict:
    """One year's sheet → {protective_ha, …, unreported, no_total (community codes), notes}, its TOTAL row's figures."""
    first = lambda r: (r[0] or "").strip() if r else ""
    head = next((i for i, r in enumerate(rows) if first(r).startswith("Comunidad")), None)
    if head is None:
        raise RuntimeError(f"repoblaciones {name}: no header row starting 'Comunidad'")
    header = [(c or "").strip() for c in rows[head]]
    cols = {}
    for key, start in COLUMNS.items():
        found = [i for i, h in enumerate(header) if h.startswith(start)]
        if len(found) > 1 or (not found and key not in OPTIONAL):
            raise RuntimeError(f"repoblaciones {name}: column {start!r} found {len(found)} times")
        if found:
            cols[key] = found[0]
    cell = lambda r, i: r[i] if i < len(r) else None
    communities, total, notes = {}, None, []
    for r in rows[head + 1:]:
        label = first(r)
        if not label:
            continue
        if label.upper() == "TOTAL":
            total = r
        elif label.startswith("Nota"):
            notes.append(label)
        elif total is None:
            communities[label] = {k: value(cell(r, i)) for k, i in cols.items()}
    if total is None:
        raise RuntimeError(f"repoblaciones {name}: no TOTAL row")
    figures = {k: value(cell(total, i)) for k, i in cols.items()}
    out = {k: (round(figures[k], 2) if figures.get(k) is not None else None) for k in COLUMNS}
    differs = {k: round(sum(c[k] or 0 for c in communities.values()) - (out[k] or 0), 2) for k in cols}
    off = {k: d for k, d in differs.items() if abs(d) > TOLERANCE_HA}
    if off and name not in EXPLAINED:
        raise RuntimeError(f"repoblaciones {name}: the community rows minus TOTAL give {off}")
    if name in EXPLAINED:
        if not off:
            raise RuntimeError(f"repoblaciones {name}: listed in EXPLAINED but its TOTAL adds up")
        out["rows_minus_total"] = off
    blank = lambda v, keys: all(v.get(k) is None for k in keys)
    out["unreported"] = sorted(code(c) for c, v in communities.items() if blank(v, REPORTED))
    out["no_total"] = sorted(code(c) for c, v in communities.items()
                             if v["total_ha"] is None and not blank(v, REPORTED))
    out["notes"] = notes
    return out


def years(book: dict[str, list[list[str | None]]]) -> dict[str, dict]:
    """{year: year_table} of every sheet named by a year, in year order."""
    return {name: year_table(name, book[name]) for name in sorted(n for n in book if n.isdigit())}


class MitecoRepoblaciones(Source):
    info = SourceInfo(
        id="miteco_repoblaciones",
        title="Annual statistics of forestry projects and works: forest planting, summary tables 2005-2022 (MITECO)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        homepage=PAGE,
        license="Public-sector information, reusable citing the source and keeping its update date "
        "(Ley 37/2007; MITECO aviso legal)",
        description="Hectares of forest planted each year by autonomous community, as the communities report them to "
        "MITECO: protective and productive planting, afforestation of farmland, the total, and the replacement of "
        "failed plants. A community without a figure for a year is listed as such, never filled in.",
        used_for=["After the fire in Unciv"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        day = updated(read_manifest(self.id).get(FILE, {}))
        return {"vintage": f"MITECO, tablas resumen 2005-2022 (actualizado {day})", "updated": day, "_files": [FILE],
                "years": years(sheets(self.raw_dir / FILE))}


def updated(entry: dict) -> str:
    """The workbook's update date (its manifest entry's Last-Modified, ISO), which the licence asks to keep."""
    if day := last_modified_day(entry):
        return day
    raise RuntimeError(f"repoblaciones: no Last-Modified for {FILE} in the manifest (fetch miteco_repoblaciones "
                       "--force); the licence needs the update date")
