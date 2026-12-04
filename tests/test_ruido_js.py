"""The night noise lens in the browser: the rules (web/js/ext/ruido/model.js) on a made-up file (the legend's steps,
null against 0, the main source, three units then «y n más», the panel's order by kind and name, one rounded figure a
sentence that passes the web's copy rules in both languages), and the extension (web/js/ext/ruido/index.js) installed
on Spain's built data: after the bathing waters, the tooltip, the panel and its «Sin mapa», and a unit's link. Run with
node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/ruido.json"


def unit(key, kind, name, people_55, source="road", province=None, cells=(1,), stretch=None, author="Autor"):
    people = None if people_55 is None else {"5559": people_55, "6064": 0, "6569": 0, "70": 0}
    return {"key": key, "kind": kind, "name": name, "source": source, "people": people, "people_55": people_55,
            "author": author, "cells": list(cells), **({"province": province} if province else {}),
            **({"stretch": stretch} if stretch else {})}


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
              unit("ae:lemd", "airport", "Adolfo Suárez Madrid-Barajas", 50),
              unit("ca:a7a", "road", "A-7", 30, province="50", stretch="4", author="Ministerio"),
              unit("ca:a7b", "road", "A-7", 40, province="50", stretch="4", author="Junta", cells=())],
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


# A road's reference (A-2, AP-7, N-340) and stretch («tramo 4») are its name and «55 dB o más» the lens's threshold,
# not figures: they leave a unit sentence before the copy rules count its numbers (game_copy.web_problems), here and in tests/test_web_copy.py.
ROAD_REF = re.compile(r"\b(?:A|AP|AC|AS|B|BP|BV|C|CA|CM|CV|EX|GC|GI|GIV|LP|LR|LZ|M|MA|N|NA|PA|PO|SO|T|TF|V)-\d{1,4}\b")
THRESHOLD = re.compile(r"\b55 dB (?:o más|or more)\b|, (?:tramo|stretch) \w+")


def names_out(text: str) -> str:
    return THRESHOLD.sub("", ROAD_REF.sub("", text))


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
        self.assertEqual(got[0], ["ag:m", "ag:z", "ca:a15", "ca:a2", "ca:a7a", "ca:a7b", "fc:l1", "ae:lemd"])
        self.assertEqual(got[1], ["ca:a15", "ca:a2", "ca:a7a", "ca:a7b"])
        self.assertIsNone(got[2])

    def test_share_line(self):
        got = run("out([0.003, 0.009, 0.01, 0.05, 0.4, 12.34].map(M.shareLine));")
        self.assertEqual(got[0], "Menos del 0,01 % del hexágono llega a 55 dB o más de noche.")
        self.assertEqual(got[1], got[0])
        self.assertEqual(got[2:5], ["El 0,01 % del hexágono llega a 55 dB o más de noche.",
                                    "El 0,05 % del hexágono llega a 55 dB o más de noche.",
                                    "El 0,4 % del hexágono llega a 55 dB o más de noche."])
        self.assertEqual(run("out(M.shareLine(0.003));", "en"), "Less than 0.01% of the hex reaches 55 dB or more at night.")
        self.assertEqual(run("out(M.step(0.003));"), 1)  # the legend keeps it in «Menos del 1 %»

    def test_names_and_labels(self):
        got = run("out([M.unitName(doc.units[6], province), M.labels(M.ofKind(doc, 'road'), province)]);")
        self.assertEqual(got[0], "A-7 en Zaragoza, tramo 4")
        # two authorities map one stretch: the label says whose
        self.assertEqual(got[1], ["A-15 en Soria", "A-2 en Zaragoza", "A-7 en Zaragoza, tramo 4 · Ministerio",
                                  "A-7 en Zaragoza, tramo 4 · Junta"])
        self.assertEqual(run("out(M.unitName(doc.units[6], province));", "en"), "A-7 in Zaragoza, stretch 4")

    def test_unit_lines(self):
        es = unit_lines("es")
        self.assertEqual(es[0], "Aglomeración de Zaragoza: casi 140.000 personas viven con la fachada más expuesta a "
                                "55 dB o más de noche, todas las fuentes juntas.")
        self.assertEqual(es[1], "A-2 en Zaragoza: más de 900 personas con 55 dB o más a lo largo del tramo.")
        self.assertEqual(es[2], "Línea 1: su mapa no da cuántas personas.")
        self.assertIn("por el tráfico", es[3])
        self.assertEqual(es[4], "A-15 en Soria: su mapa no cuenta a nadie con 55 dB o más.")
        en = unit_lines("en")
        self.assertTrue(en[0].startswith("Zaragoza agglomeration: almost 140,000 people"))
        for lang, lines in (("es", es), ("en", en)):
            for text in lines:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(names_out(text), lang), [])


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
        self.assertIn("del hexágono llega a 55 dB o más", got["tipLoud"][0])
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
        # the panel marks its row, in an open group
        self.assertRegex(got["html"], r'<details class="mu-details" open><summary>[^<]*aeropuerto')
        self.assertIn(f'data-unit="{key}" title="Ir a sus hexágonos" aria-current="true"', got["html"])

    def test_rows_without_a_hex_have_no_button(self):
        d = json.loads(BUILT.read_text())
        got = self.open("#lens=ruido")
        for u in d["units"]:
            if not u["cells"]:
                self.assertNotIn(f'data-unit="{u["key"]}"', got["html"])
        self.assertEqual(got["html"].count("· sin hexágono"), sum(not u["cells"] for u in d["units"]))
        near = next(u["key"] for u in d["units"] if u.get("near"))
        self.assertIn(f'data-unit="{near}" title="Ir al hexágono de tierra más cercano', got["html"])


if __name__ == "__main__":
    unittest.main()
