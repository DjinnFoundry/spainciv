"""The lens «Turistas por vecino» and turistas.json (pipeline/build/spain_turistas.py) on a made-up map of five hexes
and four municipalities: the counts spread as spain_fiesta.hex_totals spreads them, the annual lens as the file's twelve
months over its residents, the top lists above the floor and sorted, Easter's month, check_doc on broken files, and,
when it has been built, Spain's file."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_turistas as T
from pipeline.build.spain_expediciones import FLOOR
from pipeline.core import lang
from pipeline.core.paths import ROOT
from pipeline.countries import using

BUILT = ROOT / "sites/es/data/turistas.json"

GEOIDS = ["03031", "28079", "07901", "44001"]
POPS = [1000, 5000, 2000, 500]
OWNER = [0, 0, 1, 2, -1]
# hex 0: 600 residents of Benidorm; hex 1: 400 of Benidorm and 1,000 of Madrid; hex 2: 4,000 of Madrid; hex 3: the
# 2,000 of Palma (no figure from INE: 0) and the 500 of Ababuj; hex 4 is sea
WEIGHTS = [[(0, 600)], [(0, 400), (1, 1000)], [(1, 4000)], [(2, 2000), (3, 500)], []]
WORLD = {"counties": GEOIDS, "owner": OWNER}


def interim():
    munis = {
        "03031": {"domestic": [100] * 7 + [400] + [100] * 4, "foreign": [50] * 12},
        "28079": {"domestic": [1000] * 12, "foreign": [500] * 3 + [900] + [500] * 8},
        "44001": {"domestic": [0] * 7 + [3000] + [0] * 4, "foreign": [0] * 12},
    }
    nation = {c: [sum(m[c][k] for m in munis.values()) + 20 for k in range(12)] for c in ("domestic", "foreign")}
    return {"vintage": "INE, turismo medido con teléfonos móviles, 2025",
            "data": {"year": 2025, "municipalities": munis, "nation": nation,
                     "hidden": {c: [20] * 12 for c in ("domestic", "foreign")},
                     "tables": {"domestic": "https://www.ine.es/jaxiT3/Tabla.htm?t=53464",
                                "foreign": "https://www.ine.es/jaxiT3/Tabla.htm?t=52048"}}}


PADRON = {"municipalities": {g: {"display": n} for g, n in
                             zip(GEOIDS, ["Benidorm", "Madrid", "Palma", "Ababuj"])}}


def built(world=WORLD):
    with mock.patch.object(T, "load_interim_payload", return_value=interim()), \
            mock.patch.object(T, "load_interim", return_value=PADRON):
        lenses, files = T.lenses(world, WEIGHTS, POPS, 2025)
    return lenses[0], files["turistas"]


# the same map with hex 4 as land that no municipality has residents on (a row with null residents, A467)
EMPTY_OWNER = [0, 0, 1, 2, 1]


def plain(d):
    """The file as the browser reads it: texts in Spanish."""
    return json.loads(json.dumps(lang.pick_all(d, "es")))


def fails(results) -> str:
    return " ".join(m for level, m in results if level == "FAIL")


class LensTest(unittest.TestCase):
    def setUp(self):
        self.lens, self.doc = built()

    def test_the_counts_spread_by_residents_as_hex_totals_does(self):
        d = self.doc
        self.assertNotIn("cells", d)  # a row per land hex: 0, 1, 2 and 3 (A467)
        self.assertEqual(d["residents"], [600, 1400, 4000, 2500])
        aug = d["domestic"][7]
        self.assertEqual(aug[0], 240)  # 400 × 600 / 1,000
        self.assertEqual(aug[1], 160 + 200)  # Benidorm's 400 × 400/1,000 and Madrid's 1,000 × 1,000/5,000
        self.assertEqual(aug[2], 800)
        self.assertEqual(aug[3], 3000)  # Palma's hidden 0 and all of Ababuj
        self.assertEqual(d["foreign"][3][1], 20 + 180)

    def test_the_annual_lens_is_the_file_s_twelve_months_over_its_residents(self):
        d = self.doc
        for j, cell in enumerate([0, 1, 2, 3]):
            year = sum(d["domestic"][m][j] + d["foreign"][m][j] for m in range(12))
            self.assertAlmostEqual(self.lens["values"][cell], round(year / d["residents"][j], 2))
        self.assertIsNone(self.lens["values"][4])
        self.assertEqual(self.lens["units"]["values"]["44001"], 6.0)
        trips = sum(sum(v) for v in interim()["data"]["nation"].values())
        self.assertEqual(self.lens["national"], round(trips / sum(POPS), 2))
        self.assertEqual((self.lens["id"], self.lens["group"], self.lens["higher_is"], self.lens["scale"]),
                         ("turistas", "life", "neutral", "log"))
        self.assertIsInstance(self.lens["description"], lang.Text)

    def test_a_land_hex_without_residents_has_a_row_without_a_ratio(self):
        lens, d = built({**WORLD, "owner": EMPTY_OWNER})
        self.assertEqual(d["residents"], [600, 1400, 4000, 2500, None])
        self.assertEqual({month[4] for c in ("domestic", "foreign") for month in d[c]}, {0})
        self.assertIsNone(lens["values"][4])
        self.assertEqual(fails(T.check_doc(plain(d), EMPTY_OWNER, 0, plain(lens))), "")
        d = plain(d)
        d["domestic"][7][4] = 5
        self.assertIn("a count on a hex without residents", fails(T.check_doc(d, EMPTY_OWNER)))

    def test_top_lists_keep_the_floor_and_are_sorted(self):
        top = self.doc["top"]
        self.assertEqual(self.doc["floor"], FLOOR)
        self.assertEqual(set(top), {"all", "domestic", "foreign"})
        # Ababuj (500 residents) has 6 tourists per resident in August and stays out; Palma has none and is not listed
        self.assertEqual([r["code"] for r in top["all"][7]], ["03031", "28079"])
        self.assertEqual([r["code"] for r in top["foreign"][3]], ["28079", "03031"])
        row = top["all"][7][0]
        self.assertEqual((row["name"], row["province"], row["residents"], row["domestic"], row["foreign"], row["cells"]),
                         ("Benidorm", "Alicante/Alacant", 1000, 400, 50, [0, 1]))

    def test_a_passage_municipality_carries_its_kind(self):
        # the real codes of the border and motorway towns (E691), and their rows marked in a list
        self.assertEqual(set(T.PASSAGE.values()), {"border", "road"})
        self.assertEqual((T.PASSAGE["17086"], T.PASSAGE["20022"], T.PASSAGE["31189"]), ("border", "road", "road"))
        munis = {"17086": {c: [10] * 12 for c in T.COMPONENTS}, "03031": {c: [1] * 12 for c in T.COMPONENTS}}
        top = T.top_lists(munis, ["17086", "03031"], [FLOOR, FLOOR], {}, {"17086": "La Jonquera", "03031": "Benidorm"})
        rows = top["all"][7]
        self.assertEqual([(r["code"], r.get("passage")) for r in rows], [("17086", "border"), ("03031", None)])

    def test_easter_days_and_domain(self):
        d = self.doc
        self.assertEqual(d["easter_month"], 4)
        self.assertEqual(d["days"][1], 28)
        lo, hi = d["domain"]
        self.assertTrue(0 < lo < hi)
        self.assertEqual(T.step(0.37, False), 0.2)
        self.assertEqual(T.step(0.37, True), 0.5)
        self.assertEqual(T.step(7.1, True), 10)
        self.assertEqual(T.step(1.0, False), 1)

    def test_notes_in_both_languages(self):
        notes = self.doc["notes"]
        self.assertEqual(set(notes), {"interprovincial", "main_destination", "month", "phones", "hidden", "weights",
                                      "domain", "border"})
        for text in notes.values():
            self.assertEqual(set(text), {"es", "en"})
        self.assertIn("Benidorm", notes["interprovincial"]["es"])

    def test_insert_puts_it_after_tourist_dwellings(self):
        lenses = [{"id": "density"}, {"id": "tourist_homes"}, {"id": "fiestas"}]
        T.insert(lenses, [self.lens])
        self.assertEqual([l["id"] for l in lenses], ["density", "tourist_homes", "turistas", "fiestas"])

    def test_only_spain(self):
        self.assertEqual(T.COUNTRIES, ("es",))
        with using("us"):
            self.assertEqual(T.check("/nonexistent"), [])


class CheckTest(unittest.TestCase):
    def setUp(self):
        lens, doc = built()
        self.lens, self.d = plain(lens), plain(doc)

    def test_the_built_file_passes(self):
        self.assertEqual(fails(T.check_doc(self.d, OWNER, 1000, self.lens)), "")

    def test_short_months_fail(self):
        self.d["foreign"][4] = self.d["foreign"][4][:3]
        self.assertIn("foreign: not twelve months", fails(T.check_doc(self.d, OWNER)))

    def test_rows_for_another_land_fail(self):
        self.assertIn("one positive figure or null per land hex", fails(T.check_doc(self.d, EMPTY_OWNER)))
        self.d["residents"][1] = 0
        self.assertIn("one positive figure or null per land hex", fails(T.check_doc(self.d, OWNER)))

    def test_hexes_off_their_municipalities_fail(self):
        self.d["domestic"][7][2] += 50
        self.assertIn("domestic month 8", fails(T.check_doc(self.d, OWNER)))

    def test_a_lens_off_the_file_fails(self):
        self.lens["values"][2] += 0.1
        self.assertIn("differs", fails(T.check_doc(self.d, OWNER, 0, self.lens)))

    def test_a_top_list_under_the_floor_or_too_big_fails(self):
        self.d["top"]["all"][0][0]["residents"] = 999
        self.assertIn("under the floor", fails(T.check_doc(self.d, OWNER)))
        self.assertIn("over the budget", fails(T.check_doc(plain(built()[1]), OWNER, 1_000_001)))

    def test_the_check_reads_the_web_files(self):
        with tempfile.TemporaryDirectory() as tmp, using("es"):
            Path(tmp, "turistas.json").write_text(json.dumps(self.d))
            Path(tmp, "world.json").write_text(json.dumps({"owner": OWNER}))
            Path(tmp, "lenses.json").write_text(json.dumps({"lenses": [self.lens]}))
            self.assertEqual(T.check(tmp)[0][0], "PASS")


@unittest.skipUnless(BUILT.exists(), "turistas.json not built")
class BuiltTest(unittest.TestCase):
    def test_spain_s_file_holds_what_the_design_measured(self):
        d = json.loads(BUILT.read_text())
        self.assertEqual((d["year"], d["easter_month"]), (2025, 4))
        self.assertEqual(d["nation"]["domestic"][7], 18514412)
        self.assertEqual(d["nation"]["foreign"][7], 12662896)
        owner = json.loads((BUILT.parent / "world.json").read_text())["owner"]
        self.assertEqual(fails(T.check_doc(d, owner, BUILT.stat().st_size)), "")
        self.assertLess(BUILT.stat().st_size, T.SIZE_LIMIT_KB * 1000)


if __name__ == "__main__":
    unittest.main()
