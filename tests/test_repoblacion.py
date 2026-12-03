"""«El monte que se replanta» (pipeline/build/spain_repoblacion.py, DECISIONS E576): hectares planted per 100 burnt by
province over the years MITECO's planting and EFFIS both cover; no row is no figure, never 0; Spain's figure is the
sums' ratio; the built lens and check()."""

import re
import unittest
from unittest import mock

from pipeline import countries
from pipeline.build import game_copy, lens_files
from pipeline.build import spain_repoblacion as M
from pipeline.build.lenses import compact_by_state
from pipeline.core.lang import pick
from pipeline.sources.es.repoblaciones import FIGURES

# Four provinces as world.json's states: Asturias (a row every year), Bizkaia (2024 without the split, no 2023 row),
# Toledo (no row in any year) and Melilla (nothing burnt, no row). Hexes 0-1 Asturias, 2 Bizkaia, 3 Toledo, 4 Melilla.
STATES = [{"fips": "33"}, {"fips": "48"}, {"fips": "45"}, {"fips": "52"}]
OWNER = [0, 0, 1, 2, 3, -1]
BURNT = {0: 600.0, 1: 400.0, 2: 10.0, 3: 50.0, 5: 999.0}  # hex 5 is sea: left out


def row(protective, productive, second=None, first=None, total=None):
    return {"protective_ha": protective, "productive_ha": productive, "farmland_ha": 7.0,
            "total_ha": total if total is not None else protective + productive + 7.0,
            "second_ha": second, "first_ha": first, "replacement_ha": 1.0}


REP = {
    "years": {y: {"replacement_ha": r} for y, r in (("2022", 5.0), ("2023", 6.0), ("2024", 7.0), ("2025", 100.0))},
    "provinces": {
        "2022": {"33": row(10, 20, 25, 5), "48": row(100, 200, 280, 20)},
        "2023": {"33": row(5, 5, 6, 4), "48": None, "45": {**dict.fromkeys(FIGURES), "replacement_ha": 3.0}},
        "2024": {"33": row(30, 30, 30, 30), "48": row(50, 50)},
        "2025": {"33": row(1000, 0, 0, 1000)},  # outside EFFIS: never counted
    },
}
EFFIS = {"years": [2016, 2024], "fires": [{"year": 2021, "area_ha": 1}, {"year": 2023, "area_ha": 1},
                                           {"year": 2025, "area_ha": 1}]}


class LensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.object(M, "burnt_cells", return_value=BURNT) as burnt:
            (cls.lens,) = M.lenses({"owner": OWNER, "states": STATES}, None, None, REP, EFFIS)
            cls.fire_years = sorted({f["year"] for f in burnt.call_args[0][0]})

    def test_years_are_the_overlap_of_both_sources(self):
        self.assertEqual(M.overlap(REP["years"], EFFIS["years"]), [2022, 2023, 2024])
        self.assertEqual(self.fire_years, [2023])  # only the fires of those years are drawn
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            M.overlap({"2016": {}, "2018": {}}, [2016, 2024])
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            M.overlap({"2030": {}}, [2016, 2024])

    def test_planted_per_100_burnt_by_province(self):
        values = self.lens["values"]
        # Asturias: 10+20 + 5+5 + 30+30 = 100 planted (farmland left out) over 1000 burnt: 10 per 100.
        self.assertEqual(values[:2], [10, 10])
        # Bizkaia: 300 + 100 over 10 burnt: 4000 per 100.
        self.assertEqual(values[2], 4000)
        self.assertEqual(values[3:], [None, None, None])  # Toledo had only marras; Melilla nothing; sea
        self.assertEqual((self.lens["values_by"], self.lens["labels_by"], self.lens["group"]), ("state", "state", "hazards"))
        self.assertEqual(self.lens["units"], {"level": "province", "values": {"33": 10, "48": 4000}})
        compact_by_state([self.lens], OWNER, len(STATES))
        self.assertEqual(self.lens["values"], [10, 4000, None, None])

    def test_ratio_precision(self):
        self.assertEqual((M.ratio(3, 10000), M.ratio(95, 1000), M.ratio(123.4, 1000), M.ratio(0, 50)),
                         (0.03, 9.5, 12, 0.0))

    def test_the_national_figure_is_the_sums_ratio(self):
        # (100 + 400) planted over 1060 burnt on Spanish land.
        self.assertEqual(self.lens["national"], M.ratio(500, 1060))
        self.assertEqual(self.lens["national_basis"], "source")
        self.assertIn("En España, 47 ha repobladas por cada 100 quemadas", self.lens["description"]["es"])

    def test_lines_name_the_missing_years_and_the_split(self):
        asturias, bizkaia, toledo, melilla = (pick(n, "es") for n in self.lens["names"])
        self.assertEqual(asturias, "Asturias: 100 ha repobladas (61 sobre monte que ya era bosque) y 1000 ha "
                                   "quemadas, 2022-2024")
        self.assertEqual(bizkaia, "Bizkaia: 400 ha repobladas (280 sobre monte que ya era bosque; sin desglose en 2024) "
                                  "y 10 ha quemadas, 2022-2024; sin fila en el anuario: 2023")
        self.assertEqual(toledo, "Toledo: sin fila en el anuario de 2022 a 2024; 50 ha quemadas")
        self.assertEqual(melilla, "Melilla: sin fila en el anuario de 2022 a 2024; 0 ha quemadas")
        self.assertEqual(pick(self.lens["names"][1], "en"),
                         "Bizkaia: 400 ha planted (280 on land that was already forest; not split in 2024) and 10 ha "
                         "burnt, 2022-2024; no row in the yearbook: 2023")
        nothing = M.line("33", {"planted": 5.0, "second": 0.0, "rows": [2022], "no_split": []}, 0.0, [2022, 2023])
        self.assertEqual(pick(nothing, "es"), "Asturias: 5 ha repobladas y ninguna hectárea quemada en el EFFIS, "
                                              "2022-2023; sin fila en el anuario: 2023")
        self.assertEqual(pick(M.year_list([2016, 2017, 2018, 2020, 2022, 2023]), "es"), "2016-2018, 2020 y 2022-2023")

    def test_texts_in_both_languages(self):
        lens = self.lens
        self.assertEqual(lens["note"]["es"], "Compara totales de 2022 a 2024: no dice si se plantó donde ardió ni si lo "
                                             "plantado arraigó. Lo quemado de cada hexágono está en «Superficie quemada "
                                             "2016-2024».")
        # The second planting's share of the split planting, (25+6+30+280) / (25+6+30+280 + 5+4+30+20): about 9 in 10.
        self.assertIn("unas nueve de cada diez hectáreas", lens["description"]["es"])
        self.assertIn("about nine hectares in ten", lens["description"]["en"])
        self.assertIn("en 18 ha (reposición de marras)", lens["description"]["es"])  # 5 + 6 + 7, not 2025's
        # A lens's texts carry exact figures («España: 12»), so of the game texts' rules only the AI-slop ones apply.
        slop = lambda text, lang: [p for p in game_copy.SLOP[lang] if re.search(p, text, re.IGNORECASE)]
        for key in ("name", "unit", "note", "description", "null_label"):
            self.assertEqual(set(lens[key]), {"es", "en"}, key)
            for lang in ("es", "en"):
                self.assertEqual(slop(lens[key][lang], lang), [], (key, lang))
        for line in lens["names"]:
            self.assertEqual(set(line), {"es", "en"})


class BuiltTest(unittest.TestCase):
    """Spain's built lenses.json: the lens after wildfires, and check()."""

    @classmethod
    def setUpClass(cls):
        cls.previous = countries.active().id
        countries.set_active("es")
        cls.lenses = lens_files.load()["lenses"]

    @classmethod
    def tearDownClass(cls):
        countries.set_active(cls.previous)

    def test_the_lens_follows_wildfires_with_a_value_per_province(self):
        ids = [l["id"] for l in self.lenses]
        self.assertEqual(ids.index(M.LENS_ID), ids.index(M.AFTER) + 1)
        lens = self.lenses[ids.index(M.LENS_ID)]
        self.assertGreaterEqual(sum(v is not None for v in lens["values"]), M.MIN_PROVINCES)
        self.assertEqual((lens["scale"], lens["higher_is"], lens["format"]), ("log", "neutral", "float"))

    def test_check_passes(self):
        self.assertEqual([level for level, _ in M.check(lens_files.web_dir())], ["PASS"])


if __name__ == "__main__":
    unittest.main()
