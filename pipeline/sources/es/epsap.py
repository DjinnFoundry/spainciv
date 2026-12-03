"""People working for the public administrations by province (Ministerio para la Transformación Digital y de la Función
Pública, Registro Central de Personal: «Boletín Estadístico del Personal al Servicio de las Administraciones Públicas»,
EPSAP; DECISIONS F232).

* **What it counts**: people (NIF) in active service in the State, the autonomous communities and the local entities,
  by the province where they work. The bulletin leaves out senior officials, elected officials, judges and prosecutors,
  the CNI, public companies, consortia and foundations, the instrumental public sector of communities and local
  entities except their autonomous bodies, and staff not in active service (bulletin, p. 47).
* **Edition**: pinned. EDITION is the bulletin's reference month; its microdata zip holds
  `Agrupaciones_Total_<Mes>_<Año>.xlsx`, sheet `Datos`, one row per combination of administration, body, centre,
  province, staff type, area, group, level, sex and register (FUENTE) with its count of people (`Suma de Num_NIF`). The
  PDF is the bulletin itself; it is not parsed: its Table 1.6 (staff by province and administration) gives PUBLISHED,
  the sector totals the microdata must add up to. A new edition means new URLs and new PUBLISHED; process() fails
  until they agree.
* **Groups** (E566, our regrouping): universities (TIPO_ORGANISMO «UNIVERSIDADES …», in the State and the community
  sector), the State without them, the communities without them and the local entities. Each group splits into
  functions by TIPO_ORGANISMO or SUBTIPO_ADMINISTRACION through explicit tables; a value outside them fails. The staff
  types are TIPO_PERSONAL (funcionario de carrera, laboral, otro personal: interinos, eventuales, en prácticas).
* **Provinces**: PROVINCIA through NAMES (52 entries, folded), plus EXTRANJERO (staff abroad, all of the State),
  kept apart. An unknown name, a non-integer count or a column missing fails.
* **Reference dates** (Anexo I, pp. 51-55): 1 January of the edition's year in general; 1 July of the year before for
  Catalonia's community administration; 31 December two years before for the universities (SIIU); 15 December of the
  year before for the local entities and some State bodies (Social Security affiliation, TGSS).
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .provinces import PROVINCES, fold_name

EDITION = "2026-01"  # the bulletin's reference month
REVISION = "2026-08"  # the PDF's revision («revision-agosto-2026»)
BASE = "https://digital.gob.es/content/dam/portal-mtdfp/funcion-publica/rcp/boletin/2026_01/"
PAGE_URL = "https://digital.gob.es/funcion-publica/dgfp/registro-central-personal/boletin"
ZIP_URL = BASE + "Microdatos_Enero_2026.zip"
PDF_URL = BASE + "revision-agosto-2026/EPSAP_Enero_2026%20.pdf"  # the server's name has a space before .pdf
LICENCE_URL = "https://digital.gob.es/nota-legal"
ZIP_FILE = "Microdatos_Enero_2026.zip"
PDF_FILE = "EPSAP_Enero_2026.pdf"
XLSX = "Agrupaciones_Total_Enero_2026.xlsx"
SHEET = "Datos"
BULLETIN = "Boletín Estadístico del Personal al Servicio de las Administraciones Públicas"
CREDIT = "Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública"
LICENSE = ("General conditions of datos.gob.es (the Ministry's legal notice, Ley 37/2007 and RD 1495/2011): commercial "
           "and non-commercial reuse citing «" + CREDIT + "» and the date of the last update, without distorting the "
           "data or suggesting the Ministry endorses this map")
# The bulletin's Table 1.6 (PDF p. 11), the sector totals the microdata must add up to.
PUBLISHED = {"estado": 546_554, "comunidad": 1_930_273, "local": 594_898, "total": 3_071_725}
# Reference dates of the edition (Anexo I, pp. 51-55).
DATES = {"general": "2026-01-01", "cataluna_ccaa": "2025-07-01", "universities": "2024-12-31", "tgss": "2025-12-15"}

COUNT = "Suma de Num_NIF"
COLUMNS = ("TIPO_ADMINISTRACION", "SUBTIPO_ADMINISTRACION", "TIPO_ORGANISMO", "PROVINCIA", "TIPO_PERSONAL", COUNT)
ABROAD = "EXTRANJERO"
SECTORS = {"SECTOR PUBLICO DEL ESTADO": "estado", "SECTOR PUBLICO DE LAS COMUNIDADES AUTONOMAS": "comunidad",
           "SECTOR PUBLICO DE LAS ENTIDADES LOCALES": "local"}
UNIVERSITIES = "UNIVERSIDADES"  # in TIPO_ORGANISMO, either sector
# Functions of each group: the State's by TIPO_ORGANISMO, the communities' and the local entities' by
# SUBTIPO_ADMINISTRACION. Every value the edition has is listed; a new one fails.
STATE = {
    "FUERZAS ARMADAS": "ffaa", "GUARDIA CIVIL": "guardia_civil", "POLICIA NACIONAL": "policia_nacional",
    "ADMINISTRACION AL SERVICIO DE TRIBUNALES DE INSTANCIA": "tribunales",
    "MINISTERIOS": "ministerios", "ORGANISMOS AUTONOMOS": "ministerios", "AGENCIAS ESTATALES": "ministerios",
    "ENTIDADES PUBLICAS EMPRESARIALES": "ministerios", "OTROS ENTES DE DERECHO PUBLICO": "ministerios",
    "AUTORIDADES ADMINISTRATIVAS INDEPENDIENTES": "ministerios",
}
COMMUNITY = {
    "INSTITUCIONES SANITARIAS": "sanidad", "DOCENCIA NO UNIVERSITARIA": "docencia",
    "ADMINISTRACION GENERAL CCAA": "general", "ADMINISTRACION DE JUSTICIA": "justicia", "POLICIA": "policia",
}
LOCAL = {
    "AYUNTAMIENTOS Y OTRAS ENTIDADES LOCALES Y SUS OOAA": "ayuntamientos",
    "DIPUTACIONES CABILDOS Y CONSEJOS INSULARES Y SUS OOAA": "diputaciones",
}
GROUPS = ("estado", "comunidad", "local", "universidades")
FUNCTIONS = {
    "estado": ["ministerios", "ffaa", "guardia_civil", "policia_nacional", "tribunales"],
    "comunidad": ["sanidad", "docencia", "general", "justicia", "policia"],
    "local": ["ayuntamientos", "diputaciones"],
    "universidades": ["universidades"],
}
TYPES = {"PERSONAL FUNCIONARIO DE CARRERA": "carrera", "PERSONAL LABORAL": "laboral", "OTRO PERSONAL": "otro"}
# PROVINCIA as the bulletin writes it (folded), to INE codes.
NAMES = {
    "araba/alava": "01", "albacete": "02", "alacant/alicante": "03", "almeria": "04", "avila": "05", "badajoz": "06",
    "illes balears": "07", "barcelona": "08", "burgos": "09", "caceres": "10", "cadiz": "11",
    "castello/castellon": "12", "ciudad real": "13", "cordoba": "14", "a coruna": "15", "cuenca": "16", "girona": "17",
    "granada": "18", "guadalajara": "19", "gipuzkoa": "20", "huelva": "21", "huesca": "22", "jaen": "23", "leon": "24",
    "lleida": "25", "la rioja": "26", "lugo": "27", "madrid": "28", "malaga": "29", "murcia": "30", "navarra": "31",
    "ourense": "32", "asturias": "33", "palencia": "34", "las palmas": "35", "pontevedra": "36", "salamanca": "37",
    "santa cruz de tenerife": "38", "cantabria": "39", "segovia": "40", "sevilla": "41", "soria": "42",
    "tarragona": "43", "teruel": "44", "toledo": "45", "valencia/valencia": "46", "valladolid": "47", "bizkaia": "48",
    "zamora": "49", "zaragoza": "50", "ceuta": "51", "melilla": "52",
}
if sorted(NAMES.values()) != sorted(PROVINCES):
    raise AssertionError("epsap.NAMES must map to the 52 provinces")


def fold(text: str | None) -> str:
    return re.sub(r"\s+", " ", fold_name(text or "")).strip()


def classify(sector: str, subtype: str, organism: str) -> tuple[str, str]:
    """(group, function) of a row (E566); an administration, body or subtype outside the tables fails."""
    s = SECTORS.get((sector or "").strip())
    if s is None:
        raise ValueError(f"EPSAP: unknown TIPO_ADMINISTRACION «{sector}»")
    organism, subtype = (organism or "").strip(), (subtype or "").strip()
    if UNIVERSITIES in organism and s in ("estado", "comunidad"):
        return "universidades", "universidades"
    table, key = {"estado": (STATE, organism), "comunidad": (COMMUNITY, subtype), "local": (LOCAL, subtype)}[s]
    if key not in table:
        raise ValueError(f"EPSAP: unknown {'TIPO_ORGANISMO' if s == 'estado' else 'SUBTIPO_ADMINISTRACION'} «{key}» "
                         f"in the {s} sector")
    return s, table[key]


def count(text: str | None) -> int:
    t = (text or "").strip()
    if not re.fullmatch(r"\d+(\.0+)?", t):
        raise ValueError(f"EPSAP: count «{text}» is not a whole number")
    return int(float(t))


def empty() -> dict:
    return {"groups": dict.fromkeys(GROUPS, 0), "functions": {f: 0 for fs in FUNCTIONS.values() for f in fs},
            "types": dict.fromkeys(TYPES.values(), 0)}


def parse(rows: list[list[str | None]]) -> dict:
    """The Datos sheet → {provinces: {code: counts}, abroad: counts, sectors: {sector: people}}, counts being
    {groups, functions, types}. The sector totals are the bulletin's administrations (universities inside)."""
    if not rows:
        raise ValueError("EPSAP: empty sheet")
    head = [(c or "").strip() for c in rows[0]]
    if missing := [c for c in COLUMNS if c not in head]:
        raise ValueError(f"EPSAP: columns missing {missing}")
    col = {c: head.index(c) for c in COLUMNS}
    provinces = {c: empty() for c in sorted(PROVINCES)}
    abroad = empty()
    sectors = dict.fromkeys(SECTORS.values(), 0)
    for r in rows[1:]:
        if not any(r):
            continue
        get = lambda c: r[col[c]] if col[c] < len(r) else None  # noqa: E731
        n = count(get(COUNT))
        group, function = classify(get("TIPO_ADMINISTRACION"), get("SUBTIPO_ADMINISTRACION"), get("TIPO_ORGANISMO"))
        kind = TYPES.get((get("TIPO_PERSONAL") or "").strip())
        if kind is None:
            raise ValueError(f"EPSAP: unknown TIPO_PERSONAL «{get('TIPO_PERSONAL')}»")
        name = fold(get("PROVINCIA"))
        if name == fold(ABROAD):
            target = abroad
        elif name in NAMES:
            target = provinces[NAMES[name]]
        else:
            raise ValueError(f"EPSAP: unknown PROVINCIA «{get('PROVINCIA')}»")
        target["groups"][group] += n
        target["functions"][function] += n
        target["types"][kind] += n
        sectors[SECTORS[get("TIPO_ADMINISTRACION").strip()]] += n
    return {"provinces": provinces, "abroad": abroad, "sectors": sectors}


def verify(parsed: dict, published: dict | None = None) -> None:
    """The sector totals against the bulletin's Table 1.6 (PUBLISHED), and the groups against their functions and
    types."""
    published = PUBLISHED if published is None else published
    got = {**parsed["sectors"], "total": sum(parsed["sectors"].values())}
    if got != published:
        raise ValueError(f"EPSAP: the microdata add up to {got}, the bulletin's Table 1.6 to {published}")
    for code, c in [*parsed["provinces"].items(), (ABROAD, parsed["abroad"])]:
        total = sum(c["groups"].values())
        if sum(c["types"].values()) != total or any(
                sum(c["functions"][f] for f in fs) != c["groups"][g] for g, fs in FUNCTIONS.items()):
            raise ValueError(f"EPSAP {code}: groups, functions and types do not agree")


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_zip(path) -> dict[str, list[list[str | None]]]:
    with zipfile.ZipFile(path) as z:
        if XLSX not in z.namelist():
            raise ValueError(f"EPSAP: {path.name} has no {XLSX} ({z.namelist()})")
        return sheets(io.BytesIO(z.read(XLSX)), only={SHEET})


class Epsap(Source):
    info = SourceInfo(
        id="epsap",
        title="Statistical bulletin of the staff of the public administrations (EPSAP), microdata by province",
        publisher="Ministerio para la Transformación Digital y de la Función Pública",
        homepage=PAGE_URL,
        license=LICENSE,
        description="People working for the State, the autonomous communities, the local entities and the public "
        "universities, by the province where they work, administration, body and staff type, from the «Registro "
        "Central de Personal» and the registers it gathers (TGSS affiliation for local entities, SIIU for universities). "
        "Leaves out senior and elected officials, judges and prosecutors, public companies, consortia and foundations. "
        "The map takes the January 2026 edition; its microdata add up to the bulletin's own table by province.",
        used_for=["Public employees lens (per 1,000 residents, by administration)",
                  "Economy advisor: the Public employees section"],
    )

    def fetch(self, force=False):
        self.download(ZIP_URL, ZIP_FILE, force=force, expect_binary=True)
        self.download(PDF_URL, PDF_FILE, force=force, expect_binary=True)

    def process(self):
        zip_path, pdf_path = self.raw_dir / ZIP_FILE, self.raw_dir / PDF_FILE
        book = read_zip(zip_path)
        if SHEET not in book:
            raise ValueError(f"EPSAP: {XLSX} has no sheet {SHEET}")
        parsed = parse(book[SHEET])
        verify(parsed)
        return {
            "vintage": "EPSAP, enero de 2026; revisión de agosto de 2026",  # first clause short: share images keep it whole
            "_files": [ZIP_FILE, PDF_FILE],
            "edition": EDITION, "revision": REVISION, "dates": DATES, "published": PUBLISHED,
            "sha256": {ZIP_FILE: sha256(zip_path), PDF_FILE: sha256(pdf_path)},
            "links": {"page": PAGE_URL, "zip": ZIP_URL, "pdf": PDF_URL, "licence": LICENCE_URL},
            "credit": CREDIT,
            **{k: parsed[k] for k in ("provinces", "abroad")},
        }
