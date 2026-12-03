"""INE's Continuous Population Statistics by province (pipeline/sources/es/ine_ecp.py): the series names matched to
provinces, an unknown name, a wrong date and the sum check, on an excerpt of table 56945 (Spain, A Coruña, Madrid and
Soria on 1 January 2026, tests/fixtures/ine_ecp/56945_excerpt.json) filled up to the 52 provinces."""

import copy
import json
import unittest
from datetime import date
from pathlib import Path

from pipeline.sources.es import ine_ecp as P
from pipeline.sources.es.provinces import PROVINCES

EXCERPT = json.loads((Path(__file__).parent / "fixtures/ine_ecp/56945_excerpt.json").read_text(encoding="utf-8"))
FILL = 1000  # each province the excerpt lacks


def full(series=None):
    """The excerpt with every other province at FILL and Spain as the sum of the 52."""
    series = copy.deepcopy(series or EXCERPT)
    have = {P.province_of(s["Nombre"]) for s in series} - {None}
    template = next(s for s in series if P.province_of(s["Nombre"]))
    for code in sorted(set(PROVINCES) - have):
        s = copy.deepcopy(template)
        s["Nombre"] = f"Total. Todas las edades. {PROVINCES[code][1]}. Población. Número. "
        s["Data"][0]["Valor"] = float(FILL)
        series.append(s)
    spain = next(s for s in series if P.province_of(s["Nombre"]) is None)
    spain["Data"][0]["Valor"] = float(sum(s["Data"][0]["Valor"] for s in series if s is not spain))
    return series


class EcpTest(unittest.TestCase):
    def test_names_match_provinces(self):
        self.assertEqual(P.province_of("Total. Todas las edades. Coruña, A. Población. Número. "), "15")
        self.assertEqual(P.province_of("Total. Todas las edades. Balears, Illes. Población. Número. "), "07")
        self.assertEqual(P.province_of("Total. Todas las edades. Araba/Álava. Población. Número. "), "01")
        self.assertIsNone(P.province_of("Total Nacional. Todas las edades. Total. Población. Número. "))

    def test_parse(self):
        out = P.parse(full(), date(2026, 1, 1))
        self.assertEqual((out["date"], out["label"]), ("2026-01-01", "Definitivo"))
        self.assertEqual((out["provinces"]["28"], out["provinces"]["42"], out["provinces"]["15"]), (7162167, 90923, 1143732))
        self.assertEqual(out["spain"], sum(out["provinces"].values()))
        self.assertEqual(len(out["provinces"]), 52)

    def test_an_unknown_name_fails(self):
        s = full()
        s[1]["Nombre"] = "Total. Todas las edades. Soriana. Población. Número. "
        with self.assertRaisesRegex(ValueError, "unknown series"):
            P.parse(s)

    def test_a_wrong_date_fails(self):
        s = full()
        s[2]["Data"][0]["Fecha"] = "2025-10-01T00:00:00.000+02:00"
        with self.assertRaisesRegex(ValueError, "not 2026-01-01"):
            P.parse(s)
        with self.assertRaisesRegex(ValueError, "not 2027-01-01"):
            P.parse(full(), date(2027, 1, 1))

    def test_spain_must_be_the_sum(self):
        s = full()
        s[0]["Data"][0]["Valor"] += 1
        with self.assertRaisesRegex(ValueError, "add up to"):
            P.parse(s)

    def test_the_excerpt_alone_is_not_the_52(self):
        with self.assertRaisesRegex(ValueError, "not the 52"):
            P.parse(EXCERPT)

    def test_the_fetch_asks_for_the_edition_s_first_of_january(self):
        self.assertIn(f"date={P.YEAR}0101", P.URL)
        self.assertEqual(P.YEAR, int(P.EDITION[:4]))


if __name__ == "__main__":
    unittest.main()
