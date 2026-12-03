"""MITECO's hunting workbook (pipeline/sources/es/caza.py): species found by their header in the 2023 and 2024 layouts,
the province spellings, blank against 0, releases of two origins and the totals check, on workbooks built in memory."""

import tempfile
import unittest
from pathlib import Path

from pipeline.sources.es import caza as C
from tests.test_calidad_aire import xlsx

TITLE_ROW = [None, None, None, C.TITLE]
SUB = [None, "Número de capturas de caza en la campaña 2023-2024 principalmente"]
HEAD = [None, "COMUNIDAD AUTÓNOMA", "PROVINCIA", "Caza Mayor", None, None, None, None, "Caza Menor de Aves", None,
        "Caza Menor de Mamíferos"]


def captures(birds: list[str], rows: list[list]) -> list[list]:
    """A captures sheet: big game Ciervo, Corzo, Gamo, Jabalí, then `birds`, then Conejo; each row [community,
    province, ciervo, corzo, gamo, jabalí, conejo] (the bird cells are left empty)."""
    species = [None, None, None, "Ciervo", "Corzo", "Gamo", "Jabalí", *birds, "Conejo"]
    out = [TITLE_ROW, SUB, [], HEAD, species]
    for comm, prov, *v in rows:
        out.append([None, comm, prov, *v[:4], *([None] * len(birds)), v[4]])
    return out


RELEASE_SPECIES = [None, None, None, None, "Corzo", "Jabalí", "Conejo"]


def releases(rows: list[list]) -> list[list]:
    """A releases sheet: rows [community, province, origin, corzo, jabalí, conejo]."""
    head = [None, "COMUNIDAD AUTÓNOMA", "PROVINCIA", "TIPO DE PROCEDENCIA", "Caza Mayor"]
    return [TITLE_ROW, [None, "Sueltas de especies cinegéticas - número de ejemplares"], [], head, RELEASE_SPECIES,
            *([None, *r] for r in rows)]


ROWS = [
    ["Aragón", "Huesca", "10", "20", None, "30", "100"],
    [None, "Zaragoza", "1", "2", None, None, "50"],
    ["Total Aragón", None, "11", "22", None, "30", "150"],
    ["País Vasco", "Vizcaya", None, None, None, None, None],
    ["Total País Vasco", None, None, None, None, None, None],
    ["Total general", None, "11", "22", None, "30", "150"],
]
RELEASES = [
    ["Aragón", "Huesca", "Administración", None, None, "5"],
    [None, None, "Otras procedencias", "1", None, "7"],
    [None, "Zaragoza", "Otras procedencias", None, None, "0"],
    ["Total Aragón", None, None, "1", None, "12"],
    ["Total general", None, None, "1", None, "12"],
]


def read(captures_rows, release_rows=RELEASES):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "AEF.xlsx"
        path.write_bytes(xlsx({C.CAPTURES: captures_rows, C.RELEASES: releases(release_rows)}))
        return C.workbook(path)


class WorkbookTest(unittest.TestCase):
    def test_columns_found_by_header_in_both_layouts(self):
        # 2022: no "Varias especies" among the birds; 2023 on: one more column before Conejo.
        for birds in (["Perdiz", "Zorzal"], ["Perdiz", "Zorzal", "Varias especies"]):
            got = read(captures(birds, ROWS))
            self.assertEqual(got["provinces"]["22"]["hunted"],
                             {"conejo": 100, "corzo": 20, "jabali": 30, "ciervo": 10, "gamo": None})
            self.assertEqual(got["spain"]["hunted"]["conejo"], 150)

    def test_a_missing_or_repeated_header_fails(self):
        with self.assertRaisesRegex(RuntimeError, "'Conejo' found 0 times"):
            C.columns(["Corzo", "Jabalí", "Ciervo", "Gamo"], C.SPECIES, "s")
        with self.assertRaisesRegex(RuntimeError, "'Corzo' found 2 times"):
            C.columns(["Corzo", "Corzo", "Jabalí", "Ciervo", "Gamo", "Conejo"], C.SPECIES, "s")

    def test_blank_is_none_and_zero_is_zero(self):
        got = read(captures([], ROWS))
        self.assertEqual(got["provinces"]["48"]["hunted"], dict.fromkeys(C.SPECIES))
        self.assertIsNone(got["provinces"]["50"]["hunted"]["jabali"])
        self.assertEqual(got["provinces"]["50"]["released"]["conejo"], 0)
        self.assertIsNone(got["provinces"]["48"]["released"])  # no release row

    def test_releases_add_the_rows_of_each_origin(self):
        got = read(captures([], ROWS))
        self.assertEqual(got["provinces"]["22"]["released"], {"conejo": 12, "corzo": 1, "jabali": None})
        self.assertEqual(got["spain"]["released"], {"conejo": 12, "corzo": 1, "jabali": 0})

    def test_subtitle_kept_verbatim(self):
        self.assertEqual(read(captures([], ROWS))["header"], SUB[1])

    def test_totals_must_add_up(self):
        bad = [r[:] for r in ROWS]
        bad[2][6] = "151"  # Total Aragón conejo
        with self.assertRaisesRegex(RuntimeError, "Total Aragón Conejo is 151, its provinces add up to 150"):
            read(captures([], bad))
        bad = [r[:] for r in ROWS]
        bad[5][3] = "23"  # Total general corzo
        with self.assertRaisesRegex(RuntimeError, "Total general Corzo is 23"):
            read(captures([], bad))

    def test_unknown_province_fails(self):
        bad = [r[:] for r in ROWS]
        bad[1][1] = "Zaragosa"
        with self.assertRaisesRegex(RuntimeError, "unknown province 'Zaragosa'"):
            read(captures([], bad))

    def test_a_fraction_is_not_a_count(self):
        with self.assertRaisesRegex(RuntimeError, "is not a count"):
            C.count("2.5", "x")
        self.assertIsNone(C.count(None, "x"))
        self.assertEqual(C.count("0", "x"), 0)


class ProvinceTableTest(unittest.TestCase):
    def test_every_province_has_a_spelling(self):
        from pipeline.sources.es.provinces import PROVINCES

        self.assertEqual(set(C.PROVINCE_CODES.values()), set(PROVINCES))

    def test_the_2024_file_reads_with_its_totals(self):
        path = C.Caza().raw_dir / C.XLSX_URL.rsplit("/", 1)[1]
        if not path.exists():
            self.skipTest("AEF_2024_CAZA.xlsx not downloaded")
        got = C.workbook(path)
        self.assertEqual(len(got["provinces"]), 49)  # no Guipúzcoa, Ceuta or Melilla
        self.assertEqual(got["spain"]["hunted"], {"conejo": 5593152, "corzo": 100776, "jabali": 483110,
                                                  "ciervo": 167692, "gamo": 40019})
        self.assertEqual(got["spain"]["released"]["conejo"], 152214)
        self.assertIsNone(got["provinces"]["33"]["hunted"]["conejo"])  # Asturias: blank, not 0


if __name__ == "__main__":
    unittest.main()
