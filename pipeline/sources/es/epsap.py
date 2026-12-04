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
  PDF is the bulletin itself; it is not parsed: its Table 1.6 (staff by province and administration, p. 11) is copied
  into TABLE_1_6, row by row, and its total row into PUBLISHED. The microdata must give every row of it, sector by
  sector. A new edition means new URLs and a new table; process() fails until they agree. The vintage and the credit
  carry each file's Last-Modified from the manifest (the licence asks for the date of the last update): the microdata
  and the PDF are updated on different days.
* **Groups** (E566, our regrouping): universities (TIPO_ORGANISMO «UNIVERSIDADES …», in the State and the community
  sector), the State without them, the communities without them and the local entities. Each group splits into
  functions by TIPO_ORGANISMO or SUBTIPO_ADMINISTRACION through explicit tables; a value outside them fails. The staff
  types are TIPO_PERSONAL (funcionario de carrera, laboral, otro personal: interinos, eventuales, en prácticas).
* **Universities** (E601): the bulletin puts each university (NOMBRE_ORGANISMO) whole in one province, campuses in other
  provinces included, and does not say on what basis: the University of the Basque Country in Álava, Castilla-La
  Mancha in Toledo. UNIVERSITY_PROVINCES pins the province of each one; a university that is new or that changes
  province fails. One is plainly wrong: the Universitat de València sits in Alicante, where it has no campus. MOVED
  takes it to Valencia after the check against Table 1.6, and `corrections` says so.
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

from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .aemet_normales import MONTHS
from .provinces import PROVINCES, fold_name

EDITION = "2026-01"  # the bulletin's reference month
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
# The bulletin's Table 1.6 (PDF p. 11): each province's people (State, community and local sectors; «-» is 0) and
# its total row. The microdata must give every row.
TABLE_1_6 = {
    "01": (1_698, 28_313, 7_484), "02": (4_484, 17_404, 6_289), "03": (10_972, 72_311, 21_426),
    "04": (7_547, 29_308, 7_665), "05": (4_692, 6_764, 3_380), "06": (9_209, 37_768, 15_169),
    "07": (10_789, 46_066, 17_504), "08": (17_954, 183_678, 63_574), "09": (4_926, 14_620, 4_815),
    "10": (5_192, 19_093, 9_759), "11": (24_336, 45_231, 14_078), "12": (4_116, 22_552, 8_452),
    "13": (3_985, 21_798, 8_972), "14": (8_765, 31_490, 10_406), "15": (13_127, 55_047, 9_553),
    "16": (1_691, 8_485, 4_131), "17": (2_654, 28_385, 11_768), "18": (8_217, 44_390, 15_597),
    "19": (2_109, 10_457, 3_842), "20": (2_762, 29_078, 10_018), "21": (4_146, 21_682, 9_402),
    "22": (3_311, 10_852, 4_889), "23": (6_856, 25_839, 10_260), "24": (7_801, 18_392, 7_059),
    "25": (2_169, 21_013, 7_500), "26": (3_072, 16_407, 2_572), "27": (2_823, 15_584, 4_139),
    "28": (163_495, 236_625, 56_841), "29": (12_626, 57_516, 19_630), "30": (17_432, 71_345, 13_876),
    "31": (4_093, 35_572, 7_496), "32": (2_540, 13_571, 4_764), "33": (8_929, 51_088, 9_689),
    "34": (2_177, 6_417, 2_271), "35": (14_706, 50_459, 15_107), "36": (9_924, 35_930, 7_283),
    "37": (4_834, 16_941, 5_383), "38": (9_455, 46_950, 18_439), "39": (4_615, 29_451, 5_721),
    "40": (2_585, 6_467, 3_451), "41": (19_229, 82_299, 27_705), "42": (1_519, 5_202, 1_793),
    "43": (2_601, 31_896, 12_918), "44": (1_386, 8_320, 3_305), "45": (5_284, 34_849, 12_242),
    "46": (21_233, 94_708, 30_617), "47": (6_955, 26_286, 6_497), "48": (4_448, 48_961, 15_434),
    "49": (1_602, 7_210, 2_785), "50": (17_901, 47_490, 11_948), "51": (8_731, 1_439, 0), "52": (9_157, 1_274, 0),
    "EXTRANJERO": (9_694, 0, 0),
}
PUBLISHED = {"estado": 546_554, "comunidad": 1_930_273, "local": 594_898, "total": 3_071_725}
# Reference dates of the edition (Anexo I, pp. 51-55).
DATES = {"general": "2026-01-01", "cataluna_ccaa": "2025-07-01", "universities": "2024-12-31", "tgss": "2025-12-15"}

COUNT = "Suma de Num_NIF"
COLUMNS = ("TIPO_ADMINISTRACION", "SUBTIPO_ADMINISTRACION", "TIPO_ORGANISMO", "NOMBRE_ORGANISMO", "PROVINCIA",
           "TIPO_PERSONAL", COUNT)
ABROAD = "EXTRANJERO"
SECTORS = {"SECTOR PUBLICO DEL ESTADO": "estado", "SECTOR PUBLICO DE LAS COMUNIDADES AUTONOMAS": "comunidad",
           "SECTOR PUBLICO DE LAS ENTIDADES LOCALES": "local"}
UNIVERSITIES = "UNIVERSIDADES"  # in TIPO_ORGANISMO, either sector
# The province the bulletin gives each university (NOMBRE_ORGANISMO), all of its staff in it: a pin, so that a new
# university or a change of province fails instead of moving people silently.
UNIVERSITY_PROVINCES = {
    "A CORUÑA": "15", "ALCALA": "28", "ALICANTE": "03", "ALMERIA": "04", "AUTONOMA DE BARCELONA": "08",
    "AUTONOMA DE MADRID": "28", "BARCELONA": "08", "BURGOS": "09", "CADIZ": "11", "CANTABRIA": "39",
    "CARLOS III DE MADRID": "28", "CASTILLA-LA MANCHA": "45", "COMPLUTENSE DE MADRID": "28", "CORDOBA": "14",
    "EXTREMADURA": "06", "GIRONA": "17", "GRANADA": "18", "HUELVA": "21", "ILLES BALEARS (LES)": "07",
    "INTERNACIONAL DE ANDALUCIA": "41", "JAEN": "23", "JAUME I DE CASTELLON": "12", "LA LAGUNA": "38",
    "LA RIOJA": "26", "LAS PALMAS DE GRAN CANARIA": "35", "LEON": "24", "LLEIDA": "25", "MALAGA": "29",
    "MIGUEL HERNANDEZ DE ELCHE": "03", "MURCIA": "30", "NACIONAL DE EDUCACION A DISTANCIA": "28", "OVIEDO": "33",
    "PABLO DE OLAVIDE": "41", "PAIS VASCO/EUSKAL HERRIKO UNIBERTSITATEA": "01", "POLITECNICA DE CARTAGENA": "30",
    "POLITECNICA DE CATALUNYA": "08", "POLITECNICA DE MADRID": "28", "POLITÈCNICA DE VALÈNCIA": "46",
    "POMPEU FABRA": "08", "PUBLICA DE NAVARRA": "31", "REY JUAN CARLOS": "28", "ROVIRA I VIRGILI": "43",
    "SALAMANCA": "37", "SANTIAGO DE COMPOSTELA": "15", "SEVILLA": "41", "VALLADOLID": "47",
    "VALÈNCIA (ESTUDI GENERAL)": "03", "VIGO": "36", "ZARAGOZA": "50",
}
# The universities this map moves, to the province where all of their campuses are (E601): the Universitat de València
# has none in Alicante. Applied after the check against Table 1.6.
MOVED = {"VALÈNCIA (ESTUDI GENERAL)": "46"}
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
if sorted(TABLE_1_6) != sorted([*PROVINCES, ABROAD]):
    raise AssertionError("epsap.TABLE_1_6 must have the 52 provinces and EXTRANJERO")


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


def add(target: dict, other: dict, sign: int = 1) -> None:
    for k in target:
        for key, v in other[k].items():
            target[k][key] += sign * v


def parse(rows: list[list[str | None]]) -> dict:
    """The Datos sheet → {provinces: {code: counts}, abroad: counts, sectors: {code | ABROAD: {sector: people}},
    moved: {university: counts}}, counts being {groups, functions, types}, each person in the province the bulletin
    gives. The sectors are the bulletin's administrations (universities inside), as Table 1.6 has them; `moved` holds
    the staff of the MOVED universities for correct()."""
    if not rows:
        raise ValueError("EPSAP: empty sheet")
    head = [(c or "").strip() for c in rows[0]]
    if missing := [c for c in COLUMNS if c not in head]:
        raise ValueError(f"EPSAP: columns missing {missing}")
    col = {c: head.index(c) for c in COLUMNS}
    provinces = {c: empty() for c in sorted(PROVINCES)}
    abroad = empty()
    sectors = {c: dict.fromkeys(SECTORS.values(), 0) for c in [*provinces, ABROAD]}
    moved = {u: empty() for u in MOVED}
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
            code, target = ABROAD, abroad
        elif name in NAMES:
            code = NAMES[name]
            target = provinces[code]
        else:
            raise ValueError(f"EPSAP: unknown PROVINCIA «{get('PROVINCIA')}»")
        one = {"groups": {group: n}, "functions": {function: n}, "types": {kind: n}}
        add(target, one)
        sectors[code][SECTORS[get("TIPO_ADMINISTRACION").strip()]] += n
        if group == "universidades":
            university = (get("NOMBRE_ORGANISMO") or "").strip()
            if UNIVERSITY_PROVINCES.get(university) != code:
                raise ValueError(f"EPSAP: university «{university}» in {code}, pinned to "
                                 f"{UNIVERSITY_PROVINCES.get(university, 'no province')} (UNIVERSITY_PROVINCES)")
            if university in moved:
                add(moved[university], one)
    return {"provinces": provinces, "abroad": abroad, "sectors": sectors, "moved": moved}


def verify(parsed: dict, table: dict | None = None, published: dict | None = None) -> None:
    """Every row of the bulletin's Table 1.6 (TABLE_1_6, its total row PUBLISHED) against the microdata, sector by
    sector, before any correction; and the groups against their functions and types."""
    table = TABLE_1_6 if table is None else table
    published = PUBLISHED if published is None else published
    sums = [sum(row[i] for row in table.values()) for i in range(3)]
    if [*sums, sum(sums)] != [published[k] for k in (*SECTORS.values(), "total")]:
        raise ValueError(f"EPSAP: the rows of Table 1.6 add up to {sums}, its total row to {published}")
    for code, row in table.items():
        got = tuple(parsed["sectors"][code][s] for s in SECTORS.values())
        if got != tuple(row):
            raise ValueError(f"EPSAP {code}: the microdata give {got}, the bulletin's Table 1.6 {tuple(row)}")
    for code, c in [*parsed["provinces"].items(), (ABROAD, parsed["abroad"])]:
        total = sum(c["groups"].values())
        if sum(c["types"].values()) != total or any(
                sum(c["functions"][f] for f in fs) != c["groups"][g] for g, fs in FUNCTIONS.items()):
            raise ValueError(f"EPSAP {code}: groups, functions and types do not agree")


def correct(parsed: dict) -> list[dict]:
    """Moves the MOVED universities out of the province the bulletin gives them; the corrections, for the notes."""
    out = []
    for university, to in MOVED.items():
        counts, src = parsed["moved"][university], UNIVERSITY_PROVINCES[university]
        if people := sum(counts["groups"].values()):
            add(parsed["provinces"][src], counts, -1)
            add(parsed["provinces"][to], counts)
            out.append({"university": university, "from": src, "to": to, "people": people})
    return out


def updated(manifest: dict) -> dict:
    """Each file's Last-Modified as an ISO day; the licence asks for the date of the last update."""
    days = {k: last_modified_day(manifest.get(f, {})) for k, f in (("zip", ZIP_FILE), ("pdf", PDF_FILE))}
    if None in days.values():
        raise RuntimeError("epsap: no Last-Modified in the manifest (fetch epsap --force); the licence needs the "
                           "update date")
    return days


def day_text(iso: str) -> str:
    """«17 de julio de 2026»."""
    return f"{int(iso[8:])} de {MONTHS[int(iso[5:7]) - 1]} de {iso[:4]}"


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
        "The map takes the January 2026 edition; its microdata give every row of the bulletin's own table by province. "
        "The map moves the Universitat de València, which the bulletin puts in Alicante, to Valencia.",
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
        corrections = correct(parsed)
        days = updated(read_manifest(self.id))
        zip_day, pdf_day = (day_text(days[k]) for k in ("zip", "pdf"))
        return {
            # first clause short: share images keep it whole
            "vintage": f"EPSAP, enero de 2026; microdatos del {zip_day}, PDF del {pdf_day}",
            "_files": [ZIP_FILE, PDF_FILE],
            "edition": EDITION, "updated": days, "dates": DATES, "published": PUBLISHED,
            "table_1_6": {c: sum(row) for c, row in TABLE_1_6.items()}, "corrections": corrections,
            "sha256": {ZIP_FILE: sha256(zip_path), PDF_FILE: sha256(pdf_path)},
            "links": {"page": PAGE_URL, "zip": ZIP_URL, "pdf": PDF_URL, "licence": LICENCE_URL},
            "credit": CREDIT,
            **{k: parsed[k] for k in ("provinces", "abroad")},
        }
