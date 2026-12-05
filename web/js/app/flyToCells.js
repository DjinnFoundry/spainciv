// Shared by the extensions' docks (fiestas, timeline, novedades) and the lens legend's fly_to list: ring some hexes
// (or provinces) and bring them into view.

export const FLY_SCALE = 2.4; // css px per km at most when a mark flies into view (a hex about 14 px across)
export const FEW = 3, FEW_SCALE = 5; // a mark of FEW hexes or fewer (an airport, a municipality) flies in closer, to see its ring

/** Highlight `mark` ({cells, states} as Sets, render/overlays.js) and fit it in the view, zooming in to `scale` css px
 *  per km at most (never out of a closer view). `fit` adds app.fitBounds options (the padding). Returns the mark, so
 *  the caller can tell later whether it is still the map's. */
export function flyToMark(app, mark, scale, fit = {}) {
  app.setHighlight(mark);
  const b = app.highlightBounds(mark);
  if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { ...fit, maxScale: Math.max(app.cam.scale, scale) });
  return mark;
}

/** Take `mark` off the map if it is still the map's highlight (another panel may have put its own since). Returns
 *  null, so `mark = dropMark(app, mark)` forgets it too. */
export function dropMark(app, mark) {
  if (mark && app.state.highlight === mark) app.setHighlight(null);
  return null;
}

/** flyToMark for some hexes. */
export const flyToCells = (app, cells, scale, fit = {}) => flyToMark(app, { cells: new Set(cells) }, scale, fit);

/** css px of the credits band that phones put just under the top bar, where the map's visible area still starts;
 *  0 where the band sits at the bottom (desktop) or there is none. A dock adds it to fitBounds' padTop. */
export function creditsBelowTopBar(app) {
  const r = globalThis.document?.querySelector?.(".map-credits")?.getBoundingClientRect?.();
  return r?.height && r.top < app.cam.h / 2 ? Math.round(r.height) : 0;
}

/** flyToMark's `fit` on a phone whose bottom sheet is open: the map shows only the strip between the credits band
 *  under the top bar and the lens legend that sits on the sheet, so pad both off app.visibleArea(). */
export function phoneCover(app, pad = 12) {
  const a = app.visibleArea();
  const r = globalThis.document?.getElementById?.("legend")?.getBoundingClientRect?.();
  const legend = r?.height && r.top < a.y1 && r.bottom > a.y0 ? Math.round(a.y1 - r.top) : 0;
  return { padTop: pad + creditsBelowTopBar(app), padBottom: pad + legend };
}
