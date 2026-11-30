"""avisos.json (pipeline/build/spain_avisos.py): zones to hexes on a toy grid, the yearly tallies, check() on made-up
files, and Spain's real file when it is built."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.build import spain_avisos as B
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

AVISOS = ROOT / "sites/es/data/avisos.json"


def o(*days: str) -> list[int]:
    return [date.fromisoformat(d).toordinal() for d in days]


class AssignTest(unittest.TestCase):
    def test_centre_rule_snap_and_shore_hexes_of_the_coastal_twin(self):
        grid = HexGrid(1.0, 8, 4)
        owner = [0 if grid.col_row(c)[0] < 6 else -1 for c in range(grid.size)]  # columns 6, 7 are sea
        w = grid.center(3, 0)[0]
        zones = {  # A: the west half, B: the east part of the land up to the sea; B's polygon stops short of column 5
            "100001": {"name": "A", "coastal": False, "polygon": [[-1, -2], [w, -2], [w, 6], [-1, 6], [-1, -2]]},
            "100002": {"name": "B", "coastal": False, "polygon": [[w, -2], [grid.center(5, 0)[0] - 0.5, -2],
                                                                  [grid.center(5, 0)[0] - 0.5, 6], [w, 6], [w, -2]]},
            "100002C": {"name": "Costa - B", "coastal": True, "polygon": [[0, 0], [1, 0], [1, 1]]},
        }
        cells, coast, stats = B.assign(grid, owner, ["01"], zones, lambda lon, lat: (lon, lat))
        land = {c for c in range(grid.size) if owner[c] == 0}
        self.assertEqual(set(cells["100001"]) | set(cells["100002"]), land)
        self.assertFalse(set(cells["100001"]) & set(cells["100002"]))
        self.assertGreater(stats["snapped"], 0)  # column 5's centres are outside B but within SNAP_KM
        self.assertTrue(coast["100002C"])
        self.assertTrue(set(coast["100002C"]) <= set(cells["100002"]))
        self.assertTrue(all(any(owner[n] < 0 for n in grid.neighbours(c)) or len(grid.neighbours(c)) < 6
                            for c in coast["100002C"]))
        self.assertLess(len(coast["100002C"]), len(cells["100002"]))


class TallyTest(unittest.TestCase):
    def test_unions_red_partial_years_and_spain(self):
        days = {"A": {"PR": {"o": o("2024-10-29", "2024-10-30"), "r": o("2024-10-29")},
                      "TO": {"o": o("2024-10-29", "2025-01-02"), "r": []}},
                "B": {"PR": {"o": o("2024-10-29"), "r": []}},
                "AC": {"CO": {"o": o("2024-03-01"), "r": o("2024-03-01")}}}
        zones = ["A", "AC", "B"]
        painted = {g: [z != "AC" for z in zones] for g in [B.ALL] + [g for g, _, _ in B.GROUPS]}
        painted[B.COASTAL_GROUP] = [z == "AC" for z in zones]
        counts, spain, domain = B.tally(days, zones, painted, [2024, 2025], [2024], date(2024, 1, 1), date(2025, 6, 30))
        self.assertEqual(counts["todos"]["2024"], [[2, 1], [1, 1], [1, 0]])  # «todos» is the union, not 2 + 1
        self.assertEqual(counts["lluvias"]["2024"][0], [2, 1])
        self.assertEqual(counts["tormentas"]["2025"][0], [1, 0])
        self.assertEqual(spain["todos"]["2024"], [2, 1])  # the coastal zone's day is not a land day
        self.assertEqual(spain["costeros"]["2024"], [1, 1])
        self.assertEqual(domain["todos"]["o"][0], 1)
        self.assertGreater(domain["nieve"]["o"][1], domain["nieve"]["o"][0])  # never an empty domain

    def test_top_days_rank_land_zones(self):
        days = {"A": {"PR": {"o": o("2024-10-29", "2024-10-30"), "r": o("2024-10-29")}},
                "B": {"PR": {"o": o("2024-10-29"), "r": []}}, "AC": {"CO": {"o": o("2024-10-30"), "r": []}}}
        top = B.top_days(days, ["A", "AC", "B"], [True, False, True], [2024], date(2024, 1, 1), date(2024, 12, 31))
        self.assertEqual(top["2024"][0], {"date": "2024-10-29", "zones_o": 2, "zones_r": 1, "zones": [0, 2]})
        self.assertEqual(top["2024"][1]["zones"], [0])

    def test_an_unknown_phenomenon_fails(self):
        with self.assertRaisesRegex(ValueError, "XX"):
            B.phenomena({"phenomena": {"PR": "Lluvias", "XX": "Nuevo"}})


class CheckTest(unittest.TestCase):
    def doc(self, **over):
        doc = {"years": [2024, 2025], "partial": {"2025": ["2025-01-01", "2025-01-31"]},
               "zones": [{"code": "774602", "name": "Litoral norte de Valencia", "coastal": False, "cells": [1]}],
               "unplaced": [], "gaps": [{"from": "2024-02-01T00:00:00+00:00", "to": "2024-02-03T00:00:00+00:00", "hours": 48}],
               "counts": {"todos": {"2024": [[12, 1]], "2025": [[3, 0]]}, "lluvias": {"2024": [[9, 1]], "2025": [[3, 0]]}}}
        doc.update(over)
        return doc

    def check(self, doc, interim=None, key=""):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(B, "load_interim", side_effect=lambda n: interim or (_ for _ in ()).throw(FileNotFoundError(n))), \
                mock.patch.object(B, "RAW", Path(d) / "raw"), mock.patch.dict(B.os.environ, {B.SRC.KEY_ENV: key}):
            (Path(d) / B.FILE).write_text(json.dumps(doc))
            return B.check(d)

    DANA = {"days": {"774602": {"PR": {"o": o("2024-10-29"), "r": o("2024-10-29")}}}}

    def test_passes_with_notes_for_gaps(self):
        got = self.check(self.doc(), self.DANA)
        self.assertEqual([lvl for lvl, _ in got], ["NOTE", "PASS"])

    def test_failures(self):
        for over, interim in (({"counts": {"todos": {"2024": [[1, 2]], "2025": [[0, 0]]}}}, self.DANA),
                              ({"counts": {"todos": {"2024": [[12, 1]], "2025": [[32, 0]]}}}, self.DANA),
                              ({"counts": {"todos": {"2024": [[8, 1]], "2025": [[3, 0]]},
                                           "lluvias": {"2024": [[9, 1]], "2025": [[3, 0]]}}}, self.DANA),
                              ({"years": [2023, 2025]}, self.DANA),
                              ({"zones": [{"code": "774602", "name": "", "coastal": False, "cells": [1]}]}, self.DANA),
                              ({}, {"days": {"774602": {"PR": {"o": o("2024-10-29"), "r": []}}}})):
            with self.subTest(over=over):
                self.assertEqual(self.check(self.doc(**over), interim)[-1][0], "FAIL")

    def test_the_api_key_in_a_file_fails(self):
        doc = self.doc(note="secret-key-123")
        self.assertEqual(self.check(doc, self.DANA, key="secret-key-123")[-1][0], "FAIL")
        self.assertEqual(self.check(self.doc(), self.DANA, key="secret-key-123")[-1][0], "PASS")

    def test_a_map_without_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(B.check(d), [])


@unittest.skipUnless(AVISOS.exists(), "avisos.json not built")
class SpainFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(AVISOS.read_text())

    def test_zones_years_and_counts(self):
        doc = self.doc
        self.assertEqual(sum(not z["coastal"] for z in doc["zones"]), 182)
        self.assertEqual(doc["years"][0], 2018)
        self.assertIn("2018", doc["partial"])
        self.assertEqual(doc["partial"]["2018"][0], "2018-06-18")
        for y in map(str, doc["years"]):
            for g, by_year in doc["counts"].items():
                for t, v in zip(doc["counts"]["todos"][y], by_year[y]):
                    self.assertGreaterEqual(t[0], v[0], (g, y))

    @unittest.skipUnless(AVISOS.exists() and json.loads(AVISOS.read_text())["years"][-1] == 2026, "archive not complete")
    def test_the_whole_archive(self):
        doc = self.doc
        self.assertEqual(doc["years"], list(range(2018, 2027)))
        self.assertEqual(doc["partial"]["2026"], ["2026-01-01", "2026-11-30"])
        k = next(i for i, z in enumerate(doc["zones"]) if z["code"] == "774602")
        self.assertGreaterEqual(doc["counts"]["lluvias"]["2024"][k][1], 1)  # the DANA's red day
        self.assertEqual(B.check(AVISOS.parent)[-1][0], "PASS")

if __name__ == "__main__":
    unittest.main()
