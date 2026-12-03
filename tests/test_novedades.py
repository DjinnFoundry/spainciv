"""What's new (pipeline/build/spain_novedades.py) and the previous comparable period its sources keep (DECISIONS E200,
F76): each kind's figures and wording on small made-up data, the order and ids of the feed, its check(), and the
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
        self.assertEqual(broadband.by_code({"Madrid": 0.9}), {"28": 0.9})
        with self.assertRaisesRegex(RuntimeError, "unknown province names .*'Gerona'"):
            broadband.by_code({"Madrid": 0.9, "Gerona": 0.8})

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
        self.assertEqual((out["status"], out["_files"]), ({}, ["80109.csv"]))  # no status file: no stages
        import json

        point = lambda y, s: {"Anyo": y, "T3_TipoDato": s, "Valor": 1.0}
        status = [{"Nombre": "Total Nacional. Estructura Porcentual. Producto interior bruto. ", "Data": [point(2025, "X")]},
                  {"Nombre": "Total Nacional. Dato base. Producto interior bruto a precios de mercado. Precios corrientes. ",
                   "Data": [point(2025, "Avance"), point(2024, "Provisional"), point(2023, "Definitivo")]},
                  {"Nombre": "Almería. Dato base. Producto interior bruto. ", "Data": [point(2025, "Y")]}]
        out = process(InePib(), {"80109.csv": text, "80109_estado.json": json.dumps(status)})
        self.assertEqual(out["status"], {"2025": "Avance", "2024": "Provisional", "2023": "Definitivo"})
        self.assertEqual(out["_files"], ["80109.csv", "80109_estado.json"])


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


def weeks(last: str, n: int) -> list[str]:
    from datetime import date, timedelta

    end = date.fromisoformat(last)
    return [(end - timedelta(weeks=n - 1 - k)).isoformat() for k in range(n)]


NAMES = ["Álava", "Albacete", "Madrid"]
INDEX = {"01": 0, "02": 1, "28": 2}


class KindsTest(unittest.TestCase):
    """Each kind on small made-up data, in both languages."""

    def test_reservoirs_compare_the_week_before_and_a_year_earlier(self):
        from pipeline.build.spain_novedades import embalses

        dates = weeks("2026-11-24", 53)
        flat = lambda v: [v] * 51
        doc = {"dates": dates, "basins": [
            {"name": "Duero", "cells": [1, 2], "actual": flat(400) + [500, 520], "capacity": [1000] * 53},
            {"name": "Tajo", "cells": [3], "actual": flat(300) + [600, 590], "capacity": [1000] * 53},
            {"name": "Segura", "cells": [4], "actual": flat(None) + [None, None], "capacity": [100] * 53}]}
        it = embalses(doc)
        self.assertEqual((it["id"], it["date"], it["previous_date"]), ("embalses-2026-11-24", "2026-11-24", "2026-11-17"))
        # one figure and its comparison; the date is the period line's, the hm³ the first line's (E372)
        self.assertEqual(it["title"]["es"], "Embalses peninsulares al 55,5 %, 0,5 puntos más que la semana anterior")
        self.assertEqual(it["title"]["en"], "Peninsular reservoirs at 55.5%, 0.5 points up from the week before")
        texts = [l["text"]["es"] for l in it["lines"]]
        self.assertEqual(texts, ["1110 de 2000 hm³ (55,5 %); la semana anterior, 1100 hm³ (55,0 %)",
                                 "Hace un año, 35,0 % (semana del 25 de noviembre de 2025)",
                                 "Más subió: Duero, +2,0 puntos (52,0 %)", "Más bajó: Tajo, −1,0 punto (59,0 %)"])
        self.assertEqual([l.get("cells") for l in it["lines"][2:]], [[1, 2], [3]])
        self.assertEqual((it["open"], it["tag"], it["values"]["now_hm3"]), ({"lens": "embalses", "semana": "2026-11-24"}, "provisional", 1110))

    def test_reservoirs_say_the_same_when_the_change_rounds_to_zero_and_need_two_weeks(self):
        from pipeline.build.spain_novedades import embalses

        doc = {"dates": weeks("2026-11-24", 2), "basins": [{"name": "Duero", "cells": [], "actual": [5000, 5002],
                                                            "capacity": [10000, 10000]}]}
        it = embalses(doc)
        self.assertTrue(it["title"]["es"].endswith("al 50,0 %, igual que la semana anterior"), it["title"]["es"])
        self.assertTrue(it["title"]["en"].endswith("the same as the week before"))
        self.assertEqual(len(it["lines"]), 1)  # no year ago in the file, no basin moved at one decimal
        self.assertIsNone(embalses({"dates": ["2026-11-24"], "basins": doc["basins"]}))
        self.assertIsNone(embalses({"dates": ["2026-11-10", "2026-11-24"], "basins": doc["basins"]}))  # not a week apart
        self.assertIsNone(embalses(None))

    def test_tourist_dwellings_rank_provinces_by_absolute_change(self):
        from pipeline.build.spain_novedades import viviendas_turisticas

        src = {"period": "2026-05", "nation": {"dwellings": 900.0}, "provinces": {"01": 276.0, "02": 100.0, "28": 524.0},
               "previous": {"period": "2025-05", "nation": {"dwellings": 1000.0},
                            "provinces": {"01": 368.0, "02": 90.0, "28": 542.0}}}
        it = viviendas_turisticas(src, INDEX, NAMES)
        self.assertEqual((it["id"], it["date"], it["previous_date"]), ("viviendas_turisticas-2026-05", "2026-05-31", "2025-05-31"))
        self.assertEqual(it["title"]["es"], "Viviendas turísticas: 900, un 10,0 % menos que un año antes")
        self.assertEqual(it["title"]["en"], "Tourist dwellings: 900, down 10.0% from a year earlier")
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["900 en mayo de 2026; en mayo de 2025, 1000",
                          "Más bajaron: Álava (−92, −25,0 %), Madrid (−18, −3,3 %)", "Más subieron: Albacete (+10, +11,1 %)"])
        self.assertEqual([l.get("states") for l in it["lines"]], [None, [0, 2], [1]])
        # a count of five digits or more is rounded in the headline and exact in the first line
        big = viviendas_turisticas({**src, "nation": {"dwellings": 341001.0},
                                    "previous": {**src["previous"], "nation": {"dwellings": 381837.0}}}, INDEX, NAMES)
        self.assertEqual(big["title"]["es"], "Viviendas turísticas: unas 340.000, un 10,7 % menos que un año antes")
        self.assertEqual(big["title"]["en"], "Tourist dwellings: about 340,000, down 10.7% from a year earlier")
        self.assertEqual(big["lines"][0]["text"]["es"], "341.001 en mayo de 2026; en mayo de 2025, 381.837")
        self.assertEqual((it["lens"], it["tag"], it["period"]["es"]), ("tourist_homes", "experimental", "Mayo de 2026 frente a mayo de 2025"))
        self.assertIsNone(viviendas_turisticas({**src, "previous": None}, INDEX, NAMES))

    def test_appraised_value_ranks_provinces_by_percent_and_names_the_lowest(self):
        from pipeline.build.spain_novedades import valor_tasado

        src = {"year": 2026, "quarter": 2, "spain": 2355.0, "provinces": {"01": 1100.0, "02": 1100.0, "28": 1010.0},
               "previous": {"year": 2025, "quarter": 2, "spain": 2093.5, "provinces": {"01": 1000.0, "02": 1000.0, "28": 1000.0}}}
        it = valor_tasado(src, INDEX, NAMES)
        self.assertEqual((it["id"], it["date"], it["previous_date"]), ("valor_tasado-2026T2", "2026-06-30", "2025-06-30"))
        self.assertEqual(it["title"]["es"], "Vivienda libre tasada: 2355 €/m², un 12,5 % más que un año antes")
        self.assertEqual(it["period"]["en"], "Q2 2026 against Q2 2025")
        self.assertEqual(it["title"]["en"], "Appraised free-market housing: €2,355/m², up 12.5% from a year earlier")
        # a tie (Álava, Albacete) goes by name; the lowest is already among the three, so no line for it
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["2355,0 €/m² en el 2.º trimestre de 2026; un año antes, 2093,5 €/m²",
                          "Más subieron: Albacete (+10,0 %), Álava (+10,0 %), Madrid (+1,0 %)"])
        self.assertIsNone(valor_tasado({**src, "previous": None}, INDEX, NAMES))

    def test_padron_counts_municipalities_that_lost_and_places_the_extremes(self):
        from pipeline.build.spain_novedades import padron

        pop = lambda a, b: {"pop": {"2025": a, "2024": b}}
        src = {"year": 2025, "nation": {"2025": 1000, "2024": 990},
               "municipalities": {"01001": pop(90, 100), "02001": pop(50, 40), "28079": pop(300, 290), "28001": pop(None, None)},
               "provinces": {"01": pop(90, 100), "02": pop(50, 40), "28": pop(300, 290)}}
        names = {"01001": "Uno", "02001": "Dos", "28079": "Madrid"}
        it = padron(src, INDEX, NAMES, names, {"01001": 0, "28079": 3})
        # the share in words in the headline, the count in the first line (E372)
        self.assertEqual(it["title"]["es"], "Más o menos uno de cada tres municipios perdió población en un año")
        self.assertEqual(it["title"]["en"], "Roughly one in three municipalities lost population in a year")
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["1 de los 3 municipios con cifra en los dos años", "España: 1000, 10 más (+1,0 %)",
                          "Provincias que perdieron: Álava (−10)", "Municipio que más ganó: Dos (+10)",
                          "Municipio que más perdió: Uno (−10)"])
        # the extremes are municipalities, said so: a "Cádiz" there is not read as the province
        self.assertEqual([l["text"]["en"] for l in it["lines"][3:]],
                         ["Municipality that gained most: Dos (+10)", "Municipality that lost most: Uno (−10)"])
        self.assertEqual(it["lines"][4]["cells"], [0])
        self.assertNotIn("cells", it["lines"][3])  # no capital hex for 02001
        self.assertEqual((it["states"], it["lens"], it["id"], it["date"]), ([0], "density", "padron-2025", "2025-01-01"))
        self.assertNotIn("cells", it)
        self.assertIsNone(padron({**src, "nation": {"2025": 1000}}, INDEX, NAMES, names, {}))
        # no municipality with both years: no extremes, and no crash
        none = padron({**src, "municipalities": {"28001": pop(None, None)}}, INDEX, NAMES, names, {})
        self.assertFalse([l for l in none["lines"] if "Municipio" in l["text"]["es"]])

    def test_gdp_is_nominal_and_names_the_next_year_when_the_table_has_it(self):
        from pipeline.build.spain_novedades import pib

        src = {"year": 2024, "nation_series": {"2025": 1.69e12, "2024": 1.6e12, "2023": 1.5e12},
               "status": {"2025": "Avance", "2024": "Provisional", "2023": "Definitivo"},
               "series": {"01": {"2024": 110, "2023": 100}, "02": {"2024": 99, "2023": 100}, "28": {"2024": 120, "2023": 100}}}
        it = pib(src, INDEX, NAMES)
        self.assertEqual(it["title"]["es"], "PIB de España en 2024 (provisional): 1,60 billones de €, un 6,7 % más que en 2023, "
                                            "sin descontar la inflación")
        self.assertEqual(it["title"]["en"], "Spain's GDP in 2024 (provisional): €1.60 trillion, up 6.7% from 2023, inflation not "
                                            "taken out")
        self.assertEqual(it["period"], {"es": "2024 (provisional) frente a 2023 (definitivo)",
                                        "en": "2024 (provisional) against 2023 (final)"})
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["Más subieron: Madrid (+20,0 %), Álava (+10,0 %)", "Más bajó: Albacete (−1,0 %)",
                          "La tabla 80109 ya da España en 2025 (avance): 1,69 billones de € (+5,6 %)"])
        self.assertEqual(it["lines"][2]["text"]["en"], "Table 80109 already gives Spain in 2025 (advance estimate): "
                                                       "€1.69 trillion (+5.6%)")
        self.assertEqual((it["tag"], it["values"]["stage"], it["values"]["previous_stage"]),
                         ("provisional", "Provisional", "Definitivo"))
        # without INE's stage of the next year, no line for it; a final latest year has no tag
        bare = pib({**src, "status": {"2024": "Definitivo"}}, INDEX, NAMES)
        self.assertEqual(len(bare["lines"]), 2)
        self.assertNotIn("tag", bare)
        self.assertEqual(bare["period"]["es"], "2024 (definitivo) frente a 2023")
        self.assertIsNone(pib({**src, "nation_series": {"2024": 1.6e12}}, INDEX, NAMES))

    def test_broadband_moves_in_points(self):
        from pipeline.build.spain_novedades import banda_ancha

        src = {"year": 2025, "nation": 0.9792, "provinces": {"01": 0.99, "02": 0.95, "28": 0.999},
               "previous": {"year": 2024, "nation": 0.9613, "provinces": {"01": 0.98, "02": 0.96, "28": 0.97}}}
        it = banda_ancha(src, INDEX, NAMES)
        self.assertEqual(it["title"]["es"], "Cobertura a 100 Mbps: 97,9 % de los hogares, 1,8 puntos más que un año antes")
        self.assertEqual([l["text"]["en"] for l in it["lines"]],
                         ["Rose most: Madrid (+2.9 points), Álava (+1.0 point)", "Fell most: Albacete (−1.0 point)"])
        self.assertIsNone(banda_ancha({**src, "previous": None}, INDEX, NAMES))

    def test_airports_and_ports_list_the_largest_gains_and_falls(self):
        from pipeline.build.spain_novedades import aeropuertos, puertos

        infra = {"airports": [{"name": "A", "year": 2025, "enplanements": 110, "enplanements_prev": 100, "cell": 1},
                              {"name": "B", "year": 2025, "enplanements": 50, "enplanements_prev": 60, "cell": 2},
                              {"name": "C", "year": 2025, "enplanements": 7, "enplanements_prev": 7, "cell": 3}],
                 "ports": [{"id": "x", "cell": 5}, {"id": "y", "cell": 6}]}
        it = aeropuertos(infra)
        self.assertEqual(it["title"]["es"], "Aeropuertos de Aena: 167 pasajeros, igual que en 2024")
        self.assertEqual([(l["text"]["es"], l.get("cells")) for l in it["lines"]],
                         [("167 pasajeros en 2025; en 2024, 167", None), ("Más ganaron: A (+10)", [1]),
                          ("Más perdieron: B (−10)", [2])])
        self.assertEqual(it["values"], {"now": 167, "before": 167, "unit": "count"})
        self.assertIsNone(aeropuertos({"airports": [{**infra["airports"][0], "enplanements_prev": None}]}))
        src = {"year": 2025, "total": {"2025": 990, "2024": 1000},
               "ports": [{"id": "x", "name": "X", "tonnes": 500, "tonnes_prev": 520}, {"id": "y", "name": "Y", "tonnes": 490,
                                                                                        "tonnes_prev": 480}]}
        it = puertos(src, infra)
        self.assertEqual(it["title"]["en"], "Puertos del Estado: 990 tonnes, down 1.0% from 2024")
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["990 t en 2025; en 2024, 1000 t", "Más ganaron: Y (+10 t)", "Más perdieron: X (−20 t)"])
        big = puertos({**src, "total": {"2025": 556584674, "2024": 557757810}}, infra)
        self.assertEqual(big["title"]["es"], "Puertos del Estado: unos 560 millones de toneladas, un 0,2 % menos que en 2024")
        self.assertIsNone(puertos({**src, "total": {"2025": 990}}, infra))

    def test_fires_compare_the_year_before_and_the_mean_of_the_others(self):
        from pipeline.build.spain_novedades import incendios
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=10.0, cols=4, rows=4)
        ring = lambda x: [[x, 5.0], [x + 1, 5.0], [x + 1, 6.0], [x, 5.0]]
        fire = lambda y, ha, prov="Zamora", m=8: {"year": y, "month": m, "area_ha": ha, "province": prov, "rings": [ring(5.0)]}
        src = {"years": [2022, 2024], "fires": [fire(2022, 100), fire(2023, 300), fire(2024, 800), fire(2024, 50, "León", 7)]}
        it = incendios(src, grid, lambda lon, lat: (lon, lat), [0] * grid.size)
        self.assertEqual(it["title"]["es"], "Incendios de 2024: 850 ha quemadas, más de cuatro veces la media de 2022-2023")
        self.assertEqual(it["title"]["en"], "Wildfires of 2024: 850 ha burnt, over four times the 2022-2023 mean")
        self.assertEqual([l["text"]["es"] for l in it["lines"]],
                         ["850 ha en 2 perímetros del EFFIS; media de 2022-2023, 200 ha", "2023: 300 ha",
                          "Incendio de agosto en Zamora: 800 ha", "Incendio de julio en León: 50 ha"])
        self.assertEqual(it["lines"][2]["text"]["en"], "Fire of August in Zamora: 800 ha")
        self.assertEqual(it["lines"][2]["places"], ["Zamora"])
        self.assertTrue(it["lines"][2]["cells"])
        self.assertNotIn("cells", it)
        self.assertIsNone(incendios({"years": [2024, 2024], "fires": []}, grid, None, []))
        # no area in the earlier years: no mean to compare with, and no division by zero
        calm = incendios({"years": [2023, 2024], "fires": [fire(2024, 80, None)]}, grid, lambda lon, lat: (lon, lat),
                         [0] * grid.size)
        self.assertEqual(calm["title"]["es"], "Incendios de 2024: 80 ha quemadas")
        self.assertEqual(calm["lines"][0]["text"]["es"], "80 ha en 1 perímetro del EFFIS")
        self.assertEqual(calm["period"]["es"], "2024 frente a 2023")
        self.assertEqual(calm["lines"][2]["text"]["es"], "Incendio de agosto, sin provincia: 80 ha")

    def test_bathing_water_counts_the_poor_points_against_the_season_before(self):
        from pipeline.build.game_copy import headline_problems
        from pipeline.build.spain_novedades import aguas_bano

        evo = {"years": [2023, 2024, 2025], "excelente": [1900, 2010, 1989], "buena": [200, 174, 205],
               "suficiente": [40, 42, 39], "insuficiente": [30, 38, 48], "sin_clasificar": [20, 31, 15]}
        doc = {"season": 2025, "totals": {"evolution": evo},
               "points": {"cell": [7, 9, 9, 12], "class": [3, 0, 3, 2]}}
        it = aguas_bano(doc)
        self.assertEqual((it["id"], it["kind"], it["source"], it["open"]),
                         ("aguas_bano-2025", "aguas_bano", "sanidad_aguas_bano", {"lens": "aguas_bano"}))
        self.assertNotIn("lens", it)  # its lens owns a panel: a click on the card keeps the feed (the button opens it)
        self.assertEqual(it["title"]["es"], "Agua de baño insuficiente en 48 puntos, 10 más que en 2024")
        self.assertEqual(it["title"]["en"], "Poor bathing water at 48 points, 10 more than in 2024")
        for lang in ("es", "en"):
            self.assertEqual(headline_problems(it["title"][lang], lang), [], it["title"][lang])
        self.assertEqual(it["cells"], [7, 9])  # the hexes of the poor points, once each
        self.assertEqual(it["values"], {"now": 48, "before": 38, "unit": "points"})
        self.assertEqual(it["lines"][3]["text"]["es"], "Insuficiente: 48 puntos; en 2024, 38")
        self.assertEqual(it["lines"][0]["text"]["en"], "Excellent: 1,989 points; in 2024, 2,010")
        fewer = aguas_bano({**doc, "totals": {"evolution": {**evo, "insuficiente": [30, 50, 48]}}})
        self.assertTrue(fewer["title"]["es"].endswith("2 menos que en 2024"), fewer["title"]["es"])
        self.assertIsNone(aguas_bano(None))  # no aguas.json: no item
        self.assertIsNone(aguas_bano({**doc, "totals": {"evolution": {**evo, "years": [2025]}}}))


class PriceMoversTest(unittest.TestCase):
    """A 'rose most' line lists only provinces that rose at the decimal shown (a downturn year must not print falls
    under it)."""

    NAMES = ["A", "B", "C", "D", "E"]

    def texts(self, changes, fmt=None):
        from pipeline.build.spain_novedades import price_movers

        lines = price_movers(changes, self.NAMES, *([fmt] if fmt else []))
        return [l["text"]["es"] for l in lines], [l["text"]["en"] for l in lines], [l.get("states") for l in lines]

    def test_all_falls_list_the_largest_falls(self):
        es, en, states = self.texts({0: -1, 1: -2, 2: -3, 3: -4, 4: -5})
        self.assertEqual(es, ["Más bajaron: E (−5,0 %), D (−4,0 %), C (−3,0 %)"])
        self.assertEqual(en, ["Largest falls: E (−5.0%), D (−4.0%), C (−3.0%)"])
        self.assertEqual(states, [[2, 3, 4]])

    def test_a_mix_lists_only_the_rises_and_the_largest_fall(self):
        from pipeline.build.spain_novedades import points

        es, en, _ = self.texts({0: 2, 1: -2, 2: -3, 3: 0.01, 4: -5}, points)
        self.assertEqual(es, ["Más subieron: A (+2,0 puntos)", "Más bajó: E (−5,0 puntos)"])
        self.assertEqual(en, ["Rose most: A (+2.0 points)", "Fell most: E (−5.0 points)"])
        es, _, _ = self.texts({0: 2, 1: 1, 2: 0.5, 3: 0.2, 4: 0.1})
        self.assertEqual(es, ["Más subieron: A (+2,0 %), B (+1,0 %), C (+0,5 %)", "Menos subió: E (+0,1 %)"])

    def test_no_change_at_one_decimal_says_so(self):
        es, en, _ = self.texts({0: 0.01, 1: -0.04})
        self.assertEqual((es, en), (["Ninguna provincia cambió a un decimal"], ["No province changed at one decimal"]))
        self.assertEqual(self.texts({}), ([], [], []))


class EscasezTest(unittest.TestCase):
    """The water scarcity item (DECISIONS E420): the latest month against the month before, as MITECO compares them."""

    @staticmethod
    def doc(oct_limia="3"):
        return {"months": ["2026-09", "2026-10"], "plans": ["2026", "2026"], "cell_unit": [[5, 2, 0], [9, 1, 1], [12, 1, 2]],
                "units": [{"names": {"2026": "Limia"}, "scenario": "3" + oct_limia},
                          {"names": {"2018": "Órbigo"}, "scenario": "22", "parts": [
                              {"name": "Tuerto", "scenario": "33"}, {"name": "Órbigo", "scenario": "12"}]},
                          {"names": {"2026": "Támega-Manzanas"}, "scenario": "00"}]}

    def test_the_headline_passes_the_rules_and_says_the_same(self):
        from pipeline.build import spain_novedades as nv
        from pipeline.build.game_copy import headline_problems
        it = nv.escasez(self.doc())
        self.assertEqual(it["id"], "escasez-2026-10")
        self.assertEqual((it["date"], it["previous_date"]), ("2026-10-31", "2026-09-30"))
        self.assertEqual(it["title"]["es"], "Escasez de agua en las cuencas intercomunitarias: 2 unidades en emergencia, las mismas que en septiembre")
        self.assertEqual(it["title"]["en"], "Water scarcity in the intercommunity basins: 2 units in emergency, the same as in September")
        for lang in ("es", "en"):
            self.assertEqual(headline_problems(it["title"][lang], lang), [])
        self.assertEqual(it["lines"][0]["text"]["es"], "1 unidad en alerta en octubre de 2026")
        self.assertEqual(it["lines"][0]["text"]["en"], "1 unit on alert in October 2026")
        self.assertEqual(it["lines"][1]["places"], ["Limia", "Tuerto"])
        self.assertEqual(it["lines"][1]["cells"], [5, 6, 9])
        self.assertEqual(it["open"], {"lens": "escasez", "escasez_mes": "2026-10"})

    def test_the_emergency_list_sorts_as_spanish_does(self):
        from pipeline.build import spain_novedades as nv
        d = self.doc()
        d["units"][2]["scenario"] = "03"
        self.assertEqual(nv.escasez(d)["lines"][1]["places"], ["Limia", "Támega-Manzanas", "Tuerto"])

    def test_a_fall_and_a_single_unit(self):
        from pipeline.build import spain_novedades as nv
        it = nv.escasez(self.doc(oct_limia="2"))
        self.assertEqual(it["title"]["es"], "Escasez de agua en las cuencas intercomunitarias: 1 unidad en emergencia, 1 menos que en septiembre")
        self.assertIsNone(nv.escasez({"months": ["2026-10"], "units": [], "cell_unit": []}))


class FeedTest(unittest.TestCase):
    def test_newest_data_first_then_by_id_and_none_left_out(self):
        from pipeline.build.spain_novedades import feed

        items = [{"id": "b-2025", "date": "2025-12-31"}, None, {"id": "a-2025", "date": "2025-12-31"},
                 {"id": "c-2026", "date": "2026-11-24"}]
        self.assertEqual([i["id"] for i in feed(items)], ["c-2026", "a-2025", "b-2025"])

    def test_signs_and_units_at_the_decimals_shown(self):
        from pipeline.build.spain_novedades import points, signed, signed_pct

        self.assertEqual(signed(-5124), {"es": "−5124", "en": "−5,124"})
        self.assertEqual(signed(12000), {"es": "+12.000", "en": "+12,000"})
        self.assertEqual(signed(0.04, 1), {"es": "0,0", "en": "0.0"})
        self.assertEqual(signed_pct(-0.7), {"es": "−0,7 %", "en": "−0.7%"})
        self.assertEqual(points(1.04), {"es": "+1,0 punto", "en": "+1.0 point"})


def fixture_web(tmp: str, items: list[dict] | None) -> Path:
    import json

    web = Path(tmp)
    files = {
        "sources.json": [{"id": "boletin_hidrologico"}, {"id": "ine_padron"}, {"id": "aena_airports"}],
        "world.json": {"owner": [0, 0, -1, 1], "states": [{"fips": "01"}, {"fips": "02"}]},
        "lenses.json": {"lenses": [{"id": "density"}]},
        "embalses.json": {"dates": ["2026-11-17", "2026-11-24"], "basins": [{"actual": [10, 12]}, {"actual": [5, None]}]},
        "nation.json": {"nation": {"population": 1000}},
        "infrastructure.json": {"airports": [{"enplanements": 70}, {"enplanements": 30}]},
    }
    if items is not None:
        files["novedades.json"] = {"items": items}
    for name, doc in files.items():
        (web / name).write_text(json.dumps(doc))
    return web


def fixture_items() -> list[dict]:
    return [
        {"id": "embalses-2026-11-24", "kind": "embalses", "source": "boletin_hidrologico", "date": "2026-11-24",
         "previous_date": "2026-11-17", "lines": [{"text": "x", "cells": [0, 1]}], "open": {"lens": "embalses"},
         "values": {"now_hm3": 12, "before_hm3": 15}},
        {"id": "aeropuertos-2025", "kind": "aeropuertos", "source": "aena_airports", "date": "2025-12-31",
         "previous_date": "2024-12-31", "lines": [], "cells": [3], "values": {"now": 100}},
        {"id": "padron-2025", "kind": "padron", "source": "ine_padron", "date": "2025-01-01", "previous_date": "2024-01-01",
         "lines": [{"text": "y", "states": [1]}], "lens": "density", "values": {"now": 1000}},
    ]


class CheckTest(unittest.TestCase):
    def run_check(self, items):
        from pipeline.build.spain_novedades import check

        with tempfile.TemporaryDirectory() as tmp:
            return check(fixture_web(tmp, items))

    def test_a_good_feed_passes_and_notes_the_kinds_without_an_item(self):
        out = self.run_check(fixture_items())
        self.assertEqual([lv for lv, _ in out], ["PASS", "NOTE"], out)
        self.assertIn("valor_tasado", out[1][1])

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_failures(self):
        import copy

        cases = {
            "not in sources.json": lambda it: it[0].update(source="nope"),
            "not sorted": lambda it: it.reverse(),
            "duplicate ids": lambda it: it[2].update(id=it[0]["id"]),
            "not ISO": lambda it: it[1].update(date="31-12-2025"),
            "off the land": lambda it: it[0]["lines"][0]["cells"].append(2),
            "states index": lambda it: it[2]["lines"][0].update(states=[2]),
            "not in lenses.json": lambda it: it[2].update(lens="nope"),
            "with no nope.json": lambda it: it[0].update(open={"lens": "nope"}),
            "before_hm3 is not": lambda it: it[0]["values"].update(before_hm3=14),
            "padron: Spain": lambda it: it[2]["values"].update(now=999),
            "aeropuertos:": lambda it: it[1]["values"].update(now=99),
        }
        for what, change in cases.items():
            items = copy.deepcopy(fixture_items())
            change(items)
            out = self.run_check(items)
            self.assertEqual(out[0][0], "FAIL", what)
            self.assertIn(what, out[0][1])


if __name__ == "__main__":
    unittest.main()
