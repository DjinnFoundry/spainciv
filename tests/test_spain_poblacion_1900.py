"""The censuses of 1900-1991 on today's hexes (pipeline/build/spain_poblacion_1900.py; DECISIONS A352, E662-E664):
the units of each census on synthetic changes, the spreading over the hexes, the lens's ratio, domain and tooltip
lines, and the checks."""

import unittest

from pipeline.build import spain_poblacion_1900 as S


def muni(name, derecho, hecho=None):
    return {"name": name, "derecho": {str(y): v for y, v in derecho.items()},
            "hecho": {str(y): v for y, v in (hecho or {}).items()}}


def ev(code, kind, field, others, between):
    return {"code": code, "kind": kind, field: others, "effective": None, "between_censuses": between, "url": ""}


class UnitsTest(unittest.TestCase):
    MUNIS = {
        "01001": muni("Uno", {1900: 100, 1991: 150}),
        "01002": muni("Dos", {1900: 50, 1991: 40}),
        "01500": muni("Absorbido", {1900: 30}),  # gone into 01001 between 1940 and 1950
        "01501": muni("Bajo el embalse", {1900: 20}),  # gone under a reservoir
        "01003": muni("Tres", {1900: 60}),  # merged with 01004 into 01901 in 1970-1981
        "01004": muni("Cuatro", {1900: 40}),
        "01901": muni("Tres y Cuatro", {1991: 90}),
        "01005": muni("Madre", {1900: 80, 1991: 70}),
        "01006": muni("Hija", {1991: 30}),  # split from 01005 in 1900-1910
        "01007": muni("Viejo código", {1900: 10}),  # recoded across provinces as 02900 in 1950-1960
        "02900": muni("Código nuevo", {1991: 12}, {1991: 13}),
        "01008": muni("Cede", {1900: 25, 1991: 20}),  # a part of it moved to 01009 in 1950-1960
        "01009": muni("Recibe", {1900: 15, 1991: 30}),
        "01010": muni("Solo de hecho", {}, {1900: 9, 1991: 8}),
    }
    EVENTS = [
        ev("01500", "absorbed", "into", ["01001"], [1940, 1950]),
        ev("01501", "gone", "into", [], [1950, 1960]),
        ev("01003", "merged", "into", ["01901"], [1970, 1981]),
        ev("01004", "merged", "into", ["01901"], [1970, 1981]),
        ev("01901", "merged", "from", ["01003", "01004"], [1970, 1981]),
        ev("01006", "split", "from", ["01005"], [1900, 1910]),
        ev("01007", "recoded", "into", ["02900"], [1950, 1960]),
        # Today's 01011 split from 01002 after 2021 (a yearly page's date of effect).
        {"code": "01011", "kind": "split", "from": ["01002"], "effective": "2023-12-22", "between_censuses": None,
         "url": ""},
    ]
    TRANSFERS = [{"code": "01008", "other": "01009", "between_censuses": [1950, 1960]}]
    CURRENT = ["01001", "01002", "01005", "01006", "01008", "01009", "01010", "01011", "01901", "02900"]

    def made(self, year):
        return S.census_units(self.MUNIS, self.CURRENT, self.EVENTS, self.TRANSFERS, year)

    def by_current(self, made):
        return {tuple(u["current"]): (u["codes"], u["pop"]) for u in made["units"]}

    def test_1900(self):
        made = self.made(1900)
        units = self.by_current(made)
        self.assertEqual(units[("01001",)], (["01001", "01500"], 130))  # absorption through a code gone since
        self.assertEqual(units[("01002", "01011")], (["01002"], 50))  # split after 2021
        self.assertEqual(units[("01005", "01006")], (["01005"], 80))  # split after 1900
        self.assertEqual(units[("01901",)], (["01003", "01004"], 100))  # merger
        self.assertEqual(units[("02900",)], (["01007"], 10))  # recoded across provinces
        self.assertEqual(units[("01008", "01009")], (["01008", "01009"], 40))  # a transfer after 1900 joins them
        self.assertEqual(units[("01010",)], (["01010"], 9))  # hecho where derecho is missing
        self.assertEqual(made["hecho"], ["01010"])
        self.assertEqual(made["left_out"], [{"code": "01501", "name": "Bajo el embalse", "pop": 20}])
        self.assertEqual(made["joined"], 1)
        self.assertEqual(made["no_unit"], [])

    def test_1991(self):
        made = self.made(1991)
        units = self.by_current(made)
        self.assertEqual(units[("01008",)], (["01008"], 20))  # the transfer was before this census
        self.assertEqual(units[("01009",)], (["01009"], 30))
        self.assertEqual(units[("01005",)], (["01005"], 70))
        self.assertEqual(units[("02900",)], (["02900"], 12))  # derecho before hecho
        self.assertEqual(made["joined"], 0)


class HexesTest(unittest.TestCase):
    # Three cells: unit A (two municipalities of today) over cells 0 and 1, unit B over cells 1 and 2.
    COUNTIES = ["01001", "01002", "01003"]
    WEIGHTS = [[(0, 60.0)], [(0, 20.0), (1, 20.0), (2, 10.0)], [(2, 90.0)]]
    UNITS = [{"codes": ["01001", "01002"], "current": ["01001", "01002"], "pop": 50},
             {"codes": ["01003"], "current": ["01003"], "pop": 200}]

    def test_conservation_and_ratio(self):
        parts = S.unit_parts(self.UNITS, self.COUNTIES, self.WEIGHTS)
        self.assertAlmostEqual(parts[0][0], 60 / 100)
        self.assertAlmostEqual(parts[1][2], 90 / 100)
        then = S.hex_people(self.UNITS, parts, 3)
        self.assertAlmostEqual(sum(then), 250)
        self.assertEqual(sum(S.rounded(then, [0, 1, 2])), 250)
        today = S.hex_people([{**self.UNITS[0], "pop": 100}, {**self.UNITS[1], "pop": 100}], parts, 3)
        r = S.ratios(today, then)
        self.assertEqual(r[0], 2.0)  # 100 now ÷ 50 in 1900, the same on every hex of the unit
        self.assertEqual(r[2], 0.5)
        self.assertAlmostEqual(r[1], round((40 + 10) / (20 + 20), 2))

    def test_domain_is_symmetric_on_a_log_scale(self):
        lo, hi = S.log_domain([0.3, 1, 2, 5, 0.9, 7.9])
        self.assertEqual(hi, 8)
        self.assertEqual(lo * hi, 1)


class TextTest(unittest.TestCase):
    MUNIS = {"28038": muni("Cercedilla", {1900: 1122}), "28079": muni("Madrid", {1900: 540109}),
             "28501": muni("Aravaca", {1900: 756}), "03014": muni("Alicante", {1900: 50495})}

    def test_one_municipality(self):
        u = {"codes": ["28038"], "current": ["28038"], "pop": 1122}
        line = S.unit_line(u, self.MUNIS, {"28038": "Cercedilla"}, {"28038": 7315}, 2025)
        self.assertEqual(line["es"], "Cercedilla: 1122 habitantes en 1900, 7315 en 2025 (6,5 veces)")
        self.assertEqual(line["en"], "Cercedilla: 1,122 residents in 1900, 7,315 in 2025 (6.5 times)")

    def test_absorbed_ones_are_named(self):
        u = {"codes": ["28079", "28501"], "current": ["28079"], "pop": 540865}
        line = S.unit_line(u, self.MUNIS, {"28079": "Madrid"}, {"28079": 3527924}, 2025)
        self.assertTrue(line["es"].startswith("Madrid, con Aravaca (municipios en 1900): 540.865 habitantes en 1900"))
        self.assertTrue(line["en"].startswith("Madrid, with Aravaca (municipalities in 1900): 540,865 residents"))

    def test_a_split_names_the_one_of_1900(self):
        u = {"codes": ["03014"], "current": ["03014", "03050"], "pop": 50495}
        line = S.unit_line(u, self.MUNIS, {"03014": "Alacant/Alicante", "03050": "El Campello"},
                           {"03014": 360000, "03050": 30000}, 2025)
        self.assertTrue(line["es"].startswith("Alacant/Alicante, El Campello (un solo municipio en 1900: Alicante): "))
        self.assertTrue(line["es"].endswith("(7,7 veces)"))

    def test_fewer_than_one(self):
        self.assertEqual(S.ratio_decimals(0.25), 2)
        self.assertEqual(S.ratio_decimals(6.5), 1)


class CheckTest(unittest.TestCase):
    def test_a_province_gap(self):
        censos = {"municipalities": {"28079": muni("Madrid", {1900: 540109}, {1900: 539835})},
                  "provinces": {"28": {"derecho": {"1900": 540109}, "hecho": {"1900": 539836}}}}
        self.assertEqual(S.reconcile(censos), ["28 hecho 1900: municipalities 539,835, province 539,836"])

    def test_hexes_that_do_not_hold_the_placed_units(self):
        owner = [0, -1, 0]
        doc = {"cells": [0, 2], "years": list(S.YEARS), "scenario": "1900",
               "pop": {str(y): [5, 5] for y in S.YEARS}, "placed": {str(y): 10 for y in S.YEARS},
               "spain_pop": {str(y): 12 for y in S.YEARS}, "left_out": {str(y): [] for y in S.YEARS}}
        self.assertEqual(S.problems(doc, owner), [])
        doc["pop"]["1950"] = [5, 4]
        self.assertEqual(S.problems(doc, owner), ["pop 1950: the hexes hold 9, the placed units 10"])
        doc["pop"]["1950"] = [5, 5]
        doc["left_out"]["1900"] = [{"code": "01501", "name": "x", "pop": 3}]
        self.assertEqual(len(S.problems(doc, owner)), 1)  # 10 placed + 3 left out > Spain's 12


if __name__ == "__main__":
    unittest.main()
