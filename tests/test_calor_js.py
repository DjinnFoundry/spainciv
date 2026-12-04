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

    def test_a_rate_that_would_print_as_zero_is_under(self):
        # Spain on 2018-06-10: 0.06 deaths to date over 46.7 million is 0.0001 per 100,000, not «0,0»
        got = run("out([0.0001, 0.049, 0.05].map((x) => M.rateSentence(x, 'es')));")
        self.assertEqual(got, [{"key": "under", "n": ""}, {"key": "under", "n": ""}, {"key": "many", "n": "0,1"}])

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


def open_panel(link: str, then: str = "", lang: str = "es", doc: dict | None = None):
    """The extension on Spain's map, with the warnings lens installed first (the calor lens follows it); calor.json is
    `doc` when given, else Spain's built file."""
    return run_panel(f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{lang}-ES', data: ['avisos', 'calor'] }} }}, null);
        globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
        globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
        globalThis.addEventListener ??= () => {{}};
        globalThis.removeEventListener ??= () => {{}};
        const CALOR = {json.dumps(doc)};
        const app = spainApp({json.dumps(link)});
        const els = new Map(), loads = [];
        const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
        app.ui.dock = () => (app.dockEl = keep(fakeEl()));
        Object.assign(app, {{ requestDraw() {{}}, invalidate() {{ app.invalidated = true; }}, cam: {{ scale: 1 }},
                             loadData: async (n) => (loads.push(n), n === 'calor' && CALOR ? structuredClone(CALOR) : file(n)) }});
        (await import('./web/js/ext/avisos/index.js')).install(app);
        (await import('./web/js/ext/calor/index.js')).install(app);
        const settle = async () => {{ for (let i = 0; i < 6; i++) await tick(); }};
        await settle();
        const cellOf = (code) => w.raw.owner.findIndex((o) => o >= 0 && w.raw.states[o].fips === code);
        const dia = () => app.keys.get('calor_dia').get();
        {then}
        await settle();
        const lens = app.state.lens;
        out({{ mode: app.mode, lens: lens?.id ?? null, dia: dia(), loads,
               title: els.get('.lens-panel-head h2')?.textContent ?? null, spain: els.get('[data-spain]')?.textContent ?? null,
               where: els.get('[data-where]')?.textContent ?? null, picked: els.get('[data-picked]')?.textContent ?? null,
               pick: els.get('[data-pick]')?.value ?? null, dock: app.dockEl?.innerHTML ?? '',
               summers: els.get('[data-summers]')?.innerHTML ?? '', exact: els.get('[data-exact]')?.innerHTML ?? '',
               links: els.get('[data-links]')?.innerHTML ?? '', chart: els.get('[data-svg]')?.innerHTML ?? '',
               caption: els.get('[data-caption]')?.innerHTML ?? '',
               painted: lens?.values?.filter((v) => v != null).length ?? 0, heading: lens?.heading ?? null,
               domain: lens?.domain ?? null, invalidated: !!app.invalidated, refreshed: app.refreshed,
               order: [...app.lensById.keys()].filter((id) => /^(avisos|calor)$/.test(id)),
               tip: lens?.tip ? lens.tip(cellOf('08')) : null, ...(typeof extra === 'undefined' ? {{}} : extra) }});
    """, PANEL + PANEL_SPAIN)


def synthetic(**avisos) -> dict:
    """tests/test_calor.py's calor.json, in Spanish: the summer of 2017 (16 May to 30 September, AEMET's archive from
    1 June) and 16-20 May 2018 (the archive ends on the 19th); Madrid 0.5 deaths a day, Sevilla 0.25."""
    from pipeline.core import lang
    from test_calor import built

    doc = lang.split(built(), ("es", "en"))[0]
    doc["avisos"].update(avisos)
    return doc


@unittest.skipUnless(NODE, "node is not installed")
class InteractionTest(unittest.TestCase):
    """The panel's controls on a made-up calor.json, so they run without Spain's built file."""

    @classmethod
    def setUpClass(cls):
        cls.doc = synthetic()

    def open(self, link: str, then: str = "", **kw):
        return open_panel(link, then, doc=kw.pop("doc", self.doc), **kw)

    def test_the_last_day_is_not_written_in_the_link(self):
        self.assertIsNone(self.open("#lens=calor")["dia"])
        got = self.open("#lens=calor&calor_dia=2017-07-19")
        self.assertEqual(got["dia"], "2017-07-19")
        self.assertIsNone(self.open("#lens=calor&calor_dia=2018-05-20")["dia"])

    def test_play_from_the_summers_last_day_starts_on_its_first_and_stops_at_its_end(self):
        wait = "await new Promise((r) => setTimeout(r, 2000)); await settle();"
        got = self.open("#lens=calor", then=f"""
            els.get('[data-play]').onclick(); await tick();
            globalThis.extra = {{ first: dia() }};
            {wait}
            Object.assign(extra, {{ end: dia(), pressed: els.get('[data-play]').attrs['aria-pressed'] }});""")
        self.assertEqual(got["first"], "2018-05-16")
        self.assertIsNone(got["end"])  # the last day of the data
        self.assertEqual(got["pressed"], "false")
        got = self.open("#lens=calor&calor_dia=2017-09-27", then=f"""
            els.get('[data-play]').onclick();
            {wait}
            globalThis.extra = {{ pressed: els.get('[data-play]').attrs['aria-pressed'] }};""")
        self.assertEqual(got["dia"], "2017-09-30")  # the summer's end, not the next summer
        self.assertEqual(got["pressed"], "false")

    def test_a_summer_bar_keeps_the_day_of_the_summer_clamped_to_its_last(self):
        click = "els.get('[data-summers]').onclick({ target: { closest: () => ({ dataset: { year: '%s' } }) } }); await settle();"
        got = self.open("#lens=calor&calor_dia=2017-07-19", then=f"""
            {click % 2018} globalThis.extra = {{ to2018: dia(), title: els.get('.lens-panel-head h2').textContent }};
            {click % 2017}""")
        self.assertIsNone(got["to2018"])  # day 65 of 2017 is past 2018's five days: its last, the data's last
        self.assertEqual(got["title"], "Muertes atribuidas al calor · verano de 2018")
        self.assertEqual(got["dia"], "2017-05-20")  # from 2018's fifth day, 2017's fifth

    def test_a_click_on_the_chart_picks_its_day(self):
        click = ("els.get('[data-svg]').getBoundingClientRect = () => ({ left: 0, width: 328 });"
                 " els.get('[data-svg]').onclick({ clientX: %s }); await settle(); extra.push(dia());")
        got = self.open("#lens=calor&calor_dia=2017-07-19",
                        then="globalThis.extra = [];" + "".join(click % x for x in (176, 0, 400, 30)))
        self.assertEqual(got["0"], "2017-07-24")  # the middle of 138 days
        self.assertEqual(got["1"], "2017-05-16")  # left of the axis: the summer's first
        self.assertEqual(got["2"], "2017-09-30")  # right of it: the last
        self.assertEqual(got["3"], "2017-05-16")

    def test_the_chart_strip_when_the_archive_starts_partway_or_is_missing(self):
        got = self.open("#lens=calor&calor_dia=2017-07-19")
        self.assertIn("sin archivo de avisos", got["caption"])  # 16-31 May 2017 are before the archive
        self.assertEqual(got["chart"].count("rgba(201,164,92,.12)"), 16)
        got = self.open("#lens=calor&calor_dia=2017-07-19", doc=synthetic(first="2019-01-01", last="2019-12-31"))
        self.assertIn("AEMET no tiene archivo de avisos de este verano.", got["caption"])
        self.assertNotIn("aviso naranja", got["caption"])

    def test_the_tooltip_names_the_province(self):
        got = self.open("#lens=calor&calor_dia=2017-07-19")
        self.assertEqual(got["tip"][0], "Provincia de Barcelona, del 16 de mayo al 19 de julio de 2017:")
        self.assertEqual(got["tip"][1], "El modelo MoMo no atribuye al calor ninguna muerte.")
        got = self.open("#lens=calor&calor_dia=2017-07-19", lang="en")
        self.assertEqual(got["tip"][0], "Barcelona province, from 16 May to 19 July 2017:")

    def test_the_outside_figure_of_the_data_year_says_to_when(self):
        self.assertIn("España, resto de 2018 fuera del verano, hasta el 20 de mayo de 2018", self.open("#lens=calor")["exact"])
        exact = self.open("#lens=calor&calor_dia=2017-07-19")["exact"]
        self.assertIn("España, resto de 2017 fuera del verano<", exact)

    def test_the_caveat_scrolls_below_the_sticky_controls(self):
        dock = self.open("#lens=calor")["dock"]
        self.assertLess(dock.index("</div>"), dock.index("cv-caveat"))  # out of .wk-top


@unittest.skipUnless(NODE and SPAIN_FILE.exists(), "node is not installed or calor.json is not built")
class PanelTest(unittest.TestCase):
    """The extension on Spain's built calor.json (a local preview while MoMo's licence is undecided, DECISIONS F298)."""

    open = staticmethod(open_panel)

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
        year = doc["dates"][-1][:4]
        for link in ("#lens=calor", "#lens=calor&calor_dia=2022-12-01", "#lens=calor&calor_dia=2010-07-01"):
            got = self.open(link)
            self.assertIsNone(got["dia"], link)  # the default day is not written
            self.assertEqual(got["title"], f"Muertes atribuidas al calor · verano de {year}", link)

    def test_a_tiny_rate_is_not_printed_as_zero(self):
        got = self.open("#lens=calor&calor_dia=2018-06-10")
        self.assertNotIn("0,0 por cada", got["picked"])
        self.assertNotIn("Son ", got["picked"])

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
