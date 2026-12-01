// The chimneys' rules, without the DOM (web/js/ext/chimeneas/index.js draws them; tests/test_chimeneas_js.py tests
// them). A facility is a row of chimeneas.json: {code, name | null, sector: "1"…"9", activity, municipality, province,
// x, y, cell, r: {pollutant: [tonnes, "M" | "C" | "E"]}}; an unplaced complex has the same fields without x, y, cell.
import { trimmed } from "../../format.js";

export const POLLUTANTS = ["co2", "nox", "sox", "pm10", "nh3", "ch4"];
export const SECTORS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]; // E-PRTR sectors (Reg. (EC) 166/2006, Annex I)
export const ALL = "todos"; // the chip of every sector
// The mark's shape by sector group: energy, industry, waste, farming and food.
export const SHAPE = { 1: "square", 2: "triangle", 3: "triangle", 4: "triangle", 5: "diamond", 6: "triangle",
                       7: "circle", 8: "circle", 9: "triangle" };

/** The tonnes a facility declared of a pollutant, or null when it declared none. */
export const valueOf = (f, p) => f.r[p]?.[0] ?? null;

/** The facilities of a sector (ALL: every one) that declared the pollutant. */
export const shown = (facilities, sector, p) =>
  facilities.filter((f) => (sector === ALL || f.sector === sector) && valueOf(f, p) != null);

/** The lens values: on each hex, the sum of its facilities' tonnes (masses add up); null on a hex without one. */
export function hexValues(facilities, p, n) {
  const out = new Array(n).fill(null);
  for (const f of facilities) {
    const v = valueOf(f, p);
    if (v != null) out[f.cell] = (out[f.cell] ?? 0) + v;
  }
  return out;
}

/** cell → its facilities, largest first. */
export function byCell(facilities, p) {
  const out = new Map();
  for (const f of facilities) {
    if (valueOf(f, p) == null) continue;
    if (!out.has(f.cell)) out.set(f.cell, []);
    out.get(f.cell).push(f);
  }
  for (const list of out.values()) list.sort(largest(p));
  return out;
}

const largest = (p) => (a, b) => valueOf(b, p) - valueOf(a, p) || a.code - b.code;

/** A copy of the facilities, smallest first (the order the map draws them in, so the largest stays on top). */
export const ascending = (facilities, p) => [...facilities].sort((a, b) => -largest(p)(a, b));

/** The k largest emitters, then by code. */
export const top = (facilities, p, k = 10) => [...facilities].sort(largest(p)).slice(0, k);

/** A sector from the URL: ALL or "1"…"9", else null. */
export const parseSector = (v) => (v === ALL || SECTORS.includes(v) ? v : null);

/** The total and count of the pollutant in a list of complexes (placed and unplaced alike). */
export function total(facilities, p) {
  let t = 0, n = 0;
  for (const f of facilities) {
    const v = valueOf(f, p);
    if (v != null) [t, n] = [t + v, n + 1];
  }
  return { t, n };
}

/** Each sector's tonnes and share of the pollutant over all the complexes, largest first; sectors with none left out. */
export function sectorShares(facilities, p) {
  const all = total(facilities, p).t;
  return SECTORS.map((s) => ({ sector: s, ...total(facilities.filter((f) => f.sector === s), p) }))
    .filter((x) => x.n > 0).map((x) => ({ ...x, share: all > 0 ? x.t / all : 0 }))
    .sort((a, b) => b.t - a.t);
}

/** The size class of a mark, 0-3: the quarter of the lens's log domain the amount falls in (the ends take what lies
 *  beyond), so a mark's size follows its colour band. */
export function sizeClass(v, domain) {
  const k = Math.floor(4 * Math.log10(v / domain[0]) / Math.log10(domain[1] / domain[0]) + 1e-9);
  return Math.max(0, Math.min(3, k));
}

/** Tonnes as their size reads best: "< 1 g" (lessThanG), "100 g", "218 kg", "16,3 t", "8,24 kt", "2,52 Mt"; three
 *  significant figures, never "0". */
export function amountText(tonnes, lessThanG) {
  const x = +tonnes.toPrecision(3); // rounded first, so 0,9996 t reads "1 t", not "1000 kg"
  if (x < 1e-6) return lessThanG;
  const [v, unit] = x < 0.001 ? [x * 1e6, "g"] : x < 1 ? [x * 1000, "kg"] : x < 1e3 ? [x, "t"] : x < 1e6 ? [x / 1e3, "kt"] : [x / 1e6, "Mt"];
  const r = +v.toPrecision(3);
  return `${trimmed(r, r >= 100 ? 0 : r >= 10 ? 1 : 2)} ${unit}`;
}
