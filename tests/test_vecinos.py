"""vecinos.json (pipeline/build/spain_vecinos.py; DECISIONS A168, E449-E451): the household sentences, one case per
rule; the first sentence (sex, age band, birth) and the work sentences in the person's gender; a worker's kind of household never reads like an exact one; every occupation with a sentence in both languages
and a figure figures.js draws; the draw over an urban area's municipalities and its sets of ten; an area with no
identified municipality; check()'s failures; every sentence within the web's game-text rules; Spain's built file."""

import copy
import json
import math
import re
import unittest
from collections import Counter

from pipeline.build import spain_vecinos as V
from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT

FIGS = V.figure_keys(V.FIGURES_JS.read_text(encoding="utf-8"))
WORK_TOLERANCE = 0.12  # an area's thirty against cities.json employed ÷ population
WOMAN, MAN = "6", "1"


def kept(n: int, rec: list) -> list[list]:
    return [list(rec) for _ in range(n)]


WORKER = ["6", 7, "esp", 3, "ocu", "33", "others", "pareja_hijos"]
CHILD = ["1", 2, "prov", -1, "", "", "", "hijo:ambos:1"]
RETIRED = ["1", 17, "af", 0, "pens", "", "", "solo"]
SRC = {
    "year": 2021, "k": 3, "per_municipality": 30, "min_municipality": 10_000,
    "municipalities": {
        "01059": {"sample": 900, "strata": {"ocu:1:6": 300, "kid:1": 300, "pens:2:1": 300}, "eligible": 400,
                  "people": kept(10, WORKER) + kept(10, CHILD) + kept(10, RETIRED)},
        "01002": {"sample": 100, "strata": {"pens:2:1": 100}, "eligible": 50, "people": kept(30, RETIRED)},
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
            ("pareja", WOMAN, "Vive en pareja, sin hijos.", "Lives as a couple, without children."),
            ("pareja_hijos", WOMAN, "Vive en pareja, con uno o más hijos.",
             "Lives as a couple, with one or more children."),
            ("prog", MAN, "Vive sin pareja, con uno o más hijos.", "Lives without a partner, with one or more children."),
            ("hijo", MAN, "Vive con uno de sus padres o con los dos.", "Lives with one or both parents."),
            ("comparte", MAN, "Comparte casa sin formar núcleo familiar con nadie de ella.",
             "Shares a home without forming a family unit with anyone in it."),
        ]
        for code, sex, es, en in cases:
            with self.subTest(code=code, sex=sex):
                got = V.home_text(code, sex)
                self.assertEqual((got["es"], got["en"]), (es, en))

    def test_a_kind_of_household_never_reads_like_an_exact_one(self):
        # a worker's household may hold more people than the kind names: its sentence must not pass for a full one
        exact = ["solo"] + [f"pareja:{k}" for k in range(5)] + [f"prog:{k}" for k in range(1, 5)]
        exact += [f"hijo:{w}:{s}" for w in ("ambos", "madre", "padre", "uno") for s in range(4)]
        exact += [f"{k}:{n}" for k in ("nofam", "fam", "otros") for n in range(1, 5)]
        exact += [f"{c}+{more}" for c in exact if c != "solo" for more in (1, 2, 3, 5)]
        for lang in ("es", "en"):
            said = {s for c in exact for sex in (MAN, WOMAN) for s in re.split(r"(?<=\.) ", V.home_text(c, sex)[lang])}
            for kind in V.COARSE_HOME:
                with self.subTest(kind=kind, lang=lang):
                    self.assertNotIn(V.home_text(kind, MAN)[lang], said)

    def test_an_unknown_code_fails(self):
        with self.assertRaises(ValueError):
            V.home_text("cuartel:3", MAN)


class PhrasesTest(unittest.TestCase):
    def test_every_occupation_has_a_sentence_in_both_languages_and_a_figure_that_fits_or_none(self):
        self.assertEqual(len(V.OCCUPATION), 61)  # INE's T_CNO two-digit groups, «No consta» apart
        # care outside health, personal services, security, domestic service, cleaning, street and waste jobs
        self.assertEqual(set(V.OCCUPATION) - set(V.FIGURES), {"57", "58", "59", "91", "92", "94"})
        self.assertEqual({c for c, f in V.FIGURES.items() if f == "service"}, {"50", "51", "93"})  # a cook
        self.assertEqual(V.FIGURES["52"], "clerk")
        for code, text in V.OCCUPATION.items():
            with self.subTest(code=code):
                self.assertTrue(text["es"].endswith(".") and text["en"].endswith("."))
                self.assertIn(V.FIGURES.get(code, "clerk"), FIGS["workforce"])

    def test_a_worker_without_a_fitting_figure_takes_the_figure_of_their_age(self):
        cleaner = V.person_doc(["6", 9, "prov", 0, "ocu", "92", "others", "comparte"], V.Phrases())
        self.assertEqual((cleaner["row"], cleaner["fig"], cleaner["sex"]), ("age", "midlife", "w"))
        nurse = V.person_doc(["1", 9, "prov", 4, "ocu", "21", "others", "solo"], V.Phrases())
        self.assertEqual((nurse["row"], nurse["fig"], nurse["sex"]), ("workforce", "healer", "m"))

    def test_age_figures_are_ones_figures_js_draws(self):
        self.assertEqual({V.age_figure(b) for b in range(18)}, FIGS["age"])
        self.assertEqual([V.age_figure(b) for b in (0, 2, 3, 6, 7, 12, 13, 17)],
                         ["child", "child", "young", "young", "midlife", "midlife", "elder", "elder"])

    def test_the_first_sentence_says_sex_age_band_and_birth(self):
        self.assertEqual(V.who_text(WOMAN, 7, "prov")["es"], "Mujer de entre 35 y 39 años, nacida en esta provincia.")
        self.assertEqual(V.who_text(MAN, 7, "prov")["es"], "Hombre de entre 35 y 39 años, nacido en esta provincia.")
        self.assertEqual(V.who_text(MAN, 0, "af")["en"], "Boy under five, born in Africa.")
        self.assertEqual(V.who_text(WOMAN, 2, "esp")["es"], "Niña de entre 10 y 15 años, nacida en otra comunidad autónoma.")
        self.assertEqual(V.who_text(WOMAN, 3, "eu")["en"], "Young woman aged between 16 and 19, born elsewhere in Europe.")
        self.assertEqual(V.who_text(MAN, 17, "ccaa")["en"], "Man aged 85 or over, born in another province of this region.")

    def test_work_sentences_take_the_persons_gender(self):
        self.assertEqual(V.work_text("ocu", "21", "others", WOMAN)["es"],
                         "Trabaja en la sanidad, como profesional de la salud. Es asalariada.")
        self.assertEqual(V.work_text("ocu", "21", "others", MAN)["en"],
                         "Works in health care as a health professional. He is an employee.")
        self.assertEqual(V.work_text("ocu", "53", "own", MAN)["en"], "Owns a shop. He is self-employed.")
        self.assertEqual(V.work_text("ocu", "92", "other", MAN)["es"], "Trabaja en la limpieza.")
        self.assertEqual(V.work_text("pens", "", "", MAN)["es"], "Cobra una pensión.")
        self.assertEqual(V.work_text("pens", "", "", WOMAN)["en"], "She draws a pension.")
        self.assertEqual(V.work_text("est", "", "", MAN)["en"], "He is a student.")

    def test_every_sentence_keeps_the_game_text_rules(self):
        texts = [V.who_text(s, b, w) for s in (MAN, WOMAN) for b in range(18) for w in V.BIRTH]
        texts += V.STUDY + [V.work_text(a, "", "", s) for a in V.ACTIVITY for s in (MAN, WOMAN)]
        texts += [V.work_text("ocu", c, situ, s) for c in V.OCCUPATION for situ in ("own", "others", "other")
                  for s in (MAN, WOMAN)]
        texts += [V.home_text(c, s) for c in ("solo", "pareja:0", "pareja:3+1", "prog:2+5", "hijo:ambos:2+2",
                                              "nofam:4", "fam:2", "otros:3", *V.COARSE_HOME) for s in (MAN, WOMAN)]
        for text in texts:
            for lang in ("es", "en"):
                for sentence in re.split(r"(?<=\.) ", text[lang]):
                    with self.subTest(sentence=sentence):
                        self.assertEqual(web_problems(sentence, lang), [])


def retired(muni: str, i: int, sex: str = WOMAN) -> list:
    """A pensioner of 65-69 whose card names the municipality and a number (only for these tests)."""
    return [sex, 13, muni, i, "pens", "", "", "solo"]


def worker(muni: str, i: int) -> list:
    return [WOMAN, 9, muni, i, "ocu", "21", "others", "solo"]


class DrawTest(unittest.TestCase):
    def test_a_municipality_is_drawn_in_proportion_to_its_sample_and_the_draw_is_seeded(self):
        munis = {"A": {"sample": 900, "strata": {"pens:2:6": 900}, "people": [retired("a", i) for i in range(30)]},
                 "B": {"sample": 100, "strata": {"pens:2:6": 100}, "people": [retired("b", i) for i in range(30)]}}
        picks = Counter(p[2] for k in range(300) for p in V.draw(f"city{k}", ["A", "B"], munis))
        self.assertAlmostEqual(picks["a"] / (300 * V.PER_CITY), 0.9, delta=0.02)
        self.assertEqual(V.draw("x", ["A", "B"], munis), V.draw("x", ["B", "A"], munis))
        self.assertNotEqual(V.draw("x", ["A", "B"], munis), V.draw("y", ["A", "B"], munis))

    def test_each_municipality_gives_its_people_in_order_and_runs_out(self):
        munis = {"A": {"sample": 10**6, "strata": {"pens:2:6": 10**6}, "people": [retired("a", i) for i in range(5)]},
                 "B": {"sample": 1, "strata": {"pens:2:6": 1}, "people": [retired("b", i) for i in range(30)]}}
        got = V.draw("x", ["A", "B"], munis)
        self.assertEqual([p for p in got if p[2] == "a"], [retired("a", i) for i in range(5)])
        self.assertEqual([p for p in got if p[2] == "b"], [retired("b", i) for i in range(25)])

    def test_the_thirty_follow_the_areas_mix_of_groups_and_sexes(self):
        # A: 60 % of its sample works; B: all pensioners, half of them men. Kept people hold every group.
        munis = {"A": {"sample": 1000, "strata": {"ocu:1:6": 600, "pens:2:6": 400},
                       "people": [worker("a", i) for i in range(15)] + [retired("a", i) for i in range(15)]},
                 "B": {"sample": 1000, "strata": {"pens:2:6": 500, "pens:2:1": 500},
                       "people": [retired("b", i, sex) for i in range(15) for sex in (WOMAN, MAN)]}}
        got = V.draw("x", ["A", "B"], munis)
        groups = Counter(V.stratum(p[0], p[1], p[4]) for p in got)
        # area: 600 workers, 900 women pensioners, 500 men pensioners of 2,000 → 9, 13.5, 7.5 of 30
        self.assertEqual(groups["ocu:1:6"], 9)
        self.assertIn(groups["pens:2:1"], (7, 8))
        self.assertEqual(sum(groups.values()), V.PER_CITY)

    def test_the_sets_share_out_sexes_and_groups_and_spread_repeated_cards(self):
        recs = ([["6", 7, "prov", 4, "ocu", "21", "others", "solo"]] * 9 + [["6", 14, "prov", 0, "pens", "", "", "solo"]] * 8
                + [["1", 2, "prov", -1, "", "", "", "hijo:ambos:0"]] * 4
                + [["1", 9 + k, "esp", 2, "ocu", "71", "own", "pareja"] for k in range(9)])
        got = V.spread(recs, "x")
        self.assertEqual(got, V.spread(recs, "x"))
        self.assertEqual(sorted(got), sorted(recs))
        sets = [got[k * V.SHOWN:(k + 1) * V.SHOWN] for k in range(V.SETS)]
        drawn = Counter(map(tuple, recs))
        for s in sets:
            self.assertLessEqual(abs(sum(p[0] == MAN for p in s) - 13 / 3), 1)
            self.assertLessEqual(abs(sum(p[4] == "ocu" for p in s) - 18 / 3), 2)
            for card, n in Counter(map(tuple, s)).items():
                self.assertLessEqual(n, math.ceil(drawn[card] / V.SETS))
        self.assertEqual(V.spread(recs[:25], "x"), V.spread(recs[:20], "x"))  # whole sets only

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
        self.assertEqual(child["p"][1:3], [-1, -1])  # a child's card: who and household only

    def test_an_area_without_identified_municipalities_is_null(self):
        self.assertIsNone(doc()["cities"]["09059"])

    def test_the_file_is_the_same_on_every_build(self):
        self.assertEqual(plain(doc()), plain(doc()))


class SpainFileTest(unittest.TestCase):
    """sites/es/data/vecinos.json as built: no avoidable repeated card in a set, a sex split close to a third of the
    thirty, and each area's thirty near its employment rate."""

    @classmethod
    def setUpClass(cls):
        data = ROOT / "sites" / "es" / "data"
        cls.doc = json.loads((data / V.FILE).read_text())
        cls.cities = {c["id"]: c for c in json.loads((data / "cities.json").read_text())}

    def areas(self):
        for cid, c in self.doc["cities"].items():
            if c:
                card = lambda p: (p["sex"], tuple(p["p"]))  # noqa: E731
                yield cid, [[card(p) for p in c["people"][k * V.SHOWN:(k + 1) * V.SHOWN]] for k in range(V.SETS)], c

    def test_a_set_repeats_a_card_only_when_the_thirty_force_it(self):
        for cid, sets, _ in self.areas():
            drawn = Counter(p for s in sets for p in s)
            for s in sets:
                for card, n in Counter(s).items():
                    with self.subTest(city=cid):
                        self.assertLessEqual(n, math.ceil(drawn[card] / V.SETS))

    def test_each_set_has_close_to_a_third_of_each_sex(self):
        for cid, sets, _ in self.areas():
            women = sum(p[0] == "w" for s in sets for p in s)
            for s in sets:
                with self.subTest(city=cid):
                    self.assertLessEqual(abs(sum(p[0] == "w" for p in s) - women / V.SETS), 1)

    def test_each_areas_thirty_come_close_to_its_employment_rate(self):
        idle = {t["es"] for t in V.ACTIVITY.values()}  # the file holds the Spanish; the rest of «work» is a job
        work = {i for i, t in enumerate(self.doc["phrases"]["work"]) if t not in idle}
        for cid, _, c in self.areas():
            city = self.cities[cid]
            share = sum(p["p"][2] in work for p in c["people"]) / len(c["people"])
            with self.subTest(city=cid):
                self.assertAlmostEqual(share, city["employed"] / city["population"], delta=WORK_TOLERANCE)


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

    def test_an_area_with_fewer_whole_sets_passes(self):
        # a new release or a stricter rule can leave an area short: it keeps its whole sets (spread) and check agrees
        for n in (10, 20):
            with self.subTest(n=n):
                self.assertEqual(self.broken(lambda d: d["cities"]["01059"].__setitem__(
                    "people", d["cities"]["01059"]["people"][:n])), [])
        self.assertTrue(self.broken(lambda d: d["cities"]["01059"].__setitem__("people", [])))
        short = {**SRC, "municipalities": {"01059": {**SRC["municipalities"]["01059"],
                                                     "people": SRC["municipalities"]["01059"]["people"][:25]}}}
        built = plain(V.build_doc(short, CITIES, "INE 2021"))
        self.assertEqual(len(built["cities"]["01059"]["people"]), 20)
        self.assertEqual(V.problems(built, self.ids, FIGS), [])

    def test_failures(self):
        cases = {
            "no phrases": lambda d: d.pop("phrases"),
            "no eligible": lambda d: d["cities"]["01059"].pop("eligible"),
            "29 people": lambda d: d["cities"]["01059"]["people"].pop(),
            "40 people": lambda d: d["cities"]["01059"]["people"].extend(d["cities"]["01059"]["people"][:10]),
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
