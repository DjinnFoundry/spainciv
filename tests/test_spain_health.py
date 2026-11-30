"""Spain's coverage lenses (pipeline/build/spain_health.py): assembly from placed destinations and cached routes on
three municipalities, and the failures check() catches."""

import copy
import unittest
import unittest.mock

from pipeline.build import spain_health as sh
from pipeline.core.lang import pick_all
from pipeline.sources.es import health_places as hp


def square(x0, y0, size=0.1):
    return [[[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]]


# A and B side by side; C an island far away, with no road to anything.
MUNIS = hp.Municipalities([
    {"geoid": "42001", "name": "Aldea", "centre": [-2.45, 41.75], "rings": square(-2.5, 41.7)},
    {"geoid": "42002", "name": "Bosque", "centre": [-2.35, 41.75], "rings": square(-2.4, 41.7)},
    {"geoid": "07001", "name": "Cala", "centre": [1.45, 38.75], "rings": square(1.4, 38.7)},
])
GEOIDS = ["42001", "42002", "07001"]
POPS = {"42001": 100, "42002": 300, "07001": 50}
WEIGHTS = [[(0, 100.0), (1, 300.0)], [(2, 50.0)], []]
H1 = (-2.46, 41.76)
P1 = (-2.34, 41.74)
HOSPITALS = [{"code": "1", "name": "Hospital Santa Bárbara", "municipality": "42001", "municipality_name": "Aldea",
              "class": "C11", "lonlat": list(H1), "placed": "osm"}]
POINTS = [{"kind": "PAC", "centre": "CENTRO SALUD BOSQUE", "service": "PAC", "municipality": "42002",
           "locality": "BOSQUE", "all_day": True, "lonlat": list(P1), "placed": "address"}]
A, B, C = (MUNIS.centre[g] for g in GEOIDS)
ROUTES = {
    hp.pair(A, H1): (3000, 300), hp.pair(B, H1): (30000, 2400), hp.pair(C, H1): None,
    hp.pair(A, P1): (12000, 1200), hp.pair(B, P1): (2000, 180), hp.pair(C, P1): None,
}


# Cala has no road: its toponym is asked for, and the geocoder has none (nor for the others, when a test cuts a road)
GEOCODED = {hp.key("candidates", f"{n}, {n}"): [] for n in ("Aldea", "Bosque", "Cala")}
# OSRM over OpenStreetMap for two of the routes (osrm_contraste): 300 s against 200, and 2400 against 2000
COMPARED = [{"o": list(A), "d": list(H1), "cc": [3000, 300], "m": 2900, "s": 200},
            {"o": list(B), "d": list(H1), "cc": [30000, 2400], "m": 31000, "s": 2000}]


def dest(routes=ROUTES, **more):
    return sh.Destinations(HOSPITALS, POINTS, routes, GEOCODED, **{"via_complex": 7, "compared": COMPARED, **more})


def build(**more):
    return sh.assemble(GEOIDS, WEIGHTS, MUNIS, POPS, 2025, dest(**more))


class AssembleTest(unittest.TestCase):
    def setUp(self):
        self.hospital, self.urgent = (pick_all(l, "es") for l in build())

    def test_shape(self):
        for lens in (self.hospital, self.urgent):
            self.assertEqual((lens["format"], lens["scale"], lens["higher_is"], lens["group"]),
                             ("duration", "linear", "bad", "life"))
            self.assertTrue(lens["touch_details"])
            self.assertEqual(lens["ramp"], sh.RAMP)
            self.assertEqual(len(lens["values"]), len(WEIGHTS))
        self.assertEqual((self.hospital["id"], self.urgent["id"]), ("hospital", "urgent_care"))

    def test_weighted_hex_means_in_whole_minutes(self):
        self.assertEqual(self.hospital["values"], [31, None, None])  # (5 × 100 + 40 × 300) ÷ 400 = 31.25
        self.assertEqual(self.urgent["values"], [4, None, None])  # (5 × 100 + 3 × 300) ÷ 400 = 3.5

    def test_label_is_the_destination_most_residents_have_nearest(self):
        h, u = self.hospital, self.urgent
        self.assertEqual(h["names"][h["labels"][0][0]], "Hospital Santa Bárbara · Aldea")
        self.assertEqual(u["names"][u["labels"][0][0]], "PAC Centro Salud Bosque · Bosque · 24 h")
        self.assertEqual(h["labels"][1:], [None, None])

    def test_catalogue_names_get_their_commas_right(self):
        self.assertEqual(sh.tidy("Hospital Santa Barbara ,Complejo Asistencial de Soria"),
                         "Hospital Santa Barbara, Complejo Asistencial de Soria")
        self.assertEqual(sh.tidy("CENTRO SALUD  BOSQUE"), "Centro Salud Bosque")
        self.assertEqual(sh.tidy("Hospital de León. Complejo Asistencial Universitario de León."),
                         "Hospital de León, Complejo Asistencial Universitario de León")
        self.assertEqual(sh.tidy("Fundacio Sant Hospital."), "Fundacio Sant Hospital")
        self.assertEqual(sh.tidy("HOSPITAL NTRA. SRA. DEL PRADO"), "Hospital Ntra. Sra. del Prado")

    def test_urgent_never_above_hospital(self):
        for a, b in zip(self.hospital["values"], self.urgent["values"]):
            if a is not None and b is not None:
                self.assertLessEqual(b, a)

    def test_shares_count_municipalities_and_people(self):
        self.assertEqual(self.hospital["thresholds"],
                         {"minutes": [30, 60], "share": [0.75, 0.0], "people": [300, 0], "residents": 400})
        self.assertEqual(self.urgent["thresholds"]["people"], [0, 0])
        self.assertIn("Desde la capital de cada municipio, en coche y sin tráfico: el 75,0 % de los residentes "
                      "(Padrón 2025, 300 personas)", self.hospital["note"])
        self.assertIn("vive a más de 30\u00a0min", self.hospital["note"])  # a cut never wraps apart
        self.assertIn("a más de 1\u00a0h.", self.hospital["note"])
        # median of 36 km/h (A, 3 km in 5 min) and 45 km/h (B, 30 km in 40 min), kept in the stats
        self.assertEqual(self.hospital["stats"]["median_kmh"], 40.5)
        # urgent care: A goes to the hospital (5 min < 20), B to its point (2 km in 3 min, 40 km/h)
        self.assertEqual(self.urgent["stats"]["median_kmh"], 38.0)

    def test_the_note_says_how_the_times_compare_with_osrm(self):
        # ratios 300 ÷ 200 = 1.5 and 2400 ÷ 2000 = 1.2: median 1.35, none above 1.5; A's route is not an example
        self.assertIn("En 2 rutas de muestra, la mediana de esos tiempos es 1,35 veces la de OSRM sobre "
                      "OpenStreetMap, pero 0 pasan de 1,5 veces.", self.hospital["note"])
        self.assertIn("rutas de muestra", self.urgent["note"])
        self.assertNotIn("rutas de muestra", pick_all(build(compared=[])[0], "es")["note"])

    def test_the_example_route_is_named(self):
        ex = [{"o": list(MUNIS.centre["42001"]), "d": list(H1), "cc": [3000, 300], "m": 2900, "s": 200,
               "example": True}, COMPARED[1]]
        with unittest.mock.patch.object(sh, "EXAMPLE_CODE", "42001"), \
                unittest.mock.patch.object(sh, "EXAMPLE_ORIGIN", "Aldea"):
            got = pick_all(build(compared=ex)[0], "es")["note"]
        self.assertIn("En 1 rutas de muestra, la mediana de esos tiempos es 1,20 veces", got)
        self.assertIn("como la de Aldea: 5 min hasta Hospital Santa Bárbara, 3 con OSRM", got)

    def test_fixed_round_domains(self):
        self.assertEqual((self.hospital["domain"], self.urgent["domain"]), ([0, 120], [0, 20]))

    def test_the_descriptions_say_what_the_name_is_and_what_is_assumed(self):
        self.assertIn("la mayoría de los vecinos del hexágono", self.hospital["description"])
        self.assertIn("No cuentan los hospitales penitenciarios.", self.hospital["description"])
        aran = [{**HOSPITALS[0], "code": "250156", "name": "Espitau Val D'Aran"}]
        got = pick_all(sh.assemble(GEOIDS, WEIGHTS, MUNIS, POPS, 2025, sh.Destinations(aran, POINTS, ROUTES,
                                                                                         GEOCODED))[0], "es")
        self.assertIn("Espitau Val d'Aran cuenta aunque el catálogo lo da como privado sin concierto",
                      got["description"])
        self.assertIn("en la de OpenStreetMap de ese municipio", self.hospital["description"])
        self.assertIn("se cuenta que todos los generales públicos lo tienen", self.urgent["description"])

    def test_the_urgent_note_counts_the_kinds_of_point(self):
        points = [{**POINTS[0], "nursing": True, "on_call": False}]
        u = pick_all(sh.assemble(GEOIDS, WEIGHTS, MUNIS, POPS, 2025, sh.Destinations(
            HOSPITALS, points, ROUTES, GEOCODED, dropped=[{"centre": "X", "locality": "Y"}]))[1], "es")
        self.assertIn("1 de 1 abren las 24 horas", u["note"])
        self.assertIn("1 dan solo cuidados de enfermería y 0 tienen el médico localizado", u["note"])
        self.assertIn("1 puntos de un núcleo que el geocodificador no encuentra no cuentan", u["note"])

    def test_stats(self):
        s = self.hospital["stats"]
        self.assertEqual((s["placed"], s["no_route"], s["via_complex"], s["origins"]), ({"osm": 1}, ["Cala"], 7, 3))

    def test_missing_route_fails_loudly(self):
        routes = dict(ROUTES)
        del routes[hp.pair(B, P1)]
        with self.assertRaisesRegex(sh.MissingRoutes, "refetch cartociudad_salud"):
            build(routes=routes)
        with self.assertRaisesRegex(sh.MissingRoutes, "toponyms"):  # Cala's toponym not asked for yet
            sh.assemble(GEOIDS, WEIGHTS, MUNIS, POPS, 2025, sh.Destinations(HOSPITALS, POINTS, ROUTES, {}))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.by_id = {l["id"]: pick_all(l, "es") for l in build()}

    def levels(self, by_id):
        return [lv for lv, _ in sh.check_lenses(by_id)]

    def test_clean(self):
        self.assertNotIn("FAIL", self.levels(self.by_id))

    def test_missing_lens(self):
        self.assertEqual(self.levels({"hospital": self.by_id["hospital"]}), ["FAIL"])

    def test_value_out_of_range(self):
        by_id = copy.deepcopy(self.by_id)
        by_id["hospital"]["values"][1] = 301
        self.assertIn("FAIL", self.levels(by_id))

    def test_urgent_above_hospital(self):
        by_id = copy.deepcopy(self.by_id)
        by_id["urgent_care"]["values"][0] = 40
        self.assertIn("FAIL", self.levels(by_id))

    def test_label_outside_names(self):
        by_id = copy.deepcopy(self.by_id)
        by_id["hospital"]["labels"][0] = [5]
        self.assertIn("FAIL", self.levels(by_id))

    def test_share_must_match_people(self):
        by_id = copy.deepcopy(self.by_id)
        by_id["hospital"]["thresholds"]["share"] = [0.5, 0.0]
        self.assertIn("FAIL", self.levels(by_id))

    def test_routes(self):
        ok = [[-2.45, 41.75, -2.46, 41.76, 3000, 300]]
        rows = ok + [[0, 0, 1, 1, None, None]]
        self.assertEqual(sh.check_routes(rows, sh.routes_index(rows)), [])
        too_fast = [[-2.45, 41.75, -1.45, 41.75, 90000, 1800]]  # 83 km in 30 min: 166 km/h
        self.assertEqual([lv for lv, _ in sh.check_routes(too_fast, sh.routes_index(too_fast))], ["FAIL"])

    def test_a_route_shorter_than_the_line_stopped_short(self):
        too_short = [[-2.45, 41.75, -1.45, 41.75, 50000, 5000]]  # 50 km of road for 83 km in a line
        routes = sh.routes_index(too_short)
        self.assertIsNone(routes[hp.pair((-2.45, 41.75), (-1.45, 41.75))])  # read as not found…
        self.assertEqual([lv for lv, _ in sh.check_routes(too_short, routes)], ["NOTE"])  # …and only noted
        read_as_found = {hp.pair((-2.45, 41.75), (-1.45, 41.75)): (50000, 5000)}
        self.assertIn("FAIL", [lv for lv, _ in sh.check_routes(too_short, read_as_found)])

    def test_a_short_route_sends_the_municipality_to_its_next_candidate(self):
        routes = dict(ROUTES)
        routes[hp.pair(B, P1)] = None  # as if B's route to its point had stopped short
        hospital, urgent = (pick_all(l, "es") for l in build(routes=routes))
        self.assertEqual(urgent["values"][0], hospital["values"][0])  # B now goes to the hospital too

    def test_places_outside_their_municipality(self):
        far = [{**HOSPITALS[0], "lonlat": [-2.0, 41.75]}]
        self.assertEqual([lv for lv, _ in sh.check_places(MUNIS, far)], ["FAIL"])
        self.assertEqual(sh.check_places(MUNIS, HOSPITALS + POINTS), [])

    def test_two_complexes_at_one_position_warn(self):
        other = {**HOSPITALS[0], "code": "2", "name": "Hospital Otro"}
        self.assertEqual([lv for lv, _ in sh.check_places(MUNIS, HOSPITALS + [other])], ["WARN"])
        same = {**other, "complex": "1"}  # the same complex: one building
        self.assertEqual(sh.check_places(MUNIS, HOSPITALS + [same]), [])
        at_capital = [{**h, "placed": "capital"} for h in HOSPITALS + [other]]
        self.assertEqual(sh.check_places(MUNIS, at_capital), [])

    def test_dropped_points_are_noted(self):
        self.assertEqual(sh.check_dropped([]), [])
        self.assertIn("CS Morro Jable (MORRO JABLE)",
                      sh.check_dropped([{"centre": "CS Morro Jable", "locality": "MORRO JABLE"}])[0][1])


if __name__ == "__main__":
    unittest.main()
