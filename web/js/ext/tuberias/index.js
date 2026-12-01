// "Gasoductos y oleoductos" / "Gas and oil pipelines", on a map whose data has tuberias.json (Spain).
//
//   a switch in the "Mapa" menu, off by default, kept in the hash like the others (#layers=…,tuberias)
//   static layer "pipes" (z 54, under the roads at 55): the OpenStreetMap gas and oil pipelines on hex links, on the
//     side of the link opposite the rail, from the region view in (ROAD_MIN_RPX); fainter while a lens is open
//   static layer "gnl" (z 64, under ports and airports at 65): the LNG terminals and the international connections
//     at their true positions
//   a tap (touch or pen) on a pipe or a glyph shows its tooltip, which a mouse gets on hover
// tuberias.json loads the first time the switch turns on; the rules that need no canvas are in model.js.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { buildPieces, ROAD_MIN_RPX } from "../../render/art/improvements.js";
import { drawPipes, drawLngTerminal, drawInterconnection, pipeWidth, siteSize } from "../../render/art/pipes.js";
import { tapShows } from "../../ui/tooltip.js";
import * as M from "./model.js";

const FILE = "tuberias";
const lensAlpha = (o) => (o.lens ? 0.55 : 1); // as roads and rail (ext/layers/layers.js)

/** The drawable network of tuberias.json: link pieces per kind, the hit index and the sites. */
export function prepare(w, doc) {
  const off = M.offsets(doc, w.grid.R);
  return {
    gas: buildPieces(w, M.pieces(doc, M.GAS), [M.LAND, M.SEA], off.gas),
    oil: buildPieces(w, M.pieces(doc, M.OIL), [M.LAND, M.SEA], off.oil),
    off, index: M.byCell(doc), sites: M.sites(doc),
  };
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let on = false, doc = null, net = null, version = 0, loading = null;

  const load = () => (loading ??= app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.links) {
      console.warn(`pipelines: ${FILE}.json failed to load`);
      return;
    }
    doc = d;
    net = prepare(app.w, d);
    version++;
    app.requestDraw();
  }));

  app.ui.addMapToggle({
    id: "tuberias", label: t("tuberias.toggle"), icon: "r-gas", title: t("tuberias.toggle.title"), default: false,
    get: () => on,
    set(v) {
      on = !!v;
      if (on) load();
      app.requestDraw();
    },
  });

  const visible = () => on && !!net;
  const sig = () => `v${version}|on`;
  const tip = (it) => (it.site ? M.siteTip(doc, it) : M.pipeTip(doc, net.index, it, it.cell));

  app.registerStaticLayer({
    id: "pipes", z: 54, minRpx: ROAD_MIN_RPX, visible, sig,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawPipes(ctx, net, vp, o);
    },
    hit(x, y, Rpx) {
      const it = M.hitPipe(net.index, app.w.grid, net.off, x, y, Rpx, pipeWidth);
      return it ? { ...it, cell: app.w.grid.cellAt(x, y) } : null;
    },
    tooltip: tip,
    click: tapShows(tip),
  });

  app.registerStaticLayer({
    id: "gnl", z: 64, minRpx: ROAD_MIN_RPX, visible, sig,
    draw(ctx, vp, w, o) {
      const size = siteSize(o.Rpx) / vp.s, pad = size;
      for (const it of net.sites) {
        if (it.x < vp.x0 - pad || it.x > vp.x1 + pad || it.y < vp.y0 - pad || it.y > vp.y1 + pad) continue;
        if (it.site === "terminal") drawLngTerminal(ctx, it.x, it.y, size);
        else drawInterconnection(ctx, it.x, it.y, size);
      }
    },
    hit: (x, y, Rpx) => M.hitSite(net.sites, x, y, Rpx, app.w.grid.R, siteSize),
    tooltip: tip,
    click: tapShows(tip),
  });
}
