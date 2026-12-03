"""The State's wheat silos: the two sources (pipeline/sources/es/silos.py), the PDF transcription tool
(pipeline/sources/es/tools/fega_silos_pdf.py) and the builder (pipeline/build/spain_silos.py). Fixtures under
tests/fixtures/silos: a SPARQL answer cut from the real one (ten items), FEGA's page reduced to its sentences, the owned
table as pdftotext prints it, and five rows of the sold table with the buyer, the way of sale and the price replaced.
Nothing here touches the network."""

import csv
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from pipeline.build import spain_silos as B
from pipeline.core.paths import ROOT
from pipeline.sources.es import silos as S

FIXTURES = ROOT / "tests" / "fixtures" / "silos"
WEB = ROOT / "sites" / "es" / "data"
_spec = importlib.util.spec_from_file_location("fega_silos_pdf", ROOT / "pipeline/sources/es/tools/fega_silos_pdf.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def temp_dir(case: unittest.TestCase) -> Path:
    tmp = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp)
    return tmp


def raw_dir(case: unittest.TestCase, src, folder: Path) -> None:
    patch = mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=folder)
    patch.start()
    case.addCleanup(patch.stop)


class WikidataTest(unittest.TestCase):
    def test_year_of_reads_the_first_four_characters(self):
        self.assertEqual(S.year_of("1957-01-01T00:00:00Z"), 1957)  # a year-precision date as WDQS sends it
        self.assertEqual(S.year_of("1957-00-00"), 1957)
        self.assertIsNone(S.year_of(None))
        self.assertIsNone(S.year_of("http://www.wikidata.org/.well-known/genid/x"))  # «unknown value»

    def test_kinds_come_from_p31(self):
        self.assertEqual(S.kind_of({S.SILO}), "s")
        self.assertEqual(S.kind_of({S.GRANARY}), "g")
        self.assertEqual(S.kind_of({S.CASTLE, S.SILO}), "z")
        self.assertIsNone(S.kind_of({S.CASTLE}))
        self.assertIsNone(S.kind_of({"Q5"}))

    def process(self):
        src = S.WikidataSilos()
        tmp = temp_dir(self)
        shutil.copy(FIXTURES / "network.json", tmp / S.FILE)
        raw_dir(self, src, tmp)
        manifest = {S.FILE: {"retrieved": "2026-12-03T10:00:00+00:00"}}
        with mock.patch("pipeline.sources.es.silos.read_manifest", return_value=manifest):
            return src.process()

    def test_process(self):
        out = self.process()
        items = {i["qid"]: i for i in out["items"]}
        self.assertEqual((len(items), out["retrieved"], out["vintage"]), (10, "2026-12-03", "Wikidata, 2026-12-03"))
        cordoba = items["Q19950632"]
        self.assertEqual((cordoba["name"], cordoba["kind"], cordoba["year"], cordoba["type"], cordoba["area"],
                          cordoba["wiki"], cordoba["demolished"]),
                         ("silo de Córdoba", "s", 1950, "T", 3830.0, "Silo de Córdoba", False))
        # A castle fitted out as a store: its own inception (1300) and the network's (1956); the network's counts.
        castle = items["Q1049226"]
        self.assertEqual((castle["kind"], castle["year"], castle["type"]), ("z", 1956, "Z"))
        self.assertTrue(items["Q99765475"]["demolished"])  # Málaga's silo
        self.assertEqual(items["Q99062817"]["points"], [])  # Toledo's granary has no point
        self.assertIsNone(items["Q99439547"]["year"])  # Treviño's granary has no year
        self.assertEqual(items["Q99938175"]["area"], None)  # Aliud's silo has no floor area

    def test_left_out_by_reason(self):
        items = self.process()["items"] + [{"qid": "Q1", "name": "x", "kind": None, "points": [[0, 40]], "year": 1950}]
        far = {"Q19950632"}  # stands for a point the grid has no land hex for
        place = lambda lon, lat: None if (lon, lat) == (-4.80027, 37.88426) else 7
        units, left = B.units_of(items, place)
        self.assertEqual(left, {"no_coordinates": 2, "no_year": 1, "other_class": 1, "outside": len(far)})
        self.assertEqual(len(units) + sum(left.values()), len(items))
        self.assertEqual([u["year"] for u in units], sorted(u["year"] for u in units))  # in year order
        self.assertTrue(all(u["cell"] == 7 for u in units))

    def test_a_unit_without_a_spanish_label_stops_the_build(self):
        item = {"qid": "Q9", "name": None, "kind": "s", "points": [[0, 40]], "year": 1950}
        with self.assertRaisesRegex(ValueError, "Q9 has no Spanish label"):
            B.units_of([item], lambda lon, lat: 1)


class FegaPageTest(unittest.TestCase):
    PAGE = (FIXTURES / "silos-parcelas.html").read_text(encoding="utf-8")

    def test_totals_are_read_from_the_page(self):
        self.assertEqual(S.totals(self.PAGE), {"silos": 663, "graneros": 275, "tonnes": 2684947, "from": 1945,
                                               "to": 1986, "red_basica": 98, "sale_from": 2014, "page_units": 21,
                                               "updated": "2026-02-18"})

    def test_a_changed_sentence_fails(self):
        for old, new, name in (("663 silos", "663 almacenes", "built"), ("con 98 unidades", "de 98 unidades", "basic"),
                               ("dispone de 21", "tiene 21", "now"), ("18/02/2026", "18-02-2026", "updated")):
            with self.subTest(name), self.assertRaisesRegex(ValueError, f"'{name}' is not there once"):
                S.totals(self.PAGE.replace(old, new))

    def test_a_sentence_twice_fails(self):
        twice = self.PAGE.replace("</article>", "<p>Actualmente el FEGA dispone de 18 unidades de almacenamiento</p></article>")
        with self.assertRaisesRegex(ValueError, "'now' is not there once \\(2 matches\\)"):
            S.totals(twice)


class FegaCsvTest(unittest.TestCase):
    TEXT = S.CSV_PATH.read_text(encoding="utf-8")

    def test_the_committed_csv(self):
        hashes, total, printed, rows = S.read_csv(self.TEXT)
        self.assertEqual(set(hashes), {S.OWNED_PDF, S.SOLD_PDF})
        self.assertEqual(total, {"units": 18, "silos": 24, "tonnes": 146100})
        owned = [r for r in rows if r["list"] == S.OWNED]
        sold = [r for r in rows if r["list"] == S.SOLD]
        self.assertEqual((len(owned), sum(r["silos"] for r in owned), sum(sum(r["tonnes"]) for r in owned)), (18, 24, 146100))
        self.assertTrue(all(len(r["tonnes"]) == r["silos"] for r in owned))
        self.assertEqual((len(sold), printed), (81, 80))
        self.assertTrue(all(2015 <= r["deed_year"] <= 2026 for r in sold))
        self.assertFalse([r for r in sold if "GRANADA" in r["locality"] and "RUAL" in r["locality"]])  # plots left out

    def test_no_buyer_or_price_column(self):
        header = next(line for line in self.TEXT.splitlines() if not line.startswith("#"))
        self.assertEqual(header, "list,locality,province,silos,capacity_t,deed_year,qids")

    def test_the_crosswalk_joins_and_leaves_ambiguous_towns_without_items(self):
        rows = {r["locality"]: r for r in S.read_csv(self.TEXT)[3] if r["list"] == S.OWNED}
        self.assertEqual(rows["BADAJOZ CAPITAL"]["qids"], ["Q99302321", "Q99302330"])  # two silos, both named
        self.assertEqual(rows["ALIUD"]["qids"], ["Q99938175"])
        self.assertEqual(rows["BARBASTRO"]["qids"], [])  # three silos in FEGA's table, two in Wikidata
        self.assertEqual(rows["BARBASTRO"]["tonnes"], [3000, 800, 3250])  # its capacity stays on the town's row
        self.assertEqual(rows["SANTA MARTAS"]["qids"], ["Q99662233"])  # «Santas Martas» in Wikidata, its only silo

    def test_fega_marks(self):
        fega = {"owned": {"rows": [{"qids": ["Q1", "Q2"], "tonnes": [7000, 3000], "silos": 2}, {"qids": [], "tonnes": [5], "silos": 1}]},
                "sold": {"rows": [{"qids": ["Q3"], "deed_year": 2017}, {"qids": ["Q3"], "deed_year": 2022},
                                  {"qids": ["Q4", "Q5"], "deed_year": 2020}, {"qids": ["Q4", "Q5"], "deed_year": 2021}]}}
        marks = B.fega_marks(fega)
        # Q4 and Q5 are two units of one town and two deeds (Lerma): each is one of the 2, not a unit sold twice.
        self.assertEqual(marks, {"Q1": {"s": "owned", "t": 10000, "n": 2}, "Q2": {"s": "owned", "t": 10000, "n": 2},
                                 "Q3": {"s": "sold", "y": [2017, 2022]}, "Q4": {"s": "sold", "y": [2020, 2021], "g": 2},
                                 "Q5": {"s": "sold", "y": [2020, 2021], "g": 2}})
        fega["sold"]["rows"].append({"qids": ["Q1"], "deed_year": 2020})
        with self.assertRaisesRegex(ValueError, "Q1 is both owned and sold"):
            B.fega_marks(fega)

    def test_province_of_is_the_municipality_of_the_point(self):
        # A border hex belongs to one province; a unit on it stands in the municipality its point falls in.
        placer = mock.Mock(proj=lambda lon, lat: (lon, lat))
        placer.index.locate = lambda x, y: 1 if x > 0 else -1
        towns = [{"state_fips": "31"}, {"state_fips": "26"}]
        self.assertEqual(B.province_of(placer, towns, (1.0, 42.0)), "26")
        self.assertIsNone(B.province_of(placer, towns, (-1.0, 42.0)))  # no municipality: the build takes the hex's

    def test_place_names(self):
        name = B.place_names([{"name": "Cáceres", "state_fips": "10"}, {"name": "Ejea de los Caballeros", "state_fips": "50"},
                              {"name": "Daroca de Rioja", "state_fips": "26"}])
        self.assertEqual(name("CACERES - CAPITAL", "CÁCERES"), ("Cáceres (capital)", "Cáceres"))  # SIANE's accents
        self.assertEqual(name("BADAJOZ CAPITAL", "BADAJOZ"), ("Badajoz (capital)", "Badajoz"))  # not in SIANE: title case
        self.assertEqual(name("EJEA DE LOS CABALLEROS", "ZARAGOZA"), ("Ejea de los Caballeros", "Zaragoza"))
        self.assertEqual(name("OSMA LA RASA", "SORIA"), ("Osma la Rasa", "Soria"))
        self.assertEqual(name("DAROCA", "ZARAGOZA"), ("Daroca", "Zaragoza"))  # another province's municipality is not taken
        self.assertEqual(name("SANTA MARTAS", "LEON"), ("Santa Martas", "León"))
        with self.assertRaisesRegex(ValueError, "'ATLANTIDA' is not a province"):
            name("X", "ATLANTIDA")


class FegaProcessTest(unittest.TestCase):
    """process() refuses a cached PDF that is not the one the CSV was read from."""

    def setUp(self):
        self.src = S.FegaSilos()
        self.tmp = temp_dir(self)
        raw_dir(self, self.src, self.tmp)
        shutil.copy(FIXTURES / "silos-parcelas.html", self.tmp / S.PAGE_FILE)
        for name in (S.OWNED_PDF, S.SOLD_PDF):
            (self.tmp / name).write_bytes(name.encode())
        csv_text = S.CSV_PATH.read_text(encoding="utf-8")
        for name in (S.OWNED_PDF, S.SOLD_PDF):
            real = S.read_csv(csv_text)[0][name]
            csv_text = csv_text.replace(real, hashlib.sha256(name.encode()).hexdigest())
        self.csv = self.tmp / "fega_silos.csv"
        self.csv.write_text(csv_text, encoding="utf-8")
        manifest = {S.PAGE_FILE: {"retrieved": "2026-12-03T10:00:00+00:00"}}
        for p in (mock.patch.object(S, "CSV_PATH", self.csv),
                  mock.patch("pipeline.sources.es.silos.read_manifest", return_value=manifest)):
            p.start()
            self.addCleanup(p.stop)

    def test_process(self):
        out = self.src.process()
        self.assertEqual((out["vintage"], out["retrieved"], out["owned"]["as_of"]), ("FEGA, 2026-02-18", "2026-12-03", "2026-02"))
        self.assertEqual(out["owned"]["total"]["tonnes"], 146100)
        self.assertEqual(len(out["sold"]["rows"]), 81)
        self.assertEqual(out["page"]["page_units"], 21)

    def test_a_changed_pdf_is_refused(self):
        (self.tmp / S.SOLD_PDF).write_bytes(b"a newer table")
        with self.assertRaisesRegex(RuntimeError, f"{S.SOLD_PDF} has changed"):
            self.src.process()

    def test_rows_that_do_not_add_up_are_refused(self):
        self.csv.write_text(self.csv.read_text(encoding="utf-8").replace("ALIUD,SORIA,1,30000", "ALIUD,SORIA,1,3000"),
                            encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "do not add up to its TOTAL line"):
            self.src.process()


class ToolTest(unittest.TestCase):
    """tools/fega_silos_pdf.py on pdftotext -layout text."""

    OWNED = (FIXTURES / "owned.txt").read_text(encoding="utf-8")
    SOLD = (FIXTURES / "sold.txt").read_text(encoding="utf-8")

    def test_owned(self):
        units, total = tool.read_owned(self.OWNED)
        self.assertEqual(total, {"units": 18, "silos": 24, "tonnes": 146100})
        by = {u["locality"]: u for u in units}
        self.assertEqual(len(units), 18)
        # Several silos: one capacity on the unit's line, the others above and below it.
        self.assertEqual(by["BARBASTRO"]["tonnes"], [3000, 800, 3250])
        self.assertEqual(by["ROA"]["tonnes"], [4700, 1900])
        self.assertEqual(by["AZUAGA"]["tonnes"], [4100, 1400, 700])
        self.assertEqual(by["BADAJOZ CAPITAL"]["tonnes"], [7000, 3000])
        self.assertEqual((by["SEPULVEDA"]["name"], by["ALIUD"]["tonnes"]), ("SEPÚLVEDA", [30000]))

    def test_owned_stops_when_a_capacity_is_missing(self):
        with self.assertRaisesRegex(ValueError, "capacit"):
            tool.read_owned(self.OWNED.replace("                                                                     1.900\n", ""))

    def test_sold(self):
        rows, count = tool.read_sold(self.SOLD)
        self.assertEqual(count, 4)
        self.assertEqual([(r["name"], r["province"], r["deed_year"]) for r in rows],
                         [("LA PUEBLA DE HIJAR", "TERUEL", 2015), ("VILLAFRANCA DE LOS BARROS", "BADAJOZ", 2016),
                          ("SELGUA", "HUESCA", 2017), ("DON BENITO AVDA BADAJOZ", "BADAJOZ", 2021),
                          ("NAVALCARNERO", "MADRID", 2023)])  # its dates on the line after the long buyer
        self.assertTrue(all(set(r) == {"locality", "name", "province", "deed_year"} for r in rows))

    def test_sold_stops_on_a_row_without_a_date(self):
        broken = self.SOLD.replace("    14/02/2017    21/03/2017", "")
        with self.assertRaisesRegex(ValueError, "without a date"):
            tool.read_sold(broken)

    def test_main_writes_no_buyer_and_no_price(self):
        tmp = temp_dir(self)
        for name in ("owned", "sold"):
            shutil.copy(FIXTURES / f"{name}.txt", tmp / f"{name}.txt")
            (tmp / f"{name}.pdf").write_bytes(name.encode())
        dest = tmp / "out.csv"
        with redirect_stdout(io.StringIO()):
            tool.main([str(tmp / "owned.txt"), str(tmp / "sold.txt"), str(dest)])
        text = dest.read_text(encoding="utf-8")
        self.assertNotIn("COMPRADOR", text)
        self.assertNotRegex(text, r"\d\.\d{3},\d\d")  # no price, no plot surface
        self.assertIn(f"# file=owned.pdf sha256={hashlib.sha256(b'owned').hexdigest()}", text)
        _, total, printed, rows = S.read_csv(text)
        self.assertEqual((total["tonnes"], printed, len(rows)), (146100, 4, 23))
        self.assertEqual([r["qids"] for r in rows if r["locality"] == "BADAJOZ CAPITAL"], [["Q99302321", "Q99302330"]])
        header = next(csv.reader([next(line for line in text.splitlines() if not line.startswith("#"))]))
        self.assertEqual(header, ["list", "locality", "province", "silos", "capacity_t", "deed_year", "qids"])

    def test_main_stops_when_the_printed_count_changes(self):
        tmp = temp_dir(self)
        shutil.copy(FIXTURES / "owned.txt", tmp / "owned.txt")
        (tmp / "sold.txt").write_text(self.SOLD.replace("                             4\n", "                             5\n"))
        with self.assertRaises(SystemExit) as e:
            tool.main([str(tmp / "owned.txt"), str(tmp / "sold.txt"), str(tmp / "out.csv")])
        self.assertIn("the gap is no longer", str(e.exception))
        self.assertFalse((tmp / "out.csv").exists())


class WebFileTest(unittest.TestCase):
    """Spain's silos.json as the pipeline wrote it, and check()."""

    DOC = json.loads((WEB / "silos.json").read_text())

    def test_no_buyer_and_no_price_reach_the_web(self):
        text = (WEB / "silos.json").read_text() + (WEB / "silos.en.json").read_text()
        for word in ('"buyer"', '"comprador"', '"price"', '"importe"', "SUBASTA", "ADJUDICACI", "ARENTO", "GUISSONA"):
            self.assertNotIn(word, text)  # no field and none of the sold table's buyers, ways of sale or prices
        self.assertNotRegex(text, r"\d\.\d{3},\d\d")
        self.assertEqual(set(self.DOC["fega"]["sold"]), {"rows", "printed", "by_year", "url"})

    def test_the_contract(self):
        d = self.DOC
        self.assertEqual(d["sources"], ["wikidata_silos", "fega_silos"])
        self.assertEqual({k: d["fega"][k] for k in ("silos", "graneros", "tonnes", "from", "to", "red_basica", "page_units")},
                         {"silos": 663, "graneros": 275, "tonnes": 2684947, "from": 1945, "to": 1986, "red_basica": 98,
                          "page_units": 21})
        self.assertEqual((d["fega"]["owned"]["units"], d["fega"]["owned"]["silos"], d["fega"]["owned"]["tonnes"]), (18, 24, 146100))
        # 81 dated sales; FEGA prints 80 under its table and does not say what the 80 counts.
        self.assertEqual((d["fega"]["sold"]["rows"], d["fega"]["sold"]["printed"]), (81, 80))
        self.assertEqual(sum(d["fega"]["sold"]["by_year"].values()), d["fega"]["sold"]["rows"])
        self.assertEqual(d["years"], [min(d["units"]["year"]), max(d["units"]["year"])])  # the slider ends on a year with units
        rows = {r["locality"]: r["province"] for r in d["fega"]["owned"]["rows"]}
        self.assertEqual((rows["Cáceres (capital)"], rows["Villalón de Campos"]), ("Cáceres", "Valladolid"))
        self.assertFalse([n for n in rows if n.isupper()])  # no locality in FEGA's capitals
        n = len(d["units"]["qid"])
        self.assertEqual(set(d["units"]), {"qid", "name", "kind", "type", "year", "cell", "area", "demolished", "wiki", "fega"})
        self.assertTrue(all(len(v) == n for v in d["units"].values()))
        self.assertEqual(d["units"]["year"], sorted(d["units"]["year"]))  # a year's units are a prefix of the file
        self.assertEqual(sum(sum(v.values()) for v in d["by_year"].values()), n)
        # A sold unit gets years, an owned one its row's tonnes; nothing else.
        for m in d["units"]["fega"]:
            if m is not None:
                self.assertIn(set(m), ({"s", "t", "n"}, {"s", "y"}, {"s", "y", "g"}))
        lerma = [d["units"]["fega"][d["units"]["qid"].index(q)] for q in ("Q99437890", "Q99437946")]
        self.assertEqual(lerma, [{"s": "sold", "y": [2020, 2021], "g": 2}] * 2)
        self.assertEqual(json.loads((WEB / "silos.en.json").read_text())["kinds"]["1"]["name"], "Granary")


class CheckTest(unittest.TestCase):
    def web(self, edit=None):
        tmp = temp_dir(self)
        shutil.copy(WEB / "world.json", tmp / "world.json")
        doc = json.loads((WEB / "silos.json").read_text())
        if edit:
            edit(doc)
        (tmp / "silos.json").write_text(json.dumps(doc))
        return tmp, doc

    def run_check(self, web, doc):
        items = [{}] * (len(doc["units"]["qid"]) + sum(doc["left_out"].values()))
        with mock.patch("pipeline.build.spain_silos.load_interim", return_value={"items": items}):
            return B.check(web)

    def test_pass(self):
        got = self.run_check(*self.web())
        self.assertEqual(got[-1][0], "PASS", got)
        self.assertIn("FEGA's page says 21 units, its table lists 18", " ".join(m for _, m in got))

    def test_fail(self):
        def move_cordoba(d):
            d["units"]["cell"][d["units"]["qid"].index(B.CORDOBA[0])] = d["units"]["cell"][0]

        cases = {
            "columns of another length": lambda d: d["units"]["area"].pop(),
            "outside": lambda d: d["units"]["year"].__setitem__(0, 1900),
            "do not add up to": lambda d: d["by_year"]["silos"].__setitem__("1945", 2),
            "domain_max": lambda d: d.__setitem__("domain_max", 99),
            "the silo of Córdoba": move_cordoba,
            "a buyer or a price": lambda d: d["fega"]["sold"].__setitem__("buyer", ["x"]),
            "FEGA's owned rows": lambda d: d["fega"]["owned"].__setitem__("tonnes", 1),
            "FEGA's sales": lambda d: d["fega"]["sold"].__setitem__("printed", d["fega"]["sold"]["rows"] + 1),
        }
        for want, edit in cases.items():
            with self.subTest(want):
                got = self.run_check(*self.web(edit))
                self.assertEqual(got[-1][0], "FAIL", got)
                self.assertIn(want, got[-1][1])

    def test_a_missing_file_is_a_note_on_spain_and_nothing_elsewhere(self):
        tmp = temp_dir(self)
        (tmp / "world.json").write_text(json.dumps({"country": {"id": "es"}}))
        self.assertEqual(B.check(tmp)[0][0], "NOTE")
        (tmp / "world.json").write_text(json.dumps({"country": {"id": "us"}}))
        self.assertEqual(B.check(tmp), [])


if __name__ == "__main__":
    unittest.main()
