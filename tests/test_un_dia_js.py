"""«Un día en España» in the browser (web/js/ext/unDia/model.js) on Spain's un_dia.json, and the mean solar noon of «La
comida y el sol» (web/js/ext/sun/solar.js meanNoon) against the day-by-day noon. Run with node; skipped without it."""

import json
import unittest

from test_lens_panel_js import NODE, run

PRELUDE = """
import { readFileSync } from 'node:fs';
const M = await import('./web/js/ext/unDia/model.js');
const S = await import('./web/js/ext/sun/solar.js');
const { approxPct } = await import('./web/js/approx.js');
const doc = JSON.parse(readFileSync('sites/es/data/un_dia.json', 'utf8'));
const out = (x) => console.log(JSON.stringify(x));
"""


def js(body: str):
    return run(PRELUDE + body, "")


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_slots_and_their_clock_times(self):
        got = js("""out([M.slotTime(doc, 0), M.slotTime(doc, 51), M.slotTime(doc, 108), M.slotTime(doc, 143),
                         M.parseSlot('1430', doc), M.parseSlot('14:30', doc), M.parseSlot('0000', doc), M.parseSlot('0550', doc),
                         M.parseSlot('1435', doc), M.parseSlot('2460', doc), M.parseSlot('x', doc), M.slotSlug(doc, 51)]);""")
        self.assertEqual(got, ["06:00", "14:30", "00:00", "05:50", 51, 51, 108, 143, None, None, None, "1430"])

    def test_default_view_and_link_values(self):
        got = js("""out([M.defaultView(doc), M.isDefault(doc, M.defaultView(doc)),
                         M.isDefault(doc, { ...M.defaultView(doc), slot: 52 }),
                         M.oneOf('tele', ['come', 'tele'], 'come'), M.oneOf('nada', ['come', 'tele'], 'come')]);""")
        self.assertEqual(got, [{"slot": 51, "activity": "come", "day": "todos"}, True, False, "tele", "come"])

    def test_each_hex_takes_its_units_share_and_ceuta_melilla_are_one(self):
        got = js("""
            const states = [{ fips: '15' }, { fips: '51' }, { fips: '52' }, { fips: '35' }];
            const units = M.cellUnits(doc, Int32Array.from([0, -1, 1, 2, 3]), states);
            const view = M.defaultView(doc);
            out({ units, values: M.viewValues(doc, view, units),
                  want: ['12', '18', '05'].map((u) => doc.units[u].share.todos.come[51] / 1000) });""")
        self.assertEqual(got["units"], ["12", None, "18", "18", "05"])
        v, w = got["values"], got["want"]
        self.assertEqual(v, [w[0], None, w[1], w[1], w[2]])

    def test_verdicts_follow_the_file(self):
        got = js("""
            const view = M.defaultView(doc), { above, below } = M.verdicts(doc, view);
            const all = Object.keys(doc.units).filter((u) => u !== 'ES');
            out({ above, below, plus: all.filter((u) => doc.units[u].verdict.todos.come[51] === '+'),
                  minus: all.filter((u) => doc.units[u].verdict.todos.come[51] === '-'), spain: M.verdictOf(doc, 'ES', view) });""")
        self.assertEqual(sorted(got["above"]), sorted(got["plus"]))
        self.assertEqual(sorted(got["below"]), sorted(got["minus"]))
        self.assertIsNone(got["spain"])

    def test_one_rounded_figure(self):
        got = js("""out([0.4, 0.396, 0.37, 0.43, 0.1, 0.97, 0.02].flatMap((x) =>
                     [M.shareWords(x, 'es', approxPct).text, M.shareWords(x, 'en', approxPct).text]));""")
        self.assertEqual(got, ["cuatro de cada diez", "four in ten", "cuatro de cada diez", "four in ten",
                               "casi cuatro de cada diez", "almost four in ten", "más de cuatro de cada diez",
                               "over four in ten", "una de cada diez", "one in ten", "casi todos", "almost everyone",
                               "el 2 %", "2%"])

    def test_minutes_in_words(self):
        got = js("out([3.6, 5, 38, 49, 53, 82, 96].map((m) => M.minutesWords(m, 'es')).concat([M.minutesWords(-53, 'en')]));")
        self.assertEqual(got, ["casi 5 minutos", "unos 5 minutos", "casi 40 minutos", "unos 50 minutos",
                               "casi una hora", "casi hora y media", "más de hora y media", "almost an hour"])

    def test_lunch_against_the_noon(self):
        got = js("""
            const units = ['12', null, '04'];
            const gaps = M.lunchGaps(doc, 'summer', units, (cell) => 870);
            out({ gaps, want: [doc.lunch['12'].summer.centre - 870, null, doc.lunch['04'].summer.centre - 870],
                  domain: M.lunchDomain([[-5.2, 53.1], [96.4, null]]), ext: M.lunchExtremes([10, null, -3, 40]),
                  clock: M.lunchClock(doc), tenths: [M.clockTenths(879.25, 'es'), M.clockTenths(879.96, 'en')] });""")
        self.assertEqual(got["gaps"], got["want"])
        self.assertEqual(got["domain"], [-97, 97])
        self.assertEqual(got["ext"], {"near": {"cell": 2, "gap": -3}, "far": {"cell": 3, "gap": 40}})
        self.assertEqual(got["clock"], {"same": True, "time": "14:40"})  # INE's diaries: 14:39 in summer, 14:40 in winter
        self.assertEqual(got["tenths"], ["14:39,3", "14:40.0"])

    def test_seasons_are_the_files(self):
        got = js("out(M.SEASONS.map((s) => M.seasonDays(doc, s)));")
        self.assertEqual(got, [{"first": {"y": 2010, "m": 4, "d": 1}, "last": {"y": 2010, "m": 9, "d": 30}},
                               {"first": {"y": 2010, "m": 1, "d": 1}, "last": {"y": 2010, "m": 3, "d": 31}}])


@unittest.skipUnless(NODE, "node is not installed")
class MeanNoonTest(unittest.TestCase):
    PLACES = {"Muxía": (43.104, -9.217), "Maó": (39.8885, 4.2658), "Las Palmas": (28.1235, -15.4363)}

    def test_mean_noon_is_the_mean_of_each_days_noon(self):
        got = js(f"""
            const places = {json.dumps(list(self.PLACES.values()))};
            const seasons = [[{{ y: 2010, m: 4, d: 1 }}, {{ y: 2010, m: 9, d: 30 }}], [{{ y: 2010, m: 1, d: 1 }}, {{ y: 2010, m: 3, d: 31 }}]];
            out(places.flatMap(([lat, lon]) => seasons.map(([a, b]) => {{
              const days = S.daysFrom(a, b);
              const direct = days.reduce((s, d) => s + S.sunDay(d, lat, lon).exact.noon, 0) / days.length;
              return [S.meanNoon(days, lon), direct, days.length];
            }})));""")
        for mean, direct, n in got:
            self.assertAlmostEqual(mean, direct, delta=0.1)
            self.assertIn(n, (183, 90))

    def test_rounding_the_longitude_moves_the_noon_by_seconds(self):
        got = js("""const days = S.daysFrom({ y: 2010, m: 1, d: 1 }, { y: 2010, m: 3, d: 31 });
                    out([S.meanNoon(days, -9.217), S.meanNoon(days, -9.22)]);""")
        self.assertLess(abs(got[0] - got[1]) * 60, 3)

    def test_noon_utc_is_the_noon_of_sun_times(self):
        got = js("const d = { y: 2026, m: 6, d: 21 }; out([S.noonUTC(d, -3.7), S.sunTimesUTC(d, 40.4, -3.7).noon]);")
        self.assertEqual(got[0], got[1])


if __name__ == "__main__":
    unittest.main()
