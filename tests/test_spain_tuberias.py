"""Gas and oil pipelines: the three sources of pipeline/sources/es/tuberias.py on small fixtures, and the rules, texts
and check of pipeline/build/spain_tuberias.py (DECISIONS E303, E304, F124-F126)."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_tuberias as st
from pipeline.core.csa import km
from pipeline.core.hexgrid import HexGrid
from pipeline.sources.es import tuberias as src

GRID = HexGrid(5.0, 12, 3)  # cells 8.66 km apart along a row
LAND, SEA, FOREIGN = 0, -1, -2
ident = lambda x, y: (x, y)  # the fixtures' "lon/lat" are map km


def owner():
    """Row 0 and 1: land in columns 0-5, sea in 6-11. Row 2: France (foreign land)."""
    def one(i):
        col, row = GRID.col_row(i)
        return FOREIGN if row == 2 else LAND if col <= 5 else SEA
    return [one(i) for i in range(GRID.size)]


def centre(col, row=0):
    return list(GRID.center(col, row))


def cell(col, row=0):
    return GRID.index(col, row)


def way(osm, kind, line, **tags):
    return {"osm": osm, "kind": kind, "tags": tags, "line": line}


# ------------------------------------------------------------------ sources

OVERPASS = {"elements": [
    {"type": "way", "id": 30, "tags": {"man_made": "pipeline", "substance": "water"},
     "geometry": [{"lon": -1.0, "lat": 40.0}, {"lon": -1.1, "lat": 40.1}]},
    {"type": "way", "id": 20, "tags": {"man_made": "pipeline", "substance": "Natural_Gas", "name": "Gasoducto A",
                                       "operator": "Enagas", "usage": "transmission", "diameter": '26"',
                                       "pressure": "80", "location": "underground", "note": "dropped"},
     "geometry": [{"lon": -1.0, "lat": 40.0}, {"lon": -0.999999, "lat": 40.05}, {"lon": -1.0, "lat": 40.1},
                  {"lon": -1.0000049, "lat": 40.2}]},
    {"type": "way", "id": 10, "tags": {"man_made": "pipeline", "substance": "fuel", "operator": "Exolum"},
     "geometry": [{"lon": -2.0, "lat": 41.0}, {"lon": -2.1, "lat": 41.1}]},
    {"type": "way", "id": 40, "tags": {"man_made": "pipeline"}, "geometry": [{"lon": 0, "lat": 0}, {"lon": 1, "lat": 1}]},
    {"type": "way", "id": 50, "tags": {"man_made": "pipeline", "substance": "gas", "location": "underwater"},
     "geometry": [{"lon": 0.0, "lat": 38.9}, {"lon": 1.3, "lat": 39.0}]},
    {"type": "way", "id": 60, "tags": {"man_made": "pipeline", "substance": "gas"}, "geometry": [{"lon": -1.7, "lat": 43.3}]},
]}
ENTSOG = {"operationalData": [
    {"pointKey": "LNG-00018", "pointLabel": "Huelva", "directionKey": "entry", "unit": "kWh/d", "value": 375834829,
     "periodFrom": "2016-09-01T00:00:00+02:00"},
    {"pointKey": "ITP-00082", "pointLabel": "Tarifa", "directionKey": "exit", "unit": "kWh/d", "value": 31917016,
     "periodFrom": "2022-07-04T06:00:00+02:00", "periodTo": "2056-03-03T06:00:00+01:00"},
    {"pointKey": "ITP-00304", "pointLabel": "VIP Pirineos", "directionKey": "exit", "unit": "kWh/d", "value": 264312787,
     "periodFrom": "2026-11-15T06:00:00+01:00", "periodTo": "2026-12-02T06:00:00+01:00"},
    {"pointKey": "ITP-00082", "pointLabel": "Tarifa", "directionKey": "entry", "unit": "kWh/d", "value": 442848594,
     "periodFrom": "2020-10-01T06:00:00+02:00"},
    {"pointKey": "VTP-00043", "pointLabel": "TVB", "directionKey": "entry", "unit": "kWh/d", "value": 1940409059,
     "periodFrom": "2023-07-06T06:00:00+02:00"},
    {"pointKey": "PRD-00231", "pointLabel": "Aggregated Production Sites (ES)", "directionKey": "entry", "unit": "kWh/d",
     "value": 109163375, "periodFrom": "2023-05-04T06:00:00+02:00"},
    {"pointKey": "UGS-00024", "pointLabel": "BASIC UGS", "directionKey": "exit", "unit": "kWh/d", "value": "",
     "periodFrom": "2026-11-01T08:00:00+01:00"},
]}
WIKIDATA = {"results": {"bindings": [
    {"s": {"value": "http://www.wikidata.org/entity/Q30972283"}, "c": {"value": "Point(-6.911 37.17355)"}},
    {"s": {"value": "http://www.wikidata.org/entity/Q8239907"}, "c": {"value": "Point(-3.0966 43.36197)"}},
    {"s": {"value": "http://www.wikidata.org/entity/Q30972257"}},
]}}


class SourcesTest(unittest.TestCase):
    def process(self, cls, file, payload):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / file).write_text(json.dumps(payload))
            manifest = {file: {"retrieved": "2026-12-01T10:00:00Z"}}
            with mock.patch.object(cls, "raw_dir", Path(tmp)), mock.patch.object(src, "read_manifest", lambda _id: manifest):
                return cls().process()

    def test_only_gas_and_oil_ways_with_their_tags(self):
        out = self.process(src.OsmTuberias, src.PIPE_FILE, OVERPASS)
        self.assertEqual(out["vintage"], "OpenStreetMap, 2026-12-01")
        self.assertEqual([(w["osm"], w["kind"]) for w in out["ways"]], [(10, "oil"), (20, "gas"), (50, "gas")])
        gas = out["ways"][1]
        self.assertEqual(gas["tags"], {"substance": "Natural_Gas", "name": "Gasoducto A", "operator": "Enagas",
                                       "usage": "transmission", "diameter": '26"', "pressure": "80",
                                       "location": "underground"})
        # the near-straight vertices go (about 50 m), the rest is rounded to 5 decimals
        self.assertEqual(gas["line"], [[-1.0, 40.0], [-1.0, 40.2]])

    def test_capacity_in_gwh_a_day_without_virtual_and_aggregate_points(self):
        out = self.process(src.EntsogCapacidad, src.CAPACITY_FILE, ENTSOG)
        self.assertEqual(out["vintage"], "ENTSOG TP 01-12-2026 https://transparency.entsog.eu/")
        self.assertEqual(out["rows"], [
            {"point": "ITP-00082", "label": "Tarifa", "direction": "entry", "gwh_d": 442.8, "since": "2020-10-01",
             "until": None},
            {"point": "ITP-00082", "label": "Tarifa", "direction": "exit", "gwh_d": 31.9, "since": "2022-07-04",
             "until": None},
            # a short-lived value: periodTo is the end of its last gas day (06:00 the next morning)
            {"point": "ITP-00304", "label": "VIP Pirineos", "direction": "exit", "gwh_d": 264.3, "since": "2026-11-15",
             "until": "2026-12-01"},
            {"point": "LNG-00018", "label": "Huelva", "direction": "entry", "gwh_d": 375.8, "since": "2016-09-01",
             "until": None},
        ])

    def test_last_gas_day(self):
        self.assertEqual([src.last_gas_day(p) for p in ("2026-12-02T06:00:00+01:00", "2027-05-01T06:00:00+02:00",
                                                         "2056-03-03T06:00:00+01:00", None, "")],
                         ["2026-12-01", "2027-04-30", None, None, None])

    def test_capacity_in_another_unit_fails(self):
        bad = copy.deepcopy(ENTSOG)
        bad["operationalData"][0]["unit"] = "MWh/d"
        with self.assertRaises(ValueError):
            self.process(src.EntsogCapacidad, src.CAPACITY_FILE, bad)

    def test_the_day_asked_for_is_pinned(self):
        self.assertIn(f"from={src.DAY}&to={src.DAY}", src.EntsogCapacidad().url())
        self.assertIn("operatorKey=ES-TSO-0006", src.EntsogCapacidad().url())

    def test_terminals_with_and_without_position(self):
        out = self.process(src.WikidataGnl, src.GNL_FILE, WIKIDATA)
        self.assertEqual(out["terminals"], [{"qid": "Q8239907", "lon": -3.0966, "lat": 43.36197},
                                            {"qid": "Q30972257", "lon": None, "lat": None},
                                            {"qid": "Q30972283", "lon": -6.911, "lat": 37.17355}])


# ------------------------------------------------------------------ links


class LinksTest(unittest.TestCase):
    def links(self, ways):
        return st.build_links(GRID, ident, owner(), ways)

    def test_no_foreign_end(self):
        links, _ = self.links([way(1, "gas", [centre(2, 0), centre(2, 2)])])  # runs north into France
        self.assertTrue(links)
        o = owner()
        self.assertFalse([l for l in links if o[l[0]] == FOREIGN or o[l[1]] == FOREIGN])

    def test_sea_links_only_for_underwater_ways(self):
        line = [centre(4), centre(9)]
        dry, _ = self.links([way(1, "gas", line)])
        wet, _ = self.links([way(1, "gas", line, location="underwater")])
        o = owner()
        at_sea = lambda ls: [l for l in ls if o[l[0]] < 0 and o[l[1]] < 0]
        self.assertFalse(at_sea(dry))
        self.assertTrue(at_sea(wet))
        self.assertTrue(all(l[4] == 1 for l in wet))
        self.assertEqual([l[:2] for l in dry], [[cell(4), cell(5)], [cell(5), cell(6)]])  # one land end each

    def test_a_link_with_a_dry_way_is_not_sea(self):
        line = [centre(3), centre(5)]
        links, _ = self.links([way(1, "gas", line, location="underwater"), way(2, "gas", line)])
        self.assertEqual({l[4] for l in links}, {0})

    def test_one_link_per_kind_and_its_line_by_samples(self):
        line = [centre(0), centre(1)]
        ways = [way(1, "gas", line, name="Gasoducto A"), way(2, "gas", line, operator="Enagas"),
                way(3, "gas", line, operator="Enagas"), way(4, "oil", line, operator="Exolum", diameter="10\""),
                way(5, "oil", line, name="Oleoducto B")]
        links, lines = self.links(ways)
        self.assertEqual(len(links), 2)
        by_kind = {l[2]: lines[l[3]] for l in links}
        self.assertEqual(by_kind[0], (None, "Enagas", None, None, False))  # two ways beat one, name or not
        self.assertEqual(by_kind[1], ("Oleoducto B", None, None, None, False))  # a tie: the named line

    def test_a_way_without_attributes_has_no_line(self):
        links, lines = self.links([way(1, "gas", [centre(0), centre(1)], location="underground")])
        self.assertEqual((links[0][3], lines), (None, []))

    def test_tags_of_a_line(self):
        self.assertEqual(st.line_of({"name": " A ", "usage": "transmission", "pressure": "72"}),
                         ("A", None, None, 72.0, True))
        self.assertEqual([st.pressure_bar(p) for p in ("80", "49.5", "80 bar", "16,5", "high", None)],
                         [80.0, 49.5, 80.0, 16.5, None, None])
        self.assertIsNone(st.line_of({"usage": "distribution"}))

    def test_an_implausible_diameter_is_dropped(self):
        self.assertEqual([st.diameter(d) for d in ("1", "24", "24 mm", "25", "700", '26"', '1"', "DN600", " ", None)],
                         [None, None, None, "25", "700", '26"', '1"', "DN600", None, None])
        self.assertEqual(st.line_of({"operator": "Exolum", "diameter": "1"}), (None, "Exolum", None, None, False))


# ------------------------------------------------------------------ sites


class Placer:
    def place(self, lon, lat, unique=True):
        c = GRID.cell_at(lon, lat)
        return {"x": lon, "y": lat, "cell": c}


TERMINALS = {"Q1": ("LNG-00018", "Huelva"), "Q2": ("LNG-00016", "El Musel")}
CAP = st.capacities([
    {"point": "LNG-00018", "direction": "entry", "gwh_d": 375.8, "since": "2016-09-01"},
    {"point": "ITP-00082", "direction": "entry", "gwh_d": 442.8, "since": "2020-10-01"},
    {"point": "ITP-00082", "direction": "exit", "gwh_d": 31.9, "since": "2022-07-04"},
    {"point": "ITP-00304", "direction": "entry", "gwh_d": 224.4, "since": "2022-07-01"},
    {"point": "ITP-00304", "direction": "exit", "gwh_d": 264.3, "since": "2026-11-15", "until": "2026-12-01"},
])


class SitesTest(unittest.TestCase):
    def terminals(self, items):
        with mock.patch.object(st, "TERMINALS", TERMINALS):
            return st.build_terminals(Placer(), items, CAP)

    def test_terminals_join_their_capacity(self):
        out = self.terminals([{"qid": "Q1", "lon": centre(1)[0], "lat": centre(1)[1]},
                              {"qid": "Q2", "lon": centre(3)[0], "lat": centre(3)[1]}])
        self.assertEqual([(t["id"], t["cell"], t["gwh_d"], t["since"]) for t in out],
                         [("LNG-00018", cell(1), 375.8, "2016-09-01"), ("LNG-00016", cell(3), None, None)])
        self.assertEqual(out[0]["name"], {"es": "Planta de regasificación de Huelva", "en": "Huelva LNG terminal"})

    def test_a_missing_or_new_terminal_fails(self):
        with self.assertRaises(ValueError):
            self.terminals([{"qid": "Q1", "lon": 0, "lat": 0}])
        with self.assertRaises(ValueError):
            self.terminals([{"qid": q, "lon": 0, "lat": 0} for q in ("Q1", "Q2", "Q3")])

    IPS = {"ITP-00033": ("Irún", 1, centre(2, 2), "ITP-00304"), "ITP-00018": ("Larrau", 3, centre(4, 2), "ITP-00304"),
           "ITP-00082": ("Tarifa", 4, centre(7), None)}

    def interconnections(self, ways):
        with mock.patch.object(st, "INTERCONNECTIONS", self.IPS):
            return st.build_interconnections(GRID, ident, owner(), ways, CAP)

    def ways(self):
        return [way(1, "gas", [centre(1, 0), centre(2, 1), centre(2, 2)]),  # from Spain into France
                way(2, "gas", [centre(4, 1), centre(4, 0)]),  # Spanish, continued by way 3
                way(3, "gas", [centre(4, 2), centre(5, 2), centre(4, 1)]),  # all in France, joins way 2
                way(4, "gas", [centre(3), centre(5), centre(7)], location="underwater")]  # to sea

    def test_vip_grouping_and_own_capacity(self):
        out = {i["id"]: i for i in self.interconnections(self.ways())}
        irun, larrau, tarifa = out["ITP-00033"], out["ITP-00018"], out["ITP-00082"]
        self.assertEqual(irun["vip"], {"id": "ITP-00304", "name": "VIP Pirineos", "with": ["ITP-00018"]})
        self.assertEqual(larrau["vip"]["with"], ["ITP-00033"])
        self.assertEqual((irun["entry_gwh_d"], irun["exit_gwh_d"], irun["exit_since"]), (224.4, 264.3, "2026-11-15"))
        self.assertEqual((irun["entry_until"], irun["exit_until"]), (None, "2026-12-01"))
        self.assertIsNone(tarifa["vip"])
        self.assertEqual((tarifa["entry_gwh_d"], tarifa["exit_gwh_d"]), (442.8, 31.9))

    def test_each_point_is_the_first_spanish_vertex_from_the_border(self):
        out = {i["id"]: i["cell"] for i in self.interconnections(self.ways())}
        self.assertEqual(out["ITP-00033"], cell(2, 1))  # the way's last vertex before France
        self.assertEqual(out["ITP-00018"], cell(4, 1))  # on along the way that continues the French one
        self.assertEqual(out["ITP-00082"], cell(5))  # landfall: the last land vertex

    def test_a_missing_way_fails(self):
        with self.assertRaises(ValueError):
            self.interconnections(self.ways()[:2] + self.ways()[3:])

    def test_reached_within_one_ring(self):
        links = [[cell(0), cell(1), 0, None, 0]]
        self.assertTrue(st.reached(GRID, links, cell(2)))
        self.assertFalse(st.reached(GRID, links, cell(3)))
        self.assertFalse(st.reached(GRID, links, cell(2), kind=1))


# ------------------------------------------------------------------ coverage and texts


class CoverageTest(unittest.TestCase):
    def test_sums_by_kind_land_sea_and_abroad(self):
        land = [centre(0), centre(2)]
        sea = [centre(5), centre(8)]
        ways = [way(1, "gas", land, usage="transmission"), way(2, "gas", sea, location="underwater"),
                way(3, "oil", land, operator="Exolum"), way(4, "gas", [centre(2, 2), centre(4, 2)]),  # France
                way(5, "oil", [centre(7), centre(9)])]  # not underwater, off the coast: land (a line along the shore)
        got = st.lengths(GRID, ident, owner(), ways)
        k = lambda line: round(sum(km(tuple(p), tuple(q)) for p, q in zip(line, line[1:])))
        self.assertEqual(got["gas_land"], k(land))
        self.assertEqual(got["gas_transmission_land"], k(land))
        self.assertEqual(got["gas_sea"], k(sea))
        self.assertEqual(got["oil_exolum_land"], k(land))
        self.assertEqual(got["oil_land"], k(land) + k([centre(7), centre(9)]))
        self.assertEqual(got["abroad"], k([centre(2, 2), centre(4, 2)]))

    def test_coverage_text_in_both_languages(self):
        cov = {"gas_land_km": 11503, "gas_transmission_land_km": 6799, "oil_land_km": 3929, "oil_exolum_land_km": 3342,
               "terminals_reached": 7, "interconnections_reached": 6}
        tx = st.texts(cov, 7, 6)["coverage"]
        self.assertIn("OpenStreetMap tiene 11.503 km de gasoductos en tierra", tx["es"])
        self.assertIn("como mucho el 86 % de esa longitud", tx["es"])
        self.assertIn("le faltan al menos 1858 km (el 14 % o más)", tx["es"])
        self.assertIn("(como mucho el 84 %)", tx["es"])
        self.assertIn("OSM thus holds at most 86% of that length", tx["en"])
        self.assertIn("it lacks at least 1,858 km (14% or more)", tx["en"])


# ------------------------------------------------------------------ check


def good_doc():
    o = owner()
    sea_a, sea_b = cell(7), cell(8)
    assert o[sea_a] < 0 and o[sea_b] < 0
    return {"version": 1, "lines": [{"name": "A", "operator": None, "diameter": None, "pressure_bar": None,
                                     "transmission": True}],
            "links": [[cell(0), cell(1), 0, 0, 0], [cell(1), cell(2), 1, None, 0], [sea_a, sea_b, 0, None, 1]],
            "terminals": [{"id": "LNG-00018", "cell": cell(1), "gwh_d": 375.8}],
            "interconnections": [{"id": "ITP-00082", "cell": cell(2), "entry_gwh_d": 442.8}],
            "coverage": {"gas_land_km": 11503, "gas_sea_km": 567, "gas_transmission_land_km": 6799,
                         "oil_land_km": 3929, "oil_exolum_land_km": 3342}}


class CheckTest(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "world.json").write_text(json.dumps({"grid": GRID.to_dict(), "owner": owner()}))
            if doc is not None:
                (Path(tmp) / "tuberias.json").write_text(json.dumps(doc))
            return st.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_good_file_passes_with_notes(self):
        lines = self.run_check(good_doc())
        self.assertEqual([lv for lv, _ in lines], ["PASS", "NOTE", "NOTE", "NOTE"], lines)
        notes = " ".join(m for lv, m in lines if lv == "NOTE")
        self.assertIn("11503 km on land in OSM (at most 86% of the 13361 km", notes)
        self.assertIn("3342 km Exolum's (84% of the >4000 km", notes)

    def test_an_unreached_site_warns(self):
        doc = good_doc()
        doc["terminals"][0]["cell"] = cell(5)
        self.assertEqual([lv for lv, _ in self.run_check(doc)].count("WARN"), 1)

    def test_violations_fail(self):
        cases = {
            "foreign end": lambda d: d["links"].append([cell(1, 1), cell(1, 2), 0, None, 0]),
            "at sea but not underwater": lambda d: d["links"][2].__setitem__(4, 0),
            "not neighbours": lambda d: d["links"].append([cell(0), cell(4), 0, None, 0]),
            "out of range": lambda d: d["links"].append([cell(0), GRID.size, 0, None, 0]),
            "unknown line": lambda d: d["links"][0].__setitem__(3, 5),
            "duplicate": lambda d: d["links"].append(list(d["links"][0])),
            "site off land": lambda d: d["terminals"][0].update(cell=cell(8)),
        }
        for what, change in cases.items():
            doc = copy.deepcopy(good_doc())
            change(doc)
            with self.subTest(what=what):
                self.assertTrue([m for lv, m in self.run_check(doc) if lv == "FAIL"], what)


if __name__ == "__main__":
    unittest.main()
