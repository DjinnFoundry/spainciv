"""The Ministerio del Interior's election files (pipeline/sources/es/infoelectoral.py): fixed-width parsing on a cut-down
July 2023 ZIP (tests/make_infoelectoral_fixture.py), the checks between its files, and fetch with its Cloudflare
challenge, pinned hashes, core.fetch.adopt and --offline."""

import hashlib
import http.server
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import fetch, source
from pipeline.sources.es import infoelectoral as I

FIXTURE = Path(__file__).parent / "fixtures" / "infoelectoral_202307.zip"
SHA = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def files(edit=None) -> dict[str, list[str]]:
    """The fixture's files by type; `edit(kind, lines)` may change a copy."""
    with zipfile.ZipFile(FIXTURE) as zf:
        got = I.members(zf)
    if edit:
        for kind in got:
            got[kind] = edit(kind, list(got[kind]))
    return got


def quiet(f, *a, **kw):
    with mock.patch("builtins.print"):
        return f(*a, **kw)


class ParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = quiet(I.read_zip, FIXTURE, I.ELECTIONS[-1])

    def test_date_and_official_flag_from_the_files(self):
        self.assertEqual((self.doc["id"], self.doc["date"], self.doc["official"]), ("2023-07", "2023-07-23", True))

    def test_only_the_whole_municipality(self):
        # Bilbao has rows for its 8 districts too; the census is its district-99 row's, not their sum.
        m = self.doc["municipalities"]
        self.assertEqual(sorted(m), ["04001", "04002", "48020"])
        self.assertEqual((m["48020"]["census"], m["48020"]["voters"]), (267195, 176577))
        self.assertEqual(m["04001"], {"name": "Abla", "census_ine": 995, "census": 995, "voters": 747, "blank": 4,
                                      "null": 6, "votes": m["04001"]["votes"]})

    def test_votes_add_up_to_file_05(self):
        for m in self.doc["municipalities"].values():
            self.assertEqual(sum(m["votes"].values()), m["voters"] - m["blank"] - m["null"])
        self.assertEqual(self.doc["mismatch"], {"municipalities": 0, "votes": 0})

    def test_latin1_and_national_grouping(self):
        c = self.doc["candidacies"]
        self.assertEqual(c["000004"]["name"], "ALMERIENSES - REGIONALISTAS PRO ALMERÍA")
        self.assertEqual(c["000076"]["head"], "000002")  # PSE-EE (PSOE) counts with PSOE
        self.assertEqual(c["000011"]["head"], "000010")  # SUMAR ANDALUCÍA with SUMAR
        bilbao = self.doc["municipalities"]["48020"]["votes"]
        self.assertIn("000076", bilbao)  # the list that ran there, counted with its head by the build
        self.assertNotIn("000002", bilbao)
        self.assertEqual(list(bilbao)[0], "000076")  # most votes first

    def test_national_row_has_the_residents_abroad(self):
        n = self.doc["national"]
        self.assertEqual((n["census"], n["voters"], n["valid"]), (37469458, 24952447, 24487414 + 200673))
        self.assertEqual(self.doc["national_top"][0], ["000005", 8160837])  # PP
        self.assertNotEqual(n["lists_08"], n["lists"])  # cut down: reported, not smoothed

    def test_a_small_mismatch_is_recorded_a_large_one_fails(self):
        def bump(by):
            def edit(kind, lines):
                if kind == "06":
                    k = next(i for i, l in enumerate(lines) if l[9:16] == "0400199")
                    l = lines[k]
                    lines[k] = l[:22] + f"{int(l[22:30]) + by:08d}" + l[30:]
                return lines
            return edit

        doc = quiet(I.parse, files(bump(1)))
        self.assertEqual(doc["mismatch"], {"municipalities": 1, "votes": 1})
        self.assertEqual(sum(doc["municipalities"]["04001"]["votes"].values()), 738)  # file 06's
        with self.assertRaisesRegex(ValueError, "do not add up"):
            quiet(I.parse, files(bump(5000)))

    def test_flags_must_agree(self):
        def flag(kind, lines):
            return [l[:232] + "N" if kind == "05" and l[11:16] == "04001" else l for l in lines]

        with self.assertRaisesRegex(ValueError, "official-data flags"):
            quiet(I.parse, files(flag))

        def all_n(kind, lines):
            if kind == "05":
                return [l[:232] + "N" for l in lines]
            if kind == "07":
                return [l[:171] + "N" + l[172:] for l in lines]
            return lines

        self.assertFalse(quiet(I.parse, files(all_n))["official"])

    def test_a_row_of_residents_abroad_fails(self):
        def cera(kind, lines):
            return lines + [lines[0][:13] + "999" + lines[0][16:]] if kind == "05" else lines

        with self.assertRaisesRegex(ValueError, "999"):
            quiet(I.parse, files(cera))

    def test_a_field_that_is_not_a_number_fails(self):
        def broken(kind, lines):
            return [l[:141] + "   x9995" + l[149:] if kind == "05" and l[11:16] == "04001" else l for l in lines]

        with self.assertRaisesRegex(ValueError, "not a number"):
            quiet(I.parse, files(broken))

    def test_the_date_must_be_the_pinned_election(self):
        with self.assertRaisesRegex(ValueError, "dates the election"):
            quiet(I.read_zip, FIXTURE, I.ELECTIONS[0])


class Challenge(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.endswith("open.zip"):
            body = FIXTURE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
        else:
            body = b"<!DOCTYPE html><title>Just a moment...</title>"
            self.send_response(403)
            self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class FetchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Challenge)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        self.pinned = I.Pinned("202307", FIXTURE.stat().st_size, "Wed, 27 Dec 2023 10:30:01 GMT", SHA)
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch.object(source, "RAW", self.raw),
                  mock.patch.object(fetch, "OFFLINE", False), mock.patch.object(fetch, "BACKOFF", 0.0),
                  mock.patch.object(I, "ELECTIONS", (self.pinned,)),
                  mock.patch.object(I, "BASE", f"http://127.0.0.1:{self.server.server_address[1]}/")):
            p.start()
            self.addCleanup(p.stop)
        self.src = I.Infoelectoral()
        self.dest = self.raw / "infoelectoral" / self.pinned.file

    def put(self, data: bytes = None):
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        self.dest.write_bytes(FIXTURE.read_bytes() if data is None else data)

    def test_the_challenge_names_each_url_and_where_to_save_it(self):
        with self.assertRaises(I.CloudflareError) as cm:
            quiet(self.src.fetch)
        self.assertIn(self.pinned.url, str(cm.exception))
        self.assertIn(str(self.dest), str(cm.exception))
        self.assertFalse(self.dest.exists())

    def test_a_file_saved_by_hand_is_adopted(self):
        self.put()
        quiet(self.src.fetch)
        entry = fetch.read_manifest("infoelectoral")[self.pinned.file]
        self.assertEqual((entry["url"], entry["sha256"], entry["bytes"]), (self.pinned.url, SHA, self.pinned.bytes))
        self.assertEqual(entry["last_modified"], "Wed, 27 Dec 2023 10:30:01 GMT")
        self.assertEqual(entry["note"], I.NOTE)
        doc = quiet(self.src.process)
        self.assertEqual(doc["_files"], [self.pinned.file])
        self.assertEqual(doc["elections"][0]["last_modified"], self.pinned.last_modified)
        self.assertIn("27 December 2023", doc["vintage"])

    def test_a_file_with_another_hash_fails_and_records_nothing(self):
        self.put(FIXTURE.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            quiet(self.src.fetch)
        self.assertEqual(fetch.read_manifest("infoelectoral"), {})

    def test_process_needs_the_pinned_hash_in_the_manifest(self):
        with self.assertRaisesRegex(FileNotFoundError, "fetch infoelectoral"):
            quiet(self.src.process)
        self.put()
        quiet(self.src.fetch)
        with mock.patch.object(I, "ELECTIONS", (I.Pinned("202307", 1, "x", "0" * 64),)):
            with self.assertRaisesRegex(ValueError, "manifest's SHA-256"):
                quiet(self.src.process)

    def test_a_server_that_answers_is_downloaded_and_checked(self):
        open_pin = I.Pinned("202307", self.pinned.bytes, self.pinned.last_modified, SHA)
        with mock.patch.object(I.Pinned, "file", property(lambda s: "open.zip")):
            with mock.patch.object(I, "ELECTIONS", (open_pin,)):
                quiet(self.src.fetch)
                self.assertEqual(fetch.read_manifest("infoelectoral")["open.zip"]["sha256"], SHA)

    def test_offline(self):
        with mock.patch.object(fetch, "OFFLINE", True):
            with self.assertRaises(fetch.OfflineError):
                quiet(self.src.fetch)
            self.put()
            quiet(self.src.fetch)  # nothing to download: the file is adopted
        self.assertIn(self.pinned.file, fetch.read_manifest("infoelectoral"))


if __name__ == "__main__":
    unittest.main()
