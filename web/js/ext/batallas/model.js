// The battles lens's rules, without the DOM (ext/batallas/index.js draws them; tests/test_batallas_js.py runs them in
// node and pins them against the builder): the battles of batallas.json in typed arrays, the decade or century window
// of a year (pipeline/build/spain_batallas.py window, the great people's span() of precision 8 and 7), which battles
// fall in a window, the per-hex layer and the strip of battles per window. Years are astronomical (0 = 1 BC), as in
// the file; the year words come from the timeline's lifespan.js.
import { century, historical } from "../timeline/lifespan.js";

export const ALL = "todas"; // the step of every age (the others are 10 and 100 years)

/** The battles in typed arrays, in file order (date order: by first day, then sitelinks): from, to, cell. */
export function pack(battles) {
  const n = battles.length;
  const P = { n, from: new Int32Array(n), to: new Int32Array(n), cell: new Int32Array(n) };
  battles.forEach((b, k) => {
    P.from[k] = b.years[0];
    P.to[k] = b.years[1];
    P.cell[k] = b.cell;
  });
  return P;
}

/** The window of astronomical year y: [first, last] of its decade (step 10) or century (100) on historical
 *  numbering, as span() writes them (1800–1809; the 19th century is 1801–1900; 209–200 BC is [-208, -199]; 9–1 BC
 *  is [-8, 0] and AD 1–9 is [1, 9], as there is no year 0); the whole
 *  range for «todas». */
export function window(y, step, range = null) {
  if (step === ALL) return [range[0], range[1]];
  const { n, bc } = historical(y);
  let first, last;
  if (step === 10) {
    first = Math.floor(n / 10) * 10;
    last = first + 9;
    first = Math.max(1, first); // no year 0: 1–9 BC and AD 1–9 are nine-year decades
  } else {
    const { c } = century(y);
    first = (c - 1) * 100 + 1;
    last = c * 100;
  }
  const a = bc ? 1 - first : first, b = bc ? 1 - last : last;
  return [Math.min(a, b), Math.max(a, b)];
}

/** The windows of a step from the one holding range[0] to the one holding range[1], in time order. */
export function windows(step, range) {
  if (step === ALL) return [window(0, ALL, range)];
  const out = [];
  for (let w = window(range[0], step); w[0] <= range[1]; w = window(w[1] + 1, step)) out.push(w);
  return out;
}

/** keep(k) for layer: battle k overlaps window w. */
export const inWindow = (P, w) => (k) => P.from[k] <= w[1] && P.to[k] >= w[0];

/** The lens's per-hex data for the battles keep(k) keeps: `count` (battles per hex, null where there is none, so the
 *  map greys it), `labels` (their indices, in file order, so in date order) and `total`. `n` is the number of hexes. */
export function layer(P, n, keep) {
  const count = new Array(n).fill(null), labels = new Array(n).fill(null);
  let total = 0;
  for (let k = 0; k < P.n; k++) {
    if (!keep(k)) continue;
    const c = P.cell[k];
    count[c] = (count[c] || 0) + 1;
    (labels[c] ||= []).push(k);
    total++;
  }
  return { count, labels, total };
}

/** Battles in each window of the list (an event counts in every window it overlaps). */
export function strip(P, list) {
  return list.map((w) => {
    let n = 0;
    for (let k = 0; k < P.n; k++) if (P.from[k] <= w[1] && P.to[k] >= w[0]) n++;
    return n;
  });
}

/** The battles of a window, in file (date) order: their indices. */
export function list(P, w) {
  const out = [], keep = inWindow(P, w);
  for (let k = 0; k < P.n; k++) if (keep(k)) out.push(k);
  return out;
}

/** The index of the window holding year y in a list of windows (the nearest end when y is outside them). */
export function indexOf(list, y) {
  const i = list.findIndex((w) => w[0] <= y && y <= w[1]);
  if (i >= 0) return i;
  return y < list[0][0] ? 0 : list.length - 1;
}

/** The index of the window `d` steps (±1) from the one holding year y, or -1 past either end. A year outside the
 *  windows sits just before the first or just after the last, so «previous» from the 2020s is the last window. */
export function neighbour(list, y, d) {
  const at = list.findIndex((w) => w[0] <= y && y <= w[1]);
  const i = (at >= 0 ? at : y < list[0][0] ? -1 : list.length) + d;
  return i >= 0 && i < list.length ? i : -1;
}

/** The year a change of step keeps, from window w of step `step` around `year`: the window's middle, so the 1800s
 *  decade opens the 19th century and not the 18th; under «todas» (the whole range) the year kept from the window
 *  before it. */
export const keptYear = (year, step, w) => (step === ALL ? year : Math.floor((w[0] + w[1]) / 2));

/** A step from the URL: 10, 100 or «todas»; null for anything else. */
export const parseStep = (v) => (v === "10" ? 10 : v === "100" ? 100 : v === ALL ? ALL : null);
