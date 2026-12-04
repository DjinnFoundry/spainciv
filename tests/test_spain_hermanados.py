"""hermanados.json (pipeline/build/spain_hermanados.py, DECISIONS E680, E681, A371): a small source interim on the
real `_world` and `siane` interims (a Spanish pair, partners in and out of the map, one under the Canary box, a
Spanish parish without an INE code, a disputed place), and check() on the built file and on broken copies of it."""

import copy
import json
import unittest

from pipeline import countries
from pipeline.build import spain_hermanados as H
from pipeline.core.lang import Text
from pipeline.core.paths import ROOT
from pipeline.core.store import load_interim

DATA = ROOT / "sites" / "es" / "data"
INTERIM = ROOT / "data" / "interim" / "es"
HAVE_INTERIMS = all((INTERIM / f"{n}.json").exists() for n in ("_world", "siane")) and (DATA / "world.json").exists()
BUILT = (DATA / f"{H.FILE}.json").exists()


def link(ine, partner, start=None, local_name=None):
    return {"ine": ine, "partner": partner, "start": start, "local": None, "local_name": local_name, "from": ["out"]}


def place(es, coord, countries_=(), ine=None, en=None):
    return {"es": es, "en": en or es, "coord": coord, "ine": ine, "countries": list(countries_)}


@unittest.skipUnless(HAVE_INTERIMS, "the _world and siane interims and world.json are not built")
class DocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        world = json.loads((DATA / "world.json").read_text())
        with countries.using("es"):
            wi = load_interim("_world")
            proj = countries.active().world_projection(wi)
            # A point in the sea that the projection puts under the Canary box (and outside the Canaries' window).
            x0, y0, x1, y1 = proj.base.insets[0].box
            under = proj.base.base.inverse((x0 + x1) / 2, (y0 + y1) / 2)
            src = {
                "vintage": "Wikidata, 2026-12-04",
                "links": [
                    link("28079", "Q9001", 1990), link("08019", "Q9002", 1985),  # Madrid and Barcelona, from both sides
                    link("28079", "Q9003"), link("28079", "Q9004", 2001), link("28079", "Q9005"),
                    link("35016", "Q9006"), link("35016", "Q9007"), link("35016", "Q9008"),
                    link("32007", "Q9009"),  # Baños de Molgas, twinned with a parish of its own: left out
                    link("20030", "Q9009", local_name="Elgeta"),
                ],
                "places": {
                    "Q9001": place("Barcelona", (2.17, 41.38), ["Q29"], ine="08019"),
                    "Q9002": place("Madrid", (-3.7, 40.42), ["Q29"], ine="28079"),
                    "Q9003": place("Lisboa", (-9.14, 38.72), ["Q45"], en="Lisbon"),
                    "Q9004": place("Burdeos", (-0.58, 44.84), ["Q142"], en="Bordeaux"),
                    "Q9005": place("Mar", under, ["Q142"]),
                    "Q9006": place("Caracas", (-66.9, 10.5), ["Q717"]),
                    "Q9007": place("Rabat", (-6.84, 34.02), ["Q1028"]),
                    "Q9008": place("El Aaiún", (-13.2, 27.15), ["Q1028", "Q6250"], en="Laayoune"),
                    "Q9009": place("Vilariño", (-7.63751, 42.19941), ["Q29"]),
                },
                "countries": {"Q45": {"es": "Portugal", "en": "Portugal"}, "Q142": {"es": "Francia", "en": "France"},
                              "Q717": {"es": "Venezuela", "en": "Venezuela"}, "Q1028": {"es": "Marruecos", "en": "Morocco"},
                              "Q6250": {"es": "Sahara Occidental", "en": "Western Sahara"}},
                "counts": {},
            }
            cls.doc, cls.skipped = H.doc(src, wi, load_interim("siane"), (world["width"], world["height"]))
        cls.counties = world["counties"]
        cls.rows = {cls.counties[r[0]]["geoid"]: r for r in cls.doc["towns"]["rows"]}
        cls.names = [p["name"]["es"] if isinstance(p["name"], Text) else p["name"] for p in cls.doc["places"]]

    def partners(self, geoid):
        out = []
        for p, start, local in self.rows[geoid][4]:
            q = self.doc["places"][p]
            out.append((self.counties[q["county"]]["geoid"] if q["county"] >= 0 else self.names[p], start, local))
        return out

    def test_a_spanish_pair_counts_once_and_is_listed_under_both(self):
        self.assertIn(("08019", 1985, None), self.partners("28079"))  # the earliest start of either side
        self.assertIn(("28079", 1985, None), self.partners("08019"))
        self.assertEqual(self.doc["spain"]["between_spanish"], 2)  # Madrid-Barcelona and Elgeta-Baños de Molgas

    def test_a_parish_in_spain_goes_to_the_municipality_that_holds_it(self):
        self.assertEqual(self.partners("20030"), [("32007", None, "Elgeta")])
        vil = next(p for p in self.doc["places"] if p["county"] >= 0 and p["name"] == "Vilariño")
        self.assertEqual(self.counties[vil["county"]]["geoid"], "32007")
        self.assertEqual(self.skipped["itself"], 1)  # Baños de Molgas with its own parish

    def test_countries_ranked_with_the_disputed_place_under_both_together(self):
        got = [(c["name"]["es"] if isinstance(c["name"], Text) else c["name"], c["twinnings"]) for c in self.doc["countries"]]
        self.assertEqual(got[0], ("Francia", 2))
        self.assertIn(("Marruecos / Sahara Occidental", 1), got)
        self.assertIn(("Marruecos", 1), got)
        self.assertEqual(self.doc["spain"]["twinnings"], sum(c["twinnings"] for c in self.doc["countries"]) + 2)

    def test_in_frame(self):
        frame = {n: p["in_frame"] for n, p in zip(self.names, self.doc["places"]) if p["county"] < 0}
        self.assertEqual(frame, {"Lisboa": True, "Burdeos": False, "Mar": False, "Caracas": False, "Rabat": True,
                                 "El Aaiún": False})

    def test_true_xy_only_for_the_canaries(self):
        palmas, madrid = self.rows["35016"], self.rows["28079"]
        self.assertIsNotNone(palmas[3])
        self.assertGreater(abs(palmas[3][1] - palmas[2][1]), 100)  # the inset moves the islands hundreds of km
        self.assertIsNone(madrid[3])

    def test_the_toy_doc_passes_its_check_but_for_the_anchors(self):
        world = json.loads((DATA / "world.json").read_text())
        got = H.check_doc(self.doc, world)
        self.assertEqual(got[0][0], "FAIL")
        self.assertIn("Madrid has 4 twinnings", got[0][1])
        self.assertNotIn("listed back", got[0][1])
        self.assertNotIn("off the map", got[0][1])


@unittest.skipUnless(BUILT and (DATA / "world.json").exists(), "sites/es/data/hermanados.json is not built")
class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / f"{H.FILE}.json").read_text())
        cls.world = json.loads((DATA / "world.json").read_text())

    def check(self, d):
        return H.check_doc(d, self.world)

    def test_the_built_file_passes(self):
        got = self.check(self.doc)
        self.assertEqual([level for level, _ in got], ["NOTE", "PASS"], got)

    def test_a_pair_listed_one_way_fails(self):
        d = copy.deepcopy(self.doc)
        row = next(r for r in d["towns"]["rows"] if any(d["places"][p]["county"] >= 0 for p, _, _ in r[4]))
        row[4] = [x for x in row[4] if d["places"][x[0]]["county"] < 0] or row[4][:0]
        got = self.check(d)
        self.assertEqual(got[0][0], "FAIL")
        self.assertIn("is not listed back", got[0][1])

    def test_wrong_totals_fail(self):
        d = copy.deepcopy(self.doc)
        d["spain"]["twinnings"] += 1
        d["countries"][0]["twinnings"] += 1
        got = self.check(d)[0][1]
        self.assertIn("spain.twinnings", got)
        self.assertIn("the countries add up to", got)

    def test_a_spanish_point_off_the_map_and_a_nameless_place_fail(self):
        d = copy.deepcopy(self.doc)
        spanish = next(p for p in d["places"] if p["county"] >= 0)
        spanish["xy"] = [-5, -5]
        next(p for p in d["places"] if p["county"] < 0)["name"] = ""
        got = self.check(d)[0][1]
        self.assertIn("a Spanish point off the map", got)
        self.assertIn("no name", got)

    def test_true_xy_off_the_canaries_fails(self):
        d = copy.deepcopy(self.doc)
        row = next(r for r in d["towns"]["rows"] if r[3] is None)
        row[3] = row[2]
        self.assertIn("true_xy only for the Canaries", self.check(d)[0][1])


if __name__ == "__main__":
    unittest.main()
