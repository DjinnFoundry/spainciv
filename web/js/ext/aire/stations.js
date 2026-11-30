// The air stations' rules, without the DOM (web/js/ext/aire/index.js draws them; tests/test_aire_js.py tests them).
// A station is a row of aire.json: {eoi, name, kind, province, x, y, cell, no2: {v, capture, method, v2019} | null,
// pm25: {…} | null, o3: {days, legal, legal_years, capture, method} | null}.

export const POLLUTANTS = ["no2", "pm25", "o3"];
export const FILTERS = ["todas", "fondo", "trafico", "industrial"]; // the type chips, "todas" (all) first
export const ISLANDS = new Set(["35", "38"]); // Las Palmas, Santa Cruz de Tenerife: drawn in the Canary inset

/** The station's figure for a pollutant (µg/m³; ozone: days over 120), or null when it does not measure it. */
export const valueOf = (s, p) => (p === "o3" ? s.o3?.days : s[p]?.v) ?? null;

/** The stations of a type filter ("todas": every one) that measure the pollutant. */
export const shown = (stations, filter, p) =>
  stations.filter((s) => (filter === "todas" || s.kind === filter) && valueOf(s, p) != null);

/** A copy of the stations, lowest value of the pollutant first (the order the map draws them in). */
export const ascending = (stations, p) => [...stations].sort((a, b) => valueOf(a, p) - valueOf(b, p));

/** A filter from the URL: one of FILTERS, else null. */
export const parseFilter = (v) => (FILTERS.includes(v) ? v : null);

/** The map's frame of a province: the Canaries are moved into an inset, so distances never cross between frames. */
export const frameOf = (province) => (ISLANDS.has(province) ? "canarias" : "peninsula");

/** The lens values: on each hex with stations, the highest of theirs (MITECO's worst-station rule); null elsewhere. */
export function hexValues(stations, p, n) {
  const out = new Array(n).fill(null);
  for (const s of stations) {
    const v = valueOf(s, p);
    if (v != null && (out[s.cell] == null || v > out[s.cell])) out[s.cell] = v;
  }
  return out;
}

/** cell → its stations, highest value first. */
export function byCell(stations, p) {
  const out = new Map();
  for (const s of stations) {
    if (valueOf(s, p) == null) continue;
    if (!out.has(s.cell)) out.set(s.cell, []);
    out.get(s.cell).push(s);
  }
  for (const list of out.values()) list.sort((a, b) => valueOf(b, p) - valueOf(a, p));
  return out;
}

/** The nearest station measuring the pollutant in the same frame, within maxKm of (x, y): {s, km} or null. */
export function nearest(stations, p, x, y, frame, maxKm) {
  let best = null;
  for (const s of stations) {
    if (valueOf(s, p) == null || frameOf(s.province) !== frame) continue;
    const km = Math.hypot(s.x - x, s.y - y);
    if (km <= maxKm && (!best || km < best.km)) best = { s, km };
  }
  return best;
}

/** How many times the WHO guideline a value is (null for ozone, which has no comparable guideline here). */
export const whoMultiple = (v, p, ref) => (ref.who[p] ? v / ref.who[p] : null);

export function median(xs) {
  if (!xs.length) return null;
  const a = [...xs].sort((x, y) => x - y), k = a.length >> 1;
  return a.length % 2 ? a[k] : (a[k - 1] + a[k]) / 2;
}

/** The panel's counts: NO2 and PM2.5 {n, who, eu2030, eu} (stations above each reference value); ozone {n, over,
 *  none} (above the EU's 25 days, with no day over 120). */
export function summary(stations, p, ref) {
  const vals = stations.map((s) => valueOf(s, p)).filter((v) => v != null);
  const above = (lim) => vals.filter((v) => v > lim).length;
  if (p === "o3") return { n: vals.length, over: above(ref.eu.o3_days), none: vals.filter((v) => v === 0).length };
  return { n: vals.length, who: above(ref.who[p]), eu2030: above(ref.eu2030[p]), eu: above(ref.eu[p]) };
}

/** Since the baseline year: the stations with a baseline value and at least minCapture % of data this year too,
 *  {n, before, after} (medians), or null for ozone or when none has both. */
export function change2019(stations, p, minCapture) {
  if (p === "o3") return null;
  const both = stations.filter((s) => s[p] && s[p].v2019 != null && (s[p].capture ?? 0) >= minCapture);
  if (!both.length) return null;
  return { n: both.length, before: median(both.map((s) => s[p].v2019)), after: median(both.map((s) => s[p].v)) };
}

/** The k highest stations, then by name. */
export const top = (stations, p, k = 10) =>
  [...stations].sort((a, b) => valueOf(b, p) - valueOf(a, p) || a.name.localeCompare(b.name)).slice(0, k);
