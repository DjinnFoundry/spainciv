// «¿Tren o coche?» / «Train or car?», on a map whose data has tren_coche.json and rutas.json (Spain; DECISIONS A150,
// A151, E413-E416).
//
//   lens "tren_coche" in the lens picker (Daily life), after "coche": for each land hex, which gets to Madrid first, the
//     fastest train of the day (the lens «Horas a Madrid en tren») or the car without traffic (the lens «En coche»),
//     in seven categories (the seventh: the best station is already Madrid's, nothing to compare); the tooltip gives
//     both times, the station and, for a hex without a road of its own, where the car leaves from
//   a click (on a phone, a second tap) on a land hex, a city's too (keeps_city_clicks: City View stands aside), opens
//     the panel «De A a B» from that hex to Madrid, through the link the route lens reads:
//     #lens=coche&desde=h<cell>&hasta=28079
//   URL hash: #lens=tren_coche
// tren_coche.json loads the first time the lens opens; its values never change after that, so the lens repaints once
// with refreshLens() and A18 / A26 stay intact. The train row and the game of the route panel are in ext/rutas.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { t } from "../../i18n.js";
import { splitPlace } from "../rutas/model.js";
import * as M from "./model.js";

const LENS_ID = "tren_coche";
const AFTER = "coche";

export function install(app) {
  const data = country().data;
  if (!data?.includes(M.FILE) || !data.includes("rutas")) return;
  const after = app.lensById.get(AFTER);
  const lens = {
    // A categorical lens as world.js applyLens paints it: the categories' colours as the ramp over [0, last index]; no
    // domain until the file is in, so every land hex is "no data" meanwhile.
    id: LENS_ID, group: after?.group ?? "life", name: t("trenCoche.lens"), emoji: "🚆", format: "category",
    scale: "linear", domain: null, higher_is: "neutral", unit: "", ramp: ["#8a8a8a", "#8a8a8a"],
    categories: [{ id: 0, name: t("trenCoche.loading"), color: "#8a8a8a" }], values: new Array(app.w.grid.size).fill(null),
    source: "horarios_tren", also_sources: ["osm_carreteras"], description: t("trenCoche.loading"), null_label: t("trenCoche.loading"),
    click_hint: t("trenCoche.clickHint"), click_city: true, keeps_city_clicks: true,
    touch_details: true,
  };
  app.addLens(lens, { after: after?.id });

  // A «término de» as the route panel writes it.
  const term = (place) => {
    const { name, province } = splitPlace(place);
    return t(province ? "rutas.term" : "rutas.term.alone", { name, province });
  };
  let td = null;
  // A failed load is forgotten (retryable): the next time the lens opens it is tried again.
  const load = retryable(() => M.load(app).then((got) => {
    td = got;
    const l = got?.doc.lens;
    Object.assign(lens, l ? { categories: l.categories, ramp: l.categories.map((c) => c.color),
                              domain: [0, l.categories.length - 1], values: l.values, description: l.description, note: l.note,
                              null_label: l.null_label, tip: (i) => M.tipLines(got, i, term) }
      : { description: t("trenCoche.loadError"), null_label: t("trenCoche.loadError") });
    if (app.state.lens === lens) app.refreshLens();
    return !!l;
  }));
  app.on("lens", (l) => { if (l === lens) load(); });
  if (app.hash.value("lens") === LENS_ID) app.setLens(lens);

  // A click on a land hex with a value hands it to the route panel, from there to Madrid. On a touch screen the first
  // tap shows the tooltip (touch_details) and the second hands it over.
  let tapped = null;
  app.on("mapclick", (ev) => {
    if (app.state.lens !== lens || !td) return false;
    const cell = ev.city ? ev.city.cell : ev.cell;
    if (cell == null || cell < 0 || td.doc.lens.values[cell] == null) return false;
    if (ev.pointerType && ev.pointerType !== "mouse" && tapped !== cell) {
      tapped = cell;
      return false;
    }
    tapped = null;
    location.hash = `#lens=${AFTER}&desde=h${cell}&hasta=${M.MADRID_CODE}`;
    return true;
  });
}
