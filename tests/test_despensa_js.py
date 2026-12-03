"""The pantry's rules in the browser (web/js/ext/despensa/model.js) and its words (text.js), on a small despensa.json
like the one pipeline/build/spain_despensa.py writes; and the prosperity advisor's pantry section
(ext/advisors/views/prosperityPantry.js) on Spain's data with the real URL hash: what it leaves in the link and on the
map when the advisor closes. Run with node; skipped without it."""

import unittest

from test_lens_panel_js import NODE, run
from tests.js_app import app_script
from tests.js_app import run as run_app

DOC = """
const D = await import('./web/js/ext/despensa/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {
  years: [2022, 2023, 2024, 2025], year: 2025, default: 'pescado', communities: ['12', '13', '16'],
  names: { '12': 'Galicia', '13': 'Comunidad de Madrid', '16': 'País Vasco' },
  community_of: { '15': '12', '36': '12', '28': '13', '48': '16' },
  foods: [
    { id: 'pescado', unit: 'kg', unit_text: 'kg de pescado', domain: [13, 24], spain: [19.1, 18.6, 18.2, 17.92],
      values: { '12': [22, 21.5, 21, 20.4], '13': [18, 17.5, 17, 16.66], '16': [25, 24.5, 24, 23.89] } },
    { id: 'huevos', unit: 'u', unit_text: 'huevos', domain: [120, 180], spain: [140, 141, 142, 143.4],
      values: { '12': [150, 151, 152, 153], '13': [130, 131, 132, 133], '16': [160, 161, 162, 160] } },
  ],
};
// Provinces 0-3 (A Coruña, Madrid, Bizkaia, Ceuta); -1 is the sea.
const states = [{ fips: '15' }, { fips: '28' }, { fips: '48' }, { fips: '51' }];
const owner = Int32Array.from([0, 0, -1, 1, 2, 3]);
"""


def model(body: str):
    return run(DOC + body, "")


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_each_hex_takes_its_communitys_latest_figure(self):
        got = model("out(D.cellValues(doc, D.foodOf(doc, 'pescado'), owner, states));")
        self.assertEqual(got, [20.4, 20.4, None, 16.66, 23.89, None])

    def test_the_food_lens_follows_the_food(self):
        got = model("""
            const base = { id: 'despensa', ramp: ['#000'], unit: 'old', domain: [0, 1], national: 1, decimals: 1 };
            const l = D.foodLens(base, doc, D.foodOf(doc, 'huevos'), { owner, states, heading: 'Huevos' });
            out({ l, base });""")
        l = got["l"]
        self.assertEqual((l["id"], l["ramp"], l["unit"], l["heading"]), ("despensa", ["#000"], "huevos", "Huevos"))
        self.assertEqual(l["domain"], [120, 180])
        self.assertEqual((l["national"], l["national_basis"], l["decimals"]), (143, "source", 0))  # eggs: whole, like the rest
        self.assertEqual(l["values"], [153, 153, None, 133, 160, None])
        self.assertEqual(got["base"]["unit"], "old")  # the base is not touched

    def test_a_small_food_keeps_the_files_two_decimals(self):
        got = model("""
            const sidra = { id: 'sidra', unit: 'l', decimals: 2, unit_text: 'l de sidra', domain: [0, 2],
                            spain: [0.35, 0.33, 0.33, 0.354], values: { '12': [1, 1, 1, 0.87] } };
            const l = D.foodLens({}, doc, sidra, { owner, states, heading: 'Sidra' });
            out([l.decimals, l.national, D.decimalsOf(D.foodOf(doc, 'pescado'))]);""")
        self.assertEqual(got, [2, 0.35, 1])

    def test_the_tooltip_line_has_the_series_and_spain(self):
        got = model("out([D.tipLine(doc, D.foodOf(doc, 'pescado'), '16'), D.tipLine(doc, D.foodOf(doc, 'pescado'), '18')]);")
        self.assertEqual(got[0], {"value": 23.89, "series": [25, 24.5, 24, 23.89], "spain": 17.92,
                                  "first": 2022, "last": 2025})
        self.assertIsNone(got[1])

    def test_ranked_highest_first_ties_by_code(self):
        got = model("out([D.ranked(doc, D.foodOf(doc, 'pescado')), D.ranked(doc, D.foodOf(doc, 'huevos'))]);")
        self.assertEqual([r["code"] for r in got[0]], ["16", "12", "13"])
        self.assertEqual(got[0][0], {"code": "16", "value": 23.89})
        self.assertEqual([r["code"] for r in got[1]], ["16", "12", "13"])

    def test_a_link_names_a_food_or_the_default(self):
        got = model("out(['huevos', 'pescado', 'sidra', '', null, 7].map((v) => D.parseFood(v, doc)));")
        self.assertEqual(got, ["huevos", "pescado", "pescado", "pescado", "pescado", "pescado"])

    def test_the_provinces_of_a_community(self):
        got = model("out([D.statesOf(doc, '12', states), D.statesOf(doc, '18', states)]);")
        self.assertEqual(got, [[0], []])

    def test_the_sentence_figure_rounds_once(self):
        got = model("""
            const { approx, num } = await import('./web/js/approx.js');
            out([D.sayFigure(149.6, 'es', approx, num), D.sayFigure(6.04, 'es', approx, num),
                 D.sayFigure(1.46, 'es', approx, num), D.sayFigure(23.89, 'en', approx, num)]);""")
        self.assertEqual(got[1], "6")
        self.assertEqual(got[2], "1,5")
        self.assertTrue(got[0].startswith("unos "), got[0])
        self.assertIn("24", got[3])


    def text(self, body: str, lang: str = "es"):
        return model(f"""
            const {{ setCountry }} = await import('./web/js/app/country.js');
            setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{lang}' === 'es' ? 'es-ES' : 'en-IE' }} }}, null);
            const T = await import('./web/js/ext/despensa/text.js');
            {body}""")

    def test_a_community_takes_its_article_inside_a_sentence(self):
        body = "out(['16', '13', '12'].map((c) => T.placeName(doc, c)));"
        self.assertEqual(self.text(body), ["el País Vasco", "la Comunidad de Madrid", "Galicia"])
        self.assertEqual(self.text(body.replace("doc,", "{ names: { '16': 'Basque Country', '13': 'Community of "
                                                 "Madrid', '12': 'Galicia' } },"), "en"),
                         ["the Basque Country", "the Community of Madrid", "Galicia"])

    def test_the_tooltip_line_leaves_the_latest_figure_to_the_lens(self):
        got = self.text("out([T.tipText(doc, D.foodOf(doc, 'pescado'), '16'), T.tipText(doc, D.foodOf(doc, 'pescado'), '18')]);")
        self.assertEqual(got[0], "País Vasco · 2022–2025: 25,0 · 24,5 · 24,0 · 23,9 · España 17,9")
        self.assertIsNone(got[1])


# The advisor's view as advisors/index.js runs it: a ctx whose setLens remembers the viewer's lens and puts it back on
# close (unless the viewer picked another one), cleanups run last first, and the mode change's URL write. Elements are
# stand-ins that take any call; `slow` holds despensa.json back until `release()`.
ADVISOR = app_script("despensa", ["despensa"]) + """
const fake = () => new Proxy({ isConnected: true }, {
  get: (o, k) => (k in o ? o[k] : k === 'then' || typeof k === 'symbol' ? undefined : () => fake()),
  set: (o, k, v) => ((o[k] = v), true),
});
document.createElement = () => fake();
const { mountPantry } = await import('./web/js/ext/advisors/views/prosperityPantry.js');
const data = { levels: { states: { rows: [] } }, source: () => null };
let release = () => {};
const slow = () => new Promise((r) => { release = r; }).then(() => read('despensa'));
const load = async (hash) => { location.hash = hash; stack[at] = hash; url.applyCurrent(true); url.settle(); await settle(); };
function open({ wait = false } = {}) {
  const fns = [], el = fake();
  let saved = null;
  const ctx = { app, data, el, link: { hover() {}, base() {}, frame() {} }, cleanup: (fn) => fns.push(fn),
    setLens(ref) {
      if (!saved) {
        saved = { lens: app.state.lens, ours: new Set() };
        fns.push(() => { const c = app.state.lens; if (c !== saved.lens && (!c || saved.ours.has(c))) setLens(saved.lens); });
      }
      saved.ours.add(ref);
      setLens(ref);
    } };
  if (wait) app.loadData = slow;
  const mounted = mountPantry(ctx);
  return { mounted, close() { el.isConnected = false; fns.reverse().forEach((f) => f()); url.schedule(); } };
}
const now = () => ({ hash: location.hash, lens: app.state.lens?.id ?? null, heading: app.state.lens?.heading ?? null });
"""


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorSectionTest(unittest.TestCase):
    def test_closing_takes_the_food_out_of_the_link_and_a_new_visit_leaves_the_map_alone(self):
        got = run_app(ADVISOR + """
            await load('#lens=income&despensa=vino');
            const a = open(); await a.mounted; await settle();
            const during = now();
            a.close(); await settle();
            const after = now();
            const b = open(); await b.mounted; await settle();
            out({ during, after, again: now() });
        """)
        self.assertEqual(got["during"]["lens"], "despensa_hogares")
        self.assertIn("vino", got["during"]["heading"])
        self.assertIn("despensa=vino", got["during"]["hash"])
        self.assertEqual(got["after"]["lens"], "income")
        self.assertNotIn("despensa=", got["after"]["hash"])
        self.assertEqual(got["again"]["lens"], "income")
        self.assertNotIn("despensa=", got["again"]["hash"])

    def test_closing_while_the_file_loads_leaves_the_viewers_lens(self):
        got = run_app(ADVISOR + """
            await load('#lens=income&despensa=vino');
            const a = open({ wait: true });
            await settle();
            a.close();
            release(); await a.mounted; await settle();
            out(now());
        """)
        self.assertEqual(got["lens"], "income")
        self.assertNotIn("despensa=", got["hash"])


if __name__ == "__main__":
    unittest.main()
