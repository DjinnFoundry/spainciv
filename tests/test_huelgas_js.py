"""The strikes lens in the browser: the rules (web/js/ext/huelgas/model.js) on a made-up file, Spain's sentence in both
languages against the game-copy rules (DECISIONS A128/A129) and a list of banned words, and the extension
(web/js/ext/huelgas/index.js) installed on Spain's data and opened from links: the default year, the year in the URL,
the tooltip, play, a province click, and a switch that only refreshes the lens; and the Economy advisor's section rules.
Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/huelgas.json"
BANNED = re.compile(r"conflictiv|\bpeor|\bmejor|récord|most strike-prone|\bworst\b|\brecord\b", re.IGNORECASE)

# Three provinces of a made-up file: Almería (04), Madrid (28), Ceuta (51); 2021 partial (January to April).
DOC = {
    "years": [2019, 2020, 2021], "default_year": 2020,
    "partial": {"2021": {"from": "2021-01", "to": "2021-04", "updated": "2021-05-07",
                         "previous": {"year": 2020, "days": 50, "employees": 4500, "rate": 11.11}}},
    "provinces": {"04": {"days": [10, 20, 5], "employees": [1000, 1000, 1000], "rate": [10.0, 20.0, 5.0]},
                  "28": {"days": [300, 150, 90], "employees": [3000, 3000, 3000], "rate": [100.0, 50.0, 30.0]},
                  "51": {"days": [1, 0, 2], "employees": [500, 500, 500], "rate": [2.0, 0.0, 4.0]}},
    "spain": {"days": [311, 170, 97], "employees": [4500, 4500, 4500], "rate": [69.11, 37.78, 21.56]},
    "derived": [], "domain": [1, 350], "scale": "log",
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['huelgas'] } }, null);
const M = await import('./web/js/ext/huelgas/model.js');
const A = await import('./web/js/ext/advisors/views/economyStrikes.js');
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
    def test_years_steps_and_labels(self):
        got = run("""out([['2019', '2021', '2018', '19', null].map((v) => M.parseYear(v, doc)),
                         [M.hashOf(doc, 2020), M.hashOf(doc, 2019)], [M.step(doc, 2019, -1), M.step(doc, 2019, 1), M.step(doc, 2021, 1)],
                         M.playOrder(doc.years, 2020), M.playOrder(doc.years, 2021),
                         [M.yearLabel(doc, 2020, 'es-ES'), M.yearLabel(doc, 2021, 'es-ES'), M.shortLabel(doc, 2021)]]);""")
        self.assertEqual(got[0], [2019, 2021, None, None, None])
        self.assertEqual(got[1], [None, "2019"])
        self.assertEqual(got[2], [None, 2020, None])
        # one year or none after the one shown: the whole series, so play from the default year shows every year
        self.assertEqual(got[3:5], [[2019, 2020, 2021], [2019, 2020, 2021]])
        got5 = got[5]
        got = run("out([M.playOrder([2019, 2020, 2021, 2022], 2019), M.playOrder([2019, 2020, 2021, 2022], 2020)]);")
        self.assertEqual(got, [[2020, 2021, 2022], [2021, 2022]])
        self.assertEqual(got5, ["2020", "2021 (enero–abril, provisional)", "2021 (parcial)"])

    def test_a_provisional_complete_year_says_so(self):
        got = run("""const d = { ...doc, provisional: { 2020: { updated: '2021-02-05' } } };
          out([M.yearLabel(d, 2020, 'es-ES'), M.shortLabel(d, 2020), M.isProvisional(d, 2020), M.isProvisional(d, 2019),
               M.yearLabel(d, 2019, 'es-ES')]);""")
        self.assertEqual(got, ["2020 (provisional)", "2020 (provisional)", True, False, "2019"])

    def test_english_labels(self):
        got = run("out([M.yearLabel(doc, 2021, 'en-GB'), M.shortLabel(doc, 2021)]);", lang="en")
        self.assertEqual(got, ["2021 (January–April, provisional)", "2021 (partial)"])

    def test_hex_values_figures_order_and_bars(self):
        got = run("""const codes = Object.keys(doc.provinces);
          const prov = (i) => [null, '04', '28', '28', '51', '99'][i];
          const cells = M.cellIndex(6, prov, codes);
          const names = new Map([['04', 'Almería'], ['28', 'Madrid'], ['51', 'Ceuta']]);
          out([M.hexValues(doc, 2019, cells, codes), M.figure(doc, 2020, '28'), M.figure(doc, 2020, 'ES'),
               M.order(doc, 2019, 'value', names, 'es-ES'), M.order(doc, 2019, 'name', names, 'es-ES'),
               M.bars(doc), M.bars(doc, '28').rows.map((r) => r.province)]);""")
        self.assertEqual(got[0], [None, 10.0, 100.0, 100.0, 2.0, None])
        self.assertEqual(got[1], {"days": 150, "employees": 3000, "rate": 50.0})
        self.assertEqual(got[2], {"days": 170, "employees": 4500, "rate": 37.78})
        self.assertEqual(got[3], ["28", "04", "51"])
        self.assertEqual(got[4], ["04", "51", "28"])
        # the complete years only: the partial one has its own bars
        self.assertEqual(got[5]["rows"], [{"year": 2019, "spain": 69.11, "province": None},
                                          {"year": 2020, "spain": 37.78, "province": None}])
        self.assertEqual(got[5]["top"], 69.11)
        self.assertEqual(got[6], [100.0, 50.0])

    def test_the_partial_year_is_compared_only_with_the_same_months(self):
        got = run("""out([M.samePeriod(doc, null, 'es-ES'), M.samePeriod(doc, '28', 'es-ES').rows.map((r) => [r.key, r.year, r.value]),
                         M.samePeriod({ ...doc, partial: { 2021: { ...doc.partial[2021], previous: undefined } } }).rows.length,
                         M.samePeriod({ ...doc, years: [2019, 2020], partial: {} })]);""")
        self.assertEqual(got[0], {"year": 2021, "months": {"from": "enero", "to": "abril", "one": False},
                                  "rows": [{"key": "ES", "year": 2021, "value": 21.56, "partial": True},
                                           {"key": "ES", "year": 2020, "value": 11.11, "partial": False}],
                                  "top": 21.56})
        self.assertEqual(got[1], [["ES", 2021, 21.56], ["ES", 2020, 11.11], ["28", 2021, 30.0]])
        self.assertEqual(got[2], 1)  # an edition without the same period: the partial year alone
        self.assertIsNone(got[3])

    def test_a_january_edition_names_one_month(self):
        jan = {"from": "2021-01", "to": "2021-01", "updated": "2021-02-07"}
        for lang, locale, label, start in (("es", "es-ES", "2021 (enero, provisional)", "En enero de 2021 se dejaron"),
                                           ("en", "en-GB", "2021 (January, provisional)", "In 2021, in January alone,")):
            got = run(f"""const d = {{ ...doc, partial: {{ 2021: {json.dumps(jan)} }} }};
                out([M.yearLabel(d, 2021, '{locale}'), M.prose(d, 2021, '{lang}', '{locale}'),
                     A.sameRows(d, '{locale}').title]);""", lang=lang)
            self.assertEqual(got[0], label)
            self.assertTrue(got[1].startswith(start), got[1])
            self.assertNotIn("–", got[1] + got[2])
            self.assertEqual(copy.web_problems(got[1], lang), [])

    def test_prose_follows_the_game_copy_rules_in_both_languages(self):
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"out(doc.years.map((y) => M.prose(doc, y, '{lang}', '{locale}')));", lang=lang)
            self.assertEqual(len(got), 3)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))
                    self.assertIn("España" if lang == "es" else "Spain", text)
        es = run("out(M.prose(doc, 2019, 'es', 'es-ES'));")
        self.assertEqual(es, "En 2019 se dejaron sin trabajar casi setenta jornadas por huelga por cada mil asalariados en España.")

    def test_the_real_years_follow_the_rules(self):
        if not BUILT.exists():
            self.skipTest("huelgas.json not built")
        real = BUILT.read_text()
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"const d = {real}; out(d.years.map((y) => M.prose(d, y, '{lang}', '{locale}')));", lang=lang)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))

    def test_the_advisor_section_shows_spain_only(self):
        got = run("""const s = A.sameRows(doc, 'es-ES');
          out([A.headline(doc), A.yearRows(doc).map((r) => [r.label, r.value, r.color]), M.BAR,
               [s.title, s.note, s.rows.map((r) => [r.label, r.value, r.color])]]);""")
        self.assertEqual(got[0], {"year": 2020, "days": 170, "rate": 37.78, "first": 2019, "last": 2020, "partial": 2021})
        # the complete years, plain; the partial year apart, hatched, against the same months of the year before
        self.assertEqual(got[1], [["2019", 69.11, got[2]], ["2020", 37.78, got[2]]])
        title, note, rows = got[3]
        self.assertEqual(title, "Los mismos meses: de enero a abril")
        self.assertIn("2020", note)
        self.assertEqual([r[:2] for r in rows], [["España · 2021", 21.56], ["España · 2020", 11.11]])
        self.assertTrue(rows[0][2].startswith("repeating-linear-gradient") and got[2] in rows[0][2])
        self.assertEqual(rows[1][2], got[2])

    def test_the_strings_avoid_the_banned_words(self):
        for part in ("es/huelgas.js", "en/huelgas.js"):
            text = (ROOT / "web/js/i18n" / part).read_text()
            self.assertIsNone(BANNED.search(text), part)
        for part in ("es/advisors.js", "en/advisors.js"):
            lines = [l for l in (ROOT / "web/js/i18n" / part).read_text().splitlines() if "adv.eco.strikes" in l]
            self.assertTrue(lines)
            self.assertIsNone(BANNED.search("\n".join(lines)), part)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or huelgas.json not built")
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
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['huelgas'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), fileL(n)), fitBounds: (...a) => fits.push(a),
                                  cam: {{ scale: 1 }}, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            let hashUpdates = 0, after = null;
            app.hash.update = () => hashUpdates++;
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            (await import('./web/js/ext/huelgas/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, key: app.keys.get('huelgas_anio').get(), loads,
                   same: els.get('[data-same]')?.innerHTML ?? null, icon: lens()?.icon ?? null,
                   painted: lens()?.values.filter((v) => v != null).length ?? null, heading: lens()?.heading ?? null,
                   after, group: app.lensById.get('huelgas').group, fits: fits.length,
                   hashUpdates, title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   prose: els.get('[data-prose]')?.textContent ?? null, bars: els.get('[data-bars]')?.innerHTML ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_on_the_default_year_after_the_affiliations(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=huelgas")
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["key"]), ("huelgas", "huelgas", ["huelgas"], None))
        self.assertEqual((got["after"], got["group"]), ("affiliates", "prosperity"))
        self.assertGreater(got["painted"], 5000)
        self.assertIn(str(doc["default_year"]), got["title"])
        self.assertIn("España", got["prose"])
        self.assertIn("rayada", (ROOT / "web/js/i18n/es/huelgas.js").read_text())
        self.assertNotIn("repeating-linear-gradient", got["bars"])  # the complete years only
        self.assertIn("repeating-linear-gradient", got["same"])  # the partial year apart, hatched
        self.assertEqual(got["icon"], "l-strike")

    def test_a_link_with_a_year_and_a_year_the_file_lacks(self):
        got = self.open("#lens=huelgas&huelgas_anio=2020")
        self.assertEqual(got["key"], "2020")
        self.assertIn("2020", got["title"])
        got = self.open("#lens=huelgas&huelgas_anio=1999")
        self.assertEqual(got["key"], None)
        self.assertGreaterEqual(got["hashUpdates"], 1)

    def test_the_partial_year_is_labelled(self):
        doc = json.loads(BUILT.read_text())
        y = next(iter(doc["partial"]))
        got = self.open(f"#lens=huelgas&huelgas_anio={y}")
        self.assertIn("provisional", got["title"])
        self.assertIn("provisional", got["heading"])
        got = self.open(f"#lens=huelgas&huelgas_anio={y}", lang="en")
        self.assertIn("provisional", got["title"])

    def test_switching_the_year_only_refreshes_the_lens(self):
        got = self.open("#lens=huelgas", """
            const before = app.refreshed, values = lens().values;
            app.keys.get('huelgas_anio').set('2021');
            var res = [app.refreshed - before, lens().values !== values];""")
        self.assertEqual(got["res"], [1, True])
        self.assertEqual(got["key"], "2021")

    def test_the_tooltip_adds_days_and_employees(self):
        doc = json.loads(BUILT.read_text())
        k = doc["years"].index(doc["default_year"])
        days = doc["provinces"]["28"]["days"][k]
        for lang, words in (("es", ("jornadas no trabajadas", "asalariados de media")), ("en", ("days not worked", "employees on average"))):
            got = self.open("#lens=huelgas", """
                const i = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '28');
                var res = lens().tip(i);""", lang=lang)
            self.assertEqual(len(got["res"]), 2)
            self.assertIn(words[0], got["res"][0])
            self.assertIn(words[1], got["res"][1])
            self.assertTrue(re.sub(r"\D", "", got["res"][0]).startswith(str(days)))

    def test_the_tooltip_says_a_derived_figure_is_calculated(self):
        got = self.open("#lens=huelgas&huelgas_anio=2020", """
            const i = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '26');
            const j = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '28');
            var res = [lens().tip(i)[0], lens().tip(j)[0]];""")
        self.assertTrue(got["res"][0].endswith("(cifra calculada)"), got["res"])
        self.assertNotIn("calculada", got["res"][1])

    def test_play_from_the_default_year_goes_through_more_than_one_year(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=huelgas", """
            const seen = [];
            globalThis.addEventListener = () => {}; globalThis.removeEventListener = () => {};
            const realSet = globalThis.setTimeout;
            globalThis.setTimeout = (f) => realSet(() => { f(); seen.push(els.get('.lens-panel-head h2').textContent); }, 0);
            els.get('[data-play]').onclick();
            for (let i = 0; i < 40; i++) await tick();
            globalThis.setTimeout = realSet;
            var res = { seen: [...new Set(seen)], playing: els.get('[data-play]').attrs['aria-pressed'] };""")
        seen = got["res"]["seen"]
        self.assertGreater(len(seen), 2, got["res"])
        self.assertIn(str(doc["years"][0]), seen[0])  # from the first year
        self.assertIn(str(doc["years"][-1]), seen[-1])  # to the last
        self.assertEqual(got["res"]["playing"], "false")

    def test_play_steps_the_years_and_stopping_writes_the_year(self):
        doc = json.loads(BUILT.read_text())
        first = doc["years"][0]
        got = self.open(f"#lens=huelgas&huelgas_anio={first}", """
            const on = {};
            globalThis.addEventListener = (type, f) => (on[type] = f); globalThis.removeEventListener = (type) => delete on[type];
            els.get('[data-play]').onclick(); await tick(); await tick();
            const playing = els.get('[data-play]').attrs['aria-pressed'];
            on.keydown({ target: { closest: () => null } });
            var res = { playing, stopped: els.get('[data-play]').attrs['aria-pressed'], year: app.keys.get('huelgas_anio').get() };""")
        self.assertEqual((got["res"]["playing"], got["res"]["stopped"]), ("true", "false"))
        self.assertEqual(got["res"]["year"], str(doc["years"][1]))

    def test_a_province_click_flies_there_and_adds_its_bars(self):
        for phone in (False, True):
            got = self.open("#lens=huelgas", f"""
                app.phone = {json.dumps(phone)};
                const p = app.dockEl.querySelector('[data-provinces]');
                p.onclick({{ target: {{ closest: (s) => (s === '[data-code]' ? {{ dataset: {{ code: '20' }} }} : null) }} }});
                var res = [els.get('[data-bars-h]').textContent, (els.get('[data-bars]').innerHTML.match(/wk-bar/g) || []).length,
                           els.get('[data-same]').innerHTML.includes('Gipuzkoa'), els.get('[data-bars-h]').scrolled];""")
            self.assertEqual(got["fits"], 1)
            self.assertIn("Gipuzkoa", got["res"][0])
            doc = json.loads(BUILT.read_text())
            self.assertEqual(got["res"][1], 2 * (len(doc["years"]) - len(doc["partial"])))
            self.assertEqual(got["res"][2], bool(doc["partial"]))
            # on a phone the bars are above the list: the tap brings them into view
            self.assertEqual(got["res"][3], 1 if phone else 0)

    def test_no_sentence_names_a_province_at_either_end(self):
        got = self.open("#lens=huelgas")
        names = {s["name"] for s in json.loads((ROOT / "sites/es/data/world.json").read_text())["states"]}
        self.assertFalse([n for n in names if n in got["prose"]])

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        got = self.open("#lens=huelgas", "var res = [app.dockEl.innerHTML, els.get('[data-bars]').innerHTML, els.get('[data-provinces]').innerHTML, els.get('[data-exact]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")

    def test_back_to_a_link_without_the_lens_leaves_the_mode_alone(self):
        got = self.open("#juego=1", """
            app.keys.get('huelgas_anio').set(null);
            for (let i = 0; i < 5; i++) await tick();
            var res = [app.mode, app.state.lens?.id ?? null];""")
        self.assertEqual(got["res"], [None, None])


if __name__ == "__main__":
    unittest.main()
