"""The builder of «Cómo creció tu pueblo» (pipeline/build/spain_edificado.py) on made-up interims: lattice cells to
hexes, Gipuzkoa's hexes, the coverage rule, the last whole year, the town of each hex, the cumulative rounding, Spain's
series, the heaping figure, the census comparison and the check (DECISIONS A377, E686-E688, E710-E711, docs/DATA_CONTRACTS.md)."""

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


LEFT = {"no_year": 0, "bad_year": 0, "ruin": 0, "no_geometry": 0, "not_a_building": 0}


def src(cells, updated="2026-08-21", left=None, dwellings=None):
    return {"cells": cells, "updated": updated, "left_out": {**LEFT, **(left or {})}, "dwellings": dwellings or {}}


def rect(x0, x1):
    """A municipality from map km x0 to x1 (every row), as lon/lat rings under `proj`."""
    return [[(x0 / 1000, -0.1), (x1 / 1000, -0.1), (x1 / 1000, 0.1), (x0 / 1000, 0.1)]]


# Madrid west of 23 km (column 2's centre in row 1 is at 21.7), Getafe to 35 (column 3: 30.3), Gipuzkoa's Irun over
# columns 6 and 7 (52 to 70); the world's county list has them in another order.
MUNIS = [{"geoid": "28065", "rings": rect(23, 35)}, {"geoid": "28079", "rings": rect(0, 23)},
         {"geoid": "20045", "rings": rect(52, 70)}]
COUNTIES = ["20045", "28065", "28079"]
GIPUZKOA = (6, 7)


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
        self.assertEqual((p["no_data"], p["partial"]), ([2], {}))
        # In a partial hex (Gipuzkoa's, E711) the rule does not apply: hex 2 keeps its dated part and says its share.
        q = ed.pack(hexes, 2026, partial={2})
        self.assertEqual(([r[0] for r in q["cells"]], q["no_data"], q["partial"]), ([1, 2, 3], [], {"2": 0.8}))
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
        samples = [[COUNTIES.index("20045")] if GRID.col_row(i)[0] in GIPUZKOA else [] for i in range(GRID.size)]
        world = {"grid": GRID.to_dict(), "owner": owner(), "projection": {}, "counties": COUNTIES,
                 "county_samples": samples}
        interims = {"_world": world, "ine_censo_viviendas": CENSO, "siane": {"municipalities": MUNIS},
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
            "catastro_inspire": src({key(3): [0, 40, 0, 1, 1960, 300, 100, 2], key(SEA): [1980, 500, 0, 1],
                                     key(6): [1980, 500, 0, 1], far: [1990, 9, 0, 4]},
                                    left={"no_year": 1, "bad_year": 2, "ruin": 3, "not_a_building": 5},
                                    dwellings={"28": [30, 50]}),
            "navarra_edificios": src({key(5): [0, 900, 0, 2, 1970, 100, 0, 1]},
                                     updated="2026-11-07", dwellings={"31": [5, 10]}),
            # Gipuzkoa: 300 of 1,000 m² dated, kept with its dated part and its share (E711)
            "gipuzkoa_edificios": src({key(7): [0, 700, 0, 3, 1975, 300, 0, 1]}, updated="2026-11-07"),
        })
        rows = {r[0]: r for r in doc["cells"]}
        gip6, gip7 = GRID.index(6, 1), GRID.index(7, 1)
        self.assertEqual(sorted(rows), sorted([land, coast, gip6, gip7]))
        self.assertEqual(doc["partial"], {str(gip7): 0.3})  # gip6 is fully dated: kept like any other hex
        self.assertEqual(sum(rows[gip7][2:]), 3)
        self.assertEqual(doc["license"], "CC BY-SA 4.0")
        self.assertEqual(sum(rows[land][2:]), 4)  # 400 m² dated of 440: over 90 %, kept
        self.assertEqual(sum(rows[coast][2:]), 5)  # the sea building moved to the coast hex
        # 900 of 1,000 m² undated, outside Gipuzkoa
        self.assertEqual(doc["no_data"], [GRID.index(5, 1)])
        self.assertEqual(doc["left_out"], {"no_year": 1, "bad_year": 2, "ruin": 3, "no_geometry": 0, "not_a_building": 5,
                                           "after_end": 0, "off_map": 4})
        self.assertEqual((doc["from"], doc["to"], doc["unit_m2"]), (FROM, 2025, 100))
        self.assertEqual(doc["sources"][0], {"id": "catastro_inspire", "updated": "2026-08-21"})
        self.assertEqual(doc["census"]["spain"], [round(35 / 60, 4), round(7 / 11, 4)])
        self.assertEqual(doc["census"]["provinces"], {"28": [0.6, round(7 / 11, 4)]})
        # the coast hex has no municipality; Gipuzkoa's two are Irun's
        self.assertEqual(doc["town"], {str(land): COUNTIES.index("28065"), str(gip6): COUNTIES.index("20045"),
                                       str(gip7): COUNTIES.index("20045")})
        base, overlays = split(doc, ("es", "en"))
        self.assertIn("21 de agosto de 2026", base["vintage"])
        self.assertIn("7 November 2026", overlays["en"]["vintage"])

    def test_a_hex_is_named_after_the_municipality_with_most_footprint_not_its_centre(self):
        # hex 2's centre is in Madrid; a lattice cell 3 km east of it, still in the hex, is in Getafe and bigger
        doc = self.build({"catastro_inspire": src({key(2): [1960, 100, 0, 1], key(2, dx=3): [1960, 300, 0, 3]})})
        self.assertEqual(doc["town"], {str(GRID.index(2, 1)): COUNTIES.index("28065")})

    def test_the_series_ends_at_the_last_whole_year(self):
        self.assertEqual(ed.last_year("2026-08-21"), 2025)
        self.assertEqual(ed.last_year("2025-12-31"), 2025)
        doc = self.build({"catastro_inspire": src({key(3): [1960, 300, 0, 1, 2026, 100, 0, 2]}, updated="2026-08-21"),
                          "navarra_edificios": src({key(4): [2026, 300, 0, 2]}, updated="2026-10-30")})
        self.assertEqual(doc["to"], 2025)
        self.assertEqual(doc["left_out"]["after_end"], 4)
        self.assertEqual(doc["left_out"]["bad_year"], 0)

    def test_check_passes_the_built_file_and_catches_breaks(self):
        doc = self.build({"catastro_inspire": src({key(3): [1960, 300, 100, 2]}, dwellings={"28": [7, 11]})})
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "world.json").write_text(json.dumps({"owner": owner()}))
            base, _ = split(doc, ("es", "en"))

            def check(changed):
                (folder / "edificado.json").write_text(json.dumps(changed))
                return [lvl for lvl, _ in ed.check(folder)]

            self.assertEqual(check(base), ["PASS"])
            self.assertEqual(check({**base, "cells": base["cells"] + [[GRID.index(SEA, 1), 1, 5]]}), ["FAIL"])
            self.assertEqual(check({**base, "census": {"spain": [0.6, 0.64], "provinces": {}}}), ["FAIL"])  # 4 points
            self.assertEqual(check({**base, "town": {str(GRID.index(0, 0)): 1}}), ["FAIL"])
            self.assertEqual(check({k: v for k, v in base.items() if k != "heaping"}), ["FAIL"])
            with mock.patch.object(ed, "MAX_BYTES", 10):
                self.assertEqual(check(base), ["FAIL"])

    def test_only_spain_builds_it(self):
        self.assertIn("spain_edificado", builders_for("es"))
        self.assertNotIn("spain_edificado", builders_for("us"))


if __name__ == "__main__":
    unittest.main()
