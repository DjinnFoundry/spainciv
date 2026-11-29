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


def hospital(name="Hospital Santa Bárbara", address="Paseo Santa Bárbara S/N -", muni="42173", dep=2, agreement=None):
    return {"code": "1", "name": name, "address": address, "municipality": muni, "municipality_name": "Soria",
            "class": "C11", "dependency": dep, "agreement": agreement}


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


class TextTest(unittest.TestCase):
    def test_normalise_address(self):
        self.assertEqual(hp.normalise_address("Calle Santa Soria 22 -"), "Calle Santa Soria 22")
        self.assertEqual(hp.normalise_address("CALLE SANTOS MÁRTIRES, Nº 22"), "CALLE SANTOS MÁRTIRES, 22")
        self.assertEqual(hp.normalise_address("CALLE MIRAS, S/N"), "CALLE MIRAS")
        self.assertEqual(hp.normalise_address('CALLE DE FRANCESC PLA "EL VIGATÀ", 1'), "CALLE DE FRANCESC PLA EL VIGATÀ, 1")
        self.assertEqual(hp.query("Avenida Marie Curie S/N", "Coslada"), "Avenida Marie Curie, Coslada")
        self.assertEqual(hp.query("", "Coslada"), "Coslada")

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
        placed, pending = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"]), ([-2.47, 41.72], "osm"))
        self.assertEqual(pending, set())

    def test_osm_in_a_municipality_the_name_names(self):
        # "Hospital Palma del Rio" is coded in Córdoba by the CNH: it moves to the municipality its name names
        osm = [{"id": "way/3", "names": ["Hospital de Otro"], "lonlat": [-2.36, 41.72]}]
        placed, pending = hp.place_hospitals([hospital(name="Hospital Comarcal de Otro")], osm, {}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], placed[0]["municipality"],
                          placed[0]["cnh_municipality"], pending), ([-2.36, 41.72], "osm_named", "42001", "42173", set()))

    def test_osm_elsewhere_not_named_is_not_taken(self):
        osm = [{"id": "way/2", "names": ["Hospital Santa Bárbara"], "lonlat": [-2.36, 41.72]}]  # in Otro
        placed, pending = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual((placed[0]["placed"], placed[0]["municipality"]), ("capital", "42173"))
        self.assertNotIn("cnh_municipality", placed[0])
        self.assertEqual(pending, {hp.key("find", self.q)})

    def test_osm_name_too_different_goes_to_the_geocoder(self):
        osm = [{"id": "way/1", "names": ["Clínica del Carmen"], "lonlat": [-2.47, 41.72]}]
        placed, pending = hp.place_hospitals([hospital()], osm, {}, MUNIS)
        self.assertEqual(placed[0]["placed"], "capital")
        self.assertEqual(pending, {hp.key("find", self.q)})

    def test_address_answer_in_the_municipality(self):
        geo = {hp.key("find", self.q): answer()}
        placed, pending = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.46, 41.76], "address", set()))

    def test_answer_outside_its_own_outline_is_rejected(self):
        # the geocoder labels a street 15 km away with the code it was asked for (Plaza de Fortuny, Viso del Marqués)
        geo = {hp.key("find", self.q): answer(lon=-2.2, lat=41.75), hp.key("candidates", self.q): []}
        placed, pending = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["placed"], pending), ("capital", set()))

    def test_answer_in_another_municipality_is_rejected(self):
        geo = {hp.key("find", self.q): answer(muni="31157"), hp.key("candidates", self.q): [answer(muni="31157")]}
        placed, pending = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.45, 41.75], "capital", set()))

    def test_candidate_without_a_point_is_looked_up_by_id(self):
        geo = {hp.key("find", self.q): None,
               hp.key("candidates", self.q): [answer(muni="31157"), answer(lat=0.0, lon=0.0, kind="callejero", cid="77")]}
        placed, pending = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual(pending, {hp.key("find_id", "77|callejero")})
        geo[hp.key("find_id", "77|callejero")] = answer(kind="callejero", lon=-2.44, lat=41.71)
        placed, pending = hp.place_hospitals([hospital()], [], geo, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"], pending), ([-2.44, 41.71], "street", set()))

    def test_points_skip_osm(self):
        p = {"kind": "PAC", "centre": "CS", "address": "Calle Mayor 1", "municipality": "42001", "all_day": False}
        q = hp.query("Calle Mayor 1", "Otro")
        placed, pending = hp.place_points([p], {hp.key("find", q): answer(muni="42001", lon=-2.31)}, MUNIS)
        self.assertEqual((placed[0]["lonlat"], placed[0]["placed"]), ([-2.31, 41.76], "address"))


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

    def test_sites_merge_destinations_in_one_building(self):
        at, idx = hp.sites([{"lonlat": [1, 2]}, {"lonlat": [3, 4]}, {"lonlat": [1, 2]}])
        self.assertEqual((at, idx), ([(1, 2), (3, 4)], [[0, 2], [1]]))


if __name__ == "__main__":
    unittest.main()
