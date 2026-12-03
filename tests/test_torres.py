"""The coastal watchtowers: the source (pipeline/sources/es/torres.py) and the builder of the `_torres` interim and the
lens «Torres de la costa» (pipeline/build/spain_torres.py). Fixtures under tests/fixtures/torres: rows cut from the
real SPARQL answers of 3 December 2026 (six towers, six raids). Nothing here touches the network."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_torres as B
from pipeline.core.lang import pick
from pipeline.core.paths import ROOT
from pipeline.sources.es import torres as S

FIXTURES = ROOT / "tests" / "fixtures" / "torres"
WEB = ROOT / "sites" / "es" / "data"


def processed(case: unittest.TestCase) -> dict:
    src = S.WikidataTorres()
    tmp = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp)
    for name in (S.TOWERS, S.SACKS):
        shutil.copy(FIXTURES / name, tmp / name)
    patch = mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=tmp)
    patch.start()
    case.addCleanup(patch.stop)
    manifest = {S.TOWERS: {"retrieved": "2026-12-03T10:00:00+00:00"}}
    with mock.patch("pipeline.sources.es.torres.read_manifest", return_value=manifest):
        return src.process()


class SourceTest(unittest.TestCase):
    def test_towers_fold_one_per_item(self):
        out = processed(self)
        towers = {t["qid"]: t for t in out["towers"]}
        self.assertEqual((len(towers), out["retrieved"], out["vintage"]), (6, "2026-12-03", "Wikidata, 2026-12-03"))
        gerro = towers["Q11704653"]
        self.assertEqual((gerro["name"], gerro["points"], gerro["bic"], gerro["municipality"], gerro["wiki"]),
                         ("Torre del Gerro", [(0.15954, 38.81985)], True, "Denia",
                          "Torre del Gerro"))
        # two rows (two municipalities in P131): one tower, its first municipality, one point
        andritxol = towers["Q22066406"]
        self.assertEqual((andritxol["points"], andritxol["municipality"]), ([(2.42485, 39.52911)], "Andrach"))
        self.assertFalse(towers["Q6150290"]["bic"])  # Torre Tolanca: no P1435 Q23712

    def test_an_unknown_value_point_is_kept_without_a_point_and_counted(self):
        out = processed(self)
        moro = next(t for t in out["towers"] if t["qid"] == "Q97630209")
        self.assertEqual((moro["points"], out["blank_points"]), ([], 1))

    def test_sacks_fold_with_their_year_and_point(self):
        sacks = {s["qid"]: s for s in processed(self)["sacks"]}
        self.assertEqual((sacks["Q19368329"]["year"], sacks["Q19368329"]["participants"]),
                         (1397, ["Q204920", "Q752662"]))  # Torreblanca, P585, the Hafsids
        self.assertEqual(sacks["Q84200083"]["year"], 1543)  # Cadaqués y Palamós: only a start date (P580)
        self.assertEqual(sacks["Q84200083"]["points"], [(3.27778, 42.28861)])  # its own point, not its two places'
        self.assertEqual(sacks["Q23041470"]["points"], [(2.23333, 41.43333)])  # Badalona: only its place's (P276)
        self.assertEqual(sacks["Q123984703"]["participants"], [])  # El negocio de Inox

    def test_year_of(self):
        self.assertEqual(S.year_of("1550-06-04T00:00:00Z"), 1550)
        self.assertEqual(S.year_of("0985-07-06T00:00:00Z"), 985)
        self.assertIsNone(S.year_of("http://www.wikidata.org/.well-known/genid/x"))
        self.assertIsNone(S.year_of(None))


def tower(qid: str, km: float, **kw) -> dict:
    """A folded tower whose only point is (km, 0): the fake distance below reads km from the longitude."""
    return {"qid": qid, "name": f"Torre {qid}", "points": [(km, 0.0)], "bic": True, "municipality": "X", "wiki": None,
            **kw}


def sack(qid: str, km: float, participants, year=1550, name=None) -> dict:
    return {"qid": qid, "name": name or f"saqueo de {qid} ({year})", "year": year, "points": [(km, 0.0)],
            "participants": participants}


def compute(towers, sacks, cell=lambda lon, lat: 7) -> dict:
    data = {"towers": towers, "sacks": sacks, "retrieved": "2026-12-03"}
    distance = lambda pts: [(lon, 0) for lon, _ in pts]
    return B.compute(data, distance, cell, lambda lon, lat, c: "10")


class BuilderTest(unittest.TestCase):
    def test_the_coastal_rule_is_five_km_or_less(self):
        doc = compute([tower("Q1", 4.9), tower("Q2", 5.0), tower("Q3", 5.1)], [sack("Q9", 1, ["Q12560"])])
        self.assertEqual([t["qid"] for t in doc["towers"]], ["Q1", "Q2"])
        self.assertEqual(doc["left_out"]["inland"], {"n": 1, "qids": ["Q3"]})

    def test_an_item_counts_at_its_point_nearest_the_coast(self):
        doc = compute([tower("Q1", 8.0, points=[(8.0, 0.0), (0.3, 0.0)])], [sack("Q9", 1, ["Q12560"])])
        self.assertEqual((doc["towers"][0]["lon"], doc["towers"][0]["coast_km"]), (0.3, 0.3))

    def test_no_point_and_no_hex_are_left_out_of_the_lens(self):
        doc = compute([tower("Q1", 1.0, points=[]), tower("Q2", 1.0)], [sack("Q9", 1, ["Q12560"])],
                      cell=lambda lon, lat: -1)
        self.assertEqual(doc["left_out"]["no_point"]["qids"], ["Q1"])
        self.assertEqual(doc["left_out"]["no_hex"]["qids"], ["Q2", "Q9"])
        self.assertEqual((doc["towers"][0]["cell"], doc["figures"]["n_coastal"], doc["figures"]["n_placed"]),
                         (None, 1, 0))  # counted in the figures, never on the map

    def test_the_corsair_filter(self):
        raw = [sack("Q19368329", 3.8, ["Q204920", "Q752662"], 1397, "saqueo de Torreblanca"),
               sack("Q123984703", 0.5, [], 1569, "El negocio de Inox"),
               sack("Q131686449", 0.5, ["Q217196"], 1325, "saqueo de Martos"),
               sack("Q108607323", 55.0, ["Q12560"], 1563, "incursión sobre la costa granadina (1563)")]
        doc = compute([tower("Q1", 1.0)], raw)
        self.assertEqual([(s["qid"], s["name"], s["participants"]) for s in doc["sacks"]],
                         [("Q19368329", "Saqueo de Torreblanca", ["Q752662"])])
        self.assertEqual(doc["left_out"]["sack_not_corsair"]["qids"], ["Q123984703", "Q131686449"])
        self.assertEqual(doc["left_out"]["sack_far"]["qids"], ["Q108607323"])

    def test_a_raid_ten_km_off_the_coast_is_kept(self):
        doc = compute([tower("Q1", 1.0)], [sack("Q125343315", 10.0, ["Q3045696"], 1618)])  # Lanzarote's 8 km
        self.assertEqual(len(doc["sacks"]), 1)

    def test_sack_names_lose_the_year_they_carry(self):
        self.assertEqual(B.sack_name("saqueo de Cullera (1550)"), "Saqueo de Cullera")
        self.assertEqual(B.sack_name("saqueo de Santañí de 1531"), "Saqueo de Santañí")
        self.assertEqual(B.sack_name("saqueo de Mahón"), "Saqueo de Mahón")
        self.assertEqual(B.sack_name("asalto del monasterio de San Ginés de la Jara (1640)"),
                         "Asalto del monasterio de San Ginés de la Jara")

    def test_figures(self):
        doc = compute([tower("Q1", 1.0), tower("Q2", 2.0, bic=False)], [sack("Q9", 1, ["Q12560"])])
        f = doc["figures"]
        self.assertEqual((f["n_coastal"], f["n_items"], f["bic_share"], f["by_community"]), (2, 2, 0.5, {"10": 2}))
        self.assertAlmostEqual(B.spacing_km([(0.0, 0.0), (0.0, 0.1), (0.0, 1.0)]), 11.12, places=2)  # 11.1, 11.1, 100.1


class LensTest(unittest.TestCase):
    OWNER = [0] * 6 + [-1]  # six land hexes and one sea hex

    def lens(self):
        towers = [tower(f"Q{k}", 1.0) for k in range(1, 6)]
        cells = iter([0, 0, 0, 0, 1])  # four towers on hex 0, one on hex 1
        doc = compute(towers, [sack("Q9", 1, ["Q12560"]), sack("Q8", 1, ["Q12560"], 1600)],
                      cell=lambda lon, lat: next(cells, 2))
        return doc, B.lens(doc, self.OWNER)

    def test_shape(self):
        doc, lens = self.lens()
        self.assertEqual((lens["id"], lens["group"], lens["format"], lens["spots"], lens["higher_is"]),
                         ("torres", "heritage", "category", True, "neutral"))
        self.assertEqual([pick(c["name"], "es") for c in lens["categories"]], ["ninguna", "1 torre", "2 torres", "3 o más"])
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])
        self.assertEqual(lens["values"], [3, 1, 0, 0, 0, 0, None])  # four towers show as «3 or more»; the sea is null

    def test_raids_are_named_but_never_counted(self):
        doc, lens = self.lens()
        self.assertEqual(lens["labels"][2], [5, 6])  # the two raids on hex 2, after the five towers
        self.assertEqual(lens["values"][2], 0)
        self.assertEqual(lens["names"][5:], ["Saqueo de Q9, 1550", "Saqueo de Q8, 1600"])
        self.assertEqual(pick(lens["names"][0], "es"), "Torre Q1 (BIC, a 1,0 km del mar)")
        self.assertEqual(pick(lens["names"][0], "en"), "Torre Q1 (BIC, 1.0 km from the sea)")
        self.assertNotIn(" · ", pick(lens["names"][0], "es"))  # the tooltip joins names with it

    def test_check_lens(self):
        doc, lens = self.lens()
        province = ["03"] * 6 + [None]
        with mock.patch.object(B, "ANCHORS", (("Q1", "03"),)), mock.patch.object(B, "ANCHOR_KM", 1.0):
            self.assertEqual(B.check_lens(lens, doc, province)[-1][0], "PASS")
            self.assertEqual(B.check_lens(lens, doc, ["46"] * 6 + [None])[-1][0], "FAIL")  # off its province
            lens["values"][2] = 1  # a raid counted
            self.assertEqual(B.check_lens(lens, doc, province)[-1][0], "FAIL")


class BuiltLensTest(unittest.TestCase):
    """The lens as built into sites/es/data (lenses.json and its English overlay)."""

    @classmethod
    def setUpClass(cls):
        cls.lens = next(l for l in json.loads((WEB / "lenses.json").read_text())["lenses"] if l["id"] == B.LENS_ID)
        cls.world = json.loads((WEB / "world.json").read_text())

    def test_the_anchors_sit_on_their_hexes(self):
        for name, town in (("Torre del Gerro", "Dénia"), ("Torre Punta del Cavall", "Polop")):  # Benidorm's shore hex
            k = next(k for k, n in enumerate(self.lens["names"]) if n.startswith(name + " ("))
            cells = [c for c, ls in enumerate(self.lens["labels"]) if ls and k in ls]
            self.assertEqual(len(cells), 1, name)
            self.assertEqual(self.world["counties"][self.world["county"][cells[0]]]["name"], town)
            self.assertEqual(self.world["states"][self.world["owner"][cells[0]]]["fips"], "03")

    def test_values_are_the_towers_capped_and_raids_are_listed(self):
        raids = {k for k, n in enumerate(self.lens["names"]) if n.startswith(("Saqueo", "Asalto", "Razia", "Incursión"))}
        self.assertGreaterEqual(len(raids), 15)
        for v, ls in zip(self.lens["values"], self.lens["labels"]):
            if ls is not None:
                self.assertEqual(v, min(len([k for k in ls if k not in raids]), B.TOP))


if __name__ == "__main__":
    unittest.main()
