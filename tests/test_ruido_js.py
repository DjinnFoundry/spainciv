"""The night noise lens in the browser: the rules (web/js/ext/ruido/model.js) on a made-up file (the legend's steps,
null against 0, the main source, three units then «y n más», the panel's order by kind and name, one rounded figure a
sentence that passes the web's copy rules in both languages), and the extension (web/js/ext/ruido/index.js) installed
on Spain's built data: after the bathing waters, the tooltip, the panel and its «Sin mapa», and a unit's link. Run with
node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/ruido.json"


def unit(key, kind, name, people_55, source="road", province=None, cells=(1,)):
    people = None if people_55 is None else {"5559": people_55, "6064": 0, "6569": 0, "70": 0}
    return {"key": key, "kind": kind, "name": name, "source": source, "people": people, "people_55": people_55,
            "author": "Autor", "cells": list(cells), **({"province": province} if province else {})}


DOC = {
    "mapped": [1, 2, 3, 4], "categories": ["road", "rail", "air", "industry"],
    "cells": {"1": {"share": 12.3, "by": {"road": 11.0, "rail": 1.2}, "units": [0, 1, 2, 3, 4]},
              "2": {"share": 0.4, "by": {"air": 0.4}, "units": [5]},
              "3": {"share": 25.0, "by": {"road": 25.0}, "units": [1]}},
    "units": [unit("ag:z", "agglomeration", "Zaragoza", 137449, source="all"),
              unit("ca:a2", "road", "A-2", 912, province="50"),
              unit("fc:l1", "rail", "Línea 1", None),
              unit("ag:m", "agglomeration", "Madrid", 337200, source="road"),
              unit("ca:a15", "road", "A-15", 0, province="42"),
              unit("ae:lemd", "airport", "Adolfo Suárez Madrid-Barajas", 50)],
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['ruido'] } }, null);
const M = await import('./web/js/ext/ruido/model.js');
const out = (x) => console.log(JSON.stringify(x));
const provinces = new Map([['50', 'Zaragoza'], ['42', 'Soria']]);
const province = (c) => provinces.get(c) ?? c;
const doc = """ + json.dumps(DOC) + ";\n"


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", HEAD.replace("__LANG__", json.dumps(lang)) + body],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def unit_lines(lang: str) -> list[str]:
    """Every unit sentence of the made-up file (tests/test_web_copy.py holds them to the copy rules too)."""
    return run("out(doc.units.map((u) => M.unitLine(u, province)));", lang)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_steps_null_and_zero(self):
        got = run("""out([[null, 0, 0.001, 0.99, 1, 4.9, 5, 10, 19.9, 20, 100].map(M.step),
                         M.hexValues(doc, 6, [0, 0, 0, 0, 0, -1])]);""")
        self.assertEqual(got[0], [None, 0, 1, 1, 2, 2, 3, 4, 4, 5, 5])
        # hex 0: no map (null); 1: 12.3 %; 2: 0.4 %; 3: 25 %; 4: mapped, nothing at 55 dB (0); 5: off land
        self.assertEqual(got[1], [None, 4, 1, 5, 0, None])

    def test_main_source_and_three_units(self):
        got = run("""out([M.mainSource(doc.cells[1]), M.mainSource(doc.cells[2]), M.mainSource(undefined),
                         M.hexUnits(doc, 1).shown.map((u) => u.key), M.hexUnits(doc, 1).more, M.hexUnits(doc, 3).more,
                         M.hexUnits(doc, 0)]);""")
        self.assertEqual(got[:3], ["road", "air", None])
        self.assertEqual(got[3], ["ag:z", "ca:a2", "fc:l1"])
        self.assertEqual(got[4:6], [2, 0])
        self.assertEqual(got[6], {"shown": [], "more": 0})

    def test_panel_order_is_by_kind_and_name_never_by_people(self):
        got = run("out([M.rows(doc).map((u) => u.key), M.ofKind(doc, 'road').map((u) => u.key), M.unitByKey(doc, 'x')]);")
        self.assertEqual(got[0], ["ag:m", "ag:z", "ca:a15", "ca:a2", "fc:l1", "ae:lemd"])
        self.assertEqual(got[1], ["ca:a15", "ca:a2"])
        self.assertIsNone(got[2])

    def test_unit_lines(self):
        es = unit_lines("es")
        self.assertEqual(es[0], "Aglomeración de Zaragoza: casi 140.000 personas duermen con 55 dB o más, todas las "
                                "fuentes juntas.")
        self.assertEqual(es[1], "A-2 en Zaragoza: más de 900 personas con 55 dB o más a lo largo del tramo.")
        self.assertEqual(es[2], "Línea 1: su mapa no da cuántas personas.")
        self.assertIn("por el tráfico", es[3])
        self.assertEqual(es[4], "A-15 en Soria: su mapa no cuenta a nadie con 55 dB o más.")
        en = unit_lines("en")
        self.assertTrue(en[0].startswith("Zaragoza agglomeration: almost 140,000 people"))
        for lang, lines in (("es", es), ("en", en)):
            for text in lines:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or ruido.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['ruido'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const fits = [];
            Object.assign(app, {{ fitBounds: (...a) => fits.push(a), cam: {{ scale: 1 }}, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            app.lensById.set('aguas_bano', {{ id: 'aguas_bano', group: 'hazards' }});
            let after = null;
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            (await import('./web/js/ext/ruido/index.js')).install(app);
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const lens = app.lensById.get('ruido');
            const d = file('ruido');
            const loud = Object.keys(d.cells).map(Number);
            const quiet = d.mapped.find((c) => !d.cells[c]);
            const none = lens.values.findIndex((v, i) => v == null && world.owner[i] >= 0);
            const busiest = loud.sort((a, b) => d.cells[b].units.length - d.cells[a].units.length)[0];
            out({{ mode: app.mode, lens: app.state.lens?.id ?? null, after, group: lens.group, refreshed: app.refreshed,
                   painted: lens.values.filter((v) => v != null).length, zeros: lens.values.filter((v) => v === 0).length,
                   tipLoud: lens.tip(busiest), tipQuiet: lens.tip(quiet), tipNone: lens.tip(none),
                   html: app.dockEl?.innerHTML ?? '', key: app.keys.get('ruido').get(), fits: fits.length }});
        """, PRELUDE + SPAIN)

    def test_the_lens_and_the_panel(self):
        got = self.open("#lens=ruido")
        self.assertEqual((got["mode"], got["lens"], got["after"], got["group"]), ("ruido", "ruido", "aguas_bano", "hazards"))
        self.assertGreater(got["painted"], 200)
        self.assertGreater(got["zeros"], 0)
        self.assertLessEqual(len(got["tipLoud"]), 5)  # the share, three units, «y n más»
        self.assertIn("del hexágono pasa de 55 dB", got["tipLoud"][0])
        self.assertIn("ningún punto", got["tipQuiet"])
        self.assertIn("no hay mapa", got["tipNone"])
        for k in ("Hay mapa de", "Sin mapa", "Aglomeraciones de la 4.ª fase sin mapa", "Cifras exactas", "SICA"):
            self.assertIn(k, got["html"])
        self.assertIsNone(got["key"])

    def test_a_unit_link_flies_to_it(self):
        d = json.loads(BUILT.read_text())
        key = next(u["key"] for u in d["units"] if u["kind"] == "airport" and u["cells"])
        got = self.open(f"#lens=ruido&ruido={key}")
        self.assertEqual((got["key"], got["fits"]), (key, 1))


if __name__ == "__main__":
    unittest.main()
