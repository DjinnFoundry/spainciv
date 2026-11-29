"""web/js/ext/compare/model.js: the comparative legend's ranks, shares and the words for Spain's figure (run with node;
skipped without it)."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_JS = ROOT / "web" / "js" / "ext" / "compare" / "model.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class CompareModelTest(unittest.TestCase):
    def run_js(self, body: str):
        script = f"import({json.dumps(MODEL_JS.as_uri())}).then((M) => console.log(JSON.stringify({body})));"
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    # Ten land hexes, half of them 0 (a count lens), one at sea and one without a value, which are never counted.
    LENS = "{values: [0, 0, 0, 0, 0, 1, 2, 2, 5, 9, 100, null], domain: [0, 10]}"
    OWNER = "[0, 0, 0, 0, 0, 0, 1, 1, 1, 1, -1, 1]"

    def test_rank_counts_strictly_below_and_ties_apart(self):
        got = self.run_js(f"(() => {{ const s = M.sortedFor({self.LENS}, {self.OWNER});"
                          " return [s.total, M.rankOf(s, 0), M.rankOf(s, 2), M.rankOf(s, 9), M.rankOf(s, 3), M.rankOf(s, 50)]; })()")
        self.assertEqual(got, [10, {"below": 0, "same": 0.5}, {"below": 0.6, "same": 0.2}, {"below": 0.9, "same": 0.1},
                               {"below": 0.8, "same": 0}, {"below": 1, "same": 0}])

    def test_rank_by_residents_weighs_each_hex(self):
        # The five zeros hold 1 resident in all; the 9 holds 90 of the 100.
        got = self.run_js(f"(() => {{ const lens = {self.LENS};"
                          " const people = [1, 0, 0, 0, 0, 3, 2, 2, 2, 90, 500, 0];"
                          f" const s = M.sortedFor(lens, {self.OWNER}, people);"
                          f" return [s.total, M.rankOf(s, 9), M.rankOf(s, 0), M.sortedFor(lens, {self.OWNER}, people) === s,"
                          f" M.sortedFor(lens, {self.OWNER}) === s]; }})()")
        self.assertEqual(got, [100, {"below": 0.1, "same": 0.9}, {"below": 0, "same": 0.01}, True, False])

    def test_empty_values_rank_nothing(self):
        self.assertEqual(self.run_js("M.rankOf(M.sortedFor({values: [null]}, [0]), 3)"), {"below": 0, "same": 0})

    def test_categorical_share_by_hexes_and_by_residents(self):
        got = self.run_js("(() => { const lens = {values: [0, 1, 1, 0.6, 2, null, 1]}, owner = [0, 0, 0, 0, 0, 0, -1];"
                          " return [M.weightedShare(lens, owner, null, 1), M.weightedShare(lens, owner, [1, 1, 1, 7, 0, 9, 50], 1),"
                          " M.weightedShare({values: []}, [], null, 0)]; })()")
        # The hex without a category (null) counts in the whole: 3 of 6 land hexes, 9 of 19 residents.
        self.assertEqual(got, [0.5, 9 / 19, 0])

    def test_basis_names_how_spains_figure_was_made(self):
        got = self.run_js("['residents', 'hexes', 'source', undefined].map((b) => M.basisKey({national: 1, national_basis: b}))")
        self.assertEqual(got, ["compare.basis.residents", "compare.basis.hexes", None, None])

    def test_caption_parts(self):
        got = self.run_js("""(() => {
          const lens = {national: 15954, national_basis: 'residents'};
          return {
            hex: M.captionParts({lens, v: 18400, hovered: true, rank: {below: 0.62, same: 0.01}}),
            ties: M.captionParts({lens: {}, v: 0, hovered: true, rank: {below: 0, same: 0.3}}).here,
            noData: M.captionParts({lens, v: null, hovered: true}).here,
            off: M.captionParts({lens, hovered: false}).here,
            noNation: M.captionParts({lens: {national_basis: 'hexes'}, hovered: false}).nation,
            cat: M.captionParts({lens: {national: 3}, v: 1.2, hovered: true, categorical: true, share: 0.41, sharePeople: null}),
          };
        })()""")
        self.assertEqual(got["hex"], {"here": {"v": 18400, "below": 0.62, "same": None},
                                      "nation": {"v": 15954, "basisKey": "compare.basis.residents"}})
        self.assertEqual(got["ties"], {"v": 0, "below": 0, "same": 0.3})
        self.assertEqual(got["noData"], {"noData": True})
        self.assertIsNone(got["off"])
        self.assertIsNone(got["noNation"])
        # A categorical lens has no Spain figure even if one were set.
        self.assertEqual(got["cat"], {"here": {"k": 1, "share": 0.41, "sharePeople": None}, "nation": None})


if __name__ == "__main__":
    unittest.main()
