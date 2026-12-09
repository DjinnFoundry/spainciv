"""«El monte que se replanta» (pipeline/build/spain_repoblacion.py, DECISIONS E576): hectares planted per 100 burnt by
province over the years MITECO's planting and EFFIS both cover, each province only in its years with a planting
figure; no figure is never 0; fires go to the province EFFIS places them in; Spain's figure is the sums' ratio; the
built lens and check()."""

import re
import unittest

from pipeline import countries
from pipeline.build import game_copy, lens_files
from pipeline.build import spain_repoblacion as M
from pipeline.build import spain_unciv_fire as fire
from pipeline.build.lenses import compact_by_state
from pipeline.core.lang import pick
from pipeline.sources.es import effis
from pipeline.sources.es.repoblaciones import FIGURES

# Five provinces as world.json's states: Asturias (a figure every year), Bizkaia (2024 without the split, no 2023
# figure), Toledo (marras only), Melilla (nothing) and Albacete (a 2022 row of zeros). Hexes 0-1 Asturias, 2 Bizkaia,
# 3 Toledo, 4 Melilla, 5 Albacete, 6 sea.
STATES = [{"fips": "33"}, {"fips": "48"}, {"fips": "45"}, {"fips": "52"}, {"fips": "02"}]
OWNER = [0, 0, 1, 2, 3, 4, -1]


def row(protective, productive, second=None, first=None):
    return {"protective_ha": protective, "productive_ha": productive, "farmland_ha": 7.0,
            "total_ha": protective + productive + 7.0, "second_ha": second, "first_ha": first,
            "replacement_ha": 1.0, "replacement_forest_ha": 0.5}


REP = {
    "years": {y: {} for y in ("2021", "2022", "2023", "2024")},
    "provinces": {
        "2021": {"33": row(1000, 0, 0, 1000)},  # before EFFIS's first year: never counted
        "2022": {"33": row(10, 20, 25, 5), "48": row(100, 200, 280, 20), "02": row(0, 0, 0, 0)},
        "2023": {"33": row(5, 5, 6, 4), "48": None, "45": {**dict.fromkeys(FIGURES), "replacement_ha": 3.0}},
        "2024": {"33": row(30, 30, 30, 30), "48": row(50, 50)},
    },
}


def fires(*rows):
    return [{"year": y, "province": p, "area_ha": ha, "id": n} for n, (y, p, ha) in enumerate(rows)]


# Asturias burns 1000 ha in 2022-2024 («Oriente» is EFFIS's name for an Asturian comarca); Bizkaia 10 ha in its years
# with a figure and 1000 in 2023, which has none; Albacete 20; Toledo 50; Tenerife has no state here; 2025 is after the
# yearbook.
EFFIS = {"years": [2022, 2025], "fires": fires(
    (2021, "Asturias", 5000.0), (2022, "Asturias", 600.0), (2022, "Bizkaia", 4.0), (2022, "Albacete", 20.0),
    (2023, "Asturias", 200.0), (2023, "Oriente", 100.0), (2023, "Bizkaia", 1000.0), (2023, "Toledo", 50.0),
    (2024, "Asturias", 100.0), (2024, "Bizkaia", 6.0), (2024, "Tenerife", 10.0), (2025, "Asturias", 999.0))}


class LensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (cls.lens,) = M.lenses({"owner": OWNER, "states": STATES}, REP, EFFIS)

    def test_years_are_the_overlap_of_both_sources(self):
        self.assertEqual(M.overlap(REP["years"], EFFIS["years"]), [2022, 2023, 2024])
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            M.overlap({"2016": {}, "2018": {}}, [2016, 2024])
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            M.overlap({"2030": {}}, [2016, 2024])

    def test_fires_go_to_the_province_effis_names(self):
        burnt = M.burnt_by_province(EFFIS["fires"])
        self.assertEqual(burnt["33"], {2021: 5000.0, 2022: 600.0, 2023: 300.0, 2024: 100.0, 2025: 999.0})
        self.assertEqual(burnt["38"], {2024: 10.0})  # an island goes to its province
        self.assertEqual(effis.province_code({"province": "Eivissa y Formentera", "year": 2020}), "07")
        self.assertEqual(effis.province_code({"province": "A Coruña", "year": 2020}), "15")
        with self.assertRaisesRegex(RuntimeError, "unknown province 'Atlántida'"):
            M.burnt_by_province(fires((2022, "Atlántida", 1.0)))

    def test_planted_per_100_burnt_in_the_years_with_a_figure(self):
        values = self.lens["values"]
        # Asturias: 10+20 + 5+5 + 30+30 = 100 planted (farmland left out) over 1000 burnt: 10 per 100.
        self.assertEqual(values[:2], [10, 10])
        # Bizkaia: 300 + 100 over the 10 ha of 2022 and 2024; 2023's 1000 ha are left out, as 2023 has no figure.
        self.assertEqual(values[2], 4000)
        self.assertEqual(values[3:5], [None, None])  # Toledo had only marras; Melilla nothing
        self.assertEqual(values[5], 0.0)  # Albacete: the yearbook's zeros are a figure
        self.assertEqual(values[6], None)  # sea
        self.assertEqual((self.lens["values_by"], self.lens["labels_by"], self.lens["group"]), ("state", "state", "hazards"))
        self.assertEqual(self.lens["units"], {"level": "province", "values": {"33": 10, "48": 4000, "02": 0.0}})
        compact_by_state([self.lens], OWNER, len(STATES))
        self.assertEqual(self.lens["values"], [10, 4000, None, None, 0.0])

    def test_ratio_precision(self):
        self.assertEqual((M.ratio(3, 10000), M.ratio(95, 1000), M.ratio(123.4, 1000), M.ratio(0, 50)),
                         (0.03, 9.5, 12, 0.0))

    def test_the_national_figure_is_the_sums_ratio_over_the_same_province_years(self):
        # (100 + 400 + 0) planted over 1000 + 10 + 20 burnt.
        self.assertEqual(self.lens["national"], M.ratio(500, 1030))
        self.assertEqual(self.lens["national_basis"], "source")
        self.assertIn("En España, con las provincias y años que tienen cifra, 49 ha repobladas por cada 100 quemadas",
                      self.lens["description"]["es"])

    def test_spain_is_the_aftermaths_figure_when_every_province_reports_every_year(self):
        provinces = {"2022": {"33": row(10, 20, 20, 10), "48": row(100, 200, 300, 0)},
                     "2023": {"33": row(5, 5, 5, 5), "48": row(50, 50, 0, 100)}}
        years = {y: {**{k: sum(p[k] for p in ps.values()) for k in ("total_ha", "protective_ha", "productive_ha",
                                                                    "farmland_ha")},
                     "unreported": [], "no_split": [], "unreported_provinces": []} for y, ps in provinces.items()}
        effis_years = {"years": [2022, 2023], "fires": fires((2022, "Asturias", 500.0), (2023, "Bizkaia", 380.0))}
        (lens,) = M.lenses({"owner": [0, 1], "states": STATES[:2]}, {"years": years, "provinces": provinces},
                           effis_years)
        aftermath = fire.aftermath(effis_years, {"years": years, "updated": "2026-01-01"})
        self.assertEqual(lens["national"], 100 * aftermath["share_replanted"])

    def test_lines_name_the_years_without_a_figure_and_the_split(self):
        asturias, bizkaia, toledo, melilla, albacete = (pick(n, "es") for n in self.lens["names"])
        self.assertEqual(asturias, "Asturias: 100 ha repobladas (61 sobre monte que ya era bosque) y 1000 ha "
                                   "quemadas, 2022-2024")
        self.assertEqual(bizkaia, "Bizkaia: 400 ha repobladas (280 sobre monte que ya era bosque; sin desglose en 2024) "
                                  "y 10 ha quemadas, 2022 y 2024; sin cifra de repoblación en 2023, cuyos incendios no "
                                  "cuentan")
        self.assertEqual(toledo, "Toledo: sin cifra de repoblación de 2022 a 2024; 50 ha quemadas")
        self.assertEqual(melilla, "Melilla: sin cifra de repoblación de 2022 a 2024; 0 ha quemadas")
        self.assertEqual(albacete, "Albacete: el anuario da 0 ha repobladas en 2022, con 20 ha quemadas esos años; sin "
                                   "cifra de repoblación en 2023-2024, cuyos incendios no cuentan")
        self.assertEqual(pick(self.lens["names"][1], "en"),
                         "Bizkaia: 400 ha planted (280 on land that was already forest; not split in 2024) and 10 ha "
                         "burnt, 2022 and 2024; no planting figure in 2023, whose fires do not count")
        nothing = M.line("33", {"planted": 5.0, "second": 0.0, "rows": [2022], "no_split": []}, {2023: 9.0},
                         [2022, 2023])
        self.assertEqual(pick(nothing, "es"), "Asturias: 5 ha repobladas y ninguna hectárea quemada en el EFFIS, "
                                              "2022; sin cifra de repoblación en 2023, cuyos incendios no cuentan")
        self.assertEqual(pick(M.year_list([2016, 2017, 2018, 2020, 2022, 2023]), "es"), "2016-2018, 2020 y 2022-2023")

    def test_texts_in_both_languages(self):
        lens = self.lens
        self.assertEqual(lens["note"]["es"], "Compara totales de 2022 a 2024: no dice si se plantó donde ardió ni si lo "
                                             "plantado arraigó. Lo quemado de cada hexágono está en «Superficie quemada "
                                             "2022-2025». El anuario llega a 2024, así que los incendios de 2025 no "
                                             "cuentan aquí.")
        # The second planting's share of the split planting, (25+6+30+280+0) / (that + 5+4+30+20+0): about 9 in 10.
        self.assertIn("unas nueve de cada diez hectáreas", lens["description"]["es"])
        self.assertIn("about nine hectares in ten", lens["description"]["en"])
        self.assertIn("varias comunidades lo declaran todo de un solo tipo", lens["description"]["es"])
        self.assertIn("unas 30 ha o más (desde 2021, con Sentinel-2, también muchos menores)", lens["description"]["es"])
        self.assertNotIn("marras", lens["description"]["es"])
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

    @unittest.skipUnless((countries.COUNTRIES["es"].interim_dir / "_world.json").exists(), "no interim data")
    def test_check_passes(self):
        self.assertEqual([level for level, _ in M.check(lens_files.web_dir())], ["PASS"])


if __name__ == "__main__":
    unittest.main()
