"""The advisors' lines (DECISIONS E346, E353): two per character (three in Explorer), first person, in the character's
voice, each carrying one figure of a measure of consejeros_es.MEASURES. The English is a voice of its own, not a
word-for-word copy. Rules (consejeros_es.template_problems, tests/test_consejeros.py): the same {slots} in both
languages, no quotation marks, no five words running from the character's real quote, no word that judges a place, no
politics, and the direction rule (a measure where higher is worse is said only from its lowest place or for Spain as a
whole). A line says a figure its panel's tiles do not already show (E356), and no two lines of a ministry say the same
figure.

Slots: {lugar} the place (a province, an urban area, a site, «un hexágono de la provincia de …», or two that tie),
{valor} the figure, {fuente} the publisher, {año} the data year, {puesto} with {total} a rank, {desde} the first year
of a change, {otro_lugar} and {otro_valor} the other end or Spain's figure.
"""

from .consejeros_es import T

TEMPLATES = {
    # --- Economía -------------------------------------------------------------------------------------------------
    "sancho-panza": [
        T("En {lugar}, el {valor} de los ocupados trabaja en el campo, según {fuente} ({año}); en toda España, el "
          "{otro_valor}. Quien siembra, recoge, y yo lo apunto.",
          "In {lugar}, {valor} of workers are in farming, says {fuente} ({año}); across Spain, {otro_valor}. "
          "Whoever sows, reaps, and I write it down.", "prov.jobs.agriculture", vs="national"),
        T("Al buen pagador no le duelen prendas: {lugar} produce {valor} por habitante, la primera de las "
          "provincias, según {fuente} ({año}).",
          "A good payer never minds a pledge: {lugar} produces {valor} per inhabitant, first among the provinces, "
          "says {fuente} ({año}).", "prov.gdp_pc"),
    ],
    "lazarillo-de-tormes": [
        T("Yo, que acabé con un oficio del rey, cuento que en {lugar} trabaja en la Administración pública el {valor} de "
          "los ocupados, según {fuente} ({año}).",
          "I ended up with a post from the king, so I count it: in {lugar}, {valor} of workers are in public "
          "administration, says {fuente} ({año}).", "prov.jobs.public_admin"),
        T("De amo en amo llegué a pregonero. En el área urbana de {lugar}, el {valor} de los ocupados trabaja para lo "
          "público, la primera de {total}, según {fuente}.",
          "From master to master I came to be a crier. In the {lugar} urban area, {valor} of workers serve the "
          "public, first of {total}, says {fuente}.", "city.jobs.public_admin"),
    ],
    "fortunata": [
        T("Yo vendía huevos en la Cava de San Miguel. En {lugar}, el {valor} de los ocupados está en el comercio, la "
          "primera de las provincias, según {fuente}.",
          "I sold eggs on the Cava de San Miguel. In {lugar}, {valor} of workers are in trade, first among the "
          "provinces, says {fuente}.", "prov.jobs.retail"),
        T("En el área urbana de {lugar} vive del comercio el {valor} de los ocupados; en España, el {otro_valor}. Mírelo "
          "usted, que lo dice {fuente}.",
          "In the {lugar} urban area {valor} of workers live by trade; in Spain, {otro_valor}. Look for yourself, "
          "{fuente} says so.", "city.jobs.retail", vs="national"),
    ],
    "martin-de-azpilcueta": [
        T("La moneda no corre igual en todas partes: en {lugar}, cada hogar tiene de media {valor} netos al año; en "
          "España, {otro_valor}, según {fuente} ({año}).",
          "Coin does not run the same everywhere: in {lugar}, each household has {valor} net a year on average; in "
          "Spain, {otro_valor}, says {fuente} ({año}).", "prov.income", vs="national"),
        T("Escribí de cambios y cambistas. En {lugar} trabaja en finanzas y seguros el {valor} de los ocupados; en "
          "España, el {otro_valor}, según {fuente} ({año}).",
          "I wrote about exchanges and money changers. In {lugar}, {valor} of workers are in finance and insurance; "
          "in Spain, {otro_valor}, says {fuente} ({año}).", "prov.jobs.finance", vs="national"),
    ],
    # --- Energía y recursos ---------------------------------------------------------------------------------------
    "don-quijote": [
        T("Gigantes llamo yo a lo que en {lugar} suma {valor} MW de agrupaciones eólicas del mapa, la primera de las "
          "provincias, según {fuente}.",
          "Giants, I call what adds up to {valor} MW of the map's wind farm clusters in {lugar}, first among the "
          "provinces according to {fuente}.", "prov.energy.wind"),
        T("He contado {valor} agrupaciones eólicas en el mapa de España, según {fuente}, y de lejos todas me parecen "
          "gigantes.",
          "I have counted {valor} wind farm clusters on the map of Spain, according to {fuente}, and from afar every "
          "one looks like a giant to me.", "nat.plants.wind", "national"),
    ],
    "narcis-monturiol": [
        T("Mi Ictíneo bajaba al agua; la de {lugar} mueve {valor} MW de centrales hidroeléctricas del mapa, la "
          "primera de las provincias, según {fuente}.",
          "My Ictíneo went down into the water; in {lugar} the water drives {valor} MW of the map's hydro plants, "
          "first among the provinces, says {fuente}.", "prov.energy.hydro"),
        T("La provincia con más potencia nuclear del mapa es {lugar}, con {valor} MW, según {fuente}: más vapor del "
          "que soñé para mi submarino.",
          "The province with the most nuclear capacity on the map is {lugar}, with {valor} MW, according to "
          "{fuente}: more steam than I ever dreamt of for my submarine.", "prov.energy.nuclear"),
    ],
    "jose-de-espronceda": [
        T("Al sol le escribí un himno, y hoy {lugar} le saca {valor} MW en plantas solares del mapa, la primera de "
          "las provincias, según {fuente}.",
          "I wrote the sun a hymn, and today {lugar} draws {valor} MW from it in the map's solar plants, first among "
          "the provinces, says {fuente}.", "prov.energy.solar"),
        T("Donde más luce el sol es {lugar}: {valor} kWh por metro cuadrado al año, según {fuente}.",
          "Where the sun shines most is {lugar}: {valor} kWh per square metre a year, says {fuente}.",
          "hex.solar_ghi"),
    ],
    "fausto-elhuyar": [
        T("Del wolframio, el metal que aislé en Bergara, {fuente} cuenta minas en activo en {año}: {valor}.",
          "Of tungsten, the metal I isolated at Bergara, {fuente} counts working mines in {año}: {valor}.",
          "nat.mines.tungsten", "national"),
        T("Dirigí las minas de Nueva España. Aquí, donde más pesan las minas en el empleo es {lugar}: el {valor} de los "
          "ocupados, según {fuente} ({año}).",
          "I ran the mines of New Spain. Here, mining weighs most in employment in {lugar}: {valor} of workers, says "
          "{fuente} ({año}).", "prov.jobs.mining"),
    ],
    # --- Hacienda -------------------------------------------------------------------------------------------------
    "juan-de-mariana": [
        T("Sostuve que todo tributo pide el consentimiento del pueblo. En {lugar}, la cuota del IRPF se lleva el "
          "{valor} de la renta declarada, la más alta de las provincias, según {fuente} ({año}).",
          "I held that every tax needs the people's consent. In {lugar}, income tax takes {valor} of declared income, "
          "the highest among the provinces, says {fuente} ({año}).", "prov.irpf_share"),
        T("Los ayuntamientos ingresan {valor} por habitante en impuestos, tasas y precios públicos, según {fuente} "
          "({año}). Lo digo a la vista de todos.",
          "Town halls raise {valor} per inhabitant in taxes, fees and charges, according to {fuente} ({año}). I "
          "say it where everyone can see.", "nat.lens.municipal_taxes", "national"),
    ],
    "francisco-de-quevedo": [
        T("Poderoso caballero es don Dinero, y en {lugar} cada declaración del IRPF paga de media {valor}, la primera "
          "de las provincias, según {fuente} ({año}).",
          "A mighty knight is Sir Money, and in {lugar} each income tax return pays {valor} on average, first among "
          "the provinces, says {fuente} ({año}).", "prov.irpf"),
        T("Don Dinero también para en los ayuntamientos: los de {lugar} ingresan {valor} por habitante en impuestos "
          "y tasas, según {fuente} ({año}).",
          "Sir Money stops at the town halls too: those of {lugar} raise {valor} per inhabitant in taxes and fees, "
          "says {fuente} ({año}).", "prov.taxes"),
    ],
    "mariano-jose-de-larra": [
        T("Donde menos ayuntamientos dejan para mañana su periodo medio de pago es {lugar}: el {valor} no lo envió a "
          "{fuente} ({año}).",
          "Where the fewest town halls put off sending their average payment period is {lugar}: {valor} did not send "
          "it to {fuente} ({año}).", "prov.pmp_missing", "min"),
        T("En {lugar} rindió a {fuente} sus cuentas de {año} el {valor} de los ayuntamientos, más que en ninguna otra "
          "provincia. Allí mañana ya fue ayer.",
          "In {lugar}, {valor} of town halls filed their {año} accounts with {fuente}, more than in any other "
          "province. There, tomorrow was yesterday.", "prov.budgets_reporting"),
    ],
    "francisco-torquemada": [
        T("Yo llevo la cuenta de quién paga: donde menos ayuntamientos se retrasan con sus proveedores es {lugar}, el "
          "{valor}, según {fuente} ({año}). Así da gusto prestar.",
          "I keep count of who pays: the fewest town halls late with their suppliers are in {lugar}, {valor}, says "
          "{fuente} ({año}). That is how lending should be.", "prov.pmp_over", "min"),
        T("En {lugar} los ayuntamientos gastan {valor} por habitante, la cifra más alta de las provincias, según "
          "{fuente} ({año}). Apuntado queda.",
          "In {lugar} the town halls spend {valor} per inhabitant, the highest figure among the provinces, says "
          "{fuente} ({año}). Duly noted.", "prov.spending"),
    ],
    "isabel-la-catolica": [
        T("Mandé que la hacienda tuviera oficiales de la tierra. En {lugar}, los ayuntamientos dedican el {valor} de su "
          "gasto a protección y promoción social, la que más de las provincias, según {fuente} ({año}).",
          "I ordered that the treasury be served by its own people. In {lugar}, town halls give {valor} of their "
          "spending to social protection and promotion, the most among the provinces, says {fuente} ({año}).",
          "prov.budget_area.2"),
        T("A los servicios públicos básicos dedican los ayuntamientos de {lugar} el {valor} de su gasto, la que más de "
          "las provincias, según {fuente} ({año}).",
          "The town halls of {lugar} give {valor} of their spending to basic public services, the most among the "
          "provinces, says {fuente} ({año}).", "prov.budget_area.1"),
    ],
    # --- Conocimiento ---------------------------------------------------------------------------------------------
    "alfonso-x": [
        T("Sepades que el {valor} de los de quince años o más tienen estudios superiores en España, segund {fuente} "
          "({año}).",
          "Know ye that {valor} of those aged fifteen or over in Spain have higher education, according to {fuente} "
          "({año}).", "nat.lens.bachelors", "national"),
        T("Sepades que el estudio general con más escolares es la {lugar}, con {valor} estudiantes, segund {fuente}.",
          "Know ye that the studium generale with the most scholars is {lugar}, with {valor} students, according to "
          "{fuente}.", "site.university"),
    ],
    "ramon-y-cajal": [
        T("Un investigador se hace trabajando. En {lugar}, el {valor} de los ocupados está en actividades "
          "profesionales, científicas y técnicas, la primera de las provincias, según {fuente} ({año}).",
          "A researcher is made by work. In {lugar}, {valor} of workers are in professional, scientific and technical "
          "work, first among the provinces, says {fuente} ({año}).", "prov.jobs.professional"),
        T("Fui médico antes que histólogo: en {lugar}, la sanidad y los servicios sociales dan trabajo al {valor} de "
          "los ocupados, la primera de las provincias, según {fuente} ({año}).",
          "I was a doctor before I was a histologist: in {lugar}, health and social work employ {valor} of workers, "
          "first among the provinces, says {fuente} ({año}).", "prov.jobs.health"),
    ],
    "pardo-bazan": [
        T("En {lugar} trabaja en la enseñanza el {valor} de los ocupados, la primera de las provincias, según "
          "{fuente} ({año}).",
          "In {lugar}, {valor} of workers are in education, first among the provinces, says {fuente} ({año}).",
          "prov.jobs.education"),
        T("En el área urbana de {lugar}, la enseñanza da trabajo al {valor} de los ocupados; en España, al "
          "{otro_valor}, según {fuente}.",
          "In the {lugar} urban area, education employs {valor} of workers; in Spain, {otro_valor}, says {fuente}.",
          "city.jobs.education", vs="national"),
    ],
    "torres-quevedo": [
        T("Mi telekino mandaba órdenes por ondas. Hoy el {valor} de los hogares de España tiene cobertura de 100 Mbps o "
          "más, según {fuente} ({año}).",
          "My telekino sent orders over the air. Today {valor} of Spain's households are covered at 100 Mbps or more, "
          "according to {fuente} ({año}).", "nat.lens.broadband", "national"),
        T("En {lugar}, el {valor} de los ocupados trabaja en información y comunicaciones, la primera de las "
          "provincias, según {fuente} ({año}).",
          "In {lugar}, {valor} of workers are in information and communications, first among the provinces, says "
          "{fuente} ({año}).", "prov.jobs.information"),
    ],
    "licenciado-vidriera": [
        T("Hijo de labrador, llegué a licenciado. La {puesto} universidad presencial por estudiantes es la {lugar}, con "
          "{valor}, según {fuente}.",
          "A farmhand's son, I became a graduate. The {puesto} campus university by students is {lugar}, with "
          "{valor}, says {fuente}.", "site.university", "rank", 3),
        T("Los que estudiamos leyes acabamos en despachos: en el área urbana de {lugar}, el {valor} de los ocupados está "
          "en actividades profesionales, científicas y técnicas, según {fuente}.",
          "Those of us who read law end up in offices: in the {lugar} urban area, {valor} of workers are in "
          "professional, scientific and technical work, says {fuente}.", "city.jobs.professional"),
    ],
    # --- Territorio -----------------------------------------------------------------------------------------------
    "antonio-machado": [
        T("En {lugar}, el {valor} del suelo es de cultivo, según {fuente} ({año}): tierra de pan llevar, la que más de "
          "las provincias.",
          "In {lugar}, {valor} of the land is cropland, says {fuente} ({año}): wheat country, the most among the "
          "provinces.", "prov.land.crop"),
        T("En {lugar}, el matorral cubre el {valor} del suelo, la que más de las provincias, según {fuente} "
          "({año}).",
          "In {lugar}, scrub covers {valor} of the land, the most among the provinces, says {fuente} ({año}).",
          "prov.land.shrub"),
    ],
    "joaquin-costa": [
        T("De la superficie agraria al aire libre, el {valor} es regable, según {fuente} ({año}). Por ahí empecé yo.",
          "Of the open-air farmland, {valor} can be irrigated, says {fuente} ({año}). That is where I started.",
          "nat.lens.irrigable", "national"),
        T("En el área urbana de {lugar}, el {valor} de los ocupados vive del campo, la que más de {total}, según "
          "{fuente}.",
          "In the {lugar} urban area, {valor} of workers live off the land, the most of {total}, says {fuente}.",
          "city.jobs.agriculture"),
    ],
    "pepita-jimenez": [
        T("Yo llevo huertas y olivares. En {lugar}, {puesto} provincia por suelo de cultivo, son el {valor}, según "
          "{fuente} ({año}).",
          "I run market gardens and olive groves. In {lugar}, the {puesto} province for cropland, it is {valor}, "
          "says {fuente} ({año}).", "prov.land.crop", "rank", 2),
        T("{lugar} es la {puesto} provincia por empleo agrario: el {valor} de sus ocupados, según {fuente} ({año}).",
          "{lugar} is the {puesto} province for farm jobs: {valor} of its workers, says {fuente} ({año}).",
          "prov.jobs.agriculture", "rank", 2),
    ],
    "jovellanos": [
        T("En {lugar}, los planes clasifican como urbano el {valor} del suelo, la que más de las provincias, según "
          "{fuente}.",
          "In {lugar}, the plans classify {valor} of the land as urban, the most among the provinces, says "
          "{fuente}.", "prov.suelo_urbano"),
        T("Escribí sobre la ley agraria; hoy, donde los planes dejan más suelo urbanizable es {lugar}: el {valor}, "
          "según {fuente}.",
          "I wrote on the agrarian law; today, the plans leave the most land open to development in {lugar}: "
          "{valor}, says {fuente}.", "prov.suelo_urbanizable"),
    ],
    # --- Ejército -------------------------------------------------------------------------------------------------
    "el-cid": [
        T("Sé de plazas y de huestes: {lugar} tiene {valor} zonas militares, la primera de las provincias, según "
          "{fuente}.",
          "I know strongholds and hosts: {lugar} has {valor} military areas, first among the provinces, according "
          "to {fuente}.", "prov.mil.installations"),
        T("En {lugar} el terreno militar suma {valor} kilómetros cuadrados, el que más de las provincias, según "
          "{fuente}.",
          "In {lugar} military land adds up to {valor} square kilometres, the most among the provinces, says "
          "{fuente}.", "prov.mil.area"),
    ],
    "cervantes-soldado": [
        T("El campo de maniobras más grande es el {lugar}, con {valor} kilómetros cuadrados, según {fuente}.",
          "The largest training range is {lugar}, with {valor} square kilometres, according to {fuente}.",
          "site.range"),
        T("{lugar} es la {puesto} provincia por zonas militares, con {valor}, según {fuente}.",
          "{lugar} is the {puesto} province for military areas, with {valor}, says {fuente}.",
          "prov.mil.installations", "rank", 2),
    ],
    "maria-pita": [
        T("Yo defendí una muralla. En {lugar}, {puesto} provincia por terreno militar, son {valor} kilómetros "
          "cuadrados, según {fuente}.",
          "I defended a city wall. In {lugar}, the {puesto} province for military land, it is {valor} square "
          "kilometres, says {fuente}.", "prov.mil.area", "rank", 2),
        T("La Armada tiene {valor} zonas en el mapa, según {fuente}; desde la muralla de A Coruña las habría contado "
          "una a una.",
          "The Navy has {valor} areas on the map, according to {fuente}; from the walls of A Coruña I would have "
          "counted them one by one.", "nat.mil.navy", "national"),
    ],
    "agustina-de-aragon": [
        T("Yo serví una batería. El Ejército de Tierra tiene {valor} zonas en el mapa, según {fuente}.",
          "I served a battery. The Army has {valor} areas on the map, according to {fuente}.", "nat.mil.army",
          "national"),
        T("El {puesto} campo de maniobras por superficie es el {lugar}, con {valor} kilómetros cuadrados, según "
          "{fuente}.",
          "The {puesto} training range by area is {lugar}, with {valor} square kilometres, says {fuente}.",
          "site.range", "rank", 2),
    ],
    "gran-capitan": [
        T("Ordené mis tropas por cuerpos: el Ejército del Aire y del Espacio tiene {valor} zonas en el mapa, según "
          "{fuente}.",
          "I arranged my troops by corps: the Air and Space Force has {valor} areas on the map, according to "
          "{fuente}.", "nat.mil.air_force", "national"),
        T("El {puesto} campo de maniobras por superficie es el {lugar}, con {valor} kilómetros cuadrados, según "
          "{fuente}.",
          "The {puesto} training range by area is {lugar}, with {valor} square kilometres, says {fuente}.",
          "site.range", "rank", 3),
    ],
    # --- Cultura --------------------------------------------------------------------------------------------------
    "goya": [
        T("En {lugar}, el {valor} de los ocupados vive de las artes, el ocio y el espectáculo, la primera de las "
          "provincias, según {fuente} ({año}).",
          "In {lugar}, {valor} of workers make a living from the arts, leisure and entertainment, first among the "
          "provinces, says {fuente} ({año}).", "prov.jobs.arts"),
        T("{lugar} es la {puesto} provincia por empleo en las artes, el ocio y el espectáculo: el {valor} de los "
          "ocupados, según {fuente} ({año}).",
          "{lugar} is the {puesto} province for jobs in the arts, leisure and entertainment: {valor} of workers, "
          "says {fuente} ({año}).",
          "prov.jobs.arts", "rank", 2),
    ],
    "don-juan-tenorio": [
        T("De todos los Parques Nacionales, ninguno tuvo tanta gente como el {lugar}: {valor} visitantes en {año}, "
          "según {fuente}. Ni la hostería del Laurel en Carnaval.",
          "Of all the National Parks, none drew a crowd like {lugar}: {valor} visitors in {año}, says {fuente}. Not "
          "even the Laurel inn at Carnival.", "site.park"),
        T("El {puesto} Parque Nacional por visitantes es el {lugar}, con {valor} en {año}, según {fuente}. Yo habría "
          "apostado por él a una carta.",
          "The {puesto} National Park by visitors is {lugar}, with {valor} in {año}, says {fuente}. I would have "
          "bet on it with a single card.", "site.park", "rank", 3),
    ],
    "max-estrella": [
        T("No los veo, pero los cuento: el {lugar} recibió {valor} visitantes en {año}, el {puesto} de los Parques "
          "Nacionales, según {fuente}.",
          "I cannot see them, but I count them: {lugar} had {valor} visitors in {año}, the {puesto} of the National "
          "Parks, says {fuente}.", "site.park", "rank", 2),
        T("En España hay {valor} viviendas turísticas por cada mil habitantes, según {fuente} ({año}). Yo viví "
          "siempre de pensión.",
          "Spain has {valor} tourist dwellings for every thousand inhabitants, says {fuente} ({año}). I always "
          "lived in boarding houses.", "nat.lens.tourist_homes", "national"),
    ],
    "santa-teresa": [
        T("Fundé conventos, no catedrales. La provincia con más catedrales y concatedrales fuera de los sitios del "
          "Patrimonio Mundial es {lugar}, con {valor}, según {fuente}.",
          "I founded convents, not cathedrals. The province with the most cathedrals and co-cathedrals outside the "
          "World Heritage sites is {lugar}, with {valor}, according to {fuente}.", "prov.cathedrals"),
        T("Mis conventos buscaban el recogimiento: el Parque Nacional con menos visitantes es el {lugar}, con {valor} "
          "en {año}, según {fuente}.",
          "My convents sought seclusion: the National Park with the fewest visitors is {lugar}, with {valor} in "
          "{año}, says {fuente}.", "site.park", "min"),
    ],
    "becquer": [
        T("Viví de la pluma, y no siempre bien: en España, las artes, el ocio y el espectáculo dan trabajo al {valor} "
          "de los ocupados, según {fuente} ({año}).",
          "I lived by my pen, and not always well: across Spain, the arts, leisure and entertainment employ {valor} "
          "of workers, says {fuente} ({año}).", "nat.jobs.arts", "national"),
        T("{lugar} es la {puesto} provincia por empleo en las artes, el ocio y el espectáculo, con el {valor} de los "
          "ocupados, según {fuente} ({año}). Allí habría encontrado lectores.",
          "{lugar} is the {puesto} province for jobs in the arts, leisure and entertainment, with {valor} of workers, "
          "says {fuente} ({año}). I would have found readers there.", "prov.jobs.arts", "rank", 3),
    ],
    # --- Población ------------------------------------------------------------------------------------------------
    "rosalia-de-castro": [
        T("Ai, que se van: entre {desde} y {año}, la población de {lugar} cambió {valor}, la cifra más baja de "
          "las provincias, según {fuente}.",
          "Ai, how they leave: between {desde} and {año}, the population of {lugar} changed by {valor}, the lowest "
          "figure among the provinces, says {fuente}.", "prov.growth", "min"),
        T("Meu ben: el área urbana de {lugar} cambió {valor} entre {desde} y {año}, la cifra más baja de {total}, "
          "según {fuente}.",
          "Meu ben: the {lugar} urban area changed by {valor} between {desde} and {año}, the lowest figure of "
          "{total}, says {fuente}.", "city.growth", "min"),
    ],
    "unamuno": [
        T("Los millones sin historia viven en algún sitio, y donde más es en {lugar}: {valor} personas, según {fuente} "
          "({año}).",
          "The millions without history live somewhere, and most of them in {lugar}: {valor} people, says {fuente} "
          "({año}).", "prov.population"),
        T("El área urbana de {lugar} es la {puesto} por población, con {valor} residentes, según {fuente} ({año}).",
          "The {lugar} urban area is the {puesto} by population, with {valor} residents, says {fuente} ({año}).",
          "city.population", "rank", 2),
    ],
    "mesonero-romanos": [
        T("A la corte venían de todas las provincias, y hoy el área urbana de {lugar} tiene {valor} vecinos, según "
          "{fuente} ({año}).",
          "They came to court from every province, and today the {lugar} urban area has {valor} residents, says "
          "{fuente} ({año}).", "city.population"),
        T("El {valor} de los ocupados trabaja en otro municipio que el suyo, según {fuente} ({año}): la posada se llena "
          "cada mañana.",
          "{valor} of workers have their job in a town other than their own, says {fuente} ({año}): the inn fills "
          "up every morning.", "nat.lens.commuters", "national"),
    ],
    "perez-galdos": [
        T("Novelaría el área urbana de {lugar}: cambió {valor} entre {desde} y {año}, la que más de {total}, según "
          "{fuente}.",
          "I would write a novel about the {lugar} urban area: it changed by {valor} between {desde} and {año}, the "
          "most of {total}, says {fuente}.", "city.growth"),
        T("La {puesto} área urbana por crecimiento es {lugar}: {valor} entre {desde} y {año}, según {fuente}. Materia "
          "hay para otro episodio.",
          "The {puesto} urban area for growth is {lugar}: {valor} between {desde} and {año}, says {fuente}. There is "
          "matter for another episode.", "city.growth", "rank", 2),
    ],
    # --- Prosperidad y vivienda -----------------------------------------------------------------------------------
    "arturo-soria": [
        T("Quise una casa para cada familia: el {valor} de las viviendas principales están en propiedad, según "
          "{fuente}.",
          "I wanted a house for every family: {valor} of main dwellings are owner-occupied, says {fuente}.",
          "nat.lens.homeownership", "national"),
        T("El alquiler mediano más alto de las áreas urbanas es el de {lugar}: {valor} al mes, según {fuente} "
          "({año}).",
          "The highest median rent of the urban areas is that of {lugar}: {valor} a month, says {fuente} ({año}).",
          "city.rent"),
    ],
    "concepcion-arenal": [
        T("Donde el alquiler pesa menos frente a la renta es en {lugar}: el {valor}, según {fuente} ({año}). Lo pesé "
          "siempre contra el jornal.",
          "Where rent weighs least against income is {lugar}: {valor}, says {fuente} ({año}). I always weighed it "
          "against the day's wage.", "prov.rent_burden", "min"),
        T("El paro más bajo está en {lugar}, con el {valor}, según {fuente} ({año}).",
          "The lowest unemployment is in {lugar}, {valor}, says {fuente} ({año}).", "prov.unemployment", "min"),
    ],
    "bernarda-alba": [
        T("En mi casa no entra nadie, pero en {lugar} el alquiler mediano es de {valor} al mes, el más bajo de las "
          "provincias, según {fuente} ({año}).",
          "Nobody comes into my house, but in {lugar} the median rent is {valor} a month, the lowest among the "
          "provinces, says {fuente} ({año}).", "prov.rent", "min"),
        T("La provincia con el alquiler mediano más alto es {lugar}: {valor} al mes, según {fuente} ({año}). "
          "Silencio.",
          "The province with the highest median rent is {lugar}: {valor} a month, says {fuente} ({año}). Silence.",
          "prov.rent"),
    ],
    "pablos-buscon": [
        T("Yo pasé hambre en casa del dómine Cabra; hoy la renta neta por persona en España es de {valor} al año, "
          "según {fuente} ({año}).",
          "I went hungry at the dominie Cabra's; today net income per person in Spain is {valor} a year, says "
          "{fuente} ({año}).", "nat.lens.income", "national"),
        T("La {puesto} provincia por renta del hogar es {lugar}, con {valor} netos al año, según {fuente} ({año}). "
          "Allí no habría pasado hambre.",
          "The {puesto} province for household income is {lugar}, with {valor} net a year, says {fuente} ({año}). I "
          "would not have gone hungry there.", "prov.income", "rank", 2),
    ],
    "cerda": [
        T("Conté alquileres antes de trazar una calle: la {puesto} área urbana por alquiler mediano es {lugar}, con "
          "{valor} al mes, según {fuente} ({año}).",
          "I counted rents before drawing a street: the {puesto} urban area by median rent is {lugar}, at {valor} a "
          "month, says {fuente} ({año}).", "city.rent", "rank", 2),
        T("Lo urbanizado cubre el {valor} del suelo de España, según {fuente} ({año}). Queda sitio para ensanches.",
          "Built-up land covers {valor} of the land of Spain, says {fuente} ({año}). There is room for extensions.",
          "nat.lens.developed", "national"),
    ],
    # --- Comercio -------------------------------------------------------------------------------------------------
    "ramon-muntaner": [
        T("Todas las Autoridades Portuarias juntas movieron {valor} millones de toneladas de mercancías en {año}, según "
          "{fuente}. Bona mar.",
          "All the Port Authorities together handled {valor} million tonnes of goods in {año}, says {fuente}. Fair seas.",
          "nat.ports", "national"),
        T("Senyors, la {puesto} Autoridad Portuaria por mercancías es la de {lugar}, con {valor} millones de toneladas "
          "en {año}, segons {fuente}.",
          "My lords, the {puesto} port authority for goods is {lugar}, with {valor} million tonnes in {año}, "
          "according to {fuente}.", "site.port", "rank", 2),
    ],
    "marques-de-salamanca": [
        T("El mayor flujo de mercancías por carretera es el que une {lugar}: {valor} millones de toneladas en {año}, "
          "según {fuente}. Yo las habría llevado en tren.",
          "The largest flow of goods by road is the one between {lugar}: {valor} million tonnes in {año}, says "
          "{fuente}. I would have carried them by rail.", "route.trade"),
        T("El {puesto} flujo por carretera es el que une {lugar}, con {valor} millones de toneladas en {año}, según "
          "{fuente}.",
          "The {puesto} road flow is the one between {lugar}, with {valor} million tonnes in {año}, says {fuente}.",
          "route.trade", "rank", 2),
    ],
    "elcano": [
        T("Di la vuelta al mundo en una nao; los aeropuertos de {fuente} sumaron {valor} pasajeros en {año}.",
          "I sailed round the world in one ship; the airports of {fuente} added up to {valor} passengers in {año}.",
          "nat.airports", "national"),
        T("La {puesto} Autoridad Portuaria por mercancías es la de {lugar}, con {valor} millones de toneladas en "
          "{año}, según {fuente}. Clavo no dicen si lleva.",
          "The {puesto} port authority for goods is {lugar}, with {valor} million tonnes in {año}, says {fuente}. "
          "Whether there are cloves in it, they do not say.", "site.port", "rank", 3),
    ],
    "rinconete": [
        T("Yo cargaba a la espalda; el {puesto} flujo por carretera es el que une {lugar}, con {valor} millones de "
          "toneladas en {año}, según {fuente}.",
          "I carried loads on my back; the {puesto} road flow is the one between {lugar}, with {valor} million tonnes "
          "in {año}, says {fuente}.", "route.trade", "rank", 3),
        T("La Autoridad Portuaria que menos mercancías mueve es la de {lugar}, {valor} millones de toneladas en {año}, "
          "según {fuente}. Ni así me cabrían en la esportilla.",
          "The port authority that handles the fewest goods is {lugar}, {valor} million tonnes in {año}, says "
          "{fuente}. Even so, they would not fit in my basket.", "site.port", "min"),
    ],
    # --- Explorador -----------------------------------------------------------------------------------------------
    "jorge-juan": [
        T("Medí un grado de meridiano; ahora mido otra cosa: el área urbana de {lugar} tiene {valor} residentes y la "
          "de {otro_lugar}, {otro_valor}, según {fuente} ({año}).",
          "I measured a degree of meridian; now I measure something else: the {lugar} urban area has {valor} "
          "residents and that of {otro_lugar}, {otro_valor}, says {fuente} ({año}).", "city.population", vs="min"),
        T("Entre provincias, de {lugar}, con {valor} residentes, a {otro_lugar}, con {otro_valor}, según {fuente} "
          "({año}).",
          "Between provinces, from {lugar}, with {valor} residents, to {otro_lugar}, with {otro_valor}, says {fuente} "
          "({año}).", "prov.population", vs="min"),
        T("Entre {desde} y {año}, {lugar} cambió {valor} y {otro_lugar}, {otro_valor}, según {fuente}: los dos "
          "extremos de las provincias.",
          "Between {desde} and {año}, {lugar} changed by {valor} and {otro_lugar} by {otro_valor}, says {fuente}: "
          "the two ends among provinces.", "prov.growth", vs="min"),
    ],
    "cabeza-de-vaca": [
        T("Me hice mercader entre pueblos para seguir camino; en {lugar}, el {valor} de los ocupados trabaja en "
          "transporte y almacenamiento, según {fuente} ({año}).",
          "I became a trader between peoples to keep moving; in {lugar}, {valor} of workers are in transport and "
          "storage, says {fuente} ({año}).", "prov.jobs.transportation"),
        T("Entre {desde} y {año}, el área urbana de {lugar} cambió {valor} y la de {otro_lugar}, {otro_valor}, según "
          "{fuente}.",
          "Between {desde} and {año}, the {lugar} urban area changed by {valor} and that of {otro_lugar} by "
          "{otro_valor}, says {fuente}.", "city.growth", vs="min"),
        T("Del alquiler mediano de {lugar}, {valor} al mes, al de {otro_lugar}, {otro_valor}, según {fuente} ({año}).",
          "From the median rent of {lugar}, {valor} a month, to that of {otro_lugar}, {otro_valor}, says {fuente} "
          "({año}).", "prov.rent", vs="min"),
    ],
    "rosaura": [
        T("Perdida en el monte, busqué dónde había gente: {lugar} tiene urbanizado el {valor} de su suelo, más que "
          "ningún otro hexágono, según {fuente} ({año}).",
          "Lost on the mountain, I looked for where people were: {lugar} has {valor} of its land built up, more than "
          "any other hex, says {fuente} ({año}).", "hex.developed"),
        T("El monte más cerrado está en {lugar}: el {valor} de bosque, según {fuente} ({año}).",
          "The thickest woodland is in {lugar}: {valor} forest, says {fuente} ({año}).", "hex.forest"),
        T("Los montes de Polonia no salen en el mapa, pero los de {lugar} sí: el {valor} de bosque, según {fuente} "
          "({año}).",
          "The mountains of Poland are not on the map, but those of {lugar} are: {valor} forest, says {fuente} "
          "({año}).", "prov.land.forest"),
    ],
    "egeria": [
        T("Pregunté qué era cada tierra: en {lugar}, lo urbanizado es el {valor} del suelo; en {otro_lugar}, el "
          "{otro_valor}, según {fuente} ({año}).",
          "I asked what each land was: in {lugar}, built-up land is {valor} of the ground; in {otro_lugar}, "
          "{otro_valor}, says {fuente} ({año}).", "prov.land.developed", vs="min"),
        T("¿Y la industria? En {lugar} da trabajo al {valor} de los ocupados; en España, al {otro_valor}, según {fuente} "
          "({año}).",
          "And industry? In {lugar} it employs {valor} of workers; in Spain, {otro_valor}, says {fuente} ({año}).",
          "prov.jobs.manufacturing", vs="national"),
        T("¿Y la información? En el área urbana de {lugar} ocupa al {valor}; en la de {otro_lugar}, al {otro_valor}, "
          "según {fuente}.",
          "And information? In the {lugar} urban area it employs {valor}; in that of {otro_lugar}, {otro_valor}, "
          "says {fuente}.", "city.jobs.information", vs="min"),
    ],
}
