"""Public finance (Spain): the AEAT income tax pages, CONPREL budgets, the debt workbook and the lenses built from them.

The AEAT fixtures are real pages of the 2024 edition (tests/fixtures/hacienda, trimmed to the tables and menus read;
each keeps its source URL and Last-Modified). The rest is made up here, with numbers easy to check by hand.
"""

from __future__ import annotations

import json
import tempfile
import unittest
import unittest.mock
import zipfile
from decimal import Decimal
from pathlib import Path

from pipeline.build import spain_hacienda as H
from pipeline.core.lang import pick
from pipeline.core.xlsx import sheets
from pipeline.sources.es import aeat_irpf as A
from pipeline.sources.es import conprel as C
from pipeline.sources.es import deuda_viva as D

from lines_js import NODE, both, lines

FIXTURES = Path(__file__).parent / "fixtures" / "hacienda"


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def counts(declarations, tax, gross, inhabitants=1000, municipalities=1, **more) -> dict:
    return {"declarations": declarations, "holders": declarations, "municipalities": municipalities,
            "inhabitants": inhabitants, "gross_income": gross, "tax": tax, "returns_with_tax": declarations, **more}


class AeatPages(unittest.TestCase):
    def test_numbers_in_spanish_notation(self):
        self.assertEqual([A.number(t) for t in ("949", "29.252.545", "4.003.304", "1.946", "1,74", "-1.234")],
                         [949, 29252545, 4003304, 1946, 1.74, -1234])

    def test_secret_and_empty_cells_are_none(self):
        self.assertEqual([A.number(t) for t in ("S.E.", " S.E. ", "-", "")], [None] * 4)

    def test_zarzalejo(self):
        self.assertEqual(A.figures(page("zarzalejo.html")), {
            "declarations": 949, "holders": 1087, "municipalities": 1, "inhabitants": 1946,
            "gross_income": 29252545, "tax": 4003304, "returns_with_tax": 651})

    def test_a_secret_cell_reads_none(self):
        secret = page("zarzalejo.html").replace(">4.003.304<", ">S.E.<", 1)
        self.assertIsNone(A.figures(secret)["tax"])

    def test_a_page_without_the_figures_fails(self):
        with self.assertRaises(RuntimeError):
            A.figures("<html><body>no tables</body></html>")

    def test_province_menu_gives_its_municipalities_and_its_small_group(self):
        menu = dict(A.menus(page("madrid.html"))["Municipio"])
        self.assertTrue(menu["Zarzalejo-28183"].startswith("jrubik") and menu["Zarzalejo-28183"].endswith(".html"))
        self.assertEqual(A.SMALL.match("Agrupación municipios pequeños-28").group(1), "28")
        self.assertEqual(A.MUNICIPALITY.match("Zarzalejo-28183").groups(), ("Zarzalejo", "28183"))
        self.assertEqual(A.figures(page("madrid_small.html"))["municipalities"], 42)

    def test_link_to_raises_when_the_edition_changed(self):
        self.assertEqual(A.link_to('<a href="x.html">Datos</a>', "Datos"), "x.html")
        with self.assertRaises(RuntimeError):
            A.link_to('<a href="x.html">Otra cosa</a>', "Datos")


def synthetic_site() -> dict[str, str]:
    """A whole edition in four levels: home → Spain → one community → one province with two listed municipalities
    (one of them published under a wrong code, as Montesquiu in 2024) and its group of small ones."""
    def menu(label, items):
        return (f'<ul aria-label="{label}" role="menu">' +
                "".join(f'<li><a href="{h}" role="menuitem">{t}</a></li>' for t, h in items) + "</ul>")
    pages = {
        A.HOME: f'<a href="h1.html">{A.TO_SPAIN[0]}</a>',
        "h1.html": f'<a href="spain.html">{A.TO_SPAIN[1]}</a>',
        "spain.html": menu("CCAA", [("Total", "spain.html"), ("Cataluña", "cat.html")]),
        "cat.html": menu("Provincia", [("Barcelona", "bcn.html")]),
        "bcn.html": menu("Municipio", [("Figaró-Montmany-08134", "f.html"), ("Montesquiu-08134", "m.html"),
                                       ("Agrupación municipios pequeños-08", "s.html")]),
    }
    return pages | {"f.html": "", "m.html": "", "s.html": ""}


class AeatWalk(unittest.TestCase):
    def test_walk_follows_link_texts_and_fixes_known_wrong_codes(self):
        site = synthetic_site()
        with tempfile.TemporaryDirectory() as d:
            for name, text in site.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            got = A.walk(lambda names: [Path(d) / n for n in names])
        self.assertEqual(sorted(got["municipalities"]), ["08131", "08134"])
        self.assertEqual(got["municipalities"]["08131"][0], "Montesquiu")
        self.assertEqual(got["provinces"]["08"].name, "bcn.html")
        self.assertEqual(got["rest_of_province"]["08"].name, "s.html")

    def test_two_pages_under_one_code_fail(self):
        site = synthetic_site()
        site["bcn.html"] = site["bcn.html"].replace("Montesquiu-08134", "Otro-08134")
        with tempfile.TemporaryDirectory() as d:
            for name, text in site.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "CODE_FIXES"):
                A.walk(lambda names: [Path(d) / n for n in names])


class AeatCheck(unittest.TestCase):
    def data(self) -> dict:
        munis = {"28183": counts(949, 4003304, 29252545), "28079": counts(100, 1000, 9000)}
        rest = {"28": counts(51, 7000, 61000, municipalities=42)}
        province = counts(1100, 4011304, 29322545, inhabitants=3000, municipalities=44)
        spain = counts(1150, 4012304, 29332545, inhabitants=3000, municipalities=45)
        return {"year": 2024, "municipalities": munis, "rest_of_province": rest, "provinces": {"28": province},
                "spain": spain}

    def test_consistent_data_passes_and_gives_the_non_residents(self):
        self.assertEqual(A.check(self.data()), {"declarations": 50, "holders": 50, "gross_income": 10000,
                                                "tax": 1000, "returns_with_tax": 50})

    def test_amounts_may_be_off_by_their_rounding(self):
        data = self.data()
        data["provinces"]["28"]["tax"] += 1  # three cells rounded to the euro: up to 1,5 €
        A.check(data)
        data["provinces"]["28"]["tax"] += 1
        with self.assertRaisesRegex(RuntimeError, "province 28: tax"):
            A.check(data)

    def test_listed_plus_small_must_give_the_province(self):
        data = self.data()
        data["rest_of_province"]["28"]["declarations"] += 1
        with self.assertRaisesRegex(RuntimeError, "province 28: declarations"):
            A.check(data)

    def test_a_secret_cell_skips_its_sum(self):
        data = self.data()
        data["municipalities"]["28079"]["tax"] = None
        data["provinces"]["28"]["tax"] += 999
        A.check(data)

    def test_a_foral_province_fails(self):
        data = self.data()
        data["provinces"]["48"] = counts(1, 1, 1)
        with self.assertRaisesRegex(RuntimeError, "foral"):
            A.check(data)

    def test_spain_below_its_provinces_fails(self):
        data = self.data()
        data["spain"]["declarations"] = 1000
        with self.assertRaisesRegex(RuntimeError, "Spain: declarations"):
            A.check(data)


class Conprel(unittest.TestCase):
    def inventory(self) -> list[dict]:
        def row(i, code, entity, name, state="C"):
            return {"id": i, "codbdgel": code, "codente": entity, "nombreppal": name, "estado": state}
        return [row(1, "28183AA000", "28183AA000", "Zarzalejo"), row(1, "28183AA000", "28183OA001", "Zarzalejo", "E"),
                row(2, "51001ZZ000", "51001ZZ000", "Ceuta"), row(3, "28000DD000", "28000DD000", "Comunidad")]

    def test_only_ayuntamientos_and_autonomous_cities_by_ine_code(self):
        got = C.groups(self.inventory())
        self.assertEqual({i: (g["code"], g["state"]) for i, g in got.items()}, {1: ("28183", "C"), 2: ("51001", "C")})

    def test_chapter_keys(self):
        self.assertEqual([C.chapter_key("G", "1     "), C.chapter_key("I", "3"), C.chapter_key("G", "220.00")],
                         ["G1", "I3", None])

    def test_income_keys_are_articles_and_the_concepts_of_article_11(self):
        self.assertEqual([C.income_key(a) for a in ("42    ", "4t", "113   ", "115", "220   ", "1", "220.00")],
                         ["42", "4t", "113", "115", None, None, None])

    ZARZALEJO = {"name": "Zarzalejo", "chapters": {"G1": 600.0, "G6": 400.0, "G9": 50.0, "I1": 500.0, "I4": 300.0},
                 "programmes": {"132": 700.0, "338": 50.0, "920": 300.4},
                 "income": {"11": 450.0, "113": 400.0, "115": 50.0, "13": 50.0, "42": 290.0, "4t": 10.0}}

    def test_the_detail_must_add_up_to_its_chapters_within_a_euro(self):
        C.check_detail({"28183": self.ZARZALEJO})  # 1050.4 of programmes against 1050 of chapters 1-9

    def test_programme_groups_must_add_up_to_spending_chapters_1_to_9(self):
        # chapter 9 counts too: the old check of areas against chapters 1-7 would have taken this as right
        bad = {**self.ZARZALEJO, "programmes": {"132": 700.0, "920": 300.0}}
        with self.assertRaisesRegex(RuntimeError, "28183 \\(Zarzalejo\\): programme groups add up to 1000"):
            C.check_detail({"28183": bad})

    def test_income_articles_must_add_up_to_their_chapter(self):
        bad = {**self.ZARZALEJO, "income": {**self.ZARZALEJO["income"], "4t": 12.0}}
        with self.assertRaisesRegex(RuntimeError, "28183 \\(Zarzalejo\\): income articles of chapter 4"):
            C.check_detail({"28183": bad})

    def test_the_concepts_of_article_11_must_add_up_to_it(self):
        bad = {**self.ZARZALEJO, "income": {**self.ZARZALEJO["income"], "115": 52.0}}
        with self.assertRaisesRegex(RuntimeError, "Zarzalejo\\): the concepts of article 11"):
            C.check_detail({"28183": bad})

    def test_detail_keeps_chapters_groups_articles_and_property_concepts(self):
        found = {1: {"code": "28183"}}
        economic = [{"id": 1, "tipreig": "G", "cdcta": "1     ", "importer": Decimal("600")},
                    {"id": 1, "tipreig": "G", "cdcta": "120.00", "importer": Decimal("600")},  # below chapter: no
                    {"id": 1, "tipreig": "I", "cdcta": "1     ", "importer": Decimal("450")},
                    {"id": 1, "tipreig": "I", "cdcta": "11    ", "importer": Decimal("450")},
                    {"id": 1, "tipreig": "I", "cdcta": "113   ", "importer": Decimal("400")},
                    {"id": 1, "tipreig": "I", "cdcta": "115   ", "importer": Decimal("50")},
                    {"id": 1, "tipreig": "I", "cdcta": "391   ", "importer": Decimal("9")},  # a concept of 39: no
                    {"id": 1, "tipreig": "G", "cdcta": "12    ", "importer": Decimal("600")},  # a spending article: no
                    {"id": 2, "tipreig": "I", "cdcta": "42    ", "importer": Decimal("1")},  # not an ayuntamiento
                    {"id": 1, "tipreig": "I", "cdcta": "42    ", "importer": None}]
        functional = [{"id": 1, "cdcta": "1     ", "cdfgr": "1     ", "importe": Decimal("600")},
                      {"id": 1, "cdcta": "1     ", "cdfgr": "13    ", "importe": Decimal("600")},
                      {"id": 1, "cdcta": "1     ", "cdfgr": "132   ", "importe": Decimal("500")},
                      {"id": 1, "cdcta": "9     ", "cdfgr": "132   ", "importe": Decimal("50")},
                      {"id": 1, "cdcta": "2     ", "cdfgr": "1320  ", "importe": Decimal("70")},
                      {"id": 1, "cdcta": "1     ", "cdfgr": "338   ", "importe": Decimal("100")}]
        chapters, programmes, income = C.detail(functional, economic, found)
        self.assertEqual(dict(chapters[1]), {"G1": Decimal("600"), "I1": Decimal("450")})
        self.assertEqual(dict(programmes[1]), {"132": Decimal("550"), "338": Decimal("100")})  # chapters 1 and 9
        self.assertEqual(dict(income[1]), {"11": Decimal("450"), "113": Decimal("400"), "115": Decimal("50")})
        self.assertNotIn(2, income)


DEBT_ROWS = [
    [None, None, None, "Deuda Viva Entidades Locales a 31/12/2025"],
    ["Ejercicio", "Código CC.AA.", "CC.AA.", "Código Provincia", "Provincia", "Código Municipio", "Municipio", "Deuda"],
    ["2025", "13", "MADRID", "28", "MADRID", "183", "Zarzalejo   ", "123.4565"],
    ["2025", "16", "PAIS VASCO", "48", "BIZKAIA", "020", "Bilbao", "0"],
    [None, None, None, "Diferencias de conciliacion con el Banco de España ", None, None, None, "2.5"],
    [None, None, None, None, None, None, "TOTAL", "125.9565"],
]


def xlsx(path: Path, rows: list[list]) -> None:
    """A one-sheet workbook ("Datos") with inline strings, as small as core/xlsx reads."""
    def cell(r, c, v):
        ref = "ABCDEFGH"[c] + str(r + 1)
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>' if v is not None else ""
    body = "".join(f'<row r="{r + 1}">{"".join(cell(r, c, v) for c, v in enumerate(row))}</row>'
                   for r, row in enumerate(rows))
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Datos" sheetId="1" r:id="rId1"/>'
                                      "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")


class DeudaViva(unittest.TestCase):
    def test_rows_in_euros_footer_apart_and_zero_kept(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "deuda.xlsx"
            xlsx(path, DEBT_ROWS)
            got = D.read(sheets(path, {"Datos"})["Datos"], "2025")
        self.assertEqual(got, {"municipalities": {"28183": 123456.5, "48020": 0.0}, "reconciliation": 2500.0,
                               "total": 125956.5})

    def test_total_must_add_up(self):
        rows = [r[:] for r in DEBT_ROWS]
        rows[-1][7] = "127"
        with self.assertRaisesRegex(RuntimeError, "add up"):
            D.read(rows, "2025")

    def test_a_municipality_twice_fails(self):
        with self.assertRaisesRegex(RuntimeError, "twice"):
            D.read([*DEBT_ROWS[:3], DEBT_ROWS[2], *DEBT_ROWS[3:]], "2025")

    def test_tolerance_is_half_a_thousand(self):
        self.assertEqual(D.TOLERANCE, Decimal("0.5"))


# ------------------------------------------------------------------ the builder

ZARZALEJO = counts(949, 4003304, 29252545, inhabitants=1946)
GEOIDS = ["28183", "28001", "01001", "28079"]
# Hex 0: Zarzalejo only; hex 1: Zarzalejo and a small municipality of Madrid, 1:3 by population; hex 2: Álava (foral,
# no liquidation); hex 3: Madrid; hex 4: no municipality.
WEIGHTS = [[(0, 100.0)], [(0, 100.0), (1, 300.0)], [(2, 50.0)], [(3, 1000.0)], []]
NAMES = {"28183": "Zarzalejo", "28001": "Acebeda, La", "01001": "Alegría-Dulantzi", "28079": "Madrid"}


def irpf_doc() -> dict:
    return {"year": 2024, "updated": "2026-10-09", "municipalities": {"28183": ZARZALEJO,
                                                                       "28079": counts(10, 30000, 300000)},
            "rest_of_province": {"28": counts(10, 10000, 200000, municipalities=42)},
            "spain": counts(24628279, 132861220980, 818614532677)}


class Formulas(unittest.TestCase):
    def test_per_return_and_share(self):
        self.assertAlmostEqual(H.per_return(ZARZALEJO), 4218.4446, places=3)
        self.assertAlmostEqual(H.tax_share(ZARZALEJO), 0.13685, places=4)
        self.assertEqual(round(H.per_return(irpf_doc()["spain"])), 5395)
        self.assertAlmostEqual(H.tax_share(irpf_doc()["spain"]), 0.1623, places=4)
        self.assertIsNone(H.per_return({**ZARZALEJO, "tax": None}))

    def test_budget_sums(self):
        b = {"chapters": {"G1": 100.0, "G7": 50.0, "G8": 7.0, "G9": 9.0, "I1": 30.0, "I2": 5.0, "I3": -2.0, "I4": 70.0}}
        self.assertEqual((H.spending(b), H.taxes(b)), (150.0, 33.0))
        self.assertEqual(H.per_capita(150.0, 3), 50.0)
        self.assertIsNone(H.per_capita(150.0, 0))


@unittest.skipUnless(NODE, "node is not installed")
class Lines(unittest.TestCase):
    def test_zarzalejo_line_in_both_languages(self):
        self.assertEqual(both("irpf", H.irpf_line("Zarzalejo", ZARZALEJO)),
                         ("Zarzalejo: 4218 €/decl., 13,7 % de la renta bruta, 949 decl.",
                          "Zarzalejo: €4,218/return, 13.7% of gross income, 949 returns"))
        self.assertEqual(both("irpf", H.irpf_line("X", {**ZARZALEJO, "tax": None})),
                         ("X: secreto estadístico", "X: statistical secrecy"))

    def test_small_group_name(self):
        self.assertEqual(both("irpf", H.small_name("28"))[0], "Madrid, municipios de hasta 1000 hab.")
        self.assertEqual(both("irpf", H.small_name("15"))[1], "A Coruña, municipalities of up to 1,000")

    def test_municipal_line_puts_the_debts_residents_next_to_it(self):
        b = {"chapters": {"G1": 1_000_000.0, "I1": 300_000.0}}
        years = {"year": 2024, "debt_year": 2025}
        self.assertEqual(both("municipal", H.municipal_line("Zarzalejo", b, 1900, 190_000.0, 1946), **years)[0],
                         "Zarzalejo, €/hab.: gasto 526, impuestos 158, deuda 98 (1946 hab. en 2025)")
        self.assertEqual(both("municipal", H.municipal_line("Amurrio", None, None, 0.0, 10364), **years)[1],
                         "Amurrio, € per inh.: no 2024 liquidation, no debt (10,364 inh. in 2025)")
        self.assertEqual(both("municipal", H.municipal_line("X", b, 1900, None, None), **years)[0],
                         "X, €/hab.: gasto 526, impuestos 158, deuda sin dato")

    def test_a_line_is_numbers_only(self):
        # the English layer only carries text (A20): a row holds no sentence, only its form, place and figures
        row = H.irpf_line("Zarzalejo", ZARZALEJO)
        self.assertEqual(row, ["figures", "Zarzalejo", 4218, 13.7, 949])


class Lenses(unittest.TestCase):
    def test_irpf_spread_and_null_in_foral_hexes(self):
        (irpf, share), places = H.irpf_lenses(irpf_doc(), NAMES.get, GEOIDS, WEIGHTS)
        # hex 1: Zarzalejo (4218,4) and the small group (1000), weighted 1:3
        self.assertEqual(irpf["values"], [4218, round((4218.4446 + 3 * 1000) / 4), None, 3000, None])
        self.assertEqual(places["labels"], [[1], [2, 1], None, [0], None])  # keys: 28079, 28183, then the group of 28
        self.assertEqual([row[1] for row in places["rows"]], ["Madrid", "Zarzalejo", ["small", "Madrid"]])
        self.assertEqual(places["lines"], "irpf")
        # lenses.json carries values only: the lines come from their own file, the same for both lenses
        for lens in (irpf, share):
            self.assertEqual((lens["places_from"], "names" in lens, "labels" in lens), (H.PLACES["irpf"], False, False))
        self.assertEqual((irpf["format"], irpf["decimals"]), ("eur", 0))
        es, en = pick(irpf["description"], "es"), pick(irpf["description"], "en")
        self.assertIn("El territorio de régimen fiscal común (sin el País Vasco ni Navarra), con los no residentes: "
                      "5395 €", es)
        self.assertIn("common tax regime (without the Basque Country and Navarre), non-residents included: €5,395", en)
        self.assertNotIn("España, con", es)
        self.assertIn("con la renta exenta", pick(share["description"], "es"))
        self.assertEqual(share["values"][0], 0.137)
        self.assertTrue(all(l["higher_is"] == "neutral" and l["group"] == "hacienda" for l in (irpf, share)))
        self.assertIn("haciendas forales", pick(irpf["null_label"], "es"))

    def test_municipal_lenses_share_one_line_per_municipality(self):
        conprel = {"year": 2024, "updated": "2025-12-16", "municipalities": {
            "28183": {"name": "Zarzalejo", "chapters": {"G1": 200_000.0, "I1": 100_000.0}},
            "28079": {"name": "Madrid", "chapters": {"G1": 3_000_000.0, "I3": 1_000_000.0}}}}
        debt = {"date": "2025-12-31", "updated": "2026-06-30", "reconciliation": 1000.0,
                "municipalities": {"28183": 20_000.0, "28001": 0.0, "01001": 500.0, "28079": 1_000_000.0}}
        pops = {"28183": 100, "28001": 300, "01001": 50, "28079": 1000}
        (spending, taxes, owed), places = H.municipal_lenses(conprel, debt, NAMES.get, pops, pops, GEOIDS, WEIGHTS)
        self.assertEqual(spending["values"], [2000, 2000, None, 3000, None])  # hex 1: only Zarzalejo reports
        self.assertEqual(taxes["values"], [1000, 1000, None, 1000, None])
        self.assertEqual(owed["values"], [200, 50, 10, 1000, None])  # (200 * 100 + 0 * 300) / 400
        self.assertEqual(len(places["rows"]), len(GEOIDS))
        self.assertEqual(places["labels"], [[3], [1, 3], [0], [2], None])  # keys: 01001 28001 28079 28183
        self.assertEqual(places["vars"], {"year": 2024, "debt_year": 2025})
        if NODE:
            self.assertEqual(lines(places)[0][0], "Alegría-Dulantzi, €/hab.: sin liquidación de 2024, deuda 10 "
                                                  "(50 hab. en 2025)")
        for lens in (spending, taxes, owed):
            self.assertEqual((lens["places_from"], "names" in lens, "labels" in lens),
                             (H.PLACES["municipal"], False, False))
        desc = pick(spending["description"], "es")
        self.assertIn("queda en blanco solo si no tiene ninguno", desc)
        self.assertIn("en la lente «Cada 100 € del ayuntamiento»", desc)
        self.assertIn("«Cada 100 € del ayuntamiento»", pick(spending["note"], "es"))  # A127, both ways
        self.assertIn("“Every €100 of the town hall”", pick(spending["note"], "en"))
        self.assertIn("2024", pick(spending["null_label"], "es"))

    def check_irpf(self, group: dict, pops: dict, listed=("28183", "28079")):
        """check_irpf on GEOIDS: Zarzalejo and Madrid listed, La Acebeda (28001) in Madrid's group, Álava foral."""
        doc = irpf_doc() | {"rest_of_province": {"28": group}}
        doc["municipalities"] = {c: {**doc["municipalities"][c], "inhabitants": pops[c]} for c in listed}
        H.check_irpf(doc, pops, GEOIDS)

    def test_check_irpf_catches_a_page_under_a_wrong_code(self):
        pops = {"28183": 1946, "28079": 1000, "28001": 300}
        self.check_irpf(counts(10, 0, 0, inhabitants=300), pops)
        with self.assertRaisesRegex(RuntimeError, "Padrón of 2025"):
            H.check_irpf(irpf_doc() | {"municipalities": {"28183": ZARZALEJO}}, {"28183": 1131}, GEOIDS)
        with self.assertRaisesRegex(RuntimeError, "not on the map"):
            H.check_irpf(irpf_doc() | {"municipalities": {"99999": ZARZALEJO}}, {"99999": 1946}, GEOIDS)

    def test_check_irpf_wants_the_group_to_be_the_unlisted_municipalities(self):
        pops = {"28183": 1946, "28079": 1000, "28001": 300}
        # a municipality over 1,000 without its own page would silently take the group's figure
        with self.assertRaisesRegex(RuntimeError, "over 1000 inhabitants in 2025 with no page"):
            self.check_irpf(counts(10, 0, 0, inhabitants=1200), pops | {"28001": 1200})
        # the group may leave out a few tiny municipalities (GROUP_GAP), not more
        self.check_irpf(counts(10, 0, 0, inhabitants=300 - H.GROUP_GAP["inhabitants"], municipalities=0), pops)
        with self.assertRaisesRegex(RuntimeError, "short by"):
            self.check_irpf(counts(10, 0, 0, inhabitants=200), pops)
        with self.assertRaisesRegex(RuntimeError, "short by"):  # nor count more than the map has
            self.check_irpf(counts(10, 0, 0, inhabitants=300, municipalities=2), pops)

    def test_coverage(self):
        cov = H.coverage({"28183": {}}, GEOIDS)
        self.assertEqual(cov, {"01": (0, 1), "28": (1, 3)})

    def test_coverage_text_names_the_lowest_shares_and_the_other_foral_provinces_apart(self):
        # Gipuzkoa and Bizkaia have more coverage than Toledo, Ciudad Real and La Rioja: they go in their own clause
        cov = {"01": (0, 51), "20": (80, 88), "31": (38, 272), "48": (105, 113), "16": (138, 238), "19": (175, 288),
               "45": (136, 204), "13": (75, 102), "26": (130, 174), "02": (66, 87), "28": (170, 179)}
        es = pick(H.coverage_text(cov), "es")
        self.assertEqual(es, "Las provincias con menos: Araba/Álava 0 de 51, Navarra 38 de 272, Cuenca 138 de 238, "
                             "Guadalajara 175 de 288, Toledo 136 de 204, Ciudad Real 75 de 102; en los demás "
                             "territorios forales: Gipuzkoa 80 de 88, Bizkaia 105 de 113.")
        # with every foral province among the lowest there is no second clause
        low = {"01": (0, 51), "20": (1, 88), "31": (1, 272), "48": (1, 113), "28": (170, 179)}
        self.assertNotIn("forales", pick(H.coverage_text(low), "es"))


class Check(unittest.TestCase):
    """spain_hacienda.check: the places_from files against their lenses (lenses.json's budget: test_lens_files)."""

    def run_check(self, places: dict | None, values=(1, None, 2)) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / "world.json").write_text(json.dumps({"owner": [0, -1, 0]}))
            lenses = [{"id": "irpf", "places_from": H.PLACES["irpf"], "values": list(values)},
                      {"id": "density", "values": [1, None, 1]}]
            (web / "lenses.json").write_text(json.dumps({"lenses": lenses}))
            if places is not None:
                (web / f"{H.PLACES['irpf']}.json").write_text(json.dumps(places))
            return H.check(web)

    def levels(self, out) -> list[str]:
        return [level for level, _ in out]

    def test_a_good_file_passes_and_a_map_without_these_lenses_has_nothing_to_check(self):
        out = self.run_check({"names": ["A", "B"], "labels": [[0], None, [1, 0]]})
        self.assertEqual(self.levels(out), ["PASS"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": [{"id": "income", "values": []}]}))
            self.assertEqual(H.check(d), [])

    def test_a_file_of_rows_passes_and_needs_a_form_per_row(self):
        good = {"lines": "irpf", "rows": [["secret", "A"], ["secret", 0]], "labels": [[0], None, [1, 0]]}
        self.assertEqual(self.levels(self.run_check(good)), ["PASS"])
        self.assertIn("a form to open each row", self.run_check({**good, "rows": [["secret", "A"], [0]]})[0][1])
        self.assertIn("a form to open each row", self.run_check({k: v for k, v in good.items() if k != "lines"})[0][1])
        self.assertIn("not indices", self.run_check({**good, "labels": [[0], None, [2]]})[0][1])

    def test_a_missing_or_wrong_file_fails(self):
        self.assertIn("missing", self.run_check(None)[0][1])
        self.assertIn("one label per hex", self.run_check({"names": ["A"], "labels": [[0]]})[0][1])
        self.assertIn("not indices", self.run_check({"names": ["A"], "labels": [[0], None, [3]]})[0][1])
        self.assertIn("no line", self.run_check({"names": ["A"], "labels": [[0], None, None]})[0][1])

    def test_a_lens_with_values_by_state_is_read_per_hex(self):
        # owner [0, -1, 0]: one state, whose value both of its hexes carry; the sea hex has none.
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / "world.json").write_text(json.dumps({"owner": [0, -1, 0]}))
            lens = {"id": "escuela_infantil", "places_from": "escuela_infantil", "values": [0.5], "values_by": "state"}
            (web / "lenses.json").write_text(json.dumps({"lenses": [lens]}))
            (web / "escuela_infantil.json").write_text(json.dumps({"names": ["A"], "labels": [[0], None, [0]]}))
            self.assertEqual(self.levels(H.check(web)), ["PASS"])
            (web / "escuela_infantil.json").write_text(json.dumps({"names": ["A"], "labels": [[0], None, None]}))
            self.assertIn("no line", H.check(web)[0][1])

    def test_a_partial_file_may_leave_hexes_with_a_value_without_a_line_but_not_the_other_way_round(self):
        with unittest.mock.patch.object(H, "PARTIAL_PLACES", {H.PLACES["irpf"]}):
            ok = self.run_check({"names": ["A"], "labels": [[0], None, None]})
            stray = self.run_check({"names": ["A"], "labels": [[0], [0], None]})
        self.assertEqual(ok[0][0], "PASS")
        self.assertEqual(stray[0][0], "FAIL")
        self.assertIn("a line and no value", stray[0][1])
        self.assertIn("centenarios_municipios", H.PARTIAL_PLACES)  # the centenarians lens (spain_longevity.PLACES)


class AdvisorFigures(unittest.TestCase):
    def test_province_sums_of_reporting_town_halls(self):
        budgets = {"28183": {"chapters": {"G1": 100.0, "I1": 40.0}, "programmes": {"132": 60.0, "920": 40.0},
                             "income": {"11": 40.0, "113": 40.0}}}
        got = H.budget_figures(["28183", "28001"], budgets, {"28183": 10, "28001": 30})
        cien = got.pop("cien")
        self.assertEqual(got, {"spending": 100, "taxes": 40, "residents_reporting": 10, "residents": 40,
                               "reporting": 1, "municipalities": 2})
        self.assertEqual((cien["gasto"]["seguridad"], cien["gasto"]["gobierno"], cien["ingreso"]["ibi"]), (60.0, 40.0, 100.0))
        self.assertEqual(H.budget_figures(["28001"], budgets, {})["cien"], {"gasto": {}, "ingreso": {}})
        self.assertEqual(H.debt_figures(["28183", "28001"], {"28183": 400.0, "28001": 0.0}, {"28183": 10, "28001": 30}),
                         {"debt": 400, "residents": 40, "per_capita": 10})
        self.assertIsNone(H.irpf_figures(None))
        self.assertEqual(H.irpf_figures(ZARZALEJO)["per_return"], 4218)


if __name__ == "__main__":
    unittest.main()
