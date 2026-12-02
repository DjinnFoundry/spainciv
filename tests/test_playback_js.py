"""The play control every panel with a play shares (web/js/ext/playback.js): the stepper (its end, input, a hidden tab,
the wait for the frames and for `ready`, a step that fails), the ×1 ×2 ×4 speed kept per viewer, and the control's HTML
and state. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const listeners = {}, docListeners = {}, store = new Map();
let rafs = 0, frames = 0, frameMs = 0, storageThrows = false;
// The real timer for the test's own waits and the frames; globalThis.setTimeout records each wait the player asks for
// (`waits`: [ms, when, frames painted by then]), so a test checks the waits themselves, not how many steps fit in a
// window of a busy machine. A frame comes `frameMs` after it is asked for.
const realTimeout = setTimeout, waits = [];
globalThis.setTimeout = (f, ms = 0, ...a) => (waits.push([ms, performance.now(), frames]), realTimeout(f, ms, ...a));
const set = (map) => (type, fn) => (map[type] ||= new Set()).add(fn);
const unset = (map) => (type, fn) => map[type]?.delete(fn);
Object.assign(globalThis, {
  addEventListener: set(listeners), removeEventListener: unset(listeners),
  requestAnimationFrame: (f) => (rafs++, realTimeout(() => (frames++, f()), frameMs)),
  cancelAnimationFrame: clearTimeout,
  document: { hidden: false, addEventListener: set(docListeners), removeEventListener: unset(docListeners) },
});
const storage = {
  getItem(k) { if (storageThrows) throw new Error('SecurityError'); return store.get(k) ?? null; },
  setItem(k, v) { if (storageThrows) throw new Error('SecurityError'); store.set(k, String(v)); },
};
Object.defineProperty(globalThis, 'localStorage', { get: () => storage, configurable: true });
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es', locale: 'es-ES' } }, null);
const P = await import('./web/js/ext/playback.js');
const out = (x) => console.log(JSON.stringify(x));
const sleep = (ms) => new Promise((r) => realTimeout(r, ms));
const until = async (ok, ms = 5000) => { const t0 = performance.now(); while (!ok() && performance.now() - t0 < ms) await sleep(2); return ok(); };
const fire = (map, type, e = {}) => [...(map[type] ?? [])].forEach((f) => f(e));
const outside = { target: { closest: () => null } };
const inside = { target: { closest: (s) => (s === '[data-playback]' ? {} : null) } };
// An element whose querySelector gives the same child per selector and whose querySelectorAll('[data-speed]') gives
// one button per speed, so a test can read what syncPlayControl wrote.
const fakeEl = () => {
  const kids = new Map(), attrs = {};
  const speeds = P.SPEEDS.map((n) => ({ dataset: { speed: String(n) }, attrs: {}, setAttribute(k, v) { this.attrs[k] = String(v); } }));
  return { attrs, setAttribute: (k, v) => (attrs[k] = String(v)), innerHTML: '',
           querySelector: (s) => (kids.has(s) || kids.set(s, fakeEl()), kids.get(s)),
           querySelectorAll: (s) => (s === '[data-speed]' ? speeds : []), speeds };
};
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PlayTest(unittest.TestCase):
    def test_play_steps_to_the_end_and_stops_after_the_last(self):
        got = run("""
            const seen = [], states = [];
            let i = 178, settled = 0;
            const p = P.player({ ms: 5, step: (j) => { seen.push(j); i = j; }, sync: (on) => states.push(on), settle: () => settled++ });
            p.start({ next: () => (i < 181 ? i + 1 : null), last: (j) => j === 181 });
            await until(() => !p.on);
            out({ seen, states, on: p.on, settled, listening: listeners.keydown.size, hidden: docListeners.visibilitychange.size });""")
        self.assertEqual(got, {"seen": [179, 180, 181], "states": [True, False], "on": False, "settled": 1, "listening": 0,
                               "hidden": 0})

    def test_any_input_but_the_control_stops_it_and_ready_delays_it(self):
        got = run("""
            const seen = [];
            let go, settled = 0;
            const p = P.player({ ms: 5, step: (j) => seen.push(j), settle: () => settled++ });
            let k = 0;
            p.start({ next: () => k++, ready: new Promise((r) => (go = r)) });
            await sleep(20);
            const before = seen.length;
            go();
            await until(() => seen.length > 0);
            fire(listeners, 'pointerdown', inside);
            const kept = p.on;
            fire(listeners, 'keydown', outside);
            const n = seen.length;
            await sleep(20);
            out({ before, kept, stopped: !p.on, still: seen.length === n, ran: n > 0, settled });""")
        self.assertEqual(got, {"before": 0, "kept": True, "stopped": True, "still": True, "ran": True, "settled": 0})

    def test_without_stop_on_input_an_outside_input_keeps_it_playing(self):
        got = run("""
            let k = 0;
            const p = P.player({ ms: 5, step: () => {}, stopOnInput: false });
            p.start({ next: () => k++ });
            await until(() => k > 0);
            fire(listeners, 'pointerdown', outside);
            out({ on: p.on, listening: listeners.pointerdown?.size ?? 0 });
            p.stop();""")
        self.assertEqual(got, {"on": True, "listening": 0})

    def test_a_hidden_tab_pauses_and_settles_but_stop_does_not_settle(self):
        got = run("""
            let k = 0, settled = 0;
            const p = P.player({ ms: 5, step: () => {}, settle: () => settled++ });
            p.start({ next: () => k++ });
            await until(() => k > 0);
            document.hidden = true;
            fire(docListeners, 'visibilitychange');
            const hidden = { on: p.on, settled };
            document.hidden = false;
            p.start({ next: () => k++ });
            await until(() => k > 1);
            const was = p.stop(), again = p.stop();
            out({ hidden, was, again, settled });""")
        self.assertEqual(got, {"hidden": {"on": False, "settled": 1}, "was": True, "again": False, "settled": 1})

    def test_the_wait_starts_when_the_step_is_shown_not_after_the_frames(self):
        # At ×1 the frames pass inside the wait, as before the speeds: the wait is asked for right after step().
        got = run("""
            const marks = [];
            let k = 0;
            frameMs = 15;
            const p = P.player({ ms: 40, step: (j) => marks.push([j, frames]) });
            waits.length = 0;
            p.start({ next: () => k++, last: (j) => j === 2 });
            await until(() => !p.on);
            out({ marks, waits: waits.filter(([ms]) => ms === 40).map(([, , f]) => f) });""")
        self.assertEqual(got["marks"], [[0, 0], [1, 2], [2, 4]])
        self.assertEqual(got["waits"], [0, 2])  # asked before step's frames were painted

    def test_a_step_waits_for_the_frames_when_they_are_slower_than_the_wait(self):
        got = run("""
            const marks = [];
            let k = 0;
            frameMs = 30;
            const p = P.player({ ms: 1, step: (j) => marks.push([j, frames, performance.now()]) });
            p.start({ next: () => k++, last: (j) => j === 2 });
            await until(() => !p.on);
            out({ frames: marks.map(([, f]) => f), gaps: marks.slice(1).map(([, , at], j) => at - marks[j][2]) });""")
        self.assertEqual(got["frames"], [0, 2, 4])  # two frames between steps, never fewer
        for gap in got["gaps"]:
            self.assertGreaterEqual(gap, 59)

    def test_a_step_promise_is_awaited_and_false_stops(self):
        got = run("""
            const seen = [];
            let k = 0, release;
            const p = P.player({ ms: 1, step: (j) => (seen.push(j), j === 0 ? new Promise((r) => (release = r)) : j < 2) });
            p.start({ next: () => k++ });
            await until(() => seen.length > 0);
            await sleep(30);
            const held = [...seen];
            release(true);
            await until(() => !p.on);
            out({ held, seen, on: p.on });""")
        self.assertEqual(got, {"held": [0], "seen": [0, 1, 2], "on": False})

    def test_ready_false_stops_without_a_step(self):
        got = run("""
            const seen = [], states = [];
            const p = P.player({ ms: 1, step: (j) => seen.push(j), sync: (on) => states.push(on) });
            p.start({ next: () => 0, ready: Promise.resolve(false) });
            await until(() => states.length === 2);
            out({ seen, states, on: p.on });""")
        self.assertEqual(got, {"seen": [], "states": [True, False], "on": False})


@unittest.skipUnless(NODE, "node is not installed")
class SpeedTest(unittest.TestCase):
    def test_parse_speed(self):
        got = run("out([1, 2, 4, '4', 0, 3, 'x', null, undefined, ''].map(P.parseSpeed));")
        self.assertEqual(got, [1, 2, 4, 4, None, None, None, None, None, None])

    def test_the_speed_divides_the_wait(self):
        got = run("""
            const asked = async (n) => {
              P.setSpeed(n);
              let k = 0;
              const p = P.player({ ms: 40, step: () => {} });
              waits.length = 0;
              p.start({ next: () => k++ });
              await until(() => k > 2);
              p.stop();
              return [...new Set(waits.map(([ms]) => ms).filter((ms) => ms > 0))];
            };
            out([await asked(1), await asked(2), await asked(4)]);""")
        self.assertEqual(got, [[40], [20], [10]])

    def test_a_new_speed_rearms_the_wait_with_the_time_left(self):
        got = run("""
            const times = [];
            let k = 0;
            const p = P.player({ ms: 1000, step: () => times.push(performance.now()) });
            waits.length = 0;
            p.start({ next: () => k++ });
            await until(() => waits.some(([ms]) => ms === 1000));
            await sleep(100);
            P.setSpeed(4);
            const [[, armed]] = waits.filter(([ms]) => ms === 1000), [rearm, at] = waits[waits.length - 1];
            await until(() => times.length === 2);
            p.stop();
            out({ rearm, left: 250 - (at - armed), since: times[1] - times[0], steps: times.length });""")
        self.assertLessEqual(got["rearm"], 250)
        self.assertAlmostEqual(got["rearm"], max(0, got["left"]), delta=3)  # the wait left at ×4, not a new 250 ms
        # Never before 250 ms from when the wait began, give or take node's timer clock: libuv starts a timer from the
        # loop's cached time (whole milliseconds, taken when the loop last woke), so by performance.now() a wait can end
        # a little over a millisecond early (248.8 ms seen under a full test run).
        self.assertGreaterEqual(got["since"], 248)

    def test_the_speed_is_kept_per_viewer(self):
        got = run("""
            const first = P.speed();
            P.setSpeed(2); P.setSpeed(3);
            out({ first, now: P.speed(), stored: store.get('spainciv.playSpeed') });""")
        self.assertEqual(got, {"first": 1, "now": 2, "stored": "2"})
        got = run("store.set('spainciv.playSpeed', '4'); out(P.speed());")
        self.assertEqual(got, 4)
        got = run("store.set('spainciv.playSpeed', '8'); out(P.speed());")
        self.assertEqual(got, 1)

    def test_blocked_storage_is_one_times_and_a_choice_still_works(self):
        got = run("storageThrows = true; const a = P.speed(); P.setSpeed(4); out([a, P.speed()]);")
        self.assertEqual(got, [1, 4])


@unittest.skipUnless(NODE, "node is not installed")
class ControlTest(unittest.TestCase):
    def test_the_control_html(self):
        got = run("""
            P.setSpeed(2);
            const h = P.playControl({ cls: 'wk-btn', title: 'Año a año, de 1988 a 2026' });
            out({ h, plays: h.match(/data-play\\b/g).length, speeds: [...h.matchAll(/data-speed="(\\d)" aria-pressed="(\\w+)" aria-label="([^"]*)"/g)].map((m) => m.slice(1)) });""")
        h = got["h"]
        self.assertTrue(h.startswith('<span class="pb" data-playback>'))
        self.assertIn('<button type="button" class="wk-btn pb-toggle" data-play aria-pressed="false" title="Año a año, de 1988 a 2026">', h)
        self.assertIn('</button><span class="pb-label" aria-hidden="true">Velocidad</span><span class="pb-speed" role="group" aria-label="Velocidad" title="Divide entre 2 o 4 la espera', h)
        self.assertEqual(got["plays"], 1)
        self.assertEqual(got["speeds"], [["1", "false", "Velocidad ×1"], ["2", "true", "Velocidad ×2"], ["4", "false", "Velocidad ×4"]])

    def test_sync_and_bind(self):
        got = run("""
            const host = fakeEl();
            let toggled = 0;
            P.bindPlayControl(host, { toggle: () => toggled++ });
            host.querySelector('[data-play]').onclick();
            P.syncPlayControl(host, true, 'Año a año');
            const on = { html: host.querySelector('[data-play]').innerHTML, pressed: host.querySelector('[data-play]').attrs['aria-pressed'] };
            host.querySelector('.pb-speed').onclick({ target: { closest: (s) => (s === '[data-speed]' ? { dataset: { speed: '4' } } : null) } });
            const speeds = host.speeds.map((b) => b.attrs['aria-pressed']);
            P.syncPlayControl(host, false, 'Año a año');
            P.syncPlayControl(null, false, 'nada');
            out({ toggled, on, speeds, speed: P.speed(), off: host.querySelector('[data-play]').innerHTML,
                  pressed: host.querySelector('[data-play]').attrs['aria-pressed'] });""")
        self.assertEqual(got["toggled"], 1)
        self.assertEqual(got["on"], {"html": '<span aria-hidden="true">❚❚</span> Pausa', "pressed": "true"})
        self.assertEqual((got["speeds"], got["speed"]), (["false", "false", "true"], 4))
        self.assertEqual((got["off"], got["pressed"]), ('<span aria-hidden="true">▶</span> Año a año', "false"))


if __name__ == "__main__":
    unittest.main()
