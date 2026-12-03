"""The recetario of «Tres ciudades» (web/js/ext/game/recetario.js; DECISIONS A220-A223, E520-E523), run with node on
Spain's data: the recipes a game makes against a brute force over the masks, the turn each one is first made, a
protected name made by its area, the near misses, the collection kept in localStorage, the copy rules and the share
line. Skipped without node."""

import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import test_game_js as G
from tests import test_partida_js as PT

GAME = ROOT / "web" / "js" / "ext" / "game"

PRELUDE = PT.PRELUDE + """
const R = await import('./web/js/ext/game/recetario.js');
const rd = R.recetarioData(load('recetario'), d);
// The brute force: every recipe whose products all lie in the OR of the cells' masks, or whose area holds one of them.
const food = d.lens('food');
function brute(cells) {
  let mask = 0;
  const zones = new Set();
  for (const c of cells) {
    mask |= rd.maskOf(c);
    for (const z of food.labels?.[c] || []) zones.add(z);
  }
  return rd.recipes.filter((r) => (r.zone != null ? zones.has(r.zone)
    : r.products.every((p) => mask & (1 << rd.bit.get(p))))).map((r) => r.qid).sort();
}
"""


def run(body, lang="es"):
    return G.run(body, lang, PRELUDE)


@unittest.skipUnless(G.NODE, "node is not installed")
class DiscoveryTest(unittest.TestCase):
    def test_the_scripted_game_against_a_brute_force(self):
        got = run("""
            const g = scripted();
            const found = R.discoveries(rd, g);
            // The territory once each turn is played: the cities founded by then and the hexes taken at its end.
            const byTurn = Array.from({ length: 10 }, (_, t) => brute([
              ...g.cities.filter((c) => c.founded <= t).flatMap((c) => c.cells.slice(0, c.start)),
              ...g.log.filter((e) => e.turn <= t).map((e) => e.cell)]));
            const stamped = Array.from({ length: 10 }, (_, t) => found.filter((f) => f.turn <= t).map((f) => f.recipe.qid).sort());
            const back = P.decode(d, P.encode(g)).game;
            out({ all: found.map((f) => f.recipe.qid).sort(), final: brute([...P.territory(g)]), byTurn, stamped,
                  turns: found.map((f) => f.turn), again: R.discoveries(rd, back).map((f) => [f.recipe.qid, f.turn]),
                  first: found.map((f) => [f.recipe.qid, f.turn]) });
        """)
        self.assertGreater(len(got["all"]), 10)
        self.assertEqual(got["all"], got["final"])
        self.assertEqual(got["stamped"], got["byTurn"])  # each recipe on the first turn it can be made
        self.assertEqual(got["turns"], sorted(got["turns"]))
        self.assertEqual(got["again"], got["first"])  # the game code gives back the same recipes

    def test_a_protected_name_is_made_by_its_area(self):
        got = run("""
            const r = rd.recipes.find((x) => x.name === 'Queso Manchego');
            const cell = d.part.cells.find((c) => (food.labels?.[c] || []).includes(r.zone) && P.foundError(P.newGame(d, 'free'), c) === null);
            const before = R.discoveries(rd, P.newGame(d, 'free')).length;
            const g = P.newGame(d, 'free');
            P.found(g, cell);
            out({ zone: r.zone, kind: r.kind, name: food.names[r.zone], got: R.discoveries(rd, g).some((f) => f.recipe === r), before });
        """)
        self.assertEqual(got["kind"], "registered")
        self.assertTrue(got["name"].startswith("Queso Manchego"))
        self.assertTrue(got["got"])
        self.assertEqual(got["before"], 0)

    def test_near_misses_and_what_a_hex_brings(self):
        got = run("""
            const g = scripted();
            const have = R.available(rd, g).mask;
            const misses = R.nearMisses(rd, g).map((m) => ({ qid: m.recipe.qid, product: m.product.id,
              missing: rd.productsOf(m.recipe.need & ~have).map((p) => p.id), zone: m.recipe.zone }));
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            const border = P.frontier(f, 0);
            const brings = border.map((c) => {
              const b = R.hexBrings(rd, f, [c]);
              const now = brute([...P.territory(f)]), after = brute([...P.territory(f), c]);
              return { products: b.products.map((p) => p.id).sort(), recipes: b.recipes.map((r) => r.qid).sort(),
                       want: after.filter((q) => !now.includes(q)).sort(),
                       wantProducts: rd.productsOf(rd.maskOf(c) & ~R.available(rd, f).mask).map((p) => p.id).sort() };
            });
            out({ misses, brings });
        """)
        self.assertLessEqual(len(got["misses"]), 3)
        self.assertTrue(got["misses"])
        for m in got["misses"]:
            self.assertEqual(m["missing"], [m["product"]])
            self.assertIsNone(m["zone"])
        for b in got["brings"]:
            self.assertEqual(b["recipes"], b["want"])
            self.assertEqual(b["products"], b["wantProducts"])

    def test_every_community_could_make_fifty(self):
        # A territory of a whole community makes this many recipes at most; the fewest, Cantabria's, measured 62.
        got = run("""
            const by = {};
            for (const c of d.part.cells) (by[d.regionOf(c)] ||= []).push(c);
            out(Object.fromEntries(P.REGIONS.map((r) => [r, brute(by[r]).length])));
        """)
        self.assertEqual(len(got), 17)
        for region, n in got.items():
            self.assertGreaterEqual(n, 50, region)


@unittest.skipUnless(G.NODE, "node is not installed")
class CollectionTest(unittest.TestCase):
    def test_normalize_and_add(self):
        got = run("""
            const q = rd.recipes[0].qid, q2 = rd.recipes[1].qid;
            const clean = R.normalize({ [q]: { d: 12, m: 'd' }, Q1: { d: 1, m: 'd' }, [q2]: { d: -1, m: 'd' },
                                        [rd.recipes[2].qid]: { d: 3, m: 'x' }, [rd.recipes[3].qid]: 'hola' }, rd);
            const g = scripted();
            const added = R.addDiscoveries(clean, g, R.discoveries(rd, g));
            const free = P.newGame(d, 'free');
            P.found(free, inAragon('Jaca'));
            const again = R.addDiscoveries(added, free, R.discoveries(rd, free));
            out({ clean, junk: [R.normalize(null, rd), R.normalize('x', rd), R.normalize([1], rd)], kept: added[q],
                  daily: Object.values(added).filter((e) => e.m === 'd' && e.d === g.day).length,
                  free: Object.values(again).filter((e) => e.m === 'l').length, view: R.collectionView(rd, again) });
        """)
        self.assertEqual(list(got["clean"]), [next(iter(got["clean"]))])
        self.assertEqual(got["junk"], [{}, {}, {}])
        self.assertEqual(got["kept"], {"d": 12, "m": "d"})  # a recipe already there keeps its first day
        self.assertGreater(got["daily"], 5)
        self.assertGreaterEqual(got["free"], 0)
        v = got["view"]
        self.assertEqual(sum(g["total"] for g in v["groups"]), v["total"])
        self.assertEqual(sum(g["got"] for g in v["groups"]), v["got"])
        self.assertTrue(v["outside"])

    def test_only_own_games_add(self):
        # persist() returns before the recetario records anything for a challenge or a shared game.
        src = (GAME / "partidaPanel.js").read_text()
        body = re.search(r"function persist\(\) \{(.*?)\n  \}", src, re.S).group(1)
        self.assertLess(body.index("if (shared || challenge) return;"), body.index("rc?.record(g);"))

    def test_the_recetario_comes_only_with_its_data_file(self):
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn('if (country().data?.includes("recetario"))', src)
        self.assertIn('import("./recetarioPanel.js")', src)
        self.assertFalse((ROOT / "web" / "data" / "recetario.json").exists())  # the US has no such file


@unittest.skipUnless(G.NODE, "node is not installed")
class CopyTest(unittest.TestCase):
    def test_every_sentence_passes_the_copy_rules(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted();
                const f = P.newGame(d, 'free');
                P.found(f, inAragon('Jaca'));
                const lines = P.frontier(f, 0).flatMap((c) => R.bringsLines(R.hexBrings(rd, f, [c])));
                out({ prose: [...R.prose(rd, g), ...lines], share: R.shareLine(rd, g), n: R.discoveries(rd, g).length });
            """, lang)
            self.assertGreater(len(got["prose"]), 10)
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            self.assertEqual(got["share"], f"🥘 {got['n']} {'recetas' if lang == 'es' else 'recipes'}")
            self.assertNotRegex(got["share"], r"Zaragoza|Jaca|Alcañiz|Arag")


class RenderingTest(unittest.TestCase):
    def test_the_recetario_draws_nothing_on_the_map(self):
        # A220, A223: no overlay, no static layer, no repaint; the map's drag keeps repainting only its strips (A18, A26).
        for f in GAME.glob("recetario*.js"):
            src = f.read_text()
            for call in ("registerOverlay", "registerStaticLayer", "invalidate", "requestDraw"):
                self.assertNotIn(call, src, (f.name, call))


if __name__ == "__main__":
    unittest.main()
