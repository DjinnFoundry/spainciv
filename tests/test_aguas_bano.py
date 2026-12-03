"""Bathing waters: the report reader (sources/es/tools/aguas_bano_pdf.py) on made-up `pdftotext -layout` lines, the
source (sources/es/aguas_bano.py: codes, the 2024 join, the SHA256 guard) and the builder (build/spain_aguas.py:
placement, the worst class of a hex, the nearest point, names); the same rules on Spain's built aguas.json; and that the
US map never gets it."""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import builders_for
from pipeline.build import spain_aguas as B
from pipeline.core.geo import haversine_km
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import ROOT
from pipeline.sources.es import aguas_bano as A
from test_calidad_aire import xlsx

sys.path.insert(0, str(ROOT / "pipeline/sources/es/tools"))
import aguas_bano_pdf as T  # noqa: E402

SPAIN = ROOT / "sites/es/data"
CLASS_COLS = ["EXCELENTE", "BUENA", "SUFICIENTE", "INSUFICIENTE", "SIN CLASIFICAR", "TOTAL"]


def table(first: str, labels: list[str], rows: list[tuple[str, list[str]]]) -> list[str]:
    """A table as pdftotext -layout writes it: each value centred under its column's label; "" is a blank cell."""
    head, starts = f" {first:<28}", []
    for label in labels:
        starts.append(len(head))
        head += label + "     "
    out = [head, ""]
    for name, vals in rows:
        line = f" {name:<28}"
        for start, label, v in zip(starts, labels, vals):
            centre = start + len(label) // 2
            line = line.ljust(centre - len(v) // 2) + v
        out.append(line)
    return out


POINTS_2025 = """
                      Mapa 11. Clasificación de las aguas de baño 2025. Andalucía.

                                           Página 70 de 184
                      Informe Nacional de Calidad de Aguas de Baño

Almería

Marítimas

 MUNICIPIO              PUNTO DE MUESTREO                       PM EUROSTAT          CALIDAD ANUAL

 Adra                   PLAYA CENSO PM2                         ES61100003M04003A2     Excelente
 Málaga                 PLAYA SACABA PM1                        ES61700067M29067Ñ1     Sin Calificar
 Roquetas de Mar        PLAYA DE LA URBANIZACION PLAYA SERENA   ES61100079M04079I1
                                                                                       Excelente
                        PM1
 Almería                PLAYA ZAPILLO PM3                       ES61100013M04013J3     Excelente
 Castellón de la                                                                       Excelente
 Plana/Castelló de la   PLAYA DEL GURUGU PM1                    ES52200040M12040C1
 Plana
 Perelló (El)           PLAYA CALA DE LA BUENA PM1              ES51400104M43104D1     Excelente

Continentales

 MUNICIPIO              PUNTO DE MUESTREO                       PM EUROSTAT          CALIDAD ANUAL
 Lúcar                  BALSA CELA LÚCAR PM1                    ES61100061C04061A1     Sin clasificar
 Brazatortas            PANTANO EMBALSE CARBONERAS              ES42200024C13024A1      Buena
                        BRAZATORTAS PM1
"""


def report(sea_excellent: str = "5") -> str:
    """A 2025 report: the per-point tables above and Tablas 37-44 that add up to them (Andalucía: 5 excellent and 1
    unclassified at sea, 1 good and 1 unclassified inland), with `sea_excellent` in Tabla 38's Andalucía row."""
    lines = POINTS_2025.split("\n")
    lines += ["Tabla 37. Clasificación de las aguas de baño continentales distribuida por Autonomía.", ""]
    lines += table("CCAA", CLASS_COLS, [("ANDALUCÍA", ["", "1", "-", "-", "1", "2"]),
                                        ("TOTAL", ["-", "1", "-", "-", "1", "2"])])
    lines += ["", "Tabla 38. Clasificación de las aguas de baño marítimas distribuidas por Autonomía.", ""]
    total = str(int(sea_excellent) + 1)
    lines += table("CCAA", CLASS_COLS, [("ANDALUCÍA", [sea_excellent, "-", "-", "-", "1", total]),
                                        ("TOTAL", [sea_excellent, "-", "-", "-", "1", total])])
    lines += ["", "                                                   Página 180 de 184",
              "                                   Informe Nacional de Calidad de Aguas de Baño", ""]
    lines += ["Tabla 39. Resumen de la clasificación anual de las aguas de baño.", ""]
    s39 = [("EXCELENTE", ["5", "-", "5"]), ("BUENA", ["-", "1", "1"]), ("SUFICIENTE", ["-", "-", "-"]),
           ("INSUFICIENTE", ["-", "-", "-"])]
    lines += table("CLASIFICACIÓN 2025", ["MARÍTIMAS", "CONTINENTALES", "TOTAL"], s39)
    # a page break inside Tabla 39: the running head, then its header again
    lines += ["", "                       Página 181 de 184", "      Informe Nacional de Calidad de Aguas de Baño", ""]
    lines += table("CLASIFICACIÓN 2025", ["MARÍTIMAS", "CONTINENTALES", "TOTAL"],
                   [("SIN CLASIFICAR", ["1", "1", "2"]), ("TOTAL", ["6", "2", "8"])])
    evo = {"40": ["5", "1", "-", "-", "2"], "42": ["-", "1", "-", "-", "1"], "44": ["5", "-", "-", "-", "1"]}
    before = {"40": ["5", "-", "1", "1", "-"], "42": ["1", "-", "1", "-", "-"], "44": ["4", "-", "-", "1", "-"]}
    for n in ("40", "42", "44"):
        lines += ["", f"Tabla {n}. Evolución numérica de la clasificación de las aguas de baño.", ""]
        lines += table("CLASIFICACIÓN", ["2024", "2025"], [
            (c, [b, a]) for c, a, b in zip(["EXCELENTE", "BUENA", "SUFICIENTE", "INSUFICIENTE", "SIN CLASIFICAR"],
                                           evo[n], before[n])])
    lines += ["", "6.4. Anexo IV. Bibliografía."]
    return "\n".join(lines)


class ReportTest(unittest.TestCase):
    def test_rows_single_wrapped_and_coded(self):
        rows = T.points(report(), coded=True)
        got = [(r["kind"], r["code"], r["municipality"], r["point"], r["class"]) for r in rows]
        self.assertEqual(got, [
            ("M", "ES61100003M04003A2", "Adra", "PLAYA CENSO PM2", "excelente"),
            ("M", "ES61700067M29067Ñ1", "Málaga", "PLAYA SACABA PM1", "sin_clasificar"),  # a code with Ñ
            ("M", "ES61100079M04079I1", "Roquetas de Mar", "PLAYA DE LA URBANIZACION PLAYA SERENA PM1", "excelente"),
            ("M", "ES61100013M04013J3", "Almería", "PLAYA ZAPILLO PM3", "excelente"),
            ("M", "ES52200040M12040C1", "Castellón de la Plana/Castelló de la Plana", "PLAYA DEL GURUGU PM1",
             "excelente"),  # the class on the line above, the name over three
            ("M", "ES51400104M43104D1", "Perelló (El)", "PLAYA CALA DE LA BUENA PM1", "excelente"),  # «BUENA» a name
            ("C", "ES61100061C04061A1", "Lúcar", "BALSA CELA LÚCAR PM1", "sin_clasificar"),  # «Sin clasificar» too
            ("C", "ES42200024C13024A1", "Brazatortas", "PANTANO EMBALSE CARBONERAS BRAZATORTAS PM1", "buena"),
        ])
        self.assertEqual({r["community"] for r in rows}, {"01"})

    def test_the_tables_and_their_checks(self):
        text = report()
        tables, s39, evo = T.by_community(text), T.summary(text), T.evolution(text)
        self.assertEqual(tables["01", "C"]["excelente"], 0)  # a blank cell is 0
        self.assertEqual((tables["01", "M"]["excelente"], tables["total", "M"]["total"]), (5, 6))
        self.assertEqual(s39["total"]["sin_clasificar"], 2)  # read across the page break
        self.assertEqual((evo[2025]["sea"]["excelente"], evo[2024]["total"]["insuficiente"]), (5, 1))
        T.check(T.points(text, True), tables, s39, evo, 2025)

    def test_a_community_that_does_not_add_up_fails(self):
        text = report(sea_excellent="6")
        with self.assertRaisesRegex(ValueError, "2025 01 M: rows"):
            T.check(T.points(text, True), T.by_community(text), T.summary(text), T.evolution(text), 2025)

    def test_a_known_gap_must_stay_a_gap(self):
        text = report()
        with mock.patch.dict(T.KNOWN_GAPS, {(2025, "01", "M", "excelente"): -1}):
            with self.assertRaisesRegex(ValueError, "2025 01 M"):
                T.check(T.points(text, True), T.by_community(text), T.summary(text), T.evolution(text), 2025)

    def test_a_code_of_three_trailing_characters_is_read_whole(self):
        # Cartagena's Islas Menores beaches end in three characters: read as two, the «1» ended in the point's name
        self.assertEqual(T._split_known("PLAYA PARAISO PM1 ES62000016M30016AA1"),
                         [("PLAYA PARAISO PM1", None), ("ES62000016M30016AA1", "code")])
        self.assertEqual(T.CODE.search("x ES61100003M04003A2 y").group(0), "ES61100003M04003A2")
        self.assertIsNone(T.CODE.search("ES62000016M30016AA1B"))  # too long: never matched cut short

    def test_a_code_tail_left_in_a_name_fails(self):
        text = "\n".join(["Mapa 12. Clasificación de las aguas de baño 2025. Región de Murcia.", "", "Marítimas", "",
                         " MUNICIPIO    PUNTO DE MUESTREO        PM EUROSTAT          CALIDAD ANUAL",
                         " Cartagena    PLAYA PARAISO PM1 1      ES62000016M30016AA   Excelente", ""])
        with self.assertRaisesRegex(ValueError, "a code's tail left in the point name"):
            T.points(text, coded=True)
        whole = text.replace("PM1 1      ES62000016M30016AA ", "PM1        ES62000016M30016AA1")
        self.assertEqual([(r["code"], r["point"]) for r in T.points(whole, coded=True)],
                         [("ES62000016M30016AA1", "PLAYA PARAISO PM1")])

    def test_unknown_words_fail(self):
        with self.assertRaises(ValueError):
            T.class_id("Regular")
        with self.assertRaises(ValueError):
            T.community_code("Atlántida")
        self.assertEqual((T.community_code("C. Foral de Navarra"), T.community_code("CASTILLA – LA MANCHA")), ("15", "08"))


class SourceTest(unittest.TestCase):
    def test_the_code(self):
        self.assertEqual(A.parse_code("ES61100003M04003A2"), ("M", "04003"))  # Adra
        self.assertEqual(A.parse_code("ES61700067M29067Ñ1"), ("M", "29067"))
        self.assertEqual(A.parse_code("ES62000016M30016AA1"), ("M", "30016"))  # three trailing characters
        self.assertEqual(A.parse_code("ES62000016M30016AA"), ("M", "30016"))  # two, a well-formed code too
        self.assertIsNone(A.parse_code("ES62000016M30016AA1B"))
        self.assertEqual(A.parse_code("ES41100097C05097A1"), ("C", "05097"))
        self.assertIsNone(A.parse_code("ES611000"))

    def test_the_2024_join_by_name(self):
        samples = {"ES1": {"municipality_name": "Benicasim/Benicàssim", "name": "PLAYA DE VORAMAR  PM1"},
                   "ES2": {"municipality_name": "Adra", "name": "PLAYA CENSO PM2"},
                   "ES3": {"municipality_name": "Mojácar", "name": "PLAYA X PM1"},
                   "ES4": {"municipality_name": "Mojácar", "name": "PLAYA X PM1"}}
        rows = [{"municipality": "Benicasim/Benicàssim", "point": "PLAYA DE VORAMAR PM1", "class": "buena"},
                {"municipality": "ADRA", "point": "Playa Censo PM2", "class": "excelente"},
                {"municipality": "Mojácar", "point": "PLAYA X PM1", "class": "suficiente"},  # two points of that name
                {"municipality": "Carboneras", "point": "PLAYA Y PM1", "class": "buena"}]  # not in the workbook
        self.assertEqual(A.join_2024(rows, samples), {"ES1": "buena", "ES2": "excelente"})

    def test_the_samples_sheet(self):
        head = ["AÑO", "CCAA", "PROVINCIA", "MUNICIPIO", "ZONA DE BAÑO", "PM EUROSTAT", "PUNTO DE MUESTREO",
                "ETRS-89 LATITUD", "ETRS-89 LONGITUD", "FECHA MUESTREO", "HORA MUESTREO", "Enterococo", "E. coli"]
        rows = [head, ["2025", "ANDALUCIA", "Almería", "Adra", "PLAYA CENSO", "ES61100003M04003A2", "PLAYA CENSO PM2",
                       "36.7454", "-3.0213", "45810", "11:00", "10", "15"],
                ["2025", "ANDALUCIA", "Almería", "Adra", "PLAYA CENSO", "ES61100003M04003A2", "PLAYA CENSO PM2",
                 "36.7454", "-3.0213", "45790", "11:00", "10", "15"]]
        got = A.read_samples(rows)["ES61100003M04003A2"]
        self.assertEqual((got["n_samples"], got["first"], got["last"], got["lat"]), (2, "2025-05-13", "2025-06-02", 36.7454))

    def test_latest_published(self):
        page = '<a href="./docs/Base_de_datos_AB_2025.xlsx">Descargar datos 2025.</a> Descargar datos 2026'
        self.assertEqual(A.latest_published(page), 2026)
        self.assertIsNone(A.latest_published("<p>nada</p>"))

    def process(self, tamper: bool = False) -> dict:
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            for name in A.REPORTS.values():
                (raw / name).write_bytes(name.encode())
            head = "".join(f"# file={n} sha256={hashlib.sha256(n.encode()).hexdigest()}\n" for n in A.REPORTS.values())
            if tamper:
                (raw / A.REPORTS[2024]).write_bytes(b"revised")
            sheet = [["AÑO", "PROVINCIA", "MUNICIPIO", "ZONA DE BAÑO", "PM EUROSTAT", "PUNTO MUESTREO",
                      "ETRS-89 LATITUD", "ETRS-89 LONGITUD", "FECHA MUESTREO"]]
            (raw / A.SAMPLES[2024]).write_bytes(xlsx({"2024": sheet + [
                ["2024", "Almería", "Adra", "Z", "ES61100003M04003A2", "PLAYA CENSO PM2", "36.7", "-3.0", "45450"],
                ["2024", "Almería", "Adra", "Z", "ES61100003M04003B1", "PLAYA NUEVA PM1", "36.71", "-3.01", "45450"]]}))
            (raw / A.SAMPLES[2025]).write_bytes(xlsx({"BBDD 2025": sheet + [
                ["2025", "Almería", "Adra", "Z", "ES61100003M04003A2", "PLAYA CENSO PM2", "36.7454", "-3.0213", "45810"]]}))
            (raw / A.LANDING).write_text("Descargar datos 2025", encoding="utf-8")
            classes = raw / "aguas_bano.csv"
            classes.write_text(head + "year,community,kind,code,municipality,point,class\n"
                               "2025,01,M,ES61100003M04003A2,Adra,PLAYA CENSO PM2,excelente\n"
                               "2025,01,M,ES61100003M04003B1,Adra,PLAYA NUEVA PM1,insuficiente\n"
                               "2024,01,M,,Adra,PLAYA CENSO PM2,buena\n", encoding="utf-8")
            totals = raw / "aguas_bano_totales.csv"
            totals.write_text(head + "year,scope,community,class,count\n2025,total,,excelente,1\n", encoding="utf-8")
            with mock.patch.object(A.AguasBano, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(A, "CSV_PATH", classes), mock.patch.object(A, "TOTALS_PATH", totals), \
                    mock.patch.object(A, "read_manifest", return_value={
                        A.REPORTS[2025]: {"last_modified": "Mon, 24 Aug 2026 10:00:00 GMT"}}):
                return A.AguasBano().process()

    def test_the_interim(self):
        out = self.process()
        self.assertEqual(out["vintage"], "temporada 2025 (actualizado 24-08-2026)")
        a2, b1 = out["points"]["ES61100003M04003A2"], out["points"]["ES61100003M04003B1"]
        self.assertEqual((a2["kind"], a2["municipality"], a2["lat"], a2["coords_from"], a2["n_samples"]),
                         ("M", "04003", 36.7454, 2025, 1))
        self.assertEqual((a2["class_2025"], a2["class_2024"]), ("excelente", "buena"))
        # no 2025 samples: the 2024 position, no dates, and no 2024 class (the 2024 report has no row of its name)
        self.assertEqual((b1["lat"], b1["coords_from"], b1["n_samples"], b1["first"], b1["class_2024"]),
                         (36.71, 2024, 0, None, None))
        self.assertEqual(out["join_2024"], {"rows": 1, "matched": 1})
        self.assertEqual(out["totals"], [{"year": 2025, "scope": "total", "community": None, "class": "excelente",
                                          "count": 1}])

    def test_a_report_whose_sha256_changed_fails(self):
        with self.assertRaisesRegex(RuntimeError, "re-read it with tools/aguas_bano_pdf.py"):
            self.process(tamper=True)


# --- the builder -------------------------------------------------------------------------------------------------

GRID = HexGrid(radius=5.0, cols=12, rows=10)
# Two provinces: "04" the left half of the grid, "35" the right half; the top row is sea.
OWNER = [-1 if GRID.col_row(c)[1] == 0 else (0 if GRID.col_row(c)[0] < 6 else 1) for c in range(GRID.size)]
STATES = ["04", "35"]


class Proj:
    """lon/lat are map km, shifted: x = lon + 30; a point with lat over 34 is hidden under the inset box."""

    def __call__(self, lon, lat):
        return lon + 30, lat

    def occluded(self, lon, lat):
        return lat > 34


def square(geoid, name, province, lon0, lon1, lat0=25.0, lat1=35.0):
    ring = [[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]
    return {"geoid": geoid, "name": name, "state_fips": province, "centre": [(lon0 + lon1) / 2, 30.0], "rings": [ring]}


MUNIS = [square("04003", "Adra", "04", -11.0, -9.0), square("04904", "Balanegra", "04", -8.0, -7.0),
         square("35016", "Las Palmas de Gran Canaria", "35", 15.0, 17.0), square("36902", "Cerdedo-Cotobade", "36",
                                                                                   -5.0, -4.0),
         square("35099", "Faraway", "35", 84.0, 86.0)]


def point(code, lon=-10.0, lat=30.0, name="Adra"):
    kind, muni = A.parse_code(code)
    return {"name": "PLAYA X PM1", "municipality_name": name, "municipality": muni, "kind": kind, "lon": lon,
            "lat": lat}


class PlaceTest(unittest.TestCase):
    def place(self, points):
        return B.place(points, Proj(), GRID, OWNER, STATES, B.Towns(MUNIS))

    def test_in_its_municipality_out_of_it_or_without_a_usable_position(self):
        placed, off = self.place({
            "ES61100003M04003A1": point("ES61100003M04003A1"),  # inside Adra
            "ES61100003M04003B1": point("ES61100003M04003B1", lon=-8.96),  # some 3.5 km outside: kept
            "ES61100003M04003C1": point("ES61100003M04003C1", lon=-8.5),  # some 48 km outside: off
            "ES61100003M04003D1": point("ES61100003M04003D1", lat=435354.0),  # the decimal point lost: never guessed
            "ES61100003M04003E1": point("ES61100003M04003E1", lon=None, lat=None),
            "ES61100003M04003F1": point("ES61100003M04003F1", lat=34.5),  # under the Canary inset box
            "ES61100999M04999A1": point("ES61100999M04999A1", lon=-7.5, name="Balanegra"),  # 04999: by its name
        })
        self.assertEqual(sorted(placed), ["ES61100003M04003A1", "ES61100003M04003B1", "ES61100999M04999A1"])
        self.assertEqual(placed["ES61100003M04003A1"][:3], (20.0, 30.0, GRID.cell_at(20.0, 30.0)))
        self.assertEqual(placed["ES61100999M04999A1"][3], "04904")
        self.assertEqual(off, {"ES61100003M04003C1": "municipality", "ES61100003M04003D1": "coords",
                               "ES61100003M04003E1": "coords", "ES61100003M04003F1": "inset"})

    def test_off_the_land_of_its_province(self):
        # Las Palmas's outline reaches lon 15 (x 45), on a hex of "04": the nearest hex of "35" is within reach;
        # a point at x 115, east of the grid, is not
        placed, off = self.place({"ES70500016M35016A1": point("ES70500016M35016A1", lon=15.2, name="X"),
                                  "ES70500099M35099B1": point("ES70500099M35099B1", lon=85.0, name="X")})
        self.assertEqual(STATES[OWNER[placed["ES70500016M35016A1"][2]]], "35")
        self.assertEqual(off, {"ES70500099M35099B1": "province"})

    def test_a_merged_municipality(self):
        # the Ministry still codes Cotobade's points 36012, part of Cerdedo-Cotobade (36902) since 2016
        towns = B.Towns(MUNIS)
        self.assertEqual(B.municipality_of(point("ES11400012C36012A1", lon=-4.5, name="Cotobade"), towns), "36902")

    def test_the_worst_class_of_a_hex(self):
        self.assertEqual([B.worst([0, 1]), B.worst([0, 4]), B.worst([4, 4]), B.worst([2, 3, 0]), B.worst([])],
                         [1, 0, 4, 3, None])

    def test_names(self):
        names = {
            "PLAYA SAN MIGUEL DE CABO DE GATA PM1": "Playa San Miguel de Cabo de Gata",
            "PLAYA EL PALMER PM1": "Playa El Palmer",
            "RIO TAMBRE PINO PM1": "Rio Tambre Pino",  # the Ministry's spelling, no accent added
            "PLAYA CANTERAS (LAS) PM1": "Playa Las Canteras",  # the article first
            "PLAYA DE L'ARENAL PM1": "Playa de l'Arenal",
            "Playa Garrucha PM1": "Playa Garrucha",  # written in lower case: only the PM tag goes
            "PLAYA DELS PEIXETS PM1": "Playa dels Peixets",
            "PLATJA DE LES DELICIES PM1": "Platja de les Delicies",
            "PLAYA DE LA PLATJOLA I EL MORER PM1": "Playa de la Platjola i el Morer",  # the Catalan conjunction
            "PLAYA DEL MUNTANYAR I PM1": "Playa del Muntanyar I",  # the last word: a numeral
            "PLAYA TROYA I (AMÉRICAS I) PM3": "Playa Troya I (Américas I)",  # before or in brackets: a numeral
            "PLAYA PONTE DA TOXA (ISLA DE A TOXA) PM1": "Playa Ponte da Toxa (Isla de A Toxa)",  # a Galician article
            "PLAYA D'ALBERCUIX( PORT DE POLLENÇA) PM2": "Playa d'Albercuix (Port de Pollença)",
            "RIVERA DE ACEBO ACEBO 02 PM1": "Rivera de Acebo Acebo 02",
        }
        self.assertEqual({n: B.display(n) for n in names}, names)

    def test_names_without_their_municipality_and_with_the_article_first(self):
        # (name, the Ministry's municipality, inland): the name the map shows beside «Municipio (Provincia)»
        names = {
            ("EMBALSE SAN JUAN SAN MARTÍN DE VALDEIGLESIAS PM1", "San Martín de Valdeiglesias", True): "Embalse San Juan",
            ("RIO JERTE NAVACONCEJO 03 PM1", "Navaconcejo", True): "Rio Jerte 03",  # its number stays
            ("RIO ANNA ANNA PM1", "Anna", True): "Rio Anna",
            ("RIO BULLAQUE ROBLEDO (EL) 02 PM1", "Robledo (El)", True): "Rio Bullaque 02",
            ("EMBALSE BUENDIA BUENDÍA 02 PM1", "Buendía", True): "Embalse Buendia 02",  # accents aside
            ("EMBALSE DE BORNOS PM1", "Bornos", True): "Embalse de Bornos",  # not down to a preposition
            ("RIO BORNOS PM1", "Bornos", True): "Rio Bornos",  # not down to one word
            ("PLAYA LOURIDO - MUXIA PM1", "Muxía", False): "Playa Lourido",  # a beach: after a dash only
            ("PLAYA CALA SANTANYÍ PM1", "Santanyí", False): "Playa Cala Santanyí",  # the cove's name
            ("PLAYA CONFITAL (EL) PM1", "Palmas de Gran Canaria (Las)", False): "Playa El Confital",
            ("PLAYA POZO (EL)-EL VIEJO (GRANDES PLAYAS I) PM2", "Oliva (La)", False):
                "Playa El Pozo-El Viejo (Grandes Playas I)",
            ("PLAYA PERCHEL(EL) PM1", "Mogán", False): "Playa El Perchel",
            ("PLAYA PUERTO DE TAZACORTE (EL) PM3", "Tazacorte", False): "Playa El Puerto de Tazacorte",
            ("RIO TAMBRE PINO (O) PM1", "Pino (O)", False): "Rio Tambre O Pino",  # the municipality's article
            ("EMBALSE PRADA VEIGA (A) PM1", "Veiga (A)", True): "Embalse Prada",
            ("RIO CABE INCIO (O) PM2", None, True): "Rio Cabe Incio (O)",  # inland, municipality unknown: as written
        }
        self.assertEqual({k: B.display(*k) for k in names}, names)

    def test_a_point_number_only_where_two_names_meet(self):
        pts = {"A1": {"name": "PLAYA LOS URRUTIAS PM1", "municipality": "30016"},
               "A2": {"name": "PLAYA LOS URRUTIAS PM2", "municipality": "30016"},
               "B1": {"name": "PLAYA LOS URRUTIAS PM1", "municipality": "30035"},  # another municipality
               "C2": {"name": "PLAYA HONDA PM2", "municipality": "30016"}}  # one of its name: no number
        got = B.point_names(pts)
        self.assertEqual((got["A1"]["es"], got["A2"]["en"]), ("Playa Los Urrutias, punto 1", "Playa Los Urrutias, point 2"))
        self.assertEqual((got["B1"], got["C2"]), ("Playa Los Urrutias", "Playa Honda"))


class NearestTest(unittest.TestCase):
    def test_against_brute_force(self):
        import random
        rng = random.Random(7)
        pts = [(rng.uniform(-9, 3), rng.uniform(36, 43.5)) for _ in range(60)] + [(-15.4, 28.1), (-16.5, 28.3)]
        centres = [(rng.uniform(-9, 3), rng.uniform(36, 43.5)) for _ in range(40)] + [(-15.6, 28.0)]
        with countries.using("es"):
            got = B.nearest(centres, pts)
        for c, (k, km) in zip(centres, got):
            side = [p for p in pts if (p[0] < -12) == (c[0] < -12)]
            best = min(haversine_km(c, p) for p in side)
            self.assertLessEqual(km - best, 0.5)  # the plane's nearest is the sphere's, or within half a km
            self.assertAlmostEqual(km, haversine_km(c, pts[k]), places=6)
        self.assertEqual(got[-1][0], 60)  # a Canary hex finds the Canaries' point, never the peninsula's

    def test_a_side_without_points(self):
        with countries.using("es"):
            self.assertEqual(B.nearest([(-15.6, 28.0)], [(-3.7, 40.4)]), [None])


@unittest.skipUnless((SPAIN / B.FILE).exists(), "aguas.json not built")
class SpainFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((SPAIN / B.FILE).read_text())
        cls.world = json.loads((SPAIN / "world.json").read_text())

    def test_the_counts_are_the_reports(self):
        doc = self.doc
        n = len(doc["points"]["code"]) + len(doc["unplaced"])
        self.assertEqual(n, 2296)  # Tabla 39
        poor = sum(c == 3 for c in doc["points"]["class"]) + sum(u["class"] == 3 for u in doc["unplaced"])
        self.assertEqual(poor, 48)
        self.assertLessEqual(len(doc["unplaced"]), 0.01 * n)
        why = {u["code"]: u["why"] for u in doc["unplaced"]}
        # four latitudes without their decimal point and two points with no position in either workbook
        self.assertEqual(sorted(c for c, w in why.items() if w == "coords"), [
            "ES11100036M15036H2", "ES11200019M27019B2", "ES11200024C27024A2", "ES42100057C02057C1",
            "ES51400037M43037D1", "ES70500016M35016D1"])
        self.assertEqual({c[:10] for c, w in why.items() if w == "province"}, {"ES53100024"})  # Formentera's seven
        self.assertEqual(len(why), 13)
        # Cartagena's three-character codes join their workbook: placed, with a 2024 class
        k = doc["points"]["code"].index("ES62000016M30016AA1")
        self.assertEqual((doc["points"]["name"][k], doc["points"]["class_2024"][k] is not None), ("Playa Paraiso", True))
        self.assertIn("Formentera", doc["description"])

    def test_check_passes(self):
        with countries.using("es"):
            levels = [lvl for lvl, _ in B.check(SPAIN)]
        self.assertNotIn("FAIL", levels)

    def tampered(self, change, **patches) -> str:
        """check() on a copy of aguas.json that `change(doc, world)` edits, the interims at hand as on the real file;
        the one FAIL line, or "" when it passes."""
        import copy
        doc = copy.deepcopy(self.doc)
        change(doc, self.world)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / B.FILE).write_text(json.dumps(doc))
            (Path(tmp) / "world.json").write_text(json.dumps(self.world))
            with countries.using("es"), mock.patch.object(B, "store_web_dir", return_value=Path(tmp)), \
                    mock.patch.multiple(B, **patches) if patches else contextlib.nullcontext():
                lines = B.check(tmp)
        return next((m for lvl, m in lines if lvl == "FAIL"), "")

    def test_check_fails_on_each_broken_rule(self):
        pts = self.doc["points"]
        owner, fips = self.world["owner"], [x["fips"] for x in self.world["states"]]
        sea = next(c for c, o in enumerate(owner) if o < 0)
        other = next(c for c, o in enumerate(owner) if o >= 0 and fips[o] != fips[owner[pts["cell"][0]]])

        def drop(doc, _):
            for col in doc["points"].values():
                del col[0]

        def table_40(doc, _):
            evo = doc["totals"]["evolution"]
            evo["excelente"][evo["years"].index(doc["season"])] += 1

        def unplace(doc, _):  # 30 more off the map, as many points of each class as before
            for k in range(30):
                u = dict(doc["unplaced"][0], code=f"X{k}")
                doc["unplaced"].append(u)
                for col in doc["points"].values():
                    del col[next(j for j, c in enumerate(doc["points"]["class"]) if c == u["class"])]

        def cell(c):
            def change(doc, _):
                doc["points"]["cell"][0] = c
            return change

        def near(doc, _):
            doc["near"]["km"] = [None if v is None else v + 5 for v in doc["near"]["km"]]

        cases = {
            "drop a point": (drop, {}, "classes"),
            "Tabla 40": (table_40, {}, "Tabla 40 (total) is not Tabla 42 (inland) plus Tabla 44 (sea)"),
            "unplaced": (unplace, {}, "points unplaced, over 1%"),
            "sea cell": (cell(sea), {}, "points off land or over 15 km from their hex"),
            "gzip": (lambda d, w: None, {"GZIP_BUDGET": 1000}, "kB gzipped, over 1 kB"),
        }
        with countries.using("es"):  # the rules that need the interims: only where they are at hand
            interims = all((B.interim_dir() / f"{x}.json").exists() for x in ("_world", "siane", B.SOURCE))
        if interims:
            join = B.load_interim

            def poor_join(name):
                got = join(name)
                if name == B.SOURCE:
                    got = dict(got, join_2024=dict(got["join_2024"], matched=got["join_2024"]["rows"] // 2))
                return got

            cases |= {
                "another province": (cell(other), {}, "points on a hex of another province"),
                "near": (near, {}, "near of hex"),
                "join": (lambda d, w: None, {"load_interim": poor_join}, "the 2024 join matched"),
            }
        self.assertEqual(self.tampered(lambda d, w: None), "")  # the copy itself passes
        for name, (change, patches, want) in cases.items():
            with self.subTest(name):
                self.assertIn(want, self.tampered(change, **patches))

    def test_near_is_on_land_only(self):
        owner = self.world["owner"]
        km = self.doc["near"]["km"]
        self.assertTrue(all((v is None) == (owner[c] < 0) for c, v in enumerate(km)))


class CountriesTest(unittest.TestCase):
    def test_spain_only(self):
        self.assertIn("spain_aguas", builders_for("es"))
        self.assertNotIn("spain_aguas", builders_for("us"))
        self.assertEqual(B.check(ROOT / "nowhere"), [("NOTE", "aguas.json: missing (the bathing-water lens is off)")])


if __name__ == "__main__":
    unittest.main()
