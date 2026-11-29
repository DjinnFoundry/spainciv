"""The week control the reservoirs and COVID-19 panels share (web/js/ext/week.js): a URL value as a week, the slider's
keys, the year select, the throttled repaint and the play stepper. The week helpers of embalses/series.js are the same
functions. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const listeners = {};
Object.assign(globalThis, {
  addEventListener: (type, fn) => (listeners[type] ||= new Set()).add(fn),
  removeEventListener: (type, fn) => listeners[type]?.delete(fn),
  requestAnimationFrame: (f) => setTimeout(f, 0),
  cancelAnimationFrame: clearTimeout,
});
const W = await import('./web/js/ext/week.js');
const out = (x) => console.log(JSON.stringify(x));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const mondays = Array.from({ length: 182 }, (_, k) => new Date(Date.UTC(2020, 0, 6 + 7 * k)).toISOString().slice(0, 10));
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class WeekOfTest(unittest.TestCase):
    def test_a_date_inside_a_week_is_that_week(self):
        got = run("out(['2020-03-23', '2020-03-29', '2020-03-30', '2020-01-05', '2023-06-26', '2023-07-02', '2023-07-03',"
                  " '2030-01-01', '2020-02-30', 'semana', null].map((v) => [W.parseWeek(v, mondays, 7), W.parseWeek(v, mondays)]));")
        self.assertEqual(got, [[11, 11], [11, 11], [12, 12], [None, None], [181, 181], [181, 181], [None, 181],
                               [None, 181], [None, None], [None, None], [None, None]])

    def test_the_reservoirs_use_the_same_functions(self):
        got = run("const S = await import('./web/js/ext/embalses/series.js');"
                  "out(['isoDay', 'parseWeek', 'sameWeekIn', 'sameWeekNextYear'].map((k) => S[k] === W[k]));")
        self.assertEqual(got, [True] * 4)


@unittest.skipUnless(NODE, "node is not installed")
class KeysTest(unittest.TestCase):
    def test_slider_keys(self):
        got = run("""
            const i = mondays.indexOf('2021-03-22');
            out(Object.fromEntries(['ArrowRight', 'ArrowUp', 'ArrowLeft', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', 'a', 'Enter']
              .map((k) => [k, W.weekKey(k, i, mondays) == null ? null : mondays[W.weekKey(k, i, mondays)]])));""")
        self.assertEqual(got, {"ArrowRight": "2021-03-29", "ArrowUp": "2021-03-29", "ArrowLeft": "2021-03-15",
                               "ArrowDown": "2021-03-15", "PageUp": "2022-03-21", "PageDown": "2020-03-23",
                               "Home": "2020-01-06", "End": "2023-06-26", "a": None, "Enter": None})

    def test_keys_stop_at_the_ends(self):
        got = run("out([W.weekKey('ArrowLeft', 0, mondays), W.weekKey('ArrowRight', 181, mondays), W.weekKey('PageDown', 3, mondays),"
                  " W.weekKey('PageUp', 170, mondays)]);")
        self.assertEqual(got, [0, 181, 0, 181])  # no 2019 week: the first; no week a year after Apr 2023: the last

    def test_year_select(self):
        got = run("const i = mondays.indexOf('2021-03-22');"
                  "out([2020, 2022, 2023, 2019, 2030].map((y) => mondays[W.weekOfYear(mondays, i, y)]));")
        self.assertEqual(got, ["2020-03-23", "2022-03-21", "2023-03-20", "2020-01-06", "2023-06-26"])


@unittest.skipUnless(NODE, "node is not installed")
class PaintTest(unittest.TestCase):
    def test_dragging_repaints_at_most_every_gap_and_change_at_once(self):
        got = run("""
            let n = 0;
            const p = W.weekPainter(() => n++, 50);
            for (let k = 0; k < 20; k++) { p.schedule(); await sleep(5); }   // 100 ms of dragging
            const dragged = n;
            p.schedule(true);
            const final = n;
            p.schedule(); p.cancel(); await sleep(80);
            out({ dragged, final, cancelled: n === final, gap: W.PAINT_GAP_MS });""")
        self.assertGreaterEqual(got["dragged"], 1)
        self.assertLessEqual(got["dragged"], 3)
        self.assertEqual(got["final"], got["dragged"] + 1)
        self.assertTrue(got["cancelled"])
        self.assertEqual(got["gap"], 120)


@unittest.skipUnless(NODE, "node is not installed")
class PlayTest(unittest.TestCase):
    def test_play_steps_to_the_end_and_stops_after_the_last(self):
        got = run("""
            const seen = [], states = [];
            let i = 178;
            const p = W.weekPlayer({ ms: 5, step: (j) => { seen.push(j); i = j; }, sync: (on) => states.push(on) });
            p.start({ next: () => (i < 181 ? i + 1 : null), last: (j) => j === 181 });
            await sleep(60);
            out({ seen, states, on: p.on, listening: listeners.keydown.size });""")
        self.assertEqual(got, {"seen": [179, 180, 181], "states": [True, False], "on": False, "listening": 0})

    def test_any_input_but_the_button_stops_it_and_ready_delays_it(self):
        got = run("""
            const seen = [];
            let go;
            const p = W.weekPlayer({ ms: 5, step: (j) => seen.push(j) });
            let k = 0;
            p.start({ next: () => k++, ready: new Promise((r) => (go = r)) });
            await sleep(20);
            const before = seen.length;
            go();
            await sleep(12);
            [...listeners.pointerdown].forEach((f) => f({ target: { closest: (s) => (s === '[data-play]' ? {} : null) } }));
            const kept = p.on;
            [...listeners.keydown].forEach((f) => f({ target: { closest: () => null } }));
            const n = seen.length;
            await sleep(20);
            out({ before, kept, stopped: !p.on, still: seen.length === n, ran: n > 0 });""")
        self.assertEqual(got, {"before": 0, "kept": True, "stopped": True, "still": True, "ran": True})


@unittest.skipUnless(NODE, "node is not installed")
class HashTest(unittest.TestCase):
    def test_one_semana_key_for_every_page(self):
        got = run("""
            let hash = '#lens=b&semana=2020-03-23';
            const keys = new Map();
            const app = { hash: { register: (k, h) => keys.set(k, h), value: (k) => new URLSearchParams(hash.slice(1)).get(k) } };
            const a = { v: null, seen: [] }, b = { v: null, seen: [] };
            W.weekHash(app).page({ get: () => a.v, set: (v) => a.seen.push(v) });
            W.weekHash(app).page({ get: () => b.v, set: (v) => b.seen.push(v) });
            await sleep(0);
            const late = [...b.seen];
            keys.get('semana').set('2021-01-04');
            const none = keys.get('semana').get();
            b.v = '2020-03-23';
            const fromB = keys.get('semana').get();
            a.v = '1995-11-07';
            out({ registered: [...keys.keys()], late, a: a.seen, b: b.seen, none, fromB, first: keys.get('semana').get() });""")
        self.assertEqual(got["registered"], ["semana"])  # one key, whatever the number of pages
        self.assertEqual(got["late"], ["2020-03-23"])  # a page added after the URL was read gets its value
        self.assertEqual(got["a"], ["2021-01-04"])  # the first page gets the link's value from register() (stubbed here)
        self.assertEqual(got["b"], ["2020-03-23", "2021-01-04"])
        self.assertIsNone(got["none"])
        self.assertEqual((got["fromB"], got["first"]), ("2020-03-23", "1995-11-07"))  # the first page with a week writes it


if __name__ == "__main__":
    unittest.main()
