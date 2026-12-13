"""The shared sprite cache of the tile art (web/js/render/art/sprites.js): its size buckets, and the deferred sprites a
render on a time budget leaves for idle time, drawn meanwhile from the nearest size already painted (DECISIONS A487).
Node has no canvas: a stub OffscreenCanvas counts the paints."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const ctx = { setTransform() {} };
globalThis.OffscreenCanvas = class { constructor(w, h) { this.width = w; this.height = h; } getContext() { return ctx; } };
let now = 0;
globalThis.performance = { now: () => now };
const S = await import('./web/js/render/art/sprites.js');
const out = (x) => console.log(JSON.stringify(x));
const box = { x0: -1, y0: -1, x1: 1, y1: 1 };
const painted = [];
const paint = (key) => (g, upx) => painted.push(`${key}@${upx}`);
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module"], input=PRELUDE + body, cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class BucketTest(unittest.TestCase):
    def test_quarter_octaves_by_default_and_rounding_up_on_request(self):
        got = run("""out([S.bucketPx(10), S.bucketPx(10, { steps: 2, up: true }), S.bucketPx(8, { steps: 2, up: true }),
                         S.bucketPx(1000, { max: 256, steps: 2, up: true }), S.bucketPx(0, { min: 6, steps: 2, up: true })]);""")
        self.assertAlmostEqual(got[0], 2 ** 3.25)  # nearest quarter octave: 9.51
        self.assertAlmostEqual(got[1], 2 ** 3.5)  # half octaves, at or above: 11.31
        self.assertEqual(got[2], 8)  # a bucket is its own bucket
        self.assertEqual(got[3], 256)
        self.assertAlmostEqual(got[4], 2 ** 3)  # the minimum 6 rounds up to 8


@unittest.skipUnless(NODE, "node is not installed")
class DeferTest(unittest.TestCase):
    def test_without_a_budget_every_sprite_is_painted_at_once(self):
        got = run("""
            const a = S.getSprite('hill', 16, box, paint('hill'), { defer: true });
            out({ painted, upx: a.upx, pending: S.pendingSprites() });""")
        self.assertEqual(got, {"painted": ["hill@16"], "upx": 16, "pending": 0})

    def test_past_the_budget_a_deferred_sprite_comes_from_the_nearest_size_and_waits(self):
        got = run("""
            S.getSprite('hill', 16, box, paint('hill'));
            S.getSprite('hill', 64, box, paint('hill'));
            let inBudget, near, none, eager;
            S.withSpriteBudget(10, () => {
              now = 5;
              inBudget = S.getSprite('tree', 32, box, paint('tree'), { defer: true });  // still within 10 ms
              now = 20;
              near = S.getSprite('hill', 22.6, box, paint('hill'), { defer: true });   // 16 is nearer than 64
              none = S.getSprite('rock', 32, box, paint('rock'), { defer: true });     // no size of it yet
              eager = S.getSprite('mesa', 32, box, paint('mesa'));                      // not deferrable
            });
            const pending = S.pendingSprites();
            const done = S.paintPending({ timeRemaining: () => 50 });
            out({ inBudget: inBudget.upx, near: near.upx, none, eager: eager.upx, pending, done, painted,
                  again: S.getSprite('hill', 22.6, box, paint('hill'), { defer: true }).upx });""")
        self.assertEqual(got["inBudget"], 32)
        self.assertEqual(got["near"], 16)
        self.assertIsNone(got["none"])
        self.assertEqual(got["eager"], 32)
        self.assertEqual(got["pending"], 2)
        self.assertEqual(got["done"], 0)  # nothing left
        self.assertEqual(got["painted"], ["hill@16", "hill@64", "tree@32", "mesa@32", "hill@22.6", "rock@32"])
        self.assertEqual(got["again"], 22.6)

    def test_idle_painting_stops_when_the_slot_runs_out(self):
        got = run("""
            S.withSpriteBudget(0, () => {
              now = 1;
              for (const k of ['a', 'b', 'c']) S.getSprite(k, 8, box, paint(k), { defer: true });
            });
            let slots = 0;
            const left = S.paintPending({ timeRemaining: () => (slots++ < 1 ? 20 : 0) });
            out({ left, painted });""")
        self.assertEqual(got, {"left": 2, "painted": ["a@8"]})

    def test_a_budget_inside_another_neither_extends_nor_ends_it(self):
        # main.js: a pan's render completes the margin (paintRest, its own budget) and then paints the strip that came
        # into view, still on the render's budget.
        got = run("""
            const r = S.withSpriteBudget(10, () => {
              now = 8;
              S.withSpriteBudget(30, () => { now = 15; S.getSprite('inner', 8, box, paint('inner'), { defer: true }); });
              S.getSprite('after', 8, box, paint('after'), { defer: true });
              return 'done';
            });
            S.getSprite('outside', 8, box, paint('outside'), { defer: true });
            out({ r, painted, pending: S.pendingSprites() });""")
        self.assertEqual(got, {"r": "done", "painted": ["outside@8"], "pending": 2})


if __name__ == "__main__":
    unittest.main()
