"""Years to repay the debt (Spain): each town hall's outstanding debt at the close of the CONPREL year over its ahorro
bruto of that year (pipeline/build/spain_deuda_anos.py, DECISIONS E437-E440) and the debt file that moves with CONPREL
(pipeline/sources/es/deuda_viva.py, A162). The numbers are made up here, easy to check by hand."""

from __future__ import annotations

import unittest

from pipeline.sources.es import conprel as C
from pipeline.sources.es import deuda_viva as D

class Source(unittest.TestCase):
    def test_the_closing_debt_moves_with_conprel(self):
        self.assertEqual(D.DeudaVivaCierreConprel.DATE, f"{C.YEAR}-12-31")
        self.assertEqual(D.DeudaVivaCierreConprel.info.id, "deuda_viva_cierre_conprel")
        url, name = D.url(D.DeudaVivaCierreConprel.DATE)
        self.assertEqual(name, f"deuda-viva-ayuntamientos-{C.YEAR}12.xlsx")
        self.assertEqual(url, "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/informacioneells/"
                              f"{C.YEAR}/deuda-viva-ayuntamientos-{C.YEAR}12.xlsx")

    def test_the_existing_source_is_unchanged(self):
        s = D.DeudaVivaAyuntamientos
        self.assertEqual((s.info.id, s.DATE), ("deuda_viva_ayuntamientos", "2025-12-31"))
        self.assertEqual(s().files(), ["deuda-viva-ayuntamientos-202512.xlsx"])
        self.assertEqual(D.url(s.DATE)[0], "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/"
                                           "informacioneells/2025/deuda-viva-ayuntamientos-202512.xlsx")
        self.assertEqual(s.info.title, "Deuda viva de las Entidades Locales: outstanding debt of every town hall at 31 "
                                       "December 2025")


if __name__ == "__main__":
    unittest.main()
