// Extension loader. Each entry is a folder under web/js/ext/ whose index.js exports install(app) (sync or async).
// `app` is the API object built in main.js (also window.__app). A missing folder is reported with console.info and
// skipped, and a failing install() is logged as an error; neither stops the others. Modules are fetched in parallel and
// installed in list order. Some extensions import another's DOM-free modules (a model, a series, a solar or calendar
// helper): the advisors' views read the models of the panels they summarise, the game and «A la vuelta» those of the
// cards they deal, and lenses share year, route and link helpers. Leaving out a folder therefore also leaves out every
// extension that imports from it; `grep -r 'from "\.\./<folder>/' web/js/ext` lists them.
// EXTENSIONS loads each folder, in install order (MODULES, their names); each describes itself at the top of its own
// index.js. INSTALL_AFTER lists [later, earlier] pairs: the later extension follows the earlier one in the picker or
// reads its state; tests/test_site.py checks them against MODULES.
import { fresh } from "../app/stale.js";

export const INSTALL_AFTER = [
  ["bodas", "fiestas"],
  ["turistas", "bodas"],
  ["escasez", "embalses"],
  ["aguas", "chimeneas"],
  ["ruido", "aguas"],
  ["titulos", "batallas"],
  ["silos", "batallas"],
  ["edificado", "sismo"],
  ["nombres", "apellidos"],
  ["rutas", "transit"],
  ["trenCoche", "rutas"],
  ["playa", "sun"],
  ["eclipses", "playa"],
  ["ahora", "eclipses"],
  ["cien", "playa"],
  ["parque", "cien"],
  ["choques", "cazador"],
  ["spots", "hermanados"],
];

export const EXTENSIONS = {
  cityView: () => fresh(import("./cityView/index.js")),
  advisors: () => fresh(import("./advisors/index.js")),
  layers: () => fresh(import("./layers/index.js")),
  lang: () => fresh(import("./lang/index.js")),
  game: () => fresh(import("./game/index.js")),
  fiestas: () => fresh(import("./fiestas/index.js")),
  sun: () => fresh(import("./sun/index.js")),
  clima: () => fresh(import("./clima/index.js")),
  bodas: () => fresh(import("./bodas/index.js")),
  turistas: () => fresh(import("./turistas/index.js")),
  paraguas: () => fresh(import("./paraguas/index.js")),
  explore: () => fresh(import("./explore/index.js")),
  embalses: () => fresh(import("./embalses/index.js")),
  escasez: () => fresh(import("./escasez/index.js")),
  cortes: () => fresh(import("./cortes/index.js")),
  covid: () => fresh(import("./covid/index.js")),
  aire: () => fresh(import("./aire/index.js")),
  chimeneas: () => fresh(import("./chimeneas/index.js")),
  aguas: () => fresh(import("./aguas/index.js")),
  ruido: () => fresh(import("./ruido/index.js")),
  transit: () => fresh(import("./transit/index.js")),
  traffic: () => fresh(import("./traffic/index.js")),
  timeline: () => fresh(import("./timeline/index.js")),
  batallas: () => fresh(import("./batallas/index.js")),
  titulos: () => fresh(import("./titulos/index.js")),
  silos: () => fresh(import("./silos/index.js")),
  migration: () => fresh(import("./migration/index.js")),
  proyecciones: () => fresh(import("./proyecciones/index.js")),
  novedades: () => fresh(import("./novedades/index.js")),
  rci: () => fresh(import("./rci/index.js")),
  expedicion: () => fresh(import("./expedicion/index.js")),
  compare: () => fresh(import("./compare/index.js")),
  trabajo: () => fresh(import("./trabajo/index.js")),
  huelgas: () => fresh(import("./huelgas/index.js")),
  patentes: () => fresh(import("./patentes/index.js")),
  sismo: () => fresh(import("./sismo/index.js")),
  edificado: () => fresh(import("./edificado/index.js")),
  empleoPublico: () => fresh(import("./empleoPublico/index.js")),
  elecciones: () => fresh(import("./elecciones/index.js")),
  despensa: () => fresh(import("./despensa/index.js")),
  unDia: () => fresh(import("./unDia/index.js")),
  avisos: () => fresh(import("./avisos/index.js")),
  calor: () => fresh(import("./calor/index.js")),
  mudarte: () => fresh(import("./mudarte/index.js")),
  apellidos: () => fresh(import("./apellidos/index.js")),
  nombres: () => fresh(import("./nombres/index.js")),
  tuberias: () => fresh(import("./tuberias/index.js")),
  canadas: () => fresh(import("./canadas/index.js")),
  calzadas: () => fresh(import("./calzadas/index.js")),
  railHistory: () => fresh(import("./railHistory/index.js")),
  incendios: () => fresh(import("./incendios/index.js")),
  rutas: () => fresh(import("./rutas/index.js")),
  trenCoche: () => fresh(import("./trenCoche/index.js")),
  playa: () => fresh(import("./playa/index.js")),
  eclipses: () => fresh(import("./eclipses/index.js")),
  ahora: () => fresh(import("./ahora/index.js")),
  cien: () => fresh(import("./cien/index.js")),
  parque: () => fresh(import("./parque/index.js")),
  hermanados: () => fresh(import("./hermanados/index.js")),
  spots: () => fresh(import("./spots/index.js")),
  cazador: () => fresh(import("./cazador/index.js")),
  choques: () => fresh(import("./choques/index.js")),
  medico: () => fresh(import("./medico/index.js")),
  credits: () => fresh(import("./credits/index.js")),
  vuelta: () => fresh(import("./vuelta/index.js")),
  welcome: () => fresh(import("./welcome/index.js")),
};

export const MODULES = Object.keys(EXTENSIONS);

// An extension of the list by its loader, whose literal import() the bundler (pipeline/bundle.mjs) turns into a chunk of
// its own; anything else (a URL, as the tests pass) is imported as it is.
const load = (spec) => (Object.hasOwn(EXTENSIONS, spec) ? EXTENSIONS[spec]() : fresh(import(spec)));

// `ready`: a promise the first install waits for (main.js: the extensions' strings), while the modules already load.
export async function installExtensions(app, list = MODULES, ready = null) {
  const loads = list.map((spec) => load(spec).then((m) => ({ m }), (err) => ({ err })));
  await ready?.catch((err) => console.error("strings not loaded", err));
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
