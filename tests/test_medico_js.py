"""«El médico que viene»'s walker (web/js/ext/medico, DECISIONS A373-A375): which straight lines a hex draws, and an
overlay that never touches the cached map (A18, A26). Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const M = await import('./web/js/ext/medico/model.js');
const out = (x) => process.stdout.write(JSON.stringify(x));
// Municipalities 0 (centro de salud), 1 and 2 (consultorio, to 0; 2 also to 3), 3 (centro de salud), 4 (none),
// 5 (consultorio in a zone without a centro de salud).
const doc = { xy: [[0, 0], [10, 0], [0, 10], [20, 20], [5, 5], [7, 7]], kind: [0, 1, 1, 0, 2, 1],
              to: [null, [0], [0, 3], null, null, null] };
const labels = [[0], [1, 2], [4], null, [5, 0], [1, 1, 2]];
"""


def run(script: str):
    got = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + script], cwd=ROOT, capture_output=True, text=True)
    if got.returncode:
        raise AssertionError(got.stderr)
    return json.loads(got.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class WalkerTest(unittest.TestCase):
    def test_lines_of_a_consultorio_hex(self):
        self.assertEqual(run("out(M.links(doc, labels, 1));"), [[10, 0, 0, 0], [0, 10, 0, 0], [0, 10, 20, 20]])

    def test_nothing_for_a_health_centre_none_or_unlinked_hex(self):
        self.assertEqual(run("out([0, 2, 3, 4].map((c) => M.links(doc, labels, c)));"), [[], [], [], []])

    def test_nothing_without_data_or_hover(self):
        self.assertEqual(run("out([M.links(null, labels, 1), M.links(doc, null, 1), M.links(doc, labels, -1)]);"),
                         [[], [], []])

    def test_no_duplicates(self):
        self.assertEqual(run("out(M.links(doc, labels, 5));"), [[10, 0, 0, 0], [0, 10, 0, 0], [0, 10, 20, 20]])

    def test_a_capital_outside_the_hex_starts_at_its_centre(self):
        # municipality 2's capital (0, 10) is outside the hex, whose centre is (5, 5); 1's (10, 0) is inside
        got = run("out(M.links(doc, labels, 1, (x, y) => (x === 10 && y === 0 ? [x, y] : [5, 5])));")
        self.assertEqual(got, [[10, 0, 0, 0], [5, 5, 0, 0], [5, 5, 20, 20]])
        # two capitals outside the hex going to one centre: one line
        got = run("out(M.links(doc, labels, 1, () => [5, 5]));")
        self.assertEqual(got, [[5, 5, 0, 0], [5, 5, 20, 20]])

    def test_the_tooltip_moves_off_the_lines(self):
        view, tip = "{ w: 1000, h: 800 }", "{ w: 200, h: 100 }"
        # nothing to hide: where ui/tooltip.js puts it, right-below the pointer
        self.assertEqual(run(f"out(M.placeTip({tip}, 500, 400, [], {view}));"), [516, 416])
        # a line heading south-east would be under it: it goes left-below
        self.assertEqual(run(f"out(M.placeTip({tip}, 500, 400, [[500, 400, 650, 480]], {view}));"), [284, 416])
        # lines heading south-east and south-west: above
        self.assertEqual(run(f"out(M.placeTip({tip}, 500, 400, [[500, 400, 650, 480], [500, 400, 350, 480]], "
                             f"{view}));"), [516, 284])
        # kept on screen as ui/tooltip.js keeps it
        self.assertEqual(run(f"out(M.placeTip({tip}, 10, 10, [], {view}));"), [26, 26])
        self.assertEqual(run(f"out(M.placeTip({tip}, 990, 790, [], {view}));"), [792, 692])

    def test_the_cap(self):
        got = run("""
            const n = 30, big = { xy: Array.from({ length: n + 1 }, (_, k) => [k, k]),
                                  kind: [0, ...Array(n).fill(1)], to: [null, ...Array(n).fill([0])] };
            out(M.links(big, [Array.from({ length: n }, (_, k) => k + 1)], 0).length);""")
        self.assertEqual(got, 12)


class OverlayTest(unittest.TestCase):
    def test_it_draws_on_top_and_never_repaints_the_map(self):
        src = (ROOT / "web/js/ext/medico/index.js").read_text()
        code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))
        self.assertIn("registerOverlay", code)
        self.assertNotIn("registerStaticLayer", code)
        self.assertNotIn("invalidate", code)
        # the tooltip is moved from here, never by editing the shared ui/tooltip.js
        self.assertNotIn("medico", (ROOT / "web/js/ui/tooltip.js").read_text())
        self.assertIn("cam === a.cam", code)  # a snapshot's camera never moves the tooltip
        self.assertIn('country().data?.includes(FILE)', code)
        self.assertIn('medico: () => fresh(import("./medico/index.js"))', (ROOT / "web/js/ext/index.js").read_text())


if __name__ == "__main__":
    unittest.main()
