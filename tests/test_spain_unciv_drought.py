"""The drought of the Unciv mod (pipeline/build/spain_unciv_drought.py, DECISIONS A153, E419): the rates from a tiny
scenario matrix, the bands, the prices, the stockpiles, the lock-out, the copy rules and what the uniques evaluate to."""

import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.build import spain_unciv_drought as D
from pipeline.build import unciv
from pipeline.build import unciv_events as ev


def months(first="2019-10", n=24):
    y, m = map(int, first.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


# Two hydrological years. Unit 0 reaches Alerta in the first, unit 1 never, unit 2 has data only in the second
# (Emergencia), unit 3 none at all.
DOC = {"months": months(),
       "units": [{"scenario": "0" * 5 + "1" * 3 + "2" + "0" * 3 + "0" * 12},
                 {"scenario": "0" * 24},
                 {"scenario": "-" * 12 + "3" + "0" * 11},
                 {"scenario": "-" * 24}],
       "cell_unit": [[0, 2, 0], [2, 3, 1], [5, 1, 2], [6, 1, 3]]}  # Spain: one year in three


def tile(cells, base="Plains", national=True):
    return unciv.Tile(cells=cells, land=cells, national=cells if national else [], base=base)


def summary():
    tiles = [tile([0, 1, 2]), tile([2, 3], "Grassland"), tile([4]), tile([6, 7]), tile([5], "Mountain"),
             unciv.Tile(cells=[8], base="Ocean")]
    return {"drought": D.season(DOC, tiles)}


class RatesTest(unittest.TestCase):
    def test_rates_from_a_tiny_matrix(self):
        self.assertEqual(D.hydro_years(DOC["months"]), [list(range(12)), list(range(12, 24))])
        self.assertEqual(D.unit_rates(DOC), [0.5, 0.0, 1.0, None])

    def test_tiles_take_their_largest_unit_or_spains_mean(self):
        unit_of = [0, 0, 1, 1, 2, 3, None, None]
        tiles = [tile([0, 1, 2]), tile([2, 3]), tile([5]), tile([6, 7]), unciv.Tile(cells=[4], base="Ocean")]
        rates, spain = D.tile_rates(tiles, unit_of, D.unit_rates(DOC))
        self.assertAlmostEqual(spain, (0.5 * 2 + 0 * 2 + 1.0) / 5)
        self.assertEqual(rates[:2], [0.5, 0.0])
        self.assertEqual(rates[2:4], [spain, spain])  # a unit without data, and no unit
        self.assertIsNone(rates[4])

    def test_the_summary_and_its_weights(self):
        d = summary()["drought"]
        self.assertEqual((d["years"], d["first_year"], d["last_year"], d["units"]), (2, "2019-10", "2021-09", 3))
        self.assertEqual({c["terrain"] for c in d["classes"]}, {"Plains", "Grassland", "Mountain"})
        self.assertEqual(d["one_in"], copy.one_in_count(d["spain_rate"]))
        # a third of the years: a warning every 3 turns, the drought 5 turns later, 5 more of penalty when unprepared
        self.assertEqual(d["every_turns"], [8, 13])
        self.assertEqual(D.every_turns(0.359), [8, 13])


class EventsTest(unittest.TestCase):
    def setUp(self):
        self.summary = summary()
        self.warning, self.drought = D.events(self.summary)
        self.globals = D.global_uniques(self.summary)

    def test_bands_cover_every_per_mille(self):
        bands = D.bands()
        self.assertEqual([p for p, _, _ in bands], list(range(1, 101)))
        self.assertIsNone(bands[-1][2])
        for (_, _, hi), (_, lo, _) in zip(bands, bands[1:]):
            self.assertEqual(hi + 1, lo)
        self.assertEqual((D.chance(0), D.chance(4), D.chance(6), D.chance(D.SCALE)), (0, 0, 1, 100))

    def test_every_paid_choice_has_a_price_in_every_era(self):
        dams = [c for c in self.warning["choices"] if c["text"] == D.TEXTS["dam"]["en"]]
        plants = [c for c in self.warning["choices"] if c["text"] == D.TEXTS["plant"]["en"]]
        self.assertEqual(len(dams), len(D.COSTS))
        self.assertEqual(set(ev.costs_by_era(D.COSTS)), set(unciv.ERAS))
        self.assertEqual(set(ev.costs_by_era(D.PLANT_COSTS, D.PLANT_ERA)),
                         set(unciv.ERAS[unciv.ERAS.index(D.PLANT_ERA):]))
        with self.assertRaises(ValueError):
            ev.costs_by_era(D.PLANT_COSTS)  # the plant has no price before the Industrial era
        (plant,) = plants
        only = " ".join(u for u in plant["uniques"] if u.startswith("Only available"))
        self.assertIn(f"<starting from the [{D.PLANT_ERA}]>", only)
        self.assertIn("<when number of [[Coastal] Cities] is more than [0]>", only)

    def test_stockpiles_are_hidden_and_every_set_line_too(self):
        for r in D.resources():
            self.assertEqual(set(r["uniques"]), set(ev.STOCKPILE_UNIQUES))
        for c in self.warning["choices"] + self.drought["choices"]:
            for u in c["uniques"]:
                if u.startswith("Set [") or u.startswith("Only available") or "[Food]" in u:
                    self.assertTrue(u.endswith(ev.HIDDEN), u)

    def test_the_lock_out(self):
        warnings = [g for g in self.globals if f"Triggers a [{D.WARNING}]" in g]
        self.assertEqual(len(warnings), 100)
        for g in warnings:
            self.assertIn(f"<when number of [{D.DUE}] is equal to [0]>", g)
            self.assertIn(f"<when number of [turns] is more than [[{D.OVER}] - 1]>", g)
            self.assertTrue(g.endswith(ev.HIDDEN))
        self.assertIn(ev.due_trigger(D.DROUGHT, D.DUE), self.globals)
        for c in self.warning["choices"]:
            self.assertIn(ev.due_in(D.DUE, D.COUNTDOWN), c["uniques"])
        for c in self.drought["choices"]:
            self.assertIn(ev.set_line(D.DUE, 0), c["uniques"])
        hit = self.drought["choices"][-1]
        self.assertIn(ev.set_line(D.OVER, f"[turns] + {D.PENALTY_TURNS}"), hit["uniques"])
        self.assertIn(f"[{D.PENALTY_PCT}]% [Food] [in all cities] <for [{D.PENALTY_TURNS}] turns> {ev.HIDDEN}", hit["uniques"])
        self.assertFalse(any(u.startswith("Only available") for u in hit["uniques"]))  # always a way out
        self.assertEqual(self.drought["uniques"], [ev.FIRST_CHOICE])

    def test_the_plant_covers_this_drought_and_the_next(self):
        (plant,) = [c for c in self.warning["choices"] if c["text"] == D.TEXTS["plant"]["en"]]
        self.assertIn(ev.set_line(D.PROTECTED, 1), plant["uniques"])
        self.assertIn(ev.set_line(D.RESERVE, 1), plant["uniques"])
        plant_first, held, plant_held, _ = self.drought["choices"]
        # the first drought after the plant: the plant's own text, and the reserve stays for the next one
        self.assertEqual(plant_first["text"], D.TEXTS["plant_first"]["en"])
        self.assertIn(ev.only_available(ev.equal(D.PROTECTED, 1), ev.equal(D.RESERVE, 1)), plant_first["uniques"])
        self.assertIn(ev.set_line(D.PROTECTED, 0), plant_first["uniques"])
        self.assertFalse(any(u.startswith(f"Set [{D.RESERVE}]") for u in plant_first["uniques"]))
        self.assertIn(ev.only_available(ev.equal(D.PROTECTED, 1)), held["uniques"])  # a dam: no reserve to spend
        self.assertIn(ev.set_line(D.PROTECTED, 0), held["uniques"])
        self.assertIn(ev.set_line(D.RESERVE, 0), plant_held["uniques"])

    def test_the_expression_is_the_mean_of_the_owned_land(self):
        w = D.weights(self.summary["drought"])
        expr = D.expression(w)
        terms = dict((b, int(v)) for b, v in re.findall(r"\[Owned \[(\w+)\] Tiles\] \* (\d+)", expr))
        self.assertEqual(terms, w)
        self.assertTrue(expr.endswith("/ [Owned [Land] Tiles]"))
        owned = {"Plains": 3, "Grassland": 1}
        mean = round(sum(w[b] * n for b, n in owned.items()) / sum(owned.values()))  # Unciv rounds the result
        self.assertEqual(D.chance(mean), round(mean / 10))

    def test_texts_pass_the_popup_rules(self):
        texts = self.summary["drought"]["texts"]
        for key in ("event", "drought_event"):
            for lang in ("es", "en"):
                self.assertEqual(copy.popup_problems(texts[key][lang], lang), [], (key, lang))
        for key, t in texts.items():
            for lang in ("es", "en"):
                for sentence in re.split(r"(?<=\.)\s", t[lang]):
                    self.assertLessEqual(len(copy._number_runs(sentence, lang)), 1, (key, lang, sentence))


if __name__ == "__main__":
    unittest.main()
