"""The game's Camino de Santiago (web/js/ext/game/camino.js; DECISIONS A146, E407, E408): the saved pilgrimage, its
stamps, the Holy Year goal, the km left and the share text, on Spain's camino.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

# Spain's world and camino.json in `lang` (with its overlay), and the model.
PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
import { overlay } from './web/js/app/data.js';
const LANG = %(lang)s;
const file = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const load = (n) => (LANG === 'es' ? file(n) : overlay(file(n), file(`${n}.${LANG}`)));
const world = load('world');
setCountry({ country: { ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' } }, null);
const C = await import('./web/js/ext/game/camino.js');
const { dayNumber } = await import('./web/js/day.js');
const doc = load('camino');
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE % {"lang": json.dumps(lang)} + body], cwd=ROOT,
                         capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class StateTest(unittest.TestCase):
    def test_normalize_drops_tampered_input(self):
        got = run("""out([C.normalize(null), C.normalize('x'), C.normalize([1]),
            C.normalize({ start: -3, stamps: [5] }),
            C.normalize({ start: 10, stamps: [12, 9, 'a', 12, 11.5, 15], end: 3, trips: [{ start: 1, end: 0 }, { start: 2, end: 40 }, 7] })]);""")
        empty = {"start": None, "stamps": [], "end": None, "trips": []}
        self.assertEqual(got[:4], [empty] * 4)
        self.assertEqual(got[4], {"start": 10, "stamps": [12, 15], "end": None, "trips": [{"start": 2, "end": 40}]})

    def test_begin_on_a_day_already_won_stamps_at_once(self):
        got = run("out([C.begin(null, 7, true), C.begin(null, 7, false), C.begin({ start: 3, stamps: [4] }, 7, true)]);")
        self.assertEqual(got[0]["stamps"], [7])
        self.assertEqual(got[1]["stamps"], [])
        self.assertEqual(got[2], {"start": 3, "stamps": [4], "end": None, "trips": []})  # one on the way is kept

    def test_stamp_is_idempotent_and_ignores_days_before_the_start(self):
        got = run("""let s = C.begin(null, 10, false);
            s = C.stamp(s, 9); const before = s.stamps.length;
            s = C.stamp(C.stamp(s, 11), 11);
            out({ before, stamps: s.stamps, none: C.stamp(C.normalize(null), 5).stamps });""")
        self.assertEqual(got, {"before": 0, "stamps": [11], "none": []})

    def test_stamps_stop_at_thirty_three_and_the_last_sets_the_end(self):
        got = run("""let s = C.begin(null, 1, true);
            for (let d = 2; d <= 40; d++) s = C.stamp(s, d);
            const again = C.begin(s, 50, false);
            out({ n: s.stamps.length, end: s.end, walking: C.walking(s), again });""")
        self.assertEqual(got["n"], 33)
        self.assertEqual(got["end"], 33)
        self.assertFalse(got["walking"])
        self.assertEqual(got["again"], {"start": 50, "stamps": [], "end": None, "trips": [{"start": 1, "end": 33}]})

    def test_another_camino_on_the_day_the_last_one_ended_does_not_reuse_that_win(self):
        # One win, one stage: today's win already stamped stage 33 of the pilgrimage just finished.
        got = run("""let s = C.begin(null, 1, true);
            for (let d = 2; d <= 33; d++) s = C.stamp(s, d);
            out([C.begin(s, 33, true), C.begin(s, 34, true).stamps]);""")
        self.assertEqual(got[0], {"start": 33, "stamps": [], "end": None, "trips": [{"start": 1, "end": 33}]})
        self.assertEqual(got[1], [34])


@unittest.skipUnless(NODE, "node is not installed")
class GoalTest(unittest.TestCase):
    def test_the_next_holy_year_is_2027(self):
        got = run("out([C.goalDay(1), dayNumber(new Date(2027, 6, 25)), C.dateOf(241), C.HOLY]);")
        self.assertEqual(got[0], 241)
        self.assertEqual(got[1], 241)
        self.assertEqual(got[2], {"y": 2027, "m": 6, "d": 25})
        self.assertEqual(got[3], {"month": 6, "day": 25, "weekday": 0})

    def test_a_start_after_the_goal_aims_at_2032(self):
        got = run("out([C.goalDay(242), C.dayOf(2032, 6, 25), C.dateOf(C.goalDay(242)), C.nextHolyYear(241), "
                  "[2027, 2032, 2038, 2049].every(C.holyYear), [2028, 2033].some(C.holyYear)]);")
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[2], {"y": 2032, "m": 6, "d": 25})
        self.assertEqual(got[3], 2032)
        self.assertTrue(got[4])
        self.assertFalse(got[5])

    def test_a_start_too_late_for_2027_aims_at_2032(self):
        # A stage a day from day 209 ends on 25 July 2027 (day 241); from day 210 it cannot.
        got = run("out([C.goalDay(209), C.goalDay(210), C.dayOf(2032, 6, 25)]);")
        self.assertEqual(got[0], 241)
        self.assertEqual(got[1], got[2])

    def test_slack_is_the_days_left_to_win_less_the_stages_left(self):
        got = run("""const s = C.begin(null, 100, false), w = C.begin(null, 100, true);
            out([C.slack(doc, s, 100), C.slack(doc, w, 100), C.slack(doc, w, 101), C.slack(doc, s, 209), C.slack(doc, s, 210)]);""")
        # Day 100 to 241 is 142 days to win 33 stages; won today: 141 days left for 32.
        self.assertEqual(got, [109, 109, 109, 0, -1])

    def test_on_time_is_on_or_before_the_goal(self):
        got = run("""const done = (end) => C.normalize({ start: 1, stamps: Array.from({ length: 33 }, (_, k) => end - 32 + k) });
            out([C.onTime(done(241)), C.onTime(done(242)), C.onTime(C.begin(null, 1, true))]);""")
        self.assertEqual(got, [True, False, False])

    def test_km_left_is_the_sum_of_the_stages_still_to_walk(self):
        got = run("""let s = C.begin(null, 1, true); s = C.stamp(s, 2);
            const p = C.progress(doc, s);
            let l = s; for (let d = 3; d <= 32; d++) l = C.stamp(l, d);
            out({ p, sum: doc.stages.slice(2).reduce((n, x) => n + x.km, 0), start: C.progress(doc, C.normalize(null)),
                  last: C.progress(doc, l).kmLeft });""")
        self.assertEqual(got["p"]["stage"], 2)
        self.assertEqual(got["p"]["next"]["n"], 3)
        self.assertAlmostEqual(got["p"]["kmLeft"], got["sum"], places=2)
        self.assertEqual(got["start"]["kmLeft"], 763.55)
        # 33a counts the 20.19 km of the town tables, not its page's 30.23
        self.assertEqual(got["last"], 20.19)


@unittest.skipUnless(NODE, "node is not installed")
class SentencesTest(unittest.TestCase):
    BODY = """const s = C.begin(null, 7, true), late = C.begin(null, 7, false);
        out([C.sentences(doc, s, 7), C.sentences(doc, late, 230), C.sentences(doc, late, 260), C.sentences(doc, C.normalize(null), 7)]);"""

    def test_the_countdown_is_to_saint_james_s_day_in_spanish(self):
        on, tight, past, before = run(self.BODY)
        self.assertEqual(on["daysLeft"], "Quedan más de 230 días para la fiesta de Santiago del Año Santo.")
        self.assertEqual(on["slack"], "Te sobran unos 200 días: puedes fallar o saltarte esos días y llegar a tiempo.")
        self.assertEqual(on["kmLeft"], "Te quedan unos 740 kilómetros hasta Santiago.")
        self.assertEqual(tight["slack"], "Aunque aciertes todos los días, ya no llegas al 25 de julio de 2027.")
        self.assertEqual(past["daysLeft"], "Ya pasó el 25 de julio de 2027: no llegarás para el día de Santiago.")
        self.assertIsNone(past["slack"])
        self.assertEqual(before["intro"][2], "Tienes hasta el domingo 25 de julio de 2027, día de Santiago en Año Santo.")

    def test_the_countdown_is_to_saint_james_s_day_in_english(self):
        on, tight, past, _ = run(self.BODY, "en")
        self.assertEqual(on["daysLeft"], "Saint James's Day of the Holy Year is over 230 days away.")
        self.assertEqual(past["daysLeft"], "Saint James's Day of 2027 has gone: you will not arrive in time for it.")
        self.assertEqual(tight["slack"], "Even winning every day, you can no longer arrive by Saint James's Day of 2027.")

    def test_no_sentence_puts_the_holy_year_itself_ahead_or_behind(self):
        # The whole year is jubilee (its Holy Door opens on 31 December before): the goal is its 25 July.
        for lang, wrong in (("es", r"para el Año Santo\.|después del Año Santo|antes del Año Santo"),
                            ("en", r"The Holy Year is|after the Holy Year|before the Holy Year")):
            texts = run("""const all = [];
                for (const start of [1, 7, 200]) for (const today of [start, 230, 241, 260]) {
                  let s = C.begin(null, start, true);
                  all.push(...Object.values(C.sentences(doc, s, today)).flat());
                  for (let d = start + 1; d < start + 33; d++) s = C.stamp(s, d);
                  all.push(...Object.values(C.sentences(doc, s, today)).flat(), C.shareText(doc, s, 'u'));
                }
                out(all.filter((x) => x != null));""", lang)
            for text in texts:
                self.assertNotRegex(text, wrong, (lang, text))


@unittest.skipUnless(NODE, "node is not installed")
class ShareTest(unittest.TestCase):
    BODY = """let s = C.begin(null, 1, true);
        for (let d = 2; d <= 12; d++) s = C.stamp(s, d);
        let f = s; for (let d = 13; d <= 40; d++) f = C.stamp(f, d);
        out([C.shareText(doc, s, 'https://x/#juego=camino'), C.shareText(doc, f, 'u'), C.stampNews(doc, s, 12)]);"""

    def test_share_text_in_spanish(self):
        walking, done, news = run(self.BODY)
        lines = walking.split("\n")
        self.assertEqual(lines[0], "Camino Francés en «Adivina el hexágono»: 12/33 etapas")
        self.assertEqual(lines[1:4], ["🟨" * 11, "🟨" + "⬜" * 10, "⬜" * 11])
        self.assertEqual(lines[4], "Próximo sello: Hontanas")
        self.assertEqual(lines[5], "https://x/#juego=camino")
        self.assertIn("En Santiago de Compostela, a tiempo para el 25 de julio de 2027", done)
        self.assertEqual(news, "Sello nuevo en la credencial: Burgos, etapa 12.")

    def test_share_text_in_english(self):
        walking, done, news = run(self.BODY, "en")
        self.assertTrue(walking.startswith("French Way in “Guess the hex”: 12/33 stages\n"), walking)
        self.assertIn("Next stamp: Hontanas", walking)
        self.assertIn("In Santiago de Compostela, in time for Saint James's Day of 2027", done)
        self.assertEqual(news, "New stamp in your pilgrim passport: Burgos, stage 12.")


if __name__ == "__main__":
    unittest.main()
