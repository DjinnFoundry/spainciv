"""INSPIRE Buildings (theme BU) in GML: the one parser of the five building sources of «Cómo creció tu pueblo»
(DECISIONS A376, E710, E711, F292).

The Dirección General del Catastro (common regime) and the four foral cadastres (Navarra, Bizkaia, Álava, Gipuzkoa)
publish their buildings as INSPIRE GML, each in its own dialect: bu-ext2d 2.0 (Catastro), bu-core2d, bu-base and
bu-ext2d 4.0 (the foral ones), in projected UTM (easting northing), EPSG:3042 (northing easting) or EPSG:4258
(latitude longitude). This module reads one zip member as a stream of bytes (nothing is unzipped to disk), cuts it at each
`</…:Building>` and takes from every building:

* its **footprint**: m² of ground under it, the shoelace area of each patch's exterior rings minus its interior ones,
  in metres (UTM grid metres, or the latitude-longitude degrees scaled at the building's latitude, `geo.lonlat_scale`);
* its **year**: the date tag the source publishes (`beginning`, the oldest construction unit still standing, for the
  Catastro and Navarra; `end` for Bizkaia; `anyPoint` for Álava), read inside `dateOfConstruction` only
  (Bizkaia repeats the same tags under dateOfDemolition and dateOfRenovation). No year (the Catastro writes
  `--01-01T00:00:00`) is 0; a year after the extraction or before 1000 is `bad_year`; a year before FROM counts as FROM;
* its **use**: the residential share, by the `percentage` of each use when every use gives one, else split evenly;
* its **dwellings** (they feed only `check`, against the census) and its **position**: the centre of the bounding box of
  its exterior rings, in longitude and latitude;
* a building whose conditionOfConstruction is `ruin` no longer stands: counted in `left_out.ruin`, not drawn;
* what is not a building is counted in `left_out.not_a_building`, not drawn (E710): a Catastro special property
  (BICE) that is a dam or reservoir, a wind farm or a solar plant (NOT_BUILDING_BICE, by the reference's first two
  characters, Circular 07.04/08P of the DG del Catastro); a feature whose polygons cover more than AREA_FACTOR times
  its officialArea (the gross floor area the Catastro gives: 0 for a reservoir, a few hundred m² for a whole rustic
  parcel drawn around a shed); and a feature over MAX_BUILDING_M2, where the sources file airfields, campuses, golf
  courses, port esplanades and parcel outlines as one building (and a few huge factories go with them).

Buildings are summed on a lattice of LATTICE degrees (about 200 m), keyed by `lattice_key`, so the sources never touch
the hex grid (build/spain_edificado.py takes the lattice to hexes). `BuildingsSource` is the shared Source the four
modules subclass: feed reading, the polite resumable download, the zip check and the parallel processing.
"""

from __future__ import annotations

import hashlib
import math
import multiprocessing
import os
import re
import shutil
import urllib.parse
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ...core.fetch import download_many, last_modified_day, read_manifest
from ...core.geo import lonlat_scale
from ...core.source import Source
from ...core.utm import utm_to_lonlat
from .ine_eet import MONTHS

FROM = 1900  # earlier years count as this one (the slider's «1900 o antes»)
LATTICE = 0.002  # degrees: the summing lattice (about 220 m east-west and 170 m north-south in Spain)
MIN_FREE_GB = 15  # a fetch refuses to start with less free disk than this
DELAY = 1.0  # seconds between two downloads of one server (the Catastro licence lets it cut off heavy downloaders)
CENSUS_SPLIT = 1981  # the check compares the dwellings in buildings from before this year with the Censo 2021
CHUNK = 1 << 24  # bytes read from a zip member at a time
MAX_BUILDING_M2 = 100_000  # a feature over 10 ha is not counted as one building (a convention, E710)
AREA_FACTOR = 2  # a polygon over twice the building's gross floor area is not its footprint (a convention, E710)
# Catastro special properties that are not buildings: wind farms, solar plants and group-B dams («1P», «1S», «2P»;
# Circular 07.04/08P, instrucción sexta). Thermal, nuclear and hydro plants, motorways, airports and ports keep their
# buildings, whose oversized polygons the two rules above catch.
NOT_BUILDING_BICE = ("1P", "1S", "2P")


@dataclass(frozen=True)
class Dialect:
    """How one file writes its buildings: the date tag, and the CRS as (UTM zone, or 0 for latitude-longitude degrees)
    and whether each posList pair is written (northing or latitude, easting or longitude)."""
    date: str
    zone: int
    swap: bool


# EPSG code → (UTM zone or 0 for degrees, pairs written y first)
CRS = {25829: (29, False), 25830: (30, False), 25831: (31, False), 32628: (28, False), 3042: (30, True),
       4258: (0, True)}


def dialect(date: str, epsg: int) -> Dialect:
    zone, swap = CRS[epsg]
    return Dialect(date, zone, swap)


_END = re.compile(rb"</[\w-]+:Building>")
_RUIN = re.compile(rb"conditionOfConstruction[^<]*?\bruin\b")
_RING = re.compile(rb"<gml:(exterior|interior)>.*?<gml:posList[^>]*>([^<]*)<", re.S)
_USE_BLOCK = re.compile(rb"<[\w-]+:CurrentUse>(.*?)</[\w-]+:CurrentUse>", re.S)
_USE_VALUE = re.compile(rb'CurrentUseValue/(\w+)|title="([^"]*)"')
_PERCENT = re.compile(rb"percentage>\s*([\d.]+)\s*<")
_PLAIN_USE = re.compile(rb"currentUse>([^<]+)<")  # the Catastro writes the value as text: 1_residential
_DWELLINGS = re.compile(rb"numberOfDwellings[^>]*>\s*(\d+)\s*<")
_BICE = re.compile(rb'gml:id="ES\.SDGC\.BU\.(' + b"|".join(c.encode() for c in NOT_BUILDING_BICE) + rb')\d{5}[EAPM]\d\d')
_OFFICIAL_AREA = re.compile(rb"<[\w-]+:officialArea>.*?<[\w-]+:value[^>]*>\s*([\d.]+)\s*<", re.S)
_DATE_TAGS = {tag: re.compile(rb":" + tag.encode() + rb">\s*(\d+)-") for tag in ("beginning", "end", "anyPoint")}


def features(stream, chunk: int = CHUNK):
    """The text of each building of a GML byte stream (from the end of the previous one to its `</…:Building>`)."""
    buf = b""
    while data := stream.read(chunk):
        buf += data
        last = 0
        for m in _END.finditer(buf):
            yield buf[last:m.end()]
            last = m.end()
        buf = buf[last:]


def shoelace(xs: list[float], ys: list[float]) -> float:
    """The area of a ring, in the units² of its coordinates (taken from its first point, to keep the precision of
    six- and seven-digit metres)."""
    x0, y0 = xs[0], ys[0]
    s = 0.0
    px, py = 0.0, 0.0
    for x, y in zip(xs[1:], ys[1:]):
        x, y = x - x0, y - y0
        s += px * y - x * py
        px, py = x, y
    return abs(s) / 2


def footprint(rings: list[tuple[bool, list[float]]], d: Dialect) -> tuple[float, float, float]:
    """(m², lon, lat) of a building's rings, each (is exterior, flat posList numbers): the exterior areas minus the
    interior ones, at the centre of the exteriors' bounding box."""
    lo_x = lo_y = math.inf
    hi_x = hi_y = -math.inf
    areas = []
    for exterior, nums in rings:
        xs, ys = (nums[1::2], nums[0::2]) if d.swap else (nums[0::2], nums[1::2])
        if len(xs) < 3 or len(xs) != len(ys):
            continue
        areas.append(shoelace(xs, ys) * (1 if exterior else -1))
        if exterior:
            lo_x, hi_x, lo_y, hi_y = min(lo_x, *xs), max(hi_x, *xs), min(lo_y, *ys), max(hi_y, *ys)
    if lo_x == math.inf:
        return 0.0, 0.0, 0.0
    cx, cy = (lo_x + hi_x) / 2, (lo_y + hi_y) / 2
    if d.zone:
        lon, lat = utm_to_lonlat(cx, cy, d.zone)
        scale = 1.0
    else:
        lon, lat = cx, cy
        kx, ky = lonlat_scale(lat)
        scale = kx * ky * 1e6
    return max(sum(areas), 0.0) * scale, lon, lat


def not_a_building(feat: bytes, m2: float) -> bool:
    """A feature that is no building: a dam, wind farm or solar plant of the Catastro (NOT_BUILDING_BICE), one over
    MAX_BUILDING_M2, or one whose polygons cover more than AREA_FACTOR times the officialArea it states (0 included;
    the foral sources state none)."""
    if m2 > MAX_BUILDING_M2 or _BICE.search(feat):
        return True
    m = _OFFICIAL_AREA.search(feat)
    return bool(m) and m2 > AREA_FACTOR * float(m.group(1))


def residential(value: bytes) -> bool:
    """A use is residential: the Catastro's 1_residential, INSPIRE's residential and its dwelling kinds
    (collectiveResidence, …)."""
    v = value.lower()
    return b"residen" in v or b"dwelling" in v


def residential_share(feat: bytes) -> float:
    """The share of a building that is residential: by each use's percentage when all of them give one, else split
    evenly between the uses it names (none named: 0)."""
    uses = []
    blocks = _USE_BLOCK.findall(feat)
    if blocks:
        for b in blocks:
            m = _USE_VALUE.search(b)
            value = (m.group(1) or m.group(2) or b"").strip() if m else b""
            if value:
                p = _PERCENT.search(b)
                uses.append((residential(value), float(p.group(1)) if p else None))
    else:
        uses = [(residential(v.strip()), None) for v in _PLAIN_USE.findall(feat) if v.strip()]
    if not uses:
        return 0.0
    total = sum(p or 0 for _, p in uses)
    if all(p is not None for _, p in uses) and total > 0:
        return sum(p for r, p in uses if r) / total
    return sum(r for r, _ in uses) / len(uses)


def year_of(feat: bytes, tag: str, max_year: int) -> int:
    """The building's year from `tag` inside dateOfConstruction: 0 when it has none, -1 when it is malformed or after
    `max_year`, FROM when it is earlier."""
    i = feat.find(b"dateOfConstruction")
    j = feat.find(b"dateOfConstruction", i + 1) if i >= 0 else -1
    m = _DATE_TAGS[tag].search(feat, i, j) if j > 0 else None
    if not m:
        return 0
    y = int(m.group(1))
    return -1 if y < 1000 or y > max_year else max(y, FROM)


def lattice_key(lon: float, lat: float) -> str:
    """The lattice cell of a point: 'i,j' of floor(lon / LATTICE), floor(lat / LATTICE)."""
    return f"{math.floor(lon / LATTICE)},{math.floor(lat / LATTICE)}"


def lattice_centre(key: str) -> tuple[float, float]:
    i, j = map(int, key.split(","))
    return (i + 0.5) * LATTICE, (j + 0.5) * LATTICE


def new_tally() -> dict:
    return {"cells": {}, "left_out": {"no_year": 0, "bad_year": 0, "ruin": 0, "no_geometry": 0, "not_a_building": 0},
            "dwellings": {}, "buildings": 0}


def scan(stream, d: Dialect, province: str, max_year: int, tally: dict | None = None) -> dict:
    """Sum the buildings of a GML stream into `tally` (new_tally()): `cells` {lattice key: {year: [residential m²,
    other m², buildings]}} (year 0: undated), `left_out` counts, `dwellings` {province: [in buildings dated before
    CENSUS_SPLIT, in dated buildings]} and `buildings` (the ones summed)."""
    t = tally if tally is not None else new_tally()
    cells, left, dw = t["cells"], t["left_out"], t["dwellings"].setdefault(province, [0, 0])
    for feat in features(stream):
        if _RUIN.search(feat):
            left["ruin"] += 1
            continue
        rings = [(kind == b"exterior", [float(v) for v in text.split()]) for kind, text in _RING.findall(feat)]
        m2, lon, lat = footprint(rings, d)
        if m2 <= 0:
            left["no_geometry"] += 1
            continue
        if not_a_building(feat, m2):
            left["not_a_building"] += 1
            continue
        year = year_of(feat, d.date, max_year)
        if year < 0:
            left["bad_year"] += 1
            continue
        if year == 0:
            left["no_year"] += 1
        else:
            n = _DWELLINGS.search(feat)
            if n:
                dw[1] += int(n.group(1))
                dw[0] += int(n.group(1)) if year < CENSUS_SPLIT else 0
        share = residential_share(feat)
        row = cells.setdefault(lattice_key(lon, lat), {}).setdefault(year, [0.0, 0.0, 0])
        row[0] += m2 * share
        row[1] += m2 * (1 - share)
        row[2] += 1
        t["buildings"] += 1
    return t


def merge(into: dict, part: dict) -> dict:
    """Add one tally to another."""
    for key, years in part["cells"].items():
        mine = into["cells"].setdefault(key, {})
        for y, (r, o, n) in years.items():
            row = mine.setdefault(y, [0.0, 0.0, 0])
            row[0] += r
            row[1] += o
            row[2] += n
    for k, v in part["left_out"].items():
        into["left_out"][k] = into["left_out"].get(k, 0) + v
    for p, (a, b) in part["dwellings"].items():
        mine = into["dwellings"].setdefault(p, [0, 0])
        mine[0] += a
        mine[1] += b
    into["buildings"] += part["buildings"]
    return into


def packed(tally: dict) -> dict:
    """The tally as the interim keeps it: each lattice cell's years flat and sorted, [year, residential m², other m²,
    buildings, …], the m² rounded."""
    cells = {key: [v for y in sorted(years) for v in (y, round(years[y][0]), round(years[y][1]), years[y][2])]
             for key, years in sorted(tally["cells"].items())}
    return {**tally, "cells": cells}


def scan_zip(job: tuple) -> dict:
    """The tally of the members of a zip that `member` (a regex) matches: job = (zip path, member pattern, Dialect,
    province, max year)."""
    path, member, d, province, max_year = job
    t = new_tally()
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if re.search(member, name):
                with z.open(name) as f:
                    scan(f, d, province, max_year, t)
    return t


def scan_all(jobs: list[tuple], workers: int | None = None) -> dict:
    """The merged tally of many scan_zip jobs, the biggest zips first, in forked worker processes."""
    jobs = sorted(jobs, key=lambda j: -Path(j[0]).stat().st_size)
    total = new_tally()
    workers = workers or os.cpu_count() or 1
    if workers == 1 or len(jobs) == 1:
        for j in jobs:
            merge(total, scan_zip(j))
        return total
    with multiprocessing.get_context("fork").Pool(min(workers, len(jobs))) as pool:
        for k, part in enumerate(pool.imap_unordered(scan_zip, jobs), 1):
            merge(total, part)
            if k % 500 == 0:
                print(f"      {k} of {len(jobs)} files")
    return total


# --- fetching ---------------------------------------------------------------------------------------------------

def quote(url: str) -> str:
    """A feed's link as a request can carry it: spaces and accented letters percent-encoded (the Catastro's folder
    names: «28900-MADRID», «38008-BREÑA ALTA»)."""
    return urllib.parse.quote(url, safe=":/%?=&")


def links(feed: bytes, pattern: str) -> list[str]:
    """The distinct href values of a feed that match `pattern`, in feed order, http links turned into https."""
    seen: dict[str, None] = {}
    for h in re.findall(rb'href="([^"]+)"', feed):
        url = h.decode("utf-8" if feed.lstrip().startswith(b"<?xml version=\"1.0\" encoding=\"UTF-8\"") else "latin-1")
        if re.search(pattern, url):
            seen.setdefault(re.sub(r"^http://", "https://", url), None)
    return list(seen)


def is_zip(path: Path) -> bool:
    with open(path, "rb") as f:
        return f.read(2) == b"PK"


def need_disk(path: Path, gb: float = MIN_FREE_GB) -> None:
    """Refuse to start a big download with less than `gb` free where it goes."""
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free / 1e9
    if free < gb:
        raise RuntimeError(f"{path}: {free:.1f} GB free, the building downloads need at least {gb} GB")


def vintage(day: str) -> str:
    """«datos del 21 de agosto de 2026» of '2026-08-21' (texts_es.vintage gives its English)."""
    y, m, d = map(int, day.split("-"))
    return f"datos del {d} de {MONTHS[m - 1]} de {y}"


class BuildingsSource(Source):
    """A building source: `zips()` gives the zips the feed lists, as (url, path under the raw folder, province, Dialect),
    reading the feeds it downloads (cached; offline, the cached ones); `fetch` downloads them `DELAY` seconds apart
    over one connection, resumably, and checks every one is a zip (a wrong link answers HTTP 200 with an HTML page:
    discarded, and the fetch fails); `process` scans them in parallel and returns {cells, left_out, dwellings,
    buildings, updated, files, vintage}."""

    member = r"\.gml$"  # the zip members that hold buildings
    cafile: Path | None = None

    def zips(self, force: bool = False) -> list[tuple[str, str, str, Dialect]]:
        raise NotImplementedError

    def feed(self, url: str, rel: str, force: bool = False) -> bytes:
        return self.download(url, rel, force=force, cafile=self.cafile).read_bytes()

    def fetch(self, force: bool = False) -> None:
        items = self.zips(force)
        need_disk(self.raw_dir)
        download_many(self.id, [(quote(url), rel) for url, rel, _, _ in items], force=force, delay=DELAY,
                      cafile=self.cafile, timeout=600)
        bad = [rel for _, rel, _, _ in items if not is_zip(self.raw_dir / rel)]
        for rel in bad:
            self.discard(rel)
        if bad:
            raise RuntimeError(f"{self.id}: {len(bad)} downloads were not zips (an HTML page), discarded: {bad[:3]}")

    def updated(self, items: list) -> str:
        """The publication date of the zips: their latest Last-Modified (YYYY-MM-DD)."""
        manifest = read_manifest(self.id)
        days = [d for _, rel, _, _ in items if (d := last_modified_day(manifest.get(rel, {})))]
        return max(days) if days else ""

    def process(self) -> dict:
        items = self.zips()
        updated = self.updated(items)
        max_year = int(updated[:4]) if updated else 9999
        print(f"    scanning {len(items)} zips of {self.id}")
        tally = scan_all([(self.raw_dir / rel, self.member, d, prov, max_year) for _, rel, prov, d in items])
        return {**packed(tally), "updated": updated, "files": len(items), "vintage": vintage(updated),
                "_files": [rel for _, rel, _, _ in items]}

    def cite(self, files: list[dict]) -> list[dict]:
        """The Almanac lists the zips as one row (their bytes summed, the latest retrieval, a hash of their hashes):
        thousands of rows of one feed say nothing more (the aemet_avisos precedent)."""
        zips = [f for f in files if f["file"].endswith(".zip")]
        if len(zips) < 2:
            return files
        joined = hashlib.sha256("".join(f["sha256"] for f in zips).encode()).hexdigest()
        entry = {"file": f"*.zip ({len(zips)})", "url": self.info.homepage,
                 "retrieved": max(f["retrieved"] for f in zips), "sha256": joined, "bytes": sum(f["bytes"] for f in zips)}
        return [f for f in files if f not in zips] + [entry]
