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
from pipeline.sources.es.aemet_avisos import END

AVISOS = ROOT / "sites/es/data/avisos.json"


def o(*days: str) -> list[int]:
    return [date.fromisoformat(d).toordinal() for d in days]


class AssignTest(unittest.TestCase):
    def test_centre_rule_snap_and_shore_hexes_of_the_coastal_twin(self):
        grid = HexGrid(1.0, 8, 4)
        owner = [0 if grid.col_row(c)[0] < 6 else -1 for c in range(grid.size)]  # columns 6, 7 are sea
        w = grid.center(3, 0)[0]
        zones = {  # A: the west half, B: the east part of the land up to the sea; B's polygon stops short of column 5
            "100001": {"name": "A", "coastal": False, "polygons": [[[-1, -2], [w, -2], [w, 6], [-1, 6], [-1, -2]]]},
            "100002": {"name": "B", "coastal": False, "polygons": [[[w, -2], [grid.center(5, 0)[0] - 0.5, -2],
                                                                    [grid.center(5, 0)[0] - 0.5, 6], [w, 6], [w, -2]]]},
            "100002C": {"name": "Costa - B", "coastal": True, "polygons": [[[0, 0], [1, 0], [1, 1]]]},
        }
        cells, coast, stats = B.assign(grid, owner, ["01"], zones, lambda lon, lat: (lon, lat))
        land = {c for c in range(grid.size) if owner[c] == 0}
        self.assertEqual(set(cells["100001"]) | set(cells["100002"]), land)
        self.assertFalse(set(cells["100001"]) & set(cells["100002"]))
        self.assertGreater(stats["snapped"], 0)  # column 5's centres are outside B but within SNAP_KM
        self.assertTrue(coast["100002C"])
        self.assertTrue(set(coast["100002C"]) <= set(cells["100002"]))
        self.assertTrue(all(any(owner[n] == -1 for n in grid.neighbours(c)) for c in coast["100002C"]))
        self.assertLess(len(coast["100002C"]), len(cells["100002"]))

    def test_a_second_ring_holds_its_hexes(self):
        grid = HexGrid(1.0, 8, 4)
        owner = [0] * grid.size
        x = lambda col: grid.center(col, 0)[0]
        box = lambda a, b: [[a, -2], [b, -2], [b, 6], [a, 6], [a, -2]]
        zones = {  # A: columns 0-1 and, as an exclave, 6-7; B: columns 2-5
            "100001": {"name": "A", "coastal": False, "polygons": [box(-1, x(1) + 0.5), box(x(6) - 0.5, x(7) + 1)]},
            "100002": {"name": "B", "coastal": False, "polygons": [box(x(1) + 0.5, x(6) - 0.5)]},
        }
        cells, _, stats = B.assign(grid, owner, ["01"], zones, lambda lon, lat: (lon, lat))
        self.assertEqual({grid.col_row(c)[0] for c in cells["100001"]}, {0, 1, 6, 7})
        self.assertEqual(stats["snapped"], 0)

    def test_a_hex_next_to_a_foreign_one_is_not_shore(self):
        grid = HexGrid(1.0, 8, 4)
        # columns 0-4 ours, 5-6 foreign (Portugal), 7 sea
        owner = [0 if grid.col_row(c)[0] < 5 else -2 if grid.col_row(c)[0] < 7 else -1 for c in range(grid.size)]
        land = [c for c in range(grid.size) if owner[c] == 0]
        self.assertEqual(B.shore_cells(grid, owner, land), [])
        owner = [-1 if o == -2 else o for o in owner]  # the same columns as sea
        self.assertTrue(B.shore_cells(grid, owner, land))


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

    def test_the_key_uses_the_partial_years_when_none_is_complete_and_never_tops_at_one_day_below_more(self):
        days = {z: {"PR": {"o": [date(2018, 7, 1).toordinal() + i for i in range(n)], "r": []}}
                for z, n in (("A", 13), ("B", 1), ("C", 0))}
        zones = ["A", "B", "C"]
        painted = {g: [True] * 3 for g in [B.ALL] + [g for g, _, _ in B.GROUPS]}
        _, _, domain = B.tally(days, zones, painted, [2018], [], date(2018, 6, 18), date(2018, 12, 31))
        self.assertEqual(domain["todos"]["o"], [0, 13])  # not [0, 1]: one day and 13 do not look alike
        self.assertEqual(B.scale([0] * 98 + [1, 5], [0] * 98 + [1, 5]), [0, 5])
        self.assertEqual(B.scale(list(range(101)), list(range(101))), [2, 98])

    def test_top_days_rank_the_zones_each_group_paints_by_level(self):
        days = {"A": {"PR": {"o": o("2024-10-29", "2024-10-30"), "r": o("2024-10-29")}},
                "B": {"PR": {"o": o("2024-10-29"), "r": []}}, "AC": {"CO": {"o": o("2024-10-30"), "r": []}}}
        zones = ["A", "AC", "B"]
        painted = {g: [z != "AC" for z in zones] for g in [B.ALL] + [g for g, _, _ in B.GROUPS]}
        painted[B.COASTAL_GROUP] = [z == "AC" for z in zones]
        top = B.top_days(days, zones, painted, [2024], date(2024, 1, 1), date(2024, 12, 31))
        self.assertEqual(top["todos"]["o"]["2024"][0], {"date": "2024-10-29", "zones_o": 2, "zones_r": 1, "zones": [0, 2]})
        self.assertEqual(top["todos"]["o"]["2024"][1]["zones"], [0])
        self.assertEqual(top["todos"]["r"]["2024"], [{"date": "2024-10-29", "zones_o": 2, "zones_r": 1, "zones": [0]}])
        self.assertEqual(top["costeros"]["o"]["2024"], [{"date": "2024-10-30", "zones_o": 1, "zones_r": 0, "zones": [1]}])
        self.assertEqual(top["nieve"]["o"]["2024"], [])

    def test_every_zone_and_phenomenon_with_days_has_a_chip_that_paints_it(self):
        days = {"645501C": {"RI": {"o": o("2024-07-01"), "r": []}, "GA": {"o": o("2024-07-02"), "r": []},
                            "CO": {"o": o("2024-07-03"), "r": []}},
                "774602": {"PR": {"o": o("2024-10-29"), "r": []}, "NI": {"o": [], "r": []}}}
        self.assertEqual(B.unpainted({"days": days}), [])
        days["774602"]["CO"] = {"o": o("2024-10-29"), "r": []}  # a coastal code on a land zone
        days["645501C"]["XX"] = {"o": o("2024-07-01"), "r": []}  # a code with no chip
        self.assertEqual(sorted(B.unpainted({"days": days})), ["645501C XX", "774602 CO"])

    def test_an_unknown_phenomenon_fails(self):
        with self.assertRaisesRegex(ValueError, "XX"):
            B.phenomena({"phenomena": {"PR": "Lluvias", "XX": "Nuevo"}})


class CheckTest(unittest.TestCase):
    def doc(self, **over):
        doc = {"years": [2024, 2025], "partial": {"2025": ["2025-01-01", "2025-01-31"]},
               "zones": [{"code": "774602", "name": "Litoral norte de Valencia", "coastal": False, "cells": [1]}],
               "unplaced": [], "gaps": [{"from": "2024-02-01T00:00:00+00:00", "to": "2024-02-03T00:00:00+00:00", "hours": 48}],
               "counts": {"todos": {"2024": [[12, 1]], "2025": [[3, 0]]}, "lluvias": {"2024": [[9, 1]], "2025": [[3, 0]]}},
               "coastal_group": "costeros", "domain": {"todos": {"o": [0, 12], "r": [0, 1]}, "lluvias": {"o": [0, 9], "r": [0, 1]}}}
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
                              ({}, {"days": {"774602": {"PR": {"o": o("2024-10-29"), "r": []}}}}),
                              ({"domain": {"todos": {"o": [0, 1], "r": [0, 1]}}}, self.DANA),  # 12 days look like 1
                              ({}, {"days": {**self.DANA["days"], "774601": {"RI": {"o": o("2024-07-01"), "r": []}}}})):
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
        self.assertEqual(doc["partial"]["2026"], ["2026-01-01", END.isoformat()])
        k = next(i for i, z in enumerate(doc["zones"]) if z["code"] == "774602")
        self.assertGreaterEqual(doc["counts"]["lluvias"]["2024"][k][1], 1)  # the DANA's red day
        self.assertEqual(B.check(AVISOS.parent)[-1][0], "PASS")

if __name__ == "__main__":
    unittest.main()
