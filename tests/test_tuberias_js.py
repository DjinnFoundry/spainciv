"""The pipelines layer in the browser: the rules of web/js/ext/tuberias/model.js (the side each kind is drawn on, hit
tests, tooltips) and when web/js/ext/tuberias/index.js installs. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(body: str, lang: str = "es", data=("tuberias",)):
    locale = {"es": "es-ES", "en": "en-IE"}[lang]
    prelude = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const M = await import('./web/js/ext/tuberias/model.js');
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const out = (x) => console.log(JSON.stringify(x));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


LINES = [{"name": "Gasoducto Huelva - Sevilla - Córdoba - Madrid", "operator": "Enagas", "diameter": '26"',
          "pressure_bar": 80, "transmission": True},
         {"name": "Ramal <b>", "operator": "Enagas", "diameter": "700", "pressure_bar": None, "transmission": False},
         {"name": None, "operator": "Exolum", "diameter": None, "pressure_bar": None, "transmission": False}]
DOC = {
    "vintage": {"capacity": "ENTSOG TP 01-12-2026 https://transparency.entsog.eu/"},
    "lines": LINES,
    "links": [[1, 2, 0, 0, 0], [1, 2, 1, 2, 0], [2, 3, 0, 1, 0], [3, 4, 0, None, 1]],
    "terminals": [{"id": "LNG-00018", "name": "Planta de regasificación de Huelva", "cell": 1, "x": 0, "y": 0,
                   "gwh_d": 375.8, "since": "2016-09-01"}],
    "interconnections": [
        {"id": "ITP-00033", "name": "Conexión internacional de Irún", "place": "Irún", "cell": 2, "x": 0, "y": 0,
         "vip": {"id": "ITP-00304", "name": "VIP Pirineos", "with": ["ITP-00018"]},
         "entry_gwh_d": 224.4, "exit_gwh_d": 264.3, "entry_since": "2022-07-01", "exit_since": "2026-11-15"},
        {"id": "ITP-00018", "name": "Conexión internacional de Larrau", "place": "Larrau", "cell": 3, "x": 0, "y": 0,
         "vip": {"id": "ITP-00304", "name": "VIP Pirineos", "with": ["ITP-00033"]},
         "entry_gwh_d": 224.4, "exit_gwh_d": 264.3, "entry_since": "2022-07-01", "exit_since": "2026-11-15"},
        {"id": "ITP-00048", "name": "Conexión internacional de Almería", "place": "Almería", "cell": 4, "x": 0, "y": 0,
         "vip": None, "entry_gwh_d": 362.1, "exit_gwh_d": None, "entry_since": "2026-11-01", "exit_since": None}],
    "coverage": {"gas_land_km": 11503, "oil_exolum_land_km": 3342,
                 "reference": [{"km": 13361}, {"km": 11369}, {"km": 4000}]},
}


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_oil_lies_further_out_where_gas_shares_its_link(self):
        got = run(f"""
            const off = M.offsets({json.dumps(DOC)}, 10);
            out([off.gas(1, 2), off.oil(1, 2), off.oil(2, 1), off.oil(5, 6), M.pieces({json.dumps(DOC)}, M.GAS)]);
        """)
        self.assertEqual(got[:4], [-1.6, -3, -3, -1.6])
        self.assertEqual(got[4], [[1, 2, 0], [2, 3, 0], [3, 4, 1]])

    def test_hit_by_cell_and_drawn_side(self):
        got = run(f"""
            const grid = makeGrid({{ radius: 10, cols: 8, rows: 3 }});
            const doc = {{ links: [[(8 + 1), (8 + 2), 0, null, 0]] }};
            const index = M.byCell(doc), off = M.offsets(doc, grid.R);
            const a = (8 + 1), b = (8 + 2);
            const mx = (grid.cx(a) + grid.cx(b)) / 2, my = (grid.cy(a) + grid.cy(b)) / 2;
            const w = () => 2;
            // Rpx 40: 4 px per km, a reach of 1 km; the gas line is drawn 1.6 km to its side (-y for an east-west link,
            // the side opposite the rail's +0.2 R)
            out([M.hitPipe(index, grid, off, mx, my + 1.6, 40, w), M.hitPipe(index, grid, off, mx, my - 1.6, 40, w)?.kind,
                 M.hitPipe(index, grid, off, mx, my + 9, 40, w), index.get(a).length]);
        """)
        self.assertEqual(got, [None, 0, None, 1])

    def test_diameters(self):
        got = run("""out(['26"', '10.75"', '700', '500 mm', 'DN600', ' 8" '].map(M.diameterText));""")
        self.assertEqual(got, ["26″ (660 mm)", "10,75″ (273 mm)", "700 mm", "500 mm", "DN600", "8″ (203 mm)"])

    def test_pipe_tooltip(self):
        got = run(f"""
            const doc = {json.dumps(DOC)}, index = M.byCell(doc);
            const gas = index.get(2).find((it) => it.kind === 0 && it.b === 2);
            const sea = index.get(4)[0];
            const oil = index.get(1).find((it) => it.kind === 1);
            out([M.pipeTip(doc, index, gas, 2), M.pipeTip(doc, index, sea, 4), M.pipeTip(doc, index, oil, 1)]);
        """)
        self.assertEqual(got[0], "<b>Gasoducto</b><br>Gasoducto Huelva - Sevilla - Córdoba - Madrid<br>Ramal &lt;b&gt;<br>"
                                 "Operador: Enagas<br>Diámetro: 26″ (660 mm), 700 mm<br>Presión: 80 bar<br>De transporte<br>"
                                 "<span class=\"muted\">OpenStreetMap (ODbL). OSM tiene el 86 % de los 13.361 km de "
                                 "gasoductos de transporte que declara Enagás GTS.</span>")
        self.assertTrue(got[1].startswith("<b>Gasoducto submarino</b><br><span class=\"muted\">"), got[1])
        self.assertIn("<b>Oleoducto</b><br>Operador: Exolum<br>", got[2])
        self.assertIn("como mucho el 84 % de los más de 4000 km de oleoductos de Exolum", got[2])

    def test_site_tooltips(self):
        got = run(f"""
            const doc = {json.dumps(DOC)}, s = M.sites(doc);
            out(s.map((it) => M.siteTip(doc, it)));
        """)
        self.assertEqual(got[0], "<b>Planta de regasificación de Huelva</b><br>Capacidad técnica firme: 375,8 GWh/día, la "
                                 "que el gestor declara a ENTSOG (vigente desde el 1 de septiembre de 2016)<br>"
                                 "<span class=\"muted\">ENTSOG TP 01-12-2026 https://transparency.entsog.eu/</span>")
        self.assertIn("Capacidad técnica firme del punto virtual VIP Pirineos, que comparte con Larrau: entrada 224,4 "
                      "GWh/día (desde el 1 de julio de 2022) · salida 264,3 GWh/día (desde el 15 de noviembre de 2026)", got[1])
        self.assertIn("que comparte con Irún:", got[2])
        self.assertIn("Capacidad técnica firme que el gestor declara a ENTSOG: entrada 362,1 GWh/día (desde el 1 de "
                      "noviembre de 2026)<br>", got[3])

    def test_english(self):
        got = run(f"""
            const doc = {json.dumps(DOC)}, s = M.sites(doc), index = M.byCell(doc);
            out([M.siteTip(doc, s[0]), M.siteTip(doc, s[1]), M.pipeTip(doc, index, index.get(4)[0], 4), M.diameterText('10.75"')]);
        """, "en")
        self.assertIn("Firm technical capacity: 375.8 GWh/day, as declared by the operator to ENTSOG (in force since 1 "
                      "September 2016)", got[0])
        self.assertIn("virtual point VIP Pirineos, which it shares with Larrau: entry 224.4 GWh/day", got[1])
        self.assertIn("<b>Submarine gas pipeline</b>", got[2])
        self.assertIn("OSM holds 86% of the 13,361 km", got[2])
        self.assertEqual(got[3], "10.75″ (273 mm)")

    def test_site_hit(self):
        got = run("""
            const sites = [{ id: 'a', x: 0, y: 0 }, { id: 'b', x: 3, y: 0 }];
            const size = () => 20;  // css px; Rpx 40 over R 10: 4 px per km, so a reach of 3 km
            out([M.hitSite(sites, 0.5, 0, 40, 10, size)?.id, M.hitSite(sites, 2.6, 0, 40, 10, size)?.id,
                 M.hitSite(sites, 0, 3.5, 40, 10, size)]);
        """)
        self.assertEqual(got, ["a", "b", None])


@unittest.skipUnless(NODE, "node is not installed")
class InstallTest(unittest.TestCase):
    SCRIPT = """
        const X = await import('./web/js/ext/tuberias/index.js');
        const toggles = [], layers = [];
        X.install({ ui: { addMapToggle: (t) => toggles.push(t) }, registerStaticLayer: (l) => layers.push(l),
                    loadData: async () => null, requestDraw() {} });
        out({ toggles: toggles.map((t) => [t.id, t.default, t.icon]), layers: layers.map((l) => [l.id, l.z, l.minRpx]) });
    """

    def test_not_installed_without_the_data_file(self):
        self.assertEqual(run(self.SCRIPT, data=("transit",)), {"toggles": [], "layers": []})

    def test_a_switch_off_by_default_and_two_layers(self):
        self.assertEqual(run(self.SCRIPT), {"toggles": [["tuberias", False, "r-gas"]],
                                            "layers": [["pipes", 54, 10], ["gnl", 64, 10]]})


if __name__ == "__main__":
    unittest.main()
