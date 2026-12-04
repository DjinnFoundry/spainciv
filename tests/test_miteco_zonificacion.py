"""pipeline/sources/es/miteco_zonificacion.py on made-up zips of tiny classified rasters (tests/make_tiff_fixture.py
class_tif, LZW tiles in UTM metres): the class under each cell centre of a small grid, "." off the raster, the Canary
file read in zone 28, and the refusals (a class outside 0-4, a file in another CRS, technologies on different grids)."""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import utm
from pipeline.sources.es import miteco_zonificacion as Z

sys.path.insert(0, str(Path(__file__).parent))
from make_tiff_fixture import class_tif  # noqa: E402

PENINSULA = (-3.01, 40.0, -3.0, 40.01)  # 2 × 2 cells of 0.005°
CANARIAS = (-15.6, 27.9, -15.595, 27.905)  # 1 cell
BOXES = {"peninsula": PENINSULA, "canarias": CANARIAS}
SIZE = 100.0  # m, the made-up rasters' pixels


def centre(box, c, r, step=Z.STEP):
    return box[0] + (c + 0.5) * step, box[3] - (r + 0.5) * step


class Rasters:
    """Writes the made-up rasters: the peninsula one covers only the grid's west column (3 pixels wide from 150 m west
    of those cells), the class is half the pixel's row, mod 5 (or `pixel`); the Canary one is all class 3 around its cell."""

    def __init__(self, tmp: Path, pixel=None, epsg_c=32628, shift_solar=0.0):
        self.dir = tmp
        x0, y0 = utm.lonlat_to_utm(*centre(PENINSULA, 0, 0), 30)
        self.west, self.north = x0 - 150, y0 + 1000
        self.pixel = pixel or (lambda c, r: r // 2 % 5)
        xc, yc = utm.lonlat_to_utm(*centre(CANARIAS, 0, 0), 28)
        self.paths = {}
        for tech in Z.TECH:
            pb, c = tmp / f"{tech}_pb.tif", tmp / f"{tech}_c.tif"
            west = self.west + (shift_solar if tech == "solar" else 0)
            class_tif(pb, 25830, west, self.north, SIZE, 3, 40, self.pixel)
            class_tif(c, epsg_c, xc - 500, yc + 500, SIZE, 10, 10, lambda c, r: 3)
            self.paths[tech] = {"pb": pb, "c": c}

    def expected(self) -> str:
        """The peninsula window's string: the west column's classes, "." in the east one."""
        out = ""
        for r in range(2):
            x, y = utm.lonlat_to_utm(*centre(PENINSULA, 0, r), 30)
            out += str(self.pixel(int((x - self.west) // SIZE), int((self.north - y) // SIZE))) + Z.MISSING
        return out


class SampleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_the_class_under_each_cell_centre(self):
        rasters = Rasters(self.tmp)
        got = Z.read(rasters.paths, Z.STEP, BOXES)
        want = rasters.expected()
        self.assertRegex(want, r"^[0-4]\.[0-4]\.$")
        self.assertEqual(len(set(want[::2])), 2)  # the two rows fall on different pixel rows
        for tech in Z.TECH:
            pen, can = got[tech]
            self.assertEqual({k: pen[k] for k in ("name", "lon0", "lat0", "dlon", "dlat", "width", "height")},
                             {"name": "peninsula", "lon0": -3.01, "lat0": 40.01, "dlon": 0.005, "dlat": 0.005,
                              "width": 2, "height": 2})
            self.assertEqual(pen["values"], want)
            # the Canary cell, projected to zone 28 (in zone 30 it would fall far off the raster)
            self.assertEqual((can["name"], can["width"], can["height"], can["values"]), ("canarias", 1, 1, "3"))

    def test_a_class_outside_zero_to_four_is_refused(self):
        rasters = Rasters(self.tmp, pixel=lambda c, r: 7)
        with self.assertRaisesRegex(ValueError, "class 7"):
            Z.read(rasters.paths, Z.STEP, BOXES)

    def test_a_file_in_another_crs_is_refused(self):
        rasters = Rasters(self.tmp, epsg_c=25828)
        with self.assertRaisesRegex(ValueError, "EPSG 25828, not 32628"):
            Z.read(rasters.paths, Z.STEP, BOXES)

    def test_the_technologies_must_share_one_grid(self):
        rasters = Rasters(self.tmp, shift_solar=25.0)
        with self.assertRaisesRegex(ValueError, "one georeferenced grid"):
            Z.read(rasters.paths, Z.STEP, BOXES)

    def test_process_reads_the_two_zips(self):
        rasters = Rasters(self.tmp)
        raw = self.tmp / "raw"
        raw.mkdir()
        for tech, file in Z.FILES.items():
            with zipfile.ZipFile(raw / file, "w") as z:
                for part in ("pb", "c"):
                    z.write(rasters.paths[tech][part], Z.member(tech, part))
                z.writestr("leeme_valores ISA.pdf", b"%PDF")
        with mock.patch.object(Z.MitecoZonificacion, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                mock.patch.object(Z, "WINDOWS", BOXES), mock.patch.object(Z, "read_manifest", return_value={}):
            got = Z.MitecoZonificacion().process()
        self.assertEqual((got["step"], got["crs"], got["classes"], got["_files"]),
                         (0.005, {"pb": 25830, "c": 32628}, ["maxima", "muy_alta", "alta", "moderada", "baja"],
                          ["Zonificacion_EOL_clasificada_2024.zip", "Zonificacion_FTV_clasificada_2024.zip"]))
        self.assertEqual({t: [w["values"] for w in ws] for t, ws in got["tech"].items()},
                         {"eolica": [rasters.expected(), "3"], "solar": [rasters.expected(), "3"]})


if __name__ == "__main__":
    unittest.main()
