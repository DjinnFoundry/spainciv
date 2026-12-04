"""The Camino tab's «Andar en agosto» data (pipeline/build/spain_peregrino.py; DECISIONS E525-E527): fountains on a
stage's line, the towns on the federation's km, the August heat by stretch, the build's check, and Spain's built
peregrino.json."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_peregrino as P
from pipeline.core.paths import ROOT
from pipeline.sources.es import caminos_santiago as CS

DATA = ROOT / "sites" / "es" / "data"
LAT = 42.5
LINE = [[-3.0, LAT], [-2.95, LAT], [-2.9, LAT]]  # about 8.2 km due east
DLAT_M = 1 / 110570  # a metre north, in degrees


class FountainsTest(unittest.TestCase):
    def test_on_beside_and_too_far(self):
        on, beside, far = [-2.95, LAT, "node", 1], [-2.95, LAT + 200 * DLAT_M, "node", 2], [-2.95, LAT + 300 * DLAT_M, "node", 3]
        got = P.fountains_on(LINE, [far, beside, on], km=8.2)
        self.assertEqual([p[3] for _, p in got], [1, 2])  # sorted by km, then position
        self.assertEqual([k for k, _ in got], [4.1, 4.1])

    def test_km_are_a_fraction_of_the_line_times_the_stage_s_km(self):
        quarter = [-2.975, LAT, "node", 1]
        self.assertEqual(P.fountains_on(LINE, [quarter], km=10.0), [(2.5, quarter)])
        self.assertEqual(P.fountains_on(LINE, [[-3.0, LAT], [-2.9, LAT]], km=20.0)[-1][0], 20.0)

    def test_a_retraced_stage_uses_its_untangled_line(self):
        # The line runs east and back west over itself; the previous stage ended at its east end: the untangled line
        # runs from there back west, so a fountain at the west end is at the stage's last km.
        tangled = [[-3.0, LAT], [-2.9, LAT], [-2.95, LAT]]
        line = CS.untangled(tangled, (-2.9, LAT))
        self.assertEqual(line[0], [-2.9, LAT])
        west = [-3.0, LAT, "node", 1]
        self.assertEqual(P.fountains_on(line, [west], km=8.2), [(8.2, west)])


class TownsTest(unittest.TestCase):
    FIRST = {"id": "ES01a01a", "to": "Roncesvalles", "km": 24.39,
             "towns": [["Saint Jean Pied-de-Port", 784.32, 5.09], ["Honto", 779.32, 3.86],
                       ["Orisson (Uhart - Cize)", 775.32, 15.45], ["Roncesvalles", 760.32, 2.72]]}
    MIDDLE = {"id": "ES01a02a", "to": "Zubiri", "km": 11.75,
              "towns": [["Burguete", 757.32, 3.83], ["Espinal", 753.32, 5.19], ["Zubiri", 749.0, 0.74]]}
    # Stages 9 and 10 of the FEAACS tables as published (read on 2026-12-03): the leading figures of stage 10 add up to
    # 25.64 km for a 22.24 km stage, while its Santiago column gives the stage's km exactly.
    NINE = [["Santo Domingo de la Calzada", 571.23, 6.9]]
    TEN = {"id": "ES01c10a", "to": "Belorado", "km": 22.24,
           "towns": [["Grañon", 564.33, 4.04], ["Redecilla del Camino", 560.29, 1.72], ["Castildelgado", 558.57, 4.28],
                     ["Viloria de Rioja", 557.24, 3.4], ["Villamayor del Rio", 554.29, 5.3], ["Belorado", 548.99, 4.8]]}
    # Stage 22 (Astorga-Rabanal): the leading chain counts the Castrillo de los Polvazares variant on top of Murias's
    # figure, which already runs to Santa Catalina.
    TWENTY_ONE = [["Astorga", 263.19, 2.07]]
    TWENTY_TWO = {"id": "ES01c22a", "to": "Rabanal del Camino", "km": 19.64,
                  "towns": [["Valdeviejas", 261.12, 2.11], ["Murias de Rechivaldo", 259.01, 4.51],
                            ["Castrillo de los Polvazares", 257.2, 2.7], ["Santa Catalina de Somoza", 254.5, 4.08],
                            ["El Ganso", 250.42, 6.87], ["Rabanal del Camino", 243.55, 5.74]]}

    def test_the_first_stage_starts_at_its_first_row(self):
        got = P.town_positions(self.FIRST, None)
        self.assertEqual(got["towns"], [{"name": "Honto", "km": 5.09}, {"name": "Orisson (Uhart - Cize)", "km": 8.95},
                                        {"name": "Roncesvalles", "km": 24.39}])
        self.assertEqual((got["towns_from"], got["chain_km"], got["scale"], got["scaled"]), ("next", 24.4, 1.0, False))

    def test_a_middle_stage_starts_with_the_previous_page_s_last_row(self):
        got = P.town_positions(self.MIDDLE, self.FIRST["towns"])
        self.assertEqual(got["chain_km"], round(2.72 + 3.83 + 5.19, 2))
        self.assertEqual(got["towns"][0], {"name": "Burguete", "km": 2.72})
        self.assertEqual(got["towns"][-1], {"name": "Zubiri", "km": 11.75})

    def test_the_santiago_column_wins_where_it_matches_the_stage(self):
        got = P.town_positions(self.TEN, self.NINE)
        self.assertEqual(got["towns_from"], "santiago")
        self.assertEqual(got["scale"], 1.0)
        self.assertEqual({t["name"]: t["km"] for t in got["towns"]}["Castildelgado"], 12.66)
        got = P.town_positions(self.TWENTY_TWO, self.TWENTY_ONE)
        towns = {t["name"]: t["km"] for t in got["towns"]}
        self.assertEqual((got["towns_from"], towns["Santa Catalina de Somoza"], towns["Murias de Rechivaldo"]),
                         ("santiago", 8.69, 4.18))

    def test_a_chain_near_but_not_at_the_stage_km_is_scaled(self):
        got = P.town_positions({**self.MIDDLE, "km": 12.0}, self.FIRST["towns"])
        chain = 2.72 + 3.83 + 5.19
        self.assertEqual(got["scale"], round(12.0 / chain, 4))
        self.assertTrue(got["scaled"])
        self.assertEqual(got["towns"][0], {"name": "Burguete", "km": round(2.72 * 12.0 / chain, 2)})

    def test_the_last_town_takes_the_stage_s_name(self):
        stage = {**self.MIDDLE, "to": "Zubiri (Esteribar)"}
        self.assertEqual(P.town_positions(stage, self.FIRST["towns"])["towns"][-1]["name"], "Zubiri (Esteribar)")

    def test_a_chain_far_from_the_stage_km_stops_the_build(self):
        with self.assertRaisesRegex(RuntimeError, "ES01a02a: .*scale 1.70"):
            P.town_positions({**self.MIDDLE, "km": 20.0}, self.FIRST["towns"])


class SpellingTest(unittest.TestCase):
    MUNICIPALITIES = [{"name": "Grañón", "centre": [-3.03, 42.45]}, {"name": "Montán", "centre": [-0.56, 40.05]},
                      {"name": "Linares", "centre": [-3.0, 42.5]}]

    def test_typos_spaces_and_accents(self):
        at = [-3.03, 42.45]
        self.assertEqual(P.spelling("Villamayor de  Mojardin", at, []), "Villamayor de Monjardín")
        self.assertEqual(P.spelling("Abadía de  Santa María de Benevivede", at, []), "Abadía de Santa María de Benevívere")
        self.assertEqual(P.spelling("Grañon", at, self.MUNICIPALITIES), "Grañón")

    def test_only_a_near_municipality_and_never_a_different_letter(self):
        self.assertEqual(P.spelling("Montan", [-7.2, 42.7], self.MUNICIPALITIES), "Montan")  # Montán is in Castellón
        self.assertEqual(P.spelling("Liñares", [-3.0, 42.5], self.MUNICIPALITIES), "Liñares")  # ñ is not n


class HeatTest(unittest.TestCase):
    TEMPS = {5: (11.0, 27.0, "grid"), 6: (12.0, 29.0, "province")}

    @staticmethod
    def cell_of(lon, lat):
        return -1 if lon < -2.96 else 5 if lon < -2.92 else 6  # the west end abroad

    def test_runs_cover_the_stage_and_abroad_takes_the_first_spanish_hex(self):
        got = P.heat_runs(LINE, 8.2, self.cell_of, self.TEMPS.get)
        self.assertEqual([r["cell"] for r in got], [5, 6])
        self.assertEqual(got[0], {"km": 0.0, "cell": 5, "tmin": 11.0, "tmax": 27.0, "from": "grid"})
        self.assertEqual(got[1]["from"], "province")
        self.assertTrue(0 < got[1]["km"] < 8.2)

    def test_a_stage_with_no_spanish_hex_stops(self):
        with self.assertRaises(RuntimeError):
            P.heat_runs(LINE, 8.2, lambda lon, lat: -1, self.TEMPS.get)


def stage(n: int) -> dict:
    return {"n": n, "id": f"S{n:02d}", "from": f"T{n - 1}", "to": f"T{n}", "km": 20.0, "at": [-3.0, 42.5],
            "towns": [{"name": "A", "km": 5.0}, {"name": f"T{n}", "km": 20.0}], "chain_km": 20.0,
            "scale": 1.03 if n == 2 else 1.0, "scaled": n == 2,
            "fountains": [{"km": 1.0, "x": 10.0, "y": 10.0}, {"km": 19.0, "x": 11.0, "y": 10.0}],
            "heat": [{"km": 0.0, "cell": 1, "tmin": 11.0, "tmax": 27.0, "from": "grid"},
                     {"km": 10.0, "cell": 2, "tmin": 12.0, "tmax": 28.0, "from": "grid"}],
            "track": [[10.0 + k / 10, 10.0] for k in range(41)]}


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "world.json").write_text(json.dumps({"width": 100, "height": 100, "country": {"id": "es"}}))
        self.doc = {"version": 1, "stages": [stage(n) for n in range(1, 34)]}
        (self.dir / "camino.json").write_text(json.dumps({"stages": [{"id": s["id"]} for s in self.doc["stages"]]}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, doc=None):
        (self.dir / P.FILE).write_text(json.dumps(doc or self.doc))
        return P.check(self.dir)

    def test_pass_with_its_notes(self):
        got = self.run_check()
        self.assertEqual([r[0] for r in got], ["NOTE", "NOTE", "PASS"])
        self.assertIn("stages 2 (1.030)", got[0][1])
        self.assertIn("18.0 km in stage", got[1][1])

    def test_fails(self):
        cases = {
            "stages, not 33": lambda d: d["stages"].pop(),
            "ids differ": lambda d: d["stages"][0].update(id="X"),
            "a fountain at km 21.0": lambda d: d["stages"][0]["fountains"].append({"km": 21.0, "x": 1, "y": 1}),
            "outside the world box": lambda d: d["stages"][0]["fountains"][0].update(x=101),
            "a town outside": lambda d: d["stages"][0]["towns"].insert(0, {"name": "B", "km": -1}),
            "towns not increasing": lambda d: d["stages"][0]["towns"].insert(1, {"name": "B", "km": 4.0}),
            "the last town is not": lambda d: d["stages"][0]["towns"][-1].update(km=19.0),
            "do not cover": lambda d: d["stages"][0]["heat"][0].update(km=1.0),
            "tmin ≥ tmax": lambda d: d["stages"][0]["heat"][0].update(tmin=30.0),
            "a track of 40 points": lambda d: d["stages"][0]["track"].pop(),
            "a track point outside": lambda d: d["stages"][0]["track"][3].__setitem__(1, -1),
        }
        for text, change in cases.items():
            doc = copy.deepcopy(self.doc)
            change(doc)
            got = self.run_check(doc)
            self.assertTrue(any(k == "FAIL" and text in m for k, m in got), (text, got))

    def test_missing_on_spain_is_a_note(self):
        self.assertEqual(P.check(self.dir), [("NOTE", f"{P.FILE}: missing (the Camino tab's August walk is off)")])
        (self.dir / "world.json").write_text(json.dumps({"country": {"id": "us"}}))
        self.assertEqual(P.check(self.dir), [])


class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / P.FILE).read_text(encoding="utf-8"))
        cls.camino = json.loads((DATA / "camino.json").read_text(encoding="utf-8"))

    def test_the_check_passes(self):
        self.assertIn("PASS", [k for k, _ in P.check(DATA)])

    def test_stages_are_camino_json_s(self):
        got = [(s["id"], s["from"], s["to"], s["km"]) for s in self.doc["stages"]]
        self.assertEqual(got, [(s["id"], s["from"], s["to"], s["km"]) for s in self.camino["stages"]])

    def test_the_dry_stretch_of_tierra_de_campos(self):
        # Out of Carrión de los Condes, as far as Calzadilla de la Cueza: no mapped fountain for about 16 km.
        s = self.doc["stages"][15]
        self.assertEqual(s["from"], "Carrión de los Condes")
        self.assertIn("Calzadilla de la Cueza", [t["name"] for t in s["towns"]])
        gap = max(b - a for a, b in zip([0, *(f["km"] for f in s["fountains"])], [*(f["km"] for f in s["fountains"]), s["km"]]))
        self.assertGreater(gap, 15)

    def test_the_credits_and_the_vintage_in_both_languages(self):
        en = json.loads((DATA / "peregrino.en.json").read_text(encoding="utf-8"))
        self.assertEqual(self.doc["attribution"]["openstreetmap"], "© colaboradores de OpenStreetMap (ODbL)")
        self.assertEqual(en["attribution"]["openstreetmap"], "© OpenStreetMap contributors (ODbL)")
        self.assertRegex(self.doc["osm_vintage"], r"^OpenStreetMap, descargado el \d+ de [a-z]+ de \d{4}$")
        self.assertRegex(en["osm_vintage"], r"^OpenStreetMap, retrieved \d+ [A-Z][a-z]+ \d{4}$")

    def test_towns_sit_where_the_federation_s_tables_put_them(self):
        towns = {(s["n"], t["name"]): t["km"] for s in self.doc["stages"] for t in s["towns"]}
        self.assertEqual(towns[(10, "Castildelgado")], 12.66)
        self.assertEqual(towns[(22, "Santa Catalina de Somoza")], 8.69)
        self.assertEqual([s["n"] for s in self.doc["stages"] if s["scaled"]], [2, 26])
        self.assertIn((6, "Villamayor de Monjardín"), towns)

    def test_august_heat_is_in_a_plausible_range(self):
        heat = [h for s in self.doc["stages"] for h in s["heat"]]
        self.assertTrue(all(20 <= h["tmax"] <= 33 and 8 <= h["tmin"] <= 18 for h in heat))


if __name__ == "__main__":
    unittest.main()
