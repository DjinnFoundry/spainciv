"""The historical railway source (pipeline/sources/es/ferrocarril_historico.py) on fixture zips written here: the field
quirks of each layer, what is left out and counted, the names, the corrections and the bot-challenge page (DECISIONS
F110, F111, E267)."""

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core.lcc import EPSG3034
from pipeline.sources.es import ferrocarril_historico as fh
from tests.test_dbf import make_dbf
from tests.test_shp import record, shapefile

N = lambda name, size=10: (name, "N", size, 0)
C = lambda name, size=60: (name, "C", size, 0)
LINE_FIELDS = [N("F_ID"), N("OPENING"), N("CLOSURE"), N("REOPENING"), C("LINE"), C("LINE_CODE"), C("SECTION"),
               ("LENGTH", "N", 14, 6)]
# Stations: the high-speed layer's fields; IberianGauge spells CLOUSURE and has a text REOPENING; NarrowGauge XCOORD.
ST_HSR = [C("NAME"), N("OPENING"), N("CLOSURE"), N("REOPENING"), C("LINE"), C("LINE_CODE"), C("SECTION"),
          ("COORDX", "N", 19, 4), ("COORDY", "N", 19, 4)]
ST_IB = [C("NAME"), N("OPENING"), N("CLOUSURE"), C("REOPENING", 10), C("LINE"), C("LINE_CODE"), C("SECTION"),
         ("COORDX", "N", 19, 4), ("COORDY", "N", 19, 4)]
ST_NA = [C("NAME"), N("OPENING"), N("CLOSURE"), N("REOPENING"), C("LINE"), C("LINE_CODE"), C("SECTION"),
         ("XCOORD", "N", 14, 4), ("YCOORD", "N", 14, 4)]

at = lambda lon, lat: tuple(round(v, 3) for v in EPSG3034.forward(lon, lat))  # a dbf number has fixed width
MADRID, TOLEDO, SEVILLA = at(-3.70, 40.42), at(-4.01, 39.86), at(-5.97, 37.39)


def lines_zip(path: Path, folder: str, rows: list[list], shapes: list[list]) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{folder}/x.dbf", make_dbf(LINE_FIELDS, rows))
        z.writestr(f"{folder}/x.shp", shapefile(3, [record(k + 1, 3, [s]) for k, s in enumerate(shapes)]))


def stations_zip(path: Path, folder: str, fields: list, rows: list[list]) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{folder}/x.dbf", make_dbf(fields, rows))


def raw_dir(tmp: Path) -> Path:
    lines_zip(tmp / "HighSpeed_lines.zip", "HSR", [[1, 2005, 0, 0, "Madrid-Sevilla TAV", "TAV_001", "Madrid-Toledo", 70.0],
                                                    [29, 1992, 0, 0, "East and south of Spain", "TAV_001", "Various-East and south of Spain", 1.0],
                                                    [0, 2011, 0, 0, "", "", "", 1.0]],
              [[MADRID, TOLEDO], [TOLEDO, SEVILLA], [SEVILLA, (SEVILLA[0] + 500, SEVILLA[1])]])
    lines_zip(tmp / "IberianGauge_Lines.zip", "IberianGauge", [[7, 1851, 1980, 1990, "Madrid-Aranjuez", "A001", "Madrid-Aranjuez", 40.0]],
              [[MADRID, TOLEDO]])
    lines_zip(tmp / "NarrowGauge_Lines.zip", "NarrowGauge", [[3, 1900, 1960, 0, "Carrilet", "E001", "A-B", 5.0]], [[TOLEDO, SEVILLA]])
    stations_zip(tmp / "HighSpeed_Stations.zip", "HSR", ST_HSR, [["Toledo TAV", 2005, 0, 0, "Madrid-Sevilla TAV", "TAV_001", "Madrid-Toledo", *TOLEDO],
                                                                 ["San Mames", 0, 0, 0, "Intermodal/Término", "", "Intermodal/Término", *MADRID]])
    stations_zip(tmp / "IberianGauge_Stations.zip", "IberianGauge", ST_IB,
                 [["Aranjuez", 1851, 1980, "1990", "Madrid-Aranjuez", "A001", "Madrid-Aranjuez", *TOLEDO],
                  ["Getafe", 1851, 0, "", "Madrid-Aranjuez", "A001", "Madrid-Aranjuez", *MADRID],
                  ["Cargadero", 1900, 0, "0", "Madrid-Aranjuez", "A001", "Madrid-Aranjuez", 0, 0],
                  ["Girona (St  Feliu)", 1982, 1963, "", "Madrid-Aranjuez", "A001", "Madrid-Aranjuez", *MADRID]])
    stations_zip(tmp / "NarrowGauge_Stations.zip", "NarrowGauge", ST_NA, [["Apeadero", 1900, 1960, 0, "Carrilet", "E001", "A-B", *SEVILLA]])
    return tmp


def corrections(tmp: Path, rows: list[str]) -> Path:
    path = tmp / "corr.csv"
    path.write_text("layer,f_id_or_station,line_code,field,from,to,name,source_url,note\n" + "".join(r + "\n" for r in rows))
    return path


class ProcessTest(unittest.TestCase):
    def process(self, corr_rows=()):
        with tempfile.TemporaryDirectory() as tmp:
            raw = raw_dir(Path(tmp))
            with mock.patch.object(fh.FerrocarrilHistorico, "raw_dir", raw), \
                    mock.patch.object(fh, "CORRECTIONS", corrections(Path(tmp), list(corr_rows))):
                return fh.FerrocarrilHistorico().process()

    def test_field_quirks(self):
        out = self.process()
        st = {s["name"]: s for s in out["stations"]}
        self.assertEqual((st["Aranjuez"]["close"], st["Aranjuez"]["reopen"]), (1980, 1990))  # CLOUSURE, text REOPENING
        self.assertEqual(st["Getafe"]["reopen"], 0)  # "" is no reopening
        lon, lat = st["Apeadero"]["lonlat"]  # XCOORD / YCOORD
        self.assertAlmostEqual(lon, -5.97, places=4)
        self.assertAlmostEqual(lat, 37.39, places=4)
        self.assertEqual({s["cls"] for s in out["stations"]}, {"hsr", "iberian", "narrow"})
        ib = next(r for r in out["lines"] if r["cls"] == "iberian")
        self.assertEqual((ib["open"], ib["close"], ib["reopen"]), (1851, 1980, 1990))

    def test_left_out_is_counted(self):
        out = self.process()
        self.assertEqual(out["left_out"], {"stations_no_year": 1, "stations_no_coords": 1, "stations_bad_years": 1})
        self.assertEqual(sorted(s["name"] for s in out["stations"]), ["Apeadero", "Aranjuez", "Getafe", "Toledo TAV"])

    def test_km_is_on_the_ground_not_the_length_field(self):
        out = self.process()
        hsr = next(r for r in out["lines"] if r["f_id"] == 1)
        # Madrid–Toledo in a straight line: about 67 km on the ground; the field said 70, the plane says less
        self.assertAlmostEqual(hsr["km"], 67.3, delta=0.5)
        planar = ((MADRID[0] - TOLEDO[0]) ** 2 + (MADRID[1] - TOLEDO[1]) ** 2) ** 0.5 / 1000
        self.assertLess(planar, hsr["km"])
        self.assertEqual(len(hsr["parts"]), 1)

    def test_corrections_are_applied(self):
        url = "https://www.lamoncloa.gob.es/x.pdf"
        out = self.process([f"hsr,1,TAV_001,OPENING,2005,2006,Madrid-Toledo,{url},nota", f"iberian,Aranjuez,A001,CLOSURE,1980,1981,Aranjuez,{url},nota"])
        self.assertEqual(next(r for r in out["lines"] if r["f_id"] == 1)["open"], 2006)
        self.assertEqual(next(s for s in out["stations"] if s["name"] == "Aranjuez")["close"], 1981)
        self.assertEqual([(c["field"], c["from"], c["to"], c["name"], c["source"]) for c in out["corrections"]],
                         [("open", 2005, 2006, "Madrid-Toledo", url), ("close", 1980, 1981, "Aranjuez", url)])

    def test_a_drifted_or_orphan_correction_raises(self):
        for row in ("hsr,1,TAV_001,OPENING,2004,2006,x,u,n",  # the data no longer says 2004
                    "hsr,99,TAV_001,OPENING,2005,2006,x,u,n",  # no such F_ID
                    "hsr,1,TAV_999,OPENING,2005,2006,x,u,n",  # another LINE_CODE
                    "narrow,Nowhere,E001,OPENING,1900,1901,x,u,n",
                    "hsr,1,TAV_001,LENGTH,1,2,x,u,n"):
            with self.subTest(row=row), self.assertRaises(fh.RailHistoryError):
                self.process([row])

    def test_the_real_corrections_file_reads(self):
        rows = fh.read_corrections(fh.CORRECTIONS)
        self.assertEqual([(r["layer"], r["f_id_or_station"], r["from"], r["to"]) for r in rows],
                         [("hsr", "37", "2015", "2020"), ("hsr", "38", "2015", "2021"), ("hsr", "5", "2015", "2021"),
                          ("hsr", "66", "2021", "2022")])
        self.assertTrue(all(r["source_url"].startswith("https://www.lamoncloa.gob.es/") for r in rows))
        self.assertEqual([r["name"] for r in rows], ["Zamora-Sanabria", "Sanabria-A Gudiña", "A Gudiña-Ourense", "Orihuela-Murcia"])

    def test_a_bot_challenge_page_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = raw_dir(Path(tmp))
            (raw / "HighSpeed_lines.zip").write_text("<!doctype html><title>Making sure you're not a bot!</title>")
            with mock.patch.object(fh.FerrocarrilHistorico, "raw_dir", raw), \
                    self.assertRaisesRegex(fh.RailHistoryError, "not a zip"):
                fh.FerrocarrilHistorico().process()

    def test_a_section_with_years_out_of_order_stops(self):
        with self.assertRaises(fh.RailHistoryError):
            fh.check_lines([{"cls": "hsr", "f_id": 1, "open": 2000, "close": 1990, "reopen": 0}])
        with self.assertRaises(fh.RailHistoryError):
            fh.check_lines([{"cls": "hsr", "f_id": 1, "open": 2000, "close": 0, "reopen": 2005}])
        fh.check_lines([{"cls": "hsr", "f_id": 1, "open": 2000, "close": 2001, "reopen": 2005}])


class NamesTest(unittest.TestCase):
    def test_english_names_are_translated_and_blank_is_none(self):
        self.assertEqual(fh.name_text("Mediterranean Corridor"), {"es": "Corredor Mediterráneo", "en": "Mediterranean Corridor"})
        self.assertEqual(fh.name_text("Figueres-France")["es"], "Figueres-Francia")
        self.assertEqual(fh.name_text("Rincon Soto"), "Rincon Soto")  # as the data writes it
        self.assertIsNone(fh.name_text(""))
        self.assertIsNone(fh.name_text("  "))
        self.assertIsNone(fh.name_text(None))
        self.assertEqual(len(fh.ENGLISH), 8)

    def test_years(self):
        self.assertEqual([fh.year(v) for v in (None, "", "0", "1999", 0, 1863)], [0, 0, 0, 1999, 0, 1863])


class GroundKmTest(unittest.TestCase):
    def test_a_degree_of_meridian(self):
        # one degree of latitude centred on 40°N on GRS80: 111.03 km
        pts = [(-3.0, 39.5 + k / 100) for k in range(101)]
        self.assertAlmostEqual(fh.ground_km([pts]), 111.03, delta=0.01)

    def test_a_degree_of_parallel_at_40(self):
        pts = [(-3.0 + k / 100, 40.0) for k in range(101)]
        self.assertAlmostEqual(fh.ground_km([pts]), 85.39, delta=0.01)


if __name__ == "__main__":
    unittest.main()
