"""The game's Camino de Santiago (web/js/ext/game/camino.js; DECISIONS A146, E407, E408): the saved pilgrimage, its
stamps, the Holy Year goal, the km left and the share text, on Spain's camino.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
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
        got = run("out([C.begin(null, 7, { won: true }), C.begin(null, 7), C.begin({ start: 3, stamps: [4] }, 7, { won: true }), "
                  "C.begin(null, 7, { over: true })]);")
        self.assertEqual(got[0], {"start": 7, "stamps": [7], "end": None, "trips": []})
        self.assertEqual(got[1], {"start": 7, "stamps": [], "end": None, "trips": []})  # today still to play
        self.assertEqual(got[2], {"start": 3, "stamps": [4], "end": None, "trips": []})  # one on the way is kept
        self.assertEqual(got[3]["start"], 8)  # today lost: the first day that can stamp is tomorrow

    def test_stamp_is_idempotent_and_ignores_days_before_the_start(self):
        got = run("""let s = C.begin(null, 10);
            s = C.stamp(s, 9); const before = s.stamps.length;
            s = C.stamp(C.stamp(s, 11), 11);
            out({ before, stamps: s.stamps, none: C.stamp(C.normalize(null), 5).stamps });""")
        self.assertEqual(got, {"before": 0, "stamps": [11], "none": []})

    def test_stamps_stop_at_thirty_three_and_the_last_sets_the_end(self):
        got = run("""let s = C.begin(null, 1, { won: true });
            for (let d = 2; d <= 40; d++) s = C.stamp(s, d);
            const again = C.begin(s, 50);
            out({ n: s.stamps.length, end: s.end, walking: C.walking(s), again });""")
        self.assertEqual(got["n"], 33)
        self.assertEqual(got["end"], 33)
        self.assertFalse(got["walking"])
        self.assertEqual(got["again"], {"start": 50, "stamps": [], "end": None, "trips": [{"start": 1, "end": 33}]})

    def test_another_camino_on_the_day_the_last_one_ended_does_not_reuse_that_win(self):
        # One win, one stage: today's win already stamped stage 33 of the pilgrimage just finished.
        got = run("""let s = C.begin(null, 1, { won: true });
            for (let d = 2; d <= 33; d++) s = C.stamp(s, d);
            const again = C.begin(s, 33, { won: true });
            out([again, C.stamp(again, 33), C.begin(s, 34, { won: true }).stamps]);""")
        # It starts the next day, so reopening the game on day 33 (index.js stamps a day already won) stamps nothing.
        self.assertEqual(got[0], {"start": 34, "stamps": [], "end": None, "trips": [{"start": 1, "end": 33}]})
        self.assertEqual(got[1], got[0])
        self.assertEqual(got[2], [34])

    def test_a_camino_that_cannot_arrive_can_be_left(self):
        # Set off on day 100, five stamps by day 230: not even a win a day reaches 25 July 2027 (day 241).
        got = run("""let s = C.begin(null, 100, { won: true });
            for (const d of [101, 150, 200, 230]) s = C.stamp(s, d);
            out([C.begin(s, 230, { won: true }), C.begin(s, 230, { won: true }, true), C.begin(s, 231, {}, true),
                 C.sentences(doc, s, 230, { won: true }).giveUp, C.sentences(doc, s, 200).giveUp]);""")
        self.assertEqual(got[0]["start"], 100)  # without giveUp it is kept
        self.assertEqual(got[1], {"start": 231, "stamps": [], "end": None, "trips": []})  # today's win stamped the old one
        self.assertEqual(got[2], {"start": 231, "stamps": [], "end": None, "trips": []})  # dropped, not counted as walked
        self.assertEqual(got[3], "Puedes dejar este Camino y empezar otro hacia el 25 de julio de 2032.")
        self.assertIsNone(got[4])


@unittest.skipUnless(NODE, "node is not installed")
class GoalTest(unittest.TestCase):
    def test_the_next_holy_year_is_2027(self):
        got = run("out([C.goalDay(1), dayNumber(new Date(2027, 6, 25)), C.dateOf(241), C.HOLY]);")
        self.assertEqual(got[0], 241)
        self.assertEqual(got[1], 241)
        self.assertEqual(got[2], {"y": 2027, "m": 6, "d": 25})
        self.assertEqual(got[3], {"month": 6, "day": 25, "weekday": 0})

    def test_a_start_after_the_goal_aims_at_2032(self):
        got = run("out([C.goalDay(242), C.dayOf(2032, 6, 25), C.dateOf(C.goalDay(242)), C.nextHolyYear(242), "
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

    def test_the_next_holy_year_comes_after_the_arrival(self):
        # A start in 2027 that arrives after 25 July 2032 (puzzle day dayOf(2032, 6, 25)) waits for 2038.
        got = run("out([C.nextHolyYear(C.dayOf(2032, 6, 24)), C.nextHolyYear(C.dayOf(2032, 6, 25)), C.nextHolyYear(C.dayOf(2032, 9, 1))]);")
        self.assertEqual(got, [2032, 2038, 2038])

    def test_slack_is_the_days_left_to_win_less_the_stages_left(self):
        got = run("""const s = C.begin(null, 100), w = C.begin(null, 100, { won: true });
            out([C.slack(doc, s, 100, true), C.slack(doc, w, 100, false), C.slack(doc, w, 101, true),
                 C.slack(doc, s, 209, true), C.slack(doc, s, 210, true)]);""")
        # Day 100 to 241 is 142 days to win 33 stages; won today: 141 days left for 32.
        self.assertEqual(got, [109, 109, 109, 0, -1])

    def test_slack_leaves_out_today_once_it_cannot_stamp(self):
        got = run("""const s = C.begin(null, 100);
            let f = C.begin(null, 60, { won: true }); for (let d = 61; d <= 92; d++) f = C.stamp(f, d);
            const again = C.begin(f, 92, { won: true });  // today's win stamped stage 33 of the one before
            out([C.slack(doc, s, 209, false), C.sentences(doc, s, 209, { over: true }).slack,
                 C.slack(doc, again, 92, false), C.slack(doc, again, 92, true)]);""")
        self.assertEqual(got[0], -1)  # lost on day 209: no longer in time
        self.assertEqual(got[1], "Aunque aciertes todos los días, ya no llegas al 25 de julio de 2027.")
        self.assertEqual(got[2:], [241 - 92 - 33, 241 - 92 + 1 - 33])

    def test_on_time_is_on_or_before_the_goal(self):
        got = run("""const done = (end) => C.normalize({ start: 1, stamps: Array.from({ length: 33 }, (_, k) => end - 32 + k) });
            out([C.onTime(done(241)), C.onTime(done(242)), C.onTime(C.begin(null, 1, { won: true }))]);""")
        self.assertEqual(got, [True, False, False])

    def test_km_left_is_the_sum_of_the_stages_still_to_walk(self):
        got = run("""let s = C.begin(null, 1, { won: true }); s = C.stamp(s, 2);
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
    BODY = """const s = C.begin(null, 7, { won: true }), late = C.begin(null, 7);
        out([C.sentences(doc, s, 7, { won: true }), C.sentences(doc, late, 230), C.sentences(doc, late, 260),
             C.sentences(doc, C.normalize(null), 7), C.sentences(doc, C.begin(null, 200), 200)]);"""

    def test_the_countdown_is_to_saint_james_s_day_in_spanish(self):
        on, tight, past, before, close = run(self.BODY)
        self.assertEqual(on["daysLeft"], "Quedan más de 230 días para la fiesta de Santiago del Año Santo.")
        self.assertIsNone(on["slack"])  # some 200 days to spare: the deadline changes nothing yet (SLACK_SHOWN)
        self.assertEqual(close["slack"], "Te sobran nueve días: puedes fallar o saltarte esos días y llegar a tiempo.")
        self.assertEqual(on["kmLeft"], "Te quedan unos 740 kilómetros hasta Santiago.")
        self.assertEqual(tight["slack"], "Aunque aciertes todos los días, ya no llegas al 25 de julio de 2027.")
        self.assertEqual(past["daysLeft"], "Ya pasó el 25 de julio de 2027: no llegarás para el día de Santiago.")
        self.assertIsNone(past["slack"])
        self.assertEqual(before["intro"][2], "Tienes hasta el domingo 25 de julio de 2027, día de Santiago en Año Santo.")

    def test_the_countdown_is_to_saint_james_s_day_in_english(self):
        on, tight, past, _, close = run(self.BODY, "en")
        self.assertEqual(close["slack"], "You have nine days to spare: you can miss or skip that many and still arrive in time.")
        self.assertEqual(on["daysLeft"], "Saint James's Day of the Holy Year is over 230 days away.")
        self.assertEqual(past["daysLeft"], "Saint James's Day of 2027 has gone: you will not arrive in time for it.")
        self.assertEqual(tight["slack"], "Even winning every day, you can no longer arrive by Saint James's Day of 2027.")

    def test_no_sentence_puts_the_holy_year_itself_ahead_or_behind(self):
        # The whole year is jubilee (its Holy Door opens on 31 December before): the goal is its 25 July.
        for lang, wrong in (("es", r"para el Año Santo\.|después del Año Santo|antes del Año Santo"),
                            ("en", r"The Holy Year is|after the Holy Year|before the Holy Year")):
            texts = run("""const all = [];
                for (const start of [1, 7, 200]) for (const today of [start, 230, 241, 260]) {
                  let s = C.begin(null, start, { won: true });
                  all.push(...Object.values(C.sentences(doc, s, today)).flat());
                  for (let d = start + 1; d < start + 33; d++) s = C.stamp(s, d);
                  all.push(...Object.values(C.sentences(doc, s, today)).flat(), C.shareText(doc, s, 'u'));
                }
                out(all.filter((x) => x != null));""", lang)
            for text in texts:
                self.assertNotRegex(text, wrong, (lang, text))


@unittest.skipUnless(NODE, "node is not installed")
class ShareTest(unittest.TestCase):
    BODY = """let s = C.begin(null, 1, { won: true });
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


@unittest.skipUnless(NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    """The tab as caminoPanel.js draws it, on a stand-in app and dock element: its «Ficha», the arrival, the trips count,
    leaving a Camino that cannot arrive, the route's overlay and the credencial card (on a canvas that records what is
    drawn on it)."""

    SETUP = """
        const texts = [], calls = { translate: 0, arc: 0, fill: 0 }, fits = [];
        const g = new Proxy({}, { get: (o, k) => {
          if (k in o) return o[k];
          if (k === 'fillText') return (s) => texts.push(String(s));
          if (k === 'measureText') return (s) => ({ width: String(s).length * 7 });
          if (k === 'createRadialGradient' || k === 'createLinearGradient') return () => ({ addColorStop() {} });
          if (k in calls) return () => calls[k]++;
          return () => {};
        }, set: (o, k, v) => ((o[k] = v), true) });
        globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => g }) };
        globalThis.Path2D = class { moveTo() {} lineTo() {} };
        const { caminoTab, credencialCard } = await import('./web/js/ext/game/caminoPanel.js');
        const states = load('states');
        const w = { raw: { states }, grid: { cx: (c) => c % 100, cy: (c) => Math.floor(c / 100), corners: Array.from({ length: 6 }, () => [1, 1]) } };
        let route = null, stored = C.normalize(null), began = [];
        const app = { registerOverlay: (o) => ((route = o), () => (route = null)), highlightBounds: () => ({ x0: 0, y0: 0, x1: 9, y1: 9 }),
          fitBounds: (...a) => fits.push(a[4]), requestDraw() {}, setHighlight() {}, state: {}, cam: { scale: 2 }, ui: { toast() {} } };
        const TODAY = 230;
        const tab = caminoTab(app, doc, { w, shown: () => true, state: () => stored, day: () => TODAY, puzzle: () => ({}),
          begin: (giveUp) => began.push(giveUp), storageOk: () => true, shareUrl: (v) => `https://x/#juego=${v}`, downloadCard() {} });
        const el = { innerHTML: '', querySelector: () => null, querySelectorAll: () => [] };
        const show = (state) => { stored = C.normalize(state); tab.render(el); return el.innerHTML; };
        const walked = (start, n) => ({ start, stamps: Array.from({ length: n }, (_, k) => start + k) });
        const plain = (html) => html.replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&')
          .replace(/\\s+/g, ' ').trim();
        const folds = (html) => [...html.matchAll(/<details class="gm-camino-ficha">([\\s\\S]*?)<\\/details>/g)]
          .flatMap((m) => [...m[1].matchAll(/<p[^>]*>([\\s\\S]*?)<\\/p>/g)].map((p) => plain(p[1])));
    """

    def panel(self, body, lang="es"):
        return run(self.SETUP + body, lang)

    def test_the_ficha_of_the_first_and_last_stages(self):
        for lang in ("es", "en"):
            got = self.panel("out({ first: folds(show(null)), last: folds(show(walked(1, 32))), fits });", lang)
            self.assertEqual(got["fits"], [{"padRight": 150, "padTop": 70}])  # the route framed once, clear of Pamplona
            first, last = got["first"], got["last"]
            if lang == "es":
                self.assertTrue(first[0].startswith("24,39 km según la página de la etapa en la FEAACS · Etapa 1 de 33"), first)
                self.assertIn("La etapa sale de Francia", first[1])
                self.assertTrue(last[0].startswith("20,19 km según las tablas de pueblos de la FEAACS · Etapa 33 de 33"), last)
                self.assertIn("da 30,23 km", last[1])
                self.assertIn("mide 19,4 km", last[1])
            else:
                self.assertIn("Stage 33 of 33", last[0])
                self.assertIn("(in Spanish)", last[0])
                self.assertIn("gives this stage 30.23 km", last[1])
            for text in first + last:
                self.assertEqual(copy.fold_problems(text, lang), [], (lang, text))

    def test_the_arrival_counts_the_camino_just_walked_and_offers_another_under_the_verdict(self):
        got = self.panel("""const first = show(walked(1, 33));
            const second = show({ ...walked(40, 33), trips: [{ start: 1, end: 33 }] });
            const end = first.match(/<section class="gm-end">([\\s\\S]*?)<\\/section>/)[1];
            out({ first: plain(first), second: plain(second), end: plain(end) });""")
        self.assertIn("Has hecho el Camino 1 vez.", got["first"])
        self.assertIn("Has hecho el Camino 2 veces.", got["second"])
        self.assertIn("Empezar otro Camino", got["end"])
        self.assertTrue(got["end"].startswith("Has llegado a Santiago de Compostela."), got["end"])

    def test_a_camino_that_cannot_arrive_offers_to_leave_it(self):
        got = self.panel("""const late = show(walked(100, 5)), fine = show(walked(190, 30));
            out({ late: plain(late), button: /gm-camino-start" data-give-up/.test(late), fine: /data-give-up/.test(fine), noTrips: !/Has hecho/.test(late) });""")
        self.assertIn("Puedes dejar este Camino y empezar otro hacia el 25 de julio de 2032.", got["late"])
        self.assertIn("Dejarlo y empezar otro", got["late"])
        self.assertTrue(got["button"])
        self.assertFalse(got["fine"])
        self.assertTrue(got["noTrips"])

    def test_the_overlay_draws_and_the_card_has_33_stamps_and_the_credit(self):
        got = self.panel("""show(walked(1, 5));
            route.draw(g, { scale: 2 });
            const drawn = [calls.fill, new Set(doc.stages.slice(0, 5).flatMap((s) => s.cells)).size];
            calls.translate = calls.arc = 0; texts.length = 0;
            const cv = credencialCard(doc, stored, (d) => `día ${d}`);
            out({ drawn, translate: calls.translate, arcs: calls.arc, texts, size: [cv.width, cv.height], attribution: doc.attribution });""")
        self.assertEqual(got["drawn"][0], got["drawn"][1])  # the overlay fills each hex of the stages walked
        self.assertEqual(got["translate"], 33)  # a stamp or an empty ring per stage
        self.assertEqual(got["arcs"], 5 * 2 + 28)  # stamped: two rings; to come: one dashed ring
        self.assertEqual(got["size"], [1200, 630])
        self.assertIn(got["attribution"], got["texts"])
        self.assertEqual(got["attribution"], "Obra derivada de Rutas de Caminos de Santiago 2020-2026 CC-BY 4.0 FEAACS")
        self.assertIn("Credencial del peregrino", got["texts"])
        self.assertIn("día 5", got["texts"])


if __name__ == "__main__":
    unittest.main()
