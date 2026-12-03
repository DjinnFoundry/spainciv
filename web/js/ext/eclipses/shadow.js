// «La sombra»'s art: the land hexes in partial eclipse, in the central phase or with the Sun already set at one moment,
// painted into an offscreen canvas in world km and drawn over the map with one drawImage per frame (an overlay, as the
// explore fog: DECISIONS A29, A171). The static map, its cache and its region repaints (A18, A26) are untouched; a new
// moment repaints only this canvas. The central path's limit is a Path2D of hex edges, built once per eclipse.

const MAX_PX = 4096; // longest side of the canvas
const PX_PER_KM = 1.5; // a 10 km hex is 15 px across: hard edges of a whole hex need no more
export const COLORS = {
  partial: "rgba(8, 10, 28, 0.38)",
  total: "rgba(2, 2, 6, 0.86)",
  annular: "rgba(2, 2, 6, 0.6)",
  ring: "#f3c25a",
  set: "rgba(40, 52, 96, 0.55)",
  limit: "#f3c25a",
};
const PHASE_CODE = { before: 0, partial: 1, central: 2, after: 0, set: 3 };
export const codeOf = (phase) => PHASE_CODE[phase];

const canvasOk = () => typeof document?.createElement === "function";

/**
 * createShadow(grid, cells) → {paint(codes, kind), draw(ctx, cam), setLimit(edges)}; each paint is a performance
 * measure named "eclipse-shadow" (the A171 timings)
 *   codes  per land hex (index into cells): 0 nothing, 1 partial, 2 central, 3 Sun set
 *   kind   "total" (central hexes near-black) or "annular" (dark, with a gold ring)
 */
export function createShadow(grid, cells) {
  const R = grid.R;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of cells) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
  }
  x0 -= R; y0 -= R; x1 += R; y1 += R;
  const k = Math.min(PX_PER_KM, MAX_PX / Math.max(x1 - x0, y1 - y0, 1));
  let cv = null, g = null, limit = null, painted = false;

  function hexPath(c, scale = 1) {
    const x = grid.cx(c), y = grid.cy(c);
    const [ax, ay] = grid.corners[0];
    g.moveTo(x + ax * scale, y + ay * scale);
    for (let d = 1; d < 6; d++) g.lineTo(x + grid.corners[d][0] * scale, y + grid.corners[d][1] * scale);
    g.closePath();
  }

  function paint(codes, kind) {
    if (!canvasOk()) return;
    const t0 = performance.now();
    if (!cv) {
      cv = document.createElement("canvas");
      cv.width = Math.ceil((x1 - x0) * k);
      cv.height = Math.ceil((y1 - y0) * k);
      g = cv.getContext("2d");
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    g.setTransform(k, 0, 0, k, -x0 * k, -y0 * k);
    const fill = (code, color) => {
      g.beginPath();
      let any = false;
      for (let i = 0; i < cells.length; i++) if (codes[i] === code) { hexPath(cells[i]); any = true; }
      if (!any) return false;
      g.fillStyle = color;
      g.fill();
      return true;
    };
    fill(1, COLORS.partial);
    fill(3, COLORS.set);
    if (fill(2, kind === "annular" ? COLORS.annular : COLORS.total) && kind === "annular") {
      g.beginPath();
      for (let i = 0; i < cells.length; i++) if (codes[i] === 2) hexPath(cells[i], 0.55);
      g.strokeStyle = COLORS.ring;
      g.lineWidth = R * 0.18;
      g.stroke();
    }
    painted = true;
    performance.measure?.("eclipse-shadow", { start: t0, end: performance.now() });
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
      if (painted) {
        ctx.save();
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(cv, x0, y0, cv.width / k, cv.height / k);
        ctx.restore();
      }
      if (limit) {
        ctx.strokeStyle = COLORS.limit;
        ctx.lineWidth = 1.6 / (cam?.scale || 1);
        ctx.lineCap = "round";
        ctx.stroke(limit);
      }
    },
  };
}
