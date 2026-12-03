"""Olive oil shipped abroad from each Spanish province: the Agencia Tributaria's monthly territorial customs files
(«Descarga de datos mensuales territoriales en euros (céntimos)»), over one olive oil campaign (DECISIONS F161).

Each month's zip of chapters 01-24 holds one fixed-width text file, one line per flow, customs office, province of
origin or destination, country, NC8 heading and transport mode, as the AEAT's format note describes
(fich_datos_mens_territoriales.pdf). Read, by 0-based slice: year [0:2], flow [3] (E exports, I imports), customs
province [5:7], province of origin [8:10] (INE code; blank for a small part), country [11:13], NC8 [14:22], transport
[23], kilograms [25:37], supplementary units [38:50], statistical value in euro cents [51:63], tax-domicile province
[64:66]. The header line is checked and any other layout fails.

Kept: exports (E), olive oil (NC 1509: 15092000 extra virgin, 15093000 virgin, 15094000 other virgin, 15099000 other)
and, apart, olive pomace oil (NC 1510), by province of origin, EU partners included. The province of origin of an
export is where the goods were obtained, made or processed or, failing that, where they were sold or shipped from: the
AEAT's foreign trade methodology note (METHODOLOGY, EU and non-EU trade alike), and for shipments to the EU the
Intrastat resolution, BOE-A-2022-1361, 4.1.2.3. Oil bottled or refined in another province counts there. Lines with no
province go to `unassigned_t`.

The window is the campaign of simo_aceite (October to September): MONTHS lists its twelve files, which a new campaign
updates. The AEAT revises each year's months as final a year later; DEFINITIVE_THROUGH is the last month its pages
called «Datos definitivos» when MONTHS was checked, and spain_aceite.check notes when the files are newer than the
day the next year should have turned final (`definitive_due`).
"""

from __future__ import annotations

import io
import re
import zipfile

from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from .provinces import PROVINCES

INDEX = "https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-comercio-exterior.html"
BASE = "https://sede.agenciatributaria.gob.es/static_files/Sede/Tema/Aduanas/Comercio_exterior/territoriales_mens"
FORMAT_NOTE = f"{BASE}/fich_datos_mens_territoriales.pdf"
METHODOLOGY = "https://sede.agenciatributaria.gob.es/static_files/Sede/Tema/Aduanas/Comercio_exterior/Metodologia.pdf"
CHAPTERS = "24"  # the zip of chapters 01-24 (food and agriculture); the others are 38, 43, … 99
# The campaign's twelve months: (year, the month's folder, its code in the file name), checked against the AEAT's
# month pages on 2026-12-03.
MONTHS = [(2024, "octubre", "oc"), (2024, "noviembre", "nv"), (2024, "diciembre", "dc"), (2025, "enero", "en"),
          (2025, "febrero", "fb"), (2025, "marzo", "mz"), (2025, "abril", "ab"), (2025, "mayo", "my"),
          (2025, "junio", "jn"), (2025, "julio", "jl"), (2025, "agosto", "ag"), (2025, "septiembre", "sp")]
MONTH_NUMBER = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
                "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
DEFINITIVE_THROUGH = "2024-12"  # 2024 «Datos definitivos» (files of 23-1-2026); 2025 provisional
FINAL_BY = "01-31"  # a year's months turn final by this day of the second January after it (2024's on 23-1-2026)
# The header without spaces and dots: the files write "PESO (KG.)" or "PESO (KG)", "V.ESTADISTI" or "V ESTADISTI".
HEADER = "AAFADPRPAPOSICIONTPESO(KG)UNIDADESVESTADISTIDF"
HEADER_AT = {"PR": 8, "PA": 11, "POSICION": 14}  # where the header puts the columns this reader slices
OLIVE, POMACE = "1509", "1510"
LICENSE = ("AEAT reuse conditions (aviso legal, «Utilización de la información contenida en la web de la AEAT»): any "
           "purpose, citing the source and the date of its last update, without changing its meaning")


def url(year: int, folder: str, code: str) -> str:
    return f"{BASE}/{year}/{folder}/tr{year % 100:02d}{code}{CHAPTERS}.zip"


def file_name(year: int, code: str) -> str:
    return f"tr{year % 100:02d}{code}{CHAPTERS}.zip"


def month_key(year: int, folder: str) -> str:
    return f"{year}-{MONTH_NUMBER[folder]:02d}"


def check_header(line: str) -> None:
    if re.sub(r"[.\s]+", "", line) != HEADER or any(line.find(k) != at for k, at in HEADER_AT.items()):
        raise ValueError(f"AEAT territorial: unexpected header {line.strip()!r}")


def parse_lines(lines, year: int) -> dict:
    """One month's lines (the header first) → {provinces: {code: {olive_t, olive_eur, pomace_t}}, unassigned_t,
    unassigned_eur, unassigned_pomace_t, olive_by_cn8: {NC8: t}}. Kilograms become tonnes, cents euros."""
    it = iter(lines)
    check_header(next(it))
    provinces: dict[str, dict[str, float]] = {}
    unassigned = {OLIVE: 0.0, POMACE: 0.0}
    unassigned_eur = 0.0
    by_cn8: dict[str, float] = {}
    for line in it:
        if len(line) < 63 or line[3] != "E":
            continue
        cn8 = line[14:22]
        heading = cn8[:4]
        if heading not in (OLIVE, POMACE):
            continue
        if int(line[0:2]) != year % 100:
            raise ValueError(f"AEAT territorial: a line of year {line[0:2]} in the file of {year}")
        t, eur = int(line[25:37]) / 1000, int(line[51:63]) / 100
        prov = line[8:10].strip()
        if heading == OLIVE:
            by_cn8[cn8] = by_cn8.get(cn8, 0.0) + t
        if not prov:
            unassigned[heading] += t
            unassigned_eur += eur if heading == OLIVE else 0.0
            continue
        if prov not in PROVINCES:
            raise ValueError(f"AEAT territorial: unknown province of origin {prov!r}")
        p = provinces.setdefault(prov, {"olive_t": 0.0, "olive_eur": 0.0, "pomace_t": 0.0})
        if heading == OLIVE:
            p["olive_t"] += t
            p["olive_eur"] += eur
        else:
            p["pomace_t"] += t
    return {"provinces": provinces, "unassigned_t": unassigned[OLIVE], "unassigned_eur": unassigned_eur,
            "unassigned_pomace_t": unassigned[POMACE], "olive_by_cn8": by_cn8}


def read_zip(data: bytes) -> list[str]:
    """The lines of the one text file in a month's zip (Latin-1, as the AEAT writes it)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        if len(names) != 1:
            raise ValueError(f"AEAT territorial: {len(names)} files in the zip")
        return z.read(names[0]).decode("latin-1").splitlines()


def definitive_due(definitive_through: str) -> str:
    """The ISO day by which the AEAT should have turned the year after `definitive_through` («2024-12») final:
    FINAL_BY of the second January after that year («2027-01-31»)."""
    return f"{int(definitive_through[:4]) + 3}-{FINAL_BY}"


def check_months(months: list[tuple[int, str, str]]) -> None:
    """The months run October to September without a gap."""
    keys = [(y, MONTH_NUMBER[f]) for y, f, _ in months]
    first = keys[0]
    want = [(first[0] + (first[1] - 1 + k) // 12, (first[1] - 1 + k) % 12 + 1) for k in range(12)]
    if first[1] != 10 or keys != want:
        raise ValueError(f"AEAT territorial: MONTHS {keys} are not October to September")


def combine(per_month: list[tuple[str, dict]]) -> dict:
    """The months' parses → the campaign: per province, totals over the window (rounded), with Spain's sum."""
    provinces: dict[str, dict[str, float]] = {}
    unassigned = unassigned_eur = unassigned_pomace = 0.0
    by_cn8: dict[str, float] = {}
    months = []
    for key, m in per_month:
        for code, p in m["provinces"].items():
            acc = provinces.setdefault(code, {"olive_t": 0.0, "olive_eur": 0.0, "pomace_t": 0.0})
            for k, v in p.items():
                acc[k] += v
        unassigned += m["unassigned_t"]
        unassigned_eur += m["unassigned_eur"]
        unassigned_pomace += m["unassigned_pomace_t"]
        for k, v in m["olive_by_cn8"].items():
            by_cn8[k] = by_cn8.get(k, 0.0) + v
        months.append({"month": key, "olive_t": round(sum(p["olive_t"] for p in m["provinces"].values())
                                                      + m["unassigned_t"], 3)})
    provinces = {c: {"olive_t": round(p["olive_t"], 3), "olive_eur": round(p["olive_eur"], 2),
                     "pomace_t": round(p["pomace_t"], 3)} for c, p in sorted(provinces.items())}
    spain = {"olive_t": round(sum(p["olive_t"] for p in provinces.values()) + unassigned, 3),
             "olive_eur": round(sum(p["olive_eur"] for p in provinces.values()) + unassigned_eur, 2),
             "pomace_t": round(sum(p["pomace_t"] for p in provinces.values()) + unassigned_pomace, 3),
             "olive_by_cn8": {k: round(v, 3) for k, v in sorted(by_cn8.items())}}
    return {"provinces": provinces, "unassigned_t": round(unassigned, 3),
            "unassigned_pomace_t": round(unassigned_pomace, 3), "months": months, "spain": spain}


class AeatComercioExteriorTerritorial(Source):
    info = SourceInfo(
        id="aeat_comercio_exterior_territorial",
        title="Foreign trade statistics, monthly territorial data in euros (cents): olive oil exports by province of "
              "origin",
        publisher="Agencia Estatal de Administración Tributaria (AEAT)",
        homepage=INDEX,
        license=LICENSE,
        description="Customs declarations of goods leaving Spain, EU partners included, by province of origin: the "
                    "tonnes and euros of olive oil (NC 1509) and, apart, olive pomace oil (NC 1510) over the twelve "
                    "months of an olive oil campaign. The province of origin is where the goods were obtained, made "
                    "or processed or, failing that, where they were sold or shipped from (the AEAT's foreign trade "
                    "methodology note; for the EU, Intrastat, BOE-A-2022-1361, 4.1.2.3), so oil bottled or refined in "
                    "another province counts there; sales inside Spain are not in these figures.",
        used_for=["From grove to bottle lens", "Commerce advisor"],
    )

    def fetch(self, force=False):
        check_months(MONTHS)
        for year, folder, code in MONTHS:
            self.download(url(year, folder, code), file_name(year, code), force=force, expect_binary=True)

    def process(self):
        check_months(MONTHS)
        per_month = []
        for year, folder, code in MONTHS:
            lines = read_zip((self.raw_dir / file_name(year, code)).read_bytes())
            per_month.append((month_key(year, folder), parse_lines(lines, year)))
        out = combine(per_month)
        manifest = read_manifest(self.id)
        days = [d for y, _, c in MONTHS if (d := last_modified_day(manifest.get(file_name(y, c), {})))]
        window = [month_key(*MONTHS[0][:2]), month_key(*MONTHS[-1][:2])]
        spoken = [f"{folder} de {year}" for year, folder, _ in (MONTHS[0], MONTHS[-1])]
        return {"vintage": f"{spoken[0]} – {spoken[1]}",  # texts_es.vintage writes «October 2024 – September 2025»
                "_files": [file_name(y, c) for y, _, c in MONTHS], "window": window,
                "definitive_through": DEFINITIVE_THROUGH, "updated": max(days) if days else None, **out}
