"""Every building of Gipuzkoa's cadastre as INSPIRE Buildings (Diputación Foral de Gipuzkoa, b5m; one zip, a 1 GB GML;
DECISIONS F292).

bu-ext2d 4.0 in EPSG:3042 with each posList pair written northing first. Gipuzkoa publishes one date, `end`, and only
on half of its buildings (62,566 of 125,206 in the November 2026 file): the 90 % coverage rule of the build leaves most
of its hexes without data. ES.GFA.BUO.gml (other constructions) is not read.
"""

from __future__ import annotations

from ...core.source import SourceInfo
from .inspire_bu import BuildingsSource, dialect, links

FEED = "https://b5m.gipuzkoa.eus/inspire/download/buildings.xml"


class GipuzkoaEdificios(BuildingsSource):
    info = SourceInfo(
        id="gipuzkoa_edificios",
        title="Buildings of Gipuzkoa (INSPIRE Buildings, b5m)",
        publisher="Diputación Foral de Gipuzkoa",
        homepage=FEED,
        license="CC BY-SA 4.0",
        description="Every building of Gipuzkoa with its footprint polygon, its year of construction (on half of them), "
        "uses, dwellings and condition. Only sums by hex are published.",
        used_for=["«Built by» and «Year half of today's buildings stood» lenses"],
    )
    member = r"ES\.GFA\.BU\.gml$"

    def zips(self, force=False):
        feed = self.feed(FEED, "buildings.xml", force)
        return [(url, url.rsplit("/", 1)[1], "20", dialect("end", 3042)) for url in links(feed, r"/GML/ES\.GFA\.BU\.zip$")]
