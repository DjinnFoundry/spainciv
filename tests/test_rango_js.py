"""The ranks of «Tres ciudades» (web/js/ext/game/rango.js; DECISIONS A346-A348, E656-E658), run with node on Spain's
data: the strict cuts, the ladder of the scripted game in Aragón, the residents against territoryYields, the turn of
each change, the border hexes that promote a city against a brute force, an unknown site, the score untouched, a
decoded code, a demotion, cities named after a municipality larger or far smaller than their territory, the copy rules
and the share line; then the panel's hooks (rangoPanel.js) inside partidaPanel.js on a stand-in map: the card, the
fold, the plain labels and the tooltip, the log, the rules and the recetario beside the ranks. Skipped without node."""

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
                  shares: g.points.map((turn, t) => turn.map((_, k) => Math.sqrt(P.perMyriad(people(R.cellsAt(g, k, t), P.yearOf(t)), d.spainPop(P.yearOf(t)))))) });
        """)
        ranks = [[l["rank"] for l in lad] for lad in got["ladders"]]
        self.assertEqual(ranks[0], [1] * 7 + [2] * 4)  # Alcañiz: villa, ciudad from 2022
        self.assertEqual(ranks[1], [1] * 10)  # Jaca: villa all game
        self.assertEqual(ranks[2], [3] * 9)  # Zaragoza: urbe from its founding
        last = [lad[-1] for lad in got["ladders"]]
        self.assertEqual([(l["year"], l["people"]) for l in last], [(2025, 21654), (2025, 19495), (2025, 391294)])
        self.assertEqual(got["short"], [{"n": 28347, "rank": 3}, {"n": 506, "rank": 2}, None])
        self.assertEqual(got["sentences"][1], "Jaca está a más de 500 vecinos del rango de ciudad.")
        self.assertIsNone(got["sentences"][2])  # an urbe has nothing to climb
        self.assertEqual(got["changes"], [{"turn": 6, "k": 0, "from": 1, "to": 2}])
        # The ladder's residents are the city card's (territoryYields) for the cells and year of each turn…
        self.assertEqual([[l["people"] for l in lad] for lad in got["ladders"]], got["check"])
        # …and cellsAt is the territory the turn scored: the square root of its ‱ of residents (E726) is game.points'.
        for turn, shares in zip(got["points"], got["shares"]):
            self.assertEqual(turn, shares[:len(turn)])

    def test_each_log_line_falls_on_its_turn(self):
        got = run("""
            const g = scripted();
            out({ log: R.logLines(rd, g), ladders: g.cities.map((_, k) => R.ladder(rd, g, k)) });
        """)
        self.assertEqual(got["log"], [{"turn": 6, "text": "Alcañiz sube al rango de ciudad: la ley le pide protección "
                                       "civil, evaluación y atención social, bomberos e instalaciones deportivas."}])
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
            self.assertEqual(got["zLine"], "Nacería con rango de urbe.")

    def test_the_rank_changes_no_score_and_no_code(self):
        got = run("""
            const a = scripted(), before = P.score(a), code = P.encode(a);
            a.cities.forEach((_, k) => { R.ladder(rd, a, k); R.shortOf(rd, a, k); R.cityLine(rd, a, k); });
            R.logLines(rd, a); R.shareLine(rd, a); R.prose(rd, a);
            out({ same: JSON.stringify(P.score(a)) === JSON.stringify(before) && JSON.stringify(before) === JSON.stringify(P.score(scripted())),
                  code: P.encode(a) === code, version: P.VERSION });
        """)
        self.assertEqual(got, {"same": True, "code": True, "version": "P4"})

    def test_a_decoded_code_climbs_the_same_ladder(self):
        got = run("""
            const g = scripted(), back = P.decode(d, P.encode(g)).game;
            const ladders = (x) => x.cities.map((_, k) => R.ladder(rd, x, k));
            out({ same: JSON.stringify(ladders(back)) === JSON.stringify(ladders(g)), log: R.logLines(rd, back).length });
        """)
        self.assertEqual(got, {"same": True, "log": 1})

    def test_a_demotion(self):
        # A Padrón made up for the test: every hex of the territory loses half its residents from 2020 on.
        want = {"es": "Zaragoza baja al rango de villa: con menos vecinos, la ley ya no le pide protección civil, "
                      "evaluación y atención social, bomberos, instalaciones deportivas, transporte urbano y medio "
                      "ambiente urbano.",
                "en": "Zaragoza drops to town rank: with fewer residents, the law no longer requires civil protection, "
                      "social needs assessment and care, a fire service, public sports facilities, urban public "
                      "transport, and care of the urban environment."}
        for lang in ("es", "en"):
            got = run("""
                const z = Object.create(d);
                z.popOf = (c, year) => (year >= 2020 ? Math.floor(d.popOf(c, year) / 50) : d.popOf(c, year));
                const g = P.newGame(z, 'free');
                P.found(g, inAragon('Zaragoza'));
                while (!g.over) P.endTurn(g);
                out({ changes: R.changes(rd, g), log: R.logLines(rd, g), share: R.shareLine(rd, g), card: R.changeSentence(rd, g, 0) });
            """, lang)
            self.assertTrue(got["changes"])
            self.assertTrue(all(c["to"] < c["from"] for c in got["changes"]))
            self.assertEqual(got["changes"][0]["turn"], 4)  # 2020
            self.assertEqual(got["log"][0]["text"], want[lang])
            self.assertEqual(got["card"], {"es": "Bajó al rango de villa en 2020.", "en": "Dropped to town rank in 2020."}[lang])
            self.assertIsNone(got["share"])  # a demotion is no promotion

    def test_the_territory_is_not_the_namesake(self):
        # E657, notes.titles: the rank counts the residents of the territory's hexes. Every foundable site named Cuenca
        # founds below urbe in 2016, although the municipality of Cuenca had 55,102 residents in that year's Padrón;
        # Gelsa (1,098) founds as a villa and reaches urbe by 2018, growing by default into Zaragoza.
        got = run("""
            const g0 = P.newGame(d, 'free');
            const cuenca = d.part.cells.filter((c) => d.nameOf(c) === 'Cuenca' && P.foundError(g0, c) === null)
              .map((c) => R.rankOf(rd, R.peopleOf(d, P.ring(g0, c), 2016)));
            const g = P.newGame(d, 'free');
            P.found(g, inAragon('Gelsa'));
            while (!g.over) P.endTurn(g);
            out({ cuenca, gelsa: R.ladder(rd, g, 0).map((l) => [l.year, l.rank]), zaragoza: g.cities[0].cells.some((c) => d.nameOf(c) === 'Zaragoza') });
        """)
        self.assertGreater(len(got["cuenca"]), 5)
        self.assertEqual(max(got["cuenca"]), 2)
        self.assertGreater(got["cuenca"].count(1), len(got["cuenca"]) // 2)  # most start as a villa
        self.assertEqual(got["gelsa"][0], [2016, 1])
        self.assertEqual(next(y for y, r in got["gelsa"] if r == 3), 2018)
        self.assertTrue(got["zaragoza"])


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
        got = run("""
            const g = scripted(), f = P.newGame(d, 'free');
            P.found(f, inAragon('Jaca'));
            out({ line: R.cityLine(rd, g, 1), short: R.citySentence(rd, g, 1), log: R.logLines(rd, g)[0].text,
                  change: R.changeSentence(rd, g, 0), none: R.changeSentence(rd, g, 1), first: R.cityLine(rd, f, 0) });
        """, "en")
        self.assertEqual(got["line"], "Rank: town · adds a public park, a public library, and waste treatment")
        self.assertEqual(got["short"], "Jaca is over 500 residents short of city rank.")
        self.assertEqual(got["log"], "Alcañiz rises to city rank: the law now requires civil protection, social needs "
                                     "assessment and care, a fire service, and public sports facilities.")
        self.assertEqual(got["change"], "Rose to city rank in 2022.")
        self.assertIsNone(got["none"])  # Jaca never changed rank

    def test_the_first_rank_lists_its_own_and_the_others_add(self):
        # «además», says the law from b) on: the card says what a rank adds, and the first rank's line has no «suma».
        got = run("""
            const g = scripted(), z = Object.create(d);
            z.popOf = () => 100;
            const v = P.newGame(z, 'free');
            P.found(v, inAragon('Jaca'));
            out([R.cityLine(rd, g, 1), R.cityLine(rd, g, 2), R.cityLine(rd, v, 0)]);
        """)
        self.assertEqual(got[0], "Rango: villa · suma parque público, biblioteca pública y tratamiento de residuos")
        self.assertEqual(got[1], "Rango: urbe · suma transporte urbano y medio ambiente urbano")
        self.assertTrue(got[2].startswith("Rango: aldea · alumbrado público, cementerio,"), got[2])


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
        for lang, want in (("es", ("Rango: villa", "Jaca está a", "Para el rango de ciudad", "Alcañiz sube al rango de ciudad",
                                   "Rango (regla del juego).", "Subió al rango de ciudad en 2022.")),
                           ("en", ("Rank: town", "Jaca is", "For city rank", "Alcañiz rises to city rank", "Rank (a game rule).",
                                   "Rose to city rank in 2022."))):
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
            self.assertIn({"es": "redacción de la Ley 27/2013; vigente desde el 31 de diciembre de 2013",
                           "en": "wording of Ley 27/2013; in force since 31 December 2013"}[lang], got["text"])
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
        self.assertIn(f"Nacería con rango de {got['rank']}.", got["known"])

    def test_plain_labels_the_tooltip_and_the_preview_while_playing(self):
        # The scripted game played through the tab up to its last turn (2025), then Jaca selected. The border labels
        # carry no mark (a rank scores nothing, A348); the map tooltip of a hex that carries Jaca over 20,000 says the
        # rank it brings and that it scores nothing, and hovering it says so in the preview.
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
            const plain = border.find((c) => R.promotes(rd, g, 1, c) == null);
            out({ turn: g.turn, border: border.length, want: want.length, labelled: drawn.length,
                  marked: drawn.filter((s) => /[▲^]$/.test(s)).length,
                  tip: want.length ? d.rango.tip(g, 1, want[0]) : '', plainTip: plain != null ? d.rango.tip(g, 1, plain) : '',
                  hovered: want.length ? hoverText(want[0]) : '', other: plain != null ? hoverText(plain) : '',
                  // A tap on a phone picks the hex at once and shows the pick in the preview (no hover there).
                  tapped: want.length && tab.click(want[0], { pointerType: 'touch' }) ? text() : '' });
        """)
        self.assertEqual(got["turn"], 9)
        self.assertGreater(got["want"], 0)  # some hex takes Jaca over 20,000 in 2025
        self.assertLess(got["want"], got["border"])
        self.assertGreaterEqual(got["labelled"], got["border"])
        self.assertEqual(got["marked"], 0)
        self.assertEqual(got["tip"], "sube al rango de ciudad, que no da puntos")
        self.assertIsNone(got["plainTip"])
        # The tab's clickHint (the map tooltip) adds each section's tip to the border hex's line.
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn('t("game.pt.tip.pick", { name: g.cities[selected].name }) + sectionTips(g, cell)', src)
        self.assertIn("sections.map((s) => s.tip?.(g, selected, cell)).filter(Boolean).map((x) => ` · ${x}`)", src)
        self.assertIn("Con este hexágono, Jaca sube al rango de ciudad.", got["hovered"])
        self.assertNotIn("rango de ciudad", got["other"])
        self.assertIn("Con este hexágono, Jaca sube al rango de ciudad.", got["tapped"])

    def test_beside_the_recetario(self):
        # A347: with both sections, a turn's log reads its hexes, then the recipes, then the ranks (newest first on
        # screen, so the other way round), and the share text has the mark's line, the recipes' and the ranks', in
        # that order; each section's rules paragraph is in the rules fold.
        got = self.panel("""
            const { recetarioSection } = await import('./web/js/ext/game/recetarioPanel.js');
            d.recetario = recetarioSection(app, d, load('recetario'));
            store.clear();
            tab = tabOn(ARAGON_DAY);
            play();
            finish();
            out({ html: el.innerHTML, text: text() });
        """)
        log = re.findall(r"<li><span class=\"muted\">(\d{4})</span> ([^<]*)</li>", got["html"])
        kind = lambda s: "rank" if "rango de" in s else "recipe" if s.startswith("Receta") else "hex"
        years = {y for y, s in log if kind(s) == "rank"} & {y for y, s in log if kind(s) == "recipe"}
        self.assertTrue(years, "no turn with both a recipe and a promotion")
        for year in years:
            order = [kind(s) for y, s in log if y == year]
            self.assertEqual(order, sorted(order, key=["rank", "recipe", "hex"].index), (year, order))
        share = re.search(r'<pre class="gm-share">([^<]*)</pre>', got["html"]).group(1)
        nota, recipes, ranks, link = share.split("\n")[-4:]
        self.assertIn("de la mejor partida que encontró el juego", nota)
        self.assertRegex(recipes, r"^🥘 \d+ recetas$")
        self.assertEqual((ranks, link), ("🏘️ 1 ascenso", "https://x/"))
        self.assertIn("Rango (regla del juego).", got["text"])
        self.assertIn("Recet", got["text"])


@unittest.skipUnless(G.NODE, "node is not installed")
class LoadTest(unittest.TestCase):
    def test_the_ranks_come_only_with_their_data_file(self):
        src = (GAME / "partidaPanel.js").read_text()
        self.assertIn('country().data?.includes("rangos")', src)
        self.assertIn('import("./rangoPanel.js").catch(() => null)', src)  # a failed load leaves the tab as it was
        self.assertIn("const sections = [data.recetario, data.rango].filter(Boolean);", src)
        self.assertFalse((ROOT / "web" / "data" / "rangos.json").exists())  # the US has no such file


class RenderingTest(unittest.TestCase):
    def test_the_ranks_draw_nothing_on_the_map(self):
        # A346: no overlay, static layer or repaint (A18, A26), and no mark on the labels the tab draws.
        for f in GAME.glob("rango*.js"):
            src = f.read_text()
            for call in ("registerOverlay", "registerStaticLayer", "invalidate", "requestDraw", "mark:"):
                self.assertNotIn(call, src, (f.name, call))


if __name__ == "__main__":
    unittest.main()
