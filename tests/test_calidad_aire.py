"""MITECO's air quality evaluation (pipeline/sources/es/calidad_aire.py): which rows count, one value per station, the
ozone comment, the station metadata and the 2019 baseline, on synthetic workbooks built in memory."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

from pipeline.core.archive import zip_bytes
from pipeline.sources.es import calidad_aire as A

M = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
COLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def xlsx(sheets: dict[str, list[list]]) -> bytes:
    """An .xlsx of {sheet name: rows}, every cell an inline string (None: no cell)."""
    names = list(sheets)
    parts = {
        "xl/workbook.xml": f'<workbook {M} {R}><sheets>' + "".join(
            f'<sheet name="{escape(n)}" sheetId="{k + 1}" r:id="rId{k + 1}"/>' for k, n in enumerate(names))
        + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(f'<Relationship Id="rId{k + 1}" Target="worksheets/sheet{k + 1}.xml"/>' for k in range(len(names)))
        + "</Relationships>",
    }
    for k, n in enumerate(names):
        rows = "".join(
            f'<row r="{i + 1}">' + "".join(
                f'<c r="{COLS[j]}{i + 1}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'
                for j, v in enumerate(row) if v is not None) + "</row>"
            for i, row in enumerate(sheets[n]))
        parts[f"xl/worksheets/sheet{k + 1}.xml"] = f"<worksheet {M}><sheetData>{rows}</sheetData></worksheet>"
    return zip_bytes({k: v.encode("utf-8") for k, v in parts.items()})


EVAL_HEAD = ["CCAA", "CODIGO_ZONA", "MAGNITUD", "EOI_STATION_CODE", "TIPO_EVAL", "PUNTO_MUESTREO", "VALOR_LEGISLADO",
             "ESTADISTICO", "VALOR", "SIT", "SITUACION", "COMENTARIOS", "P_DATOS", "ESTACION"]
OLD_HEAD = [c for c in EVAL_HEAD if c != "SIT"]  # 2019 has no SIT column
META_HEAD = ["COD_LOCAL", "COD_ESTACION_DEM", "NOMBRE", "LATITUD_G", "LONGITUD_G", "ALTITUD", "N_MUNICIPIO",
             "TIPO_ESTACION", "TIPO_AREA", "TIPO_SUBAREA_RURAL"]


def row(mag, eoi, tipo, value, capture, comment=None, head=EVAL_HEAD, point="p"):
    vl, est = {"NO2": ("VLA", "media"), "PM2.5": ("VLA", "media"), "O3": ("VOS", "sup120_3annos")}.get(mag, ("VLA", "media"))
    d = {"CCAA": "X", "CODIGO_ZONA": "ES0001", "MAGNITUD": mag, "EOI_STATION_CODE": eoi, "TIPO_EVAL": tipo,
         "PUNTO_MUESTREO": point, "VALOR_LEGISLADO": vl, "ESTADISTICO": est, "VALOR": value, "SIT": "1",
         "SITUACION": "<VLA", "COMENTARIOS": comment, "P_DATOS": capture, "ESTACION": eoi}
    return [d[c] for c in head]


def table(head, rows):
    return A.table([head, *rows], "test")


class SelectionTest(unittest.TestCase):
    def test_methods_rank_then_capture(self):
        got = A.evaluation(table(EVAL_HEAD, [
            row("NO2", "ES1", "mediciones indicativas", "20", "99"),
            row("NO2", "ES1", "mediciones fijas", "18", "80"),  # fixed wins over a fuller indicative row
            row("PM2.5", "ES2", "mediciones fijas", "9", "70", point="m"),
            row("PM2.5", "ES2", "mediciones fijas", "11", "95", point="a"),  # two sampling points: the fuller one
            row("PM2.5", "ES3", "mediciones aleatorias", "15", "14"),  # random sampling counts for PM2.5
            row("NO2", "ES3", "mediciones aleatorias", "30", "14"),  # … but not for NO2
        ]))
        self.assertEqual(got["no2"], {"ES1": {"v": 18.0, "capture": 80.0, "method": "fija", "zone": "ES0001"}})
        self.assertEqual(got["pm25"]["ES2"]["v"], 11.0)
        self.assertEqual(got["pm25"]["ES3"]["method"], "aleatoria")

    def test_models_and_campaigns_are_dropped_and_an_unknown_method_fails(self):
        got = A.evaluation(table(EVAL_HEAD, [
            row("NO2", "ES1", "modelos/est. objetiva", "25", None),
            row("NO2", "ES2", "campañas", "25", "8"),
            row("NO2", "ES3", "campaÃ±as", "25", "8"),  # as the 2019 workbook writes it
            row("SO2", "ES4", "mediciones fijas", "3", "99"),  # another pollutant
        ]))
        self.assertEqual(got, {"no2": {}, "pm25": {}, "o3": {}})
        with self.assertRaises(ValueError):
            A.evaluation(table(EVAL_HEAD, [row("NO2", "ES1", "satélite", "25", "90")]))

    def test_ozone_comment(self):
        self.assertEqual(A.o3_comment("a?os (2023;2024;2025) y OLP (sup120_anno): 12"), (12, [2023, 2024, 2025]))
        self.assertEqual(A.o3_comment("a?os () y OLP (sup120_anno): 0"), (0, []))
        got = A.evaluation(table(EVAL_HEAD, [
            row("O3", "ES1", "mediciones fijas", "31", "94.5", "a?os (2023;2024;2025) y OLP (sup120_anno): 40"),
            row("O3", "ES2", "mediciones fijas", None, "92", "a?os () y OLP (sup120_anno): 8"),
        ]))["o3"]
        self.assertEqual(got["ES1"], {"days": 40, "legal": 31, "legal_years": [2023, 2024, 2025], "capture": 94.5,
                                      "method": "fija", "zone": "ES0001"})
        self.assertEqual((got["ES2"]["days"], got["ES2"]["legal"], got["ES2"]["legal_years"]), (8, None, []))
        for bad in ("days over 120: 12", None, "a?os (2024) y OLP (sup120): 3"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                A.evaluation(table(EVAL_HEAD, [row("O3", "ES1", "mediciones fijas", "3", "90", bad)]))
        with self.assertRaises(ValueError):  # a legal value without the years it averages
            A.evaluation(table(EVAL_HEAD, [row("O3", "ES1", "mediciones fijas", "3", "90", "a?os () y OLP (sup120_anno): 1")]))

    def test_a_missing_column_fails(self):
        with self.assertRaises(ValueError):
            A.evaluation(table([c for c in EVAL_HEAD if c != "P_DATOS"], [["x"] * (len(EVAL_HEAD) - 1)]))


def meta_row(eoi, local="1022001", kind="TRAFICO", area="SUBURBANA", rural=None, name="EL CIEGO"):
    return [local, eoi, name, "42.51833", "-2.61944", "480", "Elciego", kind, area, rural]


class StationsTest(unittest.TestCase):
    def test_metadata(self):
        got = A.stations(table(META_HEAD, [
            meta_row("ES1672A"),
            meta_row("ES0001R", local="45157001", kind="FONDO", area="RURAL", rural="REMOTA"),
            meta_row("ES9999R", local="8019001", kind="INDUSTRIAL", area="RURAL", rural="DESCONOCIDO"),
            meta_row("ES8888R", local="8019002", kind="FONDO", area="RURAL", rural="CERCA DE UNA CIUDAD"),
        ]))
        self.assertEqual(got["ES1672A"], {"name": "EL CIEGO", "municipality": "Elciego", "muni": "01022", "province": "01",
                                          "lon": -2.61944, "lat": 42.51833, "alt": 480, "kind": "trafico",
                                          "area": "suburbana", "rural": None})
        self.assertEqual((got["ES0001R"]["province"], got["ES0001R"]["rural"]), ("45", "remota"))
        self.assertEqual((got["ES9999R"]["province"], got["ES9999R"]["rural"]), ("08", None))
        self.assertEqual(got["ES8888R"]["rural"], "cercana")
        with self.assertRaises(ValueError):
            A.stations(table(META_HEAD, [meta_row("ES1", kind="MOVIL")]))

    def test_unplaced_random_sampling_is_dropped_and_anything_else_fails(self):
        meta = {"ES1": {}}
        values = {"no2": {"ES1": {"method": "fija"}}, "pm25": {"ES2": {"method": "aleatoria"}}, "o3": {}}
        self.assertEqual(A.drop_unplaced(values, meta), [("pm25", "ES2")])
        self.assertEqual(values["pm25"], {})
        with self.assertRaises(ValueError):
            A.drop_unplaced({"no2": {"ES3": {"method": "indicativa"}}, "pm25": {}, "o3": {}}, meta)

    def test_baseline_at_75_percent_of_stations_measured_this_year(self):
        old = table(OLD_HEAD, [
            row("NO2", "ES1", "mediciones fijas", "15", "90", head=OLD_HEAD),
            row("NO2", "ES2", "mediciones fijas", "15", "60", head=OLD_HEAD),  # too little data in 2019
            row("NO2", "ES3", "mediciones fijas", "15", "90", head=OLD_HEAD),  # gone by 2025
            row("PM2.5", "ES1", "mediciones fijas", "9", "75", head=OLD_HEAD),
        ])
        present = {"no2": {"ES1": {}, "ES2": {}}, "pm25": {"ES1": {}}, "o3": {}}
        self.assertEqual(A.baseline(old, present), {"no2": {"ES1": 15.0}, "pm25": {"ES1": 9.0}})

    def test_version_from_the_comments_sheet(self):
        rows = [[], [None, "Información general:"], ["Versiones", "Fecha", "Comentario"], ["1", "46295"], ["2", "46330", "x"],
                [None, None], [None, "Pestañas:"]]
        self.assertEqual(A.version(rows), {"n": 2, "date": "2026-11-04"})
        with self.assertRaises(ValueError):
            A.version([[None, "Información general:"]])


class ProcessTest(unittest.TestCase):
    def files(self, d: Path, eval_rows, meta_rows, old_rows):
        notes = [[None, "Información general:"], ["Versiones", "Fecha", "Comentario"], ["1", "46295"]]
        (d / A.EVAL_FILE).write_bytes(xlsx({A.NOTES_SHEET: notes, A.EVAL_SHEET: [EVAL_HEAD, *eval_rows]}))
        (d / A.META_FILE).write_bytes(xlsx({A.META_SHEET: [META_HEAD, *meta_rows]}))
        (d / A.BASE_FILE).write_bytes(xlsx({A.EVAL_SHEET: [OLD_HEAD, *old_rows]}))

    def run_process(self, eval_rows, meta_rows, old_rows):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(A.CalidadAire, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)), \
                mock.patch.object(A, "MIN_STATIONS", {"no2": 1, "pm25": 1, "o3": 1}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.files(Path(d), eval_rows, meta_rows, old_rows)
            return A.CalidadAire().process()

    def test_process(self):
        o3 = "a?os (2024;2025) y OLP (sup120_anno): 3"
        out = self.run_process(
            [row("NO2", "ES1", "mediciones fijas", "9.8", "97.1"), row("PM2.5", "ES1", "mediciones fijas", "6", "90"),
             row("O3", "ES2", "mediciones fijas", "4", "91.5", o3)],
            [meta_row("ES1"), meta_row("ES2", local="1036004", kind="FONDO", area="URBANA"), meta_row("ES7")],
            [row("NO2", "ES1", "mediciones fijas", "12", "80", head=OLD_HEAD)])
        self.assertEqual(out["vintage"], "Air quality evaluation of Spain 2025, version 1 (30 September 2026), MITECO")
        self.assertEqual(out["version"], {"n": 1, "date": "2026-09-30"})
        self.assertEqual(sorted(out["stations"]), ["ES1", "ES2"])  # only stations with a value
        self.assertEqual(out["baseline_values"], {"no2": {"ES1": 12.0}, "pm25": {}})
        self.assertEqual(out["values"]["o3"]["ES2"]["legal_years"], [2024, 2025])
        self.assertEqual(out["_files"], [A.EVAL_FILE, A.META_FILE, A.BASE_FILE])

    def test_an_evaluated_station_missing_from_the_metadata_fails(self):
        with self.assertRaises(ValueError):
            self.run_process([row("NO2", "ES5", "mediciones fijas", "9", "97")], [meta_row("ES1")], [])

    def test_too_few_stations_fails(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(A.CalidadAire, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            self.files(Path(d), [row("NO2", "ES1", "mediciones fijas", "9", "97")], [meta_row("ES1")], [])
            A.CalidadAire().process()


if __name__ == "__main__":
    unittest.main()
