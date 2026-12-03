"""MITECO's groundwater bodies (pipeline/sources/es/miteco_masas_subterraneas.py, DECISIONS F150, F151) on a synthetic
zip: the table built like test_dbf's, the polygons like test_shp's. Names, districts, the status rules, the CSV
cross-check, the zip's members and .prj, and fetch's manual download with core.fetch.adopt."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import fetch, source
from pipeline.sources.es import miteco_masas_subterraneas as M
from test_dbf import make_dbf
from test_shp import record, shapefile

FIELDS = [(f, "C", 80, 0) for f in M.TABLE_FIELDS]
CSV_HEAD = ("euGroundWaterBodyCode;euRBDCode;groundwaterBodyName;gwQuantitativeStatusValue;"
            "gwQuantitativeAssessmentYear;gwQuantitativeAssessmentConfidence;gwQuantitativeStatusExpectedAchievementDate;"
            "gwChemicalStatusValue;gwChemicalAssessmentYear;gwChemicalAssessmentConfidence;"
            "gwChemicalStatusExpectedAchievementDate")


def row(code="ES040MSBT000030606", name="MANCHA OCCIDENTAL I", district=("ES040", "GUADIANA"), quant=("3", "Malo"),
        chem=("3", "Malo"), glob="Malo", conf=("Sin información", "Alto"), years=("2015--2019", "2018"),
        targets=("2022-2027", "Posterior 2027"), impacts=("1", "0")) -> dict:
    return {"CodMasa": code, "NomMasa": name, "CodDemarc": district[0], "NomDemarc": district[1],
            "ImpExtr": impacts[0], "ImpCSal": impacts[1], "EstGlobal": glob,
            "EstCuCod": quant[0], "EstCuDesc": quant[1], "AnValCu": years[0], "NivConfCu": conf[0],
            "FBueEstCu": targets[0],
            "EstQuCod": chem[0], "EstQuDesc": chem[1], "AnValQu": years[1], "NivConfQu": conf[1],
            "FBueEstQu": targets[1]}


ROWS = [row(), row(code="ES100MSBT1", name="Formentera\nFormentera", district=("ES100", "DISTRITO DE CUENCA FLUVIAL DE CA"),
                   quant=("2", "Bueno"), chem=("2", "Bueno"), glob="Bueno", conf=("Alto", "Medio"),
                   years=("2018", "2018"), targets=("2016-2021", "2016-2021"), impacts=("0", "0"))]
EURBD = {"ES040": "ES040 - GUADIANA", "ES100": "ES100 - CATALAN RIVER BASIN DISTRICT",
         "ES122": "ES122 - FUERTEVENTURA"}
CSV_NAMES = {"ES122MSBTES70FV003": "Masa de la Cuenca de Gran Tarajal"}  # the CSV's groundwaterBodyName; "name" otherwise
CSV_TARGET = {v: k for k, v in M.CSV_TARGET.items()}
CONF = {k: str(v) for k, v in M.CONFIDENCE.items()}


def csv_text(rows=ROWS, edit=None) -> str:
    lines = [CSV_HEAD]
    for r in rows:
        fields = [r["CodMasa"], EURBD[r["CodDemarc"]], CSV_NAMES.get(r["CodMasa"], "name"),
                  r["EstCuCod"], r["AnValCu"], CONF[r["NivConfCu"]], CSV_TARGET[M.TARGET[r["FBueEstCu"]]],
                  r["EstQuCod"], r["AnValQu"], CONF[r["NivConfQu"]], CSV_TARGET[M.TARGET[r["FBueEstQu"]]]]
        if edit:
            fields = edit(fields)
        lines.append(";".join(fields))
    return "﻿" + "\r\n".join(lines) + "\r\n"


SQUARE = [(-3.6, 39.0), (-3.6, 39.1), (-3.5, 39.1), (-3.5, 39.0), (-3.6, 39.0)]
ISLAND = [(1.4, 38.65), (1.4, 38.7), (1.5, 38.7), (1.5, 38.65), (1.4, 38.65)]


def make_zip(rows=ROWS, shapes=None, prj=M.PRJ, members=None) -> bytes:
    shapes = shapes if shapes is not None else [record(k + 1, 5, [r]) for k, r in enumerate([SQUARE, ISLAND])]
    files = {f"{M.STEM}.shp": shapefile(5, shapes), f"{M.STEM}.shx": b"",
             f"{M.STEM}.dbf": make_dbf(FIELDS, [[r[f] for f in M.TABLE_FIELDS] for r in rows]),
             f"{M.STEM}.prj": prj.encode(), f"{M.STEM}.cpg": b"UTF-8"}
    if members is not None:
        files = members(files)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def parse(zip_bytes=None, csv=None):
    rows, shapes = M.read_zip(io.BytesIO(zip_bytes or make_zip()))
    return M.parse(rows, shapes, M.read_csv(csv or csv_text()))


class NamesTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(M.clean_name("CAMPO DE DALÍAS-SIERRA DE GÁDOR"), "Campo de Dalías-Sierra de Gádor")
        self.assertEqual(M.clean_name("Formentera\nFormentera"), "Formentera")
        self.assertEqual(M.clean_name("Escorca – Lluc\nEscorca – Lluc"), "Escorca – Lluc")
        self.assertEqual(M.clean_name("Sierra  de\tAlmagro"), "Sierra de Almagro")
        self.assertEqual(M.clean_name("O Morrazo - Pontevedra"), "O Morrazo - Pontevedra")  # lower case: as written

    def test_name_case_changes_only_the_case(self):
        table = {"ES060MSBT060-001": "CUBETA DE EL SALTADOR", "ES091MSBT102": "PLANA DE LA GALERA",
                 "ES091MSBT103": "MESOZOICO DE LA GALERA"}
        self.assertEqual(set(M.NAME_CASE), set(table))
        for code, name in table.items():
            with self.subTest(code=code):
                self.assertEqual(M.NAME_CASE[code].lower(), M.clean_name(name).lower())
                self.assertEqual(M.body_name(row(code=code, name=name)), M.NAME_CASE[code])
        self.assertEqual(M.body_name(row(code="ES060MSBT060-001", name="CUBETA DE EL SALTADOR")), "Cubeta de El Saltador")

    def test_a_name_that_is_a_code_takes_the_csvs(self):
        fv = row(code="ES122MSBTES70FV003", name="ES70FV003", district=("ES122", "FUERTEVENTURA"))
        self.assertTrue(M.looks_like_code("Es70Fv003", fv["CodMasa"]))
        self.assertFalse(M.looks_like_code("Masa Oeste", fv["CodMasa"]))
        self.assertEqual(M.body_name(fv, {"groundwaterBodyName": "Masa de la Cuenca de Gran Tarajal"}),
                         "Masa de la Cuenca de Gran Tarajal")
        doc = parse(make_zip(rows=[fv], shapes=[record(1, 5, [SQUARE])]), csv_text([fv]))
        self.assertEqual(doc["bodies"][0]["name"], "Masa de la Cuenca de Gran Tarajal")
        for csv_row in (None, {"groundwaterBodyName": "ES70FV003"}, {"groundwaterBodyName": "TES70FV003"}):
            with self.subTest(csv_row=csv_row), self.assertRaisesRegex(ValueError, "is a code"):
                M.body_name(fv, csv_row)

    def test_districts(self):
        self.assertEqual(M.district_name("ES100", "DISTRITO DE CUENCA FLUVIAL DE CA"),
                         "Distrito de Cuenca Fluvial de Cataluña")
        for code, name in M.DISTRICT_NAMES.items():  # an override completes the table's cut name, never rewrites it
            with self.subTest(code=code):
                self.assertTrue(name.upper().startswith("DISTRITO DE CUENCA FLUVIAL DE CA"))
        self.assertEqual(M.district_name("ES064", "TINTO, ODIEL Y PIEDRAS"), "Tinto, Odiel y Piedras")
        self.assertEqual(M.english_district("ES020 - DOURO", "Duero"), "Douro")
        self.assertEqual(M.english_district("ES080 - JUCAR", "Júcar"), "Júcar")
        self.assertEqual(M.english_district("ES064 - TINTO, ODIEL AND PIEDRAS", "Tinto, Odiel y Piedras"),
                         "Tinto, Odiel and Piedras")
        self.assertEqual(M.english_district("ES010 - MINHO-SIL RIVER BASIN DISTRICT", "Miño-Sil"), "Minho-Sil")
        self.assertEqual(M.english_district("ES100 - CATALAN RIVER BASIN DISTRICT",
                                            "Distrito de Cuenca Fluvial de Cataluña"),
                         "Catalan River Basin District")


class ParseTest(unittest.TestCase):
    def test_bodies_districts_and_simplified_rings(self):
        doc = parse()
        mancha, formentera = doc["bodies"]
        self.assertEqual((mancha["name"], mancha["quant"], mancha["chem"], mancha["quant_conf"], mancha["chem_conf"]),
                         ("Mancha Occidental I", "malo", "malo", 0, 3))
        self.assertEqual((mancha["quant_year"], mancha["quant_target"], mancha["chem_target"]),
                         ("2015-2019", "2022-2027", "posterior_2027"))
        self.assertEqual((mancha["extraction_impact"], mancha["saline_impact"]), (True, False))
        self.assertEqual(formentera["name"], "Formentera")
        self.assertEqual(doc["districts"]["ES100"], {"es": "Distrito de Cuenca Fluvial de Cataluña",
                                                     "en": "Catalan River Basin District"})
        self.assertEqual(doc["districts"]["ES040"], {"es": "Guadiana", "en": "Guadiana"})
        self.assertEqual(mancha["rings"], [[[x, y] for x, y in SQUARE]])

    def test_status_rules_fail(self):
        for bad in (row(quant=("3", "Bueno")), row(glob="Bueno"), row(quant=("4", "Malo")),
                    row(conf=("Mucho", "Alto")), row(targets=("2033", "2022-2027")), row(impacts=("2", "0"))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                M.body(bad)
        good = row(quant=("2", "Bueno"), chem=("2", "Bueno"), glob="Malo")
        with self.assertRaisesRegex(ValueError, "EstGlobal"):
            M.body(good)

    def test_a_duplicate_code_or_a_null_shape_fails(self):
        with self.assertRaisesRegex(ValueError, "twice"):
            parse(make_zip(rows=[ROWS[0], ROWS[0]]), csv_text([ROWS[0]]))
        with self.assertRaisesRegex(ValueError, "null shape"):
            parse(make_zip(shapes=[record(1, 5, [SQUARE]), record(2, 0)]))

    def test_the_csv_must_agree(self):
        def quant_good(fields):
            return fields[:3] + ["2"] + fields[4:] if fields[0] == ROWS[0]["CodMasa"] else fields

        def other_year(fields):
            return fields[:8] + ["2019"] + fields[9:]

        for edit in (quant_good, other_year):
            with self.subTest(edit=edit.__name__), self.assertRaisesRegex(ValueError, "differences"):
                parse(csv=csv_text(edit=edit))
        with self.assertRaisesRegex(ValueError, "codes differ"):
            parse(csv=csv_text([ROWS[0]]))

    def test_the_zip_is_checked(self):
        with self.assertRaisesRegex(ValueError, "members"):
            parse(make_zip(members=lambda f: {**f, "extra.txt": b"x"}))
        with self.assertRaisesRegex(ValueError, "members"):
            parse(make_zip(members=lambda f: {k: v for k, v in f.items() if not k.endswith(".prj")}))
        with self.assertRaisesRegex(ValueError, "prj"):
            parse(make_zip(prj='PROJCS["ETRS89 / UTM zone 30N"]'))


class FetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        self.zip = make_zip()
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch.object(source, "RAW", self.raw),
                  mock.patch.object(M, "ZIP_SHA256", hashlib.sha256(self.zip).hexdigest()),
                  mock.patch.object(M.MitecoMasasSubterraneas, "download", self.fake_download)):
            p.start()
            self.addCleanup(p.stop)
        self.src = M.MitecoMasasSubterraneas()

    def fake_download(self, url, rel_path, **kw):
        dest = self.src.raw_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(csv_text(), encoding="utf-8")
        self.assertIs(kw.get("cafile"), M.FNMT_COMPONENTES)
        return dest

    def test_a_missing_zip_says_how_to_get_it(self):
        with self.assertRaises(FileNotFoundError) as cm:
            self.src.fetch()
        for words in (M.PAGE, "ALTCHA", "(45,6 MB)", str(self.src.raw_dir)):
            self.assertIn(words, str(cm.exception))

    def test_the_zip_is_adopted_and_processed(self):
        self.src.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.src.raw_dir / M.ZIP).write_bytes(self.zip)
        self.src.fetch()
        entry = fetch.read_manifest(M.MitecoMasasSubterraneas.info.id)[M.ZIP]
        self.assertEqual((entry["url"], entry["sha256"]), (M.ZIP_URL, M.ZIP_SHA256))
        self.assertIn("ALTCHA", entry["note"])
        with mock.patch("builtins.print"):
            doc = self.src.process()
        self.assertEqual(doc["_files"], [M.ZIP, M.CSV])
        self.assertEqual(len(doc["bodies"]), 2)

    def test_other_bytes_fail(self):
        self.src.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.src.raw_dir / M.ZIP).write_bytes(self.zip + b"x")
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            self.src.fetch()
        self.assertNotIn(M.ZIP, fetch.read_manifest(M.MitecoMasasSubterraneas.info.id))
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            self.src.process()


if __name__ == "__main__":
    unittest.main()
