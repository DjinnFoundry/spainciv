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
from tests.test_unciv import SCHEMAS, built, built_mod, schema_errors

ES = countries.COUNTRIES["es"]


def person(qid, name, kinds, primary=None, role="Q1", dead=True, prizes=(), sitelinks=100):
    return {"qid": qid, "name": name, "kinds": kinds, "primary": primary or kinds[0], "role": role, "dead": dead,
            "prizes": list(prizes), "sitelinks": sitelinks}


def born(*places):
    """Birthplaces as the interim has them: (QID, name, the INE code of the community Wikidata puts it in, or None)."""
    return [{"qid": q, "name": name, "community": code} for q, name, code in places]


# Real birthplaces, with the community their Wikidata P131 chain gives (checked with the query service, 2026-12-04).
PETILLA = ("Q984872", "Petilla de Aragón", "15")  # an enclave of Navarre in the province of Zaragoza
IRUN = ("Q200201", "Irún", "16")  # Gipuzkoa, on the border hex with Navarre
AL_ANDALUS = ("Q123559", "Al-Ándalus", None)  # a polity, placed at a centroid
MONTEMOR = ("Q538407", "Montemor-o-Novo", None)  # Portugal
CASARRUBIOS = ("Q1628648", "Casarrubios del Monte", "08")
SPAIN = ("Q29", "España", None)
MADRID = ("Q2807", "Madrid", "13")
SEVILLA, ZARAGOZA, CEUTA = ("Q8717", "Sevilla", "01"), ("Q10305", "Zaragoza", "02"), ("Q5823", "Ceuta", "18")


class SyntheticTest(unittest.TestCase):
    """Andalucía and Aragón, major nations, and Ceuta, a city-state."""

    def setUp(self):
        self.nations = [{"code": "01", "name": "Andalucía", "city_state": False},
                        {"code": "02", "name": "Aragón", "city_state": False},
                        {"code": "18", "name": "Ceuta", "city_state": True}]
        self.interim, self.lens = {"retrieved": "2026-11-27", "people": []}, {"people": []}

    def add(self, place, p):
        """A person of the lens born in `place` (one birthplace) or in each of a list of them."""
        self.interim["people"].append(p | {"birthplaces": born(*(place if isinstance(place, list) else [place]))})
        self.lens["people"].append({"qid": p["qid"], "name": p["name"]})

    def summary(self):
        s = P.summary(self.interim, self.lens, self.nations)
        return s, {"great_people": s, "nations": self.nations}

    def test_every_category_has_a_rule(self):
        self.assertEqual(set(KIND_IDS), set(P.BY_CATEGORY) | P.BY_OTHER | P.NO_GROUP | {P.NOBEL})
        with mock.patch.object(P, "KIND_IDS", [*KIND_IDS, "astronauts"]):
            with self.assertRaises(ValueError):
                self.summary()

    def test_the_prophet_statuses_are_the_sources(self):
        self.assertEqual(P.PROPHET_STATUSES, {"Q43115", "Q3464126", "Q123110154", "Q2369287"})

    def test_who_gets_in_and_in_which_group(self):
        cases = [
            (person("Q1", "Cajal", ["nobel", "scientists", "physicians"]), "Scientist"),
            (person("Q2", "Cela", ["nobel", "writers", "film"]), "Artist"),
            # The prize names the group: Echegaray's Literature makes him an Artist, Cajal's Medicine a Scientist.
            (person("Q3", "Echegaray", ["nobel", "scientists", "engineers", "writers"], prizes=["Q37922"]), "Artist"),
            (person("Q19", "Cajal con premio", ["nobel", "scientists", "writers"], prizes=["Q80061"]), "Scientist"),
            (person("Q20", "Un Nobel de la Paz", ["nobel", "writers"], prizes=["Q35637"]), "Artist"),
            (person("Q4", "Una premio Nobel de cine", ["nobel", "film"]), None),
            (person("Q5", "Picasso", ["engineers", "artists", "writers"], primary="artists"), "Artist"),
            (person("Q6", "Una médica", ["physicians"]), "Scientist"),
            (person("Q7", "Una arquitecta", ["architects"]), "Engineer"),
            (person("Q8", "Un banquero", ["merchants"]), "Merchant"),
            (person("Q9", "Una santa", ["religious"], role="Q43115"), "Prophet"),
            (person("Q10", "Un beato", ["religious", "writers"], role="Q2369287"), "Prophet"),
            (person("Q11", "Un inquisidor", ["religious"], role="Q1664338"), None),
            (person("Q12", "Un escritor vivo", ["writers"], dead=False), None),
            # No category is vetoed (A315): a soldier is a General, and a monarch, rebel or conquistador goes by the
            # first other category that has a group.
            (person("Q13", "Un general escritor", ["military", "writers"], primary="writers"), "Artist"),
            (person("Q21", "Un militar", ["military"]), "General"),
            (person("Q22", "Un rey soldado", ["monarchs", "military", "writers"]), "General"),
            (person("Q14", "Un rey poeta", ["monarchs", "writers"]), "Artist"),
            (person("Q15", "Un rebelde pintor", ["rebels", "artists"], primary="artists"), "Artist"),
            (person("Q23", "Una reina santa", ["monarchs", "religious"], role="Q116"), None),
            (person("Q16", "Un conquistador", ["conquistadors", "explorers"]), None),
            # The same relevance cut for everybody: under MIN_SITELINKS sitelinks, out.
            (person("Q24", "Un escritor poco conocido", ["writers"], sitelinks=P.MIN_SITELINKS - 1), None),
            (person("Q25", "Una escritora en el corte", ["writers"], sitelinks=P.MIN_SITELINKS), "Artist"),
            (person("Q17", "Una navegante", ["explorers"]), None),
            (person("Q18", "Una futbolista", ["athletes"]), None),
        ]
        for p, group in cases:
            self.assertEqual(P.group_of(p)[0], group, p["name"])
        why = {p["name"]: P.group_of(p)[1] for p, _ in cases}
        self.assertEqual((why["Un escritor vivo"], why["Un escritor poco conocido"], why["Un inquisidor"],
                          why["Una navegante"], why["Un conquistador"], why["Una reina santa"]),
                         ("alive", "few_sitelinks", "not_canonized", "other_categories", "other_categories",
                          "other_categories"))

    def test_a_list_of_its_own_from_ten_names_and_spains_for_the_rest(self):
        for k in range(P.MIN_NAMES):  # Andalucía: 10 scientists
            self.add(SEVILLA, person(f"Q{100 + k}", f"Científica {chr(65 + k)}", ["scientists"]))
        for k in range(P.MIN_NAMES - 1):  # Aragón: 9
            self.add(ZARAGOZA, person(f"Q{200 + k}", f"Científico {chr(65 + k)}", ["scientists"]))
        for k in range(P.MIN_NAMES + 2):  # Ceuta: 12, a city-state
            self.add(CEUTA, person(f"Q{300 + k}", f"Ceutí {chr(65 + k)}", ["scientists"]))
        self.add(SEVILLA, person("Q400", "Científica A", ["scientists"]))  # a second person with a name already in
        s, summary = self.summary()
        self.assertEqual(s["counts"], {"01": {"Scientist": 10}, "02": {"Scientist": 9}, "18": {"Scientist": 12}})
        self.assertEqual(s["left_out"]["same_name"], 1)
        self.assertEqual({code for _, _, code, _ in s["people"]}, {"01", None})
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
            self.add(SEVILLA, person("Q1", name, ["writers"]))
            with self.assertRaises(ValueError, msg=name):
                self.summary()

    def test_the_civilopedia_says_how_many_which_the_rule_and_the_source(self):
        for k in range(P.MIN_NAMES):
            self.add(SEVILLA, person(f"Q{k}", f"Santa {chr(65 + k)}", ["religious"], role="Q43115"))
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

    def test_the_community_is_the_birthplaces_not_the_hex(self):
        """Wikidata's P131 chain decides: Petilla de Aragón, a Navarre enclave in Zaragoza, is Navarre; Irún, on a hex
        Navarre owns, is Euskadi. With birthplaces in two communities, or one in none (al-Andalus, a town abroad), the
        name goes in Spain's list only. Spain itself as a birthplace says nothing."""
        cases = [(PETILLA, ("15", "")), (IRUN, ("16", "")), (AL_ANDALUS, (None, "none")),
                 ([MONTEMOR, CASARRUBIOS], (None, "none")), ([MADRID, SEVILLA], (None, "several")),
                 ([SPAIN, MADRID], ("13", "")), ([SPAIN], (None, "none"))]
        for places, want in cases:
            p = {"birthplaces": born(*(places if isinstance(places, list) else [places]))}
            self.assertEqual(P.birth_community(p), want, places)

    def test_only_a_sure_birthplace_puts_a_name_in_a_communitys_list(self):
        for k in range(P.MIN_NAMES):
            self.add(SEVILLA, person(f"Q{k}", f"Santa {chr(65 + k)}", ["religious"], role="Q43115"))
        self.add([MONTEMOR, SEVILLA], person("Q90", "Juan de Dios", ["religious"], role="Q123110154"))
        self.add(AL_ANDALUS, person("Q91", "Muhyi al-Din al-Maghribi", ["scientists"]))
        self.add([SEVILLA, ZARAGOZA], person("Q92", "Un santo de dos sitios", ["religious"], role="Q43115"))
        s, summary = self.summary()
        rows = {name: code for name, _, code, _ in s["people"]}
        self.assertEqual((rows["Juan de Dios"], rows["Muhyi al-Din al-Maghribi"], rows["Un santo de dos sitios"]),
                         (None, None, None))
        self.assertEqual(s["counts"], {"01": {"Prophet": 10}})
        self.assertEqual(s["spain_only"], {"several": 1, "none": 2})
        groups = {g["name"]: g["unitNames"] for g in P.unit_name_groups_json(summary)}
        self.assertNotIn("Juan de Dios", groups["Saints and Blessed of Andalucía"])
        self.assertIn("Juan de Dios", groups["Prophet"])

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(P, "load_interim", return_value=self.interim):
            self.assertEqual(P.check(tmp), [])  # no Unciv map (the US): nothing to say
            for k in range(P.MIN_NAMES):
                self.add(SEVILLA, person(f"Q{k}", f"Pintora {chr(65 + k)}", ["artists"]))
            self.add([SEVILLA, ZARAGOZA], person("Q50", "Pintor de dos sitios", ["artists"]))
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
            s["people"][1][0] = "Pintora B"
            write()
            self.assertEqual(P.check(tmp)[0][0], "PASS")
            self.interim["people"][0]["birthplaces"] = born(MONTEMOR, SEVILLA)  # the birthplaces disagree
            write()
            self.assertIn("birthplace elsewhere: Pintora A", P.check(tmp)[0][1])


class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]
        cls.s = cls.summary["great_people"]
        cls.groups = P.unit_name_groups_json(cls.summary)

    @unittest.skipUnless((ES.interim_dir / "wikidata_personajes.json").exists(), "no interim data")
    def test_the_rules_hold_on_the_built_names(self):
        with countries.using("es"):  # check() reads the interim's birthplaces
            self.assertEqual(P.check(ES.web_data_dir)[0][0], "PASS")
        names = [name for name, *_ in self.s["people"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse([n for n in names if P.UNCIV_SYNTAX.search(n)])
        groups = dict((name, group) for name, group, *_ in self.s["people"])
        self.assertEqual(groups["Santiago Ramón y Cajal"], "Scientist")
        self.assertEqual(groups["Camilo José Cela"], "Artist")
        self.assertEqual(groups["José Echegaray"], "Artist")  # Nobel Prize in Literature
        # No category is vetoed (A315): a soldier is a General, a conquistador with a soldier's category too.
        self.assertEqual((groups["Francisco Franco Bahamonde"], groups["Hernán Cortés"]), ("General", "General"))
        # Out: a monarch with no other category with a group, a religious never canonized, the living.
        for left_out in ("Felipe II", "Tomás de Torquemada", "Rafael Nadal"):
            self.assertNotIn(left_out, groups)
        self.assertTrue(all(v for k, v in self.s["left_out"].items() if k != "same_name"))

    def test_ceuta_and_melilla_only_in_spains_list(self):
        city_states = {n["code"] for n in self.summary["nations"] if n["city_state"]}
        self.assertTrue(city_states & set(self.s["counts"]))  # people were born there
        self.assertFalse({code for _, _, code, _ in self.s["people"]} & city_states)

    def test_the_built_lists_follow_the_birthplaces_not_the_hexes(self):
        """The cases the hex got wrong: Ramón y Cajal (Petilla de Aragón, Navarre) is not in Aragón's list; Irún's
        people are Euskadi's or Spain's, never Navarre's; Juan de Dios (Montemor-o-Novo or Casarrubios) and al-Andalus's
        go in Spain's list only."""
        rows = {name: code for name, _, code, _ in self.s["people"]}
        self.assertNotEqual(rows["Santiago Ramón y Cajal"], "02")
        for name in ("Menchu Gal", "Augusto Borderas", "Ramón Iribarren"):
            if name in rows:
                self.assertIn(rows[name], ("16", None), name)
        for name in ("Juan de Dios", "Muhyi al-Din al-Maghribi", "Columba de Sens"):
            self.assertIsNone(rows[name], name)
        self.assertGreater(self.s["spain_only"]["none"], 0)

    def test_the_json_is_unciv_s(self):
        schema = json.loads((SCHEMAS / "UnitNameGroups.schema.json").read_text())
        self.assertEqual(schema_errors(self.groups, schema, SCHEMAS), [])
        by = {g["name"]: g for g in self.groups}
        self.assertEqual([g["name"] for g in self.groups[:1]], ["Scientist"])
        self.assertNotIn("Khan", by)
        self.assertIn("General", by)  # the Great General (and the Khan, which replaces it) take the General group
        self.assertNotIn("Admiral", by)  # Wikidata's military categories do not tell the navy apart
        own = [g for g in self.groups if g["name"] not in P.BY_NAME]
        self.assertGreater(len(own), 10)
        for g in own:
            tag, only = g["uniques"]
            self.assertIn(tag.removesuffix(f" {P.HIDDEN}"), P.BY_NAME)
            nation = only.removeprefix("Only available <for [").removesuffix("] Civilizations>")
            self.assertIn(f"Unavailable <for [{nation}] Civilizations>", by[tag.split()[0]]["uniques"])
            self.assertGreaterEqual(len(g["unitNames"]), P.MIN_NAMES)
            self.assertTrue(set(g["unitNames"]) <= set(by[tag.split()[0]]["unitNames"]))

    def test_the_zip_carries_the_names_and_the_bare_map_none(self):
        files = play.files(ES)
        z = built_mod()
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
            # No veto, one relevance cut for everybody, and the page says both (A315).
            self.assertNotIn("nombres del poder" if lang == "es" else "names of power", html)
            self.assertIn("No se veta ninguna categoría" if lang == "es" else "No category is vetoed", html)
            self.assertIn(f"con {P.MIN_SITELINKS} enlaces o más" if lang == "es" else f"with {P.MIN_SITELINKS} or more",
                          html)
        readme = play.readme(ES, self.summary)
        self.assertIn("### Grandes personajes", readme)
        self.assertIn("### Great people", readme)
        self.assertIn(f"de los {num(len(self.s['people']), None, 'es')} nombres", readme)
        self.assertIn(f"out of the {num(len(self.s['people']), None, 'en')} names", readme)

    def test_the_us_has_no_mod(self):
        self.assertIsNone(play.load(countries.COUNTRIES["us"]))


if __name__ == "__main__":
    unittest.main()
