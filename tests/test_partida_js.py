"""«Tres ciudades» (web/js/ext/game/partida.js; DECISIONS A130-A134, E373-E382): the yields of two hexes worked by hand
from INE's rows, the ‱ over all of Spain, the daily community, growth, the score, the game code, the advisors'
lines and the copy rules of every sentence. Run with node on sites/es/data; skipped without it."""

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
const d = P.partidaData({ w, part, people: hab.people, lenses, wonders: load('wonders').wonders, resources: load('resources'),
                          states: load('states'), nation });
const inAragon = (n) => d.part.cells.find((c) => d.nameOf(c) === n && d.regionOf(c) === '02');
const ARAGON_DAY = 3; // dailyRegion(3) is Aragón (see DailyTest)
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


@unittest.skipUnless(G.NODE, "node is not installed")
class ScoreTest(unittest.TestCase):
    def test_the_score_adds_up_its_turns(self):
        got = run("""
            const g = scripted(), s = P.score(g);
            const byHand = g.points.reduce((sum, turn) => sum + turn.reduce((a, pp) => a + P.turnPoints(pp), 0), 0);
            // Turn 10 (2025) of Zaragoza by hand: its yields' ‱ and its residents' ‱ of the Padrón 2025.
            const z = g.cities[2], y = P.territoryYields(d, z.cells, 2025);
            const last = P.YIELDS.reduce((a, k) => a + 1e4 * y[k] / nation[k], 0) + 1e4 * y.people / d.spainPop(2025);
            out({ total: s.total, byHand, turns: g.points.length, last, lastModel: P.turnPoints(g.points[9][2]),
                  first: g.points[0].length, parts: s.parts, cities: s.cities.map((c) => c.total) });
        """)
        self.assertEqual(got["turns"], 10)
        self.assertEqual(got["total"], round(got["byHand"]))
        self.assertAlmostEqual(got["last"], got["lastModel"], places=6)
        self.assertEqual(got["first"], 1)  # only Alcañiz scored in 2016
        self.assertAlmostEqual(sum(got["parts"].values()), sum(got["cities"]), places=6)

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
        self.assertRegex(got["code"], r"^P1-[0-9a-z]{6}-d3-f[0-9a-z]{3}\.f[0-9a-z]{3}\.f[0-9a-z]{3}$")  # empty turns trimmed
        self.assertEqual(got["fagain"], got["fc"])
        self.assertTrue(got["fsame"])
        self.assertRegex(got["fc"], r"-l-f...a...\.f...b...$")
        self.assertEqual(got["hagain"], got["hc"])
        self.assertEqual((got["hturn"], got["hover"]), (2, False))
        self.assertEqual(got["digits"], 3)
        self.assertTrue(got["max"])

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
              notLand: `P1-${id}-l-f${c3(sea)}`,
              outside: `P1-${id}-d${ARAGON_DAY}-f${c3(madrid)}`,
              offFrontier: `P1-${id}-l-f${c3(z)}a${c3(far)}`,
              fourth: `P1-${id}-l-f${c3(z)}.f${c3(inAragon('Jaca'))}.f${c3(inAragon('Teruel'))}.f${c3(madrid)}`,
              tooMany: `P1-${id}-l-` + Array(11).fill('').join('.'),
              junk: 'hola',
              broken: `P1-${id}-l-f12`,
              version: code.replace(/^P1/, 'P2'),
            };
            const res = Object.fromEntries(Object.entries(tries).map(([k, c]) => [k, P.decode(d, c).error || null]));
            const other = P.decode(d, code.replace(id, 'zzzzzz'));
            out({ res, otherWarning: other.warning, otherScore: P.score(other.game).total === P.score(g).total });
        """)
        self.assertEqual(got["res"], {"notLand": "illegal", "outside": "illegal", "offFrontier": "illegal",
                                      "fourth": "illegal", "tooMany": "format", "junk": "format", "broken": "format",
                                      "version": "version"})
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
                out({ prose: [...P.prose(g, LANG), P.previewSentence(f, inAragon('Teruel'), LANG), P.verdict(P.newGame(d, 'free'))],
                      exact, share: P.shareText(g, s, 'https://x/#juego=partida') });
            """, lang)
            self.assertGreater(len(got["prose"]), 30)
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            for n in got["exact"]:  # the exact residents only in the fold
                written = f"{n:,}".replace(",", "." if lang == "es" else ",")
                self.assertFalse(any(written in t for t in got["prose"]), written)
            # The share text names no place (E246).
            self.assertNotRegex(got["share"], r"Zaragoza|Jaca|Alcañiz|Arag")

    def test_the_panel_writes_its_sentences_through_the_model(self):
        src = (GAME / "partidaPanel.js").read_text()
        for fn in ("P.citySentences", "P.logLine", "P.verdict", "P.previewSentence"):
            self.assertIn(fn, src)
        self.assertNotIn("game.pt.s.", src)  # every sentence key is the model's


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


if __name__ == "__main__":
    unittest.main()
