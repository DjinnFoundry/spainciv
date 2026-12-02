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
    def test_ordered_by_r_and_by_change(self):
        got = run("""
            const { ordered } = await import('./web/js/ext/advisors/core/pairs.js');
            out({ r: ordered(doc, 'r').map((p) => p.a + p.b), change: ordered(doc, 'change').map((p) => p.a + p.b) });
        """)
        # |r|: ac 0.9, ab 0.8, bc 0.5; |r − partial|: ac 0.8, ab 0.1, bc 0.05.
        self.assertEqual(got, {"r": ["ac", "ab", "bc"], "change": ["ac", "ab", "bc"]})

    def test_change_order_differs_from_r_order(self):
        got = run("""
            const { ordered } = await import('./web/js/ext/advisors/core/pairs.js');
            doc.pairs.rows[1][6] = 0.1;   // ab: 0.8 − 0.1 = 0.7
            doc.pairs.rows[0][6] = -0.85; // ac: 0.05, tied with bc and ahead of it in the file
            out(ordered(doc, 'change').map((p) => p.a + p.b));
        """)
        self.assertEqual(got, ["ab", "ac", "bc"])

    def test_a_sign_flip_and_a_rise_rank_by_how_far_they_move(self):
        # ac falls from −0.9 to −0.1 (moves 0.8); ab flips from +0.8 to −0.6 (moves 1.4, though |r| − |partial| is only
        # 0.2); bc rises from 0.5 to 0.95 (moves 0.45, though |r| − |partial| is negative).
        got = run("""
            const { ordered } = await import('./web/js/ext/advisors/core/pairs.js');
            doc.pairs.rows[1][6] = -0.6;
            doc.pairs.rows[2][6] = 0.95;
            out(ordered(doc, 'change').map((p) => p.a + p.b));
        """)
        self.assertEqual(got, ["ab", "ac", "bc"])

    def test_fisher_interval_matches_the_builder(self):
        from pipeline.build import spain_parecidos as P
        got = run("""
            const { fisher } = await import('./web/js/ext/advisors/core/pairs.js');
            out([fisher(0.5, 50), fisher(-0.3, 45, 1)]);
        """)
        for (lo, hi), args in zip(got, ((0.5, 50), (-0.3, 45, 1))):
            want = P.interval(*args)
            self.assertAlmostEqual(lo, want[0], places=12)
            self.assertAlmostEqual(hi, want[1], places=12)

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

    def test_a_file_without_pairs_gets_no_section(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', data: ['parecidos'] } }, null);
            const { mount } = await import('./web/js/ext/advisors/views/parecidos.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return { ...doc, pairs: { columns: doc.pairs.columns, rows: [] } }; } };
            out({ host: await mount({ app, data: { levels: { states: { rows: [] } } }, link: {} }, {}), asked });
        """)
        self.assertEqual(got, {"host": None, "asked": ["parecidos"]})  # asked for the file, and added nothing


@unittest.skipUnless(NODE, "node is not installed")
class CopyTest(unittest.TestCase):
    """No adv.par.* string says or hints that one figure brings about the other; the title is the one exception."""

    BANNED = {
        "es": ["explica", "provoca", "causa", "efecto", "influye", "depende", "debido a", "por culpa", "predice"],
        "en": ["explains", "causes", "effect", "drives", "due to", "because", "predicts", "leads to"],
    }

    def causal(self, tables: dict) -> list[str]:
        """The (language, key, word) of every causal word in the tables' adv.par.* strings but the title."""
        found = []
        for lang, words in self.BANNED.items():
            for key, text in tables[lang].items():
                if key == "adv.par.title":
                    continue
                found += [f"{lang} {key}: {w}" for w in words if re.search(rf"\b{re.escape(w)}", text, re.I)]
        return found

    def test_no_causal_words(self):
        tables = run("""
            const es = (await import('./web/js/i18n/es/advisors.js')).default;
            const en = (await import('./web/js/i18n/en/advisors.js')).default;
            const pick = (t) => Object.fromEntries(Object.entries(t).filter(([k]) => k.startsWith('adv.par.')));
            out({ es: pick(es), en: pick(en) });
        """)
        for lang in self.BANNED:
            self.assertGreater(len(tables[lang]), 20, lang)
        self.assertEqual(self.causal(tables), [])

    def test_the_check_catches_a_causal_word(self):
        tables = {"es": {"adv.par.title": "Parecido no es causa", "adv.par.intro": "La densidad explica la renta."},
                  "en": {"adv.par.many": "Income rises because of density.", "adv.par.x": "a causeway"}}
        self.assertEqual(self.causal(tables), ["es adv.par.intro: explica", "en adv.par.many: because"])


if __name__ == "__main__":
    unittest.main()
