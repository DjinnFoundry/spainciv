// Gas and oil pipelines, LNG terminals and international gas connections, drawn in code as strategy-map art for the
// pipelines layer (ext/tuberias), into the CACHED static map like roads and rail (render/art/improvements.js, whose link
// pieces and sprite helpers this reuses).
//
//   drawPipes(ctx, net, vp, o)                net = {gas: tiles, oil: tiles} from buildPieces, classes 0 land, 1 sea
//   pipeWidth(Rpx)                            the core line's width in css px (hit tests use it too)
//   siteSize(Rpx)                             a terminal or connection glyph's width in css px
//   drawLngTerminal(ctx, x, y, size)          two domed tanks on a jetty; size = width in user units
//   drawInterconnection(ctx, x, y, size)      a flanged pipe joint on a pale roundel
//   drawPipeSwatch(ctx, kind, sea, w, h)      a short stretch of pipe for a legend (screen units)
//
// Gas: a violet core with a dark casing, a colour no road, river or lens ramp of the map uses; oil and oil products:
// a dark brown core with a pale casing (a road is the other way round, pale in dark). Submarine stretches are dashed.
// Close in, short marker posts stand along the line. Below ROAD_MIN_RPX (the country view) the lines are thin, so the
// whole network shows without covering the map; their 1,520 links stay well inside the layer's 3 ms (DECISIONS A18).
import { visibleTiles, strokeAll, stamp, inkStroke as ink, ROAD_MIN_RPX } from "./improvements.js";

const POSTS_RPX = 30;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const STYLE = {
  gas: { core: "#cf6ff0", casing: "rgba(34,12,44,.95)", post: "#2a0e36" },
  oil: { core: "#3b2a22", casing: "rgba(242,234,214,.9)", post: "#20160f" },
};

export const pipeWidth = (Rpx) => (Rpx < ROAD_MIN_RPX ? 1.2 : clamp(Rpx * 0.06, 2, 3.6));
const casingWidth = (Rpx, w) => w + (Rpx < ROAD_MIN_RPX ? 1 : 2.4);
export const siteSize = (Rpx) => clamp(Rpx * 0.5, 10, 26);

export function drawPipes(ctx, net, vp, o) {
  if (!net) return;
  const s = vp.s, Rpx = o.Rpx, w = pipeWidth(Rpx);
  ctx.lineJoin = "round";
  for (const kind of ["oil", "gas"]) {
    const tiles = visibleTiles(net[kind], vp, 2 * (Rpx / s));
    if (!tiles.length) continue;
    const st = STYLE[kind];
    for (const cls of [0, 1]) {
      const dash = cls === 1 ? [w * 2.4 / s, w * 1.8 / s] : [];
      ctx.lineCap = cls === 1 ? "butt" : "round";
      ctx.setLineDash(dash);
      ctx.strokeStyle = st.casing;
      ctx.lineWidth = casingWidth(Rpx, w) / s;
      strokeAll(ctx, tiles, cls);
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
}

/** A short stretch of gas or oil pipe, land or submarine, `w` × `h` screen units, for the legend. */
export function drawPipeSwatch(ctx, kind, sea, w, h) {
  const st = STYLE[kind], lw = 3, y = h / 2;
  ctx.lineCap = sea ? "butt" : "round";
  ctx.setLineDash(sea ? [lw * 2.4, lw * 1.8] : []);
  for (const [col, width] of [[st.casing, lw + 2.4], [st.core, lw]]) {
    ctx.strokeStyle = col;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(3, y);
    ctx.lineTo(w - 3, y);
    ctx.stroke();
  }
  ctx.setLineDash([]);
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
    ink(g, upx, 1.4, STYLE.gas.core);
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

/** An international connection: a gas pipe stub with two bolted flanges on a pale roundel, as big as a terminal. */
export function drawInterconnection(ctx, x, y, size) {
  stamp(ctx, "pipes:flange", x, y, size, BOX, (g, upx) => {
    g.fillStyle = "rgba(20,14,6,.3)";
    g.beginPath();
    g.ellipse(0, 0.95, 0.85, 0.18, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "#f4efe2";
    g.beginPath();
    g.arc(0, 0, 1.0, 0, Math.PI * 2);
    g.fill();
    ink(g, upx, 1.6, STYLE.gas.casing);
    g.fillStyle = STYLE.gas.core;
    g.beginPath();
    g.rect(-0.92, -0.24, 1.84, 0.48);
    g.fill();
    ink(g, upx, 1.1, STYLE.gas.casing);
    for (const fx of [-0.3, 0.12]) {
      g.fillStyle = "#3a3f47";
      g.beginPath();
      g.rect(fx, -0.66, 0.18, 1.32);
      g.fill();
      ink(g, upx, 1);
    }
    g.fillStyle = "#e9e4d8";
    for (const by of [-0.48, 0.48]) {
      for (const fx of [-0.21, 0.21]) {
        g.beginPath();
        g.arc(fx, by, 0.07, 0, Math.PI * 2);
        g.fill();
      }
    }
  });
}
