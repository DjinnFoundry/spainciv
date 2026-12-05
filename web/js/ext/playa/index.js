// «¿A cuánto la playa?» / «How far to the beach?», on a map whose data has playa.json (Spain; DECISIONS A109,
// E317-E320).
//
//   lens "playa_km" in the lens picker (Territorio / Land), after "atardecer" («Sol y reloj»): each land hex
//     coloured by the km in a straight line from its centre to the nearest seashore, Spain's or a neighbour's; the
//     tooltip names that shore (a municipality, or the country) and the driving time from the hex's departure point to
//     the nearest one on Spain's coast (rutas.json's model, no traffic), and, on a map with aguas.json, the nearest sea
//     water the Ministry of Health classes excellent (E459). One tap on a phone shows the tooltip.
//   URL hash: #lens=playa_km
// playa.json (pipeline/build/spain_playa.py, docs/DATA_CONTRACTS.md) loads the first time the lens opens; the values
// never change after that, so the lens repaints once with refreshLens() and A18 / A26 stay intact.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { t } from "../../i18n.js";
import { int } from "../../format.js";
import { formatDuration } from "../../ui/lenses.js";
import { roundMinutes, splitPlace } from "../rutas/model.js";
import { nearestExcellentLine } from "../aguas/model.js";

const FILE = "playa";
const LENS_ID = "playa_km";
const AFTER = "atardecer";
const RAMP = ["#0b4f6c", "#1f8a9e", "#7cc6b6", "#e9d8a6", "#d9a05b", "#9c5a2b"]; // sea teal through sand to dry ochre
export const ON_COAST_KM = 5; // a hex whose centre is this close to the sea is «on the coast»

/** The hex's tooltip line: the nearest shore («En la costa: …» within ON_COAST_KM), then the driving time and road km
 *  from the hex's departure point to Spain's coast, left out without a road or when the departure point is on the
 *  coast (0 min). `terms` holds the hexes whose departure point is «término de …» (the route lens's wording). "" off
 *  the land. */
export function tipOf(doc, terms, i, aguas = null) {
  if (doc.km[i] == null) return "";
  const place = (k) => doc.places[k];
  const parts = [t(doc.km[i] <= ON_COAST_KM ? "playa.tip.coast" : "playa.tip.near", { place: place(doc.coast[i]) })];
  if (doc.drive_min[i] > 0) {
    const from = place(doc.drive_from[i]), { name, province } = splitPlace(from);
    parts.push(t("playa.tip.drive", {
      time: formatDuration(roundMinutes(doc.drive_min[i] * 60)), km: int(doc.drive_km[i]), place: place(doc.drive_to[i]),
      from: terms.has(i) ? t(province ? "rutas.term" : "rutas.term.alone", { name, province }) : from,
    }));
  }
  const water = aguas ? nearestExcellentLine(aguas, i) : "";
  if (water) parts.push(water);
  return parts.join(" · ");
}

/** What playa.json gives the lens: values (km), domain (0 to the farthest hex), description, note and tip; with
 *  aguas.json (`aguas`), the tip also names the nearest sea water classed excellent. */
export function layer(doc, aguas = null) {
  const terms = new Set(doc.drive_term);
  const top = doc.km.reduce((m, v) => (v != null && v > m ? v : m), 1);
  return { values: doc.km, domain: [0, top], description: doc.description, note: doc.note,
           null_label: undefined, tip: (i) => tipOf(doc, terms, i, aguas) };
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const after = app.lensById.get(AFTER);
  const lens = {
    id: LENS_ID, group: after?.group ?? "land", name: t("playa.lens"), emoji: "🌊", format: "int", scale: "linear",
    domain: null, higher_is: "neutral", unit: "km", source: "siane", also_sources: ["natural_earth_es", "osm_carreteras"],
    touch_details: true,
    heading: t("playa.heading"), description: t("playa.loading"), null_label: t("playa.loading"), ramp: RAMP,
    values: new Array(app.w.grid.size).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  // aguas.json, when the map has it, loads with playa.json: its nearest excellent sea water joins the tooltip. A file
  // that failed is asked again the next time the lens opens.
  const wantsWater = country().data.includes("aguas");
  const water = () => (wantsWater ? app.loadData("aguas").catch(() => null) : null);
  const load = retrying(() => Promise.all([app.loadData(FILE).catch(() => null), water()]).then(([doc, aguas]) => {
    Object.assign(lens, doc?.km ? layer(doc, aguas?.near_excellent_sea ? aguas : null)
      : { description: t("playa.loadError"), null_label: t("playa.loadError") });
    if (app.state.lens === lens) app.refreshLens();
    return doc?.km && (aguas || !wantsWater) ? doc : null;
  }));
  app.on("lens", (l) => { if (l === lens) load(); });
  if (app.hash.value("lens") === LENS_ID) app.setLens(lens);
}
