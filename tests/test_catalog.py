"""sources.json (pipeline/build/catalog.py): Spain's entries leave their raw files to sources/files.json and say when
the newest was retrieved (DECISIONS A306), each with only what «Fuentes» shows (A465); the United States keeps them
inline, whole; check_sources passes both shapes."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import check, countries
from pipeline.build import catalog
from pipeline.core.source import Source, SourceInfo

ES = countries.COUNTRIES["es"]


def entry(sid, **extra):
    return {"id": sid, "title": "T", "publisher": "P", "homepage": "h", "license": "l", "description": "d",
            "used_for": ["u"], "vintage": "2025", **extra}


def files(*days):
    """Files as sources/files.json lists them: what «Fuentes» shows (catalog.SHOWN)."""
    return [{"url": f"https://x/{k}", "retrieved": f"{d}T10:00:00Z", "bytes": 1} for k, d in enumerate(days)]


def inline_files(*days):
    """Files as an inline entry lists them (the United States): with their name and hash."""
    return [{"file": f"f{k}", "sha256": "s", **f} for k, f in enumerate(files(*days))]


@unittest.skipUnless((ES.web_data_dir / catalog.FILES).exists(), "Spain's data is not built")
class SpainBuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = json.loads((ES.web_data_dir / "sources.json").read_text())
        cls.files = json.loads((ES.web_data_dir / catalog.FILES).read_text())

    def test_entries_carry_the_newest_retrieval_and_no_files(self):
        for s in self.sources:
            self.assertNotIn("files", s)
            self.assertEqual(s["retrieved"], max(f["retrieved"] for f in self.files[s["id"]]), s["id"])

    def test_the_file_lists_cover_every_source_and_no_other(self):
        self.assertEqual(list(self.files), [s["id"] for s in self.sources])
        self.assertGreater(sum(len(v) for v in self.files.values()), 1000)

    def test_each_file_keeps_only_what_the_almanac_shows(self):
        self.assertEqual({tuple(f) for v in self.files.values() for f in v}, {catalog.SHOWN})

    def test_the_lists_have_no_language_overlay(self):
        self.assertFalse((ES.web_data_dir / "sources" / "files.en.json").exists())
        # the English layer of sources.json translates texts, never files
        self.assertNotIn('"files"', (ES.web_data_dir / "sources.en.json").read_text())

    def test_the_check_passes(self):
        r = check.Report(quiet=True)
        self.assertEqual(check.check_sources(r, self.sources, ES.web_data_dir), {s["id"] for s in self.sources})
        self.assertEqual(r.count("FAIL"), 0, r.lines)


class FakeSource(Source):
    def __init__(self, sid):
        self.info = SourceInfo(id=sid, title="T", publisher="P", homepage="h", license="l", description="d")


class BuildTest(unittest.TestCase):
    """catalog.build() on two made-up sources, in a temporary folder, with and without `source_files`."""

    MANIFEST = {"a": {"x.csv": {"url": "https://x/a", "retrieved": "2026-01-02T00:00:00Z", "sha256": "1", "bytes": 5},
                      "y.csv": {"url": "https://x/b", "retrieved": "2026-03-04T00:00:00Z", "sha256": "2", "bytes": 6}},
                "b": {"z.csv": {"url": "https://x/c", "retrieved": "2025-12-31T00:00:00Z", "sha256": "3", "bytes": 7}}}

    def build(self, source_files):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with countries.using("us", web_data_dir=tmp, source_files=source_files), \
                mock.patch.object(catalog, "sources_for", lambda _c: [FakeSource("a"), FakeSource("b")]), \
                mock.patch.object(catalog, "read_manifest", lambda sid: self.MANIFEST[sid]), \
                mock.patch.object(catalog, "load_interim_payload", lambda sid: {"vintage": "v"}):
            catalog.build()
        apart = tmp / catalog.FILES
        return tmp, json.loads((tmp / "sources.json").read_text()), json.loads(apart.read_text()) if apart.exists() else None

    def test_inline_as_the_united_states(self):
        _tmp, doc, apart = self.build(False)
        self.assertIsNone(apart)
        self.assertEqual([len(s["files"]) for s in doc], [2, 1])
        self.assertEqual(doc[0]["files"][0], {"file": "x.csv", **self.MANIFEST["a"]["x.csv"]})  # whole, hash included
        self.assertNotIn("retrieved", doc[0])

    def test_apart_with_the_newest_retrieval(self):
        tmp, doc, apart = self.build(True)
        self.assertEqual([s.get("files") for s in doc], [None, None])
        self.assertEqual([s["retrieved"] for s in doc], ["2026-03-04T00:00:00Z", "2025-12-31T00:00:00Z"])
        self.assertEqual({k: [f["url"] for f in v] for k, v in apart.items()},
                         {"a": ["https://x/a", "https://x/b"], "b": ["https://x/c"]})
        self.assertEqual(apart["b"], [{"url": "https://x/c", "retrieved": "2025-12-31T00:00:00Z", "bytes": 7}])
        r = check.Report(quiet=True)
        check.check_sources(r, doc, tmp)
        self.assertEqual(r.count("FAIL"), 0, r.lines)


class CheckTest(unittest.TestCase):
    def run_check(self, doc, apart=None):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if apart is not None:
            (tmp / "sources").mkdir()
            (tmp / catalog.FILES).write_text(json.dumps(apart))
        r = check.Report(quiet=True)
        check.check_sources(r, doc, tmp)
        return [msg for level, msg in r.lines if level == "FAIL"]

    def test_inline_files_pass(self):
        self.assertEqual(self.run_check([entry("a", files=inline_files("2026-01-01"))]), [])

    def test_files_apart_pass(self):
        self.assertEqual(self.run_check([entry("a", retrieved="2026-02-01T10:00:00Z")], {"a": files("2026-01-01", "2026-02-01")}), [])

    def test_a_missing_file_list_fails(self):
        self.assertTrue(self.run_check([entry("a", retrieved="2026-01-01T10:00:00Z")]))  # no sources/files.json
        fails = self.run_check([entry("a", retrieved="2026-01-01T10:00:00Z"), entry("b", retrieved="x")], {"a": files("2026-01-01")})
        self.assertEqual(len(fails), 1)
        self.assertIn("sources.json 'b'", fails[0])

    def test_a_wrong_retrieval_fails(self):
        fails = self.run_check([entry("a", retrieved="2026-01-01T10:00:00Z")], {"a": files("2026-01-01", "2026-02-01")})
        self.assertEqual(len(fails), 1)
        self.assertIn("newest", fails[0])

    def test_a_stray_id_fails(self):
        fails = self.run_check([entry("a", retrieved="2026-01-01T10:00:00Z")], {"a": files("2026-01-01"), "zz": files("2026-01-01")})
        self.assertEqual(len(fails), 1)
        self.assertIn("zz", fails[0])

    def test_a_malformed_file_fails(self):
        bad = [{"file": "f", "url": "u"}]
        self.assertTrue(self.run_check([entry("a", retrieved=None)], {"a": bad}))
        self.assertTrue(self.run_check([entry("a", files=files("2026-01-01"))]))  # inline without name and hash

    def test_a_file_apart_with_its_name_or_hash_fails(self):
        """sources/files.json keeps only what «Fuentes» shows: the name and hash stay in the manifests (A465)."""
        fails = self.run_check([entry("a", retrieved="2026-01-01T10:00:00Z")], {"a": inline_files("2026-01-01")})
        self.assertEqual(len(fails), 1)
        self.assertIn("not exactly", fails[0])


if __name__ == "__main__":
    unittest.main()
