"""The point marks the air stations, the chimneys and the bathing waters share (web/js/ext/marks.js; DECISIONS A173):
the clip to the drawn range, the hit test, the layer and its over-the-banners overlay. Run with node; skipped without
it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const M = await import('./web/js/ext/marks.js');
const out = (x) => console.log(JSON.stringify(x));
const pts = [{ id: 'a', x: 0, y: 0 }, { id: 'b', x: 10, y: 0 }, { id: 'c', x: 10.5, y: 0 }, { id: 'd', x: 50, y: 50 }];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class MarksTest(unittest.TestCase):
    def test_the_box_keeps_the_marks_inside_and_its_margin(self):
        got = run("out([M.inBox(pts, 0, 10, 0, 0).map((m) => m.id), M.inBox(pts, 0, 10, 0, 0, 0.5).map((m) => m.id),"
                  " M.inBox(pts, 20, 60, 20, 60).map((m) => m.id)]);")
        self.assertEqual(got, [["a", "b"], ["a", "b", "c"], ["d"]])

    def test_the_hit_is_the_nearest_mark_whose_disc_holds_the_point(self):
        # hex radius 5 km drawn at 10 px: 0.5 km per px; a 10 px mark is hit within (5 + 2) px = 3.5 km
        got = run("""
          const size = (m) => (m.id === 'c' ? 0 : 10);
          out([M.hitMark(pts, 1, 0, 10, 5, () => 10)?.id, M.hitMark(pts, 10.4, 0, 10, 5, () => 10)?.id,
               M.hitMark(pts, 10.4, 0, 10, 5, size)?.id, M.hitMark(pts, 30, 30, 10, 5, () => 10) ?? null,
               M.hitMark(pts, 10.25, 0, 10, 5, () => 10)?.id]);""")
        # c is nearer to 10.4; a mark not drawn at that zoom (0 px) is never hit; a tie goes to the later mark, on top
        self.assertEqual(got, ["a", "c", "b", None, "c"])

    def test_the_layer_and_the_overlay(self):
        got = run("""
          const layers = new Map(), overlays = new Map();
          let fills = [];
          const app = { w: { grid: { R: 5 } }, cam: { scale: 1 }, registerStaticLayer: (l) => layers.set(l.id, l),
                        registerOverlay: (o) => overlays.set(o.id, o), hitCity: (x) => (x > 9 ? { id: 'x' } : null) };
          let picked = null;
          M.pointMarks(app, { id: 'test', z: 69, list: () => pts, visible: () => true, sig: () => 's',
            shape: () => 'square', fill: (m) => m.id, picked: () => picked, tooltip: (m) => `<b>${m.id}</b>`,
            markPx: 10, overBannersRpx: 14 });
          const L = layers.get('test'), O = overlays.get('test_over');
          const ctx = { beginPath() {}, rect() {}, arc() {}, moveTo() {}, lineTo() {}, closePath() {}, stroke() {},
                        set fillStyle(v) { fills.push(v); }, fill() {} };
          L.draw(ctx, { s: 1 }, null, { range: { r0: 0, r1: 0, c0: 0, c1: 0 } });
          const drawn = fills; fills = [];
          const far = L.over_banners;
          O.draw(ctx, { scale: 1, toScreen: (x, y) => [x, y], view: () => ({ x0: -100, x1: 100, y0: -100, y1: 100 }) });
          const farOverlay = fills.length;
          app.cam.scale = 3;
          O.draw(ctx, { scale: 3, toScreen: (x, y) => [x, y], view: () => ({ x0: -100, x1: 20, y0: -100, y1: 20 }) });
          out({ drawn, far, near: L.over_banners, farOverlay, over: fills, z: [L.z, O.z], tip: L.tooltip(pts[0]),
                hit: L.hit(0, 0, 10)?.id });""")
        # range c0..c1 = 0 is x from -√3·5 to 2·√3·5 km, padded by 10 px: a, b and c, not d
        self.assertEqual(got["drawn"], ["a", "b", "c"])
        self.assertEqual((got["far"], got["near"], got["farOverlay"]), (False, True, 0))
        self.assertEqual(got["over"], ["b", "c"])  # in the view and under a banner
        self.assertEqual(got["z"], [69, 110])
        self.assertEqual((got["tip"], got["hit"]), ("<b>a</b>", "a"))


if __name__ == "__main__":
    unittest.main()
