"""The drought of the Unciv mod (pipeline/build/spain_unciv_drought.py, DECISIONS A153, E419): the rates from a tiny
scenario matrix, the bands, the prices, the stockpiles, the lock-out, the copy rules and what the uniques evaluate to;
the rogation (A228, A229, E528): INPRO's records in Spain, its culture price, and the rain or the dry drought after it."""

import json
import re
import tempfile
from fractions import Fraction
import unittest
from pathlib import Path

from pipeline.build import game_copy as copy
from pipeline.build import spain_unciv_drought as D
from pipeline.build import unciv
from pipeline.build import unciv_events as ev
from pipeline.build import spain_unciv_fire as fire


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


# Two municipalities 10 km square, 10 km apart, on an identity projection (km): Murcia's province and Toledo's.
MUNIS = [{"rings": [[(0, 0), (10, 0), (10, 10), (0, 10)]], "state_fips": "30"},
         {"rings": [[(20, 0), (30, 0), (30, 10), (20, 10)]], "state_fips": "45"}]


def record(place, x, y, year):
    return {"year": year, "month": None, "day": None, "cause": "Drought", "place": place, "lon": x, "lat": y,
            "reliability": 2, "source_type": "Secondary"}


INPRO = {"records": [record("Murcia", 5, 5, 1600), record("Murcia ", 6, 5, 1333), record("Murcia", 4, 5, 1700),
                     record("Gran Canaria", 10.4, 5, 1800),  # 0.4 km off the coast: kept, in the nearest municipality
                     record("Abroad", -2, 5, 1650),  # 2 km out: abroad
                     record("Carcassonne", 25, 5, 1700),  # falls in Spain, excluded
                     record("La solana", 25, 6, 1949), record("La Solana", 24, 6, 1750),
                     record("Seville", 21, 1, 1760)]}


def rogation():
    return D.rogations(INPRO, MUNIS, lambda lon, lat: (lon, lat))


def summary(rogation_in_spain=None):
    tiles = [tile([0, 1, 2]), tile([2, 3], "Grassland"), tile([4]), tile([6, 7]), tile([5], "Mountain"),
             unciv.Tile(cells=[8], base="Ocean")]
    return {"drought": D.season(DOC, tiles, rogation_in_spain or rogation())}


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
        self.assertEqual(hit["text"], D.TEXTS["hit"]["en"])
        self.assertIn(ev.set_line(D.OVER, f"[turns] + {D.PENALTY_TURNS}"), hit["uniques"])
        self.assertIn(f"[{D.PENALTY_PCT}]% [Food] [in all cities] <for [{D.PENALTY_TURNS}] turns> {ev.HIDDEN}", hit["uniques"])
        self.assertFalse(any(u.startswith("Only available") for u in hit["uniques"]))  # always a way out
        self.assertEqual(self.drought["uniques"], [ev.FIRST_CHOICE])

    def test_the_plant_covers_this_drought_and_the_next(self):
        (plant,) = [c for c in self.warning["choices"] if c["text"] == D.TEXTS["plant"]["en"]]
        self.assertIn(ev.set_line(D.PROTECTED, 1), plant["uniques"])
        self.assertIn(ev.set_line(D.RESERVE, 1), plant["uniques"])
        plant_first, held, plant_held, *_ = self.drought["choices"]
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


class RogationsTest(unittest.TestCase):
    def test_the_records_in_spain(self):
        r = rogation()
        self.assertEqual((r["records"], r["outside"], r["excluded"]), (7, 1, {"Carcassonne": 1}))
        self.assertEqual((r["first_year"], r["last_year"]), (1333, 1949))
        self.assertEqual(r["places"], 4)  # «Murcia » and «Murcia», «La solana» and «La Solana» are one place each
        self.assertEqual(r["top"], [{"place": "Murcia", "province": "Murcia", "records": 3},
                                    {"place": "La Solana", "province": "Toledo", "records": 2},
                                    {"place": "Gran Canaria", "province": "Murcia", "records": 1},
                                    {"place": "Sevilla", "province": "Toledo", "records": 1}])

    def test_equal_spellings_tie_break_alphabetically(self):
        """«La solana» and «La Solana» have one record each: the place takes the first in code point order, «La
        Solana», whatever the order of the rows."""
        for records in (INPRO["records"], INPRO["records"][::-1]):
            r = D.rogations({"records": records}, MUNIS, lambda lon, lat: (lon, lat))
            self.assertIn({"place": "La Solana", "province": "Toledo", "records": 2}, r["top"])

    def test_no_record_no_years(self):
        r = D.rogations({"records": []}, MUNIS, lambda lon, lat: (lon, lat))
        self.assertEqual((r["records"], r["first_year"], r["top"]), (0, None, []))

    def test_the_build_fails_with_no_record_in_spain(self):
        """The Civilopedia line and the page need the place with most records: no placeholder, the build stops."""
        empty = D.rogations({"records": []}, MUNIS, lambda lon, lat: (lon, lat))
        with self.assertRaisesRegex(ValueError, "no rogation record falls in Spain"):
            summary(empty)


class CheckTest(unittest.TestCase):
    """check() on an unciv.json with the rogation: PASS, FAIL without records, WARN for an EXCLUDE entry no longer met."""

    def check(self, **rogation_changes):
        drought = summary()["drought"]
        drought["rogation"] |= rogation_changes
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "unciv.json").write_text(json.dumps({"summary": {"drought": drought}}))
            return D.check(tmp)

    def test_a_rogation_in_spain_passes(self):
        out = self.check()
        self.assertEqual([s for s, _ in out], ["PASS", "PASS"])
        self.assertIn("7 INPRO records in Spain at 4 places", out[1][1])

    def test_no_record_fails(self):
        out = self.check(records=0)
        self.assertEqual(out[-1], ("FAIL", "unciv.json drought: no INPRO rogation in Spain"))

    def test_no_rogation_fails(self):
        drought = summary()["drought"]
        del drought["rogation"]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "unciv.json").write_text(json.dumps({"summary": {"drought": drought}}))
            self.assertEqual(D.check(tmp)[-1][0], "FAIL")

    def test_an_exclusion_that_no_longer_applies_warns(self):
        out = self.check(excluded={})
        self.assertEqual(out[-1][0], "WARN")
        self.assertIn("'Carcassonne' no longer falls in Spain", out[-1][1])


class RogationEventsTest(unittest.TestCase):
    def setUp(self):
        self.summary = summary()
        self.warning, self.drought = D.events(self.summary)
        self.texts = self.summary["drought"]["texts"]

    def rogations(self):
        return [c for c in self.warning["choices"] if c["text"] == D.TEXTS["rogation"]["en"]]

    def test_one_culture_price_per_era_span_of_the_fire_brigades(self):
        self.assertEqual([(a, b) for a, b, _ in D.ROGATION_COSTS], [(a, b) for a, b, _ in fire.COSTS])
        self.assertEqual(set(ev.costs_by_era(D.ROGATION_COSTS)), set(unciv.ERAS))
        choices = self.rogations()
        self.assertEqual(len(choices), len(D.ROGATION_COSTS))
        for c, (start, end, n) in zip(choices, D.ROGATION_COSTS):
            self.assertEqual(c["uniques"][0], f"Gain [-{n}] [Culture] {ev.SPEED} {ev.HIDDEN}")
            self.assertEqual(c["uniques"][1], f"Only available <when above [{n}] [Culture]>"
                                              f"{ev.era_conditions(start, end)} {ev.SPEED} {ev.HIDDEN}")
            self.assertIn(ev.only_available(ev.equal(D.RESERVE, 0)), c["uniques"])  # the plant's case is «trust»
            self.assertIn(ev.due_in(D.DUE, D.COUNTDOWN), c["uniques"])
            self.assertIn(ev.set_line(D.ROGATION, 1), c["uniques"])
            self.assertFalse(any("weight" in u for u in c["uniques"]))  # the AI weighs it as waiting
            self.assertEqual([p["text"] for p in c["civilopediaText"]],
                             [copy.pay_text(n, "Culture")["en"], self.texts["rogation_spend"]["en"],
                              self.texts["rogation_rain"]["en"]])
        names = [c["text"] for c in self.warning["choices"]]
        self.assertLess(names.index(D.TEXTS["plant"]["en"]), names.index(D.TEXTS["rogation"]["en"]))
        self.assertLess(names.index(D.TEXTS["rogation"]["en"]), names.index(D.TEXTS["wait"]["en"]))

    def test_the_ai_weights_are_the_choices_weights(self):
        weight = lambda c: next((int(re.search(r"\[\+(\d+)\]%", u)[1]) for u in c["uniques"] if "weight" in u), 0)
        names = {D.TEXTS[k]["en"]: k for k in ("dam", "plant", "rogation", "wait")}
        for c in self.warning["choices"]:
            if c["text"] in names:
                self.assertEqual(weight(c), D.AI_WEIGHTS[names[c["text"]]], c["text"])

    def test_the_ai_odds(self):
        """Unciv weighs a choice 1 + pct / 100: with the rogation on offer the dam drops from 2 in 3 to 1 in 2, and the
        drought finds the AI prepared 7 times in 12 instead of 2 in 3 (two rogations in three bring no rain)."""
        F = Fraction
        self.assertEqual(D.ai_odds(("dam", "wait")), {"dam": F(2, 3), "wait": F(1, 3), "prepared": F(2, 3)})
        self.assertEqual(D.ai_odds(("dam", "rogation", "wait")),
                         {"dam": F(1, 2), "rogation": F(1, 4), "wait": F(1, 4), "prepared": F(7, 12)})
        self.assertEqual(D.ai_odds(("dam", "plant", "wait"))["prepared"], F(4, 5))
        self.assertEqual(D.ai_odds(("dam", "plant", "rogation", "wait"))["rogation"], F(1, 6))
        for offered in D.AI_OFFERS:
            odds = D.ai_odds(offered)
            self.assertEqual(sum(odds[k] for k in offered), 1)
            self.assertIn("wait", offered)

    def test_the_drought_after_a_rogation(self):
        order = [c["text"] for c in self.drought["choices"]]
        self.assertEqual(order, [D.TEXTS[k]["en"] for k in ("plant_first", "held", "plant_held", "rain", "dry", "hit")])
        plant_first, held, plant_held, rain, dry, hit = self.drought["choices"]
        self.assertIn(ev.only_available(ev.equal(D.ROGATION, 1), f"<with [{D.RAIN_PCT}]% chance>"), rain["uniques"])
        self.assertFalse(any(u.startswith(f"Set [{D.OVER}]") or "[Food]" in u for u in rain["uniques"]))
        self.assertIn(ev.only_available(ev.equal(D.ROGATION, 1)), dry["uniques"])
        self.assertEqual([u for u in dry["uniques"] if not u.startswith(("Only available", f"Set [{D.DUE}]",
                                                                          f"Set [{D.ROGATION}]"))],
                         [u for u in hit["uniques"] if not u.startswith((f"Set [{D.DUE}]", f"Set [{D.ROGATION}]"))])
        self.assertEqual([p["text"] for p in dry["civilopediaText"]],
                         [self.texts["dry_effect"]["en"], self.texts["hit_effect"]["en"]])
        self.assertEqual((D.RAIN_PCT, copy.one_in_count(D.RAIN)), (33, 3))

    def test_every_drought_choice_ends_the_chain(self):
        for c in self.drought["choices"]:
            self.assertIn(ev.set_line(D.DUE, 0), c["uniques"])
            self.assertIn(ev.set_line(D.ROGATION, 0), c["uniques"])
        self.assertIn(D.ROGATION, [r["name"] for r in D.resources()])

    def test_the_rogation_does_not_change_how_often_droughts_come(self):
        self.assertEqual(self.summary["drought"]["every_turns"], [8, 13])

    def test_the_summary_and_the_texts(self):
        r = self.summary["drought"]["rogation"]
        self.assertEqual((r["records"], r["rain_pct"], r["costs"]), (7, 33, [list(c) for c in D.ROGATION_COSTS]))
        for key in ("rogation", "rogation_spend", "rogation_rain", "rain", "rain_effect", "dry", "dry_effect"):
            for lang in ("es", "en"):
                self.assertEqual(copy.popup_problems(self.texts[key][lang], lang), [], (key, lang))
        self.assertEqual(self.texts["rogation_rain"]["es"], "Llueve a tiempo tras más o menos una de cada tres rogativas.")
        self.assertEqual(self.texts["rogation_rain"]["en"], "Rain comes in time after roughly one in three processions.")
        pedia = self.texts["pedia_rogation"]
        self.assertIn("INPRO (Domínguez-Castro y otros, de la Universidad de Zaragoza, el CSIC y otros centros)", pedia["es"])
        self.assertIn("INPRO database (Domínguez-Castro and others, of the University of Zaragoza, the CSIC and other centres)",
                      pedia["en"])
        self.assertIn("reúne 7 registros de rogativas", pedia["es"])  # records, not dates: many have no day or month
        self.assertIn("convención", pedia["es"])
        self.assertIn("rule of the game", pedia["en"])
        # centuries, not years (Unciv's Spanish would write 1333 as 1.333)
        self.assertIn("Los más antiguos son del siglo XIV. Los más recientes, del siglo XX.", pedia["es"])
        self.assertIn("The oldest are from the 14th century. The latest are from the 20th century.", pedia["en"])
        self.assertEqual((D.unciv_count(2824)["es"], D.unciv_count(2824)["en"], D.unciv_count(79)["es"]),
                         ("2.824", "2,824", "79"))
        self.assertIn("Murcia, with 3", pedia["en"])
        self.assertEqual(D.pedia(self.summary), [self.texts["pedia"]["en"], pedia["en"]])
        self.assertEqual(self.texts["culture_10"]["es"], copy.pay_text(10, "Culture")["es"])

    def test_the_built_summary_matches_the_sample(self):
        """unciv.json as built from INPRO v1: the counts the design measured."""
        path = Path(__file__).resolve().parent.parent / "sites/es/data/unciv.json"
        r = json.loads(path.read_text())["summary"]["drought"]["rogation"]
        self.assertEqual((r["records"], r["places"], r["first_year"], r["last_year"], r["excluded"]),
                         (2824, 79, 1333, 1949, {"Carcassonne": 2}))
        self.assertEqual(r["top"][:3], [{"place": "Murcia", "province": "Murcia", "records": 451},
                                        {"place": "Toledo", "province": "Toledo", "records": 314},
                                        {"place": "Barcelona", "province": "Barcelona", "records": 281}])
        self.assertIn({"place": "Sevilla", "province": "Sevilla", "records": 129}, r["top"])  # INPRO's «Seville»


if __name__ == "__main__":
    unittest.main()
