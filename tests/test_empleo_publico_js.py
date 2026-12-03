"""The public employees lens in the browser: the rules (web/js/ext/empleoPublico/model.js) on a made-up file, Spain's
sentences in both languages against the game-copy rules (DECISIONS A128/A129) and a list of ranking words, and the
extension (web/js/ext/empleoPublico/index.js) installed on Spain's data and opened from links: the default view, the view
in the URL, the tooltip, a view switch that only refreshes the lens, a province click; and the Economy advisor's
section rules. Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unicodedata
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/empleo_publico.json"
# Ranking and judgement wording the sentences never use (E565).
BANNED = re.compile(r"la que más|la que menos|\bsobra|\bfalta|\bmayor\b|\bmenor\b|\bmost staffed\b|\btoo many\b|"
                    r"\btoo few\b|\bhighest\b|\blowest\b|\bworst\b|\bbest\b", re.IGNORECASE)


def block(pop, estado, comunidad, local, uni):
    total = estado + comunidad + local + uni
    fn = {"ministerios": estado, "ffaa": 0, "guardia_civil": 0, "policia_nacional": 0, "tribunales": 0,
          "sanidad": comunidad // 2, "docencia": comunidad - comunidad // 2, "general": 0, "justicia": 0, "policia": 0,
          "ayuntamientos": local, "diputaciones": 0, "universidades": uni}
    r = lambda n: round(n / pop * 1000, 1)  # noqa: E731
    return {"pop": pop, "total": total, "rate": r(total),
            "groups": {"estado": estado, "comunidad": comunidad, "local": local, "universidades": uni},
            "rates": {"estado": r(estado), "comunidad": r(comunidad), "local": r(local), "universidades": r(uni)},
            "functions": fn,
            "types": {"carrera": total, "laboral": 0, "otro": 0}}


# Three provinces of a made-up file: Zamora (49), Ávila (05), Madrid (28); 10 people abroad.
PROVS = {"49": block(10_000, 100, 400, 200, 0), "05": block(20_000, 300, 900, 100, 0),
         "28": block(100_000, 2000, 2500, 500, 1000)}
SPAIN_BLOCK = block(130_000, 2410, 3800, 800, 1000)
DOC = {"edition": "2026-01", "views": ["todas", "estado", "comunidad", "local"], "abroad": 10,
       "groups": ["estado", "comunidad", "local", "universidades"],
       "functions": {"estado": ["ministerios", "ffaa", "guardia_civil", "policia_nacional", "tribunales"],
                     "comunidad": ["sanidad", "docencia", "general", "justicia", "policia"],
                     "local": ["ayuntamientos", "diputaciones"], "universidades": ["universidades"]},
       "provinces": PROVS, "spain": SPAIN_BLOCK,
       "share_words": {"estado": "más o menos una de cada tres", "comunidad": "casi la mitad",
                       "local": "más o menos una de cada diez", "universidades": "más o menos una de cada ocho"},
       "domain": {"todas": [60, 80], "estado": [10, 20], "comunidad": [25, 45], "local": [5, 20]},
       "population": {"date": "2026-01-01", "label": "Definitivo"}}
NAMES = {"49": "Zamora", "05": "Ávila", "28": "Madrid"}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['empleo_publico'] } }, null);
const M = await import('./web/js/ext/empleoPublico/model.js');
const A = await import('./web/js/ext/advisors/views/economyStaff.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = """ + json.dumps(DOC, ensure_ascii=False) + ";\nconst names = new Map(" + json.dumps(list(NAMES.items()), ensure_ascii=False) + ");\n"


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", HEAD.replace("__LANG__", json.dumps(lang)) + body],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_views_and_hash(self):
        got = run("""out([['todas', 'estado', 'local', 'universidades', 'x', null].map((v) => M.parseView(v, doc)),
                         ['todas', 'comunidad'].map(M.hashOf)]);""")
        self.assertEqual(got[0], ["todas", "estado", "local", None, None, None])
        self.assertEqual(got[1], [None, "comunidad"])

    def test_the_universities_view_does_not_exist(self):
        got = run("out([M.parseView('universidades', doc), doc.views.includes('universidades')]);")
        self.assertEqual(got, [None, False])

    def test_hex_values_by_province_for_each_view(self):
        got = run("""const codes = Object.keys(doc.provinces);
          const prov = (i) => [null, '49', '05', '28', '28', '99'][i];
          const cells = M.cellIndex(6, prov, codes);
          out(doc.views.map((v) => M.hexValues(doc, v, cells, codes)));""")
        p = PROVS
        for k, view in enumerate(DOC["views"]):
            rate = (lambda c: p[c]["rate"]) if view == "todas" else (lambda c, v=view: p[c]["rates"][v])
            self.assertEqual(got[k], [None, rate("49"), rate("05"), rate("28"), rate("28"), None], view)

    def test_the_province_list_is_by_name(self):
        got = run("out([M.byName(doc, names, 'es-ES'), M.byName(doc, names, 'en-GB')]);")
        self.assertEqual(got, [["05", "28", "49"], ["05", "28", "49"]])

    def test_the_stacked_bar_adds_up_to_the_rate(self):
        got = run("out([M.segments(doc.provinces['28'], M.barTop(doc)), M.barTop(doc)]);")
        segs, top = got
        self.assertEqual([s["group"] for s in segs], ["estado", "comunidad", "local", "universidades"])
        self.assertAlmostEqual(sum(s["value"] for s in segs), 60.0)
        self.assertEqual(top, max(p["rate"] for p in PROVS.values()))
        self.assertAlmostEqual(sum(s["width"] for s in segs), 100 * 60.0 / top)

    def test_the_bar_takes_the_files_rates(self):
        got = run("""const b = { ...doc.provinces['28'], rates: { estado: 1.5, comunidad: 2, local: null, universidades: 3 } };
          out(M.segments(b, 10).map((s) => [s.value, s.width]));""")
        self.assertEqual(got, [[1.5, 15], [2, 20], [0, 0], [3, 30]])

    def test_sentences_follow_the_copy_rules(self):
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"out([...M.prose(doc, '{lang}', '{locale}'), M.provinceProse(doc, '49', 'Zamora', '{lang}')]);",
                      lang=lang)
            self.assertEqual(len(got), 4)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))
            self.assertFalse([n for n in NAMES.values() if any(n in s for s in got[:3])])
        es = run("out([...M.prose(doc, 'es', 'es-ES'), M.provinceProse(doc, '49', 'Zamora', 'es')]);")
        self.assertEqual(es, ["En enero de 2026 trabajaban para las administraciones públicas unas ocho mil personas.",
                              "Son más de sesenta por cada mil habitantes.",
                              "Casi la mitad trabaja para las comunidades autónomas fuera de sus universidades, la "
                              "mayoría en sanidad y enseñanza.",
                              "En Zamora trabajan para las administraciones setenta personas por cada mil habitantes."])

    def test_millions_take_de_and_the_largest_group_leads(self):
        got = run("""const big = { ...doc, spain: { ...doc.spain, total: 3071725, groups: { ...doc.spain.groups, estado: 9e6 } } };
          out([M.prose(big, 'es', 'es-ES')[0], M.prose(big, 'es', 'es-ES')[2], M.prose(big, 'en', 'en-GB')[0]]);""")
        self.assertEqual(got[0], "En enero de 2026 trabajaban para las administraciones públicas más de tres millones de personas.")
        self.assertEqual(got[1], "Más o menos una de cada tres trabaja para el Estado fuera de sus universidades.")
        en = run("""const big = { ...doc, spain: { ...doc.spain, total: 3071725 } };
          out(M.prose(big, 'en', 'en-GB')[0]);""", lang="en")
        self.assertEqual(en, "In January 2026 over three million people worked for the public administrations.")

    def test_the_majority_clause_follows_the_data(self):
        got = run("""const f = { ...doc.spain.functions, sanidad: 100, docencia: 100 };
          const d = { ...doc, spain: { ...doc.spain, functions: f } };
          out([M.healthEducationMost(doc), M.healthEducationMost(d), M.prose(d, 'es', 'es-ES')[2]]);""")
        self.assertEqual(got, [True, False,
                               "Casi la mitad trabaja para las comunidades autónomas fuera de sus universidades."])

    def test_the_share_sentence_and_labels_say_the_universities_are_apart(self):
        # the share is our grouping's (E566), not the bulletin's sector total: the words say so (es and en)
        for lang, words, labels in (("es", "fuera de sus universidades", "sin universidades"),
                                    ("en", "outside", "without its universities")):
            got = run("""const big = (g) => ({ ...doc, spain: { ...doc.spain, groups: { ...doc.spain.groups, [g]: 9e6 } } });
              out([M.prose(big('estado'), LANG, 'es-ES')[2], M.prose(doc, LANG, 'es-ES')[2],
                   A.groupRows(doc).map((r) => r.label)]);""", lang=lang)
            self.assertIn(words, got[0])
            self.assertIn(words, got[1])
            self.assertTrue(all(labels in label for label in got[2][:2]), got[2])
            self.assertFalse(any(labels in label for label in got[2][2:]), got[2])

    def test_the_advisor_section_shows_spain_only(self):
        got = run("out([A.headline(doc), A.groupRows(doc).map((r) => [r.key, r.text, r.color.startsWith('repeating')])]);")
        self.assertEqual(got[0], {"total": 8010, "rate": SPAIN_BLOCK["rate"], "abroad": 10})
        self.assertEqual([r[0] for r in got[1]], ["estado", "comunidad", "local", "universidades"])
        self.assertEqual(got[1][1][1], "47,4 %")
        self.assertEqual([r[2] for r in got[1]], [False, False, False, True])
        en = run("out(A.groupRows(doc).map((r) => r.text));", lang="en")
        self.assertEqual(en[1], "47.4%")

    def test_the_real_file_follows_the_rules(self):
        if not BUILT.exists():
            self.skipTest("empleo_publico.json not built")
        real = BUILT.read_text()
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"""const d = {real}; const s = M.prose(d, '{lang}', '{locale}');
                out([...s, ...Object.keys(d.provinces).map((c) => M.provinceProse(d, c, 'X', '{lang}'))]);""", lang=lang)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))
        es = run(f"const d = {real}; out(M.prose(d, 'es', 'es-ES'));")
        self.assertEqual(es[0], "En enero de 2026 trabajaban para las administraciones públicas más de tres millones de personas.")
        self.assertEqual(es[2], "Cerca del 57 % trabaja para las comunidades autónomas fuera de sus universidades, la "
                                "mayoría en sanidad y enseñanza.")
        d = json.loads(real)
        self.assertEqual(round(100 * d["spain"]["groups"]["comunidad"] / d["spain"]["total"]), 57)

    def test_the_strings_avoid_the_banned_words(self):
        for part in ("es/empleoPublico.js", "en/empleoPublico.js"):
            text = (ROOT / "web/js/i18n" / part).read_text()
            # the caveat the licence's no-distortion rule asks for says how many «harían falta»: it is not a verdict
            text = text.replace("most of them in health", "").replace("cuántas harían falta", "")
            self.assertIsNone(BANNED.search(text), part)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or empleo_publico.json not built")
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
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['empleo_publico'] }} }}, null);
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
            (await import('./web/js/ext/empleoPublico/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            out({{ mode: app.mode, lens: lens()?.id ?? null, key: app.keys.get('empleo_admin').get(), loads,
                   painted: lens()?.values.filter((v) => v != null).length ?? null, heading: lens()?.heading ?? null,
                   domain: lens()?.domain ?? null, after, group: app.lensById.get('empleo_publico').group, fits: fits.length,
                   hashUpdates, title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   prose: els.get('[data-prose]')?.innerHTML ?? null, picked: els.get('[data-picked]')?.textContent ?? null,
                   provinces: els.get('[data-provinces]')?.innerHTML ?? null, exact: els.get('[data-exact]')?.innerHTML ?? null,
                   dock: app.dockEl?.innerHTML ?? null, res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_on_all_staff_after_the_payment_period(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=empleo_publico")
        self.assertEqual((got["mode"], got["lens"], got["loads"], got["key"]),
                         ("empleo_publico", "empleo_publico", ["empleo_publico"], None))
        self.assertEqual((got["after"], got["group"]), ("payment_period", "hacienda"))
        self.assertGreater(got["painted"], 5000)
        self.assertEqual(got["domain"], doc["domain"]["todas"])
        self.assertIn("Todas", got["title"])
        self.assertIn("más de tres millones de personas", got["prose"])
        self.assertNotIn("universidades", re.findall(r'data-view="([^"]*)"', got["dock"]))

    def test_a_link_with_a_view_and_a_view_the_file_lacks(self):
        doc = json.loads(BUILT.read_text())
        got = self.open("#lens=empleo_publico&empleo_admin=estado")
        self.assertEqual(got["key"], "estado")
        self.assertEqual(got["domain"], doc["domain"]["estado"])
        self.assertIn("Estado", got["heading"])
        got = self.open("#lens=empleo_publico&empleo_admin=universidades")
        self.assertEqual(got["key"], None)
        self.assertGreaterEqual(got["hashUpdates"], 1)

    def test_switching_the_view_only_refreshes_the_lens(self):
        got = self.open("#lens=empleo_publico", """
            const before = app.refreshed, values = lens().values;
            app.keys.get('empleo_admin').set('local');
            var res = [app.refreshed - before, lens().values !== values];""")
        self.assertEqual(got["res"], [1, True])
        self.assertEqual(got["key"], "local")

    def test_a_chip_switches_the_view(self):
        got = self.open("#lens=empleo_publico", """
            app.dockEl.querySelector('[data-views]').onclick({ target: { closest: (s) => (s === '[data-view]' ? { dataset: { view: 'comunidad' } } : null) } });
            var res = app.keys.get('empleo_admin').get();""")
        self.assertEqual(got["res"], "comunidad")

    def test_the_tooltip_adds_people_and_the_split(self):
        doc = json.loads(BUILT.read_text())
        total = doc["provinces"]["42"]["total"]
        for lang, words in (("es", ("personas trabajan en Soria para", "Estado")),
                            ("en", ("people work in Soria for", "State"))):
            got = self.open("#lens=empleo_publico", """
                const i = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '42');
                var res = lens().tip(i);""", lang=lang)
            self.assertEqual(len(got["res"]), 2)
            self.assertIn(words[0], got["res"][0])
            self.assertTrue(got["res"][1].startswith(words[1]))
            self.assertTrue(re.sub(r"\D", "", got["res"][0]).startswith(str(total)))

    def test_the_list_shows_the_views_rate(self):
        doc = json.loads(BUILT.read_text())
        val = lambda html, code: re.search(rf'data-code="{code}".*?<span class="wk-val">([^<]*)<', html, re.S).group(1)  # noqa: E731
        for view, want in (("todas", f"{doc['provinces']['51']['rate']:.1f}"),
                           ("estado", f"{doc['provinces']['51']['rates']['estado']:.1f}"), ("local", "—")):
            with self.subTest(view):
                got = self.open(f"#lens=empleo_publico&empleo_admin={view}")
                self.assertEqual(val(got["provinces"], "51"), want.replace(".", ","))
        got = self.open("#lens=empleo_publico", """
            app.keys.get('empleo_admin').set('comunidad');
            var res = els.get('[data-provinces]').innerHTML;""")
        self.assertEqual(val(got["res"], "15"), f"{doc['provinces']['15']['rates']['comunidad']:.1f}".replace(".", ","))

    def test_ceuta_and_melilla_have_no_figure_in_the_local_view(self):
        got = self.open("#lens=empleo_publico&empleo_admin=local", """
            const i = app.w.raw.owner.findIndex((o) => o >= 0 && app.w.raw.states[o].fips === '51');
            var res = [lens().tip(i), lens().values[i], lens().no_data?.includes(i) ?? false];""")
        tip, value, blank = got["res"]
        self.assertEqual((value, blank), (None, True))
        self.assertEqual(len(tip), 3)
        self.assertIn("Sin personal local en el boletín", tip[2])
        got = self.open("#lens=empleo_publico", "var res = lens().no_data;")
        self.assertIsNone(got["res"])

    def test_the_bar_key_shows_on_every_width(self):
        # .pk-key hides above 700 px, where the map legend shows the ramp; the groups' key must not be inside one
        got = self.open("#lens=empleo_publico")
        key = re.search(r'<div class="([^"]*)" data-bar-key>(.*?)</div></div>', got["dock"], re.S)
        self.assertIsNotNone(key)
        self.assertNotIn("pk-key", key.group(1).split())
        self.assertEqual(len(re.findall(r'class="pk-cat"', key.group(2))), 4)
        self.assertIn("Universidades", key.group(2))

    def test_the_provinces_are_listed_by_name_and_a_click_flies_there(self):
        got = self.open("#lens=empleo_publico", """
            const p = app.dockEl.querySelector('[data-provinces]');
            p.onclick({ target: { closest: (s) => (s === '[data-code]' ? { dataset: { code: '42' } } : null) } });""")
        self.assertEqual(got["fits"], 1)
        listed = re.findall(r'data-code="(\d\d)"', got["provinces"])
        self.assertEqual(len(listed), 52)
        world = json.loads((ROOT / "sites/es/data/world.json").read_text())
        name = {s["fips"]: s["name"] for s in world["states"]}
        shown = [name[c] for c in listed]
        fold = lambda s: unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()  # noqa: E731
        self.assertEqual(shown, sorted(shown, key=fold))
        self.assertEqual(got["picked"], "En Soria trabajan para las administraciones más de noventa personas por cada "
                                        "mil habitantes.")
        self.assertIn("Soria", got["exact"])

    def test_no_sentence_names_a_province(self):
        got = self.open("#lens=empleo_publico")
        names = {s["name"] for s in json.loads((ROOT / "sites/es/data/world.json").read_text())["states"]}
        self.assertFalse([n for n in names if n in got["prose"]])

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        got = self.open("#lens=empleo_publico", "var res = [app.dockEl.innerHTML, els.get('[data-provinces]').innerHTML, els.get('[data-exact]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")

    def test_back_to_a_link_without_the_lens_leaves_the_mode_alone(self):
        got = self.open("#juego=1", """
            app.keys.get('empleo_admin').set(null);
            for (let i = 0; i < 5; i++) await tick();
            var res = [app.mode, app.state.lens?.id ?? null];""")
        self.assertEqual(got["res"], [None, None])


if __name__ == "__main__":
    unittest.main()
