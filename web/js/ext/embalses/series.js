// The weekly series of embalses.json and embalses_semanas.json (docs/DATA_CONTRACTS.md): weeks, percentages and
// rings. No DOM, so tests/test_embalses_js.py runs it in node. A week is an index into `dates` (every Boletín Tuesday,
// ascending). A basin's figure for a week is Σ water stored ÷ Σ capacity of its reservoirs that reported that week,
// as the pipeline summed them; Spain's is the same sum over the basins.

// The week of a URL value and the same week another year are shared with the COVID-19 panel (../week.js).
export { isoDay, parseWeek, sameWeekIn, sameWeekNextYear } from "../week.js";

/** embalses_semanas.json's `changes` (per reservoir, each report less its previous one, the first as it is, null where
 *  it did not report) back as the weekly matrix the panel reads: [hm³ | null per reservoir] per week. */
export function weekRows(changes) {
  const rows = Array.from({ length: changes[0]?.length ?? 0 }, () => new Array(changes.length).fill(null));
  changes.forEach((ch, k) => {
    let prev = null;
    ch.forEach((d, i) => {
      if (d == null) return;
      prev = prev == null ? d : prev + d;
      rows[i][k] = prev;
    });
  });
  return rows;
}

/** A share 0–1, or null where nothing reported (or the capacity is 0). */
const share = (a, c) => (a == null || !c ? null : a / c);

/** A basin's fill in week i (0–1), or null. */
export const basinPct = (b, i) => share(b.actual[i], b.capacity[i]);

/** Spain's (the Boletín's peninsula) total in week i: {actual, capacity, pct}. */
export function national(basins, i) {
  let actual = 0, capacity = 0;
  for (const b of basins) {
    if (b.actual[i] == null) continue;
    actual += b.actual[i];
    capacity += b.capacity[i];
  }
  return { actual, capacity, pct: share(actual, capacity) };
}

/** The weeks of the series' lowest and highest national fill: {min, max} (the first such week on a tie). */
export function extremes(basins) {
  const n = basins[0]?.actual.length ?? 0;
  let min = null, max = null, lo = Infinity, hi = -Infinity;
  for (let i = 0; i < n; i++) {
    const p = national(basins, i).pct;
    if (p == null) continue;
    if (p < lo) { lo = p; min = i; }
    if (p > hi) { hi = p; max = i; }
  }
  return { min, max };
}

/** The lens values of week i on a grid of n hexes: each basin's fill on its hexes, null elsewhere. */
export function hexValues(basins, i, n) {
  const out = new Array(n).fill(null);
  for (const b of basins) {
    const p = basinPct(b, i);
    for (const c of b.cells) out[c] = p;
  }
  return out;
}

/** A ring's arc: {frac} of the full circle (capped at 1) and {over} when the Boletín gives more than the capacity;
 *  null without both numbers. */
export function ringArc(actual, capacity) {
  if (actual == null || !capacity) return null;
  return { frac: Math.min(1, Math.max(0, actual / capacity)), over: actual > capacity };
}

/** A ring's radius in css px from the reservoir's capacity (hm³): 3·√(capacity / 50), between 3 and 14. */
export const ringRadius = (capacity) => Math.max(3, Math.min(14, 3 * Math.sqrt(Math.max(0, capacity) / 50)));

/** Map scale (css px per km) from which the rings have their full ringRadius; zoomed further out they shrink with
 *  the map, and below RING_MIN_PX they are not drawn, so the country view shows the large reservoirs and the basins
 *  (a drawing convention). */
export const RING_FULL_SCALE = 1;
export const RING_MIN_PX = 2.5;

/** The radius in css px of a ring of ringRadius r at map scale s, or null when it is too small to draw. */
export function ringPx(r, s) {
  const px = r * Math.min(1, s / RING_FULL_SCALE);
  return px >= RING_MIN_PX ? px : null;
}

/** The index of the reservoir with this name (as embalses.json writes it), or null. */
export function findReservoir(reservoirs, name) {
  const k = reservoirs.findIndex((r) => r.name === name);
  return k < 0 ? null : k;
}

/** The capacity in force in week i from a reservoir's runs [[from week, hm³], …] (null before the first). */
export function capacityAt(runs, i) {
  let cap = null;
  for (const [from, v] of runs) {
    if (from > i) break;
    cap = v;
  }
  return cap;
}

/** Basin indices from the driest in week i to the fullest; basins without a figure go last, in file order. */
export function basinsByDryness(basins, i) {
  return basins.map((b, k) => [k, basinPct(b, i)])
    .sort((a, b) => (a[1] == null) - (b[1] == null) || (a[1] ?? 0) - (b[1] ?? 0) || a[0] - b[0])
    .map(([k]) => k);
}

/** The reservoirs reporting in week i: [{k, actual, capacity}] from the weekly matrix, or, without it, from each
 *  reservoir's last report when i is the latest week (null when the matrix is needed and missing). */
export function reporting(reservoirs, weeks, i, latest) {
  const out = [];
  if (weeks) {
    const row = weeks.actual[i];
    for (let k = 0; k < reservoirs.length; k++) {
      if (row[k] != null) out.push({ k, actual: row[k], capacity: capacityAt(weeks.capacity[k], i) });
    }
    return out;
  }
  if (i !== latest) return null;
  reservoirs.forEach((r, k) => {
    if (r.last === latest && r.actual != null) out.push({ k, actual: r.actual, capacity: r.capacity });
  });
  return out;
}
