"""The great people's names by community in the Unciv mod (build/spain_unciv_personajes.py, A315): who gets in and in
which group, the lists of a community and Spain's, jsons/UnitNameGroups.json as Unciv reads it, its texts, check(),
and the built mod."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline import countries, play
from pipeline.build import spain_unciv_personajes as P
from pipeline.build import unciv
from pipeline.core.lang import num
from pipeline.sources.es.personajes import KIND_IDS
from tests.test_unciv import SCHEMAS, built, schema_errors

ES = countries.COUNTRIES["es"]


def person(qid, name, kinds, primary=None, role="Q1", dead=True):
    return {"qid": qid, "name": name, "kinds": kinds, "primary": primary or kinds[0], "role": role, "dead": dead}


class SyntheticTest(unittest.TestCase):
    """Provinces 41 (Sevilla, Andalucía), 50 (Zaragoza, Aragón) and 51 (Ceuta): fine hex k is in province k % 3."""

    def setUp(self):
        self.world = {"states": [{"fips": "41"}, {"fips": "50"}, {"fips": "51"}], "owner": [0, 1, 2] * 40}
        self.nations = [{"code": "01", "name": "Andalucía", "city_state": False},
                        {"code": "02", "name": "Aragón", "city_state": False},
                        {"code": "18", "name": "Ceuta", "city_state": True}]
        self.interim, self.lens = {"retrieved": "2026-11-27", "people": []}, {"people": []}

    def add(self, cell, p):
        self.interim["people"].append(p)
        self.lens["people"].append({"qid": p["qid"], "name": p["name"], "cell": cell})

    def summary(self):
        s = P.summary(self.interim, self.lens, self.world, self.nations)
        return s, {"great_people": s, "nations": self.nations}

    def test_every_category_has_a_rule(self):
        self.assertEqual(set(KIND_IDS), set(P.BY_CATEGORY) | P.EXCLUDED_KINDS | P.NO_GROUP | {P.NOBEL})
        with mock.patch.object(P, "KIND_IDS", [*KIND_IDS, "astronauts"]):
            with self.assertRaises(ValueError):
                self.summary()

    def test_the_prophet_statuses_are_the_sources(self):
        self.assertEqual(P.PROPHET_STATUSES, {"Q43115", "Q3464126", "Q123110154", "Q2369287"})

    def test_who_gets_in_and_in_which_group(self):
        cases = [
            (person("Q1", "Cajal", ["nobel", "scientists", "physicians"]), "Scientist"),
            (person("Q2", "Cela", ["nobel", "writers", "film"]), "Artist"),
            (person("Q3", "Echegaray", ["nobel", "scientists", "engineers", "writers"]), "Scientist"),
            (person("Q4", "Una premio Nobel de cine", ["nobel", "film"]), None),
            (person("Q5", "Picasso", ["engineers", "artists", "writers"], primary="artists"), "Artist"),
            (person("Q6", "Una médica", ["physicians"]), "Scientist"),
            (person("Q7", "Una arquitecta", ["architects"]), "Engineer"),
            (person("Q8", "Un banquero", ["merchants"]), "Merchant"),
            (person("Q9", "Una santa", ["religious"], role="Q43115"), "Prophet"),
            (person("Q10", "Un beato", ["religious", "writers"], role="Q2369287"), "Prophet"),
            (person("Q11", "Un inquisidor", ["religious"], role="Q1664338"), None),
            (person("Q12", "Un escritor vivo", ["writers"], dead=False), None),
            (person("Q13", "Un general escritor", ["military", "writers"], primary="writers"), None),
            (person("Q14", "Un rey poeta", ["monarchs", "writers"]), None),
            (person("Q15", "Un rebelde pintor", ["rebels", "artists"], primary="artists"), None),
            (person("Q16", "Un conquistador", ["conquistadors", "explorers"]), None),
            (person("Q17", "Una navegante", ["explorers"]), None),
            (person("Q18", "Una futbolista", ["athletes"]), None),
        ]
        for p, group in cases:
            self.assertEqual(P.group_of(p)[0], group, p["name"])
        self.assertEqual(P.group_of(cases[11][0])[1], "alive")
        self.assertEqual(P.group_of(cases[12][0])[1], "excluded_kinds")
        self.assertEqual(P.group_of(cases[10][0])[1], "not_canonized")
        self.assertEqual(P.group_of(cases[16][0])[1], "other_categories")

    def test_a_list_of_its_own_from_ten_names_and_spains_for_the_rest(self):
        for k in range(P.MIN_NAMES):  # Andalucía: 10 scientists
            self.add(3 * k, person(f"Q{100 + k}", f"Científica {chr(65 + k)}", ["scientists"]))
        for k in range(P.MIN_NAMES - 1):  # Aragón: 9
            self.add(3 * k + 1, person(f"Q{200 + k}", f"Científico {chr(65 + k)}", ["scientists"]))
        for k in range(P.MIN_NAMES + 2):  # Ceuta: 12, a city-state
            self.add(3 * k + 2, person(f"Q{300 + k}", f"Ceutí {chr(65 + k)}", ["scientists"]))
        self.add(0, person("Q400", "Científica A", ["scientists"]))  # a second person with a name already in
        s, summary = self.summary()
        self.assertEqual(s["counts"], {"01": {"Scientist": 10}, "02": {"Scientist": 9}, "18": {"Scientist": 12}})
        self.assertEqual(s["left_out"]["same_name"], 1)
        self.assertEqual({code for _, _, code in s["people"]}, {"01", None})
        groups = {g["name"]: g for g in P.unit_name_groups_json(summary)}
        self.assertEqual(set(groups), {g.unciv for g in P.GROUPS} | {"Scientists of Andalucía"})
        spain, own = groups["Scientist"], groups["Scientists of Andalucía"]
        self.assertEqual(len(spain["unitNames"]), 31)  # all of them
        self.assertEqual(spain["uniques"], ["Unavailable <for [Andalucía] Civilizations>"])
        self.assertEqual(own["unitNames"], [f"Científica {chr(65 + k)}" for k in range(10)])
        self.assertEqual(own["uniques"], ["Scientist <hidden from users>", "Only available <for [Andalucía] Civilizations>"])
        self.assertEqual(groups["Merchant"], {"name": "Merchant", "unitNames": [], "uniques": [],
                                              "civilopediaText": groups["Merchant"]["civilopediaText"]})

    def test_a_name_unciv_would_rewrite_fails(self):
        for name in ("Alfonso 10", "Juan [el bueno]", "Pedro {}", "Ana <x>"):
            self.interim["people"], self.lens["people"] = [], []
            self.add(0, person("Q1", name, ["writers"]))
            with self.assertRaises(ValueError, msg=name):
                self.summary()

    def test_the_civilopedia_says_how_many_which_the_rule_and_the_source(self):
        for k in range(P.MIN_NAMES):
            self.add(3 * k, person(f"Q{k}", f"Santa {chr(65 + k)}", ["religious"], role="Q43115"))
        s, summary = self.summary()
        groups = {g["name"]: [line["text"] for line in g["civilopediaText"]] for g in P.unit_name_groups_json(summary)}
        own = groups["Saints and Blessed of Andalucía"]
        self.assertEqual(own[0], "10 names of saints and blessed born in what is now Andalucía.")
        self.assertIn("Only saints and blessed: the Catholic Church canonized or beatified them.", own)
        self.assertEqual(own[-1], "Source: Wikidata (CC0), retrieved 2026-11-27.")
        self.assertTrue(groups["Prophet"][0].startswith("10 names of saints and blessed born in what is now Spain."))
        self.assertNotIn("Only saints and blessed: the Catholic Church canonized or beatified them.", groups["Scientist"])
        spanish = dict(P.translations(summary, "es"))
        self.assertEqual(spanish["Saints and Blessed of Andalucía"], "Santos y beatos de Andalucía")
        self.assertEqual(spanish["10 names of saints and blessed born in what is now Andalucía."],
                         "10 nombres de santos y beatos nacidos en lo que hoy es Andalucía.")

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(P.check(tmp), [])  # no Unciv map (the US): nothing to say
            for k in range(P.MIN_NAMES):
                self.add(3 * k, person(f"Q{k}", f"Pintora {chr(65 + k)}", ["artists"]))
            s, summary = self.summary()
            write = lambda: [(Path(tmp) / name).write_text(json.dumps(doc)) for name, doc in
                             (("unciv.json", {"summary": summary}), ("unciv.en.json", {}))]
            write()
            self.assertEqual(P.check(tmp)[0][0], "PASS")
            s["people"][0][2] = None  # a name off its community's list
            write()
            self.assertEqual(P.check(tmp)[0][0], "FAIL")
            s["people"][0][2] = "01"
            s["people"][1][0] = s["people"][0][0]  # a name twice
            write()
            self.assertEqual(P.check(tmp)[0][0], "FAIL")


class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]
        cls.s = cls.summary["great_people"]
        cls.groups = P.unit_name_groups_json(cls.summary)

    def test_the_rules_hold_on_the_built_names(self):
        self.assertEqual(P.check(ES.web_data_dir)[0][0], "PASS")
        names = [name for name, *_ in self.s["people"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse([n for n in names if P.UNCIV_SYNTAX.search(n)])
        groups = dict((name, group) for name, group, _ in self.s["people"])
        self.assertEqual(groups["Santiago Ramón y Cajal"], "Scientist")
        self.assertEqual(groups["Camilo José Cela"], "Artist")
        for left_out in ("Francisco Franco Bahamonde", "José Antonio Primo de Rivera", "Tomás de Torquemada", "Rafael Nadal"):
            self.assertNotIn(left_out, groups)
        self.assertTrue(all(self.s["left_out"].values()))

    def test_ceuta_and_melilla_only_in_spains_list(self):
        city_states = {n["code"] for n in self.summary["nations"] if n["city_state"]}
        self.assertTrue(city_states & set(self.s["counts"]))  # people were born there
        self.assertFalse({code for *_, code in self.s["people"]} & city_states)

    def test_the_json_is_unciv_s(self):
        schema = json.loads((SCHEMAS / "UnitNameGroups.schema.json").read_text())
        self.assertEqual(schema_errors(self.groups, schema, SCHEMAS), [])
        by = {g["name"]: g for g in self.groups}
        self.assertEqual([g["name"] for g in self.groups[:1]], ["Scientist"])
        self.assertNotIn("Khan", by)
        self.assertNotIn("General", by)
        self.assertNotIn("Admiral", by)
        own = [g for g in self.groups if g["name"] not in P.BY_NAME]
        self.assertGreater(len(own), 20)
        for g in own:
            tag, only = g["uniques"]
            self.assertIn(tag.removesuffix(f" {P.HIDDEN}"), P.BY_NAME)
            nation = only.removeprefix("Only available <for [").removesuffix("] Civilizations>")
            self.assertIn(f"Unavailable <for [{nation}] Civilizations>", by[tag.split()[0]]["uniques"])
            self.assertGreaterEqual(len(g["unitNames"]), P.MIN_NAMES)
            self.assertTrue(set(g["unitNames"]) <= set(by[tag.split()[0]]["unitNames"]))

    def test_the_zip_carries_the_names_and_the_bare_map_none(self):
        files = play.files(ES)
        z = zipfile.ZipFile(io.BytesIO(files[play.MOD_ZIP]()))
        folder = self.summary["mod"]["name"]
        self.assertEqual(json.loads(z.read(f"{folder}/jsons/UnitNameGroups.json")),
                         unciv.kept_numbers_json(self.groups))
        self.assertNotIn(b"UnitNameGroups", files[play.MAP_FILE]())

    def test_the_spanish_file_has_each_list_once(self):
        spanish = play.translations(self.summary, "es")
        for g in self.groups:
            if g["name"] not in P.BY_NAME:
                self.assertTrue(spanish[g["name"]].endswith(g["uniques"][1].split("[")[1].split("]")[0]), g["name"])
        lines = unciv.properties(spanish).splitlines()
        keys = [line.split(unciv.PROPERTIES_SEP, 1)[0] for line in lines if unciv.PROPERTIES_SEP in line]
        self.assertEqual(len(keys), len(set(keys)))

    def test_the_page_and_the_readme_in_both_languages(self):
        for lang, title in (("es", "<h2>Grandes personajes</h2>"), ("en", "<h2>Great people</h2>")):
            html = play.page_html(ES, self.summary, lang)
            self.assertIn(title, html)
            self.assertIn("santos y beatos" if lang == "es" else "saints and blessed", html)
            self.assertIn("*</td>", html)
        readme = play.readme(ES, self.summary)
        self.assertIn("### Grandes personajes", readme)
        self.assertIn("### Great people", readme)
        self.assertIn(f"de los {num(len(self.s['people']), None, 'es')} nombres", readme)
        self.assertIn(f"out of the {num(len(self.s['people']), None, 'en')} names", readme)

    def test_the_us_has_no_mod(self):
        self.assertIsNone(play.load(countries.COUNTRIES["us"]))


if __name__ == "__main__":
    unittest.main()
