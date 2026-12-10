"""Spain (spainciv): provinces, municipalities and urban areas on 10 km hexes.

Map projection: Lambert azimuthal equal-area centred on the peninsula (40°N 3.7°W), so north stays up and areas
are true. Rasters published in ETRS89-LAEA Europe (EPSG:3035, such as CORINE) are looked up with the exact
ellipsoidal projection (core.geo.LambertAzimuthalEllipsoid). The Canary Islands are drawn in an inset box in
the Atlantic south-west of the peninsula, as on most maps of Spain; their hexes keep their real lon/lat.
"""

import math

from ..core.geo import Inset, InsetProjection, LambertAzimuthal
from ..core.lang import tr
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES
from .base import Country, LensFiles, Level, Page, country_dirs

CENTRE = (40.0, -3.7)  # lat, lon
CANARIAS = {"lon": (-18.4, -13.2), "lat": (27.5, 29.6)}
CANARIAS_BOX_CENTRE_KM = (-640.0, -600.0)  # where the islands' window centre lands (km from CENTRE, y up)


def projection() -> InsetProjection:
    base = LambertAzimuthal(*CENTRE)
    lon, lat = CANARIAS["lon"], CANARIAS["lat"]
    cx, cy = base((lon[0] + lon[1]) / 2, (lat[0] + lat[1]) / 2)
    dx, dy = CANARIAS_BOX_CENTRE_KM[0] - cx, CANARIAS_BOX_CENTRE_KM[1] - cy
    return InsetProjection(base, [Inset.make(base, "Canarias", lon, lat, round(dx, 3), round(dy, 3))])


_interim, _web = country_dirs("es")

COUNTRY = Country(
    id="es",
    name=tr("España", "Spain"),
    product="spainciv",
    site_url="spainciv.djinnfoundry.com",
    base_projection=projection,
    hex_radius_km=10 / math.sqrt(3),  # 10 km across the flats (pointy-top hexes: width = √3·radius)
    margin_km=80.0,  # the US's 200 km is for a country four times as wide
    region=Level(tr("Provincia", "Province"), tr("Provincias", "Provinces")),
    unit=Level(tr("Municipio", "Municipality"), tr("Municipios", "Municipalities")),
    metro=Level(tr("Área urbana", "Urban area"), tr("Áreas urbanas", "Urban areas")),
    currency="EUR",
    locale="es-ES",
    lang="es",
    # Published in Spanish and English (docs/SPAIN.md, Language): the data files are in Spanish, with an English
    # overlay next to each (core/lang.py); English numbers in en-IE, the English of a euro country ("€1.6T", "12.5%").
    locales={"es": "es-ES", "en": "en-IE"},
    capital_city="28079",  # Madrid (city ids are INE municipality codes)
    claim_tiny_regions=True,  # Ceuta and Melilla are smaller than a hex
    # Roughness inside a 87 km² hex is far lower than inside the US's 1,600 km² ones. These thresholds give Spain the
    # same land shares of flat / hills / mountains (26 / 56 / 18%) that the original 85 m / 260 m rule gives it on 25 km
    # hexes (calibrated on ETOPO1, see docs/SPAIN.md).
    relief_std_m=(32.0, 138.0),
    # The page, its social cards, its credits and the interface are in Spanish, and in English when the visitor picks it
    # (web/js/i18n/es, web/js/i18n/en-ES). Link previews only ever see the Spanish head and card.
    page=Page(
        title=tr("spainciv — España como mapa de un juego de estrategia", "spainciv — Spain as a strategy game map"),
        card_title=tr("España como mapa de un juego de estrategia", "Spain as a strategy game map"),
        # At most about 155 characters, what a search result shows whole (tests/test_site.py).
        description=tr(
            "España en hexágonos de 10 km con datos públicos del INE, el IGN y otras fuentes: más de 150 lentes,"
            " consejeros por temas y juegos diarios.",
            "Spain in 10 km hexes from public data by INE, IGN and other sources: more than 150 lenses, advisors by"
            " topic and daily games.",
        ),
        image_alt=tr("Mapa de hexágonos de España con los rótulos de sus ciudades, al estilo de un juego de estrategia",
                     "Hex map of Spain with its cities labelled, in the style of a strategy game"),
        data_credit=tr("Datos: INE, IGN, MITECO, MAPA, Vivienda, Catastro, Transportes, Interior, AENA, Puertos del Estado, IGME, AEMET, "
                       "Renfe, Hacienda, AEAT, Wikidata, OpenStreetMap",
                       "Data: INE, IGN, MITECO, MAPA, Vivienda, Catastro, Transportes, Interior, AENA, Puertos del Estado, IGME, AEMET, "
                       "Renfe, Hacienda, AEAT, Wikidata, OpenStreetMap"),
        # SIANE boundaries are CC BY 4.0: the attribution the IGN asks for stays visible on the map (docs/SPAIN.md).
        # The NAP's licence (Ouigo's timetable, horarios_tren) asks for "Powered by MITRAMS" linked to the ministry.
        # OpenStreetMap's name links to its copyright page, as the OSMF attribution guidelines ask (DECISIONS F137).
        notices=(tr("Límites: Atlas Nacional de España (ANE), CC BY 4.0, ign.es",
                    "Boundaries: Atlas Nacional de España (ANE), CC BY 4.0, ign.es"),
                 "Powered by MITRAMS"),
        links=(("Powered by MITRAMS", "https://www.transportes.gob.es/"),
               ("OpenStreetMap", "https://www.openstreetmap.org/copyright")),
        based_on=tr("Basado en {usaciv}, de Andrej Karpathy (MIT)", "Based on {usaciv} by Andrej Karpathy (MIT)"),
        # The author's family runs the Balneario de Cofrentes: said in the credits and in the full legend of the
        # longevity zones (spain_longevity.AUTHOR_NOTE), never in the data (DECISIONS A184).
        author=tr("Quien hace este mapa es de la familia que lleva el Balneario de Cofrentes.",
                  "The author of this map is from the family that runs the Balneario de Cofrentes."),
        game=True,
        game_card=(tr("Los juegos del día de spainciv", "spainciv's daily games"),
                   tr("Tres juegos nuevos cada día sobre el mapa de España: adivina un hexágono con pistas de datos"
                      " públicos, cumple el encargo de un consejero y funda tres ciudades.",
                      "Three new games every day on the map of Spain: guess a hex from clues of public data, meet an"
                      " advisor's request and found three cities.")),
        lens_cards=True,
        sunset=True,
        compare=True,
        welcome=True,
        phone_labels=True,
        credits_fold=True,
        share_source=True,
        lens_filter=True,
        # The fog of war counts what is explored by autonomous community (their provinces are the map's regions).
        explore=tuple((COMMUNITY_NAMES[code], tuple(provs)) for code, (_, provs) in COMMUNITIES.items()),
    ),
    # Values load when a lens first needs them (DECISIONS A178-A180). Density stays in lenses.json: the city panel,
    # the game and the encargos read it, and it is the first lens of the dock. The budget of lenses.json, gzipped, the
    # first download of every visit, grew with every lens's values (487 kB before Hacienda, 750 kB with the energy
    # lenses, 739 kB with the groundwater lens); without most of them it is about 300 kB, and 188 kB (62 kB its English
    # overlay) since the lazy lenses' tooltip names went to their files (A466), measured on 5 December 2026 + 10 %
    # (A160); 80 kB (35 kB) since a lens long to parse goes to its file too (min_raw, A487), on 10 December 2026. A
    # lens with many tooltip lines still takes them out to a file of its own (places_from, names_from) rather than
    # raise this.
    lens_files=LensFiles(eager=("density",), min_gzip=2_000, min_raw=10_000,
                         budget={"lenses.json": 88_000, "lenses.en.json": 39_000}, file_gzip=60_000),
    source_files=True,
    first_load_gzip=430_000,  # 391 kB measured on 10 December 2026 (min_raw, A487) + 10 % (A309)
    first_load_overlay_gzip=98_000,  # the English overlays, 89 kB on 10 December 2026 + 10 % (A309)
    first_load_js_gzip=595_000,  # 200 modules, 566 kB gzipped on 5 December 2026, + 5 % (A438)
    first_load_raw=2_385_000,  # 2,168 kB unpacked on 10 December 2026, lenses.json 468 of them, + 10 % (A160, A487)
    interim_dir=_interim,
    web_data_dir=_web,
)
