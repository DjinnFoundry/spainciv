"""Spain's railway network year by year, 1848–2023: the track sections and the stations of the Universitat de Lleida's
"Railways of Spain GIS (1848-2023)" (Esteban-Oliver & Martí-Henneberg, CORA, doi:10.34810/data917, CC BY 4.0;
DECISIONS F110, F111).

Six zipped shapefiles in EPSG:3034 (ETRS89 / LCC Europe), one pair of lines and stations per gauge: high speed,
Iberian and narrow. Every line section has an opening year and, if it closed, a closure year and maybe a reopening;
every station too. The station layers are points, but their tables carry the coordinates, so only the .dbf is read.

Field quirks, normalised here: IberianGauge_Stations spells the closure `CLOUSURE` and has REOPENING as text ("" or
"0"); NarrowGauge_Stations has `XCOORD`/`YCOORD` where the others have `COORDX`/`COORDY`; the high-speed lines have
`LENGTH_KM` where the others have `LENGTH`. Neither length is used: the paper says metres but the values are planar
km in EPSG:3034, which runs 0.4–2.6 % short of the ground in Spain (core/lcc.py `scale`), so each section's km is
measured again on the ellipsoid (`ground_km`) from the unprojected geometry, before it is simplified for the map.
TYPE (station or halt, coded 0/1/3 without a key) is not used either.

A station without an opening year (8, all on the line "Intermodal/Término"), without coordinates (2) or with a closure
before its opening (1, Girona (St Feliu): 1982 and 1963) is left out and counted; a section with years out of order
stops the processing (none in version 1.0). Years are corrected only by the rows of data/ferrocarril_historico_correcciones.csv, each with an official
source and our name for the record, the panel's label; a row that matches no record, or whose record no longer holds the row's `from`, stops the processing, so a
new version of the data is never silently overwritten.

The host (dataverse.csuc.cat) sits behind a bot challenge that answers a browser's User-Agent with an HTML page; the
pipeline's own User-Agent gets the files. Each file is checked against the md5 of the dataset's version 1.0, and
`process` refuses a file that is not a zip.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

from ...core import dbf, shp
from ...core.lang import Text, tr
from ...core.lcc import EPSG3034
from ...core.source import Source, SourceInfo
from ..mirta import simplify_line

DOI = "doi:10.34810/data917"
VERSION = "1.0"
HOME = "https://doi.org/10.34810/data917"
API = "https://dataverse.csuc.cat/api"
LISTING = f"{API}/datasets/:persistentId/versions/{VERSION}/files?persistentId={DOI}"
LISTING_FILE = "files.json"
FILE_URL = API + "/access/datafile/{id}"
ARTICLE = "https://doi.org/10.1017/S021261092400003X"
ATTRIBUTION = "Esteban-Oliver & Martí-Henneberg (2023), Railways of Spain GIS (1848-2023), CORA, CC BY 4.0"
CORRECTIONS = Path(__file__).parent / "data" / "ferrocarril_historico_correcciones.csv"

# Dataverse file id and md5 of version 1.0.
FILES = {
    "HighSpeed_lines.zip": (60283, "f817e78bea0358b7274bd02a71ec1816"),
    "HighSpeed_Stations.zip": (60292, "6801f72c45ad837c773d3bf307741f58"),
    "IberianGauge_Lines.zip": (60294, "7860ae799d8ab0b744422db7bc199cd3"),
    "IberianGauge_Stations.zip": (60290, "f85b83a17212c3add5151dd36b9ca389"),
    "NarrowGauge_Lines.zip": (60282, "9bb2a1fad5b88abc152fb7e1769f3965"),
    "NarrowGauge_Stations.zip": (60285, "379a38356d5e7c6e3ff847a0e66cf4d4"),
    "Readme.txt": (60298, "6a51b8056d0310829905d529597e6959"),
}
CLASSES = ("hsr", "iberian", "narrow")  # the index is the class number in tren_historia.json
LAYERS = {"hsr": ("HighSpeed_lines.zip", "HighSpeed_Stations.zip"),
          "iberian": ("IberianGauge_Lines.zip", "IberianGauge_Stations.zip"),
          "narrow": ("NarrowGauge_Lines.zip", "NarrowGauge_Stations.zip")}
LAYERS_FILES = [f for pair in LAYERS.values() for f in pair]
SIMPLIFY_M = 50  # metres in EPSG:3034, far finer than a 10 km hex; km is measured before

# LINE and SECTION strings the data writes in English, with their Spanish (the rest are names).
ENGLISH = {
    "Madrid-Galicia and Madrid-Irún TAV": "TAV Madrid-Galicia y Madrid-Irún",
    "Madrid-Asturias and Madrid-Irun TAV": "TAV Madrid-Asturias y Madrid-Irún",
    "Mediterranean Corridor": "Corredor Mediterráneo",
    "West of Spain": "Oeste de España",
    "Various-West of Spain": "Varios-Oeste de España",
    "East and south of Spain": "Este y sur de España",
    "Various-East and south of Spain": "Varios-Este y sur de España",
    "Figueres-France": "Figueres-Francia",
}

# GRS80, for ground distances on the ellipsoid
_A, _F = 6378137.0, 1 / 298.257222101
_E2 = 2 * _F - _F * _F


class RailHistoryError(ValueError):
    """A file or a correction does not read as expected."""


def name_text(s: str | None) -> Text | str | None:
    """A LINE or SECTION as the map shows it: as the data writes it, translated where the data wrote English, None
    when blank (never a made-up name)."""
    s = (s or "").strip()
    if not s:
        return None
    return tr(ENGLISH[s], s) if s in ENGLISH else s


def year(v) -> int:
    """A year field: a number, or text ("", "0", "1999") in IberianGauge_Stations.REOPENING; blank is 0."""
    if v in (None, ""):
        return 0
    return int(float(v))


def ground_km(parts: list[list[tuple[float, float]]]) -> float:
    """Length on the GRS80 ellipsoid of lon/lat polylines: each step with the meridional and prime-vertical radii at
    its mean latitude (steps are metres to a few km long, where this is exact to well under a metre)."""
    total = 0.0
    for pts in parts:
        for (lon0, lat0), (lon1, lat1) in zip(pts, pts[1:]):
            phi = math.radians((lat0 + lat1) / 2)
            w = 1 - _E2 * math.sin(phi) ** 2
            m, n = _A * (1 - _E2) / w ** 1.5, _A / math.sqrt(w)
            total += math.hypot(n * math.cos(phi) * math.radians(lon1 - lon0), m * math.radians(lat1 - lat0))
    return total / 1000


def _zip(path: Path) -> zipfile.ZipFile:
    if not zipfile.is_zipfile(path):
        head = path.read_bytes()[:200].decode("utf-8", "replace")
        raise RailHistoryError(f"{path.name} is not a zip (a bot-challenge page?): {head!r}")
    return zipfile.ZipFile(path)


def _member(z: zipfile.ZipFile, ext: str) -> str:
    names = [n for n in z.namelist() if n.lower().endswith(ext)]
    if len(names) != 1:
        raise RailHistoryError(f"expected one {ext} in the zip, found {names}")
    return names[0]


def read_lines(path: Path, cls: str) -> list[dict]:
    """The line sections of one gauge: years, names and lon/lat parts (unprojected, simplified) with ground km."""
    with _zip(path) as z:
        with z.open(_member(z, ".dbf")) as f:
            rows = list(dbf.records(f))
        with z.open(_member(z, ".shp")) as f:
            shapes = list(shp.polylines(f))
    if len(rows) != len(shapes):
        raise RailHistoryError(f"{path.name}: {len(rows)} rows and {len(shapes)} shapes")
    out = []
    for r, parts in zip(rows, shapes):
        if not parts:
            raise RailHistoryError(f"{path.name}: F_ID {r['F_ID']} has no geometry")
        ll = [[EPSG3034.inverse(x, y) for x, y in part] for part in parts if len(part) >= 2]
        km = ground_km(ll)
        line = [[[round(lon, 5), round(lat, 5)] for lon, lat in
                 (EPSG3034.inverse(x, y) for x, y in simplify_line(part, SIMPLIFY_M))] for part in parts if len(part) >= 2]
        out.append({"cls": cls, "f_id": r["F_ID"], "open": year(r["OPENING"]), "close": year(r["CLOSURE"]),
                    "reopen": year(r["REOPENING"]), "line": r["LINE"] or "", "code": r["LINE_CODE"] or "",
                    "section": r["SECTION"] or "", "km": round(km, 3), "parts": line})
    return out


def read_stations(path: Path, cls: str) -> list[dict]:
    """The stations and halts of one gauge, from the table (closure and coordinate fields normalised)."""
    with _zip(path) as z:
        with z.open(_member(z, ".dbf")) as f:
            rows = list(dbf.records(f))
    out = []
    for r in rows:
        x, y = r.get("COORDX", r.get("XCOORD")), r.get("COORDY", r.get("YCOORD"))
        rec = {"cls": cls, "name": r["NAME"], "open": year(r["OPENING"]),
               "close": year(r["CLOSURE"] if "CLOSURE" in r else r["CLOUSURE"]), "reopen": year(r["REOPENING"]),
               "line": r["LINE"] or "", "code": r["LINE_CODE"] or "", "section": r["SECTION"] or "", "lonlat": None}
        if x and y:
            lon, lat = EPSG3034.inverse(x, y)
            rec["lonlat"] = [round(lon, 5), round(lat, 5)]
        out.append(rec)
    return out


def read_corrections(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


FIELDS = {"OPENING": "open", "CLOSURE": "close", "REOPENING": "reopen"}


def apply_corrections(lines: list[dict], stations: list[dict], rows: list[dict]) -> list[dict]:
    """Apply each correction row to the one record it names (a line by F_ID, a station by name, with the class and
    LINE_CODE); raise if a row names no record, several, or one whose value is no longer the row's `from`. Returns
    what was applied, for the panel."""
    applied = []
    for row in rows:
        field = FIELDS.get(row["field"])
        if field is None or row["layer"] not in CLASSES:
            raise RailHistoryError(f"correction {row}: unknown layer or field")
        key = row["f_id_or_station"]
        if key.isdigit():
            hits = [r for r in lines if r["cls"] == row["layer"] and r["f_id"] == int(key) and r["code"] == row["line_code"]]
        else:
            hits = [r for r in stations if r["cls"] == row["layer"] and r["name"] == key and r["code"] == row["line_code"]]
        if len(hits) != 1:
            raise RailHistoryError(f"correction {row['layer']} {key} {row['line_code']} matches {len(hits)} records")
        rec, old, new = hits[0], int(row["from"]), int(row["to"])
        if rec[field] != old:
            raise RailHistoryError(f"correction {row['layer']} {key}: {row['field']} is {rec[field]}, not {old}: "
                                   "the data changed; check the row against it")
        rec[field] = new
        applied.append({"cls": row["layer"], "f_id": rec.get("f_id"), "line": rec["line"], "section": rec["section"],
                        "station": None if key.isdigit() else key, "field": field, "from": old, "to": new,
                        "name": row["name"], "source": row["source_url"], "note": row["note"]})
    return applied


def years_ok(r: dict) -> bool:
    """Opening set; a closure not before it; a reopening only after a closure."""
    return bool(r["open"]) and (not r["close"] or r["close"] >= r["open"]) and (
        not r["reopen"] or (bool(r["close"]) and r["reopen"] > r["close"]))


def split_stations(stations: list[dict]) -> tuple[list[dict], dict]:
    """(stations kept, counts of those left out: no opening year, no coordinates, years out of order)."""
    kept, tally = [], Counter()
    for s in stations:
        if not s["open"]:
            tally["stations_no_year"] += 1
        elif not s["lonlat"]:
            tally["stations_no_coords"] += 1
        elif not years_ok(s):
            tally["stations_bad_years"] += 1
        else:
            kept.append(s)
    return kept, {k: tally.get(k, 0) for k in ("stations_no_year", "stations_no_coords", "stations_bad_years")}


def check_lines(lines: list[dict]) -> None:
    """A section with years out of order stops the processing: unlike a station, it cannot be left out unseen."""
    bad = [r for r in lines if not years_ok(r)]
    if bad:
        raise RailHistoryError(f"{len(bad)} sections with years out of order, e.g. {bad[0]['cls']} F_ID {bad[0]['f_id']}")


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class FerrocarrilHistorico(Source):
    info = SourceInfo(
        id="ferrocarril_historico",
        title="Railways of Spain GIS (1848-2023)",
        publisher="Guillermo Esteban-Oliver and Jordi Martí-Henneberg, Universitat de Lleida (CORA.RDR)",
        homepage=HOME,
        license="CC BY 4.0 (" + ATTRIBUTION + "). The Iberian and narrow-gauge layout is derived from OpenStreetMap "
        "(© OpenStreetMap contributors, ODbL) through Sierra (2010), and the high-speed layout from OpenStreetMap",
        description="Every section of railway track and every passenger station or halt that opened in Spain between "
        "1848 and 2023 (the Peninsula and the Balearic Islands; not the Canary Islands, Ceuta or Melilla), by gauge "
        "(high speed, Iberian, narrow), with its years of opening, closure and reopening, digitised from the National "
        "Topographic Map, RENFE maps and secondary sources. Version 1.0, data collected until November 2023. Article: "
        "The Spanish railway network, 1848–2023, Revista de Historia Económica 42(1), " + ARTICLE + ".",
        used_for=["The railway network in a year and When the railway arrived lenses"],
    )

    def fetch(self, force=False):
        listing = self.download(LISTING, LISTING_FILE, force=force)
        published = {f["dataFile"]["filename"]: f["dataFile"] for f in json.loads(listing.read_text())["data"]}
        for name, (fid, md5) in FILES.items():
            got = published.get(name, {})
            if got.get("id") != fid or got.get("md5") != md5:
                raise RailHistoryError(f"{name}: the dataset lists id {got.get('id')} md5 {got.get('md5')}, pinned "
                                       f"{fid} {md5}: a new version? Compare it before pinning it")
            path = self.download(FILE_URL.format(id=fid), name, force=force, expect_binary=True)
            if _md5(path) != md5:
                self.discard(name)
                raise RailHistoryError(f"{name}: md5 {_md5(path)} is not the dataset's {md5}")

    def process(self):
        lines, stations = [], []
        for cls, (lfile, sfile) in LAYERS.items():
            lines += read_lines(self.raw_dir / lfile, cls)
            stations += read_stations(self.raw_dir / sfile, cls)
        corrections = apply_corrections(lines, stations, read_corrections(CORRECTIONS))
        check_lines(lines)
        kept, left = split_stations(stations)
        km = sum(r["km"] for r in lines)
        print(f"    {len(lines)} sections ({km:,.0f} km on the ground), {len(kept)} stations kept of {len(stations)} "
              f"({left['stations_no_year']} without a year, {left['stations_no_coords']} without coordinates, "
              f"{left['stations_bad_years']} closing before they open); "
              f"{len(corrections)} corrections; openings {min(r['open'] for r in lines)}–{max(r['open'] for r in lines)}")
        return {"vintage": f"Railways of Spain GIS (1848-2023), v{VERSION}", "_files": [*LAYERS_FILES, "Readme.txt"],
                "attribution": ATTRIBUTION, "classes": list(CLASSES), "lines": lines, "stations": kept,
                "left_out": left, "corrections": corrections}

