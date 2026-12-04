"""The laws of the «Gaceta de Madrid» (pipeline/sources/es/boe_leyes.py, pipeline/build/spain_unciv_leyes.py; DECISIONS
A358-A360, E668-E670, F286): the BOE page and API parsers on trimmed copies of real answers (tests/fixtures/boe_leyes),
the checks of `process`, the era rule, jsons/Policies.json against Unciv 5.0.1's schema, the Civilopedia lines in both
languages, the translations, the icons, the page and the README, and check() on the built site."""

import json
import re
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline import countries, play
from pipeline.build import game_copy
from pipeline.build import spain_unciv_leyes as L
from pipeline.build import spain_unciv_silos as silos
from pipeline.build import spain_unciv_wonders as wonders
from pipeline.build import unciv
from pipeline.build.texts_es import date_text
from pipeline.core.lang import pick
from pipeline.sources.es import boe_leyes as B
from tests.test_unciv import SCHEMAS, built, page_text, schema_errors

ES = countries.COUNTRIES["es"]
FIXTURES = Path(__file__).parent / "fixtures" / "boe_leyes"
ROWS = {row["id"]: row for row in B.table()}


def page(ref: str) -> str:
    return (FIXTURES / f"{ref}.html").read_text(encoding="utf-8")


def metadata() -> dict:
    return json.loads((FIXTURES / "BOE-A-1889-4763.metadatos.json").read_text(encoding="utf-8"))


def without_facts(text: str, law: dict, lang: str) -> str:
    """A Civilopedia line without what it quotes from the BOE: the official title and the dates (one date is one
    fact, though the popup check would count its day and its year as two numbers)."""
    text = re.sub(r"“[^”]*”", "“…”", text)
    for iso in (law["published"], law["updated"]):
        if iso:
            text = text.replace(pick(date_text(date.fromisoformat(iso)), lang), "ese día")
    return text


class ParserTest(unittest.TestCase):
    def test_the_water_act(self):
        d = B.parse_doc(page("BOE-A-1879-4436"), "BOE-A-1879-4436")
        self.assertEqual(d["title"], "Ley dictando disposiciones que se han de tener presentes respecto á la propiedad, "
                                     "uso y aprovechamiento de aguas.")
        self.assertEqual((d["gazette"], d["number"], d["published"], d["pages"]),
                         ("Gaceta de Madrid", 170, "1879-06-19", [799, 805]))
        self.assertEqual(d["department"], "Ministerio de Fomento")
        self.assertEqual(d["pdf_url"], "https://www.boe.es/datos/pdfs/BOE//1879/170/A00799-00805.pdf")
        self.assertEqual(d["doc_url"], "https://www.boe.es/buscar/doc.php?id=BOE-A-1879-4436")

    def test_the_consolidated_link_is_not_part_of_the_title(self):
        d = B.parse_doc(page("BOE-A-1889-4763"), "BOE-A-1889-4763")
        self.assertEqual(d["title"], "Real Decreto de 24 de julio de 1889 por el que se publica el Código Civil.")
        self.assertEqual((d["number"], d["published"], d["pages"]), (206, "1889-07-25", [249, 259]))

    def test_dashes_are_no_department(self):
        d = B.parse_doc(page("BOE-A-1833-1241"), "BOE-A-1833-1241")
        self.assertIsNone(d["department"])
        self.assertEqual((d["number"], d["published"]), (154, "1833-12-03"))

    def test_a_changed_page_fails_loudly(self):
        with self.assertRaisesRegex(RuntimeError, "not understood"):
            B.parse_doc(page("BOE-A-1879-4436").replace("núm.", "número"), "BOE-A-1879-4436")
        with self.assertRaisesRegex(RuntimeError, "no title"):
            B.parse_doc(page("BOE-A-1879-4436").replace("documento-tit", "titulo"), "BOE-A-1879-4436")
        with self.assertRaisesRegex(RuntimeError, "is BOE-A-1879-4436"):
            B.parse_doc(page("BOE-A-1879-4436"), "BOE-A-1889-4763")

    def test_in_force_only_when_no_flag_is_set(self):
        c = B.parse_consolidated(metadata(), "BOE-A-1889-4763")
        self.assertEqual(c, {"signed": "1889-07-24", "in_force": True, "updated": "2026-09-07",
                             "url": "https://www.boe.es/buscar/act.php?id=BOE-A-1889-4763",
                             "eli": "https://www.boe.es/eli/es/rd/1889/07/24/(1)"})
        for flag in ("estatus_derogacion", "estatus_anulacion", "vigencia_agotada"):
            m = metadata()
            m["data"][0][flag] = "S"
            self.assertFalse(B.parse_consolidated(m, "BOE-A-1889-4763")["in_force"], flag)
        m = metadata()
        m["data"][0]["vigencia_agotada"] = "?"
        with self.assertRaisesRegex(RuntimeError, "unknown status"):
            B.parse_consolidated(m, "BOE-A-1889-4763")


class ProcessChecksTest(unittest.TestCase):
    """E668: the CSV's year, the keyword in the title, the gazette and the cutoff."""

    def test_the_table_passes(self):
        x = B.law(ROWS["aguas"], page("BOE-A-1879-4436"), None)
        self.assertEqual((x["id"], x["boe"], x["consolidated"]), ("aguas", "BOE-A-1879-4436", None))
        self.assertEqual(x["name"], {"es": "Ley de Aguas", "en": "Water Act"})

    def test_a_wrong_year_fails(self):
        with self.assertRaisesRegex(RuntimeError, "published in 1879"):
            B.law(ROWS["aguas"] | {"year": "1866"}, page("BOE-A-1879-4436"), None)

    def test_a_missing_keyword_fails(self):
        with self.assertRaisesRegex(RuntimeError, "is not in the title"):
            B.law(ROWS["aguas"] | {"keyword": "montes"}, page("BOE-A-1879-4436"), None)

    def test_a_law_on_or_after_the_cutoff_fails(self):
        late = page("BOE-A-1879-4436").replace("19 de junio de 1879", "29 de diciembre de 1978")
        with self.assertRaisesRegex(RuntimeError, "on or after 1978-12-29"):
            B.law(ROWS["aguas"] | {"year": "1978"}, late, None)

    def test_another_gazette_fails(self):
        with self.assertRaisesRegex(RuntimeError, "not the Gaceta de Madrid"):
            B.law(ROWS["aguas"], page("BOE-A-1879-4436").replace("«Gaceta de Madrid»", "«Boletín Oficial»"), None)

    def test_the_table(self):
        self.assertEqual(list(ROWS), list(L.LAWS))
        for row in ROWS.values():
            self.assertTrue(row["boe"].startswith(f"BOE-A-{row['year']}-"), row)
            self.assertLess(int(row["year"]), B.CUTOFF.year)


def interim(consolidated: bool) -> dict:
    """A boe_leyes interim for the nine laws: the water act's page for each, its date moved to the table's year."""
    laws = []
    for row in ROWS.values():
        text = page("BOE-A-1879-4436").replace("1879", row["year"]).replace("BOE-A-" + row["year"] + "-4436", row["boe"])
        text = text.replace("aguas.</h3>", f"aguas, {row['keyword']}.</h3>")
        c = B.parse_consolidated(metadata(), "BOE-A-1889-4763") if consolidated and row["id"] == "codigo_civil" else None
        laws.append(B.law(row, text, c))
    return {"retrieved": "2026-12-04", "cutoff": "1978-12-29", "laws": laws}


class SummaryTest(unittest.TestCase):
    def test_the_era_rule_is_the_wonders(self):
        s = L.summary(interim(consolidated=False))
        self.assertEqual(s["era"], "Industrial era")
        modern = dict((e, y) for y, e in wonders.ERA_FROM)["Modern era"]
        for law in s["laws"]:
            later = int(law["published"][:4]) >= modern
            self.assertEqual(law["era"], "Modern era" if later else "Industrial era")
            self.assertEqual(L.ONLY_FROM.format(era="Modern era") in law["uniques"], later, law["id"])

    def test_a_404_says_nothing_about_force(self):
        s = L.summary(interim(consolidated=False))
        for law in s["laws"]:
            self.assertFalse(law["in_force"])
            text = " ".join(pick(t, lang) for t in law["pedia"] for lang in L.LANGS).lower()
            for word in ("vigor", "deroga", "in force", "repeal", "informativo", "information only"):
                self.assertNotIn(word, text, law["id"])
        with_api = {x["id"]: x for x in L.summary(interim(consolidated=True))["laws"]}
        self.assertTrue(with_api["codigo_civil"]["in_force"])
        self.assertEqual(len(with_api["codigo_civil"]["pedia"]), len(with_api["aguas"]["pedia"]) + 1)

    def test_the_interim_must_hold_every_law(self):
        data = interim(consolidated=False)
        data["laws"] = data["laws"][:-1]
        with self.assertRaisesRegex(ValueError, "not LAWS"):
            L.summary(data)


class BuiltTest(unittest.TestCase):
    """The branch as built into unciv.json and the mod."""

    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.summary = cls.doc["summary"]
        cls.s = cls.summary["laws"]
        cls.laws = cls.s["laws"]
        cls.entries = play.mod_entries(ES, cls.doc)
        cls.policies = json.loads(cls.entries["jsons/Policies.json"])

    def test_policies_json_against_unciv_schema(self):
        schema = json.loads((SCHEMAS / "Policies.schema.json").read_text())
        self.assertEqual(schema_errors(self.policies, schema, SCHEMAS), [])
        bad = [{"name": "X", "policies": [{"name": "Y", "era": "Modern era"}]}]
        self.assertEqual(len(schema_errors(bad, schema, SCHEMAS)), 2)  # no era; era is not a member's field
        self.assertEqual(self.policies, unciv.kept_numbers_json(L.policies_json(self.s)))

    def test_one_branch_with_its_finisher_last(self):
        (branch,) = self.policies
        self.assertEqual((branch["name"], branch["era"]), ("Gaceta de Madrid", "Industrial era"))
        self.assertEqual(branch["priorities"], {v: 5 for v in ("Neutral", "Cultural", "Diplomatic", "Domination",
                                                               "Scientific")})
        members = branch["policies"]
        self.assertEqual(members[-1], {"name": "Gaceta de Madrid Complete", "uniques": L.FINISHER})
        self.assertEqual(len(members), len(self.laws) + 1)
        self.assertEqual(len({(m["row"], m["column"]) for m in members[:-1]}), len(self.laws))
        self.assertFalse(any("requires" in m for m in members))  # each law requires only its branch

    def test_every_unique_is_an_unciv_template(self):
        def pattern(template: str) -> re.Pattern:
            return re.compile("^" + re.sub(r"\\\[[^\]]+\\\]", r"\\[[^\\]]+\\]", re.escape(template)) + "$")
        allowed = [pattern(t) for t in L.TEMPLATES.values()]
        uniques = self.s["opener"] + self.s["complete"] + [u for law in self.laws for u in law["uniques"]]
        for u in uniques:
            self.assertTrue(any(p.match(u) for p in allowed), u)
        self.assertTrue(pattern(L.TEMPLATES["OnlyAvailable"]).match("Only available <starting from the [Modern era]>"))
        self.assertFalse(pattern(L.TEMPLATES["StatsPerCity"]).match("[+1 Happiness] in all cities"))

    def test_only_available_on_the_later_laws(self):
        for law in self.laws:
            later = law["era"] != self.s["era"]
            self.assertEqual(law["era"], wonders.era_of(int(law["published"][:4])))
            self.assertEqual("Only available <starting from the [Modern era]>" in law["uniques"], later, law["id"])
        self.assertEqual([x["id"] for x in self.laws if x["era"] == "Modern era"], ["aguas", "codigo_civil", "parques"])

    def test_names(self):
        taken = L.BASE_POLICIES | silos.BASE_BUILDINGS | wonders.BASE_WONDERS
        self.assertEqual(len(L.BASE_POLICIES), 70)  # 10 branches, 50 members, 10 finishers in Unciv 5.0.1
        for law in self.laws:
            for lang in L.LANGS:
                name = pick(law["name"], lang)
                self.assertNotRegex(name, r"\d")
                self.assertGreaterEqual(len(name.split()), 2, name)
            self.assertNotIn(pick(law["name"], "en"), taken)

    def test_the_civilopedia_lines(self):
        for law in self.laws:
            for lang in L.LANGS:
                lines = [pick(t, lang) for t in law["pedia"]]
                for line in lines:
                    self.assertEqual(game_copy.popup_problems(without_facts(line, law, lang), lang), [], line)
                    self.assertFalse(set("«»") & set(line), line)
                self.assertEqual(lines[1].split("“", 1)[1], L.official_title(law["title"]) + "”")
                self.assertIn(pick(date_text(date.fromisoformat(law["published"])), lang),
                              lines[0])
                self.assertEqual(lines[-1], "Basado en datos de la Agencia Estatal Boletín Oficial del Estado.")
        civil = next(x for x in self.laws if x["id"] == "codigo_civil")
        self.assertEqual((civil["in_force"], civil["updated"], civil["signed"]), (True, "2026-09-07", "1889-07-24"))
        es, en = pick(civil["pedia"][2], "es"), pick(civil["pedia"][2], "en")
        self.assertIn("informativo", es)
        self.assertIn("7 de septiembre de 2026", es)
        self.assertIn("for information only", en)
        self.assertIn("7 September 2026", en)

    def test_the_links(self):
        (branch,) = self.policies
        for law, member in zip(self.laws, branch["policies"]):
            pedia = member["civilopediaText"]
            self.assertEqual(pedia[-1]["link"], "https://www.boe.es")
            self.assertEqual(pedia[-2]["link"], f"https://www.boe.es/buscar/doc.php?id={law['boe']}")
            linked = [k for k, line in enumerate(pedia) if "link" in line]
            self.assertEqual(linked, ([2] if law["in_force"] else []) + [len(pedia) - 2, len(pedia) - 1])
            if law["in_force"]:
                self.assertEqual(pedia[2]["link"], law["consolidated_url"])
        self.assertEqual(branch["civilopediaText"][1]["link"], L.GAZETA_SEARCH)
        for line in self.s["branch_pedia"]:
            for lang in L.LANGS:
                self.assertEqual(game_copy.popup_problems(pick(line, lang), lang), [], pick(line, lang))

    def test_translations(self):
        pairs = play.translations(self.summary, "es")
        props = unciv.properties(pairs).splitlines()
        for law in self.laws:
            for text in (law["name"], *law["pedia"]):
                en, es = pick(text, "en"), pick(text, "es")
                if en == es:
                    continue
                for a, b in unciv.translation_pieces(en, es):
                    self.assertIn(f"{a}{unciv.PROPERTIES_SEP}{b}", props)
                    self.assertGreater(len(a.split()), 1)  # never a single word (A185)
        self.assertEqual(pairs["Gaceta de Madrid Complete"], "Gaceta de Madrid completa")
        self.assertEqual(pairs["Water Act"], "Ley de Aguas")
        self.assertIn("Published in the Gaceta de Madrid on 19 June = Se publicó en la Gaceta de Madrid el 19 de junio de",
                      props)  # the year outside the braces (A185)
        z = self.entries["jsons/translations/Spanish.properties"].decode()
        self.assertEqual(z.splitlines(), props)

    def test_icons_are_white_silhouettes(self):
        names = {f"Images/PolicyIcons/{pick(x['name'], 'en')}.png" for x in self.laws}
        self.assertLessEqual(names, set(self.entries))
        for law in self.laws:
            px = play.policy_icon(*L.icon_shapes(law["id"]))
            opaque = [px[i:i + 4] for i in range(0, len(px), 4) if px[i + 3]]
            self.assertGreater(len(opaque), 600, law["id"])
            self.assertTrue(all(p[:3] == b"\xff\xff\xff" for p in opaque), law["id"])
            self.assertLess(len(opaque), unciv.ICON_PX ** 2 * 0.8, law["id"])
        atlas = self.entries["game.atlas"].decode()
        for name in names:
            self.assertIn(name[len("Images/"):-len(".png")], atlas)

    def test_page_and_readme(self):
        readme = play.readme(ES, self.summary)
        for lang in L.LANGS:
            html = page_text(play.page_html(ES, self.summary, lang).encode("utf-8"))
            for law in self.laws:
                day = pick(date_text(date.fromisoformat(law["published"])), lang)
                self.assertIn(f"<td>{pick(law['name'], lang)}</td><td>{day}</td><td class=n>{law['number']}</td>", html)
                self.assertIn(f'<a href="{law["doc_url"]}">{law["boe"]}</a>', html)
                self.assertIn(f"| {pick(law['name'], lang)} | {day} | {law['number']} |", readme)
                self.assertIn(f"[{law['boe']}]({law['doc_url']})", readme)
        es = page_text(play.page_html(ES, self.summary, "es").encode("utf-8"))
        self.assertIn("En vigor según\n      esa API: Código Civil.", es)
        self.assertIn("de 1661 a\n      1959", es)
        self.assertIn("Basado en datos de la Agencia Estatal Boletín Oficial del Estado", readme)
        self.assertIn("Basado en datos de la Agencia Estatal Boletín Oficial del Estado", play.LICENSE.replace("\n", " "))


class CheckTest(unittest.TestCase):
    def test_passes_on_the_built_site(self):
        self.assertEqual([level for level, _ in L.check(ES.web_data_dir)], ["PASS"])

    def test_a_base_name_or_a_wrong_in_force_line_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("unciv.json", "unciv.en.json"):
                shutil.copy(ES.web_data_dir / name, Path(tmp) / name)
            doc = json.loads((Path(tmp) / "unciv.en.json").read_text())
            laws = doc["summary"]["laws"]["laws"]
            first = next(k for k in sorted(laws, key=int) if "name" in laws[k])
            laws[first]["name"] = "Tradition"
            (Path(tmp) / "unciv.en.json").write_text(json.dumps(doc))
            (level, message), = L.check(tmp)
            self.assertEqual(level, "FAIL")
            self.assertIn("Tradition is a base name", message)
        self.assertEqual(L.check(tempfile.gettempdir() + "/no-such-site"), [])


if __name__ == "__main__":
    unittest.main()
