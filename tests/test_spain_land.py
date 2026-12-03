"""The Catastro and MIVAU land sources (pipeline/sources/es/catastro.py, precio_suelo.py) on hand-made rows, and the
pooling, age and guard rules of pipeline/build/spain_land.py (DECISIONS E145, F90–F91)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_land as sl
from pipeline.sources.es import catastro as cat
from pipeline.sources.es import precio_suelo as ps
from pipeline.sources.es.provinces import PROVINCES

COMMON = [p for p in PROVINCES if p not in cat.FORAL_PROVINCES]


def urban_row(code, revision="2010.0", aref="2026", **cols):
    """100 properties: 50 residential (1 M€), 5 of nine other uses, none solar, singular or sanidad, and 5 of no use."""
    row = {"AREF": aref, "COD_INE_PROV": code[:2], "COD_INE_MUNI": code, "ULT_REVISION": revision,
           "UURBANAS": "100.0", "V_CATASTRAL": "3000000.0", "V_CONSTRUCCION": "2000000.0", "V_SUELO": "1000000.0",
           "SUPERF_URB": "10000.0", "PARCELAS_URB": "90.0"}
    for use, col in cat.USES.items():
        n = {"residencial": 50, "solar": 0, "singular": 0, "sanidad": 0}.get(use, 5)
        row[f"UU_{col}"], row[f"V_CAT_{col}"] = f"{n}.0", (f"{n * 20000}.0" if n >= 3 else None)
    return row | cols


def rustic_row(code, ha="1000.0", value="500.0", aref="2026"):
    return {"AREF": aref, "COD_INE_PROV": code[:2], "COD_INE_MUNI": code, "SUPERFICIE_HA_RUS": ha,
            "VALOR_MILES_RUS": value}


def every_province(extra_urban=(), extra_rustic=()):
    """One municipality per common-regime province (code PP001), so the coverage check passes."""
    return ([urban_row(f"{p}001") for p in COMMON] + list(extra_urban),
            [rustic_row(f"{p}001") for p in COMMON] + list(extra_rustic))


class CatastroParseTest(unittest.TestCase):
    def test_rows_become_records_in_euros_and_m2(self):
        urban, rustic = every_province()
        rec = cat.parse(urban, rustic)["28001"]
        self.assertEqual(rec["revision"], 2010)
        self.assertEqual((rec["value"], rec["land_value"], rec["urban_m2"], rec["units"]), (3e6, 1e6, 1e4, 100))
        self.assertEqual(rec["rustic_ha"], 1000)
        self.assertEqual(rec["rustic_value"], 500_000)  # thousands of euros → euros

    def test_a_blank_value_by_use_is_null(self):
        urban, rustic = every_province()
        urban[0] = urban_row(urban[0]["COD_INE_MUNI"], V_CAT_RES=None)
        self.assertIsNone(cat.parse(urban, rustic)[urban[0]["COD_INE_MUNI"]]["use_values"]["residencial"])

    def test_all_thirteen_uses_are_read(self):
        urban, rustic = every_province()
        rec = cat.parse(urban, rustic)["28001"]
        self.assertEqual(set(rec["uses"]), set(cat.USES))
        self.assertEqual(len(cat.USES), 13)
        self.assertEqual(rec["uses"]["residencial"], 50)
        self.assertEqual(rec["uses"]["industrial"], 5)
        self.assertEqual(sum(rec["uses"].values()), 95)  # 5 of the 100 are "Otros usos"
        self.assertEqual(rec["use_values"]["comercial"], 100_000)
        self.assertIsNone(rec["use_values"]["solar"])  # fewer than 3 properties: the Catastro hides the value
        self.assertNotIn("residential_units", rec)

    def test_a_missing_use_column_raises(self):
        urban, rustic = every_province()
        for row in urban:
            del row["UU_OFICINAS"]
        with self.assertRaisesRegex(RuntimeError, "UU_OFICINAS"):
            cat.parse(urban, rustic)

    def test_more_properties_by_use_than_in_all_raises(self):
        urban, rustic = every_province()
        urban[0] = urban_row(urban[0]["COD_INE_MUNI"], UURBANAS="90.0")
        with self.assertRaisesRegex(RuntimeError, "more than UURBANAS"):
            cat.parse(urban, rustic)

    def test_a_blank_count_by_use_raises(self):
        urban, rustic = every_province()
        urban[0] = urban_row(urban[0]["COD_INE_MUNI"], UU_INDUSTRIAL=None)
        with self.assertRaisesRegex(RuntimeError, "no UU_INDUSTRIAL"):
            cat.parse(urban, rustic)

    def test_a_merger_sums_its_parts_and_has_no_single_revision(self):
        urban, rustic = every_province([urban_row("15026", "1990.0"), urban_row("15063", "2005.0")],
                                       [rustic_row("15026"), rustic_row("15063", ha="3000.0")])
        out = cat.parse(urban, rustic)
        self.assertNotIn("15026", out)
        self.assertNotIn("15063", out)
        self.assertIsNone(out["15902"]["revision"])
        self.assertEqual((out["15902"]["land_value"], out["15902"]["rustic_ha"], out["15902"]["units"]), (2e6, 4000, 200))
        self.assertEqual(out["15902"]["uses"]["residencial"], 100)
        self.assertEqual(out["15902"]["use_values"]["oficinas"], 200_000)

    def test_a_merger_value_by_use_sums_the_parts_that_publish_it(self):
        urban, rustic = every_province([urban_row("15026"), urban_row("15063", V_CAT_OFICINAS=None)],
                                       [rustic_row("15026"), rustic_row("15063")])
        rec = cat.parse(urban, rustic)["15902"]
        self.assertEqual(rec["use_values"]["oficinas"], 100_000)  # 15026's; 15063 hides its 5
        self.assertEqual(rec["uses"]["oficinas"], 10)
        self.assertEqual(rec["hidden_units"]["oficinas"], 5)
        self.assertIsNone(rec["use_values"]["solar"])  # no part publishes it
        self.assertEqual(rec["hidden_units"]["solar"], 0)  # and no part has any

    def test_the_hidden_units_are_those_of_a_blank_value(self):
        urban, rustic = every_province()
        urban[0] = urban_row(urban[0]["COD_INE_MUNI"], V_CAT_INDUSTRIAL=None)
        rec = cat.parse(urban, rustic)[urban[0]["COD_INE_MUNI"]]
        self.assertEqual(rec["hidden_units"]["industrial"], 5)
        self.assertEqual(rec["hidden_units"]["residencial"], 0)

    def test_a_municipality_only_in_the_rustic_file_raises(self):
        urban, rustic = every_province(extra_rustic=[rustic_row("28002")])
        with self.assertRaisesRegex(RuntimeError, "no URBANA row"):
            cat.parse(urban, rustic)

    def test_a_foral_row_raises(self):
        urban, rustic = every_province([urban_row("31001")])
        with self.assertRaisesRegex(RuntimeError, "foral"):
            cat.parse(urban, rustic)

    def test_a_row_of_another_year_raises(self):
        urban, rustic = every_province([urban_row("28002", aref="2025")])
        with self.assertRaisesRegex(RuntimeError, "AREF"):
            cat.parse(urban, rustic)

    def test_a_missing_province_raises(self):
        urban, rustic = every_province()
        with self.assertRaisesRegex(RuntimeError, "no rows for provinces"):
            cat.parse(urban[1:], rustic)

    def test_a_code_outside_its_province_raises(self):
        with self.assertRaises(RuntimeError):
            cat.ine_code({"COD_INE_PROV": "28", "COD_INE_MUNI": "08019"})

    def test_the_header_row_is_found(self):
        rows = [[], ["AREF", "COD_INE_MUNI"], ["2026", "28079"], []]
        self.assertEqual(cat.table(rows), [{"AREF": "2026", "COD_INE_MUNI": "28079"}])


def mivau_sheet(rows_by_name: dict[str, list]) -> list[list]:
    """A sheet in the bulletin's layout: years every four columns from column 2, quarters under them, two change
    columns at the end. Two years: 2025 (4 quarters) and 2026 (2)."""
    years = [None, None, "Año 2025", None, None, None, "Año 2026", None, "Variación  Trimestral", "Variación  Interanual"]
    quarters = [None, None, "1º", "2º", "3º", "4º", "1º", "2º", "1º", "2º"]
    out = [[] for _ in range(10)] + [years, [None, None, " (trimestre)"], quarters]
    return out + [[None, name, *vals, "9.9", "9.9"] for name, vals in rows_by_name.items()]


def province_rows(value="100.0"):
    """A row for every province name the bulletin writes."""
    names = {code: name for code, (_, name) in PROVINCES.items()} | {
        "20": "Guipúzcoa", "48": "Vizcaya", "15": "Coruña (A)", "35": "Palmas (Las)", "07": "Balears (Illes)",
        "33": "Asturias (Principado de )", "28": "Madrid (Comunidad de)", "30": "Murcia (Región de)",
        "31": "Navarra (Comunidad Foral de)", "26": "Rioja (La)", "05": "Avila             ", "01": "Álava"}
    return {names[c]: [value] * 6 for c in PROVINCES if c not in ps.CEUTA_MELILLA}


class PrecioSueloTest(unittest.TestCase):
    def test_the_header_gives_year_and_quarter_columns(self):
        cols = ps.columns(mivau_sheet({}))
        self.assertEqual([(y, q) for _, y, q in cols], [(2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1), (2026, 2)])
        self.assertEqual(cols[0][0], 2)

    def test_no_figure_cells_are_null(self):
        for v in ("n.s.", "n.s", ".", " ", None):
            self.assertIsNone(ps.cell(v), v)
        self.assertEqual(ps.cell("12.5"), 12.5)
        with self.assertRaises(ValueError):
            ps.cell("abc")

    def test_every_province_name_maps_and_communities_do_not(self):
        for name in province_rows():
            self.assertIsNotNone(ps.province_code(name), name)
        for name in ("Andalucía", "País Vasco", "Ceuta y Melilla", "Castilla y León"):
            self.assertIsNone(ps.province_code(name), name)
        self.assertEqual(len({ps.province_code(n) for n in province_rows()}), 50)

    def test_parse_gives_every_province_and_null_ceuta_melilla(self):
        rows = {"TOTAL NACIONAL": ["1", "2", "3", "4", "5", "6"], **province_rows(), "Andalucía": ["7"] * 6,
                "Ceuta y Melilla": ["n.s."] * 6}
        out = ps.parse(mivau_sheet(rows), mivau_sheet(rows))
        self.assertEqual(out["latest"], [2026, 2])
        self.assertEqual(out["nation"]["price4"], 4.5)  # 3, 4, 5, 6
        self.assertEqual(out["nation"]["sales4"], 18)
        self.assertIsNone(out["provinces"]["51"])
        self.assertIsNone(out["provinces"]["52"])
        self.assertEqual(out["provinces"]["28"]["price4"], 100)

    def test_a_missing_province_raises(self):
        rows = {"TOTAL NACIONAL": ["1"] * 6, **province_rows()}
        rows.pop("Madrid (Comunidad de)")
        with self.assertRaisesRegex(RuntimeError, "28"):
            ps.parse(mivau_sheet(rows), mivau_sheet(rows))

    def test_price4_is_the_median_of_three_or_four_of_the_last_four_quarters(self):
        keys = [(2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1)]

        def p4(values):
            return ps.summary(dict(zip(keys, values)), {}, (2026, 1))

        self.assertEqual(p4([9, 1, 2, 3, 4])["price4"], 2.5)
        self.assertEqual(p4([9, None, 2, 3, 4])["price4"], 3)
        self.assertIsNone(p4([9, None, None, 3, 4])["price4"])
        self.assertEqual(p4([9, None, None, 3, 4])["quarters"], 2)

    def test_one_jumpy_quarter_does_not_carry_price4(self):
        # Gipuzkoa's four quarters to 2026 Q2: the mean would be 303.22
        keys = [(2025, 3), (2025, 4), (2026, 1), (2026, 2)]
        out = ps.summary(dict(zip(keys, [172.85, 153.28, 160.56, 726.19])), {k: 11 for k in keys}, (2026, 2))
        self.assertEqual((out["price4"], out["sales4"]), (166.7, 44))

    def test_a_blank_quarter_header_keeps_its_column(self):
        sheet = mivau_sheet({})
        quarters = sheet[12]
        quarters[5] = None  # 2025's fourth quarter, as 2023 Q4 in the real sales table
        self.assertEqual([(c, y, q) for c, y, q in ps.columns(sheet)][3], (5, 2025, 4))
        self.assertEqual(len(ps.columns(sheet)), 6)

    def test_a_short_earlier_year_or_a_misplaced_header_raises(self):
        sheet = mivau_sheet({})
        sheet[10] = [None, None, "Año 2025", None, None, "Año 2026", None, None, "Variación  Trimestral"]
        with self.assertRaisesRegex(RuntimeError, "2025 has 3"):
            ps.columns(sheet)
        sheet = mivau_sheet({})
        sheet[12][4] = "2º"
        with self.assertRaisesRegex(RuntimeError, "place 3"):
            ps.columns(sheet)

    def test_tables_with_different_quarters_raise(self):
        rows = {"TOTAL NACIONAL": ["1"] * 6, **province_rows()}
        short = mivau_sheet(rows)
        short[10] = short[10][:7] + [None, "Variación  Trimestral"]
        short[12] = short[12][:7] + [None, "1º"]
        with self.assertRaisesRegex(RuntimeError, "different quarters"):
            ps.parse(mivau_sheet(rows), short)


class PoolingTest(unittest.TestCase):
    geoids = ["28001", "28002", "31001"]
    pops = [1000, 100, 50]

    def test_a_hex_divides_its_pooled_sums(self):
        parts = [(10.0, 2.0), (30.0, 1.0), None]
        # hex 0 holds half of 28001 (500 of 1000) and all of 28002: (5 + 30) ÷ (1 + 1) = 17.5
        self.assertEqual(sl.pooled(parts, self.pops, [[(0, 500), (1, 100)]], 1), [17.5])

    def test_a_foral_part_is_left_out_and_an_all_foral_hex_is_null(self):
        parts = [(10.0, 2.0), (30.0, 1.0), None]
        self.assertEqual(sl.pooled(parts, self.pops, [[(0, 1000), (2, 50)], [(2, 50)]], 1), [5.0, None])

    def test_the_age_is_that_of_the_part_with_most_residents(self):
        ages = [10, 30, None]
        self.assertEqual(sl.largest_part(ages, [[(0, 100), (1, 90)], [(0, 10), (1, 90)], [(2, 50), (1, 1)], [(2, 9)]]),
                         [10, 30, 30, None])

    def test_ratio_drops_zero_and_missing(self):
        self.assertIsNone(sl.ratio({"a": 0, "b": 31.6}, "a", "b"))
        self.assertIsNone(sl.ratio(None, "a", "b"))
        self.assertEqual(sl.ratio({"a": 2, "b": 4}, "a", "b", 10), (20, 4))


class GuardTest(unittest.TestCase):
    def test_a_code_not_on_the_map_raises(self):
        with self.assertRaisesRegex(RuntimeError, "not in SIANE"):
            sl.check_codes({"municipalities": {"28001": {}, "28999": {}}}, ["28001"])

    def test_a_common_regime_municipality_without_a_row_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no row"):
            sl.check_codes({"municipalities": {"28001": {}}}, ["28001", "28002", "31001"])
        sl.check_codes({"municipalities": {"28001": {}}}, ["28001", "31001"])  # a foral one needs none

    def test_a_null_land_hex_needs_a_reason(self):
        weights, owner = [[(0, 5)], [(1, 5)], []], [0, 0, -1]
        sl.check_nulls("x", [1, None, None], weights, owner, lambda k: k == 1)
        with self.assertRaisesRegex(RuntimeError, "1 land hexes"):
            sl.check_nulls("x", [None, None, None], weights, owner, lambda k: k == 1)

    def test_totals_pool_the_municipalities(self):
        rec = cat.parse(*every_province())["28001"]
        t = sl.cat_totals([rec, {**rec, "units": 50}])
        self.assertEqual(t, {"units": 150, "value": 6_000_000, "land_share": 0.3333, "land_m2": 100})
        self.assertEqual(sl.rustic_per_ha([rec, {**rec, "rustic_value": 0}]), 500)


def payloads():
    """A Catastro with Madrid (two municipalities) and Ávila, and a MIVAU price for Madrid, Navarra and Ceuta."""
    recs = cat.parse(*every_province([urban_row("28002", V_SUELO="3000000.0")], [rustic_row("28002")]))
    munis = {k: recs[k] for k in ("28001", "28002", "05001")}
    price = {"price4": 380.5, "sales4": 1834, "quarters": 4, "series": [[2026, 2, 400, 500]]}
    mivau = {"latest": [2026, 2], "nation": price, "updated": "2026-10-09",
             "provinces": {"28": price, "31": {**price, "price4": 170, "sales4": 40}, "51": None}}
    return {"data": {"year": 2026, "municipalities": munis}, "vintage": "x"}, {"data": mivau, "vintage": "y"}


class SueloDocTest(unittest.TestCase):
    def test_the_doc_holds_what_the_advisor_reads_and_null_where_there_is_no_figure(self):
        doc = sl.suelo_doc(*payloads())
        self.assertEqual(set(doc), {"year", "catastro", "mivau", "foral"})
        self.assertEqual(set(doc["catastro"]["nation"]), {"units", "value", "land_share", "land_m2"})
        provs = doc["catastro"]["provinces"]
        self.assertEqual(provs["28"], {"land_m2": 200})  # (1 + 3) M€ ÷ 20,000 m²
        self.assertIsNone(provs["31"])  # foral: no Catastro row
        self.assertEqual(len(provs), 52)
        mivau = doc["mivau"]["provinces"]
        self.assertEqual(mivau["31"], {"price4": 170, "sales4": 40})  # the foral province has a price
        self.assertIsNone(mivau["51"])
        self.assertIsNone(mivau["05"])  # no row at all
        self.assertEqual(doc["mivau"]["latest"], [2026, 2])


class CheckTest(unittest.TestCase):
    def write(self, lenses, doc):
        d = Path(tempfile.mkdtemp())
        (d / "lenses.json").write_text(json.dumps({"lenses": lenses}))
        if doc is not None:
            (d / "suelo.json").write_text(json.dumps(doc))
        return d

    def lenses(self, age=10):
        return [{"id": "land_value", "values": [100, None]}, {"id": "rural_value", "values": [1500]},
                {"id": "ponencia_age", "values": [age, 0]}]

    def run_check(self, d):
        with mock.patch.object(sl, "active", return_value=mock.Mock(id="es")):
            return sl.check(d)

    def doc(self):
        provs = {p: None if p in cat.FORAL_PROVINCES else {"land_m2": 100} for p in PROVINCES}
        return {"year": 2026, "catastro": {"nation": {"land_m2": 114}, "provinces": provs},
                "mivau": {"latest": [2026, 2], "provinces": {"28": {"price4": 380, "sales4": 9}}},
                "foral": list(cat.FORAL_PROVINCES)}

    def test_a_good_web_dir_passes(self):
        out = self.run_check(self.write(self.lenses(), self.doc()))
        self.assertEqual([s for s, _ in out], ["PASS"] * 4, out)

    def test_an_age_out_of_range_and_a_wrong_null_fail(self):
        doc = self.doc()
        doc["catastro"]["provinces"]["28"] = None
        out = self.run_check(self.write(self.lenses(age=sl.AGE_MAX + 1), doc))
        self.assertEqual([s for s, _ in out], ["PASS", "PASS", "FAIL", "FAIL"], out)

    def test_a_missing_lens_fails_and_a_missing_doc_is_a_note(self):
        self.assertEqual(self.run_check(self.write(self.lenses()[:2], None))[0][0], "FAIL")
        self.assertEqual(self.run_check(self.write(self.lenses(), None))[-1][0], "NOTE")

    def test_another_country_checks_nothing(self):
        with mock.patch.object(sl, "active", return_value=mock.Mock(id="us")):
            self.assertEqual(sl.check("/nonexistent"), [])

if __name__ == "__main__":
    unittest.main()
