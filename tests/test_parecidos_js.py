"""The Explorer's «Parecido no es causa» section in the browser code: the pure helpers of
web/js/ext/advisors/core/pairs.js on a small document, the section's absence on a map without data/parecidos.json, and
copy that never speaks of cause (DECISIONS E333). The layout is checked in the browser. Run with node; skipped without
it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

# Four provinces: "51" (Ceuta) is excluded, "03" has no figure in lens b.
DOC = {
    "provinces": ["01", "02", "03", "51"],
    "excluded_provinces": {"51": "Ceuta"},
    "control": {"lens": "density", "values": [10, 100, 1000, 5000], "log": True},
    "lenses": [
        {"id": "a", "log": False, "values": [1, 2, 3, 4], "resid": [0.1, -0.1, 0.0, 0.2]},
        {"id": "b", "log": True, "values": [5, 6, None, 8], "resid": [-0.2, 0.3, None, 0.1]},
        {"id": "c", "log": False, "values": [9, 8, 7, 6], "resid": [0.0, 0.1, 0.2, 0.3]},
    ],
    "pairs": {"columns": ["a", "b", "n", "r", "lo", "hi", "pr", "plo", "phi"],
              "rows": [[0, 2, 3, -0.9, -0.99, 0.5, -0.1, -0.9, 0.8],
                       [0, 1, 2, 0.8, -0.2, 0.98, 0.7, 0.1, 0.9],
                       [1, 2, 2, 0.5, -0.5, 0.9, 0.45, -0.3, 0.8]]},
}


def run(body: str):
    script = f"""
        import {{ setCountry }} from './web/js/app/country.js';
        const out = (x) => console.log(JSON.stringify(x));
        const doc = {json.dumps(DOC)};
        {body}
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PairsTest(unittest.TestCase):
    def test_ordered_by_r_and_by_drop(self):
        got = run("""
            const { ordered } = await import('./web/js/ext/advisors/core/pairs.js');
            out({ r: ordered(doc, 'r').map((p) => p.a + p.b), drop: ordered(doc, 'drop').map((p) => p.a + p.b) });
        """)
        # |r|: ac 0.9, ab 0.8, bc 0.5; |r| − |partial|: ac 0.8, ab 0.1, bc 0.05.
        self.assertEqual(got, {"r": ["ac", "ab", "bc"], "drop": ["ac", "ab", "bc"]})

    def test_drop_order_differs_from_r_order(self):
        got = run("""
            const { ordered } = await import('./web/js/ext/advisors/core/pairs.js');
            doc.pairs.rows[1][6] = 0.1;   // ab: drop 0.8 − 0.1 = 0.7
            doc.pairs.rows[0][6] = -0.85; // ac: drop 0.05, tied with bc and ahead of it in the file
            out(ordered(doc, 'drop').map((p) => p.a + p.b));
        """)
        self.assertEqual(got, ["ab", "ac", "bc"])

    def test_crosses_zero(self):
        got = run("""
            const { crossesZero } = await import('./web/js/ext/advisors/core/pairs.js');
            out([crossesZero(-0.2, 0.3), crossesZero(0.1, 0.9), crossesZero(-0.9, -0.1), crossesZero(0, 0.4)]);
        """)
        self.assertEqual(got, [True, False, False, True])

    def test_sample_drops_nulls_and_excluded_provinces(self):
        got = run("""
            const { sample, pairRows } = await import('./web/js/ext/advisors/core/pairs.js');
            const [ac, ab] = pairRows(doc);
            out({ ac: sample(doc, ac), ab: sample(doc, ab) });
        """)
        self.assertEqual(got, {"ac": [0, 1, 2], "ab": [0, 1]})

    def test_points_in_both_modes(self):
        got = run("""
            const { points, pairRows } = await import('./web/js/ext/advisors/core/pairs.js');
            const ab = pairRows(doc)[1];
            out({ values: points(doc, ab, 'values'), resid: points(doc, ab, 'resid') });
        """)
        self.assertEqual(got["values"], [{"i": 0, "fips": "01", "x": 1, "y": 5, "density": 10},
                                         {"i": 1, "fips": "02", "x": 2, "y": 6, "density": 100}])
        self.assertEqual([(p["x"], p["y"]) for p in got["resid"]], [(0.1, -0.2), (-0.1, 0.3)])

    def test_a_map_without_the_file_gets_no_section_and_no_request(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en' } }, null);
            const { mount } = await import('./web/js/ext/advisors/views/parecidos.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return null; } };
            out({ host: await mount({ app, data: { levels: { states: { rows: [] } } }, link: {} }, {}), asked });
        """)
        self.assertEqual(got, {"host": None, "asked": []})


@unittest.skipUnless(NODE, "node is not installed")
class CopyTest(unittest.TestCase):
    """No adv.par.* string says or hints that one figure brings about the other; the title is the one exception."""

    BANNED = {
        "es": ["explica", "provoca", "causa", "efecto", "influye", "depende", "debido a", "por culpa", "predice"],
        "en": ["explains", "causes", "effect", "drives", "due to", "because", "predicts", "leads to"],
    }

    def test_no_causal_words(self):
        tables = run("""
            const es = (await import('./web/js/i18n/es/advisors.js')).default;
            const en = (await import('./web/js/i18n/en/advisors.js')).default;
            const pick = (t) => Object.fromEntries(Object.entries(t).filter(([k]) => k.startsWith('adv.par.')));
            out({ es: pick(es), en: pick(en) });
        """)
        for lang, words in self.BANNED.items():
            self.assertGreater(len(tables[lang]), 20, lang)
            for key, text in tables[lang].items():
                if key == "adv.par.title":
                    continue
                for w in words:
                    self.assertIsNone(re.search(rf"\b{re.escape(w)}", text, re.I), f"{lang} {key}: «{w}» in {text!r}")

    def test_the_check_catches_a_causal_word(self):
        self.assertTrue(re.search(r"\bexplica", "Esto explica aquello", re.I))
        self.assertTrue(re.search(r"\bbecause", "Because of density", re.I))


if __name__ == "__main__":
    unittest.main()
