"""Dwellings by how much they are used, from their electricity consumption (INE, Population and Housing Census 2021),
for the lenses «Casas vacías» and «Casas de poco uso» (pipeline/build/spain_casas.py; DECISIONS F294, E692-E694).

One predefined census table, tpx 59531 «Viviendas según su intensidad de uso», data updated on the date its page
states («Se han actualizado los datos de la tabla el 22/11/2024»). Each dwelling counted on 1 January 2021 is classed
by the electricity it used in 2020 (tax form 159, the electricity companies' declarations):

* empty («vacía»): no electricity contract, or less than an average home of that municipality would use in 15 days;
* very low use («muy bajo consumo»): from that threshold to 250 kWh;
* sporadic use («uso esporádico»): 251 to 750 kWh, in two halves (251-500, 501-750);
* the rest in eleven bands from 751 kWh to more than 10,000 kWh.

The geography sits in four columns (Spain, community, province, municipality); a row's level is the last one filled.
It lists Spain, the 19 communities, the 52 provinces, the municipalities of more than 1,000 inhabitants and, per
province, one row «PP999 Resto de …» for all its smaller municipalities together. Those labels come truncated («Resto
de Baleares,»), so a rest is read by its code. Every count must add up (`check`): the classes and bands to the total
in each row, the two halves to the sporadic count, the listed municipalities and the rest to their province, the
provinces and the communities each to Spain. A label the reader does not know fails.

The companion table 59532 (consumption percentiles by census district) is not used: INE says the classification
cannot be built for districts.
"""

from __future__ import annotations

import re

from ...core.source import Source, SourceInfo
from .aemet_normales import MONTHS
from .ine import LICENSE, TPX_CSV, number, read_rows, split_geo
from .provinces import COMMUNITIES, PROVINCES
from .tls import FNMT_COMPONENTES

ID = "ine_viviendas_consumo"
TABLE = 59531
HOMEPAGE = f"https://www.ine.es/jaxi/Tabla.htm?tpx={TABLE}&L=0"
CSV_FILE = f"{TABLE}.csv"
PAGE_FILE = f"{TABLE}.htm"
REFERENCE = "2021-01-01"
CONSUMPTION_YEAR = 2020
# The municipality code PP999 is the province's smaller municipalities together. INE lists those «de más de 1.000
# habitantes» and pools the rest; where exactly 1,000 falls it does not say.
REST = "999"
# The study that calls the Lugo and Ourense rates «anómalas» and questions counting a dwelling on a communal contract
# as empty (its point 4); cited by the «Casas vacías» lens and the source's description (DECISIONS E693).
OBSERVATORIO = {
    "publisher": "Observatorio Vasco de la Vivienda",
    "title": "La vivienda vacía en España: el reciente estudio del INE y su comparativa con otras referencias "
             "estadísticas",
    "url": "https://observatoriovivienda.euskadi.eus/contenidos/documentacion/ovv_vv_estado_23/es_def/adjuntos/"
           "INE_vivienda_vacia.pdf",
}
SPAIN = "Total Nacional"

# INE's measures: the counts (key → label) and the median.
COUNTS = {
    "total": "Viviendas totales", "vacias": "Viviendas vacías", "bajo": "Viviendas con bajo consumo",
    "esporadico": "Viviendas de uso esporádico", "esporadico_251_500": "Viviendas de uso esporádico (entre 251 y 500 kwh)",
    "esporadico_501_750": "Viviendas de uso esporádico (entre 501 y 750 kwh)",
}
MEDIAN = "Mediana consumo anual"  # kWh
# The eleven bands above 750 kWh: (label, from, to); the last has no upper end. INE writes "kwh" in lower case.
KWH_BANDS = [(f"Viviendas con consumo entre {a:,} y {b:,} kwh".replace(",", "."), a, b)
             for a, b in [(751, 1000), *((k * 1000 + 1, (k + 1) * 1000) for k in range(1, 10))]] + [
    ("Viviendas con consumo mayor de 10.000 kwh", 10001, None)]
BAND_INDEX = {label: k for k, (label, _, _) in enumerate(KWH_BANDS)}
COUNT_KEY = {label: k for k, label in COUNTS.items()}
UPDATED = re.compile(r"actualizado los datos de la tabla el (\d{2})/(\d{2})/(\d{4})")


def updated(page: str) -> str:
    """The update date the table's page states, ISO ('2024-11-22'); fails when the page does not state it."""
    m = UPDATED.search(page)
    if not m:
        raise RuntimeError(f"{ID}: the table page does not say when its data was updated")
    d, mo, y = m.groups()
    return f"{y}-{mo}-{d}"


def spanish_date(iso: str) -> str:
    """'2024-11-22' → '22 de noviembre de 2024' (texts_es.vintage gives the English)."""
    y, m, d = iso.split("-")
    return f"{int(d)} de {MONTHS[int(m) - 1]} de {y}"


def level(row: list[str]) -> tuple[str, str | None]:
    """(level, code) of a row from its geography columns: the last one filled. Spain has no code."""
    nat, comm, prov, muni = (c.strip() for c in row[:4])
    if muni:
        code = split_geo(muni)[0]
        if not code or len(code) != 5:
            raise ValueError(f"{ID}: municipality without a five-digit code: {muni!r}")
        return ("rest" if code.endswith(REST) else "municipality"), code
    for name, cell, digits in (("province", prov, 2), ("community", comm, 2)):
        if cell:
            code = split_geo(cell)[0]
            if not code or len(code) != digits:
                raise ValueError(f"{ID}: {name} without a code: {cell!r}")
            return name, code
    if nat != SPAIN:
        raise ValueError(f"{ID}: a row with no geography: {row!r}")
    return "spain", None


def empty() -> dict:
    return {**{k: None for k in COUNTS}, "kwh": [None] * len(KWH_BANDS), "mediana_kwh": None}


def read(rows: list[list[str]]) -> dict:
    """{level: {code: counts}} (Spain under the code None) and the municipalities' names, from the table's rows."""
    out: dict[str, dict] = {"spain": {}, "community": {}, "province": {}, "municipality": {}, "rest": {}}
    names: dict[str, str] = {}
    for row in rows:
        if not any(c.strip() for c in row):
            continue
        if len(row) < 6:
            raise ValueError(f"{ID}: short row {row!r}")
        lvl, code = level(row)
        if lvl == "municipality":
            names[code] = split_geo(row[3])[1]
        measure, v = row[4].strip(), number(row[5])
        if v is None:
            raise ValueError(f"{ID}: {code or SPAIN} {measure}: no value")
        rec = out[lvl].setdefault(code, empty())
        if measure in COUNT_KEY:
            rec[COUNT_KEY[measure]] = int(v)
        elif measure in BAND_INDEX:
            rec["kwh"][BAND_INDEX[measure]] = int(v)
        elif measure == MEDIAN:
            rec["mediana_kwh"] = v
        else:
            raise ValueError(f"{ID}: unknown measure {measure!r}")
    for lvl, recs in out.items():
        for code, rec in recs.items():
            gaps = [k for k, v in rec.items() if v is None] + (["kwh"] if None in rec["kwh"] else [])
            if gaps:
                raise ValueError(f"{ID}: {code or SPAIN} lacks {gaps}")
    return {**out, "names": names}


def adds_up(rec: dict) -> bool:
    """The classes and the bands make up the total; the two halves make up sporadic use."""
    return (rec["vacias"] + rec["bajo"] + rec["esporadico"] + sum(rec["kwh"]) == rec["total"]
            and rec["esporadico_251_500"] + rec["esporadico_501_750"] == rec["esporadico"])


def summed(recs) -> dict:
    """The counts of several records added up (not the median)."""
    recs = list(recs)
    return {**{k: sum(r[k] for r in recs) for k in COUNTS}, "kwh": [sum(r["kwh"][i] for r in recs)
                                                                   for i in range(len(KWH_BANDS))]}


def counts_only(rec: dict) -> dict:
    return {k: rec[k] for k in (*COUNTS, "kwh")}


def check(data: dict) -> None:
    """Fails unless every row adds up, every province is its listed municipalities plus its rest, and the provinces and
    the communities each add up to Spain; with exactly 52 provinces and 19 communities."""
    provinces, communities = data["province"], data["community"]
    if sorted(provinces) != sorted(PROVINCES):
        raise RuntimeError(f"{ID}: {len(provinces)} provinces, not the 52 ({sorted(set(PROVINCES) ^ set(provinces))})")
    if sorted(communities) != sorted(COMMUNITIES):
        raise RuntimeError(f"{ID}: {len(communities)} communities, not the 19")
    if len(data["spain"]) != 1:
        raise RuntimeError(f"{ID}: no single row for Spain")
    spain = data["spain"][None]
    for lvl in ("spain", "community", "province", "municipality", "rest"):
        for code, rec in data[lvl].items():
            if not adds_up(rec):
                raise RuntimeError(f"{ID}: {code or SPAIN}: the classes or the bands do not add up to the total")
    for p, rec in provinces.items():
        parts = [r for c, r in data["municipality"].items() if c[:2] == p] + \
                [r for c, r in data["rest"].items() if c[:2] == p]
        if summed(parts) != counts_only(rec):
            raise RuntimeError(f"{ID}: province {p}: its municipalities and its rest do not add up to it")
    for name, recs in (("provinces", provinces), ("communities", communities)):
        if summed(recs.values()) != counts_only(spain):
            raise RuntimeError(f"{ID}: the {name} do not add up to Spain")


def figures(rec: dict) -> dict:
    """A record as the interim keeps it: the counts without the sporadic total (its two halves say it), the bands and
    the median (an int where INE gives a whole number)."""
    med = rec["mediana_kwh"]
    return {**{k: rec[k] for k in COUNTS if k != "esporadico"}, "kwh": rec["kwh"],
            "mediana_kwh": int(med) if float(med).is_integer() else med}


class IneViviendasConsumo(Source):
    info = SourceInfo(
        id=ID,
        title="Population and Housing Census 2021: dwellings by intensity of use from their electricity consumption "
        "(table 59531)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=HOMEPAGE,
        license=LICENSE,
        description="Every dwelling counted on 1 January 2021 classed by the electricity it used in 2020 (tax form 159 "
        "declarations): empty (no electricity contract, or less than an average home of its municipality would use in "
        "15 days), very low use (up to 250 kWh), sporadic use (251 to 750 kWh, in two halves) and eleven bands above "
        "750 kWh, with the median yearly consumption. For Spain, the communities, the provinces, the municipalities of "
        "more than 1,000 inhabitants and, per province, the smaller municipalities together. The lens also cites "
        f"{OBSERVATORIO['publisher']}, «{OBSERVATORIO['title']}» (2023), {OBSERVATORIO['url']}.",
        used_for=["«Casas vacías» lens", "«Casas de poco uso» lens", "Expeditions"],
    )

    def fetch(self, force=False):
        # INE's server sends its certificate without FNMT's intermediate (checked on 4-12-2026)
        self.download(TPX_CSV.format(table=TABLE), CSV_FILE, force=force, cafile=FNMT_COMPONENTES)
        self.download(HOMEPAGE, PAGE_FILE, force=force, cafile=FNMT_COMPONENTES)

    def process(self):
        date = updated((self.raw_dir / PAGE_FILE).read_text(encoding="utf-8", errors="replace"))
        data = read(read_rows(self.raw_dir / CSV_FILE))
        check(data)
        return {
            "vintage": f"INE Censos de Población y Viviendas 2021 (actualizado {spanish_date(date)})",
            "_files": [CSV_FILE, PAGE_FILE],
            "updated": date,
            "reference": REFERENCE,
            "consumption_year": CONSUMPTION_YEAR,
            "kwh_bands": [{"label": label, "from": a, "to": b} for label, a, b in KWH_BANDS],
            "spain": figures(data["spain"][None]),
            "communities": {c: figures(r) for c, r in sorted(data["community"].items())},
            "provinces": {c: figures(r) for c, r in sorted(data["province"].items())},
            "municipalities": {c: {"name": data["names"][c], **figures(r)}
                               for c, r in sorted(data["municipality"].items())},
            "rest_of_province": {c[:2]: figures(r) for c, r in sorted(data["rest"].items())},
        }
