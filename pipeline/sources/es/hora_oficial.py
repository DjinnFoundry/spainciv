"""Spain's official time: the law that sets it and the IGN's account of its changes, for the clock switches of the sun
lens (web/js/ext/sun/clock.js) and the advisor line on how far the clock runs ahead of the sun (consejeros_es,
measure hex.clock_lead). There is no data to process: `fetch` caches the texts so the Almanac cites what was used.
Rules: DECISIONS.md F157, E409-E412.

- Real Decreto 236/2002 (BOE-A-2002-4221): summer time from the last Sunday of March to the last Sunday of October.
- Orden de 7 de marzo de 1940 (BOE no. 68): the peninsula's clock moved forward 60 minutes, the origin of UTC+1.
- P. Planesas, «La hora oficial en España y sus cambios», Anuario del Observatorio Astronómico de Madrid 2013 (IGN):
  every legal change, the Canaries in time zone 0 (since 1940, by Planesas's account; the IANA tz database
  has them on UTC-1 until 1946), and the options of putting all Spain on zone 0 or of
  ending the seasonal change; its tables of mean sunrise and sunset are the cross-check of tests/test_sun_js.py.

Laws and regulations carry no copyright in Spain (art. 13 of the Ley de Propiedad Intelectual, RDL 1/1996) and the
BOE's content may be reused with attribution; the IGN article is cited, not redistributed.
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .tls import HARICA_ROOT

FILES = {
    "rd_236_2002.html": "https://www.boe.es/buscar/doc.php?id=BOE-A-2002-4221",
    "orden_1940_03_07.pdf": "https://www.boe.es/datos/pdfs/BOE/1940/068/A01675-01676.pdf",
    "planesas_2013.pdf": "https://astronomia.ign.es/rknowsys-theme/images/webAstro/paginas/documentos/Anuario/lahoraoficialenespana.pdf",
}
BINARY = (".pdf",)
# astronomia.ign.es chains to HARICA TLS RSA Root CA 2021, which older system CA bundles lack (as the IDEE's, tls.py).
CAFILE = {"planesas_2013.pdf": HARICA_ROOT}

# The Canary Islands keep Western European Time: a hex west of this longitude is on their clock. The same threshold as
# zoneOf in web/js/ext/sun/solar.js; tests/test_consejeros.py keeps the two equal.
CANARIAS_WEST_OF = -12
# Hours east of UTC of each zone's official winter time (Orden de 7 de marzo de 1940; the Canaries on zone 0 today).
WINTER_OFFSET = {"CE": 1, "WE": 0}


def zone_of(lon: float) -> str:
    """The official zone of a point in Spain, as solar.js zoneOf: "WE" (Canaries) or "CE"."""
    return "WE" if lon < CANARIAS_WEST_OF else "CE"


def clock_lead(lon: float) -> float:
    """Minutes by which official winter time runs ahead of local mean solar time at longitude `lon` (degrees, east +):
    one hour per 15° of longitude, so 4 minutes a degree. The mean sun leaves out the equation of time, which moves the
    real sun by up to about 16 minutes over the year."""
    return 60 * WINTER_OFFSET[zone_of(lon)] - 4 * lon


class HoraOficial(Source):
    info = SourceInfo(
        id="hora_oficial",
        title="Official time in Spain: Real Decreto 236/2002 (summer time), Orden of 7 March 1940, and P. Planesas, "
        "“La hora oficial en España y sus cambios” (IGN, 2013)",
        publisher="Boletín Oficial del Estado; Instituto Geográfico Nacional (Observatorio Astronómico Nacional)",
        homepage="https://www.boe.es/buscar/doc.php?id=BOE-A-2002-4221",
        license="Laws and regulations: no copyright (art. 13 TRLPI); BOE reuse with attribution. IGN article cited, not "
        "redistributed",
        description="The legal clock the sun lens uses: Central European Time (UTC+1) in the peninsula, the Balearic "
        "Islands, Ceuta and Melilla since the Orden of 7 March 1940; Western European Time (UTC+0) in the Canary Islands; "
        "summer time from the last Sunday of March to the last Sunday of October (Real Decreto 236/2002). Planesas's "
        "article in the yearbook of the Madrid observatory (IGN) lists every change since 1900 and the options of putting all "
        "Spain on UTC+0 or of ending the seasonal change, which the lens's clock switches imagine; its tables of mean "
        "sunrise and sunset in Madrid and Las Palmas check the lens's times.",
        used_for=["Sun and clock lens: the official clock and the imagined ones (London time, summer or winter time all "
                  "year)", "Explorer advisor: how far official time runs ahead of the sun"],
    )

    def fetch(self, force=False):
        for name, url in FILES.items():
            self.download(url, name, force=force, expect_binary=name.endswith(BINARY), cafile=CAFILE.get(name))

    def process(self):
        return {"_files": sorted(FILES)}
