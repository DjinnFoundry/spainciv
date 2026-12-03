"""The IEET's atlas squares (pipeline/sources/es/ieet.py): which records are kept, which fail, and how a square's
corner comes from its MGRS code and is checked against the mesh."""

import datetime
import unittest

from pipeline.core.utm import lonlat_to_utm
from pipeline.sources.es import ieet as I


def rec(genus="Oryctolagus", species="cuniculus", cell="30TVK47", state=I.STATE, origin=I.ORIGIN, year=2007):
    return {"Genero": genus, "Especie": species, "CUTM10x10": cell, "EstadoCUTM": state, "OrigenCUTM": origin,
            "FechaCUTM": datetime.datetime(year, 1, 1)}


ONE_EACH = [rec(*I.SPECIES[k], cell) for k, cell in
            zip(I.SPECIES, ["30TVK47", "30TVK48", "30TVK49", "30TVK57"])]


class SpeciesTest(unittest.TestCase):
    def test_keeps_only_the_listed_species(self):
        got = I.species_cells([*ONE_EACH, rec("Lynx", "pardinus", "30SVH10"), rec(cell="30TVK37")])
        self.assertEqual(got["conejo"], ["30TVK37", "30TVK47"])
        self.assertEqual(set(got), set(I.SPECIES))

    def test_unconfirmed_other_origin_or_other_date_fails(self):
        for bad, msg in [(rec(state="Probable"), "Probable"), (rec(origin="Otros"), "Otros"), (rec(year=2011), "2011")]:
            with self.assertRaisesRegex(RuntimeError, msg):
                I.species_cells([*ONE_EACH, bad])

    def test_a_square_twice_fails(self):
        with self.assertRaisesRegex(RuntimeError, "named more than once"):
            I.species_cells([*ONE_EACH, rec()])

    def test_a_species_with_no_record_fails(self):
        with self.assertRaisesRegex(RuntimeError, "no records of Sus scrofa"):
            I.species_cells([r for r in ONE_EACH if r["Genero"] != "Sus"])


class SquareTest(unittest.TestCase):
    def test_puerta_del_sol_is_in_its_square(self):
        zone, x0, y0 = I.mgrs_corner("30TVK47")
        e, n = lonlat_to_utm(-3.7038, 40.4168, 30)
        self.assertEqual(zone, 30)
        self.assertTrue(x0 <= e < x0 + 10000 and y0 <= n < y0 + 10000, (x0, y0, e, n))

    def test_corners_of_each_zone_and_band(self):
        self.assertEqual(I.mgrs_corner("29SPB41"), [29, 640000, 4110000])  # Huelva, odd zone
        self.assertEqual(I.mgrs_corner("31TDF28"), [31, 420000, 4580000])  # Barcelona
        self.assertEqual(I.mgrs_corner("28RCS35"), [28, 330000, 3150000])  # Tenerife, band R
        with self.assertRaisesRegex(RuntimeError, "not a 10 km MGRS code"):
            I.mgrs_corner("30TVK4")
        with self.assertRaisesRegex(RuntimeError, "letters"):
            I.mgrs_corner("30TAK47")  # A is not a column of zone 30

    def test_corner_checked_against_the_mesh_centre(self):
        row = {"CUADRICULA": "29SPB41", "POS": "29S", "XCENTROIDE": 145000.0, "YCENTROIDE": 4115000.0}
        self.assertEqual(I.corner(row), [29, 640000, 4110000])  # the mesh's 500 km shift towards zone 30
        self.assertEqual(I.corner({**row, "XCENTROIDE": 645000.0}), [29, 640000, 4110000])  # and unshifted
        with self.assertRaisesRegex(RuntimeError, "not that of the square"):
            I.corner({**row, "YCENTROIDE": 4125000.0})
        with self.assertRaisesRegex(RuntimeError, "not that of the square"):
            I.corner({**row, "XCENTROIDE": 155000.0})

    def test_mesh_must_hold_every_square(self):
        mesh = [{"CUADRICULA": "30TVK47", "POS": "30T", "XCENTROIDE": 445000, "YCENTROIDE": 4475000}]
        self.assertEqual(I.mesh_corners(mesh, {"30TVK47"}), {"30TVK47": [30, 440000, 4470000]})
        with self.assertRaisesRegex(RuntimeError, "1 squares not in the mesh"):
            I.mesh_corners(mesh, {"30TVK47", "30TVK48"})


if __name__ == "__main__":
    unittest.main()
