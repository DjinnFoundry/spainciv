"""The Roman roads of Hispania: Pau de Soto's «Roman roads from Hispania» (Zenodo 14254118, 2024-12-01, CC BY 4.0), the
Hispania part of the Itiner-e atlas (DECISIONS F287).

A plain shapefile in WGS84 (`.CPG` UTF-8): 720 polylines, none empty. Most records name a road by its two end places
joined by `_` («Caesaraugusta_Segontia», the ancient names where known); 21 have no `_`, three of them with two places
split by `-` or `, ` («Obila-Quijorna»), the rest one place («Baelo»), and a few name three. Each has
its `Type` (Main Road or Secondary Road) and its `Segment_s` (Certain, Conjectured or Hypothetical, as Itiner-e's data
field description defines them), and some a short bibliographic reference. The date fields `Lower_Date` and
`Upper_Date` are 0 on every record, a value the dataset does not define (Itiner-e writes 9999 for an uncertain or
missing date), and `Itinerary`, `Cons_per_e` and `Descriptio` are empty, so none is read. `Shape_Leng` is 0 on three records: each line's length is
measured again on the ellipsoid from its geometry (ferrocarril_historico.ground_km).

`fetch` downloads six of the record's eight files (not the `.sbn`/`.sbx` spatial index) and checks each against the md5 Zenodo's API publishes; a mismatch
stops it and forgets the file. `process` refuses a `Type` or `Segment_s` it does not know.
"""

from __future__ import annotations

import hashlib
import re

from ...core import dbf, shp
from ...core.source import Source, SourceInfo
from .ferrocarril_historico import ground_km

RECORD = "14254118"
DOI = "10.5281/zenodo.14254118"
HOME = f"https://doi.org/{DOI}"
VINTAGE = "2024-12-01"  # the record's publication date; it has one version
FILE_URL = f"https://zenodo.org/api/records/{RECORD}/files/{{name}}/content"
ATTRIBUTION = "Pau de Soto, «Roman roads from Hispania», Itiner-e, Zenodo 2024, doi:10.5281/zenodo.14254118, CC BY 4.0"
# The record's files and the md5 its API lists (checked 2026-12-04).
FILES = {
    "Hispaniae.shp": "216099d0f523b46767c4b404d369ae06",
    "Hispaniae.shx": "eaceeee89b808a13da94a45b43ae9423",
    "Hispaniae.dbf": "6195383dcc08a761813dc2919a114f55",
    "Hispaniae.prj": "c742bee3d4edfc2948a2ad08de1790a5",
    "Hispaniae.CPG": "ae3b3df9970b49b6523e608759bc957d",
    "Hispaniae.shp.xml": "2ae60500157b9f16ee58231eb8d9e349",
}
TYPES = {"Main Road": "main", "Secondary Road": "secondary"}
CERTAINTY = {"Certain": "certain", "Conjectured": "conjectured", "Hypothetical": "hypothetical"}
NO_BIB = "Adapted from"  # a reference that names no work
DECIMALS = 5  # about a metre


class ItinereError(ValueError):
    """A file or a record does not read as expected."""


def md5_of(path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


# Without `_`, two places are split by a comma or a hyphen before a capital («Obila-Quijorna»).
ALT_SEP = re.compile(r",\s+|(?<=\w)-(?=[A-ZÁÉÍÓÚÑ])")


def road_name(raw: str) -> str:
    """The end places as the map shows them, spaces tidied: «Caesaraugusta_Segontia» → «Caesaraugusta – Segontia». A
    lone «a» between them («Salmantica_a_Capara», Spanish for "to") goes; a record without `_` is split by ALT_SEP,
    and a single place stays as it is."""
    parts = raw.split("_") if "_" in raw else ALT_SEP.split(raw.strip())
    return " – ".join(" ".join(p.split()) for p in parts if p.strip() and p.strip() != "a")


def bibliography(raw: str | None) -> str | None:
    """The record's reference, or None when it is empty or just «Adapted from»."""
    s = " ".join((raw or "").split())
    return None if not s or s.rstrip(" :.").lower() == NO_BIB.lower() else s


def read_roads(shp_file, dbf_file) -> list[dict]:
    """Each record: name, type, certainty, reference, lon/lat parts (DECIMALS) and km on the ellipsoid."""
    rows = list(dbf.records(dbf_file, encoding="utf-8"))
    shapes = list(shp.polylines(shp_file))
    if len(rows) != len(shapes):
        raise ItinereError(f"{len(rows)} rows and {len(shapes)} shapes")
    out = []
    for k, (r, parts) in enumerate(zip(rows, shapes)):
        if not parts:
            raise ItinereError(f"record {k} ({r.get('Name')!r}) has no geometry")
        kind, cert = (r.get("Type") or "").strip(), (r.get("Segment_s") or "").strip()
        if kind not in TYPES:
            raise ItinereError(f"record {k}: unknown Type {kind!r}")
        if cert not in CERTAINTY:
            raise ItinereError(f"record {k}: unknown Segment_s {cert!r}")
        lines = [[(lon, lat) for lon, lat in part] for part in parts if len(part) >= 2]
        out.append({"name": road_name(r.get("Name") or ""), "type": TYPES[kind], "cert": CERTAINTY[cert],
                    "bib": bibliography(r.get("Bibliograp")), "km": round(ground_km(lines), 2),
                    "line": [[[round(lon, DECIMALS), round(lat, DECIMALS)] for lon, lat in part] for part in lines]})
    return out


class ItinereHispania(Source):
    info = SourceInfo(
        id="itinere_hispania",
        title="Roman roads from Hispania (Itiner-e)",
        publisher="Pau de Soto (Universitat Autònoma de Barcelona), Itiner-e",
        homepage=HOME,
        license="CC BY 4.0 (" + ATTRIBUTION + "). The roads are snapped to the links between hexes and to the "
        "Unciv map's tiles",
        description="The Roman roads of the Iberian Peninsula digitised for the Itiner-e atlas of the roads of the "
        "Roman Empire: 720 segments, each with a name (most by its two end places, ancient names where known), whether "
        "it is a main or a secondary road and how sure its line is (certain, conjectured or hypothetical), some with a "
        "short reference. No Balearic roads. Published 1 December 2024.",
        used_for=["The Roman roads switch of the map", "The roads of the Unciv mod's map along the main Roman roads"],
    )

    def fetch(self, force=False):
        for name, md5 in FILES.items():
            path = self.download(FILE_URL.format(name=name), name, force=force, expect_binary=True)
            if (got := md5_of(path)) != md5:
                self.discard(name)
                raise ItinereError(f"{name}: md5 {got} is not the record's {md5}")

    def process(self):
        with open(self.raw_dir / "Hispaniae.shp", "rb") as s, open(self.raw_dir / "Hispaniae.dbf", "rb") as d:
            roads = read_roads(s, d)
        km = sum(r["km"] for r in roads)
        print(f"    {len(roads)} segments, {km:,.0f} km; " + ", ".join(
            f"{v} {sum(1 for r in roads if v in (r['type'], r['cert']))}"
            for v in (*TYPES.values(), *CERTAINTY.values())))
        return {"vintage": VINTAGE, "_files": list(FILES), "doi": DOI, "attribution": ATTRIBUTION, "roads": roads}
