// The rules of the wildfires day-by-day lens, without the DOM (ext/incendios/index.js draws them;
// tests/test_incendios_js.py runs them in node). incendios_dia.json (pipeline/build/spain_incendios_dia.py) has the big
// fires, largest first; each has its local `days`, its `passes` in time order ({day, time, sat, n, frp}), its points
// (`x`, `y`, tenths of a km) in the order of the passes, a pass's points being the next `n`, and its `cells`
// ([cell, first day index, count]). A day is an index into a fire's `days`; the day on screen shows every point up to
// it. null is the whole fire, with no day of its own. The default fire is the first (the largest), shown whole.

/** Who a cell's colour and tooltip describe, the same rule for both: the picked fire once it has reached the cell by
 *  `day` (null: the whole fire); otherwise the largest other fire that has it; otherwise the picked fire, marked
 *  `later` (it reaches the cell after the day on screen). {k (fire index), first (day index), count, later}, or null
 *  for a cell no big fire has. `byCell` is cellFires(doc). */
export function ownerOf(doc, byCell, c, pick, day = null) {
  const ks = byCell.get(c);
  if (!ks) return null;
  const mine = ks.includes(pick) ? cellIn(doc.fires[pick], c) : null;
  if (mine && (day == null || mine.first <= day)) return { k: pick, ...mine, later: false };
  const other = ks.find((k) => k !== pick);
  if (other != null) return { k: other, ...cellIn(doc.fires[other], c), later: false };
  return { k: pick, ...mine, later: true };
}

/** The value of every cell: the day (1 = its fire's first) on which the satellite first saw fire there, in the fire
 *  ownerOf() gives; empty where that is the picked fire later than `day`. Always a fresh array, so a switch replaces
 *  the lens's `values`. */
export function hexValues(doc, n, pick, day = null, byCell = cellFires(doc)) {
  const out = new Array(n).fill(null);
  for (const c of byCell.keys()) {
    if (c >= n) continue;
    const o = ownerOf(doc, byCell, c, pick, day);
    out[c] = o.later ? null : o.first + 1;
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
 *  day's own. Points come in the order of the passes, and the passes in time order, so each day is one range. The
 *  whole fire (null) shows every point and has none of its own. */
export function pointsUpTo(fire, day) {
  if (day == null) return { start: fire.x.length, end: fire.x.length };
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

/** The hash values of a choice: null for each default (the largest fire, the whole fire). */
export function hashOf(doc, pick, day) {
  const f = doc.fires[pick];
  if (!f) return { fire: null, day: null };
  return { fire: pick === 0 ? null : f.id, day: day == null ? null : f.days[day] ?? null };
}

/** The parts of a fire's label: its name, the year and month EFFIS's start gives, its area (ha). */
export function fireLabel(fire) {
  const [y, m] = fire.effis_start.split("-").map(Number);
  return { name: fire.name, year: y, month: m, area: fire.area_ha };
}

/** The days play steps through: from the one after `from` to the last, or from the first when at the last or on the
 *  whole fire (null). */
export function playOrder(fire, from) {
  const last = fire.days.length - 1, start = from == null || from >= last ? 0 : from + 1;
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
