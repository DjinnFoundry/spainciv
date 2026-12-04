"""pipeline/sources/es/ine_turismo_moviles.py on small made-up Tempus answers: the municipal and national series of a
month, the volume-limit body, the failures (another month, a value under 30, an unknown code, municipalities above
Spain or under 99 % of it, a missing month), and the zeros and hidden totals of the interim."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import ine_turismo_moviles as T


def series(code, value, year=2025, month=8, stage="Definitivo", kind="Dato base"):
    meta = [{"T3_Variable": "Tipo de dato", "Nombre": kind, "Codigo": ""},
            {"T3_Variable": "Concepto turístico", "Nombre": "Turistas", "Codigo": ""}]
    if code is not None:
        meta.append({"T3_Variable": "Municipios", "Nombre": f"Municipio {code}", "Codigo": code})
    data = [] if value is None else [{"Fecha": f"{year}-{month:02d}-01T00:00:00.000+02:00", "T3_TipoDato": stage,
                                      "T3_Periodo": f"M{month:02d}", "Anyo": year, "Valor": float(value)}]
    return {"COD": f"TMOV{code}", "MetaData": meta, "Data": data}


def answer(month=8, nation=1000, **munis):
    return [series(None, nation, month=month)] + [series(c, v, month=month) for c, v in munis.items()]


def month_of(m, nation=1000, a=600, b=395):
    return T.parse([series(None, nation, month=m), series("03031", a, month=m), series("28079", b, month=m)], 2025, m)


KNOWN = {"03031", "28079", "07901"}


class ParseTest(unittest.TestCase):
    def test_a_month_gives_spain_and_each_municipality(self):
        p = T.parse([series(None, 1000), series("03031", 600), series("28079", 380), series("07901", None)], 2025, 8)
        self.assertEqual(p, {"nation": 1000, "municipalities": {"03031": 600, "28079": 380}, "stage": "Definitivo"})

    def test_a_point_of_another_month_fails(self):
        with self.assertRaisesRegex(ValueError, "not 2025-08"):
            T.parse([series(None, 1000, month=7)], 2025, 8)

    def test_a_value_under_30_or_not_whole_fails(self):
        with self.assertRaisesRegex(ValueError, "at least 30"):
            T.parse([series(None, 1000), series("03031", 29)], 2025, 8)
        with self.assertRaisesRegex(ValueError, "at least 30"):
            T.parse([series(None, 1000), series("03031", 40.5)], 2025, 8)

    def test_another_stage_two_stages_or_another_kind_fails(self):
        with self.assertRaisesRegex(ValueError, "stage"):
            T.parse([series(None, 1000, stage="Avance")], 2025, 8)
        with self.assertRaisesRegex(ValueError, "stages"):
            T.parse([series(None, 1000), series("03031", 60, stage="Provisional")], 2025, 8)
        with self.assertRaisesRegex(ValueError, "Dato base"):
            T.parse([series(None, 1000), series("03031", 60, kind="Variación anual")], 2025, 8)

    def test_a_code_that_is_not_five_digits_or_no_national_series_fails(self):
        with self.assertRaisesRegex(ValueError, "code"):
            T.parse([series(None, 1000), series("3031", 60)], 2025, 8)
        with self.assertRaisesRegex(ValueError, "no national"):
            T.parse([series("03031", 60)], 2025, 8)

    def test_the_volume_limit_body_is_not_a_list(self):
        with self.assertRaisesRegex(ValueError, "not a list"):
            T.parse({"status": "No puede mostrarse por restricciones de volumen"}, 2025, 8)


class AssembleTest(unittest.TestCase):
    def months(self, **over):
        return {"domestic": [month_of(m) for m in range(1, 13)], "foreign": [month_of(m, 500, 455, 40) for m in range(1, 13)],
                **over}

    def test_missing_values_are_zero_and_hidden_is_spain_less_the_municipalities(self):
        foreign = [month_of(m, 500, 455, 40) for m in range(1, 13)]
        foreign[0] = T.parse([series(None, 500, month=1), series("03031", 496, month=1)], 2025, 1)
        a = T.assemble(self.months(foreign=foreign), KNOWN, 2025)
        self.assertEqual(a["municipalities"]["28079"]["foreign"][:2], [0, 40])
        self.assertEqual(a["municipalities"]["28079"]["domestic"], [395] * 12)
        self.assertEqual(a["hidden"]["domestic"], [5] * 12)
        self.assertEqual(a["hidden"]["foreign"][:2], [4, 5])
        self.assertEqual(a["nation"]["foreign"], [500] * 12)
        self.assertEqual(a["stage"]["domestic"], ["Definitivo"] * 12)
        self.assertNotIn("07901", a["municipalities"])

    def test_an_unknown_code_fails(self):
        with self.assertRaisesRegex(ValueError, "not in the Padrón"):
            T.assemble(self.months(), {"03031"}, 2025)

    def test_municipalities_above_spain_or_under_99_percent_fail(self):
        for nation in (994, 1100):  # the municipalities add up to 995
            dom = [month_of(m) for m in range(1, 13)]
            dom[5] = month_of(6, nation)
            with self.assertRaisesRegex(ValueError, "add up"):
                T.assemble(self.months(domestic=dom), KNOWN, 2025)

    def test_a_missing_month_fails(self):
        dom = [month_of(m) for m in range(1, 13)]
        dom[3] = None
        with self.assertRaisesRegex(ValueError, "11 months"):
            T.assemble(self.months(domestic=dom), KNOWN, 2025)


class FetchTest(unittest.TestCase):
    def test_one_request_per_month_and_table(self):
        files = T.IneTurismoMoviles().files()
        self.assertEqual(len(files), 24)
        self.assertIn(("domestic", "53464_202508.json", 8,
                       "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/53464?tip=AM&tv=96:16473&date=20250801:20250801"),
                      files)
        self.assertIn(("foreign", "52048_202501.json", 1,
                       "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/52048?tip=AM&tv=96:16420&date=20250101:20250101"),
                      files)

    def test_the_volume_limit_body_is_discarded_and_fails(self):
        src = T.IneTurismoMoviles()
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "x.json"
            bad.write_text(json.dumps({"status": "No puede mostrarse por restricciones de volumen"}))
            with mock.patch.object(T.IneTurismoMoviles, "download", return_value=bad), \
                    mock.patch.object(T.IneTurismoMoviles, "discard") as discard:
                with self.assertRaisesRegex(RuntimeError, "discarded"):
                    src.fetch()
            discard.assert_called_once_with("53464_202501.json")

    def test_process_reads_the_twelve_months_of_both_tables(self):
        src = T.IneTurismoMoviles()
        with tempfile.TemporaryDirectory() as tmp:
            for comp, name, m, _ in src.files():
                body = answer(m, 1000, **{"03031": 600, "28079": 395}) if comp == "domestic" else answer(m, 500, **{"07901": 495})
                (Path(tmp) / name).write_text(json.dumps(body))
            with mock.patch.object(T.IneTurismoMoviles, "raw_dir", Path(tmp)), \
                    mock.patch.object(T, "padron_codes", return_value=KNOWN):
                out = src.process()
        self.assertEqual(len(out["_files"]), 24)
        self.assertEqual(out["year"], 2025)
        self.assertEqual(out["municipalities"]["07901"], {"domestic": [0] * 12, "foreign": [495] * 12})
        self.assertEqual(out["tables"]["foreign"], "https://www.ine.es/jaxiT3/Tabla.htm?t=52048")


if __name__ == "__main__":
    unittest.main()
