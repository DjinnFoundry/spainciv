"""aire.json (pipeline/build/spain_aire.py): placing the stations on their province's hexes, the file's shape, and its
check; the same rules on Spain's built file."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_aire as B
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

GRID = HexGrid(radius=5.0, cols=12, rows=10)
# Two provinces: "01" the left half of the grid, "45" the right half; the top row is sea.
OWNER = [-1 if GRID.col_row(c)[1] == 0 else (0 if GRID.col_row(c)[0] < 6 else 1) for c in range(GRID.size)]
STATES = ["01", "45"]


class Proj:
    """lon/lat are map km already; a point with lat < 0 is hidden under an inset box."""

    def __call__(self, lon, lat):
        return lon, lat

    def occluded(self, lon, lat):
        return lat < 0


def station(province="01", lon=20.0, lat=30.0, kind="fondo"):
    return {"name": "ESTACIÓN", "municipality": "Lugar", "muni": "01022", "province": province, "lon": lon, "lat": lat,
            "alt": 400, "kind": kind, "area": "urbana", "rural": None}


def source(stations, values=None):
    values = values or {"no2": {k: {"v": 12.5, "capture": 95.0, "method": "fija", "zone": "Z"} for k in stations},
                        "pm25": {}, "o3": {}}
    return {"year": 2025, "baseline": 2019, "version": {"n": 1, "date": "2026-09-30"}, "stations": stations, "values": values,
            "baseline_values": {"no2": {k: 15.0 for k in stations}, "pm25": {}}}


class BuildTest(unittest.TestCase):
    def build(self, stations, values=None):
        world = {"grid": {"radius": 5.0, "cols": 12, "rows": 10}, "owner": OWNER, "states": STATES}
        written = {}
        payload = {"vintage": "Air quality evaluation of Spain 2025, version 1 (30 September 2026), MITECO",
                   "data": source(stations, values)}
        with mock.patch.object(B, "load_interim", return_value=world), \
                mock.patch.object(B, "load_interim_payload", return_value=payload), \
                mock.patch.object(B, "active", return_value=mock.Mock(world_projection=lambda w: Proj())), \
                mock.patch.object(B, "write_web", side_effect=lambda f, doc: written.setdefault(f, doc)), \
                contextlib.redirect_stdout(io.StringIO()):
            B.build()
        return written[B.FILE]

    def test_a_station_goes_to_the_hex_holding_it_or_the_nearest_of_its_province(self):
        # ES2 is of "45" but stands on a hex of "01" next to the boundary
        doc = self.build({"ES1": station(), "ES2": station("45", lon=46.0, lat=30.0), "ES3": station(lat=-5.0)})
        by = {s["eoi"]: s for s in doc["stations"]}
        self.assertNotIn("ES3", by)  # under the inset box
        self.assertEqual(by["ES1"]["cell"], GRID.cell_at(20.0, 30.0))
        self.assertEqual((by["ES1"]["x"], by["ES1"]["y"]), (20.0, 30.0))  # its own position, not the hex's
        c2 = by["ES2"]["cell"]  # moved to the nearest hex of "45"
        self.assertEqual(STATES[OWNER[GRID.cell_at(46.0, 30.0)]], "01")
        self.assertEqual(STATES[OWNER[c2]], "45")

    def test_the_file(self):
        o3 = {"ES1": {"days": 3, "legal": 4, "legal_years": [2024], "capture": 91.5, "method": "fija", "zone": "Z"}}
        doc = self.build({"ES1": station()}, {"no2": {"ES1": {"v": 9.8, "capture": 97.1, "method": "fija", "zone": "Z"}},
                                              "pm25": {}, "o3": o3})
        self.assertEqual((doc["version"], doc["year"], doc["baseline"], doc["vintage"], doc["sources"]),
                         (1, 2025, 2019, {"es": "Evaluación de la calidad del aire en España 2025, versión 1 (30 de septiembre de 2026), "
                                               "MITECO", "en": "Air quality evaluation of Spain 2025, version 1 (30 September 2026), MITECO"},
                          ["miteco_calidad_aire"]))
        s = doc["stations"][0]
        self.assertEqual(s["no2"], {"v": 9.8, "capture": 97.1, "method": "fija", "v2019": 15.0})
        self.assertIsNone(s["pm25"])
        self.assertEqual(s["o3"], {"days": 3, "legal": 4, "legal_years": [2024], "capture": 91.5, "method": "fija"})
        self.assertEqual(doc["reference"], {"who": {"no2": 10, "pm25": 5}, "eu": {"no2": 40, "pm25": 25, "o3_days": 25},
                                            "eu2030": {"no2": 20, "pm25": 10}})
        self.assertEqual(set(doc["rules"]), {"hex", "nearest", "who", "eu", "o3", "method"})
        self.assertEqual(set(doc["lenses"]), {"aire_no2", "aire_pm25", "aire_o3"})
        self.assertEqual(doc["lenses"]["aire_no2"]["note"]["en"], "2025 annual mean at 1 MITECO stations. A hex without a "
                                                                  "station is not clean air: nothing is measured there.")
        self.assertIn("40 km", doc["rules"]["nearest"]["es"])
        self.assertEqual((doc["nearest_km"], doc["baseline_capture"]), (40, 75.0))


class CheckTest(unittest.TestCase):
    def write(self, folder: Path, stations, country="es"):
        world = {"country": {"id": country}, "grid": {"radius": 5.0, "cols": 12, "rows": 10}, "owner": OWNER,
                 "states": [{"fips": f} for f in STATES]}
        (folder / "world.json").write_text(json.dumps(world))
        if stations is not None:
            (folder / B.FILE).write_text(json.dumps({"stations": stations}))

    def stations(self, n=3, **over):
        cell = GRID.cell_at(20.0, 30.0)
        base = {"eoi": "ES", "province": "01", "x": 20.0, "y": 30.0, "cell": cell, "no2": {"v": 12.0, "v2019": 14.0},
                "pm25": {"v": 8.0, "v2019": None}, "o3": {"days": 3, "legal": 4}}
        return [{**base, "eoi": f"ES{k}", **over} for k in range(n)]

    def check(self, stations, country="es", minimum=1):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(B, "MIN_STATIONS", {"no2": minimum, "pm25": minimum, "o3": minimum}):
            self.write(Path(d), stations, country)
            return B.check(d)

    def test_passes(self):
        got = self.check(self.stations())
        self.assertEqual([lvl for lvl, _ in got], ["WARN", "PASS"])  # province 45 has no NO2 station
        self.assertIn("45", got[0][1])

    def test_fails(self):
        far = GRID.cell_at(55.0, 30.0)  # 35 km away, and in province 45
        cases = {"off its province or far": self.stations(cell=far), "sea": self.stations(cell=0),
                 "no2 out of range": self.stations(no2={"v": 250.0, "v2019": None}),
                 "o3 out of range": self.stations(o3={"days": 400, "legal": 4})}
        for name, st in cases.items():
            with self.subTest(name):
                self.assertEqual(self.check(st)[-1][0], "FAIL")
        self.assertEqual(self.check(self.stations(), minimum=5)[-1][0], "FAIL")

    def test_not_spain_or_missing(self):
        self.assertEqual(self.check(None, country="us"), [])
        self.assertEqual(self.check(None)[0][0], "NOTE")


class SpainFileTest(unittest.TestCase):
    """The built sites/es/data/aire.json passes its own check."""

    def test_spain(self):
        if not (ROOT / "sites/es/data" / B.FILE).exists():
            self.skipTest("aire.json not built")
        got = B.check(ROOT / "sites/es/data")
        self.assertEqual(got[-1][0], "PASS", got)


if __name__ == "__main__":
    unittest.main()
