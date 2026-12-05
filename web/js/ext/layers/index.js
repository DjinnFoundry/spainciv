// Map-art extension: tile improvements (Interstates and major highways, railroads, ports, airports),
// military forts and restricted ground, wonders and protected land, and freight trade routes, each as a static layer
// drawn into the cached map (nothing animates; an idle map draws no frames), with a switch in the "Map" menu.
//
// Data: infrastructure.json, military.json, wonders.json and trade.json (loaded eagerly by main.js right after the
// first frame; app.loadData returns the same promise). A map without one of these files (one whose page lists its data
// files without it; usaciv's page lists none and has all four) gets no switch for its layers. A failed request
// (offline, a server error) keeps the switches: the layers stay empty, a note under a switch that is on says so, and
// the file is asked again the next time one of its switches turns on, as calzadas/, tuberias/ and canadas/ do
// (DECISIONS A477). Defaults: roads, rail, ports & airports, military and wonders on (roads, rail and hubs only from
// the region view in: see each layer's minRpx), trade routes off.
import { country } from "../../app/country.js";
import { esc } from "../../format.js";
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";
import { t } from "../../i18n.js";

const FILES = ["infrastructure", "military", "wonders", "trade"];
// label and title are i18n keys (layers.<id> and layers.<id>.title).
const TOGGLES = [
  { id: "roads", label: "layers.roads", icon: "t-road", def: true, title: "layers.roads.title", layers: ["roads"], file: "infrastructure" },
  { id: "rail", label: "layers.rail", icon: "t-rail", def: true, title: "layers.rail.title", layers: ["rail"], file: "infrastructure" },
  { id: "hubs", label: "layers.hubs", icon: "d-harbor", def: true, title: "layers.hubs.title", layers: ["hubs"], file: "infrastructure" },
  { id: "military", label: "layers.military", icon: "m-army", def: true, title: "layers.military.title", layers: ["forts", "restricted", "plates"], file: "military" },
  { id: "wonders", label: "layers.wonders", icon: "w-landmark", def: true, title: "layers.wonders.title", layers: ["wonders", "protected", "plates"], file: "wonders" },
  { id: "trade", label: "layers.trade", icon: "t-trade", def: false, title: "layers.trade.title", layers: ["trade"], file: "trade" },
];

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  const has = (name) => country().data?.includes(name) ?? true;
  const failed = new Set(); // files whose last request failed
  const apply = (name, data) => {
    if (data == null) {
      console.warn(`map layers: ${name} failed to load`);
      failed.add(name);
    } else {
      failed.delete(name);
      model.setData(name, data);
    }
    app.requestDraw();
    app.ui.refreshMapToggles?.(); // the note
  };
  const load = (name) => app.loadData(name).then((d) => apply(name, d), () => apply(name, null));

  for (const tg of TOGGLES) {
    if (!has(tg.file)) continue;
    app.ui.addMapToggle({
      id: tg.id, label: t(tg.label), icon: tg.icon, title: t(tg.title), default: tg.def,
      get: () => on[tg.id],
      set: (v) => {
        on[tg.id] = !!v;
        if (on[tg.id] && failed.delete(tg.file)) load(tg.file); // app.loadData forgot the failed request
        app.requestDraw();
      },
      note: () => (failed.has(tg.file) ? `<p>${esc(t("layers.failed"))}</p>` : ""),
    });
  }

  for (const name of FILES.filter(has)) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else load(name);
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
