"""The wind, the sun and the spa waters on the Unciv map (build/spain_unciv_renovables.py, A314;
build/spain_unciv_balnearios.py, A314): where they go, the zoning rule, the resources and improvements as Unciv reads
them, their names, texts and icons, check(), and the built map."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline import countries, play
from pipeline.build import spain_unciv as SU
from pipeline.build import spain_unciv_balnearios as B
from pipeline.build import spain_unciv_renovables as R
from pipeline.build import unciv
from pipeline.build.spain_unciv_repoblar import BASE_IMPROVEMENTS
from pipeline.core.lang import pick
from tests.test_unciv import SCHEMAS, built, grid_of, schema_errors


class Fine:
    """A fine grid whose hex k sits at the centre of Unciv tile k // 2 (two hexes a tile)."""

    def __init__(self, grid):
        self.grid = grid

    def col_row(self, cell):
        return cell, 0

    def center(self, col, row):
        return self.grid.center(col // 2)


class PlaceTest(unittest.TestCase):
    def setUp(self):
        self.grid = unciv.Grid(25.0, 4, 3, (100.0, 100.0))
        self.tiles = [unciv.Tile(base="Plains") for _ in self.grid.tiles]
        self.fine = Fine(self.grid)
        n = 2 * len(self.tiles)
        wind, sun = [5.0] * n, [1700.0] * n
        wind[0:2], wind[2:4], wind[4:6] = [9.0, 9.0], [8.0, None], [7.5, 7.5]  # tiles 0, 1, 2 windy
        sun[6:8] = [2100.0, 2100.0]  # tile 3 sunny
        self.lenses = {"lenses": [{"id": "wind_speed", "values": wind}, {"id": "solar_ghi", "values": sun}]}
        # parque.json: hexes 2 and 3 (tile 1) mostly «máxima» for wind; 5 classes a hex, a row per land hex (2, 3, 4).
        self.owner = [0 if c in (2, 3, 4) else -1 for c in range(n)]
        self.parque = {"classes": [{}] * 5, "spain": {"eolica": [51.1] * 5, "solar": [33.6] * 5},
                       "counts": {"eolica": [3, 1, 0, 0, 0, 2, 0, 0, 0, 1, 0, 1, 1, 1, 1],
                                  "solar": [0] * 15}}

    def test_tile_means_and_zoning(self):
        means = R.tile_means(self.lenses["lenses"][0]["values"], self.fine, self.grid)
        self.assertEqual((means[0], means[1], means[2]), (9.0, 8.0, 7.5))  # a hex without a value does not count
        zoned = R.tile_zoned(self.parque, self.owner, "eolica", self.fine, self.grid)
        self.assertEqual(zoned, {1: 5 / 7, 2: 0.0})

    def test_the_cut_off_the_zoning_and_the_free_tiles(self):
        self.tiles[2].resource = "Wine"  # taken: the farm never takes a deposit or a designation
        self.tiles[4].base = "Coast"
        out = R.place(self.lenses, self.parque, self.owner, self.fine, self.grid, self.tiles)
        w = out["wind"]
        spain = sum(self.lenses["lenses"][0]["values"][k] or 0 for k in range(24)) / 23
        self.assertAlmostEqual(w["spain_mean"], round(spain, 2))
        self.assertEqual((w["above"], w["dropped_by_zoning"], w["tiles"]), (3, 1, 1))
        self.assertEqual([t.resource for t in self.tiles[:4]], [R.WIND, None, "Wine", R.SUN])
        self.assertEqual((out["sun"]["above"], out["sun"]["tiles"]), (1, 1))

    def test_only_on_open_land(self):
        self.tiles[0].base = "Mountain"
        R.place(self.lenses, self.parque, self.owner, self.fine, self.grid, self.tiles)
        self.assertIsNone(self.tiles[0].resource)


class RulesetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]
        cls.improvements = R.improvements(cls.summary) + B.improvements(cls.summary)

    def test_the_improvements_are_valid_for_unciv(self):
        schema = json.loads((SCHEMAS / "TileImprovements.schema.json").read_text())
        self.assertEqual(schema_errors(self.improvements, schema, SCHEMAS), [])
        for i in self.improvements:
            self.assertEqual(i["uniques"], ["Can only be built to improve a resource"])
        self.assertEqual([(i["name"], i["techRequired"]) for i in self.improvements],
                         [("Wind Farm", "Electricity"), ("Solar Farm", "Ecology"), ("Thermal Spa", "Construction")])

    def test_each_resource_names_its_improvement(self):
        names = {i["name"] for i in self.improvements}
        for name in (*R.MOD_RESOURCES, *B.MOD_RESOURCES):
            self.assertIn(unciv.MOD_RESOURCES[name]["improvement"], names)
        self.assertEqual({R.MOD_RESOURCES[r]["revealedBy"] for r in R.MOD_RESOURCES}, {"Electricity", "Ecology"})

    def test_names_have_two_words_and_replace_nothing_of_unciv(self):
        base_resources = set(unciv.RESOURCES) - set(unciv.MOD_RESOURCES)
        names = [*R.MOD_RESOURCES, *B.MOD_RESOURCES, *(i["name"] for i in self.improvements)]
        spanish = [pick(t, "es") for k in R.KINDS for t in k.names] + [pick(t, "es") for t in B.NAMES]
        for name in names + spanish:
            self.assertNotIn(name, BASE_IMPROVEMENTS | base_resources)
        for name in names:  # a one-word key would replace Unciv's own translation of that word ("Sun" has one)
            self.assertGreaterEqual(len(name.split()), 2, name)
        self.assertTrue({R.WIND, R.SUN, B.SPA_WATERS} <= SU.NOT_UNIQUE)

    def test_the_civilopedia_one_figure_a_line_and_a_source(self):
        for s in (*(self.summary["renewables"][k.key]["pedia"] for k in R.KINDS), self.summary["spas"]["pedia"]):
            *lines, source = s
            for line in lines:
                for lang in ("es", "en"):
                    self.assertLessEqual(len(re.findall(r"\d+(?:[.,]\d+)*", line[lang])), 1, line[lang])  # A128
                    self.assertIsNone(re.search(r"[«»\[\]{}]", line[lang]))
            self.assertTrue(source["es"].startswith("Fuente:"))
            self.assertTrue(any("convención del juego" in line["es"] for line in lines))

    def test_icons(self):
        for module in (R, B):
            for kind, name, spec in module.icons(self.summary):
                px = play.resource_icon(*spec) if kind == "resource" else play.improvement_icon(*spec)
                self.assertEqual(len(px), 4 * unciv.ICON_PX ** 2)
                self.assertEqual(px[3], 0)  # transparent corner
                self.assertGreater(sum(a == 255 for a in px[3::4]), 500, name)

    def test_spanish_names_and_civilopedia_in_the_translation(self):
        spanish = play.translations(self.summary, "es")
        self.assertEqual((spanish["Wind Farm"], spanish["Solar Farm"], spanish["Thermal Spa"], spanish["Spa Waters"]),
                         ("Parque eólico", "Huerto solar", "Balneario", "Aguas de balneario"))
        self.assertEqual((spanish["Wind Resource"], spanish["Solar Resource"]), ("Recurso eólico", "Recurso solar"))


class CheckTest(unittest.TestCase):
    def write(self, tmp, summary):
        for name, s in (("unciv.json", summary), ("unciv.en.json", {})):
            (Path(tmp) / name).write_text(json.dumps({"summary": s}))

    def test_renewables(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(R.check(tmp), [])
            r = {"wind": {"cutoff": 6.88, "spain_mean": 5.5, "above": 60, "dropped_by_zoning": 39, "tiles": 13},
                 "sun": {"cutoff": 1870.3, "spain_mean": 1700.3, "above": 78, "dropped_by_zoning": 15, "tiles": 16}}
            self.write(tmp, {"renewables": r})
            self.assertEqual(R.check(tmp)[0][0], "PASS")
            r["wind"]["tiles"] = 22  # more than reach the cut-off and pass the zoning
            self.write(tmp, {"renewables": r})
            self.assertEqual(R.check(tmp)[0][0], "FAIL")

    def test_spas(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(B.check(tmp), [])
            s = {"spas": 76, "placed": 40, "joined": 25, "unplaced": 11, "boe": "BOE-A-2026-23163"}
            self.write(tmp, {"spas": s})
            self.assertEqual(B.check(tmp)[0][0], "PASS")
            s["joined"] = 24
            self.write(tmp, {"spas": s})
            self.assertEqual(B.check(tmp)[0][0], "FAIL")


class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.summary = cls.doc["summary"]
        cls.tiles = unciv.tiles_from_map(cls.doc["map"])

    def test_the_wind_and_the_sun(self):
        r = self.summary["renewables"]
        self.assertEqual((r["wind"]["spain_mean"], r["sun"]["spain_mean"]), (5.5, 1700.2))
        self.assertEqual((r["wind"]["above"], r["wind"]["dropped_by_zoning"], r["wind"]["tiles"]), (60, 39, 13))
        self.assertEqual((r["sun"]["above"], r["sun"]["dropped_by_zoning"], r["sun"]["tiles"]), (78, 15, 16))
        for k in R.KINDS:
            on = [t for t in self.tiles if t.resource == k.resource]
            self.assertEqual(len(on), r[k.key]["tiles"])
            self.assertTrue(all(t.terrains() & set(R.TERRAINS) for t in on))
            self.assertEqual(self.summary["resources"][k.resource], len(on))

    def test_the_spas(self):
        s = self.summary["spas"]
        self.assertEqual((s["spas"], s["placed"] + s["joined"] + s["unplaced"]), (76, 76))
        on = [t for t in self.tiles if t.resource == B.SPA_WATERS]
        self.assertEqual(len(on), s["placed"])
        self.assertFalse(any(t.base in ("Mountain", "Snow") for t in on))

    def test_the_bare_map_has_none(self):
        bare = unciv.without_mod(self.doc["map"], self.doc["bare"])
        mod = {*R.MOD_RESOURCES, *B.MOD_RESOURCES}
        self.assertFalse(any(t.get("resource") in mod for t in bare["tileList"]))

    def test_the_nation_bonuses_did_not_move(self):
        got = {n["name"]: n["resource"] for n in self.summary["nations"] if not n["city_state"]}
        self.assertEqual(got["Aragón"], "Coal")  # placed last and in NOT_UNIQUE: no community's unique changes
        self.assertFalse(set(got.values()) & {R.WIND, R.SUN, B.SPA_WATERS})

    def test_the_page_says_what_is_data_and_what_is_convention(self):
        es = countries.COUNTRIES["es"]
        for lang, heads in (("es", ("Viento y sol", "Balnearios")), ("en", ("Wind and sun", "Spas"))):
            page = play.page_html(es, self.summary, lang)
            for h in heads:
                self.assertIn(f"<h2>{h}</h2>", page)
            self.assertNotIn("$", page)
        readme = play.readme(es, self.summary)
        self.assertIn("no son todos los de España", readme)
        self.assertIn("which is guidance only", readme)


if __name__ == "__main__":
    unittest.main()
