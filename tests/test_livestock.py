"""The livestock of the Censo Agrario 2020 (pipeline/sources/es/censo_agrario.py): every species of table 51175 by
agricultural comarca, the hidden comarcas and the national cross-check."""

from __future__ import annotations

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_livestock as L
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import pick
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


def stock(**ugt) -> dict:
    """A comarca's `livestock` with these UGT (heads ten times as many; beehives and equines with heads, no UGT)."""
    return {sp: {"holdings": 1, "heads": 10 * ugt.get(sp, 0) or 5, "ugt": ugt.get(sp, 0)} for sp in C.SPECIES.values()}


def tiny_spain() -> tuple[dict, dict]:
    """(interim world, interim census): Cantábrica with cattle and pigs on hexes 0-1, Gorbea with as many sheep as
    goats on hexes 2-3 (two municipalities), Ayala with no UGT on hex 4, Ceuta hidden on hex 5, sea on hex 6. UGT in
    the thousands, as real comarcas have, so the 1-decimal rounding stays inside check()'s tolerance."""
    world = {"grid": {"radius": 10 / math.sqrt(3), "cols": 7, "rows": 1},
             "owner": [0, 0, 0, 0, 0, 1, -1], "county": [0, 0, 1, 2, 3, 4, -1],
             "counties": ["01001", "01002", "01003", "01004", "51001"]}
    census = {"comarca_of": {"01001": "0101", "01002": "0102", "01003": "0102", "01004": "0103", "51001": "5101"},
              "comarcas": {"0101": {"name": "Cantábrica", "livestock": stock(bovino=30_000, porcino=20_000)},
                           "0102": {"name": "Gorbea", "livestock": stock(ovino=5_000, caprino=5_000)},
                           "0103": {"name": "Ayala", "livestock": stock()},
                           "5101": {"name": "Ceuta", "livestock": None}}}
    return world, census


def build_lenses(world, census) -> dict:
    with mock.patch.object(L, "load_interim", return_value=census):
        return {lens["id"]: lens for lens in L.lenses(world, HexGrid(**world["grid"]))}


class LensTest(unittest.TestCase):
    def setUp(self):
        self.world, self.census = tiny_spain()
        self.lenses = build_lenses(self.world, self.census)
        self.area = 1.5 * math.sqrt(3) * self.world["grid"]["radius"] ** 2  # 86.6 km²

    def test_density_is_the_comarcas_ugt_over_its_hexes(self):
        lens = self.lenses["livestock"]
        a, b = round(50_000 / (2 * self.area), 1), round(10_000 / (2 * self.area), 1)
        self.assertEqual(lens["values"], [a, a, b, b, 0.0, None, None])  # Ceuta hidden, the sea not land
        self.assertEqual(lens["national"], round(60_000 / (5 * self.area), 1))  # Ceuta's hex counts for nothing
        self.assertEqual((lens["group"], lens["format"], lens["scale"]), ("land", "float", "log"))
        self.assertTrue(lens["note"] and lens["touch_details"])

    def test_main_species_with_the_tie_order_and_null_without_ugt(self):
        lens = self.lenses["livestock_main"]
        ids = [c["id"] for c in lens["categories"]]
        self.assertEqual(ids, ["bovino", "ovino", "caprino", "porcino", "aves", "conejas"])
        self.assertEqual(lens["values"], [0, 0, 1, 1, None, None, None])  # Gorbea: 50 sheep = 50 goats, sheep first
        self.assertEqual(lens["labels_from"], "livestock")
        self.assertTrue(lens["hide_empty"])
        self.assertEqual(lens["domain"], [0, 5])

    def test_names_in_both_languages(self):
        lens, main = self.lenses["livestock"], self.lenses["livestock_main"]
        self.assertEqual(lens["labels"], [[0], [0], [1], [1], [2], [3], None])
        self.assertEqual(len(main["names"]), len(lens["names"]))  # the same comarcas in the same order
        v = round(50_000 / (2 * self.area), 1)
        self.assertEqual(pick(lens["names"][0], "es"), f"Cantábrica (Araba/Álava): {str(v).replace('.', ',')} UGT/km²; bovino 60 %")
        self.assertEqual(v, 288.7)
        self.assertEqual(pick(lens["names"][0], "en"), f"Cantábrica (Araba/Álava): {v} LU/km²; cattle 60%")
        self.assertEqual(pick(main["names"][1], "es"), "Gorbea (Araba/Álava): ovino 50 % de las UGT")
        self.assertEqual(pick(main["names"][1], "en"), "Gorbea (Araba/Álava): sheep 50% of the LU")
        self.assertEqual(pick(main["names"][2], "en"), "Ayala (Araba/Álava): no livestock in the census")
        self.assertEqual(pick(lens["names"][3], "es"), "Ceuta (Ceuta): cifras ocultas por el INE")
        self.assertEqual(pick(lens["null_label"], "es"), "Sin ganado censado; Cifras ocultas por el INE (Ceuta)")
        self.assertEqual(pick(lens["null_label"], "en"), "No livestock in the census; Figures withheld by INE (Ceuta)")

    def test_a_municipality_without_comarca_is_left_out(self):
        self.census["comarca_of"].pop("01003")  # Usansolo: split off in 2022, in no comarca
        lens = build_lenses(self.world, self.census)["livestock"]
        self.assertEqual(lens["values"][2:4], [round(10_000 / self.area, 1), None])

    def test_check_passes_on_good_lenses(self):
        bad, notes = L.problems(self.lenses, self.world, self.census)
        self.assertEqual(bad, [])
        self.assertIn("4 comarcas", notes[0])

    def test_check_fails(self):
        def broken(change) -> list[str]:
            lenses = copy.deepcopy(self.lenses)
            change(lenses)
            return L.problems(lenses, self.world, self.census)[0]
        cases = {
            "missing": lambda ls: ls.pop("livestock_main"),
            "group": lambda ls: ls["livestock"].update(group="people"),
            "note": lambda ls: ls["livestock_main"].pop("note"),
            "negative": lambda ls: ls["livestock"]["values"].__setitem__(0, -1.0),
            "non-number": lambda ls: ls["livestock"]["values"].__setitem__(0, "3"),
            "out of range": lambda ls: ls["livestock_main"]["values"].__setitem__(0, 6),
            "disagree": lambda ls: ls["livestock_main"]["values"].__setitem__(2, 2),
            "Σ density": lambda ls: ls["livestock"]["values"].__setitem__(4, 1.0),  # 87 UGT where Ayala has none
        }
        for what, change in cases.items():
            with self.subTest(what):
                self.assertNotEqual(broken(change), [], what)

    def test_check_is_quiet_outside_spain(self):
        with mock.patch.object(L, "active", return_value=mock.Mock(id="us")):
            self.assertEqual(L.check("/nonexistent"), [])

    def test_check_reads_lenses_json(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": [pick_lens(lens) for lens in self.lenses.values()]}))
            with mock.patch.object(L, "active", return_value=mock.Mock(id="es")), \
                    mock.patch.object(L, "load_interim", side_effect=lambda name: {"_world": self.world,
                                                                                    "ine_censo_agrario": self.census}[name]):
                got = L.check(d)
        self.assertEqual([level for level, _ in got], ["PASS", "NOTE"])


def pick_lens(lens: dict) -> dict:
    """A lens as lenses.json holds it: every text in Spanish."""
    return json.loads(json.dumps(lens, default=lambda t: pick(t, "es")))


if __name__ == "__main__":
    unittest.main()
