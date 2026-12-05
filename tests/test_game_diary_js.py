"""The game's diary, «Diario de a bordo» (web/js/ext/game/diary.js, diaryPanel.js, diaryCard.js; DECISIONS A140, A141,
E393-E396): what is stored and how it merges, the day numbers' dates, the lines the album gives without being stored,
what cannot be dated, the words of each line in both languages and the week card. Run with node on Spain's data;
skipped without it."""

import html
import json
import os
import re
import subprocess
import unittest

from pipeline.core.paths import ROOT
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
const hex = (day, cell = pool[day], extra = {}) => ({ k: 'hex', day, cell, ...D.placeIds(w.raw, cell, fipsSet), won: true,
  tries: 3, best: 8, points: 92, clues: 3, mode: 'normal', ...extra });
// A daily «Tres ciudades» game as app.game.log writes it: each founding with its place codes (A343).
const pt = (day, cells = [pool[day], pool[day + 1], pool[day + 2]], extra = {}) => ({ k: 'pt', day, cells,
  fips: cells.map((c) => D.placeIds(w.raw, c, fipsSet).fips), munis: cells.map((c) => D.placeIds(w.raw, c, fipsSet).muni),
  gov: null, won: false, ...extra });
const xp = (day, n, from = n, extra = {}) => ({ k: 'xp', day, n, from, kind: 'lens', id: 'x', line: null, fp: '1|2|', ...extra });
const isLand = (i) => Number.isInteger(i) && i >= 0 && i < w.grid.size && w.raw.owner[i] >= 0;
const placeOf = (i) => `${w.raw.counties[w.raw.county[i]].name} (${w.raw.states[w.raw.owner[i]].name})`;
const ctxFor = (v, extra = {}) => ({ w, placeOf, isLand, view: v, xp: null, spoils: () => false, ...extra });
const words = (list, c) => list.map(({ day, items }) => ({ day, lines: items.map((x) => DP.itemText(x, c)?.text ?? null) }));
"""


def diary(body, lang="es"):
    return run(SETUP + body, lang)


@unittest.skipUnless(NODE, "node is not installed")
class StoreTest(unittest.TestCase):
    def test_normalize_drops_tampered_entries_and_unknown_kinds(self):
        got = diary("""
            const good = hex(4);
            const lost = { k: 'req', day: 2, id: 'a', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 5, cell: -1,
              fips: null, muni: null };
            const met = { ...lost, day: 3, won: true, tries: 2, cell: good.cell, fips: good.fips, muni: good.muni };
            const bad = [null, 'x', [], { k: 'hex' }, { ...good, day: 0 }, { ...good, day: 1.5 }, { ...good, fips: '99' },
              { ...good, cell: -1 }, { ...good, tries: 7 }, { ...good, won: false, tries: 3 }, { ...good, mode: 'hard' },
              { ...good, points: 101 }, { ...good, best: 2.5 }, { ...good, clues: 0 }, { ...good, muni: 7 }, { ...good, muni: undefined },
              { ...met, conds: ['alto', 'nope'] }, { ...met, asker: 'king' }, { ...lost, tries: 2 }, { ...lost, fips: good.fips },
              { ...met, muni: undefined },
              xp(2, 0), xp(2, 3, 3, { kind: 'city' }), xp(2, 3, 3, { id: '' }), xp(2, 3, 4), xp(2, 3, 0), { ...xp(2, 3), from: undefined },
              { ...xp(2, 3), fp: undefined }, xp(2, 3, 3, { fp: '' }),
              { k: 'favor', day: 3, x: 1 }];
            const ok = [good, lost, met, xp(2, 3, 1, { kind: 'novedad', id: 'n', line: 2 })];
            const all = D.normalize({ entries: [...bad, ...ok] }, fipsSet);
            out({ all, n: all.length, junk: [null, 'x', { entries: 'x' }].map((d) => D.normalize(d, fipsSet)) });
        """)
        self.assertEqual(got["n"], 4)
        self.assertEqual([e["k"] for e in got["all"]], ["req", "xp", "req", "hex"])  # by day, then kind
        self.assertEqual(got["all"][1]["from"], 1)
        self.assertEqual(got["junk"], [[], [], []])

    def test_record_is_idempotent_and_merges_with_another_tab(self):
        got = diary("""
            const s = store();
            const a = D.record(s, KEY, hex(3), fipsSet), b = D.record(s, KEY, hex(3, pool[3], { mode: 'one', tries: 1 }), fipsSet);
            const kept = D.read(s, KEY, fipsSet);
            // Another tab writes its expedition meanwhile, and an entry of a kind a later version of the diary writes.
            const doc = JSON.parse(s.getItem(KEY)), later = { k: 'cities', day: 3, code: 'abc' };
            s.setItem(KEY, JSON.stringify({ v: 1, entries: [...doc.entries, xp(3, 1), later, { k: 'huge', day: 3, x: 'x'.repeat(5000) }] }));
            D.record(s, KEY, xp(3, 2, 2, { kind: 'wonder', id: 'y' }), fipsSet);
            const stored = JSON.parse(s.getItem(KEY)).entries;
            out({ a, b, kept: [kept.length, kept[0].mode, kept[0].tries], stored: stored.map((e) => e.k + (e.n ?? '')),
                  later: stored.find((e) => e.k === 'cities'), read: D.read(s, KEY, fipsSet).map((e) => e.k + (e.n ?? '')),
                  blocked: [D.record(blocked, KEY, hex(3), fipsSet), D.read(blocked, KEY, fipsSet), D.read(null, KEY, fipsSet)] });
        """)
        self.assertTrue(got["a"] and got["b"])
        self.assertEqual(got["kept"], [1, "normal", 3])  # writing a day's hex again changes nothing
        self.assertEqual(got["stored"], ["hex", "xp1", "xp2", "cities"])  # a later version's entry is kept, an outsized one not
        self.assertEqual(got["later"], {"k": "cities", "day": 3, "code": "abc"})
        self.assertEqual(got["read"], ["hex", "xp1", "xp2"])  # and ignored on read
        self.assertEqual(got["blocked"], [False, [], []])

    def test_a_later_versions_document_is_never_written_over(self):
        got = diary("""
            const s = store(), doc = JSON.stringify({ v: 2, entries: [hex(3)], more: 1 });
            s.setItem(KEY, doc);
            out({ ok: D.record(s, KEY, hex(4), fipsSet), same: s.getItem(KEY) === doc, read: D.read(s, KEY, fipsSet).length });
        """)
        self.assertEqual(got, {"ok": False, "same": True, "read": 1})

    def test_each_kind_has_its_own_cap_so_expeditions_never_push_out_a_hex(self):
        got = diary("""
            // A hex on day 1, then far more expeditions than the cap, all later.
            const entries = [hex(1), ...Array.from({ length: D.MAX_PER_KIND + 5 }, (_, k) => xp(2 + (k >> 6), k + 1))];
            const s = store();
            s.setItem(KEY, JSON.stringify({ v: 1, entries }));
            D.record(s, KEY, xp(999, 99999), fipsSet);
            const list = D.read(s, KEY, fipsSet), xps = list.filter((e) => e.k === 'xp');
            out({ hexes: list.filter((e) => e.k === 'hex').length, n: xps.length, first: xps[0].n, last: xps.at(-1).n });
        """)
        self.assertEqual(got["hexes"], 1)
        self.assertEqual(got["n"], 1000)
        self.assertEqual(got["first"], 7)
        self.assertEqual(got["last"], 99999)

    def test_a_three_cities_game_is_cleaned_and_known_by_its_day(self):
        got = diary("""
            const good = pt(5), one = pt(6, [pool[9]], { gov: 'land', won: true });
            const bad = [{ ...good, cells: [] }, { ...good, cells: [1, 2, 3, 4], fips: [null, null, null, null], munis: [null, null, null, null] },
              { ...good, cells: [pool[1], pool[1], pool[2]] }, { ...good, cells: [-1, pool[2], pool[3]] }, { ...good, fips: good.fips.slice(1) },
              { ...good, munis: [...good.munis.slice(1), 7] }, { ...good, fips: ['99', ...good.fips.slice(1)] }, { ...good, gov: 'king' },
              { ...good, gov: 'explorer' }, { ...good, gov: undefined }, { ...good, won: 'yes' }, { ...good, cells: 'abc' }];
            const all = D.normalize({ entries: [...bad, good, { ...good, won: true }, one] }, fipsSet);
            // The first one written stays, and each kind has its own cap.
            const many = Array.from({ length: D.MAX_PER_KIND + 3 }, (_, k) => pt(k + 1, [pool[k % 50]]));
            const capped = D.normalize({ entries: [hex(1), ...many] }, fipsSet);
            out({ all, n: all.length, kinds: D.KINDS, capped: [capped.filter((e) => e.k === 'pt').length, capped.filter((e) => e.k === 'hex').length,
                  capped.find((e) => e.k === 'pt').day], size: JSON.stringify(pt(999999, [46655, 46654, 46653], { gov: 'knowledge' })).length });
        """)
        self.assertEqual(got["n"], 2)
        self.assertEqual(got["all"][0]["won"], False)  # pt:5 written twice: the first stays
        self.assertEqual((got["all"][1]["gov"], got["all"][1]["won"], len(got["all"][1]["cells"])), ("land", True, 1))
        self.assertEqual(got["kinds"], ["hex", "req", "pt", "xp"])
        self.assertEqual(got["capped"], [1000, 1, 4])
        # A diary of before this kind keeps a «Tres ciudades» entry as one of a later version's (MAX_FOREIGN, 2000).
        self.assertLess(got["size"], 2000)

    def test_an_older_reader_keeps_a_three_cities_entry_it_does_not_know(self):
        """A diary of before A343 (this module without the "pt" kind): it writes its own entries and carries the new one
        over."""
        import tempfile
        src = (ROOT / "web" / "js" / "ext" / "game" / "diary.js").read_text(encoding="utf-8")
        old = src.replace('KINDS = Object.freeze(["hex", "req", "pt", "xp"])', 'KINDS = Object.freeze(["hex", "req", "xp"])')
        old = old.replace('if (k === "pt") {', 'if (false) {')
        self.assertEqual(len(old), len(src) - len(", \"pt\"") - len("k === \"pt\"") + len("false"))  # both replaced
        with tempfile.NamedTemporaryFile("w", suffix=".js", dir=ROOT / "web" / "js" / "ext" / "game", delete=False) as f:
            f.write(old)
        try:
            got = diary(f"""
                const OLD = await import('./web/js/ext/game/{os.path.basename(f.name)}');
                const s = store();
                D.record(s, KEY, pt(4), fipsSet);
                OLD.record(s, KEY, hex(5), fipsSet);
                out({{ stored: JSON.parse(s.getItem(KEY)).entries.map((e) => e.k), old: OLD.read(s, KEY, fipsSet).map((e) => e.k),
                       now: D.read(s, KEY, fipsSet).map((e) => e.k) }});
            """)
        finally:
            os.unlink(f.name)
        self.assertEqual(got, {"stored": ["hex", "pt"], "old": ["hex"], "now": ["pt", "hex"]})

    def test_date_of_day_is_the_inverse_of_day_number(self):
        got = diary("""
            const iso = (d) => [d.getFullYear(), d.getMonth() + 1, d.getDate()];
            out({ one: iso(dateOfDay(1)), seven: iso(dateOfDay(7)), back: [1, 7, 31, 365, 800].every((n) => dayNumber(dateOfDay(n)) === n),
                  head: D.dateText(7), year: D.dateText(7, 400) });
        """)
        self.assertEqual(got["one"], [2026, 11, 27])
        self.assertEqual(got["seven"], [2026, 12, 3])
        self.assertTrue(got["back"])
        self.assertEqual(got["head"], "jueves, 3 de diciembre")
        self.assertEqual(got["year"], "jueves, 3 de diciembre de 2026")

    def test_date_of_day_is_the_inverse_in_far_time_zones(self):
        # UTC+14, UTC-8 (with summer time) and UTC-11: the day's local date never slips by one.
        script = """
            const { dateOfDay, dayNumber } = await import('./web/js/day.js');
            const days = Array.from({ length: 800 }, (_, k) => k + 1);
            console.log(JSON.stringify({ back: days.filter((n) => dayNumber(dateOfDay(n)) !== n),
              one: [dateOfDay(1).getFullYear(), dateOfDay(1).getMonth() + 1, dateOfDay(1).getDate()],
              zone: Intl.DateTimeFormat().resolvedOptions().timeZone }));
        """
        for tz in ("Pacific/Kiritimati", "America/Los_Angeles", "Pacific/Pago_Pago"):
            res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True,
                                 env={**os.environ, "TZ": tz})
            self.assertEqual(res.returncode, 0, res.stderr)
            got = json.loads(res.stdout)
            self.assertEqual(got["zone"], tz)
            self.assertEqual(got["back"], [], tz)
            self.assertEqual(got["one"], [2026, 11, 27], tz)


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
        self.assertEqual(got["undated"], {"games": 0, "requests": 0, "upTo": 0})

    def test_what_cannot_be_dated_is_counted_not_dated(self):
        got = diary("""
            const t = fipsOf('Teruel');
            const entries = [hex(6), hex(7, pool[7], { won: false, tries: 6, best: 140 }),
              { k: 'req', day: 7, id: 'a', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 5, cell: -1, fips: null, muni: null },
              xp(7, 3), xp(7, 12, 10)];
            const d = D.days({ entries, view: view({ [t]: [1, 2, 3] }, null), stats: { played: 10, won: 4 }, requestStats: { played: 4 }, expeditions: 12 });
            const about = DP.totalLines(d.dated), ones = DP.totalLines({ hex: 1, req: 1, xp: 1 }), zeros = DP.totalLines({ hex: 1, req: 0, xp: 0 });
            const one = DP.undatedLines({ games: 0, requests: 0, upTo: 1 });
            out({ undated: d.undated, dated: d.dated, lines: DP.undatedLines(d.undated), first: d.first, about, ones, zeros, one });
        """)
        # 10 games − 2 logged − 3 album days; 4 requests − 1 logged; expeditions: the number before the first logged one.
        self.assertEqual(got["undated"], {"games": 5, "requests": 3, "upTo": 2})
        self.assertEqual(got["dated"], {"hex": 5, "req": 1, "pt": 0, "xp": 2})
        self.assertEqual(got["lines"]["lines"], ["5 partidas del hexágono sin fecha en el diario.", "3 encargos sin fecha en el diario.",
                                                 "Las expediciones hasta la 2 no tienen fecha en el diario."])
        self.assertEqual(got["lines"]["note"], "El diario no guardó sus días, así que no se les pone ninguno.")
        self.assertEqual(got["one"], {"lines": ["La expedición 1 no tiene fecha en el diario."],
                                      "note": "El diario no guardó su día, así que no se le pone uno."})
        self.assertEqual(got["first"], 1)
        self.assertEqual(got["about"], ["5 partidas del hexágono con fecha.", "Un encargo con fecha.", "2 expediciones con fecha."])
        self.assertEqual(got["ones"], ["Una partida del hexágono con fecha.", "Un encargo con fecha.", "Una expedición con fecha."])
        self.assertEqual(got["zeros"], ["Una partida del hexágono con fecha."])  # no zero counts

    def test_the_chroniclers_cards_are_kept_as_its_own_and_never_date_the_counter(self):
        # «España por descubrir» on: the chronicler's card is logged with from = n and `cronista` (expedicion/index.js),
        # and only the fixed order's cards say where the undated expeditions end.
        got = diary("""
            const kept = D.normalize({ entries: [xp(2, 9, 9, { cronista: true }), xp(2, 4, 4, { cronista: false }),
              xp(2, 5, 5, { cronista: 'yes' }), xp(2, 6)] }, fipsSet);
            const both = D.days({ entries: [xp(3, 2, 2, { cronista: true }), xp(3, 7, 6)], expeditions: 7 });
            const only = D.days({ entries: [xp(3, 40, 40, { cronista: true })], expeditions: 5 });
            out({ kept: kept.map((e) => [e.n, e.cronista ?? null]), both: both.undated.upTo, only: only.undated.upTo });
        """)
        self.assertEqual(got["kept"], [[6, None], [9, True]])
        self.assertEqual(got["both"], 5)  # no. 2 was the chronicler's: the counter stood at 5 before no. 7
        self.assertEqual(got["only"], 5)  # the counter itself, never the chronicler's card number

    def test_skipped_expedition_numbers_are_never_undated(self):
        # The button skips a card that would give today's hex away (expedicion/model.js nextTurn): no. 5 is never sent.
        got = diary("""
            const skipped = D.days({ entries: [xp(7, 1), xp(7, 2), xp(7, 3), xp(7, 4), xp(7, 6, 5)], expeditions: 6 });
            const before = D.days({ entries: [xp(7, 8, 7), xp(7, 9)], expeditions: 9 });
            const none = D.days({ entries: [], expeditions: 9 });
            out({ skipped: [skipped.undated, DP.undatedLines(skipped.undated)], before: before.undated.upTo,
                  none: DP.undatedLines(none.undated) });
        """)
        self.assertEqual(got["skipped"], [{"games": 0, "requests": 0, "upTo": 0}, {"lines": [], "note": None}])
        self.assertEqual(got["before"], 6)  # the counter stood at 6 when no. 8 was sent from the button's 7
        self.assertEqual(got["none"]["lines"], ["Las expediciones hasta la 9 no tienen fecha en el diario."])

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
                                    "Comunidad completa en el álbum: Galicia."])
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
        const req = { k: 'req', day: 4, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: true, tries: 2, cell: te,
          ...D.placeIds(w.raw, te, fipsSet) };
        // A rebuilt grid: the stored municipality is no longer the one at that cell.
        const moved = { muni: '00000' };
        const items = [hex(4, te), hex(5, te, { won: false, tries: 6, best: 212, points: 0, clues: 6, mode: 'flat' }),
          hex(6, te, { fips: fipsOf('Granada'), ...moved }), req, { ...req, won: false, tries: 5, cell: -1, fips: null, muni: null },
          { k: 'mode', id: 'one' }, { k: 'streak', n: 30 }, { ...req, ...moved }, { ...req, ...moved, fips: null }];
        const c = ctxFor(null);
        const lines = items.map((x) => DP.itemText(x, c));
        out({ text: lines.map((l) => l.text), places: lines.map((l) => l.place?.name ?? null), states: lines[2].place.states,
              linked: lines.map((l) => (l.place ? l.text.slice(l.at, l.at + l.place.name.length) : null)),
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
            "Cumpliste el encargo del Cartógrafo: un hexágono en alto y muy seco, en Teruel.",  # moved: its province
            "Cumpliste el encargo del Cartógrafo: un hexágono en alto y muy seco.",  # moved, no province kept: no place
        ])
        self.assertEqual(got["linked"], got["places"])  # the link is the place's own words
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

    PT = """
        const te = cellIn('Teruel'), gr = cellIn('Granada');
        const three = pt(4, [te, gr, pool[3]]), gov = pt(5, [te], { gov: 'land', won: true }), two = pt(6, [te, gr]);
        // A rebuilt grid: the first city's municipality is no longer the one at its cell, then no province either.
        const moved = { ...three, day: 7, munis: ['00000', ...three.munis.slice(1)] }, gone = { ...moved, day: 8, fips: [null, ...three.fips.slice(1)] };
        const items = [three, gov, two, pt(9, [te]), moved, gone];
        const lines = items.map((x) => DP.itemText(x, ctxFor(null)));
        const d = D.days({ entries: [hex(4, te), three, { k: 'req', day: 4, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: false,
          tries: 5, cell: -1, fips: null, muni: null }] });
        out({ text: lines.map((l) => l.text), linked: lines.map((l) => (l.place ? l.text.slice(l.at, l.at + l.place.name.length) : null)),
              places: lines.map((l) => l.place?.name ?? null), exact: DP.exactLines(items), place: placeOf(te),
              order: d.days[0].items.map((x) => x.k), totals: DP.totalLines(d.dated) });
    """

    def test_three_cities_lines(self):
        got = diary(self.PT)
        p = got["place"]
        self.assertEqual(got["text"], [
            f"Fundaste tu primera ciudad de «Tres ciudades» en {p} y dos más.",
            f"Fundaste tu primera ciudad de «Tres ciudades» en {p} y dejaste el resto al Agrimensor mayor.",
            f"Fundaste tu primera ciudad de «Tres ciudades» en {p} y otra más.",
            f"Fundaste tu ciudad de «Tres ciudades» en {p}.",
            "Fundaste tu primera ciudad de «Tres ciudades» en Teruel y dos más.",  # moved: its province only
            "Jugaste la partida del día de «Tres ciudades».",  # moved, no province kept: no place
        ])
        self.assertEqual(got["linked"], got["places"])
        self.assertEqual(got["exact"][:2], ["Tres ciudades: 3 ciudades · gobernó: — · victoria del Patrimonio: no",
                                            "Tres ciudades: una ciudad · gobernó: Agrimensor mayor · victoria del Patrimonio: sí"])
        self.assertEqual(got["order"], ["hex", "req", "pt"])
        self.assertIn("Una partida del día de «Tres ciudades» con fecha.", got["totals"])

    def test_three_cities_lines_in_english(self):
        got = diary(self.PT, "en")
        self.assertEqual(got["text"][1], f"You founded your first city in “Three cities” in {got['place']} and left the rest to the Surveyor General.")
        self.assertEqual(got["exact"][0], "Three cities: 3 cities · governed by: — · Heritage victory: no")
        for text in got["text"] + got["exact"] + got["totals"]:
            self.assertTrue("{" not in text and not re.search(r"\b(game|adv)\.\w", text), text)

    XP = """
        const deck = load('expediciones'), wonders = load('wonders'), novedades = load('novedades').items;
        const xctx = { lensById: lenses, raw: w.raw, wonders, novedades, locale: 'es-ES' };
        const X = await import('./web/js/ext/expedicion/model.js');
        // What ext/expedicion logs when it sends expedition n.
        const sent = (n, day = 2) => { const e = X.cardFor(deck, n); return { k: 'xp', day, n, from: n, kind: e.kind, id: e.card.id,
          line: e.card.line ?? null, fp: X.cardPrint(e.card) }; };
        const c = ctxFor(null, { xp: { deck, ctx: xctx } });
        const nLens = deck.order.findIndex(([k]) => deck.kinds[k] === 'lens') + 1;
        const nNov = deck.order.findIndex(([k]) => deck.kinds[k] === 'novedad') + 1;
    """

    @unittest.skipUnless(BUILT, "expediciones.json is not built")
    def test_expedition_lines_show_card_n_while_it_is_the_card_dealt(self):
        got = diary(self.XP + """
            const item = sent(nLens), nov = sent(nNov);
            out({ found: DP.itemText(item, c), want: X.cardText(xctx, X.cardFor(deck, nLens), deck.floor).finding,
                  nov: DP.findCard(deck, nov)?.card === X.cardFor(deck, nNov).card, wrongLine: DP.findCard(deck, { ...nov, line: 99 }),
                  gone: DP.itemText({ ...item, id: 'no-such-card' }, c), loading: DP.itemText(item, ctxFor(null, { xp: undefined })),
                  failed: DP.itemText(item, ctxFor(null, { xp: DP.XP_FAILED })), hidden: DP.itemText(item, { ...c, spoils: () => true }),
                  n: nLens });
        """)
        n = got["n"]
        self.assertEqual(got["found"]["text"], got["want"])
        self.assertEqual(got["found"]["xp"], n)  # the button opens card n, the card the line describes
        self.assertTrue(got["nov"])
        self.assertIsNone(got["wrongLine"])
        self.assertEqual(got["gone"], {"text": f"La carta de la expedición {n} ha cambiado o ya no está en el mazo.", "place": None,
                                       "at": -1, "xp": None})  # no button: it would open another card
        self.assertEqual((got["loading"]["text"], got["loading"]["xp"]), (f"Leyendo la expedición {n}…", None))
        self.assertEqual(got["failed"]["text"], f"No se pudo leer la expedición {n}. Se intentará otra vez al volver a esta pestaña.")
        self.assertIsNone(got["failed"]["xp"])  # a failed read is not a claim about the deck
        self.assertEqual(got["hidden"]["text"], "Su hallazgo queda oculto hasta que termines el hexágono de hoy.")
        self.assertEqual(got["hidden"]["xp"], n)

    @unittest.skipUnless(BUILT, "expediciones.json is not built")
    def test_a_rebuilt_deck_never_puts_another_finding_under_an_old_date(self):
        got = diary(self.XP + """
            const item = sent(nLens), at = deck.order[nLens - 1], card = deck.piles.lens[at[1]];
            // A lens refresh: the card keeps its id, its place and value change.
            const other = deck.piles.lens.find((x) => x.level === card.level && x.cell !== card.cell);
            const refreshed = { ...deck, piles: { ...deck.piles, lens: deck.piles.lens.map((x) => (x === card
              ? { ...x, cell: other.cell, cells: other.cells, units: other.units, value: other.value } : x)) } };
            // A rebuild that reorders: the same card, unchanged, now dealt at another number.
            const order = [...deck.order], j = nLens % order.length;
            [order[nLens - 1], order[j]] = [order[j], order[nLens - 1]];
            const reordered = { ...deck, order };
            const same = { ...deck, piles: { ...deck.piles } }; // rebuilt with nothing changed
            const line = (d) => DP.itemText(item, ctxFor(null, { xp: { deck: d, ctx: xctx } }));
            out({ refreshed: line(refreshed), reordered: line(reordered), same: line(same).xp, n: nLens,
                  moved: DP.findCard(reordered, { ...item, n: j + 1 })?.card === card });
        """)
        gone = f"La carta de la expedición {got['n']} ha cambiado o ya no está en el mazo."
        self.assertEqual((got["refreshed"]["text"], got["refreshed"]["xp"]), (gone, None))
        self.assertEqual((got["reordered"]["text"], got["reordered"]["xp"]), (gone, None))
        self.assertEqual(got["same"], got["n"])
        self.assertTrue(got["moved"])  # found again only at the number that now deals it, which the entry does not have

    @unittest.skipUnless(BUILT, "expediciones.json is not built")
    def test_a_failed_deck_read_says_so_and_the_next_paint_tries_again(self):
        got = diary(self.XP + """
            setCountry({ country: { ...world.country, data: ['expediciones', 'wonders', 'novedades'] } }, null);
            let fails = 1, calls = 0;
            const app = { w, lensById: lenses, data: {}, game: {}, async loadData(n) {
              calls++;
              if (n === 'expediciones' && fails-- > 0) throw new Error('offline');
              return (this.data[n] = load(n));
            } };
            const el = { innerHTML: '', parentElement: null, querySelector: () => null, querySelectorAll: () => [] };
            const o = { w, view: null, storageOk: true, entries: [sent(nLens)], stats: null, requestStats: null, today: 2,
              placeOf, isLand, onImage() {} };
            const settle = async () => { for (let k = 0; k < 20; k++) await new Promise((r) => setTimeout(r, 0)); };
            console.warn = () => {};
            DP.renderDiary(el, app, o);
            const first = el.innerHTML;
            await settle();
            const failed = el.innerHTML;
            DP.renderDiary(el, app, o);
            await settle();
            out({ first, failed, again: el.innerHTML, calls, want: X.cardText(xctx, X.cardFor(deck, nLens), deck.floor).finding, n: nLens });
        """)
        n = got["n"]
        self.assertIn(f"Leyendo la expedición {n}", got["first"])
        self.assertIn(f"No se pudo leer la expedición {n}", got["failed"])
        self.assertNotIn("ha cambiado", got["failed"])
        self.assertNotIn("data-xp", got["failed"])
        self.assertIn(f'data-xp="{n}"', got["again"])
        self.assertIn(html.escape(got["want"], quote=False), got["again"])


    @unittest.skipUnless(BUILT, "expediciones.json is not built")
    def test_the_chroniclers_card_has_no_number_on_its_button(self):
        got = diary(self.XP + """
            setCountry({ country: { ...world.country, data: ['expediciones', 'wonders', 'novedades'] } }, null);
            const app = { w, lensById: lenses, data: {}, game: {}, async loadData(n) { return (this.data[n] = load(n)); } };
            const el = { innerHTML: '', parentElement: null, querySelector: () => null, querySelectorAll: () => [] };
            const o = { w, view: null, storageOk: true, entries: [{ ...sent(nLens), from: nLens, cronista: true }], stats: null,
              requestStats: null, today: 2, placeOf, isLand, onImage() {} };
            DP.renderDiary(el, app, o);
            for (let k = 0; k < 20; k++) await new Promise((r) => setTimeout(r, 0));
            out({ html: el.innerHTML, n: nLens });
        """)
        self.assertIn(f'data-xp="{got["n"]}"', got["html"])  # it still opens card n, as the chronicler's link does
        self.assertIn('aria-label="Abrir la tarjeta que eligió el cronista">Expedición del cronista</button>', got["html"])
        self.assertNotIn(f'>Expedición {got["n"]}<', got["html"])

@unittest.skipUnless(NODE, "node is not installed")
class WeekCardTest(unittest.TestCase):
    SETUP = """
        const texts = [];
        const ctx2 = new Proxy({}, { get: (o, k) => {
          if (k in o) return o[k];
          if (k === 'fillText') return (s) => texts.push(String(s));
          if (k === 'measureText') return (s) => ({ width: String(s).length * 8 }); // about 16 px sans
          if (k === 'createLinearGradient') return () => ({ addColorStop() {} });
          return () => {};
        }, set: () => true });
        globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ctx2 }) };
        const { diaryCard } = await import('./web/js/ext/game/diaryCard.js');
        const today = 20, te = cellIn('Teruel'), gr = cellIn('Granada');
        const ca = cellIn('Cádiz');
        const entries = [hex(15, te), hex(today - 1, ca), hex(today, gr),
          { k: 'req', day: today, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: true, tries: 1, cell: gr },
          pt(today - 3, undefined, { won: true }), pt(today - 2),
          ...Array.from({ length: 7 }, (_, k) => xp(18, k + 1))];
        const album = { [fipsOf('Teruel')]: [15], [fipsOf('Granada')]: [today], [fipsOf('Soria')]: [16] };
        const v = view(album, { won: 3 });
        const d = D.days({ entries, view: v, stats: { played: 3, won: 3 } });
        const rows = DP.cardRows(d.days, today, ctxFor(v));
    """

    def test_rows_never_name_todays_place(self):
        got = diary(self.SETUP + """
            const raw = D.weekRows(d.days, today);
            const cv = diaryCard(rows);
            const { t } = await import('./web/js/i18n.js');
            const legend = ['won', 'lost', 'unplayed', 'reqWon', 'reqLost', 'ptWon', 'ptPlayed', 'xp'].map((k) => t(`game.diary.card.${k}`, { km: t('game.km', { n: 25 }) }));
            out({ raw, rows: rows.map((r) => [r.date, r.text, r.xp]), texts, size: [cv.width, cv.height], gr: placeOf(gr),
                  names: [gr, ca].map((c) => w.raw.counties[w.raw.county[c]].name), legend });
        """)
        raw = got["raw"]
        self.assertEqual([r["day"] for r in raw], list(range(14, 21)))
        yesterday, today = raw[-2], raw[-1]
        self.assertTrue(today["today"] and yesterday["yesterday"])
        for row in (yesterday, today):  # yesterday's hex is still today's for a player some hours behind
            self.assertEqual((row["cell"], row["muni"], row["fips"], row["fresh"]), (None, None, None, False))
            self.assertEqual(row["hex"], {"won": True})
        self.assertEqual(today["req"], {"won": True})
        # The daily «Tres ciudades» gets its own mark (A343): won with the Heritage victory, or only played.
        self.assertEqual([r["pt"] for r in raw], [None, None, None, {"won": True}, {"won": False}, None, None])
        self.assertEqual([r[1] for r in got["rows"]][1:], ["Nueva en el álbum: Teruel", "Nueva en el álbum: Soria", "", "", "Ayer", "Hoy"])
        self.assertEqual(len(got["legend"]), 8)
        for label in got["legend"]:
            self.assertIn(label, got["texts"])  # every legend entry drawn whole, none cut short with «…»
        self.assertEqual(got["rows"][4][2], 7)
        self.assertEqual(got["size"], [1200, 630])
        self.assertIn("+2", got["texts"])  # five flags, then the rest
        self.assertIn("Sin jugar", got["texts"])  # the empty outline of a day not played
        self.assertIn("Hexágono acertado (a 25 km o menos)", got["texts"])
        self.assertNotIn("Distancias de cada color: regla del juego", got["texts"])  # one band: the won label says it
        self.assertIn("Diario de a bordo", got["texts"])
        for text in got["texts"]:
            for name in ["Granada", "Cádiz", *got["names"]]:
                self.assertNotIn(name, text)

    def test_a_past_hex_without_a_new_province_names_its_place(self):
        got = diary(self.SETUP + """
            const again = D.days({ entries: [hex(18, te), hex(17, te, { won: false, tries: 6 })],
              view: view({ [fipsOf('Teruel')]: [15, 18] }, { won: 2 }), stats: { won: 2 } });
            const mine = DP.cardRows(again.days, today, ctxFor(null));
            out({ row: mine[4], lost: mine[3].text, place: placeOf(te) });
        """, "en")
        self.assertEqual(got["row"]["text"], f"Found in {got['place']}")
        self.assertEqual(got["lost"], f"Got away: {got['place']}")
        self.assertNotIn("{", got["row"]["date"])


@unittest.skipUnless(NODE, "node is not installed")
class ProgressTest(unittest.TestCase):
    """«Llevar mi progreso» (web/js/ext/game/progress.js): the file holds every entry the site keeps in this browser,
    and opening it writes them back, each read again through its module's own normalize()."""

    PRELUDE = """
        const G = await import('./web/js/ext/game/progress.js');
        const storage = (init = {}) => {
          const m = new Map(Object.entries(init));
          return { m, get length() { return m.size; }, key: (k) => [...m.keys()][k] ?? null, getItem: (k) => m.get(k) ?? null,
                   setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) };
        };
    """

    def test_the_file_holds_this_sites_entries_and_comes_back_whole(self):
        got = diary(self.PRELUDE + """
            const from = storage({ 'spainciv.game': '{"stats":{"played":3}}', [KEY]: '{"v":1,"entries":[]}',
              'spainciv.explore': '[1,2]', 'spainciv.game.probe': '1', 'usaciv.game': '{}', 'civusa.recentLenses': '[]' });
            const doc = G.collect(from, 'spainciv');
            const text = JSON.stringify(doc), to = storage({ 'spainciv.game': 'old', 'spainciv.welcome': '1' });
            const items = G.parse(text, 'spainciv'), n = G.restore(to, 'spainciv', items);
            out({ doc, n, to: Object.fromEntries(to.m), otherSite: G.parse(text, 'usaciv') });
        """)
        self.assertEqual(got["doc"], {"product": "spainciv", "format": 1, "items": {
            "game": '{"stats":{"played":3}}', "diario": '{"v":1,"entries":[]}', "explore": "[1,2]"}})
        self.assertEqual(got["n"], 3)
        self.assertEqual(got["to"], {"spainciv.game": '{"stats":{"played":3}}', "spainciv.welcome": "1",
                                     "spainciv.diario": '{"v":1,"entries":[]}', "spainciv.explore": "[1,2]"})
        self.assertIsNone(got["otherSite"])

    def test_a_file_that_is_not_progress_is_refused_and_odd_items_left_out(self):
        got = diary(self.PRELUDE + """
            const doc = (x) => JSON.stringify({ product: 'spainciv', format: 1, ...x });
            out({ bad: ['{', 'null', '[]', doc({ format: 2, items: { game: '{}' } }), doc({ items: 'x' }), doc({ items: {} }),
                        doc({ items: { game: 3 } }), 'x'.repeat(G.MAX_CHARS + 1), null].map((x) => G.parse(x, 'spainciv')),
                  some: G.parse(doc({ items: { game: '{}', 'a/b': '1', '': '1', 'game.probe': '1', n: 1, ok: 'x' } }), 'spainciv') });
        """)
        self.assertEqual(got["bad"], [None] * 9)
        self.assertEqual(got["some"], {"game": "{}", "ok": "x"})

    def test_a_tampered_file_is_cleaned_when_it_is_read(self):
        # Every module reads its entry through its own normalize(): a tampered diary in a file is cleaned like a
        # tampered entry in localStorage.
        got = diary(self.PRELUDE + """
            const s = storage();
            const tampered = JSON.stringify({ v: 1, entries: [hex(4), { ...hex(5), tries: 99 }, { k: 'favor', day: 3 }, 'x'] });
            G.restore(s, 'spainciv', G.parse(JSON.stringify({ product: 'spainciv', format: 1, items: { diario: tampered } }), 'spainciv'));
            out(D.read(s, KEY, fipsSet).map((e) => [e.k, e.day]));
        """)
        self.assertEqual(got, [["hex", 4]])

    def test_a_refused_write_stops_and_says_how_many_went_in(self):
        got = diary(self.PRELUDE + """
            const s = storage();
            let left = 1;
            const full = { ...s, setItem: (k, v) => { if (!left--) throw new Error('QuotaExceededError'); s.setItem(k, v); } };
            out(G.restore(full, 'spainciv', { a: '1', b: '2', c: '3' }));
        """)
        self.assertEqual(got, 1)


@unittest.skipUnless(NODE, "node is not installed")
class MyDayTest(unittest.TestCase):
    """«Copiar mi día» (web/js/ext/game/dailies.js dayText): the day's share heads from the diary, no place."""

    def test_the_days_heads_from_the_diary_once_two_dailies_are_logged(self):
        for lang, want in (
                ("es", ["Adivina el hexágono n.º 9 · Nivel 2 · 3/5 · 92 puntos", "Encargo 9 · X/5",
                        "Tres ciudades n.º 9 · Victoria de Patrimonio", "https://x/#juego"]),
                ("en", ["Guess the hex No. 9 · Level 2 · 3/5 · 92 points", "Request 9 · X/5",
                        "Three cities No. 9 · Heritage victory", "https://x/#juego"])):
            got = diary("""
                const DL = await import('./web/js/ext/game/dailies.js');
                const req = { k: 'req', day: 9, id: 'r', conds: ['alto', 'seco'], asker: 'explorer', won: false, tries: 5, cell: -1 };
                const all = [hex(8), hex(9, pool[9], { level: 2 }), req, pt(9, undefined, { won: true }), pt(10)];
                out({ all: DL.dayText(all, 9, 'https://x/#juego'), one: DL.dayText([hex(9), pt(10)], 9, 'u'),
                      two: DL.dayText([hex(9), pt(9)], 9, 'u'), names: [pool[9], pool[10], pool[11]].map(placeOf) });
            """, lang)
            self.assertEqual(got["all"].split("\n"), want, lang)
            self.assertIsNone(got["one"])  # one daily is its own share
            self.assertEqual(got["two"].split("\n")[1], "Tres ciudades n.º 9" if lang == "es" else "Three cities No. 9")
            for name in got["names"]:
                self.assertNotIn(name.split(" (")[0], got["all"])  # no place (E246)


@unittest.skipUnless(NODE, "node is not installed")
class DockTest(unittest.TestCase):
    """The tab and the hooks as the page runs them, in test_game_js's stand-in app (test_game_requests_js's setup)."""

    SETUP = RQ.RequestTabTest.SETUP + """
        const DKEY = 'spainciv.diario';
        const logged = () => (JSON.parse(mem.get(DKEY) || '{"entries":[]}').entries);
        // The panel: the folds open in it (a selector for open folds gets them) and the dock it scrolls in.
        const openFolds = [];
        const diaryEl = { innerHTML: '', parentElement: { scrollTop: 0 }, querySelector: () => null,
          querySelectorAll: (sel) => (sel.includes('[open]') ? openFolds.map((fold) => ({ dataset: { fold } })) : []) };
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
            // An expedition sent while the tab is open shows at once, in the panel alone, with the open fold kept open.
            openFolds.push('about');
            diaryEl.parentElement.scrollTop = 120;
            const dockHtml = h.dock.innerHTML;
            h.app.game.log({ k: 'xp', day, n: 1, from: 1, kind: 'lens', id: 'no-such-card', line: null, fp: '1||' });
            // The day's hex logged again, as start() does on every opening of a finished game, with another mode: no change.
            h.app.game.log({ ...logged()[0], mode: 'one', tries: 1 });
            await tick();
            const after = diaryEl.innerHTML, sameDock = h.dock.innerHTML === dockHtml, scrollTop = diaryEl.parentElement.scrollTop;
            h.close();
            // Reopening a finished game writes nothing new.
            const again = harness();
            await again.open();
            const reopened = logged().length;
            again.close();
            out({ afterMiss, afterWin, selected, takes, html, after, sameDock, scrollTop, entries: logged(), reopened, day, cell, fips,
                  muni: w.raw.counties[w.raw.county[cell]].geoid,
                  place: `${w.raw.counties[w.raw.county[cell]].name} (${w.raw.states[w.raw.owner[cell]].name})` });
        """)
        self.assertEqual(got["afterMiss"], 0)  # nothing until the game is over
        hex_ = got["afterWin"][0]
        self.assertEqual({k: hex_[k] for k in ("k", "day", "cell", "fips", "muni", "won", "tries", "mode")},
                         {"k": "hex", "day": got["day"], "cell": got["cell"], "fips": got["fips"], "muni": got["muni"], "won": True,
                          "tries": 2, "mode": "normal"})
        self.assertEqual(got["selected"], "diary")
        self.assertFalse(got["takes"])  # the diary tab takes no guesses
        self.assertIn(f"Acertaste el hexágono de", got["html"])
        self.assertIn("al segundo intento", got["html"])
        self.assertIn("se quedó sin cumplir", got["html"])
        self.assertIn("Cifras exactas", got["html"])
        self.assertIn("Sobre el diario", got["html"])
        # This page has no deck: the line says the card is not there and offers no button that would open another one.
        self.assertIn("La carta de la expedición 1 ha cambiado o ya no está en el mazo.", got["after"])
        self.assertNotIn("data-xp", got["after"])
        self.assertIn('data-fold="about" open', got["after"])
        self.assertTrue(got["sameDock"])  # the head and the tabs are not redrawn
        self.assertEqual(got["scrollTop"], 120)
        self.assertEqual([e["k"] for e in got["entries"]], ["hex", "req", "xp"])
        self.assertEqual((got["entries"][0]["mode"], got["entries"][0]["tries"]), ("normal", 2))
        req = got["entries"][1]
        self.assertEqual((req["won"], req["tries"], req["cell"], req["fips"], req["muni"]), (False, 5, -1, None, None))
        self.assertEqual(got["reopened"], 3)

    def test_a_met_request_keeps_the_winning_try_and_its_place(self):
        got = RQ.run(self.SETUP + """
            const h = harness();
            await h.open();
            fixed.delete('#gm-panel');
            await openRequest(h);
            h.click(wrong[0]);
            h.click(answer);
            fixed.set('#gm-panel', diaryEl);
            await openDiary(h);
            const html = diaryEl.innerHTML;
            h.close();
            out({ entries: logged(), answer, html, fips: w.raw.states[w.raw.owner[answer]].fips,
                  muni: w.raw.counties[w.raw.county[answer]].geoid, name: w.raw.counties[w.raw.county[answer]].name });
        """)
        req = next(e for e in got["entries"] if e["k"] == "req")
        self.assertEqual((req["won"], req["tries"], req["cell"], req["fips"], req["muni"]),
                         (True, 2, got["answer"], got["fips"], got["muni"]))
        self.assertIn("Cumpliste el encargo del", got["html"])
        self.assertIn(f'data-mark="0">{got["name"]}', got["html"])

    def test_a_three_cities_game_is_logged_with_each_foundings_place(self):
        got = RQ.run(self.SETUP + """
            const h = harness();
            await h.open();
            const cells = [answer, cell];
            const ok = h.app.game.log({ k: 'pt', day, cells, gov: 'people', won: false });
            await openDiary(h);
            const html = diaryEl.innerHTML;
            h.close();
            out({ ok, e: logged().find((x) => x.k === 'pt'), html, fips: cells.map((c) => w.raw.states[w.raw.owner[c]].fips),
                  munis: cells.map((c) => w.raw.counties[w.raw.county[c]].geoid), cells });
        """)
        self.assertTrue(got["ok"])
        self.assertEqual(got["e"], {"k": "pt", "day": got["e"]["day"], "cells": got["cells"], "fips": got["fips"],
                                    "munis": got["munis"], "gov": "people", "won": False})
        self.assertIn("y dejaste el resto al Guardián del Censo.", got["html"])
        self.assertIn("Tres ciudades: 2 ciudades · gobernó: Guardián del Censo", got["html"])

    def test_opening_a_card_from_the_diary_brings_the_next_opening_back_to_it(self):
        got = RQ.run(self.SETUP + """
            globalThis.location ??= { hash: '' };
            let openCard = null;
            const xpButton = { dataset: { xp: '4' }, set onclick(f) { openCard = f; } };
            const all = diaryEl.querySelectorAll;
            diaryEl.querySelectorAll = (sel) => (sel === '[data-xp]' ? [xpButton] : all(sel));
            const h = harness();
            await h.open();
            await openDiary(h);
            openCard();
            const hash = location.hash;
            h.close(); // the card's own panel closes the game
            await h.open();
            const back = h.selected();
            h.close();
            await h.open();
            out({ hash, back, then: h.selected() });
        """)
        self.assertIn("expedicion=4", got["hash"])
        self.assertEqual(got["back"], "diary")
        self.assertEqual(got["then"], "today")  # once: the opening after that starts on today's hex again

    def test_the_tab_says_when_it_is_loading_and_when_it_cannot_open(self):
        got = RQ.run(self.SETUP + """
            const h = harness();
            await h.open();
            h.key('End');
            const loading = diaryEl.innerHTML || h.dock.innerHTML;
            out({ loading });
        """)
        self.assertIn("Abriendo el diario…", got["loading"])

    def test_the_progress_fold_shows_on_an_empty_diary_and_a_stored_win_asks_to_keep_the_storage(self):
        got = RQ.run(self.SETUP + """
            const asked = [];
            Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { storage: {
              persisted: async () => (asked.push('persisted'), false), persist: async () => (asked.push('persist'), true) } } });
            const h = harness();
            await h.open();
            await openDiary(h);
            const empty = diaryEl.innerHTML;
            h.key('Home');
            h.click(far);
            await tick();
            const afterMiss = [...asked];
            h.click(cell);
            h.app.game.log({ k: 'pt', day, cells: [far], gov: null, won: true });
            await tick();
            h.close();
            out({ empty, afterMiss, asked });
        """)
        self.assertIn("Todavía no hay nada apuntado", got["empty"])
        self.assertIn('data-fold="progress"', got["empty"])
        self.assertIn("Llevar mi progreso", got["empty"])
        self.assertIn("Descargar mi progreso", got["empty"])
        self.assertEqual(got["afterMiss"], [])  # nothing to keep before a win
        self.assertEqual(got["asked"], ["persisted", "persist"])  # once a page, not again on the next win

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
