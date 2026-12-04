"""The building code's radon zones by municipality (pipeline/sources/es/cte_radon.py, DECISIONS F295, A387), on a
trimmed copy of the appendix's table as the BOE's XML writes it: empty cells that carry the community and province
forward, a header repeated in the body, names with a final dot and bilingual provinces."""

from __future__ import annotations

import unittest

from pipeline.sources.es import cte_radon as R


def tr(*cells: str) -> str:
    return "<tr class=\"row_column_91\">" + "".join(
        f"<td><p class=\"cuerpo_tabla_izq\">{c}</p></td>" if c else "<td/>" for c in cells) + "</tr>"


HEAD = tr("Nombre CCAA", "Nombre provincias", "Municipios Zona 1", "Municipios Zona 2")
XML = ("<texto><p class=\"anexo_num\">APÉNDICE A</p><table><tr><td>otra</td></tr></table>"
       "<p class=\"anexo_num\">APÉNDICE B</p><table class=\"tabla_ancha\"><thead>" + HEAD + "</thead><tbody>"
       + tr("Comunidad de Madrid.", "Madrid.", "Alcalá de Henares.", "Collado Villalba.")
       + tr("", "", "", "El Escorial.")
       + tr("", "", "Los Baldios.", "")
       + HEAD
       + tr("Cataluña.", "Gerona / Girona.", "", "Calonge.")
       + tr("", "", "Masarac.", "Castell-Platja d’Aro.")
       + tr("", "", "L’Escala.", "")
       + tr("Galicia.", "Orense / Ourense.", "A Rúa.", "Ourense.")
       + tr("Galicia.", "Pontevedra.", "", "Cerdedo.")
       + tr("", "", "Cotobade.", "")
       + tr("Comunidad Valenciana.", "Valencia / València.", "", "Valencia.")
       + "</tbody></table><p>APÉNDICE C</p></texto>")

MUNIS = [{"geoid": g, "name": n, "state_fips": g[:2]} for g, n in [
    ("28005", "Alcalá de Henares"), ("28047", "Collado Villalba"), ("28054", "El Escorial"),
    ("17034", "Calonge i Sant Antoni"), ("17100", "Masarac i Vilarnadal"),
    ("17048", "Castell d'Aro, Platja d'Aro i s'Agaró"), ("17062", "L'Escala"),
    ("32073", "A Rúa"), ("32054", "Ourense"), ("36902", "Cerdedo-Cotobade"), ("46250", "València"),
]]


class ParseTest(unittest.TestCase):
    def test_rows_and_carry_forward(self):
        listed = R.listed(R.table_rows(XML))
        self.assertEqual(len(listed), 13)
        self.assertEqual(listed[:4], [("28", "Alcalá de Henares", 1), ("28", "Collado Villalba", 2),
                                      ("28", "El Escorial", 2), ("28", "Los Baldios", 1)])
        self.assertIn(("17", "L’Escala", 1), listed)
        self.assertEqual(sum(z == 2 for *_, z in listed), 7)

    def test_header_checked(self):
        with self.assertRaisesRegex(ValueError, "header"):
            R.table_rows(XML.replace("Municipios Zona 2", "Zona II", 1))
        with self.assertRaisesRegex(ValueError, "no table"):
            R.table_rows("<p>APÉNDICE A</p>")

    def test_province(self):
        self.assertEqual(R.province_code("La Coruña / A Coruña."), "15")
        self.assertEqual(R.province_code("Islas Baleares / Illes Balears."), "07")
        with self.assertRaisesRegex(ValueError, "unknown province"):
            R.province_code("Gerona / Lleida.")


class MatchTest(unittest.TestCase):
    def test_keys(self):
        self.assertIn("escala", R.keys("L'Escala"))
        self.assertIn("escala", R.keys("L’Escala") & R.keys("Escala, L'"))
        self.assertIn("rua", R.keys("A Rúa"))
        self.assertIn("valencia", R.keys("Valencia/València"))
        self.assertIn("el escorial", R.keys("Escorial, El"))

    def test_match(self):
        doc = R.parse(XML, MUNIS)
        self.assertEqual(doc["zones"], {"17034": 2, "17048": 2, "17062": 1, "17100": 1, "28005": 1, "28047": 2,
                                        "28054": 2, "32054": 2, "32073": 1, "36902": 2, "46250": 2})
        self.assertEqual(doc["rows"], 13)
        self.assertEqual([(x["name"], x["province"]) for x in doc["left_out"]], [("Los Baldios", "28")])
        self.assertEqual(doc["law"], "RD 732/2019 (BOE-A-2019-18528)")
        self.assertEqual(doc["vintage"], "RD 732/2019 (BOE 27-12-2019)")  # the legend's date of the list, not another's

    def test_aliases_resolve(self):
        for (province, name), code in R.ALIASES.items():
            self.assertEqual(code[:2], province, name)
            zones, _ = R.match([(province, name, 1)], [{"geoid": code, "name": "Renamed", "state_fips": province}])
            self.assertEqual(zones, {code: 1})

    def test_not_municipality_reported(self):
        entries = [(p, n, 1) for p, n in R.NOT_MUNICIPALITY]
        zones, left_out = R.match(entries, MUNIS)
        self.assertEqual(zones, {})
        self.assertEqual(len(left_out), len(R.NOT_MUNICIPALITY))
        self.assertTrue(all(x["why"] for x in left_out))

    def test_merge_takes_higher_zone(self):
        zones, _ = R.match([("36", "Cotobade", 1), ("36", "Cerdedo", 2)], MUNIS)
        self.assertEqual(zones, {"36902": 2})

    def test_twice_with_different_zones_fails(self):
        with self.assertRaisesRegex(ValueError, "listed in zones 1 and 2"):
            R.match([("28", "Collado Villalba", 1), ("28", "Collado Villalba", 2)], MUNIS)

    def test_unmatched_fails(self):
        with self.assertRaisesRegex(ValueError, "Villanueva del Nada"):
            R.match([("28", "Villanueva del Nada", 1)], MUNIS)

    def test_ambiguous_fails(self):
        twins = MUNIS + [{"geoid": "28999", "name": "Collado Villalba", "state_fips": "28"}]
        with self.assertRaisesRegex(ValueError, "28047"):
            R.match([("28", "Collado Villalba", 2)], twins)


if __name__ == "__main__":
    unittest.main()
