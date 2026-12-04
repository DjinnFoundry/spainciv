"""Road times to the nearest public hospital and urgent care point: the CartoCiudad geocoder and router (IGN/CNIG),
asked once per destination address and once per municipality–destination pair (DECISIONS F67, A73).

`fetch` reads other sources' interims, because what it asks depends on them (A73): the SIANE municipalities (the
origins, each municipality's capital), the hospitals (cnh_hospitales, osm_hospitales) and the urgent care points
(sanidad_urgencias). It knows nothing about hexes. It runs in rounds until nothing is pending:

1. **Geocoder**: every destination query not yet answered, into geocoder.jsonl, one line per request
   `{"k": "find|<query>", "a": answer}`, the answer trimmed to type, muniCode, lat, lng and id (null when the body is
   empty; a list for `candidates`).
2. **Placing** the destinations (health_places), from those answers.
3. **Routes**: every municipality–destination pair health_places.best_route still needs, into routes/<province of the
   origin>.jsonl, one line per pair `{"o": [lon, lat], "d": [lon, lat], "found": bool, "m": metres, "s": seconds}`.

Thousands of small answers are kept as trimmed JSON lines with one manifest entry per file (the trimming precedent is
fetch.download_prefix); one file per request would rewrite a manifest of tens of thousands of entries on every call.
Requests run on WORKERS threads, each retried RETRIES times with backoff on 5xx and timeouts; every line is flushed as
it arrives, so an interrupted fetch resumes where it stopped. A geocoder query that still answers HTTP 500 is kept as
no answer (`"err": 500`): the destination falls back to the next step. With --offline only the cache is read.

Licence (CartoCiudad FAQ, https://www.cartociudad.es/web/portal/faq): free use for any legitimate purpose, commercial
too, crediting «CC BY 4.0 www.scne.es/productos.html#CartoCiudad». CartoCiudad's TLS chain needs the HARICA root
(tls.HARICA_ROOT). The router has no ferries: a destination on another island comes back not found.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from ...core import fetch as core_fetch
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_text, load_interim
from . import health_places as hp
from .tls import HARICA_ROOT

GEOCODER = "https://www.cartociudad.es/geocoder/api/geocoder/"
ROUTER = "https://www.cartociudad.es/services/api/route"
GEOCODER_FILE = "geocoder.jsonl"
ROUTES_DIR = "routes"
WORKERS = 4
RETRIES = 3
BACKOFF = 2.0
TIMEOUT = 60
CANDIDATES_LIMIT = 10
NEEDS = ["siane", "cnh_hospitales", "sanidad_urgencias", "osm_hospitales"]
CREDIT = "CC BY 4.0 www.scne.es/productos.html#CartoCiudad"
FETCH_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError, OSError)


GEOCODE_FIELDS = ("type", "muniCode", "lat", "lng", "id", "poblacion")


def trim_geocode(body: str, ep: str, fields: tuple[str, ...] = GEOCODE_FIELDS):
    """A geocoder answer, trimmed to `fields` (by default what placing uses); None (find, reverseGeocode) or []
    (candidates) for an empty body."""
    if not body.strip():
        return [] if ep == "candidates" else None
    data = json.loads(body)
    if ep == "candidates":
        return [{f: c.get(f) for f in fields} for c in data or []]
    return {f: data.get(f) for f in fields} if data else None


def trim_route(origin, dest, body: str) -> dict:
    """A route answer, trimmed: found is "true"/"false" (strings), distance in metres and time in milliseconds."""
    data = json.loads(body)
    found = str(data.get("found", "false")).lower() == "true"
    rec = {"o": [round(origin[0], 5), round(origin[1], 5)], "d": [round(dest[0], 5), round(dest[1], 5)], "found": found}
    if found:
        rec.update(m=round(float(data["distance"])), s=round(float(data["time"]) / 1000))
    return rec


def read_jsonl(path: Path) -> list[dict]:
    """The complete lines of a JSONL cache (a line cut by an interruption is skipped: it is fetched again)."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def geocoded_of(lines: list[dict]) -> dict:
    return {r["k"]: r["a"] for r in lines}


def routes_of(lines: list[dict]) -> dict[tuple, tuple | None]:
    """{pair key: (metres, seconds) or None when no road route or it stopped short} (health_places.route_value)."""
    return {(k := hp.pair(r["o"], r["d"])): hp.route_value(k, r.get("m") if r["found"] else None, r.get("s"))
            for r in lines}


def geocode_url(request_key: str) -> str:
    ep, q = request_key.split("|", 1)
    if ep == "find_id":
        cid, kind = q.split("|", 1)
        return f"{GEOCODER}find?" + urllib.parse.urlencode({"id": cid, "type": kind})
    if ep == "candidates":
        return f"{GEOCODER}candidates?" + urllib.parse.urlencode({"q": q, "limit": CANDIDATES_LIMIT})
    return f"{GEOCODER}find?" + urllib.parse.urlencode({"q": q})


def route_url(origin, dest) -> str:
    return f"{ROUTER}?orig={origin[1]},{origin[0]}&dest={dest[1]},{dest[0]}&vehicle=CAR&locale=es"


def pending(munis: hp.Municipalities, hospital_sites: list[tuple], point_sites: list[tuple], routes: dict,
            geocoded: dict) -> tuple[dict[tuple, str], set[str]]:
    """({pair key: origin code}, {geocoder request}) of everything health_places.route_from still needs, for
    hospitals (K_HOSPITAL) and urgent care points (K_URGENT): the pairs, and the toponym of a municipality no route
    leaves."""
    out: dict[tuple, str] = {}
    geo: set[str] = set()
    for code in munis.codes:
        for places, k in ((hospital_sites, hp.K_HOSPITAL), (point_sites, hp.K_URGENT)):
            if not places:
                continue
            b = hp.route_from(code, munis, places, routes, k, geocoded)
            for p in b.missing:
                out.setdefault(p, code)
            if b.geocode:
                geo.add(b.geocode)
    return out, geo


class JsonlRequests:
    """Many small requests to a service on WORKERS threads, each answer appended as a JSON line as it arrives (resumable),
    with a manifest entry per JSONL file. Mixed into a Source: CartoCiudadSalud here, ign_hitos.IgnHitos (road names
    from the reverse geocoder). The TLS context trusts the HARICA root, which the IGN's services need."""

    PARTIAL = "trimmed answers, one JSON line per request (cartociudad.py)"  # the manifest's note on a JSONL file

    def __init__(self):
        self._lock = threading.Lock()
        self._ctx: ssl.SSLContext | None = None

    def _get(self, url: str) -> str:
        if self._ctx is None:
            self._ctx = ssl.create_default_context()
            self._ctx.load_verify_locations(cafile=str(HARICA_ROOT))
        req = urllib.request.Request(url, headers={"User-Agent": core_fetch.USER_AGENT})
        for n in range(1, RETRIES + 1):
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT, context=self._ctx) as r:
                    return r.read().decode("utf-8")
            except BaseException as exc:
                if n == RETRIES or not core_fetch._retryable(exc):
                    raise
                if isinstance(exc, urllib.error.HTTPError):
                    exc.close()
                time.sleep(BACKOFF * 2 ** (n - 1))
        raise AssertionError("unreachable")

    def _append(self, path: Path, rec: dict) -> None:
        """Append one line; after a line an interruption cut, on a line of its own (read_jsonl skips the cut one)."""
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "ab+") as f:
                cut = False
                if f.tell() > 0:
                    f.seek(-1, 2)
                    cut = f.read(1) != b"\n"
                f.write((b"\n" if cut else b"") + (json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                f.flush()

    def _record(self, rel: str, url: str) -> None:
        """The manifest entry of a JSONL file: its hash and size now, when it was first and last written. Unchanged
        files keep their entry; a file a killed fetch never recorded dates its first line from the file's creation."""
        path = self.raw_dir / rel
        if not path.exists():
            return
        body = path.read_bytes()
        sha = hashlib.sha256(body).hexdigest()
        manifest = core_fetch.read_manifest(self.id)
        old = manifest.get(rel, {})
        if old.get("sha256") == sha:
            return
        st = path.stat()
        born = datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime), timezone.utc)
        manifest[rel] = {
            "url": url, "sha256": sha, "bytes": len(body),
            "first_retrieved": old.get("first_retrieved", born.isoformat(timespec="seconds")),
            "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "partial": self.PARTIAL,
        }
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def _run(self, jobs: list, work, label: str) -> int:
        """Run work(job) on WORKERS threads; returns how many failed (left for the next fetch)."""
        failed, done, t0 = 0, 0, time.time()
        with ThreadPoolExecutor(WORKERS) as ex:
            for ok in ex.map(work, jobs):
                done += 1
                failed += not ok
                if done % 500 == 0 or done == len(jobs):
                    rate = done / max(time.time() - t0, 1e-6)
                    print(f"      {label}: {done}/{len(jobs)} ({rate:.1f}/s, {failed} failed)", flush=True)
        return failed


class CartoCiudadSalud(JsonlRequests, Source):
    info = SourceInfo(
        id="cartociudad_salud",
        title="CartoCiudad geocoder and car routes to hospitals and urgent care points",
        publisher="Instituto Geográfico Nacional / CNIG (CartoCiudad)",
        homepage="https://www.cartociudad.es/",
        license=f"Free use for any legitimate purpose, commercial included ({CREDIT})",
        description="Where each public hospital and urgent care point of the Ministerio de Sanidad's catalogues is, "
        "from its address (CartoCiudad geocoder, each answer checked against the municipality), and the car route "
        "from each municipality's capital to its nearest destinations over the IGN road network (CartoCiudad router: "
        "metres and seconds, without traffic). Trimmed answers, one line per request. No ferries.",
        used_for=["Hospital and Urgent care lenses: minutes by car", "«Where would you move?» panel"],
    )

    # -- inputs ------------------------------------------------------------------------------------------------

    def _inputs(self):
        try:
            siane, cnh, due, osm = (load_interim(n) for n in NEEDS)
        except FileNotFoundError as exc:
            raise RuntimeError(f"cartociudad_salud needs the interims of {', '.join(NEEDS)} ({exc})") from exc
        return hp.Municipalities(siane["municipalities"]), cnh["hospitals"], due["points"], osm["hospitals"]

    def _rounds(self, pending, work, label: str) -> int:
        """Fetch what `pending()` lists, round after round (an answer can make new requests pending), until nothing is
        pending or a round gets no answer at all (left for the next fetch; the builder then says what is missing).
        Returns how many requests were answered."""
        answered = 0
        while True:
            todo = pending()
            if not todo or self.offline:
                if todo:
                    print(f"    --offline: {len(todo)} {label} requests not cached")
                return answered
            print(f"    {label}: {len(todo)} requests")
            failed = self._run(todo, work, label)
            answered += len(todo) - failed
            if failed == len(todo):
                print(f"    ! {label}: no request of this round was answered; {len(todo)} left for the next fetch")
                return answered

    def fetch(self, force=False):
        munis, hospitals, points, osm = self._inputs()
        geo_path = self.raw_dir / GEOCODER_FILE
        if force:
            for p in [geo_path, *(self.raw_dir / ROUTES_DIR).glob("*.jsonl")]:
                self.discard(str(p.relative_to(self.raw_dir)))

        def state():
            geocoded = geocoded_of(read_jsonl(geo_path))
            sites = [hp.sites(hp.place_hospitals(hospitals, osm, geocoded, munis).placed)[0],
                     hp.sites(hp.place_points(points, geocoded, munis).placed)[0]]
            return geocoded, sites

        # 1-2: geocode until every destination is placed; then the toponyms of the origins no route leaves (4)
        def geocode_pending() -> list[str]:
            geocoded = geocoded_of(read_jsonl(geo_path))
            todo = hp.geocode_queries(hospitals, osm, points, geocoded, munis) - geocoded.keys()
            if not todo:
                geocoded, sites = state()
                todo = pending(munis, *sites, routes_of(self._route_lines()), geocoded)[1] - geocoded.keys()
            return sorted(todo)

        def geocode(k: str) -> bool:
            ep = k.split("|", 1)[0]
            try:
                rec = {"k": k, "a": trim_geocode(self._get(geocode_url(k)), ep)}
            except urllib.error.HTTPError as exc:
                if exc.code != 500:
                    print(f"      ! {k}: {exc}")
                    return False
                # The geocoder fails on some queries every time (quotes in a street name): no answer, so the
                # destination falls back to the next step.
                rec = {"k": k, "a": trim_geocode("", ep), "err": exc.code}
            except FETCH_ERRORS as exc:
                print(f"      ! {k}: {exc}")
                return False
            self._append(geo_path, rec)
            return True

        # 3: route until every municipality has its answer
        def route_pending() -> list[tuple]:
            geocoded, sites = state()
            todo = pending(munis, *sites, routes_of(self._route_lines()), geocoded)[0]
            return sorted(todo.items(), key=lambda kv: (kv[1], kv[0]))

        def route(item) -> bool:
            p, code = item
            o, d = p[:2], p[2:]
            rel = f"{ROUTES_DIR}/{code[:2]}.jsonl"
            try:
                rec = trim_route(o, d, self._get(route_url(o, d)))
            except FETCH_ERRORS + (KeyError, ValueError) as exc:
                print(f"      ! route {o} → {d}: {exc}")
                return False
            self._append(self.raw_dir / rel, rec)
            return True

        try:
            for _ in range(3):  # destinations, routes, toponym origins, their routes
                answered = self._rounds(geocode_pending, geocode, "geocoder")
                if not answered + self._rounds(route_pending, route, "router"):
                    break
        finally:
            self._record(GEOCODER_FILE, GEOCODER)
            # every routes file, also those a killed fetch wrote and never recorded
            for path in sorted((self.raw_dir / ROUTES_DIR).glob("*.jsonl")):
                self._record(str(path.relative_to(self.raw_dir)), ROUTER)

    def cite(self, files: list[dict]) -> list[dict]:
        """The Almanac's file list: the geocoder cache, and the province route files as one entry (their bytes summed,
        the latest retrieval, a hash of their hashes), since 52 rows of the same URL say nothing more."""
        routes = [f for f in files if f["file"].startswith(f"{ROUTES_DIR}/")]
        if not routes:
            return files
        joined = hashlib.sha256("".join(f["sha256"] for f in routes).encode()).hexdigest()
        entry = {"file": f"{ROUTES_DIR}/*.jsonl ({len(routes)})", "url": ROUTER,
                 "retrieved": max(f["retrieved"] for f in routes), "sha256": joined,
                 "bytes": sum(f["bytes"] for f in routes)}
        return [f for f in files if f not in routes] + [entry]

    def _route_lines(self) -> list[dict]:
        return [r for p in sorted((self.raw_dir / ROUTES_DIR).glob("*.jsonl")) for r in read_jsonl(p)]

    def process(self):
        geo = read_jsonl(self.raw_dir / GEOCODER_FILE)
        lines = self._route_lines()
        if not geo or not lines:
            raise RuntimeError("cartociudad_salud: nothing cached; run fetch cartociudad_salud --country es")
        manifest = core_fetch.read_manifest(self.id)
        files = sorted(manifest)
        first = min(manifest[f].get("first_retrieved", manifest[f]["retrieved"]) for f in files)[:10]
        last = max(manifest[f]["retrieved"] for f in files)[:10]
        when = first if first == last else f"{first} – {last}"
        routes = [[*r["o"], *r["d"], r.get("m"), r.get("s")] for r in lines]
        return {"vintage": f"CartoCiudad (IGN), {when}", "_files": files,
                "geocoded": geocoded_of(geo), "routes": routes}
