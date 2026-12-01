"""chimeneas.json (pipeline/build/spain_chimeneas.py): placing the complexes on their province's hexes, the names left
out in sector 7, the totals, the file's check; the same rules on Spain's built file; and that the US map never gets it."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import builders_for
from pipeline.build import spain_chimeneas as B
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT

GRID = HexGrid(radius=5.0, cols=12, rows=10)
# Two provinces: "01" the left half of the grid, "45" the right half; the top row is sea.
OWNER = [-1 if GRID.col_row(c)[1] == 0 else (0 if GRID.col_row(c)[0] < 6 else 1) for c in range(GRID.size)]
STATES = ["01", "45"]
SPAIN = ROOT / "sites/es/data"


class Proj:
    """lon/lat are map km, shifted: x = lon + 30, so a longitude with its sign changed lands elsewhere on the grid; a
    point with lat < 0 is hidden under an inset box."""

    def __call__(self, lon, lat):
        return lon + 30, lat

    def occluded(self, lon, lat):
        return lat < 0


def square(geoid, name, province, lon0, lon1, lat0=25.0, lat1=35.0):
    ring = [[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]
    return {"geoid": geoid, "name": name, "state_fips": province, "centre": [(lon0 + lon1) / 2, 30.0], "rings": [ring]}


# SIANE's municipalities, in degrees (1° of longitude is some 96 km at 30° N): "Lugar" of 01 around lon -10, the town of
# every fixture complex unless said; "Otro" of 45 around lon 16; "Vic/Vique" of 01, bilingual, around lon 10.5.
MUNIS = [square("01001", "Lugar", "01", -11.0, -9.0), square("45001", "Otro", "45", 15.0, 17.0),
         square("45002", "Lejos", "45", -23.0, -21.0), square("01002", "Vic/Vique", "01", 10.0, 11.0)]


def facility(code, province="01", lon=-10.0, lat=30.0, sector="1", r=None, municipality="Lugar"):
    return {"code": code, "name": f"COMPLEJO {code}", "sector": sector, "activity": f"{sector}.a",
            "municipality": municipality, "province": province, "lat": lat, "lon": lon,
            "r": r or {"co2": [1000.0, "M"], "nox": [2.5, "C"]}}


def source(facilities, unplaced=()):
    every = list(facilities) + list(unplaced)
    totals = {p: {"t": round(sum(f["r"][p][0] for f in every if p in f["r"]), 1),
                  "facilities": sum(p in f["r"] for f in every)} for p in B.POLLUTANTS}
    return {"year": 2024, "facilities": list(facilities), "unplaced": list(unplaced), "totals": totals}


class BuildTest(unittest.TestCase):
    def build(self, facilities, unplaced=(), share=1.0):
        world = {"grid": {"radius": 5.0, "cols": 12, "rows": 10}, "owner": OWNER, "states": STATES}
        written = {}
        payload = {"vintage": "PRTR-España 2024; files of 1 December 2026", "data": source(facilities, unplaced)}
        interims = {"_world": world, "siane": {"municipalities": MUNIS}}
        with mock.patch.object(B, "load_interim", side_effect=interims.__getitem__), \
                mock.patch.object(B, "load_interim_payload", return_value=payload), \
                mock.patch.object(B, "active", return_value=mock.Mock(world_projection=lambda w: Proj())), \
                mock.patch.object(B, "MAX_OFF_SHARE", share), \
                mock.patch.object(B, "write_web", side_effect=lambda f, doc: written.setdefault(f, doc)), \
                contextlib.redirect_stdout(io.StringIO()):
            B.build()
        return written[B.FILE]

    def test_a_complex_goes_to_its_hex_the_nearest_of_its_province_or_is_unplaced(self):
        doc = self.build([facility("1"), facility("2", "45", lon=16.0, municipality="Otro"), facility("3", lat=-5.0),
                          facility("4", "45", lon=-22.0, municipality="Lejos")], [facility("5")])
        by = {f["code"]: f for f in doc["facilities"]}
        self.assertEqual(sorted(by), ["1", "2"])
        self.assertEqual(by["1"]["cell"], GRID.cell_at(20.0, 30.0))
        self.assertEqual((by["1"]["x"], by["1"]["y"]), (20.0, 30.0))  # its own position, not the hex's
        # 2 stands on a hex of "01" next to the boundary: moved to the nearest hex of "45"
        self.assertEqual(STATES[OWNER[GRID.cell_at(46.0, 30.0)]], "01")
        self.assertEqual(STATES[OWNER[by["2"]["cell"]]], "45")
        # 3 is under the inset box; 4's point is in its town but deep in the other province; 5 the source could not match
        self.assertEqual([(u["code"], u["why"]) for u in doc["unplaced"]], [("3", "inset"), ("4", "province"), ("5", "match")])

    def test_a_point_off_its_municipality_is_repaired_by_the_longitude_sign_or_unplaced(self):
        doc = self.build([
            facility("1", lon=10.0),  # Tardienta's case: +10 for -10, still in its province (x 40): repaired
            facility("2", lon=15.0),  # in its province (x 45) but far from Lugar either way: unplaced
            facility("3", lon=-8.96),  # 0.04° (some 3.5 km) east of Lugar's outline: kept as published
            facility("4", lon=-8.9),  # 0.1° (some 9 km) outside: unplaced
            facility("5", municipality="Ninguno"),  # a town SIANE does not have in the province: unplaced
            facility("6", lon=10.5, municipality="vique"),  # a bilingual name by one of its halves
            facility("7", municipality="Lugar", province="45"),  # a Lugar of another province: not this one
        ])
        by = {f["code"]: f for f in doc["facilities"]}
        self.assertEqual(sorted(by), ["1", "3", "6"])
        self.assertEqual((by["1"]["x"], by["1"]["repaired"]), (20.0, True))
        self.assertNotIn("repaired", by["3"])
        self.assertEqual([(u["code"], u["why"]) for u in doc["unplaced"]],
                         [("2", "municipality"), ("4", "municipality"), ("5", "municipality"), ("7", "municipality")])

    def test_the_aliases(self):
        towns = B.Towns(MUNIS)
        self.assertEqual((towns.find("Lugar", "01"), towns.find("LUGAR", "01"), towns.find("Vic", "01")), ("01001", "01001", "01002"))
        self.assertIsNone(towns.find("Lugar", "45"))
        with mock.patch.dict(B.MUNI_ALIASES, {("antiguo", "01"): "01001"}):
            self.assertEqual(towns.find("Antiguo", "01"), "01001")
        spain = B.Towns([square(code, "X", province, 0, 1) for (_, province), code in B.MUNI_ALIASES.items()])
        self.assertEqual(spain.find("Santa Maria de Corcó", "08"), "08254")  # L'Esquirol since 2007
        self.assertEqual(spain.find("Lantejuela, La", "41"), "41052")

    def test_the_file(self):
        farm = facility("7", sector="7", r={"nh3": [12.5, "E"], "ch4": [0.000218, "C"]})
        doc = self.build([facility("10"), farm], [facility("9", sector="7")])
        self.assertEqual((doc["version"], doc["year"], doc["sources"]), (1, 2024, ["miteco_prtr"]))
        self.assertEqual(doc["vintage"], {"es": "PRTR-España 2024; ficheros del 1 de diciembre de 2026",
                                          "en": "PRTR-España 2024; files of 1 December 2026"})
        self.assertEqual([f["code"] for f in doc["facilities"]], ["7", "10"])  # by code, as numbers
        f = doc["facilities"][0]
        self.assertIsNone(f["name"])  # sector 7: often a person's name
        self.assertIsNone(doc["unplaced"][0]["name"])
        self.assertEqual(doc["facilities"][1]["name"], "COMPLEJO 10")
        self.assertEqual(f["r"], {"nh3": [12.5, "E"], "ch4": [0.000218, "C"]})
        self.assertEqual(set(f), {"code", "name", "sector", "activity", "municipality", "province", "x", "y", "cell", "r"})
        self.assertEqual(set(doc["pollutants"]), set(B.POLLUTANTS))
        self.assertEqual(doc["pollutants"]["co2"], {"name": {"es": "Dióxido de carbono", "en": "Carbon dioxide"},
                                                    "short": "CO₂", "domain": [1, 1e6], "total_t": 2000.0, "facilities": 2})
        self.assertEqual(sorted(doc["sectors"]), [str(k) for k in range(1, 10)])
        self.assertEqual(set(doc["lenses"]), {f"chimeneas_{p}" for p in B.POLLUTANTS})
        note = doc["lenses"]["chimeneas_co2"]["note"]
        self.assertTrue(note["es"].startswith("Toneladas que cada complejo industrial declaró haber emitido al aire en 2024 "
                                              "al Registro PRTR-España. Solo declaran los complejos de las actividades del "
                                              "anexo I del RD 508/2007"))
        self.assertIn("Un hexágono sin chimenea declarada no está libre de emisiones.", note["es"])
        self.assertTrue(note["es"].endswith("eso lo miden las estaciones de las lentes de calidad del aire."))
        self.assertIn("A hex with no declared chimney is not emission-free.", note["en"])
        self.assertEqual(set(doc["rules"]), {"what", "scope", "air", "since2017", "position", "hex", "privacy", "method"})
        self.assertNotIn("EmpresaMatriz", json.dumps(doc))

    def test_too_many_points_off_their_province_or_town_fail(self):
        with mock.patch.object(B, "MAX_OFF", 0), self.assertRaisesRegex(ValueError, "off their municipality or province"):
            self.build([facility("1"), facility("4", "45", lon=-22.0, municipality="Lejos")])
        # one complex of two off the map holds half of the CO2: over MAX_OFF_SHARE
        with self.assertRaisesRegex(ValueError, r"up to 50\.0% of a pollutant"):
            self.build([facility("1"), facility("2", lon=15.0)], share=B.MAX_OFF_SHARE)


class CheckTest(unittest.TestCase):
    def write(self, folder: Path, doc, country="es"):
        world = {"country": {"id": country}, "grid": {"radius": 5.0, "cols": 12, "rows": 10}, "owner": OWNER,
                 "states": [{"fips": f} for f in STATES]}
        (folder / "world.json").write_text(json.dumps(world))
        if doc is not None:
            (folder / B.FILE).write_text(json.dumps(doc))

    def doc(self, n=3, unplaced=(), **over):
        cell = GRID.cell_at(20.0, 30.0)
        base = {"code": "1", "name": "C", "sector": "1", "province": "01", "x": 20.0, "y": 30.0, "cell": cell,
                "r": {"co2": [10.0, "M"]}}
        fac = [{**base, "code": str(k), **over} for k in range(n)]
        every = fac + list(unplaced)
        pollutants = {p: {"domain": B.DOMAINS[p], "facilities": sum(p in f["r"] for f in every),
                          "total_t": sum(f["r"][p][0] for f in every if p in f["r"])} for p in B.POLLUTANTS}
        return {"facilities": fac, "unplaced": list(unplaced), "pollutants": pollutants}

    def check(self, doc, country="es", minimum=1):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(B, "MIN_COMPLEXES", minimum):
            self.write(Path(d), doc, country)
            return B.check(d)

    def test_passes_and_notes_the_clamped_hexes(self):
        got = self.check(self.doc(unplaced=[{"code": "9", "name": None, "sector": "7", "province": "45",
                                             "r": {"nh3": [1.0, "E"]}}]))
        # a folder that is not the country's own web data: the municipalities are not checked, and it says so
        self.assertEqual([lvl for lvl, _ in got], ["NOTE", "NOTE", "PASS"])
        self.assertIn("municipalities not checked", got[0][1])
        self.assertIn("co2 0/1 (0.0%)", got[1][1])
        got = self.check(self.doc(n=1, r={"co2": [0.5, "M"]}))  # under the CO2 domain's 1 t
        self.assertEqual(got[1][0], "WARN")
        self.assertIn("co2 1/1 (100.0%)", got[1][1])

    def test_fails_on_a_complex_far_from_its_municipality(self):
        cell = GRID.cell_at(20.0, 30.0)
        fac = [{"code": "1", "municipality": "Lugar", "province": "01", "cell": cell},
               {"code": "2", "municipality": "Lugar", "province": "01", "cell": cell, "repaired": True},
               {"code": "3", "municipality": "Lugar", "province": "01", "cell": cell},
               {"code": "4", "municipality": "Nadie", "province": "01", "cell": cell}]
        points = {"1": (-10.0, 30.0), "2": (10.0, 30.0), "3": (5.0, 30.0), "4": (-10.0, 30.0)}
        self.assertEqual(B.far_from_town(fac, points, B.Towns(MUNIS)), ["3", "4"])
        # check() runs it on the country's own web data, with the interims
        doc = self.doc(n=2, municipality="Lugar")
        interims = {"siane": {"municipalities": MUNIS},
                    B.SOURCE: {"facilities": [{"code": "0", "lon": -10.0, "lat": 30.0}, {"code": "1", "lon": 5.0, "lat": 30.0}]}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(B, "MIN_COMPLEXES", 1), \
                mock.patch.object(B, "store_web_dir", return_value=Path(d)), mock.patch.object(B, "interim_dir", return_value=Path(d)), \
                mock.patch.object(B, "load_interim", side_effect=interims.__getitem__):
            self.write(Path(d), doc)
            for name in ("siane", B.SOURCE):
                (Path(d) / f"{name}.json").write_text("{}")
            got = B.check(d)
        self.assertEqual(got[-1][0], "FAIL")
        self.assertIn("1 complexes over 5 km from their municipality (1)", got[-1][1])

    def test_fails(self):
        far = GRID.cell_at(55.0, 30.0)  # 35 km away, and in province 45
        doc = self.doc()
        doc["pollutants"]["co2"]["total_t"] += 5
        cases = {"off its province or far": self.doc(cell=far), "sea": self.doc(cell=0),
                 "zero": self.doc(r={"co2": [0.0, "M"]}), "no method": self.doc(r={"co2": [1.0, "X"]}),
                 "a farm's name": self.doc(sector="7"), "totals": doc}
        for name, d in cases.items():
            with self.subTest(name):
                self.assertEqual(self.check(d)[-1][0], "FAIL")
        self.assertEqual(self.check(self.doc(), minimum=5)[-1][0], "FAIL")

    def test_not_spain_or_missing(self):
        self.assertEqual(self.check(None, country="us"), [])
        self.assertEqual(self.check(None)[0][0], "NOTE")


class SpainFileTest(unittest.TestCase):
    """The built sites/es/data/chimeneas.json passes its own check and keeps its promises."""

    def setUp(self):
        if not (SPAIN / B.FILE).exists():
            self.skipTest("chimeneas.json not built")
        self.doc = json.loads((SPAIN / B.FILE).read_text())

    def test_spain(self):
        got = B.check(SPAIN)
        self.assertEqual(got[-1][0], "PASS", got)
        self.assertEqual(got[0][0], "NOTE", got)  # every lens keeps 95 % of its hexes inside its domain

    def test_farms_without_names_and_order(self):
        fac = self.doc["facilities"]
        self.assertTrue(all(f["name"] is None for f in fac + self.doc["unplaced"] if f["sector"] == "7"))
        self.assertTrue(all(f["name"] for f in fac if f["sector"] != "7"))
        self.assertEqual([f["code"] for f in fac], sorted((f["code"] for f in fac), key=int))
        self.assertLessEqual(len(self.doc["unplaced"]), B.MAX_OFF + 25)  # off by their point, and not matched (prtr)
        self.assertGreater(len(fac), 6000)


class CountriesTest(unittest.TestCase):
    def test_only_spain_builds_it(self):
        self.assertIn("spain_chimeneas", builders_for("es"))
        self.assertNotIn("spain_chimeneas", builders_for("us"))
        self.assertEqual(B.COUNTRIES, ("es",))
        self.assertFalse(list(ROOT.glob("sites/us/data/chimeneas*.json")) + list(ROOT.glob("web/data/chimeneas*.json")))


if __name__ == "__main__":
    unittest.main()
