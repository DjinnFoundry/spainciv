"""The power cuts lens in the browser: the rules (web/js/ext/cortes/model.js) on a made-up file (minutes, a zone and a
period switch in whole minutes, each zone's scale, the ranks, the count over the legal reference, Spain's rural
dispersa against urban, a zone a province lacks), the Energy advisor's sentences (web/js/ext/advisors/views/
energyOutages.js: one rounded figure each, in both languages, the main causes of the top province without a figure, and
no section without the file), and the extension (web/js/ext/cortes/index.js) installed on Spain's data and opened from
links: after the installed renewables, the tooltip, a zone switch that only refreshes the lens and changes its scale, a
province click, a file that does not load, and the stylesheet's classes. Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/cortes.json"


def row(h, own=None, programmed=0.0, force=0.0, mva=100, transport=0.0):
    own = h - programmed - force - transport if own is None else own
    return [h, programmed, own, force, 0.0, transport, 1.0, mva, 1000]


# Three provinces of a made-up file: Lugo (27) with every zone, Madrid (28), Ceuta (51) without RD and without 2020.
DOC = {
    "years": [2020, 2021], "mean": {"from": 2020, "to": 2021},
    "zones": [{"id": "U", "name": "Urbana", "limit_h": 1.5, "scale_max_min": 90},
              {"id": "S", "name": "Semiurbana", "limit_h": 3.5, "scale_max_min": 210},
              {"id": "RC", "name": "Rural concentrada", "limit_h": 6, "scale_max_min": 360},
              {"id": "RD", "name": "Rural dispersa", "limit_h": 9, "scale_max_min": 540},
              {"id": "T", "name": "Todas las zonas", "scale_max_min": 270}],
    "causes": [{"id": "programmed", "name": "obras programadas"}, {"id": "own", "name": "averías de la red"},
               {"id": "force", "name": "fuerza mayor"}, {"id": "third", "name": "terceros"},
               {"id": "transport_generation", "name": "transporte y generación"}],
    "data": {
        "27": {"T": {"mean": row(3.0), "2020": row(2.0), "2021": row(4.0, own=2.0, programmed=1.0, force=1.0)},
               "U": {"mean": row(0.5), "2020": row(0.5), "2021": row(0.5)},
               "RD": {"mean": row(10.0), "2020": row(8.0, programmed=0.5), "2021": row(12.0, programmed=4.0)}},
        "28": {"T": {"mean": row(0.5), "2020": row(0.5), "2021": row(0.5)},
               "U": {"mean": row(0.4), "2020": row(0.4), "2021": row(0.4)},
               "RD": {"mean": row(1.0), "2020": row(1.0), "2021": row(1.0)}},
        "51": {"T": {"2021": row(2.6)}, "U": {"2021": row(2.6)}},
    },
    "spain": {"T": {"mean": row(1.2), "2021": row(1.1), "2020": row(1.3)},
              "U": {"mean": row(0.7), "2021": row(0.7), "2020": row(0.7)},
              "RD": {"mean": row(2.94), "2021": row(2.8), "2020": row(3.08)}},
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: __DATA__ } }, null);
const M = await import('./web/js/ext/cortes/model.js');
const A = await import('./web/js/ext/advisors/views/energyOutages.js');
const out = (x) => console.log(JSON.stringify(x));
const names = new Map([['27', 'Lugo'], ['28', 'Madrid'], ['51', 'Ceuta']]);
const doc = """ + json.dumps(DOC) + ";\n"


def run(body: str, lang: str = "es", data=("cortes",)):
    script = HEAD.replace("__LANG__", json.dumps(lang)).replace("__DATA__", json.dumps(list(data))) + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_minutes_periods_and_rows(self):
        got = run("""out([[1.91, 0.5, null, 6.74].map(M.minutes), M.periods(doc), M.rowOf(doc, '51', 'RD', 'mean'),
                         M.rowOf(doc, 'ES', 'T', '2021')[0], M.parsePeriod(doc, '2019'), M.parsePeriod(doc, 'mean'),
                         M.parseZone(doc, 'RD'), M.parseZone(doc, 'X')]);""")
        self.assertEqual(got[0], [115, 30, None, 404])
        self.assertEqual(got[1], ["mean", "2021", "2020"])
        self.assertIsNone(got[2])  # Ceuta has no rural dispersa
        self.assertEqual(got[3:], [1.1, None, "mean", "RD", None])

    def test_a_zone_and_a_period_switch_the_values(self):
        got = run("""const cells = ['27', '27', null, '28', '51'];
          out([M.hexValues(doc, cells, 'T', 'mean'), M.hexValues(doc, cells, 'RD', '2021'), M.hexValues(doc, cells, 'T', '2020')]);""")
        self.assertEqual(got[0], [180, 180, None, 30, None])  # Ceuta lacks 2020, so no mean
        self.assertEqual(got[1], [720, 720, None, 60, None])  # Ceuta has no rural dispersa
        self.assertEqual(got[2], [120, 120, None, 30, None])

    def test_the_values_are_whole_minutes_and_each_zone_has_its_scale(self):
        got = run("""const d = { ...doc, data: { '15': { T: { mean: [1.336, 0, 1.336, 0, 0, 0, 1, 100, 1] } } } };
          out([M.hexValues(d, ['15'], 'T', 'mean'), doc.zones.map((z) => M.scaleOf(doc, z.id)), M.scaleOf(doc, 'X')]);""")
        self.assertEqual(got[0], [80])  # 80.16 min, as the tooltip's headline and the panel's lists give it
        self.assertEqual(got[1], [90, 210, 360, 540, 270])
        self.assertIsNone(got[2])

    def test_causes_ranks_and_the_count_over_the_legal_reference(self):
        got = run("""out([M.causes(doc, M.rowOf(doc, '27', 'T', '2021')).map((c) => [c.id, c.share]),
                         M.ranks(doc, 'T', '2021', 2), M.ranks(doc, 'RD', '2021', 5),
                         [M.overLimit(doc, 'RD', '2021'), M.overLimit(doc, 'RD', '2020'), M.overLimit(doc, 'U', 'mean'),
                          M.overLimit(doc, 'T', 'mean')], M.unplanned(M.rowOf(doc, '27', 'RD', '2021'))]);""")
        self.assertEqual(got[0], [["own", 0.5], ["programmed", 0.25], ["force", 0.25]])  # zero causes left out
        self.assertEqual(got[1], {"top": [{"code": "27", "h": 4.0}, {"code": "51", "h": 2.6}],
                                  "bottom": [{"code": "28", "h": 0.5}, {"code": "51", "h": 2.6}]})
        self.assertEqual([r["code"] for r in got[2]["top"]], ["27", "28"])
        # Lugo's RD 2021 is 12 h but 4 h planned: 8 unplanned, under the 9 h; in 2020 7.5 unplanned
        self.assertEqual(got[3], [0, 0, 0, None])
        self.assertEqual(got[4], 8.0)

    def test_spain_rural_dispersa_against_urban(self):
        got = run("out([M.ratio(doc, 'mean'), M.ratio(doc, '2021'), M.ratio({ ...doc, spain: { T: doc.spain.T } }, 'mean')]);")
        self.assertAlmostEqual(got[0], 4.2)
        self.assertAlmostEqual(got[1], 4.0)
        self.assertIsNone(got[2])


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorTest(unittest.TestCase):
    def test_one_rounded_figure_a_sentence_in_both_languages(self):
        for lang in ("es", "en"):
            got = run("out(A.sentences(doc, names, LANG));", lang=lang)
            self.assertEqual(len(got), 4)
            self.assertIn("Lugo", got[0])
            self.assertIn("Madrid", got[2])
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
        es = run("out(A.sentences(doc, names, 'es'));")
        self.assertIn("180", es[0])
        self.assertEqual(es[1], "Sobre todo por averías de la propia red.")
        self.assertIn("treinta", es[2])
        self.assertIn("cuatro veces", es[3])
        self.assertTrue(es[3].endswith("de la urbana."))  # the lens shows the same ratio: no claim that no map does

    def test_the_top_province_says_what_mostly_caused_its_minutes(self):
        # Lugo's mean mostly force majeure (a storm year); then force majeure and transmission together; then no pair
        # of causes passing half, so no sentence
        rows = {"force": row(3.0, own=0.5, force=2.0, programmed=0.5),
                "pair": row(3.0, own=0.6, force=0.9, transport=0.9, programmed=0.6),
                "none": [3.0, 0.6, 0.6, 0.6, 0.6, 0.6, 1.0, 100, 1000]}
        body = """const at = (r) => ({ ...doc, data: { ...doc.data, '27': { ...doc.data['27'], T: { ...doc.data['27'].T, mean: r } } } });
          out(Object.fromEntries(Object.entries(ROWS).map(([k, r]) => [k, [A.mainCauses(doc, r), A.sentences(at(r), names, LANG)]])));"""
        for lang in ("es", "en"):
            got = run(f"const ROWS = {json.dumps(rows)};\n" + body, lang=lang)
            self.assertEqual(got["force"][0], ["force"])
            self.assertEqual(got["pair"][0], ["force", "transport_generation"])
            self.assertEqual(got["none"][0], [])
            self.assertEqual(len(got["none"][1]), 3)
            cause = got["force"][1][1]
            self.assertEqual(cause, "Sobre todo por fuerza mayor." if lang == "es" else "Mostly from force majeure.")
            self.assertEqual(got["pair"][1][1], "Sobre todo por fuerza mayor y fallos de transporte y generación."
                             if lang == "es" else "Mostly from force majeure and transmission and generation failures.")
            self.assertIsNone(re.search(r"\d", cause + got["pair"][1][1]))  # no figure (A128)

    def test_no_section_without_the_file(self):
        got = run("""const el = { appended: 0, appendChild() { this.appended++; } };
          await A.mountOutages({ app: { loadData: async () => { throw new Error('asked'); } }, el });
          out(el.appended);""", data=())
        self.assertEqual(got, 0)

    def test_the_energy_view_mounts_the_section(self):
        text = (ROOT / "web/js/ext/advisors/views/energy.js").read_text()
        self.assertIn('import { mountOutages } from "./energyOutages.js";', text)
        self.assertIn("mountOutages(ctx);", text)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or cortes.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es", fail: bool = False):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['cortes'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), {'(() => { throw new Error("offline"); })()' if fail else 'fileL(n)'}), fitBounds: (...a) => fits.push(a),
                                  cam: {{ scale: 1 }}, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            let after = null;
            app.hash.update = () => {{}};
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            (await import('./web/js/ext/cortes/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, key: app.keys.get('cortes').get(), loads, after,
                   group: app.lensById.get('cortes').group, fits: fits.length, heading: lens()?.heading ?? null,
                   painted: lens()?.values.filter((v) => v != null).length ?? null,
                   whole: lens()?.values.every((v) => v == null || Number.isInteger(v)) ?? null, domain: lens()?.domain ?? null,
                   description: lens()?.description ?? null, nullLabel: lens()?.null_label ?? null, refreshed: app.refreshed,
                   scale: els.get('[data-scale]')?.textContent ?? null,
                   title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   spain: els.get('[data-spain]')?.textContent ?? null, ratio: els.get('[data-ratio]')?.textContent ?? null,
                   legal: els.get('[data-legal]')?.textContent ?? null, top: els.get('[data-top]')?.innerHTML ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_on_the_mean_after_the_renewables(self):
        got = self.open("#lens=cortes")
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["key"]), ("cortes", "cortes", ["cortes"], None))
        self.assertEqual((got["after"], got["group"]), ("renewables_mw", "energy"))
        self.assertGreater(got["painted"], 5000)
        self.assertIn("Media 2017–2021", got["title"])
        self.assertIn("España", got["spain"])
        self.assertIn("rural dispersa", got["ratio"])
        self.assertEqual(got["legal"], "")  # all zones: no legal reference
        self.assertTrue(got["whole"])  # whole minutes, as the tooltip's headline shows them
        self.assertEqual(got["domain"], [0, 270])
        self.assertIn("270 minutos, una convención de este mapa", got["scale"])
        self.assertIn("Santa Cruz de Tenerife", got["top"])

    def test_a_link_with_a_zone_and_a_year(self):
        got = self.open("#lens=cortes&cortes=RD.2021")
        self.assertEqual(got["key"], "RD.2021")
        self.assertIn("Rural dispersa · 2021", got["title"])
        self.assertIn("9 horas", got["legal"])
        self.assertEqual(got["domain"], [0, 540])
        self.assertIn("540 minutos, las 9 horas que la ley fija", got["scale"])
        self.assertIn("no dice si alguna lo incumplió", got["legal"])
        self.assertRegex(got["legal"], r"provincias? pasaron? esa cifra|Ninguna provincia")
        got = self.open("#lens=cortes&cortes=X.1999")
        self.assertEqual(got["key"], None)

    def test_a_zone_switch_only_refreshes_the_lens(self):
        got = self.open("#lens=cortes", """
            const before = app.refreshed, values = lens().values;
            els.get('[data-zones]').onclick({ target: { closest: (s) => (s === '[data-zone]' ? { dataset: { zone: 'U' } } : null) } });
            var res = [app.refreshed - before, lens().values !== values];""")
        self.assertEqual(got["res"], [1, True])
        self.assertEqual(got["key"], "U")
        self.assertEqual(got["domain"], [0, 90])  # urban's 1.5 h

    def test_the_english_zone_sentence_reads_without_a_comma(self):
        got = self.open("#lens=cortes&cortes=RD", lang="en")
        self.assertIn("in the rural scattered zone,", got["spain"])
        self.assertNotIn(", scattered zone", got["spain"])

    def test_a_file_that_does_not_load_says_so_on_the_lens(self):
        got = self.open("#lens=cortes", fail=True)
        self.assertEqual(got["lens"], "cortes")
        self.assertEqual(got["description"], "No se han podido cargar los cortes de luz.")
        self.assertEqual(got["nullLabel"], "No se han podido cargar los cortes de luz.")
        self.assertGreaterEqual(got["refreshed"], 1)

    def test_the_tooltip_gives_the_zones_and_the_causes(self):
        for lang, words in (("es", ("Urbana", "Por causa:")), ("en", ("Urban", "By cause:"))):
            got = self.open("#lens=cortes", """
                const at = (code) => app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === code);
                var res = [lens().tip(at('27')), lens().tip(at('51'))];""", lang=lang)
            lugo, ceuta = got["res"]
            self.assertIn(words[0], lugo[0])
            self.assertTrue(lugo[1].startswith(words[1]))
            self.assertIn("sin esa zona" if lang == "es" else "no such zone", ceuta[0])

    def test_a_province_click_flies_there(self):
        got = self.open("#lens=cortes", """
            els.get('[data-top]').onclick({ target: { closest: (s) => (s === '[data-code]' ? { dataset: { code: '38' } } : null) } });""")
        self.assertEqual(got["fits"], 1)

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        got = self.open("#lens=cortes", "var res = [app.dockEl.innerHTML, els.get('[data-top]').innerHTML, els.get('[data-exact]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")


if __name__ == "__main__":
    unittest.main()
