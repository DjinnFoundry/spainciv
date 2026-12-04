"""The Roman roads of Hispania source (pipeline/sources/es/itinere_hispania.py): names, classes and certainty, the
references, lengths from the geometry and the checksum of each download (DECISIONS F287)."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import itinere_hispania as ih
from tests.test_dbf import make_dbf
from tests.test_shp import record, shapefile

FIELDS = [("Name", "C", 60, 0), ("Type", "C", 20, 0), ("Segment_s", "C", 20, 0), ("Bibliograp", "C", 60, 0),
          ("Shape_Leng", "F", 19, 11)]
# one degree of longitude at the equator is about 111.3 km on the ellipsoid
LINE = [[(0.0, 0.0), (1.0, 0.0)]]


def files(rows, shapes=None):
    shapes = shapes or [LINE] * len(rows)
    shp = shapefile(3, [record(k + 1, 3, parts) for k, parts in enumerate(shapes)])
    return io.BytesIO(shp), io.BytesIO(make_dbf(FIELDS, rows))


class ReadTest(unittest.TestCase):
    def test_names_classes_certainty_and_references(self):
        roads = ih.read_roads(*files([
            ["Caesaraugusta_Segontia", "Main Road", "Conjectured", "Magallón, 1991", 0.0],
            ["Bracara  Augusta_Asturica", "Secondary Road", "Certain", "Adapted from", 1.0],
            ["Iluro_Arunda", "Secondary Road", "Hypothetical", None, 1.0],
        ]))
        self.assertEqual([(r["name"], r["type"], r["cert"], r["bib"]) for r in roads], [
            ("Caesaraugusta – Segontia", "main", "conjectured", "Magallón, 1991"),
            ("Bracara Augusta – Asturica", "secondary", "certain", None),
            ("Iluro – Arunda", "secondary", "hypothetical", None)])

    def test_names_without_an_underscore(self):
        self.assertEqual(ih.road_name("Obila-Quijorna"), "Obila – Quijorna")
        self.assertEqual(ih.road_name("El Escorial-Río Guadarrama"), "El Escorial – Río Guadarrama")
        self.assertEqual(ih.road_name("Asturica Augusta, Ponferrada"), "Asturica Augusta – Ponferrada")
        self.assertEqual(ih.road_name("Baelo"), "Baelo")  # one place stays one
        self.assertEqual(ih.road_name("Muxía A  Boudaneira"), "Muxía A Boudaneira")  # a double space is not a separator
        self.assertEqual(ih.road_name("Lancia_"), "Lancia")
        self.assertEqual(ih.road_name("Salmantica_a_Capara"), "Salmantica – Capara")  # «a», Spanish for "to"
        self.assertEqual(ih.road_name("Vélez-Rubio_Los Mochuelos"), "Vélez-Rubio – Los Mochuelos")  # a hyphenated place

    def test_length_comes_from_the_geometry_not_shape_leng(self):
        [road] = ih.read_roads(*files([["A_B", "Main Road", "Certain", "", 0.0]]))
        self.assertAlmostEqual(road["km"], 111.3, delta=0.1)
        self.assertEqual(road["line"], [[[0.0, 0.0], [1.0, 0.0]]])

    def test_an_unknown_type_or_certainty_stops_it(self):
        with self.assertRaisesRegex(ih.ItinereError, "Type 'Via'"):
            ih.read_roads(*files([["A_B", "Via", "Certain", "", 0.0]]))
        with self.assertRaisesRegex(ih.ItinereError, "Segment_s 'Maybe'"):
            ih.read_roads(*files([["A_B", "Main Road", "Maybe", "", 0.0]]))

    def test_a_record_without_geometry_stops_it(self):
        shp = shapefile(3, [record(1, 0)])
        with self.assertRaisesRegex(ih.ItinereError, "no geometry"):
            ih.read_roads(io.BytesIO(shp), io.BytesIO(make_dbf(FIELDS, [["A_B", "Main Road", "Certain", "", 0.0]])))


class FetchTest(unittest.TestCase):
    def test_a_file_whose_md5_differs_is_forgotten_and_stops_it(self):
        src = ih.ItinereHispania()
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "Hispaniae.shp"
            bad.write_bytes(b"not the record's file")
            with mock.patch.object(ih.ItinereHispania, "download", return_value=bad) as download, \
                    mock.patch.object(ih.ItinereHispania, "discard") as discard:
                with self.assertRaisesRegex(ih.ItinereError, "Hispaniae.shp: md5"):
                    src.fetch()
            download.assert_called_once_with(ih.FILE_URL.format(name="Hispaniae.shp"), "Hispaniae.shp", force=False,
                                              expect_binary=True)
            discard.assert_called_once_with("Hispaniae.shp")

    def test_files_whose_md5_match_pass(self):
        src = ih.ItinereHispania()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f"
            path.write_bytes(b"x")
            with mock.patch.object(ih, "FILES", {"f": ih.md5_of(path)}), \
                    mock.patch.object(ih.ItinereHispania, "download", return_value=path):
                src.fetch()


if __name__ == "__main__":
    unittest.main()
