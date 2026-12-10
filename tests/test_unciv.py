"""The Unciv export: the hex geometry and file format (pipeline/build/unciv.py), Spain's map (pipeline/build/spain_unciv.py,
sites/es/data/unciv.json) and its mod, downloads and page (pipeline/play.py)."""

import base64
import functools
import gzip
import io
import json
import math
import re
import tempfile
import unittest
import zipfile
from collections import Counter
from html import escape
from pathlib import Path
from unittest import mock

from pipeline import countries, play, site
from pipeline.core.lang import Text, pick
from pipeline.build import spain_flags, spain_unciv, unciv, unciv_events
from pipeline.build import spain_unciv_canadas as canadas
from pipeline.build import spain_unciv_calzadas as calzadas
from pipeline.build import spain_unciv_caza as caza
from pipeline.build import spain_unciv_fire as fire
from pipeline.build import spain_unciv_silos as silos
from pipeline.build import spain_unciv_wonders as wonders
from pipeline.build import spain_unciv_almazara as almazara
from pipeline.build import spain_unciv_escuela_infantil as nursery
from pipeline.build import spain_unciv_repoblar as repoblar
from pipeline.build import spain_unciv_renovables as renovables
from pipeline.build import spain_unciv_balnearios as balnearios
from pipeline.build import spain_unciv_sismo as sismo
from pipeline.build.game_copy import popup_problems
from pipeline.core.paths import ROOT
from pipeline.build.world import COAST, LAKE, LAND, OCEAN
from pipeline.core.hexgrid import HexGrid
from pipeline.sources.es import censo_agrario
from tests.test_unciv_chains import fire_summary

ES = countries.COUNTRIES["es"]
ES_INTERIM = ES.interim_dir  # data/interim/es: not in git, so CI has none


def has_interim(*names: str) -> bool:
    return all((ES_INTERIM / f"{n}.json").exists() for n in names)


def property_lines(en: str, es: str) -> list[str]:
    """The lines of Spanish.properties for one text: one, or one per run of words when Unciv would rewrite a number."""
    return [f"{a}{unciv.PROPERTIES_SEP}{b}" for a, b in unciv.translation_pieces(en, es)]


def page_text(data: bytes) -> str:
    """A built page read with its no-break spaces before % as plain spaces (play.NBSP_PCT)."""
    return data.decode("utf-8").replace(play.NBSP_PCT, " %")


def built() -> dict:
    """unciv.json as built, its texts in Spanish and English."""
    return play.load(ES)


@functools.cache
def built_mod() -> zipfile.ZipFile:
    """The Spanish mod zip as play builds it, once per test process: it takes seconds (icons, flags and preview in PNG)."""
    return zipfile.ZipFile(io.BytesIO(play.files(ES)[play.MOD_ZIP]()))


def grid_of(summary: dict) -> unciv.Grid:
    g = summary["grid"]
    return unciv.Grid(g["spacing"], g["width"], g["height"], tuple(g["centre"]))


class HexGeometryTest(unittest.TestCase):
    """Unciv's hex coordinates (core/src/com/unciv/logic/map/HexMath.kt, TileMap.kt) and the tiles laid over the map."""

    def setUp(self):
        self.grid = unciv.Grid(25.0, 6, 5, (100.0, 100.0))

    def test_column_row_to_hex_coordinates(self):
        # getTileCoordsFromColumnRow, and the neighbours of the origin in TileMap's diagram.
        self.assertEqual(unciv.hex_coord(0, 0), (0, 0))
        self.assertEqual(unciv.hex_coord(0, 1), (1, 1))  # above
        self.assertEqual(unciv.hex_coord(1, 0), (0, 1))  # up right: odd columns sit half a row higher
        self.assertEqual(unciv.hex_coord(-1, 0), (1, 0))  # up left
        self.assertEqual(unciv.hex_coord(1, -1), (-1, 0))  # down right
        self.assertEqual(unciv.hex_coord(-1, -1), (0, -1))  # down left

    def test_tiles_in_the_rectangular_constructor_order(self):
        # Even widths run -w/2 … w/2 - 1, columns outside and rows inside (TileMap(width, height)).
        self.assertEqual(len(self.grid.tiles), 30)
        self.assertEqual(self.grid.tiles[0], (-3, -2))
        self.assertEqual(self.grid.tiles[-1], (2, 2))
        self.assertEqual(len(set(self.grid.positions)), 30)
        # Odd sizes are centred: w=5 → -2..2, h=5 → -2..2.
        odd = unciv.Grid(25.0, 5, 5, (0, 0)).tiles
        self.assertEqual((odd[0], odd[-1]), ((-2, -2), (2, 2)))

    def test_neighbours_sit_where_their_clock_says(self):
        g = self.grid
        i = g.tiles.index((0, 0))
        x, y = g.center(i)
        for clock, j in g.neighbours(i).items():
            nx, ny = g.center(j)
            self.assertAlmostEqual(math.dist((x, y), (nx, ny)), g.spacing)
            angle = math.degrees(math.atan2(y - ny, nx - x)) % 360  # map y runs down
            self.assertAlmostEqual(angle, (90 - 30 * clock) % 360, places=6)
        self.assertEqual(len(g.neighbours(i)), 6)

    def test_locate_finds_each_centre_and_nothing_off_the_map(self):
        g = self.grid
        for i in range(len(g.tiles)):
            self.assertEqual(g.locate(*g.center(i)), i)
        self.assertEqual(g.locate(-500, -500), -1)

    def test_neighbouring_tiles_share_the_corners_of_their_edge(self):
        g = self.grid
        for i in range(len(g.tiles)):
            k = g.corners(i)
            for e, clock in enumerate(unciv.EDGE_CLOCK):
                j = g.neighbours(i).get(clock)
                if j is not None:
                    self.assertEqual({k[e], k[(e + 1) % 6]} & set(g.corners(j)), {k[e], k[(e + 1) % 6]})
                    for key in (k[e], k[(e + 1) % 6]):
                        self.assertAlmostEqual(math.dist(g.corner_xy(key), g.center(i)), g.radius)

    def test_map_size_is_a_custom_rectangle(self):
        size = unciv.Grid(25.0, 80, 52, (0, 0)).map_size()
        self.assertEqual(size, {"name": "Custom", "radius": 37, "width": 80, "height": 52})


def fine_world(cols=24, rows=20, radius=10 / math.sqrt(3)) -> dict:
    """A small world.json: all ocean, deep."""
    n = cols * rows
    return {"grid": {"radius": radius, "cols": cols, "rows": rows}, "owner": [-1] * n, "water": [OCEAN] * n,
            "elev": [-3000] * n, "relief": [0] * n, "cover": [0] * n,
            "pct": {k: [0] * n for k in ("forest", "crop", "pasture", "grass", "shrub", "wetland", "developed")},
            "width": cols * 10.0, "height": rows * 1.5 * radius}


def set_land(world, cells, owner=0, **pct):
    for c in cells:
        world["water"][c], world["owner"][c], world["elev"][c] = LAND, owner, 600
        for k, v in pct.items():
            world["pct"][k][c] = v
        if owner >= 0:
            world["cover"][c] = 7


class ResampleAndTerrainTest(unittest.TestCase):
    def setUp(self):
        self.world = fine_world()
        self.fine = HexGrid(**self.world["grid"])
        self.grid = unciv.Grid.covering(self.fine, 25.0)

    def terrain(self):
        tiles = unciv.resample(self.world, self.grid)
        unciv.terrain(self.world, self.grid, tiles)
        return tiles

    def middle(self):
        return self.grid.locate(self.world["width"] / 2, self.world["height"] / 2)

    def test_every_fine_hex_falls_in_one_tile(self):
        tiles = unciv.resample(self.world, self.grid)
        cells = [c for t in tiles for c in t.cells]
        self.assertEqual(sorted(cells), list(range(self.fine.size)))

    def test_land_needs_half_of_the_tile(self):
        # A tile next to a land tile, with the fine hexes nearest to it on land (one landmass, so no island rule).
        a = self.middle()
        b = self.grid.ring(a)[0]
        tiles = unciv.resample(self.world, self.grid)
        set_land(self.world, tiles[a].cells, crop=80)
        near = sorted(tiles[b].cells, key=lambda c: math.dist(self.fine.center(*self.fine.col_row(c)), self.grid.center(a)))
        set_land(self.world, near[: math.ceil(len(near) / 2) - 1], crop=80)
        self.assertFalse(unciv.resample(self.world, self.grid)[b].is_land)
        set_land(self.world, near[: math.ceil(len(near) / 2)], crop=80)
        self.assertTrue(unciv.resample(self.world, self.grid)[b].is_land)

    def test_an_island_keeps_a_tile(self):
        t = self.middle()
        one = unciv.resample(self.world, self.grid)[t].cells[0]
        set_land(self.world, [one])
        tiles = unciv.resample(self.world, self.grid)
        self.assertEqual([i for i, tile in enumerate(tiles) if tile.is_land], [t])

    def whole_tile(self, **pct):
        t = self.middle()
        cells = unciv.resample(self.world, self.grid)[t].cells
        set_land(self.world, cells, **pct)
        return t, cells

    def test_plains_grassland_forest_marsh(self):
        t, _ = self.whole_tile(crop=60, shrub=10, pasture=20)
        self.assertEqual((self.terrain()[t].base, self.terrain()[t].features), ("Plains", []))
        t, _ = self.whole_tile(crop=10, shrub=10, pasture=40, grass=10)
        self.assertEqual(self.terrain()[t].base, "Grassland")
        t, _ = self.whole_tile(forest=unciv.FOREST_PCT)
        self.assertEqual(self.terrain()[t].features, ["Forest"])
        t, _ = self.whole_tile(forest=0, wetland=unciv.MARSH_PCT)
        self.assertEqual((self.terrain()[t].base, self.terrain()[t].features), ("Grassland", ["Marsh"]))

    def test_relief(self):
        t, cells = self.whole_tile(crop=80)
        for c in cells[: math.ceil(unciv.HILL_SHARE * len(cells))]:
            self.world["relief"][c] = 2
        self.assertEqual(self.terrain()[t].features, ["Hill"])
        for c in cells[: math.ceil(unciv.MOUNTAIN_SHARE * len(cells))]:
            self.world["relief"][c] = 2
        self.assertEqual((self.terrain()[t].base, self.terrain()[t].features), ("Mountain", []))
        for c in cells:
            self.world["relief"][c] = 0
        self.world["relief"][cells[0]] = 3  # one peak makes a mountain
        self.assertEqual(self.terrain()[t].base, "Mountain")

    def test_tundra_desert_snow(self):
        t, cells = self.whole_tile(crop=80)
        for c in cells:
            self.world["elev"][c] = unciv.TUNDRA_ELEV_M
        self.assertEqual(self.terrain()[t].base, "Tundra")
        for c in cells:
            self.world["elev"][c] = 600
            self.world["cover"][c] = unciv.COVER_BARREN
        self.assertEqual(self.terrain()[t].base, "Desert")
        for c in cells:
            self.world["cover"][c] = unciv.COVER_ICE
        self.assertEqual(self.terrain()[t].base, "Snow")

    def test_foreign_land_is_plains_with_real_relief(self):
        t = self.middle()
        cells = unciv.resample(self.world, self.grid)[t].cells
        set_land(self.world, cells, owner=-2)
        for c in cells:
            self.world["relief"][c] = 2
        tile = self.terrain()[t]
        self.assertEqual((tile.base, tile.national), ("Mountain", []))
        for c in cells:
            self.world["relief"][c] = 0
        self.assertEqual((self.terrain()[t].base, self.terrain()[t].features), ("Plains", []))

    def test_coast_ocean_and_lakes(self):
        t, _ = self.whole_tile(crop=80)
        tiles = self.terrain()
        for n in self.grid.ring(t):
            self.assertEqual(tiles[n].base, "Coast")  # next to land
        far = self.grid.locate(5, 5)
        self.assertEqual(tiles[far].base, "Ocean")
        for c in tiles[far].cells:
            self.world["elev"][c] = -100  # the shelf
        self.assertEqual(self.terrain()[far].base, "Coast")
        for c in tiles[far].cells:
            self.world["water"][c] = LAKE
        self.assertEqual(self.terrain()[far].base, "Lakes")
        self.assertNotEqual(COAST, LAKE)


class RiverTest(unittest.TestCase):
    def setUp(self):
        self.grid = unciv.Grid(25.0, 10, 8, (125.0, 100.0))
        self.tiles = [unciv.Tile(base="Plains") for _ in self.grid.tiles]

    def test_a_river_runs_along_connected_edges_owned_by_the_right_tile(self):
        n = unciv.river_edges(self.grid, self.tiles, [[(20.0, 100.0), (230.0, 100.0)]])
        self.assertGreater(n, 5)
        corners = {}
        for t, tile in enumerate(self.tiles):
            k = self.grid.corners(t)
            for e, clock in enumerate(unciv.EDGE_CLOCK):
                if clock in tile.rivers:
                    j = self.grid.neighbours(t)[clock]
                    self.assertIn(unciv.OPPOSITE[clock], self.tiles[j].rivers)
                    for key in (k[e], k[(e + 1) % 6]):
                        corners[key] = corners.get(key, 0) + 1
        # A path: two corners end it, every other corner joins two edges (each edge counted from both tiles).
        ends = [key for key, c in corners.items() if c == 2]
        self.assertEqual(len(ends), 2)
        self.assertTrue(all(c == 4 for key, c in corners.items() if key not in ends))
        json_tiles = [unciv.tile_json(self.grid.positions[i], t) for i, t in enumerate(self.tiles)]
        flags = sum(sum(1 for f in unciv.RIVER_FLAG.values() if t.get(f)) for t in json_tiles)
        self.assertEqual(flags, n)  # each edge is stored once, on the tile that owns it

    def test_no_river_between_water_tiles(self):
        for t in self.tiles:
            t.base = "Coast"
        self.assertEqual(unciv.river_edges(self.grid, self.tiles, [[(20.0, 100.0), (230.0, 100.0)]]), 0)


class ResourceTest(unittest.TestCase):
    def setUp(self):
        self.grid = unciv.Grid(25.0, 6, 5, (100.0, 100.0))
        self.tiles = [unciv.Tile(base="Plains") for _ in self.grid.tiles]
        self.mid = self.grid.locate(100.0, 100.0)

    def test_the_ruleset_decides_where_a_resource_stands(self):
        self.assertTrue(unciv.fits("Wine", unciv.Tile(base="Plains")))
        self.assertFalse(unciv.fits("Cattle", unciv.Tile(base="Plains")))
        self.assertTrue(unciv.fits("Sheep", unciv.Tile(base="Plains", features=["Hill"])))
        self.assertTrue(unciv.fits("Fish", unciv.Tile(base="Coast")))
        self.assertFalse(unciv.fits("Wine", unciv.Tile(base="Plains", resource="Salt")))
        self.assertFalse(unciv.fits("Wine", unciv.Tile(base="Mountain", wonder="Rock of Gibraltar")))

    def test_a_point_goes_to_its_tile_or_the_nearest_neighbour_that_fits(self):
        x, y = self.grid.center(self.mid)
        self.assertEqual(unciv.place_at("Wine", self.grid, self.tiles, x, y), self.mid)
        self.assertNotIn(unciv.place_at("Salt", self.grid, self.tiles, x, y), (-1, self.mid))  # the tile is taken
        self.assertEqual(unciv.place_at("Cattle", self.grid, self.tiles, x, y), -1)  # no grassland near
        self.assertEqual(unciv.place_at("Wine", self.grid, self.tiles, -900, -900), -1)

    def test_two_rings_reach_a_tile_two_steps_away(self):
        # A forest two tiles from the point: uranium finds it with two rings, not with one.
        x, y = self.grid.center(self.mid)
        ring1 = set(self.grid.ring(self.mid))
        far = next(n for c in ring1 for n in self.grid.ring(c) if n != self.mid and n not in ring1)
        self.tiles[far].features = ["Forest"]
        self.assertEqual(unciv.place_at("Uranium", self.grid, self.tiles, x, y), -1)
        self.assertEqual(unciv.place_at("Uranium", self.grid, self.tiles, x, y, rings=2), far)
        self.assertEqual(spain_unciv.RINGS, {"Uranium": 2, "Aluminum": 2})

    def test_an_area_takes_its_largest_tile_and_a_sea_resource_its_coast(self):
        ring = self.grid.ring(self.mid)
        weight = {self.mid: 3, ring[0]: 5}
        self.assertEqual(unciv.place_in("Wine", self.grid, self.tiles, weight), ring[0])
        for n in ring[1:]:
            self.tiles[n].base = "Coast"
        sea = unciv.place_in("Fish", self.grid, self.tiles, {self.mid: 4})
        self.assertIn(sea, ring[1:])
        self.assertEqual(self.tiles[sea].resource, "Fish")


class FileFormatTest(unittest.TestCase):
    def map_json(self):
        grid = unciv.Grid(25.0, 4, 3, (50.0, 40.0))
        tiles = [unciv.Tile(base="Ocean") for _ in grid.tiles]
        tiles[0] = unciv.Tile(base="Plains", features=["Hill", "Forest"], resource="Iron", rivers={4, 6})
        tiles[1] = unciv.Tile(base="Mountain", wonder="Rock of Gibraltar")
        return unciv.tile_map(grid, tiles, "Prueba ñ", "descripción", [(0, "Spain", "Human"), (1, unciv.SPECTATOR, "Player")])

    def test_tile_fields(self):
        doc = self.map_json()
        t0, t1 = doc["tileList"][:2]
        self.assertEqual(t0["terrainFeatures"], ["Hill", "Forest"])
        self.assertEqual((t0["resource"], t0["resourceAmount"]), ("Iron", 6))
        self.assertTrue(t0["hasBottomRightRiver"] and t0["hasBottomRiver"])
        self.assertNotIn("hasBottomLeftRiver", t0)
        self.assertEqual((t1["naturalWonder"], t1["baseTerrain"]), ("Rock of Gibraltar", "Mountain"))
        p = doc["mapParameters"]
        self.assertEqual((p["shape"], p["baseRuleset"], p["mapSize"]["name"]), ("Rectangular", unciv.BASE_RULESET, "Custom"))
        grid = unciv.Grid(25.0, 4, 3, (50.0, 40.0))
        self.assertEqual(doc["startingLocations"][1], {"position": dict(zip("xy", grid.positions[1])), "nation": "Spectator", "usage": "Player"})

    def test_gzip_base64_round_trip_and_plain_json(self):
        doc = self.map_json()
        data = unciv.encode(doc)
        self.assertEqual(data, unciv.encode(doc))  # deterministic
        self.assertEqual(json.loads(gzip.decompress(base64.b64decode(data))), doc)  # FileConversions.unzip
        self.assertEqual(unciv.decode(data), doc)
        self.assertEqual(unciv.decode(json.dumps(doc).encode()), doc)

    def test_tiles_from_map_inverts_tile_json(self):
        doc = self.map_json()
        back = unciv.tiles_from_map(doc)
        self.assertEqual((back[0].base, back[0].features, back[0].resource, back[0].rivers), ("Plains", ["Hill", "Forest"], "Iron", {4, 6}))
        self.assertEqual(back[1].wonder, "Rock of Gibraltar")
        self.assertFalse(back[0].road)

    def test_a_road_is_written_only_when_set_and_the_bare_map_drops_it(self):
        doc = self.map_json()
        self.assertFalse(any("roadStatus" in t for t in doc["tileList"]))  # no road: the tile as before (US unchanged)
        grid = unciv.Grid(25.0, 4, 3, (50.0, 40.0))
        tiles = unciv.tiles_from_map(doc)
        tiles[0].road = True
        with_road = unciv.tile_map(grid, tiles, "Prueba ñ", "descripción", [])
        self.assertEqual(with_road["tileList"][0]["roadStatus"], "Road")
        self.assertTrue(unciv.tiles_from_map(with_road)[0].road)
        bare = unciv.without_mod(with_road, {"startingLocations": [], "description": "x"})
        self.assertFalse(any("roadStatus" in t for t in bare["tileList"]))
        self.assertEqual(bare["tileList"][0]["resource"], "Iron")  # a base resource stays
        self.assertIn("roadStatus", with_road["tileList"][0])  # the original is untouched


class CanadasTest(unittest.TestCase):
    """The royal drove roads in the mod (spain_unciv_canadas, DECISIONS E463)."""

    def test_rules_are_the_three_uniques(self):
        # free before The Wheel, half after: Unciv multiplies the two maintenance uniques (E463)
        self.assertEqual(canadas.global_uniques({}), [
            "[+1 Food] from [{Pasture} {Road}] tiles [in all cities]",
            "[-100]% maintenance on road & railroads <before discovering [The Wheel]>",
            "[-50]% maintenance on road & railroads"])
        self.assertEqual(canadas.events({}), [])
        self.assertEqual(canadas.resources(), [])
        self.assertIn(canadas, play.EVENT_FEATURES)

    def test_roads_only_on_spanish_passable_land_with_enough_cañada(self):
        doc = built()
        c = doc["summary"]["canadas"]
        roads = [t for t in doc["map"]["tileList"] if t.get("roadStatus")]
        self.assertEqual(len(roads), c["tiles"] + doc["summary"]["calzadas"]["new_tiles"])  # and the Roman roads'
        self.assertGreater(c["tiles"], 0)
        self.assertLessEqual(c["km"], c["km_all"])
        self.assertGreater(c["longest_stretch"], 0.9 * c["tiles"])  # the pages say nearly all make one network
        self.assertTrue(0 < c["land_pct"] < 100)
        self.assertTrue(all(t["baseTerrain"] not in ("Mountain", *unciv.WATER_TERRAINS) and "naturalWonder" not in t
                            for t in roads))
        self.assertFalse(any("roadStatus" in t for t in unciv.without_mod(doc["map"], doc["bare"])["tileList"]))

    def test_tile_km_counts_only_itineraries(self):
        grid = unciv.Grid(25.0, 4, 3, (50.0, 40.0))
        x, y = grid.center(0)
        line = [[x - 4, y], [x + 4, y]]
        road = lambda it: {"id": str(it), "name": "C", "type": "CA", "itinerary": it, "m": 8000.0, "line": [line]}
        km = canadas.tile_km(grid, lambda a, b: (a, b), [road(None), road(3)])
        self.assertAlmostEqual(km[0], 8.0)
        place = road(3) | {"id": "9", "type": "LA", "line": [[[x - 4, y + 2], [x + 4, y + 2]]]}  # a resting place
        self.assertAlmostEqual(canadas.tile_km(grid, lambda a, b: (a, b), [road(3), place])[0], 8.0)

    def test_the_pedia_and_page_say_what_is_data_and_what_is_convention(self):
        doc = built()
        pedia = doc["summary"]["canadas"]["texts"]["pedia"]
        self.assertIn("convención", pedia["es"])
        self.assertIn("convention", pedia["en"])
        self.assertIn("la mitad de lo normal", pedia["es"])  # the cost after The Wheel, said
        self.assertIn("half the usual", pedia["en"])
        self.assertIn(pedia["en"], [t["text"] for t in play.global_uniques_json(doc["summary"])["civilopediaText"]])
        for lang in ("es", "en"):
            page = play.page_html(ES, doc["summary"], lang)
            self.assertIn("925/2026", page)
            self.assertNotIn("$canadas", page)
            self.assertIn({"es": "la mitad de lo normal", "en": "half the usual"}[lang], page)
        readme = " ".join(play.readme(ES, doc["summary"]).split())
        self.assertIn("la mitad de lo normal", readme)
        self.assertIn("half the usual", readme)
        self.assertEqual(play.translations(doc["summary"], "es")[pedia["en"]], pedia["es"])


class CalzadasTest(unittest.TestCase):
    """The main Roman roads in the mod (spain_unciv_calzadas, DECISIONS E673)."""

    def test_the_rule_is_one_unique_from_the_classical_era(self):
        self.assertEqual(calzadas.global_uniques({}), ["[+1 Gold] from each Trade Route <starting from the [Classical era]>"])
        self.assertEqual(calzadas.events({}), [])
        self.assertEqual(calzadas.resources(), [])
        self.assertIn(calzadas, play.EVENT_FEATURES)
        self.assertEqual(calzadas.TEXT_KEYS, ("calzadas",))

    def test_the_licence_credits_the_atlas(self):
        for name in ("Pau de Soto", "Itiner-e", "zenodo.14254118", "CC BY 4.0"):
            self.assertIn(name, " ".join(play.LICENSE.split()))

    def fixture(self):
        """A 4×3 Unciv grid over a fine grid of Spanish land; tile 0 is a Mountain, tile 2 already has a drove road."""
        grid = unciv.Grid(25.0, 4, 3, (50.0, 40.0))
        fine = HexGrid(2.0, 40, 30)
        world = {"grid": {"radius": 2.0, "cols": 40, "rows": 30}, "owner": [0] * fine.size}
        tiles = [unciv.Tile(base="Plains", land=[1], national=[1]) for _ in range(grid.width * grid.height)]
        tiles[0].base = "Mountain"
        tiles[2].road = True
        return grid, world, tiles

    def test_roads_only_on_main_roads_with_enough_km_on_tiles_that_fit(self):
        grid, world, tiles = self.fixture()
        line = lambda t, half: [[[grid.center(t)[0] - half, grid.center(t)[1]], [grid.center(t)[0] + half, grid.center(t)[1]]]]
        road = lambda t, half, kind="main": {"name": "A – B", "type": kind, "cert": "conjectured", "bib": None,
                                             "km": 2 * half, "line": line(t, half)}
        src = {"roads": [road(0, 4), road(1, 4), road(2, 4), road(3, 2), road(5, 4, "secondary")]}
        got = calzadas.place(grid, tiles, world, lambda a, b: (a, b), src)
        self.assertEqual([t for t, tile in enumerate(tiles) if tile.road], [1, 2])  # not the Mountain, 4 km, secondary
        self.assertEqual((got["tiles"], got["new_tiles"], got["shared"], got["min_km"]), (2, 1, 1, 5))
        self.assertEqual(got["land_pct"], round(100 * 2 / len(tiles)))
        self.assertEqual(got["roads_pct"], round(100 * 2 / len(tiles)))

    def test_the_map_the_pedia_and_the_page(self):
        doc = built()
        c = doc["summary"]["calzadas"]
        self.assertGreater(c["tiles"], 0)
        self.assertEqual(c["tiles"], c["new_tiles"] + c["shared"])
        self.assertLessEqual(doc["summary"]["canadas"]["land_pct"], c["roads_pct"])
        self.assertFalse(any("roadStatus" in t for t in unciv.without_mod(doc["map"], doc["bare"])["tileList"]))
        pedia = c["texts"]["pedia"]
        for lang, words in (("es", ("convención", "Edad Clásica", "cañadas")), ("en", ("convention", "Classical era", "drove roads"))):
            for w in words:
                self.assertIn(w, pedia[lang])
            self.assertIn("“Itiner-e”", pedia[lang])
            self.assertFalse(set("«»") & set(pedia[lang]))  # Unciv draws « as colour markup (A185)
            self.assertNotIn("{", pedia[lang])
        self.assertIn(pedia["en"], [t["text"] for t in play.global_uniques_json(doc["summary"])["civilopediaText"]])
        self.assertNotRegex(unciv.kept_numbers(pedia["en"]), r"\{[^}]*\d[^}]*\}")  # numbers outside braces (A185)
        for lang in ("es", "en"):
            page = play.page_html(ES, doc["summary"], lang)
            self.assertNotIn("$calzadas", page)
            self.assertIn("Itiner-e", page)
        readme = " ".join(play.readme(ES, doc["summary"]).split())
        self.assertNotIn("$calzadas", readme)
        self.assertIn("zenodo.14254118", readme)
        self.assertEqual(play.translations(doc["summary"], "es")[pedia["en"]], pedia["es"])
        # no number Unciv would rewrite ("5", "4.0", "1" are left alone), so one entry: the whole text
        self.assertEqual(unciv.translation_pieces(pedia["en"], pedia["es"]), [(pedia["en"], pedia["es"])])


class SpainMapTest(unittest.TestCase):
    """sites/es/data/unciv.json as built: playable and within the base ruleset."""

    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.summary, cls.map = cls.doc["summary"], cls.doc["map"]
        cls.grid = grid_of(cls.summary)
        cls.tiles = unciv.tiles_from_map(cls.map)

    def test_size(self):
        self.assertEqual(self.summary["tile_km"], spain_unciv.TILE_KM)
        self.assertEqual(len(self.map["tileList"]), self.grid.width * self.grid.height)
        self.assertEqual([(t["position"]["x"], t["position"]["y"]) for t in self.map["tileList"]], self.grid.positions)
        self.assertLessEqual(len(self.map["tileList"]), 87 * 57)  # no larger than Unciv's Huge preset
        self.assertGreater(self.summary["national_land_tiles"], 800)

    def test_every_terrain_feature_and_resource_is_allowed_where_it_stands(self):
        known = {"Ocean", "Coast", "Lakes", "Grassland", "Plains", "Tundra", "Desert", "Snow", "Mountain"}
        for t in self.tiles:
            self.assertIn(t.base, known)
            for f in t.features:
                self.assertIn(t.base, unciv.FEATURE_ON[f])
            if t.resource:
                self.assertTrue(unciv.RESOURCES[t.resource][1] & t.terrains(), (t.resource, t.base, t.features))
        counted = {r: sum(t.resource == r for t in self.tiles) for r in unciv.RESOURCES}
        self.assertEqual({r: n for r, n in counted.items() if n}, self.summary["resources"])

    def test_the_rock_of_gibraltar(self):
        rock = [t for t in self.tiles if t.wonder]
        self.assertEqual(len(rock), 1)
        self.assertEqual((rock[0].wonder, rock[0].base, rock[0].features, rock[0].resource), ("Rock of Gibraltar", "Mountain", [], None))

    def test_rivers_only_between_land_tiles(self):
        self.assertGreater(self.summary["river_edges"], 100)
        for i, t in enumerate(self.tiles):
            for clock in t.rivers:
                self.assertTrue(t.is_land and self.tiles[self.grid.neighbours(i)[clock]].is_land)

    def test_the_bare_map_starts_spain_in_madrid_and_the_others_far_apart(self):
        starts = self.doc["bare"]["startingLocations"]
        self.assertEqual((starts[0]["nation"], starts[0]["usage"]), ("Spain", "Human"))
        self.assertEqual(self.summary["starts"][0]["city"], "Madrid")
        self.assertTrue(all(s["nation"] == unciv.SPECTATOR for s in starts[1:]))
        self.assertEqual(len(starts), spain_unciv.STARTS)
        by_pos = {p: i for i, p in enumerate(self.grid.positions)}
        idx = [by_pos[(s["position"]["x"], s["position"]["y"])] for s in starts]
        for i in idx:
            self.assertTrue(self.tiles[i].passable_land)
        for a in idx:
            for b in idx:
                if a != b:
                    self.assertGreaterEqual(spain_unciv.distance(self.grid, a, b), spain_unciv.START_GAP)

    def test_islands_are_kept(self):
        # Balearics and Canaries: land tiles in their parts of the frame (the Canaries in their inset box).
        world = json.loads((ES.web_data_dir / "world.json").read_text(encoding="utf-8"))
        fine = HexGrid(**world["grid"])
        islands = {"Mallorca": (2.9, 39.6), "Tenerife": (-16.6, 28.3), "El Hierro": (-18.0, 27.75)}
        proj = ES.map_projection(**{k: world["country"]["projection"][k] for k in ("min_x", "max_y", "margin")})
        for name, lonlat in islands.items():
            x, y = proj(*lonlat)
            near = [self.grid.locate(x, y), *self.grid.ring(self.grid.locate(x, y))]
            self.assertTrue(any(self.tiles[t].is_land for t in near), name)
        self.assertTrue(fine.size)


class DesignationsTest(unittest.TestCase):
    def test_a_named_designation_missing_from_the_lens_fails(self):
        with self.assertRaises(RuntimeError):
            spain_unciv.designation_resources(["Rioja (DOP)"], {"Rioja (DOP)": "Vinos"})

    def test_families_and_names(self):
        names = sorted(spain_unciv.DESIGNATIONS) + ["Rioja (DOP)", "Queso Manchego (DOP)"]
        got = spain_unciv.designation_resources(names, {"Rioja (DOP)": "Vinos", "Queso Manchego (DOP)": "Quesos y Mantequillas"})
        self.assertEqual(got[names.index("Rioja (DOP)")], "Wine")
        self.assertNotIn(names.index("Queso Manchego (DOP)"), got)  # Unciv has no cheese
        self.assertEqual(got[names.index("Ternasco de Aragón (IGP)")], "Sheep")

    def test_every_resource_has_a_place_in_the_order_and_texts_in_both_languages(self):
        used = set(spain_unciv.DESIGNATIONS.values()) | set(spain_unciv.FAMILIES.values()) | set(spain_unciv.SUBSTANCES.values()) \
            | set(spain_unciv.MINE_TYPES.values()) | set(spain_unciv.DEPOSITS.values()) | {"Horses"} \
            | set(spain_unciv.CROP_RESOURCES) | {caza.RESOURCE} | set(renovables.MOD_RESOURCES) \
            | set(balnearios.MOD_RESOURCES)
        self.assertEqual(used, set(spain_unciv.ORDER))
        self.assertTrue(used <= set(unciv.RESOURCES))
        texts = json.loads((play.TEMPLATES / "unciv-resources.json").read_text(encoding="utf-8"))
        for lang in ("es", "en"):
            self.assertEqual(set(texts[lang]), set(unciv.RESOURCES), lang)
            self.assertTrue(all(len(v) == 3 for v in texts[lang].values()), lang)  # name, source, word in a sentence
        self.assertEqual(texts["en"]["Horses"][2], "horse")  # "the map's 19 horse tiles"
        for lang in ("es", "en"):  # the crop resources' sources take their numbers from the summary
            for r in spain_unciv.CROP_RESOURCES:
                self.assertIn(f"${r.lower()}_density", texts[lang][r][1], (lang, r))
                self.assertIn(f"${r.lower()}_comarcas", texts[lang][r][1], (lang, r))
        self.assertTrue(set(unciv.REVEALED_BY) <= {r for r, (kind, _, _) in unciv.RESOURCES.items() if kind == "Strategic"})

    def test_the_iberian_ham_dops_give_the_mod_pig(self):
        pig = {n for n, r in spain_unciv.DESIGNATIONS.items() if r == "Cerdo ibérico"}
        self.assertEqual(pig, {"Jabugo (DOP)", "Guijuelo (DOP)", "Dehesa de Extremadura (DOP)", "Los Pedroches (DOP)"})
        self.assertIn("Cerdo ibérico", unciv.MOD_RESOURCES)


def stock(name: str, **heads) -> dict:
    """A comarca of the interim ine_censo_agrario.json with these heads per species (0 for the rest)."""
    return {"name": name, "livestock": {sp: {"holdings": int(heads.get(sp, 0) > 0), "heads": heads.get(sp, 0), "ugt": 0}
                                        for sp in censo_agrario.SPECIES.values()}}


class HorseTest(unittest.TestCase):
    def test_only_comarcas_dense_enough(self):
        # Two comarcas of two municipalities' hexes each: A with 10 head on 100 km², B with 1 head on 100 km².
        world = fine_world(cols=8, rows=6)
        world["counties"] = [{"geoid": "01001"}, {"geoid": "01002"}]
        world["county"] = [-1] * len(world["owner"])
        world["county"][:2], world["county"][2:4] = [0, 0], [1, 1]
        census = {"comarca_of": {"01001": "0101", "01002": "0102"},
                  "comarcas": {"0101": stock("A", equinos=10), "0102": stock("B", equinos=1)}}
        areas = {"0101": 100.0, "0102": 100.0}
        fine = HexGrid(**world["grid"])
        grid = unciv.Grid.covering(fine, 25.0)
        got = spain_unciv.horse_areas(world, grid, fine, census, areas)  # Spain: 11 head on 200 km²
        self.assertEqual(list(got), [])  # A has 0.1 a km²: 1.8 times Spain, under HORSE_DENSITY
        with mock.patch.object(spain_unciv, "HORSE_DENSITY", 1.5):
            got = spain_unciv.horse_areas(world, grid, fine, census, areas)
        self.assertEqual(list(got), ["0101"])
        self.assertEqual(sum(got["0101"].values()), 2)


class CattleTest(unittest.TestCase):
    def setUp(self):
        # A with 30 cattle, B with 2 and 100 horses (horses do not count as cattle); each has two hexes.
        self.world = fine_world(cols=8, rows=6)
        self.world["counties"] = [{"geoid": "01001"}, {"geoid": "01002"}]
        self.world["county"] = [-1] * len(self.world["owner"])
        self.world["county"][:2], self.world["county"][2:4] = [0, 0], [1, 1]
        self.census = {"comarca_of": {"01001": "0101", "01002": "0102"},
                       "comarcas": {"0101": stock("A", bovino=30), "0102": stock("B", bovino=2, equinos=100),
                                    "5101": {"name": "Ceuta", "livestock": None}}}
        self.areas = {"0101": 100.0, "0102": 100.0, "5101": 20.0}
        self.fine = HexGrid(**self.world["grid"])
        self.grid = unciv.Grid.covering(self.fine, 25.0)

    def cattle(self, areas=None):
        return spain_unciv.cattle_areas(self.world, self.grid, self.fine, self.census, areas or self.areas)

    def test_only_comarcas_dense_enough_in_cattle(self):
        # Spain: 32 head on 220 km²; A has 0.3 a km², 2.1 times Spain, under CATTLE_DENSITY.
        self.assertEqual(list(self.cattle()), [])
        with mock.patch.object(spain_unciv, "CATTLE_DENSITY", 2.0):
            got = self.cattle()
        self.assertEqual(list(got), ["0101"])
        self.assertEqual(sum(got["0101"].values()), 2)
        with mock.patch.object(spain_unciv, "HORSE_DENSITY", 1.8):  # the same comarcas, read for equines: B
            self.assertEqual(list(spain_unciv.horse_areas(self.world, self.grid, self.fine, self.census, self.areas)),
                             ["0102"])

    def test_the_density_is_over_the_comarcas_area_not_its_hexes(self):
        # The same two hexes each, but A really has 30 km² and B 300: A is 6.6 times Spain, B 0.04.
        areas = {"0101": 30.0, "0102": 300.0, "5101": 20.0}
        self.assertEqual(list(self.cattle(areas)), ["0101"])
        areas = {"0101": 1000.0, "0102": 10.0, "5101": 20.0}  # B now has 0.2 a km² against Spain's 0.03
        self.assertEqual(list(self.cattle(areas)), ["0102"])

    def test_designations_smaller_first(self):
        weights = {0: Counter({1: 5}), 1: Counter({2: 1}), 2: Counter({3: 1})}
        got = spain_unciv.resource_areas("Cattle", {0: "Cattle", 1: "Cattle", 2: "Wine"}, weights,
                                         ["Ternera Gallega (IGP)", "Carne de Ávila (IGP)", "Rioja (DOP)"])
        self.assertEqual([name for _, name in got], ["Carne de Ávila (IGP)", "Ternera Gallega (IGP)"])
        self.assertEqual(spain_unciv.resource_areas("Sheep", {0: "Cattle"}, weights, ["x"]), [])

    def test_census_areas_only_take_free_tiles(self):
        # A comarca whose best tile already holds Stone (a located quarry) goes to its next tile; one with no free
        # grassland gets none. Densest first: the first comarca takes the tile both want.
        grid = unciv.Grid(25.0, 6, 5, (100.0, 100.0))
        tiles = [unciv.Tile(base="Grassland") for _ in grid.tiles]
        tiles[3].resource = "Stone"
        tiles[9].base = "Plains"
        census = {"Cattle": {"0101": Counter({3: 5, 4: 1}), "0102": Counter({4: 3}), "0103": Counter({9: 2})},
                  "Horses": {"0201": Counter({7: 1})}}
        placed, unplaced = spain_unciv.place_census_areas(census, grid, tiles)
        self.assertEqual((tiles[3].resource, tiles[4].resource, tiles[7].resource), ("Stone", "Cattle", "Horses"))
        self.assertEqual((placed, unplaced), (Counter({"Cattle": 1, "Horses": 1}), Counter({"Cattle": 2})))

    def test_the_cattle_source_text_has_the_census_numbers(self):
        summary = {"horse_density": 4.0, "horse_comarcas": 20, "cattle_density": 3.0, "cattle_comarcas": 28,
                   "cattle_comarca_tiles": 8, "crop_resources": {"Wheat": {"times": 4.0, "comarcas": 15},
                                                                 "Cotton": {"times": 4.0, "comarcas": 11},
                                                                 "Olives": {"times": 4.0, "comarcas": 22}},
                   "deer": {"times": 2.0, "provinces": ["16", "19", "11"], "placed": 2, "unplaced": 1},
                   "spas": {"spas": 76, "joined": 25, "unplaced": 11},
                   "renewables": {k: {"cutoff": c, "spain_mean": m, "above": 60, "dropped_by_zoning": 39}
                                  for k, c, m in (("wind", 6.87, 5.5), ("sun", 1870.3, 1700.2))}}
        self.assertIn("al menos 3 veces la densidad de bovinos de España (Censo Agrario 2020, INE): 28 comarcas pasan "
                      "el corte y 8 tienen pradera libre y llevan casilla; Unciv solo deja el ganado en pradera",
                      play.resource_texts(summary, "es")["Cattle"][1])
        self.assertIn("at least 3 times Spain's density of cattle (Censo Agrario 2020, INE): 28 comarcas pass the "
                      "cut-off and 8 have free grassland and get a tile", play.resource_texts(summary, "en")["Cattle"][1])
        self.assertIn("4 veces la densidad de équidos de España (Censo Agrario 2020, INE): 20 comarcas",
                      play.resource_texts(summary, "es")["Horses"][1])
        self.assertIn("al menos 2 veces los ciervos, corzos y gamos por km² de España (Anuario de Estadística Forestal "
                      "2024, MITECO): 3 provincias", play.resource_texts(summary, "es")["Deer"][1])
        self.assertIn("and 2 have one", play.resource_texts(summary, "en")["Deer"][1])
        self.assertIn("de 6,9 m/s o más, 1,25 veces la media de España, 5,5 m/s (Global Wind Atlas 4.0, CC BY 4.0): 60 "
                      "casillas, de las que 39 quedan fuera", play.resource_texts(summary, "es")["Wind Resource"][1])
        self.assertIn("of 1,870 kWh/m² a year or more, 1.10 times Spain's mean of 1,700",
                      play.resource_texts(summary, "en")["Solar Resource"][1])
        self.assertIn("los 76 balnearios del programa de termalismo del Imserso (BOE), en el centro de su municipio; no "
                      "son todos los balnearios de España. Los que caen junto a otro cuentan como uno (25) y 11 no",
                      play.resource_texts(summary, "es")["Spa Waters"][1])


class DeerTest(unittest.TestCase):
    """The base ruleset's Deer in the provinces where most cervids are hunted (spain_unciv_caza, DECISIONS E448)."""

    # Cuenca hunts 5 cervids a km² (a blank fallow deer counts as none), Soria 1, Vizcaya has no figure at all.
    CAZA = {"provinces": {
        "16": {"hunted": {"ciervo": 300, "corzo": 200, "gamo": None}},
        "42": {"hunted": {"ciervo": 50, "corzo": 50, "gamo": 0}},
        "48": {"hunted": {"ciervo": None, "corzo": None, "gamo": None}}}}
    KM2 = {"16": 100.0, "42": 100.0, "48": 50.0}
    IN, OUT = (-2.1, 40.1), (-2.5, 41.8)

    class Proj:
        """Lon/lat of a fine hex centre: west of x = 40 km is in the atlas's square, east of it is not."""

        def inverse(self, x, y):
            return DeerTest.IN if x < 40 else DeerTest.OUT

    def test_only_provinces_dense_enough_densest_first(self):
        dense, spain = caza.dense_provinces(self.CAZA, self.KM2)
        # Spain: 600 cervids over the 200 km² of the provinces with a figure; Cuenca's 5 a km² is under 2 × 3.
        self.assertEqual((dense, spain), ([], 3.0))
        self.assertEqual(caza.dense_provinces(self.CAZA, self.KM2, 1.5)[0], ["16"])
        self.assertEqual(caza.dense_provinces(self.CAZA, self.KM2, 0.3)[0], ["16", "42"])

    def test_the_tile_weights_count_only_hexes_in_the_atlas_squares(self):
        world = fine_world(cols=8, rows=6)
        world["states"] = [{"fips": "16"}, {"fips": "42"}]
        set_land(world, range(8), owner=0)
        set_land(world, range(8, 16), owner=1)
        fine = HexGrid(**world["grid"])
        grid = unciv.Grid.covering(fine, 25.0)
        ieet = {"squares": {"30TWK00": list(caza.utm_code(*self.IN))},
                "species": {"corzo": {"cells": ["30TWK00"]}, "ciervo": {"cells": []}}}
        with mock.patch.object(caza, "CERVID_DENSITY", 0.3):
            areas, spain = caza.deer_areas(world, grid, fine, self.Proj(), self.CAZA, ieet, self.KM2)
        west = [c for c in range(8) if fine.center(*fine.col_row(c))[0] < 40]
        self.assertEqual(list(areas), ["16", "42"])
        self.assertEqual(sum(areas["16"].values()), len(west))
        self.assertEqual(spain, 3.0)

    def test_deer_stand_only_on_forest_or_tundra_one_per_province(self):
        grid = unciv.Grid(25.0, 6, 5, (100.0, 100.0))
        tiles = [unciv.Tile(base="Plains") for _ in grid.tiles]
        tiles[4].features = ["Forest"]
        tiles[9].base = "Tundra"
        areas = {"16": Counter({3: 9, 4: 2, 9: 1}), "19": Counter({3: 4}), "45": Counter({9: 5})}
        placed, unplaced = spain_unciv.place_census_areas({caza.RESOURCE: areas}, grid, tiles)
        self.assertEqual([t for t, x in enumerate(tiles) if x.resource == "Deer"], [4, 9])
        self.assertEqual((placed, unplaced), (Counter({"Deer": 2}), Counter({"Deer": 1})))

    def test_no_community_takes_the_deer_as_its_unique(self):
        totals = Counter({"Deer": 5, "Wine": 100})
        self.assertEqual(spain_unciv.unique_resource(Counter({"Deer": 3, "Wine": 10}), totals, 0.15), "Wine")
        self.assertIsNone(spain_unciv.unique_resource(Counter({"Deer": 3}), totals, 0.15))

    def test_spains_deer_add_up(self):
        summary = built()["summary"]
        deer = summary["deer"]
        self.assertEqual(deer["times"], caza.CERVID_DENSITY)
        self.assertEqual(deer["placed"] + deer["unplaced"], len(deer["provinces"]))
        self.assertEqual(summary["resources"].get("Deer", 0), deer["placed"])
        self.assertGreater(deer["placed"], 0)


class CropResourceTest(unittest.TestCase):
    """Wheat and cotton on the comarcas densest in hectares of the crop per km² of the comarca (comarca_areas), like the
    horses and the cattle."""

    def setUp(self):
        # Three comarcas of two municipalities' hexes each.
        self.world = fine_world(cols=8, rows=6)
        self.world["counties"] = [{"geoid": "01001"}, {"geoid": "01002"}, {"geoid": "01003"}]
        self.world["county"] = [-1] * len(self.world["owner"])
        self.world["county"][:2], self.world["county"][2:4], self.world["county"][4:6] = [0, 0], [1, 1], [2, 2]
        self.comarca_of = {"01001": "0101", "01002": "0102", "01003": "0103"}
        self.fine = HexGrid(**self.world["grid"])
        self.grid = unciv.Grid.covering(self.fine, 25.0)
        self.km2 = {"0101": 2.0, "0102": 2.0, "0103": 2.0}  # one km² a hex

    def crops(self, ha_a: dict, ha_b: dict):
        labels = ["1.1.1.1 Trigo blando y escanda", "1.1.1.2 Trigo duro", "1.1.5.1.1 Algodón", "1.3.7 Olivar"]
        return {"labels": labels, "comarcas": {"0101": {"name": "A", "ha": ha_a}, "0102": {"name": "B", "ha": ha_b},
                                                "0103": {"name": "Ceuta", "ha": None}}}

    def test_wheat_adds_soft_and_durum_and_takes_only_the_dense_comarcas(self):
        # A: 900 + 300 ha of wheat on 2 km²; B: 100 ha on 2. Spain: 1,300 ha on 6 km² (the secret one counts as
        # land with none), 216.7 a km²; A has 600 a km², 2.8 times.
        crops = self.crops({"1.1.1.1 Trigo blando y escanda": 900, "1.1.1.2 Trigo duro": 300, "1.3.7 Olivar": 5000},
                           {"1.1.1.1 Trigo blando y escanda": 100})
        with mock.patch.dict(spain_unciv.CROP_RESOURCES, {"Wheat": (spain_unciv.CROP_RESOURCES["Wheat"][0], 2.5)}):
            areas = spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)
        self.assertEqual(list(areas["Wheat"]), ["0101"])
        self.assertEqual(sum(areas["Wheat"]["0101"].values()), 2)
        self.assertEqual(areas["Cotton"], {})  # no cotton anywhere: no comarca, no division by zero
        areas = spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)
        self.assertEqual(list(areas["Wheat"]), [])  # 2.8 times is under the 4 times of CROP_RESOURCES

    def test_olives_take_only_the_comarcas_over_the_threshold(self):
        # A: 5,000 ha of olive grove on 2 km²; Spain 5,000 on 6 km²: A has 3 times Spain's density.
        crops = self.crops({"1.3.7 Olivar": 5000}, {})
        areas = spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)
        self.assertEqual(areas["Olives"], {})  # 3 times is under the 4 of OLIVE_TIMES
        with mock.patch.dict(spain_unciv.CROP_RESOURCES, {"Olives": (almazara.OLIVE_LABELS, 2.5)}):
            areas = spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)
        self.assertEqual(list(areas["Olives"]), ["0101"])

    def test_densest_first(self):
        crops = self.crops({"1.1.5.1.1 Algodón": 10}, {"1.1.5.1.1 Algodón": 20})
        with mock.patch.dict(spain_unciv.CROP_RESOURCES, {"Cotton": (["1.1.5.1.1 Algodón"], 1.0)}):
            areas = spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)
        self.assertEqual(list(areas["Cotton"]), ["0102", "0101"])

    def test_a_label_missing_from_the_census_fails(self):
        crops = self.crops({}, {})
        crops["labels"].remove("1.1.1.2 Trigo duro")
        with self.assertRaises(RuntimeError):
            spain_unciv.crop_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2, crops)

    def test_the_horses_go_through_the_same_rule(self):
        census = {"comarca_of": self.comarca_of,
                  "comarcas": {c: {"name": c, "livestock": {"equinos": {"heads": n}}}
                               for c, n in (("0101", 10), ("0102", 0), ("0103", 1))}}
        heads = {"0101": 10, "0102": 0, "0103": 1}
        with mock.patch.object(spain_unciv, "HORSE_DENSITY", 1.5):
            self.assertEqual(spain_unciv.horse_areas(self.world, self.grid, self.fine, census, self.km2),
                             spain_unciv.comarca_areas(self.world, self.grid, self.fine, self.comarca_of, self.km2,
                                                       heads, 1.5))

    def test_the_map_has_wheat_and_cotton_on_their_terrains(self):
        unciv_json = ES.web_data_dir / "unciv.json"
        if not unciv_json.exists():
            self.skipTest("no unciv.json: run the build")
        summary = json.loads(unciv_json.read_text(encoding="utf-8"))["summary"]
        for r, (_, times) in spain_unciv.CROP_RESOURCES.items():
            self.assertEqual(summary["crop_resources"][r]["times"], times)
            placed = summary["resources"].get(r, 0)
            self.assertEqual(placed + summary["not_placed"].get(r, 0), summary["crop_resources"][r]["comarcas"], r)
        self.assertGreater(summary["resources"]["Wheat"], 10)
        self.assertGreater(summary["resources"]["Cotton"], 0)


class ModResourceTest(unittest.TestCase):
    def test_tile_resources_json(self):
        pig, olives, oil, wind, sun, spa = unciv.tile_resources_json()
        self.assertEqual(pig["name"], "Cerdo ibérico")
        self.assertEqual((olives["name"], olives["resourceType"], olives["improvement"]), ("Olives", "Bonus", "Plantation"))
        self.assertEqual(olives["terrainsCanBeFoundOn"], ["Plains", "Grassland", "Hill"])
        self.assertEqual((oil["name"], oil["resourceType"], oil["gold"]), ("Olive Oil", "Luxury", 2))
        self.assertNotIn("terrainsCanBeFoundOn", oil)  # no terrain: only the mill makes it, as Jewelry and Porcelain
        self.assertTrue(all("Doesn't generate naturally" in r["uniques"] for r in (olives, oil)))
        self.assertEqual((pig["resourceType"], pig["improvement"]), ("Luxury", "Pasture"))
        self.assertIn("Doesn't generate naturally", pig["uniques"])
        for r, tech, farm in ((wind, "Electricity", "Wind Farm"), (sun, "Ecology", "Solar Farm")):
            self.assertEqual((r["resourceType"], r["revealedBy"], r["improvement"], r["improvementStats"]),
                             ("Bonus", tech, farm, {"production": 2}))
        self.assertEqual((spa["name"], spa["resourceType"], spa["improvement"], spa["improvementStats"]),
                         ("Spa Waters", "Luxury", "Thermal Spa", {"culture": 1}))
        self.assertNotIn("Mountain", spa["terrainsCanBeFoundOn"])
        self.assertNotIn("Snow", spa["terrainsCanBeFoundOn"])
        self.assertTrue(all("Doesn't generate naturally" in r["uniques"] for r in (wind, sun, spa)))

    def test_atlas_in_unciv_layout(self):
        text = unciv.atlas("game.png", (128, 128), {"ResourceIcons/Cerdo ibérico": (0, 0)})
        self.assertEqual(text.splitlines()[:6], ["game.png", "size: 128, 128", "format: RGBA8888",
                                                 "filter: MipMapLinearLinear, Linear", "repeat: none", "ResourceIcons/Cerdo ibérico"])
        self.assertIn("  size: 100, 100", text)

    def test_the_icon_is_rgba_with_a_transparent_corner(self):
        from pipeline.core import png
        px = play.pig_icon()
        self.assertEqual(len(px), 4 * unciv.ICON_PX ** 2)
        self.assertEqual(px[3], 0)  # top-left corner transparent
        middle = 4 * (unciv.ICON_PX * 52 + 46)
        self.assertEqual(px[middle + 3], 255)  # the pig's body opaque
        w, h, rows = png.decode(png.encode(unciv.ICON_PX, unciv.ICON_PX, px, channels=4))
        self.assertEqual((w, h), (unciv.ICON_PX, unciv.ICON_PX))
        self.assertIsNone(rows[0][0])  # decode reads alpha 0 as transparent

    def test_the_map_names_its_mod_and_the_bare_map_needs_none(self):
        doc = built()["map"]
        self.assertEqual(doc["mapParameters"]["mods"], [spain_unciv.MOD_NAME])
        self.assertTrue(any(t.get("resource") == "Cerdo ibérico" for t in doc["tileList"]))
        bare = unciv.without_mod(doc, built()["bare"])
        self.assertEqual(bare["mapParameters"]["mods"], [])
        self.assertEqual({s["nation"] for s in bare["startingLocations"]}, {"Spain", unciv.SPECTATOR})
        self.assertIn("España empieza en Madrid", bare["description"])
        self.assertFalse(any(t.get("resource") in unciv.MOD_RESOURCES for t in bare["tileList"]))
        self.assertEqual(len(bare["tileList"]), len(doc["tileList"]))
        self.assertEqual(doc["mapParameters"]["mods"], [spain_unciv.MOD_NAME])  # the original is untouched

    def test_without_mod_strips_the_olives_the_oil_the_wind_the_sun_and_the_spas(self):
        """unciv.py holds the whole mod itself (no other module has to register the olives first)."""
        mod = [almazara.OLIVES, almazara.OIL, renovables.WIND, renovables.SUN, balnearios.SPA_WATERS]
        m = {"mapParameters": {"mods": ["x"]}, "tileList": [*({"resource": r, "resourceAmount": 1} for r in mod),
             {"resource": "Wheat"}], "startingLocations": [], "description": ""}
        self.assertEqual([t.get("resource") for t in unciv.without_mod(m, m)["tileList"]], [None] * len(mod) + ["Wheat"])
        self.assertEqual(unciv.MOD_RESOURCES.keys() - {"Cerdo ibérico"}, set(mod))
        self.assertEqual(unciv.RESOURCES[almazara.OIL], ("Luxury", set(), 0))


class OliveMillTest(unittest.TestCase):
    """The mod's olive chain (pipeline/build/spain_unciv_almazara.py, DECISIONS A157, E428)."""

    @classmethod
    def setUpClass(cls):
        cls.summary = built()["summary"]
        cls.entry = cls.summary["olive_mill"]
        cls.mill = almazara.building_json(cls.entry)

    def test_the_mill_is_a_valid_unciv_building(self):
        schema = json.loads((SCHEMAS / "Buildings.schema.json").read_text())
        self.assertEqual(schema_errors([self.mill], schema, SCHEMAS), [])
        self.assertNotIn("isWonder", self.mill)
        self.assertEqual(self.mill["requiredTech"], "Calendar")
        self.assertEqual(self.mill["requiredNearbyImprovedResources"], ["Olives"])

    def test_its_uniques_name_the_mods_resources(self):
        provides = [re.fullmatch(r"Provides \[(\d+)\] \[(.+)\]", u) for u in self.mill["uniques"]]
        (amount, resource), = [m.groups() for m in provides if m]
        self.assertEqual((amount, resource), ("1", "Olive Oil"))
        self.assertIn(resource, unciv.MOD_RESOURCES)
        self.assertIn("[+1 Production] from [Olives] tiles [in this city]", self.mill["uniques"])
        self.assertTrue(set(self.mill["requiredNearbyImprovedResources"]) <= set(unciv.MOD_RESOURCES))

    def test_the_civilopedia_rounds_the_simo_figures(self):
        doc = json.loads((ES.web_data_dir / "aceite.json").read_text(encoding="utf-8"))
        self.assertEqual(self.entry["oil_t"], doc["spain"]["oil_t"])  # the lens's and the advisor's figure
        es = [pick(t, "es") for t in self.entry["texts"]["pedia"]]
        self.assertIn("más de 1.400.000 toneladas", es[0])
        self.assertEqual(es[1], "Las de Jaén, unas 560.000.")
        self.assertIn("2024/25", es[-1])  # the source line keeps the campaign
        for line in self.entry["texts"]["pedia"][:-1]:  # one rounded figure a line (A128)
            for lang in ("es", "en"):
                self.assertEqual(popup_problems(pick(line, lang), lang), [], pick(line, lang))

    def test_spanish_names_and_civilopedia_in_the_translation(self):
        props = unciv.properties(play.translations(self.summary, "es")).splitlines()
        for line in ("Olives = Aceitunas", "Olive Oil = Aceite de oliva", "Olive Mill = Almazara"):
            self.assertEqual(props.count(line), 1, line)
        for t in self.entry["texts"]["pedia"]:
            for line in property_lines(pick(t, "en"), pick(t, "es")):
                self.assertEqual(props.count(line), 1, line)

    def test_olives_go_only_to_dense_comarcas_and_never_to_the_bare_map(self):
        crop = self.summary["crop_resources"]["Olives"]
        self.assertEqual(crop["times"], almazara.OLIVE_TIMES)
        self.assertGreater(self.summary["resources"]["Olives"], 0)
        self.assertEqual(self.summary["resources"]["Olives"] + self.summary["not_placed"].get("Olives", 0),
                         crop["comarcas"])
        doc = built()
        self.assertTrue(any(t.get("resource") == "Olives" for t in doc["map"]["tileList"]))
        self.assertFalse(any(t.get("resource") == "Olive Oil" for t in doc["map"]["tileList"]))
        bare = unciv.without_mod(doc["map"], doc["bare"])
        self.assertFalse(any(t.get("resource") in ("Olives", "Olive Oil") for t in bare["tileList"]))

    def test_icons(self):
        for icon in (play.olives_icon(), play.oil_icon(), play.mill_icon()):
            self.assertEqual(len(icon), 4 * unciv.ICON_PX ** 2)
            self.assertEqual(icon[3], 0)  # transparent corner
            self.assertGreater(sum(a == 255 for a in icon[3::4]), 1500)
        features = {name for kind, name, _ in play.features("icons", built()["summary"]) if kind == "resource"}
        self.assertEqual(set(play.RESOURCE_ICONS) | features, set(unciv.MOD_RESOURCES))  # every mod resource has an icon
        self.assertFalse(set(play.RESOURCE_ICONS) & features)


def unciv_shows(text: str, table: dict[str, str], sep: str) -> str:
    """What Unciv shows for a mod text (TranslationExtensions.kt): a text without braces translated whole, else each run
    in braces alone and the rest as written; every number of a translated part reformatted in the language (sep)."""
    def tr(part: str) -> str:
        def reformat(m):
            return f"{int(m.group().replace(sep, '')):,}".replace(",", sep)
        return unciv.NUMBER[sep].sub(reformat, table.get(part, part))
    if "{" not in text:
        return tr(text)
    return re.sub(r"\{([^{}]*)\}", lambda m: tr(m.group(1)), text)


class KeptNumbersTest(unittest.TestCase):
    """Unciv rewrites the numbers of the texts it translates (2024 → «2.024», 02 → «2»); the mod keeps the numbers
    Unciv would rewrite outside curly braces, where it shows them as written (pipeline/build/unciv.py: kept_numbers)."""

    def test_the_numbers_unciv_rewrites(self):
        found = lambda t, sep=",": [m.group() for m in unciv.rewritten_numbers(t, sep)]
        self.assertEqual(found("Over 1,400,000 tonnes, 560,000 in Jaén, 60 gold, -60"), [])
        self.assertEqual(found("2024/25 campaign, RD 925/2026, 1503, 2026-02-18"), ["2024", "2026", "1503", "2026", "02"])
        self.assertEqual(found("más de 1.400.000 toneladas en 1503", "."), ["1503"])
        self.assertEqual(found("Wheat2024 and A1503 are not numbers to Unciv"), [])

    def test_a_text_keeps_its_numbers_outside_the_braces(self):
        self.assertEqual(unciv.kept_numbers("Source: SIMO; 2024/25 campaign."), "{Source: SIMO;} 2024{/25 campaign.}")
        self.assertEqual(unciv.kept_numbers("Figures: FEGA, 2026-02-18."), "{Figures: FEGA,} 2026-02-18.")
        self.assertEqual(unciv.kept_numbers("You pay 1,333 gold."), "You pay 1,333 gold.")
        with self.assertRaises(ValueError):
            unciv.kept_numbers("[Fire season] in 1994")
        with self.assertRaises(ValueError):  # the Civilopedia draws « » as [ ]
            unciv.kept_numbers_json([{"text": "Figures: FEGA, «Silos y parcelas»."}])

    def test_its_translation_is_split_the_same_way(self):
        self.assertEqual(unciv.translation_pieces("Source: SIMO; 2024/25 campaign.", "Fuente: SIMO; campaña 2024/25."),
                         [("Source: SIMO;", "Fuente: SIMO; campaña"), ("/25 campaign.", "/25.")])
        self.assertEqual(unciv.translation_pieces("You pay 1,333 gold.", "Pagas 1333 de oro."),
                         [("You pay 1,333 gold.", "Pagas 1333 de oro.")])
        for bad in (("In 1503 he won.", "Ganó."), ("Figures: 2026-02-18.", "Cifras: 2026/02-18."),
                    ("From 1953 trains ran.", "Desde 1953 corrían trenes.")):
            with self.assertRaises(ValueError):
                unciv.translation_pieces(*bad)

    def test_every_text_of_the_mod_shows_as_written(self):
        summary = built()["summary"]
        spanish = play.translations(summary, "es")
        table = dict(line.split(unciv.PROPERTIES_SEP, 1) for line in unciv.properties(spanish).splitlines())
        jsons = [play.tile_resources_json(), play.events_json(summary), play.global_uniques_json(summary),
                 play.buildings_json(summary), play.tile_improvements_json(summary), dict(play.features("json_files", summary)),
                 [play.nation_json(summary, n) for n in summary["nations"]]]
        texts = []

        def walk(value):
            if isinstance(value, list):
                for v in value:
                    walk(v)
            elif isinstance(value, dict):
                for k, v in value.items():
                    texts.append(v) if k in unciv.TEXT_FIELDS and isinstance(v, str) else walk(v)
        walk(jsons)
        kept = [t for t in texts if unciv.rewritten_numbers(t)]
        self.assertGreater(len(kept), 5)  # the wonders' dates, the silo's and the mill's sources
        for text in texts:
            written = unciv.kept_numbers(text)
            self.assertEqual(unciv_shows(written, {}, ","), text if text in kept else unciv_shows(text, {}, ","), text)
            if text in spanish and text in kept:
                numbers = [m.group() for m in unciv.rewritten_numbers(text)]
                self.assertEqual(unciv_shows(written, table, "."), spanish[text], text)
                for n in numbers:
                    self.assertIn(n, unciv_shows(written, table, "."))


class ModAndPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = play.files(ES)
        cls.doc = built()
        cls.folder = cls.doc["summary"]["mod"]["name"]

    def test_spain_has_the_page_and_downloads_and_the_us_none(self):
        shots = [path for shot in (play.FIRE_SHOT, play.FIESTA_SHOT, play.WONDER_SHOT) for path, _ in shot.values()]
        self.assertEqual(set(self.files), {*play.PAGES.values(), play.MOD_ZIP, play.MAP_FILE, play.PREVIEW, play.SCREENSHOT[0],
                                           *shots})
        self.assertEqual(len(set(shots)), 3 * len(play.PAGES))  # three popups per language
        for path in shots:
            self.assertTrue(self.files[path]().startswith(b"\xff\xd8"), path)  # a JPEG
        self.assertEqual(play.files(countries.COUNTRIES["us"]), {})
        self.assertEqual(site.page_config(ES)["play"], play.PAGES["es"])
        self.assertEqual(site.page_config(ES)["texts"]["en"]["play"], play.PAGES["en"])

    def test_the_mod_zip_is_one_folder_unciv_can_install(self):
        z = built_mod()
        names = z.namelist()
        self.assertEqual({n.split("/")[0] for n in names}, {self.folder})
        inner = {n.split("/", 1)[1] for n in names}
        map_name = self.doc["summary"]["map_name"]
        nations = [n["name"] for n in self.doc["summary"]["nations"]]
        self.assertEqual(inner, {"jsons/ModOptions.json", "jsons/TileResources.json", "jsons/Nations.json",
                                 "jsons/Events.json", "jsons/GlobalUniques.json", "jsons/Buildings.json",
                                 "jsons/TileImprovements.json", "jsons/UnitNameGroups.json", "jsons/Policies.json",
                                 "Images/ImprovementIcons/Coastal watchtower.png",
                                 "Images/ImprovementIcons/Replant forest.png",
                                 "jsons/translations/Spanish.properties", f"maps/{map_name}",
                                 "Images/ResourceIcons/Cerdo ibérico.png", "Images/ResourceIcons/Olives.png",
                                 "Images/ResourceIcons/Olive Oil.png", "Images/BuildingIcons/Olive Mill.png",
                                 *(f"Images/ResourceIcons/{r}.png" for r in (*renovables.MOD_RESOURCES,
                                                                           *balnearios.MOD_RESOURCES)),
                                 "Images/ImprovementIcons/Wind Farm.png", "Images/ImprovementIcons/Solar Farm.png",
                                 "Images/ImprovementIcons/Thermal Spa.png",
                                 "Images/BuildingIcons/Seismic-resistant Construction.png",
                                 "game.png", "game.atlas", "Atlases.json",
                                 "preview.png", "README.md", "LICENSE",
                                 *(f"Images/NationPortraits/{n}.png" for n in nations),
                                 # a city-state's banner shows its type's icon, never a NationIcon (unciv.py)
                                 *(f"Images/NationIcons/{n['name']}.png" for n in self.doc["summary"]["nations"]
                                   if not n["city_state"]),
                                 *(f"Images/BuildingIcons/{pick(w['name'], 'en')}.png"
                                   for w in self.doc["summary"]["buildable_wonders"] if not w["base"]),
                                 f"Images/BuildingIcons/{pick(self.doc['summary']['grain_silo']['name'], 'en')}.png",
                                 f"Images/BuildingIcons/{pick(self.doc['summary']['nursery_school']['name'], 'en')}.png",
                                 # the laws of the Gaceta (spain_unciv_leyes)
                                 *(f"Images/PolicyIcons/{pick(x['name'], 'en')}.png"
                                   for x in self.doc["summary"]["laws"]["laws"]),
                                 f"Images/PolicyBranchIcons/{self.doc['summary']['laws']['branch']}.png"})
        read = lambda p: z.read(f"{self.folder}/{p}")
        options = json.loads(read("jsons/ModOptions.json"))
        self.assertEqual((options["isBaseRuleset"], options["topics"]), (False, ["unciv-mod-maps"]))
        self.assertEqual(json.loads(read("jsons/TileResources.json")), unciv.kept_numbers_json(play.tile_resources_json()))
        self.assertEqual(json.loads(read("jsons/Events.json")), unciv.kept_numbers_json(play.events_json(self.doc["summary"])))
        self.assertEqual(json.loads(read("jsons/GlobalUniques.json")), unciv.kept_numbers_json(play.global_uniques_json(self.doc["summary"])))
        self.assertEqual(json.loads(read("jsons/Buildings.json")), unciv.kept_numbers_json(play.buildings_json(self.doc["summary"])))
        self.assertEqual(json.loads(read("jsons/TileImprovements.json")),
                         unciv.kept_numbers_json(play.tile_improvements_json(self.doc["summary"])))
        # the wonders, the silo, the mill, the school, then MOD_FEATURES' (the seismic-resistant construction)
        self.assertEqual(json.loads(read("jsons/Buildings.json"))[:-4], unciv.kept_numbers_json(
                         wonders.buildings_json(self.doc["summary"]["buildable_wonders"])))
        self.assertEqual(json.loads(read("jsons/Buildings.json"))[-4],
                         unciv.kept_numbers_json(silos.building_json(self.doc["summary"]["grain_silo"])))
        self.assertEqual(json.loads(read("jsons/Buildings.json"))[-2],
                         unciv.kept_numbers_json(nursery.building_json(self.doc["summary"]["nursery_school"])))
        self.assertEqual(json.loads(read("jsons/Buildings.json"))[-1],
                         unciv.kept_numbers_json(sismo.buildings(self.doc["summary"])[0]))
        self.assertEqual(read("jsons/translations/Spanish.properties").decode("utf-8"),
                         unciv.properties(play.translations(self.doc["summary"], "es")))
        self.assertEqual(read("Atlases.json").strip(), b"[game]")
        regions = [line for line in read("game.atlas").decode("utf-8").splitlines() if "/" in line and ":" not in line]
        self.assertEqual(sorted(regions), sorted(n.removeprefix("Images/").removesuffix(".png") for n in inner if n.startswith("Images/")))
        self.assertEqual(unciv.decode(read(f"maps/{map_name}")), self.doc["map"])
        self.assertTrue(read("preview.png").startswith(b"\x89PNG"))
        self.assertEqual(self.files[play.MOD_ZIP](), built_mod().fp.getvalue())  # deterministic

    def test_the_readme_is_bilingual(self):
        z = built_mod()
        text = z.read(f"{self.folder}/README.md").decode("utf-8")
        self.assertIn("## Español", text)
        self.assertIn("## English", text)
        self.assertNotIn("$", text)
        self.assertIn("crece además un 10 % más rápido: es una convención del juego", text)
        self.assertIn("also grows 10% faster: a game convention", text)
        for lang in ("es", "en"):
            names = play.resource_texts(self.doc["summary"], lang)
            for resource, n in self.doc["summary"]["resources"].items():
                self.assertIn(f"| {names[resource][0]} | {n} |", text)

    def test_the_readme_has_the_fire_season_in_both_languages(self):
        z = built_mod()
        text = z.read(f"{self.folder}/README.md").decode("utf-8")
        f = self.doc["summary"]["fire_season"]
        self.assertIn("### Temporada de incendios", text)
        self.assertIn("### Fire season", text)
        self.assertIn("Convención", text)
        self.assertIn("Convention", text)
        for c in f["classes"]:
            for lang in ("es", "en"):
                self.assertIn(f"| {play.FIRE_CLASSES[lang][c['class']]} | {c['tiles']} |", text)
            self.assertIn(f" | {c['weight']} |", text)
        self.assertIn(f"{f['great_fires']} incendios", text)
        self.assertIn(f"{f['great_fires']} fires", text)
        self.assertIn("EFFIS", z.read(f"{self.folder}/LICENSE").decode("utf-8"))

    def test_the_ai_odds_are_unciv_weights(self):
        """Unciv multiplies a choice's AI weight by 1 + pct/100 (IHasUniques.getWeightForAiDecision)."""
        for pct, odds in ((100, (2, 3)), (50, (3, 5)), (200, (3, 4))):
            with mock.patch.object(fire, "AI_PAY_WEIGHT_PCT", pct):
                f = play.fire_fields(self.doc["summary"], "en")
            self.assertEqual((f["fire_ai"], f["fire_ai_of"]), odds, pct)

    def test_the_spanish_file_has_the_nations_and_the_fire_season_once(self):
        summary = self.doc["summary"]
        out = play.translations(summary, "es")
        for text in summary["fire_season"]["texts"].values():
            self.assertEqual(out[text["en"]], text["es"])
        clash = {**summary, "fire_season": {**summary["fire_season"], "texts": {
            **summary["fire_season"]["texts"], "x": {"en": next(iter(out)), "es": "otra cosa"}}}}
        with self.assertRaises(ValueError):  # one English text, two translations: Unciv would keep one
            play.translations(clash, "es")

    def test_the_readme_links_to_the_page_in_each_language(self):
        z = built_mod()
        text = z.read(f"{self.folder}/README.md").decode("utf-8")
        spanish, english = text.split("## English")
        self.assertIn(f"https://{ES.site_url}/{play.PAGES['es']}", spanish)
        self.assertIn(f"https://{ES.site_url}/{play.PAGES['en']}", english)

    def test_the_bare_map_is_the_map_without_the_mod(self):
        self.assertEqual(unciv.decode(self.files[play.MAP_FILE]()), unciv.without_mod(self.doc["map"], self.doc["bare"]))

    def test_the_page(self):
        """One page per language, each linking to the other and back to the map in its language; the Unciv menu names
        are the game's own in that language (android/assets/jsons/translations)."""
        s = self.doc["summary"]
        menus = {"es": ("Descargar mod con Enlace", "Mods de extensión", "Escoger mapa", "Humano",
                        "Seleccionar jugadores según las posiciones iniciales", "Juega con tu comunidad"),
                 "en": ("Download mod from URL", "Extension mods", "Map file", "Human",
                        "Select players from starting locations", "Play as your community")}
        for lang, other in (("es", "en"), ("en", "es")):
            html = page_text(self.files[play.PAGES[lang]]())
            self.assertIn(f'<html lang="{lang}">', html)
            self.assertNotIn("$", html)
            for needle in (play.MOD_ZIP, play.MAP_FILE, play.SCREENSHOT[0], f"https://{ES.site_url}/{play.MOD_ZIP}",
                           f'download="{s["map_name"]}"', s["mod"]["repo"], *menus[lang], f'href="./#lang={lang}"',
                           f'href="{play.PAGES[other]}" lang="{other}"', f'<link rel="canonical" href="https://{ES.site_url}/{play.PAGES[lang]}">'):
                self.assertIn(needle, html)
            names = play.resource_texts(s, lang)
            for resource, n in s["resources"].items():
                self.assertIn(f"<td>{escape(names[resource][0])}</td><td class=n>{n}</td>", html)
            for start in s["starts"][1:]:
                self.assertIn(start["city"], html)
            for row in play.nation_rows(s, lang):
                self.assertIn("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row[:play.PAGE_COLUMNS]) + "</tr>", html)
            # The nations' table fits a phone: three columns, in a box that scrolls rather than clips; long words and
            # the mod's address break.
            table = html.split('<div class="scroll"><table id="nations">', 1)[1].split("</table></div>", 1)[0]
            self.assertEqual(table.count("<th>"), play.PAGE_COLUMNS)
            self.assertIn("main code { overflow-wrap: anywhere; }", html)
            self.assertIn(play.moved_starts(s), html)
            self.assertIn(escape(play.unique_fallback(s, lang)), html)
            for name in s["not_placed_designations"]:
                self.assertIn(escape(pick(name, lang)), html)
        self.assertIn("(PDO)", self.files[play.PAGES["en"]]().decode("utf-8"))
        # the longevity row: the real index and the convention it gives
        for lang, row, convention in (("es", "<tr><td>Longevidad</td>", "Convención: lo que da, un\n      10 %"),
                                      ("en", "<tr><td>Longevity</td>", "Convention:\n      what it gives, 10%")):
            html = page_text(self.files[play.PAGES[lang]]())
            self.assertIn(row, html)
            self.assertIn(convention, html)
            self.assertIn(play.longevity_fields(s["longevity"], lang)["index"], html)
            self.assertIn({"es": "2026, datos provisionales", "en": "2026, provisional"}[lang], html)

    def test_the_page_explains_the_fire_season(self):
        f = self.doc["summary"]["fire_season"]
        w = fire.weights(f)
        words = {"es": ("Temporada de incendios", "Convención:", "Supuesto:", "Enviar a las brigadas"),
                 "en": ("Fire season", "Convention:", "Assumption:", "Send in the fire crews")}
        for lang in ("es", "en"):
            html = page_text(self.files[play.PAGES[lang]]())
            for needle in (*words[lang], play.FIRE_SHOT[lang][0], f"{f['great_fires']} ", f"{f['threshold_ha']} ha"):
                self.assertIn(needle, html)
            self.assertGreaterEqual(html.count(words[lang][1]), 5)  # one line per convention
            for c in f["classes"]:
                self.assertIn(f"<td>{escape(play.FIRE_CLASSES[lang][c['class']])}</td><td class=n>{c['tiles']}</td>", html)
                self.assertIn(f"<td class=n>{c['weight']}</td></tr>", html)
            spain = {c["class"]: c["tiles"] for c in f["classes"]}
            self.assertIn(f"<td>{escape(play.FIRE_EXAMPLES[lang][-1])}</td><td class=n>{spain['Land']}</td><td class=n>{spain['Hill']}</td><td class=n>{spain['Mountain']}</td>"
                          f"<td class=n>100{' %' if lang == 'es' else '%'}</td>", html)
            for start, end, gold in fire.COSTS:
                self.assertIn(str(gold), html)


class FireSeasonTest(unittest.TestCase):
    """pipeline/build/spain_unciv_fire.py: the rates from EFFIS's fires, the chance bands and the mod's files."""

    def setUp(self):
        self.fine = HexGrid(radius=10.0, cols=5, rows=1)  # cell centres every 17.32 km along y = 0
        x = lambda c: self.fine.center(c, 0)[0]
        self.box = lambda c: [(x(c) - 2, -1.0), (x(c) + 2, -1.0), (x(c) + 2, 1.0), (x(c) - 2, 1.0), (x(c) - 2, -1.0)]
        self.tiles = [unciv.Tile(cells=[0], national=[0], base="Mountain"),
                      unciv.Tile(cells=[1], national=[1], base="Plains", features=["Hill", "Forest"]),
                      unciv.Tile(cells=[2], national=[2], base="Grassland"),
                      unciv.Tile(cells=[3], national=[], base="Plains"),  # foreign land
                      unciv.Tile(cells=[4], national=[4], base="Ocean")]

    def fire(self, cell, ha, month=8, year=2020):
        return {"year": year, "month": month, "area_ha": ha, "rings": [self.box(cell)]}

    def season(self, fires):
        return fire.season({"years": [2020, 2021], "fires": fires}, self.tiles, self.fine, lambda lon, lat: (lon, lat))

    def test_classes_follow_uncivs_filters(self):
        self.assertEqual([fire.tile_class(t) for t in self.tiles[:3]], ["Mountain", "Hill", "Land"])
        self.assertEqual(fire.tile_class(unciv.Tile(base="Mountain", features=["Hill"])), "Mountain")  # never Hill

    def test_rates_by_class_from_the_great_fires_on_spanish_land(self):
        s = self.season([self.fire(1, 600, 7), self.fire(3, 800), self.fire(2, 400, 6), self.fire(0, 1000, 3),
                         self.fire(2, 700, 8, 2021), self.fire(4, 900)])
        by = {c["class"]: c for c in s["classes"]}
        # 500 ha and more: 5 fires; off Spanish land (foreign tile, sea tile) they count for nothing.
        self.assertEqual((s["great_fires"], s["on_spanish_tiles"], s["seasons"]), (5, 3.0, 2))
        self.assertEqual(s["per_season"], [4, 1])
        self.assertEqual({k: c["per_tile_season"] for k, c in by.items()}, {"Mountain": 0.5, "Hill": 0.5, "Land": 0.5})
        self.assertEqual({k: c["tiles"] for k, c in by.items()}, {"Mountain": 1, "Hill": 1, "Land": 1})
        self.assertAlmostEqual(sum(c["weight"] * c["tiles"] for c in s["classes"]), fire.UNIT, delta=len(fire.CLASSES))
        self.assertEqual(s["summer_share"], round((600 + 800 + 400 + 700 + 900) / 4400, 3))
        self.assertIsInstance(s["texts"]["event"], Text)

    def test_the_popup_counts_every_great_fire(self):
        """'about N a season' sits next to the count of all great fires, those off Spain's land tiles too."""
        s = self.season([self.fire(1, 600), self.fire(2, 600), self.fire(4, 600)])  # the last at sea
        self.assertEqual((s["great_fires"], s["on_spanish_tiles"], s["fires_per_season"]), (3, 2.0, 1.0))
        # 3 fires in 2 seasons: "almost two" a year, rounded as the popup says it (game_copy.approx).
        self.assertIn("arden de media casi dos grandes incendios al año", s["texts"]["event"]["es"])
        self.assertIn("Spain has almost two great fires a year on average", s["texts"]["event"]["en"])
        self.assertFalse(s["texts"]["event"]["es"].startswith("Verano"))  # the event fires in any season

    def test_a_fire_on_a_hill_counts_for_hill_only(self):
        s = self.season([self.fire(1, 600), self.fire(0, 600), self.fire(2, 600)])
        self.assertEqual([c["per_tile_season"] for c in s["classes"]], [0.5, 0.5, 0.5])
        s = self.season([self.fire(1, 600), self.fire(1, 600), self.fire(0, 600), self.fire(2, 600)])
        by = {c["class"]: c["per_tile_season"] for c in s["classes"]}
        self.assertEqual(by, {"Mountain": 0.5, "Hill": 1.0, "Land": 0.5})

    def test_bands_are_contiguous_and_their_chance_is_the_formula(self):
        bands = fire.bands()
        self.assertEqual([p for p, _, _ in bands], list(range(1, 101)))
        self.assertEqual(fire.chance(bands[0][1] - 1), 0)  # below the first band: no line, no chance
        self.assertEqual(fire.chance(0), 0)
        for (p, lo, hi), nxt in zip(bands, bands[1:] + [None]):
            formula = lambda x: round(100 * (1 - (1 - min(x, fire.UNIT) / fire.UNIT) ** fire.CHECK_TURNS))
            self.assertEqual(formula(lo), p)
            if nxt:
                self.assertEqual((formula(hi), nxt[1]), (p, hi + 1))
        self.assertIsNone(bands[-1][2])
        self.assertEqual(fire.chance(fire.UNIT), 100)

    def summary(self):
        return fire_summary()

    def test_global_uniques_evaluate_to_the_weighted_tiles(self):
        doc = fire.global_uniques_json(self.summary())
        w = fire.weights(self.summary())
        self.assertEqual(len(doc["uniques"]), 100)
        expr = re.compile(r"<when number of \[\[Owned \[Land\] Tiles\] \* (\d+) \+ \[Owned \[Hill\] Tiles\] \* (\d+)"
                          r" \+ \[Owned \[Mountain\] Tiles\] \* (\d+)\] (?:is between \[(\d+)\] and \[(\d+)\]|is more than \[(\d+)\])>")
        for line in doc["uniques"]:
            for part in (f"<every [{fire.CHECK_TURNS}] turns>", "<for [Major] Civilizations>", "<hidden from users>",
                         f"Triggers a [{fire.EVENT}] event <upon turn start>"):
                self.assertIn(part, line)
            land, hill, mountain, *_ = map(lambda g: int(g) if g else None, expr.search(line).groups())
            self.assertEqual((land, hill, mountain), (w["Land"], w["Hill"] - w["Land"], w["Mountain"] - w["Land"]))
        # Unciv counts Land over every land tile, hills and mountains too: the expression is Σ weight × tiles.
        land, hill, mountain = map(int, expr.search(doc["uniques"][0]).groups()[:3])
        for tiles in ({"Land": 7, "Hill": 0, "Mountain": 0}, {"Land": 24, "Hill": 6, "Mountain": 2}):
            unciv_value = land * sum(tiles.values()) + hill * tiles["Hill"] + mountain * tiles["Mountain"]
            self.assertEqual(unciv_value, fire.owned(tiles, w))
        p = int(re.search(r"<with \[(\d+)\]% chance>", doc["uniques"][-1]).group(1))
        self.assertEqual((p, "is more than" in doc["uniques"][-1]), (100, True))
        self.assertEqual(doc["civilopediaText"], [{"text": self.summary()["texts"]["pedia"]["en"]}])

    def test_one_brigades_choice_in_every_era_and_penalties_never_overlap(self):
        (event,) = fire.events_json(self.summary())
        pays = [c for c in event["choices"] if c["text"] == fire.TEXTS["pay"]["en"]]
        self.assertEqual(len(pays), len(fire.COSTS))
        for era_number, era in enumerate(unciv.ERAS):
            def available(choice):
                only = next(u for u in choice["uniques"] if u.startswith("Only available"))
                start = re.search(r"<starting from the \[(.+?)\]>", only)
                end = re.search(r"<before the \[(.+?)\]>", only)
                return ((not start or unciv.ERAS.index(start.group(1)) <= era_number)
                        and (not end or era_number < unciv.ERAS.index(end.group(1))))
            self.assertEqual(sum(map(available, pays)), 1, era)
        for choice, (_, _, gold) in zip(pays, fire.COSTS):
            # The engine's lines are hidden; the choice's own lines say the cost and the effect (DECISIONS E366).
            self.assertIn(f"Gain [-{gold}] [Gold] <(modified by game speed)> <hidden from users>", choice["uniques"])
            self.assertEqual([p["text"] for p in choice["civilopediaText"]],
                             [f"You pay {gold} gold, once (at Standard speed; more in slower games, less in faster ones).",
                              "The crews put it out before it does more damage."])
            only = next(u for u in choice["uniques"] if u.startswith("Only available"))
            # The bound is the cost, both scaled by speed: a civilization that pays never goes below zero gold.
            self.assertIn(f"<when above [{gold}] [Gold]>", only)
            self.assertIn("<(modified by game speed)>", only)
        burn = event["choices"][-1]
        self.assertEqual(fire.PENALTY_TURNS, fire.CHECK_TURNS)
        self.assertEqual(burn["uniques"], [f"[{fire.PENALTY_PCT}]% [Production] [in all cities] <for [{fire.CHECK_TURNS}] turns> "
                                           "<hidden from users>", unciv_events.due_in(fire.AFTERMATH_DUE, 1)])
        self.assertEqual(burn["civilopediaText"],
                         [{"text": f"It costs nothing, but all your cities get {fire.PENALTY_PCT}% production for "
                                   f"{fire.PENALTY_TURNS} turns."}])
        self.assertEqual(unciv_events.costs_by_era(fire.COSTS)["Ancient era"], fire.COSTS[0][2])

    def test_every_game_text_has_its_spanish_and_unciv_reads_it_back(self):
        summary = self.summary()
        (event,) = fire.events_json(summary)
        english = {event["text"], *(c["text"] for c in event["choices"]),
                   *(p["text"] for c in event["choices"] for p in c.get("civilopediaText", [])),
                   *(t["text"] for t in fire.global_uniques_json(summary)["civilopediaText"])}
        pairs = {t["en"]: t["es"] for t in summary["texts"].values()}
        self.assertLessEqual(english, set(pairs))
        for text in [*pairs, *pairs.values()]:
            self.assertIsNone(re.search(r"\d{4}", text), text)  # Unciv would write a year as 2.016
        self.assertEqual(unciv.properties(pairs).count("\n"), len(pairs))  # one line each: Unciv reads them all back

    def test_the_built_map_has_its_fire_season(self):
        f = built()["summary"]["fire_season"]
        self.assertEqual(f["threshold_ha"], fire.GREAT_FIRE_HA)
        self.assertEqual(sum(f["per_season"]), f["great_fires"])
        self.assertTrue(all(f["per_season"]))  # a great fire every season
        self.assertEqual(sum(c["tiles"] for c in f["classes"]), built()["summary"]["national_land_tiles"])
        self.assertAlmostEqual(sum(c["weight"] * c["tiles"] for c in f["classes"]), fire.UNIT, delta=fire.UNIT / 100)
        w = fire.weights(f)
        self.assertGreater(w["Hill"], w["Land"])
        self.assertGreater(w["Mountain"], w["Land"])

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fire.check(tmp), [])  # no Unciv map (the US): nothing to say
            doc = {"summary": {"fire_season": {"classes": [{"class": "Land", "tiles": 10, "weight": 10_200}],
                                               "unit": fire.UNIT, "great_fires": 3, "threshold_ha": 500, "fires_per_season": 1.0,
                                               "on_spanish_tiles": 2.9}}}
            (Path(tmp) / "unciv.json").write_text(json.dumps(doc))
            self.assertEqual(fire.check(tmp)[0][0], "FAIL")
            doc["summary"]["fire_season"]["classes"][0]["weight"] = 10_000
            (Path(tmp) / "unciv.json").write_text(json.dumps(doc))
            self.assertEqual(fire.check(tmp)[0][0], "PASS")


SCHEMAS = Path(__file__).parent / "fixtures" / "unciv-5.0.1"  # Unciv 5.0.1's own (NOTICE there)
JSON_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}


def schema_errors(value, schema: dict, base: Path, path: str = "$") -> list[str]:
    """Where `value` breaks a JSON schema, for the keywords Unciv's building schemas use: $ref (a file next to the
    schema, its siblings ignored as draft-07 says), type, properties, additionalProperties, required, items and
    uniqueItems."""
    if "$ref" in schema:
        ref = base / schema["$ref"]
        return schema_errors(value, json.loads(ref.read_text()), ref.parent, path)
    kind = schema.get("type")
    if kind and (not isinstance(value, JSON_TYPES[kind]) or (isinstance(value, bool) and kind != "boolean")):
        return [f"{path}: not {kind}"]
    errors = []
    if isinstance(value, dict):
        errors += [f"{path}: no {key}" for key in schema.get("required", []) if key not in value]
        for key, v in value.items():
            sub = schema.get("properties", {}).get(key, schema.get("additionalProperties", True))
            if sub is False:
                errors.append(f"{path}.{key}: not allowed")
            elif isinstance(sub, dict):
                errors += schema_errors(v, sub, base, f"{path}.{key}")
    if isinstance(value, list):
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) < len(value):
            errors.append(f"{path}: repeated items")
        for k, v in enumerate(value):
            errors += schema_errors(v, schema.get("items", {}), base, f"{path}[{k}]")
    return errors


class BuildableWondersTest(unittest.TestCase):
    """The Spanish wonders of the mod (pipeline/build/spain_unciv_wonders.py), as built into unciv.json and the zip."""

    HOMES = {"Galicia": {"Tower of Hercules", "Cathedral of Santiago de Compostela"},
             "Castilla y León": {"Aqueduct of Segovia"}, "Andalucía": {"Mosque-Cathedral of Cordoba", "Alhambra"},
             "Madrid": {"Monastery of El Escorial"}, "Cataluña (Catalunya)": {"Sagrada Família"},
             "Euskadi (País Vasco)": {"Guggenheim Museum Bilbao"}}
    PIG_SHA256 = "9518e357cb1d2278b748209705a75a5435cfa38eff573337dd73e82760aad9cc"  # before the icons were shared

    @classmethod
    def setUpClass(cls):
        cls.files = play.files(ES)
        cls.summary = built()["summary"]
        cls.entries = cls.summary["buildable_wonders"]
        cls.buildings = wonders.buildings_json(cls.entries)
        z = built_mod()
        folder = cls.summary["mod"]["name"]
        cls.read = staticmethod(lambda p: z.read(f"{folder}/{p}"))
        cls.names = z.namelist()

    def test_era_of_a_year(self):
        for year, era in ((-10000, "Ancient era"), (-501, "Ancient era"), (-500, "Classical era"), (499, "Classical era"),
                          (500, "Medieval era"), (1449, "Medieval era"), (1450, "Renaissance era"),
                          (1869, "Industrial era"), (1870, "Modern era"), (1945, "Atomic era"), (2000, "Information era")):
            self.assertEqual(wonders.era_of(year), era, year)
        with self.assertRaises(ValueError):
            wonders.era_of(-10001)
        eras = [era for _, era in wonders.ERA_FROM]
        self.assertEqual(eras, list(unciv.ERAS[:len(eras)]))  # Unciv's eras in order, up to the Information era
        self.assertEqual(set(wonders.ERA_NAMES), set(eras))

    def test_a_century_must_fit_one_era(self):
        self.assertEqual(wonders.years_of({"year": 801, "precision": wonders.CENTURY}), (801, 900))
        self.assertEqual(wonders.years_of({"year": 100, "precision": wonders.CENTURY}), (1, 100))
        self.assertEqual(wonders.years_of({"year": 1882, "precision": wonders.DAY}), (1882, 1882))
        with self.assertRaises(ValueError):  # the 15th century: Medieval to 1449, Renaissance from 1450
            wonders.date_era({"year": 1401, "precision": wonders.CENTURY})
        with self.assertRaises(ValueError):
            wonders.years_of({"year": 1990, "precision": 8})  # a decade: not written

    def test_each_model_is_of_its_wonders_era(self):
        self.assertEqual(len(self.entries), len(wonders.WONDERS))
        for w in self.entries:
            model = wonders.WONDERS[w["qid"]][2]
            first, last = wonders.years_of(w["inception"])
            self.assertEqual(wonders.era_of(first), wonders.era_of(last), w["qid"])
            self.assertEqual(wonders.era_of(first), wonders.MODELS[model]["era"], w["qid"])
            self.assertEqual(pick(w["era"], "en"), wonders.MODELS[model]["era"])
            self.assertEqual(w["cost_standard"], wonders.MODELS[model]["cost_standard"])

    def test_date_text(self):
        for (year, precision), es, en in (((100, 7), "siglo I", "1st century"), ((200, 7), "siglo II", "2nd century"),
                                          ((801, 7), "siglo IX", "9th century"), ((1882, 11), "1882", "1882"),
                                          ((1563, 9), "1563", "1563"), ((1101, 7), "siglo XII", "12th century"),
                                          ((2001, 7), "siglo XXI", "21st century")):
            self.assertEqual(wonders.date_text({"year": year, "precision": precision}), {"es": es, "en": en})

    def test_names_are_wikidata_labels_or_aliases(self):
        from pipeline.sources.es import wikidata_maravillas as wm
        fixture = Path(__file__).parent / "fixtures" / "wikidata_maravillas" / wm.FILE
        items = wm.items(json.loads(fixture.read_text())["results"]["bindings"])
        for q, item in items.items():
            en, es, _, _ = wonders.WONDERS[q]
            self.assertEqual(wonders.name_checked(item, q, "en", en), en)
            self.assertEqual(wonders.name_checked(item, q, "es", es), es)
        with self.assertRaisesRegex(RuntimeError, "no longer names it"):
            wonders.name_checked(items["Q245151"], "Q245151", "en", "Lighthouse of Hercules")
        for w in self.entries:
            en, es, _, _ = wonders.WONDERS[w["qid"]]
            self.assertEqual((pick(w["name"], "es"), pick(w["name"], "en")), (es, en))

    def test_buildings_json_is_valid_for_unciv(self):
        schema = json.loads((SCHEMAS / "Buildings.schema.json").read_text())
        self.assertEqual(schema_errors(self.buildings, schema, SCHEMAS), [])
        bad = [{**self.buildings[0], "quotes": "x"}, {"isWonder": True}, {**self.buildings[0], "cost": "185"},
               {**self.buildings[0], "civilopediaText": [{"text": 5, "link": "Wonder/Petra"}]}]
        self.assertEqual(len(schema_errors(bad, schema, SCHEMAS)), 4)  # the validator does catch what Unciv refuses

    def test_new_wonders_with_new_names(self):
        names = [b["name"] for b in self.buildings]
        self.assertEqual(len(names), len(wonders.WONDERS) - 1)  # all but Unciv's own Alhambra
        self.assertEqual(len(set(names)), len(names))
        self.assertFalse(set(names) & wonders.BASE_WONDERS)
        self.assertIn(wonders.WONDERS[wonders.ALHAMBRA][0], wonders.BASE_WONDERS)
        self.assertTrue(all(b["isWonder"] for b in self.buildings))

    def test_fields_are_the_models_but_the_aqueducts_free_building(self):
        by_name = {b["name"]: b for b in self.buildings}
        for q, (en, _, model, swap) in wonders.WONDERS.items():
            if q == wonders.ALHAMBRA:
                continue
            b = {k: v for k, v in by_name[en].items() if k not in ("name", "civilopediaText", "quote")}
            fields = wonders.MODELS[model]["fields"]
            if swap:
                self.assertEqual(swap, ("Garden", "Aqueduct"))
                self.assertEqual(b["uniques"], ["Gain a free [Aqueduct] [in this city]"])
                b["uniques"] = fields["uniques"]
            self.assertEqual(b, fields, en)
            self.assertEqual(by_name[en]["quote"], pick(wonders.QUOTES[q], "en"))  # ours, never the model's
        self.assertEqual({b["name"] for b in self.buildings if "cost" in b}, {"Tower of Hercules"})
        self.assertEqual(by_name["Tower of Hercules"]["cost"], 185)

    def test_civilopedia_lines(self):
        for b, w in zip(self.buildings, [w for w in self.entries if not w["base"]], strict=True):
            lines = b["civilopediaText"]
            self.assertEqual([line["text"] for line in lines], [pick(t, "en") for t in w["texts"]["pedia"]])
            self.assertEqual(lines[0]["link"], f"https://www.wikidata.org/wiki/{w['qid']}")
            self.assertEqual(lines[1]["link"], f"Wonder/{wonders.WONDERS[w['qid']][2]}")
            self.assertTrue(all("link" not in line for line in lines[2:]))
            self.assertIn(w["municipality"], lines[0]["text"])
            self.assertIn(pick(w["date"], "en"), lines[0]["text"])
            # One name for the community in both lines: the nation the player picks.
            self.assertTrue(lines[0]["text"].startswith(f"It stands in {w['municipality']}, in {w['nation']}."))
            self.assertIn("Era, technology, cost and effects are a game convention", lines[1]["text"])
            self.assertEqual(lines[2]["text"], f"{w['nation']} builds it 20% faster: it stands on its land.")
            four = {"Aqueduct of Segovia", "Mosque-Cathedral of Cordoba"}
            self.assertEqual(len(lines), 4 if b["name"] in four else 3, b["name"])
        self.assertEqual(next(w for w in self.entries if w["base"])["texts"], {"pedia": []})

    def test_civilopedia_lines_name_the_model_with_its_article(self):
        pedia = {w["qid"]: w["texts"]["pedia"] for w in self.entries}
        for lines in pedia.values():
            for line in lines:
                self.assertNotIn("los de El ", line["es"])  # San Lorenzo de El Escorial is a place's own name
                self.assertNotIn("of The ", line["en"])
        lighthouse, aqueduct, mosque = pedia["Q245151"], pedia["Q244947"], pedia["Q33200"]
        self.assertIn("los del Gran Faro,", lighthouse[1]["es"])
        self.assertIn("those of the Great Lighthouse,", lighthouse[1]["en"])
        self.assertIn("los de la Gran Mezquita de Djenné,", mosque[1]["es"])
        self.assertIn("those of the Great Mosque of Djenne,", mosque[1]["en"])
        self.assertEqual(mosque[3], {"es": "Como su modelo, solo se puede construir en una partida con religión.",
                                     "en": "Like its model, it can only be built in a game with religion."})
        self.assertEqual(aqueduct[3], {"es": "Da un Acueducto gratis; su modelo, los Jardines Colgantes, dan un Jardín.",
                                       "en": "It gives an Aqueduct for free; its model, the Hanging Gardens, give a Garden."})
        self.assertEqual(wonders.of_the(wonders.tr("el Palacio Prohibido", "the Forbidden Palace")),
                         {"es": "del Palacio Prohibido", "en": "the Forbidden Palace"})

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(wonders.check(tmp), [])  # no Unciv map (the US): nothing to say
            write = lambda entries: (Path(tmp) / "unciv.json").write_text(
                json.dumps({"summary": {"buildable_wonders": entries}}, ensure_ascii=False))
            write(self.entries)
            (level, message), = wonders.check(tmp)
            self.assertEqual(level, "PASS", message)
            self.assertIn("7 new and 1 of Unciv's own", message)
            self.assertIn("Galicia 2", message)
            self.assertIn("Andalucía 2", message)
            self.assertIn("eras 2 Classical era, 2 Medieval era,", message)
            late = [dict(w, inception={"year": 1100, "precision": wonders.YEAR}) if w["qid"] == "Q245151" else w
                    for w in self.entries]
            write(late)
            (level, message), = wonders.check(tmp)
            self.assertEqual(level, "FAIL")
            self.assertIn("Tower of Hercules: from the Medieval era", message)
            with mock.patch.dict(wonders.WONDERS, {"Q245151": ("Petra", "Petra", "The Great Lighthouse", None)}):
                write(self.entries)
                self.assertIn("Petra would replace", wonders.check(tmp)[0][1])
            write([])
            self.assertEqual(wonders.check(tmp)[0][0], "FAIL")

    def test_home_bonus_where_each_monument_stands(self):
        homes: dict[str, set] = {}
        for w in self.entries:
            homes.setdefault(w["nation"], set()).add(pick(w["name"], "en"))
            self.assertEqual(spain_unciv.COMMUNITY_NATIONS[w["community"]][0], w["nation"])
        self.assertEqual(homes, self.HOMES)
        self.assertEqual({w["qid"]: w["municipality"] for w in self.entries},
                         {"Q245151": "A Coruña", "Q244947": "Segovia", "Q33200": "Córdoba",
                          "Q205136": "Santiago de Compostela", "Q28471": "San Lorenzo de El Escorial",
                          "Q48435": "Barcelona", "Q179199": "Bilbao", "Q47476": "Granada"})
        nations = {n["name"]: n for n in json.loads(self.read("jsons/Nations.json"))}
        for name, nation in nations.items():
            bonus = [u for u in nation.get("uniques", []) if "Production when constructing" in u]
            self.assertEqual(bonus, [f"[+20]% Production when constructing [{w}] wonders [in all cities]"
                                     for w in (pick(e["name"], "en") for e in self.entries) if w in self.HOMES.get(name, ())],
                             name)

    def test_icons_in_the_zip_and_its_atlas(self):
        icons = [f"BuildingIcons/{b['name']}" for b in self.buildings]
        atlas = self.read("game.atlas").decode("utf-8")
        regions = [line for line in atlas.splitlines() if "/" in line and ":" not in line]
        for icon in icons:
            self.assertIn(f"{self.summary['mod']['name']}/Images/{icon}.png", self.names)
            self.assertIn(icon, regions)
        self.assertIn("size: 1024, 1024", atlas)  # one page: the icons of the wonders, buildings and improvements
        from pipeline.core import png
        for w in self.entries:
            if w["base"]:
                continue
            px = play.building_icon(*wonders.ICONS[w["qid"]])
            alpha = px[3::4]
            self.assertEqual(alpha[0], 0)  # transparent around it
            self.assertGreater(sum(a == 255 for a in alpha), 1500, w["qid"])  # a solid silhouette
        aqueduct = play.building_icon(*wonders.ICONS["Q244947"])
        self.assertEqual(aqueduct[4 * (unciv.ICON_PX * 85 + 19) + 3], 0)  # open under an arch
        self.assertEqual(png.decode(png.encode(unciv.ICON_PX, unciv.ICON_PX, aqueduct, channels=4))[:2],
                         (unciv.ICON_PX, unciv.ICON_PX))

    def test_the_pig_did_not_change(self):
        import hashlib
        self.assertEqual(hashlib.sha256(play.pig_icon()).hexdigest(), self.PIG_SHA256)

    def test_spanish_names_and_civilopedia_once(self):
        lines = self.read("jsons/translations/Spanish.properties").decode("utf-8").splitlines()
        for w in self.entries:
            if w["base"]:
                self.assertFalse(any(line.startswith("Alhambra = ") for line in lines))
                continue
            for text in (w["name"], *w["texts"]["pedia"]):
                en, es = pick(text, "en"), pick(text, "es")
                for line in property_lines(en, es):
                    self.assertEqual(lines.count(line), 1, line)
                self.assertFalse(any(b in es + en for b in unciv.PLACEHOLDERS))

    def test_readme_and_pages_show_the_table_and_the_two_left_out(self):
        z = built_mod()
        readme = z.read(f"{self.summary['mod']['name']}/README.md").decode("utf-8")
        words = {"es": ("Maravillas", "La Alhambra ya viene en Unciv", "El AVE se queda fuera", "Es la de Unciv"),
                 "en": ("Wonders", "The Alhambra already ships with Unciv", "The AVE is left out", "Unciv's own")}
        for lang in ("es", "en"):
            html = page_text(self.files[play.PAGES[lang]]())
            for needle in (*words[lang], play.era_rule(lang)):
                self.assertIn(escape(needle), html)
                self.assertIn(needle, readme)
            self.assertIn(f'src="{play.WONDER_SHOT[lang][0]}"', html)
            for row in play.wonder_rows(self.summary, lang):
                self.assertIn(f"| {' | '.join(row)} |", readme)
                self.assertIn("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row[:-1])
                              + f"<td class=n>{row[-1]}</td></tr>", html)
            self.assertLess(html.index(f"<h2>{words[lang][0]}</h2>"),
                            html.index({"es": "<h2>Temporada de incendios</h2>", "en": "<h2>Fire season</h2>"}[lang]))
        self.assertIn("1250", readme)
        self.assertIn("siglo IX", readme)
        self.assertIn("9th century", readme)


class NationRulesTest(unittest.TestCase):
    """The rules that pick a nation's start bias, unique resource and starting tile (pipeline/build/spain_unciv.py)."""

    def test_start_bias_is_the_most_over_represented_terrain_on_enough_land(self):
        spain = Counter({"Plains": 60, "Forest": 20, "Coast": 20, "Hill": 10})
        # Forest: 40 % of its land, twice Spain's share; Hill is rarer still in Spain but on 20 % only.
        self.assertEqual(spain_unciv.start_bias(Counter({"Plains": 5, "Forest": 4, "Hill": 2}), 10, spain, 100), "Forest")
        self.assertIsNone(spain_unciv.start_bias(Counter({"Plains": 6, "Hill": 2}), 10, spain, 100))  # Plains: lift 1

    def test_unique_resource_prefers_enough_tiles_then_the_highest_lift(self):
        totals = Counter({"Wine": 100, "Copper": 4, "Salt": 10})
        held = Counter({"Wine": 10, "Copper": 1, "Salt": 2})
        self.assertEqual(spain_unciv.unique_resource(held, totals, 0.05), "Salt")  # Copper's 1 tile is not enough
        self.assertEqual(spain_unciv.unique_resource(Counter({"Copper": 1, "Wine": 1}), totals, 0.05), "Copper")
        self.assertIsNone(spain_unciv.unique_resource(Counter(), totals, 0.05))

    def test_a_seat_too_close_to_a_larger_start_moves_to_its_own_nearest_free_tile(self):
        grid = unciv.Grid(25.0, 12, 9, (150.0, 112.0))
        tiles = [unciv.Tile(base="Plains") for _ in grid.tiles]
        a = grid.locate(150.0, 112.0)
        b = grid.ring(a)[0]
        of_tile = {t: "A" for t in range(len(tiles))} | {t: "B" for t in range(len(tiles)) if grid.center(t)[0] > 175}
        placed = spain_unciv.seat_starts(grid, tiles, of_tile, [("A", *grid.center(a)), ("B", *grid.center(b))])
        self.assertEqual(placed["A"], (a, 0))
        tb, off = placed["B"]
        self.assertEqual(of_tile[tb], "B")
        self.assertEqual(spain_unciv.distance(grid, a, tb), spain_unciv.MIN_SEAT_GAP)
        self.assertEqual(off, spain_unciv.distance(grid, tb, b))

    def test_a_sea_tile_belongs_to_the_land_around_it_not_to_other_sea(self):
        # One land tile of community 12 in a sea: only its ring of coast is 12's; the open sea is no one's.
        world = fine_world()
        fine = HexGrid(**world["grid"])
        grid = unciv.Grid.covering(fine, 25.0)
        t = grid.locate(world["width"] / 2, world["height"] / 2)
        set_land(world, unciv.resample(world, grid)[t].cells, owner=0)
        world["states"] = [{"fips": "15"}]  # A Coruña: Galicia
        tiles = unciv.resample(world, grid)
        unciv.terrain(world, grid, tiles)
        of_tile = spain_unciv.tile_communities(world, grid, fine, tiles)
        self.assertEqual(set(of_tile), {t, *grid.ring(t)})
        self.assertEqual(set(of_tile.values()), {"12"})


class NationsTest(unittest.TestCase):
    """The nations of unciv.json as built, and the mod's Nations.json and translation made of them."""

    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.summary = cls.doc["summary"]
        cls.nations = cls.summary["nations"]
        cls.grid = grid_of(cls.summary)
        cls.tiles = unciv.tiles_from_map(cls.doc["map"])
        z = built_mod()
        folder = cls.summary["mod"]["name"]
        cls.nations_json = json.loads(z.read(f"{folder}/jsons/Nations.json"))
        cls.spanish = z.read(f"{folder}/jsons/translations/Spanish.properties").decode("utf-8")

    def test_the_communities_are_civilizations_and_the_cities_city_states(self):
        from pipeline.sources.es.provinces import COMMUNITIES
        self.assertEqual({n["code"] for n in self.nations}, set(COMMUNITIES))
        self.assertEqual({n["code"] for n in self.nations if n["city_state"]}, {"18", "19"})
        self.assertEqual(len({n["name"] for n in self.nations}), len(self.nations))
        for n in self.nations:
            self.assertNotIn("/", n["name"])  # the name is a file name in Images/
        by_name = {n["name"]: n for n in self.nations_json}
        self.assertEqual(by_name["Ceuta"]["cityStateType"], "Maritime")
        self.assertEqual(by_name["Euskadi (País Vasco)"]["leaderName"], "Lendakari")  # LO 3/1979 art. 24.1

    def test_every_nation_starts_at_its_seat_far_enough_from_the_others(self):
        by_pos = {p: i for i, p in enumerate(self.grid.positions)}
        starts = self.doc["map"]["startingLocations"]
        self.assertEqual([s["nation"] for s in starts], [n["name"] for n in self.nations])
        idx = []
        for s, n in zip(starts, self.nations):
            self.assertEqual(s["usage"], "Normal" if n["city_state"] else "Human")
            t = by_pos[(s["position"]["x"], s["position"]["y"])]
            self.assertTrue(self.tiles[t].passable_land, n["name"])
            idx.append(t)
        for i, a in enumerate(idx):
            for b in idx[i + 1:]:
                self.assertGreaterEqual(spain_unciv.distance(self.grid, a, b), spain_unciv.MIN_SEAT_GAP)
        moved = {n["name"]: n["start_off_seat"] for n in self.nations if n["start_off_seat"]}
        self.assertEqual(set(moved), {"Castilla-La Mancha", "La Rioja"})  # Toledo by Madrid, Logroño by Vitoria
        self.assertTrue(all(0 < v < spain_unciv.MIN_SEAT_GAP for v in moved.values()))

    @unittest.skipUnless(has_interim("ine_padron", "siane"), "no interim data")
    def test_cities_are_the_seat_then_the_most_populous_municipalities(self):
        padron = json.loads((ES_INTERIM / "ine_padron.json").read_text(encoding="utf-8"))["data"]
        year = spain_unciv.padron_year(padron)
        siane = json.loads((ES_INTERIM / "siane.json").read_text(encoding="utf-8"))["data"]
        from pipeline.sources.es.provinces import COMMUNITY_OF
        code_of = {(COMMUNITY_OF[m["geoid"][:2]], m["name"]): m["geoid"] for m in siane["municipalities"]}
        firsts = {n["name"]: n["cities"][0] for n in self.nations}
        self.assertEqual(firsts["Canarias"], "Las Palmas de Gran Canaria")
        self.assertEqual(firsts["Euskadi (País Vasco)"], "Vitoria-Gasteiz")
        self.assertEqual(firsts["Galicia"], "Santiago de Compostela")
        self.assertEqual(firsts["Castilla y León"], "Valladolid")
        for n in self.nations:
            if n["city_state"]:
                self.assertEqual(n["cities"], [n["name"]])
                continue
            self.assertEqual(len(n["cities"]), spain_unciv.CITY_NAMES)
            self.assertEqual(code_of[n["code"], n["cities"][0]], n["seat"])
            pops = [padron["municipalities"][code_of[n["code"], c]]["pop"][year] for c in n["cities"][1:]]
            self.assertEqual(pops, sorted(pops, reverse=True), n["name"])

    def test_bias_unique_and_texts(self):
        for n, j in zip(self.nations, self.nations_json):
            self.assertEqual(j["name"], n["name"])
            if n["city_state"]:
                continue
            self.assertIn(n["resource"], unciv.RESOURCES)
            extra = (["[+10]% growth [in all cities]"] if "longevity" in n else []) + (
                ["[+1 Happiness] [in all cities]"] if "wellbeing" in n else []) + (
                ["[+10]% [Science] [in all cities]"] if "invention" in n else []) + list(
                wonders.home_uniques(self.summary["buildable_wonders"], n["name"])) + (
                ["Mediterranean shore <hidden from users>"] if n["code"] in ("01", "04", "09", "10", "14") else [])
            self.assertEqual(j["uniques"], [unciv.NATION_UNIQUE.format(resource=n["resource"]), *extra])
            self.assertLessEqual(n["resource_tiles"], n["resource_map_tiles"])
            self.assertTrue(n["start_bias"] is None or n["start_bias"] in spain_unciv.BIAS_TERRAINS)
            self.assertTrue(pick(n["leader"], "es").startswith("Presidencia") or n["code"] == "16", n["name"])
            en, es = (play.nation_texts(self.summary, n, lang) for lang in ("en", "es"))
            for key, field in ((j["leaderName"], "leader"), (j["uniqueName"], "unique_name"), (j["startIntroPart1"], "intro")):
                self.assertEqual(key, en[field])
                if es[field] != key:  # every English text has its Spanish line, unless it is the same ("Lendakari")
                    self.assertIn(f"{key} = {es[field]}\n", self.spanish)
        self.assertIn("Tierra de vino", self.spanish)

    @unittest.skipUnless(has_interim("ine_padron"), "no interim data")
    def test_municipalities_are_those_of_the_last_padron(self):
        # The Padrón's series keeps the codes of merged municipalities (Cerdedo and Cotobade, Cesuras and Oza dos Ríos
        # in Galicia) without a population in its last year: they are not counted.
        padron = json.loads((ES_INTERIM / "ine_padron.json").read_text(encoding="utf-8"))["data"]
        year = spain_unciv.padron_year(padron)
        live = [m for m in padron["municipalities"].values() if m["pop"].get(year) is not None]
        cities = sum(len(spain_unciv.community_municipalities(padron, n["code"])) for n in self.nations if n["city_state"])
        self.assertEqual(sum(n.get("municipalities", 0) for n in self.nations) + cities, len(live))
        by_name = {n["name"]: n for n in self.nations}
        self.assertEqual(by_name["Galicia"]["municipalities"], 313)
        self.assertEqual(sum(n.get("population", 0) for n in self.nations) + sum(
            spain_unciv.population(m, year) for n in self.nations if n["city_state"]
            for m in spain_unciv.community_municipalities(padron, n["code"]).values()),
            sum(spain_unciv.population(m, year) for m in live))

    def test_the_texts_say_where_a_moved_nation_starts_and_when_its_resource_shows(self):
        by_name = {n["name"]: n for n in self.nations}
        clm, rioja, cyl = by_name["Castilla-La Mancha"], by_name["La Rioja"], by_name["Castilla y León"]
        # The intro (a popup) says only that it starts by its seat; the page's cell says how far.
        self.assertIn("Empiezas junto a Toledo.", play.nation_texts(self.summary, clm, "es")["intro"])
        self.assertIn("You start right by Logroño.", play.nation_texts(self.summary, rioja, "en")["intro"])
        self.assertEqual(play.nation_texts(self.summary, rioja, "es")["starts_in"], "Logroño (a 2 casillas)")
        self.assertEqual(play.nation_texts(self.summary, by_name["Galicia"], "es")["starts_in"], "Santiago de Compostela")
        asturias = by_name["Asturias"]
        self.assertEqual(asturias["resource"], "Coal")  # dormant until Industrialization: the texts say so
        self.assertIn("hasta que descubres Industrialización", play.nation_texts(self.summary, asturias, "es")["intro"])
        self.assertIn("revealed by Industrialization", play.nation_texts(self.summary, asturias, "en")["advantage"])
        self.assertNotIn("revealed", play.nation_texts(self.summary, cyl, "en")["advantage"])  # sheep: always seen
        self.assertNotIn("revealed", play.nation_texts(self.summary, by_name["Canarias"], "en")["advantage"])

    @unittest.skipUnless(has_interim("ine_censo_edad", "ine_esperanza_vida"), "no interim data")
    def test_only_the_community_with_the_highest_oldest_old_index_has_the_longevity_unique(self):
        from pipeline.sources.es.provinces import COMMUNITY_OF

        ages = json.loads((ES_INTERIM / "ine_censo_edad.json").read_text(encoding="utf-8"))["data"]
        index = spain_unciv.longevity_index(ages["provinces"])
        self.assertEqual(set(index), set(spain_unciv.COMMUNITY_NATIONS))  # majors only: no Ceuta or Melilla
        cyl_provinces = [c for p, c in ages["provinces"].items() if COMMUNITY_OF[p] == "07"]
        old = sum(spain_unciv.ages_from(c, 65) for c in cyl_provinces)
        self.assertAlmostEqual(index["07"], sum(spain_unciv.ages_from(c, 85) for c in cyl_provinces) / old)
        longest = self.summary["longevity"]
        self.assertEqual((longest["code"], longest["name"]), ("07", "Castilla y León"))
        self.assertEqual(longest["code"], max(index, key=index.get))
        self.assertGreater(longest["index"], longest["spain"])
        self.assertEqual(longest["e65_top"]["name"], "Madrid")  # life expectancy at 65 picks another community
        at65 = json.loads((ES_INTERIM / "ine_esperanza_vida.json").read_text(encoding="utf-8"))
        self.assertEqual(longest["e65_top"]["year"], at65["data"]["at65"]["year"], "the year of the lenses")
        self.assertTrue(longest["provisional"])  # the 2026 census by age is provisional until May 2027
        with_trait = [j["name"] for j in self.nations_json if "[+10]% growth [in all cities]" in j.get("uniques", [])]
        self.assertEqual(with_trait, ["Castilla y León"])
        self.assertEqual([n["name"] for n in self.nations if "longevity" in n], ["Castilla y León"])
        cyl = next(n for n in self.nations if n["code"] == "07")
        for lang, needle in (("es", "tus ciudades crecen más rápido"), ("en", "your cities grow faster")):
            t = play.nation_texts(self.summary, cyl, lang)
            self.assertIn(needle, t["intro"])
            self.assertIn(play.longevity_fields(cyl["longevity"], lang)["index"], t["advantage"])
        self.assertIn("Tierra de ovejas y de longevidad", self.spanish)

    def test_the_inventive_trait_goes_to_the_communities_patentes_json_names(self):
        # spain_patentes.trait is the only place the rule runs (E581); the mod takes its `above`
        patentes = json.loads((ES.web_data_dir / "patentes.json").read_text(encoding="utf-8"))["trait"]
        inventive = self.summary["invention"]
        self.assertEqual(inventive["above"], [c for c in patentes["above"] if c in spain_unciv.COMMUNITY_NATIONS])
        self.assertEqual(inventive["spain_rate"], patentes["spain_rate"])
        self.assertEqual(set(inventive["communities"]), set(spain_unciv.COMMUNITY_NATIONS))  # no Ceuta or Melilla
        unique = unciv.INVENTION_UNIQUE.format(n=unciv.INVENTION_SCIENCE)
        self.assertEqual(unique, "[+10]% [Science] [in all cities]")
        names = {inventive["communities"][c]["name"] for c in inventive["above"]}
        self.assertTrue(names)
        self.assertEqual({j["name"] for j in self.nations_json if unique in j.get("uniques", [])}, names)
        self.assertEqual({n["name"] for n in self.nations if "invention" in n}, names)
        for n in self.nations:
            if "invention" not in n:
                continue
            self.assertGreater(n["invention"]["lower"], n["invention"]["spain"])
            en, es = (play.nation_texts(self.summary, n, lang) for lang in ("en", "es"))
            self.assertIn("your cities get more science", en["intro"])
            self.assertIn("tus ciudades sacan más ciencia", es["intro"])
            self.assertIn(play.invention_fields(n["invention"], "es")["rate"], es["advantage"])
            self.assertIn(f"{en['unique_name']} = {es['unique_name']}\n", self.spanish)
            self.assertIn(f"{en['intro']} = {es['intro']}\n", self.spanish)
            self.assertEqual(popup_problems(es["intro"], "es"), [])
        if {"15"} <= set(inventive["above"]):  # Navarra also has the wellbeing trait: the name lists both
            navarra = next(n for n in self.nations if n["code"] == "15")
            if "wellbeing" in navarra:
                self.assertTrue(play.nation_texts(self.summary, navarra, "es")["unique_name"].endswith(
                    ", de bienestar y de inventiva"))
                self.assertTrue(play.nation_texts(self.summary, navarra, "en")["unique_name"].endswith(
                    ", Wellbeing and Invention"))
        for lang, row in (("es", "<tr><td>Inventiva</td>"), ("en", "<tr><td>Invention</td>")):
            html = play.files(ES)[play.PAGES[lang]]().decode("utf-8")
            self.assertIn(row, html)
            self.assertIn(escape(play.invention_list(self.summary, lang)), html)
        z = built_mod()
        readme = z.read(f"{self.summary['mod']['name']}/README.md").decode("utf-8")
        for lang in ("es", "en"):
            self.assertIn(play.invention_list(self.summary, lang), readme)

    def test_one_trait_keeps_the_name_it_had(self):
        # the list of trait words gives the names the mod had before the third trait
        # a synthetic one-trait nation: Castilla y León with longevity alone, whatever traits the built mod gives it
        cyl = next(n for n in self.nations if n["code"] == "07")
        self.assertIn("longevity", cyl)
        one = {k: v for k, v in cyl.items() if k not in play.TRAIT_FIELDS or k == "longevity"}
        for lang, words in (("es", "Tierra de ovejas y de longevidad"), ("en", "Land of Sheep and Long Life")):
            self.assertEqual(play.nation_texts(self.summary, one, lang)["unique_name"], words)

    def test_editorial_picks_are_held_and_said(self):
        by_code = {n["code"]: n for n in self.nations}
        for code, resource in spain_unciv.UNIQUE_PICKS.items():
            n = by_code[code]
            self.assertEqual((n["resource"], n["resource_editorial"]), (resource, True))
            self.assertGreater(n["resource_tiles"], 0, n["name"])
        self.assertFalse(by_code["08"]["resource_editorial"])  # Castilla-La Mancha keeps the rule's wine
        es = play.unique_fallback(self.summary, "es")
        self.assertIn("elegido a mano en", es)
        self.assertIn("Galicia (", es)
        self.assertNotIn("Galicia", es.split("entre todos")[-1])  # a picked nation is not listed as a fallback

    def test_terrain_and_technology_names_are_unciv_s_own(self):
        # Unciv 5.0.1, android/assets/jsons/translations/Spanish.properties: what its nation picker shows.
        spanish = {"Coast": "Costa", "Hill": "Colinas", "Mountain": "Montaña", "Forest": "Bosque", "Marsh": "Pantano",
                   "Grassland": "Pradera", "Plains": "Sabana", "Desert": "Desierto", "Tundra": "Tundra"}
        techs = {"Animal Husbandry": "Ganadería", "Iron Working": "Trabajo del hierro",
                 "Industrialization": "Industrialización", "Biology": "Biología", "Electricity": "Electricidad",
                 "Atomic Theory": "Teoría atómica"}
        es, en = play.nation_templates("es"), play.nation_templates("en")
        self.assertEqual(es["terrains"], spanish)
        self.assertEqual(en["terrains"], {t: t for t in spain_unciv.BIAS_TERRAINS})
        self.assertEqual(es["techs"], techs)
        self.assertEqual(en["techs"], {t: t for t in techs})
        self.assertEqual(set(techs), set(unciv.REVEALED_BY.values()))

    def test_colours_contrast_as_unciv_asks_and_no_two_nations_share_both(self):
        pairs = [(tuple(n["outer"]), tuple(n["inner"])) for n in self.nations]
        self.assertEqual(len(set(pairs)), len(pairs))
        for outer, inner in pairs:
            self.assertGreaterEqual(spain_flags.contrast(outer, inner), 3)  # RulesetValidator.checkContrasts

    def test_flag_images(self):
        n = unciv.ICON_PX
        for nation in self.nations:
            portrait, icon = play.flag_images(nation)
            self.assertEqual((len(portrait), len(icon)), (4 * n * n, 4 * n * n))
            self.assertEqual((portrait[3], icon[3]), (0, 0))  # outside the disc
            middle = 4 * (n * (n // 2) + n // 2)
            self.assertEqual(portrait[middle + 3], 255)
            if not nation["city_state"]:  # the icon shows the inner colour's part of the flag
                self.assertTrue(any(icon[k] for k in range(3, len(icon), 4)), nation["name"])
        galicia = next(x for x in self.nations if x["name"] == "Galicia")
        portrait, _ = play.flag_images(galicia)
        centre = 4 * (n * (n // 2) + n // 2)
        self.assertEqual(tuple(portrait[centre:centre + 3]), spain_flags.CELESTE)  # the band crosses the centre


class FormatHelpersTest(unittest.TestCase):
    def test_nation_json(self):
        major = unciv.nation_json("Galicia", (1, 2, 3), (4, 5, 6), ["Santiago"], leader="President", start_bias="Forest",
                                  unique_name="Land of Iron", resource="Iron", intro="Hola")
        self.assertEqual((major["startBias"], major["uniques"]), (["Forest"], ["[+1 Food, +1 Production, +1 Gold] from [Iron] tiles [in all cities]"]))
        longevity = unciv.nation_json("Castilla y León", (1, 2, 3), (4, 5, 6), ["Valladolid"], resource="Sheep",
                                      extra_uniques=(unciv.LONGEVITY_UNIQUE.format(n=unciv.LONGEVITY_GROWTH),))
        self.assertEqual(longevity["uniques"][1], "[+10]% growth [in all cities]")
        cs = unciv.nation_json("Ceuta", (0, 0, 0), (255, 255, 255), ["Ceuta"], city_state_type="Maritime")
        self.assertEqual(set(cs), {"name", "cityStateType", "outerColor", "innerColor", "cities"})

    def test_properties(self):
        self.assertEqual(unciv.properties({"Land of Iron": "Tierra de hierro", "a\nb": "c\nd"}),
                         "Land of Iron = Tierra de hierro\na\\nb = c\\nd\n")
        for bad in ({"[x] of y": "z"}, {"a = b": "z"}, {"a {b}": "c"}, {"# a": "b"}, {" ": "b"}, {"a": "b [c]"}):
            with self.assertRaises(ValueError):
                unciv.properties(bad)

    def test_contrast(self):
        self.assertAlmostEqual(spain_flags.contrast((0, 0, 0), (255, 255, 255)), 21)
        self.assertAlmostEqual(spain_flags.contrast((1, 2, 3), (1, 2, 3)), 1)

    def test_atlas_packs_every_image(self):
        images = {f"NationIcons/{k}": bytes(4 * unciv.ICON_PX ** 2) for k in range(12)}
        out = play.icon_atlas(images)
        text = out["game.atlas"].decode("utf-8")
        self.assertIn("size: 1024, 256", text)
        self.assertEqual(sum(line.startswith("NationIcons/") for line in text.splitlines()), 12)



class BdminPositionTest(unittest.TestCase):
    def test_the_geometry_not_the_utm_fields(self):
        # BDMIN's X and Y are sometimes UTM metres (Salave); the geometry asked for in WGS84 is right.
        import tempfile
        from pathlib import Path
        from pipeline.sources.es.mines import IgmeMinas

        feature = {"attributes": {"Codigo_indicio": "0010009", "Nombre_mina": "Salave", "Municipio": "Tapia de Casariego",
                                  "Provincia": "ASTURIAS", "Sustancia": " Oro", "Tamaño_indicio": "grande",
                                  "X": 668599.97427368, "Y": 4825949.9889806},
                   "geometry": {"x": -6.912208999999962, "y": 43.56745100000006}}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "bdmin_yacimientos_0.json").write_text(json.dumps({"features": [feature]}))
            with mock.patch.object(IgmeMinas, "raw_dir", Path(d)):
                (deposit,), files = IgmeMinas().deposits("bdmin_yacimientos")
        self.assertEqual((deposit["lon"], deposit["lat"]), (-6.912209, 43.567451))
        self.assertEqual(files, ["bdmin_yacimientos_0.json"])


class GrainSiloTest(unittest.TestCase):
    """The grain silo of the mod (pipeline/build/spain_unciv_silos.py), as built into unciv.json and the zip."""

    @classmethod
    def setUpClass(cls):
        cls.files = play.files(ES)
        cls.summary = built()["summary"]
        cls.silo = cls.summary["grain_silo"]
        cls.building = silos.building_json(cls.silo)
        z = built_mod()
        folder = cls.summary["mod"]["name"]
        cls.read = staticmethod(lambda p: z.read(f"{folder}/{p}"))
        cls.names = z.namelist()

    def test_a_new_name_and_base_requirements(self):
        self.assertEqual(self.building["name"], "Grain silo")
        self.assertNotIn(self.building["name"], silos.BASE_BUILDINGS | wonders.BASE_WONDERS)
        self.assertIn(self.building["requiredBuilding"], silos.BASE_BUILDINGS)
        self.assertEqual(self.building["requiredTech"], "Railroads")
        self.assertNotIn("cost", self.building)  # its technology column's buildingCost, as the Granary
        self.assertNotIn("isWonder", self.building)

    def test_the_unique_is_unciv_5_0_1s_carry_over_food(self):
        # UniqueType.CarryOverFood in Unciv 5.0.1: "[amount]% Food is carried over after population increases [cityFilter]"
        template = re.compile(r"^\[(\d+)\]% Food is carried over after population increases \[in this city\]$")
        (unique,) = self.building["uniques"]
        self.assertEqual(int(template.match(unique)[1]), silos.CARRY_OVER_PCT)

    def test_buildings_json_is_valid_for_unciv(self):
        schema = json.loads((SCHEMAS / "Buildings.schema.json").read_text())
        self.assertEqual(schema_errors([self.building], schema, SCHEMAS), [])

    def test_figures_are_fegas_rounded_in_the_civilopedia(self):
        fega = json.loads((ROOT / "sites" / "es" / "data" / "silos.json").read_text())["fega"]
        self.assertEqual((self.silo["silos"], self.silo["graneros"], self.silo["tonnes"]),
                         (fega["silos"], fega["graneros"], fega["tonnes"]))
        texts = [line["text"] for line in self.building["civilopediaText"]]
        self.assertEqual(texts[0], "The State built over 900 silos and granaries to store its wheat.")
        self.assertEqual(texts[1], "Together they held about 2,700,000 tonnes.")
        self.assertIn("game convention", texts[3])
        links = [line.get("link") for line in self.building["civilopediaText"]]
        self.assertEqual((links[2], links[-1]), (silos.ARTICLE, silos.SOURCE_PAGE))

    def test_the_spanish_translation(self):
        lines = self.read("jsons/translations/Spanish.properties").decode("utf-8").splitlines()
        self.assertIn("Grain silo = Silo del trigo", lines)
        for text in self.silo["pedia"]:
            for line in property_lines(pick(text, "en"), pick(text, "es")):
                self.assertEqual(lines.count(line), 1, line)
        self.assertIn("Together they held about 2,700,000 tonnes. = Entre todos cabían unas 2.700.000 toneladas.", lines)

    def test_its_icon_in_the_zip_and_the_atlas(self):
        icon = "BuildingIcons/Grain silo"
        self.assertIn(f"{self.summary['mod']['name']}/Images/{icon}.png", self.names)
        self.assertIn(icon, self.read("game.atlas").decode("utf-8").splitlines())
        alpha = play.building_icon(*silos.icon_shapes())[3::4]
        self.assertEqual(alpha[0], 0)  # transparent around it
        self.assertGreater(sum(a == 255 for a in alpha), 1500)  # a solid silhouette

    def test_pages_and_readme_say_what_is_data_and_what_is_convention(self):
        z = built_mod()
        readme = z.read(f"{self.summary['mod']['name']}/README.md").decode("utf-8")
        for lang, page, words in (("es", "jugar.html", ("Silo del trigo", "Vías Férreas", "Convención", "más de 900")),
                                  ("en", "play.html", ("Grain silo", "Railroads", "Convention", "over 900"))):
            html = page_text(self.files[page]())
            for w in words:
                self.assertIn(w, html, (lang, w))
                self.assertIn(w, readme, (lang, w))

    def test_check(self):
        got = silos.check(ROOT / "sites" / "es" / "data")
        self.assertEqual(got[0][0], "PASS", got)


class NurserySchoolTest(unittest.TestCase):
    """The nursery school of the mod (pipeline/build/spain_unciv_escuela_infantil.py), as built into unciv.json and the
    zip."""

    @classmethod
    def setUpClass(cls):
        cls.files = play.files(ES)
        cls.summary = built()["summary"]
        cls.school = cls.summary["nursery_school"]
        cls.building = nursery.building_json(cls.school)
        z = built_mod()
        folder = cls.summary["mod"]["name"]
        cls.read = staticmethod(lambda p: z.read(f"{folder}/{p}"))
        cls.names = z.namelist()

    def test_a_new_name_and_the_public_schools_technology(self):
        self.assertEqual(self.building["name"], "Nursery school")
        self.assertNotIn(self.building["name"], silos.BASE_BUILDINGS | wonders.BASE_WONDERS)
        self.assertEqual(self.building["requiredTech"], "Scientific Theory")  # Techs.json 5.0.1, column 9
        self.assertNotIn("cost", self.building)  # its technology column's buildingCost
        self.assertNotIn("requiredBuilding", self.building)
        self.assertEqual((self.building["maintenance"], self.building["hurryCostModifier"]), (1, 25))

    def test_the_unique_is_unciv_5_0_1s_growth_percent_bonus(self):
        # UniqueType.GrowthPercentBonus in Unciv 5.0.1: "[relativeAmount]% growth [cityFilter]", the Fertility Rites
        # pantheon's "[+10]% growth [in this city]"
        (unique,) = self.building["uniques"]
        self.assertEqual(unique, "[+10]% growth [in this city]")
        self.assertEqual(self.school["growth_pct"], nursery.GROWTH_PCT)

    def test_buildings_json_is_valid_for_unciv(self):
        schema = json.loads((SCHEMAS / "Buildings.schema.json").read_text())
        self.assertEqual(schema_errors([self.building], schema, SCHEMAS), [])
        on_zip = json.loads(self.read("jsons/Buildings.json"))
        self.assertIn("Nursery school", [b["name"] for b in on_zip])

    def test_the_civilopedia_keeps_its_ages_and_links_the_indicator(self):
        texts = [line["text"] for line in self.building["civilopediaText"]]
        self.assertEqual(texts[0], "In Spain just over half of children aged 0 to 2 attend a nursery school.")
        self.assertIn("game convention", texts[4])
        self.assertEqual(self.building["civilopediaText"][nursery.SOURCE_LINE]["link"],
                         "https://www.educacionfpydeportes.gob.es/inee/indicadores/sistema-estatal/"
                         "indicadores-dinamicos/indicador-e2-1-tasa-escolaridad.html")
        # 0 and 2 are not numbers Unciv rewrites; the school year's 2025 is kept outside the braces (A185)
        self.assertEqual(unciv.kept_numbers(texts[0]), texts[0])
        self.assertEqual(unciv.kept_numbers("Con 2 años va casi el 80 %."), "Con 2 años va casi el 80 %.")
        self.assertIn("} 2025{-26", unciv.kept_numbers(texts[nursery.SOURCE_LINE]))

    def test_the_spanish_translation(self):
        lines = self.read("jsons/translations/Spanish.properties").decode("utf-8").splitlines()
        self.assertIn("Nursery school = Escuela infantil", lines)
        for text in self.school["pedia"]:
            for line in property_lines(pick(text, "en"), pick(text, "es")):
                self.assertEqual(lines.count(line), 1, line)
        self.assertIn("In Spain just over half of children aged 0 to 2 attend a nursery school. = En España va a una "
                      "escuela infantil algo más de la mitad de los niños de 0 a 2 años.", lines)

    def test_its_icon_in_the_zip_and_the_atlas(self):
        icon = "BuildingIcons/Nursery school"
        self.assertIn(f"{self.summary['mod']['name']}/Images/{icon}.png", self.names)
        self.assertIn(icon, self.read("game.atlas").decode("utf-8").splitlines())
        alpha = play.building_icon(*nursery.icon_shapes())[3::4]
        self.assertEqual(alpha[0], 0)  # transparent around it
        self.assertGreater(sum(a == 255 for a in alpha), 1500)  # a solid silhouette
        self.assertNotEqual(alpha, play.building_icon(*silos.icon_shapes())[3::4])

    def test_pages_and_readme_say_what_is_data_and_what_is_convention(self):
        z = built_mod()
        readme = " ".join(z.read(f"{self.summary['mod']['name']}/README.md").decode("utf-8").split())
        for lang, page, words in (("es", "jugar.html", ("Escuela infantil", "Teoría científica", "Convención",
                                                        "algo más de la mitad", "Ritos de Fertilidad")),
                                  ("en", "play.html", ("Nursery school", "Scientific Theory", "Convention",
                                                       "just over half", "Fertility Rites"))):
            html = " ".join(self.files[page]().decode("utf-8").split())  # a phrase may wrap
            for w in words:
                self.assertIn(w, html, (lang, w))
                self.assertIn(w, readme, (lang, w))

    def test_check(self):
        got = nursery.check(ROOT / "sites" / "es" / "data")
        self.assertEqual(got[0][0], "PASS", got)
        self.assertEqual(nursery.check(Path("/nonexistent")), [])


class ReplantTest(unittest.TestCase):
    """Replant forest, the worker's improvement of the mod (pipeline/build/spain_unciv_repoblar.py, DECISIONS E577)."""

    @classmethod
    def setUpClass(cls):
        cls.files = play.files(ES)
        cls.summary = built()["summary"]
        cls.replant = cls.summary["replant"]
        cls.improvement = repoblar.improvement_json(cls.replant)
        z = built_mod()
        folder = cls.summary["mod"]["name"]
        cls.read = staticmethod(lambda p: z.read(f"{folder}/{p}"))

    def test_a_new_name_where_forest_grows_with_a_base_technology(self):
        i = self.improvement
        self.assertEqual(i["name"], "Replant forest")
        self.assertNotIn(i["name"], repoblar.BASE_IMPROVEMENTS)
        self.assertLessEqual(set(i["terrainsCanBeBuiltOn"]), set(repoblar.FOREST_OCCURS_ON))
        self.assertEqual((i["techRequired"], i["turnsToBuild"]), ("Mining", 10))
        self.assertIn(i["techRequired"], repoblar.ANCIENT_TECHS)

    def test_the_uniques_are_unciv_5_0_1s(self):
        # UniqueType.OneTimeChangeTerrain "Turn this tile into a [terrainName] tile" (triggered when the improvement is
        # built) and UniqueType.CannotBuildOnTile "Cannot be built on [tileFilter] tiles": the removable features, then
        # the desert and snow hills Forest does not grow on.
        self.assertEqual(self.improvement["uniques"],
                         ["Turn this tile into a [Forest] tile", "Cannot be built on [Forest] tiles",
                          "Cannot be built on [Jungle] tiles", "Cannot be built on [Marsh] tiles",
                          "Cannot be built on [Desert] tiles", "Cannot be built on [Snow] tiles"])

    def test_tile_improvements_json_is_valid_for_unciv(self):
        schema = json.loads((SCHEMAS / "TileImprovements.schema.json").read_text())
        self.assertEqual(schema_errors([self.improvement], schema, SCHEMAS), [])

    def test_the_civilopedia_rounds_mitecos_sums(self):
        r = self.replant
        self.assertEqual(r["years"], [2016, 2024])
        texts = [line["text"] for line in self.improvement["civilopediaText"]]
        self.assertEqual(texts[1], "In Spain, over 60% of the planting split by type goes where there was forest, even "
                                   "if a fire, a felling or a storm had left it bare; several communities report all "
                                   "of theirs as one type.")
        # Marras on protective and productive planting only, a year: not a share of the same years' planting.
        self.assertEqual(texts[2], "Each year, plants that did not take, that year or earlier, are also replaced on "
                                   "over 1,300 ha of protective or productive forest.")
        self.assertNotIn("half", " ".join(texts))
        self.assertEqual((r["planted_ha"], r["replacement_ha"]), (101670, 12054))  # protective plus productive
        self.assertIn("game convention", texts[3])
        self.assertGreater(r["second_ha"], r["first_ha"])
        for line in self.replant["pedia"]:
            for lang in ("es", "en"):
                self.assertEqual(popup_problems(pick(line, lang), lang), [], pick(line, lang))
        on_zip = json.loads(self.read("jsons/TileImprovements.json"))  # beside the coastal watchtower (A233)
        self.assertEqual([i for i in on_zip if i["name"] == self.improvement["name"]],
                         unciv.kept_numbers_json([self.improvement]))

    def test_the_spanish_translation(self):
        lines = self.read("jsons/translations/Spanish.properties").decode("utf-8").splitlines()
        self.assertIn("Replant forest = Repoblar el monte", lines)
        for text in self.replant["pedia"]:
            for line in property_lines(pick(text, "en"), pick(text, "es")):
                self.assertEqual(lines.count(line), 1, line)

    def test_its_icon_in_the_atlas(self):
        self.assertIn("ImprovementIcons/Replant forest", self.read("game.atlas").decode("utf-8").splitlines())
        alpha = play.sapling_icon()[3::4]
        self.assertEqual(alpha[0], 0)
        self.assertGreater(sum(a == 255 for a in alpha), 1500)

    def test_pages_and_readme_give_the_exact_figures_and_the_conventions(self):
        readme = self.read("README.md").decode("utf-8")
        for lang, page, words in (("es", "jugar.html", ("Repoblar el monte", "Minería", "Convención", "2016")),
                                  ("en", "play.html", ("Replant forest", "Mining", "Convention", "2016"))):
            html = self.files[page]().decode("utf-8")
            fields = play.replant_fields(self.summary, lang)
            for w in (*words, fields["replant_second"], fields["replant_marras"]):
                self.assertIn(w, html, (lang, w))
                self.assertIn(w, readme, (lang, w))

    def test_check(self):
        got = repoblar.check(ROOT / "sites" / "es" / "data")
        self.assertEqual(got[0][0], "PASS", got)


if __name__ == "__main__":
    unittest.main()
