"""Art. 26.1 of Ley 7/1985 from the BOE's open-data API (pipeline/sources/es/boe_lrbrl.py; DECISIONS F282): the
wording in force is read, not the 1985 one, with the law its 26.1 comes from, the cuts come out as whole numbers, and a doctored article stops the
parse. The fixture is the API's answer of 4 December 2026 (a legal text: no copyright, art. 13 TRLPI)."""

import unittest
from pathlib import Path

from pipeline.sources.es import boe_lrbrl as B

FIXTURE = (Path(__file__).parent / "fixtures" / "boe_lrbrl" / B.FILE).read_bytes()


class ParseTest(unittest.TestCase):
    def test_the_wording_in_force_is_taken(self):
        got = B.parse(FIXTURE)
        self.assertEqual(got["version"], {"id_norma": "BOE-A-2016-6839", "in_force": "2016-07-15"})
        self.assertIn(b"matadero", FIXTURE)  # the 1985 wording is in the answer…
        self.assertFalse(any("matadero" in p["text"] for p in got["paragraphs"]))  # …and is not read

    def test_the_paragraphs_come_from_ley_27_2013(self):
        # BOE-A-2016-6839 is STC 111/2016, which only touched 26.2: 26.1 keeps the words of Ley 27/2013.
        got = B.parse(FIXTURE)
        self.assertEqual(got["wording"], {"id_norma": "BOE-A-2013-13756", "in_force": "2013-12-31"})
        self.assertEqual(B.vintage(got), "Ley 7/1985, art. 26.1, wording of Ley 27/2013; in force since 31 December 2013")
        self.assertEqual(got["wording"]["law"], "Ley 27/2013")

    def test_a_new_wording_of_26_1_moves_the_wording_and_stops_the_vintage(self):
        last = FIXTURE.rfind(b"<version")
        changed = FIXTURE[:last] + FIXTURE[last:].replace("y medio ambiente urbano".encode(), "y movilidad urbana".encode(), 1)
        got = B.parse(changed)
        self.assertEqual(got["wording"], {"id_norma": "BOE-A-2016-6839", "in_force": "2016-07-15"})
        with self.assertRaisesRegex(ValueError, "WORDINGS does not name: BOE-A-2016-6839"):
            B.vintage(got)

    def test_the_vintage_ignores_the_locale(self):
        import locale
        for name in ("es_ES.UTF-8", "es_ES"):
            try:
                old = locale.setlocale(locale.LC_TIME, name)
                break
            except locale.Error:
                old = None
        if old is None:
            self.skipTest("no Spanish locale on this machine")
        try:
            self.assertIn("31 December 2013", B.vintage(B.parse(FIXTURE)))
        finally:
            locale.setlocale(locale.LC_TIME, "C")

    def test_the_cuts(self):
        got = B.parse(FIXTURE)["paragraphs"]
        self.assertEqual([(p["letter"], p["over"]) for p in got], [("a", None), ("b", 5000), ("c", 20000), ("d", 50000)])
        self.assertTrue(got[1]["text"].startswith("b) En los Municipios con población superior a 5.000 habitantes"))

    def test_only_section_1_is_read(self):
        # Section 2 has paragraphs a) to f) too (the services the Diputación coordinates): none of them is taken.
        got = B.parse(FIXTURE)["paragraphs"]
        self.assertFalse(any("Diputación" in p["text"] or p["text"].startswith("e)") for p in got))

    def test_a_missing_paragraph_raises(self):
        last = FIXTURE.rfind(b"<version")
        cut = FIXTURE[:last] + FIXTURE[last:].replace(
            "<p class=\"parrafo\">d) En los Municipios con población superior a 50.000".encode(),
            "<p class=\"parrafo\">En los Municipios con población superior a 50.000".encode(), 1)
        self.assertNotEqual(cut, FIXTURE)
        with self.assertRaisesRegex(ValueError, "a\\) to d\\)"):
            B.parse(cut)

    def test_a_paragraph_without_its_cut_raises(self):
        last = FIXTURE.rfind(b"<version")
        cut = FIXTURE[:last] + FIXTURE[last:].replace("población superior a 20.000".encode(), "más población".encode(), 1)
        with self.assertRaisesRegex(ValueError, "every municipality"):
            B.parse(cut)

    def test_a_later_wording_out_of_order_raises(self):
        first = FIXTURE.find(b'fecha_vigencia="19850423"')
        moved = FIXTURE[:first] + b'fecha_vigencia="20990101"' + FIXTURE[first + len(b'fecha_vigencia="19850423"'):]
        with self.assertRaisesRegex(ValueError, "latest in force"):
            B.parse(moved)

    def test_an_error_answer_raises(self):
        with self.assertRaisesRegex(ValueError, "status"):
            B.parse(b"<response><status><code>404</code></status></response>")


if __name__ == "__main__":
    unittest.main()
