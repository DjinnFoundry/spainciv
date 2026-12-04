"""The Roman roads in the browser: the rules of web/js/ext/calzadas/model.js (piece classes, tooltips, the note) and when
web/js/ext/calzadas/index.js installs (DECISIONS E671, E672). Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(body: str, lang: str = "es", data=("calzadas",)):
    locale = {"es": "es-ES", "en": "en-IE"}[lang]
    prelude = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const M = await import('./web/js/ext/calzadas/model.js');
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const out = (x) => console.log(JSON.stringify(x));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


DOC = {
    "doi": "10.5281/zenodo.14254118", "attribution": "Pau de Soto, «Roman roads from Hispania», Itiner-e, CC BY 4.0",
    "osm_vintage": "OpenStreetMap (Geofabrik), 2026-11-30",
    "rules": {"note": "Las calzadas <de> Hispania.", "certainty": "Certeza.", "follow": "Regla.", "caveat": "Ojo."},
    "segments": [
        {"name": "Caesaraugusta – Segontia", "type": "main", "cert": "conjectured", "bib": "Magallón, 1991", "km": 182.9,
         "follow": {"ref": "A-2", "km": 88.1}},
        {"name": "Iluro – Arunda", "type": "secondary", "cert": "hypothetical", "bib": None, "km": 46.8, "follow": None},
        {"name": "Augusta Emerita – Turmulus", "type": "main", "cert": "certain", "bib": None, "km": 91.2,
         "follow": None},
        {"name": "A <b>", "type": "secondary", "cert": "conjectured", "bib": "X & Y", "km": 0.2, "follow": None},
    ],
    "links": [[1, 2, 0], [2, 3, 1], [3, 4, 2], [4, 5, 3]],
    "totals": {"km": 34687.5, "km_main": 8684.8, "km_secondary": 26002.7, "km_certain": 223.3,
               "km_conjectured": 34341.6, "km_hypothetical": 122.5, "km_removed": 74.5, "km_outside": 6630.6,
               "segments": 643, "segments_followed": 135, "segments_hidden": 40, "km_hidden": 319.5, "km_followed": 2790.0, "km_followed_main": 1394.0,
               "follow": {"km": 1, "cos": 0.9, "run_km": 5}},
}


def figures(line: str) -> list[str]:
    return re.findall(r"\d[\d.,]*", re.sub(r"\bA-\d+", "", line))


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def tips(self, lang="es"):
        return run(f"""
            const doc = {json.dumps(DOC)}, index = M.byCell(doc);
            out([M.pieces(doc), [0, 1, 2, 3].map((seg) => M.linkTip(doc, {{ seg }})),
                 index.get(2).map((it) => [it.seg, it.cls])]);
        """, lang)

    def test_piece_classes(self):
        pieces, _, index = self.tips()
        self.assertEqual(pieces, [[1, 2, 0], [2, 3, 3], [3, 4, 0], [4, 5, 2]])  # main, secondary dashed, main, secondary
        self.assertEqual(index, [[0, 0], [1, 3]])

    def test_tooltips_per_certainty_with_one_rounded_figure_per_sentence(self):
        _, tips, _ = self.tips()
        main, hyp, certain, tiny = (t.split("<br>") for t in tips)
        self.assertEqual(main[0], "<b>Calzada principal: Caesaraugusta – Segontia</b>")
        self.assertEqual(main[1], "Trazado aproximado: la calzada está identificada, pero su línea se trazó con menos "
                                  "precisión que la de las seguras.")
        self.assertEqual(main[2], "Más de 180 km en España.")
        self.assertEqual(main[3], "La A-2 va por aquí casi 90 km.")
        self.assertEqual(main[4], '<span class="muted">Fuente: Magallón, 1991. Atlas Itiner-e, CC BY 4.0.</span>')
        self.assertEqual(hyp[0], "<b>Calzada secundaria: Iluro – Arunda</b>")
        self.assertEqual(hyp[1], "Calzada supuesta: faltan pruebas para darla por cierta.")
        self.assertEqual(hyp[3], '<span class="muted">Atlas Itiner-e, CC BY 4.0.</span>')  # no follow, no reference
        self.assertEqual(certain[1], "Trazado seguro: documentado con precisión.")
        self.assertEqual(len(certain), 4)
        self.assertEqual(tiny[0], "<b>Calzada secundaria: A &lt;b&gt;</b>")  # escaped
        self.assertNotIn("km en España", tips[3])  # under half a km: no length
        self.assertIn("Fuente: X &amp; Y.", tips[3])
        for tip in tips:
            for line in tip.split("<br>")[:-1]:
                self.assertLessEqual(len(figures(line)), 1, line)

    def test_english(self):
        _, tips, _ = self.tips("en")
        main = tips[0].split("<br>")
        self.assertEqual(main[0], "<b>Main Roman road: Caesaraugusta – Segontia</b>")
        self.assertEqual(main[2], "Over 180 km in Spain.")
        self.assertEqual(main[3], "The A-2 runs along it for almost 90 km.")
        self.assertTrue(main[1].startswith("Conjectured line: the road is identified"))
        self.assertTrue(tips[1].split("<br>")[1].startswith("Hypothetical road"))
        self.assertNotIn("autovía", " ".join(tips))

    def test_the_english_fold(self):
        html = run(f"out(M.howHtml({json.dumps(DOC)}));", "en")
        self.assertIn("A motorway runs along 135 of the 643 segments on the map", html.replace(",", ""))
        self.assertIn("Motorways: © OpenStreetMap contributors, ODbL (", html)
        self.assertIn("<td>Hypothetical</td>", html)

    def test_no_hidden_sentence_without_hidden_segments(self):
        doc = json.loads(json.dumps(DOC))
        doc["totals"]["segments_hidden"] = 0
        self.assertNotIn("Otros", run(f"out(M.howHtml({json.dumps(doc)}));"))

    def test_the_how_fold(self):
        html = run(f"out(M.howHtml({json.dumps(DOC)}));")
        self.assertTrue(html.startswith("<details><summary>Cómo se hace</summary><p>Certeza.</p>"))
        self.assertIn("<td>Principales</td><td class=\"n\">8685</td>", html.replace(".", ""))
        self.assertIn("Una autovía va por 135 de los 643 tramos del mapa: 2790 km, el 8", html.replace(".", ""))
        self.assertIn("Otros 40 tramos (320 km) van por los mismos enlaces", html)
        self.assertIn("<p>Regla.</p><p>Ojo.</p>", html)
        self.assertIn('<a href="https://doi.org/10.5281/zenodo.14254118" target="_blank" rel="noopener">Pau de Soto, '
                      '«Roman roads from Hispania», Itiner-e, CC BY 4.0</a>, pasadas a los enlaces entre hexágonos.', html)
        self.assertIn("Autovías: © colaboradores de OpenStreetMap, ODbL (OpenStreetMap (Geofabrik), 2026-11-30).", html)
        self.assertIn("<td>Supuestas</td><td class=\"n\">123</td><td class=\"n\">0,4", html)  # a decimal under 1 %


@unittest.skipUnless(NODE, "node is not installed")
class InstallTest(unittest.TestCase):
    APP = """
        const X = await import('./web/js/ext/calzadas/index.js');
        const toggles = [], layers = [];
        let calls = 0;
        const app = { ui: { addMapToggle: (t) => toggles.push(t) }, registerStaticLayer: (l) => layers.push(l),
                      requestDraw() {}, w: { grid: makeGrid({ radius: 10, cols: 8, rows: 3 }) },
                      loadData: async () => (++calls === 1 ? Promise.reject(new Error('offline'))
                                                            : { links: [], segments: [], rules: { note: 'Nota.' } }) };  // no Path2D in node
        X.install(app);
        const settle = () => new Promise((r) => setTimeout(r, 0));
    """

    def test_not_installed_without_the_data_file(self):
        got = run(self.APP + "out([toggles.length, layers.length]);", data=("tuberias",))
        self.assertEqual(got, [0, 0])

    def test_a_switch_off_by_default_and_one_layer_under_the_drove_roads(self):
        got = run(self.APP + "out([toggles.map((t) => [t.id, t.default, t.get()]), layers.map((l) => [l.id, l.z])]);")
        self.assertEqual(got, [[["calzadas", False, False]], [["calzadas", 52]]])

    def test_switching_on_loads_once_and_a_failed_load_is_tried_again(self):
        got = run(self.APP + """
            console.warn = () => {};
            const [tg] = toggles, [layer] = layers;
            tg.set(true);
            const during = tg.note().includes('Cargando');
            await settle();
            const first = [during, layer.visible(), tg.note().includes('No se han podido cargar')];
            tg.set(false); tg.set(true); await settle();
            const second = [layer.visible(), calls, tg.note().startsWith('<p>Nota.</p>')];
            tg.set(false); tg.set(true); await settle();
            out([first, second, calls]);
        """)
        self.assertEqual(got, [[True, False, True], [True, 2, True], 2])  # loaded once: no third call


if __name__ == "__main__":
    unittest.main()
