"""Every building of Navarra's Registro de la Riqueza Territorial as INSPIRE Buildings (Gobierno de Navarra, about 280
zips listed by its Atom feed; DECISIONS F292).

bu-core2d 4.0 in UTF-8, EPSG:4258 with each posList pair written latitude first. The year is `beginning`, as for the
Catastro (the oldest unit still standing); the file heaps many old buildings on 1900 (54 of 114 in the first file).
"""

from __future__ import annotations

from ...core.source import SourceInfo
from .inspire_bu import BuildingsSource, dialect, links

FEED = ("https://filescartografia.navarra.es/2_CARTOGRAFIA_TEMATICA/2_7_CATASTRO/2_7_3_INSPIRE_ATOM/2_7_3_2_BU/"
        "Buildings_ServiceATOM_Navarra.xml")


class NavarraEdificios(BuildingsSource):
    info = SourceInfo(
        id="navarra_edificios",
        title="Buildings of Navarra (INSPIRE Buildings, «Registro de la Riqueza Territorial»)",
        publisher="Gobierno de Navarra",
        homepage=FEED,
        license="CC BY 4.0 (the feed's <rights>), «Información geográfica propiedad del Gobierno de Navarra»",
        description="Every building of Navarra with its footprint polygon, the year of its oldest construction unit, "
        "its uses with their percentage, dwellings and condition. Only sums by hex are published.",
        used_for=["«Built by» and «Year half of today's built ground stood» lenses"],
    )

    def zips(self, force=False):
        feed = self.feed(FEED, "Buildings_ServiceATOM_Navarra.xml", force)
        d = dialect("beginning", 4258)
        return [(url, url.rsplit("/", 1)[1], "31", d) for url in links(feed, r"/files/BU_Navarra_\d+\.gml\.zip$")]
