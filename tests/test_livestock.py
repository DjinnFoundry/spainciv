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


def square(geoid: str, km2: float, x0: float = 0.0) -> dict:
    """A SIANE municipality: one square ring of `km2`, its corners in map km (the tests' projection is the identity)."""
    side = math.sqrt(km2)
    return {"geoid": geoid, "rings": [[(x0, 0.0), (x0 + side, 0.0), (x0 + side, side), (x0, side)]]}


def identity(x: float, y: float) -> tuple[float, float]:
    return x, y


def tiny_spain() -> tuple[dict, dict, list[dict]]:
    """(interim world, interim census, SIANE municipalities): Cantábrica with cattle and pigs on hexes 0-1 (173 km² of
    hexes, 400 km² of land), Gorbea with as many sheep as goats on hexes 2-3 (two municipalities of 50 km²), Ayala with
    no UGT on hex 4, Ceuta hidden on hex 5, sea on hex 6. UGT in the thousands, as real comarcas have, so the 1-decimal
    rounding stays inside check()'s tolerance."""
    world = {"grid": {"radius": 10 / math.sqrt(3), "cols": 7, "rows": 1},
             "owner": [0, 0, 0, 0, 0, 1, -1], "county": [0, 0, 1, 2, 3, 4, -1],
             "counties": ["01001", "01002", "01003", "01004", "51001"]}
    census = {"comarca_of": {"01001": "0101", "01002": "0102", "01003": "0102", "01004": "0103", "51001": "5101"},
              "comarcas": {"0101": {"name": "Cantábrica", "livestock": stock(bovino=30_000, porcino=20_000)},
                           "0102": {"name": "Gorbea", "livestock": stock(ovino=5_000, caprino=5_000)},
                           "0103": {"name": "Ayala", "livestock": stock()},
                           "5101": {"name": "Ceuta", "livestock": None}}}
    munis = [square("01001", 400), square("01002", 50, 100), square("01003", 50, 200), square("01004", 30, 300),
             square("51001", 20, 400)]
    return world, census, munis


def build_lenses(world, census, munis) -> dict:
    """The two lenses by id, each with the names and labels of its places_from file, as the browser has them."""
    with mock.patch.object(L, "load_interim", return_value=census):
        lenses, files = L.lenses(world, identity, munis)
    for lens in lenses:
        assert "names" not in lens and "labels" not in lens, "the tooltip lines go in the places_from file"
    return {lens["id"]: {**lens, **files[lens["places_from"]]} for lens in lenses}


class AreaTest(unittest.TestCase):
    def test_a_comarca_is_the_area_of_its_municipalities(self):
        _, census, munis = tiny_spain()
        got = L.comarca_km2(munis, identity, census["comarca_of"])
        self.assertEqual(set(got), {"0101", "0102", "0103", "5101"})
        for code, km2 in {"0101": 400, "0102": 100, "0103": 30, "5101": 20}.items():
            self.assertAlmostEqual(got[code], km2, places=6)

    def test_holes_are_taken_out_and_unknown_municipalities_left_out(self):
        outer = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        hole = [(2.0, 2.0), (2.0, 4.0), (4.0, 4.0), (4.0, 2.0)]  # the other way round
        munis = [{"geoid": "01001", "rings": [outer, hole]}, {"geoid": "48915", "rings": [outer]}]
        self.assertEqual(L.comarca_km2(munis, identity, {"01001": "0101"}), {"0101": 96.0})
        flipped = lambda x, y: (x, -y)  # the map's y points down: the sign flips, the area does not
        self.assertEqual(L.comarca_km2(munis, flipped, {"01001": "0101"}), {"0101": 96.0})


class PlaceTest(unittest.TestCase):
    def test_the_comarca_and_its_province(self):
        self.assertEqual(L.place("3301", "Llanes"), {"es": "Comarca agraria de Llanes (Asturias)",
                                                     "en": "Llanes agricultural comarca (Asturias)"})
        self.assertEqual(L.place("2408", "El Páramo")["es"], "Comarca agraria del Páramo (León)")
        self.assertEqual(L.place("2408", "El Páramo")["en"], "El Páramo agricultural comarca (León)")
        self.assertEqual(L.place("5101", "Ceuta"), {"es": "Comarca agraria de Ceuta", "en": "Ceuta agricultural comarca"})


class ConsistentTest(unittest.TestCase):
    def comarcas(self, n: int, rabbits: int) -> dict:
        """n comarcas with 10 breeding-rabbit holdings each but the first, which has `rabbits`."""
        def one(k):
            return {"name": f"C{k}", "livestock": {sp: {"holdings": (rabbits if k == 0 else 10) if sp == "conejas" else 0,
                                                        "heads": 0, "ugt": 0} for sp in C.SPECIES.values()}}
        return {f"{k:04d}": one(k) for k in range(n)}

    def test_a_small_species_a_few_percent_off_fails(self):
        national = {sp: {m: 0 for m in C.MEASURES.values()} for sp in C.SPECIES.values()}
        national["conejas"]["holdings"] = 3_000  # 300 comarcas of 10
        C.consistent(self.comarcas(300, 25), national, set())  # 15 over: INE's rounding
        with self.assertRaisesRegex(RuntimeError, "conejas holdings"):
            C.consistent(self.comarcas(300, -65), national, set())  # 75 short, 2.5 %: rows lost
        with self.assertRaisesRegex(RuntimeError, "conejas holdings"):
            C.consistent(self.comarcas(300, 34), national, set())  # 24 over the bound of 23


class LensTest(unittest.TestCase):
    def setUp(self):
        self.world, self.census, self.munis = tiny_spain()
        self.lenses = build_lenses(self.world, self.census, self.munis)
        self.areas = L.comarca_km2(self.munis, identity, self.census["comarca_of"])

    def test_density_is_the_comarcas_ugt_over_its_area(self):
        lens = self.lenses["livestock"]
        # Cantábrica: 50,000 UGT on 400 km², not on its two hexes (173 km², which would give 288.7).
        self.assertEqual(lens["values"], [125.0, 125.0, 100.0, 100.0, None, None, None])  # Ayala no UGT, Ceuta hidden
        self.assertEqual(lens["national"], round(60_000 / 530, 1))  # the comarcas with figures, Ayala's 30 km² too
        self.assertEqual((lens["group"], lens["format"], lens["scale"]), ("land", "float", "log"))
        self.assertTrue(lens["note"] and lens["touch_details"])

    def test_main_species_with_the_tie_order_and_null_without_ugt(self):
        lens = self.lenses["livestock_main"]
        ids = [c["id"] for c in lens["categories"]]
        self.assertEqual(ids, ["bovino", "ovino", "caprino", "porcino", "aves", "conejas"])
        self.assertEqual(lens["values"], [0, 0, 1, 1, None, None, None])  # Gorbea: 50 sheep = 50 goats, sheep first
        self.assertEqual([self.lenses[i]["places_from"] for i in L.IDS], list(L.FILES))
        self.assertTrue(lens["hide_empty"])
        self.assertEqual(lens["domain"], [0, 5])

    def test_names_in_both_languages(self):
        lens, main = self.lenses["livestock"], self.lenses["livestock_main"]
        self.assertEqual(lens["labels"], [[0], [0], [1], [1], [2], [3], None])
        self.assertEqual(len(main["names"]), len(lens["names"]))  # the same comarcas in the same order
        # The lens line already gives the density: the comarca line says which comarca and its main species.
        self.assertEqual(pick(lens["names"][0], "es"), "Comarca agraria de Cantábrica (Araba/Álava): bovino 60 %")
        self.assertEqual(pick(lens["names"][0], "en"), "Cantábrica agricultural comarca (Araba/Álava): cattle 60%")
        self.assertEqual(pick(main["names"][1], "es"), "Comarca agraria de Gorbea (Araba/Álava): ovino 50 % de las UGT")
        self.assertEqual(pick(main["names"][1], "en"), "Gorbea agricultural comarca (Araba/Álava): sheep 50% of the LU")
        # Where the null_label says why there is no value, the comarca line is just the place.
        self.assertEqual(pick(main["names"][2], "en"), "Ayala agricultural comarca (Araba/Álava)")
        self.assertEqual(pick(lens["names"][3], "es"), "Comarca agraria de Ceuta")
        self.assertEqual(pick(lens["null_label"], "es"), "Sin ganado censado (Ayala); Cifras ocultas por el INE (Ceuta)")
        self.assertEqual(pick(lens["null_label"], "en"),
                         "No livestock in the census (Ayala); Figures withheld by INE (Ceuta)")
        self.assertEqual(lens["null_label"], main["null_label"])

    def test_the_spanish_unit_spells_out_ugt(self):
        self.assertEqual(pick(self.lenses["livestock"]["unit"], "es"), "unidades ganaderas (UGT) por km²")
        self.assertIn("unidades ganaderas (UGT)", pick(self.lenses["livestock"]["note"], "es"))

    def test_a_municipality_without_comarca_is_left_out(self):
        self.census["comarca_of"].pop("01003")  # Usansolo: split off in 2022, in no comarca
        lens = build_lenses(self.world, self.census, self.munis)["livestock"]
        self.assertEqual(lens["values"][2:4], [round(10_000 / 50, 1), None])

    def test_check_passes_on_good_lenses(self):
        bad, notes = L.problems(self.lenses, self.world, self.census, self.areas)
        self.assertEqual(bad, [])
        self.assertIn("4 comarcas", notes[0])

    def test_check_fails(self):
        def broken(change) -> list[str]:
            lenses = copy.deepcopy(self.lenses)
            change(lenses)
            return L.problems(lenses, self.world, self.census, self.areas)[0]

        def gorbea(ls, v):
            ls["livestock"]["values"][2:4] = [v, v]
        cases = {
            "missing": lambda ls: ls.pop("livestock_main"),
            "group": lambda ls: ls["livestock"].update(group="people"),
            "note": lambda ls: ls["livestock_main"].pop("note"),
            "negative": lambda ls: ls["livestock"]["values"].__setitem__(0, -1.0),
            "non-number": lambda ls: ls["livestock"]["values"].__setitem__(0, "3"),
            "out of range": lambda ls: ls["livestock_main"]["values"].__setitem__(0, 6),
            "disagree": lambda ls: ls["livestock_main"]["values"].__setitem__(2, 2),
            "uneven": lambda ls: ls["livestock"]["values"].__setitem__(0, 124.0),
            "Σ density": lambda ls: gorbea(ls, 120.0),  # 2,000 UGT more than Gorbea has
            "hex area": lambda ls: gorbea(ls, round(10_000 / (2 * 86.6), 1)),  # the density of its hexes, not its land
        }
        for what, change in cases.items():
            with self.subTest(what):
                self.assertNotEqual(broken(change), [], what)

    def test_check_is_quiet_outside_spain(self):
        with mock.patch.object(L, "active", return_value=mock.Mock(id="us")):
            self.assertEqual(L.check("/nonexistent"), [])

    def test_check_reads_lenses_json(self):
        interim = {"_world": self.world, "ine_censo_agrario": self.census, "siane": {"municipalities": self.munis}}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": [pick_lens(lens) for lens in self.lenses.values()]}))
            with mock.patch.object(L, "active", return_value=mock.Mock(id="es", world_projection=lambda w: identity)), \
                    mock.patch.object(L, "load_interim", side_effect=interim.__getitem__):
                got = L.check(d)
        self.assertEqual([level for level, _ in got], ["PASS", "NOTE"])


def pick_lens(lens: dict) -> dict:
    """A lens as lenses.json holds it: every text in Spanish."""
    return json.loads(json.dumps(lens, default=lambda t: pick(t, "es")))


if __name__ == "__main__":
    unittest.main()
