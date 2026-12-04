"""The recetario of «Tres ciudades» (web/js/ext/game/recetario.js; DECISIONS A220-A223, E520-E523), run with node on
Spain's data: the recipes a game makes against a brute force over the masks, the turn each one is first made, a
protected name made by its area, the near misses and where their product is nearest, the collection kept in
localStorage, the copy rules and the share line; and the panel's hooks (recetarioPanel.js) on a stand-in app and
localStorage: the log, the share text, the record and the collection toggle. Skipped without node."""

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
            // Steps from the territory to every land hex, the slow way.
            const dist = new Map([...P.territory(g)].map((c) => [c, 0]));
            for (let queue = [...dist.keys()]; queue.length;) {
              const c = queue.shift();
              for (let k = 0; k < 6; k++) {
                const j = d.grid.neighbour(c, k);
                if (d.isLand(j) && !dist.has(j)) { dist.set(j, dist.get(c) + 1); queue.push(j); }
              }
            }
            const misses = R.nearMisses(rd, g).map((m) => {
              const bit = 1 << rd.bit.get(m.product.id);
              const best = Math.min(...[...dist].filter(([c]) => rd.maskOf(c) & bit).map(([, n]) => n));
              return { qid: m.recipe.qid, product: m.product.id, missing: rd.productsOf(m.recipe.need & ~have).map((p) => p.id),
                       zone: m.recipe.zone, nearHas: !!(rd.maskOf(m.near) & bit), nearSteps: dist.get(m.near), best };
            });
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            const border = P.frontier(f, 0);
            const brings = border.map((c) => {
              const b = R.hexBrings(rd, f, [c]);
              const fips = d.provinceOf(c)?.fips;
              const local = b.recipes.map((r) => r.zone != null || r.provinces.includes(fips));
              const now = brute([...P.territory(f)]), after = brute([...P.territory(f), c]);
              return { local, products: b.products.map((p) => p.id).sort(), recipes: b.recipes.map((r) => r.qid).sort(),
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
            self.assertTrue(m["nearHas"])
            self.assertEqual(m["nearSteps"], m["best"])  # no hex with the product is closer
            self.assertGreater(m["best"], 0)  # the territory lacks it
        for b in got["brings"]:
            self.assertEqual(b["local"], sorted(b["local"], reverse=True))  # the province's and the area's first
            self.assertEqual(b["recipes"], b["want"])
            self.assertEqual(b["products"], b["wantProducts"])

    def test_every_community_has_recipes_and_none_has_them_all(self):
        # A territory of a whole community: the fewest, Madrid's, measured 8 on 4 December 2026, the most, Cataluña's,
        # 110 of 189 (E520).
        got = run("""
            const by = {};
            for (const c of d.part.cells) (by[d.regionOf(c)] ||= []).push(c);
            out({ total: rd.recipes.length, by: Object.fromEntries(P.REGIONS.map((r) => [r, brute(by[r]).length])) });
        """)
        self.assertEqual(len(got["by"]), 17)
        for region, n in got["by"].items():
            self.assertGreaterEqual(n, 5, region)
            self.assertLess(n, got["total"] * 0.8, region)

    def test_the_scripted_game_finds_few(self):
        # Three cities and their thirty hexes: discovery stays scarce (E520), so the book is not done in one game. The
        # scripted game in Aragón measured 49 of 189 on 4 December 2026.
        got = run("out({ n: R.discoveries(rd, scripted()).length, total: rd.recipes.length });")
        self.assertLess(got["n"], 60)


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
        self.assertLess(body.index("if (shared || challenge) return;"), body.index("s.record?.(g);"))

    def test_the_recetario_comes_only_with_its_data_file(self):
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn('country().data?.includes("recetario")', src)
        self.assertIn('import("./recetarioPanel.js").catch(() => null)', src)  # a failed load leaves the tab as it was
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

    def test_a_game_with_no_recipe_shares_no_line(self):
        self.assertIsNone(run("out(R.shareLine(rd, P.newGame(d, 'free')));"))


PANEL = PRELUDE + """
const mem = new Map();
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
  getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) } });
const { recetarioSection } = await import('./web/js/ext/game/recetarioPanel.js');
const app = { data: { states: load('states') } };
const rc = recetarioSection(app, d, load('recetario'));
const taken = (g) => g.log.map((e) => ({ turn: e.turn, text: `hex ${e.cell}` }));
"""


@unittest.skipUnless(G.NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    def run_panel(self, body, lang="es"):
        return G.run(body, lang, PANEL)

    def test_one_log_line_per_turn_and_the_hexes_stay_in_view(self):
        got = self.run_panel("""
            const g = scripted(), lines = rc.log(g, taken(g));
            const recipeLines = lines.filter((l) => !l.text.startsWith('hex '));
            out({ lines, perTurn: recipeLines.map((l) => l.turn), found: R.discoveries(rd, g).length,
                  shown: lines.slice().reverse().slice(0, 9).map((l) => l.text), last: taken(g).filter((l) => l.turn === 9).map((l) => l.text) });
        """)
        self.assertEqual(got["perTurn"], sorted(set(got["perTurn"])))  # at most one line a turn
        self.assertLess(len(got["perTurn"]), got["found"])
        self.assertEqual([l["turn"] for l in got["lines"]], sorted(l["turn"] for l in got["lines"]))
        for text in got["last"]:
            self.assertIn(text, got["shown"])  # the panel shows the last nine: the last turn's hexes are among them
        many = [l["text"] for l in got["lines"] if l["text"].startswith("Recetas nuevas")]
        self.assertTrue(all(t.endswith(".") for t in many))

    def test_html_before_and_after_the_first_city(self):
        got = self.run_panel("""
            const f = P.newGame(d, 'free');
            const before = rc.html(f);
            P.found(f, inAragon('Jaca'));
            out({ before, after: rc.html(f), preview: rc.preview(f, P.frontier(f, 0).slice(0, 1)) });
        """)
        self.assertIn("Cada ciudad da los productos", got["before"])
        self.assertIn("rc-toggle", got["before"])
        self.assertIn("Lo que da tu tierra", got["after"])
        self.assertNotIn("data-lens", got["after"])

    def test_record_share_and_the_collection(self):
        got = self.run_panel("""
            const g = scripted(), f = P.newGame(d, 'free');
            rc.record(f);  // nothing found: nothing written
            const empty = mem.size;
            rc.record(g);
            const saved = JSON.parse(mem.get('spainciv.recetario'));
            const btn = { onclick: null }, root = { querySelectorAll: () => [btn], querySelector: () => null };
            let renders = 0;
            rc.wire(root, () => renders++);
            const closed = rc.html(g);
            btn.onclick();
            out({ empty, n: Object.keys(saved).length, found: R.discoveries(rd, g).length, day: Object.values(saved)[0],
                  share: rc.shareLine(g), none: rc.shareLine(f), renders, closed: closed.includes('rc-book'), open: rc.html(g).includes('rc-book') });
        """)
        self.assertEqual(got["empty"], 0)
        self.assertEqual(got["n"], got["found"])
        self.assertEqual(got["day"], {"d": 3, "m": "d"})
        self.assertEqual(got["share"], f"🥘 {got['found']} recetas")
        self.assertIsNone(got["none"])
        self.assertEqual((got["renders"], got["closed"], got["open"]), (1, False, True))

    def test_the_share_line_goes_before_the_link(self):
        # partidaPanel.js's shareText hands the line to P.shareText among its `extra` lines, which go before the link,
        # and only when there is one (filter(Boolean)); the mark's line (nota.js) goes first.
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn("[notaLine(g), ...sections.map((x) => x.shareLine?.(g))].filter(Boolean)", src)


class RenderingTest(unittest.TestCase):
    def test_the_recetario_draws_nothing_on_the_map(self):
        # A220, A223: no overlay, no static layer, no repaint; the map's drag keeps repainting only its strips (A18, A26).
        for f in GAME.glob("recetario*.js"):
            src = f.read_text()
            for call in ("registerOverlay", "registerStaticLayer", "invalidate", "requestDraw"):
                self.assertNotIn(call, src, (f.name, call))


if __name__ == "__main__":
    unittest.main()
