"""«Paraguas sí o no» in the browser (web/js/ext/paraguas): one day in how many and its decimals, the verdict step and
the stations by hex (model.js), and the tooltip lines the extension sets on the lens. Run with node; skipped without it."""

import json
import unittest

from test_lens_panel_js import NODE, run

PRELUDE = """
const M = await import('./web/js/ext/paraguas/model.js');
const out = (x) => console.log(JSON.stringify(x));
const CATS = [{ min: 0, answer: 'Ni lo saques' }, { min: 40, answer: 'No' }, { min: 60, answer: 'Según el día' },
  { min: 90, answer: 'Sí' }, { min: 130, answer: 'No salgas sin él' }];
"""


ANSWERS = {"es": ["Ni lo saques", "No", "Según el día", "Sí", "No salgas sin él"],
           "en": ["Leave it at home", "No", "Depends on the day", "Yes", "Don't go out without it"]}


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_one_day_in_how_many(self):
        got = model("out([M.every(365.25, 365.25), M.every(128, 365.25), M.every(0, 365.25), M.every(null, 365.25), "
                    "M.every(NaN, 365.25), M.every(128, undefined)]);")
        self.assertEqual(got[0], 1)
        self.assertAlmostEqual(got[1], 2.853515625)
        self.assertEqual(got[2:], [None, None, None, None])

    def test_a_decimal_only_below_three_and_never_a_trailing_zero(self):
        # 365.25 ÷ 154 = 2.37, ÷ 187 = 1.95 (→ 2.0), ÷ 120 = 3.04, ÷ 65 = 5.6
        got = model("out([154, 187, 120, 65, 10].map((d) => M.everyDigits(M.every(d, 365.25))));")
        self.assertEqual(got, [1, 0, 0, 0, 0])

    def test_the_verdict_is_the_last_step_reached(self):
        got = model("out([0, 39, 40, 59.1, 60, 89, 90, 129, 130, 187, null, NaN].map((d) => M.verdict(d, CATS)?.answer ?? null)"
                    ".concat(M.verdict(100, undefined)));")
        self.assertEqual(got, ["Ni lo saques", "Ni lo saques", "No", "No", "Según el día", "Según el día", "Sí", "Sí",
                               "No salgas sin él", "No salgas sin él", None, None, None])

    def test_stations_by_hex(self):
        got = model("""const by = M.stationIndex([{ cell: 5, name: 'A' }, { cell: 9, name: 'B' }, { cell: 5, name: 'C' }]);
            out({ five: by.get(5).map((s) => s.name), nine: by.get(9).length, none: by.get(1) ?? null, empty: M.stationIndex(undefined).size });""")
        self.assertEqual(got, {"five": ["A", "C"], "nine": 1, "none": None, "empty": 0})

    def tips(self, lang):
        return run(f"""
            const {{ setCountry }} = await import('./web/js/app/country.js');
            const {{ install }} = await import('./web/js/ext/paraguas/index.js');
            const out = (x) => console.log(JSON.stringify(x));
            setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{'es-ES' if lang == 'es' else 'en-GB'}', data: [] }} }}, null);
            const answers = {json.dumps(ANSWERS[lang])};
            const days = [128, null, 40, 65, 187];
            const categories = [0, 40, 60, 90, 130].map((min, k) => ({{ min, answer: answers[k] }}));
            const lens = {{ days, values: days.map((d) => d == null ? null : categories.findLastIndex((c) => d >= c.min)),
              year_days: 365.25, categories,
              stations: [{{ cell: 0, name: 'A Coruña', days: 127.3 }}, {{ cell: 3, name: 'Madrid, Retiro', days: 59.1 }}] }};
            install({{ lensById: new Map([['paraguas', lens]]) }});
            install({{ lensById: new Map() }});  // a map without the lens (the US): nothing to do, nothing thrown
            out({{ wet: lens.tip(0), blank: lens.tip(1), dry: lens.tip(2), retiro: lens.tip(3), wettest: lens.tip(4) }});""", "")

    def test_the_extension_sets_the_tooltip_lines(self):
        # the verdict with its cut is the lens's own value line (a category); the extension adds the days
        got = self.tips("es")
        self.assertEqual(got["wet"], ["128 días al año con 1 mm o más · uno de cada 2,9 días",
                                      "Estación A Coruña (normal OMM 1991-2020): 127,3 días"])  # both «Sí»
        self.assertIsNone(got["blank"])
        self.assertEqual(got["dry"], ["40 días al año con 1 mm o más · uno de cada 9 días"])
        self.assertEqual(got["wettest"], ["187 días al año con 1 mm o más · uno de cada 2 días"])
        # the station's own figure gives another verdict than its hex: the tooltip says so
        self.assertEqual(got["retiro"], ["65 días al año con 1 mm o más · uno de cada 6 días",
                                         "Estación Madrid, Retiro (normal OMM 1991-2020): 59,1 días · con su cifra: «No»"])
        en = self.tips("en")
        self.assertEqual(en["wet"][0], "128 days a year with 1 mm or more · one day in 2.9")
        self.assertEqual(en["wet"][1], "A Coruña station (WMO normal 1991-2020): 127.3 days")
        self.assertEqual(en["retiro"][1], "Madrid, Retiro station (WMO normal 1991-2020): 59.1 days · by its figure: "
                                          "“No”")

if __name__ == "__main__":
    unittest.main()
