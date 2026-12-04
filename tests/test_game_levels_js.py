"""The levels of «Adivina el hexágono» (web/js/ext/game/levels.js; DECISIONS A340, E650, E651): three straight wins put
the player on level 2, with a try less and clue 2 without its «Relieve» line while the game is on; the hex and its
clues stay everyone's. The level in the share text, the result card, the diary and the dock. Run with node on Spain's
data; skipped without it."""

import unittest

from tests.test_game_js import NODE, run

LEVELS = "const L = await import('./web/js/ext/game/levels.js');\n"


@unittest.skipUnless(NODE, "node is not installed")
class LevelsTest(unittest.TestCase):
    def test_the_level_follows_the_streak_as_the_day_starts(self):
        got = run(LEVELS + """
            const day = 40, s = (n, last = day - 1) => ({ played: n, won: n, streak: n, best: n, lastDay: last, lastWin: last });
            out({ levels: [0, 2, 3, 7].map((n) => L.levelFor(s(n), day)), lapsed: L.levelFor(s(5, day - 2), day),
                  none: [L.levelFor(null, day), L.levelFor(undefined, day)],
                  next: [L.nextLevel(s(3, day), day), L.nextLevel({ ...s(4, day - 1), streak: 0, lastDay: day }, day)],
                  toNext: [0, 1, 2, 3].map((n) => L.winsToNext(s(n), day)), guesses: L.LEVELS.map((l) => L.guessesOf(l.id)),
                  max: P.MAX_GUESSES, valid: [1, 2, 0, 3, "2", null, undefined, 1.5].map(L.validLevel) });
        """)
        self.assertEqual(got["levels"], [1, 1, 2, 2])
        self.assertEqual(got["lapsed"], 1)  # a day without a win ends the streak, and the level with it
        self.assertEqual(got["none"], [1, 1])
        self.assertEqual(got["next"], [2, 1])  # a third straight win today, then a loss
        self.assertEqual(got["toNext"], [3, 2, 1, 0])
        self.assertEqual(got["guesses"], [got["max"], got["max"] - 1])
        self.assertEqual(got["valid"], [1, 2, None, None, None, None, None, None])

    def test_visible_clues_hide_the_relief_line_only_while_the_game_is_on(self):
        got = run(LEVELS + """
            const list = P.buildClues(g, P.dailyCell(pool, 5)), before = JSON.stringify(list);
            const labels = (l) => l.map((c) => c.facts.map((f) => f.label));
            const on = L.visibleClues(list, 2, false);
            out({ full: labels(list), on: labels(on), over: labels(L.visibleClues(list, 2, true)),
                  one: labels(L.visibleClues(list, 1, false)), untouched: JSON.stringify(list) === before,
                  fresh: on.every((c, k) => c !== list[k]) });
        """)
        self.assertIn("Relieve", got["full"][1])
        self.assertEqual(got["on"][1], [x for x in got["full"][1] if x != "Relieve"])
        self.assertEqual(got["on"][:1] + got["on"][2:], got["full"][:1] + got["full"][2:])
        self.assertEqual(got["over"], got["full"])
        self.assertEqual(got["one"], got["full"])
        self.assertTrue(got["untouched"] and got["fresh"])

    def test_every_level_plays_the_same_puzzle(self):
        # A level filters what is shown, never what is built: the same clues on 60 days, and the relief fact is the one
        # with the id the level hides.
        got = run(LEVELS + """
            const { t } = await import('./web/js/i18n.js');
            const relief = t('game.f.relief'), bad = [];
            for (let d = 1; d <= 60; d++) {
              const list = P.buildClues(g, P.dailyCell(pool, d));
              const full = list[1].facts, on = L.visibleClues(list, 2, false)[1].facts;
              const gone = full.filter((f) => !on.includes(f));
              if (gone.length !== 1 || gone[0].id !== 'relief') bad.push([d, 'gone', gone.map((f) => f.label)]);
              if (full.some((f) => (f.label === relief) !== (f.id === 'relief'))) bad.push([d, 'id']);
              if (list.flat().some((c) => c.facts.some((f) => f.id && f.id !== 'relief'))) bad.push([d, 'other id']);
            }
            out(bad);
        """)
        self.assertEqual(got, [])

    def test_level_2_weakens_clue_2_and_never_the_rest(self):
        # Over the first year: without the relief line clue 2 leaves as many hexes or more; from clue 3 on nothing
        # changes, and the last clue still settles every day.
        got = run(LEVELS + """
            const days = Array.from({ length: 365 }, (_, k) => P.dailyCell(pool, k + 1));
            const a = days.map((c) => P.candidates(g, c)), b = days.map((c) => P.candidates(g, c, { hide: L.LEVELS[1].hide }));
            const median = (rows, k) => { const x = rows.map((r) => r[k]).sort((p, q) => p - q); return x[x.length >> 1]; };
            out({ one: [0, 1, 2, 3, 4, 5].map((k) => median(a, k)), two: [0, 1, 2, 3, 4, 5].map((k) => median(b, k)),
                  wider: b.every((r, k) => r[1] >= a[k][1]), changed: b.filter((r, k) => r[1] !== a[k][1]).length,
                  fifth: Math.max(...b.map((r) => r[4])) });
        """)
        self.assertGreaterEqual(got["two"][1], got["one"][1])
        self.assertEqual(got["two"][0], got["one"][0])
        self.assertEqual(got["two"][2:], got["one"][2:])
        self.assertTrue(got["wider"])
        self.assertGreater(got["changed"], 0)
        self.assertLessEqual(got["fifth"], 3)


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


if __name__ == "__main__":
    unittest.main()
