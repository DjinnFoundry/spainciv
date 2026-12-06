"""The reference games of «Tres ciudades» (web/js/ext/game/mejor.js, partida_mejor.json; DECISIONS A208, E508): the
saved codes replay to their totals on today's data and rules (a community's as a daily game of its first day, A446), the
search is deterministic, its disjoint triple adds up
when played together, and it beats the measures of E373 and E379. Then the mark (nota.js; A209, E509): its sentences,
its share line, and no reference made on other data. Last, the panel run in node with a stand-in map and DOM: the mark
at the end, today's reference kept to itself, a future day refused, the hatched layer and when it resets. Run with node
on sites/es/data; skipped without it."""

import json
import re
import unittest

from pipeline.build import game_copy as copy, node_site, spain_partida_mejor as SPM
from pipeline.core.paths import ROOT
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
              return [k, { error: r.error ?? null, warning: r.warning ?? null, over: !!r.game?.over, mode: r.game?.mode, region: r.game?.region ?? null,
                           day: r.game?.day ?? null, first: k === 'free' ? null : P.regionDay(k),
                           total: r.game ? P.score(r.game).total : null, cities: r.game?.cities.length,
                           founded: r.game?.cities.map((c) => c.founded), regions: r.game?.cities.map((c) => d.regionOf(c.cell)) }];
            })));
        """)
        self.assertEqual(sorted(got), sorted([*SPM.REGIONS, SPM.FREE]))
        for key, g in got.items():
            free = key == SPM.FREE
            self.assertEqual((g["error"], g["warning"], g["over"], g["mode"]), (None, None, True, "free" if free else "daily"), key)
            self.assertEqual((g["region"], g["day"]), (None, None) if free else (key, g["first"]), key)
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

    def test_a_community_without_sites_is_a_named_error(self):
        got = run("""
            try { M.bestGame(d, '99'); out('no error'); } catch (err) { out(err.message); }
        """)
        self.assertIn("no reference for region 99", got)

    def test_the_search_s_scripts_are_every_module_it_loads(self):
        names = {str(p.relative_to(ROOT.resolve())) for p in SPM.SCRIPTS}
        for f in ("partida.js", "mejor.js", "puzzle.js"):
            self.assertIn(f"web/js/ext/game/{f}", names)
        # The neighbours, the prepared world and the lens values change the search too (they are not in partida.json).
        self.assertTrue({"web/js/hex.js", "web/js/world.js", "web/js/app/lensValues.js"} <= names, names)
        self.assertFalse([n for n in names if n.startswith("web/js/i18n/")])  # texts never change a score
        self.assertEqual(node_site.scripts("import('./web/js/nothing-here.js')"), [])

    def test_the_disjoint_triple_adds_up_when_played_together(self):
        got = run("""
            const res = [];
            for (const reg of ['01', '02', '17']) {
              for (const [name, choose] of Object.entries(M.CHOOSERS)) {
                const solo = M.soloGames(d, M.candidates(d, reg), choose, reg), t = M.bestDisjoint(solo);
                const r = t && M.play(d, t.cells, choose, reg);
                res.push(t ? [reg, name, t.sum, r.raw, P.score(r.game).vocation.pct] : [reg, name, null]);
              }
            }
            out(res);
        """)
        # La Rioja's 56 hexes hold no three territories apart once growth stays in the community (E725): the search
        # falls back on its other triples there.
        self.assertEqual([g for g in got if g[2] is None], [["17", "mostPoints", None], ["17", "lookahead", None]])
        got = [g for g in got if g[2] is not None]
        self.assertEqual(len(got), 4)
        # The entorno (E504) couples cities that touch: a wonder of one counts beside the other's hexes, and no hex takes
        # more than its cap, so the three solo games add up to the game played together within a hair, not exactly.
        # Together they also have their vocations' share (E765), which one city alone never has.
        for reg, name, alone, together, pct in got:
            self.assertAlmostEqual(alone * (1 + pct), together, delta=alone / 1000, msg=(reg, name))

    def test_a_city_picks_its_border_and_ties_go_to_the_lower_cell(self):
        got = run("""
            const g = P.newGame(d, 'free');
            P.found(g, inAragon('Zaragoza'));
            const year = P.playYear(g), border = P.frontier(g, 0);
            const best = Math.max(...border.map((c) => P.hexGain(g, c, 0)));
            const c = M.mostPoints(g, 0, new Set(), year), skip = M.mostPoints(g, 0, new Set([c]), year);
            out({ c, top: border.filter((x) => P.hexGain(g, x, 0) === best)[0], skip, inBorder: border.includes(skip),
                  look: border.includes(M.lookahead(g, 0, new Set(), year)) });
        """)
        self.assertEqual(got["c"], got["top"])
        self.assertNotEqual(got["skip"], got["c"])
        self.assertTrue(got["inBorder"] and got["look"])

    def test_aragon_beats_the_measures_of_e373_and_e379(self):
        # E373 under P6 (E765): Zaragoza, Huesca and Teruel in turn 1 of the day's game, every border the one with the
        # most points (hexGain), as RulesTest's greedy line: 5,744 (4,787 under P5, 5,929 under P4). E379 likewise: the best single city
        # of Aragón, Zaragoza on the Ebro, 4,637.
        got = run("""
            const g = P.newGame(d, 'daily', ARAGON_DAY);
            for (const n of ['Zaragoza', 'Huesca', 'Teruel']) P.found(g, inAragon(n));
            M.autoplay(g, M.mostPoints);
            out(P.score(g).total);
        """)
        self.assertEqual(got, T.NOW_LINES["greedy"])
        self.assertGreater(BEST["best"]["02"]["total"], got)
        self.assertGreater(BEST["best"]["02"]["total"], 4637)


@unittest.skipUnless(T.G.NODE, "node is not installed")
class NotaTest(unittest.TestCase):
    RATIOS = (0.263, 0.386, 0.999, 1, 1.2, 0.00002)

    def test_one_rounded_figure_a_tie_and_a_win(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), total = P.score(g).total;
                out({ total, rows: %s.map((r) => {
                  const bench = { total: Math.round(total / r) };
                  return { r: N.rating(total, bench), bench: bench.total, mine: N.notaSentence(g, bench, LANG),
                           theirs: N.notaSentence(g, bench, LANG, true), share: N.notaShare(g, bench, LANG) };
                }) });
            """ % json.dumps(self.RATIOS), lang)
            beat, equal = {"es": ("supera", "iguala"), "en": ("beats", "matches")}[lang]
            self.assertEqual(len(got["rows"]), len(self.RATIOS))
            for row in got["rows"]:
                for text in (row["mine"], row["theirs"], row["share"]):
                    self.assertEqual(copy.web_problems(text, lang), [], (lang, text))
                    for n in (got["total"], row["bench"]):  # the exact totals only in the fold
                        self.assertNotIn(f"{n:,}".replace(",", "." if lang == "es" else ","), text)
                        self.assertNotIn(str(n), text)
                    self.assertEqual(beat in text.lower(), got["total"] > row["bench"], (lang, text))
                    self.assertEqual(equal in text.lower(), got["total"] == row["bench"], (lang, text))
                    self.assertIn({"es": "encontró", "en": "found"}[lang], text)
                self.assertTrue(row["mine"].startswith({"es": "Tu partida", "en": "Your game"}[lang]))
                self.assertTrue(row["theirs"].startswith({"es": "Esta partida", "en": "This game"}[lang]))
            self.assertIn({"es": "casi el 40 %", "en": "almost 40%"}[lang], got["rows"][1]["mine"])
            # Just under the reference: near a hundred, never «supera».
            self.assertIn({"es": "cerca del 100 %", "en": "about 100%"}[lang], got["rows"][2]["mine"])
            self.assertEqual(got["rows"][3]["r"], 1)  # the reference itself: a tie, not a win
            self.assertEqual(got["rows"][3]["mine"], {"es": "Tu partida iguala a la mejor que encontró el juego.",
                                                      "en": "Your game matches the best game the search found."}[lang])
            # A few points against many: «less than 0.1 %», never a percentage that reads as zero.
            for text in (got["rows"][5]["mine"], got["rows"][5]["share"]):
                self.assertIn({"es": "enos del 0,1 %", "en": "nder 0.1%"}[lang], text)
                self.assertNotIn({"es": "0,0", "en": "0.0"}[lang], text)

    def test_the_scripted_game_of_aragon(self):
        got = run("""
            const g = scripted(), b = N.benchmark(d, g);
            out({ key: N.referenceKey(g), total: P.score(g).total, bench: b.total, r: N.rating(P.score(g).total, b),
                  s: N.notaSentence(g, b, 'es'), same: N.benchmark(d, g) === b });
        """)
        self.assertEqual((got["key"], got["total"], got["bench"]), ("02", 2681, BEST["best"]["02"]["total"]))  # 2234 under P5, before its three vocations (E765)
        self.assertAlmostEqual(got["r"], 2681 / BEST["best"]["02"]["total"])
        self.assertEqual(got["s"], "Tu partida suma cerca del 35 % de los puntos de la mejor que encontró el juego.")  # 2681 of 7649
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
                  rules: at({ '02': { code: code.replace(/^P\\d-/, 'P9-') } }),
                  broken: at({ '02': { code: code + 'x' } }),
                  free: at({ '02': { code: code.replace(/-d\\d+-/, '-l-') } }), // its moves as a free game: not Aragón's
                  older: N.benchmark(d, scripted('P3')), // a game of earlier rules has no reference (A445)
                  missing: at({}), none: at(null),
                  ok: !!at({ '02': { code } }), sentence: N.notaSentence(g, null, 'es'), share: N.notaShare(g, null, 'es') });
        """)
        for key in ("other", "rules", "broken", "free", "older", "missing", "none", "sentence", "share"):
            self.assertIsNone(got[key], key)
        self.assertTrue(got["ok"])

    def test_the_share_text_carries_the_line_and_no_place(self):
        for lang in ("es", "en"):
            got = run("""
                const g = scripted(), s = P.score(g), line = N.notaShare(g, N.benchmark(d, g), LANG);
                out({ line, text: P.shareText(g, s, 'https://x/#juego=partida', [line]), plain: P.shareText(g, s, 'https://x/') });
            """, lang)
            self.assertIn({"es": "que encontró el juego", "en": "the search found"}[lang], got["line"])
            self.assertIn(got["line"], got["text"])
            self.assertEqual(got["text"].split("\n")[-2], got["line"])  # before the link
            self.assertEqual(len(got["plain"].split("\n")), 5)  # title, score, parts, the advisors beaten, link
            self.assertNotRegex(got["text"], r"Zaragoza|Jaca|Alcañiz|Arag")



# The panel (partidaPanel.js) in node: a stand-in app, DOM and canvas. el.find(".x") is the element the panel last wired
# for class x, when its HTML has one; draw() paints the overlay and reports what it painted.
PANEL = """
const store = new Map();
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
  getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) } });
class Path2D { constructor() { this.moves = 0; } moveTo() { this.moves++; } lineTo() {} closePath() {} }
globalThis.Path2D = Path2D;
globalThis.DOMMatrix = class { scale() { return this; } };
const noop = () => {};
globalThis.document = { createElement: () => ({ getContext: () => ({ beginPath: noop, moveTo: noop, lineTo: noop, stroke: noop }) }),
                        querySelector: () => null, getElementById: () => null };
const { partidaTab, loadPartida } = await import('./web/js/ext/game/partidaPanel.js');
setCountry({ country: { ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' } },
           { getElementById: () => ({ textContent: JSON.stringify({ data: ['partida_mejor'] }) }) });
let layer = null;
const app = { state: { highlight: null }, data: { states: load('states') }, cam: { scale: 1, h: 800 },
  registerOverlay: (o) => ((layer = o), noop), requestDraw: noop, setHighlight: noop, emit: noop, fitBounds: noop,
  highlightBounds: () => ({ x0: 0, y0: 0, x1: 1, y1: 1 }), ui: { toast: noop }, setLens: noop, lensById: lenses };
function element(sel) {
  const on = {};
  return { sel, onclick: null, innerHTML: '', focus: noop, scrollIntoView: noop, querySelectorAll: () => [],
           addEventListener: (ev, f) => (on[ev] = f), fire: (ev, e) => on[ev](e) };
}
const el = { innerHTML: '', wired: new Map(), querySelectorAll: () => [],
  querySelector(sel) {
    const cls = sel.match(/^\\.([\\w-]+)/)?.[1];
    if (!cls || !new RegExp(`class="([^"]* )?${cls}[ "]`).test(this.innerHTML)) return null;
    if (!this.wired.has(sel)) this.wired.set(sel, element(sel));
    return this.wired.get(sel);
  },
  find(sel) { return this.querySelector(sel); } };
// The overlay painted once: how many hexes the hatched layer fills and how many rings it draws.
function draw() {
  let hatch = -1, rings = 0;
  const ctx = { save: noop, restore: noop, setLineDash: noop, beginPath: noop, fill(p) { if (p && this.fillStyle?.pattern) hatch = p.moves; },
    stroke: noop, arc() { rings++; }, fillText: noop, strokeText: noop, createPattern: () => ({ pattern: true, setTransform: noop }) };
  layer.draw(ctx, { scale: 1 });
  return { hatch, rings };
}
const text = () => el.innerHTML.replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
function finish(tab) { // end every turn of the game on screen
  for (let k = 0; k < P.TURNS && el.find('.pt-end-turn'); k++) el.find('.pt-end-turn').onclick();
}
function tabOn(day) {
  el.wired.clear();
  const tab = partidaTab(app, d, { shareUrl: () => 'https://x/' }, day);
  tab.enter(el);
  return tab;
}
"""


@unittest.skipUnless(T.G.NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    def panel(self, body, lang="es"):
        return run(PANEL + body, lang)

    def test_today_s_reference_keeps_its_places_until_today_s_game_is_over(self):
        # Day 20 falls on Aragón, like day 3 (17 days earlier): a challenge of day 3 ends before today's game is played.
        got = self.panel("""
            const day = T_DAY + 17, ref = N.benchmark(d, scripted()), code = P.encode(scripted());
            // The reference's cities the challenge does not have too (both found in Zaragoza): those are the places it hides.
            const own = new Set(scripted().cities.map((c) => c.name));
            const names = ref.game.cities.map((c) => c.name).filter((n) => !own.has(n)), tab = tabOn(day);
            tab.open(code);
            finish();
            const before = { title: text().slice(0, 80), fold: /pt-nota-fold/.test(el.innerHTML), bench: !!el.find('.pt-bench'),
                             names: names.filter((n) => text().includes(n)), later: text().includes('cuando acabes la partida de hoy'),
                             exact: text().includes(ref.total.toLocaleString('es-ES')) || text().includes(String(ref.total)),
                             draw: draw() };
            // Today's game played to its end: the same challenge now shows the reference's cities and its map button.
            el.find('.pt-modes').fire('change', { target: { value: 'daily' } });
            finish();
            tab.open(code);
            finish();
            const after = { names: names.filter((n) => text().includes(n)), bench: !!el.find('.pt-bench') };
            el.find('.pt-bench').onclick();
            const on = { draw: draw(), pressed: /aria-pressed="true"/.test(el.innerHTML), legend: /pt-bench-legend/.test(el.innerHTML),
                         size: P.territory(ref.game).size, rival: P.territory(scripted()).size };
            tab.open(code); // an opened code puts the reference away
            finish();
            const reopened = { draw: draw(), pressed: /aria-pressed="true"/.test(el.innerHTML) };
            el.find('.pt-bench').onclick();
            el.find('.pt-modes').fire('change', { target: { value: 'daily' } }); // so does a change of mode
            const moded = { draw: draw(), pressed: /aria-pressed="true"/.test(el.innerHTML), legend: /pt-bench-legend/.test(el.innerHTML) };
            out({ day, names, before, after, on, reopened, moded, region: P.dailyRegion(day) });
        """.replace("T_DAY", "ARAGON_DAY"))
        self.assertEqual(got["region"], "02")
        b = got["before"]
        self.assertIn("Reto del día 3", b["title"])
        self.assertTrue(b["fold"] and b["later"] and b["exact"])
        self.assertFalse(b["bench"])
        self.assertTrue(got["names"])  # the reference has cities of its own to hide
        self.assertEqual(b["names"], [])  # none of the reference's cities
        self.assertEqual(b["draw"]["rings"], 0)
        self.assertEqual(got["after"], {"names": got["names"], "bench": True})
        on = got["on"]
        self.assertEqual((on["draw"]["hatch"], on["draw"]["rings"]), (on["size"], 3))
        self.assertTrue(on["pressed"] and on["legend"])
        # Put away: the hatched layer is the game passed for that day again, with no rings.
        self.assertEqual((got["reopened"]["draw"]["hatch"], got["reopened"]["draw"]["rings"]), (on["rival"], 0))
        self.assertFalse(got["reopened"]["pressed"])
        self.assertEqual(got["moded"]["draw"]["rings"], 0)
        self.assertFalse(got["moded"]["pressed"] or got["moded"]["legend"])

    def test_a_finished_daily_game_goes_into_the_diary_once(self):
        """DECISIONS A343: the daily game, once over, through the `log` option (app.game.log); a challenge from a link and
        the free game never."""
        got = self.panel("""
            const logs = [], day = ARAGON_DAY + 17; // Aragón again
            el.wired.clear();
            const tab = partidaTab(app, d, { shareUrl: () => 'https://x/', log: (e) => logs.push(e) }, day);
            tab.enter(el);
            // A challenge of day 3, played to its end: not the player's daily game.
            const challenge = P.newGame(d, 'daily', ARAGON_DAY);
            while (!challenge.over) P.endTurn(challenge);
            tab.open(P.encode(challenge));
            finish();
            const afterChallenge = logs.length;
            el.find('.pt-modes').fire('change', { target: { value: 'daily' } });
            // Three sites the culture advisor would pick, founded by clicks, then every turn ended.
            const plan = P.newGame(d, 'daily', day), sites = [];
            for (let k = 0; k < P.CITIES; k++) { const c = P.advisorSite(plan, 'culture', P.dailyRegion(day)); P.found(plan, c); sites.push(c); }
            for (const c of sites) tab.click(c);
            finish();
            const afterDaily = logs.length;
            finish(); // a finished game ends no more turns, and nothing more is logged
            el.find('.pt-modes').fire('change', { target: { value: 'free' } });
            tab.click(sites[0]);
            finish();
            out({ logs, afterChallenge, afterDaily, sites, day });
        """)
        self.assertEqual((got["afterChallenge"], got["afterDaily"], len(got["logs"])), (0, 1, 1))
        e = got["logs"][0]
        self.assertEqual({k: e[k] for k in ("k", "day", "cells", "gov")}, {"k": "pt", "day": got["day"], "cells": got["sites"], "gov": None})
        self.assertIsInstance(e["won"], bool)
    def test_the_oficios_in_the_panel(self):
        # A350: the founding preview and the city card carry the bar, its sentence and the Oficios chip; a border hex
        # that takes the city below Spain in a trade (or above it) says so; the rules and the exact figures have theirs.
        for lang in ("es", "en"):
            got = self.panel("""
                // The first site of Aragón, in cell order, with a trade and a border hex that flips one.
                const game = (c) => { const g = P.newGame(d, 'daily', ARAGON_DAY); P.explore(g, c); P.endTurn(g); return g; };
                let site = -1, flip = -1, mix = null;
                for (const c of d.cells) {
                  if (d.regionOf(c) !== '02') continue;
                  const g = game(c), ring = P.ring(g, c);
                  if (!O.oficiosBonuses(d, ring).length) continue;
                  P.found(g, c);
                  flip = P.frontier(g, 0).find((x) => O.flipSentences(d, g.cities[0].cells, x).length) ?? -1;
                  if (flip >= 0) { site = c; mix = O.mixSentence(d, ring, LANG); break; }
                }
                const tab = tabOn(ARAGON_DAY);
                el.find('.pt-explore').onclick(); // the explorer sees the site first (E500), using up turn 1
                tab.click(site);
                el.find('.pt-end-turn').onclick();
                tab.hover(site);
                const preview = el.find('.pt-preview').innerHTML; // a hover redraws only the preview
                tab.click(site);
                tab.click(site); // select the city
                const card = el.innerHTML, g = game(site);
                P.found(g, site);
                tab.hover(flip);
                out({ preview, card, border: el.find('.pt-preview').innerHTML, flips: O.flipSentences(d, g.cities[0].cells, flip),
                      gain: P.myriadText(Math.abs(P.oficiosGain(g, 0, [flip])), LANG), mix, shares: O.flipShares(d, g.cities[0].cells, flip, LANG),
                      bonus: O.bonusLines(d, g.cities[0].cells), rule: t('game.pt.rule.oficios', O.oficiosRuleVars(d, LANG)) });
            """, lang)
            unescape = lambda h: h.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
            preview, card, border = map(unescape, (got["preview"], got["card"], got["border"]))
            for html in (preview, card):
                self.assertIn('class="pt-of-bar"', html)
                self.assertIn("🧰", html)
                self.assertIn(got["bonus"][0], html)
            self.assertIn(got["mix"], preview)
            self.assertIn(got["rule"], card)  # the rules fold
            self.assertIn({"es": "tablas 69991", "en": "tables 69991"}[lang], card)  # the exact figures' source
            self.assertTrue(got["flips"])
            self.assertIn(got["flips"][0], border)
            self.assertIn(got["gain"] + " ‱", border)
            self.assertIn(got["shares"][0], border)  # the city's share with the hex against Spain's
            self.assertIn({"es": "(España 30,9\u00a0%)", "en": "(Spain 30.9%)"}[lang], card)  # the legend, a trade that scores

    def test_the_diminishing_returns_show_as_a_chip(self):
        # E762: Zaragoza's founding preview, its city card and a border hex carry the «Rendimientos decrecientes» chip
        # with the figure diminishingGain and turnParts give; the score table writes the part with its minus sign, the
        # rules fold explains it and the exact figures count its hexes. A P4 code shows none of it.
        for lang in ("es", "en"):
            got = self.panel("""
                const z = d.cells.find((c) => d.nameOf(c) === 'Zaragoza' && d.regionOf(c) === '02');
                const tab = tabOn(ARAGON_DAY);
                el.find('.pt-explore').onclick(); // before the first city the explorer is free (E729)
                tab.click(z);
                tab.hover(z);
                const g0 = P.newGame(d, 'daily', ARAGON_DAY); P.explore(g0, z);
                const site = el.find('.pt-preview').innerHTML, siteX = P.myriadText(P.diminishGain(g0, null, P.ring(g0, z)), LANG);
                tab.click(z); tab.click(z); // found, then select the city
                P.found(g0, z);
                const card = el.innerHTML, cardX = P.myriadText(P.turnParts(d, g0.cities[0].cells, P.playYear(g0), g0.held, g0.rules).diminish, LANG);
                const hex = P.frontier(g0, 0).find((c) => P.diminishGain(g0, 0, [c]) < -1);
                tab.hover(hex);
                const border = el.find('.pt-preview').innerHTML, borderX = P.myriadText(P.diminishGain(g0, 0, [hex]), LANG);
                finish();
                const end = el.innerHTML;
                const old = P.newGame(d, 'free', null, 'P4'); P.found(old, z); while (!old.over) P.endTurn(old);
                tab.open(P.encode(old)); // a free game's code is shown as it ended, under its rules
                out({ site, siteX, card, cardX, border, borderX, end, old: el.innerHTML, name: t('game.pt.part.diminish'),
                      rule: t('game.pt.rule.diminish', P.diminishRuleVars(LANG)) });
            """, lang)
            unescape = lambda h: h.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
            for html, x in ((got["site"], got["siteX"]), (got["card"], got["cardX"]), (got["border"], got["borderX"])):
                self.assertTrue(x.startswith("\u2212"), x)
                chip = html[html.index("pt-chip pt-diminish"):]
                self.assertIn(f"{x} ‱", chip[:chip.index("</span>", chip.index("<b>"))])
            end = unescape(got["end"])
            self.assertIn("pt-score-box", end)
            self.assertRegex(end, r"<td>\u2212[\d.,]+</td>")
            self.assertIn(got["rule"], end)
            self.assertIn({"es": "hexágonos por encima de 25: ", "en": "hexes above 25: "}[lang], end)
            self.assertIn({"es": "reglas anteriores", "en": "earlier rules"}[lang], got["old"])
            self.assertNotIn("pt-diminish", got["old"])
            self.assertNotIn(got["name"], unescape(got["old"]))

    def test_the_vocations_show_as_chips_a_forecast_and_a_row(self):
        # E765: a site's preview says the vocation a city would start with; while the game is on, a chip per city, what
        # the vocations would add as they stand and what a vocation is; a border hex that changes the city's says so; at
        # the end the table has their row and the rules their paragraph. A P5 code shows none of it.
        for lang in ("es", "en"):
            got = self.panel("""
                // The first hex of Aragón whose city would have a border hex that changes its vocation.
                const flips = (c) => { const x = P.newGame(d, 'daily', ARAGON_DAY); if (P.found(x, c)) return false;
                  return P.frontier(x, 0).some((f) => P.vocationWith(x, [f], 0) !== P.score(x).vocation.list[0]); };
                const sites = [d.cells.find((c) => d.regionOf(c) === '02' && flips(c))], tab = tabOn(ARAGON_DAY);
                el.find('.pt-explore').onclick(); // before the first city the explorer is free (E729)
                tab.click(sites[0]);
                tab.hover(sites[0]);
                const g0 = P.newGame(d, 'daily', ARAGON_DAY); P.explore(g0, sites[0]);
                const site = el.find('.pt-preview').innerHTML, siteV = P.vocationWith(g0, P.ring(g0, sites[0]));
                tab.click(sites[0]); // found
                P.found(g0, sites[0]);
                const one = el.innerHTML, v1 = P.score(g0).vocation;
                // A border hex of city 1 that would change its vocation, if there is one this turn.
                tab.click(sites[0]); // select the city
                const flip = P.frontier(g0, 0).find((c) => P.vocationWith(g0, [c], 0) !== v1.list[0]);
                const keep = P.frontier(g0, 0).find((c) => P.vocationWith(g0, [c], 0) === v1.list[0]);
                tab.hover(flip ?? keep);
                const flipHtml = el.find('.pt-preview').innerHTML, flipV = flip == null ? null : P.vocationWith(g0, [flip], 0);
                tab.hover(keep);
                const keepHtml = el.find('.pt-preview').innerHTML;
                const g = scripted(), s = P.score(g);
                tab.open(P.encode(g).replace(/-d3-/, '-l-')); // the same moves as a free game's code: shown as it ended
                const free = P.decode(d, P.encode(g).replace(/-d3-/, '-l-')).game, fs = P.score(free);
                const end = el.innerHTML;
                tab.open(P.encode(free).replace(/^P6/, 'P5'));
                out({ site, siteV, one, v1, flip: flip ?? null, flipHtml, flipV, keepHtml, end, fv: fs.vocation, part: fs.parts.vocation, old: el.innerHTML,
                      names: Object.fromEntries(P.YIELDS.map((y) => [y, t(`game.pt.part.${y}`)])), title: t('game.pt.part.vocation'),
                      rule: t('game.pt.rule.vocation', P.vocationRuleVars(LANG)), sentence: P.vocationSentence(free, fs.vocation, LANG),
                      now: P.vocationSentence(g0, v1, LANG), what: t('game.pt.voc.what', { region: 'Aragón' }), whatFree: t('game.pt.voc.whatFree'), when: t('game.pt.voc.when'),
                      cities: free.cities.map((c) => c.name), pct: P.VOCATION });
            """, lang)
            unescape = lambda h: h.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
            names = got["names"]
            self.assertIn("pt-voc-hint", got["site"])
            self.assertIn(names[got["siteV"]], got["site"])
            one = unescape(got["one"])
            self.assertIn('class="pt-voc"', one)
            self.assertEqual(one.count("pt-voc-chip"), 1)
            self.assertIn(got["now"], one)
            self.assertIn(f'{got["what"]} {got["when"]}', one)
            self.assertNotIn("pt-score-voc", one)
            self.assertIsNotNone(got["flip"])
            self.assertIn(names[got["flipV"]], got["flipHtml"][got["flipHtml"].index("pt-voc-hint"):])
            self.assertNotIn("pt-voc-hint", got["keepHtml"])  # a hex that keeps the vocation says nothing
            end = unescape(got["end"])
            self.assertEqual(end.count("pt-voc-chip"), 3)
            for city, v in zip(got["cities"], got["fv"]["list"]):
                self.assertRegex(end, rf'pt-voc-chip[^>]*><span class="pt-dot" aria-hidden="true"></span>{re.escape(city)}\s*<b>\S+ {names[v]}</b>')
            self.assertIn(got["sentence"], end)
            self.assertIn(got["whatFree"], end)
            self.assertNotIn(got["when"], end)  # it is settled by then
            self.assertIn(got["rule"], end)
            self.assertEqual("pt-score-voc" in end, round(got["part"]) > 0)
            if round(got["part"]) > 0:
                row = end[end.index("pt-score-voc"):]
                self.assertRegex(row[:row.index("</tr>")], rf"{got['title']}</th>\s*<td colspan=\"8\"></td><td><b>\+[\d.,]+</b></td>")
            self.assertNotIn(f"{{", got["sentence"] + got["now"] + got["rule"])
            self.assertIn({"es": "reglas anteriores", "en": "earlier rules"}[lang], got["old"])
            self.assertNotIn("pt-voc", got["old"])
            self.assertNotIn(got["rule"], unescape(got["old"]))

    def test_estimated_trades_carry_the_tag(self):
        # Buendía (cell 9500, Cuenca, under 500 residents): every trade of its founding preview is Cuenca's remainder
        # (E660), so the Oficios chip and the bar say «estimado» as the yield chips do. Madrid's ring, all of it from INE, does not. (Its
        # ring is not mostly estimated, so the sentence of OficiosTest.test_an_estimated_mix_says_so is not there.)
        for lang in ("es", "en"):
            got = self.panel("""
                const html = (site) => {
                  const day = Array.from({ length: 40 }, (_, k) => k + 1).find((k) => P.dailyRegion(k) === d.regionOf(site));
                  const tab = tabOn(day);
                  el.find('.pt-explore').onclick();
                  tab.click(site);
                  el.find('.pt-end-turn').onclick();
                  tab.hover(site);
                  return el.find('.pt-preview').innerHTML;
                };
                out({ buendia: html(9500), madrid: html(d.cells.find((c) => d.nameOf(c) === 'Madrid')), est: t('game.pt.estimado') });
            """, lang)
            b, z = got["buendia"], got["madrid"]
            self.assertIn("pt-chip pt-oficios", b)
            oficios_chip = b[b.index("pt-chip pt-oficios"):b.index("pt-of-bar")]
            self.assertIn(got["est"], oficios_chip)
            self.assertIn(f'<li> <span class="pt-est">{got["est"]}</span></li>', b)  # under the bar
            madrid_chip = z[z.index("pt-chip pt-oficios"):z.index("pt-of-bar")]
            self.assertNotIn(got["est"], madrid_chip)

    def test_a_code_of_a_day_still_to_come_is_refused(self):
        for lang, needle in (("es", "que aún no ha llegado"), ("en", "which has not come yet")):
            got = self.panel("""
                const later = P.newGame(d, 'daily', ARAGON_DAY + 17);
                while (!later.over) P.endTurn(later);
                const tab = tabOn(ARAGON_DAY);
                tab.open(P.encode(later));
                out({ text: text(), challenge: /Reto|Challenge/.test(text()) });
            """, lang)
            self.assertIn(needle, got["text"])
            self.assertIn("20", got["text"])
            self.assertFalse(got["challenge"])

    def test_the_reference_s_own_code_ties_it(self):
        for lang, needle in (("es", "Esta partida iguala a la mejor que encontró el juego."),
                             ("en", "This game matches the best game the search found.")):
            got = self.panel("const tab = tabOn(5); tab.open(BEST.best.free.code); out(text());", lang)
            self.assertIn(needle, got)
            self.assertNotIn({"es": "partida supera", "en": "game beats"}[lang], got)

    def test_a_game_of_a_few_points_never_reads_zero(self):
        # One city founded in the last turn on the hex of fewest points: a few points against all of Spain's 106,702.
        got = self.panel("""
            const g = P.newGame(d, 'free');
            while (g.turn < P.TURNS - 1) P.endTurn(g);
            const year = P.playYear(g), cell = d.cells.filter((c) => !P.foundError(g, c))
              .reduce((a, c) => (P.hexPoints(d, c, year) < P.hexPoints(d, a, year) ? c : a));
            P.found(g, cell);
            P.endTurn(g);
            const tab = tabOn(5);
            tab.open(P.encode(g));
            out({ total: P.score(g).total, text: text() });
        """)
        self.assertLess(got["total"] / BEST["best"]["free"]["total"], 0.001, got["total"])
        self.assertGreater(got["total"], 0)
        self.assertIn("Esta partida suma menos del 0,1 % de los puntos", got["text"])
        self.assertRegex(got["text"], r"Proporción 0,00\d\s?%")
        self.assertNotRegex(got["text"], r"0,0\s?%")

    def test_no_reference_no_mark_and_no_rule(self):
        got = self.panel("""
            d.best = null;
            const tab = tabOn(5);
            tab.open(P.encode(scripted()).replace('-d3-', '-l-'));
            const shown = text();
            out({ fold: /pt-nota/.test(el.innerHTML), rule: shown.includes('se compara con la mejor'), shown: shown.slice(0, 60) });
        """)
        self.assertFalse(got["fold"])
        self.assertFalse(got["rule"])

    def test_a_file_made_on_other_data_is_dropped_whole(self):
        got = self.panel("""
            const lensValuesAll = (ids) => Promise.all(ids.map((id) => lensValues(id)));
            const appOf = (best) => ({ ...app, lensById: lenses, lensValues: lensValuesAll,
              data: { ...app.data, nation: load('nation'), resources: load('resources') },
              loadData: async (n) => (n === 'partida_mejor' ? best : load(n)) });
            const stale = { ...BEST, best: Object.fromEntries(Object.entries(BEST.best).map(([k, b]) => [k, { ...b, code: b.code.replace(`-${d.id}-`, '-zzzzzz-') }])) };
            const good = await loadPartida(appOf(BEST), w), bad = await loadPartida(appOf(stale), w);
            out({ good: !!good.best, bad: bad.best });
        """)
        self.assertEqual(got, {"good": True, "bad": None})


@unittest.skipUnless(T.G.NODE, "node is not installed")
class CardTest(unittest.TestCase):
    def test_the_score_shrinks_until_it_fits_the_hexagon(self):
        # A stand-in measure: every character 0.6 of the font size wide.
        got = run("""
            const { fitSize } = await import('./web/js/ext/game/partidaCard.js');
            const ctx = { font: '', measureText(s) { return { width: s.length * 0.6 * parseFloat(this.font) }; } };
            const at = (text, maxW) => [fitSize(ctx, text, maxW, (px) => `${px}px serif`), ctx.font];
            out([at('2.726', 400), at('106.702', 300), at('106.702', 10)]);
        """)
        self.assertEqual(got[0], [110, "110px serif"])  # 5 × 66 = 330: fits at once
        self.assertEqual(got[1], [68, "68px serif"])  # 7 × 0.6 × 68 = 285.6 ≤ 300, at 74 it is 310.8
        self.assertEqual(got[2], [44, "44px serif"])  # never below 40: fit() cuts the rest

    def test_the_parts_line_shrinks_instead_of_losing_a_part(self):
        # A P6 game has nine parts: at 22 px the line is wider than the card's column (572 px) and fit() would cut the
        # last ones off. The stand-in measure is a browser's for this line: 35.3 px wide per px of font.
        got = run("""
            const { fitSize, PARTS_SIZE } = await import('./web/js/ext/game/partidaCard.js');
            const ctx = { font: '', measureText() { return { width: 35.3 * parseFloat(this.font) }; } };
            const px = fitSize(ctx, 'the nine parts', 572, (n) => `${n}px sans`, PARTS_SIZE);
            out({ px, width: ctx.measureText('').width, size: PARTS_SIZE, short: fitSize(ctx, '', 2000, (n) => `${n}px sans`, PARTS_SIZE) });
        """)
        self.assertEqual(got["px"], 16)
        self.assertLessEqual(got["width"], 572)
        self.assertGreater(got["px"], got["size"]["min"])
        self.assertEqual(got["short"], got["size"]["max"])  # a line that fits keeps its size


if __name__ == "__main__":
    unittest.main()
