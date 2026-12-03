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
from pipeline.core.store import load_interim
from pipeline.sources.es.catastro import USES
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

    def test_commerce_share_pools_the_members_and_leaves_foral_ones_out(self):
        def rec(r, c, i):
            uses = dict.fromkeys(USES, 0) | {"residencial": r, "comercial": c, "industrial": i, "almacen": 50}
            return {"uses": uses}
        units = {"28001": rec(80, 10, 10), "28002": rec(150, 40, 10)}
        # (10 + 40) commercial of (100 + 200): storage stays out; 31001 is foral (no record)
        self.assertAlmostEqual(B.commerce_share(units, ["28001", "28002", "31001"]), 50 / 300)
        self.assertIsNone(B.commerce_share(units, ["31001", "48020"]))
        with self.assertRaisesRegex(RuntimeError, "28003"):  # a common-regime member without a record
            B.commerce_share(units, ["28001", "28003"])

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
        # only the State's (internacional, nacional) count; the communities' are reported apart
        self.assertEqual(B.fiestas_count(fiestas, ["01001", "01002"]), (3, ["Carnaval", "Semana Santa", "Feria"], 1))
        self.assertEqual(B.fiestas_count(fiestas, ["01001"]), (1, ["Semana Santa"], 1))
        self.assertEqual(B.fiestas_count(fiestas, ["05000"]), (0, [], 0))

    def test_fiestas_detail_names_then_the_regional_ones_apart(self):
        self.assertIsNone(B.fiestas_detail([], 0))
        self.assertEqual(B.fiestas_detail(["Fallas"], 0), "Fallas")
        self.assertEqual(B.fiestas_detail(["Fallas", "Cordá"], 2)["es"], "Fallas, Cordá + 2 de interés autonómico, fuera de la cuenta")
        self.assertEqual(B.fiestas_detail([], 1)["en"], "1 of regional interest, not counted")

    def test_footprint_mean_weights_hexes_and_skips_unweighted_ones(self):
        at = {1: 10.0, 2: 20.0, 3: 99.0, 4: None}.get
        self.assertAlmostEqual(B.footprint_mean(at, [1, 2, 3, 4], [0, 0.1, 0.3, 0, 0.5]), 17.5)
        self.assertIsNone(B.footprint_mean(at, [3], [0, 0, 0, 0, 0]))

    def test_per_thousand_without_residents_is_none(self):
        self.assertAlmostEqual(B.per_thousand(3, 2000), 1.5)
        self.assertIsNone(B.per_thousand(3, 0))

    def test_hm_writes_durations_as_the_map(self):
        self.assertEqual([B.hm(m) for m in (5, 60, 371, 0)], ["5 min", "1 h", "6 h 11 min", "0 min"])

    def test_listed_joins_with_y_and_and(self):
        self.assertEqual(B.listed(["Euskadi", "Ceuta", "Melilla"]), {"es": "Euskadi, Ceuta y Melilla", "en": "Euskadi, Ceuta and Melilla"})
        self.assertEqual(B.listed(["Ceuta"])["en"], "Ceuta")

    def test_a_station_counts_on_land_only(self):
        from pipeline.core.hexgrid import HexGrid
        grid = HexGrid(1.0, 4, 1)  # one row: cells 0 1 2 3, each the next one's neighbour
        neighbours = B.land_neighbours(grid, [0, 1, -1, 2])  # province 2 is over the water from 1
        self.assertEqual(neighbours, {0: {1}, 1: {0}})
        self.assertTrue(B.reachable(0, {0}, neighbours))
        self.assertTrue(B.reachable(1, {0}, neighbours))
        self.assertFalse(B.reachable(2, {1}, neighbours))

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

    def check(self, doc, world=True, tren_min=2, comercio_min=2):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(B.MIN_COVERED, {"tren": tren_min, "comercio": comercio_min}):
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

    def test_commerce_may_miss_the_foral_areas_and_no_more(self):
        got = self.check(self.with_criterion(id="comercio", format="pct", values=[0.1, None, 0.2]))
        self.assertEqual(got[-1][0], "PASS", got)
        self.assertIn("comercio 2", got[-1][1])
        got = self.check(self.with_criterion(id="comercio", format="pct", values=[0.1, None, None]))
        self.assertEqual(got[-1][0], "FAIL", got)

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

    def test_fifteen_criteria_in_five_groups_and_bars_left_out(self):
        self.assertEqual(list(self.by), ["invierno", "verano", "lluvia", "sol", "alquiler", "renta", "paro", "hospital",
                                         "tren", "edad", "estudios", "tamano", "fiestas", "playas", "comercio"])
        self.assertTrue(any(x.startswith("Bares: OpenStreetMap") for x in self.doc["excluded"]))
        self.assertEqual([g["id"] for g in self.doc["groups"]], ["clima", "dinero", "servicios", "gente", "ambiente"])

    def test_train_nulls_are_the_islands_three_mainland_areas_ceuta_and_melilla(self):
        names = {c["name"] for c, v in zip(self.cities, self.by["tren"]["values"]) if v is None}
        self.assertEqual(names, {"Palma", "Las Palmas de Gran Canaria", "Santa Cruz de Tenerife", "Benidorm",
                                 "Santa Lucía de Tirajana", "Arona", "Eivissa", "La Orotava", "El Ejido", "Melilla",
                                 "Arrecife", "Motril", "Ceuta"})  # Ceuta's Algeciras is across the Strait
        self.assertEqual(self.by["tren"]["null_rank"], "high")

    def test_commerce_nulls_are_the_four_foral_areas(self):
        names = {c["name"] for c, v in zip(self.cities, self.by["comercio"]["values"]) if v is None}
        self.assertEqual(names, {"Bilbao", "Donostia/San Sebastián", "Pamplona/Iruña", "Vitoria-Gasteiz"})
        self.assertEqual(len(names), len(self.cities) - B.MIN_COVERED["comercio"])
        self.assertEqual(self.by["comercio"]["null_text"], "Catastro foral, sin dato")
        top = max((v, c["name"]) for c, v in zip(self.cities, self.by["comercio"]["values"]) if v is not None)
        self.assertEqual(top[1], "Santa Lucía de Tirajana")

    def test_the_madrid_area_is_the_destination(self):
        k = [c["name"] for c in self.cities].index("Madrid")
        self.assertEqual(self.by["tren"]["values"][k], 0)
        self.assertEqual(self.by["tren"]["detail"][k], "es Madrid, el destino")

    def test_the_train_is_the_lens_value_split_into_train_and_access(self):
        transit = json.loads((DATA / "transit.json").read_text())
        for name in ("Almería", "Roquetas de Mar"):
            k = [c["name"] for c in self.cities].index(name)
            cell = self.cities[k]["cell"]
            station = transit["stations"][transit["lens"]["station"][cell]]
            ride = station["best"]["min"]
            self.assertEqual(self.by["tren"]["values"][k], transit["lens"]["values"][cell])
            self.assertEqual(self.by["tren"]["detail"][k],
                             f"{station['name']}: {B.hm(ride)} de tren y "
                             f"{B.hm(transit['lens']['values'][cell] - ride)} hasta la estación")

    def test_field_criteria_read_cities_json_and_copy_nothing(self):
        for c in self.doc["criteria"]:
            if "field" in c:
                self.assertTrue(all(city.get(c["field"]) is not None for city in self.cities), c["id"])
                self.assertNotIn("values", c)

    def test_known_values_against_independent_figures(self):
        k = {c["name"]: i for i, c in enumerate(self.cities)}
        clima = json.loads((DATA / "clima.json").read_text())
        station = {s["name"]: s for s in clima["stations"]}
        djf = lambda s: sum((s["tmax"][m - 1] + s["tmin"][m - 1]) / 2 for m in (12, 1, 2)) / 3
        # winter against AEMET's station normals (1991-2020) in clima.json, measured, not the ROCIO grid
        for area, st, tol in (("Madrid", "Madrid Aeropuerto", 1.0), ("Santa Lucía de Tirajana", "Gran Canaria Aeropuerto", 2.0),
                              ("Arona", "Tenerife Sur Aeropuerto", 2.0), ("Sevilla", "Sevilla Aeropuerto", 1.0)):
            with self.subTest(area):
                self.assertAlmostEqual(self.by["invierno"]["values"][k[area]], djf(station[st]), delta=tol)
        # the coast where people live is warmer in winter than an Andalusian inland city
        self.assertGreater(self.by["invierno"]["values"][k["Santa Lucía de Tirajana"]],
                           self.by["invierno"]["values"][k["Sevilla"]] + 4)
        # Blue Flag beaches of Gijón's area: ADEAC lists three, all in Castrillón (33016), one of its members
        self.assertIn("33016", self.cities[k["Gijón"]]["counties"])
        self.assertEqual(self.by["playas"]["values"][k["Gijón"]], len(["Arnao", "Salinas", "Santa María del Mar"]))
        # higher education of Bilbao's area pooled from the Census interim
        try:
            school = load_interim("ine_censo_formacion")["municipalities"]
        except FileNotFoundError:
            school = None
        if school is not None:
            ms = self.cities[k["Bilbao"]]["counties"]
            share = sum(school[m]["higher"] for m in ms if m in school) / sum(school[m]["total"] for m in ms if m in school)
            self.assertAlmostEqual(self.by["estudios"]["values"][k["Bilbao"]], round(share, 4))
        # Bilbao: Euskadi declares no fiestas and the State none there
        self.assertEqual(self.by["fiestas"]["values"][k["Bilbao"]], 0)
        self.assertIsNone(self.by["fiestas"]["detail"][k["Bilbao"]])

    def test_every_source_is_cited(self):
        sources = {s["id"] for s in json.loads((DATA / "sources.json").read_text())}
        cited = {s for c in self.doc["criteria"] for s in [c["source"], *c.get("also_sources", [])]}
        self.assertLessEqual(cited, sources)


if __name__ == "__main__":
    unittest.main()
