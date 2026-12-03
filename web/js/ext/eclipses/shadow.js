// «La sombra»'s art: the land hexes in partial eclipse, in the central phase or with the Sun already set at one moment,
// kept in an offscreen canvas in world km and drawn over the map with one drawImage per frame (an overlay, as the
// explore fog: DECISIONS A29, A171). The static map, its cache and its region repaints (A18, A26) are untouched.
// Building a canvas path for every hex costs about 65 µs a hex on a slow phone (measured: 380 ms for Spain at CPU ×4),
// so the hexes are rasterised once into rows of pixels (a pixel belongs to the hex that holds its centre, so the hexes
// tile exactly) and a new moment rewrites, in an ImageData, only the hexes whose phase changed, then puts back the
// rectangle around them. The central path's limit is a Path2D of hex edges, built once per eclipse.
// While the map shows the length of the central phase, a central hex keeps only its ring (dark for a total eclipse,
// gold for an annular one) and no fill, so the lens's colours stay readable under the shadow.

const MAX_PX = 4096; // longest side of the canvas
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

/** "rgba(r, g, b, a)" → the pixel as a little-endian Uint32 (ImageData's byte order). */
export function pixel(css) {
  const [r, g, b, a = 1] = css.match(/[\d.]+/g).map(Number);
  return ((Math.round(a * 255) << 24) | (b << 16) | (g << 8) | r) >>> 0;
}

/** The pixel rows of each hex on a canvas `width` px wide whose origin is world (x0, y0), at `k` px per km:
 *  start and len (flat pixel index and run length of each row), first (each hex's range in them) and box (each hex's
 *  pixel box, x0 y0 x1 y1). A pixel belongs to the hex that holds its centre. */
export function rasterise(grid, cells, x0, y0, k, width) {
  const R = grid.R, half = grid.W / 2;
  const start = [], len = [], first = new Int32Array(cells.length + 1), box = new Int32Array(cells.length * 4);
  cells.forEach((c, i) => {
    first[i] = start.length;
    const cx = grid.cx(c), cy = grid.cy(c);
    let bx0 = Infinity, by0 = Infinity, bx1 = -1, by1 = -1;
    for (let py = Math.floor((cy - R - y0) * k); py <= Math.ceil((cy + R - y0) * k); py++) {
      const dy = Math.abs(y0 + (py + 0.5) / k - cy);
      if (dy >= R) continue;
      const hw = dy <= R / 2 ? half : (half * (R - dy)) / (R / 2);
      const a = Math.ceil((cx - hw - x0) * k - 0.5), b = Math.ceil((cx + hw - x0) * k - 0.5) - 1;
      if (b < a) continue;
      start.push(py * width + a);
      len.push(b - a + 1);
      bx0 = Math.min(bx0, a); bx1 = Math.max(bx1, b); by0 = Math.min(by0, py); by1 = Math.max(by1, py);
    }
    box.set([bx0, by0, bx1, by1], i * 4);
  });
  first[cells.length] = start.length;
  return { start: Int32Array.from(start), len: Int32Array.from(len), first, box };
}

const canvasOk = () => typeof document?.createElement === "function";

/**
 * createShadow(grid, cells) → {paint(codes, kind, ringOnly), draw(ctx, cam), setLimit(edges)}; each paint is a
 * performance measure named "eclipse-shadow" (the A171 timings)
 *   codes     per land hex (index into cells): 0 nothing, 1 partial, 2 central, 3 Sun set
 *   kind      "total" (central hexes near-black) or "annular" (dark, with a gold ring)
 *   ringOnly  central hexes as their ring alone (a dark one for a total eclipse), with no fill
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
  const width = Math.ceil((x1 - x0) * k), height = Math.ceil((y1 - y0) * k);
  let cv = null, g = null, img = null, buf = null, rows = null, shown = null, shownStyle = null, limit = null;
  const total = pixel(COLORS.total), annular = pixel(COLORS.annular), ring = pixel(COLORS.ring);
  const fills = [0, pixel(COLORS.partial), 0, pixel(COLORS.set)];

  function write(i, code, kind, ringOnly) {
    const { start, len, first } = rows;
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

  function paint(codes, kind, ringOnly = false) {
    if (!canvasOk()) return;
    const t0 = performance.now();
    if (!cv) {
      cv = document.createElement("canvas");
      cv.width = width;
      cv.height = height;
      g = cv.getContext("2d");
      img = g.createImageData(width, height);
      buf = new Uint32Array(img.data.buffer);
      rows = rasterise(grid, cells, x0, y0, k, width);
    }
    const style = `${kind} ${ringOnly}`;
    const full = !shown || style !== shownStyle;
    const b = rows.box;
    let bx0 = Infinity, by0 = Infinity, bx1 = -1, by1 = -1;
    for (let i = 0; i < cells.length; i++) {
      if (!full && codes[i] === shown[i]) continue;
      write(i, codes[i], kind, ringOnly);
      bx0 = Math.min(bx0, b[4 * i]); by0 = Math.min(by0, b[4 * i + 1]);
      bx1 = Math.max(bx1, b[4 * i + 2]); by1 = Math.max(by1, b[4 * i + 3]);
    }
    shown = Uint8Array.from(codes);
    shownStyle = style;
    if (bx1 >= bx0) g.putImageData(img, 0, 0, bx0, by0, bx1 - bx0 + 1, by1 - by0 + 1);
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
      if (shown) {
        ctx.save();
        ctx.imageSmoothingEnabled = true;
        ctx.drawImage(cv, x0, y0, width / k, height / k);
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
