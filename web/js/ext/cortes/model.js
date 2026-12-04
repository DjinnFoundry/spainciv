// The rules of the power cuts lens on cortes.json (docs/DATA_CONTRACTS.md; pipeline/build/spain_cortes.py, DECISIONS
// A284, E584). No DOM, so tests/test_cortes_js.py runs it in node. A period is "mean" (the mean of doc.mean's years)
// or a year as a string; a zone is one of doc.zones' ids ("T" is the whole province). A row is doc.row's columns:
// [tiepi_h, programmed_h, own_h, force_h, third_h, transport_generation_h, niepi, mva, supplies].

export const MEAN = "mean";
export const ALL = "T";
export const RD = "RD", U = "U";
const CAUSE_COLS = [1, 2, 3, 4, 5]; // each cause's hours, in doc.causes' order
const UNPLANNED_COLS = [2, 3, 4, 5]; // RD 1955/2000 art. 106.3 counts only the unplanned cuts

/** Minutes of a figure in hours (the publisher's figures are hours; the page shows round(h × 60)). */
export const minutes = (h) => (h == null ? null : Math.round(h * 60));

/** The periods the picker offers: the mean, then the years from the newest. */
export const periods = (doc) => [MEAN, ...[...doc.years].reverse().map(String)];

/** A province's (or with code "ES", Spain's) row for a zone and a period, or null. */
export function rowOf(doc, code, zone, period) {
  const zones = code === "ES" ? doc.spain : doc.data[code];
  return zones?.[zone]?.[period] ?? null;
}

/** The unplanned hours of a row (null for no row). */
export const unplanned = (row) => (row ? UNPLANNED_COLS.reduce((a, k) => a + row[k], 0) : null);

/** Each hex's province code, or null off Spain's land: provinceOf(i) gives it (the map's owner → state). */
export const cellIndex = (n, provinceOf) => Array.from({ length: n }, (_, i) => provinceOf(i));

/** The lens's values: each hex its province's TIEPI in whole minutes for the zone and period, the same figure the
 *  panel and the tooltip give, null without a row (a province without that zone, or Ceuta in 2010). */
export function hexValues(doc, cells, zone, period) {
  const by = new Map();
  for (const code of Object.keys(doc.data)) by.set(code, minutes(rowOf(doc, code, zone, period)?.[0]));
  return cells.map((c) => (c == null ? null : by.get(c) ?? null));
}

/** The causes of a row as shares of their sum, largest first: [{id, name, share}], causes with no hours left out. */
export function causes(doc, row) {
  if (!row) return [];
  const total = CAUSE_COLS.reduce((a, k) => a + row[k], 0);
  if (!(total > 0)) return [];
  return doc.causes.map((c, k) => ({ id: c.id, name: c.name, share: row[CAUSE_COLS[k]] / total }))
    .filter((c) => c.share > 0).sort((a, b) => b.share - a.share);
}

/** The provinces with a row for the zone and period, by TIEPI: {top, bottom}, each `n` [{code, h}] (top the highest
 *  first, bottom the lowest first). */
export function ranks(doc, zone, period, n = 5) {
  const rows = Object.keys(doc.data).map((code) => ({ code, h: rowOf(doc, code, zone, period)?.[0] }))
    .filter((r) => r.h != null).sort((a, b) => b.h - a.h || a.code.localeCompare(b.code));
  return { top: rows.slice(0, n), bottom: rows.slice(-n).reverse() };
}

/** The top of a zone's colour scale in minutes (doc.zones' scale_max_min: its legal reference, or for all zones a
 *  convention of the map; E584). */
export const scaleOf = (doc, zone) => doc.zones.find((z) => z.id === zone)?.scale_max_min ?? null;

/** The legal reference of a zone in hours (doc.zones' limit_h), null for the whole province. */
export const limitOf = (doc, zone) => doc.zones.find((z) => z.id === zone)?.limit_h ?? null;

/** How many provinces' pooled unplanned TIEPI in the zone and period is above the zone's legal reference (null for a
 *  zone without one). Pooled: all the province's distributors together, so it says nothing of any one of them. */
export function overLimit(doc, zone, period) {
  const limit = limitOf(doc, zone);
  if (limit == null) return null;
  return Object.keys(doc.data).filter((code) => unplanned(rowOf(doc, code, zone, period)) > limit).length;
}

/** Spain's rural dispersa TIEPI over its urban one in the period (the national file's rows), or null. */
export function ratio(doc, period) {
  const rd = rowOf(doc, "ES", RD, period)?.[0], u = rowOf(doc, "ES", U, period)?.[0];
  return rd != null && u > 0 ? rd / u : null;
}

/** The hexes of a province, for a flight. */
export function cellsOf(cells, code) {
  const out = [];
  cells.forEach((c, i) => { if (c === code) out.push(i); });
  return out;
}

/** A period from a link ("mean" or a year the file has), else null. */
export const parsePeriod = (doc, v) => (v != null && periods(doc).includes(String(v)) ? String(v) : null);

/** A zone from a link, else null. */
export const parseZone = (doc, v) => (doc.zones.some((z) => z.id === v) ? v : null);
