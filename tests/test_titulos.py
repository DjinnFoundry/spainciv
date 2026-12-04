"""The noble titles builder (pipeline/build/spain_titulos.py): a title's municipality by name, what stays off the map,
the figures, and check() on the built file (and on one with a person injected)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import spain_titulos as T
from pipeline.core.paths import ROOT

DATA = ROOT / "sites" / "es" / "data"
NAMES = {"24010": "La Bañeza", "03065": "Elx/Elche", "01051": "Agurain/Salvatierra", "08165": "La Pobla de Claramunt",
         "12033": "Cabanes", "17030": "Cabanes", "40107": "Labajos", "46109": "Cheste", "50034": "Ariza",
         "28079": "Madrid", "24199": "Valencia de Don Juan", "08138": "Navàs", "14020": "Conquista",
         "06132": "Torrehermosa", "17079": "Girona", "45097": "Mejorada", "01023": "Elvillar/Bilar"}
CELLS = {code: k for k, code in enumerate(sorted(NAMES))}


def carta(fecha, ident, rank, place, kind="sucesion"):
    return {"fecha": fecha, "id": ident, "rank": rank, "place": place, "kind": kind}


def src(cartas, cancellations=()):
    return {"cartas": cartas, "cancellations": list(cancellations),
            "suppressed": [["conde", "Labajos"], ["marques", "Somosierra"]],
            "window": {"from": "1960-09-01", "to": "2026-12-03"},
            "totals": {"orders": len(cartas), "parsed": len(cartas), "overrides": 0},
            "left_out": {"cancel": 1, "correction": 2, "rehabilitation": 3, "solicitud": 4, "dignidad": 5, "other": 6}}


CARTAS = [
    carta("1962-01-16", "BOE-A-1962-1", "marques", "Ariza"),
    carta("1979-03-02", "BOE-A-1979-1", "marques", "Ariza"),
    carta("2019-05-10", "BOE-A-2019-1", "marques", "Ariza", "cesion"),
    carta("1990-01-01", "BOE-A-1990-1", "marques", "la Bañeza"),
    carta("2001-01-01", "BOE-A-2001-1", "duque", "Elche"),
    carta("2002-01-01", "BOE-A-2002-1", "conde", "Salvatierra"),
    carta("2003-01-01", "BOE-A-2003-1", "baron", "Pobla de Claramunt"),
    carta("2004-01-01", "BOE-A-2004-1", "conde", "Cabanes"),
    carta("1975-01-01", "BOE-A-1975-1", "conde", "Labajos"),
    carta("2005-01-01", "BOE-A-2005-1", "marques", "Villaverde de Madrid"),
    carta("2026-01-01", "BOE-A-2026-28", "conde", "las Lagunas"),
    carta("2010-01-01", "BOE-A-2010-1", "conde", "Valencia de Don Juan"),
    carta("1970-01-01", "BOE-A-1970-1", "conde", "Cheste"),
    carta("1970-02-01", "BOE-A-1970-2", "conde", "Cheste"),  # a carta issued again 31 days later: not a gap
    carta("2000-01-01", "BOE-A-2000-1", "conde", "Cheste"),
]


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.match = T.Matcher(NAMES)

    def test_reading_order_bilingual_and_bare(self):
        self.assertEqual(self.match("la Bañeza"), ["24010"])
        self.assertEqual(self.match("Bañeza"), ["24010"])  # without the article
        self.assertEqual(self.match("Elche"), ["03065"])
        self.assertEqual(self.match("Elx"), ["03065"])
        self.assertEqual(self.match("Salvatierra"), ["01051"])
        self.assertEqual(self.match("Pobla de Claramunt"), ["08165"])
        self.assertEqual(self.match("ARIZA"), ["50034"])

    def test_several_or_none(self):
        self.assertEqual(self.match("Cabanes"), ["12033", "17030"])
        self.assertEqual(self.match("Villaverde de Madrid"), [])
        self.assertEqual(self.match("las Lagunas"), [])
        self.assertEqual(self.match("Navàs"), ["08138"])
        self.assertEqual(self.match("NAVAS"), ["08138"])  # the whole name, accents out

    def test_a_place_with_an_article_needs_a_name_with_it(self):
        self.assertEqual(self.match("la Conquista"), [])  # the Marquesado de la Conquista is not Conquista (Córdoba)
        self.assertEqual(self.match("Conquista"), ["14020"])
        self.assertEqual(self.match("las Navas"), [])  # not Navàs
        self.assertEqual(self.match("la Mejorada"), [])
        self.assertEqual(self.match("el Cheste"), [])

    def test_spaces_and_hyphens_do_not_count(self):
        self.assertEqual(self.match("Torre Hermosa"), ["06132"])
        self.assertEqual(self.match("Torre-Hermosa"), ["06132"])
        self.assertEqual(self.match("el Villar"), [])  # the article stays a word: not Elvillar

    def test_former_spanish_forms_do_not_match(self):
        self.assertEqual(self.match("Gerona"), [])  # INE writes Girona only
        self.assertEqual(self.match("Girona"), ["17079"])

    def test_fold_and_dignity(self):
        self.assertEqual(T.fold("L'Alcora"), "l alcora")
        self.assertEqual(T.fold("Bétera-Ñora"), "betera ñora")
        self.assertEqual(T.dignity("conde", "el Real"), {"es": "Condado del Real", "en": "Countship of el Real"})
        self.assertEqual(T.dignity("conde", "el Real", municipal=True)["en"], "Countship of El Real")
        self.assertEqual(T.dignity("marques", "Ariza"), {"es": "Marquesado de Ariza", "en": "Marquessate of Ariza"})
        self.assertEqual(T.slug("Condado de las Lagunas"), "condado-de-las-lagunas")


class TitleKeyTest(unittest.TestCase):
    def test_article_spacing_and_misprints_make_one_title(self):
        key = T.title_key
        self.assertEqual(key("conde", "el Valle"), key("conde", "Valle"))
        self.assertEqual(key("duque", "Castro Terreño"), key("duque", "Castroterreño"))
        self.assertEqual(key("marques", "Campo Florido"), key("marques", "Campoflorido"))
        self.assertEqual(key("baron", "Alcahali y San Juan de Mosquera"), key("baron", "Alcalalí y San Juan de Mosquera"))
        self.assertEqual(key("conde", "Cavanillas de los Torneros de Enriquez"),
                         key("conde", "Canillas de los Torneros de Enríquez"))
        self.assertNotEqual(key("conde", "Valle"), key("marques", "Valle"))  # another rank, another title

    def test_the_distinct_pairs_stay_two(self):
        # Mejorada and la Mejorada interleave (1968, 1993, 2003), each held by its own family: two titles.
        self.assertNotEqual(T.title_key("conde", "Mejorada"), T.title_key("conde", "la Mejorada"))
        self.assertNotEqual(T.title_key("marques", "Arcos"), T.title_key("marques", "los Arcos"))
        self.assertNotEqual(T.title_key("marques", "Torre Blanca"), T.title_key("marques", "Torreblanca"))
        self.assertEqual(T.title_key("marques", "Torre-Blanca"), T.title_key("marques", "Torre Blanca"))

    def test_the_lists_hold_folded_places(self):
        for rank, place in [*T.TYPOS, *T.DISTINCT]:
            self.assertIn(rank, T.RANK_INDEX)
            self.assertEqual(T.fold(place), place)
        for (rank, wrong), right in T.TYPOS.items():
            self.assertEqual(T.fold(right), right)
            self.assertNotIn((rank, right), T.TYPOS)

    def test_the_mejorada_pair_on_the_map(self):
        cartas = [carta("1968-01-01", "BOE-A-1968-1", "conde", "Mejorada"), carta("1993-01-01", "BOE-A-1993-1", "conde",
                  "la Mejorada"), carta("2003-01-01", "BOE-A-2003-9", "conde", "Mejorada"),
                  carta("1998-01-01", "BOE-A-1998-1", "conde", "Valle"), carta("2020-01-01", "BOE-A-2020-1", "conde",
                  "el Valle")]
        body = T.titulos(src(cartas), NAMES, CELLS)
        self.assertEqual([(t["place"], len(t["cartas"])) for t in body["titles"]], [("Mejorada", 2)])
        self.assertEqual(body["totals"]["titles"], 3)  # Mejorada, la Mejorada and one Condado del Valle
        typo = [carta("1969-01-01", "BOE-A-1969-1", "vizconde", "Villarrubio"),
                carta("1981-01-01", "BOE-A-1981-1", "vizconde", "Viliarrubio")]
        body = T.titulos(src(typo), {**NAMES, "16999": "Villarrubio"}, {**CELLS, "16999": 99})
        self.assertEqual([(t["name"]["es"], len(t["cartas"])) for t in body["titles"]], [("Vizcondado de Villarrubio", 2)])


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.body = T.titulos(src(CARTAS), NAMES, CELLS)
        self.by = {t["place"]: t for t in self.body["titles"]}

    def test_who_is_on_the_map_and_on_which_hex(self):
        self.assertEqual(sorted(self.by), ["Ariza", "Cheste", "Elche", "Pobla de Claramunt", "Salvatierra",
                                           "Valencia de Don Juan", "la Bañeza"])
        self.assertEqual((self.by["Cheste"]["muni"], self.by["Cheste"]["cell"]), ("46109", CELLS["46109"]))
        self.assertEqual(self.by["Elche"]["municipality"], "Elx/Elche")
        self.assertEqual(self.by["Ariza"]["cartas"][-1], ["2019-05-10", "BOE-A-2019-1", "cesion"])
        self.assertEqual(self.body["titles"][0]["place"], "Ariza")  # most cartas first

    def test_what_stays_off_and_the_totals(self):
        self.assertEqual(self.body["ambiguous"], [{"name": T.dignity("conde", "Cabanes"), "munis": ["12033", "17030"]}])
        self.assertEqual(self.body["suppressed"], [{"name": T.dignity("conde", "Labajos")}])
        t = self.body["totals"]
        self.assertEqual((t["titles"], t["placed"], t["ambiguous"], t["no_place"], t["suppressed"]), (11, 7, 1, 2, 1))
        self.assertEqual((t["corrections"], t["solicitudes"], t["rehabilitations"], t["cancellations"]), (2, 4, 3, 1))
        self.assertEqual((t["dignities"], t["other"]), (5, 6))
        self.assertEqual(sum(self.body["per_year"].values()), len(CARTAS))
        self.assertEqual(self.body["per_year"]["1970"], 2)
        self.assertEqual(list(self.body["per_year"])[:2], ["1960", "1961"])

    def test_the_interval_median_and_quartiles(self):
        # Ariza: 17.1 and 40.2 years; Cheste: 29.9 (the 31-day gap is left out), then 20.0 with one carta more.
        iv = self.body["interval"]
        self.assertEqual(iv["n"], 3)
        self.assertIsNone(iv["median"])  # fewer than four gaps: no quartiles
        more = CARTAS + [carta("2020-01-01", "BOE-A-2020-1", "conde", "Cheste")]
        iv = T.titulos(src(more), NAMES, CELLS)["interval"]
        self.assertEqual((iv["n"], iv["median"]), (4, 25.0))
        self.assertLess(iv["q1"], iv["median"])
        self.assertLess(iv["median"], iv["q3"])
        self.assertEqual(iv["titles"], 2)

    def test_a_reissue_is_no_gap(self):
        # Ariza's 2019 carta by court ruling, and Cheste's 2000 one eight months after an order cancelled a carta of
        # that title: both gaps out, leaving Ariza's 17.1 years.
        ruled = [c if c["id"] != "BOE-A-2019-1" else {**c, "kind": "sentencia"} for c in CARTAS]
        cancel = [{"fecha": "1999-05-01", "id": "BOE-A-1999-1", "rank": "conde", "place": "Cheste"}]
        iv = T.titulos(src(ruled, cancel), NAMES, CELLS)["interval"]
        self.assertEqual((iv["n"], iv["titles"]), (1, 1))
        late = [{**cancel[0], "fecha": "1998-12-01"}]  # thirteen months before: a gap again
        self.assertEqual(T.titulos(src(ruled, late), NAMES, CELLS)["interval"]["n"], 2)


class CheckTest(unittest.TestCase):
    def run_check(self, mutate=None):
        if not (DATA / T.FILE).exists():
            self.skipTest("titulos.json not built")
        doc = json.loads((DATA / T.FILE).read_text())
        if mutate:
            mutate(doc)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / T.FILE).write_text(json.dumps(doc, ensure_ascii=False))
            (d / "world.json").symlink_to(DATA / "world.json")
            with mock.patch.object(T, "load_interim", side_effect=FileNotFoundError):
                return T.check(d)

    def test_the_built_file_passes(self):
        out = self.run_check()
        self.assertEqual([lvl for lvl, _ in out if lvl == "FAIL"], [], out)

    def test_a_person_in_the_file_fails(self):
        def inject(doc):
            doc["titles"][0]["cartas"][0][2] = "a favor de doña Ana"
        out = self.run_check(inject)
        self.assertIn("FAIL", [lvl for lvl, _ in out])
        out = self.run_check(lambda doc: doc["ambiguous"].append({"name": "doña Ana Pérez", "munis": []}))
        self.assertIn("FAIL", [lvl for lvl, _ in out])

    def test_two_titles_of_one_rank_on_one_municipality_fail(self):
        def twice(doc):
            doc["titles"].append({**doc["titles"][0], "place": doc["titles"][0]["place"] + " Hermosa",
                                  "slug": "otro"})
        out = self.run_check(twice)
        self.assertTrue([m for lvl, m in out if lvl == "FAIL" and "two titles of one rank" in m], out)

    def test_an_article_on_a_municipality_without_it_fails(self):
        def article(doc):
            x = next(x for x in doc["titles"] if x["place"] == "Cheste")
            x["place"] = "la Cheste"
        out = self.run_check(article)
        self.assertTrue([m for lvl, m in out if lvl == "FAIL" and "article" in m], out)

    def test_the_place_of_a_municipality_with_don_passes(self):
        def don(doc):
            doc["titles"][0]["place"] = doc["titles"][0]["municipality"] = "Valencia de Don Juan"
            doc["titles"][0]["name"] = "Condado de Valencia de Don Juan"
        out = self.run_check(don)
        self.assertFalse([m for lvl, m in out if lvl == "FAIL" and "holds" in m], out)


if __name__ == "__main__":
    unittest.main()
