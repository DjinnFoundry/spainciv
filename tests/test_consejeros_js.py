"""The advisors' voice strip in the browser (web/js/ext/advisors/core/voice.js): the day's first line, «Otra voz», and
what a line and a quote show, on Spain's built consejeros_<key>.json. The layout is checked in the browser; here, what
decides it. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build.spain_consejeros import KEYS
from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
import { overlay } from './web/js/app/data.js';
const out = (x) => console.log(JSON.stringify(x));
const file = (n, lang) => {
  const d = JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
  return lang === 'en' ? overlay(d, JSON.parse(readFileSync(`sites/es/data/${n}.en.json`, 'utf8'))) : d;
};
"""


def run(body: str, lang: str = "es"):
    setup = f"setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{'es-ES' if lang == 'es' else 'en-IE'}' }} }}, null);"
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + setup + body], cwd=ROOT, capture_output=True,
                         text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class VoiceTest(unittest.TestCase):
    def test_the_day_pick_is_stable_and_differs_by_ministry(self):
        got = run(f"""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const keys = {json.dumps(list(KEYS))};
            out({{ same: keys.map((k) => V.startIndex(41, k, 12) === V.startIndex(41, k, 12)),
                   picks: keys.map((k) => V.startIndex(41, k, 15)),
                   days: [1, 2, 3, 4, 5, 6, 7].map((d) => V.startIndex(d, 'economy', 12)),
                   inRange: keys.every((k) => [...Array(400).keys()].every((d) => {{ const i = V.startIndex(d, k, 12);
                     return Number.isInteger(i) && i >= 0 && i < 12; }})) }});
        """)
        self.assertTrue(all(got["same"]))
        self.assertGreater(len(set(got["picks"])), 4, got["picks"])
        self.assertGreater(len(set(got["days"])), 2, got["days"])
        self.assertTrue(got["inRange"])

    def test_next_goes_through_every_line_and_changes_speaker(self):
        for key in KEYS:
            got = run(f"""
                const V = await import('./web/js/ext/advisors/core/voice.js');
                const doc = file('consejeros_{key}');
                const n = doc.lines.length, seen = [];
                let i = V.startIndex(9, '{key}', n);
                for (let k = 0; k < n + 1; k++) {{ seen.push(i); i = V.next(i, n); }}
                out({{ n, seen, who: seen.map((j) => doc.lines[j].character) }});
            """)
            self.assertEqual(sorted(set(got["seen"])), list(range(got["n"])), key)
            self.assertEqual(got["seen"][0], got["seen"][-1], key)
            self.assertTrue(all(a != b for a, b in zip(got["who"], got["who"][1:])), key)

    def test_a_line_and_its_quote_in_spanish(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const doc = file('consejeros_economy');
            const sources = Object.fromEntries(file('sources').map((s) => [s.id, s]));
            const chars = Object.fromEntries(doc.characters.map((c) => [c.id, c]));
            const line = doc.lines.find((l) => l.character === 'sancho-panza');
            out(V.parts(line, chars['sancho-panza'], 'es', sources[line.source]));
        """)
        self.assertNotRegex(got["text"], r"[«»“”\"]")
        self.assertEqual(got["data"], "Frase de spainciv con datos de INE Censo anual de población (Ocupación y actividad), "
                                      "1 de enero de 2024")
        self.assertTrue(got["tag"].startswith("Personaje literario · "))
        q = got["quote"]
        self.assertEqual((q["open"], q["close"]), ("«", "»"))
        self.assertTrue(q["text"].startswith("Desnudo nací"))
        self.assertEqual(q["work"], "Don Quijote de la Mancha")
        self.assertTrue(q["url"].startswith("https://cvc.cervantes.es/"))
        self.assertIsNone(q["original"], "a Spanish quote in Spanish shows no original")
        self.assertIsNone(q["credit"])

    def test_a_translated_quote_shows_its_original_and_translator(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const pick = (key, id) => { const d = file(`consejeros_${key}`, 'en'); const c = d.characters.find((x) => x.id === id);
              return V.parts(d.lines.find((l) => l.character === id), c, 'en'); };
            out({ sancho: pick('economy', 'sancho-panza').quote, rosalia: pick('people', 'rosalia-de-castro').quote,
                  egeria: pick('explorer', 'egeria').quote, larra: pick('hacienda', 'mariano-jose-de-larra').quote });
        """, "en")
        s, r, e, la = got["sancho"], got["rosalia"], got["egeria"], got["larra"]
        self.assertEqual((s["open"], s["close"]), ("“", "”"))
        self.assertEqual(s["credit"], "translation by John Ormsby (1885)")
        self.assertEqual(s["originalLang"], "es")
        self.assertTrue(s["original"].startswith("Desnudo nací"))
        self.assertEqual((r["originalLang"], r["credit"]), ("gl", "our translation"))
        self.assertTrue(r["original"].startswith("Éste vaise"))
        self.assertEqual(e["originalLang"], "la")
        self.assertIn("McClure", e["credit"])
        self.assertEqual((la["open"], la["close"]), ("", ""), "a line of dialogue keeps its own marks")

    def test_galician_quote_in_spanish_is_our_translation(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const d = file('consejeros_people'); const c = d.characters.find((x) => x.id === 'rosalia-de-castro');
            out(V.parts(d.lines.find((l) => l.character === c.id), c, 'es').quote);
        """)
        self.assertEqual((got["credit"], got["originalLang"]), ("traducción propia", "gl"))
        self.assertTrue(got["text"].startswith("Este se va"))

    def test_no_quote_block_without_a_quote(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const d = file('consejeros_military'); const c = { ...d.characters[0], quote: null };
            out(V.parts(d.lines.find((l) => l.character === c.id), c, 'es'));
        """)
        self.assertIsNone(got["quote"])

    def test_a_map_without_the_files_mounts_nothing(self):
        got = run("""
            setCountry({ country: { id: 'us', lang: 'en' } }, null);
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const asked = [];
            const app = { loadData: async (n) => { asked.push(n); return null; } };
            out({ has: V.hasVoice('economy'), mounted: await V.mountVoice({ isConnected: true }, { app }, 'economy'), asked });
        """)
        self.assertEqual(got, {"has": False, "mounted": None, "asked": []})


if __name__ == "__main__":
    unittest.main()
