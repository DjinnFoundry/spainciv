"""The reference games of «Tres ciudades» (web/js/ext/game/mejor.js, partida_mejor.json; DECISIONS A208, E508): the
saved codes replay to their totals on today's data and rules, the search is deterministic, its disjoint triple adds up
when played together, and it beats the measures of E373 and E379. Run with node on sites/es/data; skipped without it."""

import json
import unittest

from pipeline.build import spain_partida_mejor as SPM
from tests import test_partida_js as T

BEST = json.loads((T.ROOT / "sites" / "es" / "data" / SPM.FILE).read_text(encoding="utf-8"))
MEJOR = """
const M = await import('./web/js/ext/game/mejor.js');
const BEST = %s;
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


if __name__ == "__main__":
    unittest.main()
