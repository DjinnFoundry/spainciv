// Point marks for the extensions that show things at their own published position (air stations, chimneys, bathing
// waters; DECISIONS A173): a static map layer, so the marks are painted into the cached map and redrawn only when
// their `sig` changes (A18 / A26), and an overlay that draws again, over the city banners, the marks a banner covers.
//
//   pointMarks(app, {
//     id,              the static layer's id; the overlay is `${id}_over`
//     z,               the static layer's z (69: above the site icons, as the train stations)
//     list(),          the marks to draw, in drawing order (the last on top); each has x, y in map km
//     visible(),       whether the layer is on (its data loaded and its lens shown)
//     sig(),           a string that changes whenever the marks' look does
//     shape(m),        "circle" | "square" | "triangle" | "diamond"
//     fill(m),         a css colour
//     picked(),        the mark ringed in gold, or null
//     tooltip(m),      its html, which a tap on a touch screen shows too
//     markPx,          css px across: a number, or (m, rpx) => px at hex radius rpx (0 or null: not drawn at that zoom)
//     maxPx,           the largest markPx (the clip's margin); markPx when it is a number
//     strokePx,        the dark outline's width, css px (1.4)
//     overBannersRpx,  from this hex radius (css px; the region view in) the marks win over the city banners
//     overBannersZ,    the overlay's z (110: over the banners, z 100+)
//   })
import { css, parseHex, rampColor } from "../color.js";
import { tapShows } from "../ui/tooltip.js";
import { lensScale } from "../world.js";

const RING = "#ecd08e";
const OUTLINE = "rgba(10,12,14,.85)";

/** A mark's colour from a lens's ramp: (lens) => (value) => css, the ramp and the scale built once per lens. */
export function rampFill() {
  const cache = new Map();
  return (lens, v) => {
    if (!cache.has(lens) || cache.get(lens).domain !== lens.domain) {
      cache.set(lens, { domain: lens.domain, stops: lens.ramp.map(parseHex), scale: lensScale(lens) });
    }
    const c = cache.get(lens);
    return css(rampColor(c.stops, c.scale(v)));
  };
}

/** The path of a mark of `kind` and radius r (map km) at x, y. */
export function markPath(ctx, kind, x, y, r) {
  ctx.beginPath();
  if (kind === "square") ctx.rect(x - r * 0.88, y - r * 0.88, r * 1.76, r * 1.76);
  else if (kind === "triangle") {
    ctx.moveTo(x, y - r * 1.1);
    ctx.lineTo(x + r * 1.05, y + r * 0.75);
    ctx.lineTo(x - r * 1.05, y + r * 0.75);
    ctx.closePath();
  } else if (kind === "diamond") {
    ctx.moveTo(x, y - r * 1.15);
    ctx.lineTo(x + r * 1.15, y);
    ctx.lineTo(x, y + r * 1.15);
    ctx.lineTo(x - r * 1.15, y);
    ctx.closePath();
  } else ctx.arc(x, y, r, 0, 2 * Math.PI);
}

/** The marks of `list` inside the map box [x0, x1] × [y0, y1], `pad` km wider on every side. */
export function inBox(list, x0, x1, y0, y1, pad = 0) {
  return list.filter((m) => m.x >= x0 - pad && m.x <= x1 + pad && m.y >= y0 - pad && m.y <= y1 + pad);
}

/** The mark under map point x, y at hex radius Rpx (css px): the nearest whose drawn disc, 2 px wider, holds it; a
 *  later mark wins a tie (it is drawn on top). `gridR` is the hex radius in km. */
export function hitMark(list, x, y, Rpx, gridR, sizePx) {
  const kmPerPx = gridR / Rpx;
  let best = null, bd = Infinity;
  for (const m of list) {
    const px = sizePx(m, Rpx);
    if (!px) continue;
    const d = Math.hypot(m.x - x, m.y - y);
    if (d <= (px / 2 + 2) * kmPerPx && d <= bd) [best, bd] = [m, d];
  }
  return best;
}

export function pointMarks(app, o) {
  const { w } = app;
  const sizePx = typeof o.markPx === "function" ? o.markPx : () => o.markPx;
  const maxPx = o.maxPx ?? o.markPx, strokePx = o.strokePx ?? 1.4;
  const overBanners = () => w.grid.R * (app.cam?.scale ?? 0) >= o.overBannersRpx;

  // The marks of `list` at s css px per km.
  function draw(ctx, list, s) {
    const rpx = w.grid.R * s, picked = o.picked();
    for (const m of list) {
      const px = sizePx(m, rpx);
      if (!px) continue;
      const r = px / 2 / s, kind = o.shape(m);
      markPath(ctx, kind, m.x, m.y, r);
      ctx.fillStyle = o.fill(m);
      ctx.fill();
      ctx.lineWidth = strokePx / s;
      ctx.strokeStyle = OUTLINE;
      ctx.stroke();
      if (m === picked) {
        markPath(ctx, kind, m.x, m.y, r + 3 / s);
        ctx.lineWidth = 1.6 / s;
        ctx.strokeStyle = RING;
        ctx.stroke();
      }
    }
  }

  app.registerStaticLayer({
    id: o.id, z: o.z,
    get over_banners() { return overBanners(); },
    visible: o.visible,
    sig: o.sig,
    draw(ctx, vp, _w, opts) {
      const R = w.grid.R, { r0, r1, c0, c1 } = opts.range;
      const x0 = (c0 - 1) * Math.sqrt(3) * R, x1 = (c1 + 2) * Math.sqrt(3) * R;
      const y0 = (r0 - 1) * 1.5 * R, y1 = (r1 + 1) * 1.5 * R;
      draw(ctx, inBox(o.list(), x0, x1, y0, y1, maxPx / vp.s), vp.s);
    },
    hit: (x, y, Rpx) => hitMark(o.list(), x, y, Rpx, w.grid.R, sizePx),
    tooltip: (m) => o.tooltip(m),
    click: tapShows((m) => o.tooltip(m)),
  });
  // The city banners are drawn every frame over the cached map: the marks under one are drawn again over it, so the
  // mark the hover gives there (over_banners) is the one on screen. The camera's view first, then the banner test.
  app.registerOverlay?.({
    id: `${o.id}_over`, z: o.overBannersZ ?? 110, space: "world",
    draw(ctx, cam) {
      if (!o.visible() || !overBanners()) return;
      const v = cam.view?.(), list = o.list();
      draw(ctx, (v ? inBox(list, v.x0, v.x1, v.y0, v.y1, maxPx / cam.scale) : list)
        .filter((m) => app.hitCity(...cam.toScreen(m.x, m.y))), cam.scale);
    },
  });
}
