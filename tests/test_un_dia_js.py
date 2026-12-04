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
const { overlay } = await import('./web/js/app/data.js');
const docEn = overlay(structuredClone(doc), JSON.parse(readFileSync('sites/es/data/un_dia.en.json', 'utf8')));
const out = (x) => console.log(JSON.stringify(x));
const { setCountry } = await import('./web/js/app/country.js');
const { t } = await import('./web/js/i18n.js');
const useLang = (lang) => setCountry({ country: { id: 'es', lang, locale: lang === 'es' ? 'es-ES' : 'en-IE', data: ['un_dia'] } }, null);
const views = () => doc.day_types.flatMap((day) => doc.activities.flatMap((a) =>
  Array.from({ length: doc.slots }, (_, slot) => ({ slot, activity: a.id, day }))));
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
        got = js("""out([0.4, 0.396, 0.37, 0.43, 0.1, 0.97, 0.02, 0.001, 0].flatMap((x) =>
                     [M.shareWords(x, 'es', approxPct).text, M.shareWords(x, 'en', approxPct).text]));""")
        self.assertEqual(got, ["cuatro de cada diez", "four in ten", "cuatro de cada diez", "four in ten",
                               "casi cuatro de cada diez", "almost four in ten", "más de cuatro de cada diez",
                               "over four in ten", "una de cada diez", "one in ten", "casi todos", "almost everyone",
                               "el 2 %", "2%", "el 0,1 %", "0.1%", "casi nadie", "almost no one"])

    def test_the_sentence_of_every_spain_cell(self):
        """Every slot, activity and day type of Spain gives a sentence, the 24 cells where Spain's share is 0 too (TV at
        05:00-05:50, eating at 03:10-04:40 Monday to Thursday), in both languages."""
        got = js("""
            const res = {};
            for (const lang of ['es', 'en']) {
              useLang(lang);
              const d = lang === 'es' ? doc : docEn;
              res[lang] = views().map((v) => ({ v, zero: d.units.ES.share[v.day][v.activity][v.slot] === 0,
                                                text: M.peopleSentence(d, v, lang, t, approxPct) }));
            }
            out(res);""")
        es, en = got["es"], got["en"]
        self.assertEqual(len(es), 3 * 4 * 144)
        zero = [x for x in es if x["zero"]]
        self.assertEqual(len(zero), 24)
        for x in zero:
            self.assertRegex(x["text"], r"^(A las|De lunes a jueves, a las|De viernes a domingo, a las) \d\d:\d\d casi "
                                        r"nadie está (viendo la tele|comiendo|durmiendo|trabajando)\.", x)
        for x in es + en:
            self.assertNotIn("{", x["text"])
            self.assertTrue(x["text"].endswith("."), x)
        by = {json.dumps(x["v"], sort_keys=True): x["text"] for x in en}
        self.assertEqual(by[json.dumps({"slot": 51, "activity": "come", "day": "todos"}, sort_keys=True)],
                         "At 14:30, four in ten people are eating.")  # Spain: 40 %
        self.assertIn("almost no one is watching TV.",
                      by[json.dumps({"slot": 140, "activity": "tele", "day": "todos"}, sort_keys=True)])

    def test_inés_warning_on_few_diaries(self):
        got = js("""
            useLang('es');
            const tele = { slot: 140, activity: 'tele', day: 'todos' }, come = M.defaultView(doc);
            out({ sample: [doc.units['13'].sample.todos.tele[140], doc.units['13'].sample.todos.come[51],
                           doc.units.ES.sample.todos.tele[140]],
                  few: M.peopleTip(doc, '13', tele, t), ok: M.peopleTip(doc, '13', come, t),
                  margin: doc.units['13'].margin.todos.come[51], reliable: M.reliable(doc, '13', tele),
                  sentence: M.peopleSentence(doc, tele, 'es', t, approxPct) });""")
        self.assertEqual(got["sample"][1], ".")
        self.assertIn(got["sample"][0], ("z", "l"))
        self.assertFalse(got["reliable"])
        self.assertIn("menos de 30 diarios: el INE no da por fiables estas cifras", got["few"])
        self.assertNotIn("±", got["few"])
        self.assertIn(f"±\u00a0{round(got['margin'] / 10)} puntos", got["ok"])
        self.assertRegex(got["ok"], r"España: \d+\u00a0%$")
        if got["sample"][2] != ".":
            self.assertIn("el INE no da por fiable esta cifra", got["sentence"])

    def test_every_spain_cell_has_its_sample_mark(self):
        got = js("""out(Object.keys(doc.units).flatMap((u) => views().map((v) => doc.units[u].sample[v.day][v.activity][v.slot])));""")
        self.assertTrue(set(got) <= {"z", "l", "."})
        self.assertEqual(len(got), 19 * 3 * 4 * 144)

    def test_no_verdict_on_few_diaries_or_at_the_ends(self):
        got = js("""out(Object.keys(doc.units).filter((u) => u !== 'ES').flatMap((u) => views()
            .filter((v) => M.verdictOf(doc, u, v) !== '0')
            .map((v) => [doc.units[u].sample[v.day][v.activity][v.slot], doc.units[u].share[v.day][v.activity][v.slot]])));""")
        self.assertTrue(got)
        for mark, share in got:
            self.assertEqual(mark, ".")
            self.assertTrue(0 < share < 1000)

    def test_the_table_is_spain_then_by_name(self):
        got = js("""out([M.tableOrder(doc, 'es').map((c) => doc.units[c].name)]);""")[0]
        self.assertEqual(got[0], "España")
        self.assertEqual(got[1:3], ["Andalucía", "Aragón"])
        self.assertEqual(got[1:], sorted(got[1:], key=lambda n: n.lower().replace("á", "a").replace("í", "i")))

    def test_minutes_in_words(self):
        got = js("out([0.2, 2, 3.6, 4, 5, 38, 49, 53, 82, 96].map((m) => M.minutesWords(m, 'es')).concat([M.minutesWords(-53, 'en'), M.minutesWords(-0.4, 'en')]));")
        self.assertEqual(got, [None, None, "unos 4 minutos", "unos 4 minutos", "unos 5 minutos", "casi 40 minutos",
                               "unos 50 minutos", "casi una hora", "casi hora y media", "más de hora y media",
                               "almost an hour", None])

    def test_lunch_against_the_noon(self):
        got = js("""
            const units = ['12', null, '04'];
            const gaps = M.lunchGaps(doc, 'summer', units, (cell) => 870);
            out({ gaps, want: [doc.lunch['12'].summer.centre - 870, null, doc.lunch['04'].summer.centre - 870],
                  domain: M.lunchDomain([[-5.2, 53.1], [96.4, null]]), ext: M.lunchExtremes([10, null, -3, 40]),
                  clock: M.lunchClock(doc) });""")
        self.assertEqual(got["gaps"], got["want"])
        self.assertEqual(got["domain"], [-97, 97])
        self.assertEqual(got["ext"], {"near": {"cell": 2, "gap": -3}, "far": {"cell": 3, "gap": 40}})
        self.assertEqual(got["clock"], {"same": True, "time": "14:40"})  # INE's diaries: 14:39 in summer, 14:40 in winter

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

    def test_mean_noon_plus_four_minutes_a_degree_is_constant_within_a_zone(self):
        got = js("""const seasons = [S.daysFrom({ y: 2010, m: 4, d: 1 }, { y: 2010, m: 9, d: 30 }),
                                     S.daysFrom({ y: 2010, m: 1, d: 1 }, { y: 2010, m: 3, d: 31 })];
                    out(seasons.map((days) => ({ ce: [-9.3, -3.7, 0, 4.3].map((lon) => S.meanNoon(days, lon) + 4 * lon),
                                                 we: [-18.2, -13.4].map((lon) => S.meanNoon(days, lon) + 4 * lon) })));""")
        for season in got:
            for zone in ("ce", "we"):
                self.assertLess(max(season[zone]) - min(season[zone]), 0.01, (zone, season[zone]))
            self.assertAlmostEqual(season["ce"][0] - season["we"][0], 60, delta=0.01)  # an hour of clock between them

    def test_mean_noon_of_many_longitudes_matches_each_one(self):
        got = js(f"""
            const seasons = [S.daysFrom({{ y: 2010, m: 4, d: 1 }}, {{ y: 2010, m: 9, d: 30 }}),
                             S.daysFrom({{ y: 2010, m: 1, d: 1 }}, {{ y: 2010, m: 3, d: 31 }})];
            const lons = [-3.7, ...{json.dumps([lon for _, lon in self.PLACES.values()])}, -17.9];
            out(seasons.flatMap((days) => {{ const at = S.meanNoonOf(days); return lons.map((lon) => [at(lon), S.meanNoon(days, lon)]); }}));""")
        for fast, slow in got:
            self.assertAlmostEqual(fast, slow, delta=0.01)

    def test_madrids_mean_noon_moves_about_47_minutes_with_the_clock(self):
        got = js("""out([S.daysFrom({ y: 2010, m: 4, d: 1 }, { y: 2010, m: 9, d: 30 }),
                         S.daysFrom({ y: 2010, m: 1, d: 1 }, { y: 2010, m: 3, d: 31 })].map((d) => S.meanNoon(d, -3.7036)));""")
        self.assertEqual([round(m) for m in got], [14 * 60 + 15, 13 * 60 + 28])

    def test_noon_utc_is_the_noon_of_sun_times(self):
        got = js("const d = { y: 2026, m: 6, d: 21 }; out([S.noonUTC(d, -3.7), S.sunTimesUTC(d, 40.4, -3.7).noon]);")
        self.assertEqual(got[0], got[1])


if __name__ == "__main__":
    unittest.main()
