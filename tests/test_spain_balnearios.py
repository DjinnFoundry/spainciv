"""The Imserso spas lens and balnearios.json (pipeline/build/spain_balnearios.py, DECISIONS E469-E472): grouping the
annex's rows into spas, finding their municipality, the one template of the tooltip lines, the placement on a tiny
grid, check()'s failures and, when Spain's data is built, the published file against the annex."""

import json
import re
import unittest
from pathlib import Path

from pipeline.build import spain_balnearios as B
from pipeline.core.hexgrid import HexGrid
from pipeline.sources.es.imserso_termalismo import ROWS

DATA = Path(__file__).resolve().parent.parent / "sites" / "es" / "data"
LOW, HIGH = 322.45, 345.65


# Months as the annex orders them, February to December: every one scheduled, or only April to October.
EVERY_MONTH = [True] * 11
APRIL_TO_OCTOBER = [False, False] + [True] * 7 + [False, False]


def row(name, locality="Lanjarón", province="18", codes=(1, 3), low=LOW, shuttle=False, scheduled=EVERY_MONTH):
    prices = [low, low] + [round(low + 23.2, 2)] * 7 + [low, low]
    return {"community": "ANDALUCÍA", "province": province, "province_name": "Granada", "locality": locality,
            "name": name, "codes": list(codes), "codes_text": f"{codes[0]}-{codes[1]}", "prices": prices,
            "scheduled": list(scheduled), "shuttle": shuttle}


ROWS_ = [
    row("LANJARÓN 2 (Hoteles 3*)", low=420.31), row("LANJARÓN 1 (Resto hoteles)"), row("LANJARÓN 3 (Hotel 4*)", low=454.28),
    row("ARCHENA (Hotel León)", locality="Archena", province="30", codes=(1, 2)),
    row("ALMEIDA 2 (Hotel Balneario)", locality="Almeida de Sayago", province="49", codes=(1, 2)),
    row("ALCEDA", locality="Alceda", province="39", codes=(1, 2), shuttle=True),
    row("DAVILA", locality="Archena", province="30", codes=(1, 5), low=300.0, scheduled=APRIL_TO_OCTOBER),
]
MUNIS = [
    {"geoid": "18116", "name": "Lanjarón", "state_fips": "18", "centre": [0.0, 0.0]},
    {"geoid": "30009", "name": "Archena", "state_fips": "30", "centre": [17.32, 0.0]},
    {"geoid": "49009", "name": "Almeida de Sayago", "state_fips": "49", "centre": [17.32, 0.0]},
    {"geoid": "39026", "name": "Corvera de Toranzo", "state_fips": "39", "centre": [34.64, 0.0]},
    {"geoid": "48022", "name": "Karrantza Harana/Valle de Carranza", "state_fips": "48", "centre": [0.0, 0.0]},
]
LEGEND = {"1": "Reumatológico", "2": "Respiratorio", "3": "Digestivo", "4": "Renal y Vías Urinarias",
          "5": "Dermatológico", "6": "Nervios"}
INTERIM = {"turn_days": 10, "treatments": LEGEND, "rows": ROWS_, "year": 2027, "published": "2026-11-04"}
GRID = HexGrid(radius=10.0, cols=3, rows=1)  # centres at x = 0, 17.32, 34.64
WORLD = {"owner": [0, 0, 0]}

# Every tooltip line, in both languages, is this template and nothing else (E472): the place, or the spa and its place;
# the two codes with their names; a price per lodging; both seasons or April to October only; the shuttle.
LINE_ES = re.compile(r"^[^:]+: tratamientos (\d) \([a-záéíóú ]+\) - (\d) \([a-záéíóú ]+\); turno de 10 días "
                     r"\d+,\d\d €( \([^)]+\))?(, \d+,\d\d €( \([^)]+\))?)*"
                     r"(; de abril a octubre, 23,20 € más|, solo de abril a octubre)(; con acercamiento gratuito)?$")
LINE_EN = re.compile(r"^[^:]+: treatments (\d) \([a-z ]+\) - (\d) \([a-z ]+\); 10-day stay "
                     r"€\d+\.\d\d( \([^)]+\))?(, €\d+\.\d\d( \([^)]+\))?)*"
                     r"(; April to October, €23\.20 more|, April to October only)(; free shuttle)?$")


def computed():
    return B.compute(WORLD, lambda x, y: (x, y), GRID, MUNIS, INTERIM)


class GroupTest(unittest.TestCase):
    def test_numbered_rows_are_one_spa_in_the_annex_order(self):
        spas = B.group(ROWS_)
        self.assertEqual([s["base"] for s in spas], ["LANJARÓN", "ARCHENA", "ALMEIDA", "ALCEDA", "DAVILA"])
        self.assertEqual([lg["label"] for lg in spas[0]["lodgings"]], ["Hoteles 3*", "Resto hoteles", "Hotel 4*"])
        self.assertEqual(spas[0]["rows"], [0, 1, 2])
        self.assertEqual([lg["label"] for lg in spas[1]["lodgings"]], ["Hotel León"])
        self.assertIsNone(spas[3]["lodgings"][0]["label"])

    def test_rows_that_disagree_fail(self):
        with self.assertRaisesRegex(ValueError, "differ in codes or shuttle"):
            B.group([row("LANJARÓN 1 (Resto hoteles)"), row("LANJARÓN 2 (Hoteles 3*)", codes=(1, 2))])
        with self.assertRaisesRegex(ValueError, "differ in codes or shuttle"):
            B.group([row("LANJARÓN 1 (Resto hoteles)"), row("LANJARÓN 2 (Hoteles 3*)", shuttle=True)])

    def test_a_new_lodging_label_fails(self):
        with self.assertRaisesRegex(ValueError, "not in LODGING_EN"):
            B.group([row("LANJARÓN 4 (Hotel Nuevo)")])


class ResolveTest(unittest.TestCase):
    index, by_code = B.municipality_index(MUNIS), {m["geoid"]: m for m in MUNIS}

    def spa(self, locality, province):
        return {"province": province, "locality": locality}

    def test_names_and_aliases(self):
        self.assertEqual(B.resolve(self.spa("Lanjarón", "18"), self.index, self.by_code), "18116")
        self.assertEqual(B.resolve(self.spa("Alceda", "39"), self.index, self.by_code), "39026")  # TOWNS
        # the '/' forms on both sides
        self.assertEqual(B.resolve(self.spa("Valle de Carranza", "48"), self.index, self.by_code), "48022")
        self.assertEqual(B.resolve(self.spa("Karrantza Harana/Valle de Carranza", "48"), self.index, self.by_code), "48022")

    def test_unknown_and_wrong_province_fail(self):
        with self.assertRaisesRegex(ValueError, "0 municipalities"):
            B.resolve(self.spa("Atlántida", "18"), self.index, self.by_code)
        with self.assertRaisesRegex(ValueError, "0 municipalities"):
            B.resolve(self.spa("Lanjarón", "30"), self.index, self.by_code)
        with self.assertRaisesRegex(ValueError, "not a municipality of province 18"):
            B.resolve(self.spa("Graena", "18"), self.index, self.by_code)  # TOWNS sends it to 18054, not in MUNIS
        moved = {**self.by_code, "18054": {"geoid": "18054", "name": "Cortes y Graena", "state_fips": "30"}}
        with self.assertRaisesRegex(ValueError, "not a municipality of province 18"):
            B.resolve(self.spa("Graena", "18"), self.index, moved)

    def test_towns_are_by_locality(self):
        self.assertTrue(all(isinstance(k, tuple) and len(k) == 2 and re.fullmatch(r"\d\d", k[0]) and
                            re.fullmatch(r"\d{5}", v) and v[:2] == k[0] for k, v in B.TOWNS.items()))


class LineTest(unittest.TestCase):
    def test_every_line_is_the_template(self):
        for line in computed()["names"]:
            self.assertRegex(line["es"], LINE_ES)
            self.assertRegex(line["en"], LINE_EN)

    def test_lines(self):
        lanjaron, archena, almeida, alceda, davila = computed()["names"]
        # a spa named as its locality is the place alone
        self.assertEqual(lanjaron["es"], "Lanjarón: tratamientos 1 (reumatológico) - 3 (digestivo); turno de 10 días "
                         "420,31 € (Hoteles 3*), 322,45 € (Resto hoteles), 454,28 € (Hotel 4*); de abril a octubre, "
                         "23,20 € más")
        self.assertEqual(lanjaron["en"], "Lanjarón: treatments 1 (rheumatological) - 3 (digestive); 10-day stay "
                         "€420.31 (3-star hotels), €322.45 (other hotels), €454.28 (4-star hotel); April to October, "
                         "€23.20 more")
        self.assertIn("Archena: tratamientos 1 (reumatológico) - 2 (respiratorio)", archena["es"])
        self.assertIn("€322.45 (Hotel León)", archena["en"])
        self.assertTrue(almeida["es"].startswith("Almeida, en Almeida de Sayago: "))
        self.assertTrue(alceda["es"].startswith("Alceda (Corvera de Toranzo): "))
        self.assertTrue(alceda["es"].endswith("; con acercamiento gratuito"))
        self.assertTrue(alceda["en"].endswith("; free shuttle"))

    def test_a_spa_without_stays_in_the_lower_months_gives_its_april_price_alone(self):
        davila = computed()["names"][4]
        self.assertEqual(davila["es"], "Dávila, en Archena: tratamientos 1 (reumatológico) - 5 (dermatológico); turno "
                         "de 10 días 323,20 €, solo de abril a octubre")
        self.assertEqual(davila["en"], "Dávila, in Archena: treatments 1 (rheumatological) - 5 (dermatological); "
                         "10-day stay €323.20, April to October only")
        self.assertNotIn("300,00", davila["es"])

    def test_lodgings_scheduled_in_different_seasons_fail(self):
        spa = B.group([row("LANJARÓN 1 (Resto hoteles)"),
                       row("LANJARÓN 2 (Hoteles 3*)", scheduled=APRIL_TO_OCTOBER)])[0]
        with self.assertRaisesRegex(ValueError, "different seasons"):
            B.low_season(spa)
        nothing_from_april = [True, True] + [False] * 7 + [True, True]
        with self.assertRaisesRegex(ValueError, "different seasons"):
            B.low_season(B.group([row("LANJARÓN 1 (Resto hoteles)", scheduled=nothing_from_april)])[0])

    def test_names_only_add_accents(self):
        from pipeline.sources.es.names import title_es
        for base, name in B.NAMES.items():
            self.assertNotEqual(name, title_es(base))
            self.assertEqual(B.place_key(name), B.place_key(title_es(base)))

    def test_place_text(self):
        self.assertEqual(B.place_text("Laias - Cenlle", "Cenlle"), "Laias - Cenlle")
        self.assertEqual(B.place_text("Karrantza Harana/Valle de Carranza", "Karrantza Harana/Valle de Carranza"),
                         "Karrantza Harana/Valle de Carranza")
        self.assertEqual(B.place_text("Chiclana", "Chiclana de la Frontera"), "Chiclana (Chiclana de la Frontera)")

    def test_lodgings_of_one_spa_with_different_extras_fail(self):
        spa = B.group([row("LANJARÓN 1 (Resto hoteles)"), row("LANJARÓN 2 (Hoteles 3*)")])[0]
        spa["lodgings"][1]["prices"] = [400.0, 400.0] + [410.0] * 7 + [400.0, 400.0]
        with self.assertRaisesRegex(ValueError, "differ in their extra"):
            B.extra(spa)

    def test_lodging_en_and_treatments(self):
        self.assertEqual(len(B.LODGING_EN), 19)
        self.assertTrue(all(v is None or (v and v[0].islower() or v[0].isdigit()) for v in B.LODGING_EN.values()))
        B.check_legend(LEGEND)  # the Spanish of TREATMENTS is the legend's
        with self.assertRaisesRegex(ValueError, "translate the new wording"):
            B.check_legend({**LEGEND, "6": "Neurológico"})


class PlaceTest(unittest.TestCase):
    def test_counts_on_the_hexes(self):
        got = computed()
        self.assertEqual(got["values"], [1, 3, 1])
        self.assertEqual(got["labels"], [[0], [1, 2, 4], [3]])
        self.assertEqual([s["cell"] for s in got["spas"]], [0, 1, 1, 2, 1])

    def test_a_centre_at_sea_goes_to_the_land_next_to_it(self):
        got = B.compute({"owner": [-1, 0, 0]}, lambda x, y: (x, y), GRID, MUNIS, INTERIM)
        self.assertEqual(got["spas"][0]["cell"], 1)
        self.assertIsNone(got["values"][0])

    def test_no_land_fails(self):
        with self.assertRaisesRegex(ValueError, "no land hex"):
            B.compute({"owner": [-1, -1, -1]}, lambda x, y: (x, y), GRID, MUNIS, INTERIM)

    def test_lens_and_doc(self):
        got = computed()
        lens = B.lens(INTERIM, got)
        self.assertEqual((lens["id"], lens["group"], lens["format"], lens["domain"], lens["places_from"], lens["spots"]),
                         ("balnearios", "life", "category", [0, 3], "balnearios", True))
        self.assertNotIn("names", lens)
        # one swatch per count, from none to the largest, each with its colour of RAMP
        self.assertEqual([(c["id"], c["name"]["es"], c["name"]["en"], c["color"]) for c in lens["categories"]],
                         [(0, "ninguno", "none", B.RAMP[0]), (1, "1 balneario", "1 spa", B.RAMP[1]),
                          (2, "2 balnearios", "2 spas", B.RAMP[2]), (3, "3 balnearios", "3 spas", B.RAMP[3])])
        self.assertEqual(lens["ramp"], B.RAMP[:4])
        with self.assertRaisesRegex(ValueError, "RAMP has colours up to 4"):
            B.categories([5, 0])
        # the cheapest scheduled stay: Dávila's 300 € months are not scheduled
        self.assertIn("desde unos 320 €", lens["description"]["es"])
        self.assertIn("unos 23 € más", lens["description"]["es"])
        self.assertIn("Los turnos de 1 de ellos son solo de abril a octubre", lens["description"]["es"])
        # the year and the date come from the interim
        self.assertIn("para 2027, según el anexo III de la convocatoria (BOE de 4 de noviembre de 2026)",
                      lens["description"]["es"])
        self.assertIn("(BOE of 4 November 2026). The Imserso is Spain's institute", lens["description"]["en"])
        self.assertEqual(lens["heading"]["en"], "Spas with places in the Imserso Thermal Programme, 2027")
        self.assertIn("en 2027", lens["note"]["es"])
        self.assertIn("nombre de un municipio vecino", lens["note"]["es"])
        doc = B.doc({"boe": "BOE-A-2026-23163", "published": "2026-11-04"}, got)
        self.assertEqual(set(doc), {"version", "boe", "published", "names", "labels", "spas"})
        self.assertEqual({k for s in doc["spas"] for k in s}, {"name", "locality", "municipality", "lodgings", "cell", "rows"})
        self.assertEqual(doc["labels"], [[0], [1, 2, 4], [3]])
        self.assertEqual(B.doc({"boe": "x", "published": "x"}, B.compute({"owner": [0, 0, 0, 0]}, lambda x, y: (x, y),
                                                                          HexGrid(radius=10.0, cols=4, rows=1), MUNIS,
                                                                          INTERIM))["labels"][3], None)
        self.assertEqual(doc["spas"][0]["lodgings"], ["Hoteles 3*", "Resto hoteles", "Hotel 4*"])
        self.assertEqual([s["name"] for s in doc["spas"]], ["Lanjarón", "Archena", "Almeida", "Alceda", "Dávila"])


class CheckTest(unittest.TestCase):
    def setUp(self):
        got = computed()
        self.lens = B.lens(INTERIM, got)
        self.doc = B.doc({"boe": "x", "published": "2026-11-04"}, got)

    def test_green(self):
        out = B.check_doc(self.lens, self.doc, WORLD["owner"], len(ROWS_))
        self.assertEqual(out, [("PASS", "balnearios: 7 rows → 5 spas in 3 hexes")])

    def test_red(self):
        fails = lambda **kw: [m for k, m in B.check_doc(kw.get("lens", self.lens), kw.get("doc", self.doc),
                                                         kw.get("owner", WORLD["owner"]), kw.get("rows", len(ROWS_)))
                              if k == "FAIL"]
        self.assertTrue(fails(rows=ROWS))  # the annex has more rows than these spas cover
        self.assertTrue(fails(lens={**self.lens, "values": [1, 1, 1]}))
        self.assertTrue(fails(lens={**self.lens, "values": [1, 2, 1]}))
        self.assertTrue(fails(owner=[0, 0, -1]))  # labels off land
        self.assertTrue(fails(lens={**self.lens, "values": [1, 2]}))
        self.assertTrue(fails(doc={**self.doc, "names": self.doc["names"][:3]}))
        self.assertTrue(fails(doc={**self.doc, "spas": [{**s, "cell": 2} if k == 0 else s for k, s in enumerate(self.doc["spas"])]}))


@unittest.skipUnless((DATA / "balnearios.json").exists(), "Spain's data not built")
class BuiltTest(unittest.TestCase):
    """The published file against the annex: 87 rows, 76 spas, all on land, every line decoded, the annex's order."""

    def test_built(self):
        doc = json.loads((DATA / "balnearios.json").read_text(encoding="utf-8"))
        en = json.loads((DATA / "balnearios.en.json").read_text(encoding="utf-8"))
        owner = json.loads((DATA / "world.json").read_text(encoding="utf-8"))["owner"]
        spas = doc["spas"]
        self.assertEqual(len(spas), 76)
        self.assertEqual(sorted(r for s in spas for r in s["rows"]), list(range(ROWS)))
        self.assertEqual([s["rows"][0] for s in spas], sorted(s["rows"][0] for s in spas))  # the annex's order
        self.assertTrue(all(owner[s["cell"]] >= 0 for s in spas))
        for k, line in enumerate(doc["names"]):
            self.assertRegex(line, LINE_ES)
            self.assertRegex(en["names"][str(k)], LINE_EN)

    def test_cofrentes_is_one_spa_like_the_others(self):
        """The author's family runs the Balneario de Cofrentes (DECISIONS A184): its spas carry the fields every spa
        carries, and neither the lens nor the file has a field or a text of its own for them."""
        from pipeline.build import lens_files

        doc = json.loads((DATA / "balnearios.json").read_text(encoding="utf-8"))
        keys = {frozenset(s) for s in doc["spas"]}
        self.assertEqual(len(keys), 1)
        self.assertTrue(any(s["municipality"] == "Cofrentes" for s in doc["spas"]))
        lens = next(l for l in lens_files.load(DATA)["lenses"] if l["id"] == "balnearios")
        self.assertNotIn("author_note", lens)
        meta = {k: v for k, v in lens.items() if k not in ("values",)}
        self.assertNotIn("cofrentes", json.dumps(meta, ensure_ascii=False).lower())
        self.assertNotIn("cofrentes", " ".join(doc).lower())


if __name__ == "__main__":
    unittest.main()
