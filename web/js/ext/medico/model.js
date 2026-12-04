// «El médico que viene» (DECISIONS A373-A375, E684): which straight lines to draw for a hex, from the walker's data
// (data/atencion_primaria.json) and the lens's tooltip labels (atencion_primaria_lineas.json), and where the tooltip
// goes so it does not hide them. Pure, no DOM.
//
//   doc    {xy: [[x, y]], kind: [0 | 1 | 2 | null], to: [[k…] | null]}, aligned with the tooltip lines
//   labels per hex, the indices of its municipalities' lines (most residents first), or null
//
// A line runs from the capital of each consultorio-only municipality (kind 1) of the hex to the capital of each
// municipality of its zones with a centro de salud: the trip the doctor makes, in a straight line, never a road. A
// capital outside the hex (a large municipality's) starts the line at the hex's centre instead, so it leaves the hex
// the pointer is on.

export const CONSULTORIO = 1;
export const MAX_LINKS = 12; // a hex with many villages draws at most this many lines

/**
 * [[x1, y1, x2, y2], …] in map km for the hex `cell`, without duplicates, at most MAX_LINKS. `start(x, y)` gives where
 * a line from a capital at (x, y) begins (the hex's centre when the capital is outside it); by default the capital.
 */
export function links(doc, labels, cell, start = (x, y) => [x, y]) {
  const out = [];
  const ks = doc && labels && cell >= 0 ? labels[cell] : null;
  if (!ks) return out;
  const seen = new Set();
  for (const k of ks) {
    if (doc.kind[k] !== CONSULTORIO || !doc.to[k]) continue;
    const [x1, y1] = start(...doc.xy[k]);
    for (const j of doc.to[k]) {
      const line = [x1, y1, ...doc.xy[j]];
      const key = line.join();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(line);
      if (out.length >= MAX_LINKS) return out;
    }
  }
  return out;
}

// Where the shared tooltip may sit around the pointer, in order of preference: right-below (where ui/tooltip.js puts
// it), left-below, right-above, left-above.
const SIDES = [[1, 1], [-1, 1], [1, -1], [-1, -1]];
const SAMPLES = 8; // points per line, besides its end
const END_WEIGHT = 4; // the centro de salud's end counts as this many points

/**
 * The tooltip's [left, top] (css px) that hides the fewest of the `lines` (screen px, [x1, y1, x2, y2]) around the
 * pointer (px, py), with the same gap and screen margins as ui/tooltip.js: `tip` {w, h}, `view` {w, h}. The first
 * side wins a tie, so with nothing hidden the tooltip stays where the map puts it.
 */
export function placeTip(tip, px, py, lines, view, gap = 16) {
  const pts = [];
  for (const [x1, y1, x2, y2] of lines) {
    for (let s = 1; s < SAMPLES; s++) pts.push([x1 + ((x2 - x1) * s) / SAMPLES, y1 + ((y2 - y1) * s) / SAMPLES, 1]);
    pts.push([x2, y2, END_WEIGHT]);
  }
  let best = null;
  for (const [sx, sy] of SIDES) {
    const left = Math.max(4, Math.min(view.w - tip.w - 8, sx > 0 ? px + gap : px - gap - tip.w));
    const top = Math.max(4, Math.min(view.h - tip.h - 8, sy > 0 ? py + gap : py - gap - tip.h));
    let hidden = 0;
    for (const [x, y, w] of pts) if (x >= left && x <= left + tip.w && y >= top && y <= top + tip.h) hidden += w;
    if (!best || hidden < best.hidden) best = { left, top, hidden };
  }
  return [best.left, best.top];
}
