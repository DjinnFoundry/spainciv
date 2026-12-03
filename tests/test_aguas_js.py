"""The bathing-water lens in the browser: the rules (web/js/ext/aguas/model.js) on made-up points and on Spain's
aguas.json, and the extension (web/js/ext/aguas/index.js) installed on Spain's data and opened from links: the panel,
the filter in the URL, the hex, empty-hex and point tooltips in both languages, and the panel's sentences under the
game-copy rules (DECISIONS A128, A129). Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest
from collections import Counter

from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
FILE = ROOT / "sites/es/data/aguas.json"

RULES = """
import { setCountry } from './web/js/app/country.js';
setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', data: [] } }, null);
const M = await import('./web/js/ext/aguas/model.js');
const out = (x) => console.log(JSON.stringify(x));
const pt = (k, cell, cls, kind = 0, cls2024 = null, name = 'P' + k) => ({ k, code: 'C' + k, name, place: 'Adra (Almería)', kind,
  x: k, y: 0, cell, cls, cls2024, samples: 0, first: null, last: null });
const list = [pt(0, 5, 0), pt(1, 5, 2, 1), pt(2, 7, 4), pt(3, 7, 4), pt(4, 9, 4), pt(5, 9, 0, 1), pt(6, 9, 3, 0, 1)];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", RULES + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class RulesTest(unittest.TestCase):
    def test_a_hex_takes_its_worst_class(self):
        got = run("out([M.hexValues(list, 10), [[0, 1], [0, 4], [4, 4], [2, 3, 0], []].map(M.worst)]);")
        # «sin clasificar» (4) only where a hex has nothing else
        self.assertEqual(got[0], [None] * 5 + [2, None, 4, None, 3])
        self.assertEqual(got[1], [1, 0, 4, 3, None])

    def test_the_filter_and_the_url(self):
        got = run("out([M.shown(list, 'mar').map((p) => p.k), M.shown(list, 'interior').map((p) => p.k), M.shown(list, 'todas').length, "
                  "['todas', 'mar', 'interior', 'Mar', 'rio', '', null].map(M.parseFilter), M.hexValues(M.shown(list, 'interior'), 10)]);")
        self.assertEqual(got[:3], [[0, 2, 3, 4, 6], [1, 5], 7])
        self.assertEqual(got[3], ["todas", "mar", "interior", None, None, None, None])
        self.assertEqual(got[4], [None] * 5 + [2, None, None, None, 0])

    def test_the_worst_drawn_last_and_listed_first(self):
        got = run("out([M.drawOrder(list).map((p) => p.cls), [...M.byCell(list).get(9)].map((p) => p.cls)]);")
        self.assertEqual(got[0], [4, 4, 4, 0, 0, 2, 3])
        self.assertEqual(got[1], [3, 0, 4])

    def test_why_off_the_map_takes_the_distance_from_the_file(self):
        got = run("const doc = { rules: { muni_km: 5, station_km: 7.5 } };"
                  "out(['municipality', 'province', 'coords'].map((w) => M.whyText(doc, w)));")
        self.assertEqual(got, ["a más de 5 km de su municipio", "ningún hexágono de tierra de su provincia a menos de 7,5 km",
                               "sin coordenadas válidas en los datos del Ministerio"])

    def test_the_change_from_the_season_before(self):
        got = run("out([[0, 1], [3, 1], [1, 1], [1, null], [4, 0], [0, 4]].map(([c, b]) => M.changeText(pt(0, 0, c, 0, b), 2024)));")
        self.assertEqual(got, ["Subió desde buena, su nota de 2024", "Bajó desde buena, su nota de 2024", None, None,
                               "Su nota de 2024: excelente", "Su nota de 2024: sin clasificar"])


@unittest.skipUnless(NODE and FILE.exists(), "node is not installed or aguas.json not built")
class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cls.en = json.loads((ROOT / "sites/es/data/aguas.en.json").read_text())

    def open(self, link: str, then: str = "", lang: str = "es", data=("aire", "chimeneas", "aguas"), phone=False,
             fail=False):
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
            app.phone = {json.dumps(phone)};
            const els = new Map(), loads = [], fits = [], overlays = new Map();
            const tipEl = {{ innerHTML: '', hidden: true, style: {{}}, getBoundingClientRect: () => ({{ width: 100, height: 40 }}) }};
            Object.assign(globalThis.document, {{ getElementById: (id) => (id === 'tooltip' ? tipEl : null) }});
            globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, cam: {{ scale: 1 }}, loadData: async (n) => (loads.push(n), {json.dumps(fail)} ? Promise.reject(new Error('blocked')) : fileL(n)),
                                 fitBounds: (...a) => fits.push(a), registerOverlay: (o) => overlays.set(o.id, o), hitCity: () => null }});
            for (const ext of ['aire', 'chimeneas', 'aguas']) (await import(`./web/js/ext/${{ext}}/index.js`)).install(app);
            const L = app.lensById.get('aguas_bano');
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const order = [...app.lensById.keys()];
            const counts = els.get('[data-counts]')?.innerHTML ?? '';
            out({{ mode: app.mode, lens: app.state.lens?.id ?? null, agua: app.keys.get('agua')?.get() ?? null, loads,
                   installed: !!L, values: L?.values ?? null, layer: !!app.layers.get('bathing_points'),
                   counts: [...counts.matchAll(/<p>([^<]*)<\\/p>/g)].map((m) => m[1]),
                   ficha: els.get('[data-ficha]')?.innerHTML ?? null, poor: els.get('[data-poor]')?.innerHTML ?? null,
                   off: els.get('[data-off]')?.innerHTML ?? null, rules: els.get('[data-rules]')?.innerHTML ?? null,
                   after: order.slice(order.indexOf('chimeneas_ch4'), order.indexOf('chimeneas_ch4') + 2),
                   emoji: L?.emoji ?? null, others: [...app.lensById.values()].filter((o) => o !== L).map((o) => o.emoji),
                   cats: L?.categories?.map((c) => c.name) ?? null, note: L?.note ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def worst_per_hex(self, kinds=(0, 1)):
        pts = self.doc["points"]
        by = {}
        for k, c in enumerate(pts["cell"]):
            if pts["kind"][k] in kinds:
                by.setdefault(c, set()).add(pts["class"][k])
        return {c: next((x for x in (3, 2, 1, 0) if x in s), 4) for c, s in by.items()}

    def test_the_lens_opens_the_panel_and_paints_the_worst_of_each_hex(self):
        got = self.open("#lens=aguas_bano")
        self.assertEqual((got["mode"], got["lens"], got["agua"], got["loads"]), ("aguas", "aguas_bano", None, ["aguas"]))
        self.assertEqual(got["after"], ["chimeneas_ch4", "aguas_bano"])
        want = self.worst_per_hex()
        self.assertEqual({c: v for c, v in enumerate(got["values"]) if v is not None}, want)
        self.assertTrue(got["layer"])
        self.assertEqual(got["cats"], ["Excelente", "Buena", "Suficiente", "Insuficiente", "Sin clasificar"])
        # its own icon: 🏖️ is Bandera Azul, 🌊 «¿A cuánto la playa?»
        self.assertEqual(got["emoji"], "🏊")
        self.assertNotIn("🏊", got["others"])
        self.assertIn("convención de este mapa", got["note"])
        self.assertIn("Bandera Azul", got["note"])

    def test_no_install_without_the_file(self):
        got = self.open("#lens=aguas_bano", data=("aire", "chimeneas"))
        self.assertFalse(got["installed"])
        self.assertFalse(got["layer"])
        self.assertEqual(got["loads"], [])

    def test_a_filter_in_the_link(self):
        got = self.open("#lens=aguas_bano&agua=mar")
        self.assertEqual((got["mode"], got["lens"], got["agua"]), ("aguas", "aguas_bano", "mar"))
        self.assertEqual({c: v for c, v in enumerate(got["values"]) if v is not None}, self.worst_per_hex((0,)))
        sea = self.doc["totals"]["2025"]["sea"]
        self.assertIn(f">{sea['insuficiente']}<", got["ficha"].replace(".", ""))  # the fold keeps every class's figures
        poor_sea = [k for k, c in enumerate(self.doc["points"]["class"]) if c == 3 and self.doc["points"]["kind"][k] == 0]
        self.assertEqual(got["poor"].count("<li>"), len(poor_sea))
        got = self.open("#agua=interior")  # the filter alone opens the lens
        self.assertEqual((got["mode"], got["lens"], got["agua"]), ("aguas", "aguas_bano", "interior"))
        for link in ("#lens=aguas_bano&agua=rio", "#lens=density&agua=mar"):
            with self.subTest(link=link):
                self.assertIsNone(self.open(link)["agua"])

    def test_the_panel_counts_follow_the_game_copy_rules(self):
        for lang in ("es", "en"):
            for link in ("#lens=aguas_bano", "#lens=aguas_bano&agua=interior"):
                with self.subTest(lang=lang, link=link):
                    got = self.open(link, lang=lang)
                    self.assertEqual(len(got["counts"]), 5)
                    for s in got["counts"]:
                        self.assertEqual(web_problems(s.replace("&nbsp;", " "), lang), [], s)
        got = self.open("#lens=aguas_bano")
        self.assertEqual(got["counts"][0], "Unos dos mil puntos con agua excelente, menos que en 2024.")  # 1989 against 2010
        self.assertEqual(got["counts"][3], "Casi cincuenta puntos con agua insuficiente, más que en 2024.")

    def test_the_fold_has_the_exact_figures(self):
        got = self.open("#lens=aguas_bano")
        tot = self.doc["totals"]
        cells = [int(x.replace(".", "")) for x in re.findall(r"<td>([\d.]+)</td>", got["ficha"])]
        rows = [cells[k:k + 4] for k in range(0, len(cells), 4)]
        self.assertEqual(rows[0], [1844, 145, 1989, 2010])  # excellent: Tabla 39 and the season before
        self.assertEqual(rows[-1][2], 2296)  # every point of Tabla 39
        self.assertEqual(rows[3][2], tot["2025"]["sea"]["insuficiente"] + tot["2025"]["inland"]["insuficiente"])
        self.assertIn("Tablas 37 a 40", got["ficha"])
        self.assertIn("antilog(μ + 1,65σ)", got["rules"])
        self.assertIn("<td>100</td><td>250</td>", got["rules"])  # sea, excellent
        self.assertIn("<td>330</td><td>900</td>", got["rules"])  # inland, sufficient
        self.assertIn("Formentera", got["off"])  # off the map, named, never drawn
        # the rule's sources as short links, never a bare URL that would widen the panel on a phone
        self.assertIn('<a href="https://www.boe.es/buscar/act.php?id=BOE-A-2007-18581" target="_blank" rel="noopener">'
                      "Texto del RD 1341/2007 (BOE)</a>", got["rules"])
        self.assertIn("Criterios de la Bandera Azul de 2024 (PDF)</a>", got["rules"])
        self.assertNotIn("https://", re.sub(r'href="[^"]*"', "", got["rules"]))
        self.assertIn("o 12 cuando la temporada dura ocho semanas o menos", got["rules"])

    def test_under_a_filter_a_hex_tells_what_it_hides(self):
        pts, near = self.doc["points"], self.doc["near"]
        kinds = {}
        for k, c in enumerate(pts["cell"]):
            kinds.setdefault(c, set()).add(pts["kind"][k])
        inland_only = next(c for c, ks in kinds.items() if ks == {1})
        sea_only = next(c for c, ks in kinds.items() if ks == {0})
        # an empty hex whose nearest point is inland, and one whose nearest is at sea
        empty_inland = next(c for c, k in enumerate(near["point"]) if k is not None and c not in kinds and pts["kind"][k] == 1)
        empty_sea = next(c for c, k in enumerate(near["point"]) if k is not None and c not in kinds and pts["kind"][k] == 0)
        for lang, only_inland, only_sea, none_sea in (
                ("es", "Aquí solo hay puntos de aguas interiores", "Aquí solo hay puntos de mar", "Ningún punto de mar en este hexágono"),
                ("en", "Only inland water points here", "Only sea points here", "No sea point in this hex")):
            with self.subTest(lang=lang):
                got = self.open("#lens=aguas_bano&agua=mar", lang=lang, then=f"""
                    const res = {{ inland: L.tip({inland_only}), emptyInland: L.tip({empty_inland}), emptySea: L.tip({empty_sea}),
                                  none: L.null_label }};
                    app.keys.get('agua').set('interior');
                    for (let i = 0; i < 3; i++) await tick();
                    res.sea = L.tip({sea_only});
                """)["res"]
                self.assertEqual(got["inland"], [only_inland])  # not «the nearest, 0 km: …», the point the filter hides
                self.assertEqual(got["emptyInland"], [])  # the nearest is inland: not named under «Mar»
                self.assertEqual(len(got["emptySea"]), 2)  # where the nearest point is, then the point
                self.assertEqual(got["none"], none_sea)
                self.assertEqual(got["sea"], [only_sea])

    def test_an_unclassified_point_has_no_four_season_source_line(self):
        pts = self.doc["points"]
        k = pts["class"].index(4)
        got = self.open("#lens=aguas_bano", then=f"""
            const layer = app.layers.get('bathing_points');
            const AM = await import('./web/js/ext/aguas/model.js');
            const res = layer.tooltip(AM.points(fileL('aguas'))[{k}]);
        """)["res"]
        self.assertIn("<b>Nota de 2025: sin clasificar</b>", got)
        self.assertNotIn("muestras de 2022 a 2025", got)
        # the rule it misses, cited, with no guess at the cause
        self.assertTrue(got.endswith('<span class="muted">Sin nota hasta reunir 16 muestras, o 12 con temporadas de ocho '
                                     'semanas o menos o en zonas de acceso limitado (RD 1341/2007, art. 11.3 y Anexo IV)</span>'), got)

    def test_a_failed_load_says_so_in_the_panel_and_the_tooltip(self):
        got = self.open("#lens=aguas_bano", fail=True, then="const res = { dock: app.dockEl.innerHTML, none: L.null_label, refreshed: app.refreshed };")
        self.assertIn("No se han podido cargar las aguas de baño.", got["res"]["dock"])
        self.assertEqual(got["res"]["none"], "No se han podido cargar las aguas de baño.")  # no longer «Cargando…»
        self.assertGreater(got["res"]["refreshed"], 0)

    def test_the_off_map_reasons_use_the_files_distances(self):
        got = self.open("#lens=aguas_bano")
        km = self.doc["rules"]["station_km"]
        self.assertIn(f"ningún hexágono de tierra de su provincia a menos de {km:g} km", got["off"])

    def test_closing_the_panel_forgets_the_filter(self):
        got = self.open("#lens=aguas_bano&agua=mar", then="""
            app.setMode(null);
            for (let i = 0; i < 3; i++) await tick();
            app.keys.get('agua').set('rio');
            app.setMode('aguas');
            for (let i = 0; i < 3; i++) await tick();
            const res = { agua: app.keys.get('agua').get() };
        """)
        self.assertIsNone(got["res"]["agua"])  # an unknown filter after Esc opens on every point, not the old «Mar»
        self.assertEqual({c: v for c, v in enumerate(got["values"]) if v is not None}, self.worst_per_hex())

    def test_the_clicked_poor_row_is_current_and_the_key_does_not_repeat_the_title(self):
        pts = self.doc["points"]
        code = next(c for k, c in enumerate(pts["code"]) if pts["class"][k] == 3)
        got = self.open("#lens=aguas_bano", phone=True, then=f"""
            const rows = () => els.get('[data-poor]').querySelectorAll('[data-code]')
              .filter((b) => b.attrs['aria-current'] === 'true').map((b) => b.dataset.code);
            els.get('[data-poor]').onclick({{ target: {{ closest: () => ({{ dataset: {{ code: {json.dumps(code)} }} }}) }} }});
            const res = {{ picked: rows(), key: els.get('.pk-cap').textContent }};
            app.keys.get('agua').set('interior');
            for (let i = 0; i < 3; i++) await tick();
            res.after = rows();
        """)["res"]
        self.assertEqual(got["picked"], [code])
        self.assertEqual(got["after"], [])  # another filter: nothing picked
        self.assertEqual(got["key"], "Peor nota de cada hexágono")

    def tips(self, lang):
        pts = self.doc["points"]
        cells = Counter(pts["cell"])
        crowded = max(cells, key=cells.get)
        changed = next(k for k in range(len(pts["code"])) if pts["class_2024"][k] is not None
                       and pts["class_2024"][k] < pts["class"][k] < 4)
        empty = next(c for c, k in enumerate(self.doc["near"]["point"]) if k is not None and c not in cells)
        return self.open("#lens=aguas_bano", lang=lang, then=f"""
            const layer = app.layers.get('bathing_points');
            const AM = await import('./web/js/ext/aguas/model.js');
            const p = AM.points(fileL('aguas'))[{changed}];
            const res = {{ crowded: L.tip({crowded}), empty: L.tip({empty}), mark: layer.tooltip(p), n: {cells[crowded]},
                          touch: layer.click(p, {{ pointerType: 'touch', x: 1, y: 2 }}), shown: tipEl.innerHTML,
                          hit: layer.hit(p.x, p.y, 20)?.code ?? null, z: layer.z }};
            const scrolled = [];
            app.dockEl.querySelector('[data-pick]').scrollIntoView = (o) => scrolled.push(o);
            els.get('[data-poor]').onclick({{ target: {{ closest: () => ({{ dataset: {{ code: p.code }} }}) }} }});
            res.card = els.get('[data-pick]').innerHTML;
            res.fits = fits.length;
            res.scrolled = scrolled;
            res.dock = app.dockEl.innerHTML;
        """)["res"] | {"empty_cell": empty, "changed": changed}

    def test_tooltips_in_spanish(self):
        got = self.tips("es")
        pts, k = self.doc["points"], got["changed"]
        self.assertEqual(len(got["crowded"]), 4)
        self.assertRegex(got["crowded"][0], r"^.+: (excelente|buena|suficiente|insuficiente|sin clasificar)$")
        self.assertEqual(got["crowded"][3], f"y {got['n'] - 3} puntos más")
        near = self.doc["near"]["point"][got["empty_cell"]]
        # the lens's null_label already says the hex has none: the line starts at the nearest
        km, kind = self.doc["near"]["km"][got["empty_cell"]], ("en el mar", "en aguas interiores")[pts["kind"][near]]
        self.assertEqual(got["empty"][0], f"El punto más cercano, a {km} km, está {kind}:")
        self.assertTrue(got["empty"][1].startswith(f"{pts['name'][near]}, {self.doc['places'][pts['municipality'][near]]}: "),
                        got["empty"])
        self.assertIn(f"<b>{pts['name'][k]}</b>", got["mark"])
        self.assertIn("Bajó desde ", got["mark"])
        self.assertIn("Nota de 2025: ", got["mark"])
        self.assertIn("Nota del Ministerio de Sanidad con las muestras de 2022 a 2025", got["mark"])
        if pts["samples"][k] > 1:
            self.assertRegex(got["mark"], r"\d+ muestras en 2025, del \d+ de \w+ al \d+ de \w+")
        self.assertTrue(got["touch"])
        self.assertEqual(got["shown"], got["mark"])
        self.assertEqual(got["card"], got["mark"])
        self.assertEqual(got["fits"], 1)
        # the card sits above the list of poor points, under the counts, and is scrolled into view
        self.assertLess(got["dock"].index("data-pick"), got["dock"].index("data-poor"))
        self.assertGreater(got["dock"].index("data-pick"), got["dock"].index("data-counts"))
        self.assertEqual(got["scrolled"], [{"block": "nearest"}])
        self.assertEqual(got["hit"], pts["code"][k])
        self.assertGreater(got["z"], 68)

    def test_tooltips_in_english(self):
        got = self.tips("en")
        self.assertEqual(got["crowded"][3], f"and {got['n'] - 3} more points")
        self.assertRegex(got["empty"][0], r"^The nearest point, \d+ km away, is (at sea|in inland water):$")
        self.assertIn("Down from ", got["mark"])
        self.assertIn("2025 class: ", got["mark"])
        self.assertIn("Class set by the Ministry of Health from the samples of 2022 to 2025", got["mark"])


if __name__ == "__main__":
    unittest.main()
