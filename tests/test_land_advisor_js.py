"""The land advisor's crops section (web/js/ext/advisors/views/land.js, cropShares): the census hectares of each crop
group and the hexes it leads in, on a small lens and on Spain's; and its land classification section
(views/landZoning.js): the province rows, the planning instruments and the decade bars, and a map without
clasificacion_suelo.json (the US) never asks for it. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(body: str):
    script = """
        import { readFileSync } from 'node:fs';
        const { cropShares } = await import('./web/js/ext/advisors/views/land.js');
        const out = (x) => console.log(JSON.stringify(x));
    """ + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class CropSharesTest(unittest.TestCase):
    def test_parts_by_hectares_and_the_hexes_each_group_leads(self):
        got = run("""
            const lens = { categories: [{ name: 'A', color: '#111', ha: 10 }, { name: 'B', color: '#222', ha: 30 },
                                        { name: 'C', color: '#333', ha: 0 }], values: [1, null, 0, 1, 2] };
            const { parts, cells } = cropShares(lens);
            out({ parts, cells: [...cells] });
        """)
        self.assertEqual(got["parts"], [{"key": "1", "label": "B", "value": 30, "color": "#222"},
                                        {"key": "0", "label": "A", "value": 10, "color": "#111"}])  # no hectares, no part
        self.assertEqual(got["cells"], [[0, [2]], [1, [0, 3]], [2, [4]]])

    def test_spains_parts_add_up_to_the_census_cropland(self):
        got = run("""
            const lens = JSON.parse(readFileSync('sites/es/data/lenses.json', 'utf8')).lenses.find((l) => l.id === 'crops');
            const { parts, cells } = cropShares(lens);
            out({ ha: parts.reduce((a, p) => a + p.value, 0), first: parts[0].label,
                  led: [...cells.values()].reduce((a, c) => a + c.length, 0),
                  coloured: lens.values.filter((v) => v != null).length });
        """)
        self.assertAlmostEqual(got["ha"], 16_317_538, delta=13)  # the 13 groups' census hectares, each rounded
        self.assertEqual(got["first"], "Cereales")
        self.assertEqual(got["led"], got["coloured"])


ZONING = {"provinces": {"28": {"shares": {"urbanizable": 0.05}, "municipalities": 179, "of": 179},
                        "44": {"shares": {"urbanizable": 0.002}, "municipalities": 60, "of": 236},
                        "05": {"shares": None, "municipalities": 0, "of": 248},
                        "51": {"shares": {"urbanizable": 0.01}, "municipalities": 1, "of": 1}},
           "plans": {"figures": {"plan_general": 2782, "normas_subsidiarias": 3105, "delimitacion": 1108,
                                 "sin_planeamiento": 1137},
                     "decades": {"2000": 2400, "1960": 3, "1990": 2000}}}
STATES = [{"fips": "05", "name": "Ávila"}, {"fips": "28", "name": "Madrid"}, {"fips": "44", "name": "Teruel"},
          {"fips": "51", "name": "Ceuta"}]


def run_zoning(body: str, data: list[str] | None = None):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/landZoning.js');
        const doc = {json.dumps(ZONING)}, states = {json.dumps(STATES)};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ZoningRowsTest(unittest.TestCase):
    def test_provinces_rank_by_zoned_share_and_a_province_without_a_map_goes_last(self):
        rows = run_zoning("return m.provinceRows(doc, states).map((r) => [r.key, r.label, r.value, r.text, r.sub, "
                          "r.unranked, r.partial]);")
        self.assertEqual(rows, [["28", "Madrid", 0.05, "5.0%", "179 of 179 municipalities mapped", False, False],
                                ["51", "Ceuta", 0.01, "1.0%", "1 of 1 municipality mapped", False, False],
                                # fewer than half its municipalities mapped: marked
                                ["44", "Teruel *", 0.002, "0.2%", "60 of 236 municipalities mapped", False, True],
                                ["05", "Ávila", None, "–", "0 of 248 municipalities mapped", True, False]])

    def test_instruments_in_the_sius_order_and_decades_oldest_first(self):
        got = run_zoning("return [m.figureRows(doc).map((r) => [r.key, r.value]), "
                         "m.decadeRows(doc.plans.decades, 2026).map((r) => [r.label, r.value]), "
                         "m.decadeRows({'2020': 695, '2010': 387}, 2026).map((r) => r.label)];")
        self.assertEqual(got[0], [["plan_general", 2782], ["normas_subsidiarias", 3105], ["delimitacion", 1108],
                                  ["sin_planeamiento", 1137]])
        self.assertEqual(got[1], [["1960–1969", 3], ["1990–1999", 2000], ["2000–2009", 2400]])
        self.assertEqual(got[2], ["2010–2019", "2020–2026"])  # the last decade ends with the plan list

    def test_a_map_without_the_file_never_loads_it(self):
        got = run_zoning("""const asked = [];
            await m.mountZoning({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_malformed_file_removes_the_section_instead_of_rejecting(self):
        got = run_zoning("""
            const removed = [];
            const host = { remove: () => removed.push(true) };
            globalThis.document = { createElement: () => host };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            const app = { loadData: () => Promise.resolve({ classes: [] }) };  // no coverage, no plans
            await m.mountZoning({ app, data: {}, el, link: {} });
            await m.mountZoning({ app: { loadData: () => Promise.reject(new Error('404')) }, data: {}, el, link: {} });
            return removed.length;""", data=["clasificacion_suelo"])
        self.assertEqual(got, 2)

    def test_spains_file_adds_up(self):
        got = run_zoning("""
            const { readFileSync } = await import('node:fs');
            const d = JSON.parse(readFileSync('sites/es/data/clasificacion_suelo.json', 'utf8'));
            const st = JSON.parse(readFileSync('sites/es/data/states.json', 'utf8'));
            const rows = m.provinceRows(d, st);
            return { n: rows.length, mapped: rows.filter((r) => !r.unranked).length,
                     decades: m.decadeRows(d.plans.decades, 2026).reduce((a, r) => a + r.value, 0),
                     mismatch: d.plans.mismatch, mapped: d.coverage.municipalities,
                     figures: m.figureRows(d).reduce((a, r) => a + r.value, 0), none: d.plans.figures.sin_planeamiento };
        """)
        self.assertEqual(got["n"], 52)
        self.assertEqual(got["figures"], 8132)
        self.assertEqual(got["decades"], got["figures"] - got["none"])
        self.assertEqual(got["mismatch"]["of"], got["mapped"])
        self.assertGreater(got["mismatch"]["municipalities"], 0)


if __name__ == "__main__":
    unittest.main()
