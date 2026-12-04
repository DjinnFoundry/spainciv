"""The game writing of the Unciv mod (pipeline/build/game_copy.py, DECISIONS A128, E364-E366): the rounding helpers,
the popup check, and the built mod's popups and choices held to it in both languages."""

import re
import unittest

from pipeline import countries, play
from pipeline.build import game_copy as copy
from pipeline.build import unciv_events as ev

# Popups of the mod before the rewrite (2 December 2026): what the check exists to stop.
OLD = {
    "es": ("Una de tus ciudades quiere que su fiesta se declare de interés turístico. En España 15 comunidades "
           "autónomas han declarado 1162 fiestas de interés turístico, en 929 de los 8132 municipios; Illes Balears, "
           "País Vasco, Ceuta y Melilla no han declarado ninguna.",
           "Tu fiesta lleva 5 turnos o más con la declaración autonómica. La orden de fiestas de interés turístico pide "
           "cinco años con ella para solicitar la nacional (artículo 2), 20 impactos en medios de ámbito nacional y "
           "dedicar a promoción al menos el 10 % del presupuesto de la fiesta (artículo 4). De las 1.162 fiestas "
           "autonómicas, 120 tienen también declaración del Estado.",
           "El fuego se ha apagado. El EFFIS cartografió unas 104.896 ha quemadas por temporada: 10,5 por cada 100."),
    "en": ("In Spain 15 autonomous communities have declared 1,162 fiestas of tourist interest, in 929 of the 8,132 "
           "municipalities.",
           "Andalucía: 8,666,412 people in 785 municipalities.",
           "Balearic Islands, Basque Country, Ceuta and Melilla have declared none."),
}


class HelpersTest(unittest.TestCase):
    def test_about_rounds_to_one_significant_digit_or_two(self):
        self.assertEqual([copy.about(x) for x in (30.4, 8_666_412, 1_358_812, 593_964, 1.5, 7)],
                         [30, 9_000_000, 1_400_000, 600_000, 2, 7])

    def test_approx_says_which_side_the_round_figure_is(self):
        self.assertEqual(copy.approx(8_666_412, "es"), "casi nueve millones")
        self.assertEqual(copy.approx(1_013_529, "es"), "más de un millón")
        self.assertEqual(copy.approx(1_013_529, "en"), "over a million")
        self.assertEqual(copy.approx(30, "en"), "thirty")
        self.assertEqual(copy.approx(327_286, "es"), "más de 300.000")
        self.assertEqual(copy.of_people(7_137_031, "es"), "más de siete millones de personas")
        self.assertEqual(copy.of_people(593_964, "es"), "casi 600.000 personas")
        self.assertEqual(copy.of_people(593_964, "en"), "almost 600,000 people")

    def test_one_in_is_honest_or_fails(self):
        self.assertEqual(copy.one_in(929 / 8132, "es", feminine=False), "más o menos uno de cada nueve")
        self.assertEqual(copy.one_in(90 / 254, "en"), "roughly one in three")
        self.assertEqual(copy.one_in(120 / 1162, "es"), "más o menos una de cada diez")
        with self.assertRaisesRegex(ValueError, "too far"):
            copy.one_in(0.4, "es")  # one in two is 25 % off, one in three 17 %
        with self.assertRaises(ValueError):
            copy.one_in(0.7, "es")

    def test_the_gold_lines_say_once_and_the_speed(self):
        self.assertEqual(copy.pay_text(30)["es"],
                         "Pagas 30 de oro, una sola vez (a velocidad Normal; más en las partidas lentas y menos en las "
                         "rápidas).")
        self.assertEqual(copy.gain_text(60)["en"],
                         "You get 60 gold, once (at Standard speed; more in slower games, less in faster ones).")
        self.assertEqual(copy.pay_text(30, "Gold"), copy.pay_text(30))

    def test_the_culture_line(self):
        self.assertEqual(copy.pay_text(60, "Culture")["es"],
                         "Pagas 60 de cultura, una sola vez (a velocidad Normal; más en las partidas lentas y menos en "
                         "las rápidas).")
        self.assertEqual(copy.pay_text(60, "Culture")["en"],
                         "You pay 60 culture, once (at Standard speed; more in slower games, less in faster ones).")


class PopupCheckTest(unittest.TestCase):
    def test_the_old_popups_fail(self):
        for lang, texts in OLD.items():
            for text in texts:
                self.assertTrue(copy.popup_problems(text, lang), text)
        problems = copy.popup_problems(OLD["es"][0], "es")
        self.assertIn("X of the Y", problems)
        self.assertIn("4 regions", problems)
        self.assertIn("an unrounded figure: 1162", problems)
        self.assertIn("a decimal: 10,5", copy.popup_problems(OLD["es"][2], "es"))

    def test_one_rounded_number_passes(self):
        for text, lang in (("Casi nueve millones de personas esperan a ver qué haces con Andalucía.", "es"),
                           ("En España tiene una así más o menos uno de cada nueve municipios.", "es"),
                           ("Más de 1.200.000 personas esperan en Illes Balears.", "es"),
                           ("Over 300,000 people are waiting to see what you make of La Rioja.", "en"),
                           ("The forest has grown since 1882.", "en")):
            self.assertEqual(copy.popup_problems(text, lang), [], text)

    def test_a_run_of_number_words_is_one_number_and_two_are_two(self):
        self.assertEqual(copy.popup_problems("Más de dos millones de personas.", "es"), [])
        self.assertEqual(copy.popup_problems("Treinta incendios en diez años.", "es"), ["2 numbers"])
        self.assertEqual(copy.popup_problems("Andalucía y Aragón.", "es"), [])
        self.assertEqual(copy.popup_problems("Andalusia, Aragon and Galicia.", "en"), ["3 regions"])
        self.assertTrue(copy.popup_problems("No es una fiesta, es una tradición.", "es"))


class BuiltModTest(unittest.TestCase):
    """The built mod: every popup (an event's description, a nation's intro, a wonder's quote) passes the check in both languages, and
    every choice says what it costs and does in its own lines, with the engine's lines hidden."""

    @classmethod
    def setUpClass(cls):
        cls.summary = play.load(countries.COUNTRIES["es"])["summary"]
        cls.events = play.events_json(cls.summary)
        cls.spanish = play.translations(cls.summary, "es")

    def popups(self):
        for e in self.events:
            yield e["name"], {"en": e["text"], "es": self.spanish[e["text"]]}
        for n in self.summary["nations"]:
            if not n["city_state"]:
                yield n["name"], {lang: play.nation_texts(self.summary, n, lang)["intro"] for lang in ("es", "en")}
        for w in self.summary["buildable_wonders"]:
            if not w["base"]:  # the line Unciv shows when the wonder is built
                yield w["qid"], {lang: w["texts"]["quote"][lang] for lang in ("es", "en")}

    def test_every_popup_passes_in_both_languages(self):
        seen = 0
        for name, texts in self.popups():
            for lang, text in texts.items():
                self.assertEqual(copy.popup_problems(text, lang), [], (name, lang, text))
                seen += 1
        self.assertGreater(seen, 30)

    def test_the_popup_numbers_come_from_the_data(self):
        f, a, c = (self.summary[k] for k in ("fire_season", "fire_aftermath", "fiesta_chain"))
        texts = lambda s, k: s["texts"][k]
        for lang in ("es", "en"):
            self.assertIn(copy.approx(f["great_fires"] / f["seasons"], lang), texts(f, "event")[lang])
            self.assertIn(copy.number_words(copy.one_in_count(a["share_replanted"]), lang), texts(a, "event")[lang])
            self.assertIn(copy.one_in(c["municipalities_with_regional"] / c["municipalities"], lang, feminine=False),
                          texts(c, "entry")[lang])
            self.assertIn(copy.one_in(c["regional_with_state"] / c["regional"], lang), texts(c, "national")[lang])
            self.assertIn(copy.one_in(c["international"] / c["state"], lang), texts(c, "international")[lang])
        for n in self.summary["nations"]:
            if not n["city_state"]:
                intro = play.nation_texts(self.summary, n, "es")["intro"]
                self.assertTrue(intro.lower().startswith(copy.of_people(n["population"], "es").lower()), intro)

    def test_every_choice_says_its_cost_and_hides_the_engines_lines(self):
        weight = re.compile(r"^\[\+\d+\]% weight to this choice for AI decisions$")
        seen_culture = 0
        for e in self.events:
            for c in e["choices"]:
                lines = [p["text"] for p in c.get("civilopediaText", [])]
                self.assertTrue(lines, (e["name"], c["text"]))  # every choice says what it does
                for u in c["uniques"]:
                    self.assertTrue(u.endswith(ev.HIDDEN) or weight.match(u), (e["name"], c["text"], u))
                for gold in (int(g) for u in c["uniques"] for g in re.findall(r"^Gain \[-(\d+)\] \[Gold\]", u)):
                    self.assertEqual(lines[0], copy.pay_text(gold)["en"], (e["name"], c["text"]))
                for culture in (int(n) for u in c["uniques"] for n in re.findall(r"^Gain \[-(\d+)\] \[Culture\]", u)):
                    self.assertEqual(lines[0], copy.pay_text(culture, "Culture")["en"], (e["name"], c["text"]))
                    seen_culture += 1
                for gold in (int(g) for u in c["uniques"] for g in re.findall(r"^Gain \[(\d+)\] \[Gold\]", u)):
                    self.assertEqual(lines[0], copy.gain_text(gold)["en"], (e["name"], c["text"]))
                for line in lines:
                    self.assertIn(line, self.spanish)
        self.assertGreater(seen_culture, 0)  # the drought's rogation


if __name__ == "__main__":
    unittest.main()
