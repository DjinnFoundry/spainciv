// Spots for a sparse lens (DECISIONS A181): a lens with `spots: true` (Spain's Imserso spas, 76 in 71 of 5843 land
// hexes) gets a ring on every hex with a value above 0, so those few hexes show at the national view, where a hex is a
// few pixels across and the lens colour alone is lost among banners and resource icons. Below SMALL_PX a hex gets a
// circle at least MIN_RADIUS_PX across; from SMALL_PX up, its own outline. Each in the colour the map gives its value,
// over a dark under-stroke, like the highlight's rings. A hex the legend's band dims gets none.
// A circle never reaches past half the way to the nearest other marked hex, so neighbours do not tangle (a phone's
// national view of Galicia, where a hex is 1.5 px and the circles were 10 px across); one that would be smaller than
// RING_MIN_PX is a dot filled with its colour, at least DOT_MIN_PX, since two hexes side by side cannot be told apart
// there anyway (spotRadii, A188).
// A world overlay (render/overlays.js), drawn each frame on top of the cached map, so the static map and its
// region painting (A18, A26) stay as they are. A map without such a lens (the United States) registers nothing.
import { hexPath } from "../../render/map.js";
import { css, parseHex, rampColor } from "../../color.js";
import { lensScale } from "../../world.js";

export const SMALL_PX = 14; // css px across a hex's circumradius below which the ring is a circle
export const MIN_RADIUS_PX = 5;
export const RING_MIN_PX = 3.5; // css px: a smaller circle is a filled dot
export const DOT_MIN_PX = 1.75;
const UNDER = "rgba(20,14,4,.85)";

/** The hexes to mark: land hexes whose value is above 0 and not dimmed by the legend's band. */
export function spotCells(lens, dim) {
  const out = [];
  const values = lens?.values;
  if (!lens?.spots || !values) return out;
  for (let i = 0; i < values.length; i++) if (values[i] > 0 && !dim?.[i]) out.push(i);
  return out;
}

/** What a hex's mark is at `px` css px per circumradius: a circle of radius `r` css px, or the hex outline. */
export const spotShape = (px) => (px < SMALL_PX ? { kind: "circle", r: Math.max(px * 1.1, MIN_RADIUS_PX) } : { kind: "hex" });

/**
 * Each cell's circle radius in css px: `r`, or less, so that it stays within half the way to the nearest other cell of
 * `cells` (`scale` css px per map unit), and never under DOT_MIN_PX. → Float64Array, in the order of `cells`.
 */
export function spotRadii(grid, cells, r, scale) {
  const out = new Float64Array(cells.length).fill(r), reach = (2 * r) / scale;
  // Only neighbours within 2r can shrink a circle: bucket the cells in squares of that size.
  const key = (x, y) => `${Math.floor(x / reach)},${Math.floor(y / reach)}`, buckets = new Map();
  cells.forEach((i, k) => { const b = key(grid.cx(i), grid.cy(i)); (buckets.get(b) || buckets.set(b, []).get(b)).push(k); });
  cells.forEach((i, k) => {
    const x = grid.cx(i), y = grid.cy(i), bx = Math.floor(x / reach), by = Math.floor(y / reach);
    let near = Infinity;
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      for (const m of buckets.get(`${bx + dx},${by + dy}`) || []) {
        if (m !== k) near = Math.min(near, Math.hypot(grid.cx(cells[m]) - x, grid.cy(cells[m]) - y));
      }
    }
    out[k] = Math.max(DOT_MIN_PX, Math.min(r, (near * scale) / 2));
  });
  return out;
}

export function drawSpots(ctx, cam, w, lens) {
  const cells = spotCells(lens, w.dim);
  if (!cells.length) return;
  const s = cam.scale, grid = w.grid;
  const shape = spotShape(grid.R * s);
  const stops = lens.ramp.map(parseHex), at = lensScale(lens);
  const radii = shape.kind === "circle" ? spotRadii(grid, cells, shape.r, s) : null;
  ctx.save();
  ctx.lineJoin = "round";
  cells.forEach((i, k) => {
    const colour = css(rampColor(stops, at(lens.values[i])));
    if (radii && radii[k] < RING_MIN_PX) {
      ctx.beginPath();
      ctx.arc(grid.cx(i), grid.cy(i), radii[k] / s, 0, Math.PI * 2);
      ctx.fillStyle = colour;
      ctx.fill();
      ctx.strokeStyle = UNDER;
      ctx.lineWidth = 1 / s;
      ctx.stroke();
      return;
    }
    if (radii) {
      ctx.beginPath();
      ctx.arc(grid.cx(i), grid.cy(i), radii[k] / s, 0, Math.PI * 2);
    } else hexPath(ctx, grid, i, 0.94);
    ctx.strokeStyle = UNDER;
    ctx.lineWidth = 4 / s;
    ctx.stroke();
    ctx.strokeStyle = colour;
    ctx.lineWidth = 2 / s;
    ctx.stroke();
  });
  ctx.restore();
}

export function install(app) {
  if (![...app.lensById.values()].some((l) => l.spots)) return;
  // Under the city banners (z 100), over the highlight; in the share image too.
  app.registerOverlay({ id: "spots", z: 10, space: "world", snapshot: true,
                        draw: (ctx, cam, a) => drawSpots(ctx, cam, a.w, a.state.lens) });
}
