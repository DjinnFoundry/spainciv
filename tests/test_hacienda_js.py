"""The Economy advisor's «Hacienda» section (web/js/ext/advisors/views/hacienda.js): nothing at all on a map without
data/hacienda.json (the US), and on Spain's data one row per province with «régimen foral» in the four the AEAT
statistic leaves out. Its «Años para pagar la deuda» subsection (views/deudaAnos.js) likewise: nothing without
data/deuda_anos.json, and a row per province that counts town halls and never names one. The section's layout is checked in the browser; here, what decides it. Run with node; skipped
without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
const out = (x) => console.log(JSON.stringify(x));
const file = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
// An element that records every change made to it.
const touched = [];
const fakeEl = () => new Proxy({ isConnected: true, children: [] }, {
  get: (o, k) => (k in o ? o[k] : (...a) => { touched.push(String(k)); return null; }),
  set: (o, k, v) => { touched.push(String(k)); o[k] = v; return true; },
});
globalThis.document = { createElement: () => { touched.push('createElement'); return fakeEl(); } };
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class HaciendaSectionTest(unittest.TestCase):
    def test_a_map_without_the_file_gets_no_section_and_no_request(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en' } }, null);
            const { mountHacienda } = await import('./web/js/ext/advisors/views/hacienda.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return null; }, data: {} };
            const host = await mountHacienda({ app, data: {}, el: fakeEl() });
            out({ host, asked, touched });
        """)
        self.assertEqual(got, {"host": None, "asked": [], "touched": []})

    def test_a_file_that_does_not_load_changes_nothing(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', data: ['hacienda'] } }, null);
            const { mountHacienda } = await import('./web/js/ext/advisors/views/hacienda.js');
            const app = { loadData: async () => { throw new Error('404'); }, data: {} };
            out({ host: await mountHacienda({ app, data: {}, el: fakeEl() }), touched });
        """)
        self.assertEqual(got, {"host": None, "touched": []})

    def test_one_row_per_province_and_the_foral_ones_say_so(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const H = await import('./web/js/ext/advisors/views/hacienda.js');
            const rows = H.provinceRows(file('hacienda'), file('states'));
            const foral = rows.filter((r) => r.foral);
            out({ n: rows.length, foral: foral.map((r) => r.key).sort(), cell: H.irpfCell(foral[0], '1 €'),
                  plain: H.irpfCell(rows.find((r) => r.key === '28'), '6.000 €'),
                  madrid: rows.find((r) => r.key === '28').v, alava: rows.find((r) => r.key === '01').v });
        """)
        self.assertEqual(got["n"], 52)
        self.assertEqual(got["foral"], ["01", "20", "31", "48"])
        self.assertIn("régimen foral", got["cell"])
        self.assertEqual(got["plain"], "6.000 €")
        madrid, alava = got["madrid"], got["alava"]
        self.assertTrue(all(isinstance(madrid[k], (int, float)) for k in madrid), madrid)
        self.assertEqual((alava["per_return"], alava["spending"], alava["covered"]), (None, None, 0))
        self.assertGreater(alava["debt"], 0)

    def test_dates_numbers_and_the_two_table_views(self):
        got = run("""
            const H = await import('./web/js/ext/advisors/views/hacienda.js');
            const views = (lang, locale) => {
              setCountry({ country: { id: 'es', lang, locale, currency: 'EUR' } }, null);
              return H.tableViews('Provincia');
            };
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const es = H.dayText('2025-12-31');
            setCountry({ country: { id: 'es', lang: 'en', locale: 'en-GB', currency: 'EUR' } }, null);
            const en = H.dayText('2025-12-31');
            const v = views('es', 'es-ES');
            const doc = file('hacienda');
            out({ es, en,
                  views: Object.fromEntries(Object.entries(v).map(([k, cols]) => [k, cols.map((c) => c.key)])),
                  hidden: Object.values(v).flat().filter((c) => c.hideBelow).map((c) => c.key),
                  spain: H.cienRows(doc.budgets, doc.budgets.spain, 'gasto'),
                  income: H.cienRows(doc.budgets, doc.budgets.spain, 'ingreso').map((r) => r.key),
                  toledo: H.cienRows(doc.budgets, doc.budgets.provinces['45'], 'gasto', doc.budgets.spain),
                  alava: H.cienRows(doc.budgets, doc.budgets.provinces['01'], 'gasto', doc.budgets.spain),
                  lenses: H.LENSES });
        """)
        self.assertEqual((got["es"], got["en"]), ("31 de diciembre de 2025", "31 December 2025"))
        # every column shows at the dock's width: the shares have a view of their own instead of hiding below 560 px
        self.assertEqual(got["views"], {"euros": ["name", "per_return", "spending", "taxes", "debt"],
                                        "shares": ["name", "share", "covered"]})
        self.assertEqual(got["hidden"], [])
        spain = got["spain"]
        self.assertEqual(len(spain), 13)
        self.assertEqual(sorted(r["key"] for r in spain)[:3], ["agua_luz", "basura", "cultura"])
        self.assertEqual([r["value"] for r in spain], sorted((r["value"] for r in spain), reverse=True))  # largest first
        fiestas = next(r for r in spain if r["key"] == "fiestas")
        self.assertEqual((fiestas["label"], fiestas["text"]), ("Fiestas populares", "1,8\u00a0€"))
        self.assertNotIn("sub", fiestas)  # Spain needs no Spain beside it
        self.assertEqual(len(got["income"]), 8)
        # each province has its own split, which a row click shows, with Spain's figure beside each slice
        self.assertEqual(len(got["toledo"]), 13)
        self.assertTrue(all(r["sub"].startswith("España: ") for r in got["toledo"]))
        self.assertEqual(got["alava"], [])  # no Álava town hall sent its liquidation
        self.assertEqual(got["lenses"][-1], "cada_100")

    def test_the_side_switch_and_a_province_click_keep_each_other(self):
        # «Cada 100 €»: the income side, then a province row: its 8 income slices with Spain's figure beside each.
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            // Just enough of the DOM: HTML kept as text, children, listeners a test can fire.
            const elem = () => ({ children: [], innerHTML: '', className: '', on: {}, attrs: {},
              setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.children.push(c); return c; },
              replaceChildren() { this.children = []; this.innerHTML = ''; },
              insertAdjacentHTML(_, h) { this.innerHTML += h; },
              querySelector(sel) { return sel === '.adv-sec-body' ? (this.body ??= elem()) : null; },
              querySelectorAll: () => [], addEventListener(type, f) { (this.on[type] ||= []).push(f); } });
            globalThis.document = { createElement: elem };
            globalThis.CSS = { escape: (s) => s };
            const H = await import('./web/js/ext/advisors/views/hacienda.js');
            const budgets = file('hacienda').budgets;
            const host = elem();
            const show = H.mountCien(host, budgets);
            const body = host.children[0].body;
            const bars = () => body.children.find((c) => c.className.startsWith('adv-bars'));
            const rows = () => ({ n: (bars().innerHTML.match(/data-key=/g) || []).length,
                                  spain: (bars().innerHTML.match(/class="sub">España: /g) || []).length,
                                  wrap: bars().className.includes('wrap') });
            const seg = body.children.find((c) => c.className === 'adv-row').children[0];
            seg.on.click[0]({ target: { closest: () => ({ dataset: { v: 'ingreso' } }) } });
            const spain = { ...rows(), head: body.innerHTML.includes('España') };
            show({ key: '45', name: 'Toledo' });
            out({ spain, toledo: { ...rows(), head: body.innerHTML.includes('Toledo') }, labels: JSON.stringify(seg) });
        """)
        # the switch speaks of all the town halls of Spain or the province, not of one
        self.assertIn("En qué gastan", got["labels"])
        self.assertIn("De dónde sacan", got["labels"])
        self.assertEqual(got["spain"], {"n": 8, "spain": 0, "wrap": True, "head": True})
        self.assertEqual(got["toledo"], {"n": 8, "spain": 8, "wrap": True, "head": True})

    def test_the_payment_view_counts_town_halls_and_a_map_without_pmp_has_none(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const H = await import('./web/js/ext/advisors/views/hacienda.js');
            const c = (municipalities, reporting, no_operations, over_limit, over_60) =>
              ({ municipalities, reporting, no_operations, over_limit, over_60, residents: 0, residents_reporting: 0 });
            const pmp = { limit: 30, spain: c(8, 5, 1, 2, 1), provinces: { '28': c(4, 4, 0, 2, 1), '01': c(4, 1, 1, 0, 0) } };
            const hac = { irpf: { provinces: {} }, budgets: { provinces: {} }, debt: { provinces: {} } };
            const states = [{ fips: '28', name: 'Madrid' }, { fips: '01', name: 'Araba/Álava' }, { fips: '07', name: 'Illes Balears' }];
            const rows = H.provinceRows(hac, states, pmp);
            const views = H.tableViews('Provincia', true);
            const cells = (r) => views.pay.slice(1).map((col) => col.text(r));
            out({ keys: views.pay.map((col) => col.key), cells: rows.map(cells), madrid: rows[0].v,
                  tiles: H.payTiles(pmp).map((x) => [x.label, x.value, x.sub]),
                  without: { views: Object.keys(H.tableViews('Provincia')), v: Object.keys(H.provinceRows(hac, states)[0].v) } });
        """)
        self.assertEqual(got["keys"], ["name", "reported", "over30", "over60"])
        # Madrid: 4 of 4 report, 2 and 1 of the 4 with payments; Álava: its one report had no operations; Baleares: none
        self.assertEqual((got["madrid"]["reported"], got["madrid"]["over30"], got["madrid"]["over60"]), (1, 0.5, 0.25))
        self.assertEqual(got["cells"], [["100\u00a0%", "50\u00a0%", "25\u00a0%"], ["25\u00a0%", "sin dato", "sin dato"],
                                        ["sin dato", "sin dato", "sin dato"]])
        self.assertEqual(got["tiles"], [["Pagan en más de 30 días", "2", "ayuntamientos, de 4 con pagos"],
                                        ["Sin periodo de pago", "3", "ayuntamientos no lo comunicaron, de 8"]])
        self.assertEqual(got["without"]["views"], ["euros", "shares"])
        self.assertNotIn("over30", got["without"]["v"])

    def test_the_payment_file_is_asked_for_only_where_the_map_lists_it(self):
        got = run("""
            const { mountHacienda } = await import('./web/js/ext/advisors/views/hacienda.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return n === 'pmp' ? null : { irpf: {}, budgets: {}, debt: {} }; },
                          data: {} };
            // Stops at the first drawing: what matters here is which files were asked for before it.
            const el = { isConnected: true, appendChild() { throw new Error('drawn'); } };
            const mount = async (data) => {
              asked.length = 0;
              setCountry({ country: { id: 'es', lang: 'es', data } }, null);
              await mountHacienda({ app, data: {}, el }).catch(() => null);
              return [...asked];
            };
            out({ without: await mount(['hacienda']), with: await mount(['hacienda', 'pmp']) });
        """)
        self.assertEqual(got, {"without": ["hacienda"], "with": ["hacienda", "pmp"]})


@unittest.skipUnless(NODE, "node is not installed")
class DebtYearsTest(unittest.TestCase):
    def test_a_map_without_the_file_gets_nothing(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en', data: ['hacienda'] } }, null);
            const { mountDebtYears } = await import('./web/js/ext/advisors/views/deudaAnos.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return null; }, data: {} };
            const host = fakeEl();
            out({ got: await mountDebtYears(host, { app, data: {} }), asked, touched });
        """)
        self.assertEqual(got, {"got": None, "asked": [], "touched": []})

    def test_a_file_that_does_not_load_changes_nothing(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', data: ['deuda_anos'] } }, null);
            const { mountDebtYears } = await import('./web/js/ext/advisors/views/deudaAnos.js');
            const app = { loadData: async () => { throw new Error('404'); }, data: {} };
            out({ got: await mountDebtYears(fakeEl(), { app, data: {} }), touched });
        """)
        self.assertEqual(got, {"got": None, "touched": []})

    def test_one_row_per_province_and_alava_has_no_figure(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const Y = await import('./web/js/ext/advisors/views/deudaAnos.js');
            const doc = file('deuda_anos');
            const rows = Y.provinceRows(doc, file('states'));
            const cols = Y.columns('Provincia');
            const cells = (r) => cols.slice(1).map((c) => c.text(r));
            const by = (k) => rows.find((r) => r.key === k);
            out({ n: rows.length, keys: cols.map((c) => c.key), alava: cells(by('01')), madrid: by('28').v,
                  navarra: cells(by('31')),
                  madridCells: cells(by('28')), tiles: Y.tiles(doc).map((x) => [x.label, x.value, x.sub]),
                  names: rows.map((r) => r.name).length === new Set(rows.map((r) => r.name)).size });
        """)
        self.assertEqual(got["n"], 52)
        self.assertEqual(got["keys"], ["name", "years", "covered", "noDebt", "noSavings"])
        self.assertEqual(got["alava"], ["sin dato", "0\xa0%", "sin dato", "sin dato"])
        # Navarra's years count 38 of its 272 town halls, and the row says so
        self.assertEqual(got["navarra"][:2], ["0,6", "14\xa0%"])
        madrid = got["madrid"]
        self.assertTrue(all(isinstance(madrid[k], (int, float)) for k in madrid), madrid)
        self.assertRegex(got["madridCells"][0], r"^\d+,\d$")
        self.assertRegex(got["madridCells"][1], "%$")
        self.assertRegex(got["madridCells"][2], "%$")
        self.assertEqual([t[0] for t in got["tiles"]], ["España", "Sin deuda", "Con deuda y sin ahorro"])
        self.assertEqual(got["tiles"][0][1], "1,7 años")
        self.assertEqual(got["tiles"][1][1], "4357")
        self.assertIn("6855", got["tiles"][1][2])
        self.assertEqual(got["tiles"][2][1], "250")
        self.assertEqual(got["tiles"][0][2], "deuda entre ahorro bruto de 2024")

    def test_years_are_written_as_the_tooltip_writes_them(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const Y = await import('./web/js/ext/advisors/views/deudaAnos.js');
            const cols = Y.columns('Provincia', [1, 5, 10]);
            const row = (f) => Y.provinceRows({ provinces: { '01': f } }, [{ fips: '01', name: 'A' }])[0];
            const years = (f) => cols[1].text(row(f));
            out({ figs: [0.991, 1, 4.97, 9.96, 9.94, 11.02, 1550].map((v) => Y.yearsFigure(v, [1, 5, 10])),
                  unit: Y.yearsFigure(1.74, [1, 5, 10], true),
                  noSavings: years({ years: null, no_savings_sum: true, reporting: 3, municipalities: 4, no_debt: 0, no_savings: 2 }),
                  none: years({ years: null, no_savings_sum: false, reporting: 0, municipalities: 4 }) });
        """)
        self.assertEqual(got["figs"], ["< 1", "1,0", "< 5", "< 10", "9,9", "11", "1550"])
        self.assertEqual(got["unit"], "1,7 años")
        self.assertEqual((got["noSavings"], got["none"]), ("ahorro ≤ 0", "sin dato"))


if __name__ == "__main__":
    unittest.main()
