"""The Ministerio de Sanidad's catalogues of hospitals and of out-of-hours urgent care points (DECISIONS F96, F97).

* **Catálogo Nacional de Hospitales** (CNH): every hospital operating on 31 December of the year before the edition,
  with its address, municipality, class (general, specialised, long-stay, mental health…), functional dependency and,
  in its second sheet, whether it works for the public network (concierto). A hospital that belongs to a complex says
  "DC" there (data at complex level): it takes its complex's concierto.
* **Catálogo de Centros de Atención Urgente Extrahospitalaria** (CatDUE): the urgent primary-care points outside
  hospitals (PAC, SUAP, CAC, SAR, CUAP…), with their address, municipality, kind and opening hours as text.
* **Catálogo de Centros de Atención Primaria** (CatCentrosAP, DECISIONS F291): every centro de salud and consultorio
  of the public primary care network, with its basic health zone (zona básica de salud), locality and municipality.
  A consultorio depends on the centro de salud of its zone (RD 1277/2003). No coordinates, no opening hours.

Neither has coordinates: sources/es/health_places.py places them and sources/es/cartociudad.py routes to them. The
ministry's legal notice allows reuse, commercial too, citing the source and the date of the last update
(https://www.sanidad.gob.es/avisoLegal/home.htm). The CNH's PDF edition carries a stricter non-commercial line; only
the Excel edition is used (F96).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from datetime import date
from email.utils import parsedate_to_datetime

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

CNH_YEAR = 2025  # edition: hospitals operating on 31 December of CNH_YEAR - 1
CNH_FILE = f"CNH_{CNH_YEAR}.xlsx"
CNH_URL = ("https://www.sanidad.gob.es/estadEstudios/estadisticas/sisInfSanSNS/ofertaRecursos/hospitales/docs/"
           + CNH_FILE)
CNH_HOME = "https://www.sanidad.gob.es/estadEstudios/estadisticas/sisInfSanSNS/ofertaRecursos/hospitales/home.htm"
DIRECTORY, STRUCTURE = "DIRECTORIO DE HOSPITALES", "ESTRUCTURA FUNCIONAL"
COMPLEX_LEVEL = "DC"  # "datos a nivel de complejo": the hospital's concierto is its complex's

DUE_YEAR = 2026
DUE_FILE = f"{DUE_YEAR}_C-Catalogo_de_disp_urg_txt.zip"
DUE_URL = f"https://www.sanidad.gob.es/estadEstudios/estadisticas/microdatos/CatDUE/{DUE_FILE}"
DUE_HOME = "https://www.sanidad.gob.es/estadisticas/microdatos.do"
DUE_POINTS = "SIAP_DISP_EXTRAS.txt"
# The hours text of a point open round the clock, and nothing more: "24 horas (de 8h a 15h: asistencias solo fuera del
# centro…)" is a point that walks out to patients for part of the day.
ALL_DAY = re.compile(r"\s*24\s*horas\.?\s*", re.IGNORECASE)
NURSING = re.compile(r"\s*cuidados de enfermer", re.IGNORECASE)  # only nursing care
ON_CALL = re.compile(r"locali[sz]ad|lozalizad", re.IGNORECASE)  # a doctor on call, not in the centre, part of the time
# CatDUE's addresses had an abbreviation expansion run inside words: "BUENAVISTA" reads "BUENAVENIDAISTA", "CRUZ"
# "CARRETERAUZ", "ESTRADA" "ESTRAVENIDAESÍAADA" (TR → TRAVESÍA, then AV → AVENIDA). Undone in the reverse order, only
# inside a longer word ("CALLEJÓN" is a word).
EXPANDED = [("AVENIDA", "AV"), ("CALLE(?!J)", "CL"), ("CARRETERA", "CR"), ("TRAVES[IÍ]A", "TR")]


def stale(year: int, today: date | None = None) -> bool:
    """True when the CNH edition is older than last year's (check NOTEs it: a newer one may be out)."""
    return year < (today or date.today()).year - 1


def municipality_of_cnh(code6: str) -> str:
    """The CNH's six-digit municipality code (INE's five plus its check digit) → the INE code."""
    return code6.strip()[:5]


def municipality_of_due(code: str) -> str:
    """CatDUE's municipality code, written without its leading zero ("40010": Abla, 04001 + check digit 0) → the INE
    code."""
    return code.strip().zfill(6)[:5]


def repair_address(s: str) -> str:
    """A CatDUE address with the in-word expansions undone (EXPANDED)."""
    def word(m: re.Match) -> str:
        w = m.group(0)
        for long, short in EXPANDED:
            if not re.fullmatch(long, w, re.IGNORECASE):
                w = re.sub(long, short, w, flags=re.IGNORECASE)
        return w
    return re.sub(r"[^\W\d_]+", word, s)


def updated(entry: dict) -> str:
    """A manifest entry's Last-Modified as the licence asks to cite it ("05-02-2026"), or "" when the server sent
    none."""
    try:
        return parsedate_to_datetime(entry["last_modified"]).strftime("%d-%m-%Y")
    except (KeyError, TypeError, ValueError):
        return ""


def vintage(title: str, manifest: dict, file: str) -> str:
    when = updated(manifest.get(file, {}))
    return f"{title} (actualizado {when})" if when else title


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def hospitals(directory: list[list], structure: list[list]) -> tuple[list[dict], int]:
    """The CNH's directory rows (header first) joined with the concierto of its functional-structure rows by CNH code;
    a concierto of COMPLEX_LEVEL is the complex's (CODIDCOM). Returns (hospitals, how many took their complex's)."""
    head = directory[0]
    col = {name: head.index(name) for name in head}
    shead = structure[0]
    scol = {name: shead.index(name) for name in shead}
    agreement = {r[scol["CODCNH"]]: r[scol["Concierto"]] for r in structure[1:] if r and r[scol["CODCNH"]]}
    out, via_complex = [], 0
    for r in directory[1:]:
        if not r or not r[col["CODCNH"]]:
            continue
        r = r + [None] * (len(head) - len(r))
        code, complex_ = r[col["CODCNH"]], r[col["CODIDCOM"]] or None
        a = agreement.get(code)
        if a == COMPLEX_LEVEL:
            a = agreement.get(complex_) if complex_ else None
            via_complex += 1
        out.append({
            "code": code, "ccn": r[col["CCN"]], "name": (r[col["Nombre Centro"]] or "").strip(),
            "address": (r[col["Dirección"]] or "").strip(), "postcode": r[col["Código Postal"]],
            "municipality": municipality_of_cnh(r[col["Cód. Municipio"]] or ""),
            "municipality_name": (r[col["Municipio"]] or "").strip(),
            "class": r[col["Cód. Clase de Centro"]], "dependency": _int(r[col["Cód. Dep. Funcional"]]),
            "agreement": a, "complex": complex_, "beds": _int(r[col["CAMAS"]]),
        })
    return out, via_complex


class CnhHospitales(Source):
    info = SourceInfo(
        id="cnh_hospitales",
        title=f"Catálogo Nacional de Hospitales {CNH_YEAR} (hospitals operating on 31 December {CNH_YEAR - 1})",
        publisher="Ministerio de Sanidad",
        homepage=CNH_HOME,
        license="Reuse permitted, commercial too, citing the source and the date of its last update (Ministerio de "
        "Sanidad legal notice)",
        description="Every hospital in Spain with its address, municipality, class (general, specialised, long-stay, "
        "mental health), beds, functional dependency (regional health service, other public bodies, private, mutual "
        "insurer, NGO) and concierto with the public network (none, partial, public-use network RUP, substitute). No "
        "coordinates.",
        used_for=["Hospital and Urgent care lenses: the public general hospitals", "«Where would you move?» panel"],
    )

    def fetch(self, force=False):
        self.download(CNH_URL, CNH_FILE, force=force, expect_binary=True)

    def process(self):
        book = sheets(self.raw_dir / CNH_FILE, only={DIRECTORY, STRUCTURE})
        rows, via_complex = hospitals(book[DIRECTORY], book[STRUCTURE])
        if len(rows) < 500:
            raise RuntimeError(f"{CNH_FILE}: only {len(rows)} hospitals in «{DIRECTORY}»")
        title = f"Catálogo Nacional de Hospitales {CNH_YEAR} (31-12-{CNH_YEAR - 1})"
        return {"vintage": vintage(title, read_manifest(self.id), CNH_FILE), "_files": [CNH_FILE],
                "year": CNH_YEAR, "via_complex": via_complex, "hospitals": rows}


def points(text: str) -> list[dict]:
    """The rows of SIAP_DISP_EXTRAS.txt (latin-1 decoded, ';'-separated, no header): id; service; centre; postcode;
    locality; phone; acronym; hours; municipality; service type; address."""
    out = []
    for r in csv.reader(io.StringIO(text), delimiter=";"):
        if len(r) < 11 or not r[0].strip():
            continue
        pid, service, centre, postcode, locality, _phone, kind, hours, muni, _type, address = (v.strip() for v in r[:11])
        out.append({"id": pid, "kind": kind, "service": service, "centre": centre, "address": repair_address(address),
                    "postcode": postcode, "locality": locality, "municipality": municipality_of_due(muni),
                    "hours": hours, "all_day": bool(ALL_DAY.fullmatch(hours)), "nursing": bool(NURSING.match(hours)),
                    "on_call": bool(ON_CALL.search(hours))})
    return out


class UrgenciasExtrahospitalarias(Source):
    info = SourceInfo(
        id="sanidad_urgencias",
        title=f"Catálogo de Centros de Atención Urgente Extrahospitalaria {DUE_YEAR} (microdata)",
        publisher="Ministerio de Sanidad",
        homepage=DUE_HOME,
        license="Reuse permitted, commercial too, citing the source and the date of its last update (Ministerio de "
        "Sanidad legal notice)",
        description="The out-of-hours urgent primary-care points of the public health services (PAC, SUAP, CAC, SAR, "
        "CUAP and others), with their centre, address, municipality, kind and opening hours as written by each region. "
        "Most open evenings, nights and weekends only. No coordinates.",
        used_for=["Urgent care lens: the urgent care points"],
    )

    def fetch(self, force=False):
        self.download(DUE_URL, DUE_FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / DUE_FILE) as z:
            rows = points(z.read(DUE_POINTS).decode("latin-1"))
        if len(rows) < 1000:
            raise RuntimeError(f"{DUE_FILE}: only {len(rows)} points in {DUE_POINTS}")
        title = f"Catálogo de Centros de Atención Urgente Extrahospitalaria {DUE_YEAR}"
        return {"vintage": vintage(title, read_manifest(self.id), DUE_FILE),
                "_files": [DUE_FILE], "year": DUE_YEAR, "points": rows}


AP_YEAR = 2026
AP_FILE = f"{AP_YEAR}_C__Catalogo_de_Centros_AP_txt.zip"
AP_URL = f"https://www.sanidad.gob.es/estadEstudios/estadisticas/microdatos/CatCentrosAP/{AP_FILE}"
AP_HOME = "https://www.sanidad.gob.es/ciudadanos/prestaciones/centrosServiciosSNS/centrosSalud/home.htm"
AP_CENTRES, AP_ZONES, AP_MUNICIPALITIES = "SIAP_CENTROS.txt", "SIAP_ZONABASICA.txt", "CH_MUNICIPIOS.txt"
HEALTH_CENTRE, CONSULTORIO = "1", "2"  # SIAP_TIPOCENTRO
# A zone that is only a locality attached to another one: «Localidad adscrita a la ZONA BÁSICA: X».
ADSCRIBED = re.compile(r"^\s*localidad\s+adscrita\s+a\s+la\s+zona\s+b[aá]sica\s*:\s*(.+?)\s*$", re.IGNORECASE)
AP_MIN_CS, AP_MIN_CONSULTORIOS = 2500, 9000  # process() fails below these: a truncated or changed file


def _rows(text: str, width: int) -> list[list[str]]:
    """The ';'-separated rows of a catalogue file with at least `width` columns and a first value, stripped."""
    return [[v.strip() for v in r] for r in csv.reader(io.StringIO(text), delimiter=";")
            if len(r) >= width and r[0].strip()]


def centres(text: str) -> list[dict]:
    """The rows of SIAP_CENTROS.txt (latin-1 decoded, ';'-separated, no header): id; area; zone; type (1 centro de
    salud, 2 consultorio); name; CCN-REGCESS code; address; locality; phone; teaching accreditation; municipality (INE
    code and check digit, without its leading zero: municipality_of_due); postcode; managing body; management mode
    (1 direct public, 2 other public, 3 private)."""
    return [{"id": r[0], "zone": r[2], "type": r[3], "name": r[4], "locality": r[7],
             "municipality": municipality_of_due(r[10]), "management": r[13]} for r in _rows(text, 14)]


def zones(text: str) -> list[dict]:
    """The rows of SIAP_ZONABASICA.txt: id; area; name."""
    return [{"id": r[0], "area": r[1], "name": r[2]} for r in _rows(text, 3)]


def municipality_list(text: str) -> dict[str, str]:
    """CH_MUNICIPIOS.txt (code with check digit, without its leading zero; province; name) → {INE code: name}: every
    municipality, with a centre or without."""
    return {municipality_of_due(r[0]): r[2] for r in _rows(text, 3)}


def fold(s: str) -> str:
    """A name without accents, case or extra spaces, to match zone names and localities."""
    plain = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def adscribed(zone_rows: list[dict]) -> dict[str, str]:
    """{id of an «Localidad adscrita a la ZONA BÁSICA: X» zone: id of the one zone named X}, names compared folded
    across all of Spain. Raises when X names no zone or more than one."""
    by_name: dict[str, list[str]] = {}
    for z in zone_rows:
        if not ADSCRIBED.match(z["name"]):
            by_name.setdefault(fold(z["name"]), []).append(z["id"])
    out = {}
    for z in zone_rows:
        if m := ADSCRIBED.match(z["name"]):
            hits = by_name.get(fold(m.group(1)), [])
            if len(hits) != 1:
                raise RuntimeError(f"{AP_ZONES}: zone {z['id']} «{z['name']}» matches {len(hits)} zones by name")
            out[z["id"]] = hits[0]
    return out


def primary_care(files: dict[str, str]) -> dict:
    """The catalogue's files (name → latin-1 text) as {centres, zones (each with `target`, the zone it is attached
    to, or its own id), municipalities}. Fails on a file that looks truncated or does not join up."""
    rows, zone_rows = centres(files[AP_CENTRES]), zones(files[AP_ZONES])
    munis = municipality_list(files[AP_MUNICIPALITIES])
    kinds = {k: sum(1 for c in rows if c["type"] == k) for k in (HEALTH_CENTRE, CONSULTORIO)}
    if kinds[HEALTH_CENTRE] < AP_MIN_CS or kinds[CONSULTORIO] < AP_MIN_CONSULTORIOS:
        raise RuntimeError(f"{AP_FILE}: only {kinds[HEALTH_CENTRE]} centros de salud and {kinds[CONSULTORIO]} "
                           f"consultorios in {AP_CENTRES}")
    ids = {z["id"] for z in zone_rows}
    if lost := sorted({c["zone"] for c in rows} - ids):
        raise RuntimeError(f"{AP_CENTRES}: zones {lost[:5]} are not in {AP_ZONES}")
    if lost := sorted({c["municipality"] for c in rows} - set(munis)):
        raise RuntimeError(f"{AP_CENTRES}: municipalities {lost[:5]} are not in {AP_MUNICIPALITIES}")
    target = adscribed(zone_rows)
    return {"centres": [c for c in rows if c["type"] in (HEALTH_CENTRE, CONSULTORIO)],
            "zones": {z["id"]: {"name": z["name"], "target": target.get(z["id"], z["id"])} for z in zone_rows},
            "municipalities": munis}


def ap_updated(manifest: dict) -> str:
    """The catalogue's Last-Modified as its licence asks to cite it ("05-02-2026"). Raises when the download recorded
    none: the lens cannot cite the catalogue without it."""
    if not (when := updated(manifest.get(AP_FILE, {}))):
        raise RuntimeError(f"{AP_FILE}: the server sent no Last-Modified, and the licence asks to cite the date of the "
                           "last update; fetch it again")
    return when


class CentrosAtencionPrimaria(Source):
    info = SourceInfo(
        id="sanidad_atencion_primaria",
        title=f"Catálogo de Centros de Atención Primaria {AP_YEAR} (microdata)",
        publisher="Ministerio de Sanidad",
        homepage=AP_HOME,
        license="Reuse permitted, commercial too, citing the source and the date of its last update (Ministerio de "
        "Sanidad legal notice)",
        description="Every health centre (centro de salud) and local clinic (consultorio) of the public primary care "
        "network, with its basic health zone, locality and municipality, and the full list of municipalities. A local "
        "clinic depends on the health centre of its zone (RD 1277/2003). No coordinates and no opening hours.",
        used_for=["«The visiting doctor» lens: health centre, local clinic or neither in each municipality"],
    )

    def fetch(self, force=False):
        self.download(AP_URL, AP_FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / AP_FILE) as z:
            files = {n: z.read(n).decode("latin-1") for n in (AP_CENTRES, AP_ZONES, AP_MUNICIPALITIES)}
        title, manifest = f"Catálogo de Centros de Atención Primaria {AP_YEAR}", read_manifest(self.id)
        return {"vintage": vintage(title, manifest, AP_FILE), "_files": [AP_FILE], "year": AP_YEAR,
                "updated": ap_updated(manifest), **primary_care(files)}
