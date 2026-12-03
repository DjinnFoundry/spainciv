"""«Un día en España» (build/spain_un_dia.py; DECISIONS E556-E559): the lens and un_dia.json on a synthetic interim of
the time-use survey and a fake world, and check()."""

import json
import random
import tempfile
import unittest
import unittest.mock
from datetime import date
from pathlib import Path

from pipeline import countries
from pipeline.build import builders_for
from pipeline.build import spain_un_dia as ud
from pipeline.build.lenses import compact_by_state
from pipeline.sources.es import ine_eet as eet

# Fake world: Pontevedra and A Coruña (Galicia), Madrid, Ceuta, Melilla, Las Palmas; -1 is the sea.
WORLD = {"states": [{"fips": "36"}, {"fips": "15"}, {"fips": "28"}, {"fips": "51"}, {"fips": "52"}, {"fips": "35"}],
         "owner": [0, 0, 1, -1, 2, 2, 3, 4, 5]}


def interim(unread: list | None = None, announced: dict | None = None, seed: int = 3) -> dict:
    """Random shares within 0..250, a few cells on too few diaries (no verdict there) and a share of 0 on each of them."""
    rnd = random.Random(seed)
    units = {}
    every = [(dt, a) for dt in eet.DAY_TYPES for a in eet.ACTIVITIES]
    for u in [*ud.UNITS, eet.NATION]:
        share = {dt: {} for dt in eet.DAY_TYPES}
        margin = {dt: {a: [rnd.randint(10, 60) for _ in range(eet.SLOTS)] for a in eet.ACTIVITIES} for dt in eet.DAY_TYPES}
        sample = {dt: {} for dt in eet.DAY_TYPES}
        verdict = {dt: {} for dt in eet.DAY_TYPES}
        for dt, a in every:
            marks = [rnd.choice("zl.....") for _ in range(eet.SLOTS)]
            share[dt][a] = [0 if m == "z" else rnd.randint(1, 250) for m in marks]
            sample[dt][a] = "".join(marks)
            verdict[dt][a] = "".join(rnd.choice("+-0") if m == "." else "0" for m in marks)
        units[u] = {"diaries": 1000, "households": 400, "share": share, "margin": margin, "sample": sample}
        if u != eet.NATION:
            units[u]["verdict"] = verdict
    lunch = {u: {s: {"centre": 880.0, "margin": 5.0, "diaries": 500} for s in ("summer", "winter")}
             for u in [*ud.UNITS, eet.NATION]}
    return {"vintage": "test", "wave": "2009-2010", "unread_microdata": unread or [], "announced": announced,
            "first": "06:00", "step": 10, "slots": 144,
            "activities": [{"id": a, "codes": list(p)} for a, p in eet.ACTIVITIES.items()],
            "day_types": list(eet.DAY_TYPES), "meal_window": [720, 1020], "seasons": eet.WAVES[eet.WAVE]["season_days"],
            "units": units, "lunch": lunch, "design_effect": {"deff": 1.49, "pooled": 1.486, "table": "08005", "cells": 171},
            "validation": {"3.1": 0.0, "7.1a": 0.0, "marks": 910}}


class BuilderTest(unittest.TestCase):
    def setUp(self):
        self.data = interim()
        self.lens = ud.lens(WORLD, self.data)

    def test_each_hex_holds_its_units_default_view(self):
        f = lambda u: self.data["units"][u]["share"]["todos"]["come"][51] / 1000  # noqa: E731
        self.assertEqual(self.lens["values"], [f("12"), f("12"), f("12"), None, f("13"), f("13"), f("18"), f("18"),
                                               f("05")])
        self.assertEqual(self.lens["national"], round(f("ES"), 3))
        self.assertEqual((self.lens["group"], self.lens["icon"], self.lens["format"]), ("life", "l-clock", "pct"))

    def test_ceuta_and_melilla_are_one_unit(self):
        self.assertEqual((ud.UNIT_OF["51"], ud.UNIT_OF["52"]), ("18", "18"))
        self.assertNotIn("19", ud.UNITS)
        self.assertEqual(len(ud.UNITS), 18)

    def test_the_lens_compacts_by_province(self):
        lens = json.loads(json.dumps(self.lens))
        compact_by_state([lens], WORLD["owner"], len(WORLD["states"]))
        self.assertEqual(len(lens["values"]), len(WORLD["states"]))

    def test_each_activity_has_its_own_fixed_domain(self):
        doc = ud.doc(self.data)
        for a in doc["activities"]:
            top = max(max(u["share"][dt][a["id"]]) for u in self.data["units"].values() for dt in eet.DAY_TYPES)
            self.assertEqual(a["domain"], [0, top / 1000], a["id"])
        self.assertEqual(self.lens["domain"], doc["activities"][1]["domain"])  # come

    def test_the_description_follows_the_default_view(self):
        es, en = self.lens["description"]["es"], self.lens["description"]["en"]
        self.assertIn("a las 14:30, el margen al 95 % de los que están comiendo", es)
        self.assertIn("at 14:30, the 95% margin of those eating", en)
        with unittest.mock.patch.object(ud, "DEFAULT", {"slot": 108, "activity": "duerme", "day_type": "todos"}):
            other = ud.lens(WORLD, self.data)["description"]["es"]
        self.assertIn("a las 00:00, el margen al 95 % de los que están durmiendo", other)

    def test_the_average_day_is_all_days_in_english(self):
        self.assertEqual(ud.heading("come", 51, "todos"), {"es": "Comiendo a las 14:30 · todos los días",
                                                           "en": "Eating at 14:30 · all days"})

    def test_the_documents_shape(self):
        doc = ud.doc(self.data)
        self.assertEqual((doc["version"], doc["slots"], doc["first"], doc["step"]), (1, 144, "06:00", 10))
        self.assertEqual(doc["default"], {"slot": 51, "activity": "come", "day_type": "todos"})
        self.assertEqual(sorted(doc["units"]), sorted([*ud.UNITS, "ES"]))
        self.assertEqual((doc["community_of"]["36"], doc["community_of"]["51"], doc["community_of"]["52"]),
                         ("12", "18", "18"))
        for u in doc["units"].values():
            for dt in eet.DAY_TYPES:
                for a in eet.ACTIVITIES:
                    self.assertEqual(len(u["share"][dt][a]), 144)
        self.assertNotIn("verdict", doc["units"]["ES"])
        self.assertEqual(doc["units"]["ES"]["sample"], self.data["units"]["ES"]["sample"])
        self.assertEqual(doc["unread_microdata"], [])

    def test_not_a_builder_of_the_us_map(self):
        self.assertNotIn("spain_un_dia", builders_for("us"))
        self.assertIn("spain_un_dia", builders_for("es"))


class CheckTest(unittest.TestCase):
    def run_check(self, lens: dict | None, doc: dict | None, today: date = date(2026, 12, 4)) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            (web / "world.json").write_text(json.dumps(WORLD))
            (web / "lenses.json").write_text(json.dumps({"lenses": [lens] if lens else []}))
            if doc is not None:
                (web / "un_dia.json").write_text(json.dumps(doc))
            return ud.check(web, today=today)

    def built(self, **kw) -> tuple[dict, dict]:
        data = interim(**kw)
        lens = json.loads(json.dumps(ud.lens(WORLD, data)))
        compact_by_state([lens], WORLD["owner"], len(WORLD["states"]))
        return lens, json.loads(json.dumps(ud.doc(data)))

    @staticmethod
    def levels(lines) -> list[str]:
        return [level for level, _ in lines]

    def test_the_built_lens_passes(self):
        self.assertEqual(self.levels(self.run_check(*self.built())), ["PASS"])

    def test_a_tampered_province_fails(self):
        lens, doc = self.built()
        lens["values"][2] = 0.99
        lines = self.run_check(lens, doc)
        self.assertTrue(any(lv == "FAIL" and "not their unit's figure" in m for lv, m in lines), lines)

    def test_a_file_that_differs_from_the_lens_fails(self):
        lens, doc = self.built()
        doc["units"]["12"]["share"]["todos"]["come"][51] += 1
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_a_missing_lens_or_file_fails(self):
        lens, doc = self.built()
        self.assertIn("FAIL", self.levels(self.run_check(None, doc)))
        self.assertIn("FAIL", self.levels(self.run_check(lens, None)))
        doc["units"].pop("05")
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_shares_over_1000_fail(self):
        lens, doc = self.built()
        doc["units"]["ES"]["share"]["todos"]["duerme"][0] = 1001
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_over_the_budget_fails(self):
        lens, doc = self.built()
        with unittest.mock.patch.object(ud, "BUDGET", 10):
            lines = self.run_check(lens, doc)
        self.assertTrue(any(lv == "FAIL" and "budget" in m for lv, m in lines), lines)

    def test_a_verdict_on_too_few_diaries_fails(self):
        for mark, share in (("l", 3), ("z", 0), (".", 0), (".", 1000)):
            lens, doc = self.built()
            u = doc["units"]["03"]
            n = u["sample"]["todos"]["tele"]
            u["sample"]["todos"]["tele"] = n[:7] + mark + n[8:]
            u["share"]["todos"]["tele"][7] = share
            v = u["verdict"]["todos"]["tele"]
            u["verdict"]["todos"]["tele"] = v[:7] + "-" + v[8:]
            lines = self.run_check(lens, doc)
            self.assertTrue(any(lv == "FAIL" and "too few diaries" in m for lv, m in lines), (mark, share, lines))

    def test_missing_sample_marks_fail(self):
        lens, doc = self.built()
        doc["units"]["ES"]["sample"]["todos"]["come"] = "." * 143
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_unread_microdata_on_inés_page(self):
        lines = self.run_check(*self.built(unread=["microdatos_eet_2024_2025.zip"]))
        self.assertEqual(self.levels(lines), ["WARN", "PASS"])
        self.assertIn("microdatos_eet_2024_2025.zip", lines[0][1])

    def test_an_announced_wave_before_and_after_its_date(self):
        built = self.built(announced={"wave": "2024-2025", "date": "2026-12-16"})
        lines = self.run_check(*built, today=date(2026, 12, 4))
        self.assertEqual(self.levels(lines), ["NOTE", "PASS"])
        self.assertIn("2026-12-16", lines[0][1])
        lines = self.run_check(*built, today=date(2026, 12, 16))
        self.assertEqual(self.levels(lines), ["WARN", "PASS"])
        self.assertIn("passed", lines[0][1])
        old = self.built(announced={"wave": "2009-2010", "date": "2010-01-01"})
        self.assertEqual(self.levels(self.run_check(*old)), ["PASS"])

    def test_nothing_to_check_on_the_us_map(self):
        with countries.using("us"):
            self.assertEqual(ud.check(Path("/nonexistent")), [])


if __name__ == "__main__":
    unittest.main()
