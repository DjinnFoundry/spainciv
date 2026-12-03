"""The Commerce advisor's olive oil section (web/js/ext/advisors/views/commerceOlive.js, DECISIONS E427): each unit's
shares of Spain's grove, oil made and oil exported, the chain chart's order, the table rows with the provinces SIMO
does not list, the fold's cross-check, a map without aceite.json (the US) never asking for it, and Spain's file.
Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

DOC = {
    "campaign": "2024/25",
    "units": [
        {"name": "Jaén", "provinces": ["23"], "grouped": False, "mills": 332, "oil_t": 500.0, "bottlers": 264,
         "olive_ha": 250, "exported_t": 100.0, "ratio": 0.2, "category": 0},
        {"name": "Sevilla", "provinces": ["41"], "grouped": False, "mills": 92, "oil_t": 100.0, "bottlers": 78,
         "olive_ha": 100, "exported_t": 300.0, "ratio": 3.0, "category": 2},
        {"name": "Galicia", "provinces": ["15", "27", "32", "36"], "grouped": True, "mills": 3, "oil_t": 0.0,
         "bottlers": 2, "olive_ha": 0, "exported_t": 50.0, "ratio": None, "category": 3},
    ],
    "provinces": {"23": {"unit": 0, "olive_ha": 250, "exported_t": 100.0, "category": 0},
                  "33": {"unit": None, "olive_ha": 0, "exported_t": 5.0, "category": 3},
                  "52": {"unit": None, "olive_ha": None, "exported_t": 0.0, "category": None}},
    "spain": {"olive_ha": 1000, "oil_t": 1000.0, "exported_t": 990.0, "exported_t_simo": 1000.0,
              "unassigned_t": 2.0, "pomace_exported_t": 30.0},
}


def run(body: str, data: list[str] | None = None):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/commerceOlive.js');
        const doc = {json.dumps(DOC)};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class OliveSectionTest(unittest.TestCase):
    def test_shares_of_spain(self):
        got = run("return m.shares(doc).map((r) => [r.label, r.ha, r.made, r.exported]);")
        self.assertEqual(got, [["Jaén", 0.25, 0.5, 100 / 990], ["Sevilla", 0.1, 0.1, 300 / 990],
                               ["Galicia", 0, 0, 50 / 990]])

    def test_chain_rows_by_the_largest_share(self):
        self.assertEqual(run("return m.chainRows(doc).map((r) => r.label);"), ["Jaén", "Sevilla", "Galicia"])
        self.assertEqual(run("return m.chainRows(doc, 1).map((r) => r.label);"), ["Jaén"])

    def test_table_rows_add_the_provinces_without_a_mill(self):
        got = run("return m.tableRows({ ...doc, names: { '33': 'Asturias' } }).map((r) => [r.name, r.mills, r.made, "
                  "r.exported, r.category, !!r.absent]);")
        self.assertEqual(got, [["Jaén", 332, 500, 100, 0, False], ["Sevilla", 92, 100, 300, 2, False],
                               ["Galicia", 3, 0, 50, 3, False], ["Asturias", None, None, 5, 3, True],
                               ["52", None, None, 0, None, True]])

    def test_cross_check(self):
        got = run("return m.crossCheck(doc);")
        self.assertEqual(got, {"aeat": 990, "simo": 1000, "gap": 990 / 1000 - 1, "unassigned": 2, "pomace": 30})

    def test_months_and_days_in_words(self):
        got = run("""setCountry({ country: { data: [], locale: 'es-ES' } }, null);
            return [m.when('2024-10'), m.when('2026-01-27'), m.when(null), m.when('2024/25')];""")
        self.assertEqual(got, ["octubre de 2024", "27 de enero de 2026", "", "2024/25"])

    def test_the_three_steps_are_one_blue_outside_the_lens_ramp(self):
        from pipeline.build import spain_aceite
        steps = run("return m.STEPS.map((s) => s.color);")
        self.assertEqual(steps, ["#c4dcf6", "#6aa6e6", "#3068c0"])  # light to dark along the chain
        self.assertFalse(set(steps) & {c[2] for c in spain_aceite.CATEGORIES})  # the table's dots mean the lens

    def test_near_zero_figures_are_not_zero(self):
        got = run("""setCountry({ country: { data: [], locale: 'es-ES' } }, null);
            return [m.share(0.003), m.share(0), m.share(null), m.wholeTons(0.003), m.wholeTons(0), m.wholeTons(null),
                    m.wholeTons(1234.6), m.perTonne(0.0023), m.perTonne(1.4512), m.perTonne(null)];""")
        self.assertEqual(got[3:], ["<1", "0", "–", "1235", "<0,01", "1,45", "–"])
        self.assertTrue(got[0].startswith("<1") and got[0] != got[1], got)
        self.assertEqual(got[2], run("return m.share(null);"))

    def test_a_map_without_the_file_never_loads_it(self):
        got = run("""const asked = [];
            const out = await m.mountOlive({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return [asked, out];""")
        self.assertEqual(got, [[], []])

    def test_a_malformed_file_removes_the_section(self):
        got = run("""
            const removed = [];
            globalThis.document = { createElement: () => ({ remove: () => removed.push(true) }) };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            const a = await m.mountOlive({ app: { loadData: () => Promise.resolve({ units: [] }) }, el, link: {} });
            const b = await m.mountOlive({ app: { loadData: () => Promise.reject(new Error('404')) }, el, link: {} });
            return [removed.length, a, b];""", data=["aceite"])
        self.assertEqual(got, [2, [], []])

    def test_spains_file(self):
        got = run("""
            const { readFileSync } = await import('node:fs');
            const d = JSON.parse(readFileSync('sites/es/data/aceite.json', 'utf8'));
            const rows = m.chainRows(d), all = m.tableRows(d);
            return { first: rows[0].label, n: rows.length, sevilla: rows.find((r) => r.label === 'Sevilla'),
                     provinces: all.reduce((a, r) => a + r.provinces.length, 0), x: m.crossCheck(d) };
        """)
        self.assertEqual(got["first"], "Jaén")
        self.assertEqual(got["n"], 10)
        self.assertGreater(got["sevilla"]["exported"], got["sevilla"]["made"])  # Seville ships more than it mills
        self.assertEqual(got["provinces"], 52)  # every province once, in a unit or on its own
        self.assertLess(abs(got["x"]["gap"]), 0.03)


if __name__ == "__main__":
    unittest.main()
