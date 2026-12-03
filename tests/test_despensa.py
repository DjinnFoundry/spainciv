"""The pantry, MAPA's household consumption panel (sources/es/mapa_panel_hogares.py, build/spain_despensa.py; DECISIONS
F165, E441-E444): the workbook reader on small synthetic sheets, the link discovery on the series page, the lens and
despensa.json on a fake world, and check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import builders_for
from pipeline.build import spain_despensa as dp
from pipeline.build.lenses import compact_by_state
from pipeline.sources.es import mapa_panel_hogares as src

NAMES = list(src.PANEL)  # MAPA's column order as PANEL lists it: Spain first
CODES = [src.PANEL[n] for n in NAMES]
COMMS = [c for c in CODES if c != src.NATION]
# Fake world: Pontevedra and A Coruña (Galicia), Madrid, Ceuta, Melilla; -1 is the sea.
WORLD = {"states": [{"fips": "36"}, {"fips": "15"}, {"fips": "28"}, {"fips": "51"}, {"fips": "52"}],
         "owner": [0, 0, 1, -1, 2, 2, 3, 4]}


def figure(label: str, code: str, year: int) -> float:
    """A positive per-capita figure, distinct per row, community and year."""
    k = list(src.ROWS).index(label)
    return round(10 + k + int(code) * 0.5 + (year - 2022) * 0.25, 2)


def population(code: str) -> float:
    return 1000.0 * (int(code) + 1)


def sheets(year: int = 2025, edit=None) -> tuple[list[list], list[list]]:
    """(CONSUMOXCÁPITA, VOLUMEN) rows of one year: a title row, the header, one row per label of ROWS and a row the
    reader ignores. Spain is the population-weighted mean of the communities. `edit(pc, vol)` changes them in place."""
    pc = [["CONSUMO PER CÁPITA", None], [None, *NAMES]]
    vol = [["VOLUMEN (miles)", None], [None, *NAMES]]
    for label in src.ROWS:
        by = {c: figure(label, c, year) for c in COMMS}
        total = sum(population(c) for c in COMMS)
        by[src.NATION] = sum(by[c] * population(c) for c in COMMS) / total
        pops = {**{c: population(c) for c in COMMS}, src.NATION: total}
        pc.append([label, *(by[c] for c in CODES)])
        vol.append([label, *(by[c] * pops[c] / 1000 for c in CODES)])
    pc.append([".TOTAL ALIMENTACION", *([1.0] * len(CODES))])
    vol.append([".TOTAL ALIMENTACION", *([1.0] * len(CODES))])
    if edit:
        edit(pc, vol)
    return pc, vol


def interim(latest_published: int = 2025) -> dict:
    by_year = {y: src.year_figures(*sheets(y), y) for y in src.YEARS}
    return {"vintage": "test", "years": list(src.YEARS), "updated": {str(y): "2026-03-01" for y in src.YEARS},
            "latest_published": latest_published, "rows": src.interim(by_year)}


def row(rows: list[list], label: str) -> list:
    return next(r for r in rows if r[0] == label)


class ReaderTest(unittest.TestCase):
    def fails(self, edit, message: str) -> None:
        with self.assertRaises(RuntimeError) as e:
            src.year_figures(*sheets(edit=edit), 2025)
        self.assertIn(message, str(e.exception))

    def test_the_header_maps_to_codes_and_the_rows_are_read(self):
        got = src.year_figures(*sheets(), 2025)
        self.assertEqual(sorted(got), sorted(src.ROWS))
        self.assertEqual(got["TOTAL PESCA"]["16"], figure("TOTAL PESCA", "16", 2025))
        self.assertEqual(sorted(got["SIDRAS"]), sorted(CODES))
        self.assertEqual(len(src.PANEL), 18)
        self.assertEqual(src.PANEL["PAIS VASCO"], "16")
        self.assertEqual(src.PANEL["C. FORAL DE NAVARRA"], "15")

    def test_an_unknown_column_fails(self):
        def edit(pc, vol):
            pc[1][3] = "ARAGON"
        self.fails(edit, "are not MAPA's 17 communities")

    def test_a_missing_column_fails(self):
        def edit(pc, vol):
            for r in pc[1:]:
                r.pop()
        self.fails(edit, "are not MAPA's 17 communities")

    def test_a_repeated_label_fails(self):
        def edit(pc, vol):
            pc.append(list(row(pc, "SIDRAS")))
        self.fails(edit, "row 'SIDRAS' twice")

    def test_a_missing_label_fails(self):
        def edit(pc, vol):
            pc.remove(row(pc, "PAN"))
        self.fails(edit, "rows ['PAN'] missing")

    def test_a_value_that_is_not_positive_fails(self):
        def edit(pc, vol):
            row(pc, "CERVEZAS")[4] = 0
        self.fails(edit, "not positive")

    def test_a_shifted_column_fails_the_implied_population(self):
        def edit(pc, vol):
            r = row(pc, "TOTAL VINOS")
            r[5], r[6] = r[6], r[5]
        self.fails(edit, "implies populations")

    def test_spain_outside_its_communities_fails(self):
        def edit(pc, vol):
            for rows in (pc, vol):
                row(rows, "LEGUMBRES")[1] *= 10
        self.fails(edit, "outside its communities")

    def test_the_interim_rounds_and_keys_by_year(self):
        rows = interim()["rows"]
        self.assertEqual(rows["TOTAL PESCA"]["unit"], "kg")
        self.assertEqual(rows["T.HUEVOS UNDS."]["unit"], "u")
        self.assertEqual(rows["TOTAL ACEITES OLIVA"]["unit"], "l")
        self.assertEqual(sorted(rows["TOTAL PESCA"]["communities"]), sorted(COMMS))
        self.assertEqual(list(rows["TOTAL PESCA"]["nation"]), [str(y) for y in src.YEARS])
        self.assertTrue(all(round(v, 2) == v for v in rows["TOTAL PESCA"]["nation"].values()))


PAGE = """<a href="/dam/x/{base}/2022-datos-anuales-panel-consumo-hogares-base2021.xlsx">2022</a>
<a href="/dam/x/{base}/2023-datos-anuales-panel-consumo-hogares-base2021.xlsx">2023</a>
<a href="/dam/x/{base}/2023-datos-anuales-del-panel-de-consumo-alimentario-en-hogares.xlsx">2023, base antigua</a>
<a href="/dam/x/{base}/2024-datos-anuales-panel-consumo-hogares-base2021_v2.xlsx">2024</a>
<a href="https://www.mapa.gob.es/es/dam/jcr:abc/2025-datos-anuales-panel-consumo-hogares-base2021_actualizado.be34.xlsx">2025</a>
<a href="/dam/x/2021-datos-anuales-del-panel-de-consumo-alimentario-en-hogares-v3.xlsx">2021</a>"""


class LinkTest(unittest.TestCase):
    def test_each_year_finds_its_base_2021_workbook(self):
        html = PAGE.format(base="anuales")
        self.assertEqual(src.link(html, 2023),
                         "https://www.mapa.gob.es/dam/x/anuales/2023-datos-anuales-panel-consumo-hogares-base2021.xlsx")
        self.assertTrue(src.link(html, 2024).endswith("base2021_v2.xlsx"))
        self.assertEqual(src.file_name(src.link(html, 2025)),
                         "2025-datos-anuales-panel-consumo-hogares-base2021_actualizado.be34.xlsx")
        self.assertEqual(src.latest_published(html), 2025)

    def test_none_or_two_workbooks_fail(self):
        html = PAGE.format(base="anuales")
        with self.assertRaisesRegex(RuntimeError, "0 base-2021 annual workbooks for 2021"):
            src.link(html, 2021)
        two = html + '\n<a href="/dam/y/2024-datos-anuales-panel-consumo-hogares-base2021.xlsx">2024 bis</a>'
        with self.assertRaisesRegex(RuntimeError, "2 base-2021 annual workbooks for 2024"):
            src.link(two, 2024)

    def test_a_newer_year_on_the_page(self):
        html = PAGE.format(base="anuales") + '<a href="/d/2026-datos-anuales-panel-consumo-hogares-base2021.xlsx">'
        self.assertEqual(src.latest_published(html), 2026)
        self.assertIsNone(src.latest_published("<p>nada</p>"))


class BuilderTest(unittest.TestCase):
    def setUp(self):
        self.data = interim()
        self.lens = dp.lens(WORLD, self.data)

    def test_each_hex_holds_its_communitys_latest_figure(self):
        fish = lambda c: figure("TOTAL PESCA", c, 2025)  # noqa: E731
        self.assertEqual(self.lens["values"], [fish("12"), fish("12"), fish("12"), None, fish("13"), fish("13"),
                                               None, None])
        self.assertEqual(self.lens["despensa"]["food"], "pescado")
        self.assertEqual(self.lens["despensa"]["year"], 2025)
        self.assertEqual(self.lens["national"], round(self.data["rows"]["TOTAL PESCA"]["nation"]["2025"], 1))
        self.assertEqual(self.lens["national_basis"], "source")

    def test_ceuta_and_melilla_are_null_with_a_label(self):
        self.assertIsNone(self.lens["values"][6])
        self.assertIsNone(self.lens["values"][7])
        self.assertIn("Ceuta", str(self.lens["null_label"]))

    def test_the_lens_compacts_by_province(self):
        lens = json.loads(json.dumps(self.lens))
        compact_by_state([lens], WORLD["owner"], len(WORLD["states"]))
        self.assertEqual(len(lens["values"]), len(WORLD["states"]))
        self.assertEqual(lens["values"][3:], [None, None])

    def test_units_has_the_17_communities(self):
        self.assertEqual(self.lens["units"]["level"], "community")
        self.assertEqual(sorted(self.lens["units"]["values"]), sorted(COMMS))

    def test_each_foods_domain_covers_every_year(self):
        doc = dp.doc(self.data)
        for f in doc["foods"]:
            allv = [v for s in f["values"].values() for v in s]
            self.assertLessEqual(f["domain"][0], min(allv), f["id"])
            self.assertGreaterEqual(f["domain"][1], max(allv), f["id"])
        self.assertEqual(self.lens["domain"], doc["foods"][0]["domain"])

    def test_the_file_lists_13_foods_by_17_communities_by_4_years(self):
        doc = dp.doc(self.data)
        self.assertEqual(len(doc["foods"]), 13)
        self.assertEqual(doc["default"], "pescado")
        self.assertEqual(doc["years"], [2022, 2023, 2024, 2025])
        for f in doc["foods"]:
            self.assertEqual(sorted(f["values"]), sorted(COMMS))
            self.assertTrue(all(len(s) == 4 for s in f["values"].values()))
            self.assertEqual(len(f["spain"]), 4)
        self.assertEqual(doc["community_of"]["36"], "12")
        self.assertNotIn("51", doc["community_of"])

    def test_decimals_eggs_whole_small_foods_two(self):
        rows = json.loads(json.dumps(self.data["rows"]))
        cider = dp.FOOD_BY_ID["sidra"]
        self.assertEqual(dp.decimals(rows, cider), 1)
        self.assertEqual(dp.decimals(rows, dp.FOOD_BY_ID["huevos"]), 0)
        for series in rows["SIDRAS"]["communities"].values():
            for y in series:
                series[y] = 1.55
        self.assertEqual(dp.decimals(rows, cider), 2)
        self.assertEqual({f["id"]: f["decimals"] for f in dp.doc(self.data)["foods"]}["huevos"], 0)

    def test_every_row_of_the_source_is_a_food_once(self):
        self.assertEqual(sorted(f["row"] for f in dp.FOODS), sorted(src.ROWS))
        self.assertEqual(len({f["id"] for f in dp.FOODS}), len(dp.FOODS))

    def test_the_default_is_the_food_the_expedition_sentences_name(self):
        self.assertEqual(dp.DEFAULT, "pescado")

    def test_not_a_builder_of_the_us_map(self):
        self.assertNotIn("spain_despensa", builders_for("us"))
        self.assertIn("spain_despensa", builders_for("es"))


class CheckTest(unittest.TestCase):
    def run_check(self, lens: dict | None, doc: dict | None) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            (web / "world.json").write_text(json.dumps(WORLD))
            (web / "lenses.json").write_text(json.dumps({"lenses": [lens] if lens else []}))
            if doc is not None:
                (web / "despensa.json").write_text(json.dumps(doc))
            return dp.check(web)

    def built(self, **kw) -> tuple[dict, dict]:
        data = interim(**kw)
        lens = json.loads(json.dumps(dp.lens(WORLD, data)))
        compact_by_state([lens], WORLD["owner"], len(WORLD["states"]))
        return lens, json.loads(json.dumps(dp.doc(data)))

    @staticmethod
    def levels(lines) -> list[str]:
        return [level for level, _ in lines]

    def test_the_built_lens_passes(self):
        self.assertEqual(self.levels(self.run_check(*self.built())), ["PASS"])

    def test_a_tampered_province_fails(self):
        lens, doc = self.built()
        lens["values"][2] = 1
        lines = self.run_check(lens, doc)
        self.assertTrue(any(lv == "FAIL" and "not their community's figure" in m for lv, m in lines), lines)

    def test_a_national_that_is_not_spains_fails(self):
        lens, doc = self.built()
        lens["national"] = 99
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_a_missing_lens_or_file_fails(self):
        lens, doc = self.built()
        self.assertIn("FAIL", self.levels(self.run_check(None, doc)))
        self.assertIn("FAIL", self.levels(self.run_check(lens, None)))
        doc["foods"].pop()
        self.assertIn("FAIL", self.levels(self.run_check(lens, doc)))

    def test_a_newer_year_on_mapas_page_is_a_note(self):
        lines = self.run_check(*self.built(latest_published=2026))
        self.assertEqual(self.levels(lines), ["NOTE", "PASS"])
        self.assertIn("2026", lines[0][1])

    def test_nothing_to_check_on_the_us_map(self):
        with countries.using("us"):
            self.assertEqual(dp.check(Path("/nonexistent")), [])


if __name__ == "__main__":
    unittest.main()
