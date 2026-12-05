"""partida_mejor.json, the references of «Tres ciudades» (pipeline/build/spain_partida_mejor.py; DECISIONS A208,
E508): the check passes on the built file and fails on each way a file can be wrong. That the codes replay to their
totals, and the search itself, are tests/test_partida_mejor_js.py's (node)."""

import copy
import json
import re
import unittest

from pipeline.build import spain_partida_mejor as M
from pipeline.core.paths import ROOT

WEB = ROOT / "sites" / "es" / "data"


def load(name):
    return json.loads((WEB / name).read_text(encoding="utf-8"))


@unittest.skipUnless((WEB / M.FILE).exists(), "the site has no partida_mejor.json")
class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load(M.FILE)
        cls.id = load("partida.json")["id"]
        cls.owner = load("world.json")["owner"]
        cls.states = load("states.json")
        cls.rules = M.rules_version()

    def problems(self, change):
        doc = copy.deepcopy(self.doc)
        change(doc)
        return M.problems(doc, self.id, self.rules, self.owner, self.states)

    def assertFails(self, change, needle):
        got = self.problems(change)
        self.assertTrue(any(needle in p for p in got), got)

    def test_the_built_file_passes(self):
        self.assertEqual(M.check(WEB)[0][0], "PASS", M.check(WEB))
        self.assertEqual(self.problems(lambda d: None), [])

    def test_the_communities_are_the_seventeen(self):
        self.assertEqual(len(M.REGIONS), 17)
        self.assertNotIn("18", M.REGIONS)
        self.assertNotIn("19", M.REGIONS)

    def test_another_id_or_rules(self):
        self.assertFails(lambda d: d.update(id="zzzzzz"), "is not partida.json's")
        self.assertFails(lambda d: d.update(rules="P9"), "are not partida.js's")
        self.assertEqual(M.rules_version('export const VERSION = "P7"; // x'), "P7")

    def test_missing_or_extra_keys(self):
        self.assertFails(lambda d: d["best"].pop("13"), "missing ['13']")
        self.assertFails(lambda d: d["best"].pop(M.FREE), "missing ['free']")
        self.assertFails(lambda d: d["best"].update({"18": d["best"]["13"]}), "extra ['18']")

    def test_a_code_out_of_grammar_or_of_another_game(self):
        self.assertFails(lambda d: d["best"]["13"].update(code="not a code"), "13: not a game code")
        swap = lambda part: (lambda d: d["best"]["13"].update(code=d["best"]["13"]["code"].replace(*part, 1)))
        self.assertFails(swap((f"{self.rules}-", "P9-")), "a code of rules P9")
        self.assertFails(swap((f"-{self.id}-", "-abcdef-")), "id abcdef")
        day = self.doc["best"]["13"]["code"].split("-")[2]  # a community's reference is a daily game (A446)
        self.assertRegex(day, r"^d\d+$")
        self.assertFails(swap((f"-{day}-", "-l-")), "mode l; want")
        free = lambda d: d["best"][M.FREE].update(code=d["best"][M.FREE]["code"].replace("-l-", "-d14-", 1))
        self.assertFails(free, "free: a code of rules")
        self.assertFails(swap((".", ".x000")), "a move that is not one")
        self.assertFails(swap((".", ".a")), "is not whole moves")

    def test_the_first_turn_is_three_foundations(self):
        code = self.doc["best"]["13"]["code"]
        head, turns = code.rsplit("-", 1)
        first, *rest = turns.split(".")
        two = first[:8] + first[12:]  # the third foundation dropped
        self.assertFails(lambda d: d["best"]["13"].update(code=f"{head}-{two}." + ".".join(rest)), "three foundations")
        late = first[:8] + first[12:] + "." + rest[0] + first[8:12]  # founded in turn 2
        self.assertFails(lambda d: d["best"]["13"].update(code=f"{head}-{late}." + ".".join(rest[1:])), "three foundations")
        self.assertFails(lambda d: d["best"]["13"].update(code=head), "0 turns")

    def test_a_founding_hex_off_land_or_outside_the_community(self):
        sea = next(c for c, o in enumerate(self.owner) if o < 0 and c < 36 ** 3)
        madrid = self.doc["best"]["13"]["code"]
        head, turns = madrid.rsplit("-", 1)
        at_sea = f"{head}-f{to36(sea)}{turns[4:]}"
        self.assertFails(lambda d: d["best"]["13"].update(code=at_sea), f"founding hex {sea} is not land")
        # Madrid's reference passed off as Aragón's: its hexes are outside Aragón; as the free game's, it is a daily code.
        self.assertFails(lambda d: d["best"].update({"02": dict(d["best"]["13"])}), "02: founding hex")
        self.assertFails(lambda d: d["best"].update({M.FREE: dict(d["best"]["13"])}), "want")
        madrid_free = lambda d: d["best"].update({M.FREE: {**d["best"]["13"], "code": re.sub(r"-d\d+-", "-l-", d["best"]["13"]["code"])}})
        self.assertEqual(self.problems(madrid_free), [])

    def test_a_total_that_is_not_above_zero(self):
        self.assertFails(lambda d: d["best"]["13"].update(total=0), "13: total 0")
        self.assertFails(lambda d: d["best"]["13"].update(total=1.5), "13: total 1.5")
        self.assertFails(lambda d: d["best"]["13"].pop("total"), "13: total None")

    def test_no_file_no_lines(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(M.check(tmp), [])


def to36(n: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    for _ in range(M.CELL_DIGITS):
        n, r = divmod(n, 36)
        out = digits[r] + out
    return out


if __name__ == "__main__":
    unittest.main()
