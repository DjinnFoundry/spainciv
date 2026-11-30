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
            poly: str = "39.5,-0.4 39.6,-0.4 39.6,-0.3 39.5,-0.4", extra: str = "") -> bytes:
    phen_name = {"PR": "Lluvias", "TO": "Tormentas", "VI": "Vientos", "CO": "Costeros"}.get(phen, phen)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><msgType>Alert</msgType>
<info><language>es-ES</language><eventCode><valueName>AEMET-Meteoalerta fenomeno</valueName>
<value>{phen};{phen_name}</value></eventCode><onset>{onset}</onset><expires>{expires}</expires>
<parameter><valueName>AEMET-Meteoalerta nivel</valueName><value>{level}</value></parameter>
<area><areaDesc>{name}</areaDesc><polygon>{poly}</polygon>{f"<polygon>{extra}</polygon>" if extra else ""}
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

    def test_an_expired_datos_link_is_not_kept_and_the_envelope_is_asked_again(self):
        sh = "https://opendata.aemet.es/opendata/sh/d2024-11-01"
        expired = b'{\n  "descripcion" : "datos expirados",\n  "estado" : 404\n}'
        self.script[sh] = [Response(expired, "application/json", sh)]
        self.run_fetch()
        self.assertEqual(self.calls.count(A.window_url(date(2024, 11, 1), date(2024, 11, 2))), 2)
        self.assertEqual(self.src.read_windows()["2024-11-01"], "tar")
        self.assertTrue(tarfile.is_tarfile(self.raw / "aemet_avisos" / "archivo" / "2024-11-01.tar"))

    def test_a_cached_file_that_is_not_a_tar_is_fetched_again(self):
        self.run_fetch()
        (self.raw / "aemet_avisos" / "archivo" / "2024-10-28.tar").write_bytes(b'{"estado": 404}')
        self.calls.clear()
        self.run_fetch()
        self.assertIn(A.window_url(date(2024, 10, 28), date(2024, 10, 29)), self.calls)
        self.assertTrue(tarfile.is_tarfile(self.raw / "aemet_avisos" / "archivo" / "2024-10-28.tar"))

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

    def test_an_empty_answer_for_a_recent_window_is_asked_again(self):
        self.empty = {"2024-11-01"}
        with mock.patch.object(A, "_today", return_value=date(2024, 11, 3)):
            self.run_fetch()
            self.assertNotIn("2024-11-01", self.src.read_windows())  # maybe not archived yet
            self.calls.clear()
            self.run_fetch()
        self.assertIn(A.window_url(date(2024, 11, 1), date(2024, 11, 2)), self.calls)
        with mock.patch.object(A, "_today", return_value=date(2024, 11, 30)):
            self.run_fetch()
        self.assertEqual(self.src.read_windows()["2024-11-01"], "vacia")

    def test_requests_are_paced(self):
        clock = [0.0]
        with mock.patch.object(A.time, "monotonic", side_effect=lambda: clock[0]):
            A._last_request[0] = -100.0
            A._pace()
            A._pace()
        self.assertEqual(self.sleeps[-1], A.PACE_S)


# ------------------------------------------------------------------ the in-force count

def t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def warn(zone, level, phen, onset, expires):
    return {"zone": zone, "zones": [zone], "level": level, "phen": phen, "onset": t(onset), "expires": t(expires)}


def ords(*days: str) -> set[int]:
    return {date.fromisoformat(d).toordinal() for d in days}


class CountTest(unittest.TestCase):
    FIRST, END = date(2024, 1, 1), date(2024, 12, 31)

    def run_count(self, snaps):
        return A.count([(t(s), w) for s, w in snaps], self.FIRST, self.END)

    def test_a_warning_withdrawn_before_its_onset_is_not_counted(self):
        days = self.run_count([
            ("2024-10-27T06:00:00+00:00", [warn("774602", "naranja", "PR", "2024-10-29T00:00:00+01:00",
                                               "2024-10-29T23:59:59+01:00")]),
            ("2024-10-28T06:00:00+00:00", []),
        ])
        self.assertEqual(days, {})

    def test_an_upgrade_mid_event_counts_both_levels(self):
        days = self.run_count([
            ("2024-10-29T04:00:00+00:00", [warn("774602", "naranja", "PR", "2024-10-29T06:00:00+01:00",
                                               "2024-10-30T23:59:59+01:00")]),
            ("2024-10-29T12:00:00+00:00", [warn("774602", "rojo", "PR", "2024-10-29T13:00:00+01:00",
                                               "2024-10-29T23:59:59+01:00"),
                                          warn("774602", "naranja", "PR", "2024-10-30T00:00:00+01:00",
                                               "2024-10-30T23:59:59+01:00")]),
        ])
        self.assertEqual(days["774602"]["PR"]["o"], ords("2024-10-29", "2024-10-30"))
        self.assertEqual(days["774602"]["PR"]["r"], ords("2024-10-29"))

    def test_a_warning_expiring_before_the_next_snapshot_stops_there(self):
        days = self.run_count([
            ("2024-03-01T06:00:00+00:00", [warn("611102", "naranja", "VI", "2024-03-01T08:00:00+01:00",
                                               "2024-03-01T20:59:59+01:00")]),
            ("2024-03-04T06:00:00+00:00", []),
        ])
        self.assertEqual(days["611102"]["VI"]["o"], ords("2024-03-01"))

    def test_the_last_snapshot_rules_until_the_end_of_the_archive(self):
        days = A.count([(t("2024-12-31T20:00:00+00:00"),
                         [warn("611102", "rojo", "VI", "2024-12-31T00:00:00+01:00", "2025-01-02T00:00:00+01:00")])],
                       self.FIRST, self.END)
        self.assertEqual(days["611102"]["VI"]["o"], ords("2024-12-31"))  # nothing after END

    def test_local_day_madrid_versus_canarias(self):
        # 23:30 UTC on 14 May: 01:30 of the 15th in Madrid (UTC+2), 00:30 of the 15th in Canarias (UTC+1),
        # while 22:30 UTC is still the 14th in Canarias and the 15th in Madrid.
        span = ("2024-05-14T22:30:00+00:00", "2024-05-14T22:59:59+00:00")
        days = self.run_count([("2024-05-14T20:00:00+00:00", [warn("774602", "naranja", "AT", *span),
                                                              warn("659401", "naranja", "AT", *span)])])
        self.assertEqual(days["774602"]["AT"]["o"], ords("2024-05-15"))
        self.assertEqual(days["659401"]["AT"]["o"], ords("2024-05-14"))

    def test_midnight_expiry_does_not_touch_the_next_day(self):
        days = self.run_count([("2024-02-01T00:00:00+00:00", [warn("774602", "naranja", "NE",
                                                                   "2024-02-01T00:00:00+01:00",
                                                                   "2024-02-02T00:00:00+01:00")])])
        self.assertEqual(days["774602"]["NE"]["o"], ords("2024-02-01"))

    def test_gaps_longer_than_30_hours_are_listed(self):
        times = [t("2024-01-01T06:00:00+00:00"), t("2024-01-01T18:00:00+00:00"), t("2024-01-03T06:00:00+00:00")]
        g = A.gaps(times)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["hours"], 36.0)

    def test_an_archive_that_stops_before_its_end_has_a_gap_at_the_tail(self):
        times = [t("2024-01-01T06:00:00+00:00"), t("2024-01-01T18:00:00+00:00")]
        self.assertEqual(A.gaps(times, end=date(2024, 1, 1)), [])  # to midnight in Madrid: 5 h
        tail = A.gaps(times, end=date(2024, 1, 3))
        self.assertEqual(tail, [{"from": "2024-01-01T18:00:00+00:00", "to": "2024-01-03T23:00:00+00:00", "hours": 53.0}])


class ArchiveTest(unittest.TestCase):
    def test_green_files_are_skipped_but_give_polygons_and_each_name_is_parsed_once(self):
        arc = A.Archive()
        vv = cap_xml("774602", "verde", "", "2024-01-01T00:00:00+01:00", "2024-01-02T00:00:00+01:00",
                     name="Litoral norte de Valencia")
        yellow = cap_xml("774601", "amarillo", "PR", "2024-01-01T00:00:00+01:00", "2024-01-02T00:00:00+01:00")
        orange = cap_xml("774602", "naranja", "PR", "2024-01-01T00:00:00+01:00", "2024-01-02T00:00:00+01:00")
        self.assertIsNone(arc.read("Z_CAP_C_LEMM_20240101_AFAZ7746VV.xml", vv))
        self.assertIsNone(arc.read("Z_CAP_C_LEMM_20240101_AFAZ774601PRPR.xml", yellow))
        w = arc.read("Z_CAP_C_LEMM_20240101_AFAZ774602PRPR.xml", orange)
        self.assertEqual((w["level"], w["phen"], w["zones"]), ("naranja", "PR", ["774602"]))
        self.assertEqual(arc.zones["774602"]["name"], "Litoral norte de Valencia")
        self.assertEqual(arc.zones["774602"]["polygons"][0][0], [-0.4, 39.5])
        self.assertEqual(arc.phen_names, {"PR": "Lluvias"})
        arc.read("Z_CAP_C_LEMM_20240101_AFAZ774602PRPR.xml", b"not parsed again")
        self.assertEqual(arc.parsed, 3)


    def test_every_polygon_of_an_area_is_kept_and_their_areas_summed(self):
        arc = A.Archive()
        one = "40.0,-1.0 40.0,-0.9 40.1,-0.9 40.0,-1.0"
        two = "40.2,-1.4 40.2,-1.3 40.3,-1.3 40.2,-1.4"  # an exclave, like the Rincón de Ademuz
        vv = cap_xml("774601", "verde", "", "2024-01-01T00:00:00+01:00", "2024-01-02T00:00:00+01:00", poly=one,
                     extra=two)
        arc.read("Z_CAP_C_LEMM_20240101_AFAZ7746VV.xml", vv)
        rings = arc.zones["774601"]["polygons"]
        self.assertEqual([r[0] for r in rings], [[-1.0, 40.0], [-1.4, 40.2]])
        self.assertAlmostEqual(arc.areas["774601"][0], sum(A.area_km2(r) for r in rings))

    def test_issuances_skip_the_bytes_of_known_names(self):
        caps = [("a.xml", b"<a/>"), ("b.xml", b"<b/>")]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.tar"
            p.write_bytes(window_tar([("20240101060000", caps), ("20240101180000", caps)]))
            got = list(A.issuances(p, {"a.xml"}))
        self.assertEqual([s.hour for s, _ in got], [6, 18])
        self.assertEqual(got[0][1], [("a.xml", None), ("b.xml", b"<b/>")])


class ProcessTest(unittest.TestCase):
    FIRST, END = date(2024, 10, 28), date(2024, 10, 31)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch("pipeline.core.source.RAW", self.raw),
                  mock.patch.object(A, "FIRST", self.FIRST), mock.patch.object(A, "END", self.END),
                  mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        self.src = A.AemetAvisos()
        vv = ("Z_CAP_C_LEMM_20241028060000_AFAZ77VV.xml",
              cap_xml("774602", "verde", "", "2024-10-28T00:00:00+01:00", "2024-10-29T00:00:00+01:00",
                      name="Litoral norte de Valencia"))
        red = ("Z_CAP_C_LEMM_20241029050000_AFAZ774602PRPR.xml",
               cap_xml("774602", "rojo", "PR", "2024-10-29T06:00:00+01:00", "2024-10-29T23:59:59+01:00"))
        arch = self.raw / "aemet_avisos" / "archivo"
        arch.mkdir(parents=True)
        (arch / "2024-10-28.tar").write_bytes(window_tar([("20241028060000", [vv]),
                                                          ("20241029050000", [vv, red]),
                                                          ("20241029180000", [vv, red])]))
        self.src._write_windows({"2024-10-28": "tar", "2024-10-30": "vacia"})

    def test_process_writes_the_interim_layout(self):
        out = self.src.process()
        self.assertEqual(out["snapshots"], 3)
        self.assertEqual(out["windows"], {"tar": 1, "vacia": 1})
        self.assertEqual(out["zones"]["774602"]["name"], "Litoral norte de Valencia")
        self.assertFalse(out["zones"]["774602"]["coastal"])
        self.assertEqual(out["days"]["774602"]["PR"]["r"], [date(2024, 10, 29).toordinal()])
        self.assertEqual(out["phenomena"], {"PR": "Lluvias"})
        self.assertEqual(out["_files"], ["archivo/2024-10-28.tar"])
        # the last issuance is 18:00 UTC on the 29th and END is the 31st: the tail is a gap
        self.assertEqual(out["gaps"], [{"from": "2024-10-29T18:00:00+00:00", "to": "2024-10-31T23:00:00+00:00",
                                        "hours": 53.0}])

    def test_a_window_marked_tar_but_missing_fails(self):
        (self.raw / "aemet_avisos" / "archivo" / "2024-10-28.tar").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "not fetched"):
            self.src.process()

    def test_a_window_never_fetched_fails(self):
        self.src._write_windows({"2024-10-28": "tar"})
        with self.assertRaisesRegex(FileNotFoundError, "2024-10-30"):
            self.src.process()

    def test_a_land_zone_whose_area_changes_fails(self):
        big = ("Z_CAP_C_LEMM_20241030060000_AFAZ77VV.xml",
               cap_xml("774602", "verde", "", "2024-10-30T00:00:00+01:00", "2024-10-31T00:00:00+01:00",
                       poly="39.5,-0.4 39.8,-0.4 39.8,-0.1 39.5,-0.4"))
        (self.raw / "aemet_avisos" / "archivo" / "2024-10-30.tar").write_bytes(window_tar([("20241030060000", [big])]))
        self.src._write_windows({"2024-10-28": "tar", "2024-10-30": "tar"})
        with self.assertRaisesRegex(ValueError, "774602"):
            self.src.process()

    def test_cite_groups_the_tars(self):
        files = [{"file": f"archivo/2024-10-{d}.tar", "url": "https://opendata.aemet.es/opendata/sh/x", "sha256": "a",
                  "bytes": 10, "retrieved": f"2026-11-30T0{d[-1]}:00:00+00:00"} for d in ("28", "30")]
        files.append({"file": "metadatos.json", "url": "u", "sha256": "b", "bytes": 1, "retrieved": "r"})
        out = self.src.cite(files)
        self.assertEqual([f["file"] for f in out], ["metadatos.json", "archivo/*.tar (2)"])
        self.assertEqual(out[1]["bytes"], 20)
        self.assertNotIn("api_key", out[1]["url"])


if __name__ == "__main__":
    unittest.main()
