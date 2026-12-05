// "Gasoductos y oleoductos" / "Gas and oil pipelines", on a map whose data has tuberias.json (Spain).
//
//   a switch in the "Mapa" menu, off by default, kept in the hash like the others (#layers=…,tuberias); while it is on,
//     a note under it gives the key to the symbols and, folded, how the layer is made and the documents it cites
//   static layer "pipes" (z 54, under the roads at 55): the OpenStreetMap gas and oil pipelines on hex links, on the
//     side of the link opposite the rail, at every zoom (thin in the country view) and at full strength under a lens
//   static layer "gnl" (z 68.5, over the ports, airports, forts, wonders and plates of ext/layers, 65-68): the LNG
//     terminals and the international connections at their true positions, at every zoom; a glyph a city banner
//     covers is drawn again over the banner (overlay "gnl_over") and takes the hover there (over_banners)
//   a tap (touch or pen) on a pipe or a glyph shows its tooltip, which a mouse gets on hover; on a touch screen the
//     reach of a pipe is a finger's (SLOP_PX)
// tuberias.json loads the first time the switch turns on (again on the next switch-on if it failed); the rules that
// need no canvas are in model.js.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { t } from "../../i18n.js";
import { buildPieces } from "../../render/art/improvements.js";
import { drawPipes, drawLngTerminal, drawInterconnection, drawPipeSwatch, pipeWidth, siteSize } from "../../render/art/pipes.js";
import { tapShows } from "../../ui/tooltip.js";
import * as M from "./model.js";

const FILE = "tuberias";
const SITES_Z = 68.5;
const OVER_BANNERS_Z = 110; // over the city banners (z 100+), as the air stations (ext/aire)

/** The drawable network of tuberias.json: link pieces per kind, the hit index and the sites. */
export function prepare(w, doc) {
  const off = M.offsets(doc, w.grid.R);
  return {
    gas: buildPieces(w, M.pieces(doc, M.GAS), [M.LAND, M.SEA], off.gas),
    oil: buildPieces(w, M.pieces(doc, M.OIL), [M.LAND, M.SEA], off.oil),
    off, index: M.byCell(doc), sites: M.sites(doc),
  };
}

const coarse = () => !!globalThis.matchMedia?.("(pointer: coarse)").matches;

/** The key to the symbols, as rows of the note (HTML): images drawn with the layer's own art. */
let keyHtml = null;
function key() {
  if (keyHtml != null) return keyHtml;
  const img = (w, h, paint) => {
    const c = document.createElement("canvas"), k = globalThis.devicePixelRatio || 1;
    c.width = Math.round(w * k);
    c.height = Math.round(h * k);
    const g = c.getContext("2d");
    g.scale(k, k);
    paint(g);
    return `<img src="${c.toDataURL()}" width="${w}" height="${h}" alt="">`;
  };
  const row = (pic, label) => `${pic}<span>${t(label)}</span>`;
  keyHtml = [
    row(img(28, 12, (g) => drawPipeSwatch(g, "gas", false, 28, 12)), "tuberias.key.gas"),
    row(img(28, 12, (g) => drawPipeSwatch(g, "oil", false, 28, 12)), "tuberias.key.oil"),
    row(img(28, 12, (g) => drawPipeSwatch(g, "gas", true, 28, 12)), "tuberias.key.sea"),
    row(img(20, 20, (g) => drawLngTerminal(g, 10, 10, 17)), "tuberias.key.terminal"),
    row(img(20, 20, (g) => drawInterconnection(g, 10, 10, 17)), "tuberias.key.ip"),
  ].join("");
  return keyHtml;
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let on = false, doc = null, net = null, version = 0;

  // A failed load is forgotten (retryable): the next switch-on tries again.
  const load = retryable(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.links) {
      console.warn(`pipelines: ${FILE}.json failed to load`);
      return false;
    }
    doc = d;
    net = prepare(app.w, d);
    version++;
    app.requestDraw();
    app.ui.refreshMapToggles?.(); // the note's method section
    return true;
  }));

  app.ui.addMapToggle({
    id: "tuberias", label: t("tuberias.toggle"), icon: "r-gas", title: t("tuberias.toggle.title"), default: false,
    get: () => on,
    set(v) {
      on = !!v;
      if (on) load();
      app.requestDraw();
    },
    note: () => `<div class="ml-key">${key()}</div><p>${t("tuberias.key.hover")}</p>`
      + (doc ? `<details><summary>${t("tuberias.key.how")}</summary>${M.howHtml(doc)}</details>` : `<p>${t("tuberias.key.loading")}</p>`),
  });

  const visible = () => on && !!net;
  const sig = () => `v${version}|on`;
  const tip = (it) => (it.site ? M.siteTip(doc, it) : M.pipeTip(doc, net.index, it, it.cell));
  const slop = () => M.SLOP_PX[coarse() ? "coarse" : "fine"];

  app.registerStaticLayer({
    id: "pipes", z: 54, visible, sig,
    draw(ctx, vp, w, o) {
      drawPipes(ctx, net, vp, o);
    },
    hit(x, y, Rpx) {
      const it = M.hitPipe(net.index, app.w.grid, net.off, x, y, Rpx, pipeWidth, slop());
      return it ? { ...it, cell: app.w.grid.cellAt(x, y) } : null;
    },
    tooltip: tip,
    click: tapShows(tip),
  });

  const glyph = (ctx, it, size) => (it.site === "terminal" ? drawLngTerminal : drawInterconnection)(ctx, it.x, it.y, size);
  app.registerStaticLayer({
    id: "gnl", z: SITES_Z, visible, sig, over_banners: true,
    draw(ctx, vp, w, o) {
      const size = siteSize(o.Rpx) / vp.s, pad = size;
      for (const it of net.sites) {
        if (it.x < vp.x0 - pad || it.x > vp.x1 + pad || it.y < vp.y0 - pad || it.y > vp.y1 + pad) continue;
        glyph(ctx, it, size);
      }
    },
    hit: (x, y, Rpx) => M.hitSite(net.sites, x, y, Rpx, app.w.grid.R, siteSize, slop() - 1),
    tooltip: tip,
    click: tapShows(tip),
  });
  // The city banners are drawn every frame over the cached map: a glyph under one is drawn again over it, so the site
  // the hover gives there (over_banners) is the one on screen. Thirteen glyphs at most.
  app.registerOverlay?.({
    id: "gnl_over", z: OVER_BANNERS_Z, space: "world",
    draw(ctx, cam) {
      if (!visible()) return;
      const size = siteSize(app.w.grid.R * cam.scale) / cam.scale;
      for (const it of net.sites) if (app.hitCity(...cam.toScreen(it.x, it.y))) glyph(ctx, it, size);
    },
  });
}
