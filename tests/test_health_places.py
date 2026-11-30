"""Placing hospitals and urgent care points and choosing what to route (pipeline/sources/es/health_places.py): the
public network, address and name normalisation, the order of placing methods and the candidate batches."""

import unittest

from pipeline.sources.es import health_places as hp


def square(x0, y0, size=0.1):
    return [[[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]]


# Two municipalities side by side, 0.1° wide, capitals at their centres.
MUNIS = hp.Municipalities([
    {"geoid": "42173", "name": "Soria", "centre": [-2.45, 41.75], "rings": square(-2.5, 41.7)},
    {"geoid": "42001", "name": "Otro", "centre": [-2.35, 41.75], "rings": square(-2.4, 41.7)},
])


def hospital(name="Hospital Santa Bárbara", address="Paseo Santa Bárbara S/N -", muni="42173", dep=2, agreement=None,
             code="1", muni_name="Soria", complex_=None):
    return {"code": code, "name": name, "address": address, "municipality": muni, "municipality_name": muni_name,
            "class": "C11", "dependency": dep, "agreement": agreement, "complex": complex_}


def osm(oid, name, lon, lat, *more):
    return {"id": oid, "names": [name, *more], "lonlat": [lon, lat]}


# Real cases (CNH 2025, OSM of 28-11-2026), each municipality a 0.1° square: the town's name is all a public hospital
# shares with a private one, an insurer's or another hospital of the town.
REAL = hp.Municipalities([
    {"geoid": "27028", "name": "Lugo", "centre": [-7.55, 43.05], "rings": square(-7.6, 43.0)},
    {"geoid": "36057", "name": "Vigo", "centre": [-8.75, 42.25], "rings": square(-8.8, 42.2)},
    {"geoid": "08019", "name": "Barcelona", "centre": [2.15, 41.35], "rings": square(2.1, 41.3)},
    {"geoid": "12040", "name": "Castelló de la Plana/Castellón de la Plana", "centre": [-0.05, 39.95],
     "rings": square(-0.1, 39.9)},
    {"geoid": "43163", "name": "El Vendrell", "centre": [1.55, 41.25], "rings": square(1.5, 41.2)},
    {"geoid": "43143", "name": "Santa Oliva", "centre": [1.65, 41.25], "rings": square(1.6, 41.2)},
    {"geoid": "31201", "name": "Pamplona/Iruña", "centre": [-1.65, 42.85], "rings": square(-1.7, 42.8)},
])


class PublicNetworkTest(unittest.TestCase):
    def test_truth_table(self):
        self.assertTrue(hp.public_network({"dependency": 2, "agreement": "Sin concierto"}))
        self.assertTrue(hp.public_network({"dependency": 20, "agreement": "Red de utilización pública (RUP)"}))
        self.assertTrue(hp.public_network({"dependency": 20, "agreement": "Concierto sustitutorio"}))
        self.assertFalse(hp.public_network({"dependency": 20, "agreement": "Concierto parcial"}))
        self.assertFalse(hp.public_network({"dependency": 21, "agreement": "Sin concierto"}))
        self.assertFalse(hp.public_network({"dependency": 22, "agreement": None}))

    def test_only_general_hospitals(self):
        h = [hospital(), {**hospital(), "class": "C14"}, hospital(dep=20, agreement="Concierto parcial")]
        self.assertEqual(len(hp.public_hospitals(h)), 1)

    def test_saturday_points_left_out(self):
        self.assertEqual([p["kind"] for p in hp.urgent_points([{"kind": "PAC"}, {"kind": "GS"}, {"kind": "SUAP"}])],
                         ["PAC", "SUAP"])


class PublicListTest(unittest.TestCase):
    def test_prison_hospital_out_and_cited_exception_in(self):
        h = [hospital(name="Hospital General Penitenciari", dep=8, agreement="Sin concierto", code="081728"),
             hospital(name="Espitau Val D'Aran", dep=20, agreement="Sin concierto", code="250156"),
             hospital(name="Clínica Privada", dep=20, agreement="Sin concierto", code="999")]
        self.assertEqual([x["code"] for x in hp.public_hospitals(h)], ["250156"])
        self.assertEqual([x["code"] for x in hp.left_out(h)], ["081728", "999"])
        self.assertIn("SLT/27/2015", hp.PUBLIC_EXCEPTIONS["250156"])


class TextTest(unittest.TestCase):
    def test_normalise_address(self):
        self.assertEqual(hp.normalise_address("Calle Santa Soria 22 -"), "Calle Santa Soria 22")
        self.assertEqual(hp.normalise_address("CALLE SANTOS MÁRTIRES, Nº 22"), "CALLE SANTOS MÁRTIRES, 22")
        self.assertEqual(hp.normalise_address("CALLE MIRAS, S/N"), "CALLE MIRAS")
        self.assertEqual(hp.normalise_address('CALLE DE FRANCESC PLA "EL VIGATÀ", 1'), "CALLE DE FRANCESC PLA EL VIGATÀ, 1")
        self.assertEqual(hp.query("Avenida Marie Curie S/N", "Coslada"), "Avenida Marie Curie, Coslada")
        self.assertEqual(hp.query("", "Coslada"), "Coslada")

    def test_invisible_characters_and_a_number_written_twice(self):
        # Sabadell's Parc Taulí (861 beds) carries a soft hyphen; the Hospital General de la Defensa its number twice
        self.assertEqual(hp.normalise_address("Calle Parc Taulí\u00ad 1"), "Calle Parc Taulí 1")
        self.assertEqual(hp.normalise_address("Calle Vía Ibérica 1-15 1-15"), "Calle Vía Ibérica 1-15")
        self.assertEqual(hp.normalise_address("Calle 2 de Mayo 2"), "Calle 2 de Mayo 2")

    def test_place_names(self):
        self.assertEqual(hp.place_names("TOVA (LA)"), ["LA TOVA"])
        self.assertEqual(hp.place_names("PROBA DE NAVIA (A) (SANTA MARÍA MADANELA)"), ["A PROBA DE NAVIA"])
        self.assertEqual(hp.place_names("VEGAS (LAS)/VEGUES (LES)"), ["LAS VEGAS", "LES VEGUES"])
        self.assertEqual(hp.place_names("MORRO JABLE"), ["MORRO JABLE"])

    def test_same_place(self):
        self.assertTrue(hp.same_place("LA OLIVA", "La Oliva"))
        self.assertTrue(hp.same_place("CASTELLON DE LA PLANA", "Castelló de la Plana/Castellón de la Plana"))
        self.assertTrue(hp.same_place("", "Pájara"))
        self.assertFalse(hp.same_place("MORRO JABLE", "Pájara"))
        # real CatDUE localities of a capital: a parish in brackets, a longer name, two languages
        self.assertTrue(hp.same_place("MELIDE (SAN PEDRO)", "Melide"))
        self.assertTrue(hp.same_place("VILLA DE MOYA", "Moya"))
        self.assertTrue(hp.same_place("BOAL/BUAL", "Boal"))
        self.assertFalse(hp.same_place("TORRE DE LA HIGUERA O MATALASCAÑAS", "Almonte"))
        self.assertFalse(hp.same_place("JUBIA (NUESTRA SEÑORA DE LOS DESAMPARADOS)", "Narón"))

    def test_name_tokens_and_jaccard(self):
        self.assertEqual(hp.name_tokens("Hospital Universitario Santa Bárbara"), {"santa", "barbara"})
        a, b = hp.name_tokens("Hospital Santa Bárbara"), hp.name_tokens("Complejo Hospitalario Santa Barbara de Soria")
        self.assertAlmostEqual(hp.jaccard(a, b), 2 / 3)
        self.assertEqual(hp.jaccard(set(), set()), 0.0)


def answer(muni="42173", lon=-2.46, lat=41.76, kind="portal", cid="x"):
    return {"type": kind, "muniCode": muni, "lat": lat, "lng": lon, "id": cid}


class RouteValueTest(unittest.TestCase):
    def test_short_routes_and_no_route_read_as_none(self):
        k = hp.pair((0.0, 40.0), (0.0, 40.1))  # 11.1 km in a straight line
        self.assertEqual(hp.route_value(k, 14000, 900), (14000, 900))
        self.assertEqual(hp.route_value(k, 10500, 700), (10500, 700))  # within the snapping slack
        self.assertIsNone(hp.route_value(k, 9000, 600))  # stopped short
        self.assertIsNone(hp.route_value(k, None, None))


class PlacingTest(unittest.TestCase):
    q = hp.query("Paseo Santa Bárbara S/N -", "Soria")

    def test_osm_name_in_the_same_municipality_wins(self):
        osm = [{"id": "way/1", "names": ["Hospital Santa Bárbara"], "lonlat": [-2.47, 41.72]},
               {"id": "way/2", "names": ["Hospital Santa Bárbara"], "lonlat": [-2.36, 41.72]}]  # in the other one
        placed, pending, _ = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"]), ([-2.47, 41.72], "osm"))
        self.assertEqual(pending, set())

    def test_osm_in_a_municipality_the_name_names(self):
        # "Hospital Palma del Rio" is coded in Córdoba by the CNH: it moves to the municipality its name names, its only
        # OSM hospital, whose name is the town's too
        osm = [{"id": "way/3", "names": ["Hospital de Otro"], "lonlat": [-2.36, 41.72]}]
        placed, pending, _ = hp.place_hospitals([hospital(name="Hospital de Otro")], osm, {}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], placed[0]["municipality"],
                          placed[0]["cnh_municipality"], pending), ([-2.36, 41.72], "osm_named", "42001", "42173", set()))

    def test_osm_elsewhere_not_named_is_not_taken(self):
        osm = [{"id": "way/2", "names": ["Hospital Santa Bárbara"], "lonlat": [-2.36, 41.72]}]  # in Otro
        placed, pending, _ = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual((placed[0]["placed"], placed[0]["municipality"]), ("capital", "42173"))
        self.assertNotIn("cnh_municipality", placed[0])
        self.assertEqual(pending, {hp.key("find", self.q)})

    def test_osm_name_too_different_goes_to_the_geocoder(self):
        osm = [{"id": "way/1", "names": ["Clínica del Carmen"], "lonlat": [-2.47, 41.72]}]
        placed, pending, _ = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual(placed[0]["placed"], "capital")
        self.assertEqual(pending, {hp.key("find", self.q)})

    def test_address_answer_in_the_municipality(self):
        geo = {hp.key("find", self.q): answer()}
        placed, pending, _ = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.46, 41.76], "address", set()))

    def test_answer_outside_its_own_outline_is_rejected(self):
        # the geocoder labels a street 15 km away with the code it was asked for (Plaza de Fortuny, Viso del Marqués)
        geo = {hp.key("find", self.q): answer(lon=-2.2, lat=41.75), hp.key("candidates", self.q): []}
        placed, pending, _ = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["placed"], pending), ("capital", set()))

    def test_answer_in_another_municipality_is_rejected(self):
        geo = {hp.key("find", self.q): answer(muni="31157"), hp.key("candidates", self.q): [answer(muni="31157")]}
        placed, pending, _ = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.45, 41.75], "capital", set()))

    def test_candidate_without_a_point_is_looked_up_by_id(self):
        geo = {hp.key("find", self.q): None,
               hp.key("candidates", self.q): [answer(muni="31157"), answer(lat=0.0, lon=0.0, kind="callejero", cid="77")]}
        placed, pending, _ = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual(pending, {hp.key("find_id", "77|callejero")})
        geo[hp.key("find_id", "77|callejero")] = answer(kind="callejero", lon=-2.44, lat=41.71)
        placed, pending, _ = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.44, 41.71], "street", set()))

    def test_points_skip_osm(self):
        p = {"kind": "PAC", "centre": "CS", "address": "Calle Mayor 1", "municipality": "42001", "all_day": False}
        q = hp.query("Calle Mayor 1", "Otro")
        placed, pending, _ = hp.place_points([p], {hp.key("find", q): answer(muni="42001", lon=-2.31)}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"]), ([-2.31, 41.76], "address"))


class OsmTownNameTest(unittest.TestCase):
    """The OSM match leaves the town's name out of both sides (DECISIONS E168)."""

    def placed(self, hospitals, features):
        return {h["code"]: (h["placed"], h["lonlat"]) for h in hp.place_hospitals(hospitals, features, {}, REAL).placed}

    def test_lugo_is_not_the_private_quironsalud(self):
        h = hospital(name="Complexo Hospitalario Universitario de Lugo", muni="27028", muni_name="Lugo")
        got = self.placed([h], [osm("way/1", "Hospital Quirónsalud Lugo", -7.56, 43.01),
                                osm("way/2", "Hospital Universitario Lucus Augusti", -7.53, 43.02)])
        self.assertEqual(got["1"][0], "capital")  # to the geocoder: nothing distinctive is left

    def test_vigo_is_not_the_fremap_insurer(self):
        h = hospital(name="Complexo Hospitalario Universitario de Vigo", muni="36057", muni_name="Vigo")
        self.assertEqual(self.placed([h], [osm("way/3", "Hospital Fremap de Vigo", -8.72, 42.23)])["1"][0], "capital")

    def test_clinic_is_not_the_hospital_de_barcelona(self):
        h = hospital(name="Hospital Clinic de Barcelona", muni="08019", muni_name="Barcelona")
        self.assertEqual(self.placed([h], [osm("way/4", "Hospital de Barcelona", 2.13, 41.39)])["1"][0], "capital")

    def test_castellon_general_and_provincial_do_not_merge(self):
        hs = [hospital(name="Hospital General Universitario de Castellón", muni="12040", code="120017",
                       muni_name="Castelló de la Plana"),
              hospital(name="Consorcio Hospitalario Provincial de Castellón", muni="12040", code="120043",
                       muni_name="Castelló de la Plana")]
        got = self.placed(hs, [osm("way/5", "Hospital Provincial de Castelló", -0.03, 39.99,
                                   "Hospital Provincial de Castellón")])
        self.assertEqual({c: g[0] for c, g in got.items()}, {"120017": "capital", "120043": "capital"})

    def test_policlinica_del_vendrell_is_not_the_hospital_del_vendrell(self):
        h = hospital(name="Policlínica Comarcal del Vendrell.", muni="43143", muni_name="Santa Oliva")
        self.assertEqual(self.placed([h], [osm("way/6", "Hospital del Vendrell", 1.53, 41.22)])["1"][0], "capital")

    def test_a_distinctive_word_still_matches(self):
        h = hospital(name="Hospital Universitario Lucus Augusti", muni="27028", muni_name="Lugo")
        got = self.placed([h], [osm("way/2", "Hospital Universitario Lucus Augusti", -7.53, 43.02)])
        self.assertEqual(got["1"], ("osm", [-7.53, 43.02]))

    def test_a_private_brand_the_catalogue_does_not_name_is_refused(self):
        feature = [osm("way/7", "Hospital Quirónsalud Santa Bárbara", -2.47, 41.72)]
        self.assertEqual(hp.place_hospitals([hospital()], feature, {}, MUNIS).placed[0]["placed"], "capital")
        named = hospital(name="Hospital Quirónsalud Santa Bárbara")  # unless the catalogue's name carries it too
        self.assertEqual(hp.place_hospitals([named], feature, {}, MUNIS).placed[0]["placed"], "osm")

    def test_a_tie_between_two_places_is_refused(self):
        # Hospital Universitario de Navarra and the private Clínica Universidad de Navarra, 1.5 km apart
        h = hospital(name="Hospital Universitario de Navarra", muni="31201", muni_name="Pamplona/Iruña")
        features = [osm("way/8", "Nafarroako Unibertsitate Ospitalea", -1.66, 42.81,
                        "Hospital Universitario de Navarra"),
                    osm("way/9", "Nafarroako Unibertsitate Klinika", -1.66, 42.824, "Clínica de Navarra")]
        self.assertEqual(self.placed([h], features)["1"][0], "capital")
        self.assertEqual(self.placed([h], features[:1])["1"], ("osm", [-1.66, 42.81]))

    def test_one_osm_hospital_goes_to_the_best_claim_only(self):
        a = hospital(name="Hospital Lucus Augusti", muni="27028", code="a", muni_name="Lugo")
        b = hospital(name="Hospital Lucus", muni="27028", code="b", muni_name="Lugo")
        c = hospital(name="Hospital Lucus Augusti Norte", muni="27028", code="c", muni_name="Lugo")
        feature = [osm("way/2", "Hospital Universitario Lucus Augusti", -7.53, 43.02)]
        got = self.placed([a, b], feature)
        self.assertEqual((got["a"][0], got["b"][0]), ("osm", "capital"))
        got = self.placed([a, {**c, "name": "Hospital Lucus Augusti"}], feature)  # equal claims: neither takes it
        self.assertEqual((got["a"][0], got["c"][0]), ("capital", "capital"))


class LocalityTest(unittest.TestCase):
    """A CatDUE point the geocoder cannot place goes to its locality, not to the capital (Morro Jable, in Pájara)."""
    munis = hp.Municipalities([{"geoid": "35015", "name": "Pájara", "centre": [-14.10, 28.35],
                                "rings": square(-14.5, 28.0, 0.5)}])
    point = {"kind": "SUAP", "centre": "CS MORRO JABLE", "address": "CALLE X", "locality": "MORRO JABLE",
             "municipality": "35015", "all_day": True}
    q = hp.query("CALLE X", "Pájara")
    loc = hp.key("candidates", "MORRO JABLE, Pájara")

    def geo(self, **more):
        return {hp.key("find", self.q): None, hp.key("candidates", self.q): [], **more}

    def test_the_locality_is_asked_for_and_placed(self):
        r = hp.place_points([self.point], self.geo(), self.munis)
        self.assertEqual(r.pending, {self.loc})
        cand = {"type": "poblacion", "muniCode": "35015", "lat": 0.0, "lng": 0.0, "id": "500000333",
                "poblacion": "Morro Jable"}
        geo = self.geo(**{self.loc: [cand]})
        self.assertEqual(hp.place_points([self.point], geo, self.munis).pending,
                         {hp.key("find_id", "500000333|poblacion")})
        geo[hp.key("find_id", "500000333|poblacion")] = {**cand, "lat": 28.05623, "lng": -14.36682}
        r = hp.place_points([self.point], geo, self.munis)
        self.assertEqual((r.placed[0]["placed"], r.placed[0]["lonlat"], r.dropped),
                         ("locality", [-14.36682, 28.05623], []))

    def test_a_locality_not_found_is_left_out_never_at_the_capital(self):
        r = hp.place_points([self.point], self.geo(**{self.loc: []}), self.munis)
        self.assertEqual((r.placed, len(r.dropped), r.pending), ([], 1, set()))

    def test_a_point_of_the_capital_stays_at_the_capital(self):
        r = hp.place_points([{**self.point, "locality": "PÁJARA"}], self.geo(), self.munis)
        self.assertEqual((r.placed[0]["placed"], r.pending), ("capital", set()))


class CandidatesTest(unittest.TestCase):
    places = [(0.0, 0.0), (0.3, 0.0), (0.1, 0.0), (0.2, 0.0), (0.4, 0.0)]
    o = (0.0, 0.0)

    def test_nearest_first(self):
        self.assertEqual(hp.candidates((0.05, 0.0), self.places, 3), [0, 2, 3])

    def test_best_of_the_first_batch(self):
        ranked = hp.candidates((0.15, 0.0), self.places, 5)  # 2, 3, 0, 1, 4
        o = (0.15, 0.0)
        routes = {hp.pair(o, self.places[i]): (m, s) for i, m, s in [(2, 9000, 600), (3, 9000, 500), (0, 20000, 900)]}
        best, missing = hp.best_route(o, ranked, self.places, routes, 3)
        self.assertEqual((best, missing), ((500, 9000, 3, 1), []))

    def test_missing_pairs_are_reported(self):
        best, missing = hp.best_route((0.15, 0.0), [2, 3], self.places, {}, 3)
        self.assertIsNone(best)
        self.assertEqual(len(missing), 2)

    def test_next_batch_when_the_first_is_unreachable(self):
        o = (0.15, 0.0)
        ranked = hp.candidates(o, self.places, 5)
        routes = {hp.pair(o, self.places[i]): None for i in ranked[:2]}
        best, missing = hp.best_route(o, ranked, self.places, routes, 2)
        self.assertEqual(missing, [hp.pair(o, self.places[i]) for i in ranked[2:4]])
        routes.update({hp.pair(o, self.places[ranked[2]]): None, hp.pair(o, self.places[ranked[3]]): (40000, 2000)})
        best, missing = hp.best_route(o, ranked, self.places, routes, 2)
        self.assertEqual((best, missing), ((2000, 40000, ranked[3], 3), []))
        routes[hp.pair(o, self.places[ranked[3]])] = None
        routes[hp.pair(o, self.places[ranked[4]])] = None
        self.assertEqual(hp.best_route(o, ranked, self.places, routes, 2), (None, []))

    def test_a_place_at_the_origin_needs_no_route(self):
        best, missing = hp.best_route(self.o, [0, 2], self.places, {hp.pair(self.o, self.places[2]): (100, 10)}, 2)
        self.assertEqual((best, missing), ((0, 0, 0, 0), []))

    def test_no_route_from_the_capital_tries_the_toponym_once(self):
        munis = hp.Municipalities([{"geoid": "10028", "name": "Berrocalejo", "centre": [0.0, 0.0],
                                    "rings": square(-0.05, -0.05)}])
        places = [(0.3, 0.0)]
        o, t = (0.0, 0.0), (0.01, 0.01)
        routes = {hp.pair(o, places[0]): None}
        k = hp.key("candidates", "Berrocalejo, Berrocalejo")
        b = hp.route_from("10028", munis, places, routes, 2, {})
        self.assertEqual((b.route, b.geocode, b.origin), (None, k, "capital"))
        cand = {"type": "poblacion", "muniCode": "10028", "lat": t[1], "lng": t[0], "id": "1",
                "poblacion": "Berrocalejo"}
        b = hp.route_from("10028", munis, places, routes, 2, {k: [cand]})
        self.assertEqual(b.missing, [hp.pair(t, places[0])])
        routes[hp.pair(t, places[0])] = (40000, 2000)
        b = hp.route_from("10028", munis, places, routes, 2, {k: [cand]})
        self.assertEqual((b.route, b.origin, b.start), ((2000, 40000, 0, 0), "toponym", t))
        routes[hp.pair(t, places[0])] = None
        self.assertEqual(hp.route_from("10028", munis, places, routes, 2, {k: [cand]}).route, None)

    def test_sites_merge_destinations_in_one_building(self):
        at, idx = hp.sites([{"lonlat": [1, 2]}, {"lonlat": [3, 4]}, {"lonlat": [1, 2]}])
        self.assertEqual((at, idx), ([(1, 2), (3, 4)], [[0, 2], [1]]))


if __name__ == "__main__":
    unittest.main()
