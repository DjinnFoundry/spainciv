"""«Paraguas sí o no» in the browser (web/js/ext/paraguas): one day in how many and its decimals, the verdict and the
stations by hex (model.js), and the tooltip lines the extension sets on the lens. Run with node; skipped without it."""

import unittest

from test_lens_panel_js import NODE, run

PRELUDE = """
const M = await import('./web/js/ext/paraguas/model.js');
const out = (x) => console.log(JSON.stringify(x));
const VERDICTS = [{ min: 120, answer: 'sí' }, { min: 60, answer: 'según el día' }, { min: 0, answer: 'no' }];
"""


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

    def test_the_verdict_is_the_first_threshold_reached(self):
        got = model("out([120, 119, 60, 59, 0, null].map((d) => M.verdict(d, VERDICTS)).concat(M.verdict(100, undefined)));")
        self.assertEqual(got, ["sí", "según el día", "según el día", "no", "no", None, None])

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
            const yes = '{'sí' if lang == 'es' else 'yes'}', maybe = '{'según el día' if lang == 'es' else 'depends on the day'}';
            const lens = {{ values: [128, null, 40, 65, 187], year_days: 365.25,
              stations: [{{ cell: 0, name: 'A Coruña', days: 127.3 }}, {{ cell: 3, name: 'Madrid, Retiro', days: 59.1 }}],
              verdicts: [{{ min: 120, answer: yes }}, {{ min: 60, answer: maybe }}, {{ min: 0, answer: 'no' }}] }};
            install({{ lensById: new Map([['paraguas', lens]]) }});
            install({{ lensById: new Map() }});  // a map without the lens (the US): nothing to do, nothing thrown
            out({{ wet: lens.tip(0), blank: lens.tip(1), dry: lens.tip(2), retiro: lens.tip(3), wettest: lens.tip(4) }});""", "")

    def test_the_extension_sets_the_tooltip_lines(self):
        got = self.tips("es")
        self.assertEqual(got["wet"], ["Uno de cada 2,9 días", "Paraguas: sí",
                                      "Estación A Coruña (normal OMM 1991-2020): 127,3 días"])
        self.assertIsNone(got["blank"])
        self.assertEqual(got["dry"], ["Uno de cada 9 días", "Paraguas: no"])
        self.assertEqual(got["wettest"][0], "Uno de cada 2 días")
        # the station's own figure gives another verdict than its hex: the tooltip says so
        self.assertEqual(got["retiro"], ["Uno de cada 6 días", "Paraguas: según el día",
                                         "Estación Madrid, Retiro (normal OMM 1991-2020): 59,1 días · con su cifra, "
                                         "paraguas: no"])
        en = self.tips("en")
        self.assertEqual(en["wet"][:2], ["One day in 2.9", "Umbrella: yes"])
        self.assertEqual(en["wet"][2], "A Coruña station (WMO normal 1991-2020): 127.3 days")
        self.assertEqual(en["retiro"][2], "Madrid, Retiro station (WMO normal 1991-2020): 59.1 days · by its figure, "
                                          "umbrella: no")

if __name__ == "__main__":
    unittest.main()
