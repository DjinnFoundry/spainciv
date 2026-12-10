"""Lens files (pipeline/build/lens_files.py, DECISIONS A178-A180): which lenses keep their values in lenses.json and
which in data/lenses/<id>.json, with the labels and names that go along (A466) and an overlay per language, how they
are written and read back, the United States left as it was, and the checks on lenses.json's budget, each file's
limit, its overlays and Cloudflare's 25 MiB."""

import gzip
import json
import random
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from pipeline.build import lens_files as LF
from pipeline.core import lang, store
from pipeline.core.paths import ROOT
from pipeline.countries import COUNTRIES, using
from pipeline.countries.base import LensFiles

RULE = LensFiles(eager=("density",), min_gzip=200, budget={"lenses.json": 50_000, "lenses.en.json": 10_000}, file_gzip=5_000)
rng = random.Random(7)
BIG = [round(rng.random() * 1000, 1) for _ in range(400)]  # well over 200 bytes gzipped
SMALL = [0] * 400


def lens(lid, values, **extra):
    return {"id": lid, "group": "people", "name": lid, "values": values, **extra}


def doc(*lenses):
    return {"vintage": "x", "groups": [{"id": "people", "name": "People"}], "lenses": list(lenses)}


class Rule(unittest.TestCase):
    def test_big_values_go_to_a_file_unless_the_lens_is_eager(self):
        base, files = LF.split(doc(lens("density", BIG), lens("income", BIG), lens("beaches", SMALL)), RULE)
        self.assertEqual(list(files), ["income"])
        by = {l["id"]: l for l in base["lenses"]}
        self.assertEqual(by["income"].get("values_from"), "lenses/income")
        self.assertNotIn("values", by["income"])
        self.assertEqual(by["density"]["values"], BIG)  # eager: the first lens of the dock
        self.assertEqual(by["beaches"]["values"], SMALL)  # small: one request more would cost more than it saves
        # values_from takes the place of values among the keys
        self.assertEqual(list(by["income"]), ["id", "group", "name", "values_from"])

    def test_a_lens_long_to_parse_goes_to_a_file_however_well_it_compresses(self):
        # min_raw: a lens of nulls and repeated labels gzips to little but is still parsed in full on every visit (A487)
        rule = LensFiles(min_gzip=200, min_raw=1_000)
        labels = [[0]] * 400
        base, files = LF.split(doc(lens("beaches", SMALL, names=["Playa"], labels=labels), lens("tiny", [0] * 10)), rule)
        self.assertEqual(files, {"beaches": {"values": SMALL, "labels": labels, "names": ["Playa"]}})
        self.assertEqual(base["lenses"][1]["values"], [0] * 10)
        self.assertEqual(LF.check_split(base, rule), [])  # nothing left inline that the rule would move

    def test_a_country_without_lens_files_keeps_everything_in_lenses_json(self):
        d = doc(lens("income", BIG))
        base, files = LF.split(d, None)
        self.assertEqual((base, files), (d, {}))

    def test_a_values_by_state_lens_keeps_its_compact_values_in_its_file(self):
        per_state = [round(rng.random(), 3) for _ in range(300)]
        _, files = LF.split(doc(lens("votes", per_state, values_by="state")), RULE)
        self.assertEqual(files["votes"], {"values": per_state})

    def test_the_labels_and_names_of_a_lazy_lens_go_with_its_values(self):
        labels = [[0], None, [1, 0]] * 100
        museums = lens("museums", BIG, names=["Prado", "Thyssen"], labels=labels)
        beaches = lens("beaches", SMALL, names=["Playa"], labels=[[0]] * 400)  # in lenses.json: its labels stay there
        base, files = LF.split(doc(museums, beaches), RULE)
        self.assertEqual(files, {"museums": {"values": BIG, "labels": labels, "names": ["Prado", "Thyssen"]}})
        by = {l["id"]: l for l in base["lenses"]}
        self.assertEqual(list(by["museums"]), ["id", "group", "name", "values_from"])
        self.assertEqual((by["beaches"]["labels"], by["beaches"]["names"]), ([[0]] * 400, ["Playa"]))

    def test_the_names_of_a_lazy_lens_without_labels_go_too(self):
        """A lens whose names a legend lists (fly_to) and no hex labels: the names still wait for the values."""
        _, files = LF.split(doc(lens("zones", BIG, names=["Zona"], fly_to=[0])), RULE)
        self.assertEqual(files["zones"], {"values": BIG, "names": ["Zona"]})

    def test_labels_and_names_another_lens_reads_stay_in_lenses_json(self):
        labels = [[0]] * 400
        base, files = LF.split(doc(lens("fiestas", BIG, names=["San Fermín"], labels=labels),
                                   lens("fiestas_mes", BIG, labels_from="fiestas")), RULE)
        self.assertEqual(files["fiestas"], {"values": BIG})
        self.assertEqual((base["lenses"][0]["labels"], base["lenses"][0]["names"]), (labels, ["San Fermín"]))


class WriteAndLoad(unittest.TestCase):
    def build(self, d, rule=RULE, folder=None):
        tmp = folder or Path(self.enterContext(tempfile.TemporaryDirectory()))
        with using("es", web_data_dir=tmp, lens_files=rule), unittest.mock.patch("builtins.print"):
            LF.write(d)
            back = LF.load()
        return tmp, back

    def test_written_and_read_back_whole(self):
        d = doc(lens("density", BIG), lens("income", BIG), lens("beaches", SMALL))
        tmp, back = self.build(json.loads(json.dumps(d)))
        self.assertEqual(sorted(p.name for p in (tmp / "lenses").iterdir()), ["income.en.json", "income.json"])
        self.assertEqual(json.loads((tmp / "lenses" / "income.json").read_text()), {"values": BIG})
        # numbers: an empty overlay, so the browser loads every lens file alike (A466)
        self.assertEqual(json.loads((tmp / "lenses" / "income.en.json").read_text()), {})
        self.assertEqual([l["values"] for l in back["lenses"]], [BIG, BIG, SMALL])
        # every reader of the web data gets the values: store.read_web, with or without the languages
        with using("es", web_data_dir=tmp, lens_files=RULE):
            self.assertEqual(store.load_web("lenses.json")["lenses"][1]["values"], BIG)
            self.assertEqual(LF.load(texts=True)["lenses"][1]["values"], BIG)

    def test_labels_and_names_are_read_back_with_the_values(self):
        labels = [[0], None] * 200
        d = doc(lens("museums", BIG, names=["Prado", lang.tr("Museo del Ejército", "Army Museum")], labels=labels))
        tmp, back = self.build(d)
        self.assertEqual(json.loads((tmp / "lenses" / "museums.json").read_text()),
                         {"values": BIG, "labels": labels, "names": ["Prado", "Museo del Ejército"]})
        self.assertEqual(json.loads((tmp / "lenses" / "museums.en.json").read_text()), {"names": {"1": "Army Museum"}})
        raw = json.loads((tmp / "lenses.json").read_text())["lenses"][0]
        self.assertFalse({"labels", "names"} & raw.keys())
        self.assertEqual(back["lenses"][0]["labels"], labels)
        self.assertEqual(back["lenses"][0]["names"], ["Prado", "Museo del Ejército"])
        # with the texts, as a builder that writes lenses.json again reads it: the names in both languages
        with using("es", web_data_dir=tmp, lens_files=RULE):
            names = LF.load(texts=True)["lenses"][0]["names"]
        self.assertEqual([lang.pick(n, "en") for n in names], ["Prado", "Army Museum"])

    def test_a_file_left_from_an_earlier_build_goes(self):
        tmp, _ = self.build(doc(lens("income", BIG), lens("poverty", BIG)))
        self.build(doc(lens("income", BIG), lens("poverty", SMALL)), folder=tmp)
        self.assertEqual(sorted(p.name for p in (tmp / "lenses").iterdir()), ["income.en.json", "income.json"])

    def test_the_united_states_writes_lenses_json_byte_for_byte_as_before(self):
        d = doc(lens("density", BIG), lens("income", BIG))
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            with using("us", web_data_dir=tmp), unittest.mock.patch("builtins.print"):
                self.assertIsNone(COUNTRIES["us"].lens_files)
                LF.write(d)
                store.write_web("plain.json", d)
            self.assertEqual((tmp / "lenses.json").read_bytes(), (tmp / "plain.json").read_bytes())
            self.assertFalse((tmp / "lenses").exists())

    def test_a_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "lenses.json").write_text(json.dumps(doc({"id": "income", "values_from": "lenses/income"})))
            with self.assertRaises(FileNotFoundError):
                store.read_web(Path(t), "lenses.json")


class Check(unittest.TestCase):
    def check(self, d, rule=RULE, tweak=None):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            with using("es", web_data_dir=tmp, lens_files=rule), unittest.mock.patch("builtins.print"):
                LF.write(d)
                if tweak:
                    tweak(tmp)
                return LF.check(tmp)

    def fails(self, out):
        return [m for level, m in out if level == "FAIL"]

    def test_a_good_split_passes_with_the_budgets(self):
        out = self.check(doc(lens("density", BIG), lens("income", BIG)))
        self.assertEqual(self.fails(out), [])
        msgs = " | ".join(m for _, m in out)
        self.assertIn("lenses.json:", msgs)
        self.assertIn("budget 50 kB", msgs)
        self.assertIn("1 lens files", msgs)

    def test_lenses_json_over_its_budget_fails(self):
        out = self.check(doc(lens("density", BIG)), LensFiles(eager=("density",), min_gzip=200, budget={"lenses.json": 100}))
        self.assertTrue(any("lenses.json" in m and "budget" in m for m in self.fails(out)))

    def test_a_lens_file_over_its_limit_fails(self):
        out = self.check(doc(lens("income", BIG)), LensFiles(min_gzip=200, file_gzip=100))
        self.assertTrue(any("lenses/income.json" in m and "of a lens file" in m for m in self.fails(out)))

    def test_a_lens_file_over_cloudflares_25_mib_fails(self):
        with unittest.mock.patch.object(LF, "FILE_LIMIT", 100):
            out = self.check(doc(lens("income", BIG)))
        self.assertTrue(any("25 MiB" in m and "income" in m for m in self.fails(out)))

    def test_missing_stray_and_misplaced_files_fail(self):
        missing = self.check(doc(lens("income", BIG)), tweak=lambda t: (t / "lenses" / "income.json").unlink())
        self.assertTrue(any("missing" in m for m in self.fails(missing)))
        stray = self.check(doc(lens("income", BIG)), tweak=lambda t: (t / "lenses" / "old.json").write_text('{"values": []}'))
        self.assertTrue(any("no lens reads" in m and "old.json" in m for m in self.fails(stray)))
        stray = self.check(doc(lens("income", BIG)), tweak=lambda t: (t / "lenses" / "old.en.json").write_text('{}'))
        self.assertTrue(any("no lens reads" in m and "old.en.json" in m for m in self.fails(stray)))
        no_overlay = self.check(doc(lens("income", BIG)), tweak=lambda t: (t / "lenses" / "income.en.json").unlink())
        self.assertTrue(any("income.en.json: missing" in m for m in self.fails(no_overlay)))

        def inline(t):  # a lens the rule sends to a file, still in lenses.json (a build from before the rule)
            d = json.loads((t / "lenses.json").read_text())
            d["lenses"].append(lens("poverty", BIG))
            (t / "lenses.json").write_text(json.dumps(d))
        self.assertTrue(any("poverty" in m and "rebuild" in m for m in self.fails(self.check(doc(lens("income", BIG)), tweak=inline))))

    def test_names_in_both_places_fail(self):
        def names_back(t):  # lenses.json from before A466 beside a lens file that has the names
            d = json.loads((t / "lenses.json").read_text())
            d["lenses"][0]["names"] = ["Prado"]
            (t / "lenses.json").write_text(json.dumps(d))
        out = self.check(doc(lens("museums", BIG, names=["Prado"], labels=[[0]] * 400)), tweak=names_back)
        self.assertTrue(any("names" in m and "lenses.json also has" in m for m in self.fails(out)))

    def test_a_map_without_lens_files_has_nothing_to_check(self):
        with tempfile.TemporaryDirectory() as t, using("us"):
            (Path(t) / "lenses.json").write_text(json.dumps(doc(lens("income", BIG))))
            self.assertEqual(LF.check(t), [])


@unittest.skipUnless((ROOT / "sites" / "es" / "data" / "lenses.json").exists(), "Spain's data is not built")
class SpainBuilt(unittest.TestCase):
    """Spain's built data follows the rule: lenses.json well within its budget, every lens file there and small."""

    def test_spains_lens_files(self):
        web = ROOT / "sites" / "es" / "data"
        with using("es"):
            self.assertEqual([m for level, m in LF.check(web) if level == "FAIL"], [])
            rule = COUNTRIES["es"].lens_files
        raw = json.loads((web / "lenses.json").read_text())
        eager = [l["id"] for l in raw["lenses"] if "values" in l]
        self.assertIn("density", eager)
        self.assertLess(len(gzip.compress((web / "lenses.json").read_bytes(), 9)), rule.budget["lenses.json"])
        self.assertGreater(len(raw["lenses"]) - len(eager), 40)  # most lenses load their values on demand


if __name__ == "__main__":
    unittest.main()
