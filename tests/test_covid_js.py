"""COVID-19 by province in the browser: the series rules (web/js/ext/covid/series.js) on made-up provinces and on
Spain's covid.json, pinned against the builder (pipeline/build/spain_covid.py), and the panel (web/js/ext/covid) on the
stub app of tests/test_lens_panel_js.py, opened from links next to the reservoirs, which share the `semana` key. Run
with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build import spain_covid as B
from pipeline.core.paths import ROOT
from test_lens_panel_js import PLAY_AT_FOUR, PRELUDE as PANEL, SPAIN as PANEL_SPAIN, run as run_panel

NODE = shutil.which("node")
DOC = json.loads((ROOT / "sites/es/data/covid.json").read_text())

PRELUDE = """
import { readFileSync } from 'node:fs';
const S = await import('./web/js/ext/covid/series.js');
const spain = JSON.parse(readFileSync('sites/es/data/covid.json', 'utf8'));
const out = (x) => console.log(JSON.stringify(x));
// Two provinces, three weeks across New Year, cases reported for the first two.
const doc = {
  weeks: ['2020-12-21', '2020-12-28', '2021-01-04'], cases_until: 1,
  pop: { 2020: { '01': 1000, '02': 2000, ES: 3000 }, 2021: { '01': 500, '02': 2000, ES: 2500 } },
  provinces: { '01': { cases: [1, 2, null], hosp: [0, 1, 5], deaths: [0, 0, 1] },
               '02': { cases: [10, 4, null], hosp: [2, 1, 3], deaths: [1, 0, 0] } },
  unknown: { cases: [3, 0, null], hosp: [0, 1, 0], deaths: [0, 0, 0] },
};
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class SeriesTest(unittest.TestCase):
    def test_counts_and_rates_use_the_weeks_padron(self):
        got = run("out([S.figure(doc, 'hosp', 1, '01'), S.figure(doc, 'hosp', 2, '01'), S.figure(doc, 'cases', 0),"
                  " S.figure(doc, 'cases', 2), S.figure(doc, 'cases', 2, '02'), S.weekEnd(doc, 1), S.yearOf(doc, 2)]);")
        self.assertEqual(got[0], {"count": 1, "rate": 100})  # 1 of 1,000 people (2020)
        self.assertEqual(got[1], {"count": 5, "rate": 1000})  # 5 of 500 (2021)
        self.assertEqual(got[2], {"count": 14, "rate": 14 / 3000 * 1e5})  # Spain = provinces + no province
        self.assertEqual(got[3:5], [{"count": None, "rate": None}] * 2)
        self.assertEqual(got[5:], ["2021-01-03", "2021"])

    def test_the_14_day_indicator(self):
        got = run("out([S.incidence14(doc, 0), S.incidence14(doc, 1), S.incidence14(doc, 1, '02'), S.incidence14(doc, 2)]);")
        self.assertEqual(got[0], None)  # the week before the first is not in the series
        self.assertAlmostEqual(got[1], (14 + 6) / 3000 * 1e5)
        self.assertAlmostEqual(got[2], 14 / 2000 * 1e5)
        self.assertIsNone(got[3])

    def test_peak_ranking_and_hex_values(self):
        got = run("""
            const cells = S.cellIndex(6, (i) => [null, '01', '02', '02', '99', '01'][i], ['01', '02']);
            out([S.peak(doc, 'hosp'), S.peak(doc, 'cases'), S.ranking(doc, 'hosp', 2), S.ranking(doc, 'deaths', 1),
                 [...cells], S.hexValues(doc, 'hosp', 2, cells, ['01', '02']), S.hexValues(doc, 'cases', 2, cells, ['01', '02'])]);""")
        self.assertEqual(got[:2], [2, 0])
        self.assertEqual(got[2], ["01", "02"])  # 1,000 against 150 per 100,000
        self.assertEqual(got[3], ["01", "02"])  # a tie: code order
        self.assertEqual(got[4], [-1, 0, 1, 1, -1, 0])
        self.assertEqual(got[5], [None, 1000, 150, 150, None, 1000])
        self.assertEqual(got[6], [None] * 6)

    def test_spain_matches_the_builder(self):
        got = run("""
            const k = spain.weeks.indexOf('2022-01-10');
            out({ peaks: S.MEASURES.map((m) => spain.weeks[S.peak(spain, m)]), nat: S.MEASURES.map((m) => spain.weeks.map((_, i) => S.count(spain, m, i))),
                  ia: S.incidence14(spain, k), top: S.ranking(spain, 'deaths', spain.weeks.indexOf('2020-03-30')).slice(0, 2),
                  soria: S.figure(spain, 'deaths', spain.weeks.indexOf('2020-03-30'), '42') });""")
        self.assertEqual(got["peaks"], ["2022-01-10", "2020-03-23", "2020-03-30"])
        self.assertEqual(got["nat"], [B.national(DOC, m) for m in B.MEASURES])
        self.assertAlmostEqual(got["ia"], B.incidence_14(DOC, DOC["pop"], DOC["weeks"].index("2022-01-10")))
        self.assertEqual(got["top"][0], "40")  # Segovia, the highest province-week of deaths
        self.assertEqual(got["soria"]["count"], DOC["provinces"]["42"]["deaths"][DOC["weeks"].index("2020-03-30")])


@unittest.skipUnless(NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    """The extension on Spain's data, with the reservoirs installed first (they share `semana`)."""

    def open(self, link: str, then: str = "", lang: str = "es"):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{lang}-ES', data: ['embalses', 'covid'] }} }}, null);
            globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
            globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
            globalThis.addEventListener ??= () => {{}};
            globalThis.removeEventListener ??= () => {{}};
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ registerStaticLayer() {{}}, requestDraw() {{}}, invalidate() {{ app.invalidated = true; }}, cam: {{ scale: 1 }},
                                 loadData: async (n) => (loads.push(n), file(n)) }});
            (await import('./web/js/ext/embalses/index.js')).install(app);
            (await import('./web/js/ext/covid/index.js')).install(app);
            const pendingLabel = app.lensById.get('covid_casos').null_label ?? null; // nothing is loaded yet
            const settle = async () => {{ for (let i = 0; i < 6; i++) await tick(); }};
            await settle();
            {then}
            await settle();
            const lens = app.state.lens;
            out({{ mode: app.mode, lens: lens?.id ?? null, semana: app.keys.get('semana').get(), loads,
                   title: els.get('.lens-panel-head h2')?.textContent ?? null, rate: els.get('[data-rate]')?.textContent ?? null,
                   count: els.get('[data-count]')?.textContent ?? null, ia: els.get('[data-ia]')?.textContent ?? null,
                   unknown: els.get('[data-unknown]')?.textContent ?? null, list: els.get('[data-provinces]')?.innerHTML ?? '',
                   painted: lens?.values?.filter((v) => v != null).length ?? 0, nullLabel: lens?.null_label ?? null,
                   heading: lens?.heading ?? null, domain: lens?.domain ?? null, invalidated: !!app.invalidated,
                   order: [...app.lensById.keys()].filter((id) => /^(embalses|covid_)/.test(id)),
                   tip: lens?.tip ? lens.tip(w.raw.owner.findIndex((o) => o >= 0 && w.raw.states[o].fips === '42')) : null,
                   notes: els.get('[data-notes]')?.innerHTML ?? '', dock: app.dockEl?.innerHTML ?? '',
                   peakLabel: els.get('[data-jump="peak"]')?.textContent ?? null, playTitle: els.get('[data-play]')?.title ?? null,
                   desc: lens?.description ?? null, dateNote: els.get('[data-date-note]')?.textContent ?? null, pendingLabel, ...(typeof extra === 'undefined' ? {{}} : extra) }});
        """, PANEL + PANEL_SPAIN)

    def test_a_link_opens_the_lens_on_its_week(self):
        got = self.open("#lens=covid_def&semana=2020-03-30")
        self.assertEqual((got["mode"], got["lens"], got["semana"]), ("covid", "covid_def", "2020-03-30"))
        self.assertEqual(got["loads"], ["covid"])
        self.assertEqual(got["title"], "COVID-19 · semana del 30 de marzo al 5 de abril de 2020")
        self.assertEqual(got["count"], "5841 defunciones notificadas")  # es-ES groups from five digits
        self.assertGreater(got["painted"], 5000)
        self.assertFalse(got["invalidated"])  # a week repaints the lens, never the static map
        self.assertEqual(got["domain"], [0.1, 100])
        self.assertEqual(got["order"], ["embalses", "covid_casos", "covid_hosp", "covid_def"])
        soria = DOC["provinces"]["42"]["deaths"][DOC["weeks"].index("2020-03-30")]
        self.assertEqual(got["tip"], [f"{soria} defunciones notificadas"])
        self.assertEqual(got["heading"], "Defunciones por 100.000 · semana del 30 de marzo al 5 de abril de 2020")
        self.assertTrue(got["list"].index('data-code="40"') < got["list"].index('data-code="28"'))  # Segovia above Madrid
        self.assertEqual(got["list"].count("data-code="), 52)

    def test_a_day_inside_a_week_and_no_week(self):
        got = self.open("#lens=covid_hosp&semana=2020-03-26")
        self.assertEqual(got["semana"], "2020-03-23")
        got = self.open("#lens=covid_casos")  # the national peak of the lens opened
        self.assertEqual(got["semana"], "2022-01-10")
        self.assertTrue(got["ia"].startswith("Incidencia acumulada a 14 días"))
        self.assertTrue(got["ia"].endswith(": 3894,9 por 100.000"))
        self.assertIn("14 días: ", got["tip"][1])

    def test_invalid_weeks_are_ignored(self):
        for link in ("#lens=covid_hosp&semana=2023-07-04", "#lens=covid_hosp&semana=2019-12-30", "#lens=covid_hosp&semana=nada"):
            with self.subTest(link):
                got = self.open(link)
                self.assertEqual((got["mode"], got["semana"]), ("covid", "2020-03-23"))  # the peak of admissions

    def test_cases_after_march_2022_are_null_with_their_label(self):
        got = self.open("#lens=covid_casos&semana=2022-05-02")
        self.assertEqual((got["semana"], got["painted"], got["rate"]), ("2022-05-02", 0, "–"))
        self.assertEqual(got["nullLabel"], "Desde el 28 de marzo de 2022 solo se notifican los casos de 60 años o más")
        self.assertIsNone(got["tip"])
        self.assertNotIn("data-code=", got["list"])  # one line saying why, not 52 empty rows
        self.assertIn("60 años o más", got["list"])

    def test_the_reservoirs_keep_semana_and_the_week_survives_a_lens_switch(self):
        got = self.open("#lens=embalses&semana=1995-11-07")
        self.assertEqual((got["mode"], got["lens"], got["semana"]), ("embalses", "embalses", "1995-11-07"))
        self.assertNotIn("covid", got["loads"])
        got = self.open("#lens=covid_def&semana=2021-01-25", then="app.setLens(app.lensById.get('covid_hosp'));")
        self.assertEqual((got["mode"], got["lens"], got["semana"]), ("covid", "covid_hosp", "2021-01-25"))
        self.assertIn("hospitalizaciones", got["count"])

    def test_the_null_label_waits_for_the_data(self):
        got = self.open("#lens=covid_casos&semana=2022-05-02")
        self.assertIsNone(got["pendingLabel"])  # while covid.json loads, every value is null for another reason
        self.assertIn("60 años o más", got["nullLabel"])
        self.assertEqual(got["count"], "Casos de todas las edades no notificados desde el 28 de marzo de 2022")

    def test_early_2020_and_dating_notes(self):
        got = self.open("#lens=covid_hosp&semana=2020-01-06")
        self.assertIn("puede ser anterior al diagnóstico", got["desc"])
        self.assertIn("Las semanas de enero de 2020 ya tienen registros", got["notes"])
        self.assertIn("el primero, el 31 de enero de 2020", got["notes"])
        self.assertNotIn("fechas de reserva", got["notes"])
        self.assertNotIn("Padrón de 2022", got["notes"])
        self.assertIn('data-jump="first" title="Las semanas de enero de 2020', got["dock"])
        self.assertIn("Una hospitalización es un caso notificado que ingresó en un hospital", got["dateNote"])

    def test_one_peak_button_follows_the_measure_and_cases_end_in_march_2022(self):
        got = self.open("#lens=covid_casos&semana=2020-03-23", then="""
            const jump = (j) => app.dockEl.querySelectorAll('[data-jump]').find((b) => b.dataset.jump === j);
            const before = app.dockEl.querySelectorAll('[data-jump]').map((b) => b.dataset.jump);
            jump('last').onclick();
            await settle();
            const last = app.keys.get('semana').get();
            app.setLens(app.lensById.get('covid_def'));
            await settle();
            jump('peak').onclick();
            var extra = { before, last };""")
        self.assertEqual(got["before"], ["peak", "first", "last"])
        self.assertEqual(got["last"], "2022-03-21")  # cases_until, not 2023-06-26
        self.assertEqual((got["lens"], got["semana"], got["peakLabel"]), ("covid_def", "2020-03-30", "Pico de defunciones"))
        self.assertIn("26 de junio de 2023", got["playTitle"])

    def test_legend_ticks_are_whole_from_ten(self):
        got = run_panel("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['covid'] } }, null);
            const { formatLensTick } = await import('./web/js/ui/lenses.js');
            const app = spainApp('');
            Object.assign(app, { registerStaticLayer() {}, requestDraw() {}, invalidate() {}, cam: { scale: 1 } });
            (await import('./web/js/ext/covid/index.js')).install(app);
            const doc = file('covid');
            const ticks = (id, m) => [0, 0.5, 1].map((p, k) => formatLensTick({ ...app.lensById.get(id), domain: doc.domains[m] }, p, [0, 2, 4][k]));
            out([ticks('covid_casos', 'cases'), ticks('covid_hosp', 'hosp'), ticks('covid_def', 'deaths')]);
        """, PANEL + PANEL_SPAIN)
        self.assertEqual(got, [["≤ 5,0", "158", "≥ 5000"], ["≤ 0,2", "6,3", "≥ 200"], ["≤ 0,1", "3,2", "≥ 100"]])

    def test_four_times_faster_keeps_playing_and_waits_a_quarter(self):
        got = self.open("#lens=covid_def&semana=2020-03-02", then=PLAY_AT_FOUR + "var extra = { played };")["played"]
        self.assertEqual(got["before"], [400])  # PLAY_MS at ×1
        self.assertEqual(got["after"], [100])  # the first wait after the click is the one re-armed with the time left
        self.assertEqual((got["speed"], got["playing"]), (4, "true"))
        self.assertEqual(got["values"], ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23", "2020-03-30", "2020-04-06"])

    def test_english(self):
        got = self.open("#lens=covid_def&semana=2020-12-28", lang="en")
        self.assertEqual(got["title"], "COVID-19 · week from 28 December 2020 to 3 January 2021")
        self.assertTrue(got["count"].endswith("reported deaths"))


if __name__ == "__main__":
    unittest.main()
