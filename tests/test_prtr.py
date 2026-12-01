"""PRTR-España (pipeline/sources/es/prtr.py): reading the emissions, the complexes and the map page's markers, joining
them by name and postal code, the province names, and every limit that makes `process` fail."""

import contextlib
import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.sources.es import prtr as P

HEAD = "<?xml version='1.0' encoding='UTF-8'?><!--cite PRTR-España-->"


def emision(code, pollutant, kg, medium="Aire", method="M", year=2024, drop=None):
    tags = {"CodigoPRTR": code, "NombreDelComplejo": f"C{code}", "AnyoReferencia": year, "Contaminante": pollutant,
            "CantidadTotalkgporaño": kg, "MedioReceptor": medium, "Metodo": method}
    return "<Emision>" + "".join(f"<{k}>{v}</{k}>" for k, v in tags.items() if k != drop) + \
        "<Metodo_MCE><TipologiaMetodo>OTH</TipologiaMetodo></Metodo_MCE></Emision>"


def emissions_xml(*rows):
    return ET.fromstring(HEAD + "<ArrayOfEmisiones>" + "".join(rows) + "</ArrayOfEmisiones>")


def complejo(code, name, postal="08242", address="FORNAL", province="Barcelona", activity="4.a.ii", municipality="Lugar"):
    tags = {"CodigoPRTR": code, "NombreDelComplejo": name, "EmpresaMatriz": "MATRIZ", "CodPRTRDEI": activity,
            "Direccion": address, "CodPostal": postal, "Municipio": municipality, "Provincia": province}
    return "<Complejo>" + "".join(f"<{k}>{v}</{k}>" for k, v in tags.items()) + "</Complejo>"


def complexes_xml(*rows):
    return ET.fromstring(HEAD + "<ArrayOfComplejo>" + "".join(rows) + "</ArrayOfComplejo>")


def marker(id_, name, address="FORNAL", postal="08242 Barcelona", lat=41.5, lng=1.9, icon=4):
    return (f'markerData.push({{lat: {lat:.6f}, lng: {lng:.6f}, icon: {icon}, popup: "<a href=\'/Informes/'
            f'fichacomplejo.aspx?Id_Complejo={id_}\'><b>{name}</b><br>{address}<br>{postal}</a>"}});')


# The 52 province names as the complexes file writes them.
PRTR_PROVINCES = [
    "Alava", "Albacete", "Alicante/Alacant", "Almería", "Ávila", "Badajoz", "Balears (Illes)", "Barcelona", "Burgos",
    "Cáceres", "Cádiz", "Castellón/Castelló", "Ciudad Real", "Córdoba", "Coruña (A)", "Cuenca", "Girona", "Granada",
    "Guadalajara", "Guipúzcoa", "Huelva", "Huesca", "Jaén", "León", "Lleida", "Rioja (La)", "Lugo", "Madrid", "Málaga",
    "Murcia", "Navarra", "Ourense", "Asturias", "Palencia", "Palmas (Las)", "Pontevedra", "Salamanca",
    "Santa Cruz de Tenerife", "Cantabria", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo",
    "Valencia/València", "Valladolid", "Vizcaya", "Zamora", "Zaragoza", "Ceuta", "Melilla",
]


class ParseTest(unittest.TestCase):
    def test_only_air_rows_of_the_six_pollutants(self):
        got = P.emissions(emissions_xml(
            emision(4, "Metano (CH4)", "218.000"), emision(4, "Dióxido de carbono (CO2)", "8240000.0", method="C"),
            emision(4, "Monóxido de carbono (CO)", "2130"), emision(4, "Amoniaco (NH3)", "5", medium="Agua"),
            emision(7, "Partículas (PM10)", "0.5", method="E")))
        self.assertEqual(got, {"4": {"ch4": [218.0, "M"], "co2": [8240000.0, "C"]}, "7": {"pm10": [0.5, "E"]}})
        self.assertEqual(set(P.POLLUTANTS.values()), {"co2", "nox", "sox", "pm10", "nh3", "ch4"})

    def test_the_emissions_fail_on_another_year_a_missing_tag_a_repeat_or_an_unknown_method(self):
        for rows, msg in [((emision(4, "Metano (CH4)", 1, year=2023),), "not 2024"),
                          ((emision(4, "Metano (CH4)", 1, drop="Metodo"),), "without <Metodo>"),
                          ((emision(4, "Metano (CH4)", 1), emision(4, "Metano (CH4)", 2)), "two ch4 rows"),
                          ((emision(4, "Metano (CH4)", 1, method="X"),), "method 'X'")]:
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg):
                P.emissions(emissions_xml(*rows))

    def test_complexes_read_only_the_wanted_ones_by_province_name(self):
        root = complexes_xml(complejo(2, "QUALITY CHEMICALS, S.L.L.", postal="8242"),
                             complejo(8095, "OLD", activity="%%CodPRTRDEI%%"),
                             complejo(9, "KNAUF", activity="1.c.ii (b)", province="Lleida", postal="08000"))
        got = P.complexes(root, ["2", "9"])
        self.assertEqual(got["2"], {"name": "QUALITY CHEMICALS, S.L.L.", "sector": "4", "activity": "4.a.ii",
                                    "address": "FORNAL", "postal": "08242", "municipality": "Lugar", "province": "08"})
        self.assertEqual((got["9"]["sector"], got["9"]["activity"], got["9"]["province"]), ("1", "1.c.ii", "25"))
        self.assertNotIn("8095", got)  # template text in a row nobody asked for
        with self.assertRaisesRegex(ValueError, "not an E-PRTR one"):
            P.complexes(root, ["8095"])
        self.assertNotIn("MATRIZ", repr(got))  # the parent company is never read

    def test_every_province_name(self):
        codes = [P.province_code(n) for n in PRTR_PROVINCES]
        self.assertEqual(sorted(codes), [f"{i:02d}" for i in range(1, 53)])
        self.assertEqual([P.province_code(n) for n in ("Alava", "Coruña (A)", "Guipúzcoa", "Vizcaya", "Valencia/València")],
                         ["01", "15", "20", "48", "46"])
        for bad in ("Atlantis", "", "Santa Cruz"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                P.province_code(bad)

    def test_markers(self):
        page = "\n".join(["var markerData = [];", marker(1, "MIQUEL Y COSTAS & MIQUEL", lat=41.452668, lng=2.200479),
                          marker(2, "A &amp; B, S.A.", address="C/ ÁLAMO"),
                          marker(11572, "INDALVA, S.L.", lat=679770.0, lng=4220935.0, postal="03300 Alicante/Alacant")])
        got = P.markers(page)
        self.assertEqual([m["id"] for m in got], ["1", "2"])  # the UTM one is dropped
        self.assertEqual(got[0], {"id": "1", "lat": 41.45267, "lon": 2.20048, "sector": "4",
                                  "name": "MIQUEL Y COSTAS & MIQUEL", "address": "FORNAL", "postal": "08242"})
        self.assertEqual((got[1]["name"], got[1]["address"]), ("A & B, S.A.", "C/ ÁLAMO"))
        with self.assertRaisesRegex(ValueError, "another shape"):
            P.markers("markerData.push({lat: 1, lng: 2});")

    def test_fold(self):
        self.assertEqual(P.fold("Miquel y Costas &amp; Miquel, S.A."), "MIQUELYCOSTASYMIQUELSA")
        self.assertEqual(P.fold("RECICLADOS RIBERA DEL XÚQUER, SL"), P.fold("Reciclados Ribera del Xuquer SL"))


class JoinTest(unittest.TestCase):
    CX = {"1": {"name": "Miquel y Costas & Miquel", "postal": "08242", "address": "FORNAL"},
          "2": {"name": "PLANTA, S.A.", "postal": "46000", "address": "Camí Vell 1"},
          "3": {"name": "DOS PLANTAS", "postal": "46000", "address": "A"},
          "4": {"name": "SIN MARCA", "postal": "46000", "address": "A"},
          "5": {"name": "EPIFANIO", "postal": "47000", "address": "B"}}
    MARKS = [{"id": "9", "name": "MIQUEL Y COSTAS &amp; MIQUEL", "postal": "08242", "address": "X", "lat": 41.5, "lon": 1.9},
             {"id": "10", "name": "PLANTA SA", "postal": "46000", "address": "CAMI VELL 1", "lat": 39.4, "lon": -0.4},
             {"id": "11", "name": "PLANTA SA", "postal": "46000", "address": "OTRA", "lat": 39.4, "lon": -0.4},
             # two equally good markers 5 km apart: two places, the name does not decide
             {"id": "12", "name": "DOS PLANTAS", "postal": "46000", "address": "A", "lat": 39.4, "lon": -0.4},
             {"id": "13", "name": "DOS PLANTAS", "postal": "46000", "address": "A", "lat": 39.445, "lon": -0.4},
             # two markers of the same complex some 300 m apart: one place, the first is taken
             {"id": "14", "name": "EPIFANIO", "postal": "47000", "address": "B", "lat": 41.6, "lon": -4.7},
             {"id": "15", "name": "EPIFANIO", "postal": "47000", "address": "B", "lat": 41.6027, "lon": -4.7}]

    def test_name_and_postal_code_then_the_address_then_one_place(self):
        placed, unplaced = P.join(self.CX, ["5", "4", "3", "2", "1"], self.MARKS)
        self.assertEqual({c: m["id"] for c, m in placed.items()}, {"1": "9", "2": "10", "5": "14"})
        self.assertEqual(unplaced, ["3", "4"])  # two equally good markers far apart; none


class AssembleTest(unittest.TestCase):
    def setUp(self):
        for name, v in (("MIN_MARKERS", 1), ("MIN_COMPLEXES", 1)):
            patcher = mock.patch.object(P, name, v)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.cx = {str(c): {"name": f"C{c}", "sector": "1", "activity": "1.a", "address": "A", "postal": "28001",
                            "municipality": "Madrid", "province": "28"} for c in range(1, 5)}
        self.marks = [{"id": str(c), "name": f"C{c}", "postal": "28001", "address": "A", "lat": 40.4, "lon": -3.7,
                       "sector": "1"} for c in range(1, 4)]

    def test_totals_count_the_unplaced(self):
        em = {"1": {"co2": [1_000_000.0, "M"]}, "2": {"co2": [2_000_000.0, "C"], "nox": [500.0, "E"]},
              "4": {"nox": [123.4567, "M"]}}
        doc = P.assemble(em, self.cx, self.marks)
        self.assertEqual([f["code"] for f in doc["facilities"]], ["1", "2"])
        self.assertEqual([u["code"] for u in doc["unplaced"]], ["4"])
        self.assertEqual(doc["totals"]["co2"], {"t": 3000.0, "facilities": 2})
        self.assertEqual(doc["totals"]["nox"], {"t": 0.6, "facilities": 2})
        self.assertEqual(doc["facilities"][1]["r"], {"co2": [2000.0, "C"], "nox": [0.5, "E"]})
        self.assertEqual(doc["unplaced"][0]["r"], {"nox": [0.1235, "M"]})  # 4 significant figures
        self.assertEqual(P.tonnes(0.000218), 2.18e-07)

    def test_it_fails_on_the_limits(self):
        em = {str(c): {"co2": [1000.0, "M"]} for c in range(1, 5)}
        with self.assertRaisesRegex(ValueError, r"1 complexes unplaced .* holding 1 t of CO2"):
            P.assemble(em, self.cx, self.marks)  # 25 % of the CO2 unplaced, over 0.5 %
        em["4"] = {"nox": [1.0, "M"]}
        P.assemble(em, self.cx, self.marks)  # no CO2 lost: fine
        for limits, msg in [({"MIN_MARKERS": 4}, "markers in Spain"), ({"MIN_COMPLEXES": 5}, "complexes with releases"),
                            ({"MAX_UNPLACED": 0}, "unplaced")]:
            with self.subTest(limits=limits), mock.patch.multiple(P, **limits), self.assertRaisesRegex(ValueError, msg):
                P.assemble(em, self.cx, self.marks)
        with self.assertRaisesRegex(ValueError, "missing from the inventory"):
            P.assemble({"99": {"co2": [1.0, "M"]}}, self.cx, self.marks)


class ProcessTest(unittest.TestCase):
    def test_process_reads_the_raw_files_and_names_the_download_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            with zipfile.ZipFile(raw / P.EMISSIONS_FILE, "w") as z:
                z.writestr("[Content_Types].xml", "<Types/>")
                z.writestr(P.EMISSIONS_XML, HEAD + "<ArrayOfEmisiones>" + emision(1, "Metano (CH4)", "2500")
                           + "</ArrayOfEmisiones>")
            with zipfile.ZipFile(raw / P.COMPLEXES_FILE, "w") as z:
                z.writestr(P.COMPLEXES_XML, HEAD + "<ArrayOfComplejo>" + complejo(1, "UNO") + "</ArrayOfComplejo>")
            (raw / P.GIS_FILE).write_text(marker(5, "UNO"), encoding="utf-8")
            (raw / P.LIST_FILE).write_text("emisiones2024.zip emisiones2025.zip", encoding="utf-8")
            src = P.Prtr()
            out = io.StringIO()
            with mock.patch.object(P.Prtr, "raw_dir", raw), mock.patch.multiple(P, MIN_MARKERS=1, MIN_COMPLEXES=1), \
                    mock.patch.object(P, "read_manifest", return_value={P.EMISSIONS_FILE: {"retrieved": "2026-12-01T10:00:00+00:00"}}), \
                    contextlib.redirect_stdout(out):
                doc = src.process()
        self.assertEqual(doc["vintage"], "PRTR-España 2024; files of 1 December 2026")
        self.assertEqual(doc["facilities"][0]["r"], {"ch4": [2.5, "M"]})
        self.assertEqual((doc["facilities"][0]["lat"], doc["facilities"][0]["province"]), (41.5, "08"))
        self.assertIn("lists emisiones2025.zip", out.getvalue())
        self.assertFalse(P.newer_year("emisiones2024.zip"))


if __name__ == "__main__":
    unittest.main()
