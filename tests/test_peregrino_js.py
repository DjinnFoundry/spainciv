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

    def test_stopping_or_waiting_by_choice(self):
        got = run("""out([A.walk(fixture(), 9, SUN, (e, i) => (i === 1 ? 'parar' : 'seguir')),
                          A.walk(fixture(), 9, SUN, () => 'esperar')]);""")
        self.assertEqual((got[0]["outcome"], got[0]["reached"], got[0]["km"]), ("stopped", "C", 4))
        self.assertEqual((got[1]["outcome"], got[1]["reached"], got[1]["km"]), ("waiting", "B", 2))

    def test_latest_hour(self):
        # 10 km (2.5 h) without a fountain on a day from 12 to 36 °C: leaving at 7 drinks about 1.2 L, at 8 more than 1.5.
        got = run("""const f = fixture({ km: 10, fountains: [], towns: [{ name: 'D', km: 10 }], heat: [{ ...HOT, tmin: 12, tmax: 36 }] });
            out([A.latestHour(f, SUN), A.HOURS.map((h) => A.walk(f, h, SUN).outcome)]);""")
        self.assertEqual(got[0], 7)
        self.assertEqual(got[1][:4], ["arrived", "arrived", "arrived", "dry"])
        self.assertIsNone(run("out(A.latestHour(fixture({ km: 20, fountains: [], towns: [{ name: 'D', km: 20 }] }), SUN));"))

    def test_the_dry_stretch_of_stage_sixteen(self):
        got = run("const s = doc.stages[15], sun = A.sunFor(s, 2026); out([5, 8].map((h) => A.walk(s, h, sun)).map((r) => [r.outcome, r.reached]));")
        self.assertEqual(got, [["arrived", "Terradillos de los Templarios"], ["dry", "Abadía de Santa María de Benevivede"]])


@unittest.skipUnless(NODE, "node is not installed")
class RecordTest(unittest.TestCase):
    def test_normalize_drops_tampered_data(self):
        got = run("""out([A.normalize(null), A.normalize('x'), A.normalize([1]),
            A.normalize({ a: { best: 7, tries: 2 }, b: { best: 4, tries: 1 }, c: { best: 7 }, d: 'x', e: { best: 7.5, tries: -1 } }),
            A.normalize({ a: { best: 7, tries: 2 }, z: { best: 6, tries: 1 } }, ['a'])]);""")
        self.assertEqual(got[:3], [{}, {}, {}])
        self.assertEqual(got[3], {"a": {"best": 7, "tries": 2}, "b": {"best": None, "tries": 1}})
        self.assertEqual(got[4], {"a": {"best": 7, "tries": 2}})

    def test_record_keeps_the_latest_arrival(self):
        got = run("""let s = A.record(null, 'X', 6, 'arrived'); s = A.record(s, 'X', 9, 'dry'); s = A.record(s, 'X', 5, 'arrived');
            s = A.record(s, 'X', 7, 'waiting'); out(s);""")
        self.assertEqual(got, {"X": {"best": 6, "tries": 3}})


if __name__ == "__main__":
    unittest.main()
