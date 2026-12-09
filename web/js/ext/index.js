// Extension loader. Each entry is a folder under web/js/ext/ whose index.js exports install(app) (sync or async).
// `app` is the API object built in main.js (also window.__app). A missing folder is reported with console.info and
// skipped, and a failing install() is logged as an error; neither stops the others. Modules are fetched in parallel and
// installed in list order. Some extensions import another's DOM-free modules (a model, a series, a solar or calendar
// helper): the advisors' views read the models of the panels they summarise, the game and «A la vuelta» those of the
// cards they deal, and lenses share year, route and link helpers. Leaving out a folder therefore also leaves out every
// extension that imports from it; `grep -r 'from "\.\./<folder>/' web/js/ext` lists them.
// Each folder describes itself at the top of its own index.js. INSTALL_AFTER lists [later, earlier] pairs: the later
// extension follows the earlier one in the picker or reads its state; tests/test_site.py checks them against MODULES.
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

export const MODULES = ["./cityView/index.js", "./advisors/index.js", "./layers/index.js", "./lang/index.js", "./game/index.js", "./fiestas/index.js",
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
