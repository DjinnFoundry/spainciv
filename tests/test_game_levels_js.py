"""The levels of «Adivina el hexágono» (web/js/ext/game/levels.js; DECISIONS A340, E650, E651): three straight wins put
the player on level 2, with a try less, clue 2 without its relief, river and language lines (E722, E760) and the flat
map while the game is on; the hex and its
clues stay everyone's. The level in the share text, the result card, the diary and the dock. Run with node on Spain's
data; skipped without it."""

import unittest

from pipeline.build import game_copy as copy
from tests import test_game_js as G
from tests.test_game_js import NODE, run
from tests.test_game_diary_js import SETUP as DIARY

LEVELS = "const L = await import('./web/js/ext/game/levels.js');\n"
# The lines of clue 2 level 2 hides while the game is on, by fact id (levels.js).
HIDDEN = ["relief", "river", "languages"]
# The labels of those lines, as the clues write them in Spanish.
LABELS = ("const { t } = await import('./web/js/i18n.js');\n"
          "const hiddenLabels = { relief: t('game.f.relief'), river: t('game.f.river'), languages: g.lenses.get('languages').name };\n")
# A streak of `n` straight wins up to yesterday, as puzzle.js recordResult leaves it.
STREAK = "const streakOf = (n, last = day - 1) => ({ played: n, won: n, streak: n, best: n, lastDay: last, lastWin: last });\n"
# The sentences of the panel, held to the web's game-text rules, and those of the fold, where the exact rules live (A129).
LINES = ("game.level.1.about", "game.level.2.about", "game.level.up", "game.level.tomorrow.up", "game.level.tomorrow.down")
FOLD = ("game.level.down", "game.level.rule", "game.level.bands")


@unittest.skipUnless(NODE, "node is not installed")
class LevelsTest(unittest.TestCase):
    def test_the_level_follows_the_streak_as_the_day_starts(self):
        got = run(LEVELS + """
            const day = 40, s = (n, last = day - 1) => ({ played: n, won: n, streak: n, best: n, lastDay: last, lastWin: last });
            out({ levels: [0, 2, 3, 7].map((n) => L.levelFor(s(n), day)), lapsed: L.levelFor(s(5, day - 2), day),
                  none: [L.levelFor(null, day), L.levelFor(undefined, day)],
                  next: [L.nextLevel(s(3, day), day), L.nextLevel({ ...s(4, day - 1), streak: 0, lastDay: day }, day)],
                  toNext: [0, 1, 2, 3].map((n) => L.winsToNext(s(n), day)), guesses: L.LEVELS.map((l) => L.guessesOf(l.id)),
                  arrows: L.LEVELS.map((l) => L.showsArrow(l.id)),
                  max: P.MAX_GUESSES, valid: [1, 2, 0, 3, "2", null, undefined, 1.5].map(L.validLevel) });
        """)
        self.assertEqual(got["levels"], [1, 1, 2, 2])
        self.assertEqual(got["lapsed"], 1)  # a day without a win ends the streak, and the level with it
        self.assertEqual(got["none"], [1, 1])
        self.assertEqual(got["next"], [2, 1])  # a third straight win today, then a loss
        self.assertEqual(got["toNext"], [3, 2, 1, 0])
        self.assertEqual(got["guesses"], [got["max"], got["max"] - 1])
        self.assertEqual(got["arrows"], [True, False])  # E720
        self.assertEqual(got["valid"], [1, 2, None, None, None, None, None, None])

    def test_level_2_reads_a_band_of_km_and_level_1_the_km(self):
        # E764: lo < km <= hi, in tens from the winning radius to 100 km, in hundreds to 500 km, then open; the share
        # squares' limits are band limits, so a square says nothing a band does not.
        got = run(LEVELS + """
            out({ one: [26, 180, 900].map((km) => L.bandOf(1, km)), edges: L.KM_BANDS, rule: L.KM_BANDS_RULE, hit: P.HIT_KM, squares: P.BANDS,
                  two: [25.01, 30, 30.01, 99.9, 100, 100.01, 200, 437, 500, 500.01, 2100].map((km) => L.bandOf(2, km)),
                  unknown: L.bandOf(7, 180) });
        """)
        self.assertEqual(got["one"], [None, None, None])
        self.assertIsNone(got["unknown"])  # an unknown level plays as level 1
        self.assertEqual([(b["lo"], b["hi"]) for b in got["two"]], [(25, 30), (25, 30), (30, 40), (90, 100), (90, 100), (100, 200),
                                                                    (100, 200), (400, 500), (400, 500), (500, None), (500, None)])
        edges, rule = got["edges"], got["rule"]
        self.assertEqual(edges[0], got["hit"])  # nothing under the winning radius: that guess ends the game
        self.assertTrue(set(got["squares"]) <= set(edges))
        tens = [e for e in edges if got["hit"] < e <= rule["near"]]
        self.assertEqual(tens, list(range(30, rule["near"] + 1, rule["step"])))
        self.assertEqual([e for e in edges if e > rule["near"]], list(range(rule["near"] + rule["wide"], rule["far"] + 1, rule["wide"])))

    def test_level_2_hides_the_relief_river_and_language_lines(self):
        got = run(LEVELS + "out(L.LEVELS.map((l) => [...l.hide]));")
        self.assertEqual(got, [[], HIDDEN])

    def test_visible_clues_hide_those_lines_only_while_the_game_is_on(self):
        # A day whose clue 2 has all three lines: they go while the game is on, and nothing else does.
        got = run(LEVELS + LABELS + """
            const ids = (c) => c.facts.map((f) => f.id).filter(Boolean).sort().join();
            let d = 1;
            while (ids(P.buildClues(g, P.dailyCell(pool, d))[1]) !== 'languages,relief,river') d++;
            const list = P.buildClues(g, P.dailyCell(pool, d)), before = JSON.stringify(list);
            const labels = (l) => l.map((c) => c.facts.map((f) => f.label));
            const on = L.visibleClues(list, 2, false);
            out({ day: d, hidden: Object.values(hiddenLabels), full: labels(list), on: labels(on), over: labels(L.visibleClues(list, 2, true)),
                  one: labels(L.visibleClues(list, 1, false)), untouched: JSON.stringify(list) === before,
                  fresh: on.every((c, k) => c !== list[k]) });
        """)
        self.assertLess(got["day"], 60)
        for label in got["hidden"]:
            self.assertIn(label, got["full"][1])
        self.assertEqual(got["on"][1], [x for x in got["full"][1] if x not in got["hidden"]])
        self.assertEqual(got["on"][:1] + got["on"][2:], got["full"][:1] + got["full"][2:])
        self.assertEqual(got["over"], got["full"])
        self.assertEqual(got["one"], got["full"])
        self.assertTrue(got["untouched"] and got["fresh"])

    def test_every_level_plays_the_same_puzzle(self):
        # A level filters what is shown, never what is built: the same clues on 60 days. The relief, river and language
        # lines are the facts with the ids the level hides, and only clue 2 carries ids.
        got = run(LEVELS + LABELS + """
            const bad = [], hide = L.LEVELS[1].hide;
            for (let d = 1; d <= 60; d++) {
              const list = P.buildClues(g, P.dailyCell(pool, d));
              const full = list[1].facts, on = L.visibleClues(list, 2, false)[1].facts;
              const gone = full.filter((f) => !on.includes(f));
              if (gone.some((f) => !hide.includes(f.id)) || full.some((f) => hide.includes(f.id) && on.includes(f))) bad.push([d, 'gone', gone.map((f) => f.label)]);
              for (const [id, label] of Object.entries(hiddenLabels)) if (full.some((f) => (f.label === label) !== (f.id === id))) bad.push([d, 'id', id]);
              if (list.some((c, k) => k !== 1 && c.facts.some((f) => f.id))) bad.push([d, 'other id']);
            }
            out(bad);
        """)
        self.assertEqual(got, [])

    def test_level_2_weakens_clue_2_and_never_the_rest(self):
        # Over the first year: without its relief, river and language lines clue 2 leaves as many hexes or more; from clue 3 on nothing
        # changes, and clue 4 already settles every day.
        got = run(LEVELS + """
            const days = Array.from({ length: 365 }, (_, k) => P.dailyCell(pool, k + 1));
            const a = days.map((c) => P.candidates(g, c)), b = days.map((c) => P.candidates(g, c, { hide: L.LEVELS[1].hide }));
            const median = (rows, k) => { const x = rows.map((r) => r[k]).sort((p, q) => p - q); return x[x.length >> 1]; };
            out({ one: [0, 1, 2, 3, 4, 5].map((k) => median(a, k)), two: [0, 1, 2, 3, 4, 5].map((k) => median(b, k)),
                  wider: b.every((r, k) => r[1] >= a[k][1]), changed: b.filter((r, k) => r[1] !== a[k][1]).length,
                  most: [0, 1, 2, 3, 4, 5].map((k) => Math.max(...b.map((r) => r[k]))) });
        """)
        self.assertGreaterEqual(got["two"][1], got["one"][1])
        self.assertEqual(got["two"][0], got["one"][0])
        self.assertEqual(got["two"][2:], got["one"][2:])
        self.assertTrue(got["wider"])
        self.assertGreater(got["changed"], 0)
        # E650 quoted 3 hexes at most after clue 3; its vaguer thing (E722) leaves more on some days, and from clue 4 on
        # a single one is left every day, as before.
        self.assertGreater(got["most"][2], 3)
        self.assertEqual(got["most"][3:], [1, 1, 1])


@unittest.skipUnless(NODE, "node is not installed")
class LevelShareTest(unittest.TestCase):
    BODY = """out([
      P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, url: 'u', level: 2, max: 5 }),
      P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, url: 'u', level: 2, max: 5, mode: 'flat' }),
      P.shareText({ day: 3, kms: [700, 650, 640, 630, 620], won: false, clues: 5, url: 'u', level: 2, max: 5 }),
      P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, url: 'u', level: 1 })]);"""

    def test_level_2_goes_where_the_mode_goes_and_level_1_is_unchanged(self):
        es = run(self.BODY)
        self.assertEqual(es[0], "Adivina el hexágono n.º 12 · Nivel 2 · 4/5 · 70 puntos\n🟥🟧🟨🟩\nPistas: 4/6\nu")
        self.assertTrue(es[1].startswith("Adivina el hexágono n.º 12 · Sin relieve · Nivel 2 · 4/5 · 70 puntos\n"))
        self.assertTrue(es[2].startswith("Adivina el hexágono n.º 3 · Nivel 2 · X/5 · 0 puntos\n🟥🟥🟥🟥🟥\n"))
        self.assertEqual(es[3], "Adivina el hexágono n.º 12 · 4/6 · 70 puntos\n🟥🟧🟨🟩\nPistas: 4/6\nu")
        en = run(self.BODY, "en")
        self.assertTrue(en[0].startswith("Guess the hex No. 12 · Level 2 · 4/5 · 70 points\n"))
        self.assertTrue(en[1].startswith("Guess the hex No. 12 · No relief · Level 2 · 4/5 · 70 points\n"))
        self.assertIn("X/5", en[2])
        for text in en:
            self.assertNotIn("Nivel", text)

    def test_the_card_draws_the_levels_tries_and_names_it(self):
        got = run(G.ResultCardTest.SETUP + """
            const a = draw({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, level: 2 });
            const b = draw({ day: 3, kms: [700, 650, 640, 630, 620], won: false, clues: 5, mode: 'one', level: 2 });
            const c = draw({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4 });
            out({ a: a.texts, b: b.texts, c: c.texts });
        """)
        self.assertIn("N.º 12 · Nivel 2", got["a"])
        self.assertIn("70 puntos · 4 de 5 intentos · Pistas: 4/6", got["a"])
        self.assertIn("N.º 3 · Una pista · Nivel 2", got["b"])
        self.assertIn("0 puntos · 5 de 5 intentos · Pistas: 5/6", got["b"])
        self.assertIn("N.º 12", got["c"])  # level 1 adds nothing
        self.assertIn("70 puntos · 4 de 6 intentos · Pistas: 4/6", got["c"])

    def test_the_card_draws_a_hexagon_per_try_of_the_level(self):
        # card.js hexagon() closes one path per hexagon: count the paths between the title rule and the result line.
        got = run(G.ResultCardTest.SETUP.replace("if (k === 'fillText')", "if (k === 'closePath') return () => paths.push(texts.length);\n"
                                               "          if (k === 'fillText')").replace("const texts = [], rects = [];",
                                                                                         "const texts = [], rects = [], paths = [];") + """
            const tries = (r) => { paths.length = 0; const d = draw(r); const at = d.texts.findIndex((x) => /intentos/.test(x));
              return paths.filter((n) => n === at).length; };
            out([tries({ day: 1, kms: [9], won: true, clues: 1, level: 2 }), tries({ day: 1, kms: [9], won: true, clues: 1 })]);
        """)
        self.assertEqual(got, [5, 6])


@unittest.skipUnless(NODE, "node is not installed")
class LevelDockTest(unittest.TestCase):
    SETUP = G.GameDockTest.SETUP + STREAK + "const relief = (html) => /<dt>Relieve<\\/dt>/.test(clueHtml(html, 1) || '');\n" + (
        # The arrows in the list of guesses (puzzle.js ARROWS).
        "const Lv = await import('./web/js/ext/game/levels.js');\n"
        "const arrowsIn = (html) => (/<ol class=\"gm-guesses\">[^]*?<\\/ol>/.exec(html)?.[0].match(/[→↗↑↖←↙↓↘]/gu) || []).length;\n")

    def test_three_straight_wins_open_level_2_with_five_tries_and_no_relief_line(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: streakOf(3) }));
            const h = harness();
            await h.open();
            const first = h.dock.innerHTML;
            misses.slice(0, 4).forEach((c) => h.click(c));
            const mid = h.dock.innerHTML;
            h.click(misses[4]);
            const end = h.dock.innerHTML, s = saved();
            h.close();
            out({ label: /class="gm-level-box"><summary><b>Nivel 2<\\/b> · Un intento menos/.test(first),
                  fold: first.includes('Con 3 aciertos seguidos subes de nivel') && first.includes('<b>Nivel 1</b> · 6 intentos'),
                  rules: first.includes('tienes 5 intentos'),
                  reliefFirst: relief(first), reliefMid: relief(mid), reliefEnd: relief(end), midOpen: unlockedClues(mid),
                  badge: mid.includes('gm-mode-badge gm-level">Nivel 2<'), count: mid.includes('4/5'),
                  over: end.includes('gm-end'), share: /n\\.º \\d+ · Nivel 2 · X\\/5/.test(end),
                  tomorrow: end.includes('Mañana vuelves al nivel 1.'), today: s.today, stats: s.stats,
                  result: end.includes('5 de 5 intentos · 5 de 6 pistas'), clues: /Pistas: 5\\/6/.test(end),
                  arrows: [arrowsIn(mid), arrowsIn(end)], km: [mid, end].map((html) => (/<ol class="gm-guesses">[^]*?<\\/ol>/.exec(html)[0].match(/: [\\d.]+ km/g) || []).length),
                  bands: (mid.match(/: (entre \\d+ y \\d+ km|a más de 500 km)(?: ·|<)/g) || []).length,
                  bandsOk: misses.slice(0, 4).every((c) => { const km = P.cellKm(w.grid, proj, c, cell), b = Lv.bandOf(2, km);
                    return mid.includes(b.hi == null ? `a más de ${b.lo} km` : `entre ${b.lo} y ${b.hi} km`) && b.lo < km && (b.hi == null || km <= b.hi); }),
                  trend: (mid.match(/ · más (cerca|lejos)/g) || []).length,
                  bandsFold: first.includes('tramos de 10 km hasta los 100 km, de 100 km hasta los 500 km'),
                  badgeFold: /<details class="gm-level-box gm-level-on"><summary class="gm-mode-badge gm-level">Nivel 2<\\/summary>/.test(mid) });
        """)
        self.assertTrue(got["label"] and got["fold"] and got["rules"])
        self.assertFalse(got["reliefFirst"] or got["reliefMid"])  # clue 2 is open by the second miss, without the line
        self.assertEqual(got["midOpen"], 5)
        self.assertTrue(got["reliefEnd"])  # the end shows every clue in full
        # E720: while the game is on, each guess says how far the hex is but not which way; the end shows the way too.
        self.assertEqual(got["arrows"], [0, 5])
        # E764: and a band of km instead of the km, with «más cerca / más lejos» as before; the end shows the km.
        self.assertEqual(got["km"], [0, 5])
        self.assertEqual((got["bands"], got["trend"]), (4, 3))
        self.assertTrue(got["bandsOk"] and got["bandsFold"])
        self.assertTrue(got["badge"] and got["count"] and got["badgeFold"])  # the rules stay one click away
        # The miss that ends the game opens no clue: clue 6 was never shown, so it is neither counted nor charged.
        self.assertEqual(got["today"]["clues"], 5)
        self.assertTrue(got["result"] and got["clues"])
        self.assertTrue(got["over"] and got["share"] and got["tomorrow"])
        self.assertEqual((got["today"]["level"], len(got["today"]["guesses"])), (2, 5))
        self.assertEqual((got["stats"]["streak"], got["stats"]["played"]), (0, 4))

    def test_level_2_plays_on_the_flat_map_until_the_game_ends(self):
        # E651 (e), David: level 2 also flattens the map as «Sin relieve» does, cover on the minimap included; level 1
        # in a Normal game does not.
        got = run(self.SETUP + """
            const flatOf = (h) => h.layers.find((l) => l.id === 'game-flat');
            mem.set(KEY, JSON.stringify({ stats: streakOf(3) }));
            const h = harness();
            await h.open();
            const on = flatOf(h).visible(), cover = h.covers.has('game');
            h.click(cell);
            const won = flatOf(h).visible();
            h.close();
            mem.clear();
            mem.set(KEY, JSON.stringify({ stats: streakOf(1) }));
            const h1 = harness();
            await h1.open();
            const one = flatOf(h1).visible(), oneCover = h1.covers.has('game');
            h1.close();
            out({ on, cover, won, one, oneCover });
        """)
        self.assertEqual((got["on"], got["cover"], got["won"]), (True, True, False))
        self.assertEqual((got["one"], got["oneCover"]), (False, False))

    def test_a_third_straight_win_says_tomorrow_is_level_2(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: streakOf(2) }));
            const h = harness();
            await h.open();
            const first = h.dock.innerHTML;
            h.click(cell);
            const end = h.dock.innerHTML;
            h.close();
            out({ line: /<b>Nivel 1<\\/b> · Si aciertas hoy, mañana juegas con un intento menos\\./.test(first),
                  tomorrow: end.includes('Mañana juegas en el nivel 2.'), level: saved().today.level,
                  share: /n\\.º \\d+ · 1\\/6/.test(end) });
        """)
        self.assertTrue(got["line"] and got["tomorrow"] and got["share"])
        self.assertEqual(got["level"], 1)

    def test_level_1_without_a_streak_shows_nothing_new(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: streakOf(3, day - 2) })); // the streak lapsed yesterday
            const h = harness();
            await h.open();
            const first = h.dock.innerHTML;
            h.click(far);
            const after = h.dock.innerHTML;
            h.close();
            out({ level: saved().today.level, any: [first, after].some((x) => x.includes('gm-level')), relief: relief(after),
                  rules: first.includes('tienes 6 intentos'), count: after.includes('1/6'), arrows: arrowsIn(after) });
        """)
        self.assertEqual(got["level"], 1)
        self.assertFalse(got["any"])
        self.assertTrue(got["relief"] and got["rules"] and got["count"])
        self.assertEqual(got["arrows"], 1)  # level 1 points the way from the first guess

    def test_a_reload_keeps_the_level_and_an_old_save_is_level_1(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: streakOf(3) }));
            const h = harness();
            await h.open();
            h.click(far);
            h.close();
            // Another tab finished yesterday's streak differently meanwhile: today's game keeps the level it began with.
            mem.set(KEY, JSON.stringify({ ...saved(), stats: streakOf(0) }));
            const again = harness();
            await again.open();
            const kept = [saved().today.level, again.dock.innerHTML.includes('1/5')];
            again.close();
            mem.set(KEY, JSON.stringify({ today: { day, cell, guesses: [far], clues: 2 }, stats: streakOf(5) }));
            const old = harness();
            await old.open();
            const legacy = [old.dock.innerHTML.includes('1/6'), old.dock.innerHTML.includes('gm-level')];
            old.close();
            // A game saved before the levels with a mode and no guess yet: level 1, and no line asking for wins it has.
            mem.set(KEY, JSON.stringify({ today: { day, cell, mode: 'flat', guesses: [], clues: 1 }, stats: streakOf(5) }));
            const fresh = harness();
            await fresh.open();
            const unguessed = [fresh.dock.innerHTML.includes('tienes 6 intentos'), fresh.dock.innerHTML.includes('gm-level'), fresh.dock.innerHTML.includes('aciertos seguidos')];
            fresh.close();
            out({ kept, legacy, unguessed });
        """)
        self.assertEqual(got["kept"], [2, True])
        self.assertEqual(got["legacy"], [True, False])
        self.assertEqual(got["unguessed"], [True, False, False])

    def test_without_storage_level_1_and_no_label(self):
        got = run(self.SETUP + """
            const boom = () => { throw new Error('blocked'); };
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: boom, setItem: boom, removeItem: boom } });
            const h = harness();
            await h.open();
            const html = h.dock.innerHTML;
            h.click(far);
            const after = h.dock.innerHTML;
            h.close();
            out({ label: html.includes('gm-level'), relief: relief(after), count: after.includes('1/6') });
        """)
        self.assertEqual((got["label"], got["relief"], got["count"]), (False, True, True))

    def test_one_clue_on_level_2_has_five_tries_and_clue_1_only(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { ...streakOf(3), played: 30, won: 30 }, mode: 'one' }));
            const h = harness();
            await h.open();
            misses.slice(0, 4).forEach((c) => h.click(c));
            const mid = h.dock.innerHTML;
            h.click(misses[4]);
            const end = h.dock.innerHTML;
            h.close();
            out({ open: unlockedClues(mid), count: mid.includes('4/5'), badges: (mid.match(/gm-mode-badge/g) || []).length,
                  share: /n\\.º \\d+ · Una pista · Nivel 2 · X\\/5/.test(end), endOpen: unlockedClues(end) });
        """)
        self.assertEqual((got["open"], got["count"], got["badges"]), (1, True, 2))
        self.assertTrue(got["share"])
        self.assertEqual(got["endOpen"], 6)

    def test_the_diary_logs_the_level_and_its_exact_line_says_it(self):
        got = run(self.SETUP + """
            const D = await import('./web/js/ext/game/diary.js');
            const DP = await import('./web/js/ext/game/diaryPanel.js');
            mem.set(KEY, JSON.stringify({ stats: streakOf(3) }));
            const h = harness();
            await h.open();
            misses.slice(0, 5).forEach((c) => h.click(c));
            h.close();
            const entries = JSON.parse(mem.get('spainciv.diario')).entries;
            out({ entry: entries.find((e) => e.k === 'hex'), exact: DP.exactLines(entries) });
        """)
        self.assertEqual((got["entry"]["level"], got["entry"]["tries"], got["entry"]["won"], got["entry"]["clues"]), (2, 5, False, 5))
        self.assertTrue(got["exact"][0].startswith("Hexágono: 5 de 5 intentos"))
        self.assertTrue(got["exact"][0].endswith(" · nivel 2"))


@unittest.skipUnless(NODE, "node is not installed")
class LevelDiaryTest(unittest.TestCase):
    def test_a_level_2_loss_with_five_tries_is_kept_and_a_level_1_one_is_not(self):
        got = run(DIARY + """
            const lost = (extra) => hex(4, pool[4], { won: false, tries: 5, points: 0, ...extra });
            const keep = (e) => D.normalize({ entries: [e] }, fipsSet);
            out({ two: keep(lost({ level: 2 })), one: keep(lost({ level: 1 })), plain: keep(lost({})),
                  six: keep(hex(4, pool[4], { won: false, tries: 6, points: 0 })), bad: [0, 3, '2', null].map((level) => keep(lost({ level })).length),
                  wonTwo: keep(hex(4, pool[4], { level: 2, tries: 6 })).length,
                  exact: [DP.exactLines(keep(lost({ level: 2 }))), DP.exactLines(keep(hex(4)))] });
        """)
        self.assertEqual(len(got["two"]), 1)
        self.assertEqual(got["two"][0]["level"], 2)
        self.assertEqual(got["one"], [])
        self.assertEqual(got["plain"], [])  # an entry without a level is level 1: a loss takes six tries
        self.assertEqual(len(got["six"]), 1)
        self.assertNotIn("level", got["six"][0])  # an old entry is kept as it was
        self.assertEqual(got["bad"], [0, 0, 0, 0])
        self.assertEqual(got["wonTwo"], 0)  # six tries on a five-try level
        self.assertTrue(got["exact"][0][0].endswith("· nivel 2"))
        self.assertNotIn("nivel", got["exact"][1][0])

    def test_the_exact_line_in_english(self):
        got = run(DIARY + """out(DP.exactLines(D.normalize({ entries: [hex(4, pool[4], { level: 2, tries: 2 })] }, fipsSet)));""", "en")
        self.assertTrue(got[0].startswith("Hex: 2 of 5 tries"))
        self.assertTrue(got[0].endswith(" · level 2"))


@unittest.skipUnless(NODE, "node is not installed")
class LevelCopyTest(unittest.TestCase):
    def test_level_sentences_keep_the_webs_rules_in_both_languages(self):
        for lang in ("es", "en"):
            got = run(f"const lines = {list(LINES)!r}, fold = {list(FOLD)!r};\n" + """
                const { t } = await import('./web/js/i18n.js');
                const L = await import('./web/js/ext/game/levels.js'), args = { n: 2, tries: L.guessesOf(1), streak: L.LEVELS[1].streak, ...L.KM_BANDS_RULE };
                out({ lines: [...lines.map((k) => t(k, args)), t('game.level.up', { n: 1 })], fold: fold.map((k) => t(k, args)) });
            """, lang)
            for line in got["lines"]:
                self.assertEqual(copy.web_problems(line, lang), [], line)
            for line in got["fold"]:
                self.assertEqual(copy.fold_problems(line, lang), [], line)
            self.assertNotIn("{", "".join(got["lines"] + got["fold"]))  # every placeholder filled
            if lang == "en":
                for line in got["lines"] + got["fold"]:
                    for word in ("nivel", "intentos", "pista", "relieve", "aciertos"):
                        self.assertNotIn(word, line.lower())

    def test_the_fold_says_the_numbers_levels_js_holds(self):
        # The tries and the streak come from LEVELS, never from the copy; and on level 2 the misses open clue 5 at most,
        # so the last clue is only bought, as its sentence says.
        got = run(LEVELS + """
            const { t } = await import('./web/js/i18n.js');
            out({ one: t('game.level.1.about', { tries: L.guessesOf(1) }), rule: t('game.level.rule', { streak: L.LEVELS[1].streak }),
                  tries: [L.guessesOf(1), L.guessesOf(2)], streak: L.LEVELS[1].streak, clues: P.CLUES.length,
                  last: [5, 6].map((n) => M.cluesAfterGuess('normal', 1, n - 1, false)) });
        """.replace("const { t }", "const M = await import('./web/js/ext/game/modes.js');\n            const { t }"))
        self.assertTrue(got["one"].startswith(f"{got['tries'][0]} intentos"))
        self.assertEqual(got["rule"].count(str(got["streak"])), 2)
        self.assertLess(got["tries"][1], got["clues"])
        self.assertEqual(got["last"], [got["clues"] - 1, got["clues"]])  # four misses open clue 5, five would open clue 6


if __name__ == "__main__":
    unittest.main()
