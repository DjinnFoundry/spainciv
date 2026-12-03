"""The drove roads in the browser: the rules of web/js/ext/canadas/model.js (the lens from canadas.json, the hex's
lines, the itinerary's tooltip and the switch's note), and the tooltip's sentences against the web's game-text rules
(DECISIONS A129, E461, E462). Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(body: str, lang: str = "es"):
    locale = {"es": "es-ES", "en": "en-IE"}[lang]
    prelude = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{locale}', data: ['canadas'] }} }}, null);
        const M = await import('./web/js/ext/canadas/model.js');
        const out = (x) => console.log(JSON.stringify(x));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


DOC = {
    "attribution": "MITECO, Banco de Datos de la Naturaleza, Red General de Vías Pecuarias (2024)",
    "rd": {"title": "Real Decreto 925/2026 <Anexo I>", "url": "https://www.boe.es/x.pdf?a=1&b=2"},
    "rules": {"layer": "Los quince <itinerarios>.", "gaps": "Huecos.", "bands": "Bandas."},
    "lens": {"values": [None, 0, 5.0, 12.3], "domain": [0, 10], "national": 4.2, "description": "Km.", "note": "Ley.",
             "by_type": [None, [0, 0, 0, 0], [0, 0, 40, 10], [100, 23, 0, 0]], "name_idx": [None, None, 1, 0]},
    "names": ["Cañada Real Soriana Oriental", "Vereda <de> Abajo"],
    "itineraries": [{"id": 8, "name": "Cañada Real Soriana Oriental", "great": True, "rd_km": 1065.91, "layer_km": 1024.3},
                    {"id": 14, "name": "Vías pecuarias del Pirineo Oriental-La Marina", "great": False, "rd_km": 215.29,
                     "layer_km": 13.6}],
    "links": [[1, 2, 8, 0], [2, 3, 14, 1]],
}


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_the_lens_takes_its_values_and_says_no_data_for_the_uncovered_communities(self):
        got = run(f"""const d = {json.dumps(DOC)}; const l = M.layer(d);
            out({{values: l.values, domain: l.domain, national: l.national, nul: l.null_label,
                  tips: [0, 1, 2, 3].map((i) => l.tip(i))}});""")
        self.assertEqual(got["values"], DOC["lens"]["values"])
        self.assertEqual(got["national"], 4.2)
        self.assertIn("Sin datos", got["nul"])
        self.assertNotIn(" 0", got["nul"])
        self.assertEqual(got["tips"][0], [])  # no value: no lines
        self.assertEqual(got["tips"][1], [])  # a covered hex without roads: its 0 says it
        self.assertEqual(got["tips"][2], ["vereda 4,0 km · colada y otras 1,0 km", "La más larga: Vereda <de> Abajo"])
        self.assertEqual(got["tips"][3][0], "cañada 10,0 km · cordel 2,3 km")

    def test_pieces_split_the_cañadas_reales_from_the_groups(self):
        self.assertEqual(run(f"out(M.pieces({json.dumps(DOC)}))"), [[1, 2, 0], [2, 3, 1]])

    def test_the_link_tooltip_has_one_rounded_figure_per_sentence(self):
        for lang in ("es", "en"):
            html = run(f"""const d = {json.dumps(DOC)};
                out([M.linkTip(d, {{it: 8, name: 0}}), M.linkTip(d, {{it: 14, name: 1}})]);""", lang)
            great, group = html
            self.assertNotIn("Aquí se llama", great)  # the local name is the itinerary's
            self.assertIn("&lt;de&gt;", group)  # data escaped
            sentences = [s for s in re.sub(r"<[^>]+>", "\n", group).split("\n") if s.strip()][1:-1]
            self.assertEqual(len(sentences), 3, sentences)
            for s in sentences:
                self.assertEqual(web_problems(s, lang), [], s)
            self.assertNotIn("1065", great.replace(".", "").replace(",", ""))
            self.assertIn("1100", great.replace(".", "").replace(",", ""))

    def test_the_note_folds_the_exact_figures_and_cites_the_decree(self):
        html = run(f"out(M.howHtml({json.dumps(DOC)}))")
        self.assertIn("Los quince &lt;itinerarios&gt;.", html)
        self.assertIn("<details>", html)
        self.assertIn("1065,9", html)
        self.assertIn("13,6", html)
        self.assertIn('href="https://www.boe.es/x.pdf?a=1&amp;b=2"', html)


if __name__ == "__main__":
    unittest.main()
