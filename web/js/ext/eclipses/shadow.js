// «La sombra»'s art: the land hexes in partial eclipse, in the central phase or with the Sun already set at one moment,
// on a canvas of hexes in world km drawn over the map with one drawImage per frame (../hexCanvas.js: an overlay, as
// the explore fog, DECISIONS A29, A171; a new moment rewrites only the hexes whose phase changed). The central path's
// limit is a Path2D of hex edges, built once per eclipse.
// While the map shows the length of the central phase, a central hex keeps only its ring (dark for a total eclipse,
// gold for an annular one) and no fill, so the lens's colours stay readable under the shadow.
import { createHexCanvas, pixel } from "../hexCanvas.js";

export { pixel, rasterise } from "../hexCanvas.js";

const PX_PER_KM = 1.5; // a 10 km hex is 15 px across
const RING = [0.42, 0.56]; // the annular ring, as fractions of the hex radius from its centre
export const COLORS = {
  partial: "rgba(8, 10, 28, 0.38)",
  total: "rgba(2, 2, 6, 0.86)",
  annular: "rgba(2, 2, 6, 0.32)",
  ring: "rgba(243, 194, 90, 0.8)",
  set: "rgba(40, 52, 96, 0.55)",
  limit: "#f3c25a",
};
const PHASE_CODE = { before: 0, partial: 1, central: 2, after: 0, set: 3 };
export const codeOf = (phase) => PHASE_CODE[phase];

/**
 * createShadow(grid, cells) → {paint(codes, kind, ringOnly), draw(ctx, cam), setLimit(edges)}; each paint is a
 * performance measure named "eclipse-shadow" (the A171 timings)
 *   codes     per land hex (index into cells): 0 nothing, 1 partial, 2 central, 3 Sun set
 *   kind      "total" (central hexes near-black) or "annular" (dark, with a gold ring)
 *   ringOnly  central hexes as their ring alone (a dark one for a total eclipse), with no fill
 */
export function createShadow(grid, cells) {
  const R = grid.R;
  let kind = "total", ringOnly = false, shownStyle = null, limit = null;
  const total = pixel(COLORS.total), annular = pixel(COLORS.annular), ring = pixel(COLORS.ring);
  const fills = [0, pixel(COLORS.partial), 0, pixel(COLORS.set)];
  const hc = createHexCanvas(grid, cells, { pxPerKm: PX_PER_KM, measure: "eclipse-shadow", write });

  function write(i, code, rows, buf) {
    const { start, len, first } = rows, { x0, y0, k, width } = hc;
    if (code === 2 && (kind === "annular" || ringOnly)) {
      const fill = ringOnly ? 0 : annular, edge = kind === "annular" ? ring : total;
      const cx = (grid.cx(cells[i]) - x0) * k, cy = (grid.cy(cells[i]) - y0) * k;
      const r0 = (RING[0] * R * k) ** 2, r1 = (RING[1] * R * k) ** 2;
      for (let s = first[i]; s < first[i + 1]; s++) {
        const py = Math.floor(start[s] / width), px0 = start[s] - py * width, dy = (py + 0.5 - cy) ** 2;
        for (let j = 0; j < len[s]; j++) {
          const d = (px0 + j + 0.5 - cx) ** 2 + dy;
          buf[start[s] + j] = d >= r0 && d <= r1 ? edge : fill;
        }
      }
      return;
    }
    const color = code === 2 ? total : fills[code];
    for (let s = first[i]; s < first[i + 1]; s++) buf.fill(color, start[s], start[s] + len[s]);
  }

  function paint(codes, nextKind = "total", nextRingOnly = false) {
    kind = nextKind;
    ringOnly = nextRingOnly;
    const style = `${kind} ${ringOnly}`;
    if (hc.paint(codes, style !== shownStyle)) shownStyle = style;
  }

  /** The limit's hex edges ([x0, y0, x1, y1] in world km) as one path. */
  function setLimit(edges) {
    if (typeof Path2D !== "function") return;
    limit = new Path2D();
    for (const [ax, ay, bx, by] of edges) {
      limit.moveTo(ax, ay);
      limit.lineTo(bx, by);
    }
  }

  return {
    paint,
    setLimit,
    draw(ctx, cam) {
      hc.draw(ctx);
      if (limit) {
        ctx.strokeStyle = COLORS.limit;
        ctx.lineWidth = 1.6 / (cam?.scale || 1);
        ctx.lineCap = "round";
        ctx.stroke(limit);
      }
    },
  };
}
