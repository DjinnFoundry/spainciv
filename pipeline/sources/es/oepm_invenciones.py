"""National patent and utility model applications by province and month (Oficina Española de Patentes y Marcas,
«Gráficos de evolución mensual de solicitudes nacionales»; DECISIONS F240, F241, A281).

* **Files**: two monthly workbooks, `Prov_CCAA_Patentes.xlsx` and `Prov_CCAA_ModUtil.xlsx`, each linked from its own
  page of the OEPM's statistics (PAGES). The link is read from the page, never guessed: a guessed or old address
  answers HTTP 410 with an HTML page, so every download must also start with the ZIP signature.
* **Layout**: one sheet per year («2024», «2025», «2026»; the window rolls and keeps three). The title cell holds
  «SOLICITUDES DE PATENTES NACIONALES …» or «SOLICITUDES DE MODELOS DE UTILIDAD …», which says the kind; the year
  under way has the note «Datos provisionales». Two blocks: a header «Provincias | Enero … Diciembre | Totales» over
  the 52 provinces, «No Residentes; No Consta» and TOTAL, and a header «CCAA» over the communities and the same last
  two rows (its months may be written short: «Ene»). Sheets are found by name, blocks and columns by their header
  text, never by position. The months covered are those whose province cells are all filled (January to October in
  the 2026 sheet of November 2026); a month must be filled in every province row or in none. A year sheet with no
  month filled yet (the next year's, added before January's data) is skipped and listed in the interim's `skipped`.
* **Counting rule** (the OEPM's annual report, annex E.1.1): an application counts in the province of its first
  applicant's domicile. The OEPM route includes PCT applications in their national phase.
* **Identities**: each row's months add up to its Totales; the provinces and «No Residentes; No Consta» add up to
  TOTAL month by month; each community is the sum of its provinces; both blocks give the same TOTAL; each province
  appears exactly once and no row with figures has an unknown name. One exception (ERRATUM): a TOTAL cell of the
  province block that disagrees with its provinces is replaced with their sum when the community block's TOTAL for
  that month and the row's own Totales both agree with that sum; the interim records it in `errata`. (The utility
  models' 2026 sheet of November 2026 prints 186 in August's TOTAL; its provinces, its community block and its
  Totales of 2.466 all say 189.) Anything else that does not add up fails.
* **Editions** (A281): each download whose SHA-256 is new is copied to `archive/<stem>-<Last-Modified>.xlsx`, so a
  year that drops out of the rolling window stays readable. `process` reads every archived edition and takes each
  year from the newest edition that has it; the OEPM revises earlier figures (2024's utility models: 2.704 in the
  monthly report of the time, 2.705 in the workbook).
* **Licence**: RD 1495/2011 (Ley 37/2007): reuse is free, commercial or not, citing the source, not distorting the
  meaning and giving the date of the last update, which is the edition's Last-Modified (`updated`).
"""

from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

from ...core.fetch import adopt, last_modified_day, read_manifest, sha256_of
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .aemet_normales import MONTHS
from .mites_huelgas import ALIAS, fold
from .provinces import COMMUNITIES, PROVINCES

SITE = "https://oepm.es"
STATS = SITE + "/es/sobre-OEPM/estadisticas/graficos-evolucion-mensual-de-solicitudes-nacionales/"
KINDS = ("patentes", "modelos_utilidad")
PAGES = {  # kind → (its page, the cached page's file name)
    "patentes": (STATS + "graficos-de-evolucion-de-patentes/", "patentes.html"),
    "modelos_utilidad": (STATS + "graficos-de-evolucion-de-modelos-de-utilidad/", "modelos_utilidad.html"),
}
REPORT_URL = SITE + "/es/sobre-OEPM/estadisticas/estadisticas-de-propiedad-industrial/la-oepm-en-cifras/"
REUSE_URL = "https://www.oepm.es/es/proteccion-de-datos/"
LINK = re.compile(r'href="([^"]*/Prov_CCAA_[A-Za-z]+\.xlsx)"')
ZIP = b"PK\x03\x04"
ARCHIVE = "archive"
EDITION = re.compile(r"^(Prov_CCAA_[A-Za-z]+)-(\d{4}-\d{2}-\d{2})(?:-(\d+))?\.xlsx$")
TITLES = {"patentes": "solicitudes de patentes", "modelos_utilidad": "solicitudes de modelos de utilidad"}
PROVINCE_HEAD, COMMUNITY_HEAD, TOTALS_HEAD = "provincias", "ccaa", "totales"
NON_RESIDENT = "no residentes"  # «No Residentes; No Consta»
PROVISIONAL = "datos provisionales"
YEAR_SHEET = re.compile(r"\d{4}")

# The communities as the workbooks write them, folded, to the codes of provinces.COMMUNITIES; the INE names too.
COMMUNITY_ALIAS = {
    **{fold(n): c for c, (n, _) in COMMUNITIES.items()},
    "andalucia": "01", "aragon": "02", "asturias": "03", "baleares": "04", "illes balears": "04", "canarias": "05",
    "cantabria": "06", "castilla leon": "07", "castilla y leon": "07", "castilla la mancha": "08",
    "castilla-la mancha": "08", "cataluna": "09", "comunidad valenciana": "10", "comunitat valenciana": "10",
    "extremadura": "11", "galicia": "12", "madrid": "13", "murcia": "14", "navarra": "15", "pais vasco": "16",
    "la rioja": "17", "ceuta": "18", "melilla": "19",
}
if set(COMMUNITY_ALIAS.values()) != set(COMMUNITIES):
    raise AssertionError("COMMUNITY_ALIAS must name every community")
LICENSE = ("Real Decreto 1495/2011 (Ley 37/2007), the OEPM's reuse notice: free reuse, commercial or not, citing the "
           "source, without distorting the meaning of the data and giving the date of their last update")


def month_of(cell: str | None) -> int | None:
    """A month header («Enero», «Ene») → 1-12; None for any other cell."""
    f = fold(cell)
    for k, m in enumerate(MONTHS):
        if f == m or (len(f) == 3 and m.startswith(f)):
            return k + 1
    return None


def number(cell: str | None) -> int | None:
    t = (cell or "").strip()
    if not t:
        return None
    v = float(t)
    if v != int(v) or v < 0:
        raise ValueError(f"OEPM: «{t}» is not a count")
    return int(v)


def links(page: str) -> list[str]:
    """The workbook links of an evolution page, absolute and without repeats, in page order."""
    out = []
    for m in LINK.finditer(page):
        url = m[1] if m[1].startswith("http") else SITE + m[1]
        if url not in out:
            out.append(url)
    return out


def workbook_link(page: str, kind: str) -> str:
    """The one Prov_CCAA_*.xlsx link of a kind's page; an error when there is none or more than one."""
    found = links(page)
    if len(found) != 1:
        raise ValueError(f"OEPM {kind}: {len(found)} Prov_CCAA_*.xlsx links on {PAGES[kind][0]} ({found}); the page "
                         "has changed")
    return found[0]


def is_workbook(path: Path) -> bool:
    with open(path, "rb") as f:
        return f.read(len(ZIP)) == ZIP


def kind_of(rows: list[list[str | None]]) -> str:
    """The sheet's kind by its title («SOLICITUDES DE PATENTES NACIONALES …»)."""
    for r in rows[:9]:
        for c in r:
            for kind, title in TITLES.items():
                if fold(c).startswith(title):
                    return kind
    raise ValueError("OEPM: no «SOLICITUDES DE PATENTES / MODELOS DE UTILIDAD» title")


def is_provisional(rows: list[list[str | None]]) -> bool:
    return any(fold(c) == PROVISIONAL for r in rows[:9] for c in r)


def header(rows: list[list[str | None]], head: str) -> tuple[int, int, dict[int, int], int]:
    """(row, name column, {column: month}, Totales column) of the block whose header has `head`."""
    for k, r in enumerate(rows):
        names = [j for j, c in enumerate(r) if fold(c) == head]
        if not names:
            continue
        cols = {j: m for j, c in enumerate(r) if (m := month_of(c))}
        totals = [j for j, c in enumerate(r) if fold(c) == TOTALS_HEAD]
        if sorted(cols.values()) != list(range(1, 13)) or len(totals) != 1:
            raise ValueError(f"OEPM: the «{head}» header has months {sorted(cols.values())} and {len(totals)} Totales")
        return k, names[0], cols, totals[0]
    raise ValueError(f"OEPM: no «{head}» header")


def block(rows, head: str, what: str) -> list[tuple[str, list[int | None], int | None]]:
    """The rows of a block, from its header to its TOTAL row included: [(name, 12 months, Totales)]."""
    k, name_col, cols, totals_col = header(rows, head)
    out = []
    for r in rows[k + 1:]:
        cell = lambda j: r[j] if j < len(r) else None  # noqa: E731
        name = (cell(name_col) or "").strip()
        if not name:
            if any(number(cell(j)) is not None for j in cols):
                raise ValueError(f"OEPM {what}: a row with figures and no name")
            continue
        months = [None] * 12
        for j, m in cols.items():
            months[m - 1] = number(cell(j))
        out.append((name, months, number(cell(totals_col))))
        if fold(name) == "total":
            return out
    raise ValueError(f"OEPM {what}: the «{head}» block has no TOTAL row")


def covered(provinces: dict[str, list[int | None]], what: str) -> int:
    """How many months, from January, the province rows fill: a month filled in some rows and not in others, or a gap,
    fails."""
    filled = []
    for m in range(12):
        cells = [v[m] is not None for v in provinces.values()]
        if any(cells) and not all(cells):
            raise ValueError(f"OEPM {what}: month {m + 1} is filled in only some provinces")
        filled.append(all(cells))
    n = sum(filled)
    if filled != [True] * n + [False] * (12 - n) or n == 0:
        raise ValueError(f"OEPM {what}: the months filled are not January to a month ({filled})")
    return n


def parse_sheet(rows: list[list[str | None]], what: str) -> dict:
    """A year's sheet → {kind, provisional, months, provinces: {code: [12]}, non_resident: [12], total: [12], errata},
    the months after the last one covered as null, with every identity checked (see the module's docstring)."""
    kind = kind_of(rows)
    what = f"{kind} {what}"
    provinces: dict[str, list[int | None]] = {}
    non_resident = total = None
    total_sum = None
    for name, months, totals in block(rows, PROVINCE_HEAD, what):
        f = fold(name)
        if f == "total":
            total, total_sum = months, totals
        elif f.startswith(NON_RESIDENT):
            if non_resident is not None:
                raise ValueError(f"OEPM {what}: two «No Residentes» rows")
            non_resident = (months, totals)
        elif f in ALIAS:
            code = ALIAS[f]
            if code in provinces:
                raise ValueError(f"OEPM {what}: province {code} twice («{name}»)")
            provinces[code] = months
            if sum(v or 0 for v in months) != totals:
                raise ValueError(f"OEPM {what}: {name}'s months add up to {sum(v or 0 for v in months)}, its Totales {totals}")
        else:
            raise ValueError(f"OEPM {what}: unknown row «{name}»")
    if missing := sorted(set(PROVINCES) - set(provinces)):
        raise ValueError(f"OEPM {what}: provinces missing {missing}")
    if non_resident is None:
        raise ValueError(f"OEPM {what}: no «No Residentes; No Consta» row")
    n = covered(provinces, what)
    nr, nr_totals = non_resident
    if any(v is None for v in nr[:n]) or sum(nr[:n]) != nr_totals:
        raise ValueError(f"OEPM {what}: the «No Residentes» row does not add up to its Totales")
    communities: dict[str, list[int | None]] = {}
    comm_nr = comm_total = None
    for name, months, totals in block(rows, COMMUNITY_HEAD, what):
        f = fold(name)
        if any(v is None for v in months[:n]) or sum(months[:n]) != totals or any(v for v in months[n:]):
            raise ValueError(f"OEPM {what}: the community row «{name}» does not add up to its Totales over months 1-{n}")
        if f == "total":
            comm_total = months
        elif f.startswith(NON_RESIDENT):
            comm_nr = months
        elif f in COMMUNITY_ALIAS:
            code = COMMUNITY_ALIAS[f]
            if code in communities:
                raise ValueError(f"OEPM {what}: community {code} twice («{name}»)")
            communities[code] = months
        else:
            raise ValueError(f"OEPM {what}: unknown community row «{name}»")
    if set(communities) != set(COMMUNITIES) or comm_nr is None:
        raise ValueError(f"OEPM {what}: communities {sorted(set(COMMUNITIES) ^ set(communities))} missing or no "
                         "«No Residentes» row in the community block")
    errata = []
    for m in range(n):
        s = sum(provinces[c][m] for c in provinces) + nr[m]
        for code, (_, provs) in COMMUNITIES.items():
            if communities[code][m] != (p := sum(provinces[c][m] for c in provs)):
                raise ValueError(f"OEPM {what}: community {code} has {communities[code][m]} in month {m + 1}, its "
                                 f"provinces {p}")
        if comm_nr[m] != nr[m]:
            raise ValueError(f"OEPM {what}: «No Residentes» differs between the blocks in month {m + 1}")
        if comm_total[m] != s:
            raise ValueError(f"OEPM {what}: the community block's TOTAL is {comm_total[m]} in month {m + 1}, the "
                             f"rows add up to {s}")
        if total[m] != s:
            errata.append({"month": m + 1, "published": total[m], "used": s})
    fixed = [comm_total[m] for m in range(n)]
    if any(v for v in total[n:]) or sum(fixed) != total_sum:
        raise ValueError(f"OEPM {what}: the TOTAL row does not add up to its Totales ({total_sum})")
    if len(errata) > 1:  # ERRATUM covers one cell; more is a layout or data change to look at
        raise ValueError(f"OEPM {what}: TOTAL differs from its provinces in {len(errata)} months {errata}")
    pad = lambda v: list(v[:n]) + [None] * (12 - n)  # noqa: E731
    return {"kind": kind, "provisional": is_provisional(rows), "months": n,
            "provinces": {c: pad(provinces[c]) for c in sorted(provinces)}, "non_resident": pad(nr),
            "total": pad(fixed), **({"errata": errata} if errata else {})}


def is_blank(rows: list[list[str | None]], what: str) -> bool:
    """A year sheet the OEPM has added before any month is filled: every month cell of the province block blank and
    every Totales blank or 0."""
    return all(all(v is None for v in months) and not totals for _, months, totals in block(rows, PROVINCE_HEAD, what))


def parse_book(book: dict[str, list[list[str | None]]], name: str,
               skipped: list[str] | None = None) -> tuple[str, dict[str, dict]]:
    """(kind, {year: parse_sheet}) of a workbook; every year sheet must be of the same kind. A blank year sheet
    (is_blank) is left out and, when `skipped` is given, named in it."""
    years, kinds = {}, set()
    for sheet, rows in book.items():
        if not YEAR_SHEET.fullmatch(sheet.strip()):
            continue
        if is_blank(rows, f"{sheet} ({name})"):
            if skipped is not None:
                skipped.append(f"{sheet.strip()} ({name})")
            continue
        e = parse_sheet(rows, f"{sheet} ({name})")
        kinds.add(e.pop("kind"))
        years[sheet.strip()] = e
    if len(kinds) != 1:
        raise ValueError(f"OEPM {name}: {len(years)} year sheets of kinds {sorted(kinds)}")
    return kinds.pop(), years


def edition_key(name: str) -> tuple[str, int]:
    """An archived edition's (Last-Modified day, repeat number) from its file name."""
    m = EDITION.match(name)
    if not m:
        raise ValueError(f"OEPM: archived file {name} is not <stem>-YYYY-MM-DD.xlsx")
    return m[2], int(m[3] or 0)


def merge(editions: dict[str, tuple[str, dict[str, dict]]]) -> dict:
    """{file: (kind, years)} → {kind: {years: {YYYY: {edition, …}}}}: each year from the newest edition that has it."""
    out = {k: {"years": {}} for k in KINDS}
    for name in sorted(editions, key=edition_key):  # oldest first: a newer edition overwrites
        kind, years = editions[name]
        for y, e in years.items():
            out[kind]["years"][y] = {"edition": name, **e}
    for kind in KINDS:
        if not out[kind]["years"]:
            raise ValueError(f"OEPM: no edition of {kind}")
        out[kind]["years"] = dict(sorted(out[kind]["years"].items()))
    return out


def vintage(kinds: dict, updated: str) -> str:
    """«OEPM, solicitudes por provincias y CCAA, 2024-2026; actualizado el 10 de noviembre de 2026» (texts_es.vintage
    gives the English)."""
    years = sorted({y for k in kinds.values() for y in k["years"]})
    d = date.fromisoformat(updated)
    return (f"OEPM, solicitudes por provincias y CCAA, {years[0]}-{years[-1]}; actualizado el {d.day} de "
            f"{MONTHS[d.month - 1]} de {d.year}")


class OepmInvenciones(Source):
    info = SourceInfo(
        id="oepm_invenciones",
        title="National patent and utility model applications by province and month (OEPM)",
        publisher="Oficina Española de Patentes y Marcas (OEPM)",
        homepage=STATS,
        license=LICENSE,
        description="Applications for national patents and utility models filed at the OEPM, PCT applications in "
        "their national phase included, by province of the first applicant's domicile and month, from the OEPM's "
        "monthly workbooks by province and region. The window keeps three years; each edition is archived, and each "
        "year comes from the newest edition that has it. The year under way is provisional. Applications filed "
        "directly at the European Patent Office are not counted.",
        used_for=["Inventions lens (applications per 100,000 residents, by province and year)",
                  "Knowledge advisor: the patent and utility model applications section", "Unciv: the inventive trait"],
    )

    def fetch(self, force=False):
        for kind, (page_url, page_file) in PAGES.items():
            page = self.download(page_url, page_file, force=force).read_text(encoding="utf-8", errors="replace")
            url = workbook_link(page, kind)
            name = url.rsplit("/", 1)[1]
            path = self.download(url, name, force=force, expect_binary=True)
            if not is_workbook(path):
                self.discard(name)
                raise ValueError(f"OEPM {kind}: {url} is not a workbook (an HTML page, maybe HTTP 410?)")
            self.archive(url, name)

    def archive(self, url: str, name: str) -> None:
        """Copy a download to archive/<stem>-<Last-Modified>.xlsx unless an archived edition has the same bytes."""
        manifest = read_manifest(self.id)
        sha = sha256_of(self.raw_dir / name)
        if any(k.startswith(ARCHIVE + "/") and e.get("sha256") == sha for k, e in manifest.items()):
            return
        entry = manifest.get(name, {})
        day = last_modified_day(entry)
        if day is None:
            raise RuntimeError(f"OEPM: no Last-Modified for {name}; the licence asks for the update date")
        stem, n = name[:-len(".xlsx")], 0
        while (rel := f"{ARCHIVE}/{stem}-{day}{'-' + str(n) if n else ''}.xlsx") in manifest:
            n += 1
        dest = self.raw_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.raw_dir / name, dest)
        adopt(self.id, url, rel, sha256=sha, last_modified=entry["last_modified"],
              note=f"the edition of {name} downloaded on {entry.get('retrieved', '?')[:10]}, archived because the "
                   "workbook keeps only three years")

    def process(self):
        folder = self.raw_dir / ARCHIVE
        names = sorted(p.name for p in folder.glob("*.xlsx")) if folder.exists() else []
        if not names:
            raise ValueError(f"OEPM: no archived edition in {folder} (fetch oepm_invenciones first)")
        editions, skipped = {}, []
        for name in names:
            path = folder / name
            if not is_workbook(path):
                raise ValueError(f"OEPM: {path} is not a workbook")
            editions[name] = parse_book(sheets(path), name, skipped)
        kinds = merge(editions)
        used = sorted({e["edition"] for k in kinds.values() for e in k["years"].values()}, key=edition_key)
        updated = max(edition_key(n)[0] for n in used)
        return {"vintage": vintage(kinds, updated), "updated": updated,
                "_files": [f"{ARCHIVE}/{n}" for n in used], "kinds": kinds, "skipped": skipped}
