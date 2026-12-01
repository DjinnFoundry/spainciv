// The rules of the wildfires day-by-day lens, without the DOM (ext/incendios/index.js draws them;
// tests/test_incendios_js.py runs them in node). incendios_dia.json (pipeline/build/spain_incendios_dia.py) has the big
// fires, largest first; each has its local `days`, its `passes` in time order ({day, time, sat, n, frp}), its points
// (`x`, `y`, tenths of a km) in the order of the passes, a pass's points being the next `n`, and its `cells`
// ([cell, first day index, count]). A day is an index into a fire's `days`; the day on screen shows every point up to
// it. The default fire is the first (the largest) and the default day its last (the whole fire).

/** The value of every cell: the day (1 = the fire's first) on which the satellite first saw fire there, for the cells
 *  of every fire. The picked fire's cells are written last; those whose first day is after `day` (an index; null for
 *  its last) are left empty. Always a fresh array, so a switch replaces the lens's `values`. */
export function hexValues(doc, n, pick, day = null) {
  const out = new Array(n).fill(null);
  doc.fires.forEach((f, k) => {
    if (k !== pick) for (const [c, d] of f.cells) if (c < n) out[c] = d + 1;
  });
  const f = doc.fires[pick];
  if (f) {
    const upTo = day ?? f.days.length - 1;
    for (const [c, d] of f.cells) if (c < n) out[c] = d <= upTo ? d + 1 : null;
  }
  return out;
}

/** cell → the fires that have it ([index], largest first). */
export function cellFires(doc) {
  const out = new Map();
  doc.fires.forEach((f, k) => {
    for (const [c] of f.cells) (out.get(c) ?? out.set(c, []).get(c)).push(k);
  });
  return out;
}

/** A cell's figures in a fire: {first (day index), count}, or null. */
export function cellIn(fire, c) {
  const e = fire.cells.find((x) => x[0] === c);
  return e ? { first: e[1], count: e[2] } : null;
}

/** Points per day of a fire. */
export function perDay(fire) {
  const out = new Array(fire.days.length).fill(0);
  for (const p of fire.passes) out[p.day] += p.n;
  return out;
}

/** The points up to day `day` (an index) as a range of the point arrays: [0, end) are shown, [start, end) are that
 *  day's own. Points come in the order of the passes, and the passes in time order, so each day is one range. */
export function pointsUpTo(fire, day) {
  let j = 0, start = 0;
  for (const p of fire.passes) {
    if (p.day > day) break;
    if (p.day < day) start = j + p.n;
    j += p.n;
  }
  return { start: Math.min(start, j), end: j };
}

/** A day's figures: its points, its passes (with the index of each pass's first point), and the points up to it. */
export function dayStats(fire, day) {
  let j = 0, count = 0, cumulative = 0;
  const passes = [];
  for (const p of fire.passes) {
    if (p.day === day) {
      passes.push({ ...p, from: j });
      count += p.n;
    }
    if (p.day <= day) cumulative += p.n;
    j += p.n;
  }
  return { count, passes, cumulative };
}

/** The busiest day (index) of a fire; the earliest on a tie. */
export function busiestDay(fire) {
  const d = perDay(fire);
  return d.indexOf(Math.max(...d));
}

/** A link's fire (its EFFIS id) as an index, or null for an id the file does not have. */
export function parseFire(v, doc) {
  if (v == null || v === "") return null;
  const k = doc.fires.findIndex((f) => f.id === String(v));
  return k >= 0 ? k : null;
}

/** A link's day ("2022-06-17") as an index into the fire's days, or null for a day it does not have. */
export function parseDay(v, fire) {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null;
  const k = fire.days.indexOf(v);
  return k >= 0 ? k : null;
}

/** The hash values of a choice: null for each default (the largest fire, its last day). */
export function hashOf(doc, pick, day) {
  const f = doc.fires[pick];
  if (!f) return { fire: null, day: null };
  return { fire: pick === 0 ? null : f.id, day: day == null || day === f.days.length - 1 ? null : f.days[day] };
}

/** The parts of a fire's label: its name, the year and month EFFIS's start gives, its area (ha). */
export function fireLabel(fire) {
  const [y, m] = fire.effis_start.split("-").map(Number);
  return { name: fire.name, year: y, month: m, area: fire.area_ha };
}

/** "17-06-2022" from "2022-06-17". */
export const dmy = (iso) => iso.split("-").reverse().join("-");

/** The days play steps through: from the one after `from` to the last, or from the first when at the last. */
export function playOrder(fire, from) {
  const last = fire.days.length - 1, start = from >= last ? 0 : from + 1;
  return Array.from({ length: last - start + 1 }, (_, k) => start + k);
}

/** The day of each point (index into days), from the passes. */
export function pointDays(fire) {
  const out = new Uint16Array(fire.x.length);
  let j = 0;
  for (const p of fire.passes) {
    out.fill(p.day, j, j + p.n);
    j += p.n;
  }
  return out;
}
