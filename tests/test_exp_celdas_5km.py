"""The sorting scripts of the 5 km experiment (experiments/celdas-5km, DECISIONS A316-A317, E618-E619): checks.py
splits `check` lines into clauses and gives each a class, tests.py reads a unittest log and gives each failure a
cause. The counts in E618 rest on them, so a rule that stops matching, or a line no rule names, fails here."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "experiments" / "celdas-5km"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"celdas5km_{name}", DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECKS, TESTS = load("checks"), load("tests")

CHECK_LOG = """\
  PASS  spain_aire: aire.json
  FAIL  spain_partida_mejor: partida_mejor.json: 01: turn 1 is not whole moves; partida_mejor.json: 04: turn 1 is not whole moves
  FAIL  spain_elecciones: elecciones_cuotas/1977-06.json: a share where the election has no result, or none where it has one
  FAIL  spain_elecciones: elecciones.json: 1986-06: a turnout of 0 or less; 1996-03: a turnout of 0 or less
  FAIL  spain_playa: playa.json: 52 hexes next to the sea more than 15 km from it: 35154 (239 km)
  FAIL  spain_rci: rci.json: 143 kB gzipped, over 75 kB
  FAIL  spain_sismo: FOLDED lists 08101, which now have a hex
  WARN  spain_consejeros: skipped explorer/rosaura-2: hex.forest: 47 places tie at 100,0 %
  FAIL  spain_nuevo: nuevo.json: something no rule has heard of
"""

TEST_LOG = """\
======================================================================
FAIL: test_round_trip_and_replay (test_partida_js.CodeTest.test_round_trip_and_replay)
----------------------------------------------------------------------
Traceback (most recent call last):
AssertionError: 4 != 3

======================================================================
FAIL: test_without_the_data_nothing_is_installed (test_elecciones_js.PanelTest.test_without_the_data_nothing_is_installed)
----------------------------------------------------------------------
TypeError: Cannot read properties of undefined (reading 'findIndex')

======================================================================
ERROR: test_decode_matches_the_build (test_eclipses_js.ModelTest.test_decode_matches_the_build)
----------------------------------------------------------------------
KeyError: 'ceuta'

======================================================================
FAIL: test_something_new (test_brand_new.NewTest.test_something_new)
----------------------------------------------------------------------
AssertionError: 1 != 2

----------------------------------------------------------------------
Ran 12 tests in 3.500s

FAILED (failures=3, errors=1)
"""


class ChecksTest(unittest.TestCase):
    def test_each_clause_gets_its_class(self):
        got = [(r["level"], r["check"], r["class"]) for r in CHECKS.classify(CHECK_LOG)]
        self.assertEqual(got, [
            ("FAIL", "spain_partida_mejor", "d"), ("FAIL", "spain_partida_mejor", "d"),  # a FAIL splits per file
            ("FAIL", "spain_elecciones", "p"), ("FAIL", "spain_elecciones", "c"),
            ("FAIL", "spain_playa", "d"), ("FAIL", "spain_rci", "a"), ("FAIL", "spain_sismo", "b"),
            ("WARN", "spain_consejeros", "c"), ("FAIL", "spain_nuevo", "?"),
        ])

    def test_the_zero_turnout_cause_names_the_municipalities(self):
        row = next(r for r in CHECKS.classify(CHECK_LOG) if "turnout" in r["text"])
        self.assertIn("Enciso", row["why"])
        self.assertIn("Arce", row["why"])


class TestsTest(unittest.TestCase):
    def test_totals_and_causes(self):
        total, items = TESTS.parse(TEST_LOG)
        self.assertEqual(total, {"ran": 12, "seconds": 3.5, "result": "FAILED", "failures": 3, "errors": 1})
        self.assertEqual([(i["kind"], i["test"], i["cause"]) for i in items], [
            ("FAIL", "test_partida_js.test_round_trip_and_replay", "cell_digits"),
            ("FAIL", "test_elecciones_js.test_without_the_data_nothing_is_installed", "lazy_lens"),
            ("ERROR", "test_eclipses_js.test_decode_matches_the_build", "built_data_pin"),
            ("FAIL", "test_brand_new.test_something_new", TESTS.UNCLASSIFIED),  # no rule: never a guess
        ])
        self.assertEqual(items[2]["message"], "KeyError: 'ceuta'")

    def test_every_cause_a_rule_gives_is_described(self):
        self.assertEqual({c for _, c in TESTS.RULES} - set(TESTS.CAUSES), set())


if __name__ == "__main__":
    unittest.main()
