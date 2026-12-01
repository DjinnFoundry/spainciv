"""pipeline/build/spain_incendios_dia.py on a toy grid with made-up EFFIS perimeters and FIRMS detections: which fires,
which detections, local days, passes, hexes, the inset, and check()'s problems."""

import unittest
from datetime import date

from pipeline.build import spain_incendios_dia as B
from pipeline.core.hexgrid import HexGrid

SQUARE = [[0.0, 40.0], [0.4, 40.0], [0.4, 40.4], [0.0, 40.4], [0.0, 40.0]]
HOLE = [[0.25, 40.25], [0.35, 40.25], [0.35, 40.35], [0.25, 40.35], [0.25, 40.25]]


class Proj:
    """lon/lat → km ×100 from (0°, 40°N); a point west of lon −1 is under the inset box."""

    def __call__(self, lon, lat):
        return lon * 100, (lat - 40) * 100

    def occluded(self, lon, lat):
        return lon < -1


def effis(fid, area, start="2022-06-17 10:00", end="2022-06-18 20:00", rings=None, **kw):
    return {"id": fid, "area_ha": area, "start": start, "end": end, "rings": rings or [SQUARE], "year": int(start[:4]),
            "commune": kw.get("commune", "Ferreras de Arriba"), "province": kw.get("province", "Zamora")}


def firms(*pts):
    """pts: (lon, lat, utc 'YYYY-MM-DDTHH:MM', sat, frp)."""
    return {"lon": [p[0] for p in pts], "lat": [p[1] for p in pts], "t": [p[2] for p in pts],
            "sat": [p[3] for p in pts], "frp": [p[4] for p in pts], "conf": ["n"] * len(pts)}


GRID = HexGrid(radius=10.0, cols=6, rows=6)
OWNER = [0] * GRID.size


def run(effis_fires, src, owner=OWNER):
    return B.fires_doc(effis_fires, src, Proj(), GRID, owner)


class SelectionTest(unittest.TestCase):
    def test_threshold_unseen_and_order(self):
        src = firms((0.1, 40.1, "2022-06-17T12:00", "N", 5.0))
        fires, unseen, hidden = run([effis("small", 9999), effis("big", 20000), effis("blind", 15000,
                                     rings=[[[5, 45], [5.1, 45], [5.1, 45.1], [5, 45]]])], src)
        self.assertEqual([f["id"] for f in fires], ["big"])
        self.assertEqual([(u["id"], u["area_ha"]) for u in unseen], [("blind", 15000)])
        self.assertEqual(hidden, 0)
        self.assertEqual(fires[0]["name"], "Ferreras de Arriba (Zamora)")
        self.assertEqual((fires[0]["effis_start"], fires[0]["effis_end"], fires[0]["tz"]),
                         ("2022-06-17", "2022-06-18", "Europe/Madrid"))

    def test_a_detection_in_two_fires_raises(self):
        src = firms((0.1, 40.1, "2022-06-17T12:00", "N", 5.0))
        with self.assertRaises(ValueError):
            run([effis("a", 20000), effis("b", 19000)], src)


class DaysTest(unittest.TestCase):
    def test_local_day_across_utc_midnight(self):
        src = firms((0.1, 40.1, "2022-06-16T23:30", "N", 1.0))
        got = B.detections(effis("x", 20000), src, B.by_year(src))
        self.assertEqual(got[0][1].date(), date(2022, 6, 17))  # 01:30 in Madrid (CEST)

    def test_local_new_year_is_utc_new_years_eve(self):
        f = effis("ny", 20000, start="2023-01-01 10:00", end="2023-01-02 10:00")
        src = firms((0.1, 40.1, "2022-12-31T23:30", "N", 1.0), (0.1, 40.1, "2023-01-03T23:30", "N", 1.0))
        got = B.detections(f, src, B.by_year(src))
        self.assertEqual([(i, t.date()) for i, t in got], [(0, date(2023, 1, 1))])  # 00:30 in Madrid (CET)

    def test_canary_time_zone_is_from_the_geometry(self):
        ring = [[-16.5, 28.3], [-16.3, 28.3], [-16.3, 28.5], [-16.5, 28.5], [-16.5, 28.3]]
        self.assertEqual(B.zone_of([ring]).key, "Atlantic/Canary")
        self.assertEqual(B.zone_of([SQUARE]).key, "Europe/Madrid")
        f = effis("t", 12000, start="2023-08-16 00:00", end="2023-08-20 00:00", rings=[ring], province="Tenerife")
        src = firms((-16.4, 28.4, "2023-08-16T23:30", "N", 1.0))
        got = B.detections(f, src, B.by_year(src))
        self.assertEqual(got[0][1].isoformat(), "2023-08-17T00:30:00+01:00")

    def test_window_edges(self):
        # EFFIS 17 to 18 June: local days 16 to 19 count (Madrid is UTC+2 in June).
        src = firms((0.1, 40.1, "2022-06-15T21:59", "N", 1.0), (0.1, 40.1, "2022-06-15T22:01", "N", 1.0),
                    (0.1, 40.1, "2022-06-19T21:59", "N", 1.0), (0.1, 40.1, "2022-06-19T22:01", "N", 1.0))
        got = B.detections(effis("x", 20000), src, B.by_year(src))
        self.assertEqual([i for i, _ in got], [1, 2])

    def test_points_in_a_hole_are_out(self):
        src = firms((0.3, 40.3, "2022-06-17T12:00", "N", 1.0), (0.1, 40.1, "2022-06-17T12:00", "N", 1.0))
        got = B.detections(effis("x", 20000, rings=[SQUARE, HOLE]), src, B.by_year(src))
        self.assertEqual([i for i, _ in got], [1])

    def test_days_include_the_empty_ones_between(self):
        src = firms((0.1, 40.1, "2022-06-17T01:00", "N", 1.0), (0.1, 40.1, "2022-06-19T01:00", "N", 1.0))
        fires, _, _ = run([effis("x", 20000)], src)
        self.assertEqual(fires[0]["days"], ["2022-06-17", "2022-06-18", "2022-06-19"])
        self.assertEqual([p["day"] for p in fires[0]["passes"]], [0, 2])


class EffisEndTest(unittest.TestCase):
    def test_an_end_of_start_plus_whole_days_is_flagged(self):
        self.assertEqual(B.fixed_end(effis("t", 1, start="2022-07-17 21:23", end="2022-07-24 21:23")), 7)
        self.assertIsNone(B.fixed_end(effis("t", 1, start="2022-07-17 21:23", end="2022-07-24 21:24")))
        self.assertIsNone(B.fixed_end(effis("t", 1, start="2017-08-21 00:00", end="2017-08-26 00:00")))  # date only
        src = firms((0.1, 40.1, "2022-07-18T12:00", "N", 1.0))
        fires, _, _ = run([effis("t", 20000, start="2022-07-17 21:23", end="2022-07-24 21:23"), effis("u", 15000,
                          rings=[[[5, 45], [5.1, 45], [5.1, 45.1], [5, 45]]])], src)
        self.assertEqual(fires[0]["effis_end_days"], 7)
        fires, _, _ = run([effis("x", 20000)], firms((0.1, 40.1, "2022-06-17T12:00", "N", 1.0)))
        self.assertNotIn("effis_end_days", fires[0])


class PassesTest(unittest.TestCase):
    def test_one_satellite_less_than_15_minutes_apart_is_one_pass(self):
        src = firms((0.1, 40.1, "2022-06-17T01:00", "N", 1.0), (0.11, 40.1, "2022-06-17T01:14", "N", 2.0),
                    (0.12, 40.1, "2022-06-17T01:29", "N", 4.0), (0.13, 40.1, "2022-06-17T01:05", "N20", 8.0))
        fires, _, _ = run([effis("x", 20000)], src)
        f = fires[0]
        self.assertEqual([(p["time"], p["sat"], p["n"], p["frp"]) for p in f["passes"]],
                         [("03:00", "N", 2, 3.0), ("03:05", "N20", 1, 8.0), ("03:29", "N", 1, 4.0)])
        self.assertEqual(f["x"], [100, 110, 130, 120])  # in the order of the passes, a pass's points the next n


class HexesTest(unittest.TestCase):
    def test_first_day_and_count_per_land_cell(self):
        a, b = GRID.cell_at(10, 10), GRID.cell_at(30, 30)
        owner = list(OWNER)
        owner[GRID.cell_at(10, 30)] = -1  # sea
        src = firms((0.1, 40.1, "2022-06-18T12:00", "N", 1.0), (0.1, 40.1, "2022-06-17T12:00", "N", 1.0),
                    (0.3, 40.3, "2022-06-18T12:00", "N", 1.0), (0.1, 40.3, "2022-06-17T12:00", "N", 1.0))
        fires, _, _ = run([effis("x", 20000)], src, owner)
        self.assertEqual(fires[0]["cells"], sorted([[a, 0, 2], [b, 1, 1]]))
        self.assertEqual(len(fires[0]["x"]), 4)  # the sea point is drawn, it just has no hex

    def test_points_under_the_inset_are_dropped_and_counted(self):
        ring = [[-2, 40], [-1.5, 40], [-1.5, 40.5], [-2, 40.5], [-2, 40]]
        src = firms((-1.8, 40.2, "2022-06-17T12:00", "N", 1.0), (0.1, 40.1, "2022-06-17T12:00", "N", 1.0))
        fires, unseen, hidden = run([effis("x", 20000), effis("y", 15000, rings=[ring])], src)
        self.assertEqual(hidden, 1)
        self.assertEqual([f["id"] for f in fires], ["x"])
        self.assertEqual([u["id"] for u in unseen], ["y"])


def doc_with(fires, domain=None):
    return {"fires": fires, "domain": domain or [1, max(2, max(len(f["days"]) for f in fires))]}


def toy_fire(fid, n=1, day="2022-06-17", x=0):
    return {"id": fid, "days": [day], "passes": [{"day": 0, "time": "03:41", "sat": "N20", "n": n, "frp": 1.0}],
            "x": [x + k for k in range(n)], "y": [0] * n}


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.range = B.FIRES_RANGE
        B.FIRES_RANGE = (1, 60)

    def tearDown(self):
        B.FIRES_RANGE = self.range

    def test_a_good_file_passes(self):
        self.assertEqual(B.problems(doc_with([toy_fire("203513", 1000), toy_fire("2", 3, x=5000)]), {"a.csv": ["2"]}), [])

    def test_the_anchor_missing_fails(self):
        self.assertTrue(any("anchor" in p for p in B.problems(doc_with([toy_fire("2", 3)]), None)))

    def test_the_anchor_on_another_day_fails(self):
        self.assertTrue(any("busiest" in p for p in B.problems(doc_with([toy_fire("203513", 1000, day="2022-06-18")]), None)))

    def test_a_shared_detection_fails(self):
        got = B.problems(doc_with([toy_fire("203513", 1000), toy_fire("2", 3)]), None)
        self.assertTrue(any("in fires" in p for p in got), got)

    def test_a_near_real_time_file_fails(self):
        got = B.problems(doc_with([toy_fire("203513", 1000)]), {"viirs-snpp_2025_Spain.csv": ["2.0NRT"]})
        self.assertTrue(any("near-real-time" in p for p in got), got)

    def test_a_wrong_domain_fails(self):
        self.assertTrue(any("domain" in p for p in B.problems(doc_with([toy_fire("203513", 1000)], [1, 9]), None)))


if __name__ == "__main__":
    unittest.main()
