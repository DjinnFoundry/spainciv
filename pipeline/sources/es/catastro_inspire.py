"""Every building of the Dirección General del Catastro (the common regime: Spain less Navarra and the Basque
Country) as INSPIRE Buildings, one zip per municipality (DECISIONS F292).

The service feed lists 52 territorial-office feeds; each lists its municipalities' zips with their CRS in the entry's
`<category term>` (EPSG 25829 in Galicia, 25831 in Catalonia and Baleares, 32628 in Canarias, 25830 elsewhere). A zip
holds `A.ES.SDGC.BU.{code}.building.gml` (bu-ext2d 2.0, ISO-8859-1), the only member read; buildingpart and
otherconstruction are left. The year is `beginning`: the oldest construction unit still standing (the Catastro's
«Conjuntos de datos» document). The municipality codes are the Catastro's, not INE's (Madrid is 28900): buildings go
to hexes by position, so only the province is used, for the census check: the code's two digits, or for the
offices of Cartagena, Gijón, Jerez, Vigo, Ceuta and Melilla (51 to 56) their INE province (OFFICE_PROVINCE).

Traps: the TLS chain is FNMT's (tls.FNMT_SERVIDORES_SEGUROS); the feeds link each other over http, which redirects
(https is asked directly); the zip folders carry spaces and accented letters (percent-encoded); a wrong link answers
HTTP 200 with an HTML page (16,110 bytes), so every download is checked to start with «PK». About 7,600 zips and
6.4 GB, fetched one per second over one connection (the licence lets the Catastro cut off heavy downloaders).

Licence: «Licencia de acceso y uso de los servicios y conjuntos de datos INSPIRE de la Dirección General del
Catastro» (v1.0, July 2016): free use, commercial use included, of transformed information only, naming the DG del
Catastro as author and owner; the originals are not redistributed and the product is not called cadastral
information. Only hex sums leave this machine.
"""

from __future__ import annotations

import re

from ...core.source import SourceInfo
from .inspire_bu import BuildingsSource, dialect, links
from .tls import FNMT_SERVIDORES_SEGUROS

FEED = "https://www.catastro.hacienda.gob.es/INSPIRE/buildings/ES.SDGC.BU.atom.xml"
LICENCE = "https://www.catastro.hacienda.gob.es/webinspire/documentos/Licencia.pdf"
# The six offices outside the province numbering, and the INE province of their municipalities.
OFFICE_PROVINCE = {"51": "30", "52": "33", "53": "11", "54": "36", "55": "51", "56": "52"}  # Cartagena, Gijón, Jerez, Vigo, Ceuta, Melilla
_ENTRY = re.compile(rb"<entry>(.*?)</entry>", re.S)
_ENCLOSURE = re.compile(rb'rel="enclosure"\s+href="([^"]+\.zip)"')
_EPSG = re.compile(rb'<category term="[^"]*/EPSG/0/(\d+)"')


def office_zips(feed: bytes) -> list[tuple[str, int]]:
    """(zip URL, EPSG code) of every entry of an office feed."""
    out = []
    for e in _ENTRY.findall(feed):
        url, epsg = _ENCLOSURE.search(e), _EPSG.search(e)
        if url and epsg:
            out.append((url.group(1).decode("latin-1"), int(epsg.group(1))))
    return out


class CatastroInspire(BuildingsSource):
    info = SourceInfo(
        id="catastro_inspire",
        title="Buildings of the Dirección General del Catastro (INSPIRE Buildings download service)",
        publisher="Dirección General del Catastro (Ministerio de Hacienda), author and owner of the information",
        homepage=FEED,
        license="«Licencia de acceso y uso de los servicios y conjuntos de datos INSPIRE de la Dirección General del "
        "Catastro» (v1.0, 2016): free use, commercial included, of transformed information, naming the «DG del Catastro» "
        "as author and owner; " + LICENCE,
        description="Every building of the common-regime territory with its footprint polygon, the year of its oldest "
        "construction unit still standing, its use, dwellings and condition, one file per municipality. Only sums by "
        "hex are published.",
        used_for=["«Built by» and «Year half of today's built ground stood» lenses"],
    )
    member = r"\.building\.gml$"
    cafile = FNMT_SERVIDORES_SEGUROS

    def zips(self, force=False):
        top = self.feed(FEED, "ES.SDGC.BU.atom.xml", force)
        out = []
        for url in links(top, r"/ES\.SDGC\.bu\.atom_\d\d\.xml$"):
            office = re.search(r"atom_(\d\d)\.xml$", url).group(1)
            for zip_url, epsg in office_zips(self.feed(url, f"feeds/atom_{office}.xml", force)):
                name = zip_url.rsplit("/", 1)[1]
                code = re.search(r"\.(\d{5})\.zip$", name).group(1)
                province = OFFICE_PROVINCE.get(code[:2], code[:2])
                out.append((zip_url, f"{office}/{name}", province, dialect("beginning", epsg)))
        return out
