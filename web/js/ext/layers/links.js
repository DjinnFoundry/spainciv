// Hit tests and taps of a lens's own network drawn on hex links (the train lens's track, the road traffic lens's
// roads): items {a, b, …} between neighbouring cells, indexed by cell, found within a few css px of the pointer.
import { showHtmlTooltip } from "../../ui/tooltip.js";

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
/** Lines grow with the zoom (hex radius in css px), within limits. */
export const zoomFactor = (Rpx) => clamp(Rpx / 8, 0.7, 2);

/** Distance from (px, py) to the segment a–b. */
export function segDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const l2 = dx * dx + dy * dy;
  const u = l2 ? clamp(((px - ax) * dx + (py - ay) * dy) / l2, 0, 1) : 0;
  return Math.hypot(px - (ax + u * dx), py - (ay + u * dy));
}

/** {cell: [items]} for hit tests: each item {a, b, …} under both its cells. */
export function linkIndex(items) {
  const by = new Map();
  for (const it of items) {
    for (const c of [it.a, it.b]) {
      if (!by.has(c)) by.set(c, []);
      by.get(c).push(it);
    }
  }
  return by;
}

/** The item within a few css px of (x, y) (world km), the nearest, among the links of the pointer's hex and its
 * neighbours; `width(item, Rpx)` is the item's drawn width in css px. */
export function hitLink(index, grid, x, y, Rpx, width) {
  const cell = grid.cellAt(x, y);
  if (cell < 0) return null;
  const s = Rpx / grid.R;
  const cells = [cell];
  for (let d = 0; d < 6; d++) cells.push(grid.neighbour(cell, d));
  let best = null, bestD = Infinity;
  for (const c of cells) {
    for (const it of index.get(c) || []) {
      const tol = (width(it, Rpx) / 2 + 3) / s;
      const d = segDist(x, y, grid.cx(it.a), grid.cy(it.a), grid.cx(it.b), grid.cy(it.b));
      if (d <= tol && d < bestD) { best = it; bestD = d; }
    }
  }
  return best;
}

/** A layer's click: on a touch or pen tap, the tooltip a mouse would get on hover, and the click is taken. */
export const tapShows = (tip, show = showHtmlTooltip) => (item, ev) => {
  if (ev.pointerType === "mouse") return false;
  show(ev.x, ev.y, tip(item));
  return true;
};
