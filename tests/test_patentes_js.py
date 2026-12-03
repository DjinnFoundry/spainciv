"""The inventions lens in the browser: the rules (web/js/ext/patentes/model.js) on a made-up file, Spain's sentence in
both languages against the game-copy rules (DECISIONS A128/A129) and a list of banned words, the extension
(web/js/ext/patentes/index.js) installed on Spain's data and opened from links (the default year and measure, the
year and measure in the URL, the tooltip, a switch that only refreshes the lens), and the Knowledge advisor's section
rules. Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/patentes.json"
BANNED = re.compile(r"\bmejor\b|\bpeor\b|récord|más inventiv|\bworst\b|\brecord\b|\bbest\b", re.IGNORECASE)

# Three provinces of a made-up file: Almería (04), Madrid (28), Ceuta (51); 2024-2025 complete, 2026 to October.
DOC = {
    "years": [2024, 2025], "default_year": 2025, "measures": ["invenciones", "patentes", "modelos_utilidad"],
    "domain": {"invenciones": [0, 12], "patentes": [0, 4], "modelos_utilidad": [0, 9]},
    "provinces": {
        "04": {"patentes": [2, 4], "modelos_utilidad": [3, 6], "residents": [100000, 100000],
               "rate": {"invenciones": [5.0, 10.0], "patentes": [2.0, 4.0], "modelos_utilidad": [3.0, 6.0]}},
        "28": {"patentes": [30, 40], "modelos_utilidad": [50, 60], "residents": [1000000, 1000000],
               "rate": {"invenciones": [8.0, 10.0], "patentes": [3.0, 4.0], "modelos_utilidad": [5.0, 6.0]}},
        "51": {"patentes": [0, 1], "modelos_utilidad": [0, 0], "residents": [80000, 80000],
               "rate": {"invenciones": [0.0, 1.25], "patentes": [0.0, 1.25], "modelos_utilidad": [0.0, 0.0]}}},
    "spain": {"patentes": [32, 45], "modelos_utilidad": [53, 66], "residents": [1180000, 1180000],
              "rate": {"invenciones": [7.2, 9.41], "patentes": [2.71, 3.81], "modelos_utilidad": [4.49, 5.59]},
              "non_resident": {"patentes": [5, 6], "modelos_utilidad": [7, 8]}},
    "communities": {
        "01": {"name": "Andalucía", "patentes": [2, 4], "modelos_utilidad": [3, 6], "residents": [100000, 100000]},
        "13": {"name": "Comunidad de Madrid", "patentes": [30, 40], "modelos_utilidad": [50, 60],
               "residents": [1000000, 1000000]},
        "18": {"name": "Ceuta", "patentes": [0, 1], "modelos_utilidad": [0, 0], "residents": [80000, 80000]}},
    "partial": {"2026": {"to": 10, "provisional": True, "patentes": 30, "modelos_utilidad": 50,
                         "previous": {"year": 2025, "patentes": 25, "modelos_utilidad": 45}}},
    "trait": {"years": [2024, 2025], "spain_rate": 8.31, "science": 10, "above": ["13"],
              "communities": {"01": {"count": 15, "residents": 200000, "rate": 7.5, "lower": 4.2, "above": False},
                              "13": {"count": 180, "residents": 2000000, "rate": 9.0, "lower": 7.73, "above": True},
                              "18": {"count": 1, "residents": 160000, "rate": 0.63, "city_state": True}}},
    "notes": {"trait": "regla"},
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['patentes'] } }, null);
const M = await import('./web/js/ext/patentes/model.js');
const A = await import('./web/js/ext/advisors/views/knowledgePatents.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = """ + json.dumps(DOC) + ";\n"


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", HEAD.replace("__LANG__", json.dumps(lang)) + body],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_years_measures_and_steps(self):
        got = run("""out([['2024', '2026', '24', null].map((v) => M.parseYear(v, doc)),
                         ['patentes', 'modelos_utilidad', 'invenciones', 'otra', null].map(M.parseMeasure),
                         [M.hashOf(doc, 2025), M.hashOf(doc, 2024), M.measureHash('invenciones'), M.measureHash('patentes')],
                         [M.step(doc, 2024, -1), M.step(doc, 2024, 1), M.step(doc, 2025, 1)]]);""")
        self.assertEqual(got[0], [2024, None, None, None])  # 2026 is partial: not a map year
        self.assertEqual(got[1], ["patentes", "modelos_utilidad", "invenciones", None, None])
        self.assertEqual(got[2], [None, "2024", None, "patentes"])
        self.assertEqual(got[3], [None, 2025, None])

    def test_hex_values_figures_and_order(self):
        got = run("""const codes = Object.keys(doc.provinces);
          const prov = (i) => [null, '04', '28', '28', '51', '99'][i];
          const cells = M.cellIndex(6, prov, codes);
          const names = new Map([['04', 'Almería'], ['28', 'Madrid'], ['51', 'Ceuta']]);
          out([M.hexValues(doc, 2024, 'patentes', cells, codes), M.hexValues(doc, 2024, 'invenciones', cells, codes),
               M.figure(doc, 2025, '28', 'modelos_utilidad'), M.figure(doc, 2025, 'ES'),
               M.order(doc, 2024, 'invenciones', 'value', names, 'es-ES'), M.order(doc, 2024, 'patentes', 'name', names, 'es-ES')]);""")
        self.assertEqual(got[0], [None, 2.0, 3.0, 3.0, 0.0, None])
        self.assertEqual(got[1], [None, 5.0, 8.0, 8.0, 0.0, None])
        self.assertEqual(got[2], {"patentes": 40, "modelos_utilidad": 60, "invenciones": 100, "residents": 1000000, "rate": 6.0})
        self.assertEqual(got[3]["invenciones"], 111)
        self.assertEqual(got[4], ["28", "04", "51"])
        self.assertEqual(got[5], ["04", "51", "28"])

    def test_the_year_under_way_is_counts_against_the_same_months(self):
        got = run("""out([M.samePeriod(doc, 'invenciones'), M.samePeriod(doc, 'patentes').rows.map((r) => r.value),
                         M.samePeriod({ ...doc, partial: { 2026: { ...doc.partial[2026], previous: null } } }, 'patentes').rows.length,
                         M.samePeriod({ ...doc, partial: {} }, 'patentes'), M.partialMonths(2026, 10, 'es-ES')]);""")
        self.assertEqual(got[0], {"year": 2026, "to": 10, "provisional": True,
                                  "rows": [{"year": 2026, "value": 80, "partial": True},
                                           {"year": 2025, "value": 70, "partial": False}]})
        self.assertEqual(got[1], [30, 25])
        self.assertEqual(got[2], 1)
        self.assertIsNone(got[3])
        self.assertEqual(got[4], {"from": "enero", "to": "octubre"})

    def test_prose_follows_the_game_copy_rules_in_both_languages(self):
        for lang in ("es", "en"):
            got = run(f"out(doc.years.flatMap((y) => M.MEASURES.map((m) => M.prose(doc, y, m, '{lang}'))));", lang=lang)
            self.assertEqual(len(got), 6)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))
                    self.assertIn("España" if lang == "es" else "Spain", text)
        es = run("out([M.prose(doc, 2025, 'invenciones', 'es'), M.prose(doc, 2025, 'modelos_utilidad', 'es')]);")
        self.assertEqual(es[0], "En 2025 se pidieron más de nueve invenciones por cada 100.000 habitantes en España, entre "
                                "patentes y modelos de utilidad.")
        self.assertTrue(es[1].startswith("En 2025 se pidieron casi seis modelos"), es[1])  # masculine: «casi seis»

    def test_the_real_years_follow_the_rules(self):
        if not BUILT.exists():
            self.skipTest("patentes.json not built")
        real = BUILT.read_text()
        for lang in ("es", "en"):
            got = run(f"const d = {real}; out(d.years.flatMap((y) => M.MEASURES.map((m) => M.prose(d, y, m, '{lang}'))));",
                      lang=lang)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))

    def test_the_advisor_section_marks_the_trait_and_ranks_nobody(self):
        got = run("out([M.communityRates(doc), A.rows(doc).rows.map((r) => [r.key, r.label, r.sub, r.value])]);")
        rates, rows = got
        self.assertEqual((rates["years"], rates["science"]), ([2024, 2025], 10))
        # the trait's own figures, shown as they are: nothing is recomputed in the browser (A280)
        self.assertEqual(rates["spain"], 8.31)
        self.assertEqual([r["rate"] for r in rates["rows"]], [7.5, 9.0, 0.63])
        self.assertEqual([r["name"] for r in rates["rows"]], ["Andalucía", "Comunidad de Madrid", "Ceuta"])
        self.assertEqual([r["code"] for r in rates["rows"]], ["01", "13", "18"])  # reading order, not by rate
        self.assertEqual([r["trait"] for r in rates["rows"]], [False, True, False])
        self.assertEqual(rows[0][:2], ["ES", "España"])
        self.assertEqual(rows[2][2], "rasgo inventivo en Unciv")
        self.assertEqual([r[2] or "" for r in rows if r[0] != "13"], ["", "", ""])

    def test_every_count_and_rate_says_applications(self):
        # the OEPM counts applications («solicitudes»), not granted patents: every unit, count and title says so
        for lang, word in (("es", "solicitud"), ("en", "application")):
            got = run(f"""const s = (await import('./web/js/i18n/{lang}/patentes.js')).default;
                          const a = (await import('./web/js/i18n/{lang}/advisors.js')).default;
                          out([...Object.entries(s).filter(([k]) => /^patentes\\.(unit|title|count\\.(patentes|modelos))/.test(k)),
                               ['adv.know.patents.title', a['adv.know.patents.title']]]);""")
            self.assertEqual(len(got), 10, lang)
            for key, value in got:
                for form in (value.values() if isinstance(value, dict) else [value]):
                    with self.subTest(lang=lang, key=key, form=form):
                        self.assertIn(word, form.lower())

    def test_counts_take_their_plural_and_the_rate_names_its_measure(self):
        for lang, one, rate in (("es", "1 solicitud de patente", "2,00 solicitudes de patente por cada 100.000 habitantes"),
                                ("en", "1 patent application", "2.00 patent applications per 100,000 residents")):
            got = run("""out([M.countLines(1, 1), M.countLines(2, 0),
                             M.exactRow({ patentes: 1, modelos_utilidad: 6, residents: 50000, rate: 2 }, 'patentes')]);""",
                      lang=lang)
            self.assertEqual(got[0][0], one)
            self.assertNotRegex(got[0][1], r"^1 (solicitudes|\S+ \S+ applications)")
            self.assertRegex(got[1][0], r"^2 (solicitudes|patent applications)")
            self.assertTrue(got[2].startswith(one + " · "), got[2])
            self.assertTrue(got[2].endswith(rate), got[2])
            self.assertEqual(got[2].count(" · "), 3)

    def test_the_strings_avoid_the_banned_words(self):
        for part in ("es/patentes.js", "en/patentes.js"):
            text = (ROOT / "web/js/i18n" / part).read_text()
            self.assertIsNone(BANNED.search(text), part)
        for part in ("es/advisors.js", "en/advisors.js"):
            lines = [l for l in (ROOT / "web/js/i18n" / part).read_text().splitlines() if "adv.know.patents" in l]
            self.assertEqual(len(lines), 10)
            self.assertIsNone(BANNED.search("\n".join(lines)), part)
        if BUILT.exists():
            for name in ("patentes.json", "patentes.en.json"):
                notes = json.loads((ROOT / "sites/es/data" / name).read_text())["notes"]
                self.assertIsNone(BANNED.search(json.dumps(notes, ensure_ascii=False)), name)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or patentes.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es"):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['patentes'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)),
                                                     querySelectorAll: () => [] }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), fileL(n)), fitBounds: (...a) => fits.push(a),
                                  cam: {{ scale: 1 }}, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            let hashUpdates = 0, after = null;
            app.hash.update = () => hashUpdates++;
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            (await import('./web/js/ext/patentes/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, year: app.keys.get('patentes_anio').get(),
                   measure: app.keys.get('patentes_tipo').get(), loads, icon: lens()?.icon ?? null,
                   painted: lens()?.values.filter((v) => v != null).length ?? null, heading: lens()?.heading ?? null,
                   domain: lens()?.domain ?? null, scale: lens()?.scale ?? null,
                   after, group: app.lensById.get('patentes').group, fits: fits.length, hashUpdates,
                   title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   prose: els.get('[data-prose]')?.textContent ?? null, same: els.get('[data-same]')?.innerHTML ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_on_the_default_year_and_both_kinds(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=patentes")
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["year"], got["measure"]),
                         ("patentes", "patentes", ["patentes"], None, None))
        self.assertEqual((got["after"], got["group"]), ("broadband", "knowledge"))
        self.assertGreater(got["painted"], 5000)
        self.assertEqual((got["domain"], got["scale"]), (doc["domain"]["invenciones"], "linear"))
        self.assertIn(str(doc["default_year"]), got["title"])
        self.assertIn("España", got["prose"])
        self.assertEqual(got["icon"], "l-invention")
        if doc["partial"]:
            self.assertIn("provisional", got["same"])

    def test_a_link_with_a_year_and_a_measure(self):
        doc = json.loads(BUILT.read_text())
        first = doc["years"][0]
        got = self.open(f"#lens=patentes&patentes_anio={first}&patentes_tipo=patentes")
        self.assertEqual((got["year"], got["measure"]), (str(first), "patentes"))
        self.assertIn(str(first), got["title"])
        self.assertEqual(got["title"], f"Solicitudes de patente en {first}")
        self.assertEqual(got["domain"], doc["domain"]["patentes"])
        got = self.open("#lens=patentes&patentes_anio=1999&patentes_tipo=marcas")
        self.assertEqual((got["year"], got["measure"]), (None, None))

    def test_a_switch_only_refreshes_the_lens(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=patentes", f"""
            const before = app.refreshed, values = lens().values;
            app.keys.get('patentes_anio').set('{doc["years"][0]}');
            const afterYear = app.refreshed, yearValues = lens().values;
            app.keys.get('patentes_tipo').set('modelos_utilidad');
            var res = [afterYear - before, yearValues !== values, app.refreshed - afterYear, lens().values !== yearValues,
                       lens().domain];""")
        self.assertEqual(got["res"][:4], [1, True, 1, True])
        self.assertEqual(got["res"][4], doc["domain"]["modelos_utilidad"])
        self.assertEqual(got["measure"], "modelos_utilidad")

    def test_the_tooltip_names_the_province_and_its_applications_and_residents(self):
        doc = json.loads(BUILT.read_text())
        k = doc["years"].index(doc["default_year"])
        madrid = doc["provinces"]["28"]
        for lang, words in (("es", ("Provincia de Madrid", "solicitudes de patente", "solicitudes de modelo de utilidad",
                                    "habitantes")),
                            ("en", ("Province of Madrid", "patent applications", "utility model applications",
                                    "residents"))):
            got = self.open("#lens=patentes", """
                const i = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '28');
                var res = lens().tip(i);""", lang=lang)
            self.assertEqual(len(got["res"]), 4)
            for line, word in zip(got["res"], words):
                self.assertIn(word, line)
            self.assertEqual(re.sub(r"\D", "", got["res"][1]), str(madrid["patentes"][k]))
            self.assertEqual(re.sub(r"\D", "", got["res"][3]), str(madrid["residents"][k]))

    def test_no_sentence_names_a_province_at_either_end(self):
        got = self.open("#lens=patentes")
        names = {s["name"] for s in json.loads((ROOT / "sites/es/data/world.json").read_text())["states"]}
        self.assertFalse([n for n in names if n in got["prose"]])

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        got = self.open("#lens=patentes", "var res = [app.dockEl.innerHTML, els.get('[data-same]').innerHTML, "
                                          "els.get('[data-provinces]').innerHTML, els.get('[data-exact]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")

    def test_back_to_a_link_without_the_lens_leaves_the_mode_alone(self):
        got = self.open("#juego=1", """
            app.keys.get('patentes_anio').set(null);
            app.keys.get('patentes_tipo').set(null);
            for (let i = 0; i < 5; i++) await tick();
            var res = [app.mode, app.state.lens?.id ?? null];""")
        self.assertEqual(got["res"], [None, None])


if __name__ == "__main__":
    unittest.main()
