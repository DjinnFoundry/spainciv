"""core.fetch against a local HTTP server: retries, atomic files, HTML guard, url_exists, offline."""

import hashlib
import http.client
import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.core import fetch

BODY = b"col_a,col_b\n1,2\n" * 100


class Handler(http.server.BaseHTTPRequestHandler):
    hits: dict = {}
    seen_headers: dict = {}

    def log_message(self, *args):
        pass

    def _send(self, code, body=b"", ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _route(self):
        path = self.path
        n = Handler.hits[path] = Handler.hits.get(path, 0) + 1
        Handler.seen_headers[path] = dict(self.headers)
        if path == "/ok":
            return self._send(200, BODY)
        if path == "/dated":
            self.send_response(200)
            self.send_header("Last-Modified", "Mon, 16 Nov 2026 11:05:08 GMT")
            self.send_header("Content-Length", str(len(BODY)))
            self.end_headers()
            self.wfile.write(BODY)
            return
        if path == "/moved":  # like the Global Wind Atlas API: a 302 to the CDN file
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/flaky":  # fails twice, then works
            return self._send(503) if n <= 2 else self._send(200, BODY)
        if path == "/busy":  # too many requests once, asking for a 1-second wait
            if n == 1:
                self.send_response(429)
                self.send_header("Retry-After", "1")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self._send(200, BODY)
        if path == "/down":
            return self._send(500)
        if path == "/missing":
            return self._send(404)
        if path == "/html":
            return self._send(200, b"<html>not found</html>", "text/html; charset=utf-8")
        if path in ("/short", "/short-once"):  # promise more bytes than sent, then hang up
            if path == "/short" or n == 1:
                self.send_response(200)
                self.send_header("Content-Length", str(len(BODY)))
                self.end_headers()
                self.wfile.write(BODY[:10])
                self.close_connection = True
                return
            return self._send(200, BODY)
        if path == "/table":  # sorted, pipe-delimited like an ACS table
            body = b"GEO_ID|X\n0400000US01|1\n0500000US01001|2\n0500000US01003|3\n0600000US0100|4\n" + b"9" * 10000
            return self._send(200, body, "text/plain")
        if path in ("/cut-table", "/cut-table-once"):  # declares 500 bytes, hangs up inside the block
            if path == "/cut-table" or n == 1:
                self.send_response(200)
                self.send_header("Content-Length", "500")
                self.end_headers()
                self.wfile.write(b"GEO_ID|X\n0400000US01|1\n0500000US01001|2\n0500000US01003|3\n")
                self.close_connection = True
                return
            return self._send(200, b"GEO_ID|X\n0500000US01001|2\n0500000US01003|3\n0500000US01005|4\n", "text/plain")
        if path == "/table-last":  # the block runs to the (complete) end of the file
            return self._send(200, b"GEO_ID|X\n0400000US01|1\n0500000US01001|2\n", "text/plain")
        if path == "/flaky-table":
            return self._send(503) if n == 1 else self._send(200, b"GEO_ID|X\n0500000US01001|2\n", "text/plain")
        if path == "/nohead":  # like EIA: HEAD is refused, a ranged GET works
            if self.command == "HEAD":
                return self._send(503)
            return self._send(206 if "Range" in self.headers else 200, BODY[:1])
        if path == "/form" and self.command == "POST":  # like the IGN's catalogue: answers only a multipart POST
            body = self.rfile.read(int(self.headers["Content-Length"]))
            ok = self.headers["Content-Type"].startswith("multipart/form-data") and b'name="a"' in body
            return self._send(200 if ok else 400, BODY)
        self._send(404)

    do_GET = _route
    do_HEAD = _route
    do_POST = _route


def setUpModule():
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


class FetchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.hits.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.raw = Path(self.tmp.name)
        patches = [mock.patch.object(fetch, "RAW", self.raw), mock.patch.object(fetch, "BACKOFF", 0.0),
                   mock.patch.object(fetch, "OFFLINE", False)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _dl(self, path, rel="f.csv", **kw):
        try:
            with mock.patch("builtins.print"):
                return fetch.download("src", self.base + path, rel, timeout=5, **kw)
        except urllib.error.HTTPError as exc:
            exc.close()
            raise

    def _leftovers(self):
        return sorted(p.name for p in (self.raw / "src").glob("*") if p.name.endswith((".part", ".tmp")) or p.name.startswith("."))

    def test_download_records_manifest(self):
        dest = self._dl("/ok")
        self.assertEqual(dest.read_bytes(), BODY)
        m = fetch.read_manifest("src")["f.csv"]
        self.assertEqual(m["sha256"], hashlib.sha256(BODY).hexdigest())
        self.assertEqual(m["bytes"], len(BODY))
        self.assertEqual(m["url"], self.base + "/ok")
        self.assertEqual(self._leftovers(), [])

    def test_a_form_download_posts_and_records_its_fields(self):
        self._dl("/form", form={"a": "1", "b": ""})
        self.assertEqual(fetch.read_manifest("src")["f.csv"]["form"], {"a": "1", "b": ""})
        self._dl("/ok", rel="g.csv")
        self.assertNotIn("form", fetch.read_manifest("src")["g.csv"])  # a GET has no form

    def test_manifest_keeps_last_modified(self):
        self._dl("/dated")
        self.assertEqual(fetch.read_manifest("src")["f.csv"]["last_modified"], "Mon, 16 Nov 2026 11:05:08 GMT")
        self._dl("/ok", rel="g.csv")
        self.assertNotIn("last_modified", fetch.read_manifest("src")["g.csv"])  # no header, no field

    def test_manifest_keeps_the_redirect_target(self):
        self._dl("/moved")
        m = fetch.read_manifest("src")["f.csv"]
        self.assertEqual((m["url"], m["final_url"]), (self.base + "/moved", self.base + "/ok"))
        self._dl("/ok", rel="g.csv")
        self.assertNotIn("final_url", fetch.read_manifest("src")["g.csv"])  # no redirect, no field

    def test_cached_file_is_not_refetched(self):
        self._dl("/ok")
        self._dl("/ok")
        self.assertEqual(Handler.hits["/ok"], 1)
        self._dl("/ok", force=True)
        self.assertEqual(Handler.hits["/ok"], 2)

    def test_retries_transient_5xx(self):
        dest = self._dl("/flaky")
        self.assertEqual(dest.read_bytes(), BODY)
        self.assertEqual(Handler.hits["/flaky"], 3)

    def test_retries_429_after_retry_after(self):
        with mock.patch.object(fetch.time, "sleep") as sleep:
            dest = self._dl("/busy")
        self.assertEqual(dest.read_bytes(), BODY)
        self.assertEqual(Handler.hits["/busy"], 2)
        sleep.assert_called_once_with(1.0)

    def test_gives_up_after_retries_and_cleans_up(self):
        with self.assertRaises(urllib.error.HTTPError):
            self._dl("/down")
        self.assertEqual(Handler.hits["/down"], fetch.RETRIES)
        self.assertFalse((self.raw / "src" / "f.csv").exists())
        self.assertEqual(self._leftovers(), [])
        self.assertEqual(fetch.read_manifest("src"), {})

    def test_4xx_is_not_retried(self):
        with self.assertRaises(urllib.error.HTTPError):
            self._dl("/missing")
        self.assertEqual(Handler.hits["/missing"], 1)

    def test_failed_redownload_keeps_cached_file_and_manifest(self):
        self._dl("/ok")
        before = fetch.read_manifest("src")
        with self.assertRaises(urllib.error.HTTPError):
            self._dl("/down", force=True)
        self.assertEqual((self.raw / "src" / "f.csv").read_bytes(), BODY)
        self.assertEqual(fetch.read_manifest("src"), before)
        self.assertEqual(self._leftovers(), [])

    def test_truncated_body_is_retried_not_cached(self):
        with self.assertRaises(ConnectionError):
            self._dl("/short", "f.bin")
        self.assertEqual(Handler.hits["/short"], fetch.RETRIES)
        self.assertFalse((self.raw / "src" / "f.bin").exists())
        self.assertEqual(self._leftovers(), [])
        self.assertEqual(fetch.read_manifest("src"), {})

    def test_truncated_body_then_full(self):
        self.assertEqual(self._dl("/short-once", "f.bin").read_bytes(), BODY)
        self.assertEqual(Handler.hits["/short-once"], 2)
        self.assertEqual(fetch.read_manifest("src")["f.bin"]["bytes"], len(BODY))

    def test_html_guard(self):
        with self.assertRaises(fetch.UnexpectedContentError):
            self._dl("/html", "x.zip", expect_binary=True)
        self.assertFalse((self.raw / "src" / "x.zip").exists())
        self.assertEqual(Handler.hits["/html"], 1)
        self.assertTrue(self._dl("/html", "page.html").exists())  # fine when not expecting binary

    def test_extra_headers_are_sent(self):
        self._dl("/ok", headers={"X-Test": "yes"})
        self.assertEqual(Handler.seen_headers["/ok"].get("X-Test"), "yes")

    def test_manifest_write_is_atomic_json(self):
        self._dl("/ok", "a.csv")
        self._dl("/ok", "b.csv")
        self.assertEqual(sorted(json.loads((self.raw / "src" / "manifest.json").read_text())), ["a.csv", "b.csv"])

    def test_url_exists(self):
        self.assertTrue(fetch.url_exists(self.base + "/ok", timeout=5))
        self.assertTrue(fetch.url_exists(self.base + "/nohead", timeout=5))
        self.assertEqual(Handler.seen_headers["/nohead"].get("Range"), "bytes=0-0")
        self.assertFalse(fetch.url_exists(self.base + "/missing", timeout=5))

    def test_offline(self):
        self._dl("/ok")
        with mock.patch.object(fetch, "OFFLINE", True):
            self.assertTrue(self._dl("/ok").exists())  # cached: fine
            with self.assertRaises(fetch.OfflineError):
                self._dl("/ok", "other.csv")
            with self.assertRaises(fetch.OfflineError):
                fetch.url_exists(self.base + "/ok")
        self.assertEqual(Handler.hits["/ok"], 1)

    def _prefix(self, path, rel="t.dat", **kw):
        with mock.patch("builtins.print"):
            return fetch.download_prefix("src", self.base + path, rel, "0500000US", header_start="GEO_ID|", timeout=5, **kw)

    def test_download_prefix_keeps_header_and_block(self):
        dest = self._prefix("/table")
        want = b"GEO_ID|X\n0400000US01|1\n0500000US01001|2\n0500000US01003|3\n"  # up to the block's end
        self.assertEqual(dest.read_bytes(), want)
        m = fetch.read_manifest("src")["t.dat"]
        self.assertEqual(m["sha256"], hashlib.sha256(want).hexdigest())
        self.assertEqual(m["bytes"], len(want))
        self.assertIn("2 rows", m["partial"])
        self._prefix("/table")  # cached
        self.assertEqual(Handler.hits["/table"], 1)
        self.assertEqual(self._leftovers(), [])

    def test_download_prefix_rejects_wrong_header_and_retries(self):
        with self.assertRaises(fetch.UnexpectedContentError):
            self._prefix("/html", "h.dat")
        self.assertEqual(Handler.hits["/html"], 1)
        self.assertFalse((self.raw / "src" / "h.dat").exists())
        self.assertTrue(self._prefix("/flaky-table", "f.dat").exists())
        self.assertEqual(Handler.hits["/flaky-table"], 2)
        with mock.patch.object(fetch, "OFFLINE", True), self.assertRaises(fetch.OfflineError):
            self._prefix("/table", "other.dat")

    def test_download_prefix_dropped_connection_is_retried_not_cached(self):
        # readline() returns b"" on a dropped connection; the short body must not be cached.
        with self.assertRaises(ConnectionError):
            self._prefix("/cut-table", "c.dat")
        self.assertEqual(Handler.hits["/cut-table"], fetch.RETRIES)
        self.assertFalse((self.raw / "src" / "c.dat").exists())
        self.assertEqual(fetch.read_manifest("src"), {})
        self.assertEqual(self._leftovers(), [])
        dest = self._prefix("/cut-table-once", "d.dat")  # a retry that gets the whole block
        self.assertIn(b"0500000US01005", dest.read_bytes())
        self.assertIn("3 rows", fetch.read_manifest("src")["d.dat"]["partial"])

    def test_download_prefix_block_at_end_of_file(self):
        self.assertEqual(self._prefix("/table-last").read_bytes(), b"GEO_ID|X\n0400000US01|1\n0500000US01001|2\n")

    def test_discard(self):
        self._dl("/ok", "a.csv")
        self._dl("/ok", "b.csv")
        fetch.discard("src", "a.csv")
        self.assertFalse((self.raw / "src" / "a.csv").exists())
        self.assertEqual(sorted(fetch.read_manifest("src")), ["b.csv"])
        fetch.discard("src", "never.csv")  # no-op
        self._dl("/ok", "a.csv")  # re-downloaded
        self.assertEqual(Handler.hits["/ok"], 3)

    def test_adopt_records_a_file_saved_by_hand(self):
        dest = self.raw / "src" / "hand.zip"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(BODY)
        os.utime(dest, (1795000000, 1795000000))
        sha = hashlib.sha256(BODY).hexdigest()
        fetch.adopt("src", "https://example.org/hand.zip", "hand.zip", sha256=sha,
                    last_modified="Wed, 27 Dec 2023 10:30:01 GMT", note="by hand")
        m = fetch.read_manifest("src")["hand.zip"]
        self.assertEqual(m, {"url": "https://example.org/hand.zip", "sha256": sha, "bytes": len(BODY),
                             "retrieved": "2026-11-18T11:06:40+00:00", "last_modified": "Wed, 27 Dec 2023 10:30:01 GMT",
                             "note": "by hand"})
        fetch.adopt("src", "https://example.org/other", "hand.zip", sha256=sha)  # same bytes: the entry stays
        self.assertEqual(fetch.read_manifest("src")["hand.zip"]["url"], "https://example.org/hand.zip")
        with mock.patch.object(fetch, "OFFLINE", True):  # nothing to download
            fetch.adopt("src", "u", "hand.zip", sha256=sha)

    def test_adopt_refuses_other_bytes_and_missing_files(self):
        with self.assertRaises(FileNotFoundError):
            fetch.adopt("src", "u", "none.zip", sha256="0" * 64)
        (self.raw / "src").mkdir()
        (self.raw / "src" / "x.zip").write_bytes(BODY)
        with self.assertRaisesRegex(ValueError, "pinned"):
            fetch.adopt("src", "u", "x.zip", sha256="0" * 64)
        self.assertEqual(fetch.read_manifest("src"), {})

    def test_retryable_classification(self):
        for code, expect in ((503, True), (500, True), (404, False)):
            exc = urllib.error.HTTPError("u", code, "x", {}, None)
            self.addCleanup(exc.close)
            self.assertIs(fetch._retryable(exc), expect)
        self.assertTrue(fetch._retryable(urllib.error.URLError("refused")))
        self.assertTrue(fetch._retryable(TimeoutError()))
        self.assertTrue(fetch._retryable(http.client.IncompleteRead(b"x", 10)))
        self.assertTrue(fetch._retryable(ConnectionError("short read")))
        self.assertFalse(fetch._retryable(fetch.UnexpectedContentError("html")))
        self.assertFalse(fetch._retryable(KeyboardInterrupt()))


class KeptAliveHandler(Handler):
    """Handler over HTTP/1.1, counting the connections it is opened on (Handler answers HTTP/1.0: one per request)."""
    protocol_version = "HTTP/1.1"
    connections = 0

    def setup(self):
        KeptAliveHandler.connections += 1
        super().setup()


class DownloadManyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), KeptAliveHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.hits.clear()
        KeptAliveHandler.connections = 0
        self.tmp = tempfile.TemporaryDirectory()
        self.raw = Path(self.tmp.name)
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch.object(fetch, "BACKOFF", 0.0),
                  mock.patch.object(fetch, "OFFLINE", False), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _many(self, items, **kw):
        return fetch.download_many("src", [(self.base + path, rel) for path, rel in items], timeout=5, **kw)

    def test_one_connection_for_the_batch_and_the_manifest_of_download(self):
        paths = self._many([("/ok", "a/1.csv"), ("/dated", "a/2.csv"), ("/ok", "b.csv")])
        self.assertEqual(paths, [self.raw / "src" / r for r in ("a/1.csv", "a/2.csv", "b.csv")])
        self.assertTrue(all(p.read_bytes() == BODY for p in paths))
        self.assertEqual(KeptAliveHandler.connections, 1)
        m = fetch.read_manifest("src")
        self.assertEqual(sorted(m), ["a/1.csv", "a/2.csv", "b.csv"])
        self.assertEqual(m["a/1.csv"]["sha256"], hashlib.sha256(BODY).hexdigest())
        self.assertEqual(m["a/1.csv"]["bytes"], len(BODY))
        self.assertEqual(m["a/1.csv"]["url"], self.base + "/ok")
        self.assertEqual(m["a/2.csv"]["last_modified"], "Mon, 16 Nov 2026 11:05:08 GMT")
        self.assertNotIn("last_modified", m["b.csv"])

    def test_cached_files_are_skipped_and_force_refetches(self):
        self._many([("/ok", "a.csv")])
        self._many([("/ok", "a.csv"), ("/ok", "b.csv")])
        self.assertEqual(Handler.hits["/ok"], 2)
        self._many([("/ok", "a.csv")], force=True)
        self.assertEqual(Handler.hits["/ok"], 3)

    def test_transient_errors_and_dropped_connections_are_retried(self):
        self._many([("/flaky", "f.csv"), ("/short-once", "s.csv"), ("/busy", "b.csv")])
        self.assertEqual((Handler.hits["/flaky"], Handler.hits["/short-once"]), (3, 2))
        self.assertEqual((self.raw / "src" / "s.csv").read_bytes(), BODY)

    def test_a_4xx_raises_and_keeps_what_was_fetched(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._many([("/ok", "a.csv"), ("/missing", "m.csv")])
        cm.exception.close()
        self.assertEqual(Handler.hits["/missing"], 1)
        self.assertEqual(sorted(fetch.read_manifest("src")), ["a.csv"])  # flushed although the batch failed
        self.assertFalse((self.raw / "src" / "m.csv").exists())

    def test_gives_up_after_retries(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._many([("/down", "d.csv")])
        cm.exception.close()
        self.assertEqual(Handler.hits["/down"], fetch.RETRIES)
        self.assertEqual(list((self.raw / "src").glob("*.part")), [])

    def test_an_extra_root_reaches_the_kept_alive_tls_connection(self):
        made = []

        class Conn:
            def __init__(self, host, timeout, **kw):
                made.append(kw)

            def request(self, *a, **kw):
                raise ConnectionError("stop here")

            def close(self):
                pass

        ctx = object()
        with mock.patch.object(fetch.http.client, "HTTPSConnection", Conn), \
                mock.patch.object(fetch, "_context", return_value=ctx) as context:
            with self.assertRaises(ConnectionError):
                fetch.download_many("src", [("https://example.org/a", "a")], cafile=Path("root.pem"))
            with self.assertRaises(ConnectionError):
                fetch.download_many("src", [("https://example.org/a", "a")])
        context.assert_called_once_with(Path("root.pem"))
        self.assertEqual(made[0], {"context": ctx})
        self.assertEqual(made[-1], {})  # without one, the connection is opened as before

    def test_offline_and_one_server_per_batch(self):
        self._many([("/ok", "a.csv")])
        with mock.patch.object(fetch, "OFFLINE", True):
            self.assertEqual(self._many([("/ok", "a.csv")]), [self.raw / "src" / "a.csv"])
            with self.assertRaises(fetch.OfflineError):
                self._many([("/ok", "b.csv")])
        with self.assertRaises(ValueError):
            fetch.download_many("src", [(self.base + "/ok", "x"), ("https://example.org/ok", "y")])

    def test_get_many_yields_every_answer_over_one_connection_and_caches_nothing(self):
        got = list(fetch.get_many([self.base + p for p in ("/ok", "/missing", "/flaky", "/down", "/html")],
                                  ok=(200, 404), headers={"Accept": "application/xml"}, timeout=5))
        self.assertEqual([(u[len(self.base):], s) for u, s, _ in got],
                         [("/ok", 200), ("/missing", 404), ("/flaky", 200), ("/down", 500), ("/html", 200)])
        self.assertEqual(got[0][2], BODY)
        self.assertEqual(got[3][2], b"")  # gave up after RETRIES: yielded, not raised
        self.assertEqual((Handler.hits["/missing"], Handler.hits["/flaky"], Handler.hits["/down"]),
                         (1, 3, fetch.RETRIES))
        self.assertEqual(Handler.seen_headers["/ok"]["Accept"], "application/xml")
        self.assertEqual(KeptAliveHandler.connections, 1)
        self.assertFalse((self.raw / "src").exists())

    def test_get_many_offline_and_one_server(self):
        with mock.patch.object(fetch, "OFFLINE", True), self.assertRaises(fetch.OfflineError):
            list(fetch.get_many([self.base + "/ok"]))
        with self.assertRaises(ValueError):
            list(fetch.get_many([self.base + "/ok", "https://example.org/ok"]))


if __name__ == "__main__":
    unittest.main()
