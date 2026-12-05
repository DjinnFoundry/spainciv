"""«Casas vacías» and «Casas de poco uso» (pipeline/build/spain_casas.py; DECISIONS E692-E694, A382): a listed
municipality's own share, the province's rest for the small ones, a municipality split after the census on its parent's
figure, the population-weighted hex, Spain's figure, the tooltip lines and check(). A tiny synthetic world."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
    "provinces": {"27": counts(1000, 373, 30, 50, 50), "32": counts(1000, 437, 30, 50, 50)},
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
            self.assertIn("más de 1000 habitantes", lens["description"]["es"])
            self.assertIn("ponderada por población", lens["description"]["es"])
            self.assertIn("22/11/2024", lens["description"]["es"])
        vacias = self.by_id[C.VACIAS]["description"]
        self.assertIn("anómalas", vacias["es"])
        self.assertIn("provincias de Lugo y Ourense (37,3 % y 43,7 % en esta tabla)", vacias["es"])  # from the table
        self.assertIn("provinces of Lugo and Ourense «anómalas», anomalous (37.3% and 43.7% in this table)", vacias["en"])
        self.assertIn("La vivienda vacía en España", vacias["es"])
        self.assertNotIn("Galicia", vacias["es"])  # the source names no cause
        self.assertNotIn("anómalas", self.by_id[C.SEMANAS]["description"]["es"])
        self.assertNotIn("segundas residencias", self.by_id[C.SEMANAS]["description"]["es"])
        for lens in self.lenses:
            self.assertNotIn("mediano", lens["description"]["es"])
            self.assertTrue(lens["heading"]["es"].endswith(" · censo 2021 (luz de 2020)"), lens["heading"])
            self.assertTrue(lens["heading"]["en"].endswith(" · 2021 census (2020 electricity)"), lens["heading"])
        self.assertIn("ruinas", self.by_id[C.VACIAS]["note"]["es"])

    def test_lines_and_labels(self):
        names = self.places["names"]
        es = [n["es"] if isinstance(n, dict) else n for n in names]
        en = [n["en"] if isinstance(n, dict) else n for n in names]
        self.assertEqual(es, [
            "Soria: 10 % vacías, 20 % de poco uso",
            "Galdakao (con Usansolo, como en 2021): 4 % vacías, 12 % de poco uso",
            "Municipios de menos de 1000 hab. de la provincia de Soria, juntos (el INE no los da por separado): 40 % "
            "vacías, 30 % de poco uso"])
        self.assertEqual(en[1], "Galdakao (with Usansolo, as in 2021): 4% empty, 12% little used")
        self.assertEqual(en[2], "Municipalities under 1,000 inhabitants in the province of Soria, together (INE does "
                                "not give them one by one): 40% empty, 30% little used")
        # hex 1: the rest (30 residents) before Soria (10); hex 2: Galdakao once; water: none
        self.assertEqual(self.places["labels"], [[0], [2, 0], [1], None])

    def test_a_split_from_a_pooled_municipality_stays_in_the_rest(self):
        split = {"code": "42900", "kind": "split", "from": ["42001"], "effective": "2024-01-01"}
        lenses, places = C.lenses(GEOIDS + ["42900"], WEIGHTS + [[(5, 10.0)]], NAMES, DATA, [SPLIT, split])
        self.assertEqual(lenses[0]["values"][-1], 0.4)  # the rest of Soria
        self.assertEqual(places["labels"][-1], [2])

    def test_an_undated_split_after_the_census_is_followed(self):
        for when in ({"between_dates": ["2021-01-01", "2022-01-01"]}, {"between_censuses": [2021, 2031]}):
            split = {"code": "48916", "kind": "split", "from": ["48036"], "effective": None, **when}
            lenses, _ = built([split, OLD])
            self.assertEqual(lenses[0]["values"][2], 0.04, when)  # Usansolo on Galdakao's figure

    def test_an_undated_change_after_the_census_fails(self):
        for when in ({"between_dates": ["2020-06-01", "2021-06-01"]}, {"between_censuses": [2011, 2031]}):
            with self.subTest(when=when), self.assertRaises(RuntimeError):
                built([SPLIT, {"code": "42001", "kind": "absorbed", "into": ["42173"], "effective": None, **when}])

    def test_an_undated_change_before_the_census_is_ignored(self):
        for when in ({"between_dates": ["2020-01-01", "2021-01-01"]}, {"between_censuses": [2011, 2021]}):
            event = {"code": "42001", "kind": "absorbed", "into": ["42173"], "effective": None, **when}
            self.assertFalse(C.after_census(event), when)
            built([SPLIT, event])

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

    def test_a_national_that_is_not_the_interims_fails_on_the_countrys_own_map(self):
        lenses, places = self.good()
        lenses[1]["national"] = 0.5
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web, interim = Path(d) / "web", Path(d) / "interim"
            web.mkdir()
            interim.mkdir()
            (interim / f"{C.SOURCE}.json").write_text("{}")
            (web / "lenses.json").write_text(json.dumps({"lenses": lenses}))
            (web / f"{C.FILE}.json").write_text(json.dumps(places))
            with mock.patch.object(C, "store_web_dir", return_value=web), \
                    mock.patch.object(C, "interim_dir", return_value=interim), \
                    mock.patch.object(C, "load_interim", return_value=DATA):
                out = C.check(web)
        self.assertEqual([m for lv, m in out if lv == "FAIL"],
                         [f"empty homes lenses: {C.SEMANAS}: national 0.5 is not the interim's Spain"], out)

    def test_another_map_dir_skips_the_national_check(self):
        lenses, places = self.good()
        lenses[1]["national"] = 0.5
        out = self.run_check(lenses, places)
        self.assertEqual([lv for lv, _ in out], ["PASS"], out)


WEB = Path(__file__).resolve().parent.parent / "sites" / "es" / "data"


@unittest.skipUnless((WEB / "lenses.json").exists(), "Spain's site is not built")
class BuiltTest(unittest.TestCase):
    def test_both_lenses_go_right_after_homeownership(self):
        ids = [l["id"] for l in json.loads((WEB / "lenses.json").read_text(encoding="utf-8"))["lenses"]]
        at = ids.index(C.AFTER)
        self.assertEqual(ids[at:at + 3], [C.AFTER, C.VACIAS, C.SEMANAS])

    def test_the_likeness_takes_ines_province_shares(self):
        doc = json.loads((WEB / "parecidos.json").read_text(encoding="utf-8"))
        lens = next(l for l in doc["lenses"] if l["id"] == C.SEMANAS)
        self.assertEqual(lens["basis"], "published")
        out = {x["id"]: x["rule"] for x in doc["left_out"]}
        self.assertEqual(out.get(C.VACIAS), "declared")


if __name__ == "__main__":
    unittest.main()
