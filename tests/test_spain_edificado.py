"""The builder of «Cómo creció tu pueblo» (pipeline/build/spain_edificado.py) on made-up interims: lattice cells to
hexes, the coverage rule, the cumulative rounding, Spain's series, the heaping figure, the census comparison and the
check (DECISIONS A377, E686-E687, docs/DATA_CONTRACTS.md)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import builders_for
from pipeline.build import spain_edificado as ed
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import split
from pipeline.sources.es.inspire_bu import FROM, lattice_key

GRID = HexGrid(5.0, 12, 3)
SEA = 11  # column 11 is sea
proj = lambda lon, lat: (lon * 1000, lat * 1000)  # a degree is 1,000 map km: the 0.002° lattice is 2 km


def owner():
    return [-1 if GRID.col_row(i)[0] == SEA else 0 for i in range(GRID.size)]


def key(col, row=1, dx=0.0):
    x, y = GRID.center(col, row)
    return lattice_key((x + dx) / 1000, y / 1000)


def src(cells, updated="2026-08-21", left=None, dwellings=None):
    return {"cells": cells, "updated": updated, "left_out": left or {"no_year": 0, "bad_year": 0, "ruin": 0, "no_geometry": 0},
            "dwellings": dwellings or {}}


CENSO = {"spain": {"principal": [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10]},
         "provinces": {"28": {"principal": [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10]}}}


class RowTest(unittest.TestCase):
    def test_deltas_sum_to_the_rounded_cumulative(self):
        years = {FROM: [140, 0, 1], 1901: [30, 0, 1], 1902: [30, 0, 1], 1950: [59, 1, 3]}
        row = ed.row_of(7, years, 2026)
        self.assertEqual(row[:2], [7, 6])
        deltas = row[2:]
        cum = 0.0
        for k in range(len(deltas)):
            y = FROM + k
            cum += sum(years.get(y, [0, 0])[:2])
            self.assertEqual(sum(deltas[:k + 1]), round(cum / ed.UNIT_M2), y)
        self.assertEqual(len(deltas), 1950 - FROM + 1)  # trailing zeros dropped
        self.assertEqual(deltas[:3], [1, 1, 0])  # 140 → 1; 170 → 2; 200 → 2

    def test_coverage_rule_and_national_series(self):
        hexes = {1: {0: [5000, 0, 1], 1960: [100000, 0, 3]},  # 95 % dated: kept
                 2: {0: [30000, 0, 2], 1960: [70000, 50000, 9]},  # 80 % dated: no data
                 3: {1910: [200000, 0, 2], 1915: [0, 300000, 1], 2026: [1000000, 0, 1]}}
        p = ed.pack(hexes, 2026)
        self.assertEqual([r[0] for r in p["cells"]], [1, 3])
        self.assertEqual(p["no_data"], [2])
        nat = p["national"]
        self.assertEqual(len(nat["res"]), 2026 - FROM + 1)
        self.assertEqual(nat["res"][1960 - FROM], 10.0)
        self.assertEqual(nat["other"][1915 - FROM], 30.0)
        self.assertEqual(nat["n"][1960 - FROM], 3)  # hex 2's buildings are not in Spain's series
        self.assertEqual(p["heaping"], {"round": round(200 / 500, 4), "even": round(5 / 59, 4)})
        self.assertEqual(p["share_dated"], round(1720 / 1755, 4))


class BuildTest(unittest.TestCase):
    def build(self, sources: dict[str, dict]):
        written = {}
        world = {"grid": GRID.to_dict(), "owner": owner(), "projection": {}}
        interims = {"_world": world, "ine_censo_viviendas": CENSO,
                    **{s: sources.get(s, src({})) for s in ed.SOURCES}}
        country = mock.Mock()
        country.world_projection.return_value = proj
        with mock.patch.object(ed, "load_interim", interims.__getitem__), mock.patch.object(ed, "active", return_value=country), \
                mock.patch.object(ed, "write_web", lambda name, doc: written.__setitem__(name, doc)), mock.patch("builtins.print"):
            ed.build()
        return written["edificado.json"]

    def test_lattice_cells_go_to_hexes_and_the_sea_to_the_nearest_land(self):
        land, coast = GRID.index(3, 1), GRID.index(10, 1)
        x, y = GRID.center(SEA, 1)
        far = lattice_key((x + 400) / 1000, y / 1000)  # 400 km off: off the map
        doc = self.build({
            "catastro_inspire": src({key(3): [1960, 300, 100, 2], key(SEA): [1980, 500, 0, 1], far: [1990, 9, 0, 4]},
                                    left={"no_year": 1, "bad_year": 2, "ruin": 3, "no_geometry": 0},
                                    dwellings={"28": [30, 50]}),
            "gipuzkoa_edificios": src({key(3, dx=1.0): [0, 40, 0, 1], key(5): [0, 900, 0, 2, 1970, 100, 0, 1]},
                                      updated="2026-11-07", dwellings={"20": [5, 10]}),
        })
        rows = {r[0]: r for r in doc["cells"]}
        self.assertEqual(sorted(rows), [land, coast])
        self.assertEqual(sum(rows[land][2:]), 4)  # 400 m² dated of 440: over 90 %, kept
        self.assertEqual(sum(rows[coast][2:]), 5)  # the sea building moved to the coast hex
        self.assertEqual(doc["no_data"], [GRID.index(5, 1)])  # 900 of 1,000 m² undated
        self.assertEqual(doc["left_out"], {"no_year": 1, "bad_year": 2, "ruin": 3, "no_geometry": 0, "off_map": 4})
        self.assertEqual((doc["from"], doc["to"], doc["unit_m2"]), (FROM, 2026, 100))
        self.assertEqual(doc["sources"][0], {"id": "catastro_inspire", "updated": "2026-08-21"})
        self.assertEqual(doc["census"]["spain"], [round(35 / 60, 4), round(7 / 11, 4)])
        self.assertEqual(doc["census"]["provinces"], {"28": [0.6, round(7 / 11, 4)]})
        base, overlays = split(doc, ("es", "en"))
        self.assertIn("21 de agosto de 2026", base["vintage"])
        self.assertIn("7 November 2026", overlays["en"]["vintage"])

    def test_a_year_after_the_oldest_extraction_is_left_out(self):
        doc = self.build({"catastro_inspire": src({key(3): [1960, 300, 0, 1]}, updated="2025-08-21"),
                          "navarra_edificios": src({key(4): [2026, 300, 0, 2]}, updated="2026-09-30")})
        self.assertEqual(doc["to"], 2025)
        self.assertEqual(doc["left_out"]["bad_year"], 2)

    def test_check_passes_the_built_file_and_catches_breaks(self):
        doc = self.build({"catastro_inspire": src({key(3): [1960, 300, 100, 2]}, dwellings={"28": [6, 10]})})
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "world.json").write_text(json.dumps({"owner": owner()}))
            base, _ = split(doc, ("es", "en"))

            def check(changed):
                (folder / "edificado.json").write_text(json.dumps(changed))
                return [lvl for lvl, _ in ed.check(folder)]

            self.assertEqual(check(base), ["PASS"])
            self.assertEqual(check({**base, "cells": base["cells"] + [[GRID.index(SEA, 1), 1, 5]]}), ["FAIL"])
            self.assertEqual(check({**base, "census": {"spain": [0.1, 0.6], "provinces": {}}}), ["FAIL"])
            self.assertEqual(check({k: v for k, v in base.items() if k != "heaping"}), ["FAIL"])
            with mock.patch.object(ed, "MAX_BYTES", 10):
                self.assertEqual(check(base), ["FAIL"])

    def test_only_spain_builds_it(self):
        self.assertIn("spain_edificado", builders_for("es"))
        self.assertNotIn("spain_edificado", builders_for("us"))


if __name__ == "__main__":
    unittest.main()
