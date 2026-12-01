"""The chained events of the Unciv mod and their data: MITECO's planting tables (pipeline/sources/es/repoblaciones.py),
the promotions of the fiestas lists (pipeline/sources/es/fiestas.py), the event helpers (pipeline/build/unciv_events.py),
the fire's aftermath (pipeline/build/spain_unciv_fire.py), the fiestas ladder (pipeline/build/spain_unciv_fiestas.py)
and what the mod, the page and the README make of them (pipeline/play.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_unciv_fire as fire
from pipeline.build import unciv, unciv_events as ev
from pipeline.sources.es import fiestas as fiestas_source
from pipeline.sources.es import repoblaciones as R
from tests.test_calidad_aire import xlsx

HEAD = ["Comunidad Autónoma", "Protectoras (ha)", "Productoras (ha)", "Total (ha)",
        "Forestación de tierrras agrícolas (ha)", "Superficie total repoblada por CC.AA. (ha)",
        "Superficie de reposición de marras (ha)"]
HEAD_2005 = ["Comunidades Autónomas", "Protectoras (ha)", "Productoras (ha)", "Total (ha)",
             "Superficie de reposición de marras (ha)", "Política Agraria Común (PAC) (ha)",
             "Superficie total repoblada por CC.AA. (ha)"]


def sheet(title, head, rows, total, notes=()):
    return [[title], [None], head, *rows, [None], ["TOTAL", *total], *([n] for n in notes)]


def book(path: Path, sheets: dict) -> dict:
    path.write_bytes(xlsx(sheets))
    from pipeline.core.xlsx import sheets as read
    return read(path)


# The fire season's choices as main built them before the chains (fixture of FireSeasonTest.summary in test_unciv.py):
# the chains may only add hidden Set lines after them.
FIRE_GOLDEN = [
    ["Gain [-60] [Gold] <(modified by game speed)>",
     "Only available <when above [60] [Gold]> <before the [Medieval era]> <(modified by game speed)>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-150] [Gold] <(modified by game speed)>",
     "Only available <when above [150] [Gold]> <starting from the [Medieval era]> <before the [Industrial era]> "
     "<(modified by game speed)>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-400] [Gold] <(modified by game speed)>",
     "Only available <when above [400] [Gold]> <starting from the [Industrial era]> <(modified by game speed)>",
     "[+100]% weight to this choice for AI decisions"],
    ["[-25]% [Production] [in all cities] <for [5] turns>"],
]


def fire_summary() -> dict:
    return {"classes": [{"class": "Mountain", "tiles": 60, "weight": 230}, {"class": "Hill", "tiles": 190, "weight": 200},
                        {"class": "Land", "tiles": 700, "weight": 67}],
            "texts": {k: t.format(n=311, ha=500, seasons=10, per=30, times=3, k=fire.CHECK_TURNS)
                      for k, t in fire.TEXTS.items()}}


class EventHelpersTest(unittest.TestCase):
    def test_weights_reproduce_the_probabilities(self):
        p = {"natural": 0.878, "timber": 0.075, "protective": 0.047}
        w = ev.weights_for(p)
        self.assertEqual(w, {"natural": 1768, "timber": 60, "protective": 0})
        for k, q in ev.ai_probabilities(w).items():
            self.assertAlmostEqual(q, p[k], delta=0.002)

    def test_chance_bands_generalise_the_fire_bands(self):
        self.assertEqual(ev.chance_bands(lambda x: min(x // 2, 3), range(10)), [(1, 2, 3), (2, 4, 5), (3, 6, None)])
        self.assertEqual(fire.bands(), ev.chance_bands(fire.chance, range(fire.UNIT + 1)))
        self.assertEqual(ev.band_condition("Cities", 2, 3), "<when number of [Cities] is between [2] and [3]>")
        self.assertEqual(ev.band_condition("Cities", 6, None), "<when number of [Cities] is more than [5]>")

    def test_costs_by_era_needs_every_era_once(self):
        self.assertEqual(ev.costs_by_era(fire.COSTS)["Information era"], 400)
        with self.assertRaisesRegex(ValueError, "without a cost"):
            ev.costs_by_era(fire.COSTS[:2])
        with self.assertRaisesRegex(ValueError, "two costs"):
            ev.costs_by_era((*fire.COSTS, (None, "Classical era", 1)))

    def test_the_fire_choices_keep_mains_lines(self):
        (event,) = fire.events_json(fire_summary())
        for choice, golden in zip(event["choices"], FIRE_GOLDEN, strict=True):
            self.assertEqual(choice["uniques"][:len(golden)], golden)
            self.assertTrue(all(ev.HIDDEN in u and u.startswith("Set [") for u in choice["uniques"][len(golden):]))

    def test_hidden_stockpile_and_lines(self):
        r = ev.hidden_stockpile("X due")
        self.assertEqual((r["name"], r["terrainsCanBeFoundOn"], set(r["uniques"])), ("X due", [], set(ev.STOCKPILE_UNIQUES)))
        self.assertEqual(ev.due_in("X due", 3), "Set [X due] to [[turns] + 3] <hidden from users>")
        self.assertEqual(ev.due_trigger("E", "X due"),
                         "Triggers a [E] event <upon turn start> <for [Major] Civilizations> "
                         "<when number of [X due] is more than [0]> <when number of [turns] is more than [[X due] - 1]> "
                         "<hidden from users>")


class RepoblacionesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def read(self, sheets: dict) -> dict:
        return R.years(book(self.tmp / "t.xlsx", sheets))

    def test_columns_by_header_text_and_no_figure_as_none(self):
        rows = [["Andalucía", "…", "…", "0", "…", "…", "…"], ["Galicia", "10", "90.5", "100.5", None, "100.5", "s.d."],
                ["Aragón", None, None, None, None, None, None]]
        out = self.read({"INFORMACIÓN": [["notes"]],
                         "2019": sheet("2019", HEAD, rows, ["10", "90.5", "100.5", None, "100.5", None])})
        self.assertEqual(list(out), ["2019"])
        y = out["2019"]
        self.assertEqual((y["protective_ha"], y["productive_ha"], y["farmland_ha"], y["total_ha"], y["replacement_ha"]),
                         (10.0, 90.5, None, 100.5, None))
        self.assertEqual(y["unreported"], ["Andalucía", "Aragón"])  # their total is "…" or empty; never filled in
        self.assertEqual(R.value("…"), None)
        self.assertEqual(R.value("s.d."), None)

    def test_2005_layout_has_no_farmland_column(self):
        rows = [["Galicia", "5", "5", "10", "2", "3", "13"]]
        y = self.read({"2005": sheet("2005", HEAD_2005, rows, ["5", "5", "10", "2", "3", "13"])})["2005"]
        self.assertEqual((y["total_ha"], y["replacement_ha"], y["farmland_ha"]), (13.0, 2.0, None))

    def test_sheets_are_read_by_name_not_order(self):
        rows = lambda v: [["Galicia", v, None, v, None, v, None]]
        out = self.read({"2017": sheet("2017", HEAD, rows("7"), ["7", None, "7", None, "7", None]),
                         "2016": sheet("2016", HEAD, rows("6"), ["6", None, "6", None, "6", None])})
        self.assertEqual(list(out), ["2016", "2017"])
        self.assertEqual((out["2016"]["total_ha"], out["2017"]["total_ha"]), (6.0, 7.0))

    def test_a_total_that_does_not_add_up_fails_unless_explained(self):
        rows = [["Galicia", "10", None, "10", None, "10", None], ["Aragón", "5", None, "5", None, "5", None]]
        bad = {"2019": sheet("2019", HEAD, rows, ["12", None, "12", None, "12", None])}
        with self.assertRaisesRegex(RuntimeError, "minus TOTAL"):
            self.read(bad)
        within = {"2019": sheet("2019", HEAD, rows, ["15.5", None, "15.5", None, "15.5", None])}
        self.assertEqual(self.read(within)["2019"]["total_ha"], 15.5)  # 1 ha of rounding is fine
        with mock.patch.dict(R.EXPLAINED, {"2019": "a note"}):
            y = self.read(bad)["2019"]
            self.assertEqual(y["rows_minus_total"], {"protective_ha": 3.0, "total_ha": 3.0})
            with self.assertRaisesRegex(RuntimeError, "adds up"):  # a stale explanation fails too
                self.read(within)

    def test_notes_and_missing_rows(self):
        rows = [["Galicia", "10", None, "10", None, "10", None]]
        y = self.read({"2018": sheet("2018", HEAD, rows, ["10", None, "10", None, "10", None], ["Nota: estimación"])})
        self.assertEqual(y["2018"]["notes"], ["Nota: estimación"])
        with self.assertRaisesRegex(RuntimeError, "no TOTAL"):
            self.read({"2018": [HEAD, *rows]})
        with self.assertRaisesRegex(RuntimeError, "no header"):
            self.read({"2018": [["x"], *rows]})


class FiestaPromotionsTest(unittest.TestCase):
    def test_only_pairs_with_two_different_years(self):
        row = lambda cat, name, same="": {"category": cat, "name": name, "municipalities": "", "same_as": same}
        table = [row("internacional", "Semana Santa de A (2026)"), row("nacional", "Semana Santa de A (2001)", "Semana Santa de A (2026)"),
                 row("internacional", "La Magdalena (2010)"), row("nacional", "La Magdalena de C (2010)", "La Magdalena (2010)"),
                 row("internacional", "B, Alicante (1984)"), row("nacional", "Fiesta de", "B, Alicante (1984)"),
                 row("nacional", "Otra (1990)")]
        self.assertEqual(fiestas_source.promotions(table),
                         [{"name": "Semana Santa de A", "national_year": 2001, "international_year": 2026}])


if __name__ == "__main__":
    unittest.main()
