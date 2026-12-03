"""Read the polylines or polygons of an ESRI shapefile (.shp) with the standard library.

`polylines` and `polygons` stream the records of an open binary file one at a time, so a layer can be read straight
from a zip member, in the order of its .dbf table (core/dbf.records): zip the two to pair each shape with its row. A
record is the list of its parts, each a list of (x, y) in the layer's coordinates: a polyline's lines, a polygon's
rings (outer rings clockwise, holes counter-clockwise, as the format draws them). Z and M values (shape types 13, 15,
23 and 25) are skipped. A null shape (type 0) comes back as None, which keeps the pairing with the table. Each reader
refuses a file of another shape type (points, multipatches, or lines where polygons are expected and the other way
round). DECISIONS A135.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from typing import BinaryIO

FILE_CODE = 9994
NULL = 0
POLYLINES = {3, 13, 23}  # PolyLine, PolyLineZ, PolyLineM
POLYGONS = {5, 15, 25}  # Polygon, PolygonZ, PolygonM

Parts = list[list[tuple[float, float]]]


def _read(fileobj: BinaryIO, n: int, what: str) -> bytes:
    b = fileobj.read(n)
    if len(b) < n:
        raise ValueError(f"shapefile ends early: {what} of {len(b)} bytes, {n} expected")
    return b


def _records(fileobj: BinaryIO, kinds: set[int], what: str) -> Iterator[Parts | None]:
    """The records of a shapefile whose shape type is one of `kinds` (`what` names them in errors): the parts of each
    record, or None for a null shape. Polylines and polygons share the record layout: box, part count, point count,
    part starts, points."""
    head = _read(fileobj, 100, "header")
    code, = struct.unpack(">i", head[:4])
    if code != FILE_CODE:
        raise ValueError(f"not a shapefile: file code {code}, {FILE_CODE} expected")
    kind, = struct.unpack("<i", head[32:36])
    if kind not in kinds:
        raise ValueError(f"shapefile of shape type {kind}; this reader reads {what} ({sorted(kinds)})")
    while True:
        rh = fileobj.read(8)
        if not rh:
            return
        if len(rh) < 8:
            raise ValueError("shapefile ends early inside a record header")
        _, words = struct.unpack(">2i", rh)
        content = _read(fileobj, 2 * words, "a record")
        t, = struct.unpack("<i", content[:4])
        if t == NULL:
            yield None
            continue
        if t not in kinds:
            raise ValueError(f"record of shape type {t} in a shapefile of {what}")
        n_parts, n_points = struct.unpack("<2i", content[36:44])
        starts = list(struct.unpack(f"<{n_parts}i", content[44:44 + 4 * n_parts]))
        at = 44 + 4 * n_parts
        if len(content) < at + 16 * n_points:
            raise ValueError("record shorter than its points")
        xy = struct.unpack(f"<{2 * n_points}d", content[at:at + 16 * n_points])
        pts = list(zip(xy[0::2], xy[1::2]))
        yield [pts[a:b] for a, b in zip(starts, starts[1:] + [n_points])]


def polylines(fileobj: BinaryIO) -> Iterator[Parts | None]:
    """The records of a polyline shapefile: [[(x, y), …] per part], or None for a null shape."""
    return _records(fileobj, POLYLINES, "polylines")


def polygons(fileobj: BinaryIO) -> Iterator[Parts | None]:
    """The records of a polygon shapefile: [[(x, y), …] per ring], or None for a null shape."""
    return _records(fileobj, POLYGONS, "polygons")
