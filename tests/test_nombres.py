"""First names on the map (pipeline/build/spain_nombres.py; DECISIONS A248, A250, A251, E548-E551): the two lenses on a
toy world of Spain's 52 provinces, the stable colours of the newborn names and their tie and «leads only here», the
views per province from the community, the palette's limit, the game's candidates and their lower bound, the Unciv
spies, the Novedades item, check() on what it passes and fails, and the United States left as it was."""

import json
import re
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


class BabiesTest(unittest.TestCase):
    def setUp(self):
        self.doc = N.babies_doc(babies())

    def cat(self, key, code):
        k = self.doc["views"][key][code]
        return None if k is None else self.doc["categories"][key[-1]][k]

    def test_the_most_leading_name_takes_the_quiet_colour_and_keeps_it(self):
        cats = self.doc["categories"]["m"]
        self.assertEqual([c["name"] for c in cats if c["kind"] == "name"], ["MATEO", "HUGO"])
        self.assertEqual(cats[0]["color"], N.PALETTE[0])
        self.assertEqual(self.doc["views"]["2024-m"]["01"], self.doc["views"]["2025-m"]["01"])

    def test_a_tie_and_a_name_that_leads_only_one_community(self):
        self.assertEqual(self.cat("2025-m", "17")["kind"], N.TIE)
        self.assertEqual(self.cat("2025-m", "16")["kind"], N.SINGLE)
        self.assertEqual(pick(self.cat("2025-m", "16")["name"], "es"), "Encabeza solo aquí")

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
        self.assertEqual(v["categories"][v["by_province"]["51"]]["name"], "JOSE")  # Ceuta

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
        self.assertIn("2024 son datos provisionales", pick(self.lenses[N.BABY_LENS]["description"], "es"))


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

    def test_the_item_follows_the_headline_rules(self):
        it = NV.nombres(babies(), INDEX)
        self.assertEqual((it["id"], it["date"], it["previous_date"]), ("nombres-2025", "2025-12-31", "2024-12-31"))
        for lang in ("es", "en"):
            self.assertEqual(headline_problems(it["title"][lang], lang), [], it["title"][lang])
        self.assertEqual(it["title"]["es"], "Los nombres más puestos en 2025: MATEO a los niños y SOFIA a las niñas")
        self.assertIn("también el más puesto en 2024", it["lines"][0]["text"]["es"])
        self.assertEqual(it["open"], {"lens": N.BABY_LENS, "nombres": "2025-f"})

    def test_a_new_leader_and_a_climber(self):
        b = babies()
        top = b["spain"]["2025"]["m"]["top"]
        top[0][0], top[1][0] = top[1][0], top[0][0]  # HUGO first in 2025
        top[5][0], top[60][0] = top[60][0], top[5][0]  # B56 from place 61 to 6
        it = NV.nombres(b, INDEX)
        texts = [l["text"]["es"] for l in it["lines"]]
        self.assertIn("en 2024 el más puesto fue MATEO", texts[0])
        self.assertEqual(texts[1], "Más sube entre los diez primeros: B56, del puesto 61 al 6")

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

    def test_the_lenses_open_on_the_latest_year(self):
        b = json.loads((BUILT.parent / "nombres_bebes.json").read_text())
        lens = next(l for l in json.loads((BUILT.parent / "lenses.json").read_text())["lenses"] if l["id"] == N.BABY_LENS)
        self.assertIn(str(b["years"][-1]), lens["heading"])


class UnitedStatesTest(unittest.TestCase):
    def test_spains_builder_is_spains_only(self):
        self.assertEqual(N.COUNTRIES, ("es",))
        from pipeline.build import spain
        self.assertTrue(set(N.SOURCES) <= set(spain.REQUIRES))


if __name__ == "__main__":
    unittest.main()
