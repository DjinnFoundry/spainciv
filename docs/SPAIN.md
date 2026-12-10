# spainciv: Spain on the usaciv map

`uv run python -m pipeline all --country es` builds Spain into `sites/es/data/`; `uv run python -m pipeline serve
--country es` shows it. The US build is unchanged (`--country us` is the default). What makes a map one country or
the other is in `pipeline/countries/` (projection, hex size, levels, currency, output folders); Spain's sources are in
`pipeline/sources/es/`, its builder in `pipeline/build/spain.py`.

Decisions (and why) are in `DECISIONS.md`, what is missing in `ROADMAP.md`, what changed in `CHANGELOG.md`.

## Language

The Spanish site is in Spanish and English (DECISIONS A17, A20–A23, E72). The language shown is the one in the URL
(`#lang=en`), else the one the visitor last picked (`localStorage`), else the first of the browser's languages the
site has, else Spanish; a small button at the end of the top bar switches (the page reloads in the other language) and
the shareable URL carries `lang=`, so a link opens in the sender's language (`web/js/app/country.js`,
`web/js/ext/lang/`). The US map has one language and no switch.

- **Interface**: `t(key)` in `web/js/i18n.js`. The Spanish table (`web/js/i18n/es/`) is written for Spain; the English
  one (`web/js/i18n/en/`) is usaciv's, about the United States; Spain in English reads `web/js/i18n/en-ES/` first,
  the keys whose English differs for Spain (provinces, municipalities, the Padrón, €), and falls back on `en`.
- **Numbers**: the language's locale (`Country.locales`): es-ES ("1,6 M", "35.000 €", "12,3 %", "1,5 B €" with B =
  billón) and en-IE for English ("1.6M", "€35,000", "12.3%", "€1.5T"). Numbers inside data texts are written by the
  pipeline in each language (`pipeline/core/lang.py`, `num`).
- **Data texts**: Spain's builders write every generated text as a `Text` in both languages (`tr(es, en)`). Each data
  file is written in Spanish, and `<name>.en.json` beside it holds only the English texts that differ, at the same
  path; the browser lays it over the file when the page is in English (`web/js/app/data.js`). Values are never
  repeated, so the overlays are small. A builder that rewrites another's file reads it with `load_web(...,
  texts=True)`. The tables shared with the US builders are translated in `pipeline/build/texts_es.py`; the Almanac's
  source entries take their English from the sources themselves (`pipeline/sources/es`).
- **Names**: a name taken from a source stays as the source writes it, in both languages (places, people, dishes,
  fiestas, denominations, museums, plants, mines); the map translates only the words it adds around it (E72).
- **Page**: the head, the social card and the credits are written in Spanish, the language of the data, because link
  previews never run the page; in English the page swaps its credits and description when it loads. The Unciv page is
  `jugar.html` in Spanish and `play.html` in English.

`tests/test_i18n.py` checks that every key and every data text exists in both languages, that no common English word
is left in the Spanish data and no Spanish one in the English view, and that the English for Spain does not speak of
the United States. A new interface string goes into `es`, `en` and, if its English is about the US, `en-ES`; a new
Spanish source gets its Almanac entry in `texts_es.SOURCES`; a new builder text is a `tr()`.

## Page settings for Spain only

Four flags of `Page` (`pipeline/countries/base.py`), written into the page settings by `pipeline/site.py` like
`game`, `sunset` and `compare`; the US page has no `Page` and keeps its look (DECISIONS A112).

- `welcome`: «Por dónde empezar» (`web/js/ext/welcome`), a card with doors to the daily game, «¿Dónde te mudarías?»
  and the advisors, each shown only when the map has it. It opens on a visit whose link carries no view (no hash key
  but `lang`) until it is closed once (`localStorage` key `spainciv.welcome`); the help dialog opens it again (E327).
- `phone_labels`: on phones (700 px or less) every button of the bottom bar shows its name under its icon, in two lines
  at most (E329).
- `credits_fold`: on phones the credit strip shows whole on load, OpenStreetMap's credit included, and folds to the
  licence notices on the first pan, tap, zoom or map key; a button opens and closes it from then on
  (`web/js/ext/credits`, E330, F137).
- `share_source`: the share image prints the lens's source and vintage under its legend, as the legend writes them
  (names give way to their acronyms or are shortened; only horarios_tren's long vintage keeps just its timetable
  date), and moves the data credit to the map's bottom-right corner, above the licence notices (E331, E332).

## Legend

Spain's lens legend compares (`web/js/ext/compare`, on because `Page.compare` is set; DECISIONS A63). Hovering a hex
puts a tick on the histogram at its value and a line under it: its value and the share of hexes strictly below it,
rounded down («el valor más alto» or «el valor más bajo» at the ends, the number of hexes below under 1 %), plus the
share with the same value when that is 10 % or more. A lens with Spain's own figure (`national`, E204) has a dashed
«ES» tick and a line saying how the figure was made: the source's own, the mean per resident of the municipalities
with a figure, the mean of the hexes, or the residents of the hexes over their land. «Por habitante» counts residents
instead of hexes (`habitantes.json`, loaded on first use; E205) and is remembered per browser once the file is in. A
selected province, from a click or a link, draws its bars as an outline over Spain's, scaled to its own tallest bar;
Ceuta and Melilla (one hex each) get only the line. On a categorical lens the hovered hex's swatch is outlined and
the line gives its category's share. Phones have no hover, and a selected province's sheet covers the legend, so on a
phone the legend shows Spain's line and the button only: the hover line and the province outline are desktop-only.

## Sources

| Source id | Publisher | Licence | Used for |
|---|---|---|---|
| `siane` | IGN SIANE (Atlas Nacional de España) 1:3M, via rOpenSpain/mapSpain (pinned commit) | CC BY 4.0: Atlas Nacional de España (ANE), ign.es | Municipality and province outlines, municipal capitals (city positions); the coastline of «¿A cuánto la playa?» (F131) |
| `natural_earth_es` | Natural Earth 1:10m | Public domain | Neighbouring countries, lakes, rivers; the land borders «¿A cuánto la playa?» takes out of the coast (F131) and the neighbours' coasts it measures to (F133) |
| `natural_earth_roads_es` | Natural Earth 1:10m roads and railroads | Public domain | Motorways, main roads and railroads on the map |
| `etopo_es` | NOAA NCEI ETOPO1 via ERDDAP | Public domain | Relief, sea depth |
| `noaa_solar` | NOAA Global Monitoring Laboratory, Solar Calculator: "Solar Calculation Details" (after Meeus, *Astronomical Algorithms*), https://gml.noaa.gov/grad/solcalc/calcdetails.html; the page and the calculator's `main.js` are cached, nothing else is processed | Public domain | The Sun and clock lens, worked out in the browser for each hex (DECISIONS E84); its quick pick «Cenar con luz» (sunset on 21 June): for Fisterra and Maó, the year's latest sunset and the end of civil twilight, with the sun's centre 6° below the horizon as the U.S. Naval Observatory defines it ("Rise, Set, and Twilight Definitions", https://aa.usno.navy.mil/faq/RST_defs) (E315, E316) |
| `nasa_eclipses` | NASA Eclipse Web Site (Fred Espenak, GSFC): Besselian elements and path tables of the solar eclipses of 12 August 2026, 2 August 2027 and 26 January 2028, https://eclipse.gsfc.nasa.gov/SEbeselm/SEbeselm2001/ and /SEpath/SEpath2001/ | NASA material, not under copyright; credit «Eclipse predictions courtesy of Fred Espenak, NASA/Goddard Space Flight Center, from eclipse.gsfc.nasa.gov» | «Eclipses de Sol»: each hex's contacts, maximum, covered share and central duration, worked out by `pipeline/build/besselian.py` (DECISIONS A170, F168) |
| `ign_eclipses` | IGN/OAN, «Eclipses visibles en España 2026, 2027 y 2028», one table of 8,131 municipalities per eclipse, https://eclipses.ign.es/ | Reuse allowed citing «© Observatorio Astronómico Nacional. Instituto Geográfico Nacional, 2025» and the date (November 2025) | Only the check of the eclipse calculation, municipality by municipality: no hex value or tooltip comes from it; the panel's fold quotes its duration at the longest central phase and the comparison (E456) |
| `hora_oficial` | Spain's legal clock: Real Decreto 236/2002 on summer time (BOE-A-2002-4221), https://www.boe.es/buscar/doc.php?id=BOE-A-2002-4221; the Orden of 7 March 1940 that moved the peninsula to UTC+1 (BOE no. 68), https://www.boe.es/datos/pdfs/BOE/1940/068/A01675-01676.pdf; P. Planesas, «La hora oficial en España y sus cambios», Anuario del Observatorio Astronómico de Madrid 2013 (IGN), https://astronomia.ign.es/rknowsys-theme/images/webAstro/paginas/documentos/Anuario/lahoraoficialenespana.pdf; cached, nothing else is processed (the IGN server chains to HARICA, `pipeline/sources/es/tls.py`) | Laws and regulations carry no copyright (art. 13 TRLPI) and BOE content is reused with attribution; the IGN article is cited, not redistributed | The official clock of the Sun and clock lens and the clocks «¿Y si cambiamos la hora?» imagines; the Explorer line on how far official time runs ahead of the sun (E409-E412, F157) |
| `corine` | Copernicus CLC 2018, read from the IGN/IDEE land-cover WMS by legend colour | CC BY 4.0 (IDEE); Copernicus free, full and open data policy | Land cover |
| `audes` | Ministerio de Vivienda y Agenda Urbana, Atlas Digital de las Áreas Urbanas: large urban areas 2025 and their municipalities | Public-sector information, reuse citing the source (Ley 37/2007) | Cities (urban areas) and their members |
| `oapn_parques` | OAPN (Red de Parques Nacionales), boundaries via its WFS | Public-sector information, reuse citing the source (Ley 37/2007) | National Park wonders, protected land |
| `wikidata_es` | Wikidata SPARQL: World Heritage sites, cathedrals, museums, Bienes de Interés Cultural, castles (Q23413 and subclasses) and bullrings (Q1193438 and subclasses), without the demolished (P576) | CC0 | World Heritage and cathedral wonders; heritage, museums, castles and bullrings lenses (named in the tooltip) |
| `wikidata_personajes` | Wikidata SPARQL: people (Q5) whose place of birth (P19) has Spain, or a historical polity of the peninsula, as its country; their occupations (P106), positions (P39), Nobel Prizes (P166), canonization status (P411), sitelinks, dates (P569, P570) and birthplace coordinates (P625, or those of the place it is in, P131) | CC0 | Great people lenses (people per hex, main category per hex) and the people in the search box: 19 categories with a fame threshold each (DECISIONS E58, F27); their dates of birth and death place them in time for the timeline of who was alive each year (E105); the Unciv mod's great people take the names of the dead born in their community (`pipeline/build/spain_unciv_personajes.py`, A315) |
| `wikidata_maravillas` | Wikidata SPARQL: the Tower of Hercules, the Aqueduct of Segovia, the Mosque-Cathedral of Córdoba, the Cathedral of Santiago de Compostela, El Escorial, the Sagrada Família, the Guggenheim Museum Bilbao and the Alhambra, with their labels and aliases in Spanish and English, inception (P571, value, precision and rank) and coordinates (P625) | CC0 | The Unciv mod's buildable wonders: names, date (which sets the era) and municipality (which sets the community with the home bonus) (E259, E260, F108) |
| `aena_airports` | AENA traffic 2025 (XLSX) + OurAirports positions (public domain) | Aena legal notice; OurAirports public domain | Airports |
| `puertos_estado` | Puertos del Estado: traffic 2025 by Port Authority (XLSX) + service areas (WFS, CC BY 4.0) | Puertos del Estado legal notice; WFS CC BY 4.0 | Ports |
| `siiu_universidades` | SIIU (Ministerio de Ciencia, Innovación y Universidades): students by centre 2024-25 and centre municipalities (XLSX) | Reuse citing the Ministry | Great-university wonders |
| `power_plants_es` | powerplantmatching (PyPSA, pinned commit) + OpenStreetMap power plants on the Canary Islands | CC BY 4.0; ODbL 1.0 | Power plants (resources); renewable capacity lens, with solid biomass (DECISIONS F62) |
| `global_wind_atlas` | Global Wind Atlas 4.0 (DTU Wind and Energy Systems, World Bank Group / ESMAP, data by Vortex): mean wind speed at 100 m, country GeoTIFFs of Spain and Morocco (BigTIFF, Zstandard, read with `core/tiff.py` and `core/zstd.py`) | CC BY 4.0, with the credit text of its Terms of Use; downloaded by hand unless `GWA_DOWNLOAD=1`, as its Terms of Use forbid robots | Wind lens; energy advisor; the Unciv Wind Resource (DECISIONS F95, A71, A314) |
| `pvgis_irradiacion` | EC JRC, PVGIS 5.3: average annual global horizontal irradiation 2005–2023, PVGIS-SARAH3 (DOI 10.2905/JRC.A6GJ5R0) | CC BY 4.0 | Solar irradiation lens; energy advisor; the Unciv Solar Resource (DECISIONS F61, A314) |
| `miteco_zonificacion_renovables` | MITECO, DG de Calidad y Evaluación Ambiental: «Zonificación ambiental para la implantación de energías renovables: eólica y fotovoltaica», model 2024, the two classified rasters (25 m, LZW GeoTIFF in UTM 30 and 28, read with `core/tiff.py` and `core/lzw.py`) | Reuse with attribution under the miteco.gob.es legal notice (Ley 37/2007) | «Pon tu parque»; the Unciv wind and sun leave out the tiles mostly in «máxima» (DECISIONS F218, F219, A236, A314) |
| `igme_minas` | IGME: Estadística Minera de España 2019 active workings (XLSX published with Panorama Minero 2022), placed at the matching deposit of IGME's BDMIN (ArcGIS REST) | IGME licence of use: free reuse citing the source (Ley 37/2007) | Mines (resources); for the Unciv map, every working by substance and municipality and BDMIN's large and medium deposits of coal, uranium, bauxite, iron, gold, copper and silver |
| `calidad_diferenciada` | eAmbrosia EU register (every Spanish name) + MAPA "Calidad diferenciada" areas (OGC API, 2017) + the areas of the names MAPA has not mapped, read from their EU single documents (EUR-Lex) and specifications into `data/calidad_diferenciada_zonas.csv` as communities, provinces, islands or municipalities | CC BY 4.0; specifications: official texts | Food & drink lens; Unciv resources |
| `pleiades_iberia` | Pleiades: peoples of ancient Iberia (points) and the regions named after peoples | CC BY 3.0 | Ancient peoples lens |
| `lenguas_es` | Navarre language zones (IDENA WFS) + Llei 4/1983 art. 36 (BOE API) | CC BY 4.0; legal text | Languages lens |
| `boe_lrbrl` | Ley 7/1985 de Bases del Régimen Local, art. 26.1, in the wording of Ley 27/2013 (BOE-A-2013-13756, in force since 31 December 2013), read from the BOE's consolidated-text API (XML) | Legal text, no copyright (art. 13 TRLPI); BOE reuse citing it | «Tres ciudades»: the ranks of a city and the services each opens (DECISIONS F282) |
| `bandera_azul` | ADEAC Blue Flag 2026-27 list (PDF read into a CSV in the repo by `tools/bandera_azul_pdf.py`) | © ADEAC, cited | Blue Flag beaches lens: which beaches, in which municipality |
| `imserso_termalismo` | Imserso, in the BOE: annex III of the call of the Thermal Programme for 2027 (BOE-A-2026-23163, 4 November 2026), read from the BOE's XML: 87 rows (spas, some with several lodgings), treatment codes and their legend, the price of a ten-day stay in each month from February to December, months scheduled, free shuttle; and from the articles the 199,000 places, the length of a stay and the Imserso's amount per place. `process` fails on any other shape | BOE reuse conditions (standard licence of 27 June 2024): reuse citing the source, no endorsement | Imserso spas lens: the spas of the programme, at their municipality's capital; the Unciv Spa Waters (A315) |
| `boletin_hidrologico` | MITECO Boletín Hidrológico: BD-Embalses (Access database in a zip, weekly since 1988, provisional), read by `pipeline/core/mdb.py`, and the Boletín map's two ArcGIS layers, `Embalses_Mapa` (reservoir points) and `DDHH` (the 16 basins) | Public-sector information, reuse citing the source and keeping its update date (Ley 37/2007; MITECO legal notice) | Reservoirs lens: water held by basin and reservoir, week by week (E91, F37) |
| `wikidata_presas` | Wikidata SPARQL: reservoirs (Q131681) and dams (Q12323), with subclasses (which tree each item is in), in Spain with coordinates, labels and aliases in es/ca/gl/eu | CC0 | Reservoirs lens: the position of 12 reservoirs the Boletín no longer reports (E91) |
| `miteco_calidad_aire` | MITECO, Evaluación de la calidad del aire en España: the 2025 workbook (version 1 of 30-09-2026), the 2019 workbook revised in May 2024 and the 2025 station metadata (XLSX); sheet `C_F_Reg_eval` read by header name | Public-sector information, reuse citing the source and keeping its update date (Ley 37/2007, RD 1495/2011 art. 7; MITECO legal notice) | Air pollution lenses (NO₂, PM2.5, ozone days): only hexes with a station are coloured, with their highest station; markers per station; the 2019 value of each station as a pre-COVID baseline (E181-E186, F70) |
| `miteco_prtr` | PRTR-España (MITECO): `PRTR_Espana_MITECO_emisiones2024.zip` (one XML of every complex's releases in 2024), `PRTR_Espana_MITECO_Complejos.zip` (the inventory of complexes, no coordinates) and the map page `gis.aspx`, whose markers give the positions, matched by folded name and postal code; all three regenerated daily, so the vintage names the download day | May be used in part or in full citing its origin (PRTR-España legal notice; Ley 37/2007); framing is not allowed | Chimney lenses (CO₂, NOx, SOx, PM10, NH₃, CH₄): declared tonnes to air summed per hex, one mark per complex, the chimneys panel; sector 7 (intensive farms) without names (E296-E302, F123) |
| `isciii_covid` | CNE (ISCIII): RENAVE's definitive COVID-19 files by province of residence and day, consolidated on 5 July 2023 (cases to 27 March 2022; admissions and deaths to 5 July 2023), with the metadata PDF. The ISCIII host answers 503, so `fetch` falls back to Internet Archive copies pinned by SHA256 | Spain's default reuse regime for public-sector information (Ley 37/2007, RD 1495/2011), David's decision (DECISIONS F98): cite "RENAVE, Centro Nacional de Epidemiología (ISCIII)" and the date of the data (consolidated 5 July 2023), no endorsement implied | COVID-19 lenses: weekly cases, hospital admissions and deaths per 100,000 by province (E237-E239) |
| `isciii_momo` | CNE (ISCIII): MoMo's daily mortality CSV (https://momo.isciii.es/public/momo/data, about 730 MB, rewritten every day), the heat-attributable deaths of Spain and the 52 provinces, all sexes and ages, from 1 January 2015; the last 28 days are corrected for late registrations and still move | No licence published; the ISCIII's legal notice reserves reproduction. **Pending David's decision** (DECISIONS F298): proposed, the same regime as F98, citing «MoMo, Centro Nacional de Epidemiología (ISCIII)» and the date of the data, no endorsement implied | «Muertes atribuidas al calor»: deaths MoMo attributes to heat per 100,000 by province, day by day from 16 May to 30 September (E704-E706) |
| `wikidata_playas` | Wikidata SPARQL: beaches (Q40080 and subclasses) in Spain with coordinates, their labels and aliases in the languages of Spain and the INE code (P772) of the places they are in (P131, transitive) | CC0 | Blue Flag beaches lens: each beach at its position, matched by name and municipality (`pipeline/build/spain_beaches.py`, DECISIONS E74, F33) |
| `osm_playas` | OpenStreetMap natural=beach with a name, one cached Overpass query (`out center`), ten name keys | ODbL 1.0 | Blue Flag beaches lens: the position of the beaches Wikidata does not match. MITECO's beach guide is not published any more (F33) |
| `gastronomia_es` | Spanish Wikipedia provincial cuisine categories, filtered to foods and drinks with Wikidata | CC BY-SA 4.0 (titles); CC0 | Regional dishes lens |
| `wikidata_recetas` | Wikidata SPARQL: Spanish food and drink items (P495 = Spain, or in a provincial cuisine category of `gastronomia_es`) with what they are made from (P186), the classes, materials and taxa of every ingredient (P279, P1582, P171), kinds of food (P31), countries of origin (P495, P17) and the EU register ids of protected names (P9854). Reads the `gastronomia_es` and `calidad_diferenciada` interims | CC0 1.0 | Recetario of «Tres ciudades» (`recetario.json`; DECISIONS A220-A223, A296, E522) |
| `fiestas_interes_turistico` | Secretaría de Estado de Turismo: the Fiestas de Interés Turístico Internacional and Nacional pages of turismo.gob.es, placed in their municipalities by `pipeline/sources/es/data/fiestas_interes_turistico.csv` | Public-sector information, reuse citing the source (Ley 37/2007) | Fiestas lens (90 Internacional, 164 Nacional; a fiesta on both lists counts once, as Internacional), party index; the Unciv fiestas ladder (DECISIONS E262) |
| `fiestas_autonomicas` | The autonomous communities' tourism departments: each one's official list of the fiestas it declares of tourist interest (open data of Andalucía and Castilla-La Mancha, registers and lists in HTML or PDF, bulletin orders of BOCYL, BON, BOCM, DOCM, BORM, BOA), transcribed with dates and placed in their municipalities by `pipeline/sources/es/data/fiestas_autonomicas.csv`, every row citing its document; lists that the standard library can read (Andalucía, Canarias, Cantabria, Extremadura, Galicia) must match the table | Public-sector information, reuse citing the source (Ley 37/2007) | Fiestas lens (1,042 regional fiestas of 15 communities, counted once when the State also declared them; none in Euskadi, Illes Balears, Ceuta and Melilla), party index (0.5 each), the fiesta calendar `fiestas.json` (DECISIONS E45, E81, F34); the Unciv fiestas ladder (DECISIONS E262) |
| `aemet_rocio` | AEMET ROCIO daily gridded data: ROCIO_IBEB temperature v1 (Amblar et al. 2020) and precipitation v2 (Peral, Navascués and Ramos 2017, AEMET Nota técnica 24) at 0.05°, ROCIO+_CAN at 0.025°; netCDF classic in tar.gz, 1990-2022 downloaded (about 0.9 GB, kept on the dataset disk), 1991-2020 averaged by spainciv for each point and month | AEMET Nota legal: reuse citing "Fuente: AEMET" | Climate this month: mean temperature, rain, frost days and tropical nights per hex (DECISIONS E96, E229, F41); Umbrella or not lens: days a year with 1 mm or more per hex, in five verdict steps cut at 40, 60, 90 and 130 days (E323, E325, F144) |
| `omm_normales_es` | WMO Climatological Standard Normals 1991-2020 of 83 Spanish stations submitted by AEMET, NCEI accession 0253808 v6.6; station positions from AEMET's station pages through `pipeline/sources/es/data/aemet_estaciones_omm.csv` | AEMET's terms (NCEI states none for the files) | Climate this month: each station's normals in the tooltip, sunshine hours at the 76 stations that measure them (DECISIONS E96, F41); Umbrella or not lens: each station's days with 1 mm or more next to its hex's (E324, F134) |
| `aemet_normales_provincias` | AEMET Estadística de Vigilancia del Clima, normal values 1991-2020 by province, community and peninsular Spain (`evc_normales_1991-2020.zip`, CSVs of 2024-10-22) | AEMET Nota legal: reuse citing "Fuente: AEMET" | Climate this month: the Walter-Lieth chart and its table, the month strip, hexes without a grid value, the check of the grid means (DECISIONS E96, F41) |
| `adaptecca_cmip6` | Escenarios-PNACC 2024 from the AdapteCCa viewer v2.0 (https://escenarios.adaptecca.es/): 11 CMIP6 models downscaled to ROCIO's grid (temperature by AEMET with RegBA, rain by IFCA, CSIC-UC with DeepESD-BA), 1971-2000 and 2011-2040, 2041-2070, 2071-2100 under SSP1-2.6, SSP2-4.5, SSP3-7.0 and SSP5-8.5; netCDF classic from the viewer's WMS `REQUEST=Export` (4,092 files, about 570 MB, on the dataset disk); the THREDDS netCDF-4 files hold the same data and are the fallback | CC BY 4.0 (each file's `license`); AdapteCCa's legal notice allows reuse citing the source and forbids its marks: cited by name, no logo | Climate this month, future mode: the change per hex, province and Spain, model agreement and range (DECISIONS E228, F93) |
| `ine_viviendas_turisticas` | INE table 39363 (experimental statistic on tourist dwellings, latest period: May 2026) | CC BY 4.0, citing INE | Tourist dwellings per 1,000 inhabitants lens, party index |
| `ine_turismo_moviles` | INE tables 53464 and 52048 (experimental statistics on tourism measured from mobile phones: trips by month and municipality of main destination, residents of Spain going to another province and foreign visitors; 2025, one Tempus request per month and table) | CC BY 4.0, citing INE | «Turistas por vecino» lens; «Turistas del mes» lens and its panel; an expedition card (F293) |
| `osm_bares` | OpenStreetMap amenity=bar and amenity=pub (no cafés), one cached Overpass query, `out center` | ODbL 1.0 | Bars per 1,000 inhabitants lens (coverage uneven: cities and coasts far better mapped than villages), party index |
| `osm_militar` | OpenStreetMap landuse=military and military=base, barracks, airfield, naval_base, training_area, range, danger_area, office, with boundaries, one cached Overpass query (`out geom`) | ODbL 1.0 | Military advisor and map layer (`pipeline/build/spain_military.py`): installations, branch from operator or name, tier from boundary area, the 15 largest training grounds as restricted ground, garrison cities (E67). Guardia Civil and police posts, civil and former sites are left out |
| `horarios_tren` | Four GTFS feeds read from their zips: Renfe high speed, long and medium distance and Renfe Cercanías and Rodalies (data.renfe.com), Ouigo (NAP file 1766 of the Ministerio de Transportes, or its Mobility Database copy without a key) and Iryo (unofficial compilation of iryo.eu by Clément Desouche, clementdesouche.fr/gtfs, downloaded from deryclem.github.io/iryo-gtfs/gtfs-iryo.zip). Renfe Feve's own file (NAP file 1131) only with `NAP_API_KEY` and when it covers the day; without it the Feve trains of Renfe's AV/LD file still count, and unused metre-gauge track is not judged | Renfe: CC BY 4.0 with the Ley 37/2007 conditions, «Origen de los datos: Renfe Operadora» and the file date; NAP: MITRAMS open-data licence, «Powered by MITRAMS» linked to transportes.gob.es (on the map's credit line); Iryo compilation: CC BY 4.0 | Hours to Madrid by train lens (`transit.json`): the trains of one weekday chosen from the files (DECISIONS E101, F42); «¿Tren o coche?» (`tren_coche.json`): the same day read both ways (F158); first and last train at each station and the day trip of «De A a B» (`primer_ultimo.json`, `ida_vuelta.json`), with the next day's trains before 03:00 (`night`, F222) |
| `osm_ferrocarril` | OpenStreetMap railway=rail and narrow_gauge ways without a `service` tag, one cached Overpass query (`out geom`), simplified to about 50 m, with railway, gauge, usage and operator | ODbL 1.0 | Hours to Madrid by train lens: passenger track and Adif track with no passenger train that day (E101, F43) |
| `ferrocarril_historico` | Universitat de Lleida, «Railways of Spain GIS (1848-2023)» (Esteban-Oliver & Martí-Henneberg, CORA, doi:10.34810/data917, version 1.0): six zipped shapefiles in EPSG:3034, lines and stations of the high-speed, Iberian and narrow-gauge networks with their years of opening, closure and reopening, fetched by Dataverse file id with the version's md5 (the host answers a browser User-Agent with a bot challenge; the pipeline's gets the files). Unprojected with `core/lcc.py`; km measured on the ellipsoid; four high-speed years corrected from `data/ferrocarril_historico_correcciones.csv`, each with an official note | CC BY 4.0; credit «Esteban-Oliver & Martí-Henneberg (2023), Railways of Spain GIS (1848-2023), CORA, CC BY 4.0», and the layout as derived from OpenStreetMap (ODbL) | The railway network in a year and When the railway arrived lenses (`tren_historia.json`; DECISIONS E266-E269, F110, F111) |
| `catastro_inspire` | Dirección General del Catastro, INSPIRE Buildings download service: the service feed `ES.SDGC.BU.atom.xml`, 52 territorial-office feeds and one zip per municipality (about 7,600), of which only `A.ES.SDGC.BU.{code}.building.gml` is read (bu-ext2d 2.0, ISO-8859-1; EPSG 25829, 25830, 25831 or 32628 by the feed entry's category). Year: `beginning`, the oldest construction unit still standing. TLS by FNMT (`tls.FNMT_SERVIDORES_SEGUROS`); folder names percent-encoded; a wrong link answers HTTP 200 with an HTML page, so every download must start with `PK`. One file a second over one connection | «Licencia de acceso y uso de los servicios y conjuntos de datos INSPIRE de la DG del Catastro» v1.0 (2016): free use, commercial included, of transformed information only, naming the DG del Catastro as author and owner; the originals are not redistributed and the product is not called cadastral | «Edificado en…» and «Año en que se llegó a la mitad de lo edificado hoy» lenses (`edificado.json`; DECISIONS A376-A378, E686-E688, E710-E712, F292) |
| `navarra_edificios` | Gobierno de Navarra, INSPIRE Buildings Atom feed of the Registro de la Riqueza Territorial: about 280 zipped GML (bu-core2d 4.0, EPSG:4258 written lat lon). Year: `beginning` | CC BY 4.0 (the feed's `<rights>`), «Información geográfica propiedad del Gobierno de Navarra» | «Edificado en…» and «Año en que se llegó a la mitad de lo edificado hoy» lenses (`edificado.json`; DECISIONS A376-A378, E686-E688, E710-E712, F292) |
| `bizkaia_edificios` | Diputación Foral de Bizkaia, INSPIRE Buildings Atom feed: one zip per municipality (112; bu-base 4.0, EPSG:4258 lat lon). Year: `end`, the only date it publishes; the same tags under dateOfDemolition and dateOfRenovation are not read | Free access citing «©Bizkaiko Foru Aldundia» (the feed's `<rights>`) | «Edificado en…» and «Año en que se llegó a la mitad de lo edificado hoy» lenses (`edificado.json`; DECISIONS A376-A378, E686-E688, E710-E712, F292) |
| `araba_edificios` | Diputación Foral de Álava, INSPIRE Buildings Atom feed: `BU_4258_GML.zip`, a GML per municipality (bu-base 4.0, EPSG:4258 lat lon). Year: `anyPoint` | «No se aplican condiciones» (the feed's `<rights>`); credited as Diputación Foral de Álava | «Edificado en…» and «Año en que se llegó a la mitad de lo edificado hoy» lenses (`edificado.json`; DECISIONS A376-A378, E686-E688, E710-E712, F292) |
| `gipuzkoa_edificios` | Diputación Foral de Gipuzkoa (b5m), INSPIRE Buildings Atom feed: `ES.GFA.BU.zip`, one 1 GB GML (bu-ext2d 4.0, EPSG:3042 written northing first). Year: `end`, on 62,566 of its 125,206 buildings | CC BY-SA 4.0 («Open access - Creative Commons Citation: CC-BY-SA», the feed's `<rights>`); `edificado.json`, which sums it by hex, is published under CC BY-SA 4.0 (E711) | «Edificado en…» and «Año en que se llegó a la mitad de lo edificado hoy» lenses (`edificado.json`; DECISIONS E711, F292) |
| `mapa_trafico` | Ministerio de Transportes y Movilidad Sostenible, Mapa de Tráfico 2024 (Plan Nacional de Aforos): the zip of the viewer's «Descargar capas» button (`api/stations/DownloadZipFile`, shapefile of the 7,259 stretches of the Red de Carreteras del Estado with IMD total, light and heavy and their station code, ETRS89 / UTM 30N) It answers only a browser User-Agent with the viewer's Referer, and serve the year in the `Report-Year` header, pinned to 2024 | Reuse allowed, commercial or not (transportes.gob.es/ministerio/aviso-legal): cite «Origen de los datos: Ministerio de Transportes y Movilidad Sostenible» and the date of last update (the layer's date in the zip, 9 December 2025) | Road traffic and Heavy vehicles lenses and their network; commerce advisor's heavy vehicles block (`traffic.json`, DECISIONS E166, E167, F65) |
| `aforos_navarra` | Gobierno de Navarra, IDENA WFS layer `INFRAE_Lin_AforoTrafico_DT` (traffic counts by stretch of Navarre's roads, GeoJSON in lon/lat): only the rows of 2024 (the layer also has 2025) and only autopistas, autovías, vías desdobladas, carreteras de altas prestaciones and roads of general interest; the AP-68, on the State's map, is taken from there. The layer does not define a heavy vehicle: Navarre's are as it counts them | CC BY 4.0, «Información geográfica propiedad del Gobierno de Navarra» | Road traffic lenses: Navarre (E167, F66) |
| `wikidata_militar` | Wikidata SPARQL: barracks, military academies, air, naval and military bases, arsenals, training grounds and military hospitals in Spain with coordinates, operator (P137) and branch (P241), without the dissolved (P576) or historic military sites | CC0 | Links the OSM installations to their Wikidata item (within 1.5 km or inside the boundary) and gives the branch OSM lacks |
| `catastro_municipios` | Dirección General del Catastro, "Datos municipios": `URBANA2026.xls` and `RUSTICA2026.xls` (BIFF8), one row per common-regime municipality by INE code, as of 31 December 2025; the foral territories are not included | Reproduction permitted citing the origin expressly (Catastro, aviso legal) | Land value, age of the cadastral valuation and rustic land value lenses; Prosperity advisor; the thirteen uses of urban properties for the «Residencial, comercial, industrial» lens and the commerce criterion of «¿Dónde te mudarías?» (F162) |
| `mivau_precio_suelo` | Ministerio de Vivienda, Estadística de Precios de Suelo in the Transportes statistics bulletin: tables 4 (price per m²) and 1 (sales), by province and quarter (BIFF8) | Public-sector information, reuse citing the source and the date of last update (Ley 37/2007): the vintage gives the later of the two workbooks' Last-Modified («actualizado el 9 de octubre de 2026»), shown in the advisor's sources and the Almanac | Prosperity advisor: price of urban land sold, by province (the median of the last four quarters) |
| `siu_clases_suelo` | Ministerio de Vivienda y Agenda Urbana, Sistema de Información Urbana: the ArcGIS REST service `SIU/CLASES_DE_SUELO` (21,961 polygons, one per municipality, class and NuclRural; lon/lat simplified to 0.0005°, 44 pages of 500) and the ZIP «Datos alfanuméricos SIU - Excel» of 26 November 2026 (`clases_suelo_mun.xlsx`, `clases_suelo_nac.xlsx`, `plan_mun.xlsx`) | CC BY 4.0, citing «© Dir. Gral.Arquitectura, Vivienda y Suelo - Ministerio de Fomento» (IDEE INSPIRE records `spamfomplaneamientourbanistico2015` and `spamfomwfsvivenda`) | Urban land, land zoned for development and age of the town plan lenses; Land advisor: land classification |
| `miteco_masas_subterraneas` | MITECO, Dirección General del Agua: shapefile «Estado de las masas de agua subterránea PHC (2022-2027)» (804 bodies, 1:25.000, updated 15 June 2025; downloaded by hand because the link asks for an ALTCHA challenge, adopted with its pinned SHA-256) and the open-data CSV `groundwaterbody-estado-masas.csv` (WISE schema), which must agree body by body | CC BY 4.0 (CKAN records), citing «© Ministerio para la Transición Ecológica y el Reto Demográfico» | Groundwater lens; Land advisor: groundwater |
| `mapa_panel_hogares` | Ministerio de Agricultura, Pesca y Alimentación: Panel de consumo alimentario en hogares, the annual workbooks on the Censo 2021 base for 2022-2025 (sheets `CONSUMOXCÁPITA` and `VOLUMEN`; links found on the series page by name), kilos or litres per person for Spain and the 17 communities, from 12.500 households; no Ceuta or Melilla | Reuse without express authorisation citing the source and keeping the update date (MAPA legal notice, Ley 37/2007) | Pantry lens and panel; Prosperity advisor: household pantry; Expeditions |
| `miteco_escasez` | MITECO, Observatorio Nacional de la Sequía: the Annex 3 tables of the eight November drought and scarcity reports 2019-2026 and of the June 2026 one (scenario by cell colour, read by hand with `tools/escasez_pdf.py`), and the Dirección General del Agua's scarcity-unit polygons (ArcGIS Online `ESCASEZ_UT_corr`, served by EMGRISA) | Public-sector information, citing the source and date (Ley 37/2007); the polygons' item states no licence and is reused as the AGE's public-sector information, citing MITECO and EMGRISA (F159) | Water scarcity lens; Land advisor; What's new; Unciv drought |
| `inpro_rogativas` | INPRO, the International Pro pluvia Rogation database (Domínguez-Castro et al., of the Universidad de Zaragoza, the CSIC and other centres; *Scientific Data* 8, 186, 2021, doi 10.1038/s41597-021-00952-5): `INPROdataset_FDC.csv` from figshare (article 14054246 v1), 3,536 dated rogations for rain 1333-1949 with place and coordinates, Windows-1252, pinned by SHA256 | Dataset CC0; paper CC BY 4.0 | The Unciv drought's rogation: its Civilopedia line, the play page and the README count the 2,824 records at 79 places that fall in Spain (DECISIONS A228, A229, E528, E529, F214) |
| `miteco_calidad_zonal` | MITECO, Subdirección General de Energía Eléctrica, GECOS public data (the CEL application the Ministry's page links moved there): one page a year of `ConsultaIndicesAgregados` by province (TIEPI and NIEPI by zone and cause, 2003-2021) and Spain's two files of `DescargaDatosIndices` | Public-sector information offered for free download under the reuse initiative, citing the source (Ley 37/2007, RD 1495/2011 art. 7; MITECO legal notice); MITECO does not endorse the map | Power cuts lens; Energy advisor; Unciv blackout |
| `sica_ruido` | MITECO, SICA: the 4th-round strategic noise maps Spain delivered to the European Commission (EEA DF4_8 GeoPackages; https://sicaweb.miteco.gob.es/datos-geoespaciales/4a-fase/), 130 files of 133, pinned in `data/sica_ruido_4f.csv`, kept as the Lnight contour and exposure tables only; plus SICA's API lists of units and institutions | Reuse citing the source (Ley 37/2007, RD 1495/2011 art. 7; MITECO legal notice); maps by each competent authority under Ley 37/2003 and Ley 27/2006; only hex shares and official counts are published, never the contours; MITECO does not endorse the map | Night noise lens and panel |
| `mivau_valor_tasado` | Ministerio de Vivienda, appraised value of free-market housing per m² (CSV VDP006_01), latest quarter with all 52 provinces | Public-sector information, citing the source | Home value lens, by province |
| `simo_aceite` | MAPA, «Informe final de la situación de mercado del sector del aceite de oliva», campaign 2024/25 (Excel, closed 7 May 2026): SIMO, the census of olive oil installations run by MAPA through AICA. Mills (and those that declared), tonnes of oil made and bottlers by province or SIMO group («TODAS», «OTRAS»), Spain's balance. URL and campaign pinned (`CAMPAIGN`) | The file's notice: reuse in part or whole without express authorisation, citing the source | «Del olivo a la botella» lens, Commerce advisor (olive oil section and two voices), the Unciv olive mill's Civilopedia (DECISIONS A156, E425-E428, F161) |
| `aeat_comercio_exterior_territorial` | AEAT, foreign trade statistics: the twelve monthly territorial files in euros (cents), chapters 01-24, October 2024 to September 2025 (fixed width, header checked; 2024 final, 2025 provisional). Olive oil (NC 1509) and, apart, pomace oil (NC 1510) shipped abroad, EU included, by province of origin: where the goods were obtained, made or processed or, failing that, where they were sold or shipped from (the AEAT's foreign trade methodology note; for the EU, Intrastat, BOE-A-2022-1361, 4.1.2.3). DataComex is not used: its province data needs a login | AEAT reuse conditions: any purpose, citing the source and its last update, without changing its meaning | «Del olivo a la botella» lens and the Commerce advisor (F161) |
| `eptmc` | Ministerio de Transportes y Movilidad Sostenible: Encuesta Permanente de Transporte de Mercancías por Carretera 2025, annual tables (BIFF8 .xls read by `pipeline/core/xls.py`; tables 6.3, 6.7, 6.8, 7.5). The download sends a desktop-browser User-Agent: the ministry's firewall answers 403 to scripted ones | Ministry reuse conditions (Ley 37/2007, transportes.gob.es/aviso-legal): the page cites «Origen de los datos: Ministerio de Transportes y Movilidad Sostenible» with a link and the workbook's update date (its Last-Modified, `updated` in trade.json) | Trade routes and the Commerce advisor (`pipeline/build/spain_trade.py`): tonnes between the autonomous communities by road, Spanish trucks over 3.5 t. Communities, not provinces: the survey is representative only at that level. The 30 largest pairs of the 15 mainland communities, both directions summed, drawn straight between the communities' anchors; average haul = tonne-km ÷ tonnes. Flows with the Balearic and Canary Islands, Ceuta and Melilla are not significant (`..`), kept as null: those communities have totals, no routes and no anchor. The workbook's undefined `.` and `-` are null too, never zero (DECISIONS A30, F36) |
| `ine_padron` | INE table 29005 (Padrón revision by municipality) | CC BY 4.0, citing INE | Population, growth, density lens |
| `ine_pib` | INE table 80109 (Contabilidad Regional, GDP by province) | CC BY 4.0, citing INE | Gold (GDP) by province |
| `ine_censo_ocupados` | INE Annual Population Census, employed residents by CNAE section (tables 69962 and 69992) | CC BY 4.0, citing INE | Food, Production, Culture yields, jobs and employed of cities, provinces and Spain; the split of Science below the community |
| `ine_censo_divisiones` | INE Annual Population Census, employed residents by CNAE division (tables 69960 and 69980: Spain, provinces, 151 main cities) | CC BY 4.0, citing INE | Districts and city types |
| `ine_censo_ocupaciones` | INE Annual Population Census, employed residents by occupation (CNO-11): table 69991 (municipalities of 500 residents or more, major groups 1-9) and table 69959 (Spain and provinces, two-digit subgroups added up to their major group) | CC BY 4.0, citing INE | «Three cities» game: the trades of each city, a +10 % game rule (DECISIONS E659, F283) |
| `ine_imasd` | INE R&D statistic (Estadística sobre actividades de I+D), all sectors: intramural R&D spending and R&D personnel (FTE) by autonomous community (table 82978; year from the national series, table 82944) | CC BY 4.0, citing INE | Science yield: R&D personnel, shared among a community's provinces and cities by their census J + M workers (DECISIONS F16) |
| `ine_adrh` | INE table 30824 (Atlas de Distribución de Renta de los Hogares) | CC BY 4.0, citing INE | Income lens (mean net income per person, 2024); household income of cities, provinces and Spain (mean net income per household: total income ÷ households, each municipality weighted by its households) |
| `ine_censo_actividad` | INE table 66594 (Annual Population Census, population 16+ by relationship with activity) | CC BY 4.0, citing INE | Unemployment: unemployed ÷ (employed + unemployed), summed over an area's municipalities (not the EPA rate, not SEPE registered unemployment) |
| `ine_adrh_indicadores` | INE ADRH tables 30832 (demographic indicators) and 30829 (relative income thresholds), read in a stream (about 1.5 GB with census sections) | CC BY 4.0, citing INE | Mean age lens (`age`, the mean: INE publishes no municipal median); poverty lens (`poverty`: residents below 60 % of the national median income per consumption unit, the EU at-risk-of-poverty threshold) |
| `ine_censo_nacimiento` | INE table 65031 (Annual Population Census, population by place of birth, Spain/abroad) | CC BY 4.0, citing INE | Born abroad lens (`foreign_born`): born abroad ÷ residents, by place of birth, not nationality |
| `ine_migraciones` | INE Estadística de Migraciones y Cambios de Residencia (EMCR, since 2021): tables 69742 (moves from each province to each other one), 69767 (balance of every municipality with the rest of Spain and with abroad) and 69764 (balance of every province by nationality), the latest year in all three | CC BY 4.0, citing INE | Migration lenses (DECISIONS E211, E212, F80): moves within Spain and from abroad per 1,000 residents (mean Padrón of 1 January of the year and the next), municipalities of 5,000 or more on their own and the rest of each province pooled; the flows between the chosen province and every other one |
| `ine_proyecciones` | INE Proyecciones de Población 2026-2076 (17 June 2026): tables 36725 (provinces × born in Spain/abroad, 2026-2041), 36752 (share aged 65+, 2026-2041), 36642 (Spain, 2026-2076), 36652 (Spain, 8 sensitivity scenarios, read in a stream), 36649 and 36651 (Spain, immigrations and emigrations) | CC BY 4.0, citing INE | Projected population and projected 65+ lenses and their panel: a scenario if current trends hold, not a forecast; provinces only (E196, F75) |
| `ine_censo_formacion` | INE table 66592 (Annual Population Census, population 15+ by educational attainment, grouped) | CC BY 4.0, citing INE | Higher education lens (`bachelors`): 15+ with higher education (university and higher vocational) ÷ 15+; the 25+ universe of the US map exists only for municipalities of 500 residents or more |
| `ine_censo2021_microdatos` | INE 2021 Population and Housing Censuses, person microdata: the public sample of 10 % of households (`CensoPersonas_2021.zip`, only the member `CSV/CensoPersonas_2021.tab`; codes from `dr_CensoPersonas_2021.json`), no weights, private households only | CC BY 4.0, citing «fuente: INE, www.ine.es»; derived results are the author's responsibility | City View: census residents (`vecinos.json`) |
| `ine_censo2021_indicadores` | INE 2021 Population and Housing Census, indicators by census section (`C2021_Indicadores.csv`) | CC BY 4.0, citing INE | Homeowners lens (`homeownership`): owned ÷ main dwellings, sections summed by municipality; the smallest municipalities (confidential sections) have no figure |
| `serpavi` | Ministerio de Vivienda, SERPAVI 2011-2024 (rents declared in IRPF, XLSX) | Public-sector information, reuse citing the source (Ley 37/2007) | Monthly rent: median rent of the whole dwelling, flats and houses and an area's municipalities combined as a lease-weighted mean of medians; rent ÷ income |
| `cobertura_banda_ancha` | Ministerio para la Transformación Digital: broadband coverage 2021-2025 by municipality (XLSX) | Public-sector information, reuse citing the source (Ley 37/2007) | Broadband lens: households covered at 100 Mbps or more under peak demand, June 2025 (coverage, not subscriptions) |
| `ine_censo_lugar_trabajo` | INE tables 69968 and 69987 (Annual Population Census, employed by place of work: Spain, provinces, 151 main cities) | CC BY 4.0, citing INE | Commuting lens: employed who work in another municipality ÷ employed with a known workplace; other municipalities take the rest of their province |
| `ine_esperanza_vida` | INE tables 1485 and 30687 (life expectancy at birth: provinces, 155 municipalities), 1414 (at birth, Spain), 1486 and 30688 (at 65, both sexes, men and women: the same), 1415 (at 65, Spain) and 1449 (at 65, autonomous communities) | CC BY 4.0, citing INE | Life expectancy lenses at birth and at 65 (2024, the latest year every table shares, communities included); municipalities without their own figure take their province's; the communities (their latest year, 2025) only on the Unciv page |
| `ine_vida` | INE tables 1469 (first-marriage rates by province, sex and single age), 1463 and 1464 (period first-marriage index and mean age at first marriage), 1466 (fertility rates by province, birth order and single age), 1478 and 1581 (period fertility index and mean age at maternity by order), 1481 (births to unmarried mothers), 1522 (sex ratio at birth) and the abridged provincial mortality tables 27152 (1975-1990) and 27155 (from 1991) | CC BY 4.0, citing INE | The game's «Una vida» tab (1975-2025): a life is drawn from the age rates and each step shows INE's indicator for its year (F285) |
| `ine_eet` | INE Encuesta de Empleo del Tiempo 2009-2010: microdata `datos_emptiem0910.zip` (DHOGAR, DIARIO2) and record layout `disreg_emptiem0910.zip`; tables 3.1, 7.1a and 08005 from `Datos.htm`; INE's operation page and release calendar for new waves | CC BY 4.0, citing INE | «Un día en España» and «La comida y el sol»: the share sleeping, eating, working or watching TV at each ten-minute slot by community and day type, with INE's estimator (every cell of tables 3.1 and 7.1a must match), 95% margins with households as clusters times √1.49 from table 08005, verdicts against the rest of Spain, and the midday meal's centre by community and season; the Explorer line on the meal and the clock (F228, F229, E556-E559) |
| `ine_ecv_bienestar` | INE tables 74726 (life satisfaction 7 to 10) and 74606 (trust in others 7 to 10) by autonomous community, the ECV 2025 microdata (`datos_2025.zip`: household file with the NUTS 2 region, personal file with the weight and both answers), and for the design effect Eurostat's Annex 3 of the Spanish EU-SILC quality report (INE's standard errors with the full design, 2024) with the ECV 2024 microdata | CC BY 4.0, citing INE (and Eurostat for the annex) | Life satisfaction and trust in others lenses (2025): each hex its community's verdict against the rest of Spain (above, no clear difference, below), with the share in the tooltip; the microdata give the sample and a 95% margin (households as clusters, times √1.44, the design effect); Ceuta and Melilla stay blank (margins of 12.7 and 9.8 points); must match the tables to 0.1 points; the Unciv wellbeing trait (E226, E227, F92) |
| `ine_apellidos` | INE «Apellidos y nombres más frecuentes» (Censo anual de población, 1 January 2025): `apellidos_mas_frecuentes.xls` (Spain's 100 most frequent first surnames, the 50 of each province of residence with count and ‰ of residents) and `apellidos_frecuencia.xls` (every surname borne as first surname by 20 people or more, with first, second and both counts) | CC BY 4.0, citing «Elaboración propia con datos extraídos del sitio web del INE: www.ine.es» and the date | Surname lenses: the most common by province, the share with one of the province's ten most frequent, and the ‰ of any surname among a province's 50, with a panel that searches yours and links to INE's own table of it and a table of the provinces where «Lo llevan» gives the share of residents carrying the province's most frequent surname (E321); the province's most characteristic surname in clue 5 of the daily game (A98, E287-E289, F119) |
| `ine_nombres_nacidos` | INE «Nacimientos según el nombre del nacido»: `nomnacYY.xlsx`, one per year from 2000 (2000-2025 on 3 December 2026), probed until INE answers 404: Spain's 100 names per sex, each community's 10 and the births of each sex | CC BY 4.0 (INE legal notice), citing «Elaboración propia con datos extraídos del sitio web del INE: www.ine.es» | Baby names lens and the names panel, Unciv spy names, What's new. INE's typos (six community totals, three lists, one list without counts) are kept as published in `ERRATA` and checked against the files (F224) |
| `ine_nombres_decada` | INE «Nombres más frecuentes por fecha de nacimiento» (Censo anual de población, 1 January 2025): `nombres_por_fecha.xlsx`, Spain's 50 per period of birth and sex, and the 20 of each province of birth and of those born abroad | CC BY 4.0 (INE legal notice), as above | Names by decade lens, the names panel, the game «¿De qué década?» (F225) |
| `ine_censo_edad` | INE table 65034 (Annual Population Census, population by sex and five-year age group, 1 January 2026, provisional), read in a stream (about 2 GB with census sections), checked against table 1488 (share of the population over each age, by province) | CC BY 4.0, citing INE | Longevity lenses (E107, E108): oldest old (85+ ÷ 65+) and centenarians per 10,000, each smoothed towards Spain's figure, longevity zones; the Unciv longevity trait (E110) |
| `infoelectoral` | Ministerio del Interior, results database (infoelectoral.interior.gob.es): one ZIP per Congreso general election 1977-2023 (`02YYYYMM_MUNI.zip`, fixed-width latin-1 files, format FICHEROS.doc of 2010), one row per municipality and the national totals with the residents abroad. The server answers scripts with a Cloudflare challenge: the 16 ZIPs were saved with a browser and are pinned by SHA-256 (`fetch` names each URL and where to save it; `core.fetch.adopt` records a saved file) | Reuse under the datos.gob.es general conditions (Ley 37/2007), citing «Origen de los datos: Ministerio del Interior» and the date of the last update | Election lenses (E121-E123, F50): most voted list, turnout, vote fragmentation, one election at a time; the game's turnout clue (E124) |
| `infoelectoral_mesas` | Ministerio del Interior, results database: the general election of 23 July 2023 by polling station (`02202307_MESA.zip`, files 09 and 10 of FICHEROS.doc), summed by INE census section; the residents abroad have no section and are left out. Saved with a browser (Cloudflare challenge) and pinned by SHA-256, like `infoelectoral` | As `infoelectoral` | The 2023 election lenses section by section inside each municipality (E594) |
| `ine_secciones` | INE, «Contornos de secciones censales» on 1 January 2023 (`seccionado_2023.zip`, ETRS89 / UTM 30N shapefile, 36,462 sections), pinned by SHA-256; rings simplified to 20 m | CC BY 4.0 (INE legal notice), citing «Elaboración propia con datos del INE» | Where each section's polling stations go among the hexes (E594) |
| `ine_alteraciones` | INE «Alteraciones de los municipios en los Censos de Población desde 1842» (one page per code, only the 386 codes an election has and another lacks) and the yearly lists of municipalities created and gone since 2021 (`codmun21`-`codmun26`) and in 2000 (`codmun01`) | CC BY 4.0, citing INE | Election lenses: mergers, absorptions, splits and code changes, so an old election lands on today's municipalities (F51) |
| `ine_poblacion_censos` | INE «Alteraciones de los municipios en los Censos de Población desde 1842», the same intercensal pages read for their figures: población de derecho and de hecho of every municipality and province in the ten censuses 1900-1991, for every code of today's Padrón and every code a sentence of the 1910 census or later names, followed until nothing new turns up (10,772 municipal and 52 province pages, one second apart, gzip, then the codes a short province needed); kept as an extract (`paginas.json`), since the full pages are about 800 MB of whitespace | CC BY 4.0, citing INE | Lens «Habitantes: 1900 y hoy», the scenario «Tres ciudades en 1900», clue 2 of the hex game (A352-A354, E662-E664, F284) |
| `ine_matrimonios` | INE tables 77172 and 37645 (MNP marriages by form of celebration: provinces, 150 main municipalities; 77172 also by month, with the «No residente» row) | CC BY 4.0, citing INE | Religious weddings lens: religious ÷ all marriages (2025), by residence; other municipalities take the rest of their province. «Bodas del mes»: 77172's months (F226) |
| `effis_incendios` | EC JRC, EFFIS (Copernicus EMS) burnt-area perimeters 2016-2025, WFS, with each fire's start month (`FIREDATE`), id, commune and start and end (`FINALDATE`) | CC BY 4.0 | Wildfires lens: hectares burnt per hex, each fire's area shared among the hexes it covers; the Unciv fire season: the fires of 500 ha or more per tile class; the perimeters and dates of the big fires day by day; the Unciv fire aftermath: hectares burnt by season 2016-2022 (DECISIONS E263) |
| `miteco_repoblaciones` | Ministerio para la Transición Ecológica y el Reto Demográfico, Estadística anual de proyectos y actuaciones forestales as the Anuario de Estadística Forestal publishes it by province: nine workbooks, 2016-2024 (sheet «1. RESUMEN REPOBLACIONES»: planting by aim and first or second planting, and reposición de marras) | Public-sector information, reusable citing the source and keeping its update date (Ley 37/2007; MITECO aviso legal) | The «Repoblado por cada 100 ha quemadas» lens, the Unciv fire aftermath and Replant forest: protective and productive planting by province, Spain's figures as the sum of the provinces; the vintage carries the update dates of the first and last workbook; a province without a row, or with an empty one, has no figure and is never filled in (DECISIONS A276, E263, E576-E578, F238, F239) |
| `balance_criminalidad` | Ministerio del Interior, Balance de Criminalidad 2025 Q4 (January to December), Portal Estadístico de Criminalidad: CSV exports of tables 1509011 (provinces, Spain, abroad) and 1509012 (islands and municipalities over 20,000) | Public-sector information, reuse citing the source (Ley 37/2007) | Crime lens: known offences per 1,000 Padrón inhabitants (2025); the 427 listed municipalities have their own rate, every other one the rest of its province or, in the Balearic and Canary Islands, of its island; standout offence lens: per listed municipality or rest, the type most times Spain's rate, painted at 1.25 times or more in units of 20,000 residents or more (E85, F35) |
| `aeat_irpf_municipios` | AEAT, Estadística de los declarantes del IRPF por municipios 2024: about 3,000 static "jrubik" HTML pages (Last-Modified 9 October 2026), reached by link text from the edition's home page (Spain → communities → provinces → their municipalities over 1,000 inhabitants and their group of small ones), over one kept-alive connection (`fetch.download_many`, the sede takes about 20 s per connection) | AEAT reuse in the basic mode, no specific conditions (RD 1495/2011, art. 8.1): cite the AEAT, keep the update date, do not distort, no endorsement | Income tax lenses (`irpf`, `irpf_share`): cuota resultante de la autoliquidación per return and ÷ gross income; 2,912 municipalities, the rest by their province's group; common regime only (no País Vasco or Navarra); the Economy advisor's public finance section |
| `conprel_liquidaciones` | Ministerio de Hacienda (SGFAL), CONPREL: `Liquidaciones2024.zip` (Access 2007 database, 445 MB, entry dated 16 December 2025), tables `tb_inventario`, `tb_economica_cons`, `tb_funcional_cons` and their account names | Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update date (Ley 37/2007) | Town hall spending and local taxes lenses: consolidated chapters 1-7 (net recognised obligations) and income chapters 1-3 (net recognised rights) per Padrón inhabitant of 2024; 6,855 of 8,132 town halls report; «Cada 100 € del ayuntamiento» (lens, panel and the Economy advisor's «Cada 100 €»): spending by programme group and income by article, chapters 1-9, in 13 and 8 slices (Orden EHA/3565/2008; `pipeline/build/spain_cien.py`, DECISIONS F163, E433) |
| `deuda_viva_ayuntamientos` | Ministerio de Hacienda, Deuda viva de las Entidades Locales a 31/12/2025, ayuntamientos XLSX (Last-Modified 30 June 2026), sheet `Datos`, thousands of euros | Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update date (Ley 37/2007) | Town hall debt lens: outstanding debt in the Excessive Deficit Procedure sense per Padrón inhabitant of 2025, all 8,132 municipalities |
| `deuda_viva_cierre_conprel` | Ministerio de Hacienda, the same Deuda viva de las Entidades Locales workbook at 31/12/2024, the close of CONPREL's year (Last-Modified 7 August 2025), sheet `Datos`, thousands of euros | Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update date (Ley 37/2007) | Years to repay the debt lens and the Economy advisor's subsection: debt at the close of the year of the liquidations, so debt and savings are of the same year; 8,132 municipalities, 17.835 bn € |
| `pmp_entidades_locales` | Ministerio de Hacienda, «Informe Ejecutivo PMP Completo» of the local entities, September 2026 (cesión model) and 3rd quarter 2026 (variables model), XLSX from the PMP_NET consulta (`fichero2`, workbook modified 17 November 2026), sheets `Cesión`, `Variables`, `Desagregado por tipo` and `Resumen_T3` | Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update date (Ley 37/2007) | Paying suppliers lens: each town hall's average period of payment (RD 635/2014), 6,443 of 8,132 that reported; Economy advisor's per-province counts over 30 and 60 days |
| `bdn_especies` | MITECO, Banco de Datos de la Naturaleza: Habitats Directive art. 17 and Birds Directive art. 12 reports 2013-2018, species on the EEA 10 km grid (ETRS89-LAEA); only the .dbf is read, from the zip | Public-sector information, reuse citing the source (Ley 37/2007) | Wildlife lenses (lynx, brown bear, wolf, Spanish imperial eagle, bearded vulture): share of each hex inside the reported squares |
| `miteco_censos_fauna` | MITECO: Iberian lynx census 2025 and wolf census 2021-2024, with the wolf's 2019-2024 distribution (PDF; figures transcribed in `censos_fauna.py`, pinned by SHA256) | Public-sector information, reuse citing the source (Ley 37/2007) | The census sentence of the lynx and wolf lenses |
| `miteco_caza` | MITECO, Estadística Anual de Caza in the Anuario de Estadística Forestal 2024 (`AEF_2024_CAZA.xlsx`: sheets «2. CAPTURAS CAZA» and «3. SUELTAS», species found by header, provinces by an explicit table of the sheet's spellings), the lynx (2024) and wolf (2022) strategies and the statistic's methodology (PDF, quotes pinned by SHA256) | Public-sector information, reuse citing the source (Ley 37/2007) | Hunting lenses (rabbit, roe deer, wild boar per 100 km²), the panel «Cazador y presa», the Unciv Deer |
| `bdn_ieet` | MITECO, Banco de Datos de la Naturaleza: Inventario Español de Especies Terrestres 2015 (`BD_IEET_2015.mdb`, read with `core.mdb`), the 10 km UTM squares of the Atlas de los Mamíferos Terrestres (2007) for rabbit, roe deer, wild boar and red deer, checked against the ministry's 10 km mesh (.dbf only) | Public-sector information, reuse citing the source (Ley 37/2007) | The panel's presence lenses (where the prey lived in 2007), the Unciv Deer tile |
| `ine_censo_agrario` | INE Censo Agrario 2020, tables 51175 (holdings, heads and livestock units of eight kinds of stock by agricultural comarca) and 75479 (each municipality's comarca) | CC BY 4.0, citing INE | Livestock lenses (E230): livestock units per km² and the main species of each comarca; horses of the Unciv map (the comarcas with at least 4 times Spain's equines per km²) and cattle (at least 3 times Spain's cattle per km²), both after every other resource (E231); clue 2 of the game (E232) |
| `ine_censo_cultivos` | INE Censo Agrario 2020, tables 51128 (hectares of each crop by agricultural comarca) and 51131 (irrigable area by comarca) | CC BY 4.0, citing INE | Crops and Irrigation lenses, the land advisor's crops, Wheat, Cotton and Olives of the Unciv map, the olive groves of «Del olivo a la botella» |
| `sepe_paro` | SEPE open data, registered unemployment by municipality: a CSV a year since 2006; 2013 from the dataset's two half-year workbooks (its CSV stops in April), December 2020 from SEPE's monthly statistics by municipality | SEPE legal notice (RD 1495/2011): reuse citing «Origen de los datos: SEPE» and the update date | Registered unemployment lens, month by month (E141, F85) |
| `ss_afiliados_municipios` | Seguridad Social, affiliations by municipality on the last day of each month since 2006: a workbook a month, found by reading the four index pages | datos.gob.es general conditions: reuse citing «Origen de los datos: Seguridad Social» | Affiliations lens, month by month (E141, F86) |
| `ine_padron_edad` | INE table 33570 (Padrón by sex, municipality and five-year age group, 1 January 2003–2022), read in a stream (about 700 MB) | CC BY 4.0, citing INE | Residents aged 15–64, the denominator of the two monthly lenses until 2020 (E141, F87); from 2021, `ine_censo_edad` |
| `ine_adrh_fuentes` | INE ADRH table 30825 (gross income by source, 2015–2024), municipal rows | CC BY 4.0, citing INE | Wage share lens (E142, F88), with the gross income per person of `ine_adrh` |
| `aeat_mercado_trabajo` | AEAT, Mercado de trabajo y pensiones en las fuentes tributarias, 2025 edition: wage earners, wages and mean wage by province of residence (HTML table) | AEAT reuse without specific conditions (RD 1495/2011 art. 8.1), citing the Agencia Tributaria | Mean wage lens; no figure for the foral territories (E142, F89) |
| `mites_huelgas` | Ministerio de Trabajo y Economía Social, Estadística de Huelgas y Cierres Patronales, series «Afiliados en Huelgas»: the December workbook of each year since 2019 and the latest edition of the year under way (`hue_SS_MM_YY.xls`, listed on the index page; a missing file comes back as HTTP 200 with an HTML page, so the OLE2 signature is checked); since 2026 also the Ministry's days per 1,000 affiliates; an edition without that sheet or the monthly one is read from the accumulated sheet by territorial effect (HUE-SS-4) | Aviso legal del Ministerio: reproduction allowed citing its public origin | Strikes lens and the Economy advisor's Strikes section; the Unciv strike (DECISIONS F160, A311) |
| `oepm_invenciones` | OEPM, «Gráficos de evolución mensual de solicitudes nacionales»: the two monthly workbooks by province and region, `Prov_CCAA_Patentes.xlsx` and `Prov_CCAA_ModUtil.xlsx` (one sheet per year, three years), each found on its own page (a guessed URL answers HTTP 410 with an HTML page, so the ZIP signature is checked); every new download is archived as `archive/<name>-<Last-Modified>.xlsx` and each year comes from the newest edition that has it | RD 1495/2011 (Ley 37/2007): free reuse citing the source, without distorting the data, with the date of the last update (the edition's Last-Modified, in the vintage) | Inventions lens, the Knowledge advisor's Patents section, the Unciv inventive trait (DECISIONS F240, F241, A281) |
| `ss_afiliados_regimenes` | Seguridad Social PXWeb, table «03f. Por sexo, provincia y regimen (Ultimo dia)», all periods, provinces, schemes and sexes, through a keyless saved query; employees = all schemes less RETA (with and without SETA) and the sea scheme's self-employed | datos.gob.es general conditions: reuse citing «Origen de los datos: Seguridad Social» | The divisor of the Strikes lens (F160) |
| `ine_dirce_municipios` | INE, Directorio Central de Empresas, table 4721 «Empresas por municipio y actividad principal»: active businesses on 1 January for Spain, provinces and municipalities, keyless CSV; only the years from 2023 on (INE: earlier years are not comparable), `""` not published at that size kept apart from `.` secret; INE's server omits the FNMT intermediate, which the download adds | INE legal notice: reuse citing «Elaboración propia con datos del INE» | Net change in businesses lens and the Economy advisor's «Empresas activas» section (DECISIONS F296, E698-E700) |
| `epsap` | Ministerio para la Transformación Digital y de la Función Pública, «Boletín Estadístico del Personal al Servicio de las Administraciones Públicas», January 2026 edition: the microdata zip (`Agrupaciones_Total_Enero_2026.xlsx`, sheet `Datos`) and the bulletin PDF (August 2026 revision), pinned; the microdata must give every row of the PDF's Table 1.6, and the map moves the Universitat de València from Alicante to Valencia | datos.gob.es general conditions (Ley 37/2007): reuse citing «Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública» and the update date, without distorting the data | Public employees lens and the economy advisor's section (E601-E567, F232) |
| `ine_ecp_provincias` | INE Estadística Continua de Población, table 56945 through the Tempus JSON API, residents by province on 1 January of the EPSAP year (`date=`) | CC BY 4.0, citing INE | Divisor of the public employees lens (F233) |
| `ign_peligrosidad` | IGN, seismic hazard of Spain (2016 map for the National Annex to UNE-EN 1998): `rejillatotal.txt`, the 0.1° grid its online calculator reads (`lon;lat;PGA;K`) | IGN licence (Orden FOM/2807/2015), compatible with CC BY 4.0, crediting «© Instituto Geográfico Nacional» | «Aceleración sísmica» lens and «¿Aguanta tu casa?»; the Unciv earthquake (DECISIONS F236, E572, A312) |
| `ign_terremotos` | IGN, Catálogo de terremotos: intensity VII or more since 1370, by a multipart POST to the catalogue's Liferay form (`fetch.download(form=…)`, A274); cite «Instituto Geográfico Nacional (IGN). Catálogo de terremotos. https://doi.org/10.7419/162.03.2022» | IGN licence, as above | The earthquakes of «¿Aguanta tu casa?» (DECISIONS F236, E574) |
| `ine_censo_viviendas` | INE, Censo de Población y Viviendas 2021, tables 59521 (provinces) and 59527 (151 municipalities): main dwellings by year of construction of the building | CC BY 4.0 (INE legal notice) | «Viviendas anteriores a…» lens and «¿Aguanta tu casa?» (DECISIONS F237, E573) |
| `ine_viviendas_consumo` | INE, Censo de Población y Viviendas 2021, table tpx 59531 «Viviendas según su intensidad de uso» (data updated 22-11-2024, a date read from the table's page): every dwelling by the electricity it used in 2020, for Spain, communities, provinces, the 3,139 municipalities of more than 1,000 inhabitants and one pooled row per province for the smaller ones (`PP999`) | CC BY 4.0 (INE legal notice) | «Casas vacías» and «Casas de poco uso» lenses; Expeditions (DECISIONS F294, E692-E694) |
| `cnh_hospitales` | Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025 (hospitals operating on 31-12-2024), Excel: directory and functional structure (concierto) | Ministerio de Sanidad legal notice: reuse, commercial too, citing the source and the date of its last update. Cite «Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025, actualizado a 31-12-2024». Only the Excel is used: the PDF edition says non-commercial (F96) | Hospital and Urgent care lenses: the public general hospitals |
| `sanidad_urgencias` | Ministerio de Sanidad, Catálogo de Centros de Atención Urgente Extrahospitalaria 2026, microdata zip (CatDUE); its addresses carry an abbreviation expansion run inside words ("BUENAVENIDAISTA"), undone by `sanidad.repair_address` (F97) | Same legal notice; cite «Ministerio de Sanidad, Catálogo de Centros de Atención Urgente Extrahospitalaria 2026, actualizado 05-02-2026» (the file's Last-Modified, in the vintage) | Urgent care lens: the out-of-hours urgent care points |
| `sanidad_atencion_primaria` | Ministerio de Sanidad, Catálogo de Centros de Atención Primaria 2026, microdata zip (CatCentrosAP): every centro de salud and consultorio with its basic health zone, locality and municipality (INE code with its check digit, the leading zero dropped), plus the full list of municipalities; latin-1, `;`, no header (F291) | Same legal notice; cite «Ministerio de Sanidad, Catálogo de Centros de Atención Primaria 2026, actualizado 05-02-2026» (the file's Last-Modified) | «El médico que viene» lens: health centre, local clinic or neither in each municipality, and its dependency |
| `sisle_listas_espera` | Ministerio de Sanidad, Sistema de Información sobre Listas de Espera del SNS (SISLE-SNS, RD 605/2003): the «Indicadores Resumen» PDF of each December cut 2019-2025 (the 2025 one rectified on 24-09-2026 for Castilla-La Mancha, with its clarifying note) and the per-community report of 2025 as a cross-check. No machine-readable national edition exists: `tools/sisle_pdf.py`, run by hand with poppler, reads them into `data/sisle_listas_espera.csv` with arithmetic checks, and `process` refuses a PDF whose SHA256 changed (F120-F122) | Same legal notice; cite «Ministerio de Sanidad, SISLE-SNS, situación a 31-12-2025 (rectificado; actualizado 24-09-2026)» (the report's Last-Modified; the vintage is «situación a …» after the publisher, in English «situation on …») | Surgery wait and Specialist wait lenses; What's new: the surgical waiting list |
| `educabase_escolarizacion` | Ministerio de Educación, Formación Profesional y Deportes, Estadística de las Enseñanzas no universitarias: the EducaJaxiPx tables «Tasa neta de escolaridad» under one year (`escolar_03`), one year (`escolar_04`), 0-2 years (`escolar_05`) and two years (`escolar_06`), by sex, autonomous community and school year from 1991-92, as keyless `csv_bdsc` exports plus the PC-Axis files for their notes. The INEE's page of indicator E2.1 links them («Acceso a los datos del indicador») and datos.gob.es lists each one (publisher E05230301). Only AMBOS SEXOS is read; the latest year is an avance, `2025-26 (*)`. `process` checks the places, the shared latest year, the 0-110 % range, each 0-2 rate against its three ages and Spain against its communities (F234, F235) | No licence of its own: datos.gob.es gives the Ministry's legal notice, which allows reproducing the portal's texts citing the Ministry and limits the rest of its contents to private use without express authorisation. Reused as public-sector information under Ley 37/2007 and RD 1495/2011, arts. 7-8, reading the tables as texts; not confirmed with the Ministry (F234) | Nursery school lens (ages 0-2); Expeditions; Unciv: the nursery school |
| `sanidad_aguas_bano` | Ministerio de Sanidad, Náyade: the bathing-water samples workbooks of 2025 and 2024 (point, code, ETRS89 position, date, enterococci and E. coli; the 2022 and 2023 ones answer 404) and the Informe Nacional de Calidad de Aguas de Baño 2025 and 2024, whose per-point tables give each point's class. `tools/aguas_bano_pdf.py`, run by hand with poppler, reads the reports into `data/aguas_bano.csv` and `data/aguas_bano_totales.csv`, checked against their Tablas 37-39, and `process` refuses a PDF whose SHA256 changed (A172, F169). Fetch: `fetch sanidad_aguas_bano --country es`; after a new report, `pdftotext -layout` both PDFs and run the tool as its docstring says, then `process` and `build` | Ministerio de Sanidad legal notice (reuse, commercial too, citing the source and the date of its last update); the report «puede reproducirse sin permiso adicional, siempre que se mencione la fuente» | Bathing water lens; How far to the beach?: the nearest excellent sea water; What's new: bathing water |
| `osm_hospitales` | OpenStreetMap amenity=hospital, one cached Overpass query (`out center`), ten name keys | ODbL 1.0 (© colaboradores de OpenStreetMap) | Hospital lens: a catalogue hospital's position, when its name matches inside its municipality |
| `cartociudad_salud` | IGN/CNIG CartoCiudad geocoder (`find`, `candidates`) and car router, 2,920 geocoder answers and 68,928 routes kept as trimmed JSON lines, the 52 route files one row in the Almanac (A74); its `fetch` reads the interims of `siane`, `cnh_hospitales`, `sanidad_urgencias` and `osm_hospitales` (A73). A first fetch takes about 45 minutes at 20 to 30 routes a second and resumes where it stopped | Free use for any legitimate purpose, commercial too; credit «CC BY 4.0 www.scne.es/productos.html#CartoCiudad» | Hospital and Urgent care lenses: minutes by car from each municipality's capital |
| `dgt_animales` | DGT, microdata of accidents with animals 2025 (`ACC_ANIM_2025.xlsx`, one row per «accidente de tráfico en el que ha estado implicado un animal», 40,044 rows) and its dictionary (`Diccionario_Tabla_Acc_Animales-2025.xlsx`, one sheet per coded column), decoded with the dictionary's own sheets; the page's «Fecha última actualización» (21/10/2026) is cited. No Cataluña or País Vasco, no streets or town crossings (F297) | General terms of reuse of datos.gob.es; cite the DGT and the update | The lens and panel «Accidentes con animales» |
| `ign_hitos` | IGN Red de Transporte, road kilometre posts (OGC API Features `markerpost`, 190,893 road posts of 227,032; a short page is asked again in pages of 1,000 and accepted only when the posts it returns hold no road post: the 3,987 posts the API never returns sit on pages that bring only railway posts), each road named by CartoCiudad's reverse geocoder at one of its posts when `portalNumber` is that post's km and not 0, which the geocoder also gives for a plain street (13,827 of 15,456 roads; JSON lines, resumable, F297) | «CC BY 4.0 scne.es»; names «CC BY 4.0 www.scne.es/productos.html#CartoCiudad» | «Accidentes con animales»: each accident at its road and km |
| `wikidata_batallas` | Wikidata SPARQL: items whose P31 is in the battle (Q178561) or siege (Q188055) trees, with coordinates (P625) in a box around Spain (filtered on the server with `geof:longitude/latitude`), or without coordinates and with Spain as their country or their location's country (P17, P276); then, in batches of 200, their dates (P585, P580, P582 with rank, precision and calendar model), their labels, types, every P625, P361 (part of) with its labels, sitelinks and es/en Wikipedia titles, and their locations (P276); and the class trees of river, strait and mountain range, whose points are no battlefield | CC0; Wikipedia only as link titles | Battles and sieges lens and its panel (`batallas.json`), a clue of the daily game (DECISIONS E270-E308, F112, F113) |
| `wikidata_silos` | Wikidata SPARQL, one query: every item that is part of (P361) the Red Nacional de Silos y Graneros (Q27882848), with P31, P625, P571 (referenced to Barciela 2007), P149 (the SENPA type, «Tipo D»), P2046 (floor area, referenced to SENPA 1978), P5816 and P576 (demolished), P131, its Spanish label and its Spanish Wikipedia title. No item has a capacity | CC0; Wikipedia only as link titles | Wheat silos lens and panel (`silos.json`), the land advisor's section, a clue of the daily game (DECISIONS A176, E465-E468, F171) |
| `wikidata_torres` | Wikidata SPARQL, two queries: watchtowers (Q947103 and subclasses) in Spain with a point (P625), whether they are Bien de Interés Cultural (P1435), their municipality and Spanish Wikipedia title, and other languages' labels where the Spanish one carries wiki markup; and sacks (Q19841484) or slave raids (Q7539194) located in Spain, with their English label, date (P585, P580), point or their place's (P276) and participants (P710) | CC0 | Coastal watchtowers lens; the Unciv mod's raid event and coastal watchtower (DECISIONS A232-A235, E532-E535, F216, F217, F246) |
| `wikidata_hermanamientos` | Wikidata SPARQL, four steps cached by the text of each query: every P190 statement (twinned administrative body) on an item with an INE code (P772), every one on an item that names such an item, and, in chunks of 200 partners, their es/en/mul labels, point (P625), INE code and country statements (P17) with rank and end date | CC0 | Twinned towns lens and panel (DECISIONS A370, A371, E680-E682, F290) |
| `fega_silos` | FEGA (Fondo Español de Garantía Agraria): the page «Silos y parcelas» (663 silos and 275 granaries built from 1945 to 1986, 2,684,947 t, 98 units kept in the Red Básica, «21 unidades» today), read with regular expressions that fail if a sentence changes; the table of the units it owns (February 2026: 18 units, 24 silos, 146,100 t, a capacity per silo) and the table of units sold since 2015, both PDFs transcribed by hand into `pipeline/sources/es/data/fega_silos.csv` (`tools/fega_silos_pdf.py`, poppler's `pdftotext -layout`) without buyers or prices; `process` refuses a PDF whose SHA256 is not the CSV's. The auction results PDF is cached for provenance only | FEGA's legal notice: reuse citing the source and without altering the content | Wheat silos panel, the land advisor's section, the Unciv mod's grain silo (DECISIONS A177, E465-E468, F171) |
| `boe_titulos` | Boletín Oficial del Estado, open-data API: the daily summary of every day from 1 September 1960 (the first it serves) in XML, kept as a per-year extract of the items about noble titles; the text of Ley 20/2022 (act.php, art. 41.1) | BOE reuse terms: cite «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» with a link to www.boe.es, do not present the work as official, give the date of the last update; personal data under the GDPR (no name past the raw extract) | Titles named after a municipality and Latest succession lenses and their panel (`titulos.json`; DECISIONS A260, A261, E560-E563, F230, F231) |
| `boe_leyes` | Boletín Oficial del Estado: the page of each of nine laws in the historical collection of the Gazeta (`buscar/doc.php?id=<ref>`: official title, «Gaceta de Madrid» number, publication date, pages, department, PDF link; the PDF is not downloaded) and the open-data API of consolidated legislation (`legislacion-consolidada/id/<ref>/metadatos`: signed, in force, last update; a 404 is recorded and makes no claim). The references, years, a title keyword and the short names are pinned in `pipeline/sources/es/data/leyes_gaceta.csv`; `process` fails on a year or keyword that does not match, another gazette, or a date on or after 29 December 1978 | BOE standard reuse licence: cite «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» with a link to www.boe.es, do not present the work as official, mark consolidated text as informative with its update date; laws carry no copyright (art. 13 TRLPI) | The Unciv mod's policy branch «Gaceta de Madrid» (DECISIONS A358-A360, E668-E670, F286) |
| `osrm_contraste` | FOSSGIS OSRM server (routing.openstreetmap.de, car profile) over OpenStreetMap: 57 routes, a fixed sample of the CartoCiudad routes (10 per length band, plus Carmona's), and 40 long trips between the largest towns of the peninsular provinces (10 per straight-line band, F107) plus Madrid–València as an example kept out of the medians, cached as JSON lines; its `fetch` reads the `cartociudad_salud`, `siane` and `ine_padron` interims (A73) | ODbL 1.0 (© OpenStreetMap contributors); routes from OSRM; at most one request a second | Hospital and Urgent care notes: how CartoCiudad's times compare (F69); the route lens's note: how its times compare (E258); «¿Tren o coche?»: how the car of its lens compares on long trips (E413); no time on the map comes from it |
| `osm_carreteras` | Geofabrik's free shapefiles of OpenStreetMap, roads layer only, for the 17 communities, Ceuta, Melilla and the Canaries (19 dated zips checked against their `.md5`, 3.1 GB downloaded, 1.2 GB kept), plus one Overpass query for the main roads a car may not use | ODbL 1.0 (© OpenStreetMap contributors); extracts by Geofabrik GmbH | Route lens and panel (`rutas.json`): the road graph at OSRM's car speeds (DECISIONS F106, A86, A87); «¿A cuánto la playa?»: the driving time to the coast, over the same graph (E318); «¿Tren o coche?»: the car's time (E413) |
| `aemet_avisos` | AEMET OpenData, archive of Meteoalerta warnings in CAP 1.2 (`avisos_cap/archivo`), every issuance from 18-06-2018 to 29-11-2026 in 1,544 two-day windows; the 1,544 tars are one row in the Almanac | AEMET Nota legal: reuse citing AEMET as the author, with the date of the last update, without suggesting AEMET endorses the map; the archive's `metadatos.json` is kept | Orange and red warnings lens (`avisos.json`): days with an orange or red warning in force, by zone and year; the Unciv storm on the coast (DECISIONS E240-E244, F100, F101, A313) |
| `osm_tuberias` | OpenStreetMap man_made=pipeline ways with a gas or oil substance (gas, natural_gas, oil, fuel, petroleum, crude_oil), one cached Overpass query (`out tags geom`), simplified to about 50 m, with substance, name, operator, usage, diameter, pressure and location | ODbL 1.0 (© OpenStreetMap contributors) | Gas and oil pipelines switch (`tuberias.json`, DECISIONS E303, E304, F124) |
| `entsog_capacidad` | ENTSOG Transparency Platform, `operationalData` of Enagás GTS (ES-TSO-0006), indicator Firm Technical, for the gas day `DAY` pinned in `pipeline/sources/es/tuberias.py` (2026-12-01); LNG entry points and interconnection points only | ENTSOG TP terms of use: download, storage and use allowed; cite «ENTSOG TP [DD-MM-YYYY] https://transparency.entsog.eu/»; no endorsement implied | Pipelines switch: capacity of the 7 LNG terminals and the 6 international connections (F125) |
| `wikidata_gnl` | Wikidata, LNG terminals (Q15709854) and regasification plants (Q3398676) in Spain with coordinates, one cached SPARQL query | CC0 1.0 | Pipelines switch: where the terminals stand (F126) |
| `miteco_vias_pecuarias` | MITECO, Banco de Datos de la Naturaleza, Red General de Vías Pecuarias, `RGVP_SHP.zip` (layer of 2024-12-05, Last-Modified 2024-12-09): 51,939 pieces split by municipality, PolyLineZ in ETRS89 / UTM 30N, read from the zip; 117,756 km of geometry, 840 of it the outlines of associated places (type LA), in eleven communities and, within them, almost nothing of Zamora, Barcelona, Girona and Lleida. The fifteen itineraries' lengths of Real Decreto 925/2026, Anexo I (BOE-A-2026-22614), are the table `RD_KM` in `pipeline/build/spain_canadas.py` | Public-sector information, reusable citing the source (Ley 37/2007); «Difusión: Público» in its data dictionary | Drove roads lens, royal drove roads switch, expeditions, Unciv roads (DECISIONS E461-E464, F170) |
| `itinere_hispania` | Zenodo 14254118, Pau de Soto (UAB), «Roman roads from Hispania», the Hispania part of the Itiner-e atlas, published 2024-12-01: six of the record's eight files (not the .sbn/.sbx spatial index), a WGS84 shapefile, each checked against the md5 Zenodo's API lists; 720 polylines (124 main, 596 secondary; 715 conjectured, 3 certain, 2 hypothetical), 41,393 km on the ellipsoid. No dates (all 0, a value the dataset does not define; Itiner-e writes 9999 for uncertain) and no Balearic roads | CC BY 4.0 (stated on the record) | Roman roads switch, Unciv roads on the main Roman roads (DECISIONS A361, E671-E673, F287) |
| `nasa_firms_viirs` | NASA FIRMS yearly country files of VIIRS 375 m active fires (`data/country/{sensor}/{year}/{sensor}_{year}_Spain.csv`, no key): Suomi NPP 2016-2025 and NOAA-20 2018-2025, standard processing, type-0 detections only | NASA full and open data sharing, as is; the acknowledgement NASA asks for is in the credit | Wildfires day by day (`incendios_dia.json`): the detections inside the final EFFIS perimeter of each fire of 10,000 ha or more, day by day and pass by pass (DECISIONS E278-E281, A95, F115, F116) |
| `caminos_santiago` | FEAACS «Rutas de Caminos de Santiago 2020-2026», served by IGN's Camino de Santiago WMS: one GetMap of the layer `camino_frances` as GeoJSON (`application/json;type=geojson`, CRS:84, box lon -9..0, lat 42..43.5, WIDTH=8192, about 100 m a pixel), 86 stage lines, 97 kB; and the FEAACS page of each of the 33 main stages (`url_info`), for its km and its table of towns | CC BY 4.0; credited with the CNIG's Tipo 3 formula «Obra derivada de Rutas de Caminos de Santiago 2020-2026 CC-BY 4.0 FEAACS» | The game's Camino tab: the 33 main stages of the Camino Francés, their names, km and FEAACS pages (DECISIONS E405, F156) |
| `osm_fuentes` | OpenStreetMap via Overpass: one pinned query for `amenity=drinking_water` and `drinking_water=yes` in the box lat 42.2..43.2, lon -8.6..-1.2 (the Camino Francés, stage 1's French km included), as TSV, 9,718 rows on 3 December 2026; 9,545 kept: water points only (drinking fountains, and fountains, water points, taps, wells and springs marked drinkable), without camp sites, rest areas, toilets, shelters, troughs, or points not drinkable, private, for customers, by permit or disused | ODbL 1.0, «© colaboradores de OpenStreetMap» | The Camino tab's «Andar en agosto»: the fountains within 250 m of each stage (DECISIONS E527, F212) |
| `csn_radon` | Consejo de Seguridad Nuclear, «Mapa del potencial de radón de España» (2017): the zip «Descargar datos como shapefile para ArcGIS», which holds a File Geodatabase read in memory by `core.filegdb` (A385); csn.es needs the bundled HARICA root; pinned SHA-256 | No open licence, open question (F295): the CSN legal notice forbids use without express authorisation, except reproducing intact, citing the source, «los contenidos que sean considerados como datos abiertos en la Sede Electrónica y publicados según lo previsto en el RD 1495/2011», and this map has no open-data record. Used under the general conditions of Ley 37/2007, art. 8 (meaning not distorted, source cited, date of last update: file v1.1, 2023-01-20), our reading, unconfirmed by the CSN; credit «Mapa del Potencial de Radón de España CSN, 2017» | «Radón en casa» lens (DECISIONS F295, E696) |
| `cte_radon` | BOE, Real Decreto 732/2019 (BOE-A-2019-18528), CTE DB HS 6, Apéndice B: the municipalities of zones I and II, from the decree's XML; pinned SHA-256 | Legal text (LPI art. 13), BOE reuse terms, citing «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» | «Radón en casa» tooltip: the CTE zone of each municipality (DECISIONS F295, A387) |

The two monthly sources gain a month every month: `fetch sepe_paro --country es --force` (the current year's CSV) and
`fetch ss_afiliados_municipios --country es --force` (the index pages; each new workbook downloads once), then
`process` both and `build --country es`. Old municipality codes in either source go through
`pipeline/sources/es/data/municipios_cambios.csv` (E144): a new code with figures stops the build until it has a row.

The strikes gain an edition every month: `fetch mites_huelgas --country es --force` takes the index page and the
newest edition again, and a December workbook again while the index calls it «Avance» (the Ministry replaces only
that one, with the final annual data, about four months after the year ends; monthly workbooks never change). Then
`fetch ss_afiliados_regimenes --country es --force`, `process` both and `build --country es`. If the PXWeb saved query
stops answering or growing, open the folder in `ss_afiliados_regimenes.FOLDER`, pick table 03f, select all of every
variable and save the query as a semicolon CSV; its new URL goes in `URL`.

MoMo rewrites its CSV every day and revises the last weeks: `fetch isciii_momo --country es --force` downloads the
730 MB again (about 20 to 40 seconds), then `process isciii_momo --country es` (under ten seconds) and `build --country es`.
Without `--force` the fetch keeps the copy in `data/raw/isciii_momo/`. `check` warns when a summer of MoMo's reports drifts.
Until David decides the licence (DECISIONS F298, A400) the build writes no `calor.json`; prefix the build with
`MOMO_PREVIEW=1` to see the lens locally, and delete `sites/es/data/calor*.json` before `package`, which refuses them.
Once the licence is decided, `momo.LICENCE_DECIDED = True` and the two lines in `.gitignore` go.

The OEPM workbooks change every month: `fetch oepm_invenciones --country es --force` takes both pages and both
workbooks again, and archives a workbook whose bytes are new (A281). The archive is the only copy of the years that
leave the OEPM's three-year window, so mirror the folder right after the fetch, `archive/` and `manifest.json`
included: `rsync -a data/raw/oepm_invenciones/ klaus-mini:/Volumes/AI/datasets/spainciv/oepm_invenciones/`. Then
`process oepm_invenciones --country es` and `build --country es`. A page without exactly one `Prov_CCAA_*.xlsx` link, or a sheet that does not add up, stops the
fetch or the process with the reason.

Each source's exact files, URLs and checksums are in `sources.json` (the Almanac).

`aemet_avisos` needs a key from AEMET OpenData (free at https://opendata.aemet.es/) the first time:
`AEMET_API_KEY=… uv run python -m pipeline fetch aemet_avisos --country es`. The key is read from the environment at
fetch time and sent only in the `api_key` header (DECISIONS A81). AEMET allows about 13 requests a minute, so the
whole archive takes some 4 to 7 hours; an interrupted fetch picks up where it stopped. Once every window is cached,
`fetch`, `process` and `build` need neither the key nor the network: the archive is pinned to `END` in
`pipeline/sources/es/aemet_avisos.py`, and moving it is that line plus a fetch with a key.

## Pipelines

The «Gasoductos y oleoductos» / "Gas and oil pipelines" switch in the Map menu (off by default, `#layers=…,tuberias`)
draws OpenStreetMap's gas and oil pipelines on hex links at every zoom (thin below the region view), on the side of
the link opposite the rail, dashed where OSM tags them as submarine (Denia-Ibiza-Mallorca, Medgaz, the Maghreb pipeline,
the Poseidón branch; Medgaz and the Maghreb pipeline are drawn to the Algerian and Moroccan coasts, and their 567 km
under the sea include those foreign waters), and the 7 LNG terminals and 6 international gas connections with the firm
technical capacity Enagás GTS declares to ENTSOG, with its dates when it has an end. While the switch is on, the menu
shows a key to the symbols and, folded, the rules and the documents the published totals come from. No open source
gives the capacity of each pipeline, so the pipes carry none (DECISIONS A100, E303, F124-F127).

What OSM holds, measured by `check` against the published totals (E304): 11,503 km of gas pipelines on Spanish land
against the 13,361 km of gas transmission Enagás GTS declares at the end of 2025 (its 2025 report, p. 38), 86 % at
most, because OSM also counts some distribution and private lines (6,799 km carry `usage=transmission`), so at least
1,858 km are missing; 3,342 km of Exolum oil pipelines against the more than 4,000 km the CNMC cites (28-7-2026), 84 % at most.
Every terminal and every connection is reached by an OSM line. Where the missing kilometres are is not known: the
official geometry (IGN BTN, Tema Energía, CC BY 4.0) downloads only through a reCAPTCHA (F127). Diameter is tagged on
about a fifth of the length (a bare number under 25, which cannot be millimetres, is dropped), a name on about three quarters of the gas lines and a third of the oil lines.
Underground storage (ENTSOG publishes only an aggregate point) is left out; the Canary Islands have no gas network.
### Battles and sieges

`wikidata_batallas` asks Wikidata's endpoint 30 queries (six class trees, the box, two «located», seven triples of
batches) with the great people's pause of 10 s before each new one (`WikidataQueries`, A104); the box query takes about
26 s of the endpoint's 60. A fetch takes some six minutes; the answers are cached, so `process` and `build` need no
network. WDQS gives day-precision Julian dates converted to the proleptic Gregorian calendar; the source turns them back
and `check` fails if Las Navas de Tolosa is not on 16 July 1212. On the download of 1 December 2026: 1,380 candidates,
1,000 battles and sieges on 535 hexes from 228 BC to 1939 (597 battles, 322 sieges, 81 naval battles), the busiest
decade the 1810s. Left out: 270 abroad, 15 in Gibraltar, 24 at sea far from the coast or nearer another country, 28
whose only place is a country, a region, a river, a strait or a mountain range, 7 with points more than 50 km apart, 20
without coordinates, 5 Wikidata errors (`EXCLUDE`: the Muottental, 1799, with a point near Seville; Castulo, 211 BC,
near Tarragona; the Upper Baetis at the river's mouth; the Bielsa pocket dated 1939; the siege of Almadén dated 1934
as part of the Civil War) and 11 without a usable date. An item located (P276) in Gibraltar, or with any point there,
is Gibraltar's: four sieges of Gibraltar had a point inside SIANE's outline of La Línea, a town founded in 1870, and
went there before.
`osm_carreteras` downloads about 3.1 GB from Geofabrik (some 30 to 60 minutes) and keeps the roads layer; a fetch
resumes region by region. Its `process` takes about a minute and 2.4 GB of memory, and `build spain_rutas` about 80
seconds on 8 processes (`WORKERS` in `pipeline/build/spain_rutas.py`). The route lens «En coche» opens on Madrid; its
panel «De A a B» routes between any two hexes and plays «¿Cuánto se tarda?»
([#lens=coche&desde=28079&hasta=46250](https://spainciv.djinnfoundry.com/#lens=coche&desde=28079&hasta=46250)).
The lens «¿Tren o coche?» (after «En coche») says for each hex which gets to Madrid first, the fastest train of the
day or the car without traffic, with 15 and 60 minutes as the map's cuts; a tap opens «De A a B» to Madrid. With
`tren_coche.json` (`build spain_tren_coche`, about 8 seconds, after `spain_transit` and `spain_rutas`) the panel puts
the train under the car when one end is Madrid or both are urban areas with a station in their municipality, and its
third tab, «¿Tren o coche?», asks which arrives first between two of them
([#lens=tren_coche](https://spainciv.djinnfoundry.com/#lens=tren_coche)).
`primer_ultimo.json` and `ida_vuelta.json` (`build spain_primer_ultimo`, about 8 seconds, after `spain_tren_coche`)
give each station's first and last train of the traveller's day, from 03:00 to 03:00, in its tooltip under «Horas a
Madrid en tren», and, under the train in «De A a B», whether a day trip there and back works: the first train out,
the last one back and the time there, with 2 hours there as the map's threshold
([#lens=coche&desde=41091&hasta=14021](https://spainciv.djinnfoundry.com/#lens=coche&desde=41091&hasta=14021)).
`process horarios_tren` reads the next day's timetable too for the trains just after midnight, which count as a
station's last train and as a way back.

### Wheat silos

`wikidata_silos` is one SPARQL query of about a second; `fega_silos` downloads FEGA's page and three PDFs. The two
PDF tables become a committed CSV once, by hand: `pdftotext -layout` on each, then `tools/fega_silos_pdf.py`, which
stops if the capacities do not add up to the TOTAL row, if a sold row has no date, if the count printed under the sold
table moves, or if a town is not in its hand-checked crosswalk to Wikidata. A new table from FEGA changes the PDF's
SHA256, and `process fega_silos` then refuses it until the CSV is made again. On the download of 3 December 2026:
954 items (679 silos, 4 of them castles fitted out as stores, and 275 granaries), 947 on the map from 1940 to 1989;
6 without coordinates and 1 without a year are left out. FEGA's crosswalk marks 16 silos on the map as still FEGA's
and 52 as sold; a town whose units cannot be told apart (Barbastro, three silos in FEGA's table
and two in Wikidata) keeps its tonnes on the town's row, and the panel's fold names the four such rows. The lens opens on 1989, the last year with a unit
([#lens=silos](https://spainciv.djinnfoundry.com/#lens=silos)); a link can name another year and kind
([#lens=silos&silos_anio=1960&silos_tipo=graneros](https://spainciv.djinnfoundry.com/#lens=silos&silos_anio=1960&silos_tipo=graneros)).
FEGA's table of sales has 81 dated rows and prints 80 under them without saying what the 80 counts; the panel gives
both, says «ochenta unidades» with FEGA's 80 and counts the sales by year. A sale's row that names two units (Lerma,
Osorno la Mayor) marks each as one of the two the town's rows sold.

### Coastal watchtowers

`wikidata_torres` is two SPARQL queries of a few seconds each. `pipeline/build/spain_torres.py` keeps the towers 5 km
or less from Spain's coastline (the beach lens's, measured by the same code) and the corsair raids 10 km or less from
it, in the `_torres` interim, which the lens and the Unciv mod both read. On the download of 3 December 2026: 559
items, 38 with only an "unknown value" point, 254 inland and 267 on the coast; 261 of those fall on a land hex (five in
Formentera and one in the city of Cádiz have none on the 10 km map) and the lens paints them
([#lens=torres](https://spainciv.djinnfoundry.com/#lens=torres)). 90% of the 267 are BIC, the median distance to the
nearest is 3.1 km and 264 stand in Andalucía, the Balearics, Catalonia, Valencia and Murcia. 19 corsair raids are named
in the tooltip, from Torreblanca (1397) to San Ginés de la Jara (1640), and never counted; the Granada coast raid of
1563 (its point 55 km inland) and five sacks with no corsair participant are left out. `check` lists what was left
out by reason and fails if a hex's value is not its towers capped at three, if a raid is counted or lies more than
10 km from the coast, or if Torre del Gerro and Torre Punta del Cavall are not on Alicante's shore. Inland hexes (centre
more than 5 km plus a hex's circumradius from the coast) are null, not «none»: the lens never looked for towers there.
A hex's raids come first in its tooltip, so the cut after the first names never hides one. The landmark hit area wins
over the lens tooltip at a hex's centre, as on every spots lens: the Ibiza hex with 15 towers sits under the cathedral,
and its towers show when hovering off the centre.
### Noble titles

`boe_titulos` asks the BOE's API for the summary of each day since 1 September 1960 in XML (the JSON of some days
answers HTTP 500), eight years at a time over one kept-alive connection each, 0.1 s between requests: 24,200 days,
about 20 minutes on 3 December 2026; a later fetch asks only for the new days. Each year keeps an extract of up to
260 kB (8.9 MB in all, against 2-3 GB of whole summaries): the status and diario numbers of every day and the items
whose title matches a broad filter, verbatim, holders' names included. `process` drops the names (A261), checks that
every day answered 200 or 404 and that each year's diario numbers have no hole (1962 is a numbering slip the source
pins: the PDFs print «Núm. 146» on 19 and 20 June and 147-149 on 21-23 June, then 151 on 25 June, so 150 was never
printed, and the API calls the second 146 «946»), and reads the orders that issue a Carta de Sucesión: 4,836, of which
the rules read 4,824 and 12 are transcribed in `OVERRIDES` (typos such as «tíutlo», a title with no rank, a second
dignity after a comma). They make 4,851 cartas. Left out: 28 corrections, 4,432 notices of an application or calls to
the parties, 1,861 rehabilitation orders and notices, 51 orders that only cancel or revoke a carta (the title of 50 is
kept, with its date, for the interval), 13 cartas of a dignity that is no title (a Grandeza alone, the Almirante de
Aragón) and 207 other items about titles that issue no carta (grants of new titles, court rulings, other notices).
The dates are those of publication in the BOE, not of the order.

`spain_titulos` makes 2,690 titles of the cartas: a title is its rank and its place folded without article, spaces or
hyphens, with 22 of the BOE's misprints joined to their title (`TYPOS`) and six pairs that fold together kept apart
because each spelling is held by its own family in the same years (`DISTINCT`: Arcos and los Arcos, Mejorada and la
Mejorada…). The 26 that Ley 20/2022 abolished are set aside and named (Somosierra, Iturmendi and Franco would otherwise
land on a municipality). Of the rest, 726 land on 594 hexes, with 1,310 cartas; 3 share their name with two
municipalities (Cabanes, El Campillo, Moya) and stay off, and 1,935 match none. A place with its own article only
matches a municipality with the same article (the Marquesado de la Conquista is not on Conquista), and the Spanish
forms of Catalan, Galician and Basque names (Gerona, Villagarcía) do not match, as INE writes the official names
only. The busiest year is 2018, with 133 cartas. Two cartas of one title more than 60 days apart are 19.9 years apart
at the median (quartiles 9.2 and 33.1; 2,010 gaps from 1,515 titles), leaving out a gap that ends in a carta by court
ruling or within a year of an order that cancelled a carta of the title; only titles with two cartas since 1960 give
a gap, so long gaps are under-represented. The lens opens at [#lens=titulos](https://spainciv.djinnfoundry.com/#lens=titulos); `#lens=titulos_ultima`
shows the year of the latest carta, and `titulo=<slug>` opens the panel on one title
([#lens=titulos&titulo=condado-de-cheste](https://spainciv.djinnfoundry.com/#lens=titulos&titulo=condado-de-cheste)).
### Nursery school, ages 0-2

`educabase_escolarizacion` downloads four CSV tables and their PC-Axis files from the Ministry of Education's
EducaJaxiPx (no key, no Last-Modified). The lens `escuela_infantil` (group Knowledge, after Higher education) gives each
hex its community's net enrolment rate of children aged 0 to 2 in the latest school year: pupils of those ages in
Educación Infantil or Especial ÷ INE's population of the same age, as the Ministry publishes it. The Ministry
publishes nothing finer than the community. Its note says the rate «se refiere al alumnado escolarizado en centros
autorizados por las Administraciones Educativas»: a child in an unauthorised nursery or cared for at home counts as
not enrolled, and the lens's note says so. 2025-26 is an avance and the heading says it. Colours run from 20 to 70 %,
a convention of ours, and the lens is neutral. Each community's tooltip line gives its rates under one, at one
and at two and its 0-2 rate ten school years earlier (`escuela_infantil.json`, `places_from`). On the download of
3 December 2026: Spain 50.2 % (under one 17.4 %, one year 56.1 %, two years 76.4 %), from Ceuta's 28.4 % and
Asturias' 29.6 % to Galicia's 63.9 %. The lens gives one expedition card (the highest community) and a building in
Unciv, the nursery school, whose effect is a game convention (E568-E571, A268-A269;
[#lens=escuela_infantil](https://spainciv.djinnfoundry.com/#lens=escuela_infantil)).

### The visiting doctor

`sanidad_atencion_primaria` downloads the Ministerio de Sanidad's catalogue of primary care centres (one zip, 590 kB).
The lens `atencion_primaria`, «El médico que viene» / "The visiting doctor" (group Daily life, right after Urgent
care), says whether each municipality has a centro de salud, only consultorios or no centre in the catalogue. A hex
takes the category of most of its residents (each municipality counts with the Padrón residents the map puts on the
hex; a tie goes to the lower category), so three villages of 300 with a consultorio outweigh a town of 700 with a
centro de salud. A consultorio depends on the centro de salud of its basic health zone (RD 1277/2003, as the
Ministry describes it); a zone named «Localidad adscrita a la ZONA BÁSICA: X» counts as zone X. Each municipality's
tooltip line (`atencion_primaria_lineas.json`, «Zeberio: consultorio → Arrigorriaga, 7 km») names where its centros
de salud are and the straight-line distance between SIANE municipal capitals to the nearest, a convention, never a
road. With the lens on, hovering or tapping a hex draws those straight lines from the hex (`web/js/ext/medico`, data
in `atencion_primaria.json`, loaded on first use) and moves the tooltip to the side of the pointer that hides the
fewest of them. The centro de salud La Magdalena, which the catalogue codes to León, is put in Soto y Amío, where its
address is (`CORRECTIONS`, cited in E684). On the 2026 edition: 3,067 centros de salud and 9,986 consultorios; of 8,132
municipalities, 1,873 have a centro de salud, 6,029 only a consultorio and 230 none; median 9.2 km to the nearest
centro de salud, the longest 46.4 km (El Real de la Jara to Guillena). Usansolo, split from Galdakao, is not in the
catalogue's list and takes the consultorio coded to Galdakao with the locality USANSOLO (F291); SIANE gives both the
same capital, so its line has no distance. A zone «A - B» with no centro de salud and a double-named centre that names
a municipality with none are said as readings of the names, with no line. The catalogue has no opening hours, and the
kind of centre follows its role in the zone, not the size of the place: Arroyomolinos (38,075 residents) has only a
consultorio. No game clue, advisor or Unciv effect (E683-E685, A373-A375;
[#lens=atencion_primaria](https://spainciv.djinnfoundry.com/#lens=atencion_primaria)).
### Empty and little-used homes

`ine_viviendas_consumo` downloads INE's census table 59531 and its page. INE classes every dwelling counted on 1
January 2021 by the electricity it used in 2020 (form 159 returns): empty (no contract, or less than an average home
of its municipality would use in 15 days), very low use (up to 250 kWh), sporadic use (251 to 750 kWh, which INE
equates with one to three months) and eleven bands above. Two lenses in Daily life, after «Vivienda en propiedad»:
`casas_vacias` (empty ÷ all dwellings; Spain 14.4 %) and `casas_semanas` (very low plus sporadic ÷ all; Spain 13.0
%). A listed municipality takes its own share; the municipalities under 1,000 inhabitants take their province's pooled
row; 48916 Usansolo, split from Galdakao in 2023, takes Galdakao's (`ine_alteraciones`, A382). Hexes take the
population-weighted mean. Both lenses share one tooltip file, `casas.json`, a line per municipality or pooled group
with both shares; INE's median consumption is left out, since the table does not say which dwellings it covers. The
empty-homes note says what «vacía» does not mean. The description says that INE counts a dwelling on a communal
contract as empty and cites the Observatorio Vasco de la Vivienda, which calls the rates of the provinces of Lugo and
Ourense anomalous (the study's link is in the source's entry). `casas_semanas` gives one expedition card (its highest
municipality) and enters the likeness on INE's own province shares; `casas_vacias` gives no card and stays out of the
likeness. Neither feeds the daily clues, Unciv, the advisors or the RCI panel (E692-E694). Rebuild:

```
UV_FROZEN=1 uv run python -m pipeline fetch ine_viviendas_consumo --country es
UV_FROZEN=1 uv run python -m pipeline process ine_viviendas_consumo --country es
UV_FROZEN=1 uv run python -m pipeline build --country es
```

([#lens=casas_vacias](https://spainciv.djinnfoundry.com/#lens=casas_vacias),
[#lens=casas_semanas](https://spainciv.djinnfoundry.com/#lens=casas_semanas)).

## Drove roads

The lens «Vías pecuarias» / "Drove roads" (Land, after «Ganado principal») gives the km of vía pecuaria in each hex from
MITECO's Red General de Vías Pecuarias (2024). A road drawn twice side by side (two municipalities each drawing their
common boundary) counts once, but pieces that meet end to end or at a junction keep their length (2,466 of 116,916 km
left out); resting and watering places (type LA, 840 km of outline) are not road and do not count. Coverage is decided
per province: one with less than 7 km of road per land hex is left out. That leaves out Galicia, Asturias, Cantabria,
the Basque Country, the Balearic and Canary Islands, Ceuta and Melilla, and the provinces of Zamora, Barcelona, Girona
and Lleida, of which the layer carries almost nothing; their hexes say "no data", never 0. The «Cañadas reales» /
"Royal drove roads" switch in the Map menu (`#layers=…,canadas`; choosing the lens turns it on) shows the fifteen
itineraries of the Red Nacional de Vías Pecuarias of Real Decreto 925/2026 on hex links, wide for the cañadas reales
and narrow for the Pyrenean and Mediterranean groups; the tooltip names the itinerary and the local section and sets
the decree's length against the layer's, both rounded alike. At country zoom with the lens on, the bands are thin lines and the pointer gives
the hex's figure. Spain's figure is the mean of the covered provinces' hexes, and the legend says so (`national_basis`
`hexes_covered`). In León, Salamanca and Zamora the layer's codes 10 to 13 are the Cañada Real de la Plata's routes of the
decree's Anexo I and are read as it; the Plata breaks off in Zamora. The expeditions get the hex with the most km in
each community whose provinces are all covered; the daily game does not use it (untagged gaps). In the Unciv mod, the
tiles with 5 km or more of an itinerary start with a road, a Pasture with a road gives +1 Food, and roads cost no gold
before The Wheel and half the usual after it (DECISIONS A174, A175, E461-E464, F170).

## Roman roads

The «Calzadas romanas» / "Roman roads" switch in the Map menu (off by default, `#layers=…,calzadas`) draws the roads of
Hispania of the Itiner-e atlas (Pau de Soto, Zenodo 14254118, CC BY 4.0) on hex links under any lens, a basalt-grey
band with a thin pale edge, wide for a main road and narrow for a secondary one; the two hypothetical segments are
dashed. Nearly every road is "conjectured" in Itiner-e (known to exist, its line placed approximately), and the
tooltip says so; certain lines were digitised to within 50 m in mountains and 200 m on plains. The tooltip names the
road as the atlas writes it (most often its two end places), its km in Spain, the motorway that runs along it and the atlas's
reference. A motorway (autovía) runs along a road where an OpenStreetMap motorway with a number passes within 1 km of it, level
with it and heading the same way, for 5 km in a row or more under one number: 2,692 of the 34,688 km on Spanish land, 15% of the
main roads. The thresholds are conventions, and the note says that the match partly reflects how the atlas was drawn, since
conjectured roads were placed with modern and historical maps. Roads drawn twice count once (75 km). The file has no
Balearic roads. In the Unciv mod, the tiles with 5 km or more of a main road start with a road (335 tiles, 179 of them
not on a drove road), and from the Classical era each city connected to the capital earns +1 Gold, a convention that
applies to every connection. The daily game, the expeditions and the advisors do not use it (DECISIONS A361,
E671-E673, F287).

## What's new

The «Novedades» / "What's new" button in the top bar lists what changed in the latest release of ten sources, each
against the release its publisher compares it with (EFFIS has no release calendar: its item is the last complete
season the map downloads): the reservoirs' week before, the same
month (tourist dwellings) or quarter (appraised value) a year earlier, and the year before for the Padrón, EFFIS burnt
area, broadband coverage, Aena passengers, Puertos del Estado freight and provincial GDP, and the same cut a year
earlier for the surgical waiting list (SISLE's own comparison, E293). Every source keeps that
previous period in the file the build already reads, so `pipeline/build/spain_novedades.py` compares two periods of
one download and never two of our builds; the file has no build date, and a rebuild from the cache gives the same
bytes. Each item is dated by its data, the card gives the source's download date from `sources.json`, and the feed
changes only when the map is rebuilt. The sentences are fixed templates (more, less, the same), counts are ranked by
absolute change and prices and shares by % or points; GDP years carry INE's estimate stage (E203). A click on a
headline or a line outlines its hexes or provinces and flies there; the tourist dwellings, appraised value, Padrón,
wildfire and broadband items also put on their lens, which shows the current level while the outlines mark where it
changed. The reservoirs headline opens the reservoirs panel on that week, and the GDP headline is plain text (its
province lines are what links to the map). `#novedades=padron-2025` links one item. Crime, life expectancy by province, SERPAVI rents and the sources
without a comparable earlier release (the census, CORINE, OSM, Wikidata) are left out (DECISIONS E200, E201, A62).
Spain's airports now carry the year before's passengers, worked out from Aena's own % change (E202), so the airport
tooltip and the commerce advisor show the change against 2024.

The Crops lens (`pipeline/build/spain_crops.py`, DECISIONS E151) colours each hex by the crop group with the most
hectares. The census gives hectares per agricultural comarca, not per field, so each comarca's hectares of a group are
shared among its hexes by the CORINE 2018 points of the land-cover classes that can hold that group (olive groves,
vineyards, orchards, rice fields, arable land, agricultural mosaics); the lens note says the split is modelled, and the
tooltip gives the comarca's own census shares. The Irrigation lens (E152) gives each comarca's irrigable share of its
open-air farmland, pasture included, the same figure on every hex of the comarca; the census does not ask about
irrigation under greenhouse, so the tooltip gives a comarca's greenhouse hectares apart. The land advisor's "Cultivos de España" section (A48)
draws the census hectares of each group, and the daily game's second clue names the hex's crop on the map, the modelled one (E153).

## Daily game: advisors' requests

The game panel's «Encargo» / "Request" tab (`#juego=encargo`) asks every day for a hex that meets two or three
conditions, asked by the advisor of one of them: a threshold on a lens (income above Spain's mean per resident, a
public hospital less than 15 min away, at least three BIC), on the hex's mean elevation or on a climate normal of
AEMET's ROCIO grid (the annual figure is the sum of the twelve monthly normals). The thresholds are game conventions;
the values are the lenses' and the files', compared at the precision a try writes them. While the tab is open the hex
tooltip adds the climate figures, which no lens shows (the climate lenses show one month), and the value of the lens
on the map when the lens rounds coarser than a try ("1,8 mil kWh/m²" against 1795 kWh/m²); elevation is already in it.
On a touch screen a first tap shows that tooltip and a second tap tries the hex. Only measures of a municipality or
finer count: province figures, modelled comarca figures and anything political, about identity or that would mark a
place as the bad one are left out, and sunshine hours, measured at 76 stations only, are replaced by PVGIS
irradiation. A request fits at least 25 land hexes and at most 584 (10 % of the land; today's run from 25 to 577), in
at least three provinces, and leaving out any of its conditions adds more than 10 % to them; today's data give 915
requests, drawn in a fixed order from the hex game's day 1 (`web/js/ext/game/requests.js`, DECISIONS A83, E247-E249).

Each request met adds favor with the advisor who asked for it, once a day, never going down
(`web/js/favor.js`, kept in the game's localStorage entry). After one request the advisor opens with another
sentence and the panel gets one more voice; after three, another sentence and a hint under it: the autonomous
community with the most hexes that meet the request (every one on a tie, from `states.json`), without a figure. The
level that counts today is the one from earlier days, so a win today changes tomorrow's request and panel, not today's;
the line after the win says what comes from tomorrow. Without writable storage there is no favor at all, and only
today's win is credited when the favor first runs: earlier days' requests would be drawn again from today's pool. The two
steps are game conventions. A closed fold at the end of the tab gives one line per advisor who asks (requests met,
level, how many of the 915 requests they ask for: Land 252, People 19) and says once what each level gives. The share
follows the catalogue, so the favor is a long-term layer: meeting every request, Land trusts you after 11 days on
average and People after 144.
Economy and the Treasury never ask. The favor does not touch the draw, the hex game's clues, Unciv or the expeditions
(DECISIONS A144, E401-E404, F155).

## Daily game: «Tres ciudades»

The game panel's third tab, «Tres ciudades» / "Three cities" (`#juego=partida`), is a short strategy game on the real
map. The player founds three cities over ten turns, the Padrón years 2016 to 2025. A city scores from the turn it is
founded and the yields do not change, so founding later always scores less and the rules say so; the decisions are
where to found and where to grow. A city starts with its hex and the land neighbours no other own city holds; at the
end of every turn each city takes one hex of its frontier, the one the player picked or, by default, the one with the
most patrimonio (BIC + museums + castles + fiestas of tourist interest, the lenses' counts), then the most residents
that year, then the lower cell. With a city selected, every border hex carries on the map the points it would add
each turn, and the preview names the hex the city takes if the player picks none. Each turn scores, for every city,
its Food, Production, Science and Culture, each in ‱ of Spain's total, and the square root of its residents' ‱ of the
year: Zaragoza's 80 ‱ of Spain's residents score 9 points a turn, not 80 (E726). Since P5 the yields have
diminishing returns (E762): a hex's four yields added up count in full up to 25 ‱ and 5·√x above (100 counts 50,
400 counts 100), and a hex touching the territory of another of the player's cities counts half of its yields, entorno
and oficios; what they take away is a part of its own, «Rendimientos decrecientes», and the census figures never
change. Since P6 each city ends the game with a vocation (E765): of Food, Production, Science and Culture, the yield
its territory holds the largest share of, out of the total of the day's community (of Spain's in the free game).
Three cities of three different vocations add 20 % of the game's points and two different ones 3 %
(`partida.js VOCATION`); the part, «Vocaciones», belongs to no city and scores when the last turn ends. While the
game is on, the panel shows each city's vocation as a chip and what they would add if the game ended as it stands,
a site's preview says the vocation a city would start with there, and a border hex that would change its city's
says so. The 1900 scenario has no vocations. The yields are
those of the 2024 census and the 2025 R&D statistic in all ten turns, because INE does not publish them year by year
per municipality; the residents change every year. Science is the community's R&D personnel (FTE) shared among its
hexes by their J + M workers, never a figure measured at the place, and the exact-figures fold says so on every city.
A game also wins a Heritage victory when its territories hold wonders of at least three of the four classes (World
Heritage, National Park, great university, cathedral); a daily game, of as many as its community has when it has fewer
than three: one in Navarra (a cathedral), two in the Región de Murcia and La Rioja (E727). The score formula and the victory are game conventions, and
the tab's «Reglas» fold says so; gold is each province's GDP per inhabitant, shown as provincial context and never
scored.

Each city also scores its **Entorno** (🏞️), a game rule: every hex of its territory adds 10 % of its own Food,
Production, Science and Culture ‱ for each of three things, 30 % at most. They are a river the map draws passing within
12 km of the hex's centre (the test behind the hex game's «Junto al {river}»), the sea beside it (the hex game's
coast rule) and a wonder of `wonders.json` in a hex the player holds, the same one or a neighbour, in any of the three
cities. The rivers are Natural Earth's 1:10m lines the map draws (`scalerank` ≤ 8), so the Miño, Júcar or Segura give
no bonus, and the rules name the rivers that count and some that do not. Where the hex game says «Junto al X» the
Entorno names the same river: a great river (`RIVER_KM`) within 12 km wins over a smaller one. Residents never get it, and the census and R&D figures stay as published: the extra is
its own column of the score. The preview shows the Entorno chip tagged «regla del juego» with its reasons, the border
labels include it, and the preview's chip, sentence and reasons count what a wonder hex adds to the held hexes beside
it (`entornoGain`), so they add up to the label; the city card has the chip with its reasons on one line and the exact
fold counts the hexes by a river, on the coast and by a wonder. It is computed in the browser from `world.json`'s
`rivers` and `water`; the coast and river tests live in `web/js/ext/game/shore.js`, shared with the hex game. It does
not feed the daily clues, the Unciv mod (which has its own river and coast rules) or the advisors (DECISIONS A204,
A206, E504-E506).

Each city also scores its **Oficios** (🧰, "Trades"), another game rule. The 2024 census gives the employed residents
of every hex by CNO-11 major group (`partida.json` `oficios`, from `ine_censo_ocupaciones`), in five groups:
professionals and technicians (2 + 3), craft and machine workers (7 + 8), farm, forest and fishing workers (6),
services and sales (5) and managers, office and elementary jobs (1 + 4 + 9). Each turn, for each of the first three in
which the city's share of workers with a stated occupation is strictly above Spain's (30.9 %, 17.1 % and 2.1 %), it adds
10 % of its ‱ of Science, Production or Food. The other two groups are shown and score nothing; «No consta» is in no
share, and farm labourers (subgroup 95) are in group 9. The rule needs a whole city, so `turnParts` adds it only with
the territory, and `hexGain(game, cell, k)` adds the change in city k's part: a border hex can take a city's share
below Spain's, and its label and preview say so, with the city's new share against Spain's; when the loss is larger
than what the hex brings, the label carries a minus sign and the sentence says the hex would take points off. A city's
tally (mix and yields) is kept while its hexes stay the same, so a border hex costs only its own hexes. The founding
preview and the city card draw a five-part bar with one rounded sentence and the chip; the legend gives the three
trades that score with Spain's share beside them, with one decimal or as many as keep the two apart. When part of the mix is estimated (municipalities
under 500 residents), the chip and the bar carry «estimado», and the sentence says it comes from the rest of the
province when that part is more than half. The log says when a city gains or loses a trade; the exact fold gives each
group with one decimal against Spain. The model is `web/js/ext/game/oficios.js` (no DOM, no layer). It does not feed the daily
clues, the Unciv mod or the advisors' choices (DECISIONS A349-A351, E659-E661, F283).

In the daily mode every player gets the same community, drawn from the 17 (Ceuta and Melilla have one land hex each)
with the hex game's day number, generator and seed, and the three cities and their borders stay inside it: a city's
first ring, its frontier and the explorer's reach after the first city leave out the hexes of other communities
(E725). The
free mode founds anywhere, and a finished free game offers a new one. The view flies to the day's community, to each
new city and to a shared game's territories; while the tab takes the clicks, the map's tooltip says what a click does
there. A preview on hover (or a first tap) outlines the future territory; it lists its yields, residents, patrimonio
per hex, wonders and resources only when every hex of it is known, and otherwise gives the terrain line of the map's
tooltip (CORINE cover, ETOPO1 relief and altitude) and says the explorer has not surveyed the site. A click (or a
second tap) founds. City cards carry one rounded figure per sentence
and the exact ones, with their sources, under «Cifras exactas y fuentes». The «estimado» badge marks a yield that
includes the modelled share of municipalities under 500 residents. When a city is founded, each of the five advisors
tied to the score (Territorio, Economía, Conocimiento, Cultura, Población) says one of its existing lines if one is
about that place. With «España por descubrir» on, the territories clear the fog.

The game's figures show only what the player knows: the territories, their frontier (so the border labels stay), the
hexes the explorer has seen, and everything once the game is over. «Mandar al explorador», next to «Fin del turno»,
puts the tab in explore mode and the preview says where to click or tap: the map outlines the land hexes up to two
steps from the territory that are not known yet, which is the ring one step past the frontier (before the first city,
every hex where it could be founded: the day's community, or all of Spain in the free game, left without an outline),
and hovering one outlines the hexes it would reveal. A click (two taps on a phone) sends the explorer there:
it reveals that hex and its land neighbours, clears the fog under them, and uses up the turn, so that turn there is
no founding and no border pick, and the cities grow by their default rule. Before the first city the trip is free: the
player can found in the same turn, once a turn, the last one included (E729). The panel then shows what it saw until the
turn ends; with a city selected, the seen hexes up to two steps from its territory and beyond its frontier carry their points
too, in faint italics. The button is hidden on the last turn, after a founding and when nothing within reach is left
to learn. The limit is a game convention: the map's lenses still show
everything. On the reference game (Aragón, Zaragoza, Huesca and Teruel) a scout in turn 1 costs nothing and one
later costs 29 to 205 points; a strategy that looks one step further, knowing every hex, scores 463 more than picking
the best border every turn
(DECISIONS A200, E500-E502, E729).

The five score advisors also play. Four measure by their own score part (E374), as totals: Territorio by the Food
workers (section A: farming, forestry and fishing), Economía by Production, Conocimiento by Science, each from the
measured part alone (the part estimated for municipalities under 500 residents counts as zero), and Población by the
year's residents. Cultura measures by the patrimonio of E377, the default growth rule, which is not its score part
(section R), so a city left alone grows as Cultura would. Ties go to more residents, then the lower cell. Counting
totals, Economía, Conocimiento and Población often found in the same big town: on a day of each community, the five
advisors' games found at three to five different sets of cities, and in three communities those three advisors found
the same three. A game of the rules before `P4` measures the three per resident, as it did (E728). Once the player has founded a city, a
closed fold under the turn bar, «Que gobierne un consejero», hands the rest of the game to one of them for good: it
founds the missing cities in the game's community (the day's, or the free game's first city's) and plays every turn to
2025 at once. A daily game handed over counts as played and as handed over in the day's stats, never as a victory. The
log names each hex taken and gives one rounded figure of the advisor's measure, or the usual reason when that figure
is zero; the map then frames the whole game, and the advisors' voices stay those of the player's own founding. The
hand-over is one move, `g` plus the advisor's index, the last of the code; its foundings are worked out again from it,
so it rides in a code like the explorer's
moves, and a `P1` code refuses it. At the end of one's own daily game, challenge or free game
(never a shared one), «Las partidas de los consejeros» lists each advisor's own game of the same day: all three
cities founded in turn 1 where its measure is highest inside the community, then grown its way under the game's rules
(inside the community in a daily game since `P4`). Each row has the exact total, the city names, the Heritage victory if any, one
rounded comparison sentence and «Ver en el mapa», which hatches that game in place of the reference or the passed one
(whose line then says it is off the map). The share text adds `🧭 ganas a n de 5 consejeros` (`🧭 beat n of 5 advisors`) and, after a
hand-over, who governed from which year, with no place; a passed daily game that an advisor governed says so beside
its score. These are game conventions (DECISIONS A212, A213, E512-E515).

A finished game shares its moves as a code (`#juego=partida&partida=P6-<id>-<d<day>|l>-<turns>`, where a turn is its
foundings and picks, or one exploration `x<cell>`, which before the first city can come before a founding); the score
is always worked out again on the data the browser has. A code of earlier rules is played again under its own, which
`RULES` in `partida.js` lists, and the tab says so: `P2` without the Oficios, `P3` without the fence, the square root,
the community's victory, the totals, the free explorer and the growth of 1900, `P4` without the diminishing returns, `P5` without the vocations; a `P1` code, from before the explorer
and the Entorno, has the same moves and plays and saves as `P2` (A205, A445, A481). The share text adds «con N exploraciones» when there were any. Today's daily code shows the sharer's territories, hatched, only after
one's own game; another day's code is played as a challenge that does not count in the stats; a free game's code is
shown as it ended. A passed daily game is shown only beside a finished daily game of the same day. The share text
shows no place; the daily card names the day's community, the same for everyone, but draws no map and names no city.
Progress saved on other data is replayed on today's with a notice. The data are `partida.json`
(`pipeline/build/spain_partida.py`); the model is `web/js/ext/game/partida.js`, drawn by `partidaPanel.js` and
`partidaCard.js` (DECISIONS A130-A134, A200, A204-A206, E373-E382, E500-E502, E504-E506, F146, F147, F200).

At the end, a game is compared with the best one a search found under the same rules: in the day's community for a
daily game, a challenge or a passed daily game, in all of Spain for a free game. One sentence under the total gives
its points as a share of that reference, one rounded figure ("Tu partida suma casi el 40 % de los puntos de la mejor
que encontró el juego"); "supera" with more points, "iguala" with the same, "menos del 0,1 %" below a thousandth. A fold under it holds the reference's table by city, the exact
points and share, how it was found (the best the search found, not the best possible, so it can be beaten; a
community's reference is a daily game of it, so its borders stay inside; the community comes back every 17 days with
the same reference) and a button that
draws it hatched on the map, in the passed game's layer, with a ring on each founding hex. While today's daily game is
not over, a reference of today's community (a challenge of an earlier day in the same 17-day round) shows only the
sentence and the exact figures, not its cities or its map, and a code of a day still to come is refused. The share text and the card add the share, with no place.
The search is `web/js/ext/game/mejor.js`, which plays only through `partida.js`: three cities founded in turn 1, each
turn's border hex picked by most points or by a one-step look-ahead, over single-city games, the best triple whose
territories never meet, the best triples of the top 15, a sequential pick and a local search.
`pipeline/build/spain_partida_mejor.py` runs it in node at build time and writes each reference as a game code in
`partida_mejor.json`; the browser plays the code again and shows nothing when it was made on other data or rules,
and a game of earlier rules gets no reference (DECISIONS A208, A209, A446, E508-E510, F204).

**Tres ciudades en 1900.** «Jugar en 1900», under the tab's title, opens a scenario on `partida_1900.json`, loaded
the first time it is pressed: the same board, foundings, border picks and explorer, but the ten turns are the ten
censuses from 1900 to 1991 and each hex has the residents of that census (the lens «Habitantes: 1900 y hoy» below).
Only growth scores: each turn, every hex of a territory adds its share of Spain's residents in 1991 minus its share
in 1900, in ‱, so a hex that emptied takes points off. INE has no municipal figures of jobs or R&D for 1900, so Food,
Production, Science, Culture, the Entorno, gold and the Heritage victory are off, and a city that is not given a pick
grows by the border hex that grew most, the one whose label on the map is highest (today's heritage lists would be an
anachronism). The goal, a game convention, is «Crecer más que España»: at the end, the share of Spain living in the
final territory in 1991 against the share the same hexes held in 1900, said in one rounded sentence with the exact
shares in the fold. Since `P4` the score rewards the hexes that gain a share of Spain, which is what the goal asks for; a `P3` code still scores each census's residents (A447). The scenario plays in the day's community or free, keeps its games apart (`partida1900` in the
browser), counts in no stats and has no reference game, advisors' games, hand-over or advisors' lines. Its code is
`#juego=partida&partida1900=P6-<id>-<d<day>|l>-<turns>`, with partida_1900.json's id (its own key: clima's future
mode already reads `#escenario`); one made on other data is refused, a scenario code pasted under `#partida` opens on
the scenario by its id, and a `g` move is illegal (DECISIONS A352, A353, A447, E663).

**Recetario.** Each land hex gives the products its agricultural comarca stands out in, among 23: those the comarca
has, per hectare of farmland, at least three times as much of as Spain in the Censo Agrario 2020 (a crop from 100 ha, a
species from 10 holdings), or the one it comes closest in when none reaches that; and the sea when it touches ocean or
coast water (a convention about access to a port). A hex gives two products on average. The three territories pool
them, and a Spanish dish, sweet, cheese or drink is discovered when the territory has every product its Wikidata
ingredients come from; salt, sugar, flour, bread, generic cheese and milk of no stated species are pantry and never
block one. A protected name (Queso Manchego) is discovered with a hex of its own area. A first city finds about ten
recipes and a whole game a few dozen, so the book takes many games. The preview of a site or border hex says what it
adds and which recipes it would complete, those of its own province first; the section under the city cards lists the
land's products, the recipes found and up to three recipes one product short, each naming the nearest hex that has
the missing product; the log gives one line a turn to the recipes found. «Tu recetario» keeps, in the browser, every
recipe found in one's own daily and free games, grouped by kind, with its ingredients, the provinces whose cuisine the
Spanish Wikipedia lists it under and a link to its Wikidata item; «Fuera del recetario» lists the items none of whose
ingredients the book can match to a product. Recipes score no points and travel in no game code: the turn each one was
found follows from the moves. The share text adds «🥘 n recetas» when the game found any (DECISIONS A220-A223, A296,
E520-E523, F210, F211).

**Rango.** Each city has the rank of aldea, villa, ciudad or urbe (village, town, city, large city) by the Padrón
residents of its territory that year, with the cuts of art. 26.1 of Ley 7/1985 de Bases del Régimen Local: more than
5000, 20,000 and 50,000 inhabitants, read from the BOE's consolidated text. Each rank adds the services that paragraph
of the law requires of a municipality that size (a park, a library and waste treatment at villa; civil protection,
social needs assessment and care, a fire service and sports facilities at ciudad; urban transport and the urban
environment at urbe). The territory counts as one municipality, a game rule: its residents are those of its hexes, not
those of the municipality that names the city, so a city named Cuenca can start as a villa and one named Gelsa can
grow into Zaragoza and become an urbe. The names are population bands, not the historic titles some towns hold, and a
sentence always says «el rango de ciudad», since every unit of the game is already a city. The city card gives the
rank and what it adds, its last change of rank and how many residents are missing for the next one, with one rounded
figure; its «Cifras exactas y fuentes» fold gives the rank's cut, the next one and the law's paragraph verbatim. The
map shows no mark: a border hex that would take the selected city over a cut says so in its tooltip («… · sube al
rango de ciudad, que no da puntos») and in the preview; a known site says the rank a city founded there would start
with. The log has a line for each promotion, naming what the law now asks for, and for each demotion when the Padrón
falls. Ranks score no points (the residents already score), travel in no game code and feed neither the hex game's
clues, Unciv nor the advisors. The share text adds «🏘️ n ascensos» when there was any (DECISIONS A346-A348,
E656-E658, F282).
## Residents: 1900 and today

The lens `poblacion_1900` («Habitantes: 1900 y hoy» / "Residents: 1900 and today", group people, right after the
density) gives how many people live on each hex today for each one who lived there in 1900, on a diverging log scale
centred on 1. INE's intercensal pages (`ine_poblacion_censos`) give each municipality's figures as it was at each
census; `pipeline/build/spain_poblacion_1900.py` takes the codes with a 1900 figure to today's municipalities with the
elections' chains (`spain_elecciones.units`, E121), joins the two municipalities of a land transfer for the censuses
before it, joins a municipality with the one its later split-off went into (Argusino and Villar del Buey, through
Cibanal), and spreads each unit over its hexes with today's Padrón weights. One tooltip line per unit gives its 1900
and 2025 figures and names the municipalities it joins. Spain's figure is the Padrón ÷ Spain's 1900 total (2.61).
The same units for every census from 1900 to 1991 make `partida_1900.json`, the scenario's data. Spain's total of
each census is the sum of INE's province pages; in 1920, 1940, 1950, 1960 and 1991 it differs from the published
census total, and the scenario's notes list by how much and in which provinces. `check` requires
every province's municipal figures to add up exactly to INE's province total, census by census (DECISIONS A352,
E662-E664, F284).

## Daily game: the Camino de Santiago

The game panel's «Camino» tab (`#juego=camino`, only where the site has `camino.json`) walks the Camino Francés one
stage per win. «Echar a andar» starts the pilgrimage on that day (today's win, if there is one, stamps stage 1 at
once); from then on each puzzle day won stamps the next stage in the credencial, at most once a day, and a loss does
nothing. The route is the FEAACS's 33 main stages, Saint-Jean-Pied-de-Port to Santiago de Compostela, 763.55 km; the
variants and the Aragonese branch are left out (DECISIONS E405). Each stage is drawn on the hexes its line crosses,
Spanish land only, so stage 1 starts at the border (E406). Town names are the source's, in both languages, with two
corrections: the layer ends 17a at «El Burgo Ranero» and starts 18a at «El Burgo Raneros» (the INE municipality is El
Burgo Ranero), and writes the French town without its hyphens.

A stage's km are those on its FEAACS page, the page its «Ficha» links to; the WMS layer's `longitud_etapa` differs from
them by up to a few hundred metres. Stage 33a is the exception: its page gives 30.23 km and the layer 30.28, but its
line runs from Pedrouzo to Santiago and then back over itself for about 9.5 km, and both figures fit that doubled line.
The federation's tables of towns put Pedrouzo 20.19 km from Santiago (the last row of stage 32's page; stage 33's table
ends at Santiago, 0), so the game counts 20.19 km; the fold shows the page's 30.23 and the line's 19.4 km beside it.

The goal is Saint James's Day, 25 July, of the first Holy Year (a year whose 25 July falls on a Sunday, the Xunta's
rule, https://www.caminodesantiago.gal/es/descubre/origenes-y-evolucion/el-ano-santo-compostelano) that a pilgrim who
sets off that day can still reach with a stage a day: 25 July 2027, puzzle day 241, for a start up to day 209 (23 June
2027), and 2032 after that. The whole year is jubilee, so the tab counts down to that day and never to the Holy Year
itself. Arriving on or before it is «a tiempo». Under 30 days to spare the tab also says how many: the days left to
win, up to the goal (today only while its puzzle is still to play), less the stages still to walk. A pilgrimage that
can no longer arrive even winning every day can be left for a new one aimed at the next goal; it does not count as
walked. A pilgrimage set off on a day whose win cannot stamp it (lost, or already spent on the last stage of the one
before) starts the next day, so reopening the game that day stamps nothing. One win, one stage and the goal are game
conventions and the tab says so (E407).
The sentences carry one rounded figure each; the stage's exact km, its number, FEAACS page and hex count are in its
«Ficha» fold. Km left are the FEAACS km of the stages still to walk, never the hex chain (E408).

Opening the tab frames the whole route; while it shows, an overlay draws it: stamped stages filled, the next one
outlined, the rest a dashed yellow line on a dark edge through the hex centres; «Ver la etapa» flies the map to a stage.
The overlay is registered when the tab opens and removed when it is left. Nothing is drawn on the static map (A147). The
credencial copies as text and saves as a PNG card with the FEAACS credit. The data comes from IGN's WMS because the
CNIG's zip of the same data sits behind a reCAPTCHA (F156). If the WMS goes away, the zip
(https://centrodedescargas.cnig.es/CentroDescargas/camino-santiago, CAMINODESANTIAGO_CSFFR.ZIP) can be downloaded by
hand into `~/src/ai/datasets/spainciv/caminos_santiago/`, but `process` only reads the GeoJSON: the zip's shapefile
needs a reader the source does not have yet, and the FEAACS stage pages are still needed for the km.

## Daily game: walking the Camino in August

On a site with `peregrino.json` the Camino tab ends with «Andar en agosto»: pick a stage and a departure hour from 5:00
to 12:00, and walk it in one go on a normal August day with a 1.5 L bottle; the section shows the walk town by town, and
the hour is the only choice. Water drains by the hour walked at a rate set by the air temperature at that moment (0.25,
0.5 or 0.75 L/h under 20 °C, from 20 °C, from 25 °C; game conventions, the top one in NIOSH's range for hot work) and
fills to the top at every fountain mapped in OpenStreetMap within 250 m of the line. Running dry means not arriving; the
verdict says how far the walk got and the last town passed. The heat is Parton and Logan's daily curve through the hex's
ROCIO August mean minimum and maximum, with the 15 August sunrise and sunset at the stage's midpoint (DECISIONS
E524-E527). Thirteen stages lose at some hour (5, 6, 7, 8, 11, 13, 16, 17, 18, 21, 26, 28, 32): the stage select marks
them, and the section opens on the credencial's next stage or the first of those from it. The section keeps, per stage,
the latest departure that arrived and, after the first arrival, says the latest hour that arrives, or that every hour
the game offers does. While it is open an overlay draws the stage's line, its fountains and the walker (A224). The data
are `peregrino.json` (`pipeline/build/spain_peregrino.py`): towns from the FEAACS town tables, on whichever of their two
columns adds up to the stage's km (E526); fountains from `osm_fuentes`; heat by stretch of hex.

## Daily game: «Una vida»

The game panel's «Una vida» tab, labelled «Vida» / "Life" so that seven tabs fit (`#juego=vida`, only where the site has `vida.json`), tells a life drawn
from INE's rates. The player picks a province (in the list or with a click on the map, which highlights it), a birth
year from 1975 to 2025 and a sex, or leaves the sex to the draw, which uses the province's sex ratio at birth that year
(table 1522). «Contar una vida» shows the first step, «Siguiente» the next, «Toda la vida» the rest, «Otra vida» draws
again and «Compartir» copies a short text with a link (`#juego=vida&vida=49-1985-f-2025-<seed>`) that opens the same
life. While a life's files load, the buttons wait with a loading line; a link that arrives while another tab is open
opens when «Una vida» does.

The steps are birth, name, first marriage, each child and death, told in time order: a first child born before the
wedding comes first. Each person reads, at each age, the rates of the year they reach it, for their province and sex
(the cohort diagonal); after 2025, the last year INE has, the 2025 rates stand in. Every figure that reads them says
so: the cohort's own figures in their sentence («con las tasas de cada año (las de 2025 desde 2026)») and fold, and the
first step dated after 2025 unless an earlier one already said it (DECISIONS E665). The marriage and death ages come from INE's
first-marriage rates by age (1469) and the provincial mortality tables (27152, 27155) by inverse-CDF draws; children
come from the fertility rates by birth order (1466), with one shared draw so they arrive in order, the fourth order
counting the fourth and later births, so the chance of a fourth child comes out higher than the real one (the fold gives
that year's fourth-or-later and third-order children per woman to show by how much), and never after death (E666). A man takes the rates of the women born in his
province the same year, because INE publishes no fathers' rates by province; the step says so. A life that ends
before 15 has no marriage or children step. The name is one of the ten most frequent among people of that sex born in the province in that
period (a decade, or 2020-2024) who live in Spain (`nombres_decadas.json`), weighted by how many carry it, so each comes up
more often than in real life; the fold says what share of the group those ten cover. It is written in title case (INE
writes names in capitals, without accents). The periods stop at people born in 2024, and a life born in 2025 gets a line
saying there is no name (E667).

Each step shows an INE figure for its year or the cohort's figure computed from INE's rates. Each main sentence carries
at most one rounded figure: life expectancy at birth that year, the share with that name,
the mean age at first marriage or at maternity that year (1464, 1581), the share of the cohort who would never marry or
have no children, the cohort's mean lifetime. The fold under each step has the exact figures, the probabilities with and
without mortality, the tables and their links (A357). The life ends with a thin bar from birth to death with a tick for
the marriage and each child and a key for them, and a line saying what is left out: studies, work, moves, divorce,
widowhood and second marriages (E667).
The tab feeds no clue of the hex game, no advisor and no Unciv page.

The checks: `ine_vida`'s `process` requires every province, sex, year and age and that the age rates add up to INE's
own indexes (1463, 1478) within 0.006; `fetch` refuses a CSV that does not end with a line break (a 27155 download came
back cut short once, F285). `tests/test_vida_js.py` holds 20,000 draws to the cohort's own figures, a cohort born in
2025 to INE's 2025 indexes and life expectancy for every province, every sentence of 500 lives to the game's copy
rules, the steps of 9,000 lives to time order and every life to saying when it reads 2025's rates.
`tests/test_game_js.py` drives the tab through `index.js`: a shared link, a bad or older code, the remembered choice, a
slow load for an old choice that must change nothing, and a link that arrives under another tab.

## Daily game: logbook

The game panel's last tab, «Diario» / "Logbook", is a dated record of what this browser played: the hex of the day
(the place and the try, or the place that got away), the request (the advisor and what was asked, or that it went
unmet), the daily «Tres ciudades» game (where the first city went, and who governed the rest if the player handed it
over; a challenge from a link and the free game are not logged) and each expedition sent («Expedición 12», which opens the card, and the card's own finding, quoted as it is;
past three in a day the rest fold away). An expedition line shows a finding only while card 12 of the deck is still the
card that was dealt (same id and the same hex, value and first unit); after a rebuild that moved or changed it, the line
says the card has changed and offers no button, so the sentence and the card it opens never differ. Days come newest first; the exact figures (tries, best distance, points,
clues, mode, request tries; for «Tres ciudades» the cities, who governed and the Heritage victory) are in a closed fold under each day, and a place in a line flies the map there. A place
is named only while the hex still lies in the municipality the logbook kept (INE code); after a grid rebuild the
line names the province, or no place. Milestones are worked out from the album: a province entering it, a
community completed, a mode opened, and runs of 3, 7 and 30 days in a row on target (those thresholds are a game
convention). Album wins from before the logbook show as a hex of their province, with no tries or distance; games
and requests that were never dated are counted on undated lines and never given a date. Expeditions are not counted,
because the button skips cards that would give today's hex away: the undated line gives the number they had reached
("Expeditions up to 6 have no date in the logbook"), and numbers missing between logged expeditions are skipped
cards. «Descargar imagen» saves the last seven days as a 1200 × 630 card; today's and yesterday's rows name no place,
since a player a few hours behind (Canarias, America) may still be on yesterday's hex. Opening a card from the logbook
closes the game panel, as any expedition card does; the next opening of the game comes back to the logbook. The logbook lives only in this
browser (`<product>.diario`, docs/DATA_CONTRACTS.md); nothing is sent anywhere, and it does not feed the clues, the
Unciv mod or the expeditions (DECISIONS A140, A141, A343, E393-E396). The advisors read it, below.

**Tu España / Your Spain.** Above the days, a box sums up what this browser has: provinces in the album out of those
that can come up, communities complete, the Camino's stage once set off, the share of land explored («España por
descubrir», as its panel rounds it), the days played, the days played in a row, this week's days out of seven, the best
run of wins and the best run on level 2. A day played is a day the logbook has the hex, its album win, the request or
the daily «Tres ciudades» game; an expedition is not a daily game. The days in a row lapse once a whole day passes
unplayed, as the win streak does; the week is the seven days up to today. Under the box, the days of this week whose
hex was not played are buttons that play it again as a reto. Nothing new is stored: it is read from the game's entry,
the logbook, the album, the Camino and the explored set (`web/js/ext/game/goals.js`; DECISIONS A450, E730).

**Reto / Challenge.** `#juego=d<N>` plays the hex of puzzle day N in the "today" tab when N is before today, under a
line with its date and a button back to today's hex; N today or later opens today's game. A reto is Normal on level 1
and moves no stats, streak, level, album, Camino or logbook; its tries are kept in the game's entry as `reto`, one reto
at a time. Every shared result now ends with `#juego=d<N>`, so an old link plays the day it was shared, and its first
line says «Reto» / "Challenge" when it is one (DECISIONS A451, E731). Guesses, request tries, «Tres ciudades»
territories and expeditions explore «España por descubrir» whether its fog is shown or not; the toggle only shows it
(DECISIONS A453).

**Near goals.** The album says, under its counts, the community closest to complete (of those already started; any,
on an empty album) and how far off one of its missing provinces comes up next in the fixed daily order, as a horizon
and never a day count: "within the next month" (its last day is between 20 and 40 days away, fixed per province by a
seed and shown nowhere), "in the coming months" or "more than a year". The window starts on the first day not played
yet, so the line reads the same before today's game whatever today's hex is; it never names the province. With one
province left of the whole album it says only that (DECISIONS E761, E763, A483). On level 2 the end of a win says the
run of wins on that level and the best one (from the logbook), and the result card gets a second gold frame
(DECISIONS A452, E732, E733).

**Advisors remember.** When an advisor's panel opens, its voice strip may start with one memory from the logbook,
above the first line and tagged «Se acuerda de tu diario de a bordo» / "Remembers your logbook". Only the last seven
days count. The ministry's own events come first (a request it asked for, met or not; a «Tres ciudades» game handed
to it), then the newest event with a place (the hex of the day, a request met, a city founded; on the same day the
request, then the game, then the hex), and with nothing logged, how many days it has been since the panel was last
opened, if seven or more (that record, `<product>.consejeros`, keeps only the last day and the one before). The
character then adds one rounded figure about the place from its ministry's lens: the comarca's irrigable share for
Land, density for People, income for Prosperity, higher education for Knowledge, BIC for Culture, castles for the
Military, solar irradiation for Energy, Social Security affiliations for the Economy, and for the Explorer the great
river beside the hex, the sea or its height. Commerce says no figure by choice: its one measure by hex, the heavy vehicles of the traffic lens, needs the large traffic.json and is missing in the País Vasco, Baleares and Canarias.
When the ministry has a voice line about that place, the strip opens on it. «Fuente y contexto» holds the exact
figure, Spain's, the source, the logbook's date and a button that shows the place on the map. A place is named only
while the hex still lies in the municipality the logbook kept, and the figure only then. «Otra voz» leaves the memory
behind; Hacienda's strip never remembers (DECISIONS A344, A345, E653-E655).

## Expeditions

The flag button «Expedición {n}» / "Expedition {n}" (top bar; lens dock on phones) sends one expedition per click: the
map puts on a lens or takes off the one the previous expedition put on, flies to a place, rings it, and a floating
card says what the data have there, with Spain's figure, the fine print and the source with its date. With «España
por descubrir» on, the fog clears where the expedition lands. The cards come from files the map already publishes
(`pipeline/build/spain_expediciones.py`): the highest or lowest value of 32 lenses in Spain and in each autonomous
community with 20 land hexes or more (451 today), every wonder (164) and every What's new item with a place on the map
(13). A lens made from units (municipalities, provinces, communities, agricultural comarcas) ranks those units by
their source's figure and the card names the unit and quotes that figure (`pipeline/build/spain_lens_units.py`): the
highest income is Pozuelo de Alarcón's, 32,612 €, not a hex that mixes several municipalities. Lenses measured on the
hexes themselves (land cover, wind, sun, density, planning classes) name the hex by the municipality covering most of
it, and say so. Municipal rates count only municipalities with 1,000 Padrón residents or more, a convention the card
states, so a village of a few people does not top them (bars per 1,000 residents: Galende, 13.7, instead of
Chequilla, 13 residents, 76.9). Lenses that would point at a group by origin or faith, crime, party politics, the
worst end of public debt, and lenses an extension rewrites at runtime give no card; a `good` lens gives only its
highest value and a `bad` one only its lowest. Ties of more than three places give no card. The cards are dealt in a
fixed order, the same for everyone: 628 distinct findings in a cycle of 788 expeditions (a wonder comes up once or
twice, a What's new item four or five times), never two running in one province; `#expedicion=12` links card 12. A
card that would pass within 25 km of today's hex of the daily game, while that game is on, is skipped; the open
request is not protected. The counter is kept in the browser. Expeditions do not score and do not feed the game's
clues, the requests or the Unciv map (DECISIONS A106, A107, E309-E363).

With «España por descubrir» on, the chronicler («el cronista») picks each expedition instead of the fixed order
(`web/js/ext/expedicion/cronista.js`, DECISIONS A142, A143, E397-E400). The button then reads «Expedición» with no
number, because the next card depends on the fog at the moment of the click. The chronicler keeps the fixed deal's mix
of slots (8 lens, 5 wonder, 1 What's new in every 14 in a row): each kind starts a new lap on its own when its cards
run out, as the fixed deal's queues do, so What's new comes back every 140 expeditions. Of the cards of the slot's kind
it has not dealt in that lap, and that the visitor has not seen in the fixed order, it takes one outside the previous
card's province (kept in the browser, so a reload does not repeat it): first the one whose provinces have the largest
share of land hexes still under fog, then a lens never put on in this browser, then the card's number in the fixed
order. With the fog untouched the first card is expedition 1. The kicker says «Expedición · la elige el cronista», with
no number, because the card's number in the fixed order would read as the visitor's count; that number goes in the
link, so `#expedicion={n}` shows the same card to anyone; in the browser that dealt it, back, forward and a reload
keep the chronicler's kicker. When the fixed order would have dealt another card, a line under the finding says why
(the fog there is untouched, nowhere has more, or some is left), with no figure, and only when the reason differs
from the last line's; the finding already names the place. The fixed counter is not touched: with the fog off the
button goes back to «Expedición {n}», skipping the cards the chronicler has already dealt while the fixed order is in
the lap it was in when they were dealt, and a card in the province of the one on screen. The game's logbook lists the chronicler's
cards too, each under «Expedición del cronista» with no number.

## Hunter and prey

The panel «Cazador y presa» / "Hunter and prey" (`web/js/ext/cazador`, data `pipeline/build/spain_cazador.py`) puts two
of the map's predators beside their prey. Six lenses open it: three in the Fauna group, «Conejos cazados», «Corzos
cazados» and «Jabalíes cazados» (animals hunted per 100 km² of the province, Anuario de Estadística Forestal 2024, one
value per province), and three of its own that are not in the picker, «Conejo / Corzo / Jabalí: dónde vivía (atlas
2007)» (the share of each hex in the 10 km UTM squares where the 2007 mammal atlas records the species;
`#lens=conejo_atlas` opens one). The lynx and the wolf (EEA squares, 2013-2018) have buttons in the panel and keep it
open, but never open it, so a game request or an advisor that puts the wolf on keeps its own mode; their notes name the
hunting lens that opens it and its group. Two pairs: lynx → rabbit, with the lynx strategy's 70-97 % of biomass; wolf →
roe deer and wild boar, with the wolf strategy's line on hunting statistics as indirect indices of prey. Under each
pair, the province where most of each prey is hunted, in one rounded figure; a fold holds the province table with the
exact counts and areas, the releases, the sheet's own header and the citations. A province the sheet leaves blank shows
no data, never zero. Hunting counts what was shot, not how many animals there are, and the panel says so. The hunting
lenses give no expedition cards (the sheet leaves provinces blank in most communities), stay out of «Parecido no es
causa», and the red, roe and fallow deer hunted place the Unciv Deer (below). DECISIONS A166, A167, E445-E448, F166.

## Accidents with animals

The lens «Accidentes con animales» / "Accidents with animals" (`choques_animales`, 🦌, Fauna group after «Jabalíes
cazados»; `web/js/ext/choques`, data `pipeline/build/spain_choques.py`) shows the DGT's 2025 records, each «un accidente
de tráfico en el que ha estado implicado un animal» in the DGT's words (the code calls them crashes), placed at its road
and km (A391-A393, E701-E703). The DGT gives the road, the km and the province of every accident, and the municipality
only for those of 5,000 residents or more, so the place comes from the IGN's kilometre posts. With both posts around the
km, the accident goes between them in a straight line, unless they stand more than 3 km apart (then it is left out);
with one post or none, at a post less than 1 km away. 38,504 of 40,044 accidents (96.2 %) land on a hex; of the 11,208
placed accidents with a municipality, 99.7 % fall inside it or within 2 km. The rest are counted by reason (no road, no
posts of that road name in the province, no post near the km, repeated posts far apart, posts over 3 km apart) and by
province.

The panel filters by animal (wild boar, roe deer, red deer, dog, other wild, other domestic, the groups from the DGT's
own labels and wild/domestic column), month and hour; the strips count every accident, placed or not, for Spain or the
province of a picked hex, and its lines say one rounded figure each. The roads with the most accidents (among those with
one on the map) fly to their busiest hex. Cataluña and the País Vasco are grey: the DGT publishes neither. The lens
states patterns only; its note says more accidents also means more traffic. No clue of the daily game, no Unciv event
and no advisor (E703).


## Will your house hold?

The panel «¿Aguanta tu casa?» / "Will your house hold?" (`web/js/ext/sismo`, data `pipeline/build/spain_sismo.py`)
answers its title with «this map cannot tell you» and puts two measures side by side without merging them. Two lenses
built in the browser open it: «Aceleración sísmica» (hazards, after the burnt area), the IGN calculator's peak ground
acceleration for a 475-year return period at each land hex's centre, on a square-root scale from 0 to 0.26 g; and
«Viviendas anteriores a 1981» (daily life, after home ownership), the share of main dwellings built before the chosen
cut (INE, Census 2021), by the 151 municipalities INE publishes and the rest of each province, with colours fitted to
the hexes at each cut. A listed municipality that is at the centre of no hex claims one near it; seven find none and
stay in their province's rest, which says so (E573). A Ground | Houses switch moves between them with the panel open;
chips, shown on the houses lens, change the cut at INE's band edges (1900 to 2011; the default, 1981, is the first edge
by which half of Spain's main dwellings had been built) and only refresh the lens. A click on a land hex rings it and
shows its card: the ground in one rounded figure, the houses (the band of the middle dwelling by age at the default
cut, the share before the cut otherwise) with the unit's bars against Spain's outline, and the earthquakes of intensity
VII or more of the province, each led by the map's municipality, with its magnitude type and the catalogue's own place
(a click flies to the hex). Without a hex, Spain's line and the most intense earthquakes on land. While the panel is
open a ring marks each hex with an earthquake of intensity VII or more, bigger the stronger, with a key line and a
switch to hide them. The fold has the
exact PGA, the province's minimum, median and maximum, the dwellings of each band, those without a year, the rules,
the credits and the fixed line that adding or crossing the two measures does not give a house's risk. Links:
`#lens=sismo`, `#lens=viviendas_antes&sismo_corte=1961`. Nothing feeds the daily game or the advisors (E575); the
Unciv earthquake reads the PGA alone, never with the age of the houses (A312). DECISIONS A272-A274, E572-E575, F236-F237.
`#lens=sismo`, `#lens=viviendas_antes&sismo_corte=1961`. Nothing feeds the daily game, the Unciv mod or the advisors
(E575). DECISIONS A272-A274, E572-E575, F236-F237.
## How your town grew

«Cómo creció tu pueblo» / "How your town grew" (`web/js/ext/edificado`, data `pipeline/build/spain_edificado.py`) shows
how much ground today's buildings cover, hex by hex and year by year, from the four INSPIRE building sources above.
Two lenses built in the browser, in the daily-life group after «Viviendas construidas antes de…»: «Edificado en {año}»
/ "Built by {year}", the hectares of ground covered by the buildings that stand today and were built by the end of the
year, on a log scale whose domain (the 2nd percentile of today's hexes to the largest) is the same in every year; land
with nothing that old is a light grey, apart from the darker «sin datos». And «Año en que se llegó a la mitad de lo
edificado hoy» / "Year half of today's built ground stood", the first year by whose end half of the hex's dated
footprint stood, from early (dark) to late (light), only with at least 20 dated buildings (a convention). Either opens
the dock: the year, Spain's hectares built each year (housing under the rest; the first bar,
everything from 1900 or earlier, is cut off), a slider from 1900 to the last whole year of every source (2025), steps
by year or decade, play, the view switch, one line with a rounded share («En 1965 ya estaba en pie casi el 23 % de lo
que hoy hay edificado»), a fold with the exact hectares, share and dated buildings, the eight hexes that added the most
in the year or decade (a click flies to them) and the notes. The half view hides everything tied to the year. Each hex
is named after the municipality under most of its dated footprint (`town`), not the one at its centre; a name twice in
a list carries its compass point («Madrid (norte)»). The notes: each hex covers about 87 km²; only what still stands
counts; a building with parts from several years counts from its oldest; the share of the footprint dated 1901-1959
on a round year, against the 5/59 an even spread would give; age counts from construction, reconstruction or full
refurbishment (Real Decreto 1020/1993, rule 13); the last years come out short; it counts the ground, not floors;
Gipuzkoa's hexes count only their dated half and say how much that is; any other hex with less than 90 % of its footprint dated has no data (a convention); what is not a
building; the census check; what was left out; the extraction dates and the last year; the five owners. Link:
`#lens=built_by&edificado=1965` (none is the last year; a year outside the span is brought into it and the link
rewritten).

The rules: footprint in m² from each building's polygon (the only measure all four sources share); the year each
source publishes (the oldest unit standing for the Catastro and Navarra); years before 1900 count as 1900; ruins are
left out, and so is what is not a building (E710): the Catastro's dams, wind farms and solar plants (BICE groups 2P, 1P
and 1S), a polygon over twice its gross floor area (0 included), and any building over 10 ha (both limits a
convention). Gipuzkoa dates only half of its buildings and licenses them CC BY-SA 4.0: a hex with one of its seven
county samples there keeps its dated footprint whatever share that is (`partial`, which the tooltips say), and
`edificado.json` is published under CC BY-SA 4.0 (E711, David's call). The sources sum buildings on a 0.002° lattice and the build takes each lattice cell to the hex its centre
is in, or at sea to the nearest land hex within 15 km. Only hex sums are published: the raw zips and the interims stay
on this machine, as the Catastro's licence asks. The check compares the share of dwellings in dated buildings from
before 1981 with the Censo 2021's share of main dwellings in buildings from before 1981, Spain and each province, and
fails when Spain's two are more than 3 points apart (measured: 50.6 % and 50.2 %). Nothing feeds the daily game (an
extension's lens has no values until its file loads), the Unciv mod or the advisors (E688). DECISIONS A376-A378,
E686-E688, E710-E712, F292.

## Radon at home

The lens «Radón en casa» / "Radon at home" (`radon`, hazards group, after «Delito que más destaca»;
`pipeline/build/spain_radon.py`) paints each land hex with one of the CSN's five classes of radon potential: under 100,
101-200, 201-300, 301-400 and over 400 Bq/m³, the level that one building in ten exceeds on the ground or first floor.
The CSN's 2017 map is an estimate by zones, made from measurements in homes, the MARNA gamma map and the
lithostratigraphic map; the note says so in one line and the description quotes the warning from the CSN's FAQ on
radon in homes that the maps never replace measuring a home, with an ISO 17025 accredited laboratory. A hex takes the
class that covers most of the area the CSN maps in it (km² on the map; on a tie the higher). The tooltip gives the
classes present in tens of percent of the mapped area, rounded by largest remainder so they never add up to more than
100 % («toda» only at 99.5 % or more, «casi toda» otherwise; under 5 % left out), then one line per zone with every
municipality of the hex that the building code (CTE DB HS 6, RD 732/2019) lists in zone I or II, by residents on the
hex, under SIANE's names; zone II is what the CSN's IS-47 (2025) calls priority action. Every listed municipality with
residents shows on at least one hex (`check` fails otherwise); the map's search does not find municipalities, so the
description points to the BOE appendix for the full list. The two measures stay side by side: the CTE looks at the
built-up area over 300 Bq/m³, the lens at the mapped area, so a hex's colour can differ from its municipality's zone.
The CSN's map has no open licence; using it here is an open question for the project's owner or the CSN (F295). The Canaries come in the CSN file as an inset beside the peninsula; `csn_radon` moves them back
by a measured shift (E696). Link: `#lens=radon`. Nothing feeds the daily game, the Unciv mod or the advisors (E695).
DECISIONS A385-A387, E695-E697, F295.

## Planted per 100 ha burnt

The lens «Repoblado por cada 100 ha quemadas» / "Planted per 100 ha burnt" (`repoblacion`, hazards group, right after
«Superficie quemada»; `pipeline/build/spain_repoblacion.py`) gives each province the hectares of protective and
productive planting the communities reported to MITECO (`miteco_repoblaciones`) per 100 ha of the fires EFFIS places
in the province, over the years both cover (2016-2024), each province only in its years with a planting figure: a year
without one adds neither the planting nor that year's fires. Farmland afforestation is left out, as in the Unciv
aftermath. One value per province on a log scale with a neutral colour: where little burns, felling and replanting for
timber put the Basque provinces above 1,000 (Gipuzkoa 4665, Bizkaia 1460). The province's tooltip line gives the
hectares planted, those on land that was already forest (segunda repoblación) and those burnt in its years, and names
the years without a figure; Toledo, whose only rows (2021-2022) are zeros, shows 0 and says so; a province with no
figure in any year, or nothing burnt (Ceuta, Melilla), shows «Sin cifra en el anuario». Spain's figure, 14, sums the
same province-years, so it is not the Unciv aftermath's 12 (all of Spain's planting over all of its fires). The note
says it compares totals: it does not say whether the planting was where the fire was, nor whether it took. It gives
no expedition cards and no daily-game clue. DECISIONS E576, F238, F239.

## Since your last visit

«Desde tu última visita» / "Since your last visit" (`web/js/ext/vuelta`) is a floating card for a returning visitor.
It compares the data they last saw (the Boletín Hidrológico's week, the last day of AEMET's warnings archive and the
Padrón year, stored in `localStorage` as `spainciv.vuelta`) with the current build, so a month away with no rebuild
shows nothing. It opens by itself on a visit with no view in the link, once «Por dónde empezar» has been closed, when a
line has news: warning days, a reservoir change of at least 0.1 points or a new Padrón. Otherwise the new baseline is
stored quietly, and the help dialog opens the card at any time. The camera the app writes into the URL after any pan
(`#at=…`) is not a view, so a reloaded, restored or pinned tab still gets the card; a tab left on a lens or a panel
(after following one of the card's lines, say) counts as a link with a view, so it neither opens the card nor stores a
baseline. Each line is one sentence with one rounded figure for the visitor's place: the fill of its reservoir
basin (for the islands, Ceuta and Melilla, peninsular Spain, as the last line and not as news), the days its land warning zone had an orange or red
warning (the last year when the gap is longer), and its Padrón change from the year before (the province or Spain when
a year is missing). The place is a municipality, chosen by its name, by its city's banner or by tapping a hex (a hex
whose area holds the main towns of several municipalities lists them, since 4311 of the 8132 own no hex); its basin
and warning zone are those whose polygons hold its main town (the zone always one of its own province), not those of
its hex, which on a border can be the neighbours'. A closed «Ficha» under each line has the exact figures, both dates
and the source; a click on the line flies there, and the reservoirs and warnings lines put on their lens (on a phone
the card steps aside while that lens's sheet is open and comes back when the visitor leaves the lens). The Padrón line
only flies: no lens shows a year's change. Closing the card (✕, Esc, «Seguir») stores the new baseline. `pipeline/build/spain_vuelta.py` writes `vuelta.json` and
`vuelta_padron.json` (docs/DATA_CONTRACTS.md); nothing personal reaches the expeditions, the advisors, the game or the
Unciv map (DECISIONS A138, A139, E389-E392, F152).

## What if we changed the clock?

The dock of «Sol y reloj» (`#lens=atardecer`) has a block «¿Y si cambiamos la hora?» under its dates: a switch «Hora de
Londres», which puts the peninsula, the Balearic Islands, Ceuta and Melilla on UTC+0 (the Canaries already are), and a
choice of clock changes: twice a year (today's EU rule), summer time all year or winter time all year. The six clocks
they give (`web/js/ext/sun/clock.js`) recompute the four times, the tooltip, the spread and «Cenar con luz»; the sun is
the same, only the offset changes. An imagined clock is named in the legend's heading («Puesta de sol · hora de
Londres»), in the tooltip («UTC+1» instead of CEST) and at the start of the note («Reloj imaginado: … No es la hora
oficial.»), and the share image writes it in the map's corner («… · hora de Londres: reloj imaginado, no es la hora
oficial.»), so a screenshot or a share image never passes it off as the real one. On an imagined clock the ramp also
spans the official clock's times that day, so switching clocks changes the colours. A tile counts the land hexes where
the sun rises after 9:00 on some January day of the chosen year (249 on the official clock, all in Galicia and
Asturias; 0 on London time; 5,777 with summer time all year), with one rounded comparison with the official clock;
«Ver enero» goes to the day of the latest sunrise and hatches the hexes the tile counts, or the others when the tile
counts more than half the land (with summer time all year, the 66 it leaves out), and the fold «Los seis relojes»
gives every clock's exact count, latest January sunrise and latest sunset on 21 June. The link carries `reloj=londres`, `verano`, `invierno`, `londres-verano` or
`londres-invierno`; the official clock writes no key. The law and the IGN article behind the clocks are the source
`hora_oficial`. The Explorer advisor's Jorge Juan says how far winter time runs ahead of the mean sun in "a hex in the province of
A Coruña" (almost a hundred minutes; the hex is on the Costa da Morte) and names "a hex in the province of Illes
Balears" (on Menorca) as the other end, without its figure; the fold gives both in minutes and the line's button
opens «Sol y reloj» on the solar noon of 25 December, when the true sun is within a minute of the mean one, so the
Costa da Morte reads 13:37. Expeditions, the daily game and the Unciv map do not use the clocks (DECISIONS A148, A149,
E409-E412, F157).

## A day in Spain

The lens «Un día en España» (`#lens=un_dia`, group Vida diaria) shows what people aged 10 and over are doing at each
ten minutes of the day, by autonomous community, from the diaries of INE's Time Use Survey 2009-2010: asleep, eating,
in paid work or watching TV, on all days, Monday to Thursday or Friday to Sunday. INE publishes these rhythms for Spain
only; the community ones are ours, worked out from the microdata with INE's estimator, which reproduces every cell of
its national rhythms (table 3.1) and community participation (table 7.1a) to the decimal. The survey speaks for
communities, not provinces, so every hex takes its community's figure; Ceuta and Melilla are one unit. Each figure has
a 95% margin (households as clusters, times √1.49, the design effect INE's own errors give in table 08005) and a
verdict against the rest of Spain; the panel lists the communities clearly above or below and warns that with 18
communities and 144 slots up to one gap in twenty will come out by chance. Where fewer than 30 diaries show the
activity, INE does not vouch for the figure (its tables put a minus sign before it, and our count marks exactly the
same cells): there the figure carries no margin and no verdict. The hour slider plays the day ten minutes a step.
The view «La comida y el sol» sets each community's midday meal (the mean time of the eating slots from 12:00 to 17:00)
against the mean solar noon at each hex over the same months, in summer and winter 2010: the meal stays around 14:40
while Madrid's mean solar noon goes from 13:28 in winter to 14:15 in summer (47 minutes: the equation of time takes
off 13). In summer Galicia eats with the sun at its highest near the meridian of 8° west, between Santiago and Lugo
(on the Costa da Morte the meal comes about five minutes before solar noon), and in Menorca the winter meal comes over
an hour and a half after it. The diary times are each home's clock: an hour behind in
the Canaries. Links: `rutina_hora`, `rutina_hace`, `rutina_dias`, `rutina_ver=sol`, `rutina_estacion=invierno`. INE
announces the 2024/2025 wave for 16 December 2026; `check` notes it until that date and warns once it has passed or
once INE's page links microdata no wave reads. Whether the map then moves to the new wave is still to be decided
(DECISIONS A256-A259, E556-E559, F228, F229).

## Advisors' voices

Each advisor panel, and the Economy panel's «Hacienda» section, opens with a strip where one of 49 literary or
historical characters (four or five per ministry, from `pipeline/sources/es/data/consejeros_citas.json`) says a line in
the first person with one real figure: a province's, an urban area's, a site's, a hex's or Spain's, read from a data
file the build already writes, naming its source and year. Two lines per character (three in Explorer), none repeating
a figure the panel's own tiles show. The strip shows who speaks and the line; the source's full title, the notes, the
map button, why the character speaks for that ministry and the real quote fold under «Fuente y contexto», closed until
the viewer opens it (the choice is kept in that browser). The lines are ours and carry no quotation marks; a character's real quote, when it has a verified one, goes apart, verbatim, with
its work, locator, link and translator, and the original when the text shown is a translation (Galician for Rosalía,
Catalan for Muntaner, Latin for Egeria, Spanish in the English map). A measure where higher is worse is only said
from its lowest place or for Spain; no line names Ceuta or Melilla as a province; nothing about crime, identity,
elections or surnames, and no figure spainciv estimated below the level its source publishes (the R&D staff of a
province). The day's first line is fixed per ministry and «Otra voz» goes to the next, always another character
(`pipeline/build/spain_consejeros.py`, `web/js/ext/advisors/core/voice.js`, DECISIONS A121-A124, E346-E356,
F141-F142).

The nine ministries whose advisor asks for requests have one favor line more (`favor_lines`), said by a character in
the middle of the turn who says no other line of the same measure, so the speaker still changes at every step. The
strip adds it at the end of its round once the player has met one of that advisor's requests, with the tag «La oyes por
tu favor con el …»; it carries a figure the ministry's voices did not say, with its source and year, and stays out of
the expeditions. A ministry has few measures, so in six of the nine the favor line is the next rank of a measure
another character already gives (DECISIONS A145, E403).

Each character also has a trait from a closed set of ten (audaz, prudente, exigente, ahorrador, andariego, curioso,
campero, nostálgico, sociable, inventivo). The trait is our reading of the roster entry, and it rests on a few words
copied from the character's `fit` or quote, which the strip shows under «Fuente y contexto» and says which text they
come from («Carácter: audaz. Es lectura nuestra de estas palabras de su ficha: «vive de la guerra y del botín»»). In
the daily game's «Encargo» the trait decides which character of the asking ministry asks on the role's behalf: each
trait goes with one rule on a request (three conditions, fewer right hexes than the ministry's median, a soil or
climate condition…), and the requests that fit several characters go to the one who has asked the fewest, so every
character asks some. The tab names the character above the request («De parte del Agrimensor mayor: Pepita Jiménez
(campera)»), says why in a closed fold with the exact counts, and the character says one sentence when the
request ends. When no character fits, the role asks, as before. At the end of «Tres ciudades», when the player picked
at least three hexes by hand and more than half of them was heritage, residents or neither, a nostalgic, sociable or
outdoorsy character of the five scoring ministries says so
(`pipeline/build/consejeros_caracter.py`, `web/js/ext/game/caracter.js`, DECISIONS A216, E516, E517, F208).

The Commerce advisor also has a section «Aceite: del olivo a la botella» (`web/js/ext/advisors/views/commerceOlive.js`,
from `aceite.json`): Spain's olive groves, mills, oil made and oil shipped abroad; for the ten units with the
largest share of Spain in any step, three bars with their share of the groves, of the oil made and of the oil
exported (Jaén makes 40 % and ships 9 %, Sevilla makes 8 % and ships 32 %, because bulk oil is bottled and refined
there); a table of every unit; and the exact figures folded, with the AEAT and SIMO export totals side by side. Its
four characters each say one more line from it, about a province's oil made or shipped abroad (E427).

## Residencial, comercial, industrial

A lens of Prosperity with a panel (`web/js/ext/rci`, `pipeline/build/spain_rci.py`, DECISIONS A158, E429-E432, F162)
that counts the Catastro's urban properties by use on each hex: residential, commercial (commercial, offices, leisure
and hospitality, shows) and industrial. Grouping the Catastro's uses in three is a game convention borrowed from
SimCity, and the bars show what is registered, not demand. Four views: «Qué destaca» (the class whose share most
exceeds Spain's, the location quotient, when it is twice Spain's or more, named by the Catastro's use, «Mucho uso
industrial en el Catastro»; else «Ninguno destaca», in grey; the description counts the hexes of each colour) and each
class's share. The panel puts the hex's three bars next to Spain's (87, 7 and 6 of every 100) under «Este hexágono, en
torno a …», two sentences with one rounded figure each, and a fold with the exact shares of the hex and of the
municipality it is named after, the uses in each
bar, what is left out (storage and parking, vacant land, public uses, other uses), Spain by cadastral value and the
municipalities of 1,000 residents or more that stand out. It differs from «Suelo urbano» (the planning class, SIU) and
«Superficie construida (CORINE)» (what the satellite sees built). The foral territories have no figure. It also feeds
the commerce criterion of «¿Dónde te mudarías?»; not the expeditions, the daily game, Unciv or an advisor (E432).
Rebuild with `process catastro_municipios --country es`, `build spain_rci --country es` and
`build spain_mudarte --country es` (its commerce criterion reads the same interim).

## Census residents in the City View

In Spain the City View's Citizens section shows ten real, anonymous residents of the urban area from INE's 10 %
sample of households of the 2021 census (`pipeline/sources/es/ine_censo_microdatos.py`,
`pipeline/build/spain_vecinos.py`, `web/js/ext/cityView/vecinos.js`; DECISIONS A168, A169, E449-E452, F167). Each card
says sex and five-year age band (10-15 and 16-19 around the age the census starts asking about school and work), where the person was born (province, community or continent), education, activity
and, for workers, the occupation and whether they work for themselves or for others, and the household from the
person's own record. No names, municipality, exact age or country. Only people of municipalities over 10,000 residents
whose shown combination occurs in at least three households of their municipality are kept, without imputed shown fields or
imputed household links. Thirty per area, drawn with fixed seeds and stratified by sex, activity and age so they come
close to the area's mix, dealt into three sets of ten («Otros diez») with as few repeated cards as the thirty allow; the fold «De dónde salen» gives the area's exact
figures, the rule, the source and the licence. It feeds no lens, game, advisor or Unciv. Rebuild with `process
ine_censo2021_microdatos --country es` (about 30 s over the 1.3 GB zip) and `build spain_vecinos --country es`.

## ¿Dónde te mudarías?

A lens with a panel (`web/js/ext/mudarte`, `pipeline/build/spain_mudarte.py`, DECISIONS A84, E250) that orders the 86
AUDES large urban areas by what the visitor weighs: 15 criteria in five groups, each with a direction and an importance
from 0 to 3. Each area's score is the mean of its percentiles among the 86, weighted by importance; nothing chosen is
stored or counted. It uses no source of its own: the climate and sun are means over the area's footprint weighted by
each hex's urbanised land (CORINE), so the Canaries' coast counts and not the mountain above it; the train is the
Hours to Madrid by train lens at the area's hex (train plus a straight-line way to the station, a map convention),
never from a station across the sea, and 0 for the Madrid area; rent, income, unemployment and size are the area's
card figures; the hospital and mean age are means of the member municipalities weighted by their Padrón residents;
higher education is pooled over the members; the State's tourist-interest fiestas and the Blue Flag beaches are
counted in the members; commerce is the Catastro's commercial properties over its residential, commercial and
industrial ones, pooled over the members, with no figure for the four areas whose members are all foral (E432). Bars
are left out: OpenStreetMap's coverage varies too much between areas. Rebuild with `build spain_mudarte --country es`.
The areas ranked 1 to 10 carry their place on the map in a pill that flies to the area when clicked; pills keep clear of the
city banners, a tie group that would take the pills past 15 is left unnumbered and the panel says so, and the share image
carries the pills and a line naming the criteria (DECISIONS A116, A117, E339-E341).

## Solar eclipses

The lens «Eclipses de Sol» (`web/js/ext/eclipses`, `pipeline/build/spain_eclipses.py`, DECISIONS A170, A171,
E453-E456) shows the eclipses of 12 August 2026, 2 August 2027 (total) and 26 January 2028 (annular) hex by hex: the
share of the Sun covered, the length of totality or of the ring, or the time of the maximum on the peninsula's clock, and the path's limit
along the hex edges. Its panel picks the eclipse (the next one by default) with a countdown, gives a headline with one
rounded figure and the exact ones in a fold, and moves «La sombra» across Spain minute by minute, every ten seconds
while some hex is in the central phase. The calculation is NASA's Besselian elements at each hex's centre at sea level,
and the tooltip gives each place's official clock (on a phone, on the first tap); the sunset cuts what can be seen (the
east in January 2028), and a hex stays dark once its Sun has set. The safety line follows the kind of eclipse: in an
annular one the ring too is watched through a filter. IGN's table of the 8,131
municipalities checks it: the contacts come 3 to 5 s earlier at the median, from NASA's ΔT and IGN's town-hall heights.
Rebuild with `process nasa_eclipses`, `process ign_eclipses` and `build spain_eclipses --country es`.

## Pon tu parque

The lens and panel «Pon tu parque» (`web/js/ext/parque`, `pipeline/build/spain_parque.py`, DECISIONS A236, A237,
E536-E538, F218, F219) colour each land hex by the share of its land that MITECO's environmental zoning puts in the
class Máxima, the one it does not recommend, for a wind farm or a solar plant. A click on a hex places the park: the
card gives the wind or the sun there and where it stands in Spain, the five classes of its land, how many hexes are
better sites by a game rule of ours (a Pareto frontier on the resource and the discouraged land, with the figures as
shown) and the renewable MW already on the list; «Ver la frontera» rings and lists the hexes nobody beats (12 for wind
and 10 for solar on the data of 3 December 2026; `check` prints the current sizes), and the card says when a hex is on
it only for its resource, with most of its land discouraged. The best site of each technology, among the hexes the
visitor clicks, stays in their browser. The classes come from a point every 500 m of each hex's land, about one
point off the full 25 m map. The Ministry calls the model indicative: it does not replace a project's environmental
assessment nor the communities' planning, and the panel says so. Rebuild with `fetch` and `process
miteco_zonificacion_renovables` (about 100 s) and `build spain_parque --country es`.
## Spain now

The map toggle «España ahora» (`web/js/ext/ahora`, DECISIONS A240-A242, A304, E540-E543) shades every hex, land and sea, by
the Sun's altitude at its centre this minute (NOAA's equations, as «Sol y reloj»; the bands are USNO's: −0.833°, −6°,
−12°, −18°), with the hex edges where the Sun is on the horizon drawn orange at sunset and pale gold at sunrise; the
Canaries inset gets its own line, an hour behind. It repaints on the minute, only the hexes that changed, and stops in
a hidden tab. Its card gives both official clocks, where the Sun is setting or rising (or the next first sunrise or
sunset when all Spain is in night or day, and the Canaries' next one when only they differ from the rest), the declared fiestas whose source's date text falls on today (that
text quoted beside each; `fiestas.json` `days`, read by `pipeline/build/fiesta_days.py`, F220), and the next eclipse
of `eclipses.json` with a link to its lens, or to the moving shadow while it passes. The day changes at midnight on the
peninsula's clock, for Canary fiestas too, and the fold says so. Nothing is fetched or built for it beyond `build --country es`.

## Alike is not cause

A section of the Explorer (`web/js/ext/advisors/views/parecidos.js`, `pipeline/build/spain_parecidos.py`, DECISIONS
A114, A115, E333-E338, F145, F138), after the chart and linked from under the Explorer's summary: pairs of lenses whose
province figures rise and fall together, and next to each, the partial correlation on log density, «a igual densidad».
It opens on the pairs that change most at equal density (|r − partial|, so falls, sign flips and rises all count).
No lens has a province figure, so the builder makes one from the hexes the map already shows: the mean weighted by
`habitantes.json` residents for municipal lenses, the plain mean of land hexes for land figures, and counts per 100,000
residents for the Wikidata points, with a figure only where the hexes with a value hold 95 % of the province's
residents (or hexes). Oldest old and centenarians take the census's own province figures instead, since their hexes
are drawn towards Spain's rate. Against the province tables of ten sources, the hex-made figures are 0.1 % to 2.8 %
off at the median and 11.4 % at worst (religious weddings, Guadalajara); the four whose hexes do not carry the
province figure (higher education, home value, income tax per return and as a share of income) test the method
itself, and life expectancy agrees almost by construction. The method note shows every row. Density is Padrón
residents over the area of the SIANE province polygons. Ceuta and Melilla are left out, so a pair has 45 to 50
provinces and needs 40. Pearson's r runs on log10 when a lens's figures are all positive and span ten times or more;
intervals are Fisher's. Lenses that cannot give a fair province figure (categories, density itself, figures copied
from the community, ten or more ties, under 40 provinces, and eight declared ones, bars among them for the reason
«Where to move» leaves them out) and pairs alike by construction (same source, derived, the same thing twice) are
listed with their reasons. Today: 47 lenses, 1,047 pairs, r_crit 0.278 (0.294 with 45 provinces). It uses no source of
its own and is not a daily-game clue (province figures). Rebuild with `build spain_parecidos --country es`.

## Water scarcity

The «Escasez de agua» / "Water scarcity" lens (after «Embalses», `#lens=escasez&escasez_mes=2022-08`) paints each hex
with the official monthly scarcity scenario of its Unidad Territorial de Escasez, January 2019 to the latest month,
from MITECO's monthly drought and scarcity reports; the panel steps month by month, plays, counts the units per
scenario against the month before and lists the units in emergency and alert. The intracommunity basins, the Balearic
and the Canary Islands are not in MITECO's reports and stay null, with the agency that publishes them in the tooltip.
The 2026 plans apply from June 2026; a month takes only the rows its plan prints (the November 2026 report reprints
November 2025 to May 2026 on the new units, so those months come from the June 2026 report on the old ones). The 2026
plans split two units without open boundaries: their polygon takes the worse part. The same file feeds the
Land advisor, a What's new item and the Unciv drought (DECISIONS A152, A153, E417-E420, F159). The Unciv drought's
warning has one more choice, a rogation for rain that costs culture and brings rain in time with a chance the game sets;
its Civilopedia line, the play page and the README count INPRO's dated rogations in Spain (`inpro_rogativas`; A228,
A229, E528, E529).

To add a month: put the new report's file in `miteco_escasez.REPORTS`, then

    UV_FROZEN=1 uv run python -m pipeline fetch miteco_escasez --country es
    python3 -I pipeline/sources/es/tools/escasez_pdf.py data/raw/miteco_escasez/*.pdf pipeline/sources/es/data/escasez_ute.csv
    UV_FROZEN=1 uv run python -m pipeline process miteco_escasez --country es
    UV_FROZEN=1 uv run python -m pipeline build --country es

The tool needs poppler (`pdftotext`, `pdftocairo`). A new unit of a plan fails the process until it has a row in
`escasez_ute_crosswalk.csv`; a report's memoria counts go in `escasez_memoria_totales.csv`, and the units its prose
names in Emergencia or Alerta in `escasez_memoria_unidades.csv` (a disagreement with the tables fails until it is in
`PROSE_CONFLICTS`).

## Weddings by month

The «Bodas del mes» / "Weddings by month" lens (after «Bodas religiosas», `#lens=bodas_mes&mes=8&bodas=religiosas`)
paints each province with its weddings per day in the chosen month over its mean per day in the year, with each month's
real length, on one log scale from half to double (a display convention). Its panel «Cuándo se casa España» is the
third page of the month the fiesta calendar and the climate of the month share: the same month strip, the links between
the three, tabs for all, civil and religious weddings, one rounded figure per sentence, the three provinces at either
end (more on a tie) and a fold with Spain's exact figures. A province with fewer than 120 weddings of the form shown in the year is
left blank in that tab (with 2025, 11 provinces in the religious one), and the lens note says so on the legend. The
index counts days, not Saturdays; a note names the months of the year with five. Place is where the couple lives; INE does not
separate Catholic from other religious weddings. It does not feed the daily game, the expeditions, the advisors,
Parecidos or Unciv (DECISIONS A252, A253, E552-E555, F226, F227). A new year comes with

    UV_FROZEN=1 uv run python -m pipeline fetch ine_matrimonios --country es --force
    UV_FROZEN=1 uv run python -m pipeline process ine_matrimonios --country es
    UV_FROZEN=1 uv run python -m pipeline build --country es

## Tourists by month

Two lenses come from INE's tourist trips counted with mobile phones in 2025 (F293). «Turistas por vecino» / "Tourists
per resident" (`turistas`, group life, after «Viviendas turísticas») gives each hex the trips of 2025 with its
municipalities as main destination per Padrón resident, population-weighted like the tourist dwellings lens;
Spain's figure is 5.44. «Turistas del mes» / "Tourists by month" (`#lens=turistas_mes&mes=8&turistas=extranjero`) is
added in the browser after it (the annual lens's legend has a button to it), and its panel of the same name is the
fourth page of the shared month (after the
fiestas, the climate and the weddings): the same strip, with bars of Spain's trips per day, tabs for all tourists,
those from other provinces and those from abroad, one rounded figure per sentence, the five municipalities of 1,000
residents or more with most trips per resident (a click flies there and writes the figure under the list) and a fold with Spain's exact figures, the trips
INE hides that month, the rules and the sources. One log scale covers every month and tab.

The figure counts trips, not people: a trip counts once, in the municipality where the phone spent most nights. INE
gives trips by month and does not say in which month a trip that spans two counts, so the text says the trips INE
counted in a month and never when they ended. Trips inside one province are not in INE's resident table, so Benidorm leaves out visitors from Alicante,
and island hops inside the Balearics or one Canary province are missing. Cells under 30 count 0. A phone that spends the only night of
its trip in a municipality counts as a trip there, so municipalities with a border crossing (La Jonquera, Fuentes de
Oñoro, Bossòst, Oímbra) or a motorway service area (Berastegi, Olazti) lead lists and expedition cards as INE
publishes them; the panel marks their rows with a note, and the annual lens says the rule in its description and note
(E691). The year is fixed: INE stops the municipal figures of foreign visitors at December 2025. The annual lens feeds the
expeditions, the comparisons, «¿Dónde te mudarías?» and the advisors' lens readers; nothing feeds the daily game,
Novedades or Unciv (DECISIONS A379-A381, E689-E691). To refresh the raw files (about 8 minutes, 110 MB):

    UV_FROZEN=1 uv run python -m pipeline fetch ine_turismo_moviles --country es --force
    UV_FROZEN=1 uv run python -m pipeline process ine_turismo_moviles --country es
    UV_FROZEN=1 uv run python -m pipeline build --country es

## Power cuts

The «Cortes de luz» / "Power cuts" lens (Energy, after the installed renewables; `#lens=cortes&cortes=RD.2021`) paints
each province's TIEPI in minutes a year (hours × 60): the time its installed medium-voltage power went without
electricity in cuts of more than three minutes, planned or not, with every distributor pooled (Orden ECO/797/2002). By
default it shows the mean of the series' last five years, 2017-2021; the panel picks a zone (urban, semi-urban, rural
clustered, rural scattered, RD 1955/2000 art. 99.4) and a year from 2003. A zone is a column of the province's figures,
not a place on the map. A zone's colour scale ends at the hours of unplanned cuts that RD 1955/2000 art. 106.3 allows
each distributor there, in minutes (urban 90 to rural scattered 540); all zones together have no legal reference and
end at 270 minutes, a convention of this map. With a zone picked, the panel gives that zone's limit, says
the pooled figure cannot tell whether any distributor broke it, and counts the provinces whose unplanned cuts pass it.
The same file feeds the Energy advisor and the Unciv blackout, whose chance counts only the distributors' own faults
(DECISIONS A284, A285, E584-E586, F242). `check` holds each community's pool of its provinces to GECOS's own
community figures.

The public series ends in 2021. When GECOS lists a newer year, `check --country es` says so; then

    UV_FROZEN=1 uv run python -m pipeline fetch miteco_calidad_zonal --country es --force
    UV_FROZEN=1 uv run python -m pipeline process miteco_calidad_zonal --country es
    UV_FROZEN=1 uv run python -m pipeline build --country es

and the mean moves to the new last five years.

## Twinned towns

«Hermanados» / "Twinned towns" (Government, after «Confianza en los demás»; `#lens=hermanados&hermano=11012`) paints
each land hex by how many twinnings Wikidata records for the municipalities whose capital it holds, in classes (none,
1, 2 to 4, 5 to 9, 10 or more; a convention of this map), and rings those with one at the national view (`spots`). Its
panel finds a town with the search of «Cada 100 €» or a tap on a hex, gives the national sentences with the exact
figures in a fold, and lists the town's partners by country with the year of the pact when Wikidata has it. Picking a
town draws a line to each Spanish partner and to each partner abroad that falls on the map, and one ray per country to
the edge of the part of the screen nothing covers for those outside it, with a chip «Cuba · 3» that steps around the
legend and the town's own name; a ray gives the direction from the town, not a route. While a town is chosen the
minimap and the lens's rings give way.
Wikidata's P190 mixes official twinnings with friendship and cooperation pacts and covers about one municipality in
twelve: the panel's footer says so. Either side's statement counts; a pair whose pact Wikidata ends is left out
unless a later statement renews it; a pact recorded on a city and on the municipality it lies in counts once; a
disputed partner counts once, under a group with its countries' names joined, and the exact figures list every such
group (DECISIONS A370, A371, E680-E682, F290).
`pipeline/build/spain_hermanados.py` writes `hermanados.json` (docs/DATA_CONTRACTS.md). To take Wikidata as it is today:

    UV_FROZEN=1 uv run python -m pipeline fetch wikidata_hermanamientos --country es --force
    UV_FROZEN=1 uv run python -m pipeline process wikidata_hermanamientos --country es
    UV_FROZEN=1 uv run python -m pipeline build spain_hermanados --country es

`check` holds Madrid to 30 twinnings or more, France to first place and the total between 1,000 and 3,000: thresholds
that live edits do not trip.
## Night noise

The «Ruido de noche» / "Night noise" lens (hazards, after the bathing waters; `#lens=ruido`) paints the share of each
hex where the 4th-round strategic noise maps give 55 dB or more at night (Lnight, 23 to 7 h): Spain's quality target
for existing homes (RD 1367/2007, annex II, table A). The WHO's guideline values are lower (Lnight 45 dB for roads, 44
for rail, 40 for aircraft; Environmental Noise Guidelines for the European Region, 2018), but the maps start at 50 dB.
Every map is sampled on one 50 m lattice in EPSG:3035, so where a city's road map, the State's motorway and an airport
overlap a point counts once; the legend's steps (0, under 1 %, 1-5, 5-10, 10-20, 20 % or more) are a convention. A
hex no map reaches has no value, and the panel lists where there is none: agglomerations SICA expects for the round
without a delivery, road and rail authorities without a file, and municipalities of 100,000 residents or more in the
2021 Padrón (the year the maps show) that agglomeration maps reach for less than 2 km², with those that passed 100,000
later apart. The tooltip and the panel give each map's official count of people at
55 dB or more (people whose most exposed facade gets that much), one per sentence and never summed (DECISIONS A397,
A398, E707-E709, F299). Getafe and Torrejón de Ardoz report people in hundreds, as the directive's annex VI asks;
`PEOPLE_IN_HUNDREDS` multiplies them by 100, and `check` holds every agglomeration's bands to its Padrón so another file
in hundreds fails. Units named one way in the contours and another in the figures are joined by `unit_key` and
`UNIT_ALIASES`.

Each author writes the DF4_8 schema its own way: table prefixes, lower case, band names such as `LnightThan70` or
`Ln5559`, UTM coordinates (one file declares EPSG:3035 and writes UTM 28N), decimal commas. `sica_ruido` reads the
spellings it knows and fails on any other, so a new delivery cannot be half read. SICA updates the page; a file it
adds or drops is a NOTE in `check --country es`. To take it in, add it to `pipeline/sources/es/data/sica_ruido_4f.csv`
and run

    UV_FROZEN=1 uv run python -m pipeline fetch sica_ruido --country es
    UV_FROZEN=1 uv run python -m pipeline process sica_ruido --country es
    UV_FROZEN=1 uv run python -m pipeline build --country es

The 5th round is due in 2027: change `PHASE`, `DUE_YEAR` and `PAGE_URL` in `sica_ruido.py`, rebuild the pinned list, then
`fetch sica_ruido --country es --force`, `process` and `build`. The raw files live in `data/raw/sica_ruido/` (2.8 GB;
`data/raw` points at the datasets folder). They are not mirrored yet; to copy them to the klaus-mini datasets volume:

    rsync -a ~/src/ai/datasets/spainciv/sica_ruido/ klaus-mini:/Volumes/AI/datasets/spainciv/sica_ruido/

## Publishing

`uv run python -m pipeline package --country es` writes `spainciv.zip` and `dist/spainciv/`, the static site for
<https://spainciv.djinnfoundry.com/> (`site_url` in `pipeline/countries/es.py`). `web/index.html` is written for the
United States; `pipeline/site.py` gives Spain's page, when it is packaged or served, the head from the country's
`page` (Spanish title and description, canonical, og:* and twitter:* pointing at `site_url`) and a credit line along
the bottom of the map: the data sources, the SIANE attribution its CC BY 4.0 licence asks for, and usaciv's credit.
The same values reach the browser in `<script id="country-page">`, so the share image prints the right address,
sources and notice without rebuilding `world.json`. The social card, `og-image.png` (1200×630), is drawn from
`world.json`, `cities.json` and the country's `page` by `pipeline/card.py` whenever the site is packaged or served,
so it follows the data; it is not kept in the repo.

Spain's emblem replaces usaciv's star (DECISIONS A461): a hexagon in the star emblem's gold and blue with the outline
of mainland Spain's hexes in `world.json`, simplified, drawn by `pipeline/emblem.py` as `emblem.svg` (the favicon, the
top bar's emblem and the share image's), `favicon-32.png` and `apple-touch-icon.png`, and on the social card. Every
page of the site links them; the US page keeps its star. The Unciv mod has no star, so it does not change.

A shared link with a lens of `lenses.json` on goes to `lente/<id>` (served from `lente/<id>.html`, DECISIONS A462), or
`lens/<id>` from the map in English (A463): a page with that lens's name and the first sentences of its description,
in that language and within 200 characters, as its link preview, which opens the map on the
link's hash, as `juego.html` does for the games (A436). The lenses the browser adds (`web/js/ext`) keep the map's link.

The head also preloads the data files the first map paint waits for (`site.FIRST_DATA`, with `crossorigin` so the
preload serves the page's `fetch()`); `sources.json` loads once they are in, and leaves each source's file list to
`data/sources/files.json`, which the Almanac loads when its «Fuentes» page opens; and `check` holds the first paint's
files to 430 kB gzipped, and their English overlays to 98 kB (`pipeline/build/first_load.py`, DECISIONS A305, A306,
A309, A487, A488). The packaged page lists, with `<link rel="modulepreload">`, the strings of the first paint in Spanish
(`i18n/es.first.js`), then `boot.js` and `main.js` and every chunk they import statically, so the browser asks for the
whole chain at once (A438, A488); the strings of another language, and the extensions' half of the page's, load on
their own (`i18n/lazy.js`). `check` holds the modules of the first load to 595 kB, each gzipped on its own as `web/js`
has them. `web/dev/perf/` (not published) measures the first and the repeat visit (`load.mjs`) and «España ahora»
(`ahora.mjs`) in background tabs of a browser listening on DevTools port 9222, and `pages.mjs` serves a package
(`dist/spainciv`) as Pages does, with its `_headers`, ETags and brotli, to compare two local builds; with
`--cert`/`--key` (a certificate the browser trusts, from `mkcert localhost`) it serves HTTP/2 like Pages, which over
the phone's emulated latency is what makes the numbers comparable to the site's.

## Unciv

Spain is also a map for [Unciv](https://github.com/yairm210/Unciv), the open-source Civilization V (desktop and
Android). `pipeline/build/spain_unciv.py` writes `sites/es/data/unciv.json`: the Unciv `TileMap` (83 × 53 tiles 25 km
across, base ruleset Civ V - Gods & Kings) and a summary of what is on it. `pipeline/build/unciv.py` holds the format
(read in Unciv's source, file paths in its docstring), the resampling of world.json's 10 km hexes, the terrain rules,
the rivers on tile edges and the resource placement that keeps every resource on a terrain the ruleset allows. When
the site is served or packaged, `pipeline/play.py` makes from it:

- `unciv/Spainciv-Unciv.zip`: the mod, one folder `Spainciv Unciv/` with `jsons/ModOptions.json`,
  `jsons/TileResources.json` (its own resources: the Iberian pig, olives and olive oil, the wind, the sun and the spa
  waters), `jsons/Nations.json` (the 17 autonomous communities
  as civilizations, Ceuta and Melilla as city-states), `jsons/Events.json` and `jsons/GlobalUniques.json` (the fire
  season, E95, and the raids on the coast, E534), `jsons/Buildings.json` (the buildable Spanish wonders, E259, and the
  olive mill, E428), `jsons/TileImprovements.json` (the coastal watchtower, E535), `jsons/Policies.json` (the policy
  branch «Gaceta de Madrid», A358),
  season, E95, the raids on the coast, E534, and the Roman roads' gold per connection, E673), `jsons/Buildings.json` (the buildable Spanish wonders, E259, and the
  olive mill, E428), `jsons/TileImprovements.json` (the coastal watchtower, E535),
  `jsons/translations/Spanish.properties` (the Spanish of the nations, the fire season and the wonders, one file
  for every feature, written by `unciv.properties`: A32; English is the mod's own text), `maps/España` (the map, gzip
  + base64 as Unciv saves it, naming the mod in `mapParameters.mods` so choosing it turns the mod on, with each
  community's starting location at its capital), `Images/ResourceIcons/` (the pig, the olives and the oil),
  `Images/NationPortraits/`
  (each nation's flag on a disc), `Images/NationIcons/` (the city-banner icon of each community; a city-state's
  banner uses Unciv's own icon of its type) and `Images/BuildingIcons/` (each wonder's silhouette and the mill's
  millstone), `Images/ImprovementIcons/` (the watchtower's black silhouette, like Unciv's own), `Images/PolicyIcons/`
  (each law's white silhouette, tinted by the policy picker) and `Images/PolicyBranchIcons/` (the branch's, a gazette's front page), all in one atlas (`game.atlas`, `game.png`, `Atlases.json`, which
  Android needs), `preview.png`, a bilingual `README.md` and `LICENSE` (CC BY 4.0);
- `unciv/espana`: the bare map for the game without mods, saved as `España` by the page's link: the same map without
  the pig, the communities or the fire season, which only exist with the mod; Spain starts in Madrid and "Any Civ"
  players in the largest urban areas;
- `jugar.html` (Spanish) and `play.html` (English): how to play it and what is real data and what is game
  convention, linked from the help dialog in its language.

The community with the highest oldest-old index (residents aged 85 and over ÷ those aged 65 and over, INE census
of 2026), Castilla y León, has a second unique, "[+10]% growth [in all cities]": the index is real data, the growth a
game convention (E110), and the page says both. The communities whose residents rate their life 7 to 10 more often
than Spain's beyond the survey's margin (INE ECV 2025: Navarra, Illes Balears, Euskadi and Aragón) have one more,
"[+1 Happiness] [in all cities]"; none loses anything for being below (E227).

Seven Spanish monuments are World Wonders a city can build (`pipeline/build/spain_unciv_wonders.py`, source
`wikidata_maravillas`): the Tower of Hercules, the Aqueduct of Segovia, the Mosque-Cathedral of Córdoba, the Cathedral
of Santiago de Compostela, El Escorial, the Sagrada Família and the Guggenheim Museum Bilbao. Their names, dates and
places come from Wikidata; the era comes from the date, and the cost, technology and effects are copied from a
Civ V wonder of that era and of the same kind (the Great Lighthouse, the Hanging Gardens, the Great Mosque of Djenne, Notre
Dame, the Forbidden Palace, Cristo Redentor, the Sydney Opera House), all game conventions that each Civilopedia page
states. The community holding the monument builds it 20% faster, Unciv's own Alhambra included for Andalucía (E259,
E260); the AVE and a second Alhambra are left out (E261). Checked in the same Unciv 5.0.1 jar with the mod installed
from its URL: the combined ruleset validates with no warning; each wonder has its model's cost (185 to 1,250 at
Standard speed) and its technology's era; inland cities are refused the coast-bound Tower of Hercules and Guggenheim
while coastal ones (Barcelona, Vigo, València) are not; each home nation's capital gets +20% production on its own
wonders and nothing on Petra; the Mosque-Cathedral adds 3 faith and 1 culture and a free Mosque; a 100-turn game on
Quick speed with Galicia and seven AI communities runs without an error (Euskadi built the Aqueduct of Segovia); and
the Civilopedia reads in each language. Each wonder's quote shows only in the popup Unciv opens when the wonder is
built (`docs/images/es-unciv-maravilla.jpg`, `docs/images/en-unciv-maravilla.jpg`).

The provinces where at least twice Spain's red, roe and fallow deer per km² are hunted (Anuario de Estadística
Forestal 2024) get the base ruleset's Deer, one each, on the free forest or tundra tile with the most land in 2007
atlas squares of roe or red deer, after the livestock (`pipeline/build/spain_unciv_caza.py`, E448): six provinces, five
with a tile. The two is a game convention the page states, and the deer never decide a community's unique.

Six more mechanics come from lenses already on the map (A310-A315). Three are alerts whose chance follows each
community's own figure against Spain's, a convention times the ratio (`pipeline/build/spain_unciv_alerts.py`): a strike
from the Industrial era (MITES strike days per employee, 2019-2025; negotiate for gold or lose 15% production for three
turns), an earthquake checked every five turns (the IGN's peak ground acceleration; the penalty skips cities with the
mod's Seismic-resistant Construction) and a storm on the coast (days with an orange or red AEMET coastal warning,
2019-2025; a Harbor spares a city). Two are resources placed last on free tiles: Wind Resource and Solar Resource on the
tiles reaching 1.25 and 1.10 times Spain's mean wind and irradiation, unless half or more of the tile is in MITECO's
«máxima» sensitivity (13 and 16 tiles), worked by a Wind Farm or a Solar Farm; and Spa Waters, a luxury, where the
Imserso programme's 76 spas are (40 tiles), worked by a Thermal Spa. Sheep stay as they were: the comarcas with three
times Spain's sheep per km² have no Hill tile, the only terrain Unciv allows sheep on. The sixth names the great people from the lens «Grandes personajes»: a community's own list where Wikidata puts the
birthplace in it, Spain's otherwise (`pipeline/build/spain_unciv_personajes.py`; the rules are in A315).

The olive chain (`pipeline/build/spain_unciv_almazara.py`, E428): Olives, a bonus resource improved by a plantation,
stand on the 22 agricultural comarcas with at least four times Spain's density of olive groves (21 tiles). A city
with improved Olives in its territory can build an Olive Mill (Calendar), which provides one Olive Oil, a luxury with
no terrain, and +1 production on each Olives tile. Where the olives stand is real data; the mill, its technology and
its effects are game conventions, and its Civilopedia gives the oil Spain's and Jaén's mills made in the 2024/25 SIMO
campaign, one rounded figure a line. With the olives, Andalucía's unique moves from Fish to Olives: it holds 19 of the
21 tiles. Checked headless against the Unciv 5.0.1 jar (its `GameStarter` on this map with the mod): the combined ruleset
validates with no warning; a city founded next to an Olives tile cannot build the mill without Calendar and, with
Calendar, not until the olives have a plantation; then it can, and once built the civilization has 1 Olive Oil.

Raiders on the coast (`pipeline/build/spain_unciv_raids.py`, E534, E535): from the Medieval era until the Industrial
era, every 10 turns, corsairs can land in Andalucía, Illes Balears, Cataluña, the Comunitat Valenciana and Murcia, the
five nations tagged `Mediterranean shore` (A235), when they have a coastal city; the chance grows with their Coastal
tiles, out of the 74 the five hold at the start. A civilization with one unpillaged Coastal watchtower (a tile
improvement on Coastal land, Engineering, +1 culture) per coastal city gets the warning in time and loses a harvest;
any other pays a ransom or loses one population in each coastal city. The towers and the raids are Wikidata's
(`_torres`, the lens's); frequency, window and effects are conventions the Civilopedia and the pages state. The mod
validates with `java -jar Unciv.jar mod-ci` run in its folder: no error, no new warning, and the tag noted with
severity OK. Only the tagged nations can build the watchtower (`Only available <for [Mediterranean shore]
Civilizations>`). Nobody has played it yet: the popup, the warned and unwarned split and building the watchtower are
checked by Unciv's validator and the tests' evaluator only, and the rates have not been tuned by autoplay (the E463
harness is not in the repository).
Replant forest («Repoblar el monte», `pipeline/build/spain_unciv_repoblar.py`, E577): a worker's improvement, with
Mining, on plains, grassland, tundra or hills without a feature (not desert or snow hills), that takes 10 turns and leaves the tile with Forest
and no improvement (Unciv's `OneTimeChangeTerrain`, triggered when the improvement is built). In vanilla Unciv a felled
forest never comes back. Its Civilopedia gives, rounded, the share of Spain's planting split by type that goes where
there was forest (several communities report all of theirs as one type) and the yearly area of plants replaced on
protective and productive planting (reposición de marras, of that year's planting or an earlier one; Anuario de
Estadística Forestal, the lens's years); turns, technology and the forest appearing when the work ends are
conventions, and so is the loop it allows: felling the replanted forest gives production like any forest.

Laws of the Gaceta («Leyes de la Gaceta», `pipeline/build/spain_unciv_leyes.py`, source `boe_leyes`, A358-A360,
E668-E670): an eleventh policy branch, «Gaceta de Madrid», beside the ten of Gods & Kings, which stay as they are. It
opens in the Industrial era with +2 culture in each civilization's capital, and completing it gives +10% culture in every city. Its
nine members are laws published in the Gaceta de Madrid from 1833 to 1916, a selection on themes the game already has (the provincial division, Mendizábal's
sale decree, weights and measures, railways, public instruction, forests, water, the Civil Code and national parks),
none requiring another. The BOE gives each one's official title, number and publication date, and its consolidated
legislation says whether a law is in force (today the Civil Code only; a law outside that collection is called
neither in force nor repealed). The era follows the year as for the wonders (from 1870, Modern: water, the Civil Code
and national parks wait with `Only available <starting from the [Modern era]>`), and each effect, the opener, the
finisher and the AI priorities (Tradition's) are conventions the Civilopedia, the page and the README state. Each
law's Civilopedia says why its effect using only what its official title says, links to its published text and ends with the BOE's citation; the Civil Code's adds that its
consolidated text is for information only and when it was last updated. The one-time 300 gold of Mendizábal's decree
is Standard speed's, modified by game speed like every one-time gain of Gods & Kings. Two effects repeat a base one and
multiply with it (the provincial division with Tradition's opener, the railways with Trade Unions); the page says so.
The branch counts towards the cultural victory's five completed branches.

The page, the README, the resource names and the nations' texts in Spanish and English are templates in
`pipeline/templates/` (A17, A28). The rules and the reasons are DECISIONS.md E51, E60–E62, E87, E88, E95, E110, E154,
A15, A17, A28, A32, F17, F29, F40 and F44. The map was checked in Unciv 5.0.1 (the jar of the GitHub release, run with
`java -jar`): the mod installed through "Download mod from URL", the map in the editor with every resource kept
(`docs/images/es-unciv-editor.jpg`), the 19 nations in the nation picker, and a 45-turn game with Galicia against the
other 16 communities, each at its capital or beside it and Spain left without a starting location
(`docs/images/es-unciv-partida.jpg`, the north with the capitals of Euskadi, Navarra, Cantabria and La Rioja).
The fire season was checked in the same jar with the whole mod installed from its URL: the combined ruleset
validates; over a 100-turn game on Quick speed with Galicia and seven AI communities, five of them took the
production penalty 14 times, each for 5 turns, always started on a turn that is a multiple of 5, never two at once on
one civilization and never on a city-state; Unciv's countable equals the Python weights on every civilization's
tiles; with 40 gold (60 × 0.67) only "let it burn" is offered and with 41 both choices; the popup reads in Spanish and
in English by the game's language (`docs/images/es-unciv-incendio.jpg`, `docs/images/en-unciv-incendio.jpg`: the
popup panel cropped from a 1000 px wide window, so its text stays legible at phone width). The regional fiesta
application (`docs/images/es-unciv-fiesta.jpg`, `docs/images/en-unciv-fiesta.jpg`) and the wonder-built popup were
retaken the same way with the mod unzipped from a fresh package into an empty Unciv data folder: a small program on the
jar starts a game, queues the popup and saves the window's frame buffer, so no keystroke or focus is needed.

The mod's GitHub repository (`DjinnFoundry/Spainciv-Unciv`, topics `unciv-mod` and `unciv-mod-maps`, so it shows in
the game's mod browser) holds the zip's folder as it is: unzip `unciv/Spainciv-Unciv.zip` from a fresh package and
commit the contents of `Spainciv Unciv/` at the repository's root.

The site is a Cloudflare Pages project of its own (`spainciv`, account Djinn Foundry), deployed by hand:

    npm ci --prefix mcp      # once: the esbuild the package bundles the scripts with
    uv run python -m pipeline package --country es
    wrangler pages deploy dist/spainciv --project-name spainciv --branch main

The package bundles `web/js` into `js/main.js` and minified chunks, one per extension and the shared ones
(`pipeline/bundle.mjs`, DECISIONS A487); `web/js` stays as it is, and the tests and a local server read it module by
module.

The package serves every script, style, data file and screenshot under a content-hashed name in `a/`
(`a/js/main.<hash>.js`, `a/data/world.<hash>.json`; `pipeline/assets.py`, DECISIONS A437): the hash covers the file and
everything it references, so a deploy changes the name of whatever changed and nothing else, and the package's
`_headers` lets a browser keep `/a/*` a year (`immutable`). The pages, `robots.txt`, `sitemap.xml`, `og-image.png`, the
source zip and the Unciv downloads keep their names and revalidate on every visit, Pages' default; a returning
visitor asks for the page, gets a 304, and the names in it say which assets are new. `data/` keeps its files by name
too, as copies, for the MCP server and anyone who reads them by path; `wrangler pages deploy` uploads a file's bytes
once, so the copies cost no upload, but `spainciv.zip` grows by them. A tab left open across a deploy still holds the
old page: an extension or panel it has not loaded yet asks for a name the new deploy no longer has and fails to load
until the page is reloaded.
