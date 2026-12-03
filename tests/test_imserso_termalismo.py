"""The source imserso_termalismo (pipeline/sources/es/imserso_termalismo.py, DECISIONS F172) on a cut of the real BOE
XML: four rows of annex III (one community, a spa with months unscheduled, one with the free shuttle, two lodgings of
Graena), the articles it reads and the legend; and process()'s failures on each unexpected shape."""

import re
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import imserso_termalismo as I

FIXTURE = Path(__file__).parent / "fixtures" / "imserso_termalismo" / "anexo3_muestra.xml"
XML = FIXTURE.read_text(encoding="utf-8")


def parse(xml: str = XML) -> dict:
    with mock.patch.object(I, "ROWS", 4):
        return I.parse(xml)


class ParseTest(unittest.TestCase):
    def test_rows(self):
        rows = parse()["rows"]
        self.assertEqual([r["name"] for r in rows], ["SAN NICOLÁS", "ALHAMA DE GRANADA",
                                                     "GRAENA 1 (Hostales Mutual y Soledad)",
                                                     "GRAENA 2 (Hotel Balneario)"])
        self.assertEqual({r["community"] for r in rows}, {"ANDALUCÍA"})
        self.assertEqual([(r["province"], r["province_name"], r["locality"]) for r in rows[:2]],
                         [("04", "Almería", "Alhama de Almería"), ("18", "Granada", "Alhama de Granada")])

    def test_codes_prices_months_shuttle(self):
        first, second, graena1, _ = parse()["rows"]
        self.assertEqual((first["codes"], first["codes_text"]), ([1, 2], "1-2"))
        self.assertEqual(first["prices"], [420.31, 420.31] + [443.51] * 7 + [420.31, 420.31])
        self.assertTrue(all(isinstance(p, float) for p in first["prices"]))
        self.assertEqual(first["scheduled"], [True] * 5 + [False, False] + [True] * 4)  # no stays in July and August
        self.assertFalse(first["shuttle"])
        self.assertTrue(second["shuttle"])
        self.assertFalse(second["scheduled"][0])  # nothing in February
        self.assertEqual(graena1["prices"][0], 322.45)

    def test_articles_and_legend(self):
        d = parse()
        self.assertEqual((d["places"], d["turn_days"], d["nights"], d["imserso_per_place"]), (199000, 10, 9, [178.43, 201.63]))
        self.assertEqual(d["treatments"], {"1": "Reumatológico", "2": "Respiratorio", "3": "Digestivo",
                                           "4": "Renal y Vías Urinarias", "5": "Dermatológico", "6": "Nervios"})
        self.assertEqual((d["boe"], d["year"], d["published"], d["updated"]),
                         ("BOE-A-2026-23163", 2027, "2026-11-04", "2026-11-04T07:16:16"))

    def test_provinces(self):
        self.assertEqual([I.province_code(n) for n in ("Castellón/Castelló", "Valencia/València", "A Coruña", "La Rioja",
                                                       "Bizkaia", "Almería")],
                         ["12", "46", "15", "26", "48", "04"])
        with self.assertRaisesRegex(RuntimeError, "unknown province"):
            I.province_code("Valencia/Castelló")
        with self.assertRaisesRegex(RuntimeError, "unknown province"):
            I.province_code("Atlántida")


class FailTest(unittest.TestCase):
    def fails(self, xml: str, message: str):
        with self.assertRaisesRegex(RuntimeError, message):
            parse(xml)

    def test_a_row_of_fifteen_cells(self):
        xml = re.sub(r'\s*<td class="cuerpo_tabla_centro">\*</td>', "", XML, count=1)
        self.fails(xml, "15 cells")

    def test_a_code_outside_the_legend(self):
        self.fails(XML.replace(">1-2<", ">1-7<", 1), "treatment codes '1-7'")

    def test_no_legend(self):
        self.fails(XML.replace("Códigos de los tratamientos termales", "Tratamientos"), "no legend")

    def test_a_legend_without_code_six(self):
        self.fails(re.sub(r"\s6\.\s+Nervios\.", "", XML), "expected 1 to 6")  # the BOE writes «6.\xa0Nervios»

    def test_a_malformed_price(self):
        self.fails(XML.replace(">420,31<", ">420.31<", 1), "malformed price")

    def test_a_row_off_the_two_prices(self):
        self.fails(XML.replace(">420,31<", ">420,30<", 1), "two prices of 2027")

    def test_another_count_of_rows(self):
        with self.assertRaisesRegex(RuntimeError, "4 rows in annex III, expected 87"):
            I.parse(XML)

    def test_the_articles(self):
        self.fails(XML.replace("Se convocan", "Se ofrecen"), "places, the length")
        self.fails(XML.replace("acercamiento gratuito", "acercamiento"), "free shuttle")

    def test_figures_the_texts_repeat(self):
        # the source's description and the lens's texts are written from YEAR, the two dates, PLACES and
        # IMSERSO_PER_PLACE: another value in the call stops the pipeline instead of leaving them stale
        self.fails(XML.replace("año\xa02027", "año\xa02028"), "the annex's year is 2028")
        self.fails(XML.replace("199.000 plazas", "200.000 plazas"), "the places of the call is 200000")
        self.fails(XML.replace("178,43", "180,00"), "the Imserso's amounts")
        self.fails(XML.replace("<fecha_publicacion>20261104", "<fecha_publicacion>20261105"), "the publication date")
        self.fails(XML.replace("Resolución de 30 de octubre", "Resolución de 31 de octubre"), "the resolution's date")

    def test_another_document(self):
        self.fails(XML.replace("<identificador>BOE-A-2026-23163", "<identificador>BOE-A-2026-1"), "not the XML")


class InfoTest(unittest.TestCase):
    def test_source(self):
        self.assertEqual(I.ImsersoTermalismo.info.id, "imserso_termalismo")
        self.assertEqual(I.LOW + I.HIGH, (0, 1, 9, 10, 2, 3, 4, 5, 6, 7, 8))
        self.assertEqual(sorted(I.LOW + I.HIGH), list(range(I.MONTHS)))


if __name__ == "__main__":
    unittest.main()
