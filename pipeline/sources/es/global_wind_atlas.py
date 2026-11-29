"""Global Wind Atlas 4.0: mean wind speed at 100 m over Spain (DTU Wind and Energy Systems, World Bank / ESMAP).

The atlas's country GeoTIFF for Spain is a little-endian BigTIFF of 9,801 × 7,712 pixels of 0.0025° (about 250 m),
float32 compressed with Zstandard and the floating-point predictor, with five overviews. `process` reads overview
LEVEL (0.01°, about 1 km, the file's own resampling) over the two windows of rasters.py, with core/tiff.py and
core/zstd.py. The file has values over land and sea (the EEZ) and NaN outside Spain (Portugal, France, Morocco), and
at 1 km the pixels along that edge are NaN too, so Ceuta and Melilla, all coast and border, keep almost no value (one of Ceuta's 17 land lattice points, none of Melilla's 12). Their two small windows are read at full resolution
instead, first from Spain's file and then from the atlas's file for Morocco, which covers Melilla's land and part of
Ceuta's from the same atlas version: values at 15 of Ceuta's points and 11 of Melilla's.

The atlas's Terms of Use forbid reaching the application with robots, so `fetch` downloads only with GWA_DOWNLOAD=1
in the environment. Otherwise the two files are downloaded by hand from the atlas's download page and put in
data/raw/global_wind_atlas/; `fetch` then records them in the manifest and refuses a file whose sha256 is not the
pinned one. Rules: DECISIONS.md F60, A48.
"""

from __future__ import annotations

import os
import time

from ...core.fetch import read_manifest, register
from ...core.source import Source, SourceInfo
from .rasters import WINDOWS, windows

API = "https://globalwindatlas.info/api/gis/country/{iso}/wind-speed/100"  # a 302 to the CDN file
CDN = "https://gwa.cdn.nazkamapps.com/country_tifs_v4/{file}"
DOWNLOAD_ENV = "GWA_DOWNLOAD"
BY_HAND = ("{file} is missing. The Global Wind Atlas's Terms of Use forbid automated access, so download it by hand: "
           "https://globalwindatlas.info/en/download/gis-files → {country} → Wind Speed, 100 m, and put it in {dir}. "
           "Or set {env}=1 to download it (DECISIONS.md F60).")
COUNTRY = {"ESP": "Spain", "MAR": "Morocco"}
FILES = {"ESP": "ESP_wind-speed_100m.tif", "MAR": "MAR_wind-speed_100m.tif"}
LEVEL = 2  # 0 = 0.0025°, 1 = 0.005°, 2 = 0.01°
ENCLAVES = {"ceuta": (-5.40, 35.85, -5.27, 35.93), "melilla": (-2.99, 35.25, -2.90, 35.33)}  # west, south, east, north
# (file, image level, windows) in the order a point looks them up: the enclaves at full resolution first.
READS = [("ESP", 0, ENCLAVES), ("MAR", 0, ENCLAVES), ("ESP", LEVEL, WINDOWS)]
FULL_STEP = 0.0025
HEIGHT_M = 100
SHA256 = {"ESP": "f671c396036a55e148337aefb9350e8abfe0dfa486d7849ee44ae57e86ae5117",
          "MAR": "f29408fdc638e1bd226a29680567c4fd7ad0b16feb0d96b26d91b6813af6bdd3"}
VINTAGE = "Global Wind Atlas 4.0 (2025-06)"  # Last-Modified of both country files: 12 (MAR) and 13 (ESP) June 2025


class GlobalWindAtlas(Source):
    info = SourceInfo(
        id="global_wind_atlas",
        title="Global Wind Atlas 4.0: mean wind speed at 100 m, Spain (and Morocco's file for Ceuta and Melilla)",
        publisher="DTU Wind and Energy Systems (Technical University of Denmark), with the World Bank Group (ESMAP)",
        homepage="https://globalwindatlas.info/",
        license="CC BY 4.0",
        description="Modelled mean wind speed 100 m above the ground, in m/s, from the atlas's country file for Spain "
        "(0.0025°, about 250 m), with its file for Morocco for the parts of Ceuta and Melilla that Spain's leaves empty. "
        "The map reads the 1 km view the file carries (the enclaves at full resolution) and averages it over the land "
        "of each hex. It is a model of the long-term "
        "mean at hub height: it does not leave out protected or built-up land. Credit, as the atlas's Terms of Use ask: "
        "data obtained from the Global Wind Atlas version 4.0, a free, web-based application developed, owned and "
        "operated by the Technical University of Denmark (DTU), released in partnership with the World Bank Group, "
        "utilizing data provided by Vortex, using funding provided by the Energy Sector Management Assistance Program "
        "(ESMAP); reference: Davis et al., The Global Wind Atlas, Bulletin of the American Meteorological Society "
        "104 (8), E1507-E1525, 2023, doi:10.1175/BAMS-D-21-0075.1.",
        used_for=["Wind lens", "Energy advisor: wind, sun and capacity by province"],
    )

    def fetch(self, force=False):
        allowed = os.environ.get(DOWNLOAD_ENV) == "1"
        manifest = read_manifest(self.id)
        for iso, file in FILES.items():
            path = self.raw_dir / file
            if allowed and (force or not path.exists()):
                self.download(API.format(iso=iso), file, force=force, expect_binary=True)
                continue
            if not path.exists():
                raise FileNotFoundError(BY_HAND.format(file=file, country=COUNTRY[iso], dir=self.raw_dir,
                                                       env=DOWNLOAD_ENV))
            entry = manifest.get(file) or register(self.id, file, CDN.format(file=file),
                                                   "downloaded by hand from the atlas's download page")
            if entry["sha256"] != SHA256[iso]:
                raise ValueError(f"{file}: sha256 {entry['sha256']} is not the pinned {SHA256[iso]}; if the atlas "
                                 "replaced the file, check it and update global_wind_atlas.SHA256")

    def process(self):
        manifest = read_manifest(self.id)
        for iso, file in FILES.items():
            entry = manifest.get(file, {})
            pinned = "" if entry.get("sha256") == SHA256[iso] else f" (pinned {SHA256[iso]})"
            print(f"    {file}: sha256 {entry.get('sha256')}{pinned}, Last-Modified {entry.get('last_modified')}")
        wins = []
        for iso, level, boxes in READS:
            started = time.monotonic()
            got = windows(self.raw_dir / FILES[iso], level, 2, boxes)
            wins += [{**w, "name": f"{w['name']} ({iso}, level {level})"} for w in got]
            print(f"    level {level} of {FILES[iso]} read in {time.monotonic() - started:.1f} s: "
                  + ", ".join(f"{w['name']} {w['width']}×{w['height']}" for w in got))
        return {"vintage": VINTAGE, "_files": sorted(FILES.values()), "level": LEVEL,
                "step": round(wins[-1]["dlat"], 6), "full_step": FULL_STEP, "height_m": HEIGHT_M, "windows": wins}
