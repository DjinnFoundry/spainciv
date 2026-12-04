// «El médico que viene» (DECISIONS A373-A375, E684): which straight lines to draw for a hex, from the walker's data
// (data/atencion_primaria.json) and the lens's tooltip labels (atencion_primaria_lineas.json). Pure, no DOM.
//
//   doc    {xy: [[x, y]], kind: [0 | 1 | 2 | null], to: [[k…] | null]}, aligned with the tooltip lines
//   labels per hex, the indices of its municipalities' lines (most residents first), or null
//
// A line runs from the capital of each consultorio-only municipality (kind 1) of the hex to the capital of each
// municipality of its zones with a centro de salud: the trip the doctor makes, in a straight line, never a road.

export const CONSULTORIO = 1;
export const MAX_LINKS = 12; // a hex with many villages draws at most this many lines

/** [[x1, y1, x2, y2], …] in map km for the hex `cell`, without duplicates, at most MAX_LINKS. */
export function links(doc, labels, cell) {
  const out = [];
  const ks = doc && labels && cell >= 0 ? labels[cell] : null;
  if (!ks) return out;
  const seen = new Set();
  for (const k of ks) {
    if (doc.kind[k] !== CONSULTORIO || !doc.to[k]) continue;
    for (const j of doc.to[k]) {
      const key = `${k}>${j}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push([...doc.xy[k], ...doc.xy[j]]);
      if (out.length >= MAX_LINKS) return out;
    }
  }
  return out;
}
