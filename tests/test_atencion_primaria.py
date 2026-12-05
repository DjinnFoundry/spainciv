"""«El médico que viene»: the Ministerio de Sanidad's catalogue of primary care centres (sources/es/sanidad.py
CentrosAtencionPrimaria, DECISIONS F291) and the lens, tooltip lines and walker data built from it
(build/spain_atencion_primaria.py; A373-A375, E683-E685). The catalogue's rows are made up here in its layout
(latin-1, ';'-separated, quoted, no header, municipality codes with their check digit and without a leading zero)."""

from __future__ import annotations

import json
import re
import unittest
import unittest.mock
from collections import Counter

from pipeline.build import game_copy
from pipeline.build import spain_atencion_primaria as A
from pipeline.build.texts_es import SOURCES as TEXTS_ES
from pipeline.core.paths import ROOT
from pipeline.core.store import read_web
from pipeline.countries import using
from pipeline.sources.es import sanidad as S

from lines_js import NODE, lines


def centre_row(cid: str, zone: str, kind: str, name: str, locality: str, code: str, mode: str = "1") -> str:
    return (f'{cid};8613;{zone};{kind};"{name}";1046000375;"CALLE MAYOR, 1";"{locality}";"962332200";"N";"{code}";'
            f'"46350";"AGÈNCIA VALENCIANA DE SALUT";"{mode}"')


# Requena (46213) has the centro de salud of zone 10 and a consultorio in El Rebollar; Chera (46108) a consultorio in
# zone 10; Abla (04001, written 40010) a consultorio in zone 11, attached to zone 10; Villa (46900) consultorios in
# zones 10 and 12; zone 12 has two centros de salud, in Sinarcas (46230) and Utiel (46249); Alcanó (25005) a consultorio
# in zone 13, which has no centro de salud; Galdakao (48036) a centro de salud and the consultorio of Usansolo.
CENTRES = "\n".join([
    centre_row("1", "10", "1", "REQUENA", "REQUENA", "462135"),
    centre_row("2", "10", "2", "REQUENA - EL REBOLLAR", "REBOLLAR (EL)", "462135"),
    centre_row("3", "10", "2", "CHERA", "CHERA", "461081"),
    centre_row("4", "11", "2", "ABLA", "ABLA", "40010"),
    centre_row("5", "10", "2", "VILLA", "VILLA", "469001"),
    centre_row("6", "12", "2", "VILLA - ALDEA", "ALDEA", "469001"),
    centre_row("7", "12", "1", "SINARCAS", "SINARCAS", "462300"),
    centre_row("8", "12", "1", "UTIEL", "UTIEL", "462494"),
    centre_row("9", "13", "2", "ALCANÓ", "ALCANÓ", "250050"),
    centre_row("10", "14", "1", "GALDAKAO", "GALDAKAO", "480366"),
    centre_row("11", "14", "2", "USANSOLO", "USANSOLO", "480366"),
]) + "\n"
ZONES = "\n".join([
    '10;8613;"REQUENA"', '11;8613;"Localidad adscrita a la ZONA BÁSICA: REQUENA"', '12;8613;"UTIEL"',
    '13;8613;"LLEIDA RURAL 2 SUD"', '14;8613;"GALDAKAO"',
]) + "\n"
LISTED = {"46213": "Requena", "46108": "Chera", "04001": "Abla", "46900": "Villa", "46230": "Sinarcas",
          "46249": "Utiel", "25005": "Alcanó", "48036": "Galdakao", "01006": "Armiñón"}
MUNICIPALITIES = "\n".join(f'"{code.lstrip("0")}0";"{code[:2]}";"{name}"' for code, name in LISTED.items()) + "\n"
FILES = {S.AP_CENTRES: CENTRES, S.AP_ZONES: ZONES, S.AP_MUNICIPALITIES: MUNICIPALITIES}
# The map: every listed municipality, Usansolo (48916, split from Galdakao) and one the catalogue cannot place.
MAP = {**LISTED, "48916": "Usansolo", "09999": "Nadie"}
CENTRE = {"46213": (-1.1, 39.49), "46108": (-0.97, 39.59), "04001": (-2.78, 37.14), "46900": (-1.2, 39.6),
          "46230": (-1.23, 39.73), "46249": (-1.3, 39.57), "25005": (0.73, 41.6), "48036": (-2.83, 43.24),
          "48916": (-2.81, 43.25), "01006": (-2.87, 42.75), "09999": (-3.7, 42.3)}
LOOSE = unittest.mock.patch.multiple(S, AP_MIN_CS=1, AP_MIN_CONSULTORIOS=1)


def catalogue() -> dict:
    with LOOSE:
        return S.primary_care(FILES)


def records(data: dict | None = None) -> tuple[dict, dict, dict]:
    """(categories, records, moved) of the made-up map."""
    data = data or catalogue()
    centres, moved = A.reassign(data["centres"], data["municipalities"], MAP)
    cat = A.categories(centres, data["municipalities"], list(MAP))
    deps = A.dependency(centres, data["zones"])
    counts: dict = {}
    for c in centres:
        counts.setdefault(c["municipality"], Counter())[c["type"]] += 1
    recs = {g: A.record(g, cat[g], counts.get(g, Counter()), deps.get(g), data["zones"], MAP, CENTRE) for g in MAP}
    return cat, recs, moved


class Source(unittest.TestCase):
    def test_rows_and_codes(self):
        rows = S.centres(CENTRES.encode("latin-1").decode("latin-1"))
        self.assertEqual(len(rows), 11)
        self.assertEqual(rows[2], {"id": "3", "zone": "10", "type": "2", "name": "CHERA", "locality": "CHERA",
                                   "municipality": "46108", "management": "1"})
        self.assertEqual(rows[3]["municipality"], "04001")  # 40010: Abla without its leading zero
        self.assertEqual(S.municipality_list(MUNICIPALITIES)["04001"], "Abla")
        self.assertEqual([z["name"] for z in S.zones(ZONES)][1], "Localidad adscrita a la ZONA BÁSICA: REQUENA")

    def test_an_attached_zone_resolves_to_the_one_zone_of_its_name(self):
        zones = S.zones(ZONES)
        self.assertEqual(S.adscribed(zones), {"11": "10"})
        self.assertEqual(S.adscribed(zones + [{"id": "15", "area": "1", "name": "Localidad adscrita a la ZONA BÁSICA: "
                                                                              "Requéna"}]), {"11": "10", "15": "10"})
        with self.assertRaisesRegex(RuntimeError, "matches 0 zones"):
            S.adscribed(zones + [{"id": "15", "area": "1", "name": "Localidad adscrita a la ZONA BÁSICA: NINGUNA"}])
        with self.assertRaisesRegex(RuntimeError, "matches 2 zones"):
            S.adscribed(zones + [{"id": "16", "area": "2", "name": "REQUENA"}])

    def test_process_joins_up(self):
        data = catalogue()
        self.assertEqual(data["zones"]["11"], {"name": "Localidad adscrita a la ZONA BÁSICA: REQUENA", "target": "10"})
        self.assertEqual(data["zones"]["12"]["target"], "12")
        self.assertEqual(len(data["centres"]), 11)

    def test_process_fails_on_a_short_or_broken_file(self):
        with self.assertRaisesRegex(RuntimeError, "only 4 centros de salud and 7 consultorios"):
            S.primary_care(FILES)
        with LOOSE, self.assertRaisesRegex(RuntimeError, r"zones \['13'\] are not in"):
            S.primary_care({**FILES, S.AP_ZONES: ZONES.replace('13;8613;"LLEIDA RURAL 2 SUD"\n', "")})
        with LOOSE, self.assertRaisesRegex(RuntimeError, r"municipalities \['25005'\] are not in"):
            S.primary_care({**FILES, S.AP_MUNICIPALITIES: MUNICIPALITIES.replace('"250050";"25";"Alcanó"\n', "")})
        with LOOSE, self.assertRaisesRegex(RuntimeError, "matches 0 zones"):
            S.primary_care({**FILES, S.AP_ZONES: ZONES.replace("ZONA BÁSICA: REQUENA", "ZONA BÁSICA: X")})

    def test_process_needs_the_update_date(self):
        """The licence asks to cite the date of the last update: no Last-Modified, no interim."""
        entry = {S.AP_FILE: {"last_modified": "Thu, 05 Feb 2026 10:00:00 GMT"}}
        self.assertEqual(S.ap_updated(entry), "05-02-2026")
        for manifest in ({}, {S.AP_FILE: {}}, {S.AP_FILE: {"last_modified": "nonsense"}}):
            with self.subTest(manifest=manifest), self.assertRaisesRegex(RuntimeError, "Last-Modified"):
                S.ap_updated(manifest)

    def test_texts(self):
        self.assertIn("sanidad_atencion_primaria", TEXTS_ES)
        self.assertEqual(TEXTS_ES["sanidad_atencion_primaria"]["license"], TEXTS_ES["sanidad_urgencias"]["license"])


class Categories(unittest.TestCase):
    def test_each_municipality(self):
        cat, _, moved = records()
        self.assertEqual(cat, {"46213": A.CS, "46108": A.CONSULTORIO, "04001": A.CONSULTORIO, "46900": A.CONSULTORIO,
                               "46230": A.CS, "46249": A.CS, "25005": A.CONSULTORIO, "48036": A.CS, "01006": A.NONE,
                               "48916": A.CONSULTORIO, "09999": None})
        self.assertEqual(moved, {"48916": ["48036"]})

    def test_the_split_municipality_rule(self):
        data = catalogue()
        centres, moved = A.reassign(data["centres"], data["municipalities"], {"48916": "Usansolo", "46213": "Requena"})
        self.assertEqual([c["municipality"] for c in centres if c["locality"] == "USANSOLO"], ["48916"])
        self.assertEqual(moved, {"48916": ["48036"]})
        # A locality with its article after it, «REBOLLAR (EL)», matches «El Rebollar», in its own province only.
        centres, moved = A.reassign(data["centres"], data["municipalities"], {"46950": "El Rebollar",
                                                                              "09950": "Chera"})
        self.assertEqual(moved, {"46950": ["46213"]})
        # Nothing matches: no centre moves and the municipality has no category.
        centres, moved = A.reassign(data["centres"], data["municipalities"], {"48916": "Otra"})
        self.assertEqual(moved, {})
        self.assertIsNone(A.categories(centres, data["municipalities"], ["48916"])["48916"])

    def test_a_centre_off_the_map_stops_the_build(self):
        data = catalogue()
        centres, _ = A.reassign(data["centres"], data["municipalities"], MAP)
        A.placed(centres, list(MAP))
        with self.assertRaisesRegex(RuntimeError, r"municipalities \['46213'\] that are not on the map"):
            A.placed(centres, [g for g in MAP if g != "46213"])

    def test_place_key(self):
        self.assertEqual({A.place_key(n) for n in ("REBOLLAR (EL)", "El Rebollar", "rebollar")}, {"rebollar"})
        self.assertEqual(A.place_key("Ses Salines"), "salines")
        self.assertEqual(A.place_key("La"), "la")

    def test_dependency(self):
        _, recs, _ = records()
        to = lambda g: [(t[0], t[2]) for t in recs[g]["to"]]
        self.assertEqual(to("46108"), [("46213", 1)])  # one centro de salud in its zone
        self.assertEqual(to("04001"), [("46213", 1)])  # through its attached zone
        self.assertEqual(sorted(to("46900")), [("46213", 1), ("46230", 1), ("46249", 1)])  # two zones, their union
        self.assertEqual(recs["46900"]["zones"], ["Requena", "Utiel"])
        self.assertEqual(recs["25005"]["to"], [])  # a zone without a centro de salud
        self.assertEqual([t[0] for t in recs["46900"]["to"]], ["46249", "46230", "46213"])  # nearest first
        self.assertNotIn("to", recs["46213"])
        self.assertEqual((recs["46213"]["cs"], recs["46213"]["consultorios"]), (1, 1))

    def test_hex_majority(self):
        kind = [A.CS, A.CONSULTORIO, A.CONSULTORIO, A.CONSULTORIO, A.NONE, None]
        self.assertEqual(A.hex_values(kind, [
            [(0, 700), (1, 300), (2, 300), (3, 300)],  # three villages of 300 outnumber a town of 700
            [(0, 300), (1, 300)],  # a tie: the lower index
            [(5, 900), (4, 10)],  # a municipality without a category does not count
            [(5, 900)], [], [(1, 0), (0, 5)],  # nothing to count; a part with no people does not count
        ]), [A.CONSULTORIO, A.CS, A.NONE, None, None, A.CS])

    def test_zone_names(self):
        self.assertEqual(A.zone_name("LLEIDA RURAL 2 SUD"), "Lleida Rural 2 Sud")
        self.assertEqual(A.zone_name("D - 08 ZB - 04"), "D - 08 ZB - 04")
        self.assertEqual(A.zone_name("PLASENCIA I - LUIS DE TORO"), "Plasencia I - Luis de Toro")
        self.assertEqual(A.zone_name("MOROS I CRISTIANS"), "Moros i Cristians")


def line(name, r: dict | None) -> dict[str, str]:
    """A municipality's line in both languages, as the map writes its row."""
    return written([(name, r)])[0]


def written(cases: list[tuple]) -> list[dict[str, str]]:
    """The lines of (name, record) cases, one node run for all."""
    es, en = lines({"lines": "ap", "vars": {"year": 2026}, "rows": [A.line(name, r) for name, r in cases]})
    return [{"es": a, "en": b} for a, b in zip(es, en)]


@unittest.skipUnless(NODE, "node is not installed")
class Lines(unittest.TestCase):
    def test_every_case_in_both_languages(self):
        _, recs, _ = records()
        codes = ("46213", "46108", "46900", "25005", "01006", "09999", "48916")
        got = dict(zip(codes, written([(MAP[g], recs[g]) for g in codes])))
        self.assertEqual(got["46213"], {"es": "Requena: centro de salud y un consultorio",
                                        "en": "Requena: health centre and a local clinic"})
        # the zone has the name of the destination: it is left out
        self.assertEqual(got["46108"], {"es": "Chera: consultorio → Requena, 16 km",
                                        "en": "Chera: local clinic → Requena, 16 km"})
        self.assertEqual(got["46900"], {"es": "Villa: consultorio → Utiel, 9 km; también Sinarcas y Requena",
                                        "en": "Villa: local clinic → Utiel, 9 km; also Sinarcas and Requena"})
        self.assertEqual(got["25005"], {
            "es": "Alcanó: consultorio · su zona básica, Lleida Rural 2 Sud, no tiene centro de salud en el catálogo",
            "en": "Alcanó: local clinic · its basic health zone, Lleida Rural 2 Sud, has no health centre in the "
                  "catalogue"})
        self.assertEqual(got["01006"], {"es": "Armiñón: el catálogo no registra ningún centro en el municipio",
                                        "en": "Armiñón: the catalogue lists no centre in the municipality"})
        self.assertEqual(got["09999"], {"es": "Nadie: el catálogo de 2026 no tiene este municipio",
                                        "en": "Nadie: the 2026 catalogue does not have this municipality"})
        self.assertEqual(got["48916"]["es"], "Usansolo: consultorio → Galdakao, 2 km")

    def test_several_centres_zones_and_short_distances(self):
        r = {"kind": A.CS, "cs": 5, "consultorios": 6}
        self.assertEqual(line("Ávila", r)["es"], "Ávila: 5 centros de salud y 6 consultorios")
        self.assertEqual(line("Ávila", {**r, "consultorios": 0})["en"], "Ávila: 5 health centres")
        one = {"kind": A.CONSULTORIO, "zones": ["Z"], "to": [("1", "A", 3, 0.2)]}
        self.assertEqual(line("X", one), {"es": "X: consultorio → A (3 centros de salud), menos de 1 km · zona "
                                                        "básica Z",
                                                  "en": "X: local clinic → A (3 health centres), under 1 km · basic "
                                                        "health zone Z"})
        many = {"kind": A.CONSULTORIO, "zones": ["Z", "B"],
                "to": [(str(k), n, 1, 7.2 + k) for k, n in enumerate("ABCDE")]}
        self.assertEqual(line("X", many)["es"], "X: consultorio → A, 7 km; también B, C, D y 1 más · zonas "
                                                        "básicas Z y B")
        self.assertEqual(line("X", many)["en"], "X: local clinic → A, 7 km; also B, C, D and 1 more · basic "
                                                        "health zones Z and B")
        # as the build names them: a municipality by its index in world.json's counties (place_lines.Places)
        counties = [{"name": n} for n in "ABCDE"]
        es, en = lines({"lines": "ap", "rows": [A.line(0, many, int)]}, counties)
        self.assertEqual((es[0], en[0]), (line("X", many)["es"].replace("X", "A", 1),
                                          line("X", many)["en"].replace("X", "A", 1)))

    def test_a_shared_capital_has_no_distance(self):
        """SIANE gives Usansolo and Galdakao the same capital: no distance, no line, out of the km figures."""
        centre = {**CENTRE, "48916": CENTRE["48036"]}
        data = catalogue()
        centres, _ = A.reassign(data["centres"], data["municipalities"], MAP)
        deps = A.dependency(centres, data["zones"])
        r = A.record("48916", A.CONSULTORIO, Counter({S.CONSULTORIO: 1}), deps["48916"], data["zones"], MAP, centre)
        self.assertEqual(r["to"], [("48036", "Galdakao", 1, None)])
        self.assertEqual(line("Usansolo", r), {
            "es": "Usansolo: consultorio → Galdakao; sin distancia: el SIANE pone las dos capitales en el mismo punto",
            "en": "Usansolo: local clinic → Galdakao; no distance: SIANE puts both capitals on one point"})
        stats = A.figures({"48916": A.CONSULTORIO, "48036": A.CS}, {}, centres, data["zones"],
                          {"48916": r, "48036": {"kind": A.CS}}, MAP, 2025)
        self.assertIsNone(stats["km"])
        self.assertEqual(stats["dependency"]["no_km"], 1)
        # nearest first, the one with no distance last
        two = A.record("48916", A.CONSULTORIO, Counter(), {"zones": ["14"], "cs": {"48036": 1, "46213": 1}},
                       data["zones"], MAP, centre)
        self.assertEqual([t[0] for t in two["to"]], ["46213", "48036"])

    def test_readings_of_the_names(self):
        """A «ninguno» municipality named by a double-named centro de salud elsewhere, and a zone with no centro de
        salud whose «A - B» name points at one zone that has one: said as readings, never as links."""
        rows = [
            {"id": "1", "zone": "20", "type": "1", "name": "MONTIJO - PUEBLA DE LA CALZADA", "locality": "MONTIJO",
             "municipality": "06088"},
            {"id": "2", "zone": "21", "type": "1", "name": "PARQUE COIMBRA", "locality": "MÓSTOLES",
             "municipality": "28092"},
            {"id": "3", "zone": "22", "type": "2", "name": "ARROYOMOLINOS", "locality": "ARROYOMOLINOS",
             "municipality": "28015"},
            {"id": "4", "zone": "23", "type": "1", "name": "MONTCLAR", "locality": "SANT BOI",
             "municipality": "08200"},  # one name, not a double one: no reading for Montclar
        ]
        zones = {"20": {"name": "MONTIJO", "target": "20"}, "21": {"name": "PARQUE COIMBRA", "target": "21"},
                 "22": {"name": "ARROYOMOLINOS - PARQUE COIMBRA", "target": "22"},
                 "23": {"name": "SANT BOI", "target": "23"}}
        names = {"06088": "Montijo", "06105": "Puebla de la Calzada", "28092": "Móstoles", "28015": "Arroyomolinos",
                 "08200": "Sant Boi de Llobregat", "08131": "Montclar"}
        self.assertEqual(A.double_named(rows, {"06105": "Puebla de la Calzada", "08131": "Montclar"}),
                         {"06105": ("Montijo - Puebla de la Calzada", "06088")})
        self.assertEqual(A.paired_zones(rows, zones), {"22": ("Parque Coimbra", ["28092"])})
        recs = {"06105": {"kind": A.NONE}, "08131": {"kind": A.NONE},
                "28015": {"kind": A.CONSULTORIO, "zones": ["Arroyomolinos - Parque Coimbra"], "to": []}}
        A.annotate(recs, rows, zones, {"28015": {"zones": ["22"], "cs": {}}}, names)
        self.assertEqual(line("Puebla de la Calzada", recs["06105"]), {
            "es": "Puebla de la Calzada: el catálogo no registra ningún centro en el municipio; el centro de salud "
                  "«Montijo - Puebla de la Calzada» está en Montijo",
            "en": "Puebla de la Calzada: the catalogue lists no centre in the municipality; the health centre «Montijo "
                  "- Puebla de la Calzada» is in Montijo"})
        self.assertNotIn("named", recs["08131"])
        self.assertEqual(line("Arroyomolinos", recs["28015"]), {
            "es": "Arroyomolinos: consultorio · su zona básica, Arroyomolinos - Parque Coimbra, no tiene centro de salud "
                  "en el catálogo; por su nombre va con la zona Parque Coimbra, que tiene centro de salud en Móstoles",
            "en": "Arroyomolinos: local clinic · its basic health zone, Arroyomolinos - Parque Coimbra, has no health "
                  "centre in the catalogue; its name pairs it with the zone Parque Coimbra, which has a health centre "
                  "in Móstoles"})
        # «A - B» where B names no zone, or names a zone with no centro de salud: no reading
        self.assertEqual(A.paired_zones(rows, {**zones, "22": {"name": "ARROYOMOLINOS - OTRA", "target": "22"}}), {})


class Corrections(unittest.TestCase):
    def test_a_centre_goes_where_its_address_is(self):
        rows = [{"id": "120388", "zone": "1", "type": "1", "name": "LA MAGDALENA", "locality": "LEÓN",
                 "municipality": "24089"},
                {"id": "120396", "zone": "1", "type": "2", "name": "SOTO Y AMÍO", "locality": "SOTO Y AMÍO",
                 "municipality": "24167"}]
        out, done = A.corrected(rows)
        self.assertEqual([c["municipality"] for c in out], ["24167", "24167"])
        self.assertEqual([c["id"] for c in done], ["120388"])
        self.assertEqual(rows[0]["municipality"], "24089")  # the input is left as it came
        # once the catalogue codes it right (or somewhere else), the correction does nothing
        out, done = A.corrected([{**rows[0], "municipality": "24999"}])
        self.assertEqual((out[0]["municipality"], done), ("24999", []))
        self.assertEqual(A.CORRECTIONS["120388"], ("24089", "24167"))

    def test_the_correction_is_in_the_figures(self):
        rows = [{"id": "9", "zone": "1", "type": "1", "name": "LA MAGDALENA", "municipality": "24089"}]
        out, done = A.corrected(rows, {"9": ("24089", "24167")})
        with unittest.mock.patch.dict(A.CORRECTIONS, {"9": ("24089", "24167")}):
            stats = A.figures({}, {}, out, {"1": {"name": "Z", "target": "1"}}, {}, {"24089": "León",
                                                                                     "24167": "Soto y Amío"}, 2025,
                              done)
        self.assertEqual(stats["corrected"], [["La Magdalena", "León", "Soto y Amío"]])


STATS = {"municipalities": {"centro_salud": 1872, "consultorio": 6030, "ninguno": 230, "sin_dato": 0},
         "residents": {"centro_salud": 43268854, "consultorio": 5780459, "ninguno": 65181, "sin_dato": 0},
         "padron_year": 2025, "centres": {"cs": 3067, "consultorio": 9986},
         "zones": {"one_cs": 2444, "several_cs": 198, "no_cs": 41, "adscribed": 52},
         "dependency": {"one": 5795, "several": 159, "zone_without_cs": 76},
         "km": {"median": 9.2, "p90": 17.7, "max": 44.0}, "largest_none": [["Urretxu", 6730]],
         "largest_consultorio": ["Arroyomolinos", 38122], "corrected": [["La Magdalena", "León", "Soto y Amío"]]}
STATS["dependency"].update(no_km=1, paired=11, named=1)
STATS["readings"] = {"paired": "Arroyomolinos - Parque Coimbra", "named": "Montijo - Puebla de la Calzada"}


class Texts(unittest.TestCase):
    def test_the_note_is_game_voice(self):
        note = A.note(STATS)
        for lang in ("es", "en"):
            for sentence in re.split(r"(?<=\.) ", note[lang]):
                self.assertEqual(game_copy.web_problems(sentence, lang), [], sentence)
        self.assertIn("Más o menos uno de cada cuatro municipios tiene centro de salud", note["es"])
        self.assertIn("vive más o menos uno de cada ocho residentes", note["es"])
        self.assertIn("a menos de 10 km en línea recta", note["es"])
        # the median is per municipality, and the sentence says so
        self.assertIn("Para la mitad de esos municipios,", note["es"])
        self.assertIn("For half of those municipalities,", note["en"])
        self.assertIn("Arroyomolinos, con casi cuarenta mil residentes, solo tiene consultorio", note["es"])
        self.assertNotRegex(note["es"], "todos los días")
        self.assertIn("Roughly one in four municipalities has a health centre", note["en"])
        self.assertIn("no opening hours", note["en"])

    def test_the_note_with_a_share_said_as_a_percentage(self):
        stats = {**STATS, "municipalities": {**STATS["municipalities"], "centro_salud": 6000, "consultorio": 2000}}
        note = A.note(stats)
        self.assertTrue(note["es"].startswith("Más del 70 % de los municipios tiene centro de salud; la mayoría de "
                                              "los demás"), note["es"])
        self.assertTrue(note["en"].startswith("Over 70% of municipalities has a health centre; most of the others"),
                        note["en"])
        for lang in ("es", "en"):
            self.assertEqual(game_copy.web_problems(note[lang].split(". ")[0], lang), [])

    def test_the_description_has_the_exact_figures(self):
        d = A.description(STATS, 2026, "05-02-2026",
                          {"Usansolo": ["Galdakao"]})
        for s in ("3067 centros de salud y 9986 consultorios", "De los 8132 municipios", "1872 tienen centro de salud",
                  "6030 solo consultorio", "Atención Primaria 2026 del Ministerio de Sanidad (actualizado el 05-02-2026)",
                  "Real Decreto 1277/2003", "mediana, 9,2 km", "Usansolo, que el catálogo aún no tiene", "Galdakao",
                  "no trae horarios", "Las 52 zonas",
                  # the Ministry's own sentence, verbatim and quoted
                  "«En torno a un centro cabecera (centro de salud), se coordinan las actividades para la atención "
                  "global a la población de la zona básica con el resto de centros (consultorios)»",
                  "el centro de salud La Magdalena, que el catálogo pone en León, en Soto y Amío",
                  "Un municipio comparte capital en el SIANE", "Arroyomolinos, con 38.122 residentes",
                  "La ficha de 11 municipios con solo consultorio", "(«Arroyomolinos - Parque Coimbra»)",
                  "La ficha de un municipio sin ningún centro"):
            self.assertIn(s, d["es"])
        self.assertIn("median 9.2 km", d["en"])
        self.assertIn("(our translation)", d["en"])
        self.assertNotIn("Ministry's words", d["en"])
        self.assertNotRegex(d["es"], "todos los días|a diario")

    def test_no_update_date_no_empty_clause(self):
        d = A.description(STATS, 2026, "", {})
        self.assertIn("Ministerio de Sanidad. La introducción", d["es"])
        self.assertNotIn("actualizado", d["es"])
        self.assertNotIn("updated", d["en"])


def built(values: list, kind: list, to: list, labels: list, stats: dict | None = None) -> tuple:
    """(lens, places, walker) as the build writes them, for problems()."""
    counts = Counter(A.KEYS[k] if k is not None else "sin_dato" for k in kind)
    stats = stats or {"municipalities": {k: counts.get(k, 0) for k in (*A.KEYS, "sin_dato")}}
    return ({"values": values, "stats": stats}, {"rows": [["missing", f"M{k}"] for k in range(len(kind))], "labels": labels},
            {"xy": [[0, 0]] * len(kind), "kind": kind, "to": to})


class Check(unittest.TestCase):
    GOOD = dict(values=[A.CS, A.CONSULTORIO, None], kind=[A.CS, A.CONSULTORIO, A.NONE, None],
                to=[None, [0], None, None], labels=[[0, 1], [1, 3], None])

    def test_a_good_build(self):
        self.assertEqual(A.problems(*built(**self.GOOD)), [])
        self.assertEqual(A.problems(*built(**self.GOOD), Counter(centro_salud=1, consultorio=1, ninguno=1,
                                                                 sin_dato=1)), [])

    def test_failures(self):
        cases = [
            ("not the category of their municipalities", {"values": [A.NONE, A.CONSULTORIO, None]}),  # none has it
            ("not the category of their municipalities", {"values": [A.CS, A.CS, None]}),  # both are consultorios
            ("not the category of their municipalities", {"values": [A.CS, A.CONSULTORIO, A.CS]}),  # a hex without
            ("do not run from a consultorio", {"to": [None, [2], None, None]}),  # to a municipality with no centre
            ("do not run from a consultorio", {"to": [[1], [0], None, None]}),  # from a centro de salud
        ]
        for message, change in cases:
            with self.subTest(change=change):
                self.assertTrue(any(message in p for p in A.problems(*built(**{**self.GOOD, **change}))))
        lens, places, walker = built(**self.GOOD)
        places["rows"].pop()
        self.assertTrue(A.problems(lens, places, walker)[0].startswith("3 lines, 4 capitals"))
        lens, places, walker = built(**self.GOOD)
        lens["stats"]["municipalities"]["ninguno"] = 2
        self.assertTrue(any("4 lines for 5 municipalities" in p for p in A.problems(lens, places, walker)))
        self.assertTrue(any("not the stats'" in p for p in A.problems(lens, places, walker)))
        self.assertTrue(any("not the interim's" in p for p in A.problems(*built(**self.GOOD), Counter(
            centro_salud=2, consultorio=1, ninguno=1))))

    def test_only_spain(self):
        with using("us"):
            self.assertEqual(A.check(ROOT / "web/data"), [])


@unittest.skipUnless((ROOT / f"sites/es/data/{A.FILE}.json").exists(), "Spain's site is not built")
class Built(unittest.TestCase):
    def test_the_published_files(self):
        web = ROOT / "sites/es/data"
        lens = next(l for l in read_web(web, "lenses.json")["lenses"] if l["id"] == A.LENS)
        places = json.loads((web / f"{A.PLACES}.json").read_text())
        walker = json.loads((web / f"{A.FILE}.json").read_text())
        expected = None
        if (ROOT / f"data/interim/es/{A.SOURCE}.json").exists():
            with using("es"):
                expected = A.expected_counts()
        self.assertEqual(A.problems(lens, places, walker, expected), [])
        self.assertEqual(lens["stats"]["centres"], {"cs": 3067, "consultorio": 9986})
        ids = [l["id"] for l in read_web(web, "lenses.json")["lenses"]]
        self.assertEqual(ids[ids.index(A.AFTER) + 1], A.LENS)


if __name__ == "__main__":
    unittest.main()
