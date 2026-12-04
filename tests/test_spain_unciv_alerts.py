"""The mod's alerts by community (DECISIONS A310-A313): the shared rule and lines (build/spain_unciv_alerts.py), the
strike (spain_unciv_huelgas.py), the earthquake and its building (spain_unciv_sismo.py) and the storm on the coast
(spain_unciv_temporal.py): each community's chance from its own figure against Spain's, one line a community and one for
every other major civilization, the choices and their hidden lines, the texts, check(), and the built unciv.json."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline import countries, play
from pipeline.build import game_copy as copy
from pipeline.build import spain_unciv_alerts as A
from pipeline.build import spain_unciv_huelgas as H
from pipeline.build import spain_unciv_sismo as S
from pipeline.build import spain_unciv_temporal as T
from pipeline.build import unciv_events as ev
from pipeline.core.lang import pick
from pipeline.build.spain_unciv_silos import BASE_BUILDINGS
from pipeline.build.spain_unciv_wonders import BASE_WONDERS
from tests.test_unciv import SCHEMAS, built, schema_errors

NATIONS = [{"code": "16", "name": "Euskadi (País Vasco)", "city_state": False},
           {"code": "13", "name": "Madrid", "city_state": False},
           {"code": "12", "name": "Galicia", "city_state": False},
           {"code": "18", "name": "Ceuta", "city_state": True}]
FEATURES = ((H, "strikes"), (S, "earthquakes"), (T, "coastal_storms"))


def strikes_doc():
    """Álava (16) and Madrid (13) over two complete years and a partial one; Spain is both."""
    return {"years": [2024, 2025, 2026], "partial": {"2026": {}},
            "provinces": {"01": {"days": [300, 100, 9000], "employees": [1000, 1000, 1000]},
                          "28": {"days": [10, 10, 9000], "employees": [1000, 1000, 1000]}},
            "spain": {"days": [310, 110, 18000], "employees": [2000, 2000, 2000]}}


def quake_doc():
    """Four land hexes: two in Murcia's province (30 → community 14) at 160 and 140 thousandths of g, one in Madrid's at
    20, one in Álava's at 80; a sea hex and a hex without a unit are left out."""
    return {"pga": [160, 140, 20, 80, None, 50], "unit_of": [0, 0, 1, 2, 0, None],
            "units": [{"province": "30"}, {"province": "28"}, {"province": "01"}],
            "quakes": [{"id": S.EXAMPLE_ID, "date": "2011-05-11", "int": "VII"}]}


def storm_doc():
    """Three coastal zones: two Basque (cells 0, 1 in Gipuzkoa), one with two hexes in Asturias and one in Cantabria (so
    Asturias'); an inland zone; 2018 partial."""
    zones = [{"code": "a", "coastal": True, "cells": [0]}, {"code": "b", "coastal": True, "cells": [1]},
             {"code": "c", "coastal": True, "cells": [2, 3, 4]}, {"code": "d", "coastal": False, "cells": [5]}]
    counts = {"2018": [[99, 0]] * 4, "2019": [[20, 1], [30, 0], [10, 0], [50, 9]], "2020": [[20, 0], [10, 0], [0, 0], [0, 0]]}
    return {"years": [2018, 2019, 2020], "partial": {"2018": ["2018-06-18", "2018-12-31"]}, "zones": zones,
            "counts": {"costeros": counts}}


WORLD = {"owner": [0, 0, 1, 1, 2, 3], "states": [{"fips": "20"}, {"fips": "33"}, {"fips": "39"}, {"fips": "28"}]}


class RuleTest(unittest.TestCase):
    def test_the_chance_is_clipped_and_none_without_a_figure(self):
        r = A.Rule(base=3, low=1, high=8)
        self.assertEqual([r.chance(x) for x in (None, 0.0, 0.31, 1.0, 2.34, 6.06)], [0, 1, 1, 3, 7, 8])
        self.assertEqual(A.Rule(2, 0, 6).chance(0.15), 0)

    def test_communities_skip_city_states_and_round_the_ratio(self):
        comms = A.communities(NATIONS, {"16": 210.7, "13": 16.2}, 34.8, H.RULE, "rate", 1, {"16": {"zones": 2}})
        self.assertEqual([c["name"] for c in comms], ["Euskadi (País Vasco)", "Madrid", "Galicia"])
        self.assertEqual(comms[0], {"code": "16", "name": "Euskadi (País Vasco)", "rate": 210.7, "ratio": 6.05,
                                    "chance": 8, "zones": 2})
        self.assertEqual((comms[2]["rate"], comms[2]["ratio"], comms[2]["chance"]), (None, None, 0))

    def test_one_line_a_community_with_a_chance_and_one_for_every_other(self):
        comms = [{"name": "Galicia", "chance": 6}, {"name": "Madrid", "chance": 0}]
        lines = A.triggers("E", comms, T.RULE, " <x>", every=5)
        self.assertEqual(lines, [
            "Triggers a [E] event <upon turn start> <every [5] turns> <for [Galicia] Civilizations> <with [6]% chance> "
            "<x> <hidden from users>",
            "Triggers a [E] event <upon turn start> <every [5] turns> <for [{Major} {non-[Galicia]} {non-[Madrid]}] "
            "Civilizations> <with [2]% chance> <x> <hidden from users>"])

    def test_the_penalty_and_its_lock(self):
        self.assertEqual(A.penalty(-10, "Production", "in all cities", 2, "X over", " <in cities without a [B]>"),
                         ("[-10]% [Production] [in all cities] <in cities without a [B]> <for [2] turns> "
                          "<hidden from users>", "Set [X over] to [[turns] + 2] <hidden from users>"))
        self.assertEqual(A.lock("X over"), "<when number of [turns] is more than [[X over] - 1]>")

    def test_the_page_rows_put_the_highest_first_and_a_dash_for_none(self):
        comms = [{"name": "A", "v": None, "ratio": None, "chance": 0}, {"name": "B", "v": 2.0, "ratio": 1.5, "chance": 3},
                 {"name": "C", "v": 9.0, "ratio": 6.0, "chance": 8}]
        self.assertEqual(A.chance_rows(comms, "v", str, "es"),
                         [["C", "9.0", "6,00", "8"], ["B", "2.0", "1,50", "3"], ["A", "—", "—", "0"]])


class StrikeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = {"strikes": H.summary(strikes_doc(), NATIONS)}
        cls.lines = H.global_uniques(cls.summary)
        (cls.event,) = H.events(cls.summary)

    def test_pooled_over_complete_years_and_provinces(self):
        years, rates, spain = H.pooled(strikes_doc())
        self.assertEqual(years, [2024, 2025])  # 2026 is partial
        self.assertEqual((rates["16"], rates["13"], spain), (200.0, 10.0, 105.0))
        got = {c["name"]: (c["ratio"], c["chance"]) for c in self.summary["strikes"]["communities"]}
        self.assertEqual(got, {"Euskadi (País Vasco)": (1.9, 6), "Madrid": (0.1, 1), "Galicia": (None, 0)})

    def test_lines_from_the_industrial_era_with_the_lock(self):
        self.assertEqual(len(self.lines), 3)  # Euskadi, Madrid, everybody else (Galicia has no figure here)
        for line in self.lines:
            self.assertIn("<starting from the [Industrial era]>", line)
            self.assertIn(A.lock(H.OVER), line)
        self.assertIn(f"<with [{H.RULE.base}]% chance>", self.lines[-1])

    def test_negotiate_or_hold_firm(self):
        pay, hold = self.event["choices"]
        self.assertIn("Gain [-400] [Gold] <(modified by game speed)> <hidden from users>", pay["uniques"])
        self.assertIn(ev.weight_line(H.AI_PAY_WEIGHT_PCT), pay["uniques"])
        self.assertFalse(any("Production" in u for u in pay["uniques"]))  # an agreement: no strike
        self.assertEqual(hold["uniques"], list(A.penalty(-15, "Production", "in all cities", 3, H.OVER)))
        self.assertEqual([r["name"] for r in H.resources()], [H.OVER])


class EarthquakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = {"earthquakes": S.summary(quake_doc(), NATIONS + [{"code": "14", "name": "Murcia",
                                                                          "city_state": False}])}
        cls.lines = S.global_uniques(cls.summary)
        (cls.event,) = S.events(cls.summary)

    def test_mean_pga_by_community_and_spain(self):
        values, spain = S.mean_pga(quake_doc())
        self.assertEqual((values["14"], values["13"], values["16"], spain), (150.0, 20.0, 80.0, 100.0))
        got = {c["name"]: c["chance"] for c in self.summary["earthquakes"]["communities"]}
        self.assertEqual(got, {"Euskadi (País Vasco)": 4, "Madrid": 1, "Galicia": 0, "Murcia": 8})
        self.assertEqual(S.g_pct(59.7), 6)  # 0.060 g is 6 % of gravity

    def test_checked_every_five_turns_with_the_lock(self):
        for line in self.lines:
            self.assertIn(f"<every [{S.CHECK_TURNS}] turns>", line)
            self.assertIn(A.lock(S.OVER), line)

    def test_both_choices_spare_the_cities_with_the_building(self):
        fast, *_, slow = self.event["choices"]
        where = "<in cities without a [Seismic-resistant Construction]>"
        self.assertEqual(len(self.event["choices"]), 4)  # the brigades' three era prices, then the free one
        self.assertIn(f"[-10]% [Production] [in all cities] {where} <for [2] turns> <hidden from users>", fast["uniques"])
        self.assertIn("Gain [-60] [Gold] <(modified by game speed)> <hidden from users>", fast["uniques"])
        self.assertEqual(slow["uniques"][0], f"[-25]% [Production] [in all cities] {where} <for [5] turns> "
                                             "<hidden from users>")

    def test_the_building_is_valid_and_new(self):
        (b,) = S.buildings(self.summary)
        schema = json.loads((SCHEMAS / "Buildings.schema.json").read_text())
        self.assertEqual(schema_errors([b], schema, SCHEMAS), [])
        self.assertEqual((b["name"], b["requiredTech"], b["maintenance"]), ("Seismic-resistant Construction", "Steel", 1))
        self.assertNotIn("uniques", b)  # no effect of its own
        self.assertNotIn(b["name"], BASE_BUILDINGS | BASE_WONDERS)
        lines = [l["text"] for l in b["civilopediaText"]]
        self.assertEqual(lines[2], "In Spain it is 10% of gravity.")
        self.assertEqual(lines[3], "In Murcia, the community with the highest figure, 15%.")
        self.assertTrue(lines[-1].startswith("Source:"))
        for line in lines[:-1]:
            self.assertLessEqual(len(re.findall(r"\d+", line)), 1, line)  # one figure a line (A128)

    def test_the_icon(self):
        ((kind, name, (shapes, holes)),) = S.icons(self.summary)
        self.assertEqual((kind, name), ("building", "Seismic-resistant Construction"))
        self.assertEqual(len(holes), 6)


class StormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        nations = NATIONS + [{"code": "03", "name": "Asturias", "city_state": False}]
        cls.summary = {"coastal_storms": T.summary(storm_doc(), WORLD, nations)}
        cls.lines = T.global_uniques(cls.summary)
        (cls.event,) = T.events(cls.summary)

    def test_zones_go_to_the_community_holding_most_of_their_hexes(self):
        years, zones = T.zone_days(storm_doc(), WORLD["owner"], [s["fips"] for s in WORLD["states"]])
        self.assertEqual(years, [2019, 2020])
        self.assertEqual(dict(zones), {"16": [20.0, 20.0], "03": [5.0]})
        s = self.summary["coastal_storms"]
        self.assertEqual((s["zones"], s["spain_days"]), (3, 15.0))
        got = {c["name"]: (c["zones"], c["chance"]) for c in s["communities"]}
        self.assertEqual(got, {"Euskadi (País Vasco)": (2, 3), "Madrid": (0, 0), "Galicia": (0, 0),
                               "Asturias": (1, 1)})

    def test_only_with_a_coastal_city_and_the_lock(self):
        self.assertEqual(len(self.lines), 3)  # Euskadi, Asturias, everybody else
        for line in self.lines:
            self.assertIn("<when number of [[Coastal] Cities] is more than [0]>", line)
            self.assertIn(A.lock(T.OVER), line)

    def test_one_choice_and_the_harbor_spares_a_city(self):
        (moor,) = self.event["choices"]
        self.assertEqual(moor["uniques"], list(A.penalty(-25, "Gold", "in all coastal cities", 3, T.OVER,
                                                         " <in cities without a [Harbor]>")))


class TextsTest(unittest.TestCase):
    """The three alerts' texts: popups with at most one figure, no brackets, years or guillemets, Spanish once."""

    @classmethod
    def setUpClass(cls):
        cls.summary = play.load(countries.COUNTRIES["es"])["summary"]

    def test_popups_and_texts(self):
        for module, key in FEATURES:
            texts = self.summary[key]["texts"]
            for lang in ("es", "en"):
                self.assertEqual(copy.popup_problems(texts["event"][lang], lang), [], (key, lang))
            for t in texts.values():
                for s in t.values():
                    self.assertIsNone(re.search(r"[\[\]{}«»]|\b(1[89]|20)\d\d\b", s), s)
            self.assertEqual(module.pedia(self.summary), [texts["pedia"]["en"], texts["source"]["en"]])
            self.assertTrue(texts["source"]["es"].startswith("Fuente:"))

    def test_every_rule_is_called_a_convention(self):
        for _, key in FEATURES:
            for lang, word in (("es", "convención del juego"), ("en", "convention of the game")):
                self.assertIn(word, self.summary[key]["texts"]["pedia"][lang], key)

    def test_the_page_and_the_readme_carry_the_tables(self):
        es = countries.COUNTRIES["es"]
        page, readme = play.page_html(es, self.summary, "es"), play.readme(es, self.summary)
        for heading in ("Huelga", "Terremoto", "Temporal en la costa"):
            self.assertIn(f"<h2>{heading}</h2>", page)
            self.assertIn(f"### {heading}", readme)
        self.assertNotIn("$", page)
        self.assertIn("<td>Euskadi (País Vasco)</td>", page)


class CheckTest(unittest.TestCase):
    def test_check(self):
        for module, key in FEATURES:
            with tempfile.TemporaryDirectory() as tmp, self.subTest(key=key):
                self.assertEqual(module.check(tmp), [])
                rule = module.RULE
                comms = [{"name": f"C{k}", "ratio": 1.0, "chance": rule.chance(1.0)} for k in range(17)]
                path = Path(tmp) / "unciv.json"
                path.write_text(json.dumps({"summary": {key: {"communities": comms}}}))
                self.assertEqual(module.check(tmp)[0][0], "PASS")
                comms[0]["chance"] += 1
                path.write_text(json.dumps({"summary": {key: {"communities": comms}}}))
                self.assertEqual(module.check(tmp)[0][0], "FAIL")
                path.write_text(json.dumps({"summary": {}}))
                self.assertEqual(module.check(tmp)[0][0], "FAIL")


class BuiltTest(unittest.TestCase):
    """The real chances from today's data (MITES 2019-2025, IGN 2016, AEMET 2019-2025)."""

    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]

    def chances(self, key):
        return {c["name"]: c["chance"] for c in self.summary[key]["communities"]}

    def test_the_strikes(self):
        got = self.chances("strikes")
        self.assertEqual(len(got), 17)
        self.assertEqual((got["Euskadi (País Vasco)"], got["Cantabria"], got["Navarra"], got["Galicia"],
                          got["Comunitat Valenciana"]), (8, 8, 7, 4, 1))
        self.assertEqual(self.summary["strikes"]["years"], [2019, 2025])
        self.assertEqual(self.summary["strikes"]["spain_rate"], 34.8)

    def test_the_earthquakes(self):
        got = self.chances("earthquakes")
        self.assertEqual((got["Murcia"], got["Andalucía"], got["Comunitat Valenciana"], got["Madrid"]), (14, 10, 9, 1))
        self.assertEqual(S.g_pct(self.summary["earthquakes"]["spain_pga"]), 6)
        self.assertEqual(pick(self.summary["earthquakes"]["building"]["name"], "es"), "Construcción sismorresistente")

    def test_the_storms(self):
        got = self.chances("coastal_storms")
        # A coast with few warnings still has storms (the floor of 1 %); no coast, none.
        self.assertEqual((got["Galicia"], got["Cantabria"], got["Asturias"], got["Euskadi (País Vasco)"],
                          got["Canarias"], got["Comunitat Valenciana"], got["Madrid"]), (6, 5, 5, 5, 1, 1, 0))
        s = self.summary["coastal_storms"]
        self.assertEqual((s["zones"], s["years"]), (51, [2019, 2025]))
        self.assertEqual(sum(c["zones"] for c in s["communities"]), 49)  # Ceuta's and Melilla's are city-states'


if __name__ == "__main__":
    unittest.main()
