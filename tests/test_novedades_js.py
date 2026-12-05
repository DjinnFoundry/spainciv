"""What's new in the browser: model.js (the URL value, the dot and the stored seen list, and what a click on an item or a
line does, on made-up items and on Spain's novedades.json) and index.js driven on a stand-in for main.js's app. Run with
node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.node_browser import BROWSER

NODE = shutil.which("node")

PRELUDE = """
import { readFileSync } from 'node:fs';
const M = await import('./web/js/ext/novedades/model.js');
const spain = JSON.parse(readFileSync('sites/es/data/novedades.json', 'utf8')).items;
const out = (x) => console.log(JSON.stringify(x, (k, v) => (v instanceof Set ? [...v] : v)));
const items = [{ id: 'embalses-2026-11-24', open: { lens: 'embalses', semana: '2026-11-24' }, lines: [{ cells: [4, 5] }] },
               { id: 'padron-2025', lens: 'density', cells: [1, 2], lines: [{ states: [3] }, { text: 'Spain' }] },
               { id: 'pib-2024', lines: [] }];
const store = (init) => { const m = new Map(init ? [['k', init]] : []); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), m }; };
const blocked = { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } };
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class HashTest(unittest.TestCase):
    def test_one_opens_the_feed_an_id_an_item_and_an_unknown_id_nothing_more(self):
        got = run("""
            const p = (v) => M.parseHash(v);
            out([p(null), p('1'), p(''), p('padron-2025'), M.pick(items, p('padron-2025').id)?.id,
                 M.pick(items, p('nope-2020').id), M.pick(items, p('1').id)]);
        """)
        self.assertEqual(got, [None, {"id": None}, {"id": None}, {"id": "padron-2025"}, "padron-2025", None, None])

    def test_opening_a_lens_panel_keeps_the_camera_and_drops_the_feed_key(self):
        got = run("""
            out([M.openHash('#novedades=embalses-2026-11-24&at=10,20,1.5', items[0].open), M.openHash('', { lens: 'embalses' })]);
        """)
        self.assertEqual(got, ["#at=10%2C20%2C1.5&lens=embalses&semana=2026-11-24", "#lens=embalses"])


@unittest.skipUnless(NODE, "node is not installed")
class SeenTest(unittest.TestCase):
    def test_the_dot_shows_new_items_only_when_storage_works(self):
        got = run("""
            const s = store(JSON.stringify({ seen: ['padron-2025', 'gone-2020'] }));
            const read = M.readSeen(s, 'k');
            const none = M.readSeen(store(), 'k');
            out({ read, fresh: M.newIds(items, read.seen), dot: M.showDot(items, read), empty: M.showDot(items, none),
                  blocked: M.readSeen(blocked, 'k'), blockedDot: M.showDot(items, M.readSeen(blocked, 'k')),
                  absent: M.readSeen(null, 'k'), corrupt: M.readSeen(store('{not json'), 'k'),
                  odd: M.readSeen(store(JSON.stringify({ seen: [1, 'a', null] })), 'k') });
        """)
        self.assertEqual(got["read"], {"ok": True, "first": False, "seen": ["padron-2025", "gone-2020"]})
        self.assertEqual(got["fresh"], ["embalses-2026-11-24", "pib-2024"])
        self.assertTrue(got["dot"])
        self.assertFalse(got["empty"])  # a first visit: nothing is new to this visitor
        self.assertEqual(got["blocked"], {"ok": False, "first": False, "seen": []})
        self.assertFalse(got["blockedDot"])
        self.assertEqual(got["absent"], {"ok": False, "first": False, "seen": []})
        self.assertEqual(got["corrupt"], {"ok": True, "first": True, "seen": []})  # a broken value counts as a first visit
        self.assertEqual(got["odd"], {"ok": True, "first": False, "seen": ["a"]})

    def test_a_first_visit_records_the_feed_and_only_a_later_id_is_new(self):
        got = run("""
            const s = store();
            const first = M.readSeen(s, 'k');
            const after = M.firstVisit(s, 'k', items, first);
            const again = M.readSeen(s, 'k');
            const later = [...items, { id: 'pib-2025', lines: [] }];
            out({ badges: M.freshIds(items, first), dot: M.showDot(items, first), after, again,
                  laterDot: M.showDot(later, again), laterBadges: M.freshIds(later, again),
                  kept: M.firstVisit(s, 'k', later, again) === again,
                  refused: M.firstVisit(blocked, 'k', items, { ok: true, first: true, seen: [] }),
                  noStore: M.freshIds(items, M.readSeen(null, 'k')) });
        """)
        ids = ["embalses-2026-11-24", "padron-2025", "pib-2024"]
        self.assertEqual((got["badges"], got["dot"]), ([], False))
        self.assertEqual(got["after"], {"ok": True, "first": False, "seen": ids})
        self.assertEqual(got["again"], got["after"])
        self.assertEqual((got["laterDot"], got["laterBadges"]), (True, ["pib-2025"]))
        self.assertTrue(got["kept"])
        self.assertEqual(got["refused"], {"ok": True, "first": True, "seen": []})  # could not store: still no dot
        self.assertEqual(got["noStore"], [])

    def test_opening_stores_only_the_ids_there_are_so_the_list_never_grows(self):
        got = run("""
            const s = store(JSON.stringify({ seen: ['gone-2020'] }));
            const stored = M.writeSeen(s, 'k', M.seenAfterOpening(items));
            const after = M.readSeen(s, 'k');
            out({ stored, after, dot: M.showDot(items, after), refused: M.writeSeen(blocked, 'k', ['x']) });
        """)
        self.assertTrue(got["stored"])
        self.assertEqual(got["after"]["seen"], ["embalses-2026-11-24", "padron-2025", "pib-2024"])
        self.assertFalse(got["dot"])
        self.assertFalse(got["refused"])


@unittest.skipUnless(NODE, "node is not installed")
class ActionTest(unittest.TestCase):
    def test_headline_and_lines_map_to_a_highlight_a_lens_and_the_open_button(self):
        got = run("""
            out([M.action(items[1]), M.action(items[1], items[1].lines[0]), M.action(items[1], items[1].lines[1]),
                 M.action(items[0]), M.action(items[0], items[0].lines[0]), M.action(items[2])]);
        """)
        self.assertEqual(got, [
            {"highlight": {"cells": [1, 2], "states": []}, "lens": "density", "open": None},
            {"highlight": {"cells": [], "states": [3]}, "lens": "density", "open": None},
            {"highlight": None, "lens": "density", "open": None},
            {"highlight": None, "lens": None, "open": {"lens": "embalses", "semana": "2026-11-24"}},
            {"highlight": {"cells": [4, 5], "states": []}, "lens": None, "open": None},
            {"highlight": None, "lens": None, "open": None},
        ])

    def test_an_item_without_a_lens_takes_off_only_the_lens_the_feed_put_on(self):
        got = run("""
            out([M.lensStep('density', null, null), M.lensStep('density', 'density', 'home'),
                 M.lensStep(null, 'density', 'density'), M.lensStep(null, 'home', 'density'), M.lensStep(null, null, null)]);
        """)
        self.assertEqual(got, [
            {"set": "density", "putOn": "density"},
            {"putOn": "density"},  # already on: nothing to set
            {"set": None, "putOn": None},
            {"putOn": "density"},  # the visitor's own lens stays
            {"putOn": None},
        ])

    def test_every_item_of_spain_has_somewhere_to_go(self):
        got = run("""
            out(spain.map((it) => [it.id, [M.action(it), ...it.lines.map((l) => M.action(it, l))]
                .some((a) => a.highlight || a.lens || a.open)]));
        """)
        self.assertTrue(got)
        self.assertEqual([i for i, ok in got if not ok], [])


# The extension itself (web/js/ext/novedades/index.js) on a stand-in for main.js's app: the real hash state and modes of
# app/api.js, Spain's novedades.json and lenses, a top button and a dock whose elements are plain objects, and a
# localStorage in memory, and the reservoirs lens that its own extension adds. `click(k, part)` clicks card k's headline (part null), line j (a number) or its open button
# ("open") as the dock's HTML has them; `fits` records each app.fitBounds() call's options.
APP = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['novedades'] } }, null);
""" + BROWSER + """
const mem = new Map(globalThis.SEEN ? [['spainciv.novedades', globalThis.SEEN]] : []);
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)) } });
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const feed = read('novedades');
const lensById = new Map(read('lenses').lenses.map((l) => [l.id, l]));
lensById.set('embalses', { id: 'embalses', name: 'Embalses' });  // the reservoirs extension's lens, added at run time
lensById.set('aguas_bano', { id: 'aguas_bano', name: 'Agua de baño' });  // and the bathing waters'
const state = { lens: null, highlight: null };
const app = createEmitter();
const modes = createModes(app);
const fits = [];
let dock = null, btn = null;
function setLens(ref) {
  const lens = ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref;
  if (lens === state.lens) return;
  state.lens = lens;
  url.schedule();
  app.emit('lens', lens);
}
const url = createHashState({ read: () => ({ lens: state.lens?.id || null }), apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); } });
Object.assign(app, {
  registerMode: modes.registerMode, setMode: modes.setMode, lensById, state, setLens, clearSelection() {},
  hash: { register: url.register, update: url.schedule, value: url.value },
  setHighlight(h) { state.highlight = h; }, cam: { scale: 1, h: 844 },
  highlightBounds: (m) => (m.cells.size || m.states.size ? { x0: 0, y0: 0, x1: 1, y1: 1 } : null),
  fitBounds(x0, y0, x1, y1, o) { fits.push(o); }, data: { sources: read('sources') }, loadData: async () => feed,
  ui: { dock: () => (dock = node()), undock() { dock = null; }, addTopButton: () => (btn = node()) },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { await tick(); await tick(); url.flush(); };
const go = async (hash) => { location.hash = hash; stack[at] = hash; url.applyCurrent(true); (await import('./web/js/ext/novedades/index.js')).install(app); await settle(); };
const paste = async (hash) => { stack.splice(++at, Infinity, hash); location.hash = hash; listeners.hashchange.forEach((f) => f()); await settle(); };
const back = async () => { location.hash = stack[--at]; listeners.popstate.forEach((f) => f()); await settle(); };
const card = (k) => dock.innerHTML.split('<li class="nv-card"').find((c) => c.startsWith(` data-k="${k}"`));
const kOf = (id) => feed.items.findIndex((it) => it.id === id);
const head = (k) => card(k).match(/<(button|div)[^>]*class="nv-head"[^>]*>/)[0];
async function click(k, part = null) {
  const tag = part === 'open' ? card(k).match(/<button[^>]*data-open="[^>]*>/)[0]
    : part == null ? head(k) : card(k).match(new RegExp(`<button[^>]*data-line="${part}"[^>]*>`))[0];
  const attrs = Object.fromEntries([...tag.matchAll(/data-(\\w+)="([^"]*)"/g)].map(([, a, v]) => [a, v]));
  const before = location.hash;
  dock.on[0]({ target: { closest: () => ({ hasAttribute: (a) => a.slice(5) in attrs, dataset: attrs }) } });
  if (location.hash !== before) { stack.splice(++at, Infinity, location.hash); listeners.hashchange.forEach((f) => f()); }
  await settle();
}
const shown = () => ({ hash: location.hash, mode: app.mode, lens: state.lens?.id ?? null,
                       states: [...(state.highlight?.states ?? [])], cells: [...(state.highlight?.cells ?? [])], fits: fits.length });
const out = (x) => console.log(JSON.stringify(x));
"""


def drive(body: str, seen: list[str] | None = None):
    pre = "" if seen is None else f"globalThis.SEEN = {json.dumps(json.dumps({'seen': seen}))};"
    res = subprocess.run([NODE, "--input-type=module", "-e", pre + APP + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class FeedPanelTest(unittest.TestCase):
    def test_clicks_put_on_the_item_lens_take_off_only_the_feed_s_own_and_open_the_reservoirs(self):
        got = drive("""
            await go('#novedades=1');
            const opened = shown();
            await click(kOf('padron-2025'));
            const padron = { ...shown(), fit: fits.at(-1) };
            await click(kOf('aeropuertos-2025'), 1);
            const airports = { ...shown(), fit: fits.at(-1) };
            await paste('#novedades=valor_tasado-2026T2');
            const pasted = shown();
            // the pasted link got its lens in an entry of its own: Back lands on the same item, which does not fly again
            await back();
            const same = shown();
            await back();
            const backed = shown();
            const heads = { embalses: head(kOf('embalses-2026-11-24')), pib: head(kOf('pib-2024')) };
            await click(kOf('embalses-2026-11-24'), 'open');
            out({ opened, padron, airports, pasted, backed, same, heads, open: shown() });
        """)
        self.assertEqual((got["opened"]["mode"], got["opened"]["hash"], got["opened"]["fits"]), ("novedades", "#novedades=1", 0))
        p = got["padron"]
        self.assertEqual((p["hash"], p["lens"], p["states"]), ("#lens=density&novedades=padron-2025", "density", [6, 25, 49, 15]))
        self.assertEqual(p["fit"], {"padTop": 24, "maxScale": 2.4})
        a = got["airports"]
        # the line's three airports: the feed's density lens comes off, and three hexes fly in closer
        self.assertEqual((a["hash"], a["lens"], a["states"], len(a["cells"])), ("#novedades=aeropuertos-2025", None, [], 3))
        self.assertEqual(a["fit"]["maxScale"], 5)
        self.assertEqual((got["pasted"]["lens"], got["pasted"]["hash"]), ("home", "#lens=home&novedades=valor_tasado-2026T2"))
        self.assertEqual((got["same"]["hash"], got["same"]["fits"]), ("#novedades=valor_tasado-2026T2", got["pasted"]["fits"]))
        self.assertEqual((got["backed"]["hash"], got["backed"]["lens"], got["backed"]["fits"]),
                         ("#novedades=aeropuertos-2025", None, got["pasted"]["fits"] + 1))
        self.assertIn('data-open="', got["heads"]["embalses"])  # the headline opens the reservoirs panel
        self.assertTrue(got["heads"]["pib"].startswith("<div"))  # nowhere to go: plain text, not a dead button
        self.assertEqual((got["open"]["hash"], got["open"]["lens"], got["open"]["mode"]),
                         ("#lens=embalses&semana=2026-11-24", "embalses", None))

    def test_the_bathing_water_item_keeps_the_feed_and_opens_its_panel_from_its_button(self):
        got = drive("""
            await go('#novedades=1');
            const k = kOf('aguas_bano-2025');
            await click(k);
            const fromHead = shown();
            await paste('#novedades=aguas_bano-2025');
            const linked = shown(), button = /data-open="/.test(card(k));
            await click(k, 'open');
            out({ head: fromHead, linked, open: shown(), button });
        """)
        # the headline flies to the poor points' hexes and leaves the lens alone: the feed stays, its key in the link
        self.assertEqual((got["head"]["mode"], got["head"]["hash"], got["head"]["lens"]), ("novedades", "#novedades=aguas_bano-2025", None))
        self.assertGreater(len(got["head"]["cells"]), 0)
        self.assertEqual((got["linked"]["mode"], got["linked"]["hash"]), ("novedades", "#novedades=aguas_bano-2025"))
        self.assertTrue(got["button"])
        self.assertEqual((got["open"]["hash"], got["open"]["lens"]), ("#lens=aguas_bano", "aguas_bano"))

    def test_a_lens_that_takes_the_dock_does_not_break_the_feed(self):
        # a lens with its own panel (app/lensPanel.js) switches the mode when it is put on, which closes the feed
        got = drive("""
            lensById.set('panelled', { id: 'panelled', name: 'Con panel' });
            modes.registerMode('own', { enter() {}, exit() {} });
            app.on('lens', (l) => l?.id === 'panelled' && app.setMode('own'));
            feed.items[0] = { ...feed.items[0], lens: 'panelled' };
            await go('#novedades=1');
            await click(0);
            out(shown());
        """)
        self.assertEqual((got["mode"], got["lens"], got["hash"]), ("own", "panelled", "#lens=panelled"))

    def test_the_source_line_dates_the_newest_retrieval(self):
        # Spain's sources.json says when each source's newest file was retrieved (DECISIONS A306); a sources.json with
        # the files inline (the United States' shape) gives the same line.
        body = """
            const it = feed.items.find((x) => x.source), s = app.data.sources.find((x) => x.id === it.source);
            INLINE
            await go('#novedades=1');
            const day = new Date(s.retrieved ?? s.files.at(-1).retrieved).toLocaleDateString('es-ES', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
            out({ line: card(kOf(it.id)).match(/<p class="nv-src">([^<]*)</)[1], day, title: s.title, retrieved: s.retrieved ?? null });
        """
        apart = drive(body.replace("INLINE", ""))
        inline = drive(body.replace("INLINE", "s.files = [{ retrieved: '2020-01-01T00:00:00Z' }, { retrieved: s.retrieved }]; delete s.retrieved;"))
        self.assertIsNotNone(apart["retrieved"])
        self.assertEqual(apart["line"], inline["line"])
        self.assertTrue(apart["line"].endswith(f" · descargado el {apart['day']}"), apart)

    def test_a_first_visit_has_no_dot_and_no_badges_and_a_later_build_badges_only_its_new_ids(self):
        body = """
            await go('');
            const dotHidden = btn.querySelector('.top-dot').hidden;
            await paste('#novedades=1');
            out({ dotHidden, badges: (dock.innerHTML.match(/class="nv-new"/g) || []).length, stored: JSON.parse(mem.get('spainciv.novedades')).seen.length });
        """
        ids = [it["id"] for it in json.loads((ROOT / "sites/es/data/novedades.json").read_text())["items"]]
        first = drive(body)
        self.assertEqual(first, {"dotHidden": True, "badges": 0, "stored": len(ids)})
        later = drive(body, seen=ids[1:])
        self.assertEqual(later, {"dotHidden": False, "badges": 1, "stored": len(ids)})


if __name__ == "__main__":
    unittest.main()
