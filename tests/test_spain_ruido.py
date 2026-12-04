"""Night noise by hex (build/spain_ruido.py, DECISIONS A398, E707, E708): the lattice union (two maps over the same
ground count once), a hex fully covered, the share of each source, null against 0, units and their hexes, road and
line names, the «Sin mapa» lists, what check() catches, and the built file of Spain (if built)."""

import copy
import json
import math
import unittest

from pipeline.build import spain_ruido as B
from pipeline.core.geo import LambertAzimuthalEllipsoid
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT
from pipeline.countries import active, set_active
from pipeline.sources.es import sica_ruido as R

ES = ROOT / "sites/es/data"
GRID = {"radius": 10 / math.sqrt(3), "cols": 174, "rows": 149}
PROJECTION = {"min_x": -880.8092400531341, "max_y": 428.65025163359127, "margin": 80.0}
LAEA = LambertAzimuthalEllipsoid()


def setUpModule():
    global PREVIOUS
    PREVIOUS = active().id
    set_active("es")


def tearDownModule():
    set_active(PREVIOUS)


def centre_m(cell: int) -> tuple[float, float]:
    """A hex's centre in EPSG:3035 metres, on the lattice (a multiple of 50 m)."""
    grid, proj = HexGrid(**GRID), active().world_projection({"projection": PROJECTION})
    x, y = LAEA(*proj.inverse(*grid.center(*grid.col_row(cell))))
    return round(x / 50) * 50, round(y / 50) * 50


def square_at(cell: int, side: float, dx: float = 0, dy: float = 0) -> dict:
    x, y = centre_m(cell)
    return R.flat(R.spans([[(x + dx - side / 2, y + dy - side / 2), (x + dx + side / 2, y + dy - side / 2),
                            (x + dx + side / 2, y + dy + side / 2), (x + dx - side / 2, y + dy + side / 2)]]))


DEFAULT = {"5559": 900, "6064": 30, "6569": 0, "70": 0}


def unit(people=DEFAULT, source="road", **loud):
    p = dict(people) if people is not None else None
    return {"people": p, "people_55": None if p is None else sum(p.values()), "source": source, "municipalities": 2,
            "loud": loud}


MADRID, SORIA, QUIET = 9492, 8000, 7000  # three land hexes (the second and third stand for any two others)


def interim():
    road_1km = square_at(MADRID, 1000)
    return {
        "retrieved": "2026-12-04T15:00:00+00:00", "pin_diff": {"new": [], "gone": []},
        "files": [
            {"key": "ag_madrid", "kind": "agglomeration", "author": "Ayuntamiento de Madrid", "label": "Madrid",
             "mapped": square_at(MADRID, 3000), "units": {"Ag_MAD_08": unit(source="road", road=road_1km)}},
            {"key": "ca_dgc_madrid", "kind": "road", "author": "Ministerio de Transportes", "label": "",
             "mapped": square_at(MADRID, 1000), "units": {"C_AGE_28_A-2_001": unit(road=road_1km)}},
            {"key": "fc_x", "kind": "rail", "author": "Adif", "label": "", "mapped": square_at(MADRID, 1000, 2000),
             "units": {"F_AGE_ADIF_Madrid Atocha - Aranjuez": unit(rail=square_at(MADRID, 500, 2000))}},
            {"key": "ca_full", "kind": "road", "author": "Junta", "label": "", "mapped": square_at(SORIA, 14000),
             "units": {"C_CYL_42_SO-20_002": unit(people=None, road=square_at(SORIA, 14000))}},
            {"key": "ae_x", "kind": "airport", "author": "DGAC", "label": "", "mapped": square_at(QUIET, 2000),
             "units": {"LEMD": unit({"5559": 0, "6064": 0, "6569": 0, "70": 0}, road={})}},
        ],
        "api": {"agglomeration": {"units": [{"code": "Ag_MAD_08", "name": "Madrid"}, {"code": "Ag_AND_09", "name": "Málaga"}],
                                  "institutions": []},
                "road": {"units": [], "institutions": [{"id": 1, "name": "DGC_MITMS"}, {"id": 2, "name": "Junta de Andalucía"}]},
                "rail": {"units": [{"code": "F_AGE_ADIF_Madrid Atocha - Aranjuez", "name": "Madrid Atocha - Aranjuez_001"}],
                         "institutions": [{"id": 3, "name": "AOPJA"}]},
                "airport": {"units": [], "institutions": [{"id": 4, "name": "AENA_DGAC_MITMA"}]}},
        "pinned": [
            {"key": "ag_madrid", "kind": "agglomeration", "use": "use", "ume": "Ag_MAD_08", "institution": "", "file": "a", "reason": ""},
            {"key": "ca_dgc_madrid", "kind": "road", "use": "use", "ume": "", "institution": "DGC_MITMS", "file": "b", "reason": ""},
            {"key": "ae_x", "kind": "airport", "use": "use", "ume": "", "institution": "AENA_DGAC_MITMA", "file": "c", "reason": ""},
            {"key": "x", "kind": "rail", "use": "skip", "ume": "", "institution": "", "file": "old.xls", "reason": "third_phase_xls"},
        ],
    }


def world():
    n = GRID["cols"] * GRID["rows"]
    county = [-1] * n
    county[MADRID], county[QUIET] = 0, 1
    samples = [[k] * 7 for k in county]
    return {"grid": GRID, "projection": PROJECTION, "owner": [0] * n, "counties": ["28079", "29067"], "county": county,
            "county_samples": samples}


PADRON = {"year": 2025, "municipalities": {"28079": {"display": "Madrid", "pop": {"2025": 3_400_000}},
                                           "29067": {"display": "Málaga", "pop": {"2025": 590_000}},
                                           "42173": {"display": "Soria", "pop": {"2025": 40_000}}}}
AIRPORTS = {"airports": [{"id": "LEMD", "name": "Adolfo Suárez Madrid-Barajas"}]}


def boundary(cell: int, half_km: float = 2.0) -> list:
    """A municipality's lon/lat ring: a square of 2·half_km around a hex's centre."""
    x, y = centre_m(cell)
    h = half_km * 1000
    return [[LAEA.inverse(x + dx, y + dy) for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h))]]


def municipalities():
    return [{"geoid": "28079", "rings": boundary(MADRID)}, {"geoid": "29067", "rings": boundary(QUIET)},
            {"geoid": "42173", "rings": boundary(SORIA)}]


class DocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = B.doc(interim(), world(), PADRON, AIRPORTS, municipalities())
        cls.hex_km2 = 1.5 * math.sqrt(3) * GRID["radius"] ** 2

    def test_two_maps_over_the_same_ground_count_once(self):
        c = self.doc["cells"][str(MADRID)]
        self.assertAlmostEqual(c["by"]["road"], round(1.0 / self.hex_km2 * 100, 3), places=3)  # 1 km², not 2
        self.assertAlmostEqual(c["share"], round(1.25 / self.hex_km2 * 100, 3), places=3)  # road + rail apart

    def test_breakdown_by_source(self):
        c = self.doc["cells"][str(MADRID)]
        self.assertEqual(sorted(c["by"]), ["rail", "road"])
        self.assertAlmostEqual(c["by"]["rail"], round(0.25 / self.hex_km2 * 100, 3), places=3)

    def test_a_full_hex_is_100(self):
        self.assertEqual(self.doc["cells"][str(SORIA)]["share"], 100.0)

    def test_null_against_zero(self):
        self.assertIn(QUIET, self.doc["mapped"])  # the airport's map reaches it, nothing at 55 dB
        self.assertNotIn(str(QUIET), self.doc["cells"])
        self.assertNotIn(5000, self.doc["mapped"])  # no map at all: null in the browser

    def test_units(self):
        units = self.doc["units"]
        self.assertEqual([u["kind"] for u in units], ["agglomeration", "road", "road", "rail", "airport"])
        by_key = {u["key"]: u for u in units}
        self.assertEqual(by_key["ag_madrid:Ag_MAD_08"]["name"], "Madrid")
        a2 = by_key["ca_dgc_madrid:C_AGE_28_A-2_001"]
        self.assertEqual((a2["name"], a2["road"], a2["province"]), ("A-2", "A-2", "28"))
        self.assertEqual(by_key["fc_x:F_AGE_ADIF_Madrid Atocha - Aranjuez"]["name"], "Madrid Atocha - Aranjuez")
        self.assertEqual(by_key["ae_x:LEMD"]["name"], "Adolfo Suárez Madrid-Barajas")
        self.assertIsNone(by_key["ca_full:C_CYL_42_SO-20_002"]["people_55"])
        self.assertEqual(by_key["ag_madrid:Ag_MAD_08"]["cells"], [MADRID])
        lines = [units[i]["key"] for i in self.doc["cells"][str(MADRID)]["units"]]
        self.assertEqual(lines[:2], ["ag_madrid:Ag_MAD_08", "ca_dgc_madrid:C_AGE_28_A-2_001"])  # 1 km² each, then 0.25
        self.assertEqual(lines[2], "fc_x:F_AGE_ADIF_Madrid Atocha - Aranjuez")

    def test_names(self):
        self.assertEqual(B.road_name("C_AGE_42_A-2_003"), ("A-2", "42"))
        self.assertEqual(B.road_name("C_MAD_28_M-117"), ("M-117", "28"))
        self.assertEqual(B.road_name("odd"), ("odd", None))
        self.assertEqual(B.clean("Lí­nea_ML2_001"), "Línea ML2")

    def test_missing(self):
        m = self.doc["missing"]
        self.assertEqual(m["agglomerations"], ["Málaga"])
        self.assertEqual(m["authorities"], [{"kind": "rail", "name": "AOPJA"}, {"kind": "road", "name": "Junta de Andalucía"}])
        # Madrid's agglomeration map covers 9 km² of it; Málaga has only the airport's map; Soria is small
        self.assertEqual([b["ine"] for b in m["big_municipalities"]], ["29067"])

    def test_overlap(self):
        a = {0: [(0, 10), (20, 30)], 1: [(5, 6)]}
        self.assertEqual(B.overlap(a, {0: [(5, 25)], 2: [(0, 9)]}), 10)
        self.assertEqual(B.overlap(a, {}), 0)
        self.assertEqual(self.doc["coverage"], {"agglomerations": 1, "airports": 1, "authorities": 3})
        self.assertEqual(self.doc["skipped"], [{"file": "old.xls", "reason": "third_phase_xls"}])

    def test_check(self):
        owner = world()["owner"]
        self.assertEqual(B.check_doc(self.doc, owner)[-1][0], "PASS")
        bad = copy.deepcopy(self.doc)
        bad["cells"][str(MADRID)]["share"] = 101
        bad["mapped"].remove(SORIA)
        self.assertEqual(len([m for s, m in B.check_doc(bad, owner) if s == "FAIL"]), 2)

    def test_check_anchors(self):
        it = interim()
        it["files"][0]["units"]["Ag_MAD_08"]["people_55"] = 337_200
        it["files"][0]["units"]["Ag_MAD_08"]["loud"]["road"] = square_at(MADRID, 10_210)  # 104.24 km²
        it["files"].append({"key": "ag_zaragoza", "kind": "agglomeration", "units": {"AG_ES_24_50297": unit(
            {"5559": 117_767, "6064": 18_935, "6569": 699, "70": 48}, source="all")}})
        it["pin_diff"] = {"new": ["2027-new.zip"], "gone": []}
        owner = world()["owner"]
        got = B.check_doc(self.doc, owner, it)
        self.assertEqual([s for s, _ in got], ["NOTE", "PASS"])
        it["files"][0]["units"]["Ag_MAD_08"]["people_55"] = 337_000
        self.assertIn("madrid_people", "".join(m for s, m in B.check_doc(self.doc, owner, it) if s == "FAIL"))


class BuiltTest(unittest.TestCase):
    def test_built_file(self):
        path = ES / "ruido.json"
        if not path.exists():
            self.skipTest("ruido.json not built")
        d = json.loads(path.read_text())
        self.assertEqual((d["phase"], d["threshold_db"], d["step_m"]), (4, 55, 50))
        self.assertGreater(len(d["cells"]), 100)
        self.assertGreater(d["coverage"]["agglomerations"], 30)
        self.assertTrue(set(map(int, d["cells"])) <= set(d["mapped"]))
        self.assertFalse((ROOT / "sites/us/data/ruido.json").exists())  # nothing for the United States
        self.assertEqual(B.COUNTRIES, ("es",))


if __name__ == "__main__":
    unittest.main()
