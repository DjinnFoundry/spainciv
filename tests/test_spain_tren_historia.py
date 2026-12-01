"""The railway-history builder (pipeline/build/spain_tren_historia.py): sections grouped and snapped to hex links,
stations on land, the counts of what does not match, and the check (DECISIONS E265–E267, docs/DATA_CONTRACTS.md)."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_tren_historia as th
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(5.0, 12, 3)
FOREIGN = 11  # column 11 is France


def owner():
    return [-2 if GRID.col_row(i)[0] == FOREIGN else 0 for i in range(GRID.size)]


proj = lambda x, y: (x, y)  # the fixtures' lines are in map km
xy = lambda col, row=0: GRID.center(col, row)


def sec(cls, line, section, op, parts, close=0, reopen=0, km=10.0, code="A001"):
    return {"cls": cls, "f_id": 1, "open": op, "close": close, "reopen": reopen, "line": line, "code": code,
            "section": section, "km": km, "parts": parts}


def hexes(parts):
    return th.hexes_of(GRID, proj, owner(), parts)


LINES = [
    sec("iberian", "Tudela-Bilbao", "Haro-Castejon", 1863, [[xy(0), xy(3)]], close=1985, reopen=2000, km=26.0),
    sec("iberian", "Tudela-Bilbao", "Haro-Castejon", 1863, [[xy(3), xy(4)]], close=1985, reopen=2000, km=8.66),
    sec("hsr", "Figueres-France", "Figueres-France", 2013, [[xy(8), xy(11)]], km=22.0, code="TAV_002"),
    sec("narrow", "", "", 1900, [[xy(5, 1), xy(7, 1)]], code="E001"),
    sec("narrow", "Grao", "Grao", 2020, [[xy(9, 2), (xy(9, 2)[0] + 1, xy(9, 2)[1])]], km=1.0, code="E002"),  # in one hex
]


class PackTest(unittest.TestCase):
    def test_sections_are_grouped_with_links_and_translated_names(self):
        names, rows, index = th.pack_sections(LINES, hexes)
        self.assertEqual(names, ["Tudela-Bilbao", {"es": "Figueres-Francia", "en": "Figueres-France"}, "Grao"])
        self.assertEqual(index, {"Tudela-Bilbao": 0, "Figueres-France": 1, "Grao": 2})
        self.assertEqual(len(rows), 4)  # the two Haro-Castejon pieces with the same years are one row
        haro = next(r for r in rows if r[th.S_SECTION] == "Haro-Castejon")
        self.assertEqual(haro[:th.S_LINKS], [0, "Haro-Castejon", 1, 1863, 1985, 2000, 347])
        self.assertEqual(len(haro[th.S_LINKS]), 8)  # cells 0–4 along the row: four links
        self.assertEqual(haro[th.S_CELLS], [0, 1, 2, 3, 4])
        blank = next(r for r in rows if r[th.S_CLASS] == 2 and r[th.S_LINE] is None)
        self.assertIsNone(blank[th.S_LINE])
        self.assertIsNone(blank[th.S_SECTION])
        self.assertEqual([r[th.S_OPEN] for r in rows], sorted(r[th.S_OPEN] for r in rows))

    def test_a_section_inside_one_hex_has_its_cell_and_no_link(self):
        _, rows, _ = th.pack_sections(LINES, hexes)
        grao = next(r for r in rows if r[th.S_SECTION] == "Grao")
        self.assertEqual((grao[th.S_LINKS], grao[th.S_CELLS]), ([], [GRID.index(9, 2)]))

    def test_cells_are_land_only(self):
        _, rows, _ = th.pack_sections(LINES, hexes)
        fig = next(r for r in rows if r[th.S_CLASS] == 0)
        self.assertEqual(fig[th.S_CELLS], [8, 9, 10])  # the samples in France are not cells

    def test_a_section_at_sea_takes_the_nearest_land(self):
        own = owner()
        sea = GRID.index(5, 2)
        for c in (sea, GRID.index(6, 2)):
            own[c] = -1  # a harbour branch whose samples all fall at sea
        x, y = xy(5, 2)
        links, cells = th.hexes_of(GRID, proj, own, [[(x, y), (x + 1, y)]])
        self.assertEqual(links, set())
        self.assertTrue(cells and all(own[c] >= 0 for c in cells))
        self.assertIn(GRID.index(4, 2), cells)  # the land hex next to it

    def test_links_are_ordered_neighbours_with_no_foreign_end(self):
        _, rows, _ = th.pack_sections(LINES, hexes)
        own = owner()
        for r in rows:
            pairs = list(zip(r[th.S_LINKS][0::2], r[th.S_LINKS][1::2]))
            for a, b in pairs:
                self.assertLess(a, b)
                self.assertIn(b, GRID.neighbours(a))
                self.assertNotEqual(-2, own[a])
                self.assertNotEqual(-2, own[b])
        fig = next(r for r in rows if r[th.S_CLASS] == 0)
        self.assertEqual(len(fig[th.S_LINKS]), 4)  # 8–9–10, the link into France dropped

    def test_unmatched_stations(self):
        st = [{"cls": "iberian", "code": "A001", "section": "Haro-Castejon", "open": 1863},
              {"cls": "iberian", "code": "A001", "section": "Haro-Castejón", "open": 1863},  # spelt otherwise
              {"cls": "iberian", "code": "A001", "section": "Haro-Castejon", "open": 1860},  # before its track
              {"cls": "hsr", "code": "A001", "section": "Haro-Castejon", "open": 1990}]  # another gauge
        self.assertEqual(th.unmatched(LINES, st), {"no_section": 2, "inconsistent": 1})

    def test_stations_get_land_cells(self):
        class Placer:
            grid = GRID

            def place(self, lon, lat, unique=True):
                x, y = lon, lat  # fixtures in map km
                cell = GRID.cell_at(x, y)
                if owner()[cell] < 0:
                    cell = GRID.index(FOREIGN - 1, GRID.col_row(cell)[1])
                return {"x": x, "y": y, "cell": cell}

        x, y = xy(1)
        fx, fy = xy(FOREIGN)
        st = [{"cls": "iberian", "name": "Alfaro", "line": "Tudela-Bilbao", "lonlat": [x, y], "open": 1863, "close": 0, "reopen": 0},
              {"cls": "hsr", "name": "Perpignan", "line": "Figueres-France", "lonlat": [fx, fy], "open": 2013, "close": 0, "reopen": 0},
              {"cls": "hsr", "name": "Lejos", "line": "Nada", "lonlat": [fx + 30, fy], "open": 2013, "close": 0, "reopen": 0}]
        rows, off = th.pack_stations(st, Placer(), {"Tudela-Bilbao": 0, "Figueres-France": 1})
        self.assertEqual(off, 1)  # 30 km past its land hex
        self.assertEqual([r[th.T_NAME] for r in rows], ["Alfaro", "Perpignan"])
        self.assertEqual(rows[0][:th.T_CLASS + 1], ["Alfaro", 0, x, y, GRID.cell_at(x, y), 1])
        self.assertEqual(owner()[rows[1][th.T_CELL]], 0)


def good_doc():
    names, rows, _ = th.pack_sections(LINES, hexes)
    x, y = xy(1)
    return {"version": 1, "span": {"from": 1848, "to": 2023}, "classes": ["hsr", "iberian", "narrow"], "lines": names,
            "sections": rows, "stations": [["Alfaro", 0, x, y, GRID.cell_at(x, y), 1, 1863, 1985, 2000]],
            "outside": [GRID.index(0, 2)], "left_out": {}, "corrections": []}


class CheckTest(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "world.json").write_text(json.dumps({"grid": GRID.to_dict(), "owner": owner()}))
            if doc is not None:
                (Path(tmp) / "tren_historia.json").write_text(json.dumps(doc))
            return th.check(Path(tmp))

    def test_missing_is_a_note_and_good_passes(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])
        self.assertEqual([lv for lv, _ in self.run_check(good_doc())], ["PASS"])

    def test_violations_fail(self):
        cases = {
            "closure before opening": lambda d: d["sections"][0].__setitem__(th.S_CLOSE, 1800),
            "reopening without closure": lambda d: d["sections"][1].__setitem__(th.S_REOPEN, 2001),
            "year past the span": lambda d: d["sections"][0].__setitem__(th.S_OPEN, 2030),
            "unknown line": lambda d: d["sections"][0].__setitem__(th.S_LINE, 9),
            "link not neighbours": lambda d: d["sections"][0].__setitem__(th.S_LINKS, [0, 5]),
            "link reversed": lambda d: d["sections"][0].__setitem__(th.S_LINKS, [1, 0]),
            "no cell": lambda d: d["sections"][0].__setitem__(th.S_CELLS, []),
            "cell in France": lambda d: d["sections"][0][th.S_CELLS].append(GRID.index(FOREIGN, 0)),
            "link end not a cell": lambda d: d["sections"][0].__setitem__(th.S_CELLS, d["sections"][0][th.S_CELLS][1:]),
            "outside in France": lambda d: d["outside"].append(GRID.index(FOREIGN, 1)),
            "station in France": lambda d: d["stations"][0].__setitem__(th.T_CELL, GRID.index(FOREIGN, 0)),
            "station class": lambda d: d["stations"][0].__setitem__(th.T_CLASS, 3),
            "missing key": lambda d: d.pop("left_out"),
        }
        for what, change in cases.items():
            doc = copy.deepcopy(good_doc())
            change(doc)
            with self.subTest(what=what):
                self.assertTrue([m for lv, m in self.run_check(doc) if lv == "FAIL"], what)


class RealDataTest(unittest.TestCase):
    """The published file, when present: the contract and the 1848 network."""

    def setUp(self):
        self.path = Path(__file__).resolve().parents[1] / "sites" / "es" / "data" / "tren_historia.json"
        if not self.path.exists():
            self.skipTest("sites/es/data/tren_historia.json not built")
        self.doc = json.loads(self.path.read_text(encoding="utf-8"))

    def test_contract(self):
        d = self.doc
        self.assertEqual((d["version"], d["span"], d["rule"], d["classes"]),
                         (1, {"from": 1848, "to": 2023}, "end_of_year", ["hsr", "iberian", "narrow"]))
        self.assertEqual(d["left_out"]["stations_no_year"], 8)
        self.assertEqual(d["left_out"]["stations_no_coords"], 2)
        self.assertEqual(sorted((c["from"], c["to"]) for c in d["corrections"]),
                         [(2015, 2020), (2015, 2021), (2015, 2021), (2021, 2022)])
        self.assertEqual(sum(s[th.S_KM10] for s in d["sections"]) // 10, 22619)
        self.assertTrue(all(s[th.S_CELLS] for s in d["sections"]))  # every row has somewhere to fly to
        self.assertEqual(len(d["outside"]), 85)  # Canarias, Ceuta and Melilla
        self.assertEqual(d["left_out"]["sections_stub"], 16)
        self.assertEqual([c["name"] for c in d["corrections"]], ["Zamora-Sanabria", "Sanabria-A Gudiña", "A Gudiña-Ourense", "Orihuela-Murcia"])

    def test_1848_is_barcelona_mataro(self):
        first = [s for s in self.doc["sections"] if s[th.S_OPEN] == 1848]
        self.assertEqual({self.doc["lines"][s[th.S_LINE]] for s in first}, {"Barcelona-Mataró"})
        self.assertAlmostEqual(sum(s[th.S_KM10] for s in first) / 10, 28.6, delta=0.6)


if __name__ == "__main__":
    unittest.main()
