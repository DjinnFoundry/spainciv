"""The Censo Agrario 2020 crop and irrigation tables (pipeline/sources/es/censo_cultivos.py), on small samples of the
real exports (tests/fixtures/ine_51128_sample.csv and ine_51131_sample.csv: UTF-8 with BOM, CRLF, Spanish numbers)."""

import unittest
from unittest import mock

from pipeline.core.paths import ROOT
from pipeline.sources.es import censo_cultivos as cc
from pipeline.sources.es.ine import read_rows

FIXTURES = ROOT / "tests" / "fixtures"


class SourceTest(unittest.TestCase):
    def test_parse_sau_keeps_the_rows_of_all_holdings_and_the_labels_as_ine_writes_them(self):
        labels, nation, comarcas, names = cc.parse_sau(read_rows(FIXTURES / "ine_51128_sample.csv"))
        self.assertIn("1.1.5.3. Tabaco", labels)  # INE's irregular numbering, kept as it is
        self.assertEqual(labels[0], "SAU")
        self.assertEqual(nation["SAU"], 23913682)  # "23.913.682": Spanish thousands points
        self.assertEqual(nation["1.3.7 Olivar"], 2464420)
        self.assertEqual(sorted(comarcas), ["2301", "5101"])  # no community or province rows
        self.assertEqual(names["2301"], "Sierra Morena")
        self.assertEqual(comarcas["2301"]["1.3.7 Olivar"], 32779)  # all holdings, not those under 1 ha
        self.assertIsNone(comarcas["5101"]["SAU"])  # Ceuta: ".."

    def test_parse_irrigable_reads_decimal_commas_and_secrets(self):
        nation, comarcas = cc.parse_irrigable(read_rows(FIXTURES / "ine_51131_sample.csv"))
        self.assertEqual(nation, 3515319.07)
        self.assertEqual(comarcas, {"2301": 13394.65, "5101": None})

    def test_tidy_drops_zeros_marks_secrets_and_checks_the_total(self):
        labels, nation, comarcas, names = cc.parse_sau(read_rows(FIXTURES / "ine_51128_sample.csv"))
        irrigable_nation, irrigable = cc.parse_irrigable(read_rows(FIXTURES / "ine_51131_sample.csv"))
        with self.assertRaisesRegex(RuntimeError, "only 2 comarcas"):
            cc.tidy(labels, nation, comarcas, names, irrigable_nation, irrigable)
        with mock.patch.object(cc, "MIN_COMARCAS", 2), self.assertRaisesRegex(RuntimeError, "add up to"):
            cc.tidy(labels, nation, comarcas, names, irrigable_nation, irrigable)  # one comarca is not Spain
        spain = {**nation, "SAU": comarcas["2301"]["SAU"]}
        with mock.patch.object(cc, "MIN_COMARCAS", 2):
            out = cc.tidy(labels, spain, comarcas, names, irrigable_nation, irrigable)
        self.assertEqual(out["comarcas"]["5101"], {"name": "Ceuta", "ha": None, "irrigable": None})
        self.assertNotIn("1.1.1.7 Arroz", out["comarcas"]["2301"]["ha"])  # 0 ha
        self.assertEqual(out["_files"], ["51128.csv", "51131.csv"])


if __name__ == "__main__":
    unittest.main()
