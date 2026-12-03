"""The public staff bulletin (pipeline/sources/es/epsap.py): the groups and functions of each row, universities from both
sectors pinned to their province and the one the map moves, staff abroad kept apart, the check against every row of
the bulletin's Table 1.6, the update dates from the manifest and each failure, on hand-made rows in the shape of the
«Datos» sheet (tests/fixtures/epsap/datos.json) read through a real zip and xlsx; and the real interim when it has been
processed."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core.archive import zip_bytes
from pipeline.core.paths import ROOT
from pipeline.sources.es import epsap as E
from test_calidad_aire import xlsx

FIXTURE = json.loads((Path(__file__).parent / "fixtures/epsap/datos.json").read_text(encoding="utf-8"))["rows"]
PUBLISHED = {"estado": 224, "comunidad": 374, "local": 120, "total": 718}
# Table 1.6 of the fixture's rows (State, community, local sectors), the universities where the bulletin puts them.
TABLE = {**{c: (0, 0, 0) for c in [*E.PROVINCES, E.ABROAD]},
         "28": (137, 200, 90), "51": (50, 4, 0), "42": (25, 40, 11), "01": (0, 75, 0), "15": (0, 8, 0),
         "48": (0, 12, 0), "46": (0, 25, 0), "03": (0, 10, 0), "12": (0, 0, 6), "38": (0, 0, 13), E.ABROAD: (12, 0, 0)}
MANIFEST = {E.ZIP_FILE: {"last_modified": "Fri, 17 Jul 2026 11:28:42 GMT"},
            E.PDF_FILE: {"last_modified": "Wed, 26 Aug 2026 11:23:05 GMT"}}
INTERIM = ROOT / "data/interim/es/epsap.json"
PROVINCIA, COUNT = FIXTURE[0].index("PROVINCIA"), FIXTURE[0].index(E.COUNT)
NAME = FIXTURE[0].index("NOMBRE_ORGANISMO")
UV = next(i for i, r in enumerate(FIXTURE) if r[NAME] == "VALÈNCIA (ESTUDI GENERAL)")


def rows(change=None):
    out = copy.deepcopy(FIXTURE)
    if change:
        change(out)
    return out


def process(sheet_rows, table=TABLE, manifest=MANIFEST):
    """Epsap.process() on a raw folder with a zip of an xlsx of `sheet_rows` and a stand-in PDF, against `table` as
    Table 1.6 (its sums as the total row)."""
    sums = [sum(row[i] for row in table.values()) for i in range(3)]
    published = {"estado": sums[0], "comunidad": sums[1], "local": sums[2], "total": sum(sums)}
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp)
        book = xlsx({E.SHEET: sheet_rows})
        (raw / E.ZIP_FILE).write_bytes(zip_bytes({E.XLSX: book, "Agrupaciones_Edad_Enero_2026.xlsx": b"unused"}))
        (raw / E.PDF_FILE).write_bytes(b"%PDF-1.5 stand-in")
        src = E.Epsap()
        with mock.patch.object(E.Epsap, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                mock.patch.object(E, "TABLE_1_6", table), mock.patch.object(E, "PUBLISHED", published), \
                mock.patch.object(E, "read_manifest", return_value=manifest):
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
        self.assertEqual(p["46"]["groups"]["universidades"], 35)  # 25 of its own and the Universitat de València
        self.assertEqual(p["01"]["groups"]["comunidad"], 15)  # the rest of Álava's community staff
        self.assertEqual(sum(c["groups"]["universidades"] for c in p.values()), 102)

    def test_the_universitat_de_valencia_moves_from_alicante_to_valencia(self):
        p = self.out["provinces"]
        self.assertEqual((p["03"]["groups"]["universidades"], p["46"]["groups"]["universidades"]), (0, 35))
        self.assertEqual((p["03"]["functions"]["universidades"], p["46"]["functions"]["universidades"]), (0, 35))
        self.assertEqual((p["03"]["types"]["carrera"], p["46"]["types"]["carrera"]), (0, 10))
        self.assertEqual(self.out["corrections"],
                         [{"university": "VALÈNCIA (ESTUDI GENERAL)", "from": "03", "to": "46", "people": 10}])
        self.assertEqual((self.out["table_1_6"]["03"], self.out["table_1_6"]["46"]), (10, 25))

    def test_without_its_staff_nothing_moves(self):
        def drop(r):
            del r[UV]
        out = process(rows(drop), {**TABLE, "03": (0, 0, 0)})
        self.assertEqual(out["corrections"], [])
        self.assertEqual(out["provinces"]["46"]["groups"]["universidades"], 25)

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
        self.assertEqual(total, 718)

    def test_payload_keeps_edition_dates_links_and_hashes(self):
        o = self.out
        self.assertEqual((o["edition"], o["dates"]["cataluna_ccaa"]), ("2026-01", "2025-07-01"))
        self.assertEqual(o["_files"], [E.ZIP_FILE, E.PDF_FILE])
        self.assertEqual(set(o["sha256"]), {E.ZIP_FILE, E.PDF_FILE})
        self.assertTrue(all(len(h) == 64 for h in o["sha256"].values()))
        self.assertIn("%20.pdf", o["links"]["pdf"])
        self.assertTrue(o["credit"].startswith("Origen de los datos: Ministerio para la Transformación Digital"))

    def test_each_file_brings_its_own_update_day(self):
        self.assertEqual(self.out["updated"], {"zip": "2026-07-17", "pdf": "2026-08-26"})
        self.assertEqual(self.out["vintage"],
                         "EPSAP, enero de 2026; microdatos del 17 de julio de 2026, PDF del 26 de agosto de 2026")
        with self.assertRaisesRegex(RuntimeError, "Last-Modified"):
            process(rows(), manifest={E.ZIP_FILE: MANIFEST[E.ZIP_FILE]})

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

    def test_a_mismatch_with_a_row_of_the_bulletin_fails(self):
        # the same totals, one person moved between provinces: only the rows tell
        with self.assertRaisesRegex(ValueError, r"EPSAP 12: the microdata give \(0, 0, 6\), the bulletin's Table 1.6"):
            process(rows(), {**TABLE, "12": (0, 0, 5), "38": (0, 0, 14)})

    def test_rows_that_do_not_add_up_to_the_total_row_fail(self):
        with mock.patch.object(E, "PUBLISHED", {**PUBLISHED, "local": 121, "total": 719}), \
                self.assertRaisesRegex(ValueError, "its total row"):
            E.verify(E.parse(FIXTURE), TABLE)

    def test_a_university_out_of_its_pinned_province_fails(self):
        def elsewhere(r):
            r[UV][PROVINCIA] = "VALÈNCIA/VALENCIA"
        def unknown(r):
            r[UV][NAME] = "VALENCIA INTERNACIONAL"
        with self.assertRaisesRegex(ValueError, "«VALÈNCIA \\(ESTUDI GENERAL\\)» in 46, pinned to 03"):
            process(rows(elsewhere))
        with self.assertRaisesRegex(ValueError, "«VALENCIA INTERNACIONAL» in 03, pinned to no province"):
            process(rows(unknown))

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


class UniversitiesTest(unittest.TestCase):
    """The province the bulletin gives each university, as the January 2026 microdata have it (E564)."""

    def test_the_known_oddities_are_pinned(self):
        u = E.UNIVERSITY_PROVINCES
        self.assertEqual(len(u), 49)
        self.assertEqual(u["PAIS VASCO/EUSKAL HERRIKO UNIBERTSITATEA"], "01")  # Álava, rectorate in Bizkaia
        self.assertEqual(u["CASTILLA-LA MANCHA"], "45")  # Toledo, rectorate in Ciudad Real
        self.assertEqual(u["VALÈNCIA (ESTUDI GENERAL)"], "03")  # Alicante, no campus there
        self.assertEqual(E.MOVED, {"VALÈNCIA (ESTUDI GENERAL)": "46"})
        self.assertTrue(set(u.values()) <= set(E.PROVINCES))

    def test_the_table_is_the_bulletins(self):
        sums = [sum(row[i] for row in E.TABLE_1_6.values()) for i in range(3)]
        self.assertEqual([*sums, sum(sums)], [E.PUBLISHED[k] for k in ("estado", "comunidad", "local", "total")])
        self.assertEqual((E.TABLE_1_6["03"], E.TABLE_1_6["46"]), ((10_972, 72_311, 21_426), (21_233, 94_708, 30_617)))


@unittest.skipUnless(INTERIM.exists(), "epsap not processed")
class InterimTest(unittest.TestCase):
    def test_the_real_universities_and_the_correction(self):
        d = json.loads(INTERIM.read_text())["data"]
        self.assertEqual(d["corrections"],
                         [{"university": "VALÈNCIA (ESTUDI GENERAL)", "from": "03", "to": "46", "people": 8602}])
        p = d["provinces"]
        self.assertEqual((p["03"]["groups"]["universidades"], p["46"]["groups"]["universidades"]), (7065, 14157))
        self.assertEqual((p["01"]["groups"]["universidades"], p["48"]["groups"]["universidades"]), (7226, 0))
        self.assertEqual(p["45"]["groups"]["universidades"], 4768)
        self.assertEqual(sum(p["03"]["groups"].values()), 104_709 - 8602)
        self.assertEqual(d["updated"], {"zip": "2026-07-17", "pdf": "2026-08-26"})


if __name__ == "__main__":
    unittest.main()
