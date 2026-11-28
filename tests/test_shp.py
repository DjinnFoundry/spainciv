"""The shapefile polyline reader (pipeline/core/shp.py) on a file built with struct, read from a zip member."""

import io
import struct
import unittest
import zipfile

from pipeline.core import shp


def record(num: int, shape_type: int, parts: list[list[tuple[float, float]]] | None = None, z: bool = False) -> bytes:
    """One record: the 8-byte big-endian header and the little-endian content (Z and M ranges and arrays appended
    for types 13 and 23, which the reader must skip)."""
    if shape_type == 0:
        content = struct.pack("<i", 0)
    else:
        pts = [p for part in parts for p in part]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        starts, k = [], 0
        for part in parts:
            starts.append(k)
            k += len(part)
        content = struct.pack("<i4d2i", shape_type, min(xs), min(ys), max(xs), max(ys), len(parts), len(pts))
        content += struct.pack(f"<{len(parts)}i", *starts)
        content += b"".join(struct.pack("<2d", *p) for p in pts)
        if z:
            content += struct.pack("<2d", 0, 9) + struct.pack(f"<{len(pts)}d", *range(len(pts)))  # Z
        if shape_type in (13, 23):
            content += struct.pack("<2d", 0, 0) + struct.pack(f"<{len(pts)}d", *([0.0] * len(pts)))  # M
    return struct.pack(">2i", num, len(content) // 2) + content


def shapefile(shape_type: int, records: list[bytes]) -> bytes:
    body = b"".join(records)
    head = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(body)) // 2) + struct.pack("<2i", 1000, shape_type)
    head += struct.pack("<8d", *([0.0] * 8))
    assert len(head) == 100
    return head + body


class PolylineTest(unittest.TestCase):
    def test_polyline_multipart_and_null(self):
        data = shapefile(3, [record(1, 3, [[(0, 0), (1, 1)]]), record(2, 0),
                             record(3, 3, [[(5, 5), (6, 6), (7, 7)], [(10, 10), (11, 12)]])])
        got = list(shp.polylines(io.BytesIO(data)))
        self.assertEqual(got, [[[(0.0, 0.0), (1.0, 1.0)]], None,
                               [[(5.0, 5.0), (6.0, 6.0), (7.0, 7.0)], [(10.0, 10.0), (11.0, 12.0)]]])

    def test_polyline_z_and_m_skipped_from_a_zip_member(self):
        data = shapefile(13, [record(1, 13, [[(500000.5, 4400000.25), (500100, 4400050)]], z=True),
                              record(2, 13, [[(1, 2), (3, 4)], [(5, 6), (7, 8)]], z=True)])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("dir/roads.shp", data)
        with zipfile.ZipFile(buf) as z, z.open("dir/roads.shp") as f:
            got = list(shp.polylines(f))
        self.assertEqual(got, [[[(500000.5, 4400000.25), (500100.0, 4400050.0)]],
                               [[(1.0, 2.0), (3.0, 4.0)], [(5.0, 6.0), (7.0, 8.0)]]])

    def test_polyline_m(self):
        data = shapefile(23, [record(1, 23, [[(1, 1), (2, 2)]])])
        self.assertEqual(list(shp.polylines(io.BytesIO(data))), [[[(1.0, 1.0), (2.0, 2.0)]]])

    def test_other_shape_types_are_refused(self):
        point = struct.pack(">2i", 1, 10) + struct.pack("<i2d", 1, 3.0, 4.0)
        with self.assertRaises(ValueError):
            list(shp.polylines(io.BytesIO(shapefile(1, [point]))))
        with self.assertRaises(ValueError):
            list(shp.polylines(io.BytesIO(b"\0" * 100)))  # not a shapefile: wrong file code

    def test_a_truncated_file_is_an_error(self):
        data = shapefile(3, [record(1, 3, [[(0, 0), (1, 1)]])])
        with self.assertRaises(ValueError):
            list(shp.polylines(io.BytesIO(data[:-8])))


if __name__ == "__main__":
    unittest.main()
