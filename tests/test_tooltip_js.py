"""The hex tooltip (web/js/ui/tooltip.js) on a stub document and a two-hex world: a lens's own lines (lens.tip(i), a
string or a list), the names a lens lists for a hex (less its `sited` ones while a resource site of the hex shows) and
the click hint a lens can put in place of "Click to open <province>", and of "Click to open the city" with click_city. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const box = { innerHTML: '', hidden: true, style: {}, getBoundingClientRect: () => ({ width: 100, height: 40 }) };
globalThis.document = { getElementById: () => box };
globalThis.window = { innerWidth: 1200, innerHeight: 800 };
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
const { showCellTooltip, showCityTooltip } = await import('./web/js/ui/tooltip.js');
const out = (x) => console.log(JSON.stringify(x));
const w = {
  raw: { elev: [12, 640], owner: [-1, 0], county: [-1, 0], counties: [{ name: 'Burgos' }], states: [{ name: 'Burgos' }] },
  cityByCell: new Map(), water: [0, 0], cover: [0, 0], relief: [0, 0], tables: { cover: [], relief: [], water: [] },
  resources: null,
};
const lens = (extra) => ({ id: 'x', name: 'Lluvia', format: 'float', unit: 'mm', values: [null, 47.2], ...extra });
const lines = (l, res = false) => { showCellTooltip(0, 0, w, 1, l, res); return box.innerHTML.split('<br>'); };
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class CellTooltipTest(unittest.TestCase):
    def test_a_lens_tip_may_be_one_line_or_several_and_is_escaped(self):
        got = run("""
            out([lines(lens({ tip: () => 'rejilla ROCIO' })), lines(lens({ tip: () => ['a <b>', null, 'c'] })),
                 lines(lens({ tip: () => null }))]);
        """)
        one, many, none = got
        self.assertIn('<span class="muted">rejilla ROCIO</span>', one)
        self.assertIn('<span class="muted">a &lt;b&gt;</span>', many)
        self.assertIn('<span class="muted">c</span>', many)
        self.assertEqual(len(many), len(one) + 1)  # the empty line is left out
        self.assertEqual(len(none), len(one) - 1)

    def test_names_a_resource_site_already_shows_are_left_out_while_it_shows(self):
        got = run("""
            const named = lens({ names: ['Belesar (225 MW)', 'Mini (3 MW)'], labels: [null, [0, 1]], sited: [0] });
            const before = lines(named, true);
            w.resources = { byCell: new Map([[1, [{ type: 'hydro', name: 'Belesar', value: 225 }]]]),
                            typeById: new Map([['hydro', { name: 'Central hidroeléctrica', unit: 'MW' }]]) };
            out([before, lines(named, true), lines(named, false)]);
        """)
        no_site, with_site, hidden = got
        self.assertIn('<span class="muted">Belesar (225 MW) · Mini (3 MW)</span>', no_site)
        self.assertIn('<span class="muted">Mini (3 MW)</span>', with_site)
        self.assertTrue(any("Belesar" in l and "Central hidroeléctrica" in l for l in with_site))
        self.assertIn('<span class="muted">Belesar (225 MW) · Mini (3 MW)</span>', hidden)  # resources off

    def test_a_lens_click_hint_replaces_the_open_province_line(self):
        got = run("out([lines(lens({})).at(-1), lines(lens({ click_hint: 'Haz clic para fijar <su> diagrama' })).at(-1)]);")
        self.assertIn("Burgos", got[0])
        self.assertEqual(got[1], '<span class="muted">Haz clic para fijar &lt;su&gt; diagrama</span>')

    def test_click_city_puts_the_hint_on_cities_too(self):
        got = run("""
            const city = { name: 'Burgos', full: 'Burgos', population: 170000 };
            w.cityByCell.set(1, city);
            const hint = 'Toca para llevar aquí la llegada';
            const label = (l) => { showCityTooltip(0, 0, city, l); return box.innerHTML.split('<br>').at(-1); };
            out([lines(lens({ click_hint: hint })).at(-1), lines(lens({ click_hint: hint, click_city: true })).at(-1),
                 label(null), label(lens({ click_hint: hint })), label(lens({ click_hint: hint, click_city: true }))]);
        """)
        opens, takes, l_none, l_hint, l_city = got
        self.assertNotIn("Toca", opens)  # without click_city a city still opens
        self.assertEqual(takes, '<span class="muted">Toca para llevar aquí la llegada</span>')
        self.assertEqual(l_none, l_hint)
        self.assertEqual(l_city, '<span class="muted">Toca para llevar aquí la llegada</span>')


if __name__ == "__main__":
    unittest.main()
