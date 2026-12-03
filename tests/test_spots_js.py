"""Spots for a sparse lens (web/js/ext/spots, DECISIONS A181): which hexes get a ring, its shape at each zoom, its
colour, the band's dimmed hexes left out, and an overlay only on a map with such a lens. Run with node."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const S = await import('./web/js/ext/spots/index.js');
const { makeGrid } = await import('./web/js/hex.js');
const out = (x) => process.stdout.write(JSON.stringify(x));
// A canvas context that records what it strokes.
const recorder = () => {
  const calls = [];
  const ctx = { save() {}, restore() {}, beginPath() { calls.push(['begin']); }, closePath() {},
    moveTo(x, y) { calls.push(['move', +x.toFixed(2), +y.toFixed(2)]); }, lineTo() {},
    arc(x, y, r) { calls.push(['arc', +x.toFixed(2), +y.toFixed(2), +r.toFixed(3)]); },
    stroke() { calls.push(['stroke', this.strokeStyle, +this.lineWidth.toFixed(3)]); } };
  return { ctx, calls };
};
const grid = makeGrid({ radius: 10, cols: 4, rows: 1 });
const lens = { spots: true, values: [0, 2, null, 1], ramp: ['#000000', '#ff0000', '#ffffff'], domain: [0, 2],
               scale: 'linear' };
"""


def run(script: str):
    got = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + script], cwd=ROOT, capture_output=True, text=True)
    if got.returncode:
        raise AssertionError(got.stderr)
    return json.loads(got.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class SpotsTest(unittest.TestCase):
    def test_the_hexes_with_a_value_above_zero(self):
        got = run("""out({
            all: S.spotCells(lens, null),
            banded: S.spotCells(lens, new Uint8Array([0, 1, 0, 0])),
            off: S.spotCells({ ...lens, spots: false }, null),
            pending: S.spotCells({ ...lens, values: null }, null),
            none: S.spotCells(null, null) });""")
        self.assertEqual(got, {"all": [1, 3], "banded": [3], "off": [], "pending": [], "none": []})

    def test_a_circle_when_hexes_are_small_and_the_outline_when_big(self):
        got = run("out([2, 4, 10, 14, 40].map(S.spotShape));")
        self.assertEqual(got, [{"kind": "circle", "r": 5}, {"kind": "circle", "r": 5},
                               {"kind": "circle", "r": 11}, {"kind": "hex"}, {"kind": "hex"}])

    def test_drawing(self):
        got = run("""
            const draw = (scale) => { const r = recorder(); S.drawSpots(r.ctx, { scale }, { grid, dim: null }, lens); return r.calls; };
            out({ national: draw(0.3), close: draw(3), empty: (() => { const r = recorder();
              S.drawSpots(r.ctx, { scale: 1 }, { grid, dim: null }, { ...lens, values: [0, 0, null, 0] }); return r.calls; })() });""")
        # at 0.3 px per km a hex is 3 px: a circle of 5 css px (16.667 km) on each centre, under-stroke then colour
        national = got["national"]
        self.assertEqual([c for c in national if c[0] == "arc"], [["arc", 17.32, 0, 16.667], ["arc", 51.96, 0, 16.667]])
        self.assertEqual([c for c in national if c[0] == "stroke"],
                         [["stroke", "rgba(20,14,4,.85)", 13.333], ["stroke", "rgb(255,255,255)", 6.667],
                          ["stroke", "rgba(20,14,4,.85)", 13.333], ["stroke", "rgb(255,0,0)", 6.667]])
        # at 3 px per km a hex is 30 px: its outline
        self.assertFalse([c for c in got["close"] if c[0] == "arc"])
        self.assertEqual(len([c for c in got["close"] if c[0] == "move"]), 2)
        self.assertEqual(got["empty"], [])

    def test_crowded_hexes_get_smaller_circles_and_then_dots(self):
        # Hex centres 17.32 map units apart along the row (radius 10). At 0.1 css px per unit they are 1.73 px apart:
        # each circle stops at half the way to its neighbour, so a dot of at least 1.75 px, never a 5 px ring.
        got = run('''
            const g4 = makeGrid({ radius: 10, cols: 8, rows: 1 });
            const r = (cells, scale) => [...S.spotRadii(g4, cells, 5, scale)].map((x) => +x.toFixed(3));
            const crowded = { spots: true, values: [1, 1, 0, 0, 0, 0, 0, 3], ramp: ['#000000', '#ff0000'], domain: [0, 3] };
            const rec = recorder(); rec.ctx.fill = function () { rec.calls.push(['fill', this.fillStyle]); };
            S.drawSpots(rec.ctx, { scale: 0.1 }, { grid: g4, dim: null }, crowded);
            out({ far: r([0, 7], 0.1), near: r([0, 1, 7], 0.1), mid: r([0, 1], 0.4), alone: r([3], 0.1),
                  fills: rec.calls.filter((c) => c[0] === 'fill').length,
                  rings: rec.calls.filter((c) => c[0] === 'stroke' && c[2] > 20).length });''')
        self.assertEqual(got["far"], [5, 5])          # 12.1 px apart: full circles
        self.assertEqual(got["near"], [1.75, 1.75, 5])  # 1.73 px apart: dots; the far one keeps its ring
        self.assertEqual(got["mid"], [3.464, 3.464])  # 6.9 px apart: circles of half that
        self.assertEqual(got["alone"], [5])
        self.assertEqual((got["fills"], got["rings"]), (2, 1))  # the two neighbours filled, the lone hex a ring

    def test_only_a_map_with_such_a_lens_gets_the_overlay(self):
        got = run("""
            const app = (lenses) => { const o = []; return { lensById: new Map(lenses.map((l) => [l.id, l])),
              registerOverlay: (x) => o.push({ id: x.id, z: x.z, space: x.space, snapshot: x.snapshot }), o }; };
            const us = app([{ id: 'density' }]), es = app([{ id: 'density' }, { id: 'balnearios', spots: true }]);
            S.install(us); S.install(es);
            out({ us: us.o, es: es.o });""")
        self.assertEqual(got, {"us": [], "es": [{"id": "spots", "z": 10, "space": "world", "snapshot": True}]})

    def test_only_spains_imserso_spas_and_coastal_towers_have_spots(self):
        lenses = json.loads((ROOT / "sites" / "es" / "data" / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        self.assertEqual([l["id"] for l in lenses if l.get("spots")], ["balnearios", "torres"])
        us = json.loads((ROOT / "web" / "data" / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        self.assertFalse([l["id"] for l in us if "spots" in l])


if __name__ == "__main__":
    unittest.main()
