"""The public staff bulletin (pipeline/sources/es/epsap.py): the groups and functions of each row, universities from both
sectors, staff abroad kept apart, the check against the bulletin's own totals and each failure, on hand-made rows in
the shape of the «Datos» sheet (tests/fixtures/epsap/datos.json) read through a real zip and xlsx."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core.archive import zip_bytes
from pipeline.sources.es import epsap as E
from test_calidad_aire import xlsx

FIXTURE = json.loads((Path(__file__).parent / "fixtures/epsap/datos.json").read_text(encoding="utf-8"))["rows"]
PUBLISHED = {"estado": 224, "comunidad": 364, "local": 120, "total": 708}
PROVINCIA, COUNT = FIXTURE[0].index("PROVINCIA"), FIXTURE[0].index(E.COUNT)


def rows(change=None):
    out = copy.deepcopy(FIXTURE)
    if change:
        change(out)
    return out


def process(sheet_rows, published=PUBLISHED):
    """Epsap.process() on a raw folder with a zip of an xlsx of `sheet_rows` and a stand-in PDF."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp)
        book = xlsx({E.SHEET: sheet_rows})
        (raw / E.ZIP_FILE).write_bytes(zip_bytes({E.XLSX: book, "Agrupaciones_Edad_Enero_2026.xlsx": b"unused"}))
        (raw / E.PDF_FILE).write_bytes(b"%PDF-1.5 stand-in")
        src = E.Epsap()
        with mock.patch.object(E.Epsap, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                mock.patch.object(E, "PUBLISHED", published):
            return src.process()


class GroupsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = process(rows())

    def test_groups_by_province(self):
        p = self.out["provinces"]
        self.assertEqual(p["28"]["groups"], {"estado": 130, "comunidad": 200, "local": 90, "universidades": 7})
        self.assertEqual(p["42"]["groups"], {"estado": 25, "comunidad": 40, "local": 11, "universidades": 0})
        self.assertEqual(p["51"]["groups"], {"estado": 50, "comunidad": 4, "local": 0, "universidades": 0})

    def test_universities_come_from_both_sectors(self):
        p = self.out["provinces"]
        self.assertEqual(p["28"]["functions"]["universidades"], 7)  # State, not transferred
        self.assertEqual(p["01"]["groups"]["universidades"], 60)  # community sector
        self.assertEqual(p["46"]["groups"]["universidades"], 25)
        self.assertEqual(p["01"]["groups"]["comunidad"], 15)  # the rest of Álava's community staff
        self.assertEqual(sum(c["groups"]["universidades"] for c in p.values()), 92)

    def test_functions_and_types(self):
        f = self.out["provinces"]["28"]["functions"]
        self.assertEqual((f["ministerios"], f["policia_nacional"], f["sanidad"], f["ayuntamientos"]), (100, 30, 200, 90))
        s = self.out["provinces"]["42"]["functions"]
        self.assertEqual((s["guardia_civil"], s["tribunales"], s["docencia"], s["diputaciones"]), (20, 5, 40, 11))
        self.assertEqual(self.out["provinces"]["48"]["functions"]["policia"], 12)
        self.assertEqual(self.out["provinces"]["15"]["functions"]["justicia"], 8)
        self.assertEqual(self.out["provinces"]["28"]["types"], {"carrera": 130, "laboral": 97, "otro": 200})

    def test_abroad_is_kept_apart(self):
        a = self.out["abroad"]
        self.assertEqual(a["groups"], {"estado": 12, "comunidad": 0, "local": 0, "universidades": 0})
        self.assertEqual((a["functions"]["ministerios"], a["types"]["laboral"]), (12, 9))
        self.assertEqual(sorted(self.out["provinces"]), sorted(E.PROVINCES))
        total = sum(sum(c["groups"].values()) for c in self.out["provinces"].values()) + 12
        self.assertEqual(total, 708)

    def test_payload_keeps_edition_dates_links_and_hashes(self):
        o = self.out
        self.assertEqual((o["edition"], o["dates"]["cataluna_ccaa"]), ("2026-01", "2025-07-01"))
        self.assertEqual(o["_files"], [E.ZIP_FILE, E.PDF_FILE])
        self.assertEqual(set(o["sha256"]), {E.ZIP_FILE, E.PDF_FILE})
        self.assertTrue(all(len(h) == 64 for h in o["sha256"].values()))
        self.assertIn("%20.pdf", o["links"]["pdf"])
        self.assertTrue(o["credit"].startswith("Origen de los datos: Ministerio para la Transformación Digital"))

    def test_every_province_name_of_the_bulletin_maps(self):
        self.assertEqual(len(E.NAMES), 52)
        for name in ("VALÈNCIA/VALENCIA", "CASTELLO/CASTELLON", "ARABA/ALAVA", "A CORUÑA", "ILLES BALEARS"):
            self.assertIn(E.fold(name), E.NAMES)


class FailuresTest(unittest.TestCase):
    def test_an_unknown_province_fails(self):
        def bad(r):
            r[1][PROVINCIA] = "MADRIZ"
        with self.assertRaisesRegex(ValueError, "unknown PROVINCIA «MADRIZ»"):
            process(rows(bad))

    def test_a_non_integer_count_fails(self):
        for value in ("1.5", "", "N/D", "-3"):
            def bad(r, value=value):
                r[1][COUNT] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "not a whole number"):
                process(rows(bad))

    def test_a_mismatch_with_the_bulletin_fails(self):
        with self.assertRaisesRegex(ValueError, "Table 1.6"):
            process(rows(), {**PUBLISHED, "local": 121, "total": 709})

    def test_an_unknown_body_or_staff_type_fails(self):
        def body(r):
            r[1][2] = "MINISTERIOS NUEVOS"
        def staff(r):
            r[1][8] = "PERSONAL DIRECTIVO"
        with self.assertRaisesRegex(ValueError, "TIPO_ORGANISMO «MINISTERIOS NUEVOS»"):
            process(rows(body))
        with self.assertRaisesRegex(ValueError, "TIPO_PERSONAL"):
            process(rows(staff))

    def test_a_missing_column_fails(self):
        def drop(r):
            for row in r:
                del row[PROVINCIA]
        with self.assertRaisesRegex(ValueError, "columns missing"):
            process(rows(drop))


if __name__ == "__main__":
    unittest.main()
