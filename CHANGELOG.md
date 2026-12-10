# Changelog

Cambios de spainciv sobre usaciv de Andrej Karpathy (tag `upstream-2026-11-26`). Lo más reciente, arriba. Las
decisiones están en `DECISIONS.md`; lo pendiente, en `ROADMAP.md`.

## Sin publicar

### Añadido
- **Tu España.** El Diario empieza con un resumen: provincias del álbum, comunidades completas, la etapa del Camino, la tierra descubierta, días jugados, días seguidos jugando, cuántos de los últimos siete, la mejor racha acertando y la del nivel 2. Debajo, los días de esta semana que te perdiste, para jugarlos como reto. No guarda nada nuevo: lo lee del juego, el diario, el álbum, el Camino y la niebla (A450, E730).
- **Retos de días anteriores.** `#juego=d7` juega el hexágono del día 7 si ya pasó, con una línea que dice qué día era y un botón para volver al de hoy. No cuenta para las rachas, el nivel, el álbum, el Camino ni el diario. Lo que compartes de una partida lleva su día en el enlace, así que un enlace viejo abre esa partida y no la de hoy (A451, E731).
- **Metas cercanas.** El álbum dice qué comunidad tienes más cerca de completar, cuántas provincias le faltan y si la próxima puede salir en el próximo mes, en los próximos meses o dentro de más de un año, sin nombrarla ni decir el día, así que no deja adivinar el hexágono de mañana (E761, E763). En el nivel 2, el final dice cuántos días seguidos llevas acertando en ese nivel y tu mejor racha en él, y la imagen del resultado lleva un marco propio (A452, E732, E733).
- **Lo explorado se guarda aunque no veas la niebla.** Los intentos del hexágono y del encargo, los territorios de «Tres ciudades» y las expediciones despejan «España por descubrir» también con el interruptor apagado; el interruptor solo enseña u oculta la niebla (A453).
- **«Más» en la barra de arriba del móvil.** Los botones que se salían de la pantalla (los juegos, Compartir, Ayuda, el Almanaque, el idioma) van en una lista tras «Más», con su nombre cada uno. Esc la cierra y el foco vuelve a «Más» (E736).
- **Etiquetas cortas en la barra de abajo del móvil.** Cada lente de nombre largo tiene una de 10 caracteres o menos («Densidad», «IRPF», «Paro»), y ninguna etiqueta se parte con guion ni acaba en «…»: la palabra que no cabe baja de letra. El nombre entero sigue para los lectores de pantalla (E737).
- **Palabras llanas bajo los nombres técnicos.** En el selector de lentes, el IRPF, el periodo medio de pago (PMP), los cortes de luz (TIEPI), CORINE, los BIC, el valor catastral y los contaminantes por su fórmula llevan debajo una línea que dice qué son, y el buscador también la lee (E738).
- **Unidades en la barra de arriba.** El título de cada cifra dice en qué va: personas ocupadas, euros, % de la población activa o, en Ciencia, personal en I+D a jornada completa equivalente (E739).
- **Glosario en el Almanaque.** Su primera entrada explica qué es un hub de aeropuerto y cita la regla con que el mapa clasifica los de AENA (A455).
- **«Por dónde empezar» explica el mapa.** Dos líneas dicen qué hacen las lentes y el panel, y la puerta del juego cuenta cómo se juega (E327).
- **Buscar tu pueblo.** El buscador de arriba encuentra los 8132 municipios, sin tildes y por cualquiera de sus dos nombres; al elegir uno, el mapa va a su hexágono y lo marca. La lista de municipios se descarga al teclear la primera letra, no al abrir el mapa (A460).
- **Un emblema de España.** La estrella de usaciv deja paso a un hexágono con la silueta de la España peninsular, sacada de los hexágonos del propio mapa: es el icono de la pestaña y del móvil, el emblema de la barra superior, el de la imagen de compartir y el de la tarjeta para redes. El mapa de EE. UU. conserva la estrella (A461).
- **Cada lente se comparte con su nombre.** Con una lente puesta, «Copiar enlace» da `/lente/<id>` (`/lens/<id>` con el mapa en inglés), y la vista previa en WhatsApp o X dice qué lente es y qué cuenta, en el idioma del mapa, en vez de la tarjeta genérica (A462, A463).
- **Los enlaces del juego se presentan como juego.** Lo que compartes desde el juego enlaza a `/juego`, una página cuya vista previa dice que son los juegos del día y que abre el juego del enlace (A436).
- **Copiar mi día.** Con dos o tres juegos del día acabados, el final de cada uno copia un texto con una línea por juego y el enlace, sin nombrar ningún sitio (A435).
- **Un punto en «Juego».** Si ya has jugado algún día y el hexágono de hoy sigue sin acabar, el botón «Juego» lleva un punto, y su título dice cuántos días seguidos llevas acertando (A434).
- **Cuánto falta para el siguiente.** El final de cada juego del día dice cuánto falta para medianoche, cuando salen los nuevos, y se actualiza mientras el juego está abierto (A433).
- **Lo que te queda hoy.** Al acabar el hexágono, el encargo o la partida del día de «Tres ciudades», el final dice cuáles de los otros dos siguen sin jugar y lleva a ellos; la pestaña de cada juego acabado hoy lleva una ✓ (A432).
- **Llevar mi progreso.** El Diario tiene un pliegue para descargar en un fichero todo lo que el sitio guarda en este navegador (el juego, el diario, el álbum, el Camino, las expediciones y lo descubierto del mapa) y abrirlo en otro navegador o en otro móvil. La primera victoria de cada visita pide al navegador que no borre ese almacenamiento al hacer sitio (A431).
- **Buscadores y enlaces compartidos.** El sitio publica `robots.txt` y `sitemap.xml` (el mapa y las páginas de Unciv
  y «Agentes» en los dos idiomas), y la portada lleva un bloque JSON-LD de schema.org que dice qué es y en qué se
  basa. Las páginas «Jugar en Unciv» y «Agentes», en los dos idiomas, tienen tarjeta para redes, con la imagen del
  mapa, y enlazan su versión en el otro idioma con hreflang.
- **El mapa, con teclado.** El mapa recibe el foco con el tabulador: las flechas mueven un hexágono marcado, su
  recuadro sale como al pasar el ratón y el lector de pantalla lo lee, e Intro o la barra espaciadora hacen lo mismo
  que un clic ahí (abrir la provincia o la ciudad, o la acción de un juego). Tras un clic en el mapa, las flechas lo
  siguen desplazando, sin hexágono marcado ni recuadro alrededor. La página tiene un título h1 y una zona
  principal para los lectores de pantalla, sin dibujarlos, y la barra de arriba deja de ser una parada del tabulador.
  La página de EE. UU. no cambia.
- **Buscar una lente.** El selector de lentes tiene arriba un buscador y una fila con los grupos. El buscador deja las
  lentes cuyo nombre o descripción tiene una palabra que empieza por lo escrito («paro» deja «Paro registrado», no
  «Amparo»); un grupo pulsado lleva a sus lentes. Con ratón, el cursor se pone en el buscador al abrir el selector, y
  L lo vuelve a llevar allí; Abajo pasa a la primera lente y Enter la elige. Es un ajuste de la página
  (`lens_filter`): el mapa de EE. UU. no cambia.
- **Voto por candidatura: el centro y el tooltip.** El centro (UCD, CDS, Ciudadanos, UPyD) queda como cuarto bloque, junto a izquierda, derecha y nacionalistas y regionalistas (E610). El panel deja de decir «Cargando» cuando llega el mapa de una elección, y el tooltip ya no repite el partido en listas como «PSE-EE (PSOE)» o «SUMAR - ECP». La vista de los bloques por familia europea, que se probó en esta tanda, no sale: David la descartó (E611).
- **Seis mecánicas nuevas en el mod de Unciv.** Tres avisos cuya probabilidad sigue la cifra de cada comunidad frente a la de España: una huelga desde la Era Industrial (jornadas de huelga por asalariado del Ministerio de Trabajo, 2019-2025; negociar cuesta oro y no ceder, producción), un terremoto cada cinco turnos (la aceleración del suelo del IGN; la «Construcción sismorresistente», un edificio nuevo, libra a la ciudad del castigo) y un temporal en la costa (días con aviso costero naranja o rojo de AEMET, 2019-2025; el Puerto libra a la ciudad). Y dos en el mapa, colocadas las últimas en casillas libres: el recurso eólico y el solar, en las casillas que llegan a 1,25 y 1,10 veces el viento y la irradiación media de España y no tienen la mitad de su tierra en la sensibilidad ambiental máxima de MITECO, con su parque eólico y su huerto solar; y las aguas de balneario, un lujo donde están los 76 balnearios del programa del Imserso, con su balneario. Y los grandes personajes llevan nombres de su tierra: un gran científico, ingeniero, artista, comerciante, profeta o general de Andalucía se llama como alguien nacido en lo que hoy es Andalucía cuando la comunidad tiene lista propia en ese grupo (10 nombres o más, 20 listas), y como alguien nacido en España si no; salen de los fallecidos de la lente «Grandes personajes» (Wikidata) con 15 enlaces o más a otras wikis, el mismo corte para todos, sin vetar ninguna categoría: los militares son generales, y un rey, un rebelde o un conquistador va por su otra categoría; la comunidad sale de la cadena administrativa del lugar de nacimiento en Wikidata; los profetas, solo santos y beatos. La lista de España sustituye a la de Unciv en esos seis grupos; los almirantes conservan los de Unciv. El temporal en la costa tiene al menos un 1 % por turno en toda comunidad con costa, y la página lleva un índice de sus secciones. La página «Jugar en Unciv» y el README dicen en cada una qué es dato y qué es convención, con una tabla por comunidad (A310-A315).
- **Niveles en «Adivina el hexágono».** Quien acierta tres días seguidos juega al día siguiente en el nivel 2: cinco intentos en vez de seis, el mapa sin relieve y la segunda pista sin él hasta que acaba la partida, y la última pista solo se abre comprándola. Un fallo o un día sin acertar devuelve al nivel 1. El hexágono y las pistas son los mismos para todos; el nivel sale en el panel, en el texto para compartir, en la imagen y en el diario. Los umbrales son reglas del juego y el panel lo dice (A340, E650, E651).
- **Los consejeros se acuerdan.** Al abrir un panel de consejero, la franja de voces puede empezar con un recuerdo de tu diario de a bordo de los últimos siete días, encima de la primera frase y con la etiqueta «Se acuerda de tu diario de a bordo». Primero lo suyo (un encargo que pidió, una partida de «Tres ciudades» que le entregaste), si no lo último con sitio (el hexágono del día, un encargo cumplido, una ciudad fundada), y si no, cuántos días llevas sin abrir su panel, a partir de siete. Del sitio añade una cifra redonda de la lente de su ministerio (el regadío de la comarca, la densidad, la renta, los estudios superiores, los BIC, los castillos, la irradiación, las afiliaciones; el Explorador, el río, el mar o la altura; Comercio no dice cifra: su única medida por hexágono, los camiones de la lente de tráfico, pide cargar un fichero grande y falta en tres comunidades), y si el ministerio tiene una frase sobre ese sitio, la franja abre en ella. «Fuente y contexto» da la cifra exacta, la de España, la fuente, la fecha del diario y un botón que enseña el sitio en el mapa. El diario apunta además la partida del día de «Tres ciudades», con su línea y sus cifras exactas. Todo queda en este navegador (A343-A345, E653-E655).
- **Rango de las ciudades en «Tres ciudades».** Cada ciudad tiene rango de aldea, villa, ciudad o urbe según los vecinos de su territorio ese año, con los cortes del artículo 26.1 de la Ley 7/1985 de Bases del Régimen Local (más de 5000, 20.000 y 50.000 habitantes), en la redacción de la Ley 27/2013 y leídos del texto consolidado del BOE. Cada rango suma los servicios que la ley exige a un municipio de ese tamaño. La ficha de la ciudad dice su rango, lo que suma, su último cambio de rango y cuántos vecinos le faltan para el siguiente, y el plegable de cifras exactas cita el párrafo de la ley. En el mapa, el tooltip de un hexágono del borde que sube de rango a la ciudad lo dice, y la vista previa también; un sitio conocido dice con qué rango nacería. El registro anota cada subida y cada bajada, y el texto para compartir cuenta los ascensos. El rango no suma puntos, porque los vecinos ya puntúan: los códigos siguen en `P2` (A346-A348, E656-E658, F282).
- **Los oficios de tu ciudad, en «Tres ciudades».** El censo de 2024 por ocupación (INE, tablas 69991 y 69959) dice en
  qué trabajan los vecinos de cada hexágono: profesionales y técnicos, artesanos y operarios, campo y pesca, servicios y
  ventas, y dirección, oficina y ocupaciones elementales. Una ciudad con una proporción de profesionales y técnicos mayor
  que la de España suma un 10 % más de su Ciencia; con la de artesanos y operarios, de su Producción; con la de campo
  y pesca, de su Comida. Es una regla del juego y va aparte, en la columna 🧰 Oficios. La vista previa y la tarjeta de la
  ciudad dibujan la barra de los cinco oficios con una frase, y la leyenda da los tres que puntúan junto a la cuota de
  España; las cifras del borde incluyen lo que ganaría o perdería la ciudad, y un hexágono que la deja
  por debajo de España lo dice con su nueva cuota (si resta puntos, con el signo menos y «Restaría…»). El registro cuenta los oficios que gana o pierde
  cada ciudad y «Cifras exactas y fuentes» da cada grupo frente a España. Los municipios de menos de 500 habitantes,
  sin dato del INE, reciben su parte del resto de la provincia: el chip y la barra lo marcan como «estimado» y, cuando
  es más de la mitad, la frase dice que sale del resto de la provincia. Los códigos pasan a `P3`; uno
  `P2` se juega otra vez con las reglas de hoy y avisa. `partida.json` crece de 408 a 528 kB (de 162 a 209 kB con gzip)
  (A349-A351, E659-E661, F283).
- **Habitantes: 1900 y hoy, y «Tres ciudades en 1900».** Una lente nueva, tras la densidad, dice cuántas personas viven hoy en cada hexágono por cada una que vivía allí en 1900: el censo de 1900 de cada municipio tal como era, llevado a los de hoy por sus fusiones, segregaciones y absorciones, frente al Padrón de 2025. España tiene 2,6 veces la gente de 1900. Cada línea del recuadro da una unidad con sus dos cifras y nombra los municipios que junta. En «Tres ciudades», «Jugar en 1900» abre un escenario con las mismas reglas cuyos diez turnos son los censos de 1900 a 1991: solo puntúan los habitantes, y el objetivo, una regla del juego, es crecer más que España. No cuenta en las estadísticas del día. «Adivina el hexágono» añade a la pista 2 «Desde 1900» cuando hoy vive allí el doble de gente o la mitad. La fuente son 10.824 páginas del INE, cuyos municipios suman exactamente el total de cada provincia (A352-A354, E662-E664, F284).
- **Una vida.** Una pestaña nueva del juego sortea una vida en la provincia, el año de nacimiento (de 1975 a 2025) y el sexo que elijas, o con el sexo al azar: nombre, primera boda, hijos uno a uno y edad al morir, sacados de las tasas por edad que publica el INE (primo-nupcialidad, fecundidad por orden de nacimiento y tablas de mortalidad provinciales). Los pasos van en orden de año y cada uno trae una cifra del INE de ese año o la de su quinta calculada con las tasas del INE, y un desplegable con las cifras exactas y las tablas; pasado 2025 se usan las tasas de 2025 y cada cifra que las usa lo dice. La provincia se elige también en el mapa y un enlace vuelve a abrir la misma vida (`#juego=vida&vida=…`). Fuente nueva `ine_vida`, con comprobación de descargas cortadas y de que las tasas suman los indicadores del INE (A355-A357, E665-E667, F285).
- **Leyes de la Gaceta en Unciv.** El mod tiene una rama de políticas nueva, «Gaceta de Madrid», junto a las de Gods & Kings, que no cambian. Sus nueve políticas son leyes publicadas en la Gaceta de Madrid entre 1833 y 1916: la división provincial, el decreto de Mendizábal, pesos y medidas, ferrocarriles, instrucción pública, montes, aguas, el Código Civil y parques nacionales. La Civilopedia de cada una da la fecha de publicación y el título oficial del BOE, enlaza al texto publicado y, si la legislación consolidada del BOE la da en vigor (hoy solo el Código Civil), lo dice con la fecha de su texto consolidado. La era, el efecto de cada ley y las prioridades de la IA son convenciones del juego, y la página «Jugar en Unciv» y el README las separan de los datos (A358-A360, E668-E670, F286).
- **Calzadas romanas.** Un interruptor del menú Mapa (`#layers=…,calzadas`, apagado por defecto) dibuja las calzadas de Hispania del atlas Itiner-e (Pau de Soto, Zenodo 2024, CC BY 4.0) sobre los enlaces entre hexágonos, bajo cualquier lente: las principales en banda ancha, las secundarias en estrecha y las dos supuestas a rayas. Casi todas tienen el trazado aproximado y el recuadro lo dice, con el nombre de cada tramo como lo escribe el atlas (casi siempre los dos lugares que une), sus km en España, la autovía que va por ella y la referencia del atlas. Una autovía «va por aquí» cuando una de OpenStreetMap con número pasa a 1 km o menos, a su altura y en la misma dirección, durante 5 km seguidos con el mismo número: 2.692 de los 34.688 km. El pliegue da las cifras exactas, la regla, que la coincidencia sale en parte de cómo se dibujó el atlas y el crédito. En el mod de Unciv, las casillas con 5 km o más de calzada principal empiezan con camino (335, 179 sin cañada) y, desde la Edad Clásica, cada ciudad unida a la capital cobra 1 de oro más por la conexión (A361, E671-E673, F287).
- **Hermanados.** Una lente nueva en Gobierno pinta cuántos hermanamientos registra Wikidata para los municipios de
  cada hexágono, y su panel busca un pueblo y lista con quién está hermanado, por país y con el año del pacto cuando
  consta. Al elegir uno, el mapa dibuja una línea a cada pueblo español hermanado y a cada ciudad que cae dentro del
  mapa, y un rayo por país hacia el borde de la pantalla para las de fuera, con una etiqueta «Cuba · 3».
  Con la consulta del 4 de diciembre de 2026 son 1568 hermanamientos de 666 municipios, 173 entre dos municipios
  españoles; Francia va primera con 356. Cuenta lo que anote cualquiera de las dos fichas, quita los pactos que
  Wikidata da por terminados y cuenta una vez el pacto anotado en una ciudad y en su municipio; un sitio con dos países
  cuenta una vez, bajo un grupo con los dos, y todo socio del Sáhara Occidental (con la RASD o con Marruecos) va bajo
  «Sáhara Occidental». El pie avisa de que Wikidata
  mezcla hermanamientos oficiales con acuerdos de amistad o cooperación y de que faltan muchos pueblos (A370, A371,
  E680-E682, F290).
- **El médico que viene.** Una lente nueva en Vida diaria, tras Urgencias, dice si cada municipio tiene centro de salud, solo consultorio o ningún centro según el Catálogo de Centros de Atención Primaria 2026 del Ministerio de Sanidad. Un hexágono toma la categoría de la mayoría de sus residentes. La ficha de cada municipio con solo consultorio dice dónde está el centro de salud de su zona básica y a cuántos km en línea recta; al pasar el ratón o tocar un hexágono se dibuja esa línea, y el tooltip se aparta para no taparla. Tres de cada cuatro municipios (6.029 de 8.132) solo tienen consultorio y en ellos vive el 11,8 % de los residentes; la distancia mediana es de 9,2 km. El mapa corrige un centro que el catálogo pone en León y está en Soto y Amío (La Magdalena). El catálogo no trae horarios (A373-A375, E683-E685, F291).
- **Cómo creció tu pueblo.** Dos lentes nuevas en «Vida diaria», tras «Viviendas construidas antes de…». «Edificado en {año}» pinta en cada hexágono las hectáreas que cubren los edificios que hoy siguen en pie y ya estaban construidos ese año, con los mismos colores en todos los años; «Año en que se llegó a la mitad de lo edificado hoy», el año en que ya estaba en pie la mitad de lo que hoy hay. El panel tiene la serie de España año a año (vivienda debajo), deslizador de 1900 a 2025, pasos por año o década, reproducción, una frase con una cifra redonda («En 1975 ya estaba en pie más del 40 % de lo que hoy hay edificado»), las cifras exactas y los ocho hexágonos que más crecieron en el año o la década, cada uno con el nombre del municipio que tiene más suelo edificado dentro. Cada hexágono cubre unos 87 km², así que se ve más la comarca que el pueblo. Salen de 12,7 millones de edificios con año del Catastro y de los catastros de Navarra, Bizkaia, Álava y Gipuzkoa, sumados a hexágonos. No cuentan los embalses, parques eólicos y plantas solares del Catastro, los polígonos de más del doble de su superficie construida ni nada de más de 10 ha (pistas, campus, campos de golf y unas pocas fábricas enormes). Gipuzkoa solo fecha la mitad de sus edificios: sus hexágonos cuentan esa mitad y lo dicen, y como su catastro publica en CC BY-SA, `edificado.json` lleva esa licencia. Las notas dicen lo que el mapa no ve: lo derribado, que un edificio cuenta desde su parte más antigua, los años redondos (el 57 % de lo fechado entre 1901 y 1959 cae en un año acabado en cero), las reformas que cuentan como año de construcción y el retraso del registro. Enlace: `#lens=built_by&edificado=1965` (A376-A378, E686-E712, F292).
- **Turistas por vecino y Turistas del mes.** Dos lentes con los viajes turísticos de 2025 que el INE cuenta con teléfonos móviles, por municipio de destino principal: los de residentes en España que llegan de otra provincia y los de visitantes extranjeros. «Turistas por vecino», tras «Viviendas turísticas», da los viajes del año por vecino del Padrón y entra en expediciones, comparaciones y consejeros. «Turistas del mes» pinta un mes y una procedencia en una sola escala, y su panel es la cuarta página del mes compartido, tras fiestas, clima y bodas, con una cifra redonda por frase, los cinco municipios con más viajes por vecino y las cifras exactas en un pliegue; la leyenda de la lente anual lleva un botón a él. Los municipios con un paso de frontera o un área de servicio de autovía van marcados en la lista, porque quien pasa allí la única noche de su viaje cuenta como un viaje a ese municipio. Un viaje no es una persona, y el texto no dice cuánta gente hay en un sitio (A379-A381, E689-E691, F293).
- **Casas vacías y casas de poco uso.** Dos lentes en Vida diaria, junto a «Vivienda en propiedad», con la tabla del censo de 2021 que clasifica cada vivienda por la luz que gastó en 2020: la proporción de vacías según el INE (sin contrato o casi sin consumo; en España, 14,4 %) y la de muy bajo consumo o uso esporádico, de quince días a tres meses de uso (13,0 %). Por provincias, Ourense, Lugo, Ciudad Real y Segovia encabezan la primera, y Ávila, Soria y Teruel la segunda; por municipios, la segunda la encabezan Noja (69 %), Ezcaray y Biescas. Los municipios de menos de 1.000 habitantes llevan la cifra conjunta de su provincia, como la publica el INE. La nota dice que «vacía» no quiere decir en venta ni en ruinas, y la descripción dice que el INE cuenta como vacía la vivienda con contrato de luz comunitario y que el Observatorio Vasco de la Vivienda llama anómalas las tasas de las provincias de Lugo y Ourense. La segunda lente da una tarjeta de expedición y entra en los parecidos con las cifras provinciales del INE (A382, E692-E694, F294).
- **Radón en casa.** Una lente de riesgos pinta cada hexágono con la clase de potencial de radón del Consejo de
  Seguridad Nuclear (mapa de 2017): el nivel que pasa uno de cada diez edificios en planta baja o primera, en cinco
  clases de menos de 100 a más de 400 Bq/m³. El hexágono toma la clase que más área cubre en él; el tooltip da el
  reparto, que nunca suma más del 100 %, y todos los municipios del hexágono que el Código Técnico de la Edificación
  pone en zona I o II, una línea por zona, con la II marcada como de actuación prioritaria. La nota y la descripción
  dicen que es una estimación por zonas y no la medida de una casa, que se mide con un laboratorio acreditado. El
  fichero del CSN es una geodatabase de ArcGIS, que ahora leemos sin dependencias, y trae Canarias en un recuadro que
  se devuelve a su sitio. El mapa del CSN no tiene licencia abierta: su uso aquí está pendiente de confirmar (F295)
  (A385-A387, E695-E697, F295).
- **Saldo de empresas.** Una lente nueva en Prosperidad pinta cuántas empresas activas ha ganado o perdido cada municipio desde el 1 de enero de 2023, con el Directorio Central de Empresas del INE. Empieza en 2023 porque el INE avisa de que los años anteriores no se pueden comparar. Cada empresa cuenta donde tiene su sede, y es un saldo, no altas y bajas. Los municipios con 100 empresas o más en 2023 llevan su cifra; los demás van juntos en el resto de su provincia, porque en uno pequeño el cambio es sobre todo azar. El tooltip da las cifras exactas y los cuatro grupos de actividad que publica el INE, con el secreto estadístico dicho como tal. El consejero de Economía gana una sección «Empresas activas» con España por sectores y una tabla de provincias (A388, A389, E698-E700, F296).
- **Accidentes con animales.** Una lente del grupo Fauna, junto a «Jabalíes cazados», cuenta en cada hexágono los
  accidentes de tráfico con un animal implicado que la DGT registró en 2025, cada uno en su carretera y kilómetro gracias
  a los hitos kilométricos del IGN: 38.504 de 40.044 caen en el mapa. El panel filtra por animal (jabalí, corzo, ciervo,
  perro, otros silvestres y otros domésticos), mes y hora; las barras cuentan todos los accidentes, de España o de la
  provincia que elijas, y la lista de carreteras con más accidentes lleva a su hexágono. Cataluña y el País Vasco salen en gris
  porque la DGT no los publica. «Cazador y presa» enlaza con la lente (A391-A393, E701-E703, F297).
- **Muertes atribuidas al calor.** Una lente en el grupo de riesgos, detrás de los avisos de AEMET: las muertes por
  todas las causas que el modelo MoMo del ISCIII atribuye al calor en cada provincia, sumadas desde el 16 de mayo hasta
  el día elegido, por 100.000 habitantes, en los veranos de 2015 a 2026. Bajo los controles de fecha, una frase fija: es la
  estimación de un modelo, no un recuento de certificados de defunción. Lleva España hasta ese día, el control de días
  (◀ ▶ un día, RePág/AvPág otro verano, «Día a día»), la línea diaria de España o de la provincia que se elija en el
  mapa o en un selector alfabético, con los avisos naranjas y rojos de AEMET por calor debajo, los doce veranos de
  España, las cifras exactas y las notas. Ninguna lista ordena provincias; no entra en el juego, en Unciv ni en los
  consejeros. El panel de avisos enlaza aquí con el chip de calor puesto. Enlace: `#lens=calor&calor_dia=2022-07-19`.
  Licencia pendiente de David: MoMo no publica una y el aviso legal del ISCIII reserva la reproducción, así que la lente
  no sale en el sitio hasta que se decida. Mientras, el build no escribe `calor.json`, el Almanaque no lista la fuente y
  `package` rechaza un sitio que lo lleve; `MOMO_PREVIEW=1` lo construye en local (E704-E706, A394-A396, A400, F298).
- **Ruido de noche.** Una lente de Riesgos, tras las aguas de baño, pinta la parte de cada hexágono donde los mapas
  estratégicos de ruido de la 4.ª fase (SICA, MITECO) dan 55 dB o más de noche, el objetivo legal para las casas (RD
  1367/2007), sumando carreteras, tren, aviones e industria sin contar dos veces el mismo punto. Un hexágono sin mapa
  queda sin color, y el panel dice dónde falta: nueve aglomeraciones de la fase sin entregar, siete administraciones,
  25 municipios que tenían 100.000 habitantes o más en 2021 y cuatro que han pasado de esa cifra después. El tooltip y
  el panel dan la cifra oficial de personas de cada mapa, una por frase y sin sumarlas; las de Getafe y Torrejón de
  Ardoz, publicadas en centenas, van multiplicadas por cien (A397, A398, E707-E709, F299).
- **Agentes (MCP).** Un servidor MCP, `spainciv-mcp` (carpeta `mcp/`), deja que un agente de IA use el mapa con sus
  propias herramientas: consulta las lentes y el Padrón por hexágono, municipio, provincia, comunidad, área urbana o
  España, filtra, ordena y cruza datos (correlaciones, recta, atípicos, extremos) y da series por año, cada cifra con
  su fuente, su fecha, su licencia, las advertencias de la leyenda y cómo se calculó; rechaza ordenar por hexágonos un
  dato que la fuente da por provincia o comunidad. Juega «Adivina el hexágono» (el del día o con semilla) y «Tres
  ciudades» con los motores de la web, y juega Unciv con el mod en el mapa de España con el motor del propio Unciv
  5.0.4, en partidas a las que una persona puede unirse desde Unciv con el servidor local. Va por stdio (`npx
  spainciv-mcp`, sin publicar aún en npm) y, sin Unciv, como Worker de Cloudflare sin estado (sin desplegar). La
  página «Agentes» (`agentes.html`, `agents.html`) explica cómo conectarlo y enseña una sesión real (D18, D19,
  A401-A408, E713-E717).
- **Voto por candidatura.** Una cuarta lente en el panel de elecciones pinta la parte del voto que se llevó cada candidatura en cada hexágono, en las 16 generales de 1977 a 2023 y con la reproducción una a una. Un selector elige la candidatura (las que tienen al menos el 1 % del voto de España o el 10 % de alguna provincia), un bloque (izquierda, derecha, centro, nacionalistas y regionalistas) o el resto; la clasificación en bloques es del mapa, con una regla para todos, y el panel enlaza el criterio de cada partido (`bloques.csv`). La URL lleva la opción (`#lens=voto&partido=PSOE`). Las generales de julio de 2023 van ahora por sección censal: los resultados de cada mesa, sumados por sección del INE, se reparten entre los hexágonos que cubre cada sección, así que Madrid, Barcelona o Valencia ya no salen de un solo color (A290, A291, E590-E595, F250, F251).
- **El explorador de «Tres ciudades».** Las cifras de la partida enseñan solo lo que conoces: tus territorios, su frontera y lo que ha visto el explorador; de un sitio sin conocer solo ves el terreno, como en el tooltip. «Mandar al explorador», junto a «Fin del turno», descubre un hexágono un paso más allá de tu frontera (o donde podrías fundar, antes de la primera ciudad) y sus vecinos de tierra, y gasta el turno. Con una ciudad elegida, lo que vio cerca de ella lleva sus puntos más tenues. Medido en Aragón: explorar antes de fundar cuesta 568 puntos, y una estrategia que mira un paso más con todo conocido da 505 más que la que elige el mejor borde. El código pasa a `P2` y los enlaces `P1` siguen abriéndose (A200, E500-E502, F200).
- **Entorno en «Tres ciudades».** Cada hexágono de tus ciudades rinde un 10 % más de Comida, Producción, Ciencia y
  Cultura por cada cosa que tiene al lado: un río que dibuja el mapa a menos de 12 km, el mar o una maravilla tuya en
  el mismo hexágono o en uno vecino; como mucho, un 30 %. Es una regla del juego y se suma aparte, en la columna
  🏞️ Entorno: no cambia el censo ni los habitantes. La vista previa da la ficha con sus razones, las cifras del borde
  lo incluyen y el Almanaque dice el porcentaje. Es una capa ligera: premia los hexágonos del borde con agua o con una
  maravilla y casi nunca cambia dónde conviene fundar, porque las ciudades grandes ya tienen río y catedral o
  universidad. Solo cuentan los ríos que dibuja el mapa; el Miño, el Júcar o el Segura no. Los códigos pasan a `P2`; un
  `P1` se juega otra vez con las reglas de hoy y avisa. El entorno nombra el mismo río que «Adivina el hexágono», y el
  mapa escribe Záncara con tilde, Tajo en la raya y Garona en el Val d'Aran (A204-A206, E504-E506, F202).
- **La nota de «Tres ciudades».** Al acabar, la partida se compara con la mejor que encontró una búsqueda del propio
  juego con las mismas reglas: en la comunidad del día o, en la partida libre, en toda España. Una frase bajo el total
  da la proporción con una sola cifra redonda («Tu partida suma casi el 40 % de los puntos de la mejor que encontró
  el juego»); con más puntos dice que la supera y con los mismos que la iguala. Un pliegue enseña la tabla de esa
  partida, las cifras exactas, cómo se buscó y un botón que la dibuja rayada en el mapa, con sus tres fundaciones
  marcadas. Si es la comunidad de hoy y la partida de hoy no ha acabado, el pliegue no enseña sus ciudades, y un enlace
  a un día que aún no ha llegado no se abre. El texto para compartir y la tarjeta llevan la proporción, sin
  sitios. Las referencias están en `partida_mejor.json`, que se construye ejecutando en node la búsqueda del navegador
  (A208, A209, E508-E510, F204).
- **Que gobierne un consejero.** En «Tres ciudades», los cinco consejeros de la puntuación juegan cada uno a su manera: Territorio hacia los pueblos donde más parte de los vecinos trabaja en el campo y la pesca, Economía hacia donde más parte trabaja en la industria y la construcción, Conocimiento hacia donde hay más personal de I+D por habitante, Cultura hacia el patrimonio (la regla de siempre cuando no eliges) y Población hacia los habitantes. Con una ciudad fundada, un pliegue bajo la barra del turno entrega el resto de la partida a uno de ellos, que funda lo que falta y juega hasta 2025 de una vez; no se puede deshacer, la partida del día entregada no cuenta como victoria y el registro nombra cada hexágono que gana el consejero con una cifra de su medida. Al acabar tu partida, «Las partidas de los consejeros» enseña la partida de cada uno en la misma comunidad, con su total, sus ciudades, una frase con una cifra redonda y «Ver en el mapa», que la dibuja rayada. El texto para compartir añade `🧭 ganas a n de 5 consejeros` y quién gobernó. El código de partida sigue en `P1` (A212, A213, E512-E515).
- **El carácter de los consejeros.** Cada uno de los 49 personajes tiene un rasgo de diez (audaz, prudente, exigente, ahorrador, andariego, curioso, campero, nostálgico, sociable, inventivo), leído por nosotros en su ficha y apoyado en unas palabras copiadas de ella, que la página enseña. En «Encargo», el rasgo decide qué personaje de la consejería pide cada encargo de parte del cargo: una fila lo nombra sobre el encargo, un pliegue explica la regla, cómo se reparten los encargos y cuántos le tocan, y al terminar dice una frase. En «Tres ciudades», si el jugador eligió a mano al menos tres hexágonos y más de la mitad son patrimonio, vecinos o tierra sin ninguno de los dos, lo comenta un personaje de ese carácter. El rasgo sale también en «Fuente y contexto» de la franja de voces y en los comentarios de la fundación (A216, E516, E517, F208).
- **Recetario de «Tres ciudades».** Cada hexágono da los productos del campo en que destaca su comarca agraria (los
  que tiene, por hectárea de superficie agraria, al menos al triple que España según el Censo Agrario 2020, tres como
  mucho), y el mar en la costa. Con lo que juntan tus tres ciudades se descubren platos, dulces, quesos y bebidas
  españoles según los ingredientes que registra Wikidata; un nombre protegido, como el Queso Manchego, con un hexágono
  de su zona. Una primera ciudad descubre unas diez recetas y una partida unas pocas decenas, así que el recetario se
  llena en muchas partidas. La vista previa dice qué añade un hexágono y qué recetas completaría, primero las de su
  provincia; el registro lleva una línea por turno con las recetas nuevas; la sección bajo las ciudades lista lo que
  da tu tierra y las recetas a las que les falta un producto, con el hexágono más cercano que lo da; y «Tu recetario»
  guarda en el navegador lo que descubres en tus partidas, con «Fuera del recetario» para los platos cuyos
  ingredientes no casan con ningún producto. No suma puntos ni cambia el código de partida (A220-A223, A296, E520-E523,
  F210, F211).
- **Andar en agosto.** Una sección al final de la pestaña «Camino»: eliges etapa y hora de salida, de 5:00 a 12:00, y la andas de un tirón un día normal de agosto con una botella de litro y medio; la sección la enseña pueblo a pueblo, con dos medidores, agua y calor. Bebes más cuanto más calor hace y la botella se llena en cada fuente mapeada en OpenStreetMap a 250 m del trazado (sin campings ni áreas de descanso); si se acaba el agua, no llegas, y la sección dice cuánto anduviste y el último pueblo que pasaste. El calor es la curva diaria de Parton y Logan con la media de agosto 1991-2020 de la rejilla ROCIO de AEMET en cada hexágono y la salida y la puesta del sol del 15 de agosto. Trece de las 33 etapas se pierden a alguna hora y el selector las marca; la sección abre en la primera de ellas desde la siguiente etapa de la credencial. Guarda la salida más tardía que llegó y dice hasta qué hora se podía salir, o que se llega a cualquier hora del juego; en el mapa dibuja el trazado, sus fuentes y al caminante. Los pueblos y sus km salen de las tablas de la FEAACS (A224, A225, E524-E527, F212, F213).
- **Rogativa en la sequía de Unciv.** El aviso «Se acerca la sequía» tiene una salida más, «Sacar el santo en
  rogativa», cuando no queda una desaladora en reserva: cuesta cultura (10, 60 o 200 según la era, por la velocidad de
  la partida), que sale de la guardada para la próxima política. Cuando llega la sequía, «Llovió a tiempo» una de cada
  tres veces y las ciudades comen como siempre; si no, «No llovió» y el castigo es el de esperar. La Civilopedia, la
  página `jugar.html` y el README citan INPRO, la base de datos de rogativas por lluvia de Domínguez-Castro y otros
  (Universidad de Zaragoza, CSIC y otros centros; CC0): 2824 registros en 79 lugares de España, de 1333 a 1949, con un pliegue de los diez lugares con más. La
  probabilidad de lluvia y el precio son del juego: INPRO dice cuándo se hicieron las rogativas, no si llovió después
  (A228, A229, E528, E529, F214). La IA elige la rogativa tanto como esperar, así que se prepara menos a
  menudo; la página da en una tabla cuántas veces elige cada opción según lo que puede pagar.
- **Torres de la costa.** Una lente de Patrimonio cuenta por hexágono las torres de vigilancia que Wikidata sitúa a
  5 km o menos del mar: 261 en el mapa de 267 (las de Formentera y la de Cádiz no tienen hexágono de tierra). La
  leyenda va de ninguna a tres o más, con anillos para verlas desde toda España. El tooltip nombra cada torre, si es
  Bien de Interés Cultural y a cuántos km del mar está, y también los 19 saqueos de corsarios que recoge Wikidata en
  esa costa, de Torreblanca (1397) a San Ginés de la Jara (1640), que se nombran primero y no se cuentan; en inglés,
  con su nombre inglés de Wikidata. En el móvil, un toque abre el tooltip. Los hexágonos de interior quedan sin valor,
  porque la lente no busca torres allí. La descripción dice lo que falta: Wikidata clasifica algunas torres valencianas
  como torres fortificadas, otra clase, y cuenta como torres algunos faros y castillos (A232, E532, E533, F216, F217, F246).
- **Unciv: desembarco en la costa y torre almenara.** Entre la Edad Media y la Industrial, cada 10 turnos pueden
  desembarcar corsarios en Andalucía, Illes Balears, Cataluña, la Comunitat Valenciana y Murcia, más a menudo cuanta
  más costa tienen. Con una torre almenara por ciudad de la costa, la alarma llega a tiempo y solo se pierde la
  cosecha; sin ellas, se paga el rescate o cada ciudad de la costa pierde un habitante. La torre almenara es una
  mejora nueva de casilla de costa (Ingeniería, +1 de cultura) que solo pueden construir esas cinco comunidades. Las
  torres y los saqueos son de Wikidata; frecuencia y efectos son convención, y la Civilopedia y las páginas de jugar lo
  dicen. Pasa el validador de Unciv, pero nadie lo ha jugado todavía: ni el aviso ni la torre se han probado en una
  partida (A233-A235, E534, E535).
- **Pon tu parque.** Una lente de Energía, tras «Potencia renovable», pinta cada hexágono con la parte de su tierra
  que la zonificación ambiental del Ministerio para la Transición Ecológica (modelo 2024) pone en sensibilidad
  máxima, la que no recomienda, para un parque eólico o una planta solar. En el panel eliges la tecnología y pones tu
  parque con un clic: la tarjeta dice el viento o el sol que hay, cuánto suelo desaconseja el Ministerio, cuántos
  hexágonos son mejor sitio según la regla del juego y los MW renovables que ya hay. «Ver la frontera» marca y lista
  los hexágonos a los que no gana ninguno (12 para la eólica y 10 para la solar con los datos del 3 de diciembre de
  2026), y la tarjeta avisa cuando uno está en ella solo por su recurso, con casi todo su suelo desaconsejado. La regla es nuestra y el panel lo dice; las cifras
  exactas, los avisos del Ministerio y su resumen van en un pliegue. Tu mejor sitio se queda en el navegador y el
  enlace lleva la tecnología y el hexágono (A236, A237, E536-E538, F218, F219).
- **España ahora.** Un interruptor nuevo del menú Mapa («España ahora», 🌙) sombrea la noche sobre el mapa minuto a
  minuto, más oscura por cada grado que baja el Sol, en tierra y en mar, y dibuja por las aristas de los hexágonos la
  línea donde se pone (naranja) o sale (dorada); Canarias lleva la suya, una hora por detrás. Una tarjeta, en la misma
  columna que «España por descubrir», da la hora peninsular y la canaria, dónde se pone o sale el Sol ahora, las
  fiestas declaradas cuya fecha cae hoy (con el texto de fecha de su fuente al lado; un clic vuela a ellas) y cuánto
  falta para el próximo eclipse, con un enlace a su lente o a la sombra mientras pasa. `fiestas.json` gana los días que
  fija el texto de fecha de cada fiesta, de 2026 a 2028 (519 fiestas). La sombra repinta solo los hexágonos que
  cambian y se para con la pestaña oculta; el lienzo de hexágonos sale de la sombra del eclipse y se comparte
  (A240-A242, E540-E543, F220).
- **Primer y último tren.** En «Horas a Madrid en tren», el tooltip de cada estación dice a qué hora sale su primer
  tren y a qué hora el último, en el día del viajero, de las 03:00 a las 03:00 siguientes: Sevilla-Santa Justa, de
  05:00 a 23:27; Barcelona-Sants, de 04:19 a 00:06 de la madrugada; Soria tiene tres trenes, de 07:26 a 18:30. El
  último cuenta los trenes que el horario del día siguiente escribe pasada la medianoche, y la nota de la lente dice la
  regla. En «De A a B», bajo la fila del tren y con su propia etiqueta, «Ida y vuelta», el panel dice si da para ir y
  volver en el día con el primer tren de ida y el último de vuelta, que puede salir pasada la medianoche, y cuánto
  tiempo quedaría allí; si la vuelta sale menos de 10 minutos después de la llegada, dice que no da tiempo a cambiar de
  tren. Las horas exactas van en «Cifras exactas», tras las de la fila. Con Madrid, desde la estación de la fila; entre dos
  áreas urbanas, entre estaciones de los dos municipios. Dos horas allí es el umbral, una convención del mapa
  (A244, A245, E544-E546, F222).
- **Modas de nombres.** Dos lentes de Población con un panel compartido. «Nombres de bebés»: el nombre más puesto a
  los niños o a las niñas nacidos en cada comunidad, cada año de 2000 a 2025 (Estadística de nacimientos del INE, que
  no baja a provincia), con un color fijo por nombre para que el «Año a año» se lea como una moda. «Nombres por
  década»: el nombre más frecuente de quienes viven hoy en España y nacieron en cada provincia en cada periodo (Censo
  anual de población a 1 de enero de 2025); son los supervivientes empadronados, no los nacidos de entonces. El panel
  ordena comunidades o provincias, da la lista de la que se elige, los nacidos en el extranjero y «Sigue un nombre»,
  que enseña dónde está un nombre en todas las listas o enlaza con la consulta del INE. Las erratas de los ficheros
  del INE (seis totales, tres listas cambiadas y una sin cifras) se conservan como se publicaron, se listan y no se
  usan (F224, F225, E548, E549, A248).
- **¿De qué década?** Un juego diario dentro del panel de nombres: nombres de hombres o de mujeres que viven hoy en
  España y el periodo en que nacieron. Salen tres, cada fallo enseña otro hasta cinco y hay tres intentos; un fallo
  dice si está a un periodo o más lejos, no hacia dónde, para que haya que leer los nombres (E550, A249).
- **Espías con nombre en el mod de Unciv.** Los espías de cada comunidad llevan los cinco nombres más puestos a los
  niños y a las niñas nacidos allí en 2025 (A250, E551).
- **Novedades: los nombres del año.** Un aviso cuando el INE publica un año nuevo de nombres de los nacidos (A251).
- **Bodas del mes.** Una lente de Fe, tras «Bodas religiosas», pinta en cada provincia las bodas por día del mes
  elegido entre las de un día medio de su año, con los días reales de cada mes, de la mitad al doble. Su panel,
  «Cuándo se casa España», es la tercera página del mes que comparten el calendario de fiestas y el clima, con
  pestañas de todas, civiles y religiosas, una cifra redonda por frase, las tres provincias de cada extremo y las
  cifras exactas plegadas. Una provincia con menos de 120 bodas al año de la forma mostrada queda sin color; con 2025,
  11 en la pestaña de religiosas, y la leyenda lo dice. Agosto es el mes con más contraste
  (`#lens=bodas_mes&mes=8&bodas=religiosas`). Los meses salen de la misma tabla 77172 del INE que ya se descargaba (A252, A253,
  E552-E555, F226, F227).
- **Un día en España.** Una lente de Vida diaria pinta qué hace la gente de 10 años o más en cada franja de diez
  minutos del día, por comunidad: dormir, comer, trabajar o ver la tele, todos los días, de lunes a jueves o de viernes
  a domingo. Sale de los diarios de 19.295 personas de la Encuesta de Empleo del Tiempo 2009-2010 del INE; el INE solo
  publica estos ritmos para toda España, y el método que usamos para cada comunidad reproduce con su decimal todas las
  celdas de sus tablas 3.1 y 7.1a. Cada cifra lleva su margen y su veredicto frente al resto de España, salvo donde
  menos de 30 diarios hacen la actividad: ahí, como en las tablas del INE, la cifra va marcada como poco fiable, sin
  margen ni veredicto. El panel mueve la hora o la reproduce, dibuja el día de la comunidad bajo el puntero y pliega
  las cifras exactas. La vista «La comida y el sol» pone la hora de la comida de cada comunidad frente al mediodía
  solar de cada hexágono: en Madrid, el mediodía solar pasa de hacia las 13:30 en invierno a hacia las 14:15 en verano
  y la comida se queda hacia las 14:40. Jorge Juan lo dice en el panel del Explorador, en el sitio de su línea sobre
  las áreas urbanas más grande y más pequeña, que deja para mantener tres frases por personaje; la población de las
  áreas urbanas la sigue diciendo Mesonero Romanos (A256-A259, E556-E559, F228, F229).
- **Títulos con nombre de municipio.** Dos lentes de patrimonio, detrás de Batallas, con las cartas de sucesión de
  títulos nobiliarios que el BOE ha publicado desde el 1 de septiembre de 1960 (el primer sumario que da su API): 4.851
  cartas en 2.690 títulos, con las variantes de artículo, espacios y erratas del BOE juntas en un título. 726 se
  llaman como un solo municipio y van al hexágono de su capital (un título con artículo solo cae en un municipio que
  lo lleve); la primera lente cuenta cuántos hay en cada hexágono y la segunda, «Última sucesión», da el año de la
  carta más reciente. El tooltip da una línea por título, con la dignidad y su municipio y no el titular («Marquesado
  de Elche (Elx/Elche): 5 cartas de sucesión desde 1960; la última, publicada en el BOE en 2020.»). El panel avisa de
  que un nombre compartido no quiere decir que el título se concediera sobre ese lugar, y tiene las cartas por año,
  la lista con buscador (un clic vuela al hexágono y cada año enlaza con la orden en el BOE) y un pliegue con las
  cifras exactas, lo que queda fuera (los ambiguos, los títulos que suprimió la Ley 20/2022) y la mediana entre dos
  cartas de un título, 19,9 años, con lo que no cuenta. Ningún nombre de persona sale del extracto crudo. Enlaces:
  `#lens=titulos`, `#lens=titulos_ultima`, `titulo=<slug>`. Nueva fuente `boe_titulos` en el Almanaque y
  `fetch.get_many` (A260, A261, E560-E564, F230, F231).
- **Empleados públicos.** Una lente de Hacienda pública pinta las personas que trabajan para las administraciones en
  cada provincia por cada mil habitantes: unas 62 en España, de los microdatos del Boletín Estadístico del Personal al
  Servicio de las Administraciones Públicas de enero de 2026, que dan fila a fila la tabla por provincias del boletín,
  y de la población del INE el 1 de enero. Vistas por administración (todas, Estado, comunidad, ayuntamientos y
  diputaciones); las universidades no tienen vista porque el boletín pone cada una entera en una sola provincia, y la
  Universitat de València, que pone en Alicante, cuenta aquí en Valencia. El panel da tres frases de España, las 52 provincias por nombre con su barra por administración y un pliegue
  con las cifras por función y tipo de personal, las notas (cada persona cuenta donde trabaja, fechas, exclusiones) y
  la cita que pide la licencia. El consejero de economía tiene una sección con las cifras de España (A264, A265,
  E601-E567, F232, F233).
- **Escuela infantil, 0-2 años.** Una lente de Conocimiento, tras «Estudios superiores», con la proporción de niños
  de 0 a 2 años escolarizados en cada comunidad autónoma en el curso 2025-26, avance: la tasa neta de escolaridad
  del Ministerio de Educación, Formación Profesional y Deportes, tal como la publica (España, 50,2 %; de Ceuta,
  28,4 %, a Galicia, 63,9 %). Solo cuentan los centros autorizados por la administración educativa (un niño en una
  guardería sin autorización o cuidado en casa cuenta como no escolarizado), y la nota lo dice. La ficha de cada
  comunidad da la tasa de menos de 1 año, con 1 año y con 2 años, y la de 0 a 2 años en 2015-16. Una carta de
  expedición para la comunidad más alta y, en Unciv, el edificio «Escuela infantil» (Teoría científica, un 10 % más de
  crecimiento, todo convención) con las cifras redondeadas en la Civilopedia (A268-A270, E568-E571, F234, F235).
- **¿Aguanta tu casa?** Dos lentes nuevas con un panel común. «Aceleración sísmica» (Riesgos) da en cada hexágono
  la aceleración máxima del suelo que calcula el IGN para un periodo de retorno de 475 años, con la fórmula de su
  calculadora. «Viviendas anteriores a 1981» (Vida diaria) da la parte de las viviendas principales construidas antes
  del año elegido, por municipio grande o resto de provincia (Censo 2021 del INE), con chips de 1900 a 2011. El panel
  responde que el mapa no puede saber si una casa aguanta y pone el suelo y las casas de cada sitio uno al lado del
  otro, sin mezclarlos en una nota. Lleva los terremotos de intensidad VII o más del catálogo del IGN desde 1370, como
  aros sobre el mapa (que se pueden quitar) y en listas, y las cifras exactas plegadas (A272-A274, E572-E575, F236-F237).
- **Repoblado por cada 100 ha quemadas.** Una lente de Riesgos, justo detrás de la superficie quemada, da a cada
  provincia las hectáreas de repoblación protectora y productora que declararon las comunidades de 2016 a 2024 por
  cada 100 de los incendios que el EFFIS sitúa en ella, contando cada provincia solo los años en que tiene cifra de
  repoblación; en España, 14. La línea de cada provincia dice cuánto se plantó donde ya había bosque, cuánto ardió
  esos años y qué años no tienen cifra, que no suman ni lo plantado ni sus incendios. Escala logarítmica y color
  neutro: en Gipuzkoa (4665) y Bizkaia (1460), donde casi no arde, la tala para madera lleva la cifra por encima de
  1000. La nota dice que compara totales y no si se plantó donde ardió (E576).
- **Repoblar el monte en Unciv.** Un trabajador con Minería puede repoblar una sabana, una pradera, una tundra o unas
  colinas sin bosque (no de desierto ni de nieve): en 10 turnos la casilla vuelve a ser bosque, que en Unciv no vuelve
  nunca solo. La Civilopedia dice, redondeado, que más del 60 % de lo repoblado con desglose en España se planta donde
  ya había bosque y que cada año se reponen las plantas que no arraigaron en más de 1300 ha de monte protector o
  productor; la página y el README dan las cifras exactas. Talar ese bosque da producción como cualquier otro, y el
  ciclo se puede repetir (E577).
- **Invenciones.** Una lente de Conocimiento, tras la banda ancha, pinta las solicitudes de patentes nacionales y de
  modelos de utilidad por cada 100.000 habitantes de cada provincia en 2024 y 2025, de los libros mensuales por
  provincias de la OEPM (cada solicitud cuenta en el domicilio de su primer solicitante) y del Padrón: las dos juntas,
  solo patentes o solo modelos de utilidad. 2026 va solo para España y en solicitudes, frente a los mismos meses de
  2025. El pliegue da las cifras exactas, las de no residentes y las reglas, y ninguna frase nombra a las provincias de
  los extremos, porque una de cada cuatro pide cinco solicitudes de patente al año o menos. El consejero de conocimiento da la cifra de cada comunidad
  en los dos años juntos, y en Unciv las comunidades que superan a España más de lo que daría el azar (hoy Comunitat
  Valenciana, Comunidad de Madrid, Navarra y Región de Murcia) tienen un 10 % más de ciencia en cada ciudad. Cada
  edición del libro se archiva, porque solo guarda tres años (A280, A281, E580-E583, F240, F241).
- **Cortes de luz.** Una lente de Energía, tras la potencia renovable, pinta los minutos al año que la potencia
  instalada en media tensión de cada provincia pasó sin luz (TIEPI × 60, del GECOS del MITECO), por defecto la media
  de 2017 a 2021, con fichas de zona (urbana, semiurbana, rural concentrada, rural dispersa) y años de 2003 a 2021. El
  tooltip da los minutos de cada zona de la provincia y el reparto por causas; el panel, la cifra de España, cuántas
  veces más tiempo sin luz pasa la zona rural dispersa que la urbana, las cinco provincias con más y con menos, y con
  una zona elegida el límite legal de cortes imprevistos, con el aviso de que la cifra junta a todas las
  distribuidoras y no dice si alguna lo incumplió. La escala de cada zona acaba en su límite legal en minutos (de 90 la urbana a 540 la rural
  dispersa) y la de todas las zonas en 270, una convención. El consejero de energía tiene una sección con la
  provincia con más minutos y su causa principal, la de menos y la relación rural dispersa-urbana, y el mod de Unciv un aviso nuevo tras la Electricidad, «La red pide revisión»: o se paga o llega
  un apagón con menos producción, más a menudo en las comunidades con más averías propias de la red (A284, A285, E584-E586,
  F242).
- **Favor de los consejeros.** Cada encargo cumplido suma favor con el consejero que lo pidió, una vez al día y sin bajar nunca, y cuenta desde el día siguiente. Con uno, el consejero abre el encargo con otra frase y su panel tiene una voz más, con una cifra que sus voces no decían; con tres, da una pista: la comunidad con más hexágonos que cumplen el encargo, sin cifras. El texto para compartir dice «con pista» cuando la hubo. Un pliegue al final de la pestaña «Encargo» dice dónde estás con cada consejero y cuántos encargos del sorteo pide cada uno (A144, A145, E401-E404, F155).
- **Balnearios del Imserso.** Una lente de Vida diaria cuenta por hexágono los 76 balnearios con plazas del Programa
  de Termalismo del Imserso para 2027, leídos del anexo III de la convocatoria en el XML del BOE (BOE-A-2026-23163):
  87 filas, porque algunos balnearios ofrecen varios alojamientos con precio propio. Cada uno va en la capital de su
  municipio, en 71 hexágonos, y cada uno de esos hexágonos lleva un anillo para que se vea desde la vista de toda
  España (`spots`, A181). La leyenda da una muestra por recuento, de ninguno a tres. El tooltip da por balneario los
  dos códigos de tratamiento del anexo, cada uno con su nombre, el precio exacto del turno de diez días por
  alojamiento en los meses con turnos, los 23,20 € más de abril a octubre (o «solo de abril a octubre» en los cinco
  que no tienen turnos de noviembre a marzo) y si tiene acercamiento gratuito. No son todos los balnearios de España,
  solo los que tienen contrato con el Imserso, y la lente lo dice. Orden y textos salen del BOE sin nada propio
  (E469-E472, F172).
- **Eclipses de Sol.** Una lente de Territorio con los eclipses del 12 de agosto de 2026, el 2 de agosto de 2027
  (total) y el 26 de enero de 2028 (anular) en cada hexágono: cuánto se tapa el Sol, cuánto dura la totalidad o el
  anillo, o a qué hora llega el máximo, con el límite de la franja dibujado. El panel abre en el siguiente eclipse con
  su cuenta atrás, un titular («La totalidad más larga de España, en Ceuta: casi cinco minutos.») y las cifras exactas
  plegadas, y «La sombra» recorre España minuto a minuto. El tooltip da las horas en el reloj de cada sitio y avisa
  cuando el Sol se pone antes; en el móvil sale con el primer toque. La línea de seguridad cambia con el tipo: en el
  anular, el anillo también se mira con filtro. Se calcula con los elementos besselianos de Fred Espenak (NASA) en el centro de cada
  hexágono y a nivel del mar; la tabla del IGN de 8131 municipios lo comprueba (A170, A171, E453-E456, F168).
- **Silos del trigo.** Una lente de Patrimonio, tras «Batallas», cuenta en cada hexágono los silos y graneros de la
  Red Nacional de Silos y Graneros puestos en servicio hasta el año elegido, de 1940 a 1989, con chips de silos o
  graneros, reproducción y la cuenta de cada año. Los datos son de Wikidata: lugar, año, tipo del SENPA, superficie de
  planta y derribos. El panel añade lo que le queda al Estado según el FEGA (18 unidades y 146.100 t en febrero de
  2026) y sus ventas por año, sin compradores ni precios. Cuenta unidades y no toneladas, porque ninguna fuente
  abierta da la capacidad de cada silo. El consejero de la tierra tiene una sección con las décadas y las provincias;
  la cuarta pista del juego diario puede decir «Aquí guardaba trigo el Estado: Silo tipo T (1950)»; y el mod de Unciv
  tiene un edificio nuevo, el Silo del trigo (A176, A177, E465-E468, F171).
- **Agua de baño.** Una lente de Riesgos pone en el mapa los 2.296 puntos donde Sanidad vigila el baño, 2.023 en el
  mar y 273 en ríos, embalses y lagos, cada uno con la nota oficial de 2025 (excelente, buena, suficiente,
  insuficiente o sin clasificar), que el Ministerio calcula con las muestras de 2022 a 2025. Un hexágono toma la peor
  nota de sus puntos; uno sin puntos nombra el más cercano. El tooltip de cada punto da su municipio, si bajó o subió
  desde 2024 y sus muestras de 2025. El panel filtra mar o interior, cuenta los puntos de cada nota frente a 2024 con
  las cifras exactas del informe plegadas, lista los insuficientes, nombra los 13 que no se pueden poner en el mapa y
  enseña la regla del RD 1341/2007. «¿A cuánto la playa?» dice además dónde está el agua de mar excelente más cercana,
  y Novedades cuenta los puntos insuficientes frente a la temporada anterior. La nota se lee de las tablas del
  informe nacional, porque las muestras de 2022 y 2023 no están publicadas (A172, A173, E457-E460, F169).
- **«Cazador y presa».** Un panel pone el lince y el lobo junto a sus presas. Tres lentes nuevas en Fauna dicen cuántos
  conejos, corzos y jabalíes se cazaron por cada 100 km² de cada provincia (Anuario de Estadística Forestal 2024) y
  tres más, solo del panel, dónde los registró el atlas de mamíferos de 2007. Cada pareja lleva su frase con la
  estrategia del ministerio y su página, en cuántos de los hexágonos del depredador registra el atlas la presa (con la
  misma cuenta para toda España al lado) y la provincia con cifra donde más se caza cada presa; las citas literales,
  las cifras exactas, la tabla de provincias y las sueltas van plegadas. Una provincia en blanco sale sin dato, nunca
  como cero, y el panel avisa de que la caza cuenta lo abatido y no es un censo. Las lentes del lince y del lobo
  tienen botón en el panel y una nota que lo nombra, pero no lo abren, para no sacar del juego ni del consejero a quien
  las pone desde allí. En Unciv, ciervos en cinco de las seis provincias que cazan al menos el doble de cérvidos por
  km² que España (Cáceres no tiene casilla libre), una convención que la página dice (A166, A167, E445-E448, F166).
- **Años para pagar la deuda.** Una lente de Hacienda pública divide la deuda de cada ayuntamiento a 31 de
  diciembre de 2024 entre su ahorro bruto de 2024 (lo que le queda de las operaciones corrientes tras gastos e
  intereses) y la pinta en seis clases: sin deuda, menos de 1 año, de 1 a 5, de 5 a 10, 10 o más y sin ahorro. El
  tooltip da la cuenta de cada municipio y avisa cuando el hexágono mezcla clases. El consejero de Economía suma España (1,7 años con los 6.855 ayuntamientos
  con liquidación) y cada provincia, con la parte de sus ayuntamientos que la tienen (en Navarra, el 14 %). La cuenta supone que ese ahorro se repite y va entero a la deuda. No sale en
  encargos, expediciones ni voces (A162, A163, E437-E440, F164).
- **Cada 100 € del ayuntamiento.** Una lente de Hacienda pública dice cuántos euros de cada 100 gastan los
  ayuntamientos de cada hexágono en una partida (13: policía, basura, fiestas populares, servicios sociales, deuda…) o
  cuántos sacan de una fuente (8: IBI, el Estado, la comunidad, préstamos…), de la liquidación de 2024 de CONPREL,
  capítulos 1 a 9. Un panel elige la partida, con la cifra de España al lado, y busca tu ayuntamiento por nombre o con
  un toque en el mapa: sus dos listas de cada 100 €, las cifras exactas con los códigos de la Orden EHA/3565/2008 y
  «Ver en el mapa». `#lens=cada_100&cien=gasto.fiestas&ayto=28079` enlaza una partida y un ayuntamiento. El consejero
  de Economía cambia las seis áreas de gasto por el mismo «Cada 100 €», de España o de la provincia pulsada, y las dos
  frases de Isabel la Católica hablan de servicios sociales y de policía, tráfico y bomberos (A160, E433-E436, F163). Un
  fichero de datos que no se pudo descargar se vuelve a pedir la próxima vez que hace falta, sin recargar la página.
- **Despensa.** Una lente de Comida pinta lo que los hogares de cada comunidad compran o llevan a casa para comer y
  beber, por persona y año, según el Panel de consumo alimentario en hogares del MAPA (12.500 hogares; sin bares ni
  restaurantes; sin Ceuta ni Melilla). Abre en pescado y marisco: 17,9 kg por persona en España, de 13,4 en Canarias
  a 23,9 en el País Vasco. Su panel cambia entre trece alimentos (también legumbres, aceite de oliva, vino, sidra o
  agua envasada), dice en una frase qué comunidad se lleva más a casa, ordena las 17 y pliega la serie 2022-2025 con las cifras
  exactas; `#lens=despensa&alimento=sidra` enlaza un alimento. El tooltip de cada hexágono da los cuatro años, porque
  en las comunidades pequeñas la cifra salta de un año a otro y el MAPA no publica su error. El consejero de
  prosperidad tiene una sección «Despensa de los hogares», cuyo enlace guarda el alimento elegido
  (`#advisor=prosperity&despensa=vino`), y las expediciones, dos tarjetas: la comunidad con más
  pescado y la que menos. «Parecidos» lee ahora las lentes escritas por provincia, así que «Diez apellidos» entra en
  la comparación (A164, A165, E441-E444, F165).
- **Residencial, comercial, industrial.** Una lente de Prosperidad cuenta los inmuebles urbanos del Catastro de cada
  hexágono en tres clases, como en SimCity: residencial; comercial, que suma comercio, oficinas, ocio y hostelería y
  espectáculos; e industrial. Juntarlos en tres es una convención del juego y las barras dicen qué hay registrado, no
  cuánta demanda hay. La vista «Qué destaca» pinta la clase que llega al doble de su parte en España, con el nombre del
  uso del Catastro («Mucho uso industrial en el Catastro»), o «Ninguno destaca» en gris, y la descripción cuenta los
  hexágonos de cada color; las otras tres, la parte de cada una. El panel pone las barras del hexágono junto a las de
  España (87, 7 y 6 de cada 100), frases con una cifra redonda y, plegadas, las cifras exactas del hexágono y las del
  municipio que le da nombre, lo que queda fuera (almacenes y garajes, suelo vacante, usos
  públicos), el reparto por valor catastral y los municipios que destacan. ¿Dónde te mudarías? gana el criterio
  «Comercio, oficinas y hostelería». Álava, Gipuzkoa, Bizkaia y Navarra no tienen dato porque llevan su propio
  catastro (A158, A159, E429-E432, F162).
- **Vecinos del censo.** En España, la sección Ciudadanos de la vista de ciudad enseña diez vecinos reales y anónimos
  del área urbana, sacados de la muestra del 10 % de los hogares del Censo de 2021 que publica el INE: sexo, tramo de
  edad, dónde nació (provincia, comunidad o continente), estudios, actividad, la ocupación de quien trabaja y con quién
  vive, en frases cortas. Sin nombres, municipio, edad exacta ni país; solo personas de municipios de más de
  10.000 habitantes cuya combinación de rasgos aparece en al menos tres hogares de su municipio y sin datos
  mostrados imputados. Los treinta de cada área siguen su mezcla de sexos, edades y actividad, y «Otros diez» pasa por tres grupos
  fijos y «De dónde salen» da las cifras exactas del área, la regla y la fuente. El
  mapa de EE. UU. sigue igual (A168, A169, E449-E452, F167).
- **Diario de a bordo.** Una pestaña más en el juego apunta cada día, solo en este navegador, el hexágono del día
  (dónde estaba y en qué intento), el encargo, las expediciones enviadas y lo que eso dio en el álbum: provincias
  nuevas, comunidades completas, modos abiertos y rachas de 3, 7 y 30 días. Las cifras exactas van plegadas; un
  sitio vuela el mapa hasta él y el botón de una expedición abre su tarjeta, que cierra el juego (al volver a abrirlo
  se vuelve al diario). Si el mazo cambia, la línea lo dice en vez de enseñar otra carta. Lo jugado antes del diario
  sale sin fecha, nunca con una inventada. «Descargar imagen» guarda la semana sin nombrar el sitio de hoy ni el de
  ayer (A140, A141, E393-E396). Las pestañas del juego caben en una línea en los dos idiomas y la del álbum pasa a
  «Álbum 3/50».
- **El cronista elige la expedición.** Con «España por descubrir» encendida, el botón dice «Expedición» sin número y
  cada clic va adonde queda más niebla, fuera de la provincia de la expedición anterior y, en un hueco de lente, a una
  lente que el cronista aún no tiene apuntada. Sigue la mezcla de lentes, maravillas y novedades del orden fijo en cada
  14 expediciones: cada tipo vuelve a empezar por su cuenta cuando se le acaban las tarjetas. Cuando el orden fijo
  habría dado otra tarjeta, una línea bajo el hallazgo dice por qué, sin cifras, y no repite la razón de la anterior.
  El enlace lleva el número de la tarjeta en el orden fijo y enseña lo mismo a cualquiera; volver atrás o recargar
  mantiene el título del cronista. Con la niebla apagada el orden fijo sigue donde estaba y salta lo que ya repartió el
  cronista mientras siga en la misma vuelta (A142, A143, E397-E400).
- **¿Y si cambiamos la hora?** El panel de «Sol y reloj» tiene un interruptor «Hora de Londres» (la península,
  Baleares, Ceuta y Melilla en UTC+0, como Canarias) y tres opciones de cambio de hora: dos veces al año, verano todo
  el año o invierno todo el año. Con el reloj elegido se recalculan las cuatro horas, el tooltip, la diferencia y
  «Cenar con luz»; si no es el oficial, lo dicen el título de la leyenda, la zona «UTC+n» y la nota. Una ficha cuenta
  los hexágonos donde algún día de enero amanece después de las 9:00 (249 con el reloj oficial, todos en Galicia y
  Asturias; ninguno con la hora de Londres), con «Ver enero» y el desplegable «Los seis relojes» con las cifras
  exactas. Clave de URL `reloj`. Con un reloj imaginado la escala abarca también las horas oficiales, así que el mapa
  cambia de color, y con «Ver enero» se rayan los hexágonos que cuenta la ficha, o los demás cuando la ficha cuenta
  más de la mitad; la imagen para compartir dice que el reloj es imaginado y qué es lo rayado. Jorge Juan, en el
  consejero explorador, dice cuánto adelanta el reloj al Sol en un hexágono de A Coruña frente a uno de Baleares, con
  un botón que abre «Sol y reloj» en el mediodía solar del 25 de diciembre. Fuente nueva `hora_oficial`: el Real
  Decreto 236/2002, la Orden de 1940 y el artículo de Planesas en el Anuario del Observatorio (A148, A149, E409-E412,
  F157).
- **¿Tren o coche?** Una lente de Vida diaria, detrás de «En coche», dice en cada hexágono qué llega antes a Madrid:
  el tren más rápido del día, con el camino hasta la estación, o el coche sin tráfico. Va del tren por
  más de una hora al coche por más de una hora, con «solo coche» donde no hay estación con tren a Madrid a 30 km y
  «junto a Madrid» donde la mejor estación ya es de Madrid y no hay tren que comparar; los cortes de 15 y 60 minutos
  son convenciones del mapa. El tooltip da los dos tiempos y la estación, y un toque, también en una ciudad, abre
  «De A a B» hasta Madrid. El panel, que deja de llamarse «De A a B en coche», pone el tren bajo el coche
  cuando un extremo es Madrid o los dos son áreas urbanas con estación en su municipio, con las cifras exactas
  y la fórmula plegadas, y suma una tercera pestaña de juego: dos áreas, ¿qué llega antes? Solo salen parejas en que uno gana por
  un 20 % o más. Los horarios se leen también al revés para el viaje desde Madrid. El marqués de Salamanca cuenta
  dónde gana cada uno (A150, A151, E413-E416, F158).
- **Del olivo a la botella.** Una lente de Territorio compara, provincia por provincia, el aceite de oliva que
  producen sus almazaras con el que sale al extranjero desde ella en la campaña 2024/25: Jaén produce 563.000 t y saca
  89.000; Sevilla produce 112.000 y saca 332.000, porque allí se envasa y refina aceite hecho en otras provincias. El
  tooltip da también las hectáreas de olivar del censo de 2020. El consejero de Comercio tiene una sección nueva con
  la cadena en tres pasos (olivar, almazara, extranjero) de las diez provincias o grupos que más pesan, una tabla de todas y
  las cifras exactas plegadas, y sus cuatro personajes dicen una frase más del aceite. En Unciv, las aceitunas salen
  donde más olivar hay y una ciudad junto a ellas puede construir una almazara, que da aceite de oliva para comerciar.
  Fuentes nuevas: el SIMO del Ministerio de Agricultura y los ficheros de comercio exterior por provincia de la
  Agencia Tributaria (A156, A157, E425-E428, F161).
- **Escasez de agua.** Una lente de riesgos pinta el escenario oficial de escasez (normalidad, prealerta, alerta,
  emergencia) de cada unidad de las demarcaciones intercomunitarias, mes a mes desde enero de 2019, leído del color de
  las tablas de los informes de sequía y escasez del MITECO y comprobado con los recuentos de cada informe. El panel
  pasa los meses uno a uno, compara con el mes anterior y lista las unidades en emergencia y alerta; las cuencas
  internas y las islas quedan sin datos con el organismo que las publica. El consejero de la tierra tiene una sección
  nueva, las Novedades un tipo nuevo y el mod de Unciv un aviso de sequía que se paga con un embalse o una desaladora
  (A152, A153, E417-E420, F159).
- **«Tres ciudades».** Una tercera pestaña del juego: funda tres ciudades sobre el mapa real y hazlas crecer en diez
  turnos, los años del Padrón de 2016 a 2025. Cada turno cada ciudad gana un hexágono (el que elijas, con sus puntos
  escritos en el mapa, o el de más patrimonio) y suma su Comida, Producción, Ciencia y Cultura (censo de 2024 e I+D
  de 2025) y sus habitantes de ese año en diezmilésimas de España. Maravillas de tres de las cuatro clases dan la
  Victoria de Patrimonio. El modo del día sortea una comunidad para todos; el libre funda donde quieras. La vista
  previa enseña lo que tendría la ciudad, las fichas llevan una cifra redonda por frase y las exactas plegadas, los
  consejeros comentan la fundación si tienen una frase del sitio y la niebla se despeja sobre los territorios. Una
  partida acabada se comparte como enlace con sus jugadas; la del día enseña la del otro rayada al terminar la
  propia (A130-A134, E373-E382, F146, F147).
- **Huelgas.** Una lente de Prosperidad pinta las jornadas no trabajadas por huelga por cada mil asalariados de cada
  provincia, año a año de 2019 a 2025, y 2026 de enero a octubre con datos provisionales. Salen de la serie «Afiliados
  en Huelgas» del Ministerio de Trabajo (huelgas generales incluidas, por provincia de cotización) y de los afiliados a
  fin de mes de la Seguridad Social, con la fórmula del Ministerio, que da su misma cifra de 2026 en las 52
  provincias. El panel tiene los años con reproducción, la frase de España, las barras por año completo con las de la
  provincia que elijas, 2026 aparte frente a los mismos meses de 2025, la lista de provincias y un pliegue con las
  cifras exactas, las reglas y las fuentes. El
  consejero de economía tiene una sección con las cifras de España. No entra en el juego, las expediciones, Novedades
  ni Unciv (A154, A155, E421-E424, F160).
- **Agua subterránea.** Una lente de Territorio pinta el estado de las 804 masas de agua subterránea de los planes
  hidrológicos 2022-2027 (MITECO): buen estado, mal estado químico, mal estado cuantitativo o los dos. Cuentan en un
  hexágono las masas que ocupan al menos un cuarto de su tierra, también las que están unas encima de otras; el
  tooltip las nombra con su demarcación y sus dos estados. El consejero de la tierra tiene una sección nueva: 203
  masas en mal estado cuantitativo y 263 en mal estado químico, de 804; las demarcaciones por masas en mal estado
  cuantitativo (Segura, 38 de 63); y una tabla de esas 203 con el plazo del plan y la confianza de la evaluación, que
  marca en el mapa los hexágonos de cada una. El shapefile se descarga a mano porque el enlace pide un reto en el
  navegador; se comprueba masa a masa con la tabla CSV del Ministerio (A135-A137, E383-E387, F150, F151).
- **«Desde tu última visita».** Quien vuelve ve una tarjeta con lo que se movió desde los datos que vio la última
  vez: los embalses de su cuenca, los días que AEMET puso su zona en naranja o rojo y, cuando sale un año nuevo, el
  Padrón de su municipio. Una frase con una cifra redondeada por línea, la ficha con las exactas y las fechas, y un
  clic que vuela al sitio (con su lente, en embalses y avisos). El sitio es un municipio, que se elige por su nombre,
  por el rótulo de su ciudad o tocando un hexágono (si en él caen los núcleos de varios, la tarjeta los lista); su
  cuenca y su zona de avisos son las que contienen su núcleo. El navegador solo guarda fechas y el código del
  municipio. Una pestaña recargada con solo la cámara en el enlace cuenta como visita normal. No sale con un enlace a una vista, ni antes de «Por dónde empezar», ni cuando lo
  que cambió no trae nada que contar; la ayuda la abre siempre (A138, A139, E389-E392, F152).
- **El Camino de Santiago en el juego.** La pestaña «Camino» del juego (`#juego=camino`) recorre el Camino Francés
  por las 33 etapas principales de la FEAACS, de Saint-Jean-Pied-de-Port a Santiago de Compostela. «Echar a andar»
  empieza la peregrinación; desde ese día cada acierto, uno al día como mucho, sella la etapa siguiente en una
  credencial con el pueblo de llegada, su provincia y la fecha. La pestaña dice la próxima etapa con sus kilómetros,
  lo que queda hasta Santiago, los días que faltan para el 25 de julio del Año Santo (el de 2027 para quien sale
  hasta el 23 de junio de 2027) y, cuando la fecha aprieta, cuántos días sobran; un Camino que ya no llega a tiempo
  se puede dejar para empezar otro. Al abrirla, el mapa encuadra la ruta y la dibuja mientras la
  pestaña está abierta; «Ver la etapa» lleva el mapa a sus hexágonos. La credencial se copia en texto o se guarda
  como imagen. Las etapas salen del WMS Camino de Santiago del IGN y sus kilómetros, de la página de cada etapa en la
  FEAACS (CC BY 4.0, obra derivada de la FEAACS) (A146, A147, E405-E408, F156).
- **Puestos sobre el mapa en ¿Dónde te mudarías?** Las áreas del 1.º al 10.º puesto llevan su número encima, con `=` en los empates, y un clic en él vuela al área y abre su fila. Las píldoras esquivan las placas de las ciudades; un grupo de empate que llevaría las píldoras de 15 no se numera y el panel lo dice; la imagen para compartir lleva los números y una línea con los criterios elegidos (A116, A117, E339-E341).
- **Expediciones.** El botón con la bandera y «Expedición {n}» (en el móvil, en el dock de lentes) envía una
  expedición por clic: el mapa pone una lente o quita la que puso la anterior, vuela a un sitio, lo resalta y una
  tarjeta dice qué hay allí según los datos, con la cifra de España, la letra pequeña y la fuente con su fecha. Con
  «España por descubrir» encendido, la niebla se despeja donde llega. Las tarjetas salen de lo que ya publica el mapa:
  el valor más alto o más bajo de 27 lentes en España y en cada comunidad (405), las 164 maravillas y las 10
  novedades. Una lente que sale de municipios, provincias, comunidades o comarcas agrarias nombra la unidad y cita su
  cifra (la renta más alta: Pozuelo de Alarcón, 32.612 €), nunca la mezcla de un hexágono; las tasas municipales solo
  cuentan los municipios con 1000 habitantes o más en el Padrón, y la tarjeta lo dice. No hay tarjetas de delitos,
  origen, religión ni partidos, ni de lentes que otra extensión cambia en el navegador. El orden es fijo y el mismo
  para todos: 579 hallazgos distintos en un ciclo de 708 expediciones (cada maravilla sale una o dos veces y cada
  novedad cinco o seis), sin dos seguidas en la misma provincia; `#expedicion=12` enlaza una, y una tarjeta que pase
  cerca del hexágono de hoy del juego se salta mientras dure la partida. La lente de una tarjeta no ocupa las lentes
  rápidas del visitante. `wonders.json` cita la fuente de cada regla (A106, A107, E309-E363).
- **«Por dónde empezar».** La primera visita sin enlace a una vista abre una tarjeta con tres puertas: «Adivina el
  hexágono», «¿Dónde te mudarías?» y los consejeros. Cada puerta abre lo suyo y pone el foco en su panel. Se cierra
  con Esc, el ✕, «Ir al mapa» o un clic fuera, el teclado no sale de ella y la ayuda tiene un botón para verla otra
  vez. Un enlace con una lente, un sitio o el juego no la enseña (A113, E327, E328).
- **Barra inferior del móvil con nombres.** Los siete botones llevan su nombre bajo el icono, en columnas iguales y
  dos líneas como mucho. La franja de créditos de arriba sale entera al cargar y, en el primer uso del mapa, se queda
  en los avisos de licencia (ANE y «Powered by MITRAMS»); «Fuentes y créditos» despliega el resto. «OpenStreetMap»
  enlaza a su página de copyright (E329, E330, F135, F137).
- **Fuente en la imagen compartida.** La imagen dice de dónde sale la lente, con el mismo texto y el mismo año que la
  leyenda; si la lista no cabe, pasa los nombres a sus siglas o los acorta y cuenta las fuentes que faltan. Las
  ediciones salen enteras, salvo la del tren a Madrid, que imprime la fecha del horario y deja las fechas de los
  ficheros en la leyenda. El crédito general de datos pasa a la esquina del mapa, sobre los avisos de licencia, y deja
  de pisar la rampa de la leyenda, como pasaba hasta ahora (E331, E332, F136).
- **«Parecido no es causa» en el Explorador.** Pares de lentes cuyas cifras por provincia suben y bajan a la vez,
  cada uno con su r, su intervalo y lo que queda del parecido entre provincias de densidad parecida; de entrada, los
  que más cambian a igual densidad. Al abrir un par, un gráfico de dispersión bajo su fila, coloreado por densidad, en
  valores o frente a la densidad, con las unidades de cada lente. Las cifras provinciales se hacen con los hexágonos
  del mapa (sobreenvejecimiento y centenarios, con las del censo) y se miden contra las tablas provinciales de diez
  fuentes: medianas del 0,1 % al 2,8 % y un 11,4 % en el peor caso; la nota enseña cada fila y dice qué lentes y qué
  pares se quedan fuera y por qué. Hoy, 1.047 pares entre 45 y 50 provincias (A114, A115, E333-E338, F145, F138).
- **Consejeros con voz.** Cada consejero, y la sección Hacienda de Economía, abre con un personaje literario o
  histórico (49 en 11 consejerías: Sancho Panza en Economía, Don Quijote en Energía, Larra en Hacienda, Rosalía de
  Castro en Población…) que dice en primera persona una frase con una cifra real del mapa, con su fuente y su año,
  que no repite las cifras del panel; «Otra voz» pasa al siguiente. Los que tienen una cita verificada la dicen aparte,
  literal, con la obra, el traductor, el enlace y el original cuando se lee traducida, bajo «Fuente y contexto», que
  se abre al pulsarlo. Las frases con lugar quedan listas para las expediciones (A121-A124, E346-E356, F141-F142).
- **«Cenar con luz» en «Sol y reloj»**: un atajo más del panel que pone la puesta de sol del 21 de junio y añade a
  la nota Fisterra contra Maó (Menorca): hay luz hasta las 22:55 en Fisterra y hasta las 21:48 en Maó, 1 h 7 min
  antes (fin del crepúsculo civil según el Observatorio Naval de EE. UU.), y la puesta más tardía del año llega el 27 de
  junio. Se enlaza como cualquier día de la lente:
  `#lens=atardecer&dia=2026-06-21&sol=puesta` (A108, E315, E316).
- **Lente «¿A cuánto la playa?»** (🌊, Territorio; `#lens=playa_km`): los km en línea recta desde cada hexágono hasta la
  orilla del mar más cercana, con la costa que dibuja el mapa (contorno del SIANE menos las fronteras de Natural Earth:
  5.795 km de costa y 1.911 de fronteras, frente a los 1.952,7 del CIA World Factbook) y la de Portugal, Francia y
  Marruecos. Madrid queda a 304 km, Badajoz a 155 de la costa portuguesa, el punto más lejano a 359. Al pasar el
  ratón o tocar un hexágono, el municipio o el país de esa costa y el tiempo en coche desde el punto de salida del
  hexágono hasta la costa española por las carreteras de «En coche». Fichero perezoso `playa.json` de unos 81 kB
  (A109, E317-E320, F131-F133).
- **«Lo llevan»** en la tabla de provincias del panel de apellidos: la parte de los residentes de cada provincia que
  lleva de primer apellido el más frecuente de la provincia, del 1,2 % de Lleida al 9,1 % de Ceuta, sobre todos sus
  residentes a 1 de enero; en España, sumadas las provincias, el 3,2 %. La columna se puede ordenar. Las tres lentes
  de apellidos guardan ahora una cifra por provincia en `lenses.json` (`values_by`) (A111, E321).
- **«Paraguas sí o no»** (Territorio, delante de Clima del mes): los días al año con 1 mm de precipitación o más,
  1991-2020, de la rejilla ROCIO de AEMET, en cinco pasos: «Ni lo saques» (menos de 40 días, 146 hexágonos), «No»
  (40-59, 697), «Según el día» (60-89, 3189), «Sí» (90-129, 1005) y «No salgas sin él» (130 o más, 805); la leyenda
  escribe los cortes. El recuadro da los días, «uno de cada N días» y, en los 83 hexágonos con estación OMM, la cifra
  de la estación, con su propio paso cuando es otro. La rejilla cuenta una mediana de 9,6 días más que las estaciones
  (un 16 %, más donde más llueve) con el mismo orden de lugares (correlación 0,98), y la descripción lo dice. Icono
  propio, un paraguas; una nota en «Paraguas» y otra en «Lluvia» dicen que una cuenta días de lluvia al año y la otra
  milímetros al mes. `aemet_rocio` y `omm_normales_es` cuentan ahora esos días (A110, E323-E326, F144, F134).
- **Sucesos encadenados en el mod de Unciv.** Después de cada incendio llega «Después del incendio»: repoblar para
  madera, repoblar para proteger el suelo o dejar que el monte se regenere solo; la IA elige en la proporción de
  2016-2022 (76.918 ha de repoblación protectora y productora frente a las 734.275 ha quemadas que cartografió el
  EFFIS, una comparación de totales; el 61,6 % de esa repoblación, para madera), y 20 turnos después el monte da
  madera o felicidad. Y la escalera de las fiestas: una fiesta pasa de local a autonómica, nacional e internacional
  con las esperas de la Orden ICT/851/2019, y el Ministerio resuelve con un 10 % y un 35 % de éxito, cocientes de las
  listas de hoy; cada solicitud cuesta más oro cuanto más alto es el peldaño (30, 75 y 200 a velocidad Normal antes
  de la Edad Media). Cada peldaño da cultura en la capital. jugar.html y play.html explican qué es dato y qué convención.
  Nueva fuente `miteco_repoblaciones` en el Almanaque, con su fecha de actualización; `fiestas_interes_turistico`
  guarda las ocho promociones con sus dos años. Probado en Unciv 5.0.1 (A89,
  E262, E263, E367, F109).
- **Encargos de los consejeros**, pestaña «Encargo» del juego (entre «Hoy» y «Álbum», enlace `#juego=encargo`):
  cada día un consejero pide un hexágono que cumpla dos o tres condiciones («más de 1000 m de altitud media y al menos
  una fiesta de interés turístico nacional o internacional»), umbrales sobre las lentes, la altitud o las normales del
  clima de la rejilla de AEMET. Cada condición lleva su fuente; las de una lente, un botón para verla. Con la pestaña
  abierta, la ficha de cada hexágono da también el clima anual y, si la lente del mapa redondea más que el intento, su
  valor exacto; en una pantalla táctil el primer toque enseña esa ficha y el segundo prueba el hexágono. Hay cinco
  intentos; cada uno marca ✓ o ✗ y el valor real del hexágono, y al acabar se resaltan en el mapa todos los que lo
  cumplían. Estadísticas propias y texto
  para compartir sin nombres de lugar. 915 encargos con los datos de hoy; solo medidas municipales o más finas, sin
  cifras provinciales ni nada que estigmatice un lugar (A83, E247-E249).
- **«Adivina el hexágono», modos e imagen del resultado.** Las victorias desbloquean dos modos que se eligen antes
  del primer intento: «Sin relieve» (con 7), con la tierra de un solo color mientras se juega (la pestaña «Encargo» sigue con el mapa de verdad), y «Una pista» (con
  30), toda la partida con la primera pista. El hexágono y las pistas del día son los mismos en todos los modos, y
  las victorias de cualquiera cuentan para los demás. El texto para compartir lleva el modo, el panel explica debajo qué
  distancia marca cada cuadrado, y «Descargar imagen» guarda una tarjeta de 1200 × 630 con el número, la mejor distancia, un hexágono por
  intento y los puntos, sin mapa ni lugar para no destripar el día (A82, E245, E246).
- Lente **¿Dónde te mudarías?** (grupo Vida, detrás de Urgencias): el visitante da importancia de 0 a 3 a 14
  criterios (inviernos, veranos, lluvia, sol, alquiler, renta, paro, hospital, tren a Madrid, edad media, estudios
  superiores, tamaño, fiestas de interés turístico del Estado y playas con Bandera Azul) y elige su dirección; el clima
  y el sol son la media de la huella del área ponderada por su suelo urbanizado, y el tren no cuenta una estación al
  otro lado del mar; las 86 grandes áreas urbanas se
  ordenan con una nota de 0 a 100, la media de sus percentiles entre las 86 ponderada por la importancia, y cada área
  pinta su huella. Cada fila da el valor real de cada criterio con su percentil; un clic vuela al área. El panel dice
  que la nota es una convención del mapa y no un consejo, cómo se mide cada criterio y qué queda fuera y por qué (aire,
  esperanza de vida, delitos, banda ancha, bares…). Nada de lo que se elige se guarda. Enlace:
  `#lens=mudarte&mudarte=invierno2.alquiler-3.tren-1`. Sin fuentes nuevas; no entra en el juego diario ni en Unciv
  (A84, E250).
- **Apellidos** (grupo Población), del Censo anual de población del INE a 1 de enero de 2025, por provincia de
  residencia y solo el primer apellido. **Apellido más frecuente**: GARCIA en 35 provincias; RODRIGUEZ, MARTINEZ,
  FERNANDEZ, SANCHEZ, MOHAMED, MARTIN, LOPEZ y GONZALEZ en las demás. El recuadro da los tres primeros y el más
  característico, el de sus 50 que más pesa allí comparado con España (ALQUEZAR en Teruel, 107 veces). **Diez
  apellidos**: la parte de los residentes con uno de los diez más frecuentes de su provincia, del 7,7 % de Lleida al
  34,5 % de Asturias (con los diez de España, el 17,3 %). **Tu apellido**: escribe el tuyo y el mapa pinta su ‰ en cada provincia donde
  está entre los 50 más frecuentes, en una escala fija; el panel da su puesto en España, cuántos lo llevan de primero,
  de segundo y de ambos, y enlaza con su tabla completa en el INE. Enlace: `#lens=apellido&apellido=ALQUEZAR`. El
  apellido más característico de la provincia entra en la pista 5 del juego diario. Nueva fuente `ine_apellidos` en
  el Almanaque (A98, E287-E289, F119).
- Lentes **Espera quirúrgica** y **Espera para el especialista** (Vida diaria, detrás de Urgencias), del Sistema de
  Información sobre Listas de Espera del SNS (SISLE-SNS) del Ministerio de Sanidad: los días de media que ya llevaban
  esperando los pacientes en lista el 31 de diciembre de 2025, por comunidad autónoma, de 0 a 180 días. España, 122
  días para operarse y 102 para la primera consulta; Andalucía, 173 y 136; Madrid, 50 y 68. El tooltip da por
  comunidad los pacientes, la tasa por 1.000 personas con tarjeta sanitaria, la proporción de más de seis meses o 60
  días, la especialidad con más espera (entre las de 100 pacientes o más) y la serie de diciembre desde 2019. La nota
  dice que son días ya esperados, no el tiempo hasta la operación, y que cada comunidad aplica sus propios criterios de
  cómputo. Novedades gana un elemento: 122 días a 31-12-2025, 4 menos que un año antes (126), con las comunidades que
  más subieron y bajaron entre las que tienen 5.000 pacientes o más en lista. Los informes en PDF se leen a mano con `tools/sisle_pdf.py`, que cuadra cada tabla con la
  fila del SNS; el de diciembre de 2025 en su edición rectificada. Nueva fuente `sisle_listas_espera` en el Almanaque.
  No entra en el juego diario ni en Unciv (E290-E295, F120-F122).
- Lentes de **chimeneas** (grupo de riesgos, detrás de las del aire): las toneladas de CO₂, NOx, SOx, PM10, NH₃ y CH₄
  que cada complejo industrial declaró haber emitido al aire en 2024 al Registro PRTR-España, sumadas por hexágono, y
  una marca por complejo en el punto que publica el registro, con su forma por sector y su tamaño por cantidad. Un
  punto que no cae en el municipio del complejo (o a menos de 5 km) lo deja fuera del mapa, salvo que cuadre con el
  signo de la longitud cambiado, que se corrige y se dice. Solo
  declaran las actividades del anexo I del RD 508/2007 por encima de su umbral de capacidad: faltan el tráfico, las
  calefacciones, casi todo el campo y la industria pequeña, y un hexágono sin chimenea no está libre de emisiones. Es lo
  que sale, no lo que se respira; eso lo miden las lentes de calidad del aire. El panel elige contaminante y sector, da
  el total declarado, la parte de cada sector y los diez que más declaran; el tooltip da cada cifra con cómo se obtuvo
  (medida, calculada, estimada). Las granjas intensivas salen sin nombre. Enlace: `#lens=chimeneas_co2&sector=1`. Nueva
  fuente `miteco_prtr` en el Almanaque. No entra en el juego diario ni en Unciv (E296-E302, A99, F123).
- Lente **Vías pecuarias** (Territorio, detrás de Ganado principal) e interruptor **Cañadas reales** en el menú Mapa
  (apagado por defecto; enlace `#layers=…,canadas`; al elegir la lente se enciende). La lente da los km de vía pecuaria
  de cada hexágono según la Red General de Vías Pecuarias del Ministerio (2024), con el recuadro partido en cañada,
  cordel, vereda y colada y otras vías, y la vía más larga; un camino que dos municipios dibujaron cada uno en su linde
  cuenta una vez, y los descansaderos y abrevaderos no cuentan. La cifra de España es la media de los hexágonos de las
  provincias cubiertas, y la leyenda lo dice. Galicia, Asturias, Cantabria, el País Vasco, Baleares,
  Canarias, Ceuta, Melilla y las provincias de Zamora, Barcelona, Girona y Lleida salen «sin datos», nunca 0: la capa
  no las trae o casi. A escala de país, con la lente puesta, las cañadas son una línea fina y el puntero da la cifra
  del hexágono. El interruptor dibuja los quince itinerarios de la Red Nacional del Real Decreto 925/2026 en
  banda de terracota, ancha para las cañadas reales y estrecha para los grupos del Pirineo y del Mediterráneo; el
  recuadro da el nombre local y los km del decreto frente a los de la capa, y las cifras exactas van plegadas.
  Expediciones: el hexágono con más vía pecuaria de cada comunidad con todas sus provincias cubiertas. En el mod de
  Unciv, las casillas por las que pasan los itinerarios empiezan con camino; un pasto con camino da +1 de comida, y los
  caminos no cuestan oro hasta la Rueda y desde entonces la mitad (convención, probada en partidas automáticas con
  Unciv 5.0.1). Nueva fuente `miteco_vias_pecuarias` en el Almanaque. No entra en el juego diario (A174, A175,
  E461-E464, F170).
- Interruptor **Gasoductos y oleoductos** en el menú Mapa (apagado por defecto; enlace `#layers=…,tuberias`): los
  gasoductos y los oleoductos de OpenStreetMap en los enlaces entre hexágonos desde la vista de España (finos hasta la
  de región), al lado contrario del tren, el gas en violeta y el petróleo en marrón oscuro, a trazos donde van bajo el
  mar (Denia-Ibiza-Mallorca, Medgaz y el gasoducto del Magreb hasta las costas de Argelia y Marruecos, el ramal a
  Poseidón). Las 7 plantas de regasificación y las 6 conexiones internacionales de gas llevan un glifo y, en el
  tooltip, la capacidad técnica firme que Enagás GTS declara a ENTSOG, con sus fechas si tiene fin (Irún y Larrau
  comparten la de VIP Pirineos; Tui y Badajoz, la de VIP Ibérico). Las tuberías no llevan capacidad porque nadie la
  publica en abierto. Con el interruptor encendido, el menú da la clave de los símbolos y, plegado, cómo está hecho y
  los documentos que cita. OSM tiene como mucho el 86 % de los 13.361 km de gasoductos de transporte que declara
  Enagás GTS y como mucho el 84 % de los más de 4.000 km de oleoductos de Exolum; `check` lo mide en cada build.
  Fuentes nuevas `osm_tuberias`, `entsog_capacidad` y `wikidata_gnl` en el Almanaque. No entra en el juego diario
  ni en Unciv (A100, E303, E304, F124-F127).
- Lente **Pago a proveedores** (grupo Hacienda pública, detrás de la deuda del ayuntamiento): los días que tarda
  cada ayuntamiento en pagar a sus proveedores, según el periodo medio de pago que comunica a Hacienda (septiembre de
  2026 para las 106 ciudades del modelo de cesión, 3.º trimestre para las demás). La leyenda marca el plazo legal de
  30 días, que cuenta por lo general desde que se aprueba la factura, y los colores pasan de verde a naranja justo
  ahí. 1.689 ayuntamientos no lo comunicaron y quedan sin cifra. El consejero de Economía añade dos casillas y una
  vista por provincias con la parte que lo comunica y la que pasa de 30 y de 60 días. Nueva fuente
  `pmp_entidades_locales` en el Almanaque. La cifra está solo en la lente y en el consejero: no entra en el panel de
  provincia, el juego diario ni Unciv (E305-E307, A101, F128).
- Lentes **La red de tren en {año}** y **Llegada del tren** (grupo Vida diaria, detrás de «Horas a Madrid en
  tren»): la red de tren de España al final de cada año de 1848 a 2023, de la base histórica de la Universitat de
  Lleida (Esteban-Oliver y Martí-Henneberg, CC BY 4.0). La primera pinta cada hexágono con estación abierta, solo
  con vía o que perdió el tren, con las vías del año por ancho y las estaciones encima; la segunda, el año de la
  primera estación de cada hexágono. El panel lleva la franja de km abiertos por año y ancho, deslizador, paso de año
  o década, reproducir (350 ms de pausa tras pintar cada año, medio segundo por año en la medida de A91), los tramos
  que abren y cierran cada año y las notas: faltan Pajares y Plasencia-Badajoz, Canarias, Ceuta y Melilla salen sin
  datos, y cuatro años de alta velocidad se corrigen con notas de La Moncloa. Enlace: `#lens=rail_year&tren=1900`. Nueva fuente `ferrocarril_historico` en el Almanaque y nuevo
  `core/lcc.py` (Lambert cónica conforme). No entra en el juego diario, en Unciv ni en los consejeros (E266-E269,
  A91, A92, F110, F111).
- Lente **Batallas y asedios** (grupo de patrimonio, detrás de los castillos): las 1.000 batallas, batallas navales y
  asedios que Wikidata sitúa en la España actual, de 228 a. C. a 1939, contadas por hexágono en una década, un siglo o
  todas las épocas, con la misma escala de color en cualquier ventana. El panel tiene la tira de batallas por década o
  siglo, un deslizador con anterior, siguiente y «Reproducir», y la lista por fecha: fecha, nombre con enlace a
  Wikipedia (o a Wikidata si no hay artículo), tipo, municipio o «frente a la costa de…» y la guerra de la que forma
  parte. Un clic vuela al hexágono. Abre en la década de 1810, la que más tiene. No muestra bandos, vencedores ni
  bajas, y dice por qué. Las fechas julianas que el servicio de consultas devuelve en gregoriano vuelven al juliano
  (las Navas de Tolosa, 16 de julio de 1212). Enlace: `#lens=batallas&batallas_anio=1808&batallas_paso=100`. Enlaces
  cruzados con «¿Quién vivía en…?». La cuarta pista del juego diario da el tipo y el año de una batalla del hexágono
  («Aquí se combatió: Asedio (1809)»), sin su nombre, que delataba el lugar, y sin cambiar los días. Nueva fuente `wikidata_batallas` en el Almanaque (E270-E308, A93-A104, F112, F113).
- **Clasificación del suelo** de los planes municipales, del Sistema de Información Urbana (SIU) del Ministerio de
  Vivienda. Tres lentes en el grupo Tierra: **Suelo urbano** y **Suelo urbanizable**, la parte del suelo clasificado
  de cada hexágono que es de esa clase, medida sobre los polígonos del SIU (un hexágono tiene dato cuando el SIU
  clasifica al menos la mitad de su tierra), y **Antigüedad del planeamiento**, los años desde que se aprobó la figura
  vigente del municipio (Plan General, Normas Subsidiarias o Delimitación de Suelo Urbano; 1.137 municipios no tienen
  ninguna). 5.951 de 8.132 municipios tienen mapa en el SIU: el 98,6 % de la población y el 82 % del territorio. En 761
  de ellos el plan del mapa no es la figura vigente que fecha la antigüedad, y las descripciones lo dicen. El
  consejero de la tierra gana una sección con las proporciones de España, las provincias por suelo urbanizable, las
  figuras de planeamiento por tipo y década, la fecha de los datos del SIU y qué es cada clase según la ley. Nueva
  fuente `siu_clases_suelo` en el Almanaque. No entra en el juego diario ni en Unciv (E275-E277, A94, F114).
- Lente **Incendios día a día** (grupo de riesgos, detrás de Incendios): los 24 incendios de 10.000 ha o más que el
  EFFIS cartografió de 2016 a 2025, tal como los vieron los satélites VIIRS de la NASA (Suomi NPP y NOAA-20, píxeles de
  375 m, ficheros anuales de FIRMS). Cada hexágono toma el día del incendio en que el satélite vio fuego en él por
  primera vez. El panel reproduce un incendio día a día («▶ Día a día»): los focos de cada pasada dentro del perímetro
  final del EFFIS, coloreados sobre los días de ese incendio y con los del día recuadrados en cian, la línea del día con focos, pasadas y acumulados, la potencia de cada pasada, un
  gráfico de focos por día, las fechas del EFFIS y la lista de incendios (un clic vuela a cada uno). Cada incendio se
  abre entero, y el mapa vuela a él si el enlace no trae cámara. Las reglas dicen
  que un foco es el centro de un píxel con fuego al pasar el satélite, no el frente ni lo quemado, y que un día sin
  focos no quiere decir que el fuego estuviera apagado. Enlace: `#lens=incendios_dia&incendio=203513&incendio_dia=2022-06-17`.
  Nueva fuente `nasa_firms_viirs` en el Almanaque. No entra en el juego diario ni en Unciv (E278-E281, A95, F115, F116).
- Lente **En coche** (Vida diaria, detrás de Horas a Madrid en tren) y panel **De A a B en coche**: el tiempo en coche
  sin tráfico desde un hexágono (Madrid si no se elige otro) hasta todos los demás, por las carreteras de
  OpenStreetMap a las velocidades del perfil de coche de OSRM. El panel elige salida y llegada en el mapa o entre las
  86 áreas urbanas y da el tiempo, los km, las dos carreteras con más km, los lugares por los que pasa y la ruta en el
  mapa; la nota dice cuánto añade pasar por los puntos de salida (mediana 3,2 %) y cómo se compara con OSRM (0,94) y
  con CartoCiudad (0,91); junto a cada tiempo, que el mapa va a 0,8 del límite (96 km/h en una autovía con límite
  120; media de sus autovías, 90,2 km/h). Pestaña de juego «¿Cuánto se tarda?» entre dos de 85 áreas urbanas, con su
  propia pareja: no cambia la ruta ni el enlace y oculta los tiempos de la lente hasta responder. Enlace:
  `#lens=coche&desde=28079&hasta=46250`. Nuevas fuentes `osm_carreteras` (Geofabrik) y 40 trayectos largos en
  `osrm_contraste` (más Madrid–València como ejemplo). `check` lista en una NOTE las 2.579 rutas de CartoCiudad que tardan más del doble que el modelo.
  No entra en el juego diario ni en Unciv (E255-E258, A86, A87, F106, F107).
- **Maravillas españolas en el mod de Unciv**: una ciudad puede construir siete monumentos de España como maravillas
  (Torre de Hércules, Acueducto de Segovia, Mezquita-catedral de Córdoba, Catedral de Santiago de Compostela,
  Monasterio de El Escorial, Basílica de la Sagrada Familia y Museo Guggenheim Bilbao), cada una con su icono. Nombre,
  fecha y sitio salen de Wikidata; la era sale de la fecha, y coste, tecnología y efectos son los de una maravilla de
  Civilization V de esa era y del mismo tipo, como dice su página de la Civilopedia en español y en inglés. La
  comunidad donde está cada monumento lo construye un 20 % más rápido, también Andalucía la Alhambra que ya trae
  Unciv. Nueva sección «Maravillas» en `jugar.html`, `play.html` y el README del mod, y nueva fuente
  `wikidata_maravillas` en el Almanaque. El mapa web, el juego diario y Estados Unidos no cambian (E259-E261, A88,
  F108).
- Lente **Avisos naranja y rojo** (grupo de riesgos, detrás de las del aire): los días de cada año en que AEMET tenía
  en vigor un aviso naranja o rojo para cada una de sus 182 zonas de avisos, desde el 18 de junio de 2018 hasta el 29
  de noviembre de 2026, del archivo de avisos CAP de AEMET OpenData. Manda siempre el último boletín, así que un aviso
  retirado antes de empezar no cuenta. El panel elige año (con «Año a año»), nivel (naranja o rojo, solo rojo) y
  fenómeno; da las zonas con algún día, los días de zona de España por año, las cinco fechas con más zonas en aviso y
  las diez zonas con más días, y avisa de que son avisos emitidos con umbrales propios de cada zona y de los cambios
  del Plan Meteoalerta. Los avisos costeros se pintan en los hexágonos de costa. Enlace:
  `#lens=avisos&avisos_anio=2024&fenomeno=lluvias&nivel=rojo`. Nueva fuente `aemet_avisos` en el Almanaque. No entra
  en el juego diario ni en Unciv (E240-E244, A80, A81, F100, F101).
- Panel **Migraciones** (grupo Población, detrás de Nacidos en el extranjero), con tres pestañas del último año de la
  Estadística de Migraciones y Cambios de Residencia del INE (2024). **Migración interior**: llegadas menos salidas
  con otros municipios de España por 1.000 habitantes; ganan el anillo de Madrid, los alrededores de Valencia, Toledo
  y Guadalajara. En el mapa, las tasas más bajas son las de los municipios de menos de 5.000 habitantes de Soria
  (−11,0 por 1.000), de Jaén (−5,2) y de Cádiz (−4,4); por provincias, con las demás provincias pierden más Melilla
  (−9,6), Soria (−6,5), Jaén (−3,9) y Cuenca (−3,2). **Migración exterior**: lo mismo con el extranjero, en la misma
  escala (±18 por 1.000), para ver que España crece por fuera (+12,8 por 1.000) y dentro solo se reparte. Los
  municipios de 5.000 habitantes o más llevan su saldo y los demás de cada provincia van juntos. **Entre provincias**:
  se elige una provincia (Madrid al abrir; un clic en el mapa, la lista o el desplegable) y las demás se pintan por
  cuántos llegaron de cada una, cuántos se fueron (del color claro, pocos, al oscuro, muchos) o el saldo, con arcos a
  sus ocho mayores; un clic en el nombre de una ciudad elige su provincia. El tooltip da las dos direcciones («De
  Toledo a Madrid: 14.136 · de Madrid a Toledo: 19.343»), y el panel, el resumen y el reparto por nacionalidad.
  Enlace: `#lens=migration_flows&prov=42&flujo=salen`. Nueva fuente `ine_migraciones` en el Almanaque. No entra en el
  juego diario ni en Unciv (E211, E212, E213, F80, A64).
- Lentes **Población proyectada** y **Mayores de 65 proyectados** (grupo Población, detrás de Nacidos en el
  extranjero), de las Proyecciones de Población 2026-2076 del INE (17 de junio de 2026): el cambio de población de cada
  provincia desde 2026 y su proporción de 65 años o más, año a año hasta 2041. El panel avisa de que es el escenario
  del INE si siguen las tendencias actuales y no una previsión, da España ese año, la provincia que se toque en el
  mapa, las cinco provincias que más crecen y las cinco que más pierden (Guadalajara +18,9 %, Zamora −8,1 % en 2041), o
  en la vista de mayores las cinco con más y con menos mayores de 65, y los ocho escenarios del INE para España
  hasta 2076: con saldo migratorio nulo serían 46,8 millones en 2041 en vez de 53,8. Cada hexágono toma el valor de su
  provincia, porque el INE no proyecta municipios. El enlace guarda el año (`#lens=proyeccion_poblacion&horizonte=2035`).
  Nueva fuente `ine_proyecciones` en el Almanaque. En castellano e inglés; el mapa de EE. UU. no la tiene (E196, A60,
  F75).
- **Novedades** en la barra superior: lo que cambió en la última entrega de nueve fuentes frente a la entrega que su
  editor compara. Embalses frente a la semana anterior (58,6 % la semana del 24 de noviembre de 2026, 1,6 puntos más); viviendas
  turísticas frente al mismo mes de un año antes (341.001 en mayo de 2026, un 10,7 % menos); valor tasado frente al
  mismo trimestre (2355,0 €/m², un 12,5 % más); Padrón (3804 de los 8132 municipios con cifra en los dos años
  perdieron población en 2024); incendios de la última temporada completa del EFFIS (401.266 ha en 2025, 4,1 veces
  la media de 2016-2024); cobertura a 100 Mbps; pasajeros de Aena; mercancías de Puertos del Estado, y PIB
  provincial a precios corrientes con la fase de cada estimación del INE (2024 provisional, 2025 avance). Cada
  tarjeta dice el periodo, la fuente y su fecha de descarga y si los datos son provisionales o experimentales. Un
  clic en la cabecera o en una línea marca en el mapa los sitios que nombra y vuela hasta ellos; cinco novedades
  ponen además su lente, que enseña el nivel de ahora, y la de embalses abre su panel en esa semana. Un punto en el
  botón avisa de las novedades que una construcción posterior añade a lo que este navegador ya vio (en la primera
  visita no hay punto), y `#novedades=<id>` enlaza una novedad. Se calcula al construir el mapa, sin fecha de
  construcción, y el mapa de EE. UU. no la tiene (E200, E201, E203, A62, F76).
- Aeropuertos: los pasajeros de 2024 salen del % de variación que publica Aena para cada aeropuerto, así que el
  tooltip («+3,0 % frente a 2024») y la columna del consejero de comercio ya tienen cifra en España (E202).
- **Leyenda comparativa** (solo España). Al pasar el ratón por un hexágono, una marca sobre el histograma y la línea
  «Este hexágono: 16.159 € · por encima del 78 % de los hexágonos» (redondeado hacia abajo; en los extremos, «el valor
  más alto» o «el valor más bajo»), con «(un 18 % tiene lo mismo)» cuando muchos empatan, como los ceros de las lentes
  de recuentos («Museos en este hexágono: 0 · el valor más bajo (un 83 % tiene lo mismo)»). Una marca dorada «ES» y la
  línea «España: 15.954 € (media por habitante de los municipios con dato)» en las 26 lentes con cifra de España, que
  sale de la fuente de cada lente (esperanza de vida al nacer: tabla 1414 del INE, 84,01 años en 2024). El botón «Por
  habitante» cuenta personas en vez de hexágonos en el histograma y en los porcentajes, con los residentes del Padrón de
  2025 que ya reparte la lente de población. Con una provincia elegida, también desde un enlace, sus barras van en
  contorno sobre las de España. En las lentes de categorías se marca la del hexágono y lo que pesa («Solo castellano ·
  78 % de los hexágonos»). En el móvil no hay pase del ratón y la ficha de la provincia tapa la leyenda: la línea del
  hexágono y el contorno son solo de escritorio. El mapa de EE. UU. no cambia (E204, E205, A63, A68, F77).
- Grupo de lentes **Hacienda pública**, detrás de Prosperidad, con cinco lentes por municipio. **IRPF por
  declaración** (cuota resultante de la autoliquidación del ejercicio 2024 ÷ declaraciones; territorio de régimen
  fiscal común, sin el País Vasco ni Navarra y con los no residentes, 5.395 €) e **IRPF sobre la renta bruta**
  (16,2 %), de la estadística por municipios de la AEAT: los 2.912 municipios de más de 1.000
  habitantes con su cifra y los demás con la del grupo de su provincia; el País Vasco y Navarra quedan en blanco con el
  motivo escrito, porque allí el impuesto lo gestionan las haciendas forales. **Gasto del ayuntamiento** e **Impuestos
  y tasas locales** por habitante, de las liquidaciones de 2024 de Hacienda (CONPREL), para los 6.855 ayuntamientos que
  la enviaron; y **Deuda del ayuntamiento** por habitante a 31 de diciembre de 2025, de los 8.132 (España, 330 €). El
  tooltip da una línea por municipio, en euros enteros. El consejero de Economía suma un apartado «Hacienda», después
  de las fuentes del PIB: fichas de España, tabla por provincia en euros o en porcentaje (IRPF sobre la renta bruta y
  parte de los habitantes que cubren las liquidaciones) y el gasto por áreas de España o de la provincia pulsada
  (E136–E140, F55–F57). lenses.json crece 0,69 MB (63 kB comprimido) y lenses.en.json 50 kB (2 kB): las líneas del
  tooltip van en `hacienda_irpf.json` (66 kB comprimido) y `hacienda_municipios.json` (172 kB), que se piden al abrir
  una de estas lentes (A46), y `hacienda.json` (20 kB) al abrir el consejero.
- `core/mdb.py` lee bases de Access 2007 (.accdb) y comprueba que lee todas las filas de cada tabla; `core/fetch`
  descarga muchos ficheros por una sola conexión, para la sede de la AEAT (A44, A45).
- Cuatro lentes de **trabajo** en Prosperidad. **Paro registrado** y **Afiliaciones**, mes a mes de enero de 2006 a
  octubre de 2026, por cada 100 residentes de 15 a 64 años (SEPE y Seguridad Social; residentes del Padrón y, desde
  2021, del censo). Al abrirlas, también desde un enlace, sale un panel con el mes, pasos de un mes y de un año, «Año a
  año» en el mismo mes, la cifra de España frente al mismo mes del año anterior (en las afiliaciones, junto a la fila
  nacional de la Seguridad Social, que suma las que no tienen municipio), su línea y la de la provincia pulsada en la
  misma escala; la leyenda y el tooltip dicen el mes que pinta el mapa, el enlace guarda el mes (`periodo=2013-02`) y
  la escala de color es la misma en todos los meses. **Peso del salario**: la parte de la renta
  bruta que llega en salarios (ADRH del INE, 2024). **Salario medio** por provincia de residencia (AEAT, 2025; sin los
  territorios forales). El consejero de Prosperidad enlaza las dos lentes mensuales desde su sección de paro (E141–E144,
  A47, F85–F89).
- **Valor del suelo** del Catastro en tres lentes: el valor catastral del suelo urbano por m² (Prosperidad; España,
  114 €/m²), la **antigüedad del valor catastral**, años desde la última valoración (2062 municipios con
  valores de 1990 o anteriores), y el **valor de la tierra rústica** por hectárea (Territorio). Son valores fiscales, no
  precios, y las descripciones lo dicen. Álava, Gipuzkoa, Bizkaia y Navarra quedan sin dato: llevan su propio catastro.
  El consejero de Prosperidad gana una sección «Suelo» con el valor catastral urbano de España (2,43 billones de euros
  en 40,2 millones de inmuebles; el 49 % es suelo) y las provincias por valor catastral o por precio del suelo vendido
  del Ministerio de Vivienda, que cubre también las forales. Fuentes nuevas `catastro_municipios` y
  `mivau_precio_suelo` en el Almanaque (E145, E146, F90, F91).
- Grupo de lentes **Gobierno** con las elecciones generales al Congreso de 1977 a 2023, una a una: la **candidatura
  más votada** en cada hexágono, la **participación** de los residentes en España (2023: 70,4 %; con los del
  extranjero, 66,6 %) y la **fragmentación del voto** en partidos efectivos (España, 4,1 en 2023). El panel elige la
  elección, pasa de una a otra o las recorre una a una, y da la cifra de España de la lente que se ve, las cinco
  candidaturas con más votos, si los datos son oficiales (desde 2000) y qué municipios del fichero no llegan al mapa.
  El tooltip nombra la lista que se presentó en el hexágono («PSC (PSOE)»). Ver la última elección no descarga los
  resultados de las otras; mientras llegan, el panel dice qué está cargando. Los resultados son los del Ministerio del
  Interior por municipio, repartidos entre los hexágonos como la población y llevados a los municipios de hoy con los
  cambios de municipio del INE. Los colores de las listas son una convención, de la tabla de Wikipedia. Los ficheros
  del Ministerio se descargaron con un navegador (su servidor no deja pasar a los programas) y quedan fijados por su
  SHA-256 (E121-E123, A40, F50, F51).
- «Adivina el hexágono»: la pista 2 da la participación en las últimas generales cuando el hexágono se aleja 10
  puntos o más de la de España. Los días ya fijados no cambian (E124).
- Grupo de lentes **Gobierno** con **Satisfacción con la vida** y **Confianza en los demás**: la proporción de
  residentes de 16 años o más que puntúan de 7 a 10 su vida (España, 71,6 %) o su confianza en la mayoría de la gente
  (50,0 %), por comunidad autónoma, de la Encuesta de Condiciones de Vida del INE de 2025. El mapa pinta si la
  comunidad está por encima o por debajo del resto de España más allá del margen o si no hay diferencia clara; el
  tooltip da la proporción, el margen al 95 %, la muestra y la serie desde 2021. El margen sale de los microdatos y
  se ensancha con el efecto de diseño (1,44) que dan los errores del propio INE para la renta (anexo 3 del informe de
  calidad de la EU-SILC en Eurostat). Ceuta y Melilla quedan en blanco: con unas 450 personas, su margen pasa de 9
  puntos. Nueva fuente `ine_ecv_bienestar` en el Almanaque (E226, F92).
- Unciv: Navarra, Illes Balears, Euskadi y Aragón, por encima del resto de España en satisfacción con la vida más allá
  del margen de la encuesta, tienen +1 de felicidad en cada ciudad. La página de jugar dice que la proporción es dato,
  el corte nuestro y la felicidad convención (E227).
- Lentes de **contaminación del aire** (grupo de riesgos, detrás de Embalses): dióxido de nitrógeno y partículas
  finas (PM2,5), medias anuales de 2025, y los días de 2025 con ozono por encima de 120 µg/m³, en las 586 estaciones de
  la evaluación oficial del MITECO, con los valores como los da el libro (32 µg/m³, 9,4 µg/m³). Solo se colorean los
  359 hexágonos con estación, con la más alta de las suyas; en los demás la pista nombra la estación más cercana a 40
  km o menos. Cada estación se ve en su punto, con la forma de su tipo (fondo, tráfico, industrial), también encima de
  los estandartes de las ciudades al acercarse; en el móvil, un toque en una estación o en un hexágono enseña su pista. En la
  escala, la marca del centro es la guía de la OMS de 2021 (en ozono, los 25 días del objetivo de la UE) y la de
  arriba el límite de la UE desde 2030. El panel filtra por tipo de estación, cuenta cuántas pasan de cada valor (NO₂:
  268 de 530 sobre la guía de la OMS, ninguna sobre el límite actual de 40), compara con 2019 (mediana de NO₂ de 15 a
  11 µg/m³ en 426 estaciones) y lista las 10 más altas; al pulsar una, el mapa vuela a ella y el panel enseña sus
  cifras, con su valor de 2019 (Plaza Elíptica, de 53 a 32 µg/m³). Enlace: `#lens=aire_no2&tipo=fondo` (E181-E186,
  A56, A57, F70, F71).
- **Clima futuro** en Clima del mes: una fila de horizontes (observado 1991-2020, 2011-2040, 2041-2070, 2071-2100)
  y, con un horizonte, otra de escenarios (SSP1-2.6, SSP2-4.5, SSP3-7.0 y SSP5-8.5, con las palabras de AdapteCCa).
  Cada hexágono enseña el cambio del mes frente a 1971-2000 en la media de 11 modelos CMIP6 regionalizados
  (Escenarios-PNACC 2024, visor AdapteCCa): temperatura en °C, lluvia en %, heladas y noches tropicales en días, con
  una escala por variable para todos los meses, escenarios y horizontes. Se rayan los hexágonos donde menos del 80 %
  de los modelos coincide en el signo. El tooltip da el valor de los modelos en 1971-2000 y en el futuro (la lluvia en
  mm del mes, como lo observado), el cambio de la temperatura máxima media, el rango de los 11 modelos en el año y lo
  observado en 1991-2020; la tira de meses da el cambio de España (península e islas) mes a mes, con las bajadas en
  otro color, y en vez del diagrama de Walter-Lieth sale la tabla de la provincia con los tres horizontes y los
  cuatro escenarios. Mientras se cargan las proyecciones, el botón pulsado y el resumen lo dicen. Las
  horas de sol no tienen proyección. Enlace: `#lens=clima_temp&mes=7&horizonte=2041-2070&escenario=ssp245`
  (E228, A69, F93).
- Lente **Noches tropicales** en Clima del mes: los días con la mínima por encima de 20 °C en la rejilla ROCIO,
  de media de 1991 a 2020 (E229).
- Lente **Cultivos** (Territorio): el cultivo con más hectáreas de cada hexágono, en trece grupos, del Censo Agrario
  2020 del INE por comarca agraria. Las hectáreas de cada comarca se reparten entre sus hexágonos según CORINE 2018:
  el olivar en olivares, el viñedo en viñedos, los frutales en frutales, el arroz en arrozales y los herbáceos en
  tierras de labor. Jaén sale entera de olivar, A Coruña de forrajes y la huerta valenciana de cítricos. El tooltip
  da la comarca y sus tres cultivos mayores según el censo; la nota dice que el reparto es un modelo (E151, F60).
- Lente **Regadío** (Territorio): la parte regable de la superficie agrícola al aire libre (con los pastos) de cada
  comarca agraria (Censo Agrario 2020). España, 14,7 %; la huerta valenciana pasa del 85 %. Cada hexágono lleva la
  cifra de su comarca, y la leyenda lo dice. El censo no pregunta el riego de los invernaderos, así que el Poniente
  almeriense sale con un 7 %: el tooltip añade sus 20.184 ha de invernadero, fuera de la cifra (E152).
- Unciv: **trigo** y **algodón**, recursos del juego base, en las comarcas agrarias que más hectáreas siembran de
  cada uno por km² (al menos 4 veces la media de España, como los caballos). El trigo va a 18 casillas de Castilla, La
  Rioja, Navarra, Cataluña y las campiñas de Sevilla y Cádiz; el algodón solo cabe en pradera o llanura inundable y
  queda en una, la marisma del Guadalquivir. Las ventajas de las comunidades no cambian (E154).
- Consejero de la tierra: sección **Cultivos de España**, solo en el mapa de España. Una barra con las hectáreas de
  cada grupo según el censo (cereales, 6,2 millones; olivar, 2,5); al pasar por un grupo se iluminan los hexágonos
  donde encabeza, y dos botones abren las lentes de cultivos y de regadío (A48).
- «Adivina el hexágono»: la pista 2 dice el cultivo del hexágono en el mapa («Cultivo en el mapa: Frutos secos» en
  Guadix). El hexágono de cada día no cambia; la pista 2 de todos los días gana el cultivo (E153).
- Lentes **Ganadería** y **Ganado principal** en Territorio, del Censo Agrario 2020 del INE por comarca agraria. La
  primera da las unidades ganaderas (UGT) por km² de la comarca (España, 32,9; arriba, Urgel, Segriá y Osona); la
  segunda, la especie con más UGT: porcino en 2.495 hexágonos, bovino en 1.979, ovino en 759. El tooltip nombra la
  comarca y da qué parte de las UGT es de esa especie. Por comarca y no por municipio porque el INE oculta un cuarto de los
  municipios. Ceuta y Melilla salen sin dato, como las publica el INE (E230, F94).
- Unciv: el ganado va también a las comarcas con al menos 3 veces la densidad de bovinos de España, y el mapa pasa de
  5 a 15 casillas de ganado, en Salamanca y la dehesa extremeña. El norte sigue sin ganado: Unciv solo lo deja en
  pradera. Las comarcas del censo (caballos y ganado) se colocan después de los demás recursos y miden su densidad
  sobre la superficie de la comarca (E231).
- «Adivina el hexágono»: la pista 2 dice el ganado principal de la comarca (E232).
- Lentes **Tráfico** y **Camiones** (detrás de Horas a Madrid en tren): la intensidad media diaria de 2024, de
  todos los vehículos o de los pesados, del tramo más cargado de cada hexágono, en la Red de Carreteras del Estado
  (Mapa de Tráfico del Ministerio de Transportes) y en la red principal de Navarra (IDENA). Mientras están abiertas,
  la red aforada sustituye a las carreteras de Natural Earth, en cuatro grosores; el tooltip dice cada tramo, sus
  vehículos, la parte de pesados y la estación de aforo (permanente, de peaje con los datos de la concesionaria, o de
  cobertura con 2 días de aforo al año y los pesados estimados). Un tramo cuya parte de pesados triplica la de las
  estaciones vecinas lo señala, como el de la A-7 en Málaga (50 % frente al 9 % y el 4 %). El País Vasco, Baleares y
  Canarias quedan fuera y la lente lo dice. El Maestre del Comercio suma un bloque de vehículos pesados en la red del
  Estado junto a las toneladas de la EPTMC (E166, E167, A52, F65, F66).
- Lentes **Hospital** y **Urgencias**, en Vida diaria: minutos en coche desde la capital de cada municipio hasta el
  hospital general público más cercano (321 del Catálogo Nacional de Hospitales 2025, los de un organismo público o con
  concierto de red de utilización pública, más el Espitau Val d'Aran) y hasta las urgencias más cercanas (esos
  hospitales o uno de los 1.956 puntos de atención urgente extrahospitalaria del ministerio). Las rutas son del servicio
  de CartoCiudad (IGN), sin tráfico; los hospitales están en su posición de OpenStreetMap, cuando su nombre coincide en
  algo más que el nombre del pueblo, o en su dirección según el geocodificador de CartoCiudad, y un punto de urgencias
  de otro núcleo va a ese núcleo, nunca a la capital. La nota de cada lente da la parte de los residentes a más de 30
  min y de 1 h del hospital (13,7 % y 3,0 %), y a más de 15 y 30 min de urgencias (3,7 % y 0,55 %), y cómo se comparan
  los tiempos con OSRM sobre OpenStreetMap en 50 rutas de muestra (mediana 0,98; 5 pasan de 1,5 veces); el tooltip
  nombra el destino que tienen más cerca la mayoría de los vecinos del hexágono (E235, E236, E168, A73, A74, F96, F97, F67–F69).
- Grupo de lentes **Energía**, detrás de Fauna. **Viento**: la velocidad media a 100 m del Global Wind Atlas 4.0,
  media de su vista de 1 km en la tierra de cada hexágono (el mar no cuenta); de 2,4 m/s a casi 10 en Fuerteventura,
  unos 4,5 en Madrid y Sevilla y más de 8 en el valle del Ebro. **Irradiación solar**: los kWh/m² del año en
  horizontal de PVGIS 5.3 (satélite SARAH-3, 2005-2023), de unos 1140 a 2180 en las cumbres de Tenerife.
  **Potencia renovable**: los MW eólicos, solares, hidráulicos sin bombeo y de biomasa en servicio en cada hexágono
  según powerplantmatching, 86,5 GW en 2866 centrales; en gris, los hexágonos sin ninguna. El tooltip las nombra de la
  mayor a la menor, sin repetir la que ya nombra el icono del hexágono, y en el móvil sale con un toque. La
  descripción pone al lado las cifras de Red Eléctrica de 2025: eólica, fotovoltaica e hidráulica (17,0 GW contra
  10,5, y por qué). En Canarias la lista está muy incompleta (72 MW contra los 1173 de Red Eléctrica) y la leyenda lo
  dice. Dos parques canarios que powerplantmatching situaba en Granada y el complejo de Trillo, que contaba dos veces,
  se corrigen a mano con su fuente (F63). El consejero de energía tiene una tabla nueva, «Viento, sol y potencia por
  provincia», que lleva el mapa a la provincia pulsada. Fuentes nuevas `global_wind_atlas` y `pvgis_irradiacion` en el Almanaque; el
  pipeline lee ya GeoTIFF y Zstandard sin instalar nada. El Global Wind Atlas se baja a mano salvo con
  `GWA_DOWNLOAD=1`, porque sus condiciones de uso no permiten robots (E233, E234, F95, F61–F63, A71, A72).
- Tres lentes de **COVID-19 por provincia** en el grupo de riesgos, detrás de Embalses: casos notificados,
  hospitalizaciones y defunciones notificadas por 100.000 habitantes, semana a semana del 6 de enero de 2020 al 26 de
  junio de 2023, de los ficheros definitivos de la RENAVE (ISCIII), consolidados a 5 de julio de 2023. Los casos
  acaban la semana del 21 de marzo de 2022: desde el 28 solo se notifican los de 60 años o más. El panel da España en
  número y por 100.000 (con casos, la incidencia a 14 días), su línea con las dos fechas en que cambió la vigilancia,
  las provincias de mayor a menor, los registros sin provincia y de qué fecha sale cada cifra. Sin modelo ni
  estimaciones; no entra en el juego, en Unciv ni en los consejeros. Enlace: `#lens=covid_hosp&semana=2020-03-23`
  Licencia: el régimen general de reutilización del sector público, con la cita de la RENAVE y la fecha (E237-E239,
  A75, F98).
- **Personajes en el tiempo** y **Embalses** en el móvil: el panel tapa la leyenda, así que lleva la clave de color
  con su rótulo. En Cuántos, la escala (≤ 1, 6, ≥ 36 personajes por hexágono); en Por oficio, los oficios que
  encabezan al menos un hexágono ese año (5 en el año 1000, 15 hoy), y «Nadie vivo en…» en los años sin ninguno; en
  Embalses, la escala del agua embalsada (0 %, 50 %, ≥ 100 % de la capacidad). Las claves del sol y del clima llevan
  ahora también su rótulo a la vista (A35, A36).
- Grupo de lentes **Longevidad**, detrás de Vida diaria: la esperanza de vida al nacer (pasa aquí), el
  **sobreenvejecimiento** (de 85 años o más entre los de 65 o más; España, 15,6 %), los **centenarios** por 10.000
  (España, 3,66), los dos suavizados hacia la cifra de España para que una aldea no gane con unos pocos vecinos, la
  **esperanza de vida a los 65** (España, 21,87 años en 2024; el tooltip da hombres y mujeres) y las **zonas de
  longevidad**: los hexágonos que se tocan con las tres medidas en lo alto, comparadas con el decimal que enseña cada
  lente. Por hexágonos son sobre todo la meseta del Duero y Ourense; por residentes, Madrid y Barcelona, que reúnen el
  72 %. La leyenda lista las seis zonas más pobladas y lleva el mapa a cada una. En el móvil, con estas lentes, un
  toque en un hexágono enseña su tooltip y la leyenda ampliada, la descripción. Del Censo anual de población del INE
  de 2026 (provisional) y sus Indicadores Demográficos Básicos de 2024 (E107, E108, F44).
- «Adivina el hexágono»: la pista 2 dice «Muchos centenarios» cuando el hexágono tiene 1,5 veces la tasa de España o
  más. Los días ya fijados no cambian (E109).
- Unciv: Castilla y León, la comunidad con mayor proporción de mayores de 85 entre los de 65 o más (19,2 %), crece un
  10 % más rápido. La página de jugar dice que el índice es dato y el crecimiento convención (E110).
- Unciv: Galicia juega con peces, Extremadura con cerdo ibérico, Asturias con carbón y Castilla y León con ovejas, elegidos a mano en vez de por la regla (que les daba hierro, piedra, caballos y uranio). La página de jugar lo dice (E90).
- Lente **Embalses** (grupo de riesgos, junto a la de incendios): el agua de cada cuenca la semana elegida, en % de su capacidad, desde el 5 de enero de 1988 hasta la última semana del Boletín Hidrológico del MITECO, con un anillo por embalse que se llena según su reserva. Panel con deslizador semana a semana, año, «Año a año» (la misma semana de cada año), el mínimo de la serie (7 de noviembre de 1995, 24,8 %), el máximo (7 de mayo de 2013, 85,8 %), la línea de España desde 1988, las cuencas de la más seca a la más llena y la serie de un embalse al pulsarlo. Siempre dice de qué semana es y que los datos son provisionales. 375 embalses en su punto del mapa del Boletín, 12 retirados situados con Wikidata y 15 sin posición; con España entera en pantalla solo se pintan los anillos de los grandes. Nuevas fuentes `boletin_hidrologico` y `wikidata_presas` en el Almanaque. El enlace guarda la semana y el embalse pulsado (`#lens=embalses&semana=1995-11-07&embalse=Alcántara`). En castellano e inglés; el mapa de EE. UU. no la tiene (E91, F37, A31).
- **Temporada de incendios en Unciv**. El mod trae un suceso: cada 5 turnos, cada civilización mayor puede sufrir un
  gran incendio en su territorio, más probable en colinas y montañas (unas 3 veces más por casilla que en el resto de
  la tierra), según el reparto por casilla de los 311 incendios de 500 ha o más que el EFFIS cartografió en España de
  2016 a 2025. Cuántos hay (uno por temporada para toda España, frente a unos 30 en el EFFIS) es convención del juego.
  Se elige entre pagar brigadas (60, 150 o 400 de oro según la era) o perder un 25 % de producción 5 turnos.
  Las páginas `jugar.html` y `play.html` y el README del mod separan el dato de cada convención del juego. El aviso
  sale en castellano o inglés según el idioma de Unciv (E95, F40, A32).
- **Clima del mes** (grupo Territorio): cuatro lentes, temperatura media, lluvia, días de helada y horas de sol, para el mes que se elija, con la misma escala los doce meses. Temperatura, lluvia y heladas salen de la rejilla diaria ROCIO de AEMET (5 km; 2,5 km en Canarias), promediada por spainciv de 1991 a 2020 en cada hexágono; las horas de sol solo están en las 76 estaciones que las miden, cada una con un disco que se ve desde la vista de España, y el resto de hexágonos nombra la más cercana. El tooltip dice de dónde sale cada cifra y, donde hay estación, da también su normal OMM 1991-2020 (Burgos Aeropuerto, enero: 3,6 °C). El panel lleva la tira de meses con la normal de la España peninsular (con el sol y las heladas, la estación con más y con menos), la escala de colores en el móvil, donde el panel tapa la leyenda, el diagrama de Walter-Lieth de la provincia bajo el puntero o la que se toque con las normales oficiales de AEMET y sus doce meses (Córdoba, julio: 27,0 °C), y un enlace a las fiestas del mismo mes, que a su vez enlazan con el clima. El enlace guarda lente y mes (`#lens=clima_temp&mes=1`); `#mes=8` sigue abriendo las fiestas. Fuente: AEMET. En castellano e inglés; el mapa de EE. UU. no lo tiene (A33, E96, F41).
- **España por descubrir**, la niebla de guerra: en el menú Mapa, «Por descubrir» cubre de nubes la tierra que aún no has visto. Mientras está encendido, se despeja al dejar el ratón sobre un hexágono, al pincharlo o tocarlo, al buscar una ciudad o al jugar al juego del día, y cuanto más alejado está el mapa, más tierra despeja cada vez. Las lentes se ven a través de la niebla, y la selección y las marcas del juego quedan por encima; el minimapa también lleva la niebla. Un panel plegable cuenta el porcentaje de España explorado y el de cada comunidad, copia un texto con una casilla por comunidad y permite empezar de nuevo. Lo explorado se guarda en el navegador y se suma entre pestañas. En castellano e inglés; el mapa de EE. UU. no lo tiene (A29).
- **Álbum de provincias** en «Adivina el hexágono»: una pestaña nueva del panel colorea en la silueta de España la
  provincia de cada hexágono acertado, con una tira por comunidad autónoma que se marca en dorado al completarla. Cada
  provincia dice cuántos hexágonos tiene en el juego y cada cuánto sale (Segovia, una vez cada 176 días); Ceuta y
  Melilla no salen nunca y el álbum cuenta 50 provincias y 17 comunidades. El panel dice qué día quedaría completo ganando todas las partidas (desde el
  día 1, el 256). Se copia como texto o se descarga como tarjeta. `states.json` de España lleva la comunidad de cada provincia (E82).
- **Rutas comerciales de España**: el interruptor «Rutas comerciales» del menú Mapa dibuja las 30 mayores corrientes
  de mercancías por carretera entre las 15 comunidades peninsulares en 2025 (Encuesta Permanente de Transporte de
  Mercancías por Carretera, Ministerio de Transportes), en línea recta entre comunidades y con el grosor según las
  toneladas. La primera es Castilla-La Mancha ⇄ Madrid, 40,6 millones de toneladas. El tooltip da cada sentido y el
  recorrido medio. El Maestre del Comercio gana las toneladas entre comunidades, la lista de rutas, el detalle de
  cada una y una tabla de comunidades con sus socios, las mercancías que más envían y reciben, el saldo y el tráfico
  con el extranjero. Baleares, Canarias, Ceuta y Melilla salen con sus totales y sin rutas: la encuesta no publica
  sus flujos. El pipeline lee el .xls del Ministerio con un lector BIFF8 propio (A30, F36).
- **Fauna**, un grupo de lentes nuevo detrás de Territorio: dónde se notificaron el lince ibérico, el oso pardo, el lobo,
  el águila imperial ibérica y el quebrantahuesos en 2013-2018. Cada hexágono muestra qué parte cae en las cuadrículas
  de 10 km donde el MITECO notificó la especie a la UE para ese periodo (lince en 272 hexágonos, oso en 419, lobo en
  943, águila en 867, quebrantahuesos en 244). La nota de la leyenda, también en el móvil, da la edad de las
  cuadrículas, la última cifra del censo y que una cuadrícula vacía no prueba que no esté. El lince y el lobo citan su
  censo (2.269 linces en 2025; 333 manadas en 2021-2024 y, para 2019-2024, 1.357 cuadrículas de presencia estable del
  lobo) y las comunidades a las que no llegan las cuadrículas de 2013-2018. Los nombres de las lentes ya no se cortan en
  el selector: pasan a dos líneas. En una barra estrecha, una lente sin icono propio muestra su emoji en lugar de un
  botón vacío. En castellano e inglés; el mapa de EE. UU. no tiene estas lentes (E94, F38, F39).
- **Horas a Madrid en tren**, una lente de Vida diaria: en cada hexágono, el viaje programado más corto a Madrid el
  miércoles 9 de diciembre de 2026, desde la mejor estación a 30 km o menos, más el camino hasta ella a 40 km/h en
  línea recta. Cuenta los trenes de Renfe (alta velocidad, larga y media distancia, Cercanías y Rodalies), Ouigo e Iryo,
  con 10 minutos para cambiar de tren y paseos de hasta 1,5 km entre estaciones. Sevilla queda a 2 h 36, Barcelona-Sants
  a 3 h 02, Gandia a 3 h 28 y Almería a 6 h 44; el 70 % de los hexágonos de tierra tiene dato. Con la lente abierta se
  ven las 1.437 estaciones (el tooltip da sus trenes del día y el mejor viaje, también si empieza andando a otra
  estación; en el móvil sale al tocarla), las vías con tren, más gruesas cuantas más trenes llevan, y 63 enlaces de
  hexágono de vía de Adif sin trenes de viajeros ese día (8 tramos), a trazos. El enlace es `#lens=rail_madrid`. El
  mapa de EE. UU. no cambia (E101, F42, F43, A34).
- **Personajes en el tiempo** («¿Quién vivía en 1520?»): dos lentes nuevas junto a las de grandes personajes,
  «Personajes vivos en {año}» y «Oficios en {año}», con un panel para elegir el año (de Argantonio, 670 a. C., a
  hoy), avanzar por décadas o siglos y reproducir desde el año 50. Cada hexágono con alguien vivo lleva un punto que
  crece con la gente; sin nadie, queda gris. En el año 1000 viven 24 de los personajes del mapa, 15 en Córdoba; en
  1520, 347, con 117 conquistadores (32 de ellos con alguna fecha que Wikidata da solo por década o siglo, que cuenta
  entera); en 2000, 3.093. Cuenta a quien vivía ese año, no a quien había nacido. 83 de los 6.119 se quedan fuera por
  fechas que faltan o no casan, entre ellos quienes Wikidata da por muertos sin fecha utilizable. El enlace guarda el
  año (`#lens=great_people_year&anio=1000`; `anio=-201` es 201 a. C.). Solo en el mapa de España, en sus dos idiomas
  (E105, A35).
- **Grandes personajes**: los pilotos de automovilismo y de motociclismo salen como deportistas cuando su descripción
  de Wikidata lo dice (Fernando Alonso salía como «actor» porque Wikidata también le da ese oficio), y quien Wikidata
  da por muerto sin fecha lleva «1915–?» en vez de «n. 1915».
- **Adivina el hexágono, pistas que se pueden seguir**. El hexágono del día ya no es un pueblo cualquiera con
  gente: tiene al menos dos cosas con nombre propio (una fiesta, un castillo, una maravilla, un museo, una central, un
  personaje famoso, una denominación de origen pequeña…). Las pistas van de la zona de España y la distancia al mar a
  un río, la lengua y el pueblo prerromano; la tercera ya nombra algo de allí, la cuarta sitúa el hexágono respecto a
  una ciudad del mapa y la quinta la nombra. Los recuentos de patrimonio salen solo si no son cero. El día 1 pasa a ser
  Guadix; una partida guardada con otro hexágono vuelve a empezar (E82).
- Lente **Sol y reloj** (grupo Territorio): la hora del reloj a la que se pone el sol en cada hexágono el día elegido, o la salida, el mediodía solar o las horas de luz. España usa la hora de Europa central aunque casi toda queda al oeste de Greenwich; el 21 de junio el sol se pone a las 22:20 en Muxía y a las 20:56 en Antigua (Fuerteventura, una hora menos en el reloj). Panel con el día (hoy en España, 21 de junio, 21 de diciembre; de 1996 a 2099) y las cuatro horas; el tooltip da el resto del día («Salida 06:53 · Mediodía solar 14:35 · 15 h 25 min de luz · CEST») y la leyenda, la diferencia entre el primer hexágono y el último, y con la hora de Europa central sola si uno está en Canarias. Ecuaciones de la NOAA, en teoría a ±1 min; nueva fuente `noaa_solar` en el Almanaque. El enlace guarda día y hora (`#lens=atardecer&dia=2026-06-21&sol=puesta`). En castellano e inglés; el mapa de EE. UU. no la tiene (A27, E84).
- **Criminalidad**, en Riesgos: infracciones penales conocidas en 2025 por 1.000 habitantes, del Balance de
  Criminalidad del Ministerio del Interior. Los 427 municipios que lista el balance (los de más de 20.000 habitantes
  según su padrón de referencia) llevan su tasa; Ceuta y Melilla, la de toda la ciudad; los demás, la del resto de su
  provincia o de su isla. El tooltip da la tasa de cada unidad, sus tres tipos con más casos y lo que suman los demás.
  Una segunda lente, **Delito que más destaca**, pinta el tipo que más supera la tasa de España, cuando llega a 1,25
  veces y la unidad tiene 20.000 residentes o más, y el tooltip dice cuántas veces es la de España. La nota avisa de
  que la tasa es por residente y los sitios turísticos salen altos (E85, F35).
- **Juega con tu comunidad** en Unciv: el mod trae las 17 comunidades autónomas como civilizaciones y Ceuta y Melilla
  como ciudades-estado. Cada comunidad empieza en la capital que da su Estatuto, con su bandera simplificada, sus 40
  municipios más poblados como nombres de ciudad y una ventaja en el recurso del mapa que más tiene (Andalucía, peces;
  La Rioja y Castilla-La Mancha, vino; Asturias, caballos…). Al elegir el mapa, tu jugador y los rivales al azar son
  comunidades; la tuya se elige en tu bandera, y «Seleccionar jugadores según las posiciones iniciales» pone las 17.
  El líder es el cargo («Presidencia de la Xunta de Galicia»), nunca una persona. Textos del juego en castellano e
  inglés; la página `jugar.html` / `play.html` dice qué es dato y qué convención. El mapa suelto, sin mod, sigue con
  España en Madrid (E87, E88, A28).
- **Calendario de fiestas** («¿Dónde hay fiesta este mes?»), en el selector de lentes junto a la de fiestas: elige un mes y el mapa pinta los hexágonos con fiesta ese mes, del color de su categoría, con la fecha que da la fuente en el tooltip; el panel las lista por categoría y nombre y lleva a cada una en el mapa. Las que no tienen mes conocido (610 de 1.296) se cuentan aparte. Una fiesta Internacional o Nacional toma las fechas de su declaración autonómica, si la tiene. El enlace guarda el mes (`#lens=fiestas_mes&mes=8`). En castellano e inglés; el mapa de EE. UU. no lo tiene (E81).
- Capa **Bandera Azul**: cada playa va en el hexágono donde está. 604 de las 677 casan por nombre y municipio con
  Wikidata (518) u OpenStreetMap (86); las 73 que no casan siguen repartidas por la costa de su municipio, como antes.
  Antes las playas de un municipio se turnaban entre sus hexágonos de costa sin mirar dónde estaba cada una: las de
  Vigo caían en uno y ahora en cuatro; 6 de las 15 de embalse o río de interior dejan el centro del pueblo. El tooltip
  da playa y municipio (E74, E75, F33).
- **Adivina el hexágono**, el juego del día (botón en la barra superior, o el enlace `#juego`). Seis pistas sobre un
  hexágono de 10 km sacadas de los datos del mapa (terreno, gente, renta, lengua, patrimonio y, al final, la inicial de
  la provincia, quién nació allí y qué se come); seis intentos con la distancia y una flecha; el resultado se copia o
  se comparte sin desvelar el lugar. Guarda la partida del día y la racha en el navegador. En castellano e inglés; el
  mapa de EE. UU. no lo tiene (A25, E82).
- **Fiestas autonómicas** en la lente de fiestas: 1.042 fiestas que declaran de interés turístico 15 comunidades
  autónomas, cada una con su nombre (Fiesta de Interés Turístico de Andalucía, Festa de Interese Turístico de Galicia,
  Fiesta de Interés Turístico Regional de Castilla-La Mancha…), de la lista oficial de cada comunidad. Pasan a
  sumar 0,5 puntos en el índice de fiesta. `fiestas.json` guarda todas las fiestas con sus fechas, donde la fuente las
  da (798 de 1.296), para un calendario futuro. Euskadi, Illes Balears, Ceuta y Melilla no declaran ninguna
  (E45, F34).
- **spainciv en inglés**. El mapa se abre en el idioma del navegador (inglés si el navegador lo prefiere; si no,
  castellano). Un botón pequeño al final de la barra superior cambia de idioma, el sitio recuerda la elección y el
  enlace que se comparte la lleva (`#lang=en`).
  - Interfaz, lentes, Almanaque, consejeros, fuentes, maravillas, recursos, distritos, personajes y la página de
    Unciv (`play.html`) están en los dos idiomas.
  - Los nombres propios se quedan como los escribe su fuente.
  - Los números siguen al idioma: «1,6 B €» en castellano y «€1.6T» en inglés.
  - Las capas inglesas pesan unos 80 kB comprimidas, 38 kB sin la de personajes, que solo se carga al abrir sus
    lentes. No repiten ningún valor (A17, A20–A23, E72).
- Los ficheros de datos que España no tiene (los del Ejército y del comercio de EE. UU.) ya no se piden, así que
  desaparecen los dos 404 de la consola.
- Mapa de Unciv: el uranio y el aluminio buscan su casilla hasta unos 50 km del yacimiento (3 casillas de uranio y
  1 de aluminio). Los yacimientos del BDMIN con coordenadas en metros UTM (27 de 280) quedan en su sitio: el carbón de
  Villablino, el oro de Salave y la bauxita de La Vansa ya están en el mapa (E63).
- Capa **Denominaciones de origen** con los 398 nombres que España tiene en el registro de la UE (eran 292 zonas del
  Ministerio de 2017): 108 con zona nueva, entre ellos los 43 vinos de la tierra, 14 vinos de pago y lo registrado desde 2017
  (Torrezno de Soria, Miel de Málaga, Queso de Burgos…), con la zona de su documento único o pliego sobre los límites
  municipales; el tooltip dice cómo se obtuvo cada zona. Penedès, Priorat, Idiazabal, los txakolis y otros que no
  casaban por el nombre quedan enlazados a su registro. En el mapa de Unciv, el vino pasa de 81 a 132 casillas
  (E64, F31).
- **Ejército** para España: el General deja de estar vacío. 478 instalaciones militares de OpenStreetMap (23 grandes,
  75 bases), con su rama (Tierra, Armada, Aire y del Espacio, UME), su superficie y su enlace a Wikidata; los 15 mayores
  campos de maniobras como terreno restringido (San Gregorio, 338 km²; Chinchilla, 149; Sierra del Retín, 100); las
  instalaciones y el terreno militar por provincia; y 29 ciudades con guarnición. Rota y Morón van marcadas como de uso
  conjunto con Estados Unidos. La capa militar del mapa dibuja sus fuertes y campos. Sin efectivos ni gasto por
  provincia: el anuario de Defensa no se pudo descargar (E67, A19, F32).
- **Jugar en Unciv**: España como mapa de Unciv (la versión libre de Civilization V), con mod descargable, mapa suelto
  y una página que explica cómo instalarlo en el ordenador y en Android y qué es dato real y qué convención del juego
  (enlazada desde la ayuda). 83 × 53 casillas de 25 km con la costa, el relieve, los bosques, los ríos y la cubierta del
  suelo del mapa; recursos de datos: vino en 81 denominaciones de origen, sal, mármol, piedra, hierro y petróleo de las
  explotaciones del IGME, cobre y oro de sus minas, ganado, ovejas, pescado, cítricos y especias de sus IGP y DOP. El
  Peñón de Gibraltar es la maravilla natural. España empieza en Madrid y los demás en las grandes áreas urbanas.
  Probado en Unciv 5.0.1: el mod se instala desde su enlace, el mapa se abre en el editor y una partida de 40 turnos
  corre sobre él (E51).
- **Grandes personajes**: 6.119 personas famosas nacidas en la España actual, de Wikidata, en el hexágono de su lugar de nacimiento, en 19 categorías al estilo de los grandes personajes de Civilization (de premios Nobel y conquistadores a cantantes y deportistas) con un umbral de fama cada una (E58, F27). Dos lentes: personajes por hexágono y categoría con más personajes; la ayuda emergente da nombre, oficio y fechas («Pablo Picasso (pintor, 1881–1973)»). El buscador encuentra a las personas y por su pueblo: «Cervantes» lleva a Alcalá de Henares.
- Mapa de Unciv: carbón, uranio, hierro, oro, plata y cobre de los yacimientos grandes y medianos del BDMIN del IGME,
  se exploten o no; caballos en las 20 comarcas con más équidos por km² del Censo Agrario 2020; y un recurso propio
  del mod, el **cerdo ibérico**, en las cuatro DOP de jamón ibérico. El mod pasa a ser de extensión y Unciv lo activa
  al elegir el mapa; el mapa suelto es el mismo sin el cerdo. El README del mod está en castellano e inglés. Probado
  de nuevo en Unciv 5.0.1 (E60–E62).
- Lente de **valor de la vivienda** por provincia: valor tasado de la vivienda libre del Ministerio de Vivienda, 2.º trimestre de 2026 (España 2.355 €/m²; de Ciudad Real, 854, a Madrid, 4.090). Va en €/m²: no hay fuente con el valor de una vivienda entera.
- Lentes de Conocimiento, Vida diaria, Fe y Riesgos para España, equivalentes a las de EE UU con datos oficiales
  (E32, E38). **Banda ancha**: hogares con cobertura de 100 Mbps o más, por municipio (Ministerio para la
  Transformación Digital, junio de 2025; España 97,9 %). **Trabajan fuera**: ocupados que trabajan en otro municipio
  (Censo anual del INE, 2024; Madrid capital 28,6 %, el resto de su provincia 85,0 %). **Esperanza de vida** al nacer
  (INE, 2024; de 80,3 años en La Línea de la Concepción a 87,1 en Majadahonda). **Bodas religiosas**, proporción de los matrimonios
  (INE, 2025; España 16,1 %, de Girona 6,1 % a Jaén 38,5 %). **Incendios**: hectáreas quemadas por hexágono de 2016 a
  2025 según los perímetros del EFFIS (1,28 M ha). Las tres del INE llevan dato propio en unos 150 municipios y el del
  resto de su provincia en los demás. No hay lente de personas sin seguro médico: la sanidad pública es universal.
- Lentes de pobreza, edad media, nacidos en el extranjero, estudios superiores y vivienda en propiedad, con los iconos y grupos del mapa de EE. UU. Pobreza: residentes por debajo del 60 % de la mediana nacional de renta por unidad de consumo (Atlas de Distribución de Renta de los Hogares, 2024). Edad media: del mismo atlas (2024). Nacidos en el extranjero: Censo anual de población, 1 de enero de 2026. Estudios superiores: población de 15 años o más del Censo anual, 2024. Vivienda en propiedad: Censo de 2021. Madrid: 17,4 %, 43,9 años, 29,9 %, 46,8 %, 70,1 %; Zamora: 19,6 %, 48,7 años, 10,7 %, 35,6 %, 78,8 %. El valor de la vivienda sigue sin lente: no hay fuente municipal que lo dé por vivienda (E49).
- Lentes de fiesta. **Fiestas de interés turístico**: las 90 Internacionales y 164 Nacionales de la Secretaría de Estado de Turismo, con su nombre al pasar el ratón (Murcia tiene cuatro Internacionales: Semana Santa, Bando de la Huerta, Entierro de la Sardina y Moros y Cristianos). **Bares**: bares y pubs de OpenStreetMap por 1.000 habitantes (Benidorm, 5,3; Donostia y Salamanca, 2,5; Madrid, 0,7), con el aviso de que OSM cubre mucho mejor las ciudades que los pueblos. **Viviendas turísticas** por 1.000 habitantes, de la estadística experimental del INE (mayo de 2026: La Oliva 133, Roses 124, Nerja 123; España 6,9). **Índice de fiesta**, propio de este mapa: cuántas veces lo habitual en España tiene un hexágono de bares, viviendas turísticas y fiestas, como media geométrica, con lo habitual en oscuro (Sallent de Gállego, Peñíscola, Llanes y Naut Aran arriba). El grupo «Comida y bebida» pasa a «Comida, bebida y fiestas».
- Lentes de **castillos** (3.009) y **plazas de toros** (650) de Wikidata en el grupo de patrimonio, con sus nombres al pasar el ratón.
- Paro, renta de los hogares, alquiler y alquiler ÷ renta en las áreas urbanas, las provincias y España, con la comparación con España en cada panel. Paro: parados ÷ población activa del Censo anual del INE (2024). Renta: renta neta media por hogar del Atlas de Distribución de Renta de los Hogares (2024), rotulada como media. Alquiler: mediana mensual del SERPAVI del Ministerio de Vivienda (2024). Madrid: 8,0 %, 52.548 €, 844 € al mes; España: 11,5 %, 40.591 €, 620 €. El valor de la vivienda y el oro de las ciudades siguen vacíos por falta de fuente municipal (E9, E49).

### Cambiado
- **Más rápido en el móvil** (A487). El código se sirve empaquetado y minificado, y las lentes que tardaban en leerse van en su propio fichero: la primera visita pide 169 ficheros en vez de 409 y baja 1,44 MB en vez de 2,22, y en un móvil medio con 4G el mapa sale en 1,7 s en vez de 2,3. Acercar y alejar con la rueda o el pellizco bloquea la página la mitad de tiempo: los dibujos del terreno que faltan se pintan en los ratos libres, y mientras tanto se usa el tamaño más parecido. Además, el mapa baja solo los textos del idioma en que se ve, primero los que necesita para pintarse, y la lista de fuentes llega después: en ese móvil sale en 1,2 s (A488).
- **Vocaciones en «Tres ciudades».** Las reglas pasan a P6: al acabar la partida cada ciudad tiene una vocación, que es, de Comida, Producción, Ciencia y Cultura, el rendimiento del que su territorio reúne mayor parte del total de la comunidad del día (del de España en la partida libre). Tres ciudades con tres vocaciones distintas suman un 20 % de los puntos y dos distintas un 3 %. Mientras juegas, el panel lleva una ficha por ciudad con su vocación y lo que sumarían si la partida acabase así; al mirar un sitio dice con qué vocación nacería la ciudad y, en un hexágono de frontera, si se la cambia. En 1.700 partidas sembradas, quien funda buscando tres vocaciones saca un 9,2 % de mediana al que coge en cada turno lo que más suma; en Baleares, Galicia, La Rioja, Murcia y el País Vasco la ventaja no llega al 5 %. Los códigos P5 se siguen jugando con sus reglas y sin nota frente a la referencia de P6. El servidor MCP (0.1.3) da las vocaciones en `score.vocations` (A485, A486, E765).
- **Nivel 2: la distancia, en tramos.** En el nivel 2 de «Adivina el hexágono» cada intento dice «entre 100 y 200 km» en vez de los km exactos: tramos de 10 km hasta los 100 km y de 100 km hasta los 500. Con los km exactos se acertaba cruzando distancias sin leer las pistas. Los km y las flechas salen al acabar la partida, y el nivel 1 no cambia (A484, E764).
- **El álbum ya no dice cuándo sale la provincia que falta.** «Si ganas la próxima partida, completas el álbum» pasa a «Te falta una provincia para completar el álbum.», sin día. La meta cercana deja de decir «en los próximos días»: su plazo más corto es «en el próximo mes», y el día en que el texto cambia es distinto en cada provincia, así que no sirve para contar los días que faltan (A483, E763).
- **Rendimientos decrecientes en «Tres ciudades».** Las reglas pasan a P5: un hexágono cuenta entera su Comida, Producción, Ciencia y Cultura hasta 25 diezmilésimas de España y menos por encima (uno de 100 cuenta 50), y el que toca el territorio de otra de tus ciudades cuenta la mitad. Lo que se pierde va en su parte, 📉, con chip, fila en las cifras exactas y párrafo en las reglas. Las tres ciudades pegadas en la capital ya no dan la partida: dar el gobierno a Población baja del 100 % al 94 % de los puntos del que juega a lo que más suma. Los códigos P4 se siguen jugando con sus reglas, y la tabla de puntos se desplaza de lado en el móvil (A481, A482, E762).
- **Una pestaña abierta durante un despliegue se recupera.** Si al abrir un panel o una lente el sitio ya no tiene el
  fichero que la pestaña pide, porque se publicó una versión nueva, la página se recarga una vez con la nueva (A480).
- **Segunda visita casi sin red.** Scripts, estilos, datos y capturas se publican con el hash de su contenido en el
  nombre y el navegador los guarda un año; solo la página se vuelve a pedir. En un móvil lento, la segunda visita
  pinta el mapa en 1,3 s en lugar de 6,7 (medido en local). La página precarga los módulos de la primera carga, y
  `check` limita su peso a 571 kB con gzip. Los ficheros de `data/` siguen también en su ruta de siempre (A437, A438).
- **Nueve ficheros sin la lista de hexágonos de tierra.** Eclipses, el clima futuro, «Cada 100 € del ayuntamiento», «Pon tu parque», «Tres ciudades» (hoy y 1900), el recetario, el paro y la afiliación, y los turistas dejan de repetir la lista de los 5.843 hexágonos de tierra, que el navegador saca de world.json: 126 kB menos con gzip entre todos (A467).
- **El mapa abre con 52 kB menos.** Los nombres que enseña el tooltip de cinco lentes (museos, platos, castillos, esperanza de vida a los 65 y zonas de longevidad) se descargan con sus valores, al abrir la lente; cada fichero de lente tiene su capa en inglés (A466).
- **«Fuentes» del Almanaque descarga menos.** La lista de ficheros de cada fuente deja el nombre y el hash, que la página no enseña: 163 kB con gzip en lugar de 456 (A465).
- **Las líneas municipales pesan menos.** Las líneas del tooltip de los impuestos y las cuentas de los ayuntamientos, el
  pago a proveedores, los años para pagar la deuda, los habitantes de 1900, el médico que viene y el saldo de empresas
  llegan como cifras, y el mapa escribe cada frase en el idioma de la página con una plantilla. Se leen igual que antes
  en castellano y en inglés; los siete ficheros bajan de 1,58 MB a 0,60 MB comprimidos, y la versión inglesa ya no
  repite las frases (A470, E750).
- **La segunda pista del nivel 2, sin río ni lengua.** En el nivel 2 la pista 2 tampoco dice junto a qué río está
  el hexágono ni qué lengua se habla; vuelven al acabar la partida. El nivel 1 no cambia (E760).
- **El nivel 2 del hexágono, sin flecha.** En el nivel 2 los intentos no dicen hacia dónde está el hexágono; la flecha
  vuelve al acabar la partida (E720).
- **Cada fallo resta puntos.** Cada intento fallado resta 10 puntos, también en «Una pista», donde los fallos no abren
  pistas; una pista comprada y el fallo que la abre se cobran una vez. Una derrota suma como mucho 49, menos que
  cualquier victoria (E721).
- **La tercera pista da menos.** La pista 3 nombra la cosa del hexágono que se repite en más sitios, hasta 25, y la
  más rara pasa a la pista 4. El hexágono de cada día no cambia (E722).
- **Reglas nuevas en «Tres ciudades» (código `P4`).** En la partida del día las fronteras no salen de la comunidad, y la partida de referencia y las de los consejeros tampoco. Los habitantes de cada ciudad puntúan la raíz cuadrada de su ‱: Zaragoza suma 9 puntos por turno en vez de 80. La victoria de Patrimonio pide en cada comunidad las clases de maravilla que tiene, hasta tres: una en Navarra, dos en la Región de Murcia y La Rioja. Territorio, Economía y Conocimiento miden totales y no cifras por habitante, así que entregarles la partida ya no la pierde. Antes de fundar la primera ciudad, el explorador no gasta el turno. En 1900, cada hexágono puntúa lo que creció de 1900 a 1991, la etiqueta del borde da ese crecimiento y la ciudad crece por defecto hacia el que más creció, así que la puntuación premia los hexágonos que ganan parte de España, que es lo que pide el objetivo. Un código `P2` o `P3` se juega con sus propias reglas. Con 2.550 partidas al azar por regla, la victoria pasa del 0 % al 74 % en Navarra y al 85 % en La Rioja; los habitantes bajan del 18 % al 2 % de los puntos, pero el consejero Población sigue empatado con el jugador codicioso (A445-A448, E725-E729).
- **Un solo nombre para el juego del hexágono.** El botón de la barra dice «Adivina el hexágono» / "Guess the hex" en vez de «Juego», con una diana en vez del interrogante, que se leía como ayuda; sus títulos y los textos que lo citan dicen el mismo nombre (E735).
- **Menos trabajo al cambiar de lente y al mover el mapa.** El minimapa no se pinta mientras está oculto (en el móvil,
  o con un panel encima) y se rehace al mostrarse; su miniatura se escribe por píxeles en vez de con una llamada por
  hexágono. Un banderín sujeto al borde de la pantalla ya no se vuelve a dibujar en cada fotograma de un arrastre.
  Las líneas del tooltip de museos, castillos, comida, esperanza de vida a los 65 y zonas de longevidad llegan con los
  valores de su lente, así que `lenses.json` baja de 275 a 239 kB con gzip, y la serie semanal de los embalses pasa de
  0,71 a 0,31 MB. `spain` se construye en 74 s en vez de 190 (A178, A309).
- **El mapa aparece antes y «España ahora» pesa menos.** La página precarga los datos del primer pintado a la vez que
  los scripts; `sources.json` deja la lista de ficheros de cada fuente en `sources/files.json`, que el Almanaque carga
  al abrir su página «Fuentes» (dice «Cargando la lista de ficheros…» mientras llega, y si falla lo dice y la vuelve a
  pedir la siguiente vez); la página inglesa
  pide cada fichero y su capa de idioma a la vez; las líneas del tooltip de las lentes de criminalidad se cargan al
  abrirlas. Antes del primer pintado bajan unos 350 kB menos. «España ahora» construye la noche en tramos cortos,
  rasteriza con arrays tipados y solo rehace la línea del horizonte cuando algún hexágono lo cruza. `check` limita a
  626 kB comprimidos los datos del primer pintado y a 128 kB sus capas inglesas, y `web/dev/perf/` mide la carga y «España ahora» (A304-A309, E614, E615).
- **La repoblación sale del Anuario de Estadística Forestal, por provincia.** `miteco_repoblaciones` lee los nueve
  libros de 2016 a 2024 en lugar de las tablas resumen por comunidad; cada año es la suma de sus provincias. El
  después del incendio de Unciv pasa a 2016-2024: 101.670 ha repobladas frente a 883.066 quemadas, y su tabla dice
  cuántas provincias tienen cifra cada año (27 de 50 en 2016) (A276, E578, F238).
- **«Residencial, comercial, industrial» abre con la mezcla.** Cada hexágono lleva los colores de los tres usos mezclados según cuántas veces su parte es la de España, con un triángulo en el panel que enseña cada mezcla, dónde cae España y dónde el hexágono señalado. «Qué destaca» sigue como segunda vista (A187).
- **Las pestañas del juego caben.** «3 ciudades» / «3 cities», y el Álbum sin el contador en la pestaña, que ya lo dice su panel: las seis caben sin desplazarse de 320 px a escritorio, en castellano y en inglés.
- **Agustina de Aragón cita su memorial.** «¡Animo Artilleros, que aquí hay mugeres cuando no podáis más!», de su memorial a la Junta Suprema Central (Sevilla, 1809), con el mismo formato que María Pita y el Gran Capitán (A186).
- **El mapa carga antes.** Los valores de 57 de las 79 lentes ya no vienen con el mapa: cada lente trae los suyos la
  primera vez que se abre o que algo los necesita (el juego, los encargos, «Tres ciudades», «¿Dónde te mudarías?», los
  consejeros). lenses.json pasa de 739 a 271 kB con gzip; el botón de la lente late mientras llegan sus valores, y el
  mapa sigue con la lente que tenía hasta entonces. EE UU no cambia (A178-A180).
- **Textos de juego en la web.** Las expediciones, los consejeros, los encargos y Novedades dejan de recitar cifras
  exactas. Cada tarjeta de expedición es una frase con una cifra redonda y dónde es el extremo («En Galende (Zamora)
  hay casi 14 bares por cada mil vecinos, la cifra más alta de España»); la cifra exacta, la de España, las notas y la
  fuente pasan a una «Ficha» plegada, y una maravilla del Patrimonio Mundial dice si es cultural o natural en vez de
  listar sus criterios. Los consejeros hablan con una cifra redonda («cerca del 23 % de los ocupados»), comparan con
  España en palabras («más del cuádruple que en el conjunto de España») y dicen el puesto en letra; la cifra exacta,
  la fuente y el año salen en «Fuente y contexto». El consejero que encarga habla sin cifras («Busca un hexágono en
  alto y con renta por encima de la media») y cada condición tiene debajo su umbral exacto; la renta de España sale
  una vez y no en cada intento. Los titulares de Novedades llevan una cifra y su comparación, sin la fecha del
  periodo, y las cifras grandes se redondean («unos 320 millones de pasajeros»); las exactas, en la primera línea. Un
  test pasa las 579 tarjetas, las 102 frases, todos los encargos y los titulares por las reglas, en los dos idiomas, y
  otro comprueba que cada «casi» y cada «más de» de los consejeros redondea la cifra real hacia el lado que dice
  (A129, E368-E372).
- **Textos de juego en el mod de Unciv.** Los avisos de los sucesos, la presentación de cada nación y las elecciones
  se leen como un juego: primero la situación (el alcalde con el programa de fiestas, el secretario con su carpeta de
  recortes, el humo desde la plaza) y como mucho una cifra redonda («más o menos uno de cada nueve municipios», «casi
  nueve millones de personas»). Las cifras exactas y sus fuentes pasan a la Civilopedia de cada suceso; el README y la
  página «Jugar en Unciv» las conservan. Cada elección dice lo que cuesta y lo que da («Pagas 30 de oro, una sola vez»,
  «A partir de ahora tu capital gana +1 de cultura cada turno») y Unciv deja de escribir «Ganar -30 Oro» y «Solo
  disponible antes de Edad Media al tener más de 30 Oro». Cada maravilla española lleva una cita propia al
  construirse. Un test comprueba que ningún aviso lleve más de una cifra, una cifra exacta de cuatro dígitos ni más
  de dos regiones (A128, E364-E366).
- Las seis lentes con reproducir (Personajes, Embalses, COVID-19, Trabajo, Elecciones y Avisos) comparten un control
  con velocidad ×1, ×2 y ×4, que divide la espera entre pasos sin cambiar el paso de cada lente. Cambiar de velocidad
  no para la reproducción, y la elegida se recuerda en el navegador. El botón dice «Pausa» en todas, un paso no empieza
  hasta que el anterior se ha pintado (a ×1 el ritmo es el de antes) y la reproducción se pausa al ocultar la pestaña
  (A90, E265).
- La red de tren crece, Batallas e Incendios día a día llevan también ese control. Incendios día a día dice «Pausa»
  en lugar de «Parar» y se pausa al ocultar la pestaña. En La red de tren y Batallas un paso a ×1 dura la espera, sin
  sumarle el pintado, como en Personajes (A91, A93, A95, E280).
- Las líneas de la lente de centenarios (un municipio cada una, 3.400) se cargan al abrir la lente y ya no con la
  primera descarga del mapa, que baja de 774 a 730 kB comprimidos (A46).
- **Lentes que se confundían**, renombradas o con una nota que nombra a la otra (A127, E357-E362): «Urbanizado» es
  «Superficie construida (CORINE)», lejos de «Suelo urbanizable»; «Incendios» es «Superficie quemada 2016-2025» y
  remite a «Incendios día a día», y al revés; las tres lentes del sol remiten unas a otras; «Grandes personajes» es
  «Personajes nacidos aquí» y «Personajes en el tiempo», «Personajes vivos, año a año»; «Renta» es «Renta por
  persona» y el campo del consejero que la abre, «Renta por hogar»; «Población» es «Densidad de población»;
  «Patrimonio» es «Bienes de Interés Cultural»; «Valor del suelo» y «Valor de la vivienda» dicen catastral y tasado;
  las migraciones dicen «saldo» en castellano, y el «Índice de fiesta» cita sus cuatro fuentes.

### Corregido
- **CI vuelve a verde** (PR 3). Instala las dependencias del MCP, que antes se saltaba. Los tests y los checks de constructores que leen `data/interim`, que no está en git, se saltan o quedan como nota sin él (`store.MissingInterim`). `test_turistas_js` pasa el script a node por stdin, porque como argumento superaba el límite de Linux. El orden de las extensiones vive en `INSTALL_AFTER` de `web/js/ext/index.js` y lo comprueba `test_site.py`.
- **Capas del mapa tras un fallo de red.** Si al abrir el mapa fallaba la carga de las carreteras, el ejército, las
  maravillas o las rutas comerciales, su interruptor desaparecía del menú «Mapa» hasta recargar. Ahora se queda, dice
  que la capa no se ha podido cargar y la vuelve a pedir al apagarlo y encenderlo (A477).
- **Atrás tras cambiar de idioma.** Quien pasaba al inglés y pulsaba Atrás volvía al castellano, porque la página
  anterior llevaba en el enlace el idioma de antes. Ahora se queda el idioma elegido; un enlace compartido sigue
  abriéndose en el idioma de quien lo mandó (A476).
- **Los enlaces al clima futuro guardan el horizonte.** El clima futuro y las proyecciones de población usaban la misma
  clave en el enlace (`horizonte`), y las proyecciones se quedaban con ella: un enlace a 2041-2070 abría el clima de
  hoy. Ahora cada uno tiene la suya (`clima_horizonte`, `proyeccion_horizonte`), y los enlaces ya compartidos siguen
  abriendo lo que abrían (A475).
- **Dos ciudades con el mismo nombre en «Tres ciudades».** Dos ciudades fundadas en hexágonos del mismo municipio se
  llamaban igual («Madrid, Madrid, Fuenlabrada») en las fichas, la tabla de puntos, el registro y las frases de los
  consejeros; la segunda y la tercera llevan ahora un ordinal: «Madrid, Madrid II, Fuenlabrada».
- **La barra de lentes y el minimapa con paneles abiertos.** Con los consejeros y una provincia abiertos a la vez, la
  barra cortaba el último botón por la mitad: ahora deja fuera las lentes recientes que no caben, que siguen en el
  selector. El minimapa se ocultaba bajo la línea de créditos al abrir un panel a la izquierda; ahora se apoya encima,
  y se oculta cuando los dos paneles dejan menos de 700 px de mapa.
- **«Adivina el hexágono» empieza por cómo se juega.** La primera línea del panel para quien juega por primera vez era
  la de los modos que se abren con victorias; ahora va primero «Todas las pistas hablan del mismo hexágono…» y después
  esa línea, que sigue diciendo que la cifra es una regla del juego (E245).
- **Sin la fila vacía de la vivienda.** Todos los paneles de provincia y de ciudad acababan en «Valor mediano de la
  vivienda –», un dato que el INE no publica; una cifra que no hay ni para el sitio ni para España ya no tiene fila.
- **«Mapa» y «Terreno», con iconos distintos.** Los dos botones vecinos de la barra de lentes llevaban el mismo mapa
  plegado; «Terreno» lleva ahora dos montañas y «Mapa», el de las capas, sigue con el mapa. El mapa de EE. UU. no
  cambia.
- **Iconos de cuatro grupos de lentes.** «Hacienda pública», «Patrimonio», «Grandes personajes» y «Comida, bebida y
  fiestas» salían con un «•» en el selector de lentes y en el Almanaque; ahora llevan las monedas con el euro, un
  castillo, un busto y un tenedor con un cuchillo.
- **La descripción de la página.** La que ven los buscadores y las tarjetas al compartir hablaba solo de lentes de
  población y renta y citaba fuentes que la línea de créditos no nombra, en más de 200 caracteres. Ahora, en 138:
  «España en hexágonos de 10 km con datos públicos del INE, el IGN y otras fuentes: más de 150 lentes, consejeros por
  temas y juegos diarios.»
- **«Tres ciudades», con un solo nombre.** La pestaña del juego decía «3 ciudades» y el resto «Tres ciudades»; ahora
  todas dicen «Tres ciudades» ("Three cities" en inglés), y el diario en inglés pone el nombre entre comillas, como el
  castellano.
- **Un solo tamaño de hexágono.** La bienvenida y el juego hablan de hexágonos de 10 km y el Almanaque decía «11,5 km
  de vértice a vértice»; ahora el Almanaque da las dos medidas: «10 km de lado a lado (11,5 km de vértice a vértice)».
- **«Tooltip» en castellano.** La nota de Gipuzkoa en la lente de lo edificado decía «el tooltip dice»; ahora, «al
  pasar el ratón por un hexágono se ve».
- **Hexágono, no casilla.** Cuatro textos llamaban «casilla» a lo que los otros 357 llaman «hexágono» (el botón de
  Recursos, su título y dos párrafos del Almanaque); ahora todos dicen «hexágono».
- **La renta, con el signo del euro.** La lente «Renta por persona», el «Peso del salario» y las filas de renta de los
  paneles llevaban el signo del dólar de usaciv junto a cifras en euros; ahora llevan un euro, también en el emoji
  de respaldo. EE. UU. conserva su dólar.
- **La Producción ya no remite al mapa de EE. UU.** La definición de la Producción en la barra de arriba, el Almanaque
  y su informe terminaba en «…los tres sectores del mapa de EE. UU.», un mapa que quien visita spainciv no tiene;
  ahora acaba en «construcción (F)».
- **El título de la pestaña.** Al cargar, la página cambiaba su título por «spainciv — España»; ahora conserva el
  suyo, «spainciv — España como mapa de un juego de estrategia», y en inglés el inglés.
- **La barra de arriba cabe en los portátiles.** A 1280, 1366 y 1440 px el botón del Almanaque y el cambio ES/EN
  quedaban fuera de la pantalla, sin nada que lo indicara. Mientras la barra no cabe, se quitan por pasos el turno y
  los textos de los botones de extensiones, luego los textos de todos los botones y el nombre del país, y al final la
  fila de cifras se encoge y se desplaza sola. Si aun así la barra se desplaza, un degradado en cada borde lo indica,
  en cualquier anchura.
- **La línea del turno de «Tres ciudades».** Decía «Turno 1 de 10 · 2016 te quedan 3 ciudades por fundar», el año
  pegado a la frase; ahora lleva su separador: «Turno 1 de 10 · 2016 · te quedan 3 ciudades por fundar».
- **Botones de opción en dorado.** «Del día» y «Libre» de «Tres ciudades» y la casilla del rayado del clima salían
  con el azul del navegador; ahora llevan el dorado de los demás controles.
- **Botones pequeños en el móvil.** El ✕ de los paneles (26 px), los botones de la leyenda (20 px) y los de la
  barra de arriba (32 × 28 px) se acertaban mal con el dedo; ahora cada uno recoge el toque en 40 px sin cambiar de
  tamaño, y las pestañas del juego y los botones de los paneles («Otra pista», «Abrir en Embalses», «Otra
  expedición»…) miden 40 px de alto.
- **La vista de ciudad en el móvil tapaba los créditos.** Su leyenda («Sevilla · 17 hexágonos») se ponía encima de
  la franja de fuentes que el móvil enseña bajo la barra de arriba, abierta o plegada, y tapaba el crédito de
  OpenStreetMap y el botón de la franja; el encuadre dejaba el letrero de la ciudad debajo de ella. Ahora la leyenda y
  las tarjetas del mapa van debajo de la franja (`--credits-h`) y el encuadre cuenta con ella.
- **Un enlace sin lente ya no abre Batallas ni Silos.** Pegar un enlace sin lente (una ciudad, por ejemplo) o volver
  atrás a una vista sin ella abría el panel de las batallas y luego el de los silos del trigo, y el mapa se quedaba en
  «Silos y graneros». Una clave que falta en el enlace solo vuelve a su valor por defecto con el panel ya abierto.
- **«Incendios día a día» en el Almanaque.** Su línea de escala decía «Lineal, 1–2 undefined» (en inglés, «linear,
  1–2 undefined»): el dominio provisional de la lente antes de cargar un incendio y una unidad que no tiene. Ahora
  explica que la escala va del primer al último día del incendio que se ve, y una lente sin unidad ya no escribe
  «undefined».
- **Consejeros de Población y Conocimiento.** Acababan con «Faltan los gráficos por municipio… (counties.json)», un
  aviso para quien construye el mapa de Estados Unidos, y con un «Fuentes» vacío. España no tiene esos gráficos por
  diseño: ya no sale el aviso y el pie cita el Padrón, la estadística de I+D y el Censo anual del INE.
- **Iconos de los nombres y de los campos de tiro.** Las cinco lentes de apellidos y nombres enseñaban una caja
  vacía: las dos líneas del nombre de la tarjeta se pintaban debajo de ella. Ahora van recortadas en la tarjeta. Las
  rayas del icono de campo de tiro eran un relleno de líneas abiertas y no se veían; ahora son trazos.
- **Tarjeta de «Tres ciudades».** La tarjeta del día cortaba un total de cinco cifras («35,…»); ahora la cifra se
  achica hasta caber en el hexágono (A209).
- **Balnearios en el móvil.** En la vista de toda España, los anillos de los balnearios gallegos se enredaban. Ahora cada marca no pasa de la mitad de la distancia a la vecina, y las muy juntas son puntos de su color (A188).
- **El error de dibujo de la casilla de Madrid.** Un vuelo del mapa con la página aún sin tamaño (una pestaña oculta, o mientras se maqueta) dejaba la escala en NaN y la casilla de la capital rompía al pintar el capitolio. Ahora, sin tamaño, la vista salta al destino (A189).
- **Unciv ya no cambia los años del mod.** Las fechas de Wikidata de las maravillas, el año y la fecha de los silos y la campaña de la almazara salían como «1.563», «2.026-2-18» o «2.024/25» (y «1,563» en inglés), porque Unciv reformatea cada número que traduce. Ahora esos números van fuera de la parte que Unciv traduce y salen como se escriben (A185). La fuente de los silos ya no sale como «[Silos y parcelas]»: la Civilopedia dibuja « y » como corchetes, y el mod rechaza esos signos en sus textos.
- **«Tres ciudades» nombra la ciudad como el mapa.** Una ciudad fundada en el hexágono de una de las ciudades del mapa lleva su nombre; antes tomaba el de la comarca, y Granada salía como «Vegas del Genil».
- En «Fuente y contexto» de las voces de Comercio, las toneladas exactas de los puertos y de las rutas por carretera
  salían sin unidad («36,9»); ahora dicen «36,9 millones de toneladas». Cambia el texto de siete frases que ya
  estaban: las de Ramon Muntaner, el marqués de Salamanca y Rinconete, y la segunda de Elcano (A145).
- Las lentes de crecimiento y de personal en I+D de los consejeros citaban en la leyenda fuentes de EE. UU.
  («pep_population», «acs_1yr»); ahora citan el Padrón y la estadística de I+D del INE, y `check` falla si una lente
  cita una fuente que el país no tiene (A125, A126).
- Al integrar Batallas, la lista de extensiones quedó con nueve repetidas (Sol, Clima, España por descubrir, Embalses,
  COVID-19, Aire, Horas a Madrid en tren, Tráfico y Personajes): se instalaban dos veces y la consola daba ocho errores
  en cada carga. Cada una vuelve a instalarse una vez, y una prueba lo comprueba.
- El zip del código que se descarga desde la ayuda ya no lleva los datos construidos de España (los sirve la propia web): pasaba de 25 MiB y Cloudflare Pages no admitía el despliegue. `package` se para si un fichero del sitio pasa de ese tamaño (A105).
- El panel de Avisos salía sin estilo: los botones de año, nivel y fenómeno, la lista de años y las de días y
  zonas tenían el aspecto por defecto del navegador y no marcaban el botón pulsado. Usaba las clases `em-*` de
  Embalses, que pasaron a `wk-*` al compartir el control de semana con COVID-19 (A75). Ahora usa las `wk-*`; las barras
  de los años ya no parecen botones y el año que se ve lleva un borde dorado.
- «Atrás» y «Adelante» del navegador abrían la lente de avisos naranja y rojo cuando la entrada a la que se
  volvía no tenía lente (por ejemplo, de la pestaña «Encargo» a «Hoy» del juego), y cerraban lo que estuviera abierto.
  Una clave de avisos que falta en el enlace solo vale su valor por defecto si el enlace es de esa lente (E241).
- Un enlace a una lente que añade una extensión (Horas a Madrid en tren, Población proyectada…) ya no la pierde
  cuando la página tarda en cargar: la URL se reescribía antes de que la extensión existiera y se quedaba sin lente,
  o, con `horizonte`, abría Población proyectada en vez de Mayores de 65 proyectados. En el mapa de EE. UU. solo cambia
  la carga: un enlace a una lente de los consejeros se queda en la URL hasta que se instalan las extensiones (A61).
- Un enlace con mes y lente del clima (`#lens=clima_temp&mes=7`) abría a veces el calendario de fiestas: la página se
  elegía con la lente de la URL ya reescrita, que aún no la tenía. Ahora cuenta la lente del enlace (A70).
- La tira de meses de Fiestas y de Clima del mes: las barras se cortaban a media altura (el nombre del mes les quitaba
  el sitio) y de 54 % para arriba salían iguales. Ahora cada barra mide su parte del hueco que queda sobre el nombre (A70).
- Los antetítulos de rutas, puertos y aeropuertos del Maestre del Comercio y el de bases del Maestre de la Guerra, y
  la fecha bajo su cifra de gasto, escapaban dos veces el texto de la fuente: un apóstrofo o un «&» salían como
  «&#39;» o «&amp;».
- Barra rápida: cuando la fila solo cabe con iconos, una lente sin icono propio («Personajes vivos en 2026»,
  «Lince ibérico») enseña su emoji en vez de un botón vacío (A36).
- Los municipios cuyo artículo lleva apóstrofo ya no salen con un espacio de más: «L'Hospitalet de Llobregat», no
  «L' Hospitalet de Llobregat».
- En las lentes de esperanza de vida, las marcas de la escala de la leyenda ya no se pisan («20,0 años21,0 años»): el
  número va solo y la unidad, en su línea.
- Panel del Maestre del Comercio: los puertos de España se partían con «…» («Bahía de Algecira…») y sus barras
  salían vacías; ahora el nombre baja de línea y la barra es el total. Con un panel abierto al lado, los botones de
  lentes de abajo se quedan en el icono en vez de cortar el último («Estudios superior»). La flecha de orden de una
  tabla pasa a la línea de abajo cuando no cabe junto a la cabecera.
- Adivina el hexágono: las pistas ya no muestran «…» donde iba un topónimo. El nombre se lee sin él («El Cascamorras»), y los que eran casi todo topónimo («Miel de …», «Montes de …») ya no salen. El día 1 sigue siendo Guadix.
- Tras cada despliegue, quien ya había visitado el mapa seguía hasta 4 horas con los scripts viejos y los datos nuevos (Cloudflare Pages guarda JS y CSS 4 horas). El paquete de España lleva ahora un `_headers` que los hace revalidar en cada visita, como la página y los datos.
- Grandes personajes, descargados de nuevo: Tenesor Semidán entra como guanarteme de Gran Canaria (con el cargo que se le añadió en Wikidata) y Francesco Redi sale del mapa (nació en Arezzo; Wikidata lo situaba en Lugo). El título propio de los reyes guanches gana a la palabra de la descripción.
- Los nombres que una fuente da en mayúsculas (fiestas autonómicas de Galicia, Asturias, Castilla-La Mancha y Valencia) salen como se escriben en castellano, con la «i» catalana en minúscula («Moros i Cristians») y los artículos gallegos en mayúscula («de O Carballiño»).
- Las descargas reintentan también el HTTP 429 (demasiadas peticiones), esperando lo que pida la cabecera `Retry-After` del servidor, hasta 5 minutos. La de grandes personajes se cortaba en Wikidata.
- Denominaciones: el mapa del Ministerio archiva Mongeta del Ganxet con el código del Cordero de Extremadura y Siurana con el de Les Garrigues, y el cordero extremeño salía en Barcelona y Girona. Cada zona va ahora con su nombre, y Mongeta del Ganxet y Siurana toman el polígono del Ministerio en vez de su lista de municipios.
- Nombres de las áreas urbanas con guion o barra como se escriben («Tarragona-Reus», «Alcoy/Alcoi», «Vitoria/Gasteiz») y
  «Santa Cruz de Tenerife - La Laguna», que el AUDES escribe «Salta Cruz» (E14).
- El Almanaque ya no dice que el paro, la renta y el alquiler no tienen fuente municipal en España: explica de dónde sale
  cada uno (E27–E29) y que el valor de una vivienda sigue sin fuente por municipio.
- Arrastrar el mapa se engancha menos: al entrar terreno nuevo se pinta solo la franja que aparece, no el
  mapa entero (con la CPU frenada ×4, de 104 a 22 ms por repintado a ×2,5; A18).
- El zoom se engancha menos al asentarse: se pinta primero lo que se ve y el resto de la caché después, los planes del
  relieve se reutilizan entre zooms parecidos y se precalientan dos y tres muescas de rueda. Con la CPU frenada ×4, tres
  muescas desde la vista inicial dejan el fotograma más largo en 859 ms (antes 1575), y desde ×2,5 en 575 (antes 1342;
  A26).
- Los reyes guanches de Tenerife salen como «mencey» en vez de «monarca», con el cargo que les da Wikidata; un guanarteme de Gran Canaria saldría igual con el suyo.
- Mayúsculas de los nombres como se escriben en castellano: «Palma de Mallorca», «Jerez de la Frontera», «Torre de Garay», «FGL Granada-Jaén», en aeropuertos, centrales, minas y lugares de Wikidata. Los aeropuertos pierden las marcas de nota de AENA («(**)») y los helipuertos salen como «Ceuta (helipuerto)».
- Museos y castillos sin nombre en castellano toman el gallego, catalán o euskera antes que el inglés (antes salían 19 en inglés; quedan 12, que Wikidata solo nombra en inglés).
- La franja de créditos nombra las fuentes nuevas: MITECO, MAPA, AENA, Puertos del Estado, IGME, Wikidata y OpenStreetMap.
- Consejeros de España sin gráficos vacíos ni «0 puntos» (E50): Economía muestra el empleo por sector y pone el mapa
  de PIB, la clasificación y el gráfico de crecimiento por provincias; Prosperidad compara la renta con el alquiler
  anual; el Explorador quita las columnas sin datos y abre con renta frente a crecimiento; Cultura oculta la sección
  de desastres cuando no hay datos.
- La potencia por provincia (consejero de Energía y Explorador) ya no sale vacía en España: `spain_resources` la
  rellena en `states.json` al terminar, con la misma suma que EE UU.
- Restos de inglés y de EE UU en el mapa de España: los tooltips de puertos y aeropuertos («Large hub», «short tons»,
  FAA, USACE), 103 nombres de centrales («Las Majas Wind Farm» pasa a «Parque eólico Las Majas»), las fechas de cinco
  fuentes («AENA 2025 (final)», «students», «visitors») y textos de los consejeros que hablaban de embarques, libras,
  el NPS o la I+D de las facultades de medicina. Los puertos y la carga aérea se dan en toneladas, no en toneladas
  cortas ni en libras (Algeciras: 100,7 M t, no 111 M). El menú Mapa ya no ofrece Ejército ni Rutas comerciales, que
  España no tiene. Un test busca palabras inglesas en `sites/es/data` para que no vuelvan.
- `pipeline serve` se reinicia cuando cambia el código del pipeline. Un servidor arrancado antes de traducir la página
  servía la línea de créditos en inglés bajo la interfaz en castellano; `package` y `serve` dan ya el mismo `index.html`.
- Alejar el zoom ya no redibuja el mapa entero en cada fotograma: el lienzo se pinta al 60 % de la escala y se
  reescala hasta que el zoom para (de 11 a 4 redibujados en 20 pasos de rueda, en España y en EE UU).
- La vista de ciudad de España cita el Padrón, el Censo del INE y el atlas de áreas urbanas. Los distritos comparan
  con España y la sección de economía indica la escala provincial del PIB.
- Los enlaces compartidos abren la vista de ciudad aunque la cámara se actualice antes de cargar esa vista.
- El consejero de Energía y recursos sale en castellano en España: grupos, filtros, tabla de sitios y notas. Las
  notas de EE UU (umbrales, EIA, MSHA) solo salen allí; en España explican que las minas no tienen tamaño y hablan
  de provincias. Sin yacimientos de petróleo y gas no sale su tarjeta, y la potencia por provincia ya no da todas las
  provincias como «sin centrales» cuando faltan sus datos.

### Añadido
- La tarjeta social de spainciv (`og-image.png`) se dibuja desde los datos al empaquetar o servir
  (`pipeline/card.py`, Python puro): el mapa de hexágonos con su terreno, provincias, ríos, el recuadro de Canarias y
  las ciudades mayores, con el nombre, el título de la tarjeta, la dirección y la atribución del IGN. Sustituye al
  recorte de captura, que tenía los textos en inglés.
- El rendimiento de Ciencia es ahora el personal en I+D (en equivalencia a jornada completa) de la Estadística sobre
  actividades de I+D del INE, 2025: 310.336 personas en España en lugar de 1,9 M de ocupados en J + M. El INE lo da por
  comunidad; provincias y ciudades reciben su parte según sus ocupados en J + M (Censo). Gipuzkoa sube del puesto 16 al
  8 y Navarra del 21 al 12; Ceuta y Melilla quedan sin dato (secreto estadístico). Fuente nueva `ine_imasd`.
- Minas como recursos: las 25 explotaciones metálicas y de minerales industriales clave activas en 2019 según la
  Estadística Minera (IGME): cobre (Riotinto, Las Cruces, Aguas Teñidas, Cueva de la Mora, Sotiel), oro (El Valle-Boinás),
  wolframio (Los Santos), estaño y tántalo (Penouta), potasa, fluorita, celestina, magnesita y sulfato sódico. Están en
  su yacimiento del BDMIN del IGME (21) o en el centro de su municipio (4), sin valor: la estadística no publica la
  producción de cada mina.
- Capa «Platos regionales»: 577 platos, embutidos, quesos, dulces y vinos de las categorías de gastronomía por
  provincia de la Wikipedia en español, filtrados con Wikidata, listados en cada hexágono de su provincia.
- Interfaz de spainciv en castellano: tablas `web/js/i18n/<lang>/`, `t()`, números en es-ES (Intl) y textos de los
  datos de España en castellano (`texts_es.py`). El mapa de EE UU no cambia.
- Capa «Blue Flag beaches»: las 677 playas con Bandera Azul 2026-27, en los hexágonos de costa de su municipio y
  nombradas en el tooltip. ADEAC solo publica un PDF: `tools/bandera_azul_pdf.py` lo lee y cuadra cada comunidad.
- Capa «Languages»: dónde es oficial cada lengua, municipio a municipio según las leyes (catalán, aranés, valenciano
  con sus zonas castellanohablantes, gallego, euskera con la zona mixta de Navarra, asturiano protegido).
- Capa «Ancient peoples»: cada hexágono en el territorio del pueblo prerromano más cercano según Pleiades
  (Vaccaei, Vascones, Cantabri, Ilergetes, Turdetania…), sin que dos vecinos compartan color.
- Capa «Museums»: los 2.517 museos que Wikidata sitúa en España, contados por hexágono y nombrados en el tooltip.
- Capa «Food & drink»: las 292 denominaciones de calidad con zona (DOP, IGP, vinos de pago y de calidad) que cubren
  cada hexágono, con sus nombres al pasar el ratón (MAPA; España tiene 398 nombres en el registro de la UE).
- Recursos: centrales eléctricas en servicio (nucleares, hidráulicas, bombeo, ciclos combinados, carbón, fuel de
  las islas, y eólica, solar y baterías sumadas por hexágono), de powerplantmatching y, en Canarias, de OpenStreetMap.
- Universidades: las 20 presenciales con más alumnos (SIIU, curso 2024-25) como maravillas, en el municipio donde
  estudian más de sus alumnos. España no publica el gasto en I+D por universidad, así que se ordenan por alumnos.
- Visitantes de 2025 de los 16 Parques Nacionales (informe del OAPN, solo en PDF, transcrito a
  `pipeline/sources/es/data/`); los parques se ordenan por visitas, como en EE UU: el Teide, primero, con 5,1 M.
- Aeropuertos (los 48 de AENA, con su tráfico de 2025 y la categoría de hub de la FAA por cuota de pasajeros) y puertos
  (las 28 Autoridades Portuarias por toneladas de 2025) en el mapa.
### Corregido
- Los sitios de Patrimonio Mundial compartidos con otros países (hayedos, mercurio de Almadén) se colocan en su parte
  española, y los de costa (Torre de Hércules) ya no se pierden en el agua.
- Especialidades de la industria española en los distritos: calzado (Elda, «Shoe town»), textil (Alcoi), confección
  (A Coruña, «Fashion town»), bebidas (Logroño) y alimentación (Girona).
- Lente de patrimonio: Bienes de Interés Cultural por hexágono (15.634, Wikidata), en un grupo nuevo «Heritage».
- Maravillas repensadas: los 50 sitios de Patrimonio Mundial (la Alhambra, Altamira, la Mezquita…), los 16 Parques
  Nacionales y 81 catedrales, 144 en total, cada una con su dibujo (campanario, casco antiguo, cueva, palacio…).
  Fuente nueva `wikidata_es` (CC0).
- README propio de spainciv (inglés, con resumen en castellano) y capturas de España; el README de Karpathy pasa a
  `docs/USACIV.md`.
- Maravillas de España: los 16 Parques Nacionales (límites oficiales del OAPN), ordenados por superficie, con sus
  hexágonos protegidos (`spain_wonders`).
- Publicado en https://spainciv.djinnfoundry.com/ (Cloudflare Pages), con título, tarjetas sociales en español y
  og-image propios; `pipeline/site.py` escribe la página de cada país al servir o empaquetar, sin reconstruir datos.
- Línea de créditos en el mapa con la atribución del ANE (CC BY 4.0) y el crédito a usaciv; la imagen para compartir
  imprime las fuentes y la dirección del país.
- Carreteras (autovías y autopistas, carreteras principales) y ferrocarril de España sobre los hexágonos, con la regla
  de EE UU y Natural Earth 1:10m (`spain_infrastructure`). `build_roads` recibe la clasificación de cada país.
- Ciudades = las 86 grandes áreas urbanas del AUDES 2025 (Ministerio de Vivienda), como los metros de EE UU, con sus
  municipios miembros emparejados por nombre y comprobados contra el Padrón. El área de Madrid: 52 municipios, 6,6 M
  de habitantes. Lector XLSX con la biblioteca estándar (`core/xlsx.py`).
- Fronteras y capitales municipales del SIANE del IGN (CC BY 4.0, vía rOpenSpain/mapSpain) en lugar de GISCO LAU, que
  era solo de uso no comercial. Las ciudades están ahora en su capital municipal y el 100 % de la población cae en
  hexágonos. Lector de GeoPackage con la biblioteca estándar (`core/gpkg.py`).
- Distritos y tipos de ciudad de España con la regla de EE UU sobre el empleo del Censo por división CNAE (tabla 69980,
  151 ciudades; referencia nacional en la 69960). Catálogo CNAE propio (sin Encampment). Castelló sale «Ceramics
  city» (división 23), Valladolid «Motor city».
- Rendimientos Food, Production, Science y Culture, empleo por industria y ocupados de ciudades, provincias y nación.
  Salen del Censo anual del INE (ocupados por sección CNAE donde viven, 2024: tablas 69962 y 69992), traducido a las
  claves de industria de EE UU. Una primera versión con la afiliación a la Seguridad Social, que solo llegaba a
  provincias, se sustituyó por esta. En Castellón, la manufactura es la primera industria.
- Panel de provincia con los nombres del país: «Provincia», código INE, «rank among provincias».
- Lente de renta para España: renta neta media por persona del INE ADRH 2024 (tabla 30824), en euros.
- Primer mapa de España en `sites/es/data` (`pipeline serve --country es`):
  - 52 provincias y 8.132 municipios del SIANE (IGN) 2026;
  - relieve ETOPO1 y cubierta CORINE 2018;
  - 153 ciudades del Padrón 2025;
  - PIB provincial 2024.
- Fuentes de España en `pipeline/sources/es/`: `siane`, `etopo_es`, `natural_earth_es`, `corine`, `ine_padron`,
  `ine_pib`, `ine_adrh`.
- Builder `spain` (ciudades, provincias, nación y lentes), construido con los helpers de EE UU.
- Configuración por país (`pipeline/countries`, opción `--country us|es`) con proyección, hexágono, margen, niveles,
  moneda, regiones fuera del mapa, capital, umbrales de relieve y carpetas.
- Proyecciones en `core/geo.py`: LAEA esférica, LAEA elipsoidal (EPSG:3035) y recuadros (`InsetProjection`), con
  `to_web()` para el navegador.
- `web/js/geo.js`: invierte en el navegador la proyección de `world.json`. Un test con node comprueba que coincide con
  Python.
- Bloque `country` en `world.json`.
- Decodificador PNG con la biblioteca estándar (`core/png.py`).
- `fetch` admite una raíz de confianza extra por descarga.
- Tests: proyecciones (incluido el ejemplo de EPSG), países y registros, España, PNG, CORINE, INE y umbrales de relieve
  (de 176 a 227).
- `DECISIONS.md`, `ROADMAP.md`, `CHANGELOG.md`, `NOTICE`, `UPSTREAM.md` y `docs/SPAIN.md`.

### Cambiado
- Fuentes y builders van por país (`COUNTRIES`, `REQUIRES` por país); `world` recibe sus entradas por un adaptador.
- Las rutas de datos dependen del país activo; `store.load_web` sustituye a las lecturas a mano de `web/data`.
- `lenses`: el reparto de población y las lentes de suelo son funciones neutras.
- Web: el nombre, la URL, los niveles y la moneda salen de `world.json` (`$` o `€`, unidad `eur`). El panel de ciudad
  cita las fuentes de su país.
- Los carteles de ciudad se rotulan según la escala del mapa, no según el tamaño del hexágono.
- `world`: umbrales de relieve por país, regiones más pequeñas que un hexágono, rangos de río enteros.
- `package` empaqueta el producto del país activo con sus datos.

### Arreglado
- `DECISIONS.md` ya no lleva rutas locales ni nombres de equipos (va dentro del zip de código público).
- Licencia: el sitio empaquetado lleva `LICENSE` y `NOTICE` (antes solo dentro del zip de código), la ayuda de
  spainciv da el crédito a usaciv y el README dice que es un fork.
- El nombre de la imagen compartida convertía la ñ y los acentos en guiones (apuntado en `UPSTREAM.md`).

### Verificado
- EE UU: los 15 ficheros de `web/data` salen idénticos byte a byte a los del original con la misma caché, salvo el
  bloque `country` de `world.json`.
