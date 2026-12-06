"""«Tres ciudades» (web/js/ext/game/partida.js; DECISIONS A130-A134, A200, A445, E373-E382, E500-E502, E725-E729): the yields of two hexes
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
const inAragon = (n) => d.cells.find((c) => d.nameOf(c) === n && d.regionOf(c) === '02');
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
// A daily game in Aragón: Alcañiz in 2016, Jaca in 2017, Zaragoza in 2018, every border by default, under the rules of
// `version`.
function scripted(version = P.VERSION) {
  const g = P.newGame(d, 'daily', ARAGON_DAY, version);
  P.found(g, inAragon('Alcañiz'));
  P.endTurn(g);
  P.found(g, inAragon('Jaca'));
  P.endTurn(g);
  P.found(g, inAragon('Zaragoza'));
  while (!g.over) P.endTurn(g);
  return g;
}
// What a border hex's chips add to city k (the panel's growHtml): its yields' ‱ and the change in the city's
// residents part, worked out from the primitives so a test can hold hexGain to them.
const chipsOf = (g, c, k) => P.YIELDS.reduce((s, y) => s + P.perMyriad(d.yieldOf(y, c) || 0, d.nation[y]), 0) + P.peopleGain(g, k, [c]);
"""


# Aragón's lines of RulesTest.test_founding_later_always_scores_less under P5 (E762), which a P5 code still scores.
P5_LINES = {"first": 3344, "staggered": 2853, "alone": 2412, "greedy": 4787, "scoutFirst": 3344, "scoutFirstGreedy": 4787,
            "scout2": 4758, "scout5": 4635, "ahead": 4935}

# The same lines under the rules of today, P6: with the share its cities' vocations add (E765).
NOW_LINES = {"first": 3445, "staggered": 2938, "alone": 2412, "greedy": 5744, "scoutFirst": 3445, "scoutFirstGreedy": 5744,
             "scout2": 5710, "scout5": 5562, "ahead": 5083}

# BiasTest's measure under P5 and P6, a community → {best, median, n}: one city has one vocation, so P6 adds nothing.
NOW_BIAS = {"01": {"best": [5059, "Sevilla"], "median": 1102.5, "n": 1010},
            "02": {"best": [3589, "Zaragoza"], "median": 225, "n": 549},
            "09": {"best": [11062, "Sabadell"], "median": 1020, "n": 369},
            "13": {"best": [11402, "Madrid"], "median": 5747, "n": 93}}

# DelegationTest's advisors of day 3 under P6: [key, total, cities], as P5's with the vocations' share.
NOW_ADVISORS = [["land", 5660, ["Esplús", "Almonacid de la Sierra", "Zaragoza"]],
                ["economy", 4360, ["Zaragoza", "Zaragoza II", "Zaragoza III"]],
                ["knowledge", 4322, ["Zaragoza", "Zaragoza II", "Zaragoza III"]],
                ["culture", 4146, ["Zaragoza", "Aínsa-Sobrarbe", "Paracuellos de Jiloca"]],
                ["people", 4387, ["Zaragoza", "Zaragoza II", "Zaragoza III"]]]

# The same under P5. The three that found on Zaragoza's three hexes lose most to the diminishing returns, and
# Territorio, which spreads out, comes first (E762).
P5_ADVISORS = [["land", 5495, ["Esplús", "Almonacid de la Sierra", "Zaragoza"]],
                ["economy", 4360, ["Zaragoza", "Zaragoza II", "Zaragoza III"]],
                ["knowledge", 4322, ["Zaragoza", "Zaragoza II", "Zaragoza III"]],
                ["culture", 4025, ["Zaragoza", "Aínsa-Sobrarbe", "Paracuellos de Jiloca"]],
                ["people", 4387, ["Zaragoza", "Zaragoza II", "Zaragoza III"]]]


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
            const all = d.cells;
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
            for (const c of d.cells.filter((c) => d.cityNameOf(c) === 'Zaragoza')) {
              if (g.cities.length < P.CITIES && !P.foundError(g, c)) P.found(g, c);
            }
            out(g.cities.map((c) => c.name));
        """)
        self.assertEqual(got, ["Zaragoza", "Zaragoza II", "Zaragoza III"])

    def test_founding(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            const z = inAragon('Zaragoza'), madrid = d.cells.find((c) => d.nameOf(c) === 'Madrid');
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
            const ceuta = d.cells.find((c) => d.provinceOf(c).fips === '51');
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
        # The explorer lines (E501): a scout uses up the turn, so its picks go and the cities grow by default, except
        # before the first city (E729): scouting then founding in turn 1 is the same game as founding in turn 1. The
        # lookahead picks the border hex whose points plus those of the best hex it opens (one not on the frontier yet)
        # are the most, knowing every hex. The figures are P4's (E726; before them E661's, E501's and E505's).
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
            function play(turns, how = null, scouts = [], version = V) {
              const g = P.newGame(d, 'daily', ARAGON_DAY, version);
              while (!g.over) {
                if (scouts.includes(g.turn)) {
                  const err = P.explore(g, g.cities.length ? P.reach(g)[0] : sites[0]);
                  if (err) throw new Error(err);
                }
                if (!P.turnSpent(g)) {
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
            const lines = () => ({ first: play([0, 0, 0]), staggered: play([0, 4, 8]), late: play([1, 1, 1]), alone: play([0, 99, 99]),
                  greedy: play([0, 0, 0], 'greedy'), scoutFirst: play([0, 0, 0], null, [0]), scoutFirstGreedy: play([0, 0, 0], 'greedy', [0]),
                  scout2: play([0, 0, 0], 'greedy', [1]), scout5: play([0, 0, 0], 'greedy', [4]), ahead: play([0, 0, 0], 'ahead') });
            let V = 'P4';
            const p4 = lines();
            V = 'P5';
            const p5 = lines();
            V = P.VERSION;
            out({ p4, p5, now: lines() });
        """)
        # P4's records (E726), its codes replayed under its rules.
        p4 = got["p4"]
        self.assertEqual(p4, {"first": 3978, "staggered": 3486, "late": p4["late"], "alone": 3046, "greedy": 5929,
                              "scoutFirst": 3978, "scoutFirstGreedy": 5929, "scout2": 5900, "scout5": 5724, "ahead": 6392})
        # P5's, with diminishing returns (E762), and today's, with the vocations (E765).
        p5, now = got["p5"], got["now"]
        self.assertEqual(p5, P5_LINES | {"late": p5["late"]})
        self.assertEqual(now, NOW_LINES | {"late": now["late"]})
        for g in (p4, p5, now):
            self.assertLess(g["late"], g["first"])
            self.assertEqual(g["scoutFirst"], g["first"])  # before the first city the explorer is free (E729)

    def test_a_hex_adds_its_points(self):
        # The yields add up hex by hex. The residents did before P4; since, a city scores the square root of its
        # residents' ‱ (E726), which is not the sum of its hexes' roots.
        got = run("""
            const g = scripted(), c = g.cities[2], year = 2025;
            const each = (rules) => c.cells.reduce((s, x) => s + P.hexPoints(d, x, year, rules), 0);
            const whole = (rules) => P.turnPoints(P.turnParts(d, c.cells, year, null, rules));
            const people = (cells) => P.peoplePart(d, cells, year), myriad = P.perMyriad(P.territoryYields(d, c.cells, year).people, d.spainPop(year));
            out({ p3: [each(P.RULES.P3), whole(P.RULES.P3)], root: [people(c.cells), Math.sqrt(myriad), P.peoplePart(d, c.cells, year, P.RULES.P3), myriad],
                  p4: [each(P.RULES.P4) - c.cells.reduce((s, x) => s + people([x]), 0) + people(c.cells), whole(P.RULES.P4)] });
        """)
        self.assertAlmostEqual(*got["p3"], places=6)
        self.assertAlmostEqual(*got["p4"], places=6)
        self.assertAlmostEqual(got["root"][0], got["root"][1], places=9)
        self.assertAlmostEqual(got["root"][2], got["root"][3], places=9)
        self.assertGreater(got["root"][3], 50)  # Zaragoza's 2025 territory: about 80 ‱ of Spain, 9 points for its residents


@unittest.skipUnless(G.NODE, "node is not installed")
class KnowledgeTest(unittest.TestCase):
    """What the game's readouts may show (E500): the player's territory, its frontier, what the explorer saw, and all
    of it once the game is over."""

    def test_what_is_known(self):
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY), z = inAragon('Zaragoza'), te = inAragon('Teruel');
            const before = { site: P.siteKnown(g, te), sentence: P.previewSentence(g, te, LANG) === t('game.pt.s.unknownSite'),
                             reach: P.reach(g).length, aragon: d.cells.filter((c) => d.regionOf(c) === '02').length,
                             reachAragon: P.reach(g).every((c) => d.regionOf(c) === '02') };
            P.found(g, z);
            const front = P.frontier(g, 0), held = [...g.held.keys()];
            const knownFront = front.every((c) => P.isKnown(g, c)) && held.every((c) => P.isKnown(g, c));
            const reach = P.reach(g), two = within(new Set(held), 2);
            const reachOk = reach.every((c) => two.has(c) && d.isLand(c) && !P.isKnown(g, c));
            const allTwo = [...two].filter((c) => d.isLand(c) && !P.isKnown(g, c)).length === reach.length;
            P.endTurn(g);
            const target = P.reach(g)[0], siteBefore = P.siteKnown(g, target);
            const knownBefore = d.cells.filter((c) => P.isKnown(g, c)).length;
            const unknownSeen = P.revealed(d, target).filter((c) => !P.isKnown(g, c)).length;
            P.explore(g, target);
            const expected = [target, ...landAround(target)].sort((a, b) => a - b);
            const newly = d.cells.filter((c) => P.isKnown(g, c)).length - knownBefore;
            const after = { seen: [...g.seen].sort((a, b) => a - b), expected, site: P.siteKnown(g, target), siteBefore };
            while (!g.over) P.endTurn(g);
            out({ before, sizes: [held.length, front.length, reach.length], knownFront, reachOk, allTwo, after,
                  newly, unknownSeen, overAll: d.cells.every((c) => P.isKnown(g, c)),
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
            const fresh = P.newGame(d, 'daily', ARAGON_DAY), madrid = d.cells.find((c) => d.nameOf(c) === 'Madrid');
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


    def test_the_explorer_is_free_before_the_first_city(self):
        # E729: before the first city the explorer costs no turn, so the player can found right after it, once a turn;
        # under P3 the same trip used up the turn.
        got = run("""
            const z = inAragon('Zaragoza'), te = inAragon('Teruel');
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            const sentence = P.exploreSentence(g, te);
            const err = P.explore(g, te);
            const free = { spent: P.turnSpent(g), explored: P.exploredThisTurn(g), again: P.exploreError(g, z), turnErr: P.scoutTurnError(g),
                           log: g.log[0].free === true, gov: P.governError(g) };
            const found = P.found(g, z), pick = P.pick(g, 0, P.frontier(g, 0)[0]);
            const code = P.encode(g), back = P.decode(d, code, { ended: 0 });
            P.endTurn(g);
            const after = P.explore(g, P.reach(g)[0]); // with a city, the trip uses the turn again
            const old = P.newGame(d, 'daily', ARAGON_DAY, 'P3');
            P.explore(old, te);
            const late = P.newGame(d, 'daily', ARAGON_DAY);
            while (late.turn < P.TURNS - 1) P.endTurn(late);
            out({ err, sentence, free, found, pick, code, back: [back.error || null, P.encode(back.game) === code, back.game.cities.length],
                  after, spentNow: P.turnSpent(g), old: [P.turnSpent(old), P.found(old, z)], oldMove: P.decode(d, code.replace(/^P6/, 'P3'), { ended: 0 }).error,
                  last: P.scoutTurnError(late), lastP3: P.scoutTurnError(Object.assign(late, { rules: P.RULES.P3 })) });
        """)
        self.assertIsNone(got["err"])
        self.assertEqual(got["sentence"], "Te enseñaría 7 hexágonos que aún no conoces, sin gastar el turno.")
        self.assertEqual(got["free"], {"spent": False, "explored": True, "again": "scouted", "turnErr": "scouted", "log": True,
                                       "gov": "noCity"})
        self.assertEqual((got["found"], got["pick"]), (None, None))  # founding and picking right after it
        self.assertRegex(got["code"], r"^P6-[0-9a-z]{6}-d3-x[0-9a-z]{3}f[0-9a-z]{3}a[0-9a-z]{3}$")  # one turn, three moves
        self.assertEqual(got["back"], [None, True, 1])
        self.assertIsNone(got["after"])
        self.assertTrue(got["spentNow"])
        self.assertEqual(got["old"], [True, "explored"])  # P3: the trip used up the turn
        self.assertEqual(got["oldMove"], "illegal")
        self.assertIsNone(got["last"])  # the last turn with no city: what it sees can still be founded on
        self.assertEqual(got["lastP3"], "last")

    def test_the_daily_game_stays_in_its_community(self):
        # E725: in the daily game a city's ring, frontier and the explorer's reach stay in the community of the day, its
        # default growth and the advisors' games too; the free game and a P3 daily game cross the line.
        got = run("""
            const edge = d.cells.find((c) => d.regionOf(c) === '02' && landAround(c).some((j) => d.regionOf(j) !== '02'));
            const play = (mode, version) => {
              const g = P.newGame(d, mode, mode === 'daily' ? ARAGON_DAY : null, version);
              P.found(g, edge);
              const first = { ring: P.ring(g, edge).every((c) => d.regionOf(c) === '02'), reach: P.reach(g).every((c) => d.regionOf(c) === '02') };
              // The explorer sees across the line, but the faint labels (E502) stay on hexes the city may take.
              for (const c of within([edge], 4)) if (d.isLand(c)) g.seen.add(c);
              const faint = P.seenBeyond(g, 0);
              first.faint = faint.length > 0 && faint.every((c) => d.regionOf(c) === '02');
              let frontier = true;
              while (!g.over) { frontier &&= P.frontier(g, 0).every((c) => d.regionOf(c) === '02'); P.endTurn(g); }
              return { ...first, frontier, held: [...g.held.keys()].every((c) => d.regionOf(c) === '02'),
                       advisors: P.advisorGames(g).every((a) => [...P.territory(a.game)].every((c) => d.regionOf(c) === '02')) };
            };
            out({ daily: play('daily', P.VERSION), p3: play('daily', 'P3'), free: play('free', P.VERSION), edge: d.nameOf(edge) });
        """)
        self.assertEqual(got["daily"], {"ring": True, "reach": True, "faint": True, "frontier": True, "held": True, "advisors": True})
        self.assertFalse(got["p3"]["held"])
        self.assertFalse(got["p3"]["advisors"])
        self.assertFalse(got["free"]["frontier"])
        self.assertFalse(got["free"]["faint"])  # the free game's faint labels cross it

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
        # Under P4, without the diminishing returns of P5 (test_the_diminishing_returns_by_hand).
        got = run("""
            const g = scripted('P4'), s = P.score(g);
            const byHand = g.points.reduce((sum, turn) => sum + turn.reduce((a, pp) => a + P.turnPoints(pp), 0), 0);
            // Turn 10 (2025) of Zaragoza by hand: its yields' ‱ and the square root of its residents' ‱ of the Padrón 2025.
            const z = g.cities[2], y = P.territoryYields(d, z.cells, 2025);
            // The oficios by hand (E659): a trade above Spain's share of stated workers adds 10 % of its yield's ‱.
            const of = d.part.oficios, stated = (cells) => O.GROUPS.reduce((a, gr) => a + cells.reduce((b, c) => b + d.oficiosOf(gr, c), 0), 0);
            const zs = stated(z.cells), es = stated(d.cells);
            const trades = Object.entries({ tec: 'science', art: 'production', campo: 'food' }).filter(([gr]) =>
              z.cells.reduce((a, c) => a + d.oficiosOf(gr, c), 0) / zs > of[gr].reduce((a, v) => a + v, 0) / es);
            const last = P.YIELDS.reduce((a, k) => a + 1e4 * y[k] / nation[k], 0) + Math.sqrt(1e4 * y.people / d.spainPop(2025))
              + P.entornoPoints(d, g.held, z.cells) + trades.reduce((a, [, k]) => a + 0.1 * 1e4 * y[k] / nation[k], 0);
            out({ total: s.total, byHand, turns: g.points.length, last, lastModel: P.turnPoints(g.points[9][2]),
                  first: g.points[0].length, parts: s.parts, cities: s.cities.map((c) => c.total) });
        """)
        self.assertEqual(got["turns"], 10)
        self.assertEqual(got["total"], round(got["byHand"]))
        self.assertAlmostEqual(got["last"], got["lastModel"], places=6)
        self.assertEqual(got["first"], 1)  # only Alcañiz scored in 2016
        self.assertAlmostEqual(sum(got["parts"].values()), sum(got["cities"]), places=6)
        self.assertEqual(set(got["parts"]), {"food", "production", "science", "culture", "people", "entorno", "oficios", "diminish", "growth", "vocation"})
        self.assertEqual(got["parts"]["growth"], 0)  # the 1900 scenario's part (A447)
        self.assertEqual(got["parts"]["vocation"], 0)  # P6's (E765)
        self.assertEqual(got["parts"]["diminish"], 0)  # P5's (E762)
        self.assertGreater(got["parts"]["entorno"], 0)  # Zaragoza is on the Ebro
        self.assertGreater(got["parts"]["oficios"], 0)  # and a larger share of professionals and technicians than Spain

    def test_the_diminishing_returns_by_hand(self):
        # E762, Zaragoza's last turn in the scripted game: each hex's four yields in ‱ (x) count 5·√x past 25, and a hex
        # touching another city's territory counts half, its entorno and its oficios included.
        got = run("""
            const g = scripted('P5'), z = g.cities[2], k = 2;
            const x = (c) => P.YIELDS.reduce((a, y) => a + 1e4 * (d.yieldOf(y, c) || 0) / nation[y], 0);
            const near = (c) => landAround(c).some((j) => g.held.has(j) && g.held.get(j) !== k) ? 0.5 : 1;
            const scale = (c) => (x(c) > 25 ? 5 * Math.sqrt(x(c)) / x(c) : 1) * near(c);
            const entorno = (c) => 1 + 0.1 * P.entornoOf(d, g.held, c).length;
            const of = d.part.oficios, stated = (cells) => O.GROUPS.reduce((a, gr) => a + cells.reduce((b, c) => b + d.oficiosOf(gr, c), 0), 0);
            const zs = stated(z.cells), es = stated(d.cells);
            const trades = Object.entries({ tec: 'science', art: 'production', campo: 'food' }).filter(([gr]) =>
              z.cells.reduce((a, c) => a + d.oficiosOf(gr, c), 0) / zs > of[gr].reduce((a, v) => a + v, 0) / es);
            const lost = z.cells.reduce((a, c) => a + (scale(c) - 1) * x(c) * entorno(c), 0)
              + trades.reduce((a, [, y]) => a + 0.1 * z.cells.reduce((b, c) => b + (scale(c) - 1) * 1e4 * (d.yieldOf(y, c) || 0) / nation[y], 0), 0);
            const s = P.score(g), old = P.score(scripted('P4'));
            out({ lost, model: g.points[9][2].diminish, over: z.cells.filter((c) => x(c) > 25).length, near: z.cells.filter((c) => near(c) < 1).length,
                  counts: P.diminishCounts(d, g.held, z.cells), total: s.total, old: old.total, parts: s.parts, oldParts: old.parts });
        """)
        self.assertAlmostEqual(got["lost"], got["model"], places=6)
        self.assertLess(got["model"], 0)
        self.assertEqual(got["counts"], {"over": got["over"], "near": got["near"], "at": 25})
        self.assertGreater(got["over"], 0)
        self.assertLess(got["total"], got["old"])
        for part in ("food", "production", "science", "culture", "people", "entorno", "oficios"):
            self.assertAlmostEqual(got["parts"][part], got["oldParts"][part], places=6)  # the census figures never change
        self.assertAlmostEqual(got["total"], got["old"] + got["parts"]["diminish"], delta=1)

    def test_the_vocations_by_hand(self):
        # E765, the scripted game: a city's vocation is the yield its hexes hold the largest share of, out of Aragón's
        # total of each (the day's community); as many different ones as cities add VOCATION.three of the points, two
        # different ones VOCATION.two. The part scores when the game is over and belongs to no city.
        got = run("""
            const g = scripted(), s = P.score(g);
            const inRegion = d.cells.filter((c) => d.regionOf(c) === '02');
            const sum = (cells, y) => cells.reduce((a, c) => a + (d.yieldOf(y, c) || 0), 0);
            const all = Object.fromEntries(P.YIELDS.map((y) => [y, sum(inRegion, y)]));
            const shares = g.cities.map((c) => Object.fromEntries(P.YIELDS.map((y) => [y, sum(c.cells, y) / all[y]])));
            const byHand = shares.map((sh) => P.YIELDS.reduce((b, y) => (sh[y] > sh[b] ? y : b), P.YIELDS[0]));
            const base = g.points.reduce((a, turn) => a + turn.reduce((b, pp) => b + P.turnPoints(pp), 0), 0);
            // The same cities in a free game are measured against Spain's totals.
            const free = P.newGame(d, 'free');
            for (const c of g.cities) { P.found(free, c.cell); }
            while (!free.over) P.endTurn(free);
            const freeHand = free.cities.map((c) => P.YIELDS.reduce((b, y) => (sum(c.cells, y) / nation[y] > sum(c.cells, b) / nation[b] ? y : b), P.YIELDS[0]));
            // Half way: nothing scored yet, and what the cities as they are would add to the points so far.
            const mid = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(mid, inAragon('Alcañiz')); P.found(mid, inAragon('Jaca')); P.found(mid, inAragon('Zaragoza'));
            for (let k = 0; k < 4; k++) P.endTurn(mid);
            const ms = P.score(mid), midBase = mid.points.reduce((a, turn) => a + turn.reduce((b, pp) => b + P.turnPoints(pp), 0), 0);
            out({ v: s.vocation, byHand, base, part: s.parts.vocation, total: s.total, cities: s.cities.map((c) => [c.total, c.parts.vocation]),
                  rule: P.VOCATION, yields: d.yieldsIn('02'), all, spain: d.yieldsIn(null) === d.nation,
                  free: [P.score(free).vocation.list, freeHand], none: P.vocationOf(d, [], '02'),
                  mid: { v: ms.vocation, part: ms.parts.vocation, total: ms.total, base: midBase },
                  parts: P.partsOf(d), emoji: P.EMOJI.vocation });
        """)
        v, rule = got["v"], got["rule"]
        self.assertEqual(v["list"], got["byHand"])
        self.assertEqual(v["distinct"], len(set(got["byHand"])))
        self.assertEqual(v["pct"], {1: 0, 2: rule["two"], 3: rule["three"]}[v["distinct"]])
        self.assertGreater(v["distinct"], 1)  # Alcañiz, Jaca and Zaragoza do not share one vocation
        self.assertAlmostEqual(got["part"], v["pct"] * got["base"], places=6)
        self.assertEqual(got["total"], round(got["base"] * (1 + v["pct"])))
        self.assertAlmostEqual(sum(c[0] for c in got["cities"]), got["base"], places=6)  # no city's total has it
        self.assertEqual([c[1] for c in got["cities"]], [0, 0, 0])
        self.assertTrue(0 < rule["two"] < rule["three"] <= 0.2)
        for y, x in got["all"].items():
            self.assertAlmostEqual(got["yields"][y], x, places=6)
        self.assertTrue(got["spain"])
        self.assertEqual(got["free"][0], got["free"][1])
        self.assertIsNone(got["none"])
        mid = got["mid"]
        self.assertEqual(mid["part"], 0)
        self.assertEqual(mid["total"], round(mid["base"]))
        self.assertAlmostEqual(mid["v"]["points"], mid["v"]["pct"] * mid["base"], places=6)
        self.assertEqual(got["parts"][-1], "vocation")
        self.assertTrue(got["emoji"])

    def test_a_p5_code_has_no_vocations(self):
        # A P5 code has no vocations: its parts, its total and its table are the ones it was shared with.
        got = run("""
            const now = scripted(), old = P.decode(d, P.encode(now).replace(/^P6/, 'P5'));
            const so = P.score(old.game), sn = P.score(now);
            out({ warning: old.warning, version: old.game.version, v: so.vocation, part: so.parts.vocation, total: so.total,
                  base: Math.round(P.turnPoints(sn.parts)), own: P.score(scripted('P5')).total, parts: P.partsOf(d, old.game.rules), again: P.encode(old.game),
                  rules: [P.RULES.P5.vocation, P.RULES.P6.vocation, P.RULES.P5.saturate, P.RULES.P4.saturate] });
        """)
        self.assertEqual((got["warning"], got["version"], got["v"], got["part"]), ("rules", "P5", None, 0))
        self.assertEqual(got["total"], got["base"])  # the same moves without the vocations' share
        self.assertEqual(got["total"], got["own"])
        self.assertNotIn("vocation", got["parts"])
        self.assertTrue(got["again"].startswith("P5-"))
        self.assertEqual(got["rules"], [False, True, True, False])

    def test_heritage_victory_edges(self):
        # A game over four made-up hexes: the free game asks for three classes; a daily game, for as many as its
        # community has when it has fewer (E727), and P3 asked for three everywhere.
        got = run("""
            const game = (rules, inRegion = P.CLASSES, region = null, version = P.VERSION) => ({ region, rules: P.RULES[version],
              held: new Map([[0, 0], [1, 0], [2, 0], [3, 0]]),
              data: { wondersAt: new Map(rules.map((r, k) => [k, [{ rule: r }]])), classesIn: () => inRegion } });
            out([P.heritageVictory(game(['cathedral', 'cathedral', 'national_park'])),
                 P.heritageVictory(game(['cathedral', 'world_heritage', 'national_park'])),
                 P.heritageVictory(game(['great_university', 'world_heritage', 'national_park', 'cathedral'])),
                 P.heritageVictory(game([])),
                 P.heritageVictory(game(['cathedral'], ['cathedral'], '15')),
                 P.heritageVictory(game(['cathedral'], ['cathedral', 'world_heritage'], '17')),
                 P.heritageVictory(game(['cathedral', 'world_heritage'], ['cathedral', 'world_heritage'], '17')),
                 P.heritageVictory(game(['cathedral', 'world_heritage'], P.CLASSES, '13')),
                 P.heritageVictory(game(['cathedral'], ['cathedral'], '15', 'P3'))]);
        """)
        self.assertEqual([v["won"] for v in got], [False, True, True, False, True, False, True, False, False])
        self.assertEqual([v["need"] for v in got], [3, 3, 3, 3, 1, 2, 2, 3, 3])
        self.assertEqual(got[0]["classes"], ["national_park", "cathedral"])
        self.assertEqual(got[2]["classes"], ["world_heritage", "national_park", "great_university", "cathedral"])

    def test_the_classes_of_each_community(self):
        # wonders.json on each community's land (E727): Navarra has only a cathedral, La Rioja a cathedral and World
        # Heritage, Madrid all four. The daily verdict and the rule say what the day asks for.
        for lang in ("es", "en"):
            got = run("""
                const classes = Object.fromEntries(P.REGIONS.map((r) => [r, d.classesIn(r)]));
                const day = (r) => P.newGame(d, 'daily', P.regionDay(r));
                const ended = (r) => Object.assign(day(r), { over: true });
                out({ classes, days: P.REGIONS.map((r) => P.dailyRegion(P.regionDay(r)) === r),
                      rules: [['15', 'Navarra'], ['17', 'La Rioja'], ['13', 'Madrid']].map(([r, name]) => P.victoryNeedSentence(day(r), name, LANG)),
                      verdicts: ['15', '17', '13'].map((r) => P.verdict(ended(r), false, LANG)) });
            """, lang)
            c = got["classes"]
            self.assertEqual(c["15"], ["cathedral"])
            self.assertEqual(c["17"], ["world_heritage", "cathedral"])
            self.assertEqual(c["13"], ["world_heritage", "national_park", "great_university", "cathedral"])
            self.assertTrue(all(len(v) >= 1 for v in c.values()))  # every community can be won
            self.assertTrue(all(got["days"]))
            if lang == "es":
                self.assertEqual(got["rules"], ["En Navarra solo hay maravillas de una clase: hoy la victoria pide esa.",
                                                "En La Rioja hay maravillas de dos clases, y hoy la victoria las pide todas.",
                                                "En Madrid hay maravillas de todas las clases: hoy la victoria pide tres."])
            for text in got["rules"] + got["verdicts"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))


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
            const pick = d.cells.find((c) => !d.wondersAt.has(c) && near(c).filter((j) => d.wondersAt.has(j)).length === 1);
            const wc = near(pick).find((j) => d.wondersAt.has(j));
            const has = (held) => P.entornoOf(d, held, pick).find((x) => x.kind === 'wonder') || null;
            out({ held: has(new Set([pick, wc])), not: has(new Set([pick])), first: d.wondersAt.get(wc)[0].name });
        """)
        self.assertEqual(got["held"], {"kind": "wonder", "name": got["first"]})
        self.assertIsNone(got["not"])

    def test_each_kind_adds_ten_percent_of_the_yields_and_never_touches_residents(self):
        got = run("""
            const all = new Set(d.cells); // every wonder held
            const mine = (c) => P.YIELDS.reduce((s, k) => s + P.perMyriad(d.yieldOf(k, c) || 0, d.nation[k]), 0);
            let worst = 0, untouched = true;
            const byKinds = [0, 0, 0, 0];
            for (const c of d.cells) {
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
            let worst = 0, preview = 0, n = 0, wonders = 0, spill = 0, told = 0, cut = 0;
            g.cities.forEach((city, k) => {
              for (const c of P.frontier(g, k)) {
                const held = new Map(g.held).set(c, k);
                const after = total(held, g.cities.map((x, j) => (j === k ? [...x.cells, c] : x.cells)));
                const gain = P.hexGain(g, c, k);
                worst = Math.max(worst, Math.abs(after - before - gain));
                // The preview: the hex's chips (its yields and what it adds to the city's residents part) plus its
                // Entorno, Oficios and diminishing returns chips (entornoGain, oficiosGain, diminishGain, E762) are what
                // the score gains.
                preview = Math.max(preview, Math.abs(after - before - chipsOf(g, c, k) - P.entornoGain(g, [c]) - P.oficiosGain(g, k, [c]) - P.diminishGain(g, k, [c])));
                if (P.diminishGain(g, k, [c]) < 0) cut++;
                n++;
                if (d.wondersAt.has(c)) wonders++;
                if (gain - P.oficiosGain(g, k, [c]) - P.diminishGain(g, k, [c]) > chipsOf(g, c, k) + P.entornoPoints(d, held, [c]) + 1e-9) {
                  spill++;
                  if (P.entornoReasons(g, [c]).some((r) => r.startsWith('Lleva el entorno de '))) told++;
                }
              }
            });
            out({ worst, preview, n, wonders, spill, told, cut });
        """)
        self.assertLess(got["worst"], 1e-9)
        self.assertLess(got["preview"], 1e-9)
        self.assertGreater(got["cut"], 0)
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
            for (const c of d.cells) {
              if (P.foundError(g, c)) continue;
              const cells = P.ring(g, c), held = new Map(g.held);
              for (const x of cells) held.set(x, 2);
              const after = total(held, [...g.cities.map((x) => x.cells), cells]);
              // The new city's chips, its Entorno chip, its Oficios chip (a whole city's, E659) and its diminishing
              // returns chip (E762); siteGain, all of them.
              const shown = P.turnPoints({ ...P.turnParts(d, cells, year), diminish: 0 }) + P.entornoGain(g, cells) + O.oficiosPoints(d, cells)
                + P.diminishGain(g, null, cells);
              worst = Math.max(worst, Math.abs(after - before - shown), Math.abs(after - before - P.siteGain(g, c)));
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
            const far = d.cells.find((c) => P.foundError(g, c) === null && !P.ring(g, c).includes(W)
              && P.ring(g, c).some((x) => beside(x) && !P.ring(g, c).some((y) => d.wondersAt.has(y))));
            P.found(g, far);
            const more = new Set([...g.held.keys(), W]);
            out({ name: d.nameOf(W), wonder: d.wondersAt.get(W)[0].name, frontier: P.frontier(g, 0).includes(W),
                  gain: P.hexGain(g, W, 0) - P.oficiosGain(g, 0, [W]), own: chipsOf(g, W, 0) + P.entornoPoints(d, more, [W]),
                  chips: chipsOf(g, W, 0) + P.entornoGain(g, [W]), reasons: P.entornoReasons(g, [W]),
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
            for (const c of d.cells) {
              const p = g.river(c);
              if (p?.by !== 'on') continue;
              by++;
              if (d.riverAt(c) !== p.name) differ++;
            }
            const at = (n) => { const c = d.cells.find((x) => d.nameOf(x) === n); return [g.river(c)?.by === 'on' ? g.river(c).name : null, d.riverAt(c)]; };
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
            const dd = { cells: [0, 1, 2], part: { oficios: of }, nation: { food: 1000, production: 1000, science: 1000 },
                         oficiosOf: (g, c) => of[g][c], oficiosModelledOf: (c) => of.modelled[c], yieldOf: (k, c) => yields[k]?.[c] ?? 0 };
            out({ mix: O.cityMix(dd, [0]), bonuses: O.oficiosBonuses(dd, [0]), pts: O.oficiosPoints(dd, [0]),
                  all: O.oficiosBonuses(dd, [0, 1, 2]), none: O.oficiosBonuses({ ...dd, cells: [0], part: {} }, [0]),
                  empty: O.oficiosPoints(dd, []), noFile: O.oficiosBonuses({ ...dd, part: {} }, [0]) });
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
            for (const c of d.cells) {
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
                const site = d.cells.find((c) => d.nameOf(c) === 'Pradell de la Teixeta');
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
            # The square root of E726: Margalef's residents add less to the city than their own ‱; the oficios the
            # city loses are 10 % of its yields as the diminishing returns count them (E762), less than its census
            # figures.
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
                const g = scripted(), sites = d.cells.filter((c) => d.regionOf(c) === '02');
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
        # median of an even count is the mean of the two middle totals. The figures, entorno, oficios and the residents'
        # square root included, are E726's under P4; under P5 the diminishing returns (E762) take a big city's ring
        # down most.
        got = run("""
            const res = {};
            for (const v of ['P4', 'P5', P.VERSION]) for (const reg of ['13', '09', '01', '02']) {
              const pts = [];
              for (const c of d.cells) {
                if (d.regionOf(c) !== reg) continue;
                const g = P.newGame(d, 'free', null, v);
                P.found(g, c);
                while (!g.over) P.endTurn(g);
                pts.push([P.score(g).total, d.nameOf(c)]);
              }
              pts.sort((a, b) => a[0] - b[0]);
              const n = pts.length;
              res[`${v}-${reg}`] = { best: pts[n - 1], median: (pts[(n - 1) >> 1][0] + pts[n >> 1][0]) / 2, n };
            }
            out(res);
        """)
        for v in ("P5", "P6"):
            self.assertEqual({k[3:]: x for k, x in got.items() if k.startswith(f"{v}-")}, NOW_BIAS, v)
        got = {k[3:]: v for k, v in got.items() if k.startswith("P4-")}
        self.assertEqual(got["13"]["best"], [36418, "Madrid"])
        self.assertEqual(got["13"]["median"], 15927)
        self.assertEqual(got["09"]["best"], [44178, "Sabadell"])
        self.assertEqual(got["09"]["median"], 1139)
        self.assertEqual(got["01"]["best"], [9407, "Sevilla"])
        self.assertEqual((got["01"]["n"], got["01"]["median"]), (1010, 1157.5))
        self.assertEqual(got["02"]["best"], [4637, "Zaragoza"])
        self.assertEqual(got["02"]["median"], 225)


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
            const back = (v) => {
              const r = P.resumeGame(d, { code: P.encode(g).replace(/^P6/, v), ended: 1, day: ARAGON_DAY }, 'daily', ARAGON_DAY);
              return [r.warning, r.game.turn, r.game.cities.length, P.encode(r.game).slice(0, 2)];
            };
            out([back('P1'), back('P3')]);
        """)
        # A saved game goes on under its own rules and is saved again under them (A445); P1, under P2's, as P2, so the
        # explorer it lacked can still be sent.
        self.assertEqual(got, [["rules", 1, 1, "P2"], ["rules", 1, 1, "P3"]])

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
            P.found(f, d.cells.find((c) => d.nameOf(c) === 'Cuenca'));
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
        self.assertRegex(got["code"], r"^P6-[0-9a-z]{6}-d3-f[0-9a-z]{3}\.f[0-9a-z]{3}\.f[0-9a-z]{3}$")  # empty turns trimmed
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
            // A code of the first version, written as it was: scripted() under P1 replays as under P2, the oldest rules kept.
            const old = scripted('P2'), p1 = P.encode(old).replace(/^P2-/, 'P1-'), r1 = P.decode(d, p1);
            out({ code, again: P.encode(r.game), same: P.score(r.game).total === P.score(g).total,
                  seen: [...r.game.seen].sort().join() === [...g.seen].sort().join(),
                  share: P.shareText(g, P.score(g), 'u').split('\\n')[0], p1Error: r1.error || null,
                  p1Same: P.score(r1.game).total === P.score(old).total, p1Share: P.shareText(old, P.score(old), 'u').split('\\n')[0] });
        """)
        self.assertRegex(got["code"], r"^P6-[0-9a-z]{6}-d3-x[0-9a-z]{3}\.f[0-9a-z]{3}\.x[0-9a-z]{3}$")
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

    def test_an_old_code_is_played_again_under_its_own_rules(self):
        # A445: P2 had no oficios, P3 none of P4's rules; their moves are the same, so the game comes back with the score
        # of its own rules, the same game played under them, and a notice. P1 (no entorno) plays as P2, the oldest kept.
        got = run("""
            const code = P.encode(scripted());
            const back = (v, as = v) => {
              const own = scripted(as), old = code.replace(/^P6/, v), r = P.decode(d, old), other = P.decode(d, old.replace(d.id, 'zzzzzz'));
              return { warning: r.warning, same: P.score(r.game).total === P.score(own).total, again: P.encode(r.game) === P.encode(own),
                       other: other.warning, total: P.score(r.game).total };
            };
            out({ legacy: P.LEGACY, p1: back('P1', 'P2'), p2: back('P2'), p3: back('P3'), p4: back('P4'), p5: back('P5'), now: P.score(scripted()) });
        """)
        for v in ("p1", "p2", "p3", "p4", "p5"):
            self.assertEqual({k: got[v][k] for k in ("warning", "same", "again", "other")},
                             {"warning": "rules", "same": True, "again": True, "other": "rules"}, v)
        self.assertEqual(got["legacy"], ["P1", "P2", "P3", "P4", "P5"])
        self.assertEqual(got["p1"]["total"], got["p2"]["total"])
        self.assertLess(got["p2"]["total"], got["p3"]["total"])  # the oficios add
        self.assertNotEqual(got["p3"]["total"], got["p4"]["total"])  # and the rules matter
        self.assertLess(got["p5"]["total"], got["p4"]["total"])  # P5's diminishing returns take points away (E762)
        now = got["now"]  # and P6's vocations add their share to the same turns (E765)
        self.assertGreater(now["vocation"]["pct"], 0)
        self.assertAlmostEqual(now["total"], got["p5"]["total"] * (1 + now["vocation"]["pct"]), delta=1)

    def test_rejections(self):
        got = run("""
            const g = scripted(), code = P.encode(g), id = d.id;
            const sea = w.raw.owner.findIndex((o) => o < 0);
            const madrid = d.cells.find((c) => d.nameOf(c) === 'Madrid');
            const z = inAragon('Zaragoza');
            const c3 = P.cellCode;
            const front = (() => { const x = P.newGame(d, 'free'); P.found(x, z); return P.frontier(x, 0); })();
            const far = d.cells.find((c) => !front.includes(c) && d.nameOf(c) === 'Cuenca');
            // A hex of Aragón on its edge, and a hex of its P3 frontier outside Aragón.
            const edge = d.cells.find((c) => d.regionOf(c) === '02' && landAround(c).some((j) => d.regionOf(j) !== '02'));
            const OUT = `f${c3(edge)}a` + c3((() => { const x = P.newGame(d, 'daily', ARAGON_DAY, 'P3'); P.found(x, edge);
              return P.frontier(x, 0).find((c) => d.regionOf(c) !== '02'); })());
            const tries = {
              notLand: `${P.VERSION}-${id}-l-f${c3(sea)}`,
              outside: `${P.VERSION}-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
              offFrontier: `${P.VERSION}-${id}-l-f${c3(z)}a${c3(far)}`,
              fourth: `${P.VERSION}-${id}-l-f${c3(z)}.f${c3(inAragon('Jaca'))}.f${c3(inAragon('Teruel'))}.f${c3(madrid)}`,
              tooMany: `${P.VERSION}-${id}-l-` + Array(11).fill('').join('.'),
              junk: 'hola',
              broken: `P1-${id}-l-f12`,
              version: code.replace(/^P6/, 'P7'),
              p1Explore: `P1-${id}-d${ARAGON_DAY}-x${c3(z)}`,
              exploreAndFound: `P3-${id}-d${ARAGON_DAY}-x${c3(z)}f${c3(z)}`, // before E729 a trip was the whole turn
              foundAndExplore: `${P.VERSION}-${id}-d${ARAGON_DAY}-f${c3(z)}x${c3(far)}`,
              twoExplores: `${P.VERSION}-${id}-d${ARAGON_DAY}-x${c3(z)}x${c3(inAragon('Teruel'))}`,
              exploreFar: `${P.VERSION}-${id}-l-f${c3(z)}.x${c3(far)}`,
              oldIllegal: `P1-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
              // E725: Zaragoza's border hex outside Aragón, a pick the daily game refuses since P4 and P3 allowed.
              outsidePick: `${P.VERSION}-${id}-d${ARAGON_DAY}-${OUT}`,
              exploreAfterPick: `${P.VERSION}-${id}-d${ARAGON_DAY}-f${c3(z)}.a${c3(front[0])}x${c3(far)}`,
            };
            const res = Object.fromEntries(Object.entries(tries).map(([k, c]) => [k, P.decode(d, c).error || null]));
            const legal = { exploreThenFound: P.decode(d, `${P.VERSION}-${id}-d${ARAGON_DAY}-x${c3(z)}f${c3(z)}`).error || null,
                            outsidePickP3: P.decode(d, tries.outsidePick.replace(/^P6/, 'P3')).error || null };
            const other = P.decode(d, code.replace(id, 'zzzzzz'));
            out({ res, legal, otherWarning: other.warning, otherScore: P.score(other.game).total === P.score(g).total });
        """)
        self.assertEqual(got["res"], {"notLand": "illegal", "outside": "illegal", "offFrontier": "illegal",
                                      "fourth": "illegal", "tooMany": "format", "junk": "format", "broken": "format",
                                      "version": "version", "p1Explore": "format", "exploreAndFound": "illegal",
                                      "foundAndExplore": "illegal", "twoExplores": "illegal", "exploreFar": "illegal",
                                      "oldIllegal": "illegal", "outsidePick": "illegal", "exploreAfterPick": "illegal"})
        self.assertEqual(got["legal"], {"exploreThenFound": None, "outsidePickP3": None})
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
                const coast = d.cells.find((c) => d.coastAt(c) && !z.held.has(c));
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
        self.assertIn('P.turnSpent(g) ? "" : t("game.pt.tip.pick"', hint)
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
            const l = d.lens('fiestas'), withFiesta = d.cells.filter((c) => l.labels?.[c]?.length);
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
              for (let turn = 0; turn < 6; turn++) { // measureOf: STYLES since P4, the measures per resident before
                const year = P.playYear(g), m = (c) => P.measureOf(style)(d, [c], year), pop = (c) => d.popOf(c, year);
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
        # E515: Aragón, every advisor founds its three cities in turn 1 and plays its way; measured with P4's rules (E728).
        # Under P5 (E762) the same advisors, in `now`.
        got = run("""
            const g = scripted('P4'), games = P.advisorGames(g);
            const rows = (v) => P.advisorGames(scripted(v)).map((a) => [a.key, a.score.total, a.game.cities.map((c) => c.name)]);
            const now = rows(P.VERSION), p5 = rows('P5');
            const madrid = P.newGame(d, 'free');
            P.found(madrid, d.cells.find((c) => d.nameOf(c) === 'Madrid'));
            while (!madrid.over) P.endTurn(madrid);
            const ceuta = P.newGame(d, 'free');
            P.found(ceuta, d.cells.find((c) => d.provinceOf(c).fips === '51'));
            while (!ceuta.over) P.endTurn(ceuta);
            const empty = P.newGame(d, 'free');
            while (!empty.over) P.endTurn(empty);
            out({ mine: P.score(g).total, again: P.advisorGames(g) === games, going: P.advisorGames(P.newGame(d, 'daily', 3)),
                  games: games.map((a) => ({ key: a.key, total: a.score.total, victory: a.victory, cities: a.game.cities.map((c) => c.name),
                    founded: a.game.cities.map((c) => c.founded), regions: a.game.cities.map((c) => d.regionOf(c.cell)), mode: a.game.mode, day: a.game.day })),
                  madrid: P.advisorGames(madrid).map((a) => a.game.cities.map((c) => d.regionOf(c.cell))),
                  ceuta: P.advisorGames(ceuta).map((a) => a.game.cities.length), empty: P.advisorGames(empty).length, now, p5 });
        """)
        self.assertEqual(got["now"], NOW_ADVISORS)
        self.assertEqual(got["p5"], P5_ADVISORS)
        self.assertEqual(got["mine"], 2681)
        self.assertTrue(got["again"])  # memoised per game
        self.assertEqual(got["going"], [])  # only once the game is over
        games = {a["key"]: a for a in got["games"]}
        self.assertEqual(list(games), ["land", "economy", "knowledge", "culture", "people"])
        self.assertEqual({k: a["total"] for k, a in games.items()},
                         {"land": 6964, "economy": 8369, "knowledge": 8321, "culture": 5076, "people": 8389})
        for a in games.values():
            self.assertEqual(a["founded"], [0, 0, 0])
            self.assertEqual(a["regions"], ["02"] * 3)
            self.assertEqual((a["mode"], a["day"]), ("daily", 3))
            self.assertFalse(a["victory"])
        # Counting totals (E728), Economía and Conocimiento found where Población does: Zaragoza is most of Aragón's
        # industry and R&D as well as its people.
        self.assertEqual(games["land"]["cities"], ["Esplús", "Almonacid de la Sierra", "Zaragoza"])
        for key in ("economy", "knowledge", "people"):
            self.assertEqual(games[key]["cities"], ["Zaragoza", "Zaragoza II", "Zaragoza III"], key)
        self.assertEqual(games["culture"]["cities"], ["Zaragoza", "Aínsa-Sobrarbe", "Paracuellos de Jiloca"])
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
              afterG: `${P.VERSION}-${id}-d3-f${alc}g004f${jaca}`,
              laterTurn: `${P.VERSION}-${id}-d3-f${alc}g004.f${jaca}`,
              twice: `${P.VERSION}-${id}-d3-f${alc}g004g001`,
              noCity: `${P.VERSION}-${id}-d3-g000`,
              style: `${P.VERSION}-${id}-d3-f${alc}g005`,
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
        self.assertRegex(got["code"], r"^P6-[0-9a-z]{6}-d3-f[0-9a-z]{3}g004$")
        self.assertEqual((got["score"], got["by"], got["at"]), (5325, "people", 0))  # E515, E726; 8140 before P5 (E762), 5170 before P6's vocations (E765)
        self.assertEqual(got["back"], [None, 5325, True, True])
        self.assertEqual(got["saved"], [True, 5325, "people"])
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
            const zero = { ...z.log[0], cell: d.cells.find((c) => d.nameOf(c) === 'Buendía') };
            out_.zero = [P.STYLES.land(d, [zero.cell]), P.logLine(z, zero, LANG), P.logLine(z, { ...zero, by: undefined }, LANG)];
            // A P3 game handed to Territorio replays with the measure per resident and its line (E728).
            const old = P.decode(d, P.encode((() => { const x = P.newGame(d, 'daily', ARAGON_DAY); P.found(x, inAragon('Alcañiz')); P.govern(x, 'land'); return x; })()).replace(/^P6/, 'P3')).game;
            out_.old = [P.logLine(old, old.log[0], LANG), P.styleSentence('land', old.rules), P.styleSentence('land')];
            out(out_);
        """)
        self.assertEqual(got["land"], [True, "Alcañiz gana un hexágono en Caspe, donde casi 180 vecinos trabajan en el campo o la pesca, "
                                             "por orden de Territorio."])
        self.assertEqual(got["old"][0], "Alcañiz gana un hexágono en Caspe, donde casi el 10 % de los vecinos trabaja en el campo o la "
                                        "pesca, por orden de Territorio.")
        self.assertEqual(got["old"][1:], ["Territorio busca los pueblos donde más parte de los vecinos trabaja en el campo y la pesca.",
                                          "Territorio busca los sitios donde más vecinos trabajan en el campo y la pesca."])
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
                out({ prose: [...P.prose(plain, LANG), ...P.prose(g, LANG), ...P.ADVISORS.flatMap((k) => [P.styleSentence(k), P.styleSentence(k, P.RULES.P3)])], cmp, totals,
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
        # E728: Territorio, Economía and Conocimiento count their part; the day-7 game (Castilla-La Mancha) handed to
        # Territorio from Toledo stays in the community (E725) and holds more farm workers than the same game handed to
        # Población. Under P3 they weighed it among the residents (E512).
        got = run("""
            const g = P.newGame(d, 'daily', 7);
            P.found(g, d.cells.find((c) => d.nameOf(c) === 'Toledo' && d.regionOf(c) === '08'));
            P.govern(g, 'land');
            const toledo = (key, v = P.VERSION) => { const x = P.newGame(d, 'daily', 7, v); P.found(x, d.cells.find((c) => d.nameOf(c) === 'Toledo' && d.regionOf(c) === '08'));
              P.govern(x, key); return [...P.territory(x)]; };
            const farm = (cells) => P.STYLES.land(d, cells);
            const perResident = (cells) => P.measureOf('land', P.RULES.P3)(d, cells);
            const day = (n) => { const x = P.newGame(d, 'daily', n); P.found(x, d.cells.find((c) => !P.foundError(x, c)));
              while (!x.over) P.endTurn(x); return P.advisorGames(x).map((a) => a.game.cities.map((c) => c.cell).join()); };
            out({ madrid: [...P.territory(g)].filter((c) => d.regionOf(c) === '13').length, region: g.region,
                  measured: P.STYLES.land(d, [d.cells.find((c) => d.nameOf(c) === 'Buendía')]),
                  land: farm(toledo('land')), people: farm(toledo('people')),
                  old: perResident(toledo('land', 'P3')), spain: perResident(d.cells),
                  distinct: [1, 3, 7, 13, 14].map((n) => new Set(day(n)).size) });
        """)
        self.assertEqual(got["region"], "08")
        self.assertEqual(got["madrid"], 0)
        self.assertGreater(got["land"], got["people"])  # Territorio holds more farm workers than Población
        self.assertGreater(got["old"], 2 * got["spain"])  # P3's Territorio: twice Spain's share of section A or more
        self.assertEqual(got["measured"], 0)  # Buendía's sections are all estimated (E374): no measure
        self.assertEqual(got["distinct"], [5, 3, 5, 4, 4])  # five advisors, their sets of founding sites: totals meet in the big towns

    def test_founding_voices(self):
        # Each advisor says a line once per game, and two cities with one name keep their own voices.
        got = run("""
            const docs = P.ADVISORS.map((key) => ({ key, doc: load(`consejeros_${key}`) }));
            const lines = (g) => P.foundingVoices(docs, g.cities, d.stateOf);
            const madrid = P.newGame(d, 'daily', 14);
            P.found(madrid, d.cells.find((c) => !P.foundError(madrid, c)));
            P.govern(madrid, 'people');
            const day1 = P.newGame(d, 'daily', 1);
            P.found(day1, d.cells.find((c) => !P.foundError(day1, c)));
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
const in9 = (n, region) => d9.cells.find((c) => d9.nameOf(c) === n && (region == null || d9.regionOf(c) === region));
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
                  parts: P.partsOf(d9), normal: P.partsOf(d), p4: P.partsOf(d, P.RULES.P4), play: P.playYear(played9()),
                  vocation: [P.score(played9()).vocation, P.score(played9()).parts.vocation] });
        """)
        self.assertEqual(got["years"], [1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991])
        self.assertEqual(got["today"], 2016)  # today's game keeps its years
        self.assertEqual((got["scenario"], got["parts"], got["play"]), ("1900", ["growth"], 1991))
        self.assertEqual(got["normal"], ["food", "production", "science", "culture", "people", "entorno", "oficios", "diminish", "vocation"])
        self.assertEqual(got["vocation"], [None, 0])  # a scenario's cities have no vocation (E765)
        self.assertEqual(got["p4"], got["normal"][:-2])  # the diminishing returns are P5's (E762), the vocations P6's (E765)

    def test_only_the_growth_scores(self):
        # A447: each hex scores, every turn, its share of Spain in the last census minus its share in the first; under
        # P3 a city scored its residents' share of each census.
        got = self.run9("""
            const g = played9(), s = P.score(g), old = P.decode(d9, P.encode(g).replace(/^P6/, 'P3')).game;
            const madrid1900 = P.perMyriad(P.territoryYields(d9, P.ring(P.newGame(d9, 'free'), in9('Madrid')), 1900).people, d9.spainPop(1900));
            const all = Object.fromEntries(d9.part.years.map((y) => [y, P.perMyriad(P.territoryYields(d9, d9.cells, y).people, d9.spainPop(y))]));
            const share = (cells, y) => P.perMyriad(P.territoryYields(d9, cells, y).people, d9.spainPop(y));
            const madrid = g.cities[0].cells, byHand = share(madrid, 1991) - share(madrid, 1900);
            const emptied = d9.cells.find((c) => P.growthOf(d9, c) < 0);
            out({ parts: s.parts, total: s.total, last: g.points[9][0], byHand, madrid1900, all,
                  oldParts: P.score(old).parts, oldFirst: old.points[0][0].people,
                  placed: Object.fromEntries(d9.part.years.map((y) => [y, d9.part.placed[y] / d9.part.spain_pop[y]])),
                  victory: P.heritageVictory(g), entorno: P.entornoGain(g, [P.frontier(g, 0)[0]]),
                  emptied: [P.growthOf(d9, emptied), P.hexGain(P.newGame(d9, 'free'), emptied)] });
        """)
        for k in ("food", "production", "science", "culture", "entorno", "people"):
            self.assertEqual(got["parts"][k], 0, k)
        self.assertGreater(got["parts"]["growth"], 0)
        self.assertEqual(got["total"], round(got["parts"]["growth"]))
        self.assertAlmostEqual(got["last"]["growth"], got["byHand"], places=9)  # Madrid's last turn by hand
        self.assertLess(got["emptied"][0], 0)  # a hex that emptied takes points off, and its label says so
        self.assertAlmostEqual(got["emptied"][0], got["emptied"][1], places=9)
        self.assertEqual(got["oldParts"]["growth"], 0)  # P3 scored the residents
        self.assertGreater(got["oldParts"]["people"], 0)
        self.assertGreater(got["oldFirst"], got["madrid1900"])  # P3: Madrid's first turn, its ring and first border hex
        # Madrid's unit of 1900 (540,109 residents and the 12 municipalities it took in by 1960) is spread over all its
        # hexes by today's Padrón weights: the seven of the ring hold about a third of it.
        self.assertGreater(got["madrid1900"], 50)
        for y, share in got["all"].items():  # all of Spain is the share of its residents placed on the map
            self.assertAlmostEqual(share, 1e4 * got["placed"][y], delta=0.5, msg=y)
            self.assertGreater(got["placed"][y], 0.99, y)
        self.assertEqual(got["victory"], {"won": False, "classes": [], "need": 3})
        self.assertEqual(got["entorno"], 0)

    def test_a_city_grows_by_the_most_growth(self):
        # A447: the default border hex is the one that grew most, the figure its label shows; under P3, the one with
        # the most residents in the turn's census.
        got = self.run9("""
            const play = (v) => {
              const g = P.newGame(d9, 'free', null, v);
              P.found(g, in9('Madrid'));
              const year = P.playYear(g), front = P.frontier(g, 0), by = (f) => front.reduce((b, c) => (f(c) > f(b) ? c : b), front[0]);
              return { default: P.growth(g)[0].cell, growth: by((c) => P.growthOf(d9, c)), people: by((c) => d9.popOf(c, year)),
                       label: by((c) => P.hexGain(g, c, 0)), log: (P.endTurn(g), P.logLine(g, g.log[0], LANG)) };
            };
            out({ p4: play('P4'), p3: play('P3'), style: [P.defaultStyle(d9), P.defaultStyle(d9, P.RULES.P3)], normal: P.defaultStyle(d) });
        """)
        self.assertEqual(got["p4"]["default"], got["p4"]["growth"])
        self.assertEqual(got["p4"]["label"], got["p4"]["growth"])  # the label with the most is the default
        self.assertEqual(got["p4"]["log"], "Madrid gana el hexágono vecino que más creció.")
        self.assertEqual(got["p3"]["default"], got["p3"]["people"])
        self.assertEqual((got["style"], got["normal"]), (["growth", "people"], "culture"))

    def test_a_hex_that_lost_share_is_not_said_to_grow(self):
        # A447: when every border hex left to a city lost share of Spain, the default takes the one that lost least,
        # and its log line says so instead of «que más creció».
        for lang in ("es", "en"):
            got = self.run9("""
                const site = d9.cells.find((c) => {
                  const g = P.newGame(d9, 'free');
                  return !P.found(g, c) && P.frontier(g, 0).every((x) => P.growthOf(d9, x) <= 0) && P.frontier(g, 0).length;
                });
                const g = P.newGame(d9, 'free');
                P.found(g, site);
                P.endTurn(g);
                const e = g.log[0];
                out({ growth: P.growthOf(d9, e.cell), why: e.why.kind, line: P.logLine(g, e, LANG), name: g.cities[0].name });
            """, lang)
            self.assertLessEqual(got["growth"], 0)
            self.assertEqual(got["why"], "leastLoss")
            self.assertEqual(got["line"], {"es": f"{got['name']} gana el hexágono vecino que menos parte de España perdió: ninguno de los que le quedaban la ganó.",
                                           "en": f"{got['name']} gains the neighbouring hex that lost the least share of Spain: none of those left to it gained any."}[lang])
            self.assertEqual(copy.web_problems(got["line"], lang), [])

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
            self.assertRegex(got["share"].splitlines()[2], r"^📈 -?\d+$")  # the one part that scores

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
        self.assertRegex(got["code"], r"^P6-[0-9a-z]{6}-l-")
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
        PT.found(free9, d9.cells.find((c) => d9.nameOf(c) === 'Madrid'));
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
            PT.found(today, dd.cells.find((c) => dd.nameOf(c) === 'Madrid'));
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
            for (const c of d9.cells) { if (h.click(c) && JSON.parse(stored('partida1900') || '{}').daily?.code?.includes('f')) break; }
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
            for (const c of d9.cells) if (!PT.foundError(sg, c)) { PT.found(sg, c); break; }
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
            const cells = rd.cells.filter((_, k) => k % 5 === 0);
            P.resourcesIn(rd, cells);
            cells.forEach((c) => { rd.patrimonio(c); P.reason(rd, c, 2016); });
            out({ asked: [...asked].sort(), ids: [...P.LENS_IDS] });
        """)
        self.assertGreater(len(got["asked"]), 4)
        self.assertEqual(sorted(set(got["asked"]) - set(got["ids"])), [])


if __name__ == "__main__":
    unittest.main()
