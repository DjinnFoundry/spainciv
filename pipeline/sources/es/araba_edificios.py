"""Every building of Álava's cadastre as INSPIRE Buildings (Diputación Foral de Álava, one zip with a GML per
municipality; DECISIONS F292).

bu-base 4.0; of the three CRS the feed offers, EPSG:4258 (each posList pair written latitude first). Álava publishes
one date, `anyPoint`.
"""

from __future__ import annotations

from ...core.source import SourceInfo
from .inspire_bu import BuildingsSource, dialect, links

FEED = "https://geo.araba.eus/atom/BU/Buildings.atom"


class ArabaEdificios(BuildingsSource):
    info = SourceInfo(
        id="araba_edificios",
        title="Buildings of Álava (INSPIRE Buildings)",
        publisher="Diputación Foral de Álava",
        homepage=FEED,
        license="No conditions («No se aplican condiciones», the feed's <rights>); credited as Diputación Foral de Álava",
        description="Every building of Álava with its footprint polygon, its year of construction, uses, dwellings and "
        "condition. Only sums by hex are published.",
        used_for=["«Built by» and «Year half of today's built ground stood» lenses"],
    )

    def zips(self, force=False):
        feed = self.feed(FEED, "Buildings.atom", force)
        d = dialect("anyPoint", 4258)
        return [(url, url.rsplit("/", 1)[1], "01", d) for url in links(feed, r"/GML/4258/BU_4258_GML\.zip$")]
