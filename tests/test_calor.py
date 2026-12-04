"""calor.json (pipeline/build/spain_calor.py) on synthetic interims: the summer windows, Spain's deaths outside them, the
Padrón of each summer, the colour domain, AEMET's heat warnings by province (the island zones included, nothing before
the archive, its gaps), the English overlay and check(); and the summers of MoMo's reports on Spain's written file."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from pipeline.build import spain_calor as B
from pipeline.core import lang
from pipeline.core.paths import ROOT
from pipeline.sources.es.provinces import PROVINCES

SPAIN_FILE = ROOT / "sites" / "es" / "data" / "calor.json"
FIRST = date(2017, 5, 1)
UNTIL = date(2018, 5, 20)
DAYS = (UNTIL - FIRST).days + 1


def ordinal(iso: str) -> int:
    return date.fromisoformat(iso).toordinal()


def interims() -> dict:
    """MoMo: 0.5 deaths a day in Madrid, 0.25 in Sevilla, none elsewhere; Spain their sum, plus 1 on 1 January 2018
    (outside the window). Padrón: 2017 only. AEMET: a Mallorca zone (61 53…), a Tenerife zone (61 93…), a Madrid zone and its
    coastal twin; an archive from 1 June 2017 with a gap on 3-4 June."""
    provinces = {code: [0.0] * DAYS for code in PROVINCES}
    provinces["28"] = [0.5] * DAYS
    provinces["41"] = [0.25] * DAYS
    spain = [0.75] * DAYS
    spain[(date(2018, 1, 1) - FIRST).days] += 1
    momo = {"vintage": "MoMo (CNE-ISCIII), 20 May 2018",
            "data": {"first": FIRST.isoformat(), "data_until": UNTIL.isoformat(), "modified": "2018-05-21",
                     "provinces": provinces, "spain": spain}}
    pop = {code: {"pop": {"2017": 1000}} for code in PROVINCES}
    pop["28"] = {"pop": {"2017": 2000}}
    padron = {"provinces": pop, "nation": {"2017": 1000 * 51 + 2000}}
    avisos = {
        "first_snapshot": "2017-06-01T08:00:00+00:00", "end": "2018-05-19",
        "gaps": [{"from": "2017-06-03T09:00:00+00:00", "to": "2017-06-04T19:00:00+00:00", "hours": 34.0}],
        "zones": {"615301": {"name": "Mallorca", "coastal": False}, "619301": {"name": "Tenerife", "coastal": False},
                  "612801": {"name": "Sierra", "coastal": False}, "612801C": {"name": "", "coastal": True}},
        "days": {"615301": {"AT": {"o": [ordinal("2017-05-20"), ordinal("2017-06-02")], "r": [ordinal("2017-06-02")]}},
                 "619301": {"AT": {"o": [ordinal("2017-06-02"), ordinal("2017-10-01")], "r": []}},
                 "612801": {"AT": {"o": [], "r": []}, "PR": {"o": [ordinal("2017-06-05")], "r": []}},
                 "612801C": {"CO": {"o": [ordinal("2017-06-02")], "r": []}}},
    }
    return {"isciii_momo": momo, "ine_padron": {"data": padron}, "aemet_avisos": {"data": avisos}}


def built(src: dict | None = None) -> dict:
    src = src or interims()
    out = {}
    with mock.patch.object(B, "load_interim_payload", side_effect=lambda n: src[n]), \
            mock.patch.object(B, "load_interim", side_effect=lambda n: src[n]["data"]), \
            mock.patch.object(B, "write_web", side_effect=lambda name, doc: out.setdefault(name, doc)), \
            contextlib.redirect_stdout(io.StringIO()):
        B.build()
    return out["calor.json"]


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = built()

    def test_window_cut_and_starts(self):
        d = self.doc
        self.assertEqual(d["summers"], [2017, 2018])
        self.assertEqual(d["dates"][0], "2017-05-16")
        self.assertEqual(d["dates"][137:139], ["2017-09-30", "2018-05-16"])
        self.assertEqual(d["dates"][-1], "2018-05-20")  # the last summer stops at the data
        self.assertEqual(d["starts"], [0, 138])
        self.assertEqual(len(d["spain"]), len(d["dates"]))
        self.assertEqual(d["provinces"]["28"][:2], [0.5, 0.5])
        self.assertEqual(d["provinces"]["01"][:2], [0, 0])  # whole numbers lose their ".0"
        self.assertEqual(d["provisional_from"], "2018-04-23")  # the last 28 days
        self.assertEqual((d["window"], d["scale"], d["data_until"], d["modified"]), (["05-16", "09-30"], "sqrt", "2018-05-20", "2018-05-21"))

    def test_outside_sums(self):
        # 2017: 1 May-15 May and 1 Oct-31 Dec at 0.75 a day; 2018: 1 Jan-15 May plus the extra 1 of 1 January.
        self.assertEqual(self.doc["outside"], {"2017": round((15 + 92) * 0.75, 2), "2018": round(135 * 0.75 + 1, 2)})

    def test_pop_of_each_summer(self):
        self.assertEqual(self.doc["pop_year"], {"2017": 2017, "2018": 2017})
        self.assertEqual(self.doc["pop"]["2018"]["28"], 2000)
        self.assertEqual(self.doc["pop"]["2018"]["ES"], 53000)

    def test_domain_is_nice_up_of_the_highest_province_summer(self):
        # Sevilla 2017: 138 × 0.25 / 1000 × 100,000 = 3450, above Madrid's 138 × 0.5 / 2000 × 100,000 = 3450 (a tie)
        self.assertEqual(self.doc["domain"], [0, 5000])

    def test_warnings_by_province(self):
        av = self.doc["avisos"]
        k = self.doc["dates"].index("2017-06-02")
        self.assertEqual((av["first"], av["last"]), ("2017-06-01", "2018-05-19"))
        self.assertEqual(av["zones"]["07"], 1)  # 53… is Mallorca
        self.assertEqual(av["zones"]["38"], 1)  # 93… is Tenerife
        self.assertEqual(av["zones"]["28"], 1)  # the coastal twin is not a land zone
        self.assertEqual(sum(av["zones"].values()), 3)
        self.assertEqual(av["provinces"]["07"], [[k, 1, 1]])  # 20 May 2017 is before the archive: absent
        self.assertEqual(av["provinces"]["38"], [[k, 1, 0]])  # 1 October is outside the window
        self.assertEqual(av["provinces"]["28"], [])  # rain is not heat, and coastal zones do not count
        self.assertEqual(av["spain"], [[k, 2, 1]])
        self.assertEqual(av["gaps"], [["2017-06-03", "2017-06-04"]])

    def test_overlay_has_the_english_notes(self):
        base, overlays = lang.split(self.doc, ("es", "en"))
        self.assertIn("MoMo", base["notes"]["model"])
        self.assertTrue(base["notes"]["window"].startswith("El verano va del 16 de mayo"))
        self.assertTrue(overlays["en"]["notes"]["window"].startswith("The summer runs from 16 May"))
        self.assertIn("2018", overlays["en"]["notes"]["padron"])  # the summer that borrows the Padrón of 2017
        self.assertIn("gap", overlays["en"]["notes"])
        self.assertEqual(overlays["en"]["vintage"], "MoMo (CNE-ISCIII), 20 May 2018")
        self.assertEqual(base["vintage"], "MoMo (CNE-ISCIII), 20 de mayo de 2018")


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = lang.split(built(), ("es", "en"))[0]

    def check(self, doc, country="es"):
        with tempfile.TemporaryDirectory() as d:
            if doc is not None:
                (Path(d) / "calor.json").write_text(json.dumps(doc))
            with mock.patch("pipeline.countries.active", return_value=mock.Mock(id=country)):
                return B.check(d)

    def broken(self, fn):
        doc = copy.deepcopy(self.doc)
        fn(doc)
        got = self.check(doc)
        self.assertEqual(got[-1][0], "FAIL", got)
        return got[-1][1]

    def test_pass_and_missing(self):
        self.assertEqual([lv for lv, _ in self.check(self.doc)], ["PASS", "PASS"])
        self.assertEqual(self.check(None), [("NOTE", "calor.json: not built (no MoMo download)")])
        self.assertEqual(self.check(None, "us"), [])

    def test_fail_cases(self):
        self.assertIn("days long", self.broken(lambda d: d["provinces"]["01"].pop()))
        self.assertIn("the 52", self.broken(lambda d: d["provinces"].pop("52")))
        self.assertIn("negative", self.broken(lambda d: d["provinces"]["01"].__setitem__(3, -0.1)))
        self.assertIn("add up to", self.broken(lambda d: d["provinces"]["01"].__setitem__(3, 5)))
        self.assertIn("ascending", self.broken(lambda d: d["dates"].reverse()))
        self.assertIn("starts", self.broken(lambda d: d["starts"].__setitem__(1, 100)))
        self.assertIn("Padrón", self.broken(lambda d: d["pop"].pop("2018")))
        self.assertIn("red over", self.broken(lambda d: d["avisos"]["provinces"]["07"][0].__setitem__(2, 2)))
        self.assertIn("red over", self.broken(lambda d: d["avisos"]["provinces"]["38"][0].__setitem__(1, 2)))
        self.assertIn("outside the window or the archive", self.broken(lambda d: d["avisos"]["spain"][0].__setitem__(0, 0)))

    def test_anchor_drift_is_a_warning(self):
        doc = copy.deepcopy(self.doc)
        with mock.patch.dict(B.ANCHORS, {2017: 50}, clear=True):
            got = self.check(doc)
        self.assertEqual([lv for lv, _ in got], ["WARN", "PASS", "PASS"])
        self.assertIn("MoMo's report says 50", got[0][1])


@unittest.skipUnless(SPAIN_FILE.exists(), "calor.json is not built")
class SpainFileTest(unittest.TestCase):
    def test_the_report_summers_and_the_heat_of_2022(self):
        doc = json.loads(SPAIN_FILE.read_text())
        ends = doc["starts"][1:] + [len(doc["dates"])]
        totals = {y: sum(doc["spain"][a:b]) for y, a, b in zip(doc["summers"], doc["starts"], ends)}
        for year, report in B.ANCHORS.items():  # MoMo's summer reports, within its revisions
            self.assertLess(abs(totals[year] - report), B.ANCHOR_DRIFT * report, year)
        k = doc["dates"].index("2022-07-19")
        s22 = slice(doc["starts"][doc["summers"].index(2022)], ends[doc["summers"].index(2022)])
        self.assertEqual(max(range(s22.start, s22.stop), key=lambda i: doc["spain"][i]), k)  # Spain's peak of 2022
        self.assertIn([k, 5, 0], doc["avisos"]["spain"])  # with 5 land zones in orange that day
        self.assertEqual(doc["domain"], [0, 50])
        self.assertEqual(len(doc["provinces"]), 52)


if __name__ == "__main__":
    unittest.main()
