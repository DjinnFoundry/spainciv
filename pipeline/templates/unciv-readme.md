# Spainciv Unciv

[Español](#español) · [English](#english)

![El mapa / The map](preview.png)

## Español

España como mapa de [Unciv](https://github.com/yairm210/Unciv), la versión libre de Civilization V, sacado del mapa
de [$product]($url): costa, relieve, ríos, cubierta del suelo y recursos de datos abiertos.

- $width × $height casillas de $tile_km km ($land_tiles de tierra, $national_land_tiles de ellas españolas).
- Reglas: Civ V - Gods & Kings, las de serie, más las $n_nations comunidades autónomas como civilizaciones, Ceuta y
  Melilla como ciudades-estado, tres recursos propios (el cerdo ibérico, las aceitunas y el aceite de oliva), una
  almazara que convierte aceitunas en aceite, $wonder_n_es maravillas españolas, el suceso de la temporada de
  incendios, dos cadenas de sucesos (después del incendio y la escalera de las fiestas) y caminos en las cañadas reales.
  Probado en Unciv $release.
- Cada comunidad empieza en su capital, con su bandera, sus municipios más poblados (Padrón $padron_year) como
  nombres de ciudad y una ventaja sobre el recurso que más tiene. Elige la tuya en la bandera de tu jugador.
- Espías: los cinco nombres más puestos a los niños y a las niñas nacidos en la comunidad en $spy_year (Estadística de
  nacimientos del INE), si activas el espionaje.
- $longevity_name, la comunidad con mayor proporción de vecinos de 85 años o más entre los de 65 o más (Censo anual
  de población del INE), crece además un $growth % más rápido: es una convención del juego.
- Las comunidades cuyos residentes de 16 años o más puntúan su vida de 7 a 10 más a menudo que los del resto de
  España, con una diferencia mayor que el margen de la encuesta (Encuesta de Condiciones de Vida del INE,
  $wellbeing_year; España, $wellbeing_spain_es), tienen +$happiness de felicidad en cada ciudad, otra convención del
  juego: $wellbeing_es.
- Las comunidades cuyos residentes solicitan más patentes y modelos de utilidad por habitante que la media de España
  (OEPM, $invention_years_es; España, $invention_spain_es por cada 100.000 habitantes), con una diferencia mayor que
  la que daría el azar (intervalo de Poisson exacto al 95 %), tienen un $science % más de ciencia en cada ciudad,
  otra convención del juego: $invention_es.
- Las aceitunas salen en $olive_tiles casillas de las $olive_comarcas comarcas agrarias con al menos $olive_times veces
  la densidad de olivar de España (Censo Agrario 2020, INE). Una ciudad con aceitunas mejoradas en su territorio puede construir una almazara
  (Calendario): da una unidad de aceite de oliva, un lujo que no está en el mapa, y una de producción más en cada
  casilla de aceitunas. Las reglas de la almazara son convención del juego; su Civilopedia da el aceite que produjeron las
  almazaras de España en la campaña $olive_campaign (SIMO, Ministerio de Agricultura).
- Al elegir el mapa «$map_name» en una partida nueva, Unciv activa este mod por sí solo.

| Civilización | Empieza en | Ventaja | Tendencia de inicio |
|---|---|---|---|
$nations_es

| Recurso | Casillas | De dónde sale |
|---|---|---|
$rows_es

### Maravillas

Una ciudad puede construir $wonder_n_es monumentos de España como maravillas nuevas; la tabla añade la Alhambra. Dato (Wikidata, CC0): el nombre, la
fecha y el sitio de cada uno. Convención: la era sale de la fecha ($wonder_eras_es); coste, tecnología y efectos son
los de una maravilla de Civilization V de esa era y del mismo tipo (coste a velocidad estándar); la comunidad donde está
el monumento lo construye un $wonder_pct_es % más rápido. La Mezquita-catedral, como la Gran Mezquita de Djenné, solo
se puede construir en una partida con religión. La Alhambra ya viene en Unciv con ese nombre: el mod no la
cambia y solo le da a Andalucía su $wonder_pct_es %. El AVE se queda fuera: una línea de alta velocidad entre varias
ciudades no es el edificio de una ciudad.

| Maravilla | Dónde | Fecha en Wikidata | La construye un $wonder_pct_es % más rápido | Modelo en Civ V | Era | Coste |
|---|---|---|---|---|---|---|
$wonder_rows_es

### Silo del trigo

Una ciudad con $silo_requires_es puede construir un $silo_name_es, que pide $silo_tech_es. Dato (FEGA): el Estado levantó
$silo_units_es silos y graneros para guardar el trigo, con sitio para $silo_tonnes_es toneladas. Convención: el
efecto (la ciudad guarda el $silo_pct_es % de la comida al crecer), la tecnología (desde 1953 los trenes de vagones
tolva unían unos silos con otros) y el coste ($silo_cost_es a velocidad estándar). El mapa no pone silos en las
casillas: caerían en cientos de ellas y cada uno impediría una granja.

### Escuela infantil

Una ciudad con $nursery_tech_es puede construir una $nursery_name_es. Dato (Ministerio de Educación, Formación
Profesional y Deportes): en España va a una escuela infantil $nursery_share_es de los niños de 0 a 2 años (curso
$nursery_year_es); solo cuentan los centros que autoriza la administración educativa, y un niño en una guardería
sin esa autorización o cuidado en casa cuenta como no escolarizado. Convención: el efecto (la ciudad
crece un $nursery_pct_es % más deprisa, como con el panteón Ritos de Fertilidad), la tecnología (la de la
$nursery_like_es) y el coste ($nursery_cost_es a velocidad estándar). Los datos no dicen nada de escuelas infantiles y
nacimientos.
### Repoblar el monte

Un trabajador puede «$replant_name_es» en $replant_terrains_es sin bosque, con $replant_tech_es y en
$replant_turns_es turnos; al acabar, la casilla vuelve a ser bosque (en Unciv, un bosque talado no vuelve). Dato
(Anuario de Estadística Forestal, $replant_from_es-$replant_to_es): de $replant_split_es ha repobladas con desglose,
$replant_second_es ($replant_second_pct_es) fueron segunda repoblación, donde ya había bosque (varias comunidades lo
declaran todo de un solo tipo); y se repusieron las plantas que no arraigaron, de ese año o de otros, en
$replant_marras_es ha de repoblación protectora y productora. No en colinas de desierto ni de nieve. Convención: los
turnos, la tecnología y que el bosque esté al terminar; talar ese bosque da producción como cualquier otro, y el ciclo
se puede repetir.

### Leyes de la Gaceta

Una rama de políticas nueva, «$laws_branch_es», junto a las de Civilization V, que no cambian: se abre en la
$laws_era_es con $laws_opener_es de cultura en la capital de cada civilización y completarla da un $laws_complete_es %
más de cultura en todas las ciudades. Sus $laws_n_es leyes se publicaron en la Gaceta de Madrid entre $laws_first_es y
$laws_last_es; ninguna pide otra. Dato (BOE, colección histórica de la Gazeta, $laws_gazeta_from_es-$laws_gazeta_to_es,
consultada el $laws_retrieved_es): título oficial, número de la Gaceta y fecha de publicación; en vigor según la API de
legislación consolidada: $laws_in_force_es. Una ley que no está en la legislación consolidada no se da ni por vigente
ni por derogada. Convención: el efecto de cada ley (la frase de la Civilopedia solo dice lo que dice su título
oficial), la era (por el año de publicación, como las maravillas: desde $laws_later_from_es, la $laws_later_era_es), la
cultura de la apertura y de la rama completa y las prioridades de la IA (las de Tradición). La División provincial se
acumula con la apertura de Tradición (fronteras al $laws_border_left_es % del coste) y la Ley de Ferrocarriles con Sindicatos
(vías al $laws_road_left_es % del mantenimiento). La victoria cultural pide, entre otras cosas, completar
$laws_victory_es ramas, y con esta hay una más donde elegir. Las $laws_n_es leyes son una selección, con temas que el
juego ya tiene; el resto de la Gaceta y todas las leyes posteriores a $laws_last_es quedan fuera. Basado en datos de la
Agencia Estatal Boletín Oficial del Estado (https://www.boe.es).

| Ley | Efecto en el juego | Publicada | Era | BOE |
|---|---|---|---|---|
$law_rows_es

### Temporada de incendios

Cada $fire_check_es turnos, cada civilización mayor puede sufrir un gran incendio en su territorio. Puede enviar
brigadas (oro: $fire_cost_1_es, $fire_cost_2_es o $fire_cost_3_es según la era, por la velocidad de la partida) o dejar
que se apague solo (-$fire_penalty_es % de producción en todas sus ciudades durante $fire_penalty_turns_es turnos).
Dato: los $fire_n_es incendios de $fire_ha_es ha o más que el EFFIS (Copernicus, CC BY 4.0) cartografió en España de
$fire_from_es a $fire_to_es, repartidos entre las casillas que cubrió cada uno. Convención: un turno es una temporada,
el incendio de cada temporada cae en tu territorio con la parte de España que tienes (la suma de los pesos de tus
casillas entre $fire_unit_es; toda España, uno por temporada, frente a unos $fire_per_season_es en el EFFIS), se comprueba cada $fire_check_es turnos y el precio y el castigo son del juego.

| Casilla | Casillas españolas | Grandes incendios por casilla y temporada | Peso |
|---|---|---|---|
$fire_rows_es

### Después del incendio

Al turno siguiente de cada incendio puedes repoblar para madera o para sujetar el suelo (oro: $aftermath_cost_1_es,
$aftermath_cost_2_es o $aftermath_cost_3_es según la era, por la velocidad de la partida; una repoblación pendiente a
la vez) o dejar que el monte se recupere solo. $aftermath_turns_es turnos después, la madera vale $aftermath_return_es veces lo
que cuesta repoblar, y el bosque protector da +$aftermath_happiness_es de felicidad en cada ciudad durante
$aftermath_turns_es turnos. Dato: de $aftermath_from_es a $aftermath_to_es el EFFIS cartografió $aftermath_burnt_es ha
quemadas (incendios de unas 30 ha o más en cualquier suelo, y más pequeños desde 2020) y las comunidades declararon
$aftermath_planted_es ha de repoblación protectora y productora (Ministerio para la Transición Ecológica, Estadística
anual de proyectos y actuaciones forestales, Anuario de Estadística Forestal por provincia, el último fichero con fecha
de actualización $aftermath_updated_es),
$aftermath_per100_es por cada 100 quemadas, una comparación de totales y no lo repoblado en lo quemado; el
$aftermath_timber_es fue para madera. La forestación de tierras agrícolas ($aftermath_farmland_es ha) no cuenta.
Convención: cuando puede pagar y no tiene una repoblación pendiente, la IA elige cada opción en esa proporción
(recuperarse solo $aftermath_ai_natural_es, madera $aftermath_ai_productive_es, suelo $aftermath_ai_protective_es); el precio,
los plazos y los premios son del juego.

| Año | Quemado (ha) | Repoblado (ha) | Madera (ha) | Protectora (ha) | Provincias con cifra |
|---|---|---|---|---|---|
$aftermath_rows_es

Una provincia sin cifra un año no suma nada y no se rellena. Sin ninguna provincia con cifra: $aftermath_unreported_es. Sin desglose entre primera y segunda repoblación:
$aftermath_no_split_es.

### La escalera de las fiestas

Cada $fiesta_check_es turnos, una civilización mayor sin fiesta declarada puede pedir la declaración autonómica
($fiesta_p1_es con 1 ciudad, $fiesta_p4_es con 4, $fiesta_p10_es con 10; la parte de los municipios con una
declaración hoy, usada en cada comprobación, no una tasa anual). Con $fiesta_wait_es turnos de autonómica
puede pedir la nacional (Orden ICT/851/2019, artículos 2 y 4) y con $fiesta_wait_es de nacional la internacional
(artículos 5 y 7); el Ministerio resuelve al turno siguiente (artículo 12) con un $fiesta_national_pct_es y un
$fiesta_international_pct_es de éxito. Cada peldaño da cultura en la capital. Dato: las listas de las comunidades
autónomas y de la Secretaría de Estado de Turismo; $fiesta_without_es no han declarado ninguna fiesta. Convención: una
ciudad cuenta como un municipio, un turno es un año, el éxito sale de cuántas fiestas hay hoy en cada peldaño (no es
una tasa de aprobación, que nadie publica) y el oro y la cultura son del juego: cada solicitud cuesta más cuanto más
alto es el peldaño.

| Declaración | Oro (antes de la Edad Media / hasta la Era Industrial / desde ella) | Cultura por turno | Éxito |
|---|---|---|---|
$fiesta_rungs_es

| Dato | Cuántas | De dónde |
|---|---|---|
$fiesta_data_es

### Sequía

En cualquier turno, una civilización mayor puede recibir el aviso de sequía, que llega $drought_turns_es turnos
después: recrecer un embalse (el precio de las brigadas), encargar una desaladora (desde la Era Industrial y con una
ciudad en la costa, $drought_plant_cost_es de oro, cubre esta sequía y la siguiente) o esperar (si llega sin nada
preparado, −$drought_penalty_es % de comida durante $drought_penalty_turns_es turnos). Dato: los informes de sequía y
escasez del Ministerio para la Transición Ecológica, $drought_years_es años hidrológicos ($drought_from_es a
$drought_to_es); de media sobre los hexágonos del mapa, una unidad pasa por alerta o emergencia un $drought_spain_es
de sus años. Convención: la probabilidad de aviso de cada turno es esa proporción, pero un turno no es un año; con la espera y
el castigo, una civilización en la media de España recibe una sequía cada $drought_every_lo_es a $drought_every_hi_es
turnos. Cada terreno lleva la media de las casillas españolas de ese terreno y las casillas sin unidad estatal la de
España; una sequía a la vez.

| Terreno | Casillas españolas | Años con alerta (por mil) |
|---|---|---|
$drought_rows_es

Sin desaladora en reserva hay una cuarta salida, sacar el santo en rogativa: cuesta cultura
($drought_rogation_cost_1_es, $drought_rogation_cost_2_es o $drought_rogation_cost_3_es según la era, por la velocidad
de la partida), que sale de la guardada para la próxima política. Cuando llega la sequía, llueve a tiempo un
$drought_rain_es % de las veces y no hay castigo; si no llueve, es como haber esperado. Dato: la base de datos INPRO
(Domínguez-Castro y otros, de la Universidad de Zaragoza, el CSIC y otros centros; Scientific Data, 2021, doi 10.1038/s41597-021-00952-5; datos CC0)
reúne $rogation_records_es registros de rogativas por lluvia en $rogation_places_es lugares de España, de
$rogation_from_es a $rogation_to_es; cuántos tiene cada lugar depende de qué archivos se han estudiado. Convención: el
precio y la probabilidad de lluvia son del juego, porque INPRO dice cuándo se hicieron las rogativas, no si llovió
después.

| Lugar | Provincia | Registros |
|---|---|---|
$rogation_rows_es

### Desembarco en la costa

Solo $raids_places_es, desde la Edad Media hasta la Edad Industrial: cada $raids_check_es turnos pueden desembarcar
corsarios en una civilización con alguna ciudad en la costa, más probable cuanto más costa tiene. Con al menos una
$raids_tower_es por cada ciudad de la costa ($raids_tech_es, +$raids_culture_es de cultura, solo en tierra junto a la
costa y solo para esas comunidades), el aviso llega a tiempo y la costa pierde la cosecha (−$raids_food_es % de comida durante $raids_food_turns_es
turnos); sin ellas, pagas $raids_cost_es de oro o cada ciudad de la costa pierde $raids_pop_es de población. Dato
(Wikidata, CC0, $raids_date_es): $raids_towers_es torres de vigilancia a $raids_km_es km o menos del mar, el
$raids_bic_es Bien de Interés Cultural, a una mediana de $raids_spacing_es km de la más cercana, el $raids_med_es en
esas comunidades; y $raids_sacks_es saqueos de corsarios de $raids_first_year_es a $raids_last_year_es, una muestra
que solo da las palabras del aviso. Convención: $raids_per_turn_es desembarcos por turno en toda la costa
mediterránea, repartidos entre sus $raids_m_es casillas de costa, en $raids_bands_es tramos de un 1 %; el rescate, la
comida, la población, la tecnología y la cultura de la torre. El mapa no pone torres en las casillas.
### Apagón

Desde la Electricidad, una civilización mayor puede recibir el aviso de que la red pide revisión: programar el corte
($cortes_cost_es de oro, el precio de las brigadas en la Era Industrial) o dejarlo para más adelante (el apagón llega
$cortes_turns_es turnos después, −$cortes_penalty_es % de producción durante $cortes_penalty_turns_es turnos). Dato: el
TIEPI de las averías propias de la red del Ministerio para la Transición Ecológica (GECOS), sin fuerza mayor, terceros
ni fallos de transporte y generación, media de $cortes_from_es a
$cortes_to_es de las provincias de cada comunidad, cada una según su potencia instalada; España, $cortes_spain_es horas al
año. Convención: la probabilidad de aviso es $cortes_base_es % por el tiempo de la comunidad frente al de España, entre
$cortes_low_es % y $cortes_high_es %; las demás civilizaciones, $cortes_base_es %; un apagón a la vez.

| Comunidad | Horas al año | Frente a España | Aviso por turno (%) |
|---|---|---|---|
$cortes_rows_es

### Huelga

Desde la Era Industrial, los sindicatos pueden convocar una huelga: negociar ($strike_cost_es de oro a velocidad normal, el precio
de las brigadas en la Era Industrial) o no ceder (−$strike_penalty_es % de producción durante $strike_turns_es turnos). Dato:
las jornadas de huelga al año por cada mil asalariados del Ministerio de Trabajo y Economía Social, sumadas por
comunidad de $strike_from_es a $strike_to_es; España, $strike_spain_es. Cada trabajador cuenta en la provincia de la cuenta de
cotización de su empresa, y las huelgas generales cuentan. Convención: la probabilidad es $strike_base_es % por la cifra
de la comunidad frente a la de España, entre $strike_low_es % y $strike_high_es %; las demás civilizaciones,
$strike_base_es %; una huelga a la vez.

| Comunidad | Jornadas al año por mil asalariados | Frente a España | Huelga por turno (%) |
|---|---|---|---|
$strike_rows_es

### Terremoto

Cada $quake_every_es turnos puede temblar la tierra: reconstruir deprisa (el precio de las brigadas en tu era, a velocidad normal, y
−$quake_fast_es % de producción durante $quake_fast_turns_es turnos) o con lo que hay (−$quake_slow_es % durante
$quake_slow_turns_es turnos). El castigo no llega a las ciudades con $quake_building_es, un edificio del mod que pide
$quake_tech_es. Dato: la aceleración máxima del suelo del mapa de peligrosidad sísmica del IGN (2016, periodo de retorno
de 475 años), media de los hexágonos de cada comunidad; España, el $quake_spain_es % de la gravedad. Es la sacudida que
puede llegar, no cuántos terremotos hay. Convención: la probabilidad de cada comprobación es $quake_base_es % por la
cifra de la comunidad frente a la de España, hasta $quake_high_es %; las demás civilizaciones, $quake_base_es %; un
castigo a la vez.

| Comunidad | Aceleración (% de g) | Frente a España | Terremoto por comprobación (%) |
|---|---|---|---|
$quake_rows_es

### Temporal en la costa

Una civilización con ciudades en la costa puede sufrir un temporal: sus ciudades de la costa sin $storm_harbor_es
tienen −$storm_penalty_es % de oro durante $storm_turns_es turnos. Dato: los días al año con aviso naranja o rojo por
fenómenos costeros de AEMET (Meteoalerta) en las $storm_zones_es zonas de costa, media de $storm_from_es a $storm_to_es,
y la media de las zonas de cada comunidad; la zona media de España, $storm_spain_es días. Son avisos emitidos, no
temporales observados, y cada zona tiene sus umbrales. Convención: la probabilidad es $storm_base_es % por la cifra de la
comunidad frente a la de España, entre $storm_low_es % y $storm_high_es %; sin costa, ninguna; las demás civilizaciones, $storm_base_es %.

| Comunidad | Días al año | Frente a España | Temporal por turno (%) |
|---|---|---|---|
$storm_rows_es

### Viento y sol

El $wind_resource_es ($wind_tech_es) está en las casillas cuyo viento medio a 100 m llega a $wind_times_es veces el de
España ($wind_cutoff_es m/s, Global Wind Atlas 4.0), y el $sun_resource_es ($sun_tech_es, de la Era Atómica), en las que llegan a
$sun_times_es veces su irradiación solar ($sun_cutoff_es kWh/m² al año, PVGIS 5.3). Se quedan sin él las casillas con
el $renew_zoned_es % o más de su tierra en la sensibilidad ambiental máxima de la zonificación del Ministerio para la
Transición Ecológica, que es orientativa: $wind_dropped_es de $wind_above_es para el viento y $sun_dropped_es de
$sun_above_es para el sol. Lo tienen $wind_tiles_es y $sun_tiles_es casillas. Un $wind_farm_es o un $sun_farm_es da
+$renew_production_es de producción. El corte, la regla, las tecnologías y la producción son convención.

### Balnearios

Las $spa_resource_es, un lujo del mod, están donde los $spa_n_es balnearios del programa de termalismo del Imserso
($spa_boe_es), que no son todos los de España; quedan $spa_placed_es casillas. Un $spa_improvement_es ($spa_tech_es)
da +$spa_culture_es de cultura. La tecnología y la cultura son convención.

### Grandes personajes

Un gran científico, ingeniero, artista, comerciante, profeta o general lleva el nombre de alguien nacido en lo que hoy es su
comunidad si la comunidad tiene lista propia en ese grupo, y si no, de alguien nacido en España, de los $gp_names_es nombres que entran de la lente «Grandes personajes» (Wikidata, $gp_date_es). Científicos:
ciencia, medicina y filosofía; ingenieros: inventores, ingenieros y arquitectos; artistas: pintores, escultores,
escritores y músicos; comerciantes: empresarios y comerciantes; profetas: santos y beatos; generales: militares. Un premio Nobel va por su
premio: Literatura con los artistas; Física, Química y Medicina con los científicos. Un nombre va con una comunidad solo
si Wikidata pone en ella todos los lugares de nacimiento de la persona; si no, solo en la lista de España. Convención: solo personas fallecidas y con $gp_sitelinks_es enlaces o más en Wikidata (sitelinks), la misma vara para
todos; un rey, un rebelde o un conquistador va por su primera otra categoría con grupo; una comunidad tiene lista propia con $gp_min_es nombres o más en un grupo; las demás, Ceuta, Melilla y
el resto de civilizaciones toman la de España. El mod cambia las listas de Unciv de esos seis grupos, también para
las civilizaciones que no son españolas; los almirantes conservan los nombres de Unciv. Con asterisco,
lista propia:

| Comunidad | Científicos | Ingenieros | Artistas | Comerciantes | Santos y beatos | Militares |
|---|---|---|---|---|---|---|
$gp_rows_es

### Cañadas reales

Empiezan con camino las casillas con $canadas_min_km_es km o más de los quince itinerarios de la Red Nacional de Vías
Pecuarias: las once cañadas reales y cuatro grupos de cordeles, cabañeras y camins ramaders. Son $canadas_tiles_es
casillas. Cubren el $canadas_pct_es % de la tierra española, y casi todas forman una sola red. Dato: por dónde van
(MITECO, Red General de Vías Pecuarias de 2024, con los itinerarios del Real Decreto 925/2026). Convención: un pasto con
camino da +1 de comida. Los caminos no cuestan oro hasta que descubres la Rueda; desde entonces cuestan la mitad de lo
normal, y un obrero puede quitar los que no quieras pagar. El mapa sin el mod no trae estos caminos.

### Calzadas romanas

También empiezan con camino las casillas con $calzadas_min_km_es km o más de una calzada principal de Hispania. Son
$calzadas_tiles_es casillas, $calzadas_new_es de ellas sin cañada; con las cañadas, el $calzadas_roads_pct_es % de la
tierra española tiene camino. Dato: por dónde van (Pau de Soto, «Roman roads from Hispania», atlas Itiner-e, Zenodo
2024, doi:10.5281/zenodo.14254118, CC BY 4.0, con las líneas pasadas a las casillas). Convención: desde la Edad Clásica
cada ciudad unida a la capital cobra 1 de oro más por la conexión, sea por calzada, cañada o puerto.

Cómo instalarlo y qué es dato real y qué es convención del juego: $url/$page

## English

Spain as a map for [Unciv](https://github.com/yairm210/Unciv), the open-source Civilization V, built from the
[$product]($url) map: coast, relief, rivers, land cover and resources from open data.

- $width × $height tiles $tile_km km across ($land_tiles land tiles, $national_land_tiles of them Spanish).
- Ruleset: Civ V - Gods & Kings, the default, plus Spain's $n_nations autonomous communities as civilizations, Ceuta
  and Melilla as city-states, three resources of its own (the Iberian pig, «Cerdo ibérico», olives and olive oil),
  an olive mill that turns olives into oil, $wonder_n_en Spanish wonders, the fire season event, two chains of events
  (after the fire, and the fiestas ladder) and roads on the royal drove roads. Tested in Unciv $release.
- Each community starts in its capital, with its flag, its most populous municipalities ($padron_year Padrón) as city
  names and an advantage on the resource it holds most of. Pick yours on your player's flag.
- Spies: the five names most given to the boys and to the girls born in the community in $spy_year (INE Vital
  Statistics of births), if you turn espionage on.
- $longevity_name, the community with the largest share of residents aged 85 and over among those 65 and over (INE
  Annual Population Census), also grows $growth% faster: a game convention.
- The communities whose residents aged 16 and over rate their life 7 to 10 more often than those of the rest of
  Spain, by a gap larger than the survey's margin (INE Living Conditions Survey, $wellbeing_year; Spain:
  $wellbeing_spain_en), get +$happiness happiness in every city, another game convention: $wellbeing_en.
- The communities whose residents apply for more patents and utility models per head than Spain as a whole (OEPM,
  $invention_years_en; Spain: $invention_spain_en per 100,000 residents), by a gap larger than chance would give
  (exact 95% Poisson interval), get $science% more science in every city, another game convention: $invention_en.
- Olives stand on $olive_tiles tiles of the $olive_comarcas agricultural comarcas with at least $olive_times times
  Spain's density of olive groves (Censo Agrario 2020, INE). A city with improved olives in its territory can build an olive mill (Calendar):
  it gives one olive oil, a luxury that is not on the map, and one more production on each olive tile. The mill's rules
  are a game convention; its Civilopedia gives what Spain's mills made in the $olive_campaign campaign (SIMO, Ministry
  of Agriculture).
- When you pick the map «$map_name» for a new game, Unciv turns this mod on by itself.

| Civilization | Starts in | Advantage | Start bias |
|---|---|---|---|
$nations_en

| Resource | Tiles | Source |
|---|---|---|
$rows_en

### Wonders

A city can build $wonder_n_en Spanish monuments as new wonders; the table adds the Alhambra. Data (Wikidata, CC0): each one's name, date and place.
Convention: the era comes from the date ($wonder_eras_en); cost, technology and effects are those of a Civilization V
wonder of that era and of the same kind (cost at Standard speed); the community where the monument stands builds it
$wonder_pct_en% faster. The Mosque-Cathedral, like the Great Mosque of Djenne, can only be built in a game with
religion. The Alhambra already ships with Unciv under that name: the mod leaves it as it is and only gives
Andalucía its $wonder_pct_en%. The AVE is left out: a high-speed line between several cities is not one city's
building.

| Wonder | Where | Date in Wikidata | Builds it $wonder_pct_en% faster | Model in Civ V | Era | Cost |
|---|---|---|---|---|---|---|
$wonder_rows_en

### Grain silo

A city with a $silo_requires_en can build a $silo_name_en, which needs $silo_tech_en. Data (FEGA): the State built
$silo_units_en silos and granaries to store its wheat, with room for $silo_tonnes_en tonnes. Convention: the effect
(the city keeps $silo_pct_en% of its food when it grows), the technology (from 1953 hopper wagon trains linked one
silo to another) and the cost ($silo_cost_en at Standard speed). The map puts no silos on its tiles: they would fall
on hundreds of them and each would bar a farm.

### Nursery school

A city with $nursery_tech_en can build a $nursery_name_en. Data (Ministry of Education, Vocational Training and
Sports): in Spain $nursery_share_en of children aged 0 to 2 attend a nursery school (school year $nursery_year_en);
only the centres the education administration authorises count, and a child in an unauthorised nursery or cared for
at home counts as not enrolled. Convention: the effect (the city grows
$nursery_pct_en% faster, as with the Fertility Rites pantheon), the technology (the $nursery_like_en's) and the cost
($nursery_cost_en at Standard speed). The data say nothing about nursery schools and births.
### Replant forest

A worker can “$replant_name_en” on $replant_terrains_en with no forest, with $replant_tech_en and in $replant_turns_en
turns; when the work ends the tile is forest again (in Unciv a felled forest never comes back). Data (Anuario de
Estadística Forestal, $replant_from_en-$replant_to_en): of $replant_split_en ha planted with the split,
$replant_second_en ($replant_second_pct_en) were second planting, where there was forest before (several communities
report all of theirs as one type); and plants that did not take, that year or earlier, were replaced on
$replant_marras_en ha of protective and productive planting. Not on desert or snow hills. Convention: the turns, the
technology and the forest being there when the work ends; felling that forest gives production like any other, and
the loop can be repeated.

### Laws of the Gaceta

A new policy branch, “$laws_branch_en”, beside Civilization V's, which do not change: it opens in the $laws_era_en
with $laws_opener_en culture in each civilization's capital, and completing it gives $laws_complete_en% more culture in
every city. Its $laws_n_en laws were published in the Gaceta de Madrid between $laws_first_en and $laws_last_en; none
needs another. Data (BOE, historical collection of the Gazeta, $laws_gazeta_from_en-$laws_gazeta_to_en, read on
$laws_retrieved_en): official title, Gaceta number and publication date; in force by the API of consolidated
legislation: $laws_in_force_en. A law outside the consolidated legislation is called neither in force nor repealed.
Convention: each law's effect (the Civilopedia's sentence says only what its official title says), the era (from the
year it was published, as the wonders: from $laws_later_from_en, the $laws_later_era_en), the culture of the opener and
of the completed branch, and the AI's priorities (Tradition's). The Provincial Division stacks with Tradition's opener
(borders at $laws_border_left_en% of the cost) and the Railways Act with Trade Unions (roads at $laws_road_left_en% of the
upkeep). The cultural victory needs, among other things, $laws_victory_en completed branches, and this one adds a
branch to choose from. The $laws_n_en laws are a selection, on themes the game already has; the rest of the Gaceta and
every law after $laws_last_en are left out. Basado en datos de la Agencia Estatal Boletín Oficial del Estado
(https://www.boe.es).

| Law | Effect in the game | Published | Era | BOE |
|---|---|---|---|---|
$law_rows_en

### Fire season

Every $fire_check_en turns, each major civilization may get a great fire on its land. It can send fire brigades (gold:
$fire_cost_1_en, $fire_cost_2_en or $fire_cost_3_en by era, times the game speed) or let it burn out
(-$fire_penalty_en% Production in all its cities for $fire_penalty_turns_en turns). Data: the $fire_n_en fires of
$fire_ha_en ha or more that EFFIS (Copernicus, CC BY 4.0) mapped in Spain from $fire_from_en to $fire_to_en, each
shared among the tiles it covered. Convention: a turn is one season, each season's fire lands on your territory with
the share of Spain you own (the sum of your tiles' weights over $fire_unit_en; all of Spain, one a season, against
about $fire_per_season_en in EFFIS), the check runs every $fire_check_en
turns, and the price and the penalty are the game's.

| Tile | Spanish tiles | Great fires per tile per season | Weight |
|---|---|---|---|
$fire_rows_en

### After the fire

The turn after each fire you can replant for timber or to hold the soil (gold: $aftermath_cost_1_en,
$aftermath_cost_2_en or $aftermath_cost_3_en by era, times the game speed; one planting pending at a time) or let the
land recover on its own. $aftermath_turns_en turns later the timber is worth $aftermath_return_en times what planting
costs, and the protective forest gives +$aftermath_happiness_en happiness in every city for $aftermath_turns_en turns.
Data: from $aftermath_from_en to $aftermath_to_en EFFIS mapped $aftermath_burnt_en ha burnt (fires of about 30 ha or
more on any land, and smaller ones from 2020) and the communities reported $aftermath_planted_en ha of protective and
productive planting (Spanish Ministry for the Ecological Transition, annual statistics of forestry projects, the
Anuario de Estadística Forestal by province, the latest file updated $aftermath_updated_en), $aftermath_per100_en for every 100 burnt, a comparison of totals and not
planting on burnt land; $aftermath_timber_en was for timber. The afforestation of farmland ($aftermath_farmland_en ha)
does not count. Convention: when it can pay and has no planting pending, the AI picks each option in that proportion
(recover $aftermath_ai_natural_en, timber $aftermath_ai_productive_en, soil $aftermath_ai_protective_en); the price,
the delays and the rewards are the game's.

| Year | Burnt (ha) | Planted (ha) | Timber (ha) | Protective (ha) | Provinces with a figure |
|---|---|---|---|---|---|
$aftermath_rows_en

A province with no figure in a year adds nothing and is not filled in. With no province with a figure: $aftermath_unreported_en. Without first and second planting apart:
$aftermath_no_split_en.

### The fiestas ladder

Every $fiesta_check_en turns, a major civilization with no declared fiesta can apply for the regional declaration
($fiesta_p1_en with 1 city, $fiesta_p4_en with 4, $fiesta_p10_en with 10; today's share of municipalities with a
declaration, used at each check, not a yearly rate). After $fiesta_wait_en turns as regional it
can apply for the national one (Orden ICT/851/2019, articles 2 and 4) and after $fiesta_wait_en as national for the
international one (articles 5 and 7); the Ministry rules the next turn (article 12), granting $fiesta_national_pct_en
and $fiesta_international_pct_en of the time. Each step gives culture in the capital. Data: the lists of the
autonomous communities and of the Secretaría de Estado de Turismo; $fiesta_without_en have declared no fiestas.
Convention: a city counts as a municipality, a turn is a year, the success comes from how many fiestas sit on each
step today (not an approval rate, which nobody publishes), and the gold and culture are the game's: each application
costs more the higher the step.

| Declaration | Gold (before the Medieval era / up to the Industrial era / from it on) | Culture a turn | Success |
|---|---|---|---|
$fiesta_rungs_en

| Data | How many | Source |
|---|---|---|
$fiesta_data_en

### Drought

Any turn, a major civilization can get the drought warning, and the drought arrives $drought_turns_en turns later:
raise a dam (the fire crews' price), commission a desalination plant (from the Industrial era and with a city on the
coast, $drought_plant_cost_en gold, covers this drought and the next) or wait (if it comes with nothing prepared,
−$drought_penalty_en% food for $drought_penalty_turns_en turns). Data: the drought and scarcity reports of the Ministry
for the Ecological Transition, $drought_years_en hydrological years ($drought_from_en to $drought_to_en); averaged over
the map's hexes, a unit is in alert or emergency in $drought_spain_en of its years. Convention: the chance of a
warning each turn is that share, but a turn is not a year; with the wait and the penalty, a civilization at Spain's
mean gets a drought every $drought_every_lo_en to $drought_every_hi_en turns. Each terrain takes the mean of Spain's
tiles of that terrain and tiles with no national unit Spain's mean; one drought at a time.

| Terrain | Spanish tiles | Years in alert (per mille) |
|---|---|---|
$drought_rows_en

With no desalination plant in reserve there is a fourth way out, carrying the saint out to pray for rain: it costs
culture ($drought_rogation_cost_1_en, $drought_rogation_cost_2_en or $drought_rogation_cost_3_en by era, times the game
speed), taken from what you are saving for your next policy. When the drought comes, rain arrives in time
$drought_rain_en% of the time and there is no penalty; if no rain comes, it is as if you had waited. Data: the INPRO
database (Domínguez-Castro and others, of the University of Zaragoza, the CSIC and other centres; Scientific Data, 2021, doi 10.1038/s41597-021-00952-5;
data CC0) gathers $rogation_records_en records of rogations for rain at $rogation_places_en places in Spain, from
$rogation_from_en to $rogation_to_en; how many a place has depends on which archives have been studied. Convention:
the price and the chance of rain are the game's, since INPRO records when the rogations were held, not whether it
rained after them.

| Place | Province | Records |
|---|---|---|
$rogation_rows_en

### Raiders on the coast

Only $raids_places_en, from the Medieval era until the Industrial era: every $raids_check_en turns corsairs may land
in a civilization with a coastal city, the likelier the more coast it holds. With at least one $raids_tower_en for
each coastal city ($raids_tech_en, +$raids_culture_en culture, only on land next to the coast and only for those
communities), the warning comes in
time and the coast loses its harvest (−$raids_food_en% food for $raids_food_turns_en turns); without them, you pay
$raids_cost_en gold or each coastal city loses $raids_pop_en population. Data (Wikidata, CC0, $raids_date_en):
$raids_towers_en watchtowers $raids_km_en km or less from the sea, $raids_bic_en of them Bienes de Interés Cultural,
a median $raids_spacing_en km from the nearest, $raids_med_en in those communities; and $raids_sacks_en corsair raids
from $raids_first_year_en to $raids_last_year_en, a sample that only gives the warning its words. Convention:
$raids_per_turn_en landings a turn over the whole Mediterranean shore, shared among its $raids_m_en coastal tiles, in
$raids_bands_en bands of 1%; the ransom, the food, the population, the tower's technology and culture. The map puts no
towers on its tiles.
### Blackout

From Electricity on, a major civilization can get the warning that the grid needs servicing: schedule the outage
($cortes_cost_en gold, the fire crews' price in the Industrial era) or leave it for later (the blackout comes
$cortes_turns_en turns later, −$cortes_penalty_en% production for $cortes_penalty_turns_en turns). Data: the TIEPI of
faults in the grid itself of the Ministry for the Ecological Transition (GECOS), without force majeure, third parties or
transmission and generation failures, $cortes_from_en to $cortes_to_en mean of each
community's provinces, each counted by its installed power; Spain, $cortes_spain_en hours a year. Convention: the chance
of a warning is $cortes_base_en% times the community's time against Spain's, between $cortes_low_en% and
$cortes_high_en%; every other civilization, $cortes_base_en%; one blackout at a time.

| Community | Hours a year | Against Spain | Warning a turn (%) |
|---|---|---|---|
$cortes_rows_en

### Strike

From the Industrial era on, the unions can call a strike: negotiate ($strike_cost_en gold at Standard speed, the fire
crews' price in the Industrial era) or hold firm (−$strike_penalty_en% production for $strike_turns_en turns). Data: the strike days
a year per thousand employees of the Ministry of Labour and Social Economy, added up by community from $strike_from_en to
$strike_to_en; Spain, $strike_spain_en. Each worker counts in the province of the employer's contribution account, and
general strikes count. Convention: the chance is $strike_base_en% times the community's figure against Spain's, between
$strike_low_en% and $strike_high_en%; every other civilization, $strike_base_en%; one strike at a time.

| Community | Days a year per thousand employees | Against Spain | Strike a turn (%) |
|---|---|---|---|
$strike_rows_en

### Earthquake

Every $quake_every_en turns the earth can shake: rebuild quickly (the fire crews' price of your era at Standard speed and
−$quake_fast_en% production for $quake_fast_turns_en turns) or with what you have (−$quake_slow_en% for
$quake_slow_turns_en turns). The penalty skips the cities with $quake_building_en, a building of the mod that needs
$quake_tech_en. Data: the peak ground acceleration of the IGN's seismic hazard map (2016, 475-year return period), mean
of each community's hexes; Spain, $quake_spain_en% of gravity. It is the shaking that can come, not how many earthquakes
there are. Convention: the chance at each check is $quake_base_en% times the community's figure against Spain's, up to
$quake_high_en%; every other civilization, $quake_base_en%; one penalty at a time.

| Community | Acceleration (% of g) | Against Spain | Earthquake a check (%) |
|---|---|---|---|
$quake_rows_en

### Storm on the coast

A civilization with coastal cities can get a storm: its coastal cities without a $storm_harbor_en get
−$storm_penalty_en% gold for $storm_turns_en turns. Data: the days a year with an orange or red AEMET warning for coastal
phenomena (Meteoalerta) in the $storm_zones_en coastal zones, $storm_from_en to $storm_to_en mean, and the mean of each
community's zones; Spain's mean zone, $storm_spain_en days. These are warnings issued, not storms observed, and every
zone has its own thresholds. Convention: the chance is $storm_base_en% times the community's figure against Spain's,
between $storm_low_en% and $storm_high_en%; none without a coast; every other civilization, $storm_base_en%.

| Community | Days a year | Against Spain | Storm a turn (%) |
|---|---|---|---|
$storm_rows_en

### Wind and sun

The $wind_resource_en ($wind_tech_en) is on the tiles whose mean wind at 100 m reaches $wind_times_en times Spain's
($wind_cutoff_en m/s, Global Wind Atlas 4.0), and the $sun_resource_en ($sun_tech_en, of the Atomic era) on those that reach $sun_times_en
times its solar irradiation ($sun_cutoff_en kWh/m² a year, PVGIS 5.3). Tiles with $renew_zoned_en% or more of their land
in the highest environmental sensitivity of the Ministry for the Ecological Transition's zoning, which is guidance only,
go without: $wind_dropped_en of $wind_above_en for the wind and $sun_dropped_en of $sun_above_en for the sun.
$wind_tiles_en and $sun_tiles_en tiles have them. A $wind_farm_en or a $sun_farm_en gives +$renew_production_en
production. The cut-off, the rule, the technologies and the production are convention.

### Spas

$spa_resource_en, a luxury of the mod, are where the $spa_n_en spas of the Imserso Thermal Programme are ($spa_boe_en),
which are not every spa in Spain; $spa_placed_en tiles have it. A $spa_improvement_en ($spa_tech_en) gives
+$spa_culture_en culture. The technology and the culture are convention.

### Great people

A Great Scientist, Engineer, Artist, Merchant, Prophet or General takes the name of someone born in what is now its community
when the community has a list of its own in that group, and of someone born in Spain otherwise, out of the $gp_names_en names that get in from the lens "Great people" (Wikidata, $gp_date_en). Scientists: science,
medicine and philosophy; engineers: inventors, engineers and architects; artists: painters, sculptors, writers and
musicians; merchants: business people and merchants; prophets: saints and blessed; generals: soldiers. A Nobel laureate goes by the
prize: Literature with the artists; Physics, Chemistry and Medicine with the scientists. A name goes with a community
only when Wikidata puts every birthplace of the person in it; otherwise only in Spain's list. Convention: only people who have died and with $gp_sitelinks_en or more sitelinks in Wikidata, the same cut for
everybody; a monarch, rebel or conquistador goes by their first other category with a group; a community has a list of its own with $gp_min_en or more names in a group; the other communities,
Ceuta, Melilla and every other civilization take Spain's. The mod replaces Unciv's lists of those six groups, for
civilizations that are not Spanish too; admirals keep Unciv's names. With an asterisk, a list of
its own:

| Community | Scientists | Engineers | Artists | Merchants | Saints and blessed | Soldiers |
|---|---|---|---|---|---|---|
$gp_rows_en

### Royal drove roads

The tiles with $canadas_min_km_en km or more of the fifteen itineraries of the Red Nacional de Vías Pecuarias start with
a road: the eleven cañadas reales and four groups of cordeles, cabañeras and camins ramaders. They are $canadas_tiles_en
tiles. They cover $canadas_pct_en% of Spain's land, and nearly all of them make one network. Data: where they run
(MITECO, Red General de Vías Pecuarias, 2024, with the itineraries of Royal Decree 925/2026). Convention: a Pasture with
a road gives +1 Food. Roads cost no gold until you discover The Wheel; from then on they cost half the usual, and a
Worker can remove the ones you do not want to pay for. The map without the mod carries none of these roads.

### Roman roads

The tiles with $calzadas_min_km_en km or more of a main road of Hispania start with a road too. They are
$calzadas_tiles_en tiles, $calzadas_new_en of them off the drove roads; with the drove roads, $calzadas_roads_pct_en% of
Spain's land has a road. Data: where they run (Pau de Soto, "Roman roads from Hispania", Itiner-e atlas, Zenodo 2024,
doi:10.5281/zenodo.14254118, CC BY 4.0, the lines moved onto the tiles). Convention: from the Classical era each city
connected to the capital earns 1 more Gold for the connection, by Roman road, drove road or harbour.

How to install it, and what is real data and what is game convention: $url/$page_en

Licence: CC BY 4.0 (see LICENSE).
