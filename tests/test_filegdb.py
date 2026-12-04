"""The FileGDB reader (pipeline/core/filegdb.py, DECISIONS A385): varints, the field descriptors of the CSN's radon
table (tests/fixtures/csn_radon_head.gdbtable.bz2, made by tests/make_filegdb_fixture.py), rows and polygons built
byte by byte here, and the errors on what the reader does not support.

The encoders below write what the reader reads; make_filegdb_fixture.py uses them too."""

from __future__ import annotations

import bz2
import struct
import unittest
from pathlib import Path

from pipeline.core import filegdb as F

FIXTURES = Path(__file__).parent / "fixtures"
TABLE = FIXTURES / "csn_radon_head.gdbtable.bz2"
TABLX = FIXTURES / "csn_radon_head.gdbtablx"


def enc_varuint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def enc_varint(n: int) -> bytes:
    m = abs(n)
    first = (m & 0x3F) | (0x40 if n < 0 else 0)
    m >>= 6
    out = bytearray([first | (0x80 if m else 0)])
    while m:
        b = m & 0x7F
        m >>= 7
        out.append(b | (0x80 if m else 0))
    return bytes(out)


def polygon_blob(rings: list[list[tuple[float, float]]], x0: float, y0: float, scale: float, kind: int = 5) -> bytes:
    """A polygon blob of the rings (table coordinates), as ArcGIS writes it."""
    ints = [[(round((x - x0) * scale), round((y - y0) * scale)) for x, y in r] for r in rings]
    flat = [p for r in ints for p in r]
    xs, ys = [p[0] for p in flat], [p[1] for p in flat]
    out = enc_varuint(kind) + enc_varuint(len(flat)) + enc_varuint(len(ints))
    out += b"".join(enc_varuint(v) for v in (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
    out += b"".join(enc_varuint(len(r)) for r in ints[:-1])
    px = py = 0
    for x, y in flat:
        out += enc_varint(x - px) + enc_varint(y - py)
        px, py = x, y
    return out


def row_bytes(nulls: list[bool], values: list[bytes]) -> bytes:
    """A row: its size, the null bitmap of the nullable fields (`nulls`, spare bits set) and the encoded values."""
    bits = bytearray((len(nulls) + 7) // 8)
    for k in range(len(bits) * 8):
        if k >= len(nulls) or nulls[k]:
            bits[k // 8] |= 1 << (k % 8)
    body = bytes(bits) + b"".join(values)
    return struct.pack("<i", len(body)) + body


def table_bytes(head: bytes, rows: list[bytes | None], offset_size: int = 5) -> tuple[bytes, bytes]:
    """(.gdbtable, .gdbtablx) of `head` (the header and field section) and the rows; None is a deleted row."""
    body, offsets = bytearray(head), []
    for r in rows:
        if r is None:
            offsets.append(0)
        else:
            offsets.append(len(body))
            body += r
    body[4:8] = struct.pack("<i", sum(r is not None for r in rows))
    body[24:32] = struct.pack("<q", len(body))
    x = struct.pack("<iiii", 3, 1, len(rows), offset_size)
    x += b"".join(o.to_bytes(offset_size, "little") for o in offsets).ljust(offset_size * 1024, b"\0")
    x += struct.pack("<iiii", 0, 1, 1, 0)
    return bytes(body), x


def field_section(fields: list[bytes], version: int = 4) -> bytes:
    """A header and a field section of `fields` (each a descriptor's bytes)."""
    body = struct.pack("<iIh", version, 0, len(fields)) + b"".join(fields)
    section = struct.pack("<i", len(body)) + body
    return struct.pack("<iiiiiiqq", 3, 0, 0, 5, 0, 0, 0, 40) + section


def name_bytes(s: str) -> bytes:
    return bytes([len(s)]) + s.encode("utf-16-le")


def plain_field(name: str, kind: int, width: int, flag: int = 5) -> bytes:
    """A fixed-width field: width, flag and an empty default (a string field's default length is there only when its
    flag has bit 2, as GDAL reads it)."""
    return name_bytes(name) + b"\0" + bytes([kind, width, flag, 0])


OID = name_bytes("OBJECTID") + b"\0" + bytes([F.OBJECTID, 4, 2])


class VarintTest(unittest.TestCase):
    def test_varuint(self):
        for n in (0, 1, 127, 128, 300, 2**35 + 7):
            self.assertEqual(F.varuint(enc_varuint(n), 0), (n, len(enc_varuint(n))))
        self.assertEqual(F.varuint(bytes([0xAC, 0x02]), 0), (300, 2))

    def test_zigzag_varint(self):
        for n in (0, 1, -1, 63, -63, 64, -64, 8191, -8192, 10**9, -(10**9)):
            self.assertEqual(F.varint(enc_varint(n), 0), (n, len(enc_varint(n))))
        self.assertEqual(F.varint(bytes([0x41]), 0), (-1, 1))  # bit 6 is the sign
        self.assertEqual(F.varint(bytes([0x80, 0x01]), 0), (64, 2))

    def test_truncated(self):
        with self.assertRaises(F.FileGDBError):
            F.varuint(bytes([0x80]), 0)
        with self.assertRaises(F.FileGDBError):
            F.varint(bytes([0xC0]), 0)


class FixtureTest(unittest.TestCase):
    """The CSN table's own header and descriptors, with one deleted row and a made-up octagon on La Graciosa."""

    @classmethod
    def setUpClass(cls):
        cls.table = F.Table(bz2.decompress(TABLE.read_bytes()), TABLX.read_bytes())

    def test_descriptors(self):
        t = self.table
        self.assertEqual([(f.name, f.type, f.nullable) for f in t.fields], [
            ("OBJECTID", F.OBJECTID, False), ("Shape", F.GEOMETRY, True), ("cod_color", F.INT16, True),
            ("cat_radon", F.STRING, True), ("Shape_Length", F.FLOAT64, True), ("Shape_Area", F.FLOAT64, True)])
        self.assertTrue(t.geometry.wkt.startswith('PROJCS["ETRS_1989_UTM_Zone_30N"'))
        self.assertTrue(t.geometry.has_z and t.geometry.has_m)
        self.assertGreater(t.geometry.xy_scale, 0)

    def test_rows_skip_deleted(self):
        rows = list(self.table.rows())
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["OBJECTID"], r["cod_color"], r["cat_radon"]), (2, 1, "< 100"))
        rings = list(self.table.rings(r["Shape"]))
        self.assertEqual(len(rings), 1)
        xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
        # La Graciosa in the Canaries' inset: west of the peninsula and south of its coast (csn_radon.INSET_BOX)
        self.assertTrue(max(xs) < 140_000 and max(ys) < 4_090_000)
        self.assertAlmostEqual(r["Shape_Area"] / 1e6, 28.0, delta=3)


class BuiltTableTest(unittest.TestCase):
    """Tables written here byte by byte."""

    X0, Y0, SCALE = -1000.0, -2000.0, 10_000.0

    def geometry_field(self, flags: int = 0) -> bytes:
        wkt = 'PROJCS["X"]'.encode("utf-16-le")
        tail = bytes([0, 7]) + struct.pack("<H", len(wkt)) + wkt + bytes([flags])
        tail += struct.pack("<ddd", self.X0, self.Y0, self.SCALE) + struct.pack("<d", 0.001)
        tail += struct.pack("<dddd", 0, 0, 10, 10) + b"\0" + struct.pack("<I", 1) + struct.pack("<d", 1000)
        return name_bytes("Shape") + b"\0" + bytes([F.GEOMETRY]) + tail

    def make(self, rows, fields=None, **kw) -> F.Table:
        fields = fields or [OID, self.geometry_field(), plain_field("n", F.INT32, 4),
                            name_bytes("s") + b"\0" + bytes([F.STRING]) + struct.pack("<i", 20) + bytes([5, 0])]
        return F.Table(*table_bytes(field_section(fields), rows, **kw))

    def row(self, rings, n=7, s="abc", nulls=(False, False, False)):
        values = []
        if not nulls[0]:
            blob = polygon_blob(rings, self.X0, self.Y0, self.SCALE)
            values.append(enc_varuint(len(blob)) + blob)
        if not nulls[1]:
            values.append(struct.pack("<i", n))
        if not nulls[2]:
            values.append(enc_varuint(len(s.encode())) + s.encode())
        return row_bytes(list(nulls), values)

    def test_rows_and_polygon(self):
        square = [(0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0)]
        hole = [(2.0, 2.0), (4.0, 2.0), (4.0, 4.0), (2.0, 4.0), (2.0, 2.0)]
        t = self.make([self.row([square, hole], -5, "ñandú"), None, self.row(None, nulls=(True, False, True))])
        rows = list(t.rows())
        self.assertEqual([(r["OBJECTID"], r["n"], r["s"]) for r in rows], [(1, -5, "ñandú"), (3, 7, None)])
        self.assertIsNone(rows[1]["Shape"])
        self.assertEqual(list(t.rings(rows[0]["Shape"])), [square, hole])

    def test_offset_sizes(self):
        for size in (4, 6):
            t = self.make([self.row([[(1.0, 1.0), (1.0, 2.0), (2.0, 2.0), (1.0, 1.0)]])], offset_size=size)
            self.assertEqual([r["n"] for r in t.rows()], [7])
        with self.assertRaisesRegex(F.FileGDBError, "offset size"):
            self.make([], offset_size=3)

    def test_magic_4(self):
        head, x = table_bytes(field_section([OID]), [])
        with self.assertRaisesRegex(F.FileGDBError, "version 4"):
            F.Table(struct.pack("<i", 4) + head[4:], x)

    def test_unknown_field_type(self):
        for kind in (F.RASTER, 13):
            with self.assertRaisesRegex(F.FileGDBError, f"type {kind}"):
                self.make([], fields=[OID, plain_field("x", kind, 8)])

    def test_curves(self):
        t = self.make([])
        blob = polygon_blob([[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (0.0, 0.0)]], self.X0, self.Y0, self.SCALE,
                            kind=51 | F.CURVES)
        with self.assertRaisesRegex(F.FileGDBError, "curve"):
            list(t.rings(blob))

    def test_not_a_polygon(self):
        t = self.make([])
        with self.assertRaisesRegex(F.FileGDBError, "only polygons"):
            list(t.rings(enc_varuint(1) + enc_varint(0) + enc_varint(0)))

    def test_overrun(self):
        good = self.row([[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (0.0, 0.0)]])
        short = struct.pack("<i", 3) + good[4:]  # the row says it holds 3 bytes
        with self.assertRaisesRegex(F.FileGDBError, "runs past"):
            list(self.make([short]).rows())

    def test_sparse_offsets(self):
        head, x = table_bytes(field_section([OID]), [])
        x = x[:-16] + struct.pack("<iiii", 1, 2, 1, 1)
        with self.assertRaisesRegex(F.FileGDBError, "sparse"):
            F.Table(head, x)

    def test_find_table(self):
        catalog = table_bytes(field_section([OID, name_bytes("Name") + b"\0" + bytes([F.STRING])
                                              + struct.pack("<i", 160) + bytes([4, 0])]),
                              [row_bytes([], [enc_varuint(len(n)) + n.encode()]) for n in ("GDB_X", "capa")])
        layer = table_bytes(field_section([OID, plain_field("n", F.INT32, 4)]),
                            [row_bytes([False], [struct.pack("<i", 42)])])
        files = {"a00000001.gdbtable": catalog[0], "a00000001.gdbtablx": catalog[1],
                 "a00000002.gdbtable": layer[0], "a00000002.gdbtablx": layer[1]}
        self.assertEqual([r["n"] for r in F.find_table(files.__getitem__, "CAPA").rows()], [42])
        with self.assertRaisesRegex(F.FileGDBError, "0 tables"):
            F.find_table(files.__getitem__, "otra")


if __name__ == "__main__":
    unittest.main()
