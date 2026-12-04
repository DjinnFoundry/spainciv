"""The days a fiesta falls on, read from its source's date text (pipeline/build/fiesta_days.py, DECISIONS F220), and
fiestas.json's `days` and `days_years` (pipeline/build/spain_fiesta.py)."""

import datetime as dt
import json
import unittest

from pipeline.build import fiesta_days as F
from pipeline.build import spain_fiesta
from pipeline.core.paths import ROOT
from pipeline.sources.es.fiestas_autonomicas import months

FIXTURE = ROOT / "tests" / "fixtures" / "fiesta_days.json"
BUILT = ROOT / "sites" / "es" / "data" / "fiestas.json"
YEARS = [2026, 2027, 2028]


def one(when, years=YEARS):
    return F.days(when, years)


class EasterTest(unittest.TestCase):
    def test_known_easters(self):
        known = {2026: (4, 5), 2027: (3, 28), 2028: (4, 16), 2019: (4, 21), 2000: (4, 23), 1818: (3, 22), 2038: (4, 25)}
        for year, (m, d) in known.items():
            self.assertEqual(F.easter(year), dt.date(year, m, d), year)


class RulesTest(unittest.TestCase):
    def test_fixed_days_and_ranges(self):
        self.assertEqual(one("Del 30 de noviembre al 8 de diciembre", [2026]), [["2026-11-30", "2026-12-08"]])
        self.assertEqual(one("Agosto: 12 a 20", [2027]), [["2027-08-12", "2027-08-20"]])
        self.assertEqual(one("Septiembre: 7a9", [2026]), [["2026-09-07", "2026-09-09"]])
        self.assertEqual(one("31 de agosto, 1, 2 y 3 de septiembre", [2026]), [["2026-08-31", "2026-09-03"]])
        self.assertEqual(one("2 y 8 de Septiembre", [2026]), [["2026-09-02", "2026-09-02"], ["2026-09-08", "2026-09-08"]])
        self.assertEqual(one("Siete de septiembre", [2026]), [["2026-09-07", "2026-09-07"]])

    def test_galician_and_catalan_months(self):
        self.assertEqual(one("15 de xullo", [2026]), [["2026-07-15", "2026-07-15"]])
        self.assertEqual(one("del 3 al 5 de març", [2026]), [["2026-03-03", "2026-03-05"]])

    def test_a_range_across_the_new_year_ends_in_the_next(self):
        self.assertEqual(one("entre el 13 de diciembre y el 6 de enero", [2026]), [["2026-12-13", "2027-01-06"]])
        self.assertEqual(one("Diciembre-Enero: Desde 1er domingo de diciembre hasta 2º domingo de enero", [2026]),
                         [["2026-12-06", "2027-01-10"]])

    def test_an_edition_only_in_its_own_year(self):
        text = "13 de febrero de 2026 - 18 de febrero de 2026"
        self.assertEqual(one(text), [["2026-02-13", "2026-02-18"]])
        self.assertEqual(one(text, [2027, 2028]), [])
        self.assertEqual(one("8 de noviembre de 2025 - 8 de noviembre de 2025"), [])

    def test_nth_and_last_weekday_of_a_month(self):
        self.assertEqual(one("Último domingo de septiembre", [2026]), [["2026-09-27", "2026-09-27"]])
        self.assertEqual(one("Mayo: Segundo domingo", [2026]), [["2026-05-10", "2026-05-10"]])
        self.assertEqual(one("1er domingo de octubre", [2026]), [["2026-10-04", "2026-10-04"]])
        self.assertEqual(one("Agosto: penúltimo sábado", [2026]), [["2026-08-22", "2026-08-22"]])

    def test_a_weekday_after_before_or_nearest_a_date(self):
        # 15 August 2027 is a Sunday: «siguiente» is the next one, «más próximo» the day itself.
        self.assertEqual(one("Domingo siguiente al 15 de agosto", [2027]), [["2027-08-22", "2027-08-22"]])
        self.assertEqual(one("Domingo más próximo al 15 de agosto", [2027]), [["2027-08-15", "2027-08-15"]])
        self.assertEqual(one("Domingo anterior al 5 de octubre", [2026]), [["2026-10-04", "2026-10-04"]])
        # 23 April 2026 is a Thursday: the Sunday three days on, not the one four days back.
        self.assertEqual(one("Domingo mas próximo al 23 de Abril", [2026]), [["2026-04-26", "2026-04-26"]])
        self.assertEqual(one("Martes siguiente al domingo despues del 8 de septiembre", [2026]),
                         [["2026-09-15", "2026-09-15"]])

    def test_easter_days(self):
        e = F.easter(2026)
        cases = {"domingo de ramos": -7, "Jueves Santo": -3, "Viernes de Semana Santa": -2, "Sábado de gloria": -1,
                 "domingo de Pascua": 0, "Lunes de Pascua": 1, "Martes de Pascua": 2, "Lunes de Pentecostes": 50,
                 "Fecha variable. Domingo de Petencostés": 49, "miércoles de ceniza": -46,
                 "Martes de carnaval. Fecha variable.": -47, "Domingo de carnaval": -49, "el Viernes de Dolores": -9,
                 "Domingo de Corpus": 63, "48 días después del domingo de Resurrección": 48,
                 "El sábado, 40 días antes de Jueves Santo": -43}
        for text, off in cases.items():
            d = (e + dt.timedelta(days=off)).isoformat()
            self.assertEqual(one(text, [2026]), [[d, d]], text)

    def test_holy_week_is_palm_sunday_to_easter_sunday(self):
        self.assertEqual(one("Semana Santa", [2027]), [["2027-03-21", "2027-03-28"]])
        self.assertEqual(one("desde el Domingo de Ramos hasta el de Resurrección", [2027]), [["2027-03-21", "2027-03-28"]])

    def test_year_filters(self):
        self.assertEqual(one("Domingo próximo al 14 de septiembre (años pares)"),
                         [["2026-09-13", "2026-09-13"], ["2028-09-17", "2028-09-17"]])
        self.assertEqual(one("Primer domingo de mayo (años impares)"), [["2027-05-02", "2027-05-02"]])
        self.assertEqual(one("Primer domingo de Agosto, los años terminados en 0 ó 5."), [])
        self.assertEqual(one("Primer domingo de Agosto, los años terminados en 0 ó 5.", [2030]),
                         [["2030-08-04", "2030-08-04"]])

    def test_texts_joined_by_semicolons_are_united(self):
        self.assertEqual(one("Viernes de Semana Santa; Semana Santa", [2026]), [["2026-03-29", "2026-04-05"]])
        self.assertEqual(one("Mayo-Junio: Lunes de Pentecostés; Septiembre: 8", [2026]),
                         [["2026-05-25", "2026-05-25"], ["2026-09-08", "2026-09-08"]])

    def test_an_apposition_names_the_feast_but_may_not_qualify_the_day(self):
        self.assertEqual(one("El 4 de diciembre, festividad de Santa Bárbara, patrona de la ciudad", [2026]),
                         [["2026-12-04", "2026-12-04"]])
        self.assertEqual(one("Último Domingo de Agosto (siempre que no coincida con el último día del mes)"), [])
        self.assertEqual(one("Junio: 16 de junio o domingo siguiente si el primeiro no coincide en domingo"), [])

    def test_forty_days_before_is_a_loose_phrase(self):
        # «40 días antes»: before Lent, not a count (the Carnival of Épila ran 12-22 February 2026); a stated weekday
        # that agrees reads it as a count, one that disagrees gives nothing.
        self.assertEqual(one("40 días antes de Jueves Santo"), [])
        self.assertEqual(one("El domingo, 40 días antes de Jueves Santo", [2026]), [])
        self.assertEqual(one("41 días antes de Jueves Santo", [2026]), [["2026-02-20", "2026-02-20"]])

    def test_a_text_contradicting_its_official_page_stays_month_only(self):
        # Morisma de Aínsa: its source says odd years; Turismo de Aragón and Patrimonio Cultural de Aragón, even ones.
        self.assertEqual(one("Domingo próximo al 14 Septiembre (años impares)"), [])
        self.assertIn(F.normalise("Domingo próximo al 14 Septiembre (años impares)"), F.CONTRADICTED)

    def test_a_hedge_in_the_apposition_gives_no_days(self):
        for word in ("aproximadamente", "normalmente", "habitualmente", "aunque", "suele", "dependiendo"):
            self.assertEqual(one(f"El 4 de diciembre, {word} festividad de Santa Bárbara", [2026]), [], word)

    def test_what_needs_local_knowledge_stays_month_only(self):
        for text in ("Corpus Christi", "Domingo siguiente al Corpus", "Martes anterior a la Ascension",
                     "Primer fin de semana de agosto", "A mediados de agosto de cada año", "aprox del 18 de julio al 20 de julio",
                     "Agosto: Variable", "Cada 7 años. Del 16 al 26 de septiembre", "Carnaval", "Verano",
                     "Sábado siguiente a San Pedro.", None, ""):
            self.assertEqual(one(text), [], text)

    def test_the_window_is_the_vintage_year_and_two_more(self):
        self.assertEqual(F.window("turismo.gob.es, 2026-11-26; 2026-11-27"), [2026, 2027, 2028])
        with self.assertRaises(ValueError):
            F.window("sin fecha")


class FixtureTest(unittest.TestCase):
    """tests/fixtures/fiesta_days.json is the reviewed reading of every distinct date text: a change to the parser
    shows up as a diff of it."""

    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text())

    def test_every_text_reads_as_reviewed(self):
        years = self.fixture["years"]
        for when, expect in self.fixture["days"].items():
            self.assertEqual(F.days(when, years), expect, when)

    @unittest.skipUnless(BUILT.exists(), "sites/es/data/fiestas.json is not built")
    def test_the_fixture_has_every_text_of_the_built_data(self):
        built = {f["when"] for f in json.loads(BUILT.read_text())["fiestas"] if f["when"]}
        self.assertEqual(built, set(self.fixture["days"]))

    def test_each_day_falls_near_a_month_the_text_names(self):
        # Outside Easter, a day is in a month the text names, or within a week of one (a Sunday before the 5th).
        for when, ranges in self.fixture["days"].items():
            if F.easter_tied(when):
                continue
            named = months(when)
            for r in ranges:
                for iso in r:
                    d = dt.date.fromisoformat(iso)
                    near = {(d + dt.timedelta(days=k)).month for k in range(-7, 8)}
                    self.assertTrue(d.month in named or near & set(named), f"{when}: {iso} not in {named}")


class CalendarTest(unittest.TestCase):
    FIESTA = {"name": "Fiesta", "category": "autonomica", "declaration": None, "community": "Galicia", "place": "A",
              "municipalities": ["15030"], "when": "Agosto: 15", "months": [8]}

    def test_the_calendar_writes_days_and_their_years(self):
        doc = spain_fiesta.fiesta_calendar([self.FIESTA, {**self.FIESTA, "when": None, "months": []}], [[1], [2]],
                                           "turismo.gob.es, 2026-11-26; 2026-11-27")
        self.assertEqual(doc["days_years"], YEARS)
        self.assertEqual(doc["fiestas"][0]["days"], [[f"{y}-08-15", f"{y}-08-15"] for y in YEARS])
        self.assertEqual(doc["fiestas"][1]["days"], [])
        self.assertEqual(spain_fiesta.days_problems(doc), [])

    def test_bad_days_are_problems(self):
        doc = {"days_years": YEARS, "fiestas": [
            {**self.FIESTA, "days": [["2026-13-01", "2026-13-02"]]},
            {**self.FIESTA, "days": [["2026-08-16", "2026-08-15"]]},
            {**self.FIESTA, "days": [["2029-08-15", "2029-08-15"]]},
            {**self.FIESTA, "when": None, "days": [["2026-08-15", "2026-08-15"]]},
        ]}
        got = spain_fiesta.days_problems(doc)
        self.assertEqual(len(got), 4, got)
        self.assertIn("malformed", got[0])
        self.assertIn("starts after it ends", got[1])
        self.assertIn("starts outside", got[2])
        self.assertIn("without a date text", got[3])

    @unittest.skipUnless(BUILT.exists(), "sites/es/data/fiestas.json is not built")
    def test_check_passes_on_the_built_data(self):
        got = spain_fiesta.check(BUILT.parent)
        self.assertEqual([lvl for lvl, _ in got], ["PASS"], got)
        self.assertIn("with a day in each year 2026:", got[0][1])


if __name__ == "__main__":
    unittest.main()
