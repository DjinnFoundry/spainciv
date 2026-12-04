// A dot on each hex that has something while the hexes are too small to read, in its lens colour and bigger with more
// things, so a year or a window with a few dozen of them still shows where they are. Shared by the great people
// timeline (timeline-dots) and the battles (batallas-dots). Drawn every frame over the cached map (like the game's
// guesses), so a change of year never repaints the static map for it (A18, A26); a hex whose dot would be smaller than
// the hex itself is left to the lens colour.
//
//   app.registerOverlay(dotsOverlay(app, { id, z, active: () => bool, cells: () => [[cell, n], …], stroke?, size?,
//                                          ring?, hideZoomed? }))
//
// `stroke` is the rim's colour: dark by default (the timeline's light ramp), light for a ramp that starts dark. `size`
// replaces DOT: a layer of a few scattered hexes (a decade of battles) wants its single ones drawn on the whole-country
// view, where DOT.min is smaller than a hex. `ring`, a colour, draws hollow rings of it on a `stroke` casing instead of
// filled dots, so the lens colour shows through (the earthquakes of ext/sismo, which are not what the lens measures);
// `hideZoomed: false` keeps them when the hexes are big enough to read.

const DOT = { min: 3, per: 1.2, max: 9 }; // dot radius in css px: min + per × log2(n), at most max
const RING = { casing: 3.2, line: 1.6 }; // css px: a ring's dark casing and its coloured line on top

export function dotsOverlay(app, { id, z, active, cells, stroke = "rgba(12,9,20,.9)", size = DOT, ring = null, hideZoomed = true }) {
  return {
    id, z,
    draw(ctx, cam) {
      const g = app.w.grid, s = cam.scale, colors = app.w.colors;
      if (!active() || !colors) return;
      if (hideZoomed && size.max <= g.R * s) return; // zoomed in: every hex reads by itself
      const hw = cam.w / 2 / s + size.max / s, hh = cam.h / 2 / s + size.max / s;
      ctx.lineWidth = 1 / s;
      ctx.strokeStyle = stroke;
      for (const [c, n] of cells()) {
        const r = Math.min(size.max, size.min + size.per * Math.log2(n)), x = g.cx(c), y = g.cy(c);
        if ((hideZoomed && r <= g.R * s) || Math.abs(x - cam.x) > hw || Math.abs(y - cam.y) > hh) continue;
        ctx.beginPath();
        ctx.arc(x, y, r / s, 0, 2 * Math.PI);
        if (ring) {
          ctx.lineWidth = RING.casing / s;
          ctx.strokeStyle = stroke;
          ctx.stroke();
          ctx.lineWidth = RING.line / s;
          ctx.strokeStyle = ring;
          ctx.stroke();
          continue;
        }
        ctx.fillStyle = colors[c];
        ctx.fill();
        ctx.stroke();
      }
    },
  };
}
