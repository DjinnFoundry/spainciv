"""The ranks of «Tres ciudades» (web/js/ext/game/rango.js; DECISIONS A346-A348, E656-E658), run with node on Spain's
data: the strict cuts, the ladder of the scripted game in Aragón, the residents against territoryYields, the turn of
each change, the border hexes that promote a city against a brute force, an unknown site, the score untouched, a
decoded code, a demotion, the copy rules and the share line; then the panel's hooks (rangoPanel.js) inside
partidaPanel.js on a stand-in map: the card, the fold, the «▲» labels, the log and the rules. Skipped without node."""

import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import test_game_js as G
from tests import test_partida_js as PT
from tests import test_partida_mejor_js as MJ

GAME = ROOT / "web" / "js" / "ext" / "game"

PRELUDE = PT.PRELUDE + """
const R = await import('./web/js/ext/game/rango.js');
const rd = R.rangoData(load('rangos'));
// The residents of `cells` in `year`, as the city card counts them.
const people = (cells, year) => P.territoryYields(d, cells, year).people;
"""


def run(body, lang="es"):
    return G.run(body, lang, PRELUDE)


@unittest.skipUnless(G.NODE, "node is not installed")
class LadderTest(unittest.TestCase):
    def test_the_cuts_are_strict(self):
        # «población superior a 5.000 habitantes»: 5000 is still an aldea.
        got = run("out([0, 5000, 5001, 20000, 20001, 50000, 50001, 4e6].map((n) => R.rankOf(rd, n)));")
        self.assertEqual(got, [0, 0, 1, 1, 2, 2, 3, 3])

    def test_the_scripted_game(self):
        # Alcañiz 2016, Jaca 2017, Zaragoza 2018, every border by default (measured on 4 December 2026, Padrón 2016-2025).
        got = run("""
            const g = scripted();
            out({ ladders: g.cities.map((_, k) => R.ladder(rd, g, k)), short: g.cities.map((_, k) => R.shortOf(rd, g, k)),
                  sentences: g.cities.map((_, k) => R.citySentence(rd, g, k)), changes: R.changes(rd, g),
                  check: g.cities.map((c, k) => R.ladder(rd, g, k).map((l) => people(
                    l.turn == null ? c.cells.slice(0, c.start) : R.cellsAt(g, k, l.turn), l.year))),
                  points: g.points.map((turn) => turn.map((p) => p.people)),
                  shares: g.points.map((turn, t) => turn.map((_, k) => P.perMyriad(people(R.cellsAt(g, k, t), P.yearOf(t)), d.spainPop(P.yearOf(t))))) });
        """)
        ranks = [[l["rank"] for l in lad] for lad in got["ladders"]]
        self.assertEqual(ranks[0], [1] * 7 + [2] * 4)  # Alcañiz: villa, ciudad from 2022
        self.assertEqual(ranks[1], [1] * 10)  # Jaca: villa all game
        self.assertEqual(ranks[2], [3] * 9)  # Zaragoza: urbe from its founding
        last = [lad[-1] for lad in got["ladders"]]
        self.assertEqual([(l["year"], l["people"]) for l in last], [(2025, 21654), (2025, 19495), (2025, 391294)])
        self.assertEqual(got["short"], [{"n": 28347, "rank": 3}, {"n": 506, "rank": 2}, None])
        self.assertEqual(got["sentences"][1], "Jaca está a más de 500 vecinos de ser ciudad.")
        self.assertIsNone(got["sentences"][2])  # an urbe has nothing to climb
        self.assertEqual(got["changes"], [{"turn": 6, "k": 0, "from": 1, "to": 2}])
        # The ladder's residents are the city card's (territoryYields) for the cells and year of each turn…
        self.assertEqual([[l["people"] for l in lad] for lad in got["ladders"]], got["check"])
        # …and cellsAt is the territory the turn scored: its ‱ of residents is the one in game.points.
        for turn, shares in zip(got["points"], got["shares"]):
            self.assertEqual(turn, shares[:len(turn)])

    def test_each_log_line_falls_on_its_turn(self):
        got = run("""
            const g = scripted();
            out({ log: R.logLines(rd, g), ladders: g.cities.map((_, k) => R.ladder(rd, g, k)) });
        """)
        self.assertEqual(got["log"], [{"turn": 6, "text": "Alcañiz sube a ciudad: la ley le pide protección civil, "
                                       "atención social inmediata, bomberos e instalaciones deportivas."}])
        lad = got["ladders"][0]
        at = next(i for i, l in enumerate(lad) if l["turn"] == 6)
        self.assertEqual((lad[at - 1]["rank"], lad[at]["rank"]), (1, 2))

    def test_promotes_against_a_brute_force(self):
        # Every border hex of every city, on each turn of a free game founded on cities just under a cut.
        got = run("""
            const g = P.newGame(d, 'free'), rows = [];
            P.found(g, inAragon('Jaca'));
            P.endTurn(g);
            P.found(g, inAragon('Alcañiz'));
            for (let turn = 1; turn < 9; turn++) {
              const year = P.playYear(g);
              g.cities.forEach((c, k) => {
                const now = R.rankOf(rd, people(c.cells, year));
                for (const cell of P.frontier(g, k)) {
                  const after = R.rankOf(rd, people([...c.cells, cell], year));
                  rows.push({ want: after > now ? after : null, got: R.promotes(rd, g, k, cell), line: R.growLine(rd, g, k, cell) });
                }
              });
              P.endTurn(g);
            }
            out(rows);
        """)
        self.assertGreater(len(got), 50)
        self.assertTrue(any(r["want"] is not None for r in got))  # some hex carries a city over a cut
        for r in got:
            self.assertEqual(r["got"], r["want"])
            self.assertEqual(r["line"] is not None, r["want"] is not None)

    def test_an_unknown_site_shows_no_rank(self):
        got = run("""
            const g = P.newGame(d, 'free'), z = inAragon('Zaragoza');
            const unknown = d.part.cells.find((c) => !P.siteKnown(g, c) && P.foundError(g, c) === null);
            out({ known: P.siteKnown(g, z), z: R.siteRank(rd, g, z), zLine: R.siteLine(rd, g, z),
                  unknown: unknown == null ? 'none' : R.siteRank(rd, g, unknown), line: unknown == null ? 'none' : R.siteLine(rd, g, unknown) });
        """)
        if got["unknown"] == "none":
            self.skipTest("every site is known at the start of a free game")
        self.assertIsNone(got["unknown"])
        self.assertIsNone(got["line"])
        if got["known"]:
            self.assertEqual(got["z"], 3)
            self.assertEqual(got["zLine"], "Nacería como urbe.")

    def test_the_rank_changes_no_score_and_no_code(self):
        got = run("""
            const a = scripted(), before = P.score(a), code = P.encode(a);
            a.cities.forEach((_, k) => { R.ladder(rd, a, k); R.shortOf(rd, a, k); R.cityLine(rd, a, k); });
            R.logLines(rd, a); R.shareLine(rd, a); R.prose(rd, a);
            out({ same: JSON.stringify(P.score(a)) === JSON.stringify(before) && JSON.stringify(before) === JSON.stringify(P.score(scripted())),
                  code: P.encode(a) === code, version: P.VERSION });
        """)
        self.assertEqual(got, {"same": True, "code": True, "version": "P2"})

    def test_a_decoded_code_climbs_the_same_ladder(self):
        got = run("""
            const g = scripted(), back = P.decode(d, P.encode(g)).game;
            const ladders = (x) => x.cities.map((_, k) => R.ladder(rd, x, k));
            out({ same: JSON.stringify(ladders(back)) === JSON.stringify(ladders(g)), log: R.logLines(rd, back).length });
        """)
        self.assertEqual(got, {"same": True, "log": 1})

    def test_a_demotion(self):
        # A Padrón made up for the test: every hex of the territory loses half its residents from 2020 on.
        for lang, want in (("es", "Zaragoza baja a "), ("en", "Zaragoza drops to ")):
            got = run("""
                const z = Object.create(d);
                z.popOf = (c, year) => (year >= 2020 ? Math.floor(d.popOf(c, year) / 50) : d.popOf(c, year));
                const g = P.newGame(z, 'free');
                P.found(g, inAragon('Zaragoza'));
                while (!g.over) P.endTurn(g);
                out({ changes: R.changes(rd, g), log: R.logLines(rd, g), share: R.shareLine(rd, g) });
            """, lang)
            self.assertTrue(got["changes"])
            self.assertTrue(all(c["to"] < c["from"] for c in got["changes"]))
            self.assertEqual(got["changes"][0]["turn"], 4)  # 2020
            self.assertTrue(got["log"][0]["text"].startswith(want), got["log"][0]["text"])
            self.assertIsNone(got["share"])  # a demotion is no promotion


@unittest.skipUnless(G.NODE, "node is not installed")
class CopyTest(unittest.TestCase):
    def test_every_sentence_passes_the_copy_rules(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), f = P.newGame(d, 'free');
                P.found(f, inAragon('Jaca'));
                P.found(f, inAragon('Zaragoza'));
                const sites = d.part.cells.filter((c) => P.siteKnown(f, c) && P.foundError(f, c) === null).slice(0, 30);
                out({ prose: [...R.prose(rd, g), ...R.prose(rd, f), ...sites.map((c) => R.siteLine(rd, f, c))].filter(Boolean),
                      rules: R.rules(rd), share: R.shareLine(rd, g) });
            """, lang)
            self.assertGreater(len(got["prose"]), 6)
            for text in got["prose"]:
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
            for text in got["rules"]:  # the rules fold carries the exact cuts (A129)
                self.assertEqual(copy.fold_problems(text, lang), [], (lang, text))
            self.assertEqual(got["share"], f"🏘️ 1 {'ascenso' if lang == 'es' else 'promotion'}")
            self.assertNotRegex(got["share"], r"Zaragoza|Jaca|Alcañiz|Arag")

    def test_a_game_without_promotions_shares_no_line(self):
        self.assertIsNone(run("""
            const g = P.newGame(d, 'free');
            P.found(g, inAragon('Zaragoza'));
            while (!g.over) P.endTurn(g);
            out(R.shareLine(rd, g));
        """))
        self.assertIsNone(run("out(R.shareLine(rd, P.newGame(d, 'free')));"))

    def test_english_ranks_and_lists(self):
        got = run("const g = scripted(); out({ line: R.cityLine(rd, g, 1), short: R.citySentence(rd, g, 1), log: R.logLines(rd, g)[0].text });", "en")
        self.assertEqual(got["line"], "Rank: town · public park, public library, and waste treatment")
        self.assertEqual(got["short"], "Jaca is over 500 residents short of being a city.")
        self.assertTrue(got["log"].startswith("Alcañiz becomes a city: the law asks it for civil protection"))


# The tab in node (test_partida_mejor_js.PANEL) with the ranks' section loaded as loadPartida loads it.
PANEL = MJ.PANEL + """
const { rangoSection } = await import('./web/js/ext/game/rangoPanel.js');
const R = await import('./web/js/ext/game/rango.js');
const rd = R.rangoData(load('rangos'));
d.rango = rangoSection(app, d, load('rangos'));
let tab = null;
// The labels the overlay paints, as drawn.
function labels() {
  const drawn = [];
  const ctx = { save: noop, restore: noop, setLineDash: noop, beginPath: noop, fill: noop, stroke: noop, arc: noop,
    fillText: (s) => drawn.push(s), strokeText: noop, createPattern: () => ({ setTransform: noop }) };
  layer.draw(ctx, { scale: 50 });
  return drawn;
}
// The scripted game played through the tab (each city founded with a click, then «Fin del turno»), to turn `turn`.
function play(turn = P.TURNS) {
  for (const name of ['Alcañiz', 'Jaca', 'Zaragoza']) {
    tab.click(inAragon(name), {});
    el.find('.pt-end-turn').onclick();
  }
  for (let n = 3; n < turn; n++) el.find('.pt-end-turn').onclick();
}
// The preview's text once the pointer is over `cell`: a hover fills the box in place.
function hoverText(cell) {
  const box = el.find('.pt-preview');
  box.querySelectorAll ||= () => [];
  tab.hover(cell);
  return (box.innerHTML || '').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
}
"""


@unittest.skipUnless(G.NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    def panel(self, body, lang="es"):
        return MJ.run(PANEL + body, lang)

    def test_the_card_the_fold_the_log_and_the_rules(self):
        for lang, want in (("es", ("Rango: villa", "Jaca está a", "Para ser ciudad", "Alcañiz sube a ciudad", "Rango (regla del juego).")),
                           ("en", ("Rank: town", "Jaca is", "To be a city", "Alcañiz becomes a city", "Rank (a game rule)."))):
            got = self.panel("""
                store.clear();
                tab = tabOn(ARAGON_DAY);
                play();
                finish();
                out({ text: text(), html: el.innerHTML });
            """, lang)
            for w in want:
                self.assertIn(w, got["text"], (lang, w))
            self.assertIn("«c) En los Municipios con población superior a 20.000 habitantes", got["text"])  # Alcañiz's paragraph
            self.assertIn('href="https://www.boe.es/buscar/act.php?id=BOE-A-1985-5392#a26"', got["html"])
            # Newest first: the line of 2022 comes before that year's hexes, so it reads after them.
            log = re.findall(r"<li><span class=\"muted\">(\d{4})</span> ([^<]*)</li>", got["html"])
            at = next(i for i, (_, text) in enumerate(log) if text.startswith(want[3]))
            self.assertEqual(log[at][0], "2022")
            self.assertEqual({y for y, _ in log[:at]}, {"2023", "2024", "2025"})
            self.assertEqual(log[at + 1][0], "2022")

    def test_a_known_site_says_its_rank(self):
        # Alcañiz founded, then the explorer sent where its trip makes a site known (E500): on the next turn that site's
        # preview says the rank a city founded there would start with; Zaragoza, still unknown, says none.
        got = self.panel("""
            store.clear();
            tab = tabOn(ARAGON_DAY);
            tab.click(inAragon('Alcañiz'), {});
            el.find('.pt-end-turn').onclick();
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            P.found(g, inAragon('Alcañiz'));
            P.endTurn(g);
            let target = -1, site;
            for (const c of P.reach(g)) {
              const trial = P.decode(d, P.encode(g), { ended: g.turn }).game;
              P.explore(trial, c);
              P.endTurn(trial); // a trip spends the turn: the site can be founded on the next
              site = d.part.cells.find((x) => P.siteKnown(trial, x) && P.foundError(trial, x) === null);
              if (site != null) { target = c; P.explore(g, c); P.endTurn(g); break; }
            }
            el.find('.pt-explore').onclick();
            tab.click(target, {});
            el.find('.pt-end-turn').onclick();
            out({ target, unknown: hoverText(inAragon('Zaragoza')), known: hoverText(site), rank: rd.ranks[R.siteRank(rd, g, site)].name });
        """)
        self.assertGreaterEqual(got["target"], 0)
        self.assertNotIn("Nacería", got["unknown"])
        self.assertIn(f"Nacería como {got['rank']}.", got["known"])

    def test_the_marks_and_the_previews_while_playing(self):
        # The scripted game played through the tab up to its last turn (2025), then Jaca selected: the border labels
        # with a «▲» are the hexes that carry it over 20,000, and hovering one says so.
        got = self.panel("""
            store.clear();
            tab = tabOn(ARAGON_DAY);
            play(9);
            // The same game, built by hand, to know the answer.
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            for (const name of ['Alcañiz', 'Jaca', 'Zaragoza']) { P.found(g, inAragon(name)); P.endTurn(g); }
            while (g.turn < 9) P.endTurn(g);
            tab.click(inAragon('Jaca'), {}); // a held hex: selects its city
            const drawn = labels(), border = P.frontier(g, 1);
            const want = border.filter((c) => R.promotes(rd, g, 1, c) != null);
            const hovered = want.length ? hoverText(want[0]) : '';
            const plain = border.find((c) => R.promotes(rd, g, 1, c) == null);
            const other = plain != null ? hoverText(plain) : '';
            out({ turn: g.turn, border: border.length, want: want.length, marked: drawn.filter((s) => s.endsWith(' ▲')).length,
                  labelled: drawn.length, hovered, other });
        """)
        self.assertEqual(got["turn"], 9)
        self.assertGreater(got["want"], 0)  # some hex takes Jaca over 20,000 in 2025
        self.assertLess(got["want"], got["border"])
        self.assertGreaterEqual(got["labelled"], got["border"])
        self.assertEqual(got["marked"], got["want"])
        self.assertIn("Con este hexágono, Jaca sube a ciudad.", got["hovered"])
        self.assertNotIn("sube a ciudad", got["other"])


@unittest.skipUnless(G.NODE, "node is not installed")
class LoadTest(unittest.TestCase):
    def test_the_ranks_come_only_with_their_data_file(self):
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn('country().data?.includes("rangos")', src)
        self.assertIn('import("./rangoPanel.js").catch(() => null)', src)  # a failed load leaves the tab as it was
        self.assertIn("const sections = [data.recetario, data.rango].filter(Boolean);", src)
        self.assertFalse((ROOT / "web" / "data" / "rangos.json").exists())  # the US has no such file


class RenderingTest(unittest.TestCase):
    def test_the_ranks_draw_no_layer_of_their_own(self):
        # A346: the «▲» goes in the labels the tab already draws; no overlay, static layer or repaint (A18, A26).
        for f in GAME.glob("rango*.js"):
            src = f.read_text()
            for call in ("registerOverlay", "registerStaticLayer", "invalidate", "requestDraw"):
                self.assertNotIn(call, src, (f.name, call))
        src = (GAME / "partidaPanel.js").read_text()
        body = re.search(r"function build\(\) \{(.*?)\n  \}", src, re.S).group(1)
        self.assertIn('" ▲"', body)


if __name__ == "__main__":
    unittest.main()
