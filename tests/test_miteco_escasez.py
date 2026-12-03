"""Water scarcity, the data (DECISIONS A152, E418, F159): tools/escasez_pdf.py on small synthetic pages, and
sources/es/miteco_escasez.py on small synthetic CSVs, crosswalks and polygons, plus the committed CSVs as they are."""

import csv
import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

from pipeline.core.paths import ROOT
from pipeline.sources.es import miteco_escasez as M

_spec = importlib.util.spec_from_file_location("escasez_pdf", ROOT / "pipeline/sources/es/tools/escasez_pdf.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

GREEN, YELLOW, ORANGE, RED = (0, 200, 83), (255, 235, 59), (255, 183, 77), (244, 67, 54)


def word(text, x0, y0, w=20, h=8):
    return {"text": text, "x0": x0, "y0": y0, "x1": x0 + w, "y1": y0 + h}


def fill(rgb, x0, y0, w=30, h=12):
    return {"rgb": rgb, "x0": x0, "y0": y0, "x1": x0 + w, "y1": y0 + h}


def page(values, colours, name=("Limia",), code="ES010_06", wrap=None):
    """A table of one unit and two months (SEP, OCT), its legend under it: (words, fills)."""
    words = [word("Indicadores", 10, 10, 60), word("y", 75, 10, 5), word("escenarios", 85, 10, 50), word("de", 140, 10, 10),
             word("escasez.", 155, 10, 40), word("Evolución", 200, 10, 45), word("mensual:", 250, 10, 40),
             word("COD", 10, 30), word("UTE", 60, 30), word("SEP", 200, 30), word("OCT", 240, 30),
             word(code, 10, 50, 40), *(word(n, 60 + 30 * k, 50, 25) for k, n in enumerate(name)),
             *(word(v, 200 + 40 * k, 50) for k, v in enumerate(values)),
             word("Escenarios:", 10, 90, 50)]
    if wrap:
        words.append(word(wrap, 60, 59, 40))
    fills = [fill(c, 196 + 40 * k, 48) for k, c in enumerate(colours)]
    for k, (name_, rgb) in enumerate(zip(tool.SCENARIOS, (GREEN, YELLOW, ORANGE, RED))):
        words.append(word(name_, 40 + 80 * k, 110, 40))
        fills.append(fill(rgb, 20 + 80 * k, 108, 15, 10))
    return words, fills


class ToolTest(unittest.TestCase):
    def read(self, words, fills, report="2026-11"):
        rows, pending = tool.read_page(words, fills, report, None)
        self.assertIsNone(pending)
        return rows

    def test_values_take_the_scenario_of_their_cell_colour(self):
        rows = self.read(*page(["0.241", "0,190"], [RED, ORANGE]))
        self.assertEqual([(r["code"], r["month"], r["index"], r["scenario"]) for r in rows],
                         [("ES010_06", "2026-09", "0.241", "Emergencia"), ("ES010_06", "2026-10", "0.190", "Alerta")])
        self.assertEqual(rows[0]["plan"], "2026")

    def test_a_colour_near_its_swatch_matches_and_a_far_one_fails(self):
        near = (250, 80, 50)  # a few degrees of hue off the red swatch
        self.assertEqual(self.read(*page(["0.1", "0.2"], [near, RED]))[0]["scenario"], "Emergencia")
        with self.assertRaises(tool.EscasezError):
            self.read(*page(["0.1", "0.2"], [(40, 60, 250), RED]))  # blue: no swatch

    def test_a_value_without_a_fill_fails(self):
        words, fills = page(["0.5", "0.6"], [GREEN, GREEN])
        with self.assertRaises(tool.EscasezError):
            self.read(words, fills[1:])

    def test_a_wrapped_name_joins_its_row(self):
        rows = self.read(*page(["0.5", "0.6"], [GREEN, YELLOW], name=("Eje", "del", "Tajo"), wrap="Azután"))
        self.assertEqual(rows[0]["name"], "Eje del Tajo Azután")

    def test_old_codes_are_written_as_the_2026_plans_write_them(self):
        self.assertEqual(tool.normalise_code("010.01"), ("ES010_01", "2018"))
        self.assertEqual(tool.normalise_code("090.11"), ("ES091_11", "2018"))
        self.assertEqual(tool.normalise_code("ES020_0301"), ("ES020_0301", "2026"))
        self.assertIsNone(tool.normalise_code("Limia"))
        rows = self.read(*page(["0,5", "0,6"], [GREEN, GREEN], code="050.03"), report="2019-11")
        self.assertEqual({(r["code"], r["plan"], r["month"]) for r in rows},
                         {("ES050_03", "2018", "2019-09"), ("ES050_03", "2018", "2019-10")})

    def test_a_text_cell_takes_the_scenario_it_names(self):
        rows = self.read(*page(["Nor/N2", "Nor/N3"], []))
        self.assertEqual([(r["text"], r["scenario"], r["index"]) for r in rows],
                         [("Nor/N2", "Normalidad", ""), ("Nor/N3", "Normalidad", "")])

    def test_glued_text_cells_are_split(self):
        parts = tool.split_glued(word("Nor/N3Nor/N2", 0, 0, 40))
        self.assertEqual([(p["text"], p["x0"], p["x1"]) for p in parts], [("Nor/N3", 0, 20), ("Nor/N2", 20, 40)])

    def test_months_end_before_the_report(self):
        self.assertEqual(tool.month_keys([11, 12, 1], "2026-02"), ["2025-11", "2025-12", "2026-01"])
        self.assertEqual(tool.month_keys([10], "2026-11"), ["2026-10"])
        with self.assertRaises(tool.EscasezError):
            tool.month_keys([1, 3], "2026-11")

    def test_report_months_from_file_names(self):
        self.assertEqual(tool.report_month("2611-Informe_SE_nov_2026.pdf"), "2026-11")
        self.assertEqual(tool.report_month("informe_se_nov_2019_tcm30-506717.pdf"), "2019-11")

    def test_svg_fills_with_their_transforms(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg"><g transform="matrix(1,0,0,1,10,20)">'
               '<path fill="rgb(100%, 0%, 0%)" d="M 0 0 L 30 0 L 30 12 L 0 12 Z"/>'
               '<path fill="rgb(0%, 0%, 0%)" d="M 0 0 L 30 0 L 30 0.5 L 0 0.5 Z"/></g></svg>')
        self.assertEqual(tool.read_fills(svg), [{"rgb": (255.0, 0.0, 0.0), "x0": 10.0, "y0": 20.0, "x1": 40.0, "y1": 32.0}])
        self.assertEqual(tool.fill_at(tool.read_fills(svg), 15, 25), (255.0, 0.0, 0.0))
        self.assertIsNone(tool.fill_at(tool.read_fills(svg), 50, 25))


CSV_HEAD = "report,plan,code,name,month,index,scenario,text\n"


def csv_text(rows):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return CSV_HEAD + out.getvalue()


def feature(code, x0=0.0, km2=100.0):
    return {"attributes": {"ESCASEZ_UT": code, "Sup_km2": km2},
            "geometry": {"rings": [[[x0, 40.0], [x0 + 0.1, 40.0], [x0 + 0.1, 40.1], [x0, 40.1], [x0, 40.0]]]}}


CROSSWALK = """plan,code,name,geometry,relation,source,page
2018,ES020_03,Órbigo,ES020_03,same,capa,
2026,ES020_0301,Tuerto,ES020_03,part_of,informe_2026_10,32
2026,ES020_0302,Órbigo,ES020_03,part_of,informe_2026_10,32
2018,ES030_07,Tajo Medio,ES030_07,same,capa,
2026,ES030_01,Eje del Tajo hasta Azután,ES030_07,same,informe_2026_10,34
2018,ES150_01,Ceuta,ES150_01,city,informe_2026_11,41
"""
# April and May 2026 in the 2018 plans, June in the 2026 ones (NEW_PLANS_FROM); the November report reprints May on the
# 2026 units, and that row is not used.
ROWS = [
    ("2026-06", "2018", "ES020_03", "Órbigo", "2026-04", "0,480", "P", ""),
    ("2026-06", "2018", "ES020_03", "Órbigo", "2026-05", "0,440", "P", ""),
    ("2026-11", "2026", "ES020_0301", "Tuerto", "2026-05", "0.900", "E", ""),
    ("2026-11", "2026", "ES020_0301", "Tuerto", "2026-06", "0.520", "N", ""),
    ("2026-11", "2026", "ES020_0302", "Órbigo", "2026-06", "0.220", "A", ""),
    ("2026-06", "2018", "ES030_07", "Tajo Medio", "2026-04", "0,740", "N", ""),
    ("2026-06", "2018", "ES030_07", "Tajo Medio", "2026-05", "0,730", "N", ""),
    ("2026-11", "2026", "ES030_01", "Eje del Tajo hasta Azután", "2026-05", "0.10", "E", ""),
    ("2026-11", "2026", "ES030_01", "Eje del Tajo hasta Azután", "2026-06", "0.19", "E", ""),
    ("2026-06", "2018", "ES150_01", "Ceuta", "2026-05", "1.000", "N", ""),
]


class SourceTest(unittest.TestCase):
    def doc(self, rows=ROWS, crosswalk=CROSSWALK, features=(feature("ES020_03"), feature("ES030_07", 1))):
        return M.parse(M.read_csv(csv_text(rows))[1], M.read_crosswalk(crosswalk), list(features), len(features))

    def test_indices_in_both_decimal_styles(self):
        self.assertEqual([M.index_of(v) for v in ("0,433", "0.433", "0.19", "1.000", "")], [433, 433, 190, 1000, None])
        with self.assertRaises(M.EscasezError):
            M.index_of("1,5")

    def test_units_and_months_through_the_crosswalk(self):
        doc = self.doc()
        self.assertEqual(doc["months"], ["2026-04", "2026-05", "2026-06"])
        self.assertEqual(doc["plans"], ["2018", "2018", "2026"])
        by = {u["code"]: u for u in doc["units"]}
        self.assertEqual(sorted(by), ["ES020_03", "ES030_07", "ES150_01"])
        tajo = by["ES030_07"]
        self.assertEqual(tajo["names"], {"2018": "Tajo Medio", "2026": "Eje del Tajo hasta Azután"})
        self.assertEqual((tajo["scenario"], tajo["index"]), ("003", [740, 730, 190]))  # May is 2018's, not the reprint
        self.assertEqual(by["ES150_01"]["province"], "51")
        self.assertEqual(by["ES150_01"]["scenario"], "-0-")
        self.assertNotIn("rings", by["ES150_01"])

    def test_a_split_unit_takes_the_most_severe_of_its_parts(self):
        orbigo = {u["code"]: u for u in self.doc()["units"]}["ES020_03"]
        self.assertEqual(orbigo["names"], {"2018": "Órbigo"})
        self.assertEqual(orbigo["scenario"], "112")
        # the parts start with the 2026 plans: Tuerto's reprinted May is not a month of the map
        self.assertEqual([(p["code"], p["from"], p["scenario"]) for p in orbigo["parts"]],
                         [("ES020_0301", "2026-06", "--0"), ("ES020_0302", "2026-06", "--2")])

    def test_the_crosswalk_must_be_complete_both_ways(self):
        with self.assertRaises(M.EscasezError):  # a CSV unit without a row
            self.doc(crosswalk=CROSSWALK.replace("2018,ES150_01,Ceuta,ES150_01,city,informe_2026_11,41\n", ""))
        with self.assertRaises(M.EscasezError):  # a row without a CSV unit
            self.doc(crosswalk=CROSSWALK + "2026,ES160_01,Melilla,ES160_01,city,informe_2026_11,43\n")
        with self.assertRaises(M.EscasezError):  # a polygon no row uses
            self.doc(features=(feature("ES020_03"), feature("ES030_07", 1), feature("ES040_01", 2)))
        with self.assertRaises(M.EscasezError):  # a printed name that is not the CSV's
            self.doc(crosswalk=CROSSWALK.replace("Tajo Medio", "Tajo medio"))
        with self.assertRaises(M.EscasezError):  # a city that is not a city
            M.read_crosswalk(CROSSWALK.replace("ES150_01,city", "ES150_01,same"))

    def test_the_latest_report_wins_and_the_difference_is_noted(self):
        rows = [*ROWS, ("2026-11", "2018", "ES030_07", "Tajo Medio", "2026-05", "0,610", "P", "")]
        doc = self.doc(rows=rows)
        self.assertEqual({u["code"]: u for u in doc["units"]}["ES030_07"]["scenario"], "013")
        self.assertEqual(doc["notes"], ["ES030_07 2026-05: report 2026-06 N 0,730, report 2026-11 P 0,610"])

    def test_a_month_takes_the_plan_in_force(self):
        self.assertEqual([M.plan_of(m) for m in ("2019-01", "2026-05", "2026-06", "2026-10")],
                         ["2018", "2018", "2026", "2026"])

    def test_a_cached_pdf_that_changed_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            hashes = {}
            for name in M.REPORTS.values():
                (raw / name).write_bytes(name.encode())
                hashes[name] = hashlib.sha256(name.encode()).hexdigest()
            M.check_hashes(hashes, raw)
            (raw / M.REPORTS["2026-11"]).write_bytes(b"changed")
            with self.assertRaises(M.EscasezError):
                M.check_hashes(hashes, raw)
            with self.assertRaises(M.EscasezError):
                M.check_hashes({k: v for k, v in hashes.items() if k != M.REPORTS["2019-11"]}, raw)

    def test_the_memorias_counts_must_match_the_colours(self):
        rows = M.read_csv((M.DATA / M.CSV_FILE).read_text(encoding="utf-8"))[1]
        text = (M.DATA / M.MEMORIA_FILE).read_text(encoding="utf-8")
        got = M.check_memorias(text, rows)
        # October 2026; May 2026, the last month of the 2018 plans; September 2026, whose Alerta the prose leaves open
        self.assertLessEqual({("2026-10", 8, 13), ("2026-05", 1, 1), ("2026-09", 6, None)}, set(got))
        self.assertEqual(M.memoria_totals(text)["2026-09"], (6, None))
        for wrong in ("2026-10,ES091,3,1,", "2026-05,ES040,1,0,", "2026-09,ES020,2,,"):
            bad = text.replace(wrong, wrong.replace(",3,1,", ",2,1,").replace(",1,0,", ",0,0,").replace(",2,,", ",1,,"))
            with self.assertRaises(M.EscasezError, msg=wrong):
                M.check_memorias(bad, rows)

    def test_the_units_the_prose_names_must_be_the_colours(self):
        rows = M.read_csv((M.DATA / M.CSV_FILE).read_text(encoding="utf-8"))[1]
        text = (M.DATA / M.MEMORIA_UNITS_FILE).read_text(encoding="utf-8")
        self.assertEqual(M.check_memoria_units(text, rows), 59)
        # a unit the prose does not name, or names elsewhere, fails
        with self.assertRaises(M.EscasezError):
            M.check_memoria_units(text.replace("2026-10,ES020,E,ES020_1001,Cega", "2026-10,ES020,A,ES020_1001,Cega"), rows)
        # the Irati / Aragón y Arba conflict of November 2026 is known; if MITECO corrects one side, the entry is stale
        fixed = [dict(r, scenario="N") if r["report"] == "2026-11" and r["code"] == "ES091_15"
                 and r["month"] in ("2026-09", "2026-10") else r for r in rows]
        fixed = [dict(r, scenario="E") if r["report"] == "2026-11" and r["code"] == "ES091_16"
                 and r["month"] in ("2026-09", "2026-10") else r for r in fixed]
        with self.assertRaisesRegex(M.EscasezError, "in PROSE_CONFLICTS but the prose and the colours agree"):
            M.check_memoria_units(text, fixed)

    def test_names_as_they_read(self):
        self.assertEqual(M.clean_name("Cuencas del Gállego- Cinca"), "Cuencas del Gállego-Cinca")
        self.assertEqual(M.clean_name("Freneda"), "Fresneda")
        self.assertEqual(M.clean_name("Abastecim. Madrid"), "Abastecimiento Madrid")
        self.assertEqual(M.clean_name("Sistema Principal (y Global)"), "Sistema Principal")
        self.assertEqual(M.clean_name("Bajo Ebro [cuencas afluentes desde desemboc. de Segre y Matarraña]"),
                         "Bajo Ebro [cuencas afluentes desde desembocadura de Segre y Matarraña]")
        self.assertEqual(M.worst(["01-", "1--", "---"]), "11-")

    def test_a_part_with_no_month_is_an_error(self):
        self.assertEqual(M.first_month("ES020_0301", ["2026-05", "2026-06"], "-3"), "2026-06")
        with self.assertRaisesRegex(M.EscasezError, "ES020_0301: a part with no month"):
            M.first_month("ES020_0301", ["2026-05", "2026-06"], "--")


class CommittedDataTest(unittest.TestCase):
    """The CSVs in the repository read together: every unit has a crosswalk row and every report a hash."""

    def test_the_committed_csvs_agree(self):
        hashes, rows = M.read_csv((M.DATA / M.CSV_FILE).read_text(encoding="utf-8"))
        self.assertEqual(set(hashes), set(M.REPORTS.values()))
        crosswalk = M.read_crosswalk((M.DATA / M.CROSSWALK_FILE).read_text(encoding="utf-8"))
        polygons = {x["geometry"] for x in crosswalk.values() if x["relation"] != "city"}
        self.assertEqual(len(polygons), M.LAYER_UNITS)
        M.check_crosswalk(rows, crosswalk, polygons)
        self.assertEqual({r["scenario"] for r in rows}, set(M.SCENARIO))
        months = sorted({r["month"] for r in rows})
        self.assertEqual((months[0], months[-1], len(months)), ("2019-01", "2026-10", 94))
        sources = {x["source"] for x in crosswalk.values()}
        self.assertLessEqual(sources, set(M.CROSSWALK_SOURCES))

    def test_the_orbigo_misprint_stays_off_the_map(self):
        """The November 2026 table prints Torío y Bernesga's November-May values on the Órbigo row, and the old
        Órbigo's on the Tuerto row; the June 2026 report gives the old Órbigo those months, and it is what counts."""
        _, rows = M.read_csv((M.DATA / M.CSV_FILE).read_text(encoding="utf-8"))
        early = [m for m in M.month_range("2025-11", "2026-05")]
        value = {(r["report"], r["code"], r["month"]): r["index"] for r in rows}
        self.assertEqual([value[("2026-11", "ES020_0302", m)] for m in early],
                         [value[("2026-11", "ES020_0401", m)] for m in early])
        self.assertEqual([value[("2026-11", "ES020_0301", m)] for m in early],
                         [value[("2026-06", "ES020_03", m)] for m in early])
        cells, _ = M.latest_wins(rows, M.read_crosswalk((M.DATA / M.CROSSWALK_FILE).read_text(encoding="utf-8")))
        self.assertEqual([cells[("ES020_03", m)]["report"] for m in early], ["2026-06"] * len(early))
        self.assertNotIn(("ES020_0302", "2026-05"), cells)
        self.assertIn(("ES020_0302", "2026-06"), cells)

    def test_the_later_report_wins_on_june_2025(self):
        """Sil Inferior and Cabe: same index in both reports, Normalidad in November 2025's colours, Prealerta in June
        2026's. The later report wins and process prints the difference as a NOTE (F159)."""
        _, rows = M.read_csv((M.DATA / M.CSV_FILE).read_text(encoding="utf-8"))
        cells, notes = M.latest_wins(rows, M.read_crosswalk((M.DATA / M.CROSSWALK_FILE).read_text(encoding="utf-8")))
        self.assertEqual({(c, cells[(c, "2025-06")]["report"], cells[(c, "2025-06")]["scenario"], cells[(c, "2025-06")]["index"])
                          for c in ("ES010_04", "ES010_05")},
                         {("ES010_04", "2026-06", "P", "0.499"), ("ES010_05", "2026-06", "P", "0.493")})
        self.assertEqual(notes, ["ES010_04 2025-06: report 2025-11 N 0.499, report 2026-06 P 0.499",
                                 "ES010_05 2025-06: report 2025-11 N 0.493, report 2026-06 P 0.493"])


if __name__ == "__main__":
    unittest.main()
