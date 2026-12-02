// «¿A cuánto la playa?» / «How far to the beach?», on a map whose data has playa.json (Spain; DECISIONS A109,
// E317-E320).
//
//   lens "playa_km" in the lens picker (Territorio / Land), after "cenar_con_luz" (or "atardecer"): each land hex
//     coloured by the km in a straight line from its centre to the nearest seashore; the tooltip names that shore's
//     municipality and the driving time to the first coastal departure point reached (rutas.json's model, no traffic)
//   URL hash: #lens=playa_km
// playa.json (pipeline/build/spain_playa.py, docs/DATA_CONTRACTS.md) loads the first time the lens opens; the values
// never change after that, so the lens repaints once with refreshLens() and A18 / A26 stay intact.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { int } from "../../format.js";
import { formatDuration } from "../../ui/lenses.js";
import { roundMinutes } from "../rutas/model.js";

const FILE = "playa";
const LENS_ID = "playa_km";
const AFTER = ["cenar_con_luz", "atardecer"];
const RAMP = ["#0b4f6c", "#1f8a9e", "#7cc6b6", "#e9d8a6", "#d9a05b", "#9c5a2b"]; // sea teal through sand to dry ochre

/** The hex's tooltip line: «En la costa: …» on a hex that holds a coast edge, else the nearest shore's
 *  municipality, and the driving time and road km to the coastal departure point reached first (left out without a
 *  road). "" off the land. */
export function tipOf(doc, shore, i) {
  if (doc.km[i] == null) return "";
  const place = (k) => doc.places[k];
  if (shore.has(i)) return t("playa.tip.coast", { place: place(doc.coast[i]) });
  const parts = [t("playa.tip.near", { place: place(doc.coast[i]) })];
  if (doc.drive_min[i] != null) {
    parts.push(t("playa.tip.drive", { time: formatDuration(roundMinutes(doc.drive_min[i] * 60)), km: int(doc.drive_km[i]),
                                      place: place(doc.drive_to[i]) }));
  }
  return parts.join(" · ");
}

/** What playa.json gives the lens: values (km), domain (0 to the farthest hex), description, note and tip. */
export function layer(doc) {
  const shore = new Set(doc.shore);
  const top = doc.km.reduce((m, v) => (v != null && v > m ? v : m), 1);
  return { values: doc.km, domain: [0, top], description: doc.description, note: doc.note,
           null_label: undefined, tip: (i) => tipOf(doc, shore, i) };
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const after = AFTER.map((id) => app.lensById.get(id)).find(Boolean);
  const lens = {
    id: LENS_ID, group: after?.group ?? "land", name: t("playa.lens"), emoji: "🏖️", format: "int", scale: "linear",
    domain: [0, 1], higher_is: "neutral", unit: "km", source: "siane", also_sources: ["natural_earth_es", "osm_carreteras"],
    heading: t("playa.heading"), description: t("playa.loading"), null_label: t("playa.loading"), ramp: RAMP,
    values: new Array(app.w.grid.size).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let loading = null;
  const load = () => (loading ??= app.loadData(FILE).catch(() => null).then((doc) => {
    Object.assign(lens, doc?.km ? layer(doc) : { description: t("playa.loadError"), null_label: t("playa.loadError") });
    if (app.state.lens === lens) app.refreshLens();
  }));
  app.on("lens", (l) => { if (l === lens) load(); });
  if (app.hash.value("lens") === LENS_ID) app.setLens(lens);
}
