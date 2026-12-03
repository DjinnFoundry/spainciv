// Drove roads, on a map whose data has canadas.json (Spain; DECISIONS A174, E461, E462).
//
//   lens "vias_pecuarias" in the lens picker (Territorio / Land), after "livestock_main": the km of vía pecuaria in
//     each hex; the hexes of the communities MITECO's layer does not cover have no value and say so, never 0. Turning
//     the lens on shows the itineraries too, whatever the switch says.
//   a switch «Cañadas reales» in the "Mapa" menu, off by default and kept in the hash (#layers=…,canadas); while it is
//     on, a note under it says how the layer is made and, folded, the decree's and the layer's km of each itinerary
//   static layer "canadas" (z 53, under the pipes at 54 and the roads at 55): the fifteen itineraries of the Red
//     Nacional on hex links, an terracotta band with a cream dashed edge, wide for the cañadas reales 1-11 and narrow for the
//     groups 12-15, at every zoom; a link's tooltip (or a tap on a touch screen) names it
// canadas.json loads the first time the lens or the switch opens; the lens repaints once with refreshLens() and the
// layer draws into the cached static map with buildPieces, so A18 / A26 stay intact. model.js holds the rules.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { buildPieces, visibleTiles, strokeAll, ROAD_MIN_RPX } from "../../render/art/improvements.js";
import { tapShows } from "../../ui/tooltip.js";
import { hitLink } from "../layers/links.js";
import * as M from "./model.js";

const FILE = "canadas";
const LENS_ID = "vias_pecuarias";
const TOGGLE = "canadas";
const AFTER = "livestock_main";
const EMOJI = "🐑";
// Pale straw to dark earth: no colour of the livestock lenses or of the roads.
const RAMP = ["#f4ecd4", "#e3cd94", "#c9a05a", "#9a6a30", "#5b3a18"];
// Terracotta with a cream dashed edge: it stands out on the ochre and brown of the livestock lenses it is meant for.
const STYLE = { core: "rgba(170,58,34,.95)", edge: "rgba(248,238,214,.95)" };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/** A band's width in css px: wide for a cañada real, narrow for a group; thin in the country view. */
export const bandWidth = (cls, Rpx) => {
  const w = Rpx < ROAD_MIN_RPX ? 2.4 : clamp(Rpx * 0.16, 3, 9);
  return cls === M.GREAT ? w : w * 0.55;
};

function drawBands(ctx, tiles, vp, o) {
  const s = vp.s, Rpx = o.Rpx;
  const shown = visibleTiles(tiles, vp, 2 * (Rpx / s));
  if (!shown.length) return;
  ctx.lineJoin = "round";
  for (const cls of [M.GROUP, M.GREAT]) {
    const w = bandWidth(cls, Rpx);
    ctx.lineCap = "butt";
    ctx.setLineDash([w * 0.9 / s, w * 0.6 / s]); // the dashed edge: a pale band a little wider than the core
    ctx.strokeStyle = STYLE.edge;
    ctx.lineWidth = (w + 3) / s;
    strokeAll(ctx, shown, cls);
    ctx.setLineDash([]);
    ctx.lineCap = "round";
    ctx.strokeStyle = STYLE.core;
    ctx.lineWidth = w / s;
    strokeAll(ctx, shown, cls);
  }
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const after = app.lensById.get(AFTER);
  const lens = {
    id: LENS_ID, group: after?.group ?? "land", name: t("canadas.lens"), emoji: EMOJI, format: "float", decimals: 1,
    scale: "linear", domain: null, higher_is: "neutral", unit: "km", source: "miteco_vias_pecuarias",
    touch_details: true, heading: t("canadas.heading"), description: t("canadas.loading"),
    null_label: t("canadas.loading"), ramp: RAMP, values: new Array(app.w.grid.size).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let on = false, doc = null, net = null, version = 0, loading = null;
  const load = () => (loading ??= app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.lens?.values) {
      console.warn(`drove roads: ${FILE}.json failed to load`);
      Object.assign(lens, { description: t("canadas.loadError"), null_label: t("canadas.loadError") });
      loading = null; // the next opening tries again
      return;
    }
    doc = d;
    net = { tiles: buildPieces(app.w, M.pieces(d), [M.GREAT, M.GROUP]), index: M.byCell(d), its: M.itineraries(d) };
    Object.assign(lens, M.layer(d));
    version++;
    if (app.state.lens === lens) app.refreshLens();
    else app.requestDraw();
    app.ui.refreshMapToggles?.();
  }));

  app.ui.addMapToggle({
    id: TOGGLE, label: t("canadas.toggle"), icon: EMOJI, title: t("canadas.toggle.title"), default: false,
    get: () => on,
    set(v) {
      on = !!v;
      if (on) load();
      app.requestDraw();
    },
    note: () => `<p>${t("canadas.key.hover")}</p>`
      + (doc ? `<details><summary>${t("canadas.key.how")}</summary>${M.howHtml(doc)}</details>` : `<p>${t("canadas.loading")}</p>`),
  });

  app.on("lens", (l) => { if (l === lens) load(); });
  const lensOn = () => app.state.lens === lens;

  const tip = (it) => M.linkTip(doc, it);
  app.registerStaticLayer({
    id: "canadas", z: 53, visible: () => (on || lensOn()) && !!net, sig: () => `v${version}`,
    draw(ctx, vp, w, o) {
      drawBands(ctx, net.tiles, vp, o);
    },
    hit: (x, y, Rpx) => hitLink(net.index, app.w.grid, x, y, Rpx,
                                (it, r) => bandWidth(net.its.get(it.it)?.great ? M.GREAT : M.GROUP, r) + 2),
    tooltip: tip,
    click: tapShows(tip),
  });

  if (app.hash.value("lens") === LENS_ID) app.setLens(lens);
}
