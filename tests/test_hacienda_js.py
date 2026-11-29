"""The Economy advisor's «Hacienda» section (web/js/ext/advisors/views/hacienda.js): nothing at all on a map without
data/hacienda.json (the US), and on Spain's data one row per province with «régimen foral» in the four the AEAT
statistic leaves out. The section's layout is checked in the browser; here, what decides it. Run with node; skipped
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
                  spain: H.areaRows(doc.budgets.spain).map((r) => r.key),
                  toledo: H.areaRows(doc.budgets.provinces['45']).length,
                  alava: H.areaRows(doc.budgets.provinces['01']) });
        """)
        self.assertEqual((got["es"], got["en"]), ("31 de diciembre de 2025", "31 December 2025"))
        # every column shows at the dock's width: the shares have a view of their own instead of hiding below 560 px
        self.assertEqual(got["views"], {"euros": ["name", "per_return", "spending", "taxes", "debt"],
                                        "shares": ["name", "share", "covered"]})
        self.assertEqual(got["hidden"], [])
        self.assertEqual(sorted(got["spain"]), ["0", "1", "2", "3", "4", "9"])
        self.assertEqual(got["toledo"], 6)  # each province has its own split, which a row click shows
        self.assertEqual(got["alava"], [])  # no Álava town hall sent its liquidation


if __name__ == "__main__":
    unittest.main()
