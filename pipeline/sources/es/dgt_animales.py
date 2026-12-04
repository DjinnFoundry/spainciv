"""Road accidents with animals in 2025: the DGT's microdata, one row per «accidente de tráfico en el que ha estado
implicado un animal» (the page's words), called a crash in the code (DECISIONS F297, A391).

* **Files**: the data workbook (ACC_ANIM_2025.xlsx, one sheet, one row per crash), its dictionary
  (Diccionario_Tabla_Acc_Animales-2025.xlsx, one sheet per coded column) and the page that publishes them, whose «Fecha
  última actualización» is the date the map cites.
* **Codes are decoded with the dictionary's own sheets**, never with tables of ours: TIPO_ANIMAL_1F (the animal),
  TIPO_ANIMAL_2F (wild, domestic or unidentified) and PROVINCIA_1F (INE province codes). The dictionary repeats two
  labels, «Ave» (1 wild, 19 domestic) and «Otro animal» (18 and 27); TIPO_ANIMAL_2F tells them apart, and a species code
  seen with two kinds fails. A code the dictionary lacks fails too.
* **Dates and hours**: FECHA_ACCIDENTE is an Excel serial day, HORA_ACCIDENTE a fraction of the day, kept as the
  minute of the day (the hour written in the report; the dictionary gives no time zone).
* **Fails** when IND_ACCDA + IND_ACCIV is not 1 (each crash is either material damage only or with victims), when
  MES_1F is not the month of FECHA_ACCIDENTE, or when the page has no update date. Only rows of YEAR are kept.
* COD_MUNICIPIO "00000" (a municipality under 5,000 residents) and a blank are kept as None; CARRETERA «No
  inventariada» or blank as None; KM as the DGT writes it, a decimal.

The DGT publishes no crash in Cataluña or the País Vasco, and none in streets or town crossings (the series' scope).
Licence: the general terms of reuse of datos.gob.es (https://datos.gob.es/avisolegal); cite the DGT and the update.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

YEAR = 2025
BASE = ("https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/dgt-en-cifras/publicaciones/"
        "Ficheros_de_microdatos_de_accidentes_con_animales/")
DATA_FILE = f"ACC_ANIM_{YEAR}.xlsx"
DICT_FILE = f"Diccionario_Tabla_Acc_Animales-{YEAR}.xlsx"
PAGE_FILE = "page.html"
PAGE_URL = ("https://www.dgt.es/menusecundario/dgt-en-cifras/dgt-en-cifras-resultados/dgt-en-cifras-detalle/"
            f"Ficheros-de-microdatos-de-accidentes-con-animales-{YEAR}/")
LICENSE = "https://datos.gob.es/avisolegal"
NO_ROAD = "No inventariada"
SMALL_MUNI = "00000"
EXCEL_EPOCH = date(1899, 12, 30)
UPDATED = re.compile(r"Fecha última actualización:</strong>\s*<span[^>]*>\s*(\d{2})/(\d{2})/(\d{4})")
KINDS = {"Silvestre": "wild", "Doméstico": "domestic", "Animal no identificado": "unknown"}
# Interim row: one per crash, in the workbook's order.
COLUMNS = ["prov", "muni", "road", "km", "month", "day", "minute", "sp", "kind", "victims", "dead30", "hospital",
           "light"]


def codes(rows: list[list]) -> dict[str, str]:
    """{code: label} of a dictionary sheet: its rows after the header with a value and a label."""
    out = {}
    for r in rows[1:]:
        if len(r) >= 2 and r[0] not in (None, "") and r[1]:
            code = str(r[0]).strip()
            if code in out:
                raise ValueError(f"dgt_animales: code {code} twice in a dictionary sheet")
            out[code] = str(r[1]).strip()
    return out


def serial_date(v: str) -> date:
    return EXCEL_EPOCH + timedelta(days=int(float(v)))


def day_minute(v: str) -> int:
    """The minute of the day of an Excel time (a fraction of a day)."""
    m = round(float(v) * 1440)
    if not 0 <= m <= 1440:
        raise ValueError(f"dgt_animales: hour {v} is not a fraction of a day")
    return min(m, 1439)


def page_updated(html: str) -> str:
    m = UPDATED.search(html)
    if not m:
        raise ValueError("dgt_animales: the page has no «Fecha última actualización»")
    d, mo, y = m.groups()
    return f"{y}-{mo}-{d}"


def decode(data: list[list], dictionary: dict[str, list[list]], year: int = YEAR) -> dict:
    """The interim: species and provinces from the dictionary, and one row per crash of `year` (COLUMNS)."""
    animals, kinds, provs = (codes(dictionary[s]) for s in ("TIPO_ANIMAL_1F", "TIPO_ANIMAL_2F", "PROVINCIA_1F"))
    kind_of = {}
    for code, label in kinds.items():
        if label not in KINDS:
            raise ValueError(f"dgt_animales: unknown TIPO_ANIMAL_2F label {label!r}")
        kind_of[code] = KINDS[label]
    head = data[0]
    ix = {h: k for k, h in enumerate(head)}
    missing = {"IND_ACCDA", "IND_ACCIV", "TOTAL_MU30DF", "TOTAL_HG30DF", "TOTAL_HL30DF", "FECHA_ACCIDENTE",
               "HORA_ACCIDENTE", "MES_1F", "ANYO", "PROVINCIA_1F", "COD_MUNICIPIO", "CARRETERA", "KM",
               "TIPO_ANIMAL_1F", "TIPO_ANIMAL_2F"} - set(ix)
    if missing:
        raise ValueError(f"dgt_animales: columns missing: {sorted(missing)}")
    rows, species, other_years = [], {}, 0
    for n, r in enumerate(data[1:], start=2):
        if not any(r):
            continue
        g = lambda c: (r[ix[c]] if ix[c] < len(r) else None)  # noqa: E731
        if int(g("ANYO")) != year:
            other_years += 1
            continue
        da, iv = int(g("IND_ACCDA")), int(g("IND_ACCIV"))
        if da + iv != 1:
            raise ValueError(f"dgt_animales: row {n}: IND_ACCDA {da} + IND_ACCIV {iv} is not 1")
        when = serial_date(g("FECHA_ACCIDENTE"))
        month = int(g("MES_1F"))
        if month != when.month:
            raise ValueError(f"dgt_animales: row {n}: MES_1F {month} but FECHA_ACCIDENTE {when}")
        sp, kind = str(g("TIPO_ANIMAL_1F")).strip(), str(g("TIPO_ANIMAL_2F")).strip()
        prov = str(g("PROVINCIA_1F")).strip()
        for code, table, col in ((sp, animals, "TIPO_ANIMAL_1F"), (kind, kind_of, "TIPO_ANIMAL_2F"),
                                 (prov, provs, "PROVINCIA_1F")):
            if code not in table:
                raise ValueError(f"dgt_animales: row {n}: {col} {code} is not in the dictionary")
        if species.setdefault(sp, kind_of[kind]) != kind_of[kind]:
            raise ValueError(f"dgt_animales: species {sp} ({animals[sp]}) is both {species[sp]} and {kind_of[kind]}")
        muni = (g("COD_MUNICIPIO") or "").strip()
        road = (g("CARRETERA") or "").strip()
        rows.append([
            prov.zfill(2), None if muni in ("", SMALL_MUNI) else muni.zfill(5),
            None if road in ("", NO_ROAD) else road, round(float(g("KM")), 3), month, when.day,
            day_minute(g("HORA_ACCIDENTE")), int(sp), kind_of[kind], iv,
            int(g("TOTAL_MU30DF") or 0), int(g("TOTAL_HG30DF") or 0), int(g("TOTAL_HL30DF") or 0),
        ])
    return {
        "year": year, "columns": COLUMNS, "rows": rows, "other_years": other_years,
        "species": {code: {"label": animals[code], "kind": species[code]} for code in sorted(species, key=int)},
        "provinces": {code.zfill(2): label for code, label in provs.items()},
    }


class DgtAnimales(Source):
    info = SourceInfo(
        id="dgt_animales",
        title=f"Road accidents with animals, {YEAR} (microdata)",
        publisher="Dirección General de Tráfico (DGT)",
        homepage=PAGE_URL,
        license=f"General terms of reuse of datos.gob.es ({LICENSE}); cite the DGT and the date of the last update",
        description=f"Every traffic accident with an animal involved that the DGT recorded on interurban roads in {YEAR}: date and hour of the "
        "report, province, municipality (only those of 5,000 residents or more), road and km, the animal and whether "
        "it was wild or domestic, and the victims at 30 days. No Cataluña or País Vasco, no streets or town crossings.",
        used_for=["«Accidentes con animales» lens and panel"],
    )

    def fetch(self, force=False):
        self.download(PAGE_URL, PAGE_FILE, force=force)
        for f in (DATA_FILE, DICT_FILE):
            self.download(BASE + f, f, force=force, expect_binary=True)

    def process(self):
        raw: Path = self.raw_dir
        updated = page_updated((raw / PAGE_FILE).read_text(encoding="utf-8", errors="replace"))
        data = next(iter(sheets(raw / DATA_FILE).values()))
        out = decode(data, sheets(raw / DICT_FILE))
        if out["other_years"]:
            print(f"    {out['other_years']} rows of other years left out")
        return {"vintage": f"DGT {YEAR} ({updated})", "updated": updated,
                "_files": [DATA_FILE, DICT_FILE, PAGE_FILE], **out}
