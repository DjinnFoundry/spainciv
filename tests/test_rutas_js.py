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
                           M.placeName(net, 1, (n) => `término de ${n}`), M.placeName(net, 0, (n) => n)]);""")
        self.assertTrue(got[0]["same"] and got[0]["borrowedB"])
        self.assertTrue(got[1]["unreachable"])
        self.assertTrue(got[2]["borrowedA"])
        self.assertEqual(got[2]["chain"], [0, 1, 2, 3])
        self.assertIsNone(got[3])
        self.assertEqual(got[4:], ["término de B", "A"])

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
    def open(self, link: str, then: str = "", data=("rutas", "transit"), lang: str = "es"):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')},
                                     data: {json.dumps(list(data))} }} }}, null);
            const app = spainApp({json.dumps(link)});
            app.data.cities = file('cities');
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            let draws = 0;
            Object.assign(app, {{ requestDraw() {{ draws++; }}, loadData: async (n) => (loads.push(n), file(n)) }});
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
                   tip: l?.tip?.(madridCell()) ?? null, res: typeof res === 'undefined' ? null : res }});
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

    def test_nothing_without_the_file(self):
        got = self.open("#lens=coche", data=("transit",))
        self.assertFalse(got["has"])
        self.assertEqual(got["loads"], [])


if __name__ == "__main__":
    unittest.main()
