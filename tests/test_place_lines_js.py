"""Tooltip lines as rows (DECISIONS A470): web/js/app/placeLines.js writes each row of a places_from file in the page's
language, and Spain's seven files of rows read exactly as the sentences they replaced (run with node; skipped
without it)."""

import hashlib
import json
import subprocess
import unittest

from pipeline.core.paths import ROOT

from lines_js import NODE, ROW_LINES, both, lines, render

DATA = ROOT / "sites" / "es" / "data"
COUNTIES = [{"geoid": "28079", "name": "Madrid"}, {"geoid": "03050", "name": "el Campello"}]

# The last commit whose files held the sentences, and the sha256 of each file of rows that the conversion built from the
# same data (a later build of a file leaves its comparison out: its numbers are no longer that commit's).
SENTENCES_AT = "f9da625585ee37f0fc91599ad076a0fd60f55cb5"
CONVERTED = {
    "hacienda_irpf": "8329fddd79d50fea", "hacienda_municipios": "0406cf6f09e5bcf9", "hacienda_pmp": "b6f12601223c92c5",
    "hacienda_deuda_anos": "f26e6ed22b2ea4cc", "empresas_lugares": "5b74e911a0896291",
    "atencion_primaria_lineas": "396614fb4eba8c3f", "poblacion_1900_municipios": "2870db55aabf0248",
}


def read(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def at_commit(path: str) -> dict | None:
    res = subprocess.run(["git", "show", f"{SENTENCES_AT}:{path}"], cwd=ROOT, capture_output=True, text=True)
    return json.loads(res.stdout) if res.returncode == 0 else None


@unittest.skipUnless(NODE, "node is not installed")
class Templates(unittest.TestCase):
    def test_numbers_in_each_language(self):
        self.assertEqual(both("irpf", ["figures", "Zarzalejo", 12345, 13.7, 2955]),
                         ("Zarzalejo: 12.345 €/decl., 13,7 % de la renta bruta, 2955 decl.",
                          "Zarzalejo: €12,345/return, 13.7% of gross income, 2,955 returns"))

    def test_signs_years_and_months(self):
        es, en = both("firms", ["change", ["industria"], -25])
        self.assertEqual((es, en), ("industria −25", "industry −25"))
        self.assertEqual(both("firms", ["change", ["industria"], 0])[0], "industria 0")
        self.assertEqual(both("firms", ["same", 0.0], first=2023), ("las mismas que en 2023 (0,0 %)",
                                                                   "the same as in 2023 (0.0%)"))
        self.assertEqual(both("firms", ["more", 15601, 5.5], first=2023)[0], "15.601 más que en 2023 (+5,5 %)")
        self.assertEqual(both("pmp", ["days_in", "Jerez de la Frontera", 66.0], month=9),
                         ("Jerez de la Frontera: 66,0 días en septiembre",
                          "Jerez de la Frontera: 66.0 days in September"))

    def test_a_place_is_a_name_or_an_index_into_the_maps_counties(self):
        doc = {"lines": "pmp", "rows": [["days", 0, 3.0], ["days", "Campello, el", 23.0], ["not_sent", 1]],
               "labels": [[0, 1, 2]]}
        self.assertEqual(lines(doc, COUNTIES)[0], ["Madrid: 3,0 días", "Campello, el: 23,0 días",
                                                   "el Campello: no remitió su periodo medio de pago"])

    def test_lists_say_and_as_each_language_does(self):
        # as pipeline/core/lang.py and_list: the Spanish «e» before an i- sound, not before «hie»
        rows = [["zones", ["Ávila Rural", "Illes"]], ["zones", ["A", "Hierro"]], ["zones", ["A", "B", 0]],
                ["zone", ["Z"]]]
        out = render([{"lines": "ap", "rows": rows}], COUNTIES)
        self.assertEqual(out["es"][0], [" · zonas básicas Ávila Rural e Illes", " · zonas básicas A y Hierro",
                                        " · zonas básicas A, B y Madrid", " · zona básica Z"])
        self.assertEqual(out["en"][0][2], " · basic health zones A, B and Madrid")

    def test_parts_of_their_own_an_optional_tail_and_several_parts_in_a_row(self):
        self.assertEqual(both("ap", ["cs", "X"]), ("X: centro de salud", "X: health centre"))
        self.assertEqual(both("ap", ["cs_n", "X", 2, ["clinics", 3]])[0], "X: 2 centros de salud y 3 consultorios")
        self.assertEqual(both("ap", ["to", "X", ["centres", "A", 3], ["near"], None, ["zone", ["Z"]]])[0],
                         "X: consultorio → A (3 centros de salud), menos de 1 km · zona básica Z")
        pairs = [["pair", "P", ["M"]], ["pair", "Q", ["N", "O"]]]
        self.assertEqual(both("ap", ["lone_zone", "X", ["Z"], pairs])[0],
                         "X: consultorio · su zona básica, Z, no tiene centro de salud en el catálogo; por su nombre "
                         "va con la zona P, que tiene centro de salud en M; por su nombre va con la zona Q, que tiene "
                         "centro de salud en N y O")

    def test_a_part_can_open_the_sentence_in_capitals(self):
        row = ["sectors", ["secret", ["industria"]], ["change", ["construccion"], 2066], ["unknown", ["comercio"]],
               ["change", ["servicios"], 11464]]
        self.assertEqual(both("firms", row), (
            "Industria: secreto estadístico; construcción +2066; comercio, transporte y hostelería: sin dato; resto de "
            "servicios +11.464.",
            "Industry: statistical secrecy; construction +2,066; trade, transport and hospitality: no figure; other "
            "services +11,464."))

    def test_a_missing_template_fails(self):
        with self.assertRaises(AssertionError):
            both("pmp", ["no_such_form", "X"])

    def test_the_lens_takes_the_rows_as_its_names(self):
        # ui/lenses.js namesFrom: a file of rows gives the lens its lines and keeps its labels as they are
        doc = {"lines": "pmp", "vars": {"month": 9}, "rows": [["idle", 0]], "labels": [[0], None]}
        script = ("import { setCountry } from './web/js/app/country.js';"
                  "setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);"
                  "const { namesFrom } = await import('./web/js/ui/lenses.js');"
                  f"console.log(JSON.stringify(namesFrom({json.dumps(doc)}, 2, {json.dumps(COUNTIES)})));")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True,
                             check=True)
        self.assertEqual(json.loads(out.stdout), {"names": ["Madrid: sin pagos ni facturas pendientes"],
                                                  "labels": [[0], None]})


@unittest.skipUnless(NODE, "node is not installed")
class SpainsFiles(unittest.TestCase):
    """Every row of the published files, written in both languages, with world.json's counties."""

    @classmethod
    def setUpClass(cls):
        cls.docs = {name: read(name) for name in ROW_LINES}
        out = render(list(cls.docs.values()), read("world")["counties"])
        cls.written = {lang: dict(zip(cls.docs, out[lang])) for lang in out}

    def test_every_row_is_written_whole_in_both_languages(self):
        for name, doc in self.docs.items():
            for lang, written in self.written.items():
                with self.subTest(file=name, lang=lang):
                    got = written[name]
                    self.assertEqual(len(got), len(doc["rows"]))
                    bad = [s for s in got if not s or "{" in s or "undefined" in s or "NaN" in s or "lines." in s]
                    self.assertEqual(bad, [])

    def test_the_english_layer_is_empty(self):
        for name in ROW_LINES:
            with self.subTest(file=name):
                self.assertEqual(json.loads((DATA / f"{name}.en.json").read_text(encoding="utf-8")), {})

    def test_the_lines_read_as_the_sentences_they_replaced(self):
        """Each language's sentences at SENTENCES_AT, character for character, while a file is the one built then."""
        compared = 0
        for name in ROW_LINES:
            digest = hashlib.sha256((DATA / f"{name}.json").read_bytes()).hexdigest()[:16]
            old = at_commit(f"sites/es/data/{name}.json") if digest == CONVERTED[name] else None
            if old is None:
                continue
            english = at_commit(f"sites/es/data/{name}.en.json").get("names", {})
            want = {"es": old["names"], "en": [english.get(str(k), s) for k, s in enumerate(old["names"])]}
            with self.subTest(file=name):
                self.assertEqual(old["labels"], self.docs[name]["labels"])
                for lang in want:
                    self.assertEqual(self.written[lang][name], want[lang], lang)
            compared += 1
        if not compared:
            self.skipTest(f"no file is the one converted from {SENTENCES_AT[:8]}, or git has not that commit")
