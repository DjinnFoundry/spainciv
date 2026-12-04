"""«Tres ciudades» (web/js/ext/game/partida.js; DECISIONS A130-A134, A200, E373-E382, E500-E502): the yields of two hexes
worked by hand from INE's rows, the ‱ over all of Spain, the daily community, growth, the score, what the player
knows and the explorer, the game code, the advisors' lines and the copy rules of every sentence. Run with node on sites/es/data; skipped without it."""

import json
import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import test_game_js as G

GAME = ROOT / "web" / "js" / "ext" / "game"

# Spain's data (test_game_js.LOAD) and the game's view of it.
PRELUDE = G.LOAD + """
const P = await import('./web/js/ext/game/partida.js');
const part = load('partida'), hab = load('habitantes'), nation = load('nation').nation.yields;
await lensValues(P.LENS_IDS); // what loadPartida fetches before the tab opens
const d = P.partidaData({ w, part, people: hab.people, lenses, wonders: load('wonders').wonders, resources: load('resources'),
                          states: load('states'), nation });
const inAragon = (n) => d.part.cells.find((c) => d.nameOf(c) === n && d.regionOf(c) === '02');
const ARAGON_DAY = 3; // dailyRegion(3) is Aragón (see DailyTest)
const { t } = await import('./web/js/i18n.js');
// The cells at most `k` steps from `from` (a Set), over any hex, `from` included.
function within(from, k) {
  let seen = new Set(from), edge = [...from];
  for (let s = 0; s < k; s++) {
    const next = [];
    for (const c of edge) for (let dd = 0; dd < 6; dd++) {
      const j = d.grid.neighbour(c, dd);
      if (j >= 0 && !seen.has(j)) { seen.add(j); next.push(j); }
    }
    edge = next;
  }
  return seen;
}
// The land neighbours of a cell.
const landAround = (c) => [0, 1, 2, 3, 4, 5].map((k) => d.grid.neighbour(c, k)).filter((j) => d.isLand(j));
// A daily game in Aragón: Alcañiz in 2016, Jaca in 2017, Zaragoza in 2018, every border by default.
function scripted() {
  const g = P.newGame(d, 'daily', ARAGON_DAY);
  P.found(g, inAragon('Alcañiz'));
  P.endTurn(g);
  P.found(g, inAragon('Jaca'));
  P.endTurn(g);
  P.found(g, inAragon('Zaragoza'));
  while (!g.over) P.endTurn(g);
  return g;
}
"""


def run(body, lang="es"):
    return G.run(body, lang, PRELUDE)


@unittest.skipUnless(G.NODE, "node is not installed")
class YieldsTest(unittest.TestCase):
    def test_two_hexes_worked_by_hand(self):
        got = run("""
            const at = (c) => ({ name: d.nameOf(c), people: hab.people[c],
              ...Object.fromEntries(P.YIELDS.map((y) => [y, d.yieldOf(y, c)])),
              modelled: Object.fromEntries(P.YIELDS.map((y) => [y, d.modelledOf(y, c)])) });
            out({ gozon: at(2167), buendia: at(9500) });
        """)
        # Gozón (33025, Asturias), detailed by INE (Censo anual de población, 1 January 2024, table 69992):
        # A 216, J 104, M 201 employed residents; Padrón 2025: 10,407 residents, 7,434 of them on cell 2167
        # (habitantes.json: 5 of the 7 samples of Gozón fall on it). Asturias: 5,619.6 R&D workers (INE R&D statistic
        # 2025, table 82978) over J + M = 12,204 + 21,585 in the province.
        g = got["gozon"]
        self.assertEqual(g["name"], "Gozón")
        share = g["people"] / 10407
        self.assertAlmostEqual(g["food"], 216 * share, delta=1)
        self.assertAlmostEqual(g["science"], (104 + 201) * share * 5619.6 / (12204 + 21585), delta=1)
        self.assertEqual(g["modelled"], {"food": 0, "production": 0, "science": 0, "culture": 0})
        # Buendía (16041, Cuenca) has fewer than 500 residents: INE gives no sections. Cuenca's A is 11,257 employed,
        # 8,780 of them in its detailed municipalities; its employed are 83,554, 71,778 in the detailed ones. Buendía's
        # 156 employed (table 66594) take 156 / 11,776 of the remainder, and its whole Padrón (422) is on cell 9500.
        b = got["buendia"]
        self.assertEqual((b["name"], b["people"]), ("Buendía", 422))
        self.assertAlmostEqual(b["food"], (11257 - 8780) * 156 / (83554 - 71778), delta=1)
        self.assertEqual(b["modelled"]["food"], b["food"])  # all of it estimated

    def test_all_of_spain_is_ten_thousand(self):
        got = run("""
            const all = d.part.cells;
            const y = P.territoryYields(d, all, 2025);
            out({ ...Object.fromEntries(P.YIELDS.map((k) => [k, P.perMyriad(y[k], nation[k])])),
                  people: P.perMyriad(y.people, d.spainPop(2025)), people2016: P.perMyriad(P.territoryYields(d, all, 2016).people, d.spainPop(2016)) });
        """)
        for k in ("food", "production", "culture"):
            self.assertAlmostEqual(got[k], 10000, places=6, msg=k)
        self.assertAlmostEqual(got["science"], 10000 * 310151 / 310336, places=3)  # Ceuta and Melilla are secret
        self.assertAlmostEqual(got["people"], 10000, delta=1)
        self.assertAlmostEqual(got["people2016"], 10000, delta=1)


@unittest.skipUnless(G.NODE, "node is not installed")
class DailyTest(unittest.TestCase):
    def test_the_community_of_the_day(self):
        got = run("out({ days: Array.from({ length: 60 }, (_, k) => P.dailyRegion(k + 1)), regions: P.REGIONS });")
        days = got["days"]
        # A changed seed, generator or list changes every day's community: this pins them (day 1 is Murcia).
        self.assertEqual(days[:20], ["14", "06", "02", "09", "15", "03", "08", "12", "04", "05", "07", "17", "01", "13",
                                     "11", "10", "16", "14", "06", "02"])
        self.assertEqual(days[17:], days[:-17])  # every 17 days
        self.assertEqual(sorted(set(days[:17])), got["regions"])
        self.assertNotIn("18", days)
        self.assertNotIn("19", days)

    def test_the_draw_does_not_follow_the_hex_game(self):
        src = (GAME / "partida.js").read_text()
        self.assertRegex(src, r"dailyCell\(REGIONS, day, ORDER\)")
        self.assertEqual(len(re.findall(r"dailyCell\(", src)), 1)  # the one call, over REGIONS
        self.assertNotIn("pool", src)


@unittest.skipUnless(G.NODE, "node is not installed")
class RulesTest(unittest.TestCase):
    def test_a_city_on_a_map_city_takes_its_name(self):
        # Granada's hex (cities.json) lies in the comarca Vegas del Genil; the city founded there is Granada.
        got = run("""
            const cell = cities.find((c) => c.name === 'Granada').cell;
            const g = P.newGame(d, 'free');
            P.found(g, cell);
            out({ hex: d.nameOf(cell), city: g.cities[0].name });
        """)
        self.assertEqual(got, {"hex": "Vegas del Genil", "city": "Granada"})

    def test_founding(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            const z = inAragon('Zaragoza'), madrid = d.part.cells.find((c) => d.nameOf(c) === 'Madrid');
            const sea = w.raw.owner.findIndex((o) => o < 0);
            const out_ = [P.foundError(g, sea), P.foundError(g, madrid), P.found(g, z), P.found(g, z)];
            const free = P.newGame(d, 'free');
            out({ errors: out_, ring: g.cities[0].cells.length, madrid: P.found(free, madrid),
                  more: [P.found(free, inAragon('Jaca')), P.found(free, inAragon('Alcañiz')), P.found(free, inAragon('Teruel'))] });
        """)
        self.assertEqual(got["errors"], ["notLand", "outside", None, "own"])
        self.assertEqual(got["ring"], 7)
        self.assertIsNone(got["madrid"])  # the free game founds anywhere
        self.assertEqual(got["more"], [None, None, "noMore"])

    def test_growth(self):
        got = run("""
            const g = P.newGame(d, 'free');
            const a = inAragon('Alcañiz');
            P.found(g, a);
            const front = P.frontier(g, 0);
            const best = P.defaultPick(g, 0);
            const pat = (c) => d.patrimonio(c), pop = (c) => d.popOf(c, 2016);
            const maxPat = Math.max(...front.map(pat));
            const tied = front.filter((c) => pat(c) === maxPat);
            out({ front, best, inFront: front.includes(best), maxPat, bestPat: pat(best), tiedPop: Math.max(...tied.map(pop)), bestPop: pop(best),
                  lowest: tied.filter((c) => pop(c) === pop(best))[0] === best});
        """)
        self.assertTrue(got["inFront"])
        self.assertEqual(got["bestPat"], got["maxPat"])
        self.assertEqual(got["bestPop"], got["tiedPop"])
        self.assertTrue(got["lowest"])

    def test_picks_go_first_and_cities_never_take_each_others_hexes(self):
        got = run("""
            const g = P.newGame(d, 'free');
            const a = inAragon('Zaragoza');
            P.found(g, a);
            const def0 = P.defaultPick(g, 0);
            // City 2 two hexes beyond city 1's default hex, so that both can reach it.
            const near = (c) => [0, 1, 2, 3, 4, 5].map((k) => d.grid.neighbour(c, k));
            const b = near(def0).filter((c) => d.isLand(c) && !g.held.has(c)).flatMap(near)
              .find((c) => c !== def0 && !near(def0).includes(c) && P.foundError(g, c) === null);
            P.found(g, b);
            const both = P.frontier(g, 0).includes(def0) && P.frontier(g, 1).includes(def0);
            const err = P.pick(g, 1, def0);
            const twice = P.pick(g, 0, def0);
            const growth = P.growth(g);
            P.endTurn(g);
            const owners = new Map();
            let clash = false;
            g.cities.forEach((c, k) => c.cells.forEach((x) => { if (owners.has(x)) clash = true; owners.set(x, k); }));
            out({ both, err, twice, growth, def0, city1: g.cities[0].cells.includes(def0), city2: g.cities[1].cells.includes(def0), clash,
                  held: g.held.size === g.cities.reduce((s, c) => s + c.cells.length, 0) });
        """)
        self.assertTrue(got["both"])  # the setup: both cities can reach city 1's default
        self.assertIsNone(got["err"])
        self.assertEqual(got["twice"], "picked")  # city 1 cannot pick what city 2 already did
        self.assertFalse(got["city1"])
        self.assertTrue(got["city2"])  # the pick went first, so city 1's default moved on
        self.assertTrue(got["growth"][1]["picked"])
        self.assertFalse(got["clash"])
        self.assertTrue(got["held"])

    def test_an_enclosed_city_stops_growing(self):
        got = run("""
            // Ceuta: one land hex, no land neighbour.
            const ceuta = d.part.cells.find((c) => d.provinceOf(c).fips === '51');
            const g = P.newGame(d, 'free');
            P.found(g, ceuta);
            const pick = P.defaultPick(g, 0);
            while (!g.over) P.endTurn(g);
            out({ pick, cells: g.cities[0].cells.length, science: d.yieldOf('science', ceuta), log: g.log.length });
        """)
        self.assertEqual(got, {"pick": -1, "cells": 1, "science": None, "log": 0})

    def test_a_city_grows_every_turn_from_its_founding(self):
        got = run("const g = scripted(); out(g.cities.map((c) => [c.founded, c.cells.length, c.start]));")
        for founded, size, start in got:
            self.assertEqual(size, start + 10 - founded)

    def test_founding_later_always_scores_less(self):
        # E373: a city scores from its founding turn and the yields stay the same, so the rules say so. Aragón (day 3)
        # with Zaragoza, Huesca and Teruel, every border by default; the greedy line picks the border hex with the
        # most points every turn, entorno included (what the map's labels show).
        # The explorer lines (E501): a scout uses up the turn, so its picks go and the cities grow by default; the
        # lookahead picks the border hex whose points plus those of the best hex it opens (one not on the frontier yet)
        # are the most, knowing every hex. The figures are E501's and E505's.
        got = run("""
            const sites = [inAragon('Zaragoza'), inAragon('Huesca'), inAragon('Teruel')];
            const best = (g, cells) => cells.reduce((a, c) => (P.hexGain(g, c) > P.hexGain(g, a) ? c : a));
            function ahead(g, k) {
              const f = P.frontier(g, k).filter((c) => !g.picks.includes(c)), now = new Set(f);
              let top = -1, val = -Infinity;
              for (const c of f) {
                const own = P.hexGain(g, c);
                g.held.set(c, k);
                g.cities[k].cells.push(c);
                const opens = P.frontier(g, k).filter((x) => !now.has(x) && !g.picks.includes(x));
                const v = own + (opens.length ? P.hexGain(g, best(g, opens)) : 0);
                g.cities[k].cells.pop();
                g.held.delete(c);
                if (v > val) [top, val] = [c, v];
              }
              return top;
            }
            function play(turns, how = null, scouts = []) {
              const g = P.newGame(d, 'daily', ARAGON_DAY);
              while (!g.over) {
                if (scouts.includes(g.turn)) {
                  const err = P.explore(g, g.cities.length ? P.reach(g)[0] : sites[0]);
                  if (err) throw new Error(err);
                } else {
                  sites.forEach((c, k) => { if (turns[k] === g.turn) P.found(g, c); });
                  if (how) g.cities.forEach((_, k) => {
                    const f = P.frontier(g, k).filter((c) => !g.picks.includes(c));
                    if (f.length) P.pick(g, k, how === 'greedy' ? best(g, f) : ahead(g, k));
                  });
                }
                P.endTurn(g);
              }
              return P.score(g).total;
            }
            out({ first: play([0, 0, 0]), staggered: play([0, 4, 8]), late: play([1, 1, 1]), alone: play([0, 99, 99]),
                  greedy: play([0, 0, 0], 'greedy'), scoutFirst: play([1, 1, 1], null, [0]), scoutFirstGreedy: play([1, 1, 1], 'greedy', [0]),
                  scout2: play([0, 0, 0], 'greedy', [1]), scout5: play([0, 0, 0], 'greedy', [4]), ahead: play([0, 0, 0], 'ahead') });
        """)
        self.assertEqual(got, {"first": 4436, "staggered": 3905, "late": got["late"], "alone": 3423, "greedy": 6740,
                               "scoutFirst": 3868, "scoutFirstGreedy": 5834, "scout2": 6710, "scout5": 6483,
                               "ahead": got["ahead"]})
        self.assertLess(got["late"], got["first"])
        self.assertEqual(got["ahead"], 7245)  # one lookahead strategy, measured (E501): not a bound

    def test_a_hex_adds_its_points(self):
        got = run("""
            const g = scripted(), c = g.cities[2], year = 2025;
            const each = c.cells.reduce((s, x) => s + P.hexPoints(d, x, year), 0);
            out({ each, whole: P.turnPoints(P.turnParts(d, c.cells, year)) });
        """)
        self.assertAlmostEqual(got["each"], got["whole"], places=6)


@unittest.skipUnless(G.NODE, "node is not installed")
class KnowledgeTest(unittest.TestCase):
    """What the game's readouts may show (E500): the player's territory, its frontier, what the explorer saw, and all
    of it once the game is over."""

    def test_what_is_known(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY), z = inAragon('Zaragoza'), te = inAragon('Teruel');
            const before = { site: P.siteKnown(g, te), sentence: P.previewSentence(g, te, LANG) === t('game.pt.s.unknownSite'),
                             reach: P.reach(g).length, aragon: d.part.cells.filter((c) => d.regionOf(c) === '02').length,
                             reachAragon: P.reach(g).every((c) => d.regionOf(c) === '02') };
            P.found(g, z);
            const front = P.frontier(g, 0), held = [...g.held.keys()];
            const knownFront = front.every((c) => P.isKnown(g, c)) && held.every((c) => P.isKnown(g, c));
            const reach = P.reach(g), two = within(new Set(held), 2);
            const reachOk = reach.every((c) => two.has(c) && d.isLand(c) && !P.isKnown(g, c));
            const allTwo = [...two].filter((c) => d.isLand(c) && !P.isKnown(g, c)).length === reach.length;
            P.endTurn(g);
            const target = P.reach(g)[0], siteBefore = P.siteKnown(g, target);
            const knownBefore = d.part.cells.filter((c) => P.isKnown(g, c)).length;
            const unknownSeen = P.revealed(d, target).filter((c) => !P.isKnown(g, c)).length;
            P.explore(g, target);
            const expected = [target, ...landAround(target)].sort((a, b) => a - b);
            const newly = d.part.cells.filter((c) => P.isKnown(g, c)).length - knownBefore;
            const after = { seen: [...g.seen].sort((a, b) => a - b), expected, site: P.siteKnown(g, target), siteBefore };
            while (!g.over) P.endTurn(g);
            out({ before, sizes: [held.length, front.length, reach.length], knownFront, reachOk, allTwo, after,
                  newly, unknownSeen, overAll: d.part.cells.every((c) => P.isKnown(g, c)),
                  overSite: P.siteKnown(g, te) });
        """)
        b = got["before"]
        self.assertFalse(b["site"])
        self.assertTrue(b["sentence"])  # a far site says only that the explorer has not been there
        self.assertEqual(b["reach"], b["aragon"])  # with no city: wherever the first can go, the community of the day
        self.assertTrue(b["reachAragon"])
        self.assertEqual(got["sizes"], [7, 12, 18])  # Zaragoza's ring, its frontier and the hexes two steps out
        self.assertTrue(got["knownFront"])
        self.assertTrue(got["reachOk"] and got["allTwo"])
        a = got["after"]
        self.assertEqual(a["seen"], a["expected"])  # the target and its land neighbours, nothing else
        self.assertFalse(a["siteBefore"])
        self.assertTrue(a["site"])
        self.assertGreater(got["unknownSeen"], 0)
        self.assertEqual(got["newly"], got["unknownSeen"])  # what it saw and did not know yet, exactly
        self.assertTrue(got["overAll"] and got["overSite"])  # a finished game shows everything


@unittest.skipUnless(G.NODE, "node is not installed")
class ExploreTest(unittest.TestCase):
    """«Mandar al explorador» (E500): it uses up the turn."""

    def test_the_explorer_uses_up_the_turn(self):
        got = run("""
            const z = inAragon('Zaragoza');
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, z);
            const sameTurn = P.exploreError(g, P.reach(g)[0]);
            P.endTurn(g);
            const twin = P.decode(d, P.encode(g), { ended: g.turn }).game; // the same game, that will not explore
            P.pick(g, 0, P.frontier(g, 0)[0]);
            const target = P.reach(g)[0];
            const err = P.explore(g, target);
            const after = { picks: g.picks.filter((p) => p != null).length, moves: g.moves[1], code: P.cellCode(target),
                            found: P.found(g, inAragon('Teruel')), pick: P.pick(g, 0, P.frontier(g, 0)[0]),
                            again: P.exploreError(g, P.reach(g)[0]), explored: P.exploredThisTurn(g) };
            const grows = JSON.stringify(P.growth(g)) === JSON.stringify(P.growth(twin));
            P.endTurn(g);
            P.endTurn(twin);
            const sameCells = JSON.stringify(g.cities[0].cells) === JSON.stringify(twin.cities[0].cells);
            const errors = { known: P.exploreError(g, z), frontier: P.exploreError(g, P.frontier(g, 0)[0]),
                             seen: P.exploreError(g, target), reach: P.exploreError(g, inAragon('Teruel')),
                             sea: P.exploreError(g, w.raw.owner.findIndex((o) => o < 0)) };
            while (g.turn < P.TURNS - 1) P.endTurn(g);
            errors.last = P.exploreError(g, P.reach(g)[0]);
            P.endTurn(g);
            errors.over = P.exploreError(g, P.reach(g)[0] ?? z);
            const fresh = P.newGame(d, 'daily', ARAGON_DAY), madrid = d.part.cells.find((c) => d.nameOf(c) === 'Madrid');
            errors.exploreOutside = P.exploreError(fresh, madrid);
            const free = P.newGame(d, 'free');
            errors.freeFar = P.exploreError(free, madrid); // the free game before its first city: anywhere on land
            out({ sameTurn, err, after, grows, sameCells, errors });
        """)
        self.assertEqual(got["sameTurn"], "foundedThisTurn")
        self.assertIsNone(got["err"])
        a = got["after"]
        self.assertEqual(a["picks"], 0)  # the turn's pick is dropped
        self.assertEqual(a["moves"], ["x" + a["code"]])
        self.assertEqual((a["found"], a["pick"], a["again"]), ("explored", "explored", "explored"))
        self.assertTrue(a["explored"])
        self.assertTrue(got["grows"] and got["sameCells"])  # the cities grow by their default rule
        # A frontier hex is known: the explorer goes one step past it, so it says so rather than «too far» (E500).
        self.assertEqual(got["errors"], {"known": "known", "frontier": "known", "seen": "known", "reach": "reach",
                                         "sea": "notLand", "last": "last", "over": "over",
                                         "exploreOutside": "exploreOutside", "freeFar": None})


    def test_faint_labels_are_the_seen_hexes_near_the_city(self):
        # E502: with a city selected, the hexes the explorer saw at most REACH steps from its territory and off its
        # frontier. Teruel scouted before founding is about 150 km from Jaca: none of it is near Jaca.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY), te = inAragon('Teruel');
            P.explore(g, te);
            P.endTurn(g);
            P.found(g, inAragon('Jaca'));
            const farAway = P.seenBeyond(g, 0);
            P.endTurn(g);
            const target = P.reach(g)[0];
            P.explore(g, target);
            const near = P.seenBeyond(g, 0), front = new Set(P.frontier(g, 0)), two = within(new Set(g.cities[0].cells), 2);
            out({ farAway, near: near.length, inside: near.every((c) => two.has(c) && !front.has(c) && !g.held.has(c) && g.seen.has(c)),
                  teruel: near.includes(te), target: near.includes(target), none: P.seenBeyond(g, 5) });
        """)
        self.assertEqual(got["farAway"], [])
        self.assertGreater(got["near"], 0)
        self.assertTrue(got["inside"] and got["target"])
        self.assertFalse(got["teruel"])
        self.assertEqual(got["none"], [])


@unittest.skipUnless(G.NODE, "node is not installed")
class ScoreTest(unittest.TestCase):
    def test_the_score_adds_up_its_turns(self):
        got = run("""
            const g = scripted(), s = P.score(g);
            const byHand = g.points.reduce((sum, turn) => sum + turn.reduce((a, pp) => a + P.turnPoints(pp), 0), 0);
            // Turn 10 (2025) of Zaragoza by hand: its yields' ‱ and its residents' ‱ of the Padrón 2025.
            const z = g.cities[2], y = P.territoryYields(d, z.cells, 2025);
            const last = P.YIELDS.reduce((a, k) => a + 1e4 * y[k] / nation[k], 0) + 1e4 * y.people / d.spainPop(2025)
              + P.entornoPoints(d, g.held, z.cells);
            out({ total: s.total, byHand, turns: g.points.length, last, lastModel: P.turnPoints(g.points[9][2]),
                  first: g.points[0].length, parts: s.parts, cities: s.cities.map((c) => c.total) });
        """)
        self.assertEqual(got["turns"], 10)
        self.assertEqual(got["total"], round(got["byHand"]))
        self.assertAlmostEqual(got["last"], got["lastModel"], places=6)
        self.assertEqual(got["first"], 1)  # only Alcañiz scored in 2016
        self.assertAlmostEqual(sum(got["parts"].values()), sum(got["cities"]), places=6)
        self.assertEqual(set(got["parts"]), {"food", "production", "science", "culture", "people", "entorno"})
        self.assertGreater(got["parts"]["entorno"], 0)  # Zaragoza is on the Ebro

    def test_heritage_victory_edges(self):
        got = run("""
            const at = (rules) => ({ wondersAt: new Map(rules.map((r, k) => [k, [{ rule: r }]])) });
            const cells = new Set([0, 1, 2, 3]);
            out([P.heritageVictory(at(['cathedral', 'cathedral', 'national_park']), cells),
                 P.heritageVictory(at(['cathedral', 'world_heritage', 'national_park']), cells),
                 P.heritageVictory(at(['great_university', 'world_heritage', 'national_park', 'cathedral']), cells),
                 P.heritageVictory(at([]), cells)]);
        """)
        self.assertEqual([v["won"] for v in got], [False, True, True, False])
        self.assertEqual(got[0]["classes"], ["national_park", "cathedral"])
        self.assertEqual(got[2]["classes"], ["world_heritage", "national_park", "great_university", "cathedral"])


@unittest.skipUnless(G.NODE, "node is not installed")
class EntornoTest(unittest.TestCase):
    """The entorno (E504): +ENTORNO_PCT % of a hex's yields for each of a river of the map, the sea and a wonder of the
    player's territory next to it, apart from the census figures."""

    def test_river_and_coast_of_two_cities(self):
        got = run("""
            const cell = (n) => [...w.cityByCell].find(([, x]) => x.name === n)[0];
            const z = cell('Zaragoza'), b = cell('Barcelona');
            const kinds = (c) => P.entornoOf(d, new Set(), c).map((x) => [x.kind, x.name ?? null]);
            out({ z: [d.riverAt(z), d.coastAt(z), kinds(z)], b: [d.riverAt(b), d.coastAt(b), kinds(b)] });
        """)
        self.assertEqual(got["z"], ["Ebro", False, [["river", "Ebro"]]])
        self.assertEqual(got["b"], [None, True, [["coast", None]]])

    def test_a_wonder_counts_only_when_held(self):
        got = run("""
            // A land hex beside exactly one wonder hex, with none of its own.
            const near = (c) => [0, 1, 2, 3, 4, 5].map((k) => d.grid.neighbour(c, k)).filter((j) => d.isLand(j));
            const pick = d.part.cells.find((c) => !d.wondersAt.has(c) && near(c).filter((j) => d.wondersAt.has(j)).length === 1);
            const wc = near(pick).find((j) => d.wondersAt.has(j));
            const has = (held) => P.entornoOf(d, held, pick).find((x) => x.kind === 'wonder') || null;
            out({ held: has(new Set([pick, wc])), not: has(new Set([pick])), first: d.wondersAt.get(wc)[0].name });
        """)
        self.assertEqual(got["held"], {"kind": "wonder", "name": got["first"]})
        self.assertIsNone(got["not"])

    def test_each_kind_adds_ten_percent_of_the_yields_and_never_touches_residents(self):
        got = run("""
            const all = new Set(d.part.cells); // every wonder held
            const mine = (c) => P.YIELDS.reduce((s, k) => s + P.perMyriad(d.yieldOf(k, c) || 0, d.nation[k]), 0);
            let worst = 0, untouched = true;
            const byKinds = [0, 0, 0, 0];
            for (const c of d.part.cells) {
              const n = P.entornoOf(d, all, c).length;
              byKinds[n]++;
              worst = Math.max(worst, Math.abs(P.entornoPoints(d, all, [c]) - (P.ENTORNO_PCT / 100) * n * mine(c)));
              const a = P.turnParts(d, [c], 2025, all), b = P.turnParts(d, [c], 2025);
              if ([...P.YIELDS, 'people'].some((k) => a[k] !== b[k]) || b.entorno !== 0) untouched = false;
            }
            out({ pct: P.ENTORNO_PCT, kinds: P.ENTORNO, worst, untouched, byKinds });
        """)
        self.assertEqual(got["pct"], 10)
        self.assertEqual(got["kinds"], ["river", "coast", "wonder"])
        self.assertLess(got["worst"], 1e-9)
        self.assertTrue(got["untouched"])
        self.assertTrue(all(n > 0 for n in got["byKinds"]), got["byKinds"])  # 0, 1, 2 and 3 kinds all happen

    def test_a_hex_gain_is_what_the_score_gains(self):
        # Every frontier hex of a game in Aragón, wonder hexes included: the turn's points with the hex minus without.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.found(g, inAragon('Huesca'));
            P.found(g, inAragon('Teruel'));
            for (let k = 0; k < 4; k++) P.endTurn(g);
            const year = P.playYear(g);
            const total = (held, cities) => cities.reduce((s, cells) => s + P.turnPoints(P.turnParts(d, cells, year, held)), 0);
            const before = total(g.held, g.cities.map((c) => c.cells));
            let worst = 0, preview = 0, n = 0, wonders = 0, spill = 0, told = 0;
            g.cities.forEach((city, k) => {
              for (const c of P.frontier(g, k)) {
                const held = new Map(g.held).set(c, k);
                const after = total(held, g.cities.map((x, j) => (j === k ? [...x.cells, c] : x.cells)));
                const gain = P.hexGain(g, c);
                worst = Math.max(worst, Math.abs(after - before - gain));
                // The preview: the hex's chips plus its Entorno chip (entornoGain) are what the score gains.
                preview = Math.max(preview, Math.abs(after - before - P.hexPoints(d, c, year) - P.entornoGain(g, [c])));
                n++;
                if (d.wondersAt.has(c)) wonders++;
                if (gain > P.hexPoints(d, c, year) + P.entornoPoints(d, held, [c]) + 1e-9) {
                  spill++;
                  if (P.entornoReasons(g, [c]).some((r) => r.startsWith('Lleva el entorno de '))) told++;
                }
              }
            });
            out({ worst, preview, n, wonders, spill, told });
        """)
        self.assertLess(got["worst"], 1e-9)
        self.assertLess(got["preview"], 1e-9)
        self.assertGreater(got["n"], 30)
        self.assertGreater(got["wonders"], 0)
        self.assertGreater(got["spill"], 0)  # a wonder hex also lifts the held hexes around it
        self.assertEqual(got["told"], got["spill"])  # and the preview says so

    def test_a_site_preview_is_what_the_score_gains(self):
        # Every site in Aragón with Zaragoza and Huesca founded: the new city's chips plus the Entorno chip
        # (entornoGain of its ring, wonders beside the other cities included) against the turn's points with and without.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.found(g, inAragon('Huesca'));
            for (let k = 0; k < 4; k++) P.endTurn(g);
            const year = P.playYear(g);
            const total = (held, cities) => cities.reduce((s, cells) => s + P.turnPoints(P.turnParts(d, cells, year, held)), 0);
            const before = total(g.held, g.cities.map((c) => c.cells));
            let worst = 0, n = 0, spill = 0;
            for (const c of d.part.cells) {
              if (P.foundError(g, c)) continue;
              const cells = P.ring(g, c), held = new Map(g.held);
              for (const x of cells) held.set(x, 2);
              const after = total(held, [...g.cities.map((x) => x.cells), cells]);
              const shown = P.turnPoints(P.turnParts(d, cells, year)) + P.entornoGain(g, cells);
              worst = Math.max(worst, Math.abs(after - before - shown));
              n++;
              if (P.entornoGain(g, cells) > P.entornoPoints(d, held, cells) + 1e-9) spill++;
            }
            out({ worst, n, spill });
        """)
        self.assertLess(got["worst"], 1e-9)
        self.assertGreater(got["n"], 500)
        self.assertGreater(got["spill"], 0)

    def test_el_escorial_beside_your_city(self):
        # The reviewers' case: a free game with a city beside cell 8966 (San Lorenzo de El Escorial, its monastery a
        # wonder). The border hex's Entorno chip and sentence carry what the monastery brings to the held hexes beside it.
        got = run("""
            const W = 8966, g = P.newGame(d, 'free');
            // Found two hexes away, so that W is on the border and not in the ring.
            const beside = (x) => [0, 1, 2, 3, 4, 5].some((k) => d.grid.neighbour(x, k) === W);
            const far = d.part.cells.find((c) => P.foundError(g, c) === null && !P.ring(g, c).includes(W)
              && P.ring(g, c).some((x) => beside(x) && !P.ring(g, c).some((y) => d.wondersAt.has(y))));
            P.found(g, far);
            const year = P.playYear(g), more = new Set([...g.held.keys(), W]);
            out({ name: d.nameOf(W), wonder: d.wondersAt.get(W)[0].name, frontier: P.frontier(g, 0).includes(W),
                  gain: P.hexGain(g, W), own: P.hexPoints(d, W, year) + P.entornoPoints(d, more, [W]),
                  chips: P.hexPoints(d, W, year) + P.entornoGain(g, [W]), reasons: P.entornoReasons(g, [W]),
                  sentence: P.entornoSentence(g, [W], LANG), grow: P.growthSentence(g, W, LANG) });
        """)
        self.assertEqual(got["name"], "San Lorenzo de El Escorial")
        self.assertTrue(got["frontier"])
        self.assertGreater(got["gain"], got["own"] + 0.1)  # the monastery lifts the city's hex beside it
        self.assertAlmostEqual(got["chips"], got["gain"], places=9)
        self.assertTrue(any(r.startswith(f"Lleva el entorno de {got['wonder']} a ") for r in got["reasons"]), got["reasons"])

    def test_both_games_name_the_same_river(self):
        # Wherever «Adivina el hexágono» says «Junto al X», the entorno names X too (A204); the Tajo and the Garona go by
        # their Spanish names (F202).
        got = G.run("""
            const T = await import('./web/js/ext/game/partida.js');
            await lensValues(T.LENS_IDS);
            const d = T.partidaData({ w, part: load('partida'), people: load('habitantes').people, lenses, wonders: load('wonders').wonders,
                                      resources: load('resources'), states: load('states'), nation: load('nation').nation.yields });
            let differ = 0, by = 0;
            for (const c of d.part.cells) {
              const p = g.river(c);
              if (p?.by !== 'on') continue;
              by++;
              if (d.riverAt(c) !== p.name) differ++;
            }
            const at = (n) => { const c = d.part.cells.find((x) => d.nameOf(x) === n); return [g.river(c)?.by === 'on' ? g.river(c).name : null, d.riverAt(c)]; };
            out({ by, differ, rivers: d.riverNames(), membrio: at('Membrío'), vielha: at('Vielha e Mijaran') });
        """, "es", G.PRELUDE)
        self.assertGreater(got["by"], 400)
        self.assertEqual(got["differ"], 0)
        self.assertEqual(got["membrio"], ["Tajo", "Tajo"])
        self.assertEqual(got["vielha"], [None, "Garona"])
        self.assertNotIn("Tejo", got["rivers"])
        self.assertNotIn("Garonne", got["rivers"])
        self.assertIn("Garona", got["rivers"])


class AlmanaqueTest(unittest.TestCase):
    def test_the_sources_page_gives_the_entorno_percentage_of_the_game(self):
        pct = re.search(r"export const ENTORNO_PCT = (\d+);", (GAME / "partida.js").read_text()).group(1)
        es = json.loads((ROOT / "sites" / "es" / "data" / "sources.json").read_text())
        en = json.loads((ROOT / "sites" / "es" / "data" / "sources.en.json").read_text())
        for sid in ("natural_earth_es", "siane"):
            k = next(i for i, x in enumerate(es) if x["id"] == sid)
            # The English overlay gives a list as {index: text} (web/js/app/data.js overlay).
            for lang, used in (("es", es[k]["used_for"]), ("en", list(en[str(k)]["used_for"].values()))):
                line = [u for u in used if "«Tres ciudades»" in u or "«Three cities»" in u]
                self.assertEqual(len(line), 1, (sid, lang, used))
                self.assertIn(f"+{pct} %", line[0], (sid, lang))


@unittest.skipUnless(G.NODE, "node is not installed")
class BiasTest(unittest.TestCase):
    def test_the_measure_of_e379(self):
        # One free game per land hex of the community: one city founded there in turn 1, every border by default. The
        # median of an even count is the mean of the two middle totals. The figures, entorno included, are E505's.
        got = run("""
            const res = {};
            for (const reg of ['13', '09', '01', '02']) {
              const pts = [];
              for (const c of d.part.cells) {
                if (d.regionOf(c) !== reg) continue;
                const g = P.newGame(d, 'free');
                P.found(g, c);
                while (!g.over) P.endTurn(g);
                pts.push([P.score(g).total, d.nameOf(c)]);
              }
              pts.sort((a, b) => a[0] - b[0]);
              const n = pts.length;
              res[reg] = { best: pts[n - 1], median: (pts[(n - 1) >> 1][0] + pts[n >> 1][0]) / 2, n };
            }
            out(res);
        """)
        self.assertEqual(got["13"]["best"], [43117, "Madrid"])
        self.assertEqual(got["13"]["median"], 18773)
        self.assertEqual(got["09"]["best"], [51319, "Sabadell"])
        self.assertEqual(got["09"]["median"], 1256)
        self.assertEqual(got["01"]["best"], [11500, "Sevilla"])
        self.assertEqual((got["01"]["n"], got["01"]["median"]), (1010, 1235.5))  # the two middle ones: 1,230 and 1,241
        self.assertEqual(got["02"]["best"], [5216, "Zaragoza"])
        self.assertEqual(got["02"]["median"], 230)


@unittest.skipUnless(G.NODE, "node is not installed")
class SavedTest(unittest.TestCase):
    """What the panel does with saved games and passed ones, decided in the model (partida.js) so it can run here."""

    def test_a_finished_free_game_makes_way_for_a_new_one(self):
        got = run("""
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            while (!f.over) P.endTurn(f);
            const entry = { code: P.encode(f), ended: f.turn };
            const back = P.resumeGame(d, entry, 'free', 9).game;   // the saved, finished free game comes back as it was
            const next = P.freeGame(d, back);                      // «Jugar una partida libre» after it: a new one
            const saved = { code: P.encode(next), ended: next.turn };
            const again = P.resumeGame(d, saved, 'free', 9).game;  // and that is what is kept
            const going = P.newGame(d, 'free');
            P.found(going, inAragon('Teruel'));
            out({ back: [back.over, back.cities.length], next: [next.turn, next.cities.length, next.over],
                  again: [again.turn, again.cities.length, again.over], keeps: P.freeGame(d, going) === going });
        """)
        self.assertEqual(got["back"], [True, 1])
        self.assertEqual(got["next"], [0, 0, False])
        self.assertEqual(got["again"], [0, 0, False])
        self.assertTrue(got["keeps"])  # a free game under way is not thrown away

    def test_a_saved_game_on_other_data_is_kept_with_a_warning(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.endTurn(g);
            const code = P.encode(g).replace(d.id, 'zzzzzz');
            const kept = P.resumeGame(d, { code, ended: 1, day: ARAGON_DAY }, 'daily', ARAGON_DAY);
            const otherDay = P.resumeGame(d, { code, ended: 1, day: ARAGON_DAY }, 'daily', ARAGON_DAY + 1);
            const broken = P.resumeGame(d, { code: 'hola', ended: 0, day: ARAGON_DAY }, 'daily', ARAGON_DAY);
            out({ kept: [kept.warning, kept.game.turn, kept.game.cities.length], other: [otherDay.warning, otherDay.game.turn, otherDay.game.day],
                  broken: [broken.warning, broken.game.cities.length] });
        """)
        self.assertEqual(got["kept"], ["data", 1, 1])
        self.assertEqual(got["other"], [None, 0, 4])
        self.assertEqual(got["broken"], [None, 0])

    def test_a_saved_game_of_the_old_rules_comes_back_with_a_notice(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.endTurn(g);
            const code = P.encode(g).replace(/^P2/, 'P1');
            const r = P.resumeGame(d, { code, ended: 1, day: ARAGON_DAY }, 'daily', ARAGON_DAY);
            out([r.warning, r.game.turn, r.game.cities.length, P.encode(r.game).slice(0, 2)]);
        """)
        self.assertEqual(got, ["rules", 1, 1, "P2"])

    def test_a_passed_game_shows_only_beside_the_same_day(self):
        got = run("""
            const over = (mode, day) => ({ ...P.newGame(d, mode, day), over: true });
            const theirs = { game: over('daily', 6) };
            out([P.rivalShown(over('daily', 6), theirs), P.rivalShown(over('daily', 7), theirs), P.rivalShown(over('free'), theirs),
                 P.rivalShown(P.newGame(d, 'daily', 6), theirs), P.rivalShown(theirs.game, theirs), P.rivalShown(over('daily', 6), null),
                 P.rivalShown(over('daily', 6), { game: over('free') })]);
        """)
        self.assertEqual(got, [True, False, False, False, False, False, False])


@unittest.skipUnless(G.NODE, "node is not installed")
class CodeTest(unittest.TestCase):
    def test_round_trip_and_replay(self):
        got = run("""
            const g = scripted(), code = P.encode(g), r = P.decode(d, code);
            // A game with picks, in the free mode.
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            P.pick(f, 0, P.frontier(f, 0).at(-1));
            P.endTurn(f);
            P.found(f, d.part.cells.find((c) => d.nameOf(c) === 'Cuenca'));
            P.pick(f, 1, P.frontier(f, 1)[0]);
            while (!f.over) P.endTurn(f);
            const fc = P.encode(f), fr = P.decode(d, fc);
            // A game not over: its turns so far, played again up to where it stopped.
            const h = P.newGame(d, 'free');
            P.found(h, inAragon('Teruel'));
            P.endTurn(h);
            P.endTurn(h);
            const hc = P.encode(h), hr = P.decode(d, hc, { ended: h.turn });
            out({ code, again: P.encode(r.game), warning: r.warning, same: P.score(r.game).total === P.score(g).total,
                  fc, fagain: P.encode(fr.game), fsame: P.score(fr.game).total === P.score(f).total,
                  hc, hagain: P.encode(hr.game), hturn: hr.game.turn, hover: hr.game.over,
                  digits: P.cellCode(w.grid.size - 1).length, max: 36 ** 3 > w.grid.size });
        """)
        self.assertEqual(got["again"], got["code"])
        self.assertIsNone(got["warning"])
        self.assertTrue(got["same"])
        self.assertRegex(got["code"], r"^P2-[0-9a-z]{6}-d3-f[0-9a-z]{3}\.f[0-9a-z]{3}\.f[0-9a-z]{3}$")  # empty turns trimmed
        self.assertEqual(got["fagain"], got["fc"])
        self.assertTrue(got["fsame"])
        self.assertRegex(got["fc"], r"-l-f...a...\.f...b...$")
        self.assertEqual(got["hagain"], got["hc"])
        self.assertEqual((got["hturn"], got["hover"]), (2, False))
        self.assertEqual(got["digits"], 3)
        self.assertTrue(got["max"])

    def test_explorations_travel_in_the_code(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.explore(g, inAragon('Teruel'));
            P.endTurn(g);
            P.found(g, inAragon('Teruel'));
            P.endTurn(g);
            P.explore(g, P.reach(g)[0]);
            while (!g.over) P.endTurn(g);
            const code = P.encode(g), r = P.decode(d, code);
            // A code of the first version, written as it was: scripted() under P1 replays to the same score.
            const old = scripted(), p1 = P.encode(old).replace(/^P2-/, 'P1-'), r1 = P.decode(d, p1);
            out({ code, again: P.encode(r.game), same: P.score(r.game).total === P.score(g).total,
                  seen: [...r.game.seen].sort().join() === [...g.seen].sort().join(),
                  share: P.shareText(g, P.score(g), 'u').split('\\n')[0], p1Error: r1.error || null,
                  p1Same: P.score(r1.game).total === P.score(old).total, p1Share: P.shareText(old, P.score(old), 'u').split('\\n')[0] });
        """)
        self.assertRegex(got["code"], r"^P2-[0-9a-z]{6}-d3-x[0-9a-z]{3}\.f[0-9a-z]{3}\.x[0-9a-z]{3}$")
        self.assertEqual(got["again"], got["code"])
        self.assertTrue(got["same"] and got["seen"])
        self.assertIsNone(got["p1Error"])
        self.assertTrue(got["p1Same"])
        self.assertEqual(got["share"], "Tres ciudades n.º 3 · con 2 exploraciones")
        self.assertEqual(got["p1Share"], "Tres ciudades n.º 3")

    def test_a_game_saved_after_an_exploration_restores_mid_turn(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.endTurn(g);
            P.explore(g, P.reach(g)[0]);
            const r = P.decode(d, P.encode(g), { ended: g.turn }).game;
            out({ turn: r.turn, seen: [...r.seen].sort().join() === [...g.seen].sort().join(),
                  explored: P.exploredThisTurn(r), err: P.scoutTurnError(r) });
        """)
        self.assertEqual(got, {"turn": 1, "seen": True, "explored": True, "err": "explored"})

    def test_an_old_code_is_played_again_under_todays_rules(self):
        # A131, A205: P1 had no entorno; its moves are the same, so the game comes back with today's score and a notice.
        got = run("""
            const g = scripted(), code = P.encode(g), old = code.replace(/^P2/, 'P1');
            const r = P.decode(d, old), other = P.decode(d, old.replace(d.id, 'zzzzzz'));
            out({ legacy: P.LEGACY, warning: r.warning, same: P.score(r.game).total === P.score(g).total, again: P.encode(r.game) === code,
                  other: other.warning });
        """)
        self.assertEqual(got, {"legacy": ["P1"], "warning": "rules", "same": True, "again": True, "other": "rules"})

    def test_rejections(self):
        got = run("""
            const g = scripted(), code = P.encode(g), id = d.id;
            const sea = w.raw.owner.findIndex((o) => o < 0);
            const madrid = d.part.cells.find((c) => d.nameOf(c) === 'Madrid');
            const z = inAragon('Zaragoza');
            const c3 = P.cellCode;
            const front = (() => { const x = P.newGame(d, 'free'); P.found(x, z); return P.frontier(x, 0); })();
            const far = d.part.cells.find((c) => !front.includes(c) && d.nameOf(c) === 'Cuenca');
            const tries = {
              notLand: `P2-${id}-l-f${c3(sea)}`,
              outside: `P2-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
              offFrontier: `P2-${id}-l-f${c3(z)}a${c3(far)}`,
              fourth: `P2-${id}-l-f${c3(z)}.f${c3(inAragon('Jaca'))}.f${c3(inAragon('Teruel'))}.f${c3(madrid)}`,
              tooMany: `P2-${id}-l-` + Array(11).fill('').join('.'),
              junk: 'hola',
              broken: `P1-${id}-l-f12`,
              version: code.replace(/^P2/, 'P3'),
              p1Explore: `P1-${id}-d${ARAGON_DAY}-x${c3(z)}`,
              exploreAndFound: `P2-${id}-d${ARAGON_DAY}-x${c3(z)}f${c3(z)}`,
              foundAndExplore: `P2-${id}-d${ARAGON_DAY}-f${c3(z)}x${c3(far)}`,
              twoExplores: `P2-${id}-d${ARAGON_DAY}-x${c3(z)}x${c3(inAragon('Teruel'))}`,
              exploreFar: `P2-${id}-l-f${c3(z)}.x${c3(far)}`,
              oldIllegal: `P1-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
            };
            const res = Object.fromEntries(Object.entries(tries).map(([k, c]) => [k, P.decode(d, c).error || null]));
            const other = P.decode(d, code.replace(id, 'zzzzzz'));
            out({ res, otherWarning: other.warning, otherScore: P.score(other.game).total === P.score(g).total });
        """)
        self.assertEqual(got["res"], {"notLand": "illegal", "outside": "illegal", "offFrontier": "illegal",
                                      "fourth": "illegal", "tooMany": "format", "junk": "format", "broken": "format",
                                      "version": "version", "p1Explore": "format", "exploreAndFound": "illegal",
                                      "foundAndExplore": "illegal", "twoExplores": "illegal", "exploreFar": "illegal",
                                      "oldIllegal": "illegal"})
        self.assertEqual(got["otherWarning"], "data")
        self.assertTrue(got["otherScore"])  # the score is this data's


@unittest.skipUnless(G.NODE, "node is not installed")
class AdvisorTest(unittest.TestCase):
    def test_lines_by_place(self):
        got = run("""
            const land = load('consejeros_land').lines;
            const vall = land.find((l) => l.id === 'antonio-machado-1'); // Valladolid, a province line
            const spain = land.filter((l) => l.level === 'spain').map((l) => l.id);
            const state = vall.place.states[0];
            const cells = new Set([vall.place.cell + 1]);
            const know = load('consejeros_knowledge').lines;
            const site = know.find((l) => l.level === 'site' && l.place?.cell != null);
            const prov = know.find((l) => l.level === 'province');
            const both = P.matchLines(know, new Set([site.place.cell]), prov.place.states[0]).map((l) => l.id);
            out({ inside: P.matchLines(land, cells, state).map((l) => l.id), elsewhere: P.matchLines(land, new Set([1]), -1).map((l) => l.id),
                  spain, both, site: site.id, prov: prov.id });
        """)
        self.assertEqual(got["inside"], ["antonio-machado-1"])
        self.assertEqual(got["elsewhere"], [])
        self.assertEqual(got["both"][:2], [got["site"], got["prov"]])  # a site line before a province line
        for s in got["spain"]:
            self.assertNotIn(s, got["both"] + got["inside"])


@unittest.skipUnless(G.NODE, "node is not installed")
class CopyTest(unittest.TestCase):
    def test_every_sentence_carries_one_rounded_figure(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), s = P.score(g);
                const exact = g.cities.map((c) => P.territoryYields(d, c.cells, 2025).people);
                const f = P.newGame(d, 'free');
                P.found(f, inAragon('Jaca'));
                const border = P.frontier(f, 0);
                // A site the explorer saw before the first city, and a game with scouts in its log.
                const k = P.newGame(d, 'daily', ARAGON_DAY), te = inAragon('Teruel');
                P.explore(k, te);
                const x = P.newGame(d, 'daily', ARAGON_DAY);
                P.explore(x, inAragon('Zaragoza'));
                P.endTurn(x);
                P.found(x, inAragon('Zaragoza'));
                P.endTurn(x);
                const scoutAt = P.reach(x)[0];
                const explorePreview = P.exploreSentence(x, scoutAt, LANG);
                P.explore(x, scoutAt);
                while (!x.over) P.endTurn(x);
                const known = P.previewSentence(k, te, LANG);
                // Entorno sentences: Zaragoza's border (on the Ebro), the ring of a site by the sea, a held wonder's neighbours.
                const z = P.newGame(d, 'free');
                P.found(z, inAragon('Zaragoza'));
                const zb = P.frontier(z, 0);
                const coast = d.part.cells.find((c) => d.coastAt(c) && !z.held.has(c));
                const entorno = [...zb.map((c) => P.entornoSentence(z, [c], LANG)), P.entornoSentence(z, P.ring(z, coast), LANG),
                                 ...border.map((c) => P.entornoSentence(f, [c], LANG))];
                out({ prose: [...P.prose(g, LANG), ...P.prose(g, LANG, true), P.previewSentence(f, inAragon('Teruel'), LANG),
                              known, explorePreview, ...P.prose(x, LANG), P.exploreSentence(P.newGame(d, 'free'), te, LANG),
                              P.verdict(P.newGame(d, 'free')), P.verdict(P.newGame(d, 'free'), true),
                              ...border.map((c) => P.growthSentence(f, c, LANG)), ...zb.map((c) => P.growthSentence(z, c, LANG)),
                              ...entorno.filter(Boolean)],
                      entorno: entorno.filter(Boolean).length,
                      exact, share: P.shareText(g, s, 'https://x/#juego=partida'), knownIsPeople: known !== t('game.pt.s.unknownSite'),
                      scouts: P.prose(x, LANG).filter((s) => s === P.logLine(x, x.log.find((e) => e.scout))).length,
                      xshare: P.shareText(x, P.score(x), 'https://x/#juego=partida') });
            """, lang)
            self.assertGreater(len(got["prose"]), 30)
            self.assertGreater(got["entorno"], 6)
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            for n in got["exact"]:  # the exact residents only in the fold
                written = f"{n:,}".replace(",", "." if lang == "es" else ",")
                self.assertFalse(any(written in t for t in got["prose"]), written)
            # The share text names no place (E246).
            self.assertNotRegex(got["share"], r"Zaragoza|Jaca|Alcañiz|Arag")
            self.assertNotRegex(got["xshare"], r"Zaragoza|Teruel|Arag")
            self.assertTrue(got["knownIsPeople"])  # once the explorer saw it, the site says its residents
            self.assertGreaterEqual(got["scouts"], 1)  # the scouts' log lines go through prose()

    def test_the_panel_reads_the_cached_reach(self):
        # A200: the reach is worked out when the game changes, never on a hover; the turn bar hides the explorer when
        # nothing is left to learn within reach, and a spent turn offers no border pick.
        src = (GAME / "partidaPanel.js").read_text()
        hint = src[src.index("function clickHint"):src.index("async function advise")]
        self.assertNotIn("P.exploreError", hint)
        self.assertNotIn("P.reach(", hint)
        self.assertIn("reachable().has(cell)", hint)
        self.assertIn('P.exploredThisTurn(g) ? "" : t("game.pt.tip.pick"', hint)
        self.assertEqual(src.count("P.reach("), 1)  # only in reachable()
        self.assertIn("P.scoutTurnError(g) || !reachable().size", src)
        self.assertIn("P.seenBeyond(g, selected)", src)
        self.assertRegex(src, r"function enter\(into = el\) \{\n    el = into;\n    moved\+\+;")

    def test_the_strings_only_the_panel_puts_together(self):
        # The rule paragraph, the exact-figures row, the chip tag, the neighbours' reason and every notice decode can
        # give: no placeholder left over and no key shown raw, in both languages.
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), c = g.cities[2];
                out({ rule: t('game.pt.rule.entorno', P.entornoRuleVars(d, LANG)),
                      exact: t('game.pt.exact.entorno', P.entornoCounts(d, g.held, c.cells)),
                      tag: t('game.pt.entorno.tag'), legend: t('game.pt.legend'),
                      spill: [1, 3].map((n) => t('game.pt.entorno.spill', { name: 'X', n })),
                      codes: ['data', 'rules', 'format', 'version', 'illegal'].map((k) => [k, t(`game.pt.code.${k}`)]) });
            """, lang)
            rule = got["rule"]
            for part in ("10 %", "30 %", "12 km", "Ebro", "Tajo", "Garona", "Miño"):
                self.assertIn(part, rule, (lang, rule))
            for text in (rule, got["exact"], got["tag"], got["legend"], *got["spill"]):
                self.assertNotIn("{", text, (lang, text))
                self.assertFalse(text.startswith("game."), (lang, text))
            for key, text in got["codes"]:
                self.assertNotEqual(text, f"game.pt.code.{key}", lang)
            self.assertNotIn("«", rule if lang == "en" else "")  # English quotes in the English UI

    def test_the_panel_writes_its_sentences_through_the_model(self):
        src = (GAME / "partidaPanel.js").read_text()
        for fn in ("P.citySentences", "P.logLine", "P.verdict", "P.previewSentence", "P.growthSentence", "P.exploreSentence",
                   "P.terrainOf", "P.entornoSentence"):
            self.assertIn(fn, src)
        self.assertNotIn("game.pt.s.", src)  # every sentence key is the model's


@unittest.skipUnless(G.NODE, "node is not installed")
class ResourcesTest(unittest.TestCase):
    def test_fiestas_by_name_alone(self):
        got = run("""
            const l = d.lens('fiestas'), withFiesta = d.part.cells.filter((c) => l.labels?.[c]?.length);
            const r = P.resourcesIn(d, withFiesta.slice(0, 200));
            out({ n: r.fiestas.n, names: r.fiestas.names, raw: l.names.filter((x) => /\\)$/.test(x)).length });
        """)
        self.assertGreater(got["raw"], 1000)  # the lens's names carry their declaration in brackets
        self.assertGreater(got["n"], 20)
        for name in got["names"]:  # «Semana Santa (Autonómica · …)» → «Semana Santa»; a bracket of the name stays
            self.assertNotRegex(name, r"\((Autonómica|Nacional|Internacional)[^()]*\)$", name)


class RenderingTest(unittest.TestCase):
    def test_no_static_layer_and_no_invalidate(self):
        for f in GAME.glob("partida*.js"):
            src = f.read_text()
            self.assertNotIn("invalidate", src, f.name)
            self.assertNotIn("registerStaticLayer", src, f.name)

    def test_the_tab_comes_only_with_its_data_file(self):
        src = (GAME / "index.js").read_text()
        self.assertIn('const partidaOn = !!country().data?.includes(PARTIDA);', src)
        self.assertIn('...(partidaOn ? [PARTIDA] : [])', src)
        self.assertFalse((ROOT / "web" / "data" / "partida.json").exists())  # the US has no such file



@unittest.skipUnless(G.NODE, "node is not installed")
class LensIdsTest(unittest.TestCase):
    def test_every_lens_the_game_reads_is_in_lens_ids(self):
        got = run("""
// A lens map that records the ids asked for: what the module reads must be in its LENS_IDS, or a lens that keeps its
// values in a file of its own (DECISIONS A178) would reach it without them.
const asked = new Set();
const recording = { get: (id) => (asked.add(id), lenses.get(id)), has: (id) => lenses.has(id) };

            const rd = P.partidaData({ w, part, people: hab.people, lenses: recording, wonders: load('wonders').wonders,
                                       resources: load('resources'), states: load('states'), nation });
            const cells = rd.part.cells.filter((_, k) => k % 5 === 0);
            P.resourcesIn(rd, cells);
            cells.forEach((c) => { rd.patrimonio(c); P.reason(rd, c, 2016); });
            out({ asked: [...asked].sort(), ids: [...P.LENS_IDS] });
        """)
        self.assertGreater(len(got["asked"]), 4)
        self.assertEqual(sorted(set(got["asked"]) - set(got["ids"])), [])


if __name__ == "__main__":
    unittest.main()
