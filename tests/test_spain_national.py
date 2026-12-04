"""Spain's own figure per lens (pipeline/build/spain_national.py, DECISIONS E204) and habitantes.json (E205)."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_habitantes
from pipeline.build.spain_national import hexes_mean, national, residents_mean, unit_residents
from pipeline.core.store import read_web

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "sites" / "es" / "data"
INTERIM = ROOT / "data" / "interim" / "es"

BASIS = {
    "density": "hexes_land", "poblacion_1900": "source",  # the Padrón ÷ INE's 1900 census total (E662)
    "income": "residents", "poverty": "residents", "age": "residents", "foreign_born": "source",
    "bachelors": "source", "homeownership": "residents", "home": "source", "broadband": "source",
    "commuters": "source", "religious_weddings": "source", "life_expectancy": "source", "life_expectancy_65": "source",
    "oldest_old": "source", "centenarians": "source", "crime": "source", "tourist_homes": "source", "bars": "source",
    "turistas": "source",  # INE's national trips of 2025 ÷ Spain's Padrón (spain_turistas, E689)
    "municipal_spending": "source", "municipal_taxes": "source", "municipal_debt": "source",
    "registered_unemployment": "source", "affiliates": "source", "wage_share": "source",
    # the residents in Spain of the latest general election: the sum of the municipal rows (CERA left out)
    "participacion": "source", "fragmentacion": "source", "voto": "source",
    "irrigable": "source",  # the Censo Agrario's national row
    "livestock": "source",  # all the census's UGT ÷ the area of the comarcas with figures
    # the animals hunted in the provinces with a figure ÷ their area (spain_cazador, E445)
    "caza_conejo": "provinces_area", "caza_corzo": "provinces_area", "caza_jabali": "provinces_area",
    "repoblacion": "source",  # Spain's planting over its land hexes' burnt (spain_repoblacion, E576)
    "apellidos_diez": "source", "apellido": "source",  # Spain's ten surnames, and GARCIA's ‰ of Spain (INE's national rows)
    "surgery_wait": "source", "specialist_wait": "source",  # SISLE's SNS row
    "despensa": "source",  # the household panel's T.ESPAÑA column (MAPA)
    "un_dia": "source",  # the time-use survey's Spain row, INE's estimator on the microdata
    "escuela_infantil": "source",  # the Ministry's TOTAL row of the 0-2 net enrolment rate
    "casas_vacias": "source", "casas_semanas": "source",  # INE's Spain row of table 59531
    "empresas_saldo": "source",  # the change of INE's DIRCE row for Spain (E698)
    # the SIU's published row for Spain, over the municipalities with a map
    "suelo_urbano": "source", "suelo_urbanizable": "source",
    "wind_speed": "hexes", "solar_ghi": "hexes",
    **dict.fromkeys(("forest", "farmland", "developed", "lynx", "bear", "wolf", "imperial_eagle", "bearded_vulture"),
                    "hexes"),
}
# A mean per hex of a count depends on the hex's size; the party index is not 1 for Spain by definition.
WITHOUT = ("heritage", "museums", "food", "dishes", "beaches", "fiestas", "castles", "bullrings", "great_people",
           "wildfires", "party",
           # The AEAT's IRPF and wage statistics and the Dirección General del Catastro's cover the common tax regime
           # only (not the Basque Country or Navarra): no figure for the whole of Spain.
           "irpf", "irpf_share", "wage", "land_value", "ponencia_age", "rural_value",
           # Minutes to the nearest hospital or urgent care: Spain's own figure is the share of residents beyond the
           # map's thresholds (the lens's `thresholds` and note), not a mean of minutes.
           "hospital", "urgent_care",
           # MW installed per hex: a sum per hex, which depends on the hex's size
           "renewables_mw",
           # Days to pay suppliers: the cesión cities report a month, the rest a quarter, and the ministry publishes
           # no figure for town halls alone; its aggregates for every local entity are in the description.
           "payment_period",
           # an age belongs to a municipality's plan: a mean of ages is not Spain's
           "plan_age",
           # spas of the Imserso programme per hex, a count like the beaches: Spain's figure is the 76 of the description
           "balnearios")


def interim(name: str) -> dict:
    return json.loads((INTERIM / f"{name}.json").read_text(encoding="utf-8"))["data"]


class HelpersTest(unittest.TestCase):
    def test_national_rounds_and_names_its_basis(self):
        self.assertEqual(national(0.123456, "source", 4), {"national": 0.1235, "national_basis": "source"})
        self.assertEqual(national(None, "hexes", 2), {})
        self.assertEqual(national(float("nan"), "hexes", 2), {})
        with self.assertRaises(ValueError):
            national(1.0, "people", 2)

    def test_residents_mean_weights_each_municipality_by_its_residents_on_the_hexes(self):
        geoids = ["A", "B", "C"]
        weights = [[(0, 100.0), (1, 50.0)], [(1, 50.0)], [(2, 300.0)], []]
        self.assertEqual(unit_residents(weights), {0: 100.0, 1: 100.0, 2: 300.0})
        # C has no figure and does not count: (10 × 100 + 20 × 100) ÷ 200
        self.assertEqual(residents_mean({"A": 10, "B": 20, "C": None}, geoids, weights), 15)
        self.assertIsNone(residents_mean({}, geoids, weights))

    def test_hexes_mean_is_the_plain_mean_of_the_land_hexes_with_a_value(self):
        self.assertEqual(hexes_mean([0.2, None, 0.4, 0.9], [0, 0, 1, -1]), 0.30000000000000004)
        self.assertIsNone(hexes_mean([None, 5], [0, -1]))


@unittest.skipUnless((WEB / "lenses.json").exists(), "Spain's data is not built")
class SpainLensesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = read_web(WEB, "lenses.json")
        cls.lenses = {l["id"]: l for l in doc["lenses"]}

    def test_every_lens_of_the_table_has_its_basis(self):
        for lid, basis in BASIS.items():
            with self.subTest(lens=lid):
                self.assertEqual(self.lenses[lid].get("national_basis"), basis)
                self.assertIsInstance(self.lenses[lid]["national"], (int, float))

    def test_count_lenses_categories_and_the_party_index_have_none(self):
        for lid in WITHOUT:
            self.assertNotIn("national", self.lenses[lid], lid)
        for lid, lens in self.lenses.items():
            if lens["format"] == "category":
                self.assertNotIn("national", lens, lid)
        self.assertEqual(set(BASIS) | set(WITHOUT) | {l for l, x in self.lenses.items() if x["format"] == "category"},
                         set(self.lenses), "every lens is in the table or deliberately left out")

    @unittest.skipUnless(INTERIM.exists(), "no interim data")
    def test_source_figures_are_the_sources_national_rows(self):
        birth, school = interim("ine_censo_nacimiento")["nation"], interim("ine_censo_formacion")["nation"]
        self.assertEqual(self.lenses["foreign_born"]["national"], round(birth["abroad"] / birth["total"], 4))
        self.assertEqual(self.lenses["bachelors"]["national"], round(school["higher"] / school["total"], 4))
        self.assertEqual(self.lenses["home"]["national"], interim("mivau_valor_tasado")["spain"])
        self.assertEqual(self.lenses["broadband"]["national"], interim("cobertura_banda_ancha")["nation"])
        life = interim("ine_esperanza_vida")
        self.assertEqual(self.lenses["life_expectancy"]["national"], life["nation"]["both"])
        self.assertEqual(self.lenses["life_expectancy_65"]["national"], life["at65"]["nation"]["both"])
        debt = json.loads((ROOT / "sites/es/data/hacienda.json").read_text())["debt"]["spain"]
        self.assertEqual(self.lenses["municipal_debt"]["national"], round(debt["debt"] / debt["residents"]))
        ages = interim("ine_censo_edad")["nation"]
        self.assertEqual(self.lenses["centenarians"]["national"], round(ages["100"] / ages["total"] * 10_000, 2))
        padron = interim("ine_padron")
        homes = interim("ine_viviendas_turisticas")["nation"]["dwellings"]
        self.assertAlmostEqual(self.lenses["tourist_homes"]["national"],
                               homes * 1000 / padron["nation"][str(padron["year"])], places=2)
        sisle = interim("sisle_listas_espera")
        for lid, lst in (("surgery_wait", "surgery"), ("specialist_wait", "consult")):
            self.assertEqual(self.lenses[lid]["national"], sisle["lists"][lst]["nation"][sisle["latest"]]["days"])
        firms = interim("ine_dirce_municipios")["spain"]["total"]
        self.assertEqual(self.lenses["empresas_saldo"]["national"], round(firms[-1] / firms[0] - 1, 3))

    def test_figures_read_as_spain_does(self):
        """The figures DECISIONS E204 quotes, as a guard against a wrong unit or a basis gone astray."""
        expected = {"income": 15954, "poverty": 0.2025, "age": 44.0, "foreign_born": 0.2032, "bachelors": 0.3362,
                    "home": 2355, "broadband": 0.9792, "commuters": 0.5733, "religious_weddings": 0.1614,
                    "life_expectancy": 84.01, "life_expectancy_65": 21.87, "oldest_old": 0.156, "centenarians": 3.66}
        for lid, v in expected.items():
            self.assertAlmostEqual(self.lenses[lid]["national"], v, delta=abs(v) * 0.05, msg=lid)


class HabitantesTest(unittest.TestCase):
    owner = [0, 0, -1, 1]

    def test_doc_rounds_people_and_nulls_off_land(self):
        doc = spain_habitantes.doc([10.4, None, 3.0, 89.6], self.owner, "INE Padrón")
        self.assertEqual(doc, {"vintage": "INE Padrón", "source": "ine_padron", "people": [10, 0, None, 90]})
        self.assertEqual(spain_habitantes.problems(doc, self.owner, 100), [])

    def test_problems(self):
        cases = {
            "length": ([1, 2, None], 3),
            "negative": ([-1, 50, None, 51], 100),
            "fraction": ([1.5, 50, None, 48], 100),
            "land null": ([None, 50, None, 50], 100),
            "off land": ([10, 40, 5, 45], 100),
            "total": ([10, 10, None, 10], 100),
        }
        for what, (people, total) in cases.items():
            with self.subTest(what=what):
                self.assertTrue(spain_habitantes.problems({"people": people}, self.owner, total), what)

    def test_check_reads_the_web_files_and_skips_a_map_without_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            self.assertEqual(spain_habitantes.check(web), [])
            (web / "world.json").write_text(json.dumps({"owner": self.owner}))
            (web / "nation.json").write_text(json.dumps({"nation": {"population": 100}}))
            (web / "habitantes.json").write_text(json.dumps({"people": [10, 40, None, 50]}))
            self.assertEqual([lv for lv, _ in spain_habitantes.check(web)], ["PASS"])
            (web / "habitantes.json").write_text(json.dumps({"people": [10, 40, None, 30]}))
            self.assertEqual([lv for lv, _ in spain_habitantes.check(web)], ["FAIL"])

    @unittest.skipUnless((WEB / "habitantes.json").exists(), "Spain's data is not built")
    def test_spain_file_passes(self):
        self.assertEqual([lv for lv, _ in spain_habitantes.check(WEB)], ["PASS"])


if __name__ == "__main__":
    unittest.main()
