"""COVID-19 by province, week by week: cleaning the RENAVE files (pipeline/sources/es/covid.py), the fetch's fall back to
the pinned archive copy, the builder (pipeline/build/spain_covid.py) and its check, and the facts DECISIONS E238 quotes,
pinned on Spain's covid.json."""

import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.build import spain_covid as B
from pipeline.core.paths import ROOT
from pipeline.sources.es import covid as C

FIXTURES = ROOT / "tests" / "fixtures" / "covid"
SPAIN = ROOT / "sites" / "es" / "data" / "covid.json"


def lines(name: str):
    return (FIXTURES / name).read_text(encoding="utf-8").splitlines(keepends=True)


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


@contextlib.contextmanager
def raw(files: dict[str, str]):
    """A raw folder holding fixtures under the source's real file names, with every pinned SHA256 matching."""
    with tempfile.TemporaryDirectory() as d:
        for real, fixture in files.items():
            shutil.copy(FIXTURES / fixture, Path(d) / real)
        (Path(d) / C.METADATA.name).write_bytes(b"%PDF")
        pinned = {f.name: f.sha256 for f in C.FILES}
        with mock.patch.object(C.IsciiiCovid, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)), \
                mock.patch.object(C, "sha256", side_effect=lambda p: pinned[Path(p).name]):
            yield Path(d)


def processed(after: str = "after.csv") -> dict:
    with raw({C.ALL_AGES.name: "all_ages.csv", C.AFTER.name: after}), quiet():
        return C.IsciiiCovid().process()


class CleaningTest(unittest.TestCase):
    def test_daily_sums_sex_and_age_away(self):
        days, first, last = C.daily(lines("all_ages.csv"), C.ALL_AGES)
        self.assertEqual((first, last), (date(2020, 1, 5), date(2022, 3, 27)))
        self.assertEqual(days[("03", date(2020, 1, 6))], {"cases": 3, "hosp": 1, "icu": 0, "deaths": 0})
        self.assertEqual(days[("42", date(2020, 1, 13))], {"cases": 5, "hosp": 1, "icu": 1, "deaths": 1})
        self.assertEqual(days[("NC", date(2020, 1, 13))], {"cases": 4, "hosp": 0, "icu": 0, "deaths": 0})
        after, first, _ = C.daily(lines("after.csv"), C.AFTER)
        self.assertEqual(first, date(2022, 3, 28))
        self.assertNotIn("cases", after[("03", date(2022, 3, 28))])  # the second file has no cases

    def test_what_the_cleaning_rejects(self):
        head = ",".join(C.ALL_AGES.header) + "\n"
        bad = {
            "a 200 maintenance page": lines("bad_header.csv"),
            "a decimal count": lines("bad_number.csv"),
            "an unknown province": [head, "XX,H,0-9,2020-01-06,1,0,0,0\n"],
            "an unknown sex": [head, "A,X,0-9,2020-01-06,1,0,0,0\n"],
            "an unknown age group": [head, "A,H,80-89,2020-01-06,1,0,0,0\n"],
            "a date not ISO": [head, "A,H,0-9,06/01/2020,1,0,0,0\n"],
            "a compact date": [head, "A,H,0-9,20200106,1,0,0,0\n"],
            "an impossible date": [head, "A,H,0-9,2020-02-30,1,0,0,0\n"],
            "a negative count": [head, "A,H,0-9,2020-01-06,-1,0,0,0\n"],
            "an empty count": [head, "A,H,0-9,2020-01-06,,0,0,0\n"],
            "a short row": [head, "A,H,0-9,2020-01-06,1,0,0\n"],
            "no rows": [head],
            "the other file's header": lines("after.csv"),
        }
        for what, rows in bad.items():
            with self.subTest(what), self.assertRaises(ValueError):
                C.daily(rows, C.ALL_AGES)

    def test_complete_weeks(self):
        weeks = C.complete_weeks(date(2020, 1, 1), date(2023, 7, 5))
        self.assertEqual((len(weeks), weeks[0], weeks[-1]), (182, date(2020, 1, 6), date(2023, 6, 26)))
        self.assertEqual(C.complete_weeks(date(2020, 1, 6), date(2020, 1, 12)), [date(2020, 1, 6)])
        self.assertEqual(C.complete_weeks(date(2020, 1, 6), date(2020, 1, 11)), [])

    def test_process_weeks_drops_and_unknown(self):
        out = processed()
        w, cu = out["weeks"], out["cases_until"]
        self.assertEqual((len(w), w[0], w[cu], w[cu + 1], w[-1]), (182, "2020-01-06", "2022-03-21", "2022-03-28", "2023-06-26"))
        a, so, nc = out["provinces"]["03"], out["provinces"]["42"], out["unknown"]
        self.assertEqual(len(out["provinces"]), 52)
        self.assertEqual((a["cases"][0], a["hosp"][0], a["deaths"][0]), (5, 1, 1))  # Monday 6 and Sunday 12 January
        self.assertEqual((so["cases"][1], nc["cases"][1]), (5, 4))
        self.assertEqual((a["cases"][cu], a["hosp"][cu], a["hosp"][cu + 1], a["deaths"][cu + 1]), (7, 1, 2, 1))
        self.assertEqual(nc["deaths"][-1], 1)  # Sunday 2 July 2023 closes the last complete week
        for s in [*out["provinces"].values(), nc]:  # cases null exactly after the last all-ages week
            self.assertEqual([k for k, v in enumerate(s["cases"]) if v is None], list(range(cu + 1, 182)))
            self.assertNotIn(None, s["hosp"] + s["deaths"])
        self.assertEqual(out["dropped"]["before"], {"days": ["2020-01-05", "2020-01-05"], "cases": 1, "hosp": 2, "icu": 1,
                                                    "deaths": 0})
        self.assertEqual(out["dropped"]["after"], {"days": ["2023-07-03", "2023-07-05"], "cases": 0, "hosp": 4, "icu": 0,
                                                   "deaths": 2})
        self.assertEqual(out["totals"][C.ALL_AGES.name]["unknown"], {"cases": 4, "hosp": 0, "icu": 0, "deaths": 0})
        self.assertEqual(out["totals"][C.AFTER.name]["provinces"], {"cases": 0, "hosp": 6, "icu": 1, "deaths": 3})
        self.assertEqual((out["consolidated"], out["extracted"]), ("2023-07-05", "2023-11-03"))
        self.assertEqual(sorted(out["_files"]), sorted(f.name for f in C.FILES))

    def test_the_two_files_must_meet_without_a_gap(self):
        with self.assertRaisesRegex(ValueError, "no gap and no overlap"):
            processed("gap.csv")
        with self.assertRaisesRegex(ValueError, "no gap and no overlap"):  # overlap: both files hold 27 March 2022
            processed("overlap.csv")

    def test_process_refuses_a_changed_file(self):
        with raw({C.ALL_AGES.name: "all_ages.csv", C.AFTER.name: "after.csv"}):
            with mock.patch.object(C, "sha256", return_value="0" * 64), self.assertRaisesRegex(RuntimeError, "has changed"):
                C.IsciiiCovid().process()


class FetchTest(unittest.TestCase):
    """The ISCIII first, then the pinned Internet Archive copy; the SHA256 must match either way."""

    BODY = b"provincia_iso\n"
    FILE = C.File("x.csv", hashlib.sha256(BODY).hexdigest(), len(BODY), "20240101000000")

    def run_fetch(self, serve, cached: bytes | None = None):
        """`serve(url)` → bytes written, or an exception raised. Returns (urls asked, discards, result or error)."""
        asked, discarded = [], []
        with tempfile.TemporaryDirectory() as d:
            src = C.IsciiiCovid()
            if cached is not None:
                (Path(d) / self.FILE.name).write_bytes(cached)

            def download(url, rel, **kw):
                asked.append(url)
                got = serve(url)
                if isinstance(got, Exception):
                    raise got
                (Path(d) / rel).write_bytes(got)
                return Path(d) / rel

            with mock.patch.object(C.IsciiiCovid, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)), \
                    mock.patch.object(C.IsciiiCovid, "download", side_effect=download), \
                    mock.patch.object(C.IsciiiCovid, "discard", side_effect=lambda rel: (discarded.append(rel),
                                                                                         (Path(d) / rel).unlink(missing_ok=True))), \
                    mock.patch.object(C, "FILES", (self.FILE,)), quiet():
                try:
                    src.fetch()
                    result = (Path(d) / self.FILE.name).read_bytes()
                except RuntimeError as e:
                    result = e
        return asked, discarded, result

    def test_a_503_falls_back_to_the_archive(self):
        down = urllib.error.HTTPError(self.FILE.url, 503, "Service Unavailable", {}, None)
        asked, _, got = self.run_fetch(lambda url: down if url == self.FILE.url else self.BODY)
        self.assertEqual(asked, [self.FILE.url, self.FILE.archive])
        self.assertEqual(got, self.BODY)
        self.assertEqual(self.FILE.archive, "https://web.archive.org/web/20240101000000id_/https://cnecovid.isciii.es/covid19/resources/x.csv")

    def test_other_bytes_from_the_isciii_fall_back_to_the_archive(self):
        asked, discarded, got = self.run_fetch(lambda url: b"other" if url == self.FILE.url else self.BODY)
        self.assertEqual((asked, discarded, got), ([self.FILE.url, self.FILE.archive], ["x.csv"], self.BODY))

    def test_an_empty_archive_answer_is_retried_and_a_wrong_one_fails(self):
        answers = iter([b"", self.BODY])
        asked, _, got = self.run_fetch(lambda url: C.UnexpectedContentError("html") if url == self.FILE.url else next(answers))
        self.assertEqual((asked.count(self.FILE.archive), got), (2, self.BODY))
        asked, discarded, got = self.run_fetch(lambda url: b"other")
        self.assertIsInstance(got, RuntimeError)
        self.assertEqual(discarded, ["x.csv"] * (1 + C.ARCHIVE_TRIES))
        self.assertIn("re-check", str(got))
        self.assertEqual(asked.count(self.FILE.archive), C.ARCHIVE_TRIES)

    def test_a_network_error_from_the_archive_is_retried(self):
        for err in (urllib.error.URLError("reset"), urllib.error.HTTPError("x", 502, "Bad Gateway", {}, None),
                    TimeoutError("slow"), ConnectionResetError("reset")):
            with self.subTest(type(err).__name__):
                answers = iter([err, self.BODY])
                asked, _, got = self.run_fetch(lambda url: urllib.error.URLError("down") if url == self.FILE.url
                                               else next(answers))
                self.assertEqual((asked.count(self.FILE.archive), got), (2, self.BODY))
        asked, _, got = self.run_fetch(lambda url: TimeoutError("slow"))
        self.assertIsInstance(got, RuntimeError)
        self.assertEqual(asked.count(self.FILE.archive), C.ARCHIVE_TRIES)

    def test_a_good_cached_file_is_kept_and_a_bad_one_fetched_again(self):
        asked, _, got = self.run_fetch(lambda url: AssertionError("no download"), cached=self.BODY)
        self.assertEqual((asked, got), ([], self.BODY))
        asked, _, got = self.run_fetch(lambda url: self.BODY, cached=b"stale")
        self.assertEqual((asked, got), ([self.FILE.url], self.BODY))


def fixture_doc() -> dict:
    """covid.json built from the fixtures, with a Padrón of 100,000 people in every province."""
    src = processed()
    padron = {"provinces": {code: {"pop": {y: 100_000 for y in B.YEARS}} for code in src["provinces"]},
              "nation": {y: 5_200_000 for y in B.YEARS}}
    written = {}
    with mock.patch.object(B, "load_interim", side_effect=lambda n: {"isciii_covid": src, "ine_padron": padron}[n]), \
            mock.patch.object(B, "write_web", side_effect=lambda f, doc: written.setdefault(f, doc)), quiet():
        B.build()
    return written["covid.json"], src


class BuildTest(unittest.TestCase):
    def test_nice_up(self):
        self.assertEqual([B.nice_up(x) for x in (3958.7, 184.4, 57.3, 50, 1, 0.011, 7)], [5000, 200, 100, 50, 1, 0.02, 10])

    def test_the_file_holds_counts_denominators_rules_and_domains(self):
        doc, src = fixture_doc()
        self.assertEqual((doc["source"], doc["consolidated"], doc["extracted"]), ("isciii_covid", "2023-07-05", "2023-11-03"))
        self.assertEqual(doc["weeks"], src["weeks"])
        self.assertEqual(doc["pop"]["2021"]["03"], 100_000)
        self.assertEqual(doc["pop"]["2023"]["ES"], 5_200_000)
        self.assertEqual(doc["provinces"]["03"]["cases"][0], 5)
        self.assertEqual(set(doc["provinces"]["03"]), {"cases", "hosp", "deaths"})  # no ICU
        # A: 7 cases the week of 21 March 2022 = 7 per 100,000 → 10; 2 admissions; 2 deaths (SO, 13 January 2020).
        self.assertEqual(doc["domains"], {"cases": [0.01, 10.0], "hosp": [0.002, 2.0], "deaths": [0.001, 1.0]})
        self.assertEqual([r["date"] for r in doc["rules"]], ["2020-05-11", "2022-03-28"])
        self.assertEqual(set(doc["rules"][1]["text"]), {"es", "en"})

    def test_a_padron_that_does_not_add_up_fails(self):
        padron = {"provinces": {code: {"pop": {y: 1 for y in B.YEARS}} for code in C.PROVINCES},
                  "nation": {y: 53 for y in B.YEARS}}
        with self.assertRaisesRegex(ValueError, "add up"):
            B.populations(padron)


class CheckTest(unittest.TestCase):
    def check(self, doc, src, country="es"):
        with tempfile.TemporaryDirectory() as d:
            if doc is not None:
                (Path(d) / "covid.json").write_text(json.dumps(doc))
            with mock.patch.object(B, "load_interim", side_effect=lambda n: src if src else (_ for _ in ()).throw(FileNotFoundError())), \
                    mock.patch("pipeline.countries.active", return_value=mock.Mock(id=country)):
                return B.check(d)

    def test_pass_note_and_fail(self):
        doc, src = fixture_doc()
        doc = json.loads(json.dumps(doc))  # as the browser reads it
        self.assertEqual([lv for lv, _ in self.check(doc, src)], ["PASS"])
        self.assertEqual([lv for lv, _ in self.check(doc, None)], ["NOTE", "PASS"])
        self.assertEqual(self.check(None, src), [("NOTE", "covid.json: not built")])
        self.assertEqual(self.check(None, src, "us"), [])
        broken = json.loads(json.dumps(doc))
        broken["provinces"]["03"]["hosp"][5] += 1
        self.assertIn("hosp: ", self.check(broken, src)[-1][1])
        broken = json.loads(json.dumps(doc))
        broken["provinces"]["42"]["cases"][doc["cases_until"] + 1] = 0
        self.assertIn("null exactly after", self.check(broken, src)[-1][1])
        broken = json.loads(json.dumps(doc))
        broken["weeks"][3] = "2020-01-28"
        self.assertIn("182 Mondays", self.check(broken, src)[-1][1])
        broken = json.loads(json.dumps(doc))
        del broken["provinces"]["52"]
        self.assertIn("the 52", self.check(broken, src)[-1][1])


@unittest.skipUnless(SPAIN.exists(), "Spain's covid.json is not built")
class SpainTest(unittest.TestCase):
    """The facts DECISIONS E238 quotes, on the file the site serves."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(SPAIN.read_text())

    def test_shape(self):
        d = self.doc
        self.assertEqual((len(d["weeks"]), d["weeks"][0], d["weeks"][-1]), (182, "2020-01-06", "2023-06-26"))
        self.assertEqual((d["cases_until"], d["weeks"][d["cases_until"]]), (115, "2022-03-21"))
        self.assertEqual(len(d["provinces"]), 52)
        self.assertEqual(sorted(d["pop"]), list(B.YEARS))

    def test_sums_are_the_source_minus_the_dropped_days(self):
        def total(m):
            return sum(v or 0 for p in [*self.doc["provinces"].values(), self.doc["unknown"]] for v in p[m])

        self.assertEqual(total("cases"), 11_545_625 + 39_953)
        self.assertEqual(total("hosp"), 516_624 + 3_341 + 161_209 + 873 - 102 - 167)
        self.assertEqual(total("deaths"), 103_727 + 429 + 17_829 + 26 - 14)
        self.assertEqual(sum(self.doc["unknown"]["cases"][: self.doc["cases_until"] + 1]), 39_953)

    def test_peaks_maxima_domains_and_the_14_day_incidence(self):
        d, pop = self.doc, self.doc["pop"]
        peak = {}
        for m in B.MEASURES:
            nat = B.national(d, m)
            k = max((i for i, v in enumerate(nat) if v is not None), key=lambda i: nat[i])
            peak[m] = (d["weeks"][k], nat[k])
        self.assertEqual(peak["cases"], ("2022-01-10", 956_560))
        self.assertEqual(peak["deaths"], ("2020-03-30", 5_841))
        tops = {m: B.top_province_week(d, pop, m) for m in B.MEASURES}
        self.assertEqual({m: (code, monday, round(r, 1)) for m, (r, code, monday) in tops.items()},
                         {"cases": ("31", "2021-12-27", 3958.7), "hosp": ("40", "2020-03-23", 184.4),
                          "deaths": ("40", "2020-03-30", 57.3)})
        self.assertEqual(d["domains"], {"cases": [5.0, 5000.0], "hosp": [0.2, 200.0], "deaths": [0.1, 100.0]})
        # Spain = provinces + no province: 3,895 per 100,000 (3,888 counting the provinces only).
        self.assertEqual(round(B.incidence_14(d, pop, d["weeks"].index("2022-01-10"))), 3895)


if __name__ == "__main__":
    unittest.main()
