"""«Paraguas sí o no» (pipeline/build/spain_paraguas.py; DECISIONS A110, E323-E326): the hex value from the grid's
monthly wet days, the stations, the gap the description quotes, check(), and Spain's built lens when present."""

import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_paraguas as P
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import pick

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "sites" / "es" / "data"
GRID = HexGrid(25.0, 12, 9)


class Flat:
    """lon/lat are map km already."""

    def __call__(self, lon, lat):
        return lon, lat

    def occluded(self, lon, lat):
        return False


def centre(c):
    return GRID.center(*GRID.col_row(c))


def owner():
    o = [0] * GRID.size
    for c in (0, 1, 2):
        o[c] = -1  # sea
    return o


def months(total):
    """Twelve monthly means adding up to `total`, one decimal each."""
    m = [round(total / 12, 1)] * 11
    return m + [round(total - sum(m), 1)]


def regions(points):
    """One region with a grid point per (x, y, wet months)."""
    return {"ibeb": {"lon": [p[0] for p in points], "lat": [p[1] for p in points], "spacing_km": 5.5,
                     "wet": [p[2] for p in points]}}


class AnnualTest(unittest.TestCase):
    def test_the_sum_of_the_months_rounded_half_up(self):
        self.assertEqual(P.annual([10.0] * 11 + [12.5]), 123)  # 122.5 → 123, not Python's 122
        self.assertEqual(P.annual([10.1] * 12), 121)  # 121.2, whatever the binary sum
        self.assertEqual(P.annual([0.0] * 12), 0)
        self.assertIsNone(P.annual([10.0] * 11 + [None]))
        self.assertIsNone(P.annual([10.0] * 11))


class HexDaysTest(unittest.TestCase):
    def test_a_hex_sums_the_mean_of_its_points_by_month(self):
        x, y = centre(20)
        reg = regions([(x - 3, y, [10.0] * 12), (x + 3, y, [11.0] * 12)])
        values = P.hex_days(reg, Flat(), GRID, owner())
        self.assertEqual(values[20], 126)  # 10.5 a month
        self.assertIsNone(values[0])  # the sea
        self.assertIsNone(values[50])  # land with no point within a spacing

    def test_a_land_hex_without_points_takes_the_nearest_within_a_spacing(self):
        o = owner()
        o[31] = -1
        px, py = centre(31)
        reg = regions([(px, py, months(80))])
        reg["ibeb"]["spacing_km"] = 50.0
        self.assertEqual(P.hex_days(reg, Flat(), GRID, o)[30], 80)
        reg["ibeb"]["spacing_km"] = 5.5
        self.assertIsNone(P.hex_days(reg, Flat(), GRID, o)[30])

    def test_a_point_without_twelve_months_leaves_its_hex_null(self):
        x, y = centre(20)
        values = P.hex_days(regions([(x, y, [10.0] * 11 + [None])]), Flat(), GRID, owner())
        self.assertIsNone(values[20])


STATIONS = [
    {"name": "Uno", "province": "01", "lon": 0, "lat": 0, "wet": months(100.4)},
    {"name": "Dos", "province": "01", "lon": 0, "lat": 0, "wet": months(60.0)},
    {"name": "Sin dato", "province": "01", "lon": 0, "lat": 0, "wet": None},
]


def place(stations, cells):
    return [{**s, "lon": centre(c)[0], "lat": centre(c)[1]} for s, c in zip(stations, cells)]


class StationsTest(unittest.TestCase):
    def test_stations_take_their_hex_and_the_sum_of_their_months(self):
        rows = P.station_rows(place(STATIONS, [20, 40, 41]), Flat(), GRID, owner(), ["01"])
        self.assertEqual(rows, [{"cell": 20, "name": "Uno", "days": 100.4}, {"cell": 40, "name": "Dos", "days": 60.0}])

    def test_the_gap_is_hex_minus_station(self):
        values = [None] * GRID.size
        values[20], values[40] = 110, 59
        rows = [{"cell": 20, "name": "Uno", "days": 100.4}, {"cell": 40, "name": "Dos", "days": 60.0},
                {"cell": 50, "name": "Tres", "days": 70.0}]
        self.assertEqual(P.station_gap(values, rows), {
            "median": 4.3, "min": -1.0, "max": 9.6, "n": 2, "relative": 0.04,  # median of +9.6 % and −1.7 %
            "bands": [{"min": 60, "median": 4.3, "n": 2}], "pearson": None, "spearman": None})
        self.assertIsNone(P.station_gap([None] * GRID.size, rows))

    def test_the_gap_by_band_and_the_correlations(self):
        values = [None] * GRID.size
        rows = []
        for k, (hex_days, station) in enumerate([(40, 30.0), (60, 50.0), (80, 70.0), (100, 80.0), (150, 125.0)]):
            values[k] = hex_days
            rows.append({"cell": k, "name": str(k), "days": station})
        gap = P.station_gap(values, rows)
        # stations under 60: +10, +10; 60-119: +10, +20; 120 or more: +25
        self.assertEqual(gap["bands"], [{"min": 0, "median": 10.0, "n": 2}, {"min": 60, "median": 15.0, "n": 2},
                                        {"min": 120, "median": 25.0, "n": 1}])
        self.assertEqual(gap["spearman"], 1.0)
        self.assertEqual(gap["pearson"], 1.0)
        self.assertEqual(P.ranks([3, 1, 3, 2]), [3.5, 1, 3.5, 2])
        self.assertIsNone(P.correlation([1, 1, 1], [1, 2, 3]))
        d = pick(P.description(gap, 5), "es")
        self.assertIn("La diferencia crece donde más llueve: una mediana de 10,0 días en las estaciones con menos de "
                      "60, 15,0 en las de 60 a 119 y 25,0 en las de 120 o más.", d)
        self.assertIn("la correlación entre hexágono y estación es 1,00 (Pearson) y 1,00 por rangos (Spearman)", d)
        en = pick(P.description(gap, 5), "en")
        self.assertIn("a median of 10.0 days at the stations with under 60, 15.0 at those of 60 to 119 and 25.0 at "
                      "those of 120 or more.", en)


def toy_lens():
    o = owner()
    world = {"owner": o, "states": ["01"]}
    pts = [(centre(c)[0], centre(c)[1], months(130 if c == 20 else 50)) for c in range(GRID.size) if o[c] >= 0]
    stations = place(STATIONS, [20, 40, 41])
    return world, P.lenses(world, Flat(), GRID, {"regions": regions(pts)}, {"stations": stations})[0]


class LensTest(unittest.TestCase):
    def setUp(self):
        self.world, self.lens = toy_lens()

    def test_the_lens(self):
        l = self.lens
        self.assertEqual((l["id"], l["group"], l["format"], l["icon"], l["source"], l["also_sources"]),
                         ("paraguas", "land", "int", "l-rain", "aemet_rocio", ["omm_normales_es"]))
        self.assertEqual((l["values"][20], l["values"][40], l["values"][0]), (130, 50, None))
        self.assertEqual(l["national_basis"], "hexes")
        self.assertEqual(l["stations"][0], {"cell": 20, "name": "Uno", "days": 100.4})
        self.assertEqual([v["min"] for v in l["verdicts"]], [120, 60, 0])
        self.assertEqual(pick(l["verdicts"][0]["answer"], "es"), "sí")
        self.assertEqual(l["year_days"], 365.25)

    def test_the_description_quotes_the_gap_from_the_data(self):
        gap = self.lens["station_gap"]
        self.assertEqual((gap["median"], gap["min"], gap["max"], gap["n"]), (9.8, -10.0, 29.6, 2))
        es, en = pick(self.lens["description"], "es"), pick(self.lens["description"], "en")
        self.assertIn("una mediana de 9,8 días más que la estación (de -10,0 a 29,6)", es)
        self.assertIn("a median of 9.8 days more than the station (from -10.0 to 29.6)", en)
        self.assertIn("En proporción, una mediana de un 6 % más.", es)
        self.assertIn("Una explicación probable, que no hemos medido", es)
        self.assertNotIn("algún día de más", es)
        self.assertIn("«Uno de cada N días» es 365,25 ÷", es)
        self.assertIn("convención nuestra: sí desde 120 días (uno de cada tres días o más a menudo)", es)
        self.assertIn("según el día de 60 a 119", es)
        self.assertIn("Las 2 estaciones", es)

    def test_no_station_on_a_hex_with_a_value_fails(self):
        world = {"owner": owner(), "states": ["01"]}
        with self.assertRaisesRegex(ValueError, "no station"):
            P.lenses(world, Flat(), GRID, {"regions": regions([])}, {"stations": place(STATIONS, [20])})


class CheckTest(unittest.TestCase):
    def run_check(self, edit=None, country="es", explained=None):
        world, lens = toy_lens()
        lens = json.loads(json.dumps(lens))
        lens["description"] = lens["description"]["es"]
        if edit:
            edit(lens)
        with tempfile.TemporaryDirectory() as d, countries.using(country), \
                mock.patch.object(P, "EXPLAINED", explained or {}):
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": [lens]}))
            (Path(d) / "world.json").write_text(json.dumps({"owner": world["owner"]}))
            return P.check(d)

    def assertFails(self, lines, text):
        self.assertTrue(any(level == "FAIL" and text in msg for level, msg in lines), lines)

    def test_the_built_lens_passes(self):
        self.assertEqual([level for level, _ in self.run_check()], ["PASS"])

    def test_another_country_is_not_checked(self):
        self.assertEqual(self.run_check(country="us"), [])

    def test_without_the_lens_a_note(self):
        lines = self.run_check(lambda l: l.update(id="other"))
        self.assertEqual([level for level, _ in lines], ["NOTE"])

    def test_values_outside_a_year_fail(self):
        self.assertFails(self.run_check(lambda l: l["values"].__setitem__(20, 400)), "not whole days of a year")

    def test_too_few_hexes_with_a_value_fail(self):
        def edit(l):
            l["values"] = [v if c in (20, 40) else None for c, v in enumerate(l["values"])]
        self.assertFails(self.run_check(edit), "under 99%")

    def test_a_station_off_the_land_fails(self):
        self.assertFails(self.run_check(lambda l: l["stations"][0].update(cell=0)), "stations off the land: Uno")

    def test_a_gap_that_is_not_the_datas_fails(self):
        self.assertFails(self.run_check(lambda l: l["station_gap"].update(median=8.4)), "is not the values'")

    def test_a_description_without_the_median_fails(self):
        self.assertFails(self.run_check(lambda l: l.update(description="Días de lluvia.")), "does not quote the median")

    def test_a_station_far_from_its_hex_warns(self):
        def edit(l):
            l["stations"][0]["days"] = 50.0
            l["station_gap"] = P.station_gap(l["values"], l["stations"])
            l["description"] = l["description"].replace("9,8 días más", f"{l['station_gap']['median']:.1f} días más".replace(".", ","))
        lines = self.run_check(edit)
        self.assertIn(("WARN", "paraguas: stations more than 35 days from their hex: Uno (130 vs 50)"), lines)
        lines = self.run_check(edit, explained={"Uno": "a reason"})
        self.assertIn(("NOTE", "paraguas: Uno (130 vs 50), more than 35 days from its hex: a reason"), lines)
        self.assertFalse(any(level == "WARN" for level, _ in lines), lines)

    def test_an_explained_station_that_is_no_longer_far_fails(self):
        self.assertFails(self.run_check(explained={"Uno": "a reason"}), "Uno in EXPLAINED but not more than 35 days")


@unittest.skipUnless((WEB / "lenses.json").exists(), "Spain's data is not built")
class BuiltLensTest(unittest.TestCase):
    def test_spains_lens(self):
        lens = next((l for l in json.loads((WEB / "lenses.json").read_text())["lenses"] if l["id"] == "paraguas"), None)
        self.assertIsNotNone(lens, "paraguas is not in lenses.json")
        self.assertEqual(len(lens["stations"]), 83)
        days = [v for v in lens["values"] if v is not None]
        self.assertTrue(5 <= min(days) and max(days) <= 200, (min(days), max(days)))
        # The grid never counts fewer wet days than a station by more than a day (the least measured: −0.1 at Melilla)
        under = [(s["name"], lens["values"][s["cell"]], s["days"]) for s in lens["stations"]
                 if lens["values"][s["cell"]] is not None and lens["values"][s["cell"]] < s["days"] - 1]
        self.assertEqual(under, [])


if __name__ == "__main__":
    unittest.main()
