"""Spanish texts for the tables Spain shares with the US builders.

The US builders' constants (yield labels, lens groups, the land lenses, the world.json tables, badge texts, rail
tiers) stay in English, since the US output must not change. Spain's builders take these Spanish versions instead;
Spain-only catalogs (spain.py, spain_districts.py, spain_wonders.py, spain_infrastructure.py) are written in Spanish
where they are defined. The Almanac's source entries come from pipeline/sources/es in English and are given in
Spanish here (`source`), with their vintages (`vintage`).
"""

from __future__ import annotations

import re

from ..core.lang import EN_MONTHS, Text, num, pct, tr  # noqa: F401  (re-exported; num and pct: Spanish by default)
from ..sources.es.caminos_santiago import ATTRIBUTION as CAMINO_ATTRIBUTION
from ..sources.es.catastro import YEAR as CATASTRO_YEAR
from ..sources.es.caza import DETAIL_PAGE as CAZA_DETAIL_PAGE, YEAR as CAZA_YEAR
from ..sources.es.censos_fauna import WOLF_PAGE
from ..sources.es.conprel import YEAR as CONPREL_YEAR
from ..sources.es.educabase_escolarizacion import LICENSE_PAGE as EDUCACION_LICENSE_PAGE
from ..sources.es.especies import ART12_PAGE
from ..sources.es import imserso_termalismo as IMSERSO
from ..sources.es.sisle import EARLIER as SISLE_EARLIER
from ..sources.es.mapa_panel_hogares import METHOD as PANEL_METHOD
from ..sources.es.ine_viviendas_consumo import OBSERVATORIO as VIVIENDA_VACIA
from ..sources.es.pmp_eell import ORDINAL as PMP_ORDINAL, QUARTER as PMP_QUARTER, YEAR as PMP_YEAR

# Spain's site is in Spanish and English (core/lang.py): every text here is a Text, the English written for Spain.
YIELD_LABELS = {"food": tr("Comida", "Food"), "production": tr("Producción", "Production"), "gold": tr("Oro", "Gold"),
                "science": tr("Ciencia", "Science"), "culture": tr("Cultura", "Culture")}

LENS_GROUPS = {
    "people": tr("Población", "People"), "prosperity": tr("Prosperidad", "Prosperity"),
    "knowledge": tr("Conocimiento", "Knowledge"), "life": tr("Vida diaria", "Daily life"), "faith": tr("Fe", "Faith"),
    "hazards": tr("Riesgos", "Hazards"), "land": tr("Territorio", "Land"),
}
LAND_UNIT = tr("proporción del suelo", "share of land")
LAND_LENSES = {
    "forest": {"name": tr("Bosque", "Forest"), "description": tr(
        "Proporción de la tierra del hexágono cubierta de bosque caducifolio, de coníferas o mixto (CORINE 311–313).",
        "Share of the hex's land covered by broadleaved, coniferous or mixed forest (CORINE 311–313).")},
    "farmland": {"name": tr("Tierra agraria", "Farmland"), "description": tr(
        "Proporción de la tierra del hexágono con cultivos, prados o dehesas (CORINE 2xx, cruzadas con las clases 81 y "
        "82 de NLCD).",
        "Share of the hex's land in crops, meadows or dehesas (CORINE 2xx, matched to NLCD classes 81 and 82).")},
    "developed": {"name": tr("Superficie construida (CORINE)", "Built-up land (CORINE)"), "description": tr(
        "Proporción de la tierra del hexágono construida: tejido urbano, zonas industriales y comerciales, redes de "
        "transporte, puertos, aeropuertos y obras (CORINE 111, 112, 121–124 y 133; las zonas verdes y deportivas urbanas "
        "no cuentan).",
        "Share of the hex's land that is built up: urban fabric, industrial and commercial areas, transport networks, "
        "ports, airports and construction sites (CORINE 111, 112, 121–124 and 133; urban green and sports areas are not "
        "counted)."),
        "note": tr("Lo construido que se ve desde el satélite, no lo que clasifica el plan: compárala con «Suelo urbano».",
                   "What is built as seen from the satellite, not what the plan classifies: compare it with “Urban "
                   "land”.")},
}
DOMAIN_NOTE = tr(" Los colores abarcan del percentil 2 al 98 de los hexágonos; los valores de fuera se pintan con el "
                 "color del extremo.",
                 " Colours span the 2nd–98th percentile of hexes; values beyond are drawn at the end colours.")

# world.json tables (world.py: names and rules by row id; {hills}, {mountains} and {urban} are the country's thresholds).
WORLD = {
    "water": {
        0: {"name": tr("Tierra", "Land"), "rule": tr(
            "Al menos 4 de los 7 puntos de muestra del hexágono (el centro y 6 más) caen en un municipio del SIANE o en un "
            "país de Natural Earth, salvo que el centro sea mar y la media de ETOPO1 esté al nivel del mar o por debajo, o "
            "lo esté al menos la mitad de sus muestras de ETOPO1 (las rías y los estuarios siguen siendo agua).",
            "At least 4 of the hex's 7 sample points (the centre and 6 more) fall in a SIANE municipality or a Natural "
            "Earth country, unless the centre is sea and the ETOPO1 mean is at or below sea level, or at least half its "
            "ETOPO1 samples are (rías and estuaries stay water).")},
        1: {"name": tr("Océano", "Ocean"), "rule": tr("Mar de más de 200 m de profundidad y sin tierra al lado.",
                                                       "Sea deeper than 200 m and not next to land.")},
        2: {"name": tr("Costa", "Coast"), "rule": tr(
            "Mar junto a un hexágono de tierra, o de menos de 200 m de profundidad (media de ETOPO1).",
            "Sea next to a land hex, or shallower than 200 m (ETOPO1 mean).")},
        3: {"name": tr("Lago", "Lake"), "rule": tr(
            "Hexágono de agua (la mayoría de sus 7 puntos fuera de tierra) con más puntos de lago de Natural Earth 1:10m "
            "que de mar, o por encima del nivel del mar.",
            "Water hex (most of its 7 sample points off land) with more Natural Earth 1:10m lake points than sea points, "
            "or above sea level.")},
    },
    "relief": {
        0: {"name": tr("Llano", "Flat"), "rule": tr("Desviación típica de la altitud dentro del hexágono menor de {hills} m.",
                                                     "Elevation standard deviation inside the hex under {hills} m.")},
        1: {"name": tr("Colinas", "Hills"), "rule": tr("Desviación típica de la altitud de {hills} m o más.",
                                                        "Elevation standard deviation of {hills} m or more.")},
        2: {"name": tr("Montañas", "Mountains"), "rule": tr(
            "Desviación típica de la altitud de {mountains} m o más, o altitud media de 2300 m o más.",
            "Elevation standard deviation of {mountains} m or more, or mean elevation of 2,300 m or more.")},
        3: {"name": tr("Cumbres", "Peaks"), "rule": tr("Altitud media de 2700 m o más (alta montaña).",
                                                        "Mean elevation of 2,700 m or more (high mountains).")},
    },
    "cover": {
        0: {"name": tr("Ninguna", "None"), "rule": tr("Agua, tierra extranjera o ningún píxel de tierra de CORINE.",
                                                       "Water, foreign land, or no CORINE land pixels.")},
        1: {"name": tr("Bosque caducifolio", "Broadleaved forest"), "rule": tr(
            "El bosque (NLCD 41+42+43) es el grupo mayor y el caducifolio (41), su tipo principal.",
            "Forest (NLCD 41+42+43) is the largest group and broadleaved (41) its largest type.")},
        2: {"name": tr("Bosque de coníferas", "Conifer forest"), "rule": tr(
            "El bosque es el grupo mayor y el perennifolio (42), su tipo principal.",
            "Forest is the largest group and evergreen (42) its largest type.")},
        3: {"name": tr("Bosque mixto", "Mixed forest"), "rule": tr(
            "El bosque es el grupo mayor y el mixto (43), su tipo principal.",
            "Forest is the largest group and mixed (43) its largest type.")},
        4: {"name": tr("Matorral y desierto", "Scrub & desert"), "rule": tr(
            "El matorral (52) es el grupo mayor: maquia, garriga, landas y zonas semiáridas.",
            "Scrub (52) is the largest group: maquis, garrigue, heathland and semi-arid land.")},
        5: {"name": tr("Pastizal", "Grassland"), "rule": tr(
            "El pastizal (71) más los espacios abiertos urbanos (21: parques, zonas deportivas) es el grupo mayor.",
            "Grassland (71) plus urban open space (21: parks, sports grounds) is the largest group.")},
        6: {"name": tr("Pastos", "Pasture"), "rule": tr("Los prados y pastos (81) son el grupo mayor.",
                                                         "Meadows and pasture (81) are the largest group.")},
        7: {"name": tr("Cultivos", "Cropland"), "rule": tr("Los cultivos (82) son el grupo mayor.",
                                                            "Crops (82) are the largest group.")},
        8: {"name": tr("Humedal", "Wetland"), "rule": tr(
            "Los humedales leñosos (90) y herbáceos (95) juntos son el grupo mayor.",
            "Woody (90) and herbaceous (95) wetlands together are the largest group.")},
        9: {"name": tr("Urbano", "Urban"), "rule": tr(
            "Lo urbanizado de intensidad baja, media o alta (22+23+24) ocupa el {urban} % o más de la tierra del hexágono, "
            "haya lo que haya además.",
            "Built-up land of low, medium or high intensity (22+23+24) covers {urban}% or more of the hex's land, whatever "
            "else is there.")},
        10: {"name": tr("Suelo desnudo", "Barren"), "rule": tr(
            "El suelo desnudo (31: roca, arena, salinas) es el grupo mayor.",
            "Bare ground (31: rock, sand, salt pans) is the largest group.")},
        11: {"name": tr("Hielo y nieve", "Ice & snow"), "rule": tr(
            "El hielo y la nieve perpetuos (12) son el grupo mayor.", "Perennial ice and snow (12) are the largest group.")},
    },
    "notes": {
        "water": tr(
            "Los límites municipales del SIANE 1:3M y los de países y lagos de Natural Earth 1:10m no encajan del todo. Un "
            "hexágono de mar cuya media de ETOPO1 está sobre el nivel del mar (y con menos de la mitad de sus muestras por "
            "debajo) pasa a tierra si al menos 4 de sus 6 vecinos son tierra, o si toca a la vez tierra española y "
            "extranjera; toma el dueño mayoritario de sus vecinos. La altitud de un hexágono de mar es la media de sus "
            "muestras de ETOPO1 bajo el nivel del mar (su profundidad). Canarias va en un recuadro al suroeste de la "
            "península; sus hexágonos conservan su altitud y su cubierta del suelo reales.",
            "The SIANE 1:3M municipal boundaries and the Natural Earth 1:10m country and lake outlines do not fit exactly. "
            "A sea hex whose ETOPO1 mean is above sea level (with fewer than half its samples below it) becomes land if at "
            "least 4 of its 6 neighbours are land, or if it touches both Spanish and foreign land; it takes the owner most "
            "of its neighbours have. A sea hex's elevation is the mean of its ETOPO1 samples below sea level (its depth). "
            "The Canary Islands are drawn in a box south-west of the peninsula; their hexes keep their real elevation and "
            "land cover."),
        "relief": tr(
            "Sale de las muestras de ETOPO1 (1 minuto de arco, unos 1,85 km de separación, unas 25 por hexágono de 10 km) "
            "con altitud de -100 m o más, para que bahías y fondo marino no cuenten; si ninguna llega, se usan todas. Los "
            "hexágonos de agua son siempre llanos. Los umbrales de rugosidad son más bajos que los del mapa de EE. UU. "
            "(85 m y 260 m en hexágonos de 25 km) porque un hexágono más pequeño abarca menos relieve: se fijaron para que "
            "España tenga la misma proporción de tierra llana, de colinas y de montaña que con la regla de EE. UU. en "
            "hexágonos de 25 km.",
            "From the ETOPO1 samples (1 arc-minute, about 1.85 km apart, some 25 per 10 km hex) at -100 m or higher, so "
            "that bays and sea floor do not count; if none is, all are used. Water hexes are always flat. The roughness "
            "thresholds are lower than the US map's (85 m and 260 m on 25 km hexes) because a smaller hex spans less "
            "relief: they were set so that Spain has the same shares of flat land, hills and mountains as the US rule "
            "gives it on 25 km hexes."),
        "cover": tr(
            "Sale de CORINE Land Cover 2018 (Copernicus), muestreado en una retícula dentro de cada hexágono español. Las "
            "clases de CORINE se cruzan con los grupos de estilo NLCD de abajo (la tabla de cruce está en la entrada de "
            "CORINE del Almanaque); el agua (5xx) y los píxeles sin datos se descartan, las proporciones son de los puntos "
            "de tierra restantes y el umbral urbano se aplica a la proporción urbanizada redondeada (CORINE 111, 112, "
            "121–124 y 133). Los hexágonos extranjeros (Portugal, Francia, Andorra, Marruecos) tienen cubierta 0 (ninguna).",
            "From CORINE Land Cover 2018 (Copernicus), sampled on a grid inside each Spanish hex. The CORINE classes are "
            "matched to the NLCD-style groups below (the matching table is in CORINE's Almanac entry); water (5xx) and "
            "no-data pixels are dropped, the shares are of the remaining land points, and the urban threshold applies to "
            "the rounded built-up share (CORINE 111, 112, 121–124 and 133). Foreign hexes (Portugal, France, Andorra, "
            "Morocco) have cover 0 (none)."),
    },
}

RAIL_TIERS = {"main": tr("Línea principal", "Main line"), "secondary": tr("Línea secundaria", "Secondary line")}
HUBS = {"L": tr("Hub grande", "Large hub"), "M": tr("Hub mediano", "Medium hub"), "S": tr("Hub pequeño", "Small hub"),
        "N": tr("Sin categoría de hub", "No hub class")}

# districts.badge_for: the city-type label of a capital and the badge's sentence, by language ({lq} is already a number
# in that language). The English is the US builder's (districts.BADGE_TEXT).
BADGE_TEXT = {"es": {"capital": "Capital", "seat": "Sede de gobierno",
                     "share": "{name}: {ge}{lq} veces la cuota nacional de empleo", "decimal": ","},
              "en": {"capital": "Capital city", "seat": "Seat of government",
                     "share": "{name}: {ge}{lq}× the national share of jobs", "decimal": "."}}

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
          "diciembre"]


def date_text(d) -> Text:
    """A date as each language writes it: '2 de julio de 2026' / '2 July 2026'."""
    return tr(f"{d.day} de {MONTHS[d.month - 1]} de {d.year}", f"{d.day} {EN_MONTHS[d.month - 1]} {d.year}")


def month_year(year: int, month: int) -> Text:
    """«julio de 2023» / «July 2023»."""
    return tr(f"{MONTHS[month - 1]} de {year}", f"{EN_MONTHS[month - 1]} {year}")


_DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(EN_MONTHS) + r") (\d{4})\b")
_VINTAGE_WORDS = [("(population ", "(población "), ("1 arc-minute", "1 minuto de arco"), (", edition ", ", edición "),
                  (" (final)", " (datos definitivos)"), (" (provisional)", " (datos provisionales)"),
                  ("(2017 areas)", "(zonas de 2017)"), ("; visitors ", "; visitantes "),
                  (", students ", ", matriculados "), ("(Canary Islands)", "(Canarias)"),
                  ("(AEMET CSVs of ", "(CSV de AEMET del "), ("Timetable of ", "Horario del "), ("; files of ", "; ficheros del "), ("; file of ", "; fichero del "),
                  ("income tax by municipality", "IRPF por municipios"), ("outstanding debt", "deuda viva"),
                  ("Air quality evaluation of Spain ", "Evaluación de la calidad del aire en España "),
                  (", version ", ", versión "), (", consolidated ", ", consolidados a "), (", retrieved ", ", descargado el "),
                  (", wording of Ley ", ", redacción de la Ley "), ("; in force since ", "; vigente desde el "),
                  (", names of the newborns ", ", nombres de los nacidos "),
                  ("BOE daily summaries, ", "Sumarios diarios del BOE, "),
                  ("INE, censuses ", "INE, censos de ")]


# The few vintages a Spanish source writes in Spanish, and their English.
_ES_DATE = re.compile(r"\b(?:(\d{1,2}) de )?(" + "|".join(MONTHS) + r") de (\d{4})\b")
_ES_QUARTER = re.compile(r"\b(\d)\.º trimestre de (\d{4})\b")
_ES_YEARS = re.compile(r"\b(\d{4}) a (\d{4})\b")  # «de 2019 a 2025»
_VINTAGE_WORDS_ES = [("(zonas de 2017)", "(2017 areas)"), ("y Tablas de mortalidad", "and Mortality Tables"), ("Peligrosidad sísmica de España", "Seismic hazard of Spain"),
                     ("Catálogo de terremotos", "Earthquake catalogue"), ("pliegos de condiciones", "product specifications"),
                     ("Cobertura de banda ancha", "Broadband coverage"), ("viviendas turísticas", "tourist dwellings"),
                     ("turismo medido con teléfonos móviles", "tourism measured from mobile phones"),
                     ("valor tasado", "appraised value"), ("Paro registrado por municipios", "registered unemployment by municipality"),
                     ("Afiliados por municipio", "affiliates by municipality"),
                     ("avances de diciembre de los años ", "December releases of "),
                     ("avance de diciembre del año ", "December release of "), (" y el avance de ", " and the release of "),
                     ("tabla 30825 (fuentes de ingreso)", "table 30825 (income sources)"),
                     ("Mercado de trabajo y pensiones en las fuentes tributarias", "Labour market and pensions in the tax sources"),
                     ("estadística municipal", "municipal statistics"),
                     ("precios de suelo", "land prices"), ("actualizado el", "updated"),
                     ("(actualizado ", "(updated "), ("situación a ", "situation on "),
                     ("(rectificado; actualizado ", "(rectified; updated "), ("(rectificado)", "(rectified)"),
                     ("periodo medio de pago de las entidades locales", "average payment period of the local entities"),
                     ("datos del ", "data of "), ("(servicio ", "(service "),
                     ("descargado el ", "downloaded on "), ("temporada ", "season "), (", cerrado el ", ", closed on "),
                     ("Panel de consumo alimentario en hogares", "household food consumption panel"),
                     ("(base Censo 2021)", "(Censo 2021 base)"), ("microdatos del ", "microdata of "),
                     ("PDF del ", "PDF of "), (", modelo 2024 (ficheros del ", ", model 2024 (files of "),
                     ("curso ", "school year "), ("(avance)", "(provisional)"),
                     ("solicitudes por provincias y CCAA", "applications by province and region")]
_ES_CAMPAIGN_REPORT = re.compile(r"\bInforme final de la campaña (\d{4}/\d{2})")  # SIMO's olive oil campaign


def vintage(text: str | None) -> Text | str | None:
    """A source vintage in both languages. Most sources write it in English: the Spanish translates its dates ('1
    January 2025' → '1 de enero de 2025') and its few English words. A vintage written in Spanish gets its English the
    other way ('junio de 2025' → 'June 2025'). Names of statistics stay as their publisher writes them. An empty
    vintage stays as it is."""
    if not text:
        return text
    es = _DATE.sub(lambda m: f"{m.group(1)} de {MONTHS[EN_MONTHS.index(m.group(2))]} de {m.group(3)}", text)
    for en_word, es_word in _VINTAGE_WORDS:
        es = es.replace(en_word, es_word)
    en = _ES_DATE.sub(lambda m: " ".join(filter(None, [m.group(1), EN_MONTHS[MONTHS.index(m.group(2))], m.group(3)])), text)
    en = _ES_QUARTER.sub(lambda m: f"Q{m.group(1)} {m.group(2)}", en)
    en = _ES_YEARS.sub(r"\1 to \2", en)
    en = _ES_CAMPAIGN_REPORT.sub(lambda m: f"{m.group(1)} campaign final report", en)
    for es_word, en_word in _VINTAGE_WORDS_ES:
        en = en.replace(es_word, en_word)
    return tr(es, en)


_INE_LICENCE = ("CC BY 4.0 (aviso legal del INE): reutilización comercial y no comercial citando la fuente como "
                "«Elaboración propia con datos del INE»; el INE no avala este mapa")
_REUSE = "Información del sector público, reutilizable citando la fuente (Ley 37/2007)"
_AEMET = ("Nota legal de AEMET: reutilización permitida citando a AEMET como autora (Ley 37/2007, modificada por la "
          "Ley 18/2015); AEMET no avala este mapa")
_SANIDAD = ("Aviso legal del Ministerio de Sanidad: reutilización permitida, también comercial, citando la fuente y "
            "la fecha de su última actualización")
_SEG_SOCIAL = ("Condiciones generales de datos.gob.es (página de reutilización de la Seguridad Social): reutilización "
               "comercial y no comercial citando «Origen de los datos: Seguridad Social» y la fecha de la última "
               "actualización, sin dar a entender que la Seguridad Social avala este mapa")
_PINNED = "Los ficheros están fijados en la versión v5.1.2 de natural-earth-vector."
# The Almanac entry of each Spanish source (sources.json): the fields in Spanish, by source id.
SOURCES = {
    "audes": {
        "title": "Atlas Digital de las Áreas Urbanas: grandes áreas urbanas y sus municipios (2025)",
        "license": _REUSE,
        "description": "Las 86 grandes áreas urbanas (más de 50.000 habitantes) y los municipios que forman cada una, tal "
        "como las define el ministerio. Son las ciudades del mapa, como las áreas metropolitanas del mapa de EE. UU.: la "
        "población, el empleo y la huella de una ciudad suman los de sus municipios.",
        "used_for": ["Ciudades (áreas urbanas) y sus municipios", "Panel «¿Dónde te mudarías?»"],
    },
    "caminos_santiago": {
        "title": "Camino de Santiago: el Camino Francés etapa a etapa",
        "publisher": "FEAACS, servido por el IGN (WMS Camino de Santiago)",
        "license": CAMINO_ATTRIBUTION,
        "description": "Las etapas del Camino Francés (capa camino_frances del WMS Camino de Santiago del IGN, leída en "
        "GeoJSON): el trazado de cada etapa, su salida y su llegada, sus kilómetros y su página de la FEAACS. Se usan "
        "las 33 etapas principales, de Saint-Jean-Pied-de-Port a Santiago; las variantes y el ramal aragonés se dejan "
        "fuera. El servicio simplifica las líneas a unos 100 m. Los kilómetros de cada etapa son los de su página de la "
        "FEAACS (también leída) o, donde la línea de la capa vuelve sobre sí misma, la resta de los «Kms. a Santiago» "
        "de esas páginas.",
        "used_for": ["Juego: el Camino de Santiago por etapas"],
    },
    "boletin_hidrologico": {
        "title": "Boletín Hidrológico: reserva de los embalses semana a semana desde 1988 (BD-Embalses), con los puntos "
        "de los embalses y las cuencas del mapa del Boletín",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), Boletín Hidrológico",
        "license": "Información del sector público, reutilizable citando la fuente y conservando la fecha de "
        "actualización (Ley 37/2007, RD 1495/2011 art. 7; aviso legal del MITECO); el MITECO no avala este mapa",
        "description": "La base de datos histórica del Boletín Hidrológico semanal (BD-Embalses, «sin validación»): de "
        "cada embalse que sigue, cada martes desde 1988, su cuenca, su capacidad y el agua que guarda en hm³, y si es "
        "hidroeléctrico. El modelo de datos (Modelo de datos BD-Embalses 1988-2022) describe una tabla con la cuenca "
        "(AMBITO_NOMBRE), el embalse (EMBALSE_NOMBRE), la fecha (FECHA), la capacidad (AGUA_TOTAL), el agua embalsada "
        "(AGUA_ACTUAL) y la marca de uso hidroeléctrico (ELECTRICO_FLAG); las cifras validadas solo están en el Anuario "
        "de Aforos. La posición de los embalses de la última semana y el contorno de las 16 cuencas salen de las dos "
        "capas del mapa del propio Boletín (ArcGIS Online, cuenta BolHidro_miteco), que usan los nombres de la base de "
        "datos.",
        "used_for": ["Lente de embalses: agua embalsada por cuenca y por embalse, semana a semana desde 1988",
                     "Novedades"],
    },
    "miteco_calidad_aire": {
        "title": "Evaluación de la calidad del aire en España 2025 y 2019: NO₂, PM2,5 y ozono por estación",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), Subdirección General de "
        "Calidad del Aire y Medio Ambiente Industrial",
        "license": "Información del sector público, reutilizable citando la fuente y conservando la fecha de "
        "actualización (Ley 37/2007, RD 1495/2011 art. 7; aviso legal del MITECO); el MITECO no avala este mapa",
        "description": "La evaluación oficial anual de la calidad del aire en España según la Directiva 2008/50/CE y el "
        "RD 102/2011, con los datos que las comunidades autónomas envían al MITECO: para cada zona, contaminante y valor "
        "legislado, el valor de cada punto de muestreo y cómo se midió, y los metadatos de las estaciones (posición, "
        "municipio, tipo y área). Se usan las medias anuales de NO₂ y PM2,5 de 2025, los días de 2025 con ozono por "
        "encima de 120 µg/m³ (máxima diaria de las medias de 8 horas) y su valor legal de tres años, y las medias de "
        "NO₂ y PM2,5 de 2019 (el fichero revisado en mayo de 2024) como referencia anterior a la COVID.",
        "used_for": ["Lentes de contaminación del aire (NO₂, PM2,5, días de ozono): hexágonos con estación, marcas de las "
                     "estaciones y panel de calidad del aire"],
    },
    "miteco_prtr": {
        "title": "PRTR-España 2024: emisiones al aire declaradas por cada complejo industrial",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), Registro Estatal de "
        "Emisiones y Fuentes Contaminantes (PRTR-España)",
        "license": "Información del sector público: puede usarse en parte o en su integridad citando su origen (aviso "
        "legal de PRTR-España; Ley 37/2007); el MITECO no avala este mapa",
        "description": "El registro español de emisiones y transferencias de contaminantes (Reglamento (CE) 166/2006, "
        "RD 508/2007): cada año, cada complejo de las actividades del anexo I que supera su umbral de capacidad declara lo "
        "que emitió, y las comunidades autónomas lo validan. Se usan las emisiones al aire de CO₂, NOx, SOx, PM10, NH₃ y "
        "CH₄ de 2024 con cómo se obtuvo cada una (medida, calculada, estimada), el inventario de complejos (nombre, "
        "actividad, municipio, provincia) y las posiciones de la página de mapa de PRTR-España, emparejadas por nombre y "
        "código postal.",
        "used_for": ["Lentes de chimeneas (CO₂, NOx, SOx, PM10, NH₃, CH₄): toneladas declaradas por hexágono, los "
                     "complejos en el mapa y el panel de chimeneas"],
    },
    "isciii_covid": {
        "title": "Casos, hospitalizaciones y defunciones de COVID-19 notificados a la RENAVE, por provincia de "
        "residencia y día (ficheros definitivos, consolidados a 5 de julio de 2023)",
        "publisher": "Centro Nacional de Epidemiología (ISCIII), Red Nacional de Vigilancia Epidemiológica (RENAVE); "
        "publicado en datos.gob.es por el Ministerio de Sanidad",
        "license": "Régimen general de reutilización de la información del sector público (Ley 37/2007, RD 1495/2011), "
        "por decisión de David (DECISIONS F98): se cita «RENAVE, Centro Nacional de Epidemiología (ISCIII)» y la fecha "
        "de los datos, consolidados a 5 de julio de 2023, sin desnaturalizarlos; ni el Ministerio de Sanidad ni el ISCIII "
        "avalan este mapa",
        "description": "Las notificaciones individuales de COVID-19 a la RENAVE a través de SiViEs, según la estrategia "
        "de vigilancia vigente en cada momento, sumadas por provincia de residencia, sexo, grupo de edad y día. El ISCIII "
        "las da como la información definitiva de la pandemia notificada a la RENAVE, consolidada a 5 de julio de 2023, "
        "con la extracción hecha el 3 de noviembre de 2023. Un caso se data por su diagnóstico, un ingreso por la fecha "
        "de hospitalización y una defunción por la fecha de defunción, cada uno con las fechas de reserva que da el "
        "fichero de metadatos. Desde el 28 de marzo de 2022 solo se notifican los casos de 60 años o más; los ingresos y "
        "las defunciones siguen para todas las edades hasta el 5 de julio de 2023. La web del ISCIII está en "
        "mantenimiento, así que los ficheros salen de las copias del Internet Archive con el mismo SHA256.",
        "used_for": ["Lentes de COVID-19: casos notificados, hospitalizaciones y defunciones notificadas por 100.000 "
                     "habitantes y provincia, semana a semana"],
    },
    "isciii_momo": {
        "title": "MoMo, vigilancia diaria de la mortalidad: defunciones por todas las causas atribuibles al calor, por "
        "provincia y día",
        "publisher": "Centro Nacional de Epidemiología, Instituto de Salud Carlos III (ISCIII)",
        "license": "No publica licencia y el aviso legal del ISCIII reserva la reproducción. Pendiente de la decisión de "
        "David (DECISIONS F298): se propone el mismo régimen que F98 (Ley 37/2007, RD 1495/2011), citando «MoMo, Centro "
        "Nacional de Epidemiología (ISCIII)» y la fecha de los datos, sin desnaturalizarlos; el ISCIII no avala este mapa",
        "description": "MoMo compara las defunciones por todas las causas de cada día, inscritas en los registros "
        "civiles, con las que espera un modelo a partir de los años anteriores, y estima cuántas se deben al calor: el "
        "modelo toma los grados que la temperatura máxima pasa del umbral de la capital de provincia, multiplicados por "
        "los días seguidos que se mantiene por encima. Desde el verano de 2023 los umbrales son los de impacto en salud "
        "del Plan Calor; antes, los de un estudio de las temperaturas de disparo de la mortalidad por calor en 2000-2009 "
        "(informe de verano de MoMo de 2025, apartados 3.2 y 3.4). Son estimaciones de un modelo estadístico, no un recuento de certificados de "
        "defunción; el propio MoMo advierte que no sirven para dar números de defunciones por una causa concreta. Los "
        "datos cambian hacia atrás, sobre todo los de los últimos 28 días, que llevan una corrección por el retraso en "
        "la notificación.",
        "used_for": ["Lente de muertes atribuidas al calor: defunciones que MoMo atribuye al calor por 100.000 "
                     "habitantes y provincia, día a día del 16 de mayo al 30 de septiembre"],
    },
    "corine": {
        "title": "CORINE Land Cover 2018 (a través del WMS de ocupación del suelo de la IDEE)",
        "publisher": "Servicio de Vigilancia Terrestre de Copernicus (AEMA); servido por el Instituto Geográfico Nacional (IDEE)",
        "license": "CC BY 4.0 (scne.es) para el servicio de la IDEE; CORINE Land Cover son datos de Copernicus con su "
        "política de datos libres, completos y abiertos",
        "description": "La cubierta del suelo en las 44 clases de CORINE para España, leída del mapa INSPIRE de ocupación "
        "del suelo de la IDEE (EPSG:3035, píxeles de 500 m, el tamaño de la unidad mínima de 25 ha de CORINE) por los "
        "colores exactos de la leyenda estándar. Cada clase se cruza con una clase NLCD (urbano 111/112/12x → "
        "urbanizado, tierras de labor y cultivos permanentes → cultivos, 231 prados y 244 dehesas → pastos, 31x bosques, "
        "321 pastizal, 32x y 333 matorral, 33x desnudo → suelo desnudo, 4xx humedales, 5xx agua), para que el mapa use "
        "las mismas reglas de cubierta en todos los países.",
        "used_for": ["Cubierta del suelo de los hexágonos (biomas)", "Proporciones de bosque, cultivos y superficie construida",
                     "Panel «¿Dónde te mudarías?»", "Juego «Tres ciudades»"],
    },
    "etopo_es": {
        "title": "Modelo global de relieve ETOPO1 (España, resolución completa)",
        "publisher": "NOAA National Centers for Environmental Information (a través de ERDDAP)",
        "license": "Dominio público (obra del Gobierno de EE. UU.)",
        "description": "Altitud del terreno y profundidad del mar cada minuto de arco (unos 1,85 km), unas 25 muestras por "
        "hexágono de 10 km. El relieve de cada hexágono (llano, colinas, montañas, cumbres) sale de la media y de la "
        "rugosidad de sus muestras de tierra.",
        "used_for": ["Relieve (colinas, montañas)", "Sombreado del relieve", "Profundidad del mar", "Juego «Tres ciudades»"],
    },
    "noaa_solar": {
        "title": "Calculadora solar de la NOAA: ecuaciones de posición del Sol (Solar Calculation Details)",
        "publisher": "NOAA Global Monitoring Laboratory",
        "license": "Dominio público (obra del Gobierno de EE. UU.)",
        "description": "Las ecuaciones con que la calculadora solar de la NOAA halla la declinación del Sol y la ecuación "
        "del tiempo, de Jean Meeus, Astronomical Algorithms; la salida y la puesta, con el centro del Sol 0,833° bajo un "
        "horizonte a nivel del mar. La NOAA las da como exactas, en teoría, a un minuto entre ±72° de latitud; las horas "
        "observadas varían con la atmósfera. El mapa las calcula en el navegador para el centro de cada hexágono y, para "
        "Fisterra y Maó, el fin del crepúsculo civil, con el centro del Sol 6° bajo el horizonte (definición del "
        "Observatorio Naval de EE. UU., aa.usno.navy.mil/faq/RST_defs).",
        "used_for": ["Lente Sol y reloj (salida, puesta, mediodía solar, horas de luz; su atajo Cenar con luz, con el "
                     "crepúsculo civil y la puesta más tardía del año en Fisterra y Maó)"],
    },
    "nasa_eclipses": {
        "title": "Web de eclipses de la NASA: elementos besselianos y tablas de la franja de los eclipses de Sol del 12 "
        "de agosto de 2026, el 2 de agosto de 2027 y el 26 de enero de 2028",
        "publisher": "Fred Espenak, Centro Goddard de la NASA (eclipse.gsfc.nasa.gov)",
        "license": "Material de la NASA, sin derechos de autor (https://eclipse.gsfc.nasa.gov/SEpubs/copyright.html). "
        "Eclipse predictions courtesy of Fred Espenak, NASA/Goddard Space Flight Center, from eclipse.gsfc.nasa.gov.",
        "description": "Para cada eclipse, los elementos besselianos en polinomios (la sombra de la Luna en el plano "
        "fundamental durante seis horas, efemérides VSOP87/ELP2000-85, con el ΔT que supuso la NASA) y la tabla de la "
        "franja central cada dos minutos. El mapa calcula con los elementos los contactos, el máximo, la parte del Sol "
        "tapada y la duración central en el centro de cada hexágono y a nivel del mar; la tabla de la franja y el "
        "instante del máximo del eclipse comprueban ese cálculo.",
        "used_for": ["Lente Eclipses de Sol: los eclipses de 2026, 2027 y 2028 hexágono a hexágono"],
    },
    "ign_eclipses": {
        "title": "Eclipses visibles en España 2026, 2027 y 2028: circunstancias en cada municipio",
        "publisher": "Instituto Geográfico Nacional, con los cálculos del Observatorio Astronómico Nacional",
        "license": "Reutilización permitida para cualquier fin, citando la fuente y la fecha "
        "(https://eclipses.ign.es/aviso-legal.html): © Observatorio Astronómico Nacional. Instituto Geográfico "
        "Nacional, 2025. Actualizado en noviembre de 2025.",
        "description": "Para cada municipio y eclipse, la hora oficial de los contactos y del máximo, la magnitud y la "
        "altura del Sol, calculadas en el ayuntamiento con su altitud. Sirve solo para comprobar el cálculo del mapa "
        "con los elementos de la NASA. Ningún valor de los hexágonos ni de sus tooltips sale de aquí; el plegable del panel "
        "cita la duración del IGN en el sitio de la fase central más larga y el resultado de la comparación.",
        "used_for": ["Lente Eclipses de Sol: la comprobación de las horas de cada municipio"],
    },
    "hora_oficial": {
        "title": "Hora oficial en España: Real Decreto 236/2002 (hora de verano), Orden de 7 de marzo de 1940 y P. "
        "Planesas, «La hora oficial en España y sus cambios» (IGN, 2013)",
        "publisher": "Boletín Oficial del Estado; Instituto Geográfico Nacional (Observatorio Astronómico Nacional)",
        "license": "Leyes y reglamentos: sin derechos de autor (art. 13 de la Ley de Propiedad Intelectual); reutilización "
        "del BOE citando la fuente. El artículo del IGN se cita, no se redistribuye",
        "description": "El reloj legal que usa la lente Sol y reloj: la hora de Europa central (UTC+1) en la península, "
        "Baleares, Ceuta y Melilla desde la Orden de 7 de marzo de 1940; la de Europa occidental (UTC+0) en Canarias; la "
        "hora de verano, del último domingo de marzo al último domingo de octubre (Real Decreto 236/2002). El artículo "
        "de Planesas para el Observatorio Astronómico Nacional repasa cada cambio desde 1900 y plantea llevar toda España "
        "a UTC+0 o dejar de cambiar la hora, los relojes que imaginan los interruptores de la lente; sus tablas de salida "
        "y puesta medias en Madrid y Las Palmas sirven para comprobar las horas de la lente.",
        "used_for": ["Lente Sol y reloj: el reloj oficial y los imaginados (hora de Londres, hora de verano o de invierno "
                     "todo el año)", "Consejero explorador: cuánto adelanta la hora oficial al Sol"],
    },
    "ine_adrh": {
        "title": "Atlas de Distribución de Renta de los Hogares (ADRH): indicadores de renta media y mediana, tabla 30824",
        "license": _INE_LICENCE,
        "description": "Renta neta de los registros tributarios de la Agencia Tributaria y de las haciendas forales, "
        "cruzados con el Padrón, para cada municipio (y sus distritos y secciones censales, que aquí no se usan). El "
        "mapa toma, del último año que publica el INE, la renta neta media por persona de cada municipio para la lente "
        "de renta y la renta neta media por hogar para la renta de los hogares de áreas urbanas, provincias y España (el "
        "INE no publica la mediana por hogar de los municipios). En un grupo de municipios, la renta por hogar es la "
        "renta total entre el total de hogares: cada municipio pesa por sus hogares, que son su población (Padrón del "
        "mismo año) por la renta por persona entre la renta por hogar. Pueden faltar municipios pequeños (secreto "
        "estadístico): se quedan sin datos y no cuentan en los grupos. La renta bruta media por persona da el peso de "
        "cada municipio en la lente de peso del salario.",
        "used_for": ["Lente de renta", "Renta de los hogares de áreas urbanas, provincias y España", "Alquiler ÷ renta",
                     "Lente de peso del salario: la renta bruta de cada municipio", "Panel «¿Dónde te mudarías?»"],
    },
    "ine_censo_actividad": {
        "title": "Censo anual de población: población de 16 años o más por relación con la actividad, tabla 66594",
        "license": _INE_LICENCE,
        "description": "Ocupados, parados e inactivos de 16 años o más de España, cada provincia y cada municipio (y sus "
        "secciones censales, que aquí no se usan), del Censo anual de población, que el INE elabora con registros "
        "administrativos (Padrón y fuentes laborales, tributarias y educativas). La tasa de paro del mapa es parados ÷ "
        "(ocupados + parados), contados donde viven, como la de la ACS del mapa de EE. UU.; en un área urbana es la "
        "suma de sus parados entre la suma de su población activa. No es la tasa de la EPA (una encuesta) ni el paro "
        "registrado del SEPE, que cuenta demandantes de empleo y no tiene denominador. El INE no publica los municipios "
        "de menos de unos 75 habitantes, que no cuentan en su área.",
        "used_for": ["Tasa de paro de áreas urbanas, provincias y España", "Panel «¿Dónde te mudarías?»", "Juego «Tres ciudades»"],
    },
    "ine_adrh_indicadores": {
        "title": "Atlas de Distribución de Renta de los Hogares (ADRH): indicadores demográficos (tabla 30832) y umbrales "
        "relativos de renta (tabla 30829)",
        "license": _INE_LICENCE,
        "description": "De cada municipio, la edad media de sus residentes (tabla 30832, que el ADRH toma del Censo anual "
        "de población y publica para todos los municipios) y la proporción de residentes con ingresos por unidad de "
        "consumo (escala de la OCDE modificada) por debajo del 60 % de la mediana nacional (tabla 30829, ambos sexos; "
        "desde el ADRH 2023 la mediana es la de toda España, territorios forales incluidos). A los municipios pequeños "
        "les puede faltar el indicador de renta (secreto estadístico): se quedan sin datos.",
        "used_for": ["Lente de edad media", "Lente de pobreza", "Panel «¿Dónde te mudarías?»"],
    },
    "ine_censo_nacimiento": {
        "title": "Censo anual de población: población por sexo y lugar de nacimiento (España/extranjero), tabla 65031",
        "license": _INE_LICENCE,
        "description": "Residentes nacidos en España y en el extranjero de España, cada provincia y cada municipio (y sus "
        "secciones censales, que aquí no se usan), del Censo anual de población, que el INE elabora con el Padrón y "
        "otros registros. Es el lugar de nacimiento, no la nacionalidad: cuentan los españoles nacidos fuera y no los "
        "extranjeros nacidos en España.",
        "used_for": ["Lente de nacidos en el extranjero"],
    },
    "ine_censo_edad": {
        "title": "Censo anual de población: población por sexo y edad (grupos quinquenales), tabla 65034, contrastada "
        "con la tabla 1488",
        "license": _INE_LICENCE,
        "description": "Residentes de cada grupo de edad desde los 65 (65–69, 70–74 … 95–99, 100 y más) y todos los "
        "residentes de España, cada provincia y cada municipio (y sus secciones censales, que aquí no se usan), del "
        "Censo anual de población, que el INE elabora con el Padrón y otros registros. Cuenta dónde vive la gente, no "
        "dónde nació: quien vive en una residencia cuenta en el municipio de la residencia. El INE publica todos los "
        "municipios, sin ninguna casilla oculta. La proporción de residentes de 85 años o más y de 100 o más de cada "
        "provincia se contrasta con la del propio INE (Indicadores Demográficos Básicos, tabla 1488). De cada año del "
        "censo se suman además los grupos de 15–19 a 60–64: los residentes de 15 a 64 años de cada municipio.",
        "used_for": ["Lente de sobreenvejecimiento", "Lente de centenarios", "Zonas de longevidad",
                     "Unciv: el rasgo de longevidad",
                     "Lentes de paro registrado y afiliaciones: residentes de 15 a 64 años desde 2021"],
    },
    "ine_censo_formacion": {
        "title": "Censo anual de población: población de 15 años o más por sexo y nivel de estudios (agrupado), tabla 66592",
        "license": _INE_LICENCE,
        "description": "Residentes de 15 años o más por el nivel de estudios más alto terminado (primaria o inferior, "
        "primera etapa de secundaria, segunda etapa de secundaria y postsecundaria no superior, educación superior) de "
        "España, cada provincia y cada municipio (y sus secciones censales, que aquí no se usan), del Censo anual de "
        "población. La educación superior incluye los ciclos formativos de grado superior además de los estudios "
        "universitarios. El INE solo cruza la edad en los municipios de 500 habitantes o más, así que el mapa cuenta a "
        "todos los de 15 años o más.",
        "used_for": ["Lente de estudios superiores", "Panel «¿Dónde te mudarías?»"],
    },
    "ine_censo2021_microdatos": {
        "title": "Censos de Población y Viviendas 2021: microdatos de personas (muestra del 10 % de los hogares)",
        "license": _INE_LICENCE + "; quien usa los microdatos debe citar «fuente: INE, www.ine.es», y los resultados "
        "que saca de ellos son responsabilidad suya",
        "description": "Todas las personas de la muestra pública del 10 % de los hogares del Censo de 2021 (sin "
        "factores de elevación, solo hogares, sin establecimientos colectivos), anonimizada por el INE. El mapa guarda "
        "solo rasgos gruesos de personas de municipios de más de 10.000 habitantes cuya combinación aparece en al menos "
        "tres hogares de su municipio, y enseña diez por área urbana.",
        "used_for": ["Vista de ciudad: vecinos del censo (diez residentes anónimos del área urbana)"],
    },
    "ine_censo2021_indicadores": {
        "title": "Censos de Población y Viviendas 2021: indicadores por sección censal (viviendas principales por régimen "
        "de tenencia)",
        "license": _INE_LICENCE,
        "description": "Viviendas principales (residencia habitual de un hogar) en propiedad, en alquiler y en otro régimen "
        "de tenencia de cada sección censal el 1 de enero de 2021, del fichero de indicadores del Censo de 2021, sumadas "
        "por municipio. El INE no publica las secciones de los municipios más pequeños (secreto estadístico), que se "
        "quedan sin dato, y llama provisional al fichero porque está pasando algunas viviendas a su sección correcta, "
        "lo que no cambia el total de un municipio.",
        "used_for": ["Lente de vivienda en propiedad"],
    },
    "ine_censo_divisiones": {
        "title": "Censo anual de población: ocupados por división de la CNAE, España y ciudades principales (tablas 69960 y 69980)",
        "license": _INE_LICENCE,
        "description": "Ocupados de 16 años o más por la división de dos dígitos de la CNAE-2009 de su empleo (88 "
        "divisiones), para España y sus provincias (tabla 69960) y para las capitales de provincia y ciudades "
        "principales (151 municipios, tabla 69980), contados donde viven. Sirve para los distritos: la especialización "
        "de cada ciudad frente a la cuota nacional.",
        "used_for": ["Distritos y tipos de ciudad"],
    },
    "ine_censo_ocupados": {
        "title": "Censo anual de población: ocupados por sección de la CNAE (tablas 69962 y 69992)",
        "license": _INE_LICENCE,
        "description": "Ocupados de 16 años o más por la sección de la CNAE-2009 (A…U) de su empleo, contados donde viven "
        "(como la ACS del mapa de EE. UU.), del Censo anual de población (Ocupación y actividad): España y las provincias "
        "(tabla 69962) y todos los municipios de 500 habitantes o más (tabla 69992). Las secciones se asignan a los "
        "sectores del mapa; «No consta» solo cuenta en el total.",
        "used_for": ["Rendimientos de comida, producción y cultura", "Reparto de la ciencia (I+D) entre provincias y ciudades",
                     "Empleo por sector", "Residentes ocupados", "Juego «Tres ciudades»"],
    },
    "ine_censo_ocupaciones": {
        "title": "Censo anual de población: ocupados por ocupación (CNO-11), tablas 69959 y 69991",
        "license": _INE_LICENCE,
        "description": "Ocupados de 16 años o más por el gran grupo de la Clasificación Nacional de Ocupaciones (CNO-11, "
        "grupos 1 a 9), contados donde viven, del Censo anual de población (Ocupación y actividad): España y las "
        "provincias por subgrupo de dos dígitos (tabla 69959), que aquí se suman a los nueve grandes grupos, y todos los "
        "municipios de 500 habitantes o más por gran grupo (tabla 69991). «No consta» va aparte. Ninguna de las dos "
        "tablas tiene el grupo 0 (ocupaciones militares).",
        "used_for": ["Juego «Tres ciudades»: los oficios de cada ciudad, +10 % por regla del juego"],
    },
    "ine_imasd": {
        "title": "Estadística sobre actividades de I+D (todos los sectores): gasto en I+D interna y personal en I+D por "
        "comunidad autónoma, tablas 82978 y 82944",
        "license": _INE_LICENCE,
        "description": "Gasto en I+D interna (euros) y personal en I+D en equivalencia a jornada completa (EJC), contados "
        "donde se hace la I+D, de España, sus 17 comunidades autónomas, Ceuta y Melilla (tabla 82978; empresas, "
        "administración pública, enseñanza superior e instituciones privadas sin fines de lucro, según el Manual de "
        "Frascati). El año sale de la serie nacional de personal en EJC (tabla 82944). Los datos de Ceuta y Melilla están "
        "protegidos por secreto estadístico y quedan vacíos.",
        "used_for": ["Rendimiento de ciencia (personal en I+D) de las provincias, las ciudades y España", "Juego «Tres ciudades»"],
    },
    "infoelectoral": {
        "title": "Resultados de las elecciones al Congreso por municipio, 1977-2023 (16 elecciones generales)",
        "license": "Condiciones generales de reutilización de la información del sector público (Ley 37/2007; aviso "
        "legal de datos.gob.es, al que remite el de infoelectoral): reutilización citando «Origen de los datos: "
        "Ministerio del Interior» y la fecha de la última actualización, sin desnaturalizar su sentido; el Ministerio "
        "no avala este mapa",
        "description": "La base de datos de resultados del Ministerio: en cada elección general, una fila por municipio "
        "con su censo, sus votantes, los votos en blanco y nulos y los votos de cada candidatura, y los totales "
        "nacionales, que cuentan además a los residentes en el extranjero (CERA), cuyo voto el Ministerio no reparte por "
        "municipios. Los ficheros hasta 1996 llevan la marca de datos no oficiales (datos del escrutinio del "
        "Ministerio); desde 2000, oficiales. infoelectoral.interior.gob.es pone a los programas tras un reto de "
        "Cloudflare, así que los ZIP se descargaron con un navegador y se comprueban contra su SHA-256 fijado. Origen "
        "de los datos: Ministerio del Interior.",
        "used_for": ["Lentes de la candidatura más votada, la participación, la fragmentación del voto y el voto por "
                     "candidatura, elección a elección", "Pista de participación del juego diario"],
    },
    "infoelectoral_mesas": {
        "title": "Elecciones al Congreso de julio de 2023 por mesa electoral, sumadas por sección censal",
        "license": "Condiciones generales de reutilización de la información del sector público (Ley 37/2007; aviso "
        "legal de datos.gob.es, al que remite el de infoelectoral): reutilización citando «Origen de los datos: "
        "Ministerio del Interior» y la fecha de la última actualización; el Ministerio no avala este mapa",
        "description": "Los resultados oficiales de las generales del 23 de julio de 2023 en cada una de sus mesas en "
        "España: censo, votos en blanco y nulos y los votos de cada candidatura, con la sección censal del INE a la que "
        "pertenece la mesa. Los residentes en el extranjero (CERA) no tienen sección y quedan fuera, como en el fichero "
        "municipal. Origen de los datos: Ministerio del Interior.",
        "used_for": ["Lentes de las generales de 2023, sección a sección dentro de cada municipio"],
    },
    "ine_secciones": {
        "title": "Secciones censales de España a 1 de enero de 2023 (contornos)",
        "license": _INE_LICENCE,
        "description": "El polígono de cada una de las 36.462 secciones censales de España a 1 de enero de 2023 (ETRS89, "
        "UTM huso 30), con su código de diez cifras: la unidad en la que el Ministerio del Interior archiva cada mesa "
        "electoral. Fuente: INE.",
        "used_for": ["Las generales de julio de 2023 en los hexágonos, sección a sección"],
    },
    "ine_alteraciones": {
        "title": "Alteraciones de los municipios en los Censos de Población desde 1842, y los cambios anuales desde 2021",
        "license": _INE_LICENCE,
        "description": "Qué municipios se fusionaron, se integraron en otro o se segregaron de otro, según el registro "
        "del INE de las alteraciones de los municipios entre censos desde 1842 (una página por código de municipio, "
        "para los códigos que una elección tiene y otra no) y sus listas anuales de municipios creados y desaparecidos "
        "desde 2021, con su fecha de efectos, y de 2000. Solo sirve para llevar los votos de una elección a los "
        "municipios de hoy.",
        "used_for": ["Lentes de elecciones: los resultados de los municipios que han cambiado desde entonces, en el "
                     "mapa de hoy", "Juego «Tres ciudades»", "Lente «Habitantes: 1900 y hoy» y escenario «Tres ciudades "
                     "en 1900»"],
    },
    "ine_poblacion_censos": {
        "title": "Población de cada municipio en los censos desde 1900: «Alteraciones de los municipios en los Censos "
        "de Población desde 1842»",
        "license": _INE_LICENCE,
        "description": "La población de derecho y de hecho de cada municipio, y de cada provincia, en los diez censos "
        "de 1900 a 1991, del registro del INE de las alteraciones de los municipios entre censos desde 1842: una "
        "página por código de municipio, para los municipios de hoy y para todos los que han desaparecido desde 1900, "
        "con las frases que dicen cuáles se unieron, se integraron en otro o se separaron.",
        "used_for": ["Lente «Habitantes: 1900 y hoy»", "Escenario «Tres ciudades en 1900» del juego «Tres ciudades»",
                     "Pista de «Adivina el hexágono»"],
    },
    "ine_padron": {
        "title": "Cifras oficiales de población de los municipios (revisión del Padrón municipal), tabla 29005",
        "license": _INE_LICENCE,
        "description": "Residentes de cada municipio a 1 de enero de cada año desde 1996, de la revisión anual del Padrón "
        "municipal. Las provincias y España son la suma de sus municipios.",
        "used_for": ["Población", "Tamaño de las ciudades", "Crecimiento de la población", "Lente de densidad",
                     "Novedades", "Panel «¿Dónde te mudarías?»", "Juego «Tres ciudades»",
                     "Lente «Radón en casa»: vecinos de la zona II del CTE"],
    },
    "ine_proyecciones": {
        "title": "Proyecciones de Población 2026-2076: provincias 2026-2041 y España 2026-2076, tablas 36725, 36752, "
        "36642, 36652, 36649 y 36651",
        "license": _INE_LICENCE,
        "description": "La proyección de la población residente que el INE publicó el 17 de junio de 2026: un escenario "
        "de lo que pasaría si se mantuvieran las tendencias demográficas actuales (fecundidad, mortalidad, migraciones), "
        "no una previsión. Parte de la población provisional del INE a 1 de enero de 2026. De cada provincia y de "
        "España, 2026-2041: la población nacida en España y en el extranjero (tabla 36725) y la proporción de 65 años o "
        "más (tabla 36752). Solo de España, 2026-2076: la población (tabla 36642), ocho escenarios de sensibilidad de "
        "fecundidad y migración (tabla 36652) y las inmigraciones desde el extranjero y las emigraciones al extranjero "
        "que supone el escenario central (tablas 36649 y 36651). El INE no proyecta nada por debajo de la provincia.",
        "used_for": ["Lente de población proyectada", "Lente de mayores de 65 proyectados",
                     "Escenarios de migración del panel de proyecciones"],
    },
    "ine_pib": {
        "title": "PIB a precios de mercado por provincia, precios corrientes (Contabilidad Regional de España), tabla 80109",
        "license": _INE_LICENCE,
        "description": "Producto interior bruto a precios de mercado en euros corrientes de España, sus comunidades "
        "autónomas y sus provincias (miles de euros en la tabla). Las comunidades uniprovinciales (Madrid, Asturias, "
        "Cantabria, Murcia, Navarra, La Rioja, Illes Balears, Ceuta y Melilla) solo aparecen como comunidad y se usan "
        "como su provincia. El total de España cuenta además la extrarregio (embajadas, bases en el extranjero), que no "
        "tiene ninguna provincia.",
        "used_for": ["Oro (PIB) de las provincias y de España", "Novedades", "Juego «Tres ciudades»"],
    },
    "natural_earth_es": {
        "title": "Natural Earth 1:10m (países, lagos, ríos) alrededor de España",
        "license": "Dominio público",
        "description": "Los países vecinos (Portugal, Francia, Andorra, Gibraltar, Marruecos; bajo niebla), lagos y "
        "embalses, y ríos. A 1:10m, así que los hexágonos de 10 km reciben también los afluentes del Ebro, el Tajo y el "
        "Guadalquivir. " + _PINNED,
        "used_for": ["Tierra extranjera (Portugal, Francia, Marruecos)", "Lagos y embalses", "Ríos",
                     "Lente ¿A cuánto la playa?: las fronteras terrestres, aparte de la costa, y la costa de Portugal, Francia y Marruecos",
                     "Juego «Tres ciudades»: el entorno (ríos), +10 % por regla del juego"],
    },
    "natural_earth_roads_es": {
        "title": "Natural Earth 1:10m: carreteras y ferrocarriles alrededor de España",
        "license": "Dominio público",
        "description": "Autovías y autopistas, carreteras principales y ferrocarriles como trazado a 1:10m. Se muestran "
        "como dibujo del mapa (carreteras y vías entre centros de hexágono), no como estadística: Natural Earth no trae "
        "datos de tráfico ni de titularidad y solo recoge las líneas principales. " + _PINNED,
        "used_for": ["Autovías y carreteras principales del mapa", "Ferrocarriles del mapa"],
    },
    "oapn_parques": {
        "title": "Límites y visitantes de los Parques Nacionales (Red de Parques Nacionales)",
        "license": _REUSE + "; el servicio no declara restricciones de acceso ni tasas",
        "description": "Los límites de los 16 Parques Nacionales de España tal como los declara la ley, con su fecha de "
        "declaración y su superficie oficial, del servidor de mapas del OAPN, y sus visitantes de 2025 según el informe "
        "anual del OAPN (solo en PDF, transcrito en pipeline/sources/es/data). La zona periférica de protección de la "
        "Sierra de Guadarrama no es Parque Nacional y se deja fuera.",
        "used_for": ["Maravillas de los Parques Nacionales", "Espacios protegidos"],
    },
    "siane": {
        "title": "Límites y capitales municipales del SIANE, 1:3 millones (Atlas Nacional de España)",
        "publisher": "Instituto Geográfico Nacional (IGN), republicado por rOpenSpain/mapSpain",
        "description": "Los contornos de los municipios vigentes (código INE) y la posición de la capital de cada "
        "municipio. Cada hexágono pertenece al municipio y a la provincia donde caen la mayoría de sus siete puntos de "
        "muestra; las provincias son la unión de sus municipios y de los territorios que comparten varios municipios "
        "(condominios). Las ciudades se sitúan en su capital municipal.",
        "used_for": ["Mapa: tierra y agua", "Límites provinciales", "Municipio de cada hexágono", "Posición de las ciudades",
                     "Lente ¿A cuánto la playa?: la línea de costa", "Juego «Tres ciudades»: el entorno (costa), +10 % por regla del juego"],
    },
    "wikidata_es": {
        "title": "Wikidata: Patrimonio Mundial, catedrales, museos, Bienes de Interés Cultural, castillos y plazas de toros "
        "de España",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Los elementos de España declarados Patrimonio Mundial (agrupados por su número de sitio de la "
        "UNESCO), las catedrales y concatedrales, los museos, los Bienes de Interés Cultural, los castillos (con sus "
        "subclases: casas torre, alcazabas, alcázares, ruinas) y las plazas de toros, sin los derribados, con sus "
        "coordenadas, del servicio SPARQL de Wikidata. Lo editan voluntarios: la cobertura se acerca a los registros "
        "oficiales, pero no es exacta.",
        "used_for": ["Maravillas de Patrimonio Mundial y catedrales", "Lente de patrimonio (Bienes de Interés Cultural)",
                     "Lente de museos", "Lente de castillos", "Lente de plazas de toros"],
    },
    "wikidata_personajes": {
        "title": "Wikidata: personajes famosos nacidos en España (oficios, cargos, premios, lugares y fechas)",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Las personas cuyo lugar de nacimiento sitúa Wikidata en España (o, en lugares históricos, en un "
        "reino o un estado de la península: Calagurris en la Antigua Roma, una villa de la Corona de Castilla), con "
        "sus ocupaciones, cargos (monarcas, papas, cardenales), premios Nobel, estado de canonización, número de "
        "enlaces a proyectos de Wikimedia, fechas de nacimiento y muerte, coordenadas del lugar de nacimiento y la "
        "comunidad autónoma en la que está, del servicio SPARQL de Wikidata. Lo editan voluntarios: quién tiene ficha "
        "y qué oficios lista sigue la cobertura de Wikipedia, no un registro.",
        "used_for": ["Lentes de grandes personajes", "Búsqueda de personajes",
                     "Nombres de los grandes personajes en el mod de Unciv"],
    },
    "boe_titulos": {
        "title": "Boletín Oficial del Estado: sumarios diarios (API de datos abiertos), las órdenes que mandan expedir "
        "cartas de sucesión de títulos nobiliarios desde el 1 de septiembre de 1960; Ley 20/2022 de Memoria "
        "Democrática, art. 41.1",
        "license": "Condiciones de reutilización del BOE (https://www.boe.es/informacion/aviso_legal/index.php"
        "#reutilizacion): se cita «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» con un enlace a "
        "https://www.boe.es, sin presentarlo como oficial y con la fecha de la última actualización; los datos "
        "personales, según el RGPD y la LOPDGDD (ningún nombre pasa del extracto crudo)",
        "description": "Cada orden del Ministerio de Justicia (hoy de la Presidencia, Justicia y Relaciones con las "
        "Cortes) que manda expedir una carta de sucesión en un título nobiliario, leída del título de cada elemento "
        "del sumario diario del BOE, desde el primer sumario que da la API (1 de septiembre de 1960). El nombre del "
        "titular se descarta; se guardan la fecha, el identificador del BOE, el rango y el nombre del título. El texto "
        "de la Ley 20/2022 da los 33 títulos y grandezas que suprimió su artículo 41.1.",
        "used_for": ["Lentes «Títulos con nombre de municipio» y «Última sucesión»", "Panel de los títulos"],
    },
    "wikidata_batallas": {
        "title": "Wikidata: batallas y asedios en España (lugares, fechas, guerras de las que forman parte)",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Batallas, batallas navales y asedios (P31 en los árboles de Q178561 y Q188055) con coordenadas "
        "en España o cerca, o con España como país propio o de su lugar, con sus fechas (P585, P580, P582, con "
        "precisión y calendario), las guerras de las que forman parte (P361), etiquetas, sitelinks y títulos de "
        "Wikipedia, del servicio SPARQL de Wikidata. Lo editan voluntarios: sigue la cobertura de Wikipedia, y un "
        "mismo hecho puede tener dos elementos.",
        "used_for": ["Lente y línea temporal de batallas y asedios", "Pista del juego diario"],
    },
    "wikidata_silos": {
        "title": "Wikidata: las unidades de la Red Nacional de Silos y Graneros (lugar, año, tipo, superficie)",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Los elementos que forman parte (P361) de la Red Nacional de Silos y Graneros (Q27882848): silos, "
        "graneros y castillos acondicionados como almacén, con sus coordenadas (P625), su año de inicio (P571, con "
        "referencia a Barciela, 2007), su tipo del SENPA (P149) y su superficie de planta (P2046, las dos con "
        "referencia al SENPA, 1978), si se derribaron (P5816, P576), su municipio y su artículo en la Wikipedia en "
        "español, del servicio SPARQL de Wikidata. Ningún elemento tiene capacidad. Lo editan voluntarios: su cuenta "
        "no es la del FEGA.",
        "used_for": ["Lente Silos del trigo", "Consejero de la Tierra", "Pista del juego diario", "Edificio del mod de Unciv"],
    },
    "wikidata_torres": {
        "title": "Wikidata: torres de vigilancia en España y saqueos de corsarios en su costa",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Los elementos en España de la clase torre de vigilancia (Q947103) o de una subclase, con sus "
        "coordenadas (P625), si son Bien de Interés Cultural (P1435), su municipio y su artículo en la Wikipedia en "
        "español; y los saqueos (Q19841484) e incursiones esclavistas (Q7539194) situados en España, con su fecha, sus "
        "coordenadas o las de su lugar y sus participantes (P710), del servicio SPARQL de Wikidata. Lo editan "
        "voluntarios: unas costas están mejor cubiertas que otras, y los saqueos son una muestra, no un registro.",
        "used_for": ["Lente Torres de la costa", "Mod de Unciv: el desembarco y la torre almenara"],
    },
    "fega_silos": {
        "title": "FEGA: los silos del Estado, los que aún tiene y los que ha vendido",
        "publisher": "Fondo Español de Garantía Agraria (FEGA), Ministerio de Agricultura, Pesca y Alimentación",
        "license": "Reutilización citando la fuente y sin alterar el contenido (https://www.fega.gob.es/es/aviso-legal)",
        "description": "La página «Silos y parcelas» del FEGA (cuántos silos y graneros construyeron sus predecesores "
        "de 1945 a 1986 y su capacidad total, las unidades que quedaron en la Red Básica, cuántas tiene hoy) y dos de "
        "sus tablas en PDF: las unidades que conserva, con la capacidad en toneladas de cada silo, y las que ha vendido "
        "desde 2015, de las que solo se guarda el sitio y el año de la escritura (entre los compradores hay "
        "particulares).",
        "used_for": ["Lente Silos del trigo", "Consejero de la Tierra", "Edificio del mod de Unciv"],
    },
    "boe_leyes": {
        "title": "Boletín Oficial del Estado: nueve leyes de la Gaceta de Madrid, 1833-1916 (colección histórica de la "
        "Gazeta y API de datos abiertos de legislación consolidada)",
        "publisher": "Agencia Estatal Boletín Oficial del Estado",
        "license": "Licencia estándar de reutilización del BOE (https://www.boe.es/informacion/aviso_legal/index.php"
        "#reutilizacion): reutilización, también comercial, citando «Basado en datos de la Agencia Estatal Boletín "
        "Oficial del Estado» con un enlace a https://www.boe.es, sin presentarlo como oficial, marcando el texto "
        "consolidado como informativo y con la fecha de su última actualización; las leyes no tienen derechos de "
        "autor (art. 13 TRLPI)",
        "description": "De cada una de nueve leyes publicadas en la Gaceta de Madrid entre 1833 y 1916, su página en la "
        "colección histórica del BOE (título oficial, número de la Gaceta, fecha de publicación, páginas, "
        "departamento, PDF) y, si la ley está en la legislación consolidada del BOE, la fecha en que se firmó, si "
        "sigue en vigor y la fecha de la última actualización de su texto consolidado. Los nombres cortos son los "
        "habituales en la historia de España.",
        "used_for": ["Mod de Unciv: la rama de políticas «Gaceta de Madrid»"],
    },
    "wikidata_maravillas": {
        "title": "Wikidata: nombres, fecha de inicio y coordenadas de los monumentos de España que se construyen como "
        "maravillas en Unciv",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (cesión al dominio público)",
        "description": "Ocho monumentos (la Torre de Hércules, el Acueducto de Segovia, la Mezquita-catedral de "
        "Córdoba, la Catedral de Santiago de Compostela, El Escorial, la Sagrada Familia, el Museo Guggenheim Bilbao "
        "y la Alhambra) con sus etiquetas y otros nombres en español e inglés, su fecha de inicio (P571) con su "
        "precisión y su rango, y sus coordenadas (P625), del servicio SPARQL de Wikidata.",
        "used_for": ["Unciv: maravillas que se pueden construir"],
    },
    "aena_airports": {
        "title": "Pasajeros, operaciones y mercancías por aeropuerto de la red de AENA (2025, definitivos)",
        "publisher": "Aena; posiciones de los aeropuertos de OurAirports",
        "license": "Estadísticas de AENA: reproducción sujeta al aviso legal de Aena; OurAirports: dominio público",
        "description": "Pasajeros (llegadas más salidas), operaciones y mercancías de los aeropuertos y helipuertos de la "
        "red de AENA en 2025. Cada uno se sitúa con OurAirports, emparejado por las palabras de su nombre.",
        "used_for": ["Aeropuertos del mapa", "Novedades"],
    },
    "eptmc": {
        "title": "Encuesta Permanente de Transporte de Mercancías por Carretera (EPTMC 2025): toneladas por comunidad "
        "autónoma de carga y de descarga",
        "license": "Reutilización comercial o no con las condiciones del Ministerio (Ley 37/2007, "
        "transportes.gob.es/aviso-legal): citar la fuente («Origen de los datos: Ministerio de Transportes y Movilidad "
        "Sostenible») y la fecha de la última actualización",
        "description": "Las tablas anuales de la EPTMC 2025, una encuesta semanal por muestreo a los vehículos pesados "
        "de mercancías matriculados en España (más de 3,5 t): toneladas y toneladas-kilómetro por comunidad de carga y "
        "de descarga (tablas 6.7 y 6.8), toneladas por tipo de desplazamiento (6.3) y por capítulo de mercancía NST/R "
        "(7.5). Los flujos con Baleares, Canarias, Ceuta y Melilla no son significativos y no se publican.",
        "used_for": ["Rutas comerciales", "Maestre del Comercio"],
    },
    "puertos_estado": {
        "title": "Tráfico de mercancías por Autoridad Portuaria (2025) y zonas de servicio de los puertos",
        "publisher": "Puertos del Estado",
        "license": "Zonas de servicio: CC BY 4.0 (datos.gob.es); estadísticas de tráfico: aviso legal de Puertos del Estado",
        "description": "Tráfico total de mercancías en toneladas de cada una de las 28 Autoridades Portuarias en 2025 "
        "(acumulado a diciembre), situado en la zona de servicio terrestre de su puerto más grande.",
        "used_for": ["Puertos del mapa", "Novedades"],
    },
    "siiu_universidades": {
        "title": "Estudiantes universitarios por centro y municipio de cada centro (SIIU, curso 2024-2025)",
        "publisher": "Sistema Integrado de Información Universitaria, Ministerio de Ciencia, Innovación y Universidades",
        "license": "Reutilización comercial o no, citando al Ministerio de Ciencia, Innovación y Universidades",
        "description": "Estudiantes matriculados en grado, máster y doctorado en el curso 2024-25 en cada centro de cada "
        "universidad española, con el municipio del centro y si la universidad es presencial.",
        "used_for": ["Maravillas de las grandes universidades"],
    },
    "power_plants_es": {
        "title": "Centrales eléctricas de España (powerplantmatching; OpenStreetMap en Canarias)",
        "publisher": "powerplantmatching de PyPSA (KIT y colaboradores); colaboradores de OpenStreetMap",
        "license": "Datos de powerplantmatching: CC BY 4.0; OpenStreetMap: ODbL 1.0",
        "description": "Todas las centrales que powerplantmatching recoge en España (una fusión de ENTSO-E, GEM, OPSD, "
        "JRC y otros registros), con su combustible, potencia, ubicación y años de entrada y de cierre, fijado a un "
        "commit. En Canarias solo tiene dos parques eólicos, los dos situados en Granada: el de El Hierro se deja fuera "
        "(OpenStreetMap lo da como Gorona del Viento) y el de Montaña de Arinaga se lleva a Agüimes. Un complejo solar "
        "que sale dos veces (Cifuentes-Trillo, 626 MW) cuenta una. Las demás centrales de Canarias salen de los objetos "
        "power=plant de OpenStreetMap que declaran su potencia.",
        "used_for": ["Centrales del mapa (recursos)", "Lente de potencia renovable", "Panel «Pon tu parque»"],
    },
    "global_wind_atlas": {
        "title": "Global Wind Atlas 4.0: velocidad media del viento a 100 m, España (y el fichero de Marruecos para Ceuta "
        "y Melilla)",
        "publisher": "DTU Wind and Energy Systems (Universidad Técnica de Dinamarca), con el Grupo Banco Mundial (ESMAP)",
        "license": "CC BY 4.0",
        "description": "Velocidad media del viento modelada a 100 m del suelo, en m/s, del fichero del atlas para España "
        "(0,0025°, unos 250 m), con el fichero para Marruecos en las partes de Ceuta y Melilla que el de España deja "
        "vacías. El mapa lee la vista de 1 km que trae el fichero (Ceuta y Melilla, a resolución completa) y la "
        "promedia en la tierra de cada hexágono. Es un modelo de la media "
        "a largo plazo a la altura del buje: no descuenta zonas protegidas ni suelo urbano. Crédito, como piden las "
        "condiciones de uso del atlas: datos obtenidos del Global Wind Atlas versión 4.0, una aplicación web gratuita "
        "que desarrolla, posee y opera la Universidad Técnica de Dinamarca (DTU), publicada con el Grupo Banco Mundial, "
        "con datos de Vortex y financiación del Energy Sector Management Assistance Program (ESMAP); referencia: Davis "
        "y otros, The Global Wind Atlas, Bulletin of the American Meteorological Society 104 (8), E1507-E1525, 2023, "
        "doi:10.1175/BAMS-D-21-0075.1.",
        "used_for": ["Lente de viento", "Consejero de energía: viento, sol y potencia por provincia",
                     "Panel «Pon tu parque»"],
    },
    "pvgis_irradiacion": {
        "title": "PVGIS 5.3: irradiación solar anual media sobre un plano horizontal, 2005-2023 (PVGIS-SARAH3)",
        "publisher": "Comisión Europea, Centro Común de Investigación (PVGIS © Unión Europea, 2001-2026)",
        "license": "CC BY 4.0 (DOI 10.2905/JRC.A6GJ5R0)",
        "description": "Irradiación global horizontal media de un año, en kWh/m², calculada por PVGIS con la serie de "
        "satélite SARAH-3 de 2005-2023, en una rejilla de 0,05° (unos 5 km), solo en tierra. Es irradiancia de "
        "satélite, no horas de sol de estación. El mapa la promedia en la tierra de cada hexágono.",
        "used_for": ["Lente de irradiación solar", "Consejero de energía: viento, sol y potencia por provincia",
                     "Panel «¿Dónde te mudarías?»", "Panel «Pon tu parque»"],
    },
    "miteco_zonificacion_renovables": {
        "title": "Zonificación ambiental para la implantación de energías renovables: eólica y fotovoltaica, modelo "
        "2024 (mapas clasificados)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico, DG de Calidad y Evaluación Ambiental",
        "license": "Reutilización libre citando la fuente, según el aviso legal de miteco.gob.es (Ley 37/2007, RD "
        "1495/2011): https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html",
        "description": "El índice de sensibilidad ambiental del Ministerio para un parque eólico grande y para una "
        "planta solar grande, agrupado en cinco clases por cortes naturales de Jenks: Máxima (no recomendado), Muy "
        "alta, Alta, Moderada y Baja, cada 25 m de la tierra de España (el mar queda fuera del modelo). El mapa cuenta "
        "las clases en un punto cada 500 m de cada hexágono. Según el Ministerio, el modelo es orientativo: no "
        "sustituye a la evaluación ambiental de cada proyecto, se lee junto a la planificación que aprueban las "
        "comunidades autónomas y el mapa clasificado sirve para analizar el territorio a escala estatal o regional "
        "(resumen ejecutivo, https://www.miteco.gob.es/content/dam/miteco/es/calidad-y-evaluacion-ambiental/temas/"
        "evaluacion-ambiental/documento0resumenejecutivo_tcm30-518037.pdf).",
        "used_for": ["Lente y panel «Pon tu parque»"],
    },
    "igme_minas": {
        "title": "Minas activas en 2019 (Estadística Minera de España, IGME), situadas con los yacimientos del BDMIN",
        "publisher": "IGME-CSIC (Instituto Geológico y Minero de España); Ministerio para la Transición Ecológica "
        "(Estadística Minera de España)",
        "license": "Licencia de uso del IGME: reutilización libre y gratuita, comercial o no, citando la fuente "
        "(Ley 37/2007 y RD 1495/2011)",
        "description": "Las explotaciones activas en 2019 de la Estadística Minera de España, tal como el IGME las "
        "publica con el Panorama Minero 2022 (EXPLOTACIONES_2019.xlsx), la lista más reciente con el nombre de cada "
        "mina. Se quedan las minas metálicas y las de potasa, fluorita, celestina, magnesita y sulfato sódico, y su "
        "número por sustancia coincide con las tablas del Panorama. La estadística no da la posición ni la producción de "
        "cada mina: la posición es la del yacimiento de su mineral y su municipio en el BDMIN del IGME (base de datos de "
        "indicios minerales) y, si no hay ninguno, el centro del municipio. Del resto de la lista se guardan la "
        "sustancia y el municipio de cada explotación, y del BDMIN los yacimientos grandes y medianos de carbón, uranio, "
        "bauxita, hierro, oro, cobre y plata, se exploten o no, para el mapa de Unciv.",
        "used_for": ["Minas del mapa (recursos)", "Recursos del mapa de Unciv (carbón, uranio, aluminio, hierro, oro, cobre, "
                     "plata, petróleo, mármol, sal, piedra)"],
    },
    "ine_censo_agrario": {
        "title": "Censo Agrario 2020: explotaciones, cabezas y unidades ganaderas por comarca agraria (tabla 51175) y la "
        "comarca de cada municipio (tabla 75479)",
        "license": _INE_LICENCE,
        "description": "Las explotaciones, cabezas y unidades ganaderas (UGT) de bovino, ovino, caprino, porcino, aves, "
        "conejas madres, colmenas y équidos de las explotaciones agrarias el 30 de septiembre de 2020, por comarca "
        "agraria del INE, y los municipios de cada comarca. Cada explotación cuenta en su parcela más grande. La "
        "tabla 51175 del INE no da UGT a los équidos ni a las colmenas (las publica a 0), y las explotaciones que solo "
        "tienen équidos no están en el censo. El INE oculta las cifras de Ceuta y Melilla. El censo equino del Ministerio de Agricultura (REGA) solo "
        "se publica por comunidad autónoma.",
        "used_for": ["Lentes de ganadería", "Caballos y ganado del mapa de Unciv", "Juego «Tres ciudades»: recetario"],
    },
    "ine_censo_cultivos": {
        "title": "Censo Agrario 2020: hectáreas de cada cultivo (tabla 51128) y superficie regable (tabla 51131) por "
        "comarca agraria",
        "license": _INE_LICENCE,
        "description": "La superficie agrícola utilizada (SAU) de cada cultivo del censo (cereales, olivar, viñedo, "
        "cítricos, invernaderos…) y la superficie regable, de España y sus 326 comarcas agrarias, en la campaña de octubre "
        "de 2019 a septiembre de 2020. Cada explotación cuenta en el municipio donde tiene la mayor parte de sus tierras. "
        "Ceuta y Melilla son secreto estadístico.",
        "used_for": ["Lente de cultivos", "Lente de regadío", "Consejero de la tierra",
                     "Trigo y algodón del mapa de Unciv", "Juego «Tres ciudades»: recetario"],
    },
    "calidad_diferenciada": {
        "title": "Denominaciones de calidad: el registro de la UE (eAmbrosia) y sus zonas (MAPA y pliegos)",
        "publisher": "Comisión Europea (eAmbrosia, Diario Oficial); Ministerio de Agricultura, Pesca y Alimentación; "
        "gobiernos autonómicos (pliegos de condiciones)",
        "license": "eAmbrosia y EUR-Lex: aviso de reutilización de la Comisión Europea (CC BY 4.0); MAPA: CC BY 4.0; "
        "pliegos: textos oficiales",
        "description": "Todos los nombres que España tiene en el registro de la UE (denominaciones de origen protegidas, "
        "indicaciones geográficas protegidas, vinos y bebidas espirituosas) con su zona geográfica: la del mapa del "
        "Ministerio cuando la tiene (revisión de 2017) y, si no, la que delimita su pliego o el documento único de la "
        "UE, pasada a pipeline/sources/es/data/calidad_diferenciada_zonas.csv como comunidades, provincias, islas o "
        "municipios. Un vino de pago es una finca y va en su municipio.",
        "used_for": ["Lente de denominaciones de origen",
                     "Recursos del mapa de Unciv (vino, cítricos, especias, ganado, ovejas, pescado, plátanos)", "Juego «Tres ciudades»: recetario"],
    },
    "pleiades_iberia": {
        "title": "Pueblos de la Iberia antigua (Pleiades)",
        "publisher": "Pleiades (Institute for the Study of the Ancient World, NYU, y colaboradores)",
        "license": "CC BY 3.0",
        "description": "Todos los lugares que Pleiades clasifica como pueblo, con punto, en la península y su entorno "
        "(vacceos, vascones, cántabros, ilergetes, los muchos pueblos de Gallaecia…), más las regiones que llevan el "
        "nombre de pueblos sin punto propio (Turdetania, Bastetania, Contestania, Edetania, Carpetania, Celtiberia, "
        "Cessetania, Laeetania). Un «?» marca una ubicación dudosa, como en Pleiades.",
        "used_for": ["Lente de pueblos prerromanos"],
    },
    "lenguas_es": {
        "title": "Lenguas oficiales por municipio (zonas lingüísticas de Navarra, zona valencianohablante)",
        "publisher": "Gobierno de Navarra (IDENA); Agencia Estatal Boletín Oficial del Estado",
        "license": "IDENA: CC BY 4.0; BOE: textos legales, de libre reutilización",
        "description": "Las zonas lingüísticas de Navarra (Ley Foral 18/1986, reformada en 2017) y los municipios de "
        "predominio castellano de la Comunitat Valenciana (Llei 4/1983, art. 36); con las comunidades donde una lengua "
        "es cooficial en todo el territorio, dan las lenguas oficiales de cada municipio.",
        "used_for": ["Lente de lenguas"],
    },
    "gastronomia_es": {
        "title": "Platos y productos regionales por provincia (categorías de la Wikipedia en español, filtradas con "
        "Wikidata)",
        "publisher": "Wikipedia en español y Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "Wikipedia: CC BY-SA 4.0 (solo se usan los títulos); Wikidata: CC0",
        "description": "Los artículos de la categoría «Gastronomía de …» de cada provincia en la Wikipedia en español que "
        "Wikidata clasifica como comida o bebida: platos, embutidos, quesos, dulces, panes, vinos. Lo editan "
        "voluntarios: unas provincias están mucho mejor cubiertas que otras, y Canarias comparte una sola categoría.",
        "used_for": ["Lente de platos regionales", "Juego «Tres ciudades»: recetario"],
    },
    "wikidata_recetas": {
        "title": "Wikidata: de qué están hechos los platos y productos españoles",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Los platos, dulces, quesos, embutidos y bebidas que Wikidata da como españoles o que están en la "
        "categoría de gastronomía de una provincia en la Wikipedia en español, con lo que registra que llevan "
        "(«hecho de material», P186), las clases, materiales y taxones de cada ingrediente (P279, P1582, P171), el "
        "número del registro de la UE de las denominaciones (P9854) y la clase de alimento de cada uno. Lo editan "
        "voluntarios: muchos platos no registran ningún ingrediente y otros solo una parte.",
        "used_for": ["Juego «Tres ciudades»: recetario"],
    },
    "boe_lrbrl": {
        "title": "Ley 7/1985, Reguladora de las Bases del Régimen Local, art. 26.1: servicios mínimos de los "
        "municipios según su población (texto consolidado del BOE, API de datos abiertos)",
        "license": "Leyes: sin derechos de autor (art. 13 de la Ley de Propiedad Intelectual); reutilización del BOE "
        "citando la fuente",
        "description": "Los servicios que todo municipio debe prestar (art. 26.1 a) y los que añade por encima de 5000, "
        "20.000 y 50.000 habitantes (b a d), en la redacción vigente, leídos del texto consolidado del BOE. El juego "
        "«Tres ciudades» toma los tres cortes como rangos de una ciudad y los servicios de cada párrafo como lo que "
        "suma cada rango.",
        "used_for": ["Juego «Tres ciudades»: rangos"],
    },
    "wikidata_hermanamientos": {
        "title": "Wikidata: hermanamientos de los municipios españoles (P190)",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Cada hermanamiento («entidad administrativa hermanada», P190) anotado en la ficha de un municipio "
        "español (código INE, P772) o en la de la otra ciudad, con sus fechas de inicio y fin (P580, P582), y el nombre, "
        "la posición (P625) y el país (P17) de cada ciudad hermanada. La propiedad P190 mezcla hermanamientos oficiales "
        "con acuerdos de amistad o cooperación, y los voluntarios solo los han anotado para una parte de los municipios.",
        "used_for": ["Lente Hermanados"],
    },
    "bandera_azul": {
        "title": "Playas con Bandera Azul 2026-2027 (ADEAC)",
        "publisher": "ADEAC (Asociación de Educación Ambiental y del Consumidor), programa Bandera Azul",
        "license": "© ADEAC; la lista de playas galardonadas se cita tal como se publica",
        "description": "Todas las playas españolas con Bandera Azul para 2026-2027, por municipio, según la lista en "
        "PDF de ADEAC (leída a pipeline/sources/es/data/bandera_azul_2026.csv; el número por comunidad coincide con el "
        "de ADEAC).",
        "used_for": ["Lente de Bandera Azul", "Panel «¿Dónde te mudarías?»"],
    },
    "imserso_termalismo": {
        "title": f"Programa de Termalismo del Imserso {IMSERSO.YEAR}: balnearios participantes ({IMSERSO.BOE_ID}, "
        "anexo III)",
        "publisher": "Instituto de Mayores y Servicios Sociales (Imserso), en el Boletín Oficial del Estado",
        "license": "Condiciones de reutilización del BOE (licencia tipo, Resolución de 27 de junio de 2024): "
        "reutilización citando la fuente; el BOE no avala este mapa",
        "description": f"El anexo III de la convocatoria de {num(IMSERSO.PLACES)} plazas del Programa de Termalismo del "
        f"Imserso para {IMSERSO.YEAR} (Resolución de {date_text(IMSERSO.RESOLVED)['es']}, BOE de "
        f"{date_text(IMSERSO.PUBLISHED)['es']}): los balnearios con plazas, por "
        "comunidad, provincia y localidad, los tratamientos de cada uno (dos códigos de la leyenda: reumatológico, "
        "respiratorio, digestivo, renal y vías urinarias, dermatológico, nervios), el precio por persona del turno de "
        "diez días (nueve noches, pensión completa) en cada mes de febrero a diciembre, los meses con turnos "
        f"programados y el acercamiento gratuito. El Imserso pone {num(IMSERSO.IMSERSO_PER_PLACE[0], 2)} o "
        f"{num(IMSERSO.IMSERSO_PER_PLACE[1], 2)} euros por plaza según el mes. Solo entran balnearios con manantiales de "
        "agua mineromedicinal declarados de utilidad pública (Orden SSI/1688/2015, art. 1.2), y la convocatoria deja "
        f"entrar a otros durante {IMSERSO.YEAR}.",
        "used_for": ["Lente de balnearios del Imserso"],
    },
    "serpavi": {
        "title": "Sistema Estatal de Referencia del Precio del Alquiler de Vivienda (SERPAVI), 2011-2024",
        "publisher": "Ministerio de Vivienda y Agenda Urbana (con la Agencia Tributaria y la Dirección General del Catastro)",
        "license": _REUSE,
        "description": "Alquileres declarados en el IRPF por viviendas habituales (sin los arrendamientos entre "
        "parientes), cruzados con el Catastro: número de viviendas alquiladas y alquiler mensual mediano de la vivienda "
        "entera, por separado para pisos (vivienda colectiva) y casas (unifamiliar), por provincia y municipio. Los "
        "municipios con pocos contratos no tienen cifra. Un lugar junta sus pisos y sus casas, y un área urbana sus "
        "municipios con cifra, en la media de esas medianas ponderada por viviendas alquiladas: se aproxima a la "
        "mediana del conjunto, no es la mediana exacta. España junta así sus provincias. Es la renta que declara el "
        "arrendador; la del mapa de EE. UU. es el alquiler bruto, con suministros, que declara el inquilino.",
        "used_for": ["Alquiler mensual de áreas urbanas, provincias y España", "Alquiler ÷ renta",
                     "Panel «¿Dónde te mudarías?»"],
    },
    "catastro_municipios": {
        "title": f"Estadística catastral por municipio, urbana y rústica, {CATASTRO_YEAR} (Dirección General del Catastro)",
        "publisher": "Dirección General del Catastro (Ministerio de Hacienda)",
        "license": "Se autoriza la reproducción total o parcial de los contenidos del Portal, siempre que se cite "
        "expresamente su origen (Catastro, aviso legal)",
        "description": "Por municipio de régimen común: año de la última valoración, inmuebles urbanos, valor "
        "catastral (suelo y construcción), superficie de suelo urbano, inmuebles urbanos y su valor en cada uno de los "
        "trece usos, y superficie y valor rústicos, a 31 de diciembre del año anterior. Los territorios forales (Álava, Gipuzkoa, Bizkaia, Navarra) llevan su propio catastro y no "
        "están. Oza-Cesuras y Cerdedo-Cotobade, fusionados, vienen aún con los códigos de sus municipios de antes y se "
        "suman.",
        "used_for": ["Lentes de valor del suelo, antigüedad del valor catastral y valor de la tierra rústica",
                     "Consejero de Prosperidad", "Lente Residencial, comercial, industrial",
                     "«¿Dónde te mudarías?»: criterio de comercio"],
    },
    "mivau_precio_suelo": {
        "title": "Precio del suelo urbano vendido, por provincia y trimestre (Ministerio de Vivienda, Estadística de "
        "Precios de Suelo)",
        "publisher": "Ministerio de Vivienda y Agenda Urbana (boletín estadístico del Ministerio de Transportes)",
        "license": _REUSE + ", con la fecha de la última actualización",
        "description": "Precio medio por m² del suelo urbano vendido cada trimestre y número de ventas, por provincia, "
        "estimado con los datos de los Registradores. Son solares vendidos, no todo el suelo urbano; no se lee ninguna "
        "cifra municipal.",
        "used_for": ["Consejero de Prosperidad: precio del suelo urbano por provincia"],
    },
    "siu_clases_suelo": {
        "title": "Clases de suelo del planeamiento, por municipio (Ministerio de Vivienda, Sistema de Información "
        "Urbana)",
        "publisher": "Ministerio de Vivienda y Agenda Urbana, Dirección General de Vivienda y Suelo (Sistema de "
        "Información Urbana)",
        "license": "CC BY 4.0, citando «© Dir. Gral. Arquitectura, Vivienda y Suelo - Ministerio de Fomento»",
        "description": "Las clases de suelo del plan general de cada municipio como polígonos (urbano, urbanizable, no "
        "urbanizable, sistemas generales), las proporciones, la figura de planeamiento y la fecha de actualización de "
        "cada municipio, y la figura vigente en todos los municipios. 5.951 de 8.132 municipios tienen mapa; los demás "
        "no tienen planeamiento general o el SIU no lo ha digitalizado.",
        "used_for": ["Lentes de suelo urbano, suelo urbanizable y antigüedad del planeamiento",
                     "Consejero de la tierra: clasificación del suelo"],
    },
    "simo_aceite": {
        "title": "Situación de mercado del sector del aceite de oliva, informe final de la campaña 2024/25",
        "publisher": "Ministerio de Agricultura, Pesca y Alimentación (MAPA), SIMO",
        "license": "Aviso del propio fichero: «Esta información puede ser utilizada en parte o en su integridad, sin "
        "necesidad de autorización expresa, siempre que se cite la fuente»",
        "description": "Las almazaras de cada provincia y el aceite que hicieron en la campaña (octubre a septiembre), "
        "las envasadoras que envían datos y el balance de España de producción, consumo y exportación, de las "
        "declaraciones mensuales de cada instalación al Sistema de Información de los Mercados Oleícolas. Algunas "
        "provincias van juntas («TODAS», «OTRAS»); una provincia sin fila no tiene almazara registrada.",
        "used_for": ["Lente del olivo a la botella", "Consejero de Comercio", "Almazara de Unciv"],
    },
    "aeat_comercio_exterior_territorial": {
        "title": "Estadísticas de comercio exterior, datos mensuales territoriales en euros (céntimos): aceite de oliva "
        "exportado por provincia de origen",
        "publisher": "Agencia Estatal de Administración Tributaria (AEAT)",
        "license": "Condiciones de la AEAT («Utilización de la información contenida en la web de la AEAT»): "
        "cualquier fin, citando la fuente y la fecha de su última actualización, sin cambiar su sentido",
        "description": "Las declaraciones de aduanas de las mercancías que salen de España, socios de la UE incluidos, "
        "por provincia de origen: las toneladas y los euros de aceite de oliva (NC 1509) y, aparte, de aceite de orujo "
        "(NC 1510) en los doce meses de una campaña del aceite. La provincia de origen es donde la mercancía se obtuvo, "
        "elaboró o transformó o, si no consta, donde se comercializó o desde donde salió (nota metodológica de comercio "
        "exterior de la Agencia Tributaria; para la UE, Intrastat, BOE-A-2022-1361, 4.1.2.3), así que el aceite "
        "envasado o refinado en otra provincia cuenta allí; las ventas dentro de España no están en estas cifras.",
        "used_for": ["Lente del olivo a la botella", "Consejero de Comercio"],
    },
    "miteco_escasez": {
        "title": "Escenarios mensuales de escasez de las Unidades Territoriales de Escasez y sus polígonos",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (Observatorio Nacional de la "
        "Sequía; Dirección General del Agua; polígonos servidos por EMGRISA)",
        "license": "Informes: información del sector público, reutilizable citando la fuente y conservando la fecha de "
        "actualización (Ley 37/2007, RD 1495/2011 art. 7; aviso legal del MITECO). Polígonos: capa de la Dirección "
        "General del Agua que sirve EMGRISA en ArcGIS Online, sin licencia escrita, reutilizada como información del "
        "sector público de la AGE con las mismas condiciones, citando al MITECO y a EMGRISA (DECISIONS F159). El "
        "MITECO no avala este mapa",
        "description": "El escenario de escasez (Normalidad, Prealerta, Alerta, Emergencia) y el índice de estado de "
        "cada Unidad Territorial de Escasez de las demarcaciones intercomunitarias, mes a mes desde enero de 2019, "
        "leídos del color de las celdas del Anexo 3 de los informes mensuales de seguimiento de la sequía y la escasez "
        "(un informe al año, cada uno con doce meses) y comprobados con los recuentos que da el texto de cada informe. "
        "Las unidades van sobre los polígonos de los planes de sequía de 2018 de la Dirección General del Agua; las de "
        "los planes de 2026 se emparejan con ellos como las empareja el informe de octubre de 2026. Las demarcaciones "
        "intracomunitarias (Galicia-Costa, las cuencas internas de Cataluña y del País Vasco, las tres andaluzas), "
        "Baleares y Canarias tienen sus propios planes y no están en estos informes.",
        "used_for": ["Lente de escasez de agua", "Consejero de la tierra: unidades en emergencia y en alerta",
                     "Novedades", "Mod de Unciv: el evento de la sequía"],
    },
    "inpro_rogativas": {
        "title": "INPRO, base de datos internacional de rogativas pro pluvia (rogativas por lluvia fechadas, 1333-1949)",
        "publisher": "F. Domínguez-Castro y otros (Universidad de Zaragoza, CSIC y otros centros), en figshare",
        "license": "CC0 1.0 (datos); artículo CC BY 4.0",
        "description": "3536 registros de rogativas pro pluvia (oraciones públicas para pedir lluvia) que los "
        "historiadores han encontrado en archivos de pueblos y ciudades de 11 países de Europa, América y Filipinas: "
        "el año (y la estación, el mes o el día cuando se saben), el lugar, sus coordenadas, el tipo de fuente y su "
        "fiabilidad (Domínguez-Castro y otros, Scientific Data 8, "
        "186, 2021). Los registros dicen cuándo se hizo una rogativa, no si llovió después; cuántas tiene cada lugar "
        "depende de qué archivos se han estudiado.",
        "used_for": ["Mod de Unciv: la línea de la Civilopedia de la rogativa en la sequía, la página de jugar y el "
                     "README"],
    },
    "miteco_calidad_zonal": {
        "title": "Continuidad del suministro eléctrico: TIEPI y NIEPI por provincia, zona y causa (MITECO, GECOS)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico, Subdirección General de Energía "
        "Eléctrica",
        "license": "Datos que el Ministerio ofrece para su libre descarga en el marco de la reutilización de la "
        "información del sector público; reutilizables citando la fuente (Ley 37/2007, RD 1495/2011 art. 7; aviso legal "
        "del MITECO). El MITECO no avala este mapa",
        "description": "El TIEPI (horas) y el NIEPI (número de cortes) de cada provincia y zona (urbana, semiurbana, "
        "rural concentrada, rural dispersa) cada año desde 2003, por causa (programadas: transporte, distribución; "
        "imprevistas: generación, transporte, terceros, fuerza mayor, propias), con todas las distribuidoras juntas, y "
        "España por año y zona. Se miden sobre la potencia instalada en media tensión y cuentan los cortes de más de "
        "tres minutos (Orden ECO/797/2002). La aplicación CEL que enlaza el Ministerio se trasladó a GECOS, cuyas "
        "páginas públicas son las que se leen.",
        "used_for": ["Lente de cortes de luz", "Consejero de energía: cortes de luz",
                     "Mod de Unciv: el evento del apagón"],
    },
    "sica_ruido": {
        "title": "Mapas estratégicos de ruido, 4.ª fase: isófonas de noche (Lnight) y personas expuestas (MITECO, SICA)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (Sistema de Información sobre "
        "Contaminación Acústica, SICA), con los mapas de cada administración competente: ayuntamientos, comunidades, "
        "diputaciones, el Ministerio de Transportes, Adif y los operadores ferroviarios",
        "license": "Información del sector público, reutilizable citando la fuente (Ley 37/2007, RD 1495/2011 art. 7; "
        "aviso legal del MITECO), publicada según la Ley 37/2003 del Ruido, el RD 1513/2005 y la Ley 27/2006. Solo se "
        "publican las partes de cada hexágono y las cifras oficiales, nunca las isófonas. El MITECO no avala este mapa",
        "description": "Los mapas estratégicos de ruido de la 4.ª fase que España entregó a la Comisión Europea (GeoPackage "
        "del esquema DF4_8 de la Agencia Europea de Medio Ambiente): las isófonas de noche en tramos de 5 dB de cada "
        "aglomeración, gran carretera, gran vía de tren y gran aeropuerto con mapa, y la cifra oficial de personas que "
        "viven en cada tramo, por aglomeración y por tramo, línea o aeropuerto. Más las listas de SICA de las unidades y "
        "de las administraciones que informan de cada tipo de mapa.",
        "used_for": ["Lente y panel del ruido de noche"],
    },
    "miteco_masas_subterraneas": {
        "title": "Estado de las masas de agua subterránea, planes hidrológicos 2022-2027 (shapefile y tabla WISE)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (Dirección General del Agua)",
        "license": "CC BY 4.0, citando «© Ministerio para la Transición Ecológica y el Reto Demográfico»",
        "description": "Las 804 masas de agua subterránea de los planes hidrológicos del tercer ciclo (2022-2027): "
        "polígonos a escala 1:25.000 con el estado cuantitativo y químico de cada masa, el año o periodo evaluado, la "
        "confianza y el plazo del plan para el buen estado, según la capa del Ministerio del 15 de junio de 2025; "
        "comprobadas masa a masa con la tabla del Ministerio de los mismos estados para el informe WISE de la UE. El "
        "estado cuantitativo es malo cuando la extracción a largo plazo supera el recurso disponible, daña los ríos y "
        "humedales ligados a la masa o deja entrar agua salada; el químico, cuando el agua incumple las normas de "
        "calidad o tiene intrusión salina o de otro tipo (RD 907/2007, art. 3). El shapefile se descarga a mano, "
        "porque el enlace del Ministerio pide un reto en el navegador. Fuente: © Ministerio para la Transición "
        "Ecológica y el Reto Demográfico.",
        "used_for": ["Lente de agua subterránea",
                     "Consejero de la tierra: masas de agua subterránea en mal estado por demarcación"],
    },
    "mivau_valor_tasado": {
        "title": "Valor tasado de la vivienda libre por m², por provincia (Ministerio de Vivienda, VDP006)",
        "publisher": "Ministerio de Vivienda y Agenda Urbana",
        "license": _REUSE,
        "description": "Valor medio por m² construido de las viviendas libres según las tasaciones que las sociedades "
        "tasadoras hacen cada trimestre, por provincia. Las comunidades de una sola provincia (Madrid, Asturias, Navarra, "
        "Murcia, Cantabria, La Rioja, Baleares) vienen como fila de comunidad. La serie municipal solo se publica en un "
        "XLS que hoy no se puede descargar, así que todo hexágono lleva el valor de su provincia.",
        "used_for": ["Lente de valor de la vivienda (€/m², por provincia)", "Novedades"],
    },
    "cobertura_banda_ancha": {
        "title": "Cobertura de banda ancha en España 2021-2025 por municipio, provincia, comunidad autónoma y España",
        "license": _REUSE,
        "description": "Proporción de los hogares a los que pueden dar servicio las redes fijas y móviles, por tecnología "
        "y por velocidad en condiciones de máxima demanda, en junio de cada año, a partir de la cobertura que los "
        "operadores declaran al ministerio, situada por parcela catastral (hogares del Censo 2021 del INE). El mapa toma "
        "la cobertura de 100 Mbps o más de cada municipio. Mide hasta dónde llega una red, no quién la contrata.",
        "used_for": ["Lente de banda ancha", "Novedades"],
    },
    "ine_apellidos": {
        "title": "Apellidos y nombres más frecuentes: los primeros apellidos más frecuentes de España y de cada "
        "provincia de residencia, y todos los apellidos de 20 personas o más",
        "license": _INE_LICENCE,
        "description": "Del Censo anual de población a 1 de enero: los 100 primeros apellidos más frecuentes de España, "
        "los 50 más frecuentes de cada provincia de residencia con cuántos lo llevan y su ‰ de los residentes de la "
        "provincia, y todos los apellidos que llevan como primero al menos 20 personas, con cuántas lo llevan de "
        "primero, de segundo y de ambos. El INE escribe los apellidos en mayúsculas y sin tildes (conserva la Ñ, la Ç, "
        "el apóstrofo y el punto volado de NEL·LO) y cuenta las partículas como parte del apellido: DE LA TORRE no es "
        "TORRE. Por provincia solo publica esos 50; la tabla de un apellido cualquiera por provincia está en su "
        "aplicación de consulta, que el panel enlaza.",
        "used_for": ["Lente del apellido más frecuente", "Lente de los diez apellidos", "Lente y panel de tu apellido",
                     "Juego diario: el apellido más característico de la provincia"],
    },
    "ine_nombres_nacidos": {
        "title": "Nacimientos según el nombre del nacido: los 100 nombres más puestos a los niños y a las niñas en "
        "España y los 10 de cada comunidad, cada año desde 2000",
        "license": _INE_LICENCE,
        "description": "De la Estadística de nacimientos: cada año, los 100 nombres más frecuentes de los niños y de las "
        "niñas nacidos en España, los 10 de cada comunidad y ciudad autónoma, y los nacimientos de cada sexo. El INE no "
        "publica nada más fino que la comunidad. Nombres en mayúsculas y sin tildes; los compuestos, sin sus "
        "partículas. Algunos totales y listas de comunidades traen erratas del INE: se dejan como se publicaron y se "
        "listan.",
        "used_for": ["Lente de nombres de bebés y panel de nombres", "Mod de Unciv: nombres de los espías",
                     "Novedades"],
    },
    "ine_nombres_decada": {
        "title": "Nombres más frecuentes por fecha de nacimiento: los nombres de los residentes en España por periodo "
        "de nacimiento, en España y por provincia de nacimiento",
        "license": _INE_LICENCE,
        "description": "Del Censo anual de población a 1 de enero: los 50 nombres más frecuentes de los hombres y de "
        "las mujeres que viven en España, por periodo de nacimiento (antes de 1930, cada década y 2020-2024), y los 20 "
        "de los nacidos en cada provincia y de los nacidos en el extranjero, con su frecuencia y su ‰. Son las personas "
        "vivas y empadronadas en esa fecha, no los nacidos de entonces. El INE no publica los nombres de menos de 5 "
        "personas.",
        "used_for": ["Lente de nombres por década y panel de nombres", "Juego «¿De qué década?»"],
    },
    "ine_censo_lugar_trabajo": {
        "title": "Censo anual de población: ocupados por lugar de trabajo (tablas 69968 y 69987)",
        "license": _INE_LICENCE,
        "description": "Ocupados de 16 años o más según dónde trabajan respecto a dónde viven (el mismo municipio, otro "
        "de la provincia, otra provincia de la comunidad, otra comunidad, o sin información), del Censo anual de "
        "población que el INE elabora con registros administrativos: España y cada provincia (tabla 69968) y las "
        "capitales de provincia y ciudades principales (151 municipios, tabla 69987). El resto de cada provincia es la "
        "provincia menos esas ciudades. Es dónde se trabaja, no cuánto se tarda: el INE no publica el tiempo de "
        "desplazamiento por municipio.",
        "used_for": ["Lente de los que trabajan fuera de su municipio"],
    },
    "ine_ecv_bienestar": {
        "title": "Satisfacción con la vida y confianza en los demás por comunidad autónoma (Encuesta de Condiciones de "
        "Vida, tablas 74726 y 74606, y microdatos de la ECV)",
        "license": _INE_LICENCE,
        "description": "Proporción de residentes de 16 años o más que puntúan de 7 a 10, en una escala de 0 a 10, su "
        "satisfacción global con su vida (variable PW010 de la ECV, tabla 74726) y su confianza en la mayoría de la "
        "gente (PW191, tabla 74606), por comunidad autónoma, la serie anual desde 2021. Los microdatos públicos del "
        "mismo año (datos_2025.zip: el fichero de hogares, con la región NUTS 2, y el de personas, con el factor de "
        "elevación y las dos respuestas) dan la muestra de cada comunidad y un error típico calculado aquí, con los "
        "hogares como conglomerados; el fichero no trae estratos ni secciones censales, así que es un mínimo. Las "
        "proporciones de los microdatos deben coincidir con las tablas a 0,1 puntos.",
        "used_for": ["Lente de satisfacción con la vida", "Lente de confianza en los demás",
                     "Unciv: el rasgo de bienestar"],
    },
    "ine_eet": {
        "title": "Qué hace la gente a cada hora del día, por comunidad autónoma (Encuesta de Empleo del Tiempo "
        "2009-2010, microdatos y tablas 3.1, 7.1a y 08005)",
        "license": _INE_LICENCE,
        "description": "Los diarios de 19.295 personas de 10 años o más (2009-2010), cada una un día en 144 franjas de "
        "diez minutos con la hora del reloj de su casa, de los microdatos públicos del INE (DHOGAR y DIARIO2). De ellos, "
        "para cada comunidad autónoma (Ceuta y Melilla juntas, como las agrupa el INE), la proporción de gente que "
        "duerme, come, trabaja o ve la tele en cada franja, en un día medio, de lunes a jueves y de viernes a domingo, "
        "con el estimador del propio INE; todas las celdas de los ritmos nacionales (tabla 3.1) y de la participación "
        "por comunidad (tabla 7.1a) deben salir con el decimal publicado. Errores típicos con los hogares como "
        "conglomerados, multiplicados por la raíz de un efecto de diseño sacado de los errores del propio INE (tabla "
        "08005). También la hora media de la comida del mediodía por comunidad y estación.",
        "used_for": ["Lente y panel «Un día en España»", "Vista «La comida y el sol»",
                     "Consejeros: la comida y el reloj"],
    },
    "ine_esperanza_vida": {
        "title": "Esperanza de vida al nacer y a los 65 años por provincia, municipio y comunidad autónoma "
        "(Indicadores Demográficos Básicos, tablas 1485, 30687, 1486, 30688, 1415 y 1449)",
        "license": _INE_LICENCE,
        "description": "Esperanza de vida al nacer, ambos sexos, de cada provincia (tabla 1485) y de los municipios para "
        "los que el INE la calcula (unos 150 grandes, tabla 30687); esperanza de vida a los 65 años, ambos sexos, "
        "hombres y mujeres, de cada provincia (tabla 1486), de esos mismos municipios (tabla 30688), de España (tabla "
        "1415) y de las comunidades autónomas (tabla 1449). El INE las calcula a partir de las defunciones (Movimiento "
        "Natural de la Población) y la población. El mapa toma el último año que comparten las tablas de provincias y "
        "de municipios; las comunidades, su último año.",
        "used_for": ["Lente de esperanza de vida", "Lente de esperanza de vida a los 65", "Zonas de longevidad",
                     "Unciv: el rasgo de longevidad"],
    },
    "ine_matrimonios": {
        "title": "Matrimonios por provincia y principales municipios de residencia, mes y forma de celebración (MNP, "
        "tablas 77172 y 37645)",
        "license": _INE_LICENCE,
        "description": "Matrimonios de cada año según dónde vive la pareja, civiles o religiosos (las tablas del INE no "
        "separan los católicos de los de otras confesiones), de España y cada provincia (tabla 77172, también mes a mes) "
        "y de los principales municipios de residencia (unos 150, tabla 37645), del Movimiento Natural de la Población. "
        "El resto de cada provincia es la provincia menos esos municipios.",
        "used_for": ["Lente de bodas religiosas", "Bodas del mes"],
    },
    "ine_vida": {
        "title": "Tasas de primo-nupcialidad, fecundidad y mortalidad por provincia, sexo y edad (Indicadores "
        "Demográficos Básicos, tablas 1469, 1463, 1464, 1466, 1478, 1581, 1481 y 1522; tablas de mortalidad "
        "provinciales 27152 y 27155)",
        "license": _INE_LICENCE,
        "description": "De cada provincia, año desde 1975 y edad: tasas de primo-nupcialidad por sexo (1469), tasas de "
        "fecundidad por orden de nacimiento (1466, el cuarto junto con los siguientes) y las tablas de mortalidad "
        "abreviadas por sexo (27152 de 1975 a 1990, 27155 desde 1991), con los indicadores que el INE calcula con "
        "ellas: edad media al primer matrimonio (1464), indicador coyuntural de primo-nupcialidad (1463), hijos por "
        "mujer (1478) y edad media a la maternidad (1581) por orden, nacimientos de madre no casada (1481), proporción "
        "de masculinidad al nacer (1522) y esperanza de vida al nacer. Se comprueba que las tasas por edad suman los "
        "indicadores del propio INE.",
        "used_for": ["Juego: «Una vida»"],
    },
    "ine_migraciones": {
        "title": "Estadística de Migraciones y Cambios de Residencia (EMCR): migraciones entre provincias (tabla 69742) y "
        "saldos migratorios por municipio (69767) y por provincia y nacionalidad (69764)",
        "license": _INE_LICENCE,
        "description": "La estadística del INE de migraciones y cambios de residencia, hecha con las altas y bajas por "
        "cambio de domicilio del Padrón desde 2021: cuántas personas se mudaron de cada provincia a cada otra en un "
        "año, y el saldo (llegadas menos salidas) de cada municipio y provincia con el resto de España (interior) y con "
        "otros países (exterior), el de las provincias por nacionalidad española o extranjera. El mapa usa el último "
        "año de las tres tablas. La Estadística de Migraciones anterior (2008-2021) cuenta de otra manera y no se une "
        "a esta.",
        "used_for": ["Lentes de migraciones (interior, exterior y entre provincias)"],
    },
    "effis_incendios": {
        "title": "Superficies quemadas en España, 2016-2025, del EFFIS (Servicio de Gestión de Emergencias de Copernicus)",
        "publisher": "Comisión Europea, Centro Común de Investigación: Sistema Europeo de Información sobre Incendios "
        "Forestales (EFFIS), Servicio de Gestión de Emergencias de Copernicus",
        "license": "CC BY 4.0 (política de reutilización de la Comisión Europea), citando EFFIS / Copernicus EMS",
        "description": "Los perímetros de los incendios que el EFFIS cartografió en España cada temporada con imágenes de "
        "satélite (MODIS y Sentinel-2), de unas 30 ha o más, con su superficie. El mapa suma lo quemado en las diez "
        "últimas temporadas completas en cada hexágono: la superficie de cada incendio se reparte entre los hexágonos "
        "que cubre su perímetro. La estadística oficial española (EGIF, del Ministerio para la Transición Ecológica) "
        "cuenta todos los incendios, también los pequeños, pero no tiene descarga por municipio.",
        "used_for": ["Lente de incendios", "Temporada de incendios en Unciv", "Después del incendio en Unciv",
                     "Novedades", "Grandes incendios día a día", "Lente «Repoblado por cada 100 ha quemadas»"],
    },
    "miteco_repoblaciones": {
        "title": "Anuario de Estadística Forestal 2016-2024: repoblaciones forestales y reposición de marras por "
        "provincia (Ministerio para la Transición Ecológica y el Reto Demográfico)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        "license": "Información del sector público, reutilizable citando la fuente y conservando su fecha de "
        "actualización (Ley 37/2007; aviso legal del MITECO)",
        "description": "Las hectáreas repobladas cada año en cada provincia, como las comunidades autónomas las "
        "comunican a la Estadística anual de proyectos y actuaciones forestales del Ministerio: repoblación productora "
        "y protectora, cada una como primera repoblación (sobre suelo sin árboles) o segunda (donde ya había bosque), "
        "la forestación de tierras agrícolas y la reposición de marras. Un libro por año, de 2016 a 2024. Una provincia "
        "sin fila, o con la fila vacía, no tiene cifra ese año; nunca se rellena.",
        "used_for": ["Después del incendio en Unciv", "Lente «Repoblado por cada 100 ha quemadas»",
                     "Mejora «Repoblar el monte» en Unciv"],
    },
    "nasa_firms_viirs": {
        "title": "Focos activos de NASA FIRMS, VIIRS 375 m (Suomi NPP y NOAA-20), España, 2016-2025",
        "publisher": "NASA: Fire Information for Resource Management System (FIRMS), Earth Science Data and Information "
        "System (ESDIS); productos de fuego activo VIIRS VNP14IMG v002 (Suomi NPP, doi:10.5067/VIIRS/VNP14IMG.002) y "
        "VJ114IMG v002 (NOAA-20, doi:10.5067/VIIRS/VJ114IMG.002), algoritmo de Schroeder "
        "et al. 2014 (doi:10.1016/j.rse.2013.12.008)",
        "license": "Datos de la NASA de uso libre y abierto, sin garantías (https://www.earthdata.nasa.gov/data/tools/firms). "
        "We acknowledge the use of data and/or imagery from NASA's Fire Information for Resource Management System "
        "(FIRMS) (https://earthdata.nasa.gov/firms), part of NASA's Earth Science Data and Information System (ESDIS).",
        "description": "Todos los focos de fuego activo que los instrumentos VIIRS de Suomi NPP (desde 2016) y NOAA-20 "
        "(desde 2018) vieron sobre España, de los ficheros anuales por país de FIRMS (procesamiento estándar): el centro "
        "de cada píxel de 375 m con fuego al pasar el satélite. Solo se guardan los que FIRMS da como incendio de "
        "vegetación. Un foco es un punto caliente, no el frente del incendio ni la superficie quemada; nubes y humo "
        "ocultan fuego, y entre pasada y pasada hay horas.",
        "used_for": ["Grandes incendios día a día"],
    },
    "balance_criminalidad": {
        "title": "Balance de Criminalidad, cuarto trimestre (enero a diciembre): infracciones penales conocidas por "
        "tipo, de provincias, islas y municipios de más de 20.000 habitantes",
        "license": _REUSE,
        "description": "Infracciones penales que conocen la Policía Nacional, la Guardia Civil, los Mossos d'Esquadra, la "
        "Ertzaintza, la Policía Foral de Navarra y las policías locales que informan al Sistema Estadístico de "
        "Criminalidad, por denuncia o por actuación policial, en trece tipos (homicidios, intentos de homicidio, "
        "lesiones, secuestros, delitos sexuales, robos con violencia, robos con fuerza, hurtos, sustracciones de "
        "vehículos, tráfico de drogas, estafas informáticas, otros ciberdelitos, el resto) y en total. España, cada provincia y las cometidas en el "
        "extranjero (una tabla), cada isla y cada municipio de más de 20.000 habitantes (la otra). El resto de cada "
        "provincia o isla es la provincia o la isla menos sus municipios de la lista.",
        "used_for": ["Lente de criminalidad (infracciones penales conocidas por 1.000 habitantes)",
                     "Lente del delito que más destaca sobre la tasa de España"],
    },
    "bdn_especies": {
        "title": "Distribución de especies y de aves reproductoras en España, 2013-2018 (informes del artículo 17 de la "
        "Directiva de Hábitats y del artículo 12 de la Directiva de Aves, cuadrícula de 10 km)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO): Banco de Datos de la "
        "Naturaleza, Inventario Español del Patrimonio Natural y de la Biodiversidad",
        "license": _REUSE,
        "description": "Las cuadrículas de 10 km de la red de referencia europea (ETRS89-LAEA) donde España notificó cada "
        "especie de la Directiva de Hábitats y cada ave reproductora de la Directiva de Aves en sus informes sexenales a "
        "la UE. El mapa lee las del lince ibérico, el oso pardo, el lobo, el águila imperial ibérica y el "
        "quebrantahuesos: cada hexágono muestra qué parte de su superficie cae en ellas. El zip del artículo 17 se "
        f"enlaza desde la página de arriba; el del artículo 12, desde {ART12_PAGE}.",
        "used_for": ["Lentes de fauna"],
    },
    "miteco_censos_fauna": {
        "title": "Censos nacionales del lince ibérico (2025) y del lobo (2021-2024)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), con las comunidades "
        "autónomas",
        "license": _REUSE,
        "description": "El censo de lince ibérico de 2025 (España y Portugal) y el censo de lobo de 2021-2024 (manadas, y "
        "cuadrículas de 10 km con presencia en 2019-2024), en PDF, enlazados desde la página de mamíferos del "
        f"Inventario Español de Especies Terrestres; los resultados del lobo tienen además su propia página ({WOLF_PAGE}). "
        "El mapa cita sus totales y las comunidades que nombran junto a las "
        "cuadrículas de 2013-2018 de las lentes de fauna, que son anteriores.",
        "used_for": ["Lentes de fauna (lince y lobo)"],
    },
    "miteco_caza": {
        "title": f"Estadística Anual de Caza: capturas y sueltas por provincia (Anuario de Estadística Forestal "
        f"{CAZA_YEAR})",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), con las cifras de las "
        "comunidades autónomas",
        "license": _REUSE,
        "description": f"Los animales cazados y soltados en cada provincia, por especie, en el libro de caza del Anuario "
        f"de Estadística Forestal {CAZA_YEAR} (enlazado desde {CAZA_DETAIL_PAGE}); y las estrategias del lince (2024) y "
        "del lobo (2022) y la metodología de la estadística, que el mapa cita sobre lo que comen el lince y el lobo, "
        "sobre las cifras de caza como índices indirectos de las presas y sobre qué es una captura.",
        "used_for": ["Lentes de caza (conejo, corzo, jabalí)", "Panel «Cazador y presa»", "Recurso Ciervos de Unciv"],
    },
    "bdn_ieet": {
        "title": "Inventario Español de Especies Terrestres: cuadrículas UTM de 10 km del Atlas de los Mamíferos "
        "Terrestres (2007)",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO): Banco de Datos de la "
        "Naturaleza, Inventario Español del Patrimonio Natural y de la Biodiversidad",
        "license": _REUSE,
        "description": "La base de datos del Inventario Español de Especies Terrestres (edición de 2015), con las "
        "cuadrículas UTM de 10 km donde se registró cada especie, y la malla UTM de 10 km de la Península, Baleares, "
        "Ceuta y Melilla y la de Canarias. El mapa lee el conejo, el corzo, el jabalí y el ciervo, todos registrados por "
        "el Atlas de los Mamíferos Terrestres de España (2007).",
        "used_for": ["Panel «Cazador y presa» (dónde viven el conejo, el corzo y el jabalí)", "Recurso Ciervos de Unciv"],
    },
    "aemet_normales_provincias": {
        "title": "Valores normales 1991-2020 por provincia (AEMET, Estadística de Vigilancia del Clima)",
        "license": _AEMET,
        "description": "Las normales mensuales 1991-2020 de AEMET de temperatura media, media de las máximas, media de "
        "las mínimas y precipitación de cada provincia, Ceuta, Melilla y la España peninsular: AEMET interpola los datos "
        "de sus estaciones a una rejilla y la promedia en cada región.",
        "used_for": ["Clima del mes (diagrama de la provincia, barras de los meses, hexágonos sin rejilla)"],
    },
    "aemet_rocio": {
        "title": "Rejilla diaria ROCIO de temperatura y precipitación (AEMET), medias 1991-2020",
        "license": _AEMET,
        "description": "Las rejillas diarias de AEMET de temperatura máxima y mínima (ROCIO_IBEB v1) y precipitación "
        "(v2), cada 0,05° en la península y Baleares, y ROCIO+_CAN cada 0,025° en Canarias, promediadas por spainciv en "
        "cada punto y mes de 1991 a 2020: media de las máximas y de las mínimas, lluvia media del mes, días de media con "
        "la mínima a 0 °C o menos, días de media con la mínima por encima de 20 °C y días de media con 1 mm de "
        "precipitación o más. Método: Nota técnica 24 de AEMET (Peral, Navascués y Ramos, 2017) y Amblar y otros "
        "(2020).",
        "used_for": ["Clima del mes (temperatura, lluvia, días de helada, noches tropicales)",
                     "Panel «¿Dónde te mudarías?»", "Lente «Paraguas sí o no»"],
    },
    "aemet_avisos": {
        "title": "Archivo de avisos Meteoalerta (AEMET OpenData, CAP), desde el 18 de junio de 2018",
        "license": _AEMET,
        "description": "Todos los boletines de avisos Meteoalerta que AEMET archiva desde el 18 de junio de 2018, en CAP "
        "1.2: para cada zona de avisos y fenómeno, el nivel (verde, amarillo, naranja o rojo) y cuándo está en vigor. Son "
        "avisos emitidos, no fenómenos ocurridos; cada zona tiene sus propios umbrales (Plan Meteoalerta). Fuente: AEMET.",
        "used_for": ["Lente de avisos naranja y rojo"],
    },
    "adaptecca_cmip6": {
        "title": "Escenarios-PNACC 2024: proyecciones CMIP6 regionalizadas (visor AdapteCCa)",
        "publisher": "OECC (MITECO), AEMET, IFCA (CSIC-UC); visor de Predictia",
        "license": "CC BY 4.0 (atributo license de cada fichero); aviso legal de AdapteCCa: reutilización citando la "
        "fuente, sin usar sus marcas",
        "description": "Climatologías de 11 modelos globales CMIP6 regionalizados a 0,05° (0,025° en Canarias) con ajuste "
        "de sesgos a la rejilla ROCIO de AEMET: índices de temperatura por AEMET (RegBA), precipitación por el IFCA, "
        "CSIC-UC (DeepESD-BA). Para 1971-2000 y para 2011-2040, 2041-2070 y 2071-2100 con SSP1-2.6, SSP2-4.5, SSP3-7.0 "
        "y SSP5-8.5: temperatura media y máxima, precipitación, días con la mínima por debajo de 0 °C y por encima de "
        "20 °C, por meses y en el año, la media del conjunto y cada modelo; y el rayado de acuerdo entre modelos del "
        "Atlas del IPCC AR6, método simple (https://doi.org/10.1017/9781009157896.021). Exportadas en netCDF desde el "
        "WMS del visor. Documentación: https://escenarios.adaptecca.es/doc/datos.pdf.",
        "used_for": ["Clima futuro en Clima del mes"],
    },
    "omm_normales_es": {
        "title": "Normales climatológicas estándar de la OMM 1991-2020, España (AEMET, vía la NCEI, accession 0253808 "
        "v6.6)",
        "publisher": "Agencia Estatal de Meteorología (AEMET); archivo de la NCEI (NOAA) para la OMM",
        "license": _AEMET + " (la NCEI no indica licencia en los ficheros)",
        "description": "Las normales mensuales 1991-2020 que AEMET envió a la OMM para 83 estaciones: temperatura media, "
        "máxima y mínima, precipitación, días con 1 mm de precipitación o más, días con la mínima por debajo de 0 °C y "
        "horas de sol (76 estaciones). El nombre "
        "y la posición de cada estación salen de su página de AEMET.",
        "used_for": ["Clima del mes (estaciones, horas de sol)", "Lente «Paraguas sí o no» (estaciones)"],
    },
    "fiestas_interes_turistico": {
        "title": "Fiestas de Interés Turístico Internacional y Nacional (Secretaría de Estado de Turismo)",
        "publisher": "Ministerio de Industria y Turismo, Secretaría de Estado de Turismo",
        "license": _REUSE,
        "description": "Las dos listas oficiales de fiestas declaradas de Interés Turístico Internacional y Nacional "
        "(Orden ICT/851/2019), por comunidad autónoma y con el año de cada declaración, tal como las publica "
        "turismo.gob.es. Cada fiesta se sitúa en los municipios que nombra su título (una ruta o un valle, en los suyos) "
        "con una tabla del repositorio (pipeline/sources/es/data/fiestas_interes_turistico.csv). Una fiesta que está en "
        "las dos listas cuenta una vez, como Internacional.",
        "used_for": ["Lente de fiestas de interés turístico", "Índice de fiesta", "Panel «¿Dónde te mudarías?»",
                     "Escalera de fiestas en Unciv"],
    },
    "fiestas_autonomicas": {
        "title": "Fiestas de interés turístico que declaran las comunidades autónomas",
        "publisher": "Las consejerías de turismo de las comunidades autónomas, en sus boletines, registros, portales de "
        "turismo y datos abiertos",
        "license": _REUSE,
        "description": "Las fiestas que cada comunidad autónoma declara de interés turístico en su propio ámbito (Fiesta "
        "de Interés Turístico de Andalucía, Festa de Interese Turístico de Galicia, Fiesta de Interés Turístico "
        "Regional…), de su lista oficial, su registro o las órdenes de su boletín, con las fechas que da la fuente. Una "
        "tabla del repositorio (pipeline/sources/es/data/fiestas_autonomicas.csv) las transcribe, cita la fuente de "
        "cada fila y sitúa cada fiesta en su municipio. Una fiesta que el Estado ha declarado después Nacional o "
        "Internacional cuenta una vez, en la categoría del Estado. Euskadi, Illes Balears, Ceuta y Melilla no han "
        "declarado ninguna.",
        "used_for": ["Lente de fiestas de interés turístico", "Índice de fiesta", "Calendario de fiestas (fiestas.json)",
                     "Panel «¿Dónde te mudarías?»", "Escalera de fiestas en Unciv"],
    },
    "ine_dirce_municipios": {
        "title": "Empresas activas por municipio y actividad principal (DIRCE), tabla 4721",
        "publisher": "Instituto Nacional de Estadística (INE)",
        "license": _INE_LICENCE,
        "description": "Empresas activas a 1 de enero de cada año por municipio, del Directorio Central de Empresas "
        "del INE, contadas donde cada una tiene su sede, en los grupos de actividad del INE: industria, construcción, "
        "comercio-transporte-hostelería y el resto de los servicios (toda la CNAE-09 salvo la agricultura, la pesca, la administración "
        "pública y los hogares que emplean a alguien). Solo se usan los años desde el 1 de enero de 2023: el INE avisa "
        "de que los anteriores no son comparables. Por debajo de 1.000 habitantes el INE da solo el total; una casilla "
        "de menos de 4 empresas es secreta.",
        "used_for": ["Lente de saldo de empresas", "Consejero de Economía (empresas activas)"],
    },
    "ine_viviendas_turisticas": {
        "title": "Viviendas turísticas, plazas y plazas por vivienda turística por municipio (INE, estadística "
        "experimental, tabla 39363)",
        "publisher": "Instituto Nacional de Estadística (INE)",
        "license": _INE_LICENCE,
        "description": "Viviendas que se anuncian como alquiler turístico en las grandes plataformas en línea, casadas "
        "con el Catastro, y sus plazas, por municipio, de la estadística experimental del INE sobre viviendas "
        "turísticas. Se usa el último periodo publicado; las de los municipios suman el total nacional.",
        "used_for": ["Lente de viviendas turísticas", "Índice de fiesta", "Novedades"],
    },
    "ine_turismo_moviles": {
        "title": "Turistas de cada mes por municipio de destino, medidos con teléfonos móviles (INE, estadísticas "
        "experimentales, tablas 53464 y 52048)",
        "publisher": "Instituto Nacional de Estadística (INE)",
        "license": _INE_LICENCE,
        "description": "Viajes turísticos que terminan en cada mes de 2025, contados en el municipio de destino "
        "principal (el de más noches): los de residentes en España que van a otra provincia (tabla 53464) y los de "
        "visitantes extranjeros (tabla 52048), medidos con teléfonos móviles. El INE oculta las cifras menores de 30. "
        "Una petición a la API Tempus por mes y tabla.",
        "used_for": ["Lente de turistas por vecino", "Lente y panel de turistas de cada mes", "Expediciones"],
    },
    "osm_bares": {
        "title": "Bares y pubs de España (OpenStreetMap, amenity=bar y amenity=pub)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todos los nodos, vías y relaciones de OpenStreetMap en España con amenity=bar o amenity=pub, en "
        "su posición (el centro de una vía), de una sola consulta guardada. Las cafeterías y los restaurantes no "
        "cuentan. Lo mapean voluntarios: las ciudades y las costas turísticas están mucho mejor cubiertas que los "
        "pueblos.",
        "used_for": ["Lente de bares por 1.000 habitantes", "Índice de fiesta", "Panel «¿Dónde te mudarías?»"],
    },
    "osm_fuentes": {
        "title": "Agua potable a lo largo del Camino Francés (OpenStreetMap, amenity=drinking_water y "
        "drinking_water=yes)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todos los nodos, vías y relaciones de OpenStreetMap con amenity=drinking_water o "
        "drinking_water=yes en el rectángulo del Camino Francés (latitud 42,2 a 43,2, longitud -8,6 a -1,2), en su "
        "posición (el centro de una vía). Solo se quedan los puntos de agua: las fuentes de agua potable y las fuentes, "
        "puntos de agua, grifos, pozos y manantiales marcados como potables; se dejan fuera los campings, las áreas de "
        "descanso, los aseos, los refugios y los abrevaderos con agua, y los puntos no potables, privados, para "
        "clientes, con permiso o en desuso. Lo mapean voluntarios: faltan muchas fuentes de pueblo.",
        "used_for": ["Juego: «Andar en agosto» de la pestaña Camino (fuentes a 250 m de cada etapa)"],
    },
    "osm_playas": {
        "title": "Playas con nombre de España (OpenStreetMap, natural=beach)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todos los nodos, vías y relaciones de OpenStreetMap en España con natural=beach y nombre, en su "
        "posición (el centro de una vía), con sus nombres (name, name:es, name:ca, name:gl, name:eu, name:ast, "
        "alt_name, official_name, loc_name, old_name), de una sola consulta guardada. Lo mapean voluntarios.",
        "used_for": ["Lente de Bandera Azul: la posición de cada playa que Wikidata no tiene"],
    },
    "osm_militar": {
        "title": "Terreno e instalaciones militares de España (OpenStreetMap, landuse=military y military=*)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todas las zonas de OpenStreetMap en España con landuse=military o military=base, barracks, "
        "airfield, naval_base, training_area, range, danger_area u office, con su límite, nombre y operador, y los "
        "puntos con nombre que llevan esas etiquetas, de una sola consulta guardada. Lo mapean voluntarios: los nombres "
        "y operadores son suyos, y algunos límites cubren solo parte de un recinto. El Ministerio de Defensa no publica "
        "una lista abierta de sus instalaciones.",
        "used_for": ["Consejero militar: instalaciones, campos de maniobras y guarniciones",
                     "Capa militar del mapa (fuertes y terreno restringido)"],
    },
    "wikidata_militar": {
        "title": "Wikidata: bases, cuarteles, academias y arsenales militares de España",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Elementos en España cuya clase es cuartel, academia o escuela militar, base aérea, naval o "
        "militar, estación naval, arsenal, maestranza aérea, hospital militar, centro o campo de entrenamiento, con "
        "coordenadas, operador (P137) y rama (P241), sin los que Wikidata da por disueltos o como instalación militar "
        "histórica. Sirve para enlazar las instalaciones de OpenStreetMap con su elemento y para dar la rama que OSM "
        "no trae.",
        "used_for": ["Consejero militar: enlaces a Wikidata y rama de las instalaciones"],
    },
    "wikidata_presas": {
        "title": "Wikidata: embalses y presas de España con coordenadas y nombres",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Todos los elementos de Wikidata en España que son un embalse (Q131681) o una presa (Q12323), o "
        "de una subclase, con coordenadas, con sus etiquetas y alias en castellano, catalán, gallego y euskera. Solo "
        "sirve para los embalses que el Boletín Hidrológico dejó de dar, que su mapa no sitúa; lo editan voluntarios.",
        "used_for": ["Lente de embalses: la posición de los embalses que ya no están en el Boletín"],
    },
    "horarios_tren": {
        "title": "Horarios de tren de un día en España: Renfe, Ouigo e Iryo (GTFS)",
        "publisher": "Renfe Operadora (data.renfe.com); Ouigo España a través del NAP del Ministerio de Transportes; "
                     "Clément Desouche (Iryo, no oficial)",
        "license": "Renfe: CC BY 4.0, «Origen de los datos: Renfe Operadora» (Ley 37/2007); Ouigo: licencia de datos "
                   "abiertos del MITRAMS, «Powered by MITRAMS»; Iryo: CC BY 4.0 (recopilación no oficial de iryo.eu)",
        "description": "Todos los trenes de viajeros con horario en un día laborable en los ficheros GTFS de Renfe (alta "
        "velocidad, larga y media distancia; Cercanías y Rodalies), Ouigo e Iryo, con las horas de cada parada y si en "
        "ella se puede subir o bajar. El día es el primer martes, miércoles o jueves en que cada operador y cada núcleo "
        "de Cercanías lleva al menos el 90 % de sus trenes habituales de ese día de la semana. Iryo no publica un "
        "horario abierto propio: su fichero es una recopilación no oficial de los horarios de iryo.eu. Los autobuses "
        "no se cuentan. «Origen de los datos: Renfe Operadora». «Powered by MITRAMS».",
        "used_for": ["Lente de horas a Madrid en tren", "Estaciones y vías con tren mientras esa lente está abierta",
                     "Panel «¿Dónde te mudarías?»", "Lente «¿Tren o coche?», el tren en «De A a B» y su juego",
                     "Primer y último tren de cada estación, e ida y vuelta en el día en «De A a B»"],
    },
    "mapa_trafico": {
        "title": "Mapa de Tráfico 2024 (Plan Nacional de Aforos): intensidad media diaria por tramo de la Red de "
        "Carreteras del Estado",
        "license": "Reutilización comercial o no con las condiciones del Ministerio (transportes.gob.es/ministerio/"
        "aviso-legal): citar la fuente («Origen de los datos: Ministerio de Transportes y Movilidad Sostenible») y la "
        "fecha de la última actualización",
        "description": "Las capas del visor del Mapa de Tráfico 2024 del Ministerio: los 7.259 tramos de la Red de "
        "Carreteras del Estado (26.525 km, que llevan el 53 % del tráfico por carretera de España y el 65,5 % del "
        "pesado, según el Ministerio) con su intensidad media diaria (IMD) total, de ligeros (menos de 6 m) y de "
        "pesados (más de 6 m) y la estación de aforo de la que sale cada uno: las permanentes cuentan todos los días, "
        "las de cobertura dos días al año. El País Vasco, Baleares, Canarias y Navarra (salvo la AP-68) no tienen "
        "carreteras del Estado.",
        "used_for": ["Lentes de tráfico y de camiones", "Maestre del Comercio: camiones en la red del Estado"],
    },
    "aforos_navarra": {
        "title": "Mapa de intensidades medias diarias de tráfico de la red de carreteras de Navarra (2024-2025)",
        "license": "CC BY 4.0 («Información geográfica propiedad del Gobierno de Navarra.»)",
        "description": "Los tramos de las carreteras de Navarra con su intensidad media diaria (IMD) total, de pesados "
        "(tal como los cuenta Navarra: la capa no define qué es un vehículo pesado) y de ligeros y su estación de "
        "aforo, de la capa WFS IDENA:INFRAE_Lin_AforoTrafico_DT de IDENA. La capa trae 2024 y 2025: se toma solo "
        "2024, el año del mapa del Estado, y solo las autopistas, autovías, vías desdobladas, carreteras de altas "
        "prestaciones y de interés general, la red que el Estado lleva en otras provincias; las carreteras de interés de la Comunidad Foral y las locales quedan fuera.",
        "used_for": ["Lentes de tráfico y de camiones: Navarra"],
    },
    "osm_ferrocarril": {
        "title": "Vías de tren de España (OpenStreetMap, railway=rail y narrow_gauge)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todas las vías de OpenStreetMap en España con railway=rail o railway=narrow_gauge que no son "
        "apartaderos, playas de vías ni ramales (sin etiqueta service), con su trazado simplificado a unos 50 m y sus "
        "etiquetas de ancho, uso, operador, alta velocidad y número de línea, de una sola consulta guardada. Lo mapean voluntarios: el operador es el "
        "que ponen ellos.",
        "used_for": ["Lente de horas a Madrid en tren: vías con tren y vías sin trenes de viajeros"],
    },
    "osm_tuberias": {
        "title": "Gasoductos y oleoductos de España (OpenStreetMap, man_made=pipeline)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todas las tuberías de OpenStreetMap en España (man_made=pipeline) con substance gas, "
        "natural_gas, oil, fuel, petroleum o crude_oil, con su trazado simplificado a unos 50 m y sus etiquetas de "
        "sustancia, nombre, operador, uso, diámetro, presión y situación, de una sola consulta guardada. Lo mapean "
        "voluntarios: mezcla el transporte con algunas redes de distribución y privadas, y le falta parte de la red "
        "que declaran los gestores.",
        "used_for": ["Capa de gasoductos y oleoductos del mapa"],
    },
    "entsog_capacidad": {
        "title": "Capacidad técnica firme de las plantas de regasificación y las conexiones internacionales de gas de "
        "España (Plataforma de Transparencia de ENTSOG)",
        "publisher": "ENTSOG, con los datos que Enagás GTS publica en la Plataforma de Transparencia",
        "license": "Condiciones de uso de la Plataforma de Transparencia de ENTSOG (se permite descargar, guardar y "
        "usar; se cita «ENTSOG TP [DD-MM-YYYY] https://transparency.entsog.eu/»; ENTSOG no avala este mapa)",
        "description": "La capacidad técnica firme, en kWh al día, que Enagás GTS declara para un día de gas en cada "
        "punto de entrada de GNL y cada punto de interconexión de la red de transporte, con la fecha desde la que "
        "rige (y el último día de gas en que rige, cuando lo tiene). Los puntos que ENTSOG agrupa en un punto virtual (VIP Pirineos, VIP Ibérico) no tienen capacidad propia. "
        "Es lo que ofrece el gestor, no el gas que pasa.",
        "used_for": ["Capa de gasoductos y oleoductos: plantas de regasificación y conexiones internacionales"],
    },
    "wikidata_gnl": {
        "title": "Wikidata: plantas de regasificación de España con coordenadas",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Todos los elementos de Wikidata en España que son una terminal de GNL (Q15709854) o una planta "
        "de regasificación (Q3398676), con sus coordenadas. Sirve para situar cada planta; lo editan voluntarios.",
        "used_for": ["Capa de gasoductos y oleoductos: dónde están las plantas de regasificación"],
    },
    "miteco_vias_pecuarias": {
        "title": "Red General de Vías Pecuarias de España, 2024",
        "publisher": "Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO): Banco de Datos de la "
        "Naturaleza, con los datos de las comunidades autónomas",
        "license": "Información del sector público, reutilizable citando la fuente (Ley 37/2007)",
        "description": "Las vías pecuarias que las comunidades autónomas han enviado al Ministerio, como líneas "
        "partidas por municipio, con su nombre, su tipo según el artículo 4 de la Ley 3/1995 (cañada, cordel, vereda, "
        "colada y otras), su estado legal y el gran itinerario (cañada real o grupo) al que pertenece cada tramo. Solo "
        "trae once comunidades: Galicia, Asturias, Cantabria, el País Vasco, Baleares, Canarias, Ceuta y Melilla no "
        "tienen vías en la capa, o solo restos en una frontera, y de Zamora, Barcelona, Girona y Lleida casi no trae "
        "nada. Algunas comunidades no marcaron el itinerario en todos los tramos.",
        "used_for": ["Lente de vías pecuarias y capa de cañadas reales del mapa",
                     "Mod de Unciv: caminos en las cañadas reales"],
    },
    "itinere_hispania": {
        "title": "Roman roads from Hispania: las calzadas romanas del atlas Itiner-e",
        "publisher": "Pau de Soto (Universitat Autònoma de Barcelona), Itiner-e",
        "license": "CC BY 4.0 (Pau de Soto, «Roman roads from Hispania», Itiner-e, Zenodo 2024, "
        "doi:10.5281/zenodo.14254118, CC BY 4.0). Las calzadas se pasan a los enlaces entre hexágonos y a las casillas "
        "del mapa de Unciv",
        "description": "Las calzadas romanas de la Península digitalizadas para Itiner-e, el atlas de las vías del "
        "Imperio romano: 720 tramos, cada uno con un nombre (casi siempre sus dos lugares extremos, el antiguo cuando se "
        "conoce), si es calzada principal o secundaria y cuánta certeza hay sobre su trazado (seguro, aproximado o supuesto), y "
        "algunos con una referencia breve. No trae calzadas de Baleares. Publicado el 1 de diciembre de 2024.",
        "used_for": ["Capa de calzadas romanas del mapa", "Mod de Unciv: caminos en las calzadas principales"],
    },
    "ferrocarril_historico": {
        "title": "Railways of Spain GIS (1848-2023): la red de tren año a año",
        "publisher": "Guillermo Esteban-Oliver y Jordi Martí-Henneberg, Universitat de Lleida (repositorio CORA.RDR)",
        "license": "CC BY 4.0 (Esteban-Oliver & Martí-Henneberg (2023), Railways of Spain GIS (1848-2023), CORA). "
        "Trazado derivado de OpenStreetMap (© colaboradores de OpenStreetMap, ODbL): el de ancho ibérico y vía estrecha "
        "a través de Sierra (2010), el de alta velocidad directamente",
        "description": "Cada tramo de vía y cada estación o apeadero abierto al público en España entre 1848 y 2023 (la "
        "Península y Baleares; Canarias, Ceuta y Melilla no están), por ancho (alta velocidad, ibérico, vía estrecha), "
        "con su año de apertura, de cierre y de reapertura, digitalizado del Mapa Topográfico Nacional, de mapas de "
        "RENFE y de otras fuentes. Versión 1.0, datos reunidos hasta noviembre de 2023. Artículo: «The Spanish railway "
        "network, 1848–2023», Revista de Historia Económica 42(1), doi:10.1017/S021261092400003X. Cuatro años de "
        "apertura de alta velocidad se corrigen con notas del Gobierno (DECISIONS F111).",
        "used_for": ["Lentes «La red de tren en un año» y «Llegada del tren»"],
    },
    "catastro_inspire": {
        "title": "Edificios de la Dirección General del Catastro (servicio de descarga INSPIRE de edificios)",
        "publisher": "Dirección General del Catastro (Ministerio de Hacienda), autora y titular de la información",
        "license": "Licencia de acceso y uso de los servicios y conjuntos de datos INSPIRE de la Dirección General del "
        "Catastro (v1.0, 2016): uso libre, también comercial, de la información transformada, citando a la DG del "
        "Catastro como autora y titular; https://www.catastro.hacienda.gob.es/webinspire/documentos/Licencia.pdf",
        "description": "Cada edificio del territorio de régimen común con la planta que pisa, el año de su unidad "
        "constructiva más antigua que sigue en pie, su uso, sus viviendas y su estado, en un fichero por municipio. Solo "
        "se publican sumas por hexágono.",
        "used_for": ["Lentes «Edificado en…» y «Año en que se llegó a la mitad de lo edificado hoy»"],
    },
    "navarra_edificios": {
        "title": "Edificios de Navarra (INSPIRE, Registro de la Riqueza Territorial)",
        "publisher": "Gobierno de Navarra",
        "license": "CC BY 4.0 (el <rights> del feed), «Información geográfica propiedad del Gobierno de Navarra»",
        "description": "Cada edificio de Navarra con la planta que pisa, el año de su unidad constructiva más antigua, "
        "sus usos con su porcentaje, sus viviendas y su estado. Solo se publican sumas por hexágono.",
        "used_for": ["Lentes «Edificado en…» y «Año en que se llegó a la mitad de lo edificado hoy»"],
    },
    "bizkaia_edificios": {
        "title": "Edificios de Bizkaia (INSPIRE)",
        "publisher": "Diputación Foral de Bizkaia",
        "license": "Acceso libre en todos los casos citando la autoría y titularidad como «©Bizkaiko Foru Aldundia» (lo "
        "dice el <rights> del feed)",
        "description": "Cada edificio de Bizkaia con la planta que pisa, su año de construcción, sus usos, sus viviendas "
        "y su estado, en un fichero por municipio. Solo se publican sumas por hexágono.",
        "used_for": ["Lentes «Edificado en…» y «Año en que se llegó a la mitad de lo edificado hoy»"],
    },
    "araba_edificios": {
        "title": "Edificios de Álava (INSPIRE)",
        "publisher": "Diputación Foral de Álava",
        "license": "Sin condiciones («No se aplican condiciones», el <rights> del feed); se cita a la Diputación Foral de "
        "Álava",
        "description": "Cada edificio de Álava con la planta que pisa, su año de construcción, sus usos, sus viviendas y "
        "su estado. Solo se publican sumas por hexágono.",
        "used_for": ["Lentes «Edificado en…» y «Año en que se llegó a la mitad de lo edificado hoy»"],
    },
    "gipuzkoa_edificios": {
        "title": "Edificios de Gipuzkoa (INSPIRE, b5m)",
        "publisher": "Diputación Foral de Gipuzkoa",
        "license": "CC BY-SA 4.0 (lo dice el <rights> del feed); "
        "edificado.json, que suma sus edificios por hexágono, se publica con esa misma licencia",
        "description": "Cada edificio de Gipuzkoa con la planta que pisa, su año de construcción (solo en la mitad de "
        "ellos), sus usos, sus viviendas y su estado. Solo se publican sumas por hexágono.",
        "used_for": ["Lentes «Edificado en…» y «Año en que se llegó a la mitad de lo edificado hoy»"],
    },
    "wikidata_playas": {
        "title": "Wikidata: playas de España con coordenadas, nombres y municipio",
        "publisher": "Wikidata (Fundación Wikimedia y editores voluntarios)",
        "license": "CC0 1.0 (dominio público)",
        "description": "Todos los elementos de Wikidata en España que son una playa (Q40080 o una subclase) con "
        "coordenadas, con sus etiquetas y alias en castellano, gallego, catalán, euskera, asturiano, aragonés, occitano "
        "y «mul», y el código INE del municipio en que están. Lo editan voluntarios: unas costas están mucho mejor "
        "cubiertas que otras.",
        "used_for": ["Lente de Bandera Azul: la posición de cada playa"],
    },
    "aeat_irpf_municipios": {
        "title": "Estadística de los declarantes del IRPF por municipios 2024: declaraciones, renta bruta y cuota del "
        "impuesto por municipio",
        "license": "Reutilización de la información de la AEAT en la modalidad general, sin condiciones específicas (Real "
        "Decreto 1495/2011, art. 8.1): citar a la AEAT, conservar la fecha de actualización, no desnaturalizar los "
        "datos y no sugerir que la AEAT avala este mapa",
        "description": "Las declaraciones del IRPF del ejercicio 2024 en el territorio de régimen fiscal común (todas las "
        "provincias salvo las del País Vasco y Navarra, con Ceuta y Melilla): número de declaraciones y de titulares, "
        "habitantes, renta bruta y cuota resultante de la autoliquidación (parte estatal y autonómica juntas), de "
        "España, cada provincia, cada municipio de más de 1.000 habitantes y, por provincia, el grupo de los menores. "
        "Las celdas bajo secreto estadístico se dejan fuera.",
        "used_for": ["Lente de IRPF por declaración", "Lente de IRPF sobre la renta bruta",
                     "Consejero de Economía, apartado de Hacienda"],
    },
    "conprel_liquidaciones": {
        "title": "CONPREL, liquidaciones de los presupuestos de las entidades locales 2024: gasto e ingreso "
        "consolidados de cada ayuntamiento que rindió cuentas",
        "license": "Información del sector público, reutilizable citando «Origen de los datos: Ministerio de Hacienda» "
        "y la fecha de actualización (Ley 37/2007; aviso legal de hacienda.gob.es)",
        "description": "El presupuesto liquidado de 2024 de cada entidad local que envió sus cuentas al ministerio, "
        "consolidado (el ayuntamiento con sus organismos autónomos): obligaciones reconocidas (gasto) y derechos "
        "reconocidos (ingreso) netos por capítulo económico, el gasto por grupo de programas y el ingreso por "
        "artículo (Orden EHA/3565/2008). Son sumas de las entidades que informan; las tablas nacionales del "
        "ministerio las elevan a toda la población y dan más.",
        "used_for": ["Lente de gasto del ayuntamiento", "Lente de impuestos y tasas locales",
                     "Lente y panel «Cada 100 € del ayuntamiento»", "Consejero de Economía, apartado de Hacienda"],
    },
    "deuda_viva_ayuntamientos": {
        "title": "Deuda viva de las Entidades Locales: la de cada ayuntamiento a 31 de diciembre de 2025",
        "license": "Información del sector público, reutilizable citando «Origen de los datos: Ministerio de Hacienda» "
        "y la fecha de actualización (Ley 37/2007; aviso legal de hacienda.gob.es)",
        "description": "La deuda viva de cada ayuntamiento (también los del País Vasco y Navarra) a fin de año, en "
        "términos del Protocolo de Déficit Excesivo, con los datos de la Central de Información de Riesgos del Banco "
        "de España cruzados con el Inventario de Entes del Sector Público Local; quedan fuera los entes dependientes "
        "clasificados como sociedades no financieras. Una diferencia de conciliación con el Banco de España se da "
        "aparte.",
        "used_for": ["Lente de deuda del ayuntamiento", "Consejero de Economía, apartado de Hacienda"],
    },
    "deuda_viva_cierre_conprel": {
        "title": f"Deuda viva de las Entidades Locales: la de cada ayuntamiento a 31 de diciembre de {CONPREL_YEAR}",
        "license": "Información del sector público, reutilizable citando «Origen de los datos: Ministerio de Hacienda» "
        "y la fecha de actualización (Ley 37/2007; aviso legal de hacienda.gob.es)",
        "description": "El mismo fichero de deuda viva al cierre del año de la liquidación de presupuestos que usa el "
        "mapa (CONPREL), para que la deuda y el ahorro de cada ayuntamiento sean del mismo año.",
        "used_for": ["Lente de años para pagar la deuda", "Consejero de Economía, años para pagar la deuda"],
    },
    "pmp_entidades_locales": {
        "title": f"Periodo medio de pago a proveedores de las Entidades Locales, {PMP_ORDINAL[PMP_QUARTER].lower()} "
        f"trimestre de {PMP_YEAR}",
        "license": "Información del sector público, reutilizable citando «Origen de los datos: Ministerio de Hacienda» "
        "y la fecha de actualización (Ley 37/2007; aviso legal de hacienda.gob.es)",
        "description": "El periodo medio de pago a proveedores (RD 635/2014) que cada entidad local comunica al "
        "ministerio: las grandes ciudades del modelo de cesión, cada mes; los demás ayuntamientos, cada trimestre. "
        "Los días cuentan, por lo general, desde que se aprueba la factura o la certificación (RD 1040/2017). Solo "
        "aparecen las entidades que enviaron su cifra, con lo pagado y lo pendiente de pago.",
        "used_for": ["Lente de pago a proveedores", "Consejero de Economía, apartado de Hacienda"],
    },
    "sepe_paro": {
        "title": "Paro registrado por municipios, mes a mes desde 2006 (datos abiertos del SEPE)",
        "license": "Aviso legal del SEPE (condiciones generales del RD 1495/2011): reutilización comercial y no comercial "
        "citando «Origen de los datos: SEPE» y la fecha de la última actualización, sin desnaturalizar los datos ni "
        "dar a entender que el SEPE avala este mapa",
        "description": "Demandantes de empleo inscritos como parados en los servicios públicos de empleo el último día "
        "de cada mes, por el municipio donde viven, de 16 años o más, desde enero de 2006. Desde 2022 el SEPE publica "
        "«<5» en los municipios con menos de 5, que el mapa deja sin cifra. Los CSV de cada año, salvo 2013, que sale "
        "de los dos libros semestrales del mismo conjunto (su CSV se para en abril), y diciembre de 2020, que no está "
        "en ningún fichero del conjunto y sale de la estadística mensual de municipios del SEPE. El SEPE aún lista "
        "algunos municipios con el código que tenían antes de fusionarse, y el mapa los suma al municipio de hoy.",
        "used_for": ["Lente de paro registrado (por cada 100 residentes de 15 a 64 años, mes a mes)"],
    },
    "ss_afiliados_municipios": {
        "title": "Afiliaciones a la Seguridad Social por municipio el último día de cada mes, total de los regímenes",
        "publisher": "Tesorería General de la Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones)",
        "license": _SEG_SOCIAL,
        "description": "Afiliaciones a la Seguridad Social el último día de cada mes, por municipio, sumados todos los "
        "regímenes, desde enero de 2006. Los asalariados cuentan en el municipio de la cuenta de cotización de su "
        "empresa y los autónomos donde viven, así que los municipios con sedes o polígonos tienen más afiliaciones que "
        "residentes. Son afiliaciones, no personas: quien tiene dos empleos cuenta dos veces. Una cifra de menos de 5 "
        "se publica como «<5» y un total que incluye alguna como «>=N», lo menos que puede ser, que es lo que toma el "
        "mapa. La cifra de cada provincia es la suma de sus municipios.",
        "used_for": ["Lente de afiliaciones (por cada 100 residentes de 15 a 64 años, mes a mes)"],
    },
    "mites_huelgas": {
        "title": "Estadística de Huelgas y Cierres Patronales (Afiliados en Huelgas): jornadas no trabajadas por huelga "
        "según provincia de cotización",
        "publisher": "Ministerio de Trabajo y Economía Social",
        "license": "Aviso legal del Ministerio de Trabajo y Economía Social: se autoriza la reproducción total o parcial "
        "de los contenidos del portal, siempre que se cite expresamente su origen público",
        "description": "Jornadas no trabajadas por huelga de los trabajadores afiliados a la Seguridad Social, por "
        "provincia de cotización y mes, huelgas generales incluidas, a partir de las bajas por huelga que registra la "
        "Tesorería General de la Seguridad Social. Una huelga que abarca varias provincias cuenta en cada una donde "
        "tuvo efecto. No cuentan los trabajadores del Régimen de Clases Pasivas del Estado. Cada año sale de su "
        "avance de diciembre, porque cada avance revisa los meses anteriores; el año en curso sale de su último "
        "avance, provisional. Desde 2026 el Ministerio publica también las jornadas no trabajadas por cada 1000 "
        "afiliados, con las que se comprueban las cifras del mapa.",
        "used_for": ["Lente de huelgas (jornadas no trabajadas por cada mil asalariados, año a año)",
                     "Consejero de economía: la sección de huelgas"],
    },
    "ign_peligrosidad": {
        "title": "Peligrosidad sísmica de España: aceleración máxima del suelo para un periodo de retorno de 475 años "
        "(mapa de 2016, Anejo Nacional de la UNE-EN 1998)",
        "publisher": "Instituto Geográfico Nacional (IGN)",
        "license": "Licencia de uso del IGN según la Orden FOM/2807/2015, compatible con CC BY 4.0 (aviso legal del "
        "IGN): reutilización citando «© Instituto Geográfico Nacional»",
        "description": "La aceleración máxima del suelo (PGA, en g) que calcula el IGN para un periodo de retorno de "
        "475 años, en la rejilla de 0,1° que lee su calculadora en línea (rejillatotal.txt). Cada hexágono de tierra "
        "toma el valor de la calculadora en su centro, con su misma fórmula: los cuatro nodos que lo rodean pesados "
        "por el inverso de la distancia. Dice cuánto puede moverse el suelo, no cómo responden los edificios.",
        "used_for": ["Lente «Aceleración sísmica»", "Panel «¿Aguanta tu casa?»"],
    },
    "ign_terremotos": {
        "title": "Catálogo de terremotos: terremotos de intensidad VII o más desde 1370",
        "publisher": "Instituto Geográfico Nacional (IGN)",
        "license": "Licencia de uso del IGN según la Orden FOM/2807/2015, compatible con CC BY 4.0 (aviso legal del "
        "IGN): reutilización citando «© Instituto Geográfico Nacional»",
        "description": "El catálogo de terremotos del IGN en la península ibérica, Canarias y el norte de África, "
        "buscado para una intensidad de VII o más desde 1370: fecha, epicentro, intensidad, magnitud cuando la hay y "
        "lugar tal como lo escribe el catálogo. Cita: Instituto Geográfico Nacional (IGN). Catálogo de terremotos. "
        "https://doi.org/10.7419/162.03.2022. Los terremotos anteriores a 1370 están en un documento aparte y no se "
        "usan.",
        "used_for": ["Panel «¿Aguanta tu casa?»: terremotos de intensidad VII o más"],
    },
    "ine_censo_viviendas": {
        "title": "Censo de Población y Viviendas 2021: viviendas principales según el año de construcción del edificio "
        "(tablas 59521 y 59527)",
        "publisher": "Instituto Nacional de Estadística (INE)",
        "license": _INE_LICENCE,
        "description": "Viviendas principales (donde vive un hogar) a 1 de enero de 2021 según el año en que se "
        "construyó su edificio, en las franjas del INE (antes de 1900, de 1900 a 1920, de 1921 a 1940 y luego por "
        "décadas hasta 2011-2020), para España y cada provincia (tabla 59521) y para las capitales de provincia y los "
        "municipios de más de 50.000 habitantes (151, tabla 59527). El resto de cada provincia es la provincia menos "
        "esos municipios. Las viviendas sin año («No consta») no entran en los porcentajes.",
        "used_for": ["Lente «Viviendas anteriores a…»", "Panel «¿Aguanta tu casa?»"],
    },
    "ine_viviendas_consumo": {
        "title": "Censo de Población y Viviendas 2021: viviendas según su intensidad de uso a partir del consumo "
        "eléctrico (tabla 59531)",
        "publisher": "Instituto Nacional de Estadística (INE)",
        "license": _INE_LICENCE,
        "description": "Cada vivienda contada a 1 de enero de 2021, clasificada por la electricidad que gastó en 2020 "
        "(declaraciones del modelo 159): vacía (sin contrato de luz, o con menos consumo del que tendría una vivienda "
        "media de su municipio ocupada 15 días), de muy bajo consumo (hasta 250 kWh), de uso esporádico (de 251 a 750 "
        "kWh, en dos mitades) y once tramos por encima de 750 kWh, con la mediana del consumo anual. Para España, las "
        "comunidades, las provincias, los municipios de más de 1.000 habitantes y, por provincia, los más pequeños "
        f"juntos. La lente cita también a {VIVIENDA_VACIA['publisher']}, «{VIVIENDA_VACIA['title']}» (2023), "
        f"{VIVIENDA_VACIA['url']}.",
        "used_for": ["Lente «Casas vacías»", "Lente «Casas de poco uso»", "Expediciones"],
    },
    "oepm_invenciones": {
        "title": "Solicitudes nacionales de patentes y de modelos de utilidad por provincia y mes (OEPM)",
        "publisher": "Oficina Española de Patentes y Marcas (OEPM)",
        "license": "Real Decreto 1495/2011 (Ley 37/2007), aviso de reutilización de la OEPM: reutilización libre, "
        "comercial o no, citando la fuente, sin desnaturalizar el sentido de los datos y dando la fecha de su última "
        "actualización",
        "description": "Solicitudes de patentes nacionales y de modelos de utilidad presentadas en la OEPM, PCT en "
        "fase nacional incluidas, por provincia del domicilio del primer solicitante y mes, de los libros mensuales "
        "por provincias y comunidades de la OEPM. Cada libro guarda tres años; cada edición se archiva y cada año sale "
        "de la edición más reciente que lo tiene. El año en curso es provisional. No cuentan las solicitudes "
        "presentadas directamente en la Oficina Europea de Patentes.",
        "used_for": ["Lente de invenciones (solicitudes por cada 100.000 habitantes, por provincia y año)",
                     "Consejero de conocimiento: la sección de patentes", "Unciv: el rasgo inventivo"],
    },
    "ss_afiliados_regimenes": {
        "title": "Afiliados a la Seguridad Social el último día del mes por provincia y régimen (tabla 03f de PXWeb)",
        "publisher": "Tesorería General de la Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones)",
        "license": _SEG_SOCIAL,
        "description": "Trabajadores afiliados a la Seguridad Social el último día de cada mes, por provincia, régimen "
        "y sexo, del PXWeb abierto de la Seguridad Social (tabla «03f. Por sexo, provincia y regimen (Ultimo dia)»). "
        "El mapa se queda con los asalariados: todos los regímenes menos los autónomos (RETA, con y sin su sistema "
        "agrario) y los trabajadores del mar por cuenta propia, el divisor que usa el Ministerio de Trabajo para sus "
        "jornadas no trabajadas por huelga por cada 1000 afiliados. Cuentan en la provincia de la cuenta de "
        "cotización.",
        "used_for": ["Lente de huelgas: los asalariados entre los que se dividen las jornadas no trabajadas de cada "
                     "provincia"],
    },
    "epsap": {
        "title": "Boletín Estadístico del Personal al Servicio de las Administraciones Públicas (EPSAP), microdatos por "
        "provincia",
        "license": "Condiciones generales de datos.gob.es (nota legal del Ministerio, Ley 37/2007 y Real Decreto "
        "1495/2011): reutilización comercial y no comercial citando «Origen de los datos: Ministerio para la "
        "Transformación Digital y de la Función Pública» y la fecha de la última actualización, sin desnaturalizar el "
        "sentido de los datos ni dar a entender que el Ministerio avala este mapa",
        "description": "Personas que trabajan para el Estado, las comunidades autónomas, las entidades locales y las "
        "universidades públicas, por la provincia donde trabajan, la administración, el organismo y el tipo de "
        "personal, del Registro Central de Personal y de los registros que reúne (afiliación a la Seguridad Social "
        "para las entidades locales, SIIU para las universidades). Quedan fuera los altos cargos y los cargos electos, "
        "jueces y fiscales, las empresas públicas, los consorcios y las fundaciones. El mapa usa la edición de enero "
        "de 2026; sus microdatos dan, fila a fila, la tabla por provincias del propio boletín. El mapa pasa la "
        "Universitat de València, que el boletín pone en Alicante, a Valencia.",
        "used_for": ["Lente de empleados públicos (por cada mil habitantes, por administración)",
                     "Consejero de economía: la sección de empleados públicos"],
    },
    "ine_ecp_provincias": {
        "title": "Estadística Continua de Población (ECP): población residente por provincia a 1 de enero, tabla 56945",
        "license": _INE_LICENCE,
        "description": "Población residente en España y en cada provincia el 1 de enero del año del boletín de "
        "personal público, de todas las edades y ambos sexos, de la Estadística Continua de Población trimestral del "
        "INE. Es el divisor de los empleados públicos por cada mil habitantes, en la fecha general del recuento de "
        "personal.",
        "used_for": ["Lente de empleados públicos: los habitantes entre los que se divide el personal de cada "
                     "provincia"],
    },
    "ine_padron_edad": {
        "title": "Padrón: población por sexo, municipios y edad (grupos quinquenales), tabla 33570",
        "license": _INE_LICENCE,
        "description": "Residentes de cada municipio a 1 de enero de cada año de 2003 a 2022 por grupos de edad de cinco "
        "años, de la revisión del Padrón municipal. El mapa suma los grupos de 15–19 a 60–64, de ambos sexos: los "
        "residentes en edad de trabajar que son el denominador de las lentes de paro registrado y afiliaciones hasta "
        "2020; desde 2021 los da el Censo anual de población. Cada municipio aparece con el código que tenía ese año.",
        "used_for": ["Lentes de paro registrado y afiliaciones: residentes de 15 a 64 años, 2006–2020"],
    },
    "ine_adrh_fuentes": {
        "title": "Atlas de Distribución de Renta de los Hogares (ADRH): distribución de la renta bruta por fuente de "
        "ingresos, tabla 30825",
        "license": _INE_LICENCE,
        "description": "De cada municipio, la parte de la renta bruta de sus residentes que llega en salarios, pensiones, "
        "prestaciones por desempleo, otras prestaciones y otros ingresos (en %, de los registros tributarios cruzados "
        "con el Padrón, la renta contada donde vive quien la cobra). El mapa toma la de los salarios. El INE no la "
        "publica para algunos municipios, pequeños o con secreto estadístico, que quedan sin dato.",
        "used_for": ["Lente de peso del salario"],
    },
    "aeat_mercado_trabajo": {
        "title": "Mercado de trabajo y pensiones en las fuentes tributarias, edición de 2025: asalariados, salarios y "
        "salario medio por provincia",
        "publisher": "Agencia Estatal de Administración Tributaria (AEAT)",
        "license": "Reutilización de la AEAT sin condiciones específicas, la modalidad básica del art. 8.1 del RD "
        "1495/2011 (condiciones de reutilización de la AEAT); se cita a la Agencia Tributaria",
        "description": "Asalariados, salarios y salario medio anual (salarios entre asalariados) por provincia de "
        "residencia, de las declaraciones anuales de retenciones de las empresas (modelo 190). Cuenta a todo el que "
        "cobró un salario en el año, también por unos meses o a tiempo parcial, así que la media queda por debajo de la "
        "de un empleo a jornada completa. Cubre el territorio fiscal común: Álava, Gipuzkoa, Bizkaia y Navarra, con "
        "hacienda propia, no tienen cifra.",
        "used_for": ["Lente de salario medio"],
    },
    "cnh_hospitales": {
        "title": "Catálogo Nacional de Hospitales 2025 (hospitales en funcionamiento a 31 de diciembre de 2024)",
        "publisher": "Ministerio de Sanidad",
        "license": _SANIDAD,
        "description": "Todos los hospitales de España con su dirección, municipio, clase (general, especializado, de "
        "media y larga estancia, de salud mental), camas, dependencia funcional (servicio de salud autonómico, otros "
        "organismos públicos, privado, mutua, ONG) y concierto con la red pública (ninguno, parcial, red de utilización "
        "pública o sustitutorio). Sin coordenadas.",
        "used_for": ["Lentes de hospital y de urgencias: los hospitales generales públicos",
                     "Panel «¿Dónde te mudarías?»"],
    },
    "sanidad_urgencias": {
        "title": "Catálogo de Centros de Atención Urgente Extrahospitalaria 2026 (microdatos)",
        "publisher": "Ministerio de Sanidad",
        "license": _SANIDAD,
        "description": "Los puntos de atención urgente de atención primaria fuera de los hospitales de los servicios "
        "públicos de salud (PAC, SUAP, CAC, SAR, CUAP y otros), con su centro, dirección, municipio, tipo y horario tal "
        "como lo escribe cada comunidad. La mayoría abre solo por la tarde, de noche y en fin de semana. Sin "
        "coordenadas.",
        "used_for": ["Lente de urgencias: los puntos de atención urgente"],
    },
    "sanidad_atencion_primaria": {
        "title": "Catálogo de Centros de Atención Primaria 2026 (microdatos)",
        "publisher": "Ministerio de Sanidad",
        "license": _SANIDAD,
        "description": "Todos los centros de salud y consultorios de la red pública de atención primaria, con su zona "
        "básica de salud, localidad y municipio, y la lista completa de municipios. Un consultorio depende del centro "
        "de salud de su zona (Real Decreto 1277/2003). Sin coordenadas ni horarios.",
        "used_for": ["Lente «El médico que viene»: centro de salud, consultorio o ningún centro en cada municipio"],
    },
    "educabase_escolarizacion": {
        "title": "Tasa neta de escolaridad de menos de un año, de un año, a los 2 años y de 0 a 2 años, por sexo, "
        "comunidad autónoma y curso (Estadística de las Enseñanzas no universitarias)",
        "publisher": "Ministerio de Educación, Formación Profesional y Deportes, Subdirección General de Estadística y "
        "Estudios (EducaJaxiPx; indicador E2.1 del Sistema estatal de indicadores de la educación del INEE)",
        "license": "Sin licencia propia; datos.gob.es remite al aviso legal del Ministerio "
        f"({EDUCACION_LICENSE_PAGE}), que autoriza reproducir los textos del portal citando al Ministerio y manteniendo "
        "su integridad, y limita el resto de contenidos a la descarga y el uso privado salvo autorización expresa. Se "
        "reutilizan como información del sector público con las condiciones generales de la Ley 37/2007 y del Real "
        "Decreto 1495/2011, arts. 7 y 8 (citar la fuente, no alterar el sentido, dar la fecha), leyendo las tablas como "
        "textos; sin confirmación del Ministerio",
        "description": "Alumnado de cada edad escolarizado en Educación Infantil o Educación Especial en centros "
        "autorizados por las Administraciones Educativas, dividido por la población del INE de esa edad, tal como lo "
        "publica el Ministerio, para España, las 17 comunidades, Ceuta y Melilla, cada curso desde 1991-92; el último "
        "es un avance y se revisará. Un niño en una guardería sin esa autorización o cuidado en casa cuenta como no escolarizado. "
        "Desde 2012-13 la población es la serie intercensal del INE; Navarra cambió en 2009-10 cómo cuenta los centros "
        "de 0 a 3 años que no dependen de la administración educativa.",
        "used_for": ["Lente de escuela infantil (0 a 2 años)", "Expediciones", "Unciv: la escuela infantil"],
    },
    "sisle_listas_espera": {
        "title": "Sistema de Información sobre Listas de Espera del SNS (SISLE-SNS): Indicadores Resumen, cortes de "
        "diciembre de 2019 a 2025",
        "publisher": "Ministerio de Sanidad, SG de Información Sanitaria (SISLE-SNS, RD 605/2003)",
        "license": _SANIDAD,
        "description": "La lista de espera quirúrgica y la de primera consulta con el especialista del sistema público, "
        "por comunidad autónoma y especialidad, a 31 de diciembre de 2019 a 2025: pacientes en espera, pacientes por "
        "1.000 personas con tarjeta sanitaria, días de media que ya llevan esperando y proporción que espera más de "
        "seis meses (cirugía) o 60 días (consultas). Leído de los informes en PDF del Ministerio, el último en su "
        "edición rectificada del 24-09-2026. Informes anteriores: " + SISLE_EARLIER,
        "used_for": ["Lentes de espera quirúrgica y de espera para el especialista",
                     "Novedades: la lista de espera quirúrgica"],
    },
    "sanidad_aguas_bano": {
        "title": "Calidad de las aguas de baño en España (Náyade): muestras de las temporadas 2024 y 2025 e Informe "
        "Nacional 2025 con la clasificación de cada punto de muestreo",
        "publisher": "Ministerio de Sanidad, Subdirección General de Sanidad Ambiental y Salud Laboral (Náyade)",
        "license": _SANIDAD + "; el informe puede reproducirse sin permiso adicional, siempre que se mencione la fuente",
        "description": "Cada punto de muestreo de aguas de baño de España, en el mar y en aguas continentales, con la "
        "clasificación que le dio el Ministerio para 2025 según el RD 1341/2007 (Directiva 2006/7/CE) con las muestras "
        "de las temporadas 2022 a 2025: excelente, buena, suficiente, insuficiente o sin clasificar. La clasificación y "
        "los totales nacionales se leen de las tablas del informe; la posición, el número de muestras de 2025 y sus "
        "fechas salen de los libros de muestras de 2025 y 2024, los únicos publicados. La clasificación de 2024 sale "
        "del informe de 2024, unido por el nombre del punto.",
        "used_for": ["Lente de agua de baño", "¿A cuánto la playa?: el agua excelente más cercana",
                     "Novedades: aguas de baño"],
    },
    "mapa_panel_hogares": {
        "title": "Panel de consumo alimentario en hogares: lo que los hogares llevan a casa para comer y beber, por "
        "persona y comunidad autónoma, 2022-2025",
        "publisher": "Ministerio de Agricultura, Pesca y Alimentación (MAPA)",
        "license": "Información del sector público: se puede reutilizar sin autorización expresa citando la fuente y "
        "manteniendo la fecha de actualización (Ley 37/2007; aviso legal del MAPA)",
        "description": "Kilos o litros por persona y año de cada alimento y bebida comprado o llevado a casa, para "
        "España y sus 17 comunidades autónomas, de un panel de 12.500 hogares que registran todo lo que entra en casa "
        "(también el huerto propio y los regalos; sin bares, restaurantes, turistas, empresas ni residencias; sin "
        "Ceuta ni Melilla). Ficheros anuales en base Censo 2021. Metodología: " + PANEL_METHOD,
        "used_for": ["Lente Despensa y su panel", "Consejero de prosperidad: despensa de los hogares",
                     "Expediciones"],
    },
    "osm_hospitales": {
        "title": "Hospitales de España (OpenStreetMap, amenity=hospital)",
        "publisher": "Colaboradores de OpenStreetMap, a través de la API Overpass",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "Todos los nodos, vías y relaciones de OpenStreetMap en España con amenity=hospital, en su "
        "posición (el centro de una vía), con sus nombres (name, name:es, name:ca, name:gl, name:eu, name:ast, "
        "alt_name, official_name, loc_name, old_name), de una sola consulta guardada. Lo mapean voluntarios y no "
        "enlaza con el catálogo nacional.",
        "used_for": ["Lente de hospital: dónde está un hospital del catálogo cuando su nombre coincide"],
    },
    "cartociudad_salud": {
        "title": "Geocodificador y rutas en coche de CartoCiudad hasta hospitales y puntos de urgencias",
        "publisher": "Instituto Geográfico Nacional / CNIG (CartoCiudad)",
        "license": "Uso libre para cualquier fin legítimo, también comercial (CC BY 4.0 "
                   "www.scne.es/productos.html#CartoCiudad)",
        "description": "Dónde está cada hospital público y cada punto de urgencias de los catálogos del Ministerio de "
        "Sanidad según su dirección (geocodificador de CartoCiudad, cada respuesta comprobada contra el municipio), y "
        "la ruta en coche desde la capital de cada municipio hasta sus destinos más cercanos por la red de carreteras "
        "del IGN (servicio de rutas de CartoCiudad: metros y segundos, sin tráfico). Respuestas recortadas, una línea "
        "por petición. Sin transbordadores.",
        "used_for": ["Lentes de hospital y de urgencias: minutos en coche", "Panel «¿Dónde te mudarías?»"],
    },
    "dgt_animales": {
        "title": "Accidentes con animales en carretera, 2025 (microdatos)",
        "publisher": "Dirección General de Tráfico (DGT)",
        "license": "Condiciones generales de reutilización de datos.gob.es (https://datos.gob.es/avisolegal); se cita "
                   "la DGT y la fecha de la última actualización",
        "description": "Cada accidente con un animal que la DGT registró en vías interurbanas en 2025: fecha y hora del "
        "parte, provincia, municipio (solo los de 5.000 habitantes o más), carretera y kilómetro, el animal y si era "
        "silvestre o doméstico, y las víctimas a 30 días. Sin Cataluña ni el País Vasco, sin calles ni travesías.",
        "used_for": ["Lente y panel «Accidentes con animales»"],
    },
    "ign_hitos": {
        "title": "Hitos kilométricos de la red de carreteras, con el nombre de cada carretera",
        "publisher": "Instituto Geográfico Nacional / CNIG (Red de Transporte; CartoCiudad)",
        "license": "CC BY 4.0 scne.es (hitos); CC BY 4.0 www.scne.es/productos.html#CartoCiudad (nombres)",
        "description": "Cada hito kilométrico de carretera de la Red de Transporte del IGN (MarkerPost de INSPIRE, "
        "OGC API Features): su carretera, su kilómetro entero y dónde está. El nombre de cada carretera sale del "
        "geocodificador inverso de CartoCiudad en uno de sus hitos, y solo vale si la respuesta da el kilómetro de ese "
        "mismo hito y no es el 0.",
        "used_for": ["Lente «Accidentes con animales»: cada accidente en su carretera y kilómetro"],
    },
    "osrm_contraste": {
        "title": "Rutas en coche de OSRM sobre OpenStreetMap para una muestra de las rutas de CartoCiudad y para "
        "trayectos largos",
        "publisher": "FOSSGIS e.V. (routing.openstreetmap.de, OSRM), colaboradores de OpenStreetMap",
        "license": "Rutas de OSRM sobre datos de OpenStreetMap, ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "El mismo origen y destino que una muestra fija de las rutas en coche de CartoCiudad (diez por "
        "tramo de longitud, y todas las que salen de Carmona), calculados con el perfil de coche de OSRM sobre "
        "OpenStreetMap: metros y segundos, sin tráfico; y 40 trayectos largos entre los municipios más poblados de "
        "las provincias peninsulares, diez por tramo de distancia en línea recta. Se usa solo para comparar otros "
        "tiempos; ningún tiempo del mapa sale de aquí.",
        "used_for": ["Lentes de hospital y de urgencias: cómo se comparan los tiempos de CartoCiudad con un "
                     "navegador sobre OpenStreetMap",
                     "Lente de rutas: cómo se comparan los tiempos en coche del mapa con los de OSRM"],
    },
    "osm_carreteras": {
        "title": "Carreteras de OpenStreetMap en España (shapefiles libres de Geofabrik, capa de carreteras)",
        "publisher": "Colaboradores de OpenStreetMap; extractos de Geofabrik GmbH",
        "license": "ODbL 1.0 (© colaboradores de OpenStreetMap)",
        "description": "La capa de carreteras de los shapefiles libres de Geofabrik para las 17 comunidades, Ceuta, "
        "Melilla y Canarias: de autopistas a carreteras sin clasificar y sus enlaces, con el límite de velocidad "
        "(maxspeed) y la matrícula (ref) de OSM. Cada extracto pasa un poco de su frontera, así que vienen también "
        "carreteras de Portugal, Francia y Andorra cerca de España. Las carreteras principales que un coche no puede "
        "usar se quitan por su identificador de OSM, de una consulta a Overpass (OpenStreetMap, ODbL).",
        "used_for": ["Lente «En coche desde» y panel «De A a B»",
                     "Lente ¿A cuánto la playa?: el tiempo en coche hasta la costa",
                     "Lente «¿Tren o coche?»: el tiempo en coche"],
    },
    "csn_radon": {
        "title": "«Mapa del potencial de radón de España» (geodatabase de ArcGIS)",
        "license": "Sin licencia abierta. El aviso legal del CSN prohíbe el uso sin su autorización expresa, salvo que "
        "«los contenidos que sean considerados como datos abiertos en la Sede Electrónica y publicados según lo "
        "previsto en el RD 1495/2011 [...] podrán ser objeto de reproducción siempre que los contenidos permanezcan "
        "íntegros y sea citada la fuente de los mismos»; este mapa no tiene registro de datos abiertos. Se usa con las "
        "condiciones generales de la Ley 37/2007, art. 8 (sin desnaturalizar su sentido, citando la fuente y la fecha "
        "de la última actualización: versión 1.1 del fichero, 20-01-2023), según nuestra lectura, que el CSN aún no ha "
        "confirmado; cita que pide el CSN: «Mapa del Potencial de Radón de España CSN, 2017»",
        "description": "Las cinco clases de potencial de radón del mapa del CSN de 2017: menos de 100, 101-200, "
        "201-300, 301-400 y más de 400 Bq/m³, el nivel de radón que supera uno de cada diez edificios en planta baja "
        "o primera. El CSN lo hizo con medidas en viviendas, el mapa MARNA de radiación gamma natural y el mapa "
        "litoestratigráfico. Es una estimación por zonas: en sus preguntas frecuentes, el CSN dice que no sustituye a "
        "medir una casa. Cita, "
        "como pide el CSN: «Mapa del Potencial de Radón de España CSN, 2017».",
        "used_for": ["Lente «Radón en casa»"],
    },
    "cte_radon": {
        "title": "Código Técnico de la Edificación, DB HS 6, Apéndice B: «Clasificación de municipios en función del "
        "potencial de radón» (Real Decreto 732/2019)",
        "license": "Texto legal, excluido de la propiedad intelectual (Ley de Propiedad Intelectual, art. 13); "
        "condiciones de reutilización del BOE (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion): "
        "reutilización citando «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» con un enlace a "
        "https://www.boe.es, sin dar a entender que la obra es oficial",
        "description": "Los municipios donde el código técnico pide protección frente al radón en los edificios nuevos "
        "y en algunas obras en edificios existentes, en zona I y zona II, como los lista el apéndice del DB HS 6 a partir de las medidas del CSN. La zona II es "
        "lo que la Instrucción IS-47 del CSN (2025) llama términos municipales de actuación prioritaria. Casados con "
        "los municipios de SIANE por nombre dentro de cada provincia.",
        "used_for": ["Lente «Radón en casa»: la zona del CTE de cada municipio en el tooltip"],
    },
}


def source(entry: dict) -> dict:
    """A sources.json entry in Spanish and English: each field SOURCES translates is a Text of the Spanish and the
    source's own English (pipeline/sources/es), item by item for `used_for`; the others stay as the source gives them."""
    out = {**entry, "vintage": vintage(entry.get("vintage"))}
    for key, es in SOURCES.get(entry["id"], {}).items():
        en = entry.get(key)
        if key == "used_for":
            if len(es) != len(en or []):
                raise ValueError(f"{entry['id']}: used_for has {len(es)} items in Spanish and {len(en or [])} in English")
            out[key] = [tr(a, b) for a, b in zip(es, en)]
        elif not en:
            raise ValueError(f"{entry['id']}: no English {key} for the Spanish one")
        else:
            out[key] = tr(es, en)
    return out

