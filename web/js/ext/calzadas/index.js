// Roman roads, on a map whose data has calzadas.json (Spain; DECISIONS A361, E671, E672).
//
//   a switch «Calzadas romanas» in the "Mapa" menu, off by default, kept in the hash like the others
//     (#layers=…,calzadas); it works under any lens and adds none. While it is on, a note under it says what the layer
//     is and, folded, how it is made, its exact figures and the credit the licence asks for
//   static layer "calzadas" (z 52, under the drove roads at 53, the pipes at 54 and the roads at 55): the roads of
//     Hispania of the Itiner-e atlas on hex links, a basalt-grey core with a thin pale edge, wide for a main road and
//     narrow for a secondary one, the core dashed on a hypothetical segment; in the country view (Rpx < ROAD_MIN_RPX)
//     thin lines, the secondary ones faded so the main network reads first. A link's tooltip (or a tap on a touch
//     screen) names the road
// calzadas.json loads the first time the switch turns on (again on the next switch-on if it failed, and the note says
// so); the layer draws
// into the cached static map with buildPieces, so A18 / A26 stay intact. model.js holds the rules.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { t } from "../../i18n.js";
import { esc } from "../../format.js";
import { buildPieces, visibleTiles, strokeAll, ROAD_MIN_RPX } from "../../render/art/improvements.js";
import { tapShows } from "../../ui/tooltip.js";
import { hitLink } from "../layers/links.js";
import * as M from "./model.js";

const FILE = "calzadas";
const Z = 52;
// Basalt grey with a thin pale edge: neither the drove roads' terracotta nor the modern roads' paving.
const STYLE = { core: "rgba(58,60,64,.92)", edge: "rgba(236,230,214,.9)", faded: "rgba(58,60,64,.38)" };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/** A band's width in css px: wide for a main road, narrow for a secondary one; thin in the country view. */
export const bandWidth = (cls, Rpx) => {
  const w = Rpx < ROAD_MIN_RPX ? 1.8 : clamp(Rpx * 0.13, 2.5, 7);
  return M.isMain(cls) ? w : w * (Rpx < ROAD_MIN_RPX ? 0.5 : 0.45);
};

function drawBands(ctx, tiles, vp, o) {
  const s = vp.s, Rpx = o.Rpx, thin = Rpx < ROAD_MIN_RPX;
  const shown = visibleTiles(tiles, vp, 2 * (Rpx / s));
  if (!shown.length) return;
  ctx.lineJoin = "round";
  for (const cls of [M.SECONDARY, M.SECONDARY_HYP, M.MAIN, M.MAIN_HYP]) {
    const w = bandWidth(cls, Rpx);
    if (!thin) { // the pale edge, solid: a dashed segment keeps its outline
      ctx.setLineDash([]);
      ctx.lineCap = "round";
      ctx.strokeStyle = STYLE.edge;
      ctx.lineWidth = (w + 2) / s;
      strokeAll(ctx, shown, cls);
    }
    ctx.setLineDash(M.isDashed(cls) ? [(w * 1.6) / s, (w * 1.1) / s] : []);
    ctx.lineCap = M.isDashed(cls) ? "butt" : "round";
    ctx.strokeStyle = thin && !M.isMain(cls) ? STYLE.faded : STYLE.core;
    ctx.lineWidth = w / s;
    strokeAll(ctx, shown, cls);
  }
  ctx.setLineDash([]);
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let on = false, doc = null, net = null, version = 0, failed = false;

  // A failed load is forgotten (retryable): the next switch-on tries again.
  const load = retryable(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.links) {
      console.warn(`roman roads: ${FILE}.json failed to load`);
      failed = true;
      app.ui.refreshMapToggles?.(); // the note says so
      return false;
    }
    doc = d;
    failed = false;
    net = { tiles: buildPieces(app.w, M.pieces(d), M.CLASSES), index: M.byCell(d) };
    version++;
    app.requestDraw();
    app.ui.refreshMapToggles?.(); // the note and its method section
    return true;
  }));

  app.ui.addMapToggle({
    id: FILE, label: t("calzadas.toggle"), icon: M.EMOJI, title: t("calzadas.toggle.title"), default: false,
    get: () => on,
    set(v) {
      on = !!v;
      if (on && !doc) {
        failed = false;
        load();
      }
      app.requestDraw();
    },
    note: () => (doc ? `<p>${esc(doc.rules?.note || "")}</p><p>${t("calzadas.key.hover")}</p>${M.howHtml(doc)}`
      : `<p>${t(failed ? "calzadas.failed" : "calzadas.loading")}</p>`),
  });

  const tip = (it) => M.linkTip(doc, it);
  app.registerStaticLayer({
    id: FILE, z: Z, visible: () => on && !!net, sig: () => `v${version}`,
    draw(ctx, vp, w, o) {
      drawBands(ctx, net.tiles, vp, o);
    },
    hit: (x, y, Rpx) => hitLink(net.index, app.w.grid, x, y, Rpx, (it, r) => bandWidth(it.cls, r) + 2),
    tooltip: tip,
    click: tapShows(tip),
  });
}
