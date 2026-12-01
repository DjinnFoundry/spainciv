"""pipeline/sources/es/firms.py: NASA FIRMS's yearly VIIRS country files, which files exist, the rows kept and the
columns process() writes."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import firms

HEADER = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight,type"


def rows(*lines: str):
    return csv.DictReader(io.StringIO("\n".join([HEADER, *lines]) + "\n"))


class FilesTest(unittest.TestCase):
    def test_noaa20_starts_in_2018_and_suomi_npp_covers_every_year(self):
        got = firms.files()
        self.assertNotIn(("viirs-jpss1", 2016), got)
        self.assertNotIn(("viirs-jpss1", 2017), got)
        self.assertIn(("viirs-jpss1", 2018), got)
        self.assertEqual([y for s, y in got if s == "viirs-snpp"], list(firms.YEARS))
        self.assertFalse(any(s in ("viirs-jpss2", "modis") for s, _ in got))

    def test_url_is_the_public_country_file(self):
        self.assertEqual(firms.url("viirs-snpp", 2022),
                         "https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/2022/viirs-snpp_2022_Spain.csv")


class ParseTest(unittest.TestCase):
    def test_keeps_vegetation_fires_with_utc_time_and_satellite(self):
        got, versions = firms.parse(rows(
            "42.012345678,-6.1234567,340.1,0.4,0.5,2022-06-16,2330,N,VIIRS,n,2,290,12.34,N,0",
            "43.0,-3.0,330,0.4,0.5,2022-06-17,141,N20,VIIRS,h,2,290,5.5,N,0",
            "43.1,-3.1,330,0.4,0.5,2022-06-17,0141,N20,VIIRS,n,2,290,5.5,N,2",
            "36.0,-5.0,330,0.4,0.5,2022-06-17,1300,N,VIIRS,l,2,290,1.0,D,3"))
        self.assertEqual(got, {"lon": [-6.12346, -3.0], "lat": [42.01235, 43.0], "t": ["2022-06-16T23:30", "2022-06-17T01:41"],
                               "sat": ["N", "N20"], "frp": [12.34, 5.5], "conf": ["n", "h"]})
        self.assertEqual(versions, {"2"})

    def test_a_near_real_time_version_raises(self):
        with self.assertRaises(ValueError):
            firms.parse(rows("42,-6,340,0.4,0.5,2025-08-16,0200,N,VIIRS,n,2.0NRT,290,1,N,0"), "x.csv")

    def test_an_unknown_satellite_raises(self):
        with self.assertRaises(ValueError):
            firms.parse(rows("42,-6,340,0.4,0.5,2025-08-16,0200,N21,VIIRS,n,2,290,1,N,0"), "x.csv")


class ProcessTest(unittest.TestCase):
    def test_columns_of_every_file_and_the_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "viirs-snpp_2017_Spain.csv").write_text(
                HEADER + "\n40,-4,340,0.4,0.5,2017-08-22,1350,N,VIIRS,n,2,290,7,D,0\n", encoding="utf-8")
            (raw / "viirs-snpp_2018_Spain.csv").write_text(
                HEADER + "\n41,-5,340,0.4,0.5,2018-08-22,0215,N,VIIRS,n,2,290,3,N,0\n", encoding="utf-8")
            (raw / "viirs-jpss1_2018_Spain.csv").write_text(
                HEADER + "\n41.5,-5.5,340,0.4,0.5,2018-08-22,0305,N20,VIIRS,n,2,290,4,N,0\n", encoding="utf-8")
            manifest = {"viirs-snpp_2018_Spain.csv": {"retrieved": "2026-12-01T17:00:00+00:00"}}
            src = firms.NasaFirmsViirs()
            with mock.patch.object(firms, "YEARS", range(2017, 2019)), \
                    mock.patch.object(type(src), "raw_dir", new=property(lambda s: raw)), \
                    mock.patch.object(firms, "read_manifest", return_value=manifest):
                got = src.process()
        self.assertEqual(got["_files"], ["viirs-snpp_2017_Spain.csv", "viirs-snpp_2018_Spain.csv", "viirs-jpss1_2018_Spain.csv"])
        self.assertEqual(got["t"], ["2017-08-22T13:50", "2018-08-22T02:15", "2018-08-22T03:05"])
        self.assertEqual(got["sat"], ["N", "N", "N20"])
        self.assertEqual(got["versions"]["viirs-jpss1_2018_Spain.csv"], ["2"])
        self.assertEqual(got["vintage"], "NASA FIRMS, VIIRS 375 m (Suomi NPP, NOAA-20), 2017-2018, retrieved 1 December 2026")


if __name__ == "__main__":
    unittest.main()
