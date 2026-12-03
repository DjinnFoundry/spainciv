"""The IGN's seismic hazard grid (pipeline/sources/es/ign_peligrosidad.py): pga_at() against the calculator's formula
(main.js `distancia` and the page's script), and the grid's parsing to whole tenths of a degree. No network."""

import math
import unittest

from pipeline.sources.es import ign_peligrosidad as S

# A 2×2 block of nodes around lon −1.75, lat 37.75 (tenths of a degree), plus one lone node.
NODES = {(-18, 377): 0.20, (-18, 378): 0.10, (-17, 378): 0.30, (-17, 377): 0.40, (-30, 400): 0.05}


def calculator(lon, lat, sw, nw, ne, se):
    """The page's script, written out: distances to SW, NW, NE, SE with π = 3.141592, toFixed(3)."""
    def d(lon2, lat2):
        r = 2 * 3.141592 / 360
        c = (math.sin(lat * r) * math.sin(lat2 * r)
             + math.cos(lat * r) * math.cos(lat2 * r) * math.cos((lon2 - lon) * r))
        return float(f"{math.acos(c) * 6371:.3f}")
    ds = [d(-1.8, 37.7), d(-1.8, 37.8), d(-1.7, 37.8), d(-1.7, 37.7)]
    vals = [sw, nw, ne, se]
    return sum(v / x for v, x in zip(vals, ds)) / sum(1 / x for x in ds)


class PgaAtTest(unittest.TestCase):
    def test_inside_a_cell_weights_by_inverse_distance(self):
        got = S.pga_at(NODES, -1.73, 37.76)
        self.assertAlmostEqual(got, calculator(-1.73, 37.76, 0.20, 0.10, 0.30, 0.40), places=12)
        self.assertTrue(0.10 < got < 0.40)

    def test_on_a_node_takes_the_node(self):
        # every corner is the same node: its distance is 0, so the south-west value (the node's own)
        self.assertEqual(S.pga_at(NODES, -1.7, 37.8), 0.30)
        self.assertEqual(S.pga_at(NODES, -3.0, 40.0), 0.05)

    def test_on_a_grid_line_uses_the_two_nodes_of_the_line(self):
        # lat 37.7 exactly: floor and ceil agree, so SW = NW and SE = NE, the nodes of that row
        got = S.pga_at(NODES, -1.74, 37.7)
        self.assertTrue(0.20 < got < 0.40)
        self.assertAlmostEqual(got, (0.20 / S.km(-1.74, 37.7, -1.8, 37.7) + 0.40 / S.km(-1.74, 37.7, -1.7, 37.7))
                               / (1 / S.km(-1.74, 37.7, -1.8, 37.7) + 1 / S.km(-1.74, 37.7, -1.7, 37.7)), places=12)

    def test_a_missing_node_gives_none(self):
        self.assertIsNone(S.pga_at(NODES, -1.65, 37.75))
        self.assertIsNone(S.pga_at(NODES, -2.95, 40.05))

    def test_distances_round_to_three_decimals(self):
        d = S.km(-1.73, 37.76, -1.8, 37.7)
        self.assertEqual(d, round(d, 3))
        self.assertEqual(S.km(-1.7, 37.7, -1.7, 37.7), 0.0)


class ParseTest(unittest.TestCase):
    def test_tenths_without_float_error(self):
        text = "-3.00;35.20;0.15521;1.0 \n-1.70;37.70;0.19203;1.0\n0.30;40.70;0.04;1.1\n\n"
        self.assertEqual(S.parse(text), [(-30, 352, 0.15521), (-17, 377, 0.19203), (3, 407, 0.04)])
        # 37.7 × 10 is 377.00000000000006 in floating point: the key is still 377
        self.assertEqual(S.parse("-0.70;37.70;0.1;1.0")[0][:2], (-7, 377))


if __name__ == "__main__":
    unittest.main()
