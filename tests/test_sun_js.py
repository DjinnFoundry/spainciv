"""The sun lens (web/js/ext/sun/solar.js): the sun's times against NOAA's calculator, Spain's clocks and summer
time, and the lens on Spain's hexes (web/js/geo.js gives each hex's longitude and latitude). Run with node; skipped
without it."""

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


# The year's latest and earliest sunset (sunsetExtremes, 2026) on the official clock: neither falls on a solstice. The
# latest is on 27 June in the peninsula and the Balearics and on 1 July in El Hierro; the earliest between 1 and 9
# December. NOAA's calculator (https://gml.noaa.gov/grad/solcalc/) gives Madrid's sunset on 21 June as 21:49 (NOAA
# above) and timeanddate.com's table for Madrid, June 2026 (read 2-12-2026), 21:49 on 27 June, its latest.
EXTREMES = {
    "Fisterra": ((42.9076, -9.2635), "22:19", ("22:20", "2026-06-27", "CEST"), ("18:03", "2026-12-09", "CET")),
    "Maó": ((39.8885, 4.2658), "21:15", ("21:16", "2026-06-27", "CEST"), ("17:18", "2026-12-07", "CET")),
    "El Hierro, Orchilla": ((27.71, -18.147), "21:11", ("21:12", "2026-07-01", "WEST"), ("18:17", "2026-12-01", "WET")),
    "Madrid": ((40.4168, -3.7038), "21:49", ("21:49", "2026-06-27", "CEST"), ("17:48", "2026-12-08", "CET")),
}
# The end of civil twilight (the sun's centre 6° below the horizon, USNO's definition): 22:21 in Madrid on 21 June 2026
# (timeanddate.com's table for Madrid, June 2026, read 2-12-2026) and 18:36 in Las Palmas de Gran Canaria on 21
# December 2026 (https://www.timeanddate.com/sun/spain/las-palmas?month=12&year=2026, read 2-12-2026).
MADRID_DUSK = "22:21"
LAS_PALMAS_DUSK = "18:36"


@unittest.skipUnless(NODE, "node is not installed")
class DinnerTest(unittest.TestCase):
    def test_the_years_latest_and_earliest_sunsets(self):
        cases = [[name, *ll] for name, (ll, *_rest) in EXTREMES.items()]
        got = run(f"""
            out({json.dumps(cases)}.map(([name, lat, lon]) => {{
              const e = S.sunsetExtremes(2026, lat, lon), s = S.sunDay(day('2026-06-21'), lat, lon);
              const f = (x) => [clock(x.minutes), S.isoDay(x.day), x.abbr];
              return [clock(s.sunset), f(e.latest), f(e.earliest)];
            }}));
        """)
        for (name, *_), (sset, latest, earliest) in zip(cases, got):
            with self.subTest(place=name):
                _, june, want_latest, want_earliest = EXTREMES[name]
                self.assertEqual(sset, june)
                self.assertEqual(tuple(latest), want_latest)
                self.assertEqual(tuple(earliest), want_earliest)

    def test_civil_dusk(self):
        got = run("out([clock(S.duskOf(day('2026-06-21'), 40.4168, -3.7038)), clock(S.duskOf(day('2026-12-21'), 28.1235, -15.4363)),"
                  " S.duskOf(day('2026-06-21'), 40.4168, -3.7038) - S.sunDay(day('2026-06-21'), 40.4168, -3.7038).sunset]);")
        self.assertLessEqual(abs(minutes(got[0]) - minutes(MADRID_DUSK)), TOLERANCE, got)
        self.assertLessEqual(abs(minutes(got[1]) - minutes(LAS_PALMAS_DUSK)), TOLERANCE, got)
        self.assertTrue(25 <= got[2] <= 40, got)  # civil twilight lasts about half an hour in Spain

    def lens(self, lang="es"):
        """The dinner lens installed by ext/sun on Spain's data (js_app's stand-in app), opened by its link: its
        values, domain, note, and the tooltip of the hexes nearest Fisterra, Maó and El Hierro."""
        script = js_app.app_script("sun", []) + f"""
            setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{"es-ES" if lang == "es" else "en-IE"}', data: [], sunset: true }} }}, null);
            const {{ makeGrid }} = await import('./web/js/hex.js');
            const {{ mapProjection }} = await import('./web/js/geo.js');
            app.w = {{ grid: makeGrid(world.grid), raw: {{ owner: world.owner, states: world.states, counties: world.counties, county: world.county }} }};
            app.data.lenses = {{ lenses }};
            await go('#lens=cenar_con_luz');
            const lens = app.state.lens, proj = mapProjection(world.country.projection);
            const pts = [];
            for (let i = 0; i < app.w.grid.size; i++) if (world.owner[i] >= 0) {{
              const [lon, lat] = proj.inverse(app.w.grid.cx(i), app.w.grid.cy(i)); pts.push({{ i, lon, lat }});
            }}
            const near = (lat, lon) => pts.reduce((a, p) => (Math.hypot(p.lat - lat, p.lon - lon) < Math.hypot(a.lat - lat, a.lon - lon) ? p : a));
            const westGalicia = pts.filter((p) => p.lat > 41.8 && p.lon > -10).reduce((a, p) => (p.lon < a.lon ? p : a));
            const top = lens.values.reduce((a, v, i) => (v != null && v > lens.values[a] ? i : a), pts[0].i);
            const ce = pts.filter((p) => p.lon > -12).reduce((a, p) => (lens.values[p.i] > lens.values[a.i] ? p : a));
            const S = await import('./web/js/ext/sun/solar.js');
            const sunset = S.sunLayer(pts.map((p) => ({{ cell: p.i, lat: p.lat, lon: p.lon }})), app.w.grid.size,
                                      {{ y: S.spainToday().y, m: 6, d: 21 }}, 'sunset').values;
            const later = pts.filter((p) => lens.values[p.i] - sunset[p.i] >= 25 && lens.values[p.i] - sunset[p.i] <= 45).length;
            out({{ id: lens.id, ext: lens.emoji, later, land: pts.length, touch: lens.touch_details, onLand: lens.values.every((v, i) => (v == null) === (world.owner[i] < 0)),
                  domain: lens.domain, note: lens.note, westGalicia: [westGalicia.lon, lens.values[westGalicia.i]],
                  top: [pts.find((p) => p.i === top).lon, lens.values[top]], ceTop: ce.lon,
                  tips: [[42.9076, -9.2635], [39.8885, 4.2658], [27.71, -18.147]].map(([a, b]) => lens.tip(near(a, b).i)),
                  heading: lens.heading, sea: lens.tip(world.owner.indexOf(-1)) }});
        """
        return js_app.run(script)

    def test_the_lens_on_spains_hexes(self):
        got = self.lens()
        self.assertEqual(got["id"], "cenar_con_luz")
        self.assertTrue(got["onLand"])
        self.assertTrue(got["touch"])
        # Not «Sol y reloj» on 21 June: every hex is its civil dusk, 25 to 45 min after its sunset.
        self.assertEqual(got["later"], got["land"])
        self.assertEqual(got["sea"], "")
        # The latest dusk of 21 June is the west of Galicia (within a minute of the westernmost hex: further north the
        # twilight lasts longer, so a hex a little east can tie); the earliest the Canaries' east, an hour behind.
        self.assertLess(got["top"][0], -8.5)
        self.assertLessEqual(got["top"][1] - got["westGalicia"][1], 1)
        self.assertLess(got["ceTop"], -8.5)
        self.assertTrue(75 <= got["domain"][1] - got["domain"][0] <= 100, got["domain"])
        self.assertTrue(got["note"].startswith("Fin del crepúsculo civil, 21 de junio de "), got["note"])
        self.assertIn("CEST", got["note"])
        self.assertIn("WEST", got["note"])
        self.assertIn("Con la hora de Europa central:", got["note"])  # the Canaries hold an end
        fisterra, mao, hierro = got["tips"]
        self.assertRegex(fisterra, r"^Luz hasta 22:5\d CEST \(fin del crepúsculo civil\) · puesta 22:1\d · puesta más tardía "
                                   r"del año: 22:2\d CEST, 27 de junio · más temprana: 18:0\d CET, \d de diciembre$")
        self.assertRegex(mao, r"^Luz hasta 21:4\d CEST .* puesta 21:1\d · .* 27 de junio · .* CET, \d de diciembre$")
        self.assertRegex(hierro, r"^Luz hasta 21:3\d WEST .* puesta 21:1\d · .* WEST, 1 de julio · .* WET, \d de diciembre$")

    def test_the_lens_in_english(self):
        got = self.lens("en")
        self.assertEqual(got["heading"], "Light until… on 21 June")
        self.assertTrue(got["note"].startswith("End of civil twilight, 21 June "), got["note"])
        self.assertRegex(got["tips"][0], r"^Light until 22:5\d CEST \(end of civil twilight\) · sunset 22:1\d · latest sunset of "
                                         r"the year: 22:2\d CEST, 27 June · earliest: 18:0\d CET, \d December$")


if __name__ == "__main__":
    unittest.main()
