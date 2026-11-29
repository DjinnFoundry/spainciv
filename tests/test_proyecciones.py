"""INE's population projections: reading and checking the six tables (pipeline/sources/es/ine_proyecciones.py), the
file the builder writes (pipeline/build/spain_proyecciones.py) and its check.

The fixture (tests/fixtures/ine_proyecciones) holds real rows of the 2026-2076 edition cut down to three provinces
(Guadalajara, Soria, Zamora) and the years 2026-2027 (2026-2028 for Spain), with the ageing and flow rows as INE
publishes them. Its "Spain" is those three provinces: the Total Nacional rows of table 36725, table 36642 and the
central scenario are their sums, and the other scenarios INE's scaled to that size, so the tables add up as INE's do.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_proyecciones as B
from pipeline.core.paths import ROOT
from pipeline.sources.es import ine_proyecciones as P
from pipeline.sources.es.ine import number

FIXTURE = ROOT / "tests" / "fixtures" / "ine_proyecciones"
PROVS = frozenset({"19", "42", "49"})


class Fixture:
    """The fixture copied to a temporary raw directory, which a test may edit, and the source reading it."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for f in FIXTURE.glob("*.csv"):
            shutil.copy(f, self.dir / f.name)
        self.patches = [mock.patch.object(P.IneProyecciones, "raw_dir", new_callable=mock.PropertyMock, return_value=self.dir),
                        mock.patch.object(P.IneProyecciones, "PROVINCES", PROVS),
                        mock.patch.object(P.IneProyecciones, "EDITION", (2026, 2028)),
                        mock.patch.object(P.IneProyecciones, "PROVINCIAL_UNTIL", 2027)]
        for p in self.patches:
            p.start()
        return self

    def edit(self, table: int, old: str, new: str):
        path = self.dir / f"{table}.csv"
        text = path.read_text(encoding="utf-8-sig")
        assert old in text, old
        path.write_text("﻿" + text.replace(old, new, 1), encoding="utf-8")

    def process(self):
        return P.IneProyecciones().process()

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class SourceTest(unittest.TestCase):
    def test_decimal_commas_and_thousands(self):
        self.assertEqual(number("92.143,834407"), 92143.834407)
        self.assertEqual(number("27,314883"), 27.314883)
        self.assertEqual(number("49.590.099"), 49590099)

    def test_process(self):
        with Fixture() as f:
            out = f.process()
        self.assertEqual(out["years"], [2026, 2027])
        self.assertEqual(out["edition"], [2026, 2028])
        self.assertEqual(out["published"], "2026-06-17")
        self.assertEqual(sorted(out["provinces"]), ["19", "42", "49"])
        zamora = out["provinces"]["49"]
        self.assertEqual(zamora["total"][0], 165448)  # the base: whole people
        self.assertEqual(zamora["total"][0], zamora["spain_born"][0] + zamora["abroad"][0])
        self.assertAlmostEqual(zamora["old65"][0], 0.33, places=2)  # INE's per cent, as a share
        self.assertTrue(all(0 < v < 1 for p in out["provinces"].values() for v in p["old65"]))
        self.assertAlmostEqual(out["nation"]["total"][1], sum(p["total"][1] for p in out["provinces"].values()), places=4)
        nat = out["national"]
        self.assertEqual(nat["years"], [2026, 2027, 2028])
        self.assertEqual(list(nat["scenarios"]), list(P.SCENARIOS.values()))
        self.assertEqual(nat["scenarios"]["central"][:2], out["nation"]["total"])
        self.assertEqual(len(nat["immigration"]), 2)  # flows run to the edition's last year but one
        self.assertAlmostEqual(nat["immigration"][0], 1349419.010321)  # both sexes, all ages
        self.assertAlmostEqual(nat["emigration"][0], 734043.000042)
        self.assertIn("2026-2028", out["vintage"])

    def assertFails(self, message: str, *edits):
        with Fixture() as f:
            for table, old, new in edits:
                f.edit(table, old, new)
            with self.assertRaisesRegex(RuntimeError, message):
                f.process()

    def test_birthplaces_must_add_up(self):
        self.assertFails("Total .* ≠ España .* \\+ Extranjero", (36725, "42 Soria;España;2027;", "42 Soria;España;2027;1"))

    def test_provinces_must_add_up_to_spain(self):
        self.assertFails(r"the provinces add up to", (36725, "Total Nacional;Total;2026;547.804", "Total Nacional;Total;2026;547.904"),
                         (36725, "Total Nacional;España;2026;448.627", "Total Nacional;España;2026;448.727"))

    def test_an_unknown_scenario_fails(self):
        self.assertFails("unknown scenario 'Mortalidad baja'", (36652, "Fecundidad alta;", "Mortalidad baja;"))

    def test_a_missing_province_fails(self):
        with Fixture() as f:
            text = (f.dir / "36725.csv").read_text(encoding="utf-8-sig")
            (f.dir / "36725.csv").write_text("".join(l for l in text.splitlines(True) if not l.startswith("42 Soria")),
                                             encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, r"provinces missing \['42'\]"):
                f.process()

    def test_an_unknown_province_fails(self):
        with Fixture() as f, mock.patch.object(P.IneProyecciones, "PROVINCES", frozenset({"19", "42"})):
            with self.assertRaisesRegex(RuntimeError, r"unknown \['49'\]"):
                f.process()

    def test_another_edition_fails(self):
        # The next edition starts in 2028: until EDITION is updated, process stops (DECISIONS F75).
        with Fixture() as f, mock.patch.object(P.IneProyecciones, "EDITION", (2028, 2078)):
            with self.assertRaisesRegex(RuntimeError, "a new edition"):
                f.process()

    def test_the_central_scenario_must_be_the_national_table(self):
        self.assertFails("the central scenario is not", (36652, "Central;Total;Todas las edades;2028;558.451,101406",
                                                         "Central;Total;Todas las edades;2028;558.461,101406"))

    def test_the_base_must_be_whole_people(self):
        self.assertFails("base is not whole people",
                         (36725, "Total Nacional;Total;2026;547.804", "Total Nacional;Total;2026;547.804,5"),
                         (36725, "Total Nacional;España;2026;448.627", "Total Nacional;España;2026;448.627,5"),
                         (36725, "19 Guadalajara;Total;2026;291.550", "19 Guadalajara;Total;2026;291.550,5"),
                         (36725, "19 Guadalajara;España;2026;224.702", "19 Guadalajara;España;2026;224.702,5"))

    def test_every_table_is_fetched(self):
        src = P.IneProyecciones()
        with mock.patch.object(P.IneProyecciones, "download") as dl:
            src.fetch()
        self.assertEqual([c.args[0] for c in dl.call_args_list],
                         [f"https://www.ine.es/jaxiT3/files/t/csv_bdsc/{t}.csv" for t in (36725, 36752, 36642, 36652, 36649, 36651)])


def fixture_doc(states=("49", "19", "42")) -> dict:
    with Fixture() as f:
        src = f.process()
    return B.document(src, "INE Proyecciones de Población 2026-2076 (17 June 2026)", list(states), 2025)


class BuildTest(unittest.TestCase):
    def test_provinces_in_the_maps_order_rounded(self):
        doc = fixture_doc()
        self.assertEqual([p["fips"] for p in doc["provinces"]], ["49", "19", "42"])
        for p in doc["provinces"] + [doc["nation"]]:
            self.assertTrue(all(isinstance(v, int) for k in B.PEOPLE for v in p[k]))
            self.assertTrue(all(round(v, 4) == v for v in p["old65"]))
        self.assertEqual(doc["provinces"][0]["total"][0], 165448)
        for k in B.PEOPLE:
            for i in range(2):
                self.assertLessEqual(abs(sum(p[k][i] for p in doc["provinces"]) - doc["nation"][k][i]), 3)
        self.assertEqual([s["id"] for s in doc["national"]["scenarios"]], list(P.SCENARIOS.values()))
        self.assertEqual(doc["vintage"], {"es": "INE Proyecciones de Población 2026-2076 (17 de junio de 2026)",
                                          "en": "INE Proyecciones de Población 2026-2076 (17 June 2026)"})
        self.assertIn("1 de enero de 2025 del que salen la población y la densidad del mapa", doc["base_note"]["es"])
        self.assertIn("1 January 2026", doc["base_note"]["en"])

    def test_the_builder_serves_only_spain(self):
        from pipeline.build import BUILDERS, builders_for

        self.assertIn("spain_proyecciones", builders_for("es"))
        self.assertNotIn("spain_proyecciones", BUILDERS)


class CheckTest(unittest.TestCase):
    def write(self, d: Path, doc: dict, padron: dict | None = None):
        from pipeline.core.lang import pick_all

        (d / "proyecciones.json").write_text(json.dumps(pick_all(doc, "es")))
        if padron:
            (d / "states.json").write_text(json.dumps([{"fips": k, "population": v} for k, v in padron.items()]))

    def levels(self, out):
        return [level for level, _ in out]

    def test_pass_with_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), fixture_doc(), {"49": 166000, "19": 290000, "42": 91000})
            out = B.check(d)
        self.assertEqual(self.levels(out), ["NOTE", "PASS"])
        self.assertIn("2 provinces grow and 1 shrink by 2027", out[0][1])

    def test_nothing_without_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(B.check(d), [])

    def test_broken_lengths_fail(self):
        doc = fixture_doc()
        doc["provinces"][1]["old65"].pop()
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), doc)
            out = B.check(d)
        self.assertEqual(self.levels(out), ["FAIL"])
        self.assertIn("19: a series is not 2 years long", out[0][1])

    def test_a_share_outside_zero_one_fails(self):
        doc = fixture_doc()
        doc["nation"]["old65"][0] = 21.05  # a per cent left as it is
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), doc)
            self.assertEqual(self.levels(B.check(d)), ["FAIL"])

    def test_provinces_off_spain_fail(self):
        doc = fixture_doc()
        doc["nation"]["total"][1] += 10
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), doc)
            out = B.check(d)
        self.assertEqual(self.levels(out), ["FAIL"])
        self.assertIn("total 2027", out[0][1])

    def test_a_base_far_from_the_padron_warns(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), fixture_doc(), {"49": 166000, "19": 290000, "42": 120000})  # Soria has 90,806
            out = B.check(d)
        self.assertEqual(self.levels(out), ["WARN", "NOTE", "PASS"])
        self.assertIn("42 (90,806 vs 120,000)", out[0][1])


class SpainDataTest(unittest.TestCase):
    """The published file (sites/es/data/proyecciones.json), against the map's provinces."""

    @classmethod
    def setUpClass(cls):
        data = ROOT / "sites" / "es" / "data"
        cls.doc = json.loads((data / "proyecciones.json").read_text())
        cls.states = json.loads((data / "world.json").read_text())["states"]

    def test_one_row_per_province_in_the_maps_order(self):
        self.assertEqual([p["fips"] for p in self.doc["provinces"]], [s["fips"] for s in self.states])
        self.assertEqual(self.doc["years"], list(range(P.EDITION[0], P.PROVINCIAL_UNTIL + 1)))
        self.assertEqual(self.doc["national"]["years"], list(range(P.EDITION[0], P.EDITION[1] + 1)))

    def test_check_passes(self):
        self.assertNotIn("FAIL", [level for level, _ in B.check(ROOT / "sites" / "es" / "data")])


if __name__ == "__main__":
    unittest.main()
