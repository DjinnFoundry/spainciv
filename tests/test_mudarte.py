"""mudarte.json (pipeline/build/spain_mudarte.py): the per-area helpers on made-up data, the two helpers it shares with
the Hospital and Bars lenses, check() on made-up files, and Spain's real file when it is built."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_mudarte as B
from pipeline.build.spain_fiesta import bar_counts
from pipeline.build.spain_health import best_minutes
from pipeline.core.paths import ROOT
from pipeline.sources.es.health_places import Best

DATA = ROOT / "sites/es/data"
MUDARTE = DATA / "mudarte.json"


class HelpersTest(unittest.TestCase):
    def test_weighted_mean_skips_members_without_a_value_or_residents(self):
        self.assertAlmostEqual(B.weighted_mean([(40.0, 100), (50.0, 300), (None, 1000), (90.0, None), (70.0, 0)]), 47.5)
        self.assertIsNone(B.weighted_mean([(None, 5), (3.0, None)]))

    def test_pooled_share_adds_parts_and_wholes(self):
        self.assertAlmostEqual(B.pooled_share([(10, 100), (90, 100), (None, 50), (5, None)]), 0.5)
        self.assertIsNone(B.pooled_share([]))

    def test_season_mean_crosses_the_year_end(self):
        clima = {"cells": [7, 9], "grid": {"tmax": [[m + 2, 0] for m in range(12)], "tmin": [[m, 0] for m in range(12)],
                                           "prec": [[10.0, 1.0]] * 12}}
        # at cell 7, month m (1-12) has tmax m + 1 and tmin m - 1: December, January and February average (12 + 1 + 2) / 3
        self.assertAlmostEqual(B.season_mean(clima, 7, B.WINTER, "mid"), 5.0)
        self.assertAlmostEqual(B.season_mean(clima, 7, B.SUMMER, "tmax"), (7 + 8 + 9) / 3)
        self.assertAlmostEqual(B.season_mean(clima, 7, range(1, 13), "sum"), 120.0)
        self.assertIsNone(B.season_mean(clima, 8, B.WINTER, "mid"))
        with self.assertRaises(ValueError):
            B.season_mean(clima, 7, B.WINTER, "median")

    def test_fiestas_count_once_per_area_international_first(self):
        fiestas = [
            {"name": "Romería", "category": "autonomica", "municipalities": ["01001"]},
            {"name": "Semana Santa", "category": "nacional", "municipalities": ["01001", "01002"]},
            {"name": "Elsewhere", "category": "internacional", "municipalities": ["09999"]},
            {"name": "Carnaval", "category": "internacional", "municipalities": ["01002"]},
            {"name": "Feria", "category": "nacional", "municipalities": ["01002"]},
            {"name": "Nowhere", "category": "autonomica", "municipalities": []},
        ]
        self.assertEqual(B.fiestas_count(fiestas, ["01001", "01002"]), (4, ["Carnaval", "Semana Santa", "Feria"]))
        self.assertEqual(B.fiestas_count(fiestas, ["05000"]), (0, []))

    def test_beaches_count_a_shared_beach_once(self):
        placed = [{"towns": ["03139"]}, {"towns": ["03139", "03140"]}, {"towns": ["07040"]}]
        self.assertEqual(B.beaches_count(placed, ["03139", "03140"]), 2)
        self.assertEqual(B.beaches_count(placed, ["03140"]), 1)
        self.assertEqual(B.beaches_count(placed, []), 0)


class SharedHelpersTest(unittest.TestCase):
    def test_bar_counts_by_outline_and_the_nearest_capital_outside(self):
        square = lambda x0: [[[x0, 0], [x0 + 1, 0], [x0 + 1, 1], [x0, 1], [x0, 0]]]
        munis = [{"geoid": "A", "rings": square(0), "centre": [0.5, 0.5]},
                 {"geoid": "B", "rings": square(2), "centre": [2.5, 0.5]}]
        counts, outside = bar_counts([[0.2, 0.2], [0.8, 0.9], [2.5, 0.5], [3.4, 0.5]], munis, lambda x, y: (x, y))
        self.assertEqual((counts, outside), ({"A": 2, "B": 2}, 1))

    def test_best_minutes_rounds_seconds_and_keeps_no_route(self):
        best = {"A": Best((89.0, 1000, 0, 0), [], None, "capital", (0, 0)),
                "B": Best(None, [], None, "capital", (0, 0))}
        self.assertEqual(best_minutes(best), {"A": 1, "B": None})


def city(cid: str, cell: int, **fields) -> dict:
    return {"id": cid, "name": cid, "cell": cell, "footprint": [cell], "median_rent": 700, **fields}


class CheckTest(unittest.TestCase):
    CITIES = [city("28079", 1), city("08019", 2), city("46250", 3)]

    def doc(self, **over):
        doc = {"version": 1, "cities": [c["id"] for c in self.CITIES],
               "groups": [{"id": "dinero", "name": "Dinero"}, {"id": "clima", "name": "Clima"}],
               "criteria": [
                   {"id": "alquiler", "group": "dinero", "dir": "less", "format": "eur", "source": "serpavi",
                    "field": "median_rent"},
                   {"id": "sol", "group": "clima", "dir": "more", "format": "int", "source": "pvgis", "lens": "solar_ghi"},
                   {"id": "lluvia", "group": "clima", "dir": "less", "format": "int", "source": "aemet",
                    "values": [395, 1291, 450]},
               ]}
        doc.update(over)
        return doc

    def check(self, doc, world=True, tren_min=2):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(B, "TREN_MIN", tren_min):
            d = Path(d)
            if doc is not None:
                (d / B.FILE).write_text(json.dumps(doc))
            if world:
                (d / "world.json").write_text(json.dumps({"country": {"id": "es"}}))
            (d / "cities.json").write_text(json.dumps(self.CITIES))
            (d / "lenses.json").write_text(json.dumps({"lenses": [{"id": "solar_ghi", "values": [None, 1700, 1600, 1800]}]}))
            (d / "sources.json").write_text(json.dumps([{"id": s} for s in ("serpavi", "pvgis", "aemet", "horarios_tren")]))
            return B.check(d)

    def with_criterion(self, **c):
        base = {"id": "extra", "group": "clima", "dir": "more", "format": "int", "source": "aemet", "values": [1, 2, 3]}
        return self.doc(criteria=self.doc()["criteria"] + [{**base, **c}])

    def test_passes(self):
        got = self.check(self.doc())
        self.assertEqual([lvl for lvl, _ in got], ["PASS"], got)
        self.assertIn("3 criteria over 3 areas", got[0][1])

    def test_a_missing_file_is_a_note_on_spain_only(self):
        self.assertEqual(self.check(None)[0][0], "NOTE")
        self.assertEqual(self.check(None, world=False), [])

    def test_failures(self):
        cases = {
            "ids": self.doc(cities=["28079", "46250", "08019"]),
            "none of field/lens/values": self.doc(criteria=[{"id": "x", "group": "clima", "dir": "more",
                                                             "format": "int", "source": "aemet"}]),
            "two of field/lens/values": self.with_criterion(field="median_rent"),
            "unknown field": self.doc(criteria=[{"id": "x", "group": "clima", "dir": "more", "format": "int",
                                                 "source": "aemet", "field": "nope"}]),
            "unknown lens": self.doc(criteria=[{"id": "x", "group": "clima", "dir": "more", "format": "int",
                                                "source": "aemet", "lens": "nope"}]),
            "short values": self.with_criterion(values=[1, 2]),
            "short detail": self.with_criterion(detail=["a"]),
            "not finite": self.with_criterion(values=[1, "2", 3]),
            "bool": self.with_criterion(values=[1, True, 3]),
            "dir": self.with_criterion(dir="up"),
            "null_rank": self.with_criterion(null_rank="low"),
            "id": self.with_criterion(id="Tren2"),
            "repeated id": self.with_criterion(id="lluvia"),
            "format": self.with_criterion(format="km"),
            "group": self.with_criterion(group="nope"),
            "coverage": self.with_criterion(values=[1, None, 3]),
            "tren coverage": self.with_criterion(id="tren", values=[1, None, None], null_rank="high"),
            "source": self.with_criterion(source="made_up"),
        }
        for name, doc in cases.items():
            with self.subTest(name):
                self.assertEqual(self.check(doc)[-1][0], "FAIL", self.check(doc))

    def test_the_train_may_miss_areas_down_to_its_minimum(self):
        got = self.check(self.with_criterion(id="tren", values=[1, None, 3], null_rank="high"))
        self.assertEqual(got[-1][0], "PASS", got)
        self.assertIn("tren 2", got[-1][1])


@unittest.skipUnless(MUDARTE.exists(), "mudarte.json not built")
class SpainFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(MUDARTE.read_text())
        cls.cities = json.loads((DATA / "cities.json").read_text())
        cls.by = {c["id"]: c for c in cls.doc["criteria"]}

    def test_the_check_passes(self):
        got = B.check(DATA)
        self.assertEqual(got[-1][0], "PASS", got)

    def test_fifteen_criteria_in_five_groups(self):
        self.assertEqual(list(self.by), ["invierno", "verano", "lluvia", "sol", "alquiler", "renta", "paro", "hospital",
                                         "tren", "edad", "estudios", "tamano", "fiestas", "playas", "bares"])
        self.assertEqual([g["id"] for g in self.doc["groups"]], ["clima", "dinero", "servicios", "gente", "ambiente"])

    def test_train_nulls_are_the_islands_and_three_mainland_areas_and_melilla(self):
        names = {c["name"] for c, v in zip(self.cities, self.by["tren"]["values"]) if v is None}
        self.assertEqual(names, {"Palma", "Las Palmas de Gran Canaria", "Santa Cruz de Tenerife", "Benidorm",
                                 "Santa Lucía de Tirajana", "Arona", "Eivissa", "La Orotava", "El Ejido", "Melilla",
                                 "Arrecife", "Motril"})
        self.assertEqual(self.by["tren"]["null_rank"], "high")

    def test_field_criteria_read_cities_json_and_copy_nothing(self):
        for c in self.doc["criteria"]:
            if "field" in c:
                self.assertTrue(all(city.get(c["field"]) is not None for city in self.cities), c["id"])
                self.assertNotIn("values", c)
        self.assertEqual(self.by["sol"]["lens"], "solar_ghi")

    def test_known_values(self):
        k = {c["name"]: i for i, c in enumerate(self.cities)}
        madrid, bilbao, tf = k["Madrid"], k["Bilbao"], k["Santa Cruz de Tenerife"]
        self.assertEqual(self.by["invierno"]["values"][madrid], 6.3)
        self.assertEqual(self.by["lluvia"]["values"][bilbao], 1291)
        self.assertEqual(self.by["invierno"]["values"][tf], 16.3)
        self.assertEqual(self.by["fiestas"]["values"][bilbao], 0)
        self.assertIsNone(self.by["fiestas"]["detail"][bilbao])

    def test_every_source_is_cited(self):
        sources = {s["id"] for s in json.loads((DATA / "sources.json").read_text())}
        cited = {s for c in self.doc["criteria"] for s in [c["source"], *c.get("also_sources", [])]}
        self.assertLessEqual(cited, sources)


if __name__ == "__main__":
    unittest.main()
