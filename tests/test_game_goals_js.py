"""What brings a player back (web/js/ext/game/goals.js; DECISIONS A450-A453, E730-E733): «Tu España» on top of the
Diario, the days played in a row and this week from the diary's dated entries, an earlier day's hex played again as a
reto (#juego=d<N>) that counts for nothing, the album's nearest goal from the fixed daily order, and the level-2 streak
and frame. Run with node on Spain's data; skipped without it."""

import re
import unittest

from pipeline.build import game_copy as copy
from tests import test_game_js as G
from tests.test_game_js import NODE, run
from tests.test_game_diary_js import SETUP as DIARY, DockTest as DiaryDock
from tests import test_game_requests_js as RQ

GOALS = "const Go = await import('./web/js/ext/game/goals.js');\n"
# A days() list from {day: [kinds]}, as diary.js builds it.
LIST = "const listOf = (m) => Object.entries(m).map(([day, ks]) => ({ day: +day, items: ks.map((k) => ({ k })) })).sort((a, b) => b.day - a.day);\n"
# A press on a button of the dock with data-<key>="<value>", as the dock's click listener gets it.
PRESS = """const press = (h, attrs) => h.listeners().forEach((f) => f({ target: { closest: (sel) => {
  const k = sel.slice(6, -1); return k in attrs ? { dataset: { [k]: attrs[k] } } : null; } } }));\n"""


def goals(body, lang="es"):
    return run(LIST + GOALS + body, lang, G.MODEL)


@unittest.skipUnless(NODE, "node is not installed")
class PlayDaysTest(unittest.TestCase):
    def test_days_played_count_the_dailies_and_never_an_expedition(self):
        got = goals("""
            const list = listOf({ 2: ['hex'], 3: ['xp'], 4: ['album'], 5: ['req'], 6: ['pt', 'xp'], 8: ['hex'], 9: ['req'] });
            const played = Go.playedDays(list);
            out({ played, runToday: Go.playStreak(played, 9), runOpen: Go.playStreak(played.filter((d) => d !== 9), 9),
                  lapsed: Go.playStreak(played, 11), week: Go.weekCount(played, 9), weekLater: Go.weekCount(played, 14),
                  missed: Go.missedDays(list, 9), early: Go.missedDays(listOf({ 1: ['hex'] }), 3) });
        """)
        self.assertEqual(got["played"], [2, 4, 5, 6, 8, 9])  # day 3 had only an expedition
        self.assertEqual(got["runToday"], 2)  # 8 and 9
        self.assertEqual(got["runOpen"], 1)  # today still to play: the run up to yesterday stands
        self.assertEqual(got["lapsed"], 0)
        self.assertEqual((got["week"], got["weekLater"]), (5, 2))  # days 3-9; days 8-14
        self.assertEqual(got["missed"], [7, 6, 5, 3])  # this week's days before today without the hex, newest first
        self.assertEqual(got["early"], [2])  # never before day 1

    def test_level_streaks_count_wins_on_level_2_only(self):
        got = goals("""
            const hex = (day, won = true, level = 2) => ({ k: 'hex', day, won, ...(level === 1 ? {} : { level }) });
            const entries = [hex(1), hex(2), hex(3), hex(4, false), hex(5), hex(6), hex(7, true, 1), hex(8), { k: 'req', day: 9, won: true }];
            out([2, 4, 6, 8, 9].map((d) => Go.levelStreaks(entries, d)).concat([Go.levelStreaks([], 3)]));
        """)
        self.assertEqual(got, [{"best": 3, "at": 2}, {"best": 3, "at": 0}, {"best": 3, "at": 2}, {"best": 3, "at": 1},
                               {"best": 3, "at": 0}, {"best": 0, "at": 0}])

    def test_tu_espana_rows_leave_out_what_the_site_or_the_player_lacks(self):
        got = goals("""
            const list = listOf({ 7: ['hex'], 8: ['hex'], 9: ['req'] });
            const entries = [7, 8].map((day) => ({ k: 'hex', day, won: true, level: 2 }));
            const view = { got: 12, total: 50, complete: 2, communitiesTotal: 17 };
            const full = Go.yourSpain({ view, list, entries, stats: { best: 6 }, camino: { start: 3, stamps: [3, 4, 5] },
              explored: { x: 0.034, d: 1 }, today: 9 });
            const bare = Go.yourSpain({ list, entries: [], today: 9, camino: { start: null, stamps: [] } });
            out({ full, bare: bare.map((r) => r.id) });
        """)
        self.assertEqual(got["full"], [
            {"id": "provinces", "n": 12, "total": 50}, {"id": "communities", "n": 2, "total": 17},
            {"id": "camino", "n": 3, "total": 33}, {"id": "explored", "n": 0.034, "d": 1}, {"id": "played", "n": 3},
            {"id": "run", "n": 3}, {"id": "week", "n": 3, "total": 7}, {"id": "best", "n": 6}, {"id": "top", "n": 2}])
        self.assertEqual(got["bare"], ["played", "run", "week", "best"])

    def test_a_reto_is_an_earlier_day_only(self):
        got = goals("out(['d3', 'd8', 'd9', 'd10', 'd0', 'd03', 'd', '3', 'x', null, undefined, 'd1'].map((v) => Go.retoDay(v, 9)).concat([Go.dayValue(7)]));")
        self.assertEqual(got, [3, 8, None, None, None, None, None, None, None, None, None, 1, "d7"])


@unittest.skipUnless(NODE, "node is not installed")
class NearGoalTest(unittest.TestCase):
    SETUP = G.AlbumTest.SETUP + "const { goalLine } = await import('./web/js/ext/game/albumPanel.js');\n"

    def test_the_fewest_missing_and_the_first_day_after_today_they_come_up(self):
        got = run(self.SETUP + """
            const today = 40, order = P.shuffled(pool);
            const check = (album) => {
              const v = view(album), goal = A.nearGoal(v, pool, w.raw, today);
              const incomplete = v.communities.filter((c) => !c.complete), started = incomplete.filter((c) => c.got);
              const open = started.length ? started : incomplete;
              const missing = (c) => c.provinces.filter((p) => !p.days.length).map((p) => p.idx);
              const fewest = Math.min(...open.map((c) => missing(c).length));
              const near = open.filter((c) => missing(c).length === fewest);
              const at = (d) => near.find((c) => missing(c).includes(w.raw.owner[P.dailyCell(pool, d, order)]))?.code;
              const first = Array.from({ length: pool.length }, (_, k) => today + 1 + k).find((d) => at(d));
              return { goal, fewest, code: at(first), days: first - today, horizon: A.horizonOf(first - today) };
            };
            // Castilla y León with all but three provinces and everything else empty (the community started is the goal,
            // not a one-province community), and the album complete.
            const cyl = byName(view({}), 'Castilla y León');
            const most = Object.fromEntries(cyl.provinces.slice(3).map((p) => [p.fips, [1]]));
            const every = Object.fromEntries(A.provincesOf(view({})).map((p) => [p.fips, [1]]));
            out({ empty: check({}), cyl: check(most), done: A.nearGoal(view(every), pool, w.raw, today) });
        """)
        for case in ("empty", "cyl"):
            c = got[case]
            self.assertEqual((c["goal"]["code"], c["goal"]["missing"], c["goal"]["days"]), (c["code"], c["fewest"], c["days"]), case)
            self.assertEqual(c["goal"]["horizon"], c["horizon"], case)
            self.assertGreaterEqual(c["goal"]["days"], 1)  # from tomorrow on: today's hex is never looked at
        self.assertEqual(got["empty"]["goal"]["missing"], 1)  # nothing started: a one-province community
        self.assertEqual((got["cyl"]["goal"]["name"], got["cyl"]["goal"]["missing"]), ("Castilla y León", 3))
        self.assertIsNone(got["done"])

    def test_a_horizon_and_never_a_day_count(self):
        got = run(self.SETUP + "out([1, 2, 6, 7, 8, 31, 32, 365, 366, 4000].map(A.horizonOf));")
        self.assertEqual(got, ["days", "days", "days", "days", "weeks", "weeks", "months", "months", "later", "later"])

    def test_tomorrow_cannot_be_told_from_the_line(self):
        # Over 400 days of one album, the line for a goal due tomorrow is the line for one due in two to six days: it
        # says the same whether tomorrow's hex is in the community or not. No day count, no «mañana».
        for lang, tomorrow in (("es", "mañana"), ("en", "tomorrow")):
            got = run(self.SETUP + """
                const cyl = byName(view({}), 'Castilla y León');
                const v = view(Object.fromEntries(cyl.provinces.slice(3).map((p) => [p.fips, [1]])));
                const rows = Array.from({ length: 400 }, (_, k) => k + 1).map((today) => ({
                  days: A.nearGoal(v, pool, w.raw, today).days, line: goalLine(v, { g: { ...g, w }, today }) }));
                out(rows);
            """, lang)
            by = lambda lo, hi: {r["line"] for r in got if lo <= r["days"] <= hi}
            self.assertTrue(by(1, 1) and by(2, 6), lang)
            self.assertEqual(by(1, 1), by(2, 6), lang)
            self.assertEqual(len(by(1, 7)), 1, lang)
            for r in got:
                second = re.split(r"(?<=\.) ", r["line"])[1]
                self.assertFalse(re.search(r"\d", second) or tomorrow in r["line"].lower(), r["line"])

    def test_the_line_names_the_community_and_never_a_province(self):
        for lang, pattern in (("es", r"^Castilla y León: te faltan 3 provincias para completarla\. La próxima (puede salir en (los próximos días|las próximas semanas|los próximos meses)|no puede salir hasta dentro de más de un año)\.$"),
                              ("en", r"^Castilla y León: 3 provinces to go\. The next one (can come up in (the next few days|the coming weeks|the coming months)|cannot come up for more than a year)\.$")):
            got = run(self.SETUP + """
                const cyl = byName(view({}), 'Castilla y León');
                const v = view(Object.fromEntries(cyl.provinces.slice(3).map((p) => [p.fips, [1]])));
                const line = goalLine(v, { g: { ...g, w }, today: 40 });
                out({ line, none: goalLine(v, { g: { ...g, w } }), names: A.provincesOf(v).map((p) => p.name) });
            """, lang)
            self.assertRegex(got["line"], pattern)
            self.assertEqual(got["none"], "")
            rest = got["line"].replace("Castilla y León", "")  # León the province is also in the community's name
            self.assertFalse([n for n in got["names"] if n in rest])
            for sentence in re.split(r"(?<=\.) ", got["line"]):
                self.assertEqual(copy.web_problems(sentence, lang), [], sentence)


@unittest.skipUnless(NODE, "node is not installed")
class RetoDockTest(unittest.TestCase):
    """An earlier day in the dock: #juego=d<N> plays that day's hex in the "today" tab and moves nothing."""

    SETUP = G.GameDockTest.SETUP + PRESS + """
        const D = await import('./web/js/ext/game/diary.js');
        const back = day - 2, backCell = P.dailyCell(pool, back);
        const diary = () => JSON.parse(mem.get('spainciv.diario') || '{"entries":[]}').entries;
        async function viaLink(h, value) {
          h.hashes.juego.set(value);
          const early = h.hashes.juego.get(); // while the game's data loads
          while (!h.dock.innerHTML.includes('gm-head')) await tick();
          return early;
        }
    """

    def test_a_link_to_an_earlier_day_plays_it_and_changes_nothing(self):
        got = run(self.SETUP + """
            const before = { stats: { played: 4, won: 4, streak: 2, best: 2, lastDay: day - 1, lastWin: day - 1 }, mode: 'normal' };
            mem.set(KEY, JSON.stringify(before));
            const h = harness();
            const early = await viaLink(h, `d${back}`);
            const first = h.dock.innerHTML, hash = h.hashes.juego.get();
            const shared = (html) => /<pre class="gm-share">([^<]*)</.exec(html)?.[1];
            const far2 = g.land.find((c) => P.cellKm(w.grid, proj, c, backCell) > 300);
            h.click(far2);
            const mid = saved();
            h.click(backCell);
            const end = h.dock.innerHTML, s = saved();
            h.close();
            // A reload keeps the reto's tries; today's game is untouched.
            const again = harness();
            await viaLink(again, `d${back}`);
            const reloaded = again.dock.innerHTML;
            again.close();
            out({ first, early, hash, mid, end, share: shared(end), s, diary: diary(), reloaded, back, today: day });
        """)
        self.assertIn(f"N.º {got['back']}", got["first"])
        self.assertIn("Reto: el hexágono del", got["first"])
        self.assertIn("no cuenta para las rachas, el nivel, el álbum, el Camino ni el diario", got["first"])
        self.assertIn('data-reto=""', got["first"])  # the way back to today's game
        self.assertNotIn("gm-modes-box", got["first"])  # a reto is Normal on level 1: no mode, no level
        self.assertEqual(got["hash"], f"d{got['back']}")
        self.assertEqual(got["early"], f"d{got['back']}")  # the link keeps its day while the data loads
        self.assertEqual(got["mid"]["reto"]["day"], got["back"])
        self.assertNotIn("today", got["mid"])
        self.assertIn("gm-end", got["end"])
        self.assertTrue(got["share"].startswith(f"Adivina el hexágono n.º {got['back']} · Reto · 2/6"))
        self.assertTrue(got["share"].endswith(f"#juego=d{got['back']}"))
        self.assertNotIn("Partidas:", got["end"])  # the stats are not a reto's
        self.assertNotIn("Nueva en tu álbum", got["end"])
        self.assertIn('data-goto="today"', got["end"])  # today's hex is still to play
        self.assertEqual(got["s"]["stats"], {"played": 4, "won": 4, "streak": 2, "best": 2, "lastDay": got["today"] - 1,
                                             "lastWin": got["today"] - 1})
        self.assertNotIn("album", got["s"])
        self.assertNotIn("camino", got["s"])
        self.assertEqual(got["diary"], [])
        self.assertIn("2/6", got["reloaded"])

    def test_back_to_today_and_a_link_of_today_plays_todays_game(self):
        got = run(self.SETUP + """
            const h = harness();
            await viaLink(h, `d${back}`);
            press(h, { reto: '' });
            const home = [h.dock.innerHTML.includes('gm-reto'), h.hashes.juego.get(), h.dock.innerHTML.includes(`N.º ${day}`)];
            h.click(cell);
            const won = saved();
            // From the end of today's game, the diary's button for an earlier day; then the footer's «el hexágono».
            press(h, { reto: String(back) });
            const reto = [h.dock.innerHTML.includes('gm-reto'), h.hashes.juego.get()];
            press(h, { goto: 'today' });
            const left = h.dock.innerHTML.includes('gm-reto');
            h.close();
            const t2 = harness();
            await viaLink(t2, `d${day}`);
            const todays = [t2.dock.innerHTML.includes('gm-reto'), t2.hashes.juego.get()];
            t2.close();
            const t3 = harness();
            await viaLink(t3, `d${day + 1}`); // a clock ahead of this one: today's game
            const ahead = t3.dock.innerHTML.includes('gm-reto');
            t3.close();
            out({ home, won: [won.stats.won, won.today.guesses.length, Object.keys(won.album || {}).length], reto, left, todays, ahead, day });
        """)
        self.assertEqual(got["home"], [False, "1", True])
        self.assertEqual(got["won"], [1, 1, 1])
        self.assertEqual(got["reto"], [True, f"d{got['day'] - 2}"])
        self.assertFalse(got["left"])
        self.assertEqual(got["todays"], [False, "1"])
        self.assertFalse(got["ahead"])

    def test_a_reto_in_english(self):
        got = run(self.SETUP + """
            const h = harness();
            await viaLink(h, `d${back}`);
            const first = h.dock.innerHTML;
            h.click(backCell);
            const end = h.dock.innerHTML;
            h.close();
            out({ first, share: /<pre class="gm-share">([^<]*)</.exec(end)?.[1] });
        """, "en")
        self.assertIn("Challenge: the hex of", got["first"])
        self.assertIn("Back to today&#39;s hex", got["first"])
        self.assertIn(" · Challenge · 1/6", got["share"])
        for word in ("Reto", "hexágono", "álbum"):
            self.assertNotIn(word, got["first"] + got["share"])


@unittest.skipUnless(NODE, "node is not installed")
class ExploreTest(unittest.TestCase):
    def test_a_guess_a_reto_and_a_requests_try_reach_espana_por_descubrir(self):
        # A453: the game says where it was tapped with the "reveal" event, which ext/explore keeps with the fog hidden.
        got = RQ.run(RQ.RequestTabTest.SETUP + """
            const h = harness(), heard = [];
            h.app.emit = (k, ev) => heard.push([k, ev.cell]);
            await h.open();
            h.click(far);
            h.click(far); // the same hex again: not a try
            h.hashes.juego.set(`d${day - 1}`);
            h.click(cell);
            await openRequest(h);
            h.click(wrong[0]);
            h.close();
            out({ heard, far, cell, wrong: wrong[0] });
        """)
        self.assertEqual(got["heard"], [["reveal", got["far"]], ["reveal", got["cell"]], ["reveal", got["wrong"]]])


@unittest.skipUnless(NODE, "node is not installed")
class LevelRewardTest(unittest.TestCase):
    def test_a_level_2_win_says_the_run_on_it_and_the_best(self):
        got = run(G.GameDockTest.SETUP + """
            const streakOf = (n, last = day - 1) => ({ played: n, won: n, streak: n, best: n, lastDay: last, lastWin: last });
            const hexOn = (d, level = 2) => ({ k: 'hex', day: d, cell: pool[d], fips: states[w.raw.owner[pool[d]]].fips,
              muni: w.raw.counties[w.raw.county[pool[d]]].geoid, won: true, tries: 2, best: 5, points: 95, clues: 2, mode: 'normal', level });
            const play = async (entries) => {
              mem.clear();
              mem.set(KEY, JSON.stringify({ stats: streakOf(5) }));
              mem.set('spainciv.diario', JSON.stringify({ v: 1, entries }));
              const h = harness();
              await h.open();
              h.click(cell);
              const html = /<p class="gm-level">[^<]*<\\/p>/g;
              const lines = h.dock.innerHTML.match(html) || [];
              h.close();
              return lines;
            };
            out({ second: await play([hexOn(day - 1)]),
                  under: await play([day - 6, day - 5, day - 4, day - 3].map((d) => hexOn(d)).concat([hexOn(day - 1)])),
                  record: await play([hexOn(day - 2), hexOn(day - 1)]) });
        """)
        self.assertEqual(got["second"], ['<p class="gm-level">Llevas 2 días seguidos acertando en este nivel. Es tu mejor racha en este nivel.</p>'])
        self.assertIn("Llevas 2 días seguidos acertando en este nivel. Tu mejor racha en este nivel es de 4 días.", got["under"][0])
        self.assertIn("Llevas 3 días seguidos acertando en este nivel. Es tu mejor racha en este nivel.", got["record"][0])

    def test_the_level_2_card_has_its_own_frame(self):
        got = run(G.ResultCardTest.SETUP + """
            const fills = [];
            const a = draw({ day: 12, kms: [412, 8], won: true, clues: 2, level: 2 });
            const b = draw({ day: 12, kms: [412, 8], won: true, clues: 2 });
            const c = draw({ day: 12, kms: [412, 8], won: true, clues: 2, reto: true });
            out({ a: a.rects, b: b.rects, inner: [14, 14, CARD_W - 28, CARD_H - 28], c: c.texts });
        """)
        self.assertIn(got["inner"], got["a"])
        self.assertNotIn(got["inner"], got["b"])
        self.assertEqual(len(got["a"]), len(got["b"]) + 1)
        self.assertIn("N.º 12 · Reto", got["c"])


@unittest.skipUnless(NODE, "node is not installed")
class TuEspanaTest(unittest.TestCase):
    def test_the_diary_opens_with_tu_espana_and_the_days_missed_this_week(self):
        got = RQ.run(DiaryDock.SETUP + """
            const h = harness();
            h.app.explore = { explored: () => ({ x: 0.034, d: 1 }) };
            await h.open();
            h.click(cell);
            await openDiary(h);
            const html = diaryEl.innerHTML;
            h.close();
            out({ html, day });
        """)
        html = got["html"]
        self.assertIn("Tu España", html)
        self.assertIn("<dt>Provincias en el álbum</dt><dd>1/", html)
        self.assertIn("<dt>Comunidades completas</dt><dd>", html)
        self.assertIn("<dt>Tierra descubierta</dt><dd>3,4", html)
        self.assertIn("<dt>Días jugados</dt><dd>1 día</dd>", html)
        self.assertIn("<dt>Días seguidos jugando</dt><dd>1 día</dd>", html)
        self.assertIn("<dt>Esta semana</dt><dd>1 de 7 días</dd>", html)
        self.assertIn("<dt>Mejor racha acertando</dt><dd>1 día</dd>", html)
        self.assertNotIn("Mejor racha en el nivel", html)  # no level-2 win yet
        self.assertNotIn("Camino de Santiago", html)  # this site has no camino.json
        missed = [int(x) for x in re.findall(r'data-reto="(\d+)"', html)]
        self.assertEqual(missed, [d for d in range(got["day"] - 1, max(0, got["day"] - 7), -1)])

    def test_rows_and_lines_in_both_languages(self):
        for lang in ("es", "en"):
            got = run(DIARY + GOALS + """
                const { t } = await import('./web/js/i18n.js');
                const rows = [{ id: 'provinces', n: 3, total: 50 }, { id: 'communities', n: 1, total: 17 }, { id: 'camino', n: 5, total: 33 },
                  { id: 'explored', n: 0.034, d: 1 }, { id: 'played', n: 1 }, { id: 'run', n: 4 }, { id: 'week', n: 5, total: 7 },
                  { id: 'best', n: 0 }, { id: 'top', n: 2 }].map(DP.yoursRow);
                const lines = [1, 2, 5].flatMap((n) => [t('game.level.run', { n }), t('game.level.best', { n }), t('game.album.goal', { community: 'Galicia', n })])
                  .concat(['days', 'weeks', 'months', 'later'].map((h) => t(`game.album.goal.${h}`))).concat([t('game.level.record'), t('game.reto.rules'), t('game.yours.retos'),
                  t('game.reto.head', { date: D.dateText(3, 9) }), t('game.reto.back')]);
                out({ rows, lines });
            """, lang)
            for line in got["lines"]:
                self.assertEqual(copy.web_problems(line, lang), [], line)
            texts = [x for r in got["rows"] for x in (r["label"], r["value"])] + got["lines"]
            for text in texts:
                self.assertTrue(text and "{" not in text and not re.search(r"\bgame\.\w", text), text)
            if lang == "es":
                self.assertEqual([r["value"] for r in got["rows"]], ["3/50", "1/17", "5 de 33 etapas", "3,4\xa0%", "1 día", "4 días",
                                                                     "5 de 7 días", "0 días", "2 días"])
                self.assertEqual(got["rows"][-1]["label"], "Mejor racha en el nivel 2")
            else:
                self.assertEqual(got["rows"][-1]["label"], "Best streak on level 2")
                for text in texts:
                    for word in ("días", "provincias", "etapa", "racha", "reto"):
                        self.assertNotIn(word, text.lower())


if __name__ == "__main__":
    unittest.main()
