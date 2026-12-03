"""MITECO's Red General de Vías Pecuarias (pipeline/sources/es/vias_pecuarias.py) on a tiny zip written here: the
fields, the length from the geometry and not from nm_long, Castilla y León's Plata routes and the codes that stop the
process (DECISIONS F170, E462)."""

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.sources.es import vias_pecuarias as vp
from tests.test_dbf import make_dbf
from tests.test_shp import record, shapefile

C = lambda name, size=60: (name, "C", size, 0)
F = lambda name: (name, "F", 19, 11)
FIELDS = [C("id_cod_vp"), C("nb_via"), C("cd_tipo_vp"), C("cd_est_vp"), F("cd_rnvp"), F("id_cañada"), F("nm_long"),
          C("ds_obs"), C("fc_clasif"), F("NUT2"), C("NUT2_NOM"), F("NUT3"), C("NUT3_NOM"), F("PRO_INE"), C("PRO_N_INE"),
          C("Codigo_INE"), C("NOMBRE"), F("Shape_Leng")]
E, N = 440000.0, 4500000.0  # a point in UTM 30N, near Madrid


def row(code, name, kind, itinerary, province, nm_long=99999.0):
    return [code, name, kind, "2", 0, itinerary, nm_long, "", "", 41, "Castilla y León", 413, "León", province, "x",
            f"{province}001", "x", 0]


def layer(path: Path, rows: list[list], shapes: list, fields=FIELDS) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("RGVP_BDN_2024.dbf", make_dbf(fields, rows))
        z.writestr("RGVP_BDN_2024.shp", shapefile(13, [record(k + 1, 13, s, z=True) for k, s in enumerate(shapes)]))
        z.writestr("RGVP_BDN_2024.cpg", "UTF-8")


class ProcessTest(unittest.TestCase):
    def process(self, rows, shapes, fields=FIELDS):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(vp.MitecoViasPecuarias, "raw_dir", Path(tmp)), \
                mock.patch.object(vp, "read_manifest", return_value={}):
            layer(Path(tmp) / vp.ZIP_FILE, rows, shapes, fields)
            return vp.MitecoViasPecuarias().process()

    def test_length_from_the_geometry_not_nm_long(self):
        out = self.process([row("1", "CAÑADA REAL DE LA PLATA", "CA", 10, 24, nm_long=50000.0),
                            row("2", "VEREDA DEL MONTE", "VE", 0, 47, nm_long=50000.0)],
                           [[[(E, N), (E + 3000, N), (E + 3000, N + 4000)]], [[(E, N), (E, N + 1000)]]])
        a, b = out["roads"]
        self.assertEqual((a["m"], b["m"]), (7000.0, 1000.0))
        self.assertEqual(out["totals"]["km"], 8.0)
        self.assertEqual(out["totals"]["by_type"], {"CA": 7.0, "VE": 1.0})
        self.assertEqual(out["totals"]["by_community"], {"07": 8.0})
        lon, lat = a["line"][0][0]
        self.assertAlmostEqual(lon, -3.7097, places=3)  # UTM 30N, not another zone
        self.assertAlmostEqual(lat, 40.6487, places=3)

    def test_plata_routes_in_castilla_y_leon_are_itinerary_1(self):
        out = self.process([row("1", "CAÑADA REAL DE LA PLATA", "CA", 11, 24), row("2", "X", "CA", 12, 37),
                            row("3", "X", "CA", 8, 42), row("4", "X", "CO", 0, 49)],
                           [[[(E, N), (E, N + 100)]]] * 4)
        self.assertEqual([(r["itinerary"], r["sub"]) for r in out["roads"]], [(1, 11), (1, 12), (8, None), (None, None)])
        self.assertEqual(out["totals"]["by_itinerary"], {"1": 0.2, "8": 0.1})

    def test_outside_castilla_y_leon_the_code_is_the_itinerary(self):
        self.assertEqual(vp.decode(10.0, "16"), (10, None))  # Cuenca: Cañada Real de los Serranos
        self.assertEqual(vp.decode(15.0, "46"), (15, None))

    def test_codes_that_break_the_reading_stop_the_process(self):
        for code, province in ((16, "24"), (14, "24"), (10, "09"), (-1, "16"), (2.5, "16"), (None, "16")):
            with self.subTest(code=code, province=province), self.assertRaises(vp.ViasPecuariasError):
                vp.decode(code, province)

    def test_an_unknown_type_or_changed_fields_stop_the_process(self):
        with self.assertRaises(vp.ViasPecuariasError):
            self.process([row("1", "X", "ZZ", 0, 24)], [[[(E, N), (E, N + 100)]]])
        with self.assertRaises(vp.ViasPecuariasError):
            self.process([row("1", "X", "CA", 0, 24)[:-1]], [[[(E, N), (E, N + 100)]]], FIELDS[:-1])

    def test_a_record_without_a_line_is_left_out(self):
        out = self.process([row("1", "X", "CA", 0, 24), row("2", "Y", "CA", 0, 24)],
                           [[[(E, N)]], [[(E, N), (E, N + 100)]]])
        self.assertEqual([r["id"] for r in out["roads"]], ["2"])

    def test_the_tally_counts_only_the_plata_pieces_kept(self):
        rows = [row("1", "CAÑADA REAL DE LA PLATA", "CA", 10, 24), row("2", "CAÑADA REAL DE LA PLATA", "CA", 12, 37)]
        _, tally = vp.roads([{k: v for k, v in zip(vp.FIELDS, r)} for r in rows],
                            [[[(E, N)]], [[(E, N), (E, N + 100)]]])
        self.assertEqual((tally["plata_routes"], tally["no_line"]), (1, 1))

    def test_simplified_line_keeps_the_true_length(self):
        zigzag = [(E + 25 * k, N + (3 if k % 2 else 0)) for k in range(41)]  # 1 km with 3 m wiggles
        out = self.process([row("1", "X", "CO", 0, 24)], [[zigzag]])
        r = out["roads"][0]
        self.assertEqual(len(r["line"][0]), 2)  # under SIMPLIFY_M: a straight line
        self.assertAlmostEqual(r["m"], 40 * (25 ** 2 + 9) ** 0.5, places=0)


if __name__ == "__main__":
    unittest.main()
