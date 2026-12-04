"""Read tables of an Esri File Geodatabase, version 10 (standard library only). DECISIONS A385.

A FileGDB is a folder of files named after each table's number: `a0000000a.gdbtable` holds the rows and
`a0000000a.gdbtablx` the offset of each row in it. The layout follows Even Rouault's reverse-engineered specification
(https://github.com/rouault/dump_gdbtable/wiki/FGDB-Spec), the one GDAL's OpenFileGDB driver implements:

* `.gdbtable`: a 40-byte header (version 3, the number of valid rows, the offset of the field section), the field
  descriptors (name, alias, type and a tail per type), then the rows: an int32 size, a null bitmap (one bit per
  nullable field, 1 = null), then each non-null field's value. OBJECTID is not stored; it is the row's slot + 1.
* `.gdbtablx`: version 3, the number of 1024-slot blocks, the number of slots, the bytes per offset (4 to 6), then one
  offset per slot (0 = deleted row) and a trailer whose bitmap marks the blocks a sparse table leaves out.
* Polygon blobs: varuints for the geometry type, the number of points and of parts, the bounding box and the points of
  each part but the last; then each point as two zigzag varints, deltas from the previous point, with
  x = x origin + value / xy scale. Z and M values follow the points and are not read.

Only what the map's sources need, and nothing it cannot read correctly: field types 0-8 and 10-12, polygons (types 5,
15, 19, 25 and the general polygon 51 without curves), dense `.gdbtablx` files. Anything else raises FileGDBError:
the ArcGIS Pro 64-bit tables (version 4), a raster or later field type, curves, an offset size outside 4-6, a sparse
offset table, a value or blob that runs past its row.

The bytes come from the caller (a zip member read in memory, or a file): `Table(gdbtable, gdbtablx)`, or
`find_table(read, name)` with `read(basename) -> bytes`, which looks the table up in the catalog `a00000001`.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Callable, Iterator

CATALOG = "a00000001"
VERSION = 3  # FileGDB 10.x tables; 4 is the ArcGIS Pro 64-bit format
INT16, INT32, FLOAT32, FLOAT64, STRING, DATETIME, OBJECTID, GEOMETRY, BINARY, RASTER, UUID, GLOBALID, XML = range(13)
POLYGONS = {5, 15, 19, 25, 51}  # shape types of polygons: 2D, ZM, Z, M and the general polygon
CURVES = 0x20000000  # flag of a general geometry type with curves (arcs, Béziers)
GEOMETRY_FLAGS = 0xFF000000  # the general type's flags (Z, M, curves, ids) above its low byte


class FileGDBError(ValueError):
    """A FileGDB this reader does not support or that is broken."""


def varuint(b: bytes, i: int) -> tuple[int, int]:
    """(value, next index) of an unsigned varint: 7 bits a byte, least significant first, high bit = more follow."""
    value = shift = 0
    while True:
        if i >= len(b):
            raise FileGDBError("a varint runs past the end of its data")
        c = b[i]
        i += 1
        value |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return value, i


def varint(b: bytes, i: int) -> tuple[int, int]:
    """(value, next index) of a signed varint: the first byte's bit 6 is the sign and its low 6 bits the lowest bits of
    the magnitude; then 7 bits a byte as in varuint."""
    if i >= len(b):
        raise FileGDBError("a varint runs past the end of its data")
    c = b[i]
    i += 1
    negative = c & 0x40
    value, shift = c & 0x3F, 6
    while c & 0x80:
        if i >= len(b):
            raise FileGDBError("a varint runs past the end of its data")
        c = b[i]
        i += 1
        value |= (c & 0x7F) << shift
        shift += 7
    return (-value if negative else value), i


@dataclass(frozen=True)
class Field:
    name: str
    type: int
    nullable: bool


@dataclass(frozen=True)
class GeometryInfo:
    wkt: str
    x_origin: float
    y_origin: float
    xy_scale: float
    has_z: bool
    has_m: bool


def _utf16(b: bytes, i: int) -> tuple[str, int]:
    """(text, next index) of a ubyte count of UTF-16 characters and the characters."""
    n = b[i]
    i += 1
    return b[i:i + 2 * n].decode("utf-16-le"), i + 2 * n


def _geometry_tail(b: bytes, i: int) -> tuple[GeometryInfo, bool, int]:
    i += 1  # role
    nullable = bool(b[i] & 1)
    i += 1
    length = struct.unpack_from("<H", b, i)[0]
    i += 2
    wkt = b[i:i + length].decode("utf-16-le")
    i += length
    flags = b[i]
    i += 1
    has_m, has_z = bool(flags & 2), bool(flags & 4)
    x0, y0, scale = struct.unpack_from("<ddd", b, i)
    i += 24 + 16 * has_m + 16 * has_z + 8 + 8 * has_m + 8 * has_z + 32  # origins, tolerances, envelope
    # The Z and M extents the spec lists after the envelope are not always written, whatever the flags say: like
    # GDAL, skip doubles until the 0 byte and the count (1 to 3) of the spatial index's grid sizes.
    for _ in range(5):
        if b[i] == 0 and 1 <= struct.unpack_from("<I", b, i + 1)[0] <= 3:
            break
        i += 8
    else:
        raise FileGDBError("geometry field: no grid sizes after the envelope")
    grids = struct.unpack_from("<I", b, i + 1)[0]
    return GeometryInfo(wkt, x0, y0, scale, has_z, has_m), nullable, i + 5 + 8 * grids


def _fields(b: bytes, at: int) -> tuple[list[Field], GeometryInfo | None, int]:
    """(fields, the geometry field's parameters, end of the section) of the field section at `at`."""
    size, version, _flags, count = struct.unpack_from("<iiIh", b, at)
    if version not in (3, 4):
        raise FileGDBError(f"field section version {version}, 3 or 4 expected")
    i, end = at + 14, at + 4 + size
    fields, geometry = [], None
    for _ in range(count):
        name, i = _utf16(b, i)
        _alias, i = _utf16(b, i)
        kind = b[i]
        i += 1
        if kind == STRING:
            i += 4
            nullable = bool(b[i] & 1)
            flag = b[i]
            i += 1
            if flag & 4:
                n, i = varuint(b, i)
                i += n
        elif kind == OBJECTID:
            i += 2
            nullable = False
        elif kind == GEOMETRY:
            geometry, nullable, i = _geometry_tail(b, i)
        elif kind in (BINARY, UUID, GLOBALID, XML):
            i += 1
            nullable = bool(b[i] & 1)
            i += 1
        elif kind in (INT16, INT32, FLOAT32, FLOAT64, DATETIME):
            i += 1  # width
            nullable = bool(b[i] & 1)
            flag = b[i]
            i += 1
            n = b[i]
            i += 1
            if flag & 4:
                i += n
        else:
            raise FileGDBError(f"field {name!r}: unsupported field type {kind}")
        fields.append(Field(name, kind, nullable))
    if i > end:
        raise FileGDBError(f"the field descriptors run {i - end} bytes past their section")
    return fields, geometry, end


FIXED = {INT16: "<h", INT32: "<i", FLOAT32: "<f", FLOAT64: "<d", DATETIME: "<d"}


class Table:
    """One table: `fields`, `geometry` (None without a geometry field), `rows()`; polygon blobs read by `rings()`."""

    def __init__(self, gdbtable: bytes, gdbtablx: bytes):
        if len(gdbtable) < 40 or len(gdbtablx) < 16:
            raise FileGDBError("a table or offset file shorter than its header")
        version, self.valid_rows = struct.unpack_from("<ii", gdbtable, 0)
        if version != VERSION:
            raise FileGDBError(f"table version {version}: only FileGDB 10 tables (version {VERSION}) are supported")
        at = struct.unpack_from("<q", gdbtable, 32)[0]
        self.fields, self.geometry, self.data_start = _fields(gdbtable, at)
        xversion, blocks, self.slots, self.offset_size = struct.unpack_from("<iiii", gdbtablx, 0)
        if xversion != VERSION:
            raise FileGDBError(f"offset file version {xversion}, {VERSION} expected")
        if not 4 <= self.offset_size <= 6:
            raise FileGDBError(f"offset size {self.offset_size}, 4 to 6 expected")
        trailer = 16 + self.offset_size * 1024 * blocks
        if blocks and struct.unpack_from("<i", gdbtablx, trailer)[0]:
            raise FileGDBError("a sparse offset table (a bitmap of blocks) is not supported")
        self.b, self.x = gdbtable, gdbtablx

    def offsets(self) -> Iterator[tuple[int, int]]:
        """(OBJECTID, offset in .gdbtable) of each row that is not deleted."""
        n = self.offset_size
        for slot in range(self.slots):
            off = int.from_bytes(self.x[16 + slot * n:16 + (slot + 1) * n], "little")
            if off:
                yield slot + 1, off

    def rows(self) -> Iterator[dict]:
        """Each row as {field name: value}: numbers, str, bytes (binary, GUID and geometry blobs) or None."""
        b, nullable = self.b, sum(f.nullable for f in self.fields)
        for oid, off in self.offsets():
            if off + 4 > len(b):
                raise FileGDBError(f"row {oid}: offset {off} past the end of the table")
            size = struct.unpack_from("<i", b, off)[0]
            if size < 0:  # a freed row the offset file still points at
                continue
            i, end = off + 4, off + 4 + size
            if end > len(b):
                raise FileGDBError(f"row {oid}: {size} bytes run past the end of the table")
            bits = b[i:i + (nullable + 7) // 8]
            i += len(bits)
            row, k = {}, 0
            for f in self.fields:
                if f.nullable:
                    null = bits[k // 8] >> (k % 8) & 1
                    k += 1
                    if null:
                        row[f.name] = None
                        continue
                if f.type == OBJECTID:
                    row[f.name] = oid
                    continue
                if f.type in FIXED:
                    row[f.name] = struct.unpack_from(FIXED[f.type], b, i)[0]
                    i += struct.calcsize(FIXED[f.type])
                elif f.type in (UUID, GLOBALID):
                    row[f.name] = b[i:i + 16]
                    i += 16
                else:  # string, XML, binary, geometry: a varuint length and the bytes
                    n, i = varuint(b, i)
                    raw = b[i:i + n]
                    i += n
                    row[f.name] = raw.decode("utf-8") if f.type in (STRING, XML) else raw
                if i > end:
                    raise FileGDBError(f"row {oid}: field {f.name!r} runs past the row")
            yield row

    def rings(self, blob: bytes) -> Iterator[list[tuple[float, float]]]:
        """The parts of a polygon blob as rings of (x, y) in the table's coordinates, one at a time."""
        if self.geometry is None:
            raise FileGDBError("the table has no geometry field")
        g = self.geometry
        kind, i = varuint(blob, 0)
        if kind & CURVES:
            raise FileGDBError("curved geometries are not supported")
        if kind & ~GEOMETRY_FLAGS not in POLYGONS:
            raise FileGDBError(f"geometry type {kind}: only polygons are supported")
        points, i = varuint(blob, i)
        parts, i = varuint(blob, i)
        for _ in range(4):  # bounding box
            _, i = varuint(blob, i)
        counts = []
        for _ in range(parts - 1):
            n, i = varuint(blob, i)
            counts.append(n)
        counts.append(points - sum(counts))
        if counts[-1] < 0:
            raise FileGDBError(f"part sizes {counts[:-1]} add up to more than the {points} points")
        x = y = 0
        for n in counts:
            ring = []
            for _ in range(n):
                dx, i = varint(blob, i)
                dy, i = varint(blob, i)
                x += dx
                y += dy
                ring.append((x / g.xy_scale + g.x_origin, y / g.xy_scale + g.y_origin))
            if i > len(blob):
                raise FileGDBError("a polygon blob runs past its end")
            yield ring


def find_table(read: Callable[[str], bytes], name: str) -> Table:
    """The table called `name` (case-insensitive), looked up in the catalog; `read(basename)` returns a member's
    bytes ("a00000001.gdbtable")."""
    catalog = Table(read(f"{CATALOG}.gdbtable"), read(f"{CATALOG}.gdbtablx"))
    oid_field = next(f.name for f in catalog.fields if f.type == OBJECTID)
    found = [r[oid_field] for r in catalog.rows() if (r.get("Name") or "").lower() == name.lower()]
    if len(found) != 1:
        raise FileGDBError(f"{len(found)} tables named {name!r} in the catalog")
    stem = f"a{found[0]:08x}"
    return Table(read(f"{stem}.gdbtable"), read(f"{stem}.gdbtablx"))
