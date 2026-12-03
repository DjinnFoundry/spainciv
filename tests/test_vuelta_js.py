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
const place = (geoid) => ({ cell: cellOf(geoid), geoid });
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
                                                                                "padron": 2024}, "home": {"cell": 5, "geoid": "45168"}})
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
              welcomeNotSeen: open(store({ 'spainciv.vuelta': record() })),
              noWelcomeCard: open(store({ 'spainciv.vuelta': record() }), '', false),
              nothing: open(seenWelcome({ 'spainciv.vuelta': record(doc.vintages) })),
              blocked: open(blocked),
              next: M.nextVisit({ home: { cell: 1, geoid: 'x' } }, doc, '2026-12-03'),
              moves: M.moved(doc.vintages, { embalses: doc.vintages.embalses, avisos: '2026-11-01' }),
            });
        """)
        self.assertEqual({k: v for k, v in got.items() if k not in ("next", "moves")},
                         {"first": False, "moved": True, "link": False, "langOnly": True, "welcomeNotSeen": False,
                          "noWelcomeCard": True, "nothing": False, "blocked": False})
        self.assertEqual(got["next"], {"v": 1, "at": "2026-12-03", "seen": json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"],
                                       "home": {"cell": 1, "geoid": "x"}})
        self.assertEqual(got["moves"], {"embalses": False, "avisos": True, "padron": False})  # a kind the record lacks has not moved


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class PlaceTest(unittest.TestCase):
    def test_the_stored_geoid_is_checked_and_a_tap_off_land_picks_nothing(self):
        got = model("""
            const toledo = place('45168');
            out({ home: M.homeOf(raw, toledo), stale: M.homeOf(raw, { ...toledo, geoid: '45001' }), off: M.homeOf(raw, { cell: -1, geoid: '45168' }),
                  big: M.homeOf(raw, { cell: 1e9, geoid: '45168' }), at: M.homeAt(raw, toledo.cell), sea: M.homeAt(raw, world.owner.indexOf(-1)),
                  basin: embalses.basins[M.basinOf(embalses, toledo.cell)].name, canarias: M.basinOf(embalses, cellOf('35016')),
                  zone: avisos.zones[M.zoneOf(avisos, toledo.cell)].name });
        """)
        self.assertEqual((got["home"]["name"], got["home"]["province"], got["home"]["geoid"]), ("Toledo", "Toledo", "45168"))
        self.assertEqual((got["stale"], got["off"], got["big"], got["sea"]), (None, None, None, None))
        self.assertEqual(got["at"]["geoid"], "45168")
        self.assertEqual((got["basin"], got["canarias"], got["zone"]), ("Tajo", -1, "Valle del Tajo"))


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
            const T = M.homeOf(raw, place('45168')), C = M.homeOf(raw, place('35016'));
            const latest = embalses.dates.at(-1);
            // a made-up series: one basin of 100 hm³, 50 then 50.04 (rounds to zero), 53 (up) and 47 (down)
            const fake = (v) => ({ ...embalses, dates: ['2026-11-17', '2026-11-24'], provisional: false,
              basins: [{ name: 'Tajo', cells: [T.cell], actual: [50, v], capacity: [100, 100] }] });
            const sign = (v) => one({ home: T, embalses: fake(v), seen: { ...OLD, embalses: '2026-11-17' } }).text;
            out({ tajo: one({ home: T }), canarias: one({ home: C }), none: one({}),
                  same: sign(50.04), up: sign(53), down: sign(47) });
        """)
        t = got["tajo"]
        self.assertEqual(t["text"], "Mientras no mirabas, los embalses de tu cuenca, Tajo, han subido casi dos puntos.")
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
            const T = M.homeOf(raw, place('45168')), cuenca = M.homeOf(raw, place('16078'));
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

    def test_a_hex_without_a_land_zone_falls_back_to_spain(self):
        got = model("""
            const T = M.homeOf(raw, place('45168'));
            const noZone = { ...avisos, zones: avisos.zones.map((z) => ({ ...z, cells: z.cells.filter((c) => c !== T.cell) })) };
            const l = M.lines(ctx({ home: T, avisos: noZone })).lines.find((l) => l.kind === 'avisos');
            out([l.text, l.ficha, l.go.cells.length]);
        """)
        self.assertTrue(got[0].startswith("AEMET puso alguna zona de España"))
        self.assertIn("Toledo no está en ninguna zona de tierra de los avisos: la línea habla de toda España.", got[1])
        self.assertEqual(got[2], 0)


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta.json is not built")
class PadronTest(unittest.TestCase):
    def test_gain_loss_same_and_the_fallbacks(self):
        got = model("""
            const one = (over) => M.lines(ctx(over)).lines.find((l) => l.kind === 'padron');
            const T = M.homeOf(raw, place('45168'));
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
        self.assertEqual(g["go"]["lens"], "density")  # the lens of novedades.json's padron item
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

    def test_a_stale_stored_place_drops_out(self):
        got = model("""
            const s = store({ 'spainciv.vuelta': record(OLD, { cell: cellOf('45168'), geoid: '16078' }) });
            out(M.homeOf(raw, M.readVisit(s, 'spainciv').visit.home));
        """)
        self.assertIsNone(got)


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
            out(texts(ctx({ home: M.homeOf(raw, place('45168')) })));
        """, lang="en")
        self.assertEqual(got, ["While you were away, the reservoirs of your basin, Tajo, rose almost two points.",
                               "AEMET put your zone, Valle del Tajo, in orange or red on two days.",
                               "The Padrón of 2025 is out: Toledo gained almost 700 residents in a year."])


def sentences(lang: str) -> list[str]:
    """Every sentence the card can write in `lang`: each kind, sign and fallback, on Spain's files and on made-up
    series (tests/test_web_copy.py holds them to the web's game-text rules)."""
    return model("""
        const T = M.homeOf(raw, place('45168')), C = M.homeOf(raw, place('35016')), Cu = M.homeOf(raw, place('16078'));
        const all = [];
        const add = (over) => all.push(...texts(ctx(over)));
        for (const home of [null, T, C, Cu]) for (const avisosSeen of ['2026-10-01', '2026-11-28', '2024-01-01']) add({ home, seen: { ...OLD, avisos: avisosSeen } });
        const fake = (v) => ({ ...embalses, dates: ['2026-11-17', '2026-11-24'], basins: [{ name: 'Tajo', cells: [T.cell], actual: [50, v], capacity: [100, 100] }] });
        for (const v of [50, 50.4, 51, 53, 62.5, 49.6, 49, 47, 20]) for (const home of [null, T]) add({ home, embalses: fake(v), seen: { ...OLD, embalses: '2026-11-17' } });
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
const card = () => body.kids.find((k) => !k.removed && k.className === 'panel vt-card') ?? null;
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
        got = run_app("await go(); out({ card: !!card(), stored: stored(), loads: log.loads, actions: log.actions.length });")
        self.assertFalse(got["card"])
        self.assertEqual(got["stored"]["seen"], json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"])
        self.assertIsNone(got["stored"]["home"])
        self.assertEqual((got["loads"], got["actions"]), (["vuelta"], 1))

    def test_a_link_with_state_neither_opens_nor_writes_and_welcome_comes_first(self):
        link = run_app("await go('#lens=density'); out({ card: !!card(), stored: stored(), loads: log.loads });", SAVED=saved())
        self.assertEqual((link["card"], link["stored"]["at"], link["loads"]), (False, "2025-11-12", []))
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
            const taken = app.emit('mapclick', { cell: cellOf('16078') });
            await settle();
            const picked = { mode: app.mode, home: stored().home, seen: stored().seen, html: card().innerHTML };
            await clickCard('data-close');
            const closed = { card: !!card(), stored: stored() };
            log.actions[0].onClick();
            await settle();
            const again = card().innerHTML;
            const esc = app.emit('escape', {});
            out({ opened, outside, line, padron: spainPadron, mode, pickHtml, sea, missHtml, taken, picked, closed, again, esc, after: !!card(),
                  label: log.actions[0].label });
        """, SAVED=saved())
        o = got["opened"]
        self.assertIn("los embalses de la España peninsular", o["html"])  # no place yet
        self.assertIn("Elegir en el mapa", o["html"])
        self.assertNotIn("vuelta_padron", o["loads"])  # no place: Spain's Padrón is in vuelta.json
        self.assertFalse(got["outside"])
        self.assertEqual(got["line"]["hash"], "#lens=embalses&semana=2026-11-24")
        self.assertEqual(got["line"]["fits"], 1)
        self.assertGreater(got["line"]["mark"], 1000)  # every basin of the peninsula
        self.assertEqual(got["padron"], {"lens": "density", "mark": 0})  # Spain: the lens, no flight
        self.assertEqual(got["mode"], "vuelta")
        self.assertIn("Toca tu municipio en el mapa.", got["pickHtml"])
        self.assertTrue(got["sea"])
        self.assertIn("Ahí no hay ningún municipio", got["missHtml"])
        self.assertTrue(got["taken"])
        p = got["picked"]
        self.assertIsNone(p["mode"])
        self.assertEqual(p["home"]["geoid"], "16078")
        self.assertEqual(p["seen"], {"embalses": "2025-11-11", "avisos": "2026-10-01", "padron": 2024})  # same baseline
        self.assertIn("Tu sitio: Cuenca (Cuenca)", p["html"])
        self.assertIn("Serranía de Cuenca", p["html"])
        self.assertIn("Cuenca ganó", p["html"])
        c = got["closed"]
        self.assertFalse(c["card"])
        self.assertEqual(c["stored"]["seen"], json.loads((ROOT / "sites/es/data/vuelta.json").read_text())["vintages"])
        self.assertEqual(c["stored"]["home"]["geoid"], "16078")
        self.assertEqual(got["label"], "Ver «Desde tu última visita»")
        self.assertIn("siguen como los viste el", got["again"])
        self.assertTrue(got["esc"])
        self.assertFalse(got["after"])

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
