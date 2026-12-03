"""«¿Tren o coche?»: pipeline/build/spain_tren_coche.py on the made-up Spain of tests/tren_fixture.py, its check, and
spain_transit's output kept byte for byte after its functions were pulled out for this builder (DECISIONS A150,
E413-E416)."""

import copy
import json
import math
import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import tren_fixture as F
from pipeline.build import builders_for
from pipeline.build import spain_rutas as R
from pipeline.build import spain_transit as T
from pipeline.build import spain_tren_coche as TC
from pipeline.core.csa import profile

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "tren_coche"
H = 3600


class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.doc = F.build(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def test_transit_json_is_byte_identical_after_the_refactor(self):
        # The golden files were written by spain_transit.py as it was before municipal_stops, station_points,
        # stop_walks, access_buckets and best_access were pulled out of build() and hex_values().
        for name in ("transit.json", "transit.en.json"):
            self.assertEqual((self.dir / name).read_bytes(), (GOLDEN / name).read_bytes(), name)

    def test_train_to_is_the_transit_lens(self):
        transit = json.loads((self.dir / "transit.json").read_text())
        self.assertEqual(self.doc["train_to"], transit["lens"]["values"])
        self.assertEqual(self.doc["to_station"], transit["lens"]["station"])
        self.assertEqual(self.doc["stations"], [s["name"] for s in transit["stations"]])

    def test_train_from_is_the_mirror_rule(self):
        # For each hex: the best station within ACCESS_KM, Madrid → that station by a forward scan toward it, plus the
        # straight line at ACCESS_KMH.
        tt = F.interims()["horarios_tren"]
        conns, walks = T.connections(tt["trips"]), T.stop_walks(tt["stops"])
        journey = {}
        for s in F.STOPS:
            if s == "M":
                journey[s] = 0
                continue
            j = profile(conns, {s}, T.CHANGE_MIN * 60, walks).best("M")
            journey[s] = j.duration if j else None
        own = F.owner()
        for c in range(F.GRID.size):
            if own[c] < 0:
                continue
            cx, cy = F.centre(c)
            options = [journey[s] + math.dist((cx, cy), F.centre(sc)) / T.ACCESS_KMH * H for s, sc in F.STOPS.items()
                       if journey[s] is not None and math.dist((cx, cy), F.centre(sc)) <= T.ACCESS_KM + 1e-9]
            with self.subTest(cell=c):
                self.assertEqual(self.doc["train_from"][c], round(min(options) / 60) if options else None)
        # the directions differ: the AVE leaves Madrid for València at 08:00 (15 min), the way back takes 90
        self.assertEqual((self.doc["train_from"][F.cell(6)], self.doc["train_to"][F.cell(6)]), (15, 90))

    def test_madrid_rows_run_forward(self):
        k = self.doc["stations"].index(F.NAMES["S"])
        self.assertEqual(self.doc["madrid_to"][k][:4], [60, "06:00", "07:00", 0])
        m = self.doc["stations"].index(F.NAMES["M"])
        row = self.doc["madrid_from"][k]
        self.assertEqual(row[:5], [210, "08:00", "11:30", 1, m])
        self.assertEqual([leg[0] for leg in row[5]], ["AVE 01", "Regional 03"])
        self.assertIsNone(self.doc["madrid_to"][m])  # Madrid's own station has no journey to Madrid

    def test_car_is_the_route_model_with_borrowed_hexes(self):
        self.assertEqual(self.doc["car"], F.car_reference())
        self.assertEqual(self.doc["car"][F.BORROWER], self.doc["car"][F.LENDER])
        self.assertEqual(self.doc["car"][self.doc["madrid"]], 0)
        self.assertIsNone(self.doc["car"][F.cell(15)])  # the island: no road
        self.assertEqual(self.doc["borrowed"], {"cells": [F.BORROWER], "places": [f"Pueblo {F.LENDER} (Madrid)"],
                                                "term": [0]})

    def test_categories_follow_the_times(self):
        values = self.doc["lens"]["values"]
        self.assertEqual(values, [TC.category(t, c) for t, c in zip(self.doc["train_to"], self.doc["car"])])
        self.assertIsNone(values[F.cell(15)])
        self.assertEqual(values[F.cell(9, 1)], 5)  # more than 30 km from any station
        self.assertEqual({v for v in values if v is not None}, {0, 1, 2, 3, 5})

    def test_areas_and_the_pair_rule(self):
        self.assertEqual([a["id"] for a in self.doc["areas"]], ["28079", "45168", "46250", "41091"])  # no Barcelona
        ids = [a["id"] for a in self.doc["areas"]]
        p = self.doc["pairs"]
        pairs = {(ids[a], ids[b]): k for k, (a, b) in enumerate(zip(p["a"], p["b"]))}
        self.assertNotIn("28079", {x for ab in pairs for x in ab})  # Madrid has the per-hex arrays
        # València → Sevilla: the 12:00 AVE, 40 min; the area's hex is the station's, so no way to it
        k = pairs[("46250", "41091")]
        self.assertEqual((p["min"][k], p["dep"][k], p["arr"][k], p["changes"][k]), (40, "12:00", "12:40", 0))
        # Sevilla → València: through Madrid (06:00 AVE, then the 08:00 one), 135 min, before the 07:00 regional (150)
        k = pairs[("41091", "46250")]
        self.assertEqual((p["min"][k], p["dep"][k], p["changes"][k]), (135, "06:00", 1))
        self.assertEqual(self.doc["stations"][p["alight"][k]], F.NAMES["V"])
        # Toledo → València: 08:05 at X, 10 min
        self.assertEqual(p["min"][pairs[("45168", "46250")]], 10)

    def test_the_game_pool(self):
        pool = TC.game_pool(self.doc, F.rutas_doc(), F.CITIES)
        ids = [a["id"] for a in self.doc["areas"]]
        got = sorted((ids[a], ids[b], w) for a, b, w in pool)
        # Toledo and València are 20 km apart; Sevilla → València: train 135, car 105 (22 % faster)
        self.assertEqual(got, [("41091", "46250", "car"), ("45168", "41091", "train"), ("46250", "41091", "train")])

    def test_check_passes(self):
        out = F.run(TC, self.dir, lambda: TC.check(self.dir))
        self.assertEqual([lv for lv, _ in out if lv == "FAIL"], [], out)
        self.assertIn("PASS", [lv for lv, _ in out])
        notes = " ".join(m for lv, m in out if lv == "NOTE")
        self.assertIn("game pool 3 (train wins 2, car wins 1)", notes)
        self.assertIn("largest gap", notes)

    def broken(self, change):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        for p in self.dir.iterdir():
            shutil.copy(p, folder)
        doc = copy.deepcopy(self.doc)
        change(doc)
        (folder / "tren_coche.json").write_text(json.dumps(doc))
        out = F.run(TC, folder, lambda: TC.check(folder))
        return " ".join(m for lv, m in out if lv == "FAIL")

    def test_check_fails(self):
        v, s = F.cell(6), self.doc["stations"].index(F.NAMES["S"])

        def faster(d):
            d["madrid_to"][s][0] = 1

        def unbuilt_area(d):
            d["areas"][1]["stations"] = []

        def stray(d):
            d["pairs"]["board"][0] = 99

        cases = {
            "differ from transit.json": lambda d: d["train_to"].__setitem__(v, 1),
            "s from Madrid by car": lambda d: d["car"].__setitem__(d["madrid"], 60),
            "disagrees with their times": lambda d: d["lens"]["values"].__setitem__(v, 4),
            "with a car time and no category": lambda d: d["lens"]["values"].__setitem__(F.cell(5), None),
            "faster than 350 km/h": faster,
            "each with a station": unbuilt_area,
            "out of range": stray,
            "cells, the grid": lambda d: d["car"].pop(),
        }
        for why, change in cases.items():
            with self.subTest(why):
                self.assertIn(why, self.broken(change))
        # Toledo's outline moved off its station: the file still lists it as an area
        moved = [F.muni("45168", "Toledo", 140, 141) if m["geoid"] == "45168" else m for m in F.MUNIS]
        with mock.patch.object(F, "MUNIS", moved):
            self.assertIn("differ from the cities with a station", self.broken(lambda d: None))
        with mock.patch.object(TC, "GZIP_BUDGET", 100):
            self.assertIn("gzipped, over", self.broken(lambda d: None))
        with mock.patch.object(TC, "EN_BUDGET", 10):
            self.assertIn("tren_coche.en.json", self.broken(lambda d: None))


class RulesTest(unittest.TestCase):
    def test_category_bands_on_the_shown_figures(self):
        cat = lambda train, car_min: TC.category(train, car_min * 60)  # noqa: E731
        self.assertEqual(cat(30, 44), 2)  # 14 min: about even
        self.assertEqual(cat(30, 45), 1)  # 15 min exactly: the train by 15 to 60 (15 inclusive)
        self.assertEqual(cat(30, 90), 1)  # 60 min exactly: still 15 to 60 (60 inclusive)
        self.assertEqual(cat(30, 91), 1)  # 91 min is shown as 1 h 30: 60 apart
        self.assertEqual(cat(30, 95), 0)
        self.assertEqual(cat(45, 30), 3)
        self.assertEqual(cat(100, 30), 4)
        self.assertEqual(cat(None, 30), 5)
        self.assertIsNone(TC.category(30, None))
        # from an hour up both are rounded to 5 first: 62 → 60 and 76 → 75 is 15 apart
        self.assertEqual(cat(62, 76), 1)
        self.assertEqual(cat(63, 77), 2)  # 65 and 75

    def test_round_minutes_rounds_halves_up_as_the_browser(self):
        self.assertEqual([R.round_minutes(s) for s in (90, 150, 3540, 3570, 3750, 3900)], [2, 3, 59, 60, 65, 65])

    def test_game_margin(self):
        self.assertEqual(TC.ahead(100 * 60, 125 * 60), "train")  # 25 of 125: 20 %
        self.assertIsNone(TC.ahead(100 * 60, 120 * 60))  # 20 of 120: under 20 %
        self.assertEqual(TC.ahead(150 * 60, 105 * 60), "car")

    def test_builder_is_spain_only(self):
        self.assertEqual(TC.COUNTRIES, ("es",))
        self.assertIn("spain_tren_coche", builders_for("es"))
        self.assertNotIn("spain_tren_coche", builders_for("us"))
        order = list(builders_for("es"))
        for dep in ("spain_transit", "spain_rutas", "spain_tren_coche"):
            self.assertIn(dep, order)
        self.assertLess(order.index("spain_transit"), order.index("spain_tren_coche"))
        self.assertLess(order.index("spain_rutas"), order.index("spain_tren_coche"))
        self.assertLess(order.index("spain_tren_coche"), order.index("spain_consejeros"))


DATA = Path(__file__).resolve().parent.parent / "sites" / "es" / "data"


@unittest.skipUnless((DATA / "tren_coche.json").exists(), "sites/es/data/tren_coche.json is not built")
class BuiltFileTest(unittest.TestCase):
    """The committed tren_coche.json against the figures the docs quote (DECISIONS E413, E415, CHANGELOG)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "tren_coche.json").read_text())

    def test_the_counts_in_the_docs(self):
        values = self.doc["lens"]["values"]
        self.assertEqual([values.count(k) for k in range(6)], [1776, 1001, 656, 520, 151, 1598])
        self.assertEqual((len(self.doc["areas"]), len(self.doc["pairs"]["a"])), (66, 4160))
