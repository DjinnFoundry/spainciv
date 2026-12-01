// Gas and oil pipelines, LNG terminals and international gas connections, drawn in code as strategy-map art for the
// pipelines layer (ext/tuberias), into the CACHED static map like roads and rail (render/art/improvements.js, whose link
// pieces and sprite helpers this reuses).
//
//   drawPipes(ctx, net, vp, o)                net = {gas: tiles, oil: tiles} from buildPieces, classes 0 land, 1 sea
//   pipeWidth(Rpx)                            the core line's width in css px (hit tests use it too)
//   siteSize(Rpx)                             a terminal or connection glyph's width in css px
//   drawLngTerminal(ctx, x, y, size)          two domed tanks on a jetty; size = width in user units
//   drawInterconnection(ctx, x, y, size)      a flanged pipe joint
//
// Gas: an amber core with a dark casing; oil and oil products: a dark brown core with a pale casing. Submarine
// stretches are dashed. Close in, short marker posts stand along the line. The casing is left out below CASING_RPX,
// where it would be thinner than a pixel and its strokes would cost the layer its 3 ms (DECISIONS A18).
import { visibleTiles, strokeAll, stamp, inkStroke as ink } from "./improvements.js";

const CASING_RPX = 14;
const POSTS_RPX = 30;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const STYLE = {
  gas: { core: "#d9a21b", casing: "rgba(52,36,10,.8)", post: "#5a3e0c" },
  oil: { core: "#3b2a22", casing: "rgba(242,234,214,.85)", post: "#20160f" },
};

export const pipeWidth = (Rpx) => clamp(Rpx * 0.04, 1.1, 3.4);
export const siteSize = (Rpx) => clamp(Rpx * 0.45, 8, 24);

export function drawPipes(ctx, net, vp, o) {
  if (!net) return;
  const s = vp.s, Rpx = o.Rpx, w = pipeWidth(Rpx);
  const fade = clamp((Rpx - 10) / 4, 0.55, 1); // softer while just switched on, as roads and rail
  const a0 = ctx.globalAlpha;
  ctx.globalAlpha = a0 * fade;
  ctx.lineJoin = "round";
  for (const kind of ["oil", "gas"]) {
    const tiles = visibleTiles(net[kind], vp, 2 * (Rpx / s));
    if (!tiles.length) continue;
    const st = STYLE[kind];
    for (const cls of [0, 1]) {
      const dash = cls === 1 ? [w * 2.4 / s, w * 1.8 / s] : [];
      ctx.lineCap = cls === 1 ? "butt" : "round";
      ctx.setLineDash(dash);
      if (Rpx >= CASING_RPX) {
        ctx.strokeStyle = st.casing;
        ctx.lineWidth = (w + 1.8) / s;
        strokeAll(ctx, tiles, cls);
      }
      ctx.strokeStyle = st.core;
      ctx.lineWidth = w / s;
      strokeAll(ctx, tiles, cls);
    }
    ctx.setLineDash([]);
    if (Rpx >= POSTS_RPX) {
      // marker posts: short ticks across the line, a hex-fraction apart
      ctx.lineCap = "butt";
      ctx.strokeStyle = st.post;
      ctx.lineWidth = (w * 2.6) / s;
      ctx.setLineDash([0.9 / s, (Rpx * 0.35) / s]);
      strokeAll(ctx, tiles, 0);
      ctx.setLineDash([]);
    }
  }
  ctx.globalAlpha = a0;
}

// --- glyphs (art units: 1 = half the glyph's width) -------------------------------------------------------------------

const BOX = { x0: -1.2, y0: -1.2, x1: 1.2, y1: 1.2 };

/** An LNG terminal: two white domed tanks on a jetty over a strip of water. */
export function drawLngTerminal(ctx, x, y, size) {
  stamp(ctx, "pipes:lng", x, y, size, BOX, (g, upx) => {
    g.fillStyle = "rgba(20,14,6,.3)";
    g.beginPath();
    g.ellipse(0, 0.72, 1.0, 0.2, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "#3f7fa6"; // water
    g.beginPath();
    g.rect(-1.05, 0.48, 2.1, 0.42);
    g.fill();
    g.fillStyle = "#8a6238"; // jetty
    g.beginPath();
    g.rect(-1.0, 0.36, 2.0, 0.16);
    g.fill();
    ink(g, upx, 0.9);
    g.beginPath(); // the loading arm
    g.moveTo(0.82, 0.36); g.lineTo(0.82, -0.05); g.lineTo(1.05, 0.2);
    ink(g, upx, 1.4, "#d9a21b");
    for (const cx of [-0.48, 0.24]) {
      g.fillStyle = "#f4f2ec";
      g.beginPath();
      g.moveTo(cx - 0.34, 0.36);
      g.lineTo(cx - 0.34, -0.15);
      g.ellipse(cx, -0.15, 0.34, 0.26, 0, Math.PI, 0);
      g.lineTo(cx + 0.34, 0.36);
      g.closePath();
      g.fill();
      ink(g, upx, 1);
      g.strokeStyle = "rgba(90,96,110,.55)"; // the tank's band
      g.lineWidth = 0.8 / upx;
      g.beginPath();
      g.moveTo(cx - 0.34, 0.08); g.lineTo(cx + 0.34, 0.08);
      g.stroke();
    }
  });
}

/** An international connection: a pipe stub with two bolted flanges. */
export function drawInterconnection(ctx, x, y, size) {
  stamp(ctx, "pipes:flange", x, y, size, BOX, (g, upx) => {
    g.fillStyle = "#d9a21b";
    g.beginPath();
    g.rect(-1.0, -0.2, 2.0, 0.4);
    g.fill();
    ink(g, upx, 1);
    for (const fx of [-0.22, 0.08]) {
      g.fillStyle = "#4a4f57";
      g.beginPath();
      g.rect(fx, -0.62, 0.14, 1.24);
      g.fill();
      ink(g, upx, 0.9);
    }
    g.fillStyle = "#e9e4d8";
    for (const by of [-0.45, 0.45]) {
      g.beginPath();
      g.arc(-0.01, by, 0.08, 0, Math.PI * 2);
      g.fill();
    }
  });
}
