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
        const at = (iso) => new Date(iso);
        const doc = (n) => '{lang}' === 'es' ? read(n) : overlay(read(n), read(`${{n}}.en`));
        const card = (now, extra = {{}}) => {{
          const c = night.codes(now);
          return M.cardSentences({{ sun: night.sun(c, now), extremes: night.extremes(S.spainToday(now)), placeOf,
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
        got = run("out(card(at('2029-05-01T12:00:00Z')).fiestas);")
        self.assertEqual(got["lead"], "El calendario de días del mapa llega hasta 2028.")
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


if __name__ == "__main__":
    unittest.main()
