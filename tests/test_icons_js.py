"""web/js/icons.js: every part of a glyph can be seen (run with node; skipped without it). A tone fill is painted behind
the main glyph, so a tone fill that is only open lines has no area to paint, and one under a main shape is hidden by it."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS_JS = ROOT / "web" / "js" / "icons.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class IconsJsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = (f"import({json.dumps(ICONS_JS.as_uri())}).then((I) => console.log(JSON.stringify("
                  "Object.fromEntries(I.ICON_IDS.map((id) => [id, I.ICONS[id].paths])))));")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        cls.icons = json.loads(out.stdout)

    def test_every_tone_fill_closes_a_shape(self):
        # m-range drew its hatching as a tone fill of open strokes: nothing showed (now a tone stroke).
        open_fills = [id_ for id_, paths in self.icons.items()
                      for p in paths if p.get("tone") and not p.get("stroke") and "z" not in p["d"].lower()]
        self.assertEqual(open_fills, [])

    def test_the_name_tag_cuts_its_two_lines_out_of_the_card(self):
        # The lines were tone fills under the card, so the five name lenses showed a blank box.
        paths = self.icons["l-surname"]
        self.assertFalse([p for p in paths if p.get("tone")])
        card = next(p["d"] for p in paths if not p.get("detail") and not p.get("stroke"))
        self.assertIn("M5.4 11.2h13.2v2.2H5.4Z", card)
        self.assertIn("M5.4 15.6h8.6v2.2H5.4Z", card)


if __name__ == "__main__":
    unittest.main()
