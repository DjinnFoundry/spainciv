"""First names on the map (pipeline/build/spain_nombres.py; DECISIONS A248, A250, A251, E548-E551): the two lenses on a
toy world of Spain's 52 provinces, the stable colours of the newborn names and their tie and «leads only here», the
views per province from the community, the palette's limit, the game's candidates and their lower bound, the Unciv
spies, the Novedades item, check() on what it passes and fails, and the United States left as it was."""

import json
import re
from collections import Counter
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_nombres as N
from pipeline.build import spain_novedades as NV
from pipeline.build import unciv
from pipeline.build.game_copy import headline_problems
from pipeline.build.lenses import compact_by_state
from pipeline.core.lang import pick
from pipeline.core.paths import ROOT
from pipeline.sources.es.provinces import COMMUNITIES, COMMUNITY_OF, PROVINCES

CODES = sorted(PROVINCES)
BOYS = ["MATEO", "HUGO", "LEO", "LUCAS"] + [f"B{k}" for k in range(96)]
GIRLS = ["SOFIA", "LUCIA"] + [f"G{k}" for k in range(98)]
# The boys' leader of each community: MATEO most, HUGO in two, a tie in La Rioja (17), ANER only in País Vasco (16)
BOY_LEAD = {**{c: "MATEO" for c in COMMUNITIES}, "11": "HUGO", "12": "HUGO", "16": "ANER", "17": "TIE"}


def community_list(lead: str, names: list[str]) -> list[list]:
    if lead == "TIE":
        return [["LEO", 40], ["LUCAS", 40]] + [[n, 30 - k] for k, n in enumerate(names[4:12])]
    rest = [n for n in names if n != lead][:9]
    return [[lead, 50]] + [[n, 40 - k] for k, n in enumerate(rest)]


def babies(years=(2024, 2025), missing=("2025", "18", "m")) -> dict:
    """Two years; Ceuta's (18) boys' list of 2025 is one INE's file gets wrong (null, with its errata entry)."""
    spain = {str(y): {"m": {"total": 170_000, "top": [[n, 3000 - 10 * k] for k, n in enumerate(BOYS)]},
                      "f": {"total": 160_000, "top": [[n, 3000 - 10 * k] for k, n in enumerate(GIRLS)]}} for y in years}
    comms = {str(y): {c: {"m": {"total": 2000, "top": community_list(BOY_LEAD[c], BOYS)},
                          "f": {"total": 1900, "top": community_list("SOFIA", GIRLS)}} for c in COMMUNITIES}
             for y in years}
    y, c, s = missing
    comms[y][c][s]["top"] = None
    return {"vintage": "INE Estadística de nacimientos, names of the newborns 2024-2025", "years": list(years),
            "status": {"2024": "provisional"}, "spain": spain, "communities": comms,
            "errata": [{"year": 2025, "community": "18", "sex": "m", "what": "list", "published": "IRATI"}]}


PERIODS = [{"id": "pre1930", "to": 1929}, {"id": "1930", "from": 1930, "to": 1939}, {"id": "2010", "from": 2010, "to": 2019}]


def plist(names, cohort=10_000, start=500, step=5):
    return {"cohort": cohort, "top": [[n, start - step * k, round((start - step * k) * 1000 / cohort, 1)]
                                      for k, n in enumerate(names)]}


def decades() -> dict:
    """Spain's fifty per period: a shared core, five names of each period's own; the provinces led by JOSE (most) or
    ANTONIO (Andalucía's eight) or a name of their own (Teruel, 44)."""
    core = [f"C{k}" for k in range(45)]
    spain = {s: {p["id"]: plist([f"{p['id'][:3].upper()}{s}{k}" for k in range(5)] + core, 1_000_000, 50_000, 500)
                 for p in PERIODS} for s in ("m", "f")}
    def lead(code):
        return "ANTONIO" if COMMUNITY_OF[code] == "01" else "TERUELO" if code == "44" else "JOSE"
    provinces = {c: {s: {p["id"]: plist([lead(c)] + core[:19]) for p in PERIODS} for s in ("m", "f")} for c in CODES}
    abroad = {s: {p["id"]: plist(["MOHAMED"] + core[:19]) for p in PERIODS} for s in ("m", "f")}
    return {"vintage": "INE Nombres más frecuentes por fecha de nacimiento (Censo anual de población), 1 January 2025",
            "date": "2025-01-01", "periods": PERIODS, "spain": spain, "provinces": provinces, "abroad": abroad}


def world() -> dict:
    """A hex per province, then the sea."""
    return {"states": [{"fips": c} for c in CODES], "owner": list(range(len(CODES))) + [-1]}


def lenses(b=None, d=None, default_period="2010"):
    orig = N.DEFAULT_PERIOD
    N.DEFAULT_PERIOD = default_period
    try:
        return {l["id"]: l for l in N.lenses(world(), b or babies(), d or decades())}
    finally:
        N.DEFAULT_PERIOD = orig


def assert_single_rule(test, data: dict, doc: dict) -> None:
    """«Encabeza solo aquí» means what its legend says: such a name never leads two communities in one year, and a name
    with its own colour does in some year."""
    wide = {s: set() for s in N.SEXES}
    for y in data["years"]:
        for s in N.SEXES:
            per = Counter(l for c in data["communities"][str(y)].values() if isinstance(l := N.leader(c[s]["top"]), str))
            wide[s] |= {n for n, k in per.items() if k > 1}
    for key, view in doc["views"].items():
        y, s = key.split("-")
        for code, k in view.items():
            if k is None:
                continue
            cat, lead = doc["categories"][s][k], N.leader(data["communities"][y][code][s]["top"])
            if cat["kind"] == N.SINGLE:
                test.assertNotIn(lead, wide[s], (key, code))
            elif cat["kind"] == "name":
                test.assertEqual(cat["name"], lead)
                test.assertIn(lead, wide[s], (key, code))


def assert_decade_single_rule(test, data: dict, doc: dict) -> None:
    """In a period view, «Encabeza solo aquí» is a name leading only that province; a coloured name leads two or more."""
    for key, view in doc["views"].items():
        pid, s = key.split("-")
        leads = {c: N.leader(p[s][pid]["top"]) for c, p in data["provinces"].items()}
        per = Counter(l for l in leads.values() if isinstance(l, str))
        for code, k in view["by_province"].items():
            kind = view["categories"][k]["kind"]
            if kind == N.SINGLE:
                test.assertEqual(per[leads[code]], 1, (key, code))
            elif kind == "name":
                test.assertGreater(per[leads[code]], 1, (key, code))


class BabiesTest(unittest.TestCase):
    def setUp(self):
        self.doc = N.babies_doc(babies())

    def cat(self, key, code):
        k = self.doc["views"][key][code]
        return None if k is None else self.doc["categories"][key[-1]][k]

    def test_the_most_leading_name_comes_first_with_a_full_colour_and_keeps_it(self):
        cats = self.doc["categories"]["m"]
        self.assertEqual([c["name"] for c in cats if c["kind"] == "name"], ["MATEO", "HUGO"])
        self.assertEqual(cats[0]["color"], N.PALETTE[0])
        self.assertEqual(self.doc["views"]["2024-m"]["01"], self.doc["views"]["2025-m"]["01"])

    def test_no_name_wears_a_neutral(self):
        neutrals = {N.TIE_COLOR, N.SINGLE_COLOR, "#b5ad9c"}  # the tie, «leads only here» and the surnames' grey
        self.assertFalse(neutrals & set(N.PALETTE))
        self.assertEqual(len(set(N.PALETTE)), len(N.PALETTE))

    def test_a_tie_and_a_name_that_leads_only_one_community(self):
        self.assertEqual(self.cat("2025-m", "17")["kind"], N.TIE)
        self.assertEqual(self.cat("2025-m", "16")["kind"], N.SINGLE)
        self.assertEqual(pick(self.cat("2025-m", "16")["name"], "es"), "Encabeza solo aquí")
        self.assertEqual(pick(self.cat("2025-m", "16")["description"], "es"),
                         "Un nombre que ningún año encabeza dos comunidades a la vez; el recuadro dice cuál")

    def test_a_name_that_leads_two_communities_in_one_year_keeps_its_colour_where_it_leads_one(self):
        b = babies()
        b["communities"]["2024"]["12"]["m"]["top"] = community_list("MATEO", BOYS)  # HUGO leads only 11 in 2024
        doc = N.babies_doc(b)
        self.assertEqual(doc["categories"]["m"][doc["views"]["2024-m"]["11"]]["name"], "HUGO")
        assert_single_rule(self, b, doc)

    def test_the_single_rule_holds_on_the_toy(self):
        assert_single_rule(self, babies(), self.doc)

    def test_a_list_inines_file_gets_wrong_is_null(self):
        self.assertIsNone(self.doc["views"]["2025-m"]["18"])
        self.assertIsNotNone(self.doc["views"]["2024-m"]["18"])
        self.assertIsNone(self.doc["communities"]["2025"]["18"]["m"]["top"])

    def test_the_name_table_holds_every_name_once(self):
        names = self.doc["names"]
        self.assertEqual(len(names), len(set(names)))
        top = self.doc["communities"]["2025"]["01"]["m"]["top"]
        self.assertEqual(names[top[0][0]], "MATEO")

    def test_too_many_names_to_colour_fail(self):
        b = babies()
        many = [f"N{k}" for k in range(len(N.PALETTE) + 1)]
        codes = sorted(COMMUNITIES)
        for k, n in enumerate(many):  # each leads two communities in its own year
            y = str(2000 + k)
            b["spain"][y] = b["spain"]["2025"]
            b["communities"][y] = {c: {"m": {"total": 2000, "top": community_list(
                n if c in codes[:2] else "MATEO", [n] + BOYS)}, "f": b["communities"]["2025"][c]["f"]} for c in codes}
        b["years"] = sorted(int(y) for y in b["communities"])
        with self.assertRaisesRegex(ValueError, "palette"):
            N.babies_doc(b)


class DecadesTest(unittest.TestCase):
    def setUp(self):
        self.doc = N.decades_doc(decades())

    def test_views_colour_per_view_and_cover_every_province(self):
        v = self.doc["views"]["2010-m"]
        self.assertEqual([c["name"] for c in v["categories"] if c["kind"] == "name"], ["JOSE", "ANTONIO"])
        self.assertEqual(sorted(v["by_province"]), CODES)
        self.assertEqual(v["categories"][v["by_province"]["44"]]["kind"], N.SINGLE)
        self.assertEqual(pick(v["categories"][v["by_province"]["44"]]["description"], "es"),
                         "Un nombre que en este periodo encabeza solo esta provincia; el recuadro dice cuál")
        self.assertEqual(v["categories"][v["by_province"]["51"]]["name"], "JOSE")  # Ceuta
        assert_decade_single_rule(self, decades(), self.doc)

    def test_a_name_coloured_in_the_babies_lens_keeps_its_colour(self):
        fixed = {"m": {"ANTONIO": N.PALETTE[0]}}  # ANTONIO wears the colour JOSE would take
        cats = N.decades_doc(decades(), fixed)["views"]["2010-m"]["categories"]
        colour = {c["name"]: c["color"] for c in cats if c["kind"] == "name"}
        self.assertEqual(colour, {"JOSE": N.PALETTE[1], "ANTONIO": N.PALETTE[0]})

    def test_each_period_carries_its_texts_and_each_view_its_heading(self):
        texts = {p["id"]: {k: pick(p[k], lang) for k in ("label", "when", "short") for lang in ("es",)} | {
            f"{k}.en": pick(p[k], "en") for k in ("label", "when", "short")} for p in self.doc["periods"]}
        self.assertEqual(texts["pre1930"], {"label": "antes de 1930", "when": "antes de 1930", "short": "< 1930",
                                            "label.en": "before 1930", "when.en": "before 1930", "short.en": "< 1930"})
        self.assertEqual(texts["1930"], {"label": "los años treinta", "when": "en los años treinta", "short": "años 30",
                                         "label.en": "the 1930s", "when.en": "in the 1930s", "short.en": "1930s"})
        self.assertEqual(texts["2010"]["when"], "en los años 2010")
        r = N.period_texts({"id": "2020", "from": 2020, "to": 2024})
        self.assertEqual((pick(r["label"], "es"), pick(r["when"], "es"), pick(r["when"], "en"), pick(r["short"], "es")),
                         ("2020-2024", "entre 2020 y 2024", "between 2020 and 2024", "2020-24"))
        self.assertEqual(pick(self.doc["views"]["pre1930-f"]["heading"], "es"),
                         "Nombre más frecuente, mujeres nacidas antes de 1930")
        for p in self.doc["periods"]:
            for s in N.SEXES:
                for lang in ("es", "en"):
                    h = pick(self.doc["views"][f"{p['id']}-{s}"]["heading"], lang)
                    self.assertNotRegex(h, r"\b(en antes|in before|en entre|in between|en en)\b", h)

    def test_permille_in_tenths_and_ten_names_kept_per_province(self):
        top = self.doc["provinces"]["44"]["m"]["2010"]["top"]
        self.assertEqual(len(top), N.PROVINCE_KEEP)
        self.assertEqual(top[0][1:], [500, 500])  # 50.0 ‰
        self.assertEqual(len(self.doc["spain"]["m"]["2010"]["top"]), 50)

    def test_quiz_candidates_score_against_the_fiftieth_where_absent(self):
        q = self.doc["quiz"]["2010-m"]
        self.assertEqual(len(q), N.QUIZ_N)
        names = [self.doc["names"][i] for i, _ in q]
        self.assertEqual(names[:5], [f"201m{k}" for k in range(5)])  # the period's own five lead
        # 201m0: 50.0 ‰ here; elsewhere outside the fifty, so the other periods' fiftieth (25.5 ‰): 50 ÷ 25.5
        self.assertEqual(q[0][1], round(50.0 / 25.5 * 1000))
        self.assertEqual(set(self.doc["quiz"]), {f"{p['id']}-{s}" for p in PERIODS for s in "mf"})


class LensesTest(unittest.TestCase):
    def setUp(self):
        self.lenses = lenses()

    def test_two_lenses_in_people_on_their_default_views(self):
        b, d = self.lenses[N.BABY_LENS], self.lenses[N.DECADE_LENS]
        for l in (b, d):
            self.assertEqual((l["group"], l["icon"], l["higher_is"], l["format"], l["values_by"], l["hide_empty"]),
                             ("people", "l-surname", "neutral", "category", "state", True))
        doc = N.babies_doc(babies())
        want = [doc["views"]["2025-m"][COMMUNITY_OF[c]] for c in CODES] + [None]
        self.assertEqual(b["values"], want)
        self.assertEqual(pick(b["heading"], "es"), "Nombre más puesto a los niños, 2025")
        self.assertEqual(pick(d["heading"], "en"), "Most frequent name, men born in the 2010s")

    def test_the_provisional_years_are_named(self):
        self.assertIn("Los datos de 2024 son provisionales según el INE.", pick(self.lenses[N.BABY_LENS]["description"], "es"))
        self.assertIn("nunca encabezan dos comunidades el mismo año", pick(self.lenses[N.BABY_LENS]["description"], "es"))

    def test_without_a_provisional_year_the_sentence_goes(self):
        b = babies()
        b["status"] = {"2024": "definitive"}
        desc = lenses(b)[N.BABY_LENS]["description"]
        for lang in ("es", "en"):
            self.assertNotIn("provisional", pick(desc, lang))
            self.assertNotIn(" .", pick(desc, lang))

    def test_the_decade_lens_heading_is_its_views(self):
        d = self.lenses[N.DECADE_LENS]
        self.assertEqual(d["heading"], N.decades_doc(decades())["views"]["2010-m"]["heading"])
        self.assertEqual(pick(d["heading"], "es"), "Nombre más frecuente, hombres nacidos en los años 2010")


class SpiesTest(unittest.TestCase):
    def test_five_names_of_each_sex_in_ines_capitals(self):
        names = N.spy_names(babies(), "01")
        self.assertEqual(names[:2], ["MATEO", "HUGO"])
        self.assertEqual(len(names), 10)
        self.assertEqual(names[5], "SOFIA")
        self.assertEqual(N.spy_names(babies(), "18"), ["SOFIA", "LUCIA", "G0", "G1", "G2"])  # Ceuta's boys: no list

    def test_nation_json_writes_spy_names_only_when_given(self):
        args = ("Andalucía", (1, 2, 3), (4, 5, 6), ["Sevilla"])
        self.assertNotIn("spyNames", unciv.nation_json(*args))
        self.assertEqual(unciv.nation_json(*args, spy_names=("MATEO",))["spyNames"], ["MATEO"])
        self.assertNotIn("spyNames", unciv.nation_json("Ceuta", (1, 2, 3), (4, 5, 6), ["Ceuta"], city_state_type="Maritime"))

    UNCIV = ROOT / "sites" / "es" / "data" / "unciv.json"

    @unittest.skipUnless(UNCIV.exists(), "unciv.json is not built")
    def test_the_built_nations(self):
        nations = json.loads(self.UNCIV.read_text())["summary"]["nations"]
        majors = [n for n in nations if not n["city_state"]]
        self.assertEqual(len(majors), 17)
        for n in majors:
            self.assertEqual(len(n["spy_names"]), 10, n["name"])
            self.assertFalse(any(re.search(r"\d", s) for s in n["spy_names"]), n["name"])
        self.assertTrue(all("spy_names" not in n for n in nations if n["city_state"]))


INDEX = {c: k for k, c in enumerate(CODES)}  # province code → world.json state, as world() lays them out


class NovedadesTest(unittest.TestCase):
    def test_a_first_names_line_lights_the_provinces_it_leads(self):
        it = NV.nombres(babies(), INDEX)
        boys = it["lines"][0]["states"]  # MATEO leads every community but 11, 12, 16, 17 and Ceuta's missing list
        self.assertIn(INDEX["28"], boys)
        self.assertNotIn(INDEX["06"], boys)  # Badajoz: Extremadura (11) is HUGO's
        self.assertNotIn(INDEX["51"], boys)

    def test_a_first_name_tied_for_first_lights_the_community_too(self):
        b = babies()
        b["communities"]["2025"]["11"]["m"]["top"] = [["HUGO", 50], ["MATEO", 50], ["LEO", 40]]  # INE lists HUGO first
        boys = NV.nombres(b, INDEX)["lines"][0]["states"]
        self.assertIn(INDEX["06"], boys)

    def test_the_item_follows_the_headline_rules(self):
        it = NV.nombres(babies(), INDEX)
        self.assertEqual((it["id"], it["date"], it["previous_date"]), ("nombres-2025", "2025-12-31", "2024-12-31"))
        for lang in ("es", "en"):
            self.assertEqual(headline_problems(it["title"][lang], lang), [], it["title"][lang])
        self.assertEqual(it["title"]["es"], "Los nombres más puestos en 2025: MATEO a los niños y SOFIA a las niñas")
        self.assertIn("también el más puesto en 2024", it["lines"][0]["text"]["es"])
        self.assertEqual(it["open"], {"lens": N.BABY_LENS, "nombres": "2025-m"})  # the view the title opens

    def test_a_new_leader_and_a_climber(self):
        b = babies()
        top = b["spain"]["2025"]["m"]["top"]
        top[0][0], top[1][0] = top[1][0], top[0][0]  # HUGO first in 2025
        top[5][0], top[60][0] = top[60][0], top[5][0]  # B56 from place 61 to 6
        it = NV.nombres(b, INDEX)
        texts = [l["text"]["es"] for l in it["lines"]]
        self.assertIn("en 2024 el más puesto fue MATEO", texts[0])
        self.assertEqual(texts[1], "Niños, el que más sube entre los diez primeros: B56, del puesto 61 al 6")
        self.assertEqual(texts[3], "Niñas: los diez primeros, en el mismo orden que en 2024")

    def test_one_year_gives_no_item(self):
        self.assertIsNone(NV.nombres(babies(years=(2025,)), INDEX))


class CheckTest(unittest.TestCase):
    def run_check(self, edit=None, files=None):
        b, d = babies(), decades()
        ls = list(lenses(b, d).values())
        w = world()
        compact_by_state(ls, w["owner"], len(w["states"]))
        files = {"lenses.json": {"lenses": ls}, "world.json": w,
                 "nombres_bebes.json": N.babies_doc(b), "nombres_decadas.json": N.decades_doc(d)}
        files = json.loads(json.dumps(files))
        if edit:
            edit(files)
        with tempfile.TemporaryDirectory() as tmp, countries.using("es"):
            for name, doc in files.items():
                if doc is not None:
                    (Path(tmp) / name).write_text(json.dumps(doc))
            return N.check(tmp)

    def assertFails(self, lines, text):
        self.assertTrue(any(level == "FAIL" and text in msg for level, msg in lines), lines)

    def lens(self, files, lid):
        return next(l for l in files["lenses.json"]["lenses"] if l["id"] == lid)

    def test_the_built_files_pass(self):
        self.assertEqual([level for level, _ in self.run_check()], ["PASS"])

    def test_without_the_files_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(lambda f: f.update({"nombres_bebes.json": None}))], ["NOTE"])

    def test_a_missing_lens_fails(self):
        self.assertFails(self.run_check(lambda f: f["lenses.json"]["lenses"].pop()), "lacks nombre_decada")

    def test_a_province_with_another_value_fails(self):
        self.assertFails(self.run_check(lambda f: self.lens(f, N.BABY_LENS)["values"].__setitem__(0, 9)),
                         "nombre_bebes: 1 hexes")

    def test_a_view_without_a_community_fails(self):
        self.assertFails(self.run_check(lambda f: f["nombres_bebes.json"]["views"]["2024-f"].pop("19")), "18 communities")

    def test_a_gap_in_the_years_fails(self):
        self.assertFails(self.run_check(lambda f: f["nombres_bebes.json"].update(years=[2023, 2025])), "gap")

    def test_missing_game_candidates_fail(self):
        self.assertFails(self.run_check(lambda f: f["nombres_decadas.json"]["quiz"]["2010-f"].pop()), "candidates")

    def test_the_united_states_has_nothing_to_check(self):
        with countries.using("us"):
            self.assertEqual(N.check("/nonexistent"), [])


BUILT = ROOT / "sites" / "es" / "data" / "nombres_decadas.json"


@unittest.skipUnless(BUILT.exists(), "nombres_decadas.json is not built")
class BuiltTest(unittest.TestCase):
    def test_susana_leads_the_1970s_women(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual(d["names"][d["quiz"]["1970-f"][0][0]], "SUSANA")

    def test_the_single_rule_holds_on_the_built_views(self):
        from pipeline.core.store import load_interim
        try:
            with countries.using("es"):
                data_b, data_d = load_interim(N.BABIES), load_interim(N.DECADES)
        except FileNotFoundError:
            self.skipTest("the interims are not processed")
        assert_single_rule(self, data_b, json.loads((BUILT.parent / "nombres_bebes.json").read_text()))
        assert_decade_single_rule(self, data_d, json.loads(BUILT.read_text()))

    def test_the_lenses_open_on_the_latest_year(self):
        b = json.loads((BUILT.parent / "nombres_bebes.json").read_text())
        lens = next(l for l in json.loads((BUILT.parent / "lenses.json").read_text())["lenses"] if l["id"] == N.BABY_LENS)
        self.assertIn(str(b["years"][-1]), lens["heading"])


class WebRulesTest(unittest.TestCase):
    def test_a_decade_is_a_time_not_a_figure(self):
        from pipeline.build.game_copy import web_problems
        self.assertEqual(web_problems("JOSE es el nombre de casi el 6 % de los hombres nacidos en los años setenta.", "es"), [])
        self.assertEqual(web_problems("JOSE is the name of almost 6% of the men born in the 1970s.", "en"), [])
        self.assertEqual(web_problems("MARIA, en los años 2010, casi el 6 %.", "es"), [])
        self.assertEqual(web_problems("MARIA, born before 1930, almost 6%.", "en"), [])
        self.assertEqual(web_problems("Treinta nombres, casi el 6 %.", "es"), ["2 numbers"])  # a count still counts


class UnitedStatesTest(unittest.TestCase):
    def test_spains_builder_is_spains_only(self):
        self.assertEqual(N.COUNTRIES, ("es",))
        from pipeline.build import spain
        self.assertTrue(set(N.SOURCES) <= set(spain.REQUIRES))


if __name__ == "__main__":
    unittest.main()
