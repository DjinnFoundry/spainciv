"""Road traffic: the two sources (pipeline/sources/es/trafico.py) and the rules and check of
pipeline/build/spain_traffic.py (DECISIONS E166, E167, F65, F66)."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_traffic as tb
from pipeline.core.hexgrid import HexGrid
from pipeline.sources.es import trafico as tf

GRID = HexGrid(5.0, 12, 3)  # cells 8.66 km apart along a row
SEA = GRID.index(10, 0)
STATES = ["28", "01"]  # Madrid; Álava (País Vasco)


def owner():
    """Madrid (0) everywhere but column 10 (sea) and column 11 (Álava)."""
    return [-1 if GRID.col_row(i)[0] == 10 else 1 if GRID.col_row(i)[0] == 11 else 0 for i in range(GRID.size)]


def xy(col, row=0):
    return GRID.center(col, row)


def proj(x, y):
    """The tests' lines are in map km already."""
    return x, y


def row(**kw):
    base = {"carretera": "A-1", "provincia": "Madrid", "pk_inicio": 12.0, "pk_fin": 14.0, "longitud": 2.0,
            "id_clase": 1002, "esta1": "M-1-0", "imd_total": 207675, "imd_pesado": 6921, "imd_ligero": "200754"}
    return base | kw


class SourceRulesTest(unittest.TestCase):
    CSV = ("Carretera;Provincia;Tipo de vía;Pk Inicial;Pk Final;IMD Total;IMD Ligeros;IMD Pesados\n"
           "A-1;Madrid;Autovía;12;14;207675;200754;6921\n"
           "N-432;Badajoz;Convencional;0,75;0,005;100;90;10\n")

    def test_csv_with_decimal_commas(self):
        rows = tf.parse_csv(self.CSV)
        self.assertEqual(rows, [{"road": "A-1", "prov": "Madrid", "kind": "Autovía", "pk": [12.0, 14.0]},
                                {"road": "N-432", "prov": "Badajoz", "kind": "Convencional", "pk": [0.75, 0.005]}])
        with self.assertRaises(tf.TrafficError):
            tf.parse_csv("Road;Province\nA-1;Madrid\n")

    def test_class_join_by_majority_and_conflict(self):
        rows = tf.parse_csv(self.CSV)
        recs = [row(), row(carretera="N-432", provincia="Badajoz", pk_inicio=0.75, pk_fin=0.005, id_clase=1003)]
        self.assertEqual(tf.class_names(recs, rows), ({1002: "Autovía", 1003: "Convencional"}, 0))
        many = [{"road": "A-1", "prov": "Madrid", "kind": "Autovía", "pk": [k, k + 1]} for k in range(30)]
        recs = [row(pk_inicio=k, pk_fin=k + 1) for k in range(30)]
        self.assertEqual(tf.class_names(recs, many + [{"road": "A-1", "prov": "Madrid", "kind": "Autovía", "pk": [99, 100]}]),
                         ({1002: "Autovía"}, 0))
        many[0]["kind"] = "Multicarril"  # 1 of 30: a stretch the CSV names otherwise, counted
        self.assertEqual(tf.class_names(recs, many), ({1002: "Autovía"}, 1))
        for k in range(1, 5):
            many[k]["kind"] = "Multicarril"  # 5 of 30: two names for one code
        with self.assertRaises(tf.TrafficError):
            tf.class_names(recs, many)
        with self.assertRaises(tf.TrafficError):  # a code that matches no CSV stretch
            tf.class_names([row(id_clase=1009, pk_inicio=500)], many)

    def test_counts_station_types_and_lengths(self):
        self.assertEqual([tf.count(v) for v in (None, "", 0, "0", 12, "25106")], [None, None, None, None, 12, 25106])
        self.assertEqual([tf.part(0, 24), tf.part("0", 24), tf.part(5, None), tf.part("", 24)], [0, 0, None, None])
        self.assertEqual([tf.station_type(c) for c in ("M-1-0", "NA-503-4", "AL-193-3", "A-104-5", "", None, "M-1-9", "ETD-1")],
                         [0, 4, 3, 5, None, None, None, None])
        self.assertEqual(tf.length_km(2.0, 12, 14), (2.0, False))
        self.assertEqual(tf.length_km(-0.745, 0.75, 0.005), (0.745, True))

    def test_rce_segments(self):
        lines = [[[(440000.0, 4480000.0), (440010.0, 4480020.0), (442000.0, 4482000.0)]], None]
        recs = [row(imd_total=24, imd_pesado=0, imd_ligero="24"), row(carretera="N-352", provincia="Ceuta", esta1="CE-341-0", imd_total=None, imd_pesado=None,
                           imd_ligero="", longitud=-1.5, pk_inicio=3.0, pk_fin=1.5)]
        segs, classes, tally = tf.rce_segments(recs, lines, {1002: "Autovía"})
        self.assertEqual(classes, ["Autovía"])
        a, b = segs
        self.assertEqual({k: a[k] for k in ("road", "prov", "pk", "km", "cls", "imd", "heavy", "station", "stype", "src")},
                         {"road": "A-1", "prov": "Madrid", "pk": [12.0, 14.0], "km": 2.0, "cls": 0, "imd": 24,
                          "heavy": 0, "station": "M-1-0", "stype": 0, "src": 0})  # no heavy vehicles is a real 0
        self.assertEqual(len(a["line"]), 1)
        self.assertEqual(len(a["line"][0]), 2)  # the 22 m kink is simplified away (50 m)
        lon, lat = a["line"][0][0]
        self.assertAlmostEqual(lon, -3.70777, places=4)
        self.assertAlmostEqual(lat, 40.46851, places=4)
        self.assertEqual((b["imd"], b["heavy"], b["km"], b["line"]), (None, None, 1.5, []))  # no count is null, never 0
        self.assertEqual(tally, {"null": 1, "negative": 1, "no_line": 1})
        with self.assertRaises(tf.TrafficError):
            tf.rce_segments([row(imd_ligero="1")], [None], {1002: "Autovía"})  # light + heavy ≠ total
        with self.assertRaises(tf.TrafficError):
            tf.rce_segments([row()], [], {1002: "Autovía"})

    @staticmethod
    def feature(**kw):
        p = {"ESTACION": "ETD-108", "CARRETERA": "A-12", "TIPO": "A", "PKORIGEN": 24, "PKFINAL": 26, "LONGITUD": 1.91,
             "CATEGORIA": "Permanente", "IMDTOTAL": 16627, "IMDPESADOS": 966, "IMDLIGEROS": 15661, "GEOM_LONG": 1885.66,
             "BEGINLIFE": "15/07/2025", "FECHADATE": "2024-05-31T22:00:00Z"} | kw
        return {"type": "Feature", "properties": p,
                "geometry": {"type": "MultiLineString", "coordinates": [[[-1.83773, 42.66651], [-1.8, 42.67]]]}}

    def test_navarra_year_network_and_rounding(self):
        feats = [self.feature(), self.feature(FECHADATE="2025-05-31T22:00:00Z", LONGITUD=96.2),
                 self.feature(TIPO="ICF", CARRETERA="NA-132"), self.feature(TIPO="L", CARRETERA="NA-1110"),
                 self.feature(TIPO="VD", CARRETERA="PA-30", CATEGORIA="Permenente", IMDTOTAL=17150, IMDPESADOS=622,
                              IMDLIGEROS=16530)]
        segs, classes, tally = tf.navarra_segments(feats)
        self.assertEqual([s["road"] for s in segs], ["A-12", "PA-30"])
        self.assertEqual(segs[0]["km"], 1.886)  # GEOM_LONG, not LONGITUD
        self.assertEqual((segs[0]["src"], segs[0]["stype"], segs[1]["stype"]), (1, 0, 0))
        self.assertEqual(classes[segs[1]["cls"]], "Vías desdobladas")
        self.assertEqual(tally, {"other_year": 1, "left_out": 2, "rounded": 1})
        for bad in (dict(TIPO="X"), dict(CATEGORIA="Otra"), dict(IMDLIGEROS=15000)):
            with self.subTest(bad=bad), self.assertRaises(tf.TrafficError):
                tf.navarra_segments([self.feature(**bad)])


def seg(road, a, b, imd, heavy, prov=0, src=0, stype=3, cls=0, km=None):
    """A segment of the interim (line in map km, see proj)."""
    (x0, y0), (x1, y1) = xy(*a), xy(*b)
    return {"road": road, "prov": prov, "pk": [0, 1], "km": km if km is not None else abs(x1 - x0), "cls": cls,
            "imd": imd, "heavy": heavy, "station": "M-1-3" if src == 0 else "ETD-1", "stype": stype, "src": src,
            "line": [[[x0, y0], [x1, y1]]]}


class BuildRulesTest(unittest.TestCase):
    def test_merge_drops_navarra_roads_of_the_state_map(self):
        rce = {"classes": ["Autopista de peaje", "Autovía"], "segments": [
            {"road": "AP-68", "prov": "Navarra", "cls": 0}, {"road": "A-1", "prov": "Madrid", "cls": 1}]}
        nav = {"classes": ["Autopistas", "Autovías"], "segments": [
            {"road": "AP-68", "prov": "Navarra", "cls": 0}, {"road": "A-15", "prov": "Navarra", "cls": 1}]}
        segs, classes, dropped = tb.merge(rce, nav)
        self.assertEqual(classes, ["Autopista de peaje", "Autovía", "Autopistas", "Autovías"])
        self.assertEqual([(s["road"], s["cls"]) for s in segs], [("AP-68", 0), ("A-1", 1), ("A-15", 3)])
        self.assertEqual(dropped, 1)

    def test_cells_and_links_of_a_stretch(self):
        own = owner()
        cells, links = tb.stretch_cells(GRID, proj, own, [[list(xy(0)), list(xy(3))]])
        self.assertEqual(cells, [GRID.index(c, 0) for c in range(4)])
        self.assertEqual(links, [(GRID.index(c, 0), GRID.index(c + 1, 0)) for c in range(3)])
        # shorter than a link: its one hex, no link
        x, y = xy(5)
        self.assertEqual(tb.stretch_cells(GRID, proj, own, [[[x, y], [x + 0.5, y]]]), ([GRID.index(5, 0)], []))
        # over the sea: the link to the sea is kept (one land end), the sea cell gets no value
        cells, links = tb.stretch_cells(GRID, proj, own, [[list(xy(9)), list(xy(10))]])
        self.assertEqual((cells, links), ([GRID.index(9, 0)], [(GRID.index(9, 0), SEA)]))
        self.assertEqual(tb.stretch_cells(GRID, proj, own, []), ([], []))
        # a coast road whose hexes are all sea: the nearest land hex
        x, y = xy(10)
        self.assertEqual(tb.stretch_cells(GRID, proj, own, [[[x - 2, y], [x - 1.5, y]]]), ([GRID.index(9, 0)], []))

    def test_layers_take_the_maximum_and_keep_nulls(self):
        own = owner()
        segs = [seg("A-1", (0,), (2,), 50000, 2000), seg("M-30", (1,), (2,), 120000, 1500),
                seg("N-1", (4,), (5,), None, None), seg("A-2", (6,), (7,), 30000, 9000)]
        lay = tb.layers(GRID, proj, own, segs)
        c = lambda col: GRID.index(col, 0)
        self.assertEqual(lay["total"][c(0)], 50000)
        self.assertEqual(lay["total"][c(1)], 120000)  # the busiest stretch, not a mean
        self.assertEqual(lay["heavy"][c(1)], 2000)  # the most trucks, from another stretch
        self.assertEqual(lay["cells"][c(1)], [1, 0])  # busiest first
        self.assertIsNone(lay["total"][c(4)])  # a stretch with no count leaves the hex null
        self.assertEqual(lay["cells"][c(4)], [2])
        self.assertIsNone(lay["total"][c(8)])
        self.assertIsNone(lay["cells"][c(8)])
        links = {(a, b): (t, h) for a, b, t, h in lay["links"]}
        self.assertEqual(links[(c(1), c(2))], (1, 0))  # total from M-30, heavy from A-1
        self.assertEqual(links[(c(4), c(5))], (2, 2))  # a link with only uncounted stretches
        self.assertEqual(lay["placed"], 4)

    def test_out_cells_are_the_land_without_state_roads(self):
        own = owner()
        out = tb.out_cells(own, STATES, set())
        self.assertEqual(sorted(out), [GRID.index(11, r) for r in range(3)])
        self.assertEqual(tb.out_cells(own, STATES, {GRID.index(11, 0)}), [GRID.index(11, 1), GRID.index(11, 2)])

    def test_totals(self):
        segs = [seg("A-1", (0,), (2,), 1000, 100, km=10.0), seg("N-1", (4,), (5,), None, None, km=2.0),
                seg("A-15", (6,), (7,), 500, 50, src=1, km=4.0)]
        tot = tb.totals(segs)
        self.assertEqual(tot["km"], 12.0)  # the state network only
        self.assertEqual(tot["veh_km"], 1000 * 10.0 * 366)  # 2024 has 366 days
        self.assertEqual(tot["heavy_veh_km"], 100 * 10.0 * 366)
        self.assertEqual((tot["segments"], tot["null_segments"], tot["navarra"]), (2, 1, 1))


def good_doc():
    own = owner()
    segs = [seg("A-1", (0,), (2,), 50000, 2000), seg("M-30", (1,), (2,), 120000, 1500), seg("N-1", (4,), (5,), None, None)]
    lay = tb.layers(GRID, proj, own, segs)
    rows = [[s["road"], 0, 0.0, 1.0, s["km"], 0, s["imd"], s["heavy"], s["station"], s["stype"], s["src"]] for s in segs]
    return {"version": 1, "year": 2024, "segments": rows, "links": lay["links"], "cells": lay["cells"],
            "lenses": {"road_traffic": {"values": lay["total"]}, "road_trucks": {"values": lay["heavy"]}},
            "out_cells": tb.out_cells(own, STATES, set()),
            "totals": {"km": 26525.0, "segments": 3, "null_segments": 1, "navarra": 0}}


class CheckTest(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "world.json").write_text(json.dumps({"grid": GRID.to_dict(), "owner": owner()}))
            if doc is not None:
                (Path(tmp) / "traffic.json").write_text(json.dumps(doc))
            return tb.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_good_file_passes_with_notes(self):
        lines = self.run_check(good_doc())
        self.assertFalse([m for lv, m in lines if lv in ("FAIL", "WARN")], lines)
        notes = " ".join(m for lv, m in lines if lv == "NOTE")
        self.assertIn("3 of 33 land hexes", notes)
        self.assertIn("1 stretches without a count", notes)

    def test_violations_fail(self):
        far, c = GRID.index(5, 0), GRID.index(11, 0)
        cases = {
            "non-neighbour link": lambda d: d["links"].append([0, far, 0, 0]),
            "foreign or sea-only link": lambda d: d["links"].append([GRID.index(10, 1), GRID.index(10, 2), 0, 0]),
            "short cells": lambda d: d["cells"].pop(),
            "short values": lambda d: d["lenses"]["road_trucks"]["values"].pop(),
            "not the max": lambda d: d["lenses"]["road_traffic"]["values"].__setitem__(1, 50000),
            "value without stretches": lambda d: d["lenses"]["road_traffic"]["values"].__setitem__(c, 10),
            "heavy over total": lambda d: d["segments"][0].__setitem__(7, 60000),
            "negative km": lambda d: d["segments"][0].__setitem__(4, -1.0),
            "stretch index out of range": lambda d: d["cells"].__setitem__(1, [7]),
            "link stretch out of range": lambda d: d["links"][0].__setitem__(2, 9),
            "zero count": lambda d: d["segments"][0].__setitem__(6, 0),
            "heavy without a total": lambda d: d["segments"][2].__setitem__(7, 4),
            "total without heavy": lambda d: d["segments"][0].__setitem__(7, None),
            "state km off": lambda d: d["totals"].update(km=20000.0),
        }
        for what, change in cases.items():
            doc = copy.deepcopy(good_doc())
            change(doc)
            with self.subTest(what=what):
                self.assertTrue([m for lv, m in self.run_check(doc) if lv == "FAIL"], what)


if __name__ == "__main__":
    unittest.main()
