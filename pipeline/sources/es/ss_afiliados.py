"""Social Security affiliations by municipality on the last day of each month, since January 2006 (Seguridad Social,
«Afiliados por municipio», total by scheme).

* **Index pages**: the monthly workbooks are links `/descarga/es/<id>` whose ids follow no pattern (`Muni1026`,
  `Muni0226R` for revised data, `141280`, `Municipios 032020`), so the source reads the four index pages (2003-2009,
  2010-2016, 2017-2023, 2024 on) and maps each month in the link's title («Descargar documento Octubre 2026») to its
  id. A month with a revised file («… Revisado») takes it. A title it cannot read fails the fetch, except the one typo
  the 2017-2023 page has (TITLE_TYPOS).
* **Workbooks** (`AfiliadosMuni-MM-YYYY.xlsx`, sheet ParaExportar, Hoja1 in March 2026): `FECHA DE DATOS: OCTUBRE DE
  2026` on row 1 (some months add a note mark, «(**)»), then a header whose scheme columns change over the years
  (2006: GENERAL, AGRARIO…; 2026: Reg. General(1)…), so the TOTAL column is read by its header. One row per
  municipality (`28079 MADRID`), and per province a row of affiliations with no municipality (`NO DISTRIBUIDOS (*)`,
  earlier `SIN DISTRIBUCIÓN (*)`: non-professional carers) and the province's total (`PROVINCIAL`); a last `NACIONAL`
  row. From January 2011 to May 2012 the files also list one population entity of Badajoz under its nine-digit code
  (060150013), which the builder adds back to Badajoz (municipios_cambios.csv).
* **Hidden cells**: a figure under 5 is ` <5`, and a total that adds one up is written `>=N` (`>N` in 2019 and 2020),
  the least it can be. Such a total is kept as N with its flag in `lower_bound`; a `<5` total, or a bare `>` (2020), is
  null with its flag in `suppressed`.
* **Provinces and Spain** are the sums of their municipalities' totals (lower bounds included), the figure the map's
  hexes add up. The PROVINCIAL rows do not always equal their municipalities plus the unassigned ones (Ceuta and
  Melilla are off by one to a few hundred in many months), so they only bound the sum: a province whose municipalities
  add up to more than its PROVINCIAL row fails. `published` keeps the NACIONAL row (DECISIONS E136).
"""

from __future__ import annotations

import html
import re
import urllib.parse
import zipfile

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .aemet_normales import MONTHS
from .provinces import PROVINCES
from .sepe_paro import month_name

BASE = "https://www.seg-social.es"
_STATS = BASE + "/wps/portal/wss/internet/EstadisticasPresupuestosEstudios/Estadisticas/"
_HISTORY = _STATS + "EST8/EST167/5b11b695-cf1c-4abe-8a12-ecd2d0d15271/2683/"
INDEX_PAGES = {
    "indice_2003_2009.html": _HISTORY + "2684",
    "indice_2010_2016.html": _HISTORY + "3460",
    "indice_2017_2023.html": _HISTORY + "0985c546-dd0e-491b-b5e3-4e5e621c69b8",
    "indice_reciente.html": _STATS + "EST8/EST10/EST305/c43ad8ea-fe79-4329-ac8e-e5758f3c4d7a/6609c55f-65e4-4e64-b1ab-8917fce27a84",
}
SERIES_FROM = "2006-01"  # the map's series starts with SEPE's (sepe_paro.SERIES_FROM)
SHEET = "ParaExportar"
LINK = re.compile(r'href="/descarga/es/([^"]+)"[^>]*?title="Descargar documento ([^"]*?)\. El documento')
TITLE = re.compile(r"(?:\d{1,2} )?(%s) (\d{4})( Revisado)?" % "|".join(m.capitalize() for m in MONTHS))
TITLE_TYPOS = {"Marzo 20108": "Marzo 2018"}  # as the 2017-2023 page writes it (between Abril and Febrero 2018)
UNASSIGNED = ("NO DISTRIBUIDOS (*)", "SIN DISTRIBUCIÓN (*)")
LICENSE = ("datos.gob.es general conditions (Seguridad Social reuse page): commercial and non-commercial reuse, citing "
           "«Origen de los datos: Seguridad Social» and the date of the last update, without implying endorsement")


def index_links(page: str) -> dict[str, tuple[str, bool]]:
    """An index page → {month 'YYYY-MM': (download id, revised)}, a revised file over the first one. A link whose
    title is not a month fails."""
    out: dict[str, tuple[str, bool]] = {}
    for ident, title in LINK.findall(page):
        title = html.unescape(title).strip()
        m = TITLE.fullmatch(TITLE_TYPOS.get(title, title))
        if not m:
            raise ValueError(f"Seguridad Social: cannot read the month of «{title}» ({ident})")
        month = f"{m[2]}-{MONTHS.index(m[1].lower()) + 1:02d}"
        revised = bool(m[3])
        if month in out and out[month][1] == revised:
            raise ValueError(f"Seguridad Social: two links for {month}")
        if month not in out or revised:
            out[month] = (html.unescape(ident), revised)
    return out


def file_name(ident: str) -> str:
    return "muni_" + re.sub(r"[^A-Za-z0-9]+", "_", ident) + ".xlsx"


def total(text: str | None) -> tuple[int | None, bool, bool]:
    """A TOTAL cell → (value, lower bound, suppressed): '805' → (805, False, False); '>=1.014' → (1014, True, False);
    '>712' (how 2019 and 2020 write it) → (712, True, False); ' <5', and a bare '>' (March to September 2020, the
    total of cells all under 5) → (None, False, True)."""
    t = (text or "").strip()
    if t in ("<5", ">"):
        return None, False, True
    bound = t.startswith(">")
    t = t.lstrip(">=").strip() if bound else t
    if not re.fullmatch(r"\d+(\.\d{3})*", t):
        raise ValueError(f"Seguridad Social: {text!r} is not a total")
    return int(t.replace(".", "")), bound, False


def month_sheet(book: dict[str, list[list[str | None]]]) -> list[list[str | None]]:
    """The workbook's data sheet: ParaExportar, or its only sheet (March 2026 calls it Hoja1)."""
    if SHEET in book:
        return book[SHEET]
    if len(book) == 1:
        return next(iter(book.values()))
    raise ValueError(f"Seguridad Social: no {SHEET} sheet among {sorted(book)}")


def parse(rows: list[list[str | None]], month: str) -> dict:
    """One month's sheet → {municipalities: {code: (total, lower bound, suppressed)}, provinces: {code: Σ of its
    municipalities' totals}, nation: the same for Spain, published: the NACIONAL row}. A municipality code is the
    INE's five digits, or nine for the one population entity the 2011 files list on its own (060150013, inside
    Badajoz). Each province's municipalities may not add up to more than its PROVINCIAL row."""
    stamp = (rows[0][0] or "") if rows and rows[0] else ""
    want = f"FECHA DE DATOS: {month_name(month).upper()}"
    if not re.sub(r"\s+", " ", stamp.strip().upper()).startswith(want):  # a few add a note mark: «(**)», «(3)»
        raise ValueError(f"Seguridad Social {month}: the sheet says {stamp!r}")
    head = next((k for k, r in enumerate(rows[:10]) if r and "MUNICIPIO" in [(c or "").strip() for c in r]), None)
    if head is None:
        raise ValueError(f"Seguridad Social {month}: no header row")
    cols = [(c or "").strip().upper() for c in rows[head]]
    if cols.count("TOTAL") != 1:
        raise ValueError(f"Seguridad Social {month}: TOTAL columns {cols}")
    c_prov, c_muni, c_total = cols.index("PROVINCIA"), cols.index("MUNICIPIO"), cols.index("TOTAL")
    munis: dict[str, tuple[int | None, bool, bool]] = {}
    provincial: dict[str, int] = {}
    nation = None
    for r in rows[head + 1:]:
        if len(r) <= c_total or r[c_total] is None:
            continue
        prov, muni = (r[c_prov] or "").strip(), (r[c_muni] or "").strip()
        if prov == "NACIONAL":
            nation = total(r[c_total])[0]
        elif m := re.fullmatch(r"(\d{5}|\d{9}) .+", muni):  # its province from the code: April-July 2011 write «7 BADAJOZ»
            if m[1] in munis:
                raise ValueError(f"Seguridad Social {month}: two rows for {m[1]}")
            if m[1][:2] not in PROVINCES:
                raise ValueError(f"Seguridad Social {month}: unknown province in {muni!r}")
            munis[m[1]] = total(r[c_total])
        elif prov[:2] not in PROVINCES or prov[2:3] != " ":
            raise ValueError(f"Seguridad Social {month}: unknown province {prov!r}")
        elif muni == "PROVINCIAL":  # December 2012 repeats Melilla's November row below its own: the larger bounds
            provincial[prov[:2]] = max(provincial.get(prov[:2], 0), total(r[c_total])[0])
        elif muni not in UNASSIGNED:
            raise ValueError(f"Seguridad Social {month}: unknown row {r[:3]}")
    if nation is None or set(provincial) != set(PROVINCES):
        raise ValueError(f"Seguridad Social {month}: no NACIONAL row or provinces missing")
    provinces = {c: sum(v for code, (v, _, _) in munis.items() if code[:2] == c and v is not None) for c in PROVINCES}
    over = [f"{c}: {n} > {provincial[c]}" for c, n in provinces.items() if n > provincial[c]]
    if over:
        raise ValueError(f"Seguridad Social {month}: municipal figures above the province's ({', '.join(over)})")
    return {"municipalities": munis, "provinces": provinces, "nation": sum(provinces.values()), "published": nation}


class SsAfiliadosMunicipios(Source):
    info = SourceInfo(
        id="ss_afiliados_municipios",
        title="Social Security affiliations by municipality on the last day of each month, total of all schemes",
        publisher="Tesorería General de la Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones)",
        homepage=INDEX_PAGES["indice_reciente.html"],
        license=LICENSE,
        description="Affiliations to the Social Security on the last day of each month, by municipality, all schemes "
        "added up, from January 2006. Employees count in the municipality of their employer's contribution account "
        "and the self-employed where they live, so towns with head offices or industrial estates have more "
        "affiliations than residents. They are affiliations, not people: someone with two jobs counts twice. A figure "
        "under 5 is published as «<5» and a total that includes one as «>=N», the least it can be, which the map "
        "takes. Each province's figure is its total less the affiliations with no municipality (non-professional "
        "carers).",
        used_for=["Affiliations lens (per 100 residents aged 15–64, month by month)"],
    )

    def links(self) -> dict[str, tuple[str, bool]]:
        out: dict[str, tuple[str, bool]] = {}
        for name in INDEX_PAGES:
            for month, link in index_links((self.raw_dir / name).read_text(encoding="utf-8", errors="replace")).items():
                if month in out and out[month] != link:
                    raise ValueError(f"Seguridad Social: {month} on two index pages")
                out[month] = link
        return {m: v for m, v in sorted(out.items()) if m >= SERIES_FROM}

    def fetch(self, force=False):
        for name, url in INDEX_PAGES.items():  # small pages; --force reads the newest month
            self.download(url, name, force=force)
        for month, (ident, _) in self.links().items():  # a file per download id: a revision is a new file
            url, name = f"{BASE}/descarga/es/{urllib.parse.quote(ident)}", file_name(ident)
            if not zipfile.is_zipfile(self.download(url, name, expect_binary=True)):
                self.discard(name)  # a download cut short (it happened once, December 2009): once more
                if not zipfile.is_zipfile(self.download(url, name, expect_binary=True)):
                    raise ValueError(f"Seguridad Social {month}: {url} is not a workbook")

    def process(self):
        links = self.links()
        months = list(links)
        y0, m0 = int(SERIES_FROM[:4]), int(SERIES_FROM[5:])
        expected, (y, m) = [], (y0, m0)
        while f"{y}-{m:02d}" <= months[-1]:
            expected.append(f"{y}-{m:02d}")
            y, m = (y, m + 1) if m < 12 else (y + 1, 1)
        if months != expected:
            raise ValueError(f"Seguridad Social: months missing {sorted(set(expected) - set(months))[:6]}")
        parsed = [parse(month_sheet(sheets(self.raw_dir / file_name(links[mo][0]))), mo) for mo in months]
        codes = sorted({c for p in parsed for c in p["municipalities"]})
        cell = lambda p, c, k: p["municipalities"].get(c, (None, False, False))[k]  # noqa: E731
        bounds = {c: [cell(p, c, 1) for p in parsed] for c in codes}
        hidden = {c: [cell(p, c, 2) for p in parsed] for c in codes}
        return {
            "vintage": f"Seguridad Social, Afiliados por municipio, {month_name(months[0])}–{month_name(months[-1])}",
            "_files": list(INDEX_PAGES) + [file_name(links[mo][0]) for mo in months],
            "months": months,
            "revised": [mo for mo in months if links[mo][1]],
            "municipalities": {c: [cell(p, c, 0) for p in parsed] for c in codes},
            "lower_bound": {c: v for c, v in bounds.items() if any(v)},
            "suppressed": {c: v for c, v in hidden.items() if any(v)},
            "provinces": {c: [p["provinces"][c] for p in parsed] for c in PROVINCES},
            "nation": [p["nation"] for p in parsed],
            "published": [p["published"] for p in parsed],  # the NACIONAL row, with the affiliations of no municipality
        }
