"""«Tres ciudades» (web/js/ext/game/partida.js; DECISIONS A130-A134, A200, E373-E382, E500-E502): the yields of two hexes
worked by hand from INE's rows, the ‱ over all of Spain, the daily community, growth, the score, what the player
knows and the explorer, the game code, the advisors' lines and the copy rules of every sentence. Run with node on sites/es/data; skipped without it."""

import json
import re
import unittest

from pipeline.build import game_copy as copy, node_site
from pipeline.core.paths import ROOT
from tests import test_game_js as G

GAME = ROOT / "web" / "js" / "ext" / "game"

# Spain's data and the game's view of it (node_site.PARTIDA: P, d), with a scripted game.
PRELUDE = node_site.PARTIDA + """
const inAragon = (n) => d.part.cells.find((c) => d.nameOf(c) === n && d.regionOf(c) === '02');
const ARAGON_DAY = 3; // dailyRegion(3) is Aragón (see DailyTest)
const { t } = await import('./web/js/i18n.js');
const O = await import('./web/js/ext/game/oficios.js');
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

    def test_cities_on_hexes_of_one_name_take_an_ordinal(self):
        # The free game founds three cities on hexes named Zaragoza (the municipality reaches far from the city):
        # the log, the advisors' lines and the share card name them by name alone, so each one is told apart.
        got = run("""
            const g = P.newGame(d, 'free');
            for (const c of d.part.cells.filter((c) => d.cityNameOf(c) === 'Zaragoza')) {
              if (g.cities.length < P.CITIES && !P.foundError(g, c)) P.found(g, c);
            }
            out(g.cities.map((c) => c.name));
        """)
        self.assertEqual(got, ["Zaragoza", "Zaragoza II", "Zaragoza III"])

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
        # most points every turn, entorno and oficios included (what the map's labels show).
        # The explorer lines (E501): a scout uses up the turn, so its picks go and the cities grow by default; the
        # lookahead picks the border hex whose points plus those of the best hex it opens (one not on the frontier yet)
        # are the most, knowing every hex. The figures are E661's (before the oficios, E501's and E505's).
        got = run("""
            const sites = [inAragon('Zaragoza'), inAragon('Huesca'), inAragon('Teruel')];
            const best = (g, cells, k) => cells.reduce((a, c) => (P.hexGain(g, c, k) > P.hexGain(g, a, k) ? c : a));
            function ahead(g, k) {
              const f = P.frontier(g, k).filter((c) => !g.picks.includes(c)), now = new Set(f);
              let top = -1, val = -Infinity;
              for (const c of f) {
                const own = P.hexGain(g, c, k);
                g.held.set(c, k);
                g.cities[k].cells.push(c);
                const opens = P.frontier(g, k).filter((x) => !now.has(x) && !g.picks.includes(x));
                const v = own + (opens.length ? P.hexGain(g, best(g, opens, k), k) : 0);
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
                    if (f.length) P.pick(g, k, how === 'greedy' ? best(g, f, k) : ahead(g, k));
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
        self.assertEqual(got, {"first": 4631, "staggered": 4078, "late": got["late"], "alone": 3577, "greedy": 6981,
                               "scoutFirst": 4038, "scoutFirstGreedy": 6039, "scout2": 6949, "scout5": 6736,
                               "ahead": got["ahead"]})
        self.assertLess(got["late"], got["first"])
        self.assertEqual(got["ahead"], 7518)  # one lookahead strategy, measured (E501, E661): not a bound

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
            // The oficios by hand (E659): a trade above Spain's share of stated workers adds 10 % of its yield's ‱.
            const of = d.part.oficios, stated = (cells) => O.GROUPS.reduce((a, gr) => a + cells.reduce((b, c) => b + d.oficiosOf(gr, c), 0), 0);
            const zs = stated(z.cells), es = stated(d.part.cells);
            const trades = Object.entries({ tec: 'science', art: 'production', campo: 'food' }).filter(([gr]) =>
              z.cells.reduce((a, c) => a + d.oficiosOf(gr, c), 0) / zs > of[gr].reduce((a, v) => a + v, 0) / es);
            const last = P.YIELDS.reduce((a, k) => a + 1e4 * y[k] / nation[k], 0) + 1e4 * y.people / d.spainPop(2025)
              + P.entornoPoints(d, g.held, z.cells) + trades.reduce((a, [, k]) => a + 0.1 * 1e4 * y[k] / nation[k], 0);
            out({ total: s.total, byHand, turns: g.points.length, last, lastModel: P.turnPoints(g.points[9][2]),
                  first: g.points[0].length, parts: s.parts, cities: s.cities.map((c) => c.total) });
        """)
        self.assertEqual(got["turns"], 10)
        self.assertEqual(got["total"], round(got["byHand"]))
        self.assertAlmostEqual(got["last"], got["lastModel"], places=6)
        self.assertEqual(got["first"], 1)  # only Alcañiz scored in 2016
        self.assertAlmostEqual(sum(got["parts"].values()), sum(got["cities"]), places=6)
        self.assertEqual(set(got["parts"]), {"food", "production", "science", "culture", "people", "entorno", "oficios"})
        self.assertGreater(got["parts"]["entorno"], 0)  # Zaragoza is on the Ebro
        self.assertGreater(got["parts"]["oficios"], 0)  # and a larger share of professionals and technicians than Spain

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
                const gain = P.hexGain(g, c, k);
                worst = Math.max(worst, Math.abs(after - before - gain));
                // The preview: the hex's chips plus its Entorno and Oficios chips (entornoGain, oficiosGain) are what
                // the score gains.
                preview = Math.max(preview, Math.abs(after - before - P.hexPoints(d, c, year) - P.entornoGain(g, [c]) - P.oficiosGain(g, k, [c])));
                n++;
                if (d.wondersAt.has(c)) wonders++;
                if (gain - P.oficiosGain(g, k, [c]) > P.hexPoints(d, c, year) + P.entornoPoints(d, held, [c]) + 1e-9) {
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
              // The new city's chips, its Entorno chip and its Oficios chip (a whole city's, E659).
              const shown = P.turnPoints(P.turnParts(d, cells, year)) + P.entornoGain(g, cells) + O.oficiosPoints(d, cells);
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
                  gain: P.hexGain(g, W, 0) - P.oficiosGain(g, 0, [W]), own: P.hexPoints(d, W, year) + P.entornoPoints(d, more, [W]),
                  chips: P.hexPoints(d, W, year) + P.entornoGain(g, [W]), reasons: P.entornoReasons(g, [W]),
                  sentence: P.entornoSentence(g, [W], LANG), grow: P.growthSentence(g, W, LANG, 0) });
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
        self.check(re.search(r"export const ENTORNO_PCT = (\d+);", (GAME / "partida.js").read_text()).group(1),
                   ("natural_earth_es", "siane"))

    def test_the_sources_page_gives_the_oficios_percentage_of_the_game(self):
        self.check(re.search(r"export const OFICIOS_PCT = (\d+);", (GAME / "oficios.js").read_text()).group(1),
                   ("ine_censo_ocupaciones",))

    def check(self, pct, sids):
        es = json.loads((ROOT / "sites" / "es" / "data" / "sources.json").read_text())
        en = json.loads((ROOT / "sites" / "es" / "data" / "sources.en.json").read_text())
        for sid in sids:
            k = next(i for i, x in enumerate(es) if x["id"] == sid)
            # The English overlay gives a list as {index: text} (web/js/app/data.js overlay).
            for lang, used in (("es", es[k]["used_for"]), ("en", list(en[str(k)]["used_for"].values()))):
                line = [u for u in used if "«Tres ciudades»" in u or "«Three cities»" in u]
                self.assertEqual(len(line), 1, (sid, lang, used))
                self.assertIn(f"+{pct} %", line[0], (sid, lang))


@unittest.skipUnless(G.NODE, "node is not installed")
class OficiosTest(unittest.TestCase):
    """The oficios (E659, E660): a trade above Spain's share of stated workers adds OFICIOS_PCT % of its yield."""

    def test_the_rule_on_three_made_up_hexes(self):
        # Spain is the three hexes: 30 tec, 20 art, 10 campo, 20 serv, 20 otros of 100 stated. A city of hex 0 has 50 %
        # tec (above), 20 % art (equal: no bonus) and 0 % campo (below).
        got = run("""
            const of = { tec: [10, 10, 10], art: [4, 8, 8], campo: [0, 5, 5], serv: [3, 7, 10], otros: [3, 10, 7], modelled: [0, 2, 0] };
            const yields = { food: [100, 0, 0], production: [200, 0, 0], science: [50, 0, 0] };
            const dd = { part: { cells: [0, 1, 2], oficios: of }, nation: { food: 1000, production: 1000, science: 1000 },
                         oficiosOf: (g, c) => of[g][c], oficiosModelledOf: (c) => of.modelled[c], yieldOf: (k, c) => yields[k]?.[c] ?? 0 };
            out({ mix: O.cityMix(dd, [0]), bonuses: O.oficiosBonuses(dd, [0]), pts: O.oficiosPoints(dd, [0]),
                  all: O.oficiosBonuses(dd, [0, 1, 2]), none: O.oficiosBonuses({ ...dd, part: { cells: [0] } }, [0]),
                  empty: O.oficiosPoints(dd, []), noFile: O.oficiosBonuses({ ...dd, part: { cells: [0, 1, 2] } }, [0]) });
        """)
        self.assertEqual(got["mix"], {"tec": 10, "art": 4, "campo": 0, "serv": 3, "otros": 3, "stated": 20, "modelled": 0})
        self.assertEqual(got["bonuses"], ["tec"])
        self.assertAlmostEqual(got["pts"], 0.1 * 1e4 * 50 / 1000)  # 10 % of 500 ‱ of Science
        self.assertEqual(got["all"], [])  # Spain is never above itself
        self.assertEqual(got["none"], [])  # a city that is all of Spain
        self.assertEqual(got["empty"], 0)
        self.assertEqual(got["noFile"], [])  # a partida.json without trades scores none

    def test_aragon(self):
        # Zaragoza founded alone: 33 % professionals and technicians against Spain's 30.9 % (INE census 2024), so its
        # Science takes the bonus; its craft workers are a hair above Spain too. Huesca, its farmland.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.found(g, inAragon('Huesca'));
            P.found(g, inAragon('Teruel'));
            const es = O.spainShares(d);
            out({ spain: Object.fromEntries(O.GROUPS.map((x) => [x, Math.round(1000 * O.shareOf(es, x)) / 10])), stated: es.stated,
                  cities: g.cities.map((c) => [c.name, O.oficiosBonuses(d, c.cells)]) });
        """)
        self.assertEqual(got["stated"], 20373148 - 1032876)
        self.assertEqual(got["spain"], {"tec": 30.9, "art": 17.1, "campo": 2.1, "serv": 23.1, "otros": 26.8})
        self.assertIn("tec", dict(got["cities"])["Zaragoza"])

    def test_a_border_hex_can_drop_a_trade_and_says_so(self):
        # Every free game with one city in Aragón: some border hex takes the city below Spain in a trade, its gain shows
        # the loss and the preview says so without a figure.
        got = run("""
            let lose = null, gain = null;
            for (const c of d.part.cells) {
              if (d.regionOf(c) !== '02' || (lose && gain)) continue;
              const g = P.newGame(d, 'free');
              P.found(g, c);
              for (const x of P.frontier(g, 0)) {
                const was = O.oficiosBonuses(d, g.cities[0].cells), now = O.oficiosBonuses(d, [...g.cities[0].cells, x]);
                const s = O.flipSentences(d, g.cities[0].cells, x);
                if (!lose && was.some((tr) => !now.includes(tr))) lose = { gain: P.oficiosGain(g, 0, [x]), s };
                if (!gain && now.some((tr) => !was.includes(tr))) gain = { gain: P.oficiosGain(g, 0, [x]), s };
              }
            }
            out({ lose, gain });
        """)
        self.assertLess(got["lose"]["gain"], 0)
        self.assertGreater(got["gain"]["gain"], 0)
        self.assertTrue(got["lose"]["s"][0].startswith("Con este hexágono, la proporción de "), got["lose"])
        self.assertIn(" de tu ciudad bajaría de la de España", got["lose"]["s"][0])
        self.assertIn(" de tu ciudad pasaría de la de España", got["gain"]["s"][0])

    def test_a_border_hex_that_drops_a_trade_takes_points_off(self):
        # Pradell de la Teixeta (Tarragona) founded alone is above Spain in professionals and technicians; Margalef, on
        # its border, takes it below and loses more than the hex brings: the label and the sentence say it subtracts,
        # with the minus sign the Oficios chip writes. The flip line gives the city's share with the hex and Spain's.
        for lang in ("es", "en"):
            got = run("""
                const site = d.part.cells.find((c) => d.nameOf(c) === 'Pradell de la Teixeta');
                const g = P.newGame(d, 'free');
                P.found(g, site);
                const own = g.cities[0].cells, m = P.frontier(g, 0).find((x) => d.nameOf(x) === 'Margalef');
                out({ gain: P.hexGain(g, m, 0), label: P.myriadText(P.hexGain(g, m, 0), LANG), sentence: P.growthSentence(g, m, LANG, 0),
                      was: O.oficiosBonuses(d, own), now: O.oficiosBonuses(d, [...own, m]), shares: O.flipShares(d, own, m, LANG),
                      apart: [O.digitsApart(0.3086, 0.3088), O.digitsApart(0.173, 0.171), O.digitsApart(0.2, 0.2)],
                      tiny: P.myriadText(-0.04, LANG), big: P.myriadText(-12.4, LANG), plain: P.myriadText(3.25, LANG) });
            """, lang)
            self.assertLess(got["gain"], 0)
            self.assertIn("tec", got["was"])
            self.assertNotIn("tec", got["now"])
            self.assertEqual(got["label"], {"es": "\u22120,3", "en": "\u22120.3"}[lang])
            self.assertEqual(got["sentence"], {"es": "Restaría menos de un punto por turno.",
                                               "en": "It would take less than one point off every turn."}[lang])
            self.assertEqual(len(got["shares"]), 1)
            # The city falls to 30.85 % against Spain's 30.86 %: one decimal would show both as 30.9, so two.
            self.assertEqual(got["shares"][0], {"es": "Profesionales y técnicos: 30,85 % con este hexágono; en España, 30,86 %.",
                                                "en": "Professionals and technicians: 30.85% with this hex; in Spain, 30.86%."}[lang])
            self.assertEqual(got["apart"], [2, 1, 3])
            self.assertEqual((got["tiny"], got["big"], got["plain"]), {"es": ("0,0", "\u221212", "3,3"), "en": ("0.0", "\u221212", "3.3")}[lang])

    def test_an_estimated_mix_says_so(self):
        # Buendía (16041, Cuenca) has fewer than 500 residents: INE gives no trades for it, and its mix is Cuenca's
        # remainder (E660), all of it estimated. Its sentence says so; Zaragoza's, all of it from INE, does not.
        for lang in ("es", "en"):
            got = run("""
                out({ mix: O.cityMix(d, [9500]), name: d.nameOf(9500), most: O.mostlyModelled(O.cityMix(d, [9500])),
                      sentence: O.mixSentence(d, [9500], LANG), est: t('game.pt.oficios.mixEst'),
                      zaragoza: O.mixSentence(d, [inAragon('Zaragoza')], LANG) });
            """, lang)
            self.assertEqual(got["name"], "Buendía")
            self.assertEqual(got["mix"]["modelled"], got["mix"]["stated"])
            self.assertTrue(got["most"])
            self.assertTrue(got["sentence"].endswith(" " + got["est"]), got["sentence"])
            self.assertNotIn(got["est"], got["zaragoza"])
            self.assertEqual(copy.web_problems(got["sentence"], lang), [], got["sentence"])

    def test_the_log_and_the_copy(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), sites = d.part.cells.filter((c) => d.regionOf(c) === '02');
                const lines = P.oficiosLog(g), flips = [];
                for (const c of sites.slice(0, 60)) {
                  const f = P.newGame(d, 'free');
                  P.found(f, c);
                  for (const x of P.frontier(f, 0)) flips.push(...O.flipSentences(d, f.cities[0].cells, x));
                }
                const mixes = sites.map((c) => O.mixSentence(d, [c], LANG)).filter(Boolean);
                out({ lines, prose: P.prose(g, LANG), flips: [...new Set(flips)], mixes: [...new Set(mixes)],
                      events: P.oficiosEvents(g), names: g.cities.map((c) => c.name),
                      rule: t('game.pt.rule.oficios', O.oficiosRuleVars(d, LANG)),
                      exact: [t('game.pt.exact.oficios', { share: '1', spain: '2' }), t('game.pt.exact.oficiosAbove', { list: 'x' }),
                              t('game.pt.exact.oficiosSource', { vintage: 'v' }), ...O.GROUPS.map((x) => t(`game.pt.oficio.${x}`)),
                              t('game.pt.part.oficios'), t('game.pt.oficios.bar')] });
            """, lang)
            self.assertTrue(got["lines"], lang)
            for e in got["lines"]:
                self.assertIn(e["text"], got["prose"])  # the log lines go through prose()
            self.assertGreater(len(got["flips"]), 1)
            self.assertGreater(len(got["mixes"]), 3)
            for text in [*got["prose"], *got["flips"], *got["mixes"]]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            first = got["events"][0]  # Alcañiz, founded in turn 1: its first trades come in turn 1
            self.assertEqual((first["turn"], first["on"]), (0, True))
            for part in ("10 %" if lang == "es" else "10%", "30,9" if lang == "es" else "30.9", "17,1" if lang == "es" else "17.1"):
                self.assertIn(part, got["rule"], (lang, got["rule"]))
            for text in (got["rule"], *got["exact"]):
                self.assertNotIn("{", text, (lang, text))
                self.assertFalse(text.startswith("game."), (lang, text))
            self.assertEqual(copy.fold_problems(got["rule"], lang), [], lang)


@unittest.skipUnless(G.NODE, "node is not installed")
class BiasTest(unittest.TestCase):
    def test_the_measure_of_e379(self):
        # One free game per land hex of the community: one city founded there in turn 1, every border by default. The
        # median of an even count is the mean of the two middle totals. The figures, entorno and oficios included, are E661's.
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
        self.assertEqual(got["13"]["best"], [44675, "Madrid"])
        self.assertEqual(got["13"]["median"], 19455)
        self.assertEqual(got["09"]["best"], [52854, "Sabadell"])
        self.assertEqual(got["09"]["median"], 1319)
        self.assertEqual(got["01"]["best"], [11765, "Sevilla"])
        self.assertEqual((got["01"]["n"], got["01"]["median"]), (1010, 1308))
        self.assertEqual(got["02"]["best"], [5447, "Zaragoza"])
        self.assertEqual(got["02"]["median"], 243)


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
            const code = P.encode(g).replace(/^P3/, 'P1');
            const r = P.resumeGame(d, { code, ended: 1, day: ARAGON_DAY }, 'daily', ARAGON_DAY);
            out([r.warning, r.game.turn, r.game.cities.length, P.encode(r.game).slice(0, 2)]);
        """)
        self.assertEqual(got, ["rules", 1, 1, "P3"])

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
        self.assertRegex(got["code"], r"^P3-[0-9a-z]{6}-d3-f[0-9a-z]{3}\.f[0-9a-z]{3}\.f[0-9a-z]{3}$")  # empty turns trimmed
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
            const old = scripted(), p1 = P.encode(old).replace(/^P3-/, 'P1-'), r1 = P.decode(d, p1);
            out({ code, again: P.encode(r.game), same: P.score(r.game).total === P.score(g).total,
                  seen: [...r.game.seen].sort().join() === [...g.seen].sort().join(),
                  share: P.shareText(g, P.score(g), 'u').split('\\n')[0], p1Error: r1.error || null,
                  p1Same: P.score(r1.game).total === P.score(old).total, p1Share: P.shareText(old, P.score(old), 'u').split('\\n')[0] });
        """)
        self.assertRegex(got["code"], r"^P3-[0-9a-z]{6}-d3-x[0-9a-z]{3}\.f[0-9a-z]{3}\.x[0-9a-z]{3}$")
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
        # A131, A205, A351: P1 had no entorno and P2 no oficios; their moves are the same, so the game comes back with
        # today's score and a notice.
        got = run("""
            const g = scripted(), code = P.encode(g);
            const back = (v) => {
              const old = code.replace(/^P3/, v), r = P.decode(d, old), other = P.decode(d, old.replace(d.id, 'zzzzzz'));
              return { warning: r.warning, same: P.score(r.game).total === P.score(g).total, again: P.encode(r.game) === code,
                       other: other.warning };
            };
            out({ legacy: P.LEGACY, p1: back('P1'), p2: back('P2') });
        """)
        want = {"warning": "rules", "same": True, "again": True, "other": "rules"}
        self.assertEqual(got, {"legacy": ["P1", "P2"], "p1": want, "p2": want})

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
              notLand: `P3-${id}-l-f${c3(sea)}`,
              outside: `P3-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
              offFrontier: `P3-${id}-l-f${c3(z)}a${c3(far)}`,
              fourth: `P3-${id}-l-f${c3(z)}.f${c3(inAragon('Jaca'))}.f${c3(inAragon('Teruel'))}.f${c3(madrid)}`,
              tooMany: `P3-${id}-l-` + Array(11).fill('').join('.'),
              junk: 'hola',
              broken: `P1-${id}-l-f12`,
              version: code.replace(/^P3/, 'P4'),
              p1Explore: `P1-${id}-d${ARAGON_DAY}-x${c3(z)}`,
              exploreAndFound: `P3-${id}-d${ARAGON_DAY}-x${c3(z)}f${c3(z)}`,
              foundAndExplore: `P3-${id}-d${ARAGON_DAY}-f${c3(z)}x${c3(far)}`,
              twoExplores: `P3-${id}-d${ARAGON_DAY}-x${c3(z)}x${c3(inAragon('Teruel'))}`,
              exploreFar: `P3-${id}-l-f${c3(z)}.x${c3(far)}`,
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
class EndVoiceTest(unittest.TestCase):
    """The founding comments name each speaker's trait with its label, and one character speaks at the end when more
    than half of the hexes picked by hand was of one kind (caracter.js, E517)."""

    # The dock with the five scoring ministries' files, on the partida tab.
    DOCK = G.GameDockTest.SETUP + """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, site_url: 'x',
          data: ['personajes', 'wonders', 'resources', 'infrastructure', 'partida', 'habitantes',
                 ...['land', 'economy', 'knowledge', 'culture', 'people'].map((k) => 'consejeros_' + k)] } }, null);
        const { t } = await import('./web/js/i18n.js');
        const { esc } = await import('./web/js/format.js');
        const C = await import('./web/js/ext/game/caracter.js');
        const h = harness();
        Object.assign(h.app.data, { nation: load('nation'), resources: load('resources'), sources: load('sources') });
        h.app.emit = () => {}; // a founding reveals its hexes on the page's map
        const gmPanel = () => String(h.dock.querySelector('#gm-panel').innerHTML);
    """

    def test_the_turn_line_separates_the_year_from_the_cities_left(self):
        # «Turno 1 de 10 · 2016 te quedan 3 ciudades» read as one clause; the year and what is left are two.
        for lang, left in (("es", "te quedan 3 ciudades por fundar"), ("en", "3")):
            html = G.run(self.DOCK + """
                h.hashes.juego.set('partida');
                let html = '';
                for (let k = 0; k < 200 && !(html = gmPanel()).includes('pt-turn'); k++) await tick();
                out(html.match(/<div class="pt-turn"><p>(.*?)<\\/p>/s)?.[1].replace(/\\s+/g, ' ') ?? html.slice(0, 300));
            """, lang)
            self.assertRegex(html, r"</b> · \d{4} · <span class=\"muted\">", lang)
            self.assertIn(left, html, lang)

    def test_the_founding_comments_label_the_trait(self):
        for lang in ("es", "en"):
            got = G.run(self.DOCK + """
                mem.set('spainciv.partida', JSON.stringify({ mode: 'free' })); // anywhere in Spain, whatever the day
                h.hashes.juego.set('partida');
                for (let k = 0; k < 200 && !gmPanel().includes('pt-'); k++) await tick();
                const docs = ['land', 'economy', 'knowledge', 'culture', 'people'].map((k) => load('consejeros_' + k));
                h.click(load('consejeros_people').lines.find((l) => l.id === 'rosalia-de-castro-1').place.cell); // a province line
                for (let k = 0; k < 50 && !gmPanel().includes('pt-voices'); k++) await tick();
                const html = gmPanel(), byName = new Map(docs.flatMap((doc) => doc.characters.map((c) => [c.name, c])));
                const shown = [...html.matchAll(/<div class="pt-voice"><p><b>([^<]*)<\\/b> <span class="muted">([^<]*)<\\/span>/g)]
                  .map((m) => [m[1], m[2]]);
                out(shown.map(([name, tag]) => {
                  const c = [...byName.values()].find((x) => esc(x.name) === name);
                  return tag.endsWith(' · ' + esc(t('adv.voice.traitTag', { word: c.trait.word })));
                }));
            """, lang)
            self.assertTrue(got, lang)  # a city founded with comments
            self.assertTrue(all(got), (lang, got))

    def test_the_default_growth_says_nothing_and_the_picks_speak(self):
        got = run("""
            const C = await import('./web/js/ext/game/caracter.js');
            const docs = ['land', 'economy', 'knowledge', 'culture', 'people'].map((k) => load('consejeros_' + k));
            // A free game whose city picks, every turn, the frontier hex with residents and without heritage, if any.
            const f = P.newGame(d, 'free');
            P.found(f, inAragon('Teruel'));
            while (!f.over) {
              const year = P.yearOf(f.turn);
              const c = P.frontier(f, 0).find((x) => P.reason(d, x, year).kind === 'people');
              if (c != null) P.pick(f, 0, c);
              P.endTurn(f);
            }
            const picks = f.log.filter((e) => e.picked).length;
            const style = C.growthStyle(f), sp = C.endSpeaker(style, docs, P.encode(f));
            out({ scripted: C.growthStyle(scripted()), picks, style, who: sp && [sp.key, sp.character.id, sp.character.trait.id],
                  code: P.encode(f) });
        """)
        self.assertIsNone(got["scripted"])  # every border by default: the player picked nothing
        self.assertGreaterEqual(got["picks"], 3)
        self.assertEqual(got["style"], "sociable")
        self.assertEqual(got["who"][2], "sociable")
        for lang in ("es", "en"):
            html = G.run(self.DOCK + """
                h.hashes.partida.set(CODE); // a shared free game, shown as it ended
                h.hashes.juego.set('partida');
                const who = load('consejeros_' + WHO[0]).characters.find((c) => c.id === WHO[1]);
                const said = esc(t('game.said', { name: C.shortName(who), text: t('game.pt.say.sociable') }));
                let html = '';
                for (let k = 0; k < 200 && !(html = gmPanel()).includes('pt-say'); k++) await tick();
                out({ said: html.includes(said), before: html.indexOf('pt-say') < html.indexOf('pt-score') });
            """.replace("CODE", repr(got["code"])).replace("WHO", repr(got["who"][:2])), lang)
            self.assertEqual(html, {"said": True, "before": True}, lang)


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
                      tag: t('game.pt.rule.tag'), legend: t('game.pt.legend'),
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
                   "P.terrainOf", "P.entornoSentence", "O.mixSentence", "O.flipSentences", "O.bonusLines", "P.oficiosLog",
                   "O.oficiosRuleVars", "P.hexGain(g, cell, selected)", "P.growthSentence(g, cell, lang, selected)"):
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


@unittest.skipUnless(G.NODE, "node is not installed")
class DelegationTest(unittest.TestCase):
    """«Que gobierne un consejero» (DECISIONS A212, A213, E512-E515): the five advisors' ways to play, the hand-over and
    the advisors' own games beside a finished one."""

    def test_cultura_is_the_default(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            let same = true, turns = 0;
            const check = () => g.cities.forEach((_, k) => {
              const taken = new Set(g.picks.filter((p) => p != null));
              same &&= P.advisorPick(g, k, 'culture', taken) === P.defaultPick(g, k, taken);
              turns++;
            });
            P.found(g, inAragon('Alcañiz')); check(); P.endTurn(g);
            P.found(g, inAragon('Jaca')); check(); P.endTurn(g);
            P.found(g, inAragon('Zaragoza'));
            while (!g.over) { check(); P.endTurn(g); }
            // Handed to Cultura after Alcañiz, and the same foundings left to the defaults.
            const a = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(a, inAragon('Alcañiz'));
            P.govern(a, 'culture');
            const b = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(b, inAragon('Alcañiz'));
            for (const c of a.cities.slice(1)) P.found(b, c.cell);
            while (!b.over) P.endTurn(b);
            out({ same, turns, held: JSON.stringify([...a.held]) === JSON.stringify([...b.held]),
                  scores: [P.score(a).total, P.score(b).total],
                  logs: [a.log.map((e) => P.logLine(a, e, LANG)), b.log.map((e) => P.logLine(b, e, LANG))] });
        """)
        self.assertTrue(got["same"])
        self.assertGreater(got["turns"], 20)
        self.assertTrue(got["held"])
        self.assertEqual(got["scores"][0], got["scores"][1])
        self.assertEqual(got["logs"][0], got["logs"][1])  # a Cultura-governed game logs as a default one

    def test_each_style_maximises_its_own_measure(self):
        got = run("""
            const bad = [];
            for (const style of P.ADVISORS) {
              const g = P.newGame(d, 'free');
              P.found(g, inAragon('Zaragoza'));
              P.found(g, inAragon('Huesca'));
              for (let turn = 0; turn < 6; turn++) {
                const year = P.playYear(g), m = (c) => P.STYLES[style](d, [c], year), pop = (c) => d.popOf(c, year);
                g.cities.forEach((_, k) => {
                  const pick = P.advisorPick(g, k, style), front = P.frontier(g, k);
                  const top = Math.max(...front.map(m)), tied = front.filter((c) => m(c) === top);
                  const topPop = Math.max(...tied.map(pop)), first = tied.filter((c) => pop(c) === topPop).sort((a, b) => a - b)[0];
                  if (pick !== first) bad.push([style, turn, k, pick, first]);
                });
                P.endTurn(g);
              }
            }
            out(bad);
        """)
        self.assertEqual(got, [])

    def test_the_advisors_games_of_day_3(self):
        # E515: Aragón, every advisor founds its three cities in turn 1 and plays its way; the measure the design made, with the oficios (E661).
        got = run("""
            const g = scripted(), games = P.advisorGames(g);
            const madrid = P.newGame(d, 'free');
            P.found(madrid, d.part.cells.find((c) => d.nameOf(c) === 'Madrid'));
            while (!madrid.over) P.endTurn(madrid);
            const ceuta = P.newGame(d, 'free');
            P.found(ceuta, d.part.cells.find((c) => d.provinceOf(c).fips === '51'));
            while (!ceuta.over) P.endTurn(ceuta);
            const empty = P.newGame(d, 'free');
            while (!empty.over) P.endTurn(empty);
            out({ mine: P.score(g).total, again: P.advisorGames(g) === games, going: P.advisorGames(P.newGame(d, 'daily', 3)),
                  games: games.map((a) => ({ key: a.key, total: a.score.total, victory: a.victory, cities: a.game.cities.map((c) => c.name),
                    founded: a.game.cities.map((c) => c.founded), regions: a.game.cities.map((c) => d.regionOf(c.cell)), mode: a.game.mode, day: a.game.day })),
                  madrid: P.advisorGames(madrid).map((a) => a.game.cities.map((c) => d.regionOf(c.cell))),
                  ceuta: P.advisorGames(ceuta).map((a) => a.game.cities.length), empty: P.advisorGames(empty).length });
        """)
        self.assertEqual(got["mine"], 3102)
        self.assertTrue(got["again"])  # memoised per game
        self.assertEqual(got["going"], [])  # only once the game is over
        games = {a["key"]: a for a in got["games"]}
        self.assertEqual(list(games), ["land", "economy", "knowledge", "culture", "people"])
        self.assertEqual({k: a["total"] for k, a in games.items()},
                         {"land": 1031, "economy": 1158, "knowledge": 9140, "culture": 5929, "people": 10013})
        for a in games.values():
            self.assertEqual(a["founded"], [0, 0, 0])
            self.assertEqual(a["regions"], ["02"] * 3)
            self.assertEqual((a["mode"], a["day"]), ("daily", 3))
            self.assertFalse(a["victory"])
        self.assertEqual(games["land"]["cities"], ["Alcolea de Cinca", "Fabara", "Bujaraloz"])
        self.assertEqual(games["economy"]["cities"], ["Sos del Rey Católico", "Pina de Ebro", "Gurrea de Gállego"])
        self.assertEqual(games["knowledge"]["cities"], ["Cuarte de Huerva", "Zuera", "Puebla de Albortón"])
        self.assertEqual(games["culture"]["cities"], ["Zaragoza", "Aínsa-Sobrarbe", "Paracuellos de Jiloca"])
        self.assertEqual(games["people"]["cities"], ["Zaragoza", "Zaragoza II", "Zaragoza III"])
        self.assertEqual(len(got["madrid"]), 5)
        for regions in got["madrid"]:
            self.assertEqual(regions, ["13"] * 3)
        self.assertEqual(got["ceuta"], [1] * 5)  # one land hex: one city
        self.assertEqual(got["empty"], 0)  # a free game with no city has no community to play in

    def test_no_hand_over_in_a_turn_the_explorer_spent(self):
        # A200 and A212 together: a scout uses up the turn, so nobody (the advisor neither) founds or picks in it.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Zaragoza'));
            P.endTurn(g);
            P.explore(g, P.reach(g)[0]);
            const err = P.govern(g, 'land');
            P.endTurn(g);
            out({ err, next: P.governError(g) });
        """)
        self.assertEqual(got, {"err": "explored", "next": None})

    def test_handing_over(self):
        got = run("""
            const fresh = P.newGame(d, 'daily', ARAGON_DAY);
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Alcañiz'));
            const err = P.govern(g, 'people');
            const code = P.encode(g), r = P.decode(d, code);
            const saved = P.resumeGame(d, { code, ended: g.turn, day: ARAGON_DAY }, 'daily', ARAGON_DAY).game;
            const over = scripted();
            // Handed over in turn 3 with a pick of that turn: the pick stays, the rest is the advisor's.
            const h = P.newGame(d, 'free');
            P.found(h, inAragon('Jaca'));
            P.endTurn(h); P.endTurn(h);
            const picked = P.frontier(h, 0).at(-1);
            P.pick(h, 0, picked);
            P.govern(h, 'land');
            const hr = P.decode(d, P.encode(h));
            const pickLog = h.log.find((e) => e.cell === picked);
            const id = d.id, c3 = P.cellCode, alc = c3(inAragon('Alcañiz')), jaca = c3(inAragon('Jaca'));
            const tries = {
              afterG: `P3-${id}-d3-f${alc}g004f${jaca}`,
              laterTurn: `P3-${id}-d3-f${alc}g004.f${jaca}`,
              twice: `P3-${id}-d3-f${alc}g004g001`,
              noCity: `P3-${id}-d3-g000`,
              style: `P3-${id}-d3-f${alc}g005`,
              p1Govern: `P1-${id}-d3-f${alc}g004`, // P1 had no governor: the move is not of its format
            };
            out({ errors: [P.governError(fresh), P.governError(over), P.governError(g), P.govern(g, 'land'), P.govern(fresh, 'land')],
                  err, over: g.over, cities: g.cities.length, code, score: P.score(g).total, by: g.governor, at: g.governedAt,
                  back: [r.error || null, P.score(r.game).total, JSON.stringify([...r.game.held]) === JSON.stringify([...g.held]), P.encode(r.game) === code],
                  saved: [saved.over, P.score(saved).total, saved.governor],
                  h: [h.governedAt, P.score(hr.game).total === P.score(h).total, pickLog.picked, pickLog.by ?? null, h.log.filter((e) => !e.picked && e.turn >= 2).every((e) => e.by === 'land'),
                      h.log.filter((e) => e.turn < 2).every((e) => e.by === undefined)],
                  rejected: Object.fromEntries(Object.entries(tries).map(([k, c]) => [k, P.decode(d, c).error || null])),
                  plain: P.decode(d, P.encode(over)).error || null });
        """)
        self.assertEqual(got["errors"], ["noCity", "over", "governed", "governed", "noCity"])
        self.assertIsNone(got["err"])
        self.assertTrue(got["over"])
        self.assertEqual(got["cities"], 3)
        self.assertRegex(got["code"], r"^P3-[0-9a-z]{6}-d3-f[0-9a-z]{3}g004$")
        self.assertEqual((got["score"], got["by"], got["at"]), (9578, "people", 0))  # E515, E661
        self.assertEqual(got["back"], [None, 9578, True, True])
        self.assertEqual(got["saved"], [True, 9578, "people"])
        self.assertEqual(got["h"], [2, True, True, None, True, True])
        self.assertEqual(got["rejected"], {**{k: "illegal" for k in ("afterG", "laterTurn", "twice", "noCity", "style")},
                                           "p1Govern": "format"})
        self.assertIsNone(got["plain"])  # a P1 code without g decodes as before

    def test_the_log_names_the_advisor(self):
        got = run("""
            const out_ = {};
            for (const key of P.ADVISORS) {
              const g = P.newGame(d, 'daily', ARAGON_DAY);
              P.found(g, inAragon('Alcañiz'));
              P.govern(g, key);
              out_[key] = [g.log.every((e) => e.by === key), P.logLine(g, g.log[0], LANG)];
            }
            // A hex taken where the advisor's measure is nothing (Buendía: all its sections estimated) gets the
            // default's reason, not a figure of zero.
            const z = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(z, inAragon('Alcañiz'));
            P.govern(z, 'land');
            const zero = { ...z.log[0], cell: d.part.cells.find((c) => d.nameOf(c) === 'Buendía') };
            out_.zero = [P.STYLES.land(d, [zero.cell]), P.logLine(z, zero, LANG), P.logLine(z, { ...zero, by: undefined }, LANG)];
            out(out_);
        """)
        self.assertEqual(got["land"], [True, "Alcañiz gana un hexágono en Caspe, donde casi el 10 % de los vecinos trabaja en el campo o la "
                                             "pesca, por orden de Territorio."])
        self.assertEqual(got["zero"][0], 0)
        self.assertEqual(got["zero"][1], got["zero"][2])
        self.assertIn("Economía", got["economy"][1])
        self.assertIn("Conocimiento", got["knowledge"][1])
        self.assertIn("Población", got["people"][1])
        self.assertNotIn("Cultura", got["culture"][1])  # Cultura's hexes keep their patrimonio reasons
        for key in ("land", "economy", "knowledge", "culture", "people"):
            self.assertTrue(got[key][0], key)

    def test_copy(self):
        for lang in ("es", "en"):
            got = run("""
                const plain = scripted();
                const g = P.newGame(d, 'daily', ARAGON_DAY);
                P.found(g, inAragon('Alcañiz'));
                P.govern(g, 'land');
                const totals = [plain, g].flatMap((x) => [P.score(x).total, ...P.advisorGames(x).map((a) => a.score.total)]);
                const cmp = [...P.comparisonSentences(plain, LANG), ...P.comparisonSentences(g, LANG)];
                out({ prose: [...P.prose(plain, LANG), ...P.prose(g, LANG), ...P.ADVISORS.map(P.styleSentence)], cmp, totals,
                      shared: P.prose(plain, LANG, true).length === P.prose(plain, LANG).length - 6,
                      shares: [P.shareText(plain, P.score(plain), 'URL'), P.shareText(g, P.score(g), 'URL')] });
            """, lang)
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            self.assertEqual(len(got["cmp"]), 12)
            self.assertTrue(set(got["cmp"]) <= set(got["prose"]))
            self.assertTrue(got["shared"])  # a shared game is never set beside the advisors
            for n in got["totals"]:  # the exact totals only in the list
                for written in (str(n), f"{n:,}".replace(",", "." if lang == "es" else ",")):
                    self.assertFalse(any(re.search(rf"(?<![\d.,]){re.escape(written)}(?![\d.,])", s) for s in got["cmp"]), (lang, written))
            plain, gov = got["shares"]
            for text in got["shares"]:  # no place (E246, A133)
                self.assertNotRegex(text, r"Zaragoza|Alcañiz|Alcampell|Fraga|Arag")
            compass = r"(?m)^🧭 (ganas a \d de 5 consejeros|beat \d of 5 advisors)$"
            self.assertRegex(plain, compass)
            self.assertRegex(gov, compass)
            self.assertNotRegex(plain, r"Gobernó|Governed")
            self.assertRegex(gov, r"(?m)^(Gobernó Territorio desde 2016|Governed by Land from 2016)$")

    def test_the_measures_go_where_each_advisor_says(self):
        # E512: Territorio, Economía and Conocimiento weigh their part among the residents, so the day-7 game
        # (Castilla-La Mancha) handed to Territorio from Toledo stays in farm country instead of growing into Madrid,
        # and the five advisors' own games are five different games.
        got = run("""
            const g = P.newGame(d, 'daily', 7);
            P.found(g, d.part.cells.find((c) => d.nameOf(c) === 'Toledo' && d.regionOf(c) === '08'));
            P.govern(g, 'land');
            const ratio = (cells) => P.STYLES.land(d, cells);
            const day = (n) => { const x = P.newGame(d, 'daily', n); P.found(x, d.part.cells.find((c) => !P.foundError(x, c)));
              while (!x.over) P.endTurn(x); return P.advisorGames(x).map((a) => a.game.cities.map((c) => c.cell).join()); };
            out({ madrid: [...P.territory(g)].filter((c) => d.regionOf(c) === '13').length, region: g.region,
                  measured: P.STYLES.land(d, [d.part.cells.find((c) => d.nameOf(c) === 'Buendía')]),
                  share: ratio([...P.territory(g)]), spain: ratio(d.part.cells),
                  distinct: [1, 3, 7, 13, 14].map((n) => new Set(day(n)).size) });
        """)
        self.assertEqual(got["region"], "08")
        self.assertEqual(got["madrid"], 0)
        self.assertGreater(got["share"], 2 * got["spain"])  # farm country: twice Spain's share of section A or more
        self.assertEqual(got["measured"], 0)  # Buendía's sections are all estimated (E374): no measure
        self.assertEqual(got["distinct"], [5] * 5)  # five advisors, five sets of founding sites

    def test_founding_voices(self):
        # Each advisor says a line once per game, and two cities with one name keep their own voices.
        got = run("""
            const docs = P.ADVISORS.map((key) => ({ key, doc: load(`consejeros_${key}`) }));
            const lines = (g) => P.foundingVoices(docs, g.cities, d.stateOf);
            const madrid = P.newGame(d, 'daily', 14);
            P.found(madrid, d.part.cells.find((c) => !P.foundError(madrid, c)));
            P.govern(madrid, 'people');
            const day1 = P.newGame(d, 'daily', 1);
            P.found(day1, d.part.cells.find((c) => !P.foundError(day1, c)));
            while (!day1.over) P.endTurn(day1);
            const murcia = P.advisorGames(day1).find((a) => a.key === 'people').game;
            const vs = [madrid, murcia].map(lines);
            const one = P.foundingVoices(docs, [madrid.cities[0]], d.stateOf);
            out({ pairs: vs.map((v) => v.map((x) => `${x.key}|${x.line.id}`)), ks: vs.map((v) => v.map((x) => x.k)),
                  names: [madrid, murcia].map((g) => g.cities.map((c) => c.name)), first: one.map((x) => x.line.id),
                  firstAgain: vs[0].filter((x) => x.k === 0).map((x) => x.line.id), none: P.foundingVoices([{ key: 'land', doc: null }], madrid.cities, d.stateOf) });
        """)
        self.assertGreater(len(got["pairs"][0]), 5)
        for pairs in got["pairs"]:
            self.assertEqual(len(pairs), len(set(pairs)))  # no advisor repeats a line
        self.assertEqual(sorted(set(got["ks"][0])), [0, 1, 2])  # day 14: every city has its own voices
        self.assertEqual(got["first"], got["firstAgain"])  # an earlier city's voices do not depend on later ones
        # Day 1: two cities founded in Murcia, the second with its ordinal; voices carry the city's index.
        self.assertEqual([n for n in got["names"][1] if n.startswith("Murcia")], ["Murcia", "Murcia II"])
        self.assertEqual(got["ks"][1], sorted(got["ks"][1]))
        self.assertTrue(set(got["ks"][1]) <= {0, 1, 2})
        self.assertEqual(got["none"], [])

    def test_ghost_and_stats(self):
        got = run("""
            const games = [{ key: 'land', game: 'L' }, { key: 'people', game: 'P' }], rival = { game: 'R' };
            let s = P.recordResult(undefined, 3, true, true);
            const again = P.recordResult(s, 3, true, false);
            s = P.recordResult(s, 4, true);
            s = P.recordResult(s, 5, false, true);
            out({ ghost: [P.ghostGame(games, 'people', rival), P.ghostGame(games, null, rival), P.ghostGame(games, 'land', null),
                          P.ghostGame(games, null, null), P.ghostGame([], 'land', rival)], again: again === s ? null : again, s });
        """)
        self.assertEqual(got["ghost"], ["P", "R", "L", None, "R"])  # the advisor's over the passed game; off: the passed one
        self.assertEqual(got["again"], {"played": 1, "won": 0, "governed": 1, "lastDay": 3})  # once a day
        self.assertEqual(got["s"], {"played": 3, "won": 1, "governed": 2, "lastDay": 5})  # a governed game never wins

    def test_advisors_are_defined_once(self):
        """In partidaBase.js, which partida.js re-exports and the diary reads without loading partida.js (A343)."""
        found = [f.name for f in GAME.glob("*.js") if re.search(r"\bADVISORS\s*=\s*Object\.freeze", f.read_text())]
        self.assertEqual(found, ["partidaBase.js"])
        got = run("const B = await import('./web/js/ext/game/partidaBase.js'); out([P.ADVISORS === B.ADVISORS, P.CITIES === B.CITIES]);")
        self.assertEqual(got, [True, True])


class RenderingTest(unittest.TestCase):
    def test_no_static_layer_and_no_invalidate(self):
        for f in [*GAME.glob("partida*.js"), GAME / "oficios.js"]:
            src = f.read_text()
            self.assertNotIn("invalidate", src, f.name)
            self.assertNotIn("registerStaticLayer", src, f.name)

    def test_the_tab_comes_only_with_its_data_file(self):
        src = (GAME / "index.js").read_text()
        self.assertIn('const partidaOn = !!country().data?.includes(PARTIDA);', src)
        self.assertIn('...(partidaOn ? [PARTIDA] : [])', src)
        self.assertFalse((ROOT / "web" / "data" / "partida.json").exists())  # the US has no such file



# «Tres ciudades en 1900» (A352, A353): the same model on partida_1900.json, as partidaPanel.loadScenario builds it.
SCENARIO = """
const part9 = load('partida_1900');
const d9 = P.partidaData({ w, part: part9, people: null, lenses: new Map(), wonders: [], resources: null,
                           states: load('states'), nation: null });
const in9 = (n, region) => d9.part.cells.find((c) => d9.nameOf(c) === n && (region == null || d9.regionOf(c) === region));
// A free game of 1900: Madrid in 1900, Bilbao in 1901 (the census of 1910), Sevilla in 1920, every border by default.
function played9() {
  const g = P.newGame(d9, 'free');
  P.found(g, in9('Madrid'));
  P.endTurn(g);
  P.found(g, in9('Bilbao'));
  P.endTurn(g);
  P.found(g, in9('Sevilla'));
  while (!g.over) P.endTurn(g);
  return g;
}
"""


@unittest.skipUnless(G.NODE and (ROOT / "sites" / "es" / "data" / "partida_1900.json").exists(), "no node or no 1900 data")
class ScenarioTest(unittest.TestCase):
    def run9(self, body, lang="es"):
        return run(SCENARIO + body, lang)

    def test_the_turns_are_the_censuses(self):
        got = self.run9("""
            out({ years: Array.from({ length: P.TURNS }, (_, k) => P.yearOf(k, d9)), today: P.yearOf(0), scenario: d9.scenario,
                  parts: P.partsOf(d9), normal: P.partsOf(d), play: P.playYear(played9()) });
        """)
        self.assertEqual(got["years"], [1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991])
        self.assertEqual(got["today"], 2016)  # today's game keeps its years
        self.assertEqual((got["scenario"], got["parts"], got["play"]), ("1900", ["people"], 1991))
        self.assertEqual(got["normal"], ["food", "production", "science", "culture", "people", "entorno", "oficios"])

    def test_only_the_residents_score(self):
        got = self.run9("""
            const g = played9(), s = P.score(g);
            const madrid1900 = P.perMyriad(P.territoryYields(d9, P.ring(P.newGame(d9, 'free'), in9('Madrid')), 1900).people, d9.spainPop(1900));
            const all = Object.fromEntries(d9.part.years.map((y) => [y, P.perMyriad(P.territoryYields(d9, d9.part.cells, y).people, d9.spainPop(y))]));
            out({ parts: s.parts, total: s.total, first: g.points[0][0].people, madrid1900, all,
                  placed: Object.fromEntries(d9.part.years.map((y) => [y, d9.part.placed[y] / d9.part.spain_pop[y]])),
                  victory: P.heritageVictory(d9, P.territory(g)), entorno: P.entornoGain(g, [P.frontier(g, 0)[0]]) });
        """)
        for k in ("food", "production", "science", "culture", "entorno"):
            self.assertEqual(got["parts"][k], 0, k)
        self.assertGreater(got["parts"]["people"], 0)
        self.assertEqual(got["total"], round(got["parts"]["people"]))
        # Madrid's unit of 1900 (540,109 residents and the 12 municipalities it took in by 1960) is spread over all its
        # hexes by today's Padrón weights: the seven of the ring hold about a third of it.
        self.assertGreater(got["madrid1900"], 50)
        self.assertGreater(got["first"], got["madrid1900"])  # Madrid's first turn: its ring plus its first border hex
        for y, share in got["all"].items():  # all of Spain is the share of its residents placed on the map
            self.assertAlmostEqual(share, 1e4 * got["placed"][y], delta=0.5, msg=y)
            self.assertGreater(got["placed"][y], 0.99, y)
        self.assertEqual(got["victory"], {"won": False, "classes": []})
        self.assertEqual(got["entorno"], 0)

    def test_a_city_grows_by_the_most_residents(self):
        got = self.run9("""
            const g = P.newGame(d9, 'free');
            P.found(g, in9('Madrid'));
            const year = P.playYear(g), front = P.frontier(g, 0);
            const best = front.reduce((b, c) => (d9.popOf(c, year) > d9.popOf(b, year) ? c : b), front[0]);
            out({ default: P.growth(g)[0].cell, best, style: P.defaultStyle(d9), normal: P.defaultStyle(d) });
        """)
        self.assertEqual(got["default"], got["best"])
        self.assertEqual((got["style"], got["normal"]), ("people", "culture"))

    def test_the_goal(self):
        for lang in ("es", "en"):
            got = self.run9("""
                const g = played9(), o = P.objective(g);
                const cells = [...P.territory(g)];
                const then = P.perMyriad(P.territoryYields(d9, cells, 1900).people, d9.spainPop(1900));
                const now = P.perMyriad(P.territoryYields(d9, cells, 1991).people, d9.spainPop(1991));
                out({ o, then, now, verdict: P.verdict(g, false, LANG), shared: P.verdict(g, true, LANG),
                      share: P.shareText(g, P.score(g), 'https://x/#juego=partida&partida1900=' + P.encode(g)) });
            """, lang)
            o = got["o"]
            self.assertAlmostEqual(o["then"], got["then"])
            self.assertAlmostEqual(o["now"], got["now"])
            self.assertEqual((o["first"], o["last"]), (1900, 1991))
            self.assertEqual(o["grew"], got["now"] > got["then"])  # Madrid, Bilbao and Sevilla grew more than Spain
            self.assertTrue(o["grew"])
            self.assertIn("1991", got["verdict"])
            # The share at the end as a percentage of the share at the start, one rounded figure.
            pct = round(100 * o["now"] / o["then"])
            self.assertRegex(got["verdict"], r"\d+\s?%")
            self.assertLess(abs(int(re.search(r"(\d+)\s?%", got["verdict"]).group(1)) - pct), 0.1 * pct)
            self.assertEqual(copy.web_problems(got["verdict"], lang), [])
            self.assertEqual(copy.web_problems(got["shared"], lang), [])
            self.assertNotRegex(got["share"], r"Madrid|Bilbao|Sevilla")
            self.assertIn("1900", got["share"].splitlines()[0])
            self.assertRegex(got["share"].splitlines()[2], r"^👥 \d+$")  # the one part that scores

    def test_the_code(self):
        got = self.run9("""
            const g = played9(), code = P.encode(g), back = P.decode(d9, code);
            const other = code.replace(d9.id, d9.id === 'zzzzzz' ? 'yyyyyy' : 'zzzzzz');
            const h = P.newGame(d9, 'free');
            P.found(h, in9('Madrid'));
            const governed = P.encode(h) + 'g004';
            out({ code, same: P.score(back.game).total === P.score(g).total, warning: back.warning, scenario: back.game.data.scenario,
                  other: P.decode(d9, other), g: P.decode(d9, governed), govern: P.govern(h, 'people'), err: P.governError(h),
                  advisors: P.advisorGames(g).length, today: P.decode(d, code).warning });
        """)
        self.assertRegex(got["code"], r"^P3-[0-9a-z]{6}-l-")
        self.assertTrue(got["same"])
        self.assertIsNone(got["warning"])
        self.assertEqual(got["scenario"], "1900")
        self.assertEqual(got["other"], {"error": "scenarioData"})  # a 1900 code made on other data is refused
        self.assertEqual(got["g"], {"error": "illegal"})  # no hand-over in 1900
        self.assertEqual((got["govern"], got["err"], got["advisors"]), ("scenario", "scenario", 0))
        self.assertEqual(got["today"], "data")  # today's game would play it on today's data, with its notice

    def test_the_explorer_works_in_1900(self):
        got = self.run9("""
            const g = P.newGame(d9, 'daily', 3), z = in9('Zaragoza', '02');
            const err = P.explore(g, z);
            const seen = g.seen.size;
            P.endTurn(g);
            P.found(g, z);
            out({ err, seen, known: P.isKnown(g, z), sentence: P.previewSentence(P.newGame(d9, 'free'), z, LANG) });
        """)
        self.assertIsNone(got["err"])
        self.assertGreaterEqual(got["seen"], 4)
        self.assertTrue(got["known"])

    def test_every_sentence_carries_one_rounded_figure(self):
        for lang in ("es", "en"):
            got = self.run9("""
                const g = played9();
                const f = P.newGame(d9, 'free');
                P.found(f, in9('Bilbao'));
                out({ prose: [...P.prose(g, LANG), ...P.prose(g, LANG, true), ...P.frontier(f, 0).map((c) => P.growthSentence(f, c, LANG)),
                              P.previewSentence(f, in9('Bilbao'), LANG)] });
            """, lang)
            self.assertGreater(len(got["prose"]), 10)
            if lang == "es":  # Madrid's hexes hold millions by 1991: «casi cuatro millones de habitantes»
                self.assertTrue(any(re.search(r"millones de habitantes", x) for x in got["prose"]), got["prose"][:3])
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))

    def test_the_button_comes_only_with_its_data_file(self):
        self.assertFalse((ROOT / "web" / "data" / "partida_1900.json").exists())  # the US has no such file
        got = G.run(ScenarioDockTest.DOCK.replace("'partida_1900', ", "") + """
            h.hashes.juego.set('partida');
            for (let k = 0; k < 200 && !gmPanel().includes('pt-'); k++) await tick();
            out({ button: gmPanel().includes('pt-switch'), key: 'partida1900' in h.hashes });
        """)
        self.assertEqual(got, {"button": False, "key": False})


@unittest.skipUnless(G.NODE and (ROOT / "sites" / "es" / "data" / "partida_1900.json").exists(), "no node or no 1900 data")
class ScenarioDockTest(unittest.TestCase):
    """The scenario as the page wires it (ext/game/index.js): links of either key (#partida, #partida1900), the switch, the
    two saves and the stats, on the dock harness of test_game_js with its stand-in hash and localStorage."""

    DOCK = G.GameDockTest.SETUP + """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, site_url: 'x',
          data: ['personajes', 'wonders', 'resources', 'infrastructure', 'partida_1900', 'partida', 'habitantes'] } }, null);
        const { t } = await import('./web/js/i18n.js');
        const { esc } = await import('./web/js/format.js');
        const PT = await import('./web/js/ext/game/partida.js');
        const h = harness();
        Object.assign(h.app.data, { nation: load('nation'), resources: load('resources'), sources: load('sources') });
        h.app.emit = () => {};
        const panelEl = () => h.dock.querySelector('#gm-panel');
        const gmPanel = () => String(panelEl().innerHTML);
        const settle = async (test) => { for (let k = 0; k < 400 && !test(gmPanel()); k++) await tick(); return gmPanel(); };
        const scenarioTitle = (html) => /<h3 class="gm-sub">[^<]*· 1900<\/h3>/.test(html);
        const stored = (name) => mem.get('spainciv.' + name) ?? null;
        // Codes: a free game of each data, made through the model on the files the tab loads.
        const d9 = PT.partidaData({ w, part: load('partida_1900'), people: null, lenses: new Map(), wonders: [], resources: null,
                                    states, nation: null });
        const free9 = PT.newGame(d9, 'free');
        PT.found(free9, d9.part.cells.find((c) => d9.nameOf(c) === 'Madrid'));
        while (!free9.over) PT.endTurn(free9);
        const code9 = PT.encode(free9);
    """

    def test_a_scenario_link_opens_on_the_scenario(self):
        got = G.run(self.DOCK + """
            // #juego=partida&partida1900=<code>, as the page reads it.
            h.hashes.partida1900.set(code9);
            h.hashes.juego.set('partida');
            const html = await settle((x) => scenarioTitle(x) && x.includes('pt-end'));
            out({ scenario: scenarioTitle(html), shared: html.includes(esc(t('game.pt.titleShared'))),
                  notices: ['scenarioData', 'data'].filter((k) => html.includes(esc(t('game.pt.code.' + k)))) });
        """)
        self.assertEqual(got, {"scenario": True, "shared": True, "notices": []})

    def test_a_scenario_code_without_its_key_and_a_later_todays_link(self):
        got = G.run(self.DOCK + """
            h.hashes.partida.set(code9); // #juego=partida&partida=<a 1900 code>, under today's key
            h.hashes.juego.set('partida');
            const lost = await settle((x) => scenarioTitle(x) && x.includes('pt-end'));
            // Then a today's link arrives while the tab is open: the hash sets every key, #partida1900 to null.
            const dd = await (await import('./web/js/ext/game/partidaPanel.js')).loadPartida(h.app, w);
            const today = PT.newGame(dd, 'free');
            PT.found(today, dd.part.cells.find((c) => dd.nameOf(c) === 'Madrid'));
            while (!today.over) PT.endTurn(today);
            h.hashes.partida1900.set(null);
            h.hashes.partida.set(PT.encode(today));
            const back = await settle((x) => !scenarioTitle(x) && x.includes('pt-end'));
            out({ lost: scenarioTitle(lost), rescored: lost.includes(esc(t('game.pt.code.data'))),
                  back: !scenarioTitle(back), backNotice: back.includes(esc(t('game.pt.code.data'))) });
        """)
        self.assertEqual(got, {"lost": True, "rescored": False, "back": True, "backNotice": False})

    def test_switching_keeps_the_saves_apart_and_the_stats_out(self):
        got = G.run(self.DOCK + """
            h.hashes.juego.set('partida');
            await settle((x) => x.includes('pt-switch'));
            const before = stored('partida');
            panelEl().querySelector('.pt-switch').onclick(); // «Jugar en 1900»
            const shown = await settle(scenarioTitle);
            // A daily game of 1900: one city founded in the day's community, then every turn to the end.
            for (const c of d9.part.cells) { if (h.click(c) && JSON.parse(stored('partida1900') || '{}').daily?.code?.includes('f')) break; }
            for (let k = 0; k < 10; k++) panelEl().querySelector('.pt-end-turn').onclick?.();
            const finished = await settle((x) => x.includes('pt-end'));
            const saved1900 = JSON.parse(stored('partida1900'));
            panelEl().querySelector('.pt-switch').onclick(); // «Volver a la partida de hoy»
            const today = await settle((x) => !scenarioTitle(x) && x.includes('pt-'));
            out({ shown: scenarioTitle(shown), finished: finished.includes('pt-end'), daily: !!saved1900.daily?.code,
                  stats1900: saved1900.stats ?? null, untouched: stored('partida') === before, today: !scenarioTitle(today),
 });
        """)
        self.assertTrue(got["shown"])
        self.assertTrue(got["finished"])
        self.assertTrue(got["daily"])
        self.assertIsNone(got["stats1900"])  # a scenario game counts in no stats
        self.assertTrue(got["untouched"])  # today's save is not touched by the scenario
        self.assertTrue(got["today"])

    def test_a_link_arriving_while_the_game_loads_logs_nothing(self):
        got = G.run(self.DOCK + """
            const errors = [];
            const error = console.error;
            console.error = (...a) => { const m = a.map(String).join(' '); if (!m.includes('ExperimentalWarning')) errors.push(m); };
            h.hashes.juego.set('partida');
            await settle((x) => x.includes('pt-'));
            h.close();
            // A pasted link reopens the game: its juego key opens the dock, whose game is still loading when the code
            // arrives (the dock is there, the game not yet).
            h.hashes.juego.set('partida');
            try { h.hashes.partida1900.set(code9); } catch (e) { errors.push(String(e)); }
            const html = await settle((x) => scenarioTitle(x) && x.includes('pt-end'));
            console.error = error;
            out({ errors, opened: scenarioTitle(html) });
        """)
        self.assertEqual(got, {"errors": [], "opened": True})

    def test_a_shared_scenario_game_of_today_says_1900(self):
        got = G.run(self.DOCK + """
            const sg = PT.newGame(d9, 'daily', P.dayNumber());
            for (const c of d9.part.cells) if (!PT.foundError(sg, c)) { PT.found(sg, c); break; }
            while (!sg.over) PT.endTurn(sg);
            h.hashes.partida1900.set(PT.encode(sg));
            h.hashes.juego.set('partida');
            const html = await settle((x) => x.includes('pt-notice'));
            out({ y1900: html.includes(esc(t('game.pt.code.today1900'))), today: html.includes(esc(t('game.pt.code.today'))) });
        """)
        self.assertEqual(got, {"y1900": True, "today": False})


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
