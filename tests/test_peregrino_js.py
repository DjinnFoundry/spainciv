"""«Andar en agosto», the Camino tab's August walk (web/js/ext/game/agosto.js; DECISIONS A224, E524, E525): the
diurnal curve, the drinking rates, the walk town by town, the latest departure that arrives and the stored record, on
fixtures and on Spain's peregrino.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
import { overlay } from './web/js/app/data.js';
const LANG = %(lang)s;
const file = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const load = (n) => (LANG === 'es' ? file(n) : overlay(file(n), file(`${n}.${LANG}`)));
const world = load('world');
setCountry({ country: { ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' } }, null);
const A = await import('./web/js/ext/game/agosto.js');
const doc = load('peregrino');
const out = (x) => console.log(JSON.stringify(x));
// A flat 8 km stage at a steady 30 °C (0.75 L/h, 0.1875 L/km: the bottle lasts exactly 8 km), a fountain at town C.
const HOT = { tmin: 30, tmax: 30, cell: 1, from: 'grid', km: 0 };
const SUN = { rise: 6, set: 20 };
const fixture = (over = {}) => ({ n: 1, id: 'X', from: 'A', to: 'D', km: 8,
  towns: [{ name: 'B', km: 2 }, { name: 'C', km: 4 }, { name: 'D', km: 8 }],
  fountains: [{ km: 4, x: 0, y: 0 }], heat: [HOT], ...over });
"""


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE % {"lang": json.dumps(lang)} + body], cwd=ROOT,
                         capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class CurveTest(unittest.TestCase):
    def test_parton_logan(self):
        got = run("""
            const { a, c } = A.PL, rise = 7, set = 21, Y = set - rise, peak = rise + c + (Y + 2 * a) / 2;
            out({ low: A.airTemp(rise + c, 12, 30, rise, set), peak: A.airTemp(peak, 12, 30, rise, set), peakH: peak,
                  before: A.airTemp(peak - 0.5, 12, 30, rise, set), after: A.airTemp(peak + 0.5, 12, 30, rise, set),
                  set: A.airTemp(set, 12, 30, rise, set), night: [22, 24, 26, 30].map((h) => A.airTemp(h, 12, 30, rise, set)),
                  wrapped: A.airTemp(2, 12, 30, rise, set) === A.airTemp(26, 12, 30, rise, set) });
        """)
        self.assertAlmostEqual(got["low"], 12)
        self.assertLess(got["peakH"], 21)  # the peak, at rise + c + (Y + 2a) / 2, comes before sunset
        self.assertAlmostEqual(got["peak"], 30)
        self.assertLess(got["before"], got["peak"])
        self.assertLess(got["after"], got["peak"])
        night = got["night"]
        self.assertTrue(got["set"] > night[0] > night[1] > night[2] > night[3] > 12, night)  # decays after sunset
        self.assertTrue(got["wrapped"])

    def test_rates_at_the_band_edges(self):
        got = run("out([19.99, 20, 24.99, 25, 40].map(A.rate));")
        self.assertEqual(got, [0.25, 0.5, 0.5, 0.75, 0.75])
        self.assertEqual(run("out([A.PACE_KMH, A.BOTTLE_L, A.HOURS]);"), [4, 1.5, [5, 6, 7, 8, 9, 10, 11, 12]])

    def test_sun_at_the_stage_s_middle(self):
        got = run("const s = doc.stages[12]; out(A.sunFor(s, 2026));")
        self.assertEqual((got["abbr"], got["year"]), ("CEST", 2026))
        self.assertTrue(7 < got["rise"] < 7.6 and 21 < got["set"] < 21.5, got)  # Burgos, 15 August: about 7:23 and 21:17


@unittest.skipUnless(NODE, "node is not installed")
class WalkTest(unittest.TestCase):
    def test_arrives_refilling_at_a_fountain_on_a_town(self):
        got = run("out(A.walk(fixture(), 9, SUN));")
        self.assertEqual((got["outcome"], got["reached"], got["km"]), ("arrived", "D", 8))
        towns = [e for e in got["events"] if e["kind"] in ("town", "end")]
        self.assertEqual([e["name"] for e in towns], ["B", "C", "D"])
        self.assertEqual(towns[1]["water"], 1.5)  # the fountain at C fills the bottle before C is reached
        self.assertEqual(towns[2]["water"], 0.75)
        self.assertAlmostEqual(got["hour"], 11)
        self.assertTrue(all(e["water"] <= 1.5 for e in got["events"]))

    def test_the_bottle_never_holds_more_than_it_can(self):
        got = run("""const f = fixture({ fountains: [0.1, 0.2, 1, 3.95, 4, 4, 6].map((km) => ({ km, x: 0, y: 0 })) });
            out(A.walk(f, 9, SUN).events.map((e) => e.water));""")
        self.assertLessEqual(max(got), 1.5)

    def test_running_dry_ends_at_the_previous_town_or_the_start(self):
        got = run("""out([A.walk(fixture({ km: 10, fountains: [], towns: [{ name: 'B', km: 2 }, { name: 'C', km: 4 }, { name: 'D', km: 10 }] }), 9, SUN),
                          A.walk(fixture({ km: 10, fountains: [], towns: [{ name: 'D', km: 10 }] }), 9, SUN)]);""")
        self.assertEqual([(r["outcome"], r["reached"], r["km"]) for r in got], [("dry", "C", 8), ("dry", "A", 8)])
        self.assertEqual(got[0]["events"][-1]["kind"], "dry")

    def test_the_departure_hour_is_the_only_choice(self):
        # walk() takes no per-town decision: the same stage and hour always end the same way (E524).
        got = run("out([A.walk.length, A.walk(fixture(), 9, SUN).outcome, A.walk(fixture(), 9, SUN, 0.5).outcome]);")
        self.assertEqual(got, [3, "arrived", "dry"])

    def test_latest_hour(self):
        # 10 km (2.5 h) without a fountain on a day from 12 to 36 °C: leaving at 7 drinks about 1.2 L, at 8 more than 1.5.
        got = run("""const f = fixture({ km: 10, fountains: [], towns: [{ name: 'D', km: 10 }], heat: [{ ...HOT, tmin: 12, tmax: 36 }] });
            out([A.latestHour(f, SUN), A.HOURS.map((h) => A.walk(f, h, SUN).outcome)]);""")
        self.assertEqual(got[0], 7)
        self.assertEqual(got[1][:4], ["arrived", "arrived", "arrived", "dry"])
        self.assertIsNone(run("out(A.latestHour(fixture({ km: 20, fountains: [], towns: [{ name: 'D', km: 20 }] }), SUN));"))

    def test_the_dry_stretch_of_stage_sixteen(self):
        got = run("const s = doc.stages[15], sun = A.sunFor(s, 2026); out([5, 8].map((h) => A.walk(s, h, sun)).map((r) => [r.outcome, r.reached]));")
        self.assertEqual(got, [["arrived", "Terradillos de los Templarios"], ["dry", "Abadía de Santa María de Benevívere"]])

    def test_which_stages_can_be_lost(self):
        # On Spain's peregrino.json with 1.5 L every stage arrives leaving at 5:00, and these thirteen lose at some hour
        # (E524); with 1 L, four arrive at no hour.
        got = run("""const sun = (s) => A.sunFor(s, 2026);
            out([doc.stages.every((s) => A.walk(s, 5, sun(s)).outcome === 'arrived'),
                 doc.stages.filter((s) => A.losable(s, sun(s))).map((s) => s.n),
                 doc.stages.filter((s) => A.latestHour(s, sun(s), 1) === null).map((s) => s.n)]);""")
        self.assertTrue(got[0])
        self.assertEqual(got[1], [5, 6, 7, 8, 11, 13, 16, 17, 18, 21, 26, 28, 32])
        self.assertEqual(got[2], [8, 13, 16, 23])

    def test_the_latest_line_never_claims_a_limit_the_data_do_not_set(self):
        got = run("""out(doc.stages.map((s) => { const sun = A.sunFor(s, 2026), latest = A.latestHour(s, sun);
            return [latest, A.sentences(s, A.walk(s, 5, sun), 5, latest).latest]; }));""")
        self.assertTrue(any(latest == 12 for latest, _ in got))
        for latest, line in got:
            if latest == 12:
                self.assertTrue(line.startswith("Con esta botella se llega a cualquier hora"), line)
            else:
                self.assertTrue(line.startswith("Se podía salir hasta"), line)

    def test_a_dry_verdict_says_how_far_and_the_last_town_passed(self):
        got = run("""const f = fixture({ km: 10, fountains: [], towns: [{ name: 'B', km: 2 }, { name: 'D', km: 10 }] });
            const g = fixture({ km: 10, fountains: [], towns: [{ name: 'D', km: 10 }] });
            out([f, g].map((s) => A.sentences(s, A.walk(s, 9, SUN), null, null).verdict));""")
        self.assertEqual(got, ["Te quedaste sin agua tras andar ocho km; el último pueblo que pasaste fue B.",
                               "Te quedaste sin agua tras andar ocho km, antes del primer pueblo."])


@unittest.skipUnless(NODE, "node is not installed")
class TrackTest(unittest.TestCase):
    def test_the_marker_follows_the_shorter_last_step(self):
        # A 1.2 km stage sampled every 0.5 km: points at 0, 0.5, 1.0 and 1.2 (x = km * 10).
        got = run("const tr = [[0, 0], [5, 0], [10, 0], [12, 0]]; out([0, 0.25, 0.5, 1.1, 1.2].map((km) => A.trackPoint(tr, 0.5, 1.2, km)[0]));")
        for x, want in zip(got, [0, 2.5, 5, 11, 12]):
            self.assertAlmostEqual(x, want)

    def test_near_the_end_of_a_real_stage(self):
        got = run("""const s = doc.stages[0], n = s.track.length, km = s.km - 0.1;
            const [a, b] = [s.track[n - 2], s.track[n - 1]], f = (km - doc.track_km * (n - 2)) / (s.km - doc.track_km * (n - 2));
            out([A.trackPoint(s.track, doc.track_km, s.km, km), [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]]);""")
        self.assertAlmostEqual(got[0][0], got[1][0])
        self.assertAlmostEqual(got[0][1], got[1][1])


@unittest.skipUnless(NODE, "node is not installed")
class RecordTest(unittest.TestCase):
    def test_normalize_drops_tampered_data(self):
        got = run("""out([A.normalize(null), A.normalize('x'), A.normalize([1]),
            A.normalize({ a: 7, b: 4, c: { best: 7 }, d: 'x', e: 7.5, f: 12 }), A.normalize({ a: 7, z: 6 }, ['a'])]);""")
        self.assertEqual(got[:3], [{}, {}, {}])
        self.assertEqual(got[3], {"a": 7, "f": 12})
        self.assertEqual(got[4], {"a": 7})

    def test_record_keeps_the_latest_arrival(self):
        got = run("""let s = A.record(null, 'X', 6, 'arrived'); s = A.record(s, 'X', 9, 'dry'); s = A.record(s, 'X', 5, 'arrived');
            const dryOnly = A.record(null, 'Y', 8, 'dry'); out([s, A.record(s, 'X', 8, 'arrived'), dryOnly]);""")
        self.assertEqual(got, [{"X": 6}, {"X": 8}, {}])



@unittest.skipUnless(NODE, "node is not installed")
class HookTest(unittest.TestCase):
    """The Camino tab's hook (caminoPanel.mountAgosto, A224) on a stand-in app and DOM: the section fills its slot once
    peregrino.json loads, its overlay is registered only while it is open, leaving the tab removes it, coming back keeps
    the section open and puts the overlay back, and a section that throws while drawing leaves no overlay behind."""

    BODY = """
        setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['camino', 'peregrino'] } }, null);
        globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ({}) }) };
        const { caminoTab } = await import('./web/js/ext/game/caminoPanel.js');
        const C = await import('./web/js/ext/game/camino.js');
        const camino = load('camino'), states = load('states');
        const overlays = new Map();
        const app = { registerOverlay: (o) => (overlays.set(o.id, o), () => overlays.delete(o.id)),
          highlightBounds: () => ({ x0: 0, y0: 0, x1: 9, y1: 9 }), fitBounds() {}, requestDraw() {}, setHighlight() {},
          loadData: async (name) => (name === 'peregrino' ? doc : null), state: {}, cam: { scale: 2 }, ui: { toast() {} } };
        const w = { raw: { states }, grid: { cx: (c) => c % 100, cy: (c) => Math.floor(c / 100), corners: Array.from({ length: 6 }, () => [1, 1]) } };
        const tab = caminoTab(app, camino, { w, shown: () => true, state: () => C.normalize(null), day: () => 230, puzzle: () => ({}),
          begin() {}, storageOk: () => true, shareUrl: (v) => `https://x/#juego=${v}`, downloadCard() {} });
        const details = { open: false, listeners: {}, addEventListener(t, f) { this.listeners[t] = f; } };
        let broken = false;
        const slot = { innerHTML: '', querySelector: (sel) => (sel === '.gm-agosto' && !broken ? details : null), querySelectorAll: () => [] };
        const el = { innerHTML: '', querySelector: (sel) => (sel === '.gm-agosto-slot' ? slot : null), querySelectorAll: () => [] };
        const tick = () => new Promise((r) => setTimeout(r, 20));
        const has = () => overlays.has('game-agosto');
        const log = {};
        tab.render(el); await tick(); await tick();
        log.filled = slot.innerHTML.includes('Andar la etapa') && slot.innerHTML.includes('hay horas que no llegan');
        log.closedNoOverlay = !has();
        details.open = true; details.listeners.toggle();
        log.openOverlay = has();
        tab.leave();
        log.leftNoOverlay = !has() && !overlays.has('game-camino');
        tab.render(el); await tick();
        log.backOpen = has() && /<details class="gm-agosto" open>/.test(slot.innerHTML);
        broken = true; tab.render(el); await tick();
        log.brokenNoOverlay = !has();
        broken = false; tab.render(el); await tick(); await tick();
        log.freshClosed = !has() && slot.innerHTML.includes('Andar la etapa');
        out(log);
    """

    def test_the_hook(self):
        got = run(self.BODY)
        self.assertEqual(got, {"filled": True, "closedNoOverlay": True, "openOverlay": True, "leftNoOverlay": True,
                               "backOpen": True, "brokenNoOverlay": True, "freshClosed": True})


if __name__ == "__main__":
    unittest.main()
