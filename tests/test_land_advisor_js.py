"""The land advisor's crops section (web/js/ext/advisors/views/land.js, cropShares): the census hectares of each crop
group and the hexes it leads in, on a small lens and on Spain's. Run with node; skipped without it."""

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


if __name__ == "__main__":
    unittest.main()
