"""INPRO's dated rogations for rain (pipeline/sources/es/inpro_rogativas.py, DECISIONS F214): a tiny file in the
dataset's own format (Windows-1252, `;`, CRLF, three lines of preamble, the header with its typos), the header check
and the SHA256 pin."""

import contextlib
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build.texts_es import SOURCES
from pipeline.sources.es import inpro_rogativas as I

HEADER = "Year;Season;Month ;Day;Cause;Location;Latatitude ;Longitude;Type of source;Reliability;Source"
ROWS = [
    "Citation: Domínguez-Castro F. and others;;;;;;;;;;",
    "Abstract: Climate proxy data;;;;;;;;;;",
    "If you have any comments;;;;;;;;;;",
    HEADER,
    "1694;;5;20;Drought;Abbeville;50.10;1.84;Primary;3;Bibliothèque municipale, folio 69",
    "1749;Winter;;;Drought*;Zaragoza;41,65;-0,88;Secondary based on primary sources;2;Clim. Past 6, 553\u2013563; a "
    "second part\nwith a line feed",
    "1662;;;;Drought;Alaejos;;;Secondary;1;no coordinates",
    ";;;;Drought;La solana;38.94;-3.24;Secondary;1;no year",
    ";;;;;;;;;;",
]


def data(rows=ROWS) -> bytes:
    return ("\r\n".join(rows) + "\r\n").encode("cp1252")


class ParseTest(unittest.TestCase):
    def test_the_fields_come_out_right(self):
        doc = I.parse(data().decode(I.ENCODING))
        self.assertEqual(doc["skipped"], 2)  # no coordinates; a name without a year
        first, second = doc["records"]
        self.assertEqual(first, {"year": 1694, "month": 5, "day": 20, "cause": "Drought", "place": "Abbeville",
                                 "lon": 1.84, "lat": 50.10, "reliability": 3, "source_type": "Primary"})
        # a decimal comma, an unknown month and day, `;` and a line feed inside the last column
        self.assertEqual((second["lat"], second["lon"], second["month"], second["day"], second["cause"]),
                         (41.65, -0.88, None, None, "Drought*"))
        self.assertEqual(second["source_type"], "Secondary based on primary sources")

    def test_a_changed_header_fails(self):
        rows = [*ROWS[:3], HEADER.replace("Latatitude ", "Latitude"), *ROWS[4:]]
        with self.assertRaisesRegex(I.InproError, "header"):
            I.parse(data(rows).decode(I.ENCODING))
        with self.assertRaisesRegex(I.InproError, "no header"):
            I.parse(data(ROWS[:3]).decode(I.ENCODING))


class ProcessTest(unittest.TestCase):
    def process(self, body: bytes, sha: str):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / I.FILE).write_bytes(body)
            with mock.patch.object(I.InproRogativas, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(tmp)), \
                    mock.patch.object(I, "SHA256", sha):
                with contextlib.redirect_stdout(io.StringIO()):  # process() prints its counts
                    return I.InproRogativas().process()

    def test_the_pinned_file_is_read(self):
        body = data()
        doc = self.process(body, hashlib.sha256(body).hexdigest())
        self.assertEqual(len(doc["records"]), 2)
        self.assertEqual((doc["doi"], doc["_files"]), (I.DOI, [I.FILE]))

    def test_a_wrong_sha256_fails(self):
        with self.assertRaisesRegex(I.InproError, "SHA256"):
            self.process(data(), "0" * 64)


class InfoTest(unittest.TestCase):
    def test_the_credit_and_the_coverage(self):
        """INPRO is by Domínguez-Castro and 16 others from many centres, not one university's; its homepage moved to
        the CSIC; its 153 places are in 11 countries, the Philippines among them (Manila)."""
        info = I.InproRogativas.info
        self.assertEqual(info.homepage, "https://inpro.csic.es/")
        self.assertIn("Domínguez-Castro and others (Universidad de Zaragoza, CSIC and other centres)", info.publisher)
        self.assertIn("11 countries of Europe, the Americas and the Philippines", info.description)
        es = SOURCES["inpro_rogativas"]
        self.assertIn("Domínguez-Castro y otros (Universidad de Zaragoza, CSIC y otros centros)", es["publisher"])
        self.assertIn("11 países de Europa, América y Filipinas", es["description"])


if __name__ == "__main__":
    unittest.main()
