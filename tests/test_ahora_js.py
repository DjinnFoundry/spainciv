"""«España ahora» in the browser (web/js/ext/ahora): model.js on Spain's grid, fiestas.json and eclipses.json at frozen
moments, and index.js on a stand-in app. Run with node; skipped without it."""

import json
import re
import unittest

from pipeline.build.game_copy import fold_problems, web_problems
from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"
MADRID, LAS_PALMAS = 9492, 23351  # cities.json cells (28079, 35016)


def run(body: str, lang: str = "es"):
    locale = "es-ES" if lang == "es" else "en-IE"
    return js_app.run(f"""
        import {{ readFileSync }} from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`sites/es/data/${{n}}.json`, 'utf8'));
        const world = read('world');
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: ['fiestas', 'eclipses'] }} }}, null);
        const M = await import('./web/js/ext/ahora/model.js');
        const S = await import('./web/js/ext/sun/solar.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const grid = makeGrid(world.grid);
        const geo = M.hexGeo(world.country.projection, grid);
        const night = M.createNight({{ grid, owner: world.owner, lonLat: geo.lonLat, region: geo.region }});
        const placeOf = (i) => world.counties[world.county[i]]?.name || world.states[world.owner[i]]?.name || '';
        const names = new Map(world.counties.map((c) => [c.geoid, c.name])), municipality = (code) => names.get(code);
        const at = (iso) => new Date(iso);
        const doc = (n) => '{lang}' === 'es' ? read(n) : overlay(read(n), read(`${{n}}.en`));
        const card = (now, extra = {{}}) => {{
          const c = night.codes(now);
          return M.cardSentences({{ sun: night.sun(c, now), extremes: night.extremes(S.spainToday(now)), placeOf, municipality,
            fiestas: doc('fiestas'), eclipses: doc('eclipses'), locale: '{locale}', ...extra }}, now);
        }};
        const out = (x) => console.log(JSON.stringify(x));
    """ + body)


# Sentences of the card as a game text sees them (A129): clock times and the source's quoted date text are not the
# sentence's figure, as years are not.
def sentences(text: str) -> list[str]:
    plain = re.sub(r"«[^»]*»", "«…»", re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", "HH:MM", text))
    return [s for s in re.split(r"(?<=\.)\s+", plain) if s.strip()]


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "fiestas.json").exists() and (DATA / "eclipses.json").exists(), "Spain's data is not built")
class SunTest(unittest.TestCase):
    def test_the_altitude_at_sunrise_and_sunset_is_the_horizon(self):
        got = run("""
            const day = S.parseDay('2026-12-03'), cells = night.landPoints.filter((_, k) => k % 580 === 0);
            const alt = [];
            for (const p of cells) {
              const s = S.sunDay(day, p.lat, p.lon), off = S.clockOf(S.zoneOf(p.lon), day).offset * 60;
              for (const m of [s.exact.sunrise, s.exact.sunset]) {
                alt.push(M.sunAltitude(new Date(Date.UTC(2026, 11, 3) + (m - off) * 60e3), p.lat, p.lon));
              }
            }
            out({ n: cells.length, alt });
        """)
        self.assertEqual(got["n"], 11)
        for a in got["alt"]:
            self.assertAlmostEqual(a, -0.833, delta=0.05)

    def test_codes_by_day_and_by_night(self):
        got = run("""
            const day = night.codes(at('2026-06-21T12:00:00Z')), dark = night.codes(at('2026-12-21T01:00:00Z'));
            out({ day: Math.max(...day), dark: Math.min(...dark), night: M.NIGHT, n: day.length,
                  codes: [M.codeOf(0), M.codeOf(-0.83), M.codeOf(-0.9), M.codeOf(-6.5), M.codeOf(-17.9), M.codeOf(-18.1)] });
        """)
        self.assertEqual(got["n"], 25926)  # land and sea
        self.assertEqual(got["day"], 0)
        self.assertEqual(got["dark"], got["night"])
        self.assertEqual(got["codes"], [0, 0, 1, 6, 18, got["night"]])

    def test_a_sunset_over_galicia_with_the_canaries_in_daylight(self):
        got = run(f"""
            const day = S.parseDay('2026-12-03');
            const coruna = night.landPoints.reduce((a, p) => (Math.hypot(p.lat - 43.3623, p.lon + 8.4115) < Math.hypot(a.lat - 43.3623, a.lon + 8.4115) ? p : a));
            const s = S.sunDay(day, coruna.lat, coruna.lon);
            const now = new Date(Date.UTC(2026, 11, 3) + (s.exact.sunset - 60) * 60e3);
            const c = night.codes(now), ls = night.lines(c, now), sun = night.sun(c, now, ls);
            out({{ coruna: c[coruna.cell], madrid: c[{MADRID}], palmas: c[{LAS_PALMAS}], lines: ls.map((l) => [l.region, l.kind, l.edges.length > 0]),
                   sun: sun.kind, place: placeOf(sun.cell), land: world.owner[sun.cell] >= 0, lon: geo.lonLat(sun.cell)[0],
                   onLine: ls.some((l) => l.day.includes(sun.cell)),
                   regions: [night.region({MADRID}), night.region({LAS_PALMAS})] }});
        """)
        self.assertEqual(got["coruna"], 0)  # a minute before its sunset
        self.assertGreater(got["madrid"], 0)
        self.assertEqual(got["palmas"], 0)  # an hour of longitude west
        self.assertEqual(got["regions"], [0, 1])
        self.assertIn([0, "sunset", True], got["lines"])
        self.assertTrue(all(kind == "sunset" for _, kind, _ in got["lines"]))
        self.assertEqual(got["sun"], "sunset")
        # The place is the land hex halfway along the line from north to south: the line runs from Galicia south
        # across the west of the peninsula.
        self.assertTrue(got["land"] and got["onLine"])
        self.assertLess(got["lon"], -5)

    def test_a_sunrise_line(self):
        got = run("""
            const now = at('2026-12-03T07:15:00Z'), c = night.codes(now), ls = night.lines(c, now);
            out({ kinds: ls.map((l) => l.kind), sun: night.sun(c, now, ls).kind });
        """)
        self.assertTrue(got["kinds"])
        self.assertEqual(set(got["kinds"]), {"sunrise"})
        self.assertEqual(got["sun"], "sunrise")

    def test_night_and_day_all_over_spain_name_the_first_place(self):
        got = run("""
            const night1 = card(at('2026-12-03T21:00:00Z')), day1 = card(at('2026-12-03T12:00:00Z'));
            const early = card(at('2026-12-04T03:00:00Z'));
            out({ night1: night1.sun, day1: day1.sun, early: early.sun, fold: day1.fold.slice(0, 2) });
        """)
        self.assertRegex(got["night1"], r"^Es de noche en toda España\. El primero en ver salir el sol será .+, a las 0\d:\d\d\.$")
        self.assertEqual(got["night1"], got["early"])  # in the evening, tomorrow's first sunrise; after midnight, the same
        self.assertRegex(got["day1"], r"^Es de día en toda España\. El sol se pone primero en .+, a las 17:\d\d\.$")
        self.assertIn("CET", got["fold"][0])
        self.assertIn("WET", got["fold"][1])  # the last sunset is in the Canaries

    def test_a_winter_evening_with_only_the_canaries_in_daylight(self):
        # The peninsula, Baleares, Ceuta and Melilla have all seen the Sun set; the Canaries have not.
        got = run("""
            out(['2026-12-04T17:30:00Z', '2026-12-04T17:50:00Z'].map((iso) => {
              const now = at(iso), c = night.codes(now), s = night.sun(c, now);
              let main = 0, inset = 0;
              for (const p of night.landPoints) if (c[p.cell] === 0) (night.region(p.cell) === 0 ? main++ : inset++);
              return { kind: s.kind, later: s.at.at > now.getTime(), zone: s.at.zone, main, inset, text: card(now).sun };
            }));
        """)
        for g in got:
            self.assertEqual((g["main"], g["kind"], g["zone"]), (0, "splitNight", "WE"))
            self.assertGreater(g["inset"], 0)
            self.assertTrue(g["later"])  # a sunset still to come
            self.assertRegex(g["text"], r"^Es de noche en toda España salvo en Canarias\. Allí el sol se pone primero en .+, "
                                        r"a las 17:55 \(hora de Canarias\)\.$")

    def test_a_summer_morning_with_only_the_canaries_in_the_dark(self):
        got = run("""
            const now = at('2026-06-21T05:52:00Z'), c = night.codes(now), s = night.sun(c, now);
            let main = 0, inset = 0, nMain = 0;
            for (const p of night.landPoints) {
              if (night.region(p.cell) === 0) { nMain++; if (c[p.cell] === 0) main++; } else if (c[p.cell] === 0) inset++;
            }
            out({ kind: s.kind, later: s.at.at > now.getTime(), all: main === nMain, inset, text: card(now).sun });
        """)
        self.assertEqual((got["all"], got["inset"], got["kind"]), (True, 0, "splitDay"))
        self.assertTrue(got["later"])
        self.assertRegex(got["text"], r"^Es de día en toda España salvo en Canarias\. Allí amanece primero en .+, "
                                      r"a las 06:55 \(hora de Canarias\)\.$")

    def test_lazy_waits_for_a_layer_not_worked_out(self):
        got = run("""
            const fresh = () => M.createNight({ grid, owner: world.owner, lonLat: geo.lonLat, region: geo.region });
            const now = at('2026-12-03T21:00:00Z'), c = night.codes(now), ls = night.lines(c, now);
            const a = fresh(), wait = a.sun(c, now, ls, { lazy: true }).kind;
            a.sun(c, now, ls);
            const after = a.sun(c, now, ls, { lazy: true }).kind;
            const b = fresh(); b.extremes(S.spainToday(now));
            const noon = at('2026-12-03T12:00:00Z'), cn = b.codes(noon);
            out({ wait, after, noon: b.sun(cn, noon, b.lines(cn, noon), { lazy: true }).kind,
                  text: M.cardSentences({ sun: { kind: 'wait' }, placeOf, locale: 'es-ES' }, now).sun });
        """)
        self.assertEqual(got["wait"], "wait")
        self.assertEqual(got["after"], "night")
        self.assertEqual(got["noon"], "day")  # the fold's extremes already hold today's sunset
        self.assertEqual(got["text"], "Calculando dónde está el sol…")

    def test_the_clock_line_and_summer_time(self):
        got = run("""
            out([card(at('2026-12-03T17:42:00Z')).clock, card(at('2026-07-01T17:42:00Z')).clock,
                 [M.offsetAt('CE', at('2026-03-29T00:59:00Z')), M.offsetAt('CE', at('2026-03-29T01:00:00Z')),
                  M.offsetAt('WE', at('2026-10-25T00:30:00Z')), M.offsetAt('WE', at('2026-10-25T01:30:00Z'))]]);
        """)
        self.assertEqual(got[0], "Son las 18:42, hora peninsular; las 17:42 en Canarias.")
        self.assertEqual(got[1], "Son las 19:42, hora peninsular; las 18:42 en Canarias.")
        self.assertEqual(got[2], [1, 2, 1, 0])

    def test_hex_geo_shades_the_inset_box_as_the_islands(self):
        got = run(f"""
            const box = world.country.projection.insets[0].box, p = world.country.projection;
            // A sea hex of the inset box outside the islands' lon/lat range still gets an island-side longitude.
            const inBox = [];
            for (let i = 0; i < grid.size; i++) if (night.region(i) === 1) inBox.push(geo.lonLat(i)[0]);
            out({{ min: Math.min(...inBox), max: Math.max(...inBox), n: inBox.length, palmas: geo.lonLat({LAS_PALMAS}) }});
        """)
        self.assertGreater(got["n"], 1000)
        self.assertLess(got["max"], -11)
        self.assertGreater(got["min"], -21)
        self.assertAlmostEqual(got["palmas"][1], 28.1, delta=0.2)


# The line as it was worked out before DECISIONS A304, for the same night: each region's hexes with a Map of their
# indices and eclipses/model.js bandEdges, which the eclipse lens still uses.
REFERENCE_LINES = """
const E = await import('./web/js/ext/eclipses/model.js');
const byRegion = [0, 1].map((r) => {
  const cells = [];
  for (let i = 0; i < grid.size; i++) if (night.region(i) === r) cells.push(i);
  return { r, cells, index: new Map(cells.map((c, k) => [c, k])) };
});
const referenceLines = (c, now) => {
  const sun = M.sunNow(now), res = [];
  for (const { r, cells, index } of byRegion) {
    const up = cells.map((i) => c[i] === 0), { edges, near } = E.bandEdges(grid, cells, up, index);
    if (!edges.length) continue;
    const day = [...near].filter((k) => up[k]).map((k) => cells[k]);
    res.push({ region: r, kind: M.hourAngle(sun, geo.lonLat(day[0])[0]) > 0 ? 'sunset' : 'sunrise', edges, day });
  }
  return res;
};
// Every ten minutes through the sunrise and the sunset of the solstices and equinoxes of 2026 (12 moments each,
// UTC), from the Balearics to the Canaries: the Galician evening with the Canaries in daylight and the morning with only
// the Canaries dark among them.
const WINDOWS = { '2026-03-20': ['05:45', '17:50'], '2026-06-21': ['04:10', '19:00'], '2026-09-23': ['05:30', '17:40'],
                  '2026-12-21': ['06:40', '16:10'] };
const MOMENTS = Object.entries(WINDOWS).flatMap(([d, starts]) => starts.flatMap((hm) =>
  Array.from({ length: 12 }, (_, k) => new Date(Date.parse(`${d}T${hm}:00Z`) + k * 10 * 60e3))));
"""


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "world.json").exists(), "Spain's data is not built")
class FastNightTest(unittest.TestCase):
    """What DECISIONS A304 changed to meet A242's budget gives what the slower code gave."""

    def test_the_lines_equal_the_band_edges_of_the_eclipse_lens(self):
        got = run(REFERENCE_LINES + """
            let same = 0, lines = 0, canaries = 0, none = 0;
            const diff = [];
            for (const now of MOMENTS) {
              const c = night.codes(now), a = night.lines(c, now), b = referenceLines(c, now);
              if (JSON.stringify(a) === JSON.stringify(b)) same++; else diff.push(now.toISOString());
              lines += a.length;
              none += a.length ? 0 : 1;
              canaries += a.some((l) => l.region === 1) && !a.some((l) => l.region === 0) ? 1 : 0;
            }
            out({ n: MOMENTS.length, same, diff, lines, canaries, none });
        """)
        self.assertEqual(got["n"], 96)
        self.assertEqual(got["diff"], [])
        self.assertLess(got["none"], 16)  # a line at most moments
        self.assertGreater(got["lines"], got["n"] - got["none"])  # a line in each region at some moments
        self.assertGreater(got["canaries"], 0)  # a line only over the Canaries' box

    def test_the_region_by_box_equals_the_two_inverses(self):
        got = run("""
            const { mapProjection } = await import('./web/js/geo.js');
            const P = world.country.projection;
            const all = mapProjection({ ...P, insets: P.insets.map((s) => ({ ...s, lon: [-180, 180], lat: [-90, 90] })) });
            const main = mapProjection({ ...P, insets: [] });
            let bad = 0, inset = 0;
            for (let i = 0; i < grid.size; i++) {
              const [a, b] = all.inverse(grid.cx(i), grid.cy(i)), [c, d] = main.inverse(grid.cx(i), grid.cy(i));
              const r = a === c && b === d ? 0 : 1;
              if (r !== geo.region(i)) bad++;
              inset += r;
            }
            out({ bad, inset, n: grid.size });
        """)
        self.assertEqual(got["n"], 25926)
        self.assertEqual(got["bad"], 0)
        self.assertGreater(got["inset"], 1000)

    def test_the_sliced_build_equals_the_one_shot_build(self):
        got = run("""
            const steps = M.nightSteps({ grid, owner: world.owner, lonLat: geo.lonLat, region: geo.region }, 2000);
            let r;
            const ran = [];
            while (!(r = steps.next()).done) ran.push(r.value);
            const sliced = r.value, now = at('2026-12-04T16:45:00Z');
            const a = sliced.codes(now), b = night.codes(now);
            out({ steps: [ran.filter((x) => x === 'lonlat').length, ran.filter((x) => x === 'neighbours').length, ran.length], codes: a.every((x, i) => x === b[i]), lines: JSON.stringify(sliced.lines(a, now)) === JSON.stringify(night.lines(b, now)),
                  land: JSON.stringify(sliced.landPoints) === JSON.stringify(night.landPoints),
                  region: Array.from({ length: grid.size }, (_, i) => sliced.region(i) === night.region(i)).every(Boolean) });
        """)
        # 13 slices of 2000 hexes for the lon/lat (12 full and the rest), then the neighbours in 12 yields and the return
        self.assertEqual(got["steps"], [13, 12, 25])
        self.assertTrue(got["codes"] and got["lines"] and got["land"] and got["region"])

    def test_lines_kept_while_no_hex_crosses_the_horizon(self):
        # Minute by minute through a December sunset and a midday: when no hex crossed the horizon (upFlips 0) the
        # minute before's lines with their kinds worked out again equal a fresh computation; at the sunset hexes cross.
        got = run("""
            const res = {};
            for (const [name, from] of [['sunset', '2026-12-04T16:45:00Z'], ['midday', '2026-12-04T12:00:00Z'],
                                        ['sunrise', '2026-12-04T07:20:00Z']]) {
              const c = new Uint8Array(grid.size);
              let prev = null, flips = [], kept = 0, wrong = 0;
              for (let m = 0; m < 30; m++) {
                const now = new Date(Date.parse(from) + m * 60e3);
                night.codes(now, c);
                const fresh = night.lines(c, now);
                if (prev && night.upFlips() === 0) {
                  kept++;
                  if (JSON.stringify(night.kinds(prev, now)) !== JSON.stringify(fresh)) wrong++;
                }
                flips.push(night.upFlips());
                prev = fresh;
              }
              res[name] = { kept, wrong, crossed: flips.slice(1).filter((f) => f > 0).length, kinds: [...new Set(prev.map((l) => l.kind))] };
            }
            out(res);
        """)
        self.assertEqual(got["midday"]["crossed"], 0)
        self.assertEqual(got["midday"]["kept"], 29)
        self.assertGreater(got["sunset"]["crossed"], 20)
        self.assertEqual(got["sunset"]["kinds"], ["sunset"])
        self.assertEqual(got["sunrise"]["kinds"], ["sunrise"])
        for case in got.values():
            self.assertEqual(case["wrong"], 0, case)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "fiestas.json").exists() and (DATA / "eclipses.json").exists(), "Spain's data is not built")
class CardTest(unittest.TestCase):
    FIESTAS = {"vintage": "x, 2026-11-26", "days_years": [2026, 2027, 2028], "fiestas": [
        {"name": "Fiesta del Río", "category": "autonomica", "community": "Aragón", "place": "Alcañiz", "cells": [5],
         "when": "Del 10 al 12 de diciembre", "months": [12], "days": [["2026-12-10", "2026-12-12"]]},
        {"name": "Feria de Invierno", "category": "autonomica", "community": "Aragón", "place": "Teruel", "cells": [],
         "when": "Diciembre", "months": [12], "days": []},
        {"name": "Mañana", "category": "nacional", "community": "Galicia", "place": "Lugo", "cells": [6],
         "when": "4 de diciembre", "months": [12], "days": [["2026-12-04", "2026-12-04"]]},
    ]}

    def test_fiestas_falling_today(self):
        got = run("out(card(at('2026-12-03T12:00:00Z')).fiestas);")
        labels = [i["label"] for i in got["items"]]
        self.assertEqual(got["lead"], "Hoy cae en su fecha:")
        self.assertEqual(len(labels), 2)
        self.assertTrue(labels[0].startswith("Bajada y Subida de Nuestra Señora de la Concepción"))
        self.assertEqual(labels[1], "Mágicas Navidades (Torrejón de Ardoz)")
        self.assertEqual(got["items"][0]["when"], "Del 30 de noviembre al 8 de diciembre")
        self.assertEqual(got["more"], "")
        self.assertRegex(got["month"]["text"], r"^Este mes, .+ más sin un día fijo en su fuente$")

    def test_more_than_three_today_fold_the_rest(self):
        got = run("out(card(at('2026-12-04T12:00:00Z')).fiestas);")
        self.assertEqual(len(got["items"]), 3)
        # The map's name of a fiesta's one municipality, not the source's «ESQUIVIAS (TOLEDO)».
        self.assertIn("Jornadas Cervantinas (Esquivias)", [x["label"] for x in got["items"] + got["rest"]])
        self.assertEqual(got["more"], "y dos más")
        self.assertEqual(len(got["rest"]), 2)

    def test_none_today_names_the_next(self):
        got = run(f"""const f = {json.dumps(self.FIESTAS)};
            out([card(at('2026-12-02T12:00:00Z'), {{ fiestas: f }}).fiestas, card(at('2026-12-03T12:00:00Z'), {{ fiestas: f }}).fiestas,
                 card(at('2026-12-13T12:00:00Z'), {{ fiestas: f }}).fiestas]);""")
        self.assertEqual(got[0]["lead"], "Ninguna fiesta declarada cae hoy en su fecha. La próxima: Mañana, dentro de 2 días.")
        self.assertEqual(got[1]["lead"], "Ninguna fiesta declarada cae hoy en su fecha. La próxima: Mañana, mañana.")
        self.assertEqual(got[2]["lead"], "Ninguna fiesta declarada cae hoy en su fecha.")
        self.assertEqual(got[0]["month"]["text"], "Este mes, una más sin un día fijo en su fuente")

    def test_outside_the_years_of_the_calendar(self):
        got = run("const c = card(at('2029-05-01T12:00:00Z')); out({ ...c.fiestas, fold: c.fold });")
        self.assertEqual(got["lead"], "El calendario de días del mapa llega hasta 2028.")
        self.assertFalse(any("no tienen un día fijo" in x for x in got["fold"]), got["fold"])
        self.assertEqual(got["items"], [])
        self.assertRegex(got["month"]["text"], r"^Este mes hay .+ fiestas declaradas$")

    def test_the_eclipse_line(self):
        got = run("""out(['2026-12-03T12:00:00Z', '2027-07-30T12:00:00Z', '2027-08-01T12:00:00Z', '2027-08-02T05:00:00Z',
                          '2027-08-02T09:00:00Z', '2027-08-02T15:00:00Z', '2028-02-01T12:00:00Z']
                         .map((iso) => card(at(iso)).eclipse));""")
        future, close, tomorrow, before, now, after, none = got
        self.assertEqual(future["text"], "El próximo eclipse de Sol en España es el total del 2 de agosto de 2027. Faltan unos 240 días.")
        self.assertEqual(future["id"], "2027-08-02")
        self.assertEqual(close["text"], "El próximo eclipse de Sol en España es el total del 2 de agosto de 2027. Faltan 3 días.")
        self.assertTrue(tomorrow["text"].endswith("Es mañana."))
        self.assertEqual(before["text"], "Hoy hay eclipse total de Sol. Empieza en la península a las 09:32.")
        self.assertEqual((now["kind"], now["moment"], now["text"]), ("now", "11:00:00", "El eclipse está pasando ahora."))
        self.assertEqual(after["id"], "2028-01-26")
        self.assertEqual(none, {"kind": "none", "text": "Los datos del mapa no tienen más eclipses."})

    def test_the_eclipse_line_in_english(self):
        got = run("""out(['2026-12-03T12:00:00Z', '2027-09-01T12:00:00Z', '2028-01-26T08:00:00Z']
                         .map((iso) => card(at(iso)).eclipse.text));""", "en")
        self.assertEqual(got[0], "The next solar eclipse in Spain is a total one in 2027, on 2 August. It is about 240 days away.")
        self.assertTrue(got[1].startswith("The next solar eclipse in Spain is an annular one in 2028, on 26 January. It is "),
                        got[1])
        self.assertTrue(got[2].startswith("There is an annular solar eclipse today."), got[2])

    def test_beside_the_eclipse_lens_the_days_are_exact(self):
        got = run("out([card(at('2026-12-03T12:00:00Z'), { exact: true }).eclipse.text, card(at('2026-12-03T12:00:00Z')).fold]);")
        self.assertTrue(got[0].endswith("Faltan 242 días."), got[0])
        self.assertIn("Hasta el próximo eclipse faltan 242 días.", got[1])

    def test_the_fold_says_when_the_fiesta_day_changes(self):
        got = run("out(card(at('2026-12-03T12:00:00Z')).fold);")
        self.assertIn("El día de las fiestas cambia a medianoche en hora peninsular, también para las de Canarias.", got)

    def test_the_day_changes_at_midnight_in_spain(self):
        got = run("""const a = card(at('2026-12-03T22:59:30Z')), b = card(at('2026-12-03T23:00:30Z'));
            out([a.clock, b.clock, a.fiestas.items.length, b.fiestas.items.length + b.fiestas.rest.length]);""")
        self.assertIn("23:59", got[0])
        self.assertIn("00:00", got[1])
        self.assertEqual(got[2], 2)
        self.assertEqual(got[3], 5)  # 4 December: the two Santa Bárbaras and the Jornadas Cervantinas start

    def test_a_failed_file_says_so(self):
        got = run("out(card(at('2026-12-03T12:00:00Z'), { fiestas: false, eclipses: false, sun: null }));")
        self.assertEqual(got["fiestas"]["lead"], "No se ha podido cargar el calendario de fiestas.")
        self.assertEqual(got["eclipse"]["text"], "No se han podido cargar los eclipses.")
        self.assertEqual(got["sun"], "Calculando dónde está el sol…")

    def test_every_sentence_passes_the_web_rules(self):
        moments = ["2026-12-02T12:00:00Z", "2026-12-03T07:15:00Z", "2026-12-03T17:00:00Z", "2026-12-03T23:30:00Z",
               "2026-12-04T17:30:00Z", "2026-06-21T05:52:00Z", "2027-09-01T12:00:00Z",
                   "2027-08-02T09:00:00Z", "2027-08-02T05:00:00Z", "2028-02-01T12:00:00Z", "2029-05-01T12:00:00Z"]
        for lang in ("es", "en"):
            got = run(f"""const f = {json.dumps(self.FIESTAS)};
                out({json.dumps(moments)}.flatMap((iso) => [card(at(iso)), card(at(iso), {{ fiestas: f }})])
                  .map((c) => [[c.clock, c.sun, c.fiestas.lead, c.fiestas.more || '', c.fiestas.month?.text || '', c.eclipse.text], c.fold]));""",
                      lang)
            for texts, fold in got:
                for text in fold:
                    self.assertEqual(fold_problems(text, lang), [], text)
                for text in texts:
                    for s in sentences(text):
                        self.assertEqual(web_problems(s, lang), [], s)
                self.assertFalse(any(re.search(r"\bahora\.\w", t) for t in texts), texts)  # no missing key


APP = """
import { readFileSync } from 'node:fs';
const FIXED = Date.parse(__NOW__);
const RealDate = Date;
globalThis.Date = class extends RealDate {
  constructor(...a) { super(...(a.length ? a : [FIXED])); }
  static now() { return FIXED; }
};
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', product: 'spainciv', sunset: true } }, null);
class El {
  constructor(tag) { this.tag = tag; this.style = {}; this.dataset = {}; this.attrs = {}; this.kids = new Map(); this.on = {};
    this.textContent = ''; this.innerHTML = ''; this.removed = false; const cls = new Set(); this.cls = cls;
    this.classList = { toggle: (c, v) => ((v ?? !cls.has(c)) ? cls.add(c) : cls.delete(c)), contains: (c) => cls.has(c), add: (c) => cls.add(c) }; }
  getContext() { return { createImageData: (w, h) => ({ width: w, data: new Uint8ClampedArray(w * h * 4) }), putImageData() {} }; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(k, f) { this.on[k] = f; }
  querySelector(sel) { if (!this.kids.has(sel)) this.kids.set(sel, new El(sel)); return this.kids.get(sel); }
  appendChild(el) { this.kids.set(el, el); return el; }
  remove() { this.removed = true; }
}
const docOn = {};
globalThis.document = { hidden: false, createElement: (tag) => new El(tag), body: new El('body'),
  addEventListener: (k, f) => { (docOn[k] ||= []).push(f); } };
globalThis.location = { hash: '#layers=ahora&x=1' };
const timers = [];
const realSet = setTimeout;
globalThis.setTimeout = (f, ms) => { if (ms > 1000) { timers.push(ms); return 0; } return realSet(f, ms); };
const { makeGrid } = await import('./web/js/hex.js');
const { install } = await import('./web/js/ext/ahora/index.js');
const overlays = [], loads = [];
let toggle = null, highlight = null, draws = 0;
const app = {
  w: { grid: makeGrid(world.grid), raw: { owner: world.owner, states: world.states, counties: world.counties, county: world.county } },
  data: { world }, state: { lens: null }, cam: { scale: 1 },
  registerOverlay(o) { overlays.push(o); return () => overlays.splice(overlays.indexOf(o), 1); },
  requestDraw() { draws++; },
  loadData: async (n) => (loads.push(n), read(n)),
  setHighlight(h) { highlight = h; }, highlightBounds: () => null, fitBounds() {},
  ui: { addMapToggle: (t) => (toggle = t) },
};
install(app);
const card = () => [...document.body.kids.values()].find((el) => !el.removed) ?? null;
const text = (sel) => card().querySelector(sel).textContent;
const html = (sel) => card().querySelector(sel).innerHTML;
const click = (act, k) => card().on.click({ target: { closest: () => ({ dataset: { act, k } }) } });
const wait = (ms = 30) => new Promise((r) => realSet(r, ms));
const out = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
"""


def run_app(body: str, now: str = "2026-12-03T12:00:00Z"):
    return js_app.run(APP.replace("__NOW__", json.dumps(now)) + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "fiestas.json").exists() and (DATA / "eclipses.json").exists(), "Spain's data is not built")
class ExtensionTest(unittest.TestCase):
    def test_the_toggle_starts_the_night_and_the_card(self):
        got = run_app("""
            const off = [toggle.get(), overlays.length, card()];
            toggle.set(true);
            await wait(200);
            out({ off, toggle: [toggle.id, toggle.default, toggle.icon], overlay: overlays.map((o) => [o.id, o.z, o.snapshot]),
                  loads, built: app.ahora.built(), clock: text('.ah-clock'), sun: text('.ah-sun'), fiestas: html('.ah-fiestas'),
                  ecl: html('.ah-ecl'), fold: html('.ah-lines'), timers, draws });
        """)
        self.assertEqual(got["off"], [False, 0, None])
        self.assertEqual(got["toggle"], ["ahora", False, "🌙"])
        self.assertEqual(got["overlay"], [["ahora-night", -14, False]])
        self.assertEqual(sorted(got["loads"]), ["eclipses", "fiestas"])
        self.assertTrue(got["built"])
        self.assertEqual(got["clock"], "Son las 13:00, hora peninsular; las 12:00 en Canarias.")
        self.assertRegex(got["sun"], r"^Es de día en toda España\.")
        self.assertIn("Hoy cae en su fecha:", got["fiestas"])
        self.assertIn("«Del 30 de noviembre al 8 de diciembre»", got["fiestas"])
        self.assertIn('data-act="month"', got["fiestas"])
        self.assertIn("Faltan unos 240 días.", got["ecl"])
        self.assertIn('data-act="eclipse"', got["ecl"])
        self.assertIn("NASA", got["fold"])
        self.assertEqual(got["timers"], [60000 + 50])  # the next whole minute
        self.assertGreater(got["draws"], 0)

    def test_the_minute_keeps_unchanged_blocks(self):
        # A block whose html is the same is not written again, so an open «y dos más» stays open; the clock is not
        # announced every minute.
        got = run_app("""
            toggle.set(true); await wait(200);
            card().querySelector('.ah-fiestas').innerHTML = 'kept';
            app.ahora.tick();
            out({ fiestas: html('.ah-fiestas'), live: card().innerHTML.includes('aria-live') });
        """, now="2026-12-04T12:00:00Z")
        self.assertEqual(got, {"fiestas": "kept", "live": False})

    def test_beside_the_eclipse_lens_the_card_counts_exact_days(self):
        got = run_app("""
            toggle.set(true); await wait(200);
            const before = html('.ah-ecl');
            app.state.lens = { id: 'eclipses' };
            const ctx = { save() {}, restore() {}, drawImage() {}, stroke() {}, globalAlpha: 1 };
            overlays[0].draw(ctx, app.cam);
            await wait(10);
            out({ before, after: html('.ah-ecl') });
        """)
        self.assertIn("Faltan unos 240 días.", got["before"])
        self.assertIn("Faltan 242 días.", got["after"])

    def test_a_minute_with_no_hex_crossing_keeps_the_edges(self):
        # The clock stands still, so the second minute has no hex crossing the horizon: the lines keep their edges (the
        # same arrays) and equal a fresh computation; the night was built in slices, one «ahora-build» each.
        got = run_app("""
            toggle.set(true); await wait(300);
            const before = app.ahora.lines();
            performance.clearMeasures('ahora-night');
            app.ahora.tick();
            const after = app.ahora.lines();
            const M = await import('./web/js/ext/ahora/model.js'), grid = makeGrid(world.grid);
            const geo = M.hexGeo(world.country.projection, grid);
            const night = M.createNight({ grid, owner: world.owner, lonLat: geo.lonLat, region: geo.region });
            const now = new Date(), fresh = night.lines(night.codes(now), now);
            out({ n: after.length, kept: after.every((l, k) => l.edges === before[k].edges),
                  same: JSON.stringify(after) === JSON.stringify(fresh), kinds: after.map((l) => l.kind),
                  builds: performance.getEntriesByName('ahora-build').map((e) => e.detail),
                  night: performance.getEntriesByName('ahora-night').length });
        """, now="2026-12-04T16:45:00Z")
        self.assertGreater(got["n"], 0)
        self.assertTrue(got["kept"])
        self.assertTrue(got["same"])
        self.assertEqual(set(got["kinds"]), {"sunset"})
        # four slices of 6,500 hexes for the lon/lat, four for the neighbours, each measure naming its step
        self.assertEqual(got["builds"], ["lonlat"] * 4 + ["neighbours"] * 4)
        self.assertEqual(got["night"], 1)

    def test_a_failed_file_is_asked_again_the_next_time_the_layer_is_on(self):
        got = run_app("""
            const fail = new Set(['fiestas']);
            app.loadData = async (n) => (loads.push(n), fail.delete(n) ? null : read(n));  // app.loadData after a failure
            toggle.set(true); await wait(200);
            const first = html('.ah-fiestas');
            toggle.set(false); toggle.set(true); await wait(200);
            const second = html('.ah-fiestas');
            toggle.set(false); toggle.set(true); await wait(200);
            out({ first, second, loads });
        """)
        self.assertIn("No se ha podido cargar el calendario de fiestas.", got["first"])
        self.assertIn("Hoy cae en su fecha:", got["second"])
        self.assertEqual(sorted(got["loads"]), ["eclipses", "fiestas", "fiestas"])  # the eclipses are kept

    def test_off_removes_the_overlay_and_the_card(self):
        got = run_app("""
            toggle.set(true); await wait(200);
            const c = card(); toggle.set(false);
            out({ overlays: overlays.length, removed: c.removed, on: app.ahora.on() });
        """)
        self.assertEqual(got, {"overlays": 0, "removed": True, "on": False})

    def test_a_hidden_tab_does_not_tick(self):
        got = run_app("""
            toggle.set(true); await wait(200);
            const before = timers.length;
            document.hidden = true; docOn.visibilitychange.forEach((f) => f());
            app.ahora.tick();
            const hidden = timers.length;
            document.hidden = false; docOn.visibilitychange.forEach((f) => f());
            out({ before, hidden, back: timers.length });
        """)
        self.assertEqual(got["hidden"], got["before"])
        self.assertEqual(got["back"], got["before"] + 1)

    def test_links_keep_the_toggle_on(self):
        got = run_app("""
            toggle.set(true); await wait(200);
            click('month'); const month = location.hash;
            click('eclipse'); const ecl = location.hash;
            click('fiesta', '1'); 
            out({ month, ecl, highlight: [...(highlight?.cells ?? [])] });
        """)
        self.assertIn("lens=fiestas_mes", got["month"])
        self.assertIn("mes=12", got["month"])
        self.assertIn("layers=ahora", got["month"])
        self.assertIn("eclipse=2027-08-02", got["ecl"])
        self.assertTrue(got["highlight"])  # Mágicas Navidades' hexes

    def test_the_shadow_link_while_the_eclipse_passes(self):
        got = run_app("""
            toggle.set(true); await wait(200);
            const ecl = html('.ah-ecl'); click('shadow');
            out({ ecl, hash: decodeURIComponent(location.hash) });
        """, now="2027-08-02T09:00:00Z")
        self.assertIn("El eclipse está pasando ahora.", got["ecl"])
        self.assertIn('data-act="shadow"', got["ecl"])
        self.assertIn("eclipse_hora=11:00:00", got["hash"])
        self.assertIn("lens=eclipses", got["hash"])

    def test_no_card_without_the_sun_flag(self):
        got = js_app.run(APP.replace("__NOW__", '"2026-12-03T12:00:00Z"').replace("sunset: true", "sunset: false")
                         + "out({ toggle: toggle });")
        self.assertIsNone(got["toggle"])


if __name__ == "__main__":
    unittest.main()
