"""vecinos.json (pipeline/build/spain_vecinos.py; DECISIONS A168, E449-E451): the household sentences, one case per
rule; every occupation with a sentence in both languages and a figure figures.js draws; the draw over an urban area's
municipalities; an area with no identified municipality; check()'s failures; every sentence within the web's game-text
rules."""

import copy
import re
import unittest
from collections import Counter

from pipeline.build import spain_vecinos as V
from pipeline.build.game_copy import web_problems

FIGS = V.figure_keys(V.FIGURES_JS.read_text(encoding="utf-8"))
WOMAN, MAN = "6", "1"


def kept(n: int, rec: list) -> list[list]:
    return [list(rec) for _ in range(n)]


WORKER = ["6", 7, "esp", 3, "ocu", "33", "others", "pareja_hijos"]
CHILD = ["1", 2, "prov", -1, "", "", "", "hijo:ambos:1"]
RETIRED = ["1", 17, "af", 0, "pens", "", "", "solo"]
SRC = {
    "year": 2021, "k": 3, "per_municipality": 30, "min_municipality": 10_000,
    "municipalities": {
        "01059": {"sample": 900, "eligible": 400, "people": kept(10, WORKER) + kept(10, CHILD) + kept(10, RETIRED)},
        "01002": {"sample": 100, "eligible": 50, "people": kept(30, RETIRED)},
    },
}
CITIES = [{"id": "01059", "name": "Vitoria-Gasteiz", "counties": ["01059", "01002", "01003"]},
          {"id": "09059", "name": "Burgos", "counties": ["09059"]}]


def doc() -> dict:
    return V.build_doc(SRC, CITIES, "INE 2021")


def plain(d: dict) -> dict:
    """The file as the browser reads it in Spanish: every Text in its Spanish."""
    if isinstance(d, dict):
        if set(d) == {"es", "en"} and all(isinstance(v, str) for v in d.values()):
            return d["es"]
        return {k: plain(v) for k, v in d.items()}
    if isinstance(d, list):
        return [plain(v) for v in d]
    return d


class HomeTest(unittest.TestCase):
    """E450: one case per household rule, numbers in words."""

    def test_rules(self):
        cases = [
            ("solo", WOMAN, "Vive sola.", "Lives alone."),
            ("solo", MAN, "Vive solo.", "Lives alone."),
            ("pareja:0", WOMAN, "Vive con su pareja.", "Lives with her partner."),
            ("pareja:1", MAN, "Vive con su pareja y un hijo o una hija.", "Lives with his partner and one child."),
            ("pareja:2", WOMAN, "Vive con su pareja y dos hijos.", "Lives with her partner and two children."),
            ("pareja:4", WOMAN, "Vive con su pareja y cuatro hijos o más.",
             "Lives with her partner and four or more children."),
            ("prog:1", WOMAN, "Vive con su hijo o su hija.", "Lives with her child."),
            ("prog:3", MAN, "Vive con sus tres hijos.", "Lives with his three children."),
            ("prog:4", MAN, "Vive con cuatro hijos o más.", "Lives with four or more children."),
            ("hijo:ambos:0", MAN, "Vive con sus padres.", "Lives with both parents."),
            ("hijo:madre:1", WOMAN, "Vive con su madre y un hermano o una hermana.",
             "Lives with her mother and one brother or sister."),
            ("hijo:padre:2", MAN, "Vive con su padre y dos hermanos.", "Lives with his father and two siblings."),
            ("hijo:uno:3", MAN, "Vive con uno de sus padres y tres hermanos o más.",
             "Lives with one parent and three or more siblings."),
            ("nofam:1", WOMAN, "Comparte casa con una persona que no es de su familia.",
             "Shares a home with one person who is not family."),
            ("nofam:4", WOMAN, "Comparte casa con cuatro personas o más que no son de su familia.",
             "Shares a home with four or more people who are not family."),
            ("fam:1", MAN, "Vive con un familiar.", "Lives with one relative."),
            ("fam:3", MAN, "Vive con tres familiares.", "Lives with three relatives."),
            ("otros:2", MAN, "Comparte casa con dos personas.", "Shares a home with two other people."),
            ("pareja:0+1", WOMAN, "Vive con su pareja. En casa vive una persona más.",
             "Lives with her partner. One more person lives in the home."),
            ("prog:1+2", WOMAN, "Vive con su hijo o su hija. En casa viven dos personas más.",
             "Lives with her child. Two more people live in the home."),
            ("pareja:2+5", MAN, "Vive con su pareja y dos hijos. En el hogar son cinco personas o más.",
             "Lives with his partner and two children. The household has five people or more."),
            # a worker's card: only the kind of household
            ("pareja_hijos", WOMAN, "Vive en pareja, con hijos.", "Lives with her partner and children."),
            ("comparte", MAN, "Vive con otras personas, sin pareja, padres ni hijos.",
             "Lives with other people: no partner, parents or children."),
        ]
        for code, sex, es, en in cases:
            with self.subTest(code=code, sex=sex):
                got = V.home_text(code, sex)
                self.assertEqual((got["es"], got["en"]), (es, en))

    def test_an_unknown_code_fails(self):
        with self.assertRaises(ValueError):
            V.home_text("cuartel:3", MAN)


class PhrasesTest(unittest.TestCase):
    def test_every_occupation_has_a_sentence_in_both_languages_and_a_figure(self):
        self.assertEqual(len(V.OCCUPATION), 61)  # INE's T_CNO two-digit groups, «No consta» apart
        self.assertEqual(set(V.OCCUPATION), set(V.FIGURES))
        for code, text in V.OCCUPATION.items():
            with self.subTest(code=code):
                self.assertTrue(text["es"].endswith(".") and text["en"].endswith("."))
                self.assertIn(V.FIGURES[code], FIGS["workforce"])

    def test_age_figures_are_ones_figures_js_draws(self):
        self.assertEqual({V.age_figure(b) for b in range(18)}, FIGS["age"])
        self.assertEqual([V.age_figure(b) for b in (0, 2, 3, 6, 7, 12, 13, 17)],
                         ["child", "child", "young", "young", "midlife", "midlife", "elder", "elder"])

    def test_age_sentences_say_a_band(self):
        self.assertEqual(V.age_text(WOMAN, 7)["es"], "Mujer de entre 35 y 39 años.")
        self.assertEqual(V.age_text(MAN, 0)["en"], "Boy under five.")
        self.assertEqual(V.age_text(WOMAN, 3)["es"], "Chica de entre 15 y 19 años.")
        self.assertEqual(V.age_text(MAN, 17)["en"], "Man aged 85 or over.")

    def test_work_sentences(self):
        self.assertEqual(V.work_text("ocu", "21", "others", WOMAN)["es"],
                         "Trabaja en la sanidad, como profesional de la salud. Es asalariada.")
        self.assertEqual(V.work_text("ocu", "53", "own", MAN)["en"], "Owns a shop. Self-employed.")
        self.assertEqual(V.work_text("ocu", "92", "other", MAN)["es"], "Trabaja en la limpieza.")
        self.assertEqual(V.work_text("pens", "", "", MAN)["es"], "Cobra una pensión.")

    def test_every_sentence_keeps_the_game_text_rules(self):
        texts = [V.age_text(s, b) for s in (MAN, WOMAN) for b in range(18)]
        texts += list(V.BIRTH.values()) + V.STUDY + list(V.ACTIVITY.values()) + list(V.OCCUPATION.values())
        texts += [V.home_text(c, s) for c in ("solo", "pareja:0", "pareja:3+1", "prog:2+5", "hijo:ambos:2+2",
                                              "nofam:4", "fam:2", "otros:3", "pareja_hijos") for s in (MAN, WOMAN)]
        for text in texts:
            for lang in ("es", "en"):
                for sentence in re.split(r"(?<=\.) ", text[lang]):
                    with self.subTest(sentence=sentence):
                        self.assertEqual(web_problems(sentence, lang), [])


class DrawTest(unittest.TestCase):
    def test_a_municipality_is_drawn_in_proportion_to_its_sample_and_the_draw_is_seeded(self):
        munis = {"A": {"sample": 900, "people": [["a", i] for i in range(30)]},
                 "B": {"sample": 100, "people": [["b", i] for i in range(30)]}}
        picks = Counter(p[0] for k in range(300) for p in V.draw(f"city{k}", ["A", "B"], munis))
        self.assertAlmostEqual(picks["a"] / (300 * V.PER_CITY), 0.9, delta=0.02)
        self.assertEqual(V.draw("x", ["A", "B"], munis), V.draw("x", ["B", "A"], munis))
        self.assertNotEqual(V.draw("x", ["A", "B"], munis), V.draw("y", ["A", "B"], munis))

    def test_each_municipality_gives_its_people_in_order_and_runs_out(self):
        munis = {"A": {"sample": 10**6, "people": [["a", i] for i in range(5)]},
                 "B": {"sample": 1, "people": [["b", i] for i in range(30)]}}
        got = V.draw("x", ["A", "B"], munis)
        self.assertEqual([p for p in got if p[0] == "a"], [["a", i] for i in range(5)])
        self.assertEqual([p for p in got if p[0] == "b"], [["b", i] for i in range(25)])

    def test_the_file(self):
        d = doc()
        self.assertEqual(d["rule"], {**d["rule"], "k": 3, "shown": 10, "per_city": 30, "age_band": 5, "top_band": 85})
        vitoria = d["cities"]["01059"]
        self.assertEqual({k: vitoria[k] for k in ("sample", "eligible", "munis", "members")},
                         {"sample": 1000, "eligible": 450, "munis": 2, "members": 3})
        self.assertEqual(len(vitoria["people"]), 30)
        self.assertEqual(V.problems(d, {"01059", "09059"}, FIGS), [])
        rows = Counter((p["row"], p["fig"]) for p in vitoria["people"])
        self.assertLessEqual(set(rows), {("workforce", "healer"), ("age", "child"), ("age", "elder")})
        worker = next(p for p in vitoria["people"] if p["row"] == "workforce")
        self.assertNotIn(-1, worker["p"])  # a worker's card says every part
        child = next(p for p in vitoria["people"] if p["fig"] == "child")
        self.assertEqual(child["p"][2:4], [-1, -1])  # a child's card: age, birth and household only

    def test_an_area_without_identified_municipalities_is_null(self):
        self.assertIsNone(doc()["cities"]["09059"])

    def test_the_file_is_the_same_on_every_build(self):
        self.assertEqual(plain(doc()), plain(doc()))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.doc = plain(doc())
        self.ids = {"01059", "09059"}

    def broken(self, edit) -> list[str]:
        d = copy.deepcopy(self.doc)
        edit(d)
        return V.problems(d, self.ids, FIGS)

    def test_a_good_file_passes(self):
        self.assertEqual(V.problems(self.doc, self.ids, FIGS), [])

    def test_failures(self):
        cases = {
            "no phrases": lambda d: d.pop("phrases"),
            "no eligible": lambda d: d["cities"]["01059"].pop("eligible"),
            "29 people": lambda d: d["cities"]["01059"]["people"].pop(),
            "out of range": lambda d: d["cities"]["01059"]["people"][0]["p"].__setitem__(1, 99),
            "not in figures.js": lambda d: d["cities"]["01059"]["people"][0].__setitem__("fig", "wizard"),
            "not in cities.json": lambda d: d["cities"].__setitem__("99999", None),
            "urban areas missing": lambda d: d["cities"].pop("09059"),
            "rule": lambda d: d["rule"].__setitem__("shown", 12),
        }
        for want, edit in cases.items():
            with self.subTest(want=want):
                self.assertTrue(any(want.split()[-1] in p for p in self.broken(edit)), self.broken(edit))

    def test_the_sample_share_of_a_province(self):
        padron = {"01": {"pop": {"2021": 333_000}}, "02": {"pop": {"2021": 1_000}}}
        self.assertEqual(V.sample_shares({"01": 33_300, "02": 50, "03": 10}, padron), {"01": 0.1, "02": 0.05})


if __name__ == "__main__":
    unittest.main()
