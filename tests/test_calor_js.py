"""The heat-attributed deaths lens in the browser: the rules of web/js/ext/calor/model.js on a made-up file (running
sums, rates, AEMET's warning states, the provisional flag, the alphabetical picker), its sentences in Spanish and
English held to the web's game-text rules (game_copy.web_problems, DECISIONS A128/A129), and the panel on the stub app
of tests/test_lens_panel_js.py opened from a link, Spain's calor.json and avisos.json both in. Run with node; skipped
without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE as PANEL, SPAIN as PANEL_SPAIN, run as run_panel

NODE = shutil.which("node")
SPAIN_FILE = ROOT / "sites/es/data/calor.json"

PRELUDE = """
const M = await import('./web/js/ext/calor/model.js');
const out = (x) => console.log(JSON.stringify(x));
// Two summers of three days; two provinces with 2 and 1 land zones; the archive starts on the second summer's first
// day and has a gap on its last.
const doc = {
  summers: [2017, 2018], starts: [0, 3], provisional_from: '2018-05-18',
  dates: ['2017-05-16', '2017-05-17', '2017-05-18', '2018-05-16', '2018-05-17', '2018-05-18'],
  spain: [1, 2, 0, 0.5, 3, 4], provinces: { '01': [1, 0, 0, 0.5, 1, 4], '02': [0, 2, 0, 0, 2, 0] },
  pop: { 2017: { '01': 1000, '02': 2000, ES: 3000 }, 2018: { '01': 500, '02': 2000, ES: 2500 } },
  avisos: { first: '2018-05-16', last: '2018-05-18', zones: { '01': 2, '02': 1 }, gaps: [['2018-05-18', '2018-05-18']],
            provinces: { '01': [[3, 1, 0], [4, 2, 0]], '02': [[4, 1, 1]] }, spain: [[3, 1, 0], [4, 3, 1]] },
};
const tr = (key, vars = {}) => [key, vars];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def table(lang: str) -> dict:
    res = subprocess.run([NODE, "--input-type=module", "-e",
                          f"const t = (await import('./web/js/i18n/{lang}.js')).default; console.log(JSON.stringify(t));"],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_running_sums_restart_each_summer_and_rates_use_its_padron(self):
        got = run("out([M.figures(doc, 1, '01'), M.figures(doc, 2), M.figures(doc, 3, '01'), M.figures(doc, 5, '01'),"
                  " M.summerOf(doc, 2), M.summerOf(doc, 3), M.summerSpan(doc, 4)]);")
        self.assertEqual(got[0], {"total": 1, "day": 0, "pop": 1000, "rate": 100})
        self.assertEqual(got[1], {"total": 3, "day": 0, "pop": 3000, "rate": 100})
        self.assertEqual(got[2], {"total": 0.5, "day": 0.5, "pop": 500, "rate": 100})  # a new summer starts at 0
        self.assertEqual(got[3], {"total": 5.5, "day": 4, "pop": 500, "rate": 1100})
        self.assertEqual(got[4:], [0, 1, [3, 5]])

    def test_hex_values_and_summer_totals(self):
        got = run("out([Array.from(M.hexValues(doc, 4, [0, 1, -1, 0], ['01', '02'], new Array(4))), M.summerTotals(doc)]);")
        self.assertEqual(got[0], [300, 100, None, 300])
        self.assertEqual(got[1], [{"year": 2017, "total": 3}, {"year": 2018, "total": 7.5}])

    def test_warning_states(self):
        got = run("out([M.warning(doc, 0, '01'), M.warning(doc, 3, '01'), M.warning(doc, 4, '01'), M.warning(doc, 4, '02'),"
                  " M.warning(doc, 3, '02'), M.warning(doc, 5, '02'), M.warning(doc, 4)]);")
        self.assertEqual(got[0], {"state": "noarchive", "o": None, "r": None, "of": 2})  # before the archive: no state
        self.assertEqual(got[1]["state"], "part")
        self.assertEqual(got[2]["state"], "all")
        self.assertEqual(got[3]["state"], "red-all")
        self.assertEqual(got[4], {"state": "none", "o": 0, "r": 0, "of": 1})
        self.assertEqual(got[5]["state"], "gap")
        self.assertEqual(got[6], {"state": "red-part", "o": 3, "r": 1, "of": 3})

    def test_provisional_and_the_alphabetical_picker(self):
        got = run("out([[0, 4, 5].map((k) => M.provisional(doc, k)),"
                  " M.provinceOptions([['28', 'Madrid'], ['05', 'Ávila'], ['01', 'Araba/Álava'], ['48', 'Bizkaia']], 'es-ES', 'España')]);")
        self.assertEqual(got[0], [False, False, True])
        self.assertEqual(got[1], [["ES", "España"], ["01", "Araba/Álava"], ["05", "Ávila"], ["48", "Bizkaia"], ["28", "Madrid"]])

    def test_the_tooltip_lines(self):
        got = run("out([M.tipLines(doc, 5, '01', 'es', tr), M.tipLines(doc, 3, '02', 'en', tr), M.spainWarningLines(doc, 4, tr),"
                  " M.spainWarningLines(doc, 0, tr)]);")
        self.assertEqual(got[0], [["calor.total.many", {"n": "casi seis"}], ["calor.day.many", {"n": "cuatro"}],
                                  ["calor.aviso.gap", {}], ["calor.provisional", {}]])
        self.assertEqual(got[1], [["calor.total.zero", {"n": ""}], ["calor.day.zero", {"n": ""}], ["calor.aviso.none", {}]])
        self.assertEqual(got[2], [["calor.avisoES.many", {"n": "3"}], ["calor.avisoES.red", {"n": "1"}]])
        self.assertEqual(got[3], [["calor.aviso.noarchive", {}]])

    def test_sentences_pass_the_web_copy_rules(self):
        cases = [0, 0.3, 0.97, 1, 1.3, 2.4, 55.29, 230.4, 5805.7]
        got = run(f"out({json.dumps(cases)}.map((x) => ['es', 'en'].map((l) => [M.sentence(x, l), M.rateSentence(x, l)])));")
        for lang, strings in (("es", table("es")), ("en", table("en"))):
            k = 0 if lang == "es" else 1
            for x, row in zip(cases, got):
                count, rate = row[k]
                texts = [strings[f"calor.total.{count['key']}"], strings[f"calor.day.{count['key']}"]]
                if rate["key"] in ("one", "many"):
                    texts.append(strings[f"calor.rate.{rate['key']}"])
                for text in texts:
                    line = text.replace("{n}", count["n"] if "rate" not in text and "habitantes" not in text and "residents" not in text else rate["n"])
                    self.assertEqual(web_problems(line, lang), [], f"{x} {lang}: {line}")
            for key in ("calor.provisional", "calor.aviso.part", "calor.aviso.red-all", "calor.aviso.none",
                        "calor.aviso.noarchive", "calor.aviso.gap", "calor.lead"):
                self.assertEqual(web_problems(strings[key], lang), [], f"{key} {lang}")
        self.assertEqual(got[0][0][0]["key"], "zero")
        self.assertEqual(got[1][0][0]["key"], "under")  # «menos de una»
        self.assertEqual(got[1][0][1]["n"], "0,3")  # a rate under one keeps its decimal
        self.assertEqual(got[2][1][1]["n"], "almost one")
        self.assertEqual(got[4][0][0]["n"], "más de una")
        self.assertEqual(got[7][0][0]["n"], "unas 230")


@unittest.skipUnless(NODE and SPAIN_FILE.exists(), "node is not installed or calor.json is not built")
class PanelTest(unittest.TestCase):
    """The extension on Spain's data, with the warnings lens installed first (the calor lens follows it)."""

    def open(self, link: str, then: str = "", lang: str = "es"):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{lang}-ES', data: ['avisos', 'calor'] }} }}, null);
            globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
            globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
            globalThis.addEventListener ??= () => {{}};
            globalThis.removeEventListener ??= () => {{}};
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, invalidate() {{ app.invalidated = true; }}, cam: {{ scale: 1 }},
                                 loadData: async (n) => (loads.push(n), file(n)) }});
            (await import('./web/js/ext/avisos/index.js')).install(app);
            (await import('./web/js/ext/calor/index.js')).install(app);
            const settle = async () => {{ for (let i = 0; i < 6; i++) await tick(); }};
            await settle();
            const cellOf = (code) => w.raw.owner.findIndex((o) => o >= 0 && w.raw.states[o].fips === code);
            {then}
            await settle();
            const lens = app.state.lens;
            out({{ mode: app.mode, lens: lens?.id ?? null, dia: app.keys.get('calor_dia').get(), loads,
                   title: els.get('.lens-panel-head h2')?.textContent ?? null, spain: els.get('[data-spain]')?.textContent ?? null,
                   where: els.get('[data-where]')?.textContent ?? null, picked: els.get('[data-picked]')?.textContent ?? null,
                   pick: els.get('[data-pick]')?.value ?? null, dock: app.dockEl?.innerHTML ?? '',
                   summers: els.get('[data-summers]')?.innerHTML ?? '', exact: els.get('[data-exact]')?.innerHTML ?? '',
                   links: els.get('[data-links]')?.innerHTML ?? '', chart: els.get('[data-svg]')?.innerHTML ?? '',
                   painted: lens?.values?.filter((v) => v != null).length ?? 0, heading: lens?.heading ?? null,
                   domain: lens?.domain ?? null, invalidated: !!app.invalidated, refreshed: app.refreshed,
                   order: [...app.lensById.keys()].filter((id) => /^(avisos|calor)$/.test(id)),
                   tip: lens?.tip ? lens.tip(cellOf('08')) : null, ...(typeof extra === 'undefined' ? {{}} : extra) }});
        """, PANEL + PANEL_SPAIN)

    def test_a_link_opens_the_lens_on_its_day(self):
        doc = json.loads(SPAIN_FILE.read_text())
        got = self.open("#lens=calor&calor_dia=2022-07-19")
        self.assertEqual((got["mode"], got["lens"], got["dia"]), ("calor", "calor", "2022-07-19"))
        self.assertEqual(got["loads"], ["calor"])
        self.assertEqual(got["order"], ["avisos", "calor"])
        self.assertEqual(got["title"], "Muertes atribuidas al calor · verano de 2022")
        self.assertEqual(got["where"], "España, del 16 de mayo al 19 de julio de 2022")
        self.assertEqual(got["heading"], "Atribuidas al calor por 100.000 · del 16 de mayo al 19 de julio de 2022")
        self.assertGreater(got["painted"], 5000)
        self.assertFalse(got["invalidated"])  # a day repaints the lens, never the static map
        self.assertEqual(got["domain"], doc["domain"])
        self.assertIn("AEMET tenía aviso naranja o rojo por calor en 5 zonas.", got["picked"])
        self.assertTrue(got["spain"].startswith("El modelo MoMo atribuye al calor "))
        self.assertTrue(all(isinstance(x, str) and x for x in got["tip"]))
        self.assertEqual(got["summers"].count("data-year="), len(doc["summers"]))
        self.assertIn('aria-current="true"', got["summers"].split('data-year="2022"')[1].split("</li>")[0])
        self.assertIn("avisos_anio=2022&amp;fenomeno=calor", got["links"])
        self.assertIn(">España<", got["dock"])  # the picker opens with Spain

    def test_no_day_or_a_day_outside_the_summers_opens_the_last_day(self):
        doc = json.loads(SPAIN_FILE.read_text())
        for link in ("#lens=calor", "#lens=calor&calor_dia=2022-12-01", "#lens=calor&calor_dia=2010-07-01"):
            got = self.open(link)
            self.assertEqual(got["dia"], doc["dates"][-1], link)

    def test_a_map_click_charts_a_province_and_no_list_ranks_them(self):
        got = self.open("#lens=calor&calor_dia=2022-07-19", then="app.emit('mapclick', { cell: cellOf('08') });")
        self.assertEqual(got["pick"], "08")
        self.assertTrue(got["picked"].startswith("Barcelona, del 16 de mayo al 19 de julio de 2022."))
        self.assertIn("Barcelona, ese día", got["exact"])
        options = got["dock"].split("data-pick")[1].split("</select>")[0]
        names = [o.split(">")[1].split("<")[0] for o in options.split("<option")[1:]]
        self.assertEqual(names[0], "España")
        self.assertEqual(len(names), 53)
        self.assertNotIn("data-code=", got["dock"])  # no ranked province list anywhere (E706)

    def test_english(self):
        got = self.open("#lens=calor&calor_dia=2022-07-19", lang="en")
        self.assertEqual(got["title"], "Heat-attributed deaths · summer 2022")
        self.assertTrue(got["spain"].startswith("MoMo's model attributes "))
        self.assertIn("AEMET had an orange or red heat warning in 5 zones.", got["picked"])

    def test_the_warnings_panel_links_here_under_the_heat_chip(self):
        got = self.open("#lens=avisos&avisos_anio=2022&fenomeno=calor", then="globalThis.extra = { link: els.get('[data-calor]') };")
        self.assertEqual(got["mode"], "avisos")
        self.assertIn('href="#lens=calor&amp;calor_dia=2022-09-30"', got["link"]["innerHTML"])
        self.assertFalse(got["link"]["hidden"])
        got = self.open("#lens=avisos&avisos_anio=2022", then="globalThis.extra = { link: els.get('[data-calor]') };")
        self.assertEqual(got["link"]["innerHTML"], "")


if __name__ == "__main__":
    unittest.main()
