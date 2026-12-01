"""Active fires seen by the VIIRS instruments (375 m) over Spain, from NASA's Fire Information for Resource Management
System (FIRMS): the yearly country summaries, one CSV per satellite and year.

FIRMS publishes them under "Download yearly summary by country" (https://firms.modaps.eosdis.nasa.gov/download/) at
``data/country/{sensor}/{year}/{sensor}_{year}_Spain.csv``. They download with a plain GET: no MAP_KEY, no Earthdata
login (the archive form and the area API need one; this source uses neither). Suomi NPP (``viirs-snpp``) has every
EFFIS season (2016 on), NOAA-20 (``viirs-jpss1``) starts in 2018 (2016 and 2017 answer 404) and NOAA-21 has no country
files yet. MODIS is left out: its ~1 km pixel is about seven times the area of a VIIRS one, too coarse to say that a
detection's centre fell inside a fire's perimeter (DECISIONS F114).

Each row is one detection: the centre of a 375 m pixel in which the satellite saw an active fire as it passed, with
the UTC date and time of the pass (``acq_date``, ``acq_time``), the satellite (``N`` Suomi NPP, ``N20`` NOAA-20), the
fire radiative power (``frp``, MW), a confidence (``n``ominal, ``l``ow, ``h``igh) and ``type`` (0 presumed vegetation
fire, 2 other static land source, 3 offshore). Only type 0 is kept. ``version`` "2" is the standard (science-quality)
processing; a near-real-time file says "…NRT", and process() refuses it.

FIRMS rewrites these files now and then (the 2025 Suomi NPP file was modified on 10-10-2026): the cached copy and its
manifest pin the one the map was built from. robots.txt asks for ``Crawl-delay: 1``, so fetch waits PAUSE_S between
fresh downloads.
"""

from __future__ import annotations

import csv
import time
from datetime import date

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .effis import YEARS

BASE = "https://firms.modaps.eosdis.nasa.gov/data/country"
NOAA20_FROM = 2018  # the first year with a NOAA-20 country file
PAUSE_S = 1.0  # robots.txt: Crawl-delay: 1
SATELLITES = {"N": "Suomi NPP", "N20": "NOAA-20"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
VEGETATION = "0"  # type 0: presumed vegetation fire
COLUMNS = ("lon", "lat", "t", "sat", "frp", "conf")
ACKNOWLEDGEMENT = (
    "We acknowledge the use of data and/or imagery from NASA's Fire Information for Resource Management System (FIRMS) "
    "(https://earthdata.nasa.gov/firms), part of NASA's Earth Science Data and Information System (ESDIS).")


def sensors(year: int) -> list[str]:
    """The VIIRS country files a year has: Suomi NPP always, NOAA-20 from NOAA20_FROM."""
    return ["viirs-snpp"] + (["viirs-jpss1"] if year >= NOAA20_FROM else [])


def file(sensor: str, year: int) -> str:
    return f"{sensor}_{year}_Spain.csv"


def url(sensor: str, year: int) -> str:
    return f"{BASE}/{sensor}/{year}/{file(sensor, year)}"


def files() -> list[tuple[str, int]]:
    return [(s, y) for y in YEARS for s in sensors(y)]


def parse(rows, name: str = "") -> tuple[dict, set[str]]:
    """The type-0 detections of a CSV's rows as columns {lon, lat, t, sat, frp, conf}, and the versions seen. `t` is
    the UTC time "YYYY-MM-DDTHH:MM". A satellite other than N and N20, or a near-real-time version, raises."""
    out: dict[str, list] = {k: [] for k in COLUMNS}
    versions: set[str] = set()
    for r in rows:
        v = r["version"].strip()
        versions.add(v)
        if v.upper().endswith("NRT"):
            raise ValueError(f"{name}: near-real-time version {v!r}; only standard processing is used")
        if r["type"].strip() != VEGETATION:
            continue
        sat = r["satellite"].strip()
        if sat not in SATELLITES:
            raise ValueError(f"{name}: unknown satellite {sat!r}")
        hhmm = r["acq_time"].strip().zfill(4)
        out["lon"].append(round(float(r["longitude"]), 5))
        out["lat"].append(round(float(r["latitude"]), 5))
        out["t"].append(f"{r['acq_date'].strip()}T{hhmm[:2]}:{hhmm[2:]}")
        out["sat"].append(sat)
        out["frp"].append(float(r["frp"]))
        out["conf"].append(r["confidence"].strip())
    return out, versions


def vintage(manifest: dict, used: list[str]) -> str:
    """The years and the day the newest file was downloaded (FIRMS rewrites the files, so the day pins them)."""
    got = max((manifest[f]["retrieved"][:10] for f in used if f in manifest), default=None)
    when = date.fromisoformat(got) if got else None
    day = f", retrieved {when.day} {MONTHS[when.month - 1]} {when.year}" if when else ""
    return f"NASA FIRMS, VIIRS 375 m (Suomi NPP, NOAA-20), {YEARS[0]}-{YEARS[-1]}{day}"


class NasaFirmsViirs(Source):
    info = SourceInfo(
        id="nasa_firms_viirs",
        title=f"NASA FIRMS active fires, VIIRS 375 m (Suomi NPP and NOAA-20), Spain, {YEARS[0]}-{YEARS[-1]}",
        publisher="NASA: Fire Information for Resource Management System (FIRMS), Earth Science Data and Information "
        "System (ESDIS); VIIRS active fire product VNP14IMG v002 (doi:10.5067/VIIRS/VNP14IMG.002), algorithm by "
        "Schroeder et al. 2014 (doi:10.1016/j.rse.2013.12.008)",
        homepage="https://firms.modaps.eosdis.nasa.gov/download/",
        license="NASA full and open sharing of data, provided as is (https://www.earthdata.nasa.gov/data/tools/firms). "
        + ACKNOWLEDGEMENT,
        description="Every active fire the VIIRS instruments on Suomi NPP (from 2016) and NOAA-20 (from 2018) saw over "
        "Spain, from FIRMS's yearly country files (standard processing): the centre of each 375 m pixel with fire at "
        "the time of the pass. Only presumed vegetation fires are kept. A detection is a hot spot, not the fire front "
        "or the burnt area; clouds and thick smoke hide fire, and passes are hours apart.",
        used_for=["Wildfires day by day"],
    )

    def fetch(self, force=False):
        fresh = False
        for sensor, year in files():
            rel = file(sensor, year)
            if (self.raw_dir / rel).exists() and not force:
                continue
            if fresh:
                time.sleep(PAUSE_S)
            self.download(url(sensor, year), rel, force=force, expect_binary=True)
            fresh = True

    def process(self):
        cols: dict[str, list] = {k: [] for k in COLUMNS}
        versions = {}
        used = []
        for sensor, year in files():
            rel = file(sensor, year)
            with open(self.raw_dir / rel, newline="", encoding="utf-8") as f:
                got, seen = parse(csv.DictReader(f), rel)
            if not got["t"]:
                raise RuntimeError(f"{rel}: no vegetation fires")
            for k in cols:
                cols[k] += got[k]
            versions[rel] = sorted(seen)
            used.append(rel)
        return {
            "vintage": vintage(read_manifest(self.id), used),
            "_files": used,
            "satellites": SATELLITES,
            "versions": versions,
            **cols,
        }
