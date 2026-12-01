"""The SIU land classes source (pipeline/sources/es/siu_clases_suelo.py, DECISIONS F114) on hand-made pages and rows:
class mapping, page integrity, code drift, the in-force filter, the Excel tables and the cross-check."""

import unittest

from pipeline.core.geo import LambertAzimuthalEllipsoid
from pipeline.sources.es import siu_clases_suelo as siu

LAEA = LambertAzimuthalEllipsoid()


def feature(oid, code="28079", clase="SUELO URBANO", baja=99999999, nucl="0", rings=None):
    rings = rings or [[[-3.7, 40.4], [-3.7, 40.41], [-3.69, 40.41], [-3.69, 40.4], [-3.7, 40.4]]]
    return {"attributes": {"OBJECTID": oid, "ProvINE": code, "ClaseSuelo": clase, "NuclRural": nucl,
                           "FechaBaja": baja}, "geometry": {"rings": rings}}


MUN_HEAD = ["ProvINE", "DenoMun", "Planeamiento", "MunTotSue", "MunPrSuCon", "MunPrADes", "MunPrSuNoC", "MunPrSuzDe",
            "MunPrSuzNd", "MunPrSnUzb", "MunPrOtr", "Fuente", "FechaAct"]


class FeaturesTest(unittest.TestCase):
    def test_every_class_maps_to_an_id_in_the_excel_order(self):
        self.assertEqual(siu.IDS, ["urbano_consolidado", "urbano_no_consolidado", "urbanizable_delimitado",
                                   "urbanizable_no_delimitado", "no_urbanizable", "sistemas_generales"])
        pages = [{"features": [feature(k, clase=c) for k, c in enumerate(siu.CLASSES)]}]
        got = siu.features(pages, len(siu.CLASSES), {"28079"})
        self.assertEqual([f["class"] for f in got], siu.IDS)

    def test_an_unknown_class_fails(self):
        with self.assertRaisesRegex(RuntimeError, "unknown class"):
            siu.features([{"features": [feature(1, clase="SUELO RÚSTICO")]}], 1, {"28079"})

    def test_a_duplicate_objectid_or_a_count_mismatch_fails(self):
        with self.assertRaisesRegex(RuntimeError, "OBJECTID 1 twice"):
            siu.features([{"features": [feature(1)]}, {"features": [feature(1)]}], 2, {"28079"})
        with self.assertRaisesRegex(RuntimeError, "service counts 3"):
            siu.features([{"features": [feature(1), feature(2)]}], 3, {"28079"})

    def test_a_service_error_page_fails(self):
        with self.assertRaisesRegex(RuntimeError, "answered an error"):
            siu.features([{"error": {"code": 500}}], 0, {"28079"})

    def test_a_code_not_in_siane_fails(self):
        with self.assertRaisesRegex(RuntimeError, "28999 is not in SIANE"):
            siu.features([{"features": [feature(1, code="28999")]}], 1, {"28079"})

    def test_a_polygon_out_of_force_fails(self):
        with self.assertRaisesRegex(RuntimeError, "no longer in force"):
            siu.features([{"features": [feature(1, baja=20240101)]}], 1, {"28079"})

    def test_nucleo_rural_is_kept_in_its_class(self):
        (f,) = siu.features([{"features": [feature(1, clase="SUELO NO URBANIZABLE", nucl="1")]}], 1, {"28079"})
        self.assertEqual((f["class"], f["nucleo_rural"]), ("no_urbanizable", True))


class AreaTest(unittest.TestCase):
    def test_a_square_with_a_hole_on_the_equal_area_plane(self):
        # Esri winding: the outer ring clockwise, the hole counter-clockwise. 0.1° × 0.1° near Madrid, minus a quarter.
        outer = [(-3.7, 40.4), (-3.7, 40.5), (-3.6, 40.5), (-3.6, 40.4), (-3.7, 40.4)]
        hole = [(-3.675, 40.425), (-3.625, 40.425), (-3.625, 40.475), (-3.675, 40.475), (-3.675, 40.425)]
        whole = siu.area_km2([outer])
        # A degree of latitude is about 111 km and of longitude 111 × cos(40.45°) km.
        self.assertAlmostEqual(whole, 0.1 * 111.0 * 0.1 * 84.6, delta=0.3)
        self.assertAlmostEqual(siu.area_km2([outer, hole]), whole * 0.75, delta=0.05)


class ExcelTest(unittest.TestCase):
    def test_municipal_rows_and_the_blank_ones(self):
        rows = [MUN_HEAD,
                ["01001", "Alegría-Dulantzi", "Normas Subsidiarias (2007)", "20", "8.429", "2.139", "0.218", "1.92",
                 "1.542", "87.888", "0", "Comunidad Autónoma y elaboración propia", "01/12/2019"],
                ["03007", "Alcosser", "Delimitación de Suelo (1996)", None, None, None, None, None, None, None, None,
                 "Elaboración propia", "09/03/2026"]]
        munis, blank = siu.municipalities(rows)
        self.assertEqual(blank, ["03007"])
        self.assertIsNone(munis["03007"]["shares"])
        a = munis["01001"]
        self.assertEqual((a["plan_year"], a["updated"]), (2007, "2019-12-01"))
        self.assertEqual(a["shares"]["urbanizable_delimitado"], 1.92)
        self.assertEqual(a["shares"]["urbano_no_consolidado"], 0.218)  # MunPrADes (a sum) is not read

    def test_the_national_row_and_the_plan_list(self):
        nac = siu.nation([["MunEstud", "ETotSue", "EPrSuCon", "EPrADes", "EPrSuNoC", "EPrSuzDe", "EPrSuzNd",
                           "EPrSnUzb", "EPrOtr"],
                          ["5951 (72%)", "414420", "2.0579999999999998", "1.28", "0.243", "1.041", "0.854",
                           "95.710999999999999", "0.319"]])
        self.assertEqual(nac["urbano_consolidado"], 2.058)
        self.assertEqual(nac["km2"], 414420)
        plans = siu.plans([["PROVMUNTEXT", "NOMBRE", "FIGURAVIGENTE", "FECHAFIGURA"],
                           ["08276", "Tagamanent", "Normas Subsidiarias", "2002"],
                           ["44001", "Ababuj", "Sin Planeamiento", "0"]])
        self.assertEqual(plans, {"08276": {"figure": "normas_subsidiarias", "year": 2002},
                                 "44001": {"figure": "sin_planeamiento", "year": None}})
        with self.assertRaisesRegex(RuntimeError, "unknown planning instrument"):
            siu.plans([["PROVMUNTEXT", "NOMBRE", "FIGURAVIGENTE", "FECHAFIGURA"], ["1", "x", "Plan Parcial", "1"]])
        self.assertEqual(siu.snapshot_day("SIU.SIU_PLAN_MUN_20261118"), "2026-11-18")


class CrossCheckTest(unittest.TestCase):
    MUNIS = {code: {"shares": {"urbano_consolidado": 10.0, "urbano_no_consolidado": 0.0,
                               "urbanizable_delimitado": 0.0, "urbanizable_no_delimitado": 0.0,
                               "no_urbanizable": 90.0, "sistemas_generales": 0.0}} for code in ("01001", "01002")}

    def geom(self, urban):
        return {code: dict.fromkeys(siu.IDS, 0.0) | {"urbano_consolidado": urban, "no_urbanizable": 100 - urban}
                for code in ("01001", "01002")}

    def test_shares_that_agree_pass_and_report_the_spread(self):
        spread = siu.cross_check(self.geom(10.4), self.MUNIS, max_bad=0)
        self.assertEqual((spread["checked"], spread["differ"]), (2, []))
        self.assertAlmostEqual(spread["max_pp"], 0.4)

    def test_a_doctored_share_fails(self):
        with self.assertRaisesRegex(RuntimeError, "2 municipalities"):
            siu.cross_check(self.geom(15.0), self.MUNIS, max_bad=1)

    def test_a_blank_excel_row_is_not_checked(self):
        munis = {**self.MUNIS, "01002": {"shares": None}}
        self.assertEqual(siu.cross_check(self.geom(10.0), munis, max_bad=0)["checked"], 1)


if __name__ == "__main__":
    unittest.main()
