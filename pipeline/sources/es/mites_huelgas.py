"""Days not worked due to strikes by province of contribution (Ministerio de Trabajo y Economía Social, Estadística de
Huelgas y Cierres Patronales, series «Afiliados en Huelgas»; DECISIONS F160).

* **What it counts**: the strike leave ("huelga total", "huelga parcial") of the workers affiliated to the Seguridad
  Social, from the Tesorería General's records, general strikes included. A worker counts in the province of the
  contribution account (provincia de cotización), so a strike in several provinces counts in each one where it had
  effect. Workers outside the Seguridad Social (MUFACE, MUGEJU, ISFAS, Clases Pasivas) are not counted.
* **Editions**: the index page lists one workbook a month, `hue{YY}{mes}publicacion/hue_SS_{MM}_{YY}.xls`; each holds
  the year so far and revises the months before. The map takes the December edition of every year from FIRST_YEAR
  and, for the year under way, its latest edition (provisional and partial). The Ministry's informative note says
  «Estos ficheros de avance mensual no se actualizan en meses sucesivos» and «Los datos anuales definitivos se
  difunden a los 4 meses de la finalización del año de referencia»: only a December workbook is replaced, at the same
  URL, by the final annual data. The index page says which: the link of an unfinished edition reads «Año 2026 (Avance
  Enero-octubre)», a final December one «Año 2025 (Enero-diciembre)» (`label`, kept in the interim). So `fetch
  --force` downloads again the index, the newest edition and each December edition that the cached or the new index
  calls «Avance» (or names without a label); the rest never change. An edition is `provisional` when its link says
  «Avance» or its note says «Datos provisionales»; None when the index gives no label and the note says nothing (the
  builder then falls back to a date rule, DECISIONS E422). A file the server does not have comes back as HTTP 200 with
  an HTML error page, so every download must start with the OLE2 signature. The links name .xls files; a .xlsx
  edition fails until core/xls can read it. The server's chain ends in FNMT's AC Componentes Informáticos
  (tls.FNMT_COMPONENTES).
* **Tables**: a December edition has the sheet titled «JORNADAS NO TRABAJADAS SEGÚN PROVINCIA Y COMUNIDAD AUTÓNOMA DE
  COTIZACIÓN» (HUE-SS-4-II in 2019-2025): a column per month, a TOTAL row, the communities, their provinces, Ceuta and
  Melilla. Since 2026 the editions carry a sheet with the year's accumulated days and the Ministry's own «jornadas no
  trabajadas por cada 1000 afiliados» by community and province (HUE-SS-5); when an edition has it, it is read
  instead, and the ratio is kept to check the map's formula against. An edition with neither (the months before
  October 2026, and maybe the editions after the Ministry merges the ratio into the rest of the publication in 2027)
  is read from «… SEGÚN REPERCUSIÓN TERRITORIAL DE LAS HUELGAS» (HUE-SS-4), the accumulated days of the year by
  community and province. A January edition heads that column «Acumulado Enero» (2026) or has only the month's
  column, «Enero» (2025). Sheets are found by their title text and columns by their header text, never by position.
* **Same period of the year before**: for a partial edition, the table by community (HUE-SS-R3) gives Spain's days
  so far and their «Variaciones absolutas del total sobre igual período año anterior»; their difference is Spain's
  days in the same months of the year before (`previous`), the only like-for-like comparison for a partial year.
* **Rows**: names are matched through ALIAS (accents and case folded), which also maps the seven one-province
  communities, written only as community rows («RIOJA (LA)»), to their province. Spellings change between editions
  («Guipúzcoa», «Gipuzkoa») and indentation is not consistent, so it is never used. Each of the 52 provinces must
  appear exactly once; TOTAL must be the sum of the top-level rows (multi-province communities, one-province
  communities, Ceuta, Melilla) and each multi-province community the sum of its provinces. A province row without
  figures (La Rioja in 2020) is recorded in `blank` and those identities are checked without it; the builder derives
  its days (pipeline/build/spain_huelgas.py, DECISIONS E422). For a blank one-province community, the Ministry's
  annual figure from the same workbook's table by community (HUE-SS-R3) is kept in `annual` to check the derived
  figure against. More than one blank row fails.
"""

from __future__ import annotations

import re
from datetime import date
from typing import NamedTuple

from ...core.source import Source, SourceInfo
from ...core.xls import SIGNATURE, sheets
from .aemet_normales import MONTHS
from .sepe_paro import month_name
from .tls import FNMT_COMPONENTES
from .provinces import COMMUNITIES, PROVINCES, display_name, fold_name

INDEX_URL = "https://www.mites.gob.es/es/estadisticas/condiciones_trabajo_relac_laborales/HUE/welcome.htm"
INDEX_FILE = "index.html"
BASE = "https://www.mites.gob.es/estadisticas/hue/"
METHOD_URL = BASE + "Notas_metodologicas_(Afiliados_en_Huelgas).pdf"
DIFFERENCES_URL = BASE + "Diferencias_metodologicas.pdf"
NOTE_URL = BASE + "Nota_informativa_AFI_HUE.pdf"
LICENSE = ("The Ministry of Labour's legal notice: the portal's contents may be reproduced in whole or in part, provided "
           "their public origin is expressly cited")
FIRST_YEAR = 2019
SHORT_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
LINK = re.compile(r"hue(\d\d)(%s)publicacion/hue_SS_(\d\d)_(\d\d)\.xls(?!x)" % "|".join(SHORT_MONTHS), re.IGNORECASE)
XLSX = re.compile(r"hue_SS_\d\d_\d\d\.xlsx", re.IGNORECASE)
MONTHLY_TITLE = "jornadas no trabajadas segun provincia y comunidad autonoma de cotizacion"
TERRITORIAL_TITLE = "segun repercusion territorial de las huelgas"
ANNUAL_TITLE = "jornadas no trabajadas, por comunidad autonoma de cotizacion"  # HUE-SS-R3
RATIO_TITLE = "jornadas no trabajadas por cada 1000 afiliados"
RATIO_HEAD = "jornadas no trabajadas por cada 1000 afiliados"
DAYS_HEAD = "jornadas no trabajadas"
BLOCK = "comunidades autonomas y provincias"
UPDATED = re.compile(r"actualizados a d[ií]a (\d{1,2}) de (\w+) de (\d{4})", re.IGNORECASE)
PROVISIONAL = "datos provisionales"
TABLE = re.compile(r"hue\s*-\s*ss")  # a table's code at the start of its title, folded
YEAR_ROW = re.compile(r"(\d{4})\s*\(\*\)")
ACCUMULATED = re.compile(r"acumulado\s+(\w+)(?:\s*-\s*(\w+))?", re.IGNORECASE)  # «Enero-Octubre», «Enero»
ANCHOR = re.compile(r'[^<>]*>([^<]*)</a>', re.IGNORECASE)  # the rest of a link's tag after its URL: its text
ADVANCE = "avance"
CHANGE_HEAD = "variaciones absolutas"

# The names the workbooks write (folded: no accents, lower case, single spaces), to INE codes. Provinces under their
# INE names and in reading order, the spellings the editions use, and the one-province communities, which the
# workbooks write only as a community row.
ALIAS = {
    **{fold_name(n): c for c, (_, n) in PROVINCES.items()},
    **{fold_name(display_name(n)): c for c, (_, n) in PROVINCES.items()},
    "alava": "01", "araba": "01", "alicante": "03", "castellon": "12", "valencia": "46", "guipuzcoa": "20",
    "las palmas": "35", "s.c.tenerife": "38", "s.c. tenerife": "38", "santa cruz de tenerife": "38",
    "asturias (principado de)": "33", "balears (illes)": "07", "baleares": "07", "cantabria": "39",
    "madrid (comunidad de)": "28", "murcia (region de)": "30", "navarra (c. foral de)": "31",
    "navarra (comunidad foral de)": "31", "rioja (la)": "26",
}
# The multi-province communities as the workbooks write them, to the INE community codes of provinces.COMMUNITIES.
COMMUNITY_ALIAS = {
    "andalucia": "01", "aragon": "02", "canarias": "05", "castilla y leon": "07", "castilla-la mancha": "08",
    "castilla - la mancha": "08", "cataluna": "09", "comunitat valenciana": "10", "extremadura": "11", "galicia": "12",
    "pais vasco": "16",
}
MULTI = {c: provs for c, (_, provs) in COMMUNITIES.items() if len(provs) > 1}
if set(COMMUNITY_ALIAS.values()) != set(MULTI):
    raise AssertionError("COMMUNITY_ALIAS must name every multi-province community")
TOP = [p for c, (_, provs) in COMMUNITIES.items() if len(provs) == 1 for p in provs]  # top-level province rows


def fold(text: str | None) -> str:
    return re.sub(r"\s+", " ", fold_name(text or "")).strip()


def number(text: str | None) -> float | None:
    t = (text or "").strip()
    if t in ("", "."):
        return None
    try:
        return float(t)
    except ValueError:
        return None


class Edition(NamedTuple):
    url: str
    label: str | None  # the link's text on the index page («Año 2026 (Avance Enero-octubre)»), None without one

    @property
    def advance(self) -> bool | None:
        """Whether the index calls the edition «Avance» (unfinished); None when the link has no text."""
        return None if self.label is None else ADVANCE in fold(self.label)


def editions(page: str, today: date) -> dict[int, Edition]:
    """{year: Edition}: the December edition of every year from FIRST_YEAR to the last one that has it, and the
    latest edition of the year after it when that year has no December edition yet. A year without its December
    edition before the last one fails, as does a year in the index after `today`'s."""
    if m := XLSX.search(page):
        raise ValueError(f"MITES huelgas: the index links {m[0]}; core/xls reads only .xls workbooks")
    found: dict[int, dict[int, Edition]] = {}
    for m in LINK.finditer(page):
        y, mon, mm, yy = int(m[1]), SHORT_MONTHS.index(m[2].lower()) + 1, int(m[3]), int(m[4])
        if (y, mon) != (yy, mm):
            raise ValueError(f"MITES huelgas: link {m[0]} names two different months")
        text = ANCHOR.match(page, m.end())
        label = " ".join(text[1].split()) if text and text[1].strip() else None
        found.setdefault(2000 + y, {}).setdefault(mon, Edition(BASE + m[0], label))
    years = sorted(y for y in found if y >= FIRST_YEAR)
    if not years or years[0] != FIRST_YEAR:
        raise ValueError(f"MITES huelgas: no edition of {FIRST_YEAR} on the index page")
    if years[-1] > today.year:
        raise ValueError(f"MITES huelgas: an edition of {years[-1]} on {today.isoformat()}")
    out = {}
    for y in range(FIRST_YEAR, years[-1] + 1):
        months = found.get(y, {})
        if 12 in months:
            out[y] = months[12]
        elif y == years[-1] and months:
            out[y] = months[max(months)]
        else:
            raise ValueError(f"MITES huelgas: no December edition of {y}")
    return out


def file_name(url: str) -> str:
    return url.rsplit("/", 1)[1]


def updated(rows: list[list[str | None]]) -> str:
    """The «actualizados a día 7 de noviembre de 2026» of the sheet's notes, as an ISO date."""
    for r in rows:
        for c in r:
            if m := UPDATED.search(c or ""):
                return date(int(m[3]), MONTHS.index(m[2].lower()) + 1, int(m[1])).isoformat()
    raise ValueError("MITES huelgas: no «actualizados a día …» note")


def provisional(rows: list[list[str | None]]) -> bool:
    """Whether the sheet's notes say «Datos provisionales»."""
    return any(PROVISIONAL in fold(c) for r in rows for c in r if c)


def notes(rows: list[list[str | None]]) -> dict:
    """The sheet's update date and whether its note says «Datos provisionales» (process() adds the index's «Avance»)."""
    return {"updated": updated(rows), "provisional": provisional(rows)}


def sheet_year(rows: list[list[str | None]]) -> int:
    for r in rows[:12]:
        for c in r:
            if m := YEAR_ROW.fullmatch((c or "").strip()):
                return int(m[1])
    raise ValueError("MITES huelgas: no «YYYY (*)» row")


def find_sheet(book: dict[str, list[list[str | None]]], title: str, *, also: str = "") -> list[list[str | None]] | None:
    """The sheet whose title (a cell of its first rows that starts with the table's code, «HUE-SS-4. …») holds `title`
    (and `also`), folded; None when there is none, and an error when there are two. The code keeps out the index
    sheet, which lists the titles too."""
    hits = [rows for rows in book.values()
            if any(TABLE.match(fold(c)) and title in fold(c) and also in fold(c) for r in rows[:6] for c in r if c)]
    if len(hits) > 1:
        raise ValueError(f"MITES huelgas: {len(hits)} sheets titled «{title}»")
    return hits[0] if hits else None


def resolve(name: str) -> tuple[str, str] | None:
    """A row name → ("total", ""), ("province", INE code) or ("community", community code); None for any other."""
    f = fold(name)
    if f == "total":
        return "total", ""
    if f in ALIAS:
        return "province", ALIAS[f]
    if f in COMMUNITY_ALIAS:
        return "community", COMMUNITY_ALIAS[f]
    return None


def _tally(rows: list[tuple[str, list[float | None]]], what: str) -> dict:
    """The provinces, communities and TOTAL of (name, figures) rows, with the identities checked. A row with no
    figures is blank; a known row twice, or a province missing, fails."""
    provinces: dict[str, float | None] = {}
    communities: dict[str, float] = {}
    total = None
    for name, figures in rows:
        kind = resolve(name)
        if kind is None:
            if any(v is not None for v in figures):
                raise ValueError(f"MITES huelgas {what}: unknown row «{name.strip()}»")
            continue
        value = None if all(v is None for v in figures) else sum(v or 0 for v in figures)
        k, code = kind
        if k == "total":
            if total is not None:
                raise ValueError(f"MITES huelgas {what}: two TOTAL rows")
            total = value
        elif k == "community":
            if code in communities:
                raise ValueError(f"MITES huelgas {what}: two rows for community {code}")
            communities[code] = value
        else:
            if code in provinces:
                raise ValueError(f"MITES huelgas {what}: two rows for province {code} («{name.strip()}»)")
            provinces[code] = value
    if missing := sorted(set(PROVINCES) - set(provinces)):
        raise ValueError(f"MITES huelgas {what}: provinces missing {missing}")
    if total is None or set(communities) != set(MULTI) or None in communities.values():
        raise ValueError(f"MITES huelgas {what}: no TOTAL or a community row missing ({sorted(communities)})")
    blank = sorted(c for c, v in provinces.items() if v is None)
    if len(blank) > 1:
        raise ValueError(f"MITES huelgas {what}: {len(blank)} province rows without figures {blank}; only one can be "
                         "derived")
    for comm, provs in MULTI.items():
        if any(p in blank for p in provs):
            continue
        if (s := sum(provinces[p] for p in provs)) != communities[comm]:
            raise ValueError(f"MITES huelgas {what}: community {comm} is {communities[comm]:g}, its provinces add up to {s:g}")
    top = sum(communities.values()) + sum(provinces[p] or 0 for p in TOP)
    blank_comm = next((c for c, provs in MULTI.items() if blank and blank[0] in provs), None)  # at most one blank
    if (not blank or blank_comm) and top != total:
        raise ValueError(f"MITES huelgas {what}: TOTAL is {total:g}, the top-level rows add up to {top:g}")
    if blank:  # the residual the builder takes: TOTAL less the other provinces
        b = blank[0]
        residual = total - sum(v for v in provinces.values() if v is not None)
        if residual < 0 or blank_comm and communities[blank_comm] - sum(
                provinces[p] for p in MULTI[blank_comm] if p != b) != residual:
            raise ValueError(f"MITES huelgas {what}: province {b} is blank and TOTAL less the others ({residual:g}) "
                             "does not fit its community")
    as_int = lambda v: None if v is None else int(round(v))  # noqa: E731
    return {"total": as_int(total), "provinces": {c: as_int(v) for c, v in sorted(provinces.items()) if v is not None},
            "blank": blank}


def parse_months(rows: list[list[str | None]]) -> dict:
    """A sheet of days not worked by province with a column per month → {year, to: "YYYY-MM", updated, total,
    provinces: {code: days}, blank: [code]}. The month columns are found by their names, the data rows are those after
    the month header."""
    year = sheet_year(rows)
    head = next((k for k, r in enumerate(rows) if any(fold(c) == MONTHS[0] for c in r)), None)
    if head is None:
        raise ValueError(f"MITES huelgas {year}: no month header")
    cols = {k: MONTHS.index(fold(c)) + 1 for k, c in enumerate(rows[head]) if fold(c) in MONTHS}
    if sorted(cols.values()) != list(range(1, len(cols) + 1)):
        raise ValueError(f"MITES huelgas {year}: month columns {sorted(cols.values())}")
    data = [(r[0] or "", [number(r[k]) if k < len(r) else None for k in cols]) for r in rows[head + 1:] if r and r[0]]
    out = _tally(data, str(year))
    return {"year": year, "to": f"{year}-{max(cols.values()):02d}", **notes(rows), **out}


def accumulated_to(cell: str, year: int) -> int:
    """The last month of an «Acumulado Enero-Octubre» header (10); «Acumulado Enero», a January edition's, is 1."""
    m = ACCUMULATED.search(cell)
    last = fold(m[2] or m[1])
    if fold(m[1]) != MONTHS[0] or last not in MONTHS:
        raise ValueError(f"MITES huelgas {year}: «{cell}» is not January to a month")
    return MONTHS.index(last) + 1


def parse_accumulated(rows: list[list[str | None]]) -> dict:
    """A sheet with the year's accumulated days and the Ministry's days per 1,000 affiliates by community and province
    (HUE-SS-5) → parse_months' fields plus `ratio` {code | "ES": float} when the sheet has that column. The columns are
    those of the «Acumulado Enero-…» block, by their header text; the rows, the TOTAL row and the «COMUNIDADES
    AUTÓNOMAS Y PROVINCIAS» block."""
    year = sheet_year(rows)
    head = next((k for k, r in enumerate(rows) for c in r if ACCUMULATED.search(c or "")), None)
    if head is None:
        raise ValueError(f"MITES huelgas {year}: no «Acumulado» column")
    start, cell = next((k, c) for k, c in enumerate(rows[head]) if ACCUMULATED.search(c or ""))
    to = accumulated_to(cell, year)
    heads = rows[head + 1]
    find = lambda text: next((k for k in range(start, len(heads))  # noqa: E731
                              if re.sub(r"\s*\(\d\)$", "", fold(heads[k])) == text), None)
    c_days, c_ratio = find(DAYS_HEAD), find(RATIO_HEAD)
    if c_days is None:
        raise ValueError(f"MITES huelgas {year}: no days column in the accumulated block")
    block = next((k for k, r in enumerate(rows) if r and fold(r[0]) == BLOCK), None)
    total_row = next((r for r in rows[:block] if r and fold(r[0]) == "total"), None) if block is not None else None
    if block is None or total_row is None:
        raise ValueError(f"MITES huelgas {year}: no «COMUNIDADES AUTÓNOMAS Y PROVINCIAS» block or TOTAL row")
    body = []
    for r in rows[block + 1:]:
        if not r or not (r[0] or "").strip():
            break
        body.append(r)
    get = lambda r, k: number(r[k]) if k < len(r) else None  # noqa: E731
    out = _tally([("TOTAL", [get(total_row, c_days)])] + [(r[0], [get(r, c_days)]) for r in body], str(year))
    out = {"year": year, "to": f"{year}-{to:02d}", **notes(rows), **out}
    if c_ratio is None:
        return out
    ratio = {"ES": get(total_row, c_ratio)}
    for r in body:
        kind = resolve(r[0])
        if kind and kind[0] == "province" and kind[1] not in out["blank"]:
            ratio[kind[1]] = get(r, c_ratio)
    if None in ratio.values() or len(ratio) != len(out["provinces"]) + 1:
        raise ValueError(f"MITES huelgas {year}: a ratio is missing")
    return {**out, "ratio": ratio}


def parse_territorial(rows: list[list[str | None]]) -> dict:
    """A sheet of participants and days by community and province, the month's and the year's accumulated, under two
    group headers (HUE-SS-4, «… SEGÚN REPERCUSIÓN TERRITORIAL DE LAS HUELGAS») → parse_months' fields. The days are
    the «Acumulado Enero-…» column under «JORNADAS NO TRABAJADAS» or, in a January edition with only the month's
    column («Enero», 2025), that one; the rows run from TOTAL to the notes."""
    year = sheet_year(rows)
    group = next(((k, j) for k, r in enumerate(rows) for j, c in enumerate(r) if fold(c) == DAYS_HEAD), None)
    if group is None or group[0] + 1 >= len(rows):
        raise ValueError(f"MITES huelgas {year}: no «JORNADAS NO TRABAJADAS» header")
    head, first = group[0] + 1, group[1]
    cells = rows[head][first:]
    c_days = next((first + k for k, c in enumerate(cells) if ACCUMULATED.search(c or "")), None)
    if c_days is not None:
        to = accumulated_to(rows[head][c_days], year)
    elif [fold(c) for c in cells if c] == [MONTHS[0]]:  # a January edition: «Enero» and nothing else
        c_days, to = first + next(k for k, c in enumerate(cells) if c), 1
    else:
        raise ValueError(f"MITES huelgas {year}: no «Acumulado» column under «JORNADAS NO TRABAJADAS»")
    data = []
    for r in rows[head + 1:]:
        name = (r[0] or "").strip() if r else ""
        if name.startswith("("):  # the notes
            break
        if name:
            data.append((name, [number(r[c_days]) if c_days < len(r) else None]))
    out = _tally(data, str(year))
    return {"year": year, "to": f"{year}-{to:02d}", **notes(rows), **out}


def annual_days(rows: list[list[str | None]]) -> dict[str, int]:
    """{province code: days} of the one-province communities in the table by community (HUE-SS-R3): the «Total»
    column under «JORNADAS NO TRABAJADAS». Ceuta and Melilla share a row there and are left out."""
    group = next(((k, j) for k, r in enumerate(rows) for j, c in enumerate(r) if fold(c) == DAYS_HEAD), None)
    if group is None:
        raise ValueError("MITES huelgas: no «JORNADAS NO TRABAJADAS» header in the table by community")
    row = next((k for k in range(group[0] + 1, len(rows)) if any(fold(c) == "total" for c in rows[k][group[1]:])), None)
    if row is None:
        raise ValueError("MITES huelgas: no «Total» column in the table by community")
    col = next(k for k in range(group[1], len(rows[row])) if fold(rows[row][k]) == "total")
    out = {}
    for r in rows[row + 1:]:
        kind = resolve(r[0]) if r and r[0] else None
        if kind and kind[0] == "province" and (v := number(r[col] if col < len(r) else None)) is not None:
            out[kind[1]] = int(round(v))
    return out


def previous_days(rows: list[list[str | None]]) -> dict[str, int]:
    """Spain's days so far in the table by community (HUE-SS-R3) and in the same months of the year before:
    {"total", "days"}, the second the «Total» under «Valores Absolutos» less the «Variaciones absolutas del total sobre
    igual período año anterior», both under «JORNADAS NO TRABAJADAS», in the TOTAL row."""
    group = next(((k, j) for k, r in enumerate(rows) for j, c in enumerate(r) if fold(c) == DAYS_HEAD), None)
    if group is None or group[0] + 2 >= len(rows):
        raise ValueError("MITES huelgas: no «JORNADAS NO TRABAJADAS» header in the table by community")
    (k, j), heads, subs = group, rows[group[0] + 1], rows[group[0] + 2]
    c_change = next((c for c in range(j, len(heads)) if fold(heads[c]).startswith(CHANGE_HEAD)), None)
    c_total = next((c for c in range(j, len(subs)) if fold(subs[c]) == "total"), None)
    total_row = next((r for r in rows[k + 3:] if r and fold(r[0]) == "total"), None)
    get = lambda c: number(total_row[c]) if total_row and c is not None and c < len(total_row) else None  # noqa: E731
    total, change = get(c_total), get(c_change)
    if total is None or change is None:
        raise ValueError("MITES huelgas: no TOTAL days or change on the same period in the table by community")
    return {"total": int(round(total)), "days": int(round(total - change))}


def parse_book(book: dict[str, list[list[str | None]]]) -> dict:
    """An edition: the accumulated sheet with the Ministry's ratio when it has one, else the monthly sheet, else the
    accumulated sheet by territorial effect. A blank one-province community takes its `annual` figure from the table
    by community; a partial edition takes from it Spain's days in the same months of the year before (`previous`)."""
    if (acc := find_sheet(book, RATIO_TITLE, also="provincia")) is not None:
        e = parse_accumulated(acc)
    elif (monthly := find_sheet(book, MONTHLY_TITLE)) is not None:
        e = parse_months(monthly)
    elif (territorial := find_sheet(book, TERRITORIAL_TITLE)) is not None:
        e = parse_territorial(territorial)
    else:
        raise ValueError("MITES huelgas: no sheet of days not worked by province")
    if e["blank"] and (r3 := find_sheet(book, ANNUAL_TITLE)) is not None:
        annual = annual_days(r3)
        e["annual"] = {c: annual[c] for c in e["blank"] if c in annual}
    if not e["to"].endswith("-12") and (r3 := find_sheet(book, ANNUAL_TITLE)) is not None:
        e["previous"] = previous_days(r3)
    return e


def is_workbook(path) -> bool:
    with open(path, "rb") as f:
        return f.read(len(SIGNATURE)) == SIGNATURE


class MitesHuelgas(Source):
    info = SourceInfo(
        id="mites_huelgas",
        title="Strike statistics (Afiliados en Huelgas): days not worked due to strikes by province of contribution",
        publisher="Ministerio de Trabajo y Economía Social",
        homepage=INDEX_URL,
        license=LICENSE,
        description="Days not worked due to strikes by the workers affiliated to the Social Security, by province of "
        "contribution, month by month, general strikes included, from the strike leave the Social Security treasury "
        "(TGSS) records. A strike that covers several provinces counts in each one where it had effect. Workers under "
        "the State's Clases Pasivas scheme are not counted. Each year is taken from its December edition, since every edition revises the months before; the "
        "year under way comes from its latest edition, provisional. Since 2026 the Ministry also publishes the days "
        "not worked per 1,000 affiliates, which the map's own figures are checked against.",
        used_for=["Strikes lens (days not worked per 1,000 employees, year by year)",
                  "Economy advisor: the Strikes section"],
    )

    def fetch(self, force=False):
        cached = self.raw_dir / INDEX_FILE
        before = editions(read(cached), date.today()) if force and cached.exists() else {}
        page = read(self.download(INDEX_URL, INDEX_FILE, force=force, cafile=FNMT_COMPONENTES))
        found = editions(page, date.today())
        for year, ed in found.items():
            url = ed.url
            again = force and refetch(year, ed, before.get(year), max(found))
            path = self.download(url, file_name(url), force=again, expect_binary=True, cafile=FNMT_COMPONENTES)
            if not is_workbook(path):
                self.discard(file_name(url))
                raise ValueError(f"MITES huelgas {year}: {url} is not a workbook (an HTML error page?)")

    def process(self):
        found = editions(read(self.raw_dir / INDEX_FILE), date.today())
        out, files = {}, [INDEX_FILE]
        for year, (url, label) in found.items():
            name = file_name(url)
            path = self.raw_dir / name
            if not path.exists() or not is_workbook(path):
                raise ValueError(f"MITES huelgas {year}: {path} is missing or not a workbook (fetch it again from {url})")
            e = parse_book(sheets(path))
            if e["year"] != year:
                raise ValueError(f"MITES huelgas: {name} is a workbook of {e['year']}, not {year}")
            del e["year"]
            advance = found[year].advance
            e["provisional"] = True if e["provisional"] or advance else None if advance is None else False
            out[str(year)] = {"file": name, "label": label, **e}
            files.append(name)
        return {"vintage": vintage(out), "_files": files, "editions": out}


def read(path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def refetch(year: int, ed: Edition, before: Edition | None, newest: int) -> bool:
    """Whether `fetch --force` downloads an edition again: the newest one, and a December one that the cached or the
    new index calls «Avance» or gives no label (the cached file may be the unfinished one the Ministry has since
    replaced with the final data). The monthly editions never change (the Ministry's note)."""
    if year == newest:
        return True
    return any(e.advance is not False for e in (ed, before) if e is not None)  # every older year is a December one


def vintage(eds: dict) -> str:
    """«avances de diciembre de los años 2019 a 2025 y el avance de octubre de 2026; actualizado el 7 de noviembre de
    2026»: the editions used, in Spanish (texts_es.vintage gives the English). The editions come first and alone in
    their clause, so a share image that keeps only the first clause still names them."""
    full = [int(y) for y, e in eds.items() if e["to"].endswith("-12")]
    last = eds[max(eds)]
    parts = []
    if full:
        parts.append(f"avances de diciembre de los años {full[0]} a {full[-1]}" if len(full) > 1
                     else f"avance de diciembre del año {full[0]}")
    if not last["to"].endswith("-12"):
        parts.append(f"el avance de {month_name(last['to'])}")
    d = date.fromisoformat(last["updated"])
    return f"{' y '.join(parts)}; actualizado el {d.day} de {MONTHS[d.month - 1]} de {d.year}"
