"""Expeditions in the browser: model.js (the URL value, the counter, which card expedition n is, the place it flies to
and the words of each kind of card in Spanish and English, on Spain's data) and index.js on a stand-in for main.js's
app. Run with node; skipped without it, or without the built expediciones.json."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.node_browser import BROWSER

NODE = shutil.which("node")
BUILT = (ROOT / "sites" / "es" / "data" / "expediciones.json").exists()

# Spain's files in `LANG` (the English overlays laid over them for "en"), as the page loads them.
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
setCountry({ country: { ...world.country, lang: LANG, data_lang: 'es', locale: LANG === 'es' ? 'es-ES' : 'en-IE',
                        data: ['expediciones', 'wonders', 'novedades', 'explore'] } }, null);
const deck = read('expediciones');
const lensFile = read('lenses');
const lensById = new Map(lensFile.lenses.map((l) => [l.id, l]));
const raw = { owner: world.owner, county: world.county, counties: world.counties, states: world.states };
const out = (x) => console.log(JSON.stringify(x, (k, v) => (v instanceof Set ? [...v] : v)));
"""

MODEL = DATA + """
const M = await import('./web/js/ext/expedicion/model.js');
const ctx = { lensById, raw, wonders: read('wonders'), novedades: read('novedades').items,
              locale: LANG === 'es' ? 'es-ES' : 'en-IE' };
const pick = (kind, test) => {
  const k = deck.kinds.indexOf(kind), i = deck.piles[kind].findIndex(test);
  return { kind, card: deck.piles[kind][i], n: deck.order.findIndex(([a, b]) => a === k && b === i) + 1 };
};
const store = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) }; };
const blocked = { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } };
"""


def run(script: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", script.replace("__LANG__", json.dumps(lang))],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE and BUILT, "node is not installed or expediciones.json is not built")
class ModelTest(unittest.TestCase):
    def test_hash_counter_and_wrap(self):
        got = run(MODEL + """
            const s = store();
            const before = M.readCounter(s, 'k');
            M.writeCounter(s, 'k', 12);
            const L = deck.order.length;
            out({ hash: ['12', '1', '0', '-3', 'x', '', null, '1.5'].map(M.parseHash), before, after: M.readCounter(s, 'k'),
                  blocked: [M.readCounter(blocked, 'k'), M.writeCounter(blocked, 'k', 3), M.readCounter(null, 'k')],
                  junk: M.readCounter({ getItem: () => '{"n":"x"}' }, 'k'),
                  wrap: JSON.stringify(M.cardFor(deck, 1)) === JSON.stringify({ ...M.cardFor(deck, L + 1), n: 1 }),
                  first: M.cardFor(deck, 1).kind, L,
                  skip: M.nextTurn(deck, 5, (e) => e.n < 7), none: M.nextTurn(deck, 5, () => true) });
        """)
        self.assertEqual(got["hash"], [12, 1, None, None, None, None, None, None])
        self.assertEqual((got["before"], got["after"]), (0, 12))
        self.assertEqual(got["blocked"], [0, False, 0])
        self.assertEqual(got["junk"], 0)
        self.assertTrue(got["wrap"])
        self.assertEqual(got["first"], "lens")
        self.assertEqual((got["skip"], got["none"]), (7, 5))  # a spoiling card is skipped; all spoiling: stay

    def test_places_fly_to_the_card_and_put_on_its_lens(self):
        got = run(MODEL + """
            const lens = pick('lens', (c) => c.id === 'wind_speed.max.es');
            const prov = pick('lens', (c) => c.states);
            const park = pick('wonder', (c) => c.id === 'pn-teide');
            const cat = pick('wonder', (c) => c.id.startsWith('cat-'));
            const nov = pick('novedad', (c) => c.line != null);
            const p = (e) => M.placeOf(ctx, e);
            out({ lens: p(lens), prov: { ...p(prov), cells: p(prov).cells.size, all: M.placeCells(p(prov), raw.owner).length },
                  park: { lens: p(park).lens, n: p(park).cells.size, few: p(park).few }, cat: [p(cat).cells, cat.card.cell, p(cat).lens],
                  nov: { lens: p(nov).lens, any: p(nov).cells.size + p(nov).states.size > 0 } });
        """)
        self.assertEqual(got["lens"]["lens"], "wind_speed")
        self.assertTrue(got["lens"]["few"])
        self.assertEqual(got["prov"]["cells"], 0)
        self.assertGreater(got["prov"]["all"], 20)  # a province's land, for the spoiler test
        self.assertIsNone(got["park"]["lens"])
        self.assertGreater(got["park"]["n"], 1)  # a park rings the land it covers
        self.assertEqual(got["cat"], [[got["cat"][1]], got["cat"][1], None])
        self.assertTrue(got["nov"]["any"])

    def test_words_of_each_kind_in_spanish(self):
        got = run(MODEL + """
            const w = (kind, test) => M.cardText(ctx, pick(kind, test), deck.floor);
            const id = (i) => w('lens', (c) => c.id === i);
            out({ wind: id('wind_speed.max.es'), income: id('income.max.es'), basque: id('income.max.16'),
                  home: id('home.max.08'), wait: id('surgery_wait.min.es'), comarca: id('livestock.max.02'),
                  rioja: id('tourist_homes.max.17'), dens: id('density.max.es'), spend: id('municipal_spending.max.06'),
                  many: w('lens', (c) => c.level === 'hex' && c.cells?.length > 1),
                  whs: w('wonder', (c) => c.id === 'whs-310'), nat: w('wonder', (c) => c.id === 'whs-1133'),
                  park: w('wonder', (c) => c.id === 'pn-teide'),
                  uni: w('wonder', (c) => c.id.startsWith('univ-')), cat: w('wonder', (c) => c.id.startsWith('cat-')),
                  nov: w('novedad', (c) => c.line != null), head: w('novedad', (c) => c.line == null) });
        """)
        floor = ("Solo cuentan los municipios con 1000 habitantes o más (Padrón de 2025): una regla de las expediciones "
                 "para que un pueblo muy pequeño no encabece una tasa.")
        self.assertEqual(got["wind"]["finding"],
                         "Viento: el valor más alto de España está en el hexágono de Pájara (Las Palmas): 10,0 m/s de media a 100 m.")
        self.assertEqual(got["wind"]["spain"], "España: 5,5 m/s de media a 100 m (media de los hexágonos)")
        self.assertEqual(got["wind"]["fine"], ["Esta lente mide cada hexágono; el nombre es el del municipio que ocupa la mayor parte de él."])
        self.assertEqual(got["wind"]["source"]["id"], "wind_speed")
        self.assertEqual(got["income"]["finding"], "Renta por persona: el municipio con el valor más alto de España es Pozuelo de Alarcón "
                                                   "(Madrid): 32.612\u00a0€ (renta neta por persona).")
        self.assertEqual(got["income"]["spain"], "España: 15.954\u00a0€ (media por habitante de los municipios con dato)")
        self.assertEqual(got["income"]["fine"], [floor])
        self.assertRegex(got["basque"]["finding"], r"^Renta por persona: el municipio con el valor más alto del País Vasco es ")
        self.assertEqual(got["home"]["finding"], "Valor tasado de la vivienda: la provincia con el valor más alto de Castilla-La "
                                                 "Mancha es Guadalajara: 1755\u00a0€/m² (valor tasado de la vivienda libre).")
        self.assertEqual(got["home"]["fine"], [])
        self.assertEqual(got["wait"]["finding"], "Espera quirúrgica: la comunidad con el valor más bajo de España es la "
                                                 "Comunidad de Madrid: 50 días.")
        self.assertEqual(got["comarca"]["finding"], "Ganadería: la comarca agraria con el valor más alto de Aragón es La Litera "
                                                    "(Huesca): 143,2 unidades ganaderas (UGT) por km².")
        self.assertIn("de La Rioja es Ezcaray (La Rioja): 52,7 viviendas turísticas", got["rioja"]["finding"])
        self.assertTrue(got["dens"]["finding"].endswith(": 21.220 habitantes / km²."))  # in full, never «21,2 mil»
        self.assertIn("Noja (Cantabria): 5243\u00a0€ (gasto no financiero por habitante).", got["spend"]["finding"])
        self.assertIn("los hexágonos de ", got["many"]["finding"])
        self.assertEqual(got["whs"]["finding"], "Patrimonio Mundial: Cueva de Altamira y arte rupestre paleolítico del norte "
                                                "de España, sitio n.º 310 de la lista de la UNESCO, inscrito por los criterios "
                                                "(i) y (iii), culturales.")
        self.assertEqual(got["whs"]["fine"], ["Wikidata registra 19 elementos de este sitio en España."])
        self.assertTrue(got["nat"]["finding"].endswith("inscrito por el criterio (ix), natural."))
        self.assertEqual(got["whs"]["source"], {"source": "wikidata_es"})
        self.assertEqual(got["park"]["finding"], "Parque Nacional: Parque Nacional del Teide. 5.113.021 visitantes en 2025, "
                                                 "de 15.810.283 en toda la Red.")
        self.assertRegex(got["uni"]["finding"], r"^Universidad: .+, con [\d.]+ estudiantes en el curso 2024-2025\.$")
        self.assertRegex(got["cat"]["finding"], r"^Catedral o concatedral según Wikidata: .+, en .+ \(.+\)\. Una de las 81 del mapa")
        self.assertTrue(got["nov"]["finding"].startswith("Novedad de los datos: "))
        self.assertTrue(got["nov"]["line"].startswith("En el mapa: "))
        self.assertIsNone(got["head"]["line"])
        self.assertTrue(got["head"]["novedad"])

    def test_every_community_has_both_forms_and_no_card_reads_de_without_an_article(self):
        got = run(MODEL + """
            const { t } = await import('./web/js/i18n.js');
            const codes = [...new Set(read('states').map((s) => s.community.code))].sort();
            const findings = deck.piles.lens.map((c) => M.cardText(ctx, { kind: 'lens', card: c }, deck.floor).finding);
            out({ codes, names: codes.map((c) => t(`expedicion.community.${c}`)), of: codes.map((c) => t(`expedicion.of.${c}`)),
                  findings });
        """)
        self.assertEqual(len(got["codes"]), 19)
        for code, name, of in zip(got["codes"], got["names"], got["of"]):
            self.assertNotIn("expedicion.", name + of, code)
        bad = r"\bde (País Vasco|Comunidad|Región|Principado|Comunitat|Illes)\b|Castilla - La Mancha"
        self.assertFalse([f for f in got["findings"] if __import__("re").search(bad, f)])
        self.assertFalse([f for f in got["findings"] if "expedicion." in f or "{" in f])

    def test_words_in_english(self):
        got = run(MODEL + """
            const w = (kind, test) => M.cardText(ctx, pick(kind, test), deck.floor);
            out({ wind: w('lens', (c) => c.id === 'wind_speed.max.es'), income: w('lens', (c) => c.id === 'income.max.es'),
                  wait: w('lens', (c) => c.id === 'surgery_wait.min.es'), park: w('wonder', (c) => c.id === 'pn-teide'),
                  basque: w('lens', (c) => c.id === 'income.max.16'), whs: w('wonder', (c) => c.id === 'whs-310') });
        """, lang="en")
        self.assertEqual(got["wind"]["finding"], "Wind: the highest value in Spain is in the hex of Pájara (Las Palmas): 10.0 m/s mean at 100 m.")
        self.assertEqual(got["wind"]["spain"], "Spain: 5.5 m/s mean at 100 m (mean of the hexes)")
        self.assertEqual(got["income"]["finding"], "Income per person: the municipality with the highest value in Spain is Pozuelo de "
                                                   "Alarcón (Madrid): €32,612 (net income per person).")
        self.assertEqual(got["income"]["fine"], ["Only municipalities with 1,000 residents or more count (2025 Padrón), a "
                                                 "rule of this feature so a tiny village cannot top a rate."])
        self.assertIn("in the Basque Country is ", got["basque"]["finding"])
        self.assertEqual(got["wait"]["finding"], "Surgery wait: the autonomous community with the lowest value in Spain is "
                                                 "the Community of Madrid: 50 days.")
        self.assertEqual(got["park"]["finding"], "National Park: Parque Nacional del Teide. 5,113,021 visitors in 2025, "
                                                 "of 15,810,283 across the whole network.")
        self.assertEqual(got["whs"]["fine"], ["Wikidata lists 19 items of this site in Spain."])


# index.js on a stand-in app: the real emitter and hash state of app/api.js, a top bar and a lens dock of plain objects,
# a card that records its HTML, and app.fitBounds, setLens and setHighlight recorded.
APP = DATA + BROWSER + """
const mem = new Map(globalThis.SAVED ? [['spainciv.expedicion', globalThis.SAVED]] : []);
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: globalThis.BLOCKED
  ? { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } }
  : { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)) } });
const el = (tag) => { const e = node(); e.tag = tag; e.kids = []; e.removed = false; e.remove = () => (e.removed = true);
  e.insertBefore = (k) => e.kids.unshift(k); e.appendChild = (k) => (e.kids.push(k), k); e.getBoundingClientRect = () => ({ width: 320, height: 200, top: 400 }); return e; };
const body = el('body'), lensDock = el('div');
Object.assign(globalThis.document, { body, head: el('head'), createElement: el, getElementById: (id) => (id === 'lens-dock' ? lensDock : null) });
globalThis.matchMedia = () => ({ matches: false });
const { createEmitter, createHashState } = await import('./web/js/app/api.js');
const state = { lens: null, highlight: null };
const app = createEmitter();
const log = { lens: [], fits: [], reveals: [], toasts: [], remember: [] };
let top = null;
function setLens(ref) {
  const lens = ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref;
  if (lens === state.lens) return;
  state.lens = lens;
  log.lens.push(lens?.id ?? null);
  url.schedule();
}
const url = createHashState({ knows: (id) => lensById.has(id), read: () => ({ lens: state.lens?.id || null, at: globalThis.AT ?? null }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); } });
const SPOIL = globalThis.SPOIL;
Object.assign(app, {
  lensById, state, setLens: (ref, o = {}) => { log.remember.push(o.remember !== false); setLens(ref); }, w: { raw }, data: { lenses: lensFile, sources: read('sources'), states: read('states') },
  hash: { register: url.register, update: url.schedule, value: url.value },
  setHighlight(h) { state.highlight = h; }, highlightBounds: (m) => (m ? { x0: 0, y0: 0, x1: 1, y1: 1 } : null),
  fitBounds(x0, y0, x1, y1, o) { log.fits.push(o); }, cam: { scale: 1, w: 1440, h: 900 }, visibleArea: () => ({ x0: 0, y0: 40, x1: 1440, y1: 900 }),
  loadData: async (n) => (app.data[n] = read(n)),
  game: SPOIL ? { spoils: (cells) => cells.some((c) => SPOIL.includes(c)) } : undefined,
  ui: { addTopButton: (o) => (top = Object.assign(el('button'), { opts: o })), toast: (m) => log.toasts.push(m),
        mapToggles: () => [{ id: 'explore', on: false }] },
});
app.on('reveal', (e) => log.reveals.push(e.cell));
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { for (let k = 0; k < 4; k++) await tick(); url.flush(); };
const go = async (hash = '') => { location.hash = hash; stack[at] = hash; url.applyCurrent(true);
  (await import('./web/js/ext/expedicion/index.js')).install(app); url.settle(); await settle(); };
const card = () => body.kids.find((k) => !k.removed && k.className === 'panel xp-card') ?? null;
const press = async () => { top.opts.onClick(); await settle(); };
const clickCard = async (attr, value = '') => { card().on[0]({ target: { closest: () => ({ hasAttribute: (a) => a === attr,
  getAttribute: (a) => (a === attr ? value : null) }) } }); await settle(); };
const entry = (n) => { const [k, i] = deck.order[(n - 1) % deck.order.length]; return { kind: deck.kinds[k], card: deck.piles[deck.kinds[k]][i] }; };
"""


def run_app(body: str, lang: str = "es", **globals_):
    pre = "".join(f"globalThis.{k} = {json.dumps(v)};\n" for k, v in globals_.items())
    return run(pre + APP + body, lang)


@unittest.skipUnless(NODE and BUILT, "node is not installed or expediciones.json is not built")
class ExtensionTest(unittest.TestCase):
    def test_no_button_without_the_data(self):
        got = run(DATA.replace("data: ['expediciones', ", "data: [") + BROWSER + """
            let made = 0;
            const app = { ui: { addTopButton: () => made++ } };
            (await import('./web/js/ext/expedicion/index.js')).install(app);
            out({ made });
        """)
        self.assertEqual(got["made"], 0)

    def test_a_click_sends_the_next_expedition_and_the_next_click_moves_on(self):
        got = run_app("""
            await go();
            const label = top.innerHTML, dock = lensDock.kids.length;
            await press();
            const one = { html: card().innerHTML, hash: location.hash, saved: mem.get('spainciv.expedicion'), lens: [...log.lens],
                          fits: log.fits.length, hl: !!state.highlight, label: top.innerHTML };
            await new Promise((r) => setTimeout(r, 1700));      // no camera event: the fallback reveals
            const reveals = [...log.reveals];
            await clickCard('data-next');
            app.emit('camera', { moving: true });
            app.emit('camera', { moving: false });              // the flight landed
            out({ label, dock, one, reveals, two: { hash: location.hash, saved: mem.get('spainciv.expedicion'), reveals: log.reveals,
                  kinds: [entry(1).kind, entry(2).kind], lens1: entry(1).card.lens ?? null, cells: [entry(1).card.cell, entry(2).card.cell], lens: log.lens } });
        """)
        self.assertIn("Expedición 1", got["label"])
        self.assertEqual(got["dock"], 1)  # the phone copy in the lens dock
        self.assertIn("Expedición 1", got["one"]["html"])
        self.assertIn("Otra expedición", got["one"]["html"])
        self.assertIn("Con «España por descubrir» encendido", got["one"]["html"])  # the fog toggle is off
        self.assertIn("expedicion=1", got["one"]["hash"])
        self.assertEqual(json.loads(got["one"]["saved"]), {"n": 1})
        self.assertEqual(got["one"]["fits"], 1)
        self.assertTrue(got["one"]["hl"])
        self.assertIn("Expedición 2", got["one"]["label"])
        self.assertEqual(got["one"]["lens"][:1], [got["two"]["lens1"]] if got["two"]["kinds"][0] == "lens" else [])
        self.assertEqual(got["reveals"], [got["two"]["cells"][0]])
        self.assertIn("expedicion=2", got["two"]["hash"])
        self.assertEqual(json.loads(got["two"]["saved"]), {"n": 2})
        self.assertEqual(got["two"]["reveals"], got["two"]["cells"])
        if got["two"]["kinds"] == ["lens", "wonder"]:
            self.assertEqual(got["two"]["lens"][-1], None)  # the lens card 1 put on came off

    def test_a_link_opens_its_card_without_touching_the_counter_and_esc_closes(self):
        got = run_app("""
            await go('#expedicion=12');
            const html = card()?.innerHTML ?? '', saved = mem.get('spainciv.expedicion'), label = top.innerHTML;
            const consumed = app.emit('escape', {});
            await settle();
            out({ html, saved, label, consumed, open: !!card(), hash: location.hash });
        """, SAVED=json.dumps({"n": 40}))
        self.assertIn("Expedición 12", got["html"])
        self.assertEqual(json.loads(got["saved"]), {"n": 40})
        self.assertIn("Expedición 41", got["label"])
        self.assertTrue(got["consumed"])
        self.assertFalse(got["open"])
        self.assertNotIn("expedicion", got["hash"])

    def test_a_spoiling_card_is_skipped_by_the_button_and_a_link_shows_the_note(self):
        got = run_app("""
            const cellOf = (n) => { const e = entry(n); return e.card.cells?.[0] ?? e.card.cell; };
            await go();
            out({ c1: cellOf(1) });
        """)
        spoil = [got["c1"]]
        got = run_app("""
            await go();
            await press();
            const after = mem.get('spainciv.expedicion');
            const html = card().innerHTML;
            location.hash = '#expedicion=1'; listeners.hashchange.forEach((f) => f()); await settle();
            out({ after, html, link: card().innerHTML, fits: log.fits.length });
        """, SPOIL=spoil)
        self.assertEqual(json.loads(got["after"]), {"n": 2})  # card 1 would give today's hex away
        self.assertIn("Expedición 2", got["html"])
        self.assertIn("pasa cerca del hexágono de hoy del juego", got["link"])
        self.assertEqual(got["fits"], 1)  # the note does not fly

    def test_a_double_click_sends_one_expedition_and_the_fog_line_shows_once(self):
        got = run_app("""
            await go();
            top.opts.onClick(); top.opts.onClick();          // before the deck has loaded
            await settle();
            const one = { html: card().innerHTML, saved: mem.get('spainciv.expedicion') };
            await press();
            out({ one, two: card().innerHTML, remember: log.remember, kinds: [entry(1).kind, entry(2).kind] });
        """)
        self.assertEqual(json.loads(got["one"]["saved"]), {"n": 1})
        self.assertIn("Expedición 1", got["one"]["html"])
        self.assertIn("Con «España por descubrir» encendido", got["one"]["html"])
        self.assertIn("Expedición 2", got["two"])
        self.assertNotIn("Con «España por descubrir» encendido", got["two"])  # once a page
        self.assertTrue(got["remember"])
        self.assertNotIn(True, got["remember"])  # an expedition's lens never takes a quick-lens slot

    def test_open_in_novedades_keeps_the_camera(self):
        got = run_app("""
            const k = deck.kinds.indexOf('novedad');
            const n = deck.order.findIndex(([a]) => a === k) + 1;
            await go(`#at=802,256,2.79&expedicion=${n}`);
            const id = entry(n).card.id, html = card().innerHTML;
            await clickCard('data-open', id);
            out({ id, html, hash: location.hash });
        """, AT=[802, 256, 2.79])  # the camera, which main.js keeps in the hash
        self.assertIn(f'data-open="{got["id"]}"', got["html"])
        self.assertIn("at=802,256,2.79", got["hash"])
        self.assertIn(f"novedades={got['id']}", got["hash"])

    def test_without_storage_the_counter_lasts_the_page(self):
        got = run_app("""
            await go();
            await press(); await press();
            out({ html: card().innerHTML, label: top.innerHTML });
        """, BLOCKED=True)
        self.assertIn("Expedición 2", got["html"])
        self.assertIn("Expedición 3", got["label"])


if __name__ == "__main__":
    unittest.main()
