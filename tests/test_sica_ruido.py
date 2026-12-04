"""The night noise source (pipeline/sources/es/sica_ruido.py): SICA's page and its two base64 alphabets, the host
rewrite, the pinned list and its diff, the archives (zip, a zip in a zip, a bare GeoPackage, RAR/7z without bsdtar),
the trimmed GeoPackage, the two exposure schemas, the preferred exposure type, the bands, prefixed table names, a WAL
file, and the failures that keep a file from being half read. Fixtures: tests/make_noise_gpkg_fixture.py."""

import base64
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from make_noise_gpkg_fixture import ORIGIN, agg_rows, exposure_rows, make, square
from pipeline.core.geo import LambertAzimuthalEllipsoid
from pipeline.core.gpkg import connect
from pipeline.sources.es import sica_ruido as R

B64 = lambda s: base64.b64encode(s.encode()).decode().rstrip("=")  # noqa: E731
URLSAFE = lambda s: base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")  # noqa: E731
PATH = "/home/sicaweb/domains/sicaweb.cedex.es/public/panel/uploads/ftp/"


def link(name: str, file: str, note: str = "ZIP · 0,05 GB · 2025-02-06", enc=B64) -> str:
    return (f'<li class="sica-gz-item"><a class="sica-gz-link" href="https://sicaweb.cedex.es/wp-content/themes/'
            f'sica-cedex/dl.php?f={enc(PATH + file)}&#038;n={enc(name + ".zip")}">{name}</a>\n'
            f'<span class="sica-gz-ext">{note}</span></li>')


def section(title: str, *links: str) -> str:
    return (f'<details class="sica-gz-accordion"><summary class="sica-gz-summary"><span class="sica-gz-arrow">▶</span>'
            f'<span>{title}</span><span class="sica-gz-count">{len(links)}</span></summary><ul>{"".join(links)}</ul>'
            f'</details>')


PAGE = section("Aglomeraciones", link("Burgos", "2025-02-06-13-15-23-AytBUR_MER_CE.zip"),
               link("Logroño", "2023-06-14-11-13-34-AYTO_LOGROÑO_MER_CE.rar", enc=URLSAFE)) + \
    section("Carreteras", link("Carreteras del Estado de Soria", "2024-09-11-18-44-27-MITMS_DGC_Soria_MER_CE.zip"))


class PageTest(unittest.TestCase):
    def test_both_alphabets(self):
        text = "Logroño.zip"  # SICA writes its name TG9ncm_DsW8uemlw: only the URL-safe alphabet reads it
        self.assertEqual(URLSAFE(text), "TG9ncm_DsW8uemlw")
        self.assertEqual(R.unb64(B64(text)), text)
        self.assertEqual(R.unb64(URLSAFE(text)), text)
        with self.assertRaises(ValueError):
            R.unb64("%%%")

    def test_host_rewrite(self):
        self.assertEqual(R.miteco_url("https://sicaweb.cedex.es/x/dl.php?f=a&n=b"),
                         "https://sicaweb.miteco.gob.es/x/dl.php?f=a&n=b")
        self.assertEqual(R.miteco_url("https://example.org/a"), "https://example.org/a")

    def test_parse_page(self):
        got = R.parse_page(PAGE)
        self.assertEqual([(g["kind"], g["name"]) for g in got],
                         [("agglomeration", "Burgos"), ("agglomeration", "Logroño"), ("road", "Carreteras del Estado de Soria")])
        self.assertEqual(got[1]["file"], "2023-06-14-11-13-34-AYTO_LOGROÑO_MER_CE.rar")
        self.assertTrue(all(g["url"].startswith("https://sicaweb.miteco.gob.es/") for g in got))
        self.assertTrue(all("&n=" in g["url"] for g in got))  # the page's &#038; unescaped
        with self.assertRaises(RuntimeError):
            R.parse_page("<p>nothing</p>")
        with self.assertRaises(RuntimeError):
            R.parse_page(section("Puertos", link("X", "x.zip")))

    def test_pin_diff(self):
        offered = R.parse_page(PAGE)
        pinned = [{"file": "2025-02-06-13-15-23-AytBUR_MER_CE.zip"}, {"file": "gone.zip"},
                  {"file": "2024-09-11-18-44-27-MITMS_DGC_Soria_MER_CE.zip"}]
        self.assertEqual(R.pin_diff(offered, pinned),
                         {"new": ["2023-06-14-11-13-34-AYTO_LOGROÑO_MER_CE.rar"], "gone": ["gone.zip"]})

    def test_pinned_list(self):
        rows = R.read_pinned()
        self.assertEqual(len(rows), 133)  # every download of the page on 2026-12-04
        self.assertEqual({r["kind"] for r in rows}, {"agglomeration", "rail", "road", "airport"})
        skipped = {r["key"]: r["reason"] for r in rows if r["use"] == "skip"}
        self.assertEqual(sorted(skipped.values()), ["superseded", "third_phase_xls", "third_phase_xls"])
        self.assertTrue(all(r["ume"] and r["label"] for r in rows if r["kind"] == "agglomeration"))
        self.assertTrue(all(not r["ume"] for r in rows if r["kind"] != "agglomeration"))


class BandTest(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(R.band("Lnight5559"), (55, 59))
        self.assertEqual(R.band("LnightGreaterThan70"), (70, None))
        self.assertEqual(R.band("LnightLowerThan40"), (0, 39))
        for bad in ("Lden5559", None, "Lnight5955", "Lnight57", "Lnightly"):
            with self.assertRaises(ValueError):
                R.band(bad)

    def test_author_spellings(self):
        spelled = {"LnightThan70": "LnightGreaterThan70", "LnightGreatherThan70": "LnightGreaterThan70",
                   "Lnight6054": "Lnight6064", "Lnigth5054": "Lnight5054", "LnightL5559": "Lnight5559",
                   "Lnigh5559": "Lnight5559", "Ln6569": "Lnight6569", "LnGreaterThan70": "LnightGreaterThan70",
                   "Lnight4549\n": "Lnight4549", "Lnight55": "Lnight5559", "Lnight70": "LnightGreaterThan70",
                   "Lden5559": None, "Ld5559": None, None: None}
        self.assertEqual({k: R.canonical_band(k) for k in spelled}, spelled)

    def test_levels(self):
        self.assertEqual([R.level(c) for c in ("Lnight5054", "Lnight5559", "Lnight6064", "Lnight6569", "Lnight7074",
                                                "LnightGreaterThan70", "LnightGreaterThan75")],
                         [None, "5559", "6064", "6569", "70", "70", "70"])

    def test_sources(self):
        self.assertEqual(R.source_of("NoiseContours_roadsInAgglomeration_Lnight"), "road")
        self.assertEqual(R.source_of("X_2022 — NoiseContours_majorAirportsIncludingAgglomeration_Lnight"), "air")
        with self.assertRaises(ValueError):
            R.source_of("NoiseContours_shipsInAgglomeration_Lnight")


class GeoPackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def road(self, name="r.gpkg", **kw):
        contours = {"majorRoadsIncludingAgglomeration": [
            ("Lnight5054", "C_AGE_42_A-2_003", [square(0, 0, 1000)]),
            ("Lnight5559", "C_AGE_42_A-2_003", [square(0, 0, 500)]),
            ("Lnight6064", "C_AGE_42_N-111_001", [square(2000, 0, 100)]),
        ]}
        rows = exposure_rows("C_AGE_42_A-2_003", {"Lnight5054": 9, "Lnight5559": 4, "LnightGreaterThan70": 1}) + \
            exposure_rows("C_AGE_42_A-2_003", {"Lnight5559": 2}, municipality="42113") + \
            exposure_rows("C_AGE_42_A-2_003", {"Lnight5559": 1000}, type_="mostExposedFacadeIncludingAgglomeration") + \
            exposure_rows("C_AGE_42_N-111_001", {"Lnight6064": 7})
        return make(self.d / name, contours=contours, exposure=rows, **kw)

    def test_trim_keeps_lnight_and_exposure(self):
        src = self.road()
        out = self.d / "kept" / "t.gpkg"
        tables = R.trim(src, out)
        self.assertEqual(tables, ["ExposureValue", "NoiseContours_majorRoadsIncludingAgglomeration_Lnight"])
        with connect(out) as con:
            self.assertEqual(con.execute("pragma application_id").fetchone()[0], 1196444487)
            names = {t for (t,) in con.execute("select table_name from gpkg_contents")}
            self.assertEqual(names, set(tables))
            self.assertEqual(con.execute("select count(*) from gpkg_geometry_columns").fetchone()[0], 1)
            self.assertEqual(con.execute("select srs_id from gpkg_spatial_ref_sys").fetchone()[0], 3035)
        self.assertFalse(out.with_name("t.gpkg.part").exists())

    def test_read_road(self):
        g = R.read_gpkg(self.road(), "road")
        a2 = g["units"]["C_AGE_42_A-2_003"]
        # the two municipalities add up, the other exposure type is left out, 70 and over in one band
        self.assertEqual(a2["people"], {"5559": 6, "6064": 0, "6569": 0, "70": 1})
        self.assertEqual((a2["people_55"], a2["municipalities"], a2["source"]), (7, 2, "road"))
        samples = sum(v[i + 1] - v[i] for v in a2["loud"]["road"].values() for i in range(0, len(v), 2))
        self.assertEqual(samples, 100)  # a 500 m square on the 50 m lattice
        mapped = sum(v[i + 1] - v[i] for v in g["mapped"].values() for i in range(0, len(v), 2))
        self.assertEqual(mapped, 400 + 4)  # the 1 km square and the 100 m one, each sample once

    def test_agglomeration_schema(self):
        contours = {"roadsInAgglomeration": [("Lnight5559", "Ag_CYL_21", [square(0, 0, 100)])],
                    "allSourcesInAgglomeration": [("Lnight5559", "Ag_CYL_21", [square(0, 0, 200)])]}
        rows = agg_rows("09059", "agglomerationRoad", {"Lnight5559": 10}) + \
            agg_rows("09059", "agglomerationAllSources", {"Lnight5559": 30, "Lnight6064": 5})
        g = R.read_gpkg(make(self.d / "a.gpkg", kind="agglomeration", contours=contours, exposure=rows),
                        "agglomeration", "Ag_CYL_21")
        u = g["units"]["Ag_CYL_21"]  # named by the pinned code, whatever the file calls it
        self.assertEqual((u["source"], u["people_55"]), ("all", 35))
        self.assertEqual(sorted(u["loud"]), ["road"])  # the all-sources map gives figures, not area
        road_only = make(self.d / "b.gpkg", kind="agglomeration", contours=contours,
                         exposure=agg_rows("09059", "agglomerationRoad", {"Lnight5559": 10}))
        self.assertEqual(R.read_gpkg(road_only, "agglomeration", "Ag_CYL_21")["units"]["Ag_CYL_21"]["source"], "road")
        two_ids = make(self.d / "d.gpkg", kind="agglomeration", contours=contours,  # Tenerife names it twice
                       exposure=agg_rows("09059", "agglomerationRoad", {"Lnight5559": 10})
                       + agg_rows("Ag_X", "agglomerationAllSources", {"Lnight5559": 30}))
        self.assertEqual(R.read_gpkg(two_ids, "agglomeration", "Ag_CYL_21")["units"]["Ag_CYL_21"]["people_55"], 30)
        two = make(self.d / "c.gpkg", kind="agglomeration", contours=contours,
                   exposure=rows + agg_rows("99999", "agglomerationRoad", {"Lnight5559": 1}))
        with self.assertRaisesRegex(RuntimeError, "two different road figures"):
            R.read_gpkg(two, "agglomeration", "Ag_CYL_21")

    def test_prefixed_tables_and_placeholders(self):
        contours = {"roadsInAgglomeration": [("Lnight5559", "Ag_MAD_38", [square(0, 0, 100)])],
                    "airportsInAgglomeration": [(None, None, None)]}  # Fuenlabrada's empty row
        path = make(self.d / "f.gpkg", kind="agglomeration", contours=contours, prefix="SPA_DF4_8_Template — ",
                    exposure=agg_rows("28058", "agglomerationRoad", {"Lnight5559": 3}))
        kept = self.d / "f2.gpkg"
        self.assertEqual(len(R.trim(path, kept)), 3)
        self.assertEqual(R.read_gpkg(kept, "agglomeration", "Ag_MAD_38")["units"]["Ag_MAD_38"]["people_55"], 3)

    def test_agglomeration_in_hundreds_and_reported(self):
        # Getafe's file: every band in hundreds of people, below 55 dB too (PEOPLE_IN_HUNDREDS)
        contours = {"roadsInAgglomeration": [("Lnight5559", "Ag_MAD_39", [square(0, 0, 100)])]}
        rows = agg_rows("AG_ES_30_28065", "agglomerationAllSources", {"LnightLowerThan40": 1215, "Lnight4044": 261,
                                                                      "Lnight4549": 217, "Lnight5054": 143,
                                                                      "Lnight5559": 65, "Lnight6064": 21,
                                                                      "Lnight6569": 2, "LnightGreaterThan70": 1})
        path = make(self.d / "getafe.gpkg", kind="agglomeration", contours=contours, exposure=rows)
        raw = R.read_gpkg(path, "agglomeration", "Ag_MAD_39")["units"]["Ag_MAD_39"]
        self.assertEqual((raw["people_55"], raw["reported"]), (89, 1925))
        u = R.read_gpkg(path, "agglomeration", "Ag_MAD_39", hundreds=True)["units"]["Ag_MAD_39"]
        self.assertEqual(u["people"], {"5559": 6500, "6064": 2100, "6569": 200, "70": 100})
        self.assertEqual((u["people_55"], u["reported"]), (8900, 192_500))
        self.assertEqual(R.PEOPLE_IN_HUNDREDS, {"ag_getafe", "ag_torrejon_de_ardoz"})

    def test_unit_key(self):
        same = [("C_NAV_31_AP-15_001", "C_NAV_AP-15_001"), ("C_NAV_31_NA-150_2", "C_NAV_NA-150_002"),
                ("F_MAD_28_Línea_5", "RL_ES_30_Línea_5"), ("C_CAT_07_GI-682", "C_CAT_17_GI-682"),
                ("C_GAL_15_AC_164", "C_GAL_15_AC-164"), ("C_CAT_BP-5002_001", "C_CAT_08_BP-5002_001")]
        for a, b in same:
            self.assertEqual(R.unit_key(a), R.unit_key(b), (a, b))
        for a, b in (("F_EUS_48_MB-1_2", "F_EUS_48_MB-1"), ("C_VAL_12_CV-10", "C_VAL_12_CV-149"),
                     ("C_NAV_31_NA-240-A", "C_NAV_N-240-A")):
            self.assertNotEqual(R.unit_key(a), R.unit_key(b), (a, b))

    def test_contours_and_figures_named_two_ways(self):
        contours = {"majorRoadsIncludingAgglomeration": [
            ("Lnight5559", "C_NAV_31_AP-15_001", [square(0, 0, 100)]),
            ("Lnight5054", "C_NAV_31_AP-15_001", [square(0, 0, 300)]),
            ("Lnight5559", "C_NAV_31_NA-150_2", [square(1000, 0, 100)]),
            ("Lnight5559", "C_NAV_31_NA-240-A", [square(2000, 0, 100)]),
            ("Lnight5559", "C_NAV_31_NA-9", [square(3000, 0, 100)])]}
        rows = exposure_rows("C_NAV_AP-15_001", {"Lnight5559": 100}) + exposure_rows("C_NAV_NA-150_002", {"Lnight5559": 7}) \
            + exposure_rows("C_NAV_N-240-A", {"Lnight5559": 5})
        path = make(self.d / "nav.gpkg", contours=contours, exposure=rows)
        g = R.read_gpkg(path, "road", aliases={"C_NAV_31_NA-240-A": "C_NAV_N-240-A"})
        self.assertEqual(sorted(g["units"]), ["C_NAV_31_NA-9", "C_NAV_AP-15_001", "C_NAV_N-240-A", "C_NAV_NA-150_002"])
        ap15 = g["units"]["C_NAV_AP-15_001"]
        self.assertEqual((ap15["people_55"], ap15["aliases"]), (100, ["C_NAV_31_AP-15_001"]))
        self.assertTrue(ap15["loud"]["road"])
        x0, y0 = ORIGIN
        self.assertEqual(ap15["at"], [x0 + 150, y0 + 150])  # the centre of its contours' box, any band
        self.assertEqual(g["units"]["C_NAV_N-240-A"]["aliases"], ["C_NAV_31_NA-240-A"])
        self.assertIsNone(g["units"]["C_NAV_31_NA-9"]["people_55"])  # no figures under any name: stays apart
        without = R.read_gpkg(path, "road")
        self.assertIsNone(without["units"]["C_NAV_31_NA-240-A"]["people_55"])
        self.assertEqual(R.UNIT_ALIASES["ca_navarra"], {"C_NAV_31_NA-240-A": "C_NAV_N-240-A"})
        with self.assertRaisesRegex(RuntimeError, "UNIT_ALIASES"):
            R.read_gpkg(path, "road", aliases={"C_NAV_31_NA-9": "C_NAV_NA-9"})
        two = make(self.d / "two.gpkg", contours={"majorRoadsIncludingAgglomeration": [
            ("Lnight5559", "C_CAT_A-1", [square(0, 0, 100)])]},
            exposure=exposure_rows("C_CAT_08_A-1", {"Lnight5559": 1}) + exposure_rows("C_CAT_17_A-1", {"Lnight5559": 2}))
        with self.assertRaisesRegex(RuntimeError, "match the figures of"):
            R.read_gpkg(two, "road")

    def test_mapped_unit_without_figures(self):
        contours = {"majorRailwaysIncludingAgglomeration": [("Lnight5559", "F_EUS_48_MB-1_2", [square(0, 0, 100)])]}
        g = R.read_gpkg(make(self.d / "rail.gpkg", kind="rail", contours=contours,
                             exposure=exposure_rows("F_EUS_48_MB-1", {"Lnight5559": 2})), "rail")
        self.assertIsNone(g["units"]["F_EUS_48_MB-1_2"]["people_55"])
        self.assertEqual(g["units"]["F_EUS_48_MB-1"]["people_55"], 2)

    def test_failures(self):
        bad_cat = make(self.d / "x.gpkg", contours={"majorRoadsIncludingAgglomeration": [("Lnight57", "U", [square(0, 0, 100)])]},
                       exposure=exposure_rows("U", {"Lnight5559": 1}))
        with self.assertRaises(ValueError):
            R.read_gpkg(bad_cat, "road")
        bad_src = make(self.d / "y.gpkg", contours={"shipsInAgglomeration": [("Lnight5559", "U", [square(0, 0, 100)])]},
                       exposure=exposure_rows("U", {"Lnight5559": 1}))
        with self.assertRaises(ValueError):
            R.read_gpkg(bad_src, "road")
        no_lnight = make(self.d / "z.gpkg", contours={}, exposure=exposure_rows("U", {"Lnight5559": 1}))
        with self.assertRaisesRegex(RuntimeError, "Lnight"):
            R.read_gpkg(no_lnight, "road")
        with self.assertRaisesRegex(RuntimeError, "Lnight"):
            R.trim(no_lnight, self.d / "z2.gpkg")
        wrong_srs = make(self.d / "w.gpkg", srs=4326, contours={"majorRoadsIncludingAgglomeration": [
            ("Lnight5559", "U", [square(0, 0, 100)])]}, exposure=exposure_rows("U", {"Lnight5559": 1}))
        with self.assertRaisesRegex(RuntimeError, "4326"):
            R.read_gpkg(wrong_srs, "road")
        two_types = make(self.d / "v.gpkg", contours={"majorRoadsIncludingAgglomeration": [
            ("Lnight5559", "U", [square(0, 0, 100)])]}, exposure=exposure_rows("U", {"Lnight5559": 1}, type_="a")
            + exposure_rows("U", {"Lnight5559": 1}, type_="b"))
        with self.assertRaisesRegex(RuntimeError, "exposure types"):
            R.read_gpkg(two_types, "road")
        unknown_schema = make(self.d / "s.gpkg", contours={"majorRoadsIncludingAgglomeration": [
            ("Lnight5559", "U", [square(0, 0, 100)])]})
        with connect(unknown_schema) as con:
            self.assertIn("ExposureValue", {t for (t,) in con.execute("select name from sqlite_master")})
        con = sqlite3.connect(unknown_schema)
        con.execute('alter table "ExposureValue" rename to "ExposureNumbers"')
        con.commit()
        con.close()
        with self.assertRaisesRegex(RuntimeError, "expected one of"):
            R.read_gpkg(unknown_schema, "road")

    def test_utm_files_and_stray_periods(self):
        from pipeline.core.utm import lonlat_to_utm
        e, n = lonlat_to_utm(-2.67, 42.85, 30)  # Vitoria-Gasteiz, which delivers in ETRS89 / UTM 30N
        e, n = round(e / 50) * 50, round(n / 50) * 50
        rings = [square(e, n, 500)]
        contours = {"roadsInAgglomeration": [("Lnight5559", "Ag_EUS_48", rings), ("Lden5559", "Ag_EUS_48", rings)]}
        utm = make(self.d / "utm.gpkg", kind="agglomeration", srs=25830, contours=contours,
                   exposure=agg_rows("01059", "agglomerationRoad", {"Lnight5559": 3}))
        g = R.read_gpkg(utm, "agglomeration", "Ag_EUS_48")
        self.assertEqual((g["srs"], g["stray_features"]), ([25830], 1))
        samples = sum(v[i + 1] - v[i] for v in g["units"]["Ag_EUS_48"]["loud"]["road"].values() for i in range(0, len(v), 2))
        self.assertAlmostEqual(samples, 100, delta=4)  # 0.25 km² keeps its area in EPSG:3035 (UTM's scale ≈ 1)
        x, y = LambertAzimuthalEllipsoid()(-2.67, 42.85)
        k = min(map(int, g["mapped"]))
        self.assertLess(abs(k * 50 - y), 1000)

    def test_declared_srs_that_lies(self):
        from pipeline.core.utm import lonlat_to_utm
        e, n = lonlat_to_utm(-16.25, 28.46, 28)  # Santa Cruz de Tenerife: UTM 28N written as EPSG:3035
        lying = make(self.d / "tf.gpkg", kind="agglomeration", srs=25828, contours={"roadsInAgglomeration": [
            ("Lnight5559", "Ag_CAN_64", [square(round(e / 50) * 50, round(n / 50) * 50, 100)])]},
            exposure=agg_rows("38038", "agglomerationRoad", {"Lnight5559": 1}))
        con = sqlite3.connect(lying)
        con.execute("update gpkg_geometry_columns set srs_id = 3035")
        con.commit()
        con.close()
        with self.assertRaisesRegex(RuntimeError, "outside Spain"):
            R.read_gpkg(lying, "agglomeration", "Ag_CAN_64")
        g = R.read_gpkg(lying, "agglomeration", "Ag_CAN_64", srs_override=25828)
        self.assertEqual(g["srs"], [25828])
        self.assertEqual(R.SRS_OVERRIDES, {"ag_santa_cruz_de_tenerife": 25828})

    def test_wal_file_opens_read_only(self):
        path = self.road("wal.gpkg", wal=True)
        self.assertEqual(path.read_bytes()[18:20], b"\x02\x02")  # the header says WAL
        self.assertIn("C_AGE_42_A-2_003", R.read_gpkg(path, "road")["units"])
        self.assertFalse(Path(str(path) + "-shm").exists())  # immutable: nothing written beside it


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.gpkg = make(self.d / "SPA_DF4_8_4F_AIR.gpkg", kind="airport",
                         contours={"majorAirportsIncludingAgglomeration": [("Lnight5559", "LEMD", [square(0, 0, 100)])]},
                         exposure=exposure_rows("LEMD", {"Lnight5559": 3}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_bare_zip_and_nested(self):
        self.assertEqual(R.unpack(self.gpkg, self.d / "x"), [(self.gpkg.name, self.gpkg)])
        inner = self.d / "inner.zip"
        with zipfile.ZipFile(inner, "w") as z:
            z.write(self.gpkg, "SPA_DF4_8_4F_AIR.gpkg")
            z.writestr("readme.pdf", b"%PDF")
        outer = self.d / "outer.zip"
        with zipfile.ZipFile(outer, "w") as z:
            z.write(inner, "01_Madrid/inner.zip")
            z.write(inner, "02_Barcelona/inner.zip")
        found = R.unpack(outer, self.d / "work")
        self.assertEqual([m for m, _ in found], ["01_Madrid/inner.zip!SPA_DF4_8_4F_AIR.gpkg",
                                                  "02_Barcelona/inner.zip!SPA_DF4_8_4F_AIR.gpkg"])
        self.assertTrue(all(p.exists() for _, p in found))
        self.assertFalse(list((self.d / "work").rglob("*.pdf")))  # only GeoPackages and archives come out

    def test_rar_without_bsdtar(self):
        rar = self.d / "x.rar"
        rar.write_bytes(b"Rar!\x1a\x07\x01\x00")
        with self.assertRaisesRegex(RuntimeError, "bsdtar"):
            R.unpack(rar, self.d / "w", bsdtar="no-such-bsdtar")

    def test_unknown_format(self):
        odd = self.d / "x.xls"
        odd.write_bytes(b"\xd0\xcf")
        with self.assertRaisesRegex(RuntimeError, "not a zip"):
            R.unpack(odd, self.d / "w")


class SpansTest(unittest.TestCase):
    def test_lattice_and_merge(self):
        s = R.spans([square(0, 0, 100)])
        self.assertEqual(s, {0: [(0, 2)], 1: [(0, 2)]})
        hole = R.spans([square(0, 0, 300), square(100, 100, 100)])  # even-odd: the hole stays out
        self.assertEqual(hole[2], [(0, 2), (4, 6)])
        self.assertEqual(R.flat({0: [(3, 5), (0, 2), (2, 3)]}), {"0": [0, 5]})


if __name__ == "__main__":
    unittest.main()
