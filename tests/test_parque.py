"""parque.json (pipeline/build/spain_parque.py): the classes counted under each hex's lattice points on a made-up
window, the points outside a municipality left out, Spain's shares, the document's shape, and check() on a made-up web
folder."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_parque as P
from pipeline.core import lang
from pipeline.countries import using

# One 2 × 2 window of 0.5°: classes 0 and 1 on the north row, nothing and 4 on the south one.
WINDOWS = [{"name": "peninsula", "lon0": 0.0, "lat0": 1.0, "dlon": 0.5, "dlat": 0.5, "width": 2, "height": 2,
            "values": "01.4"}]
POINTS = {
    7: [(0.1, 0.9, 3), (0.6, 0.9, 0), (0.1, 0.4, 2), (0.6, 0.4, 5), (0.7, 0.3, 5),
        (0.6, 0.4, -1),  # the sea or Gibraltar: no municipality
        (5.0, 5.0, 1)],  # outside the window
    9: [(0.1, 0.4, 4)],  # only where the file has no value
}


class CountsTest(unittest.TestCase):
    def test_classes_per_hex(self):
        self.assertEqual(P.counts(POINTS, WINDOWS), {7: [1, 1, 0, 0, 2]})

    def test_spains_shares_from_all_the_points(self):
        self.assertEqual(P.shares({1: [1, 1, 0, 0, 2], 2: [2, 0, 0, 0, 0]}), [50.0, 16.7, 0.0, 0.0, 33.3])
        self.assertEqual(P.shares({}), [0.0] * 5)

    def test_the_document(self):
        # land hexes 1, 2 and 3 (0 is sea), a row each (A467); 2 has no point: zeros
        doc = P.document({"eolica": {3: [1, 0, 0, 0, 1], 1: [0, 2, 0, 0, 0]}, "solar": {1: [0, 0, 0, 0, 2], 3: [2, 0, 0, 0, 0]}},
                         [-1, 0, 0, 0])
        base = lang.split(doc, ("es", "en"))[0]
        self.assertEqual((base["version"], base["step_km"], base["sources"][0]), (1, 0.5, "miteco_zonificacion_renovables"))
        self.assertNotIn("cells", base)
        self.assertEqual(base["counts"], {"eolica": [0, 2, 0, 0, 0] + [0] * 5 + [1, 0, 0, 0, 1],
                                          "solar": [0, 0, 0, 0, 2] + [0] * 5 + [2, 0, 0, 0, 0]})
        self.assertEqual(base["spain"], {"eolica": [25.0, 50.0, 0.0, 0.0, 25.0], "solar": [50.0, 0.0, 0.0, 0.0, 50.0]})
        self.assertEqual([(c["id"], c["name"]) for c in base["classes"]],
                         [("maxima", "Máxima (no recomendado)"), ("muy_alta", "Muy alta"), ("alta", "Alta"),
                          ("moderada", "Moderada"), ("baja", "Baja")])
        self.assertTrue(all(c["color"].startswith("#") for c in base["classes"]))


class CheckTest(unittest.TestCase):
    # cells 0 and 5 are sea; 1-3 in Madrid (28), 4 in Las Palmas (35)
    OWNER = [-1, 0, 0, 0, 1, -1]
    STATES = [{"fips": "28"}, {"fips": "35"}]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "world.json").write_text(json.dumps({"country": {"id": "es"}, "owner": self.OWNER,
                                                         "states": self.STATES}))
        manifest = mock.patch("pipeline.core.fetch.read_manifest", return_value={})
        manifest.start()
        self.addCleanup(manifest.stop)

    def write(self, per_cell: dict, **change) -> None:
        doc = lang.split(P.document({"eolica": per_cell, "solar": per_cell}, self.OWNER), ("es", "en"))[0] | change
        (self.dir / P.FILE).write_text(json.dumps(doc))

    def level(self, needle: str = "") -> list[str]:
        with using("es"):
            got = P.check(self.dir)
        self.assertTrue(all(needle in m for lv, m in got if lv == "FAIL"), got)
        return [lv for lv, _ in got]

    GOOD = {c: [3, 1, 0, 0, 2] for c in (1, 2, 3, 4)}

    def test_a_good_file_passes(self):
        self.write(self.GOOD)
        self.assertEqual(self.level(), ["PASS"])

    def test_a_missing_file_is_a_note_in_spain_and_nothing_elsewhere(self):
        self.assertEqual(self.level(), ["NOTE"])
        (self.dir / "world.json").write_text(json.dumps({"country": {"id": "us"}, "owner": [], "states": []}))
        self.assertEqual(self.level(), [])

    def test_counts_not_five_per_cell(self):
        self.write(self.GOOD, counts={"eolica": [1] * 19, "solar": [1] * 20})
        self.assertEqual(self.level("eolica: not 5 counts per land hex"), ["FAIL"])

    def test_a_negative_count(self):
        self.write({**self.GOOD, 2: [3, -1, 0, 0, 2]})
        self.assertEqual(self.level("not a whole number ≥ 0"), ["FAIL"])

    def test_a_canary_hex_without_data(self):
        self.write({c: v for c, v in self.GOOD.items() if c != 4})
        self.assertEqual(self.level("Canary Islands, Ceuta or Melilla without data: [4]"), ["FAIL"])

    def test_too_many_hexes_without_data(self):
        self.write({c: v for c, v in self.GOOD.items() if c != 2})  # 1 of 4 is over 0.5 %
        self.assertEqual(self.level("1 of 4 land hexes without data"), ["FAIL"])

    def test_points_off_the_land_fail_the_build(self):
        with self.assertRaisesRegex(ValueError, "not land"):
            self.write({**self.GOOD, 5: [1, 0, 0, 0, 0]})

    def test_points_in_one_technology_only(self):
        doc = lang.split(P.document({"eolica": self.GOOD, "solar": {c: v for c, v in self.GOOD.items() if c != 3}},
                                    self.OWNER), ("es", "en"))[0]
        (self.dir / P.FILE).write_text(json.dumps(doc))
        self.assertEqual(self.level("points in one technology and not the other"), ["FAIL"])

    def test_a_zip_that_is_not_the_pinned_one(self):
        self.write(self.GOOD)
        manifest = {P.FILES["solar"]: {"sha256": "0" * 64}, P.FILES["eolica"]: {"sha256": P.SHA256["eolica"]}}
        with mock.patch("pipeline.core.fetch.read_manifest", return_value=manifest):
            with using("es"):
                got = P.check(self.dir)
        self.assertEqual([lv for lv, _ in got], ["PASS", "NOTE"])
        self.assertIn("Zonificacion_FTV_clasificada_2024.zip has sha256 000000000000…", got[1][1])


class FrontierTest(unittest.TestCase):
    """The frontier size check() prints, by model.js's rule on the figures as the browser rounds them."""

    def test_rounding_as_javascript(self):
        self.assertEqual([P.js_round(x) for x in (0.5, 1.5, 2.5, -0.5, 49.49)], [1, 2, 3, 0, 49])
        # 7.45 is 7.4500000000000002 in binary, as model.js's test says; 1832.5 rounds up, not to even
        self.assertEqual([P.js_fixed(7.45, 1), P.js_fixed(7.449, 1), P.js_fixed(1832.5, 0)], [7.5, 7.4, 1833.0])

    def test_the_frontier_with_ties(self):
        # model.js's case: (8, 40) beats (8, 50) and (7, 40); (9, 60) twice; (6, 10) twice; (5, 10) has less wind
        players = [(7, 50), (7, 50), (8, 50), (7, 40), (6, 10), (9, 60), (9, 60), (6, 10), (5, 10), (8, 40)]
        self.assertEqual((P.frontier(players), P.frontier([])), (5, 0))

    def test_check_prints_the_frontier(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "lenses").mkdir()
            (d / "world.json").write_text(json.dumps({"owner": [0, 0, 0]}))  # three land hexes, a row each (A467)
            (d / P.FILE).write_text(json.dumps({"counts": {
                "eolica": [1, 0, 0, 0, 1, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0], "solar": [0, 0, 0, 0, 1] * 3}}))
            (d / "lenses" / "wind_speed.json").write_text(json.dumps({"values": [7.04, 6.96, 8.0]}))
            (d / "lenses" / "solar_ghi.json").write_text(json.dumps({"values": [1800.2, None, 1700]}))
            # wind 7.0/50 %, 7.0/0 %, 8.0/100 %: the last two; sun 1800/0 % beats 1700/0 %, the middle has no sun
            self.assertEqual(P.frontier_sizes(d), {"eolica": 2, "solar": 1})
            (d / "lenses" / "solar_ghi.json").unlink()
            self.assertIsNone(P.frontier_sizes(d))


if __name__ == "__main__":
    unittest.main()
