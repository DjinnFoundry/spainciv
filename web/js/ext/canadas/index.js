// Drove roads, on a map whose data has canadas.json (Spain; DECISIONS A174, E461, E462).
//
//   lens "vias_pecuarias" in the lens picker (Territorio / Land), after "livestock_main": the km of vía pecuaria in
//     each hex; the hexes of the provinces MITECO's layer does not cover have no value and say so, never 0.
//   a switch «Cañadas reales» in the "Mapa" menu, on by default while the lens is and off otherwise (its `default`
//     follows the lens), kept in the hash (#layers=…) only when it differs from that default. So choosing the lens,
//     in the picker or by the address (a load, a link, back or forward), turns it on and leaving it turns it off,
//     unless the visitor or the address set it meanwhile; the switch alone decides whether the bands show, and the
//     menu, the map and the hash agree without adding history entries. While it is on, a note under it says how the
//     layer is made and, folded, the decree's and the layer's km of each itinerary
//   static layer "canadas" (z 53, under the pipes at 54 and the roads at 55): the fifteen itineraries of the Red
//     Nacional on hex links, a terracotta band with a cream dashed edge, wide for the cañadas reales 1-11 and narrow
//     for the groups 12-15, at every zoom; a link's tooltip (or a tap on a touch screen) names it. At country zoom with
//     the lens on the lens comes first (M.lensFirst): the bands are thin lines and a pointer gets the hex's figure
// canadas.json loads the first time the lens or the switch opens; the lens repaints once with refreshLens() and the
// layer draws into the cached static map with buildPieces, so A18 / A26 stay intact. model.js holds the rules.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { t } from "../../i18n.js";
import { buildPieces, visibleTiles, strokeAll, ROAD_MIN_RPX } from "../../render/art/improvements.js";
import { tapShows } from "../../ui/tooltip.js";
import { hitLink } from "../layers/links.js";
import * as M from "./model.js";

const FILE = "canadas";
const TOGGLE = "canadas";
const AFTER = "livestock_main";
// Terracotta with a cream dashed edge: it stands out on the ochre and brown of the livestock lenses it is meant for.
const STYLE = { core: "rgba(170,58,34,.95)", edge: "rgba(248,238,214,.95)" };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/** A band's width in css px: wide for a cañada real, narrow for a group; narrower in the country view, and a thin
 *  line there when the lens comes first (`thin`, M.lensFirst). */
export const bandWidth = (cls, Rpx, thin = false) => {
  const w = thin ? 1.2 : Rpx < ROAD_MIN_RPX ? 2.4 : clamp(Rpx * 0.16, 3, 9);
  return cls === M.GREAT ? w : w * 0.55;
};

function drawBands(ctx, tiles, vp, o, thin) {
  const s = vp.s, Rpx = o.Rpx;
  const shown = visibleTiles(tiles, vp, 2 * (Rpx / s));
  if (!shown.length) return;
  ctx.lineJoin = "round";
  for (const cls of [M.GROUP, M.GREAT]) {
    const w = bandWidth(cls, Rpx, thin);
    if (!thin) { // the dashed edge: a pale band a little wider than the core; a thin line has none
      ctx.lineCap = "butt";
      ctx.setLineDash([w * 0.9 / s, w * 0.6 / s]);
      ctx.strokeStyle = STYLE.edge;
      ctx.lineWidth = (w + 3) / s;
      strokeAll(ctx, shown, cls);
    }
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
  const lens = M.lensBase(app.w.grid.size, after?.group);
  app.addLens(lens, { after: after?.id });

  let on = false, byLens = false, doc = null, net = null, version = 0;
  const lensOn = () => app.state.lens === lens;
  // A failed load is forgotten (retryable): the next opening tries again.
  const load = retryable(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.lens?.values) {
      console.warn(`drove roads: ${FILE}.json failed to load`);
      Object.assign(lens, { description: t("canadas.loadError"), null_label: t("canadas.loadError") });
      return false;
    }
    doc = d;
    net = { tiles: buildPieces(app.w, M.pieces(d), [M.GREAT, M.GROUP]), index: M.byCell(d), its: M.itineraries(d) };
    Object.assign(lens, M.layer(d));
    version++;
    if (app.state.lens === lens) app.refreshLens();
    else app.requestDraw();
    app.ui.refreshMapToggles?.();
    return true;
  }));

  app.ui.addMapToggle({
    id: TOGGLE, label: t("canadas.toggle"), icon: M.EMOJI, title: t("canadas.toggle.title"), default: lensOn,
    get: () => on,
    set(v) {
      on = !!v;
      byLens = false; // the visitor's choice, or the address's
      if (on) load();
      app.requestDraw();
    },
    note: () => `<p>${t(M.hoverKey(lensOn()))}</p>`
      + (doc ? `<details><summary>${t("canadas.key.how")}</summary>${M.howHtml(doc)}</details>` : `<p>${t("canadas.loading")}</p>`),
  });

  // The switch follows its default as the lens comes and goes (see the header); by the address, the hash's layers=
  // is applied right after the lens and overrides it. On a load, a hash that lists the layers keeps what it says.
  let restoring = false;
  app.on("lens", (l) => {
    if (l === lens) {
      load();
      if (!on && !restoring) on = byLens = true;
    } else if (on && byLens) {
      on = byLens = false;
    }
    app.requestDraw();
    app.ui.refreshMapToggles?.(); // the switch, and the hint under it, which depends on the lens
  });

  const tip = (it) => M.linkTip(doc, it);
  app.registerStaticLayer({
    id: "canadas", z: 53, visible: () => on && !!net, sig: () => `v${version}${lensOn() ? "l" : ""}`,
    draw(ctx, vp, w, o) {
      drawBands(ctx, net.tiles, vp, o, M.lensFirst(lensOn(), o.Rpx, ROAD_MIN_RPX));
    },
    hit: (x, y, Rpx) => (M.lensFirst(lensOn(), Rpx, ROAD_MIN_RPX) ? null
      : hitLink(net.index, app.w.grid, x, y, Rpx, (it, r) => bandWidth(net.its.get(it.it)?.great ? M.GREAT : M.GROUP, r) + 2)),
    tooltip: tip,
    click: tapShows(tip),
  });

  if (app.hash.value("lens") === M.LENS_ID) {
    restoring = app.hash.value("layers") != null;
    app.setLens(lens);
    restoring = false;
  }
}
