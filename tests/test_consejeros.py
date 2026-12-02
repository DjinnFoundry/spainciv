"""The advisors' voices (pipeline/build/spain_consejeros.py, consejeros_es.py, consejeros_frases.py; DECISIONS
A121-A124, E346-E356): the roster against the curated file, the real quotes shown verbatim, the rules every template
keeps, how a template is said on a small fixture, and, on Spain's built data, each line's figure recomputed here by a
second, plain implementation."""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pipeline.build import builders_for
from pipeline.build import consejeros_es as C
from pipeline.build import spain_consejeros as B
from pipeline.build.consejeros_frases import TEMPLATES
from pipeline.core.lang import split, tr
from pipeline.core.paths import ROOT
from pipeline.core.store import read_web

DATA = ROOT / "sites" / "es" / "data"
LANGS = ("es", "en")
RAW = json.loads(C.PICKS.read_text(encoding="utf-8"))
PICKS = C.load_picks()
BY_ID = {c["id"]: (m["key"], c) for m in PICKS["ministries"] for c in m["characters"]}


def raw(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class RosterTest(unittest.TestCase):
    def test_roster_is_the_curated_file(self):
        want = {c["id"]: m["key"] for m in RAW["ministries"] for c in m["characters"]}
        self.assertEqual(len(want), 49)
        self.assertEqual({cid: key for cid, (key, _) in BY_ID.items()}, want)
        self.assertEqual(set(C.CHARACTERS), set(want))
        self.assertEqual(set(TEMPLATES), set(want))
        self.assertEqual(set(C.MINISTRIES), {m["key"] for m in RAW["ministries"]})

    def test_four_or_five_per_ministry_and_as_many_lines_each(self):
        for m in PICKS["ministries"]:
            self.assertIn(len(m["characters"]), (4, 5), m["key"])
            counts = {len(TEMPLATES[c["id"]]) for c in m["characters"]}
            self.assertEqual(len(counts), 1, f"{m['key']}: every character keeps as many lines as the one with fewest")
            self.assertGreaterEqual(counts.pop(), B.MIN_LINES, m["key"])

    def test_every_ministry_maps_to_a_panel(self):
        for key, (panel, section) in C.MINISTRIES.items():
            self.assertIn(panel, C.PANELS)
            self.assertEqual(section, "hacienda" if key == "hacienda" else None)


class QuoteTest(unittest.TestCase):
    def test_each_shown_quote_is_verbatim(self):
        for cid, (_, c) in BY_ID.items():
            ch = C.CHARACTERS[cid]
            q = C.quote_doc(c, ch)
            if not c["quote_es"]:
                self.assertIsNone(q, cid)
                continue
            self.assertIn(q["text"]["es"], c["quote_es"], cid)
            self.assertIn(q["text"]["en"], c["quote_en"], cid)
            self.assertIn(q["original"], c["quote_es"], cid)
            self.assertEqual(q["url"], c["quote_url"], cid)
            self.assertEqual(q["original_lang"], ch.lang)
            if ch.lang != "es":
                self.assertEqual(f"{q['original']} — {q['text']['es']}", c["quote_es"], cid)
            else:
                self.assertEqual(q["original"], q["text"]["es"], cid)

    def test_quotes_in_other_languages(self):
        self.assertEqual({cid for cid, ch in C.CHARACTERS.items() if ch.lang != "es"},
                         {"rosalia-de-castro", "ramon-muntaner", "egeria"})
        self.assertEqual(C.CHARACTERS["rosalia-de-castro"].lang, "gl")
        self.assertEqual(C.CHARACTERS["ramon-muntaner"].lang, "ca")
        self.assertEqual(C.CHARACTERS["egeria"].lang, "la")

    def test_translators_follow_the_roster_notes(self):
        for cid, (_, c) in BY_ID.items():
            ch, note = C.CHARACTERS[cid], c["quote_en_note"]
            if not c["quote_es"]:
                continue
            if note.startswith("traducción publicada"):
                self.assertIsNotNone(ch.translator, cid)
                name, year = ch.translator
                self.assertIn(name.split()[-1], note, cid)
                self.assertIn(str(year), note, cid)
            else:
                self.assertEqual(note, "traducción propia", cid)
                self.assertIsNone(ch.translator, cid)

    def test_bernarda_alba_says_one_sentence(self):
        q = C.quote_doc(BY_ID["bernarda-alba"][1], C.CHARACTERS["bernarda-alba"])
        for lang in LANGS:
            self.assertEqual(len(re.findall(r"[.!?]", q["text"][lang])), 1, q["text"][lang])

    def test_ejercito_quotes_merge_only_when_complete_and_verified(self):
        extra = {e["id"]: e for e in json.loads(C.EJERCITO.read_text(encoding="utf-8"))}
        for cid in ("maria-pita", "gran-capitan"):
            self.assertTrue(extra[cid]["confidence"].startswith("High"), cid)
            self.assertEqual(BY_ID[cid][1]["quote_es"], extra[cid]["quote_es"])
            self.assertEqual(BY_ID[cid][1]["quote_url"], extra[cid]["quote_url"])
            self.assertIsNotNone(C.CHARACTERS[cid].cited_in, cid)
        # Agustina's memorial phrase: its own research rated it Medium and asked for a check against a scholarly
        # transcription before publishing, so she speaks her lines without a quote.
        self.assertTrue(extra["agustina-de-aragon"]["confidence"].startswith("Medium"))
        self.assertEqual(BY_ID["agustina-de-aragon"][1]["quote_es"], "")
        self.assertIsNone(C.quote_doc(BY_ID["agustina-de-aragon"][1], C.CHARACTERS["agustina-de-aragon"]))
        self.assertIsNone(C.ejercito_quote(None))
        self.assertIsNone(C.ejercito_quote({**extra["maria-pita"], "quote_url": ""}))
        self.assertIsNone(C.ejercito_quote({**extra["maria-pita"], "found": False}))
        self.assertIsNone(C.ejercito_quote({**extra["maria-pita"], "confidence": "Medium. Check it first."}))
        self.assertIsNone(C.ejercito_quote({**extra["maria-pita"], "confidence": ""}))

    def test_our_labels_of_documents_have_their_english(self):
        """A work we name ourselves (a will, a petition, a letter) is a label in both languages; a published title keeps
        its Spanish in English, between “”, or its established English title (E353)."""
        for cid, ch in C.CHARACTERS.items():
            if ch.work is None:
                continue
            self.assertEqual(set(ch.work), set(LANGS), cid)
            es, en = ch.work["es"], ch.work["en"]
            self.assertTrue(en == f"“{es}”" or en != es, f"{cid}: {en}")
        self.assertEqual(C.CHARACTERS["isabel-la-catolica"].work["en"], "Will of Isabella the Catholic")

    def test_a_character_without_a_quote_gets_none(self):
        c = {**BY_ID["sancho-panza"][1], "quote_es": "", "quote_en": "", "quote_url": ""}
        self.assertIsNone(C.quote_doc(c, C.CHARACTERS["sancho-panza"]))

    def test_marks_round_a_whole_quote_go(self):
        self.assertEqual(C.bare("«El día del juicio me pagaréis»."), "El día del juicio me pagaréis")
        self.assertEqual(C.bare('"Can\'t you see?" she replied. "An egg."'), '"Can\'t you see?" she replied. "An egg."')
        self.assertEqual(C.bare("Desnudo nací."), "Desnudo nací.")

    def test_second_hand_quotes_say_where_they_were_read(self):
        for cid in ("martin-de-azpilcueta", "fausto-elhuyar", "cerda", "torres-quevedo", "pardo-bazan", "arturo-soria",
                    "elcano", "marques-de-salamanca"):
            self.assertIsNotNone(C.CHARACTERS[cid].cited_in, cid)
        self.assertIn("Alvarado (2018)", C.CHARACTERS["marques-de-salamanca"].cited_in["es"])


class TemplateRulesTest(unittest.TestCase):
    def test_every_template_keeps_the_rules(self):
        problems = []
        for cid, ts in TEMPLATES.items():
            c = BY_ID[cid][1]
            for t in ts:
                problems += C.template_problems(cid, t, (c["quote_es"], c["quote_en"]) if c["quote_es"] else None)
        self.assertEqual(problems, [])

    def test_the_rules_catch_what_they_should(self):
        q = ("Desnudo nací, desnudo me hallo: ni pierdo ni gano", "Naked I was born, naked I find myself")
        cases = {
            "slots differ": C.T("{lugar}: {valor}", "{lugar}", "prov.rent"),
            "missing slots": C.T("España: {valor}", "Spain: {valor}", "prov.rent"),
            "not allowed": C.T("{valor} en {lugar} {otro_lugar}", "{valor} in {lugar} {otro_lugar}", "prov.rent"),
            "banned words in es": C.T("{lugar}, la peor: {valor}", "{lugar}: {valor}", "prov.rent"),
            "banned words in en": C.T("{lugar}: {valor}", "{lugar}, the worst: {valor}", "prov.rent"),
            "politics": C.T("{lugar}: {valor}, dice el Gobierno", "{lugar}: {valor}", "prov.rent"),
            "quotation marks": C.T("«{lugar}»: {valor}", "{lugar}: {valor}", "prov.rent"),
            "shares": C.T("Desnudo nací, desnudo me hallo en {lugar}: {valor}", "{lugar}: {valor}", "prov.rent"),
            "does not allow": C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.unemployment", "max"),
            "counts a part": C.T("En España, {lugar} tiene {valor} catedrales", "In Spain, {lugar} has {valor} cathedrals",
                                 "prov.cathedrals"),
            "unknown measure": C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.science"),
        }
        for want, t in cases.items():
            got = C.template_problems("x", t, q)
            self.assertTrue(any(want in p for p in got), f"{want}: {got}")
        self.assertTrue(C.denied("prov.municipal_debt", "max"))
        self.assertFalse(C.denied("nat.lens.municipal_debt", "national"), "municipal debt as Spain's figure is allowed")
        self.assertTrue(C.denied("nat.lens.crime", "national"))
        self.assertFalse(C.denied("prov.rent", "max"))

    def test_every_measure_is_said_by_a_template(self):
        used = {t.measure for ts in TEMPLATES.values() for t in ts}
        self.assertEqual(sorted(set(C.MEASURES) - used), [], "a measure no line says")

    def test_direction_rule(self):
        self.assertEqual(C.allowed_ops(C.MEASURES["prov.unemployment"]), {"min", "rank"})
        self.assertEqual(C.allowed_ops(C.MEASURES["prov.income"]), {"max", "rank"})
        self.assertEqual(C.allowed_ops(C.MEASURES["prov.rent"]), {"max", "min", "rank"})
        self.assertEqual(C.allowed_ops(C.MEASURES["nat.jobs.arts"]), {"national"})

    def test_banned_words_are_whole_words(self):
        self.assertEqual(C.words_hit("Badajoz y Malpartida", C.BANNED_EN + C.BANNED_ES), [])
        self.assertEqual(C.words_hit("the worst place", C.BANNED_EN), ["worst"])
        self.assertEqual(C.words_hit("PP y PSOE", C.POLITICS), ["PSOE", "PP"])
        self.assertEqual(C.words_hit("app y pepe", C.POLITICS), [])

    def test_formats_and_ordinals(self):
        self.assertEqual(C.fmt_value("pct1", 0.2281), tr("22,8 %", "22.8%"))
        self.assertEqual(C.fmt_value("signed1", -0.016), tr("−1,6 %", "−1.6%"))
        self.assertEqual(C.fmt_value("eur", 44650.2), tr("44.650 €", "€44,650"))
        self.assertEqual(C.fmt_value("int", 2940), tr("2940", "2,940"))
        self.assertEqual(C.fmt_value("mtons", 40642.9), tr("40,6", "40.6"))
        self.assertEqual([C.ordinal(n, "en") for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)],
                         ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"])
        self.assertEqual((C.ordinal(3, "es"), C.ordinal(3, "es", "m")), ("3.ª", "3.º"))


def fixture(**over):
    """Five provinces (and Ceuta), Spain's figures and one source: enough to say a template."""
    def state(i, fips, name, rent, unemp, agri=10):
        return {"fips": fips, "abbr": name[:2].upper(), "name": name, "median_rent": rent, "unemployment": unemp,
                "jobs": {"agriculture": agri}, "employed": 100, "land": {}, "yields": {}}
    states = [state(0, "01", "Uno", 500, 0.10, 12), state(1, "02", "Dos", 700, 0.08, 8), state(2, "03", "Tres", 700, 0.12, 5),
              state(3, "04", "Cuatro", 300, 0.08, 3), state(4, "05", "Cinco", None, 0.20, 2),
              state(5, "51", "Ceuta", 900, 0.05, 1)]
    I = SimpleNamespace(
        states=states, state_cell={i: 100 + i for i in range(len(states))}, cities=[],
        nation={"nation": {"median_rent": 620, "unemployment": 0.115, "jobs": {"agriculture": 41, "arts": 23}, "employed": 1000,
                           "growth_years": [2021, 2025]}, "year": 2025},
        lens={}, sources={"serpavi": {"id": "serpavi", "vintage": tr("SERPAVI, 2024", "SERPAVI, 2024")},
                          "ine_censo_actividad": {"id": "ine_censo_actividad", "vintage": "Censo, 1 de enero de 2024"},
                          "ine_censo_ocupados": {"id": "ine_censo_ocupados", "vintage": "Censo, 2024"},
                          "corine": {"id": "corine", "vintage": "CORINE Land Cover 2018"},
                          "aeat_irpf_municipios": {"id": "aeat_irpf_municipios", "vintage": "AEAT, IRPF 2023"}})
    I.vintage = lambda s: I.sources[s]["vintage"]
    for k, v in over.items():
        setattr(I, k, v)
    return I


class ResolveTest(unittest.TestCase):
    def say(self, t, I=None):
        return B.resolve_line(I or fixture(), "x", 1, t)

    def test_max_ties_two_and_names_both(self):
        line = self.say(C.T("En {lugar}, {valor}, según {fuente} ({año}).", "In {lugar}, {valor}, says {fuente} ({año}).",
                            "prov.rent"))
        self.assertEqual(line["text"], tr("En Dos y Tres, 700 €, según el SERPAVI (2024).",
                                          "In Dos and Tres, €700, says SERPAVI (2024)."))
        self.assertEqual(line["value"], 700)
        self.assertEqual(line["place"], {"states": [1, 2], "cells": [], "cell": 101})
        self.assertEqual((line["year"], line["source"], line["op"], line["level"]), (2024, "serpavi", "max", "province"))
        self.assertIn("2024", str(fixture().vintage("serpavi")["es"]))

    def test_ceuta_is_neither_named_nor_counted_and_the_line_says_so(self):
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.rent"))  # Ceuta's 900 € is the highest
        self.assertEqual(line["text"]["es"], "Dos y Tres: 700 €")
        self.assertIn("Ceuta", line["caveat"]["es"])
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.rent", "min"))
        self.assertNotIn("Ceuta", line["caveat"]["es"], "Ceuta does not come before the lowest")

    def test_min_rank_and_missing_values(self):
        t = C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.rent", "min")
        self.assertEqual(self.say(t)["text"]["es"], "Cuatro: 300 €")
        line = self.say(C.T("{lugar}, {puesto} de {total}: {valor}", "{lugar}, {puesto} of {total}: {valor}",
                            "prov.rent", "rank", 2))
        self.assertEqual(line["text"], tr("Uno, 2.ª de 4: 500 €", "Uno, 2nd of 4: €500"),
                         "the second figure after the tie; Cinco, without one, and Ceuta do not count")

    def test_rank_of_a_bad_measure_counts_from_the_lowest(self):
        line = self.say(C.T("{lugar}, {puesto}: {valor}", "{lugar}, {puesto}: {valor}", "prov.unemployment", "rank", 2))
        self.assertEqual(line["text"]["es"], "Uno, 2.ª: 10,0 %")

    def test_three_way_tie_is_skipped(self):
        I = fixture()
        for s in I.states[:3]:
            s["median_rent"] = 800
        with self.assertRaises(B.Skip):
            self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.rent"), I)

    def test_national_and_comparison_with_spain(self):
        line = self.say(C.T("España: {valor}", "Spain: {valor}", "nat.jobs.arts", "national"))
        self.assertEqual((line["text"]["en"], line["place"]), ("Spain: 2.3%", None))
        line = self.say(C.T("{lugar}: {valor}, España {otro_valor}", "{lugar}: {valor}, Spain {otro_valor}",
                            "prov.jobs.agriculture", vs="national"))
        self.assertEqual(line["values"], [0.041])
        self.assertIn("4,1 %", line["text"]["es"])

    def test_both_ends(self):
        line = self.say(C.T("{lugar} {valor} / {otro_lugar} {otro_valor}", "{lugar} {valor} / {otro_lugar} {otro_valor}",
                            "prov.rent", vs="min"))
        self.assertEqual(line["text"]["es"], "Dos y Tres 700 € / Cuatro 300 €")
        self.assertEqual(line["values"], [300])

    def test_exclusions_show_their_note(self):
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.jobs.public_admin"),
                        fixture(states=[{**s, "jobs": {"public_admin": 30 if s["fips"] == "51" else i}}
                                        for i, s in enumerate(fixture().states)]))
        self.assertEqual(line["text"]["es"], "Cinco: 4,0 %", "Ceuta, the highest, is left out")
        self.assertIn("Ceuta", line["caveat"]["es"])

    def test_a_declared_note_goes_with_every_line(self):
        I = fixture(hacienda={"budgets": {"provinces": {s["fips"]: {"spending": 100 * i * i, "residents_reporting": i}
                                                        for i, s in enumerate(fixture().states)}}})
        I.sources["conprel_liquidaciones"] = {"vintage": "CONPREL 2024"}
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.spending", "min"), I)
        self.assertIn("sin Uno, cuyos ayuntamientos no salen", line["caveat"]["es"])

    def test_a_year_the_vintage_lacks_is_an_error(self):
        I = fixture()
        I.sources["serpavi"]["vintage"] = "SERPAVI"
        with self.assertRaises(ValueError):
            self.say(C.T("{lugar}: {valor} ({año})", "{lugar}: {valor} ({año})", "prov.rent"), I)

    def test_a_ranking_names_the_places_without_a_figure(self):
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.rent", "min"))
        self.assertIn("sin dato de Cinco", line["caveat"]["es"])
        self.assertIn("no figure for Cinco", line["caveat"]["en"])
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.irpf_share"),
                        fixture(hacienda={"irpf": {"provinces": {"01": {"share": 0.1}, "02": {"share": 0.2}}}}))
        self.assertNotIn("sin dato", line["caveat"]["es"], "a declared note (the foral provinces) says it already")
        self.assertEqual(str(C.missing_note([f"P{i}" for i in range(5)])["es"]), "5 sin dato")

    def test_a_small_share_never_reads_zero(self):
        for m in C.MEASURES.values():
            if m.id.startswith(("prov.land.", "hex.")) and m.id != "hex.solar_ghi":
                self.assertEqual(m.fmt, "pct1", m.id)
        I = fixture(states=[{**s, "land": {"developed": v}} for s, v in zip(fixture().states, (0.4, 0.004, 0.2, 0.0004, 0.1, 0.5))])
        t = C.T("{lugar}, {valor}; {otro_lugar}, {otro_valor}", "{lugar}, {valor}; {otro_lugar}, {otro_valor}",
                "prov.land.developed", vs="min")
        with self.assertRaises(B.Skip):  # Cuatro's 0.04 % would read 0,0 %
            self.say(t, I)
        I.states[3]["land"]["developed"] = 0.0
        self.assertIn("Cuatro, 0,0 %", self.say(t, I)["text"]["es"], "a true zero may read zero")
        self.assertTrue(B.reads_zero(tr("0,0 %", "0.0%")) and B.reads_zero(tr("0 €", "€0")))
        self.assertFalse(B.reads_zero(tr("0,4 %", "0.4%")))

    def test_a_null_year_forbids_the_year_slot(self):
        """PVGIS's date is 2005-2023 and the Global Wind Atlas's a release: a line on them has no {año}."""
        self.assertIsNone(C.MEASURES["hex.solar_ghi"].year(fixture()))
        I = fixture(lens={"solar_ghi": {"values": [1800, 2100], "source": "pvgis_irradiacion"}}, owner=[0, 1])
        I.sources["pvgis_irradiacion"] = {"vintage": "PVGIS 5.3, PVGIS-SARAH3, 2005-2023"}
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "hex.solar_ghi"), I)
        self.assertIsNone(line["year"])
        with self.assertRaises(ValueError):
            self.say(C.T("{lugar}: {valor} ({año})", "{lugar}: {valor} ({año})", "hex.solar_ghi"), I)

    def test_a_hex_of_ceuta_is_a_hex_of_an_autonomous_city(self):
        I = fixture(lens={"forest": {"values": [0.2, 0.9, None], "source": "corine"}}, owner=[0, 5, -1])
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "hex.forest"), I)
        self.assertEqual(line["text"], tr("Un hexágono de la ciudad autónoma de Ceuta: 90,0 %",
                                          "A hex in the autonomous city of Ceuta: 90.0%"))
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "hex.forest", "min"), I)
        self.assertEqual(line["text"]["es"], "Un hexágono de la provincia de Uno: 20,0 %")

    def test_the_ceuta_note_only_when_a_city_would_sit_at_an_end(self):
        I = fixture()
        I.states[5]["unemployment"] = 0.11  # Ceuta in the middle
        self.assertIsNone(self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "prov.unemployment", "min"), I)["caveat"])
        both = C.T("{lugar} {valor} / {otro_lugar} {otro_valor}", "{lugar} {valor} / {otro_lugar} {otro_valor}",
                   "prov.rent", vs="min")
        I = fixture()
        I.states[5]["median_rent"] = 600  # between Cuatro's 300 and Dos's 700
        self.assertNotIn("Ceuta", self.say(both, I)["caveat"]["es"])
        I.states[5]["median_rent"] = 250  # below the lowest end
        self.assertIn("Ceuta", self.say(both, I)["caveat"]["es"])
        I.states[5]["median_rent"] = 900  # above the highest end
        self.assertIn("Ceuta", self.say(both, I)["caveat"]["es"])

    def test_a_comparison_lights_up_every_place_it_names(self):
        line = self.say(C.T("{lugar} {valor} / {otro_lugar} {otro_valor}", "{lugar} {valor} / {otro_lugar} {otro_valor}",
                            "prov.rent", vs="min"))
        self.assertEqual(line["place"]["states"], [1, 2, 3], "Dos and Tres, which tie, and Cuatro")

    def test_an_urban_area_named_otherwise_says_so(self):
        city = {"id": "11020", "name": "Jerez de la Frontera", "full": tr("Área urbana de la Bahía de Cádiz",
                                                                          "La Bahía de Cádiz urban area"),
                "population": 640000, "employed": 100, "jobs": {"public_admin": 12}, "footprint": [7], "cell": 7}
        other = {"id": "1", "name": "Alacant/Alicante", "full": "Área urbana de Alicante-Elche", "population": 760000,
                 "employed": 100, "jobs": {"public_admin": 5}, "footprint": [8], "cell": 8}
        I = fixture(cities=[city, other])
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "city.jobs.public_admin"), I)
        self.assertIn("es la que el Atlas de las Áreas Urbanas llama área urbana de la Bahía de Cádiz", line["caveat"]["es"])
        self.assertIn("calls “La Bahía de Cádiz urban area”", line["caveat"]["en"])
        line = self.say(C.T("{lugar}: {valor}", "{lugar}: {valor}", "city.jobs.public_admin", "min"), I)
        self.assertNotIn("Atlas", line["caveat"]["es"], "Alicante is in its area's name")

    def test_interleave_turns_and_trims(self):
        lines = B.interleave({"a": [1, 2, 3], "b": [4, 5, 6, 7], "c": [8, 9, 10]})
        self.assertEqual(lines, [1, 4, 8, 2, 5, 9, 3, 6, 10])


class BuiltDataTest(unittest.TestCase):
    """Spain's consejeros_<key>.json against the data files they read."""

    @classmethod
    def setUpClass(cls):
        cls.docs = {k: read_web(DATA, f"consejeros_{k}.json", LANGS) for k in B.KEYS}
        cls.states, cls.cities, cls.nation = raw("states.json"), raw("cities.json"), raw("nation.json")["nation"]
        cls.sources = {s["id"]: s for s in raw("sources.json")}
        cls.lenses = {lens["id"]: lens for lens in raw("lenses.json")["lenses"]}
        cls.owner = raw("world.json")["owner"]

    def test_the_files_are_what_the_data_say_today(self):
        docs, skipped = B.resolve(lambda name: read_web(DATA, name, LANGS))
        self.assertEqual(skipped, [])
        for key, doc in docs.items():
            base, over = split(doc, LANGS)
            self.assertEqual((base, over["en"]), (raw(f"consejeros_{key}.json"), raw(f"consejeros_{key}.en.json")),
                             f"{key}: rebuild with python -m pipeline build spain_consejeros --country es")
        self.assertEqual([lvl for lvl, _ in B.check(DATA)], ["PASS"])

    def province_value(self, parts, s):
        fam = parts[1]
        if fam == "jobs":
            return s["jobs"][parts[2]] / s["employed"]
        if fam == "land":
            return s["land"][parts[2]]
        if fam == "energy":
            return (s.get("energy") or {}).get("by_type", {}).get(parts[2], 0)
        if fam == "mil":
            return raw("military.json")["states"][s["abbr"]]["installations" if parts[2] == "installations" else "area_km2"]
        simple = {"population": "population", "growth": "growth", "income": "median_income", "rent": "median_rent",
                  "rent_burden": "rent_burden", "unemployment": "unemployment"}
        if fam in simple:
            return s[simple[fam]]
        if fam == "gdp_pc":
            return s["gdp"] / s["population"]
        h, pmp = raw("hacienda.json"), raw("pmp.json")["provinces"][s["fips"]]
        b = h["budgets"]["provinces"][s["fips"]]
        if fam == "pmp_over":
            return pmp["over_limit"] / (pmp["reporting"] - pmp["no_operations"])
        if fam == "pmp_missing":
            return (pmp["municipalities"] - pmp["reporting"]) / pmp["municipalities"]
        if fam == "budgets_reporting":
            return b["reporting"] / b["municipalities"]
        if fam == "budget_area":
            return b["areas"][parts[2]]
        if fam == "cathedrals":
            return sum(1 for w in raw("wonders.json")["wonders"] if w["rule"] == "cathedral" and w["state"] == s["abbr"])
        if fam in ("irpf", "irpf_share"):
            return h["irpf"]["provinces"][s["fips"]]["per_return" if fam == "irpf" else "share"]
        if fam in ("spending", "taxes"):
            return b[fam] / b["residents_reporting"]
        if fam.startswith("suelo_"):
            return raw("clasificacion_suelo.json")["provinces"][s["fips"]]["shares"][fam.removeprefix("suelo_")]
        raise AssertionError(parts)

    def value_at(self, line):
        """The figure of the line's place, recomputed from the raw files."""
        m, place = line["measure"], line["place"]
        parts = m.split(".")
        nat = self.nation
        if line["level"] == "province":  # two places that tie: the figure is one of theirs
            vals = [self.province_value(parts, self.states[i]) for i in place["states"]]
            return min(vals, key=lambda v: abs(v - line["value"]))
        if line["level"] == "urban_area":
            c = next(c for c in self.cities if c["cell"] == place["cell"])
            fam = parts[1]
            return {"jobs": lambda: c["jobs"][parts[2]] / c["employed"], "population": lambda: c["population"],
                    "growth": lambda: c["growth"], "rent": lambda: c["median_rent"]}[fam]()
        if line["level"] == "hex":
            return self.lenses[parts[1]]["values"][place["cell"]]
        if line["level"] == "site":
            kind = parts[1]
            if kind == "range":
                return next(r["area_km2"] for r in raw("military.json")["ranges"] if place["cell"] in r["cells"])
            if kind in ("port", "airport"):
                items = raw("infrastructure.json")["ports" if kind == "port" else "airports"]
                x = next(x for x in items if x["cell"] == place["cell"])
                return x["tons"] * 0.90718474 if kind == "port" else x["enplanements"]  # the file's short tons, in tonnes
            w = next(w for w in raw("wonders.json")["wonders"] if w["cell"] == place["cell"]
                     and w["rule"] == {"park": "national_park", "university": "great_university"}[kind])
            return w["metrics"]["visits" if kind == "park" else "students"]
        if line["level"] == "route":
            return max(r["tons_k"] for r in raw("trade.json")["routes"] if r["tons_k"] == line["value"])
        # Spain
        fam = parts[1]
        if fam == "lens":
            return self.lenses[parts[2]]["national"]
        if fam == "jobs":
            return nat["jobs"][parts[2]] / nat["employed"]
        return {
            "mil": lambda: raw("military.json")["national"]["by_component"][parts[2]],
            "plants": lambda: raw("resources.json")["summary"]["national"][parts[2]]["count"],
            "mines": lambda: sum(1 for x in raw("resources.json")["items"] if x["type"] == parts[2]),
            "ports": lambda: sum(p["tons"] for p in raw("infrastructure.json")["ports"]) * 0.90718474,
            "airports": lambda: sum(a["enplanements"] for a in raw("infrastructure.json")["airports"]),
        }[fam]()

    def test_each_figure_is_its_data_files(self):
        for key, doc in self.docs.items():
            for line in doc["lines"]:
                self.assertAlmostEqual(self.value_at(line), line["value"], places=9, msg=line["id"])

    def test_extremes_are_extremes(self):
        """A province's or an urban area's max or min, recomputed over the places the measure keeps."""
        for doc in self.docs.values():
            for line in doc["lines"]:
                if line["op"] not in ("max", "min") or line["level"] not in ("province", "urban_area"):
                    continue
                m = C.MEASURES[line["measure"]]
                fake = SimpleNamespace(states=self.states, cities=self.cities, state_cell={i: 0 for i in range(52)},
                                       hacienda=raw("hacienda.json"), military=raw("military.json"), pmp=raw("pmp.json"),
                                       clasif=raw("clasificacion_suelo.json"), wonders=raw("wonders.json"))
                vals = [r.value for r in m.rows(fake) if r.value is not None
                        and not (m.level == "province" and r.key in C.CEUTA_MELILLA)]
                want = max(vals) if line["op"] == "max" else min(vals)
                self.assertEqual(C.fmt_value(m.fmt, want)["es"], C.fmt_value(m.fmt, line["value"])["es"], line["id"])

    def test_lines_carry_their_figure_source_and_year(self):
        for key, doc in self.docs.items():
            counts = {}
            for line in doc["lines"]:
                m = C.MEASURES[line["measure"]]
                counts[line["character"]] = counts.get(line["character"], 0) + 1
                shown = C.fmt_value(m.fmt, line["value"])
                for lang in LANGS:
                    text = line["text"][lang]
                    self.assertIn(shown[lang], text, line["id"])
                    self.assertNotRegex(text, r"[{}]", line["id"])
                    self.assertEqual(C.words_hit(text, C.BANNED_ES if lang == "es" else C.BANNED_EN), [], line["id"])
                    self.assertFalse(any(q in text for q in "«»“”\""), line["id"])
                self.assertIn(line["source"], self.sources, line["id"])
                for s in line.get("also_sources", []):
                    self.assertIn(s, self.sources)
                if str(line["year"]) in text or str(line["year"]) in line["text"]["es"]:
                    self.assertIn(str(line["year"]), self.sources[line["source"]]["vintage"], line["id"])
                if line["place"]:
                    self.assertGreaterEqual(self.owner[line["place"]["cell"]], 0, line["id"])
            self.assertTrue(all(n >= B.MIN_LINES for n in counts.values()), (key, counts))
            self.assertEqual(set(counts), {c["id"] for c in doc["characters"]})

    def test_no_two_lines_of_a_ministry_say_the_same_figure(self):
        for key, doc in self.docs.items():
            said = [(line["measure"], line["value"]) for line in doc["lines"]]
            self.assertEqual(len(said), len(set(said)), key)

    def test_a_comparison_lights_up_both_ends(self):
        by_name = {s["name"]: i for i, s in enumerate(self.states)}
        cells = {c["name"]: set(c["footprint"]) for c in self.cities}
        for doc in self.docs.values():
            for line in doc["lines"]:
                for n in line.get("names", []):
                    if line["level"] == "province":
                        self.assertIn(by_name[n], line["place"]["states"], (line["id"], n))
                    elif line["level"] == "urban_area":
                        self.assertLessEqual(cells[n], set(line["place"]["cells"]), (line["id"], n))

    def test_no_measure_reads_an_apportioned_yield(self):
        """Science below the autonomous community is spainciv's estimate (spain.py), not a figure INE measured."""
        read_yields = []

        class Spy(dict):
            def __getitem__(self, k):
                read_yields.append(k)
                return super().__getitem__(k)

            def get(self, k, default=None):
                read_yields.append(k)
                return super().get(k, default)

        def read(name):
            doc = read_web(DATA, name, LANGS)
            if name in ("states.json", "cities.json", "nation.json"):
                for x in (doc if isinstance(doc, list) else [doc["nation"]]):
                    x["yields"] = Spy(x.get("yields") or {})
            return doc

        I = B.Inputs(read)
        for m in C.MEASURES.values():
            m.rows(I)
            if m.national:
                m.national(I)
        self.assertFalse(set(read_yields) & set(C.APPORTIONED), read_yields)

    def test_the_speaker_changes_at_every_step(self):
        for key, doc in self.docs.items():
            who = [line["character"] for line in doc["lines"]]
            self.assertTrue(all(a != b for a, b in zip(who, who[1:] + who[:1])), key)

    def test_expedition_quips_have_the_deck_shape(self):
        quips = B.expedition_quips(lambda name: read_web(DATA, name, LANGS))
        self.assertGreater(len(quips), 50)
        for q in quips:
            self.assertEqual(set(q), {"id", "advisor", "text", "lens", "cells", "states", "cell", "value", "source"})
            self.assertIn(q["advisor"], C.PANELS)
            self.assertTrue(q["cells"] or q["states"])
            self.assertGreaterEqual(self.owner[q["cell"]], 0)
            self.assertTrue(q["text"]["es"] and q["text"]["en"])
            self.assertNotIn("hacienda", q["advisor"])
        self.assertEqual(len({q["id"] for q in quips}), len(quips))

    def test_check_fails_on_a_changed_figure(self):
        with tempfile.TemporaryDirectory() as tmp:
            for p in DATA.glob("*.json"):
                if p.stem.split(".")[0] in [n.removesuffix(".json") for n in B.INPUTS] or p.name.startswith("consejeros_"):
                    shutil.copy(p, tmp)
            path = Path(tmp) / "consejeros_land.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["lines"][0]["value"] += 1
            path.write_text(json.dumps(doc), encoding="utf-8")
            self.assertIn("FAIL", [lvl for lvl, _ in B.check(tmp)])

    def test_check_fails_on_a_stale_text_and_on_a_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            for p in DATA.glob("*.json"):
                if p.stem.split(".")[0] in [n.removesuffix(".json") for n in B.INPUTS] or p.name.startswith("consejeros_"):
                    shutil.copy(p, tmp)
            self.assertEqual([lvl for lvl, _ in B.check(tmp)], ["PASS"])
            path = Path(tmp) / "consejeros_culture.en.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["characters"]["0"]["fit"] = "Something else."
            path.write_text(json.dumps(doc), encoding="utf-8")
            got = B.check(tmp)
            self.assertTrue(any(lvl == "FAIL" and "consejeros_culture.json" in msg and "characters" in msg
                                for lvl, msg in got), got)
            (Path(tmp) / "consejeros_people.json").unlink()
            got = B.check(tmp)
            self.assertTrue(any(lvl == "FAIL" and "consejeros_people.json" in msg and "missing" in msg for lvl, msg in got), got)


class UsTest(unittest.TestCase):
    def test_not_a_us_builder_and_no_us_file(self):
        self.assertNotIn("spain_consejeros", builders_for("us"))
        self.assertIn("spain_consejeros", builders_for("es"))
        self.assertEqual(list((ROOT / "web" / "data").glob("consejeros_*")), [])
        self.assertEqual(B.check(ROOT / "web" / "data"), [])


if __name__ == "__main__":
    unittest.main()
