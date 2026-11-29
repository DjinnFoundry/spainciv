// Shared by the extensions' docks (fiestas, timeline, novedades) and the lens legend's fly_to list: ring some hexes
// (or provinces) and bring them into view.

/** Highlight `mark` ({cells, states} as Sets, render/overlays.js) and fit it in the view, zooming in to `scale` css px
 *  per km at most (never out of a closer view). `fit` adds app.fitBounds options (the padding). Returns the mark, so
 *  the caller can tell later whether it is still the map's. */
export function flyToMark(app, mark, scale, fit = {}) {
  app.setHighlight(mark);
  const b = app.highlightBounds(mark);
  if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { ...fit, maxScale: Math.max(app.cam.scale, scale) });
  return mark;
}

/** flyToMark for some hexes. */
export const flyToCells = (app, cells, scale) => flyToMark(app, { cells: new Set(cells) }, scale);
