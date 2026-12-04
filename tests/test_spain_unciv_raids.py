"""Raiders on the coast and the coastal watchtower of the Unciv mod (pipeline/build/spain_unciv_raids.py), as unit
rules and as built into unciv.json and the mod's files; and the shared band helpers it uses with the fire season, the
fiestas ladder and the drought (pipeline/build/unciv_events.py), which must leave their lines as they were."""

import io
from fractions import Fraction
import json
import re
import unittest
import zipfile

from pipeline import countries, play
from pipeline.build import game_copy as copy
from pipeline.build import spain_unciv_drought as drought
from pipeline.build import spain_unciv_fiestas as fiestas
from pipeline.build import spain_unciv_fire as fire
from pipeline.build import spain_unciv_raids as R
from pipeline.build import spain_unciv_silos as silos
from pipeline.build import spain_unciv_wonders as wonders
from pipeline.build import unciv
from pipeline.build import unciv_events as ev
from pipeline.core.lang import pick
from tests.test_unciv import SCHEMAS, built, schema_errors

ES = countries.COUNTRIES["es"]


class BandsTest(unittest.TestCase):
    def test_bands_rise_and_cover_every_count(self):
        for m in (1, 10, 74, 300):
            bands = R.bands(m)
            self.assertEqual(bands[0][1], 1)  # one Coastal tile already has a chance
            self.assertIsNone(bands[-1][2])  # the last band holds for every larger count
            self.assertEqual([p for p, _, _ in bands], sorted({p for p, _, _ in bands}))  # rising, one band per %
            for (_, _, hi), (_, lo, _) in zip(bands, bands[1:]):
                self.assertEqual(lo, hi + 1)  # no gap and no overlap
            self.assertEqual(bands[-1][0], R.chance(m, m))
            self.assertEqual(R.chance(m, m), round(100 * (1 - (1 - R.RAIDS_PER_TURN) ** R.CHECK_TURNS)))

    def test_more_tiles_than_the_shore_count_as_the_whole_shore(self):
        self.assertEqual(R.chance(500, 74), R.chance(74, 74))
        self.assertEqual(R.chance(0, 74), 0)

    def test_triggers_carry_the_tag_the_window_and_the_coastal_city(self):
        lines = R.triggers({"coastal_tiles_med": 74})
        self.assertEqual(len(lines), len(R.bands(74)))
        for line in lines:
            self.assertTrue(line.startswith(f"Triggers a [{R.EVENT}] event <upon turn start> <every [{R.CHECK_TURNS}] turns> "
                                            f"<for [{R.NATION_TAG}] Civilizations> <with ["), line)
            for part in ("<starting from the [Medieval era]>", "<before the [Industrial era]>",
                         "<when number of [[Coastal] Cities] is more than [0]>", "[Owned [Coastal] Tiles]"):
                self.assertIn(part, line)
            self.assertTrue(line.endswith(ev.HIDDEN))


class SharedHelpersTest(unittest.TestCase):
    """The helpers the raid shares with the fire season, the fiestas and the drought leave their lines as the f-strings
    they replaced wrote them (DECISIONS A234)."""

    def test_fire(self):
        summary = {"classes": [{"class": "Mountain", "weight": 230}, {"class": "Hill", "weight": 200},
                               {"class": "Land", "weight": 67}], "texts": {"pedia": {"en": "x"}}}
        expr = fire.expression(fire.weights(summary))
        old = [f"Triggers a [{fire.EVENT}] event <upon turn start> <every [{fire.CHECK_TURNS}] turns> {ev.MAJOR} "
               f"<with [{p}]% chance> {ev.band_condition(expr, lo, hi)} {ev.HIDDEN}" for p, lo, hi in fire.bands()]
        self.assertEqual(fire.global_uniques_json(summary)["uniques"], old)
        old_chance = lambda x: round(100 * (1 - (1 - min(x, fire.UNIT) / fire.UNIT) ** fire.CHECK_TURNS))
        self.assertTrue(all(fire.chance(x) == old_chance(x) for x in range(0, fire.UNIT + 1, 97)))

    def test_fiestas_and_drought(self):
        summary = built()["summary"]
        c = summary["fiesta_chain"]
        every = f"<upon turn start> <every [{fiestas.CHECK_TURNS}] turns> {ev.MAJOR}"
        old = [f"Triggers a [{fiestas.ENTRY}] event {every} <with [{p}]% chance> {ev.band_condition('Cities', lo, hi)} "
               f"{ev.equal(fiestas.RUNG, 0)} {ev.HIDDEN}" for p, lo, hi in fiestas.bands(c)]
        self.assertEqual(fiestas.global_uniques_json(c)[:len(old)], old)
        expr = drought.expression(drought.weights(summary["drought"]))
        old = [f"Triggers a [{drought.WARNING}] event <upon turn start> {ev.MAJOR} <with [{p}]% chance> "
               f"{ev.band_condition(expr, lo, hi)} {drought.lock_conditions()} {ev.HIDDEN}" for p, lo, hi in drought.bands()]
        self.assertEqual(drought.global_uniques(summary)[:len(old)], old)

    def test_the_ransom_and_the_ai_share_are_the_brigades(self):
        self.assertEqual(R.RANSOM_COSTS, ((R.MEDIEVAL, R.INDUSTRIAL, 150),))
        self.assertIn(R.RANSOM_COSTS[0], fire.COSTS)
        self.assertEqual(R.AI_PAY_WEIGHT_PCT, fire.AI_PAY_WEIGHT_PCT)
        self.assertEqual(ev.ai_share(100), Fraction(2, 3))
        self.assertEqual(ev.ai_share(0), Fraction(1, 2))

    def test_costs_by_era_covers_the_window(self):
        self.assertEqual(ev.costs_by_era(R.RANSOM_COSTS, R.MEDIEVAL, R.INDUSTRIAL),
                         {"Medieval era": 150, "Renaissance era": 150})
        with self.assertRaises(ValueError):
            ev.costs_by_era(R.RANSOM_COSTS)  # no price before the Middle Ages or from the Industrial era
        self.assertEqual(ev.costs_by_era(fire.COSTS), ev.costs_by_era(fire.COSTS, None, None))  # as before


CONDITION = re.compile(r"<when number of \[(Owned \[Coastal watchtower\] Tiles)\] is (more|less) than "
                       r"\[(\[\[Coastal\] Cities\] - 1|\[Coastal\] Cities)\]>")
GOLD = re.compile(r"<when above \[(\d+)\] \[Gold\]>")


def offered(choice: dict, towers: int, cities: int, gold: int) -> bool:
    """A tiny evaluator of the choice's Only available lines for these counts (the raid's own conditions only)."""
    for u in choice["uniques"]:
        if not u.startswith("Only available"):
            continue
        for _, side, right in CONDITION.findall(u):
            bound = cities - 1 if right.endswith("- 1") else cities
            if not (towers > bound if side == "more" else towers < bound):
                return False
        for g in GOLD.findall(u):
            if not gold > int(g):
                return False
    return True


class ChoicesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]
        (cls.event,) = R.events_json(cls.summary["coast_raids"])

    def test_warned_and_unwarned_exclude_each_other_and_one_is_always_offered(self):
        warned, *pay, keep = self.event["choices"]
        self.assertEqual(len(pay), len(R.RANSOM_COSTS))
        for towers in range(6):
            for cities in range(1, 6):
                for gold in (0, 150, 151, 1000):
                    shown = [c["text"] for c in self.event["choices"] if offered(c, towers, cities, gold)]
                    if towers >= cities:
                        self.assertEqual(shown, [warned["text"]], (towers, cities, gold))
                    else:
                        self.assertEqual(shown, [p["text"] for p in pay if gold > 150] + [keep["text"]],
                                         (towers, cities, gold))

    def test_effects_are_hidden_and_said_in_the_choices_own_lines(self):
        warned, pay, keep = self.event["choices"]
        self.assertIn(f"[{R.FOOD_PCT}]% [Food] [in all coastal cities] <for [{R.FOOD_TURNS}] turns> {ev.HIDDEN}",
                      warned["uniques"])
        self.assertIn(f"[{R.POP}] population [in all coastal cities] {ev.HIDDEN}", keep["uniques"])
        self.assertIn("[+100]% weight to this choice for AI decisions", pay["uniques"])
        self.assertIn("-25", warned["civilopediaText"][0]["text"])
        self.assertIn("1 population", keep["civilopediaText"][0]["text"])

    def test_the_gate_fails_without_the_mediterranean(self):
        torres = {"figures": {"n_coastal": 100, "by_community": {"12": 50, "01": 50}}, "sacks": []}
        with self.assertRaises(RuntimeError):
            R.summary(torres, None, [], {})


class BuiltTest(unittest.TestCase):
    """unciv.json's summary.coast_raids and the mod's files."""

    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.summary = cls.doc["summary"]
        cls.s = cls.summary["coast_raids"]
        cls.zip = zipfile.ZipFile(io.BytesIO(play.files(ES)[play.MOD_ZIP]()))

    def read(self, path: str) -> bytes:
        return self.zip.read(f"{self.summary['mod']['name']}/{path}")

    def test_the_figures(self):
        s = self.s
        self.assertGreaterEqual(s["med_share"], R.MED_SHARE_MIN)
        self.assertGreater(s["coastal_tiles_med"], 0)
        self.assertLessEqual(s["n_placed"], s["n_towers"])
        self.assertEqual((s["sacks"]["first"][1], s["sacks"]["last"][1]), (1397, 1640))
        self.assertEqual(pick(s["sacks"]["first"][0], "en"), "Sack of Torreblanca")
        self.assertEqual(pick(s["sacks"]["first"][0], "es"), "Saqueo de Torreblanca")
        self.assertEqual(s["nations"], list(R.MEDITERRANEAN))

    def test_the_improvement_validates_against_unciv_s_schema(self):
        improvements = json.loads(self.read("jsons/TileImprovements.json"))
        schema = json.loads((SCHEMAS / "TileImprovements.schema.json").read_text())
        self.assertEqual(schema_errors(improvements, schema, SCHEMAS), [])
        (tower,) = [i for i in improvements if i["name"] == R.IMPROVEMENT]  # beside the replanting (E577)
        self.assertEqual((tower["name"], tower["techRequired"], tower["culture"], tower["terrainsCanBeBuiltOn"]),
                         (R.IMPROVEMENT, "Engineering", 1, ["Land"]))
        self.assertEqual(tower["uniques"], ["Can only be built on [Coastal] tiles",
                                            f"Only available <for [{R.NATION_TAG}] Civilizations> {ev.HIDDEN}",
                                            "Will not be replaced by automated units"])
        self.assertEqual([p.get("link") for p in tower["civilopediaText"] if p.get("link")], [R.DLE, R.WIKIDATA])

    def test_only_the_tagged_nations_can_build_it(self):
        """The improvement's Only available line names the same tag the five Mediterranean nations carry, so Galicia,
        Asturias or Canarias never see it offered (Unciv: TileImprovementFunctions, OnlyAvailable)."""
        (tower,) = [i for i in json.loads(self.read("jsons/TileImprovements.json")) if i["name"] == R.IMPROVEMENT]
        gates = [u for u in tower["uniques"] if u.startswith("Only available")]
        self.assertEqual(gates, [ev.only_available(f"<for [{R.NATION_TAG}] Civilizations>")])
        nations = json.loads(self.read("jsons/Nations.json"))
        tagged = {n["code"] for n in self.summary["nations"]
                  if any(f"{R.NATION_TAG} {ev.HIDDEN}" in m.get("uniques", []) and m["name"] == n["name"]
                         for m in nations)}
        self.assertEqual(tagged, set(R.MEDITERRANEAN))
        self.assertTrue(any("Only " in p["text"] for p in tower["civilopediaText"]))  # the Civilopedia says so

    def test_its_name_is_no_base_improvement_or_building(self):
        self.assertNotIn(R.IMPROVEMENT, R.BASE_IMPROVEMENTS | silos.BASE_BUILDINGS | wonders.BASE_WONDERS)
        self.assertIn("Fort", R.BASE_IMPROVEMENTS)  # the list is Unciv's own

    def test_the_tag_lands_on_exactly_the_five_nations(self):
        nations = json.loads(self.read("jsons/Nations.json"))
        tagged = {n["name"] for n in nations if f"{R.NATION_TAG} {ev.HIDDEN}" in n.get("uniques", [])}
        codes = {n["name"]: n["code"] for n in self.summary["nations"]}
        self.assertEqual({codes[n] for n in tagged}, set(R.MEDITERRANEAN))

    def test_the_icon_is_in_the_atlas(self):
        regions = self.read("game.atlas").decode("utf-8").splitlines()
        self.assertIn(f"ImprovementIcons/{R.IMPROVEMENT}", regions)
        self.assertTrue(self.read(f"Images/ImprovementIcons/{R.IMPROVEMENT}.png").startswith(b"\x89PNG"))

    def test_the_translations_hold_every_text(self):
        spanish = play.translations(self.summary, "es")
        for t in self.s["texts"].values():
            self.assertEqual(spanish[t["en"]], t["es"])
        improvement = self.s["improvement"]
        for t in (improvement["name"], *improvement["pedia"]):
            self.assertEqual(spanish[pick(t, "en")], pick(t, "es"))
        self.assertEqual(spanish[R.IMPROVEMENT], "Torre almenara")

    def test_the_years_stay_years(self):
        """KeptNumbers (A185): Unciv would write 1397 as 1,397; the Civilopedia line keeps it as it is."""
        lines = [p["text"] for p in json.loads(self.read("jsons/TileImprovements.json"))[0]["civilopediaText"]]
        sacks = next(line for line in lines if "1397" in line)
        self.assertEqual([m.group() for m in unciv.rewritten_numbers(sacks)], ["1397", "1640"])
        self.assertTrue(sacks.startswith("{The oldest raid it records is"), sacks)  # words in braces, years outside
        self.assertIn("Sack of Torreblanca", sacks)
        properties = self.read("jsons/translations/Spanish.properties").decode("utf-8")
        for line in properties.splitlines():
            self.assertIsNone(re.search(r"\b1[3-6]\d\d\b", line.split(" = ", 1)[0]), line)

    def test_one_rounded_figure_a_popup(self):
        for lang in ("es", "en"):
            self.assertEqual(copy.popup_problems(self.s["texts"]["event"][lang], lang), [])
            self.assertIn(copy.approx(self.s["sacks"]["n"], lang), self.s["texts"]["event"][lang])


if __name__ == "__main__":
    unittest.main()
