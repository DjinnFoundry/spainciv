"""The land classification lenses and advisor file (pipeline/build/spain_zoning.py, DECISIONS E275–E277) on a tiny
synthetic grid and hand-made SIU data: hex shares, the half-the-land rule, the age through largest_part, the build
guards and every failure path of check."""

import unittest

from pipeline.build import spain_zoning as sz
from pipeline.build.spain_land import largest_part
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(radius=10.0, cols=2, rows=1)  # cell centres at x = 0 and 17.32; the edge between them at 8.66
HEX_KM2 = 1.5 * 3 ** 0.5 * 100  # 259.8


def box(x0, x1, y0, y1):
    """A clockwise ring in lon/lat order for an identity projection (x, y)."""
    return [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]


def feat(cls, ring, km2, code="28079"):
    return {"code": code, "class": cls, "area_km2": km2, "rings": [ring]}


NATION = {"urbano_consolidado": 2.058, "urbano_no_consolidado": 0.243, "urbanizable_delimitado": 1.041,
          "urbanizable_no_delimitado": 0.854, "no_urbanizable": 95.711, "sistemas_generales": 0.319, "km2": 414420.0}


class HexSharesTest(unittest.TestCase):
    def cells(self, features):
        return sz.class_cells(features, lambda x, y: (x, y), GRID, step_km=0.5)

    def test_classes_group_and_share_by_hex(self):
        # Cell 0: 20 km² urbano consolidado, 10 km² no consolidado, 170 km² no urbanizable; all inside x < 8.
        cells = self.cells([feat("urbano_consolidado", box(-4, 1, -2, 2), 20.0),
                            feat("urbano_no_consolidado", box(1, 3.5, -2, 2), 10.0),
                            feat("no_urbanizable", box(-8, 8, -6.5, 6.5), 170.0),
                            feat("urbanizable_delimitado", box(14, 20, -2, 2), 24.0)])
        self.assertAlmostEqual(sum(cells[0].values()), 200.0)
        self.assertAlmostEqual(cells[0]["urbano"], 30.0)
        land = [HEX_KM2, HEX_KM2]
        urban = sz.hex_shares(cells, land, [0, 0], "urbano")
        self.assertEqual(urban[0], 0.15)
        self.assertIsNone(urban[1])  # 24 km² classified of 260: less than half the land

    def test_half_the_land_rule_and_sea_cells(self):
        cells = [{"urbano": 60.0, "no_urbanizable": 70.0}, {"urbano": 50.0, "no_urbanizable": 79.0}]
        self.assertEqual(sz.hex_shares(cells, [259.8, 259.8], [0, 0], "urbano"), [round(60 / 130, 4), None])
        self.assertEqual(sz.hex_shares(cells, [259.8, 259.8], [-1, 0], "urbano"), [None, None])  # sea

    def test_spain_totals_over_the_hexes_with_a_value(self):
        cells = [{"urbano": 2.0, "urbanizable": 2.0, "no_urbanizable": 96.0}, {"urbano": 50.0}]
        got = sz.spain_totals(cells, [0.02, None])
        self.assertEqual((got["urbano"], got["urbanizable"], got["no_urbanizable"]), (2.0, 2.0, 96.0))  # hex 1 left out
        with self.assertRaisesRegex(RuntimeError, "drift"):  # 2.0 % against the published 2.301 %
            sz.check_totals(got, NATION)

    def test_check_totals_fails_beyond_the_tolerance(self):
        sz.check_totals({"urbano": 2.2, "urbanizable": 1.9}, NATION)
        with self.assertRaisesRegex(RuntimeError, "drift"):
            sz.check_totals({"urbano": 2.6, "urbanizable": 1.9}, NATION)


class GuardsTest(unittest.TestCase):
    def test_a_null_hex_mostly_in_mapped_municipalities_fails(self):
        samples = [[0, 0, 0, 0, 0, 0, 1], [0, 0, 0, 0, 1, 1, 1], [1, 1, 1, 1, 1, 1, 1]]
        covered = [True, False]
        sz.check_covered([0.1, None, None], samples, covered, [0, 0, 0])  # 4 of 7 covered: allowed
        with self.assertRaisesRegex(RuntimeError, "1 land hexes"):
            sz.check_covered([None, None, None], samples, covered, [0, 0, 0])
        sz.check_covered([None, None, None], samples, covered, [-1, 0, 0])  # the sea is not checked


class PlanAgeTest(unittest.TestCase):
    def test_years_from_the_list_snapshot_and_largest_part(self):
        plans = {"28079": {"figure": "plan_general", "year": 1997}, "44001": {"figure": "sin_planeamiento",
                                                                              "year": None}}
        year, ages = sz.plan_years(plans, "2026-11-18")
        self.assertEqual((year, ages), (2026, {"28079": 29, "44001": None}))
        geoids = ["28079", "44001"]
        weights = [[(0, 10.0), (1, 500.0)], [(1, 50.0)], []]
        # The hex goes with the municipality with most residents that has a plan; without one, null.
        self.assertEqual(largest_part([ages[g] for g in geoids], weights), [29, None, None])


class PlanMismatchTest(unittest.TestCase):
    SIU = {
        "features": [feat("no_urbanizable", box(0, 1, 0, 1), 1.0, code) for code in ("02012", "50297", "28079")],
        "municipalities": {
            "02012": {"plan": "Normas Subsidiarias (1983)", "plan_year": 1983},  # Balazote: a Plan General since
            "50297": {"plan": "Plan General (2008)", "plan_year": 2008},  # Zaragoza: a texto refundido of 2025
            "28079": {"plan": "Plan General (1997)", "plan_year": 1997},
            "12075": {"plan": None, "plan_year": None},  # no map: not counted
        },
        "plans": {"02012": {"figure": "plan_general", "year": 2026}, "50297": {"figure": "plan_general", "year": 2025},
                  "28079": {"figure": "plan_general", "year": 1997}, "12075": {"figure": "plan_general", "year": 2015}},
    }

    def test_counts_the_mapped_municipalities_whose_drawn_plan_is_not_the_one_in_force(self):
        self.assertEqual(sz.plan_mismatch(self.SIU), {"municipalities": 2, "newer": 2, "of": 3})

    def test_a_different_type_of_plan_counts_and_an_older_plan_in_force_is_not_newer(self):
        siu = self.SIU | {"plans": self.SIU["plans"] | {"28079": {"figure": "normas_subsidiarias", "year": 1997},
                                                         "50297": {"figure": "plan_general", "year": 2008},
                                                         "02012": {"figure": "normas_subsidiarias", "year": 1980}}}
        self.assertEqual(sz.plan_mismatch(siu), {"municipalities": 2, "newer": 0, "of": 3})

    def test_the_lens_texts_state_the_count(self):
        on_map, on_age = sz.mismatch_texts({"municipalities": 761, "newer": 485, "of": 5951})
        self.assertIn("En 761 de los 5951 municipios con mapa", on_map["es"])
        self.assertIn("in 485 the one in force is more recent", on_map["en"])
        self.assertIn("En 761 de los 5951 municipios con mapa", on_age["es"])
        self.assertIn("texto refundido", on_age["en"])


def lenses(urban=(0.1, None), zoned=(0.02, None), age=(29, None), nat_urban=0.023, nat_zoned=0.019):
    return {"suelo_urbano": {"values": list(urban), "national": nat_urban},
            "suelo_urbanizable": {"values": list(zoned), "national": nat_zoned},
            "plan_age": {"values": list(age)}}


def doc(**over):
    base = {
        "classes": [{"id": "urbano", "share": 0.02301}, {"id": "urbanizable", "share": 0.01895},
                    {"id": "no_urbanizable", "share": 0.95711}, {"id": "sistemas_generales", "share": 0.00319}],
        "coverage": {"municipalities": 2, "of": 3, "population_share": 0.98, "area_share": 0.8},
        "provinces": {"28": {"municipalities": 1, "of": 2}, "44": {"municipalities": 1, "of": 1}},
        "plans": {"figures": {"plan_general": 1, "normas_subsidiarias": 1, "delimitacion": 0, "sin_planeamiento": 1},
                  "decades": {"1990": 1, "2000": 1}, "median_year": 1997, "snapshot": "2026-11-18",
                  "mismatch": {"municipalities": 1, "newer": 1, "of": 2}},
        "updated": {"first": 2010, "median": 2022, "last": 2026},
    }
    return base | over


def levels(out):
    return [level for level, _ in out]


class CheckTest(unittest.TestCase):
    def test_a_good_build_passes(self):
        self.assertEqual(set(levels(sz.check_doc(doc(), lenses()))), {"PASS"})

    def test_a_share_out_of_range_fails(self):
        self.assertIn("FAIL", levels(sz.check_doc(doc(), lenses(urban=(1.2, None)))))
        self.assertIn("FAIL", levels(sz.check_doc(doc(), lenses(zoned=(-0.1, None)))))

    def test_an_age_below_zero_or_before_1960_fails(self):
        self.assertIn("FAIL", levels(sz.check_doc(doc(), lenses(age=(-1, None)))))
        self.assertIn("FAIL", levels(sz.check_doc(doc(), lenses(age=(67, None)))))  # 2026 − 67 = 1959
        self.assertNotIn("FAIL", levels(sz.check_doc(doc(), lenses(age=(66, None)))))

    def test_coverage_that_does_not_add_up_fails(self):
        self.assertIn("FAIL", levels(sz.check_doc(doc(coverage={"municipalities": 3, "of": 3,
                                                                "population_share": 0.98, "area_share": 0.8}),
                                                  lenses())))
        plans = doc()["plans"] | {"decades": {"1990": 3}}  # 3 dated plans, but only 2 municipalities have one
        self.assertIn("FAIL", levels(sz.check_doc(doc(plans=plans), lenses())))

    def test_a_mismatch_or_update_years_that_do_not_hold_fail(self):
        plans = doc()["plans"]
        for mismatch in ({"municipalities": 1, "newer": 1, "of": 3}, {"municipalities": 3, "newer": 1, "of": 2},
                         {"municipalities": 1, "newer": 2, "of": 2}):
            self.assertIn("FAIL", levels(sz.check_doc(doc(plans=plans | {"mismatch": mismatch}), lenses())))
        for updated in ({"first": 2023, "median": 2022, "last": 2026}, {"first": 2010, "median": 2022, "last": 2027}):
            self.assertIn("FAIL", levels(sz.check_doc(doc(updated=updated), lenses())))

    def test_spains_figure_must_be_the_published_row(self):
        self.assertIn("FAIL", levels(sz.check_doc(doc(), lenses(nat_urban=0.0220))))

    def test_missing_lenses_fail(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sz, "active") as act:
            act.return_value.id = "es"
            Path(tmp, "lenses.json").write_text(json.dumps({"lenses": [{"id": "suelo_urbano", "values": []}]}))
            self.assertEqual(levels(sz.check(tmp)), ["FAIL"])
            act.return_value.id = "us"
            self.assertEqual(sz.check(tmp), [])


if __name__ == "__main__":
    unittest.main()
