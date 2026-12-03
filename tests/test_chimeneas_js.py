"""The chimney lenses in the browser: the rules (web/js/ext/chimeneas/facilities.js) on made-up complexes and on Spain's
chimeneas.json, and the extension (web/js/ext/chimeneas/index.js) installed on Spain's data and opened from links: the
panel, the sector in the URL, the hex and complex tooltips in both languages. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest
from collections import Counter

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
FILE = ROOT / "sites/es/data/chimeneas.json"

RULES = """
const F = await import('./web/js/ext/chimeneas/facilities.js');
const out = (x) => console.log(JSON.stringify(x));
const fc = (code, sector, cell, r) => ({ code, name: sector === '7' ? null : 'C' + code, sector, cell, x: cell, y: 0, r });
const list = [
  fc('1', '1', 5, { co2: [2520000, 'M'], nox: [10, 'C'] }), fc('2', '3', 5, { co2: [300, 'C'] }),
  fc('3', '7', 7, { nh3: [12.5, 'E'], ch4: [0.0002, 'E'] }), fc('4', '7', 7, { nh3: [3, 'E'] }),
  fc('5', '5', 9, { ch4: [800, 'C'], co2: [300, 'E'] }),
];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", RULES + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class RulesTest(unittest.TestCase):
    def test_hex_values_add_up_and_never_spread(self):
        got = run("out([F.hexValues(list, 'co2', 10), F.hexValues(list, 'nh3', 10), F.hexValues(F.shown(list, '3', 'co2'), 'co2', 10)]);")
        self.assertEqual(got[0], [None] * 5 + [2520300] + [None] * 3 + [300])
        self.assertEqual(got[1], [None] * 7 + [15.5] + [None] * 2)
        self.assertEqual(got[2], [None] * 5 + [300] + [None] * 4)

    def test_sector_filter_and_the_url(self):
        got = run("out([F.shown(list, F.ALL, 'co2').map((f) => f.code), F.shown(list, '7', 'nh3').map((f) => f.code), "
                  "F.shown(list, '7', 'co2'), ['todos', '1', '9', '0', '10', 'Todos', '', null].map(F.parseSector)]);")
        self.assertEqual(got, [["1", "2", "5"], ["3", "4"], [], ["todos", "1", "9", None, None, None, None, None]])

    def test_largest_first_and_drawn_smallest_first(self):
        got = run("""out([F.top(list, 'co2', 2).map((f) => f.code), F.ascending(list.filter((f) => f.r.co2), 'co2').map((f) => f.code),
                         [...F.byCell(list, 'co2').entries()].map(([c, fs]) => [c, fs.map((f) => f.code)])]);""")
        # ties by code; drawn in the reverse of that order, so the top ten's first is drawn last, on top
        self.assertEqual(got, [["1", "2"], ["5", "2", "1"], [[5, ["1", "2"]], [9, ["5"]]]])

    def test_totals_and_shares(self):
        got = run("out([F.total(list, 'co2'), F.sectorShares(list, 'nh3'), F.sectorShares(list, 'co2').map((x) => x.sector)]);")
        self.assertEqual(got[0], {"t": 2520600, "n": 3})
        self.assertEqual(got[1], [{"sector": "7", "t": 15.5, "n": 2, "share": 1}])
        self.assertEqual(got[2], ["1", "3", "5"])

    def test_amount_text_and_size(self):
        got = run("""out([[0.0000001, 0.0000009996, 0.0001, 0.0002, 0.218, 0.9996, 16.3, 999.6, 8240, 2520000, 77521188.4].map((v) => F.amountText(v, '< 1 g')),
                         [0.5, 1, 31, 32, 1000, 31623, 1e6, 1e9].map((v) => F.sizeClass(v, [1, 1e6]))]);""")
        self.assertEqual(got[0], ["< 1 g", "1 g", "100 g", "200 g", "218 kg", "1 t", "16.3 t", "1 kt", "8.24 kt", "2.52 Mt",
                                  "77.5 Mt"])
        self.assertEqual(got[1], [0, 0, 0, 1, 2, 3, 3, 3])

    @unittest.skipUnless(FILE.exists(), "chimeneas.json not built")
    def test_on_spains_file(self):
        doc = json.loads(FILE.read_text())
        got = run(f"""
          const doc = JSON.parse((await import('node:fs')).readFileSync('{FILE}', 'utf8'));
          const every = [...doc.facilities, ...doc.unplaced];
          out([F.POLLUTANTS.map((p) => F.total(every, p).n), F.hexValues(doc.facilities, 'co2', 30000).filter((v) => v != null).length,
               F.sectorShares(every, 'nh3')[0].sector]);""")
        self.assertEqual(got[0], [doc["pollutants"][p]["facilities"] for p in ("co2", "nox", "sox", "pm10", "nh3", "ch4")])
        self.assertEqual(got[1], len({f["cell"] for f in doc["facilities"] if "co2" in f["r"]}))
        self.assertEqual(got[2], "7")  # ammonia: the intensive farms


@unittest.skipUnless(NODE and FILE.exists(), "node is not installed or chimeneas.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es", data=("aire", "chimeneas")):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: {json.dumps(list(data))} }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [], overlays = new Map();
            const tipEl = {{ innerHTML: '', hidden: true, style: {{}}, getBoundingClientRect: () => ({{ width: 100, height: 40 }}) }};
            Object.assign(globalThis.document, {{ getElementById: (id) => (id === 'tooltip' ? tipEl : null) }});
            globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, cam: {{ scale: 1 }}, loadData: async (n) => (loads.push(n), fileL(n)),
                                 fitBounds: (...a) => fits.push(a), registerOverlay: (o) => overlays.set(o.id, o), hitCity: () => null }});
            (await import('./web/js/ext/aire/index.js')).install(app);
            (await import('./web/js/ext/chimeneas/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const order = [...app.lensById.keys()];
            out({{ mode: app.mode, lens: lens()?.id ?? null, sector: app.keys.get('sector')?.get() ?? null, loads,
                   painted: lens()?.values.filter((v) => v != null).length ?? null, domain: lens()?.domain ?? null,
                   sum: els.get('[data-sum]')?.textContent ?? null, shares: els.get('[data-shares]')?.innerHTML ?? null,
                   top: els.get('[data-top]')?.innerHTML ?? null, rules: els.get('[data-rules]')?.textContent ?? null,
                   layer: !!app.layers.get('chimneys'),
                   chips: [...(app.dockEl?.innerHTML ?? '').matchAll(/class="wk-btn" data-s="[^"]*" aria-pressed="false"\\s+title="[^"]*">([^<]*)</g)].map((m) => m[1]),
                   after: order.slice(order.indexOf('aire_o3'), order.indexOf('aire_o3') + 7),
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())

    def test_the_lens_opens_the_panel_on_every_sector(self):
        doc = self.doc
        got = self.open("#lens=chimeneas_co2")
        self.assertEqual((got["mode"], got["lens"], got["sector"], got["loads"]), ("chimeneas", "chimeneas_co2", None, ["chimeneas"]))
        self.assertEqual(got["after"], ["aire_o3"] + [f"chimeneas_{p}" for p in ("co2", "nox", "sox", "pm10", "nh3", "ch4")])
        self.assertEqual(got["painted"], len({f["cell"] for f in doc["facilities"] if "co2" in f["r"]}))
        self.assertEqual(got["domain"], doc["pollutants"]["co2"]["domain"])
        n = doc["pollutants"]["co2"]["facilities"]
        self.assertRegex(got["sum"], rf"^Dióxido de carbono: 77,5 Mt en 2024, según lo que declararon al PRTR {n} complejos\. "
                                     r"\d+ de ellos no están en el mapa \([\d,]+ (kt|Mt)\): no tienen una posición publicada que se "
                                     r"pueda usar\.$")
        self.assertEqual(got["top"].count("<li>"), 10)
        self.assertEqual(got["shares"].count("<li>"), 9)
        self.assertIn("Esto es lo que sale, no lo que se respira", got["rules"])
        self.assertIn("Desde 2017 se publican todas las cantidades declaradas mayores que cero", got["rules"])
        self.assertTrue(got["layer"])

    def test_the_summary_agrees_in_both_languages(self):
        for p, name in (("nox", "Óxidos de nitrógeno (como NO₂)"), ("pm10", "Partículas PM10")):
            n = self.doc["pollutants"][p]["facilities"]
            with self.subTest(p=p):
                got = self.open(f"#lens=chimeneas_{p}")["sum"]
                # no participle that would have to agree with the pollutant's name
                self.assertTrue(got.startswith(f"{name}: "), got)
                self.assertIn(f" en 2024, según lo que declararon al PRTR {n} complejos.", got)
                self.assertNotIn("declarado", got)
        got = self.open("#lens=chimeneas_co2", lang="en")["sum"]
        n = self.doc["pollutants"]["co2"]["facilities"]
        self.assertIn(f"from {n:,} complexes.", got)  # with the English thousands separator

    def test_a_sector_in_the_link(self):
        got = self.open("#lens=chimeneas_co2&sector=1")
        n = sum(1 for f in self.doc["facilities"] + self.doc["unplaced"] if f["sector"] == "1" and "co2" in f["r"])
        self.assertEqual((got["mode"], got["lens"], got["sector"]), ("chimeneas", "chimeneas_co2", "1"))
        self.assertIn(f", según lo que declararon al PRTR {n} complejos.", got["sum"])
        chips = got["chips"]
        self.assertEqual(chips, ["Todos", "Energía", "Metales", "Minerales", "Química", "Residuos", "Papel", "Granjas",
                                 "Alimentación", "Otras"])
        self.assertEqual(got["painted"], len({f["cell"] for f in self.doc["facilities"] if f["sector"] == "1" and "co2" in f["r"]}))
        got = self.open("#sector=7")  # the sector alone opens the panel on CO2
        self.assertEqual((got["mode"], got["lens"], got["sector"]), ("chimeneas", "chimeneas_co2", "7"))
        for link in ("#lens=chimeneas_co2&sector=12", "#lens=density&sector=1"):
            with self.subTest(link=link):
                self.assertIsNone(self.open(link)["sector"])
        self.assertIsNone(self.open("#lens=density&sector=1")["mode"])

    def test_back_to_an_entry_without_a_sector_shows_them_all(self):
        got = self.open("#lens=chimeneas_nh3&sector=7", then="app.keys.get('sector').set(null);")
        self.assertIsNone(got["sector"])
        self.assertEqual(got["painted"], len({f["cell"] for f in self.doc["facilities"] if "nh3" in f["r"]}))

    def test_farms_show_no_name(self):
        farm = max((f for f in self.doc["facilities"] if f["sector"] == "7" and "nh3" in f["r"]), key=lambda f: f["r"]["nh3"][0])
        got = self.open("#lens=chimeneas_nh3", then=f"""
            const f = JSON.parse(readFileSync('sites/es/data/chimeneas.json', 'utf8')).facilities.find((x) => x.code === {json.dumps(farm['code'])});
            const res = app.layers.get('chimneys').tooltip(f);
        """)
        self.assertIn("<b>Granja intensiva</b>", got["res"])
        self.assertIn("Granja intensiva", got["top"])
        self.assertNotIn("null", got["top"])

    def test_a_tap_shows_the_tooltip_and_the_top_ten_flies(self):
        first = max((f for f in self.doc["facilities"] if "co2" in f["r"]), key=lambda f: f["r"]["co2"][0])
        got = self.open("#lens=chimeneas_co2", then=f"""
            const layer = app.layers.get('chimneys');
            const one = JSON.parse(readFileSync('sites/es/data/chimeneas.json', 'utf8')).facilities.find((x) => x.code === {json.dumps(first['code'])});
            const touch = layer.click(one, {{ pointerType: 'touch', x: 10, y: 20 }});
            const shown = tipEl.innerHTML;
            els.get('[data-top]').onclick({{ target: {{ closest: () => ({{ dataset: {{ code: {json.dumps(first['code'])} }} }}) }} }});
            const res = {{ touch, shown, card: els.get('[data-pick]').innerHTML, fits, z: layer.z,
                          hit: layer.hit(one.x, one.y, 10)?.code ?? null }};
        """)["res"]
        self.assertTrue(got["touch"])
        self.assertIn(f"<b>{first['name']}</b>", got["shown"])
        self.assertEqual(got["shown"], got["card"])
        self.assertEqual(len(got["fits"]), 1)
        self.assertGreater(got["z"], 68)
        self.assertEqual(got["hit"], first["code"])

    def test_the_almanac_lists_every_lens_before_any_file_loads(self):
        # the six lenses (and migration's) have no domain until their file loads: the Almanac gives the kind of scale
        got = run_panel("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['aire', 'chimeneas', 'migration'] } }, null);
            const app = spainApp('');
            Object.assign(app, { requestDraw() {}, cam: { scale: 1 }, registerOverlay() {}, hitCity: () => null,
              addLens(l, { after } = {}) { // as main.js: into the lens file the Almanac lists
                const k = lensFile.lenses.findIndex((x) => x.id === after);
                lensFile.lenses.splice(k >= 0 ? k + 1 : lensFile.lenses.length, 0, l);
                app.lensById.set(l.id, l);
              } });
            for (const ext of ['aire', 'chimeneas', 'migration']) (await import(`./web/js/ext/${ext}/index.js`)).install(app);
            const els = { pedia: fakeEl(), 'pedia-nav': fakeEl(), 'pedia-body': fakeEl() };
            Object.assign(globalThis.document, { getElementById: (id) => els[id] ?? null, activeElement: null });
            const { initPedia } = await import('./web/js/ui/pedia.js');
            const pedia = initPedia({ world, nation: file('nation'), lenses: lensFile, sources: file('sources'), w });
            pedia.open('Lenses');
            const html = els['pedia-body'].innerHTML;
            out({ nulls: lensFile.lenses.filter((l) => !l.domain).length, entries: (html.match(/class="lens-entry"/g) || []).length, lenses: lensFile.lenses.length,
                  co2: /CO₂ de chimeneas<\\/h4>[\\s\\S]*?<span class="muted">([^<·]*)/.exec(html)?.[1].trim() ?? null });
        """, PRELUDE + SPAIN)
        self.assertEqual(got["entries"], got["lenses"])
        self.assertGreater(got["nulls"], 6)  # the six chimney lenses and the migration ones
        self.assertEqual(got["co2"], "Escala: logarítmica")

    def test_no_install_without_the_file(self):
        got = self.open("#lens=chimeneas_co2", data=("aire",))
        self.assertIsNone(got["lens"])
        self.assertFalse(got["layer"])
        self.assertEqual(got["after"], ["aire_o3"])

    def tips(self, lang):
        cells = Counter(f["cell"] for f in self.doc["facilities"] if "co2" in f["r"])
        crowded = max(cells, key=cells.get)
        tiny = next(f for f in self.doc["facilities"] if any(v[0] < 0.001 for v in f["r"].values()))
        return self.open("#lens=chimeneas_co2", lang=lang, then=f"""
            const L = app.lensById.get('chimeneas_co2'), layer = app.layers.get('chimneys');
            const fac = JSON.parse(readFileSync('sites/es/data/chimeneas.json', 'utf8')).facilities;
            const tiny = fac.find((f) => f.code === {json.dumps(tiny['code'])});
            const {{ formatLensValue, formatLensTick }} = await import('./web/js/ui/lenses.js');
            const empty = w.raw.owner.findIndex((o, i) => o >= 0 && L.values[i] == null);
            const res = {{ crowded: L.tip({crowded}), empty: L.tip(empty), none: L.null_label, tiny: layer.tooltip(tiny),
                          value: formatLensValue(L, L.values[{crowded}]), ticks: [0, 0.5, 1].map((t, k) => formatLensTick(L, t, k * 2)),
                          note: L.note, n: {cells[crowded]},
                          pm10Ticks: [0, 0.5, 1].map((t, k) => formatLensTick(app.lensById.get('chimeneas_pm10'), t, k * 2)),
                          repaired: /<span class="muted">([^<]*)<\\/span>$/.exec(layer.tooltip(fac.find((f) => f.repaired)))?.[1] ?? null }};
            app.keys.get('sector').set('7');
            res.noneSector = L.null_label;
        """)["res"]

    def test_tooltips_in_spanish(self):
        got = self.tips("es")
        self.assertEqual(len(got["crowded"]), 5)  # three complexes, "y N más", the total
        self.assertRegex(got["crowded"][0], r"^.+ \(.+\): [\d,]+ (kg|t|kt|Mt)$")
        self.assertEqual(got["crowded"][3], f"y {got['n'] - 3} complejos más")
        self.assertTrue(got["crowded"][4].startswith(f"Total del hexágono, {got['n']} complejos: "))
        self.assertTrue(got["crowded"][4].endswith(got["value"]))
        self.assertEqual(got["empty"], [])
        self.assertEqual(got["none"], "Ningún complejo declaró este contaminante aquí")
        self.assertEqual(got["noneSector"], "Ningún complejo de este sector declaró este contaminante aquí")
        self.assertRegex(got["tiny"], r"(&lt; 1 g|\d g)")  # under 1 kg: in grams, escaped in the tooltip's HTML
        self.assertRegex(got["tiny"], r"[MCE] · (medida|calculada|estimada)")
        self.assertIn("declarado para 2024", got["tiny"])
        self.assertEqual(got["ticks"], ["≤ 1 t", "1 kt", "≥ 1 Mt"])
        self.assertEqual(got["pm10Ticks"], ["≤ 100 g", "100 kg", "≥ 100 t"])  # never "≤ < 1 kg"
        self.assertEqual(got["repaired"], "Posición publicada por PRTR-España, con el signo de la longitud corregido")
        self.assertIn("Un hexágono sin chimenea declarada no está libre de emisiones.", got["note"])

    def test_tooltips_in_english(self):
        got = self.tips("en")
        self.assertEqual(got["crowded"][3], f"and {got['n'] - 3} more complexes")
        self.assertTrue(got["crowded"][4].startswith(f"Hex total, {got['n']} complexes: "))
        self.assertEqual(got["none"], "No complex declared this pollutant here")
        self.assertEqual(got["noneSector"], "No complex of this sector declared this pollutant here")
        self.assertRegex(got["tiny"], r"[MCE] · (measured|calculated|estimated)")
        self.assertIn("A hex with no declared chimney is not emission-free.", got["note"])


if __name__ == "__main__":
    unittest.main()
