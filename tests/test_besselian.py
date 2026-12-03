"""The eclipse engine (pipeline/build/besselian.py) against NASA and IGN, from the elements embedded in
sites/es/data/eclipses.json, so it runs without data/raw.

* NASA's instant of greatest eclipse and its central duration (the elements pages, Fred Espenak, NASA's GSFC).
* NASA's path limits (the path tables): 10 km inside a limit is central, 10 km outside is not.
* Five cities against IGN's table (eclipses.ign.es, © Observatorio Astronómico Nacional. Instituto Geográfico
  Nacional, 2025), at their SIANE municipal capitals. IGN computes at the town hall with its height and, most likely,
  a measured ΔT, so our contacts come a few seconds earlier (DECISIONS E456).
"""

import json
import math
import unittest

from pipeline.build import besselian as B
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data" / "eclipses.json"


def hms(text: str) -> int:
    h, m, s = (int(v) for v in text.split(":"))
    return h * 3600 + m * 60 + s


def dms(deg: int, minutes: float) -> float:
    return math.copysign(abs(deg) + minutes / 60, deg)


# NASA's greatest eclipse: UT, latitude, longitude (east positive), central duration in seconds.
GREATEST = {
    "2026-08-12": ("17:45:53.8", 65.225, -25.22833, 138.2),
    "2027-08-02": ("10:06:37.7", 25.505, 33.18333, 382.6),
    "2028-01-26": ("15:07:46.5", 2.95833, -51.56167, 627.1),
}
# NASA's path tables: (eclipse, northern limit, southern limit) at one instant.
LIMITS = [
    ("2027-08-02", (dms(36, 46.8), -dms(5, 19.2)), (dms(34, 39.3), -dms(4, 45.0))),  # 08:48 UT
    ("2026-08-12", (dms(42, 54.5), -dms(2, 5.1)), (dms(43, 36.4), -dms(9, 33.1))),  # 18:28 UT
]
# SIANE municipal capitals (lon, lat) and IGN's row per eclipse, in UTC: c1, c2, max, c3, c4, the sunset IGN gives in
# place of a time the Sun does not reach, and the magnitude.
CITIES = {
    "Cádiz": ((-6.28409, 36.52171), {
        "2026-08-12": ("17:43:30", None, "18:39:06", None, None, "19:19:35", 0.94),
        "2027-08-02": ("07:40:46", "08:45:26", "08:46:53", "08:48:21", "09:59:38", None, None),
        "2028-01-26": ("15:34:18", "16:52:48", "16:56:07", "16:59:25", None, "17:44:02", None)}),
    "Málaga": ((-4.41994, 36.72036), {
        "2026-08-12": ("17:43:12", None, "18:38:20", None, None, "19:12:28", 0.95),
        "2027-08-02": ("07:42:07", "08:48:12", "08:49:06", "08:50:01", "10:02:39", None, None),
        "2028-01-26": ("15:36:11", "16:54:20", "16:56:46", "16:59:12", None, "17:36:09", None)}),
    "Madrid": ((-3.68761, 40.4084), {
        "2026-08-12": ("17:36:48", None, "18:32:25", None, None, "19:16:19", 1.0),
        "2027-08-02": ("07:45:30", None, "08:51:17", None, "10:02:48", None, 0.88),
        "2028-01-26": ("15:36:18", None, "16:55:43", None, None, "17:25:01", 0.90)}),
    "Palma": ((2.65171, 39.57119), {
        "2026-08-12": ("17:38:05", "18:31:06", "18:31:54", "18:32:42", None, "18:49:23", None),
        "2027-08-02": ("07:49:46", None, "08:58:48", None, "10:13:18", None, 0.90),
        "2028-01-26": ("15:41:23", "16:54:57", "16:57:33", "17:00:10", None, "17:01:35", None)}),
    "A Coruña": ((-8.39108, 43.37007), {
        "2026-08-12": ("17:30:58", "18:27:41", "18:28:20", "18:28:59", "19:22:01", None, None),
        "2027-08-02": ("07:46:06", None, "08:48:06", None, "09:55:10", None, 0.78),
        "2028-01-26": ("15:32:16", None, "16:52:31", None, None, "17:36:32", 0.78)}),
}
PHASES = ("c1", "c2", "max", "c3", "c4")
CONTACT_S = 8
DURATION_S = 6
MAGNITUDE = 0.006
SUNSET_S = 30
NEAR_SUNSET_S = 60  # a contact this close to the sunset may be seen by one and not the other
KM_PER_DEG = 111.2


def toward(a, b, km):
    """The point `km` from a (lat, lon) along the line to b (a flat step: km ≪ the distance)."""
    dy = b[0] - a[0]
    dx = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    d = math.hypot(dx, dy) * KM_PER_DEG
    return a[0] + dy * km / d, a[1] + (b[1] - a[1]) * km / d


@unittest.skipUnless(DATA.exists(), "sites/es/data/eclipses.json is not built")
class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = json.loads(DATA.read_text())
        cls.el = {e["id"]: {**e["elements"], "dt_s": e["dt_s"], "id": e["id"]} for e in doc["eclipses"]}

    def test_nasa_greatest_eclipse(self):
        for eid, (ut, lat, lon, dur) in GREATEST.items():
            with self.subTest(eid):
                o = B.local(self.el[eid], lat, lon)
                h, m, s = ut.split(":")
                self.assertLess(abs(o["max"] - (int(h) * 3600 + int(m) * 60 + float(s))), 1)
                self.assertLess(abs(o["c3"] - o["c2"] - dur), 1)

    def test_nasa_path_limits(self):
        for eid, north, south in LIMITS:
            with self.subTest(eid):
                e = self.el[eid]
                for edge, other in ((north, south), (south, north)):
                    self.assertTrue(B.central(e, *toward(edge, other, 10)))
                    self.assertFalse(B.central(e, *toward(edge, other, -10)))

    def test_five_cities_against_ign(self):
        for city, ((lon, lat), rows) in CITIES.items():
            for eid, (*times, sunset, mag) in rows.items():
                with self.subTest(f"{city} {eid}"):
                    ign = dict(zip(PHASES, (None if v is None else hms(v) for v in times)))
                    o = B.local(self.el[eid], lat, lon)
                    for k in PHASES:
                        seen = o[k] is not None and (o["set"] is None or o[k] < o["set"])
                        by_sunset = o["set"] is not None and o[k] is not None and abs(o[k] - o["set"]) < NEAR_SUNSET_S
                        if not by_sunset:
                            self.assertEqual(seen, ign[k] is not None, k)
                        if seen and ign[k] is not None:
                            self.assertLess(abs(o[k] - ign[k]), CONTACT_S, k)
                    if ign["c2"] is not None and ign["c3"] is not None:
                        self.assertLess(abs(o["dur"] - (ign["c3"] - ign["c2"])), DURATION_S)
                    if sunset is not None:
                        self.assertLess(abs(o["set"] - hms(sunset)), SUNSET_S)
                    if mag is not None:  # a central row's magnitude is IGN's diameter ratio: not compared
                        self.assertLess(abs(o["mag"] - mag), MAGNITUDE + 0.005)  # IGN prints two decimals

    def test_coruna_2026_ends_just_before_the_sunset(self):
        # The last contact comes about twenty minutes before the Sun sets: both IGN and the engine give it.
        e = self.el["2026-08-12"]
        o = B.local(e, 43.37007, -8.39108)
        self.assertIsNone(o["set"])
        sunset = B.sun_set(e, 43.37007, -8.39108, o["c4"], o["c4"] + 3600)
        self.assertTrue(15 * 60 < sunset - o["c4"] < 25 * 60, sunset - o["c4"])

    def test_obscuration(self):
        self.assertEqual(B.obscuration(1.0, 0.53, -0.01), 0.0)  # discs apart: magnitude 0
        self.assertEqual(B.obscuration(0.0, 0.54, -0.01), 1.0)  # total: the Moon covers the Sun
        l1, l2 = 0.56, 0.008  # annular, centred: the share is the diameter ratio squared
        ratio = (l1 - l2) / (l1 + l2)
        self.assertAlmostEqual(B.obscuration(0.0, l1, l2), ratio ** 2)
        # Madrid 2027: IGN's text says «oscurecimiento del 85 %»; the overlap of the discs gives 86 %.
        o = B.local(self.el["2027-08-02"], 40.4084, -3.68761)
        self.assertLess(abs(o["obs"] - 0.85), 0.02)

    def test_no_eclipse_far_away(self):
        self.assertIsNone(B.local(self.el["2027-08-02"], -60.0, -150.0))


if __name__ == "__main__":
    unittest.main()
