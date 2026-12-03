"""Nursery school, ages 0-2: the Ministry of Education's net enrolment rates (sources/es/educabase_escolarizacion.py),
the lens (build/spain_escuela_infantil.py), its expedition card and its Unciv building's Civilopedia lines
(build/spain_unciv_escuela_infantil.py; DECISIONS E568-E571, F234-F235, A268-A269). The tables are synthetic
csv_bdsc and PC-Axis files written here, in the Ministry's dialect."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import game_copy
from pipeline.build import spain_escuela_infantil as E
from pipeline.build import spain_unciv_escuela_infantil as N
from pipeline.build import texts_es
from pipeline.sources.es import educabase_escolarizacion as S
from pipeline.sources.es.ine import read_rows
from pipeline.sources.es.provinces import COMMUNITIES

ROOT = Path(__file__).resolve().parent.parent
CODES = list(COMMUNITIES)
# The places as the Ministry's tables write them, in COMMUNITIES' order, after TOTAL.
LABELS = ["Andalucía", "Aragón", "Asturias, Principado de", "Balears, Illes", "Canarias", "Cantabria",
          "Castilla y León", "Castilla-La Mancha", "Cataluña", "Comunitat Valenciana", "Extremadura", "Galicia",
          "Madrid, Comunidad de", "Murcia, Región de", "Navarra, Comunidad Foral de (2)", "País Vasco", "Rioja, La",
          "Ceuta", "Melilla"]
PERIODS = ["2025-26 (*)", "2024-25", "2015-16", "2014-15"]


def rate(age: str, k: int, period: str) -> float:
    """Community k's synthetic rate (k = -1 for Spain, the mean of the communities'): under one 10 + k/2, one 40 + k,
    two 60 + k, 0-2 their mean; ten points less in 2015-16 and earlier."""
    if k < 0:
        return round(sum(rate(age, j, period) for j in range(len(CODES))) / len(CODES), 1)
    drop = 10 if period[:4] < "2020" else 0
    singles = {"lt1": 10 + k / 2, "1": 40 + k, "2": 60 + k}
    v = singles[age] if age in singles else sum(singles.values()) / 3
    return round(v - drop, 1)


def es_num(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def table(age: str) -> str:
    """A table's csv_bdsc text: BOM, ';', decimal comma, '..' for the avance year of each sex."""
    lines = ["Sexo;Comunidad autónoma;periodo;Total"]
    for sex in ("AMBOS SEXOS", "HOMBRES", "MUJERES"):
        for k, label in enumerate(["TOTAL", *LABELS]):
            for p in PERIODS:
                v = rate(age, k - 1, p)
                cell = ".." if sex != "AMBOS SEXOS" and p.endswith("(*)") else es_num(v)
                lines.append(f"{sex};{label};{p};{cell}")
    return "﻿" + "\r\n".join(lines) + "\r\n"


PX = ('AXIS-VERSION="2006";\r\nTITLE="5. Tasa neta de escolaridad 0-2 años (1)(3)";\r\n'
      'NOTE="1) Se refiere al alumnado escolarizado en centros autorizados por las  Admini"\r\n'
      '"straciones Educativas. Comprende E. Infantil y E. Especial de  estas edades. "\r\n'
      '"     # 2) A partir del curso 2009-2010 se produce en esta CA un cambio de  cr"\r\n'
      '"iterio en el tratamiento de centros de atención a niños de 0-3 años  no depen"\r\n'
      '"dientes de la Administración educativa.      # 3) Datos actualizados desde el"\r\n'
      '" curso 2012-2013 hasta la actualidad  con la revisión intercensal de població"\r\n'
      '"n del INE a 1 de enero de cada  año (Estadística Continua de población).     "\r\n'
      '" # *) Datos avance. \'\'..\'\' Datos no disponibles.";\r\nDECIMALS=1;\r\n')


def process(edits: dict | None = None, px: str = PX) -> dict:
    """The source's process() over the synthetic files, each table's text changed by edits {age: function}."""
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d)
        for age, t in S.TABLES.items():
            text = table(age)
            if edits and age in edits:
                changed = edits[age](text)
                assert changed != text, age
                text = changed
            (raw / f"{t}.csv").write_text(text, encoding="utf-8")
            (raw / f"{t}.px").write_bytes(px.encode("iso-8859-15"))
        with mock.patch.object(S.EducabaseEscolarizacion, "raw_dir", new_callable=mock.PropertyMock,
                               return_value=raw):
            return S.EducabaseEscolarizacion().process()


def interim() -> dict:
    return {k: v for k, v in process().items() if not k.startswith("_") and k != "vintage"}


def replace_row(starts: str, new_value: str):
    """An edit of the first row starting with `starts`: its value becomes `new_value`."""
    def edit(text: str) -> str:
        lines = text.split("\r\n")
        k = next(k for k, line in enumerate(lines) if line.startswith(starts))
        lines[k] = lines[k].rsplit(";", 1)[0] + ";" + new_value
        return "\r\n".join(lines)
    return edit


# Hexes: Sevilla (Andalucía), Madrid, Ceuta, the sea, Melilla, Sevilla again.
WORLD = {"states": ["41", "28", "51", "52"], "owner": [0, 1, 2, -1, 3, 0]}


class SourceTest(unittest.TestCase):
    def test_the_dialect(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.csv"
            path.write_text(table("0_2"), encoding="utf-8")
            rows = read_rows(path)
        self.assertEqual(rows[0], ["AMBOS SEXOS", "TOTAL", "2025-26 (*)", es_num(rate("0_2", -1, "2025-26"))])
        places, avance = S.read_table(rows)
        self.assertEqual(avance, {"2025-26"})
        self.assertEqual(places["15"]["2015-16"], rate("0_2", 14, "2015-16"))  # Navarra's "(2)" suffix stripped
        self.assertEqual(places["08"]["2025-26"], 42.5)  # "Castilla-La Mancha" is INE's "Castilla - La Mancha"
        self.assertEqual(S.place_code("TOTAL"), "nation")
        self.assertEqual(S.period("2024-25"), ("2024-25", False))
        with self.assertRaisesRegex(RuntimeError, "unknown community"):
            S.place_code("Atlántida")
        with self.assertRaisesRegex(RuntimeError, "unknown period"):
            S.period("2025")

    def test_only_both_sexes_and_a_missing_value_is_none(self):
        text = replace_row("AMBOS SEXOS;Galicia;2014-15", "..")(table("lt1"))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.csv"
            path.write_text(text, encoding="utf-8")
            places, _ = S.read_table(read_rows(path))
        self.assertIsNone(places["12"]["2014-15"])
        self.assertEqual(places["12"]["2025-26"], rate("lt1", 11, "2025-26"))  # HOMBRES' ".." is not read

    def test_the_notes_word_for_word(self):
        notes = S.px_notes(PX)
        self.assertEqual(notes["1"], "Se refiere al alumnado escolarizado en centros autorizados por las "
                                     "Administraciones Educativas. Comprende E. Infantil y E. Especial de estas edades.")
        self.assertTrue(notes["2"].startswith("A partir del curso 2009-2010 se produce en esta CA un cambio de criterio"))
        self.assertIn("revisión intercensal de población del INE", notes["3"])
        self.assertEqual(notes["*"], "Datos avance. '..' Datos no disponibles.")
        self.assertEqual(S.px_notes("AXIS-VERSION=\"2006\";"), {})

    def test_the_interim_has_the_documented_shape(self):
        out = process()
        self.assertEqual(out["vintage"], "curso 2025-26 (avance)")
        self.assertEqual(texts_es.vintage(out["vintage"]), {"es": "curso 2025-26 (avance)",
                                                            "en": "school year 2025-26 (provisional)"})
        self.assertEqual(sorted(out["_files"]), sorted(f"{t}.{x}" for t in S.TABLES.values() for x in ("csv", "px")))
        self.assertEqual((out["latest"], out["avance"], out["years"]), ("2025-26", True, ["2014-15", "2015-16",
                                                                                          "2024-25", "2025-26"]))
        self.assertEqual(set(out["ages"]), {"lt1", "1", "2", "0_2"})
        self.assertEqual(sorted(out["ages"]["0_2"]["communities"]), CODES)
        self.assertEqual(out["ages"]["2"]["communities"]["12"], {p.split()[0]: rate("2", 11, p) for p in PERIODS})
        self.assertEqual(out["ages"]["0_2"]["nation"]["2025-26"], rate("0_2", -1, "2025-26"))
        self.assertEqual(out["tables"]["0_2"]["csv"], S.csv_url("escolar_05"))
        self.assertTrue(out["tables"]["0_2"]["px"].endswith("/px/no-universitaria/alumnado/matriculado/series/"
                                                            "gen-escolar/l0/escolar_05.px?nocab=1"))
        self.assertIn("1", out["notes"])

    def test_a_final_latest_year_is_no_avance(self):
        out = process({age: (lambda t: t.replace(" (*)", "")) for age in S.TABLES})
        self.assertFalse(out["avance"])
        self.assertEqual(out["vintage"], "curso 2025-26")


class ValidationTest(unittest.TestCase):
    def fails(self, edits: dict, message: str, px: str = PX):
        with self.assertRaisesRegex(RuntimeError, message):
            process(edits, px)

    def test_a_missing_place_fails(self):
        self.fails({"1": lambda t: "\r\n".join(l for l in t.split("\r\n") if ";Ceuta;" not in l)}, "missing or unknown")

    def test_different_latest_years_fail(self):
        self.fails({"2": lambda t: t.replace("2025-26 (*)", "2023-24")}, "end in different years")

    def test_disagreeing_avance_flags_fail(self):
        self.fails({"lt1": lambda t: t.replace(" (*)", "")}, "disagree on whether 2025-26 is an avance")

    def test_an_avance_that_is_not_the_latest_year_fails(self):
        self.fails({"0_2": lambda t: t.replace("2014-15", "2014-15 (*)")}, "an avance year that is not the latest")

    def test_a_missing_latest_value_fails(self):
        self.fails({"0_2": replace_row("AMBOS SEXOS;Galicia;2025-26", "..")}, "Galicia|12 2025-26 is None")

    def test_a_rate_beyond_110_fails(self):
        self.fails({"2": replace_row("AMBOS SEXOS;Cantabria;2025-26", "140,0")}, r"06 2025-26 is 140.0")

    def test_a_0_2_rate_outside_its_ages_fails(self):
        self.fails({"0_2": replace_row("AMBOS SEXOS;Aragón;2015-16", "70,0")}, "02 2015-16 0-2 rate 70.0 outside")

    def test_spain_outside_its_communities_fails(self):
        both = lambda v: replace_row("AMBOS SEXOS;TOTAL;2025-26", v)
        self.fails({"0_2": both("5,0"), "lt1": both("1,0"), "1": both("5,0"), "2": both("9,0")},
                   "Spain's 2025-26 0-2 rate 5.0 outside")

    def test_a_note_without_the_quoted_scope_fails(self):
        self.fails({}, "no longer says", px=PX.replace("autorizados", "inscritos"))


class LensTest(unittest.TestCase):
    def setUp(self):
        self.data = interim()
        self.lens, self.places = E.lens(WORLD, self.data)

    def test_a_neutral_community_lens_in_knowledge(self):
        l = self.lens
        self.assertEqual((l["id"], l["group"], l["format"], l["higher_is"], l["domain"], l["source"], l["values_by"],
                          l["places_from"], l["emoji"]),
                         ("escuela_infantil", "knowledge", "pct", "neutral", [0.2, 0.7], "educabase_escolarizacion",
                          "state", "escuela_infantil", "🧸"))
        self.assertEqual(l["heading"], {"es": "Escuela infantil, 0-2 años · curso 2025-26 (avance)",
                                        "en": "Nursery school, ages 0–2 · school year 2025-26 (provisional)"})
        self.assertEqual(len(l["ramp"]), 6)
        self.assertEqual(l["decimals"], 1)  # the published rate, so the tooltip's value is the exact one

    def test_each_hex_carries_its_communitys_share(self):
        share = lambda k: round(rate("0_2", k, "2025-26") / 100, 3)
        self.assertEqual(self.lens["values"], [share(0), share(12), share(17), None, share(18), share(0)])
        self.assertEqual(self.places["labels"], [[0], [12], [17], None, [18], [0]])
        self.assertEqual(self.lens["escolarizacion"]["communities"]["13"], rate("0_2", 12, "2025-26"))

    def test_national_and_units(self):
        spain = rate("0_2", -1, "2025-26")
        self.assertEqual((self.lens["national"], self.lens["national_basis"]), (round(spain / 100, 3), "source"))
        u = self.lens["units"]
        self.assertEqual(u["level"], "community")
        self.assertEqual(sorted(u["values"]), CODES)
        self.assertEqual(u["values"]["12"], round(rate("0_2", 11, "2025-26") / 100, 3))

    def test_the_tooltip_lines(self):
        names = self.places["names"]
        self.assertEqual(len(names), len(CODES))
        self.assertEqual(names[11]["es"], "Galicia · menos de 1 año 15,5 % · con 1 año 51,0 % · con 2 años 71,0 % · "
                                          "0 a 2 años en 2015-16: 35,8 %")
        self.assertEqual(names[11]["en"], "Galicia · under one 15.5% · aged one 51.0% · aged two 71.0% · aged 0–2 in "
                                          "2015-16: 35.8%")
        self.assertNotIn("45,8", names[11]["es"])  # the latest 0-2 rate is the lens value, not repeated
        self.assertNotIn("avance", names[11]["es"])  # the heading says it, once

    def test_the_note_and_description(self):
        for lang, words in (("es", "un niño en una guardería sin esa autorización o cuidado en casa cuenta como no "
                                   "escolarizado"),
                            ("en", "a child in an unauthorised nursery or cared for at home counts as not enrolled")):
            self.assertIn(words, self.lens["note"][lang])
            self.assertIn(words, self.lens["description"][lang])
        d = self.lens["description"]
        self.assertIn("«se refiere al alumnado escolarizado en centros autorizados por las Administraciones "
                      "Educativas»", d["es"])
        self.assertIn("serie intercensal del INE", d["es"])
        self.assertIn("son un avance y el Ministerio las revisará", d["es"])
        self.assertIn("Navarra cambió en el curso 2009-10", d["es"])
        self.assertIn("antes de los años que muestra la ficha", d["es"])
        self.assertIn("Los colores van del 20 al 70 %, una convención nuestra", d["es"])
        self.assertIn("en el curso 2025-26 (tasa neta", d["es"])  # no «(avance) (tasa…»: the next sentences say it
        for lang in ("es", "en"):
            self.assertIsNone(re.search(r"[.;:][^\s\d»”)]", d[lang]), d[lang])
            self.assertNotIn("  ", d[lang])
            for word in ("mejor", "peor", "better", "worse", "porque", "because"):
                self.assertNotIn(word, d[lang].lower())  # no ranking, no causes

    def test_years_before(self):
        self.assertEqual(E.years_before("2025-26"), "2015-16")
        self.assertEqual(E.years_before("2009-10"), "1999-00")

    def test_a_zero_in_a_year_it_shows_fails(self):
        # the Ministry's older series give 0.0 for years a community did not report (Galicia's 0-2 rate until 2001-02)
        for age, year in (("0_2", "2015-16"), ("lt1", "2025-26")):
            data = json.loads(json.dumps(self.data))
            data["ages"][age]["communities"]["12"][year] = 0.0
            with self.assertRaisesRegex(RuntimeError, rf"12 {year} \({age}\)"):
                E.lens(WORLD, data)
        data = json.loads(json.dumps(self.data))
        data["ages"]["0_2"]["communities"]["12"]["2014-15"] = 0.0  # a year nothing shows: kept as published
        E.lens(WORLD, data)


class CheckTest(unittest.TestCase):
    def run_check(self, lens: dict | None, places: dict | None) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            (web / "world.json").write_text(json.dumps({"states": [{"fips": s} for s in WORLD["states"]],
                                                        "owner": WORLD["owner"]}))
            (web / "lenses.json").write_text(json.dumps({"lenses": [lens] if lens else []}))
            if places is not None:
                (web / f"{E.FILE}.json").write_text(json.dumps(places))
            return E.check(web)

    def built(self) -> tuple[dict, dict]:
        lens, places = E.lens(WORLD, interim())
        lens = json.loads(json.dumps(lens))
        lens["values"] = [lens["values"][WORLD["owner"].index(s)] for s in range(len(WORLD["states"]))]  # by state
        return lens, json.loads(json.dumps(places))

    def test_the_built_lens_passes(self):
        out = self.run_check(*self.built())
        self.assertEqual([lv for lv, _ in out], ["PASS"], out)

    def test_a_tampered_province_fails(self):
        lens, places = self.built()
        lens["values"][1] = 0.9
        out = self.run_check(lens, places)
        self.assertTrue(any(lv == "FAIL" and "not their community's rate" in m for lv, m in out), out)

    def test_a_national_that_is_not_the_total_row_fails(self):
        lens, places = self.built()
        lens["national"] = 0.4
        self.assertIn("FAIL", [lv for lv, _ in self.run_check(lens, places)])

    def test_a_missing_lens_or_file_fails(self):
        lens, places = self.built()
        self.assertEqual(self.run_check(None, places)[0][0], "FAIL")
        self.assertTrue(any("no escuela_infantil.json" in m for _, m in self.run_check(lens, None)))
        self.assertTrue(any("no line for each" in m for _, m in self.run_check(lens, {**places, "names": ["x"]})))

    def test_nothing_to_check_on_the_us_map(self):
        self.assertEqual(E.check(Path("/nonexistent")), [])


class CopyTest(unittest.TestCase):
    """The Unciv building's Civilopedia lines and the expedition card's sentence, under the game-writing rules."""

    @classmethod
    def setUpClass(cls):
        cls.data = interim()
        cls.summary = N.summary(cls.data)
        cls.lens, _ = E.lens(WORLD, cls.data)

    # The Civilopedia's age phrases: a definition, not a figure. «Con 2 años» stays out of game_copy.UNIT_PHRASES,
    # which every text of the project goes through.
    AGES = {"es": (r"\bde 0 a 2 años\b", r"^Con 2 años va\b"), "en": (r"\baged 0 to 2\b", r"^At age 2, ")}

    @classmethod
    def without_ages(cls, text: str, lang: str) -> str:
        """The text without its age phrases ("de 0 a 2 años", "Con 2 años va")."""
        for p in cls.AGES[lang]:
            text = re.sub(p, " ", text)
        return text

    def test_con_2_anos_still_counts_elsewhere(self):
        self.assertIn("2 numbers", game_copy.web_problems("Llegó con 2 años de retraso, el 5 % de las obras.", "es"))
        self.assertIn("2 numbers", game_copy.web_problems("It came at age 2 for 5% of them.", "en"))
        self.assertEqual(game_copy.web_problems("Va el 50 % de los niños de 0 a 2 años.", "es"), [])

    def test_the_summary_figures_are_the_lenses(self):
        s, e = self.summary, self.lens["escolarizacion"]
        self.assertEqual((s["year"], s["avance"], s["nation_0_2"]), (e["year"], e["avance"], e["nation"]))
        self.assertEqual(s["top"], {"code": "19", "value": max(e["communities"].values())})
        self.assertEqual(s["age_2"], self.data["ages"]["2"]["nation"]["2025-26"])
        self.assertEqual(round(s["nation_0_2"] / 100, 3), self.lens["national"])

    def test_the_lines_say_the_rounded_figures(self):
        p = self.summary["pedia"]
        s = self.summary
        for lang in ("es", "en"):
            self.assertIn(N.close_words(s["nation_0_2"], lang), p[0][lang])
            self.assertIn(N.close_words(s["age_2"], lang), p[1][lang])
            self.assertIn(N.close_words(s["age_lt1"], lang, feminine=False), p[2][lang])
            self.assertIn(N.close_pct(s["top"]["value"], lang), p[3][lang])
        self.assertIn("Melilla", p[3]["es"])
        self.assertIn("convención del juego", p[4]["es"])
        self.assertEqual(p[5]["es"], "Pide Teoría científica, como la Escuela Pública.")  # no reason: a convention
        self.assertIn("cuenta como no escolarizado", p[6]["es"])
        self.assertIn("counts as not enrolled", p[6]["en"])
        self.assertEqual(p[N.SOURCE_LINE]["es"], "Cifras del Ministerio de Educación, Formación Profesional y Deportes "
                                                 "para el curso 2025-26, avance, de la Estadística de las Enseñanzas "
                                                 "no universitarias.")
        self.assertIn("school year 2025-26, provisional, from the", p[N.SOURCE_LINE]["en"])

    @staticmethod
    def implied(text: str) -> float:
        """The percentage a rounded figure says: "más del 76 %" → 76, "tres de cada cuatro" → 75."""
        if m := re.search(r"(\d+(?:[.,]\d)?) ?%", text):
            return float(m.group(1).replace(",", "."))
        words = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10}
        if m := re.search(r"(?:uno|una) de cada (\w+)", text):
            return 100 / words[m.group(1)]
        return {"la mitad": 50.0}[re.search(r"la mitad", text).group()]

    def test_every_figure_is_within_max_points_of_its_rate(self):
        # «Con 2 años va casi el 80 %» for 76.4 overstated it; real figures and a spread of synthetic ones
        cases = [self.summary, N.summary(json.loads((ROOT / "data" / "interim" / "es" /
                                                     "educabase_escolarizacion.json").read_text())["data"])] \
            if (ROOT / "data" / "interim" / "es" / "educabase_escolarizacion.json").exists() else [self.summary]
        for rate in (76.4, 86.0, 71.3, 64.9, 55.5, 47.2, 30.8, 24.0, 17.4, 11.9):
            fake = {**self.summary, "nation_0_2": rate, "age_2": rate, "age_lt1": rate, "top": {"code": "12", "value": rate}}
            cases.append({**fake, "pedia": N.pedia(fake)})
        for s in cases:
            for k, rate in ((0, s["nation_0_2"]), (1, s["age_2"]), (2, s["age_lt1"]), (3, s["top"]["value"])):
                said = self.implied(s["pedia"][k]["es"])
                self.assertLessEqual(abs(said - rate), N.MAX_POINTS, (s["pedia"][k]["es"], rate))

    def test_every_civilopedia_line_passes_the_popup_rules(self):
        for k, line in enumerate(self.summary["pedia"]):
            if k == N.SOURCE_LINE:
                continue  # the citation: the statistic's name and its school year
            for lang in ("es", "en"):
                self.assertEqual(game_copy.popup_problems(self.without_ages(line[lang], lang), lang), [],
                                 (k, lang, line[lang]))
                self.assertNotIn("«", line[lang])  # Unciv draws « and » as colour markup

    def test_the_expedition_sentence_passes_the_web_rules(self):
        top = max(self.lens["escolarizacion"]["communities"].values()) / 100
        for lang, path in (("es", "web/js/i18n/es/expedicion.js"), ("en", "web/js/i18n/en/expedicion.js")):
            text = (ROOT / path).read_text(encoding="utf-8")
            template = re.search(r'"expedicion\.say\.escuela_infantil\.max": "([^"]+)"', text).group(1)
            fig = game_copy.rounded_pct(top, lang)
            sentence = template.format(place="Melilla", fig=fig, of="de España" if lang == "es" else "in Spain")
            self.assertEqual(game_copy.web_problems(sentence, lang), [], sentence)
            self.assertIn(fig, sentence)


if __name__ == "__main__":
    unittest.main()
