"""What's new (pipeline/build/spain_novedades.py) and the previous comparable period its sources keep (DECISIONS E196,
F75): each kind's figures and wording on small made-up data, the order and ids of the feed, its check(), and the
fields the sources add for it."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def process(src, files: dict[str, str]) -> dict:
    """A source's process() over made-up raw files."""
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            (Path(d) / name).write_text(text, encoding="utf-8")
        with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
            return src.process()


class PreviousPeriodSourcesTest(unittest.TestCase):
    def test_tourist_dwellings_keep_the_same_month_a_year_earlier(self):
        from pipeline.sources.es.viviendas_turisticas import IneViviendasTuristicas, year_before

        self.assertEqual(year_before(["2025M05", "2025M11", "2026M05"], "2026M05"), "2025M05")
        self.assertIsNone(year_before(["2025M11", "2026M05"], "2026M05"))
        head = "Total Nacional;Comunidades;Provincias;Municipios;Medida;Periodo;Total\n"
        rows = []
        for per, spain, madrid, muni in (("2026M05", "1.000", "600", "600"), ("2025M11", "900", "500", "500"),
                                        ("2025M05", "1.200", "700", "700")):
            rows += [f"Total Nacional;;;;Viviendas turísticas;{per};{spain}",
                     f"Total Nacional;13 Madrid;28 Madrid;;Viviendas turísticas;{per};{madrid}",
                     f"Total Nacional;13 Madrid;28 Madrid;28079 Madrid;Viviendas turísticas;{per};{muni}",
                     f"Total Nacional;01 Andalucía;04 Almería;;Viviendas turísticas;{per};400",
                     f"Total Nacional;01 Andalucía;04 Almería;04001 Abla;Viviendas turísticas;{per};400"]
        out = process(IneViviendasTuristicas(), {"39363.csv": head + "\n".join(rows) + "\n"})
        self.assertEqual((out["period"], out["provinces"]), ("2026-05", {"04": 400.0, "28": 600.0}))
        self.assertEqual(out["previous"], {"period": "2025-05", "nation": {"dwellings": 1200.0},
                                           "provinces": {"04": 400.0, "28": 700.0}})
        one_year = "\n".join(r for r in rows if "2025M05" not in r) + "\n"
        self.assertIsNone(process(IneViviendasTuristicas(), {"39363.csv": head + one_year})["previous"])

    def test_appraised_value_keeps_the_same_quarter_a_year_earlier(self):
        from pipeline.sources.es import valor_tasado
        from pipeline.sources.es.provinces import PROVINCES

        def rows(year, q, value, spain=True):
            out = [{"Año": str(year), "Trimestre": str(q), "Valor": str(value), "Régimen": "Libre", "CPRO": p,
                    "Provincia": "X", "Comunidad_Autónoma": "X", "CODAUTO": ""} for p in PROVINCES]
            if spain:
                out.append({"Año": str(year), "Trimestre": str(q), "Valor": str(value + 1), "Régimen": "Libre",
                            "CPRO": "null", "Provincia": "Total CCAA", "Comunidad_Autónoma": "Total nacional",
                            "CODAUTO": "0"})
            return out

        got = valor_tasado.latest(rows(2025, 2, 1000) + rows(2025, 3, 1100) + rows(2026, 2, 1200))
        self.assertEqual((got["year"], got["quarter"], got["spain"]), (2026, 2, 1201.0))
        self.assertEqual((got["previous"]["year"], got["previous"]["quarter"], got["previous"]["spain"]), (2025, 2, 1001.0))
        self.assertEqual(set(got["previous"]["provinces"]), set(PROVINCES))
        self.assertIsNone(valor_tasado.latest(rows(2025, 3, 1100) + rows(2026, 2, 1200))["previous"])

    def test_broadband_reads_every_june_and_the_provinces_by_name(self):
        from pipeline.sources.es import broadband

        header = ["Comunidad Autónoma", "Provincia", "Cob. 100Mbps condiciones máxima demanda\n(junio 2024)",
                  "Cob. 100Mbps condiciones máxima demanda\n(junio 2025)", "Cob. 1Gbps descarga condiciones máxima demanda\n(junio 2023)"]
        self.assertEqual(broadband.columns(header), {2024: 2, 2025: 3})
        sheet = [header, ["MADRID", "Madrid", "0.9", "0.95", "0.1"], ["GALICIA", "Ourense", "0.7", None, "0.1"]]
        self.assertEqual(broadband.june(sheet, 1, 2024), {"Madrid": 0.9, "Ourense": 0.7})
        self.assertEqual(broadband.june(sheet, 1, 2025), {"Madrid": 0.95})
        self.assertEqual(broadband.june(sheet, 1, 2023), {})
        self.assertEqual(broadband.PROVINCE_BY_NAME["Coruña, A"], "15")

    def test_ports_read_the_total_row_and_the_year_before(self):
        from pipeline.sources.es.transport import PORTS_YEAR, port_traffic

        sheet = [["Autoridad Portuaria", " Diciembre", None, "Acumulado desde Enero"], [None, "2024", "2025", "2024", "2025"],
                 ["A Coruña", "1331389.96", "1162959.77", "14690411.235", "13796560.719", "-6.08"],
                 ["Nueva", "0", "10", "", "1000.4", None],
                 ["TOTAL", "44518895.8", "45009199.1", "557757810.403", "556584674.429", "-0.21"]]
        traffic, total = port_traffic(sheet)
        self.assertEqual(traffic, {"A Coruña": (13796561, 14690411), "Nueva": (1000, None)})
        self.assertEqual(total, {str(PORTS_YEAR): 556584674, str(PORTS_YEAR - 1): 557757810})

    def test_gdp_keeps_spain_in_every_year(self):
        from pipeline.sources.es.ine import InePib
        from pipeline.sources.es.provinces import PROVINCES

        lines = ["Total Nacional;Valor;2025;1.690.012.000", "Total Nacional;Valor;2024;1.598.588.000"]
        lines += [f"{code} Provincia;Valor;{y};1.000" for code in PROVINCES for y in (2024, 2025)]
        text = "Provincias;Medida;Periodo;Total\n" + "\n".join(lines) + "\n"
        out = process(InePib(), {"80109.csv": text})
        self.assertEqual(out["nation_series"], {"2025": 1690012000000.0, "2024": 1598588000000.0})


class AirportChangeTest(unittest.TestCase):
    def test_aena_change_is_its_fraction_and_none_for_its_dashes(self):
        from pipeline.sources.es.transport import fraction

        self.assertAlmostEqual(fraction("2.9938804236429469E-2"), 0.029938804236429469)
        self.assertEqual(fraction("-1"), -1.0)
        for blank in ("---", "", None):
            self.assertIsNone(fraction(blank))

    def test_passengers_the_year_before_from_the_change(self):
        from pipeline.build.spain_infrastructure import passengers_before

        self.assertEqual(passengers_before({"passengers": 68178927, "passengers_change": 0.029938804236429469}), 66197066)
        self.assertEqual(passengers_before({"passengers": 1010, "passengers_change": 1.095435684647303}), 482)
        for a in ({"passengers": 10, "passengers_change": None}, {"passengers": 0, "passengers_change": -1.0},
                  {"passengers": None, "passengers_change": 0.1}):
            self.assertIsNone(passengers_before(a))


if __name__ == "__main__":
    unittest.main()
