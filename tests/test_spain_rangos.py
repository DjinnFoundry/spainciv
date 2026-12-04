"""rangos.json (pipeline/build/spain_rangos.py; DECISIONS E656-E658, F282): the ranks and services read from the law,
a leftover phrase stopping the build, and check() catching each broken contract."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import spain_rangos as S
from pipeline.core import lang
from pipeline.core.lang import pick_all
from pipeline.sources.es import boe_lrbrl as B

FIXTURE = (Path(__file__).parent / "fixtures" / "boe_lrbrl" / B.FILE).read_bytes()


def payload(law=None):
    law = law or B.parse(FIXTURE)
    return {"vintage": "Ley 7/1985, art. 26, version BOE-A-2016-6839, 15 July 2016", "data": law}


def written(doc):
    """The two files write_web would write for Spain: (rangos.json, rangos.en.json)."""
    base, overlays = lang.split(doc, ("es", "en"))
    return json.loads(json.dumps(base)), json.loads(json.dumps(overlays["en"]))


class BuildTest(unittest.TestCase):
    def test_the_contract(self):
        d = S.doc(payload())
        es = pick_all(d, "es")
        self.assertEqual((es["version"], es["source"]), (1, "boe_lrbrl"))
        self.assertEqual(es["law"], {"id": "BOE-A-1985-5392", "article": "26.1", "version": "BOE-A-2016-6839",
                                     "in_force": "2016-07-15", "url": "https://www.boe.es/buscar/act.php?id=BOE-A-1985-5392#a26"})
        self.assertEqual([(r["id"], r["over"], r["paragraph"]) for r in es["ranks"]],
                         [("aldea", 0, "a"), ("villa", 5000, "b"), ("ciudad", 20000, "c"), ("urbe", 50000, "d")])
        self.assertEqual([len(r["services"]) for r in es["ranks"]], [8, 3, 4, 2])
        for r in es["ranks"]:
            for s in r["services"]:
                self.assertIn(s["legal"], r["law_text"])
        self.assertIn("5000, 20.000 y 50.000 habitantes", es["notes"]["rule"])
        self.assertIn("5,000, 20,000 and 50,000 inhabitants", pick_all(d, "en")["notes"]["rule"])
        self.assertEqual(es["vintage"], "Ley 7/1985, art. 26, versión BOE-A-2016-6839, 15 de julio de 2016")
        base, en = written(d)
        self.assertEqual(S.problems(base, en), [])
        # The law's text is Spanish in both files: the overlay holds no law_text.
        self.assertNotIn("law_text", json.dumps(en))

    def test_short_names(self):
        es = {s["legal"]: s["name"] for r in pick_all(S.doc(payload()), "es")["ranks"] for s in r["services"]}
        self.assertEqual(es["prevención y extinción de incendios"], "bomberos")
        self.assertEqual(es[next(k for k in es if k.startswith("evaluación e información"))], "atención social inmediata")

    def test_a_service_the_game_lacks_stops_the_build(self):
        law = B.parse(FIXTURE)
        law["paragraphs"][1]["text"] = law["paragraphs"][1]["text"].replace("parque público,", "parque público, mercado,")
        with self.assertRaisesRegex(ValueError, "SERVICES lacks: «mercado»"):
            S.doc(payload(law))

    def test_a_service_the_law_dropped_stops_the_build(self):
        law = B.parse(FIXTURE)
        law["paragraphs"][3]["text"] = law["paragraphs"][3]["text"].replace(" y medio ambiente urbano", "")
        with self.assertRaisesRegex(ValueError, "no longer lists «medio ambiente urbano»"):
            S.doc(payload(law))

    def test_a_new_intro_stops_the_build(self):
        law = B.parse(FIXTURE)
        law["paragraphs"][2]["text"] = law["paragraphs"][2]["text"].replace(", además:", ":")
        with self.assertRaisesRegex(ValueError, "unexpected intro"):
            S.doc(payload(law))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.base, self.en = written(S.doc(payload()))

    def check(self, base, en=None):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / S.FILE).write_text(json.dumps(base))
            (Path(tmp) / "rangos.en.json").write_text(json.dumps(self.en if en is None else en))
            return S.check(tmp)

    def broken(self, fn):
        doc = copy.deepcopy(self.base)
        fn(doc)
        return [m for level, m in self.check(doc) if level == "FAIL"]

    def test_the_built_file_passes(self):
        self.assertEqual([lvl for lvl, _ in self.check(self.base)], ["PASS"])

    def test_each_failure(self):
        cases = {
            "paragraphs a to d": lambda d: d["ranks"].pop(),
            "in order": lambda d: d["ranks"].reverse(),
            "strictly ascending": lambda d: d["ranks"][2].update(over=5000),
            "whole numbers": lambda d: d["ranks"][1].update(over=5000.5),
            "0 then": lambda d: d["ranks"][0].update(over=1),
            "no services": lambda d: d["ranks"][3].update(services=[]),
            "is not in its paragraph": lambda d: d["ranks"][1]["services"][0].update(legal="mercado"),
        }
        for want, fn in cases.items():
            got = self.broken(fn)
            self.assertTrue(any(want in m for m in got), (want, got))

    def test_an_english_file_of_another_shape(self):
        en = copy.deepcopy(self.en)
        en["ranks"]["0"]["over"] = 1
        self.assertTrue(any("shape or numbers" in m for _, m in self.check(self.base, en)))
        en = copy.deepcopy(self.en)
        en["ranks"]["4"] = {"name": "metropolis"}
        self.assertTrue(any("shape or numbers" in m for _, m in self.check(self.base, en)))
        en = copy.deepcopy(self.en)
        en["ranks"]["1"]["services"] = ["public park"]
        self.assertTrue(any("shape or numbers" in m for _, m in self.check(self.base, en)))

    def test_no_file_on_a_map_without_the_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(S.check(tmp), [])
            (Path(tmp) / "partida.json").write_text("{}")
            self.assertEqual([lvl for lvl, _ in S.check(tmp)], ["NOTE"])


if __name__ == "__main__":
    unittest.main()
