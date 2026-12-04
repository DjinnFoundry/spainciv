"""The chained events of the Unciv mod and their data: MITECO's planting tables (pipeline/sources/es/repoblaciones.py),
the promotions of the fiestas lists (pipeline/sources/es/fiestas.py), the event helpers (pipeline/build/unciv_events.py),
the fire's aftermath (pipeline/build/spain_unciv_fire.py), the fiestas ladder (pipeline/build/spain_unciv_fiestas.py)
and what the mod, the page and the README make of them (pipeline/play.py)."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries, play
from pipeline.build import spain_unciv_fiestas as fiestas
from pipeline.build import spain_unciv_fire as fire
from pipeline.build import unciv, game_copy as copy, unciv_events as ev
from pipeline.sources.es import fiestas as fiestas_source
from pipeline.sources.es import repoblaciones as R
from tests.test_calidad_aire import xlsx

HEAD = ["Comunidad Autónoma", "Protectoras (ha)", "Productoras (ha)", "Total (ha)",
        "Forestación de tierrras agrícolas (ha)", "Superficie total repoblada por CC.AA. (ha)",
        "Superficie de reposición de marras (ha)"]
HEAD_2005 = ["Comunidades Autónomas", "Protectoras (ha)", "Productoras (ha)", "Total (ha)",
             "Superficie de reposición de marras (ha)", "Política Agraria Común (PAC) (ha)",
             "Superficie total repoblada por CC.AA. (ha)"]


def sheet(title, head, rows, total, notes=()):
    return [[title], [None], head, *rows, [None], ["TOTAL", *total], *([n] for n in notes)]


def book(path: Path, sheets: dict) -> dict:
    path.write_bytes(xlsx(sheets))
    from pipeline.core.xlsx import sheets as read
    return read(path)


# The fire season's choices as main built them before the chains (fixture of FireSeasonTest.summary in test_unciv.py),
# with the engine's payment and effect lines hidden (DECISIONS E366): the chains may only add hidden Set lines after
# them.
FIRE_GOLDEN = [
    ["Gain [-60] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [60] [Gold]> <before the [Medieval era]> <(modified by game speed)> <hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-150] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [150] [Gold]> <starting from the [Medieval era]> <before the [Industrial era]> "
     "<(modified by game speed)> <hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-400] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [400] [Gold]> <starting from the [Industrial era]> <(modified by game speed)> "
     "<hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["[-25]% [Production] [in all cities] <for [5] turns> <hidden from users>"],
]


def fire_summary() -> dict:
    return {"classes": [{"class": "Mountain", "tiles": 60, "weight": 230}, {"class": "Hill", "tiles": 190, "weight": 200},
                        {"class": "Land", "tiles": 700, "weight": 67}],
            "texts": {k: t.format(n=311, ha=500, seasons=10, per=copy.approx_text(31.1), times=3, k=fire.CHECK_TURNS,
                                  penalty=fire.PENALTY_PCT, turns=fire.PENALTY_TURNS)
                      for k, t in fire.TEXTS.items()} | fire.season_gold_texts()}


class EventHelpersTest(unittest.TestCase):
    def test_pay_choices_in_gold_are_as_before_the_stat(self):
        """pay_choices' output with the default stat, byte for byte as main built it before `stat` (A228): the fire,
        fiestas and drought choices that pay gold cannot move."""
        golden = json.loads((Path(__file__).parent / "fixtures/pay_choices_golden.json").read_text())
        fire_costs = ((None, "Medieval era", 60), ("Medieval era", "Industrial era", 150), ("Industrial era", None, 400))
        cases = {
            "plain": ev.pay_choices("Pay", fire_costs),
            "full": ev.pay_choices("Pay", fire_costs, extra_uniques=("Set [X] to [1] <hidden from users>",),
                                   ai_weight=100, conditions=("<when number of [Y] is equal to [0]>",),
                                   effects=("It works.", "Twice.")),
            "first_era": ev.pay_choices("Plant", (("Industrial era", None, 800),), first_era="Industrial era",
                                        conditions=("<a>", "<b>")),
        }
        self.assertEqual(json.dumps(cases, ensure_ascii=False, indent=1, sort_keys=True),
                         json.dumps(golden, ensure_ascii=False, indent=1, sort_keys=True))
        self.assertEqual(ev.pay_choices("Pay", fire_costs, stat="Gold"), cases["plain"])
        culture = ev.pay_choices("Pray", fire_costs, stat="Culture")
        self.assertEqual(culture[0]["uniques"][:2], ["Gain [-60] [Culture] <(modified by game speed)> <hidden from users>",
                                                     "Only available <when above [60] [Culture]> <before the [Medieval era]> "
                                                     "<(modified by game speed)> <hidden from users>"])

    def test_weights_reproduce_the_probabilities(self):
        p = {"natural": 0.878, "timber": 0.075, "protective": 0.047}
        w = ev.weights_for(p)
        self.assertEqual(w, {"natural": 1768, "timber": 60, "protective": 0})
        for k, q in ev.ai_probabilities(w).items():
            self.assertAlmostEqual(q, p[k], delta=0.002)

    def test_chance_bands_generalise_the_fire_bands(self):
        self.assertEqual(ev.chance_bands(lambda x: min(x // 2, 3), range(10)), [(1, 2, 3), (2, 4, 5), (3, 6, None)])
        self.assertEqual(fire.bands(), ev.chance_bands(fire.chance, range(fire.UNIT + 1)))
        self.assertEqual(ev.band_condition("Cities", 2, 3), "<when number of [Cities] is between [2] and [3]>")
        self.assertEqual(ev.band_condition("Cities", 6, None), "<when number of [Cities] is more than [5]>")

    def test_costs_by_era_needs_every_era_once(self):
        self.assertEqual(ev.costs_by_era(fire.COSTS)["Information era"], 400)
        with self.assertRaisesRegex(ValueError, "without a cost"):
            ev.costs_by_era(fire.COSTS[:2])
        with self.assertRaisesRegex(ValueError, "two costs"):
            ev.costs_by_era((*fire.COSTS, (None, "Classical era", 1)))

    def test_the_fire_choices_keep_mains_lines(self):
        (event,) = fire.events_json(fire_summary())
        for choice, golden in zip(event["choices"], FIRE_GOLDEN, strict=True):
            self.assertEqual(choice["uniques"][:len(golden)], golden)
            self.assertTrue(all(ev.HIDDEN in u and u.startswith(("Set [", "Only available")) for u in choice["uniques"][len(golden):]))

    def test_hidden_stockpile_and_lines(self):
        r = ev.hidden_stockpile("X due")
        self.assertEqual((r["name"], r["terrainsCanBeFoundOn"], set(r["uniques"])), ("X due", [], set(ev.STOCKPILE_UNIQUES)))
        self.assertEqual(ev.due_in("X due", 3), "Set [X due] to [[turns] + 3] <hidden from users>")
        self.assertEqual(ev.only_available("<a>", "<b>"), "Only available <a> <b> <hidden from users>")
        self.assertEqual(ev.due_trigger("E", "X due"),
                         "Triggers a [E] event <upon turn start> <for [Major] Civilizations> "
                         "<when number of [X due] is more than [0]> <when number of [turns] is more than [[X due] - 1]> "
                         "<hidden from users>")


def planted(total, protective, productive, unreported=(), farmland=None, no_total=()):
    return {"total_ha": total, "protective_ha": protective, "productive_ha": productive, "farmland_ha": farmland,
            "replacement_ha": None, "unreported": list(unreported), "no_total": list(no_total), "notes": []}


class AftermathTest(unittest.TestCase):
    """spain_unciv_fire.aftermath: planting against burning over the years both sources cover."""

    def setUp(self):
        fires = [{"year": 2015, "area_ha": 900.0}, {"year": 2016, "area_ha": 600.0}, {"year": 2016, "area_ha": 400.0},
                 {"year": 2017, "area_ha": 1000.0}, {"year": 2018, "area_ha": 5000.0}]
        self.effis = {"years": [2015, 2018], "fires": fires}
        # MITECO 2016-2017 only: 2015 and 2018 burnt land counts for nothing.
        # Farmland afforestation (60 ha in 2016) is in MITECO's total but not in the planting the shares count.
        self.mit = {"updated": "2025-07-10",
                    "years": {"2014": planted(1, 1, 0), "2016": planted(150, 30, 60, ["02"], farmland=60, no_total=["05"]),
                              "2017": planted(50, 10, 20)}}

    def test_ratios_over_the_overlap(self):
        a = fire.aftermath(self.effis, self.mit)
        self.assertEqual((a["years"], a["burnt_ha"], a["replanted_ha"], a["farmland_ha"]), ([2016, 2017], 2000, 120, 60))
        self.assertEqual((a["per_season_burnt"], a["per_year_replanted"], a["share_replanted"], a["share_productive"]),
                         (1000, 60, 0.06, 0.667))
        self.assertEqual([(r["unreported"], r["no_total"]) for r in a["by_year"]], [(["02"], ["05"]), ([], [])])
        self.assertEqual(a["planting_updated"], "2025-07-10")
        # The popup rounds the share to "one in n" (6 %: one in 17); the Civilopedia line keeps the figures.
        self.assertIn("for every 17 hectares that burn, roughly one is replanted", a["texts"]["event"]["en"])
        self.assertIn("por cada 17 hectáreas que arden se repuebla más o menos una", a["texts"]["event"]["es"])
        self.assertIn("EFFIS mapped about 1,000 ha burnt a season", a["texts"]["pedia"]["en"])
        self.assertIn("about 60 ha of protective or productive planting a year, 67% of it for timber",
                      a["texts"]["pedia"]["en"])
        self.assertIn("el EFFIS cartografió unas 1000 ha quemadas", a["texts"]["pedia"]["es"])

    def test_numbers_in_the_texts_carry_each_languages_separators(self):
        big = {**self.effis, "fires": [{"year": 2016, "area_ha": 104_896.0}, {"year": 2017, "area_ha": 104_896.0}]}
        mit = {**self.mit, "years": {"2016": planted(None, 4_000, 8_826), "2017": planted(None, 4_000, 8_826)}}
        event = fire.aftermath(big, mit)["texts"]["pedia"]
        self.assertIn("104,896 ha", event["en"])
        self.assertIn("12,826 ha", event["en"])
        self.assertIn("104.896 ha", event["es"])
        self.assertIn("12.826 ha", event["es"])

    def test_the_ai_weights_reproduce_the_shares(self):
        a = fire.aftermath(self.effis, self.mit)
        w = a["ai_weights"]
        self.assertEqual(min(w.values()), 0)
        weight = {k: 1 + pct / 100 for k, pct in w.items()}  # Unciv: weight × (1 + pct / 100)
        for k, p in {"natural": 0.94, "productive": 0.06 * 2 / 3, "protective": 0.06 / 3}.items():
            self.assertAlmostEqual(weight[k] / sum(weight.values()), p, delta=0.005)

    def test_no_overlap_fails(self):
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            fire.aftermath({"years": [2023, 2025], "fires": []}, self.mit)

    def test_check(self):
        a = fire.aftermath(self.effis, self.mit)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fire.check(tmp), [])
            path = Path(tmp) / "unciv.json"
            season = {"classes": [{"class": "Land", "tiles": 10, "weight": 10_000}], "unit": fire.UNIT, "great_fires": 3,
                      "threshold_ha": 500, "fires_per_season": 1.0, "on_spanish_tiles": 2.9}
            path.write_text(json.dumps({"summary": {"fire_season": season, "fire_aftermath": a}}))
            levels = [level for level, _ in fire.check(tmp)]
            self.assertEqual(levels, ["PASS", "PASS", "NOTE", "NOTE"])
            self.assertIn("without a planting figure: 2016 02", fire.check(tmp)[2][1])
            self.assertIn("with parts but no total: 2016 05", fire.check(tmp)[3][1])
            path.write_text(json.dumps({"summary": {"fire_season": season,
                                                    "fire_aftermath": {**a, "ai_weights": {**a["ai_weights"], "natural": 0}}}}))
            self.assertEqual(fire.check(tmp)[1][0], "FAIL")
            path.write_text(json.dumps({"summary": {"fire_season": season}}))
            self.assertEqual(fire.check(tmp)[1][0], "FAIL")

    def test_events(self):
        a = fire.aftermath(self.effis, self.mit)
        after, forest = fire.aftermath_events_json(a)
        plantings = [c for c in after["choices"] if c["text"] != a["texts"]["natural"]["en"]]
        self.assertEqual(len(plantings), 2 * len(fire.REPLANT_COSTS))
        for c in plantings:  # one planting pending at a time; the forest is due REPLANT_TURNS later
            self.assertIn(ev.only_available(ev.equal(fire.REPLANT_DUE, 0)), c["uniques"])
            self.assertIn(ev.due_in(fire.REPLANT_DUE, fire.REPLANT_TURNS), c["uniques"])
            gold = int(re.match(r"Gain \[-(\d+)\]", c["uniques"][0]).group(1))
            kind = "productive" if c["text"] == a["texts"]["productive"]["en"] else "protective"
            self.assertEqual(c["civilopediaText"], [{"text": copy.pay_text(gold)["en"]},
                                                    {"text": a["texts"][f"{kind}_effect"]["en"]}])
        self.assertIn(f"In {fire.REPLANT_TURNS} turns the forest will have grown", a["texts"]["productive_effect"]["en"])
        natural = after["choices"][-1]
        self.assertEqual(natural["text"], "Let the land recover on its own")
        self.assertFalse([u for u in natural["uniques"] if u.startswith("Only available")])
        self.assertEqual(forest["uniques"], [ev.FIRST_CHOICE])
        cut, enjoy = forest["choices"][0], forest["choices"][-1]
        timber = fire.TIMBER_RETURN * fire.REPLANT_COSTS[0][2]
        self.assertIn(f"Gain [{timber}] [Gold] <(modified by game speed)> <hidden from users>", cut["uniques"])
        self.assertEqual(cut["civilopediaText"], [{"text": copy.gain_text(timber)["en"]}])
        self.assertIn(f"[+{fire.PROTECTIVE_HAPPINESS} Happiness] [in all cities] <for [{fire.FOREST_TURNS}] turns> "
                      "<hidden from users>", enjoy["uniques"])
        self.assertEqual(enjoy["civilopediaText"],
                         [{"text": f"+{fire.PROTECTIVE_HAPPINESS} happiness in all your cities for {fire.FOREST_TURNS} turns."}])
        self.assertEqual(fire.REPLANT_COSTS, tuple((s, e, g // 2) for s, e, g in fire.COSTS))


def chain_fixture() -> dict:
    regional = {"fiestas": [{"community": "andalucia", "municipalities": ["1", "2"], "state_same": "X (2019)"},
                            {"community": "andalucia", "municipalities": ["2"], "state_same": None},
                            {"community": "galicia", "municipalities": ["3"], "state_same": None},
                            {"community": "galicia", "municipalities": ["3"], "state_same": None}],
                "none": {"euskadi": "Euskadi: no", "ceuta": "Ceuta: no"}}
    state = {"fiestas": [{"category": "nacional"}] * 3 + [{"category": "internacional"}],
             "promotions": [{"name": "A", "national_year": 2001, "international_year": 2026},
                            {"name": "B", "national_year": 2020, "international_year": 2026}]}
    return fiestas.chain(state, regional, {"municipalities": [{}] * 30})


class FiestaChainTest(unittest.TestCase):
    """spain_unciv_fiestas.chain and its Global lines, from fixture lists."""

    def test_counts_and_ratios(self):
        c = chain_fixture()
        self.assertEqual((c["regional"], c["communities"], c["regional_with_state"], c["municipalities_with_regional"]),
                         (4, 2, 1, 3))
        self.assertEqual((c["national"], c["international"], c["state"], c["q"]), (3, 1, 4, 0.1))
        self.assertEqual(c["success_pct"], {"national": 25, "international": 25})
        self.assertEqual(c["promotions"], {"n": 2, "min_years": 6, "max_years": 25})
        self.assertEqual(c["without"], ["euskadi", "ceuta"])
        # The popups round the shares (3 of 30 municipalities, 1 of 4 regional fiestas, 1 of 4 State ones); the
        # communities without declarations and the counts go to the Civilopedia line.
        self.assertIn("tiene una así más o menos uno de cada diez municipios", c["texts"]["entry"]["es"])
        self.assertIn("In Spain, roughly one in ten municipalities has one", c["texts"]["entry"]["en"])
        self.assertIn("only roughly one in four holds the national declaration", c["texts"]["national"]["en"])
        self.assertIn("roughly one in four holds the international one", c["texts"]["international"]["en"])
        self.assertIn("País Vasco y Ceuta no han declarado ninguna", c["texts"]["pedia"]["es"])
        self.assertIn("Basque Country and Ceuta have declared none", c["texts"]["pedia"]["en"])
        self.assertEqual([c["texts"][f"culture_{r}"]["en"] for r in (1, 2, 3)],
                         ["From now on your capital gets +1 culture every turn.",
                          "Your capital gets +1 more culture every turn: +2 in all.",
                          "Your capital gets +2 more culture every turn: +4 in all."])
        self.assertIn("grants it with a 25% chance", c["texts"]["national_effect"]["en"])

    def test_the_price_rises_with_the_rung(self):
        c = chain_fixture()
        # E367: 30, 75 and 200 in the first era span, each row growing from span to span as the regional one does.
        self.assertEqual([[g for _, _, g in fiestas.costs(rung)] for rung in (1, 2, 3)],
                         [[30, 75, 200], [75, 188, 500], [200, 500, 1333]])
        regional = fiestas.GOLD[0]
        for row in fiestas.GOLD:
            self.assertEqual(list(row), [round(row[0] * g / regional[0]) for g in regional])
        self.assertEqual([[(s, e) for s, e, _ in fiestas.costs(rung)] for rung in (1, 2, 3)], [list(fiestas.SPANS)] * 3)
        for rung in (1, 2):  # dearer than the rung below in every era
            self.assertTrue(all(lo < hi for lo, hi in zip(fiestas.GOLD[rung - 1], fiestas.GOLD[rung])))
        events = {e["name"]: e for e in fiestas.events_json(c)}
        for name, rung in ((fiestas.ENTRY, 1), (fiestas.NATIONAL, 2), (fiestas.INTERNATIONAL, 3)):
            paid = [u for ch in events[name]["choices"] for u in ch["uniques"] if u.startswith("Gain [-")]
            self.assertEqual(paid, [f"Gain [-{g}] [Gold] <(modified by game speed)> <hidden from users>"
                                    for _, _, g in fiestas.costs(rung)])
        for lang, words in (("es", "30 la autonómica, 75 la nacional y 200 la internacional"),
                            ("en", "30 for the regional one, 75 for the national one and 200 for the international")):
            self.assertIn(words, c["texts"]["pedia"][lang])
        self.assertEqual(c["texts"]["pay_75"]["es"],
                         "Pagas 75 de oro, una sola vez (a velocidad Normal; más en las partidas lentas y menos en las "
                         "rápidas).")
        self.assertEqual({k for k in c["texts"] if k.startswith("pay_")},
                         {f"pay_{g}" for row in fiestas.GOLD for g in row})
        lines = [[p["text"] for p in ch["civilopediaText"]] for ch in events[fiestas.NATIONAL]["choices"]]
        self.assertEqual(lines[:-1], [[copy.pay_text(g)["en"], c["texts"]["national_effect"]["en"]]
                                      for _, _, g in fiestas.costs(2)])
        self.assertEqual(lines[-1], [c["texts"]["wait_effect"]["en"]])

    def test_an_unknown_community_without_fiestas_fails(self):
        regional = {"fiestas": [{"community": "x", "municipalities": ["1"], "state_same": None}], "none": {"atlantis": ""}}
        state = {"fiestas": [{"category": "nacional"}, {"category": "internacional"}],
                 "promotions": [{"name": "A", "national_year": 1, "international_year": 2}]}
        with self.assertRaisesRegex(RuntimeError, "NONE_CODES"):
            fiestas.chain(state, regional, {"municipalities": [{}]})

    def test_entry_bands_are_the_formula_and_the_last_is_open(self):
        c = chain_fixture()
        lines = [u for u in fiestas.global_uniques_json(c) if u.startswith(f"Triggers a [{fiestas.ENTRY}]")]
        band = re.compile(r"<with \[(\d+)\]% chance> <when number of \[Cities\] "
                          r"(?:is between \[(\d+)\] and \[(\d+)\]|is more than \[(\d+)\])>")
        covered = {}
        for line in lines:
            p, lo, hi, above = band.search(line).groups()
            self.assertIn(ev.equal(fiestas.RUNG, 0), line)
            self.assertIn(f"<every [{fiestas.CHECK_TURNS}] turns> <for [Major] Civilizations>", line)
            for cities in range(int(lo) if lo else int(above) + 1, (int(hi) if hi else int(above) + 5) + 1):
                covered[cities] = int(p)
        self.assertIsNotNone(band.search(lines[-1]).group(4))  # the last band holds for any larger empire
        self.assertEqual(int(band.search(lines[-1]).group(1)), 100)
        for cities, p in covered.items():
            self.assertEqual(p, round(100 * (1 - (1 - 3 / 30) ** cities)), cities)
        self.assertEqual(min(covered), 1)  # no city, no fiesta
        self.assertEqual(sorted(covered), list(range(1, max(covered) + 1)))  # contiguous

    def test_the_built_numbers(self):
        c = play.load(countries.COUNTRIES["es"])["summary"]["fiesta_chain"]
        self.assertEqual(c["success_pct"]["national"], round(100 * c["regional_with_state"] / c["regional"]))
        self.assertEqual(c["success_pct"]["international"], round(100 * c["international"] / c["state"]))
        q = c["municipalities_with_regional"] / c["municipalities"]
        by_cities = {lo: p for p, lo, _ in fiestas.bands(c)}
        for n in (1, 2, 3, 4, 10):
            self.assertEqual(by_cities[n], round(100 * (1 - (1 - q) ** n)), n)
        self.assertIn("euskadi", c["without"])

    def test_check(self):
        c = chain_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fiestas.check(tmp), [])
            path = Path(tmp) / "unciv.json"
            path.write_text(json.dumps({"summary": {"fiesta_chain": c}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "PASS")
            path.write_text(json.dumps({"summary": {"fiesta_chain": {**c, "success_pct": {"national": 10, "international": 25}}}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "FAIL")
            path.write_text(json.dumps({"summary": {}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "FAIL")


SET = re.compile(r"^Set \[([^\]]+)\] to \[")
NAMED = re.compile(r"<when number of \[([^\[\]]+)\] is|\[\[([^\[\]]+)\] [-+] \d+\]")
TRIGGER = re.compile(r"Triggers a \[([^\]]+)\] event")


class EventGraphTest(unittest.TestCase):
    """The events of the built mod hang together: every trigger names an event, every state is a hidden stockpile, and
    no chain can stall."""

    @classmethod
    def setUpClass(cls):
        cls.summary = play.load(countries.COUNTRIES["es"])["summary"]
        cls.events = {e["name"]: e for e in play.events_json(cls.summary)}
        cls.globals = play.global_uniques_json(cls.summary)["uniques"]
        cls.resources = {r["name"]: r for r in play.tile_resources_json()}
        cls.stockpiles = {r["name"] for f in play.EVENT_FEATURES for r in f.resources()}
        cls.choice_lines = [u for e in cls.events.values() for c in e["choices"] for u in c["uniques"]]

    def test_every_trigger_names_an_event(self):
        for line in self.globals + self.choice_lines:
            for name in TRIGGER.findall(line):
                self.assertIn(name, self.events, line)
        triggered = {n for line in self.globals for n in TRIGGER.findall(line)}
        self.assertEqual(triggered, set(self.events))  # and every event has a way in

    def test_every_state_is_a_declared_hidden_stockpile(self):
        self.assertEqual(len(self.stockpiles), 11)  # the fire's 3, the fiestas' 3, the drought's 5
        used = set()
        for line in self.globals + self.choice_lines:
            if m := SET.match(line):
                used.add(m.group(1))
                self.assertTrue(line.endswith("<hidden from users>"), line)
            for a, b in NAMED.findall(line):
                if (a or b) not in ("turns", "Cities"):
                    used.add(a or b)
                    self.assertTrue(line.endswith("<hidden from users>"), line)  # no state name on screen
        self.assertEqual(used, self.stockpiles)
        for name in self.stockpiles:
            self.assertEqual(set(self.resources[name]["uniques"]), set(ev.STOCKPILE_UNIQUES), name)
            self.assertEqual(self.resources[name]["terrainsCanBeFoundOn"], [])

    def test_due_events_always_offer_a_choice_and_every_choice_clears_the_due(self):
        due = [line for line in self.globals if "is more than [0]>" in line and "[turns] is more than [[" in line]
        self.assertEqual(len(due), 4)  # the aftermath, the forest, the ruling and the drought
        for line in due:
            self.assertIn("<for [Major] Civilizations>", line)
            self.assertTrue(line.endswith("<hidden from users>"))
            (event,) = TRIGGER.findall(line)
            stock = re.search(r"<when number of \[([^\]]+)\] is more than \[0\]>", line).group(1)
            self.assertIn(f"<when number of [turns] is more than [[{stock}] - 1]>", line)
            choices = self.events[event]["choices"]
            self.assertTrue(any(not any(u.startswith("Only available") for u in c["uniques"]) for c in choices), event)
            for c in choices:
                self.assertIn(ev.set_line(stock, 0), c["uniques"], (event, c["text"]))

    def test_the_ruling_offers_its_first_choice_with_the_chances_first(self):
        ruling = self.events[fiestas.RULING]
        self.assertEqual(ruling["uniques"], [ev.FIRST_CHOICE])
        chances = [bool(re.search(r"<with \[\d+\]% chance>", " ".join(c["uniques"]))) for c in ruling["choices"]]
        self.assertEqual(chances, [True, True, False])
        pct = self.summary["fiesta_chain"]["success_pct"]
        self.assertIn(f"<with [{pct['national']}]% chance>", ruling["choices"][0]["uniques"][0])
        self.assertIn(f"<with [{pct['international']}]% chance>", ruling["choices"][1]["uniques"][0])

    def test_culture_follows_the_rung(self):
        culture = [line for line in self.globals if "Culture] [in capital]" in line]
        total = {rung: sum(int(re.match(r"\[\+(\d+) Culture\]", line).group(1)) for line in culture
                           if rung > int(re.search(r"is more than \[(\d+)\]", line).group(1)))
                 for rung in range(4)}
        self.assertEqual(total, {0: 0, 1: 1, 2: 2, 3: 4})

    def test_the_fire_lines_are_mains_plus_the_aftermath(self):
        (event,) = fire.events_json(fire_summary())
        for choice in event["choices"]:
            self.assertEqual(choice["uniques"][-1], ev.due_in(fire.AFTERMATH_DUE, 1))

    def test_every_text_has_its_spanish_once_without_brackets_or_years(self):
        spanish = play.translations(self.summary, "es")
        texts = [t for f in play.EVENT_FEATURES for k in f.TEXT_KEYS for t in self.summary[k]["texts"].values()]
        english = {e["text"] for e in self.events.values()} | {c["text"] for e in self.events.values() for c in e["choices"]}
        english |= {p["text"] for e in self.events.values() for c in e["choices"] for p in c.get("civilopediaText", [])}
        english |= {p["text"] for p in play.global_uniques_json(self.summary)["civilopediaText"]}
        self.assertLessEqual(english, set(spanish))
        for t in texts:
            self.assertEqual(spanish[t["en"]], t["es"])
            for s in (t["en"], t["es"]):
                self.assertIsNone(re.search(r"[\[\]{}]", s), s)
                self.assertIsNone(re.search(r"\b(1[89]|20)\d\d\b", s), s)  # Unciv would write a year as 2.016
        keys = [line.split(" = ", 1)[0] for line in unciv.properties(spanish).splitlines()]
        for t in texts:
            self.assertEqual(keys.count(t["en"]), 1, t["en"])


class PageAndReadmeTest(unittest.TestCase):
    """jugar.html, play.html and the mod's README carry the chains, their data and their conventions."""

    @classmethod
    def setUpClass(cls):
        cls.es = countries.COUNTRIES["es"]
        cls.summary = play.load(cls.es)["summary"]
        cls.pages = {lang: play.page_html(cls.es, cls.summary, lang) for lang in play.PAGES}
        cls.readme = play.readme(cls.es, cls.summary)

    def test_both_languages_have_the_sections_and_the_numbers(self):
        a, c = self.summary["fire_aftermath"], self.summary["fiesta_chain"]
        words = {"es": ("Después del incendio", "<h2>La escalera de las fiestas</h2>", "Orden ICT/851/2019",
                        "artículo 12", "comparación de totales", "Convención:", "734.275", "76.918", "61,6 %", "1162",
                        "8132", "10 %", "35 %", "Illes Balears, País Vasco, Ceuta y Melilla", "el EFFIS cartografió",
                        "unas 30 ha o más", "no tiene una repoblación pendiente", "no es una tasa anual",
                        "fecha de actualización 2025-07-10", "2020, Canarias", "2018, Canarias"),
                 "en": ("After the fire", "<h2>The fiestas ladder</h2>", "Orden ICT/851/2019", "article 12",
                        "compares totals", "Convention:", "734,275", "76,918", "61.6%", "1,162", "8,132", "10%", "35%",
                        "Balearic Islands, Basque Country, Ceuta and Melilla", "EFFIS mapped", "about 30 ha or more",
                        "has no planting pending", "not a yearly rate", "updated 2025-07-10", "2020, Canary Islands",
                        "2018, Canary Islands")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())  # the template wraps its lines anywhere
            for needle in (*words[lang], play.FIESTA_SHOT[lang][0], f"{c['promotions']['min_years']} ",
                           f"{a['years'][0]}"):
                self.assertIn(needle, page, (lang, needle))
            self.assertNotIn("weight", page.split("After the fire")[-1] if lang == "en" else "")
            self.assertNotIn("Sucesos encadenados:", page)
        for needle in ("### Después del incendio", "### After the fire", "### La escalera de las fiestas",
                       "### The fiestas ladder", "| 2022 | 315.705 | 10.002 |", "| 2022 | 315,705 | 10,002 |",
                       "2022, Andalucía e Illes Balears", "2022, Andalusia and Balearic Islands",
                       "2016, Aragón, Illes Balears, Castilla-La Mancha, Comunitat Valenciana y Región de Murcia"):
            self.assertIn(needle, self.readme)
        self.assertNotIn("$", self.readme)

    def test_the_2020_note_matches_the_sheet(self):
        """The page's 2020 sentence: the TOTAL row adds Asturias's estimate to the protective and productive planting,
        and Canarias's parts to the total."""
        (y2020,) = [r for r in self.summary["fire_aftermath"]["by_year"] if r["year"] == 2020]
        off = y2020["rows_minus_total"]
        asturias = -(off["protective_ha"] + off["productive_ha"])
        canarias = -off["total_ha"] - asturias
        self.assertEqual((round(asturias, 2), round(canarias, 2)), (506.80, 175.74))
        self.assertEqual((y2020["unreported"], y2020["no_total"]), (["03"], ["05"]))
        self.assertIn("506,80 ha", self.pages["es"])
        self.assertIn("175,74 ha", self.pages["es"])
        self.assertIn("506.80 ha", self.pages["en"])
        self.assertIn("175.74 ha", self.pages["en"])

    def test_the_licence_credits_the_new_sources(self):
        for name in ("Estadística anual de proyectos y actuaciones forestales", "Secretaría", "autonomous communities",
                     "INPRO"):
            self.assertIn(name, play.LICENSE)

    def test_the_rogation_on_the_page_and_the_readme(self):
        r = self.summary["drought"]["rogation"]
        top = r["top"][0]
        words = {"es": ("Sacar el santo en rogativa", "33 %", "pagas cultura, 10 antes de la Edad Media",
                        f"{r['places']} lugares, de {r['first_year']} a {r['last_year']}", "2824 registros",
                        "no si llovió después", f"<td>{top['place']}</td><td>{top['province']}</td>",
                        "10.1038/s41597-021-00952-5", "<details>", "el CSIC y otros centros",
                        "las rogativas, de INPRO (Domínguez-Castro y otros, 2021, CC0)"),
                 "en": ("Carry the saint out to pray for rain", "33%", "you pay culture, 10 before the Medieval era",
                        f"{r['places']} places, from {r['first_year']} to {r['last_year']}", "2,824 records",
                        "not whether it rained after them", f"<td>{top['place']}</td><td>{top['province']}</td>",
                        "10.1038/s41597-021-00952-5", "<details>", "the CSIC and other centres",
                        "the rogations from INPRO (Domínguez-Castro and others, 2021, CC0)")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())
            for needle in words[lang]:
                self.assertIn(needle, page, (lang, needle))
        readme = " ".join(self.readme.split())
        for needle in ("sacar el santo en rogativa", "carrying the saint out to pray for rain", "2824 registros",
                       "2,824 records", "| Lugar | Provincia | Registros |", "| Place | Province | Records |",
                       f"| {top['place']} | {top['province']} | {top['records']} |",
                       "Domínguez-Castro y otros, de la Universidad de Zaragoza, el CSIC y otros centros",
                       "Domínguez-Castro and others, of the University of Zaragoza, the CSIC and other centres",
                       "INPRO dice cuándo se hicieron las rogativas", "INPRO records when the rogations were held"):
            self.assertIn(needle, readme)

    def test_the_droughts_ai_odds_on_the_page(self):
        """The AI's odds at a drought warning come from its weights (A228, E528): no "2 in 3" for the dam once the
        rogation is on offer, and the page says the drought then finds it prepared less often."""
        rows = {"es": ("<td>Embalse</td><td class=n>67 %</td><td class=n>—</td><td class=n>—</td>"
                       "<td class=n>33 %</td><td class=n>67 %</td>",
                       "<td>Embalse y rogativa</td><td class=n>50 %</td><td class=n>—</td><td class=n>25 %</td>"
                       "<td class=n>25 %</td><td class=n>58 %</td>",
                       "<td>Embalse, desaladora y rogativa</td><td class=n>33 %</td><td class=n>33 %</td>"
                       "<td class=n>17 %</td><td class=n>17 %</td><td class=n>72 %</td>",
                       "preparada un 58 % de las veces en vez de un 67 %", "pesan un 100 % más"),
                "en": ("<td>Dam and rogation</td><td class=n>50%</td><td class=n>—</td><td class=n>25%</td>"
                       "<td class=n>25%</td><td class=n>58%</td>",
                       "<td>Dam and desalination plant</td><td class=n>40%</td><td class=n>40%</td>"
                       "<td class=n>—</td><td class=n>20%</td><td class=n>80%</td>",
                       "prepared 58% of the time instead of 67%", "weigh 100% more")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())
            for needle in rows[lang]:
                self.assertIn(needle, page, (lang, needle))
            # The dam's old 2 in 3, false with the rogation (the raids keep a sentence of their own that starts the same).
            self.assertNotIn("no llega otro aviso. Si puede pagar, la IA paga", page)
            self.assertNotIn("no other warning comes. When it can pay, the AI pays", page)
        self.assertNotIn("drought_ai", self.readme)

    def test_no_percentage_wraps_on_the_spanish_page(self):
        """A no-break space joins every Spanish number to its % (on a phone «35,9 %» split across two lines)."""
        page = self.pages["es"]
        self.assertNotRegex(page, r"\d[ \n]+%")
        self.assertIn(f"un 35,9{play.NBSP_PCT} de sus años", " ".join(page.replace(play.NBSP_PCT, "<nbsp>").split())
                      .replace("<nbsp>", play.NBSP_PCT))


class RepoblacionesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def read(self, sheets: dict) -> dict:
        return R.years(book(self.tmp / "t.xlsx", sheets))

    def test_columns_by_header_text_and_no_figure_as_none(self):
        rows = [["Andalucía", "…", "…", "0", "…", "…", "…"], ["Galicia", "10", "90.5", "100.5", None, "100.5", "s.d."],
                ["Aragón", None, None, None, None, None, None]]
        out = self.read({"INFORMACIÓN": [["notes"]],
                         "2019": sheet("2019", HEAD, rows, ["10", "90.5", "100.5", None, "100.5", None])})
        self.assertEqual(list(out), ["2019"])
        y = out["2019"]
        self.assertEqual((y["protective_ha"], y["productive_ha"], y["farmland_ha"], y["total_ha"], y["replacement_ha"]),
                         (10.0, 90.5, None, 100.5, None))
        self.assertEqual((y["unreported"], y["no_total"]), (["01", "02"], []))  # no figure at all; never filled in
        self.assertEqual([R.code(n) for n in ("Castilla La Mancha", "Castilla - La Mancha", "Castilla-La Mancha")],
                         ["08"] * 3)
        with self.assertRaisesRegex(RuntimeError, "unknown community"):
            R.code("Atlántida")
        self.assertEqual(R.value("…"), None)
        self.assertEqual(R.value("s.d."), None)

    def test_parts_without_a_total_are_not_unreported(self):
        # Canarias 2020: protective and farmland figures, its total "s.d.": MITECO counts the parts in the TOTAL.
        rows = [["Principado de Asturias", None, None, None, None, "s.d.", None],
                ["Canarias", "158.22", None, "158.22", "17.52", "s.d.", "17"],
                ["Aragón", "53.4", None, "53.4", None, "53.4", None]]
        y = self.read({"2020": sheet("2020", HEAD, rows, ["211.62", None, "211.62", "17.52", "229.14", "17"])})["2020"]
        self.assertEqual((y["unreported"], y["no_total"]), (["03"], ["05"]))  # by INE code, not row order

    def test_the_vintage_keeps_the_update_date(self):
        self.assertEqual(R.updated({"last_modified": "Thu, 10 Jul 2025 11:48:30 GMT"}), "2025-07-10")
        with self.assertRaisesRegex(RuntimeError, "update date"):
            R.updated({})

    def test_2005_layout_has_no_farmland_column(self):
        rows = [["Galicia", "5", "5", "10", "2", "3", "13"]]
        y = self.read({"2005": sheet("2005", HEAD_2005, rows, ["5", "5", "10", "2", "3", "13"])})["2005"]
        self.assertEqual((y["total_ha"], y["replacement_ha"], y["farmland_ha"]), (13.0, 2.0, None))

    def test_sheets_are_read_by_name_not_order(self):
        rows = lambda v: [["Galicia", v, None, v, None, v, None]]
        out = self.read({"2017": sheet("2017", HEAD, rows("7"), ["7", None, "7", None, "7", None]),
                         "2016": sheet("2016", HEAD, rows("6"), ["6", None, "6", None, "6", None])})
        self.assertEqual(list(out), ["2016", "2017"])
        self.assertEqual((out["2016"]["total_ha"], out["2017"]["total_ha"]), (6.0, 7.0))

    def test_a_total_that_does_not_add_up_fails_unless_explained(self):
        rows = [["Galicia", "10", None, "10", None, "10", None], ["Aragón", "5", None, "5", None, "5", None]]
        bad = {"2019": sheet("2019", HEAD, rows, ["12", None, "12", None, "12", None])}
        with self.assertRaisesRegex(RuntimeError, "minus TOTAL"):
            self.read(bad)
        within = {"2019": sheet("2019", HEAD, rows, ["15.5", None, "15.5", None, "15.5", None])}
        self.assertEqual(self.read(within)["2019"]["total_ha"], 15.5)  # 1 ha of rounding is fine
        with mock.patch.dict(R.EXPLAINED, {"2019": "a note"}):
            y = self.read(bad)["2019"]
            self.assertEqual(y["rows_minus_total"], {"protective_ha": 3.0, "total_ha": 3.0})
            with self.assertRaisesRegex(RuntimeError, "adds up"):  # a stale explanation fails too
                self.read(within)

    def test_notes_and_missing_rows(self):
        rows = [["Galicia", "10", None, "10", None, "10", None]]
        y = self.read({"2018": sheet("2018", HEAD, rows, ["10", None, "10", None, "10", None], ["Nota: estimación"])})
        self.assertEqual(y["2018"]["notes"], ["Nota: estimación"])
        with self.assertRaisesRegex(RuntimeError, "no TOTAL"):
            self.read({"2018": [HEAD, *rows]})
        with self.assertRaisesRegex(RuntimeError, "no header"):
            self.read({"2018": [["x"], *rows]})


class FiestaPromotionsTest(unittest.TestCase):
    def test_only_pairs_with_two_different_years(self):
        row = lambda cat, name, same="": {"category": cat, "name": name, "municipalities": "", "same_as": same}
        table = [row("internacional", "Semana Santa de A (2026)"), row("nacional", "Semana Santa de A (2001)", "Semana Santa de A (2026)"),
                 row("internacional", "La Magdalena (2010)"), row("nacional", "La Magdalena de C (2010)", "La Magdalena (2010)"),
                 row("internacional", "B, Alicante (1984)"), row("nacional", "Fiesta de", "B, Alicante (1984)"),
                 row("nacional", "Otra (1990)")]
        self.assertEqual(fiestas_source.promotions(table),
                         [{"name": "Semana Santa de A", "national_year": 2001, "international_year": 2026}])


if __name__ == "__main__":
    unittest.main()
