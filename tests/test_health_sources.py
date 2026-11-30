"""The Ministerio de Sanidad's catalogues (pipeline/sources/es/sanidad.py): CatDUE lines and municipality codes, the
24-hour flag, and the CNH directory joined with its concierto, a complex's included."""

import unittest
from datetime import date

from pipeline.sources.es import sanidad

DUE = (
    '"2261";"SERVICIO DE URGENCIA DE ATENCIÓN PRIMARIA (SUAP)";"CENTRO SALUD ABLA";"04510";"ABLA";"697956216";"SUAP";'
    '"Lunes a viernes: de 15h a 8h del día siguiente. Sábados, domingos y festivos: 24 horas.";"40010";'
    '"SERVICIO DE URGENCIA DE ATENCIÓN PRIMARIA";"CALLE SANTOS MÁRTIRES, Nº 22"\n'
    '"2262";"SUAP";"CENTRO SALUD ADRA";"04770";"ADRA";"950579628";"SUAP";"24 horas.";"40031";"SUAP";'
    '"AVENIDA PICASO, Nº 1"\n'
    '"9";"PAC";"CS MADRID";"28001";"MADRID";"";"PAC";"24 Horas";"280796";"PAC";"CALLE MAYOR 1"\n'
    '\n'
    '"short";"row"\n'
)

DIRECTORY_HEAD = ["CCN", "CODCNH", "Nombre Centro", "Dirección", "Teléfono", "Cód. Municipio", "Municipio",
                  "Cód. Provincia", "Provincia", "Cód. CCAA", "CCAA", "Código Postal", "CAMAS",
                  "Cód. Clase de Centro", "Clase de Centro", "Cód. Dep. Funcional", "Dependencia Funcional",
                  "Forma parte Complejo", "CODIDCOM", "Nombre del Complejo", "ALTA", "Email"]
STRUCTURE_HEAD = ["CCN", "CODCNH", "Nombre Centro", "Cód. Provincia", "Provincia", "Cód. CCAA", "CCAA", "AD",
                  "Cod Concierto", "Concierto", "Forma parte Complejo", "CODIDCOM"]


def row(code, name, muni6, cls, dep, complex_=None):
    return ["1", code, name, "Calle Santa Soria 22 -", "9", muni6, "M", "31", "P", "15", "C", "31200", "108", cls,
            "x", dep, "x", "S" if complex_ else "N", complex_, None, "N", "e"]


class CatDueTest(unittest.TestCase):
    def test_lines(self):
        pts = sanidad.points(DUE)
        self.assertEqual([p["id"] for p in pts], ["2261", "2262", "9"])
        abla = pts[0]
        self.assertEqual(abla["kind"], "SUAP")
        self.assertEqual(abla["centre"], "CENTRO SALUD ABLA")
        self.assertEqual(abla["address"], "CALLE SANTOS MÁRTIRES, Nº 22")
        self.assertEqual(abla["postcode"], "04510")

    def test_municipality_code_gets_its_leading_zero_back(self):
        self.assertEqual(sanidad.municipality_of_due("40010"), "04001")
        self.assertEqual(sanidad.municipality_of_due("280796"), "28079")
        self.assertEqual([p["municipality"] for p in sanidad.points(DUE)], ["04001", "04003", "28079"])

    def test_municipality_codes_of_provinces_under_ten(self):
        # every five-digit code in the 2026 file is a province under 10 that lost its zero
        self.assertEqual(sanidad.municipality_of_due("10029"), "01002")  # Amurrio
        self.assertEqual(sanidad.municipality_of_due("99033"), "09903")  # Villarcayo de Merindad de Castilla la Vieja
        self.assertEqual(sanidad.municipality_of_due("81017"), "08101")  # L'Hospitalet de Llobregat

    def test_all_day_only_when_the_hours_say_24_horas_and_nothing_more(self):
        self.assertEqual([p["all_day"] for p in sanidad.points(DUE)], [False, True, True])
        for hours in ("24 horas (asistencias solo fuera del centro)",
                      "24 horas (de 8h a 15h: asistencias solo fuera del centro. De 15h a 8h: asistencias fuera y "
                      "dentro del centro)"):
            self.assertFalse(sanidad.ALL_DAY.fullmatch(hours))

    def test_nursing_and_on_call_points(self):
        self.assertTrue(sanidad.NURSING.match("Cuidados de enfermería de lunes a viernes: de 21h a 8h"))
        self.assertTrue(sanidad.ON_CALL.search("Lunes a viernes: guardia lozalizada de 15h a 8h"))
        self.assertFalse(sanidad.ON_CALL.search("24 horas."))

    def test_in_word_expansions_are_undone(self):
        # real CatDUE 2026 addresses
        cases = {"CALLE BUENAVENIDAISTA, S/N": "CALLE BUENAVISTA, S/N",
                 "CALLE JACINTO BENAVENIDAENTE, Nº 5": "CALLE JACINTO BENAVENTE, Nº 5",
                 "CALLE DE LA CARRETERAUZ, S/N": "CALLE DE LA CRUZ, S/N",
                 "CALLE SAN CALLEEMENTE, Nº 2": "CALLE SAN CLEMENTE, Nº 2",
                 "CALLE TELECALLEUB, S/N": "CALLE TELECLUB, S/N",
                 "TRAVENIDAESÍA DEL SOL, Nº 3": "TRAVESÍA DEL SOL, Nº 3",
                 "CALLE ALVARO FLOREZ ESTRAVENIDAESÍAADA, Nº 21": "CALLE ALVARO FLOREZ ESTRADA, Nº 21",
                 "AVENIDA DE LA DEMOCARRETERAACIA, S/N": "AVENIDA DE LA DEMOCRACIA, S/N",
                 "CALLE CALLEJÓN DE LOS MOLINOS, S/N": "CALLE CALLEJÓN DE LOS MOLINOS, S/N",
                 "CARRETERA DE NAVARRA, Nº 1": "CARRETERA DE NAVARRA, Nº 1"}
        self.assertEqual({a: sanidad.repair_address(a) for a in cases}, cases)

    def test_update_date_for_the_licence(self):
        entry = {"last_modified": "Thu, 05 Feb 2026 08:13:18 GMT"}
        self.assertEqual(sanidad.vintage("Catálogo 2026", {"f": entry}, "f"), "Catálogo 2026 (actualizado 05-02-2026)")
        self.assertEqual(sanidad.vintage("Catálogo 2026", {}, "f"), "Catálogo 2026")


class CnhTest(unittest.TestCase):
    def test_rows_and_concierto_through_the_complex(self):
        directory = [DIRECTORY_HEAD,
                     row("310121", "Hospital Garcia Orcoyen", "310977", "C11", "2"),
                     row("140121", "Hospital Valle de Los Pedroches", "140380", "C11", "2", complex_="140285"),
                     row("999999", "Clínica sin estructura", "280796", "C12", "20"),
                     []]
        structure = [STRUCTURE_HEAD,
                     ["1", "310121", "x", "31", "P", "15", "C", "S", "01", "Sin concierto", "N", None],
                     ["1", "140121", "x", "14", "P", "01", "C", "DC", "DC", "DC", "S", "140285"],
                     [None, "140285", "x", "14", "P", "01", "C", "S", "04", "Red de utilización pública (RUP)", "N",
                      None]]
        rows, via_complex = sanidad.hospitals(directory, structure)
        self.assertEqual(via_complex, 1)
        by = {h["code"]: h for h in rows}
        self.assertEqual(set(by), {"310121", "140121", "999999"})
        g = by["310121"]
        self.assertEqual((g["municipality"], g["class"], g["dependency"], g["agreement"], g["beds"], g["complex"]),
                         ("31097", "C11", 2, "Sin concierto", 108, None))
        self.assertEqual(by["140121"]["agreement"], "Red de utilización pública (RUP)")
        self.assertEqual(by["140121"]["complex"], "140285")
        self.assertIsNone(by["999999"]["agreement"])

    def test_stale_edition(self):
        self.assertFalse(sanidad.stale(2025, date(2026, 11, 28)))
        self.assertTrue(sanidad.stale(2024, date(2026, 1, 2)))


if __name__ == "__main__":
    unittest.main()
