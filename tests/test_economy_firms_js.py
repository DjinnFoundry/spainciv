"""The Economy advisor's «Empresas activas» section (web/js/ext/advisors/views/economyFirms.js, DECISIONS A388): nothing
at all on a map without data/empresas.json (the US), the bars and the province rows on a made-up file, and on Spain's
built file the headline, the tiles, the four groups with the six of services in a fold, one row per province and a
row click that flies there, in both languages. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/empresas.json"

PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
const out = (x) => console.log(JSON.stringify(x));
const LANG = __LANG__;
const file = (n) => {
  const base = JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
  if (LANG === 'es') return base;
  const o = JSON.parse(readFileSync(`sites/es/data/${n}.en.json`, 'utf8'));
  const lay = (a, b) => { for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; };
  return lay(base, o);
};
// An element that keeps what is written into it.
const html = [];
const fakeEl = () => {
  const el = { children: [], isConnected: true, _html: '', style: { setProperty() {} },
    classList: { add() {}, remove() {}, toggle() {} }, appendChild(c) { el.children.push(c); return c; },
    remove() { el.removed = true; }, setAttribute() {}, addEventListener() {}, querySelector: () => fakeEl(),
    querySelectorAll: () => [], insertAdjacentHTML(_, h) { html.push(h); } };
  Object.defineProperty(el, 'innerHTML', { get: () => el._html, set: (h) => { el._html = h; html.push(h); } });
  return el;
};
globalThis.document = { createElement: () => fakeEl() };
globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
const A = await import('./web/js/ext/advisors/views/economyFirms.js');
const data = { levels: { states: { field: () => ({ label: 'Provincia' }) } }, source: () => null };
"""

DOC = {"first": 2023, "last": 2025,
       "spain": {"total": [1000, 1100],
                 "groups": {"industria": [100, 90], "construccion": [200, 220], "comercio": [300, 300],
                            "servicios": [400, 490]}},
       "provinces": {"28": {"total": [600, 690]}, "51": {"total": [400, 410]}},
       "names": {"groups": {"industria": "industria", "construccion": "construcción",
                            "comercio": "comercio, transporte y hostelería", "servicios": "resto de servicios"}}}


def run(body: str, lang: str = "es"):
    script = PRELUDE.replace("__LANG__", json.dumps(lang)) + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, "node is not installed")
class Rules(unittest.TestCase):
    def test_a_map_without_the_file_asks_for_nothing_and_draws_nothing(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en' } }, null);
            const asked = [], el = fakeEl();
            await A.mountFirms({ app: { loadData: async (n) => { asked.push(n); return null; } }, data, el });
            out({ asked, children: el.children.length, html });""")
        self.assertEqual(got, {"asked": [], "children": 0, "html": []})

    def test_a_file_that_does_not_load_leaves_nothing(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', data: ['empresas'] } }, null);
            const el = fakeEl();
            await A.mountFirms({ app: { loadData: async () => { throw new Error('404'); } }, data, el });
            out({ removed: el.children.map((c) => !!c.removed), html });""")
        self.assertEqual(got, {"removed": [True], "html": []})

    def test_bars_are_signed_and_coloured_by_their_sign(self):
        got = run(f"""
            setCountry({{ country: {{ id: 'es', lang: 'es', locale: 'es-ES' }} }}, null);
            const doc = {json.dumps(DOC)};
            out(A.groupRows(doc.spain.groups, ['industria', 'construccion', 'comercio', 'servicios'], doc.names.groups)
              .map((r) => [r.label, r.value, r.text, r.color]));""")
        # the ramp's second steps, which clear 3:1 on the advisor's panel (#16222f), not its darkest ends
        self.assertEqual(got, [["Industria", -10, "−10 (−10,0 %)", "#d8b365"],
                               ["Construcción", 20, "+20 (+10,0 %)", "#5ab4ac"],
                               ["Comercio, transporte y hostelería", 0, "0 (0,0 %)", "#5ab4ac"],
                               ["Resto de servicios", 90, "+90 (+22,5 %)", "#5ab4ac"]])

    def test_a_change_that_rounds_to_zero_has_no_sign(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
            out([-3 / 70000, 1 / 40000, 0, -0.0005, 0.00049].map(A.signedRate));""")
        self.assertEqual(got, ["0,0\u00a0%", "0,0\u00a0%", "0,0\u00a0%", "−0,1\u00a0%", "0,0\u00a0%"])

    def test_the_credit_and_the_links(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
            out([A.creditHtml({ credit: 'Elaboración propia con datos del INE.',
                                links: { method: 'https://m.example/a?b=1&c=2', table: 'https://t.example' } }),
                 A.creditHtml({})]);""")
        self.assertEqual(got, [
            '<p class="adv-note adv-credit">Elaboración propia con datos del INE. '
            '<a href="https://t.example" target="_blank" rel="noopener">Tabla 4721 del INE</a> · '
            '<a href="https://m.example/a?b=1&amp;c=2" target="_blank" rel="noopener">Metodología municipal del DIRCE</a></p>',
            ""])

    def test_a_province_row_and_its_click(self):
        got = run(f"""
            setCountry({{ country: {{ id: 'es', lang: 'es', locale: 'es-ES' }} }}, null);
            const doc = {json.dumps(DOC)};
            const flown = [];
            const app = {{ data: {{ states: [{{ fips: '28', name: 'Madrid' }}, {{ fips: '99', name: 'Ninguna' }}] }},
                          selectState: (i, o) => flown.push([i, o]) }};
            const o = A.tableOptions(doc, app, 'Provincia');
            const cells = (r) => o.columns.map((c) => c.text(r));
            o.onClick(o.rows[0]);
            out({{ keys: o.columns.map((c) => c.key), sort: o.sort, madrid: cells(o.rows[0]), none: cells(o.rows[1]),
                   flown, header: o.columns[1].label }});""")
        self.assertEqual(got["keys"], ["name", "now", "diff", "rate"])
        self.assertEqual(got["sort"], {"key": "name", "dir": "asc"})
        self.assertEqual(got["madrid"], ["Madrid", "690", "+90", "+15,0 %"])
        self.assertEqual(got["none"], ["Ninguna", "–", "–", "–"])
        self.assertEqual(got["flown"], [[0, {"fly": True}]])
        self.assertEqual(got["header"], "Empresas 2025")

    def test_the_economy_view_mounts_the_section_after_the_staff(self):
        text = (ROOT / "web/js/ext/advisors/views/economy.js").read_text()
        self.assertIn('import { mountFirms } from "./economyFirms.js";', text)
        self.assertIn("mountStaff(ctx); mountFirms(ctx);", text)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or empresas.json is not built")
class Built(unittest.TestCase):
    def mount(self, lang: str):
        return run(f"""
            setCountry({{ country: {{ id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['empresas'] }} }}, null);
            const loads = [], flown = [];
            const states = JSON.parse(readFileSync('sites/es/data/states.json', 'utf8'));
            const app = {{ loadData: async (n) => (loads.push(n), file(n)), data: {{ states }}, lensById: new Map(), state: {{}},
                          selectState: (i, o) => flown.push([i, o]) }};
            await A.mountFirms({{ app, data, el: fakeEl() }});
            const doc = file('empresas');
            const o = A.tableOptions(doc, app, 'x');
            o.onClick(o.rows.find((r) => r.key === '44'));
            out({{ loads, html: html.join('\\n'), headline: doc.headline, rows: o.rows.length,
                   missing: o.rows.filter((r) => r.v.now == null).map((r) => r.key), flown,
                   teruel: states.findIndex((s) => s.fips === '44') }});""", lang)

    def test_spanish(self):
        got = self.mount("es")
        self.assertEqual(got["loads"], ["empresas"])
        self.assertIn(f'<p class="adv-note">{" ".join(got["headline"])}</p>', got["html"])
        self.assertTrue(got["headline"][0].startswith("Desde 2023 España ha "))
        for label in ("Industria", "Construcción", "Comercio, transporte y hostelería", "Resto de servicios",
                      "Información y comunicaciones", "Otros servicios personales"):
            self.assertIn(f'<span class="lb">{label}</span>', got["html"])
        self.assertIn("<summary>El resto de servicios, por grupos</summary>", got["html"])
        self.assertIn("Elaboración propia con datos del INE (DIRCE, tabla 4721).", got["html"])
        self.assertIn('href="https://www.ine.es/jaxiT3/Tabla.htm?t=4721"', got["html"])
        self.assertIn("Empresas activas", got["html"])
        self.assertEqual((got["rows"], got["missing"]), (52, []))
        self.assertEqual(got["flown"], [[got["teruel"], {"fly": True}]])

    def test_english(self):
        got = self.mount("en")
        self.assertTrue(got["headline"][0].startswith("Since 2023 Spain has "))
        self.assertIn('<span class="lb">Trade, transport and hospitality</span>', got["html"])
        self.assertIn("<summary>Other services, by group</summary>", got["html"])
        self.assertIn("INE legal notice</a>", got["html"])
        self.assertNotIn("adv.eco.firms", got["html"])


if __name__ == "__main__":
    unittest.main()
