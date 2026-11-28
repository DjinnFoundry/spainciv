"""The crops and irrigation lenses: the split of each comarca's hectares over its hexes (pipeline/build/spain_crops.py)."""

import unittest
from collections import Counter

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


if __name__ == "__main__":
    unittest.main()
