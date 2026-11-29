"""The air lenses in the browser: the station rules (web/js/ext/aire/stations.js) on made-up stations and on Spain's
aire.json, and the extension (web/js/ext/aire/index.js) installed on Spain's data and opened from links: the panel,
the type filter in the URL, the hex and station tooltips in both languages. Run with node; skipped without it."""

import json
import shutil
import statistics
from collections import Counter
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
AIRE = ROOT / "sites/es/data/aire.json"


def es(v: float) -> str:
    """A value as the lenses write it in Spanish: as MITECO gives it, up to two decimals ("32", "9,4", "0,29")."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")

STATIONS = """
const S = await import('./web/js/ext/aire/stations.js');
const out = (x) => console.log(JSON.stringify(x));
const ref = { who: { no2: 10, pm25: 5 }, eu: { no2: 40, pm25: 25, o3_days: 25 }, eu2030: { no2: 20, pm25: 10 } };
const st = (eoi, kind, cell, x, y, no2, extra = {}) => ({ eoi, name: eoi, kind, province: '28', cell, x, y,
  no2: no2 == null ? null : { v: no2, capture: 95, method: 'fija', v2019: null }, pm25: null, o3: null, ...extra });
const stations = [
  st('A', 'trafico', 5, 0, 0, 32), st('B', 'fondo', 5, 1, 1, 9), st('C', 'fondo', 7, 30, 0, 21),
  st('D', 'industrial', 9, 60, 0, null, { o3: { days: 40, legal: 31, legal_years: [2025], capture: 90, method: 'fija' } }),
  st('E', 'fondo', 11, 0, 500, 12, { province: '35' }),
];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", STATIONS + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class StationsTest(unittest.TestCase):
    def test_hex_values_take_the_highest_station_and_never_spread(self):
        got = run("out(S.hexValues(stations, 'no2', 12));")
        self.assertEqual(got, [None] * 5 + [32] + [None] + [21] + [None] * 3 + [12])
        got = run("out(S.hexValues(S.shown(stations, 'fondo', 'no2'), 'no2', 12)[5]);")
        self.assertEqual(got, 9)  # without the traffic station, the background one

    def test_filters(self):
        got = run("out(S.FILTERS.map((f) => S.shown(stations, f, 'no2').map((s) => s.eoi)).concat([S.shown(stations, 'todas', 'o3').map((s) => s.eoi)]));")
        self.assertEqual(got, [["A", "B", "C", "E"], ["B", "C", "E"], ["A"], [], ["D"]])
        got = run("out(['todas', 'fondo', 'trafico', 'industrial', 'Fondo', '', null, 'movil'].map(S.parseFilter));")
        self.assertEqual(got, ["todas", "fondo", "trafico", "industrial", None, None, None, None])

    def test_nearest_is_capped_and_stays_in_its_frame(self):
        got = run("""out([
          S.nearest(stations, 'no2', 25, 0, 'peninsula', 40)?.s.eoi, S.nearest(stations, 'no2', 25, 0, 'peninsula', 40)?.km,
          S.nearest(stations, 'no2', 100, 0, 'peninsula', 40),
          S.nearest(stations, 'no2', 0, 480, 'peninsula', 40)?.s.eoi ?? null,  // E is closer but in the Canaries
          S.nearest(stations, 'no2', 0, 480, 'canarias', 40)?.s.eoi,
          S.frameOf('35'), S.frameOf('38'), S.frameOf('28'), S.frameOf('51')]);""")
        self.assertEqual(got, ["C", 5, None, None, "E", "canarias", "canarias", "peninsula", "peninsula"])

    def test_summary_counts_against_the_reference_values(self):
        got = run("out([S.summary(stations, 'no2', ref), S.summary(stations, 'o3', ref), S.whoMultiple(32, 'no2', ref), S.whoMultiple(3, 'o3', ref)]);")
        self.assertEqual(got, [{"n": 4, "who": 3, "eu2030": 2, "eu": 0}, {"n": 1, "over": 1, "none": 0}, 3.2, None])

    def test_change_since_2019(self):
        got = run("""
          const s = [st('A', 'fondo', 1, 0, 0, 10), st('B', 'fondo', 1, 0, 0, 20), st('C', 'fondo', 1, 0, 0, 30), st('D', 'fondo', 1, 0, 0, 30)];
          s[0].no2.v2019 = 12; s[1].no2.v2019 = 26; s[2].no2.v2019 = 40; s[3].no2.capture = 60; s[3].no2.v2019 = 99;
          out([S.change2019(s, 'no2', 75), S.change2019(s, 'o3', 75), S.change2019([], 'no2', 75), S.top(stations, 'no2', 2).map((x) => x.eoi)]);""")
        self.assertEqual(got, [{"n": 3, "before": 26, "after": 20}, None, None, ["A", "C"]])

    @unittest.skipUnless(AIRE.exists(), "aire.json not built")
    def test_on_spains_file(self):
        doc = json.loads(AIRE.read_text())
        got = run(f"""
          const doc = JSON.parse((await import('node:fs')).readFileSync('{AIRE}', 'utf8'));
          out([S.summary(doc.stations, 'no2', doc.reference), S.change2019(doc.stations, 'no2', doc.baseline_capture),
               S.hexValues(doc.stations, 'no2', 30000).filter((v) => v != null).length]);""")
        no2 = [s["no2"] for s in doc["stations"] if s["no2"]]
        both = [e for e in no2 if e["v2019"] is not None and e["capture"] >= doc["baseline_capture"]]
        self.assertEqual(got[0], {"n": len(no2), "who": sum(e["v"] > 10 for e in no2),
                                  "eu2030": sum(e["v"] > 20 for e in no2), "eu": sum(e["v"] > 40 for e in no2)})
        self.assertEqual(got[1], {"n": len(both), "before": statistics.median(e["v2019"] for e in both),
                                  "after": statistics.median(e["v"] for e in both)})
        self.assertEqual(got[2], len({s["cell"] for s in doc["stations"] if s["no2"]}))


@unittest.skipUnless(NODE and AIRE.exists(), "node is not installed or aire.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es"):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['embalses', 'aire'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [], overlays = new Map();
            const tipEl = {{ innerHTML: '', hidden: true, style: {{}}, getBoundingClientRect: () => ({{ width: 100, height: 40 }}) }};
            Object.assign(globalThis.document, {{ getElementById: (id) => (id === 'tooltip' ? tipEl : null) }});
            globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, cam: {{ scale: 1 }}, loadData: async (n) => (loads.push(n), fileL(n)),
                                 fitBounds: (...a) => fits.push(a), registerOverlay: (o) => overlays.set(o.id, o), hitCity: () => null }});
            (await import('./web/js/ext/embalses/index.js')).install(app);
            (await import('./web/js/ext/aire/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const order = [...app.lensById.keys()];
            out({{ mode: app.mode, lens: lens()?.id ?? null, tipo: app.keys.get('tipo').get(), loads,
                   painted: lens()?.values.filter((v) => v != null).length ?? null,
                   sum: els.get('[data-sum]')?.textContent ?? null, change: els.get('[data-change]')?.textContent ?? null,
                   top: els.get('[data-top]')?.innerHTML ?? null, layer: !!app.layers.get('air_stations'),
                   after: order.slice(order.indexOf('embalses'), order.indexOf('embalses') + 4),
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_the_panel_on_all_stations(self):
        doc = json.loads(AIRE.read_text())
        no2 = [s["no2"]["v"] for s in doc["stations"] if s["no2"]]
        got = self.open("#lens=aire_no2")
        self.assertEqual((got["mode"], got["lens"], got["tipo"], got["loads"]), ("aire", "aire_no2", None, ["aire"]))
        self.assertEqual(got["after"], ["embalses", "aire_no2", "aire_pm25", "aire_o3"])
        self.assertEqual(got["painted"], len({s["cell"] for s in doc["stations"] if s["no2"]}))
        self.assertEqual(got["sum"], f"Por encima de la guía de la OMS (10 µg/m³): {sum(v > 10 for v in no2)} de "
                                     f"{len(no2)} estaciones; del límite de 2030 (20): {sum(v > 20 for v in no2)}; "
                                     f"del límite actual (40): {sum(v > 40 for v in no2)}.")
        both = [s["no2"] for s in doc["stations"] if s["no2"] and s["no2"]["v2019"] is not None
                and s["no2"]["capture"] >= doc["baseline_capture"]]
        self.assertEqual(got["change"], f"En las {len(both)} estaciones medidas en 2019 y 2025 (con al menos el 75 % de "
                                        f"datos los dos años), la mediana pasó de "
                                        f"{es(statistics.median(e['v2019'] for e in both))} a "
                                        f"{es(statistics.median(e['v'] for e in both))} µg/m³.")
        self.assertIn(f'<span class="em-bpct">{es(max(no2))} µg/m³</span>', got["top"])  # as MITECO writes it
        self.assertEqual(got["top"].count("<li>"), 10)
        self.assertTrue(got["layer"])

    def test_a_type_in_the_link(self):
        got = self.open("#lens=aire_pm25&tipo=fondo")
        doc = json.loads(AIRE.read_text())
        n = sum(1 for s in doc["stations"] if s["pm25"] and s["kind"] == "fondo")
        self.assertEqual((got["mode"], got["lens"], got["tipo"]), ("aire", "aire_pm25", "fondo"))
        self.assertIn(f" de {n} estaciones;", got["sum"])
        got = self.open("#tipo=trafico")  # the type alone opens the panel on NO2
        self.assertEqual((got["mode"], got["lens"], got["tipo"]), ("aire", "aire_no2", "trafico"))
        for link in ("#lens=aire_no2&tipo=nada", "#lens=density&tipo=fondo"):
            with self.subTest(link=link):
                got = self.open(link)
                self.assertIsNone(got["tipo"])
        self.assertEqual(self.open("#lens=density&tipo=fondo")["mode"], None)

    def test_ozone_says_why_it_is_not_compared(self):
        got = self.open("#lens=aire_o3")
        self.assertEqual(got["change"], "El ozono no se compara entre años: los días de ozono de un verano siguen el calor de ese verano.")
        self.assertRegex(got["sum"], r"^Más de 25 días sobre 120 µg/m³ en 2025: \d+ de \d+ estaciones; sin ningún día sobre "
                                     r"120: \d+\. ")

    def test_back_to_an_entry_without_a_type_shows_every_station(self):
        # applyCurrent on Back to #lens=aire_no2 calls the key's set(null): no type is all of them (api.js contract)
        doc = json.loads(AIRE.read_text())
        no2 = [s for s in doc["stations"] if s["no2"]]
        got = self.open("#lens=aire_no2&tipo=fondo", then="""
            const before = [app.keys.get('tipo').get(), els.get('[data-sum]').textContent];
            app.keys.get('tipo').set(null);
            const res = before;
        """)
        self.assertEqual(got["res"][0], "fondo")
        self.assertIn(f" de {sum(s['kind'] == 'fondo' for s in no2)} estaciones;", got["res"][1])
        self.assertIsNone(got["tipo"])
        self.assertIn(f" de {len(no2)} estaciones;", got["sum"])
        self.assertEqual(got["painted"], len({s["cell"] for s in no2}))

    def test_a_tap_on_a_station_shows_its_tooltip(self):
        got = self.open("#lens=aire_no2", then="""
            const layer = app.layers.get('air_stations');
            const one = JSON.parse(readFileSync('sites/es/data/aire.json', 'utf8')).stations.find((x) => x.no2);
            const touch = layer.click(one, { pointerType: 'touch', x: 10, y: 20 });
            const shown = tipEl.innerHTML;
            tipEl.innerHTML = '';
            const mouse = layer.click(one, { pointerType: 'mouse', x: 10, y: 20 });
            const far = layer.over_banners;
            app.cam.scale = 6;  // the map's closest zoom
            const res = { touch, mouse, shown, after: tipEl.innerHTML, name: one.name, over: [far, layer.over_banners], z: layer.z,
                          details: ['aire_no2', 'aire_pm25', 'aire_o3'].map((id) => app.lensById.get(id).touch_details) };
        """)["res"]
        self.assertEqual((got["touch"], got["mouse"], got["after"]), (True, False, ""))
        self.assertIn(f"<b>{got['name']}</b>", got["shown"])
        self.assertIn("veces la guía de la OMS", got["shown"])
        self.assertEqual(got["details"], [True, True, True])  # a first tap on a hex shows its tooltip
        self.assertEqual(got["over"], [False, True])  # over the city banners only from the region view in
        self.assertGreater(got["z"], 68)  # above the hubs, forts, wonders and plates of ext/layers

    def test_the_marks_under_a_city_banner_are_drawn_over_it(self):
        got = self.open("#lens=aire_no2", then="""
            const o = overlays.get('air_stations_over');
            let fills = 0;
            const ctx = { beginPath() {}, rect() {}, arc() {}, moveTo() {}, lineTo() {}, closePath() {}, stroke() {}, fill() { fills++; } };
            const st = JSON.parse(readFileSync('sites/es/data/aire.json', 'utf8')).stations.filter((s) => s.no2);
            const box = (x, y) => x > 1000 && y < 300;  // a banner's screen box (screen = world km here)
            app.hitCity = (x, y) => (box(x, y) ? { id: 'x' } : null);
            const cam = { scale: 1, toScreen: (x, y) => [x, y] };
            o.draw(ctx, cam);
            const far = fills;
            app.cam.scale = cam.scale = 6;
            o.draw(ctx, cam);
            const res = { far, fills, under: st.filter((s) => box(s.x, s.y)).length, z: o.z };
        """)["res"]
        self.assertGreater(got["under"], 0)
        self.assertEqual((got["far"], got["fills"]), (0, got["under"]))  # not at the whole-country view
        self.assertGreaterEqual(got["z"], 100)  # overlays from z 100 go over the banners

    def test_a_station_of_the_top_ten_shows_its_figures(self):
        doc = json.loads(AIRE.read_text())
        first = max((s for s in doc["stations"] if s["no2"]), key=lambda s: s["no2"]["v"])
        got = self.open("#lens=aire_no2", then=f"""
            els.get('[data-top]').onclick({{ target: {{ closest: () => ({{ dataset: {{ eoi: {json.dumps(first['eoi'])} }} }}) }} }});
            const res = {{ card: els.get('[data-pick]').innerHTML, fits }};
        """)["res"]
        self.assertIn(f"<b>{first['name']}</b>", got["card"])
        self.assertIn(f"{es(first['no2']['v'])} µg/m³", got["card"])
        self.assertIn(f"en 2019: {es(first['no2']['v2019'])} µg/m³", got["card"])
        self.assertEqual(len(got["fits"]), 1)
        self.assertEqual(len(got["fits"][0]), 4)  # no zoom cap: as close as the map goes

    def test_the_legend_keeps_the_reference_values_with_a_panel_open(self):
        # With a dock open the legend hides ticks 2 and 4 (style.css) and the phone's key shows ticks 0, 2, 4
        # (lensPanel.js KEY_TICKS): the reference values must be on ticks 0, 2 and 4.
        css = (ROOT / "web/css/style.css").read_text()
        self.assertIn("body.dock-open #legend:not(.expanded) .ticks span:nth-child(2n) { display: none; }", css)
        self.assertIn("const KEY_TICKS = [[0, 0], [0.5, 2], [1, 4]];", (ROOT / "web/js/app/lensPanel.js").read_text())
        for lang, want in (("es", [["0", "10", "≥ 20"], ["0", "5", "≥ 10"], ["0", "25", "≥ 50"]]),
                           ("en", [["0", "10", "≥ 20"], ["0", "5", "≥ 10"], ["0", "25", "≥ 50"]])):
            with self.subTest(lang=lang):
                got = self.open("", lang=lang, then="""
                    const { formatLensTick } = await import('./web/js/ui/lenses.js');
                    const res = ['aire_no2', 'aire_pm25', 'aire_o3'].map((id) => [[0, 0], [0.5, 2], [1, 4]]
                      .map(([t, k]) => formatLensTick(app.lensById.get(id), t, k)));
                """)
                self.assertEqual(got["res"], want)

    def test_while_loading_the_hexes_say_so(self):
        got = self.open("", then="""
            const L = app.lensById.get('aire_no2'), before = [L.null_label, L.tip];
            app.setLens(L);
            for (let i = 0; i < 5; i++) await tick();
            const res = [before[0], before[1] ?? null, L.null_label];
        """)
        self.assertEqual(got["res"], ["Cargando las estaciones…", None, "Sin estación de medida en este hexágono"])

    def test_one_day_of_ozone_is_singular(self):
        doc = json.loads(AIRE.read_text())
        one = next(s for s in doc["stations"] if s["o3"] and s["o3"]["days"] == 1 and s["o3"]["legal"] == 1)
        for lang, day, legal in (("es", "<b>1 día</b>", "valor legal: 1 día de media en "),
                                 ("en", "<b>1 day</b>", "legal value: 1 day on average in ")):
            with self.subTest(lang=lang):
                got = self.open("#lens=aire_o3", lang=lang, then=f"""
                    const st = JSON.parse(readFileSync('sites/es/data/aire.json', 'utf8')).stations.find((s) => s.eoi === {json.dumps(one['eoi'])});
                    const two = JSON.parse(readFileSync('sites/es/data/aire.json', 'utf8')).stations.find((s) => s.o3 && s.o3.days === 2);
                    const L = app.lensById.get('aire_o3');
                    const {{ formatLensValue }} = await import('./web/js/ui/lenses.js');
                    const res = [app.layers.get('air_stations').tooltip(st), formatLensValue(L, 2)];
                """)["res"]
                self.assertIn(day, got[0])
                self.assertIn(legal, got[0])
                self.assertEqual(got[1], "2 días" if lang == "es" else "2 days")

    def test_another_lens_closes_the_panel(self):
        got = self.open("#lens=aire_no2", then="app.setLens(app.lensById.get('embalses')); app.setLens(null);")
        self.assertEqual((got["mode"], got["lens"], got["tipo"]), (None, None, None))

    def tips(self, lang):
        doc = json.loads(AIRE.read_text())
        # a station hex; a land hex far from any station (none within 40 km); a Canary hex next to a Canary station
        # alone in its hex, so the hex lists it first; a value with decimals and a 2019 one
        cells = Counter(s["cell"] for s in doc["stations"] if s["no2"])
        station = next(s for s in doc["stations"] if s["no2"] and s["no2"]["v2019"] is not None and s["kind"] == "trafico"
                       and s["area"] == "urbana" and cells[s["cell"]] == 1 and s["no2"]["v"] != round(s["no2"]["v"]))
        canary = next(s for s in doc["stations"] if s["no2"] and s["province"] == "38")
        return self.open("#lens=aire_no2", lang=lang, then=f"""
            const L = app.lensById.get('aire_no2'), layer = app.layers.get('air_stations');
            const st = JSON.parse(readFileSync('sites/es/data/aire.json', 'utf8')).stations;
            const near = (i) => st.filter((s) => s.no2).some((s) => Math.hypot(s.x - w.grid.cx(i), s.y - w.grid.cy(i)) < 60);
            const far = w.raw.owner.findIndex((o, i) => o >= 0 && !near(i));
            const canary = st.find((s) => s.eoi === {json.dumps(canary['eoi'])});
            const next = [...Array(w.grid.size).keys()].find((i) => w.raw.owner[i] >= 0 && L.values[i] == null
              && Math.hypot(canary.x - w.grid.cx(i), canary.y - w.grid.cy(i)) < 25);
            const s = st.find((x) => x.eoi === {json.dumps(station['eoi'])});
            const res = {{ station: L.tip(s.cell), far: L.tip(far), canary: L.tip(next), marker: layer.tooltip(s),
                          hit: layer.hit(s.x, s.y, 10)?.eoi === s.eoi, none: L.null_label, note: L.note,
                          name: s.name, area: {json.dumps('urbana' if lang == 'es' else 'urban')}, v: s.no2.v, v2019: s.no2.v2019 }};
        """)["res"]

    def test_tooltips_in_spanish(self):
        got = self.tips("es")
        self.assertTrue(got["hit"])
        self.assertEqual(got["station"][0], f"{got['name']} (Tráfico · {got['area']}): {es(got['v'])} µg/m³")
        self.assertEqual(got["far"], "Ninguna estación a menos de 40 km")
        self.assertRegex(got["canary"], r"^La estación más cercana: «.+» \(\w+ · [\w ]+\), a \d+ km: \d+(,\d\d?)? µg/m³$")
        self.assertIn("veces la guía de la OMS", got["marker"])
        self.assertIn(f"en 2019: {es(got['v2019'])} µg/m³ ({'+' if got['v'] >= got['v2019'] else '−'}"
                      f"{es(abs(got['v'] - got['v2019']))})", got["marker"])
        self.assertRegex(got["marker"], r"datos del \d+ % del año")
        self.assertEqual(got["none"], "Sin estación de medida en este hexágono")
        self.assertEqual("Media anual de 2025 en las estaciones del MITECO. Un hexágono sin estación no está limpio: allí "
                         "no se mide.", got["note"])  # no count: the type filter changes it, the panel counts

    def test_tooltips_in_english(self):
        got = self.tips("en")
        self.assertEqual(got["station"][0], f"{got['name']} (Traffic · urban): {got['v']:g} µg/m³")
        self.assertEqual(got["far"], "No station within 40 km")
        self.assertRegex(got["canary"], r"^Nearest station: “.+” \(\w+ · [\w ]+\), \d+ km away: \d+(\.\d\d?)? µg/m³$")
        self.assertIn("times the WHO guideline", got["marker"])
        self.assertRegex(got["marker"], r"data for \d+ % of the year")
        self.assertEqual(got["none"], "No measuring station in this hex")
        self.assertIn("A hex without a station is not clean air", got["note"])


if __name__ == "__main__":
    unittest.main()
