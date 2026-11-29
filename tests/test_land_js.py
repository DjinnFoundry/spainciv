"""The Prosperity advisor's land section (web/js/ext/advisors/views/prosperityLand.js) with node; skipped without it:
the province rows of each measure (in English, where the euro goes first), and a map without suelo.json (the US)
never asks for the file."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")
SPAIN = ROOT / "sites" / "es" / "data"

SUELO = {"foral": ["31"],
         "catastro": {"provinces": {"28": {"land_m2": 300}, "08": {"land_m2": 500}, "31": None, "05": {"land_m2": 300}}},
         "mivau": {"provinces": {"28": {"price4": 380, "sales4": 1834}, "08": None, "31": {"price4": 170, "sales4": 40},
                                 "05": {"price4": None, "sales4": 3}}}}
STATES = [{"fips": "28", "name": "Madrid"}, {"fips": "31", "name": "Navarra"}, {"fips": "08", "name": "Barcelona"},
          {"fips": "05", "name": "Ávila"}]


def run(body: str, data: list[str] | None = None):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ currency: 'EUR', data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/prosperityLand.js');
        const suelo = {json.dumps(SUELO)}, states = {json.dumps(STATES)};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class LandJsTest(unittest.TestCase):
    def test_catastro_rows_sort_and_dash_the_foral_provinces(self):
        rows = run("return m.provinceRows(suelo, states).map((r) => [r.key, r.value, r.text, r.sub !== '', r.unranked]);")
        # highest first, a tie by name, the foral province last, unranked, with a dash and its reason
        self.assertEqual(rows, [["08", 500, "€500/m²", False, False], ["05", 300, "€300/m²", False, False],
                                ["28", 300, "€300/m²", False, False], ["31", None, "–", True, True]])

    def test_mivau_rows_cover_the_foral_provinces_and_carry_the_sales(self):
        rows = run("return m.provinceRows(suelo, states, 'mivau').map((r) => [r.key, r.value, r.text, r.sub]);")
        self.assertEqual([r[:3] for r in rows], [["28", 380, "€380/m²"], ["31", 170, "€170/m²"],
                                                 ["05", None, "–"], ["08", None, "–"]])
        self.assertIn("1,834", rows[0][3])
        self.assertEqual(rows[3][3], "no published price")  # no MIVAU row at all (Ceuta, Melilla)

    def test_a_map_without_the_file_never_loads_it(self):
        got = run("""const asked = [];
            await m.mountLand({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_missing_file_leaves_nothing_behind(self):
        got = run("""const kids = [];
            const el = { appendChild: (c) => kids.push(c) };
            globalThis.document = { createElement: () => ({ remove() { kids.pop(); } }) };
            await m.mountLand({ app: { loadData: () => Promise.resolve(null) }, el });
            return kids.length;""", data=["suelo"])
        self.assertEqual(got, 0)

    @unittest.skipUnless((SPAIN / "suelo.json").exists(), "Spain's suelo.json is not built")
    def test_spains_file_has_every_province(self):
        suelo = json.loads((SPAIN / "suelo.json").read_text())
        states = json.loads((SPAIN / "states.json").read_text())
        rows = run(f"return m.provinceRows({json.dumps(suelo)}, {json.dumps(states)}).map((r) => [r.key, r.value]);")
        self.assertEqual(len(rows), 52)
        self.assertEqual(sorted(k for k, v in rows if v is None), sorted(suelo["foral"]))


if __name__ == "__main__":
    unittest.main()
