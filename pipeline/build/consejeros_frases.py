"""The advisors' lines (DECISIONS E346, E353, E370): two per character (three in Explorer), first person, in the
character's voice, each saying one figure of a measure of consejeros_es.MEASURES, rounded as people say it
({valor}: «casi el 20 %», «más de 28.000 euros»), and no second figure: a comparison with Spain is said in words
({comparación}: «más del doble que en el conjunto de España») and the other end of a ranking is named without its figure
({otro_lugar}). The exact figures, the rank and the source go in the line's fact, under «Fuente y contexto». The English
is a voice of its own, not a word-for-word copy. Rules (consejeros_es.template_problems, tests/test_consejeros.py,
tests/test_web_copy.py): the same {slots} in both languages, no quotation marks, no five words running from the
character's real quote, no word that judges a place, no politics, and the direction rule (a measure where higher is
worse is said only from its lowest place or for Spain as a whole). A line says a figure its panel's tiles do not
already show (E356), and no two lines of a ministry say the same figure.

Slots: {lugar} the place (a province, an urban area, a site, «un hexágono de la provincia de …», or two that tie),
{valor} the figure, with its article in Spanish when it is a share («casi el 20 %») and with its noun when it is euros or
tonnes, {puesto} the rank in words («segunda»), {desde} the first year of a change, {otro_lugar} the other end,
{comparación} how the figure stands against Spain's. `feminine=True`: the noun after {valor} is feminine («unas 600.000
personas»).
"""

from .consejeros_es import T

TEMPLATES = {
    # --- Economía -------------------------------------------------------------------------------------------------
    "sancho-panza": [
        T("En {lugar}, {valor} de los ocupados trabaja en el campo, {comparación}. Quien siembra, recoge, y yo lo "
          "apunto.",
          "In {lugar}, {valor} of workers are in farming, {comparación}. Whoever sows, reaps, and I write it down.",
          "prov.jobs.agriculture", vs="national"),
        T("Al buen pagador no le duelen prendas: en {lugar} cada habitante produce {valor} al año, más que en ninguna "
          "otra provincia.",
          "A good payer never minds a pledge: in {lugar} each inhabitant produces {valor} a year, more than in any "
          "other province.", "prov.gdp_pc"),
    ],
    "lazarillo-de-tormes": [
        T("Yo acabé con un oficio del rey, y en {lugar} trabaja en la Administración pública {valor} de los ocupados, "
          "más que en ninguna otra provincia.",
          "I ended up with a post from the king, and in {lugar} {valor} of workers are in public administration, more "
          "than in any other province.", "prov.jobs.public_admin"),
        T("De amo en amo llegué a pregonero. En el área urbana de {lugar} trabaja para lo público {valor} de los "
          "ocupados, más que en ninguna otra área urbana grande.",
          "From master to master I came to be a crier. In the {lugar} urban area, {valor} of workers serve the "
          "public, more than in any other large urban area.", "city.jobs.public_admin"),
    ],
    "fortunata": [
        T("Yo vendía huevos en la Cava de San Miguel. En {lugar} vive del comercio {valor} de los ocupados, más que en "
          "ninguna otra provincia.",
          "I sold eggs on the Cava de San Miguel. In {lugar}, {valor} of workers live by trade, more than in any "
          "other province.", "prov.jobs.retail"),
        T("En el área urbana de {lugar} trabaja en el comercio {valor} de los ocupados, {comparación}. Mírelo usted.",
          "In the {lugar} urban area, {valor} of workers are in trade, {comparación}. See for yourself.",
          "city.jobs.retail", vs="national"),
    ],
    "martin-de-azpilcueta": [
        T("La moneda no corre igual en todas partes: en {lugar}, cada hogar tiene de media {valor} netos al año, "
          "{comparación}.",
          "Coin does not run the same everywhere: in {lugar}, each household has {valor} net a year on average, "
          "{comparación}.", "prov.income", vs="national"),
        T("Escribí de cambios y cambistas. En {lugar} trabaja en finanzas y seguros {valor} de los ocupados, "
          "{comparación}.",
          "I wrote about exchanges and money changers. In {lugar}, {valor} of workers are in finance and insurance, "
          "{comparación}.", "prov.jobs.finance", vs="national"),
    ],
    # --- Energía y recursos ---------------------------------------------------------------------------------------
    "don-quijote": [
        T("Gigantes llamo yo a lo que en {lugar} suma {valor} megavatios de agrupaciones eólicas del mapa, más que en "
          "ninguna otra provincia.",
          "Giants, I call what adds up to {valor} megawatts of the map's wind farm clusters in {lugar}, more than in "
          "any other province.", "prov.energy.wind"),
        T("He contado {valor} agrupaciones eólicas en el mapa de España, y de lejos todas me parecen gigantes.",
          "I have counted {valor} wind farm clusters on the map of Spain, and from afar every one looks like a giant "
          "to me.", "nat.plants.wind", "national", feminine=True),
    ],
    "narcis-monturiol": [
        T("Mi Ictíneo bajaba al agua; la de {lugar} mueve {valor} megavatios en centrales hidroeléctricas del mapa, más "
          "que en ninguna otra provincia.",
          "My Ictíneo went down into the water; in {lugar} the water drives {valor} megawatts of the map's hydro "
          "plants, more than in any other province.", "prov.energy.hydro"),
        T("La provincia con más potencia nuclear del mapa es {lugar}, con {valor} megavatios: más vapor del que soñé "
          "para mi submarino.",
          "The province with the most nuclear capacity on the map is {lugar}, with {valor} megawatts: more steam than "
          "I ever dreamt of for my submarine.", "prov.energy.nuclear"),
    ],
    "jose-de-espronceda": [
        T("Al sol le escribí un himno, y hoy {lugar} le saca {valor} megavatios en plantas solares del mapa, más que "
          "ninguna otra provincia.",
          "I wrote the sun a hymn, and today {lugar} draws {valor} megawatts from it in the map's solar plants, more "
          "than any other province.", "prov.energy.solar"),
        T("Donde más luce el sol es {lugar}: {valor} kWh por metro cuadrado al año.",
          "Where the sun shines most is {lugar}: {valor} kWh per square metre a year.", "hex.solar_ghi"),
    ],
    "fausto-elhuyar": [
        T("Aislé el wolframio en Bergara, y aún se saca en España: minas en activo que lo dan, {valor}.",
          "I isolated tungsten at Bergara, and Spain still mines it: working tungsten mines, {valor}.",
          "nat.mines.tungsten", "national", feminine=True),
        T("Dirigí las minas de Nueva España. Aquí, donde más pesan las minas en el empleo es {lugar}: {valor} de los "
          "ocupados.",
          "I ran the mines of New Spain. Here, mining weighs most in employment in {lugar}: {valor} of workers.",
          "prov.jobs.mining"),
    ],
    # --- Hacienda -------------------------------------------------------------------------------------------------
    "juan-de-mariana": [
        T("Sostuve que todo tributo pide el consentimiento del pueblo. En {lugar}, la cuota del IRPF se lleva {valor} "
          "de la renta declarada, más que en ninguna otra provincia.",
          "I held that every tax needs the people's consent. In {lugar}, income tax takes {valor} of declared income, "
          "more than in any other province.", "prov.irpf_share"),
        T("Los ayuntamientos ingresan {valor} por habitante en impuestos, tasas y precios públicos. Lo digo a la vista "
          "de todos.",
          "Town halls raise {valor} per inhabitant in taxes, fees and charges. I say it where everyone can see.",
          "nat.lens.municipal_taxes", "national"),
    ],
    "francisco-de-quevedo": [
        T("Poderoso caballero es don Dinero, y en {lugar} cada declaración del IRPF paga de media {valor}, más que en "
          "ninguna otra provincia.",
          "A mighty knight is Sir Money, and in {lugar} each income tax return pays {valor} on average, more than in "
          "any other province.", "prov.irpf"),
        T("Don Dinero también para en los ayuntamientos: los de {lugar} ingresan {valor} por habitante en impuestos y "
          "tasas, más que los de ninguna otra provincia.",
          "Sir Money stops at the town halls too: those of {lugar} raise {valor} per inhabitant in taxes and fees, "
          "more than in any other province.", "prov.taxes"),
    ],
    "mariano-jose-de-larra": [
        T("Todo se deja para mañana, escribí; pero en {lugar}, {valor} de los ayuntamientos deja sin enviar su periodo "
          "medio de pago, la proporción más baja de las provincias.",
          "Everything is left for tomorrow, I wrote; but in {lugar}, {valor} of the town halls leave their average "
          "payment period unsent, the lowest share among the provinces.", "prov.pmp_missing", "min"),
        T("En {lugar} rindió sus cuentas {valor} de los ayuntamientos, más que en ninguna otra provincia. Allí mañana "
          "ya fue ayer.",
          "In {lugar}, {valor} of town halls filed their accounts, more than in any other province. There, tomorrow "
          "was yesterday.", "prov.budgets_reporting"),
    ],
    "francisco-torquemada": [
        T("Yo llevo la cuenta de quién paga: donde menos ayuntamientos se retrasan con sus proveedores es {lugar}, "
          "{valor} de ellos. Así da gusto prestar.",
          "I keep count of who pays: the fewest town halls late with their suppliers are in {lugar}, {valor} of them. "
          "That is how lending should be.", "prov.pmp_over", "min"),
        T("En {lugar} los ayuntamientos gastan {valor} por habitante, más que en ninguna otra provincia. Apuntado "
          "queda.",
          "In {lugar} the town halls spend {valor} per inhabitant, more than in any other province. Duly noted.",
          "prov.spending"),
    ],
    "isabel-la-catolica": [
        T("Mandé que la hacienda tuviera oficiales de la tierra. En {lugar}, los ayuntamientos dedican {valor} de su "
          "gasto a servicios sociales y empleo, más que en ninguna otra provincia.",
          "I ordered that the treasury be served by its own people. In {lugar}, town halls give {valor} of their "
          "spending to social services and jobs, more than in any other province.", "prov.cien.gasto.social"),
        T("En las Cortes de Madrigal puse en pie la Santa Hermandad para guardar los caminos. Hoy los ayuntamientos "
          "de {lugar} dedican {valor} de su gasto a policía, tráfico y bomberos, más que en ninguna otra provincia.",
          "At the Cortes of Madrigal I raised the Holy Brotherhood to guard the roads. Today the town halls of {lugar} "
          "give {valor} of their spending to police, traffic and the fire service, more than in any other province.",
          "prov.cien.gasto.seguridad"),
    ],
    # --- Conocimiento ---------------------------------------------------------------------------------------------
    "alfonso-x": [
        T("Sepades que en España tienen estudios superiores {valor} de los de quince años o más.",
          "Know ye that {valor} of those aged fifteen or over in Spain have higher education.",
          "nat.lens.bachelors", "national"),
        T("Sepades que el estudio general con más escolares es la {lugar}, con {valor} estudiantes.",
          "Know ye that the studium generale with the most scholars is the {lugar}, with {valor} students.",
          "site.university"),
    ],
    "ramon-y-cajal": [
        T("Un investigador se hace trabajando. En {lugar} está en actividades profesionales, científicas y técnicas "
          "{valor} de los ocupados, más que en ninguna otra provincia.",
          "A researcher is made by work. In {lugar}, {valor} of workers are in professional, scientific and technical "
          "work, more than in any other province.", "prov.jobs.professional"),
        T("Fui médico antes que histólogo: en {lugar} trabaja en la sanidad y los servicios sociales {valor} de los "
          "ocupados, más que en ninguna otra provincia.",
          "I was a doctor before I was a histologist: in {lugar}, health and social work employ {valor} of workers, "
          "more than in any other province.", "prov.jobs.health"),
    ],
    "pardo-bazan": [
        T("Defendí la educación de la mujer, y en {lugar} trabaja en la enseñanza {valor} de los ocupados, más que en "
          "ninguna otra provincia.",
          "I argued for the education of women, and in {lugar} {valor} of workers are in teaching, more than in any "
          "other province.", "prov.jobs.education"),
        T("Un aula es una puerta: en el área urbana de {lugar} trabaja en la enseñanza {valor} de los ocupados, "
          "{comparación}.",
          "A classroom is a door: in the {lugar} urban area, {valor} of workers are in education, {comparación}.",
          "city.jobs.education", vs="national"),
    ],
    "torres-quevedo": [
        T("Mi telekino mandaba órdenes por ondas. Hoy tiene cobertura de 100 Mbps o más {valor} de los hogares de "
          "España.",
          "My telekino sent orders over the air. Today {valor} of Spain's households are covered at 100 Mbps or "
          "more.", "nat.lens.broadband", "national"),
        T("En {lugar} trabaja en información y comunicaciones {valor} de los ocupados, más que en ninguna otra "
          "provincia. Mis autómatas se habrían sentido en casa.",
          "In {lugar}, {valor} of workers are in information and communications, more than in any other province. "
          "My automata would have felt at home.", "prov.jobs.information"),
    ],
    "licenciado-vidriera": [
        T("Hijo de labrador, llegué a licenciado. La {puesto} universidad presencial por estudiantes es la {lugar}, con "
          "{valor}.",
          "A farmhand's son, I became a graduate. The {puesto} campus university by students is the {lugar}, with "
          "{valor}.", "site.university", "rank", 3),
        T("Los que estudiamos leyes acabamos en despachos: en el área urbana de {lugar} está en actividades "
          "profesionales, científicas y técnicas {valor} de los ocupados, más que en ninguna otra área urbana grande.",
          "Those of us who read law end up in offices: in the {lugar} urban area, {valor} of workers are in "
          "professional, scientific and technical work, more than in any other large urban area.",
          "city.jobs.professional"),
    ],
    # --- Territorio -----------------------------------------------------------------------------------------------
    "antonio-machado": [
        T("En {lugar} es tierra de cultivo {valor} del suelo: tierra de pan llevar, más que en ninguna otra provincia.",
          "In {lugar}, {valor} of the land is cropland: wheat country, more than any other province.",
          "prov.land.crop"),
        T("Páramo y monte bajo: en {lugar} el matorral cubre {valor} del suelo, más que en ninguna otra provincia.",
          "Moor and brushwood: in {lugar}, scrub covers {valor} of the land, more than in any other province.",
          "prov.land.shrub"),
    ],
    "joaquin-costa": [
        T("De la superficie agraria al aire libre se puede regar {valor}. Por ahí empecé yo.",
          "Of the open-air farmland, {valor} can be irrigated. That is where I started.",
          "nat.lens.irrigable", "national"),
        T("En el área urbana de {lugar} vive del campo {valor} de los ocupados, más que en ninguna otra área urbana "
          "grande.",
          "In the {lugar} urban area, {valor} of workers live off the land, more than in any other large urban area.",
          "city.jobs.agriculture"),
    ],
    "pepita-jimenez": [
        T("Yo llevo huertas y olivares. En {lugar}, la {puesto} provincia por suelo de cultivo, es tierra de labor "
          "{valor} del suelo.",
          "I run market gardens and olive groves. In {lugar}, the {puesto} province for cropland, {valor} of the "
          "land is farmed.", "prov.land.crop", "rank", 2),
        T("{lugar} es la {puesto} provincia por empleo agrario: vive del campo {valor} de sus ocupados.",
          "{lugar} is the {puesto} province for farm jobs: {valor} of its workers live off the land.",
          "prov.jobs.agriculture", "rank", 2),
    ],
    "jovellanos": [
        T("En {lugar}, los planes clasifican como urbano {valor} del suelo, más que en ninguna otra provincia.",
          "In {lugar}, the plans class {valor} of the land as urban, more than in any other province.",
          "prov.suelo_urbano"),
        T("Escribí sobre la ley agraria; hoy, donde los planes dejan más suelo urbanizable es {lugar}: {valor}.",
          "I wrote on the agrarian law; today, the plans leave the most land open to development in {lugar}: "
          "{valor}.", "prov.suelo_urbanizable"),
    ],
    # --- Ejército -------------------------------------------------------------------------------------------------
    "el-cid": [
        T("Sé de plazas y de huestes: {lugar} tiene {valor} zonas militares, más que ninguna otra provincia.",
          "I know strongholds and hosts: {lugar} has {valor} military areas, more than any other province.",
          "prov.mil.installations", feminine=True),
        T("En {lugar} el terreno militar suma {valor} kilómetros cuadrados, más que en ninguna otra provincia.",
          "In {lugar} military land adds up to {valor} square kilometres, more than in any other province.",
          "prov.mil.area"),
    ],
    "cervantes-soldado": [
        T("Fui soldado antes que escritor. El campo de maniobras más grande es el {lugar}, con {valor} kilómetros "
          "cuadrados.",
          "I was a soldier before I was a writer. The largest training range is the {lugar}, with {valor} square "
          "kilometres.", "site.range"),
        T("{lugar} es la {puesto} provincia por zonas militares, con {valor}.",
          "{lugar} is the {puesto} province for military areas, with {valor}.",
          "prov.mil.installations", "rank", 2, feminine=True),
    ],
    "maria-pita": [
        T("Yo defendí una muralla. En {lugar}, la {puesto} provincia por terreno militar, son {valor} kilómetros "
          "cuadrados.",
          "I defended a city wall. In {lugar}, the {puesto} province for military land, it is {valor} square "
          "kilometres.", "prov.mil.area", "rank", 2),
        T("La Armada tiene {valor} zonas en el mapa; desde la muralla de A Coruña las habría contado una a una.",
          "The Navy has {valor} areas on the map; from the walls of A Coruña I would have counted them one by one.",
          "nat.mil.navy", "national", feminine=True),
    ],
    "agustina-de-aragon": [
        T("Yo serví una batería. El Ejército de Tierra tiene {valor} zonas en el mapa.",
          "I served a battery. The Army has {valor} areas on the map.", "nat.mil.army", "national", feminine=True),
        T("El {puesto} campo de maniobras por superficie es el {lugar}, con {valor} kilómetros cuadrados.",
          "The {puesto} largest training range is the {lugar}, with {valor} square kilometres.", "site.range", "rank",
          2),
    ],
    "gran-capitan": [
        T("Ordené mis tropas por cuerpos: el Ejército del Aire y del Espacio tiene {valor} zonas en el mapa.",
          "I arranged my troops by corps: the Air and Space Force has {valor} areas on the map.",
          "nat.mil.air_force", "national", feminine=True),
        T("Mandé ejércitos en Italia; aquí, el {puesto} campo de maniobras por superficie es el {lugar}: {valor} "
          "kilómetros cuadrados.",
          "I led armies in Italy; here, the {puesto} largest training range is the {lugar}: {valor} square kilometres.",
          "site.range", "rank", 3),
    ],
    # --- Cultura --------------------------------------------------------------------------------------------------
    "goya": [
        T("Pinté verbenas y toros. En {lugar} vive de las artes, el ocio y el espectáculo {valor} de los ocupados, más "
          "que en ninguna otra provincia.",
          "I painted fairs and bullfights. In {lugar}, {valor} of workers make a living from the arts, leisure and "
          "entertainment, more than in any other province.", "prov.jobs.arts"),
        T("{lugar} es la {puesto} provincia por empleo en las artes, el ocio y el espectáculo: {valor} de los "
          "ocupados.",
          "{lugar} is the {puesto} province for jobs in the arts, leisure and entertainment: {valor} of workers.",
          "prov.jobs.arts", "rank", 2),
    ],
    "don-juan-tenorio": [
        T("De todos los Parques Nacionales, ninguno tuvo tanta gente como el {lugar}: {valor} visitantes en un año. Ni "
          "la hostería del Laurel en Carnaval.",
          "Of all the National Parks, none drew a crowd like the {lugar}: {valor} visitors in a year. Not even the Laurel "
          "inn at Carnival.", "site.park"),
        T("El {puesto} Parque Nacional por visitantes es el {lugar}, con {valor} en un año. Yo habría apostado por él a "
          "una carta.",
          "The {puesto} National Park by visitors is the {lugar}, with {valor} in a year. I would have bet on it with a "
          "single card.", "site.park", "rank", 3),
    ],
    "max-estrella": [
        T("No los veo, pero los cuento: el {lugar} recibió {valor} visitantes en un año, el {puesto} de los Parques "
          "Nacionales.",
          "I cannot see them, but I count them: the {lugar} had {valor} visitors in a year, the {puesto} among the "
          "National Parks.", "site.park", "rank", 2),
        T("En España hay {valor} viviendas turísticas por cada mil habitantes. Yo viví siempre de pensión.",
          "Spain has {valor} tourist dwellings for every thousand inhabitants. I always lived in boarding houses.",
          "nat.lens.tourist_homes", "national", feminine=True),
    ],
    "santa-teresa": [
        T("Fundé conventos, no catedrales. La provincia con más catedrales y concatedrales fuera de los sitios del "
          "Patrimonio Mundial es {lugar}, con {valor}.",
          "I founded convents, not cathedrals. The province with the most cathedrals and co-cathedrals outside the "
          "World Heritage sites is {lugar}, with {valor}.", "prov.cathedrals", feminine=True),
        T("Mis conventos buscaban el recogimiento: el Parque Nacional con menos visitantes es el {lugar}, con {valor} "
          "en un año.",
          "My convents sought seclusion: the National Park with the fewest visitors is the {lugar}, with {valor} in a "
          "year.", "site.park", "min"),
    ],
    "becquer": [
        T("Viví de la pluma, y no siempre bien: en España vive de las artes, el ocio y el espectáculo {valor} de los "
          "ocupados.",
          "I lived by my pen, and not always well: across Spain, {valor} of workers make a living from the arts, "
          "leisure and entertainment.", "nat.jobs.arts", "national"),
        T("{lugar} es la {puesto} provincia por empleo en las artes, el ocio y el espectáculo, con {valor} de los "
          "ocupados. Allí habría encontrado lectores.",
          "{lugar} is the {puesto} province for jobs in the arts, leisure and entertainment, with {valor} of workers. "
          "I would have found readers there.", "prov.jobs.arts", "rank", 3),
    ],
    # --- Población ------------------------------------------------------------------------------------------------
    "rosalia-de-castro": [
        T("Ai, que se van: desde {desde}, la población de {lugar} {valor}; ninguna otra provincia ha bajado tanto.",
          "Ai, how they leave: since {desde}, the population of {lugar} {valor}; no other province has fallen so "
          "far.", "prov.growth", "min"),
        T("Meu ben: desde {desde}, la población del área urbana de {lugar} {valor}; en ninguna otra ha bajado tanto.",
          "Meu ben: since {desde}, the population of the {lugar} urban area {valor}; in no other has it fallen so "
          "far.", "city.growth", "min"),
    ],
    "unamuno": [
        T("La gente sin historia vive en algún sitio, y donde más es en {lugar}: {valor} personas.",
          "People without history live somewhere, and most of them in {lugar}: {valor} people.",
          "prov.population", feminine=True),
        T("Niebla y gente: el área urbana de {lugar} es la {puesto} por población, con {valor} residentes.",
          "Mist and people: the {lugar} urban area is the {puesto} largest by population, with {valor} residents.",
          "city.population", "rank", 2),
    ],
    "mesonero-romanos": [
        T("A la corte venían de todas las provincias, y hoy el área urbana de {lugar} tiene {valor} vecinos.",
          "They came to court from every province, and today the {lugar} urban area has {valor} residents.",
          "city.population"),
        T("En España trabaja en otro municipio que el suyo {valor} de los ocupados: la posada se llena cada mañana.",
          "{valor} of workers in Spain have their job in a town other than their own: the inn fills up every "
          "morning.", "nat.lens.commuters", "national"),
    ],
    "perez-galdos": [
        T("Novelaría el área urbana de {lugar}: desde {desde} su población {valor}, más que la de ninguna otra.",
          "I would write a novel about the {lugar} urban area: since {desde} its population {valor}, more than any "
          "other.", "city.growth"),
        T("La {puesto} área urbana por crecimiento es {lugar}: desde {desde} su población {valor}. Materia hay para "
          "otro episodio.",
          "The {puesto} fastest-growing urban area is {lugar}: since {desde} its population {valor}. There is matter "
          "for another episode.", "city.growth", "rank", 2),
    ],
    # --- Prosperidad y vivienda -----------------------------------------------------------------------------------
    "arturo-soria": [
        T("Quise una casa para cada familia: en España vive en casa propia {valor} de los hogares.",
          "I wanted a house for every family: in Spain, {valor} of households own their home.",
          "nat.lens.homeownership", "national"),
        T("El alquiler mediano más alto de las áreas urbanas es el de {lugar}: {valor} al mes.",
          "The highest median rent of the urban areas is that of {lugar}: {valor} a month.", "city.rent"),
    ],
    "concepcion-arenal": [
        T("Donde el alquiler pesa menos frente a la renta es en {lugar}: se lleva {valor} de lo que gana un hogar. Lo "
          "pesé siempre contra el jornal.",
          "Rent weighs least against income in {lugar}: it takes {valor} of what a household earns. I always weighed "
          "it against the day's wage.", "prov.rent_burden", "min"),
        T("Visité talleres y cárceles; el paro más bajo está en {lugar}: {valor} de la población activa.",
          "I visited workshops and prisons; the lowest unemployment is in {lugar}: {valor} of the labour force.",
          "prov.unemployment", "min"),
    ],
    "bernarda-alba": [
        T("En mi casa no entra nadie, pero en {lugar} el alquiler mediano es de {valor} al mes, el más bajo de las "
          "provincias.",
          "Nobody comes into my house, but in {lugar} the median rent is {valor} a month, the lowest among the "
          "provinces.", "prov.rent", "min"),
        T("La provincia con el alquiler mediano más alto es {lugar}: {valor} al mes. Silencio.",
          "The province with the highest median rent is {lugar}: {valor} a month. Silence.", "prov.rent"),
    ],
    "pablos-buscon": [
        T("Yo pasé hambre en casa del dómine Cabra; hoy la renta neta por persona en España es de {valor} al año.",
          "I went hungry at the dominie Cabra's; today net income per person in Spain is {valor} a year.",
          "nat.lens.income", "national"),
        T("La {puesto} provincia por renta del hogar es {lugar}, con {valor} netos al año. Allí no habría pasado "
          "hambre.",
          "The {puesto} province for household income is {lugar}, with {valor} net a year. I would not have gone "
          "hungry there.", "prov.income", "rank", 2),
    ],
    "cerda": [
        T("Conté alquileres antes de trazar una calle: la {puesto} área urbana por alquiler mediano es {lugar}, con "
          "{valor} al mes.",
          "I counted rents before drawing a street: the {puesto} urban area by median rent is {lugar}, at {valor} a "
          "month.", "city.rent", "rank", 2),
        T("Lo urbanizado cubre {valor} del suelo de España. Queda sitio para ensanches.",
          "Built-up land covers {valor} of the land of Spain. There is room for extensions.",
          "nat.lens.developed", "national"),
    ],
    # --- Comercio -------------------------------------------------------------------------------------------------
    "ramon-muntaner": [
        T("Todas las Autoridades Portuarias juntas movieron {valor} de mercancías en un año. Bona mar.",
          "All the Port Authorities together handled {valor} of goods in a year. Fair seas.", "nat.ports", "national"),
        T("Senyors, la {puesto} Autoridad Portuaria por mercancías es la de {lugar}, con {valor} en un año.",
          "My lords, the {puesto} port authority for goods is {lugar}, with {valor} in a year.",
          "site.port", "rank", 2),
        T("Mis galeras cargaban aceite. La {puesto} provincia por aceite de oliva enviado al extranjero es {lugar}, "
          "con {valor} en una campaña.",
          "My galleys carried oil. The {puesto} province for olive oil shipped abroad is {lugar}, with {valor} in one "
          "campaign.", "prov.olive_exported", "rank", 2),
    ],
    "marques-de-salamanca": [
        T("Tendí la vía de Madrid a Aranjuez; hoy, desde {valor} áreas urbanas con estación, el tren llega a Madrid "
          "antes que el coche.",
          "I laid the line from Madrid to Aranjuez; today, from {valor} urban areas with a station, the train reaches "
          "Madrid before the car.", "nat.tren_gana", "national"),
        T("Desde {valor} áreas urbanas con estación, el coche llega a Madrid antes que el tren. Algo de vía me quedó "
          "por tender.",
          "From {valor} urban areas with a station, the car reaches Madrid before the train. I left some track to "
          "lay.", "nat.coche_gana", "national"),
        T("Las almazaras de {lugar} produjeron {valor} de aceite en una campaña, más que las de ninguna otra provincia. "
          "Con un ramal hasta allí, me lo llevaba en tren.",
          "The mills of {lugar} made {valor} of oil in one campaign, more than those of any other province. With a "
          "branch line out there, I would have taken it by train.", "prov.olive_oil"),
    ],
    "elcano": [
        T("Di la vuelta al mundo en una nao; los aeropuertos de Aena recibieron {valor} pasajeros en un año.",
          "I sailed round the world in one ship; Aena's airports handled {valor} passengers in a year.",
          "nat.airports", "national"),
        T("La {puesto} Autoridad Portuaria por mercancías es la de {lugar}, con {valor} en un año. Clavo no dicen si "
          "lleva.",
          "The {puesto} port authority for goods is {lugar}, with {valor} in a year. Whether there are cloves in it, "
          "they do not say.", "site.port", "rank", 3),
        T("En la nao no faltaba aceite. La {puesto} provincia por aceite producido es {lugar}, con {valor} en una "
          "campaña.",
          "There was no lack of oil on the ship. The {puesto} province for oil made is {lugar}, with {valor} in one "
          "campaign.", "prov.olive_oil", "rank", 2),
    ],
    "rinconete": [
        T("Yo cargaba a la espalda; el {puesto} flujo por carretera es el que une {lugar}, con {valor} en un año.",
          "I carried loads on my back; the {puesto} road flow is the one between {lugar}, with {valor} in a year.",
          "route.trade", "rank", 3),
        T("La Autoridad Portuaria que menos mercancías mueve es la de {lugar}, {valor} en un año. Ni así me cabrían en "
          "la esportilla.",
          "The port authority that handles the fewest goods is {lugar}, {valor} in a year. Even so, they would not "
          "fit in my basket.", "site.port", "min"),
        T("Desde {lugar} salieron al extranjero {valor} de aceite de oliva en una campaña, más que desde ninguna otra "
          "provincia. Y no las cargué yo.",
          "From {lugar}, {valor} of olive oil went abroad in one campaign, more than from any other province. And I "
          "did not carry them.", "prov.olive_exported"),
    ],
    # --- Explorador -----------------------------------------------------------------------------------------------
    "jorge-juan": [
        T("Medí un grado de meridiano; ahora mido otra cosa: el área urbana de {lugar} tiene {valor} residentes, la "
          "mayor de todas; la más pequeña es la de {otro_lugar}.",
          "I measured a degree of meridian; now I measure something else: the {lugar} urban area has {valor} "
          "residents, the largest of all; the smallest is that of {otro_lugar}.", "city.population", vs="min"),
        T("Sé lo que vale un grado de longitud en el reloj: en {lugar}, en invierno, la hora oficial va {valor} "
          "minutos por delante del Sol; donde menos, en {otro_lugar}.",
          "I know what a degree of longitude does to a clock: in {lugar}, in winter, official time runs {valor} "
          "minutes ahead of the sun; where it runs least ahead, in {otro_lugar}.", "hex.clock_lead", vs="min"),
        T("Desde {desde}, ninguna provincia ha crecido como {lugar}, cuya población {valor}; en el otro extremo está "
          "{otro_lugar}.",
          "Since {desde}, no province has grown like {lugar}, whose population {valor}; at the other end is "
          "{otro_lugar}.", "prov.growth", vs="min"),
    ],
    "cabeza-de-vaca": [
        T("Me hice mercader entre pueblos para seguir camino; en {lugar} trabaja en transporte y almacenamiento "
          "{valor} de los ocupados, más que en ninguna otra provincia.",
          "I became a trader between peoples to keep moving; in {lugar}, {valor} of workers are in transport and "
          "storage, more than in any other province.", "prov.jobs.transportation"),
        T("Desde {desde}, la población del área urbana de {lugar} {valor}, más que en ninguna otra; en el otro extremo "
          "está la de {otro_lugar}.",
          "Since {desde}, the population of the {lugar} urban area {valor}, more than anywhere else; at the other end "
          "is that of {otro_lugar}.", "city.growth", vs="min"),
        T("Crucé un continente a pie y vi de todo: el alquiler mediano más alto es el de {lugar}, {valor} al mes; el "
          "más bajo, el de {otro_lugar}.",
          "I crossed a continent on foot and saw everything: the highest median rent is in {lugar}, {valor} a month; "
          "the lowest, in {otro_lugar}.", "prov.rent", vs="min"),
    ],
    "rosaura": [
        T("Perdida en el monte, busqué dónde había gente: {lugar} tiene urbanizado {valor} de su suelo, más que ningún "
          "otro hexágono.",
          "Lost on the mountain, I looked for where people were: {lugar} has {valor} of its land built up, more than "
          "any other hex.", "hex.developed"),
        T("El monte más cerrado está en {lugar}: {valor} de bosque.",
          "The thickest woodland is in {lugar}: {valor} forest.", "hex.forest"),
        T("Los montes de Polonia no salen en el mapa, pero los de {lugar} sí: {valor} de su suelo es bosque.",
          "The mountains of Poland are not on the map, but those of {lugar} are: {valor} of its land is forest.",
          "prov.land.forest"),
    ],
    "egeria": [
        T("Pregunté qué era cada tierra: en {lugar}, lo urbanizado es {valor} del suelo, más que en ninguna otra "
          "provincia; en {otro_lugar}, lo que menos.",
          "I asked what each land was: in {lugar}, built-up land is {valor} of the ground, more than in any other "
          "province; in {otro_lugar}, the least.", "prov.land.developed", vs="min"),
        T("¿Y la industria? En {lugar} trabaja en ella {valor} de los ocupados, {comparación}.",
          "And industry? In {lugar} it employs {valor} of workers, {comparación}.",
          "prov.jobs.manufacturing", vs="national"),
        T("¿Y la información? En el área urbana de {lugar} trabaja en ella {valor} de los ocupados, la que más; en la "
          "de {otro_lugar}, la que menos.",
          "And information? In the {lugar} urban area it employs {valor} of workers, the most of any; in that of "
          "{otro_lugar}, the least.", "city.jobs.information", vs="min"),
    ],
}

# The favor lines (DECISIONS A145, E403): one per ministry that asks for requests in the daily game, said by a character
# who is neither the first nor the last in the ministry's turns, so the speaker still changes when the favor line is
# added at the end of the rotation, and who says no other line of the same measure. Same rules as TEMPLATES, and no
# measure, operation and rank its ministry already says. A ministry has few measures, so a favor line may be the next
# rank of one already said; it is never the speaker's own measure. The strip shows it once the player has met a request
# of that advisor (web/js/favor.js); the character speaks to the player as someone who has earned it.
FAVOR_TEMPLATES = {
    "energy": ("narcis-monturiol", T(
        "A ti, que me ayudaste a botar el Ictíneo, te lo cuento: {lugar} es la {puesto} provincia por potencia solar "
        "del mapa, con {valor} megavatios.",
        "To you, who helped me launch the Ictíneo, I'll tell this: {lugar} is the {puesto} province for solar capacity "
        "on the map, with {valor} megawatts.", "prov.energy.solar", "rank", 2)),
    "knowledge": ("ramon-y-cajal", T(
        "Te lo digo porque escuchas como un buen alumno: {lugar} es la {puesto} provincia por empleo en la enseñanza, "
        "con {valor} de los ocupados.",
        "I tell you because you listen like a good student: {lugar} is the {puesto} province for teaching jobs, with "
        "{valor} of workers.", "prov.jobs.education", "rank", 3)),
    "land": ("pepita-jimenez", T(
        "Entre nosotros: {lugar} es la {puesto} provincia por matorral, que cubre {valor} de su suelo. Ahí no plantaría "
        "olivos.",
        "Between ourselves: {lugar} is the {puesto} province for scrub, which covers {valor} of its land. I would not "
        "plant olives there.", "prov.land.shrub", "rank", 2)),
    "military": ("maria-pita", T(
        "A quien me ayuda en la muralla se lo cuento todo: en {lugar}, la {puesto} provincia por zonas militares, hay "
        "{valor}.",
        "I tell everything to those who help me on the wall: {lugar}, the {puesto} province for military areas, has "
        "{valor}.", "prov.mil.installations", "rank", 3, feminine=True)),
    "culture": ("don-juan-tenorio", T(
        "A ti, que me has seguido de fiesta en fiesta, te lo confieso: en {lugar} vive de las artes, el ocio y el "
        "espectáculo {valor} de los ocupados, menos que en ninguna otra provincia.",
        "To you, who have followed me from party to party, I confess it: in {lugar} {valor} of workers make a living "
        "from the arts, leisure and entertainment, the smallest share of any province.", "prov.jobs.arts", "min")),
    "people": ("mesonero-romanos", T(
        "A los amigos de la casa les cuento también los que faltan: la provincia con menos gente es {lugar}, con "
        "{valor} personas.",
        "I tell friends of the house about those who are missing too: the province with the fewest people is {lugar}, "
        "with {valor} people.", "prov.population", "min", feminine=True)),
    "prosperity": ("concepcion-arenal", T(
        "A quien me acompaña en las visitas se lo digo: en {lugar} un hogar tiene de media {valor} netos al año, más "
        "que en ninguna otra provincia.",
        "I tell whoever comes with me on my visits: in {lugar} a household has {valor} net a year on average, more "
        "than in any other province.", "prov.income")),
    "commerce": ("marques-de-salamanca", T(
        "A un socio de confianza se lo cuento: la {puesto} Autoridad Portuaria por mercancías es la de {lugar}, con "
        "{valor} en un año.",
        "I tell this to a partner I trust: the {puesto} port authority for goods is {lugar}, with {valor} in a year.",
        "site.port", "rank", 4)),
    "explorer": ("rosaura", T(
        "A quien me sacó del monte se lo digo: {lugar} es la {puesto} provincia por empleo en transporte y "
        "almacenamiento, con {valor} de los ocupados.",
        "I tell whoever led me out of the mountains: {lugar} is the {puesto} province for transport and storage jobs, "
        "with {valor} of workers.", "prov.jobs.transportation", "rank", 2)),
}
