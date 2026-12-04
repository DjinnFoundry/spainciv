"""Tiny DF4_8 GeoPackages for the noise tests (tests/test_sica_ruido.py, tests/test_spain_ruido.py), written with
sqlite3: GP header + WKB polygons in EPSG:3035 metres (shifted to ORIGIN, near Madrid), the two exposure schemas, an optional prefix on the table names
(as Fuenlabrada writes them) and an optional WAL mode left behind."""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

SRS = 3035
ORIGIN = (3_440_000, 2_020_000)  # EPSG:3035 squares are drawn from here, near Madrid, so they fall in Spain


def polygon(*rings: list[tuple[float, float]]) -> bytes:
    """A GeoPackage blob of a little-endian WKB polygon with these rings (closed here)."""
    body = struct.pack("<BII", 1, 3, len(rings))
    for ring in rings:
        pts = list(ring) + [ring[0]]
        body += struct.pack("<I", len(pts)) + b"".join(struct.pack("<2d", x, y) for x, y in pts)
    return b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", SRS) + body


def square(x0: float, y0: float, side: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x0 + side, y0), (x0 + side, y0 + side), (x0, y0 + side)]


def make(path: Path, *, kind: str = "road", contours: dict | None = None, exposure: list[dict] | None = None,
         prefix: str = "", wal: bool = False, srs: int = SRS, extra_tables: bool = True) -> Path:
    """A GeoPackage at `path`. `contours`: {table source part: [(category, unit, rings), …]}; `exposure`: rows of
    ExposureValue (kind road/rail/airport) or ExposureValueInAgglomeration (kind agglomeration)."""
    path = Path(path)
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.execute("pragma application_id = 1196444487")
    con.execute("pragma user_version = 10300")
    con.executescript(
        "create table gpkg_spatial_ref_sys (srs_name text, srs_id integer primary key, organization text, "
        "organization_coordsys_id integer, definition text, description text);"
        "create table gpkg_contents (table_name text primary key, data_type text, identifier text, description text, "
        "last_change text, min_x real, min_y real, max_x real, max_y real, srs_id integer);"
        "create table gpkg_geometry_columns (table_name text, column_name text, geometry_type_name text, srs_id integer,"
        " z integer, m integer);")
    con.execute("insert into gpkg_spatial_ref_sys values ('ETRS89-LAEA', ?, 'EPSG', ?, 'undefined', '')", (srs, srs))
    for src, feats in (contours or {}).items():
        for period in ("Lnight",) + (("Lden",) if extra_tables else ()):
            t = f"{prefix}NoiseContours_{src}_{period}"
            geom = "location" if src.startswith("majorAirports") else "geom"
            unit_col = "ICAOCode" if src.startswith("majorAirports") else "umeCod"
            con.execute(f'create table "{t}" (fid integer primary key, {geom} blob, category text, source text, '
                        f'{unit_col} text, measureTime_beginPosition text)')
            con.execute("insert into gpkg_contents (table_name, data_type, srs_id) values (?, 'features', ?)", (t, srs))
            con.execute("insert into gpkg_geometry_columns values (?, ?, 'MULTIPOLYGON', ?, 0, 0)", (t, geom, srs))
            for category, unit, rings in feats:
                if rings and srs == SRS:
                    rings = [[(x + ORIGIN[0], y + ORIGIN[1]) for x, y in r] for r in rings]
                con.execute(f'insert into "{t}" ({geom}, category, source, {unit_col}) values (?, ?, ?, ?)',
                            (polygon(*rings) if rings else None, category and category.replace("Lnight", period), src, unit))
    if kind == "agglomeration":
        t = f"{prefix}ExposureValueInAgglomeration"
        con.execute(f'create table "{t}" (fid integer primary key, agglomerationIdIdentifier text, noiseSource text, '
                    f'exposureType text, noiseLevel text, exposedPeople integer, umeCod text)')
        cols = ("agglomerationIdIdentifier", "noiseSource", "exposureType", "noiseLevel", "exposedPeople", "umeCod")
    else:
        t = f"{prefix}ExposureValue"
        unit_col = "ICAOCode" if kind == "airport" else "umeCod"
        con.execute(f'create table "{t}" (fid integer primary key, ESTATUnitCode text, roadIdIdentifier text, '
                    f'exposureType text, noiseLevel text, exposedPeople integer, {unit_col} text)')
        cols = ("ESTATUnitCode", "roadIdIdentifier", "exposureType", "noiseLevel", "exposedPeople", unit_col)
    con.execute("insert into gpkg_contents (table_name, data_type) values (?, 'attributes')", (t,))
    for r in exposure or []:
        con.execute(f'insert into "{t}" ({", ".join(cols)}) values ({", ".join("?" * len(cols))})',
                    tuple(r.get(c) for c in cols))
    if extra_tables:
        con.execute('create table "Unrelated" (fid integer primary key, x text)')
        con.execute("insert into gpkg_contents (table_name, data_type) values ('Unrelated', 'attributes')")
    con.commit()
    if wal:
        con.execute("pragma journal_mode = wal")
        con.execute("insert into gpkg_contents (table_name, data_type) values ('wal_only', 'attributes')")
        con.execute('create table "wal_only" (x)')
        con.commit()
        # Leave the -wal file behind, as a publisher's zip does: copy the files before the connection checkpoints.
        import shutil
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(path) + suffix)
            if src.exists():
                shutil.copy(src, str(path) + suffix + ".keep")
        con.close()
        for suffix in ("", "-wal", "-shm"):
            keep = Path(str(path) + suffix + ".keep")
            if keep.exists():
                keep.replace(str(path) + suffix)
        Path(str(path) + "-shm").unlink(missing_ok=True)
        return path
    con.close()
    return path


def exposure_rows(unit: str, people: dict[str, int], *, municipality: str = "50297", road: str = "RD_ES_1",
                  type_: str = "mostExposedFacade") -> list[dict]:
    """ExposureValue rows of one unit: {band: people} for Lnight bands."""
    return [{"ESTATUnitCode": municipality, "roadIdIdentifier": road, "exposureType": type_, "noiseLevel": band,
             "exposedPeople": n, "umeCod": unit, "ICAOCode": unit} for band, n in people.items()]


def agg_rows(code: str, source: str, people: dict[str, int], type_: str = "mostExposedFacade") -> list[dict]:
    return [{"agglomerationIdIdentifier": code, "noiseSource": source, "exposureType": type_, "noiseLevel": band,
             "exposedPeople": n, "umeCod": code} for band, n in people.items()]
