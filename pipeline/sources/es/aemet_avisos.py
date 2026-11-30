"""AEMET's archive of Meteoalerta weather warnings (CAP 1.2), from 18 June 2018, the start of the archive.

The OpenData endpoint ``avisos_cap/archivo/fechaini/{start}/fechafin/{end}`` answers a JSON envelope
(``{descripcion, estado, datos, metadatos}``, ISO-8859-15) for windows of at most two days. ``datos`` is a short-lived
``https://opendata.aemet.es/opendata/sh/<id>`` URL that needs no key: a tar of one ``Z_CAP_C_LEMM_<UTC>_AFAE.gz`` per
issuance, each a gzipped tar of CAP files, one per zone (or community) × phenomenon × parameter. ``estado`` 404 means
the window has no data.

The key is read at fetch time from the AEMET_API_KEY environment variable (free at https://opendata.aemet.es/) and
sent in the ``api_key`` header only: it is never in a URL, a file, an exception or a printed line. A fully cached
archive needs no key. The archive is pinned to END; moving it is one line and a fetch with a key.

AEMET allows about 13 requests a minute on this endpoint, the ``sh/`` downloads included, and answers the next with
HTTP 429 and no Retry-After: the source waits PACE_S between any two requests and WAIT_429_S after a 429.
archivo/ventanas.json records each window as "tar" or "vacia" (empty), so offline runs know the empty ones. A window
that ends less than RECENT_DAYS before the fetch and comes back empty is not recorded: AEMET may not have archived it
yet, so the next fetch asks again and process refuses to run without it.
"""

from __future__ import annotations

import calendar
import gzip
import hashlib
import io
import json
import os
import re
import tarfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ...core import fetch
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_text

FIRST = date(2018, 6, 18)  # «datos desde 18/06/2018» (AEMET_OpenData_specification.json)
END = date(2026, 11, 29)  # pinned last day of the archive: the last whole day before the fetch of 30-11-2026
WINDOW_DAYS = 2  # the endpoint refuses longer windows («no puede ser superior a 2 dias»)
PACE_S = 4.7  # seconds between any two requests (AEMET allows about 13 a minute)
WAIT_429_S = 61  # AEMET's counter resets within a minute and sends no Retry-After
TRIES = 10  # attempts per window on 429 or a transient failure
KEY_ENV = "AEMET_API_KEY"
KEY_EXPIRES = "2026-12-02"
API = "https://opendata.aemet.es/opendata/api/avisos_cap/archivo/fechaini/{start}/fechafin/{end}"
WINDOWS_FILE = "archivo/ventanas.json"
META_FILE = "metadatos.json"
FLUSH_EVERY = 20
GAP_HOURS = 30  # AEMET issues at least twice a day: a longer silence between snapshots is a gap in the archive
RECENT_DAYS = 3  # an empty answer for a window this close to the fetch date may be AEMET's archive lag
AREA_TOLERANCE = 0.01  # a land zone's polygon area may not change more than 1 % across the archive

CAP = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
LEVELS = ("naranja", "rojo")
MADRID, CANARY = ZoneInfo("Europe/Madrid"), ZoneInfo("Atlantic/Canary")
SNAPSHOT = re.compile(r"Z_CAP_C_LEMM_(\d{14})_AFAE\.gz$")

_last_request = [0.0]


def windows(first: date | None = None, end: date | None = None) -> list[tuple[date, date]]:
    """Every window [d, d + 1] (the last one cut at `end`, END by default), covering each day from `first` (FIRST) to
    `end` once."""
    first, end = first or FIRST, end or END
    out, d = [], first
    while d <= end:
        out.append((d, min(d + timedelta(days=WINDOW_DAYS - 1), end)))
        d += timedelta(days=WINDOW_DAYS)
    return out


def window_url(start: date, last: date) -> str:
    """The key-free API URL of a window: from `start` 00:00:00 UTC to `last` 23:59:59 UTC."""
    return API.format(start=f"{start.isoformat()}T00:00:00UTC", end=f"{last.isoformat()}T23:59:59UTC")


def _pace() -> None:
    wait = _last_request[0] + PACE_S - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request[0] = time.monotonic()


def _rejected() -> SystemExit:
    return SystemExit(f"aemet_avisos: AEMET rechazó la clave de {KEY_ENV}: clave rechazada o caducada (caduca el "
                      f"{KEY_EXPIRES}); pide otra en https://opendata.aemet.es/ y vuelve a lanzar el fetch, que sigue "
                      "donde lo dejó")


def envelope(url: str, key: str) -> dict:
    """The API's JSON envelope for `url`, the key in the `api_key` header. HTTP errors come back as {"estado": code}
    so the caller decides; the key never reaches an exception message."""
    _pace()
    req = urllib.request.Request(url, headers={"User-Agent": fetch.USER_AGENT, "api_key": key,
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read()
    except urllib.error.HTTPError as exc:
        exc.close()
        return {"estado": exc.code}
    return json.loads(body.decode("iso-8859-15"))


def _local_tz(zone: str) -> ZoneInfo:
    """Canary zones (codes 65…) count days in Atlantic/Canary, the rest in Europe/Madrid."""
    return CANARY if zone.startswith("65") else MADRID


def snapshot_time(name: str) -> datetime:
    """The UTC issue time in an issuance file name (Z_CAP_C_LEMM_<yyyymmddHHMMSS>_AFAE.gz)."""
    m = SNAPSHOT.search(name)
    if not m:
        raise ValueError(f"not an AEMET issuance file: {name}")
    return datetime.strptime(m.group(1), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def _param(info: ET.Element, name: str) -> str | None:
    for p in info.findall("c:parameter", CAP):
        if p.findtext("c:valueName", namespaces=CAP) == name:
            return p.findtext("c:value", namespaces=CAP)
    return None


def polygon(text: str) -> list[list[float]]:
    """A CAP polygon ("lat,lon lat,lon …") as [[lon, lat], …]."""
    out = []
    for pair in text.split():
        lat, lon = pair.split(",")
        out.append([float(lon), float(lat)])
    return out


def _today() -> date:
    return date.today()


def area_km2(ring: list[list[float]]) -> float:
    """A lon/lat ring's area in km² (equirectangular at its mean latitude: enough to compare a zone with itself)."""
    import math
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    kx, ky = 111.32 * math.cos(lat0), 110.57
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += x1 * kx * y2 * ky - x2 * kx * y1 * ky
    return abs(s) / 2


def parse_cap(data: bytes) -> dict:
    """One CAP file: {level, phen, phen_name, onset, expires, areas: [(zone, name, [polygon text])]} from its es-ES info
    (the first one). An area may have several polygons (an exclave, or islands): all are kept."""
    root = ET.fromstring(data)
    info = next((i for i in root.findall("c:info", CAP) if i.findtext("c:language", namespaces=CAP) == "es-ES"),
                root.find("c:info", CAP))
    code = info.findtext("c:eventCode/c:value", namespaces=CAP) or ""
    phen, _, phen_name = code.partition(";")
    areas = []
    for a in info.findall("c:area", CAP):
        zone = None
        for g in a.findall("c:geocode", CAP):
            if g.findtext("c:valueName", namespaces=CAP) == "AEMET-Meteoalerta zona":
                zone = g.findtext("c:value", namespaces=CAP)
        polys = [p.text for p in a.findall("c:polygon", CAP) if p.text and p.text.strip()]
        areas.append((zone, a.findtext("c:areaDesc", namespaces=CAP), polys))
    return {"level": _param(info, "AEMET-Meteoalerta nivel"), "phen": phen, "phen_name": phen_name,
            "onset": datetime.fromisoformat(info.findtext("c:onset", namespaces=CAP)),
            "expires": datetime.fromisoformat(info.findtext("c:expires", namespaces=CAP)), "areas": areas}


def _green(name: str) -> bool:
    """VV files are the «verde» (no warning) messages of each community; they carry every zone's polygon."""
    return "VV" in name.rsplit("_", 1)[-1]


def issuances(path, known=frozenset()):
    """One window's tar, one issuance at a time: (issue time, [(CAP file name, bytes)]) in the tar's order. The bytes
    of a name in `known` are not read (None): a name always holds the same bytes."""
    with tarfile.open(path) as outer:
        for m in outer:
            if not m.isfile():
                continue
            data = gzip.decompress(outer.extractfile(m).read())
            with tarfile.open(fileobj=io.BytesIO(data)) as inner:
                caps = [(im.name, None if im.name in known else inner.extractfile(im).read())
                        for im in inner.getmembers() if im.isfile()]
            yield snapshot_time(m.name), caps


class Archive:
    """Reads issuances and parses each CAP file name once (a name always holds the same bytes)."""

    def __init__(self):
        self.cache: dict[str, dict | None] = {}
        self.zones: dict[str, dict] = {}
        self.areas: dict[str, list[float]] = {}
        self.phen_names: dict[str, str] = {}
        self.parsed = 0

    def read(self, name: str, data: bytes) -> dict | None:
        """The warning of one CAP file when it is orange or red, else None. Polygons are kept once per zone, and each
        later version's area is recorded for the stability check."""
        if name in self.cache:
            return self.cache[name]
        green = _green(name)
        cap = parse_cap(data)
        self.parsed += 1
        for zone, desc, polys in cap["areas"]:
            if not zone or not polys:
                continue
            rings = [polygon(p) for p in polys]
            if zone not in self.zones:
                self.zones[zone] = {"name": desc, "coastal": zone.endswith("C"), "polygons": rings}
            if green and not zone.endswith("C"):
                self.areas.setdefault(zone, []).append(sum(area_km2(r) for r in rings))
        out = None
        if not green and cap["level"] in LEVELS and cap["phen"]:
            self.phen_names.setdefault(cap["phen"], cap["phen_name"])
            out = {"level": cap["level"], "phen": cap["phen"], "onset": cap["onset"], "expires": cap["expires"],
                   "zones": [z for z, _, _ in cap["areas"] if z]}
        self.cache[name] = out
        return out


def mark_days(days: dict, zone: str, phen: str, level: str, start: datetime, stop: datetime,
              first: date, end: date) -> None:
    """Add to days[zone][phen]["o"] (and ["r"] when red) every local calendar day the in-force span [start, stop)
    touches, clipped to [first, end]."""
    if start >= stop:
        return
    tz = _local_tz(zone)
    d = start.astimezone(tz).date()
    last = (stop - timedelta(microseconds=1)).astimezone(tz).date()
    slot = days.setdefault(zone, {}).setdefault(phen, {"o": set(), "r": set()})
    while d <= last:
        if first <= d <= end:
            slot["o"].add(d.toordinal())
            if level == "rojo":
                slot["r"].add(d.toordinal())
        d += timedelta(days=1)


def count(snapshots: list[tuple[datetime, list[dict]]], first: date = FIRST, end: date = END) -> dict:
    """The in-force rule. Snapshot k (sorted by issue time S_k) rules over [S_k, S_k+1); the last one up to END + 1 day.
    Each orange or red warning in snapshot k counts over [onset, expires) ∩ [S_k, S_k+1): a warning withdrawn before
    its onset is never counted. Returns {zone: {phen: {"o": set(ordinals), "r": set(ordinals)}}}."""
    snapshots = sorted(snapshots, key=lambda s: s[0])
    horizon = datetime.combine(end + timedelta(days=2), datetime.min.time(), timezone.utc)  # past END's last local hour
    days: dict = {}
    for k, (sent, warns) in enumerate(snapshots):
        until = snapshots[k + 1][0] if k + 1 < len(snapshots) else horizon
        for w in warns:
            start, stop = max(w["onset"], sent), min(w["expires"], until)
            for zone in w["zones"]:
                mark_days(days, zone, w["phen"], w["level"], start, stop, first, end)
    return days


def long_day(d: date) -> str:
    """'18 June 2018' (texts_es.vintage gives it in Spanish)."""
    return f"{d.day} {calendar.month_name[d.month]} {d.year}"


def archive_end(end: date) -> datetime:
    """The end of the archive in UTC: midnight after `end`, mainland time."""
    return datetime.combine(end + timedelta(days=1), datetime.min.time(), MADRID).astimezone(timezone.utc)


def gaps(times: list[datetime], hours: float = GAP_HOURS, end: date | None = None) -> list[dict]:
    """Silences longer than `hours` between consecutive snapshots, and from the last one to the end of `end` (when
    given) — an archive that stops early has a gap at its tail."""
    times = sorted(times)
    marks = times + ([archive_end(end)] if end and times and archive_end(end) > times[-1] else [])
    return [{"from": a.isoformat(), "to": b.isoformat(), "hours": round((b - a).total_seconds() / 3600, 1)}
            for a, b in zip(marks, marks[1:]) if (b - a).total_seconds() > hours * 3600]


class AemetAvisos(Source):
    info = SourceInfo(
        id="aemet_avisos",
        title="Meteoalerta warnings archive (AEMET OpenData, CAP), from 18 June 2018",
        publisher="Agencia Estatal de Meteorología (AEMET)",
        homepage="https://opendata.aemet.es/",
        license="AEMET Nota legal: reuse allowed citing AEMET as the author (Ley 37/2007 as amended by Ley 18/2015); "
                "AEMET does not endorse this map",
        description="Every Meteoalerta issuance AEMET archived since 18 June 2018, in CAP 1.2: for each warning zone "
        "and phenomenon, the level (green, yellow, orange, red) and when it is in force. These are warnings AEMET "
        "issued, not events that happened; each zone has its own thresholds (Plan Meteoalerta).",
        used_for=["Orange and red warnings lens"],
    )

    # ------------------------------------------------------------------ fetch

    def _windows_path(self):
        return self.raw_dir / WINDOWS_FILE

    def read_windows(self) -> dict[str, str]:
        p = self._windows_path()
        return json.loads(p.read_text()) if p.exists() else {}

    def _write_windows(self, state: dict[str, str]) -> None:
        atomic_write_text(self._windows_path(), json.dumps(dict(sorted(state.items())), indent=1))

    def _tar(self, start: date) -> str:
        return f"archivo/{start.isoformat()}.tar"

    def _good_tar(self, start: date) -> bool:
        """The window's tar is on disk and is a tar (not, say, AEMET's «datos expirados» JSON)."""
        p = self.raw_dir / self._tar(start)
        return p.exists() and tarfile.is_tarfile(p)

    def _cached(self, state: dict, start: date) -> bool:
        s = state.get(start.isoformat())
        return s == "vacia" or (s == "tar" and self._good_tar(start))

    def fetch(self, force=False):
        wins = windows()
        state = {} if force else self.read_windows()
        manifest = fetch.read_manifest(self.id)
        for start, _ in wins:  # a tar downloaded before an interruption flushed ventanas.json
            if start.isoformat() not in state and self._tar(start) in manifest and self._good_tar(start):
                state[start.isoformat()] = "tar"
        todo = [w for w in wins if not self._cached(state, w[0])]
        meta_missing = force or not (self.raw_dir / META_FILE).exists()
        if not todo and not meta_missing:
            return
        if fetch.OFFLINE:
            raise fetch.OfflineError(f"--offline: {len(todo)} windows of aemet_avisos are not cached")
        key = os.environ.get(KEY_ENV, "").strip()
        if not key:
            raise SystemExit(f"aemet_avisos: {KEY_ENV} no está definida; pide una clave gratuita en "
                             f"https://opendata.aemet.es/ y lanza «{KEY_ENV}=… python -m pipeline fetch aemet_avisos "
                             f"--country es» ({len(todo)} ventanas por bajar)")
        print(f"    {len(todo)} windows of {WINDOW_DAYS} days to fetch, {PACE_S:g} s apart")
        done = 0
        try:
            for start, last in todo:
                got = self._fetch_window(start, last, key, force, meta_missing)
                if got == "pendiente":
                    state.pop(start.isoformat(), None)
                else:
                    state[start.isoformat()] = got
                meta_missing = meta_missing and not (self.raw_dir / META_FILE).exists()
                done += 1
                if done % FLUSH_EVERY == 0:
                    self._write_windows(state)
                    print(f"      {done} of {len(todo)} windows")
            if meta_missing:  # every window left to fetch was empty
                self._fetch_meta(key, force)
        finally:
            self._write_windows(state)

    def _fetch_meta(self, key: str, force: bool) -> None:
        for start, last in reversed(windows()):
            env = self._envelope(window_url(start, last), key)
            if env.get("metadatos"):
                _pace()
                self.download(env["metadatos"], META_FILE, force=force)
                return

    def _envelope(self, url: str, key: str) -> dict:
        """The envelope of `url`, waiting out 429s and transient failures (TRIES attempts)."""
        for n in range(1, TRIES + 1):
            try:
                env = envelope(url, key)
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as exc:
                if n == TRIES:
                    raise RuntimeError(f"aemet_avisos: {url}: {type(exc).__name__}") from None
                print(f"      {type(exc).__name__}; retrying in {WAIT_429_S} s")
                time.sleep(WAIT_429_S)
                continue
            estado = env.get("estado")
            if estado in (401, 403):
                raise _rejected()
            if estado == 429 or (isinstance(estado, int) and estado >= 500):
                if n == TRIES:
                    raise RuntimeError(f"aemet_avisos: {url}: HTTP {estado} after {TRIES} tries")
                print(f"      HTTP {estado}; waiting {WAIT_429_S} s")
                time.sleep(WAIT_429_S)
                continue
            return env
        raise AssertionError("unreachable")

    def _fetch_window(self, start: date, last: date, key: str, force: bool, want_meta: bool) -> str:
        url = window_url(start, last)
        for n in range(1, TRIES + 1):
            env = self._envelope(url, key)
            estado = env.get("estado")
            if estado == 404:
                if last >= _today() - timedelta(days=RECENT_DAYS):  # maybe not archived yet: ask again next time
                    print(f"      {start}: AEMET has nothing yet; not recorded as empty")
                    return "pendiente"
                return "vacia"
            if estado != 200 or not env.get("datos"):
                raise RuntimeError(f"aemet_avisos: {url}: estado {estado} ({env.get('descripcion', '')})")
            try:
                _pace()
                self.download(env["datos"], self._tar(start), force=force or not self._good_tar(start),
                              expect_binary=True)
                if not self._good_tar(start):  # the sh/ link answered 200 with an error, e.g. «datos expirados»
                    body = (self.raw_dir / self._tar(start)).read_bytes()[:200].decode("latin-1", "replace")
                    self.discard(self._tar(start))
                    if n == TRIES:
                        raise RuntimeError(f"aemet_avisos: {env['datos']}: not a tar ({' '.join(body.split())})")
                    print(f"      datos is not a tar ({' '.join(body.split())[:80]}); asking again")
                    continue
                if want_meta and env.get("metadatos"):
                    _pace()
                    self.download(env["metadatos"], META_FILE, force=force)
                return "tar"
            except urllib.error.HTTPError as exc:  # the sh/ link may also be refused or have expired
                exc.close()
                if exc.code in (401, 403):
                    raise _rejected() from None
                if n == TRIES or exc.code not in (404, 410, 429) and exc.code < 500:
                    raise RuntimeError(f"aemet_avisos: {env['datos']}: HTTP {exc.code}") from None
                print(f"      datos HTTP {exc.code}; waiting {WAIT_429_S} s and asking again")
                time.sleep(WAIT_429_S)
        raise AssertionError("unreachable")

    # ------------------------------------------------------------------ process

    def cite(self, files: list[dict]) -> list[dict]:
        """The Almanac lists the window tars as one row (their bytes summed, the latest retrieval, a hash of their
        hashes) with the key-free API pattern: 1,544 rows of one endpoint say nothing more."""
        tars = [f for f in files if f["file"].startswith("archivo/")]
        if not tars:
            return files
        joined = hashlib.sha256("".join(f["sha256"] for f in tars).encode()).hexdigest()
        entry = {"file": f"archivo/*.tar ({len(tars)})",
                 "url": API.format(start="{AAAA-MM-DDT00:00:00UTC}", end="{AAAA-MM-DDT23:59:59UTC}"),
                 "retrieved": max(f["retrieved"] for f in tars), "sha256": joined, "bytes": sum(f["bytes"] for f in tars)}
        return [f for f in files if f not in tars] + [entry]

    def tars(self) -> list[str]:
        """The tars of every window, oldest first. Fails when a window was never fetched or its tar is missing."""
        state = self.read_windows()
        out, missing = [], []
        for start, _ in windows():
            s = state.get(start.isoformat())
            if s == "vacia":
                continue
            if s != "tar" or not self._good_tar(start):
                missing.append(start.isoformat())
                continue
            out.append(self._tar(start))
        if missing:
            raise FileNotFoundError(f"aemet_avisos: {len(missing)} windows not fetched (first {missing[0]}); run "
                                    f"{KEY_ENV}=… python -m pipeline fetch aemet_avisos --country es")
        return out

    def process(self):
        archive = Archive()
        snapshots: dict[datetime, list[dict]] = {}
        tars = self.tars()
        for k, rel in enumerate(tars):
            for sent, caps in issuances(self.raw_dir / rel, archive.cache.keys()):
                warns = [w for name, data in caps if (w := archive.read(name, data))]
                snapshots.setdefault(sent, warns)
            if (k + 1) % 100 == 0:
                print(f"    {k + 1} of {len(tars)} windows, {len(archive.cache)} CAP files")
        if not snapshots:
            raise RuntimeError("aemet_avisos: the archive holds no issuance")
        drift = {z: (min(a), max(a)) for z, a in archive.areas.items() if max(a) > min(a) * (1 + AREA_TOLERANCE)}
        if drift:
            raise ValueError(f"aemet_avisos: land zones whose area changes more than {AREA_TOLERANCE:.0%}: "
                             f"{sorted(drift)[:10]}")
        times = sorted(snapshots)
        days = count(list(snapshots.items()))
        state = self.read_windows()
        files = list(tars) + ([META_FILE] if (self.raw_dir / META_FILE).exists() else [])
        return {
            "vintage": f"Meteoalerta, {long_day(times[0].date())} – {long_day(END)}",
            "_files": files,
            "first_snapshot": times[0].isoformat(), "last_snapshot": times[-1].isoformat(), "end": END.isoformat(),
            "snapshots": len(times),
            "windows": {v: sum(1 for s in state.values() if s == v) for v in ("tar", "vacia")},
            "gaps": gaps(times, end=END),
            "zones": dict(sorted(archive.zones.items())),
            "phenomena": dict(sorted(archive.phen_names.items())),
            "days": {z: {p: {"o": sorted(v["o"]), "r": sorted(v["r"])} for p, v in sorted(ph.items())}
                     for z, ph in sorted(days.items())},
        }
