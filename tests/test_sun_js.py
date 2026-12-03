"""The sun lens (web/js/ext/sun/solar.js, clock.js): the sun's times against NOAA's calculator, Spain's clocks and
summer time, the imagined clocks of «¿Y si cambiamos la hora?», and the lens on Spain's hexes (web/js/geo.js gives
each hex's longitude and latitude). Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests import js_app

NODE = shutil.which("node")

PRELUDE = """
import { readFileSync } from 'node:fs';
const S = await import('./web/js/ext/sun/solar.js');
const C = await import('./web/js/ext/sun/clock.js');
const { clock } = await import('./web/js/format.js');
const { makeGrid } = await import('./web/js/hex.js');
const { mapProjection } = await import('./web/js/geo.js');
const out = (x) => console.log(JSON.stringify(x));
const day = (s) => S.parseDay(s);
const spain = () => {
  const w = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
  const grid = makeGrid(w.grid), proj = mapProjection(w.country.projection);
  const points = [];
  for (let i = 0; i < grid.size; i++) {
    if (w.owner[i] < 0) continue;
    const [lon, lat] = proj.inverse(grid.cx(i), grid.cy(i));
    points.push({ cell: i, lon, lat });
  }
  const near = (lat, lon) => points.reduce((a, p) => (Math.hypot(p.lat - lat, (p.lon - lon) * Math.cos(lat * Math.PI / 180))
    < Math.hypot(a.lat - lat, (a.lon - lon) * Math.cos(lat * Math.PI / 180)) ? p : a));
  return { w, grid, points, near, place: (cell) => w.counties[w.county[cell]].name };
};
"""

# Sunrise, solar noon and sunset (local clock) from NOAA's own calculator code (https://gml.noaa.gov/grad/solcalc/,
# its main.js: calcSunriseSet and calcSolNoon, shown to the minute with its timeString), run for these places with
# the official offset of each day: CET/CEST in Madrid, A Coruña and Maó, WET/WEST in Las Palmas.
PLACES = {"Madrid": (40.4168, -3.7038), "A Coruña": (43.3623, -8.4115), "Maó": (39.8885, 4.2658), "Las Palmas": (28.1235, -15.4363)}
NOAA = {
    ("Madrid", "2026-03-20"): ("07:18", "13:22", "19:27"),
    ("Madrid", "2026-06-21"): ("06:45", "14:17", "21:49"),
    ("Madrid", "2026-09-23"): ("08:03", "14:07", "20:11"),
    ("Madrid", "2026-12-21"): ("08:34", "13:13", "17:51"),
    ("A Coruña", "2026-03-20"): ("07:37", "13:41", "19:46"),
    ("A Coruña", "2026-06-21"): ("06:53", "14:35", "22:18"),
    ("A Coruña", "2026-09-23"): ("08:22", "14:26", "20:29"),
    ("A Coruña", "2026-12-21"): ("09:03", "13:31", "18:01"),
    ("Maó", "2026-03-20"): ("06:47", "12:51", "18:55"),
    ("Maó", "2026-06-21"): ("06:15", "13:45", "21:15"),
    ("Maó", "2026-09-23"): ("07:31", "13:36", "19:39"),
    ("Maó", "2026-12-21"): ("08:01", "12:41", "17:21"),
    ("Las Palmas", "2026-03-20"): ("07:06", "13:09", "19:13"),
    ("Las Palmas", "2026-06-21"): ("07:06", "14:03", "21:01"),
    ("Las Palmas", "2026-09-23"): ("07:51", "13:54", "19:57"),
    ("Las Palmas", "2026-12-21"): ("07:49", "13:00", "18:11"),
}
TOLERANCE = 1  # minute: NOAA's own claim for its equations, which the lens description repeats


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


@unittest.skipUnless(NODE, "node is not installed")
class NoaaTest(unittest.TestCase):
    def test_times_match_noaas_calculator(self):
        cases = [[name, date, *PLACES[name]] for name, date in NOAA]
        got = run(f"""
            out({json.dumps(cases)}.map(([name, date, lat, lon]) => {{
              const s = S.sunDay(day(date), lat, lon);
              return [clock(s.sunrise), clock(s.noon), clock(s.sunset), s.abbr];
            }}));
        """)
        for (name, date, _, _), (rise, noon, sset, abbr) in zip(cases, got):
            with self.subTest(place=name, date=date):
                for mine, ref in zip((rise, noon, sset), NOAA[name, date]):
                    self.assertLessEqual(abs(minutes(mine) - minutes(ref)), TOLERANCE, (mine, ref))
                summer = date[5:7] in ("06", "09")
                self.assertEqual(abbr, ("WEST" if summer else "WET") if name == "Las Palmas" else ("CEST" if summer else "CET"))

    def test_day_length_is_the_sunset_minus_the_sunrise_shown(self):
        got = run("const s = S.sunDay(day('2026-06-21'), 40.4168, -3.7038); out([s.day, s.sunset - s.sunrise, s.exact.day]);")
        self.assertEqual(got[0], got[1])
        self.assertAlmostEqual(got[0], got[2], delta=1)


@unittest.skipUnless(NODE, "node is not installed")
class ClockTest(unittest.TestCase):
    def test_summer_time_follows_the_eu_rule(self):
        # 2026: from Sunday 29 March to Sunday 25 October; 2027: 28 March to 31 October.
        got = run("out(['2026-03-28', '2026-03-29', '2026-10-24', '2026-10-25', '2027-03-27', '2027-03-28', '2027-10-30', "
                  "'2027-10-31', '2026-01-15', '2026-07-15'].map((d) => S.summerTime(day(d))));")
        self.assertEqual(got, [False, True, True, False, False, True, True, False, False, True])

    def test_zones_of_spain(self):
        got = run("""
            out([[-3.70, '2026-01-15'], [4.27, '2026-07-15'], [-5.32, '2026-07-15'], [-2.94, '2026-01-15'],
                 [-15.44, '2026-01-15'], [-17.92, '2026-07-15']].map(([lon, d]) => S.clockOf(S.zoneOf(lon), day(d))));
        """)
        # Madrid, Maó, Ceuta, Melilla: Central European Time; Las Palmas, El Hierro: Western European Time.
        self.assertEqual(got, [{"offset": 1, "abbr": "CET"}, {"offset": 2, "abbr": "CEST"}, {"offset": 2, "abbr": "CEST"},
                               {"offset": 1, "abbr": "CET"}, {"offset": 0, "abbr": "WET"}, {"offset": 1, "abbr": "WEST"}])

    def test_days_from_the_url_and_the_clock_format(self):
        got = run("""
            out([['2026-06-21', '2024-02-29', '2026-02-29', '2026-13-01', '2026-6-21', 'hoy', '', null, '1900-01-01',
                  '1995-10-15', '1996-01-01', '2099-12-31', '2100-01-01']
                   .map((v) => S.parseDay(v) && S.isoDay(S.parseDay(v))),
                 [0, 59.5, 1321, 1439.6, -1].map(clock)]);
        """)
        self.assertEqual(got, [["2026-06-21", "2024-02-29", None, None, None, None, None, None, None,
                                None, "1996-01-01", "2099-12-31", None],
                               ["00:00", "01:00", "22:01", "00:00", "23:59"]])

    def test_the_clock_holds_from_1996(self):
        # Summer time ended on the last Sunday of September until 1995; from 1996 on the last Sunday of October
        # (27 October 1996), so 26 October 1996 is still summer time and 1995 is refused.
        got = run("out([S.FIRST_YEAR, S.parseDay('1995-10-15'), S.clockOf('CE', day('1996-10-26')).abbr, "
                  "S.clockOf('CE', day('1996-10-27')).abbr, S.clockOf('WE', day('1996-10-26')).abbr]);")
        self.assertEqual(got, [1996, None, "CEST", "CET", "WEST"])

    def test_today_is_spains_date_whatever_the_browsers_zone(self):
        # 23:30 UTC on 27 November is already the 28th in Madrid; 22:59 UTC on 30 June is 00:59 on 1 July (CEST).
        got = run("out(['2026-11-27T23:30:00Z', '2026-11-27T22:59:00Z', '2026-06-30T22:59:00Z', '2026-12-31T23:00:00Z']"
                  ".map((x) => S.isoDay(S.spainToday(new Date(x)))));")
        self.assertEqual(got, ["2026-11-28", "2026-11-27", "2026-07-01", "2027-01-01"])

    def test_modes_from_the_url(self):
        got = run("out([...Object.values(S.MODE_SLUG), 'sunset', 'toString', '', null].map(S.parseMode));")
        self.assertEqual(got, ["sunset", "sunrise", "day", "noon", None, None, None, None])


@unittest.skipUnless(NODE, "node is not installed")
class SpainLensTest(unittest.TestCase):
    def test_the_hex_of_each_place_gives_its_noaa_time(self):
        # A hex is about 10 km across: its centre is at most a few km from the place, well under a minute of sun.
        cases = [[name, date, *PLACES[name]] for name, date in NOAA if date == "2026-06-21" or date == "2026-12-21"]
        got = run(f"""
            const {{ points, near, place }} = spain();
            out({json.dumps(cases)}.map(([name, date, lat, lon]) => {{
              const p = near(lat, lon);
              const layer = S.sunLayer(points, 1 + points.at(-1).cell, day(date), 'sunset');
              return [place(p.cell), clock(layer.values[p.cell]), layer.days[p.cell].abbr];
            }}));
        """)
        for (name, date, _, _), (where, sset, abbr) in zip(cases, got):
            with self.subTest(place=name, date=date):
                self.assertLessEqual(abs(minutes(sset) - minutes(NOAA[name, date][2])), TOLERANCE, (where, sset))
                self.assertEqual(abbr[0], "W" if name == "Las Palmas" else "C")

    def test_spread_runs_from_the_far_west_to_the_far_east(self):
        got = run("""
            const { points, place } = spain();
            const n = 1 + points.at(-1).cell;
            const res = {};
            for (const [d, mode] of [['2026-06-21', 'sunset'], ['2026-06-21', 'noon'], ['2026-12-21', 'sunrise'], ['2026-06-21', 'day']]) {
              const l = S.sunLayer(points, n, day(d), mode);
              const lonOf = (c) => points.find((p) => p.cell === c).lon;
              res[`${d} ${mode}`] = { high: place(l.high.cell), low: place(l.low.cell), diff: l.high.value - l.low.value,
                highLon: lonOf(l.high.cell), lowLon: lonOf(l.low.cell),
                painted: l.values.filter((v) => v != null).length, land: points.length };
            }
            out(res);
        """)
        # Solar noon: one clock from the Costa da Morte (Muxía, beside Fisterra) to Maó, 13.5° of longitude apart.
        noon = got["2026-06-21 noon"]
        self.assertEqual((noon["high"], noon["low"], noon["diff"]), ("Muxía", "Maó", 54))
        # The latest sunset of the summer solstice is on the Galician coast; the earliest in the Canaries, whose clock
        # is an hour behind (Fuerteventura and Lanzarote, the easternmost islands).
        june = got["2026-06-21 sunset"]
        self.assertLess(june["highLon"], -9)
        self.assertTrue(-14.6 < june["lowLon"] < -13, june)
        self.assertTrue(75 <= june["diff"] <= 95, june)
        self.assertEqual(june["painted"], june["land"])
        # In December the latest sunrise is in the far west too; the longest summer day in the far north.
        self.assertLess(got["2026-12-21 sunrise"]["highLon"], -9)
        self.assertGreater(got["2026-06-21 day"]["diff"], 60)

    def test_extremes_by_zone(self):
        # 21 December: the earliest sunset is on the Costa Brava (CET) and the latest in El Hierro (WET); on Central
        # European Time alone the latest is in the south-west, an hour less of spread than with the Canaries' clock.
        got = run("""
            const { points, place } = spain();
            const l = S.sunLayer(points, 1 + points.at(-1).cell, day('2026-12-21'), 'sunset');
            const f = (x) => [place(x.cell), x.abbr, x.value];
            out({ low: f(l.low), high: f(l.high), ceLow: f(l.zones.CE.low), ceHigh: f(l.zones.CE.high), weLow: f(l.zones.WE.low) });
        """)
        self.assertEqual(got["low"][:2], ["El Port de la Selva", "CET"])
        self.assertEqual(got["high"][:2], ["El Pinar de El Hierro", "WET"])
        self.assertEqual(got["ceLow"], got["low"])
        self.assertEqual(got["ceHigh"][1], "CET")
        self.assertLess(got["ceHigh"][2], got["high"][2])
        self.assertEqual(got["weLow"][1], "WET")


# The year's latest sunset (latestSunset, 2026) on the official clock does not fall on the solstice: 27 June in the
# peninsula and the Balearics, 1 July in El Hierro. NOAA's calculator (https://gml.noaa.gov/grad/solcalc/) gives
# Madrid's sunset on 21 June as 21:49 (NOAA above) and timeanddate.com's table for Madrid, June 2026 (read 2-12-2026),
# 21:49 on 27 June, its latest.
LATEST = {
    "Fisterra": ((42.9076, -9.2635), "22:19", ("22:20", "2026-06-27", "CEST")),
    "Maó": ((39.8885, 4.2658), "21:15", ("21:16", "2026-06-27", "CEST")),
    "El Hierro, Orchilla": ((27.71, -18.147), "21:11", ("21:12", "2026-07-01", "WEST")),
    "Madrid": ((40.4168, -3.7038), "21:49", ("21:49", "2026-06-27", "CEST")),
}
# The end of civil twilight (the sun's centre 6° below the horizon, USNO's definition): 22:21 in Madrid on 21 June 2026
# (timeanddate.com's table for Madrid, June 2026, read 2-12-2026) and 18:36 in Las Palmas de Gran Canaria on 21
# December 2026 (https://www.timeanddate.com/sun/spain/las-palmas?month=12&year=2026, read 2-12-2026).
MADRID_DUSK = "22:21"
LAS_PALMAS_DUSK = "18:36"


@unittest.skipUnless(NODE, "node is not installed")
class DinnerTest(unittest.TestCase):
    """«Cenar con luz», the quick pick of «Sol y reloj»: the sunset on 21 June, with Fisterra against Maó in the note."""

    def test_the_years_latest_sunset(self):
        cases = [[name, *ll] for name, (ll, *_rest) in LATEST.items()]
        got = run(f"""
            out({json.dumps(cases)}.map(([name, lat, lon]) => {{
              const e = S.latestSunset(2026, lat, lon), s = S.sunDay(day('2026-06-21'), lat, lon);
              return [clock(s.sunset), [clock(e.minutes), S.isoDay(e.day), e.abbr]];
            }}));
        """)
        for (name, *_), (sset, latest) in zip(cases, got):
            with self.subTest(place=name):
                _, june, want = LATEST[name]
                self.assertEqual(sset, june)
                self.assertEqual(tuple(latest), want)

    def test_civil_dusk(self):
        got = run("out([clock(S.duskOf(day('2026-06-21'), 40.4168, -3.7038)), clock(S.duskOf(day('2026-12-21'), 28.1235, -15.4363)),"
                  " S.duskOf(day('2026-06-21'), 40.4168, -3.7038) - S.sunDay(day('2026-06-21'), 40.4168, -3.7038).sunset]);")
        self.assertLessEqual(abs(minutes(got[0]) - minutes(MADRID_DUSK)), TOLERANCE, got)
        self.assertLessEqual(abs(minutes(got[1]) - minutes(LAS_PALMAS_DUSK)), TOLERANCE, got)
        self.assertTrue(25 <= got[2] <= 40, got)  # civil twilight lasts about half an hour in Spain

    def lens(self, link, picks=(), lang="es"):
        """«Sol y reloj» installed by ext/sun on Spain's data (js_app's stand-in app), opened by `link`, then each quick
        pick of `picks` clicked in turn: after each, the day, the mode, the note and the link written."""
        script = js_app.app_script("sun", []) + f"""
            setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{"es-ES" if lang == "es" else "en-IE"}', data: [], sunset: true }} }}, null);
            const {{ makeGrid }} = await import('./web/js/hex.js');
            app.w = {{ grid: makeGrid(world.grid), raw: {{ owner: world.owner, states: world.states, counties: world.counties, county: world.county }} }};
            app.data.lenses = {{ lenses }};
            document.body = node();
            await go({json.dumps(link)});
            const lens = app.state.lens;
            const seen = () => ({{ id: lens?.id ?? null, hash: location.hash, note: lens?.note ?? null }});
            const res = [seen()];
            for (const k of {json.dumps(list(picks))}) {{
              dock.querySelector('.chips').onclick({{ target: {{ closest: (s) => (s === '[data-pick]' ? {{ dataset: {{ pick: k }} }} : null) }} }});
              await settle();
              res.push(seen());
            }}
            out({{ res, lenses: [...lensById.keys()].filter((id) => /cenar|dinner/.test(id)) }});
        """
        return js_app.run(script)

    def test_the_quick_pick_shows_fisterra_against_mao(self):
        got = self.lens("#lens=atardecer&dia=2026-12-21&sol=salida", ["dinner", "june"])
        opened, dinner, june = got["res"]
        self.assertEqual(got["lenses"], [])  # no lens of its own
        self.assertNotIn("Cenar con luz", opened["note"])
        # The pick goes to the sunset on 21 June of the chosen day's year, and the link says so.
        self.assertIn("dia=2026-06-21", dinner["hash"])
        self.assertIn("sol=puesta", dinner["hash"])
        self.assertTrue(dinner["note"].startswith("Puesta de sol, 21 de junio de 2026."), dinner["note"])
        # The spread already gives the sunsets (Muxía, beside Fisterra, and Maó); the pick adds how long the light lasts.
        self.assertIn("Con la hora de Europa central: Muxía (22:20 CEST) y Maó (21:15 CEST)", dinner["note"])
        self.assertRegex(dinner["note"], r"Cenar con luz: en Fisterra hay luz hasta las 22:5\d CEST y en Maó \(Menorca\) hasta "
                                         r"las 21:4\d, 1 h \d min antes \(fin del crepúsculo civil, .*\)\. La puesta más tardía "
                                         r"del año llega después del 21 de junio: 22:20 el 27 de junio en Fisterra y 21:16 el 27 de "
                                         r"junio en Maó\.")
        self.assertTrue(dinner["note"].endswith("«Irradiación solar»."), dinner["note"])  # «Sol y reloj»'s own note last
        # «21 de junio» keeps the mode, so it is the same state and the same note.
        self.assertEqual(june["note"], dinner["note"])

    def test_a_link_to_that_state_shows_it(self):
        got = self.lens("#lens=atardecer&dia=2026-06-21&sol=puesta")["res"][0]
        self.assertIn("Cenar con luz: en Fisterra", got["note"])
        got = self.lens("#lens=atardecer&dia=2026-06-21&sol=salida")["res"][0]
        self.assertNotIn("Cenar con luz", got["note"])

    def test_the_quick_pick_in_english(self):
        got = self.lens("#lens=atardecer&dia=2027-03-01&sol=mediodia", ["dinner"], lang="en")["res"][1]
        self.assertIn("dia=2027-06-21", got["hash"])
        self.assertRegex(got["note"], r"Dinner by daylight: in Fisterra there is light until 22:5\d CEST and in Maó \(Menorca\) "
                                      r"until 21:4\d, 1 h \d min earlier \(end of civil twilight, .*\)\. The year's latest "
                                      r"sunset comes after 21 June: 22:2\d on \d+ June in Fisterra and 21:1\d on \d+ June in Maó\.")


# Hours added to UTC by each clock (DECISIONS E409), in the peninsula (CE) and the Canaries (WE), in winter and in
# summer: (CE winter, CE summer, WE winter, WE summer).
OFFSETS = {"": (1, 2, 0, 1), "londres": (0, 1, 0, 1), "verano": (2, 2, 1, 1), "invierno": (1, 1, 0, 0),
           "londres-verano": (1, 1, 1, 1), "londres-invierno": (0, 0, 0, 0)}


@unittest.skipUnless(NODE, "node is not installed")
class ClockPolicyTest(unittest.TestCase):
    """The six clocks of «¿Y si cambiamos la hora?» (clock.js) on solar.js clockOf."""

    def test_offsets_and_names_of_the_six_clocks(self):
        got = run("""
            out(Object.entries(C.CLOCKS).map(([slug, c]) => [slug, ['CE', 'WE'].flatMap((z) =>
              ['2027-01-15', '2027-07-15'].map((d) => S.clockOf(z, day(d), c)))]));
        """)
        self.assertEqual([slug for slug, _ in got], list(OFFSETS))
        for slug, clocks in got:
            with self.subTest(clock=slug):
                self.assertEqual(tuple(c["offset"] for c in clocks), OFFSETS[slug])
                abbrs = [c["abbr"] for c in clocks]
                if slug:  # an imagined clock has no legal name
                    self.assertEqual(abbrs, [f"UTC+{c['offset']}" for c in clocks])
                else:
                    self.assertEqual(abbrs, ["CET", "CEST", "WET", "WEST"])

    def test_the_official_clock_is_the_default(self):
        got = run("""
            const a = S.sunDay(day('2026-06-21'), 42.9, -9.26), b = S.sunDay(day('2026-06-21'), 42.9, -9.26, S.OFFICIAL);
            out([a, b, S.clockOf('CE', day('2026-07-01')), S.clockOf('CE', day('2026-07-01'), C.CLOCKS['']),
                 S.duskOf(day('2026-06-21'), 42.9, -9.26) === S.duskOf(day('2026-06-21'), 42.9, -9.26, S.OFFICIAL),
                 S.isOfficial(S.OFFICIAL), S.isOfficial(C.CLOCKS.londres)]);
        """)
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[2], got[3])
        self.assertEqual(got[4:], [True, True, False])

    def test_clocks_from_the_url(self):
        got = run("""
            out([[...Object.keys(C.CLOCKS), 'xyz', 'toString', null, 'LONDRES'].map((v) => C.parseClock(v) && C.clockSlug(C.parseClock(v))),
                 C.clockAt(true, 'summer') === C.CLOCKS['londres-verano'], C.clockAt(false, 'change') === S.OFFICIAL,
                 Object.values(C.CLOCKS).map(C.clockKey)]);
        """)
        self.assertEqual(got[0], [None, "londres", "verano", "invierno", "londres-verano", "londres-invierno",
                                  None, None, None, None])
        self.assertEqual(got[1:3], [True, True])
        self.assertEqual(got[3], ["sun.clock.name.oficial", "sun.clock.name.londres", "sun.clock.name.verano",
                                  "sun.clock.name.invierno", "sun.clock.name.londres-verano",
                                  "sun.clock.name.londres-invierno"])


# P. Planesas, «La hora oficial en España y sus cambios», Anuario del Observatorio Astronómico de Madrid 2013 (IGN),
# table «Hora oficial media hipotética de ortos y ocasos del Sol» (p. 399): the year's mean sunrise and sunset with no
# summer time, Madrid on zone 0 (London time all year) and zone 1 (winter time all year), Las Palmas de Gran Canaria on
# zone 0. Source hora_oficial (DECISIONS E411).
PLANESAS = {
    ("Madrid", "londres-invierno"): ("06:09", "18:21"),
    ("Madrid", "invierno"): ("07:09", "19:21"),
    ("Las Palmas", "invierno"): ("06:57", "19:06"),
}


@unittest.skipUnless(NODE, "node is not installed")
class PlanesasTest(unittest.TestCase):
    def test_yearly_means_match_the_ign_table(self):
        cases = [[name, slug, *PLACES[name]] for name, slug in PLANESAS]
        got = run(f"""
            out({json.dumps(cases)}.map(([name, slug, lat, lon]) => {{
              let rise = 0, set = 0, n = 0;
              for (let t = Date.UTC(2013, 0, 1); t < Date.UTC(2014, 0, 1); t += 864e5) {{
                const d = new Date(t), s = S.sunDay({{ y: 2013, m: d.getUTCMonth() + 1, d: d.getUTCDate() }}, lat, lon, C.CLOCKS[slug]);
                rise += s.exact.sunrise; set += s.exact.sunset; n++;
              }}
              return [clock(rise / n), clock(set / n)];
            }}));
        """)
        for (name, slug, _, _), mine in zip(cases, got):
            with self.subTest(place=name, clock=slug):
                for m, ref in zip(mine, PLANESAS[name, slug]):
                    self.assertLessEqual(abs(minutes(m) - minutes(ref)), TOLERANCE, (mine, PLANESAS[name, slug]))


@unittest.skipUnless(NODE, "node is not installed")
class MorningCountTest(unittest.TestCase):
    """The tile «Amanece después de las 9 algún día de enero» and the fold «Los seis relojes» (clock.js), January 2027."""

    @classmethod
    def setUpClass(cls):
        cls.got = run("""
            const { w, points } = spain();
            const cache = C.clockCache(points, 2027);
            const prov = (cell) => w.states[w.owner[cell]].name;
            const counted = {};
            const off = S.clockOf('CE', day('2027-01-15')).offset * 60, offWE = S.clockOf('WE', day('2027-01-15')).offset * 60;
            cache.points.forEach((p, i) => {
              if (Math.round(cache.rise[i].minutes + (cache.zones[i] === 'WE' ? offWE : off)) > C.NINE) {
                counted[prov(p.cell)] = (counted[prov(p.cell)] || 0) + 1;
              }
            });
            const canary = new Set(cache.points.filter((_p, i) => cache.zones[i] === 'WE').map((p) => p.cell));
            out({ land: points.length, counted,
                  table: C.clockTable(cache).map((r) => ({ ...r, cells: undefined, canary: r.cells.filter((c) => canary.has(c)).length,
                    latest: { ...r.latest, place: w.counties[w.county[r.latest.cell]].name, time: clock(r.latest.minutes) },
                    sunset: clock(r.sunset.minutes) })) });
        """)
        cls.rows = {r["slug"]: r for r in cls.got["table"]}

    def test_counts_on_each_clock(self):
        # The figures DECISIONS E411, docs/SPAIN.md and CHANGELOG.md quote, on the 5,843 land hexes of world.json.
        rows = self.rows
        self.assertEqual(list(rows), list(OFFSETS))
        self.assertEqual(self.got["land"], 5843)
        self.assertEqual({slug: r["count"] for slug, r in rows.items()},
                         {"": 249, "londres": 0, "verano": 5777, "invierno": 249, "londres-verano": 266, "londres-invierno": 0})
        # The Canaries an hour later on both summer-all-year clocks: 17 of their hexes pass 9:00.
        self.assertEqual({slug: r["canary"] for slug, r in rows.items()},
                         {"": 0, "londres": 0, "verano": 17, "invierno": 0, "londres-verano": 17, "londres-invierno": 0})

    def test_today_the_late_mornings_are_in_the_north_west(self):
        self.assertEqual(self.got["counted"], {"A Coruña": 93, "Lugo": 74, "Pontevedra": 53, "Ourense": 22, "Asturias": 7})
        latest = self.rows[""]["latest"]
        self.assertEqual((latest["place"], latest["time"], latest["day"]), ("Muxía", "09:09", 3))
        self.assertEqual(self.rows["londres"]["latest"]["time"], "08:09")
        self.assertEqual(self.rows["verano"]["latest"]["time"], "10:09")

    def test_the_latest_sunset_of_june_moves_with_the_summer_offset(self):
        sunsets = {slug: r["sunset"] for slug, r in self.rows.items()}
        self.assertEqual(sunsets, {"": "22:20", "londres": "21:20", "verano": "22:20", "invierno": "21:20",
                                   "londres-verano": "21:20", "londres-invierno": "20:20"})

    def test_the_first_fifteen_days_hold_the_latest_sunrise(self):
        # Every land hex in three years, and the map's extreme hexes (west and south, in the Canaries; east; north;
        # the mainland's west and south) in every year of the clock rule.
        got = run("""
            const { points } = spain();
            const misses = (y, ps) => ps.filter((p) => {
              const a = S.latestJanuarySunriseUTC(y, p.lat, p.lon), b = S.latestJanuarySunriseUTC(y, p.lat, p.lon, 31);
              return a.minutes !== b.minutes || a.day !== b.day;
            }).length;
            const most = (ps, f) => ps.reduce((a, b) => (f(b) > f(a) ? b : a));
            const mainland = points.filter((p) => S.zoneOf(p.lon) === 'CE');
            const ends = [most(points, (p) => -p.lon), most(points, (p) => -p.lat), most(points, (p) => p.lon),
                          most(points, (p) => p.lat), most(mainland, (p) => -p.lon), most(mainland, (p) => -p.lat)];
            const years = Array.from({ length: S.LAST_YEAR - S.FIRST_YEAR + 1 }, (_, k) => S.FIRST_YEAR + k);
            out({ all: [1996, 2026, 2099].map((y) => misses(y, points)), ends: years.reduce((n, y) => n + misses(y, ends), 0),
                  years: years.length, days: years.flatMap((y) => ends.map((p) => S.latestJanuarySunriseUTC(y, p.lat, p.lon).day)) });
        """)
        self.assertEqual(got["all"], [0, 0, 0])
        self.assertEqual((got["ends"], got["years"]), (0, 104))
        self.assertLessEqual(max(got["days"]), 12)

    def test_dinner_moves_by_the_hour(self):
        got = run("""
            out([[42.9076, -9.2635], [39.8885, 4.2658]].map(([lat, lon]) =>
              S.duskOf(day('2026-06-21'), lat, lon, C.CLOCKS.londres) - S.duskOf(day('2026-06-21'), lat, lon)));
        """)
        self.assertEqual(got, [-60, -60])


@unittest.skipUnless(NODE, "node is not installed")
class ClockLensTest(unittest.TestCase):
    """«¿Y si cambiamos la hora?» in the dock of «Sol y reloj» (index.js on js_app's stand-in app)."""

    def lens(self, link, steps=(), lang="es"):
        """The lens opened by `link`, then each step ("london", "season:summer", "january", "back", "date:2026-03-10",
        "paste:#…") in turn: after each, the link, the legend's heading, the note, the switches, the tile, the fold, a
        hex's tooltip, the ramp's domain, the share image's note and the hatching. A date step also records the dock
        before the year is worked out ("now")."""
        script = js_app.app_script("sun", []) + f"""
            setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{"es-ES" if lang == "es" else "en-IE"}', data: [], sunset: true }} }}, null);
            const {{ makeGrid }} = await import('./web/js/hex.js');
            app.w = {{ grid: makeGrid(world.grid), raw: {{ owner: world.owner, states: world.states, counties: world.counties, county: world.county }} }};
            app.data.lenses = {{ lenses }};
            document.body = node();
            await go({json.dumps(link)});
            const lens = app.state.lens, q = (s) => dock.querySelector(s), hatch = app.layers.get('sun-late-mornings');
            // The hexes the hatch layer draws: two strokes each, over the whole map.
            const strokes = () => {{
              let k = 0;
              hatch.draw({{ beginPath() {{}}, moveTo() {{ k++; }}, lineTo() {{}}, stroke() {{}} }},
                         {{ x0: -Infinity, y0: -Infinity, x1: Infinity, y1: Infinity }}, null, {{ Rpx: 1 }});
              return k;
            }};
            const click = (sel, attr, value) => q(sel).onclick({{ target: {{ closest: (s) => (s === `[data-${{attr}}]` ? {{ dataset: {{ [attr]: value }} }} : null) }} }});
            const seen = () => ({{ hash: location.hash, heading: lens.heading, note: lens.note,
              london: q('.sn-switch').attrs['aria-checked'], count: q('.sn-count-n').textContent, vs: q('.sn-count-vs').textContent,
              rows: (q('.sn-table tbody').innerHTML.match(/<tr/g) || []).length, tbody: q('.sn-table tbody').innerHTML,
              current: (/<tr class="on" aria-current="true">\\s*<th scope="row">([^<]*)/.exec(q('.sn-table tbody').innerHTML) || [])[1] ?? null,
              tip: lens.tip(lens.values.findIndex((v) => v != null)), domain: lens.domain, share: lens.shareNote(),
              hatch: hatch.visible() ? hatch.sig() : null, hatched: hatch.visible() ? strokes() / 2 : 0,
              january: {{ on: q('.sn-january').classList.contains('on'), pressed: q('.sn-january').attrs['aria-pressed'] ?? null }} }});
            await settle();
            const res = [seen()];
            for (const step of {json.dumps(list(steps))}) {{
              const [k, v] = step.split(':');
              if (k === 'london') q('.sn-switch').onclick();
              else if (k === 'season') click('.sn-seasons', 'season', v);
              else if (k === 'january') q('.sn-january').onclick();
              else if (k === 'back') await back();
              else if (k === 'paste') await paste(step.slice(6));
              else if (k === 'date') {{
                q('.sn-day input').onchange({{ target: {{ value: v }} }});
                res.push({{ now: seen() }});
              }}
              await settle();
              res.push(seen());
            }}
            out(res);
        """
        return js_app.run(script)

    def test_a_link_with_an_imagined_clock(self):
        got, = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida&reloj=londres")
        self.assertIn("reloj=londres", got["hash"])
        self.assertEqual(got["london"], "true")
        self.assertEqual(got["heading"], "Salida del sol · hora de Londres")
        self.assertTrue(got["note"].startswith("Reloj imaginado: hora de Londres. No es la hora oficial. Salida del sol, "
                                               "3 de enero de 2027."), got["note"])
        self.assertTrue(got["tip"].endswith(" · UTC+0"), got["tip"])
        self.assertEqual((got["count"], got["vs"]), ("0", "Con el reloj oficial, unos 250."))
        self.assertEqual((got["rows"], got["current"]), (6, "Londres"))
        # The fold's exact figures: the official clock's count and its latest January sunrise, with place and day.
        self.assertRegex(got["tbody"], r'<th scope="row">Oficial</th><td>249</td>\s*<td>09:09<span class="sn-place">Muxía, 3 ene</span></td>'
                                       r'<td>22:20<span class="sn-place">Muxía</span></td>')
        # Under London time the peninsula and the Canaries share a clock: no second spread without the Canaries.
        self.assertNotIn("Sin Canarias", got["note"])

    def test_the_switches_write_the_link_and_back_undoes_them(self):
        opened, london, summer, back = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida", ["london", "season:summer", "back"])
        self.assertNotIn("reloj", opened["hash"])  # the official clock writes no key
        self.assertEqual((opened["heading"], opened["london"], opened["vs"], opened["current"]),
                         ("Salida del sol", "false", "", "Oficial"))
        self.assertRegex(opened["count"], r"^\d+$")
        self.assertTrue(opened["tip"].endswith(" · CET"), opened["tip"])
        self.assertIn("reloj=londres", london["hash"])
        self.assertIn("reloj=londres-verano", summer["hash"])
        self.assertEqual(summer["heading"], "Salida del sol · hora de Londres con horario de verano todo el año")
        self.assertEqual(back["hash"], london["hash"])
        self.assertEqual(back["heading"], london["heading"])

    def test_back_to_a_link_without_a_clock_is_the_official_clock(self):
        opened, london, back = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida", ["london", "back"])
        self.assertEqual(london["london"], "true")
        self.assertNotIn("reloj", back["hash"])
        self.assertEqual(back["hash"], opened["hash"])
        self.assertEqual((back["heading"], back["london"]), ("Salida del sol", "false"))
        self.assertFalse(back["note"].startswith("Reloj imaginado"), back["note"])

    def test_the_same_hexes_as_the_official_clock(self):
        # January is winter time: winter all year counts the very hexes of the official clock.
        got, = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida&reloj=invierno")
        self.assertEqual((got["count"], got["vs"]), ("249", "Los mismos hexágonos que con el reloj oficial."))

    def test_an_unknown_clock_is_the_official_one(self):
        got, = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida&reloj=xyz")
        self.assertNotIn("reloj", got["hash"])
        self.assertEqual((got["heading"], got["london"]), ("Salida del sol", "false"))
        # In the same tab after London was chosen, too: the link does not keep the imagined clock.
        _, london, pasted = self.lens("#lens=atardecer&dia=2027-01-03&sol=salida",
                                      ["london", "paste:#lens=atardecer&dia=2027-01-03&sol=salida&reloj=xyz"])
        self.assertEqual(london["london"], "true")
        self.assertNotIn("reloj", pasted["hash"])
        self.assertEqual((pasted["heading"], pasted["london"]), ("Salida del sol", "false"))
        self.assertFalse(pasted["note"].startswith("Reloj imaginado"), pasted["note"])

    def test_a_new_year_never_shows_the_old_years_rows(self):
        _, now, later = self.lens("#lens=atardecer&dia=2026-03-10&sol=salida", ["date:1996-03-10"])
        now = now["now"]
        self.assertEqual((now["count"], now["vs"], now["rows"]), ("…", "", 1))
        self.assertIn("…", now["tbody"])
        self.assertNotIn("Muxía", now["tbody"])
        self.assertEqual((later["count"], later["rows"]), ("252", 6))  # 1996's own figure
        self.assertRegex(later["tbody"], r"Muxía, 4 ene")

    def test_the_colours_move_with_the_clock(self):
        # The ramp spans the official times as well, so the same hex takes another colour on another clock.
        # 21 December: London moves the peninsula an hour earlier; London with summer time all year keeps the
        # peninsula on UTC+1 and moves the Canaries an hour later.
        official, london, summer = self.lens("#lens=atardecer&dia=2026-12-21&sol=puesta", ["london", "season:summer"])
        self.assertEqual(official["domain"][0] - 60, london["domain"][0])
        self.assertEqual(official["domain"][1], london["domain"][1])
        self.assertEqual(summer["domain"][0], official["domain"][0])
        self.assertGreater(summer["domain"][1], official["domain"][1])

    def test_the_share_image_names_an_imagined_clock(self):
        official, london = self.lens("#lens=atardecer&dia=2026-06-21&sol=puesta", ["london"])
        self.assertIsNone(official["share"])
        self.assertEqual(london["share"], "Puesta de sol · hora de Londres: reloj imaginado, no es la hora oficial.")

    def test_show_january_hatches_the_hexes_it_counts(self):
        opened, jan, london = self.lens("#lens=atardecer&dia=2027-06-21&sol=puesta", ["january", "london"])
        self.assertIsNone(opened["hatch"])
        self.assertEqual((jan["hatch"], jan["hatched"]), ("2027|", 249))
        self.assertIn("Rayados: los hexágonos de la ficha", jan["note"])
        # The share image's corner has one line: a short sentence that still says what the hatching is.
        self.assertEqual(jan["share"], "Rayados: amanece después de las 9:00 algún día de enero.")
        # «Ver enero» is a plain button, not a toggle: shown as on, never announced as pressed.
        self.assertEqual((opened["january"], jan["january"]), ({"on": False, "pressed": None}, {"on": True, "pressed": None}))
        self.assertIsNone(london["hatch"])  # none on London time: nothing to hatch
        self.assertIsNotNone(london["share"])
        self.assertNotIn("Rayados", london["share"])

    def test_on_summer_time_all_year_the_others_are_hatched(self):
        # 5,777 of the 5,843 land hexes are counted: the 66 others are hatched, so the colours still show.
        _, jan = self.lens("#lens=atardecer&dia=2027-06-21&sol=puesta&reloj=verano", ["january"])
        self.assertEqual((jan["count"], jan["hatch"], jan["hatched"]), ("5777", "2027|verano", 5843 - 5777))
        self.assertIn("Rayados: los hexágonos donde ningún día de enero amanece después de las 9:00; los de la ficha van "
                      "sin rayar.", jan["note"])
        self.assertTrue(jan["share"].endswith(" Sin rayar: amanece después de las 9:00 algún día de enero."), jan["share"])
        _, jan = self.lens("#lens=atardecer&dia=2027-06-21&sol=puesta&reloj=verano", ["january"], lang="en")
        self.assertIn("Hatched: the hexes where the sun rises by 9:00 every day of January", jan["note"])
        self.assertTrue(jan["share"].endswith(" Not hatched: sunrise after 9:00 on some January day."), jan["share"])

    def test_show_january(self):
        _, jan = self.lens("#lens=atardecer&dia=2027-06-21&sol=puesta", ["january"])
        self.assertIn("dia=2027-01-03", jan["hash"])
        self.assertIn("sol=salida", jan["hash"])

    def test_dinner_on_an_imagined_clock(self):
        got, = self.lens("#lens=atardecer&dia=2026-06-21&sol=puesta&reloj=londres")
        self.assertRegex(got["note"], r"Cenar con luz: en Fisterra hay luz hasta las 21:5\d UTC\+1 ")
        # On «verano» the Canaries keep an hour less than the peninsula: the second spread leaves them out.
        got, = self.lens("#lens=atardecer&dia=2026-06-21&sol=puesta&reloj=verano")
        self.assertIn("Sin Canarias: Muxía (22:20 UTC+2) y Maó (21:15 UTC+2)", got["note"])

    def test_in_english(self):
        got, = self.lens("#lens=atardecer&dia=2027-06-21&sol=puesta&reloj=verano", lang="en")
        self.assertEqual(got["heading"], "Sunset · summer time all year")
        self.assertTrue(got["note"].startswith("Imagined clock: summer time all year. This is not the official time."), got["note"])
        self.assertEqual(got["vs"], "On the official clock, about 250.")
        self.assertEqual(got["current"], "Summer")


if __name__ == "__main__":
    unittest.main()
