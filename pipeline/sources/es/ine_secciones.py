"""INE's census sections («secciones censales») as they stood on 1 January 2023: the polygon of each section, the unit
the Ministerio del Interior's polling stations belong to (infoelectoral_mesas), so the July 2023 general election can
be placed on the hexes section by section inside a municipality (pipeline/build/spain_elecciones.py, DECISIONS E594).

One ZIP («seccionado_2023.zip», «Contornos de secciones censales» of INE's cartography page) holds a shapefile in
ETRS89 / UTM zone 30N (EPSG:25830, the Canary Islands too) and its DBF, UTF-8 (the .CPG says so): CUSEC, the section's
ten-digit code (province 2, municipality 3, district 2, section 3), and CUMUN, its municipality's INE code. Each ring is
simplified (core.geo.simplify, SIMPLIFY metres, in UTM) before it is turned into longitude and latitude (core.utm) and
rounded to DIGITS decimals: a section is placed on 10 km hexes, so metres do not matter.
"""

from __future__ import annotations

import io
import zipfile

from ...core.dbf import records
from ...core.fetch import read_manifest, sha256_of
from ...core.geo import simplify
from ...core.shp import polygons
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat
from .tls import FNMT_COMPONENTES

PAGE = "https://www.ine.es/ss/Satellite?L=es_ES&c=Page&cid=1259952026632&p=1259952026632&pagename=ProductosYServicios%2FPYSLayout"
URL = "https://www.ine.es/prodyser/cartografia/seccionado_2023.zip"
ZIP = "seccionado_2023.zip"
ZIP_SHA256 = "7a15e700a4592d793230441cfcb4b72e40979998aef019ca644389271886bf1f"
LAST_MODIFIED = "Mon, 26 Feb 2024 12:45:50 GMT"
VINTAGE = "2023-01-01"
SIMPLIFY = 20.0  # metres
DIGITS = 5


def read_zip(path) -> tuple[list[dict], list]:
    """The DBF rows and the polygons (UTM metres) of the ZIP's shapefile, in file order."""
    with zipfile.ZipFile(path) as zf:
        name = lambda ext: next(n for n in zf.namelist() if n.upper().endswith(ext))
        rows = list(records(io.BytesIO(zf.read(name(".DBF"))), ["CUSEC", "CUMUN"], encoding="utf-8"))
        shapes = list(polygons(io.BytesIO(zf.read(name(".SHP")))))
    if len(rows) != len(shapes):
        raise ValueError(f"{ZIP}: {len(rows)} rows and {len(shapes)} shapes")
    return rows, shapes


def parse(rows: list[dict], shapes: list) -> dict:
    """{sections: {CUSEC: [[[lon, lat], …] ring, …]}, points: {read, kept}}; a section with no shape or a code that is
    not ten digits fails, and so does a code twice."""
    out, read, kept = {}, 0, 0
    for row, parts in zip(rows, shapes):
        code = row["CUSEC"]
        if not (len(code) == 10 and code.isdigit()) or row["CUMUN"] != code[:5]:
            raise ValueError(f"{ZIP}: section code {code!r} (municipality {row['CUMUN']!r})")
        if code in out:
            raise ValueError(f"{ZIP}: section {code} twice")
        if not parts:
            raise ValueError(f"{ZIP}: section {code} has no shape")
        rings = []
        for ring in parts:
            read += len(ring)
            small = simplify(ring, SIMPLIFY)
            kept += len(small)
            rings.append([[round(c, DIGITS) for c in utm_to_lonlat(x, y, 30)] for x, y in small])
        out[code] = rings
    return {"sections": out, "points": {"read": read, "kept": kept}}


class IneSecciones(Source):
    info = SourceInfo(
        id="ine_secciones",
        title="Census sections of Spain on 1 January 2023 (contours)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE,
        license="CC BY 4.0 (INE legal notice): reuse citing the source as «Elaboración propia con datos del INE»; INE "
        "does not endorse this map",
        description="The polygon of each of Spain's 36,462 census sections on 1 January 2023 (ETRS89 / UTM 30N), with "
        "its ten-digit code: the unit the Ministerio del Interior files each polling station under. Source: INE.",
        used_for=["The general election of July 2023 placed on the hexes section by section"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, ZIP, force=force, expect_binary=True, cafile=FNMT_COMPONENTES)
        if (sha := read_manifest(self.id)[ZIP]["sha256"]) != ZIP_SHA256:
            raise ValueError(f"{ZIP}: SHA-256 {sha} is not the pinned {ZIP_SHA256}; INE may have revised the file")

    def process(self) -> dict:
        path = self.raw_dir / ZIP
        if (sha := sha256_of(path)) != ZIP_SHA256:
            raise ValueError(f"{ZIP}: SHA-256 {sha} is not the pinned {ZIP_SHA256} (run fetch ine_secciones)")
        doc = parse(*read_zip(path))
        print(f"    {len(doc['sections']):,} sections; ring points {doc['points']['read']:,} → "
              f"{doc['points']['kept']:,} simplified to {SIMPLIFY:g} m")
        return {"vintage": VINTAGE, "last_modified": LAST_MODIFIED, "sections": doc["sections"], "_files": [ZIP]}
