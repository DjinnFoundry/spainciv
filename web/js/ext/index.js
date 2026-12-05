// Extension loader. Each entry is a folder under web/js/ext/ whose index.js exports install(app) (sync or async).
// `app` is the API object built in main.js (also window.__app). A missing folder is reported with console.info and
// skipped, and a failing install() is logged as an error; neither stops the others. Modules are fetched in parallel and
// installed in list order. Some extensions import another's DOM-free modules (a model, a series, a solar or calendar
// helper): the advisors' views read the models of the panels they summarise, the game and «A la vuelta» those of the
// cards they deal, and lenses share year, route and link helpers. Leaving out a folder therefore also leaves out every
// extension that imports from it; `grep -r 'from "\.\./<folder>/' web/js/ext` lists them.
// layers/: static map layers (roads, rail, ports, forts, wonders, trade routes) and their toggles.
// lang/: the language switch of a country published in several languages.
// game/: the daily game "Adivina el hexágono", for a country whose page settings enable it.
// fiestas/: the fiesta calendar, for a country whose data has fiestas.json.
// sun/: the sun lens "Sol y reloj", for a country whose page settings enable it.
// clima/: the climate of the month, for a country whose data has clima.json (its month is shared with fiestas/ and bodas/).
// bodas/: «Bodas del mes», the weddings of each month by province, for a country whose data has bodas.json and whose
//   lenses have «Bodas religiosas» (the third page of the shared month, after fiestas/ and clima/).
// turistas/: «Turistas del mes», the tourist trips of each month per resident, for a country whose data has
//   turistas.json and whose lenses have «Turistas por vecino» (the fourth page of the shared month, after bodas/).
// paraguas/: the tooltip of the lens «Paraguas sí o no», for a country whose lenses.json has it.
// explore/: the fog of war "España por descubrir", for a country whose page settings have `explore`.
// embalses/: the reservoirs week by week, for a country whose data has embalses.json.
// escasez/: the official scarcity scenario of each unit month by month, for a country whose data has escasez.json
//   (after embalses/, whose lens it follows in the picker).
// aire/: air pollution at the measuring stations (NO2, PM2.5, ozone days), for a country whose data has aire.json.
// cortes/: the power cuts (TIEPI) of each province by zone and year, for a country whose data has cortes.json.
// chimeneas/: the releases to air each industrial complex declared to PRTR-España, for a country whose data has chimeneas.json.
// aguas/: the official class of every bathing-water point, for a country whose data has aguas.json (after chimeneas/,
//   whose lenses it follows in the picker).
// ruido/: the share of each hex at 55 dB or more at night on the official noise maps, its units and «Sin mapa», for a
//   country whose data has ruido.json (after aguas/, whose lens it follows in the picker).
// covid/: COVID-19 cases, admissions and deaths by province week by week, for a country whose data has covid.json.
// transit/: the lens of hours to Madrid by train, its track and its stations, for a country whose data has transit.json.
// traffic/: the road traffic and heavy vehicle lenses and their roads, for a country whose data has traffic.json.
// timeline/: who of the great people was alive in a year, for a country whose data has personajes.json.
// batallas/: the battles and sieges by decade or century, for a country whose data has batallas.json.
// titulos/: the noble titles named after a municipality and the latest succession, for a country whose data has
//   titulos.json (after batallas/, whose lens it follows in the picker).
// silos/: the State's wheat silos and granaries year by year, for a country whose data has silos.json (after batallas/).
// proyecciones/: INE's population projections by province and year, for a country whose data has proyecciones.json.
// novedades/: what changed in the data, for a country whose data has novedades.json.
// rci/: the lens «Residencial, comercial, industrial» and its meter, for a country whose data has rci.json (after
//   ponencia_age, whose Catastro lenses it follows in the picker).
// expedicion/: one finding from the data per click, for a country whose data has expediciones.json.
// compare/: the comparative legend (the hovered hex, the country's figure, by resident, a province), for a country whose
//   page settings have `compare`.
// migration/: the migration lenses (within Spain, from abroad, between provinces), for a country whose data has migration.json.
// trabajo/: registered unemployment and affiliations month by month, for a country whose data has trabajo.json.
// huelgas/: days not worked due to strikes per 1,000 employees by province and year, for a country whose data has huelgas.json.
// empleoPublico/: people working for the public administrations per 1,000 residents by province, for a country whose
//   data has empleo_publico.json.
// sismo/: «¿Aguanta tu casa?», the seismic acceleration and homes-built-before lenses side by side, their panel and the
//   earthquakes, for a country whose data has sismo.json.
// edificado/: «Cómo creció tu pueblo», the ground under today's buildings year by year and the year half of it stood,
//   for a country whose data has edificado.json (after sismo/, whose «Viviendas construidas antes de…» it follows).
// patentes/: patent and utility model applications per 100,000 residents by province and year, for a country whose data has patentes.json.
// elecciones/: the general elections one at a time, for a country whose data has elecciones.json.
// despensa/: the pantry lens's food picker, tooltip and ranking, for a country whose data has despensa.json.
// unDia/: «Un día en España», what people do at each ten minutes of the day by community and the view «La comida y el
//   sol», for a country whose data has un_dia.json.
// avisos/: AEMET's orange and red warnings by zone and year, for a country whose data has avisos.json.
// calor/: the deaths MoMo attributes to heat by province and day of each summer, for a country whose data has calor.json.
// mudarte/: «¿Dónde te mudarías?», the urban areas ordered by the visitor's criteria, for a country whose data has mudarte.json.
// apellidos/: the surnames by province and the search for yours, for a country whose data has apellidos.json.
// nombres/: the babies' names by year and the residents' names by decade, their panel and the game «¿De qué década?»,
//   for a country whose data has nombres_bebes.json and nombres_decadas.json (after apellidos/, in the same group).
// tuberias/: the gas and oil pipelines, LNG terminals and gas connections switch, for a country whose data has tuberias.json.
// canadas/: the drove roads lens and the royal drove roads switch, for a country whose data has canadas.json.
// calzadas/: the Roman roads switch, for a country whose data has calzadas.json.
// railHistory/: the railway network year by year and when the railway arrived, for a country whose data has tren_historia.json.
// incendios/: the big wildfires day by day as the VIIRS satellites saw them, for a country whose data has incendios_dia.json.
// rutas/: the driving-time lens and the panel "De A a B", for a country whose data has rutas.json (after transit/,
//   whose lens it follows in the picker); with tren_coche.json, the panel adds the train and its game.
// trenCoche/: the lens «¿Tren o coche?», for a country whose data has tren_coche.json and rutas.json (after rutas/,
//   whose lens it follows in the picker).
// playa/: the lens «¿A cuánto la playa?», km to the sea and the drive to the coast, for a country whose data has
//   playa.json (after sun/, whose «Sol y reloj» it follows in the picker).
// eclipses/: the lens «Eclipses de Sol», the eclipses of 2026, 2027 and 2028 hex by hex and their moving shadow, for a
//   country whose data has eclipses.json (after playa/, whose lens it follows in the picker).
// ahora/: «España ahora», the night over the map minute by minute and the card of today (clocks, sun, fiestas falling on
//   their date, the next eclipse), for a country whose page settings say `sunset: true` (after eclipses/, whose lens
//   its card links to).
// cien/: the lens «Cada 100 € del ayuntamiento», what each €100 of the town halls goes to and comes from, and the
//   panel «Tu ayuntamiento», for a country whose data has hacienda_cien.json (after playa/, last of the lenses).
// parque/: the lens and panel «Pon tu parque», MITECO's environmental zoning for a wind farm or a solar plant and the
//   game of placing one, for a country whose data has parque.json (after cien/; its lens follows renewables_mw).
// hermanados/: the lens and panel «Hermanados», the twinnings of each municipality and the lines to its partners,
//   for a country whose data has hermanados.json (before spots/, which rings its hexes; its lens follows social_trust).
// spots/: a ring on each hex with a value of a sparse lens (`spots: true`, the Imserso spas), for a country whose lenses
//   have one.
// cazador/: the panel «Cazador y presa» (lynx and wolf beside the rabbit, roe deer and wild boar hunted and where they
//   lived), for a country whose data has cazador_presa.json.
// medico/: «El médico que viene», the straight line from a hex's consultorio-only villages to their centro de salud
//   on hover, for a country whose data has atencion_primaria.json.
// choques/: the lens and panel «Accidentes con animales», the DGT's accidents with an animal involved at their road and
//   km, for a country whose data has choques_animales.json (after cazador/, whose panel it links to; its lens follows
//   caza_jabali).
// credits/: the phone's fold of the map's credit line, for a country whose page settings have `credits_fold`.
// vuelta/: «Desde tu última visita», what moved since the data the visitor last saw, for a country whose data has vuelta.json.
// welcome/: «Por dónde empezar», doors to the game, a lens and the advisors, for a country whose page settings have
//   `welcome` (last, so it knows which of them the map has).
import { fresh } from "../app/stale.js";

const MODULES = ["./cityView/index.js", "./advisors/index.js", "./layers/index.js", "./lang/index.js", "./game/index.js", "./fiestas/index.js",
  "./sun/index.js", "./clima/index.js", "./bodas/index.js", "./turistas/index.js", "./paraguas/index.js", "./explore/index.js", "./embalses/index.js", "./escasez/index.js", "./cortes/index.js", "./covid/index.js", "./aire/index.js", "./chimeneas/index.js", "./aguas/index.js", "./ruido/index.js", "./transit/index.js", "./traffic/index.js", "./timeline/index.js", "./batallas/index.js", "./titulos/index.js", "./silos/index.js", "./migration/index.js", "./proyecciones/index.js", "./novedades/index.js", "./rci/index.js", "./expedicion/index.js", "./compare/index.js", "./trabajo/index.js", "./huelgas/index.js", "./patentes/index.js", "./sismo/index.js", "./edificado/index.js", "./empleoPublico/index.js", "./elecciones/index.js", "./despensa/index.js", "./unDia/index.js", "./avisos/index.js", "./calor/index.js", "./mudarte/index.js", "./apellidos/index.js", "./nombres/index.js", "./tuberias/index.js", "./canadas/index.js", "./calzadas/index.js", "./railHistory/index.js", "./incendios/index.js", "./rutas/index.js", "./trenCoche/index.js", "./playa/index.js", "./eclipses/index.js", "./ahora/index.js", "./cien/index.js", "./parque/index.js", "./hermanados/index.js", "./spots/index.js", "./cazador/index.js", "./choques/index.js", "./medico/index.js", "./credits/index.js", "./vuelta/index.js", "./welcome/index.js"];

export async function installExtensions(app, list = MODULES) {
  const loads = list.map((spec) => fresh(import(spec)).then((m) => ({ m }), (err) => ({ err })));
  const installed = [];
  for (let k = 0; k < list.length; k++) {
    const spec = list[k];
    const { m, err } = await loads[k];
    if (err) {
      console.info(`extension ${spec} not loaded (${err.message || err})`);
      continue;
    }
    if (typeof m.install !== "function") {
      console.info(`extension ${spec} has no install(app); skipped`);
      continue;
    }
    try {
      await m.install(app);
      installed.push(spec);
    } catch (e) {
      console.error(`extension ${spec} failed to install`, e);
    }
  }
  app.extensions = installed;
  app.emit?.("extensions", installed);
  return installed;
}
