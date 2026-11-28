"""The livestock of the Censo Agrario 2020 (pipeline/sources/es/censo_agrario.py): every species of table 51175 by
agricultural comarca, the hidden comarcas and the national cross-check."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import censo_agrario as C

HEADER = ("Ámbito territorial;Cría o engorde de ganado;Tipos de P.fisica y P.juridica ;"
          "Características básicas de la explotación;Tipo de dato;Total")
MUNI_HEADER = ("Total Nacional;Comunidades y Ciudades Autónomas;Provincias;Comarcas;Municipios;"
               "Características básicas de la explotación;Total")


def table_rows(geo: str, values: dict[str, tuple[str, str, str]]) -> list[str]:
    """The 51175 rows of one place: kind → (holdings, heads, UGT) as INE writes them; plus the rows process() skips."""
    out = []
    for kind in C.SPECIES:
        holdings, heads, ugt = values.get(kind, ("0", "0", "0"))
        for measure, value in zip(C.MEASURES, (holdings, heads, ugt)):
            out.append(f"{geo};{kind};{C.ALL_HOLDERS};{measure};{C.VALUE};{value}")
            out.append(f"{geo};{kind};{C.ALL_HOLDERS};{measure};Tamaño medio;.")
            out.append(f"{geo};{kind};Persona física;{measure};{C.VALUE};9.999")
    return out


def files(d: Path, national_cattle_heads: str = "1.250", more_munis: dict[str, str] | None = None) -> None:
    """The two tables of a tiny Spain: two comarcas of Álava with cattle, sheep and horses, and Ceuta hidden."""
    hidden = {kind: ("..", "..", "..") for kind in C.SPECIES}
    rows = [HEADER,
            *table_rows("Total Nacional", {"1 Bovinos": ("3", national_cattle_heads, "1.000"), "2 Ovinos": ("1", "900", "90"),
                                           "8 Equinos": ("1", "7", "0")}),
            *table_rows("01 Araba/Álava", {"1 Bovinos": ("3", "1.250", "1.000")}),
            *table_rows("0101 Cantábrica Alavesa", {"1 Bovinos": ("2", "1.000", "800"), "8 Equinos": ("1", "7", "0")}),
            *table_rows("0102 Estribaciones del Gorbea", {"1 Bovinos": ("1", "250", "200"), "2 Ovinos": ("1", "900", "90")}),
            *table_rows("5101 Ceuta", hidden)]
    (d / "51175.csv").write_text("\n".join(rows), encoding="utf-8")
    comarca = {"01001": "0101 Cantábrica Alavesa", "01002": "0102 Estribaciones del Gorbea", "51001": "5101 Ceuta",
               **(more_munis or {})}
    muni_rows = [MUNI_HEADER, "Total Nacional;;;;;Explotaciones;5", "Total Nacional;16 PAÍS VASCO;01 Araba/Álava;;;Explotaciones;5"]
    muni_rows += [f"Total Nacional;16 PAÍS VASCO;01 Araba/Álava;{c};{m} Pueblo;Explotaciones;1" for m, c in comarca.items()]
    (d / "75479.csv").write_text("\n".join(muni_rows), encoding="utf-8")


def process(d: Path, min_comarcas: int = 3) -> dict:
    with mock.patch.object(C.IneCensoAgrario, "raw_dir", new_callable=mock.PropertyMock, return_value=d), \
            mock.patch.object(C, "MIN_COMARCAS", min_comarcas):
        return C.IneCensoAgrario().process()


class ProcessTest(unittest.TestCase):
    def test_every_species_by_comarca(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d))
            got = process(Path(d))
        self.assertEqual(got["comarca_of"], {"01001": "0101", "01002": "0102", "51001": "5101"})
        self.assertEqual(set(got["comarcas"]), {"0101", "0102", "5101"})  # provinces and Spain are not comarcas
        a = got["comarcas"]["0101"]
        self.assertEqual(a["name"], "Cantábrica Alavesa")
        self.assertEqual(set(a["livestock"]), set(C.SPECIES.values()))
        self.assertEqual(a["livestock"]["bovino"], {"holdings": 2, "heads": 1000, "ugt": 800})  # "1.000" is a thousand
        self.assertEqual(a["livestock"]["equinos"], {"holdings": 1, "heads": 7, "ugt": 0})
        self.assertEqual(got["comarcas"]["5101"], {"name": "Ceuta", "livestock": None})  # every cell "..": hidden

    def test_a_comarca_of_the_municipalities_without_rows_fails(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d), more_munis={"02001": "0201 Mancha"})
            with self.assertRaisesRegex(RuntimeError, "0201"):
                process(Path(d))

    def test_too_few_comarcas_fail(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d))
            with self.assertRaisesRegex(RuntimeError, "3 comarcas"):
                process(Path(d), min_comarcas=4)

    def test_comarcas_that_do_not_add_up_to_spain_fail(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d), national_cattle_heads="1.254")  # 4 more than the comarcas, with 3 comarcas
            with self.assertRaisesRegex(RuntimeError, "bovino heads"):
                process(Path(d))
        with tempfile.TemporaryDirectory() as d:
            files(Path(d), national_cattle_heads="1.253")  # within one unit per comarca: INE's rounding
            self.assertEqual(process(Path(d))["comarcas"]["0102"]["livestock"]["bovino"]["heads"], 250)

    def test_a_comarca_partly_hidden_fails(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d))
            text = (Path(d) / "51175.csv").read_text(encoding="utf-8")
            text = text.replace(f"0102 Estribaciones del Gorbea;2 Ovinos;{C.ALL_HOLDERS};Cabezas;{C.VALUE};900",
                                f"0102 Estribaciones del Gorbea;2 Ovinos;{C.ALL_HOLDERS};Cabezas;{C.VALUE};..")
            (Path(d) / "51175.csv").write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "0102"):
                process(Path(d))

    def test_a_missing_species_fails(self):
        with tempfile.TemporaryDirectory() as d:
            files(Path(d))
            text = "\n".join(line for line in (Path(d) / "51175.csv").read_text(encoding="utf-8").splitlines()
                             if not line.startswith("0101 Cantábrica Alavesa;7 Colmenas"))
            (Path(d) / "51175.csv").write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "0101"):
                process(Path(d))


if __name__ == "__main__":
    unittest.main()
