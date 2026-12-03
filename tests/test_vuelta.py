"""vuelta.json and vuelta_padron.json (pipeline/build/spain_vuelta.py, DECISIONS A138, F152): the warnings window and the
Padrón pairs on small cases, the build on the real interims and Spain's files (shapes, a known red day, vintages, the
same bytes on a rebuild), and check() on the build and on each corrupted field."""

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline import countries
from pipeline.build import spain_vuelta as V
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data"
INTERIM = ROOT / "data" / "interim" / "es"
INPUTS = ("world.json", "nation.json", "embalses.json", "avisos.json")
BUILT = (DATA / V.FILE).exists() and (DATA / V.PADRON_FILE).exists()
HAVE_INTERIMS = all((INTERIM / f"{n}.json").exists() for n in ("aemet_avisos", "boletin_hidrologico", "ine_padron", "_world", "siane")) and \
    all((DATA / n).exists() for n in INPUTS)
# A red day inside today's window (the DANA's, 774602 on 29-10-2024, fell out of it): rain in zone 701001.
RED = ("701001", date(2026, 11, 11))


class WindowTest(unittest.TestCase):
    def test_offsets_count_back_from_the_end_and_keep_only_the_window(self):
        end = date(2026, 11, 29)
        o = {end.toordinal(), end.toordinal() - 1, end.toordinal() - 365, end.toordinal() - 366, end.toordinal() + 1}
        got = V.window(o, {end.toordinal() - 1}, end)
        self.assertEqual(got, {"o": [0, 1, 365], "r": [1]})

    def test_the_end_is_the_last_partial_year_or_31_december(self):
        self.assertEqual(V.avisos_end({"years": [2025, 2026], "partial": {"2026": ["2026-01-01", "2026-11-29"]}}), "2026-11-29")
        self.assertEqual(V.avisos_end({"years": [2025], "partial": {}}), "2025-12-31")

    def test_coastal_zones_are_null_and_spain_is_the_union_of_the_land_zones(self):
        end = date(2026, 11, 29).toordinal()
        src = {"days": {"A": {"PR": {"o": [end, end - 2], "r": [end]}}, "AC": {"CO": {"o": [end - 1], "r": []}},
                        "B": {"VI": {"o": [end - 2, end - 3], "r": []}, "NE": {"o": [end - 3], "r": [end - 3]}}}}
        doc = {"years": [2026], "partial": {"2026": ["2026-01-01", "2026-11-29"]},
               "zones": [{"code": "A", "coastal": False}, {"code": "AC", "coastal": True}, {"code": "B", "coastal": False}]}
        got = V.avisos_window(src, doc)
        self.assertEqual(got["zones"], [{"o": [0, 2], "r": [0]}, None, {"o": [2, 3], "r": [3]}])
        self.assertEqual(got["spain"], {"o": [0, 2, 3], "r": [0, 3]})
        self.assertEqual(got["gaps"], [])

    def test_only_the_archive_gaps_that_overlap_the_window_are_kept(self):
        doc = {"years": [2026], "partial": {"2026": ["2026-01-01", "2026-11-29"]}, "zones": [],
               "gaps": [{"from": "2024-06-15T09:33:27+00:00", "to": "2024-06-16T19:49:07+00:00", "hours": 34.3},
                        {"from": "2025-11-28T22:00:00+00:00", "to": "2025-11-29T03:00:00+00:00", "hours": 5},
                        {"from": "2026-03-02T10:00:00+00:00", "to": "2026-03-02T12:00:00+00:00", "hours": 2}]}
        self.assertEqual(V.avisos_window({"days": {}}, doc)["gaps"], [["2025-11-28", "2025-11-29"], ["2026-03-02", "2026-03-02"]])


class AreasTest(unittest.TestCase):
    def test_an_aemet_code_names_its_province_and_the_islands_name_theirs(self):
        self.assertEqual([V.zone_province(c) for c in ("750101", "645404", "659001", "659603", "785101")],
                         ["01", "07", "35", "38", "51"])

    def test_a_town_takes_the_zone_of_its_province_that_holds_it_else_the_nearest_and_the_basin_that_holds_it(self):
        from pipeline.core.geo import Shape
        square = lambda x0, y0: Shape([[(x0, y0), (x0 + 10, y0), (x0 + 10, y0 + 10), (x0, y0 + 10)]])
        zones = [{"code": "750101", "coastal": False}, {"code": "750101C", "coastal": True},
                 {"code": "752002", "coastal": False}, {"code": "750102", "coastal": False}]
        polygons = {"750101": square(0, 0), "752002": square(10, 0), "750102": square(0, 30)}
        points = {"01001": (12, 5), "01002": (5, 5), "01003": (5, 25), "20001": (5, 5)}
        got = V.home_zones(["01001", "01002", "01003", "20001", "01999", "99001"], points, zones, polygons)
        # in Gipuzkoa's polygon but in Álava: Álava's nearest; in Álava's: it; between two of Álava's: the nearer;
        # a Gipuzkoa town in Álava's polygon: Gipuzkoa's; no point or no zone of its province: none
        self.assertEqual(got, [0, 0, 3, 2, -1, -1])
        basins = [{"cells": [7]}, {"cells": [8]}]
        got = V.home_basins(["45001", "45002", "45003", "07001"], {"45001": (5, 5), "45002": (50, 50), "45003": (50, 50), "07001": (5, 5)},
                            [square(0, 0), square(20, 20)], [8, 8, 9, 7], basins)
        self.assertEqual(got, [0, 1, -1, -1])  # the polygon; the hex's basin; neither; outside the Boletín


class PadronTest(unittest.TestCase):
    def test_pairs_per_municipality_and_province_with_null_where_a_year_is_missing(self):
        src = {"year": 2025, "nation": {"2025": 30, "2024": 27},
               "municipalities": {"01001": {"pop": {"2025": 10, "2024": 12}}, "01002": {"pop": {"2025": 20}}},
               "provinces": {"01": {"pop": {"2025": 30, "2024": 27}}}}
        world = {"counties": [{"geoid": "01001"}, {"geoid": "01002"}, {"geoid": "99999"}], "states": [{"fips": "01"}, {"fips": "02"}]}
        block, detail = V.padron_files(src, world)
        self.assertEqual(block, {"year": 2025, "previous": 2024, "spain": [30, 27]})
        self.assertEqual(detail, {"year": 2025, "previous": 2024, "now": [10, 20, None], "change": [-2, None, None],
                                  "states": [[30, 3], None]})


@unittest.skipUnless(HAVE_INTERIMS, "Spain's interims or web files are missing")
class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        web = Path(cls.tmp.name)
        for n in INPUTS + ("world.en.json", "nation.en.json", "embalses.en.json", "avisos.en.json"):
            if (DATA / n).exists():
                shutil.copy(DATA / n, web / n)
        with countries.using("es", web_data_dir=web):
            V.build()
            cls.first = {n: (web / n).read_bytes() for n in V.PRODUCES}
            V.build()
            cls.second = {n: (web / n).read_bytes() for n in V.PRODUCES}
        cls.web = web
        cls.doc, cls.detail = json.loads(cls.first[V.FILE]), json.loads(cls.first[V.PADRON_FILE])
        cls.avisos = json.loads((DATA / "avisos.json").read_text())
        cls.world = json.loads((DATA / "world.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_a_rebuild_gives_the_same_bytes_and_the_overlays_are_empty(self):
        self.assertEqual(self.first, self.second)
        for n in V.PRODUCES:
            self.assertEqual((self.web / n.replace(".json", ".en.json")).read_text(), "{}")

    @unittest.skipUnless(BUILT, "vuelta.json not built")
    def test_the_committed_files_are_this_build(self):
        for n in V.PRODUCES:
            self.assertEqual((DATA / n).read_bytes(), self.first[n], n)

    def test_shapes(self):
        doc, detail = self.doc, self.detail
        self.assertEqual(sorted(doc), ["avisos", "padron", "version", "vintages"])
        self.assertEqual(sorted(doc["avisos"]), ["days", "end", "gaps", "spain", "zones"])
        self.assertEqual(len(doc["avisos"]["zones"]), len(self.avisos["zones"]))
        self.assertEqual([z is None for z in doc["avisos"]["zones"]], [z["coastal"] for z in self.avisos["zones"]])
        self.assertEqual(doc["avisos"]["days"], 366)
        n = len(self.world["counties"])
        self.assertEqual((len(detail["now"]), len(detail["change"]), len(detail["states"]), len(detail["cell"]), len(detail["zone"]),
                          len(detail["basin"])), (n, n, len(self.world["states"]), n, n, n))
        self.assertTrue(all(self.world["owner"][c] >= 0 for c in detail["cell"]), "every municipality on a land hex")
        self.assertEqual(sum(detail["now"]), doc["padron"]["spain"][0])
        self.assertTrue(all(v is not None for v in detail["change"]), "every municipality has both years today")

    def test_a_recent_red_day_is_in_the_window_and_the_dana_is_out_of_it(self):
        codes = [z["code"] for z in self.avisos["zones"]]
        end = date.fromisoformat(self.doc["avisos"]["end"])
        zone, day = RED
        self.assertIn((end - day).days, self.doc["avisos"]["zones"][codes.index(zone)]["r"])
        self.assertIn((end - day).days, self.doc["avisos"]["spain"]["r"])
        dana = (end - date(2024, 10, 29)).days
        self.assertGreater(dana, 365)
        self.assertNotIn(dana, self.doc["avisos"]["zones"][codes.index("774602")]["o"])

    def test_the_vintages_are_those_of_their_files(self):
        embalses = json.loads((DATA / "embalses.json").read_text())
        nation = json.loads((DATA / "nation.json").read_text())
        self.assertEqual(self.doc["vintages"], {"embalses": embalses["vintage"], "avisos": V.avisos_end(self.avisos),
                                                "padron": nation["year"]})

    def test_a_municipality_without_a_hex_gets_the_hex_of_its_main_town(self):
        geoids = [c["geoid"] for c in self.world["counties"]]
        coruna, toledo = geoids.index("15030"), geoids.index("45168")
        cell = self.detail["cell"]
        self.assertNotIn(coruna, self.world["county"])  # A Coruña owns no hex
        self.assertEqual(self.world["county"][cell[coruna]], geoids.index("15058"))  # its town is in Oleiros's
        self.assertEqual(self.world["county"][cell[toledo]], toledo)

    def test_border_towns_take_the_zone_and_basin_of_their_main_town_not_of_their_hex(self):
        avisos, embalses = self.avisos, json.loads((DATA / "embalses.json").read_text())
        geoids = [c["geoid"] for c in self.world["counties"]]
        at = lambda g: (avisos["zones"][self.detail["zone"][geoids.index(g)]]["name"],
                        embalses["basins"][self.detail["basin"][geoids.index(g)]]["name"])
        self.assertEqual(at("01003"), ("Cuenca del Nervión", "Cuencas Internas del País Vasco"))  # Aramaio, not Gipuzkoa interior
        self.assertEqual(at("01039")[0], "Rioja alavesa")  # Moreda de Álava, not Ribera del Ebro de Navarra
        self.assertEqual(at("05093")[1], "Tajo")  # Herradón de Pinares, not Duero
        self.assertEqual(at("02018")[1], "Segura")  # Bonete, not Júcar
        self.assertEqual(at("09109")[0], "Condado de Treviño")  # Burgos's enclave in Álava
        self.assertEqual(self.detail["basin"][geoids.index("07040")], -1)  # Palma: outside the Boletín

    def test_check_passes_on_the_build(self):
        got = V.check(self.web)
        self.assertEqual([lv for lv, _ in got], ["PASS"], got)

    def test_check_fails_on_each_corrupted_field(self):
        land = next(k for k, z in enumerate(self.doc["avisos"]["zones"]) if z and z["o"])
        coastal = next(k for k, z in enumerate(self.doc["avisos"]["zones"]) if z is None)

        def bump_vintage(d, p): d["vintages"]["embalses"] = "2026-11-17"
        def old_padron(d, p): d["vintages"]["padron"] = 2024
        def other_end(d, p): d["vintages"]["avisos"] = d["avisos"]["end"] = "2026-11-28"
        def drop_zone(d, p): d["avisos"]["zones"].pop()
        def coastal_days(d, p): d["avisos"]["zones"][coastal] = {"o": [1], "r": []}
        def out_of_range(d, p): d["avisos"]["zones"][land]["o"].append(366)
        def unsorted(d, p): d["avisos"]["zones"][land]["o"].reverse()
        def red_outside(d, p): d["avisos"]["zones"][land]["r"] = [z for z in range(366) if z not in d["avisos"]["zones"][land]["o"]][:1]
        def lost_day(d, p): d["avisos"]["zones"][land]["o"].pop(0)
        def spain_bad(d, p): d["avisos"]["spain"]["r"] = [365, 0]
        def short_now(d, p): p["now"].pop()
        def short_change(d, p): p["change"].pop()
        def wrong_sum(d, p): p["now"][0] += 1
        def wrong_spain(d, p): d["padron"]["spain"][0] += 1
        def spain_drift(d, p):
            sp = d["avisos"]["spain"]
            sp["o"].remove(next(x for x in sp["o"] if x not in sp["r"]))
        def made_up_gap(d, p): d["avisos"]["gaps"] = [["2026-11-01", "2026-11-02"]]
        def short_cells(d, p): p["cell"].pop()
        def sea_cell(d, p): p["cell"][0] = self.world["owner"].index(-1)
        def short_zone(d, p): p["zone"].pop()
        def other_province(d, p): p["zone"][0] = next(k for k, z in enumerate(self.avisos["zones"]) if z["code"] == "752002")
        def coastal_zone(d, p): p["zone"][0] = next(k for k, z in enumerate(self.avisos["zones"]) if z["coastal"])
        def no_zone(d, p): p["zone"][0] = -1
        def island_basin(d, p): p["basin"][[c["geoid"] for c in self.world["counties"]].index("07040")] = 0
        def lost_basin(d, p): p["basin"][0] = -1

        for corrupt in (bump_vintage, old_padron, other_end, drop_zone, coastal_days, out_of_range, unsorted, red_outside,
                        lost_day, spain_bad, short_now, short_change, wrong_sum, wrong_spain, spain_drift, made_up_gap,
                        short_cells, sea_cell, short_zone, other_province, coastal_zone, no_zone, island_basin, lost_basin):
            with self.subTest(corrupt.__name__), tempfile.TemporaryDirectory() as d:
                web = Path(d)
                for n in INPUTS:
                    shutil.copy(DATA / n, web / n)
                doc, detail = json.loads(self.first[V.FILE]), json.loads(self.first[V.PADRON_FILE])
                corrupt(doc, detail)
                (web / V.FILE).write_text(json.dumps(doc))
                (web / V.PADRON_FILE).write_text(json.dumps(detail))
                got = V.check(web)
                self.assertEqual(got[-1][0], "FAIL", got)

    def test_a_map_without_the_files_gets_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(V.check(Path(d))[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()
