"""The daily game "Adivina el hexágono" (web/js/ext/game/puzzle.js): the day's hex, distances, points, the share
text, the saved game and stats, the clues it builds from Spain's data (sites/es/data) and how far they narrow the
answer. Run with node; skipped without it."""

import json
import re
import unittest

from pipeline.build.node_site import ES_DATA, LOAD, NODE, NodeError, run as node_run

# Spain's data as the map prepares it (node_site.LOAD: load, out) and the puzzle module with its data.
PRELUDE = LOAD + """
const { formatLensValue } = await import('./web/js/ui/lenses.js');
const P = await import('./web/js/ext/game/puzzle.js');
const names = [...w.raw.counties, ...w.raw.states, ...cities].map((x) => x.name);
const people = load('personajes').people;
const files = { w, proj, lenses, names, cities, people, wonders: load('wonders').wonders, resources: load('resources'),
                infrastructure: load('infrastructure') };
const battles = load('batallas');
const silos = load('silos');
await lensValues(P.LENS_IDS); // what loadGameData fetches before the game starts
const g = P.gameData({ ...files, battles, silos });
const pool = g.pool; // land hexes with things of their own, in cell order
const own = (cell) => [w.raw.counties[w.raw.county[cell]].name, ...w.raw.states[w.raw.owner[cell]].name.split('/')];
"""

# The puzzle module alone, for the tests of its pure functions (dates, points, share text): no game data to prepare.
MODEL = LOAD + "const P = await import('./web/js/ext/game/puzzle.js');\n"


def run(body: str, lang: str = "es", prelude: str = PRELUDE):
    """node_run, with a failing script as a test failure (node's stderr), not an error."""
    try:
        return node_run(body, lang, ES_DATA, prelude)
    except NodeError as err:
        raise AssertionError(str(err)) from None


def model(body: str, lang: str = "es"):
    """run() on MODEL: a fraction of the time of the whole game's prelude."""
    return run(body, lang, MODEL)


@unittest.skipUnless(NODE, "node is not installed")
class DailyPickTest(unittest.TestCase):
    def test_day_number_follows_the_local_calendar_day(self):
        got = model("out([P.dayNumber(new Date(2026, 10, 27, 0, 1)), P.dayNumber(new Date(2026, 10, 27, 23, 59)), "
                  "P.dayNumber(new Date(2026, 10, 28, 0, 0)), P.dayNumber(new Date(2026, 10, 26, 12)), P.dayNumber(new Date(2027, 10, 27))]);")
        self.assertEqual(got, [1, 1, 2, 0, 366])

    def test_pool_is_land_with_distinctive_things_of_two_kinds(self):
        got = run("""
            const { t } = await import('./web/js/i18n.js');
            const things = new Set(P.SOURCES.map((s) => t(`game.k.${s.id}`)));
            out({ n: pool.length, land: g.land.length, sorted: pool.every((c, k) => !k || pool[k - 1] < c),
                  land_ok: pool.every((c) => w.raw.owner[c] >= 0 && w.raw.county[c] >= 0),
                  kinds_ok: pool.every((c) => g.kinds(c).size >= P.MIN_KINDS),
                  named_ok: pool.every((c) => things.has(P.buildClues(g, c)[2].facts[0].label)),
                  villarrobledo: pool.includes(12111), // the playtest's day 1: nothing of its own until the last clue
                  kinds: Object.fromEntries([...new Set(pool.flatMap((c) => [...g.kinds(c)]))].map((k) => [k, pool.filter((c) => g.kinds(c).has(k)).length])) });
        """)
        self.assertTrue(got["sorted"] and got["land_ok"] and got["kinds_ok"] and got["named_ok"])
        self.assertFalse(got["villarrobledo"])
        self.assertGreater(got["n"], 2.5 * 365)  # over two and a half years without a repeat
        self.assertLess(got["n"], got["land"] / 3)  # most of Spain's hexes have too little of their own
        for kind in ("fiestas", "castles", "museums", "people", "wonders", "works", "food", "city"):
            self.assertGreater(got["kinds"].get(kind, 0), 0, kind)

    def test_the_same_hex_for_everyone_and_no_repeat_until_the_pool_runs_out(self):
        got = run("""
            const days = Array.from({ length: pool.length }, (_, k) => P.dailyCell(pool, k + 1));
            out({ again: P.dailyCell([...pool], 1) === days[0], distinct: new Set(days).size, n: pool.length,
                  inPool: days.every((c) => pool.includes(c)), wraps: P.dailyCell(pool, pool.length + 1) === days[0],
                  before: P.dailyCell(pool, 0) === days[pool.length - 1], notInOrder: days.slice(0, 5).join() !== pool.slice(0, 5).join(),
                  first: days.slice(0, 3) });
        """)
        self.assertTrue(got["again"] and got["inPool"] and got["wraps"] and got["before"] and got["notInOrder"])
        self.assertEqual(got["distinct"], got["n"])
        # A changed seed, pool rule or epoch changes every day's puzzle: this pins them (day 1 is Guadix).
        self.assertEqual(got["first"], [16283, 16452, 15748])

    def test_battles_change_no_days_puzzle(self):
        # Battles name a clue but never make a hex notable (E308): the pool and the days are those without them.
        got = run("""
            const bare = P.gameData(files);
            const days = (x) => Array.from({ length: 60 }, (_, k) => P.dailyCell(x.pool, k + 1));
            out({ pool: bare.pool.join() === pool.join(), days: days(bare).join() === days(g).join(), first: days(g).slice(0, 3) });
        """)
        self.assertTrue(got["pool"] and got["days"])
        self.assertEqual(got["first"], [16283, 16452, 15748])

    def test_the_fourth_clue_names_a_battle_of_the_hex_by_its_kind_and_year(self):
        for lang, label, kinds in (("es", "Aquí se combatió", "Batalla|Asedio|Batalla naval"),
                                   ("en", "Fought here", "Battle|Siege|Naval battle")):
            got = run("""
                const bailen = battles.battles.find((b) => b.qid === 'Q1364346');
                const facts = (c) => P.buildClues(g, c)[3].facts;
                const withBattle = pool.filter((c) => facts(c).some((f) => f.label === LABEL));
                const fact = facts(bailen.cell).find((f) => f.label === LABEL);
                out({ fact: fact && fact.value, n: withBattle.length, fits: withBattle.every((c) => facts(c).every((f) => f.same(c))),
                      values: withBattle.map((c) => facts(c).find((f) => f.label === LABEL).value) });
            """.replace("LABEL", json.dumps(label)), lang)
            self.assertEqual(got["fact"], "Batalla (1808)" if lang == "es" else "Battle (1808)")
            self.assertGreater(got["n"], 100)
            self.assertTrue(got["fits"])
            bc = r" a\. C\." if lang == "es" else " BC"
            for v in got["values"]:  # the kind and one year, nothing else: no name, war or side
                self.assertRegex(v, rf"^({kinds}) \(\d+({bc})?\)$")

    def test_silos_change_no_days_puzzle(self):
        # A silo names a clue but never makes a hex notable (E468), like a battle.
        got = run("""
            const bare = P.gameData({ ...files, battles });
            const days = (x) => Array.from({ length: 60 }, (_, k) => P.dailyCell(x.pool, k + 1));
            out({ pool: bare.pool.join() === pool.join(), days: days(bare).join() === days(g).join() });
        """)
        self.assertTrue(got["pool"] and got["days"])

    def test_the_fourth_clue_names_a_silo_by_its_kind_type_and_year_without_its_name(self):
        for lang, label, value in (("es", "Aquí guardaba trigo el Estado", r"^(Silo|Granero|Castillo acondicionado)( tipo [A-Z/]+)? \(\d{4}\)$"),
                                   ("en", "The State stored wheat here", r"^(Silo|Granary|Castle fitted out as a store)(, type [A-Z/]+)? \(\d{4}\)$")):
            got = run("""
                const k = silos.units.qid.indexOf('Q19950632');  // Córdoba's silo, 1950, type T: the oldest of its hex
                const facts = (c) => P.buildClues(g, c)[3].facts;
                const withSilo = pool.filter((c) => facts(c).some((f) => f.label === LABEL));
                const first = silos.units.cell.indexOf(silos.units.cell[k]);
                const cordoba = P.buildClues(g, silos.units.cell[k])[3].facts.find((f) => f.label === LABEL);
                const siloNames = (c) => silos.units.qid.flatMap((_, j) => (silos.units.cell[j] === c ? [silos.units.name[j]] : []));
                out({ first: first === k, cordoba: cordoba?.value ?? null, n: withSilo.length, fits: withSilo.every((c) => facts(c).every((f) => f.same(c))),
                      values: withSilo.map((c) => facts(c).find((f) => f.label === LABEL).value),
                      named: withSilo.filter((c) => siloNames(c).some((n) => facts(c).some((f) => f.value.includes(n)))).length });
            """.replace("LABEL", json.dumps(label)), lang)
            self.assertTrue(got["first"])
            self.assertEqual(got["cordoba"], "Silo tipo T (1950)" if lang == "es" else "Silo, type T (1950)")
            self.assertGreater(got["n"], 100)
            self.assertTrue(got["fits"])
            self.assertEqual(got["named"], 0)
            for v in got["values"]:  # the kind, the type and the year: no name
                self.assertRegex(v, value)

    def test_the_battle_clue_names_no_place_on_the_first_365_days(self):
        # Wikidata's battle names carry places in forms a mask misses (Vitoria for Vitoria-Gasteiz, Cherta for Xerta,
        # Seo de Urgel for la Seu d'Urgell): the clue must not hold any word of the answer's municipality or province,
        # accent-folded, nor of the battle's own name beyond its kind.
        got = run("""
            const fold = (s) => s.normalize('NFD').replace(/\\p{M}/gu, '').toLowerCase();
            const words = (s) => fold(s).match(/\\p{L}{3,}/gu) || [];
            const leaks = [];
            let days = 0;
            for (let k = 1; k <= 365; k++) {
              const cell = P.dailyCell(pool, k);
              const f = P.buildClues(g, cell)[3].facts.find((x) => x.label === 'Aquí se combatió');
              if (!f) continue;
              days++;
              const kind = new Set(battles.kinds.flatMap((x) => words(x.name)));
              const named = new Set([...own(cell), ...battles.battles.filter((b) => b.cell === cell).map((b) => b.name)]
                .flatMap(words).filter((x) => !kind.has(x)));
              const hit = words(f.value).filter((x) => named.has(x));
              if (hit.length) leaks.push([k, f.value, hit]);
            }
            out({ days, leaks });
        """)
        self.assertGreater(got["days"], 50)
        self.assertEqual(got["leaks"], [])

    def test_a_game_saved_for_another_hex_starts_afresh(self):
        got = model("""
            const saved = { today: { day: 1, cell: 16283, guesses: [9492], clues: 2 } };
            out([P.savedGame(saved, 1, 16283), P.savedGame(saved, 1, 14118), P.savedGame(saved, 2, 16283),
                 P.savedGame({ today: { day: 1, guesses: [9492], clues: 2 } }, 1, 16283), P.savedGame({}, 1, 16283), P.savedGame(null, 1, 1)]);
        """)
        self.assertEqual(got[0], {"day": 1, "cell": 16283, "guesses": [9492], "clues": 2})
        self.assertEqual(got[1:], [None, None, None, None, None])  # another hex, another day, a game saved before cells were

    def test_two_tabs_join_into_one_game(self):
        got = run("""
            const mine = { day: 1, cell: 5, mode: 'normal', guesses: [1, 2], clues: 3 };
            out([P.joinToday(mine, { guesses: [7], clues: 2, mode: 'flat' }, 6),
                 P.joinToday(mine, { guesses: [1, 2, 3, 4, 5], clues: 6 }, 6),
                 P.joinToday(mine, { guesses: [], clues: 1, mode: 'one' }, 6),
                 P.joinToday(mine, { guesses: [9], clues: 99 }, 6, 6),
                 P.joinToday(mine, null, 6)]);
        """)
        self.assertEqual(got[0], {"day": 1, "cell": 5, "mode": "flat", "guesses": [7, 1, 2], "clues": 3})
        self.assertEqual(got[1]["guesses"], [1, 2, 3, 4, 5])  # nothing lost, nothing twice
        self.assertEqual(got[1]["clues"], 6)
        self.assertEqual(got[2]["mode"], "normal")  # a mode chosen in a tab with no guess yet does not win
        self.assertEqual((got[3]["guesses"], got[3]["clues"]), ([9, 1, 2], 6))
        self.assertEqual(got[4]["guesses"], [1, 2])


@unittest.skipUnless(NODE, "node is not installed")
class DistanceAndPointsTest(unittest.TestCase):
    def test_distances_are_on_the_ground_even_across_the_canary_inset(self):
        got = run("""
            const at = (lon, lat) => { // the map hex nearest a lon/lat, by brute force over the land
              let best = -1, bd = Infinity;
              for (let i = 0; i < w.grid.size; i++) {
                if (w.raw.owner[i] < 0) continue;
                const [x, y] = proj.inverse(w.grid.cx(i), w.grid.cy(i)), d = (x - lon) ** 2 + (y - lat) ** 2;
                if (d < bd) { bd = d; best = i; }
              }
              return best;
            };
            const madrid = at(-3.7038, 40.4168), bcn = at(2.1734, 41.3851), lpa = at(-15.43, 28.1);
            out([P.cellKm(w.grid, proj, madrid, madrid), P.cellKm(w.grid, proj, madrid, bcn), P.cellKm(w.grid, proj, madrid, lpa),
                 P.haversineKm([-3.7038, 40.4168], [2.1734, 41.3851])]);
        """)
        self.assertEqual(got[0], 0)
        self.assertAlmostEqual(got[1], got[3], delta=12)  # hex centres are within ~6 km of the cities
        self.assertAlmostEqual(got[3], 505, delta=3)
        self.assertAlmostEqual(got[2], 1750, delta=30)  # Madrid–Las Palmas, not the inset's map distance

    def test_arrow_points_from_the_guess_to_the_hex_on_the_map(self):
        got = model("""
            const hg = { cx: (i) => [0, 10, 0, -10, 10][i], cy: (i) => [0, 0, -10, 0, 10][i] };
            out([P.arrow(hg, 0, 1), P.arrow(hg, 0, 2), P.arrow(hg, 0, 3), P.arrow(hg, 0, 4), P.arrow(hg, 4, 0), P.arrow(hg, 0, 0)]);
        """)
        self.assertEqual(got, ["→", "↑", "←", "↘", "↖", ""])  # map y runs down

    def test_points_and_squares(self):
        got = model("""out([[0, 25, 25.4, 312.5, 600, 900].map(P.distancePoints), [25, 26, 100, 101, 300, 301].map(P.square)]);""")
        self.assertEqual(got[0], [100, 100, 100, 50, 0, 0])
        self.assertEqual(got[1], ["🟩", "🟨", "🟨", "🟧", "🟧", "🟥"])

    def test_every_miss_costs_and_a_loss_scores_under_every_win(self):
        # E721: CLUE_COST for every clue after the first or every missed try, whichever are more; a loss at most LOST_MAX.
        got = model("""
            const s = (kms, won, clues, over = true) => P.score({ kms, won, clues, over });
            const miss = (n) => Array(n).fill(700);
            out({ first: s([10], true, 1), third: s([...miss(2), 10], true, 3), bought: s([10], true, 4),
                  oneClue: s([...miss(3), 10], true, 1), oneLoss: s([...miss(5), 30], false, 1), normalLoss: s([...miss(5), 200], false, 6),
                  level2Loss: s([...miss(4), 26], false, 5), far: s(miss(6), false, 6), playing: s([...miss(1), 26], false, 3, false),
                  worstWin: s([...miss(5), 10], true, 6), max: P.LOST_MAX, cost: P.CLUE_COST });
        """)
        self.assertEqual((got["first"], got["third"], got["bought"]), (100, 80, 70))  # Normal wins score as before
        self.assertEqual(got["oneClue"], 70)  # «Una pista»: three misses cost 30 with no clue opened
        self.assertEqual(got["oneLoss"], 39)  # 99 for 30 km, less six misses (it scored 99 before E721)
        self.assertEqual(got["normalLoss"], 10)  # 70 for 200 km, less six misses
        self.assertEqual(got["worstWin"], 50)
        self.assertEqual(got["max"], got["worstWin"] - 1)
        self.assertEqual(got["level2Loss"], got["max"])  # 100 less five misses would tie the worst win
        self.assertEqual(got["far"], 0)
        self.assertEqual(got["playing"], 80)  # a game still on is not capped

    def test_standing_wins_within_hit_km_and_ends_after_six_guesses(self):
        got = run("""
            const cell = P.dailyCell(pool, 1), far = pool.find((c) => P.cellKm(w.grid, proj, c, cell) > 400);
            const s = (guesses, clues = 1) => P.standing({ grid: w.grid, proj, cell, guesses, clues });
            out([s([cell]), s([far, far, far, far, far], 5).over, s(Array(6).fill(far), 9)]);
        """)
        self.assertEqual(got[0], {"kms": [0], "best": 0, "won": True, "over": True, "clues": 1})
        self.assertFalse(got[1])
        self.assertTrue(got[2]["over"])
        self.assertFalse(got[2]["won"])
        self.assertEqual(got[2]["clues"], 6)


@unittest.skipUnless(NODE, "node is not installed")
class ShareAndStatsTest(unittest.TestCase):
    BODY = """out([P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, url: 'https://x/#juego' }),
                   P.shareText({ day: 3, kms: [700, 650, 640, 630, 620, 610], won: false, clues: 6, url: 'u' })]);"""

    def test_share_text_in_both_languages_without_the_place(self):
        es = model(self.BODY)
        self.assertEqual(es[0], "Adivina el hexágono n.º 12 · 4/6 · 70 puntos\n🟥🟧🟨🟩\nPistas: 4/6\nhttps://x/#juego")
        self.assertEqual(es[1], "Adivina el hexágono n.º 3 · X/6 · 0 puntos\n🟥🟥🟥🟥🟥🟥\nPistas: 6/6\nu")
        en = model(self.BODY, "en")
        self.assertEqual(en[0], "Guess the hex No. 12 · 4/6 · 70 points\n🟥🟧🟨🟩\nClues: 4/6\nhttps://x/#juego")
        self.assertIn("X/6 · 0 points", en[1])

    def test_share_text_names_the_mode_when_it_is_not_normal(self):
        body = """out([P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 1, mode: 'one', url: 'u' }),
                       P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, mode: 'flat', url: 'u' }),
                       P.shareText({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 4, mode: 'normal', url: 'u' }),
                       P.bandsLegend()]);"""
        es = model(body)
        self.assertEqual(es[0], "Adivina el hexágono n.º 12 · Una pista · 4/6 · 70 puntos\n🟥🟧🟨🟩\nPistas: 1/6\nu")
        self.assertTrue(es[1].startswith("Adivina el hexágono n.º 12 · Sin relieve · 4/6 · 70 puntos\n"))
        self.assertEqual(es[2], "Adivina el hexágono n.º 12 · 4/6 · 70 puntos\n🟥🟧🟨🟩\nPistas: 4/6\nu")
        self.assertTrue(es[3].startswith("🟩 a 25 km o menos · 🟨 hasta 100 km · 🟧 hasta 300 km · 🟥 más lejos."))
        en = model(body, "en")
        self.assertTrue(en[0].startswith("Guess the hex No. 12 · One clue · 4/6 · 70 points\n"))
        self.assertTrue(en[1].startswith("Guess the hex No. 12 · No relief · 4/6 · 70 points\n"))
        self.assertTrue(en[3].startswith("🟩 25 km or less · 🟨 up to 100 km · 🟧 up to 300 km · 🟥 farther."))
        for text in en:
            for word in ("Pista", "Sin relieve", "Una", "puntos", "hasta", "lejos", "regla"):
                self.assertNotIn(word, text)

    def test_the_bands_drive_the_squares(self):
        got = model("""out([P.BANDS, P.SQUARES, P.BANDS.map(P.square), P.BANDS.map((b) => P.square(b + 0.01)), Object.keys(P.SQUARE_COLOR)]);""")
        self.assertEqual(got[0], [25, 100, 300])
        self.assertEqual(got[2], got[1][:3])
        self.assertEqual(got[3], got[1][1:])
        self.assertEqual(got[4], got[1])

    def test_the_end_says_how_long_until_midnight(self):
        for lang, want, ticked in (
                ("es", ["Faltan 3 h 12 min para medianoche.", "Falta 1 h para medianoche.", "Faltan 2 h para medianoche.",
                        "Falta 1 min para medianoche.", "Faltan 59 min para medianoche.", "Ya es otro día"], "Falta 1 h 1 min para medianoche."),
                ("en", ["3 h 12 min to midnight.", "1 h to midnight.", "2 h to midnight.", "1 min to midnight.",
                        "59 min to midnight.", "A new day has started"], "1 h 1 min to midnight.")):
            got = run("""
                const DL = await import('./web/js/ext/game/dailies.js');
                const { dateOfDay } = await import('./web/js/day.js');
                const day = 9, midnight = dateOfDay(day + 1).getTime(), min = 6e4;
                const lines = [192, 60, 120, 0.2, 58.5, -1].map((m) => DL.clockText(DL.minutesToNext(day, midnight - m * min)));
                const span = { dataset: { clock: String(day) }, textContent: '' };
                DL.tickClocks({ querySelectorAll: () => [span] }, midnight - 61 * min);
                out({ lines, ticked: span.textContent, html: DL.nextLine('today', 'game.next', day), alone: DL.nextLine('today', 'game.next') });
            """, lang)
            for line, start in zip(got["lines"], want):
                self.assertTrue(line.startswith(start), (lang, line))
            self.assertEqual(got["ticked"], ticked)
            self.assertIn('data-clock="9"', got["html"])
            self.assertNotIn("data-clock", got["alone"])  # a panel made on its own: the «mañana» line alone

    def test_streaks(self):
        got = model("""
            let s = P.recordResult(undefined, 5, true);
            const a = s;
            s = P.recordResult(s, 6, true);
            const b = s, again = P.recordResult(s, 6, false);
            s = P.recordResult(s, 8, true);
            const c = s;
            s = P.recordResult(s, 9, false);
            out([a, b, again === b || JSON.stringify(again) === JSON.stringify(b), c, s,
                 [P.currentStreak(b, 6), P.currentStreak(b, 7), P.currentStreak(b, 8), P.currentStreak(null, 8)]]);
        """)
        self.assertEqual(got[0], {"played": 1, "won": 1, "streak": 1, "best": 1, "lastDay": 5, "lastWin": 5})
        self.assertEqual(got[1], {"played": 2, "won": 2, "streak": 2, "best": 2, "lastDay": 6, "lastWin": 6})
        self.assertTrue(got[2])  # a day counts once
        self.assertEqual((got[3]["streak"], got[3]["best"]), (1, 2))  # day 7 was missed
        self.assertEqual(got[4], {"played": 4, "won": 3, "streak": 0, "best": 2, "lastDay": 9, "lastWin": 8})
        self.assertEqual(got[5], [2, 2, 0, 0])


@unittest.skipUnless(NODE, "node is not installed")
class CluesTest(unittest.TestCase):
    def test_masker_hides_place_names_as_whole_words(self):
        got = model("""const m = P.placeMasker(['Villaviciosa', 'Alicante/Alacant', 'Vic', 'Sella', 'Castro-Urdiales', "L'Hospitalet de Llobregat"], ['Vic']);
            out([m('Festival de la Manzana, Villaviciosa'), m('Hogueras de Alacant'), m('Salchichón de Vic'), m('Sellado de Vicente'),
                 m('Plaza de toros de Castro Urdiales'), m("Fira de l'Hospitalet de Llobregat"), m('VILLAVICIOSA y alicante'),
                 m('Miel de Villaviciosa (DOP)')]);""")
        self.assertEqual(got, ["Festival de la Manzana, …", "Hogueras de …", "Salchichón de …", "Sellado de Vicente",
                               "Plaza de toros de …", "", "", ""])  # a name that is mostly place says nothing: left out

    def test_readable_turns_hidden_places_into_prose(self):
        got = model("""out([P.readable('El Cascamorras de … y …'), P.readable('Festival de la Manzana, …'), P.readable("Fira de l'…"),
                       P.readable('Cordero Segureño (IGP)'), P.readable('Plaza de toros de …'), P.readable('… de Pascua')]);""")
        self.assertEqual(got, ["El Cascamorras", "Festival de la Manzana", "Fira", "Cordero Segureño (IGP)", "Plaza de toros",
                               "Pascua"])

    def test_sea_and_river_of_the_map_cities(self):
        # The sea and great-river clues read shore.js, shared with «Tres ciudades» (A204). Pinned from before that move:
        # a change in the rule or the data shows here.
        got = run("""
            const at = (n) => { const c = cities.find((x) => x.name === n).cell; return [g.river(c)?.name ?? null, g.river(c)?.by ?? null, g.sea(c)]; };
            out(Object.fromEntries(['Zaragoza', 'Sevilla', 'Valladolid', 'Toledo', 'Badajoz', 'Logroño', 'Barcelona', 'A Coruña',
              'Madrid', 'Cuenca', 'Jerez de la Frontera', 'Vitoria-Gasteiz', 'Bilbao'].map((n) => [n, at(n)])));
        """)
        self.assertEqual(got, {
            "Zaragoza": ["Ebro", "on", "200"], "Sevilla": ["Guadalquivir", "on", "100"], "Valladolid": ["Duero", "on", "far"],
            "Toledo": ["Tajo", "on", "far"], "Badajoz": ["Guadiana", "on", "200"], "Logroño": ["Ebro", "on", "100"],
            "Barcelona": [None, None, "coast"], "A Coruña": [None, None, "coast"], "Madrid": [None, None, "far"],
            "Cuenca": [None, None, "200"], "Jerez de la Frontera": ["Guadalquivir", "near", "30"],
            "Vitoria-Gasteiz": ["Ebro", "near", "100"], "Bilbao": [None, None, "30"]})

    def test_clues_come_from_the_data(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const { int } = await import('./web/js/format.js');
                const cell = P.dailyCell(pool, 1); // Guadix
                const clues = P.buildClues(g, cell);
                const L = (id) => lenses.get(id);
                out({ ids: clues.map((c) => c.id), titles: clues.map((c) => c.title), facts: clues.map((c) => c.facts.map(({ label, value }) => ({ label, value }))),
                      density: formatLensValue(L('density'), L('density').values[cell]),
                      lang: formatLensValue(L('languages'), L('languages').values[cell]),
                      stock: { label: L('livestock_main').name, value: formatLensValue(L('livestock_main'), L('livestock_main').values[cell]) },
                      relief: w.tables.relief.find((r) => r.id === w.relief[cell]).name, elev: `${int(world.elev[cell])} m`,
                      initial: w.raw.states[w.raw.owner[cell]].name[0], person: people.find((p) => p.cell === cell),
                      fiesta: t('game.k.fiestas'), zone: t('game.zone.s'), seaLabel: t('game.f.sea'), sea: t('game.sea.100'),
                      position: t('game.f.position') });
            """, lang)
            self.assertEqual(got["ids"], ["where", "people", "thing", "near", "city", "last"])
            self.assertTrue(all(got["titles"]) and all(got["facts"]), lang)
            flat = [f["value"] for clue in got["facts"] for f in clue]
            first = {f["label"]: f["value"] for f in got["facts"][0]}
            self.assertEqual(first[got["seaLabel"]], got["sea"])
            # Clue 2 names the main livestock of the hex's comarca: Guadix's is poultry.
            self.assertIn(got["stock"], got["facts"][1], lang)
            self.assertEqual(got["stock"], {"es": {"label": "Ganado principal", "value": "Aves"},
                                            "en": {"label": "Main livestock", "value": "Poultry"}}[lang])
            for v in (got["zone"], got["density"], got["lang"], got["relief"], got["elev"], f"«{got['initial']}»"):
                self.assertIn(v, flat, lang)
            self.assertIn(got["person"]["name"], " ".join(f["value"] for f in got["facts"][5]))  # the most famous native, last
            # The Cascamorras in clue 3, its place names hidden (E722: on two hexes, it comes before a native born on one
            # alone); the hex placed from the city of Granada by clue 5, unnamed first ("a city on the map"), then as the
            # province's capital (naming Granada would name the province).
            self.assertIn("El Cascamorras (", [f["value"] for f in got["facts"][2] if f["label"] == got["fiesta"]][0])
            self.assertFalse(any("…" in v for v in flat), lang)  # hidden places read as prose, never as "…"
            near, named = ([f["value"] for f in got["facts"][k] if f["label"] == got["position"]][0] for k in (3, 4))
            self.assertRegex(near, r"50 km")
            self.assertNotIn("Granada", near + named)

    def test_turnout_is_a_number_in_clue_2_where_the_hex_is_far_from_spain(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const L = lenses.get('participacion'), year = L.election_date.slice(0, 4);
                const label = t('game.f.turnout', { year });
                const fact = (c) => P.buildClues(g, c)[1].facts.find((f) => f.label === label) || null;
                const far = (c) => L.values[c] != null && Math.abs(L.values[c] - L.national) >= P.TURNOUT_GAP;
                const above = pool.find((c) => far(c) && L.values[c] > L.national), below = pool.find((c) => far(c) && L.values[c] < L.national);
                const near = pool.find((c) => L.values[c] != null && !far(c));
                const f = fact(above);
                out({ label, national: L.national, year, value: f && f.value, num: f && f.num, rate: L.values[above],
                      below: !!fact(below), near: fact(near),
                      everyFar: pool.every((c) => !!fact(c) === far(c)),
                      noParty: pool.slice(0, 200).every((c) => P.buildClues(g, c).every((k) => k.facts.every((x) => !/PSOE|PP|VOX|Bildu/.test(x.value)))) });
            """, lang)
            self.assertEqual(got["year"], "2023")
            self.assertEqual(got["label"], "Participación en las generales de 2023" if lang == "es"
                             else "Turnout at the 2023 general election")
            self.assertAlmostEqual(got["national"], 0.7041, places=4)  # CER, the municipal rows' own total
            self.assertTrue(got["num"], lang)  # a number: it does not narrow the map
            self.assertTrue(got["below"] and got["everyFar"], lang)
            self.assertIsNone(got["near"], lang)
            pct = round(got["rate"] * 100)
            self.assertEqual(got["value"], f"{pct}\u00a0% (España, residentes en España: 70\u00a0%)" if lang == "es"
                             else f"{pct}% (Spain, residents in Spain: 70%)")
            self.assertTrue(got["noParty"], lang)

    def test_many_centenarians_is_a_number_in_clue_2_where_the_hex_stands_out(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const L = lenses.get('centenarians'), label = t('game.f.centenarians');
                const fact = (c) => P.buildClues(g, c)[1].facts.find((f) => f.label === label) || null;
                const over = pool.find((c) => L.values[c] >= P.STANDOUT * L.national);
                const guadix = P.dailyCell(pool, 1);
                const f = fact(over);
                out({ national: L.national, over, value: f && f.value, num: f && f.num, rate: L.values[over],
                      guadix: fact(guadix), guadixRate: L.values[guadix],
                      everyOver: pool.every((c) => !!fact(c) === (L.values[c] >= P.STANDOUT * L.national)) });
            """, lang)
            self.assertAlmostEqual(got["national"], 3.66, places=2)  # 18,164 centenarians in the census of 2026
            self.assertIsNotNone(got["over"], lang)
            self.assertTrue(got["num"], lang)  # a number: it does not narrow the map
            times = got["rate"] / got["national"]
            rate, ratio = (f"{got['rate']:.1f}", f"{times:.1f}") if lang == "en" else (
                f"{got['rate']:.1f}".replace(".", ","), f"{times:.1f}".replace(".", ","))
            self.assertEqual(got["value"], f"{rate} por 10.000 ({ratio} veces España)" if lang == "es"
                             else f"{rate} per 10,000 ({ratio} times Spain's)")
            self.assertIsNone(got["guadix"], lang)  # day 1's clue 2 stays as it was: Guadix's 3.7 is under the cut
            self.assertLess(got["guadixRate"], 1.5 * got["national"])
            self.assertTrue(got["everyOver"], lang)

    def test_since_1900_is_a_number_in_clue_2_beyond_the_gap(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const L = lenses.get('poblacion_1900'), label = t('game.f.century');
                const fact = (c) => P.buildClues(g, c)[1].facts.find((f) => f.label === label) || null;
                const gap = (c) => L.values[c] != null && (L.values[c] >= P.CENTURY_GAP || L.values[c] <= 1 / P.CENTURY_GAP);
                const more = pool.find((c) => L.values[c] >= 2.85 && L.values[c] < 2.95);
                const fewer = pool.find((c) => L.values[c] > 0.3 && L.values[c] < 0.4);
                const cells = w.raw.owner.flatMap((o, c) => (o >= 0 && L.values[c] != null ? [c] : []));
                out({ more: fact(more), fewer: fact(fewer), everyGap: pool.every((c) => !!fact(c) === gap(c)),
                      share: cells.filter(gap).length / cells.length });
            """, lang)
            self.assertTrue(got["more"]["num"] and got["fewer"]["num"], lang)  # numbers: they do not narrow the map
            self.assertEqual(got["more"]["value"], "Hoy viven aquí casi tres personas por cada una de 1900" if lang == "es"
                             else "Today almost three people live here for each one in 1900")
            self.assertRegex(got["fewer"]["value"], r"^Hoy tiene (casi el|más del|el|cerca del) [34]\d % de la población de 1900$"
                             if lang == "es" else r"^Today it has (almost |over |about )?[34]\d% of its 1900 population$")
            self.assertTrue(got["everyGap"], lang)
            self.assertAlmostEqual(got["share"], 0.596, delta=0.01)  # E664: 59.6 % of the land hexes have the clue

    def test_clue_2_names_the_crop_on_the_map_and_fits_the_hexes_of_that_crop(self):
        for lang, label in (("es", "Cultivo en el mapa"), ("en", "Crop on the map")):  # the modelled split (E153)
            got = run("""
                const L = lenses.get('crops');
                const fact = (c) => P.buildClues(g, c)[1].facts.find((f) => f.label === LABEL) || null;
                const guadix = P.dailyCell(pool, 1), f = fact(guadix);
                const bare = pool.find((c) => L.values[c] == null);
                out({ value: f && f.value, num: f && f.num, crop: L.categories[L.values[guadix]].name,
                      fits: g.land.filter((c) => f.same(c)).length,
                      same: g.land.filter((c) => L.values[c] === L.values[guadix]).length,
                      bare: bare != null && fact(bare) });
            """.replace("LABEL", json.dumps(label)), lang)
            self.assertEqual(got["value"], got["crop"], lang)
            self.assertEqual(got["value"], "Frutos secos" if lang == "es" else "Nut trees")  # Guadix's almonds
            self.assertFalse(got["num"], lang)  # a category: it narrows the map
            self.assertEqual(got["fits"], got["same"], lang)
            self.assertIs(got["bare"], None, lang)  # "Hardly any crops" says nothing a reader can look for

    def test_clue_5_gives_the_provinces_most_characteristic_surname(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const L = lenses.get('apellido_frecuente'), label = t('game.f.surname');
                const fact = (c) => P.buildClues(g, c)[4].facts.find((f) => f.label === label) || null;
                const of = (c) => L.distinctive[w.raw.owner[c]];
                const guadix = P.dailyCell(pool, 1), f = fact(guadix);
                const hidden = (c) => P.placeMasker([], own(c))(of(c)) !== of(c);
                out({ label, value: f.value, num: f.num, want: of(guadix), province: w.raw.states[w.raw.owner[guadix]].name,
                      fits: g.land.filter((c) => f.same(c)).length, same: g.land.filter((c) => of(c) === of(guadix)).length,
                      everyDay: pool.every((c) => (fact(c)?.value ?? null) === (hidden(c) ? null : of(c))),
                      hidden: pool.filter(hidden).map(of).filter((x, k, a) => a.indexOf(x) === k) });
            """, lang)
            self.assertEqual(got["label"], "Apellido más característico de su provincia" if lang == "es"
                             else "The province's most characteristic surname")
            self.assertEqual(got["province"], "Granada")
            self.assertEqual(got["value"], got["want"], lang)
            self.assertFalse(got["num"], lang)  # a name: it narrows the map to the provinces that share it
            self.assertEqual(got["fits"], got["same"], lang)
            self.assertTrue(got["everyDay"], lang)  # on every day of the pool, unless it names the answer's place

    def test_surnames_that_are_also_place_names_stay_in_the_clue(self):
        """E289: a surname clue is a surname, so g.mask does not hide it, even when it is also the name of a town (often
        in another province: ALQUEZAR is Teruel's surname and a town in Huesca). Only the answer's own municipality or
        province takes it out. These are the surnames that are place names, by the game's mask or as INE writes them."""
        got = run("""
            const { normalize } = await import('./web/js/ext/apellidos/model.js');
            const L = lenses.get('apellido_frecuente'), label = 'game.f.surname';
            const places = new Set([...w.raw.counties.map((c) => c.name), ...w.raw.states.flatMap((s) => s.name.split('/'))].map(normalize));
            const named = [...new Set(L.distinctive)].filter((s) => g.mask(s) !== s || places.has(s)).sort();
            const { t } = await import('./web/js/i18n.js');
            const shown = (s) => pool.some((c) => L.distinctive[w.raw.owner[c]] === s
              && P.buildClues(g, c)[4].facts.some((f) => f.label === t(label) && f.value === s));
            out({ named, shown: named.filter(shown) });
        """)
        place_names = ["ALQUEZAR", "BAENA", "CARMONA", "ETXEBARRIA", "LUQUE", "SALMERON", "SEMPERE", "VELAYOS", "ZABALZA"]
        self.assertEqual(got["named"], place_names)
        self.assertEqual(got["shown"], place_names)  # each one is a clue on some day of the pool

    def test_every_fact_fits_its_own_answer(self):
        """The measure below counts the hexes a clue fits; the answer must always be one of them."""
        got = run("""
            out(pool.flatMap((c) => P.buildClues(g, c).flatMap((cl) => cl.facts.filter((f) => !f.same(c)).map((f) => [c, f.label, f.value]))));
        """)
        self.assertEqual(got, [])

    def test_no_clue_names_the_answer(self):
        """Over the whole pool no clue holds the answer's municipality or province name (a hyphen or a space alike)."""
        got = run(r"""
            const leaks = [];
            for (const cell of pool) {
              const text = P.buildClues(g, cell).flatMap((c) => c.facts.map((f) => `${f.label}: ${f.value}`)).join(' | ');
              for (const n of own(cell)) {
                const re = new RegExp(`(?<![\\p{L}])${n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/[\s-]+/g, '[\\s-]+')}(?![\\p{L}])`, 'iu');
                if (re.test(text)) leaks.push([cell, n, text]);
              }
            }
            out(leaks);
        """)
        self.assertEqual(got, [])


@unittest.skipUnless(NODE, "node is not installed")
class GuessabilityTest(unittest.TestCase):
    """How many land hexes of Spain still fit the clues after each one, over the first year of puzzles (P.candidates):
    a category or a name must match, a count must be there; numbers do not narrow (a reader cannot search the map for
    "42.8 years"). The playtest's day 1 under the old clues fitted 1,143 hexes until clue 4 and 11 after the last; with
    the main crop in clue 2 (E153), day 1 fits 46 hexes after clue 2 instead of 109, and the year's median 7 instead
    of 12. The battle in clue 4 (E308, its kind and year on 112 of the first 365 days) leaves the medians as they were: 189, 5, then 1
    from clue 3 on; so does the State silo in the same clue (E468, on 89 of those days). Clue 3 names the hex's thing on
    the most hexes up to VAGUE (E722): it left one hex on 355 of the first 365 days with the rarest thing, and on fewer
    now; the rarer things settle it in clue 4."""

    def test_each_clue_narrows_and_a_named_thing_settles_it_by_clue_4(self):
        got = run("""
            const rows = Array.from({ length: 365 }, (_, k) => P.candidates(g, P.dailyCell(pool, k + 1)));
            const median = (k) => { const a = rows.map((r) => r[k]).sort((x, y) => x - y); return a[a.length >> 1]; };
            out({ land: g.land.length, pool: pool.length, medians: [0, 1, 2, 3, 4, 5].map(median),
                  pinnedBy3: rows.filter((r) => r[2] === 1).length,
                  first: Math.min(...rows.map((r) => r[0])), fifth: Math.max(...rows.map((r) => r[4])),
                  narrowing: rows.every((r) => r.every((n, k) => !k || n <= r[k - 1])),
                  allFirst: Math.min(...pool.map((c) => P.candidates(g, c)[0])) });
        """)
        m = got["medians"]
        self.assertGreaterEqual(m[0], 50)  # the first clue is a region, not an answer
        self.assertGreaterEqual(got["allFirst"], 20)  # on any day of the pool (P.MIN_FIRST)
        self.assertGreater(m[0], m[1])
        self.assertGreater(m[1], m[2])
        self.assertLess(got["pinnedBy3"], 355)  # clue 3 gives the answer away on fewer days than the rarest thing did
        self.assertEqual(m[3], 1)  # a named thing pins the hex by clue 4 on most days
        self.assertLessEqual(got["fifth"], 3)  # and on every day the last clue only confirms it
        self.assertTrue(got["narrowing"])


@unittest.skipUnless(NODE, "node is not installed")
class AlbumTest(unittest.TestCase):
    """The province album (web/js/ext/game/album.js) on Spain's data: provinces by community from states.json, how
    often each comes up from the pool, and the album's share text."""

    SETUP = """
        const A = await import('./web/js/ext/game/album.js');
        const states = load('states');
        const fipsSet = new Set(states.map((s) => s.fips));
        const view = (album, stats) => A.albumView({ album, states, raw: w.raw, pool, firstFits: g.firstFits, stats });
        const byName = (v, name) => v.communities.find((c) => c.name === name);
        const fipsOf = (name) => states.find((s) => s.name === name).fips;
    """

    def album(self, body, lang="es"):
        return run(self.SETUP + body, lang)

    def test_normalize_drops_what_is_not_a_list_of_days(self):
        got = self.album("""out([null, 'x', 7, { '18': '1' }, { '99': [1] }, { '18': [3, 1, 3, -2, 1.5, 0] }, { '18': [] }, [1]]
            .map((a) => A.normalize(a, fipsSet)));""")
        self.assertEqual(got, [{}, {}, {}, {}, {}, {"18": [1, 3]}, {}, {}])

    def test_add_win_is_idempotent_and_does_not_mutate(self):
        got = self.album("""
            const a = { '18': [3] }, b = A.addWin(a, '18', 1), c = A.addWin(b, '18', 1), d = A.addWin(undefined, '15', 2);
            out([a, b, c, b === c, d]);
        """)
        self.assertEqual(got[0], {"18": [3]})
        self.assertEqual(got[1], {"18": [1, 3]})
        self.assertEqual(got[2], {"18": [1, 3]})
        self.assertFalse(got[3])  # always a new object
        self.assertEqual(got[4], {"15": [2]})

    def test_empty_album_counts_the_provinces_that_can_come_up(self):
        got = self.album("""
            const v = view({}, null), provs = A.provincesOf(v);
            out({ communities: v.communities.length, total: v.total, got: v.got, complete: v.complete, cTotal: v.communitiesTotal,
                  outside: v.outside.map((o) => [o.name, o.reason, o.fits < P.MIN_FIRST]),
                  hexSum: provs.reduce((n, p) => n + p.hexes, 0), pool: pool.length, poolSize: v.poolSize,
                  allPositive: provs.every((p) => p.hexes > 0),
                  galicia: byName(v, 'Galicia').total, codes: v.communities.map((c) => c.code),
                  slow: provs.filter((p) => p.slow).map((p) => p.fips).sort(),
                  slowExpected: provs.filter((p) => Math.round(pool.length / p.hexes) > A.LONG_WAIT_DAYS).map((p) => p.fips).sort(),
                  every: provs.every((p) => p.everyDays === Math.round(pool.length / p.hexes)),
                  unassigned: [view({}, { won: 3 }).unassigned, view({ '18': [1, 2] }, { won: 1 }).unassigned, view({}, undefined).unassigned] });
        """)
        # Ceuta and Melilla are the only land hexes in their first-clue area, under MIN_FIRST (E82).
        self.assertEqual(got["outside"], [["Ceuta", "first", True], ["Melilla", "first", True]])
        self.assertEqual((got["communities"], got["cTotal"], got["total"]), (17, 17, 50))
        self.assertEqual((got["got"], got["complete"]), (0, 0))
        self.assertEqual(got["hexSum"], got["pool"])
        self.assertEqual(got["poolSize"], got["pool"])
        self.assertTrue(got["allPositive"] and got["every"])
        self.assertEqual(got["galicia"], 4)
        self.assertEqual(got["codes"], sorted(got["codes"]))  # INE order
        self.assertEqual(got["slow"], got["slowExpected"])
        self.assertEqual(got["unassigned"], [3, 0, 0])

    def test_a_full_community_is_complete(self):
        got = self.album("""
            const galicia = states.filter((s) => s.community.name === 'Galicia').map((s) => s.fips);
            const album = Object.fromEntries(galicia.map((f, k) => [f, [k + 1]]));
            album[fipsOf('Granada')] = [9, 12];
            const v = view(A.normalize(album, fipsSet), { won: 9 });
            const pick = (c) => ({ got: c.got, total: c.total, complete: c.complete });
            const gr = byName(v, 'Andalucía').provinces.find((p) => p.name === 'Granada');
            out({ galicia: pick(byName(v, 'Galicia')), andalucia: pick(byName(v, 'Andalucía')), got: v.got, complete: v.complete,
                  granada: gr.days, unassigned: v.unassigned });
        """)
        self.assertEqual(got["galicia"], {"got": 4, "total": 4, "complete": True})
        self.assertEqual(got["andalucia"], {"got": 1, "total": 8, "complete": False})
        self.assertEqual((got["got"], got["complete"]), (5, 1))
        self.assertEqual(got["granada"], [9, 12])
        self.assertEqual(got["unassigned"], 3)  # 9 won, 6 days recorded

    SHARE = """
        const galicia = states.filter((s) => s.community.name === 'Galicia').map((s) => s.fips);
        const some = Object.fromEntries([...galicia, fipsOf('Granada'), fipsOf('La Rioja')].map((f) => [f, [1]]));
        const allBut = (names) => Object.fromEntries(A.provincesOf(view({}, null)).filter((p) => !names.includes(p.name)).map((p) => [p.fips, [2]]));
        const texts = [some, {}, allBut(['Soria', 'Teruel']), allBut(['Soria', 'Teruel', 'Lugo', 'Jaén', 'Cádiz', 'Huesca'])]
          .map((a) => A.shareText(view(a, null), 'https://x/#juego'));
        const v = view(some, null);
        out({ texts, communities: v.communities.map((c) => c.name), provinces: A.provincesOf(v).map((p) => p.name) });
    """

    def test_share_text(self):
        for lang in ("es", "en"):
            got = self.album(self.SHARE, lang)
            some, empty, two, six = (t.split("\n") for t in got["texts"])
            with self.subTest(lang):
                self.assertIn("6", some[0])
                self.assertIn("50", some[0])
                self.assertEqual(len(some[1]), 17)  # one square per community (each one code point)
                self.assertEqual(some[1].count("🟩"), 2)  # Galicia and La Rioja
                self.assertEqual(some[1].count("🟨"), 1)  # Andalucía
                self.assertIn("Galicia, La Rioja", some[2])
                self.assertIn("2", some[2])
                self.assertEqual(some[-1], "https://x/#juego")
                self.assertEqual(len(some), 4)  # 44 missing: none named
                self.assertEqual(set(empty[1]), {"⬜"})
                self.assertIn("0", empty[2])
                self.assertEqual(len(two), 5)
                self.assertIn("Teruel, Soria", two[3])  # community by community: Aragón before Castilla y León
                self.assertEqual(len(six), 4)  # six missing: none named
                # No province is named unless its community is complete or it is missing.
                named = {p for p in got["provinces"] if p in got["texts"][0]} - set(got["communities"])
                self.assertEqual(named, set())
                self.assertNotIn("Granada", got["texts"][0])
        es = self.album(self.SHARE)["texts"]
        self.assertEqual(es[0].split("\n")[0], "Álbum de «Adivina el hexágono»: 6 de 50 provincias")
        self.assertEqual(es[1].split("\n")[2], "Ninguna comunidad completa (0 de 17)")
        self.assertTrue(es[2].split("\n")[3].startswith("Me faltan: "))

    def test_share_text_in_english_has_no_spanish_ui_words(self):
        got = self.album(self.SHARE, "en")
        text = "\n".join(got["texts"])
        for name in got["communities"] + got["provinces"]:
            text = text.replace(name, "")
        for word in ("Álbum", "provincias", "comunidad", "Completas", "Ninguna", "Me faltan", "Adivina"):
            self.assertNotIn(word, text)

    def test_album_news_says_new_or_already_there_by_the_days_before(self):
        got = self.album("""
            const gr = fipsOf('Granada'), v = view({ [gr]: [9, 12] }, null);
            out([A.albumNews(v, gr, 9), A.albumNews(v, gr, 12), A.albumNews(view({}, null), gr, 3), A.albumNews(v, '51', 1),
                 A.albumNews(v, undefined, 1)]);
        """)
        self.assertEqual(got[0], {"fresh": True, "province": "Granada", "community": "Andalucía", "got": 1, "total": 8})
        self.assertFalse(got[1]["fresh"])  # won on day 9 already
        self.assertTrue(got[2]["fresh"])
        self.assertEqual(got[2]["got"], 0)
        self.assertEqual(got[3:], [None, None])  # Ceuta is out of the game; no province

    def test_what_is_left_of_the_album_follows_the_daily_order_and_gives_no_day(self):
        got = self.album("""
            const provs = A.provincesOf(view({}, null)), comes = (d) => w.raw.owner[P.dailyCell(pool, d)];
            // The day the last of the album's provinces comes up from `from` on, by hand.
            const last = (from, v) => { const m = new Set(A.provincesOf(v).filter((p) => !p.days.length).map((p) => p.idx));
              for (let d = from; ; d++) { m.delete(comes(d)); if (!m.size) return d; } };
            const fipsAt = (d) => states[comes(d)].fips;
            const soria = provs.find((p) => p.name === 'Soria');
            const allButSoria = view(Object.fromEntries(provs.filter((p) => p !== soria).map((p) => [p.fips, [1]])), null);
            const rows = [[view({}, null), 1], [view({}, null), 40], [allButSoria, 7]].map(([v, from]) => {
              const d = last(from, v), left = A.completion(v, pool, w.raw, from);
              return { left, want: A.horizonOf(d - from + 1, fipsAt(d)), keys: Object.keys(left).sort() };
            });
            out({ rows, total: provs.length, full: A.completion(view(Object.fromEntries(provs.map((p) => [p.fips, [1]])), null), pool, w.raw, 3) });
        """)
        for row, missing in zip(got["rows"], (got["total"], got["total"], 1)):
            self.assertEqual(row["left"], {"missing": missing, "horizon": row["want"]})
            self.assertEqual(row["keys"], ["horizon", "missing"])  # no day and no day count leave the module
        self.assertIsNone(got["full"])

    NOTES = SETUP + """
        const AP = await import('./web/js/ext/game/albumPanel.js');
        const soria = fipsOf('Soria'), noSoria = pool.filter((c) => states[w.raw.owner[c]].fips !== soria);
        const v0 = view({}, { won: 1 }), left = A.completion(v0, pool, w.raw, 4);
        const vr = A.albumView({ album: {}, states, raw: w.raw, pool: noSoria, firstFits: g.firstFits, stats: { won: 3 } });
        const line = (name, album) => { const v = view(album, null); return AP.provinceLine(A.provincesOf(v).find((p) => p.name === name)); };
        out({ empty: AP.notes(v0, { g, storageOk: false, from: 4 }), left,
              rules: AP.notes(vr, { g: { ...g, pool: noSoria }, storageOk: true, from: 1 }),
              some: AP.notes(view({ [fipsOf('Granada')]: [2] }, { won: 1 }), { g, storageOk: true, from: 3 }),
              segovia: line('Segovia', {}), barcelona: line('Barcelona', { [fipsOf('Barcelona')]: [1, 9] }),
              granada: line('Granada', { [fipsOf('Granada')]: [2] }), outside: vr.outside.map((o) => [o.name, o.reason]) });
    """

    def test_notes_and_province_lines_in_spanish(self):
        got = run(self.NOTES)
        e = got["empty"]
        self.assertEqual(e[0], "Este navegador no deja guardar el álbum.")
        self.assertEqual(e[1], "Gana una partida para colorear tu primera provincia.")
        # What is left of the album, as a horizon: no day of the game and no count of games (E763).
        self.assertEqual(got["left"]["missing"], 50)
        self.assertEqual(e[2], "Te faltan 50 provincias para completar el álbum. Ganando cada día, " + {
            "months": "puedes completarlo en los próximos meses.", "later": "tardarás más de un año en completarlo."}[got["left"]["horizon"]])
        self.assertTrue(e[3].startswith("Cada día sale un hexágono distinto, sin repetir en 1054 días."), e[3])
        self.assertIn("Barcelona, 50; Segovia, 6.", e[3])
        self.assertEqual(e[4], "Ceuta y Melilla no salen en el juego: su primera pista («Norte de África», en la costa) dejaría "
                               "solo 2 hexágonos posibles, y el juego pide al menos 20.")
        self.assertEqual(e[5], "1 partida ganada antes del álbum no tiene provincia.")
        self.assertEqual(len(e), 6)
        # A province taken out for another reason gets its own line; the counts are plural.
        self.assertEqual(got["outside"], [["Soria", "rules"], ["Ceuta", "first"], ["Melilla", "first"]])  # INE order
        self.assertIn("Soria no sale en el juego: ningún hexágono suyo cumple las reglas del juego.", got["rules"])
        self.assertIn("3 partidas ganadas antes del álbum no tienen provincia.", got["rules"])
        self.assertNotIn("Gana una partida para colorear tu primera provincia.", got["some"])
        # the game's rules, exact and short: no «6 de los 1054» (E371)
        self.assertEqual(got["segovia"], "Segovia · 6 hexágonos en el juego · sale cada 176 días de media · aún no la tienes")
        self.assertTrue(got["barcelona"].endswith("ganada 2 veces"))
        self.assertTrue(got["granada"].endswith("ganada una vez"))

    def test_notes_and_province_lines_in_english(self):
        got = run(self.NOTES, "en")
        e = got["empty"]
        self.assertEqual(e[0], "This browser does not let the album be saved.")
        self.assertEqual(e[4], "Ceuta and Melilla never come up in the game: their first clue (“North Africa”, on the coast) would "
                               "leave only 2 possible hexes, and the game needs at least 20.")
        self.assertEqual(e[5], "1 game won before the album has no province.")
        self.assertIn("Soria never comes up in the game: none of its hexes meets the game's rules.", got["rules"])
        self.assertIn("3 games won before the album have no province.", got["rules"])
        self.assertTrue(got["segovia"].startswith("Segovia · 6 hexes in the game · comes up every 176 days"),
                        got["segovia"])
        self.assertTrue(got["barcelona"].endswith("won 2 times"), got["barcelona"])
        self.assertTrue(got["granada"].endswith("won once"), got["granada"])

    def test_collected_chips_keep_their_text_readable(self):
        got = model("""
            const { STATE_PALETTE, contrast, parseHex } = await import('./web/js/color.js');
            const { chipInk } = await import('./web/js/ext/game/albumPanel.js');
            const ratio = (c) => contrast(c, parseHex(chipInk(c)));
            out([Math.min(...STATE_PALETTE.map(ratio)), Math.min(...w.stateColor.filter(Boolean).map(ratio))]);
        """)
        self.assertGreaterEqual(min(got), 4.2)


@unittest.skipUnless(NODE, "node is not installed")
class GameDockTest(unittest.TestCase):
    """The game as the page runs it (web/js/ext/game/index.js) against a stand-in app and localStorage: map clicks as
    guesses, the album tab, what is saved, and the album written over what another tab saved."""

    SETUP = """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true,
                                data: ['personajes', 'wonders', 'resources', 'infrastructure'] } }, null);
        const mem = new Map(), KEY = 'spainciv.game';
        Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
          getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) } });
        globalThis.Path2D = class { moveTo() {} lineTo() {} closePath() {} };
        // An element that takes any call or property: the album panel's canvas and buttons. querySelector gives the same
        // element for the same selector, or the one a test put in `fixed`.
        const fixed = new Map();
        const stub = () => {
          const kids = new Map(), find = (s) => fixed.get(s) ?? (kids.has(s) ? kids : kids.set(s, stub())).get(s);
          return new Proxy(function () {}, {
            get: (o, k) => (k in o ? o[k] : k === 'querySelector' ? find : k === Symbol.toPrimitive ? () => ''
              : k === 'then' ? undefined : (o[k] = stub())),
            apply: () => stub() });
        };
        const states = load('states');
        const saved = () => JSON.parse(mem.get(KEY) || '{}');
        const tick = () => new Promise((r) => setTimeout(r, 0));
        const { install } = await import('./web/js/ext/game/index.js');
        function harness() {
          const modes = {}, on = {}, els = new Map(), hashes = {}, overlays = new Map(), layers = [], covers = new Map(), toasts = [];
          const listeners = new Set();
          // The top-bar button: its title, its attributes and its dot.
          const button = { innerHTML: '', title: '', attrs: {}, classList: stub(), dot: { hidden: true },
                           setAttribute(k, v) { this.attrs[k] = v; }, querySelector() { return this.dot; } };
          const dock = { innerHTML: '', classList: stub(), querySelectorAll: () => [],
                         querySelector: (s) => fixed.get(s) ?? (els.has(s) ? els : els.set(s, stub())).get(s),
                         addEventListener: (type, f) => listeners.add(f), removeEventListener: (type, f) => listeners.delete(f) };
          const app = { w, mode: null, data: { world, cities, states }, lensById: lenses, lensValues, state: {},
            cam: { scale: 1, moving: false, toScreen: () => [0, 0] },
            ui: { addTopButton: () => button, dock: () => dock, undock() {}, toast: (m) => toasts.push(m) },
            on: (e, f) => (on[e] ||= []).push(f), hash: { register: (k, x) => (hashes[k] = x) }, registerMode: (n, m) => (modes[n] = m),
            registerOverlay: (o) => (overlays.set(o.id, o), () => overlays.delete(o.id)), clearSelection() {}, requestDraw() {},
            setHighlight(m) { app.state.highlight = m; }, flyTo() {}, highlightBounds: () => null, fitBounds() {},
            registerStaticLayer: (l) => (layers.push(l), () => {}), invalidate() {},
            minimap: { setCover: (c, id, z) => (c ? covers.set(id, Object.assign(c, { z })) : covers.delete(id)) },
            loadData: async (n) => load(n),
            setMode(n) { if (app.mode) modes[app.mode].exit(); app.mode = n; if (n) modes[n].enter(); } };
          install(app);
          return {
            app, dock, button, hashes, overlays, layers, covers, toasts,
            choose: (value) => dock.querySelector('.gm-modes').onchange({ target: { value } }),
            async open() { app.setMode('game'); while (!dock.innerHTML.includes('gm-head')) await tick(); },
            close: () => app.setMode(null), click: (cell, ev = {}) => on.mapclick[0]({ ...ev, cell }),
            key: (key) => dock.querySelector('.gm-tabs').onkeydown({ key, preventDefault() {} }),
            // A click on an end screen's «Hoy te queda» button for tab `id`, as the dock's listener gets it.
            goto: (id) => listeners.forEach((f) => f({ target: { closest: () => ({ dataset: { goto: id } }) } })),
            listening: () => listeners.size, listeners: () => listeners,
            selected: () => /aria-labelledby="gm-tab-(\\w+)"/.exec(dock.innerHTML)?.[1],
            // What each overlay draws now: {id: [[number, the hex's colour] per numbered hex]}.
            marks() {
              const got = {};
              for (const [id, o] of overlays) {
                const ctx = new Proxy({ fill() { this.hex = this.fillStyle; }, fillText(s) { (got[id] ||= []).push([s, this.hex]); } },
                  { get: (c, k) => (k in c ? c[k] : () => {}), set: (c, k, v) => ((c[k] = v), true) });
                o.draw(ctx, app.cam);
              }
              return got;
            } };
        }
        const day = P.dayNumber(), cell = P.dailyCell(pool, day), fips = states[w.raw.owner[cell]].fips;
        const far = g.land.find((c) => Math.abs(w.grid.cx(c) - w.grid.cx(cell)) > 300);
        const other = states.find((s) => s.community && s.fips !== fips).fips;
        const misses = g.land.filter((c) => P.cellKm(w.grid, proj, c, cell) > 150).filter((c, k) => k % 97 === 0).slice(0, 6);
        const clueHtml = (html, k) => new RegExp(`<li class="gm-clue" data-clue="${k}">[^]*?</li>`).exec(html)?.[0];
        const unlockedClues = (html) => (html.match(/class="gm-clue" data-clue=/g) || []).length;
    """

    def test_the_tab_labels_are_short_and_the_album_count_is_in_its_panel(self):
        # six tabs fit a 320 px phone with short labels; the album's count is said in the album panel itself
        for lang, labels in (("es", ["Hoy", "Encargo", "Álbum", "Diario"]), ("en", ["Today", "Request", "Album", "Logbook"])):
            got = run(self.SETUP + """
                const h = harness();
                await h.open();
                const tabs = [...h.dock.innerHTML.matchAll(/role="tab"[^>]*>([^<]*)</g)].map((m) => m[1]);
                h.key('End'); h.key('ArrowLeft');
                out({ tabs, album: h.dock.querySelector('#gm-panel').innerHTML });
            """, lang)
            for label in labels:
                self.assertIn(label, got["tabs"], lang)
            self.assertFalse(any(re.search(r"\d+/\d+", x) for x in got["tabs"]), got["tabs"])
            self.assertTrue(all(len(x) <= 10 for x in got["tabs"]), got["tabs"])
            self.assertRegex(got["album"], r"\d+ (de|of) \d+ (provincias|provinces)")

    def test_the_end_says_which_dailies_are_left_and_the_tabs_mark_those_over(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            const before = h.dock.innerHTML;
            h.click(cell);
            const won = h.dock.innerHTML;
            h.goto('request');
            const went = h.selected(), listening = h.listening();
            h.close();
            // The request already over today: nothing is left, the line says «mañana» alone.
            mem.set(KEY, JSON.stringify({ ...saved(), today: null, stats: null, requestStats: { played: 1, won: 0, lastDay: day } }));
            const again = harness();
            await again.open();
            again.click(cell);
            const none = again.dock.innerHTML;
            again.close();
            out({ before, won, went, listening, none, closed: again.listening() });
        """)
        self.assertNotIn("gm-tab done", got["before"])
        self.assertIn('class="gm-tab done" id="gm-tab-today"', got["won"])
        self.assertIn('Hoy te queda: <button type="button" class="btn" data-goto="request">el encargo</button>', got["won"])
        self.assertNotIn('data-goto="today"', got["won"])
        self.assertIn("Mañana, otro hexágono.", got["won"])
        self.assertRegex(got["won"], r'Mañana, otro hexágono\. <span class="gm-clock" data-clock="\d+">Faltan? .+ para medianoche\.</span>')
        self.assertEqual((got["went"], got["listening"]), ("request", 1))
        self.assertIn('class="gm-tab done" id="gm-tab-request"', got["none"])
        self.assertNotIn("Hoy te queda", got["none"])
        self.assertIn("Mañana, otro hexágono.", got["none"])
        self.assertEqual(got["closed"], 0)  # closing the game takes its listener off the dock

    def test_the_button_has_a_dot_while_a_returning_players_hex_is_unplayed(self):
        got = run(self.SETUP + """
            const look = (h) => [h.button.dot.hidden, h.button.title];
            const fresh = look(harness()); // never played: no dot
            mem.set(KEY, JSON.stringify({ stats: { played: 4, won: 3, streak: 3, best: 3, lastDay: day - 1, lastWin: day - 1 } }));
            const h = harness(), streak = look(h);
            await h.open();
            h.click(cell);
            const won = look(h);
            h.close();
            mem.set(KEY, JSON.stringify({ stats: { played: 4, won: 1, streak: 1, best: 1, lastDay: day - 3, lastWin: day - 3 } }));
            const lapsed = look(harness());
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, get() { throw new Error('SecurityError'); } });
            out({ fresh, streak, won, lapsed, blocked: look(harness()) });
        """)
        title = "Adivina el hexágono: un hexágono nuevo cada día"  # the game's one name (E735)
        self.assertEqual(got["fresh"], [True, title])
        self.assertEqual(got["streak"], [False, "Adivina el hexágono: llevas 3 días seguidos acertando y el de hoy sigue sin jugar"])
        self.assertEqual(got["won"], [True, title])  # the win takes the dot off at once
        self.assertEqual(got["lapsed"], [False, "Adivina el hexágono: el de hoy sigue sin jugar"])
        self.assertEqual(got["blocked"], [True, title])  # a dot that could never go away is worse than none (A62)

    def test_shared_links_go_to_the_game_page_where_the_site_has_one(self):
        got = run(self.SETUP + """
            const share = async (page) => {
              setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, site_url: 'spainciv.example',
                                      data: ['personajes', 'wonders', 'resources', 'infrastructure'], ...page } }, null);
              mem.clear();
              const h = harness();
              await h.open();
              h.click(cell);
              const text = /<pre class="gm-share">([^<]*)</.exec(h.dock.innerHTML)[1];
              h.close();
              return text.split('\\n').at(-1);
            };
            out({ urls: [await share({ game_page: 'juego' }), await share({})], day });
        """)
        # The link carries the day (A451): opened on a later day, it plays this one as a reto.
        self.assertEqual(got["urls"], [f"https://spainciv.example/juego#juego=d{got['day']}", f"https://spainciv.example/#juego=d{got['day']}"])

    def test_album_tab_ignores_map_clicks_and_every_opening_starts_on_today(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            const first = h.selected();
            h.key('End'); h.key('ArrowLeft'); // the album, before the diary
            const album = h.selected(), tabindex = /id="gm-tab-album"[^>]*tabindex="0"/.test(h.dock.innerHTML);
            const inAlbum = h.click(far), guessesInAlbum = saved().today?.guesses?.length ?? 0;
            h.close();
            await h.open();
            const reopened = h.selected(), taken = h.click(far);
            h.key('ArrowLeft');
            const end = h.selected();
            h.key('ArrowRight');
            const wrapped = h.selected();
            h.close();
            out({ first, album, tabindex, inAlbum, guessesInAlbum, reopened, taken, guesses: saved().today.guesses, far, end, wrapped });
        """)
        self.assertEqual((got["first"], got["album"]), ("today", "album"))
        self.assertTrue(got["tabindex"])
        self.assertFalse(got["inAlbum"])
        self.assertEqual(got["guessesInAlbum"], 0)
        self.assertEqual(got["reopened"], "today")  # closing on the album does not reopen there
        self.assertTrue(got["taken"])
        self.assertEqual(got["guesses"], [got["far"]])
        self.assertEqual((got["end"], got["wrapped"]), ("diary", "today"))

    def test_spoils_says_when_a_place_would_give_todays_hex_away(self):
        # ext/expedicion asks before it flies: true only near today's hex while today's game is on and not over.
        got = run(self.SETUP + """
            const h = harness();
            const before = h.app.game.spoils([cell]);
            await h.open();
            const open = [h.app.game.spoils([cell]), h.app.game.spoils([far]), h.app.game.spoils(new Set([far, cell])),
                          h.app.game.spoils([-1])];
            h.click(far);
            h.close();
            const stored = h.app.game.spoils([cell]);
            const again = harness(), reload = again.app.game.spoils([cell]);
            await again.open();
            again.click(cell);
            const won = again.app.game.spoils([cell]);
            again.close();
            out({ before, open, stored, reload, won });
        """)
        self.assertFalse(got["before"])  # no game today yet
        self.assertEqual(got["open"], [True, False, True, False])
        self.assertTrue(got["stored"])  # closed with a guess: the game is on
        self.assertTrue(got["reload"])  # another page reads it from storage
        self.assertFalse(got["won"])

    def test_back_and_forward_leave_the_album_tab_where_it_is(self):
        # popstate sets every hash key again: #juego=1 is the album's as much as today's.
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            h.key('End'); h.key('ArrowLeft'); // the album, before the diary
            const album = h.selected();
            h.hashes.juego.set('1');
            const after = [h.selected(), h.hashes.juego.get()];
            h.close();
            out({ album, after });
        """)
        self.assertEqual(got["album"], "album")
        self.assertEqual(got["after"], ["album", "1"])

    def test_a_win_goes_in_the_album_over_what_another_tab_saved(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            h.click(far);
            // Another tab writes its album and stats meanwhile (a win in another province on some day).
            mem.set(KEY, JSON.stringify({ ...saved(), album: { [other]: [3] }, stats: { played: 4, won: 4 } }));
            h.click(cell);
            const s = saved();
            const html = h.dock.innerHTML;
            h.close();
            out({ album: s.album, stats: s.stats, guesses: s.today.guesses.length, fresh: html.includes('Nueva en tu álbum'),
                  want: { [fips]: [day], [other]: [3] } });
        """)
        self.assertEqual(got["album"], got["want"])  # the day's province, not the winning click's, and the other tab's
        self.assertEqual(got["stats"]["played"], 5)
        self.assertEqual(got["stats"]["won"], 5)
        self.assertEqual(got["guesses"], 2)
        self.assertTrue(got["fresh"])

    def test_two_tabs_play_one_game_with_one_set_of_tries(self):
        got = run(self.SETUP + """
            const heard = [];
            globalThis.addEventListener = (type, f) => type === 'storage' && heard.push(f);
            const a = harness(), b = harness();
            await a.open();
            await b.open();  // opened before A's guesses
            a.click(misses[0]); a.click(misses[1]);
            b.click(misses[2]);
            const afterB = saved().today.guesses;
            a.click(misses[3]);
            const afterA = saved().today.guesses;
            // B hears that A wrote: its game is A's, and its next guesses count against the same six
            heard.forEach((f) => f({ key: KEY }));
            const shown = b.dock.innerHTML.includes('Intentos <span class="muted">4/6</span>');
            b.click(misses[4]); b.click(misses[5]);
            const over = saved().today.guesses.length, stats = saved().stats;
            a.click(cell);
            const last = saved().today.guesses;
            a.close(); b.close();
            out({ afterB, afterA, shown, over, played: stats?.played ?? 0, last, misses });
        """)
        m = got["misses"]
        self.assertEqual(got["afterB"], m[:3])  # A's two guesses kept
        self.assertEqual(got["afterA"], m[:4])  # and B's
        self.assertTrue(got["shown"])
        self.assertEqual(got["over"], 6)
        self.assertEqual(got["played"], 1)
        self.assertEqual(got["last"], m)  # A's tab knows the game is over: no seventh try

    def test_a_clue_or_a_mode_in_a_tab_behind_the_other_joins_its_game_first(self):
        # One game per browser and day (DECISIONS E755): a bought clue and a chosen mode join the stored game before they
        # count, as a guess does, so a tab opened before the other's moves neither buys the same clue twice nor
        # changes a mode the other's guess has fixed.
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
            const a = harness(), b = harness();
            await a.open();
            await b.open();
            a.dock.querySelector('.gm-more').onclick();
            b.dock.querySelector('.gm-more').onclick();  // B still shows one clue: it buys the third, not the second again
            const clues = saved().today.clues;
            a.close(); b.close();
            mem.set(KEY, JSON.stringify({ stats: saved().stats }));
            const c = harness(), d = harness();
            await c.open();
            await d.open();
            c.click(misses[0]);
            d.choose('flat');  // D has no guess yet, but the stored game has C's
            const mode = saved().today.mode, chooser = d.dock.innerHTML.includes('gm-modes');
            c.close(); d.close();
            out({ clues, mode, chooser, guesses: saved().today.guesses.length });
        """)
        self.assertEqual(got["clues"], 3)
        self.assertEqual(got["mode"], "normal")
        self.assertFalse(got["chooser"])
        self.assertEqual(got["guesses"], 1)

    def test_a_guess_written_over_by_the_other_tab_is_saved_again(self):
        got = run(self.SETUP + """
            const heard = [];
            globalThis.addEventListener = (type, f) => type === 'storage' && heard.push(f);
            const a = harness(), b = harness();
            await a.open();
            await b.open();
            a.click(misses[0]);
            // B guessed at the same moment, on what was stored before A's guess, and wrote last
            const s = saved();
            mem.set(KEY, JSON.stringify({ ...s, today: { ...s.today, guesses: [misses[1]] } }));
            heard.forEach((f) => f({ key: KEY }));
            const joined = saved().today.guesses;
            heard.forEach((f) => f({ key: KEY }));  // and nothing more is written: the tabs agree
            const again = saved().today.guesses;
            a.close(); b.close();
            out({ joined, again, misses });
        """)
        m = got["misses"]
        self.assertEqual(sorted(got["joined"]), sorted(m[:2]))
        self.assertEqual(got["again"], got["joined"])

    def test_a_game_won_before_the_album_is_put_in_it_on_opening(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ today: { day, cell, guesses: [cell], clues: 1 }, stats: { played: 1, won: 1 } }));
            const h = harness();
            await h.open();
            const s = saved();
            h.close();
            out({ album: s.album, fips, day });
        """)
        self.assertEqual(got["album"], {got["fips"]: [got["day"]]})

    def test_every_mode_plays_the_same_hex_with_the_same_first_clue(self):
        got = run(self.SETUP + """
            const seen = [];
            for (const mode of ['normal', 'flat', 'one']) {
              mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
              const h = harness();
              await h.open();
              h.choose(mode);
              seen.push({ mode: saved().today.mode, cell: saved().today.cell, clue: clueHtml(h.dock.innerHTML, 0) });
              h.close();
            }
            out({ seen, cell });
        """)
        self.assertEqual([x["mode"] for x in got["seen"]], ["normal", "flat", "one"])
        self.assertEqual({x["cell"] for x in got["seen"]}, {got["cell"]})
        self.assertTrue(got["seen"][0]["clue"])
        self.assertEqual(len({x["clue"] for x in got["seen"]}), 1)

    def test_one_clue_keeps_clue_1_only_until_the_game_ends(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 }, mode: 'one' }));
            const h = harness();
            await h.open();
            const radios = /value="one" checked/.test(h.dock.innerHTML), firstHtml = h.dock.innerHTML;
            misses.slice(0, 5).forEach((c) => h.click(c));
            const html = h.dock.innerHTML, clues = saved().today.clues;
            h.click(misses[5]);
            const end = h.dock.innerHTML;
            h.close();
            out({ radios, open: unlockedClues(html), more: html.includes('gm-more'), clues, badge: html.includes('Modo: Una pista'),
                  locked: html.includes('gm-clue locked'), rules: /y en este modo solo ves la primera/.test(firstHtml),
                  endOpen: unlockedClues(end), mode: saved().today.mode, share: /n\\.º \\d+ · Una pista · X\\/6/.test(end),
                  legend: end.includes('class="gm-bands') });
        """)
        self.assertTrue(got["radios"])  # the remembered mode is today's default
        self.assertEqual((got["open"], got["more"], got["clues"]), (1, False, 1))
        self.assertFalse(got["locked"])  # no slots for clues that never open in this mode
        self.assertTrue(got["rules"])  # the rules say so, not "each miss opens a clue"
        self.assertTrue(got["badge"])
        self.assertEqual(got["endOpen"], 6)  # the end shows every clue
        self.assertEqual(got["mode"], "one")
        self.assertTrue(got["share"] and got["legend"])

    def test_the_first_guess_fixes_the_mode(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
            const h = harness();
            await h.open();
            const before = h.dock.innerHTML.includes('gm-modes');
            h.choose('flat');
            h.click(far);
            h.choose('one');
            const html = h.dock.innerHTML;
            h.close();
            out({ before, chooser: html.includes('gm-modes'), badge: html.includes('Modo: Sin relieve'), today: saved().today.mode,
                  top: saved().mode, clues: saved().today.clues });
        """)
        self.assertTrue(got["before"])
        self.assertFalse(got["chooser"])
        self.assertTrue(got["badge"])
        self.assertEqual((got["today"], got["top"], got["clues"]), ("flat", "flat", 2))

    def test_the_flat_land_shows_only_while_a_no_relief_game_is_on_without_a_lens(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
            const h = harness(), flat = h.layers.find((l) => l.id === 'game-flat'), on = () => flat.visible();
            const closed = on();
            await h.open();
            const normal = on(), normalCover = h.covers.has('game');
            h.choose('flat');
            const chosen = on(), cover = h.covers.has('game'), coverZ = h.covers.get('game')?.z;
            h.app.state.lens = lenses.get('density');
            const lens = on();
            h.app.state.lens = null;
            h.click(far);
            const playing = on();
            h.click(cell);
            const won = on();
            h.close();
            const after = on(), coverAfter = h.covers.has('game');
            // The cover paints the minimap only while the layer shows.
            const fills = [];
            const ctx = { set fillStyle(v) { fills.push(v); }, fill() {} };
            await h.open();
            h.covers.get('game')(ctx);
            const coverWhenOver = fills.length;
            h.close();
            out({ closed, normal, normalCover, coverZ, chosen, cover, lens, playing, won, after, coverAfter, coverWhenOver, z: flat.z, snapshot: flat.snapshot });
        """)
        self.assertEqual((got["closed"], got["normal"], got["chosen"], got["lens"], got["playing"]), (False, False, True, False, True))
        self.assertEqual((got["won"], got["after"]), (False, False))  # the reveal shows the real map
        self.assertTrue(got["cover"])
        self.assertFalse(got["normalCover"])  # a Normal game leaves the minimap alone
        self.assertLess(got["coverZ"], 0)  # under «Por descubrir»'s fog, which sets its cover at the default z 0
        self.assertFalse(got["coverAfter"])
        self.assertEqual(got["coverWhenOver"], 0)
        self.assertEqual((got["z"], got["snapshot"]), (41, False))

    def test_the_flat_layer_paints_spain_and_foreign_land_in_two_fills(self):
        got = run(self.SETUP + """
            const { flatLayer, FLAT_LAND, FLAT_FOREIGN } = await import('./web/js/ext/game/flatMap.js');
            const added = [];
            globalThis.Path2D = class { constructor() { this.n = 0; added.push(this); } moveTo() { this.n++; } lineTo() {} closePath() {} };
            const fills = [];
            const ctx = { fillStyle: '', fill(p) { fills.push([this.fillStyle, p.n]); } };
            const cells = Array.from({ length: w.grid.size }, (_, i) => i);
            flatLayer(() => true).draw(ctx, {}, w, { cells, s: 1 });
            let spain = 0, foreign = 0;
            cells.forEach((i) => { if (!w.water[i]) (w.raw.owner[i] >= 0 ? spain++ : foreign++); });
            out({ fills, own: spain, foreign, FLAT_LAND, FLAT_FOREIGN });
        """)
        self.assertEqual(got["fills"], [[got["FLAT_FOREIGN"], got["foreign"]], [got["FLAT_LAND"], got["own"]]])
        self.assertGreater(got["foreign"], 0)

    def test_with_only_normal_open_one_line_names_the_next_mode(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 9, won: 6 }, mode: 'one' }));
            const h = harness();
            await h.open();
            const html = h.dock.innerHTML;
            h.close();
            out({ chooser: html.includes('gm-modes'), radios: html.includes('type="radio"'), mode: saved().today?.mode ?? 'normal',
                  line: html.includes('Con 7 victorias se abre el modo «Sin relieve»: te falta 1. Es una regla del juego.'),
                  clue: /class="gm-clue" data-clue="0"/.test(html),
                  rulesFirst: html.indexOf('gm-rules') >= 0 && html.indexOf('gm-rules') < html.indexOf('gm-mode-note') });
        """)
        self.assertFalse(got["chooser"] or got["radios"])  # nothing to choose yet, so clue 1 sits near the top
        self.assertTrue(got["rulesFirst"])  # a newcomer reads how to play before what the wins unlock
        self.assertTrue(got["line"] and got["clue"])
        self.assertEqual(got["mode"], "normal")  # a saved mode that is still locked opens as Normal

    def test_locked_modes_say_how_many_wins_they_need(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 9, won: 8 }, mode: 'one' }));
            const h = harness();
            await h.open();
            const html = h.dock.innerHTML;
            const box = h.dock.querySelector('.gm-modes-box');
            box.open = true;
            box.ontoggle();
            h.choose('one');
            const mode = saved().mode, kept = /<details class="gm-modes-box" open>/.test(h.dock.innerHTML);
            h.close();
            await h.open();
            const reopened = /<details class="gm-modes-box">/.test(h.dock.innerHTML);
            h.close();
            out({ folded: /<details class="gm-modes-box"><summary>Modo de juego: Normal<\\/summary>/.test(html), kept, reopened,
                  normal: /value="normal" checked/.test(html), flat: /value="flat" disabled/.test(html),
                  one: /value="one" disabled/.test(html), left30: html.includes('Se desbloquea con 30 victorias: te faltan 22.'),
                  rule: html.includes('regla del juego'), fixed: html.includes('antes del primer intento o de pedir otra pista'),
                  hover: html.includes('al pasar el ratón cada hexágono sigue diciendo su terreno y su altitud'), mode });
        """)
        self.assertTrue(got["folded"])  # folded under today's mode, so clue 1 stays in view on a phone
        self.assertTrue(got["kept"])  # once unfolded, a re-render keeps it so
        self.assertTrue(got["reopened"])  # every opening starts folded
        self.assertTrue(got["normal"])  # a saved mode that is still locked opens as Normal
        self.assertFalse(got["flat"])
        self.assertTrue(got["one"])
        self.assertTrue(got["left30"] and got["rule"] and got["fixed"] and got["hover"])
        self.assertEqual(got["mode"], "normal")  # a locked mode cannot be chosen

    def test_without_storage_only_normal_and_the_game_still_plays(self):
        got = run(self.SETUP + """
            const boom = () => { throw new Error('blocked'); };
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: boom, setItem: boom, removeItem: boom } });
            const h = harness();
            await h.open();
            const html = h.dock.innerHTML;
            h.click(far);
            const after = h.dock.innerHTML;
            h.close();
            out({ chooser: html.includes('gm-modes'), note: html.includes('no se desbloquean modos'), played: after.includes('gm-guesses') });
        """)
        self.assertEqual((got["chooser"], got["note"], got["played"]), (False, True, True))

    def test_the_win_that_reaches_seven_unlocks_no_relief(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 6, won: 6, streak: 1, best: 2, lastDay: day - 1, lastWin: day - 1 } }));
            const h = harness();
            await h.open();
            const before = h.dock.innerHTML.includes('Has desbloqueado');
            h.click(cell);
            const html = h.dock.innerHTML;
            h.close();
            out({ before, line: html.includes('Has desbloqueado «Sin relieve». Puedes elegirlo antes del primer intento de la próxima partida.'),
                  won: saved().stats.won, image: html.includes('class="btn gm-image">Descargar imagen') });
        """)
        self.assertFalse(got["before"])
        self.assertTrue(got["line"])
        self.assertEqual(got["won"], 7)
        self.assertTrue(got["image"])


    # A canvas that records its text and hands toBlob `blob`, links that record their download, and a button.
    DOWNLOADS = """
        const downloads = [], drawn = [];
        let blob = {};
        const cardCtx = new Proxy({}, { get: (o, k) => (k in o ? o[k] : k === 'fillText' ? (s) => drawn.push(String(s))
          : k === 'measureText' ? (s) => ({ width: String(s).length * 10 })
          : k === 'createLinearGradient' ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
        globalThis.document = { body: { appendChild() {} }, createElement: (tag) => (tag === 'canvas'
          ? { width: 0, height: 0, getContext: () => cardCtx, toBlob: (cb) => cb(blob) }
          : { click() { downloads.push(this.download); }, remove() {} }) };
        URL.createObjectURL = () => 'blob:card';
        URL.revokeObjectURL = () => {};
        const later = globalThis.setTimeout; // share.js revokes the link after 4 s: do not keep node waiting for it
        globalThis.setTimeout = (f, ms, ...a) => { const id = later(f, ms, ...a); if (ms >= 1000) id.unref?.(); return id; };
        const button = () => ({ disabled: false, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } });
        const settle = () => new Promise((r) => later(r, 80));
    """

    def test_download_image_saves_the_day_card_once_per_click_and_says_when_it_cannot(self):
        got = run(self.SETUP + self.DOWNLOADS + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
            const img = button();
            fixed.set('.gm-image', img);
            const h = harness();
            await h.open();
            h.choose('flat');
            h.click(far);
            h.click(cell);
            img.onclick();
            img.onclick(); // a second click while the first is drawing
            const busy = { disabled: img.disabled, aria: img.attrs['aria-busy'] };
            await settle();
            const ok = { downloads: [...downloads], drawn: [...drawn], toasts: [...h.toasts], disabled: img.disabled, aria: img.attrs['aria-busy'] ?? null };
            blob = null; // the browser cannot make the PNG
            img.onclick();
            await settle();
            h.close();
            out({ busy, ok, failed: { downloads, toasts: h.toasts, disabled: img.disabled }, day,
                  number: `N.º ${day} · Sin relieve`, result: drawn.find((x) => x.includes('de 6 intentos')) });
        """)
        self.assertEqual(got["busy"], {"disabled": True, "aria": "true"})
        self.assertEqual(got["ok"]["downloads"], [f"spainciv-hexagono-{got['day']}.png"])  # one file for the two clicks
        self.assertIn(got["number"], got["ok"]["drawn"])  # the card carries the day and the mode
        self.assertIn("Distancias de cada color: regla del juego", got["ok"]["drawn"])
        self.assertTrue(got["result"].endswith("2 de 6 intentos · Pistas: 2/6"))
        self.assertEqual(got["ok"]["toasts"], [])
        self.assertEqual((got["ok"]["disabled"], got["ok"]["aria"]), (False, None))
        self.assertEqual(got["failed"]["downloads"], got["ok"]["downloads"])  # nothing more was saved
        self.assertEqual(got["failed"]["toasts"], ["Este navegador no ha podido crear la imagen."])
        self.assertFalse(got["failed"]["disabled"])

    def test_the_album_tab_downloads_its_card(self):
        got = run(self.SETUP + self.DOWNLOADS + """
            const img = button();
            fixed.set('.al-image', img);
            const h = harness();
            await h.open();
            h.key('End'); h.key('ArrowLeft'); // the album, after «Encargo» and before «Diario»
            const tab = h.selected();
            img.onclick({ currentTarget: img });
            const busy = img.disabled;
            await settle();
            h.close();
            out({ tab, busy, downloads, title: drawn.includes('Álbum de provincias'), toasts: h.toasts, disabled: img.disabled });
        """)
        self.assertEqual(got["tab"], "album")
        self.assertTrue(got["busy"])
        self.assertEqual(got["downloads"], ["spainciv-album-de-provincias.png"])
        self.assertTrue(got["title"])
        self.assertEqual((got["toasts"], got["disabled"]), ([], False))


@unittest.skipUnless(NODE, "node is not installed")
class GameDockCaminoTest(unittest.TestCase):
    """The Camino tab as index.js runs it (DECISIONS A146, E407): a win stamps the credencial only while a pilgrimage is
    on and once a day, the #juego=camino link, the route's overlay only while the tab is open."""

    SETUP = GameDockTest.SETUP.replace("'resources', 'infrastructure']", "'resources', 'infrastructure', 'camino']")
    # The Camino panel, with a «Echar a andar» button to press (the stand-in dock gives stubs for everything else).
    PANEL = """
        const start = {}, panel = { innerHTML: '', querySelector: () => null,
          querySelectorAll: (sel) => (sel === '.gm-camino-start' ? [start] : []) };
        fixed.set('#gm-panel', panel);
        const loaded = async (h) => { while (!h.overlays.has('game-camino')) await tick(); };
    """

    def test_a_win_stamps_only_a_pilgrimage_on_the_way_and_once_a_day(self):
        got = run(self.SETUP + self.PANEL + """
            const h = harness();
            await h.open();
            h.click(cell);
            const none = saved().camino ?? null;
            h.hashes.juego.set('camino');
            await loaded(h);
            start.onclick();
            const begun = saved().camino;
            h.close();
            // Another day: set off yesterday, today's win stamps today; opening again on a won day stamps nothing more.
            mem.set(KEY, JSON.stringify({ camino: { start: day - 1, stamps: [day - 1] } }));
            const k = harness();
            await k.open();
            k.click(cell);
            const won = saved().camino.stamps;
            k.close();
            const again = harness();
            await again.open();
            const reopened = saved().camino.stamps;
            again.close();
            out({ none, begun, won, reopened, day });
        """)
        self.assertIsNone(got["none"])  # no pilgrimage: the win stamps nothing
        self.assertEqual(got["begun"]["start"], got["day"])
        self.assertEqual(got["begun"]["stamps"], [got["day"]])  # setting off on a won day stamps stage 1 at once
        self.assertEqual(got["won"], [got["day"] - 1, got["day"]])
        self.assertEqual(got["reopened"], got["won"])

    def test_another_camino_started_on_the_day_one_ended_takes_no_stamp_on_reopening(self):
        # One win, one stage: 8 January 2027 (puzzle day 43) wins stage 33; «Empezar otro Camino» the same day, then the
        # game opened again that day (index.js stamps a day already won on opening) leaves the new credencial empty.
        clock = """
            const RealDate = Date, NOW = new RealDate(2027, 0, 8, 12).getTime();
            globalThis.Date = class extends RealDate {
              constructor(...a) { super(...(a.length ? a : [NOW])); }
              static now() { return NOW; } };
        """
        got = run(clock + self.SETUP + self.PANEL + """
            mem.set(KEY, JSON.stringify({ camino: { start: day - 32, stamps: Array.from({ length: 32 }, (_, k) => day - 32 + k) } }));
            const h = harness();
            await h.open();
            h.click(cell);
            const arrived = saved().camino.stamps.length;
            h.hashes.juego.set('camino');
            await loaded(h);
            start.onclick();
            const again = saved().camino;
            h.close();
            const k = harness();
            await k.open();
            const reopened = saved().camino;
            k.close();
            out({ day, arrived, again, reopened });
        """)
        self.assertEqual(got["day"], 43)
        self.assertEqual(got["arrived"], 33)
        self.assertEqual(got["again"]["start"], 44)  # today's win went to stage 33: the new one starts tomorrow
        self.assertEqual(got["again"]["stamps"], [])
        self.assertEqual(got["again"]["trips"], [{"start": 11, "end": 43}])
        self.assertEqual(got["reopened"]["stamps"], [])

    def test_the_link_opens_the_tab_and_the_overlay_lives_while_it_is_open(self):
        got = run(self.SETUP + self.PANEL + """
            const h = harness();
            h.hashes.juego.set('camino');
            while (!h.dock.innerHTML.includes('gm-head')) await tick();
            await loaded(h);
            const tab = h.selected(), hash = h.hashes.juego.get(), clicks = h.click(far);
            h.key('Home');
            const left = [h.selected(), h.overlays.has('game-camino'), h.hashes.juego.get()];
            h.hashes.juego.set('camino');
            await loaded(h);
            h.close();
            out({ tab, hash, clicks, left, closed: h.overlays.has('game-camino'), guesses: saved().today?.guesses?.length ?? 0 });
        """)
        self.assertEqual((got["tab"], got["hash"]), ("camino", "camino"))
        self.assertFalse(got["clicks"])  # the Camino tab leaves map clicks to the map
        self.assertEqual(got["guesses"], 0)
        self.assertEqual(got["left"], ["today", False, "1"])
        self.assertFalse(got["closed"])

    def test_a_failed_load_is_asked_again_the_next_time_the_tab_opens(self):
        got = run(self.SETUP + self.PANEL + """
            const h = harness();
            let asked = 0;
            h.app.loadData = async (n) => (n === 'camino' && !asked++ ? null : load(n));  // app.loadData after a failure
            h.hashes.juego.set('camino');
            while (!fixed.get('#gm-panel').innerHTML.includes('Camino')) await tick();
            const failed = fixed.get('#gm-panel').innerHTML;
            h.key('Home');
            h.hashes.juego.set('camino');
            await loaded(h);
            h.close();
            out({ failed, asked });
        """)
        self.assertIn("No se ha podido cargar el Camino.", got["failed"])
        self.assertEqual(got["asked"], 2)

    def test_without_camino_data_the_link_opens_today(self):
        got = run(GameDockTest.SETUP + """
            const h = harness();
            h.hashes.juego.set('camino');
            while (!h.dock.innerHTML.includes('gm-head')) await tick();
            const tab = h.selected(), tabs = /gm-tab-camino/.test(h.dock.innerHTML), hash = h.hashes.juego.get();
            h.close();
            out({ tab, tabs, hash });
        """)
        self.assertEqual(got, {"tab": "today", "tabs": False, "hash": "1"})


@unittest.skipUnless(NODE and (ES_DATA / "vida.json").exists(), "node is not installed or vida.json is not built")
class GameDockVidaTest(unittest.TestCase):
    """«Una vida» as index.js and vidaPanel.js run it (DECISIONS A355, A356): a shared link opens the same life, a bad
    or older code says so, the choice is remembered, a slow load for an old choice changes nothing, the buttons wait
    while a life loads, and a code that comes while another tab is open waits for «Una vida»."""

    SETUP = GameDockTest.SETUP.replace("'resources', 'infrastructure']",
                                       "'resources', 'infrastructure', 'vida', 'nombres_decadas']")
    # The panel: its HTML, and for each class in it one stand-in element that keeps the handlers set on it. Province
    # files resolve at once, or when release(code) says so for a code held with hold(code).
    PANEL = """
        const { esc } = await import('./web/js/format.js');
        const { country } = await import('./web/js/app/country.js');
        const V = await import('./web/js/ext/game/vida.js');
        const vdoc = load('vida'), vnames = load('nombres_decadas');
        const parts = new Map(), panel = { innerHTML: '', querySelectorAll: () => [],
          querySelector(sel) {
            const cls = sel.split(':')[0].slice(1);
            if (!new RegExp(`class="[^"]*\\\\b${cls}\\\\b`).test(this.innerHTML)) return null;
            if (!parts.has(sel)) parts.set(sel, {});
            return parts.get(sel);
          } };
        fixed.set('#gm-panel', panel);
        const held = new Set(), waiting = new Map();
        const hold = (code) => held.add(code);
        const release = (code) => { held.delete(code); waiting.get(code)?.(); };
        const numbers = (path) => new Promise((resolve) => {
          const code = path.split('/').pop(), go = () => resolve(load(path));
          if (held.has(code)) waiting.set(code, go); else go();
        });
        const vida = () => { const h = harness(); h.app.loadNumbers = numbers; return h; };
        const until = async (text) => { for (let i = 0; i < 500 && !panel.innerHTML.includes(text); i++) await tick(); };
        const settle = async () => { for (let i = 0; i < 20; i++) await tick(); };
        // Every line and fold text of a life, as the panel writes them.
        const texts = (prov, opts) => {
          const f = load(`vida/${prov}`), life = V.drawLife(vdoc, f, { prov, ...opts }, vnames);
          return V.steps(vdoc, f, life, { provName: states.find((s) => s.fips === prov).name }).flatMap((s) => [...s.lines, ...s.fold].map(esc));
        };
        const index = (fips) => w.raw.states.findIndex((s) => s.fips === fips);
    """

    def test_a_link_opens_the_same_life_and_bad_or_older_codes_say_so(self):
        got = run(self.SETUP + self.PANEL + """
            let seed = 1;
            for (; seed < 500; seed++) {  // a life with a wedding and a child, so the bar has both ticks
              const l = V.drawLife(vdoc, load('vida/49'), { prov: '49', year: 1985, sex: 'f', seed }, vnames);
              if (l.marriage?.year && l.children.length) break;
            }
            const h = vida();
            h.hashes.juego.set('vida');
            h.hashes.vida.set(V.makeCode({ prov: '49', year: 1985, sex: 'f', last: vdoc.last, seed }));
            await until('gm-vida-share');
            const opened = panel.innerHTML, expect = texts('49', { year: 1985, sex: 'f', seed });
            const highlight = [...(h.app.state.highlight?.states ?? [])];
            h.hashes.vida.set('99-1985-f-2025-1');
            await settle();
            const bad = panel.innerHTML;
            h.hashes.vida.set(V.makeCode({ prov: '28', year: 1990, sex: 'm', last: vdoc.last - 1, seed: 5 }));
            await until('Naces niño en Madrid en 1990');
            await until('gm-vida-share');
            const older = panel.innerHTML, expectOlder = texts('28', { year: 1990, sex: 'm', seed: 5 });
            out({ tab: h.selected(), missing: expect.filter((m) => !opened.includes(m)), highlight, zamora: index('49'),
                  bad, older, missingOlder: expectOlder.filter((m) => !older.includes(m)) });
        """)
        self.assertEqual(got["tab"], "vida")
        self.assertEqual(got["missing"], [])
        self.assertEqual(got["highlight"], [got["zamora"]])
        self.assertIn("El enlace no trae una vida válida.", got["bad"])
        self.assertIn("El INE ha publicado cifras nuevas", got["older"])
        self.assertEqual(got["missingOlder"], [])

    def test_the_bar_names_its_ticks(self):
        got = run(self.SETUP + self.PANEL + """
            let seed = 1;
            for (; seed < 500; seed++) {
              const l = V.drawLife(vdoc, load('vida/49'), { prov: '49', year: 1985, sex: 'f', seed }, vnames);
              if (l.marriage?.year && l.children.length) break;
            }
            const life = V.drawLife(vdoc, load('vida/49'), { prov: '49', year: 1985, sex: 'f', seed }, vnames);
            const h = vida();
            h.hashes.juego.set('vida');
            h.hashes.vida.set(V.makeCode({ prov: '49', year: 1985, sex: 'f', last: vdoc.last, seed }));
            await until('gm-vida-share');
            out({ html: panel.innerHTML, mar: life.marriage.year, kids: life.children.map((c) => c.year) });
        """)
        label = re.search(r'role="img" aria-label="([^"]*)"', got["html"]).group(1)
        self.assertIn(f"boda en {got['mar']}", label)
        self.assertIn(", ".join(map(str, got["kids"])), label)
        self.assertIn("gm-vida-key", got["html"])
        self.assertRegex(got["html"], r"</svg>boda</span>.*</svg>hijo</span>")

    def test_the_choice_is_remembered(self):
        got = run(self.SETUP + self.PANEL + """
            mem.set(`${country().product}.vida`, JSON.stringify({ prov: '49', year: 1990, sex: 'm' }));
            const h = vida();
            h.hashes.juego.set('vida');
            await until('gm-vida-tell');
            const first = panel.innerHTML;
            panel.querySelector('.gm-vida-year').onchange({ target: { value: '2001' } });
            out({ first, saved: JSON.parse(mem.get(`${country().product}.vida`)) });
        """)
        self.assertIn('<option value="49" selected>', got["first"])
        self.assertIn('<option value="1990" selected>', got["first"])
        self.assertIn('value="m" checked', got["first"])
        self.assertEqual(got["saved"], {"prov": "49", "year": 2001, "sex": "m"})

    def test_a_slow_load_for_an_old_choice_changes_nothing_and_the_buttons_wait(self):
        """Madrid's file is held; Zamora is chosen and drawn while it loads; Madrid's file then arrives. The life and its
        figures stay Zamora's (the bug was Madrid's numbers under Zamora's name)."""
        got = run(self.SETUP + self.PANEL + """
            Math.random = () => 0.25;
            const seed = V.newSeed();
            const h = vida();
            h.hashes.juego.set('vida');
            await until('gm-vida-tell');
            panel.querySelector('.gm-vida-prov').onchange({ target: { value: '28' } });
            hold('28');
            panel.querySelector('.gm-vida-tell').onclick();
            const loading = panel.innerHTML;
            panel.querySelector('.gm-vida-prov').onchange({ target: { value: '49' } });
            panel.querySelector('.gm-vida-tell').onclick();
            await settle();
            release('28');
            await settle();
            panel.querySelector('.gm-vida-all').onclick();
            const html = panel.innerHTML;
            const choice = JSON.parse(mem.get(`${country().product}.vida`));
            out({ loading, missing: texts('49', { year: choice.year, sex: choice.sex, seed }).filter((m) => !html.includes(m)),
                  html });
        """)
        self.assertRegex(got["loading"], r'class="btn gm-vida-tell" disabled')
        self.assertIn("Cargando las tasas del INE", got["loading"])
        self.assertEqual(got["missing"], [])
        self.assertNotIn("disabled", got["html"])

    def test_a_code_while_another_tab_is_open_waits_for_the_tab(self):
        got = run(self.SETUP + self.PANEL + """
            const h = vida();
            h.hashes.juego.set('vida');
            await until('gm-vida-tell');
            h.key('Home');
            const before = h.app.state.highlight;
            h.hashes.vida.set(V.makeCode({ prov: '49', year: 1985, sex: 'f', last: vdoc.last, seed: 9 }));
            await settle();
            const away = { tab: h.selected(), same: h.app.state.highlight === before };
            h.hashes.juego.set('vida');
            await until('gm-vida-share');
            out({ away, tab: h.selected(), missing: texts('49', { year: 1985, sex: 'f', seed: 9 }).filter((m) => !panel.innerHTML.includes(m)),
                  highlight: [...(h.app.state.highlight?.states ?? [])], zamora: index('49') });
        """)
        self.assertEqual(got["away"], {"tab": "today", "same": True})
        self.assertEqual(got["tab"], "vida")
        self.assertEqual(got["missing"], [])
        self.assertEqual(got["highlight"], [got["zamora"]])


@unittest.skipUnless(NODE, "node is not installed")
class ResultCardTest(unittest.TestCase):
    """The day's result as an image (web/js/ext/game/resultCard.js) and the album card, both on card.js, drawn on a
    canvas that records what is written on it."""

    SETUP = """
        const texts = [], rects = [];
        const ctx = new Proxy({}, { get: (o, k) => {
          if (k in o) return o[k];
          if (k === 'fillText') return (s) => texts.push(String(s));
          if (k === 'strokeRect') return (...a) => rects.push(a);
          if (k === 'measureText') return (s) => ({ width: String(s).length * 10 });
          if (k === 'createLinearGradient') return () => ({ addColorStop() {} });
          return () => {};
        }, set: () => true });
        globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ctx }) };
        globalThis.Path2D = class { moveTo() {} lineTo() {} };
        const { resultCard } = await import('./web/js/ext/game/resultCard.js');
        const { albumCard } = await import('./web/js/ext/game/albumPanel.js');
        const { CARD_W, CARD_H } = await import('./web/js/ext/game/card.js');
        const draw = (r) => { texts.length = 0; rects.length = 0; const cv = resultCard(r); return { texts: [...texts], rects: [...rects], size: [cv.width, cv.height] }; };
        const cell = P.dailyCell(pool, P.dayNumber());
        const states = load('states');
        const place = [w.raw.counties[w.raw.county[cell]].name, w.raw.states[w.raw.owner[cell]].name,
                       states[w.raw.owner[cell]].community?.name, ...cities.map((c) => c.name)].filter((n) => n && n.length > 2);
    """

    def card(self, body, lang="es"):
        return run(self.SETUP + body, lang)

    def test_the_card_says_the_result_and_no_place(self):
        got = self.card("""
            const a = draw({ day: 12, kms: [412, 180, 64, 8.4], won: true, clues: 4, mode: 'flat' });
            const b = draw({ day: 3, kms: [700, 650, 640, 630, 620, 610], won: false, clues: 6 });
            const letter = (c) => /\\p{L}/u.test(c || '');
            const placesIn = (txt) => place.filter((n) => { for (let i = txt.indexOf(n); i >= 0; i = txt.indexOf(n, i + 1)) {
              if (!letter(txt[i - 1]) && !letter(txt[i + n.length])) return true; } return false; });
            const named = [...a.texts, ...b.texts].flatMap(placesIn), control = placesIn(`8 km · ${place[0]}`);
            out({ a, b, named, control, frame: [1, 1, CARD_W - 2, CARD_H - 2] });
        """)
        a, b = got["a"], got["b"]
        self.assertEqual(a["size"], [1200, 630])
        self.assertIn("Adivina el hexágono", a["texts"])
        self.assertIn("8 km", a["texts"])
        self.assertIn("N.º 12 · Sin relieve", a["texts"])
        self.assertIn("70 puntos · 4 de 6 intentos · Pistas: 4/6", a["texts"])
        self.assertEqual([x for x in a["texts"] if x.startswith(("≤", ">"))], ["≤ 25 km", "≤ 100 km", "≤ 300 km", "> 300 km"])
        self.assertIn("Distancias de cada color: regla del juego", a["texts"])  # the bands are labelled a convention
        self.assertIn("X", b["texts"])
        self.assertIn("N.º 3", b["texts"])  # Normal adds no mode
        self.assertIn("0 puntos · 6 de 6 intentos · Pistas: 6/6", b["texts"])
        self.assertEqual(got["named"], [])  # no municipality, province, community or city on the card
        self.assertTrue(got["control"])  # the check finds a name when there is one
        self.assertIn(got["frame"], a["rects"])

    def test_the_card_in_english(self):
        got = self.card("""out(draw({ day: 12, kms: [412, 180, 64, 8], won: true, clues: 1, mode: 'one' }).texts);""", "en")
        self.assertIn("Guess the hex", got)
        self.assertIn("No. 12 · One clue", got)
        self.assertIn("70 points · 4 of 6 tries · Clues: 1/6", got)
        self.assertIn("Distance of each colour: a rule of the game", got)
        for text in got:
            for word in ("puntos", "Pistas", "intentos", "Una pista", "N.º"):
                self.assertNotIn(word, text)

    def test_the_album_card_draws_on_the_shared_card(self):
        got = self.card("""
            const A = await import('./web/js/ext/game/album.js');
            const view = A.albumView({ album: {}, states, raw: w.raw, pool, firstFits: g.firstFits, stats: {} });
            texts.length = 0;
            const cv = albumCard(view, w);
            out({ texts, rects, size: [cv.width, cv.height], frame: [1, 1, CARD_W - 2, CARD_H - 2] });
        """)
        self.assertEqual(got["size"], [1200, 630])
        self.assertIn("Álbum de provincias", got["texts"])
        self.assertIn(got["frame"], got["rects"])

@unittest.skipUnless(NODE, "node is not installed")
class MinimapCoversTest(unittest.TestCase):
    def test_named_covers_compose_by_z_and_the_one_argument_call_still_works(self):
        got = model("""
            const log = [];
            const ctx = () => new Proxy({}, { get: (o, k) => (k in o ? o[k] : () => {}), set: () => true });
            const canvas = () => ({ width: 0, height: 0, style: {}, getContext: () => ctx(), addEventListener() {},
                                    getBoundingClientRect: () => ({ left: 0, top: 0 }) });
            globalThis.window = { devicePixelRatio: 1 };
            globalThis.document = { createElement: canvas };
            const { Minimap } = await import('./web/js/ui/minimap.js');
            const m = new Minimap(canvas(), { raw: { width: 100, height: 50 } }, { view: () => ({ x0: 0, y0: 0, x1: 1, y1: 1 }) }, () => {});
            const cover = (id) => () => log.push(id);
            m.setCover(cover('fog'));
            m.setCover(cover('flat'), 'game');
            const both = [...log];
            log.length = 0;
            m.setCover(null, 'game');
            const fogOnly = [...log];
            log.length = 0;
            m.setCover(null);
            const after = [...log], base = m.shown === m.base;
            // The game's flat land (z -1) under the fog (default z 0), whichever was set first.
            log.length = 0;
            m.setCover(cover('flat'), 'game', -1);
            m.setCover(cover('fog'));
            const flatFirst = log.slice(-2);
            m.setCover(null);
            m.setCover(null, 'game');
            log.length = 0;
            m.setCover(cover('fog'));
            m.setCover(cover('flat'), 'game', -1);
            const fogFirst = log.slice(-2);
            out({ both, fogOnly, after, base, flatFirst, fogFirst });
        """)
        self.assertEqual(got["both"], ["fog", "fog", "flat"])  # each setCover recomposes every cover, in order
        self.assertEqual(got["fogOnly"], ["fog"])
        self.assertEqual(got["after"], [])
        self.assertTrue(got["base"])
        self.assertEqual(got["flatFirst"], ["flat", "fog"])
        self.assertEqual(got["fogFirst"], ["flat", "fog"])

    def test_a_hidden_minimap_paints_nothing_and_catches_up_when_shown(self):
        # Three cells of 1 km on a 23 km map, 10 px a km: cell 1 overlaps cell 0's last column and wins it (cell order).
        got = model("""
            let paints = 0, draws = 0, observed;
            const img = (w, h) => ({ data: new Uint8ClampedArray(w * h * 4), width: w });
            let last;
            const ctx = () => new Proxy({ createImageData: img, putImageData: (i) => { paints++; last = i; },
                                          drawImage: () => draws++ },
                                        { get: (o, k) => (k in o ? o[k] : () => {}), set: () => true });
            const canvas = () => ({ width: 0, height: 0, style: {}, getContext: () => ctx(), addEventListener() {} });
            globalThis.window = { devicePixelRatio: 1 };
            globalThis.document = { createElement: canvas };
            globalThis.ResizeObserver = class { constructor(f) { observed = f; } observe() {} };
            const show = (on) => observed([{ contentRect: { width: on ? 230 : 0 } }]);
            const grid = { W: 1, H: 1, size: 3, cx: (i) => [0.5, 1.5, 0.5][i], cy: (i) => [0.5, 0.5, 5.5][i] };
            const tiny = { raw: { width: 23, height: 2 }, grid, rgb: [[200.9, 10, 10], [10, 200, 10], [10, 10, 200]] };
            const { Minimap } = await import('./web/js/ui/minimap.js');
            const m = new Minimap(canvas(), tiny, { view: () => ({ x0: 0, y0: 0, x1: 1, y1: 1 }) }, () => {});
            m.rebuild();
            m.setCover(() => {}, 'fog');
            const hidden = { paints, draws, stale: m.stale };
            show(true);
            const shown = { paints, draws };
            const px = (x, y) => [...last.data.slice((y * last.width + x) * 4, (y * last.width + x) * 4 + 4)];
            const pixels = { first: px(0, 0), shared: px(10, 5), second: px(20, 10), sea: px(22, 5), below: px(5, 15) };
            show(false);
            m.rebuild();
            m.draw();
            const again = { paints, draws };
            show(true);
            out({ hidden, shown, pixels, again, after: { paints, draws } });
        """)
        self.assertEqual(got["hidden"], {"paints": 0, "draws": 0, "stale": "rebuild"})
        self.assertEqual(got["shown"]["paints"], 1)  # one rebuild for the lens change and the cover set while hidden
        self.assertGreater(got["shown"]["draws"], 0)
        self.assertEqual(got["pixels"], {"first": [200, 10, 10, 255], "shared": [10, 200, 10, 255], "second": [10, 200, 10, 255],
                                         "sea": [13, 42, 71, 255], "below": [13, 42, 71, 255]})
        self.assertEqual(got["again"], got["shown"])
        self.assertEqual(got["after"]["paints"], 2)


@unittest.skipUnless(NODE, "node is not installed")
class ModesTest(unittest.TestCase):
    """The modes that wins unlock (web/js/ext/game/modes.js), without the DOM."""

    SETUP = "const M = await import('./web/js/ext/game/modes.js');\n"

    def test_thresholds_and_the_wins_left(self):
        got = run(self.SETUP + """
            const s = (won) => ({ won });
            out([[0, 6, 7, 29, 30].map((n) => M.unlocked(s(n))), M.unlocked(null), M.unlocked({ won: -4 }),
                 [0, 6, 7, 30].map((n) => M.MODES.map((m) => M.winsLeft(m, s(n))))]);
        """)
        self.assertEqual(got[0], [["normal"], ["normal"], ["normal", "flat"], ["normal", "flat"], ["normal", "flat", "one"]])
        self.assertEqual(got[1:3], [["normal"], ["normal"]])
        self.assertEqual(got[3], [[0, 7, 30], [0, 1, 24], [0, 0, 23], [0, 0, 0]])

    def test_valid_mode_drops_unknown_tampered_and_locked_ids(self):
        got = run(self.SETUP + """
            out([M.validMode('flat', { won: 7 }), M.validMode('one', { won: 30 }), M.validMode('one', { won: 29 }),
                 M.validMode('flat', { won: '7' }), M.validMode('flat', { won: 6 }), M.validMode('cheat', { won: 99 }),
                 M.validMode(undefined, { won: 99 }), M.validMode({}, { won: 99 }), M.validMode('flat', null)]);
        """)
        self.assertEqual(got, ["flat", "one", "normal", "flat", "normal", "normal", "normal", "normal", "normal"])

    def test_clues_after_a_guess_and_buying_clues(self):
        got = run(self.SETUP + """
            out([[1, 2, 3, 5, 6].map((n) => M.cluesAfterGuess('normal', 1, n, false)), M.cluesAfterGuess('normal', 4, 1, false),
                 M.cluesAfterGuess('flat', 1, 2, false), M.cluesAfterGuess('normal', 2, 2, true),
                 [1, 3, 6].map((n) => M.cluesAfterGuess('one', 1, n, false)), M.cluesAfterGuess('one', 1, 1, true),
                 [M.canBuyClue('normal', 1), M.canBuyClue('flat', 5), M.canBuyClue('normal', 6), M.canBuyClue('one', 1)]]);
        """)
        self.assertEqual(got[0], [2, 3, 4, 6, 6])  # one clue per miss, never more than six
        self.assertEqual(got[1:4], [4, 3, 2])  # bought clues stay; a win opens nothing
        self.assertEqual(got[4:6], [[1, 1, 1], 1])
        self.assertEqual(got[6], [True, True, False, False])

    def test_the_mode_is_chosen_before_the_first_guess_or_bought_clue(self):
        got = run(self.SETUP + """
            out([M.canChoose({ guesses: [], clues: 1 }, false), M.canChoose({ guesses: [5], clues: 2 }, false),
                 M.canChoose({ guesses: [], clues: 2 }, false), M.canChoose({ guesses: [], clues: 1 }, true)]);
        """)
        self.assertEqual(got, [True, False, False, False])

    def test_just_unlocked_only_on_the_day_of_the_threshold_win(self):
        got = run(self.SETUP + """
            out([M.justUnlocked({ won: 7, lastWin: 9 }, 9), M.justUnlocked({ won: 30, lastWin: 9 }, 9),
                 M.justUnlocked({ won: 7, lastWin: 8 }, 9), M.justUnlocked({ won: 8, lastWin: 9 }, 9),
                 M.justUnlocked({ won: 0, lastWin: 0 }, 0), M.justUnlocked(null, 9)]);
        """)
        self.assertEqual(got, ["flat", "one", None, None, None, None])



@unittest.skipUnless(NODE, "node is not installed")
class LensIdsTest(unittest.TestCase):
    def test_every_lens_the_clues_read_is_in_lens_ids(self):
        got = run("""
// A lens map that records the ids asked for: what the module reads must be in its LENS_IDS, or a lens that keeps its
// values in a file of its own (DECISIONS A178) would reach it without them.
const asked = new Set();
const recording = { get: (id) => (asked.add(id), lenses.get(id)), has: (id) => lenses.has(id) };

            const rg = P.gameData({ ...files, battles, lenses: recording });
            for (let k = 0; k < rg.pool.length; k += 7) P.buildClues(rg, rg.pool[k]);
            out({ asked: [...asked].sort(), ids: [...P.LENS_IDS] });
        """)
        self.assertGreater(len(got["asked"]), 10)
        self.assertEqual(sorted(set(got["asked"]) - set(got["ids"])), [])


if __name__ == "__main__":
    unittest.main()
