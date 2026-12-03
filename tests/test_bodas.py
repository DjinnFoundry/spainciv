"""bodas.json (pipeline/build/spain_bodas.py) on a made-up interim: the year's month lengths, the counts as the interim
has them, the notes in both languages, and check_doc on broken files; and, when it has been built, Spain's file."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_bodas as B
from pipeline.core import lang
from pipeline.core.paths import ROOT
from pipeline.core.store import write_web
from pipeline.countries import using
from pipeline.sources.es.provinces import PROVINCES

BUILT = ROOT / "sites/es/data/bodas.json"


def forms(total, religious):
    return {"total": total, "civil": [t - r for t, r in zip(total, religious)], "religious": religious}


def payload(year=2025):
    """Every province 1,000 weddings (200 religious), the couples abroad 24 (12 religious), Spain their sum."""
    prov = forms([80] * 11 + [120], [16] * 11 + [24])
    away = forms([2] * 12, [1] * 12)
    nation = {k: [len(PROVINCES) * p + a for p, a in zip(prov[k], away[k])] for k in prov}
    return {"vintage": f"INE Estadística de Matrimonios (MNP), {year}",
            "data": {"year": year, "months": {"year": year, "nation": nation, "non_resident": away,
                                              "provinces": {c: copy.deepcopy(prov) for c in PROVINCES}}}}


def fails(results) -> str:
    return " ".join(m for level, m in results if level == "FAIL")


class DocTest(unittest.TestCase):
    def test_days_are_the_year_s_months_and_a_leap_february_has_29(self):
        self.assertEqual(B.doc(payload(2025))["days"], [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
        self.assertEqual(B.doc(payload(2024))["days"][1], 29)

    def test_counts_go_as_the_interim_has_them(self):
        d = B.doc(payload())
        self.assertEqual((d["version"], d["source"], d["year"], d["forms"]), (1, "ine_matrimonios", 2025, ["total", "civil", "religious"]))
        self.assertEqual((d["min_year"], d["domain"]), (120, [0.5, 2]))
        self.assertEqual(d["table_url"], "https://www.ine.es/jaxiT3/Tabla.htm?t=77172")
        self.assertEqual(sorted(d["provinces"]), sorted(PROVINCES))
        self.assertEqual(d["provinces"]["28"]["civil"], [64] * 11 + [96])
        self.assertEqual(sum(d["non_resident"]["total"]), 24)
        self.assertEqual(B.check_doc(d, 2025, 1000)[-1][0], "PASS")

    def test_the_notes_are_in_both_languages_and_name_the_couples_abroad(self):
        notes = B.doc(payload())["notes"]
        self.assertEqual(set(notes), {"residence", "denomination", "non_resident", "few", "saturdays"})
        for text in notes.values():
            self.assertIsInstance(text, lang.Text)
            self.assertEqual(set(text), {"es", "en"})
        self.assertIn("24 bodas", notes["non_resident"]["es"])
        self.assertIn("12 of them religious", notes["non_resident"]["en"])
        self.assertIn("120", notes["few"]["en"])
        self.assertIn("al pasar el ratón", notes["few"]["es"])

    def test_the_saturdays_note_names_the_months_with_five(self):
        self.assertEqual(B.five_saturdays(2025), [3, 5, 8, 11])
        self.assertEqual(B.five_saturdays(2024), [3, 6, 8, 11])
        self.assertEqual(B.five_saturdays(2026), [1, 5, 8, 10])
        notes = B.doc(payload(2025))["notes"]["saturdays"]
        self.assertIn("en 2025, marzo, mayo, agosto y noviembre tuvieron cinco", notes["es"])
        self.assertIn("in 2025, March, May, August and November had five", notes["en"])

    def test_the_months_year_is_the_file_s_year(self):
        p = payload(2025)
        p["data"]["months"]["year"] = 2024
        d = B.doc(p)
        self.assertEqual((d["year"], d["days"][1]), (2024, 29))
        self.assertIn("months of 2024, the annual figures are of 2025", fails(B.check_doc(json.loads(json.dumps(d)), 2025)))

    def test_only_spain_builds_it(self):
        self.assertEqual(B.COUNTRIES, ("es",))

    def test_the_english_file_carries_the_english_notes(self):
        with tempfile.TemporaryDirectory() as d, using("es", web_data_dir=Path(d)), mock.patch("builtins.print"):
            write_web("bodas.json", B.doc(payload()))
            es = json.loads(Path(d, "bodas.json").read_text())
            en = json.loads(Path(d, "bodas.en.json").read_text())
        self.assertTrue(es["notes"]["residence"].startswith("Cada boda"))
        self.assertTrue(en["notes"]["residence"].startswith("Each wedding"))
        self.assertNotIn("provinces", en)  # the overlay holds texts only


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(json.dumps(B.doc(payload())))  # as the browser reads it: texts in Spanish

    def test_a_missing_province_fails(self):
        del self.d["provinces"]["28"]
        self.assertIn("provinces missing ['28']", fails(B.check_doc(self.d, 2025)))

    def test_provinces_that_do_not_add_up_to_spain_fail(self):
        self.d["provinces"]["28"]["total"][8] += 1
        self.d["provinces"]["28"]["civil"][8] += 1
        self.assertIn("total month 9", fails(B.check_doc(self.d, 2025)))

    def test_civil_plus_religious_off_the_total_fails(self):
        self.d["provinces"]["28"]["civil"][0] += 1
        self.assertIn("28: civil plus religious", fails(B.check_doc(self.d, 2025)))

    def test_another_year_wrong_days_or_too_big_fails(self):
        self.assertIn("the annual figures are of 2024", fails(B.check_doc(self.d, 2024)))
        self.d["days"][1] = 29
        self.assertIn("are not 2025's", fails(B.check_doc(self.d, 2025)))
        self.assertIn("over the budget", fails(B.check_doc(B.doc(payload()), 2025, 25_000)))

    def test_a_short_series_fails(self):
        self.d["nation"]["religious"] = self.d["nation"]["religious"][:11]
        self.assertIn("Spain: a form is not twelve counts", fails(B.check_doc(self.d, 2025)))


class BuildTest(unittest.TestCase):
    def test_no_whole_year_of_months_writes_nothing_and_the_check_says_so(self):
        p = payload()
        p["data"]["months"] = None
        with tempfile.TemporaryDirectory() as d, using("es", web_data_dir=Path(d)), \
                mock.patch.object(B, "load_interim_payload", return_value=p), \
                mock.patch.object(B, "load_interim", return_value=p["data"]), mock.patch("builtins.print"):
            B.build()
            self.assertFalse(Path(d, "bodas.json").exists())
            Path(d, "bodas.json").write_text(json.dumps(B.doc(payload())))
            self.assertIn("no year of table 77172 with twelve whole months", fails(B.check(d)))


@unittest.skipUnless(BUILT.exists(), "bodas.json not built")
class BuiltTest(unittest.TestCase):
    def test_spain_s_file_passes_its_check(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual(fails(B.check_doc(d, d["year"], BUILT.stat().st_size)), "")
        self.assertEqual(sum(d["nation"]["total"]), sum(sum(p["total"]) for p in d["provinces"].values())
                         + sum(d["non_resident"]["total"]))
