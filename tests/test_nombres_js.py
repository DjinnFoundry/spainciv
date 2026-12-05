"""The names panel in the browser (web/js/ext/nombres: model.js, quiz.js and index.js; DECISIONS A248, A249, E548-E550):
a typed name written the way INE writes it, the views of both lenses, the tooltips, the rankings and the panel's
sentence, the trajectory of a name, the game «¿De qué década?» (the day's round, the feedback, the end, the share text
and what is kept, with storage that throws), on toy files; then the panel on Spain's own data, opened from links, a view
swapped and the default put back on close. Run with node; skipped without it."""

import json
import unittest
from functools import lru_cache

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from test_lens_panel_js import NODE, PRELUDE as PANEL, SPAIN, run

DATA = ROOT / "sites" / "es" / "data"
BUILT = (DATA / "nombres_bebes.json").exists() and (DATA / "nombres_decadas.json").exists()

TOY = """
const M = await import('./web/js/ext/nombres/model.js');
const Q = await import('./web/js/ext/nombres/quiz.js');
const out = (x) => console.log(JSON.stringify(x));
// Two communities: Aragón (02: Huesca 22, Teruel 44) and Ceuta (18: 51); Ceuta's 2025 boys' list is missing.
const BABIES = {
  years: [2024, 2025], status: { 2024: 'provisional' }, names: ['MATEO', 'HUGO', 'SOFIA', 'LUCIA', 'LEO'],
  spain: { 2024: { m: { total: 1000, top: [[0, 30], [1, 20]] }, f: { total: 900, top: [[2, 30], [3, 20]] } },
           2025: { m: { total: 1000, top: [[1, 31], [0, 30]] }, f: { total: 900, top: [[2, 31], [3, 20]] } } },
  communities: {
    2024: { '02': { m: { total: 200, top: [[0, 20], [1, 10]] }, f: { total: 190, top: [[2, 19], [3, 9]] } },
            '18': { m: { total: 50, top: [[0, 5], [4, 5]] }, f: { total: null, top: [[2, null], [3, 4]] } } },
    2025: { '02': { m: { total: 200, top: [[1, 25], [0, 10]] }, f: { total: 190, top: [[2, 19], [3, 9]] } },
            '18': { m: { total: 50, top: null }, f: { total: 40, top: [[3, 4], [2, 3]] } } } },
  errata: [{ year: 2025, community: '18', sex: 'm', what: 'list', published: 'IRATI' }],
  community_names: { '02': 'Aragón', '18': 'Ceuta' }, community_provinces: { '02': ['22', '44'], '18': ['51'] },
  categories: { m: [{ name: 'MATEO' }, { name: 'HUGO' }, { name: 'Empate' }, { name: 'Solo' }], f: [{ name: 'SOFIA' }] },
  views: { '2024-m': { '02': 0, '18': 2 }, '2025-m': { '02': 1, '18': null }, '2024-f': { '02': 0, '18': 0 }, '2025-f': { '02': 0, '18': 0 } },
};
const P = (id, from, to) => ({ ...(from == null ? { id, to } : { id, from, to }), label: `L${id}`, when: `W${id}`, short: `S${id}` });
const PERIODS = [P('pre1930', null, 1929), P('1930', 1930, 1939), P('1940', 1940, 1949), P('1950', 1950, 1959)];
const list = (ids, cohort = 1000) => ({ cohort, top: ids.map((i, k) => [i, 100 - k, Math.round((100 - k) * 10000 / cohort)]) });
const names = Array.from({ length: 20 }, (_, k) => `N${k}`).concat(['MARIA CARMEN']);
const DECADES = {
  date: '2025-01-01', periods: PERIODS, names,
  spain: { m: Object.fromEntries(PERIODS.map((p, j) => [p.id, list([j, 4, 5, 6])])), f: Object.fromEntries(PERIODS.map((p) => [p.id, list([20, 7])])) },
  provinces: { '44': { m: Object.fromEntries(PERIODS.map((p, j) => [p.id, list([j, 4])])), f: Object.fromEntries(PERIODS.map((p) => [p.id, list([20])])) },
               '22': { m: Object.fromEntries(PERIODS.map((p) => [p.id, list([4, 5], 2000)])), f: Object.fromEntries(PERIODS.map((p) => [p.id, list([7])])) } },
  abroad: { m: Object.fromEntries(PERIODS.map((p) => [p.id, list([9])])), f: Object.fromEntries(PERIODS.map((p) => [p.id, list([9])])) },
  views: Object.fromEntries(PERIODS.flatMap((p) => ['m', 'f'].map((s) => [`${p.id}-${s}`, { categories: [{ name: 'X' }], by_province: { '44': 0, '22': 0 } }]))),
  quiz: Object.fromEntries(PERIODS.flatMap((p, j) => ['m', 'f'].map((s) => [`${p.id}-${s}`, Array.from({ length: 15 }, (_, k) => [(j + k) % 20, 3000 - 100 * k])]))),
};
"""


def toy(body: str):
    return run(body, TOY)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_normalize_writes_a_name_as_ine_does(self):
        got = toy("""out(['María del Carmen', 'José', 'Iñigo', 'Joan Çapdevila', "N'Golo", 'María de las Mercedes',
                          'Ana-Belén', 'Zoë', 'de', '  luz   de  los  ángeles ', '', null].map(M.normalize));""")
        self.assertEqual(got, ["MARIA CARMEN", "JOSE", "IÑIGO", "JOAN ÇAPDEVILA", "N'GOLO", "MARIA MERCEDES",
                               "ANA BELEN", "ZOE", "DE", "LUZ ANGELES", "", ""])

    def test_a_link_or_a_field_names_a_name_or_nothing(self):
        self.assertEqual(toy("out(['lucía', '', '123', 'A'.repeat(41)].map(M.parseName));"), ["LUCIA", None, None, None])

    def test_views_and_which_lens_a_link_names(self):
        got = toy("""out([M.splitView('2025-f'), M.splitView('pre1930-m'), M.splitView('x'), M.babyDefault(BABIES), M.decadeDefault(),
                          M.lensOfView('2025-m', BABIES, DECADES), M.lensOfView('1930-f', BABIES, DECADES), M.lensOfView('1999-m', BABIES, DECADES)]);""")
        self.assertEqual(got, [{"unit": "2025", "sex": "f"}, {"unit": "pre1930", "sex": "m"}, None, "2025-m", "2010-m",
                               "nombre_bebes", "nombre_decada", None])

    def test_an_inherited_key_is_no_view(self):
        got = toy("""const keys = ['constructor', '__proto__', 'toString', 'hasOwnProperty'];
            out(keys.flatMap((k) => [M.hasView(BABIES, k), M.lensOfView(k, BABIES, DECADES)]));""")
        self.assertEqual(got, [False, None] * 4)

    def test_each_province_takes_its_communitys_value_and_a_missing_list_is_null(self):
        got = toy("""const provOf = ['44', '22', null, '51'], commOf = M.communityOf(BABIES);
            out([M.babyView(BABIES, '2024-m', provOf, commOf).values, M.babyView(BABIES, '2025-m', provOf, commOf).values,
                 M.decadeView(DECADES, '1930-f', provOf).values]);""")
        self.assertEqual(got, [[0, 0, None, 2], [1, 1, None, None], [0, 0, None, None]])

    def test_tooltips_leaders_and_rankings(self):
        got = toy("""out([M.babyTip(BABIES, '2025-m', '02'), M.babyTip(BABIES, '2024-m', '18'), M.babyTip(BABIES, '2025-m', '18'),
            M.babyTip(BABIES, '2024-f', '18'), M.communityRanking(BABIES, '2025-m', BABIES.community_names)]);""")
        self.assertEqual(got[0], {"top": [["HUGO", 25], ["MATEO", 10]], "leader": ["HUGO"], "tie": False, "oneIn": 8,
                                  "totalMissing": False})
        self.assertEqual((got[1]["tie"], got[1]["leader"], got[1]["oneIn"]), (True, ["MATEO", "LEO"], None))
        self.assertEqual(got[2], {"listMissing": True})
        self.assertEqual((got[3]["leader"], got[3]["totalMissing"]), (["SOFIA"], True))  # no counts: INE's order leads
        self.assertEqual(got[4], [{"code": "02", "name": "Aragón", "leader": ["HUGO"], "share": 0.125, "small": True},
                                  {"code": "18", "name": "Ceuta", "leader": None, "share": None, "small": False}])

    def test_the_sentences_carry_one_rounded_figure(self):
        for lang in ("es", "en"):
            got = toy(f"""BABIES.communities[2025]['02'].m.total = 1000; BABIES.communities[2025]['02'].m.top = [[1, 125], [0, 50]];
                out([M.babySentence(BABIES, '2025-m', BABIES.community_names, '{lang}'),
                     M.decadeSentence(DECADES, '1930-m', {{ '44': 'Teruel', '22': 'Huesca' }}, '{lang}')]);""")
            self.assertEqual(got[0], {"name": "HUGO", "pct": {"es": "casi el 13 %", "en": "almost 13%"}[lang],
                                      "community": "Aragón", "year": "2025", "sex": "m"})
            self.assertEqual((got[1]["name"], got[1]["province"], got[1]["period"], got[1]["when"]),
                             ("N1", "Teruel", "1930", "W1930"))

    def test_the_sentences_leave_out_small_places_and_the_rankings_mark_them(self):
        got = toy("""
            // Aragón: 200 births, a 12.5 % first name; Ceuta: 1 200 births, 5 %: only Ceuta is big enough
            BABIES.communities[2025]['18'].f = { total: 1200, top: [[3, 60], [2, 30]] };
            const rows = M.communityRanking(BABIES, '2025-f', BABIES.community_names);
            const small = { ...DECADES, provinces: { ...DECADES.provinces, '22': { ...DECADES.provinces['22'], m: Object.fromEntries(
              Object.entries(DECADES.provinces['22'].m).map(([k, v]) => [k, { ...v, cohort: 500 }])) } } };
            out([M.MIN_BIRTHS, M.MIN_COHORT, rows.map((r) => [r.code, r.small]), M.babySentence(BABIES, '2025-f', BABIES.community_names, 'es').community,
                 M.babySentence(BABIES, '2025-m', BABIES.community_names, 'es'),
                 M.provinceRanking(small, '1930-m', {}).map((r) => [r.code, r.small]), M.decadeSentence(small, '1930-m', { '44': 'Teruel', '22': 'Huesca' }, 'es').province]);""")
        self.assertEqual(got[:2], [1000, 1000])
        self.assertEqual(sorted(got[2]), [["02", True], ["18", False]])
        self.assertEqual(got[3], "Ceuta")
        self.assertIsNone(got[4])  # Aragón's 200 boys are too few and Ceuta has no list
        self.assertIn(["22", True], got[5])
        self.assertEqual(got[6], "Teruel")

    def test_the_trajectory_of_a_name(self):
        got = toy("""out([M.trajectory(BABIES, DECADES, 'HUGO'), M.trajectory(BABIES, DECADES, 'MARIA CARMEN').f,
                          M.trajectory(BABIES, DECADES, 'ZEBEDEO'), M.suggestions(BABIES, DECADES).length]);""")
        hugo = got[0]["m"]
        self.assertEqual(hugo["years"], [{"year": 2024, "rank": 2, "count": 20}, {"year": 2025, "rank": 1, "count": 31}])
        self.assertEqual(hugo["communities"], [{"year": 2025, "code": "02"}])
        self.assertEqual(got[1]["periods"][0], {"period": "pre1930", "rank": 1, "permille": 100})
        self.assertEqual(len(got[1]["provinces"]), 4)  # Teruel's women, every period
        self.assertEqual(got[2], {})  # outside every list: the panel links to INE's search
        self.assertEqual(got[3], 26)


@unittest.skipUnless(NODE, "node is not installed")
class QuizTest(unittest.TestCase):
    def test_the_day_decides_the_round(self):
        got = toy("""const a = Q.daily(DECADES, 12), b = Q.daily(DECADES, 12), c = Q.daily(DECADES, 13);
            const cycle = Array.from({ length: 8 }, (_, k) => Q.daily(DECADES, k + 1).key);
            out([a, b.names, c.key !== a.key || c.names.join() !== a.names.join(), new Set(cycle).size, Q.pairs(DECADES).length]);""")
        a = got[0]
        self.assertEqual((a["day"], len(a["names"])), (12, 5))
        self.assertEqual(got[1], a["names"])
        self.assertTrue(got[2])
        self.assertEqual((got[3], got[4]), (8, 8))  # every pair once in a cycle

    def test_names_go_from_least_to_most_characteristic(self):
        got = toy("""const r = Q.makeRound(DECADES, '1940-m', 5);
            const score = (n) => DECADES.quiz['1940-m'].find(([i]) => DECADES.names[i] === n)[1];
            out(r.names.map(score));""")
        self.assertEqual(got, sorted(got))

    def test_feedback_win_loss_and_share(self):
        got = toy("""const r = { ...Q.makeRound(DECADES, '1930-f', 1), day: 12 };
            const won = ['1950', 'pre1930', '1930'], lost = ['1950', '1950', 'pre1930', '1940', 'pre1930'];
            let g = [];
            for (const x of lost) g = Q.guess(DECADES, r, g, x);
            out([Q.feedback(DECADES, r, '1950'), Q.feedback(DECADES, r, 'pre1930'), Q.feedback(DECADES, r, '1930'),
                 Q.standing(DECADES, r, won), Q.standing(DECADES, r, []), Q.standing(DECADES, r, ['1950']), g, Q.standing(DECADES, r, g),
                 Q.shareText(DECADES, r, won, 'spainciv · ¿De qué década? n.º 12'), Q.shareText(DECADES, r, g, 'T'),
                 Q.guess(DECADES, r, won, '1940') === won]);""")
        self.assertEqual(got[:3], ["far", "near", "right"])  # no direction: «further back» or «later» never shows
        self.assertEqual(got[3], {"won": True, "over": True, "shown": 5, "left": 0, "last": "right"})
        self.assertEqual(got[4], {"won": False, "over": False, "shown": 3, "left": 3, "last": None})
        self.assertEqual(got[5], {"won": False, "over": False, "shown": 4, "left": 2, "last": "far"})
        self.assertEqual(got[6], ["1950", "pre1930", "1940"])  # a period twice or after the end is not a guess
        self.assertEqual((got[7]["over"], got[7]["won"], got[7]["shown"]), (True, False, 5))
        self.assertEqual(got[8], "spainciv · ¿De qué década? n.º 12 · 🟥🟨🟩 3/3")
        self.assertEqual(got[9], "T · 🟥🟨🟨 X/3")
        self.assertTrue(got[10])

    def test_no_strategy_wins_every_round_without_reading_a_name(self):
        """The best player who never reads a name, on INE's eleven periods with quiz.js's own feedback and guesses,
        over the 22 (period, sex) pairs: it must lose some (E550). With «older / newer» bisection never lost."""
        got = run("""
            const Q = await import('./web/js/ext/nombres/quiz.js');
            const ids = ['pre1930', '1930', '1940', '1950', '1960', '1970', '1980', '1990', '2000', '2010', '2020'];
            const doc = { periods: ids.map((id) => ({ id })) };
            console.log(JSON.stringify({ guesses: Q.GUESSES, ids,
              fb: ids.map((a) => ids.map((g) => Q.feedback(doc, { period: a }, g))) }));""", "")
        ids, fb, k = got["ids"], got["fb"], got["guesses"]
        self.assertEqual(len(ids), 11)
        self.assertTrue({f for row in fb for f in row} <= {"right", "near", "far"})

        @lru_cache(None)
        def best(cands: tuple, left: int) -> int:  # the most answers of `cands` a blind strategy is sure to find
            if not left or not cands:
                return 0
            out = 0
            for g in range(len(ids)):
                parts = {}
                for a in cands:
                    parts.setdefault(fb[a][g], []).append(a)
                out = max(out, sum(len(p) if f == "right" else best(tuple(p), left - 1) for f, p in parts.items()))
            return out

        wins = 2 * best(tuple(range(len(ids))), k)  # the sex changes nothing for a blind player
        self.assertLess(wins, 22)
        self.assertEqual(wins, 12)  # six periods of eleven, each sex

    def test_what_is_kept_survives_tampering_and_storage_that_throws(self):
        got = toy("""
            const { setCountry } = await import('./web/js/app/country.js');
            setCountry({ country: { id: 'es', product: 'spainciv' } }, null);
            const G = await import('./web/js/gameStore.js');
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, get() { throw new Error('blocked'); } });
            const r = Q.daily(DECADES, 4);
            let rec = Q.normalize(G.loadSaved(Q.STORE), DECADES);
            G.save(rec, Q.STORE); // nothing kept, nothing thrown
            const fresh = JSON.parse(JSON.stringify(rec));
            for (const g of [r.period]) rec = Q.afterGuess(DECADES, rec, r, Q.guess(DECADES, r, [], g));
            const again = Q.afterGuess(DECADES, rec, r, rec.today.guesses);
            out([fresh, rec.stats.played, again.stats.played, Q.todaysGuesses(rec, r), Q.todaysGuesses(rec, Q.daily(DECADES, 5)),
                 Q.normalize({ today: { day: 'x', key: 1 }, stats: 7 }, DECADES),
                 Q.normalize({ today: { day: 4, key: r.key, guesses: ['1930', '1930', 'nope', 3] } }, DECADES).today.guesses]);""")
        self.assertEqual(got[0], {"today": None, "stats": {"played": 0, "won": 0, "streak": 0, "best": 0, "lastDay": 0, "lastWin": 0}})
        self.assertEqual((got[1], got[2]), (1, 1))  # a round counts once
        self.assertEqual(len(got[3]), 1)
        self.assertEqual(got[4], [])
        self.assertIsNone(got[5]["today"])
        self.assertEqual(got[6], ["1930"])


# --- the panel on Spain's data ----------------------------------------------------------------------------------------

def panel(link: str, then: str = ""):
    return run(f"""
        const app = spainApp({json.dumps(link)});
        app.lensValues = async (l) => l.values;
        app.ui.toast = () => {{}};
        (await import('./web/js/ext/nombres/index.js')).install(app);
        const lens = (id) => app.lensById.get(id);
        const navarra = app.w.raw.owner.indexOf(app.w.raw.states.findIndex((s) => s.fips === '31'));
        const snap = () => ({{ mode: app.mode, lens: app.state.lens?.id ?? null, key: app.keys.get('nombres').get(),
          heading: app.state.lens?.heading ?? null, navarra: app.state.lens?.values[navarra] ?? null,
          tip: app.state.lens?.tip?.(navarra) ?? null,
          quiz: app.dockEl?.querySelector('[data-quiz]')?.innerHTML ?? '' }});
        for (let i = 0; i < 4; i++) await tick();
        const s = [snap()];
        {then}
        out({{ s, errors }});
    """, PANEL + SPAIN.replace("data: ['fiestas', 'clima']", "data: ['nombres_bebes', 'nombres_decadas']"))


@unittest.skipUnless(NODE and BUILT, "node is not installed or the names files are not built")
class PanelTest(unittest.TestCase):
    def test_navarra_2018_boys_is_missing_and_says_why(self):
        got = panel("#lens=nombre_bebes&nombres=2018-m")
        s = got["s"][0]
        self.assertEqual((s["mode"], s["lens"], s["key"], s["navarra"]), ("nombres", "nombre_bebes", "2018-m", None))
        self.assertEqual(s["heading"], "Nombre más puesto a los niños, 2018")
        self.assertEqual(got["errors"], [])

    def test_a_view_is_put_back_to_the_default_on_close(self):
        got = panel("#lens=nombre_bebes&nombres=2000-f", then="""
            const before = lens('nombre_bebes').values;
            app.escape(); s.push(snap());
            s.push({ same: JSON.stringify(lens('nombre_bebes').values) === JSON.stringify(lensFile.lenses.find((l) => l.id === 'nombre_bebes').values),
                     heading: lens('nombre_bebes').heading });""")
        self.assertEqual(got["s"][0]["key"], "2000-f")
        self.assertEqual(got["s"][1]["mode"], None)
        self.assertTrue(got["s"][2]["same"])
        self.assertEqual(got["s"][2]["heading"], next(l for l in json.loads((DATA / "lenses.json").read_text())["lenses"]
                                                      if l["id"] == "nombre_bebes")["heading"])

    def test_a_link_with_an_inherited_key_opens_the_default_view(self):
        for lens, key in (("nombre_bebes", "constructor"), ("nombre_bebes", "toString"), ("nombre_decada", "__proto__")):
            with self.subTest(key=key):
                got = panel(f"#lens={lens}&nombres={key}")
                self.assertEqual(got["errors"], [])
                self.assertEqual(got["s"][0]["lens"], lens)
                self.assertIsNone(got["s"][0]["key"])  # the default view
                self.assertTrue(got["s"][0]["heading"])

    def test_a_decade_link_and_the_game_link(self):
        got = panel("#lens=nombre_decada&nombres=1970-f", then="""
            app.keys.get('nombres').set('decada'); s.push(snap());""")
        self.assertEqual((got["s"][0]["lens"], got["s"][0]["key"]), ("nombre_decada", "1970-f"))
        self.assertIn("mujeres nacidas en los años setenta", got["s"][0]["heading"])
        self.assertEqual(got["s"][1]["key"], "decada")
        self.assertIn("data-guess", got["s"][1]["quiz"])

    def test_the_sentences_of_every_view_pass_the_web_rules(self):
        for lang in ("es", "en"):
            texts = run(f"""
                const M = await import('./web/js/ext/nombres/model.js');
                const {{ readFileSync }} = await import('node:fs');
                const {{ overlay }} = await import('./web/js/app/data.js');
                const {{ setCountry }} = await import('./web/js/app/country.js');
                const LANG = {json.dumps(lang)};
                const file = (n) => JSON.parse(readFileSync(`sites/es/data/${{n}}.json`, 'utf8'));
                const load = (n) => (LANG === 'es' ? file(n) : overlay(file(n), file(`${{n}}.${{LANG}}`)));
                const world = load('world');
                setCountry({{ country: {{ ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' }} }}, null);
                const {{ t }} = await import('./web/js/i18n.js');
                const b = load('nombres_bebes'), d = load('nombres_decadas');
                const prov = Object.fromEntries(world.states.map((s) => [s.fips, s.name]));
                const out = [];
                for (const key of Object.keys(b.views)) {{
                  const s = M.babySentence(b, key, b.community_names, LANG);
                  if (s) out.push(t(`nombres.sentence.baby.${{s.sex}}`, s));
                }}
                for (const key of Object.keys(d.views)) {{
                  const s = M.decadeSentence(d, key, prov, LANG);
                  if (s) out.push(t(`nombres.sentence.decade.${{s.sex}}`, s));
                }}
                // every template that names a period, with every period (antes de 1930, the decades, 2020-2024)
                const lines = [];
                for (const p of d.periods) {{
                  for (const sex of M.SEXES) {{
                    const v = {{ when: p.when, name: 'X', names: 'X', pct: '1 %', province: 'Soria', permille: '1', share: '1 %', n: '1' }};
                    lines.push(t(`nombres.sentence.decade.${{sex}}`, v), t(`nombres.spain.decade.${{sex}}`, v), t(`nombres.abroad.${{sex}}`, v),
                               t('nombres.exactPeriod', v), d.views[`${{p.id}}-${{sex}}`].heading);
                  }}
                }}
                console.log(JSON.stringify([out, lines]));""", "")
            texts, lines = texts
            self.assertGreater(len(texts), 60)
            for text in texts:  # the sentence: one rounded figure (the web's game-text rules)
                self.assertNotIn("{", text)
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            for text in texts + lines:
                self.assertNotIn("{", text)
                self.assertNotRegex(text, r"\b(en antes|in before|en entre|in between|en en|in in)\b", text)
            self.assertTrue(any("nacidas antes de 1930" in x or "born before 1930" in x for x in lines))
            self.assertTrue(any("entre 2020 y 2024" in x or "between 2020 and 2024" in x for x in lines))


if __name__ == "__main__":
    unittest.main()
