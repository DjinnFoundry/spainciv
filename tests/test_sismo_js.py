"""«¿Aguanta tu casa?» in the browser: the rules (web/js/ext/sismo/model.js) against the builder's
(pipeline/build/spain_sismo.py) on the real file, every panel sentence against the game-copy rules (DECISIONS A129)
in both languages, no sentence that joins the ground and the houses (A273), and the extension
(web/js/ext/sismo/index.js) installed on Spain's data and opened from links: both lenses, the cut in the URL, a cut
change that only refreshes the lens, a hex's card, the tooltips, and a map without the file. Run with node; skipped
without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/sismo.json"
GROUND = re.compile(r"\bg\b|suelo|ground|IGN|acelera", re.IGNORECASE)
HOUSES = re.compile(r"vivienda|homes?\b|casas?\b|houses?\b|constru|built", re.IGNORECASE)


def model(body: str, lang: str = "es"):
    head = f"""
import {{ readFileSync }} from 'node:fs';
import {{ setCountry }} from './web/js/app/country.js';
setCountry({{ country: {{ id: 'es', lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['sismo'] }} }}, null);
const M = await import('./web/js/ext/sismo/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = JSON.parse(readFileSync('sites/es/data/sismo.json', 'utf8'));
"""
    res = subprocess.run([NODE, "--input-type=module", "-e", head + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def py_share(doc, unit, cut):
    total = sum(unit["principal"])
    return sum(v for b, v in zip(doc["bands"], unit["principal"]) if b["to"] < cut) / total if total else None


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or sismo.json not built")
class ModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(BUILT.read_text())

    def test_share_before_a_cut_matches_python(self):
        picks = list(range(0, len(self.doc["units"]), len(self.doc["units"]) // 10))[:10]
        got = model(f"out({json.dumps(picks)}.map((k) => doc.cuts.map((c) => M.share(doc, doc.units[k], c))));")
        for k, row in zip(picks, got):
            for c, v in zip(self.doc["cuts"], row):
                self.assertAlmostEqual(v, py_share(self.doc, self.doc["units"][k], c), places=12)

    def test_half_edge_and_default_cut_agree_with_the_builder(self):
        from pipeline.build.spain_sismo import default_cut
        bands = [{"from": b["from"], "to": b["to"]} for b in self.doc["bands"]]
        got = model("out([M.halfEdge(doc, doc.spain), doc.units.map((u) => M.halfEdge(doc, u))]);")
        self.assertEqual(got[0], self.doc["default_cut"])
        self.assertEqual(got[1], [default_cut(u["principal"], bands) for u in self.doc["units"]])

    def test_rounded_pga(self):
        got = model("out([0.192, 0.26, 0.0146, 0.04, 0.249].map((x) => [M.roundG(x), M.gText(x, 'es'), M.gText(x, 'en')]));")
        self.assertEqual(got, [[0.2, "0,2", "0.2"], [0.26, "0,26", "0.26"], [0.015, "0,015", "0.015"],
                               [0.04, "0,04", "0.04"], [0.25, "0,25", "0.25"]])

    def test_strongest_first_then_by_date(self):
        got = model("out(M.byIntensity(doc.quakes).slice(0, 3).map((q) => [q.int, q.place, q.date]));")
        self.assertEqual({g[0] for g in got}, {"IX-X"})
        self.assertEqual([g[2] for g in got], sorted(g[2] for g in got))
        self.assertIn("Torrevieja.A", [g[1] for g in got])
        self.assertIn("Arenas del Rey.GR", [g[1] for g in got])
        lorca = [q for q in self.doc["quakes"] if q["id"] == "1060340"]
        self.assertEqual(len(lorca), 1)
        tip = model(f"out(M.quakeTip(doc, {lorca[0]['cell']}));")
        self.assertIn("2011 (VII)", tip)

    def test_sentences_follow_the_game_copy_rules_and_never_join_ground_and_houses(self):
        cells = [q["cell"] for q in self.doc["quakes"][::10]]
        for lang in ("es", "en"):
            got = model(f"""const cells = {json.dumps(cells)};
              out([...cells.map((c) => M.groundLine(doc, c, '{lang}')),
                   ...doc.cuts.map((c) => M.spainLine(doc, c, '{lang}')),
                   ...doc.units.slice(0, 40).flatMap((u) => [doc.default_cut, 1961].map((c) => M.housesLine(doc, u, c, '{lang}')))]);""",
                        lang=lang)
            self.assertGreater(len(got), 60)
            for text in filter(None, got):
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    for sentence in re.split(r"(?<=\.)\s", text):
                        self.assertFalse(GROUND.search(sentence) and HOUSES.search(sentence), sentence)

    def test_the_panel_strings_never_join_ground_and_houses(self):
        for part in ("es/sismo.js", "en/sismo.js"):
            for line in (ROOT / "web/js/i18n" / part).read_text().splitlines():
                key = line.split(":")[0]
                if not any(k in key for k in ("site.ground", "site.half", "site.share", "spain\"")):
                    continue
                with self.subTest(line=line):
                    self.assertFalse(GROUND.search(line.split(":", 1)[1]) and HOUSES.search(line.split(":", 1)[1]))


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or sismo.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es", data=("sismo",)):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: {json.dumps(list(data))} }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], overlays = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            const handlers = [];
            const on = app.on;
            app.on = (type, f) => (type === 'mapclick' && handlers.push(f), on.call(app, type, f));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), fileL(n)), cam: {{ scale: 1 }},
                                  registerOverlay: (o) => (overlays.push(o.id), () => overlays.splice(overlays.indexOf(o.id), 1)),
                                  setHighlight(h) {{ app.state.highlight = h; }}, fitBounds() {{}},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            let hashUpdates = 0;
            app.hash.update = () => hashUpdates++;
            const added = [];
            const addLens = app.addLens;
            app.addLens = (l, o) => (added.push([l.id, l.group, o?.after ?? null]), addLens.call(app, l, o));
            (await import('./web/js/ext/sismo/index.js')).install(app);
            const lens = () => app.state.lens;
            const click = (cell) => handlers.some((f) => f({{ cell, city: null }}));
            const cellOf = (fips, code) => app.w.raw.owner.findIndex((o, i) => o >= 0 && app.w.raw.states[o].fips === fips
              && (!code || app.w.raw.counties[app.w.raw.county[i]]?.geoid === code));
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, key: app.keys.get('sismo_corte')?.get() ?? null, loads, added,
                   overlays, painted: lens()?.values.filter((v) => v != null).length ?? null, name: lens()?.name ?? null,
                   hashUpdates, site: els.get('[data-site]')?.innerHTML ?? null, refreshed: app.refreshed,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_both_lenses_go_after_their_anchors(self):
        got = self.open("#lens=sismo")
        self.assertEqual(got["added"], [["sismo", "hazards", "wildfires"], ["viviendas_antes", "life", "homeownership"]])
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["key"]), ("sismo", "sismo", ["sismo"], None))
        self.assertGreater(got["painted"], 5000)
        self.assertEqual(got["overlays"], ["sismo-quakes"])
        self.assertIn("Torrevieja", got["site"])

    def test_the_houses_lens_from_a_link_with_a_cut(self):
        got = self.open("#lens=viviendas_antes&sismo_corte=1961")
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("sismo", "viviendas_antes", "1961"))
        self.assertEqual(got["name"], "Viviendas anteriores a 1961")
        self.assertIn("1961", got["site"])
        got = self.open("#lens=viviendas_antes&sismo_corte=1962")
        self.assertIsNone(got["key"])
        self.assertEqual(got["name"], "Viviendas anteriores a 1981")

    def test_a_cut_change_only_refreshes_the_lens(self):
        got = self.open("#lens=viviendas_antes", """
            const before = app.refreshed, values = lens().values;
            app.dockEl.querySelector('[data-cuts]').onclick({ target: { closest: (s) => (s === '[data-cut]' ? { dataset: { cut: '1971' } } : null) } });
            var res = [app.refreshed - before, lens().values !== values, lens().name];""")
        self.assertEqual(got["res"], [1, True, "Viviendas anteriores a 1971"])
        self.assertEqual(got["key"], "1971")

    def test_the_switch_keeps_the_panel_open(self):
        got = self.open("#lens=sismo", """
            app.dockEl.querySelector('[data-switch]').onclick({ target: { closest: (s) => (s === '[data-lens]' ? { dataset: { lens: 'viviendas_antes' } } : null) } });
            for (let i = 0; i < 5; i++) await tick();""")
        self.assertEqual((got["mode"], got["lens"]), ("sismo", "viviendas_antes"))

    def test_a_hex_card_keeps_ground_and_houses_apart(self):
        doc = json.loads(BUILT.read_text())
        cell = next(q["cell"] for q in doc["quakes"] if q["id"] == "1060340")  # Lorca 2011
        got = self.open("#lens=sismo", f"var res = [click({cell}), lens().tip({cell})];")
        self.assertTrue(got["res"][0])
        site = got["site"]
        self.assertIn("Lorca", site)
        self.assertIn("El suelo", site)
        self.assertIn("Las casas", site)
        self.assertIn("NE LORCA.MU", site)
        self.assertIn("2011 (VII)", got["res"][1])

    def test_the_houses_tooltip_names_the_unit(self):
        for lang, word in (("es", "Resto de la provincia de Murcia"), ("en", "Rest of the province of Murcia")):
            got = self.open("#lens=viviendas_antes", """
                const i = app.w.raw.owner.findIndex((o, j) => o >= 0 && app.w.raw.states[o].fips === '30'
                  && !['30016', '30024', '30027', '30030'].includes(app.w.raw.counties[app.w.raw.county[j]]?.geoid));
                var res = lens().tip(i);""", lang=lang)
            self.assertTrue(got["res"].startswith(word), got["res"])
            self.assertRegex(got["res"], r"\d+\s?%")

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        got = self.open("#lens=sismo", "click(cellOf('03')); var res = [app.dockEl.innerHTML, els.get('[data-site]').innerHTML, els.get('[data-exact]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")

    def test_a_map_without_the_file_gets_no_lens_and_no_request(self):
        got = self.open("#lens=sismo", data=())
        self.assertEqual((got["added"], got["loads"], got["mode"]), ([], [], None))


if __name__ == "__main__":
    unittest.main()
