"""«Turistas del mes» in the browser: the rules (web/js/ext/turistas/model.js) on a made-up file, with the twelve months
tied to the annual lens of pipeline/build/spain_turistas.py; every sentence of the panel for 12 months × 3 tabs × 2
languages against the game-copy rules (DECISIONS A128/A129) and the words A380 bans; and the extension
(web/js/ext/turistas/index.js) installed on Spain's data and opened from links: the month and tab in the URL, the lens's
place after «Turistas por vecino», a switch that only refreshes the lens, the top list and the month links. Run with
node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.build import spain_turistas as T
from pipeline.core.paths import ROOT
from test_lens_panel_js import SPAIN, run as run_panel

NODE = shutil.which("node")
BUILT = ROOT / "sites/es/data/turistas.json"
# The data counts the trips of a month, not people present, and INE does not say in which month a trip that spans two
# counts (A380): no «hay», no «población real», no «multiplica su población», no «terminaron» or "ended", and no word that
# judges a place.
BANNED = re.compile(r"\bhay\b|población real|multiplica su población|masificad|invadid|saturad|\bterminaron\b|"
                    r"\bpeople there\b|real population|\bended\b|\boverrun|\bovercrowd|\bswamp|\binvaded", re.IGNORECASE)

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
# Three land hexes (10, 11, 12: the file's rows, A467): a beach town that fills in August, a ski town that peaks in
# January, a city with an April peak of foreign visitors.
BEACH = ([100] * 7 + [2000] + [100] * 4, [50] * 7 + [1500] + [50] * 4)
SKI = ([900] + [300] * 10 + [600], [100] * 12)
CITY = ([5000] * 12, [3000] * 3 + [9000] + [3000] * 8)
DOC = {
    "version": 1, "year": 2025, "padron_year": 2025, "days": DAYS, "easter_month": 4, "floor": 1000,
    "residents": [500, 250.5, 40000],
    "domestic": [[BEACH[0][m], SKI[0][m], CITY[0][m]] for m in range(12)],
    "foreign": [[BEACH[1][m], SKI[1][m], CITY[1][m]] for m in range(12)],
    "nation": {"domestic": [BEACH[0][m] + SKI[0][m] + CITY[0][m] + 40 for m in range(12)],
               "foreign": [BEACH[1][m] + SKI[1][m] + CITY[1][m] + 70 for m in range(12)]},
    "hidden": {"domestic": [40] * 12, "foreign": [70] * 12},
    "domain": [0.01, 10],
    "top": {"all": [[{"code": "03031", "name": "Benidorm", "province": "Alicante/Alacant", "residents": 1000,
                      "domestic": 400, "foreign": 600, "cells": [10]}]] * 12, "domestic": [[]] * 12, "foreign": [[]] * 12},
    "tables": {"domestic": "https://www.ine.es/jaxiT3/Tabla.htm?t=53464",
               "foreign": "https://www.ine.es/jaxiT3/Tabla.htm?t=52048"},
}

HEAD = """
import { setCountry } from './web/js/app/country.js';
const LANG = __LANG__;
setCountry({ country: { id: 'es', lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-GB', data: ['turistas'] } }, null);
const M = await import('./web/js/ext/turistas/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = """ + json.dumps(DOC) + """;
const cells = [10, 11, 12], rows = M.rowsOf(doc, cells);
"""


def run(body: str, lang: str = "es"):
    # on stdin: with the real turistas.json inlined, the script is longer than Linux lets an argument be
    res = subprocess.run([NODE, "--input-type=module"], input=HEAD.replace("__LANG__", json.dumps(lang)) + body,
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def every_sentence(real: str | None = None) -> list[tuple[str, str]]:
    got = []
    for lang, locale in (("es", "es-ES"), ("en", "en-GB")):
        src = f"const d = {real};" if real else "const d = doc;"
        texts = run(src + f"""out(M.TABS.flatMap((tab) => Array.from({{ length: 12 }},
            (_, k) => M.prose(d, tab, k + 1, '{lang}', '{locale}')).flat()));""", lang=lang)
        got += [(lang, text) for text in texts]
    return got


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_hex_values_are_the_tab_s_trips_over_residents(self):
        got = run("out(M.TABS.map((tab) => [1, 4, 8].map((m) => M.hexValues(doc, rows, tab, m, 14))));")
        self.assertEqual(len(got[0][0]), 14)
        self.assertIsNone(got[0][0][0])
        self.assertAlmostEqual(got[0][2][10], (2000 + 1500) / 500)  # the beach in August: 7 trips per resident
        self.assertAlmostEqual(got[1][2][10], 2000 / 500)
        self.assertAlmostEqual(got[2][1][12], 9000 / 40000)
        self.assertAlmostEqual(got[0][0][11], (900 + 100) / 250.5)

    def test_twelve_months_add_up_to_the_annual_lens(self):
        js = run("out(cells.map((c) => Array.from({ length: 12 }, (_, k) => M.hexValues(doc, rows, 'all', k + 1, 14)[c])"
                 ".reduce((a, b) => a + b, 0)));")
        for a, b in zip(js, T.annual(DOC)):
            self.assertAlmostEqual(a, b, places=9)

    def test_a_row_without_residents_has_no_value(self):
        got = run("""const none = { ...doc, residents: [500, null, 40000] }, r = M.rowsOf(none, cells);
                     out([[...r], M.hexValues(none, r, 'all', 8, 14)[11]]);""")
        self.assertEqual(got, [[[10, 0], [12, 2]], None])

    def test_peak_month_and_tooltip_facts(self):
        got = run("""out([[0, 1, 2].map((j) => M.peakMonth(doc, 'all', j)), M.peakMonth(doc, 'domestic', 2),
                         M.peakMonth(doc, 'foreign', 2), M.facts(doc, 'all', 8, 0),
                         M.peakMonth({ ...doc, domestic: doc.domestic.map(() => [0, 0, 0]), foreign: doc.foreign.map(() => [0, 0, 0]) }, 'all', 0)]);""")
        self.assertEqual(got[0], [8, 1, 4])  # the beach in August, the ski town in January, the city in April
        self.assertEqual(got[1], 1)  # the same count every month: the earliest
        self.assertEqual(got[2], 4)
        self.assertAlmostEqual(got[3]["value"], 7)
        self.assertAlmostEqual(got[3]["domestic"], 2000 / 3500)
        self.assertAlmostEqual(got[3]["foreign"], 1500 / 3500)
        self.assertEqual(got[3]["peak"], 8)
        self.assertIsNone(got[4])

    def test_strip_bars_are_trips_per_day_over_the_top_month(self):
        got = run("out(M.stripBars(doc, 'all'));")
        per_day = [(DOC["nation"]["domestic"][m] + DOC["nation"]["foreign"][m]) / DAYS[m] for m in range(12)]
        self.assertEqual(len(got), 12)
        for a, b in zip(got, per_day):
            self.assertAlmostEqual(a, b / max(per_day))

    def test_tab_in_the_url_round_trips(self):
        got = run("out([M.TABS.map(M.formatTab), M.TABS.map((t) => M.parseTab(M.formatTab(t))), M.parseTab('x'), M.parseTab(null)]);")
        self.assertEqual(got, [[None, "otras", "extranjero"], ["all", "domestic", "foreign"], "all", "all"])

    def test_day_levels(self):
        got = run("out([0.5, 0.95, 1, 1.04, 1.05, 1.94, 1.95, 3].map(M.dayLevel));")
        self.assertEqual(got, ["less", "less", "same", "same", "more", "more", "times", "times"])

    def test_prose_one_figure_each_and_easter_only_in_its_month(self):
        aug = run("out([M.prose(doc, 'all', 8, 'es', 'es-ES'), M.prose(doc, 'all', 4, 'es', 'es-ES')]);")
        aug.append(run("out(M.prose(doc, 'foreign', 1, 'en', 'en-GB'));", lang="en"))
        self.assertEqual(aug[0][0], "En agosto de 2025, el INE contó en España unos doce mil viajes turísticos de "
                                    "residentes llegados de otra provincia y de visitantes extranjeros.")
        self.assertTrue(aug[0][1].startswith("De ellos, "), aug[0][1])
        self.assertEqual(len(aug[0]), 3)
        self.assertEqual(aug[1][-1], "En 2025, la Semana Santa cayó en abril.")
        self.assertEqual(len(aug[1]), 4)
        self.assertEqual(aug[2][0], "In January 2025, INE counted about 3,200 trips by foreign visitors in Spain.")
        for lang, text in every_sentence():
            with self.subTest(lang=lang, text=text):
                self.assertEqual(copy.web_problems(text, lang), [])
                self.assertIsNone(BANNED.search(text))
                self.assertNotIn("{", text)
                self.assertNotIn("null", text)

    def test_each_tab_s_share_names_its_denominator(self):
        # «Todos»: the foreign part «De ellos»; the other two tabs: their own part of the month's trips from another
        # province or from abroad, never «De ellos… extranjeros» (the old foreign tab said foreign trips were 35 % of
        # foreign trips)
        got = run("""out(M.TABS.map((tab) => [M.share(doc, tab, 8), M.nation(doc, tab === 'all' ? 'foreign' : tab, 8)
            / M.nation(doc, 'all', 8), M.prose(doc, tab, 8, 'es', 'es-ES')[1]]));""")
        for (share, want, text), start in zip(got, ("De ellos, ", "Son ", "Son ")):
            self.assertAlmostEqual(share, want)
            self.assertTrue(text.startswith(start), text)
        for _, _, text in got[1:]:
            self.assertTrue(text.endswith("de los viajes del mes llegados de otra provincia o del extranjero."), text)

    def test_top_rows_carry_their_ratio_and_hidden_its_share(self):
        got = run("out([M.top(doc, 'all', 8), M.top(doc, 'foreign', 8), M.hidden(doc, 'foreign', 8)]);")
        self.assertAlmostEqual(got[0][0]["value"], 1)
        self.assertEqual(got[1], [])
        self.assertEqual(got[2]["n"], 70)
        self.assertAlmostEqual(got[2]["share"], 70 / DOC["nation"]["foreign"][7])

    def test_the_real_file_follows_the_rules(self):
        if not BUILT.exists():
            self.skipTest("turistas.json not built")
        for lang, text in every_sentence(BUILT.read_text()):
            with self.subTest(lang=lang, text=text):
                self.assertEqual(copy.web_problems(text, lang), [])
                self.assertIsNone(BANNED.search(text))

    def test_the_real_file_s_sentences_say_what_each_tab_counts(self):
        # every tab and month of 2025 in both languages: the first sentence names the scope, the second the denominator,
        # its figure is nation(tab) / nation(all), and only «Todos» says «De ellos» / "Of these"
        if not BUILT.exists():
            self.skipTest("turistas.json not built")
        for lang, locale, first, of_these, part in (
                ("es", "es-ES", ("otra provincia y de visitantes extranjeros", "a otra provincia", "visitantes extranjeros"),
                 "De ellos, ", "de los viajes del mes llegados de otra provincia o del extranjero."),
                ("en", "en-GB", ("from another province and by foreign visitors", "to another province", "foreign visitors"),
                 "Of these, ", "of the month's trips from another province or from abroad.")):
            got = run(f"""const d = {BUILT.read_text()};
                out(M.TABS.map((tab) => Array.from({{ length: 12 }}, (_, k) => [M.prose(d, tab, k + 1, '{lang}', '{locale}'),
                    M.share(d, tab, k + 1), M.nation(d, tab === 'all' ? 'foreign' : tab, k + 1) / M.nation(d, 'all', k + 1)])));""",
                      lang=lang)
            for tab, months, scope in zip(("all", "domestic", "foreign"), got, first):
                for m, (sentences, share, want) in enumerate(months, 1):
                    with self.subTest(lang=lang, tab=tab, month=m):
                        self.assertIn(scope, sentences[0])
                        self.assertAlmostEqual(share, want)
                        if tab == "all":
                            self.assertTrue(sentences[1].startswith(of_these), sentences[1])
                        else:
                            self.assertNotIn(of_these.strip(", "), sentences[1])
                            self.assertTrue(sentences[1].endswith(part), sentences[1])

    def test_the_strings_and_notes_avoid_the_banned_words(self):
        for part in ("es/turistas.js", "en/turistas.js"):
            self.assertIsNone(BANNED.search((ROOT / "web/js/i18n" / part).read_text()), part)
        for lang in ("es", "en"):
            for text in T.notes().values():
                self.assertIsNone(BANNED.search(text[lang]), text[lang])


@unittest.skipUnless(NODE and BUILT.exists(), "node is not installed or turistas.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(SPAIN + f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['turistas', 'bodas', 'fiestas', 'clima'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const loads = [];
            let after = null, flown = 0;
            const addLens = app.addLens;
            app.addLens = (l, o) => ((after = o?.after ?? null), addLens.call(app, l, o));
            const load = app.loadData;
            Object.assign(app, {{ loadData: async (n) => (loads.push(n), load(n)), cam: {{ scale: 1 }},
                                  fitBounds: () => flown++, setHighlight(h) {{ app.state.highlight = h; }},
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            for (const ext of ['fiestas', 'clima', 'bodas', 'turistas']) (await import(`./web/js/ext/${{ext}}/index.js`)).install(app);
            app.extensions = []; app.emit('extensions', []);
            const lens = () => app.lensById.get('turistas_mes');
            const dock = () => app.dockEl;
            const doc = file('turistas');
            for (let i = 0; i < 6; i++) await tick();
            {then}
            for (let i = 0; i < 6; i++) await tick();
            const {{ landCells }} = await import('./web/js/hex.js'), cells = landCells(world.owner);
            const benidorm = doc.top.all[7].find((r) => r.code === '03031')?.cells[0] ?? null;
            out({{ mode: app.mode, lens: app.state.lens?.id ?? null, after, group: lens().group, loads,
                   month: M.monthState(app).month, key: app.keys.get('turistas').get(), mes: app.keys.get('mes').get(),
                   painted: lens().values.filter((v) => v != null).length, rows: doc.residents.filter(Boolean).length,
                   tip: lens().tip(cells[0]), refreshed: app.refreshed, heading: lens().heading, flown,
                   fmt: [lens().format_value(0.0013), lens().format_value(8.523), lens().format_value.call({{ unit: null }}, 0.05)],
                   see: app.lensById.get('turistas').see_also,
                   shown: dock()?.querySelector('[data-shown]') ? [dock().querySelector('[data-shown]').hidden,
                     dock().querySelector('[data-shown]').textContent] : null,
                   passage: dock()?.querySelector('[data-passage]')?.hidden ?? null,
                   domain: lens().domain, fileDomain: doc.domain,
                   prose: dock()?.querySelector('[data-prose]').innerHTML ?? null,
                   links: dock()?.querySelector('[data-links]').innerHTML ?? null,
                   top: dock()?.querySelector('[data-top]').innerHTML ?? null,
                   table: dock()?.querySelector('[data-table]').innerHTML ?? null, extra: globalThis.__extra ?? null }});
        """)

    def test_a_link_opens_august_with_every_hex_painted(self):
        got = self.open("#lens=turistas_mes&mes=8")
        self.assertEqual((got["mode"], got["lens"], got["month"], got["mes"]), ("turistas", "turistas_mes", 8, "8"))
        self.assertEqual((got["after"], got["group"]), ("turistas", "life"))
        self.assertEqual(got["loads"].count("turistas"), 1)
        self.assertEqual(got["painted"], got["rows"])
        self.assertEqual(got["domain"], got["fileDomain"])
        self.assertIsNone(got["key"])  # all tourists: left out of the URL
        self.assertIn("agosto", got["heading"])
        self.assertIn("Fiestas de agosto", got["links"])
        self.assertIn("Bodas de agosto", got["links"])
        self.assertIn("<p>En agosto de 2025, el INE contó en España", got["prose"])
        self.assertEqual(got["top"].count("<li>"), 5)
        self.assertIn("18.514.412", got["table"])
        # the value, tab and month are the app's lens line; the tip adds the split and the peak month only
        self.assertEqual(len(got["tip"]), 2)
        self.assertTrue(got["tip"][0].startswith("De otras provincias "), got["tip"])
        self.assertTrue(got["tip"][1].startswith("Su mes con más turistas: "), got["tip"])
        self.assertEqual(got["fmt"], ["0,001 viajes por vecino", "8,52 viajes por vecino", "0,05"])
        self.assertEqual(got["see"], {"lens": "turistas_mes", "label": "Ver mes a mes"})
        # La Jonquera leads «Todos» in August: marked, with the rule under the list
        self.assertIn('<span class="tu-pass">paso de frontera</span>', got["top"])
        self.assertIs(got["passage"], False)
        self.assertEqual(got["shown"][1], "")  # nothing flown yet

    def test_the_foreign_tab_from_a_link(self):
        got = self.open("#lens=turistas_mes&mes=1&turistas=extranjero")
        self.assertEqual((got["key"], got["month"]), ("extranjero", 1))
        self.assertIn("del extranjero", got["heading"].lower())
        self.assertIn("visitantes extranjeros", got["prose"])
        self.assertNotIn("De ellos", got["prose"])
        self.assertIn("de los viajes del mes llegados de otra provincia o del extranjero", got["prose"])

    def test_easter_month_says_the_date_only(self):
        got = self.open("#lens=turistas_mes&mes=4")
        self.assertIn("En 2025, la Semana Santa cayó en abril.", got["prose"])

    def test_a_tab_switch_and_a_month_only_refresh_the_lens(self):
        got = self.open("#lens=turistas_mes&mes=8", """
            const before = app.refreshed;
            dock().querySelector('.cl-tabs').onclick({ target: { closest: () => ({ dataset: { tab: 'domestic' } }) } });
            const tab = app.refreshed - before;
            M.monthState(app).set(9);
            globalThis.__extra = [tab, app.refreshed - before];
            dock().querySelector('[data-top]').onclick({ target: { closest: () => ({ dataset: { row: '0' } }) } });
        """)
        self.assertEqual(got["key"], "otras")
        self.assertEqual(got["month"], 9)
        self.assertIn("septiembre", got["heading"])
        self.assertEqual(got["extra"], [1, 2])  # one repaint each, through refreshLens
        self.assertEqual(got["flown"], 1)
        # the flown row's figure is written under the list, since an overlay may take the hex's tooltip
        self.assertFalse(got["shown"][0])
        self.assertRegex(got["shown"][1], r"^.+: [\d,]+ viajes por vecino en septiembre$")

    def test_the_bodas_link_keeps_the_month_and_a_link_of_another_lens_leaves_the_tab(self):
        got = self.open("#lens=turistas_mes&mes=8&turistas=extranjero", """
            dock().querySelector('[data-links]').onclick({ target: { closest: () => ({ dataset: { monthPage: 'bodas' } }) } });
            for (let i = 0; i < 6; i++) await tick();
            const bodas = [app.mode, M.monthState(app).month];
            M.monthState(app).follow({ target: { closest: () => ({ dataset: { monthPage: 'turistas' } }) } });
            globalThis.__extra = bodas;
        """)
        self.assertEqual(got["extra"], ["bodas", 8])
        self.assertEqual((got["mode"], got["month"]), ("turistas", 8))


if __name__ == "__main__":
    unittest.main()
