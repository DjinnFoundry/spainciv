"""Price of urban land sold, by province and quarter (Ministerio de Vivienda, Estadística de Precios de Suelo).

The Ministry's land price statistic, published in the Transportes statistics bulletin: from the Registradores' records
of sales of urban land (plots, not buildings), the mean price per m² (table 4, 36400500.xls) and the number of sales
(table 1, 36100500.xls), for Spain, the communities and the provinces, every quarter since 2004. The price is a
stratified estimate by municipality size (MetPrecSuelo.pdf), not the sum of values over the sum of areas, so it is read
as published and never recomputed. A cell of 'n.s.' (not significant; also written 'n.s') or '.' is no figure.

Both workbooks share one layout: row 10 names the year ("Año 2004") every four columns, row 12 the quarters (1º–4º),
the province name is in the second column and the last two columns are the quarterly and year-on-year changes. A
quarter is its position inside its year's block, as a header cell can be blank (2023's fourth quarter in the sales
table); the two tables must have the same quarters. A single-province community (Madrid, Asturias, Navarra, Murcia,
Cantabria, La Rioja, the Balearic Islands) has only its community row. Ceuta and Melilla share one price row with no
figure.

The reuse conditions (Ley 37/2007) ask for the source and the date of its last update: `updated` is the later of the two
workbooks' Last-Modified, kept in the manifest by the download, and the vintage says it.
"""

from __future__ import annotations

import re
from statistics import median

from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xls import sheets
from .aemet_normales import MONTHS
from .provinces import PROVINCES, fold_name

BASE = "https://cdn.transportes.gob.es/estadistica/BoletinOnline2"
PRICE, SALES = "36400500.xls", "36100500.xls"
PAGE = "https://boletinestadistico.transportes.gob.es/2?nivel=2&orden=36000000"
LAST_QUARTERS, MIN_QUARTERS = 4, 3  # price4: the median of the last 4 quarters' prices, if at least 3 have one
NATION = "total nacional"
NO_FIGURE = {"n.s.", "n.s", "."}
CEUTA_MELILLA = ("51", "52")

# The bulletin's names that do not fold to one in provinces.PROVINCES (its whole name or a part around '/').
ALIASES = {
    "guipuzcoa": "20", "vizcaya": "48", "coruna (a)": "15", "palmas (las)": "35", "balears (illes)": "07",
    "asturias (principado de )": "33", "madrid (comunidad de)": "28", "murcia (region de)": "30",
    "navarra (comunidad foral de)": "31", "rioja (la)": "26",
}
NAMES = {**{fold_name(part): code for code, (_, name) in PROVINCES.items() for part in [name, *name.split("/")]},
         **ALIASES}


def province_code(name: str) -> str | None:
    """The INE province code of a row name, or None for a community of several provinces and 'Ceuta y Melilla'."""
    return NAMES.get(fold_name(name.strip()))


def cell(value: str | None) -> float | None:
    return None if value is None or value.strip() in NO_FIGURE or not value.strip() else float(value)


def columns(rows: list[list[str | None]]) -> list[tuple[int, int, int]]:
    """(column, year, quarter) of every quarterly column. The year row starts a block at each "Año YYYY" and the next
    label (a year or a change column) ends it; a column's quarter is its place in the block. A blank quarter header
    counts in every block but the last, which has only the quarters published so far; a header that disagrees with
    its place, a fifth quarter or an earlier year with fewer than four raises."""
    year_row = next(i for i, r in enumerate(rows) if any(c and re.match(r"Año \d{4}", c) for c in r))
    quarter_row = next(i for i in range(year_row + 1, len(rows))
                       if sum(bool(c and re.fullmatch(r"[1-4]º", c.strip())) for c in rows[i]) >= 4)
    years, quarters = rows[year_row], rows[quarter_row]
    width = max(len(years), len(quarters))

    def label(row, col):
        return (row[col] or "").strip() if col < len(row) else ""

    starts = [c for c in range(width) if label(years, c)] + [width]
    blocks = [(int(m.group(1)), c, end) for c, end in zip(starts, starts[1:])
              if (m := re.fullmatch(r"Año (\d{4})", label(years, c)))]
    out = []
    for k, (year, start, end) in enumerate(blocks):
        last = k == len(blocks) - 1
        found = 0
        for col in range(start, end):
            q, place = label(quarters, col), col - start + 1
            if q and (q != f"{place}º" or place > 4):
                raise RuntimeError(f"column {col}: quarter header {q!r} in place {place} of {year}")
            if q or (place <= 4 and not last):
                out.append((col, year, place))
                found += 1
        if found < 4 and not last:
            raise RuntimeError(f"{year} has {found} quarterly columns, not 4")
    return out


def series(rows: list[list[str | None]]) -> tuple[dict[str, dict], dict]:
    """({province code: {(year, quarter): value}}, nation's) of one table."""
    cols = columns(rows)
    out, nation = {}, None
    for r in rows:
        if len(r) < 2 or not r[1]:
            continue
        values = {(y, q): cell(r[c] if c < len(r) else None) for c, y, q in cols}
        if fold_name(r[1].strip()) == NATION:
            nation = values
        elif code := province_code(r[1]):
            out[code] = values
    if nation is None:
        raise RuntimeError("no TOTAL NACIONAL row")
    return out, nation


def summary(price: dict, sales: dict, latest: tuple[int, int]) -> dict:
    """A unit's quarters up to `latest` ([year, quarter, price, sales]), the median price of the last four quarters
    (null with fewer than three prices) and their sales. The median, as one quarter with few sales can jump: Gipuzkoa's
    four quarters to 2026 Q2 are 172.85, 153.28, 160.56 and 726.19 €/m² (the last on 11 sales), a mean of 303.22 and a
    median of 166.71."""
    keys = sorted(k for k in price if k <= latest)
    last = keys[-LAST_QUARTERS:]
    prices = [price[k] for k in last if price[k] is not None]
    return {
        "series": [[y, q, price[(y, q)], sales.get((y, q))] for y, q in keys],
        "price4": round(median(prices), 2) if len(prices) >= MIN_QUARTERS else None,
        "quarters": len(prices),
        "sales4": int(sum(sales.get(k) or 0 for k in last)),
    }


def parse(price_rows: list[list[str | None]], sales_rows: list[list[str | None]]) -> dict:
    prices, nation_price = series(price_rows)
    sales, nation_sales = series(sales_rows)
    if set(nation_price) != set(nation_sales):
        raise RuntimeError(f"{PRICE} and {SALES} have different quarters: "
                           f"{sorted(set(nation_price) ^ set(nation_sales))[:8]}")
    expected = set(PROVINCES) - set(CEUTA_MELILLA)
    if missing := expected - set(prices):
        raise RuntimeError(f"{PRICE}: no row for provinces {sorted(missing)}")
    if missing := expected - set(sales):
        raise RuntimeError(f"{SALES}: no row for provinces {sorted(missing)}")
    latest = max(k for k, v in nation_price.items() if v is not None)
    provinces = {code: summary(prices.get(code, {}), sales.get(code, {}), latest)
                 for code in sorted(expected | set(prices))}
    for code in CEUTA_MELILLA:
        provinces[code] = None  # one shared price row, with no figure
    return {"latest": list(latest), "provinces": dict(sorted(provinces.items())),
            "nation": summary(nation_price, nation_sales, latest)}


class PrecioSuelo(Source):
    info = SourceInfo(
        id="mivau_precio_suelo",
        title="Price of urban land sold, by province and quarter (Ministerio de Vivienda, Estadística de Precios de "
        "Suelo)",
        publisher="Ministerio de Vivienda y Agenda Urbana (Ministerio de Transportes statistics bulletin)",
        homepage=PAGE,
        license="Public-sector information, reuse permitted citing the source and the date of last update "
        "(Ley 37/2007)",
        description="Mean price per m² of the urban land sold each quarter and the number of sales, by province, "
        "estimated from the Registradores' records. Plots sold, not all urban land; no municipal figure is read.",
        used_for=["Prosperity advisor: price of urban land by province"],
    )

    def fetch(self, force=False):
        for name in (PRICE, SALES):
            self.download(f"{BASE}/{name}", name, force=force, expect_binary=True)

    def process(self):
        price, sales = (next(iter(sheets(self.raw_dir / n).values())) for n in (PRICE, SALES))
        data = parse(price, sales)
        y, q = data["latest"]
        manifest = read_manifest(self.id)
        days = [last_modified_day(manifest.get(n, {})) for n in (PRICE, SALES)]
        if None in days:
            raise RuntimeError(f"{self.id}: no Last-Modified in the manifest (fetch {self.id} --force); the licence "
                               "needs the update date")
        updated = max(days)
        day = f"{int(updated[8:])} de {MONTHS[int(updated[5:7]) - 1]} de {updated[:4]}"
        return {"vintage": f"Ministerio de Vivienda, precios de suelo, {q}.º trimestre de {y}, actualizado el {day}",
                "updated": updated, "_files": [PRICE, SALES], **data}
