"""The 2023 general election by polling station (pipeline/sources/es/infoelectoral_mesas.py) and INE's census sections
(pipeline/sources/es/ine_secciones.py), DECISIONS E594: the fixed-width files summed by section, the residents
abroad left out, a station whose lists do not add up failing, and the section polygons turned into rounded
longitude and latitude."""

import unittest

from pipeline.sources.es import ine_secciones as S
from pipeline.sources.es import infoelectoral_mesas as M


def row09(prov, mun, dist, sec, mesa, census, blank, null, lists, official="S"):
    nums = [census, census, 0, 0, 0, 0, blank, null, lists, 0, 0]
    return key(prov, mun, dist, sec, mesa) + "".join(f"{n:07d}" for n in nums) + official


def key(prov, mun, dist, sec, mesa):
    """Columns 1-23: election type, year, month, round, community (always 01 here), province, municipality, district,
    section, station."""
    return "022023071" + f"01{prov}{mun}{dist}{sec}{mesa}"


def row10(prov, mun, dist, sec, mesa, cand, votes):
    return key(prov, mun, dist, sec, mesa) + f"{cand}{votes:07d}"


class MesasTest(unittest.TestCase):
    def test_the_rows_are_where_the_format_says(self):
        line = row09("04", "001", "01", "001 ", "A", 429, 1, 2, 328)
        self.assertEqual(len(line), 101)
        self.assertEqual(M.section_code(line), "0400101001")
        self.assertEqual((M.num(line, 31, 37), M.num(line, 66, 72), M.num(line, 80, 86)), (429, 1, 328))

    def test_stations_add_up_to_their_section_and_cera_is_left_out(self):
        f09 = [row09("04", "001", "01", "001 ", "A", 400, 1, 2, 300), row09("04", "001", "01", "001 ", "B", 500, 0, 1, 400),
               row09("04", "999", "09", "0000", "U", 9000, 5, 5, 800)]
        f10 = [row10("04", "001", "01", "001 ", "A", "000001", 300), row10("04", "001", "01", "001 ", "B", "000001", 250),
               row10("04", "001", "01", "001 ", "B", "000002", 150), row10("04", "001", "01", "001 ", "B", "000003", 0),
               row10("04", "999", "09", "0000", "U", "000001", 800)]
        got = M.parse(f09, f10)
        self.assertEqual(got["stations"], 2)
        self.assertEqual(got["sections"], {"0400101001": {"census": 900, "blank": 1, "null": 3,
                                                          "votes": {"000001": 550, "000002": 150}}})

    def test_a_station_whose_lists_do_not_add_up_fails(self):
        f09 = [row09("04", "001", "01", "001 ", "A", 400, 1, 2, 300)]
        with self.assertRaisesRegex(ValueError, "do not add up"):
            M.parse(f09, [row10("04", "001", "01", "001 ", "A", "000001", 299)])

    def test_votes_for_a_section_without_its_station_row_fail(self):
        with self.assertRaisesRegex(ValueError, "without its row"):
            M.parse([], [row10("04", "001", "01", "001 ", "A", "000001", 1)])

    def test_data_not_official_fails(self):
        with self.assertRaisesRegex(ValueError, "official"):
            M.parse([row09("04", "001", "01", "001 ", "A", 1, 0, 0, 0, official="N")], [])


class SectionsTest(unittest.TestCase):
    def test_a_section_s_rings_become_rounded_lonlat(self):
        ring = [(440000.0, 4474000.0), (441000.0, 4474000.0), (441000.0, 4475000.0), (440000.0, 4475000.0),
                (440000.0, 4474000.0)]
        got = S.parse([{"CUSEC": "2807901001", "CUMUN": "28079"}], [[ring]])
        (r,) = got["sections"]["2807901001"]
        self.assertEqual(len(r), 5)
        lon, lat = r[0]
        self.assertAlmostEqual(lon, -3.7067, places=3)  # Madrid
        self.assertAlmostEqual(lat, 40.415, places=2)
        self.assertEqual(lon, round(lon, S.DIGITS))

    def test_bad_codes_and_missing_shapes_fail(self):
        with self.assertRaisesRegex(ValueError, "section code"):
            S.parse([{"CUSEC": "28079010", "CUMUN": "28079"}], [[[(0, 0)] * 4]])
        with self.assertRaisesRegex(ValueError, "no shape"):
            S.parse([{"CUSEC": "2807901001", "CUMUN": "28079"}], [None])
        rows = [{"CUSEC": "2807901001", "CUMUN": "28079"}] * 2
        with self.assertRaisesRegex(ValueError, "twice"):
            S.parse(rows, [[[(440000.0, 4474000.0)] * 4]] * 2)


if __name__ == "__main__":
    unittest.main()
