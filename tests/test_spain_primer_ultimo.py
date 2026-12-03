"""The first and last train and the day trip (pipeline/build/spain_primer_ultimo.py, DECISIONS A244, E544-E546): the
rules on hand-made timetables, and the builder and its check on the made-up Spain of tests/tren_fixture.py."""

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tren_fixture as F
from pipeline.build import spain_primer_ultimo as PU

hm = F.hm


def trip(*calls):
    """A trip of (stop, seconds, board) calls; one can get off everywhere."""
    return ["renfe_cercanias", "cer", "C1", "", "t", [[s, t, t, b, 1] for s, t, b in calls]]


class SpanTest(unittest.TestCase):
    TRIPS = [
        trip(("A", hm(0, 20), 1), ("B", hm(0, 40), 1)),  # the tail of the night before: never the first
        trip(("A", hm(6), 1), ("B", hm(6, 30), 1)),
        trip(("A", hm(24, 10), 1), ("B", hm(24, 40), 1)),  # written as 24:10 of the same day
        trip(("C", hm(5), 0), ("A", hm(5, 30), 0), ("D", hm(6), 1)),  # no boarding at C or A; D is its last call
    ]

    def test_first_from_day_start_and_last_with_the_night(self):
        stations = [{"stops": ["A"]}, {"stops": ["B"]}, {"stops": ["C", "D"]}, {"stops": ["A", "X"]}]
        got = PU.spans(self.TRIPS, {"A": hm(1)}, stations)
        # A: 06:00, and the next day's 01:00 beats its own 24:10; B: only the last call of trips; C, D: no boarding
        self.assertEqual(got, [[6 * 60, 25 * 60], None, None, [6 * 60, 25 * 60]])
        self.assertEqual(PU.spans(self.TRIPS, {}, stations)[0], [6 * 60, 24 * 60 + 10])

    def test_a_station_with_only_the_tail_has_no_span(self):
        self.assertEqual(PU.spans(self.TRIPS[:1], {"A": hm(1)}, [{"stops": ["A"]}]), [None])

    def test_the_gap_around_day_start(self):
        # 24:10 is 00:10 of a clock day; the next day's 01:00 is the latest before 03:00
        self.assertEqual(PU.gap(self.TRIPS, {"A": hm(1)}), (hm(1), hm(6)))
        self.assertEqual(PU.gap(self.TRIPS, {}), (hm(0, 20), hm(6)))


class PickTest(unittest.TestCase):
    OPTS = [(hm(2, 50), hm(4)), (hm(6), hm(9)), (hm(7), hm(9)), (hm(8), hm(10)), (hm(20), hm(23)), (hm(20), hm(22))]

    def test_earliest_arrival_from_day_start(self):
        self.assertEqual(PU.earliest(self.OPTS), (hm(7), hm(9)))  # 02:50 leaves too early; on a tie, the later one
        self.assertIsNone(PU.earliest([(hm(1), hm(2))]))

    def test_latest_departure(self):
        self.assertEqual(PU.latest(self.OPTS), (hm(20), hm(22)))  # on a tie, the earlier arrival
        self.assertIsNone(PU.latest([(hm(2), hm(3))]))

    def test_minutes_and_stay(self):
        self.assertEqual(PU.minutes((hm(7, 0) + 59, hm(9, 30) + 1)), [420, 570])
        self.assertEqual(PU.stay([420, 570], [720, 760]), 150)
        self.assertIsNone(PU.stay(None, [720, 760]))


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        F.build(cls.dir)
        cls.spans = json.loads((cls.dir / PU.SPANS).read_text())
        cls.doc = json.loads((cls.dir / PU.TRIPS).read_text())
        cls.transit = json.loads((cls.dir / "transit.json").read_text())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def station(self, stop):
        return next(k for k, s in enumerate(self.transit["stations"]) if stop in s["stops"])

    def pair(self, a, b):
        ids, n = self.doc["areas"], len(self.doc["areas"])
        i, j = ids.index(a), ids.index(b)
        return self.doc["first"][i * n + j], self.doc["last"][j * n + i]

    def test_spans(self):
        x, m = self.station("X"), self.station("M")
        self.assertEqual(self.spans["stations"][x], [7 * 60, 24 * 60 + 30])  # the next day's 00:30 is its last
        self.assertEqual(self.spans["stations"][m], [8 * 60, 8 * 60])  # only the AVE can be boarded in Madrid
        self.assertEqual((self.spans["night_date"], self.spans["params"]), ("2026-12-10", {"day_start_min": 180}))
        self.assertIn("De 00:30 a 06:00", self.spans["rules"]["span"])
        self.assertIn("jueves 10 de diciembre de 2026", self.spans["rules"]["span"])
        en = json.loads((self.dir / "primer_ultimo.en.json").read_text())
        self.assertIn("from 00:30 to 06:00", json.dumps(en))

    def test_a_day_trip_between_two_areas(self):
        # Sevilla → València: the first to arrive goes through Madrid (06:00-08:15, before the direct 07:00-09:30);
        # the last back leaves at 12:00: 3 h 45 min there
        out, back = self.pair("41091", "46250")
        self.assertEqual((out, back), ([360, 495], [720, 760]))
        self.assertEqual(PU.stay(out, back), 225)
        # València → Sevilla: the first arrives at 11:30, the last train back left at 07:00
        out, back = self.pair("46250", "41091")
        self.assertEqual((out, back), ([600, 690], [420, 570]))
        self.assertLess(PU.stay(out, back), 0)

    def test_madrid_and_back(self):
        m, s = self.doc["madrid"], self.station("S")
        # Sevilla → Madrid at 06:00-07:00; the last train back leaves Madrid at 08:00 (the AVE, then València → Sevilla,
        # the earliest arrival of that departure): an hour in Madrid
        self.assertEqual((m["to_first"][s], m["from_last"][s]), ([360, 420], [480, 690]))
        self.assertEqual(PU.stay(m["to_first"][s], m["from_last"][s]), 60)
        # the other way: the last train from Sevilla that reaches Madrid leaves at 07:00, through València
        self.assertEqual((m["from_first"][s], m["to_last"][s]), ([480, 690], [420, 1170]))
        self.assertTrue(all(v[self.station("M")] is None for v in m.values()))  # Madrid's own station

    def test_areas_and_madrid_left_out_of_the_pairs(self):
        tc = json.loads((self.dir / "tren_coche.json").read_text())
        self.assertEqual(self.doc["areas"], [a["id"] for a in tc["areas"]])
        n, k = len(self.doc["areas"]), self.doc["areas"].index("28079")
        self.assertTrue(all(self.doc["first"][k * n + j] is None and self.doc["first"][j * n + k] is None for j in range(n)))
        self.assertEqual(self.doc["params"], {"day_start_min": 180, "min_stay_min": 120})

    def check(self, folder=None):
        folder = folder or self.dir
        return F.run(PU, folder, lambda: PU.check(folder))

    def test_check_passes(self):
        got = self.check()
        self.assertEqual([lv for lv, _ in got if lv == "FAIL"], [], got)
        self.assertEqual(got[-1][0], "PASS")
        self.assertTrue(any("no train leaves from 00:30 to 06:00" in m for _, m in got))

    def doctored(self, name, change):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        for f in self.dir.iterdir():
            shutil.copy(f, folder)
        doc = json.loads((folder / name).read_text())
        change(doc)
        (folder / name).write_text(json.dumps(doc))
        return " ".join(m for lv, m in self.check(folder) if lv == "FAIL")

    def test_check_fails_on_doctored_files(self):
        x, s, m = self.station("X"), self.station("S"), self.station("M")
        cases = {
            "spans for": (PU.SPANS, lambda d: d["stations"].pop()),
            "has trains and no span": (PU.SPANS, lambda d: d["stations"].__setitem__(x, None)),
            "outside the traveller's day": (PU.SPANS, lambda d: d["stations"].__setitem__(x, [100, 1470])),
            "one per station": (PU.TRIPS, lambda d: d["madrid"]["to_first"].pop()),
            "areas differ": (PU.TRIPS, lambda d: d["areas"].reverse()),
            "long": (PU.TRIPS, lambda d: d["first"].pop()),
            "arrive before they leave": (PU.TRIPS, lambda d: d["madrid"]["to_last"].__setitem__(s, [420, 400])),
            "leave before": (PU.TRIPS, lambda d: d["madrid"]["to_first"].__setitem__(s, [120, 420])),
            "shorter than the day's shortest": (PU.TRIPS, lambda d: d["madrid"]["to_first"].__setitem__(s, [360, 400])),
            "day_start_min": (PU.TRIPS, lambda d: d["params"].__setitem__("day_start_min", 240)),
        }
        for want, (name, change) in cases.items():
            with self.subTest(want):
                self.assertIn(want, self.doctored(name, change))
        self.assertIsNone(self.doc["madrid"]["to_first"][m])

    def test_check_fails_on_a_train_near_day_start(self):
        data = copy.deepcopy(F.interims())
        data["horarios_tren"]["night"] = {"X": hm(2, 30)}
        with mock.patch.object(F, "interims", lambda: data):
            got = self.check()
        self.assertTrue(any(lv == "FAIL" and "02:30" in m for lv, m in got), got)

    def test_check_fails_over_budget(self):
        with mock.patch.object(PU, "TRIPS_BUDGET", 10):
            got = self.check()
        self.assertTrue(any(lv == "FAIL" and "over" in m for lv, m in got), got)

    def test_a_missing_file_is_a_note(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        for f in self.dir.iterdir():
            if f.name != PU.TRIPS:
                shutil.copy(f, folder)
        self.assertEqual([lv for lv, _ in self.check(folder)], ["NOTE"])
        self.assertEqual(PU.check(Path(tempfile.gettempdir()) / "nowhere"), [])  # not Spain: nothing to say


if __name__ == "__main__":
    unittest.main()
