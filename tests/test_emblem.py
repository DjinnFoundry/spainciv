"""pipeline/emblem.py: Spain's emblem, its silhouette drawn from the map's own hexes (DECISIONS A461), as SVG and PNG."""

import json
import unittest
import xml.etree.ElementTree as ET

from pipeline import countries, emblem
from pipeline.core.hexgrid import HexGrid
from pipeline.core.png import decode

WORLD = countries.COUNTRIES["es"].web_data_dir / "world.json"


def inside(ring, x, y) -> bool:
    """Even-odd: whether (x, y) is inside `ring`."""
    hits = 0
    for (xa, ya), (xb, yb) in zip(ring, ring[1:] + ring[:1]):
        if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
            hits += 1
    return hits % 2 == 1


@unittest.skipUnless(WORLD.exists(), "Spain's world.json is not built")
class EmblemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = json.loads(WORLD.read_text(encoding="utf-8"))
        cls.ring = emblem.outline(cls.world)

    def test_the_silhouette_is_mainland_spain(self):
        g = self.world["grid"]
        grid = HexGrid(g["radius"], g["cols"], g["rows"])
        ys = [y for _, y in self.ring]
        centres = [grid.center(*grid.col_row(i)) for i, o in enumerate(self.world["owner"]) if o >= 0]
        city = {c["id"]: (c["x"], c["y"]) for c in json.loads((WORLD.parent / "cities.json").read_text(encoding="utf-8"))}
        # Madrid, Sevilla and Barcelona inside; Palma (the Balearics) and Las Palmas (the Canary Islands' inset) outside.
        self.assertEqual([inside(self.ring, *city[k]) for k in ("28079", "41091", "08019", "07040", "35016")],
                         [True, True, True, False, False])
        self.assertLess(max(ys), max(y for _, y in centres))  # nothing of the inset, at the bottom of the map
        self.assertTrue(30 <= len(self.ring) <= 120, len(self.ring))  # a few dozen points: a favicon, not a coastline
        self.assertGreater(emblem._area(self.ring), 0)  # clockwise on screen, as the hexes' edges chain

    def test_the_svg_has_the_hexagons_and_the_silhouette(self):
        root = ET.fromstring(emblem.svg(self.ring))
        paths = root.findall("{http://www.w3.org/2000/svg}path")
        self.assertEqual([p.get("fill") for p in paths], [emblem.INK, emblem.GOLD, emblem.BLUE, emblem.CREAM])
        self.assertEqual((root.get("viewBox"), root.get("width"), root.get("height")), ("0 0 64 64", "64", "64"))  # Firefox's canvas
        nums = [float(v) for p in paths for v in p.get("d").replace("M", " ").replace("L", " ").replace("Z", " ").split()]
        self.assertTrue(all(0 <= v <= 64 for v in nums))

    def test_the_silhouette_stays_inside_the_blue_hexagon(self):
        layers = emblem.shapes(self.ring, 0, 0, 100)
        blue, land = layers[2][1], layers[3][1]
        r = 100 * emblem.RINGS[-1][1]
        # Inside a pointy-top hexagon of circumradius r: |x| ≤ r·√3/2 and |x|/√3 + |y| ≤ r.
        for x, y in land:
            self.assertLessEqual(abs(x), r * 3 ** 0.5 / 2)
            self.assertLessEqual(abs(x) / 3 ** 0.5 + abs(y), r * 1.0001)
        self.assertEqual(len(blue), 6)

    def test_the_icons(self):
        w, h, rows = decode(emblem.png(self.ring, 32))
        self.assertEqual((w, h), (32, 32))
        self.assertIsNone(rows[0][0])  # a corner outside the hexagon is transparent
        self.assertIsNotNone(rows[16][16])
        w, h, rows = decode(emblem.png(self.ring, 180, emblem.TOUCH_BACKGROUND))
        self.assertEqual((w, h), (180, 180))
        self.assertEqual(rows[0][0], (0x13, 0x1E, 0x2A))  # opaque, as iOS wants an apple-touch-icon
        files = emblem.files(WORLD.parent)
        self.assertEqual(set(files), {"emblem.svg", "favicon-32.png", "apple-touch-icon.png"})
        self.assertEqual(files["emblem.svg"](), emblem.svg(self.ring).encode())

    def test_icon_links_reach_the_root_from_a_folder(self):
        self.assertIn('href="../emblem.svg"', emblem.icon_links("../"))
        self.assertIn('<link rel="apple-touch-icon" href="apple-touch-icon.png">', emblem.icon_links())


if __name__ == "__main__":
    unittest.main()
