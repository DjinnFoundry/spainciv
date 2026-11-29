"""pipeline/core/tiff.py on the GeoTIFFs of tests/fixtures/tiff (tests/make_tiff_fixture.py): BigTIFF tiles with
Zstandard and predictor 3 and their overview, classic strips uncompressed and deflate, nodata and NaN, windows across
block edges, PixelIsPoint, an overview without its own nodata, sparse strips, and the files it refuses."""

import sys
import unittest
from pathlib import Path

from pipeline.core import tiff

HERE = Path(__file__).parent
DIR = HERE / "fixtures" / "tiff"
sys.path.insert(0, str(HERE))
from make_tiff_fixture import big_value, value  # noqa: E402  (the fixture's pixel rule)


def expected(pixel, c0, r0, width, height, bad=lambda v: v != v):
    return [None if bad(v := pixel(c, r)) else v for r in range(r0, r0 + height) for c in range(c0, c0 + width)]


class TiffTest(unittest.TestCase):
    def test_levels_and_geotransform(self):
        images = tiff.levels(DIR / "big.tif")
        self.assertEqual([(i.width, i.height, i.tiled, i.compression, i.predictor) for i in images],
                         [(40, 24, True, 50000, 3), (20, 12, True, 50000, 3)])
        self.assertEqual(tiff.geotransform(images, 0), (-10.0, 45.0, 0.25, 0.25))
        self.assertEqual(tiff.geotransform(images, 1), (-10.0, 45.0, 0.5, 0.5))  # an overview spans the full extent
        strips = tiff.levels(DIR / "strips.tif")
        self.assertEqual([(i.width, i.height, i.tiled, i.block_h, i.nodata) for i in strips], [(12, 10, False, 3, -9999.0)])

    def test_a_window_across_tile_edges_reads_the_pixels_under_it(self):
        # lon -9.0..-5.0 → columns 4..19 (tiles 0 and 1), lat 44.6..42.0 → rows 1..11 (tile rows 0); then rows 14..17,
        # across the tile row edge at 16
        for box, (c0, r0, w, h) in [((-9.0, 42.0, -5.0, 44.6), (4, 1, 16, 11)),
                                    ((-3.1, 40.6, 0.0, 41.5), (27, 14, 13, 4))]:
            with self.subTest(box):
                got = tiff.read_window(DIR / "big.tif", 0, *box)
                self.assertEqual((got["lon0"], got["lat0"], got["dlon"], got["dlat"], got["width"], got["height"]),
                                 (-10 + c0 * 0.25, 45 - r0 * 0.25, 0.25, 0.25, w, h))
                self.assertEqual(got["values"], expected(big_value, c0, r0, w, h))

    def test_nan_comes_back_as_none(self):
        got = tiff.read_window(DIR / "big.tif", 0, -10.0, 39.0, 0.0, 45.0)
        self.assertEqual(sum(v is None for v in got["values"]), 6 * 4)  # columns 0, 7, …, 35 × rows 0, 7, 14, 21
        self.assertIsNone(got["values"][7 * 40 + 7])

    def test_overview_choice(self):
        got = tiff.read_window(DIR / "big.tif", 1, -10.0, 39.0, 0.0, 45.0)
        self.assertEqual((got["width"], got["height"], got["dlon"]), (20, 12, 0.5))

        def mean(c, r):
            vals = [v for v in (big_value(2 * c + i, 2 * r + j) for i in (0, 1) for j in (0, 1)) if v == v]
            return sum(vals) / len(vals)
        for (c, r), v in zip([(c, r) for r in range(12) for c in range(20)], got["values"]):
            self.assertAlmostEqual(v, mean(c, r), places=3)
        with self.assertRaisesRegex(ValueError, "no level 2"):
            tiff.read_window(DIR / "big.tif", 2, -10.0, 39.0, 0.0, 45.0)

    def test_strips_uncompressed_and_deflate_with_nodata(self):
        for name in ("strips.tif", "strips_deflate.tif"):
            with self.subTest(name):
                got = tiff.read_window(DIR / name, 0, -18.9, 26.4, -16.6, 29.4)  # columns 2..6, rows 1..7
                self.assertEqual((got["lon0"], got["lat0"], got["width"], got["height"]), (-19.0, 29.5, 5, 7))
                self.assertEqual(got["values"], expected(value, 2, 1, 5, 7, bad=lambda v: False)[:15]
                                 + [None] * 5 + expected(value, 2, 5, 5, 3, bad=lambda v: False))

    def test_pixel_is_point_moves_the_edges_half_a_pixel_out(self):
        self.assertEqual(tiff.geotransform(tiff.levels(DIR / "strips.tif"), 0), (-20.0, 30.0, 0.5, 0.5))
        self.assertEqual(tiff.geotransform(tiff.levels(DIR / "point.tif"), 0), (-20.25, 30.25, 0.5, 0.5))
        got = tiff.read_window(DIR / "point.tif", 0, -20.25, 29.0, -19.3, 30.25)  # columns 0..1, rows 0..2
        self.assertEqual((got["lon0"], got["lat0"], got["width"], got["height"]), (-20.25, 30.25, 2, 3))

    def test_an_overview_without_nodata_takes_the_full_images(self):
        images = tiff.levels(DIR / "overview_nodata.tif")
        self.assertEqual([(i.width, i.nodata) for i in images], [(12, -9999.0), (6, -9999.0)])
        got = tiff.read_window(DIR / "overview_nodata.tif", 1, -20.0, 25.0, -14.0, 30.0)
        self.assertEqual(got["values"][12:18], [None] * 6)  # row 2 of the overview is row 4 of the full image
        self.assertEqual(got["values"][:2], [0.5, 2.5])

    def test_a_sparse_strip_is_nodata(self):
        got = tiff.read_window(DIR / "sparse.tif", 0, -20.0, 25.0, -14.0, 30.0)
        full = tiff.read_window(DIR / "strips.tif", 0, -20.0, 25.0, -14.0, 30.0)
        self.assertEqual(got["values"][3 * 12:6 * 12], [None] * 36)
        self.assertEqual(got["values"][:36] + got["values"][72:], full["values"][:36] + full["values"][72:])

    def test_a_window_outside_the_raster_is_refused(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            tiff.read_window(DIR / "strips.tif", 0, 10, 10, 11, 11)

    def test_refused_files(self):
        with self.assertRaisesRegex(ValueError, "big-endian"):
            tiff.levels(DIR / "mm.tif")
        with self.assertRaisesRegex(ValueError, "compression 5"):
            tiff.levels(DIR / "lzw.tif")


if __name__ == "__main__":
    unittest.main()
