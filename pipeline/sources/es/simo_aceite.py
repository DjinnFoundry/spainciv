"""The olive oil mills of each province in one campaign: MAPA's «Informe final de la situación de mercado del sector del
aceite de oliva» (Excel), from SIMO, the Sistema de Información de los Mercados Oleícolas that MAPA runs through AICA
(DECISIONS F161).

SIMO is the census of the sector's installations: every mill (almazara), bottler (envasadora), refinery and operator
declares to it each month. The final report of a campaign (October to September) is closed months later; its first
sheet says when («Datos a 30 de septiembre de 2025 con fecha de cierre a 7 de mayo de 2026»). Sheets read:

* `06_ALMAZARAS.BALANCE DE CAMPAÑA`: by community and province, the mills («*Nº TOTAL», those that existed in the
  campaign; «**Nº DATOS», those that declared, as SIMO writes it: Toledo has 111 that declared of 110 in 2024/25) and the oil they made («PRODUCCIÓN», tonnes of oil, not of olives:
  the olives milled are another sheet, 11, not read), which comes from the mills that declared;
* `15_ENV,REF Y OPE. NºEMP.ENV.DAT`: the bottlers that send data, by province, with and without a mill of their own;
  the large bottlers («GRANDES ENVASADORAS», their plants and refineries) and the operators have no province and are
  kept apart;
* `08_ALMAZ POR TIPO.PRODUCCIÓN`: Spain's oil made by cooperative and by industrial mills;
* `01_BALANCE EXISTENCIAS FÍSICAS`: Spain's exports in the campaign, thousand tonnes.

A row names a province, or a group: «TODAS» (every province of the community) or «OTRAS» (the community's provinces
that sheet does not name). The groups change between campaigns (2024/25 has «CASTILLA Y LEÓN / OTRAS» with León in it;
2025/26 names León), so each sheet resolves its own, and a name that is neither a province nor a group fails. A
province with no row (Asturias, Cantabria, Ceuta and Melilla in 2024/25) had no registered mill: it is absent, never 0.

The report's file names are irregular: a new campaign means editing CAMPAIGN and URL.
"""

from __future__ import annotations

import re

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .provinces import COMMUNITIES, COMMUNITY_NAMES, PROVINCES, display_name, fold_name

CAMPAIGN = "2024/25"
PAGE = ("https://www.mapa.gob.es/es/agricultura/temas/producciones-agricolas/aceite-oliva-y-aceituna-mesa/avances")
URL = ("https://www.mapa.gob.es/dam/mapa/contenido/agricultura/temas/producciones-agricolas/frutas-y-hortalizas/"
       "aceite-de-oliva-y-aceituna-de-mesa/avances-e-informes-de-situacion-de-mercado/"
       "informe-final-de-la-situaci-n-de-mercado-del-sector-del-aceite-de-oliva__campa-a-202425_excel_.xlsx")
FILE = "informe_final_2024-25.xlsx"
LICENSE = ("MAPA's notice in the file: «Esta información puede ser utilizada en parte o en su integridad, sin necesidad "
           "de autorización expresa, siempre que se cite la fuente»")

COVER = "INFORME CAMPAÑA"  # the first sheet's name starts so
MILLS = "06_ALMAZARAS.BALANCE DE CAMPAÑA"
MILL_COLUMNS = ("*Nº TOTAL", "**Nº DATOS", "PRODUCCIÓN")
BY_TYPE = "08_ALMAZ POR TIPO.PRODUCCIÓN"
BOTTLERS = "15_ENV,REF Y OPE. NºEMP.ENV.DAT"
BALANCE = "01_BALANCE EXISTENCIAS FÍSICAS"
ALL, OTHERS = "TODAS", "OTRAS"
MONTHS = ("OCTUBRE", "NOVIEMBRE", "DICIEMBRE", "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
          "AGOSTO", "SEPTIEMBRE")
TOLERANCE_T = 1.0  # the units must add up to TOTAL NACIONAL within a tonne (SIMO rounds to 0.1 t)

# SIMO's spellings that are not INE's (fold_name of each side).
PROVINCE_ALIASES = {"sta. cruz de tenerife": "38", "baleares": "07", "la coruna": "15", "alava": "01",
                    "guipuzcoa": "20", "vizcaya": "48", "gerona": "17", "lerida": "25", "orense": "32"}
COMMUNITY_ALIASES = {"baleares": "04", "comunidad valenciana": "10", "madrid": "13", "murcia": "14"}
CLOSING = re.compile(r"Datos a (\d{1,2}) de (\w+) de (\d{4}) con fecha de cierre a (\d{1,2}) de (\w+) de (\d{4})")
MONTH_NUMBER = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
                "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def _province_index() -> dict[str, str]:
    out = dict(PROVINCE_ALIASES)
    for code, (_, name) in PROVINCES.items():
        for part in (display_name(name), *name.split("/")):
            out[fold_name(display_name(part.strip()))] = code
    return out


def _community_index() -> dict[str, str]:
    out = dict(COMMUNITY_ALIASES)
    for code, (name, _) in COMMUNITIES.items():
        out[fold_name(name)] = code
        out[fold_name(COMMUNITY_NAMES[code]["es"])] = code
    return out


PROVINCE_INDEX = _province_index()
COMMUNITY_INDEX = _community_index()


def community_code(label: str) -> str:
    code = COMMUNITY_INDEX.get(fold_name(label.strip()))
    if code is None:
        raise ValueError(f"SIMO: unknown community {label!r}")
    return code


def province_code(label: str) -> str | None:
    return PROVINCE_INDEX.get(fold_name(label.strip()))


def number(cell) -> float:
    """A cell's number; a blank (SIMO writes " ") is 0."""
    if cell is None or not str(cell).strip():
        return 0.0
    return float(cell)


def blank(cell) -> bool:
    return cell is None or not str(cell).strip()


def header(rows: list[list], labels: tuple[str, ...]) -> tuple[int, dict[str, int]]:
    """(the row of «COMUNIDAD AUTÓNOMA», {label: column}) for the column `labels`, read in the header rows down to the
    first data row; the community and province columns as "community" and "province"."""
    for i, r in enumerate(rows):
        cells = [str(c).strip() if c is not None else "" for c in r]
        if "COMUNIDAD AUTÓNOMA" in cells and "PROVINCIA" in cells:
            cols = {"community": cells.index("COMUNIDAD AUTÓNOMA"), "province": cells.index("PROVINCIA")}
            for j in range(i, min(i + 4, len(rows))):
                for k, c in enumerate(rows[j]):
                    c = str(c).strip() if c is not None else ""
                    if c in labels and c not in cols:
                        cols[c] = k
            if missing := [l for l in labels if l not in cols]:
                raise ValueError(f"SIMO: columns {missing} not found")
            return i, cols
    raise ValueError("SIMO: no «COMUNIDAD AUTÓNOMA» / «PROVINCIA» header")


def province_rows(rows: list[list], labels: tuple[str, ...]) -> tuple[list[dict], dict[str, list]]:
    """The rows of a province or a group, each {community, label, provinces, grouped, values: {label: cell}}, with
    every group resolved; and the rows whose community cell is a national label («TOTAL NACIONAL», «OPERADORES»…),
    {label: row}."""
    top, cols = header(rows, labels)
    community, raw, national = None, [], {}
    for r in rows[top + 1:]:
        cell = lambda k: r[k] if k < len(r) else None
        comm, prov = cell(cols["community"]), cell(cols["province"])
        comm = str(comm).strip() if comm is not None else ""
        prov = str(prov).strip() if prov is not None else ""
        if comm.upper().startswith(("TOTAL", "GRANDES", "OPERADORES")):
            national[comm.rstrip("*").strip().upper()] = r
            continue
        if comm:
            try:
                community = community_code(comm)
            except ValueError:
                if prov:  # a community row with a province: a name SIMO did not use before
                    raise
                continue  # a footnote
        if not prov or prov.upper().startswith("TOTAL") or community is None:
            continue
        raw.append({"community": community, "label": prov, "values": {l: cell(cols[l]) for l in labels}})
    named: dict[str, set[str]] = {}
    for u in raw:
        if u["label"].upper() not in (ALL, OTHERS):
            code = province_code(u["label"])
            if code is None or code not in COMMUNITIES[u["community"]][1]:
                raise ValueError(f"SIMO: unknown province {u['label']!r} in community {u['community']}")
            u["provinces"], u["grouped"] = [code], None
            named.setdefault(u["community"], set()).add(code)
    for u in raw:
        kind = u["label"].upper()
        if kind in (ALL, OTHERS):
            members = COMMUNITIES[u["community"]][1]
            provs = [p for p in members if kind == ALL or p not in named.get(u["community"], set())]
            if not provs or (kind == ALL and named.get(u["community"])):
                raise ValueError(f"SIMO: group {kind} of community {u['community']} resolves to {provs}")
            u["provinces"], u["grouped"] = provs, kind.lower()
    return raw, national


def closing(cover: list[list]) -> dict:
    """The campaign and the dates of the cover sheet: {campaign, data_to, updated} (ISO dates)."""
    text = " ".join(str(c) for r in cover for c in r if c is not None)
    m = re.search(r"CAMPAÑA (\d{4}/\d{2})", text)
    d = CLOSING.search(text)
    if not m or not d:
        raise ValueError("SIMO: the cover gives no campaign or no «Datos a … con fecha de cierre a …»: "
                         "is this a final report?")
    iso = lambda day, month, year: f"{year}-{MONTH_NUMBER[month.lower()]:02d}-{int(day):02d}"
    return {"campaign": m[1], "data_to": iso(*d.groups()[:3]), "updated": iso(*d.groups()[3:])}


def campaign_exports(rows: list[list]) -> float:
    """Spain's exports in the campaign, tonnes: the EXPORTACIONES column of the balance (thousand tonnes), its sum row
    checked against its twelve months."""
    for i, r in enumerate(rows):
        cells = [str(c).strip() if c is not None else "" for c in r]
        if "EXPORTACIONES" in cells and "PRODUCCION" in cells:
            col = cells.index("EXPORTACIONES")
            months, total = [], None
            for row in rows[i + 1:]:
                label = str(row[1]).strip().upper() if len(row) > 1 and row[1] is not None else ""
                if label in MONTHS:
                    months.append(number(row[col]))
                elif not label and len(row) > col and not blank(row[col]) and len(months) == 12:
                    total = number(row[col])
                    break
            if total is None or abs(sum(months) - total) > 0.01:
                raise ValueError(f"SIMO balance: exports {total} are not the sum of {len(months)} months")
            return round(total * 1000, 1)
    raise ValueError("SIMO balance: no EXPORTACIONES column")


def spoken_date(iso: str) -> str:
    """'2026-05-07' → '7 de mayo de 2026' (texts_es.vintage gives the English)."""
    year, month, day = (int(x) for x in iso.split("-"))
    return f"{day} de {next(m for m, n in MONTH_NUMBER.items() if n == month)} de {year}"


def parse(book: dict[str, list[list]]) -> dict:
    cover = next((rows for name, rows in book.items() if name.startswith(COVER)), None)
    if cover is None:
        raise ValueError(f"SIMO: no sheet {COVER}…")
    out = closing(cover)
    if out["campaign"] != CAMPAIGN:
        raise ValueError(f"SIMO: the file is campaign {out['campaign']}, CAMPAIGN is {CAMPAIGN}")

    mills, national = province_rows(book[MILLS], MILL_COLUMNS)
    units = [{"community": u["community"], "label": u["label"], "provinces": u["provinces"], "grouped": u["grouped"],
              "mills": int(number(u["values"]["*Nº TOTAL"])),
              "mills_reporting": int(number(u["values"]["**Nº DATOS"])),
              "oil_t": round(number(u["values"]["PRODUCCIÓN"]), 1), "bottlers": 0} for u in mills]
    total = national.get("TOTAL NACIONAL")
    if total is None:
        raise ValueError(f"SIMO {MILLS}: no TOTAL NACIONAL row")
    _, cols = header(book[MILLS], MILL_COLUMNS)
    spain = {"mills": int(number(total[cols["*Nº TOTAL"]])), "mills_reporting": int(number(total[cols["**Nº DATOS"]])),
             "oil_t": round(number(total[cols["PRODUCCIÓN"]]), 1)}
    if sum(u["mills"] for u in units) != spain["mills"] or \
            sum(u["mills_reporting"] for u in units) != spain["mills_reporting"] or \
            abs(sum(u["oil_t"] for u in units) - spain["oil_t"]) > TOLERANCE_T:
        raise ValueError(f"SIMO {MILLS}: the provinces do not add up to TOTAL NACIONAL")

    # Bottlers: each row (or group of this sheet) goes to the mills' unit that holds all its provinces.
    bottlers, nat = province_rows(book[BOTTLERS], ("TOTAL",))
    unit_of = {p: k for k, u in enumerate(units) for p in u["provinces"]}
    for b in bottlers:
        ks = {unit_of.get(p) for p in b["provinces"]}
        n = int(number(b["values"]["TOTAL"]))
        if len(ks) != 1 or None in ks:
            if n and None in ks and len(ks) == 1:  # bottlers where no mill is registered: a unit of its own
                units.append({"community": b["community"], "label": b["label"], "provinces": b["provinces"],
                              "grouped": b["grouped"], "mills": 0, "mills_reporting": 0, "oil_t": 0.0, "bottlers": 0})
                for p in b["provinces"]:
                    unit_of[p] = len(units) - 1
                ks = {len(units) - 1}
            elif n:
                raise ValueError(f"SIMO {BOTTLERS}: {b['label']} ({b['provinces']}) spans several mill units")
            else:
                continue
        units[ks.pop()]["bottlers"] += n
    _, bcols = header(book[BOTTLERS], ("TOTAL",))
    cell = lambda key: int(number(nat[key][bcols["TOTAL"]])) if key in nat and len(nat[key]) > bcols["TOTAL"] else None
    spain |= {"bottlers": cell("TOTAL"), "bottlers_large": cell("GRANDES ENVASADORAS"),
              "operators": cell("OPERADORES"), "companies": cell("TOTAL NACIONAL")}
    if spain["bottlers"] != sum(u["bottlers"] for u in units):
        raise ValueError(f"SIMO {BOTTLERS}: the provinces' bottlers do not add up to TOTAL {spain['bottlers']}")

    spain |= by_type(book[BY_TYPE]) | {"exported_t": campaign_exports(book[BALANCE])}
    units.sort(key=lambda u: (u["community"], u["provinces"]))
    return {**out, "units": units, "spain": spain}


def by_type(rows: list[list]) -> dict:
    """Spain's oil made by cooperative and by industrial mills, tonnes (the «Toneladas» columns of TOTAL NACIONAL,
    in the order total, cooperatives, industrial)."""
    tons = next(([k for k, c in enumerate(r) if str(c).strip() == "Toneladas"] for r in rows
                 if sum(str(c).strip() == "Toneladas" for c in r if c is not None) == 3), None)
    row = next((r for r in rows if any(str(c).strip() == "TOTAL NACIONAL" for c in r if c is not None)), None)
    if not tons or row is None:
        raise ValueError(f"SIMO {BY_TYPE}: no Toneladas columns or no TOTAL NACIONAL row")
    total, coop, industrial = (number(row[k]) for k in tons)
    if abs(coop + industrial - total) > TOLERANCE_T:
        raise ValueError(f"SIMO {BY_TYPE}: cooperatives and industrial mills do not add up")
    return {"cooperative_t": round(coop, 1), "industrial_t": round(industrial, 1)}


class SimoAceite(Source):
    info = SourceInfo(
        id="simo_aceite",
        title=f"Olive oil market situation, final report of the {CAMPAIGN} campaign",
        publisher="Ministerio de Agricultura, Pesca y Alimentación (MAPA), SIMO",
        homepage=PAGE,
        license=LICENSE,
        description="The mills of each province and the olive oil they made in the campaign (October to September), "
                    "the bottlers that send data, and Spain's balance of production, consumption and exports, from the "
                    "monthly declarations of every installation to SIMO, the olive oil markets information "
                    "system. Some provinces are reported together («TODAS», «OTRAS»); a province without a row has "
                    "no registered mill.",
        used_for=["From grove to bottle lens", "Commerce advisor", "Unciv olive mill"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        book = sheets(self.raw_dir / FILE)
        out = parse(book)
        return {"vintage": f"Informe final de la campaña {out['campaign']}, cerrado el {spoken_date(out['updated'])}",
                "_files": [FILE], **out}
