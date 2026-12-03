"""The game's diary, «Diario de a bordo» (web/js/ext/game/diary.js, diaryPanel.js, diaryCard.js; DECISIONS A140, A141,
E393-E396): what is stored and how it merges, the day numbers' dates, the lines the album gives without being stored,
what cannot be dated, the words of each line in both languages and the week card. Run with node on Spain's data;
skipped without it."""

import unittest

from tests.test_game_js import NODE, run
from tests.test_expedicion_js import BUILT
from tests import test_game_requests_js as RQ

SETUP = """
const D = await import('./web/js/ext/game/diary.js');
const DP = await import('./web/js/ext/game/diaryPanel.js');
const A = await import('./web/js/ext/game/album.js');
const M = await import('./web/js/ext/game/modes.js');
const { dateOfDay, dayNumber } = await import('./web/js/day.js');
const states = load('states');
const fipsSet = new Set(states.map((s) => s.fips));
const store = () => { const m = new Map(); return { m, getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)) }; };
const blocked = { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } };
const KEY = 'spainciv.diario';
const view = (album, stats) => A.albumView({ album: A.normalize(album, fipsSet), states, raw: w.raw, pool, firstFits: g.firstFits, stats });
const fipsOf = (name) => states.find((s) => s.name === name).fips;
const provOf = (cell) => states[w.raw.owner[cell]].fips;
const cellIn = (name) => pool.find((c) => w.raw.states[w.raw.owner[c]].name === name);
const hex = (day, cell = pool[day], extra = {}) => ({ k: 'hex', day, cell, fips: provOf(cell), won: true, tries: 3, best: 8,
  points: 92, clues: 3, mode: 'normal', ...extra });
const isLand = (i) => Number.isInteger(i) && i >= 0 && i < w.grid.size && w.raw.owner[i] >= 0;
const placeOf = (i) => `${w.raw.counties[w.raw.county[i]].name} (${w.raw.states[w.raw.owner[i]].name})`;
const ctxFor = (v, extra = {}) => ({ w, placeOf, isLand, view: v, xp: null, spoils: () => false, ...extra });
const words = (list, c) => list.map(({ day, items }) => ({ day, lines: items.map((x) => DP.itemText(x, c)?.text ?? null) }));
"""


def diary(body, lang="es"):
    return run(SETUP + body, lang)


@unittest.skipUnless(NODE, "node is not installed")
class StoreTest(unittest.TestCase):
    def test_normalize_drops_tampered_entries_and_keeps_unknown_kinds(self):
        got = diary("""
            const good = hex(4);
            const bad = [null, 'x', [], { k: 'hex' }, { ...good, day: 0 }, { ...good, day: 1.5 }, { ...good, fips: '99' },
              { ...good, cell: -1 }, { ...good, tries: 7 }, { ...good, won: false, tries: 3 }, { ...good, mode: 'hard' },
              { ...good, points: 101 }, { ...good, best: 2.5 }, { ...good, clues: 0 },
              { k: 'req', day: 2, id: 'a', conds: ['alto', 'nope'], asker: 'explorer', won: true, tries: 1, cell: 5 },
              { k: 'req', day: 2, id: 'a', conds: ['alto', 'seco'], asker: 'king', won: true, tries: 1, cell: 5 },
              { k: 'req', day: 2, id: 'a', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 2, cell: -1 },
              { k: 'xp', day: 2, n: 0, kind: 'lens', id: 'x', line: null }, { k: 'xp', day: 2, n: 3, kind: 'city', id: 'x', line: null },
              { k: 'xp', day: 2, n: 3, kind: 'lens', id: '', line: null }];
            const ok = [good, { k: 'req', day: 2, id: 'a', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 5, cell: -1 },
              { k: 'xp', day: 2, n: 3, kind: 'novedad', id: 'n', line: 2 }, { k: 'favor', day: 3, x: 1 }];
            const all = D.normalize({ entries: [...bad, ...ok] }, fipsSet);
            out({ all, n: all.length, junk: [null, 'x', { entries: 'x' }].map((d) => D.normalize(d, fipsSet)) });
        """)
        self.assertEqual(got["n"], 4)
        self.assertEqual([e["k"] for e in got["all"]], ["req", "xp", "favor", "hex"])  # by day, then kind
        self.assertEqual(got["junk"], [[], [], []])

    def test_record_is_idempotent_and_merges_with_another_tab(self):
        got = diary("""
            const s = store();
            const a = D.record(s, KEY, hex(3), fipsSet), b = D.record(s, KEY, hex(3), fipsSet);
            const once = D.read(s, KEY, fipsSet).length;
            // Another tab writes its expedition and a later mechanic's entry meanwhile.
            const doc = JSON.parse(s.getItem(KEY));
            s.setItem(KEY, JSON.stringify({ v: 1, entries: [...doc.entries, { k: 'xp', day: 3, n: 1, kind: 'lens', id: 'x', line: null },
              { k: 'favor', day: 3, x: 1 }] }));
            D.record(s, KEY, { k: 'xp', day: 3, n: 2, kind: 'wonder', id: 'y', line: null }, fipsSet);
            const stored = JSON.parse(s.getItem(KEY)).entries.map((e) => e.k + (e.n ?? ''));
            out({ a, b, once, stored, read: D.read(s, KEY, fipsSet).map((e) => e.k + (e.n ?? '')),
                  blocked: [D.record(blocked, KEY, hex(3), fipsSet), D.read(blocked, KEY, fipsSet), D.read(null, KEY, fipsSet)] });
        """)
        self.assertTrue(got["a"] and got["b"])
        self.assertEqual(got["once"], 1)
        self.assertEqual(got["stored"], ["hex", "xp1", "xp2", "favor"])
        self.assertEqual(got["read"], ["hex", "xp1", "xp2"])  # unknown kinds are kept, not read
        self.assertEqual(got["blocked"], [False, [], []])

    def test_the_cap_drops_the_oldest(self):
        got = diary("""
            const entries = Array.from({ length: D.MAX_ENTRIES + 5 }, (_, k) => ({ k: 'xp', day: 1 + (k >> 2), n: k + 1, kind: 'lens', id: 'x', line: null }));
            const s = store();
            s.setItem(KEY, JSON.stringify({ v: 1, entries }));
            D.record(s, KEY, { k: 'xp', day: 999, n: 99999, kind: 'lens', id: 'x', line: null }, fipsSet);
            const list = D.read(s, KEY, fipsSet);
            out({ n: list.length, first: list[0].n, last: list.at(-1).n });
        """)
        self.assertEqual(got["n"], 1500)
        self.assertEqual(got["first"], 7)
        self.assertEqual(got["last"], 99999)

    def test_date_of_day_is_the_inverse_of_day_number(self):
        got = diary("""
            const iso = (d) => [d.getFullYear(), d.getMonth() + 1, d.getDate()];
            out({ one: iso(dateOfDay(1)), seven: iso(dateOfDay(7)), back: [1, 7, 31, 365, 800].every((n) => dayNumber(dateOfDay(n)) === n),
                  head: DP.dateText(7), year: DP.dateText(7, 400) });
        """)
        self.assertEqual(got["one"], [2026, 11, 27])
        self.assertEqual(got["seven"], [2026, 12, 3])
        self.assertTrue(got["back"])
        self.assertEqual(got["head"], "jueves, 3 de diciembre")
        self.assertEqual(got["year"], "jueves, 3 de diciembre de 2026")


@unittest.skipUnless(NODE, "node is not installed")
class DaysTest(unittest.TestCase):
    def test_album_days_without_an_entry_become_province_only_wins(self):
        got = diary("""
            const t = fipsOf('Teruel'), c = cellIn('Teruel');
            const d = D.days({ entries: [hex(5, c)], view: view({ [t]: [2, 5] }, { played: 2, won: 2 }), stats: { played: 2, won: 2 } });
            out({ days: d.days.map(({ day, items }) => [day, items.map((x) => x.k)]), words: words(d.days, ctxFor(null)), undated: d.undated });
        """)
        self.assertEqual(got["days"], [[5, ["hex"]], [2, ["album", "new"]]])
        self.assertEqual(got["words"][1]["lines"], ["Acertaste un hexágono de Teruel.", "Teruel entra en el álbum."])
        self.assertEqual(got["undated"], {"games": 0, "requests": 0, "expeditions": 0})

    def test_what_cannot_be_dated_is_counted_not_dated(self):
        got = diary("""
            const t = fipsOf('Teruel');
            const entries = [hex(6), hex(7, pool[7], { won: false, tries: 6, best: 140 }),
              { k: 'req', day: 7, id: 'a', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 5, cell: -1 },
              { k: 'xp', day: 7, n: 3, kind: 'lens', id: 'x', line: null }, { k: 'xp', day: 7, n: 12, kind: 'lens', id: 'x', line: null }];
            const d = D.days({ entries, view: view({ [t]: [1, 2, 3] }, null), stats: { played: 10, won: 4 }, requestStats: { played: 4 }, expeditions: 9 });
            out({ undated: d.undated, logged: d.logged, lines: DP.undatedLines(d.undated), first: d.first });
        """)
        # 10 games − 2 logged − 3 album-only days; 4 requests − 1 logged; 9 sent − 1 logged (no. 12 is past the counter).
        self.assertEqual(got["undated"], {"games": 5, "requests": 3, "expeditions": 8})
        self.assertEqual(got["logged"], {"hex": 2, "req": 1, "xp": 1})
        self.assertEqual(got["lines"], ["5 partidas del hexágono sin fecha en el diario.", "3 encargos sin fecha en el diario.",
                                        "8 expediciones sin fecha en el diario."])
        self.assertEqual(got["first"], 1)

    def test_milestones_come_from_the_album(self):
        got = diary("""
            const gal = states.filter((s) => s.community.name === 'Galicia').map((s) => s.fips);
            const album = { [gal[0]]: [1, 6], [gal[1]]: [2], [gal[2]]: [3], [gal[3]]: [4], [fipsOf('Teruel')]: [5, 7, 10, 11, 12] };
            const won = 10; // days 1-7 and 10-12
            const pick = (stats) => D.days({ entries: [], view: view(album, stats), stats }).days
              .map(({ day, items }) => [day, items.filter((x) => x.k !== 'album').map((x) => x.k + ':' + (x.id ?? x.n ?? x.code ?? x.fips))]);
            const c = ctxFor(view(album, { won }));
            out({ exact: pick({ played: 10, won }), unassigned: pick({ played: 11, won: won + 1 }),
                  words: words(D.days({ entries: [], view: view(album, { won }), stats: { won } }).days, c),
                  galicia: states.find((s) => s.fips === gal[0]).community.code, gal, teruel: fipsOf('Teruel') });
        """)
        days = dict((d, items) for d, items in got["exact"])
        g, te = got["gal"], got["teruel"]
        self.assertEqual(days[1], [f"new:{g[0]}"])
        self.assertEqual(days[3], [f"new:{g[2]}", "streak:3"])
        self.assertEqual(days[4], [f"new:{g[3]}", f"community:{got['galicia']}"])  # its last province's first win
        self.assertEqual(days[5], [f"new:{te}"])
        self.assertEqual(days[7], ["mode:flat", "streak:7"])  # the 7th win opens Sin relieve (E245)
        self.assertEqual(days[6], [])
        self.assertEqual(days[12], ["streak:3"])  # a new run from day 10
        self.assertNotIn("mode:one", sum(days.values(), []))  # 30 wins not reached
        # A win the album does not hold (10 days for 11 wins): no mode is dated, the rest stays.
        self.assertFalse([x for _, items in got["unassigned"] for x in items if x.startswith("mode")])
        self.assertIn("streak:7", dict(got["unassigned"])[7])
        lines = dict((d["day"], d["lines"]) for d in got["words"])
        self.assertEqual(lines[4], ["Acertaste un hexágono de Pontevedra.", "Pontevedra entra en el álbum.",
                                    "Galicia queda completa en el álbum."])
        self.assertEqual(lines[7][-2:], ["Se abre el modo «Sin relieve».", "Siete días seguidos acertando."])

    def test_streaks_only_at_three_seven_and_thirty(self):
        got = diary("""
            const album = { [fipsOf('Teruel')]: Array.from({ length: 40 }, (_, k) => k + 1) };
            out(D.days({ entries: [], view: view(album, { won: 40 }), stats: { won: 40 } }).days
              .flatMap(({ day, items }) => items.filter((x) => x.k === 'streak').map((x) => [day, x.n])).reverse());
        """)
        self.assertEqual(got, [[3, 3], [7, 7], [30, 30]])


@unittest.skipUnless(NODE, "node is not installed")
class WordsTest(unittest.TestCase):
    LINES = """
        const te = cellIn('Teruel');
        const req = { k: 'req', day: 4, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: true, tries: 2, cell: te };
        const items = [hex(4, te), hex(5, te, { won: false, tries: 6, best: 212, points: 0, clues: 6, mode: 'flat' }),
          hex(6, te, { fips: fipsOf('Granada') }), req, { ...req, won: false, tries: 5, cell: -1 }, { k: 'mode', id: 'one' },
          { k: 'streak', n: 30 }];
        const c = ctxFor(null);
        const lines = items.map((x) => DP.itemText(x, c));
        out({ text: lines.map((l) => l.text), places: lines.map((l) => l.place?.name ?? null), states: lines[2].place.states,
              exact: DP.exactLines(items), place: placeOf(te) });
    """

    def test_lines_in_spanish(self):
        got = diary(self.LINES)
        p = got["place"]
        self.assertEqual(got["text"], [
            f"Acertaste el hexágono de {p} al tercer intento.",
            f"El hexágono era {p} y se te escapó.",
            "Acertaste el hexágono de Granada al tercer intento.",  # the hex is no longer in that province: its name only
            f"Cumpliste el encargo del Cartógrafo: un hexágono en alto y muy seco, en {p}.",
            "El encargo del Cartógrafo se quedó sin cumplir.",
            "Se abre el modo «Una pista».",
            "Treinta días seguidos acertando.",
        ])
        self.assertEqual(got["places"][2], "Granada")
        self.assertEqual(len(got["states"]), 1)
        self.assertEqual(got["exact"][1], "Hexágono: 6 de 6 intentos · mejor intento a 212 km · 0 puntos · pistas: 6/6 · modo: Sin relieve")
        self.assertIn("Encargo: 2 de 5 intentos", got["exact"])

    def test_lines_in_english_carry_no_keys_or_placeholders(self):
        got = diary(self.LINES, "en")
        self.assertEqual(got["text"][0], f"You found the hex of {got['place']} on the third try.")
        self.assertEqual(got["text"][4], "The Cartographer's request went unmet.")
        for text in got["text"] + got["exact"]:
            self.assertNotIn("{", text)
            self.assertNotIn("game.", text)
            self.assertNotIn("adv.", text)

    @unittest.skipUnless(BUILT, "expediciones.json is not built")
    def test_expedition_lines_find_their_card_by_id(self):
        got = diary("""
            const deck = load('expediciones'), wonders = load('wonders'), novedades = load('novedades').items;
            const xctx = { lensById: lenses, raw: w.raw, wonders, novedades, locale: 'es-ES' };
            const X = await import('./web/js/ext/expedicion/model.js');
            const e = X.cardFor(deck, 1), item = { k: 'xp', day: 2, n: 1, kind: e.kind, id: e.card.id, line: e.card.line ?? null };
            const nov = deck.piles.novedad[0], novItem = { k: 'xp', day: 2, n: 50, kind: 'novedad', id: nov.id, line: nov.line };
            const c = ctxFor(null, { xp: { deck, ctx: xctx } });
            out({ found: DP.itemText(item, c), want: X.cardText(xctx, e, deck.floor).finding,
                  nov: DP.findCard(deck, novItem)?.card === nov, wrongLine: DP.findCard(deck, { ...novItem, line: 99 }),
                  gone: DP.itemText({ ...item, id: 'no-such-card' }, c), loading: DP.itemText(item, ctxFor(null, { xp: undefined })).text,
                  hidden: DP.itemText(item, { ...c, spoils: () => true }).text });
        """)
        self.assertEqual(got["found"]["text"], got["want"])
        self.assertEqual(got["found"]["xp"], 1)
        self.assertTrue(got["nov"])
        self.assertIsNone(got["wrongLine"])
        self.assertEqual(got["gone"], {"text": "La carta de esta expedición ya no está en el mazo.", "place": None, "xp": 1})
        self.assertEqual(got["loading"], "Leyendo las expediciones…")
        self.assertEqual(got["hidden"], "Su hallazgo queda oculto hasta que termines el hexágono de hoy.")


@unittest.skipUnless(NODE, "node is not installed")
class WeekCardTest(unittest.TestCase):
    SETUP = """
        const texts = [];
        const ctx2 = new Proxy({}, { get: (o, k) => {
          if (k in o) return o[k];
          if (k === 'fillText') return (s) => texts.push(String(s));
          if (k === 'measureText') return (s) => ({ width: String(s).length * 10 });
          if (k === 'createLinearGradient') return () => ({ addColorStop() {} });
          return () => {};
        }, set: () => true });
        globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ctx2 }) };
        const { diaryCard } = await import('./web/js/ext/game/diaryCard.js');
        const today = 20, te = cellIn('Teruel'), gr = cellIn('Granada');
        const entries = [hex(15, te), hex(today, gr), { k: 'req', day: today, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: true, tries: 1, cell: gr },
          ...Array.from({ length: 7 }, (_, k) => ({ k: 'xp', day: 18, n: k + 1, kind: 'lens', id: 'x', line: null }))];
        const album = { [fipsOf('Teruel')]: [15], [fipsOf('Granada')]: [today], [fipsOf('Soria')]: [16] };
        const v = view(album, { won: 3 });
        const d = D.days({ entries, view: v, stats: { played: 3, won: 3 } });
        const rows = DP.cardRows(d.days, today, ctxFor(v));
    """

    def test_rows_never_name_todays_place(self):
        got = diary(self.SETUP + """
            const raw = D.weekRows(d.days, today);
            const cv = diaryCard(rows);
            out({ raw, rows: rows.map((r) => [r.date, r.text, r.xp]), texts, size: [cv.width, cv.height], gr: placeOf(gr),
                  grName: w.raw.counties[w.raw.county[gr]].name });
        """)
        raw = got["raw"]
        self.assertEqual([r["day"] for r in raw], list(range(14, 21)))
        today = raw[-1]
        self.assertTrue(today["today"])
        self.assertEqual((today["cell"], today["fips"], today["fresh"]), (None, None, False))
        self.assertEqual(today["hex"], {"won": True})
        self.assertEqual(today["req"], {"won": True})
        self.assertEqual([r[1] for r in got["rows"]][1:], ["Nueva en el álbum: Teruel", "Nueva en el álbum: Soria", "", "", "", "Hoy"])
        self.assertEqual(got["rows"][4][2], 7)
        self.assertEqual(got["size"], [1200, 630])
        self.assertIn("+2", got["texts"])  # five flags, then the rest
        self.assertIn("Distancias de cada color: regla del juego", got["texts"])
        self.assertIn("Diario de a bordo", got["texts"])
        for text in got["texts"]:
            self.assertNotIn("Granada", text)
            self.assertNotIn(got["grName"], text)

    def test_a_past_hex_without_a_new_province_names_its_place(self):
        got = diary(self.SETUP + """
            const again = D.days({ entries: [hex(19, te)], view: view({ [fipsOf('Teruel')]: [15, 19] }, { won: 2 }), stats: { won: 2 } });
            out({ row: DP.cardRows(again.days, today, ctxFor(null))[5], place: placeOf(te) });
        """, "en")
        self.assertEqual(got["row"]["text"], got["place"])
        self.assertNotIn("{", got["row"]["date"])


@unittest.skipUnless(NODE, "node is not installed")
class DockTest(unittest.TestCase):
    """The tab and the hooks as the page runs them, in test_game_js's stand-in app (test_game_requests_js's setup)."""

    SETUP = RQ.RequestTabTest.SETUP + """
        const DKEY = 'spainciv.diario';
        const logged = () => (JSON.parse(mem.get(DKEY) || '{"entries":[]}').entries);
        const diaryEl = { innerHTML: '', querySelectorAll: () => [], querySelector: () => null };
        fixed.set('#gm-panel', diaryEl);
        async function openDiary(h) {
          h.key('End');
          while (!diaryEl.innerHTML.includes('gm-diary')) await tick();
        }
    """

    def test_the_game_and_the_request_write_to_the_diary_and_the_tab_shows_it(self):
        got = RQ.run(self.SETUP + """
            const h = harness();
            await h.open();
            h.click(far);
            const afterMiss = logged().length;
            h.click(cell);
            const afterWin = logged();
            fixed.delete('#gm-panel');
            await openRequest(h);
            for (const c of wrong) h.click(c);
            fixed.set('#gm-panel', diaryEl);
            await openDiary(h);
            const selected = h.selected(), takes = h.click(far), html = diaryEl.innerHTML;
            // An expedition sent while the tab is open shows at once.
            h.app.game.log({ k: 'xp', day, n: 1, kind: 'lens', id: 'no-such-card', line: null });
            await tick();
            const after = diaryEl.innerHTML;
            h.close();
            // Reopening a finished game writes nothing new.
            const again = harness();
            await again.open();
            const reopened = logged().length;
            again.close();
            out({ afterMiss, afterWin, selected, takes, html, after, entries: logged(), reopened, day, cell, fips,
                  place: `${w.raw.counties[w.raw.county[cell]].name} (${w.raw.states[w.raw.owner[cell]].name})` });
        """)
        self.assertEqual(got["afterMiss"], 0)  # nothing until the game is over
        hex_ = got["afterWin"][0]
        self.assertEqual({k: hex_[k] for k in ("k", "day", "cell", "fips", "won", "tries", "mode")},
                         {"k": "hex", "day": got["day"], "cell": got["cell"], "fips": got["fips"], "won": True, "tries": 2, "mode": "normal"})
        self.assertEqual(got["selected"], "diary")
        self.assertFalse(got["takes"])  # the diary tab takes no guesses
        self.assertIn(f"Acertaste el hexágono de", got["html"])
        self.assertIn("al segundo intento", got["html"])
        self.assertIn("se quedó sin cumplir", got["html"])
        self.assertIn("Cifras exactas", got["html"])
        self.assertIn('data-xp="1"', got["after"])
        self.assertEqual([e["k"] for e in got["entries"]], ["hex", "req", "xp"])
        req = got["entries"][1]
        self.assertEqual((req["won"], req["tries"], req["cell"]), (False, 5, -1))
        self.assertEqual(got["reopened"], 3)

    def test_without_storage_the_tab_says_so(self):
        got = RQ.run(self.SETUP + """
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, get() { throw new Error('SecurityError'); } });
            const h = harness();
            await h.open();
            await openDiary(h);
            const html = diaryEl.innerHTML;
            h.close();
            out({ html, ok: h.app.game.log({ k: 'xp', day, n: 1, kind: 'lens', id: 'x', line: null }) });
        """)
        self.assertIn("Este navegador no deja guardar el diario.", got["html"])
        self.assertFalse(got["ok"])


if __name__ == "__main__":
    unittest.main()
