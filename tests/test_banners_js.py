"""City banners (web/js/render/banners.js): a plate held at the screen edge keeps its sprites while a pan moves its
pointer. Run with node on a fake canvas; skipped without it."""

import unittest

from pipeline.build.node_site import NODE, NodeError, run as node_run

# A canvas that records sprite constructions and what the map's context draws, and one city near the left edge.
PRELUDE = """
const made = [], log = [];
const ctx2d = (tag) => new Proxy({
  measureText: (t) => ({ width: t.length * 6 }), createLinearGradient: () => ({ addColorStop() {} }),
  getTransform: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }),
  moveTo: (x, y) => log.push([tag, 'moveTo', x, y]), drawImage: (cv, x, y) => log.push([tag, 'drawImage', cv.id, x, y]),
}, { get: (o, k) => (k in o ? o[k] : () => {}), set: () => true });
globalThis.OffscreenCanvas = class { constructor() { this.id = made.length; made.push(this); } getContext() { return ctx2d('sprite'); } };
const { drawBanners } = await import('./web/js/render/banners.js');
const city = { id: 'c1', name: 'Toledo', population: 90000, cell: 0 };
const w = { grid: { R: 3, cx: () => 0, cy: () => 50 }, raw: { owner: [0] }, stateColor: [[200, 40, 40]], dim: null, cityByCell: new Map() };
const state = { cities: [city], hoverCell: -1 }, yields = [], main = ctx2d('main');
const frame = (sx) => {
  const before = made.length;
  log.length = 0;
  drawBanners(main, { scale: 2, w: 800, h: 600, toScreen: () => [sx, 300] }, w, state, yields, null);
  return { sprites: made.length - before, drawn: log.filter((l) => l[0] === 'main') };
};
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    try:
        return node_run(body, prelude=PRELUDE)
    except NodeError as err:
        raise AssertionError(str(err)) from None


@unittest.skipUnless(NODE, "node is not installed")
class EdgePlateTest(unittest.TestCase):
    def test_a_pan_moves_the_pointer_of_an_edge_plate_without_new_sprites(self):
        got = run("out([3, 20, 30, 400].map(frame));")
        first, *panned, free = got
        self.assertEqual(first["sprites"], 2)  # the layers under the pointer and those over it
        kinds = [d[1] for d in first["drawn"]]
        self.assertEqual(kinds, ["drawImage", "moveTo", "drawImage"])  # the pointer goes between the two
        for f in panned:
            self.assertEqual(f["sprites"], 0)
            self.assertEqual([d[2] for d in f["drawn"] if d[1] == "drawImage"], [0, 1])  # the same two sprites
        tips = [f["drawn"][1][2] for f in (first, *panned)]
        self.assertEqual(tips, sorted(set(tips)))  # the pointer follows the city as it pans
        self.assertEqual(free["sprites"], 1)  # a plate clear of the edge is one sprite, pointer included
        self.assertEqual([d[1] for d in free["drawn"]], ["drawImage"])

    def test_a_faded_edge_plate_is_one_sprite_with_its_pointer(self):
        # Under another city's focus the plate is drawn at partial alpha: as two layers its shadow would show through.
        got = run("state.bannerFocus = 'other'; out([3, 20].map(frame));")
        for f in got:
            self.assertEqual(f["sprites"], 1)
            self.assertEqual([d[1] for d in f["drawn"]], ["drawImage"])


if __name__ == "__main__":
    unittest.main()
