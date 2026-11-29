"""What's new in the browser (web/js/ext/novedades/model.js): the URL value, the dot and the stored seen list, and what
a click on an item or a line does, on made-up items and on Spain's novedades.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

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
        self.assertEqual(got["read"], {"ok": True, "seen": ["padron-2025", "gone-2020"]})
        self.assertEqual(got["fresh"], ["embalses-2026-11-24", "pib-2024"])
        self.assertTrue(got["dot"])
        self.assertTrue(got["empty"])
        self.assertEqual(got["blocked"], {"ok": False, "seen": []})
        self.assertFalse(got["blockedDot"])
        self.assertEqual(got["absent"], {"ok": False, "seen": []})
        self.assertEqual(got["corrupt"], {"ok": True, "seen": []})  # a broken value counts as nothing seen
        self.assertEqual(got["odd"], {"ok": True, "seen": ["a"]})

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


if __name__ == "__main__":
    unittest.main()
