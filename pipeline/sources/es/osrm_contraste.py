"""A fixed sample of the CartoCiudad car routes, routed again with OSRM over OpenStreetMap, to say how CartoCiudad's
times compare (DECISIONS F69). Nothing is corrected with it: the Hospital and Urgent care notes give the median ratio
of the sample and how many of its routes CartoCiudad makes more than LONG times OSRM's.

`fetch` reads the cartociudad_salud interim (A73). The sample is chosen once: PER_BAND found routes in each band of
CartoCiudad length (BANDS_KM), the ones whose pair has the smallest SHA-1, plus every found route from the origins in
EXAMPLES (Carmona, the case a reviewer checked by hand), which are marked `example` and left out of the ratios. Each
answer is kept, with CartoCiudad's metres and seconds next to it, as one line of osrm.jsonl; a later fetch only adds
pairs, so the sample stays fixed while the cache lives.

A second fixed sample, osrm_rutas.jsonl (F107), times long trips for the route lens (build/spain_rutas.py): the
capitals of the most populous municipality of each peninsular province (SIANE, Padrón), LONG_PER_BAND pairs per band
of straight-line distance (LONG_BANDS_KM), smallest SHA-1 of the pair first, plus the pairs of LONG_EXAMPLES (the
example DECISIONS E255 quotes), marked `example` and left out of the ratios. Nothing of CartoCiudad goes into it.

The router is the FOSSGIS OSRM server (routing.openstreetmap.de, car profile, OSRM 5.27). Its usage policy allows one
request a second, with a real User-Agent, crediting OpenStreetMap (ODbL) and OSRM; fetch waits PAUSE_S between
requests and the sample is small.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from typing import NamedTuple
import urllib.error
import urllib.request
from datetime import datetime, timezone

from ...core import fetch as core_fetch
from ...core.source import Source, SourceInfo
from ...core.geo import flat_km
from ...core.store import atomic_write_text, load_interim
from . import health_places as hp
from .cartociudad import read_jsonl

ROUTER = "https://routing.openstreetmap.de/routed-car/route/v1/driving/"
FILE = "osrm.jsonl"
BANDS_KM = [(0, 5), (5, 15), (15, 30), (30, 60), (60, None)]
PER_BAND = 10
LONG = 1.5  # a CartoCiudad time more than this many times OSRM's is counted apart
EXAMPLES = {"41024": "Carmona"}
PAUSE_S = 1.1
LONG_FILE = "osrm_rutas.jsonl"
LONG_BANDS_KM = [(50, 150), (150, 300), (300, 500), (500, None)]
LONG_PER_BAND = 10
LONG_EXAMPLES = {("28079", "46250"): "Madrid–València"}  # municipality capitals (SIANE), quoted in DECISIONS E255
ISLANDS = {"07", "35", "38", "51", "52"}  # Balearics, Las Palmas, Santa Cruz de Tenerife, Ceuta, Melilla


def digest(o, d) -> str:
    return hashlib.sha1(json.dumps(hp.pair(o, d)).encode()).hexdigest()


def band(metres: float) -> int:
    km = metres / 1000
    return next(i for i, (lo, hi) in enumerate(BANDS_KM) if km >= lo and (hi is None or km < hi))


def sample(rows: list[list], centres: dict[str, tuple]) -> list[tuple[list, bool]]:
    """The pairs to compare, as ([o lon, o lat, d lon, d lat, metres, seconds] row of the cartociudad_salud interim,
    is an example): PER_BAND found routes per band, smallest SHA-1 of the pair first, and every found route from
    EXAMPLES."""
    found = [r for r in rows if r[4] is not None and hp.route_value(hp.pair(r[:2], r[2:4]), r[4], r[5])]
    digests = {id(r): digest(r[:2], r[2:4]) for r in found}
    starts = {(round(c[0], 5), round(c[1], 5)) for code, c in centres.items() if code in EXAMPLES}
    examples = [r for r in found if (r[0], r[1]) in starts]
    pool = [r for r in found if (r[0], r[1]) not in starts]
    out = []
    for b in range(len(BANDS_KM)):
        out += sorted((r for r in pool if band(r[4]) == b), key=lambda r: digests[id(r)])[:PER_BAND]
    return [(r, False) for r in out] + [(r, True) for r in examples]


def long_sample(munis: list[dict], pop: dict[str, int]) -> list[tuple[tuple, tuple]]:
    """The long trips (F107): (origin, destination) lon/lat pairs between the capitals of the most populous
    municipality of each peninsular province, LONG_PER_BAND per band of LONG_BANDS_KM, smallest SHA-1 first; the
    province of lower code is the origin."""
    top: dict[str, dict] = {}
    for m in munis:
        prov = m["geoid"][:2]
        if prov in ISLANDS:
            continue
        if prov not in top or (pop.get(m["geoid"], 0), top[prov]["geoid"]) > (pop.get(top[prov]["geoid"], 0), m["geoid"]):
            top[prov] = m
    caps = [tuple(top[p]["centre"]) for p in sorted(top)]
    pairs = [(a, b) for i, a in enumerate(caps) for b in caps[i + 1:]]
    out = []
    for lo, hi in LONG_BANDS_KM:
        inside = [(a, b) for a, b in pairs if flat_km(a, b) >= lo and (hi is None or flat_km(a, b) < hi)]
        out += sorted(inside, key=lambda p: digest(*p))[:LONG_PER_BAND]
    return out


def long_pairs(munis: list[dict], pop: dict[str, int]) -> list[tuple[tuple, tuple, dict]]:
    """(origin, destination, extra fields) of osrm_rutas.jsonl: the long_sample, then LONG_EXAMPLES as `example`."""
    centres = {m["geoid"]: tuple(m["centre"]) for m in munis}
    return [(o, d, {}) for o, d in long_sample(munis, pop)] + [
        (centres[a], centres[b], {"example": True}) for a, b in LONG_EXAMPLES if a in centres and b in centres]


class Ratio(NamedTuple):
    median: float | None  # CartoCiudad seconds ÷ OSRM seconds, median of the sample
    routes: int  # sample routes OSRM found
    long: int  # of them, those where CartoCiudad's time is more than LONG times OSRM's


def ratio(lines: list[dict]) -> Ratio:
    """The sample's ratios, the examples left out."""
    r = [x["cc"][1] / x["s"] for x in lines if x.get("s") and not x.get("example")]
    return Ratio(round(statistics.median(r), 2) if r else None, len(r), sum(1 for v in r if v > LONG))


def lookup(lines: list[dict]) -> dict[tuple, dict]:
    return {hp.pair(x["o"], x["d"]): x for x in lines}


class OsrmContraste(Source):
    info = SourceInfo(
        id="osrm_contraste",
        title="OSRM car routes over OpenStreetMap for a sample of the CartoCiudad routes and for long trips",
        publisher="FOSSGIS e.V. (routing.openstreetmap.de, OSRM), OpenStreetMap contributors",
        homepage="https://routing.openstreetmap.de/about.html",
        license="Routes from OSRM over OpenStreetMap data, ODbL 1.0 (© OpenStreetMap contributors)",
        description="The same origin and destination as a fixed sample of the CartoCiudad car routes (ten per band of "
        "length, and every route from Carmona), routed by the OSRM car profile over OpenStreetMap: metres and "
        "seconds, without traffic; and 40 long trips between the largest towns of the peninsular provinces, ten per "
        "band of straight-line distance. Used only to say how other times compare; no time on the map comes from it.",
        used_for=["Hospital and Urgent care lenses: how CartoCiudad's times compare with an OSM router",
                  "Route lens: how the map's driving times compare with OSRM's"],
    )

    def _get(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": core_fetch.USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch(self, force=False):
        try:
            rows = load_interim("cartociudad_salud")["routes"]
            siane = load_interim("siane")["municipalities"]
            padron = load_interim("ine_padron")
        except FileNotFoundError as exc:
            raise RuntimeError(f"osrm_contraste needs the cartociudad_salud, siane and ine_padron interims ({exc})") from exc
        centres = {m["geoid"]: tuple(m["centre"]) for m in siane}
        year = str(padron["year"])
        pop = {g: (m.get("pop", {}).get(year) or 0) for g, m in padron["municipalities"].items()}
        for f in (FILE, LONG_FILE) if force else ():
            self.discard(f)
        have = lookup(read_jsonl(self.raw_dir / FILE))
        todo = [(r[:2], r[2:4], {"cc": r[4:6], **({"example": True} if ex else {})})
                for r, ex in sample(rows, centres) if hp.pair(r[:2], r[2:4]) not in have]
        if not have and not todo:
            raise RuntimeError("osrm_contraste: no CartoCiudad route to compare")
        have_long = lookup(read_jsonl(self.raw_dir / LONG_FILE))
        todo_long = [(list(o), list(d), x) for o, d, x in long_pairs(siane, pop) if hp.pair(o, d) not in have_long]
        if self.offline:
            if todo or todo_long:
                print(f"    --offline: {len(todo) + len(todo_long)} OSRM routes not cached")
            return
        self._ask(FILE, todo, "one JSON line per route, CartoCiudad's metres and seconds beside OSRM's")
        self._ask(LONG_FILE, todo_long, "one JSON line per route between the capitals of two provinces (F107)")

    def _ask(self, file: str, todo: list[tuple], what: str) -> None:
        """Route each (origin, destination, extra fields) with OSRM, one JSON line each in `file`, PAUSE_S apart."""
        if not todo:
            return
        print(f"    OSRM: {len(todo)} routes for {file}")
        path = self.raw_dir / file
        path.parent.mkdir(parents=True, exist_ok=True)
        for o, d, extra in todo:
            url = f"{ROUTER}{o[0]},{o[1]};{d[0]},{d[1]}?overview=false"
            try:
                data = self._get(url)
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                print(f"      ! {url}: {exc}")
                continue
            route = (data.get("routes") or [None])[0] if data.get("code") == "Ok" else None
            rec = {"o": list(o), "d": list(d), **extra}
            if route:
                rec.update(m=round(route["distance"]), s=round(route["duration"]))
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
            time.sleep(PAUSE_S)
        body = path.read_bytes()
        manifest = core_fetch.read_manifest(self.id)
        manifest[file] = {"url": ROUTER, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                          "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"), "partial": what}
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def process(self):
        lines = read_jsonl(self.raw_dir / FILE)
        if not lines:
            raise RuntimeError("osrm_contraste: nothing cached; run fetch osrm_contraste --country es")
        long = read_jsonl(self.raw_dir / LONG_FILE)
        files = [FILE] + ([LONG_FILE] if long else [])
        manifest = core_fetch.read_manifest(self.id)
        first, last = (f(manifest[x]["retrieved"][:10] for x in files) for f in (min, max))
        when = first if first == last else f"{first} – {last}"
        return {"vintage": f"OSRM (FOSSGIS), {when}", "_files": files, "routes": lines, "long": long}
