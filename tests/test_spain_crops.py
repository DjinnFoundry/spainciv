"""The crops and irrigation lenses: the split of each comarca's hectares over its hexes (pipeline/build/spain_crops.py)."""

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pipeline.build import spain_crops as sc
from pipeline.core.lang import Text, pick
from pipeline.sources.es import censo_cultivos as cc

ALL_LABELS = sorted({x for g in sc.GROUPS for x in g["add"] + g.get("sub", [])} | {sc.OPEN_AIR, sc.GARDENS, cc.SAU})


def ha_of(**by_group) -> dict[str, float]:
    """Hectares by INE label that give these hectares by group (each group's first label)."""
    first = {g["id"]: g["add"][0] for g in sc.GROUPS}
    return {first[k]: v for k, v in by_group.items()}


class GroupsTest(unittest.TestCase):
    def test_cereals_leave_out_rice_and_industrial_crops_leave_out_oilseeds(self):
        ha = {"1.1.1 Cereales para grano": 100, "1.1.1.7 Arroz": 30, "1.1.3 Raíces y Tubérculos": 5,
              "1.1.5 Cultivos industriales": 50, "1.1.5.2 Cultivos oleaginosos": 40,
              "1.1.6 Hortalizas, melones y fresas (excluidas semillas y plántulas)": 7,
              "2 SAU en invernadero o abrigo alto accesible": 3,
              "1.3.2 Frutales originarios de clima templado, de pepita": 1,
              "1.3.5 Bayas (excluidas las fresas y bayas silvestres)": 2}
        got = dict(zip((g["id"] for g in sc.GROUPS), sc.group_ha(ha)))
        self.assertEqual((got["cereal"], got["rice"]), (70, 30))
        self.assertEqual((got["industrial"], got["oilseeds"]), (15, 40))
        self.assertEqual((got["vegetables"], got["fruit"]), (10, 3))  # greenhouses count as vegetables
        self.assertEqual(got["olive"], 0)

    def test_every_group_has_classes_a_colour_and_both_languages(self):
        self.assertEqual(len({g["id"] for g in sc.GROUPS}), len(sc.GROUPS))
        self.assertEqual(len({g["color"] for g in sc.GROUPS}), len(sc.GROUPS))
        for g in sc.GROUPS:
            self.assertTrue(g["clc"] <= sc.CROPLAND, g["id"])
            for key in ("name", "description"):
                self.assertIsInstance(g[key], Text)
                self.assertNotEqual(g[key]["es"], g[key]["en"], (g["id"], key))

    def test_a_missing_ine_label_fails(self):
        sc.check_labels(ALL_LABELS)
        with self.assertRaisesRegex(RuntimeError, "1.3.7 Olivar"):
            sc.check_labels([x for x in ALL_LABELS if x != "1.3.7 Olivar"])


class AllocationTest(unittest.TestCase):
    def test_hectares_follow_the_points_of_their_class_and_are_kept(self):
        olive = [g["id"] for g in sc.GROUPS].index("olive")
        cereal = [g["id"] for g in sc.GROUPS].index("cereal")
        points = {0: Counter({223: 30, 211: 10}), 1: Counter({223: 10, 211: 30}), 2: Counter({311: 84})}
        ha = [0.0] * len(sc.GROUPS)
        ha[olive], ha[cereal] = 4000.0, 1000.0
        out, levels = sc.allocate({"A": [0, 1, 2]}, {"A": ha}, points)
        self.assertEqual((out[0][olive], out[1][olive], out[2][olive]), (3000, 1000, 0))
        self.assertEqual((out[0][cereal], out[1][cereal]), (250, 750))
        self.assertAlmostEqual(sum(sum(v) for v in out.values()), 5000)
        self.assertEqual(levels, Counter({"group": 2}))

    def test_fallback_order_class_then_any_cropland_then_land(self):
        rice = [g["id"] for g in sc.GROUPS].index("rice")
        ha = [0.0] * len(sc.GROUPS)
        ha[rice] = 900.0
        cropland = {0: Counter({211: 1}), 1: Counter({222: 2})}  # no paddy (213): any cropland
        out, levels = sc.allocate({"A": [0, 1]}, {"A": ha}, cropland)
        self.assertEqual((out[0][rice], out[1][rice], levels), (300, 600, Counter({"cropland": 1})))
        land = {0: Counter({311: 1, 523: 5}), 1: Counter({231: 1, 244: 1})}  # pastures and dehesas are not cropland
        out, levels = sc.allocate({"A": [0, 1]}, {"A": ha}, land)
        self.assertEqual((out[0][rice], out[1][rice], levels), (300, 600, Counter({"land": 1})))

    def test_a_comarca_without_hexes_fails(self):
        ha = [100.0] + [0.0] * (len(sc.GROUPS) - 1)
        with self.assertRaisesRegex(RuntimeError, "comarca B gets 0 ha"):
            sc.allocate({"A": [0]}, {"B": ha}, {0: Counter({211: 1})})

    def test_ties_go_to_the_first_group_and_little_cropland_is_none(self):
        ha = [0.0] * len(sc.GROUPS)
        ha[3], ha[1] = 500.0, 500.0
        self.assertEqual(sc.dominant(ha, 84), 1)  # 1000 ha on 84 km²: 12 %
        self.assertIsNone(sc.dominant(ha, 250))  # 1000 ha on 250 km²: 4 %, under MIN_SHARE
        self.assertIsNone(sc.dominant(ha, 0))


class TextsTest(unittest.TestCase):
    # 1,000 ha of crops: cereals are 160 − 20 of rice.
    COMARCA = {"name": "Campiña Alta", "irrigable": 21000.0,
               "ha": {**ha_of(olive=680, cereal=160, oilseeds=60, rice=20, fallow=50, vineyard=50), sc.OPEN_AIR: 100500, sc.GARDENS: 500}}

    def test_irrigable_share_is_over_the_open_air_farmland_without_kitchen_gardens(self):
        self.assertEqual(sc.irrigable_share(self.COMARCA), 0.21)
        self.assertIsNone(sc.irrigable_share({"name": "Ceuta", "ha": None, "irrigable": None}))

    def test_the_tooltip_names_the_comarca_its_province_and_its_top_three_crops(self):
        name = sc.crops_name("1408", self.COMARCA)
        self.assertEqual(pick(name, "es"), "Campiña Alta (comarca agraria de Córdoba): olivar 68 %, cereales 14 %, "
                                           "girasol y otras oleaginosas 6 %")
        self.assertEqual(pick(name, "en"), "Campiña Alta (agricultural comarca, Córdoba): olive groves 68%, "
                                           "cereals 14%, sunflower and other oilseeds 6%")
        self.assertEqual(pick(sc.irrigable_name("1408", self.COMARCA), "es"),
                         "Campiña Alta (comarca agraria de Córdoba): 21.000 ha regables, 21 % de su SAU al aire libre")
        secret = sc.crops_name("5101", {"name": "Ceuta", "ha": None, "irrigable": None})
        self.assertEqual(pick(secret, "en"), "Ceuta (agricultural comarca, Ceuta): statistical secret")
        for text in (name, secret, sc.irrigable_name("1408", self.COMARCA)):
            for word in ("comarca agraria", "regables", "secreto", "olivar", "cereales"):
                self.assertNotIn(word, pick(text, "en"))

    def test_the_share_is_a_whole_percent_rounded_half_up_as_the_browser_writes_it(self):
        def share(irrigable):
            return sc.irrigable_share({"ha": {sc.OPEN_AIR: 100000}, "irrigable": irrigable})
        self.assertEqual([share(18500), share(18499), share(400), share(100)], [0.19, 0.18, 0.0, 0.0])
        # Guadix: 13,856 ha on 76,400 is 18.14 %; the hex and the comarca line both say 18 %.
        guadix = {"name": "Guadix", "irrigable": 13856.0, "ha": {sc.OPEN_AIR: 76400}}
        self.assertEqual(round(sc.irrigable_share(guadix) * 100), 18)
        self.assertIn("18 % de su SAU", pick(sc.irrigable_name("1806", guadix), "es"))

    def test_greenhouse_hectares_are_named_apart_and_left_out_of_the_share(self):
        dalias = {"name": "Campo Dalias", "irrigable": 670.0,
                  "ha": {sc.OPEN_AIR: 10003, sc.GARDENS: 0, sc.GREENHOUSE: 20184}}
        self.assertEqual(sc.irrigable_share(dalias), 0.07)
        self.assertEqual(pick(sc.irrigable_name("0405", dalias), "es"),
                         "Campo Dalias (comarca agraria de Almería): 670 ha regables, 7 % de su SAU al aire libre; "
                         "además, 20.184 ha de invernadero, fuera de la cifra")
        self.assertTrue(pick(sc.irrigable_name("0405", dalias), "en").endswith(
            "; plus 20,184 ha under greenhouse, not in the figure"))


def group_index(gid: str) -> int:
    return [g["id"] for g in sc.GROUPS].index(gid)


class LensesTest(unittest.TestCase):
    """lenses() on a world of six cells: two of a Jaén comarca, one of another, a sea cell and two of Ceuta (secret)."""

    WORLD = {"owner": [0, 0, 0, -1, 1, 1], "county": [0, 0, 1, -1, 2, 2], "counties": ["23001", "23002", "51001"]}
    CENSUS = {
        "labels": ALL_LABELS,
        "nation": {"ha": {cc.SAU: 20000, sc.OPEN_AIR: 15500, sc.GARDENS: 0, "1.3.7 Olivar": 3000,
                          "1.1.1 Cereales para grano": 2500, sc.GREENHOUSE: 300}, "irrigable": 2350},
        "comarcas": {
            "2302": {"name": "Campiña", "irrigable": 500.0,
                     "ha": {"1.1.1 Cereales para grano": 2000, sc.GREENHOUSE: 300, sc.OPEN_AIR: 5000}},
            "2301": {"name": "Sierra Mágina", "irrigable": 1850.0,
                     "ha": {"1.3.7 Olivar": 3000, "1.1.1 Cereales para grano": 500, sc.OPEN_AIR: 10000}},
            "5101": {"name": "Ceuta", "ha": None, "irrigable": None},
        },
    }
    AGRARIO = {"comarca_of": {"23001": "2301", "23002": "2302", "51001": "5101"}}
    POINTS = {0: Counter({223: 40, 211: 44}), 1: Counter({223: 40, 211: 44}), 2: Counter({211: 84}),
              4: Counter({111: 84}), 5: Counter({111: 84})}

    def build(self):
        interims = {"ine_censo_cultivos": self.CENSUS, "ine_censo_agrario": self.AGRARIO, "corine": {}}
        with mock.patch.object(sc, "load_interim", side_effect=interims.__getitem__), \
                mock.patch.object(sc, "clc_lookup"), mock.patch.object(sc, "class_points", return_value=self.POINTS), \
                mock.patch("builtins.print"):
            lenses, files = sc.lenses(self.WORLD, None, None)
        for lens in lenses:  # the tooltip lines go in the places_from file; the browser adds them on first open
            self.assertNotIn("names", lens)
            self.assertNotIn("labels", lens)
        return [{**lens, **files[lens["places_from"]]} for lens in lenses]

    def test_values_labels_and_names_follow_the_comarcas_in_code_order(self):
        crops, irrigation = self.build()
        self.assertEqual(crops["values"], [group_index("olive"), group_index("olive"), group_index("cereal"),
                                           None, None, None])
        self.assertEqual(crops["labels"], [[0], [0], [1], None, [2], [2]])
        self.assertEqual([pick(n, "es").split(" (")[0] for n in crops["names"]], ["Sierra Mágina", "Campiña", "Ceuta"])
        self.assertEqual(crops["no_data"], [4, 5])  # Ceuta reads "No data", not "Hardly any crops"
        self.assertEqual([c["ha"] for c in crops["categories"]][group_index("olive")], 3000)
        self.assertEqual(irrigation["values"], [0.19, 0.19, 0.1, None, None, None])
        self.assertEqual((crops["places_from"], irrigation["places_from"]), sc.FILES)
        self.assertEqual(irrigation["labels"], crops["labels"])
        self.assertEqual(len(irrigation["names"]), 3)
        self.assertIn("300 ha de invernadero", pick(irrigation["names"][1], "es"))
        self.assertIn("secreto estadístico", pick(irrigation["names"][2], "es"))

    def test_every_comarca_line_says_the_percent_its_hexes_show(self):
        crops, irrigation = self.build()
        for cell, v in enumerate(irrigation["values"]):
            if v is not None:
                name = pick(irrigation["names"][crops["labels"][cell][0]], "es")
                self.assertIn(f": {round(v * 100)} % ", name.replace("ha regables, ", ": "))


class CheckTest(unittest.TestCase):
    """check() on a tiny map: two Jaén hexes, 20 of Valencia, one of Sevilla, one of A Coruña and a sea cell."""

    FIPS = ["23", "46", "41", "15"]

    def web(self, crops_values=None, drop=None, irrigable_values=None):
        owner = [0, 0] + [1] * 20 + [2, 3, -1]
        ids = [g["id"] for g in sc.GROUPS]
        values = crops_values or ([ids.index("olive")] * 2 + [ids.index("citrus")] * 20
                                  + [ids.index("rice"), ids.index("forage"), None])
        lenses = [{"id": "crops", "categories": [{"id": i} for i in ids], "values": values},
                  {"id": "irrigable", "values": irrigable_values or [0.2] * 24 + [None]}]
        d = Path(tempfile.mkdtemp())
        (d / "lenses.json").write_text(json.dumps({"lenses": [l for l in lenses if l["id"] != drop]}))
        (d / "world.json").write_text(json.dumps({"owner": owner, "states": [{"fips": f} for f in self.FIPS]}))
        return d

    def check(self, web):
        with mock.patch.object(sc, "active", return_value=SimpleNamespace(id="es")):
            return sc.check(web)

    def test_a_split_that_meets_the_anchors_passes(self):
        got = self.check(self.web())
        self.assertEqual([k for k, _ in got], ["PASS"])
        self.assertIn("olive leads in 2 of Jaén's 2 hexes, 20 citrus hexes", got[0][1])

    def test_each_guard_fails(self):
        ids = [g["id"] for g in sc.GROUPS]
        good = [ids.index("olive")] * 2 + [ids.index("citrus")] * 20 + [ids.index("rice"), ids.index("forage"), None]
        cases = {
            "lens irrigable missing": self.web(drop="irrigable"),
            "lens crops: values off land": self.web(crops_values=good[:-1] + [0]),
            "lens irrigable: values off land": self.web(irrigable_values=[0.2] * 25),
            "lens crops: an index out of range": self.web(crops_values=good[:-2] + [len(ids), None]),
            "olive leads in 0 of Jaén's 2 hexes": self.web(crops_values=[0, 0] + good[2:]),
            "only 19 citrus hexes": self.web(crops_values=good[:2] + [0] + good[3:]),
            "no rice hex in Sevilla": self.web(crops_values=good[:22] + [0] + good[23:]),
            "forage does not lead in A Coruña": self.web(crops_values=good[:23] + [0, None]),
        }
        for message, web in cases.items():
            got = self.check(web)
            self.assertTrue(any(k == "FAIL" and message in m for k, m in got), (message, got))

    def test_another_country_has_nothing_to_check(self):
        with mock.patch.object(sc, "active", return_value=SimpleNamespace(id="us")):
            self.assertEqual(sc.check("/nonexistent"), [])


if __name__ == "__main__":
    unittest.main()
