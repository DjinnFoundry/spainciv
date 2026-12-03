"""«Cazador y presa» (pipeline/build/spain_cazador.py, DECISIONS A166, E445-E447): the harvest lenses per 100 km² of
the province, blank provinces as no data, Spain's figure over the provinces with one, the atlas squares in their own
UTM zone, the panel's file and check()."""

import unittest

from pipeline import countries
from pipeline.build import spain_cazador as C
from pipeline.build.lenses import compact_by_state
from pipeline.build.spain_parecidos import area_km2
from pipeline.core.hexgrid import HexGrid
from pipeline.core.lang import pick_all
from pipeline.core.utm import utm_to_lonlat

# Three provinces as world.json's states: Madrid with every figure, Vizcaya blank, Guipúzcoa with no row.
STATES = [{"fips": "28"}, {"fips": "48"}, {"fips": "20"}]
OWNER = [0, 0, 1, 2, -1]


def ring(lon0, lat0, size):
    return [[[lon0, lat0], [lon0 + size, lat0], [lon0 + size, lat0 + size], [lon0, lat0 + size]]]


SIANE = [{"fips": "28", "rings": ring(-4, 40, 0.5)}, {"fips": "48", "rings": ring(-3, 43, 0.2)},
         {"fips": "20", "rings": ring(-2, 43, 0.2)}]
HUNTED = {"conejo": 1000, "corzo": 0, "jabali": 50, "ciervo": 7, "gamo": None}
BLANK = dict.fromkeys(HUNTED)
CITE = {"url": "https://example.org/x.pdf", "page": "3", "title": "T", "quote": "Q"}
CAZA = {
    "label": "Anuario de Estadística Forestal 2024", "header": "Número de capturas (cabecera)",
    "released_header": "Sueltas", "spain": {"hunted": HUNTED, "released": {"conejo": 10, "corzo": None, "jabali": None}},
    "provinces": {"28": {"name": "Madrid", "hunted": HUNTED, "released": {"conejo": 10, "corzo": None, "jabali": None}},
                  "48": {"name": "Vizcaya", "hunted": BLANK, "released": None}},
    "citations": {"lynx": CITE, "wolf": CITE, "method": CITE},
}
# Madrid's lattice points sit in one UTM square of zone 30; the other provinces' in another.
IN, OUT = (-3.7, 40.4), (-2.9, 43.1)
SQUARE_IN = C.utm_code(*IN)
IEET = {"squares": {"30TVK47": list(SQUARE_IN)},
        "species": {sp: {"cells": ["30TVK47"]} for sp in ("conejo", "corzo", "jabali", "ciervo")}}


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        grid = HexGrid(radius=countries.COUNTRIES["es"].hex_radius_km, cols=5, rows=1)
        points = {i: [(*(IN if o == 0 else OUT), -1)] * 84 for i, o in enumerate(OWNER) if o >= 0}
        cls.lenses, files = C.lenses({"owner": OWNER, "states": STATES}, None, grid, [], points, CAZA, IEET, SIANE)
        cls.doc = files[C.FILE]
        cls.by_id = {l["id"]: l for l in cls.lenses}


class HarvestTest(Fixture):
    def test_count_per_100_km2_of_the_province(self):
        km2 = round(area_km2(SIANE[0]["rings"]), 1)
        lens = self.by_id["caza_conejo"]
        self.assertEqual(lens["values"][:2], [round(1000 / km2 * 100)] * 2)  # whole from 10 up
        self.assertEqual(self.doc["harvest"]["provinces"][0]["km2"], km2)
        self.assertEqual((lens["group"], lens["source"], lens["values_by"]), ("fauna", "miteco_caza", "state"))

    def test_density_rounds_two_decimals_under_ten_and_whole_from_ten(self):
        self.assertEqual(C.density(3, 1000), 0.3)
        self.assertEqual(C.density(1, 7000), 0.01)
        self.assertEqual(C.density(1234, 100), 1234)
        self.assertIsNone(C.density(None, 100))

    def test_a_blank_province_and_one_with_no_row_are_no_data_never_zero(self):
        lens = self.by_id["caza_jabali"]
        self.assertEqual(lens["values"][2:], [None, None, None])
        self.assertEqual(self.by_id["caza_corzo"]["values"][0], 0)  # a real 0 stays 0
        self.assertIn("Bizkaia", lens["description"]["es"])
        self.assertIn("Gipuzkoa", lens["description"]["es"])
        self.assertEqual(self.doc["harvest"]["provinces"][1:], [
            {"km2": round(area_km2(SIANE[1]["rings"]), 1), **BLANK}, None])

    def test_spain_is_the_provinces_with_a_figure_over_their_area(self):
        km2 = round(area_km2(SIANE[0]["rings"]), 1)
        self.assertEqual(self.by_id["caza_jabali"]["national"], round(50 / km2 * 100, 2))
        self.assertEqual(self.by_id["caza_jabali"]["national_basis"], "provinces_area")

    def test_a_species_blank_everywhere_fails_with_its_name(self):
        everywhere = {**CAZA, "provinces": {c: {**p, "hunted": {**p["hunted"], "jabali": None}}
                                           for c, p in CAZA["provinces"].items()}}
        grid = HexGrid(radius=countries.COUNTRIES["es"].hex_radius_km, cols=5, rows=1)
        with self.assertRaisesRegex(RuntimeError, r"jabali.*Número de capturas \(cabecera\)"):
            C.lenses({"owner": OWNER, "states": STATES}, None, grid, [], {}, everywhere, IEET, SIANE)

    def test_each_note_names_the_other_lens_of_its_species(self):
        note = pick_all(self.by_id["caza_corzo"]["note"], "es")
        self.assertIn("«Corzo: dónde vivía (atlas 2007)»", note)
        self.assertIn("«Cazador y presa»", note)
        self.assertIn("“Roe deer: where it lived (2007 atlas)”", pick_all(self.by_id["caza_corzo"]["note"], "en"))
        self.assertIn("«Corzos cazados»", pick_all(self.doc["atlas"]["corzo"]["note"], "es"))
        self.assertIn("“Wild boar hunted”", pick_all(self.doc["atlas"]["jabali"]["note"], "en"))

    def test_english_texts_quote_with_curly_quotes_as_the_maps_other_notes_do(self):
        # A127's cross-references read «…» in Spanish and “…” in English.
        texts = [l[k] for l in self.lenses for k in ("note", "description")]
        texts += [self.doc["atlas"][sp][k] for sp in C.HUNTED for k in ("note", "description")]
        for text in texts:
            self.assertNotIn("«", pick_all(text, "en"))
            self.assertNotIn("“", pick_all(text, "es"))

    def test_units_are_the_provinces_with_a_figure(self):
        units = self.by_id["caza_conejo"]["units"]
        self.assertEqual((units["level"], list(units["values"])), ("province", ["28"]))

    def test_values_are_written_once_per_province(self):
        lenses = [{**l, "values": list(l["values"])} for l in self.lenses]
        compact_by_state(lenses, OWNER, len(STATES))
        self.assertEqual([len(l["values"]) for l in lenses], [3, 3, 3])
        self.assertEqual(lenses[0]["values"][1:], [None, None])

    def test_cervids_per_km2_count_a_blank_species_as_none(self):
        km2 = {"28": 100.0, "48": 50.0}
        per, spain = C.harvest_density({c: p["hunted"] for c, p in CAZA["provinces"].items()}, km2,
                                       ("ciervo", "corzo", "gamo"))
        self.assertEqual(per, {"28": 0.07})  # Vizcaya has no figure for any of them and is left out
        self.assertEqual(spain, 0.07)


class AtlasTest(Fixture):
    def test_utm_code_is_the_square_in_the_zone_of_the_longitude(self):
        zone, x0, y0 = C.utm_code(-3.7038, 40.4168)  # Puerta del Sol: 30TVK47
        self.assertEqual((zone, x0, y0), (30, 440000, 4470000))
        self.assertEqual(C.utm_code(-6.5, 42.0)[0], 29)
        self.assertEqual(C.utm_code(1.0, 41.5)[0], 31)
        self.assertEqual(C.utm_code(-15.4, 28.1)[0], 28)  # Gran Canaria
        lon, lat = utm_to_lonlat(x0 + 5000, y0 + 5000, zone)
        self.assertEqual(C.utm_code(lon, lat), (zone, x0, y0))

    def test_whole_percent_of_each_land_hex_in_the_squares(self):
        for sp in C.HUNTED:
            self.assertEqual(self.doc["atlas"][sp]["values"], [100, 100, 0, 0, None], sp)
            self.assertEqual(set(self.doc["atlas"][sp]), {"values", "description", "note"}, "only what the panel reads")
        note = pick_all(self.doc["atlas"]["corzo"]["note"], "es")
        self.assertIn("2007", note)
        self.assertIn("EEA, 2013-2018", note)

    def test_the_pairs_quote_their_strategy_with_its_page(self):
        lynx, wolf = self.doc["pairs"]
        self.assertEqual((lynx["predator"], lynx["prey"], lynx["cite"]["page"]), ("lynx", ["conejo"], "3"))
        self.assertEqual(wolf["prey"], ["corzo", "jabali"])
        self.assertNotIn("also", wolf)
        self.assertNotIn("released_header", self.doc["harvest"])
        self.assertIn("70 %", lynx["line"]["es"])


class PointerTest(unittest.TestCase):
    def test_the_lynx_and_wolf_notes_name_the_panel_and_the_lens_that_opens_it(self):
        from pipeline.core.lang import tr
        lenses = [{"id": "lynx", "note": tr("Cuadrículas.", "Squares.")}, {"id": "wolf", "note": tr("C.", "S.")},
                  {"id": "bear", "note": tr("Oso.", "Bear.")}]
        C.point_to_panel(lenses)
        self.assertIn("«Cazador y presa»", pick_all(lenses[0]["note"], "es"))
        self.assertIn("«Conejos cazados»", pick_all(lenses[0]["note"], "es"))
        self.assertIn("“Hunter and prey”", pick_all(lenses[1]["note"], "en"))
        self.assertIn("«Corzos cazados» del grupo Fauna", pick_all(lenses[1]["note"], "es"))
        self.assertIn("in the Wildlife group", pick_all(lenses[0]["note"], "en"))
        for lens in lenses:
            self.assertNotIn("«", pick_all(lens["note"], "en"))
        self.assertEqual(pick_all(lenses[2]["note"], "es"), "Oso.")


class CheckTest(Fixture):
    def good(self):
        lenses = {l["id"]: {**l, "values": [10.0] * C.MIN_PROVINCES} for l in self.lenses}
        doc = {"atlas": {sp: {"values": [1] * C.MIN_ATLAS_HEXES + [None]} for sp in C.HUNTED}}
        return lenses, doc, C.MIN_ATLAS_HEXES + 1

    def test_a_good_map_passes(self):
        self.assertEqual(C.problems(*self.good(), 1000), [])

    def test_failures(self):
        lenses, doc, n = self.good()
        self.assertIn("lens caza_corzo missing", C.problems({k: v for k, v in lenses.items() if k != "caza_corzo"},
                                                             doc, n, 0))
        few = {**lenses, "caza_conejo": {**lenses["caza_conejo"], "values": [1.0] * (C.MIN_PROVINCES - 1)}}
        self.assertTrue(any("fewer than" in m for m in C.problems(few, doc, n, 0)))
        negative = {**lenses, "caza_jabali": {**lenses["caza_jabali"], "values": [-1.0] * C.MIN_PROVINCES}}
        self.assertTrue(any("negative" in m for m in C.problems(negative, doc, n, 0)))
        self.assertTrue(any("one value per hex" in m for m in C.problems(lenses, doc, n + 1, 0)))
        bad = {"atlas": {**doc["atlas"], "conejo": {"values": [101] * n}}}
        self.assertTrue(any("outside 0..100" in m for m in C.problems(lenses, bad, n, 0)))
        self.assertTrue(any("budget" in m for m in C.problems(lenses, doc, n, C.FILE_GZIP_BUDGET + 1)))
        self.assertEqual(C.problems(lenses, None, n, 0), [f"{C.FILE}.json missing"])


if __name__ == "__main__":
    unittest.main()
