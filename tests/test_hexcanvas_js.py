"""web/js/ext/hexCanvas.js in node: the typed rasteriser (DECISIONS A304) gives the same rows and boxes as the
algorithm it replaced, kept here as the reference, on Spain's grid at the scales of «España ahora» and of the eclipse
shadow; and a repaint rewrites only the hexes whose code changed."""

import json
import unittest

from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"

# The rasteriser before A304, word for word: an array per row list and a box array per hex.
REFERENCE = """
function reference(grid, cells, x0, y0, k, width) {
  const R = grid.R, half = grid.W / 2;
  const start = [], len = [], first = new Int32Array(cells.length + 1), box = new Int32Array(cells.length * 4);
  cells.forEach((c, i) => {
    first[i] = start.length;
    const cx = grid.cx(c), cy = grid.cy(c);
    let bx0 = Infinity, by0 = Infinity, bx1 = -1, by1 = -1;
    for (let py = Math.floor((cy - R - y0) * k); py <= Math.ceil((cy + R - y0) * k); py++) {
      const dy = Math.abs(y0 + (py + 0.5) / k - cy);
      if (dy >= R) continue;
      const hw = dy <= R / 2 ? half : (half * (R - dy)) / (R / 2);
      const a = Math.ceil((cx - hw - x0) * k - 0.5), b = Math.ceil((cx + hw - x0) * k - 0.5) - 1;
      if (b < a) continue;
      start.push(py * width + a);
      len.push(b - a + 1);
      bx0 = Math.min(bx0, a); bx1 = Math.max(bx1, b); by0 = Math.min(by0, py); by1 = Math.max(by1, py);
    }
    box.set([bx0, by0, bx1, by1], i * 4);
  });
  first[cells.length] = start.length;
  return { start: Int32Array.from(start), len: Int32Array.from(len), first, box };
}
"""


def run(body: str):
    return js_app.run("""
        import { readFileSync } from 'node:fs';
        const world = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
        const { makeGrid } = await import('./web/js/hex.js');
        const H = await import('./web/js/ext/hexCanvas.js');
        const grid = makeGrid(world.grid);
        const all = Array.from({ length: grid.size }, (_, i) => i), land = all.filter((i) => world.owner[i] >= 0);
        const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
        const out = (x) => console.log(JSON.stringify(x));
    """ + REFERENCE + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "world.json").exists(), "Spain's data is not built")
class RasteriseTest(unittest.TestCase):
    def test_the_typed_rasteriser_equals_the_reference(self):
        # «España ahora»: every hex at 0.5 px/km; the eclipse shadow: the land at 1.5 px/km; and a scale where a hex
        # is under a pixel, so some hexes have no row at all.
        got = run("""
            const cases = [[all, 0.5], [land, 1.5], [land.filter((_, i) => i % 7 === 0), 0.05]].map(([cells, px]) => {
              const hc = H.createHexCanvas(grid, cells, { pxPerKm: px, fills: [0] });
              const args = [grid, cells, hc.x0, hc.y0, hc.k, hc.width];
              const a = H.rasterise(...args), b = reference(...args);
              return { rows: a.start.length, empty: b.box.filter((_, i) => i % 4 === 2 && b.box[i] === -1).length,
                       same: ['start', 'len', 'first', 'box'].map((key) => same(a[key], b[key])) };
            });
            out(cases);
        """)
        for case in got:
            self.assertEqual(case["same"], [True] * 4, case)
            self.assertGreater(case["rows"], 0)
        self.assertGreater(got[0]["rows"], 100_000)  # 142,332 rows for Spain's grid at 0.5 px/km
        self.assertGreater(got[2]["empty"], 0)  # the hexes too small for a pixel keep the reference's box

    def test_a_repaint_rewrites_only_the_changed_hexes(self):
        got = run("""
            let put = null;
            globalThis.document = { createElement: () => ({ getContext: () => ({
              createImageData: (w, h) => ({ width: w, data: new Uint8ClampedArray(w * h * 4) }),
              putImageData: (img, x, y, dx, dy, w, h) => (put = [dx, dy, w, h]) }) }) };
            const cells = land.slice(0, 400), written = [];
            const hc = H.createHexCanvas(grid, cells, { pxPerKm: 0.5, write: (i) => written.push(i) });
            const codes = new Uint8Array(cells.length);
            hc.paint(codes);
            const firstPaint = written.length;
            written.length = 0;
            codes[7] = 3;
            hc.paint(codes);
            const second = [...written];
            written.length = 0;
            hc.paint(codes);
            out({ firstPaint, second, third: written.length, painted: hc.painted() });
        """)
        self.assertEqual(got["firstPaint"], 400)
        self.assertEqual(got["second"], [7])
        self.assertEqual(got["third"], 0)
        self.assertTrue(got["painted"])


if __name__ == "__main__":
    unittest.main()
