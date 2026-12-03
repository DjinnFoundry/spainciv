"""The reference games of «Tres ciudades» (web/js/ext/game/mejor.js, partida_mejor.json; DECISIONS A208, E508): the
saved codes replay to their totals on today's data and rules, the search is deterministic, its disjoint triple adds up
when played together, and it beats the measures of E373 and E379. Then the mark (nota.js; A209, E509): its sentences,
its share line, and no reference made on other data. Run with node on sites/es/data; skipped without it."""

import json
import unittest

from pipeline.build import game_copy as copy, spain_partida_mejor as SPM
from tests import test_partida_js as T

BEST = json.loads((T.ROOT / "sites" / "es" / "data" / SPM.FILE).read_text(encoding="utf-8"))
MEJOR = """
const M = await import('./web/js/ext/game/mejor.js');
const N = await import('./web/js/ext/game/nota.js');
const BEST = %s;
d.best = BEST.best; // as loadPartida sets it
""" % json.dumps(BEST)


def run(body, lang="es"):
    return T.run(MEJOR + body, lang)


@unittest.skipUnless(T.G.NODE, "node is not installed")
class ReferenceTest(unittest.TestCase):
    def test_every_saved_code_replays_to_its_total(self):
        # A rules or data change that is not rebuilt (bump VERSION, change hexPoints, new partida.json) fails here.
        got = run("""
            out(Object.fromEntries(Object.entries(BEST.best).map(([k, b]) => {
              const r = P.decode(d, b.code);
              return [k, { error: r.error ?? null, warning: r.warning ?? null, over: !!r.game?.over, mode: r.game?.mode,
                           total: r.game ? P.score(r.game).total : null, cities: r.game?.cities.length,
                           founded: r.game?.cities.map((c) => c.founded), regions: r.game?.cities.map((c) => d.regionOf(c.cell)) }];
            })));
        """)
        self.assertEqual(sorted(got), sorted([*SPM.REGIONS, SPM.FREE]))
        for key, g in got.items():
            self.assertEqual((g["error"], g["warning"], g["over"], g["mode"]), (None, None, True, "free"), key)
            self.assertEqual(g["total"], BEST["best"][key]["total"], key)
            self.assertEqual((g["cities"], g["founded"]), (3, [0, 0, 0]), key)
            if key != SPM.FREE:
                self.assertEqual(set(g["regions"]), {key}, key)

    def test_the_python_communities_are_the_game_s(self):
        self.assertEqual(run("out([...P.REGIONS]);"), list(SPM.REGIONS))
        self.assertEqual(run("out(P.VERSION);"), BEST["rules"])


@unittest.skipUnless(T.G.NODE, "node is not installed")
class SearchTest(unittest.TestCase):
    def test_the_search_finds_the_saved_game_again(self):
        got = run("out(['17', '04'].map((r) => M.bestGame(d, r)).map((b) => [b.code, b.total]));")
        self.assertEqual(got, [[BEST["best"]["17"]["code"], BEST["best"]["17"]["total"]],
                               [BEST["best"]["04"]["code"], BEST["best"]["04"]["total"]]])

    def test_the_disjoint_triple_adds_up_when_played_together(self):
        got = run("""
            const res = [];
            for (const reg of ['01', '02', '17']) {
              for (const [name, choose] of Object.entries(M.CHOOSERS)) {
                const solo = M.soloGames(d, M.candidates(d, reg), choose), t = M.bestDisjoint(solo);
                res.push([reg, name, t.sum, M.play(d, t.cells, choose).raw]);
              }
            }
            out(res);
        """)
        self.assertEqual(len(got), 6)
        for reg, name, alone, together in got:
            self.assertAlmostEqual(alone, together, places=6, msg=(reg, name))

    def test_a_city_picks_its_border_and_ties_go_to_the_lower_cell(self):
        got = run("""
            const g = P.newGame(d, 'free');
            P.found(g, inAragon('Zaragoza'));
            const year = P.playYear(g), border = P.frontier(g, 0);
            const best = Math.max(...border.map((c) => P.hexPoints(d, c, year)));
            const c = M.mostPoints(g, 0, new Set(), year), skip = M.mostPoints(g, 0, new Set([c]), year);
            out({ c, top: border.filter((x) => P.hexPoints(d, x, year) === best)[0], skip, inBorder: border.includes(skip),
                  look: border.includes(M.lookahead(g, 0, new Set(), year)) });
        """)
        self.assertEqual(got["c"], got["top"])
        self.assertNotEqual(got["skip"], got["c"])
        self.assertTrue(got["inBorder"] and got["look"])

    def test_aragon_beats_the_measures_of_e373_and_e379(self):
        # E373: Zaragoza, Huesca and Teruel in turn 1, every border the one with the most points: 6,079. E379: the best
        # single city of Aragón, La Joyosa, 4,642 (tests/test_partida_js.py BiasTest).
        got = run("""
            const g = P.newGame(d, 'free');
            for (const n of ['Zaragoza', 'Huesca', 'Teruel']) P.found(g, inAragon(n));
            M.autoplay(g, M.mostPoints);
            out(P.score(g).total);
        """)
        self.assertEqual(got, 6079)
        self.assertGreater(BEST["best"]["02"]["total"], 6079)
        self.assertGreater(BEST["best"]["02"]["total"], 4642)


@unittest.skipUnless(T.G.NODE, "node is not installed")
class NotaTest(unittest.TestCase):
    RATIOS = (0.263, 0.386, 0.999, 1, 1.2)

    def test_one_rounded_figure_and_from_one_on_it_beats(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), total = P.score(g).total;
                out({ total, rows: %s.map((r) => {
                  const bench = { total: Math.round(total / r) };
                  return { r: N.rating(total, bench), bench: bench.total, mine: N.notaSentence(g, bench, LANG),
                           theirs: N.notaSentence(g, bench, LANG, true), share: N.notaShare(g, bench, LANG) };
                }) });
            """ % json.dumps(self.RATIOS), lang)
            beat = {"es": "supera", "en": "beats"}[lang]
            self.assertEqual(len(got["rows"]), len(self.RATIOS))
            for row in got["rows"]:
                for text in (row["mine"], row["theirs"], row["share"]):
                    self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
                    for n in (got["total"], row["bench"]):  # the exact totals only in the fold
                        self.assertNotIn(f"{n:,}".replace(",", "." if lang == "es" else ","), text)
                        self.assertNotIn(str(n), text)
                    self.assertEqual(beat in text.lower(), row["r"] >= 1, (lang, text))
                self.assertTrue(row["mine"].startswith({"es": "Tu partida", "en": "Your game"}[lang]))
                self.assertTrue(row["theirs"].startswith({"es": "Esta partida", "en": "This game"}[lang]))
            self.assertIn({"es": "casi el 40 %", "en": "almost 40%"}[lang], got["rows"][1]["mine"])
            # Just under the reference: near a hundred, never «supera».
            self.assertIn({"es": "cerca del 100 %", "en": "about 100%"}[lang], got["rows"][2]["mine"])

    def test_the_scripted_game_of_aragon(self):
        got = run("""
            const g = scripted(), b = N.benchmark(d, g);
            out({ key: N.referenceKey(g), total: P.score(g).total, bench: b.total, r: N.rating(P.score(g).total, b),
                  s: N.notaSentence(g, b, 'es'), same: N.benchmark(d, g) === b });
        """)
        self.assertEqual((got["key"], got["total"], got["bench"]), ("02", 2726, BEST["best"]["02"]["total"]))
        self.assertAlmostEqual(got["r"], 2726 / BEST["best"]["02"]["total"])
        self.assertEqual(got["s"], "Tu partida suma casi el 18 % de los puntos de la mejor que encontró el juego.")
        self.assertTrue(got["same"])  # played once per data and key

    def test_a_free_game_is_compared_with_all_of_spain(self):
        got = run("""
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            while (!f.over) P.endTurn(f);
            const b = N.benchmark(d, f), none = P.newGame(d, 'free');
            while (!none.over) P.endTurn(none);
            out({ key: N.referenceKey(f), bench: b.total, cities: b.game.cities.length, empty: N.notaSentence(none, b, 'es') });
        """)
        self.assertEqual((got["key"], got["bench"], got["cities"]), ("free", BEST["best"]["free"]["total"], 3))
        self.assertIsNone(got["empty"])  # a game with no points says nothing

    def test_no_reference_from_other_data_or_rules(self):
        got = run("""
            const g = scripted(), code = BEST.best['02'].code;
            const at = (best) => N.benchmark({ ...d, best }, g);
            out({ other: at({ '02': { code: code.replace(`-${d.id}-`, '-zzzzzz-') } }),
                  rules: at({ '02': { code: code.replace('P1-', 'P9-') } }),
                  broken: at({ '02': { code: code + 'x' } }),
                  daily: at({ '02': { code: code.replace('-l-', '-d3-') } }),
                  missing: at({}), none: at(null),
                  ok: !!at({ '02': { code } }), sentence: N.notaSentence(g, null, 'es'), share: N.notaShare(g, null, 'es') });
        """)
        for key in ("other", "rules", "broken", "daily", "missing", "none", "sentence", "share"):
            self.assertIsNone(got[key], key)
        self.assertTrue(got["ok"])
        # The panel shows no mark, fold or share line without a reference.
        src = (T.GAME / "partidaPanel.js").read_text()
        self.assertIn('const bench = N.benchmark(data, g);\n    if (!bench) return "";', src)
        self.assertIn('line ? [line] : []', src)

    def test_the_share_text_carries_the_line_and_no_place(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), s = P.score(g), line = N.notaShare(g, N.benchmark(d, g), LANG);
                out({ line, text: P.shareText(g, s, 'https://x/#juego=partida', [line]), plain: P.shareText(g, s, 'https://x/') });
            """, lang)
            self.assertIn(got["line"], got["text"])
            self.assertEqual(got["text"].split("\n")[-2], got["line"])  # before the link
            self.assertEqual(len(got["plain"].split("\n")), 4)
            self.assertNotRegex(got["text"], r"Zaragoza|Jaca|Alcañiz|Arag")


if __name__ == "__main__":
    unittest.main()
