"""The Wikidata answer of the Unciv mod's buildable wonders (pipeline/sources/es/wikidata_maravillas.py), on rows
trimmed from the real answer of 2026-12-01: the Tower of Hercules (a century), the Mosque-Cathedral of Córdoba (two
coordinates) and the Guggenheim Museum Bilbao (a deprecated year next to its normal day)."""

import json
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import wikidata_maravillas as wm

FIXTURE = Path(__file__).parent / "fixtures" / "wikidata_maravillas"


def rows() -> list[dict]:
    return json.loads((FIXTURE / wm.FILE).read_text())["results"]["bindings"]


class WikidataMaravillasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = wm.items(rows())

    def test_labels_and_aliases_in_both_languages(self):
        tower = self.items["Q245151"]
        self.assertEqual(tower["labels"], {"es": "Torre de Hércules", "en": "Tower of Hercules"})
        self.assertIn("Faro de Brigantia", tower["aliases"]["es"])
        self.assertEqual(self.items["Q33200"]["labels"]["en"], "Mosque-Cathedral of Cordoba")
        self.assertIn("Mezquita de Córdoba", self.items["Q33200"]["aliases"]["es"])
        self.assertEqual(self.items["Q33200"]["aliases"]["en"], [])  # no English alias: an empty list, not missing

    def test_the_deprecated_statement_never_counts(self):
        # Wikidata keeps a deprecated "1997" (year precision) next to the normal 1997-10-18: the normal one wins even
        # though the deprecated one is earlier.
        self.assertEqual(self.items["Q179199"]["inception"], {"year": 1997, "precision": 11})

    def test_the_precision_is_kept(self):
        self.assertEqual(self.items["Q245151"]["inception"], {"year": 100, "precision": 7})  # 1st century
        self.assertEqual(self.items["Q33200"]["inception"], {"year": 786, "precision": 9})

    def test_several_coordinates_come_sorted(self):
        self.assertEqual(self.items["Q33200"]["coords"], [[-4.77972, 37.87919], [-4.77934, 37.87887]])
        reversed_rows = list(reversed(rows()))
        self.assertEqual(wm.items(reversed_rows)["Q33200"]["coords"], self.items["Q33200"]["coords"])

    def test_best_rank_then_earliest(self):
        statements = {("NormalRank", "1500-01-01T00:00:00Z", 9), ("NormalRank", "1400-01-01T00:00:00Z", 9),
                      ("PreferredRank", "1600-01-01T00:00:00Z", 9), ("DeprecatedRank", "1000-01-01T00:00:00Z", 9)}
        self.assertEqual(wm.best_inception(statements), {"year": 1600, "precision": 9})
        statements = {s for s in statements if s[0] != "PreferredRank"}
        self.assertEqual(wm.best_inception(statements), {"year": 1400, "precision": 9})
        self.assertIsNone(wm.best_inception({("DeprecatedRank", "1000-01-01T00:00:00Z", 9)}))

    def test_years_before_the_common_era_are_astronomical_in_the_query_service(self):
        self.assertEqual(wm.year("+1882-03-19T00:00:00Z"), 1882)
        self.assertEqual(wm.year("+0001-01-01T00:00:00Z"), 1)
        self.assertEqual(wm.year("+0000-01-01T00:00:00Z"), -1)  # 1 BC
        self.assertEqual(wm.year("-0099-01-01T00:00:00Z"), -100)  # 100 BC
        self.assertEqual(wm.year("-0500-01-01T00:00:00Z"), -501)

    def test_process_needs_every_item(self):
        with mock.patch.object(wm.WikidataMaravillas, "raw_dir", FIXTURE), \
                mock.patch.object(wm, "read_manifest", return_value={wm.FILE: {"retrieved": "2026-12-01T17:00:00Z"}}):
            with self.assertRaisesRegex(RuntimeError, "Q244947"):  # the fixture holds three of the eight
                wm.WikidataMaravillas().process()
            with mock.patch.object(wm, "QIDS", ("Q245151", "Q33200", "Q179199")):
                out = wm.WikidataMaravillas().process()
        self.assertEqual(out["vintage"], "Wikidata, 2026-12-01")
        self.assertEqual(list(out["items"]), ["Q245151", "Q33200", "Q179199"])


if __name__ == "__main__":
    unittest.main()
