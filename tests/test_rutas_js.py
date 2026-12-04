"""The route lens in the browser: the rules (web/js/ext/rutas/model.js) on a made-up file, Dijkstra against a Python
reference, and the extension (web/js/ext/rutas/index.js) on Spain's data: the lens, the panel, the link keys, a tap on
the map, and nothing without rutas.json. Run with node; skipped without it."""

import heapq
import json
import random
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
RUTAS = ROOT / "sites/es/data/rutas.json"
GRID = {"radius": 10 / 3 ** 0.5, "cols": 10, "rows": 6}

# cells 0-1-2-3 along row 0 (and a slower 0-2 hop), an island 20-21 on row 2, cell 10 borrowing cell 0.
DOC = {
    "cells": [0, 1, 2, 3, 20, 21], "place": [0, 1, 2, 3, 4, 5], "places": ["A", "B", "C", "D", "E", "F"],
    "codes": ["28079", "", "46250", "", "", ""], "term": [1], "borrowed": {"10": 0}, "refs": ["", "A-1", "A-2"],
    "at": [-3.0, 40.0, -2.9, 40.0, -2.8, 40.0, -2.7, 40.0, 2.6, 39.5, 2.7, 39.5],
    "hops": {"n": [2, 1, 1, 0, 1, 0], "to": [1, 2, 2, 3, 5], "s": [100, 250, 100, 50, 30], "hm": [10, 30, 10, 5, 3],
             "ref": [1, 0, 1, 2, 0], "via": ["0", "00", "0", "0", "0"]},
}

MODEL = f"""
const M = await import('./web/js/ext/rutas/model.js');
const out = (x) => console.log(JSON.stringify(x, (k, v) => (v === Infinity ? 'inf' : ArrayBuffer.isView(v) ? [...v] : v)));
const GRID = {json.dumps(GRID)};
const doc = {json.dumps(DOC)};
const net = M.decode(doc, GRID);
"""


def run(body: str, model: str = MODEL):
    res = subprocess.run([NODE, "--input-type=module", "-e", model + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def reference(n: int, hops: list[tuple[int, int, int]], src: int) -> list:
    adj = [[] for _ in range(n)]
    for a, b, s in hops:
        adj[a].append((b, s))
        adj[b].append((a, s))
    dist = [float("inf")] * n
    dist[src] = 0
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, s in adj[u]:
            if d + s < dist[v]:
                dist[v] = d + s
                heapq.heappush(heap, (d + s, v))
    return ["inf" if d == float("inf") else d for d in dist]


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_dijkstra_matches_a_python_reference(self):
        rnd = random.Random(7)
        n = 120
        pairs = sorted({(a, b) for a in range(n) for b in rnd.sample(range(n), 4) if a < b and b - a < 30})
        pairs = [p for p in pairs if not (60 <= p[0] < 70 or 60 <= p[1] < 70)]  # cells 60-69 cut off
        hops = [(a, b, rnd.randint(30, 900)) for a, b in pairs]
        by_from = {}
        for a, b, s in hops:
            by_from.setdefault(a, []).append((b, s))
        doc = {"cells": list(range(n)), "place": [0] * n, "places": ["x"], "codes": [""], "term": [], "borrowed": {},
               "refs": [""], "hops": {"n": [len(by_from.get(i, [])) for i in range(n)],
                                      "to": [b for i in range(n) for b, _ in by_from.get(i, [])],
                                      "s": [s for i in range(n) for _, s in by_from.get(i, [])],
                                      "hm": [1] * len(hops), "ref": [0] * len(hops), "via": [""] * len(hops)}}
        got = run(f"""const big = M.decode({json.dumps(doc)}, {{ radius: 1, cols: 120, rows: 1 }});
                      out([0, 61, 119].map((s) => M.dijkstra(big, s).dist));""")
        self.assertEqual(got, [reference(n, hops, s) for s in (0, 61, 119)])

    def test_route_chain_refs_and_places(self):
        got = run("""const r = M.route(net, 0, 3);
                     out({ s: r.s, m: r.m, chain: r.chain, refs: r.refs, via: r.via,
                           back: M.route(net, 3, 0).chain, times: M.dijkstra(net, 0).dist });""")
        self.assertEqual(got["times"], [0, 100, 200, 250, "inf", "inf"])
        self.assertEqual((got["s"], got["m"], got["chain"]), (250, 2500, [0, 1, 2, 3]))
        self.assertEqual(got["refs"], ["A-1", "A-2"])  # 2 km on A-1, 0.5 on A-2
        self.assertEqual(got["via"], [1, 2])
        self.assertEqual(got["back"], [3, 2, 1, 0])

    def test_same_unreachable_and_borrowed(self):
        got = run("""out([M.route(net, 0, 10), M.route(net, 1, 20), M.route(net, 10, 3), M.route(net, 0, 55),
                           M.placeName(net, 1, (p) => `término de ${p.name}`), M.placeName(net, 0, (p) => p.name)]);""")
        self.assertTrue(got[0]["same"] and got[0]["borrowedB"])
        self.assertFalse(got[0]["sameCell"])  # cell 10 borrows cell 0's point: one point, two hexes
        self.assertTrue(got[1]["unreachable"])
        self.assertTrue(got[2]["borrowedA"])
        self.assertEqual(got[2]["chain"], [0, 1, 2, 3])
        self.assertIsNone(got[3])
        self.assertEqual(got[4:], ["término de B", "A"])

    def test_two_points_in_one_place_or_zero_seconds_apart_are_the_same(self):
        got = run("""const one = structuredClone(doc);
                     one.at.splice(6, 2, -2.8, 40.0);  // cell 3 leaves from cell 2's point
                     const zero = structuredClone(doc);
                     zero.hops.s[3] = 0;  // 2 → 3 in no time
                     out([M.route(M.decode(one, GRID), 2, 3), M.route(M.decode(zero, GRID), 2, 3), M.route(net, 2, 3).s]);""")
        self.assertTrue(got[0]["same"] and not got[0]["sameCell"])
        self.assertTrue(got[1]["same"] and not got[1]["sameCell"])
        self.assertEqual(got[2], 50)

    def test_place_names_split_and_the_stops_named_on_the_way(self):
        got = run("""const v = structuredClone(doc);
                     // a row of 12 hexes: odd ones «término de» a town, 4 and 5 one town, 8 named as the end
                     const n = 12;
                     Object.assign(v, { cells: Array.from({ length: n }, (_, i) => i),
                       place: [0, 1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 7], places: ['A (P)', 'B (P)', 'C (P)', 'D (P)', 'E (P)', 'F (P)', 'G (P)', 'H (P)', 'I (P)', 'J (P)'],
                       codes: Array(10).fill(''), term: [1, 3, 5, 7, 9], borrowed: {}, at: Array.from({ length: 2 * n }, (_, i) => i),
                       hops: { n: [...Array(n - 1).fill(1), 0], to: Array.from({ length: n - 1 }, (_, i) => i + 1),
                               s: Array(n - 1).fill(60), hm: Array(n - 1).fill(10), ref: Array(n - 1).fill(0), via: Array(n - 1).fill('0') } });
                     const row = M.decode(v, { radius: 1, cols: 12, rows: 1 });
                     out({ split: ['Calatayud (Zaragoza)', 'Madrid', 'Foo (Bar) (Baz)'].map(M.splitPlace),
                           via: M.route(row, 0, 11).via.map((k) => v.places[v.place[k]]),
                           few: M.viaStops(row, [3, 4, 5, 6], 0, 11).map((k) => v.places[v.place[k]]) });""")
        self.assertEqual(got["split"], [{"name": "Calatayud", "province": "Zaragoza"}, {"name": "Madrid", "province": None},
                                        {"name": "Foo (Bar)", "province": "Baz"}])
        # stops 1..10, 8 left out (named H, as the end): the capitals 2, 4, 6, 10 all, and four of the five términos
        # 1, 3, 5, 7, 9 spread out (5 goes)
        self.assertEqual(got["via"], ["B (P)", "C (P)", "D (P)", "E (P)", "F (P)", "G (P)", "I (P)", "J (P)"])
        self.assertEqual(got["few"], ["D (P)", "E (P)", "F (P)"])  # 4 and 5 are both E: named once

    def test_lens_values_and_null_reasons(self):
        got = run("""const res = M.dijkstra(net, 0);
                     const v = M.lensValues(net, res, 60);
                     out([v[0], v[1], v[3], v[10], v[20], [10, 20, 1, 55].map((c) => M.nullReason(net, res, c))]);""")
        self.assertEqual(got, [0, 2, 4, None, None, ["noroad", "ferry", None, None]])

    def test_link_values(self):
        got = run("""out([M.formatEnd(net, 0), M.formatEnd(net, 1), M.formatEnd(net, 10), M.formatEnd(net, null),
                           ['46250', '28079', 'h10', 'h1', 'h99', '99999', 'x', null].map((v) => M.parseEnd(net, v))]);""")
        self.assertEqual(got, ["28079", "h1", "h10", None, [2, 0, 10, 1, None, None, None, None]])

    def test_rounding(self):
        got = run("out([0, 59 * 60, 59.4 * 60, 59.6 * 60, 62 * 60, 63 * 60, 3725, 8 * 3600 + 100].map(M.roundMinutes));")
        self.assertEqual(got, [0, 59, 59, 60, 60, 65, 60, 480])

    def test_spread(self):
        got = run("out([M.spread([1, 2, 3], 8), M.spread(Array.from({ length: 20 }, (_, i) => i), 8)]);")
        self.assertEqual(got[0], [1, 2, 3])
        self.assertEqual(len(got[1]), 8)
        self.assertEqual(got[1], sorted(set(got[1])))

    def test_game_pairs_and_bands(self):
        got = run("""const cities = [{ name: 'a', cell: 0, x: 0, y: 0 }, { name: 'b', cell: 3, x: 70, y: 0 },
                                     { name: 'c', cell: 1, x: 10, y: 0 }, { name: 'e', cell: 20, x: 200, y: 0 },
                                     { name: 'n', cell: 55, x: 900, y: 0 }];
                     const draws = [0, 0.5, 0.999].map((r) => M.gamePair(net, cities, () => r).map((c) => c.name));
                     out({ draws, none: M.gamePair(net, cities.slice(0, 1)),
                           rates: [[100, 100], [90, 100], [115, 100], [75, 100], [130, 100], [5, 0]].map(([g, a]) => M.rate(g, a)) });""")
        self.assertEqual(got["draws"], [["a", "b"], ["b", "a"], ["b", "a"]])  # only a–b: c is too near, e across the sea
        self.assertIsNone(got["none"])
        self.assertEqual([r["band"] for r in got["rates"]], ["clavado", "clavado", "cerca", "cerca", "lejos", "lejos"])
        self.assertEqual(got["rates"][2]["err"], 15)

    def test_game_pairs_leave_from_the_citys_own_municipality(self):
        got = run("""const cities = [{ id: '28079', name: 'a', cell: 0, x: 0, y: 0 }, { id: '99999', name: 'b', cell: 3, x: 70, y: 0 },
                                     { id: '46250', name: 'c', cell: 2, x: 140, y: 0 }];
                     out([0, 0.5, 0.999].map((r) => M.gamePair(net, cities, () => r).map((c) => c.name).sort()));""")
        self.assertEqual(got, [["a", "c"]] * 3)  # b's hex leaves from another town (its link value is h3)

    def test_game_pairs_stay_within_the_slider(self):
        got = run("""const slow = structuredClone(doc);
                     slow.hops.s = slow.hops.s.map((s) => s * 200);  # 0 → 3 is now 13.9 h
                     const far = M.decode(slow, GRID);
                     const cities = [{ name: 'a', cell: 0, x: 0, y: 0 }, { name: 'b', cell: 3, x: 70, y: 0 },
                                     { name: 'c', cell: 1, x: 200, y: 0 }];
                     out([0, 0.4, 0.9].map((r) => M.gamePair(far, cities, () => r).map((c) => c.name)));""".replace("#", "//"))
        for pair in got:  # 0 → 1 takes 5.6 h, 1 → 3 8.3 h; 0 → 3 is left out
            self.assertNotEqual(sorted(pair), ["a", "b"])


@unittest.skipUnless(NODE and RUTAS.exists(), "node is not installed or rutas.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", data=("rutas", "transit"), lang: str = "es", fails: int = 0):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')},
                                     data: {json.dumps(list(data))} }} }}, null);
            const app = spainApp({json.dumps(link)});
            app.data.cities = file('cities');
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            let draws = 0, fails = {fails};
            Object.assign(app, {{ requestDraw() {{ draws++; }}, loadData: async (n) => {{
              loads.push(n);
              if (fails-- > 0) throw new Error('offline');
              return file(n);
            }} }});
            const click = (part, dataset) => els.get(part).onclick({{ target: {{ closest: () => ({{ dataset }}) }} }});
            (await import('./web/js/ext/rutas/index.js')).install(app);
            const lens = () => app.state.lens;
            const tap = (cell) => app.emit('mapclick', {{ cell, city: null }});
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const keys = Object.fromEntries(['desde', 'hasta'].map((k) => [k, app.keys.get(k)?.get() ?? null]));
            const l = app.lensById.get('coche');
            out({{ mode: app.mode, lens: lens()?.id ?? null, has: !!l, keys, loads, refreshed: app.refreshed,
                   painted: l?.values.filter((v) => v != null).length ?? null, heading: l?.heading ?? null,
                   result: els.get('[data-result]')?.innerHTML ?? null, layer: app.layers.has('rutas-linea'),
                   from: els.get('[data-place="from"]')?.textContent ?? null, to: els.get('[data-place="to"]')?.textContent ?? null,
                   tip: l?.tip?.(madridCell()) ?? null, res: typeof res === 'undefined' ? null : res,
                   dock: app.dockEl?.innerHTML ?? null }});
            function madridCell() {{ return file('cities').find((c) => c.id === '28079').cell; }}
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_on_madrid(self):
        got = self.open("#lens=coche")
        self.assertEqual((got["mode"], got["lens"], got["loads"]), ("ruta", "coche", ["rutas"]))
        self.assertEqual(got["keys"], {"desde": None, "hasta": None})
        self.assertGreater(got["painted"], 5000)
        self.assertEqual(got["heading"], "En coche desde Madrid")
        self.assertEqual(got["from"], "Madrid")
        self.assertTrue(got["layer"])
        self.assertEqual(got["tip"], "≈ 0 km desde Madrid")

    def test_another_link_leaves_the_panel_closed(self):
        # Every link sets every key, to null when absent: once the network is in, a link of another extension (no
        # lens, no desde or hasta) must not open the panel again.
        got = self.open("", "app.setLens(app.lensById.get('coche')); for (let i = 0; i < 20; i++) await tick(); const opened = app.mode;"
                            " app.setMode(null); app.setLens(null); for (let i = 0; i < 5; i++) await tick();"
                            " app.keys.get('desde').set(null); app.keys.get('hasta').set(null); const res = [opened, app.mode];")
        self.assertEqual(got["res"], ["ruta", None])

    def test_a_link_with_both_ends_and_a_tap(self):
        got = self.open("#lens=coche&desde=46250&hasta=28079")
        self.assertEqual(got["keys"], {"desde": "46250", "hasta": "28079"})
        self.assertIn("km por carretera", got["result"])
        self.assertIn("València", got["from"])
        doc = json.loads(RUTAS.read_text())
        seville = doc["cells"][doc["place"].index(doc["places"].index("Sevilla"))]
        got = self.open("#lens=coche", f"tap({seville}); const res = app.refreshed;")
        self.assertEqual(got["keys"], {"desde": None, "hasta": "41091"})
        self.assertEqual(got["res"], got["refreshed"])  # a destination does not repaint the lens
        self.assertIn("Por ", got["result"])

    def test_a_bad_value_is_ignored_and_the_islands_need_a_boat(self):
        got = self.open("#lens=coche&desde=99999")
        self.assertEqual(got["keys"]["desde"], None)
        doc = json.loads(RUTAS.read_text())
        palma = doc["cells"][doc["place"].index(doc["codes"].index("07040"))]
        got = self.open(f"#lens=coche&hasta=h{palma}")
        self.assertIn("hace falta barco", got["result"])

    def test_english(self):
        got = self.open("#lens=coche&hasta=08019", lang="en")
        self.assertEqual(got["heading"], "By car from Madrid")
        self.assertIn("km by road", got["result"])

    def test_the_game_keeps_the_route_and_hides_the_times_until_answered(self):
        got = self.open("#lens=coche&desde=46250&hasta=28079", """
            const c = app.lensById.get('coche');
            const route = els.get('[data-result]').innerHTML;
            click('[data-tabs]', { tab: 'game' });
            const asking = { painted: c.values.filter((v) => v != null).length, tip: c.tip(madridCell()),
                             label: c.null_label, question: els.get('[data-question]').textContent,
                             line: app.layers.get('rutas-linea').sig() };
            click('[data-game]', { check: '' });
            const answered = { painted: c.values.filter((v) => v != null).length, verdict: els.get('[data-verdict]').innerHTML,
                               line: app.layers.get('rutas-linea').sig() };
            click('[data-tabs]', { tab: 'route' });
            const res = { asking, answered, route, back: els.get('[data-result]').innerHTML, line: app.layers.get('rutas-linea').sig() };
        """)
        r = got["res"]
        self.assertEqual(r["asking"]["painted"], 0)
        self.assertIsNone(r["asking"]["tip"])
        self.assertEqual(r["asking"]["label"], "Responde para ver los tiempos")
        self.assertIn("¿Cuánto se tarda en coche de ", r["asking"]["question"])
        self.assertTrue(r["asking"]["line"].endswith("|false"))  # the pair's flags, no route yet
        self.assertGreater(r["answered"]["painted"], 5000)
        self.assertIn("Según el mapa:", r["answered"]["verdict"])
        self.assertIn("96 km/h en una autovía con límite 120", r["answered"]["verdict"])
        self.assertTrue(r["answered"]["line"].endswith("|true"))
        self.assertEqual(got["keys"], {"desde": "46250", "hasta": "28079"})  # the Ruta tab's ends and link stay
        self.assertEqual(r["back"], r["route"])
        self.assertNotEqual(r["line"], r["answered"]["line"])
        self.assertIn("València", got["from"])

    def test_the_route_says_how_fast_the_map_drives(self):
        got = self.open("#lens=coche&hasta=50297")
        self.assertIn("a 0,8 del límite: 96 km/h", got["result"])
        self.assertIn("van de media a 90 km/h", got["result"])

    def test_a_failed_load_says_so_and_retries(self):
        got = self.open("#lens=coche", """
            const c = app.lensById.get('coche');
            const failed = { label: c.null_label, retry: app.dockEl.innerHTML.includes('data-retry') };
            app.dockEl.querySelector('[data-retry]').onclick();
            for (let i = 0; i < 5; i++) await tick();
            const res = { failed, label: c.null_label };
        """, fails=1)
        self.assertEqual(got["res"]["failed"], {"label": "No se han podido cargar las rutas.", "retry": True})
        self.assertEqual(got["loads"], ["rutas", "rutas"])
        self.assertEqual(got["res"]["label"], "Sin tiempo en coche")
        self.assertGreater(got["painted"], 5000)

    def test_the_train_beside_the_car(self):
        got = self.open("#lens=coche&desde=46250&hasta=28079", data=("rutas", "transit", "tren_coche"))
        self.assertEqual(sorted(got["loads"]), ["rutas", "tren_coche"])
        self.assertIn("🚆 En tren: 1 h 55 min, desde València-Joaquín Sorolla", got["result"])
        self.assertIn("<b>Llega antes el tren.</b>", got["result"])
        self.assertIn("Cifras exactas", got["result"])
        self.assertIn("Coche, sin redondear:", got["result"])
        # the fold adds the time up: the journey, the straight line at access_kmh, the total; the train's credit shows
        train = json.loads((ROOT / "sites/es/data/tren_coche.json").read_text())
        self.assertIn(f"en línea recta a {train['params']['access_kmh']} km/h", got["result"])
        self.assertIn("Viaje en tren:", got["result"])
        self.assertIn("En total,", got["result"])
        self.assertIn("Origen de los datos: Renfe Operadora", got["result"])
        # a hex next to Madrid: its best station is Madrid's, so no train figure and no verdict
        got = self.open(f"#lens=coche&desde=h{train['near_to'][0]}&hasta=28079", data=("rutas", "transit", "tren_coche"))
        self.assertIn("ya es de Madrid: no hay viaje en tren que comparar", got["result"])
        self.assertNotIn("Llega antes", got["result"])
        # Bilbao → Sevilla changes at Madrid on foot between two stations of one name: the name comes once
        got = self.open("#lens=coche&desde=48020&hasta=41091", data=("rutas", "transit", "tren_coche"))
        self.assertNotRegex(got["result"], r"→ ([^;]+); a pie a \1[;.]")
        # Madrid → València: the mirror rule, to the station
        got = self.open("#lens=coche&hasta=46250", data=("rutas", "transit", "tren_coche"))
        self.assertIn(", hasta València-Joaquín Sorolla", got["result"])
        # two hexes that are neither Madrid nor two urban areas with a station
        got = self.open("#lens=coche&desde=46250&hasta=07040", data=("rutas", "transit", "tren_coche"))
        self.assertNotIn("En tren", got["result"])
        got = self.open("#lens=coche&desde=46250&hasta=50297", data=("rutas", "transit", "tren_coche"))
        self.assertIn("En tren:", got["result"])  # València → Zaragoza: the pair table
        doc = json.loads(RUTAS.read_text())
        areas = {c["cell"] for c in json.loads((ROOT / "sites/es/data/cities.json").read_text())}
        plain = next(c for k, c in enumerate(doc["cells"]) if c not in areas and not doc["codes"][doc["place"][k]])
        got = self.open(f"#lens=coche&desde=46250&hasta=h{plain}", data=("rutas", "transit", "tren_coche"))
        self.assertIn("El tren se compara desde y hasta Madrid", got["result"])

    def test_the_day_trip_under_the_train(self):
        data = ("rutas", "transit", "tren_coche", "ida_vuelta")
        # Sevilla → Córdoba: the first train out arrives at 06:45, the last one back leaves at 23:03
        got = self.open("#lens=coche&desde=41091&hasta=14021", data=data)
        self.assertEqual(sorted(got["loads"]), ["ida_vuelta", "rutas", "tren_coche"])
        result = got["result"]
        # its own block, under its label, after the train's verdict
        self.assertIn('<p><b>Llega antes el tren.</b></p><div class="rt-daytrip"><p class="rt-daytrip-head">Ida y vuelta</p>',
                      result)
        self.assertIn("<p><b>Da para ir y volver en el día.</b></p><p>Con el primer tren de ida y el último de vuelta, "
                      "pasarías allí", result)
        self.assertLess(result.index("ir y volver"), result.index("Cifras exactas"))
        self.assertEqual(result.count("<details"), 1)  # the exact times go in the train row's fold
        out = "Para ir y volver en el día, la ida que llega antes sale a las 06:05 y llega a las 06:45."
        self.assertIn(out, result)
        self.assertIn("La última vuelta sale a las 23:03 y llega a las 23:57.", result)
        self.assertIn("Tiempo allí: 16 h 18 min.", result)
        # right after the train row's times, before every rule
        self.assertLess(result.index("Coche, sin redondear"), result.index(out))
        self.assertLess(result.index(out), result.index("Hacia Madrid, el tren es el de la lente"))
        self.assertLess(result.index("Hacia Madrid, el tren es el de la lente"), result.index("entre estaciones de los dos municipios"))
        # Madrid → Almería: the last train back leaves before the first one out arrives
        got = self.open("#lens=coche&hasta=04013", data=data)
        self.assertIn("<b>No da para ir y volver en el día.</b></p><p>El último tren de vuelta sale antes de que llegue "
                      "el primero de ida.", got["result"])
        # Madrid → Vado-Cervera: the way back leaves as the way out arrives, on the same Regional 71891 going on
        got = self.open("#lens=coche&desde=28079&hasta=h3395", data=data)
        self.assertIn("<b>No da para ir y volver en el día.</b></p><p>El último tren de vuelta sale menos de 10 minutos "
                      "después de que llegue el primero de ida: no da tiempo a cambiar de tren.", got["result"])
        self.assertNotIn("Tiempo allí", got["result"])
        # English
        got = self.open("#lens=coche&desde=41091&hasta=14021", data=data, lang="en")
        self.assertIn('<p class="rt-daytrip-head">There and back</p>', got["result"])
        self.assertIn("A day trip there and back works.", got["result"])
        # without the file the train row is as it was
        got = self.open("#lens=coche&desde=41091&hasta=14021", data=data[:3])
        self.assertNotIn("ir y volver", got["result"])
        self.assertNotIn("ida_vuelta", got["loads"])

    def test_the_train_or_car_game_hides_the_times_until_answered(self):
        got = self.open("#lens=coche&desde=46250&hasta=28079", """
            const c = app.lensById.get('coche');
            const tabs = app.dockEl.innerHTML.includes('data-tab="duel"');
            click('[data-tabs]', { tab: 'duel' });
            const asking = { painted: c.values.filter((v) => v != null).length, tip: c.tip(madridCell()),
                             question: els.get('[data-duel-question]').textContent, line: app.layers.get('rutas-linea').sig() };
            click('[data-duel]', { choose: 'train' });
            const answered = { painted: c.values.filter((v) => v != null).length, verdict: els.get('[data-duel-verdict]').innerHTML,
                               tally: els.get('[data-duel-tally]').textContent, line: app.layers.get('rutas-linea').sig() };
            click('[data-duel]', { choose: 'car' });  // a second answer to the same pair counts for nothing
            const again = els.get('[data-duel-tally]').textContent;
            click('[data-tabs]', { tab: 'route' });
            const res = { tabs, asking, answered, again, back: c.values.filter((v) => v != null).length };
        """, data=("rutas", "transit", "tren_coche"))
        r = got["res"]
        self.assertTrue(r["tabs"])
        self.assertIn("cl-tabs cl-tabs-3", got["dock"])
        self.assertEqual(r["asking"]["painted"], 0)
        self.assertIsNone(r["asking"]["tip"])
        self.assertRegex(r["asking"]["question"], r"^De .+ a .+, ¿qué llega antes, el tren o el coche\?$")
        self.assertTrue(r["asking"]["line"].endswith("|false"))
        self.assertGreater(r["answered"]["painted"], 5000)
        self.assertRegex(r["answered"]["verdict"], r"(Bien|No): llega antes el (tren|coche)\.")
        self.assertIn("En tren:", r["answered"]["verdict"])
        self.assertIn("En coche:", r["answered"]["verdict"])
        self.assertTrue(r["answered"]["line"].endswith("|true"))
        self.assertEqual(r["answered"]["tally"], r["again"])
        self.assertIn("En esta visita, 1 pareja.", r["again"])
        self.assertGreater(r["back"], 5000)
        self.assertEqual(got["keys"], {"desde": "46250", "hasta": "28079"})  # the Ruta tab's ends stay

    def test_no_train_tab_without_the_file(self):
        got = self.open("#lens=coche", "const res = app.dockEl.innerHTML.includes('data-tab=\"duel\"');")
        self.assertFalse(got["res"])

    def test_nothing_without_the_file(self):
        got = self.open("#lens=coche", data=("transit",))
        self.assertFalse(got["has"])
        self.assertEqual(got["loads"], [])


if __name__ == "__main__":
    unittest.main()
