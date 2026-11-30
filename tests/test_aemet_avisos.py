"""AEMET Meteoalerta archive: windows, fetch (key, pacing, 429, empty windows) and the in-force count."""

import gzip
import io
import json
import tarfile
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.sources.es import aemet_avisos as A

KEY = "fake-key-3f9c1d7e-never-anywhere"
UTC = timezone.utc


# ------------------------------------------------------------------ synthetic CAP archives

def cap_xml(zone: str, level: str, phen: str, onset: str, expires: str, name: str = "Zona",
            poly: str = "39.5,-0.4 39.6,-0.4 39.6,-0.3 39.5,-0.4") -> bytes:
    phen_name = {"PR": "Lluvias", "TO": "Tormentas", "VI": "Vientos", "CO": "Costeros"}.get(phen, phen)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><msgType>Alert</msgType>
<info><language>es-ES</language><eventCode><valueName>AEMET-Meteoalerta fenomeno</valueName>
<value>{phen};{phen_name}</value></eventCode><onset>{onset}</onset><expires>{expires}</expires>
<parameter><valueName>AEMET-Meteoalerta nivel</valueName><value>{level}</value></parameter>
<area><areaDesc>{name}</areaDesc><polygon>{poly}</polygon>
<geocode><valueName>AEMET-Meteoalerta zona</valueName><value>{zone}</value></geocode></area></info>
<info><language>en-GB</language></info></alert>""".encode()


def _tar(members: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, data in members:
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def window_tar(snapshots: list[tuple[str, list[tuple[str, bytes]]]]) -> bytes:
    """[(yyyymmddHHMMSS, [(cap name, xml)])] → the datos tar of one window."""
    return _tar([(f"Z_CAP_C_LEMM_{stamp}_AFAE.gz", gzip.compress(_tar(caps))) for stamp, caps in snapshots])


class Response(io.BytesIO):
    def __init__(self, body: bytes, ctype="application/json", url=""):
        super().__init__(body)
        self.status, self.headers, self.url = 200, {"Content-Type": ctype, "Content-Length": str(len(body))}, url

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def http_error(url, code, body=b""):
    return urllib.error.HTTPError(url, code, f"HTTP {code}", {}, io.BytesIO(body))


# ------------------------------------------------------------------ windows

class WindowsTest(unittest.TestCase):
    def test_windows_cover_every_day_once(self):
        for first, end in ((date(2018, 6, 18), date(2018, 7, 1)), (date(2018, 6, 18), date(2018, 7, 2)), (A.FIRST, A.END)):
            days = [d for a, b in A.windows(first, end) for d in (a, b) if d <= b]
            covered = sorted({a + timedelta(days=i) for a, b in A.windows(first, end) for i in range((b - a).days + 1)})
            total = sum((b - a).days + 1 for a, b in A.windows(first, end))
            self.assertEqual(covered[0], first)
            self.assertEqual(covered[-1], end)
            self.assertEqual(total, (end - first).days + 1)
            self.assertEqual(len(covered), total)
            self.assertTrue(days)
            self.assertTrue(all((b - a).days < A.WINDOW_DAYS for a, b in A.windows(first, end)))

    def test_window_url_has_no_key(self):
        url = A.window_url(date(2024, 10, 29), date(2024, 10, 30))
        self.assertTrue(url.endswith("fechaini/2024-10-29T00:00:00UTC/fechafin/2024-10-30T23:59:59UTC"))
        self.assertNotIn("api_key", url)


# ------------------------------------------------------------------ fetch

class FetchTest(unittest.TestCase):
    FIRST, END = date(2024, 10, 28), date(2024, 11, 2)  # three windows

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        self.out = io.StringIO()
        self.sleeps: list[float] = []
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch("pipeline.core.source.RAW", self.raw),
                  mock.patch.object(fetch, "OFFLINE", False), mock.patch.object(fetch, "BACKOFF", 0.0),
                  mock.patch.object(A, "FIRST", self.FIRST), mock.patch.object(A, "END", self.END),
                  mock.patch.object(A.time, "sleep", side_effect=self.sleeps.append),
                  mock.patch.object(fetch.time, "sleep", side_effect=self.sleeps.append),
                  mock.patch.dict(A.os.environ, {A.KEY_ENV: KEY}), mock.patch("sys.stdout", self.out)):
            p.start()
            self.addCleanup(p.stop)
        self.src = A.AemetAvisos()
        self.calls: list[str] = []
        self.keys: list[str | None] = []
        self.empty = {"2024-10-30"}
        self.script: dict[str, list] = {}  # url → answers to give before the normal one
        self.tar = window_tar([("20241029060000", [("x_PR.xml", cap_xml("774602", "rojo", "PR",
                                                                         "2024-10-29T08:00:00+01:00",
                                                                         "2024-10-29T23:59:59+01:00"))])])

    def urlopen(self, req, timeout=None, context=None):
        url = req.full_url
        self.calls.append(url)
        self.keys.append(req.get_header("Api_key"))
        if self.script.get(url):
            answer = self.script[url].pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        if "/api/" in url:
            start = url.split("fechaini/")[1][:10]
            if start in self.empty:
                return Response(json.dumps({"descripcion": "No hay datos que satisfagan esos criterios",
                                            "estado": 404}).encode("iso-8859-15"), url=url)
            return Response(json.dumps({"descripcion": "exito", "estado": 200,
                                        "datos": f"https://opendata.aemet.es/opendata/sh/d{start}",
                                        "metadatos": "https://opendata.aemet.es/opendata/sh/meta"}).encode(), url=url)
        if url.endswith("/sh/meta"):
            return Response(b'{"copyright": "\\u00a9 AEMET"}', url=url)
        return Response(self.tar, "application/x-gtar;charset=ISO-8859-15", url)

    def run_fetch(self):
        with mock.patch.object(fetch.urllib.request, "urlopen", side_effect=self.urlopen), \
             mock.patch.object(A.urllib.request, "urlopen", side_effect=self.urlopen):
            self.src.fetch()

    def test_fetches_every_window_records_empty_ones_and_keeps_the_key_out(self):
        self.run_fetch()
        state = self.src.read_windows()
        self.assertEqual(state, {"2024-10-28": "tar", "2024-10-30": "vacia", "2024-11-01": "tar"})
        manifest = fetch.read_manifest("aemet_avisos")
        self.assertIn("archivo/2024-10-28.tar", manifest)
        self.assertEqual(manifest["archivo/2024-10-28.tar"]["url"], "https://opendata.aemet.es/opendata/sh/d2024-10-28")
        self.assertIn("metadatos.json", manifest)
        # the key travels in the header of API requests only, never to the sh/ downloads
        for url, key in zip(self.calls, self.keys):
            self.assertEqual(key, KEY if "/api/" in url else None, url)
            self.assertNotIn(KEY, url)
        for f in self.raw.rglob("*"):
            if f.is_file():
                self.assertNotIn(KEY.encode(), f.read_bytes(), f)
        self.assertNotIn(KEY, self.out.getvalue())
        self.assertTrue(all(s <= A.PACE_S for s in self.sleeps))

    def test_a_cached_archive_needs_no_key_and_no_network(self):
        self.run_fetch()
        self.calls.clear()
        with mock.patch.dict(A.os.environ, {A.KEY_ENV: ""}):
            self.run_fetch()
        self.assertEqual(self.calls, [])

    def test_a_tar_downloaded_before_an_interruption_is_not_asked_again(self):
        self.run_fetch()
        (self.raw / "aemet_avisos" / A.WINDOWS_FILE).write_text(json.dumps({"2024-10-30": "vacia"}))
        self.calls.clear()
        self.run_fetch()
        self.assertEqual(self.calls, [])

    def test_a_missing_key_exits_naming_the_variable(self):
        with mock.patch.dict(A.os.environ, {A.KEY_ENV: ""}), self.assertRaises(SystemExit) as cm:
            self.run_fetch()
        self.assertIn(A.KEY_ENV, str(cm.exception.code))
        self.assertNotIn("Traceback", str(cm.exception.code))
        self.assertEqual(self.calls, [])

    def test_offline_with_missing_windows_raises_offline_error(self):
        with mock.patch.object(fetch, "OFFLINE", True), self.assertRaises(fetch.OfflineError):
            self.run_fetch()

    def test_a_429_waits_a_minute_and_asks_the_envelope_again(self):
        url = A.window_url(date(2024, 10, 28), date(2024, 10, 29))
        self.script[url] = [http_error(url, 429, "Se ha alcanzado uno de los límites de uso".encode("iso-8859-15"))]
        self.run_fetch()
        self.assertEqual(self.calls.count(url), 2)
        self.assertIn(A.WAIT_429_S, self.sleeps)
        self.assertEqual(self.src.read_windows()["2024-10-28"], "tar")

    def test_a_429_on_the_datos_link_asks_for_a_new_envelope(self):
        sh = "https://opendata.aemet.es/opendata/sh/d2024-11-01"
        self.script[sh] = [http_error(sh, 429)] * fetch.RETRIES
        self.run_fetch()
        self.assertEqual(self.calls.count(A.window_url(date(2024, 11, 1), date(2024, 11, 2))), 2)
        self.assertEqual(self.src.read_windows()["2024-11-01"], "tar")

    def test_a_rejected_key_exits_cleanly_and_keeps_what_was_fetched(self):
        url = A.window_url(date(2024, 11, 1), date(2024, 11, 2))
        self.script[url] = [http_error(url, 401)]
        with self.assertRaises(SystemExit) as cm:
            self.run_fetch()
        self.assertIn("caducada", str(cm.exception.code))
        self.assertNotIn(KEY, str(cm.exception.code))
        self.assertEqual(self.src.read_windows(), {"2024-10-28": "tar", "2024-10-30": "vacia"})

    def test_estado_401_in_the_envelope_exits_cleanly(self):
        url = A.window_url(date(2024, 10, 28), date(2024, 10, 29))
        self.script[url] = [Response(b'{"descripcion": "API key invalido", "estado": 401}', url=url)]
        with self.assertRaises(SystemExit):
            self.run_fetch()

    def test_requests_are_paced(self):
        clock = [0.0]
        with mock.patch.object(A.time, "monotonic", side_effect=lambda: clock[0]):
            A._last_request[0] = -100.0
            A._pace()
            A._pace()
        self.assertEqual(self.sleeps[-1], A.PACE_S)


if __name__ == "__main__":
    unittest.main()
