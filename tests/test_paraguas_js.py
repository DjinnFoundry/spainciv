"""«Paraguas sí o no» in the browser (web/js/ext/paraguas): one day in how many, the verdict and the stations by hex
(model.js), and the tooltip lines the extension sets on the lens. Run with node; skipped without it."""

import unittest

from test_lens_panel_js import NODE, run

PRELUDE = """
const M = await import('./web/js/ext/paraguas/model.js');
const out = (x) => console.log(JSON.stringify(x));
const VERDICTS = [{ min: 120, text: 'sí' }, { min: 60, text: 'según el día' }, { min: 0, text: 'no' }];
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_one_day_in_how_many(self):
        got = model("out([M.every(365.25), M.every(128), M.every(0), M.every(null), M.every(NaN)]);")
        self.assertEqual(got[0], 1)
        self.assertAlmostEqual(got[1], 2.853515625)
        self.assertEqual(got[2:], [None, None, None])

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
            const lens = {{ values: [128, null, 40], stations: [{{ cell: 0, name: 'A Coruña', days: 127.4 }}],
              verdicts: [{{ min: 120, text: 'Paraguas: sí' }}, {{ min: 60, text: 'Paraguas: según el día' }}, {{ min: 0, text: 'Paraguas: no' }}] }};
            install({{ lensById: new Map([['paraguas', lens]]) }});
            install({{ lensById: new Map() }});  // a map without the lens (the US): nothing to do, nothing thrown
            out({{ wet: lens.tip(0), blank: lens.tip(1), dry: lens.tip(2) }});""", "")

    def test_the_extension_sets_the_tooltip_lines(self):
        got = self.tips("es")
        self.assertEqual(got["wet"], ["Uno de cada 2,9 días", "Paraguas: sí",
                                      "Estación A Coruña (normal OMM 1991-2020): 127,4 días"])
        self.assertIsNone(got["blank"])
        self.assertEqual(got["dry"], ["Uno de cada 9,1 días", "Paraguas: no"])
        en = self.tips("en")
        self.assertEqual(en["wet"][0], "One day in 2.9")
        self.assertEqual(en["wet"][2], "A Coruña station (WMO normal 1991-2020): 127.4 days")

if __name__ == "__main__":
    unittest.main()
