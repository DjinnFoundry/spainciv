"""The road network of OpenStreetMap for driving times: Geofabrik's free shapefiles, roads layer, one per region, made
into a graph in lon/lat that knows nothing about hexes (DECISIONS F106, A87; the route lens builds on it, A86).

`fetch`, per region (REGIONS, resumable: a region already kept is skipped):

1. Download `<region>-latest-free.shp.zip`; Geofabrik redirects "latest" to a dated file (`final_url`).
2. Check it against the dated file's `.md5`.
3. Keep only the roads layer (`gis_osm_roads_free_1.*`) as roads/<region>.zip, a deterministic zip
   (core/archive.zip_bytes); the manifest entry is that file's, plus the original's URL, md5, SHA-256 and size
   (`source_*`), so the original can be checked against Geofabrik. The full zip is deleted.

And once, `restringidas.tsv`: an Overpass query for the main roads of Spain with an access tag of a motor vehicle
(ACCESS_KEYS). The free shapefiles have no access tag, so a way the OSRM car profile cannot drive is dropped by its
`osm_id` (`restricted`). Overpass at capacity answers 429 or 5xx: the query is retried OVERPASS_TRIES times with a
growing wait, and fetch fails clearly if it never answers.

`process` reads the cached files only:

* **Ways**: the classes of CLASSES (motorway to unclassified and their links); a restricted way is dropped.
* **Speed** (OSRM car profile v5.27.1, profiles/car.lua and lib/way_handlers.lua): a numeric `maxspeed` × 0.8
  (`speed_reduction`), else the class's speed (SPEEDS). No turn or traffic-signal penalties; one-way streets are
  ignored (a way is driven both ways).
* **Overlap**: the regional extracts share the ways that cross their borders; a way id met again in another region
  adds only the segments (pairs of points) not seen yet.
* **Junctions**: points are equal when equal to 7 decimals, how Geofabrik writes OSM nodes. A point used by more or
  fewer than two segments, or where the class or the ref changes, is a node; every other point is contracted, the
  seconds and metres of the stretches summed.
* **Edges**: node to node, with seconds, metres, class, an index into `refs` (the way's `ref`, "" without one) and the
  points between the ends, thinned to one every LINE_STEP_M (enough to know which hexes the road crosses).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import urllib.error
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

from ...core import dbf, shp
from ...core import fetch as core_fetch
from ...core.archive import zip_bytes
from ...core.geo import flat_km
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_bytes, atomic_write_text
from .osm_bares import OVERPASS

BASE = "https://download.geofabrik.de/"
# (Geofabrik's parent path, region): the 17 communities, Ceuta and Melilla under Spain, the Canaries under Africa.
REGIONS = [("europe/spain", r) for r in (
    "andalucia", "aragon", "asturias", "cantabria", "castilla-la-mancha", "castilla-y-leon", "cataluna", "ceuta",
    "extremadura", "galicia", "islas-baleares", "la-rioja", "madrid", "melilla", "murcia", "navarra", "pais-vasco",
    "valencia")] + [("africa", "canary-islands")]
LAYER = "gis_osm_roads_free_1"
LAYER_FILES = [f"{LAYER}.{ext}" for ext in ("cpg", "dbf", "prj", "shp", "shx")]
ROADS_DIR = "roads"
FULL_DIR = "full"  # a whole download while its roads layer is taken out; deleted after
RESTRICTED_FILE = "restringidas.tsv"
CREDIT = "© OpenStreetMap contributors, ODbL 1.0; extractos de Geofabrik GmbH"

# OSRM car profile v5.27.1 (profiles/car.lua): km/h by highway class; with a numeric maxspeed, maxspeed × 0.8.
SPEEDS = {"motorway": 90, "motorway_link": 45, "trunk": 85, "trunk_link": 40, "primary": 65, "primary_link": 30,
          "secondary": 55, "secondary_link": 25, "tertiary": 40, "tertiary_link": 20, "unclassified": 25}
CLASSES = list(SPEEDS)
MAXSPEED_FACTOR = 0.8
CAR_PROFILE = "https://raw.githubusercontent.com/Project-OSRM/osrm-backend/v5.27.1/profiles/car.lua"

# Access (car.lua): the first of these tags a way has decides. Of OSRM's blacklist, "no", "agricultural", "forestry",
# "emergency" and "psv" make a way undrivable, and "private", "delivery", "customers" and "destination" make it
# usable only at the start or end of a route. A route here never starts on a main road inside a private estate, so
# all but "destination" are dropped; "destination" (a street open to whoever lives or goes there) is kept, since the
# routes start and end in towns where such streets are common.
ACCESS_KEYS = ("motorcar", "motor_vehicle", "vehicle", "access")
BLOCKED = frozenset({"no", "agricultural", "forestry", "emergency", "psv", "private", "delivery", "customers"})
HIGHWAYS = "^(motorway|trunk|primary|secondary|tertiary|unclassified)(_link)?$"
ACCESS_COLUMNS = ",".join(f'"{k}"' for k in ACCESS_KEYS)
RESTRICTED_QUERY = (
    f'[out:csv(::id,{ACCESS_COLUMNS};true;"\\t")][timeout:600];'
    'area["ISO3166-1"="ES"][admin_level=2]->.es;('
    + "".join(f'way["highway"~"{HIGHWAYS}"]["{k}"](area.es);' for k in ACCESS_KEYS)
    + ");out tags;")
OVERPASS_TRIES = 6
OVERPASS_WAIT_S = 30.0  # doubles after each failed try

SCALE = 10_000_000  # points are compared at 7 decimals
KEY = 10_000_000_000  # point_key: x × KEY + y, y < KEY
LINE_STEP_M = 200.0


def region_url(parent: str, region: str) -> str:
    return f"{BASE}{parent}/{region}/{region}-latest-free.shp.zip"


def extract_date(url: str) -> str | None:
    """'…/aragon-261130-free.shp.zip' → '2026-11-30'."""
    stem = url.rsplit("/", 1)[-1].split("-free", 1)[0]
    digits = stem.rsplit("-", 1)[-1]
    if len(digits) != 6 or not digits.isdigit():
        return None
    return f"20{digits[:2]}-{digits[2:4]}-{digits[4:]}"


def md5_of(path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def roads_layer(path) -> bytes:
    """The roads layer of a Geofabrik free shapefile zip, as a deterministic zip of its five files."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if missing := [f for f in LAYER_FILES if f not in names]:
            raise ValueError(f"{path.name}: no {', '.join(missing)} in the zip")
        return zip_bytes({f: z.read(f) for f in LAYER_FILES})


def restricted_ids(text: str) -> set[int]:
    """The osm ids of RESTRICTED_FILE whose deciding access tag (the first of ACCESS_KEYS present) is BLOCKED."""
    rows = list(csv.reader(io.StringIO(text), delimiter="\t"))
    if not rows or rows[0][:1] != ["@id"]:
        raise ValueError(f"{RESTRICTED_FILE}: not the Overpass CSV expected (first line {rows[:1]})")
    out = set()
    for row in rows[1:]:
        if not row or not row[0].isdigit():
            raise ValueError(f"{RESTRICTED_FILE}: a line that is not a way id: {row[:3]}")
        values = [v.strip() for v in row[1:1 + len(ACCESS_KEYS)]]
        decisive = next((v for v in values if v), "")
        if decisive.split(";")[0] in BLOCKED:
            out.add(int(row[0]))
    return out


def speed_of(fclass: str, maxspeed) -> float:
    """km/h: the OSRM car profile's (see SPEEDS)."""
    return maxspeed * MAXSPEED_FACTOR if isinstance(maxspeed, (int, float)) and maxspeed > 0 else SPEEDS[fclass]


def point_key(lon: float, lat: float) -> int:
    """A point as one integer, equal for points equal to 7 decimals (latitudes of Spain are positive)."""
    return round(lon * SCALE) * KEY + round(lat * SCALE)


def lonlat(key: int) -> tuple[float, float]:
    x, y = divmod(key, KEY)
    return x / SCALE, y / SCALE


def read_ways(layers, restricted: set[int]) -> tuple[list[tuple], Counter]:
    """The drivable ways of the roads layers [(name, open(ext) → the layer's .shp or .dbf as a binary file)],
    deduplicated: [((class, km/h, ref, maxspeed), [point keys])] and the stats (ways kept, dropped as restricted, met
    again in another region, segments left out as already seen). Only a way id met in several layers is compared
    segment by segment."""
    regions: dict[int, set[str]] = defaultdict(set)
    for name, open_layer in layers:
        with open_layer("dbf") as f:
            for rec in dbf.records(f, ["osm_id", "fclass"]):
                if rec["fclass"] in SPEEDS:
                    regions[int(rec["osm_id"])].add(name)
    shared = {i: set() for i, r in regions.items() if len(r) > 1}
    del regions
    ways, stats = [], Counter()
    for name, open_layer in layers:
        with open_layer("shp") as shp_file, open_layer("dbf") as dbf_file:
            ways.extend(_ways_of(shp_file, dbf_file, restricted, shared, stats))
    return ways, stats


def _ways_of(shp_file, dbf_file, restricted: set[int], shared: dict, stats: Counter):
    """The kept ways of one layer, for read_ways: `shared` holds the segments seen of each way id in several layers."""
    rows = dbf.records(dbf_file, ["osm_id", "fclass", "maxspeed", "ref"])
    for geom, rec in zip(shp.polylines(shp_file), rows):
        cls = rec["fclass"]
        if cls not in SPEEDS or not geom:
            continue
        osm_id = int(rec["osm_id"])
        if osm_id in restricted:
            stats["restricted"] += 1
            continue
        attrs = (cls, speed_of(cls, rec["maxspeed"]), rec["ref"] or "", rec["maxspeed"] or 0)
        parts = []
        for part in geom:
            keys = [point_key(x, y) for x, y in part]
            parts.append([k for n, k in enumerate(keys) if n == 0 or k != keys[n - 1]])
        if osm_id in shared:
            seen, pieces = shared[osm_id], []
            if seen:
                stats["repeated_ways"] += 1
            for p in parts:
                run = []
                for a, b in zip(p, p[1:]):
                    if (min(a, b), max(a, b)) in seen:
                        stats["repeated_segments"] += 1
                        if len(run) > 1:
                            pieces.append(run)
                        run = []
                        continue
                    seen.add((min(a, b), max(a, b)))
                    run = run or [a]
                    run.append(b)
                if len(run) > 1:
                    pieces.append(run)
            parts = pieces
        stats["ways"] += 1
        yield from ((attrs, p) for p in parts if len(p) > 1)


def _metres(a: int, b: int) -> float:
    return 1000 * flat_km(lonlat(a), lonlat(b))


def build_graph(ways: list[tuple]) -> dict:
    """The contracted graph of the ways (see the module's docstring): {nodes: [[lon, lat]], a, b, s, m, cls, ref, line,
    refs, km: {class: km}, km_maxspeed}. Edges join node indices; `line` holds each edge's points between its ends
    (lon, lat flattened), in the direction a → b. Closed loops with no other road, and edges back to their own start,
    are left out: no route goes through them."""
    uses: Counter = Counter()
    ends: dict[int, set] = defaultdict(set)
    for (cls, _, ref, _), pts in ways:
        for p in pts[1:-1]:
            uses[p] += 2
        for p in (pts[0], pts[-1]):
            uses[p] += 1
            ends[p].add((cls, ref))
    node_at = {p for p, n in uses.items() if n != 2}
    node_at.update(p for p, kinds in ends.items() if len(kinds) > 1)
    del uses, ends
    # stretches between consecutive vertices (a node, or a way's end): [from, to, seconds, metres, class, ref, inner]
    pieces: list[list] = []
    by_point: dict[int, list[int]] = defaultdict(list)
    km, km_max = Counter(), 0.0
    for (cls, kmh, ref, maxspeed), pts in ways:
        start, s, m, inner, last = pts[0], 0.0, 0.0, [], len(pts) - 1
        for n in range(1, len(pts)):
            a, b = pts[n - 1], pts[n]
            d = _metres(a, b)
            s += d / (kmh / 3.6)
            m += d
            km[cls] += d / 1000
            if maxspeed:
                km_max += d / 1000
            if b in node_at or n == last:
                by_point[start].append(len(pieces))
                by_point[b].append(len(pieces))
                pieces.append([start, b, s, m, cls, ref, inner])
                start, s, m, inner = b, 0.0, 0.0, []
            else:
                inner.append(b)
    used = [False] * len(pieces)

    def is_node(p):
        return p in node_at or len(by_point[p]) != 2

    out = {"a": [], "b": [], "s": [], "m": [], "cls": [], "ref": [], "line": []}
    node_index: dict[int, int] = {}
    refs: dict[str, int] = {"": 0}

    def walk(start, k):
        """From `start` along piece k and on through the plain points, to the next node."""
        pts, s, m, here, cls, ref = [], 0.0, 0.0, start, pieces[k][4], pieces[k][5]
        while True:
            used[k] = True
            a, b, ps, pm, _, _, inner = pieces[k]
            forward = a == here
            pts.extend(inner if forward else inner[::-1])
            s, m = s + ps, m + pm
            here = b if forward else a
            nxt = [j for j in by_point[here] if not used[j]]
            if is_node(here) or here == start or not nxt:
                break
            pts.append(here)
            k = nxt[0]
        if here == start:
            return
        for p in (start, here):
            node_index.setdefault(p, len(node_index))
        out["a"].append(node_index[start])
        out["b"].append(node_index[here])
        out["s"].append(round(s, 1))
        out["m"].append(round(m))
        out["cls"].append(CLASSES.index(cls))
        out["ref"].append(refs.setdefault(ref, len(refs)))
        out["line"].append(_thin(start, pts))

    for p in sorted(by_point, key=lambda p: (not is_node(p), p)):
        for k in by_point[p]:
            if not used[k]:
                walk(p, k)
    nodes = [list(lonlat(p)) for p in sorted(node_index, key=node_index.get)]
    total = sum(km.values())
    return {"nodes": nodes, **out, "refs": sorted(refs, key=refs.get),
            "km": {c: round(km[c], 1) for c in CLASSES}, "km_maxspeed": round(km_max / total, 4) if total else 0.0}


def _thin(start: int, pts: list[int]) -> list[float]:
    """The inner points of an edge, one every LINE_STEP_M or so, as flat lon, lat at 5 decimals (about a metre)."""
    out, last, run = [], start, 0.0
    for p in pts:
        run += _metres(last, p)
        last = p
        if run >= LINE_STEP_M:
            out += [round(v, 5) for v in lonlat(p)]
            run = 0.0
    return out


class OsmCarreteras(Source):
    info = SourceInfo(
        id="osm_carreteras",
        title="OpenStreetMap roads of Spain (Geofabrik free shapefiles, roads layer)",
        publisher="OpenStreetMap contributors; extracts by Geofabrik GmbH",
        homepage="https://download.geofabrik.de/europe/spain.html",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description="The roads layer of Geofabrik's free shapefiles for the 17 communities, Ceuta, Melilla and the "
        "Canaries: motorways to unclassified roads and their links, with OSM's maxspeed and ref. Each extract reaches "
        "a little past its border, so roads of Portugal, France and Andorra near Spain come too. The main roads a car "
        "may not use are dropped by their OSM id, from one Overpass query (OpenStreetMap, ODbL).",
        used_for=["The route lens «En coche desde» and the panel «De A a B»",
                  "How far to the beach? lens: the driving time to the coast",
                  "Train or car? lens: the driving time"],
    )

    def fetch(self, force=False):
        self._restricted(force)
        for parent, region in REGIONS:
            self._region(parent, region, force)

    def _region(self, parent: str, region: str, force: bool) -> None:
        rel = f"{ROADS_DIR}/{region}.zip"
        if (self.raw_dir / rel).exists() and not force:
            return
        if self.offline:
            raise core_fetch.OfflineError(f"--offline: {self.id}/{rel} is not cached")
        url = region_url(parent, region)
        full_rel = f"{FULL_DIR}/{region}-free.shp.zip"
        full = self.download(url, full_rel, force=True, expect_binary=True)
        entry = core_fetch.read_manifest(self.id)[full_rel]
        dated = entry.get("final_url", url)
        md5_rel = f"{FULL_DIR}/{region}.md5"
        want = self.download(dated + ".md5", md5_rel, force=True).read_text().split()[0]
        got = md5_of(full)
        if got != want:
            self.discard(full_rel)
            self.discard(md5_rel)
            raise RuntimeError(f"{self.id}: {dated} has md5 {got}, Geofabrik's .md5 says {want}; fetch again")
        body = roads_layer(full)
        atomic_write_bytes(self.raw_dir / rel, body)
        manifest = core_fetch.read_manifest(self.id)
        manifest.pop(full_rel, None)
        manifest.pop(md5_rel, None)
        manifest[rel] = {
            "url": url, "final_url": dated, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
            "retrieved": entry["retrieved"], **({"last_modified": entry["last_modified"]} if "last_modified" in entry else {}),
            "source_md5": got, "source_sha256": entry["sha256"], "source_bytes": entry["bytes"],
            "partial": f"roads layer only ({LAYER}.*) of the file at final_url",
        }
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))
        (self.raw_dir / full_rel).unlink(missing_ok=True)
        (self.raw_dir / md5_rel).unlink(missing_ok=True)
        print(f"      kept {len(body) / 1e6:.0f} MB of {entry['bytes'] / 1e6:.0f} MB")

    def _restricted(self, force: bool) -> None:
        url = OVERPASS + urllib.parse.quote(RESTRICTED_QUERY)
        wait = OVERPASS_WAIT_S
        for n in range(1, OVERPASS_TRIES + 1):
            try:
                path = self.download(url, RESTRICTED_FILE, force=force)
                restricted_ids(path.read_text(encoding="utf-8"))  # the answer is a list of ways, not an error page
                return
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as exc:
                self.discard(RESTRICTED_FILE)
                if n == OVERPASS_TRIES or self.offline:
                    raise RuntimeError(f"{self.id}: Overpass did not answer the restricted-access query after {n} "
                                       f"tries ({exc}); try later") from exc
                print(f"      Overpass: {exc}; again in {wait:g} s")
                time.sleep(wait)
                wait *= 2
                force = True

    def process(self):
        manifest = core_fetch.read_manifest(self.id)
        files = [f"{ROADS_DIR}/{r}.zip" for _, r in REGIONS]
        if missing := [f for f in files + [RESTRICTED_FILE] if f not in manifest or not (self.raw_dir / f).exists()]:
            raise RuntimeError(f"{self.id}: {', '.join(missing)} not cached; run fetch {self.id} --country es")
        restricted = restricted_ids((self.raw_dir / RESTRICTED_FILE).read_text(encoding="utf-8"))
        zips = [zipfile.ZipFile(self.raw_dir / f) for f in files]
        try:
            ways, stats = read_ways([(f, lambda ext, z=z: z.open(f"{LAYER}.{ext}")) for f, z in zip(files, zips)],
                                    restricted)
        finally:
            for z in zips:
                z.close()
        graph = build_graph(ways)
        dates = {r: extract_date(manifest[f"{ROADS_DIR}/{r}.zip"]["final_url"]) for _, r in REGIONS}
        newest = max(d for d in dates.values() if d)
        print(f"    {stats['ways']} ways ({stats['restricted']} dropped as restricted, {stats['repeated_ways']} met "
              f"again across regions); {len(graph['nodes'])} nodes, {len(graph['a'])} edges, "
              f"{sum(graph['km'].values()):.0f} km, {100 * graph['km_maxspeed']:.0f} % of them with a maxspeed")
        for c in CLASSES:
            print(f"      {c:15s} {graph['km'][c]:9.0f} km")
        return {"vintage": f"OpenStreetMap (Geofabrik), {newest}", "_files": files + [RESTRICTED_FILE],
                "extracts": dates, "speeds": SPEEDS, "maxspeed_factor": MAXSPEED_FACTOR, "classes": CLASSES,
                "restricted": {"listed": len(restricted), "dropped": stats["restricted"]},
                "ways": stats["ways"], "repeated": {"ways": stats["repeated_ways"], "segments": stats["repeated_segments"]},
                **graph}

