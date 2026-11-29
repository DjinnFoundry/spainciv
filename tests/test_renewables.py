"""Spain's energy lenses: the two raster sources (global_wind_atlas.py, pvgis_irradiacion.py) on the TIFF fixtures,
the 1 km land lattice (spain_lattice.py), the lenses and check of spain_renewables.py, biomass in power_plants_es, and
the energy advisor's sums by province (web/js/ext/advisors/views/energy.js)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import spain_renewables as sr

ROOT = Path(__file__).resolve().parents[1]
TIFF = Path(__file__).parent / "fixtures" / "tiff"
NODE = shutil.which("node")


def window(lon0, lat0, step, width, values):
    return {"name": "w", "lon0": lon0, "lat0": lat0, "dlon": step, "dlat": step, "width": width,
            "height": len(values) // width, "values": values}


def plant(name, fuel, mw, lon=0.0, lat=0.0, offshore=False, source="ppm"):
    return {"name": name, "fuel": fuel, "mw": mw, "lon": lon, "lat": lat, "year": 2020, "offshore": offshore,
            "source": source}


class SourcesTest(unittest.TestCase):
    """`process` of both raster sources on the fixtures: the interim shape of docs/DATA_CONTRACTS.md."""

    def run_source(self, module, cls, files, patches):
        with tempfile.TemporaryDirectory() as d:
            for name, src in files.items():
                shutil.copy(TIFF / src, Path(d, name))
            with mock.patch.object(cls, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)), \
                    mock.patch.multiple(module, **patches):
                return cls().process()

    def test_wind_atlas_interim(self):
        from pipeline.sources.es import global_wind_atlas as gwa

        box = {"spain": (-9.0, 42.0, -5.0, 44.6)}
        with mock.patch("builtins.print"):
            out = self.run_source(gwa, gwa.GlobalWindAtlas, {f: "big.tif" for f in gwa.FILES.values()},
                                  {"READS": [("ESP", 0, {"ceuta": (-9.0, 44.0, -8.5, 44.5)}), ("ESP", 1, box)],
                                   "read_manifest": lambda _id: {}})
        self.assertEqual({k: out[k] for k in ("vintage", "level", "step", "full_step", "height_m")},
                         {"vintage": gwa.VINTAGE, "level": gwa.LEVEL, "step": 0.5, "full_step": 0.0025, "height_m": 100})
        names = [w["name"] for w in out["windows"]]
        self.assertEqual(names, ["ceuta (ESP, level 0)", "spain (ESP, level 1)"])
        w = out["windows"][1]
        self.assertEqual({k: w[k] for k in ("lon0", "lat0", "dlon", "dlat", "width", "height")},
                         {"lon0": -9.0, "lat0": 45.0, "dlon": 0.5, "dlat": 0.5, "width": 8, "height": 6})
        self.assertTrue(all(v is None or round(v, 2) == v for v in w["values"]))  # rounded to 0.01 m/s

    def test_pvgis_interim(self):
        from pipeline.sources.es import pvgis_irradiacion as pv

        out = self.run_source(pv, pv.PvgisIrradiacion, {pv.FILE: "strips.tif"},
                              {"WINDOWS": {"peninsula": (-18.9, 26.4, -16.6, 29.4)}})
        self.assertEqual({k: out[k] for k in ("period", "radiation_db", "step", "level")},
                         {"period": [2005, 2023], "radiation_db": "PVGIS-SARAH3", "step": 0.5, "level": 0})
        w = out["windows"][0]
        self.assertEqual((w["name"], w["width"], w["height"]), ("peninsula", 5, 7))
        self.assertEqual(w["values"][:3], [102, 104, 104])  # 102.5 → 102, 103.5 → 104: whole kWh/m², Python's round
        self.assertEqual(w["values"][15:20], [None] * 5)  # −9999 is null


class LatticeTest(unittest.TestCase):
    """spain_lattice.land_points on a row of four hexes (the last at sea) under one municipality that stops halfway."""

    class Identity:
        def __call__(self, lon, lat):
            return lon, lat

        def inverse(self, x, y):
            return x + 1000, y  # stands in for the Canary inset's shift: points carry the real lon/lat

    def test_points_carry_their_real_position_and_municipality(self):
        from pipeline.build.spain_lattice import land_points
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=countries.COUNTRIES["es"].hex_radius_km, cols=4, rows=1)
        edge = grid.center(1, 0)[0]
        munis = [{"rings": [[[-100, -100], [edge, -100], [edge, 100], [-100, 100]]]}]
        pts = land_points([0, 0, 0, -1], self.Identity(), grid, munis)
        self.assertEqual(sorted(pts), [0, 1, 2])  # the sea hex has none
        self.assertEqual({len(p) for p in pts.values()}, {84})
        self.assertTrue(all(k == 0 for _, _, k in pts[0]))
        self.assertTrue(all(k == -1 for _, _, k in pts[2]))
        self.assertTrue(0 < sum(k == 0 for _, _, k in pts[1]) < 84)
        cx = grid.center(0, 0)[0]
        self.assertTrue(all(abs(lon - 1000 - cx) < 6 for lon, _, _ in pts[0]))


class LensesTest(unittest.TestCase):
    def test_lattice_mean_counts_land_points_with_a_value_only(self):
        win = window(0.0, 1.0, 0.5, 2, [4.0, 6.0, None, 10.0])  # 2 × 2 pixels of 0.5°
        points = {0: [(0.1, 0.9, 0), (0.6, 0.9, 0), (0.1, 0.4, 0), (0.6, 0.4, -1)],  # NaN pixel and a sea point
                  1: [(0.1, 0.4, 0), (5.0, 5.0, 0)],  # a null pixel and a point off the raster
                  2: [(0.6, 0.9, 3)]}
        self.assertEqual(sr.lattice_mean(points, [win], 4, 2), [5.0, None, 6.0, None])
        self.assertEqual(sr.lattice_mean({0: [(0.1, 0.9, 0), (0.6, 0.9, 0)], 1: [(0.1, 0.9, 0), (0.1, 0.9, 0),
                                                                                  (0.6, 0.9, 0)]}, [win], 2, 0),
                         [5, 5])  # whole numbers; 14 / 3 = 4.67 → 5

    def test_the_first_window_with_a_value_wins(self):
        fine = window(0.0, 1.0, 0.5, 2, [None, 7.0, None, None])
        coarse = window(0.0, 1.0, 1.0, 1, [3.0])
        at = sr.sampler([fine, coarse])
        self.assertEqual((at(0.6, 0.9), at(0.1, 0.9), at(1.5, 0.5)), (7.0, 3.0, None))

    def test_installed_sums_renewables_with_biomass_and_offshore(self):
        plants = [plant("Las Majas Wind Farm", "wind", 48), plant("Gasset Solar Farm", "solar", 258),
                  plant("Biomasa X", "biomass", 50), plant("Embalse", "hydro", 30), plant("Bombeo", "pumped_storage", 900),
                  plant("Bateria", "battery", 20), plant("Ciclo", "gas", 400), plant("Mar", "wind", 5, offshore=True),
                  plant("Lejos", "solar", 1)]
        cells = {"Las Majas Wind Farm": 0, "Gasset Solar Farm": 0, "Biomasa X": 1, "Embalse": 1, "Mar": 2}
        renew = sr.renewable_plants(plants)
        self.assertEqual([p["name"] for p in renew],
                         ["Las Majas Wind Farm", "Gasset Solar Farm", "Biomasa X", "Embalse", "Mar", "Lejos"])
        calls = []

        def by_name(p):
            def f(lon, lat, rings=1):
                calls.append((p["name"], rings))
                return 0, 0, cells.get(p["name"], -1)
            return f
        placed, off = [], []
        for p in renew:
            got, gone = sr.place_plants([p], by_name(p))
            placed += got
            off += gone
        self.assertEqual([p["name"] for p in off], ["Lejos"])
        self.assertIn(("Mar", sr.OFFSHORE_RINGS), calls)  # an offshore plant reaches OFFSHORE_RINGS rings at once
        self.assertEqual([c for c in calls if c[0] == "Lejos"], [("Lejos", 1), ("Lejos", sr.OFFSHORE_RINGS)])
        sited = {(id(placed[1][0]), 0)}  # the solar plant is a map site on its own
        out = sr.installed(placed, owner=[0, 0, 0, 1, 1, -1], provinces=["50", "35"], sited=sited)
        self.assertEqual(out["values"], [306, 80, 5.0, None, None, None])  # 48 + 258; 50 + 30; then hexes with none
        self.assertEqual([[out["names"][k]["es"] for k in ks] for ks in out["labels"][:3]],
                         [["Planta solar Gasset (258 MW)", "Parque eólico Las Majas (48 MW)"],
                          ["Biomasa X (50 MW)", "Embalse (hidráulica, 30 MW)"], ["Mar (eólica, 5 MW)"]])
        self.assertEqual(out["names"][0]["en"], "Las Majas Wind Farm (48 MW)")
        self.assertEqual((out["sited"], out["partial_states"]), ([1], [1]))
        self.assertEqual(sr.by_fuel(placed), {"biomass": (1, 50.0), "hydro": (1, 30.0), "solar": (1, 258.0),
                                              "wind": (2, 53.0)})

    def test_a_hex_without_a_plant_is_null_and_the_canary_provinces_are_partial(self):
        placed = [(plant("Granadilla", "wind", 12.5, source="osm"), 1), (plant("Mini", "solar", 4.04), 2),
                  (plant("Mini 2", "solar", 0.5), 2)]
        out = sr.installed(placed, owner=[0, 0, 1, 1], provinces=["38", "28"])
        self.assertEqual(out["values"], [None, 13, 4.5, None])  # whole MW from 10 MW, 0.1 MW below
        self.assertEqual(out["partial_states"], [0])
        self.assertEqual((sr.mw_value(24.49), sr.mw_value(24.4999999999), sr.mw_value(9.96), sr.mw_value(0.04)), (24, 25, 10, 0.0))

    def test_plant_line_names_the_fuel_only_when_the_name_does_not(self):
        lines = [sr.plant_line(plant(n, f, mw)) for n, f, mw in [
            ("Las Majas Wind Farm", "wind", 48), ("Belesar", "hydro", 225), ("Central hidroeléctrica El Mulato", "hydro", 0.8),
            ("Andalusia Solar Clxxvii", "solar", 6.8)]]
        self.assertEqual([l["es"] for l in lines], ["Parque eólico Las Majas (48 MW)", "Belesar (hidráulica, 225 MW)",
                                                    "Central hidroeléctrica El Mulato (0,8 MW)",
                                                    "Andalucía Solar CLXXVII (6,8 MW)"])
        self.assertEqual([l["en"] for l in lines], ["Las Majas Wind Farm (48 MW)", "Belesar (hydro, 225 MW)",
                                                    "Central hidroeléctrica El Mulato (hydro, 0.8 MW)",
                                                    "Andalusia Solar CLXXVII (6.8 MW)"])

    def test_sited_plants_are_the_lone_plants_of_a_map_site(self):
        big, small, a, b = (plant("Big Hydro", "hydro", 300), plant("Small Hydro", "hydro", 30),
                            plant("A Wind Farm", "wind", 100), plant("B Wind Farm", "wind", 100))
        sites = [("hydro", 0, [(big, 0, 0)]), ("wind", 1, [(a, 0, 0), (b, 0, 0)])]  # spain_resources.plant_sites
        with mock.patch.object(sr, "plant_sites", lambda ps, place: sites):
            self.assertEqual(sr.sited_plants([big, small, a, b], None), {(id(big), 0)})

    def test_lens_contract(self):
        gwa = {"height_m": 100}
        pvgis = {"period": [2005, 2023]}
        data = {"values": [1.0], "names": ["x"], "labels": [[0]]}
        totals = {f: (1, 1000.0) for f in sr.RENEWABLE}
        data |= {"sited": [], "partial_states": [1]}
        lenses = [sr.wind_lens(gwa, [5.0]), sr.solar_lens(pvgis, [1800]), sr.power_lens(data, totals, 7000, 72)]
        self.assertEqual([l["id"] for l in lenses], list(sr.LENSES))
        for l in lenses:
            self.assertEqual((l["group"], bool(l["note"]), bool(l["emoji"])), ("energy", True, True))
            for k in ("name", "unit", "description", "note"):
                self.assertEqual(set(l[k]), {"es", "en"}, (l["id"], k))
        wind, sun, power = lenses
        self.assertEqual((wind["format"], wind["decimals"], wind["scale"], wind["higher_is"]), ("float", 1, "linear", "good"))
        self.assertEqual((sun["format"], sun["scale"], "decimals" in sun), ("int", "linear", False))
        self.assertEqual((power["format"], power["scale"], power["higher_is"], power["touch_details"]),
                         ("float", "log", "neutral", True))
        self.assertEqual((power["decimals"], power["whole_from"]), (1, 10))
        self.assertEqual(power["null_label"]["es"], "Ninguna central renovable en la lista")
        self.assertIn("1173 MW", power["note"]["es"])
        self.assertIn("1173 MW", power["partial_label"]["es"])
        self.assertIn("33,3 GW", power["description"]["es"])  # REE: 22.1 % of 150.8 GW
        self.assertIn("17,0 GW hidráulicos", power["description"]["es"])  # REE: 11.3 % of 150.8 GW
        self.assertIn("16,0 GW más que la lista", power["description"]["es"])  # 17.0 − 1.0
        self.assertIn("unos 3,6 GW", power["description"]["es"])  # 7.0 GW of the list's pumped storage − REE's 3.4
        self.assertIn(str(sr.CLUSTER_MIN["wind"]), power["description"]["en"])
        self.assertTrue(wind["null_label"])


class CheckTest(unittest.TestCase):
    """spain_renewables.check on a toy map: three land hexes of Zaragoza, one of Las Palmas, one sea hex."""

    OWNER = [0, 0, 0, 1, -1]
    STATES = ["50", "35"]
    PLANTS = [plant("Las Majas", "wind", 48), plant("Solar", "solar", 10), plant("Ciclo", "gas", 400)]

    def lenses(self, partial=(1,), **over):
        values = {"wind_speed": [7.1, 6.0, 5.5, 8.0, None], "solar_ghi": [1700, 1720, 1690, 2100, None],
                  "renewables_mw": [48, 10, None, None, None]}
        values.update(over)
        return [{"id": k, "group": "energy", "format": sr.LENSES[k]["format"], "note": "n", "values": v}
                | ({"partial_states": list(partial)} if k == "renewables_mw" else {}) for k, v in values.items()]

    def run_check(self, lenses, plants=None, cells=None):
        world = {"owner": self.OWNER, "states": self.STATES, "county": [0, 0, 0, 1, -1], "counties": ["50297", "35016"]}
        interims = {"_world": world, "power_plants_es": {"plants": plants or self.PLANTS},
                    "siane": {"municipalities": [{"geoid": "50297", "name": "Zaragoza"},
                                                 {"geoid": "35016", "name": "Las Palmas"}]}}
        cells = cells or {"Las Majas": 0, "Solar": 1}
        with tempfile.TemporaryDirectory() as d:
            Path(d, "lenses.json").write_text(json.dumps({"lenses": lenses}))
            with mock.patch.object(sr, "load_interim", interims.__getitem__), \
                    mock.patch.object(sr, "Placer", lambda w: lambda lon, lat, rings=1: (0, 0, -1)), \
                    mock.patch.object(sr, "place_plants", lambda ps, place: (
                        [(p, cells[p["name"]]) for p in ps if p["name"] in cells],
                        [p for p in ps if p["name"] not in cells])), \
                    mock.patch.object(sr, "pinned_files", lambda: []), \
                    mock.patch.object(sr, "active", lambda: countries.COUNTRIES["es"]):
                return sr.check(d)

    def levels(self, out):
        return [level for level, _ in out]

    def test_pass_with_its_notes(self):
        out = self.run_check(self.lenses())
        self.assertEqual(self.levels(out), ["PASS", "NOTE", "NOTE", "NOTE", "NOTE", "NOTE", "NOTE"], out)
        self.assertIn("windiest hexes Las Palmas 8.0, Zaragoza 7.1", out[1][1])
        self.assertIn("with installed capacity 0, without 1", out[4][1])

    def test_fail_cases(self):
        cases = {
            "lens solar_ghi missing": [l for l in self.lenses() if l["id"] != "solar_ghi"],
            "wind outside": self.lenses(wind_speed=[7.1, 16.0, 5.5, 8.0, None]),
            "irradiation outside": self.lenses(solar_ghi=[1700, 900, 1690, 2100, None]),
            "without irradiation": self.lenses(solar_ghi=[1700, None, 1690, 2100, None]),
            "not the sum of their placed plants": self.lenses(renewables_mw=[48, 12, None, None, None]),
            "null without one": self.lenses(renewables_mw=[48, 10, 0, None, None]),
            "partial_states": self.lenses(partial=()),
            "format": [{**l, "format": "int"} if l["id"] == "wind_speed" else l for l in self.lenses()],
        }
        for msg, lenses in cases.items():
            with self.subTest(msg):
                out = self.run_check(lenses)
                self.assertEqual(self.levels(out)[0], "FAIL", out)
                self.assertTrue(any(msg in m for _, m in out), out)
        out = self.run_check(self.lenses(), plants=self.PLANTS + [plant("Perdida", "solar", 3)])
        self.assertTrue(any("off the map" in m for _, m in out), out)

    def test_a_plant_named_after_a_canary_place_must_be_on_the_islands(self):
        plants = [plant("Las Majas", "wind", 48), plant("Montaña De Arinaga Wind Farm", "wind", 10)]
        out = self.run_check(self.lenses(renewables_mw=[48, 10, None, None, None]), plants=plants,
                             cells={"Las Majas": 0, "Montaña De Arinaga Wind Farm": 1})
        self.assertEqual(self.levels(out)[0], "FAIL", out)
        self.assertTrue(any("Canary place" in m and "Arinaga" in m for _, m in out), out)
        out = self.run_check(self.lenses(renewables_mw=[48, None, None, 10, None]), plants=plants,
                             cells={"Las Majas": 0, "Montaña De Arinaga Wind Farm": 3})
        self.assertEqual(self.levels(out)[0], "PASS", out)

    def test_review_notes_find_near_duplicates_and_stacks(self):
        trillo = [plant("Cifuentes Trillo Solar Farm", "solar", 626, -2.6312, 40.709),
                  plant("Trillo Node Solar Farm", "solar", 626, -2.5909, 40.7048),
                  plant("Far Solar Farm", "solar", 626, -1.0, 40.7), plant("Wind Trillo", "wind", 626, -2.6, 40.7)]
        self.assertEqual([(a["name"], b["name"]) for a, b in sr.near_duplicates(trillo)],
                         [("Cifuentes Trillo Solar Farm", "Trillo Node Solar Farm")])
        centroid = [plant(n, "wind", mw, -0.7839, 41.6517) for n, mw in (("San Roque", 30), ("Montanes", 40),
                                                                           ("Odon De Buen", 20))]
        self.assertEqual(sr.stacks(centroid + trillo), [centroid])
        self.assertEqual(sr.stacks(centroid[:2] + trillo), [])
        notes = sr.review_notes(centroid + trillo)
        self.assertIn("1 pairs", notes[0][1])
        self.assertIn("San Roque, Montanes, Odon De Buen 90 MW", notes[1][1])

    def test_too_many_hexes_without_wind(self):
        with mock.patch.object(sr, "MAX_NULL_WIND", 0):
            out = self.run_check(self.lenses(wind_speed=[7.1, None, 5.5, 8.0, None]))
        self.assertTrue(any("without wind" in m for _, m in out), out)

    def test_us_map_has_no_energy_check(self):
        with mock.patch.object(sr, "active", lambda: countries.COUNTRIES["us"]):
            self.assertEqual(sr.check("/nowhere"), [])


class PowerAndResourcesTest(unittest.TestCase):
    def test_solid_biomass_is_kept_and_the_map_does_not_show_it(self):
        from pipeline.build.spain_resources import RANK, type_of
        from pipeline.sources.es.power import ppm_fuel

        self.assertEqual(ppm_fuel({"Fueltype": "Solid Biomass", "Technology": "Steam Turbine"}), "biomass")
        self.assertEqual(ppm_fuel({"Fueltype": "Hydro", "Technology": "Pumped Storage"}), "pumped_storage")
        self.assertNotIn(type_of("biomass"), RANK)  # resources.json and the provinces' energy stay as they were

    def test_regional_plant_names_in_spanish(self):
        from pipeline.build.spain_resources import plant_name

        self.assertEqual(plant_name("Community Of Madrid Solar")["es"], "Comunidad de Madrid Solar")
        self.assertEqual(plant_name("Northwest Coast Solar")["es"], "Costa Noroeste Solar")
        self.assertEqual(plant_name("Northwest Coast Solar")["en"], "Northwest Coast Solar")
        cases = {"Valencian Community Solar Lxix": "Comunitat Valenciana Solar LXIX", "Upper Emporda Solar": "Alt Empordà Solar",
                 "Bajo Guadalentin Solar Xv": "Bajo Guadalentín Solar XV",
                 "Bajo Aragon Caspe Baix Arago Casp Solar": "Bajo Aragón-Caspe Solar",
                 "Mequinenza Mequinensa Bajo Cinca Baix Cinca Solar": "Mequinenza Bajo Cinca Solar",
                 "Saica Mill Zaragoza": "Fábrica de Saica en Zaragoza", "Jose Maria Oriol": "José María Oriol",
                 "Extremadura Solar Cvii": "Extremadura Solar CVII", "Almaraz II": "Almaraz II", "Vic Solar": "Vic Solar"}
        self.assertEqual({k: plant_name(k)["es"] for k in cases}, cases)

    def test_no_english_region_word_in_the_spanish_lens(self):
        import re

        lens = next(l for l in json.loads((ROOT / "sites" / "es" / "data" / "lenses.json").read_text())["lenses"]
                    if l["id"] == "renewables_mw")
        english = re.compile(r"\b(Community|Upper|Lower|Coast|Bay|Of|Mill)\b")
        roman = re.compile(r"\b(?=[ivxlcdm]*[IVXLCDM])[IVXLCDM][ivxlcdm]+\b")
        self.assertEqual([n for n in lens["names"] if english.search(n) or roman.search(n)], [])

    def test_power_plant_fixes(self):
        from pipeline.sources.es import power

        rows = [plant("Trillo Node Solar Farm", "solar", 626), plant("Montana De Arinaga Wind Farm", "wind", 19),
                plant("El Hierro Hidroeolico Wind Farm", "wind", 12), plant("Keep", "solar", 1)]
        out = power.apply_fixes(rows, power.PPM_FIXES, lambda p: p["name"])
        self.assertEqual([(p["name"], p["lon"], p["lat"]) for p in out],
                         [("Montaña De Arinaga Wind Farm", -15.4461, 27.90658), ("Keep", 0.0, 0.0)])
        with self.assertRaisesRegex(ValueError, "match no plant.*Trillo Node"):
            power.apply_fixes(rows[1:], power.PPM_FIXES, lambda p: p["name"])
        self.assertEqual(power.osm_fuel({"plant:source": "hydro", "plant:method": "water-pumped-storage"}), "pumped_storage")
        self.assertEqual(power.osm_fuel({"plant:source": "hydro", "plant:storage": "yes"}), "pumped_storage")
        self.assertEqual(power.osm_fuel({"plant:source": "wind;solar"}), "wind")
        self.assertEqual(power.osm_name({"type": "relation", "id": 1, "tags": {"name": "parque eólico Punta Teno"}}),
                         "Parque eólico Punta Teno")
        self.assertEqual(power.osm_name({"type": "way", "id": 7, "tags": {}}), "OSM way 7")

    def test_the_interim_has_the_fixes(self):
        path = ROOT / "data" / "interim" / "es" / "power_plants_es.json"
        if not path.exists():
            self.skipTest("no interim")
        plants = json.loads(path.read_text())["data"]["plants"]
        names = {p["name"] for p in sr.renewable_plants(plants)}
        self.assertFalse(names & {"Trillo Node Solar Farm", "El Hierro Hidroeolico Wind Farm", "Central hidroeléctrica"})
        self.assertIn("Montaña De Arinaga Wind Farm", names)
        gorona = [p["fuel"] for p in plants if p["name"] == "Central hidroeléctrica" and p["source"] == "osm"]
        self.assertEqual(gorona, ["pumped_storage"])  # Gorona del Viento's hydro, left out of the lens


class WindAtlasFetchTest(unittest.TestCase):
    """global_wind_atlas.fetch downloads only with GWA_DOWNLOAD=1; a file put there by hand must be the pinned one."""

    def run_fetch(self, files, env, pins):
        from pipeline.core import fetch
        from pipeline.sources.es import global_wind_atlas as gwa

        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / gwa.GlobalWindAtlas.info.id
            raw.mkdir()
            for name in files:
                shutil.copy(TIFF / "strips.tif", raw / name)
            with mock.patch.object(fetch, "RAW", Path(d)), mock.patch.dict("os.environ", env, clear=False), \
                    mock.patch.object(gwa.GlobalWindAtlas, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(gwa.GlobalWindAtlas, "download") as download, \
                    mock.patch.object(gwa, "SHA256", pins):
                gwa.GlobalWindAtlas().fetch()
                return download, fetch.read_manifest(gwa.GlobalWindAtlas.info.id)

    def test_by_hand_or_with_the_flag(self):
        import hashlib
        from pipeline.sources.es import global_wind_atlas as gwa

        sha = hashlib.sha256((TIFF / "strips.tif").read_bytes()).hexdigest()
        pins = {iso: sha for iso in gwa.FILES}
        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop(gwa.DOWNLOAD_ENV, None)
            with self.assertRaisesRegex(FileNotFoundError, "by hand"):
                self.run_fetch([], {}, pins)
            download, manifest = self.run_fetch(gwa.FILES.values(), {}, pins)
        download.assert_not_called()
        entry = manifest[gwa.FILES["ESP"]]
        self.assertEqual((entry["sha256"], entry["url"]), (sha, gwa.CDN.format(file=gwa.FILES["ESP"])))
        self.assertIn("by hand", entry["note"])
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            self.run_fetch(gwa.FILES.values(), {}, {iso: "0" * 64 for iso in gwa.FILES})
        download, _ = self.run_fetch([], {gwa.DOWNLOAD_ENV: "1"}, pins)
        self.assertEqual(download.call_count, 2)


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorJsTest(unittest.TestCase):
    def test_sums_by_province(self):
        js = ROOT / "web" / "js" / "ext" / "advisors" / "views" / "energy.js"
        lenses = [{"values": [6.0, 8.0, None, 5.0, 1.0]}, {"values": [1700, 1800, 1750, None, 9]},
                  {"values": [10.0, None, 5.5, None, 3.0], "partial_states": [1]}]
        script = (f"import({json.dumps(js.as_uri())}).then((m) => console.log(JSON.stringify("
                  f"[m.RENEW_LENSES, m.renewablesByProvince({json.dumps(lenses)}, [0, 0, 0, 1, -1], 2)])));")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True,
                             cwd=ROOT)
        ids, rows = json.loads(out.stdout)
        self.assertEqual(ids, list(sr.LENSES))
        self.assertEqual(rows, [{"wind": 7.0, "sun": 1750, "mw": 15.5}, {"wind": 5.0, "sun": None, "mw": None}])

    def test_no_section_without_the_energy_lenses(self):
        """The US map (or a Spain without the lenses): renewSection returns null and never touches the element."""
        js = ROOT / "web" / "js" / "ext" / "advisors" / "views" / "energy.js"
        script = (f"import({json.dumps(js.as_uri())}).then((m) => {{"
                  "const el = new Proxy({}, { get(_, k) { throw new Error('touched ' + String(k)); } });"
                  "const out = [new Map(), new Map([['wind_speed', {}], ['solar_ghi', {}]]), undefined].map((lensById) =>"
                  " m.renewSection(el, { app: { lensById }, states: [], link: {}, region: 'x' }));"
                  "console.log(JSON.stringify(out)); });")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True,
                             cwd=ROOT)
        self.assertEqual(json.loads(out.stdout), [None, None, None])


if __name__ == "__main__":
    unittest.main()
