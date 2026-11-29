"""Migration between provinces (DECISIONS E211, E212, F80): the EMCR source (pipeline/sources/es/migraciones.py) on
the fixtures in tests/fixtures/ine_migraciones, and the rules of the builder (pipeline/build/spain_migration.py).

The fixtures are a closed world of three provinces (Madrid 28, Soria 42, Toledo 45): the moves between them are
INE's real 2024 and 2023 counts, and the provinces' interior balances are that world's (arrivals minus departures
among the three), so every check of the source holds as it does over Spain's 52. Their exterior balances are INE's
real 2024 figures, the nationality split and the 2023 balances are made up to add up, and one municipality per
province takes what its province's other municipalities leave. The rates are checked on INE's real 2024 figures."""

import csv
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_migration as B
from pipeline.core.paths import ROOT
from pipeline.sources.es import migraciones as S

FIXTURES = ROOT / "tests" / "fixtures" / "ine_migraciones"
THREE = {"28": ("M", "Madrid"), "42": ("SO", "Soria"), "45": ("TO", "Toledo")}


def process(folder: Path = FIXTURES) -> dict:
    src = S.IneMigraciones()
    with mock.patch.object(S.IneMigraciones, "raw_dir", new_callable=mock.PropertyMock, return_value=folder), \
            mock.patch.object(S, "PROVINCES", THREE):
        return src.process()


def edited(table: int, edit) -> Path:
    """A copy of the fixtures with table's rows passed through edit(row) → row (None drops it)."""
    d = Path(tempfile.mkdtemp())
    for f in FIXTURES.glob("*.csv"):
        shutil.copy(f, d / f.name)
    text = (d / f"{table}.csv").read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(rows[0])
    for r in rows[1:]:
        if (r := edit(r)) is not None:
            w.writerow(r)
    (d / f"{table}.csv").write_text("﻿" + out.getvalue(), encoding="utf-8")
    return d


class SourceTest(unittest.TestCase):
    def test_numbers_with_thousands_separators_and_signs(self):
        self.assertEqual([S.count(v, "x") for v in ("1.394", "-12.993", "0", "", "..")], [1394, -12993, 0, None, None])
        with self.assertRaises(RuntimeError):
            S.count("1,5", "x")

    def test_the_latest_year_in_all_three_tables(self):
        out = process()
        # 69742 has a 2025 row the other two do not: the map takes 2024
        self.assertEqual((out["year"], out["years"]), (2024, [2023, 2024]))
        self.assertIn("2024", out["vintage"])

    def test_origin_rows_and_destination_columns(self):
        f = process()["flows"]
        self.assertEqual((f["45"]["28"], f["28"]["45"], f["28"]["28"]), (14136, 19343, 0))

    def test_province_and_municipal_balances(self):
        out = process()
        self.assertEqual(out["provinces"]["42"], {"internal": {"total": 3, "spanish": -277, "foreign": 280},
                                                  "abroad": {"total": 1394, "spanish": 38, "foreign": 1356}})
        self.assertEqual(out["municipalities"]["42173"], {"internal": -224, "abroad": 685})
        self.assertEqual(out["municipalities"]["42011"], {"internal": 0, "abroad": 0})  # blank in 2023 only

    def test_swapped_origin_and_destination_fail(self):
        swapped = edited(S.FLOWS, lambda r: [r[2], r[3], r[0], r[1], *r[4:]])
        with self.assertRaisesRegex(RuntimeError, "swapped"):
            process(swapped)

    def test_a_blank_in_the_year_fails(self):
        blank = edited(S.MUNICIPAL, lambda r: [*r[:6], ""] if r[2].startswith("42001") and r[5] == "2024" else r)
        with self.assertRaisesRegex(RuntimeError, "without a balance"):
            process(blank)

    def test_municipalities_that_do_not_add_up_fail(self):
        def edit(r):
            if r[2].startswith("42173") and r[5] == "2024" and r[4] == "Saldo exterior":
                return [*r[:6], "686"]
            return r
        with self.assertRaisesRegex(RuntimeError, "abroad balances add up"):
            process(edited(S.MUNICIPAL, edit))

    def test_a_province_outside_spain_fails(self):
        stray = edited(S.PROVINCIAL, lambda r: [r[0], "99 Nowhere", *r[2:]] if r[1].startswith("45") else r)
        with self.assertRaisesRegex(RuntimeError, "outside the 52"):
            process(stray)

    def test_a_province_without_every_destination_fails(self):
        gap = edited(S.FLOWS, lambda r: None if r[1].startswith("42") and r[3].startswith("45") else r)
        with self.assertRaisesRegex(RuntimeError, "every destination"):
            process(gap)


PADRON = {
    "provinces": {"28": {"pop": {"2024": 7001715, "2025": 7137031}}, "42": {"pop": {"2024": 90150, "2025": 90234}}},
    "municipalities": {
        "42173": {"pop": {"2024": 40750, "2025": 41025}}, "42001": {"pop": {"2024": 386, "2025": 287}},
        "42003": {"pop": {"2024": 58, "2025": 65}}, "28079": {"pop": {"2024": 3416771, "2025": 3506730}},
    },
}
MIG = {"municipalities": {"42173": {"internal": -224, "abroad": 685}, "42001": {"internal": -97, "abroad": 1},
                          "42003": {"internal": 8, "abroad": 2}, "28079": {"internal": -18722, "abroad": 73959}}}
NAMES = {"42173": "Soria", "42001": "Abejar", "42003": "Adradas", "28079": "Madrid"}


class RulesTest(unittest.TestCase):
    def test_rates_per_1000_over_the_mean_padron(self):
        # INE's real 2024 interior balances with other provinces: Madrid −12,993, Soria −589
        res = B.residents(PADRON, ["28", "42"], 2024)
        self.assertEqual(res, {"28": 7069373.0, "42": 90192.0})
        self.assertAlmostEqual(-12993 * 1000 / res["28"], -1.84, places=2)
        self.assertAlmostEqual(-589 * 1000 / res["42"], -6.53, places=2)

    def test_a_missing_padron_year_fails(self):
        with self.assertRaisesRegex(RuntimeError, "Padrón of 1 January 2025 and 2026"):
            B.residents(PADRON, ["28"], 2025)

    def test_large_municipalities_alone_and_the_rest_pooled_with_signs(self):
        units, index = B.units_of(MIG, PADRON, NAMES, 2024)
        own = {u["code"]: u for u in units if u["code"]}
        self.assertEqual(sorted(own), ["28079", "42173"])
        rest = [u for u in units if u["code"] is None]
        self.assertEqual(len(rest), 1)  # Madrid's only municipality here is large: no rest
        # Abejar −97 and Adradas +8: the rest's balance is their signed sum, and so are its residents
        self.assertEqual(rest[0] | {}, {"code": None, "name": None, "province": "42", "internal": -89, "abroad": 3,
                                        "residents": round((386 + 287) / 2 + (58 + 65) / 2)})
        self.assertEqual(index["42001"], index["42003"])
        self.assertEqual(own["42173"]["residents"], 40888)
        self.assertAlmostEqual(B.rate(own["42173"], "internal"), -224 * 1000 / 40888)

    def test_the_cut_off_is_the_padron_of_1_january(self):
        padron = {**PADRON, "municipalities": {**PADRON["municipalities"], "42001": {"pop": {"2024": 5000, "2025": 4000}}}}
        units, _ = B.units_of(MIG, padron, NAMES, 2024)
        self.assertIn("42001", [u["code"] for u in units])

    def test_hexes_list_their_units_by_residents(self):
        geoids = ["42173", "42001", "42003", "28079"]
        index = {"42173": 0, "42001": 1, "42003": 1, "28079": 2}
        weights = [[(0, 100.0), (1, 30.0), (2, 40.0)], [(1, 20.0), (2, 25.0)], [], [(3, 9.0), (0, 1.0)]]
        self.assertEqual(B.cell_units(weights, geoids, index), [[0, 1], [1], None, [2, 0]])

    def test_one_symmetric_scale_for_both_rate_lenses(self):
        owner = [0, 0, 0, -1]
        # |v| on land over both lenses: 0.5, 1, 2, 3.04, 12.3 (the sea's 99 and 50 left out); the 98th percentile of five
        # is the fourth, 3.04, rounded up: 12.3 is drawn at the end colour
        dom = B.shared_domain([[1.0, -2.0, 3.04, 99.0], [-12.3, 0.5, None, 50.0]], owner)
        self.assertEqual(dom, [-3.1, 3.1])

    def test_signed_texts(self):
        self.assertEqual(B.signed(-12993), {"es": "−12.993", "en": "−12,993"})
        self.assertEqual(B.signed(1394.4, 1), {"es": "+1394,4", "en": "+1,394.4"})
        self.assertEqual(B.signed(0), {"es": "0", "en": "0"})


def doc_of(flows: list[list[int]], units=None, cells=None, values=None) -> dict:
    n = len(flows)
    provinces = []
    for i in range(n):
        inn, out = sum(row[i] for row in flows), sum(flows[i])
        provinces.append({"fips": f"{i:02d}", "in": inn, "out": out, "residents": 1000,
                          "internal": {"total": inn - out, "spanish": inn - out, "foreign": 0},
                          "abroad": {"total": 5, "spanish": 2, "foreign": 3}})
    units = units or [{"code": "00001", "name": "A", "province": "00", "internal": -2, "abroad": 5, "residents": 1000}]
    cells = cells if cells is not None else [[0], None]
    values = values if values is not None else [-2.0, None]
    lens = {"domain": [-10, 10], "values": values}
    return {"provinces": provinces, "flows": flows, "units": units, "cell_units": cells,
            "lenses": {"migration_internal": lens, "migration_abroad": {"domain": [-10, 10], "values": [5.0, None]}}}


class CheckTest(unittest.TestCase):
    OWNER = [0, -1]

    def errors(self, doc):
        with mock.patch.object(B, "PROVINCES", {"00": None, "01": None, "02": None}):
            return B.shape_errors(doc, self.OWNER)

    def test_a_good_file(self):
        self.assertEqual(self.errors(doc_of([[0, 5, 1], [2, 0, 0], [4, 3, 0]])), [])

    def test_a_broken_row_sum(self):
        doc = doc_of([[0, 5, 1], [2, 0, 0], [4, 3, 0]])
        doc["provinces"][0]["out"] += 1
        self.assertTrue(any("row or column sum" in e for e in self.errors(doc)))

    def test_moves_from_a_province_to_itself(self):
        self.assertTrue(any("diagonal" in e for e in self.errors(doc_of([[1, 5, 1], [2, 0, 0], [4, 3, 0]]))))

    def test_a_matrix_of_the_wrong_size(self):
        self.assertTrue(any("is not 3×3" in e for e in self.errors(doc_of([[0, 1], [1, 0]]))))

    def test_a_hex_whose_one_unit_has_another_rate(self):
        doc = doc_of([[0, 5, 1], [2, 0, 0], [4, 3, 0]], values=[-2.3, None])
        self.assertTrue(any("not that unit's rate" in e for e in self.errors(doc)))

    def test_nulls_on_land_values_at_sea_and_lopsided_scales(self):
        doc = doc_of([[0, 5, 1], [2, 0, 0], [4, 3, 0]], values=[None, 1.0])
        doc["lenses"]["migration_abroad"]["domain"] = [-5, 10]
        errs = self.errors(doc)
        for what in ("land hexes without a value", "values off land", "not symmetric"):
            self.assertTrue(any(what in e for e in errs), (what, errs))

    def test_a_unit_index_out_of_range(self):
        self.assertTrue(any("out of range" in e for e in self.errors(doc_of([[0, 5, 1], [2, 0, 0], [4, 3, 0]],
                                                                             cells=[[3], None]))))


if __name__ == "__main__":
    unittest.main()
