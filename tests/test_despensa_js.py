"""The pantry's rules in the browser (web/js/ext/despensa/model.js), on a small despensa.json like the one
pipeline/build/spain_despensa.py writes. Run with node; skipped without it."""

import unittest

from test_lens_panel_js import NODE, run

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


if __name__ == "__main__":
    unittest.main()
