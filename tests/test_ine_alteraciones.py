"""INE's municipality changes (pipeline/sources/es/ine_alteraciones.py) on cut-down copies of its pages: the
intercensal phrasings as INE writes them, its yearly lists of municipalities created and gone, and which codes the
elections need."""

import unittest

from pipeline.sources.es import ine_alteraciones as A


def intercensal(code: str, name: str, *sentences: str) -> str:
    """An intercensal page as INE builds it: the municipality's header, then one <p> per change."""
    ps = "".join(f'<p>\n<Img SRC="nace.gif" alt="Nace">\n&nbsp;{s}\n</p>' for s in sentences)
    return (f'<span class="TITULOH3">Provincia:&nbsp;1&nbsp;Araba/Álava&nbsp;&nbsp;&nbsp;&nbsp;Municipio:&nbsp;{code}'
            f'&nbsp;{name}&nbsp;</span><table summary="alteraciones"><tr><td class="alteraciones">{ps}</td></tr></table>')


YEARLY = """<div id="contieneHtml"><table>
 <tr><td colspan="6" class="once">Relaci&oacute;n de municipios creados</td></tr>
 <tr class="diezcarne"><td>Provincia</td><td>C&oacute;digo</td><td>Denominaci&oacute;n</td><td>Municipio del que se segrega&nbsp;</td><td>Fecha resoluci&oacute;n REL</td><td>Fecha de efectos </td></tr>
 <tr><td>Bizkaia</td><td>48 916 1</td><td>Usansolo</td><td>48 036 6 Galdakao</td><td>22/12/2023</td><td>22/12/2023</td></tr>
 <tr><td colspan="6" class="once">Relaci&oacute;n de municipios desaparecidos</td></tr>
 <tr><td class="diezcarne">Provincia</td><td class="diezcarne">C&oacute;digo</td><td class="diezcarne">Denominaci&oacute;n</td><td class="diezcarne">Municipio al que se incorpora&nbsp;</td><td colspan="2">Fecha de extinci&oacute;n</td></tr>
 <tr><td>Ourense</td><td>32 013 5</td><td>Carballeda de Valdeorras</td><td>32 900 1 Nueva</td><td>05/03/2016</td></tr>
 <tr><td>&nbsp;</td></tr>
</table><table>
 <tr><td colspan="7" class="once">Cambio de denominaci&oacute;n de los municipios</td></tr>
 <tr class="diezcarne"><td>Provincia</td><td>Denominaci&oacute;n nueva</td><td>C&oacute;digo</td><td>Denominaci&oacute;n anterior</td><td>Fecha</td></tr>
 <tr><td>Navarra</td><td>Atetz</td><td>31 040 3</td><td>Atez/Atetz</td><td>23/06/2023</td></tr>
</table></div><div id="footer"></div>"""

# The 2001 page as INE has it: the period in the heading, no dates of effect, codes "06 9022", tags in capitals, "_"
# in an empty table.
YEARLY_2001 = """<p>/ Modificaciones registradas entre el 01-01-2000 y el 01-01-2001 </p><div id="contieneHtml"><table>
 <tr><td colspan="4">Relaci&oacute;n de municipios creados</td></tr>
 <tr><td>Provincia</td><td>C&oacute;digo</td><td>Denominaci&oacute;n</td><td>Municipio del que se segrega&nbsp;</td></tr>
 <TR><TD>Badajoz</TD><TD>06 9022</TD><TD>Pueblonuevo del Guadiana</TD><TD>06 0153 Badajoz</TD></TR>
 <tr><td colspan="4">Relaci&oacute;n de municipios desaparecidos</td></tr>
 <tr><td>Provincia</td><td>C&oacute;digo</td><td>Denominaci&oacute;n</td><td>Municipio al que se incorpora&nbsp;</td></tr>
 <tr><td>_</td><td>_</td><td>_</td><td>_</td></tr>
 <tr><td colspan="4">Cambio de denominaci&oacute;n de los municipios</td></tr>
 <tr><td>Alicante/Alacant</td><td>Benigembla</td><td>03</td><td>0298</td><td>Benichembla</td></tr>
</table></div><div id="footer"></div>"""


class IntercensalTest(unittest.TestCase):
    def test_the_phrasings(self):
        cases = [
            ("01015", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque se agrupa en el municipio "
                      "01902 (Lantarón)", {"kind": "merged", "into": ["01902"], "between_censuses": [1970, 1981]}),
            ("05003", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque se integra en el municipio "
                      "05073 (Flores de Ávila)", {"kind": "absorbed", "into": ["05073"], "between_censuses": [1970, 1981]}),
            ("01902", "Entre el Censo de 1981 y el anterior, aparece este municipio porque se fusionan los municipios "
                      "01015 (Bergüenda) y 01048 (Salcedo)",
             {"kind": "merged", "from": ["01015", "01048"], "between_censuses": [1970, 1981]}),
            ("08904", "Entre el Censo de 2001 y el anterior, aparece este municipio porque se segrega del municipio 08252",
             {"kind": "split", "from": ["08252"], "between_censuses": [1991, 2001]}),
            ("04904", "Entre el censo de 2021 y el anterior, aparece este municipio porque se segrega de (04029) Berja. "
                      "(15/7/2015)", {"kind": "split", "from": ["04029"], "between_censuses": [2011, 2021],
                                      "effective": "2015-07-15"}),
        ]
        for code, sentence, want in cases:
            with self.subTest(code=code):
                events, mirrors = A.intercensal_events(intercensal(code, "X", sentence), code, "u")
                self.assertEqual(mirrors, 0)
                self.assertEqual(events, [{"code": code, "effective": None, "url": "u", **want}])

    def test_the_irregular_phrasings_on_real_pages(self):
        """Sentences copied from INE's pages, each as it is written there (typos and all)."""
        b81, b91, b01 = [1970, 1981], [1981, 1991], [1991, 2001]
        cases = [
            ("15026", "Entre el censo de 2021 y el anterior, desaparece este municipio porque se incorpora a (15902) "
                      "Oza-Cesuras. (17/7/2013)",
             [{"code": "15026", "kind": "absorbed", "into": ["15902"], "effective": "2013-07-17",
               "between_censuses": [2011, 2021]}]),
            ("18106", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque se integra en el municipio "
                      "20.Arenas del Rey", [{"code": "18106", "kind": "absorbed", "into": ["18020"], "effective": None,
                                             "between_censuses": b81}]),
            ("40187", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque se integra en el municipio "
                      "24 Ayllón", [{"code": "40187", "kind": "absorbed", "into": ["40024"], "effective": None,
                                     "between_censuses": b81}]),
            ("24072", "Entre el Censo de 1991 y el anterior, este municipio desaparece porque se integra por reparto "
                      "entre los municipios de 24064 (Cubillos del Sil) y 24169 (Toreno).",
             [{"code": "24072", "kind": "absorbed", "into": ["24064", "24169"], "effective": None,
               "between_censuses": b91}]),
            ("24195", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque se integra por partes en "
                      "los municipios 24004 (Almanza) y 24183 (Valderrueda)",
             [{"code": "24195", "kind": "absorbed", "into": ["24004", "24183"], "effective": None,
               "between_censuses": b81}]),
            ("12066", "Entre el Censo de 2001 y el anterior, este municipio desaparece porque se integra en la provincia "
                      "de Valencia como municipio 46902.Gátova",
             [{"code": "12066", "kind": "recoded", "into": ["46902"], "effective": None, "between_censuses": b01}]),
            ("27036", "Entre el Censo de 1981 y el anterior, este municipio desaparece porque cambia de nombre y aparece "
                      "como el municipio 27901 (Baralla)",
             [{"code": "27036", "kind": "recoded", "into": ["27901"], "effective": None, "between_censuses": b81}]),
            # The new code's page says the same change: it gives the old code's event, so the two pages agree.
            ("27901", "Entre el Censo de 1981 y el anterior, aparece este municipio porque cambia de nombre y desaparece "
                      "el municipio 27036 (Neira de Jusá)",
             [{"code": "27036", "kind": "recoded", "into": ["27901"], "effective": None, "between_censuses": b81}]),
            ("17903", "(*) Entre el censo de 1991 y el anterior, aparece este municipio por fusión de entidades del "
                      "municipio 17007 (Amer).",
             [{"code": "17903", "kind": "split", "from": ["17007"], "effective": None, "between_censuses": b91}]),
            ("30902", "(*) En el censo de 1991 aparece este municipio por fusión de dos entidades, una de 30035 (San "
                      "Javier) y otra de 30037 (Torre Pacheco).",
             [{"code": "30902", "kind": "split", "from": ["30035", "30037"], "effective": None,
               "between_censuses": b91}]),
            ("24111", "1991 desaparece bajo las aguas del pantano de Riaño",
             [{"code": "24111", "kind": "gone", "into": [], "effective": None, "between_censuses": b91}]),
        ]
        for code, sentence, want in cases:
            with self.subTest(code=code):
                events, mirrors = A.intercensal_events(intercensal(code, "X", sentence), code, "u")
                self.assertEqual((events, mirrors), ([{**w, "url": "u"} for w in want], 0))

    def test_a_merger_undone_goes_back_to_the_municipalities_that_formed_it(self):
        page = intercensal("16907", "Valdemontecillo",
                           "Entre el Censo de 1981 y el anterior, aparece este municipio porque se fusionan los "
                           "municipios 16017 (Almodóvar del Pinar), 16081 (Chumillas) y 16199 (Solera del Gabaldón)",
                           "Entre el Censo de 1991 y el anterior, este municipio desaparece porque se integra en los "
                           "mismos municipios que lo formaron. R.D. 152/1983.")
        events, _ = A.intercensal_events(page, "16907")
        self.assertEqual([(e["kind"], e.get("into") or e.get("from")) for e in events],
                         [("merged", ["16017", "16081", "16199"]), ("absorbed", ["16017", "16081", "16199"])])
        lone = intercensal("16907", "X", "Entre el Censo de 1991 y el anterior, este municipio desaparece porque se "
                                         "integra en los mismos municipios que lo formaron.")
        with self.assertRaisesRegex(ValueError, "formed it"):
            A.intercensal_events(lone, "16907")

    def test_changes_before_the_first_election_are_not_read(self):
        """A change the 1970 census or an earlier one recorded is older than every election: its sentence is
        recognised by its census, and its clause is not read (INE writes some of them in ways no later one uses)."""
        page = intercensal("09186", "X", "Entre el Censo de 1887 y el anterior, crece el término del municipio porque "
                                         "incorpora a las entidades Momediano y Paresotas de 09500 (Aforados de Losa)",
                           "Entre el Censo de 1930 y el anterior, aparece este municipio porque cambia de nombre y "
                           "desaparece el municipio 09536 (San Clemente del Valle)")
        self.assertEqual(A.intercensal_events(page, "09186"), ([], 0))

    def test_the_other_side_of_a_province_change_is_a_mirror(self):
        page = intercensal("46902", "Gátova", "(*) Entre el censo de 2001 y el anterior, aparece este municipio porque "
                                              "se segrega de la provincia de Castellón.")
        self.assertEqual(A.intercensal_events(page, "46902"), ([], 1))

    def test_the_other_side_of_a_change_and_footnotes_are_not_changes(self):
        page = intercensal("06063", "Herrera del Duque",
                           "[1] En este Censo se denominaba Herrera", "[*] El dato de hogares puede contener errores",
                           "Entre el Censo de 1991 y el anterior, disminuye el término del municipio porque independiza "
                           "a 06500 (Peloche)",
                           "Entre el Censo de 2001 y el anterior, crece el término del municipio porque incorpora a "
                           "06500 (Peloche)")
        self.assertEqual(A.intercensal_events(page, "06063"), ([], 2))

    def test_no_data_and_another_code(self):
        self.assertEqual(A.intercensal_events("<p>No existen datos para esa consulta</p>", "48916"), ([], 0))
        with self.assertRaisesRegex(ValueError, "is for 01015"):
            A.intercensal_events(intercensal("01015", "Bergüenda"), "01048")

    def test_an_unknown_phrasing_fails_in_process_and_is_skipped_in_fetch(self):
        page = intercensal("01001", "X", "Entre el Censo de 1991 y el anterior, este municipio se divide en dos")
        with self.assertRaisesRegex(ValueError, "unknown change"):
            A.intercensal_events(page, "01001")
        self.assertEqual(A.intercensal_events(page, "01001", strict=False), ([], 0))
        with self.assertRaisesRegex(ValueError, "unknown sentence"):
            A.intercensal_events(intercensal("01001", "X", "Algo pasó"), "01001")

    def test_census_before(self):
        self.assertEqual([A.census_before(y) for y in (1981, 1991, 2021, 1857)], [1970, 1981, 2011, 1842])
        with self.assertRaises(ValueError):
            A.census_before(1842)


class YearlyTest(unittest.TestCase):
    def test_created_and_gone_with_their_dates(self):
        self.assertEqual(A.yearly_events(YEARLY, "u"), [
            {"code": "48916", "kind": "split", "from": ["48036"], "effective": "2023-12-22", "between_censuses": None,
             "url": "u"},
            {"code": "32013", "kind": "absorbed", "into": ["32900"], "effective": "2016-03-05", "between_censuses": None,
             "url": "u"}])

    def test_the_2001_page_dates_a_change_by_its_period(self):
        self.assertEqual(A.yearly_events(YEARLY_2001, "u"), [
            {"code": "06902", "kind": "split", "from": ["06015"], "effective": None,
             "between_dates": ["2000-01-01", "2001-01-01"], "between_censuses": None, "url": "u"}])
        with self.assertRaisesRegex(ValueError, "reads"):  # neither a date of effect nor a period
            A.yearly_events(YEARLY_2001.replace("entre el 01-01-2000", "desde"))

    def test_a_row_it_cannot_read_fails(self):
        with self.assertRaisesRegex(ValueError, "reads"):
            A.yearly_events(YEARLY.replace("48 916 1", "48-916"))


class WantedTest(unittest.TestCase):
    def test_codes_some_election_has_and_another_lacks(self):
        per = [{"01015", "01048", "02001"}, {"01902", "02001"}, {"01902", "02001", "02002"}]
        self.assertEqual(A.wanted(per), {"01015", "01048", "01902", "02002"})


class FirstCensusTest(unittest.TestCase):
    """sentence_events reads from FIRST_CENSUS (1981), or from the census a caller asks for (ine_poblacion_censos: 1910)."""

    def test_sentence_events_reads_from_first_census(self):
        s = ["Entre el Censo de 1950 y el anterior, este municipio desaparece porque se integra en el municipio 28079 "
             "(Madrid)"]
        self.assertEqual(A.sentence_events(s, "28501"), ([], 0))  # ine_alteraciones reads from 1981
        events, _ = A.sentence_events(s, "28501", first_census=1910)
        self.assertEqual(events[0]["into"], ["28079"])


if __name__ == "__main__":
    unittest.main()
