"""Battles and sieges on the timeline: the Wikidata source (pipeline/sources/es/batallas.py), its builder
(pipeline/build/spain_batallas.py) and the query mixin it shares with the great people (sources/es/wikidata.py
WikidataQueries). Fixtures under tests/fixtures/batallas are tiny SPARQL answers; nothing here touches the network."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_batallas as B
from pipeline.build.spain_personajes import Placer, span
from pipeline.build.world import FOREIGN, WATER
from pipeline.core.geo import Shape
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT
from pipeline.sources.es import batallas as S
from pipeline.sources.es.personajes import WikidataPersonajes, batches
from pipeline.sources.es.wikidata import WikidataQueries

FIXTURES = ROOT / "tests" / "fixtures" / "batallas"


class QueryMixinTest(unittest.TestCase):
    """WikidataQueries._query, as personajes used it before it moved: a pause before each new query, none for a cached
    answer, and a cut-short answer (invalid JSON with HTTP 200) asked for again, then reported."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src = WikidataPersonajes()
        self.raw = mock.patch.object(type(self.src), "raw_dir", new_callable=mock.PropertyMock, return_value=self.tmp)
        self.raw.start()
        self.addCleanup(self.raw.stop)

    def answer(self, *texts):
        """download() writing each text in turn; the calls are recorded."""
        calls = []

        def download(url, rel, force=False, headers=None):
            calls.append((rel, force))
            path = self.tmp / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(texts[min(len(calls), len(texts)) - 1])
            return path

        return calls, download

    def test_personajes_uses_the_mixin(self):
        self.assertIsInstance(self.src, WikidataQueries)
        self.assertEqual(WikidataQueries.PAUSE, 10)

    def test_a_cached_answer_needs_no_pause(self):
        (self.tmp / "a.json").write_text('{"results": {"bindings": []}}')
        calls, download = self.answer('{"results": {"bindings": []}}')
        with mock.patch("pipeline.sources.es.wikidata.time.sleep") as sleep, \
                mock.patch.object(self.src, "download", side_effect=download):
            self.src._query("a.json", "SELECT ?x WHERE {}", False)
        sleep.assert_not_called()
        self.assertEqual(calls, [("a.json", False)])

    def test_a_cut_short_answer_is_asked_for_again_then_reported(self):
        calls, download = self.answer('{"results": {"bind', '{"results": {"bindings": [{"x": {"value": "1"}}]}}')
        with mock.patch("pipeline.sources.es.wikidata.time.sleep") as sleep, \
                mock.patch.object(self.src, "download", side_effect=download), mock.patch.object(self.src, "discard") as discard:
            self.src._query("b.json", "SELECT ?x WHERE {}", False)
        self.assertEqual(calls, [("b.json", False), ("b.json", True)])
        self.assertEqual(sleep.call_count, 2)
        discard.assert_called_once_with("b.json")
        self.assertEqual(self.src._rows("b.json"), [{"x": {"value": "1"}}])
        calls, download = self.answer("<html>502</html>")
        with mock.patch("pipeline.sources.es.wikidata.time.sleep"), mock.patch.object(self.src, "download", side_effect=download), \
                mock.patch.object(self.src, "discard"), self.assertRaisesRegex(RuntimeError, "wikidata_personajes: c.json came back cut short"):
            self.src._query("c.json", "SELECT ?x WHERE {}", True)
        self.assertEqual(len(calls), 3)


def d(year, precision=9, month=None, day=None, rank="NormalRank", calendar="gregorian"):
    return {"year": year, "month": month, "day": day, "precision": precision, "calendar": calendar, "rank": rank}


class CalendarTest(unittest.TestCase):
    """WDQS converts day-precision Julian dates to the proleptic Gregorian calendar and keeps the Julian model; the
    source turns them back (E267)."""

    def test_julian_days_come_back_to_the_julian_calendar(self):
        julian = "http://www.wikidata.org/entity/Q1985786"
        navas = S.parse_time("1212-07-23T00:00:00Z", 11, julian, "http://wikiba.se/ontology#NormalRank")
        self.assertEqual((navas["year"], navas["month"], navas["day"], navas["calendar"], navas["rank"]),
                         (1212, 7, 16, "julian", "NormalRank"))
        munda = S.parse_time("-0044-03-15T00:00:00Z", 11, julian, "#PreferredRank")
        self.assertEqual((munda["year"], munda["month"], munda["day"]), (-44, 3, 17))  # 17 March 45 BC

    def test_month_and_year_precision_and_gregorian_dates_are_left_as_they_are(self):
        julian, gregorian = "x/Q1985786", "x/Q1985727"
        self.assertEqual(S.parse_time("-0218-05-01T00:00:00Z", 10, julian, "#NormalRank"),
                         d(-218, 10, 5, None, calendar="julian"))
        self.assertEqual(S.parse_time("-0133-01-01T00:00:00Z", 9, julian, "#NormalRank"), d(-133, calendar="julian"))
        self.assertEqual(S.parse_time("1808-07-16T00:00:00Z", 11, gregorian, "#NormalRank"), d(1808, 11, 7, 16))
        self.assertIsNone(S.parse_time("http://www.wikidata.org/.well-known/genid/x", 11, gregorian, "#NormalRank"))

    def test_the_fixed_day_functions_are_each_others_inverse(self):
        for y, m, day in ((1, 1, 1), (0, 2, 29), (-44, 3, 17), (1582, 10, 4), (2026, 12, 1), (-500, 12, 31)):
            self.assertEqual(S.julian_from_fixed(S.fixed_from_julian(y, m, day)), (y, m, day))
        self.assertEqual(S.fixed_from_gregorian(1, 1, 1), 1)
        # The Gregorian reform: Thursday 4 October 1582 (Julian) was followed by Friday 15 October 1582 (Gregorian).
        self.assertEqual(S.fixed_from_julian(1582, 10, 4) + 1, S.fixed_from_gregorian(1582, 10, 15))


class KindTest(unittest.TestCase):
    TREES = {S.BATTLE: {S.BATTLE, S.NAVAL, S.LEGENDARY, "Q12083320"}, S.SIEGE: {S.SIEGE}, S.NAVAL: {S.NAVAL}}

    def test_naval_then_siege_then_battle_and_the_mythological_out(self):
        self.assertEqual(S.kind_of({S.NAVAL, S.SIEGE}, self.TREES), "naval")
        self.assertEqual(S.kind_of({S.BATTLE, S.SIEGE}, self.TREES), "siege")
        self.assertEqual(S.kind_of({S.LEGENDARY}, self.TREES), "battle")
        self.assertIsNone(S.kind_of({"Q12083320"}, self.TREES))
        self.assertIsNone(S.kind_of({"Q5"}, self.TREES))


class ProcessTest(unittest.TestCase):
    """process() on tiny SPARQL answers (tests/fixtures/batallas), put where fetch() would."""

    def test_the_interim(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for cls in (*S.CLASSES, *S.AREA_CLASSES):
            (tmp / "classes").mkdir(exist_ok=True)
            shutil.copy(FIXTURES / f"{cls}.json", tmp / S.class_file(cls))
        shutil.copy(FIXTURES / "coords.json", tmp / "coords.json")
        (tmp / "located").mkdir()
        shutil.copy(FIXTURES / "battle.json", tmp / S.located_file(S.BATTLE))
        shutil.copy(FIXTURES / "siege.json", tmp / S.located_file(S.SIEGE))
        src = S.WikidataBatallas()
        with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=tmp):
            candidates = list(src._candidates())
            for prefix in ("dates", "items", "places"):
                (tmp / prefix).mkdir()
                for rel in batches(candidates, prefix, S.BATCH):
                    shutil.copy(FIXTURES / f"{prefix}.json", tmp / rel)
            manifest = {"coords.json": {"retrieved": "2026-12-01T17:55:00+00:00"}}
            with mock.patch("pipeline.sources.es.batallas.read_manifest", return_value=manifest):
                out = src.process()
        items = {it["qid"]: it for it in out["items"]}
        self.assertEqual((out["candidates"], out["retrieved"], out["vintage"]), (6, "2026-12-01", "Wikidata, 2026-12-01"))
        self.assertEqual(out["excluded"], {"Q120830": "mythological class (theomachy)"})
        bailen = items["Q1364346"]
        self.assertEqual((bailen["label_es"], bailen["label_en"], bailen["kind"], bailen["sitelinks"]),
                         ("batalla de Bailén", "Battle of Bailén", "battle", 40))
        self.assertEqual(bailen["parts"], [{"qid": "Q223", "es": "guerra de la Independencia española", "en": "Peninsular War"}])
        self.assertEqual(bailen["wiki"], {"es": "Batalla de Bailén", "en": "Battle of Bailén"})
        self.assertEqual(bailen["dates"]["start"], [d(1808, 11, 7, 16)])
        self.assertEqual(items["Q219697"]["dates"]["when"], [d(1212, 11, 7, 16, calendar="julian")])
        self.assertTrue(items["Q219697"]["deaths"])
        covadonga = items["Q99001"]
        # A Catalan label stands in for a missing Spanish one; legendary battle is a battle, flagged.
        self.assertEqual((covadonga["label_es"], covadonga["kind"], covadonga["legendary"]), ("batalla de Covadonga", "battle", True))
        self.assertEqual([v["year"] for v in covadonga["dates"]["when"]], [718, 720, 722])
        # A river's point is its mouth: an area, like a region's centroid.
        self.assertEqual(covadonga["locations"], [{"qid": "Q2807", "point": [-3.7, 40.4], "area": False},
                                                  {"qid": "Q14309", "point": [-6.35, 36.78], "area": True}])
        self.assertEqual(covadonga["in"], ["Q2807", "Q14309"])
        self.assertEqual((items["Q99003"]["in"], bailen["in"]), (["Q15682"], []))
        self.assertEqual(items["Q99002"]["locations"], [{"qid": "Q5717", "point": [-4.0, 39.5], "area": True}])
        self.assertEqual((items["Q99003"]["kind"], items["Q99003"]["label_en"]), ("siege", "Siege of Numantia"))
        self.assertIsNone(items["Q99002"]["label_en"])


class DatesTest(unittest.TestCase):
    def test_best_rank_and_several_values(self):
        covadonga = {"when": [d(718, rank="PreferredRank"), d(720), d(722, rank="PreferredRank")]}
        self.assertEqual(B.years(covadonga), (718, 722))
        self.assertEqual(B.date_label(covadonga), {"es": "718 o 722", "en": "718 or 722"})
        self.assertEqual(B.years({"when": [d(720)], "start": [d(700)]}), (720, 720))  # P585 first

    def test_start_and_end_and_what_is_left_out(self):
        self.assertEqual(B.years({"start": [d(1694)], "end": [d(1727)]}), (1694, 1727))
        self.assertEqual(B.years({"start": [d(1550, 8)]}), (1550, 1559))
        self.assertEqual(B.years({"when": [d(1450, 7)]}), (1401, 1500))
        self.assertEqual(B.years({"when": [d(1000, 6)]}), "no_date")
        self.assertEqual(B.years({}), "no_date")
        self.assertEqual(B.years({"start": [d(1800)], "end": [d(1799)]}), "inconsistent")
        self.assertEqual(B.years({"start": [d(1808, 11, 7, 19)], "end": [d(1808, 11, 7, 16)]}), "inconsistent")
        self.assertEqual(B.first_day({"start": [d(1805, 11, 10, 21)], "end": [d(1805)]}), (1805, 10, 21))
        self.assertEqual(B.first_day({"when": [d(1805)]}), (1805, 0, 0))  # a year sorts before its days
        self.assertTrue(B.approx({"start": [d(1550, 8)]}))
        self.assertFalse(B.approx({"when": [d(1550)]}))

    def test_date_texts_in_both_languages(self):
        def label(**dates):
            return B.date_label(dates)

        self.assertEqual(label(start=[d(1808, 11, 7, 16)], end=[d(1808, 11, 7, 19)]),
                         {"es": "16–19 de julio de 1808", "en": "16–19 July 1808"})
        self.assertEqual(label(when=[d(1212, 11, 7, 16)]), {"es": "16 de julio de 1212", "en": "16 July 1212"})
        self.assertEqual(label(when=[d(1212, 10, 7)]), {"es": "julio de 1212", "en": "July 1212"})
        self.assertEqual(label(start=[d(1808, 11, 7, 16)], end=[d(1808, 11, 8, 3)]),
                         {"es": "16 de julio – 3 de agosto de 1808", "en": "16 July – 3 August 1808"})
        self.assertEqual(label(start=[d(1808, 10, 7)], end=[d(1808, 10, 8)]), {"es": "julio–agosto de 1808", "en": "July–August 1808"})
        self.assertEqual(label(start=[d(1808, 11, 11, 3)], end=[d(1809, 11, 2, 2)]),
                         {"es": "3 de noviembre de 1808 – 2 de febrero de 1809", "en": "3 November 1808 – 2 February 1809"})
        self.assertEqual(label(start=[d(-133)], end=[d(-132)]), {"es": "134–133 a. C.", "en": "134–133 BC"})
        self.assertEqual(label(when=[d(-44, 11, 3, 17)]), {"es": "17 de marzo de 45 a. C.", "en": "17 March 45 BC"})
        self.assertEqual(label(start=[d(1694)], end=[d(1727)]), {"es": "1694–1727", "en": "1694–1727"})
        self.assertEqual(label(when=[d(1550, 7)]), {"es": "s. XVI", "en": "16th century"})
        self.assertEqual(label(start=[d(1550, 8)], end=[d(1600)]), {"es": "h. 1550 – 1600", "en": "c. 1550 – 1600"})


class WindowTest(unittest.TestCase):
    def test_windows_are_span_of_a_decade_and_a_century(self):
        for y in (-669, -208, -199, -100, -99, -8, 0, 1, 9, 10, 1800, 1808, 1809, 1810, 1900, 1901, 1939):
            self.assertEqual(B.window(y, 10), span({"year": y, "precision": 8}))
            self.assertEqual(B.window(y, 100), span({"year": y, "precision": 7}))
        self.assertEqual(B.window(1808, 10), (1800, 1809))
        self.assertEqual(B.window(1808, 100), (1801, 1900))
        self.assertEqual(B.window(-200, 10), (-208, -199))  # 209–200 BC
        self.assertEqual(B.window(-227, 100), (-299, -200))  # the 3rd century BC
        # No year 0: the decades on each side of it are nine years and meet without overlapping.
        self.assertEqual((B.window(-1, 10), B.window(0, 10), B.window(1, 10)), ((-8, 0), (-8, 0), (1, 9)))
        self.assertEqual((B.window(-9, 10), B.window(10, 10)), ((-18, -9), (10, 19)))

    def test_the_busiest_decade(self):
        self.assertEqual(B.busiest_decade([(1808, 1808), (1812, 1813), (1813, 1813), (1809, 1810)]), 1810)
        self.assertEqual(B.busiest_decade([(1808, 1808), (1812, 1812)]), 1800)  # a tie: the earliest


def plain_proj(lon, lat):
    """lon/lat → km near the equator, as lonlat_scale measures them there."""
    return lon * 111.32, lat * 110.57


def square(x0, y0, x1, y1):
    return [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]


class PlaceTest(unittest.TestCase):
    """Where an item goes (E266), on a made-up map: a municipality (lon/lat 0.2–0.6), Gibraltar beside it, France to
    the east (lon 0.8–1.0), sea elsewhere; 2 km hexes, so the great people's coastal fallback reaches 3.5 km."""

    @classmethod
    def setUpClass(cls):
        grid = HexGrid(2.0, 40, 40)
        muni = {"name": "Villa", "rings": square(0.2, 0.2, 0.6, 0.6)}
        france = Shape(square(0.8, 0.0, 1.0, 1.0))
        town = Shape([[plain_proj(*p) for p in r] for r in muni["rings"]])
        fr = Shape([[plain_proj(*p) for p in r] for r in square(0.8, 0.0, 1.0, 1.0)])
        owner = []
        for c in range(grid.size):
            x, y = grid.center(*grid.col_row(c))
            owner.append(0 if town.contains(x, y) else FOREIGN if fr.contains(x, y) else WATER)
        where = B.Where.__new__(B.Where)
        where.proj, where.grid, where.owner, where.municipalities = plain_proj, grid, owner, [muni]
        where.placer = Placer(plain_proj, grid, owner, [muni])
        where.neighbours = [("Gibraltar", Shape(square(0.62, 0.30, 0.66, 0.34))), ("France", france)]
        cls.where, cls.grid, cls.owner = where, grid, owner

    def item(self, points=(), locations=()):
        return {"points": [list(p) for p in points], "locations": list(locations)}

    def test_own_point_and_location_point(self):
        cell, sea, k = B.place(self.item([(0.4, 0.4)]), self.where)
        self.assertEqual((sea, k, self.owner[cell]), (False, 0, 0))
        at = B.place(self.item(locations=[{"qid": "Q1", "point": [0.3, 0.3], "area": False}]), self.where)
        self.assertEqual(at[1:], (False, 0))

    def test_an_area_location_and_no_point_are_left_out(self):
        self.assertEqual(B.place(self.item(locations=[{"qid": "Q29", "point": [0.4, 0.4], "area": True}]), self.where), "area")
        self.assertEqual(B.place(self.item(locations=[{"qid": "Q1", "point": None, "area": False}]), self.where), "no_coordinates")
        self.assertEqual(B.place(self.item(), self.where), "no_coordinates")

    def test_gibraltar_abroad_and_points_far_apart(self):
        self.assertEqual(B.place(self.item([(0.64, 0.32)]), self.where), "gibraltar")
        self.assertEqual(B.place(self.item([(0.9, 0.5)]), self.where), "abroad")
        self.assertEqual(B.place(self.item([(50, 50)]), self.where), "abroad")  # off the grid
        self.assertEqual(B.place(self.item([(0.3, 0.3), (0.3, 0.8)]), self.where), "spread")  # 55 km apart
        cell, _, _ = B.place(self.item([(0.3, 0.3), (0.3, 0.5)]), self.where)  # 22 km: one place, the first point
        self.assertEqual(cell, self.where.placer.cell(0.3, 0.3))

    def test_gibraltar_wins(self):
        # A point in Spain and one in Gibraltar (the sieges of 1349-50 and 1436), or a location (P276) in Gibraltar
        # whatever the points (the four sieges whose points are on La Línea): Gibraltar's.
        self.assertEqual(B.place(self.item([(0.55, 0.32), (0.64, 0.32)]), self.where), "gibraltar")
        self.assertEqual(B.place(self.item([(0.64, 0.32), (0.55, 0.32)]), self.where), "gibraltar")
        self.assertEqual(B.place(self.item([(0.4, 0.4)]) | {"in": [S.GIBRALTAR]}, self.where), "gibraltar")
        self.assertEqual(B.place(self.item([(0.4, 0.4)]) | {"in": ["Q1"]}, self.where)[1:], (False, 0))

    def test_the_border_strip(self):
        # Outside every municipal outline and within BORDER_KM of a neighbour's polygon: the neighbour's.
        self.assertEqual(B.place(self.item([(0.65, 0.345)]), self.where), "gibraltar")  # 0.5 km north of it
        self.assertEqual(B.place(self.item([(0.79, 0.5)]), self.where), "abroad")  # 1.1 km west of France
        self.assertEqual(B.place(self.item([(0.77, 0.5)]), self.where), "sea_far")  # 3.3 km: past the strip, at sea

    def test_the_sea(self):
        cell, sea, k = B.place(self.item([(0.69, 0.5)]), self.where)  # 10 km off the town, 12 km from France
        self.assertTrue(sea)
        self.assertEqual((k, self.owner[cell]), (0, 0))
        self.assertEqual(B.place(self.item([(0.75, 0.5)]), self.where), "sea_far")  # nearer France than the town
        self.assertEqual(B.place(self.item([(0.4, 0.85)]), self.where), "sea_far")  # 28 km off

    def test_left_out_adds_up_and_excluded_items_are_out(self):
        def it(q, points, dates=None, **kw):
            return {"qid": q, "label_es": f"batalla {q}", "label_en": None, "kind": "battle", "legendary": False,
                    "points": points, "locations": [], "dates": {"when": [d(1808)]} if dates is None else dates, "parts": [], "sitelinks": 1,
                    "wiki": {"es": None, "en": None}, **kw}

        items = [it("Q1", [[0.4, 0.4]]), it("Q2", [[0.64, 0.32]]), it("Q3", [[0.4, 0.4]], {}), it("Q4", [[0.4, 0.4]]),
                 it("Q5", [[0.69, 0.5]], {"start": [d(1810)], "end": [d(1800)]}), it("Q6", [[0.9, 0.5]])]
        out, left, conflicts, deaths = B.battles(items, {"Q4": "a known error"}, self.where)
        self.assertEqual([b["qid"] for b in out], ["Q1"])
        self.assertEqual(out[0]["name"], "Batalla Q1")  # one label: a plain string, capitalised
        self.assertEqual(out[0]["wiki"], "https://www.wikidata.org/wiki/Q1")
        self.assertEqual({k: v for k, v in left.items() if v}, {"gibraltar": 1, "no_date": 1, "excluded": 1, "inconsistent": 1,
                                                                 "abroad": 1})
        self.assertEqual(len(out) + sum(left.values()), len(items))
        self.assertEqual((conflicts, deaths), ([], 0))


class TextsTest(unittest.TestCase):
    def test_names_and_links(self):
        self.assertEqual(B.name_of("batalla de Bailén", "Battle of Bailén", "Q1"), {"es": "Batalla de Bailén", "en": "Battle of Bailén"})
        self.assertEqual(B.name_of(None, "Battle of Cádiz", "Q1"), "Battle of Cádiz")
        self.assertEqual(B.name_of("Rovirada", None, "Q1"), "Rovirada")
        self.assertEqual(B.name_of(None, None, "Q1"), "Q1")
        self.assertEqual(B.wiki_url({"qid": "Q1", "wiki": {"es": "Batalla de Bailén", "en": None}}),
                         {"es": "https://es.wikipedia.org/wiki/Batalla_de_Bail%C3%A9n", "en": "https://www.wikidata.org/wiki/Q1"})


class CheckTest(unittest.TestCase):
    """check() on a made-up web folder: four hexes, Bailén's municipality on hex 2."""

    def web(self, battles, left=None):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        world = {"country": {"id": "es"}, "owner": [0, 0, 0, -1], "county": [0, 0, 1, -1],
                 "counties": [{"name": "Jaén"}, {"name": "Bailén"}]}
        (tmp / "world.json").write_text(json.dumps(world))
        doc = {"battles": battles, "left_out": left or {r: 0 for r in B.REASONS}, "range": [1212, 1808]}
        (tmp / "batallas.json").write_text(json.dumps(doc))
        return tmp

    NAVAS = {"qid": "Q219697", "cell": 1, "years": [1212, 1212], "date": "16 de julio de 1212", "name": "Batalla de las Navas de Tolosa"}
    BAILEN = {"qid": "Q1364346", "cell": 2, "years": [1808, 1808], "date": "16–19 de julio de 1808", "name": "Batalla de Bailén"}

    def run_check(self, web, candidates=2, items=()):
        src = {"candidates": candidates, "items": list(items)}
        with mock.patch("pipeline.build.spain_batallas.load_interim", return_value=src):
            return B.check(web)

    def test_pass(self):
        got = self.run_check(self.web([self.NAVAS, self.BAILEN]))
        self.assertEqual(got[-1][0], "PASS", got)
        self.assertIn("EXCLUDE entries can go", " ".join(m for _, m in got))  # Q4438358 is not a candidate here

    def test_a_note_for_gregorian_days_before_1582(self):
        navas = {"qid": "Q219697", "dates": {"when": [d(1212, 11, 7, 16, calendar="julian")]}}
        guadalete = {"qid": "Q7", "dates": {"when": [d(711, 11, 7, 19)]}}  # a Gregorian model, not on this map
        bailen = {"qid": "Q1364346", "dates": {"start": [d(1808, 11, 7, 16)]}}  # Gregorian, after 1582
        notes = " ".join(m for _, m in self.run_check(self.web([self.NAVAS, self.BAILEN]), items=[navas, guadalete, bailen]))
        self.assertNotIn("Gregorian calendar model", notes)
        navas["dates"]["when"][0]["calendar"] = "gregorian"
        notes = " ".join(m for _, m in self.run_check(self.web([self.NAVAS, self.BAILEN]), items=[navas, guadalete, bailen]))
        self.assertIn("1 battles dated to the day before 1582 in the Gregorian calendar model (Q219697)", notes)

    def test_fail(self):
        cases = [
            [self.NAVAS | {"date": "23 de julio de 1212"}, self.BAILEN],  # the calendar inversion lost
            [self.NAVAS, self.BAILEN | {"cell": 1}],  # Bailén elsewhere
            [self.NAVAS, self.BAILEN | {"cell": 3}],  # off land
            [self.NAVAS, self.BAILEN | {"years": [1809, 1808]}],  # years out of order
        ]
        for battles in cases:
            got = self.run_check(self.web(battles))
            self.assertEqual(got[-1][0], "FAIL", battles)
        got = self.run_check(self.web([self.NAVAS, self.BAILEN]), candidates=5)  # 3 candidates missing from the counts
        self.assertEqual(got[-1][0], "FAIL")
        self.assertIn("do not add up", got[-1][1])


if __name__ == "__main__":
    unittest.main()
