"""The road traffic lenses in the browser: the rules of web/js/ext/traffic/model.js, the layers of
web/js/ext/traffic/index.js and the roads layer they hide (web/js/ext/layers/layers.js). Run with node; skipped
without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests import js_app
from tests.node_browser import BROWSER

NODE = shutil.which("node")


def run(body: str, lang: str = "es"):
    locale = {"es": "es-ES", "en": "en-IE"}[lang]
    prelude = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{locale}', data: ['traffic'] }} }}, null);
        const M = await import('./web/js/ext/traffic/model.js');
        const out = (x) => console.log(JSON.stringify(x));
        const DOC = {json.dumps(DOC)};
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


# A traffic.json in small: cells 0–3 in a row; Ceuta's uncounted stretch in cell 3; a Navarra stretch in cell 2, which
# is also a cell of the provinces with no state roads (out_cells), as Álava's hexes the A-1 of Burgos crosses. The A-7
# stretch 0 is MA-49-2 of the Ministry's layer, odd_heavy between stretches 7 and 8; Navarra's AP-15 (9) carries more
# heavy vehicles than any state road.
DOC = {
    "provinces": ["Barcelona", "Ceuta", "Madrid", "Málaga", "Navarra"],
    "segments": [
        ["A-7", 3, 966.7, 968.5, 1.8, 59656, 29823, "MA-49-2", 2, 0],
        ["M-50", 2, 0, 2.5, 2.5, 129870, 36360, "M-60-0", 0, 0],
        ["N-1", 2, 12.4, 13, 0.6, 4000, 400, "M-10-3", 3, 0],
        ["N-352", 1, 1.5, 3, 1.5, None, None, "CE-341-0", 0, 0],
        ["A-15", 4, 24, 26, 1.886, 16627, 966, "ETD-108", 1, 1],
        ["AP-7", 0, 120, 130, 10.0, 90000, 29854, "B-12-4", 4, 0],
        ["M-50", 2, 10, 12, 2.0, 60000, 9000, "M-61-1", 1, 0],
        ["A-7", 3, 961.1, 966.7, 5.6, 35905, 3325, "MA-303-2", 2, 0],
        ["A-7", 3, 970.45, 973.7, 3.25, 78416, 3404, "MA-48-2", 2, 0],
        ["AP-15", 4, 0, 5, 5.0, 60000, 40000, "NA-1", 0, 1],
    ],
    "odd_heavy": [[0, 7, 8]],
    "links": [[0, 1, 1, 1], [1, 2, 0, 1], [2, 3, 3, 3]],
    "cells": [[1], [1, 0, 2], [4, 0], [3], None],
    "out_cells": [2, 4],
    "lenses": {"road_traffic": {"values": [129870, 129870, 59656, None, None], "out_label": "País Vasco, Baleares y Canarias"},
               "road_trucks": {"values": [36360, 36360, 29823, None, None], "out_label": "País Vasco, Baleares y Canarias"}},
    "totals": {"network_km": 26524.524, "km": 26523.7, "veh_km": 1.409e11, "heavy_veh_km": 2.04e10, "segments": 7259},
    "vintage": "Traffic Map 2024 (Ministry of Transport) and Navarre's 2024 counts", "year": 2024,
}


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_bands_and_widths(self):
        got = run("""
            out({ total: [1, 5000, 5001, 20000, 20001, 50000, 50001, null].map((v) => M.band(v, 'road_traffic')),
                  heavy: [1000, 1001, 3000, 3001, 8000, 8001].map((v) => M.band(v, 'road_trucks')),
                  wider: [0, 1, 2, 3].map((b) => M.lineWidth(b, 8)).every((w, k, a) => !k || w > a[k - 1]),
                  zoom: M.lineWidth(3, 30) > M.lineWidth(3, 4),
                  lines: M.lineClasses(DOC, 'road_traffic'), trucks: M.lineClasses(DOC, 'road_trucks') });
        """)
        self.assertEqual(got["total"], [0, 0, 1, 1, 2, 2, 3, "n"])
        self.assertEqual(got["heavy"], [0, 1, 1, 2, 2, 3])
        self.assertTrue(got["wider"])
        self.assertTrue(got["zoom"])
        self.assertEqual(got["lines"], [[0, 1, 3], [1, 2, 3], [2, 3, "n"]])
        self.assertEqual(got["trucks"], [[0, 1, 3], [1, 2, 3], [2, 3, "n"]])

    def test_stretch_texts(self):
        got = run("out([0, 3, 4, 5, 2].map((k) => M.segText(DOC, k)));")
        # an odd_heavy stretch: the number as the source gives it, with its neighbours' shares
        self.assertEqual(got[0], "A-7 (Málaga, pk 966,7–968,5): 59.656 vehículos al día, 50\u00a0% pesados (así lo da la "
                                 "fuente, frente al 9\u00a0% y el 4\u00a0% de las estaciones vecinas) · estación secundaria "
                                 "(12 días de aforo al año)")
        self.assertEqual(got[1], "N-352 (Ceuta, pk 1,5–3): sin aforo en 2024")
        self.assertEqual(got[2], "A-15 (Navarra, pk 24–26): 16.627 vehículos al día, 6\u00a0% pesados · estación primaria "
                                 "de Navarra")
        self.assertEqual(got[3], "AP-7 (Barcelona, pk 120–130): 90.000 vehículos al día, 33\u00a0% pesados · estación "
                                 "virtual de peaje (datos diarios de la concesionaria)")
        self.assertEqual(got[4], "N-1 (Madrid, pk 12,4–13): 4000 vehículos al día, 10\u00a0% pesados · estación de "
                                 "cobertura (2 días de aforo al año; pesados estimados con la composición de una estación "
                                 "fija afín)")
        en = run("out([0, 4, 2, 5].map((k) => M.segText(DOC, k)));", "en")
        self.assertEqual(en[0], "A-7 (Málaga, km 966.7–968.5): 59,656 vehicles a day, 50% heavy (as the source gives it, "
                                "against 9% and 4% at the neighbouring stations) · secondary station (12 days of counting "
                                "a year)")
        self.assertEqual(en[1], "A-15 (Navarra, km 24–26): 16,627 vehicles a day, 6% heavy · primary station of Navarre")
        self.assertEqual(en[2], "N-1 (Madrid, km 12.4–13): 4,000 vehicles a day, 10% heavy · coverage station (2 days of "
                                "counting a year; heavy share borrowed from a similar fixed station)")
        self.assertEqual(en[3], "AP-7 (Barcelona, km 120–130): 90,000 vehicles a day, 33% heavy · virtual toll station "
                                "(the concession company's daily figures)")

    def test_hex_tips_busiest_first_four_at_most(self):
        got = run("""
            const doc = { ...DOC, cells: [[0, 1, 2, 4, 5, 6], ...DOC.cells.slice(1)] };
            out({ many: M.cellTip(doc, 0, 'road_traffic'), trucks: M.cellTip(DOC, 1, 'road_trucks').map((s) => s.split(' (')[0]),
                  none: M.cellTip(DOC, 3, 'road_traffic'), out: M.cellTip(DOC, 4, 'road_traffic'), empty: M.cellTip(DOC, 9, 'road_traffic'),
                  crossed: M.cellTip(DOC, 2, 'road_traffic').map((s) => s.split(' (')[0]) });
        """)
        self.assertEqual(len(got["many"]), 5)
        self.assertEqual([s.split(" (")[0] for s in got["many"][:4]], ["M-50", "AP-7", "M-50", "A-7"])
        self.assertEqual(got["many"][4], "y 2 tramos más")
        self.assertEqual(got["trucks"], ["M-50", "A-7", "N-1"])  # by heavy vehicles in the trucks lens
        self.assertEqual(got["none"], ["N-352 (Ceuta, pk 1,5–3): sin aforo en 2024"])
        self.assertEqual(got["out"], ["País Vasco, Baleares y Canarias"])
        self.assertEqual(got["empty"], [])
        # a hex of the provinces with no state roads that a neighbouring province's road crosses: both
        self.assertEqual(got["crossed"], ["A-7", "A-15", "País Vasco, Baleares y Canarias"])

    def test_line_tips_match_the_hex_tips(self):
        got = run("""
            const idx = M.linkIndex(DOC);
            const items = [...idx.get(1)];
            out({ items: items.map((it) => [it.a, it.b, it.seg.road_traffic, it.seg.road_trucks]),
                  tip: M.linkTip(DOC, items[0], 'road_traffic'), trucks: M.linkTip(DOC, items[1], 'road_trucks'),
                  none: M.linkTip(DOC, [...idx.get(3)][0], 'road_traffic'), hex: M.cellTip(DOC, 0, 'road_traffic')[0] });
        """)
        self.assertEqual(got["items"], [[0, 1, 1, 1], [1, 2, 0, 1]])
        self.assertEqual(got["tip"], got["hex"])
        self.assertTrue(got["trucks"].startswith("M-50 (Madrid, pk 0–2,5): 129.870 vehículos al día, 28\u00a0% pesados"))
        self.assertEqual(got["none"], "N-352 (Ceuta, pk 1,5–3): sin aforo en 2024")

    def test_line_hits_through_the_shared_helper(self):
        got = run("""
            const { makeGrid } = await import('./web/js/hex.js');
            const grid = makeGrid({ radius: 5, cols: 6, rows: 3 });
            const idx = M.linkIndex(DOC);
            const mid = (a, b) => [(grid.cx(a) + grid.cx(b)) / 2, (grid.cy(a) + grid.cy(b)) / 2];
            const hit = (x, y, metric) => M.hitLink(DOC, idx, grid, x, y, 10, metric);
            out([hit(...mid(0, 1), 'road_traffic')?.a, hit(...mid(2, 3), 'road_trucks')?.b, hit(mid(0, 1)[0], 3, 'road_traffic')]);
        """)
        self.assertEqual(got, [0, 3, None])

    def test_lens_layer_and_advisor_top(self):
        got = run("""
            const lay = M.lensLayer(DOC, 'road_traffic');
            out({ values: lay.values, tip: lay.tip(1).length, top: M.topHeavy(DOC, 3), cells: M.cellsOf(DOC, 0),
                  tot: M.totalsOf(DOC) });
        """)
        self.assertEqual(got["values"], [129870, 129870, 59656, None, None])
        self.assertEqual(got["tip"], 3)
        # one row per road of the state network: its stretch with the most heavy vehicles, not an odd_heavy one (the
        # A-7's MA-49-2), and not Navarra's AP-15 though it has the most
        self.assertEqual([[r["road"], r["prov"], r["heavy"], r["seg"]] for r in got["top"]],
                         [["M-50", "Madrid", 36360, 1], ["AP-7", "Barcelona", 29854, 5], ["A-7", "Málaga", 3404, 8]])
        self.assertAlmostEqual(got["top"][0]["share"], 36360 / 129870)
        self.assertEqual(got["cells"], [1, 2])
        self.assertAlmostEqual(got["tot"]["heavyShare"], 2.04e10 / 1.409e11)


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorTest(unittest.TestCase):
    """The commerce advisor's block (web/js/ext/advisors/views/commerceTraffic.js) on a DOM that keeps its HTML."""

    def mount(self, lang):
        return run("""
            const node = () => ({ innerHTML: '', kids: [], className: '', appendChild(c) { this.kids.push(c); return c; },
                                  insertAdjacentHTML(_, h) { this.innerHTML += h; }, setAttribute() {}, addEventListener() {},
                                  querySelector() { return (this.body ||= node()); } });
            globalThis.document = { createElement: node };
            const { mountTraffic } = await import('./web/js/ext/advisors/views/commerceTraffic.js');
            const el = node();
            const app = { loadData: async () => DOC, w: { grid: { R: 5 } } };
            const sources = await mountTraffic({ app, el, link: { hover() {} } });
            const sec = el.kids[0];
            out({ head: sec.innerHTML, body: sec.body.innerHTML + sec.body.kids.map((k) => k.innerHTML).join('') });
        """, lang)

    def test_the_kicker_is_escaped_once_and_the_tile_has_the_ministrys_km(self):
        got = self.mount("en")
        self.assertIn('<div class="adv-kicker">Traffic Map 2024 (Ministry of Transport) and Navarre&#39;s 2024 counts</div>',
                      got["head"])
        self.assertIn("<h3>Heavy vehicles on the state network</h3>", got["head"])
        self.assertIn("<b title=\"26,525 km\">26,525 km</b>", got["body"])
        self.assertIn("7,259 stretches", got["body"])
        es = self.mount("es")
        self.assertIn("<h3>Vehículos pesados en la red del Estado</h3>", es["head"])
        self.assertIn("26.525 km", es["body"])
        self.assertNotIn("AP-15", es["body"])  # Navarra's network is not the State's


@unittest.skipUnless(NODE, "node is not installed")
class LayersTest(unittest.TestCase):
    INSTALL = """
        const I = await import('./web/js/ext/traffic/index.js');
        const layers = [], lenses = [];
        const after = { id: 'rail_madrid', group: 'g' };
        const app = { lensById: new Map([['rail_madrid', after], ['commuters', { id: 'commuters', group: 'g' }]]),
                      w: { grid: { size: 5, R: 5 } }, addLens(l, o) { lenses.push([l.id, o.after]); this.lensById.set(l.id, l); },
                      on() {}, hash: { value: () => null }, state: { lens: null }, registerStaticLayer: (l) => layers.push(l) };
        I.install(app);
        const byId = Object.fromEntries(layers.map((l) => [l.id, l]));
    """

    def test_lenses_and_the_line_layer(self):
        got = run(self.INSTALL + """
            const { makeLayers } = await import('./web/js/ext/layers/layers.js');
            const model = { net: {}, parks: [], ranges: [], ports: [], airports: [], installations: [], wonders: [], routes: [], w: {}, version: 1 };
            const ml = makeLayers(model, { roads: true, rail: true }, { app });
            const roads = ml.find((l) => l.id === 'roads'), rail = ml.find((l) => l.id === 'rail');
            const seen = [roads.visible()];
            app.state.lens = app.lensById.get('road_traffic');
            seen.push(roads.visible(), rail.visible());
            app.state.lens = app.lensById.get('road_trucks');
            seen.push(roads.visible());
            app.state.lens = { id: 'income' };
            seen.push(roads.visible());
            const L = app.lensById.get('road_traffic');
            out({ lenses, seen, z: byId['traffic-lines'].z, roadsZ: roads.z, click: typeof byId['traffic-lines'].click,
                  hides: [L.hides_layers, app.lensById.get('road_trucks').hides_layers], emoji: [L.emoji, app.lensById.get('road_trucks').emoji],
                  names: [L.name, app.lensById.get('road_trucks').name] });
        """)
        self.assertEqual(got["lenses"], [["road_traffic", "rail_madrid"], ["road_trucks", "road_traffic"]])
        self.assertEqual(got["seen"], [True, False, True, False, True])
        self.assertEqual(got["z"], got["roadsZ"])  # the lens's roads replace the roads layer they hide
        self.assertEqual(got["click"], "function")
        self.assertEqual(got["hides"], [["roads"], ["roads"]])
        self.assertEqual(got["emoji"], ["🚗", "🚚"])
        self.assertEqual(got["names"], ["Tráfico", "Camiones"])

    def test_a_failed_load_is_asked_again_on_the_next_choice(self):
        got = run("""
            const I = await import('./web/js/ext/traffic/index.js');
            let onLens = null, asked = 0, refreshed = 0;
            const app = { lensById: new Map([['commuters', { id: 'commuters', group: 'g' }]]), w: { grid: { size: 5, R: 5 } },
                          addLens(l) { this.lensById.set(l.id, l); }, on(e, f) { if (e === 'lens') onLens = f; },
                          hash: { value: () => null }, state: { lens: null }, registerStaticLayer() {},
                          loadData: async () => (++asked === 1 ? null : DOC), refreshLens() { refreshed++; }, invalidate() {} };
            I.install(app);
            const L = app.lensById.get('road_traffic');
            const tick = () => new Promise((r) => setTimeout(r, 0));
            app.state.lens = L;
            onLens(L);
            await tick();
            const failed = L.description;
            onLens(L);
            await tick();
            const loaded = L.values;
            onLens(L);
            await tick();
            out({ asked, failed, loaded });
        """)
        self.assertEqual(got["asked"], 2)  # once more after the failure, and never again once it worked
        self.assertEqual(got["failed"], "No se han podido cargar los aforos de tráfico.")
        self.assertEqual(got["loaded"], DOC["lenses"]["road_traffic"]["values"])

    def test_after_commuters_without_the_train_lens(self):
        got = run("""
            const I = await import('./web/js/ext/traffic/index.js');
            const lenses = [];
            const app = { lensById: new Map([['commuters', { id: 'commuters', group: 'g' }]]), w: { grid: { size: 5, R: 5 } },
                          addLens(l, o) { lenses.push([l.id, o.after]); this.lensById.set(l.id, l); }, on() {},
                          hash: { value: () => null }, state: { lens: null }, registerStaticLayer() {} };
            I.install(app);
            out(lenses);
        """)
        self.assertEqual(got, [["road_traffic", "commuters"], ["road_trucks", "road_traffic"]])

    def test_a_failed_load_is_asked_again_on_the_next_open(self):
        got = js_app.run(js_app.app_script("traffic", ["traffic"]) + js_app.FLAKY + """
            app.w.grid = { size: world.owner.length, R: 5 };
            app.invalidate = () => {};
            down.add('traffic');
            await go('#lens=road_trucks');
            const lens = app.lensById.get('road_trucks');
            const first = { description: lens.description, values: lens.values.filter((v) => v != null).length };
            down.clear();
            await setLens(null);
            await setLens('road_trucks');
            await settle();
            out({ first, again: lens.values.filter((v) => v != null).length > 0, asked });
        """)
        self.assertEqual(got["first"], {"description": "No se han podido cargar los aforos de tráfico.", "values": 0})
        self.assertTrue(got["again"])
        self.assertEqual(got["asked"], ["traffic", "traffic"])

    def test_not_installed_without_traffic_data(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en', locale: 'en-US', data: ['transit'] } }, null);
            const I = await import('./web/js/ext/traffic/index.js');
            const lenses = [];
            const app = { lensById: new Map([['commuters', { id: 'commuters', group: 'g' }]]), w: { grid: { size: 5, R: 5 } },
                          addLens(l) { lenses.push(l.id); }, on() {}, hash: { value: () => null }, state: { lens: null },
                          registerStaticLayer() { lenses.push('layer'); } };
            I.install(app);
            out(lenses);
        """)
        self.assertEqual(got, [])


# The page as main.js starts it, in small: a URL hash (createHashState, with the history of a browser), the lenses of
# lenses.json, setLens as main.js has it, and the train, traffic and timeline extensions installed in the order of
# ext/index.js. `link(hash)` opens the page on that hash: setLens(null) and the first apply, then the debounced write
# fires before the extensions are in (the cold load of a visible tab), then they install. traffic.json resolves when
# the test says so (`arrive()`).
LINK = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['transit', 'traffic', 'personajes'] } }, null);
""" + BROWSER + """
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const lensById = new Map(read('lenses').lenses.map((l) => [l.id, l]));
const state = { lens: null };
const app = createEmitter();
const modes = createModes(app);
function setLens(lens) {
  const changed = lens !== state.lens;
  state.lens = lens;
  url.schedule();
  if (changed) app.emit('lens', lens);
}
const url = createHashState({
  read: () => ({ lens: state.lens?.id || null }),
  knows: (id) => lensById.has(id),
  apply(p) { const lens = p.lens ? lensById.get(p.lens) || null : null; if (lens !== state.lens) setLens(lens); },
});
let arrive;
const traffic = new Promise((r) => (arrive = () => r(read('traffic'))));
Object.assign(app, {
  registerMode: modes.registerMode, setMode: modes.setMode, lensById, state, setLens,
  hash: { register: url.register, update: url.schedule, value: url.value },
  w: { grid: { size: world.owner.length, R: world.grid.radius }, raw: { owner: world.owner } },
  addLens(lens) { lensById.set(lens.id, lens); }, refreshLens() {}, invalidate() {}, registerStaticLayer() {},
  registerOverlay: () => () => {}, setHighlight() {}, highlightBounds: () => null,
  loadData: async (n) => (n === 'traffic' ? traffic : n === 'personajes' ? read('personajes') : null),
  ui: { dock: () => node(), undock() {} },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
const tick = () => new Promise((r) => setTimeout(r, 0));
async function link(hash) {
  location.hash = hash;
  setLens(null);
  url.applyCurrent(true);
  url.flush();
  const kept = location.hash;
  for (const ext of ['transit', 'traffic', 'timeline']) (await import(`./web/js/ext/${ext}/index.js`)).install(app);
  await tick(); await tick();
  return kept;
}
const out = (x) => console.log(JSON.stringify(x));
"""


def drive(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", LINK + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class LinkTest(unittest.TestCase):
    def test_a_link_to_the_traffic_lens_opens_it_on_a_cold_load(self):
        got = drive("""
            const kept = await link('#lens=road_traffic');
            const installed = state.lens?.id;
            arrive();
            await tick(); await tick();
            url.settle();  // main.js does it on the "extensions" event
            url.flush();
            out({ kept, installed, loaded: state.lens?.id, values: state.lens?.values.some((v) => v != null),
                  hash: location.hash, mode: app.mode });
        """)
        self.assertEqual(got["kept"], "#lens=road_traffic")  # the early write keeps the lens no lens has yet
        self.assertEqual(got["installed"], "road_traffic")
        self.assertEqual(got["loaded"], "road_traffic")
        self.assertTrue(got["values"])
        self.assertEqual(got["hash"], "#lens=road_traffic")
        self.assertIsNone(got["mode"])  # the timeline's panel stays shut

    def test_a_link_to_the_train_lens_too(self):
        got = drive("const kept = await link('#lens=rail_madrid'); url.settle(); url.flush(); "
                    "out({ kept, lens: state.lens?.id, hash: location.hash });")
        self.assertEqual(got, {"kept": "#lens=rail_madrid", "lens": "rail_madrid", "hash": "#lens=rail_madrid"})

    def test_a_lens_no_extension_adds_leaves_the_hash_once_they_are_in(self):
        got = drive("const kept = await link('#lens=nope'); url.settle(); url.flush(); "
                    "out({ kept, lens: state.lens?.id ?? null, hash: location.hash });")
        self.assertEqual(got, {"kept": "#lens=nope", "lens": None, "hash": ""})

    def test_a_core_lens_link_and_a_pick_before_the_extensions(self):
        got = drive("""
            const kept = await link('#lens=income');
            setLens(null);
            url.flush();
            out({ kept, hash: location.hash });
        """)
        self.assertEqual(got, {"kept": "#lens=income", "hash": ""})


if __name__ == "__main__":
    unittest.main()
