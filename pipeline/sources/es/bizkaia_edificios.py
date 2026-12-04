"""Every building of Bizkaia's cadastre as INSPIRE Buildings (Diputación Foral de Bizkaia, one zip per municipality,
112 of them; DECISIONS F292).

bu-base 4.0, EPSG:4258 with each posList pair written latitude first. Bizkaia publishes one date, `end` (`beginning`
is nil), and repeats the same date tags under dateOfDemolition and dateOfRenovation: only dateOfConstruction is read.
"""

from __future__ import annotations

from ...core.source import SourceInfo
from .inspire_bu import BuildingsSource, dialect, links

FEED = "https://apli.bizkaia.eus/apps/Danok/INSPIRE/buildings.xml"


class BizkaiaEdificios(BuildingsSource):
    info = SourceInfo(
        id="bizkaia_edificios",
        title="Buildings of Bizkaia (INSPIRE Buildings)",
        publisher="Diputación Foral de Bizkaia",
        homepage=FEED,
        license="Free access citing the authorship and ownership as «©Bizkaiko Foru Aldundia» (the feed's <rights>: «Access to this service is permitted in all cases, provided that the authorship and ownership of BFA are referred to as follows»)",
        description="Every building of Bizkaia with its footprint polygon, its year of construction, uses, dwellings "
        "and condition, one file per municipality. Only sums by hex are published.",
        used_for=["«Built by» and «Year half of today's built ground stood» lenses"],
    )

    def zips(self, force=False):
        feed = self.feed(FEED, "buildings.xml", force)
        d = dialect("end", 4258)
        return [(url, url.rsplit("/", 1)[1], "48", d) for url in links(feed, r"/ES\.BFA\.BU\.\d+\.zip$")]
