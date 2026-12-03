"""Continuity of electricity supply by province and zone: TIEPI and NIEPI (Ministerio para la Transición Ecológica y
el Reto Demográfico, Subdirección General de Energía Eléctrica, GECOS; DECISIONS F242).

* **What it measures** (Orden ECO/797/2002): TIEPI is the installed power's equivalent interruption time, Σ(PIᵢ·Hᵢ) /
  ΣPI over the transformers' installed power in medium voltage (kVA), for cuts longer than three minutes; NIEPI is
  the installed power's equivalent number of interruptions, Σ PIᵢ / ΣPI. Both are measured on the medium-voltage
  network's installed power, not house by house.
* **Zones** (RD 1955/2000 art. 99.4): urbana (U), semiurbana (S), rural concentrada (RC) and rural dispersa (RD), by
  the supplies of each municipality; TOTAL is the province. A province without a zone has no row for it.
* **Causes**: programadas (transporte, distribución) and imprevistos (generación, transporte, terceros, fuerza mayor,
  propias); the last column is the index, their sum within the publisher's rounding.
* **Where**: the CEL application (sedeaplicaciones.minetur.gob.es/eee) the MITECO page links answers 503 with a page
  saying it moved to GECOS. GECOS's public pages answer plain GETs: the select «Anyo» of IndicesAgregados lists the
  years (2003-2021 when this was written); ConsultaIndicesAgregados?Tipo=anual&Anyo=Y&Agr=prov gives each year's two
  tables (`tblDatosTIEPI`, `tblDatosNIEPI`) for every province and zone with all distributors pooled; DescargaDatosIndices
  ?Tipo=tiepi|niepi gives Spain by year and zone. The same page with Agr=ca gives each autonomous community (first
  column «Autonomía», INE's names); build/spain_cortes.py holds its own community pools to those figures. Values are in hours (TIEPI) or interruptions (NIEPI), with a decimal
  comma and a thousands dot; the province names are INE's.
* **Checks** in process(): each table's header must be the expected one (the parser keys on the table ids and the
  header, never on position alone); the province names must be in PROVINCES; every province every year, except the
  gaps in EXPLAINED; the causes add up to the index (CAUSE_TOL); each province's TOTAL row is the MVA-weighted mean
  of its zones (POOL_TOL); Spain's TOTAL row is the MVA-weighted pool of the provinces' TOTAL rows (SPAIN_TOL).
  The «desagregados» report for one province gives slightly different MVA and TIEPI for S and RC (Albacete 2021, RC
  184.181 MVA and 1.885 h against 180.42 and 1.91 here); provincial totals agree, and only agregados is read.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from ...core.source import Source, SourceInfo
from .provinces import COMMUNITIES, PROVINCES

BASE = "https://energia.serviciosmin.gob.es/Gecos/DatosPublicos/"
INDEX_URL = BASE + "IndicesAgregados"
INDEX_FILE = "indices_agregados.html"
YEAR_URL = BASE + "ConsultaIndicesAgregados?Tipo=anual&Anyo={year}&Agr={agr}"
YEAR_FILE = "agregados_{agr}_{year}.html"
# Agr → (the first column's header, name → INE code): provinces and autonomous communities.
AGRS = {"prov": ("Provincia", {name: code for code, (_, name) in PROVINCES.items()}),
        "ca": ("Autonomía", {name: code for code, (name, _) in COMMUNITIES.items()})}
SPAIN_URL = BASE + "DescargaDatosIndices?Tipo={kind}"
SPAIN_FILE = "espana_{kind}.html"
KINDS = ("tiepi", "niepi")
TABLES = {"tiepi": "tblDatosTIEPI", "niepi": "tblDatosNIEPI"}
SPAIN_TABLE = "tblDatosTIEPI"  # Spain's NIEPI file names its one table tblDatosTIEPI too; its header says NIEPI
ZONES = ("U", "S", "RC", "RD", "T")  # the file's TOTAL is T here
CAUSES = ("p_transport", "p_distribution", "i_generation", "i_transport", "i_third", "i_force", "i_own")
# The header row of every table: the first column is Provincia (by year) or Año (Spain), the last TIEPI or NIEPI.
HEADER = ["Zona", "Potencia instalada (MVA)", "Nº Suministros", "Transporte", "Distribución", "Total", "Generación",
          "Transporte", "Terceros", "Fuerza Mayor", "Propias", "Total"]
CAUSE_TOL = 0.035  # the causes add up to the index within this (each cell rounded to 0.01)
POOL_TOL = 0.01  # a province's TOTAL against the MVA-weighted mean of its zones (hours or interruptions)
SPAIN_TOL = 0.01  # Spain's TOTAL against the MVA-weighted pool of the provinces
EXPLAINED = {("51", 2010): "GECOS has no row for Ceuta in 2010"}  # (province, year) without data, and why
PUBLISHER = "MITECO (GECOS)"  # the vintage: the source cited, in words both languages share


class _Tables(HTMLParser):
    """The rows of cell texts of every <table id=…> in a page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: dict[str, list[list[str]]] = {}
        self._table = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._table = dict(attrs).get("id") or f"_{len(self.tables)}"
            self.tables[self._table] = []
        elif tag == "tr" and self._table:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.tables[self._table].append(self._row)
            self._row = None
        elif tag == "table":
            self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def tables(html: str) -> dict[str, list[list[str]]]:
    p = _Tables()
    p.feed(html)
    return p.tables


def number(text: str) -> float | None:
    """'1.791,66' → 1791.66; '' → None."""
    text = text.strip()
    if not text:
        return None
    if not re.fullmatch(r"-?\d{1,3}(\.\d{3})*(,\d+)?|-?\d+(,\d+)?", text):
        raise ValueError(f"not a number: {text!r}")
    return float(text.replace(".", "").replace(",", "."))


def years_offered(html: str) -> list[int]:
    """The years of the select «Anyo» of IndicesAgregados, newest first as the page lists them."""
    m = re.search(r'<select[^>]*\bid="Anyo"[^>]*>(.*?)</select>', html, re.S)
    if not m:
        raise RuntimeError(f"{INDEX_FILE}: no <select id=\"Anyo\"> (has GECOS changed its page?)")
    years = [int(y) for y in re.findall(r"<option[^>]*>\s*(\d{4})\s*</option>", m.group(1))]
    if not years:
        raise RuntimeError(f"{INDEX_FILE}: the select «Anyo» lists no year")
    return years


def rows_of(page: dict[str, list[list[str]]], kind: str, first: str, where: str, tid: str | None = None) -> list[list[str]]:
    """The data rows of the table of `kind` (table id `tid`, TABLES[kind] by default), after checking its header:
    [first, *HEADER, TIEPI|NIEPI]."""
    tid = tid or TABLES[kind]
    if tid not in page:
        raise RuntimeError(f"{where}: no table {tid} (has GECOS changed its page?)")
    rows = page[tid]
    expected = [first, *HEADER, kind.upper()]
    k = next((i for i, r in enumerate(rows) if r == expected), None)
    if k is None:
        raise RuntimeError(f"{where}: table {tid} has no header row {expected}; its rows start {rows[:2]}")
    data = [r for r in rows[k + 1:] if any(r)]
    if bad := [r for r in data if len(r) != len(expected)]:
        raise RuntimeError(f"{where}: {len(bad)} rows of {tid} without {len(expected)} cells, first {bad[0]}")
    return data


def zone_id(text: str, where: str) -> str:
    z = "T" if text == "TOTAL" else text
    if z not in ZONES:
        raise RuntimeError(f"{where}: unknown zone {text!r}")
    return z


def record(row: list[str]) -> dict:
    """{mva, supplies, causes: {…}, total, p_total, i_total} of one row (row[0] the province or the year)."""
    v = [number(c) for c in row[2:]]
    mva, supplies, pt, pd, p_total, ig, it, i3, ifm, iown, i_total, total = v
    return {"mva": mva, "supplies": None if supplies is None else int(supplies),
            "causes": dict(zip(CAUSES, (pt, pd, ig, it, i3, ifm, iown))), "p_total": p_total, "i_total": i_total,
            "total": total}


def merge(tiepi: dict, niepi: dict, where: str) -> dict:
    """One zone's entry of the interim from its TIEPI and NIEPI rows (the same MVA and supplies in both)."""
    if (tiepi["mva"], tiepi["supplies"]) != (niepi["mva"], niepi["supplies"]):
        raise RuntimeError(f"{where}: MVA or supplies differ between the TIEPI and the NIEPI tables")
    return {"mva": tiepi["mva"], "supplies": tiepi["supplies"], "tiepi": tiepi["causes"], "tiepi_total": tiepi["total"],
            "niepi": niepi["causes"], "niepi_total": niepi["total"]}


def by_key_zone(rows: list[list[str]], where: str) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    for r in rows:
        z = zone_id(r[1], where)
        if z in out.setdefault(r[0], {}):
            raise RuntimeError(f"{where}: two rows for {r[0]} {r[1]}")
        out[r[0]][z] = record(r)
    return out


def parse_year(html: str, year: int, agr: str = "prov") -> dict[str, dict[str, dict]]:
    """{ine: {zone: entry}} of one year's page of provinces (agr "prov") or communities ("ca")."""
    where = YEAR_FILE.format(agr=agr, year=year)
    first, code_by_name = AGRS[agr]
    page = tables(html)
    t = by_key_zone(rows_of(page, "tiepi", first, where), where)
    n = by_key_zone(rows_of(page, "niepi", first, where), where)
    if set(t) != set(n) or any(set(t[p]) != set(n[p]) for p in t):
        raise RuntimeError(f"{where}: the TIEPI and NIEPI tables have different rows")
    if unknown := sorted(set(t) - set(code_by_name)):
        raise RuntimeError(f"{where}: names INE does not use: {unknown}")
    return {code_by_name[p]: {z: merge(t[p][z], n[p][z], f"{where} {p} {z}") for z in ZONES if z in t[p]}
            for p in sorted(t, key=lambda p: code_by_name[p])}


def parse_spain(tiepi_html: str, niepi_html: str) -> dict[str, dict[str, dict]]:
    """{year: {zone: entry}} of Spain's two files."""
    def read(html: str, kind: str) -> dict[str, dict[str, dict]]:
        where = SPAIN_FILE.format(kind=kind)
        return by_key_zone(rows_of(tables(html), kind, "Año", where, SPAIN_TABLE), where)
    t, n = read(tiepi_html, "tiepi"), read(niepi_html, "niepi")
    if set(t) != set(n):
        raise RuntimeError("Spain's TIEPI and NIEPI files have different years")
    return {y: {z: merge(t[y][z], n[y][z], f"Spain {y} {z}") for z in ZONES if z in t[y]} for y in sorted(t)}


# --- checks ----------------------------------------------------------------------------------------------------------
def pooled(entries: list[dict], key: str) -> float:
    """The MVA-weighted mean of `key` over entries (the TIEPI and NIEPI definitions pool by installed power)."""
    mva = sum(e["mva"] for e in entries)
    return sum(e["mva"] * e[key] for e in entries) / mva


def check(provinces: dict, spain: dict, years: list[int]) -> list[str]:
    """What is wrong with the parsed data (empty when it passes): the identities of the module docstring."""
    bad = []
    for y in years:
        for code in PROVINCES:
            if str(y) not in provinces.get(code, {}) and (code, y) not in EXPLAINED:
                bad.append(f"{y}: no rows for {PROVINCES[code][1]}")
    for code, by_year in provinces.items():
        for y, zones in by_year.items():
            where = f"{PROVINCES[code][1]} {y}"
            if "T" not in zones:
                bad.append(f"{where}: no TOTAL row")
                continue
            for z, e in zones.items():
                for kind in KINDS:
                    s = sum(e[kind].values())
                    if abs(s - e[f"{kind}_total"]) > CAUSE_TOL:
                        bad.append(f"{where} {z}: the {kind.upper()} causes add up to {s:.3f}, the index is "
                                   f"{e[f'{kind}_total']:.3f}")
            parts = [zones[z] for z in ZONES[:-1] if z in zones]
            for kind in KINDS:
                key = f"{kind}_total"
                if abs(pooled(parts, key) - zones["T"][key]) > POOL_TOL:
                    bad.append(f"{where}: TOTAL {kind.upper()} {zones['T'][key]:.3f} is not the MVA-weighted mean of "
                               f"its zones, {pooled(parts, key):.3f}")
    for y in years:
        nat = spain.get(str(y), {}).get("T")
        if nat is None:
            bad.append(f"{y}: no Spain TOTAL row")
            continue
        totals = [by_year[str(y)]["T"] for by_year in provinces.values() if str(y) in by_year]
        for kind in KINDS:
            key = f"{kind}_total"
            if abs(pooled(totals, key) - nat[key]) > SPAIN_TOL:
                bad.append(f"{y}: Spain's {kind.upper()} {nat[key]:.3f} is not the MVA-weighted pool of the provinces, "
                           f"{pooled(totals, key):.3f}")
    return bad


class MitecoCalidadZonal(Source):
    info = SourceInfo(
        id="miteco_calidad_zonal",
        title="Continuity of electricity supply: TIEPI and NIEPI by province, zone and cause (MITECO, GECOS)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico, Subdirección General de Energía "
        "Eléctrica",
        homepage="https://energia.serviciosmin.gob.es/Gecos/DatosPublicos/CalidadServicio",
        license="Public-sector information offered for free download under the reuse initiative; reuse permitted "
        "citing the source (Ley 37/2007, RD 1495/2011 art. 7; MITECO legal notice). MITECO does not endorse this map",
        description="TIEPI (hours) and NIEPI (interruptions) of each province and zone (urban, semi-urban, rural "
        "clustered, rural scattered) every year since 2003, split by cause (planned: transport, distribution; "
        "unplanned: generation, transport, third parties, force majeure, the distributor's own), with every "
        "distributor pooled, plus Spain by year and zone. Measured on medium-voltage installed power, cuts over "
        "three minutes (Orden ECO/797/2002).",
        used_for=["Power cuts lens", "Energy advisor: power cuts", "Unciv mod: the blackout event"],
    )

    def fetch(self, force=False):
        self.download(INDEX_URL, INDEX_FILE, force=force)
        for y in years_offered((self.raw_dir / INDEX_FILE).read_text(encoding="utf-8")):
            for agr in AGRS:
                self.download(YEAR_URL.format(year=y, agr=agr), YEAR_FILE.format(year=y, agr=agr), force=force)
        for kind in KINDS:
            self.download(SPAIN_URL.format(kind=kind), SPAIN_FILE.format(kind=kind), force=force)

    def process(self):
        read = lambda name: (self.raw_dir / name).read_text(encoding="utf-8")  # noqa: E731
        offered = sorted(years_offered(read(INDEX_FILE)))
        years = [y for y in offered if all((self.raw_dir / YEAR_FILE.format(year=y, agr=a)).exists() for a in AGRS)]
        if missing := sorted(set(offered) - set(years)):
            print(f"    NOTE: GECOS offers {missing}, not fetched yet (run: fetch miteco_calidad_zonal --country es)")
        by_agr: dict[str, dict[str, dict]] = {agr: {} for agr in AGRS}
        for agr, out in by_agr.items():
            for y in years:
                for code, zones in parse_year(read(YEAR_FILE.format(year=y, agr=agr)), y, agr).items():
                    out.setdefault(code, {})[str(y)] = zones
        provinces, communities = by_agr["prov"], by_agr["ca"]
        spain = parse_spain(read(SPAIN_FILE.format(kind="tiepi")), read(SPAIN_FILE.format(kind="niepi")))
        spain = {y: v for y, v in spain.items() if int(y) in years}
        if missing := sorted(set(COMMUNITIES) - set(communities)):
            raise RuntimeError(f"miteco_calidad_zonal: no community figures for {missing}")
        if bad := check(provinces, spain, years):
            raise RuntimeError(f"miteco_calidad_zonal: {len(bad)} checks failed: " + "; ".join(bad[:8]))
        return {"vintage": f"{PUBLISHER}, {years[0]}-{years[-1]}", "years": years, "offered": offered,
                "provinces": dict(sorted(provinces.items())), "spain": spain,
                "communities": {c: {y: {"T": z["T"]} for y, z in by_year.items()} for c, by_year in sorted(communities.items())},
                "_files": [INDEX_FILE, *(YEAR_FILE.format(year=y, agr=a) for a in AGRS for y in years),
                           *(SPAIN_FILE.format(kind=k) for k in KINDS)]}
