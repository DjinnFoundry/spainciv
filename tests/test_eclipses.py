"""eclipses.json (pipeline/build/spain_eclipses.py): the file's encoding on made-up columns, and the built file: its
shape, Ceuta's totality in 2027, the copy rules of the headline and the fold (DECISIONS A128, A129), the English
overlay, the size budget and check()."""

import gzip
import json
import unittest

from pipeline.build import game_copy
from pipeline.build import spain_eclipses as E
from pipeline.core.hexgrid import land_cells
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data"
US_DATA = ROOT / "web" / "data"


class EncodingTest(unittest.TestCase):
    def test_round_trip(self):
        a = {"c1": [100, 90, 95], "c2": [None, 200, None], "max": [300, 290, 310], "c3": [None, 380, None],
             "c4": [500, 480, 520], "set": [None, None, 400], "obs": [800, 1000, 650], "alt": [40, 41, 3]}
        enc = E.encode(a)
        self.assertEqual(enc["c2"], [None, 90, None])  # max − C2, the first non-null of its column
        self.assertEqual(enc["max"], [300, -10, 20])
        self.assertEqual(E.decode(enc), a)

    def test_central_seconds_clipped_by_the_sunset(self):
        a = {"c2": [None, 100, 100], "c3": [None, 400, 400], "set": [None, None, 250]}
        self.assertEqual(E.durations(a), [0, 300, 150])


@unittest.skipUnless((DATA / E.FILE).exists(), "sites/es/data/eclipses.json is not built")
class BuiltFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / E.FILE).read_text())
        cls.en = json.loads((DATA / "eclipses.en.json").read_text())
        cls.by_id = {e["id"]: e for e in cls.doc["eclipses"]}

    def test_shape(self):
        doc = self.doc
        self.assertEqual([e["id"] for e in doc["eclipses"]], list(E.ECLIPSE_IDS))
        self.assertEqual([e["kind"] for e in doc["eclipses"]], ["total", "total", "annular"])
        self.assertNotIn("cells", list(doc))  # the land hexes of world.json (A467)
        n = len(land_cells(json.loads((DATA / "world.json").read_text())["owner"]))
        for e in doc["eclipses"]:
            self.assertTrue(all(len(e[k]) == n for k in E.ARRAYS), e["id"])
            self.assertEqual(set(e["elements"]), {"t0_tdt", "x", "y", "d", "l1", "l2", "mu", "tan_f1", "tan_f2",
                                                  "valid"})
        self.assertEqual(doc["sources"], ["nasa_eclipses", "ign_eclipses"])
        self.assertIn("Fred Espenak", doc["acknowledgement"])

    def test_ceuta_has_the_longest_totality_in_2027(self):
        sp = self.by_id["2027-08-02"]["spain"]
        self.assertEqual(sp["longest"]["place"], "Ceuta")
        self.assertTrue(E.CEUTA_2027_S[0] <= sp["longest"]["s"] <= E.CEUTA_2027_S[1])
        self.assertEqual(self.by_id["2027-08-02"]["headline"], "La totalidad más larga de España, en Ceuta: casi "
                                                              "cinco minutos.")

    def test_the_copy_rules(self):
        for e in self.doc["eclipses"]:
            k = str(self.doc["eclipses"].index(e))
            en = self.en["eclipses"][k]
            for lang, headline in (("es", e["headline"]), ("en", en["headline"])):
                with self.subTest(e["id"], lang=lang):
                    self.assertEqual(game_copy.web_problems(headline, lang), [])
                    self.assertEqual(game_copy.headline_problems(headline, lang), [])
            # The fold holds the exact figures; it keeps the rules that are not about figures.
            for lang, lines in (("es", e["fold"]), ("en", [en["fold"][str(i)] for i in range(len(e["fold"]))])):
                for line in lines:
                    slop = [p for p in game_copy.headline_problems(line, lang) if p.startswith(("slop", "X of"))]
                    self.assertEqual(slop, [], line)

    def test_english_overlay_complete(self):
        en = self.en
        for key in ("vintage", "description"):
            self.assertIn(key, en)
        for k, e in enumerate(self.doc["eclipses"]):
            self.assertNotEqual(en["eclipses"][str(k)]["note"], e["note"])
            # The sunset's caveat only for an eclipse the Sun sets during somewhere in Spain.
            self.assertEqual("se pone" in e["note"], e["spain"]["sunset_hexes"] > 0)
            self.assertEqual(len(en["eclipses"][str(k)]["fold"]), len(e["fold"]))
            self.assertNotEqual(en["eclipses"][str(k)]["headline"], e["headline"])
            self.assertTrue(all(en["eclipses"][str(k)]["fold"][str(i)] != line for i, line in enumerate(e["fold"])))

    def test_budget_and_check(self):
        self.assertLessEqual(len(gzip.compress((DATA / E.FILE).read_bytes(), 9)), E.GZIP_BUDGET)
        self.assertEqual([lvl for lvl, _ in E.check(DATA)], ["PASS"])

    def test_spain_only(self):
        self.assertEqual(E.COUNTRIES, ("es",))
        self.assertFalse((US_DATA / E.FILE).exists())
        self.assertEqual(E.check(US_DATA), [])


if __name__ == "__main__":
    unittest.main()
