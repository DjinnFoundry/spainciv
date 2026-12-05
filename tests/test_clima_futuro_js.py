"""The future climate in the browser: each hex's projected change, its tooltip, Spain's bars, a province's table and the
URL keys (web/js/ext/clima/future.js) on a made-up clima_futuro.json; then the climate panel (web/js/ext/clima/index.js)
on Spain's built files and the stub app of tests/test_lens_panel_js.py. Run with node; skipped without it."""

import json
import shutil
import unittest

from pipeline.countries import COUNTRIES
from tests.test_lens_panel_js import PRELUDE, SPAIN, run

NODE = shutil.which("node")
BUILT = (COUNTRIES["es"].web_data_dir / "clima_futuro.json").exists()

FAKE = """
setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
const F = await import('./web/js/ext/clima/future.js');
const bits = (flags) => Buffer.from(Uint8Array.from({ length: Math.ceil(flags.length / 8) },
  (_, b) => flags.slice(8 * b, 8 * b + 8).reduce((a, f, k) => a | (f ? 1 << k : 0), 0))).toString('base64');
const rows = (f) => Array.from({ length: 13 }, (_, m) => f(m));
// Four land hexes on a map of six, 1, 2, 4 and 5, the file's rows (0 and 3 are sea; A467).
const cells = [1, 2, 4, 5];
const doc = {
  models: 11, scenarios: ['ssp126', 'ssp245', 'ssp370', 'ssp585'],
  horizons: { near_future: '2011-2040', medium_future: '2041-2070', far_future: '2071-2100' },
  vars: { temp: { scale: 10, change: 'abs' }, tmax: { scale: 10, change: 'abs' }, prec: { scale: 100, change: 'rel' },
          frost: { scale: 10, change: 'abs' }, tropical: { scale: 10, change: 'abs' } },
  ref: { temp: rows(() => [221, 150, null, 80]), tmax: rows(() => [300, 200, 100, 90]), prec: rows(() => [210, 100, 50, 30]),
         frost: rows(() => [0, 50, 100, 0]), tropical: rows(() => [100, 0, 0, 0]) },
  domains: { temp: [0, 7], prec: [-40, 40], frost: [-30, 0], tropical: [0, 30] },
  spain: { ssp245_medium_future: { temp: { change: rows((m) => (m === 6 ? 2.6 : m === 12 ? 2.1 : 1 + m / 10)), min: 1.4, max: 2.9 },
                                   prec: { change: rows((m) => (m === 0 ? -20 : 5)), min: -30, max: 4 } } },
  provinces: { '09': { ssp245_medium_future: { temp: { change: 2.1, min: 1.4, max: 2.9 } },
                       ssp585_far_future: { temp: { change: 4.8, min: 3.6, max: 6.1 } } } },
};
const file = { scenario: 'ssp245', period: 'medium_future',
  change: { temp: rows(() => [26, 20, 18, null]), tmax: rows(() => [30, 22, 19, 10]), prec: rows(() => [-10, 5, 0, 0]),
            frost: rows(() => [0, -12, -30, 0]), tropical: rows(() => [140, 0, 0, 0]) },
  range: { temp: { min: [14, 10, 9, null], max: [29, 25, 24, null] }, prec: { min: [-30, -10, -5, 0], max: [5, 20, 4, 0] },
           frost: { min: [0, -20, -40, 0], max: [0, -5, -20, 0] }, tropical: { min: [80, 0, 0, 0], max: [200, 0, 0, 0] } },
  hatch: { temp: rows(() => bits([false, true, false, false])), prec: rows(() => bits([true, true, false, false])),
           frost: rows(() => bits([false, false, false, false])), tropical: rows(() => bits([false, false, false, true])) },
};
const model = F.futureModel(doc, { n: 6, cells });
F.addCombo(model, file);
const pick = { scenario: 'ssp245', period: 'medium_future' };
"""


@unittest.skipUnless(NODE, "node is not installed")
class FutureTest(unittest.TestCase):
    def test_layer_values_and_facts(self):
        got = run("""
            const L = F.futureLayer(model, 'temp', 7, pick), R = F.futureLayer(model, 'prec', 7, pick);
            out({ values: L.values, domain: L.domain, f1: L.facts(1), f0: L.facts(0), hatch: [0, 1, 2, 4].map(L.hatched),
                  rain: R.values, r1: R.facts(1), r4: R.facts(4) });
        """, PRELUDE + FAKE)
        self.assertEqual(got["values"], [None, 2.6, 2, None, 1.8, None])
        self.assertEqual(got["domain"], [0, 7])
        self.assertEqual(got["f1"], {"change": 2.6, "ref": 22.1, "fut": 24.700000000000003, "tmax": 3, "min": 1.4,
                                     "max": 2.9, "hatched": False})
        self.assertIsNone(got["f0"])
        self.assertEqual(got["hatch"], [False, False, True, False])
        self.assertEqual(got["rain"], [None, -10, 5, None, 0, 0])  # whole %
        self.assertAlmostEqual(got["r1"]["ref"], 2.1 * 31)  # July's total in mm: mm a day × 31
        self.assertAlmostEqual(got["r1"]["fut"], 2.1 * 31 * 0.9)  # the reference times (1 + change / 100)
        self.assertTrue(got["r1"]["hatched"])
        self.assertIsNone(got["r4"]["tmax"])

    def test_tooltip_lines(self):
        got = run("""
            const say = (k, p = {}) => k + JSON.stringify(p);
            const fmt = { change: (v) => `c${v}`, model: (v) => `m${v.toFixed(1)}`, tmax: (v) => `t${v}` };
            const L = F.futureLayer(model, 'temp', 7, pick), P = F.futureLayer(model, 'prec', 7, pick);
            out({ temp: F.futureTipLines(L.facts(1), { say, fmt, observed: '23,4 °C', variable: 'temp' }),
                  rain: F.futureTipLines(P.facts(2), { say, fmt, variable: 'prec' }), none: F.futureTipLines(null, { say, fmt }) });
        """, PRELUDE + FAKE)
        self.assertEqual(got["temp"], [
            'clima.futuro.tip.against{"n":11}', 'clima.futuro.tip.models{"ref":"m22.1","fut":"m24.7"}',
            'clima.futuro.tip.tmax{"value":"t3"}', 'clima.futuro.tip.range{"n":11,"min":"c1.4","max":"c2.9"}',
            'clima.futuro.tip.observed{"value":"23,4 °C"}'])
        self.assertEqual(got["rain"][-1], "clima.futuro.tip.hatched{}")  # fewer than 80 % agree on hex 2
        self.assertNotIn("tmax", " ".join(got["rain"]))
        self.assertEqual(got["none"], [])

    def test_signed_values_in_the_lens_format(self):
        got = run("""
            const { formatLensValue } = await import('./web/js/ui/lenses.js');
            const lens = { format: 'float', decimals: 1, signed: true, unit: '°C' };
            out([2.6, -0.4, 0.04, -0.04, 0].map((v) => formatLensValue(lens, v)).concat(
              formatLensValue({ ...lens, decimals: 0, unit: '%' }, -12), formatLensValue({ format: 'float', decimals: 1, unit: '°C' }, -0.4)));
        """, PRELUDE + FAKE)
        self.assertEqual(got, ["+2,6 °C", "−0,4 °C", "0,0 °C", "0,0 °C", "0,0 °C", "−12 %", "-0,4 °C"])

    def test_hash_keys_round_trip_and_sunshine_drops_the_horizon(self):
        got = run("""
            out({ keys: F.hashKeys(pick, 'temp'), back: F.pickFromHash(F.hashKeys(pick, 'temp'), 'temp'),
                  sun: F.pickFromHash({ horizon: '2041-2070', scenario: 'ssp245' }, 'sun'), sunKeys: F.hashKeys(pick, 'sun'),
                  noScen: F.pickFromHash({ horizon: '2071-2100', scenario: null }, 'prec'),
                  bad: F.pickFromHash({ horizon: '2050', scenario: 'ssp245' }, 'temp'), years: F.HORIZON_YEARS,
                  name: F.scenarioName('ssp585') });
        """, PRELUDE + FAKE)
        self.assertEqual(got["keys"], {"horizon": "2041-2070", "scenario": "ssp245"})
        self.assertEqual(got["back"], {"period": "medium_future", "scenario": "ssp245"})
        self.assertIsNone(got["sun"])
        self.assertEqual(got["sunKeys"], {"horizon": None, "scenario": None})
        self.assertEqual(got["noScen"], {"period": "far_future", "scenario": "ssp245"})  # the default, a convention
        self.assertIsNone(got["bad"])
        self.assertEqual(got["name"], "SSP5-8.5")
        if BUILT:
            built = json.loads((COUNTRIES["es"].web_data_dir / "clima_futuro.json").read_text())
            self.assertEqual(got["years"], built["horizons"])  # the labels the horizon row shows before the file loads

    def test_bars_and_the_province_table(self):
        got = run("""
            out({ bars: F.spainBars(model, pick, 'prec'), spain: F.spainChange(model, pick, 'temp'),
                  table: F.provinceTable(model, '09', 'temp'), none: F.provinceTable(model, '99', 'temp') });
        """, PRELUDE + FAKE)
        self.assertEqual(got["bars"][0], 1)  # January's −20 % is the largest change in size
        self.assertEqual(got["bars"][1], 0.25)
        self.assertEqual((got["spain"]["months"][6], got["spain"]["year"], got["spain"]["min"]), (2.6, 2.1, 1.4))
        table = got["table"]
        self.assertEqual([r["years"] for r in table], ["2011-2040", "2041-2070", "2071-2100"])
        self.assertEqual([c["scenario"] for c in table[1]["cells"]], ["ssp126", "ssp245", "ssp370", "ssp585"])
        self.assertEqual(table[1]["cells"][1], {"scenario": "ssp245", "change": 2.1, "min": 1.4, "max": 2.9})
        self.assertEqual(table[2]["cells"][3]["change"], 4.8)
        self.assertIsNone(table[0]["cells"][0]["change"])
        self.assertIsNone(got["none"])


DRIVE = """
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['fiestas', 'clima', 'clima_futuro'] } }, null);
const loads = [];
async function opened(link) {
  const app = spainApp(link);
  const load = app.loadData;
  app.loadData = (n) => { loads.push(n); return load(n); };
  app.invalidated = 0;
  app.invalidate = () => app.invalidated++;
  for (const x of ['fiestas', 'clima']) (await import(`./web/js/ext/${x}/index.js`)).install(app);
  await tick(); app.extensions = []; app.emit('extensions', []);
  for (let k = 0; k < 8; k++) await tick();
  return app;
}
const settle = async () => { for (let k = 0; k < 8; k++) await tick(); };
const keys = (app) => ({ clima_horizonte: app.keys.get('clima_horizonte').get(), escenario: app.keys.get('escenario').get() });
const click = (app, sel, attr, v) => app.dockEl.querySelector(sel).onclick({ target: { closest: () => ({ dataset: { [attr]: v } }) } });
"""


@unittest.skipUnless(NODE and BUILT, "node or the built clima_futuro.json is missing")
class FuturePanelTest(unittest.TestCase):
    def test_a_link_opens_the_projection(self):
        got = run("""
            const app = await opened('#lens=clima_temp&mes=7&clima_horizonte=2041-2070&escenario=ssp245');
            const lens = app.state.lens, cell = lens.values.findIndex((v) => v != null);
            out({ mode: app.mode, keys: keys(app), heading: lens.heading, signed: lens.signed, unit: lens.unit,
                  domain: lens.domain, tip: lens.tip(cell), sum: app.dockEl.querySelector('.cl-sum').textContent,
                  credit: app.dockEl.querySelector('.cl-credit').textContent, loads,
                  hatch: app.layers.get('clima-hatch').visible(), sig: app.layers.get('clima-hatch').sig(),
                  table: app.dockEl.querySelector('.cl-chart').innerHTML });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["mode"], "clima")
        self.assertEqual(got["keys"], {"clima_horizonte": "2041-2070", "escenario": "ssp245"})
        self.assertEqual(got["heading"], "Temperatura media · julio · 2041-2070 · SSP2-4.5")
        self.assertTrue(got["signed"])
        self.assertEqual(got["unit"], "°C")
        self.assertEqual(got["domain"][0], 0)
        self.assertEqual(got["tip"][0], "frente a 1971-2000 (media de 11 modelos)")
        self.assertRegex(got["tip"][1], r"^Modelos: \d+,\d °C en 1971-2000 → \d+,\d °C$")
        self.assertRegex(got["tip"][2], r"^Temperatura máxima media: \+\d,\d °C$")
        self.assertRegex(got["sum"], r"^España \(península e islas\), julio de 2041-2070 con SSP2-4.5: \+\d,\d °C de "
                                     r"media\. En el conjunto del año, los 11 modelos van de \+\d,\d °C a \+\d,\d °C\.$")
        self.assertIn("Escenarios-PNACC 2024", got["credit"])
        self.assertEqual(got["loads"][-2:], ["clima_futuro", "clima_futuro_ssp245_medium_future"])
        self.assertTrue(got["hatch"])
        self.assertEqual(got["sig"], "ssp245|medium_future|temp|7")
        self.assertNotIn("cl-wl", got["table"])  # no Walter-Lieth diagram in future mode: the table's hint

    def test_a_horizon_change_refreshes_the_lens_once_and_never_invalidates(self):
        got = run("""
            const app = await opened('#lens=clima_temp&mes=7');
            const before = [app.refreshed, app.state.lens.signed, keys(app)];
            const r0 = app.refreshed;
            click(app, '.cl-horizon', 'h', 'far_future');
            await settle();
            const far = [app.refreshed - r0, app.invalidated, keys(app), app.state.lens.heading];
            const r1 = app.refreshed;
            click(app, '.cl-scen', 's', 'ssp585');
            await settle();
            const hot = [app.refreshed - r1, keys(app)];
            const r2 = app.refreshed;
            click(app, '.cl-horizon', 'h', '');
            await settle();
            out({ before, far, hot, back: [app.refreshed - r2, keys(app), app.state.lens.signed, app.state.lens.unit,
                  app.state.lens.heading], invalidated: app.invalidated, errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["before"][1:], [False, {"clima_horizonte": None, "escenario": None}])
        self.assertEqual(got["far"][:3], [1, 0, {"clima_horizonte": "2071-2100", "escenario": "ssp245"}])
        self.assertEqual(got["far"][3], "Temperatura media · julio · 2071-2100 · SSP2-4.5")
        self.assertEqual(got["hot"], [1, {"clima_horizonte": "2071-2100", "escenario": "ssp585"}])
        self.assertEqual(got["back"], [1, {"clima_horizonte": None, "escenario": None}, False, "°C", "Temperatura media en julio"])
        self.assertEqual(got["invalidated"], 0)
        self.assertEqual(got["errors"], [])

    def test_the_rain_tooltip_gives_the_models_and_the_observed_in_the_same_unit(self):
        got = run("""
            const app = await opened('#lens=clima_lluvia&mes=7&clima_horizonte=2041-2070&escenario=ssp245');
            const lens = app.state.lens;
            const tips = lens.values.map((v, i) => (v == null ? null : lens.tip(i))).filter((t) => t && t.length > 3);
            out({ tip: tips.find((t) => t.some((l) => l.startsWith('Observado'))), errors });
        """, PRELUDE + SPAIN + DRIVE)
        models = next(l for l in got["tip"] if l.startswith("Modelos"))
        observed = next(l for l in got["tip"] if l.startswith("Observado"))
        self.assertRegex(models, r"^Modelos: \d+,\d mm en 1971-2000 → \d+,\d mm$")  # July's totals, not mm a day
        self.assertRegex(observed, r"^Observado 1991-2020 \(rejilla ROCIO de AEMET\): \d+,\d mm$")
        self.assertEqual(got["errors"], [])

    def test_a_pick_that_loads_marks_its_button_and_says_so_until_it_lands(self):
        got = run("""
            const app = await opened('#lens=clima_temp&mes=7');
            const held = [];
            const load = app.loadData;
            app.loadData = (n) => (n.startsWith('clima_futuro') ? new Promise((r) => held.push(() => r(load(n)))) : load(n));
            const busy = (attr) => app.dockEl.querySelectorAll(`[data-${attr}]`).filter((b) => b.attrs['aria-busy'] === 'true')
              .map((b) => b.dataset.h ?? b.dataset.s);
            const sum = () => app.dockEl.querySelector('.cl-sum').textContent;
            click(app, '.cl-horizon', 'h', 'far_future');
            await settle();
            const loading = { h: busy('h'), s: busy('s'), sum: sum(), heading: app.state.lens.heading, keys: keys(app) };
            while (held.length) { held.shift()(); await settle(); }
            const landed = { h: busy('h'), s: busy('s'), sum: sum(), heading: app.state.lens.heading };
            click(app, '.cl-scen', 's', 'ssp585');
            await settle();
            const scen = { h: busy('h'), s: busy('s'), sum: sum() };
            while (held.length) { held.shift()(); await settle(); }
            click(app, '.cl-scen', 's', 'ssp245'); // already loaded: no mark
            const cached = { h: busy('h'), s: busy('s') };
            await settle();
            out({ loading, landed, scen, cached, after: [busy('h'), busy('s')], errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["loading"]["h"], ["far_future"])
        self.assertEqual(got["loading"]["s"], [])
        self.assertEqual(got["loading"]["sum"], "Cargando las proyecciones…")
        self.assertEqual(got["loading"]["heading"], "Temperatura media en julio")  # the observed map stays meanwhile
        self.assertEqual(got["loading"]["keys"], {"clima_horizonte": "2071-2100", "escenario": "ssp245"})  # a write keeps it
        self.assertEqual((got["landed"]["h"], got["landed"]["s"]), ([], []))
        self.assertTrue(got["landed"]["sum"].startswith("España (península e islas), julio de 2071-2100"))
        self.assertEqual((got["scen"]["h"], got["scen"]["s"], got["scen"]["sum"]), ([], ["ssp585"], "Cargando las proyecciones…"))
        self.assertEqual(got["cached"], {"h": [], "s": []})
        self.assertEqual(got["after"], [[], []])
        self.assertEqual(got["errors"], [])

    def test_the_link_keys_stay_in_the_url_while_the_climate_loads(self):
        got = run("""
            const app = spainApp('#lens=clima_temp&mes=7&clima_horizonte=2041-2070&escenario=ssp585');
            let release;
            const gate = new Promise((r) => (release = r));
            app.loadData = async (n) => (n === 'clima' ? gate.then(() => file(n)) : file(n));
            for (const x of ['fiestas', 'clima']) (await import(`./web/js/ext/${x}/index.js`)).install(app);
            await tick(); app.extensions = []; app.emit('extensions', []);
            await settle();
            const before = [app.mode, keys(app)];
            release();
            await settle();
            out({ before, after: keys(app), heading: app.state.lens.heading, errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["before"], ["clima", {"clima_horizonte": "2041-2070", "escenario": "ssp585"}])
        self.assertEqual(got["after"], {"clima_horizonte": "2041-2070", "escenario": "ssp585"})
        self.assertEqual(got["heading"], "Temperatura media · julio · 2041-2070 · SSP5-8.5")
        self.assertEqual(got["errors"], [])

    def test_a_pick_that_fails_clears_its_mark_and_says_so(self):
        got = run("""
            const app = await opened('#lens=clima_temp&mes=7');
            const load = app.loadData;
            app.loadData = (n) => (n.startsWith('clima_futuro_') ? Promise.reject(new Error('offline')) : load(n));
            click(app, '.cl-horizon', 'h', 'near_future');
            await settle();
            out({ busy: app.dockEl.querySelectorAll('[data-h]').map((b) => b.attrs['aria-busy']),
                  sum: app.dockEl.querySelector('.cl-sum').textContent, keys: keys(app), errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(set(got["busy"]), {"false"})
        self.assertEqual(got["sum"], "No se han podido cargar las proyecciones.")
        self.assertEqual(got["keys"], {"clima_horizonte": None, "escenario": None})
        self.assertEqual(got["errors"], [])

    def test_a_scenario_clicked_while_a_horizon_loads_keeps_that_horizon(self):
        got = run("""
            const app = await opened('#lens=clima_lluvia&mes=1&clima_horizonte=2071-2100&escenario=ssp585');
            click(app, '.cl-horizon', 'h', 'near_future');  // its file is not loaded yet
            click(app, '.cl-scen', 's', 'ssp126');
            await settle();
            out({ keys: keys(app), heading: app.state.lens.heading, errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["keys"], {"clima_horizonte": "2011-2040", "escenario": "ssp126"})
        self.assertEqual(got["heading"], "Lluvia · enero · 2011-2040 · SSP1-2.6")
        self.assertEqual(got["errors"], [])

    def test_sunshine_with_a_horizon_drops_it(self):
        got = run("""
            const linked = await opened('#lens=clima_sol&mes=7&clima_horizonte=2041-2070');
            const a = [linked.state.lens.id, keys(linked), linked.state.lens.signed];
            const app = await opened('#lens=clima_temp&mes=7&clima_horizonte=2041-2070');
            const b = keys(app);
            app.setLens(app.lensById.get('clima_sol'));
            await settle();
            const tabs = app.dockEl.innerHTML.includes('data-v="sun"');
            out({ a, b, c: [app.state.lens.id, keys(app), app.state.lens.signed, app.state.lens.ramp[0]], tabs, errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertEqual(got["a"], ["clima_sol", {"clima_horizonte": None, "escenario": None}, False])
        self.assertEqual(got["b"], {"clima_horizonte": "2041-2070", "escenario": "ssp245"})
        self.assertEqual(got["c"][:3], ["clima_sol", {"clima_horizonte": None, "escenario": None}, False])
        self.assertEqual(got["errors"], [])

    def test_the_province_table_takes_the_place_of_the_diagram(self):
        got = run("""
            const app = await opened('#lens=clima_lluvia&mes=1&clima_horizonte=2011-2040&escenario=ssp126');
            const cell = w.raw.owner.findIndex((o, i) => o >= 0 && w.raw.states[o].fips === '09');
            app.emit('mapclick', { cell });
            const html = app.dockEl.querySelector('.cl-chart').innerHTML;
            click(app, '.cl-horizon', 'h', '');
            await settle();
            out({ html, back: app.dockEl.querySelector('.cl-chart').innerHTML.includes('cl-wl'), errors });
        """, PRELUDE + SPAIN + DRIVE)
        self.assertIn("cl-ftable", got["html"])
        self.assertIn("Burgos: cambio anual frente a 1971-2000", got["html"])
        self.assertEqual(got["html"].count('class="on"'), 1)  # 2011-2040 under SSP1-2.6
        self.assertRegex(got["html"], r'<td class="on" aria-current="true">[+−]?\d+ %<small>')
        self.assertTrue(got["back"])
        self.assertEqual(got["errors"], [])

    def test_without_the_file_there_is_no_horizon_row(self):
        got = run("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['fiestas', 'clima'] } }, null);
            const app = spainApp('#lens=clima_temp&mes=7&clima_horizonte=2041-2070');
            app.loadData = async (n) => file(n);
            (await import('./web/js/ext/clima/index.js')).install(app);
            await tick(); await tick(); await tick();
            out({ row: app.dockEl.innerHTML.includes('cl-horizon'), keys: [...app.keys.keys()], hatch: app.layers.get('clima-hatch').visible() });
        """, PRELUDE + SPAIN)
        self.assertEqual(got, {"row": False, "keys": ["mes"], "hatch": False})


if __name__ == "__main__":
    unittest.main()
