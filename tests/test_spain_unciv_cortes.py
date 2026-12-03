"""The blackout of the Unciv mod (build/spain_unciv_cortes.py, DECISIONS A285, E586): each community's chance from its
TIEPI of the grid's own faults against Spain's (force majeure left out), the trigger lines (a nation's name, every other major civilization through
MultiFilter, after Electricity, the lock), the costs from the Industrial era, the hidden stockpiles, the texts (one
figure a sentence, no brackets, no years) and check(); and the built unciv.json."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import game_copy as copy
from pipeline.build import spain_unciv_cortes as K
from pipeline.build import unciv_events as ev
from pipeline.build.spain_cortes import ROW
from pipeline.core.paths import ROOT

ES = ROOT / "sites/es/data"


def row(own_h, mva, force_h=0.0):
    r = [0.0] * len(ROW)
    r[0], r[2], r[3], r[7] = own_h + force_h, own_h, force_h, mva
    return r


def doc():
    """Galicia (12: 15, 27, 32, 36) at 1.708 h, Madrid (13: 28) at 0.468 h, every other province at Spain's 1.047 h,
    the real five-year figures; one year each, as the mean of a one-year series."""
    from pipeline.sources.es.provinces import PROVINCES
    data = {p: {"T": {"2021": row(1.047, 100)}} for p in PROVINCES}
    for p in ("15", "27", "32", "36"):
        data[p]["T"]["2021"] = row(1.708, 100)
    data["28"]["T"]["2021"] = row(0.468, 100)
    return {"mean": {"from": 2021, "to": 2021}, "data": data, "spain": {"T": {"mean": row(1.047, 1)}}}


NATIONS = [{"code": "12", "name": "Galicia", "city_state": False}, {"code": "13", "name": "Madrid", "city_state": False},
           {"code": "09", "name": "Cataluña (Catalunya)", "city_state": False},
           {"code": "18", "name": "Ceuta", "city_state": True}]


class ChanceTest(unittest.TestCase):
    def test_each_community_against_spain(self):
        s = K.season(doc(), NATIONS)
        got = {c["name"]: c["chance"] for c in s["communities"]}
        self.assertEqual(got, {"Galicia": 7, "Madrid": 2, "Cataluña (Catalunya)": 4})  # no city-state
        self.assertEqual(s["spain_h"], 1.047)
        self.assertEqual([K.chance(h, 1.0) for h in (0.0, 0.1, 1.0, 2.0, 5.0)], [1, 1, 4, 8, 10])  # clipped to 1-10

    def test_a_volcano_does_not_make_the_grid_need_servicing(self):
        d = doc()
        for p in ("15", "27", "32", "36"):  # Galicia: the same own faults, plus 10 h of force majeure
            d["data"][p]["T"]["2021"] = row(1.708, 100, force_h=10.0)
        d["spain"]["T"]["mean"] = row(1.047, 1, force_h=3.0)
        self.assertEqual({c["name"]: c["chance"] for c in K.season(d, NATIONS)["communities"]}["Galicia"], 7)
        self.assertEqual(K.season(d, NATIONS)["spain_h"], 1.047)


class LinesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = {"cortes": K.season(doc(), NATIONS)}
        cls.lines = K.global_uniques(cls.summary)
        cls.events = {e["name"]: e for e in K.events(cls.summary)}

    def test_one_line_a_community_and_one_for_every_other_major_civilization(self):
        warnings = [l for l in self.lines if f"[{K.WARNING}]" in l]
        self.assertEqual(len(warnings), 4)
        self.assertIn("<for [Galicia] Civilizations> <with [7]% chance>", warnings[0])
        self.assertIn("<for [Cataluña (Catalunya)] Civilizations>", warnings[2])
        self.assertIn("<for [{Major} {non-[Galicia]} {non-[Madrid]} {non-[Cataluña (Catalunya)]}] Civilizations> "
                      f"<with [{K.BASE_PCT}]% chance>", warnings[3])
        for l in warnings:
            self.assertIn("<upon turn start>", l)
            self.assertIn("<after discovering [Electricity]>", l)
            self.assertIn(K.lock_conditions(), l)  # one chain at a time
            self.assertTrue(l.endswith(ev.HIDDEN))
        self.assertEqual(self.lines[-1], ev.due_trigger(K.BLACKOUT, K.DUE))

    def test_choices_costs_and_the_blackout(self):
        warning = self.events[K.WARNING]
        pay, wait = warning["choices"]
        self.assertIn("Gain [-400] [Gold] <(modified by game speed)> <hidden from users>", pay["uniques"])
        self.assertIn("<starting from the [Industrial era]>", pay["uniques"][1])
        self.assertIn(ev.weight_line(K.AI_PAY_WEIGHT_PCT), pay["uniques"])
        self.assertNotIn(ev.due_in(K.DUE, K.COUNTDOWN), pay["uniques"])  # paying covers it
        self.assertEqual(wait["uniques"], [ev.due_in(K.DUE, K.COUNTDOWN)])
        (repair,) = self.events[K.BLACKOUT]["choices"]
        self.assertEqual(repair["uniques"], ["[-25]% [Production] [in all cities] <for [5] turns> <hidden from users>",
                                             ev.set_line(K.OVER, "[turns] + 5"), ev.set_line(K.DUE, 0)])
        self.assertEqual({r["name"] for r in K.resources()}, {K.DUE, K.OVER})
        self.assertTrue(all("Stockpiled" in r["uniques"] for r in K.resources()))

    def test_the_texts(self):
        texts = self.summary["cortes"]["texts"]
        for key in ("event", "blackout_event"):  # the popups; a choice's own lines give the exact terms (E366)
            for lang in ("es", "en"):
                with self.subTest(key=key, lang=lang):
                    self.assertEqual(copy.popup_problems(texts[key][lang], lang), [])
        self.assertIn("más de sesenta minutos", texts["event"]["es"])
        for t in texts.values():
            for s in t.values():
                self.assertIsNone(re.search(r"[\[\]{}«»]|\b(19|20)\d\d\b", s), s)
        self.assertEqual(K.pedia(self.summary), [texts["pedia"]["en"]])

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(K.check(tmp), [])
            path = Path(tmp) / "unciv.json"
            comms = [{"name": f"C{k}", "own_h": 1.047, "chance": 4} for k in range(17)]
            path.write_text(json.dumps({"summary": {"cortes": {"spain_h": 1.047, "communities": comms}}}))
            self.assertEqual(K.check(tmp)[0][0], "PASS")
            comms[0]["chance"] = 9
            path.write_text(json.dumps({"summary": {"cortes": {"spain_h": 1.047, "communities": comms}}}))
            self.assertEqual(K.check(tmp)[0][0], "FAIL")
            path.write_text(json.dumps({"summary": {}}))
            self.assertEqual(K.check(tmp)[0][0], "FAIL")


@unittest.skipUnless((ES / "unciv.json").exists(), "unciv.json not built")
class BuiltTest(unittest.TestCase):
    def test_the_real_chances(self):
        s = json.loads((ES / "unciv.json").read_text())["summary"]["cortes"]
        got = {c["name"]: c["chance"] for c in s["communities"]}
        self.assertEqual(len(got), 17)
        # the distributors' own faults only (E586): Canarias 4, not the 8 that its 2019-2021 one-off events would give
        self.assertEqual((got["Galicia"], got["Madrid"], got["Cantabria"], got["Castilla y León"], got["Canarias"],
                          got["Andalucía"]), (5, 2, 2, 5, 4, 6))
        self.assertEqual(s["texts"]["wait"], "Dejarlo para más adelante")  # unciv.json is the Spanish layer


if __name__ == "__main__":
    unittest.main()
