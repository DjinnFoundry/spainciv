// A canvas of hexes in world km, drawn over the map with one drawImage per frame (an overlay, as the explore fog:
// DECISIONS A29, A171), for art whose hexes change often: the eclipse's «La sombra» (eclipses/shadow.js) and the night
// of «España ahora» (ahora/index.js). The static map, its cache and its region repaints (A18, A26) are untouched.
// Building a canvas path for every hex costs about 65 µs a hex on a slow phone (measured: 380 ms for Spain at CPU ×4),
// so the hexes are rasterised once into rows of pixels (a pixel belongs to the hex that holds its centre, so the hexes
// tile exactly) and a repaint rewrites, in an ImageData, only the hexes whose code changed, then puts back the
// rectangle around them.

const MAX_PX = 4096; // longest side of the canvas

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
 * createHexCanvas(grid, cells, {pxPerKm, maxPx, fills, write, measure}) → {x0, y0, k, width, height, prepare(),
 * paint(codes, full), painted(), draw(ctx, alpha)}
 *   cells     the hexes it covers (grid indices); `codes` are per hex, indices into it
 *   pxPerKm   pixels per km at most; the canvas's longest side stays within maxPx (4096)
 *   fills     a hex's colour per code, as pixel() Uint32s (0: clear), when no `write` is given
 *   write     write(i, code, rows, buf): paint hex i yourself (rows: rasterise(); buf: the ImageData's Uint32 view)
 *   measure   the name of the performance measure each paint records
 * prepare() makes the canvases and rasterises the hexes (the costly part, a task of its own for a caller that wants
 * one); paint(codes, full) prepares when that is not done, then rewrites the hexes whose code changed since the last
 * paint (every hex when `full` or the first time); both return false where there is no canvas (node). draw(ctx, alpha) draws the
 * canvas in world km, after the first paint.
 */
export function createHexCanvas(grid, cells, { pxPerKm, maxPx = MAX_PX, fills = null, write = null, measure = null }) {
  const R = grid.R;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of cells) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
  }
  x0 -= R; y0 -= R; x1 += R; y1 += R;
  const k = Math.min(pxPerKm, maxPx / Math.max(x1 - x0, y1 - y0, 1));
  const width = Math.ceil((x1 - x0) * k), height = Math.ceil((y1 - y0) * k);
  let cv = null, g = null, img = null, buf = null, rows = null, shown = null, view = null, vg = null;

  const fill = (i, code) => {
    const { start, len, first } = rows, color = fills[code] ?? 0;
    for (let s = first[i]; s < first[i + 1]; s++) buf.fill(color, start[s], start[s] + len[s]);
  };

  function prepare() {
    if (!canvasOk()) return false;
    if (!cv) {
      cv = document.createElement("canvas");
      cv.width = width;
      cv.height = height;
      g = cv.getContext("2d");
      img = g.createImageData(width, height);
      buf = new Uint32Array(img.data.buffer);
      rows = rasterise(grid, cells, x0, y0, k, width);
      // What the map draws is a second canvas that the changed rectangle is copied to: a canvas written with
      // putImageData is kept in memory and would be uploaded to the GPU on every frame of a drag.
      if (typeof g.drawImage === "function") {
        view = document.createElement("canvas");
        view.width = width;
        view.height = height;
        vg = view.getContext("2d");
      }
    }
    return true;
  }

  function paint(codes, full = false) {
    if (!canvasOk()) return false;
    const t0 = performance.now();
    prepare();
    const all = full || !shown;
    const b = rows.box;
    let bx0 = Infinity, by0 = Infinity, bx1 = -1, by1 = -1;
    for (let i = 0; i < cells.length; i++) {
      if (!all && codes[i] === shown[i]) continue;
      if (write) write(i, codes[i], rows, buf);
      else fill(i, codes[i]);
      bx0 = Math.min(bx0, b[4 * i]); by0 = Math.min(by0, b[4 * i + 1]);
      bx1 = Math.max(bx1, b[4 * i + 2]); by1 = Math.max(by1, b[4 * i + 3]);
    }
    shown = Uint8Array.from(codes);
    if (bx1 >= bx0) {
      const w = bx1 - bx0 + 1, h = by1 - by0 + 1;
      g.putImageData(img, 0, 0, bx0, by0, w, h);
      if (vg) {
        vg.clearRect(bx0, by0, w, h);
        vg.drawImage(cv, bx0, by0, w, h, bx0, by0, w, h);
      }
    }
    if (measure) performance.measure?.(measure, { start: t0, end: performance.now() });
    return true;
  }

  return {
    x0, y0, k, width, height, prepare, paint,
    painted: () => shown != null,
    draw(ctx, alpha = 1) {
      if (!shown) return;
      ctx.save();
      ctx.globalAlpha *= alpha;
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(view ?? cv, x0, y0, width / k, height / k);
      ctx.restore();
    },
  };
}
