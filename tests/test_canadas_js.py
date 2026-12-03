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
from tests.js_app import app_script, run as run_app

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
    "lens": {"values": [None, 0, 5.0, 12.3], "domain": [0, 10], "national": 4.2, "national_basis": "hexes_covered",
             "description": "Km.", "note": "Ley.",
             "by_type": [None, [0, 0, 0, 0], [0, 0, 40, 10], [100, 23, 0, 0]], "name_idx": [None, None, 1, 0]},
    "names": ["Cañada Real Soriana Oriental", "Vereda <de> Abajo"],
    "itineraries": [{"id": 8, "name": "Cañada Real Soriana Oriental", "great": True, "rd_km": 1065.91, "layer_km": 1024.3},
                    {"id": 14, "name": "Vías pecuarias del Pirineo Oriental-La Marina", "great": False, "rd_km": 215.29,
                     "layer_km": 13.6}],
    "links": [[1, 2, 8, 0], [2, 3, 14, 1]],
}


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_the_lens_takes_its_values_and_says_no_data_for_the_uncovered_provinces(self):
        got = run(f"""const d = {json.dumps(DOC)}; const l = M.layer(d);
            out({{values: l.values, domain: l.domain, national: l.national, basis: l.national_basis, nul: l.null_label,
                  tips: [0, 1, 2, 3].map((i) => l.tip(i))}});""")
        self.assertEqual(got["values"], DOC["lens"]["values"])
        self.assertEqual(got["national"], 4.2)
        self.assertEqual(got["basis"], "hexes_covered")
        self.assertIn("Sin datos", got["nul"])
        self.assertIn("provincia", got["nul"])
        self.assertNotIn(" 0", got["nul"])
        self.assertEqual(got["tips"][0], [])  # no value: no lines
        self.assertEqual(got["tips"][1], ["Ningún tramo en la capa del Ministerio"])  # a 0 is the layer's, not proof
        self.assertEqual(got["tips"][2], ["vereda 4,0 km · colada y otras vías 1,0 km", "La más larga: Vereda <de> Abajo"])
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
            self.assertNotIn("2026", great.split("<span")[0])  # the date is in the citation line only
            # the decree's and the layer's km rounded alike, in digits, so they compare: 1065.91 and 1024.3
            almost, over = {"es": ("casi", "más de"), "en": ("almost", "over")}[lang]
            self.assertIn(f"{almost} {'1100' if lang == 'es' else '1,100'} km", great)
            self.assertIn(f"{over} {'1000' if lang == 'es' else '1,000'} km", great)
            for s in [s for s in re.sub(r"<[^>]+>", "\n", great).split("\n") if s.strip()][1:-1]:
                self.assertEqual(web_problems(s, lang), [], s)

    def test_km_pair_rounds_both_figures_to_the_same_step(self):
        self.assertEqual(run("out(M.kmPair(1065.91, 1024.3, 'es'))"), ["casi 1100", "más de 1000"])
        self.assertEqual(run("out(M.kmPair(215.29, 13.6, 'es'))"), ["casi 220", "más de 10"])
        self.assertEqual(run("out(M.kmPair(240, 243.1, 'en'))"), ["240", "over 240"])

    def test_at_country_zoom_the_lens_comes_before_the_bands(self):
        # at country zoom (Rpx under the roads' threshold) with the lens on, thin bands and the hex's figure; zoomed in,
        # or under another lens, full bands that a pointer picks
        self.assertEqual(run("out([M.lensFirst(true, 6, 10), M.lensFirst(true, 12, 10), M.lensFirst(false, 6, 10)])"),
                         [True, False, False])

    def test_the_hint_says_to_zoom_in_while_the_lens_is_on(self):
        for lang, word in (("es", "Acerca el mapa"), ("en", "Zoom in")):
            on, off = run("const { t } = await import('./web/js/i18n.js');"
                          "out([t(M.hoverKey(true)), t(M.hoverKey(false))])", lang)
            self.assertTrue(on.startswith(word), on)
            self.assertNotIn(word, off)

    def test_the_link_tooltip_reads_for_a_plural_group(self):
        group = run(f"out(M.linkTip({json.dumps(DOC)}, {{it: 14, name: 1}}))")
        self.assertIn("Según el decreto que fija la Red Nacional: casi 220 km.", group)
        self.assertIn("En la capa del Ministerio: más de 10 km.", group)
        self.assertNotIn(" de ella", group)

    def test_the_note_folds_the_exact_figures_and_cites_the_decree(self):
        html = run(f"out(M.howHtml({json.dumps(DOC)}))")
        self.assertIn("Los quince &lt;itinerarios&gt;.", html)
        self.assertIn("<details>", html)
        self.assertIn("1065,9", html)
        self.assertIn("13,6", html)
        self.assertIn('href="https://www.boe.es/x.pdf?a=1&amp;b=2"', html)


# The extension on the stand-in app (tests/js_app.py: the real hash state and a history that Back walks) with the real
# map menu of app/api.js (createMapToggles), whose DOM is plain objects.
WIRING = app_script("canadas", ["canadas"]) + """
globalThis.Path2D ??= class { moveTo() {} lineTo() {} quadraticCurveTo() {} bezierCurveTo() {} arc() {} closePath() {} };
const el = () => Object.assign(node(), { insertBefore() {}, contains: () => false, firstChild: null });
document.createElement = el;
document.body = el();
const { createMapToggles } = await import('./web/js/app/api.js');
const { makeGrid } = await import('./web/js/hex.js');
const menu = createMapToggles({ dock: el(), after: null, area: null, hash: { register: url.register, update: url.schedule } });
const layers = {};
Object.assign(app.ui, { addMapToggle: menu.add, setMapToggle: menu.set, refreshMapToggles: menu.refresh });
Object.assign(app, { w: { ...app.w, grid: makeGrid(world.grid) }, requestDraw() {}, registerStaticLayer(l) { layers[l.id] = l; } });
const sw = () => menu.list().find((x) => x.id === 'canadas')?.on ?? null;
const pick = async (id) => { app.setLens(id); await settle(); };
const now = () => [sw(), location.hash];
"""


def wiring(body: str):
    return run_app(WIRING + body)


@unittest.skipUnless(NODE, "node is not installed")
class WiringTest(unittest.TestCase):
    def test_picking_the_lens_turns_the_switch_on_and_leaving_it_off(self):
        got = wiring("""await go('#lang=es'); const r = [now()]; await pick('vias_pecuarias'); r.push(now());
            await pick('livestock_main'); r.push(now()); out(r);""")
        self.assertEqual(got, [[False, "#lang=es"], [True, "#lens=vias_pecuarias&lang=es"],
                               [False, "#lens=livestock_main&lang=es"]])  # at its default: no layers= in the hash

    def test_a_switch_the_visitor_touched_stays_when_the_lens_is_left(self):
        got = wiring("""await go('#lang=es'); await pick('vias_pecuarias'); app.ui.setMapToggle('canadas', false);
            await settle(); const off = now(); app.ui.setMapToggle('canadas', true); await settle(); await pick('livestock_main');
            out([off, now()]);""")
        self.assertEqual(got, [[False, "#lens=vias_pecuarias&lang=es&layers=none"],
                               [True, "#lens=livestock_main&lang=es&layers=canadas"]])

    def test_arriving_by_the_address_turns_the_switch_on_without_new_history(self):
        # a link pasted in the address bar, then Back and Forward: the layers= restore that follows the lens leaves
        # the switch on with the lens and off without it, and nothing is pushed on the way
        got = wiring("""await go('#lens=livestock_main&lang=es'); const r = [now()];
            await paste('#lens=vias_pecuarias&lang=es'); r.push(now(), stack.length);
            await back(); r.push(now(), stack.length); out(r);""")
        self.assertEqual(got, [[False, "#lens=livestock_main&lang=es"], [True, "#lens=vias_pecuarias&lang=es"], 2,
                               [False, "#lens=livestock_main&lang=es"], 2])

    def test_an_address_that_lists_the_layers_keeps_what_it_says(self):
        got = wiring("""await go('#lang=es'); await paste('#lens=vias_pecuarias&layers=none&lang=es'); const a = now();
            await paste('#lens=livestock_main&layers=canadas&lang=es'); out([a, now()]);""")
        self.assertEqual(got, [[False, "#lens=vias_pecuarias&layers=none&lang=es"],
                               [True, "#lens=livestock_main&layers=canadas&lang=es"]])

    def test_a_fresh_load_on_the_lens_turns_the_switch_on_unless_the_link_lists_the_layers(self):
        self.assertEqual(wiring("await go('#lens=vias_pecuarias&lang=es'); out(now())"),
                         [True, "#lens=vias_pecuarias&lang=es"])
        self.assertEqual(wiring("await go('#lens=vias_pecuarias&layers=none&lang=es'); out(sw())"), False)

    def test_at_country_zoom_with_the_lens_on_a_pointer_gets_the_hex(self):
        got = wiring("""await go('#lens=vias_pecuarias&lang=es'); const L = layers.canadas;
            const lensSig = L.sig(); await pick('livestock_main'); app.ui.setMapToggle('canadas', true);
            out([L.visible(), L.hit(0, 0, 6), lensSig, L.sig()]);""")
        self.assertEqual(got[0], True)
        self.assertNotEqual(got[2], got[3])  # the cache redraws: thin bands with the lens, full without
        self.assertTrue(run_app(WIRING + """await go('#lens=vias_pecuarias&lang=es');
            out(layers.canadas.hit(0, 0, 6))""") is None)


if __name__ == "__main__":
    unittest.main()
