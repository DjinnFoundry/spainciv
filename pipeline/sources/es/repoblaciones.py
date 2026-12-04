"""Forest planting by province and year, 2016-2024: MITECO's Estadística anual de proyectos y actuaciones forestales as
the Anuario de Estadística Forestal (AEF) publishes it, one workbook a year (DECISIONS A276, F238, F239).

The communities report what they planted (repoblaciones), by aim: productive (productora: timber or other products)
and protective (protectora: soil, water, the stand), each split into first planting (primera repoblación, «sobre
superficie no arbolada») and second (segunda, «sobre superficie ya arbolada, aunque pudiera estar temporalmente
desarbolada por incendios, cortas, desastres naturales»); the afforestation of farmland apart; and, in a second table,
the replacement of plants that did not survive (reposición de marras), by the same aims. Definitions: the statistic's
Memoria, p. 5 (DAM + "5021estadisticaanualdeproyectosyactuacionesforestales_metodologia_tcm30-137352.pdf").

* **The sheet** is the one whose name starts "1. RESUMEN REPOBLACIONES" (2024 adds the year). It holds two tables, each
  under a header row that starts "COMUNIDAD AUTÓNOMA": planting, then reposición de marras. The row under the planting
  header names the first and second planting columns ("1ª repoblación" to 2021, "Primera repoblación" from 2022).
* **Columns are found by header text**: Productora comes before Protectora in 2016-17 and 2022-24 and after it in
  2018-21, and the headers gain or lose " (ha)". A header missing or repeated fails, and so does a sub-header that is
  not first and second planting.
* **Rows**: the community in the first column on its first row only, the province in the second, a "Total
  <community>" row after each community and "Total" (2016-21) or "Total general" (2022-24) at the end. The province is
  matched in aef.PROVINCE_CODES; an unknown name fails, and so does a province row after the final total.
* **No figure is never zero**: a province row whose cells are all empty is unreported (Asturias 2020; Álava, Guipúzcoa
  and Vizcaya 2023) and is kept as null; in a row with figures an empty cell is zero, as the sheet's own totals count
  it; "…" is no figure (País Vasco 2024 gives its totals by aim but no first and second planting). A province with no
  row has no figure. A province listed twice fails, unless the repeat is all zeros (the 2021 marras table lists
  Granada twice with zeros).
* **Marras** is read as its total and as `replacement_forest_ha`, its protective plus productive columns: the
  replacement on forest planting, without the one on farmland afforestation (most of the total, from its 1990s and
  2000s plantings). It replaces plants that failed in that year's planting or an earlier one.
* **Checks**: per column, the province rows add up to the final total row within TOLERANCE_HA ("…" counting as 0 on
  both sides), and within a province first plus second planting make the aim's total. EXPLAINED lists the years where
  the total does not add up, with the reason; such a year keeps its differences in `rows_minus_total`, and a listed
  year that adds up fails too, so the list never goes stale. Within a province row, the total must be protective plus
  productive plus farmland; ROWS_EXPLAINED lists the rows where it is not (kept in `row_total_off`, stale entries
  fail too). Spain's figures are always the sum of the province rows, never the sheet's total row.
* **Gaps**: `unreported` lists the communities with no province with a figure, `unreported_provinces` every province
  without one (no row, an empty row, or marras only), so a community with a single province reported shows its gaps.

Each workbook's update date is the server's Last-Modified, which the licence asks to keep; `process` fails without
it.
"""

from __future__ import annotations

import re

from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .aef import PROVINCE_CODES, cell_ha, is_blank
from .provinces import COMMUNITY_OF

DAM = "https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/estadisticas/"
PAGES = "https://www.miteco.gob.es/es/biodiversidad/estadisticas/"
# year → (workbook, the page that links it). The 2016-2020 files keep their content-management suffixes.
URLS = {
    2016: (DAM + "aef_2016_repoblacionesymfr_tcm30-521633.xlsx", PAGES + "forestal_planificacion_gestion_conservacion_2016.html"),
    2017: (DAM + "aef_2017_repoblaciones_y_mfr_tcm30-521703.xlsx", PAGES + "forestal_planificacion_gestion_conservacion_2017.html"),
    2018: (DAM + "aef_2018_repoblacionesymfr_tcm30-521682.xlsx", PAGES + "forestal_planificacion_gestion_conservacion_2018.html"),
    2019: (DAM + "aef_2019_repoblaciones_tcm30-534507.xlsx", PAGES + "aef2019-datos-desglosados.html"),
    2020: (DAM + "aef_2020_repoblaciones_tcm30-559693.xlsx", PAGES + "aef2020-datos-desglosados.html"),
    2021: (DAM + "aef2021/aef-2021-repoblaciones.xlsx", PAGES + "aef-2021-datos-desglosados.html"),
    2022: (DAM + "aef/aef2022/datos-desglosados-2022/AEF_2022_REPOBLACIONES.xlsx", PAGES + "aef-2022-datos-desglosados.html"),
    2023: (DAM + "aef/aef2023/datos-desglosados/AEF_2023_REPOBLACIONES.xlsx", PAGES + "aef-2023-datos-desglosados.html"),
    2024: (DAM + "aef/aef2024/datos-desglosados/AEF_2024_REPOBLACIONES.xlsx", PAGES + "aef-2024-datos-desglosados.html"),
}
HOMEPAGE = PAGES + "aef-2024-datos-desglosados.html"
SHEET = "1. RESUMEN REPOBLACIONES"
HEADER = "COMUNIDAD AUTÓNOMA"
FINAL_TOTALS = {"Total", "Total general"}
FIRST, SECOND = {"1ª repoblación", "Primera repoblación"}, {"2ª repoblación", "Segunda repoblación"}
TOLERANCE_HA = 1.0
# The planting table's columns: key → a test on its header text. The aims' first planting column carries the aim's
# name; its second planting is the column after it.
PLANTING = {
    "farmland_ha": lambda h: h.startswith("Forestación de tierras agrícolas"),
    "productive_first": lambda h: h == "Productora",
    "productive_ha": lambda h: h.startswith("Total Productora"),
    "protective_first": lambda h: h == "Protectora",
    "protective_ha": lambda h: h.startswith("Total Protectora"),
    "total_ha": lambda h: re.fullmatch(r"Total( \(ha\)| general)", h) is not None,
}
# The marras table's columns: its aims (headers with or without " (ha)") and its total.
MARRAS = {"productive": lambda h: re.fullmatch(r"Productora( \(ha\))?", h) is not None,
          "protective": lambda h: re.fullmatch(r"Protectora( \(ha\))?", h) is not None,
          "replacement_ha": PLANTING["total_ha"]}
AIMS = ("productive", "protective")
FIGURES = ("protective_ha", "productive_ha", "farmland_ha", "total_ha", "second_ha", "first_ha")
REPLACEMENT = ("replacement_ha", "replacement_forest_ha")
CHECKED = (*FIGURES, *REPLACEMENT)  # the columns whose rows must add up to the total row
# Ceuta and Melilla (INE communities 18 and 19) are never in the statistic, so they are not listed as unreported.
COMMUNITIES = sorted({c for c in COMMUNITY_OF.values() if c not in ("18", "19")})
PROVINCE_LIST = sorted(p for p, c in COMMUNITY_OF.items() if c not in ("18", "19"))
# Years whose final total row is not the sum of the province rows, and why (read in the sheets).
EXPLAINED = {
    2020: "the total rows of both tables include MITECO's estimate for Asturias, which sent no statistics for 2020 (the "
          "sheet's note); its province row is empty",
    2023: "the marras table's total row leaves out Aragón (93.58 ha) and La Rioja (107.37 ha) from its protective "
          "column and its total, though both have their rows and their own total rows",
}
# (year, INE code) of the province rows whose total is not protective plus productive plus farmland, and why.
ROWS_EXPLAINED = {
    (2021, "33"): "Asturias's total, 3,216.02 ha, is 1,133.28 ha more than its parts (2,082.74); the sheet's total row "
                  "carries the same surplus and does not say where it belongs",
}


def text(cell) -> str:
    return "" if is_blank(cell) else str(cell).strip()


def columns(header: list, wanted: dict, where: str) -> dict[str, int]:
    """key → the column of the one header that `wanted[key]` accepts."""
    out = {}
    for key, accepts in wanted.items():
        found = [i for i, h in enumerate(header) if accepts(text(h))]
        if len(found) != 1:
            raise RuntimeError(f"{where}: the column of {key} found {len(found)} times in {[text(h) for h in header]}")
        out[key] = found[0]
    return out


def planting_columns(header: list, sub: list, where: str) -> dict[str, int]:
    """The planting table's columns, each aim's second planting next to its first, both checked by the sub-header."""
    cols = columns(header, PLANTING, where)
    for aim in AIMS:
        first = cols.pop(f"{aim}_first")
        cols[f"{aim}_1"], cols[f"{aim}_2"] = first, first + 1
        got = (text(sub[first]) if first < len(sub) else "", text(sub[first + 1]) if first + 1 < len(sub) else "")
        if got[0] not in FIRST or got[1] not in SECOND:
            raise RuntimeError(f"{where}: {aim} sub-headers are {got}, not first and second planting")
    return cols


def cell_value(cell) -> float | None:
    """A cell of a province row with figures: empty is 0 (the sheet's totals count it so), "…" no figure."""
    return 0.0 if is_blank(cell) else cell_ha(cell)


def planting_row(r: list, cols: dict, where: str) -> dict:
    """A province's planting row → {protective_ha, productive_ha, farmland_ha, total_ha, second_ha, first_ha}: the
    aims' totals, and first and second planting summed over both aims (None where the row has "…" for them)."""
    v = {k: cell_value(r[c] if c < len(r) else None) for k, c in cols.items()}
    out = {k: v[k] for k in ("protective_ha", "productive_ha", "farmland_ha", "total_ha")}
    for aim in AIMS:
        parts = (v[f"{aim}_1"], v[f"{aim}_2"])
        if None not in parts and out[f"{aim}_ha"] is not None and abs(sum(parts) - out[f"{aim}_ha"]) > TOLERANCE_HA:
            raise RuntimeError(f"{where}: {aim} first plus second planting is {sum(parts)}, its total {out[f'{aim}_ha']}")
    split = [v[f"{aim}_{n}"] for aim in AIMS for n in (1, 2)]
    if None in split:
        out["first_ha"] = out["second_ha"] = None
    else:
        out["first_ha"], out["second_ha"] = split[0] + split[2], split[1] + split[3]
    return out


def marras_row(r: list, cols: dict, where: str) -> dict:
    """A province's marras row → {replacement_ha: its total, replacement_forest_ha: protective plus productive}."""
    v = {k: cell_value(r[c] if c < len(r) else None) for k, c in cols.items()}
    forest = None if None in (v["productive"], v["protective"]) else v["productive"] + v["protective"]
    return {"replacement_ha": v["replacement_ha"], "replacement_forest_ha": forest}


def row_total_off(planting: dict, year: int, where: str) -> dict[str, float]:
    """INE code → the row's total minus protective, productive and farmland, where it is off by more than TOLERANCE_HA;
    the rows must be those ROWS_EXPLAINED lists for the year."""
    parts = ("protective_ha", "productive_ha", "farmland_ha", "total_ha")
    off = {c: round(p["total_ha"] - sum(p[k] for k in parts[:3]), 2) for c, p in planting.items()
           if p is not None and None not in (p[k] for k in parts)
           and abs(p["total_ha"] - sum(p[k] for k in parts[:3])) > TOLERANCE_HA}
    explained = {c for y, c in ROWS_EXPLAINED if y == year}
    if set(off) != explained:
        raise RuntimeError(f"{where}: province rows whose total is not the sum of its parts {off}, explained "
                           f"{sorted(explained)}")
    return off


def table(rows: list, start: int, cols: dict, read, where: str) -> tuple[dict, dict, list[str]]:
    """The province rows from `start` to the final total: ({INE code: read(row) or None for an all-empty row}, the
    final total row's figures, the text cells after the figures on that row: a note). Fails on an unknown province, a
    province listed twice with figures, or a province row after the final total."""
    out: dict[str, dict | None] = {}
    numeric = sorted(cols.values())
    total, notes = None, []
    for n, r in enumerate(rows[start:], start + 1):
        label, name = text(r[0] if r else None), text(r[1] if len(r) > 1 else None)
        if label.upper().startswith(HEADER):
            break
        if label in FINAL_TOTALS:
            total = {k: cell_ha(r[c] if c < len(r) else None) or 0.0 for k, c in cols.items()}
            notes += [text(c) for c in r[numeric[-1] + 1:] if text(c)]
            continue
        if label.startswith("Total") or not name or name.upper().startswith("NOTA"):
            continue
        if total is not None:
            raise RuntimeError(f"{where} row {n}: province {name!r} after the final total")
        if name not in PROVINCE_CODES:
            raise RuntimeError(f"{where} row {n}: unknown province {name!r}: add its spelling to aef.PROVINCE_CODES")
        code = PROVINCE_CODES[name]
        empty = all(is_blank(r[c] if c < len(r) else None) for c in numeric)
        value = None if empty else read(r, cols, f"{where} row {n} ({name})")
        if code in out:
            if value is not None and any(value.values()):
                raise RuntimeError(f"{where} row {n}: {name} appears twice")
            continue
        out[code] = value
    if total is None:
        raise RuntimeError(f"{where}: no final total row")
    return out, total, notes


def sheet_notes(rows: list) -> list[str]:
    """The sheet's notes: each cell that starts with "Nota", once, in order."""
    found = [text(c) for r in rows for c in r if text(c).upper().startswith("NOTA")]
    return list(dict.fromkeys(found))


def year_table(year: int, book: dict[str, list]) -> tuple[dict, dict]:
    """One year's workbook → (Spain's figures and lists, {INE code: the province's figures or None}): years[y] and
    provinces[y] of the interim."""
    names = [n for n in book if n.startswith(SHEET)]
    if len(names) != 1:
        raise RuntimeError(f"repoblaciones {year}: {len(names)} sheets start {SHEET!r}")
    rows = book[names[0]]
    where = f"repoblaciones {year}"
    heads = [i for i, r in enumerate(rows) if text(r[0] if r else None).upper().startswith(HEADER)]
    if len(heads) != 2:
        raise RuntimeError(f"{where}: {len(heads)} header rows starting {HEADER!r}, not the planting and marras tables")
    plant_at, marras_at = heads
    cols = planting_columns(rows[plant_at], rows[plant_at + 1], where)
    planting, plant_total, plant_notes = table(rows, plant_at + 2, cols, planting_row, where)
    marras_cols = columns(rows[marras_at], MARRAS, f"{where} marras")
    marras, marras_total, marras_notes = table(rows, marras_at + 1, marras_cols, marras_row, f"{where} marras")
    off_rows = row_total_off(planting, year, where)

    provinces: dict[str, dict | None] = {}
    for code in sorted(set(planting) | set(marras)):
        p = planting.get(code)
        m = marras.get(code)
        if code in planting and p is None and m is None:
            provinces[code] = None  # an empty planting row and no figure for marras: unreported
            continue
        base = p or dict.fromkeys(FIGURES)
        provinces[code] = {**{k: base[k] for k in FIGURES}, **{k: m[k] if m else None for k in REPLACEMENT}}

    reported = {c: p for c, p in planting.items() if p is not None}
    spain = {k: round(sum(p[k] or 0 for p in reported.values()), 2) for k in FIGURES}
    for k in REPLACEMENT:
        spain[k] = round(sum(m[k] or 0 for m in marras.values() if m), 2)
    sheet_total = {**plant_total, "replacement_ha": marras_total["replacement_ha"],
                   "replacement_forest_ha": marras_total["productive"] + marras_total["protective"]}
    rows_sum = {k: spain[k] for k in CHECKED}
    sheet_total["first_ha"] = sheet_total.get("productive_1", 0) + sheet_total.get("protective_1", 0)
    sheet_total["second_ha"] = sheet_total.get("productive_2", 0) + sheet_total.get("protective_2", 0)
    off = {k: round(rows_sum[k] - sheet_total[k], 2) for k in CHECKED if abs(rows_sum[k] - sheet_total[k]) > TOLERANCE_HA}
    if off and year not in EXPLAINED:
        raise RuntimeError(f"{where}: the province rows minus the total row give {off}")
    if year in EXPLAINED:
        if not off:
            raise RuntimeError(f"{where}: listed in EXPLAINED but its total row adds up")
        spain["rows_minus_total"] = off
    if off_rows:
        spain["row_total_off"] = off_rows
    communities = lambda codes: sorted({COMMUNITY_OF[c] for c in codes})
    spain["unreported"] = [c for c in COMMUNITIES if c not in communities(reported)]
    spain["unreported_provinces"] = [c for c in PROVINCE_LIST if c not in reported]
    spain["no_split"] = communities(c for c, p in reported.items() if p["second_ha"] is None)
    spain["notes"] = list(dict.fromkeys(plant_notes + marras_notes + sheet_notes(rows)))
    return spain, provinces


class MitecoRepoblaciones(Source):
    info = SourceInfo(
        id="miteco_repoblaciones",
        title="Anuario de Estadística Forestal 2016-2024: forest planting and replacement of failed plants by "
              "province (MITECO)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        homepage=HOMEPAGE,
        license="Public-sector information, reusable citing the source and keeping its update date "
        "(Ley 37/2007; MITECO aviso legal)",
        description="Hectares of forest planted each year by province, as the autonomous communities report them to "
        "MITECO's annual statistic of forestry projects and works: productive and protective planting, each as first "
        "planting on treeless land or second planting on land that was already forest, the afforestation of farmland, "
        "and the replacement of failed plants. A province without a row, or with an empty one, has no figure; it is "
        "never filled in.",
        used_for=["After the fire in Unciv", "Planted per 100 ha burnt lens", "Replant forest in Unciv"],
    )

    def fetch(self, force=False):
        for year, (url, _) in URLS.items():
            self.download(url, file_name(year), force=force, expect_binary=True)

    def process(self):
        manifest = read_manifest(self.id)
        by_year = {str(y): updated(manifest.get(file_name(y), {}), file_name(y)) for y in URLS}
        years, provinces = {}, {}
        for y in URLS:
            years[str(y)], provinces[str(y)] = year_table(y, sheets(self.raw_dir / file_name(y)))
        first, last = min(by_year.values()), max(by_year.values())
        return {"vintage": f"MITECO, Anuario de Estadística Forestal {min(URLS)}-{max(URLS)} ({first} / {last})",
                "updated": last, "updated_by_year": by_year, "_files": [file_name(y) for y in URLS],
                "years": years, "provinces": provinces}


def file_name(year: int) -> str:
    return f"AEF_{year}_REPOBLACIONES.xlsx"


def updated(entry: dict, name: str) -> str:
    """A workbook's update date (its manifest entry's Last-Modified, ISO), which the licence asks to keep."""
    if day := last_modified_day(entry):
        return day
    raise RuntimeError(f"repoblaciones: no Last-Modified for {name} in the manifest (fetch miteco_repoblaciones "
                       "--force); the licence needs the update date")

