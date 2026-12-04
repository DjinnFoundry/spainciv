"""«Casas vacías» and «Casas de pocas semanas» (pipeline/build/spain_casas.py; DECISIONS E692-E694, A382): a listed
municipality's own share, the province's rest for the small ones, a municipality split after the census on its parent's
figure, the population-weighted hex, Spain's figure, the tooltip lines and check(). A tiny synthetic world."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_casas as C

KWH = [0] * 11


def counts(total, vacias, bajo, e1, e2, median=2000) -> dict:
    kwh = [total - vacias - bajo - e1 - e2] + KWH[1:]
    return {"total": total, "vacias": vacias, "bajo": bajo, "esporadico_251_500": e1, "esporadico_501_750": e2,
            "kwh": kwh, "mediana_kwh": median}


# Province 42 (Soria): 42173 listed, 42001 and 42002 in the rest. Province 48 (Bizkaia): 48036 Galdakao listed, 48916
# Usansolo split from it after the census.
DATA = {
    "updated": "2024-11-22", "reference": "2021-01-01", "consumption_year": 2020,
    "spain": counts(1000, 144, 30, 50, 50),
    "municipalities": {"42173": {"name": "Soria", **counts(100, 10, 5, 10, 5, 1590)},
                       "48036": {"name": "Galdakao", **counts(200, 8, 4, 10, 10, 1803)}},
    "rest_of_province": {"42": counts(50, 20, 5, 5, 5, 1078)},
}
SPLIT = {"code": "48916", "kind": "split", "from": ["48036"], "effective": "2023-12-22"}
OLD = {"code": "01012", "kind": "absorbed", "into": ["01043"], "effective": None}
GEOIDS = ["42173", "42001", "42002", "48036", "48916"]
NAMES = {"42173": "Soria", "48036": "Galdakao", "48916": "Usansolo"}
# Hex 0: Soria alone. Hex 1: 42001 (30 residents) and Soria (10). Hex 2: Galdakao and Usansolo. Hex 3: water.
WEIGHTS = [[(0, 100.0)], [(1, 30.0), (0, 10.0)], [(3, 50.0), (4, 50.0)], []]


def built(events=(SPLIT, OLD)):
    return C.lenses(GEOIDS, WEIGHTS, NAMES, DATA, list(events))


class LensTest(unittest.TestCase):
    def setUp(self):
        self.lenses, self.places = built()
        self.by_id = {l["id"]: l for l in self.lenses}

    def test_listed_rest_and_split(self):
        v = self.by_id[C.VACIAS]["values"]
        self.assertEqual(v[0], 0.1)  # Soria's own 10 of 100
        # hex 1: the rest of Soria (20 of 50 = 0.4) for 42001 weighted 30, Soria 0.1 weighted 10
        self.assertEqual(v[1], round((0.4 * 30 + 0.1 * 10) / 40, 4))
        self.assertEqual(v[2], 0.04)  # Usansolo takes Galdakao's 8 of 200
        self.assertIsNone(v[3])
        s = self.by_id[C.SEMANAS]["values"]
        self.assertEqual(s[0], 0.2)  # (5 + 10 + 5) / 100

    def test_national_is_spain_and_units_list_only_the_listed(self):
        self.assertEqual(self.by_id[C.VACIAS]["national"], 0.144)
        self.assertEqual(self.by_id[C.SEMANAS]["national"], 0.13)
        self.assertEqual(self.by_id[C.VACIAS]["national_basis"], "source")
        self.assertEqual(self.by_id[C.VACIAS]["units"]["values"], {"42173": 0.1, "48036": 0.04})
        self.assertEqual(self.by_id[C.SEMANAS]["units"]["level"], "municipality")

    def test_look(self):
        for lens in self.lenses:
            self.assertEqual((lens["group"], lens["format"], lens["higher_is"], lens["places_from"]),
                             (C.GROUP, "pct", "neutral", C.FILE))
            self.assertIn("2020", lens["description"]["es"])
            self.assertIn("1.000", lens["description"]["es"])
            self.assertIn("ponderada por población", lens["description"]["es"])
            self.assertIn("22/11/2024", lens["description"]["es"])
        self.assertIn("anómalas", self.by_id[C.VACIAS]["description"]["es"])
        self.assertNotIn("anómalas", self.by_id[C.SEMANAS]["description"]["es"])
        self.assertIn("ruinas", self.by_id[C.VACIAS]["note"]["es"])

    def test_lines_and_labels(self):
        names = self.places["names"]
        es = [n["es"] if isinstance(n, dict) else n for n in names]
        en = [n["en"] if isinstance(n, dict) else n for n in names]
        self.assertEqual(es, [
            "Soria: 10 % vacías, 20 % de pocas semanas; consumo mediano 1590 kWh al año",
            "Galdakao (con Usansolo, como en 2021): 4 % vacías, 12 % de pocas semanas; consumo mediano 1803 kWh al año",
            "Municipios de menos de 1.000 hab. de Soria, juntos: 40 % vacías, 30 % de pocas semanas; consumo mediano "
            "1078 kWh al año"])
        self.assertEqual(en[1], "Galdakao (with Usansolo, as in 2021): 4% empty, 12% used a few weeks; median use "
                                "1,803 kWh a year")
        self.assertTrue(en[2].startswith("Municipalities under 1,000 inhabitants in Soria, together: 40% empty"))
        # hex 1: the rest (30 residents) before Soria (10); hex 2: Galdakao once; water: none
        self.assertEqual(self.places["labels"], [[0], [2, 0], [1], None])

    def test_a_split_from_a_pooled_municipality_stays_in_the_rest(self):
        split = {"code": "42900", "kind": "split", "from": ["42001"], "effective": "2024-01-01"}
        lenses, places = C.lenses(GEOIDS + ["42900"], WEIGHTS + [[(5, 10.0)]], NAMES, DATA, [SPLIT, split])
        self.assertEqual(lenses[0]["values"][-1], 0.4)  # the rest of Soria
        self.assertEqual(places["labels"][-1], [2])

    def test_another_change_after_the_census_fails(self):
        with self.assertRaises(RuntimeError):
            built([SPLIT, {"code": "42001", "kind": "absorbed", "into": ["42173"], "effective": "2022-01-01"}])

    def test_an_orphan_municipality_fails(self):
        with self.assertRaises(RuntimeError):
            C.lenses(GEOIDS + ["15030"], WEIGHTS, NAMES, DATA, [SPLIT])

    def test_without_the_split_event_usansolo_is_an_orphan(self):
        with self.assertRaises(RuntimeError):  # province 48 has no rest in DATA
            built([OLD])


class CheckTest(unittest.TestCase):
    def run_check(self, lenses, places) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            (web / "lenses.json").write_text(json.dumps({"lenses": lenses}))
            if places is not None:
                (web / f"{C.FILE}.json").write_text(json.dumps(places))
            return C.check(web)

    def good(self):
        lenses, places = built()
        return json.loads(json.dumps(lenses)), json.loads(json.dumps(places))

    def test_the_built_lenses_pass(self):
        out = self.run_check(*self.good())
        self.assertEqual([lv for lv, _ in out], ["PASS"], out)

    def test_a_value_out_of_range_fails(self):
        lenses, places = self.good()
        lenses[0]["values"][0] = 1.2
        out = self.run_check(lenses, places)
        self.assertTrue(any(lv == "FAIL" and "outside [0, 1]" in m for lv, m in out), out)

    def test_wrong_label_length_fails(self):
        lenses, places = self.good()
        places["labels"].append(None)
        out = self.run_check(lenses, places)
        self.assertTrue(any(lv == "FAIL" and "labels for" in m for lv, m in out), out)

    def test_a_label_outside_the_names_fails(self):
        lenses, places = self.good()
        places["labels"][0] = [7]
        out = self.run_check(lenses, places)
        self.assertTrue(any(lv == "FAIL" and "outside its" in m for lv, m in out), out)

    def test_a_missing_lens_fails(self):
        lenses, places = self.good()
        out = self.run_check(lenses[:1], places)
        self.assertEqual(out[0][0], "FAIL")


if __name__ == "__main__":
    unittest.main()
