"""Businesses won and lost (Spain): the lens «Saldo de empresas» and the Economy advisor's figures
(pipeline/build/spain_empresas.py, DECISIONS E698-E700) on a made-up interim, easy to check by hand: the cut of
MIN_FIRMS, the rest of a province as the province less its own units (secret municipalities included), Galdakao and
Usansolo joined, the hex rule, the symmetric scale, the tooltip lines in both languages, the headline and every rule
check() enforces."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline import countries
from pipeline.build import game_copy
from pipeline.build import spain_empresas as E
from pipeline.core import lang

from lines_js import NODE, both, lines, no_counties

S = "s"
NONE4 = {"industria": [None, None], "construccion": [None, None], "comercio": [None, None], "servicios": [None, None]}


def muni(name, total, industria=None, construccion=None, comercio=None, servicios=None):
    groups = {"industria": industria, "construccion": construccion, "comercio": comercio, "servicios": servicios}
    return {"name": name, "total": total, **{g: v or [None, None] for g, v in groups.items()}}


# Madrid (28): Madrid own; La Acebeda 99 businesses (under the cut); 28002 exactly 100 with two secret groups; 28003
# secret. Bizkaia (48): Galdakao and Usansolo (segregated on 1 January 2024, so Usansolo has no 2023 figure); Bilbao
# own without groups (as under 1,000 inhabitants); 48001 small (10 → 12, the only one of 4 to 19); 48002 secret. Ceuta (51): one municipality, no rest.
MUNIS = {
    "28079": muni("Madrid", [1000, 1100], [100, 90], [200, 220], [300, 310], [400, 480]),
    "28001": muni("Acebeda, La", [99, 120]),
    "28002": muni("Robledillo", [100, 90], [S, S], [S, S], [40, 35], [50, 45]),
    "28003": muni("Secreto", [S, S]),
    "48036": muni("Galdakao", [1600, 1500], [100, 90], [200, 190], [700, 600], [600, 620]),
    "48916": muni("Usansolo", [None, 150], [None, 10], [None, 20], [None, 70], [None, 50]),
    "48020": muni("Bilbao", [500, 550]),
    "48001": muni("Pequeño", [10, 12]),
    "48002": muni("Diminuto", [S, 3]),
    "51001": muni("Ceuta", [3369, 3236], [61, 63], [239, 262], [1628, 1484], [1441, 1427]),
    "15026": muni("Cesuras", [None, None]),  # an old code with no figures: ignored
}
GROUPS = ("industria", "construccion", "comercio", "servicios")
PROVINCES = {
    "28": {"total": [1202, 1312], "industria": [110, 100], "construccion": [210, 230], "comercio": [400, 430],
           "servicios": [482, 552]},
    "48": {"total": [2152, 2258], "industria": [150, 160], "construccion": [300, 320], "comercio": [900, 900],
           "servicios": [802, 878]},
    "51": {"total": [3369, 3236], "industria": [61, 63], "construccion": [239, 262], "comercio": [1628, 1484],
           "servicios": [1441, 1427]},
}
SIX = ("informacion", "financieras", "inmobiliarias", "profesionales", "educacion_sanidad", "otros")
GEOIDS = ["28079", "28001", "28002", "28003", "48036", "48916", "48020", "48001", "48002", "51001"]
NAMES = {"28079": "Madrid", "28001": "La Acebeda", "28002": "Robledillo", "28003": "Secreto", "48036": "Galdakao",
         "48916": "Usansolo", "48020": "Bilbao", "48001": "Pequeño", "48002": "Diminuto", "51001": "Ceuta"}
# hex 0: Madrid; hex 1: Madrid 100 and La Acebeda 300 residents; hex 2: nobody; hex 3: Galdakao and Usansolo; hex 4:
# Bilbao, Pequeño and Diminuto; hex 5: Ceuta.
WEIGHTS = [[(0, 1000.0)], [(0, 100.0), (1, 300.0)], [], [(4, 50.0), (5, 50.0)], [(6, 10.0), (7, 30.0), (8, 60.0)],
           [(9, 80000.0)]]
WORLD = {"counties": GEOIDS, "owner": [0, 0, -1, 1, 1, 2]}


def interim() -> dict:
    spain = {g: [sum(p[g][k] for p in PROVINCES.values()) for k in (0, 1)] for g in ("total", *GROUPS)}
    six = {g: [spain["servicios"][0] // 6, spain["servicios"][1] // 6] for g in SIX}
    six["otros"] = [spain["servicios"][k] - 5 * (spain["servicios"][k] // 6) for k in (0, 1)]
    return {"table": 4721, "first_comparable": 2023, "years": [2023, 2025], "spain": spain | six,
            "provinces": copy.deepcopy(PROVINCES), "municipalities": copy.deepcopy(MUNIS),
            "before": {"year": 2022, "total": 7000}}


def units() -> list[dict]:
    return E.units_of(interim(), GEOIDS)


def by_members(us: list[dict]) -> dict:
    return {tuple(u["members"]): u for u in us}


class Units(unittest.TestCase):
    def setUp(self):
        self.units = by_members(units())

    def test_the_cut_takes_100_and_leaves_99(self):
        self.assertTrue(self.units[("28002",)]["own"])
        self.assertNotIn(("28001",), self.units)
        own = sorted(u["members"][0] for u in self.units.values() if u["own"])
        self.assertEqual(own, ["28002", "28079", "48020", "48036", "51001"])

    def test_the_rest_is_the_province_less_its_own_units_secret_ones_included(self):
        rest = next(u for u in self.units.values() if not u["own"] and u["province"] == "28")
        self.assertEqual(rest["members"], ["28001", "28003"])
        self.assertEqual(rest["total"], [1202 - 1000 - 100, 1312 - 1100 - 90])
        # 28002's secret industry and construction leave the rest without them; trade and services subtract
        self.assertEqual(rest["groups"]["industria"], S)
        self.assertEqual(rest["groups"]["comercio"], [400 - 300 - 40, 430 - 310 - 35])
        rest48 = next(u for u in self.units.values() if not u["own"] and u["province"] == "48")
        self.assertEqual(rest48["members"], ["48001", "48002"])
        self.assertEqual(rest48["total"], [2152 - 1600 - 500, 2258 - 1650 - 550])
        self.assertEqual(rest48["groups"]["industria"], None)  # Bilbao has no groups

    def test_galdakao_and_usansolo_are_one_unit_in_both_years(self):
        u = self.units[("48036", "48916")]
        self.assertEqual(u["total"], [1600, 1650])
        self.assertEqual(u["groups"]["industria"], [100, 100])
        self.assertEqual(E.unit_name(u, NAMES.get), ["joined", ["Galdakao", "Usansolo"]])

    def test_a_segregation_before_the_first_year_stays_apart_even_secret(self):
        # Montecorto and Serrato split off from Ronda in 2015 (municipios_cambios.csv) and are secret every year:
        # Ronda keeps its own figure, and the two villages go to the rest of Málaga.
        data = interim()
        data["municipalities"] |= {"29084": muni("Ronda", [2348, 2334]), "29903": muni("Montecorto", [S, S]),
                                   "29904": muni("Serrato", [S, S])}
        data["provinces"]["29"] = {"total": [2400, 2390], **{g: [None, None] for g in GROUPS}}
        us = by_members(E.units_of(data, [*GEOIDS, "29084", "29903", "29904"]))
        self.assertEqual(us[("29084",)]["total"], [2348, 2334])
        self.assertEqual(us[("29903", "29904")]["total"], [52, 56])
        self.assertFalse(us[("29903", "29904")]["own"])
        self.assertEqual(E.unit_problems(list(us.values()), data), [])

    def test_a_town_with_figures_left_without_its_own_fails(self):
        us = [u for u in units() if u["members"] != ["28079"]]
        problems = E.unit_problems(us, interim())
        self.assertIn("28079 has 1000 businesses in both years and no figure of its own", problems)

    def test_ceuta_has_no_rest(self):
        self.assertFalse(any(not u["own"] and u["province"] == "51" for u in self.units.values()))

    def test_an_unknown_code_with_figures_fails_and_one_without_is_ignored(self):
        data = interim()
        data["municipalities"]["99999"] = muni("Nadie", [None, None])
        E.units_of(data, GEOIDS)
        data["municipalities"]["99999"] = muni("Nadie", [5, 6])
        with self.assertRaisesRegex(ValueError, "99999"):
            E.units_of(data, GEOIDS)

    def test_the_units_keep_the_rules(self):
        self.assertEqual(E.unit_problems(units(), interim()), [])


class Hexes(unittest.TestCase):
    def setUp(self):
        self.values = E.hex_values(units(), GEOIDS, WEIGHTS)

    def test_weighted_means_of_the_units_rates(self):
        rest28 = 122 / 102 - 1
        self.assertEqual(self.values[0], 0.1)
        self.assertEqual(self.values[1], round((100 * 0.1 + 300 * rest28) / 400, E.DIGITS))
        self.assertIsNone(self.values[2])
        self.assertEqual(self.values[3], round(1650 / 1600 - 1, E.DIGITS))
        rest48 = 58 / 52 - 1
        self.assertEqual(self.values[4], round((10 * 0.1 + 90 * rest48) / 100, E.DIGITS))
        self.assertEqual(self.values[5], round(3236 / 3369 - 1, E.DIGITS))

    def test_a_hex_of_one_unit_reads_as_its_line(self):
        # One rounding to the lens's 0.1 %, not two: Ceuta's −3.948 % is −3,9 % on the hex and in the line.
        self.assertEqual(self.values[5], -0.039)
        ceuta = next(u for u in units() if u["members"] == ["51001"])
        if NODE:
            self.assertIn("(−3,9 %)", line(ceuta)["es"])


def line(unit: dict) -> dict[str, str]:
    """A unit's line in both languages, as the map writes its row."""
    return dict(zip(("es", "en"), both("firms", E.line(unit, NAMES.get), first=2023, last=2025)))


@unittest.skipUnless(NODE, "node is not installed")
class Lines(unittest.TestCase):
    def setUp(self):
        self.units = by_members(units())

    def line(self, *members):
        return line(self.units[members])

    def test_an_own_unit(self):
        self.assertEqual(self.line("28079"), {
            "es": "Madrid: 1100 empresas activas a 1 de enero de 2025, 100 más que en 2023 (+10,0 %). Industria −10; "
                  "construcción +20; comercio, transporte y hostelería +10; resto de servicios +80.",
            "en": "Madrid: 1,100 active businesses on 1 January 2025, 100 more than in 2023 (+10.0%). Industry −10; "
                  "construction +20; trade, transport and hospitality +10; other services +80."})

    def test_a_unit_without_groups(self):
        self.assertEqual(self.line("48020"), {
            "es": "Bilbao: 550 empresas activas a 1 de enero de 2025, 50 más que en 2023 (+10,0 %). El INE no da "
                  "sectores por debajo de 1000 habitantes.",
            "en": "Bilbao: 550 active businesses on 1 January 2025, 50 more than in 2023 (+10.0%). INE gives no "
                  "sectors below 1,000 inhabitants."})

    def test_a_unit_with_secret_groups(self):
        self.assertEqual(self.line("28002"), {
            "es": "Robledillo: 90 empresas activas a 1 de enero de 2025, 10 menos que en 2023 (−10,0 %). Industria: "
                  "secreto estadístico; construcción: secreto estadístico; comercio, transporte y hostelería −5; resto "
                  "de servicios −5.",
            "en": "Robledillo: 90 active businesses on 1 January 2025, 10 fewer than in 2023 (−10.0%). Industry: "
                  "statistical secrecy; construction: statistical secrecy; trade, transport and hospitality −5; other "
                  "services −5."})

    def test_the_rest_of_a_province(self):
        self.assertEqual(self.line("28001", "28003"), {
            "es": "Resto de la provincia de Madrid (2 municipios sin cifra propia): 122 empresas activas a 1 de enero "
                  "de 2025, 20 más que en 2023 (+19,6 %). Industria: sin cifra, por el secreto estadístico; "
                  "construcción: sin cifra, por el secreto estadístico; comercio, transporte y hostelería +25; resto "
                  "de servicios −5.",
            "en": "Rest of the province of Madrid (2 municipalities without a figure of their own): 122 active "
                  "businesses on 1 January 2025, 20 more than in 2023 (+19.6%). Industry: no figure, because of "
                  "statistical secrecy; construction: no figure, because of statistical secrecy; trade, transport and "
                  "hospitality +25; other services −5."})

    def test_the_rest_of_a_province_where_an_own_unit_has_no_sectors(self):
        # Girona's case: an own unit under 1,000 inhabitants has no trade or services, so the rest has none either
        u = {"own": False, "province": "17", "members": ["17001", "17002"], "name": "Girona", "total": [100, 110],
             "groups": {"industria": [10, 12], "construccion": [20, 19], "comercio": None, "servicios": None}}
        self.assertEqual(line(u)["es"].split("). ", 1)[1],
                         "Industria +2; construcción −1; comercio, transporte y hostelería: sin cifra, porque un "
                         "municipio con cifra propia no tiene sectores; resto de servicios: sin cifra, porque un "
                         "municipio con cifra propia no tiene sectores.")
        self.assertIn("other services: no figure, because a municipality with its own figure has no sectors.",
                      line(u)["en"])

    def test_a_rest_without_any_sector_says_it_once(self):
        self.assertEqual(self.line("48001", "48002"), {
            "es": "Resto de la provincia de Bizkaia (2 municipios sin cifra propia): 58 empresas activas a 1 de enero "
                  "de 2025, 6 más que en 2023 (+11,5 %). Sin cifra por sectores, porque un municipio con cifra propia "
                  "no los tiene.",
            "en": "Rest of the province of Bizkaia (2 municipalities without a figure of their own): 58 active "
                  "businesses on 1 January 2025, 6 more than in 2023 (+11.5%). No figure by sector, because a "
                  "municipality with its own figure has none."})
        u = {**self.units[("48001", "48002")], "groups": dict.fromkeys(GROUPS, S)}
        self.assertTrue(line(u)["es"].endswith(". Sin cifra por sectores, por el secreto estadístico."))
        # Girona's rest: industry and construction secret, the other two missing under 1,000 inhabitants
        u["groups"] = {"industria": S, "construccion": S, "comercio": None, "servicios": None}
        self.assertTrue(line(u)["es"].endswith(
            ". Sin cifra por sectores, unos por el secreto estadístico y otros porque un municipio con cifra propia no "
            "los tiene."))
        self.assertTrue(line({**u, "own": True, "members": ["48020"], "name": "Bilbao"})["en"].endswith(
            ". Sectors under statistical secrecy or without a figure."))

    def test_joined_municipalities_say_so(self):
        got = self.line("48036", "48916")
        self.assertTrue(got["es"].startswith("Galdakao y Usansolo (sumados: eran un solo municipio): 1650 empresas"))
        self.assertTrue(got["en"].startswith("Galdakao and Usansolo (added up: they were one municipality): 1,650"))

    def test_no_change(self):
        u = {**self.units[("28079",)], "total": [1000, 1000]}
        self.assertIn("las mismas que en 2023 (0,0 %)", line(u)["es"])
        self.assertIn("the same as in 2023 (0.0%)", line(u)["en"])


class Lens(unittest.TestCase):
    def setUp(self):
        with no_counties():
            self.lens, self.places = E.lens(interim(), NAMES, WORLD, WEIGHTS)

    def test_shape(self):
        lens = self.lens
        self.assertEqual((lens["id"], lens["group"], lens["format"], lens["decimals"], lens["higher_is"]),
                         ("empresas_saldo", "prosperity", "signed_pct", 1, "neutral"))
        self.assertEqual(lens["ramp"], ["#8c510a", "#d8b365", "#f6e8c3", "#f5f5f5", "#c7eae5", "#5ab4ac", "#01665e"])
        self.assertEqual(lens["domain"][0], -lens["domain"][1])
        self.assertGreater(lens["domain"][1], 0)
        self.assertEqual(lens["places_from"], E.PLACES)
        self.assertTrue(lens["touch_details"])
        self.assertEqual(lens["note"], E.NOTE)

    def test_national_is_spains_row(self):
        spain = interim()["spain"]["total"]
        self.assertEqual(lens_national := self.lens["national"], round(spain[1] / spain[0] - 1, E.DIGITS))
        self.assertEqual(self.lens["national_basis"], "source")
        self.assertIsInstance(lens_national, float)

    def test_units_only_for_own_single_municipalities(self):
        self.assertEqual(self.lens["units"]["level"], "municipality")
        self.assertEqual(sorted(self.lens["units"]["values"]), ["28002", "28079", "48020", "51001"])
        self.assertEqual(self.lens["units"]["values"]["28079"], 0.1)

    def test_one_line_per_unit_and_up_to_three_per_hex_the_most_residents_first(self):
        us = units()
        self.assertEqual(len(self.places["rows"]), len(us))
        self.assertEqual(self.places["vars"], {"first": 2023, "last": 2025})
        names = [u["members"] for u in us]
        labels = self.places["labels"]
        self.assertEqual([names[k] for k in labels[1]], [["28001", "28003"], ["28079"]])
        self.assertIsNone(labels[2])
        self.assertEqual([names[k] for k in labels[4]], [["48001", "48002"], ["48020"]])

    def test_the_median_change_is_rebuilt_from_the_interim(self):
        # 4 to 19 businesses in 2023: only Pequeño, 10 → 12
        self.assertAlmostEqual(E.median_change(interim(), *E.SMALL), 0.2)
        data = {"years": [2023, 2024, 2025], "municipalities": {
            "a": muni("a", [10, 0, 11]), "b": muni("b", [4, 0, 2]), "c": muni("c", [20, 0, 30]),
            "d": muni("d", [S, 0, 5]), "e": muni("e", [8, 0, 10]), "f": muni("f", [5, 0, 5])}}
        # f 0, a 0.1, e 0.25, b 0.5 (the last year against the first); c is out of the band, d is secret
        self.assertAlmostEqual(E.median_change(data, 4, 20), (0.1 + 0.25) / 2)
        self.assertAlmostEqual(E.median_change(data, 4, 9), 0.25)  # f, e, b
        with self.assertRaisesRegex(ValueError, "no municipality"):
            E.median_change(data, 100, 200)

    def test_the_description_names_the_break_the_cut_and_the_rest(self):
        es, en = self.lens["description"]["es"], self.lens["description"]["en"]
        self.assertIn("ruptura de serie", es)
        self.assertIn("7000 empresas a 1 de enero de 2022", es)
        self.assertIn("Los 6 municipios con 100 empresas o más en 2023", es)  # Galdakao and Usansolo are two
        self.assertIn("la mediana del cambio, en valor absoluto, es del 20,0 % entre 4 y 19 empresas", es)
        self.assertIn("the median change, in absolute value, is 20.0% between 4 and 19 businesses", en)
        self.assertIn("resto de la provincia", es)
        self.assertIn("break in the series", en)
        self.assertIn("agriculture, fishing", en)


class Advisor(unittest.TestCase):
    def setUp(self):
        self.doc = E.doc(interim())

    def test_figures(self):
        d = self.doc
        self.assertEqual((d["first"], d["last"]), (2023, 2025))
        self.assertEqual(d["spain"]["total"], [6723, 6806])
        self.assertEqual(d["provinces"]["28"], {"total": [1202, 1312], "groups": {g: PROVINCES["28"][g] for g in GROUPS}})
        self.assertEqual(sorted(d["spain"]["services"]), sorted(SIX))

    def test_the_headline_follows_the_game_copy(self):
        for text in self.doc["headline"]:
            for lg in ("es", "en"):
                self.assertEqual(game_copy.web_problems(text[lg], lg), [], text[lg])
                self.assertEqual(game_copy.headline_problems(text[lg], lg), [], text[lg])
        self.assertEqual([t["es"] for t in self.doc["headline"]],
                         ["Desde 2023 España ha ganado más de ochenta empresas.",
                          "El resto de servicios ha ganado más de 130.",
                          "El comercio, el transporte y la hostelería han perdido más de 110."])

    def test_a_loss_and_a_group_against_the_tide(self):
        spain = {"first": 2023, "total": [100000, 90000],
                 "groups": {"industria": [20000, 21000], "construccion": [20000, 15000], "comercio": [30000, 26000],
                            "servicios": [30000, 28000]}}
        self.assertEqual(E.headline(spain), [
            {"es": "Desde 2023 España ha perdido diez mil empresas.",
             "en": "Since 2023 Spain has lost ten thousand businesses."},
            {"es": "La construcción ha perdido cinco mil.", "en": "Construction has lost five thousand."},
            {"es": "La industria ha ganado mil.", "en": "Industry has gained a thousand."}])

    def test_the_doc_keeps_its_rules(self):
        self.assertEqual(E.doc_problems(self.doc, interim()), [])


class CheckTest(unittest.TestCase):
    def built(self) -> tuple[dict, dict, dict]:
        with no_counties():
            lens, places = E.lens(interim(), NAMES, WORLD, WEIGHTS)
        lens.pop("units")
        return json.loads(json.dumps(lens)), json.loads(json.dumps(E.doc(interim()))), json.loads(json.dumps(places))

    def run_check(self, lens: dict | None, doc: dict | None, places: dict | None = None) -> list[tuple[str, str]]:
        def write(web: Path, name: str, data) -> None:
            base, overlays = lang.split(data, ("es", "en"))
            (web / f"{name}.json").write_text(json.dumps(base))
            (web / lang.overlay_name(f"{name}.json", "en")).write_text(json.dumps(overlays["en"]))

        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            write(web, "lenses", {"lenses": [lens] if lens else []})
            if doc is not None:
                write(web, E.FILE, doc)
            if places is not None:
                write(web, E.PLACES, places)
            return E.check(web)

    def fails(self, out) -> list[str]:
        return [m for lv, m in out if lv == "FAIL"]

    def test_the_built_files_pass(self):
        out = self.run_check(*self.built())
        self.assertEqual([lv for lv, _ in out], ["PASS"], out)

    def test_a_missing_lens_or_file(self):
        lens, doc, places = self.built()
        self.assertIn("lens empresas_saldo missing", self.fails(self.run_check(None, doc, places))[0])
        self.assertIn("no empresas.json", self.fails(self.run_check(lens, None, places))[0])
        self.assertTrue(any("no empresas_lugares.json" in m for m in self.fails(self.run_check(lens, doc, None))))

    def test_another_format(self):
        lens, doc, places = self.built()
        self.assertTrue(any("not signed_pct" in m for m in self.fails(self.run_check({**lens, "format": "pct"}, doc, places))))

    def test_a_domain_that_is_not_symmetric(self):
        lens, doc, places = self.built()
        bad = {**lens, "domain": [-0.05, 0.1]}
        self.assertTrue(any("not symmetric" in m for m in self.fails(self.run_check(bad, doc, places))))

    def test_a_national_that_is_not_spains_row(self):
        lens, doc, places = self.built()
        self.assertTrue(any("national" in m for m in self.fails(self.run_check({**lens, "national": 0.5}, doc, places))))

    def test_provinces_that_do_not_add_up_to_spain(self):
        lens, doc, places = self.built()
        doc["provinces"]["28"]["total"][1] += 1
        self.assertTrue(any("provinces add up" in m for m in self.fails(self.run_check(lens, doc, places))))

    def test_a_headline_that_breaks_the_copy_rules(self):
        lens, doc, places = self.built()
        doc["headline"][0]["es"] = "Desde 2023 España ha ganado 83 empresas, un 1,2 % más."
        self.assertTrue(any("headline" in m for m in self.fails(self.run_check(lens, doc, places))))
        doc["headline"][0]["en"] = ""
        self.assertTrue(any("headline without en" in m for m in self.fails(self.run_check(lens, doc, places))))

    def test_a_missing_note(self):
        lens, doc, places = self.built()
        del doc["notes"]["seat"]
        self.assertTrue(any("note seat" in m for m in self.fails(self.run_check(lens, doc, places))))

    def test_a_file_over_budget(self):
        lens, doc, places = self.built()
        noise = [f"{k:x}{k * 7919 % 104729:x}" for k in range(40000)]
        self.assertTrue(any("over" in m for m in self.fails(self.run_check(lens, doc, {**places, "noise": noise}))))

    def test_units_under_the_cut_or_that_do_not_add_up(self):
        us = units()
        own = next(u for u in us if u["own"])
        own["total"] = [99, 99]
        problems = E.unit_problems(us, interim())
        self.assertTrue(any("under 100" in p for p in problems), problems)
        self.assertTrue(any("province 28" in p for p in problems), problems)

    def test_a_last_year_that_is_not_the_interims(self):
        data = interim()
        data["years"] = [2023, 2026]
        self.assertEqual(E.doc_problems(E.doc(interim()), data), ["last is 2025, the interim's last year is 2026"])

    def test_nothing_to_check_on_the_us_map(self):
        with countries.using("us"):
            self.assertEqual(E.check(Path("/nonexistent")), [])


if __name__ == "__main__":
    unittest.main()
