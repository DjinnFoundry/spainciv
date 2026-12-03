"""Where the rabbit, the roe deer, the wild boar and the red deer were recorded in the Atlas de los Mamíferos
Terrestres de España (2007): the 10 km UTM squares of the Inventario Español de Especies Terrestres (IEET) database,
Banco de Datos de la Naturaleza, Ministerio para la Transición Ecológica y el Reto Demográfico.

* **The database** (BD_IEET_2015.zip) holds one Access 2000 file, BD_IEET_2015.mdb, read with core.mdb: its table
  BD_IEET_2015 has a row per species and square (Genero, Especie, CUTM10x10 such as "30TVK57", EstadoCUTM, FechaCUTM,
  OrigenCUTM). Only those columns are read: IdEspecie is a GUID and DescripcionOrigenCUTM a memo, which the reader does
  not decode. The table gives back 656,025 rows while its definition records 656,024: the reader finds no flagged or
  overflow row and three deleted ones on 60,592 data pages, and Jet does not keep that count exact, so
  `rows(..., complete=True)` cannot be used here. The check that guards these species is their own: one row per
  square, every square in the mesh.
* **The squares** are named in the military grid (MGRS) form: zone, latitude band, the two letters of the 100 km
  square and one digit each of easting and northing ("30TVK47" is the square of Madrid's Puerta del Sol). `mgrs_corner`
  decodes a code into [zone, x0, y0], its south-west corner in metres of its own UTM zone; the band picks which
  2,000 km cycle of the row letters the northing is in.
* **The mesh** (malla10x10_p for the Peninsula, Baleares, Ceuta and Melilla; malla10x10_c for the Canaries) is read
  only to confirm each square: its .dbf, streamed from the zip, must name it (CUADRICULA), and its centre (XCENTROIDE,
  YCENTROIDE) must be the decoded square's. The mesh writes the eastings of the peninsular squares of zones 29 and 31
  shifted by 500 km per zone towards zone 30 (29SPB41's centre is at 145,000 m, its own zone's 645,000), but not every
  one of them (some sea squares are not shifted), so the easting is checked up to a multiple of 500 km and the corner
  always comes from the code.
* **Checks**: every record of SPECIES is "Confirmada", from "Atlas y/o Libro Rojo" and dated 2007; one row per square;
  every square in the mesh. Anything else fails.

Rules: DECISIONS.md A167, E446.
"""

from __future__ import annotations

import io
import zipfile
from collections import Counter

from ...core.dbf import records
from ...core.fetch import read_manifest
from ...core.mdb import from_zip
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat

DAM = "https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/temas/inventarios-nacionales/"
DB_URL = DAM + "bd_ieet_2015_tcm30-207985.zip"
MESH_URLS = [DAM + "malla10x10_p_tcm30-200057.zip", DAM + "malla10x10_c_tcm30-200056.zip"]
HOMEPAGE = ("https://www.miteco.gob.es/es/biodiversidad/temas/inventarios-nacionales/inventario-especies-terrestres/"
            "inventario-nacional-de-biodiversidad/bdn-ieet-default.html")
DB_FILE = "BD_IEET_2015.mdb"
TABLE = "BD_IEET_2015"
COLUMNS = ["Genero", "Especie", "CUTM10x10", "EstadoCUTM", "FechaCUTM", "OrigenCUTM"]
PERIOD = "2007"
STATE, ORIGIN = "Confirmada", "Atlas y/o Libro Rojo"
SQUARE_M = 10000
# Key → (genus, species) as the database writes them.
SPECIES = {"conejo": ("Oryctolagus", "cuniculus"), "corzo": ("Capreolus", "capreolus"), "jabali": ("Sus", "scrofa"),
           "ciervo": ("Cervus", "elaphus")}


def file(url: str) -> str:
    return url.rsplit("/", 1)[1]


def species_cells(rows, species: dict[str, tuple[str, str]] = SPECIES) -> dict[str, list[str]]:
    """Key → its squares, sorted, from the database's rows. Fails on a record that is not confirmed, not from the atlas
    or not of PERIOD, or on a square named twice for one species."""
    wanted = {v: k for k, v in species.items()}
    seen: dict[str, Counter] = {k: Counter() for k in species}
    for r in rows:
        key = wanted.get((r["Genero"], r["Especie"]))
        if key is None:
            continue
        where = f"{r['Genero']} {r['Especie']} in {r['CUTM10x10']!r}"
        if r["EstadoCUTM"] != STATE:
            raise RuntimeError(f"{where} is {r['EstadoCUTM']!r}, not {STATE!r}")
        if r["OrigenCUTM"] != ORIGIN:
            raise RuntimeError(f"{where} comes from {r['OrigenCUTM']!r}, not {ORIGIN!r}")
        if r["FechaCUTM"] is None or str(r["FechaCUTM"].year) != PERIOD:
            raise RuntimeError(f"{where} is dated {r['FechaCUTM']}, not {PERIOD}")
        seen[key][r["CUTM10x10"]] += 1
    out = {}
    for key, cells in seen.items():
        if not cells:
            raise RuntimeError(f"no records of {' '.join(species[key])}")
        twice = [c for c, n in cells.items() if n > 1]
        if twice:
            raise RuntimeError(f"{' '.join(species[key])}: {len(twice)} squares named more than once ({twice[:5]})")
        out[key] = sorted(cells)
    return out


COLUMNS_100K = {1: "ABCDEFGH", 2: "JKLMNPQR", 0: "STUVWXYZ"}  # by zone % 3
ROWS_100K = "ABCDEFGHJKLMNPQRSTUV"  # from the equator, shifted 5 letters in even zones
BANDS = "CDEFGHJKLMNPQRSTUVWX"  # 8° of latitude each from 80° S
SHIFT_M = 500000  # the mesh's easting shift of zones 29 and 31


def mgrs_corner(code: str) -> list[int]:
    """[zone, x0, y0] of a 10 km MGRS square ("30TVK47"): its south-west corner in metres of its own UTM zone."""
    if len(code) != 7 or not code[:2].isdigit() or not code[5:].isdigit():
        raise RuntimeError(f"square {code!r}: not a 10 km MGRS code")
    zone, band, col, row = int(code[:2]), code[2], code[3], code[4]
    cols = COLUMNS_100K[zone % 3]
    if col not in cols or row not in ROWS_100K or band not in BANDS:
        raise RuntimeError(f"square {code!r}: letters do not name a 100 km square of zone {zone}")
    x0 = (cols.index(col) + 1) * 100000 + int(code[5]) * SQUARE_M
    lo = -80 + 8 * BANDS.index(band)
    base = ((ROWS_100K.index(row) - (5 if zone % 2 == 0 else 0)) % 20) * 100000 + int(code[6]) * SQUARE_M
    for k in range(5):  # the 2,000 km cycle whose northing falls in the band
        y0 = base + k * 2000000
        if lo - 1 <= utm_to_lonlat(x0 + SQUARE_M / 2, y0 + SQUARE_M / 2, zone)[1] <= lo + 9:
            return [zone, x0, y0]
    raise RuntimeError(f"square {code!r}: no northing in band {band}")


def corner(r: dict) -> list[int]:
    """The decoded corner (mgrs_corner) of a mesh record's square, after checking that the record's centre is that
    square's: the northing exactly, the easting up to the mesh's shift of SHIFT_M per zone."""
    code = r["CUADRICULA"]
    zone, x0, y0 = c = mgrs_corner(code)
    if not code.startswith(r["POS"]) or r["YCENTROIDE"] != y0 + SQUARE_M / 2 or \
            (r["XCENTROIDE"] - x0 - SQUARE_M / 2) % SHIFT_M:
        raise RuntimeError(f"square {code}: the mesh's centre ({r['XCENTROIDE']}, {r['YCENTROIDE']}) is not that of "
                           f"the square at [{zone}, {x0}, {y0}]")
    return c


def mesh_corners(mesh_rows, wanted: set[str]) -> dict[str, list[int]]:
    """Square code → corner (corner()) of the `wanted` squares, from the records of every mesh. Fails if a wanted
    square is missing, or two records of one code disagree."""
    out: dict[str, list[int]] = {}
    for r in mesh_rows:
        code = r["CUADRICULA"]
        if code not in wanted:
            continue
        c = corner(r)
        if out.setdefault(code, c) != c:
            raise RuntimeError(f"square {code} has two corners, {out[code]} and {c}")
    missing = sorted(wanted - set(out))
    if missing:
        raise RuntimeError(f"{len(missing)} squares not in the mesh: {missing[:8]}")
    return dict(sorted(out.items()))


def dbf_rows(zip_path):
    """The records of the one .dbf of a mesh zip (CUADRICULA, POS, XCENTROIDE, YCENTROIDE)."""
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".dbf")]
        if len(names) != 1:
            raise RuntimeError(f"{zip_path.name}: expected one .dbf, found {names}")
        with zf.open(names[0]) as fh:
            yield from records(io.BufferedReader(fh), ["CUADRICULA", "POS", "XCENTROIDE", "YCENTROIDE"], "latin-1")


class Ieet(Source):
    info = SourceInfo(
        id="bdn_ieet",
        title=f"Inventario Español de Especies Terrestres: 10 km UTM squares of the Atlas de los Mamíferos Terrestres "
        f"({PERIOD})",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO): Banco de Datos de la "
        "Naturaleza, Inventario Español del Patrimonio Natural y de la Biodiversidad",
        homepage=HOMEPAGE,
        # The page states no licence; MITECO's legal notice puts its content under Ley 37/2007 (as especies.py).
        license="Public-sector information, reusable citing the source (Ley 37/2007)",
        description="The database of the Inventario Español de Especies Terrestres (2015 edition), with the 10 km UTM "
        "squares where each species was recorded, and the 10 km UTM mesh of the Peninsula, the Balearic Islands, "
        "Ceuta and Melilla and of the Canary Islands. The map reads the rabbit, roe deer, wild boar and red deer, all "
        f"recorded by the Atlas de los Mamíferos Terrestres de España ({PERIOD}).",
        used_for=["Panel «Cazador y presa» (where the rabbit, roe deer and wild boar live)", "Unciv Deer resource"],
    )

    def fetch(self, force=False):
        for url in [DB_URL, *MESH_URLS]:
            self.download(url, file(url), force=force, expect_binary=True)

    def process(self):
        key = read_manifest(self.id)[file(DB_URL)]["sha256"]
        with from_zip(self.raw_dir / file(DB_URL), self.raw_dir / DB_FILE, key) as db:
            counted = Counter()

            def rows():
                for r in db.rows(TABLE, COLUMNS):
                    counted["rows"] += 1
                    yield r
            cells = species_cells(rows())
            recorded = db.row_count(TABLE)
        wanted = {c for cs in cells.values() for c in cs}
        squares = mesh_corners((r for url in MESH_URLS for r in dbf_rows(self.raw_dir / file(url))), wanted)
        print(f"    {TABLE}: {counted['rows']} rows read, {recorded} recorded; "
              + ", ".join(f"{k} {len(v)} squares" for k, v in cells.items()))
        return {
            "vintage": f"MITECO (BDN), IEET 2015, Atlas de los Mamíferos Terrestres {PERIOD}",
            "_files": [file(DB_URL), *(file(u) for u in MESH_URLS)],
            "period": PERIOD,
            "grid": "UTM 10 km, ETRS89, each square in its own zone (27-31)",
            "species": {k: {"name": " ".join(SPECIES[k]), "cells": v} for k, v in cells.items()},
            "squares": squares,
            "table_rows": {"read": counted["rows"], "recorded": recorded},
        }
