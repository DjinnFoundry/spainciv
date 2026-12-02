"""Surnames on the map (pipeline/build/spain_apellidos.py; DECISIONS A98, A111, E287-E289, E321-E322): the four lenses on a toy world
of Spain's 52 provinces, the most characteristic surname, the tooltip lines in both languages, apellidos.json, and
check() on what it passes and what it fails."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import spain_apellidos as A
from pipeline.core.lang import pick
from pipeline.sources.es.provinces import PROVINCES

CODES = sorted(PROVINCES)
PEOPLE = 1_000_000  # residents of every province
COMMON = [f"C{k:02d}" for k in range(48)]  # 48 surnames every province has, after its leader and GARCIA (or before)
LEADS = {"33": "FERNANDEZ", "51": "MOHAMED", "52": "MOHAMED"}  # the rest are led by GARCIA
LOCAL = 6000  # people in Spain with a province's local surname, its 50th


def province_top(code: str) -> list[list]:
    """A province's fifty: its leader, GARCIA if it is not the leader, the common surnames, and its own L<code> last;
    counts from 30,000 down by 500, ‰ of PEOPLE. In Teruel (44) GARCIA holds 18.4 ‰."""
    lead = LEADS.get(code, "GARCIA")
    names = [lead] + (["GARCIA"] if lead != "GARCIA" else []) + COMMON
    names = names[:49] + [f"L{code}"]
    top = [[s, 30_000 - 500 * k, (30_000 - 500 * k) * 1000 / PEOPLE] for k, s in enumerate(names)]
    if code == "44":
        top[0] = ["GARCIA", 30_000, 30.0]
    return top


def fake_data() -> dict:
    provinces = {c: {"population": PEOPLE, "top": province_top(c)} for c in CODES}
    population = PEOPLE * len(CODES)
    national = [["GARCIA", 1_400_000, 1_420_000, 70_000], ["FERNANDEZ", 900_000, 910_000, 40_000],
                ["MOHAMED", 80_000, 60_000, 30_000]] + [[s, 500_000 - 1000 * k, None, None] for k, s in enumerate(COMMON)]
    national += [[f"L{c}", LOCAL, 10, None] for c in CODES]
    spain_top = [[s, n, n * 1000 / population] for s, n, *_ in national[:12]]
    return {"vintage": "INE Apellidos y nombres más frecuentes (Censo anual de población), 1 January 2025",
            "date": "2025-01-01", "population": population, "provinces": provinces, "spain_top": spain_top,
            "all": national}


# Hexes: Teruel, Teruel, Asturias, the sea, Ceuta.
WORLD = {"states": [{"fips": c} for c in CODES],
         "owner": [CODES.index("44"), CODES.index("44"), CODES.index("33"), -1, CODES.index("51")]}


class LensesTest(unittest.TestCase):
    def setUp(self):
        self.data = fake_data()
        self.lenses = {l["id"]: l for l in A.lenses(WORLD, self.data)}

    def test_four_lenses_in_the_people_group(self):
        self.assertEqual(list(self.lenses), [A.LEADER, A.TODOS, A.TEN, A.YOURS])
        for l in self.lenses.values():
            self.assertEqual((l["group"], l["source"], l["icon"], l["higher_is"]), ("people", "ine_apellidos", "l-surname", "neutral"))
            self.assertTrue(l["touch_details"])
            self.assertIn("primer apellido", pick(l["note"], "es").lower())

    def test_categories_by_provinces_led_then_name_garcia_quietest(self):
        l = self.lenses[A.LEADER]
        self.assertEqual([c["name"] for c in l["categories"]], ["GARCIA", "MOHAMED", "FERNANDEZ"])
        self.assertEqual(l["ramp"][0], A.LEADER_QUIET)
        self.assertEqual(l["ramp"], [c["color"] for c in l["categories"]])
        self.assertEqual((l["format"], l["domain"], l["hide_empty"]), ("category", [0, 2], True))
        self.assertEqual(pick(l["categories"][1]["description"], "es"), "El más frecuente en 2 provincias")

    def test_hexes_take_their_provinces_values(self):
        L = self.lenses
        self.assertEqual(L[A.LEADER]["values"], [0, 0, 2, None, 1])
        teruel = round(sum(r[2] for r in province_top("44")[:10]) / 1000, 4)
        self.assertEqual(L[A.TEN]["values"][:2], [teruel, teruel])
        self.assertIsNone(L[A.TEN]["values"][3])
        self.assertEqual(L[A.YOURS]["values"], [30.0, 30.0, 29.5, None, 29.5])  # GARCIA's ‰; second in Asturias and Ceuta

    def test_the_ten_national_figure_is_spains_ten(self):
        l = self.lenses[A.TEN]
        want = round(sum(round(r[2], A.PERMILLE_DIGITS) for r in self.data["spain_top"][:10]) / 1000, 4)
        self.assertEqual((l["national"], l["national_basis"], l["format"]), (want, "source", "pct"))
        self.assertIn("convención nuestra", pick(l["description"], "es"))
        # Spain's ten, not each province's: the legend's line says so (E288)
        self.assertEqual(pick(l["national_unit"], "es"), "de los residentes lleva uno de los diez primeros apellidos más "
                                                          "frecuentes de España, no los de su provincia")
        self.assertIn("not their province's", pick(l["national_unit"], "en"))

    def test_the_most_common_surname_is_described_truly_in_both_languages(self):
        d = self.lenses[A.LEADER]["description"]
        self.assertTrue(pick(d, "es").startswith("El primer apellido que más residentes de la provincia llevan."))
        self.assertTrue(pick(d, "en").startswith("The first surname borne by the most residents of the province."))
        self.assertNotIn("most of the province's residents", pick(d, "en"))  # a leader is borne by 1 % to 9 %

    def test_half_up_rounds_as_the_browser_does(self):
        # Intl.NumberFormat: 12.5 → 13, 0.0905 → 9,1 %; Python's own: 12, 9,0 %
        self.assertEqual([A.half_up(12.5, 0), A.half_up(12.4, 0), A.half_up(42.5, 0), A.half_up(0.0905, 1, 100)],
                         [13.0, 12.0, 43.0, 0.091])
        self.assertEqual(pick(A.share(0.0905), "es"), "9,1 %")

    def test_the_characteristic_surname_is_the_highest_ratio_to_spain(self):
        doc = A.make_doc(self.data)
        c = doc["provinces"]["44"]["characteristic"]
        spain = LOCAL * 1000 / (PEOPLE * len(CODES))
        self.assertEqual(c["name"], "L44")
        self.assertEqual(c["ratio"], round(5.5 / spain, A.RATIO_DIGITS))
        self.assertEqual(self.lenses[A.LEADER]["distinctive"][CODES.index("44")], "L44")
        self.assertEqual(len(self.lenses[A.LEADER]["distinctive"]), len(CODES))

    def test_the_tooltip_line_in_both_languages(self):
        line = self.lenses[A.LEADER]["names"][CODES.index("44")]
        ratio = round(5.5 / (LOCAL * 1000 / (PEOPLE * len(CODES))))
        self.assertEqual(pick(line, "es"), f"Teruel: GARCIA 30,0 ‰, C00 29,5 ‰, C01 29,0 ‰ · el más característico, "
                                           f"L44 (5,5 ‰, {ratio} veces su peso en España)")
        self.assertEqual(pick(line, "en"), f"Teruel: GARCIA 30.0 ‰, C00 29.5 ‰, C01 29.0 ‰ · the most characteristic, "
                                           f"L44 (5.5‰, {ratio} times its share in Spain)")
        self.assertEqual(self.lenses[A.LEADER]["labels_by"], "state")

    def test_everyone_here_takes_the_share_of_the_provinces_leader(self):
        l = self.lenses[A.TODOS]
        # Teruel: GARCIA 30 ‰; Asturias: FERNANDEZ 30 ‰ (its first row); Ceuta: MOHAMED 30 ‰
        self.assertEqual(l["values"], [0.03, 0.03, 0.03, None, 0.03])
        self.assertEqual((l["format"], l["decimals"], l["scale"], l["labels_by"]), ("pct", 1, "linear", "state"))
        self.assertEqual(pick(l["heading"], "es"), "Llevan el apellido más común de su provincia")
        self.assertEqual(pick(l["name"], "en"), "Everyone here is a García")

    def test_everyone_here_names_each_provinces_leader_with_its_accents(self):
        names = self.lenses[A.TODOS]["names"]
        self.assertEqual(len(names), len(CODES))
        self.assertEqual(pick(names[CODES.index("33")], "es"),
                         "Aquí todos son Fernández · 30.000 residentes lo llevan de primer apellido")
        self.assertEqual(pick(names[CODES.index("33")], "en"),
                         "Everyone here is a Fernández · 30,000 residents bear it as their first surname")
        self.assertTrue(pick(names[CODES.index("51")], "es").startswith("Aquí todos son Mohamed · "))
        self.assertTrue(pick(names[CODES.index("28")], "es").startswith("Aquí todos son García · "))

    def test_everyone_here_national_figure_is_the_same_measure_over_spain(self):
        l = self.lenses[A.TODOS]
        # every province's leader holds 30,000 of its PEOPLE: Σ leaders ÷ Σ residents, not GARCIA's share of Spain (2.7 %)
        self.assertEqual((l["national"], l["national_basis"]), (0.03, "source"))
        self.assertNotIn("national_unit", l)
        data = fake_data()
        data["provinces"]["44"]["top"][0] = ["GARCIA", 60_000, 60.0]
        self.assertEqual(A.spain_todos(A.make_doc(data)), round(30_000 * 53 / (PEOPLE * 52), 5))

    def test_everyone_here_description_names_the_ends(self):
        d = pick(self.lenses[A.TODOS]["description"], "es")
        self.assertIn("Sumadas las provincias, el 3,0 % de los residentes de España lleva el más frecuente de la suya", d)
        self.assertIn("El más frecuente de España, GARCIA, lo lleva el 2,7 %", d)
        self.assertIn("÷ 1.000", d)
        self.assertIn("Fuente: elaboración propia", d)
        self.assertIn("donde menos se repite el primero: A Coruña (GARCIA, 3,0 %)", d.replace("Donde", "donde"))

    def test_a_leader_without_a_written_form_fails(self):
        data = fake_data()
        data["provinces"]["44"]["top"][0] = ["ALQUEZAR", 30_000, 30.0]
        data["provinces"]["44"]["top"][1] = ["GARCIA", 29_500, 29.5]
        data["all"].append(["ALQUEZAR", 6000, 10, None])
        with self.assertRaisesRegex(ValueError, "ALQUEZAR leads a province and has no written form"):
            A.lenses(WORLD, data)

    def test_your_surname_has_a_fixed_log_domain_and_garcia(self):
        l = self.lenses[A.YOURS]
        self.assertEqual((l["scale"], l["domain"], l["surname"], l["format"], l["decimals"]), ("log", [1.4, 92], "GARCIA", "float", 1))
        self.assertEqual(pick(l["null_label"], "es"), "Fuera de sus 50 más frecuentes")
        self.assertEqual((pick(l["heading"], "es"), pick(l["heading"], "en")), ("GARCIA, primer apellido", "GARCIA, first surname"))
        self.assertEqual(l["national"], round(1_400_000 * 1000 / (PEOPLE * len(CODES)), A.PERMILLE_DIGITS))

    def test_set_domains_leaves_the_fixed_domains_alone(self):
        from pipeline.build.lenses import set_domains
        lenses = list(self.lenses.values())
        set_domains(lenses)
        self.assertEqual(self.lenses[A.YOURS]["domain"], [1.4, 92])
        self.assertIsNotNone(self.lenses[A.TEN]["domain"])

    def test_the_values_are_written_once_per_province(self):
        from pipeline.build.lenses import compact_by_state
        lenses = json.loads(json.dumps(list(self.lenses.values())))
        compact_by_state(lenses, WORLD["owner"], len(WORLD["states"]))
        by = {l["id"]: l for l in lenses}
        for l in lenses:
            self.assertEqual((l["values_by"], len(l["values"])), ("state", len(CODES)))
        self.assertEqual(by[A.TODOS]["values"][CODES.index("44")], 0.03)
        self.assertIsNone(by[A.TODOS]["values"][CODES.index("28")])  # no hex of Madrid in the toy world

    def test_garcia_missing_from_a_province_fails(self):
        data = fake_data()
        data["provinces"]["44"]["top"][0][0] = "PEREZ"
        data["all"].append(["PEREZ", 100, None, None])
        with self.assertRaisesRegex(ValueError, "GARCIA is not in the fifty"):
            A.lenses(WORLD, data)

    def test_apellidos_json(self):
        doc = A.make_doc(fake_data())
        self.assertEqual(sorted(doc["provinces"]), CODES)
        p = doc["provinces"]["44"]
        self.assertEqual((p["name"], p["population"], len(p["top"])), ("Teruel", PEOPLE, 50))
        self.assertEqual(doc["provinces"]["15"]["name"], "A Coruña")
        self.assertEqual(doc["spain"]["top10_share"], self.lenses[A.TEN]["national"])
        self.assertEqual(pick(doc["vintage"], "es"), "INE Apellidos y nombres más frecuentes (Censo anual de población), "
                                                     "1 de enero de 2025")
        spain = A.spain_doc(fake_data())
        self.assertEqual(spain["rows"][0], ["GARCIA", 1_400_000, 1_420_000, 70_000])


class CheckTest(unittest.TestCase):
    def run_check(self, edit=None, min_rows=10) -> list[tuple[str, str]]:
        data = fake_data()
        from pipeline.build.lenses import compact_by_state
        lenses = A.lenses(WORLD, data)
        compact_by_state(lenses, WORLD["owner"], len(WORLD["states"]))  # as spain.py writes them
        files = {"lenses.json": {"lenses": lenses}, "world.json": WORLD,
                 "apellidos.json": A.make_doc(data), "apellidos_espana.json": A.spain_doc(data)}
        files = json.loads(json.dumps(files))
        if edit:
            edit(files)
        with tempfile.TemporaryDirectory() as d, countries.using("es"), mock.patch.object(A, "NATIONAL_MIN_ROWS", min_rows):
            for name, doc in files.items():
                if doc is not None:
                    (Path(d) / name).write_text(json.dumps(doc))
            return A.check(d)

    def assertFails(self, lines, text):
        self.assertTrue(any(level == "FAIL" and text in msg for level, msg in lines), lines)

    def lens(self, files, lid):
        return next(l for l in files["lenses.json"]["lenses"] if l["id"] == lid)

    def test_the_built_files_pass(self):
        self.assertEqual([level for level, _ in self.run_check()], ["PASS"])

    def test_without_the_files_a_note(self):
        lines = self.run_check(lambda f: f.update({"apellidos.json": None}))
        self.assertEqual([level for level, _ in lines], ["NOTE"])

    def test_a_missing_lens_fails(self):
        def edit(f):
            f["lenses.json"]["lenses"] = f["lenses.json"]["lenses"][:2]
        self.assertFails(self.run_check(edit), "lacks apellido")

    def test_a_hex_with_another_provinces_value_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.TEN)["values"].__setitem__(CODES.index("33"), 0.5)),
                         "apellidos_diez: 1 hexes")

    def test_values_per_hex_fail(self):
        def edit(f):
            l = self.lens(f, A.TEN)
            del l["values_by"]
        self.assertFails(self.run_check(edit), "apellidos_diez: values not written once per province")

    def test_categories_that_are_not_the_leaders_fail(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.LEADER)["categories"].pop()), "not the provinces' leaders")

    def test_distinctive_not_one_per_province_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.LEADER)["distinctive"].pop()), "one per province")

    def test_a_province_without_fifty_rows_fails(self):
        self.assertFails(self.run_check(lambda f: f["apellidos.json"]["provinces"]["44"]["top"].pop()),
                         "province 44: not 50 rows")

    def test_populations_that_do_not_add_up_fail(self):
        self.assertFails(self.run_check(lambda f: f["apellidos.json"]["provinces"]["44"].update(population=2 * PEOPLE)),
                         "add up")

    def test_an_everyone_here_line_without_its_leader_fails(self):
        def edit(f):
            self.lens(f, A.TODOS)["names"][CODES.index("33")] = {"es": "Aquí todos son García", "en": "x"}
        self.assertFails(self.run_check(edit), "do not name their province's leader (['33'])")

    def test_an_everyone_here_hex_off_its_province_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.TODOS)["values"].__setitem__(CODES.index("33"), 0.5)),
                         "apellido_todos: 1 hexes")

    def test_an_everyone_here_national_figure_that_is_not_the_provinces_leaders_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.TODOS).update(national=0.5)),
                         "is not the provinces' leaders over their residents")

    def test_a_ten_national_figure_that_is_not_spains_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, A.TEN).update(national=0.5)), "is not Spain's ten")

    def test_a_short_national_list_fails(self):
        self.assertFails(self.run_check(min_rows=A.NATIONAL_MIN_ROWS), "apellidos_espana.json")

    def test_a_permille_outside_the_fixed_domain_fails(self):
        self.assertFails(self.run_check(lambda f: f["apellidos.json"]["provinces"]["44"]["top"][0].__setitem__(2, 95.0)),
                         "outside")


if __name__ == "__main__":
    unittest.main()
