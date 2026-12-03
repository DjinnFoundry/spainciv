"""Status of Spain's groundwater bodies in the hydrological plans of the third cycle, 2022-2027 (MITECO, Dirección
General del Agua).

Two files of the Ministry:

* The shapefile «Estado de las masas de agua subterránea PHC (2022-2027)» (ZIP, members dated 2025-07-08; the
  download page says «Actualización 15/06/2025», scale 1:25.000): the 804 bodies of the peninsula, the Balearic and
  Canary Islands, Ceuta and Melilla, polygons in ETRS89 longitude and latitude, with a table in UTF-8. The file link
  answers with an ALTCHA challenge page, not the file, so it is downloaded by hand from the IDE page and put in
  data/raw/miteco_masas_subterraneas/; `fetch` records it in the manifest (core.fetch.adopt) and refuses bytes that
  are not the pinned ones. It never tries to solve the challenge. Licence: the page's conditions, free use citing
  «© Ministerio para la Transición Ecológica y el Reto Demográfico»; the dataset's CKAN record says CC BY 4.0.
* The CSV groundwaterbody-estado-masas.csv of the open-data catalogue (WISE reporting schema, ';' separated, CC BY 4.0):
  the same 804 codes. Every status, assessment year, confidence and deadline of the shapefile must equal its row, so
  a revised file that drifts fails the run. Its English district names (euRBDCode) name the districts in English. Its
  server sends no intermediate certificate: tls.FNMT_COMPONENTES carries FNMT's.

The table's fields (MITECO metadata PDF EstadoGlobalMasaAguaSub_2027.pdf; definitions of RD 907/2007, art. 3):

* `CodMasa`, `NomMasa`: code and name of the body; `CodDemarc`, `NomDemarc`: its river basin district (the name is cut
  at 32 characters: «DISTRITO DE CUENCA FLUVIAL DE CA»).
* Quantitative status: `EstCuCod` (2 good, 3 poor, U unknown) and `EstCuDesc` (Bueno / Malo). Poor means that the
  long-term extraction exceeds the available resource, or that it alters the rivers and wetlands linked to the body, or
  lets salt water or other intrusions in. `AnValCu` is the year or period assessed, `NivConfCu` the confidence (Alto,
  Medio, Bajo, Sin información), `FBueEstCu` the deadline for good status in the plan.
* Chemical status: the same fields with `Qu`. Poor means that the water breaks the quality standards or shows saline
  or other intrusion.
* `EstGlobal`: the worse of the two. `ImpExtr`, `ImpCSal`: impacts recorded, extraction over the available resource
  and saline intrusion (1 = yes).

`process` reads the zip in memory (never extracted), checks its five members and their sizes, the .prj and the .cpg,
pairs the table with the polygons (core.shp.polygons), and fails on a status whose code and text disagree, a global
status that is not the worse of the two, an unknown code, a duplicate body, a name that is a code or any difference
from the CSV. Names stay in Spanish in both languages (they are proper names); capitals are title-cased
(names.title_es, with NAME_CASE where the article belongs to the place), a doubled «X\\nX» is read once, and the
four bodies the table names by code take the CSV's name. Rings are simplified to SIMPLIFY degrees (about 50 m,
core.geo.simplify). Rules: DECISIONS.md F150, F151, A135.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile

from ...core.fetch import adopt, read_manifest, sha256_of
from ...core.geo import simplify
from ...core.source import Source, SourceInfo
from ...core.dbf import records
from ...core.shp import polygons
from .names import title_es
from .tls import FNMT_COMPONENTES

PAGE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/estado-masas-agua-phc-2022-2027.html"
ZIP_URL = "https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=estado-masas-sub2027.zip"
ZIP = "estado-masas-sub2027.zip"
ZIP_SHA256 = "81ae5142bcd4ce06ff8b28fed1469ef483eb0bc3a1ad0d13073710f20147f199"
CSV_URL = ("https://catalogo.datosabiertos.miteco.gob.es/catalogo/dataset/9e27a165-12c6-44fa-8930-9533afa143c4/"
           "resource/1808cb57-4f3b-4311-88b6-2ac857be2f31/download/groundwaterbody-estado-masas.csv")
CSV = "groundwaterbody-estado-masas.csv"
BY_HAND = ("{file} is missing. MITECO's download link asks for an ALTCHA challenge, so download it by hand: open {page}, "
           "click «Archivo Shapefile del Estado de las masas de agua subterránea PHC (2022-2027) (45,6 MB)», solve the "
           "challenge in the browser and put the file in {dir} (DECISIONS.md F150).")
STEM = "EstadoMasasAguaSub_2022-2027"
MEMBERS = {f"{STEM}.{ext}" for ext in ("shp", "shx", "dbf", "prj", "cpg")}
MAX_MEMBER = 200_000_000  # bytes; the .shp is 63 MB
PRJ = ('GEOGCS["GCS_ETRS_1989",DATUM["D_ETRS_1989",SPHEROID["GRS_1980",6378137.0,298.257222101]],'
       'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')
UPDATED = "2025-06-15"  # «Actualización 15/06/2025» on the download page
PLAN = "2022-2027"
VINTAGE = "PHC 2022-2027 (15 June 2025)"
SIMPLIFY = 0.0005  # degrees, about 50 m (the SIU polygons' precedent)
DIGITS = 6

STATUS = {"2": "bueno", "3": "malo", "U": None}  # EstCuCod / EstQuCod
STATUS_TEXT = {"2": "Bueno", "3": "Malo"}  # what EstCuDesc / EstQuDesc must say for each code
CONFIDENCE = {"Sin información": 0, "Bajo": 1, "Medio": 2, "Alto": 3}  # the CSV codes them 0-3
TARGET = {"2016-2021": "2016-2021", "2022-2027": "2022-2027", "Posterior 2027": "posterior_2027",
          "Objetivos menos rigurosos ya alcanzados": "menos_rigurosos"}
CSV_TARGET = {"2021 or earlier": "2016-2021", "2022--2027": "2022-2027", "Beyond 2027": "posterior_2027",
              "Less stringent objectives already achieved": "menos_rigurosos"}
# NomDemarc is cut at 32 characters («DISTRITO DE CUENCA FLUVIAL DE CA»); the official name of this district.
DISTRICT_NAMES = {"ES100": "Distrito de Cuenca Fluvial de Cataluña"}
# Names whose article belongs to the place («El Saltador»; La Galera, a municipality of Tarragona), which title_es
# lowers after «de». Only the case may differ from the table's name (test_miteco_masas_subterraneas).
NAME_CASE = {"ES060MSBT060-001": "Cubeta de El Saltador", "ES091MSBT102": "Plana de La Galera",
             "ES091MSBT103": "Mesozoico de La Galera"}
# A name that is a code («ES70FV001», as the table names the four bodies of Fuerteventura).
CODE_NAME = re.compile(r"ES\d{2}[A-Z]{2}\d{3}", re.IGNORECASE)


def _field(kind: str, suffix: str) -> str:
    """'cod', 'Cu' → 'EstCuCod'; the table puts the Cu/Qu suffix inside the status fields' names."""
    return {"cod": f"Est{suffix}Cod", "desc": f"Est{suffix}Desc", "year": f"AnVal{suffix}", "conf": f"NivConf{suffix}",
            "target": f"FBueEst{suffix}"}[kind]


TABLE_FIELDS = ["CodMasa", "NomMasa", "CodDemarc", "NomDemarc", "ImpExtr", "ImpCSal", "EstGlobal",
                *(_field(k, s) for s in ("Cu", "Qu") for k in ("cod", "desc", "year", "conf", "target"))]


def clean_name(name: str) -> str:
    """A body's name as it reads: a name the table writes twice on two lines («Formentera\\nFormentera») once, spacing
    tidied, and a name in capitals title-cased («CAMPO DE DALÍAS-SIERRA DE GÁDOR» → «Campo de Dalías-Sierra de
    Gádor»)."""
    lines = [" ".join(line.split()) for line in name.splitlines() if line.strip()]
    if len(set(lines)) == 1:
        lines = lines[:1]
    out = " ".join(lines)
    return title_es(out) if out.isupper() else out


def looks_like_code(name: str, code: str) -> bool:
    """True when a body's name is a code: one like «ES70FV001», or the tail of its own code."""
    return bool(CODE_NAME.fullmatch(name)) or code.upper().endswith(name.upper())


def body_name(row: dict, csv_row: dict | None = None) -> str:
    """A body's name: NAME_CASE's, else the table's (clean_name); where the table gives a code, the CSV's
    groundwaterBodyName, which is Spanish for those bodies («Masa Oeste»). Fails on a name that is still a code."""
    code = row["CodMasa"]
    name = NAME_CASE.get(code) or clean_name(row["NomMasa"])
    if looks_like_code(name, code) and csv_row:
        name = clean_name(csv_row["groundwaterBodyName"])
    if looks_like_code(name, code):
        raise ValueError(f"{code}: its name {name!r} is a code, in the table and in {CSV}")
    return name


def district_name(code: str, name: str) -> str:
    return DISTRICT_NAMES.get(code) or title_es(" ".join(name.split()))


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).upper()


def english_district(eu_rbd: str, spanish: str) -> str:
    """The CSV's euRBDCode ('ES020 - DOURO', 'ES064 - TINTO, ODIEL AND PIEDRAS') as an English name: 'Douro', 'Tinto,
    Odiel and Piedras'. Where the English is the Spanish name without its accents ('ES080 - JUCAR'), the Spanish name
    with them: 'Júcar'. «River Basin District» goes unless the Spanish name says «Distrito» too (ES100)."""
    words = eu_rbd.split(" - ", 1)[1].strip()
    if _plain(words) == _plain(spanish):
        return spanish
    if not spanish.startswith("Distrito"):  # 'MINHO-SIL RIVER BASIN DISTRICT' → 'Minho-Sil', as the Spanish 'Miño-Sil'
        words = words.removesuffix(" RIVER BASIN DISTRICT")
    return " ".join(w.lower() if w in ("AND", "OF") else "-".join(p.capitalize() for p in w.split("-"))
                    for w in words.split())


def year_text(v: str) -> str:
    """'2015--2019' → '2015-2019'; '2018' stays."""
    return re.sub(r"-+", "-", v.strip())


def status(row: dict, suffix: str) -> str | None:
    """'bueno', 'malo' or None (unknown) from a status code, failing when the text disagrees or the code is unknown."""
    code, text = row[_field("cod", suffix)], row[_field("desc", suffix)]
    if code not in STATUS:
        raise ValueError(f"{row['CodMasa']}: unknown status code {_field('cod', suffix)}={code!r}")
    # a known status must say its word; an unknown one (U) must say neither
    if (text != STATUS_TEXT[code]) if code in STATUS_TEXT else (text in STATUS_TEXT.values()):
        raise ValueError(f"{row['CodMasa']}: {_field('cod', suffix)}={code} but {_field('desc', suffix)}={text!r}")
    return STATUS[code]


def lookup(table: dict, value: str, what: str, code: str):
    if value not in table:
        raise ValueError(f"{code}: unknown {what} {value!r}")
    return table[value]


def body(row: dict, csv_row: dict | None = None) -> dict:
    """A table row as the interim's body (without rings); `csv_row` names it when the table gives a code."""
    code = row["CodMasa"]
    quant, chem = status(row, "Cu"), status(row, "Qu")
    worse = "Malo" if "malo" in (quant, chem) else "Bueno" if (quant, chem) == ("bueno", "bueno") else None
    if worse and row["EstGlobal"] != worse:
        raise ValueError(f"{code}: EstGlobal={row['EstGlobal']!r} is not the worse of {quant} and {chem}")
    flag = lambda f: lookup({"0": False, "1": True}, row[f], f, code)
    return {
        "code": code, "name": body_name(row, csv_row), "district": row["CodDemarc"],
        "quant": quant, "chem": chem,
        "quant_conf": lookup(CONFIDENCE, row["NivConfCu"], "NivConfCu", code),
        "chem_conf": lookup(CONFIDENCE, row["NivConfQu"], "NivConfQu", code),
        "quant_year": year_text(row["AnValCu"]), "chem_year": year_text(row["AnValQu"]),
        "quant_target": lookup(TARGET, row["FBueEstCu"], "FBueEstCu", code),
        "chem_target": lookup(TARGET, row["FBueEstQu"], "FBueEstQu", code),
        "extraction_impact": flag("ImpExtr"), "saline_impact": flag("ImpCSal"),
    }


def read_csv(text: str) -> dict[str, dict]:
    """The CSV's rows by body code."""
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"))
    out = {}
    for r in rows:
        code = r["euGroundWaterBodyCode"].strip()
        if code in out:
            raise ValueError(f"{CSV}: {code} twice")
        out[code] = r
    return out


def cross_check(bodies: list[dict], rows: dict[str, dict]) -> None:
    """Fail unless the CSV has exactly the shapefile's codes, with the same statuses, years, confidences and
    deadlines."""
    codes = {b["code"] for b in bodies}
    if codes != set(rows):
        raise ValueError(f"{CSV}: codes differ from the shapefile's: only in the shapefile "
                         f"{sorted(codes - set(rows))[:5]}, only in the CSV {sorted(set(rows) - codes)[:5]}")
    bad = []
    for b in bodies:
        r = rows[b["code"]]
        for key, mine in (("Quantitative", "quant"), ("Chemical", "chem")):
            theirs = {
                "status": STATUS.get(r[f"gw{key}StatusValue"].strip(), "?"),
                "year": year_text(r[f"gw{key}AssessmentYear"]),
                "conf": int(r[f"gw{key}AssessmentConfidence"]) if r[f"gw{key}AssessmentConfidence"].strip().isdigit()
                else None,
                "target": CSV_TARGET.get(r[f"gw{key}StatusExpectedAchievementDate"].strip(), "?"),
            }
            ours = {"status": b[mine], "year": b[f"{mine}_year"], "conf": b[f"{mine}_conf"],
                    "target": b[f"{mine}_target"]}
            bad += [f"{b['code']} {mine} {k}: {ours[k]!r} ≠ {theirs[k]!r}" for k in ours if ours[k] != theirs[k]]
    if bad:
        raise ValueError(f"{CSV}: {len(bad)} differences from the shapefile, e.g. {bad[:5]}")


def districts(bodies: list[dict], rows: list[dict], csv_rows: dict[str, dict]) -> dict[str, dict]:
    """{district code: {"es", "en"}}: Spanish from the table (one name per code), English from the CSV."""
    out: dict[str, dict] = {}
    for b, row in zip(bodies, rows):
        es = district_name(b["district"], row["NomDemarc"])
        eu = csv_rows[b["code"]]["euRBDCode"].strip()
        if not eu.startswith(b["district"] + " - "):
            raise ValueError(f"{b['code']}: district {b['district']} in the shapefile, {eu!r} in the CSV")
        d = {"es": es, "en": english_district(eu, es)}
        if out.setdefault(b["district"], d) != d:
            raise ValueError(f"district {b['district']} named {out[b['district']]} and {d}")
    return out


def read_zip(path) -> tuple[list[dict], list]:
    """(table rows, polygons) of the zip, read in memory."""
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = {i.filename for i in infos}
        if names != MEMBERS or len(infos) != len(MEMBERS):
            raise ValueError(f"{ZIP}: members {sorted(names)}, expected {sorted(MEMBERS)}")
        if big := [i.filename for i in infos if i.file_size > MAX_MEMBER]:
            raise ValueError(f"{ZIP}: members over {MAX_MEMBER} bytes: {big}")
        prj = z.read(f"{STEM}.prj").decode("ascii", "replace").strip()
        if prj != PRJ:
            raise ValueError(f"{ZIP}: the .prj is not ETRS89 geographic: {prj[:120]!r}")
        cpg = z.read(f"{STEM}.cpg").decode("ascii", "replace").strip().upper()
        if cpg not in ("UTF-8", "UTF8"):
            raise ValueError(f"{ZIP}: the .cpg says {cpg!r}, UTF-8 expected")
        with z.open(f"{STEM}.dbf") as f:
            rows = list(records(f, TABLE_FIELDS, encoding="utf-8"))
        with z.open(f"{STEM}.shp") as f:
            shapes = list(polygons(f))
    if len(rows) != len(shapes):
        raise ValueError(f"{ZIP}: {len(rows)} table rows and {len(shapes)} shapes")
    return rows, shapes


def parse(rows: list[dict], shapes: list, csv_rows: dict[str, dict], tol: float = SIMPLIFY) -> dict:
    """The interim document from the table rows, their polygons and the CSV rows."""
    bodies, seen = [], set()
    points = [0, 0]
    for row, rings in zip(rows, shapes, strict=True):
        b = body(row, csv_rows.get(row["CodMasa"]))
        if b["code"] in seen:
            raise ValueError(f"{b['code']} twice in the table")
        seen.add(b["code"])
        if rings is None:
            raise ValueError(f"{b['code']} ({b['name']}) has a null shape")
        kept = [simplify(r, tol) for r in rings]
        points[0] += sum(map(len, rings))
        points[1] += sum(map(len, kept))
        b["rings"] = [[[round(x, DIGITS), round(y, DIGITS)] for x, y in r] for r in kept]
        bodies.append(b)
    cross_check(bodies, csv_rows)
    names = districts(bodies, rows, csv_rows)
    return {"vintage": VINTAGE, "updated": UPDATED, "plan": PLAN, "districts": names, "bodies": bodies,
            "points": {"read": points[0], "kept": points[1]}}


class MitecoMasasSubterraneas(Source):
    info = SourceInfo(
        id="miteco_masas_subterraneas",
        title="Status of the groundwater bodies, hydrological plans 2022-2027 (shapefile and WISE table)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (Dirección General del Agua)",
        homepage=PAGE,
        license="CC BY 4.0, citing «© Ministerio para la Transición Ecológica y el Reto Demográfico»",
        description="The 804 groundwater bodies of the third-cycle hydrological plans (2022-2027): polygons at "
        "1:25,000 with each body's quantitative and chemical status, the year or period assessed, the confidence "
        "and the plan's deadline for good status, as the Ministry's layer of 15 June 2025 gives them; checked body "
        "by body against the Ministry's table of the same statuses for the EU's WISE reporting. Quantitative status "
        "is poor when the long-term extraction exceeds the available resource, harms the rivers and wetlands linked "
        "to the body or lets salt water in; chemical status is poor when the water breaks the quality standards or "
        "shows saline or other intrusion (RD 907/2007, art. 3). The shapefile is downloaded by hand, because the "
        "Ministry's link asks for a browser challenge. Credit, as the Ministry asks: «Fuente: © Ministerio para la "
        "Transición Ecológica y el Reto Demográfico».",
        used_for=["Groundwater lens", "Land advisor: groundwater bodies in poor status by district"],
    )

    def fetch(self, force=False):
        self.download(CSV_URL, CSV, force=force, cafile=FNMT_COMPONENTES)
        if not (self.raw_dir / ZIP).exists():
            raise FileNotFoundError(BY_HAND.format(file=ZIP, page=PAGE, dir=self.raw_dir))
        if read_manifest(self.id).get(ZIP, {}).get("sha256") != ZIP_SHA256:
            adopt(self.id, ZIP_URL, ZIP, sha256=ZIP_SHA256,
                  note="downloaded by hand: the page asks for an ALTCHA challenge")

    def process(self):
        path = self.raw_dir / ZIP
        if (sha := sha256_of(path)) != ZIP_SHA256:
            raise ValueError(f"{ZIP}: SHA-256 {sha} is not the pinned {ZIP_SHA256} (run fetch, DECISIONS.md F150)")
        rows, shapes = read_zip(path)
        doc = parse(rows, shapes, read_csv((self.raw_dir / CSV).read_text(encoding="utf-8")))
        print(f"    {len(doc['bodies'])} bodies, {len(doc['districts'])} districts; ring points "
              f"{doc['points']['read']:,} → {doc['points']['kept']:,} simplified to {SIMPLIFY}°")
        return {**doc, "_files": [ZIP, CSV]}
