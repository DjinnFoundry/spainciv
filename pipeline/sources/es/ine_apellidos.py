"""Surnames: INE's «Apellidos y nombres más frecuentes» from the annual population census (DECISIONS E287, F119).

Two workbooks of the Estadística del Padrón Continuo / Censo anual de población on 1 January, updated each May:

* apellidos_mas_frecuentes.xls: Spain's 100 most frequent first surnames (sheet ESPAÑA_100) and the 50 most frequent
  first surnames of each province of residence (PROVINCIAS_RESIDENCIA: `Orden`, then a triple of columns per
  province, surname, count and ‰ of the province's residents). The header row names each province's triple in its
  first column ("44 - TERUEL"); the merged label repeats in the third column, sometimes with another spelling, so
  only the first column is read. PROVINCIAS_NACIMIENTO (by province of birth) is not used: the map is of residents.
* apellidos_frecuencia.xls: every surname borne as first surname by at least 20 people, with the people who bear it
  as first surname, as second surname and as both (`..` where INE publishes no figure). Columns 5 and 6 are hidden
  helpers (copies, 9999999 where the figure is missing) and are ignored.

INE writes surnames in capitals without accents (it keeps Ñ, Ç, the apostrophe and the middle dot of NEL·LO) and counts
particles as part of the surname ("DE LA TORRE" is not "TORRE"). The English workbook (apellidos_mas_frecuentes_en.xls)
is of 1 January 2022 and is not used. Per-province figures for any one surname exist only in INE's interactive
application, which the panel links to (F119).
"""

from __future__ import annotations

import re

from ...core.source import Source, SourceInfo
from ...core.xls import sheets
from .provinces import PROVINCES

BASE = "https://www.ine.es/daco/daco42/nombyapel/"
TOP_FILE, ALL_FILE = "apellidos_mas_frecuentes.xls", "apellidos_frecuencia.xls"
SPAIN_SHEET, PROVINCES_SHEET = "ESPAÑA_100", "PROVINCIAS_RESIDENCIA"
ALL_SHEETS = ("Apellidos >=100", "Apellidos >=20 y <=99")
PAGE = ("https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177009&menu=resultados"
        "&idp=1254735572981")
PER_PROVINCE, SPAIN_TOP = 50, 100
PERMILLE_TOL = 2  # people: a row's count ÷ ‰ may miss its province's population by this much (rounding of the ‰)
NOT_PUBLISHED = ".."
_DATE = re.compile(r"a fecha (\d{2})/(\d{2})/(\d{4})")


def number(cell: str | None, what: str) -> float:
    try:
        return float(cell)
    except (TypeError, ValueError):
        raise ValueError(f"ine_apellidos: {what} is {cell!r}, not a number") from None


def count(cell: str | None, what: str) -> int:
    x = number(cell, what)
    if x != int(x) or x < 0:
        raise ValueError(f"ine_apellidos: {what} is {cell!r}, not a count")
    return int(x)


def name(cell: str | None, what: str) -> str:
    text = " ".join((cell or "").split())
    if not text:
        raise ValueError(f"ine_apellidos: {what} has no surname")
    return text


def vintage(rows: list[list[str | None]]) -> str:
    """The census date a sheet's heading gives ("… a fecha 01/01/2025" → "2025-01-01"); raises without one."""
    for r in rows[:6]:
        for cell in r:
            m = _DATE.search(cell or "")
            if m:
                return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    raise ValueError("ine_apellidos: no «a fecha dd/mm/yyyy» in the sheet's heading")


def data_rows(rows: list[list[str | None]]) -> list[list[str | None]]:
    """The rows whose first cell is a rank (1, 2, …)."""
    out = []
    for r in rows:
        try:
            if r and r[0] is not None and float(r[0]) >= 1:
                out.append(r)
        except ValueError:
            continue
    return out


def ranked(rows: list[list[str | None]], col: int, what: str, n: int) -> list[list]:
    """[[surname, count, ‰]] of the n data rows at columns col…col+2, with counts that never rise."""
    out = []
    for k, r in enumerate(data_rows(rows)[:n]):
        if count(r[0], f"{what} rank") != k + 1:
            raise ValueError(f"ine_apellidos: {what}: rank {r[0]} where {k + 1} was expected")
        cells = (r + [None] * 3)[col:col + 3]
        out.append([name(cells[0], f"{what} row {k + 1}"), count(cells[1], f"{what} row {k + 1} count"),
                    number(cells[2], f"{what} row {k + 1} ‰")])
    if len(out) < n:
        raise ValueError(f"ine_apellidos: {what}: {len(out)} rows, {n} expected")
    if any(b[1] > a[1] for a, b in zip(out, out[1:])):
        raise ValueError(f"ine_apellidos: {what}: counts are not in descending order")
    return out


def population(top: list[list], what: str) -> int:
    """The residents a ranked list's ‰ refer to: count ÷ ‰ of its first (largest, so most precise) row; raises when
    another row's count ÷ ‰ misses it by more than PERMILLE_TOL."""
    pop = round(top[0][1] * 1000 / top[0][2])
    for s, c, pm in top:
        if pm <= 0 or abs(c * 1000 / pm - pop) > PERMILLE_TOL:
            raise ValueError(f"ine_apellidos: {what}: {s} {c} at {pm} ‰ is not of {pop:,} residents")
    return pop


def parse_spain_top(rows: list[list[str | None]]) -> list[list]:
    """ESPAÑA_100: [[surname, count, ‰]] of Spain's SPAIN_TOP most frequent first surnames."""
    return ranked(rows, 1, SPAIN_SHEET, SPAIN_TOP)


def parse_provinces(rows: list[list[str | None]]) -> dict[str, list[list]]:
    """PROVINCIAS_RESIDENCIA: {INE province code: [[surname, count, ‰]] × PER_PROVINCE}. The header row's first cell
    of each triple names the province ("01 - ARABA/ÁLAVA"); raises on a code that is not a province, a province twice,
    or anything other than the 52 provinces."""
    header = next((r for r in rows if r and (r[0] or "").strip() == "Orden"), None)
    if header is None:
        raise ValueError(f"ine_apellidos: {PROVINCES_SHEET}: no «Orden» header row")
    out: dict[str, list[list]] = {}
    for col in range(1, len(header), 3):
        label = (header[col] or "").strip()
        code = label[:2]
        if not label:
            continue
        if code not in PROVINCES or not label[2:].lstrip().startswith("-"):
            raise ValueError(f"ine_apellidos: {PROVINCES_SHEET}: column {col} is {label!r}, not a province")
        if code in out:
            raise ValueError(f"ine_apellidos: {PROVINCES_SHEET}: province {code} twice")
        out[code] = ranked(rows, col, f"{PROVINCES_SHEET} {code}", PER_PROVINCE)
    if set(out) != set(PROVINCES):
        raise ValueError(f"ine_apellidos: {PROVINCES_SHEET}: {len(out)} provinces, missing "
                         f"{sorted(set(PROVINCES) - set(out))}")
    return dict(sorted(out.items()))


def optional(cell: str | None, what: str) -> int | None:
    return None if (cell or "").strip() == NOT_PUBLISHED else count(cell, what)


def parse_all(book: dict[str, list[list[str | None]]]) -> list[list]:
    """Both sheets of apellidos_frecuencia.xls, in INE's order: [[surname, first, second, both]], second and both None
    where INE writes `..`. Raises on a missing sheet, a gap in the ranks or a surname twice."""
    out, seen = [], set()
    for sheet in ALL_SHEETS:
        if sheet not in book:
            raise ValueError(f"ine_apellidos: {ALL_FILE} lacks the sheet {sheet!r}")
        for r in data_rows(book[sheet]):
            what = f"{sheet} row {r[0]}"
            if count(r[0], what) != len(out) + 1:
                raise ValueError(f"ine_apellidos: {what}: rank {r[0]} where {len(out) + 1} was expected")
            s = name(r[1], what)
            if s in seen:
                raise ValueError(f"ine_apellidos: {s} twice in {ALL_FILE}")
            seen.add(s)
            out.append([s, count(r[2], what), optional(r[3], what), optional(r[4], what)])
    return out


def combine(top_book: dict, all_book: dict) -> dict:
    """The interim from both workbooks' sheets; raises when the two are of different dates, the provinces do not add up
    to Spain, or a province's surname is missing from the national list."""
    for sheet in (SPAIN_SHEET, PROVINCES_SHEET):
        if sheet not in top_book:
            raise ValueError(f"ine_apellidos: {TOP_FILE} lacks the sheet {sheet!r}")
    date = vintage(top_book[SPAIN_SHEET])
    dates = {vintage(top_book[PROVINCES_SHEET]), *(vintage(all_book[s]) for s in ALL_SHEETS if s in all_book)}
    if dates != {date}:
        raise ValueError(f"ine_apellidos: the workbooks are of different dates: {sorted(dates | {date})}")
    spain_top = parse_spain_top(top_book[SPAIN_SHEET])
    provinces = {code: {"population": population(top, f"province {code}"), "top": top}
                 for code, top in parse_provinces(top_book[PROVINCES_SHEET]).items()}
    spain_pop = population(spain_top, "Spain")
    added = sum(p["population"] for p in provinces.values())
    if abs(added - spain_pop) > PERMILLE_TOL * len(provinces):
        raise ValueError(f"ine_apellidos: the provinces add up to {added:,} residents, Spain {spain_pop:,}")
    every = parse_all(all_book)
    known = {r[0]: r[1] for r in every}
    missing = sorted({s for p in provinces.values() for s, _, _ in p["top"] if s not in known})
    if missing:
        raise ValueError(f"ine_apellidos: province surnames not in {ALL_FILE}: {missing[:10]}")
    off = [s for s, c, _ in spain_top if known.get(s) != c]
    if off:
        raise ValueError(f"ine_apellidos: Spain's top surnames with another count in {ALL_FILE}: {off[:10]}")
    return {"date": date, "population": spain_pop, "provinces": provinces, "spain_top": spain_top, "all": every}


class IneApellidos(Source):
    info = SourceInfo(
        id="ine_apellidos",
        title="Apellidos y nombres más frecuentes: the most frequent first surnames of Spain and of each province of "
        "residence, and every surname of 20 people or more",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE,
        license="CC BY 4.0 (INE legal notice): cite «Elaboración propia con datos extraídos del sitio web del INE: "
        "www.ine.es» and the date of the data; INE does not endorse this map",
        description="From the annual population census on 1 January: Spain's 100 most frequent first surnames, the 50 "
        "most frequent of each province of residence with their count and ‰ of the province's residents, and every "
        "surname borne as first surname by at least 20 people, with how many bear it as first, as second and as both "
        "surnames. INE writes surnames in capitals without accents and counts particles as part of them.",
        used_for=["Most common surname lens", "«Everyone here is a García» lens", "Ten surnames lens",
                  "Your surname lens and the surnames panel", "Daily game: the province's most characteristic surname"],
    )

    def files(self) -> list[str]:
        return [TOP_FILE, ALL_FILE]

    def fetch(self, force=False):
        for f in self.files():
            self.download(BASE + f, f, force=force, expect_binary=True)

    def process(self):
        data = combine(sheets(self.raw_dir / TOP_FILE, {SPAIN_SHEET, PROVINCES_SHEET}),
                       sheets(self.raw_dir / ALL_FILE, set(ALL_SHEETS)))
        day, month, year = data["date"][8:], data["date"][5:7], data["date"][:4]
        print(f"    surnames on {day}/{month}/{year}: {len(data['provinces'])} provinces × {PER_PROVINCE}, "
              f"{len(data['all']):,} surnames of 20 people or more, {data['population']:,} residents")
        return {"vintage": f"INE Apellidos y nombres más frecuentes (Censo anual de población), "
                           f"{int(day)} {_MONTHS[int(month) - 1]} {year}",
                "_files": self.files(), **data}


_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"]
