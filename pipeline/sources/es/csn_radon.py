"""Radon potential of Spain (Consejo de Seguridad Nuclear, «Mapa del potencial de radón de España», 2017), for the
lens «Radón en casa» (pipeline/build/spain_radon.py; DECISIONS F295, E696, A385).

The CSN's map page (PAGE) offers the map «como shapefile para ArcGIS» (ZIP_URL). The zip holds one Esri File
Geodatabase, `Unidades_potencial_radón.gdb`, read in memory with core.filegdb: its members are written with
backslashes and a «ó» that is not UTF-8, so each is found by its basename. The table
`unidades_litoestratigraficas_categorias` has 8 rows, each a dissolved multipolygon of one of the five classes
(`cat_radon`, with `cod_color` 1-5 and the CSN's own `Shape_Area` in m²), in ETRS89 / UTM zone 30N.

The radon potential of an area is the level of radon that 10 % of its buildings exceed (the 90th percentile), measured
on the ground or first floor (the map page and the preamble of the CSN's Instrucción IS-47, BOE-A-2025-8734). The CSN
made the map from its national database of measurements in homes, the MARNA map of natural gamma radiation and the
lithostratigraphic map (IS-47).

The Canary Islands are drawn in an inset south-west of the peninsula, in their own UTM zone 28 coordinates moved by
INSET_SHIFT at scale 1 (each island's width and height match). The shift was fitted against the SIANE outlines of
provinces 35 and 38 projected to UTM 28, with bounding-box residuals under 300 m (E696). A ring lies in the inset when
all its points are inside INSET_BOX; `process` fails when a ring straddles the box, when an inset ring does not land
on the Canaries or when another ring does. Ceuta and Melilla are in their true UTM 30 positions.

Rings are simplified to SIMPLIFY metres in UTM (core.geo.simplify), then turned into longitude and latitude
(core.utm). The area of each row's rings must be within AREA_TOLERANCE of its `Shape_Area`.

TLS: csn.es chains to HARICA TLS RSA Root CA 2021, which Python's bundle lacks (tls.HARICA_ROOT). The zip is pinned
by its SHA-256, so a new edition of the map stops `process` until it is reviewed.

Licence (an open question, DECISIONS F295): the map has no open licence and no record on datos.gob.es. The CSN's legal
notice (LEGAL_URL) forbids any use of its site's contents without its express authorisation, and its one exception is
narrower than this map: «los contenidos que sean considerados como datos abiertos en la Sede Electrónica y publicados
según lo previsto en el RD 1495/2011, de 24 de octubre, de desarrollo de la Ley 37/2007, sobre reutilización de la
información del sector público estatal podrán ser objeto de reproducción siempre que los contenidos permanezcan
íntegros y sea citada la fuente de los mismos». The lens reduces the polygons to a class per hex, so it does not
reproduce them intact either. Our reading, which the CSN has not confirmed: the map is public-sector information the
CSN publishes for download, and its reuse follows the general conditions of Ley 37/2007, art. 8: the meaning is not
distorted (the classes and their bounds are the CSN's), the source is cited (CITATION, as the map page asks) and the
date of the last update is given (VINTAGE: the file's version 1.1, Last-Modified 2023-01-20). Art. 8 also lists
«que el contenido de la información [...] no sea alterado», which a class per hex could be read to break.
Before the map is published, either the CSN confirms this reading in writing (its «Buzón de consultas») or the
project's owner takes the decision.

The warning that the map does not replace measuring a home, and the advice to measure with an ISO 17025 accredited
laboratory, are from the CSN's frequently asked questions on radon in homes (spain_radon.FAQ), not from the map page.
"""

from __future__ import annotations

import io
import zipfile

from ...core.fetch import sha256_of
from ...core.filegdb import Table, find_table
from ...core.geo import ring_area, simplify
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat
from .tls import HARICA_ROOT

PAGE = "https://www.csn.es/mapa-del-potencial-de-radon-en-espana"
ZIP_URL = ("https://www.csn.es/documents/10182/1470017/Descargar+datos+como+shapefile+para+AcGIS.zip/"
           "20d05c81-d54b-d65a-2592-174decf1833c?version=1.1&t=1674227891000")
LEGAL_URL = "https://www.csn.es/documents/10182/1983267/aviso+legal"
ZIP = "potencial_radon.zip"
ZIP_SHA256 = "e0336b5ea2465c3da0757cfd5ba46248a4828fe8dbe89ee3c67680d6c8166cf8"
CITATION = "Mapa del Potencial de Radón de España CSN, 2017"
VINTAGE = "CSN, 2017 · v1.1 (2023-01-20)"  # the map's year; the file's version and Last-Modified (Ley 37/2007, art. 8 d)
TABLE = "unidades_litoestratigraficas_categorias"
WKT_START = 'PROJCS["ETRS_1989_UTM_Zone_30N"'
MAX_MEMBERS = 60
MAX_MEMBER = 60_000_000  # bytes; the table is 32.6 MB

# (cat_radon as the table writes it, cod_color, lower and upper bound in Bq/m³ of the class's own label)
CATEGORIES = [("< 100", 1, None, 100), ("101 - 200", 2, 101, 200), ("201 - 300", 3, 201, 300),
              ("301 - 400", 4, 301, 400), ("> 400", 5, 400, None)]

# The Canaries' inset: a ring is in it when all its points have x < 140 km and y < 4,090 km (UTM 30). Its points are
# UTM 28 coordinates plus INSET_SHIFT (E696). Ceuta (x ≈ 290 km) and Ayamonte (y ≈ 4,120 km) fall outside the box.
INSET_BOX = (140_000.0, 4_090_000.0)
INSET_SHIFT = (-524_451.0, 822_930.0)
CANARIES = ((-18.3, -13.3), (27.5, 29.5))  # lon, lat: where every inset ring must land, and no other ring
SIMPLIFY = 50.0  # metres
DIGITS = 6
AREA_TOLERANCE = 0.005


def class_of(cat: str, cod: int) -> int:
    """The class index 0-4 of a row; fails on an unknown label or a colour code that disagrees with it."""
    for i, (label, code, _, _) in enumerate(CATEGORIES):
        if cat == label:
            if cod != code:
                raise ValueError(f"{TABLE}: cat_radon {cat!r} with cod_color {cod}, {code} expected")
            return i
    raise ValueError(f"{TABLE}: unknown cat_radon {cat!r}")


def in_inset(ring: list[tuple[float, float]]) -> bool:
    """True when the ring lies in the Canaries' inset; fails when it straddles the inset's box."""
    xmax, ymax = INSET_BOX
    inside = sum(x < xmax and y < ymax for x, y in ring)
    if 0 < inside < len(ring):
        raise ValueError(f"a ring of {len(ring)} points has {inside} inside the Canaries' inset box and the rest out")
    return inside > 0


def on_canaries(lon: float, lat: float) -> bool:
    (lon0, lon1), (lat0, lat1) = CANARIES
    return lon0 <= lon <= lon1 and lat0 <= lat <= lat1


def unproject(ring: list[tuple[float, float]], inset: bool) -> list[tuple[float, float]]:
    """A ring in the table's coordinates as (lon, lat): an inset ring moved back to UTM 28, any other in UTM 30.
    Fails when an inset ring leaves the Canaries or another ring lands there."""
    if inset:
        dx, dy = INSET_SHIFT
        out = [utm_to_lonlat(x - dx, y - dy, 28) for x, y in ring]
    else:
        out = [utm_to_lonlat(x, y, 30) for x, y in ring]
    if inset and not all(on_canaries(*p) for p in out):
        raise ValueError(f"an inset ring of {len(ring)} points does not land on the Canary Islands")
    if not inset and any(on_canaries(*p) for p in out):
        raise ValueError(f"a ring of {len(ring)} points outside the inset lands on the Canary Islands")
    return out


def member_reader(z: zipfile.ZipFile):
    """read(basename) → bytes of the zip's member with that basename (names use «\\» and a non-UTF-8 «ó»)."""
    infos = z.infolist()
    if len(infos) > MAX_MEMBERS:
        raise ValueError(f"{ZIP}: {len(infos)} members, at most {MAX_MEMBERS} expected")
    if big := [i.filename for i in infos if i.file_size > MAX_MEMBER]:
        raise ValueError(f"{ZIP}: members over {MAX_MEMBER} bytes: {big}")
    by_base: dict[str, zipfile.ZipInfo] = {}
    for info in infos:
        base = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
        if base and base in by_base:
            raise ValueError(f"{ZIP}: two members named {base}")
        by_base[base] = info

    def read(name: str) -> bytes:
        if name not in by_base:
            raise ValueError(f"{ZIP}: no member {name}")
        return z.read(by_base[name])
    return read


def parse(table: Table, tol: float = SIMPLIFY) -> dict:
    """The interim document from the table."""
    if table.geometry is None or not table.geometry.wkt.startswith(WKT_START):
        raise ValueError(f"{TABLE}: not in ETRS89 / UTM 30N: "
                         f"{table.geometry.wkt[:80] if table.geometry else 'no geometry'!r}")
    rings: list[list] = [[] for _ in CATEGORIES]
    area = [0.0] * len(CATEGORIES)
    points = [0, 0]
    for row in table.rows():
        k = class_of(row["cat_radon"], row["cod_color"])
        measured = 0.0
        for ring in table.rings(row["Shape"]):
            measured += ring_area(ring)
            inset = in_inset(ring)
            kept = simplify(ring, tol)
            points[0] += len(ring)
            points[1] += len(kept)
            rings[k].append([[round(lon, DIGITS), round(lat, DIGITS)] for lon, lat in unproject(kept, inset)])
        if abs(abs(measured) - row["Shape_Area"]) > AREA_TOLERANCE * row["Shape_Area"]:
            raise ValueError(f"{TABLE} row {row['OBJECTID']}: its rings cover {abs(measured) / 1e6:,.1f} km², "
                             f"Shape_Area says {row['Shape_Area'] / 1e6:,.1f} km²")
        area[k] += row["Shape_Area"] / 1e6
    if missing := [CATEGORIES[k][0] for k in range(len(CATEGORIES)) if not rings[k]]:
        raise ValueError(f"{TABLE}: no rows of the classes {missing}")
    return {
        "vintage": VINTAGE, "citation": CITATION,
        "classes": [{"id": k, "label": label, "from": lo, "to": hi} for k, (label, _, lo, hi) in enumerate(CATEGORIES)],
        "rings": rings, "area_km2": [round(a, 1) for a in area],
        "inset": {"shift": list(INSET_SHIFT), "box": list(INSET_BOX)},
        "points": {"read": points[0], "kept": points[1]},
    }


def read_zip(data: bytes) -> Table:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return find_table(member_reader(z), TABLE)


class CsnRadon(Source):
    info = SourceInfo(
        id="csn_radon",
        title="«Mapa del potencial de radón de España» (radon potential map, FileGDB)",
        publisher="Consejo de Seguridad Nuclear",
        homepage=PAGE,
        license=f"No open licence. The CSN's legal notice ({LEGAL_URL}) forbids use without express authorisation, "
        "except that «los contenidos que sean considerados como datos abiertos en la Sede Electrónica y publicados "
        "según lo previsto en el RD 1495/2011 [...] podrán ser objeto de reproducción siempre que los contenidos "
        "permanezcan íntegros y sea citada la fuente de los mismos»; this map has no open-data record. Used under the "
        "general conditions of Ley 37/2007, art. 8 (meaning not distorted, source cited, date of last update given: "
        f"file version 1.1, 2023-01-20), our reading, not yet confirmed by the CSN; citation the CSN asks for: "
        f"«{CITATION}»",
        description="The five classes of radon potential of the CSN's 2017 map: under 100, 101-200, 201-300, 301-400 "
        "and over 400 Bq/m³, the level of radon that one building in ten exceeds on the ground or first floor. The CSN "
        "made it from measurements in homes, the MARNA map of natural gamma radiation and the lithostratigraphic map. "
        "An estimate by zones: in its FAQ the CSN says it can never replace measuring a home. Credit, as the CSN asks: «" +
        CITATION + "».",
        used_for=["«Radón en casa» lens"],
    )

    def fetch(self, force=False):
        path = self.download(ZIP_URL, ZIP, force=force, expect_binary=True, cafile=HARICA_ROOT)
        if (sha := sha256_of(path)) != ZIP_SHA256:
            raise ValueError(f"{ZIP}: SHA-256 {sha} is not the pinned {ZIP_SHA256}: the CSN changed the file; review "
                             "it and pin the new one (DECISIONS F295)")

    def process(self):
        path = self.raw_dir / ZIP
        if (sha := sha256_of(path)) != ZIP_SHA256:
            raise ValueError(f"{ZIP}: SHA-256 {sha} is not the pinned {ZIP_SHA256} (run fetch, DECISIONS F295)")
        doc = parse(read_zip(path.read_bytes()))
        total = sum(doc["area_km2"])
        print(f"    {sum(map(len, doc['rings'])):,} rings; ring points {doc['points']['read']:,} → "
              f"{doc['points']['kept']:,} simplified to {SIMPLIFY:.0f} m; land share by class "
              + ", ".join(f"{c['label']} {a / total:.1%}" for c, a in zip(doc["classes"], doc["area_km2"])))
        return {**doc, "_files": [ZIP]}
