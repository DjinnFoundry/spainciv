"""«Desde tu última visita» in the browser: model.js (the stored record and when the card opens, the place, the weeks,
the warning days and the Padrón figures, the sentences in Spanish and English on Spain's files) and index.js on a
stand-in for main.js's app (DECISIONS A138, A139, E389-E392). Run with node; skipped without it or without the built
vuelta.json."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.node_browser import BROWSER

NODE = shutil.which("node")
BUILT = (ROOT / "sites" / "es" / "data" / "vuelta.json").exists()

# Spain's files in `LANG` (the English overlays laid over them for "en"), as the page loads them, and a few places.
DATA = """
import { readFileSync, existsSync } from 'node:fs';
const LANG = __LANG__;
const { overlay } = await import('./web/js/app/data.js');
const read = (n) => {
  const base = JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
  const en = `sites/es/data/${n}.en.json`;
  return LANG === 'en' && existsSync(en) ? overlay(base, JSON.parse(readFileSync(en, 'utf8'))) : base;
};
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: LANG, data_lang: 'es', locale: LANG === 'es' ? 'es-ES' : 'en-IE', welcome: true,
                        data: ['vuelta', 'vuelta_padron', 'embalses', 'avisos', 'novedades'] } }, null);
const raw = { owner: world.owner, county: world.county, counties: world.counties, states: world.states };
const cellOf = (geoid) => world.county.indexOf(world.counties.findIndex((c) => c.geoid === geoid));
const place = (geoid) => ({ geoid });
const doc = read('vuelta'), embalses = read('embalses'), avisos = read('avisos'), padron = read('vuelta_padron');
const novedades = read('novedades').items;
const out = (x) => console.log(JSON.stringify(x, (k, v) => (v instanceof Set ? [...v] : v)));
"""

MODEL = DATA + """
const M = await import('./web/js/ext/vuelta/model.js');
const store = (init = {}) => { const m = new Map(Object.entries(init)); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), m }; };
const blocked = { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } };
const OLD = { embalses: '2025-11-11', avisos: '2026-10-01', padron: 2024 };
const record = (seen = OLD, home = null) => JSON.stringify({ v: 1, at: '2025-11-12', seen, home });
const ctx = (over = {}) => ({ doc, seen: OLD, home: null, embalses, avisos, padron, raw, lang: LANG,
                              locale: LANG === 'es' ? 'es-ES' : 'en-IE', novedades, novSeen: { ok: true, first: false, seen: novedades.map((it) => it.id) }, ...over });
const texts = (c) => M.lines(c).lines.map((l) => l.text);
const H = (geoid) => M.homeOf(raw, place(geoid), padron);
"""


def run(script: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", script.replace("__LANG__", json.dumps(lang))], cwd=ROOT,
                         capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def model(body: str, lang: str = "es"):
    return run(MODEL + body, lang)


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class RecordTest(unittest.TestCase):
    def test_storage_blocked_or_missing_gives_nothing_and_a_broken_value_is_a_first_visit(self):
        got = model("""
            out([M.readVisit(blocked, 'spainciv'), M.readVisit(null, 'spainciv'), M.readVisit(store(), 'spainciv'),
                 M.readVisit(store({ 'spainciv.vuelta': '{nope' }), 'spainciv'),
                 M.readVisit(store({ 'spainciv.vuelta': JSON.stringify({ v: 2, at: '2025-01-01', seen: {} }) }), 'spainciv'),
                 M.readVisit(store({ 'spainciv.vuelta': record(OLD, { cell: 5, geoid: '45168', extra: 1 }) }), 'spainciv'),
                 M.writeVisit(blocked, 'spainciv', {})]);
        """)
        self.assertEqual(got[:2], [{"ok": False, "visit": None}] * 2)
        self.assertEqual(got[2:5], [{"ok": True, "visit": None}] * 3)
        self.assertEqual(got[5]["visit"], {"v": 1, "at": "2025-11-12", "seen": {"embalses": "2025-11-11", "avisos": "2026-10-01",
                                                                                "padron": 2024}, "home": {"geoid": "45168"}})
        self.assertFalse(got[6])

    def test_when_the_card_opens(self):
        got = model("""
            const seenWelcome = (extra = {}) => store({ 'spainciv.welcome': '1', ...extra });
            const open = (s, hash = '', welcome = true) => M.shouldOpen({ hash, storage: s, product: 'spainciv', doc, welcome });
            out({
              first: open(seenWelcome()),
              moved: open(seenWelcome({ 'spainciv.vuelta': record() })),
              link: open(seenWelcome({ 'spainciv.vuelta': record() }), '#lens=density'),
              langOnly: open(seenWelcome({ 'spainciv.vuelta': record() }), '#lang=en'),
              camera: open(seenWelcome({ 'spainciv.vuelta': record() }), '#at=1,2,0.5'),
              cameraLang: open(seenWelcome({ 'spainciv.vuelta': record() }), '#lang=en&at=700,400,1.2'),
              lensAndCamera: open(seenWelcome({ 'spainciv.vuelta': record() }), '#lens=density&at=1,2,0.5'),
              welcomeNotSeen: open(store({ 'spainciv.vuelta': record() })),
              noWelcomeCard: open(store({ 'spainciv.vuelta': record() }), '', false),
              nothing: open(seenWelcome({ 'spainciv.vuelta': record(doc.vintages) })),
              blocked: open(blocked),
              next: M.nextVisit({ home: { geoid: 'x' } }, doc, '2026-12-03'),
              moves: M.moved(doc.vintages, { embalses: doc.vintages.embalses, avisos: '2026-11-01' }),
            });
        """)
        self.assertEqual({k: v for k, v in got.items() if k not in ("next", "moves")},
                         {"first": False, "moved": True, "link": False, "langOnly": True, "camera": True, "cameraLang": True,
                          "lensAndCamera": False, "welcomeNotSeen": False,
                          "noWelcomeCard": True, "nothing": False, "blocked": False})
        self.assertEqual(got["next"], {"v": 1, "at": "2026-12-03", "seen": json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"],
                                       "home": {"geoid": "x"}})
        self.assertEqual(got["moves"], {"embalses": False, "avisos": True, "padron": False})  # a kind the record lacks has not moved


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class PlaceTest(unittest.TestCase):
    def test_the_place_is_its_code_and_its_hex_is_that_of_its_main_town(self):
        got = model("""
            out({ toledo: H('45168'), gone: M.homeOf(raw, place('99999'), padron), noCode: M.homeOf(raw, { cell: 5 }, padron),
                  noDetail: M.homeOf(raw, place('45168')), coruna: H('15030'), hospitalet: H('08101'),
                  basin: embalses.basins[H('45168').basin].name, canarias: H('35016').basin,
                  zone: avisos.zones[H('45168').zone].name,
                  // border municipalities whose main town is not in the zone or basin of its hex
                  border: ['01003', '01039', '05093', '02018'].map((g) => [avisos.zones[H(g).zone].name, embalses.basins[H(g).basin].name]),
                  owners: new Set(world.county.filter((k) => k >= 0)).size,
                  everyone: padron.cell.every((c) => c >= 0 && world.owner[c] >= 0) });
        """)
        t = got["toledo"]
        self.assertEqual((t["name"], t["province"], t["geoid"], t["state"]), ("Toledo", "Toledo", "45168", 46))
        self.assertEqual((got["gone"], got["noCode"]), (None, None))
        self.assertEqual((got["noDetail"]["cell"], got["noDetail"]["zone"], got["noDetail"]["basin"]), (-1, -1, -1))  # a name only
        self.assertEqual((got["basin"], got["canarias"], got["zone"]), ("Tajo", -1, "Valle del Tajo"))
        self.assertEqual(got["border"], [["Cuenca del Nervión", "Cuencas Internas del País Vasco"],  # Aramaio
                                         ["Rioja alavesa", "Ebro"],  # Moreda de Álava
                                         ["Sistema Central de Ávila", "Tajo"],  # Herradón de Pinares
                                         ["Hellín y Almansa", "Segura"]])  # Bonete
        self.assertEqual(got["owners"], 3821)  # the municipalities that own a hex: 4311 of the 8132 own none
        self.assertTrue(got["everyone"])
        for k in ("coruna", "hospitalet"):  # their main town is in a hex another municipality owns
            self.assertGreaterEqual(got[k]["cell"], 0)

    def test_a_banner_a_hex_and_a_name_reach_every_municipality(self):
        got = model("""
            const name = (rs) => rs.map((r) => M.homeOf(raw, r).name);
            const C = H('15030');
            out({ banner: M.homesAt(raw, padron, C.cell, { id: '15030', cell: C.cell }), unknownCity: name(M.homesAt(raw, padron, C.cell, { id: 'x', cell: C.cell })),
                  hex: name(M.homesAt(raw, padron, C.cell)), noDetail: name(M.homesAt(raw, null, C.cell)),
                  hospitalet: M.homesAt(raw, padron, H('08101').cell).map((r) => r.geoid),
                  sea: M.homesAt(raw, padron, world.owner.indexOf(-1)), off: M.homesAt(raw, padron, -1),
                  search: name(M.searchHomes(raw, padron, 'hospitalet')), accents: name(M.searchHomes(raw, padron, 'MOSTOLES')),
                  coruna: name(M.searchHomes(raw, padron, 'coruna')).slice(0, 2), donostia: name(M.searchHomes(raw, padron, 'san sebastian'))[0],
                  alicante: name(M.searchHomes(raw, padron, 'alicante'))[0], withArticle: name(M.searchHomes(raw, padron, 'a coruna'))[0],
                  none: M.searchHomes(raw, padron, 'zzzz'), blank: M.searchHomes(raw, padron, '  '),
                  max: M.searchHomes(raw, padron, 'a').length,
                  reach: (() => { const ok = new Set();
                    for (let c = 0; c < world.county.length; c++) for (const r of M.homesAt(raw, padron, c)) ok.add(r.geoid);
                    return ok.size; })(),
                  labels: [M.placeLabel('Toledo', 'Toledo'), M.placeLabel('Oleiros', 'A Coruña'), M.placeLabel('Ceuta', 'Ceuta')] });
        """)
        self.assertEqual(got["banner"], [{"geoid": "15030"}])  # A Coruña's banner, not the hex under it (Oleiros)
        self.assertEqual(got["unknownCity"], got["hex"])
        self.assertEqual(got["hex"][0], "Oleiros")  # the hex's owner first, then the main towns in it
        self.assertIn("A Coruña", got["hex"])
        self.assertEqual(got["noDetail"], ["Oleiros"])
        self.assertIn("08101", got["hospitalet"])
        self.assertEqual((got["sea"], got["off"], got["none"], got["blank"]), ([], [], [], []))
        self.assertEqual(got["search"][0], "L'Hospitalet de Llobregat")
        self.assertEqual(got["accents"], ["Móstoles"])
        self.assertEqual(got["coruna"], ["A Coruña", "Coruña del Conde"])  # the article does not count, then residents
        self.assertEqual((got["donostia"], got["alicante"], got["withArticle"]), ("Donostia/San Sebastián", "Alacant/Alicante", "A Coruña"))
        self.assertEqual(got["max"], 8)
        self.assertEqual(got["reach"], 8132)  # every municipality is a tap away
        self.assertEqual(got["labels"], ["Toledo", "Oleiros (A Coruña)", "Ceuta"])


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class ReservoirsTest(unittest.TestCase):
    def test_weeks_before_the_series_and_between_its_dates(self):
        got = model("""
            const d = ['2026-11-10', '2026-11-17', '2026-11-24'];
            out([M.weekAtOrBefore(d, '1980-01-01'), M.weekAtOrBefore(d, '2026-11-17'), M.weekAtOrBefore(d, '2026-11-20'),
                 M.weekAtOrBefore(d, '2027-01-01'), M.weekAtOrBefore(embalses.dates, '1980-01-01')]);
        """)
        self.assertEqual(got, [0, 1, 1, 2, 0])

    def test_a_basin_the_peninsula_with_a_note_for_canarias_and_the_signs(self):
        got = model("""
            const one = (over) => M.lines(ctx(over)).lines.find((l) => l.kind === 'embalses');
            const T = H('45168'), C = H('35016'), T0 = { ...T, basin: 0 };
            const latest = embalses.dates.at(-1);
            // a made-up series: one basin of 100 hm³, 50 then 50.04 (rounds to zero), 53 (up) and 47 (down)
            const fake = (v) => ({ ...embalses, dates: ['2026-11-17', '2026-11-24'], provisional: false,
              basins: [{ name: 'Tajo', cells: [T.cell], actual: [50, v], capacity: [100, 100] }] });
            const sign = (v) => one({ home: T0, embalses: fake(v), seen: { ...OLD, embalses: '2026-11-17' } }).text;
            // a week without the place's basin's figure: Spain, of the basins with a figure in both weeks
            const nulled = { ...embalses, basins: embalses.basins.map((b, k) => (k === T.basin ? { ...b, actual: [...b.actual.slice(0, -1), null] } : b)) };
            const noReport = one({ home: T, embalses: nulled });
            const spainOf = (e) => one({ embalses: e }).ficha[1];
            // the week the fold shows: 17-11 → 24-11-2026 in the Tajo, 55,1 % → 58,0 % (a change of 2,985 before rounding)
            const week = one({ home: T, seen: { ...OLD, embalses: '2026-11-17' } });
            out({ tajo: one({ home: T }), canarias: one({ home: C }), none: one({}), week,
                  same: sign(50.04), up: sign(53), down: sign(47), one: sign(51), half: sign(51.5), big: sign(62.5),
                  noCell: one({ home: { ...T, cell: -1, basin: -1 } }).ficha,
                  noReport, nulledSpain: spainOf(nulled), fullSpain: spainOf(embalses),
                  palma: M.lines(ctx({ home: H('07040') })).lines.map((l) => [l.kind, l.news]),
                  points: [1, 1.5, 2.5, 9.5, 1.4, 2.9, 3, 10, 12.5].map((x) => M.pointsText(x, 'es').w),
                  en: [1, 1.5, 3].map((x) => M.pointsText(x, 'en').w) });
        """)
        t = got["tajo"]
        self.assertEqual(t["text"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido 1,8 puntos.")
        self.assertTrue(t["news"])
        self.assertEqual(t["go"]["open"], {"lens": "embalses", "semana": "2026-11-24"})
        self.assertTrue(t["ficha"][0].startswith("Semana del 11 de noviembre de 2025: 56,2"))
        self.assertIn("Datos provisionales", t["ficha"][-1])
        c = got["canarias"]
        self.assertTrue(c["text"].startswith("Mientras no mirabas, los embalses de la España peninsular "))
        self.assertTrue(any(f.startswith("Las Palmas de Gran Canaria no está en ninguna cuenca") for f in c["ficha"]))
        self.assertEqual(got["none"]["text"], c["text"])
        self.assertFalse(any("ninguna cuenca" in f for f in got["none"]["ficha"]))
        self.assertEqual(got["same"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, se han quedado como estaban.")
        self.assertEqual(got["up"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido tres puntos.")
        self.assertEqual(got["down"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han bajado tres puntos.")
        self.assertEqual(got["one"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido un punto.")
        self.assertEqual(got["half"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido 1,5 puntos.")
        self.assertEqual(got["big"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido casi 13 puntos.")
        w = got["week"]  # the sentence's figure is the fold's two shares apart
        self.assertEqual(w["text"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido 2,9 puntos.")
        self.assertTrue(w["ficha"][0].startswith("Semana del 17 de noviembre de 2026: 55,1"), w["ficha"][0])
        self.assertTrue(w["ficha"][1].startswith("Semana del 24 de noviembre de 2026: 58,0"), w["ficha"][1])
        self.assertFalse(any("ninguna cuenca" in f for f in got["noCell"]))  # a place without its hex is not said to be outside
        nr = got["noReport"]  # in a basin with no figure that week: not said to be outside every basin
        self.assertTrue(nr["text"].startswith("Mientras no mirabas, los embalses de la España peninsular "))
        self.assertIn("Tajo no dio cifra en una de las dos semanas: la línea habla de la España peninsular.", nr["ficha"])
        self.assertFalse(any("ninguna cuenca" in f for f in nr["ficha"]))
        self.assertIn("Alguna cuenca no dio cifra en una de las dos semanas", " ".join(nr["ficha"]))
        self.assertNotEqual(got["nulledSpain"], got["fullSpain"])  # the latest week sums the same basins as the first
        # an island: the reservoirs line goes last and is no news
        self.assertEqual(got["palma"][-1], ["embalses", False])
        self.assertEqual([k for k, _ in got["palma"][:-1]], ["avisos", "padron"])
        self.assertEqual(got["points"], ["un", "1,5", "2,5", "9,5", "1,4", "2,9", "tres", "diez", "casi 13"])
        self.assertEqual(got["en"], ["one", "1.5", "three"])


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class WarningsTest(unittest.TestCase):
    def test_the_baseline_day_is_out_and_the_end_is_in(self):
        got = model("""
            const w = { end: '2026-11-29', days: 366, zones: [{ o: [0, 1, 5, 365], r: [5] }, null], spain: { o: [0, 2], r: [] } };
            const d = { avisos: w };
            out({ zone: M.warnDays(d, 0, '2026-11-24'), edge: M.warnDays(d, 0, '2026-11-28'), spain: M.warnDays(d, -1, '2026-11-24'),
                  coastal: M.warnDays(d, 1, '2026-11-24'), long: M.warnDays(d, 0, '2025-11-27'), exact: M.warnDays(d, 0, '2025-11-28') });
        """)
        self.assertEqual(got["zone"], {"days": ["2026-11-28", "2026-11-29"], "red": [], "windowed": False, "spain": False})
        self.assertEqual(got["edge"]["days"], ["2026-11-29"])  # the 28th was seen; the 29th, the archive's end, counts
        self.assertEqual(got["spain"], {"days": ["2026-11-27", "2026-11-29"], "red": [], "windowed": False, "spain": True})
        self.assertTrue(got["coastal"]["spain"])  # a coastal zone has no days: Spain's
        self.assertEqual(got["long"]["days"], ["2025-11-29", "2026-11-24", "2026-11-28", "2026-11-29"])
        self.assertTrue(got["long"]["windowed"])
        self.assertFalse(got["exact"]["windowed"])  # a gap of exactly the window is still "since your last visit"

    def test_sentences_for_a_zone_spain_and_the_last_year(self):
        got = model("""
            const one = (over) => M.lines(ctx(over)).lines.find((l) => l.kind === 'avisos');
            const T = H('45168'), cuenca = H('16078');
            out({ toledo: one({ home: T }), cuenca: one({ home: cuenca }).text, spain: one({}).text,
                  year: one({ home: T, seen: { ...OLD, avisos: '2024-01-01' } }) });
        """)
        t = got["toledo"]
        self.assertEqual(t["text"], "AEMET puso tu zona, Valle del Tajo, en naranja o rojo dos días.")
        self.assertEqual(t["ficha"][0], "Días en naranja o rojo: 5 de octubre, 6 de octubre.")
        self.assertEqual(t["ficha"][1], "Del 1 de octubre de 2026, sin contarlo, hasta el 29 de noviembre de 2026, último día del archivo.")
        self.assertIn("no fenómenos ocurridos", t["ficha"][2])
        self.assertEqual(t["go"]["open"], {"lens": "avisos", "avisos_anio": "2026"})
        self.assertEqual(got["cuenca"], "AEMET no puso tu zona, Serranía de Cuenca, ningún día en naranja ni en rojo.")
        self.assertTrue(got["spain"].startswith("AEMET puso alguna zona de España en naranja o rojo "))
        self.assertTrue(got["year"]["text"].startswith("En el último año, AEMET puso tu zona, Valle del Tajo, "))
        self.assertIn("La tarjeta guarda solo el último año.", got["year"]["ficha"][1])

    def test_a_place_without_a_land_zone_falls_back_to_spain(self):
        got = model("""
            const l = M.lines(ctx({ home: { ...H('45168'), zone: -1 } })).lines.find((l) => l.kind === 'avisos');
            out([l.text, l.ficha, l.go.cells.length]);
        """)
        self.assertTrue(got[0].startswith("AEMET puso alguna zona de España"))
        self.assertIn("Toledo no está en ninguna zona de tierra de los avisos: la línea habla de toda España.", got[1])
        self.assertEqual(got[2], 0)

    def test_without_avisos_json_the_place_is_not_said_to_be_outside_every_zone(self):
        got = model("""
            const l = M.lines(ctx({ home: H('45168'), avisos: null })).lines.find((l) => l.kind === 'avisos');
            out([l.text, l.ficha]);
        """)
        self.assertTrue(got[0].startswith("AEMET puso alguna zona de España"))
        self.assertFalse(any("ninguna zona" in f for f in got[1]), got[1])

    def test_many_days_are_counted_per_month_and_a_year_span_names_the_lens_year(self):
        got = model("""
            const one = (over) => M.lines(ctx(over)).lines.find((l) => l.kind === 'avisos');
            const year = one({ seen: { ...OLD, avisos: '2025-11-29' } });
            // a made-up window: three days across New Year, one of them red
            const d = { ...doc, avisos: { ...doc.avisos, end: '2026-01-02', zones: doc.avisos.zones.map(() => null), spain: { o: [0, 1, 20], r: [20] }, gaps: [] } };
            const span = M.lines(ctx({ doc: d, seen: { ...OLD, avisos: '2025-12-01' } })).lines.find((l) => l.kind === 'avisos');
            const many = { ...d, avisos: { ...d.avisos, spain: { o: [...Array(40).keys()], r: [...Array(20).keys()] } } };
            const reds = M.lines(ctx({ doc: many, seen: { ...OLD, avisos: '2025-11-01' } })).lines.find((l) => l.kind === 'avisos');
            out({ year: year.ficha[0], yearLength: year.ficha[0].length, span, reds: reds.ficha[0] });
        """)
        self.assertRegex(got["year"], r"^Días en naranja o rojo por mes: (noviembre|diciembre) de 2025, \d+; ")
        self.assertIn(" En rojo, ", got["year"])
        self.assertLess(got["yearLength"], 400)  # not some two hundred dates
        s = got["span"]
        self.assertEqual(s["ficha"][0], "Días en naranja o rojo: 13 de diciembre de 2025 (rojo), 1 de enero, 2 de enero.")
        self.assertEqual(s["go"]["open"], {"lens": "avisos", "avisos_anio": "2026"})
        self.assertIn("La lente se abre en 2026; los días del año anterior están en el selector de año.", s["ficha"])
        self.assertTrue(got["reds"].endswith("En rojo, 20 de ellos."), got["reds"])

    def test_an_archive_gap_after_the_baseline_is_said(self):
        got = model("""
            const withGap = (gaps) => ({ ...doc, avisos: { ...doc.avisos, gaps } });
            const ficha = (gaps, since) => M.lines(ctx({ doc: withGap(gaps), seen: { ...OLD, avisos: since } })).lines.find((l) => l.kind === 'avisos').ficha;
            out({ after: ficha([['2026-10-10', '2026-10-11']], '2026-10-01'), oneDay: ficha([['2026-10-10', '2026-10-10']], '2026-10-01'),
                  before: ficha([['2026-09-10', '2026-09-11']], '2026-10-01'), seenDay: ficha([['2026-09-30', '2026-10-01']], '2026-10-01') });
        """)
        self.assertIn("El archivo no tiene datos del 10 de octubre de 2026 al 11 de octubre de 2026: si hubo avisos esos días, no están contados.", got["after"])
        self.assertIn("El archivo no tiene datos del 10 de octubre de 2026: si hubo avisos ese día, no están contados.", got["oneDay"])
        for k in ("before", "seenDay"):
            self.assertFalse(any("no tiene datos" in f for f in got[k]), got[k])


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class PadronTest(unittest.TestCase):
    def test_gain_loss_same_and_the_fallbacks(self):
        got = model("""
            const one = (over) => M.lines(ctx(over)).lines.find((l) => l.kind === 'padron');
            const T = H('45168');
            const k = T.county, edit = (now, change) => ({ ...padron, now: padron.now.map((v, i) => (i === k ? now : v)),
                                                             change: padron.change.map((v, i) => (i === k ? change : v)) });
            out({ gain: one({ home: T }), loss: one({ home: T, padron: edit(1000, -200) }).text, same: one({ home: T, padron: edit(1000, 0) }).text,
                  newMuni: one({ home: T, padron: edit(1000, null) }), nullMuni: one({ home: T, padron: edit(null, null) }).text,
                  noProvince: one({ home: T, padron: { ...edit(null, null), states: padron.states.map(() => null) } }),
                  spain: one({}), notLoaded: one({ home: T, padron: null }) ?? null });
        """)
        g = got["gain"]
        self.assertEqual(g["text"], "Ha salido el Padrón de 2025: Toledo ganó casi 700 vecinos en un año.")
        self.assertEqual(g["ficha"][0], "Toledo: 87.216 vecinos el 1 de enero de 2025 y 86.526 el 1 de enero de 2024.")
        self.assertNotIn("lens", g["go"])  # no lens shows the change: the flight keeps the map's
        self.assertNotIn("open", g["go"])
        self.assertGreater(len(g["go"]["cells"]), 0)
        self.assertEqual(got["loss"], "Ha salido el Padrón de 2025: Toledo perdió 200 vecinos en un año.")
        self.assertEqual(got["same"], "Ha salido el Padrón de 2025: Toledo tiene los mismos vecinos que un año antes.")
        self.assertTrue(got["newMuni"]["text"].startswith("Ha salido el Padrón de 2025: la provincia de Toledo "))
        self.assertIn("Toledo no tiene cifra en los dos años: la línea habla de su provincia.", got["newMuni"]["ficha"])
        self.assertEqual(got["newMuni"]["go"]["states"], [46])
        self.assertEqual(got["nullMuni"], got["newMuni"]["text"])
        self.assertTrue(got["noProvince"]["text"].startswith("Ha salido el Padrón de 2025: España ganó "))
        self.assertIn("Toledo no tiene cifra en los dos años: la línea habla de España.", got["noProvince"]["ficha"])
        self.assertEqual(got["spain"]["text"], "Ha salido el Padrón de 2025: España ganó unos 530.000 vecinos en un año.")
        self.assertIsNone(got["notLoaded"])  # a place set but vuelta_padron.json not there: no line rather than Spain's

    def test_a_stored_code_the_map_no_longer_has_drops_out_and_a_place_without_a_hex_flies_to_its_main_town(self):
        got = model("""
            const s = store({ 'spainciv.vuelta': record(OLD, { cell: cellOf('45168'), geoid: '99999' }) });
            const L = H('08101'), l = M.lines(ctx({ home: L })).lines.find((l) => l.kind === 'padron');
            out({ gone: M.homeOf(raw, M.readVisit(s, 'spainciv').visit.home), hospitalet: [l.text, l.go.cells, L.cell] });
        """)
        self.assertIsNone(got["gone"])
        text, cells, cell = got["hospitalet"]
        self.assertTrue(text.startswith("Ha salido el Padrón de 2025: L'Hospitalet de Llobregat "), text)
        self.assertEqual(cells, [cell])  # it owns no hex


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class NewsTest(unittest.TestCase):
    def test_the_card_has_news_only_with_warning_days_a_reservoir_change_or_a_new_padron(self):
        got = model("""
            const T = H('45168'), Cu = H('16078'), T0 = { ...T, basin: 0 };
            const fake = (v) => ({ ...embalses, dates: ['2026-11-17', '2026-11-24'], basins: [{ name: 'Tajo', cells: [T.cell], actual: [50, v], capacity: [100, 100] }] });
            const at = (over) => M.hasNews(M.lines(ctx(over)));
            const seen = { ...doc.vintages };
            out({ quietZone: at({ home: Cu, seen: { ...seen, avisos: '2026-11-28' } }),
                  zoneDays: at({ home: T, seen: { ...seen, avisos: '2026-10-01' } }),
                  flat: at({ home: T0, embalses: fake(50.04), seen: { ...seen, embalses: '2026-11-17' } }),
                  moved: at({ home: T0, embalses: fake(53), seen: { ...seen, embalses: '2026-11-17' } }),
                  island: at({ home: H('07040'), seen: { ...seen, embalses: '2025-11-11' } }),
                  padron: at({ seen: { ...seen, padron: 2024 } }), nothing: at({ seen }) });
        """)
        self.assertEqual(got, {"quietZone": False, "zoneDays": True, "flat": False, "moved": True, "island": False, "padron": True,
                               "nothing": False})


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class NovedadesTest(unittest.TestCase):
    def test_the_count_leaves_out_reservoirs_and_padron_and_needs_a_line(self):
        got = model("""
            const unseen = (seen, over = {}) => M.lines(ctx({ novSeen: { ok: true, first: false, seen }, ...over })).unopened;
            const ids = novedades.map((it) => it.id);
            out({ none: unseen([]), all: unseen(ids), first: M.lines(ctx({ novSeen: { ok: true, first: true, seen: [] } })).unopened,
                  noLine: unseen([], { seen: doc.vintages }), kinds: novedades.map((it) => it.kind),
                  es: M.novedadesText(3, 'es'), one: M.novedadesText(1, 'es') });
        """)
        covered = sum(k in ("embalses", "padron") for k in got["kinds"])
        self.assertEqual(got["none"], len(got["kinds"]) - covered)
        self.assertEqual((got["all"], got["first"], got["noLine"]), (0, 0, 0))
        self.assertEqual(got["es"], "Y tres novedades de los datos que aún no has abierto.")
        self.assertEqual(got["one"], "Y una novedad de los datos que aún no has abierto.")


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class EnglishTest(unittest.TestCase):
    def test_the_card_in_english(self):
        got = model("""
            out(texts(ctx({ home: H('45168') })));
        """, lang="en")
        self.assertEqual(got, ["While you were away, the reservoirs of your basin, Tajo, rose 1.8 points.",
                               "AEMET put your zone, Valle del Tajo, in orange or red on two days.",
                               "The Padrón of 2025 is out: Toledo gained almost 700 residents in a year."])


def sentences(lang: str) -> list[str]:
    """Every sentence the card can write in `lang`: each kind, sign and fallback, on Spain's files and on made-up
    series (tests/test_web_copy.py holds them to the web's game-text rules)."""
    return model("""
        const T = H('45168'), C = H('35016'), Cu = H('16078');
        const all = [];
        const add = (over) => all.push(...texts(ctx(over)));
        for (const home of [null, T, C, Cu]) for (const avisosSeen of ['2026-10-01', '2026-11-28', '2024-01-01']) add({ home, seen: { ...OLD, avisos: avisosSeen } });
        const fake = (v) => ({ ...embalses, dates: ['2026-11-17', '2026-11-24'], basins: [{ name: 'Tajo', cells: [T.cell], actual: [50, v], capacity: [100, 100] }] });
        for (const v of [50, 50.4, 51, 51.5, 52.5, 53, 59.5, 62.5, 49.6, 49, 47, 20]) for (const home of [null, { ...T, basin: 0 }]) add({ home, embalses: fake(v), seen: { ...OLD, embalses: '2026-11-17' } });
        const k = T.county;
        for (const ch of [-12345, -1, 0, 1, 7, 250, 98765]) add({ home: T, padron: { ...padron, change: padron.change.map((v, i) => (i === k ? ch : v)) } });
        add({ home: T, padron: { ...padron, change: padron.change.map((v, i) => (i === k ? null : v)) } });
        for (const n of [1, 2, 3, 8, 15, 23]) all.push(M.novedadesText(n, LANG));
        out([...new Set(all)]);
    """, lang)


# index.js on a stand-in app: the real emitter, hash state and modes of app/api.js, a body that records the cards, a help
# dialog that records its actions, and app.fitBounds, setLens and setHighlight recorded.
APP = DATA + BROWSER + """
const mem = new Map(Object.entries(globalThis.SAVED ?? {}));
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: globalThis.BLOCKED
  ? { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } }
  : { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)) } });
const el = (tag) => { const e = node(); e.tag = tag; e.kids = []; e.removed = false; e.remove = () => (e.removed = true);
  e.insertBefore = (k) => e.kids.unshift(k); e.appendChild = (k) => (e.kids.push(k), k); e.getBoundingClientRect = () => ({ width: 340, height: 300, top: 400 }); return e; };
const body = el('body');
Object.assign(globalThis.document, { body, head: el('head'), createElement: el, getElementById: () => null });
globalThis.matchMedia = () => ({ matches: false });
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const lensById = new Map(read('lenses').lenses.map((l) => [l.id, l]));
lensById.set('embalses', { id: 'embalses', name: 'Embalses' });  // the reservoirs extension's lens, added at run time
const state = { lens: null, highlight: null };
const app = createEmitter();
const modes = createModes(app);
const log = { lens: [], fits: [], loads: [], actions: [] };
function setLens(ref) {
  const lens = ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref;
  if (lens === state.lens) return;
  state.lens = lens;
  log.lens.push(lens?.id ?? null);
  url.schedule();
  app.emit('lens', lens);
}
const url = createHashState({ knows: (id) => lensById.has(id), read: () => ({ lens: state.lens?.id || null }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); } });
Object.assign(app, {
  lensById, state, setLens, w: { raw }, data: { sources: read('sources') }, registerMode: modes.registerMode, setMode: modes.setMode,
  hash: { register: url.register, update: url.schedule, value: url.value },
  setHighlight(h) { state.highlight = h; }, highlightBounds: (m) => (m ? { x0: 0, y0: 0, x1: 1, y1: 1 } : null),
  fitBounds(x0, y0, x1, y1, o) { log.fits.push(o); }, cam: { scale: 1, w: 1440, h: 900 }, visibleArea: () => ({ x0: 0, y0: 40, x1: 1440, y1: 900 }),
  loadData: async (n) => { log.loads.push(n); return read(n); },
  help: { addAction: (a) => log.actions.push(a) },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { for (let k = 0; k < 8; k++) await tick(); url.flush(); };
const go = async (hash = '') => { location.hash = hash; stack[at] = hash; url.applyCurrent(true);
  (await import('./web/js/ext/vuelta/index.js')).install(app); url.settle(); app.emit('extensions', []); await settle(); };
const card = () => body.kids.find((k) => !k.removed && k.className === 'panel float-card vt-card') ?? null;
const clickCard = async (attr, value = '') => { const before = location.hash;
  card().on[0]({ target: { closest: () => ({ hasAttribute: (a) => a === attr, getAttribute: (a) => (a === attr ? value : null) }) } });
  if (location.hash !== before) { stack.splice(++at, Infinity, location.hash); listeners.hashchange?.forEach((f) => f()); }
  await settle(); };
const stored = () => JSON.parse(mem.get('spainciv.vuelta') ?? 'null');
const OLD = { embalses: '2025-11-11', avisos: '2026-10-01', padron: 2024 };
"""


def run_app(body: str, lang: str = "es", **globals_):
    pre = "".join(f"globalThis.{k} = {json.dumps(v)};\n" for k, v in globals_.items())
    return run(pre + APP + body, lang)


def saved(seen=None, home=None, welcome=True):
    out = {"spainciv.vuelta": json.dumps({"v": 1, "at": "2025-11-12", "seen": seen or {"embalses": "2025-11-11",
                                                                                       "avisos": "2026-10-01", "padron": 2024},
                                          "home": home})}
    if welcome:
        out["spainciv.welcome"] = "1"
    return out


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class ExtensionTest(unittest.TestCase):
    def test_blocked_storage_gives_no_card_and_no_help_action(self):
        got = run_app("await go(); out({ card: !!card(), actions: log.actions.length, loads: log.loads });", BLOCKED=True)
        self.assertEqual(got, {"card": False, "actions": 0, "loads": []})

    def test_a_first_visit_writes_the_baseline_and_opens_nothing(self):
        got = run_app("""await go(); const first = { card: !!card(), stored: stored(), loads: [...log.loads], actions: log.actions.length };
            log.actions[0].onClick(); await settle(); out({ ...first, help: card().innerHTML });""")
        self.assertFalse(got["card"])
        self.assertIn("La próxima vez que vuelvas, aquí verás qué ha cambiado", got["help"])  # not «as you saw them today»
        self.assertNotIn("siguen como los viste", got["help"])
        self.assertEqual(got["stored"]["seen"], json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"])
        self.assertIsNone(got["stored"]["home"])
        self.assertEqual((got["loads"], got["actions"]), (["vuelta"], 1))

    def test_a_link_with_state_neither_opens_nor_writes_and_welcome_comes_first(self):
        link = run_app("await go('#lens=density&at=700,400,1.2'); out({ card: !!card(), stored: stored(), loads: log.loads });", SAVED=saved())
        self.assertEqual((link["card"], link["stored"]["at"], link["loads"]), (False, "2025-11-12", []))
        # the camera alone, as a reloaded or restored tab carries it after any pan: a plain visit
        camera = run_app("await go('#at=700,400,1.2'); out({ card: !!card() });", SAVED=saved())
        self.assertTrue(camera["card"])
        welcome = run_app("await go(); out({ card: !!card(), stored: stored(), loads: log.loads });", SAVED=saved(welcome=False))
        self.assertEqual((welcome["card"], welcome["stored"]["at"], welcome["loads"]), (False, "2025-11-12", []))

    def test_nothing_moved_rewrites_the_date_and_opens_nothing(self):
        vintages = json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"]
        got = run_app("await go(); out({ card: !!card(), stored: stored() });", SAVED=saved(seen=vintages))
        self.assertFalse(got["card"])
        self.assertNotEqual(got["stored"]["at"], "2025-11-12")

    def test_the_card_its_lines_the_pick_the_close_and_the_help_action(self):
        got = run_app("""
            await go();
            const opened = { html: card().innerHTML, loads: [...log.loads] };
            // a map click outside the mode is not the card's
            const outside = app.emit('mapclick', { cell: cellOf('16078') });
            await clickCard('data-go', '0');
            const line = { hash: location.hash, fits: log.fits.length, mark: state.highlight?.cells?.size ?? 0 };
            await clickCard('data-go', '2');
            const spainPadron = { lens: state.lens?.id ?? null, mark: state.highlight?.cells?.size ?? 0 };
            await clickCard('data-pick');
            const mode = app.mode, pickHtml = card().innerHTML;
            const sea = app.emit('mapclick', { cell: world.owner.indexOf(-1) });
            await settle();
            const missHtml = card().innerHTML;
            // A Coruña's hex: its owner, Oleiros, and the main towns in it; the visitor picks from the list
            const coruna = padron.cell[world.counties.findIndex((c) => c.geoid === '15030')];
            app.emit('mapclick', { cell: coruna });
            await settle();
            const choices = { mode: app.mode, html: card().innerHTML, home: stored().home };
            await clickCard('data-home', '15030');
            const listed = { mode: app.mode, home: stored().home };
            // its banner: the city's municipality, not the hex under the label
            await clickCard('data-pick');
            const banner = app.emit('mapclick', { cell: world.county.indexOf(world.counties.findIndex((c) => c.geoid === '15058')), city: { id: '15030', cell: coruna } });
            await settle();
            const byBanner = stored().home;
            // a name typed in the card
            await clickCard('data-pick');
            card().on[1]({ target: { value: 'cuenca', hasAttribute: (a) => a === 'data-search' } });
            const results = card().querySelector('[data-results]').innerHTML;
            await clickCard('data-home', '16078');
            const picked = { mode: app.mode, home: stored().home, seen: stored().seen, html: card().innerHTML };
            await clickCard('data-close');
            const closed = { card: !!card(), stored: stored() };
            log.actions[0].onClick();
            await settle();
            const again = card().innerHTML;
            const esc = app.emit('escape', {});
            out({ opened, outside, line, padron: spainPadron, mode, pickHtml, sea, missHtml, choices, listed, banner, byBanner, results,
                  picked, closed, again, esc, after: !!card(), label: log.actions[0].label });
        """, SAVED=saved())
        o = got["opened"]
        self.assertIn("los embalses de la España peninsular", o["html"])  # no place yet
        self.assertIn("Elegir municipio", o["html"])
        self.assertNotIn("vuelta_padron", o["loads"])  # no place: Spain's Padrón is in vuelta.json
        self.assertFalse(got["outside"])
        self.assertEqual(got["line"]["hash"], "#lens=embalses&semana=2026-11-24")
        self.assertEqual(got["line"]["fits"], 1)
        self.assertGreater(got["line"]["mark"], 1000)  # every basin of the peninsula
        self.assertEqual(got["padron"], {"lens": "embalses", "mark": 0})  # Spain: no flight, and the lens stays
        self.assertEqual(got["mode"], "vuelta")
        self.assertIn("Toca tu municipio en el mapa o búscalo por su nombre.", got["pickHtml"])
        self.assertIn('data-search', got["pickHtml"])
        self.assertTrue(got["sea"])
        self.assertIn("Ahí no hay ningún municipio", got["missHtml"])
        ch = got["choices"]
        self.assertEqual((ch["mode"], ch["home"]), ("vuelta", None))
        self.assertIn("¿Cuál es el tuyo?", ch["html"])
        self.assertIn('data-home="15058"', ch["html"])
        self.assertIn(">A Coruña<", ch["html"])  # the province is left out when it is the municipality's name
        self.assertEqual(got["listed"], {"mode": None, "home": {"geoid": "15030"}})
        self.assertTrue(got["banner"])
        self.assertEqual(got["byBanner"], {"geoid": "15030"})
        self.assertIn('data-home="16078"', got["results"])
        p = got["picked"]
        self.assertIsNone(p["mode"])
        self.assertEqual(p["home"]["geoid"], "16078")
        self.assertEqual(p["seen"], {"embalses": "2025-11-11", "avisos": "2026-10-01", "padron": 2024})  # same baseline
        self.assertIn("Tu sitio: Cuenca<", p["html"])
        self.assertIn("Serranía de Cuenca", p["html"])
        self.assertIn("Cuenca ganó", p["html"])
        c = got["closed"]
        self.assertFalse(c["card"])
        self.assertEqual(c["stored"]["seen"], json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"])
        self.assertEqual(c["stored"]["home"]["geoid"], "16078")
        self.assertEqual(got["label"], "Ver «Desde tu última visita»")
        self.assertIn("Comparado con los datos que viste el 12 de noviembre de 2025.", got["again"])  # the session's baseline
        self.assertTrue(got["esc"])
        self.assertFalse(got["after"])

    def test_a_card_that_could_not_load_its_data_still_closes(self):
        got = run_app("""
            app.loadData = async (n) => { log.loads.push(n); throw new Error('offline'); };
            console.info = () => {};  // the extension's note of the failed load would go to stdout
            await go();
            log.actions[0].onClick();
            await settle();
            const html = card().innerHTML;
            await clickCard('data-close');
            const afterClose = !!card();
            log.actions[0].onClick();
            await settle();
            const esc = app.emit('escape', {});
            out({ html, afterClose, esc, afterEsc: !!card(), stored: stored(), vtOpen: body.classes.has('vt-open') });
        """, SAVED=saved())
        self.assertIn("No se han podido cargar los datos de la tarjeta.", got["html"])
        self.assertEqual((got["afterClose"], got["esc"], got["afterEsc"], got["vtOpen"]), (False, True, False, False))
        self.assertEqual(got["stored"]["at"], "2025-11-12")  # nothing seen, nothing written

    def test_moved_without_news_writes_the_baseline_and_opens_nothing(self):
        vintages = json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"]
        # only the warnings archive moved, by one day, and the place's zone had no warning that day
        got = run_app("""
            await go();
            const quiet = { card: !!card(), stored: stored() };
            log.actions[0].onClick();
            await settle();
            out({ ...quiet, help: card().innerHTML });
        """, SAVED=saved(seen={**vintages, "avisos": "2026-11-28"}, home={"geoid": "16078"}))
        self.assertFalse(got["card"])
        self.assertEqual(got["stored"]["seen"], vintages)
        self.assertEqual(got["stored"]["home"], {"geoid": "16078"})
        self.assertIn("ningún día en naranja ni en rojo", got["help"])  # the help action still shows the quiet line

    def test_on_a_phone_a_sentence_with_its_own_lens_sheet_steps_aside_until_the_lens_goes(self):
        got = run_app("""
            globalThis.matchMedia = () => ({ matches: true });
            await go();
            await clickCard('data-go', '0');
            const aside = { hidden: card()?.hidden, hash: location.hash, stored: stored(), lens: state.lens?.id, fits: log.fits.length,
                            vtOpen: body.classes.has('vt-open'), esc: app.emit('escape', {}) };
            setLens(null);  // the visitor closes the reservoirs' sheet
            await settle();
            const back = { hidden: card()?.hidden, vtOpen: body.classes.has('vt-open'), html: card().innerHTML, stored: stored() };
            await clickCard('data-go', '1');
            setLens('density');  // leaves the warnings' lens for another one
            await settle();
            const other = { hidden: card()?.hidden };
            await clickCard('data-close');
            out({ aside, back, other, closed: stored() });
        """, SAVED=saved())
        vintages = json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"]
        a = got["aside"]
        self.assertEqual((a["hidden"], a["hash"], a["lens"], a["vtOpen"], a["esc"]),
                         (True, "#lens=embalses&semana=2026-11-24", "embalses", False, False))
        self.assertEqual(a["fits"], 1)  # the flight, once the lens and its sheet are on
        self.assertEqual(a["stored"]["at"], "2025-11-12")  # nothing written while the card is aside
        b = got["back"]
        self.assertEqual((b["hidden"], b["vtOpen"], b["stored"]["at"]), (False, True, "2025-11-12"))
        self.assertIn("AEMET", b["html"])  # the other lines are still there
        self.assertFalse(got["other"]["hidden"])
        self.assertEqual(got["closed"]["seen"], vintages)  # «Seguir» writes the baseline

    def test_no_card_without_the_data(self):
        got = run(DATA.replace("data: ['vuelta', ", "data: [") + BROWSER + """
            let actions = 0;
            const app = { help: { addAction: () => actions++ }, on() {} };
            (await import('./web/js/ext/vuelta/index.js')).install(app);
            out(actions);
        """)
        self.assertEqual(got, 0)


if __name__ == "__main__":
    unittest.main()
