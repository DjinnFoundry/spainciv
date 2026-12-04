"""The CSN's radon potential map (pipeline/sources/es/csn_radon.py, DECISIONS F295, E696): the classes, the Canaries'
inset and its shift, and the interim, on the CSN table's own header (tests/fixtures/csn_radon_head.gdbtable.bz2) with
rows written by test_filegdb's encoders."""

from __future__ import annotations

import bz2
import io
import math
import struct
import unittest
import zipfile

from pipeline.core.filegdb import Table
from pipeline.core.geo import ring_area
from pipeline.core.utm import lonlat_to_utm
from pipeline.sources.es import csn_radon as C
from test_filegdb import TABLE, TABLX, enc_varuint, polygon_blob, row_bytes, table_bytes

# El Hierro's westernmost point in the CSN's inset (table coordinates, read from the file) and in SIANE's outline of
# province 38 (data/interim/es/siane.json), measured once.
HIERRO_INSET = (-336_397.4508, 3_892_686.4233)
HIERRO_SIANE = (-18.16066, 27.71857)


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    kx = 111.32 * math.cos(math.radians(a[1]))
    return math.hypot((a[0] - b[0]) * kx, (a[1] - b[1]) * 110.57)


def square(x: float, y: float, side: float = 2000.0) -> list[tuple[float, float]]:
    """A clockwise square (an outer ring, as ArcGIS writes them) in UTM metres."""
    return [(x, y), (x, y + side), (x + side, y + side), (x + side, y), (x, y)]


class ClassTest(unittest.TestCase):
    def test_class_of(self):
        self.assertEqual([C.class_of(label, code) for label, code, _, _ in C.CATEGORIES], [0, 1, 2, 3, 4])

    def test_unknown_label_or_colour(self):
        with self.assertRaisesRegex(ValueError, "unknown cat_radon"):
            C.class_of("401 - 500", 5)
        with self.assertRaisesRegex(ValueError, "cod_color 3"):
            C.class_of("> 400", 3)


class InsetTest(unittest.TestCase):
    def test_box(self):
        self.assertTrue(C.in_inset(square(-300_000, 3_900_000)))
        self.assertFalse(C.in_inset(square(400_000, 4_400_000)))
        # Ceuta (x ≈ 290 km) and Ayamonte (y ≈ 4,120 km) lie outside the box
        self.assertFalse(C.in_inset(square(290_000, 3_970_000)))
        self.assertFalse(C.in_inset(square(100_000, 4_120_000)))

    def test_straddling_ring_fails(self):
        with self.assertRaisesRegex(ValueError, "inside the Canaries' inset box and the rest out"):
            C.in_inset(square(139_000, 3_900_000))

    def test_el_hierro_lands_on_its_coast(self):
        (lon, lat), = C.unproject([HIERRO_INSET], True)
        self.assertLess(km((lon, lat), HIERRO_SIANE), 1.0)

    def test_shift_is_utm28_plus_inset(self):
        e, n = lonlat_to_utm(-15.43, 28.10, 28)  # Las Palmas de Gran Canaria
        dx, dy = C.INSET_SHIFT
        (lon, lat), = C.unproject([(e + dx, n + dy)], True)
        self.assertAlmostEqual(lon, -15.43, places=6)
        self.assertAlmostEqual(lat, 28.10, places=6)

    def test_ceuta_is_not_moved(self):
        e, n = lonlat_to_utm(-5.31, 35.89, 30)
        self.assertFalse(C.in_inset(square(e, n, 100)))
        (lon, lat), = C.unproject([(e, n)], False)
        self.assertLess(km((lon, lat), (-5.31, 35.89)), 0.001)

    def test_wrong_landing_fails(self):
        with self.assertRaisesRegex(ValueError, "does not land on the Canary"):
            C.unproject(square(-300_000, 3_500_000), True)  # an inset ring that lands south of the islands
        e, n = lonlat_to_utm(-15.6, 28.0, 30)  # a point on Gran Canaria written in UTM 30, outside the inset
        with self.assertRaisesRegex(ValueError, "lands on the Canary"):
            C.unproject([(e, n)], False)


class InterimTest(unittest.TestCase):
    """parse() on the CSN's header with one row per class: the fixture's octagon on La Graciosa for «< 100», squares on the
    peninsula for the rest."""

    @classmethod
    def setUpClass(cls):
        fixture = Table(bz2.decompress(TABLE.read_bytes()), TABLX.read_bytes())
        cls.fixture = fixture
        cls.head = fixture.b[:fixture.data_start]
        cls.graciosa = next(fixture.rings(next(fixture.rows())["Shape"]))

    def table(self, rows: list[tuple[str, int, list, float | None]]) -> Table:
        g = self.fixture.geometry
        out = []
        for label, code, rings, area in rows:
            blob = polygon_blob(rings, g.x_origin, g.y_origin, g.xy_scale)
            if area is None:
                area = abs(sum(ring_area(r) for r in rings))
            out.append(row_bytes([False] * 5, [enc_varuint(len(blob)) + blob, struct.pack("<h", code),
                                               enc_varuint(len(label.encode())) + label.encode(),
                                               struct.pack("<dd", 1.0, area)]))
        return Table(*table_bytes(self.head, out))

    def rows(self):
        return [("< 100", 1, [self.graciosa], None)] + [
            (label, code, [square(400_000 + 10_000 * k, 4_400_000)], None)
            for k, (label, code, _, _) in enumerate(C.CATEGORIES[1:], 1)]

    def test_interim_shape(self):
        doc = C.parse(self.table(self.rows()))
        self.assertEqual(set(doc), {"vintage", "citation", "classes", "rings", "area_km2", "inset", "points"})
        self.assertEqual(doc["citation"], "Mapa del Potencial de Radón de España CSN, 2017")
        self.assertEqual([c["label"] for c in doc["classes"]],
                         ["< 100", "101 - 200", "201 - 300", "301 - 400", "> 400"])
        self.assertEqual((doc["classes"][0]["to"], doc["classes"][4]["from"]), (100, 400))
        self.assertEqual([len(r) for r in doc["rings"]], [1, 1, 1, 1, 1])
        self.assertAlmostEqual(doc["area_km2"][1], 4.0)
        lons = [p[0] for p in doc["rings"][0][0]]
        lats = [p[1] for p in doc["rings"][0][0]]
        self.assertTrue(-13.6 < min(lons) and max(lons) < -13.4 and 29.18 < min(lats) and max(lats) < 29.3)
        self.assertEqual(doc["inset"], {"shift": list(C.INSET_SHIFT), "box": list(C.INSET_BOX)})
        self.assertGreaterEqual(doc["points"]["read"], doc["points"]["kept"])

    def test_area_mismatch_fails(self):
        rows = self.rows()
        rows[2] = (*rows[2][:3], 4.1e6)  # 2.5 % more than its ring
        with self.assertRaisesRegex(ValueError, "Shape_Area says"):
            C.parse(self.table(rows))

    def test_missing_class_fails(self):
        with self.assertRaisesRegex(ValueError, "no rows of the classes"):
            C.parse(self.table(self.rows()[:4]))

    def test_zip_members_by_basename(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Unidades_potencial_radón.gdb\\a0000000a.gdbtable", b"abc")
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
            read = C.member_reader(z)
            self.assertEqual(read("a0000000a.gdbtable"), b"abc")
            with self.assertRaisesRegex(ValueError, "no member"):
                read("a00000001.gdbtable")


if __name__ == "__main__":
    unittest.main()
