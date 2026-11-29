// Spanish strings of the road traffic lenses (web/js/ext/traffic) and their block of the commerce advisor (see
// web/js/i18n.js). Their description, note and rules are data texts of traffic.json.
export default {
  "traffic.lens.name": "Tráfico",
  "traffic.trucks.name": "Camiones",
  "traffic.loading": "Cargando los aforos de tráfico…",
  "traffic.loadError": "No se han podido cargar los aforos de tráfico.",
  "traffic.seg.head": "{road} ({prov}, pk {a}–{b})",
  "traffic.seg": "{count} vehículos al día, {heavy} pesados",
  "traffic.seg.none": "sin aforo en 2024",
  "traffic.more": { one: "y {n} tramo más", other: "y {n} tramos más" },
  // A stretch of traffic.json odd_heavy: its station's heavy share is over three times both neighbours' (DECISIONS E166).
  "traffic.odd": "(así lo da la fuente, frente al {a} y el {b} de las estaciones vecinas)",
  // Station types: the last digit of the Ministry's station code, with its days of counting a year (Criterios técnicos
  // del Mapa de Tráfico 2024, §4.1 and §4.2; the toll stations are virtual, the concession companies' daily figures, as
  // the Plan Nacional de Aforos in its annex says, §2.6); Navarra's categories, whose days the layer does not give.
  "traffic.station.0": "estación permanente (365 días de aforo al año)",
  "traffic.station.1": "estación primaria (42 o 49 días de aforo al año)",
  "traffic.station.2": "estación secundaria (12 días de aforo al año)",
  "traffic.station.3": "estación de cobertura (2 días de aforo al año; pesados estimados con la composición de una estación fija afín)",
  "traffic.station.4": "estación virtual de peaje (datos diarios de la concesionaria)",
  "traffic.station.5": "estación semipermanente (84 días de aforo al año)",
  "traffic.station.nav.0": "estación permanente de Navarra",
  "traffic.station.nav.1": "estación primaria de Navarra",
  "traffic.station.nav.2": "estación secundaria de Navarra",
  "traffic.station.nav.3": "estación de cobertura de Navarra",
  "traffic.station.nav.5": "estación semipermanente de Navarra",
  "adv.com.traffic.title": "Vehículos pesados en la red del Estado",
  "adv.com.traffic.km": "Red del Estado",
  "adv.com.traffic.kmValue": "{km} km",
  "adv.com.traffic.kmSub": "{n} tramos",
  "adv.com.traffic.vehKm": "Vehículos-km en {year}",
  "adv.com.traffic.vehKmSub": "IMD × longitud × 366 días",
  "adv.com.traffic.heavy": "De vehículos pesados",
  "adv.com.traffic.heavySub": "de más de 6 m",
  "adv.com.traffic.top": "Las carreteras con más vehículos pesados: su tramo más cargado de pesados",
  "adv.com.traffic.row": "{heavy} pesados al día",
  "adv.com.traffic.rowSub": "{prov} · {share} del tráfico",
  "adv.com.traffic.aria": "Carreteras con más vehículos pesados al día",
  "adv.com.traffic.note": "Vehículos de más de 6 m (camiones y autobuses) en un día medio de {year}, Mapa de Tráfico del Ministerio de Transportes. No entra un tramo cuya parte de pesados pasa del triple de la de las estaciones vecinas a los dos lados: el mapa lo deja como lo da la fuente y lo señala. Pasa el puntero por una fila para ver su tramo en el mapa; un clic o un toque lleva allí.",
};
