# Roadmap

Lo que falta para spainciv, por orden de valor. Al terminar algo se borra de aquí y se apunta en `CHANGELOG.md`; las
decisiones que salgan van a `DECISIONS.md`.

## Ahora

1. **Revisión de David** de las decisiones marcadas «Claude» en `DECISIONS.md`.

## Siguientes mecánicas de SimGrammar (en curso, 2026-12-01)

Elegidas por David de la lista de 25 (en el vault, «spainciv - siguientes 25 mecánicas»). Una rama por mecánica, cinco tandas en paralelo:

- **Juego:** desbloqueos y compartir resultado (`feat/logros`), encargos de los consejeros (`feat/encargos`).
- **Rutas y Unciv:** de A a B (`feat/rutas`), maravillas construibles (`feat/maravillas-unciv`), cadenas de eventos (`feat/eventos-unciv`).
- **Tiempo:** velocidad de reproducción (`feat/velocidad`, hecha: A90, E265), la red de tren crece (`feat/tren-historia`), batallas (`feat/batallas`).
- **Territorio:** lo urbanizado (`feat/urbanizado`), clasificación del suelo (`feat/clasificacion-suelo`), incendios día a día (`feat/incendios-diarios`), acuíferos (`feat/acuiferos`).
- **Servicios y economía:** listas de espera (`feat/listas-espera`), chimeneas (`feat/chimeneas`), tuberías (`feat/tuberias`), periodo medio de pago (`feat/pago-proveedores`).
- **Servicios y economía:** apellidos (`feat/apellidos`), listas de espera (`feat/listas-espera`, hecha: E290-E294), chimeneas (`feat/chimeneas`), tuberías (`feat/tuberias`), periodo medio de pago (`feat/pago-proveedores`).
- **Servicios y economía:** apellidos (`feat/apellidos`), listas de espera (`feat/listas-espera`), chimeneas (`feat/chimeneas`), tuberías (`feat/tuberias`, hecha: gasoductos, oleoductos y plantas de GNL), periodo medio de pago (`feat/pago-proveedores`).

## Mecánicas de SimGrammar (integradas el 2026-11-30)

Recuento con la regla de Yohei: 42 presentes y 6 parciales de 199 (29 el 2026-11-28 y 13 de estas familias). Las siete familias (Población, Información, Economía, Gobierno, Entorno, Logística y Recursos) están integradas; el detalle de cada mecánica está en `CHANGELOG.md`.

## Huecos conocidos

- ¿Dónde te mudarías? (E250): David decide si, al elegir el tren a Madrid, las 13 áreas sin tren desde una estación de
  su lado del mar salen de la clasificación en vez de contar todas como el viaje más largo, que es lo que hacen ahora.
- Cómo creció tu pueblo (E686, E687, E710, E711): David decide (a) qué año lleva un edificio del Catastro con partes de
  varios años: `beginning`, la más antigua, lo hecho, o `end`; planta anterior a 1981, Cartagena 46,8 % frente a 32,9 %,
  Benidorm 45,5 % frente a 37,3 %, Rivas-Vaciamadrid 5,7 % frente a 1,4 %; (b) los dos umbrales de lo que no es un
  edificio, el doble de la superficie construida y 10 ha (con 10 ha se van también las fábricas de Ford, SEAT y Opel);
  (c) si Gipuzkoa entra con su mitad fechada, lo que obligaría a publicar `edificado.json` en CC BY-SA 4.0. Si un día se
  quiere otra medida, la superficie construida solo existe en el Catastro, no en los forales.
- Red de tren histórica (E267): acaba al final de 2023; faltan la variante de Pajares (29-11-2023) y la línea nueva
  Plasencia-Badajoz (julio de 2022), y no hay Canarias, Ceuta ni Melilla, que la base de la Universitat de Lleida no
  trae. Zaragoza-Huesca lleva 2001 (la prensa da 2003) y las estaciones de alta velocidad de Ourense y Medina del
  Campo llevan años dudosos: se corrigen cuando haya una nota oficial (F111). 257 estaciones nombran su tramo de otra
  forma que el fichero de líneas.
- Tráfico (E166, E167): faltan las redes autonómicas y forales sin capa por tramos de 2024 (País Vasco, Baleares,
  Canarias) y, si un día se quiere, las redes regionales que ya se miraron (Comunitat Valenciana, Madrid, Catalunya,
  Diputació de Barcelona).
- Elecciones (E121-E124): solo las generales al Congreso; faltan las europeas de 2024 (mismo formato, una sola
  circunscripción), la decisión de David sobre 1977-1982 (E123), el voto de los residentes en el extranjero, que el
  Ministerio no reparte por municipios (y cuya fila nacional no cuadra con los municipios en 1977, 1979 y 1982), los 97
  municipios de hoy sin resultado en 1982 (95 códigos que faltan en el fichero), los ficheros anteriores a 2000
  marcados como no oficiales y un cruce de municipios que no tiene en cuenta las transferencias de término entre
  municipios que siguen existiendo.
- Lentes diarias (E32, E38): trabajan fuera, esperanza de vida y bodas solo tienen dato propio en unos 150 municipios;
  los demás llevan el resto de su provincia (o la provincia, en la esperanza de vida). Incendios: faltan los
  menores de unas 30 ha que no ve el EFFIS, y no hay lente de inundaciones (sin conjunto oficial abierto por municipio).
  La banda ancha es cobertura, no contratación.
- Minas: la lista por mina más reciente del IGME es la de 2019; La Parrilla (wolframio, desde 2020) y Alquife (hierro,
  2021) no salen. Cuatro de las 25 están en el centro de su municipio (sin yacimiento del BDMIN que case).
- Hacienda pública (E137, E138): el IRPF queda en blanco en el País Vasco y Navarra (haciendas forales, fuera de la
  estadística de la AEAT) y los municipios de 1.000 habitantes o menos llevan la cifra de su grupo provincial. Faltan
  los ayuntamientos sin liquidación de 2024 en Hacienda (1.277, entre ellos los 51 de Álava y 234 de los 272 de
  Navarra). La liquidación de 2025 solo es un avance; cuando sea definitiva, subir `conprel.YEAR`: la lente «Cada 100 € del
  ayuntamiento» y el «Cada 100 €» del consejero la siguen sin más cambios.
- Hospital y Urgencias (E235, E236, E168): cada municipio cuenta desde su capital, así que los de muchos núcleos (parroquias
  gallegas, Lorca, Cáceres) salen más cerca de lo que están; con las entidades del Nomenclátor (unas 60.000) serían
  unas siete veces más rutas. Los puntos de urgencias abren casi todos solo fuera del horario de los centros de salud.
  El servicio de rutas no tiene transbordadores: un municipio de una isla sin hospital propio se quedaría sin valor (hoy
  no hay ninguno). Tampoco sale de 12 municipios de la península con carretera (Berrocalejo, El Gordo, Tresviso,
  Gistaín…), ni desde la capital ni desde la entidad de población del mismo nombre, que se quedan sin valor, ni de
  Llívia, que solo llega por Francia. Contra OSRM sobre OpenStreetMap sus tiempos salen parecidos en la mediana (0,98 en
  50 rutas de muestra), pero algunas rutas salen el doble (de Carmona a El Tomillar, 63 min frente a 32) y no se
  corrigen; si David lo prefiere, se puede pasar todo a un enrutador sobre OSM (F69). Los centros de atención primaria
  (CatCentrosAP, 13.053) no entran: doblarían las rutas y muchos consultorios abren unas horas a la semana. Un 16 % de
  los puntos de urgencias está en la capital de su municipio porque el geocodificador no encuentra su dirección y el
  catálogo dice que está en la capital; 10 de otro núcleo que no encuentra quedan fuera. Urgencias sale moteada (cada
  municipio con punto propio está a 0 min): falta decidir si sigue como lente o pasa al tooltip de Hospital. Contraste pendiente con «Hospital Accessibility in Spain» (Mendeley, DOI
  10.17632/gt4wzxsyn8.2, CC BY 4.0), cuyos ficheros daban 404 el 28-11-2026.
- Cada fuente nueva de España necesita su ficha en `texts_es.SOURCES`, o sale en inglés en el Almanaque.
- Lentes de fauna (E94, F38): son las cuadrículas de 2013-2018. España mandó a la UE las de 2019-2024 en julio de 2025,
  pero el MITECO aún no las publica (comprobado el 2026-11-27). Cuando salgan, cambiar las URL y el periodo de
  `especies.py`: los códigos de cuadrícula son los mismos. Se ve la falta en el lobo (552 cuadrículas en el mapa;
  la distribución de 2019-2024 del censo tiene 1.357 de presencia estable) y en el lince, que el censo de 2025 ya cuenta
  en la Región de Murcia, Castilla y León y la Comunidad de Madrid.
- Trabajo (E141–E144): el salario medio es provincial y no hay dato en Álava, Gipuzkoa, Bizkaia y Navarra, que la AEAT
  no cubre; no existe un salario medio municipal abierto. Desde 2022 el SEPE no publica los municipios con menos de 5
  parados y la Seguridad Social escribe «>=N» en los totales con casillas ocultas. El denominador pasa del Padrón al
  censo en 2021 (-0,03 % en España). Ocho municipios pequeños (Arratzu, Anadón, Rezmondo…) no salen en los
  ficheros de la Seguridad Social y no tienen afiliaciones.
- Lentes de energía (E233, F95, F61–F63): la potencia renovable de Canarias no está en ninguna fuente abierta con su
  potencia por central (powerplantmatching solo trae dos parques, mal situados; con OpenStreetMap la lista da 72 MW de
  los 1173 de Red Eléctrica), así que el consejero deja las dos provincias sin total. Tres montones de centrales en
  un centroide (junto a Zaragoza, Lubián y Tarifa) esperan una posición con fuente. Ceuta y Melilla toman el viento del atlas a resolución completa,
  en parte del fichero de Marruecos; dos de los 17 puntos de tierra de Ceuta y uno de los 12 de Melilla siguen
  sin valor. El Atlas Eólico del IDAE
  (`atlaseolico.idae.es`) no resolvía en DNS el 2026-11-28, y `potencia-instalada` de REData devolvía 500 en todas
  las variantes probadas: si vuelven, comparar con ellos. La potencia no tiene autoconsumo.
- El oro de las ciudades queda vacío: no hay PIB municipal oficial, y la renta o las bases del IRPF no lo sustituyen (E9).
- Valor de la vivienda: la lente es provincial (E49); el valor tasado municipal (más de 25.000 habitantes) solo está en un XLS binario de un servidor que responde 503. Si vuelve, la lente puede bajar a municipio.
- Lentes de personas: la edad es la media (no hay mediana municipal), los estudios superiores cuentan desde los 15 años (E39) y la vivienda en propiedad es del Censo de 2021, sin los 1.357 municipios de secciones confidenciales (E39).
- La renta de los hogares es una media (el INE no publica la mediana municipal) y el alquiler de un área es la media de medianas municipales ponderada por contratos (E27, E29).
- Los campos de los consejeros apuntan a los ids de fuente de EE UU (`acs_1yr`, `bea_gdp`) también en España.
- Los ciudadanos de la City View y los desastres siguen siendo solo de EE UU. Las rutas comerciales de España son de
  mercancías por carretera entre comunidades (A30). Falta el comercio exterior por provincia en euros, que el plan
  saca de DataComex (Secretaría de Estado de Comercio, con los datos de Aduanas de la AEAT): David decide si entra y
  cómo se dibuja.
- Ejército (E67): faltan los efectivos por provincia del Anuario Estadístico Militar (ODS de 2023 en datos.gob.es;
  `publicaciones.defensa.gob.es` no respondía el 27-11-2026) y el gasto de Defensa por provincia. Los límites son los
  de OpenStreetMap, y 165 de las 478 instalaciones no tienen rama (oficinas, residencias, institutos del Órgano
  Central y sitios cuyo nombre no la dice).
- Distritos: describen el municipio núcleo de cada área (5 de las 86 áreas tienen un núcleo sin divisiones CNAE en el
  Censo y se quedan sin distritos); los municipios no tienen distritos propios. Sin Encampment (defensa no se separa a
  dos dígitos).
- Empleo de las áreas: sin los miembros de menos de 500 habitantes (tres áreas, unos 6.500 residentes).
- El Padrón 2025 tiene 8.138 municipios y el SIANE 2026 8.132.
- 298 hexágonos de mar, sobre todo alrededor del recuadro de Canarias, no tienen muestras de ETOPO (bajo el recuadro se descartan a propósito).
- En la vista inicial, el minimapa tapa parte del recuadro de Canarias.
- Platos regionales: llegan a la provincia, no a la comarca; no hay fuente más fina. La cobertura de la Wikipedia es
  desigual (Madrid 47, Álava 1).
- Lenguas: falta el aragonés y el catalán de Aragón (sin lista publicada de municipios) y los dialectos (sin
  delimitación oficial).
- Bandera Azul: cada playa va a la costa de su municipio, no a su posición; se podría afinar con las playas de Wikidata.
- Bares: OpenStreetMap no es un censo (42.122 bares y pubs); en los pueblos poco mapeados un cero puede ser un bar sin
  mapear, y en los muy pequeños un solo bar dispara la tasa por habitante.
- Fiestas: la colocación es a mano (CSV); una declaración nueva en turismo.gob.es hace fallar el build hasta situarla.
  Faltan las fiestas de interés turístico autonómicas.
- Embalses (E91): los datos son los provisionales del Boletín; los validados del Anuario de Aforos no entran. 15
  embalses retirados no tienen posición abierta. No hay aguas subterráneas ni datos de Baleares y Canarias (el Boletín
  no los da). Contraste hecho con 20 notas semanales de prensa del MITECO: 26-9, 3-10, 10-10, 17-10, 24-10, 31-10, 14-11
  y 21-11-2023; 8-10, 15-10, 22-10 y 26-11-2024; 4-11 y 18-11-2025; 24-2, 29-9, 3-11 y 17-11-2026 coinciden con la cifra
  nacional de la lente (y con las cuencas que nombran). Difiere la del 18-8-2026: la nota dio 37.107 hm³ (66,2 %) y la
  base da hoy 37.187 (66,4 %), por una revisión posterior, sobre todo en el Duero; la nota del 3-11-2026 da 56.043 hm³
  de capacidad y la lente 56.049. Las posiciones de 16 grandes embalses (Alcántara, Buendía, Mequinenza, Almendra,
  Entrepeñas, Iznájar, Cenajo, Yesa, Contreras, Alarcón, Valdecañas, Riaño, Belesar, Sau, Canelles, Ricobayo) y sus hm³
  coinciden con `Embalses_Mapa`; las situadas con Wikidata son verosímiles. Falta contrastar 1995 con una nota de prensa.
- Contaminación del aire (E181, F71): solo se colorean los 359 hexágonos con estación del MITECO; el resto queda sin
  valor y la pista nombra la estación más cercana a 40 km o menos. Para cubrir todo el mapa harían falta los mapas
  interpolados de 1 km de la EEA (GeoTIFF, CC BY 4.0; `sdi.eea.europa.eu` no respondía desde aquí el 28-11-2026, y el
  pipeline no lee GeoTIFF) o el reanálisis europeo de CAMS (clave de ADS, formato sin comprobar): David decide si entra
  uno y cuál. Faltan el PM10, el SO₂ y el benceno, que la misma evaluación trae.
  Con un panel a la izquierda en el escritorio (1440 px), el minimapa tapa el recuadro de Canarias: 37 de sus 45
  estaciones de NO₂ quedan debajo. Pasa con todos los paneles de la izquierda (fiestas, clima, embalses), así que el
  arreglo es del encuadre común, no de esta lente.
- Tren a Madrid (E101): el horario es de un día fijo y hay que reconstruirlo cada mes (el fichero de Cercanías
  cubre un mes). Sin clave del NAP, Ouigo sale de la copia de Mobility Database, que acaba el 12 de diciembre de 2026
  (`check` lo avisa), y el fichero propio de Renfe Feve no entra: cuentan los trenes de Feve del fichero AV/LD de
  Renfe, pero la vía métrica sin tren en ese fichero no se dibuja. Faltan FGC, Euskotren, FGV, SFM, metros y tranvías.
  16 pares de paradas no casan con las vías de OpenStreetMap y su vía no se dibuja (Granada–Guadix, Murcia–Alhama–
  Totana–Lorca, Antequera AV–Málaga, entre otros); hay que compararlos con la declaración sobre la red de Adif antes
  de publicar. Ese día la R3 solo tiene trenes de La Garriga al norte y desde 56 estaciones con tren no se llega a
  Madrid; la nota lo dice, sin la causa, que el horario no da.
- Pernoctaciones hoteleras por punto turístico (EOH del INE): fuera; el INE solo publica cada punto en sus meses de
  temporada (F24).
- Pueblos prerromanos: las fronteras son territorios del punto más cercano de Pleiades, no límites históricos.
- Rendimiento: el primer dibujado tras cambiar de zoom bajó a la mitad (A26), pero con la CPU frenada ×4 sigue
  bloqueando de 0,5 a 0,9 s cuando el zoom cae en un cubo de sprites frío (pintar los sprites y planes de la escala
  nueva), y el margen que se pinta en tiempo libre puede retrasar una rueda que llegue justo entonces. Quedan el
  worker con OffscreenCanvas (sprites, mundo y capas registradas en otro hilo) o un relieve desde 8 px, que cambia la
  imagen; repintar por bandas se probó y se descartó (A18).

## Más adelante

- **Parques nacionales como maravillas naturales en Unciv** (fase 2 del álbum, fuera de E82). Los datos están:
  `wonders.json` tiene los 16 parques con sus límites del OAPN y sus hexágonos, y un mod puede añadir terrenos
  `"type": "NaturalWonder"` en `jsons/Terrains.json` (`TileNormalizer` conserva el `naturalWonder` de una casilla si
  el ruleset lo tiene). Lo que cuesta, visto en el código de Unciv 5.0.1: el tileset por defecto es HexaRealm, con
  FantasyHex de reserva, y `TileLayerTerrain` se salta las imágenes que no existen, así que una maravilla sin imagen
  propia sale como un hexágono vacío; hacen falta 16 imágenes, o una registrada con 16 nombres, y el atlas de
  `pipeline/play.py` hoy guarda un icono por página. Rendimientos, `occursOn` y `turnsInto` de cada parque serían
  convenciones del juego nuevas, a explicar en las páginas de jugar; `unciv.without_mod` tendría que quitarlas del
  mapa sin mod y el arnés comprobar que cada maravilla sobrevive al editor. Toca los mismos ficheros que
  `feat/unciv-comunidades` (`spain_unciv.py`, `play.py`, traducciones del mod): mejor después de que esa rama entre.
- **Avisos de AEMET de hoy**: la lente de avisos cuenta el archivo fijado hasta el 29-11-2026 (A81). Un «parte de
  hoy» con los avisos en vigor saldría del mismo endpoint de AEMET OpenData (`avisos_cap/ultimoelaborado/area/{area}`), pero
  necesita la clave en cada publicación y un mapa que se reconstruya a diario.

## Publicación

- Despliegue del mapa a mano (`pipeline package --country es` y `wrangler pages deploy`, D16); automatizarlo cuando
  vuelvan los créditos de GitHub Actions.
- Publicar el anuncio en X (borrador preparado; lo publica David).

## Por decidir (David)

- Avisos de AEMET (E242, E243): si el año por defecto es el último completo (2025, como hoy) o se añade además la
  media de 2019-2025 al selector; y si los avisos costeros van en su propio grupo sobre los hexágonos de costa (como
  hoy), se dejan fuera o se suman al «Todos» de la zona terrestre.
- Nombres de las comunidades en inglés: hoy van como los escribe el INE en los dos idiomas, como en el calendario de
  fiestas; pasar a «Catalonia», «Basque Country»… es un `tr()` en `community_name` (E82).
- Tren a Madrid (F42): abrir una cuenta en el NAP para la clave (`NAP_API_KEY`), que trae Ouigo oficial y Renfe Feve;
  si vale el fichero no oficial de Iryo; y si se acepta la cláusula «siempre actualizada» de la licencia del MITRAMS
  con un horario de un día fijo (hoy la fecha sale en la lente y en el Almanaque).
- Si los `web/data` de EE UU se regeneran con datos de hoy.
