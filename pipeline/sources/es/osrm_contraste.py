"""A fixed sample of the CartoCiudad car routes, routed again with OSRM over OpenStreetMap, to say how CartoCiudad's
times compare (DECISIONS F69). Nothing is corrected with it: the Hospital and Urgent care notes give the median ratio
of the sample and how many of its routes CartoCiudad makes more than LONG times OSRM's.

`fetch` reads the cartociudad_salud interim (A52). The sample is chosen once: PER_BAND found routes in each band of
CartoCiudad length (BANDS_KM), the ones whose pair has the smallest SHA-1, plus every found route from the origins in
EXAMPLES (Carmona, the case a reviewer checked by hand), which are marked `example` and left out of the ratios. Each
answer is kept, with CartoCiudad's metres and seconds next to it, as one line of osrm.jsonl; a later fetch only adds
pairs, so the sample stays fixed while the cache lives.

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


def band(metres: float) -> int:
    km = metres / 1000
    return next(i for i, (lo, hi) in enumerate(BANDS_KM) if km >= lo and (hi is None or km < hi))


def sample(rows: list[list], centres: dict[str, tuple]) -> list[tuple[list, bool]]:
    """The pairs to compare, as ([o lon, o lat, d lon, d lat, metres, seconds] row of the cartociudad_salud interim,
    is an example): PER_BAND found routes per band, smallest SHA-1 of the pair first, and every found route from
    EXAMPLES."""
    found = [r for r in rows if r[4] is not None and hp.route_value(hp.pair(r[:2], r[2:4]), r[4], r[5])]
    digest = {id(r): hashlib.sha1(json.dumps(hp.pair(r[:2], r[2:4])).encode()).hexdigest() for r in found}
    starts = {(round(c[0], 5), round(c[1], 5)) for code, c in centres.items() if code in EXAMPLES}
    examples = [r for r in found if (r[0], r[1]) in starts]
    pool = [r for r in found if (r[0], r[1]) not in starts]
    out = []
    for b in range(len(BANDS_KM)):
        out += sorted((r for r in pool if band(r[4]) == b), key=lambda r: digest[id(r)])[:PER_BAND]
    return [(r, False) for r in out] + [(r, True) for r in examples]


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
        title="OSRM car routes over OpenStreetMap for a sample of the CartoCiudad routes",
        publisher="FOSSGIS e.V. (routing.openstreetmap.de, OSRM), OpenStreetMap contributors",
        homepage="https://routing.openstreetmap.de/about.html",
        license="Routes from OSRM over OpenStreetMap data, ODbL 1.0 (© OpenStreetMap contributors)",
        description="The same origin and destination as a fixed sample of the CartoCiudad car routes (ten per band of "
        "length, and every route from Carmona), routed by the OSRM car profile over OpenStreetMap: metres and "
        "seconds, without traffic. Used only to say how CartoCiudad's times compare; no time on the map comes from it.",
        used_for=["Hospital and Urgent care lenses: how CartoCiudad's times compare with an OSM router"],
    )

    def _get(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": core_fetch.USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch(self, force=False):
        try:
            rows = load_interim("cartociudad_salud")["routes"]
            centres = {m["geoid"]: tuple(m["centre"]) for m in load_interim("siane")["municipalities"]}
        except FileNotFoundError as exc:
            raise RuntimeError(f"osrm_contraste needs the cartociudad_salud and siane interims ({exc})") from exc
        path = self.raw_dir / FILE
        if force:
            self.discard(FILE)
        have = lookup(read_jsonl(path))
        todo = [(r, ex) for r, ex in sample(rows, centres) if hp.pair(r[:2], r[2:4]) not in have]
        if not have and not todo:
            raise RuntimeError("osrm_contraste: no CartoCiudad route to compare")
        if self.offline:
            if todo:
                print(f"    --offline: {len(todo)} OSRM routes not cached")
            return
        print(f"    OSRM: {len(todo)} routes")
        path.parent.mkdir(parents=True, exist_ok=True)
        for r, example in todo:
            url = f"{ROUTER}{r[0]},{r[1]};{r[2]},{r[3]}?overview=false"
            try:
                data = self._get(url)
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                print(f"      ! {url}: {exc}")
                continue
            route = (data.get("routes") or [None])[0] if data.get("code") == "Ok" else None
            rec = {"o": r[:2], "d": r[2:4], "cc": r[4:6], **({"example": True} if example else {})}
            if route:
                rec.update(m=round(route["distance"]), s=round(route["duration"]))
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
            time.sleep(PAUSE_S)
        body = path.read_bytes()
        manifest = core_fetch.read_manifest(self.id)
        manifest[FILE] = {"url": ROUTER, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                          "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "partial": "one JSON line per route, CartoCiudad's metres and seconds beside OSRM's"}
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def process(self):
        lines = read_jsonl(self.raw_dir / FILE)
        if not lines:
            raise RuntimeError("osrm_contraste: nothing cached; run fetch osrm_contraste --country es")
        when = core_fetch.read_manifest(self.id)[FILE]["retrieved"][:10]
        return {"vintage": f"OSRM (FOSSGIS), {when}", "_files": [FILE], "routes": lines}
