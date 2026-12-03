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

    def test_jorge_juans_button_opens_the_solar_noon_of_christmas(self):
        # «Sol y reloj» has its own panel: the line's button puts the lens on through the link, on the view it speaks
        # of; a second click takes it off as any lens button does. Other buttons only toggle their lens.
        got = run("""
            const V = await import('./web/js/ext/advisors/core/view.js');
            const parts = (await import('./web/js/ext/advisors/core/voice.js')).parts;
            const doc = file('consejeros_explorer');
            const line = doc.lines.find((l) => l.measure === 'hex.clock_lead');
            const chars = Object.fromEntries(doc.characters.map((c) => [c.id, c]));
            const p = parts(line, chars[line.character], 'es', null);
            const button = () => { const b = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; },
              addEventListener(_e, f) { this.click = f; } }; return b; };
            globalThis.document = { createElement: button };
            globalThis.location = { hash: '#at=1,2,0' };
            const set = [];
            const app = { state: { lens: null }, lensById: new Map([['atardecer', { name: 'Sol y reloj' }], ['home', { name: 'Vivienda' }]]),
                          setLens: (id) => { set.push(id); app.state.lens = id && { id }; } };
            const b = V.lensButton(app, p.lens, undefined, p.open);
            b.click();
            const hash = location.hash;
            app.state.lens = { id: 'atardecer' };
            b.click();
            V.lensButton(app, 'home').click();
            out({ open: p.open, hash, set });
        """)
        self.assertEqual(got["open"], {"lens": "atardecer", "sol": "mediodia", "dia": "2026-12-25"})
        self.assertEqual(got["hash"], "#at=1%2C2%2C0&lens=atardecer&sol=mediodia&dia=2026-12-25")
        self.assertEqual(got["set"], [None, "home"])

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
        # one rounded figure in the line; the exact ones and the source in the fact, under «Fuente y contexto» (E370)
        self.assertNotRegex(got["text"], r"\d,\d")
        self.assertRegex(got["fact"], r"^Jaén: \d+,\d %; España: \d+,\d %\. Según el Censo del INE \(\d{4}\)\.$")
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


@unittest.skipUnless(NODE, "node is not installed")
class VoiceMountTest(unittest.TestCase):
    """The host the advisor writes before the file loads: empty and without the strip's class, given its look only with
    its content, and removed when the file fails or has no lines."""

    def mount(self, load: str):
        return run(f"""
            setCountry({{ country: {{ id: 'es', lang: 'es', locale: 'es-ES', data: ['consejeros_economy'] }} }}, null);
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const host = {{ isConnected: true, removed: false, classes: [], remove() {{ this.removed = true; }},
                            classList: {{ add: (c) => host.classes.push(c) }} }};
            const app = {{ loadData: {load} }};
            const got = await V.mountVoice(host, {{ app }}, 'economy');
            out({{ has: V.hasVoice('economy'), got, removed: host.removed, classes: host.classes }});
        """)

    def test_a_failed_load_removes_the_host(self):
        self.assertEqual(self.mount("async () => { throw new Error('404'); }"),
                         {"has": True, "got": None, "removed": True, "classes": []})

    def test_a_file_without_lines_removes_the_host(self):
        self.assertEqual(self.mount("async () => ({ characters: [], lines: [] })"),
                         {"has": True, "got": None, "removed": True, "classes": []})

    def test_a_host_the_panel_dropped_meanwhile_is_left_alone(self):
        got = run("""
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', data: ['consejeros_economy'] } }, null);
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const host = { isConnected: false, removed: false, remove() { this.removed = true; } };
            out({ got: await V.mountVoice(host, { app: { loadData: async () => null } }, 'economy'), removed: host.removed });
        """)
        self.assertEqual(got, {"got": None, "removed": False})

    def test_no_game_module_is_loaded(self):
        """voice.js takes the day from web/js/day.js: an advisor load (also on the US map) never fetches the game."""
        src = (ROOT / "web" / "js" / "ext" / "advisors" / "core" / "voice.js").read_text(encoding="utf-8")
        self.assertNotIn("game/", src)
        got = run("""
            const D = await import('./web/js/day.js');
            const P = await import('./web/js/ext/game/puzzle.js');
            out({ same: P.dayNumber === D.dayNumber, first: D.dayNumber(new Date(2026, 10, 27)),
                  next: D.dayNumber(new Date(2026, 11, 3)) });
        """)
        self.assertEqual(got, {"same": True, "first": 1, "next": 7})


@unittest.skipUnless(NODE, "node is not installed")
class VoiceLabelTest(unittest.TestCase):
    def test_an_iso_date_reads_in_the_page_language(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            out([V.vintageText('OpenStreetMap, 2026-11-26', 'es-ES'), V.vintageText('OpenStreetMap, 2026-11-26', 'en-IE'),
                 V.vintageText('Global Wind Atlas 4.0 (2025-06)', 'es-ES')]);
        """)
        self.assertEqual(got[0], "OpenStreetMap, 26 nov 2026")
        self.assertEqual(got[1], "OpenStreetMap, 26 Nov 2026")
        self.assertEqual(got[2], "Global Wind Atlas 4.0 (2025-06)", "only a full date is rewritten")

    def test_the_data_label_never_shows_a_source_id(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const doc = file('consejeros_military');
            const c = doc.characters[0], line = doc.lines.find((l) => l.character === c.id);
            out({ none: V.parts(line, c, 'es', null).data, titled: V.parts(line, c, 'es', { title: 'Terreno militar' }).data });
        """)
        self.assertEqual(got, {"none": "Frase de spainciv", "titled": "Frase de spainciv con datos de Terreno militar"})

    def test_the_details_start_closed_and_keep_the_viewer_choice(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const mem = {};
            globalThis.localStorage = { getItem: (k) => mem[k] ?? null, setItem: (k, v) => { mem[k] = v; } };
            const fresh = V.startsOpen();
            localStorage.setItem('spainciv.advisors.voiceOpen', '1');
            const kept = V.startsOpen();
            globalThis.localStorage = { getItem: () => { throw new Error('blocked'); } };
            out({ fresh, kept, blocked: V.startsOpen() });
        """)
        self.assertEqual(got, {"fresh": False, "kept": True, "blocked": False})

    def test_the_fit_is_in_the_parts_for_every_device(self):
        got = run("""
            const V = await import('./web/js/ext/advisors/core/voice.js');
            const d = file('consejeros_military'); const c = d.characters.find((x) => x.id === 'agustina-de-aragon');
            out(V.parts(d.lines.find((l) => l.character === c.id), c, 'es'));
        """)
        self.assertTrue(got["fit"].startswith("Artillera"))
        self.assertIsNone(got["quote"], "Agustina speaks without a quote until hers is checked")


if __name__ == "__main__":
    unittest.main()
