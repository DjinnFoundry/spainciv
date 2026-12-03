"""The map camera (web/js/camera.js): a flight to a place never leaves the view at a NaN scale or centre. Run with
node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(script: str):
    prelude = "const { Camera } = await import('./web/js/camera.js'); const out = (x) => process.stdout.write(JSON.stringify(x));\n"
    got = subprocess.run([NODE, "--input-type=module", "-e", prelude + script], cwd=ROOT, capture_output=True, text=True)
    if got.returncode:
        raise AssertionError(got.stderr)
    return json.loads(got.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class FlightTest(unittest.TestCase):
    def test_a_flight_without_a_viewport_jumps(self):
        # A hidden tab or a page still being laid out has a 0×0 viewport: van Wijk's path through view widths of 0 is
        # NaN at every step, and a city tile drawn at a NaN scale threw in createLinearGradient (the capitol's drum).
        got = run("""
            const c = new Camera(2000, 1500); c.resize(0, 0); c.scale = 0.5;
            c.flyTo(900, 700, 1);
            const moving = c.moving; c.step(0.1);
            out({ moving, scale: c.scale, x: c.x, y: c.y });""")
        self.assertEqual(got, {"moving": False, "scale": 1, "x": 900, "y": 700})

    def test_every_frame_of_a_flight_is_finite(self):
        got = run("""
            const c = new Camera(2000, 1500); c.resize(800, 600); c.scale = 0.5; c.x = 300; c.y = 300;
            c.flyTo(1600, 1200, 2, 700);
            const frames = [];
            while (c.step(1 / 60)) frames.push([c.scale, c.x, c.y]);
            out({ n: frames.length, finite: frames.every((f) => f.every(Number.isFinite)), end: [c.scale, c.x, c.y] });""")
        self.assertGreater(got["n"], 10)
        self.assertTrue(got["finite"])
        self.assertEqual(got["end"], [2, 1600, 1200])


if __name__ == "__main__":
    unittest.main()
