"""Strategic noise maps, 4th round: the night-time (Lnight) contours and the official counts of people exposed (MITECO,
SICA, the Spanish delivery to the European Commission in the EEA's DF4_8 schema; DECISIONS F299, A397).

* **Where**: SICA's page of geospatial data sets for phase 4 (PAGE_URL) lists one download per authority and map,
  grouped as agglomerations, railways, roads and airports. Each link is `dl.php?f=<base64 server path>&n=<base64 display
  name>` on sicaweb.cedex.es, whose certificate chain is incomplete; the same link on sicaweb.miteco.gob.es answers with a
  valid certificate (`miteco_url`), under FNMT's «AC Componentes Informáticos», which Python's bundle lacks (tls.py). One display name (Logroño's) decodes only as URL-safe base64 (`unb64`). The server
  sends no Content-Length and ignores Range: every archive is downloaded whole.
* **Pinned list** (data/sica_ruido_4f.csv): every file the page offered when this was written, with its kind, the
  institution that made it, how SICA's consultation API names that institution, the agglomeration's code, and `use` or
  `skip` with the reason. fetch() takes only pinned files; a file the page adds or drops is reported (`pin_diff`), and
  build/spain_ruido.py's check() repeats it as a NOTE, so nothing is taken in, or lost, silently.
* **Archives**: zip, a zip inside a zip, RAR v5, 7z or a bare .gpkg. Zips are read with zipfile; RAR and 7z need
  `bsdtar` (libarchive: it ships with macOS, and is the libarchive-tools package on Linux), at fetch time only. Every
  GeoPackage with a `NoiseContours_<source>_Lnight` table is kept; one without it is listed in the manifest as left
  out.
* **What is kept** (`trim`): a fresh GeoPackage with only the Lnight contour tables, the exposure tables and
  ESTATUnitReference, plus the GeoPackage's own metadata tables, at data/raw/sica_ruido/<key>/<name>.gpkg. The
  manifest entry is that file's, with the archive's URL, SHA-256 and size and the member it came from (`partial`); the
  archive is deleted, as osm_carreteras does with Geofabrik's extracts. Madrid's 2.6 GB GeoPackage keeps about a fifth.
* **The API** (API_URL, header `fase: 4`): the units SICA lists for each kind of map (`mapa/cargar`; only the units'
  names and codes are kept, the carretera answer is 50 MB of polylines) and the institutions that report each kind
  (`buscar/nombre`). build/spain_ruido.py lists from them the agglomerations and authorities without a map.

process(), standard library only, reads each kept GeoPackage:

* **Contours**: every `NoiseContours_*_Lnight` table. The table's source part says what makes the noise (SOURCES:
  road, rail, air, industry, or all sources together); each feature's `category` is a 5 dB band (`band`). The polygons
  are in EPSG:3035 metres (srs 3035 is checked); each is sampled on a fixed lattice of STEP_M metres with its origin at
  (0, 0), sample centres at ((j + ½)·STEP_M, (k + ½)·STEP_M), with core.geo.row_crossings (even-odd rule, so holes
  stay out). A unit keeps the spans of its samples at THRESHOLD_DB or more, by source; a file keeps the spans of all its
  samples of any band (where a map exists at all).
* **Units**: an agglomeration file is one unit, named by the pinned list's code (authors write the code, the INE code
  or the EEA id in their own tables); a road or rail file has
  one unit per `umeCod` (a stretch or line); an airport file one per ICAOCode. A contour feature belongs to the unit its
  `umeCod` or ICAOCode names. Some authors name one unit differently in their contours and their figures (Navarra's
  'C_NAV_31_AP-15_001' and 'C_NAV_AP-15_001', Metro de Madrid's 'F_MAD_28_Línea_5' and 'RL_ES_30_Línea_5'): a contour
  id without figures joins the figures of the same `unit_key` in its file, or the one UNIT_ALIASES names, and two
  candidates fail. Each unit keeps the centre of its contours' box (`at`), for one too narrow for the lattice.
* **Exposure**: the people per Lnight band of each unit, from `ExposureValue` (summed over the municipalities and road
  or rail ids of a unit, which split it without overlap) or `ExposureValueInAgglomeration` (one row per source; the
  unit's figure is all sources together when reported, else the road map's). `mostExposedFacade` rows are preferred
  to any other exposure type. Bands of 70 dB and more are put together (`level`). An agglomeration also keeps the
  sum of every band of its figure's map, below 55 dB too (`reported`), so the build can hold it to the Padrón. Two
  files count people in hundreds (PEOPLE_IN_HUNDREDS) and are multiplied by 100.
* **Fails** on an unknown table source, band, exposure schema or level, a gpkg without an Lnight table, geometry not in
  EPSG:3035 or ETRS89 UTM, or an agglomeration file with two different figures for one source: a file is never half
  read.
"""

from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import html
import json
import re
import shutil
import sqlite3
import ssl
import subprocess
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ...core import fetch as core_fetch
from ...core.geo import LambertAzimuthalEllipsoid, row_crossings
from ...core.gpkg import connect, features
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat
from ...core.store import atomic_write_text
from .tls import FNMT_COMPONENTES

PHASE = 4
# The year the round's maps were due (Directive 2002/49/EC art. 7: by 30 June 2022, showing the situation in the
# preceding calendar year, 2021). Many authorities delivered later (Getafe in 2024, SFM in 2026): it is not the year
# any map measures, and no map is "of 2022".
DUE_YEAR = 2022
REFERENCE_YEAR = DUE_YEAR - 1
PAGE_URL = "https://sicaweb.miteco.gob.es/datos-geoespaciales/4a-fase/"
PAGE_FILE = "fase4.html"
BAD_HOST, HOST = "sicaweb.cedex.es", "sicaweb.miteco.gob.es"
API_URL = "https://gestionsica.miteco.gob.es/api/v1"
API_KINDS = {"agglomeration": ("aglomeracion", "Aglomeración"), "road": ("carretera", "Carretera"),
             "rail": ("ferrocarril", "Ferrocarril"), "airport": ("aeropuerto", "Aeropuerto")}
UNITS_FILE = "api/units_{kind}.json"
INSTITUTIONS_FILE = "api/institutions_{kind}.json"
PINNED = Path(__file__).parent / "data" / "sica_ruido_4f.csv"
SECTIONS = {"Aglomeraciones": "agglomeration", "Ferrocarriles": "rail", "Carreteras": "road", "Aeropuertos": "airport"}
WORK = ".work"
ARCHIVES = (".zip", ".rar", ".7z")
STEP_M = 50  # the lattice, metres in EPSG:3035 (DECISIONS A398)
THRESHOLD_DB = 55  # RD 1367/2007, Anexo II, Tabla A: Ln 55 dB(A) for existing residential areas
SRS = 3035
LNIGHT_TABLE = re.compile(r"^NoiseContours_(\w+?)_Lnight$", re.I)
KEEP_TABLE = re.compile(r"^(NoiseContours_\w+_Lnight|Exposure\w*|ESTATUnitReference)$", re.I)
# A layer at the end of a table's name: authors prefix it («SPA_DF4_8_4F_AGG_Template_2022 — NoiseContours_…» in
# Fuenlabrada, «spa_df4_8_4f_rail_template_2022_noisecontours_…» in Mallorca) or write it in lower case.
LAYER = re.compile(r"(NoiseContours_\w+?_L(?:night|den|day|evening)|ExposureValueInAgglomeration|Exposure\w*|"
                   r"ESTATUnitReference)$", re.I)
# The source part of a contour table's name → what makes the noise. Unknown names fail.
SOURCES = {
    "roadsinagglomeration": "road", "majorroadsincludingagglomeration": "road", "majorroadsinagglomeration": "road",
    "railwaysinagglomeration": "rail", "majorrailwaysincludingagglomeration": "rail",
    "majorrailwaysinagglomeration": "rail",
    "airportsinagglomeration": "air", "aircraftinagglomeration": "air", "majorairportsincludingagglomeration": "air",
    "majorairportsinagglomeration": "air",
    "industryinagglomeration": "industry",
    "allsourcesinagglomeration": "all",
    "majorroadsincludingagglomeration_dfb": "road",  # Bizkaia's table name
}
CATEGORIES = ("road", "rail", "air", "industry")  # "all" maps are read for the figures, not for the area (A398)
# ExposureValueInAgglomeration's noiseSource → the same names; the unit's figure is FIGURE_ORDER's first reported.
AGG_SOURCES = {"agglomerationroad": "road", "agglomerationmajorroad": "major_road", "agglomerationrailway": "rail",
               "agglomerationmajorrailway": "major_rail", "agglomerationindustry": "industry",
               "agglomerationair": "air", "agglomerationairport": "air", "agglomerationmajorairport": "air",
               "agglomerationallsources": "all", "agglomerationrail": "rail"}
FIGURE_ORDER = ("all", "road")
PREFERRED_EXPOSURE = "mostexposedfacade"
BANDS = ("5559", "6064", "6569", "70")  # the people's bands at THRESHOLD_DB or more; 70 is 70 dB and over
EXPOSURE_SCHEMAS = {  # table → the column that names the unit (besides umeCod), and the columns it must have
    "ExposureValue": ("noiseLevel", "exposedPeople", "exposureType", "ESTATUnitCode"),
    "ExposureValueInAgglomeration": ("noiseLevel", "exposedPeople", "exposureType", "noiseSource"),
}
PUBLISHER = "MITECO, SICA"
BSDTAR = "bsdtar"


# --- the page and the pinned list -------------------------------------------------------------------------------------
def unb64(text: str) -> str:
    """A dl.php parameter decoded: standard base64 first, then the URL-safe alphabet (one of SICA's names needs it)."""
    text = urllib.parse.unquote(text)
    padded = text + "=" * (-len(text) % 4)
    for decode in (lambda t: base64.b64decode(t, validate=True), lambda t: base64.b64decode(t, b"-_", validate=True)):
        try:
            return decode(padded).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
    raise ValueError(f"not base64 in either alphabet: {text[:40]!r}")


def miteco_url(url: str) -> str:
    """The same dl.php link on the host whose certificate chain is complete."""
    u = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(u._replace(netloc=HOST)) if u.netloc == BAD_HOST else url


def server_file(url: str) -> str:
    """The file name a dl.php link points to on the server: the decoded `f` path after its last «/ftp/»."""
    f = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["f"][0]
    return unb64(f).split("/ftp/")[-1]


def parse_page(text: str) -> list[dict]:
    """[{kind, name, file, url, note}] of every download on the phase page, in page order. `note` is the page's own
    «ZIP · 0,24 GB · 2025-02-17»."""
    sections = [(m.start(), m.group(1).strip()) for m in
                re.finditer(r'<summary class="sica-gz-summary">.*?<span>([^<]+)</span>', text, re.S)]
    out = []
    for m in re.finditer(r'<a class="sica-gz-link" href="([^"]+)">([^<]*)</a>\s*<span class="sica-gz-ext">([^<]*)</span>',
                         text):
        before = [name for pos, name in sections if pos < m.start()]
        if not before or before[-1] not in SECTIONS:
            raise RuntimeError(f"{PAGE_FILE}: a download outside the known sections ({before[-1:] or 'none'})")
        url = miteco_url(html.unescape(m.group(1)))
        out.append({"kind": SECTIONS[before[-1]], "name": html.unescape(m.group(2)).strip(), "file": server_file(url),
                    "url": url, "note": html.unescape(m.group(3)).strip()})
    if not out:
        raise RuntimeError(f"{PAGE_FILE}: no downloads found (has SICA changed its page?)")
    return out


def read_pinned(path: Path = PINNED) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    keys = [r["key"] for r in rows]
    if len(set(keys)) != len(keys):
        raise RuntimeError(f"{path.name}: duplicate keys")
    if bad := [r["key"] for r in rows if r["use"] not in ("use", "skip") or (r["use"] == "skip") != bool(r["reason"])]:
        raise RuntimeError(f"{path.name}: rows with a bad use/reason: {bad}")
    return rows


def pin_diff(offered: list[dict], pinned: list[dict]) -> dict[str, list[str]]:
    """{new: files the page offers that the pinned list lacks, gone: pinned files the page no longer offers}."""
    have, page = {r["file"] for r in pinned}, {o["file"] for o in offered}
    return {"new": sorted(page - have), "gone": sorted(have - page)}


# --- archives ---------------------------------------------------------------------------------------------------------
def _safe_name(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", path).strip("_")


def unpack(archive: Path, into: Path, bsdtar: str = BSDTAR) -> list[tuple[str, Path]]:
    """Every GeoPackage inside `archive` (a zip, a zip of zips, RAR, 7z or a bare .gpkg), extracted under `into`:
    [(its path inside the archive, nested archives joined by «!»), local path]."""
    name = archive.name.lower()
    if name.endswith(".gpkg"):
        return [(archive.name, archive)]
    into.mkdir(parents=True, exist_ok=True)
    found: list[tuple[str, Path]] = []
    if name.endswith(".zip") or zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                low = info.filename.lower()
                if info.is_dir() or not low.endswith((".gpkg", *ARCHIVES)):
                    continue
                local = Path(z.extract(info, into))
                found += _inner(info.filename, local, into, bsdtar)
        return found
    if name.endswith((".rar", ".7z")):
        if shutil.which(bsdtar) is None:
            raise RuntimeError(f"{archive.name} is a {name.rsplit('.', 1)[1].upper()} archive: fetch needs bsdtar "
                               f"(libarchive; macOS has it, on Linux install libarchive-tools), or extract its "
                               f"GeoPackage by hand into {into.parent}")
        out = into / _safe_name(archive.stem)
        out.mkdir(parents=True, exist_ok=True)
        done = subprocess.run([bsdtar, "-xf", str(archive), "-C", str(out)], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"bsdtar could not extract {archive.name}: {done.stderr.strip()[:300]}")
        for local in sorted(p for p in out.rglob("*") if p.is_file() and p.name.lower().endswith((".gpkg", *ARCHIVES))):
            found += _inner(str(local.relative_to(out)), local, into, bsdtar)
        return found
    raise RuntimeError(f"{archive.name}: not a zip, RAR, 7z or GeoPackage")


def _inner(member: str, local: Path, into: Path, bsdtar: str) -> list[tuple[str, Path]]:
    if member.lower().endswith(".gpkg"):
        return [(member, local)]
    nested = unpack(local, into / (_safe_name(member) + ".d"), bsdtar)
    return [(f"{member}!{m}", p) for m, p in nested]


def layer(table: str) -> str:
    """A table's DF4_8 layer name, without the prefix some authors add (LAYER); the name itself when it has none."""
    m = LAYER.search(table)
    return m.group(1) if m else table


def lnight_tables(con: sqlite3.Connection) -> list[str]:
    return [t for (t,) in con.execute("select table_name from gpkg_contents where data_type = 'features' "
                                      "order by table_name") if LNIGHT_TABLE.match(layer(t))]


def trim(src: Path, dest: Path) -> list[str]:
    """Write to `dest` a GeoPackage with only `src`'s Lnight contour tables, its exposure tables and
    ESTATUnitReference (KEEP_TABLE), with their gpkg_contents and gpkg_geometry_columns rows and the spatial reference
    systems. Returns the tables kept. Copies rows rather than vacuuming a copy, so a 2.6 GB file never needs twice its
    size on disk."""
    tmp = dest.with_name(dest.name + ".part")
    tmp.unlink(missing_ok=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with connect(src) as s:
        app_id, = s.execute("pragma application_id").fetchone()
        version, = s.execute("pragma user_version").fetchone()
        tables = [t for (t,) in s.execute("select table_name from gpkg_contents order by table_name")
                  if KEEP_TABLE.match(layer(t))]
        ddl = dict(s.execute("select name, sql from sqlite_master where type = 'table'").fetchall())
    if not any(LNIGHT_TABLE.match(layer(t)) for t in tables):
        raise RuntimeError(f"{src.name}: no NoiseContours_*_Lnight table")
    con = sqlite3.connect(f"file:{tmp}", uri=True)
    try:
        con.execute(f"pragma application_id = {int(app_id)}")
        con.execute(f"pragma user_version = {int(version)}")
        con.execute("attach database ? as src", (f"file:{src.resolve()}?mode=ro&immutable=1",))
        for meta in ("gpkg_spatial_ref_sys", "gpkg_contents", "gpkg_geometry_columns"):
            con.execute(ddl[meta])
        con.execute("insert into main.gpkg_spatial_ref_sys select * from src.gpkg_spatial_ref_sys")
        marks = ",".join("?" * len(tables))
        con.execute(f"insert into main.gpkg_contents select * from src.gpkg_contents where table_name in ({marks})", tables)
        con.execute(f"insert into main.gpkg_geometry_columns select * from src.gpkg_geometry_columns "
                    f"where table_name in ({marks})", tables)
        for t in tables:
            con.execute(ddl[t])
            con.execute(f'insert into main."{t}" select * from src."{t}"')
        con.commit()
        con.execute("detach database src")
    finally:
        con.close()
    tmp.replace(dest)
    return tables


# --- reading a kept GeoPackage ----------------------------------------------------------------------------------------
# How authors misspell the DF4_8 band names, read as what the rest of their file shows they mean (each seen in the 4th
# round: GenCat's «LnightThan70», Santander's and the Generalitat Valenciana's «Lnight6054» where 60-64 is missing and
# «LnightGreatherThan70», Alcobendas's «Lnigth», Vitoria's «LnightL5559», Catalonia's «Lnigh5559», La Rioja's «Ln5559»,
# the Comunidad de Madrid's «Lnight55», its 5 dB band by its lower end). Anything else fails.
BAND_PREFIX = re.compile(r"^(?:Lnight|Lnigth|Lnigh|Ln)(?=\d|Greater|Greather|Lower|Than|L\d)", re.I)
BAND_ALIASES = {"than70": "GreaterThan70", "greatherthan70": "GreaterThan70", "l5559": "5559", "6054": "6064",
                "50": "5054", "55": "5559", "60": "6064", "65": "6569", "70": "GreaterThan70"}


def canonical_band(text: str | None) -> str | None:
    """A band name as DF4_8 writes it ('Lnight5559'), from an author's spelling (BAND_ALIASES); None for one that is
    not a night band."""
    t = (text or "").strip()
    m = BAND_PREFIX.match(t)
    if not m:
        return None
    rest = t[m.end():]
    return "Lnight" + BAND_ALIASES.get(rest.lower(), rest)


def band(category: str) -> tuple[int, int | None]:
    """A contour's or a figure's Lnight band in dB: 'Lnight5559' → (55, 59), 'LnightGreaterThan70' → (70, None),
    'LnightLowerThan40' → (0, 39), with canonical_band's spellings."""
    m = re.fullmatch(r"Lnight(?:(\d\d)(\d\d)|GreaterThan(\d\d)|LowerThan(\d\d))", canonical_band(category) or "", re.I)
    if not m:
        raise ValueError(f"unknown Lnight band {category!r}")
    lo, hi, over, under = m.groups()
    if over:
        return int(over), None
    if under:
        return 0, int(under) - 1
    if int(hi) < int(lo):
        raise ValueError(f"unknown Lnight band {category!r}")
    return int(lo), int(hi)


def level(category: str) -> str | None:
    """The people's band (BANDS) of a figure's band, None below THRESHOLD_DB. Fails on a band that straddles it."""
    lo, hi = band(category)
    if lo >= 70:
        return "70"
    if lo < THRESHOLD_DB:
        if hi is None or hi >= THRESHOLD_DB:
            raise ValueError(f"the band {category!r} straddles {THRESHOLD_DB} dB")
        return None
    key = f"{lo}{hi}" if hi is not None else None
    if key not in BANDS:
        raise ValueError(f"the band {category!r} is not one of the END's 5 dB bands")
    return key


def source_of(table: str) -> str:
    m = LNIGHT_TABLE.match(layer(table))
    name = m.group(1).lower() if m else ""
    if name not in SOURCES:
        raise ValueError(f"unknown noise source in table {table!r}")
    return SOURCES[name]


def spans(rings: list[list[tuple[float, float]]], step: float = STEP_M) -> dict[int, list[tuple[int, int]]]:
    """{row k: [(j0, j1), …]}: the lattice samples ((j + ½)·step, (k + ½)·step), j0 ≤ j < j1, inside the rings (even-odd
    rule)."""
    out: dict[int, list[tuple[int, int]]] = {}
    for k, xs in row_crossings(rings, step, 0.5).items():
        row = [(j0, j1) for a, b in zip(xs[::2], xs[1::2])
               if (j0 := _ceil(a / step - 0.5)) < (j1 := _ceil(b / step - 0.5))]
        if row:
            out[k] = row
    return out


def _ceil(v: float) -> int:
    i = int(v)
    return i + 1 if v > i else i


def merge(rows: dict[int, list[tuple[int, int]]]) -> dict[int, list[tuple[int, int]]]:
    """The same samples with each row's spans sorted and joined where they overlap or touch."""
    out = {}
    for k, row in rows.items():
        row = sorted(row)
        joined = [list(row[0])]
        for a, b in row[1:]:
            if a <= joined[-1][1]:
                joined[-1][1] = max(joined[-1][1], b)
            else:
                joined.append([a, b])
        out[k] = [tuple(s) for s in joined]
    return out


def add(into: dict[int, list[tuple[int, int]]], rows: dict[int, list[tuple[int, int]]]) -> None:
    for k, row in rows.items():
        into.setdefault(k, []).extend(row)


def flat(rows: dict[int, list[tuple[int, int]]]) -> dict[str, list[int]]:
    """The JSON form of merged spans: {"k": [j0, j1, j0, j1, …]}."""
    return {str(k): [j for s in row for j in s] for k, row in sorted(merge(rows).items())}


# The columns that name a figure's unit, in order: Barcelona's metro gives only the EEA's rail ids, which its contours
# (named by umeCod) do not share, so its lines have figures without hexes and hexes without figures.
UNIT_COLUMNS = ("umeCod", "ICAOCode", "agglomerationIdIdentifier", "railIdIdentifier", "roadIdIdentifier")
COLUMNS = ("umeCod", "ICAOCode", "agglomerationIdIdentifier", "railIdIdentifier", "roadIdIdentifier", "ESTATUnitCode", "noiseLevel", "exposedPeople",
           "exposureType", "noiseSource", "category")


def _canonical(row: dict) -> dict:
    """A row with the DF4_8 columns under their schema names, whatever case the author wrote them in."""
    names = {c.lower(): c for c in COLUMNS}
    out = {}
    for k, v in row.items():
        name = names.get(k.lower(), k)
        if out.get(name) is None:
            out[name] = v
    for c in COLUMNS:
        out.setdefault(c, None)
    return out


def _columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in con.execute(f'pragma table_info("{table}")')]


def exposure(con: sqlite3.Connection, where: str) -> dict[str, dict]:
    """{unit id: {"by": {source: {band: people}}, "reported": {source: people in every Lnight band, below
    THRESHOLD_DB too}, "municipalities": set}} of a kept GeoPackage's exposure table, with the preferred exposure type
    only; unit ids are umeCod, else ICAOCode (airports), else agglomerationIdIdentifier."""
    tables = {layer(t).lower(): t for (t,) in con.execute("select name from sqlite_master where type = 'table'")}
    present = [t for t in EXPOSURE_SCHEMAS if t.lower() in tables]
    if len(present) != 1:
        raise RuntimeError(f"{where}: expected one of {sorted(EXPOSURE_SCHEMAS)}, found {present or 'none'}")
    schema = present[0]
    t = tables[schema.lower()]
    cols = _columns(con, t)
    if missing := [c for c in EXPOSURE_SCHEMAS[schema] if c.lower() not in {x.lower() for x in cols}]:
        raise RuntimeError(f"{where}: {t} lacks {missing}")
    unit_cols = [c for c in UNIT_COLUMNS if c.lower() in {x.lower() for x in cols}]
    if not unit_cols:
        raise RuntimeError(f"{where}: {t} names no unit ({', '.join(UNIT_COLUMNS)})")
    rows = [_canonical(dict(zip(cols, r))) for r in con.execute(f'select * from "{t}"')]
    for r in rows:
        r["noiseLevel"], r["exposureType"] = canonical_band(r["noiseLevel"]), (r["exposureType"] or "").strip().lower()
    types = {r["exposureType"] for r in rows if r["noiseLevel"]}
    chosen = PREFERRED_EXPOSURE if PREFERRED_EXPOSURE in types else (min(types) if len(types) == 1 else None)
    if types and chosen is None:
        raise RuntimeError(f"{where}: Lnight figures of several exposure types and none is {PREFERRED_EXPOSURE}: {types}")
    out: dict[str, dict] = {}
    for r in rows:
        lvl = r["noiseLevel"]
        if not lvl or r["exposureType"] != chosen:
            continue
        if schema == "ExposureValueInAgglomeration" and r["noiseSource"] is None:
            continue  # Logroño's rows that name no source: the unit's figure comes from a named one
        unit = next((r[c] for c in unit_cols if r[c]), None)
        if unit is None:
            raise RuntimeError(f"{where}: an exposure row without a unit: {r}")
        if schema == "ExposureValueInAgglomeration":
            src = AGG_SOURCES.get(str(r["noiseSource"] or "").lower())
            if src is None:
                raise RuntimeError(f"{where}: unknown noiseSource {r['noiseSource']!r}")
        else:
            src = "unit"
        key = level(lvl)
        entry = out.setdefault(unit, {"by": {}, "reported": {}, "municipalities": set()})
        if r.get("ESTATUnitCode"):
            entry["municipalities"].add(r["ESTATUnitCode"])
        people = entry["by"].setdefault(src, {b: 0.0 for b in BANDS})
        n = _people(r["exposedPeople"], where)
        entry["reported"][src] = entry["reported"].get(src, 0.0) + n
        if key is not None:
            people[key] += n
    for entry in out.values():  # some authors give modelled fractions of a person; the bands are rounded once, here
        for people in entry["by"].values():
            for b in people:
                people[b] = round(people[b])
        entry["reported"] = {src: round(n) for src, n in entry["reported"].items()}
    return out


def _people(value, where: str) -> float:
    """exposedPeople as a number: an integer, a real, or text with a decimal comma («76,84», as one author writes it)."""
    if value is None or value == "":
        return 0.0
    try:
        return float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
    except ValueError:
        raise RuntimeError(f"{where}: exposedPeople {value!r} is not a number") from None


SPAIN = (-19.0, 27.0, 5.0, 44.5)  # lon/lat box every contour's first point must fall in
# Files whose coordinates are not in the srs they declare: Santa Cruz de Tenerife says EPSG:3035 and writes ETRS89 /
# UTM 28N (REGCAN95, the same frame to well under a metre).
SRS_OVERRIDES = {"ag_santa_cruz_de_tenerife": 25828}
UTM_ZONES = {25828: 28, 25829: 29, 25830: 30, 25831: 31, 3041: 29, 3042: 30, 3043: 31}  # ETRS89 / UTM (the 304x written E, N)
OTHER_PERIOD = re.compile(r"^L(?:den|day|evening)", re.I)
_LAEA = LambertAzimuthalEllipsoid()


def _reprojection(srs_id: int):
    """None for EPSG:3035; for ETRS89 UTM, a function (easting, northing) → EPSG:3035 metres."""
    if srs_id == SRS:
        return None
    zone = UTM_ZONES[srs_id]
    return lambda e, n: _LAEA(*utm_to_lonlat(e, n, zone))


# Files that count people in hundreds, as the END asks member states to report them (Directive 2002/49/EC, annex VI,
# 1.5 and 1.6: «the estimated number of people (in hundreds)»), where the DF4_8 schema asks for people. Every Lnight
# band of their all-sources map, below 55 dB too, adds up to about a hundredth of the Padrón of 2021: Getafe 1,925
# against 183,095, Torrejón de Ardoz 1,315 against 132,771 (Fuenlabrada, next door, 193,700 against 192,233). Their
# figures are multiplied by 100. spain_ruido.check() holds every agglomeration's bands to its Padrón, so another file in
# hundreds fails there (F299).
PEOPLE_IN_HUNDREDS = {"ag_getafe", "ag_torrejon_de_ardoz"}
# Contour ids that name a figure's unit in a way `unit_key` cannot see, each checked in its file: {pinned key: {contour
# umeCod: the figures' umeCod}}. Navarra's contours write NA-240-A, its figures and its ExposureMajorRoad N-240-A (road
# RD_ES_22_N-240-A); the Diputació de Barcelona's contours and ExposureMajorRoad write BV-1462_001 in Barcelona (LAU
# 08019), its figures BP-1462_001 in 08019. Each is the only contour id without figures in its file.
UNIT_ALIASES = {"ca_navarra": {"C_NAV_31_NA-240-A": "C_NAV_N-240-A"},
                "ca_diputacion_de_barcelona": {"C_CAT_08_BV-1462_001": "C_CAT_08_BP-1462_001"}}


def unit_key(uid: str) -> str:
    """A unit id without the parts authors write differently in one file: the C_/F_/RL_ prefix, ES_nn, the community
    and a two-digit province, '-' read as '_', numbers without leading zeros. 'C_NAV_31_NA-150_2' and
    'C_NAV_NA-150_002' are one key; so are 'F_MAD_28_Línea_5' and 'RL_ES_30_Línea_5'."""
    s = re.sub(r"^(?:C|F|RL)_", "", uid.strip())
    s = re.sub(r"^ES_\d\d_", "", s)
    s = re.sub(r"^[A-Z]{3}_", "", s)
    s = re.sub(r"^\d\d_", "", s)
    return "_".join((p.lstrip("0") or "0") if p.isdigit() else p for p in re.split(r"[-_]", s.casefold()))


def read_gpkg(path: Path, kind: str, agg_code: str = "", step: float = STEP_M, srs_override: int | None = None,
              aliases: dict[str, str] | None = None, hundreds: bool = False) -> dict:
    """One kept GeoPackage → {"units": {id: {"people": {...}, "source": ..., "municipalities": n, "loud": {category:
    spans}, "at": [x, y], "aliases": [...]}}, "mapped": spans, "tables": [...]} (spans as `flat`). A contour whose
    umeCod has no figures joins the figures' unit of the same `unit_key` in the file, or the one `aliases` names; two
    candidates fail. `at` is the centre of the box of the unit's contours (any band), EPSG:3035 metres. `hundreds`:
    the file counts people in hundreds (PEOPLE_IN_HUNDREDS)."""
    where = path.name
    aliases = aliases or {}
    with connect(path) as con:
        tables = lnight_tables(con)
        if not tables:
            raise RuntimeError(f"{where}: no NoiseContours_*_Lnight table")
        srs = dict(con.execute("select table_name, srs_id from gpkg_geometry_columns where table_name in (%s)"
                               % ",".join("?" * len(tables)), tables).fetchall())
        if srs_override:
            srs = {t: srs_override for t in srs}
        if bad := sorted({s for s in srs.values() if s != SRS and s not in UTM_ZONES}):
            raise RuntimeError(f"{where}: Lnight contours in srs {bad}, not EPSG:{SRS} or ETRS89 UTM")
        figures = exposure(con, where)
    units: dict[str, dict] = {}
    if kind == "agglomeration":
        # One agglomeration a file, whatever its rows call it (its code, its INE code, the EEA id, or two of them as
        # Santa Cruz de Tenerife does): each source's figures once, or the file fails (_agg_figure).
        figures = {agg_code: _agg_figure(list(figures.values()), where)}
    else:
        figures = {u: {"people": v["by"]["unit"], "source": kind, "municipalities": len(v["municipalities"])}
                   for u, v in figures.items()}
    scale = 100 if hundreds else 1
    for u, f in figures.items():
        f["people"] = {b: n * scale for b, n in f["people"].items()}
        if "reported" in f:
            f["reported"] *= scale
        units[u] = {**f, "people_55": sum(f["people"].values()), "aliases": []}
    if stale := sorted(set(aliases.values()) - set(figures)):
        raise RuntimeError(f"{where}: UNIT_ALIASES names units without figures: {stale}")
    by_key: dict[str, list[str]] = {}
    for u in figures:
        by_key.setdefault(unit_key(u), []).append(u)

    def resolve(cid: str) -> str:
        if kind == "agglomeration":
            return agg_code
        if cid in figures or not cid:
            return cid
        if cid in aliases:
            hit = aliases[cid]
        else:
            hits = by_key.get(unit_key(cid), [])
            if len(hits) > 1:
                raise RuntimeError(f"{where}: contours {cid!r} match the figures of {hits}")
            if not hits:
                return cid
            hit = hits[0]
        if cid not in units[hit]["aliases"]:
            units[hit]["aliases"].append(cid)
        return hit

    loud: dict[str, dict[str, dict]] = {u: {} for u in units}
    boxes: dict[str, list[float]] = {}
    mapped: dict[int, list[tuple[int, int]]] = {}
    stray = 0
    for table in tables:
        src = source_of(table)
        to_laea = _reprojection(srs[table])
        for props, geom, rings in features(path, table):
            props = _canonical(props)
            if not rings:  # an empty placeholder row (Fuenlabrada's airport table)
                continue
            if OTHER_PERIOD.match(str(props.get("category") or "").strip()):
                stray += 1  # Catalonia's Lnight table holds one Lden feature per band: not night, left out
                continue
            lo, _ = band(props.get("category"))
            if geom != "polygon":
                raise RuntimeError(f"{where} {table}: a {geom} feature")
            rings = [[to_laea(x, y) for x, y in r] for r in rings] if to_laea else rings
            lon, lat = _LAEA.inverse(*rings[0][0])
            if not (SPAIN[0] <= lon <= SPAIN[2] and SPAIN[1] <= lat <= SPAIN[3]):
                raise RuntimeError(f"{where} {table}: a contour at {lon:.2f}, {lat:.2f}, outside Spain: is its srs "
                                   f"({srs[table]}) the one its coordinates are in? (SRS_OVERRIDES)")
            s = spans(rings, step)
            add(mapped, s)
            # A contour that names no unit (some of Barcelona's metro) belongs to the file's own unnamed one, "".
            unit = resolve(str(next((props[c] for c in ("umeCod", "ICAOCode") if props.get(c)), "")).strip())
            xs, ys = [x for r in rings for x, _ in r], [y for r in rings for _, y in r]
            box = boxes.setdefault(unit, [min(xs), min(ys), max(xs), max(ys)])
            box[:] = [min(box[0], *xs), min(box[1], *ys), max(box[2], *xs), max(box[3], *ys)]
            if lo < THRESHOLD_DB or src not in CATEGORIES:
                continue
            if unit not in units:  # mapped, but the exposure table has no Lnight figures for it
                units[unit] = {"people": None, "source": kind, "municipalities": 0, "people_55": None, "aliases": []}
                loud[unit] = {}
            add(loud[unit].setdefault(src, {}), s)
    for u in units:
        units[u]["loud"] = {c: flat(s) for c, s in sorted(loud[u].items())}
        if u in boxes:
            b = boxes[u]
            units[u]["at"] = [round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2)]
        units[u]["aliases"].sort()
    return {"units": units, "mapped": flat(mapped), "tables": tables, "srs": sorted(set(srs.values())),
            "stray_features": stray}


def _agg_figure(entries: list[dict], where: str) -> dict:
    by: dict[str, dict] = {}
    reported: dict[str, int] = {}
    for e in entries:
        for src, people in e["by"].items():
            if src in by and by[src] != people:
                raise RuntimeError(f"{where}: two different {src} figures for the agglomeration")
            by[src], reported[src] = people, e["reported"][src]
    src = next((s for s in FIGURE_ORDER if s in by and any(by[s].values())), None) or \
        next((s for s in FIGURE_ORDER if s in by), None)
    if src is None:
        raise RuntimeError(f"{where}: no all-sources or road figures for the agglomeration ({sorted(by)})")
    return {"people": by[src], "reported": reported[src], "source": src, "municipalities": 0, "sources": sorted(by)}


# --- the source -------------------------------------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SicaRuido(Source):
    info = SourceInfo(
        id="sica_ruido",
        title="Strategic noise maps, 4th round: Lnight contours and people exposed (MITECO, SICA)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (Sistema de Información sobre "
        "Contaminación Acústica, SICA), with maps by the competent authorities: town councils, regional governments, "
        "provincial councils, the Ministry of Transport, Adif and the railway operators",
        homepage=PAGE_URL,
        license="Public-sector information, reuse permitted citing the source (Ley 37/2007, RD 1495/2011 art. 7; MITECO "
        "legal notice), published under the Environmental Noise Directive (Ley 37/2003, RD 1513/2005) and Ley 27/2006. "
        "Only the hexes' shares and the official counts are republished, never the contours. MITECO does not endorse "
        "this map",
        description="The 4th-round strategic noise maps Spain delivered to the European Commission (EEA DF4_8 "
        "GeoPackages): the Lnight contours in 5 dB bands of every agglomeration, major road, major railway and major "
        "airport mapped, and the official count of people living in each band, per agglomeration and per stretch, "
        "line or airport. Plus SICA's lists of the units and the institutions that report each kind of map.",
        used_for=["Night noise lens and panel"],
    )

    # --- fetch
    def fetch(self, force=False):
        page = self.download(PAGE_URL, PAGE_FILE, force=not self.offline, cafile=FNMT_COMPONENTES)
        offered = parse_page(page.read_text(encoding="utf-8"))
        pinned = read_pinned()
        diff = pin_diff(offered, pinned)
        for what, files in diff.items():
            for f in files:
                print(f"    NOTE: SICA's page {'offers a file the pinned list lacks' if what == 'new' else 'no longer offers'}: {f}")
        by_file = {o["file"]: o for o in offered}
        self._api(force)
        failed = []
        for row in pinned:
            if row["use"] == "use" and row["file"] in by_file:
                try:
                    self._archive(row, by_file[row["file"]]["url"], force)
                except (RuntimeError, OSError, sqlite3.Error, zipfile.BadZipFile) as exc:  # the others still come
                    print(f"      FAILED {row['key']}: {exc}")
                    failed.append(f"{row['key']}: {exc}")
        try:
            (self.raw_dir / WORK).rmdir()  # each archive's own folder is gone already
        except OSError:
            pass
        if failed:
            raise RuntimeError(f"{self.id}: {len(failed)} files failed: " + "; ".join(failed))

    def _post(self, path: str, body: dict) -> bytes:
        req = urllib.request.Request(API_URL + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"User-Agent": core_fetch.USER_AGENT, "fase": str(PHASE),
                                              "Content-Type": "application/json", "Accept": "application/json"})
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(cafile=str(FNMT_COMPONENTES))
        with urllib.request.urlopen(req, timeout=600, context=ctx) as r:
            return r.read()

    def _api(self, force: bool) -> None:
        for kind, (mapa, tipo) in API_KINDS.items():
            for rel, path, body, keep in (
                    (UNITS_FILE.format(kind=kind), "/mapa/cargar", {"mapa": mapa}, _units),
                    (INSTITUTIONS_FILE.format(kind=kind), "/buscar/nombre", {"mapa": tipo, "consulta": 1}, _institutions)):
                if (self.raw_dir / rel).exists() and not force:
                    continue
                if self.offline:
                    raise core_fetch.OfflineError(f"--offline: {self.id}/{rel} is not cached")
                print(f"    ↓ {API_URL}{path} {json.dumps(body, ensure_ascii=False)}")
                raw = self._post(path, body)
                text = json.dumps(keep(json.loads(raw)), ensure_ascii=False, indent=1, sort_keys=True)
                atomic_write_text(self.raw_dir / rel, text)
                self._put(rel, {"url": API_URL + path, "post": body, "headers": {"fase": str(PHASE)},
                                "sha256": hashlib.sha256(text.encode()).hexdigest(), "bytes": len(text.encode()),
                                "retrieved": _now(), "source_sha256": hashlib.sha256(raw).hexdigest(),
                                "source_bytes": len(raw), "partial": keep.__doc__})

    def _put(self, rel: str, entry: dict | None, drop: tuple[str, ...] = ()) -> None:
        manifest = core_fetch.read_manifest(self.id)
        for d in drop:
            manifest.pop(d, None)
        if entry is not None:
            manifest[rel] = entry
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def kept(self, key: str) -> list[str]:
        """The manifest's kept GeoPackages of a pinned row, relative to raw_dir."""
        return sorted(rel for rel, e in core_fetch.read_manifest(self.id).items()
                      if e.get("key") == key and (self.raw_dir / rel).exists())

    def _archive(self, row: dict, url: str, force: bool) -> None:
        key = row["key"]
        if self.kept(key) and not force:
            return
        if self.offline:
            raise core_fetch.OfflineError(f"--offline: {self.id}/{key} is not cached")
        work = self.raw_dir / WORK / key
        shutil.rmtree(work, ignore_errors=True)
        rel = f"{WORK}/{key}/{_safe_name(row['file'])}"
        archive = self.download(url, rel, force=True, expect_binary=True, cafile=FNMT_COMPONENTES)
        entry = core_fetch.read_manifest(self.id)[rel]
        try:
            found = unpack(archive, work / "x")
            if not found:
                raise RuntimeError(f"{self.id}: {row['file']} holds no GeoPackage")
            names = [_safe_name(Path(m).name) for m, _ in found]
            if len(set(names)) < len(names):
                names = [_safe_name(m.replace("!", "/").replace("/", "__")) for m, _ in found]
            for old in self.kept(key):
                (self.raw_dir / old).unlink(missing_ok=True)
                self._put(old, None, (old,))
            ignored, kept = [], 0
            for (member, local), name in zip(found, names):
                with connect(local) as con:
                    has = bool(lnight_tables(con))
                if not has:
                    ignored.append(member)
                    continue
                out = f"{key}/{name if name.lower().endswith('.gpkg') else name + '.gpkg'}"
                tables = trim(local, self.raw_dir / out)
                body = self.raw_dir / out
                self._put(out, {
                    "url": url, "key": key, "sha256": core_fetch.sha256_of(body), "bytes": body.stat().st_size,
                    "retrieved": entry["retrieved"], "source_sha256": entry["sha256"], "source_bytes": entry["bytes"],
                    "member": member, "tables": tables, **({"final_url": entry["final_url"]} if "final_url" in entry else {}),
                    **({"last_modified": entry["last_modified"]} if "last_modified" in entry else {}),
                    "partial": "Lnight contour tables, exposure tables and ESTATUnitReference only, of the GeoPackage "
                               "`member` in the archive at url",
                    **({"left_out": ignored} if ignored else {})})
                kept += 1
            if not kept:
                raise RuntimeError(f"{self.id}: {row['file']} has no GeoPackage with Lnight contours "
                                   f"({[m for m, _ in found]})")
            print(f"      kept {kept} GeoPackage(s) of {entry['bytes'] / 1e6:.0f} MB"
                  + (f"; left out {ignored}" if ignored else ""))
        finally:
            shutil.rmtree(work, ignore_errors=True)
            self._put(rel, None, (rel,))

    # --- process
    def process(self):
        pinned = read_pinned()
        offered = parse_page((self.raw_dir / PAGE_FILE).read_text(encoding="utf-8"))
        files, used = [], [PAGE_FILE]
        for row in pinned:
            if row["use"] != "use":
                continue
            kept = self.kept(row["key"])
            if not kept:
                raise RuntimeError(f"{self.id}: {row['key']} not fetched (run: fetch {self.id} --country es)")
            for rel in kept:
                print(f"    {rel}")
                got = read_gpkg(self.raw_dir / rel, row["kind"], row["ume"], srs_override=SRS_OVERRIDES.get(row["key"]),
                                aliases=UNIT_ALIASES.get(row["key"]), hundreds=row["key"] in PEOPLE_IN_HUNDREDS)
                files.append({"key": row["key"], "file": rel, "kind": row["kind"], "author": row["author"],
                              "name": row["name"], "label": row["label"], "units": got["units"], "mapped": got["mapped"],
                              "tables": got["tables"], "srs": got["srs"], "stray_features": got["stray_features"]})
                used.append(rel)
        api = {}
        for kind in API_KINDS:
            units = json.loads((self.raw_dir / UNITS_FILE.format(kind=kind)).read_text(encoding="utf-8"))
            insts = json.loads((self.raw_dir / INSTITUTIONS_FILE.format(kind=kind)).read_text(encoding="utf-8"))
            api[kind] = {"units": units, "institutions": insts}
            used += [UNITS_FILE.format(kind=kind), INSTITUTIONS_FILE.format(kind=kind)]
        return {"vintage": f"{PUBLISHER}, {PHASE}.ª fase", "phase": PHASE, "due_year": DUE_YEAR, "step_m": STEP_M,
                "threshold_db": THRESHOLD_DB, "files": files, "api": api, "pin_diff": pin_diff(offered, pinned),
                "pinned": [{k: r[k] for k in ("key", "kind", "name", "label", "author", "institution", "ume", "file",
                                              "use", "reason")} for r in pinned],
                "retrieved": min((e["retrieved"] for e in core_fetch.read_manifest(self.id).values()), default=None),
                "_files": used}


def _units(answer: list) -> list:
    """the units' SICA id, code, name and study only (the answer's geometry left out)"""
    return sorted(({"id": a["ume"]["id"], "code": a["ume"]["codigo_ume"], "name": a["ume"]["nombre"],
                    "estudio": a["ume"]["estudios_id"]} for a in answer), key=lambda u: u["id"])


def _institutions(answer: list) -> list:
    """the institutions' SICA id and name, as answered"""
    return sorted(({"id": a["id"], "name": a["nombre"]} for a in answer), key=lambda u: u["id"])
