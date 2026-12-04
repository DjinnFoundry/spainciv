"""«Los consejeros se acuerdan» (web/js/ext/game/memoria.js; DECISIONS A344, A345, E653-E655): which entry of the logbook an
advisor remembers, the absence, a rebuilt grid, the line the strip opens on, the words and their fold, and the two
hooks of app.game as the page runs them. Run with node on Spain's data; skipped without it."""

import re
import unittest
from pathlib import Path

from pipeline.core.paths import ROOT
from tests.test_game_diary_js import SETUP as DIARY
from tests import test_game_js as G
from tests.test_game_js import NODE, run

SETUP = DIARY + """
const MM = await import('./web/js/ext/game/memoria.js');
const { matchLines } = await import('./web/js/ext/game/partidaBase.js');
const VS = await import('./web/js/ext/game/visits.js');
const c = { w, isLand, placeOf };
const doc = (key) => load(`consejeros_${key}`);
const app = { lensById: lenses, lensValues, data: { lenses: load('lenses'), sources: load('sources') } };
const te = cellIn('Teruel'), gr = cellIn('Granada');
const req = (day, asker, won = true, at = te) => ({ k: 'req', day, id: 'r', conds: ['alto', 'seco'], asker, won, tries: won ? 2 : 5,
  cell: won ? at : -1, ...(won ? D.placeIds(w.raw, at, fipsSet) : { fips: null, muni: null }) });
const pick = (key, entries, today = 20, lastSeen = null) => MM.pick(key, { entries, today, lastSeen, lines: doc(key).lines, c });
const brief = (m) => m && { kind: m.kind, day: m.day, k: m.item?.k ?? null, place: m.place?.name ?? null, cell: m.cell, lineId: m.lineId, n: m.n ?? null };
"""


def memory(body, lang="es"):
    return run(SETUP + body, lang)


@unittest.skipUnless(NODE, "node is not installed")
class PickTest(unittest.TestCase):
    def test_the_ministrys_own_event_beats_a_newer_placed_one(self):
        got = memory("""
            const entries = [req(15, 'land', false), hex(19, gr), pt(18, [gr], { gov: 'people' })];
            out({ land: brief(pick('land', entries)), people: brief(pick('people', entries)), culture: brief(pick('culture', entries)) });
        """)
        self.assertEqual((got["land"]["kind"], got["land"]["day"], got["land"]["place"]), ("req", 15, None))  # lost: no place
        self.assertEqual((got["people"]["kind"], got["people"]["day"]), ("gov", 18))
        self.assertEqual((got["culture"]["kind"], got["culture"]["day"]), ("hex", 19))  # not its own: the newest with a place

    def test_a_same_day_tie_goes_request_then_three_cities_then_hex(self):
        got = memory("""
            const all = [hex(19, gr), pt(19, [gr]), req(19, 'explorer')];
            out([brief(pick('culture', all)).k, brief(pick('culture', all.slice(0, 2))).k, brief(pick('culture', all.slice(0, 1))).k,
                 brief(pick('explorer', [req(18, 'explorer'), pt(18, [gr], { gov: 'land' })])).kind,
                 brief(pick('land', [req(18, 'land'), pt(18, [gr], { gov: 'land' })])).kind]);
        """)
        self.assertEqual(got, ["req", "pt", "hex", "req", "req"])

    def test_the_window_is_the_last_seven_days(self):
        got = memory("""
            out({ in: brief(pick('culture', [hex(14, gr)])), out: pick('culture', [hex(13, gr)]),
                  later: pick('culture', [hex(21, gr)]), today: brief(pick('culture', [hex(20, gr)])) });
        """)
        self.assertEqual(got["in"]["day"], 14)  # today - 6
        self.assertIsNone(got["out"])  # today - 7
        self.assertIsNone(got["later"])  # a clock moved back: a day still to come is not remembered
        self.assertEqual(got["today"]["day"], 20)

    def test_absence_only_after_seven_days_and_never_on_the_first_visit(self):
        got = memory("""
            out([...[7, 6, 0, null].map((ago) => brief(pick('commerce', [], 20, ago == null ? null : 20 - ago))),
                 brief(pick('commerce', [hex(19, gr)], 20, 1)).kind]);
        """)
        self.assertEqual(got[0]["kind"], "away")
        self.assertEqual(got[0]["n"], 7)
        self.assertEqual(got[1:], [None, None, None, "hex"])  # an event comes before the absence

    def test_a_moved_cell_drops_the_place_and_the_figure(self):
        got = memory("""
            const moved = { ...hex(19, te), muni: '00000' }, gone = { ...moved, fips: null };
            const m = pick('land', [moved]), w1 = MM.words(m, 'land', { lens: lenses.get('irrigable'), values: await lensValues('irrigable'),
              c, lang: 'es', today: 20 });
            out({ m: brief(m), w: w1, gone: pick('land', [gone]), older: brief(pick('land', [gone, hex(18, gr)])) });
        """)
        self.assertEqual((got["m"]["place"], got["m"]["cell"]), ("Teruel", None))
        self.assertEqual(got["w"]["text"], "Ayer acertaste el hexágono en Teruel al tercer intento.")
        self.assertEqual(got["w"]["exact"], [])
        self.assertIsNone(got["gone"])  # no place left to name: nothing to remember
        self.assertEqual(got["older"]["day"], 18)  # and the next one is

    def test_the_line_the_strip_opens_on_is_matchlines(self):
        got = memory("""
            const around = (cell) => new Set([cell, ...[0, 1, 2, 3, 4, 5].map((d) => w.grid.neighbour(cell, d)).filter(isLand)]);
            const rows = [];
            for (const key of ['explorer', 'land', 'people', 'culture', 'knowledge']) {
              for (const cell of pool.slice(0, 400)) {
                const m = pick(key, [hex(19, cell)]);
                const want = matchLines(doc(key).lines, around(cell), w.raw.owner[cell])[0]?.id ?? null;
                rows.push([m.lineId === want, m.lineId !== null]);
              }
            }
            out({ same: rows.every((r) => r[0]), some: rows.filter((r) => r[1]).length });
        """)
        self.assertTrue(got["same"])
        self.assertGreater(got["some"], 10)

    def test_three_cities_remembers_the_city_a_line_speaks_of(self):
        got = memory("""
            const lines = doc('culture').lines;
            const around = (cell) => new Set([cell, ...[0, 1, 2, 3, 4, 5].map((d) => w.grid.neighbour(cell, d)).filter(isLand)]);
            const spoken = pool.find((cell) => matchLines(lines, around(cell), w.raw.owner[cell]).some((l) => l.level !== 'province'));
            const quiet = pool.find((cell) => !matchLines(lines, around(cell), w.raw.owner[cell]).length);
            out({ spoken, quiet, m: brief(pick('culture', [pt(19, [quiet, spoken])])), first: brief(pick('culture', [pt(19, [quiet])])),
                  // handed to an advisor: the later cities may be the advisor's foundings, so only the first is the player's
                  governed: brief(pick('culture', [pt(19, [quiet, spoken], { gov: 'land' })])) });
        """)
        self.assertEqual((got["governed"]["kind"], got["governed"]["cell"]), ("pt", got["quiet"]))
        self.assertEqual(got["m"]["cell"], got["spoken"])
        self.assertIsNotNone(got["m"]["lineId"])
        self.assertEqual((got["first"]["cell"], got["first"]["lineId"]), (got["quiet"], None))

    def test_hacienda_never_remembers_and_the_choice_holds_all_day(self):
        got = memory("""
            const entries = [hex(19, te), req(18, 'land')];
            const h = doc('hacienda');
            out({ pick: pick('hacienda', entries), recall: await MM.recall(app, 'hacienda', h, { c, entries, visits: {}, today: 20 }),
                  advisor: h.advisor, same: JSON.stringify(pick('land', entries)) === JSON.stringify(pick('land', [...entries].reverse())) });
        """)
        self.assertEqual(got, {"pick": None, "recall": None, "advisor": "economy", "same": True})


@unittest.skipUnless(NODE, "node is not installed")
class WordsTest(unittest.TestCase):
    def test_the_words_of_each_kind(self):
        got = memory("""
            const say = async (key, entries, today = 20, visits = {}) => MM.recall(app, key, doc(key), { c, entries, visits, today });
            out({ land: await say('land', [req(19, 'land')]), lost: await say('land', [req(17, 'land', false)]),
                  gov: await say('people', [pt(18, [gr], { gov: 'people' })]), hex: await say('explorer', [hex(17, te)]),
                  away: await say('commerce', [], 20, { v: 1, seen: { commerce: 11 } }), commerce: await say('commerce', [hex(19, te)]),
                  other: await say('energy', [req(19, 'land')]), place: placeOf(te) });
        """)
        p = got["place"]
        land = got["land"]
        self.assertEqual(land["text"], f"Ayer te mandé buscar un hexágono en alto y muy seco, y diste con él en {p}. "
                                       "En su comarca se puede regar el 9 % del campo.")
        self.assertEqual(land["exact"][0], f"Hexágono de {p}: 9\u00a0% de la SAU al aire libre, regable")
        self.assertEqual(land["exact"][1], "España: 15\u00a0% de la SAU al aire libre, regable")
        self.assertIn("Censo Agrario 2020", land["source"])
        self.assertEqual(land["place"]["name"], p)
        self.assertEqual(got["lost"]["text"], "Hace tres días te mandé buscar un hexágono en alto y muy seco, y no diste con él.")
        self.assertIsNone(got["lost"]["place"])
        self.assertEqual(got["gov"]["text"], "Anteayer me dejaste gobernar tus ciudades.")
        self.assertEqual((got["gov"]["place"], got["gov"]["exact"]), (None, []))
        self.assertTrue(got["hex"]["text"].startswith(f"Hace tres días acertaste el hexágono en {p} al tercer intento. "))
        self.assertEqual(got["away"]["text"], "Hace nueve días que no pasabas por Comercio.")
        self.assertEqual(got["away"]["kind"], "away")
        self.assertEqual(got["commerce"]["text"], f"Ayer acertaste el hexágono en {p} al tercer intento.")  # no figure
        self.assertTrue(got["other"]["text"].startswith(f"Ayer cumpliste el encargo del Agrimensor mayor en {p}. Allí el sol deja "))

    def test_counts_say_one_none_and_many_in_words(self):
        # A count is said in words in the strip and in digits in the fold, each with its plural; a zero is what Wikidata
        # places there, not a fact about the hex.
        for lang in ("es", "en"):
            got = memory("""
                const vals = await lensValues('castles');
                const at = (v) => pool.find((x) => vals[x] === v);
                const say = async (cell) => cell == null ? null : MM.recall(app, 'military', doc('military'), { c, entries: [hex(19, cell)], visits: {}, today: 20 });
                out({ one: await say(at(1)), none: await say(at(0)), four: await say(at(4)), p1: placeOf(at(1)), p4: placeOf(at(4)) });
            """, lang)
            es = lang == "es"
            self.assertTrue(got["one"]["text"].endswith("En ese hexágono hay un castillo." if es else "That hex has one castle."))
            self.assertEqual(got["one"]["exact"][0], f"Hexágono de {got['p1']}: 1 castillo" if es else f"Hex of {got['p1']}: 1 castle")
            self.assertTrue(got["none"]["text"].endswith("Wikidata no sitúa ningún castillo en ese hexágono." if es
                                                         else "Wikidata places no castle in that hex."))
            self.assertTrue(got["four"]["text"].endswith("En ese hexágono hay cuatro castillos." if es else "That hex has four castles."))
            self.assertEqual(got["four"]["exact"][0], f"Hexágono de {got['p4']}: 4 castillos" if es else f"Hex of {got['p4']}: 4 castles")
            # The source says Wikidata once.
            self.assertEqual(got["one"]["source"].count("Wikidata"), 1, got["one"]["source"])

    def test_every_sentence_starts_with_a_capital_or_a_digit(self):
        for lang in ("es", "en"):
            got = memory("""
                const keys = Object.keys(MM.MEASURES), bad = [];
                let said = 0;
                for (const key of keys) {
                  for (const cell of pool.slice(0, 40)) {
                    for (const e of [hex(19, cell), req(19, 'land', true, cell), pt(18, [cell])]) {
                      const m = await MM.recall(app, key, doc(key), { c, entries: [e], visits: {}, today: 20 });
                      if (!m) continue;
                      said += m.sentences.length;
                      for (const s of m.sentences) if (!/^[\\p{Lu}\\d]/u.test(s)) bad.push(`${key}: ${s}`);
                    }
                  }
                  const away = await MM.recall(app, key, doc(key), { c, entries: [], visits: { v: 1, seen: { [key]: 2 } }, today: 20 });
                  for (const s of away.sentences) if (!/^[\\p{Lu}\\d]/u.test(s)) bad.push(`${key}: ${s}`);
                }
                out({ bad, said });
            """, lang)
            self.assertEqual(got["bad"], [], lang)
            self.assertGreater(got["said"], 1000, lang)

    def test_a_lens_file_that_fails_keeps_the_event(self):
        got = memory("""
            const failing = { ...app, lensValues: () => Promise.reject(new Error('offline')) };
            out(await MM.recall(failing, 'people', doc('people'), { c, entries: [hex(19, te)], visits: {}, today: 20 }));
        """)
        self.assertEqual(got["text"], f"Ayer acertaste el hexágono en {got['place']['name']} al tercer intento.")
        self.assertEqual((got["exact"], got["source"]), ([], None))

    def test_the_explorer_says_river_sea_or_height(self):
        got = memory("""
            const { riverReach, touchesSea, RIVER_KM, ON_KM } = await import('./web/js/ext/game/shore.js');
            const reach = riverReach(w.raw, w.grid, isLand, { minKm: RIVER_KM });
            const byRiver = pool.find((x) => (reach(x)?.km ?? 99) <= ON_KM);
            const bySea = pool.find((x) => touchesSea(w.grid, w.water, x) && !((reach(x)?.km ?? 99) <= ON_KM));
            const inland = pool.find((x) => !touchesSea(w.grid, w.water, x) && !((reach(x)?.km ?? 99) <= ON_KM));
            const say = (cell) => MM.recall(app, 'explorer', doc('explorer'), { c, entries: [hex(19, cell)], visits: {}, today: 20 });
            out({ river: await say(byRiver), sea: await say(bySea), high: await say(inland), name: reach(byRiver).name, elev: w.raw.elev[inland] });
        """)
        self.assertTrue(got["river"]["text"].endswith(f"Está junto al {got['name']}."))
        self.assertIn("Natural Earth", got["river"]["source"])
        self.assertTrue(got["sea"]["text"].endswith("Tiene el mar al lado."))
        self.assertRegex(got["high"]["text"], r"Está a [^.]+ m de altitud\.$")
        self.assertTrue(got["high"]["exact"][0].endswith(f": {got['elev']} m"))
        self.assertIn("ETOPO1", got["high"]["source"])

    def test_english(self):
        got = memory("""
            out({ ...await MM.recall(app, 'land', doc('land'), { c, entries: [req(19, 'land')], visits: {}, today: 20 }),
                  when: [0, 1, 2, 3, 6].map((d) => MM.whenText(20 - d, 20, 'en')) });
        """, "en")
        self.assertEqual(got["when"], ["Today", "Yesterday", "The day before yesterday", "Three days ago", "Six days ago"])
        self.assertTrue(got["text"].startswith("Yesterday I sent you to look for a hex "), got["text"])
        self.assertIn("of the open-air farmland can be irrigated.", got["text"])
        self.assertNotRegex(got["text"] + " ".join(got["exact"]), r"\{|\b(game|adv)\.\w")


@unittest.skipUnless(NODE, "node is not installed")
class VisitsTest(unittest.TestCase):
    def test_visit_keeps_the_last_day_and_the_one_before(self):
        got = memory("""
            let v = VS.visit(null, 'land', 3);
            const first = VS.lastSeen(v, 'land', 3);
            v = VS.visit(v, 'land', 3);
            const same = JSON.stringify(v);
            v = VS.visit(v, 'land', 12);
            const later = { seen: VS.lastSeen(v, 'land', 12), tomorrow: VS.lastSeen(v, 'land', 13) };
            v = VS.visit(VS.visit(v, 'land', 14), 'people', 14);
            out({ first, same, later, v, junk: [VS.lastSeen({ v: 1, seen: { land: 'x' } }, 'land', 5), VS.visit({ v: 2, seen: { x: 1 } }, 'land', 5)] });
        """)
        self.assertIsNone(got["first"])
        self.assertEqual(got["same"], '{"v":1,"seen":{"land":3},"before":{}}')
        self.assertEqual(got["later"], {"seen": 3, "tomorrow": 12})  # a second opening on day 12 still remembers day 3
        self.assertEqual(got["v"], {"v": 1, "seen": {"land": 14, "people": 14}, "before": {"land": 12}})
        self.assertEqual(got["junk"], [None, {"v": 1, "seen": {"land": 5}, "before": {}}])


@unittest.skipUnless(NODE, "node is not installed")
class HookTest(unittest.TestCase):
    """app.game.memory and app.game.visited as the page runs them (test_game_js's stand-in app)."""

    SETUP = G.GameDockTest.SETUP + """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, product: 'spainciv',
                                data: ['personajes', 'wonders', 'resources', 'infrastructure'] } }, null);
        const D = await import('./web/js/ext/game/diary.js');
        const fipsSet = new Set(states.map((s) => s.fips));
        const land = load('consejeros_land');
    """

    def test_the_hooks_read_the_diary_and_keep_the_visits(self):
        got = run(self.SETUP + """
            const h = harness();
            const te = g.land.find((x) => w.raw.states[w.raw.owner[x]].name === 'Teruel');
            h.app.game.log({ k: 'hex', day: day - 1, cell: te, won: true, tries: 1, best: 0, points: 100, clues: 1, mode: 'normal' });
            const m = await h.app.game.memory('land', land);
            await h.app.game.visited('land');
            await h.app.game.visited('land');
            const visits = JSON.parse(mem.get('spainciv.consejeros'));
            const none = await h.app.game.memory('land', { ...land, advisor: 'economy' });
            out({ text: m.text, visits, none, day });
        """)
        self.assertTrue(got["text"].startswith("Ayer acertaste el hexágono en "), got["text"])
        self.assertEqual(got["visits"], {"v": 1, "seen": {"land": got["day"]}, "before": {}})
        self.assertIsNone(got["none"])

    def test_blocked_storage_gives_no_memory_and_no_error(self):
        got = run(self.SETUP + """
            const h = harness();
            const boom = () => { throw new Error('SecurityError'); };
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: boom, setItem: boom, removeItem: boom } });
            out({ m: await h.app.game.memory('land', land), v: (await h.app.game.visited('land')) ?? null });
        """)
        self.assertEqual(got, {"m": None, "v": None})


def static_imports(path: Path, seen=None) -> set:
    """The modules `path` loads before it runs: its static imports and theirs (not `import()`)."""
    seen = set() if seen is None else seen
    for spec in re.findall(r'^(?:import|export)\s[^;]*?\sfrom\s+"(\.[^"]+)"', path.read_text(), re.M):
        dep = (path.parent / spec).resolve()
        if dep not in seen:
            seen.add(dep)
            static_imports(dep, seen)
    return seen


class ImportsTest(unittest.TestCase):
    def test_memoria_loads_neither_the_three_cities_tab_nor_the_diary_panel(self):
        # The first advisor panel loads memoria.js: what comes with a tab or a panel must not come with it.
        game = (ROOT / "web/js/ext/game").resolve()
        closure = static_imports(game / "memoria.js")
        self.assertIn(game / "partidaBase.js", closure)  # the parser sees the imports
        for heavy in ("partida.js", "diaryPanel.js", "diaryCard.js", "partidaPanel.js"):
            self.assertNotIn(game / heavy, closure)
        # Noting a visit, or finding nothing to remember, does not need memoria.js: the game loads visits.js itself.
        index = static_imports(game / "index.js")
        self.assertIn(game / "visits.js", index)
        self.assertNotIn(game / "memoria.js", index)


if __name__ == "__main__":
    unittest.main()
