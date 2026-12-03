"""Waiting lists, SISLE-SNS (tools/sisle_pdf.py, sources/es/sisle.py, build/spain_listas_espera.py, the What's new item;
DECISIONS E290-E295, F120-F122). The tool runs on the `-layout` texts of tests/fixtures/sisle (make_sisle_fixture.py)."""

import csv
import hashlib
import importlib.util
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import spain_listas_espera as le
from pipeline.build import spain_novedades as nv
from pipeline.build import texts_es
from pipeline.sources.es import sisle
from pipeline.sources.es.provinces import COMMUNITIES

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "sisle"
_spec = importlib.util.spec_from_file_location("sisle_pdf", ROOT / "pipeline/sources/es/tools/sisle_pdf.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)
CODES = list(COMMUNITIES)
OLD, NEW, CCAA = "resumen_dic2024.txt", "resumen_dic2025.txt", "ccaa_dic2025.txt"


class ToolTest(unittest.TestCase):
    """tools/sisle_pdf.py on the fixtures, as given and with one thing broken."""

    def run_tool(self, edits: dict | None = None, files=(OLD, NEW, CCAA)) -> tuple[list, str]:
        """(the CSV's rows, its header comments) of the tool over copies of `files`, each changed by `edits` {file:
        function of its text}; SystemExit propagates."""
        with tempfile.TemporaryDirectory() as d:
            for name in files:
                text = (FIXTURES / name).read_text(encoding="utf-8")
                if edits and name in edits:
                    changed = edits[name](text)
                    self.assertNotEqual(changed, text)
                    text = changed
                (Path(d) / name).write_text(text, encoding="utf-8")
                (Path(d) / name).with_suffix(".pdf").write_bytes(name.encode())
            out = Path(d) / "out.csv"
            with redirect_stdout(StringIO()):
                tool.main([str(Path(d) / n) for n in files] + [str(out)])
            text = out.read_text(encoding="utf-8")
        return list(csv.DictReader(l for l in text.splitlines() if not l.startswith("#"))), text

    def fails(self, edits, message: str, files=(OLD, NEW, CCAA)) -> None:
        with self.assertRaises(SystemExit) as e:
            self.run_tool(edits, files)
        self.assertIn(message, str(e.exception))

    @staticmethod
    def edit_line(starts: str, change, cells: int | None = None):
        """An edit of the first line that starts with `starts` (and has `cells` tokens after the name, when given):
        change(line) → line."""
        def edit(text: str) -> str:
            lines = text.split("\n")
            k = next(k for k, l in enumerate(lines) if l.startswith(starts)
                     and (cells is None or len(l[len(starts):].split()) == cells))
            lines[k] = change(lines[k])
            return "\n".join(lines)
        return edit

    def test_the_fixtures_parse_into_long_rows(self):
        rows, text = self.run_tool()
        by = {(r["cut"], r["list"], r["community"], r["specialty"]): r for r in rows}
        # 4-value compact surgery (2024), a name alone on its line (Baleares), the % suffix on a TOTAL row.
        self.assertEqual(by[("2024-12-31", "surgery", "04", "TOTAL")],
                         {"cut": "2024-12-31", "list": "surgery", "community": "04", "specialty": "TOTAL",
                          "patients": "80000", "rate": "20", "days": "103", "share": "0.2"})
        self.assertEqual(by[("2024-12-31", "consult", "SNS", "TOTAL")]["share"], "0.615")
        # The consultations' patients come from the TOTAL column, first in 2024 (Melilla's blank cells do not matter),
        # last in 2025; the SNS row has no count.
        self.assertEqual(by[("2024-12-31", "consult", "19", "TOTAL")]["patients"], "1520000")
        self.assertEqual(by[("2025-12-31", "consult", "19", "TOTAL")]["patients"], "1520000")
        self.assertEqual(by[("2025-12-31", "consult", "SNS", "TOTAL")]["patients"], "")
        # 5-value compact surgery (2025): patients, rate, over six months, %, days.
        self.assertEqual((by[("2025-12-31", "surgery", "SNS", "TOTAL")]["patients"],
                          by[("2025-12-31", "surgery", "SNS", "TOTAL")]["days"]), ("3800000", "114"))
        # Specialties only for the latest cut, `-` as null.
        self.assertNotIn(("2024-12-31", "surgery", "01", "Ginecología"), by)
        ceuta = by[("2025-12-31", "surgery", "18", "Cirugía Cardiaca")]
        self.assertEqual((ceuta["patients"], ceuta["days"]), ("", ""))
        self.assertEqual(by[("2025-12-31", "consult", "08", "Dermatología")]["patients"], "")
        self.assertEqual(by[("2025-12-31", "consult", "01", "Cardiología")]["days"], "85")
        self.assertIn(f"# file=resumen_dic2025.pdf sha256={hashlib.sha256(NEW.encode()).hexdigest()}", text)

    def test_every_community_once_per_cut_and_list(self):
        rows, _ = self.run_tool()
        for cut in ("2024-12-31", "2025-12-31"):
            for lst in ("surgery", "consult"):
                got = [r["community"] for r in rows if (r["cut"], r["list"], r["specialty"]) == (cut, lst, "TOTAL")]
                self.assertEqual(got, CODES + ["SNS"])

    def test_a_wrong_patient_sum_fails(self):
        self.fails({OLD: lambda t: t.replace("3.800.000", "3.800.001", 1)}, "Σ community patients")

    def test_a_weighted_mean_more_than_a_day_off_fails(self):
        self.fails({OLD: self.edit_line("   TOTAL", lambda l: l[:-3] + "114")}, "patient-weighted mean")

    def test_a_specialty_row_with_14_cells_fails(self):
        self.fails({NEW: self.edit_line("   ANDALUCÍA", lambda l: l.replace("1.000", "", 1), cells=15)},
                   "14 cells in a specialty row, expected 15")

    def test_a_missing_community_fails(self):
        self.fails({OLD: self.edit_line("   RIOJA", lambda l: "")}, "compact table lacks ['17']")

    def test_mismatched_implied_populations_fail(self):
        self.fails({OLD: self.edit_line(" " * 21 + "GALICIA", lambda l: l.replace("80,00", "84,00"))},
                   "2024-12-31 12: population implied")

    def test_a_listed_exception_is_a_note_and_fails_once_it_matches(self):
        galicia = self.edit_line(" " * 21 + "GALICIA", lambda l: l.replace("80,00", "80,50"))  # 0.6 % apart
        with mock.patch.object(tool, "UNMATCHED_POPULATION", {("2024-12-31", "12")}):
            rows, _ = self.run_tool({OLD: galicia})
            self.assertTrue(rows)
            self.fails(None, "listed in UNMATCHED_POPULATION, but its populations agree")
        with mock.patch.object(tool, "UNMATCHED_NATION_RATE", {("2024-12-31", "consult")}):
            self.fails(None, "listed in UNMATCHED_NATION_RATE, but it matches")

    @staticmethod
    def summary(share: str):
        """An edit that adds the consultations' summary by specialty, its TOTAL row with `share`, as up to 2024."""
        return lambda t: ("   Total primeras consultas y especialidades básicas\n\n"
                          f"   TOTAL        83,21        {share}        105\n\n" + t)

    def test_the_sns_share_must_be_the_summary_by_specialtys(self):
        rows, _ = self.run_tool({OLD: self.summary("61,5")})
        self.assertTrue(rows)
        self.fails({OLD: self.summary("47,2")}, "2024-12-31 consult: SNS share 61.5 %, the summary by specialty")

    def test_a_listed_misprint_of_the_share_is_written_empty(self):
        with mock.patch.object(tool, "UNMATCHED_SHARE", {("2024-12-31", "consult")}):
            rows, _ = self.run_tool({OLD: self.summary("47,2")})
            by = {(r["cut"], r["list"], r["community"]): r for r in rows if r["specialty"] == "TOTAL"}
            self.assertEqual(by[("2024-12-31", "consult", "SNS")]["share"], "")
            self.assertEqual(by[("2024-12-31", "consult", "01")]["share"], "0.55")
            self.fails({OLD: self.summary("61,5")}, "listed in UNMATCHED_SHARE, but it agrees")
            self.fails(None, "listed in UNMATCHED_SHARE, but the report has no summary by specialty")

    def test_the_per_community_report_must_equal_the_summary(self):
        self.fails({CCAA: self.edit_line("MADRID", lambda l: l.replace("13.000", "13.001", 1))},
                   "the per-community report differs")

    def test_without_the_per_community_report_it_still_passes(self):
        rows, _ = self.run_tool(files=(OLD, NEW))
        self.assertTrue(rows)

    def test_a_column_order_it_does_not_know_fails(self):
        self.fails({NEW: lambda t: t.replace("Ginecología   Oftalmología     ORL", "Oftalmología   Ginecología     ORL", 1)},
                   "unexpected order")

    def test_names_map_to_every_ine_code_once(self):
        self.assertEqual(sorted(tool.COMMUNITIES.values()), CODES)
        for name in ("ARAGON", "PDO DE ASTURIAS", "PAIS VASCO", "PAÍS VASCO", "C. FORAL DE NAVARRA", "RIOJA",
                     "CATALUÑA", "CASTILLA Y LEON", "CASTILLA-LA MANCHA", "ANDALUCÍA"):
            self.assertIsNotNone(tool.community(f"   {name}      1.000   2,00"), name)
        self.assertIsNone(tool.community("   Total de                  Pacientes con más"))
        self.assertEqual(tool.community("   TOTAL    853.740")[0], "TOTAL")

    def test_cells(self):
        self.assertEqual([tool.number(t) for t in ("150.655", "18,59", "49,1%", "-", "122")],
                         [150655, 18.59, 49.1, None, 122])
        self.assertEqual(tool.leading_numbers("  88   Lista de Espera Quirúrgica. SNS. 12"), [88])

    def test_the_builder_knows_every_specialty_label(self):
        labels = {label for lst in tool.SPECIALTIES.values() for label, _ in lst}
        self.assertEqual(labels, set(le.SPECIALTIES))


def csv_text(hashes: dict[str, str]) -> str:
    """A CSV like the tool's for two cuts, with `hashes` in its header."""
    head = "".join(f"# file={n} sha256={h}\n" for n, h in hashes.items())
    rows = ["cut,list,community,specialty,patients,rate,days,share"]
    for cut, days in (("2024-12-31", 100), ("2025-12-31", 110)):
        for lst in ("surgery", "consult"):
            for k, code in enumerate(CODES):
                rows.append(f"{cut},{lst},{code},TOTAL,{1000 * (k + 1)},20.5,{days + k},0.25")
            rows.append(f"{cut},{lst},SNS,TOTAL,{'190000' if lst == 'surgery' else ''},20.5,{days + 12},0.25")
    rows += ["2025-12-31,surgery,01,Cirugía Plástica,500,,300,", "2025-12-31,surgery,01,Dermatología,,,,"]
    return head + "\n".join(rows) + "\n"


class SourceTest(unittest.TestCase):
    def process(self, tamper: str | None = None, landing: str = "") -> dict:
        names = [*sisle.REPORTS.values(), sisle.CROSS_CHECK]
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            for n in names + [sisle.NOTE]:
                (raw / n).write_bytes(n.encode())
            (raw / sisle.LANDING).write_text(landing, encoding="utf-8")
            hashes = {n: hashlib.sha256(n.encode()).hexdigest() for n in names}
            if tamper:
                (raw / tamper).write_bytes(b"revised")
            csv_path = raw / "sisle.csv"
            csv_path.write_text(csv_text(hashes), encoding="utf-8")
            with mock.patch.object(sisle.Sisle, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(sisle, "CSV_PATH", csv_path), \
                    mock.patch.object(sisle, "read_manifest", return_value={
                        sisle.REPORTS["2025-12-31"]: {"last_modified": "Thu, 24 Sep 2026 09:25:47 GMT"}}):
                return sisle.Sisle().process()

    def test_the_interim_has_the_documented_shape(self):
        out = self.process()
        self.assertEqual(out["vintage"], "situación a 31-12-2025 (rectificado; actualizado 24-09-2026)")
        self.assertEqual(texts_es.vintage(out["vintage"])["en"], "situation on 31-12-2025 (rectified; updated "
                                                                 "24-09-2026)")
        self.assertEqual((out["cuts"], out["latest"], out["latest_published"]),
                         (["2024-12-31", "2025-12-31"], "2025-12-31", "2025-12-31"))
        self.assertEqual((out["rectified"]["community"], out["rectified"]["list"]), ("08", "surgery"))
        self.assertEqual(set(out["files"][sisle.REPORTS["2025-12-31"]]), {"url", "last_modified", "sha256"})
        surgery = out["lists"]["surgery"]
        self.assertEqual(surgery["nation"]["2025-12-31"], {"patients": 190000, "rate": 20.5, "days": 122,
                                                           "share": 0.25})
        self.assertNotIn("patients", out["lists"]["consult"]["nation"]["2025-12-31"])
        andalucia = surgery["communities"]["01"]
        self.assertEqual(andalucia["series"], {"2024-12-31": {"rate": 20.5, "days": 100},
                                               "2025-12-31": {"rate": 20.5, "days": 110}})
        self.assertEqual({k: v for k, v in andalucia["latest"].items() if k != "specialties"},
                         {"patients": 1000, "rate": 20.5, "days": 110, "share": 0.25})
        # A `-` cell (empty in the CSV) is None, never zero.
        self.assertEqual(andalucia["latest"]["specialties"],
                         [{"name": "Cirugía Plástica", "patients": 500, "days": 300},
                          {"name": "Dermatología", "patients": None, "days": None}])

    def test_a_pdf_whose_sha256_changed_fails(self):
        with self.assertRaisesRegex(RuntimeError, "re-read it with tools/sisle_pdf.py"):
            self.process(tamper=sisle.REPORTS["2024-12-31"])

    def test_latest_published_is_the_newest_cut_the_landing_page_links(self):
        landing = (FIXTURES / "listaEspera.htm").read_text(encoding="utf-8")
        self.assertEqual(sisle.latest_published(landing), "2026-06-30")
        self.assertEqual(self.process(landing=landing)["latest_published"], "2026-06-30")
        self.assertEqual(sisle.latest_published('<a href="docs/LISTAS_PUBLICACION_dic19.pdf">'), "2019-12-31")
        self.assertIsNone(sisle.latest_published("<p>sin enlaces</p>"))


def interim(latest_published: str = "2025-12-31", previous: bool = True) -> dict:
    """An interim with two cuts: community k waits 100 + k days for surgery (Ceuta 18: 150, Melilla 19: 40), 60 + k
    for a consultation, ten fewer a year earlier; Spain 122 and 102 (126 and 105 a year earlier). Andalucía's longest
    surgery specialty with 100 patients or more is plastic surgery (99 patients wait longer in thoracic surgery)."""
    cuts = ["2024-12-31", "2025-12-31"] if previous else ["2025-12-31"]
    lists = {}
    for lst, base, nation in (("surgery", 100, (126, 122)), ("consult", 60, (105, 102))):
        comms = {}
        for k, code in enumerate(CODES):
            days = {"18": 150, "19": 40}.get(code, base + k) if lst == "surgery" else base + k
            comms[code] = {"series": {c: {"rate": 20.0 + k, "days": days - (10 if c < cuts[-1] else 0)}
                                      for c in cuts},
                           "latest": {"patients": 1000 * (k + 1), "rate": 23.51 if code == "01" else 20.0 + k,
                                      "days": days, "share": 0.322, "specialties": []}}
        comms["01"]["latest"]["specialties"] = [
            {"name": "Cirugía Torácica", "patients": 99, "days": 600},
            {"name": "Cirugía Plástica", "patients": 7977, "days": 525},
            {"name": "Dermatología", "patients": None, "days": None},
            {"name": "Oftalmología" if lst == "surgery" else "Digestivo", "patients": 38441, "days": 95}]
        lists[lst] = {"nation": {c: {"rate": 17.7, "days": nation[-1] if c == cuts[-1] else nation[0],
                                     "share": 0.216} for c in cuts},
                      "communities": comms}
    return {"cuts": cuts, "latest": cuts[-1], "latest_published": latest_published,
            "rectified": {"date": "2026-09-24", "community": "08", "list": "surgery", "note_url": "x"}, "lists": lists}


def sized(src: dict) -> dict:
    """`src` with every surgical list at MIN_LIST patients, so each community can move the What's new item."""
    for comm in src["lists"]["surgery"]["communities"].values():
        comm["latest"]["patients"] = nv.MIN_LIST
    return src


# Hexes: Sevilla (Andalucía), Madrid, Ceuta, the sea, Melilla, Sevilla again.
WORLD = {"states": ["41", "28", "51", "52"], "owner": [0, 1, 2, -1, 3, 0]}


class LensesTest(unittest.TestCase):
    def setUp(self):
        lenses, self.files = le.lenses(WORLD, interim())
        self.lenses = {l["id"]: l for l in lenses}

    def test_two_community_lenses_in_daily_life(self):
        self.assertEqual(list(self.lenses), ["surgery_wait", "specialist_wait"])
        for l in self.lenses.values():
            self.assertEqual((l["group"], l["format"], l["higher_is"], l["domain"], l["source"], l["unit"]["es"],
                              l["unit_one"]["en"]), ("life", "int", "bad", [0, 180], "sisle_listas_espera", "días",
                                                     "day"))
            self.assertEqual(l["places_from"], le.FILES[l["id"]])
            self.assertNotIn("names", l)
        self.assertEqual(self.lenses["surgery_wait"]["heading"]["es"], "Espera quirúrgica · 31 de diciembre de 2025")

    def test_each_hex_carries_its_communitys_days_and_ceuta_and_melilla_their_own(self):
        self.assertEqual(self.lenses["surgery_wait"]["values"], [100, 112, 150, None, 40, 100])
        self.assertEqual(self.lenses["specialist_wait"]["values"], [60, 72, 77, None, 78, 60])
        labels = self.files[le.FILES["surgery_wait"]]["labels"]
        self.assertEqual(labels, [[0], [12], [17], None, [18], [0]])
        self.assertEqual(len(self.files[le.FILES["surgery_wait"]]["names"]), 19)

    def test_national_is_the_sns_row(self):
        self.assertEqual((self.lenses["surgery_wait"]["national"], self.lenses["surgery_wait"]["national_basis"]),
                         (122, "source"))
        self.assertEqual(self.lenses["specialist_wait"]["national"], 102)

    def test_the_tooltip_lines(self):
        names = self.files[le.FILES["surgery_wait"]]["names"]
        self.assertEqual(names[0]["es"], "Andalucía: 100 días de media · 23,51 en lista por 1.000 personas con tarjeta "
                                         "sanitaria · 32,2 % más de 6 meses · 1000 pacientes · más espera: Cirugía "
                                         "plástica, 525 días · diciembre 2024–2025: 90 · 100 días")
        self.assertEqual(names[0]["en"], "Andalusia: 100 days on average · 23.51 listed per 1,000 people with a health "
                                         "card · 32.2% over 6 months · 1,000 patients · longest: Plastic surgery, 525 "
                                         "days · December 2024–2025: 90 · 100 days")
        self.assertEqual(names[12]["es"], "Comunidad de Madrid: 112 días de media · 32,00 en lista por 1.000 personas "
                                          "con tarjeta sanitaria · 32,2 % más de 6 meses · 13.000 pacientes · "
                                          "diciembre 2024–2025: 102 · 112 días")
        consult = self.files[le.FILES["specialist_wait"]]["names"]
        self.assertIn("32,2 % más de 60 días", consult[0]["es"])
        self.assertIn("más espera: Cirugía plástica, 525 días", consult[0]["es"])

    def test_the_longest_specialty_needs_100_patients(self):
        specs = [{"name": "Cirugía Torácica", "patients": 99, "days": 600},
                 {"name": "Cirugía Plástica", "patients": 100, "days": 525}]
        self.assertEqual(le.longest(specs)["name"], "Cirugía Plástica")
        self.assertIsNone(le.longest(specs[:1]))
        self.assertIsNone(le.longest([{"name": "Dermatología", "patients": None, "days": None}]))

    def test_the_share_is_the_latest_cuts_only(self):
        line = self.files[le.FILES["specialist_wait"]]["names"][1]["es"]
        self.assertEqual(line.count("más de 60 días"), 1)
        self.assertNotIn("%", line.split("diciembre")[1])
        self.assertIn("solo se da para el último corte", self.lenses["specialist_wait"]["description"]["es"])

    def test_the_texts_say_what_the_figure_is_and_cite_the_ministry(self):
        l = self.lenses["surgery_wait"]
        self.assertIn("no el tiempo desde que se entra en lista hasta la operación", l["note"]["es"])
        self.assertIn("«cada administración es responsable de la veracidad de los datos", l["note"]["es"])
        self.assertIn("not the time from being listed to the operation", l["note"]["en"])
        d = l["description"]
        self.assertIn("se rectificó el 24 de septiembre de 2026 por los datos de la lista quirúrgica de "
                      "Castilla-La Mancha", d["es"])
        self.assertIn("al menos 100 pacientes, una convención nuestra", d["es"])
        self.assertIn("tarjeta sanitaria", d["en"])
        self.assertIn("La lente Hospital", d["es"])
        self.assertIn("no anota cuándo los cambia una comunidad", d["es"])
        self.assertIn("«se han subsanado en la serie algunos datos incorrectos de años previos»", d["es"])

    def test_the_descriptions_read_as_sentences(self):
        for l in self.lenses.values():
            for lang in ("es", "en"):
                text = l["description"][lang]
                self.assertIsNone(re.search(r"[.;:][^\s\d»”)]", text), (l["id"], lang, text))
                self.assertNotIn("  ", text)

    def test_each_lens_says_its_own_scale_and_only_surgery_its_rectification(self):
        surgery, consult = (self.lenses[k]["description"] for k in ("surgery_wait", "specialist_wait"))
        self.assertIn("los seis meses que el informe usa de umbral para la cirugía", surgery["es"])
        self.assertIn("la escala de la espera quirúrgica", consult["es"])
        self.assertIn("para las consultas usa 60 días", consult["es"])
        self.assertIn("for consultations it uses 60 days", consult["en"])
        self.assertNotIn("rectific", consult["es"])
        self.assertNotIn("rectified", consult["en"])
        self.assertIn("surgical-list data", surgery["en"])


class CheckTest(unittest.TestCase):
    def run_check(self, lenses: list | None, files: dict | None = None) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            (web / "world.json").write_text(json.dumps({"states": [{"fips": s} for s in WORLD["states"]],
                                                        "owner": WORLD["owner"]}))
            if lenses is not None:
                (web / "lenses.json").write_text(json.dumps({"lenses": json.loads(json.dumps(lenses))}))
            for name, doc in (files or {}).items():
                (web / f"{name}.json").write_text(json.dumps(doc))
            return le.check(web)

    def built(self, **kw) -> tuple[list, dict]:
        lenses, files = le.lenses(WORLD, interim(**kw))
        return json.loads(json.dumps(lenses)), json.loads(json.dumps(files))

    def levels(self, lines) -> list[str]:
        return [level for level, _ in lines]

    def test_the_built_lenses_pass(self):
        self.assertEqual(self.levels(self.run_check(*self.built())), ["PASS"])

    def test_a_tampered_hex_fails(self):
        lenses, files = self.built()
        lenses[0]["values"][1] = 50
        lines = self.run_check(lenses, files)
        self.assertTrue(any(lv == "FAIL" and "not their community's days" in m for lv, m in lines), lines)

    def test_a_national_that_is_not_the_sns_row_fails(self):
        lenses, files = self.built()
        lenses[1]["national"] = 101
        self.assertIn("FAIL", self.levels(self.run_check(lenses, files)))

    def test_a_values_array_of_the_wrong_length_fails(self):
        lenses, files = self.built()
        lenses[0]["values"].pop()
        lines = self.run_check(lenses, files)
        self.assertTrue(any(lv == "FAIL" and "5 values for 6 hexes" in m for lv, m in lines), lines)

    def test_a_missing_lens_or_file_fails(self):
        lenses, files = self.built()
        self.assertIn("FAIL", self.levels(self.run_check(lenses[:1], files)))
        self.assertIn("FAIL", self.levels(self.run_check(lenses, {})))

    def test_a_newer_published_cut_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(*self.built(latest_published="2026-06-30"))),
                         ["NOTE", "NOTE", "PASS"])

    def test_nothing_to_check_on_the_us_map(self):
        self.assertEqual(le.check(Path("/nonexistent")), [])


class NovedadesTest(unittest.TestCase):
    INDEX = {"41": 0, "28": 1, "51": 2, "52": 3}

    def test_the_item_compares_the_same_cut_a_year_earlier(self):
        it = nv.listas_espera(sized(interim()), self.INDEX)
        self.assertEqual((it["id"], it["kind"], it["source"], it["date"], it["previous_date"], it["lens"]),
                         ("listas_espera-2025-12", "listas_espera", "sisle_listas_espera", "2025-12-31", "2024-12-31",
                          "surgery_wait"))
        # one figure and its comparison; the cuts are in the period line and the first line (E372)
        self.assertEqual(it["title"]["es"], "Espera quirúrgica media: 122 días, 4 menos que un año antes")
        self.assertEqual(it["title"]["en"], "Mean surgical wait: 122 days, 4 fewer than a year earlier")
        self.assertEqual(it["lines"][0]["text"]["es"], "A 31 de diciembre de 2025, 122 días; a 31 de diciembre de 2024, 126")
        self.assertEqual(it["lines"][1]["text"]["es"], "Espera para el especialista: 102 días, 3 menos que a 31 de "
                                                       "diciembre de 2024 (105)")
        self.assertEqual(it["values"], {"now": 122, "before": 126, "unit": "days"})
        # Every community rose 10 days: the three first by code, outlined by their provinces on the map.
        rose = it["lines"][2]
        self.assertEqual(rose["text"]["es"], "Más subieron: Andalucía (+10 días, hasta 100), Aragón (+10 días, hasta "
                                             "101), Asturias (+10 días, hasta 102)")
        self.assertEqual(rose["text"]["en"], "Largest rises: Andalusia (+10 days, to 100), Aragon (+10 days, to 101), "
                                             "Asturias (+10 days, to 102)")
        self.assertEqual(rose["states"], [0])
        self.assertEqual(len(it["lines"]), 3)

    def test_small_lists_do_not_move_the_item(self):
        src = interim()
        melilla = src["lists"]["surgery"]["communities"]["19"]
        melilla["latest"]["patients"] = nv.MIN_LIST - 1
        melilla["series"]["2024-12-31"]["days"] = 95  # 55 days more than now
        self.assertNotIn("Melilla", json.dumps(nv.listas_espera(src, self.INDEX), ensure_ascii=False))
        melilla["latest"]["patients"] = nv.MIN_LIST
        falls = nv.listas_espera(src, self.INDEX)["lines"][3]
        self.assertEqual(falls["text"]["es"], "Más bajaron: Melilla (−55 días, hasta 40)")
        self.assertEqual(falls["states"], [3])

    def test_the_check_ties_the_item_to_its_lens(self):
        it = nv.listas_espera(sized(interim()), self.INDEX)
        lenses = {"lenses": [{"id": "surgery_wait", "national": 122, "sisle": {"cut": "2025-12-31"}}]}
        self.assertEqual(nv.cross_checks({"listas_espera": it}, lambda name: lenses), [])
        lenses["lenses"][0]["national"] = 121
        self.assertIn("listas_espera: 122 days on 2025-12-31, lens surgery_wait 121 on 2025-12-31",
                      nv.cross_checks({"listas_espera": it}, lambda name: lenses))
        lenses["lenses"][0].update(national=122, sisle={"cut": "2024-12-31"})
        self.assertTrue(nv.cross_checks({"listas_espera": it}, lambda name: lenses))
        self.assertTrue(nv.cross_checks({"listas_espera": it}, lambda name: {"lenses": []}))

    def test_no_item_without_the_previous_cut(self):
        self.assertIsNone(nv.listas_espera(interim(previous=False), self.INDEX))

    def test_it_is_a_kind_of_the_feed(self):
        self.assertIn("listas_espera", nv.KINDS)
        self.assertIn("sisle_listas_espera", nv.REQUIRES)


if __name__ == "__main__":
    unittest.main()
