# spainciv: Spain as a strategy-game map, built from public data

**Live: [spainciv.djinnfoundry.com](https://spainciv.djinnfoundry.com/)** · A port to Spain of Andrej Karpathy's
[usaciv](https://karpathy.ai/usaciv/) (MIT). The US map still builds from this repository, byte for byte.

![Spain drawn as a 4X strategy map: hex terrain, provinces, rivers and the banners of its urban areas](docs/images/es-hero.jpg)

spainciv is an interactive map of Spain in the style of a turn-based strategy game. Terrain comes from elevation and
land-cover data, city banners show yields based on employment, and provincial GDP becomes Gold. The in-app Almanac
lists the public data behind the map.

<table>
  <tr>
    <td><img src="docs/images/es-valencia.jpg" alt="The Valencian coast up close: the huerta, the inland ranges, València, Sagunt and Castelló"></td>
    <td><img src="docs/images/es-castellon.jpg" alt="Castelló's City View: its districts make it a Ceramics city, 11 times the national share of ceramics, glass and cement jobs"></td>
  </tr>
  <tr>
    <td><img src="docs/images/es-income.jpg" alt="The income lens: mean net income per person, high in the Basque Country, Navarre, Madrid and Catalonia"></td>
    <td><img src="docs/images/es-andalucia.jpg" alt="Málaga, Granada and Sierra Nevada National Park, with motorways and railways on the hexes"></td>
  </tr>
</table>

## What's in it

- **The map**: 5,843 land hexes 10 km across, in an equal-area projection centred on Spain, with the Canary Islands in
  an inset. Relief from ETOPO1, land cover from CORINE 2018, the 52 provinces and 8,132 municipalities from the IGN's
  SIANE, rivers, motorways and railways.
- **Cities** are the 86 large urban areas of the Atlas Digital de las Áreas Urbanas (Madrid's has 52 municipalities and
  6.6 million people), like the US map's metro areas.
- **Yields**: Food, Production and Culture count employed residents by CNAE section (INE Annual Population Census);
  Science is R&D personnel (INE R&D statistic, by autonomous community, shared below it by the census Science
  workers); Gold is GDP (INE regional accounts), published down to provinces only.
- **Districts and city types** come from each city's industry specialisation against the national share: Castelló is a
  Ceramics city, Vigo and Valladolid are Motor cities.
- **Lenses**: population density, residents today against 1900 (INE censuses), income, poverty and mean age (INE household income atlas), born abroad and higher
  education (INE Annual Population Census), homeowners (2021 Census), land cover, broadband coverage, commuting, home
  value per m² (by province), religious weddings (Spain has no religion census) and burnt area (EFFIS); public finance:
  income tax per return and as a share of gross income (AEAT), town hall spending, local taxes and debt per inhabitant
  (Ministerio de Hacienda); longevity: life
  value per m² (by province), religious weddings (Spain has no religion census), burnt area (EFFIS), hectares planted
  per 100 burnt by province (MITECO's forestry yearbook against EFFIS), and livestock
  units per km² and the main species by agricultural comarca (INE Censo Agrario 2020); longevity: life
  expectancy at birth and at 65, the oldest old (85+ among 65+), centenarians and longevity zones; heritage, museums, castles
  and bullrings (Wikidata), ancient peoples, languages, Blue Flag beaches, the spas of the Imserso Thermal
  Programme (BOE); food denominations and regional dishes;
  famous people by birthplace (Wikidata), with a year control that shows who was alive;
  Fiestas de Interés Turístico, bars per inhabitant (OpenStreetMap), tourist dwellings (INE) and this map's own
  party index.
- **Elections**: the list with most votes, turnout and vote fragmentation (effective number of parties) in every
  Congreso general election from 1977 to 2023, by municipality from the Ministerio del Interior and spread over the
  hexes like the population, with an election selector and a one-by-one play
  ([#lens=elecciones&eleccion=1982-10](https://spainciv.djinnfoundry.com/#lens=elecciones&eleccion=1982-10)).
- **Surnames**: each province's most common first surname and its most characteristic one, the share of residents
  with one of its ten most frequent, and a search for yours: its ‰ in every province where it is among INE's 50, its
  figures in Spain and a link to INE's own table
  ([#lens=apellido&apellido=ALQUEZAR](https://spainciv.djinnfoundry.com/#lens=apellido&apellido=ALQUEZAR)).
- **Government**: life satisfaction and trust in others by autonomous community (INE Living Conditions Survey),
  coloured by whether each is above or below the rest of Spain beyond the survey's 95% margin, with its share, sample
  and margin in the tooltip; Ceuta and Melilla stay blank, their samples too small.
- **A day in Spain**: what people do at each ten minutes of the day by autonomous community (asleep, eating, working,
  watching TV), from INE's Time Use Survey 2009-2010 microdata, with margins and a play through the day; and the
  midday meal against the sun: Madrid's mean solar noon goes from about 13:30 in winter to about 14:15 in summer
  while the meal stays around 14:40
  ([#lens=un_dia&rutina_ver=sol](https://spainciv.djinnfoundry.com/#lens=un_dia&rutina_ver=sol)).
- **Reservoirs**: the water in each basin week by week since 1988, from the Boletín Hidrológico (MITECO), with a ring
  per reservoir, the series' lowest and highest weeks and a year-by-year play
  ([#lens=embalses](https://spainciv.djinnfoundry.com/#lens=embalses&semana=1995-11-07)).
- **Population projections**: INE's projection of every province's population and of its share aged 65 and over, year
  by year to 2041, with Spain's eight migration and fertility scenarios to 2076. A scenario if current trends hold,
  not a forecast ([#lens=proyeccion_poblacion](https://spainciv.djinnfoundry.com/#lens=proyeccion_poblacion&proyeccion_horizonte=2041)).
- **What's new**: a top-bar list of what changed in the latest release of eleven sources (reservoirs, tourist
  dwellings, appraised value, Padrón, burnt area, broadband, airports, ports, GDP, surgical waiting list, bathing
  water) against the
  release before it, worked out when the map is built. Clicking an item or one of its lines outlines the places it
  names and flies to them, with the item's lens on where there is one.
- **Since your last visit**: a returning visitor gets a card with what moved since the data they last saw: the
  reservoirs of their basin, the days AEMET put their warning zone in orange or red, and their municipality's Padrón
  when a new year is out, one rounded figure each and the exact ones in a fold. The place is a municipality, picked by name
  or with a tap on the map; the browser keeps only dates and that place.
- **Air pollution**: NO₂ and PM2.5 annual means and the days of ozone above 120 µg/m³ in 2025 at MITECO's measuring
  stations, against the WHO guidelines and the EU limits; only hexes with a station are coloured
  ([#lens=aire_no2](https://spainciv.djinnfoundry.com/#lens=aire_no2&tipo=fondo)).
- **Chimneys**: the tonnes of CO₂, NOx, SOx, PM10, ammonia and methane each industrial complex declared to have released
  to air in 2024 to Spain's PRTR register, added up per hex, with one mark per complex. Only complexes above the
  register's capacity thresholds report, so traffic, heating and most farming are missing; this is what comes out, not
  what people breathe ([#lens=chimeneas_co2](https://spainciv.djinnfoundry.com/#lens=chimeneas_co2&sector=1)).
- **Bathing water**: the Ministry of Health's 2025 class of each of the 2,296 bathing-water sampling points, at sea and
  inland, at its published position; a hex takes the worst class of its points. The class is the Ministry's, from four
  seasons of samples, and is not recomputed ([#lens=aguas_bano](https://spainciv.djinnfoundry.com/#lens=aguas_bano&agua=mar)).
- **COVID-19 by province**: weekly reported cases, hospital admissions and deaths per 100,000 from January 2020 to
  June 2023, from RENAVE's definitive files (ISCIII), with Spain's line, the dates the surveillance rules changed and
  the provinces from highest to lowest; only what was notified, with no model
  ([#lens=covid_hosp](https://spainciv.djinnfoundry.com/#lens=covid_hosp&semana=2020-03-23)).
- **Battles and sieges**: the battles, naval battles and sieges Wikidata places in today's Spain, from 228 BC to 1939,
  counted per hex by decade, century or every age, with a dated list linked to Wikipedia; no sides, winners or
  casualties ([#lens=batallas](https://spainciv.djinnfoundry.com/#lens=batallas&batallas_anio=1808)).
- **Wheat silos**: the silos and granaries of the State's Red Nacional de Silos y Graneros put in service in each hex
  up to a chosen year, 1940 to 1989, from Wikidata, with what FEGA still owns and has sold; units, never tonnes, since
  no open source gives each one's capacity ([#lens=silos](https://spainciv.djinnfoundry.com/#lens=silos)).
- **Weather warnings**: the days each year on which AEMET had an orange or red warning in force for each of its 182
  warning zones, from June 2018, by phenomenon. A count of warnings issued, each zone with its own thresholds, not of
  weather that happened ([#lens=avisos](https://spainciv.djinnfoundry.com/#lens=avisos&fenomeno=lluvias)).
- **Heat-attributed deaths**: the deaths from all causes that ISCIII's MoMo model attributes to heat in each province,
  added up from 16 May to a chosen day of each summer since 2015, per 100,000 residents, with AEMET's heat warnings of
  each day under the daily line. A model's estimate, not a count of death certificates; summers are compared, provinces
  are not ranked (`#lens=calor&calor_dia=2022-07-19`). Not on the public site yet: MoMo publishes no licence, and the
  lens ships only once that is decided (DECISIONS F298, A400); `MOMO_PREVIEW=1` builds it locally.
- **Strikes**: the days not worked due to strikes per 1,000 employees in each province, year by year from 2019, from
  the Ministry of Labour's «Afiliados en Huelgas» series and the Social Security's month-end employees, general strikes
  included; 2026 is partial and provisional. Spain's figure also sits in the economy advisor
  ([#lens=huelgas](https://spainciv.djinnfoundry.com/#lens=huelgas)).
- **Weddings by month**: each province's weddings per day in a month against its mean day of the year (INE, 2025),
  all, civil or religious, on the month the fiesta calendar and the climate share; provinces with fewer than 120 a year
  of the form shown stay blank ([#lens=bodas_mes](https://spainciv.djinnfoundry.com/#lens=bodas_mes&mes=8)).
- **Public employees**: the people working for the State, the regions, the town halls and provincial councils and the
  public universities in each province per 1,000 residents, from the January 2026 bulletin of public administration
  staff (EPSAP microdata) and INE's population on 1 January; views by administration, the provinces by name only,
  each person counted where they work (each university whole in the province the bulletin gives it). Spain's figure also sits in the economy advisor
  ([#lens=empleo_publico](https://spainciv.djinnfoundry.com/#lens=empleo_publico)).
- **Businesses won and lost**: the change in active businesses from 1 January 2023, the first year INE calls
  comparable, to the latest DIRCE (table 4721), each counted where its head office is; municipalities with 100
  businesses or more in 2023 carry their own change and the rest of each province goes together. Spain by sector and
  the provinces sit in the economy advisor ([#lens=empresas_saldo](https://spainciv.djinnfoundry.com/#lens=empresas_saldo)).
- **Inventions**: national patent and utility model applications per 100,000 residents in each province, 2024 and
  2025, from the OEPM's monthly workbooks by province (each counts where its first applicant lives) and the Padrón;
  both kinds together, patents only or utility models only. The year under way is for Spain only, against the same
  months of the year before. The knowledge advisor gives each community's figure
  ([#lens=patentes](https://spainciv.djinnfoundry.com/#lens=patentes)).
- **Power cuts**: the minutes a year each province's installed medium-voltage power went without electricity (TIEPI,
  from MITECO's GECOS), by default the 2017-2021 mean, by zone (urban to rural scattered) and year from 2003 to 2021,
  with the share of each cause. The legal limit is per distributor, and the open data pool them by province, so the
  map never says who broke it. The energy advisor adds that rural scattered zones go without power more than four
  times as long as urban ones, and in the Unciv mod an unserviced grid ends in a blackout, more often in the
  communities whose distributors have more faults of their own ([#lens=cortes](https://spainciv.djinnfoundry.com/#lens=cortes&cortes=RD)).
- **Twinned towns**: how many twinnings Wikidata records for the municipalities of each hex, and for a chosen town a
  line to each Spanish partner and to each one on the map, and a ray per country towards the rest. Wikidata mixes
  official twinnings with friendship pacts and many towns have none recorded
  ([#lens=hermanados](https://spainciv.djinnfoundry.com/#lens=hermanados&hermano=11012)).
- **Night noise**: the share of each hex where the official strategic noise maps of the 4th round give 55 dB or more
  at night, Spain's target for homes (RD 1367/2007), from roads, rail, aircraft and industry, with each map's own count
  of people (never added up). A hex without colour has no map: the panel lists the agglomerations, authorities and big
  municipalities without one ([#lens=ruido](https://spainciv.djinnfoundry.com/#lens=ruido)).
- **Where would you move?**: weigh 15 criteria (climate, rent, income, unemployment, hospital, train to Madrid, age,
  education, size, fiestas, beaches, commerce) and the 86 large urban areas are ordered by the mean of their percentiles,
  each with its real values; a score is the map's convention, not advice
  ([#lens=mudarte](https://spainciv.djinnfoundry.com/#lens=mudarte&mudarte=invierno2.alquiler-3.tren-1)).
- **Residential, commercial, industrial**: the Catastro's urban properties by use on each hex, grouped in three as
  SimCity does (a game convention), with a meter that puts the hex's bars next to Spain's. It counts what is
  registered, not demand; the foral territories have no figure ([#lens=rci](https://spainciv.djinnfoundry.com/#lens=rci&rci=i)).
- **Wildlife**: where the Iberian lynx, brown bear, wolf, Spanish imperial eagle and bearded vulture were reported in
  2013-2018 (MITECO's 10 km grids for the EU Habitats and Birds Directive reports), with the latest lynx and wolf
  censuses beside them.
- **Energy**: mean wind speed at 100 m (Global Wind Atlas 4.0), yearly solar irradiation (PVGIS 5.3, 2005-2023) and
  the renewable capacity in service in each hex, plant by plant (powerplantmatching), with a table by province in the
  energy advisor.
- **Hours to Madrid by train**: the shortest timetabled journey to Madrid from every hex on one stated weekday, from
  the Renfe, Ouigo and Iryo timetables, with the day's stations, the track with trains and the Adif track without
  passenger trains ([spainciv.djinnfoundry.com/#lens=rail_madrid](https://spainciv.djinnfoundry.com/#lens=rail_madrid)).
- **Migration**: the balance of moves with the rest of Spain and with other countries per 1,000 residents, on one
  scale, and the moves between provinces in 2024: pick a province and see where its newcomers came from, where its
  leavers went and the net, with arcs to its eight largest partners (INE Estadística de Migraciones y Cambios de
  Residencia; [#lens=migration_flows](https://spainciv.djinnfoundry.com/#lens=migration_flows&prov=42&flujo=salen)).
- **Hospital and urgent care**: minutes by car from every municipality's capital to the nearest public general
  hospital and to the nearest urgent care (hospital or out-of-hours point) of the Ministerio de Sanidad's catalogues,
  routed by the IGN's CartoCiudad service without traffic, with the share of residents more than 30 min and 1 h from a
  hospital ([#lens=hospital](https://spainciv.djinnfoundry.com/#lens=hospital)).
- **Waiting lists**: the mean days already waited on the public health system's surgical list and for a first
  specialist consultation on 31 December 2025, by autonomous community, from the Ministerio de Sanidad's SISLE-SNS
  reports ([#lens=surgery_wait](https://spainciv.djinnfoundry.com/#lens=surgery_wait)).
- **Nursery school, ages 0–2**: the share of children aged 0 to 2 enrolled in early childhood education in 2025-26
  (provisional figures), by autonomous community, from the Ministry of Education's net enrolment rates; only centres authorised by
  the education administration count ([#lens=escuela_infantil](https://spainciv.djinnfoundry.com/#lens=escuela_infantil)).
- **By car**: the driving time from any hex to every other over OpenStreetMap's roads at OSRM's car speeds, without
  traffic, and a panel that routes from A to B with the time, the km, the main roads and the towns on the way, plus a
  guessing game between two urban areas ([#lens=coche](https://spainciv.djinnfoundry.com/#lens=coche&hasta=46250)).
- **Train or car?**: for each hex, which gets to Madrid first, the fastest train of the day or the car without
  traffic; the route panel adds the train under the car and a game that asks which arrives first between two urban
  areas ([#lens=tren_coche](https://spainciv.djinnfoundry.com/#lens=tren_coche)).
- **Wonders**: the 16 National Parks.
- **Play it**: the same Spain as a map for [Unciv](https://github.com/yairm210/Unciv), the open-source Civilization V
  (desktop and Android), with its real coast, relief, rivers and resources (wine where the wine denominations are,
  salt, marble and iron where the IGME lists workings) and a fire season: every 5 turns a great fire can break out on
  a civilization's land, more often in hills and mountains, with the odds per tile from the fires EFFIS mapped in
  Spain; how many there are (one a season for all of Spain, against about 30 in EFFIS) is a game convention. Two
  chains of events follow real rules and counts: after a fire you replant or let the land regrow, with the AI choosing
  in the proportion of what Spain planted against what burnt; and a fiesta climbs from regional to national and
  international tourist interest with the waits of Orden ICT/851/2019. A worker can replant a felled forest, which
  vanilla Unciv never brings back. Seven Spanish monuments can be built as
  wonders: name, date and place from Wikidata, cost, technology and effects copied from a Civilization V wonder of the
  same era ([play.html#wonders](https://spainciv.djinnfoundry.com/play.html#wonders)). A city with Scientific Theory
  can build a nursery school, whose Civilopedia quotes the Ministry of Education's enrolment rates of children aged 0
  to 2; its effect, 10% faster growth, is a game convention. How to install it:
  same era ([play.html#wonders](https://spainciv.djinnfoundry.com/play.html#wonders)). The communities whose patent
  and utility model applications per resident are above Spain's by more than chance would give get 10% more science
  in every city, a game convention on a real figure. How to install it:
  [spainciv.djinnfoundry.com/play.html](https://spainciv.djinnfoundry.com/play.html).
- **Guess the hex**: a daily game on the map. Six clues from the map's data describe one 10 km hex; click where you
  think it is, with six tries, distance and direction after each, and a spoiler-free result to share as text or as an
  image; each win colours its province in an album of Spain's 50 provinces, community by community, and wins unlock
  two harder modes, "No relief" and "One clue"
  ([spainciv.djinnfoundry.com/#juego](https://spainciv.djinnfoundry.com/#juego)). A shared result's link carries its
  day: opened later, it plays that day's hex as a challenge that counts for no streak, album or level
  ([#juego=d1](https://spainciv.djinnfoundry.com/#juego=d1)).
- **Advisors' requests**: a second daily game in the same panel. An advisor asks for a hex that meets two or three
  thresholds on the map's lenses, elevation or climate ("more than 1000 m of mean elevation and at least one fiesta
  of national or international tourist interest"); the hex tooltip adds the climate figures no lens shows, five tries
  check each condition against the hex's real value, and at the end every hex that met it is highlighted ([#juego=encargo](https://spainciv.djinnfoundry.com/#juego=encargo)). Each request met earns favor with
  that advisor: a new greeting and one more voice in the panel after one, a hint after three.
- **Three cities**: a third game in the same panel. Found three cities on the real map and grow them over ten turns
  (the Padrón years 2016 to 2025); each turn every city takes one hex, the one you pick or the one with the most
  heritage, and scores its Food, Production, Science and Culture (INE census and R&D statistic) and its residents of
  that year in ten-thousandths of Spain's, plus two game rules scored apart: its surroundings (rivers, sea, wonders) and
  its trades (10 % more of a yield where the city has a larger share of professionals, craft workers or farm workers
  than Spain, from the census by occupation). Wonders of three of the four classes win a Heritage victory; the daily
  mode draws one community for everyone, a finished game says what share it makes of the best game the search found
  there, and it shares its moves as a link ([#juego=partida](https://spainciv.djinnfoundry.com/#juego=partida)). «Play in
  1900» runs the same game on the ten censuses from 1900 to 1991, scoring only the residents, with the goal of growing
  more than Spain.
- **Camino de Santiago**: another tab in the same panel walks the Camino Francés, one of its 33 FEAACS stages for each
  day you find the hex, from Saint-Jean-Pied-de-Port to Santiago, with a pilgrim passport stamped town by town. The goal
  is Saint James's Day, 25 July, of the 2027 Holy Year (or 2032 for a start after 23 June 2027), and when the deadline
  gets close the tab says how many days you have to spare
  ([#juego=camino](https://spainciv.djinnfoundry.com/#juego=camino)).
- **A life**: pick a province, a birth year from 1975 and a sex, and the game draws a life from INE's age-specific
  rates: a name, a first marriage or none, children one by one and the age at death, in time order, each step with an
  INE figure for that year or the cohort's figure computed from INE's rates, and the exact figures and tables in a
  fold. After 2025 the 2025 rates stand in, and every figure that uses them says so. A link opens the same life again ([#juego=vida](https://spainciv.djinnfoundry.com/#juego=vida)).
- **For AI agents**: an MCP server, `spainciv-mcp` ([mcp/](mcp/README.md)), lets an agent query and cross the map's
  data with each figure's source and caveats, play the hex game and «Three cities», and play Unciv on this map with
  Unciv's own engine; how to connect it is on [agents.html](https://spainciv.djinnfoundry.com/agents.html).
- **Logbook**: the game panel's last tab keeps, in your browser only, a dated record of what you played: the hex of
  the day, the advisors' requests, the expeditions you sent, and the provinces, communities, modes and streaks they
  brought; the week saves as an image that never names today's place.
- **Spain to discover**: a fog of war (Map menu, "To discover") over the land you have not looked at yet. Hovering,
  clicking, searching and the daily game clear it while the switch is on, more land at a time the farther out the map is
  zoomed; a panel counts the share of Spain explored, by region too.
- **Spain now**: another switch in the Map menu ("Spain now", 🌙) shades the night over the map minute by minute, from
  twilight to full night, and draws the line where the Sun is setting or rising. A card says what time it is on the
  mainland and in the Canary Islands, where the Sun sets or rises now, which declared fiestas fall on their date today
  (a click flies to them) and how long until the next solar eclipse
  ([#layers=roads,rail,hubs,military,wonders,ahora](https://spainciv.djinnfoundry.com/#layers=roads,rail,hubs,military,wonders,ahora)).

The map is in Spanish and English: it opens in the browser's language and a switch in the top bar changes it
(interface in `web/js/i18n/`, data texts in an English overlay next to each data file; see docs/SPAIN.md). The US
map keeps its English. What is still missing, and why, is in
[ROADMAP.md](ROADMAP.md): ports and airports, power plants, universities and the national-park visitor counts.

## Run it

You need [uv](https://docs.astral.sh/uv/). The pipeline is Python with the standard library only; the site is static
ES modules and Canvas 2D, with no npm and no build step.

```bash
uv run --locked python -m pipeline serve --country es  # Spain at http://127.0.0.1:8765, data included
uv run --locked python -m pipeline serve               # original United States map
uv run --locked python -m pipeline all --country es    # rebuild Spain, downloads ~730 MB of source data (needs Node)
uv run --locked python -m unittest discover -s tests   # Python tests and browser-module checks via Node
```

Fetching the night noise maps (`fetch sica_ruido --country es`, about 15 GB downloaded, 2.8 GB kept) needs `bsdtar`
(libarchive; macOS has it, on Linux it is the libarchive-tools package) for the eleven RAR and 7z archives; processing
them is standard library only.

Rebuilding Spain needs [Node](https://nodejs.org/) as well: `partida_mejor.json` is made by running the game's own
search module (`web/js/ext/game/mejor.js`) in node, so its rules are not written twice.

The Ouigo and Renfe Feve timetables come from the Ministry of Transport's NAP, which wants a free account's key:
set `NAP_API_KEY` before `fetch horarios_tren --country es`. Without it Ouigo comes from a public copy and Renfe
Feve's own file is left out: the Feve trains in Renfe's AV/LD file still count, but metre-gauge track with no train in
that file is not drawn. The key is read at fetch time only and never written to the repo.

`pipeline/countries/` holds what makes a map one country or the other (projection, hex size, administrative levels,
currency); Spain's sources are in `pipeline/sources/es/` and its builders in `pipeline/build/spain*.py`. How the
original pipeline works is in [Karpathy's README](docs/USACIV.md); the data contracts are in
[docs/DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md).

## Contribute

If you spot a map or data error, open a GitHub issue with the link from **Share → Copy link** and the source you used
to check it. For proposed datasets, include the publisher, licence and geographic coverage. See [ROADMAP.md](ROADMAP.md)
for the layers still missing.

## Sources and credits

Every Spanish source, with its licence, is listed in [docs/SPAIN.md](docs/SPAIN.md): INE (CC BY 4.0), the IGN's SIANE
and Atlas Nacional de España (CC BY 4.0), CORINE Land Cover via the IGN/IDEE (Copernicus), the Ministerio de Vivienda's
urban-area atlas, the OAPN's National Park boundaries, NOAA ETOPO1 and Natural Earth (public domain); the Camino's
stages are a derived work of «Rutas de Caminos de Santiago 2020-2026», CC BY 4.0, FEAACS. The design
decisions and their reasons are in [DECISIONS.md](DECISIONS.md), the changes in [CHANGELOG.md](CHANGELOG.md), and the
bugs found in the original in [UPSTREAM.md](UPSTREAM.md).

The code is MIT-licensed, like usaciv: see [LICENSE](LICENSE) and [NOTICE](NOTICE). The original source is kept on the
`upstream` branch (tag `upstream-2026-11-26`). Built by [DjinnFoundry](https://djinnfoundry.com/).

## En castellano

spainciv dibuja la España real como el mapa de un juego de estrategia por turnos, con datos públicos: relieve,
cubierta del suelo, provincias y municipios del IGN, las 86 grandes áreas urbanas como ciudades, empleo por sector del
Censo del INE, PIB provincial, renta, carreteras, ferrocarril y los 16 Parques Nacionales. Es un port del
[usaciv](https://karpathy.ai/usaciv/) de Andrej Karpathy, con la misma licencia MIT. El mapa está en
[spainciv.djinnfoundry.com](https://spainciv.djinnfoundry.com/); las fuentes y sus licencias, en
[docs/SPAIN.md](docs/SPAIN.md), y lo que falta, en [ROADMAP.md](ROADMAP.md). El mapa está en castellano e inglés:
abre en el idioma del navegador y se cambia con un botón de la barra superior. El
mismo mapa se juega en Unciv, la versión libre de Civilization V:
[spainciv.djinnfoundry.com/jugar.html](https://spainciv.djinnfoundry.com/jugar.html), con siete monumentos de España
que se pueden construir como maravillas
([jugar.html#wonders](https://spainciv.djinnfoundry.com/jugar.html#wonders)). Cada día hay un juego en el
propio mapa, «Adivina el hexágono», con un álbum de provincias que se llena con cada acierto, dos modos más difíciles
que se desbloquean ganando («Sin relieve» y «Una pista»), un nivel 2 para quien lleva tres aciertos seguidos (un
intento menos, una segunda pista sin relieve, río ni lengua y la distancia de cada intento en tramos, no en km exactos), el resultado para compartir en texto o en imagen, retos con
el hexágono de un día anterior que no cuentan para nada ([#juego=d1](https://spainciv.djinnfoundry.com/#juego=d1)) y
un diario de a bordo que apunta, solo en tu navegador, lo que jugaste cada día y lo resume en «Tu España»:
[spainciv.djinnfoundry.com/#juego](https://spainciv.djinnfoundry.com/#juego). En el mismo panel, la pestaña
«Camino» recorre el Camino Francés: cada acierto anda una de sus 33 etapas, las de la FEAACS, y sella la credencial
en el pueblo de llegada, con el 25 de julio del Año Santo de 2027 como meta (o el de 2032 si se sale después del 23 de
junio de 2027)
([#juego=camino](https://spainciv.djinnfoundry.com/#juego=camino)). «Una vida» sortea una vida en la provincia y el
año de nacimiento que elijas, con las tasas por edad del INE: nombre, boda, hijos y muerte, cada paso con una cifra del
INE de ese año o la de su quinta calculada con las tasas del INE ([#juego=vida](https://spainciv.djinnfoundry.com/#juego=vida)).
([#juego=camino](https://spainciv.djinnfoundry.com/#juego=camino)).
Un agente de IA puede usar el mapa por MCP (consultar y cruzar sus datos, jugar sus juegos y jugar Unciv):
[agentes.html](https://spainciv.djinnfoundry.com/agentes.html).
En el menú Mapa, «Por descubrir» cubre de niebla la España que aún no has explorado. Las lentes Hospital y
Urgencias dan los minutos en coche desde cada municipio hasta el hospital público y las urgencias más cercanas.
