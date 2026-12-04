"""«Bodas del mes» in the browser: the rules (web/js/ext/bodas/model.js) on a made-up file, every sentence of the panel
for 12 months × 3 forms × 2 languages against the game-copy rules (DECISIONS A128/A129, A253) and a list of banned
words, and the extension (web/js/ext/bodas/index.js) installed on Spain's data and opened from links: the month and
form in the URL, the lens's place after «Bodas religiosas», the provinces left blank, a form switch that only refreshes
the lens, and the month links. Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/bodas.json"
# Words that would judge a place by how it marries (E350, A253).
BANNED = re.compile(r"devot|piados|católic|catolic|laic|secular|tradicional|\bpeor|\bmejor|récord|\bdevout|\bpious|"
                    r"\bworst\b|\bbest\b|\brecord\b", re.IGNORECASE)

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
# Three provinces of a made-up 2025: Almería (04) with 365 weddings, one a day; A Coruña (15) with a big August;
# Ceuta (51) with 60 religious weddings, under min_year. Spain is their sum.
ALMERIA = {"total": DAYS, "civil": [d - 1 for d in DAYS], "religious": [1] * 12}
CORUNA = {"total": [10] * 7 + [130] + [10] * 4, "civil": [5] * 7 + [70] + [5] * 4, "religious": [5] * 7 + [60] + [5] * 4}
CEUTA = {"total": [20] * 12, "civil": [15] * 12, "religious": [5] * 12}
DOC = {
    "year": 2025, "days": DAYS, "forms": ["total", "civil", "religious"], "min_year": 120, "domain": [0.5, 2],
    "provinces": {"04": ALMERIA, "15": CORUNA, "51": CEUTA},
    "nation": {k: [a + b + c for a, b, c in zip(ALMERIA[k], CORUNA[k], CEUTA[k])] for k in ALMERIA},
    "non_resident": {k: [0] * 12 for k in ALMERIA},
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['bodas'] } }, null);
const M = await import('./web/js/ext/bodas/model.js');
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
    def test_the_index_is_weddings_per_day_over_the_year_s_mean_per_day(self):
        got = run("""out([M.index(doc.provinces['04'].total, doc.days, 2), M.index(doc.provinces['04'].total, doc.days, 8),
                         M.index(doc.provinces['15'].total, doc.days, 8), M.index([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], doc.days, 1),
                         M.index([10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10], doc.days, 2)]);""")
        # one wedding a day all year: every month, February too, is a mean day
        self.assertAlmostEqual(got[0], 1)
        self.assertAlmostEqual(got[1], 1)
        self.assertAlmostEqual(got[2], (130 / 31) / (240 / 365))
        self.assertIsNone(got[3])
        # the same count every month: February's shorter month gives it more weddings per day
        self.assertAlmostEqual(got[4], (10 / 28) / (120 / 365))
        self.assertGreater(got[4], 1)

    def test_hex_values_leave_out_small_provinces_and_hexes_outside_them(self):
        got = run("""out([M.hexValues(doc, 'total', 8, [null, '04', '15', '15', '51', '99']),
                         M.hexValues(doc, 'religious', 8, [null, '04', '15', '51'])]);""")
        self.assertIsNone(got[0][0])
        self.assertAlmostEqual(got[0][1], 1)
        self.assertEqual(got[0][2], got[0][3])
        self.assertGreater(got[0][2], 2)
        self.assertAlmostEqual(got[0][4], (20 / 31) / (240 / 365))
        self.assertIsNone(got[0][5])  # a code bodas.json does not have
        # 12 religious weddings in Almería and 60 in Ceuta: under min_year; A Coruña's 115 too
        self.assertEqual(got[1], [None, None, None, None])

    def test_strip_bars_and_their_cool_tones(self):
        got = run("out(M.stripBars(doc, 'total'));")
        self.assertEqual(len(got), 12)
        self.assertEqual(got[7]["bar"], 1)  # August is Spain's top month per day
        self.assertEqual(got[7]["tone"], None)
        self.assertEqual(got[0]["tone"], "below")  # the map's cool colour, never the red-brown of a fall
        perDay = [n / d for n, d in zip(DOC["nation"]["total"], DAYS)]
        self.assertAlmostEqual(got[1]["bar"], perDay[1] / perDay[7])

    def test_extremes_skip_small_provinces_and_break_ties_by_name(self):
        got = run("""const names = new Map([['04', 'Almería'], ['15', 'A Coruña'], ['51', 'Ceuta'], ['99', 'Zeta'], ['98', 'Ávila']]);
          const tie = { ...doc, provinces: { ...doc.provinces, 99: doc.provinces['04'], 98: doc.provinces['04'] } };
          out([M.extremes(doc, 'total', 8, names, 'es-ES', 2), M.extremes(doc, 'religious', 8, names),
               M.extremes(tie, 'total', 1, names, 'es-ES', 5).bottom.map((r) => r.code)]);""")
        self.assertEqual([r["code"] for r in got[0]["top"]], ["15", "04"])
        self.assertEqual([r["code"] for r in got[0]["bottom"]], ["51", "04"])  # Ceuta's August is just under a mean day
        self.assertNotIn("51", [r["code"] for r in got[0]["top"]])
        self.assertEqual(got[1], {"top": [], "bottom": []})
        # A Coruña's January is the lowest, then Ceuta's; Almería and its two copies tie at 1 and go by name
        self.assertEqual(got[2], ["15", "51", "04", "98", "99"])

    def test_extremes_list_every_province_tied_with_the_last_one(self):
        got = run("""const names = new Map([['04', 'Almería'], ['15', 'A Coruña'], ['51', 'Ceuta'], ['99', 'Zeta'], ['98', 'Ávila']]);
          const tie = { ...doc, provinces: { ...doc.provinces, 99: doc.provinces['04'], 98: doc.provinces['04'] } };
          const e3 = M.extremes(tie, 'total', 1, names, 'es-ES', 3), e1 = M.extremes(tie, 'total', 1, names, 'es-ES', 1);
          out([e3.bottom.map((r) => r.code), e1.top.map((r) => r.code), e1.bottom.map((r) => r.code)]);""")
        self.assertEqual(got[0], ["15", "51", "04", "98", "99"])  # Almería ties with Ávila and Zeta: none is dropped
        self.assertEqual(got[1], ["04", "98", "99"])
        self.assertEqual(got[2], ["15"])

    def test_level_reads_the_index_at_one_decimal(self):
        got = run("out([0.94, 0.95, 0.98, 1, 1.04, 1.05, 1.5, 0].map(M.level));")
        self.assertEqual(got, [-1, 0, 0, 0, 0, 1, 1, -1])

    def test_a_month_within_rounding_of_a_mean_day_is_as_many(self):
        # Ceuta alone: twenty weddings every month, so August's 31 days give 0.98, which the panel shows as 1.0
        got = run("""const d = { ...doc, nation: doc.provinces['51'] };
          out([M.index(d.nation.total, d.days, 8), M.prose(d, 'total', 8, 'es', 'es-ES')[1], M.stripBars(d, 'total')[7].tone]);""")
        self.assertAlmostEqual(got[0], (20 / 31) / (240 / 365))
        self.assertEqual(got[1], "En España, un día de agosto tuvo de media tantas bodas como un día medio del año.")
        self.assertIsNone(got[2])

    def test_the_lens_note_says_what_grey_means_only_when_a_province_is_grey(self):
        es = run("out([M.lensNote(doc, 'total'), M.lensNote(doc, 'religious')]);")
        self.assertEqual(es[0], "Cuenta los días de cada mes, no los sábados: febrero no sale bajo por ser corto.")
        self.assertTrue(es[1].endswith(" Gris: menos de 120 bodas religiosas al año."), es[1])
        en = run("out(M.lensNote(doc, 'religious'));", lang="en")
        self.assertTrue(en.endswith(" Grey: fewer than 120 religious weddings a year."), en)

    def test_form_in_the_url_round_trips(self):
        got = run("""out([M.FORMS.map((f) => M.formHash(f)), M.FORMS.map((f) => M.parseForm(M.formHash(f))),
                         M.parseForm('nada'), M.parseForm(null)]);""")
        self.assertEqual(got, [[None, "civiles", "religiosas"], ["total", "civil", "religious"], "total", "total"])

    def test_prose_says_one_figure_each_and_ranks_no_province(self):
        es = run("out([M.prose(doc, 'total', 8, 'es', 'es-ES'), M.prose(doc, 'religious', 8, 'es', 'es-ES')]);")
        self.assertEqual(es[0], ["En agosto de 2025 se celebró más del 21 % de las bodas del año.",
                                 "En España, un día de agosto tuvo de media más bodas que un día medio del año.",
                                 "Agosto supera la media diaria del año en una provincia."])
        self.assertEqual(len(es[1]), 4)
        self.assertEqual(es[1][2], "En ninguna provincia supera agosto la media diaria del año.")
        self.assertEqual(es[1][3], "En agosto, más del 36 % de las bodas fueron religiosas.")
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"""out(M.FORMS.flatMap((f) => Array.from({{ length: 12 }}, (_, k) => M.prose(doc, f, k + 1, '{lang}', '{locale}')).flat()));""",
                      lang=lang)
            self.assertEqual(len(got), 12 * 3 * 3 + 12)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))
                    self.assertNotIn("{", text)

    def test_tooltip_facts(self):
        got = run("out([M.facts(doc, 'total', 8, '15'), M.facts(doc, 'religious', 1, '51'), M.facts(doc, 'total', 1, '99')]);")
        self.assertEqual(got[0]["n"], 130)
        self.assertAlmostEqual(got[0]["share"], 130 / 240)
        self.assertAlmostEqual(got[0]["religious"], 60 / 130)
        self.assertFalse(got[0]["few"])
        self.assertTrue(got[1]["few"])
        self.assertIsNone(got[2])

    def test_the_real_file_follows_the_rules(self):
        if not BUILT.exists():
            self.skipTest("bodas.json not built")
        real = BUILT.read_text()
        for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
            got = run(f"""const d = {real};
                out(M.FORMS.flatMap((f) => Array.from({{ length: 12 }}, (_, k) => M.prose(d, f, k + 1, '{lang}', '{locale}')).flat()));""",
                      lang=lang)
            for text in got:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(copy.web_problems(text, lang), [])
                    self.assertIsNone(BANNED.search(text))

    def test_the_strings_avoid_the_banned_words(self):
        for part in ("es/bodas.js", "en/bodas.js"):
            text = (ROOT / "web/js/i18n" / part).read_text()
            self.assertIsNone(BANNED.search(text), part)


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or bodas.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(SPAIN + f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['bodas', 'fiestas', 'clima'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const loads = [];
            let after = null, flown = 0;
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            const load = app.loadData;
            Object.assign(app, {{ loadData: async (n) => (loads.push(n), load(n)), cam: {{ scale: 1 }},
                                  fitBounds: () => flown++, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            for (const ext of ['fiestas', 'clima', 'bodas']) (await import(`./web/js/ext/${{ext}}/index.js`)).install(app);
            app.extensions = []; app.emit('extensions', []);
            const lens = () => app.lensById.get('bodas_mes');
            const dock = () => app.dockEl;
            const cell = (code) => w.raw.owner.findIndex((o) => o >= 0 && w.raw.states[o].fips === code);
            for (let i = 0; i < 6; i++) await tick();
            {then}
            for (let i = 0; i < 6; i++) await tick();
            const v = (code) => lens().values[cell(code)];
            out({{ mode: app.mode, lens: app.state.lens?.id ?? null, after, group: lens().group, loads,
                   month: M.monthState(app).month, key: app.keys.get('bodas').get(), mes: app.keys.get('mes').get(),
                   coruna: v('15'), ourense: v('32'), madrid: v('28'), ceuta: v('51'), zamora: v('49'),
                   blank: [...new Set(w.raw.states.map((s) => s.fips))].filter((c) => cell(c) >= 0 && lens().values[cell(c)] == null).length,
                   tipCeuta: lens().tip(cell('51')), refreshed: app.refreshed, heading: lens().heading, flown,
                   prose: dock()?.querySelector('[data-prose]').innerHTML ?? null,
                   links: dock()?.querySelector('[data-links]').innerHTML ?? null,
                   top: dock()?.querySelector('[data-top]').innerHTML ?? null, note: lens().note,
                   bottom: dock()?.querySelector('[data-bottom]').innerHTML ?? null,
                   extNote: dock()?.querySelector('[data-ext-note]').textContent ?? null, extra: globalThis.__extra ?? null }});
        """)

    def test_a_link_opens_the_month_with_galicia_warm_and_madrid_cool(self):
        got = self.open("#lens=bodas_mes&mes=8")
        self.assertEqual((got["mode"], got["lens"], got["month"], got["mes"]), ("bodas", "bodas_mes", 8, "8"))
        self.assertEqual((got["after"], got["group"]), ("religious_weddings", "faith"))
        self.assertEqual(got["loads"].count("bodas"), 1)
        self.assertGreater(got["coruna"], 1)
        self.assertGreater(got["ourense"], 1)
        self.assertLess(got["madrid"], 1)
        self.assertIsNone(got["key"])  # all weddings: left out of the URL
        self.assertEqual(got["blank"], 0)
        self.assertIn("agosto", got["heading"])
        self.assertIn("Fiestas de agosto", got["links"])
        self.assertIn("Clima de agosto", got["links"])
        self.assertIn("<p>En agosto de 2025 se celebró", got["prose"])

    def test_the_religious_tab_leaves_small_provinces_blank_and_says_why(self):
        got = self.open("#lens=bodas_mes&mes=8&bodas=religiosas")
        self.assertEqual(got["key"], "religiosas")
        self.assertIsNone(got["ceuta"])
        self.assertIsNone(got["zamora"])
        self.assertEqual(got["blank"], 11)
        self.assertTrue(any(line.startswith("Menos de 120 al año") for line in got["tipCeuta"]), got["tipCeuta"])
        self.assertTrue(got["tipCeuta"][0].endswith("de las del año"), got["tipCeuta"])
        self.assertIn("religiosas", got["heading"].lower())
        self.assertIn("Gris: menos de 120 bodas religiosas al año.", got["note"])
        self.assertEqual(got["extNote"], "Entre las provincias con al menos 120 bodas religiosas al año; las demás salen en gris "
                                         "en el mapa.")

    def test_all_weddings_leave_no_grey_and_the_note_does_not_mention_it(self):
        got = self.open("#lens=bodas_mes&mes=8")
        self.assertNotIn("Gris", got["note"])
        self.assertNotIn("gris", got["extNote"])

    def test_a_tie_at_zero_lists_every_province_and_says_no_weddings(self):
        d = json.loads(BUILT.read_text())
        zero = [c for c, p in d["provinces"].items() if sum(p["religious"]) >= d["min_year"] and p["religious"][0] == 0]
        got = self.open("#lens=bodas_mes&mes=1&bodas=religiosas")
        self.assertGreaterEqual(len(zero), 3)
        self.assertEqual(got["bottom"].count("<li>"), len(zero))
        self.assertEqual(got["bottom"].count("ninguna boda religiosa"), len(zero))
        self.assertNotIn("0,0", got["bottom"])

    def test_a_form_switch_and_a_month_only_refresh_the_lens(self):
        got = self.open("#lens=bodas_mes&mes=8", """
            const before = app.refreshed;
            dock().querySelector('.cl-tabs').onclick({ target: { closest: () => ({ dataset: { form: 'civil' } }) } });
            const form = app.refreshed - before;
            M.monthState(app).set(9);
            globalThis.__extra = [form, app.refreshed - before];
            dock().querySelector('[data-top]').onclick({ target: { closest: () => ({ dataset: { code: '15' } }) } });
        """)
        self.assertEqual(got["key"], "civiles")
        self.assertEqual(got["month"], 9)
        self.assertIn("septiembre", got["heading"])
        self.assertEqual(got["extra"], [1, 2])  # one repaint each, through refreshLens
        self.assertEqual(got["flown"], 1)
        self.assertIn('data-code="', got["top"])

    def test_the_fiesta_link_keeps_the_month(self):
        got = self.open("#lens=bodas_mes&mes=8", """
            dock().querySelector('[data-links]').onclick({ target: { closest: () => ({ dataset: { monthPage: 'fiestas' } }) } });
            for (let i = 0; i < 6; i++) await tick();
            const fiestas = [app.mode, M.monthState(app).month];
            M.monthState(app).follow({ target: { closest: () => ({ dataset: { monthPage: 'bodas' } }) } });
            globalThis.__extra = fiestas;
        """)
        self.assertEqual(got["extra"], ["fiestas", 8])
        self.assertEqual((got["mode"], got["month"]), ("bodas", 8))
