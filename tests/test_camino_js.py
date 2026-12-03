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

    def test_on_time_is_on_or_before_the_goal(self):
        got = run("""const done = (end) => C.normalize({ start: 1, stamps: Array.from({ length: 33 }, (_, k) => end - 32 + k) });
            out([C.onTime(done(241)), C.onTime(done(242)), C.onTime(C.begin(null, 1, true))]);""")
        self.assertEqual(got, [True, False, False])

    def test_km_left_is_the_sum_of_the_stages_still_to_walk(self):
        got = run("""let s = C.begin(null, 1, true); s = C.stamp(s, 2);
            const p = C.progress(doc, s);
            out({ p, sum: doc.stages.slice(2).reduce((n, x) => n + x.km, 0), start: C.progress(doc, C.normalize(null)) });""")
        self.assertEqual(got["p"]["stage"], 2)
        self.assertEqual(got["p"]["next"]["n"], 3)
        self.assertAlmostEqual(got["p"]["kmLeft"], got["sum"], places=2)
        self.assertEqual(got["start"]["kmLeft"], 773.73)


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
        self.assertIn("En Santiago de Compostela, a tiempo para el Año Santo de 2027", done)
        self.assertEqual(news, "Sello nuevo en la credencial: Burgos, etapa 12.")

    def test_share_text_in_english(self):
        walking, done, news = run(self.BODY, "en")
        self.assertTrue(walking.startswith("French Way in «Guess the hex»: 12/33 stages\n"))
        self.assertIn("Next stamp: Hontanas", walking)
        self.assertIn("In Santiago de Compostela, in time for the Holy Year of 2027", done)
        self.assertEqual(news, "New stamp in your pilgrim passport: Burgos, stage 12.")


if __name__ == "__main__":
    unittest.main()
