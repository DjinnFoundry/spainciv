"""sources/es/miteco_calidad_zonal.py: GECOS's tables of the real shape (decimal comma, thousands dot, empty cells,
the TIEPI and NIEPI tables, Spain's file whose NIEPI table is called tblDatosTIEPI, the communities' page by
«Autonomía»), the years of the select, and the
identities process() checks: causes against the index, a province's TOTAL against its zones, Spain against the
provinces, and the one gap allowed (Ceuta, 2010)."""

import copy
import json
import unittest

from pipeline.core.paths import ROOT
from pipeline.sources.es import miteco_calidad_zonal as G
from pipeline.sources.es.provinces import PROVINCES

INTERIM = ROOT / "data/interim/es/miteco_calidad_zonal.json"
HEAD = ("<tr><th colspan=4></th><th colspan=3><strong>PROGRAMADAS</strong></th><th colspan=6><strong>IMPREVISTOS</strong>"
        "</th><th></th></tr><tr><th>{first}</th><th>Zona</th><th class='dt-body-right'>Potencia instalada (MVA)</th>"
        "<th>Nº Suministros</th><th>Transporte</th><th>Distribución</th><th>Total</th><th>Generación</th>"
        "<th>Transporte</th><th>Terceros</th><th>Fuerza Mayor</th><th>Propias</th><th>Total</th><th>{index}</th></tr>")


def table(tid, first, index, rows):
    body = "".join("<tr>" + "".join(f"<td class='dt-body-right'>\n  {c} </td>" for c in r) + "</tr>" for r in rows)
    return (f"<table id='{tid}' border=1><thead>{HEAD.format(first=first, index=index)}</thead><tbody>{body}</tbody>"
            "</table>")


# Albacete 2021 as GECOS prints it (RC, RD, S, U and TOTAL; TIEPI hours, NIEPI counts), and one row with a thousands dot
TIEPI = [
    ["Albacete", "RC", "180,42", "56.191", "0,00", "0,31", "0,31", "0,00", "0,00", "0,52", "0,23", "0,86", "1,61", "1,91"],
    ["Albacete", "U", "1.250,00", "", "0,00", "0,10", "0,10", "0,00", "0,00", "0,10", "0,00", "0,30", "0,40", "0,50"],
    ["Albacete", "TOTAL", "1.430,42", "", "0,00", "0,13", "0,13", "0,00", "0,00", "0,15", "0,03", "0,37", "0,55", "0,68"],
]
NIEPI = [r[:4] + ["0,00", "0,12", "0,12", "0,00", "0,00", "0,59", "0,08", "2,11", "2,78", "2,902"] for r in TIEPI]


def page(tiepi=TIEPI, niepi=NIEPI, first="Provincia"):
    return ("<html><body><ul><li>TIEPI - 2021</li></ul>" + table("tblDatosTIEPI", first, "TIEPI", tiepi)
            + table("tblDatosNIEPI", first, "NIEPI", niepi) + "</body></html>")


class ParseTest(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual([G.number(x) for x in ("1.791,66", "0,00", "56.191", "", "2,902", "12")],
                         [1791.66, 0.0, 56191.0, None, 2.902, 12.0])
        with self.assertRaises(ValueError):
            G.number("1,2,3")

    def test_a_year_page(self):
        got = G.parse_year(page(), 2021)
        self.assertEqual(list(got), ["02"])
        rc = got["02"]["RC"]
        self.assertEqual((rc["mva"], rc["supplies"], rc["tiepi_total"], rc["niepi_total"]), (180.42, 56191, 1.91, 2.902))
        self.assertEqual(rc["tiepi"], {"p_transport": 0.0, "p_distribution": 0.31, "i_generation": 0.0,
                                       "i_transport": 0.0, "i_third": 0.52, "i_force": 0.23, "i_own": 0.86})
        self.assertEqual(sorted(got["02"]), ["RC", "T", "U"])
        self.assertIsNone(got["02"]["U"]["supplies"])  # an empty cell
        self.assertEqual(got["02"]["T"]["mva"], 1430.42)

    def test_a_changed_header_or_table_fails_loudly(self):
        with self.assertRaisesRegex(RuntimeError, "no header row"):
            G.parse_year(page().replace("<th>Fuerza Mayor</th>", "<th>Causa mayor</th>", 1), 2021)
        with self.assertRaisesRegex(RuntimeError, "no table tblDatosNIEPI"):
            G.parse_year(page().replace("tblDatosNIEPI", "otra"), 2021)
        with self.assertRaisesRegex(RuntimeError, "names INE does not use"):
            G.parse_year(page([["Albacet", *r[1:]] for r in TIEPI], [["Albacet", *r[1:]] for r in NIEPI]), 2021)
        with self.assertRaisesRegex(RuntimeError, "unknown zone"):
            G.parse_year(page([[r[0], "X", *r[2:]] for r in TIEPI], NIEPI), 2021)

    def test_a_communities_page(self):
        name = lambda rows, n: [[n, *r[1:]] for r in rows]  # noqa: E731
        got = G.parse_year(page(name(TIEPI, "Castilla - La Mancha"), name(NIEPI, "Castilla - La Mancha"), "Autonomía"),
                           2021, "ca")
        self.assertEqual(list(got), ["08"])  # INE's code of the community, from its INE name
        self.assertEqual(got["08"]["T"]["tiepi"]["i_own"], 0.37)
        with self.assertRaisesRegex(RuntimeError, "no header row"):  # a provinces' page read as communities
            G.parse_year(page(), 2021, "ca")
        with self.assertRaisesRegex(RuntimeError, "names INE does not use"):
            G.parse_year(page(name(TIEPI, "Albacete"), name(NIEPI, "Albacete"), "Autonomía"), 2021, "ca")

    def test_spain_reads_its_niepi_file_by_the_header(self):
        rows = [["2021", r[1], *r[2:]] for r in TIEPI]
        tiepi = table("tblDatosTIEPI", "Año", "TIEPI", rows)
        niepi = table("tblDatosTIEPI", "Año", "NIEPI", [["2021", r[1], *r[2:]] for r in NIEPI])  # GECOS's own id
        got = G.parse_spain(tiepi, niepi)
        self.assertEqual(got["2021"]["T"]["tiepi_total"], 0.68)
        self.assertEqual(got["2021"]["T"]["niepi_total"], 2.902)

    def test_years_from_the_select(self):
        html = ('<select class="x" id="Anyo" name="Anyo"><option>2021</option>\n<option>2020</option>\n'
                '<option>2003</option></select><select id="Agr"><option value="prov">Provincias</option></select>')
        self.assertEqual(G.years_offered(html), [2021, 2020, 2003])
        with self.assertRaisesRegex(RuntimeError, "Anyo"):
            G.years_offered("<select id='Agr'></select>")


def entry(mva, tiepi, causes=None):
    c = causes or {"p_transport": 0.0, "p_distribution": 0.0, "i_generation": 0.0, "i_transport": 0.0,
                   "i_third": 0.0, "i_force": 0.0, "i_own": tiepi}
    return {"mva": mva, "supplies": 10, "tiepi": c, "tiepi_total": tiepi, "niepi": dict(c), "niepi_total": tiepi}


def data(years=(2010, 2011)):
    """Every province with U 1 h on 100 MVA and RD 4 h on 100 MVA (TOTAL 2.5 h), Spain the same."""
    zones = lambda: {"U": entry(100, 1.0), "RD": entry(100, 4.0), "T": entry(200, 2.5)}  # noqa: E731
    provinces = {p: {str(y): zones() for y in years if (p, y) not in G.EXPLAINED} for p in PROVINCES}
    spain = {str(y): {"T": entry(200 * len(PROVINCES), 2.5)} for y in years}
    return provinces, spain, list(years)


class CheckTest(unittest.TestCase):
    def test_consistent_data_passes_with_ceuta_2010_missing(self):
        self.assertEqual(G.check(*data()), [])
        self.assertIn(("51", 2010), G.EXPLAINED)

    def test_any_other_gap_fails(self):
        provinces, spain, years = data()
        del provinces["28"]["2011"]
        self.assertTrue(any("2011: no rows for Madrid" in m for m in G.check(provinces, spain, years)))
        provinces, spain, years = data()
        provinces["51"]["2010"] = provinces["51"]["2011"]
        del provinces["51"]["2011"]
        self.assertTrue(any("2011: no rows for Ceuta" in m for m in G.check(provinces, spain, years)))

    def test_an_altered_total_fails(self):
        provinces, spain, years = data()
        provinces["02"]["2011"]["T"] = entry(200, 2.6)
        got = G.check(provinces, spain, years)
        self.assertTrue(any("Albacete 2011: TOTAL TIEPI 2.600 is not the MVA-weighted mean" in m for m in got))

    def test_causes_that_do_not_add_up_fail(self):
        provinces, spain, years = data()
        bad = entry(100, 1.0)
        bad["tiepi"]["i_own"] = 0.9  # 0.1 h short, beyond CAUSE_TOL
        provinces["02"]["2011"]["U"] = bad
        self.assertTrue(any("Albacete 2011 U: the TIEPI causes add up to 0.900" in m
                            for m in G.check(provinces, spain, years)))

    def test_spain_off_the_pool_fails(self):
        provinces, spain, years = data()
        spain["2011"]["T"] = entry(200 * len(PROVINCES), 2.7)
        self.assertTrue(any("2011: Spain's TIEPI 2.700" in m for m in G.check(provinces, spain, years)))


@unittest.skipUnless(INTERIM.exists(), "no interim data")
class RealDataTest(unittest.TestCase):
    def test_the_processed_file(self):
        d = json.loads(INTERIM.read_text())["data"]
        self.assertEqual(d["years"][0], 2003)
        self.assertEqual(set(d["provinces"]), set(PROVINCES))
        self.assertNotIn("2010", d["provinces"]["51"])
        self.assertEqual(d["provinces"]["02"]["2021"]["RC"]["mva"], 180.42)  # agregados, not desagregados (F242)
        self.assertEqual(G.check(copy.deepcopy(d["provinces"]), d["spain"], d["years"]), [])
        self.assertEqual(len(d["communities"]), 19)  # 17 communities, Ceuta and Melilla
        self.assertEqual(set(d["communities"]["05"]), {str(y) for y in d["years"]})


if __name__ == "__main__":
    unittest.main()
