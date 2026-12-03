"""The water scarcity lens in the browser: the rules (web/js/ext/escasez/model.js) on a made-up file, and the extension
(web/js/ext/escasez/index.js) installed on Spain's data: the panel, the month in the URL, the tooltip, the steps, and
a month change that only swaps the values and refreshes the lens (A18, A26). Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
ESCASEZ = ROOT / "sites/es/data/escasez.json"

# Three months, three units: A on hexes 1-2, a split unit B on hex 4, C on no hex. Hex 0 is in Cataluña (province 08)
# and no polygon touches it; hex 3 is null by the half-the-land rule. August is under the 2018 plans.
DOC = {
    "months": ["2026-08", "2026-09", "2026-10"], "plans": ["2018", "2026", "2026"],
    "districts": {"ES010": "Miño-Sil", "ES020": "Duero"},
    "categories": [{"id": c, "name": c.title(), "color": "#000"} for c in ("normalidad", "prealerta", "alerta", "emergencia")],
    "units": [
        {"code": "ES010_06", "names": {"2018": "Limia vieja", "2026": "Limia"}, "district": "ES010", "scenario": "233",
         "index": [300, 241, 200]},
        {"code": "ES020_03", "names": {"2018": "Órbigo"}, "district": "ES020", "scenario": "123", "index": [500, None, None],
         "parts": [{"code": "ES020_0301", "name": "Tuerto", "from": "2026-09", "scenario": "-23", "index": [None, 157, 90]},
                   {"code": "ES020_0302", "name": "Órbigo", "from": "2026-09", "scenario": "-01", "index": [None, 735, 480]}]},
        {"code": "ES010_01", "names": {"2026": "Miño Alto"}, "district": "ES010", "scenario": "0-2", "index": [900, None, 400]},
    ],
    "cell_unit": [[1, 2, 0], [4, 1, 1]], "outside": [[0, 1]],
    "excluded": [{"id": "cataluna", "name": "Cataluña", "agency": "ACA", "url": "x", "provinces": ["08", "17"]}],
}

MODEL = f"""
const M = await import('./web/js/ext/escasez/model.js');
const S = await import('./web/js/ext/trabajo/series.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {json.dumps(DOC)};
const unitOf = M.unitIndex(doc, 6);
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", MODEL + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_values_swap_month_by_month(self):
        got = run("out([[...unitOf], M.values(doc, unitOf, 0), M.values(doc, unitOf, 2)]);")
        self.assertEqual(got, [[-1, 0, 0, -1, 1, -1], [None, 2, 2, None, 1, None], [None, 3, 3, None, 3, None]])

    def test_consecutive_months(self):
        got = run("out([M.streak('233', 2), M.streak('233', 0), M.streak('0-2', 1), M.streak('0-2', 2), M.streak('2222', 3), "
                  "M.streak('1222', 3)].map((r) => [r.n, r.atLeast]));")
        # a run back to the series' start or to a gap may be longer: "at least"
        self.assertEqual(got, [[2, False], [1, True], [0, False], [1, True], [4, True], [3, False]])

    def test_counts_take_split_parts_from_their_first_month(self):
        got = run("out([M.tally(doc, 0), M.tally(doc, 2), M.worst(doc, 2).map((r) => [r.name, r.scenario, r.months])]);")
        self.assertEqual(got[0], [1, 1, 1, 0])  # Miño Alto Normalidad, Órbigo whole Prealerta, Limia Alerta
        self.assertEqual(got[1], [0, 1, 1, 2])  # Tuerto E, Órbigo part Prealerta
        self.assertEqual(got[2], [["Limia", 3, 2], ["Tuerto", 3, 1], ["Miño Alto", 2, 1]])

    def test_a_month_takes_the_name_its_plan_printed(self):
        got = run("out([M.nameAt(doc, doc.units[0], 0), M.nameAt(doc, doc.units[0], 2), M.nameAt(doc, doc.units[1], 2), "
                  "M.tip(doc, 0, 0).name, M.rows(doc, 0).map((r) => r.name)]);")
        self.assertEqual(got, ["Limia vieja", "Limia", "Órbigo", "Limia vieja", ["Limia vieja", "Órbigo", "Miño Alto"]])

    def test_shares_of_the_mapped_land(self):
        got = run("out([M.shares(doc, unitOf, 0), M.shares(doc, unitOf, 2)]);")
        self.assertEqual(got[0], [0, 1 / 3, 2 / 3, 0])
        self.assertEqual(got[1], [0, 0, 0, 1])

    def test_tooltip_lines_and_null_areas(self):
        got = run("const parts = (k) => M.tip(doc, 1, k).parts.map((p) => [p.name, p.scenario, p.months, p.atLeast]); "
                  "out([M.tip(doc, 0, 2), [parts(2), parts(1)], M.tip(doc, 2, 1).scenario, M.excludedFor(doc, '08')?.agency, M.excludedFor(doc, '28'), [...M.outsideMask(doc, 6)]]);")
        self.assertEqual(got[0], {"name": "Limia", "district": "Miño-Sil", "scenario": 3, "index": 0.2, "months": 2,
                                  "atLeast": False, "parts": []})
        # the worst part first; in a part's first month its run is "at least" one month
        self.assertEqual(got[1], [[["Tuerto", 3, 1, False], ["Órbigo", 1, 1, False]],
                                  [["Tuerto", 2, 1, True], ["Órbigo", 0, 1, True]]])
        self.assertEqual(got[2:5], [None, "ACA", None])
        self.assertEqual(got[5], [1, 0, 0, 0, 0, 0])

    def test_month_parse_and_steps(self):
        got = run("""out([S.parsePeriod('2026-09', doc.months), S.parsePeriod('2019-01', doc.months), S.parsePeriod('x', doc.months),
                          S.stepMonth(0, -1, 3), S.stepYear(1, 1, 3)]);""")
        self.assertEqual(got, [1, 2, 2, 0, 2])


@unittest.skipUnless(NODE and ESCASEZ.exists(), "node is not installed or escasez.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['embalses', 'escasez'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            const order = [];
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), file(n)),
                                  addLens(l, o) {{ app.lensById.set(l.id, l); order.push([l.id, o?.after ?? null]); }} }});
            (await import('./web/js/ext/embalses/index.js')).install(app);
            (await import('./web/js/ext/escasez/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, key: app.keys.get('escasez_mes').get(), loads, order,
                   refreshed: app.refreshed, painted: lens()?.values?.filter((v) => v != null).length ?? null,
                   now: els.get('[data-now]')?.textContent ?? null, title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_follows_the_reservoirs_and_opens_on_the_latest_month(self):
        doc = json.loads(ESCASEZ.read_text())
        got = self.open("#lens=escasez")
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["key"]), ("escasez", "escasez", ["escasez"], None))
        self.assertIn(["escasez", "embalses"], got["order"])
        last = len(doc["months"]) - 1  # a unit without a scenario in the last month (Trasvase ATS since 2026-06) paints none
        self.assertEqual(got["painted"], sum(n for _, n, u in doc["cell_unit"] if doc["units"][u]["scenario"][last] != "-"))
        self.assertEqual(got["now"], "En las cuencas intercomunitarias, 8 unidades en emergencia. 13 unidades en alerta.")
        self.assertIn("octubre de 2026", got["title"])

    def test_a_link_to_a_month(self):
        got = self.open("#lens=escasez&escasez_mes=2022-08")
        self.assertEqual(got["key"], "2022-08")
        self.assertIn("agosto de 2022", got["title"])

    def test_a_month_change_only_swaps_values_and_refreshes(self):
        got = self.open("#lens=escasez", """
            const before = app.refreshed, values = lens().values, layers = app.layers.size;
            app.dockEl.querySelectorAll('[data-step]')[0].onclick();
            var res = [app.refreshed - before, lens().values !== values, app.layers.size - layers];""")
        self.assertEqual(got["res"], [1, True, 0])
        self.assertEqual(got["key"], "2026-09")

    def test_the_tooltip_names_unit_and_agency(self):
        doc = json.loads(ESCASEZ.read_text())
        limia = next(k for k, u in enumerate(doc["units"]) if u["names"].get("2026") == "Limia")
        cell = next(s for s, _, u in doc["cell_unit"] if u == limia)
        outside = [c for s, n in doc["outside"] for c in range(s, s + n)]
        got = self.open("#lens=escasez", f"""
            const owner = app.w.raw.owner, states = app.w.raw.states, outside = new Set({json.dumps(outside)});
            const bcn = owner.findIndex((o, i) => o >= 0 && states[o].fips === '08' && outside.has(i));
            // a land hex the polygons touch but cover less than half of: no agency, and it says so
            const edge = owner.findIndex((o, i) => o >= 0 && lens().values[i] == null && !outside.has(i) && lens().tip(i) != null
                                         && !/\\(/.test(lens().tip(i)));
            // Ciudad Real (hex 12622): Vicario, by the plurality rule, not «no data»
            var res = [lens().tip({cell}), lens().tip(bcn), edge >= 0 ? lens().tip(edge) : 'none', lens().tip(12622),
                       lens().tip(owner.findIndex((o) => o < 0))];""")
        self.assertIn("Limia (Miño-Sil)", got["res"][0])
        self.assertIn("Emergencia", got["res"][0])
        self.assertIn("índice de escasez", got["res"][0])
        self.assertIn("Cuencas internas de Cataluña: plan propio (Agència Catalana de l'Aigua)", got["res"][1])
        self.assertEqual(got["res"][2], "Las unidades del informe estatal cubren menos de la mitad de este hexágono")
        self.assertTrue(got["res"][3].startswith("Vicario (Guadiana)"), got["res"][3])
        self.assertIsNone(got["res"][4])  # the sea says nothing


if __name__ == "__main__":
    unittest.main()
