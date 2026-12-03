// The wheat silos lens's rules, without the DOM (ext/silos/index.js draws them; tests/test_silos_js.py runs them in
// node against silos.json): the units in typed arrays, the kind filter, the per-hex count of the units in service up
// to a year, the strip of units put in service per year, and the URL's values. The file's units are in year order
// (pipeline/build/spain_silos.py), so the units up to a year are a prefix of them.

export const KINDS = ["todos", "silos", "graneros"]; // the chips; "silos" holds the castles fitted out as stores too
export const DEFAULT_KIND = "todos";
const CODE = { s: 0, g: 1, z: 2 };

/** The units of silos.json in typed arrays, in file order: year, cell, kind (0 silo, 1 granary, 2 castle). */
export function pack(units) {
  const n = units.qid.length;
  const P = { n, year: new Int16Array(n), cell: new Int32Array(n), kind: new Uint8Array(n) };
  for (let k = 0; k < n; k++) {
    P.year[k] = units.year[k];
    P.cell[k] = units.cell[k];
    P.kind[k] = CODE[units.kind[k]];
  }
  return P;
}

/** keep(k): unit k is of the chip's kind. */
export function ofKind(P, kind) {
  if (kind === "silos") return (k) => P.kind[k] !== 1;
  if (kind === "graneros") return (k) => P.kind[k] === 1;
  return () => true;
}

/** The lens's per-hex data for the units of `kind` in service by the end of `year`: `count` (units per hex, null where
 *  there is none, so the map greys it), `labels` (their indices, in year order) and `total`. `nCells` is the number
 *  of hexes. */
export function layer(P, nCells, year, kind = DEFAULT_KIND) {
  const count = new Array(nCells).fill(null), labels = new Array(nCells).fill(null), keep = ofKind(P, kind);
  let total = 0;
  for (let k = 0; k < P.n && P.year[k] <= year; k++) {
    if (!keep(k)) continue;
    const c = P.cell[k];
    count[c] = (count[c] || 0) + 1;
    (labels[c] ||= []).push(k);
    total++;
  }
  return { count, labels, total };
}

/** Units put in service in each year of [from, to], as two rows {silos, graneros} (the file's by_year). */
export function strip(byYear, [from, to]) {
  const row = (m) => Array.from({ length: to - from + 1 }, (_, i) => m?.[from + i] || 0);
  return { silos: row(byYear.silos), graneros: row(byYear.graneros) };
}

/** The units put in service in `year` of `kind`, in file order: their indices. */
export function ofYear(P, year, kind = DEFAULT_KIND) {
  const keep = ofKind(P, kind), out = [];
  for (let k = 0; k < P.n; k++) if (P.year[k] === year && keep(k)) out.push(k);
  return out;
}

/** Units per decade from the file's by_year ({"1950": n, …}, both kinds), oldest first. */
export function decades(byYear) {
  const out = new Map();
  for (const m of [byYear.silos, byYear.graneros]) {
    for (const [y, n] of Object.entries(m || {})) {
      const d = Math.floor(+y / 10) * 10;
      out.set(d, (out.get(d) || 0) + n);
    }
  }
  return [...out.entries()].sort((a, b) => a[0] - b[0]);
}

/** A year from the URL inside [from, to], or null. */
export function parseYear(v, [from, to]) {
  if (!/^\d{4}$/.test(String(v ?? ""))) return null;
  const y = +v;
  return y >= from && y <= to ? y : null;
}

/** A kind from the URL, or null. */
export const parseKind = (v) => (KINDS.includes(v) ? v : null);

/** What FEGA says of a unit: null, {owned, tonnes, silos} or {sold, years, group}; `group` is the number of units a
 *  sale's row names when it names several (which one each deed sold is not known), else 0. */
export function fegaOf(mark) {
  if (!mark) return null;
  return mark.s === "owned" ? { owned: true, tonnes: mark.t, silos: mark.n } : { sold: true, years: mark.y, group: mark.g || 0 };
}
