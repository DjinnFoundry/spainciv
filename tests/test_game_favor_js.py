"""The advisors' favor (web/js/favor.js, DECISIONS A144, E401): the saved state cleaned, a win added once, the
level from the days before a given day, the steps, and nothing when storage is blocked. Run with node; skipped
without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
import { setCountry } from './web/js/app/country.js';
setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', product: 'spainciv' } }, null);
const F = await import('./web/js/favor.js');
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class FavorTest(unittest.TestCase):
    def test_normalize_keeps_known_advisors_and_whole_positive_days(self):
        got = run("""
            out([F.normalize({ explorer: [5, 3, 3, 0, -2, 1.5, '4', null, 7], land: [], economy: [2], bogus: [1],
                               culture: 'x', people: [9] }, ['explorer', 'land', 'culture', 'people']),
                 F.normalize(null, ['explorer']), F.normalize('x', ['explorer']), F.normalize([1, 2], ['explorer'])]);
        """)
        self.assertEqual(got[0], {"explorer": [3, 5, 7], "people": [9]})
        self.assertEqual(got[1:], [{}, {}, {}])

    def test_add_win_is_idempotent_and_does_not_mutate(self):
        got = run("""
            const a = { land: [2] };
            const b = F.addWin(a, 'land', 5), c = F.addWin(b, 'land', 5), d = F.addWin(c, 'explorer', 1), e = F.addWin({}, 'land', 3);
            out({ a, b, c, d, e, same: F.addWin(d, 'land', 2) });
        """)
        self.assertEqual(got["a"], {"land": [2]})
        self.assertEqual(got["b"], {"land": [2, 5]})
        self.assertEqual(got["c"], got["b"])
        self.assertEqual(got["d"], {"land": [2, 5], "explorer": [1]})
        self.assertEqual(got["e"], {"land": [3]})
        self.assertEqual(got["same"], got["d"])

    def test_level_counts_only_the_days_before(self):
        got = run("""
            const f = { land: [3, 8, 10] };
            out({ steps: F.FAVOR_STEPS, counts: [F.count(f, 'land'), F.count(f, 'land', 10), F.count(f, 'land', 3), F.count(f, 'x')],
                  levels: [F.levelOf(f, 'land', 3), F.levelOf(f, 'land', 4), F.levelOf(f, 'land', 10), F.levelOf(f, 'land', 11),
                           F.levelOf(f, 'land'), F.levelOf(f, 'explorer'), F.levelOf(f, null)],
                  next: [0, 1, 2, 3, 7].map(F.nextStep) });
        """)
        self.assertEqual(got["steps"], [1, 3])
        self.assertEqual(got["counts"], [3, 2, 0, 0])
        # a win on day 10 does not raise day 10's level
        self.assertEqual(got["levels"], [0, 1, 1, 2, 2, 0, 0])
        self.assertEqual(got["next"], [{"need": 1, "level": 1}, {"need": 2, "level": 2}, {"need": 1, "level": 2}, None, None])

    def test_read_favor_from_the_game_entry_and_nothing_without_storage(self):
        got = run("""
            const mem = new Map([['spainciv.game', JSON.stringify({ favor: { land: [4, 2], economy: [1] }, stats: {} })]]);
            globalThis.localStorage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v),
                                        removeItem: (k) => mem.delete(k) };
            const read = F.readFavor(['land', 'explorer']);
            // Readable but not writable: the game plays without favor, so the panels show none either.
            globalThis.localStorage = { ...globalThis.localStorage, setItem: () => { throw new Error('quota'); } };
            const readOnly = F.readFavor(['land']);
            globalThis.localStorage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v),
                                        removeItem: (k) => mem.delete(k) };
            mem.set('spainciv.game', '{not json');
            const broken = F.readFavor(['land']);
            globalThis.localStorage = { getItem: () => { throw new Error('blocked'); } };
            out({ read, readOnly, broken, blocked: F.readFavor(['land']) });
        """)
        self.assertEqual(got, {"read": {"land": [2, 4]}, "readOnly": {}, "broken": {}, "blocked": {}})

    def test_favor_loads_no_game_module(self):
        """The advisors' panels import favor.js: it lives outside ext/game, like day.js, and pulls in only gameStore.js,
        never the puzzle, the requests or the dock (A144)."""
        src = (ROOT / "web" / "js" / "favor.js").read_text(encoding="utf-8")
        imports = [line for line in src.splitlines() if line.startswith("import ")]
        self.assertEqual(imports, ['import { canStore, loadSaved } from "./gameStore.js";'])
        store = (ROOT / "web" / "js" / "gameStore.js").read_text(encoding="utf-8")
        self.assertEqual([line for line in store.splitlines() if line.startswith("import ")],
                         ['import { country } from "./app/country.js";',
                          'import { safeStorage } from "./app/storage.js";'])  # the diary's guarded localStorage, no DOM
        self.assertFalse((ROOT / "web" / "js" / "ext" / "game" / "favor.js").exists())


if __name__ == "__main__":
    unittest.main()
