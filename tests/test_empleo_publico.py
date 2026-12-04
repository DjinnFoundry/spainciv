"""empleo_publico.json (pipeline/build/spain_empleo_publico.py) from the source fixtures (the hand-made EPSAP rows,
tests/fixtures/epsap, and the ECP excerpt filled up to 52 provinces, tests/fixtures/ine_ecp): the rates, the groups,
Spain with the staff abroad, the domains, the notes in both languages, check() on the good file and on each broken
one; and, when it has been built, Spain's file against the bulletin."""

import copy
import json
import re
import unittest

from pipeline.build import game_copy as copy_rules
from pipeline.build import spain_empleo_publico as B
from pipeline.build import builders_for
from pipeline.core.lang import Text
from pipeline.core.paths import ROOT
from pipeline.sources.es import epsap as E
from pipeline.sources.es import ine_ecp as P
from pipeline.sources.es.provinces import PROVINCES
from test_epsap import FIXTURE, PUBLISHED, TABLE
from test_ine_ecp import full

BUILT = ROOT / "sites/es/data/empleo_publico.json"
CODES = sorted(PROVINCES)
TOTALS = {c: sum(row) for c, row in TABLE.items()}


def payloads():
    parsed = E.parse(FIXTURE)
    E.verify(parsed, TABLE, PUBLISHED)
    corrections = E.correct(parsed)
    staff = {"vintage": "EPSAP, enero de 2026; microdatos del 17 de julio de 2026, PDF del 26 de agosto de 2026",
             "data": {"edition": E.EDITION, "updated": {"zip": "2026-07-17", "pdf": "2026-08-26"}, "dates": E.DATES,
                      "published": PUBLISHED, "table_1_6": TOTALS, "corrections": corrections,
                      "links": {"page": E.PAGE_URL, "zip": E.ZIP_URL, "pdf": E.PDF_URL, "licence": E.LICENCE_URL},
                      "credit": E.CREDIT, **{k: parsed[k] for k in ("provinces", "abroad")}}}
    population = {"vintage": "INE Estadística Continua de Población, 1 January 2026", "data": P.parse(full())}
    return staff, population


class DocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.staff, cls.population = payloads()
        cls.doc = B.doc(cls.staff, cls.population)

    def test_rates_are_people_over_residents(self):
        d = self.doc
        madrid = d["provinces"]["28"]
        self.assertEqual((madrid["pop"], madrid["total"]), (7162167, 427))
        self.assertEqual(madrid["rate"], round(427 / 7162167 * 1000, 1))
        soria = d["provinces"]["42"]
        self.assertEqual(soria["groups"], {"estado": 25, "comunidad": 40, "local": 11, "universidades": 0})
        self.assertEqual(soria["rates"], {"estado": round(25 / 90923 * 1000, 1), "comunidad": round(40 / 90923 * 1000, 1),
                                          "local": round(11 / 90923 * 1000, 1), "universidades": 0.0})
        ceuta = d["provinces"]["51"]
        self.assertEqual((ceuta["total"], ceuta["rate"]), (54, 54.0))  # 1,000 residents in the filled fixture

    def test_ceuta_and_melilla_have_no_local_rate(self):
        d = self.doc
        for code in ("51", "52"):
            self.assertIsNone(d["provinces"][code]["rates"]["local"], code)
        self.assertIsNotNone(d["spain"]["rates"]["local"])
        locals_ = [p["rates"]["local"] for c, p in d["provinces"].items() if c not in ("51", "52")]
        self.assertEqual(d["domain"]["local"], B.percentile_domain(locals_, log=False))

    def test_local_staff_in_ceuta_fails(self):
        staff, population = payloads()
        staff["data"]["provinces"]["51"]["groups"]["local"] = 1
        with self.assertRaisesRegex(ValueError, "NO_LOCAL is out of date"):
            B.doc(staff, population)

    def test_spain_adds_the_staff_abroad(self):
        d = self.doc
        self.assertEqual(d["abroad"], 12)
        self.assertEqual(d["spain"]["total"], 718)
        self.assertEqual(sum(p["total"] for p in d["provinces"].values()) + d["abroad"], 718)
        self.assertEqual(d["spain"]["pop"], self.population["data"]["spain"])
        self.assertEqual(d["spain"]["groups"]["universidades"], 102)

    def test_views_domains_and_universities_by_province(self):
        d = self.doc
        self.assertEqual(d["views"], ["todas", "estado", "comunidad", "local"])
        self.assertNotIn("universidades", d["views"])
        self.assertTrue(all(a < b for a, b in d["domain"].values()))
        self.assertEqual(d["universities_by_province"], {"01": 60, "28": 7, "46": 35})
        self.assertEqual(d["corrections"][0]["people"], 10)

    def test_notes_and_credit_in_both_languages(self):
        for k in B.NOTES:
            self.assertIsInstance(self.doc["notes"][k], Text, k)
        uni = self.doc["notes"]["universities"]
        self.assertIn("49 provincias no tienen ninguna", uni["es"])
        self.assertIn("El boletín pone la Universitat de València (10 personas) en Alicante", uni["es"])
        self.assertIn("The bulletin puts the Universitat de València (10 people) in Alicante", uni["en"])
        self.assertIn("la del País Vasco está toda en Álava", uni["es"])
        self.assertIn("se estima a partir de su afiliación", self.doc["notes"]["local_tgss"]["es"])
        self.assertIn("órganos constitucionales y sus equivalentes autonómicos", self.doc["notes"]["scope"]["es"])
        self.assertIn("la fecha general del recuento", self.doc["notes"]["denominator"]["es"])
        self.assertIn("The count is as of 1 January 2026", self.doc["notes"]["dates"]["en"])
        self.assertIn("12 personas del Estado", self.doc["notes"]["abroad"]["es"])
        self.assertIn("1 July 2025", self.doc["notes"]["dates"]["en"])
        self.assertIn("dato definitivo", self.doc["notes"]["denominator"]["es"])
        self.assertTrue(self.doc["credit"]["es"].startswith(E.CREDIT))
        self.assertIn(f"«{E.CREDIT}»", self.doc["credit"]["en"])
        self.assertIn("microdatos actualizados el 17 de julio de 2026, boletín en PDF el 26 de agosto de 2026",
                      self.doc["credit"]["es"])
        self.assertIn("microdata updated on 17 July 2026, PDF bulletin on 26 August 2026", self.doc["credit"]["en"])

    def test_no_text_puts_a_university_in_its_seat(self):
        texts = [json.dumps(self.doc, ensure_ascii=False)] + [
            (ROOT / "web/js/i18n" / part).read_text() for part in ("es/empleoPublico.js", "en/empleoPublico.js")]
        for text in texts:
            self.assertIsNone(re.search(r"\bsede\b|\bseat\b", text), text[:80])

    def test_share_words_pass_the_copy_rules(self):
        for g, text in self.doc["share_words"].items():
            for lang in ("es", "en"):
                self.assertEqual(copy_rules.web_problems(text[lang], lang), [], (g, text[lang]))

    def test_population_of_another_day_fails(self):
        staff, population = payloads()
        population["data"]["date"] = "2025-01-01"
        with self.assertRaisesRegex(ValueError, "the bulletin counts on 2026-01-01"):
            B.doc(staff, population)

    def test_spain_must_be_the_bulletins_total(self):
        staff, population = payloads()
        staff["data"]["published"] = {**PUBLISHED, "total": 719}
        with self.assertRaisesRegex(ValueError, "bulletin's total"):
            B.doc(staff, population)


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        staff, population = payloads()
        cls.doc = B.doc(staff, population)

    def fails(self, change, size=0):
        d = copy.deepcopy(self.doc)
        change(d)
        return [m for k, m in B.check_doc(d, PUBLISHED, TOTALS, size) if k == "FAIL"]

    def test_a_good_file_passes(self):
        self.assertEqual([k for k, _ in B.check_doc(self.doc, PUBLISHED, TOTALS)], ["NOTE", "PASS"])

    def test_each_broken_invariant(self):
        def drop_province(d):
            del d["provinces"]["42"]

        def groups_off(d):
            d["provinces"]["28"]["groups"]["estado"] += 1

        def functions_off(d):
            d["provinces"]["28"]["functions"]["ministerios"] -= 1
            d["provinces"]["28"]["functions"]["sanidad"] += 1

        def types_off(d):
            d["provinces"]["28"]["types"]["carrera"] += 1

        def abroad_off(d):
            d["abroad"] += 1

        def spain_off(d):
            for b in (d["spain"], d["provinces"]["28"]):
                b["total"] += 1
                b["groups"]["local"] += 1
                b["functions"]["ayuntamientos"] += 1
                b["types"]["otro"] += 1

        def rate_off(d):
            d["provinces"]["42"]["rate"] += 0.2

        def group_rate_off(d):
            d["provinces"]["42"]["rates"]["local"] += 0.2

        def negative(d):
            d["provinces"]["42"]["types"]["otro"] = -1

        def domain(d):
            d["domain"]["local"] = [5, 5]

        def note(d):
            d["notes"]["no_judgement"] = d["notes"]["no_judgement"]["es"]

        def credit(d):
            d["credit"] = Text(es="Datos del Ministerio", en="Ministry data")

        def ceuta_local(d):
            d["provinces"]["51"]["rates"]["local"] = 0.0

        def no_university_rate(d):
            del d["provinces"]["42"]["rates"]["universidades"]

        def moved_unsaid(d):
            d["corrections"] = []

        def unknown_correction(d):
            d["corrections"][0]["university"] = "OTRA"

        cases = {"not the 52": drop_province, "groups": groups_off, "functions of estado": functions_off,
                 "types": types_off, "abroad add up": abroad_off, "not the bulletin's": spain_off,
                 "rate is not": rate_off, "rate is not ": group_rate_off, "negative": negative,
                 "domain of local": domain, "note no_judgement": note, "credit line": credit,
                 "51: no local tier": ceuta_local, "not the four groups": no_university_rate,
                 "off the bulletin's Table 1.6": moved_unsaid, "without its note": unknown_correction}
        for want, change in cases.items():
            with self.subTest(want):
                got = self.fails(change)
                self.assertTrue(any(want.strip() in m for m in got), got)

    def test_size_budget(self):
        self.assertTrue(any("over the budget" in m for m in self.fails(lambda d: None, 10 ** 6)))

    def test_spain_only(self):
        self.assertIn("spain_empleo_publico", builders_for("es"))
        self.assertNotIn("spain_empleo_publico", builders_for("us"))


@unittest.skipUnless(BUILT.exists(), "empleo_publico.json not built")
class BuiltTest(unittest.TestCase):
    def test_spains_file(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual(sorted(d["provinces"]), CODES)
        self.assertEqual((d["spain"]["total"], d["spain"]["pop"], d["abroad"]), (3071725, 49618622, 9694))
        self.assertEqual(d["spain"]["rate"], 61.9)
        g = d["spain"]["groups"]
        self.assertEqual(g, {"estado": 543913, "comunidad": 1737553, "local": 594898, "universidades": 195361})
        self.assertEqual(d["provinces"]["42"]["groups"], {"estado": 1519, "comunidad": 5202, "local": 1793,
                                                         "universidades": 0})
        self.assertEqual(d["provinces"]["42"]["rate"], 93.6)
        self.assertEqual((d["provinces"]["08"]["rate"], d["provinces"]["51"]["rate"]), (44.1, 120.9))
        self.assertEqual(d["universities_by_province"]["01"], 7226)
        self.assertNotIn("48", d["universities_by_province"])
        self.assertEqual((d["universities_by_province"]["03"], d["universities_by_province"]["46"]), (7065, 14157))
        self.assertEqual((d["provinces"]["03"]["total"], d["provinces"]["46"]["total"]), (96107, 155160))
        self.assertEqual(d["corrections"], [{"university": "VALÈNCIA (ESTUDI GENERAL)", "from": "03", "to": "46",
                                             "people": 8602}])
        self.assertEqual([d["provinces"][c]["rates"]["local"] for c in ("51", "52")], [None, None])
        self.assertGreater(d["domain"]["local"][0], 0)
        self.assertEqual(d["population"], {"date": "2026-01-01", "label": "Definitivo"})


if __name__ == "__main__":
    unittest.main()
