// The rules of «Cada 100 € del ayuntamiento» (index.js), without the DOM: the values of a slice per hex, a town hall's
// rows, the municipalities of a hex, the search over the map's municipalities and the link's keys. hacienda_cien.json
// and hacienda_cien_municipios.json are pipeline/build/spain_cien.py's (docs/DATA_CONTRACTS.md); the first has a row per
// land hex, `cells` = hex.js landCells(owner) (DECISIONS A467).
import { fixed, withCurrency } from "../../format.js";

export const SIDES = ["gasto", "ingreso"];
export const DEFAULT = "gasto.fiestas";
export const RESULTS = 8; // search results shown at most
export const TIP_TOWNS = 3; // municipalities of a hex the tooltip names at most

export const EXTREME = [-10, 100]; // a town hall's slice outside these euros of every 100 gets a warning under its list

/** Whether a town hall books nothing under programme 338: its festivities, if any, went under another programme. */
export const noFiestas = (town) => town.gasto.fiestas === 0;

/** "8,4 €" / "€8.4" / "−1,2 €" / "−€1.2": euros of every 100, `d` decimals, a negative with the minus sign before the
 *  currency (a word joiner keeps "−€" on one line); "–" without one. */
export function euros100(v, d = 1) {
  if (v == null || !Number.isFinite(v)) return "–";
  const body = withCurrency(fixed(Math.abs(v), d));
  if (!(v < 0) || !(Number(Math.abs(v).toFixed(d)) > 0)) return body;
  return `\u2212${/^\d/.test(body) ? "" : "\u2060"}${body}`;
}

/** A slice's note ("con pensiones … (21, 22)") as a sentence of its own: capital first, full stop. */
export const sentence = (note) => `${note[0].toUpperCase()}${note.slice(1)}.`;

/** A count to two significant figures: 5708 → 5700, 273 → 270, 64 → 64. For figures modelled by spreading, which
 *  an exact count would oversell. */
export const roughly = (n) => (n < 100 ? Math.round(n) : Number(n.toPrecision(2)));

/** Whether a town hall's side has a slice outside EXTREME: some slice went negative (refunds or cancellations above
 *  what was booked), which throws the rest off. */
export const extreme = (town, side) => Object.values(town[side]).some((v) => v != null && (v < EXTREME[0] || v > EXTREME[1]));

/** Whether a slice's codes start codes of another slice of its side, which it then leaves out (income article 1 without
 *  the IBI's 112-114 and the State's 10). */
export const nested = (doc, side, slice) => doc.sides[side].slices.some((o) => o !== slice
  && o.codes.some((c) => slice.codes.some((mine) => c !== mine && c.startsWith(mine))));

/** "gasto.fiestas" → {side, id} when the doc (or, without one, the shape) has that slice; else null. */
export function parseSlice(v, doc = null) {
  const m = /^(gasto|ingreso)\.([a-z_]+)$/.exec(String(v ?? ""));
  if (!m) return null;
  if (doc && !doc.sides[m[1]]?.slices.some((s) => s.id === m[2])) return null;
  return { side: m[1], id: m[2] };
}
export const sliceKey = ({ side, id }) => `${side}.${id}`;
export const sliceOf = (doc, { side, id }) => doc.sides[side].slices.find((s) => s.id === id) ?? null;

/** A slice's value per grid cell, in euros of every 100 (null off the land and without a liquidation). */
export function cellValues(doc, cells, { side, id }, size) {
  const out = new Array(size).fill(null);
  const vals = doc.hex[side][id];
  cells.forEach((c, k) => { if (vals[k] != null) out[c] = vals[k] / 10; });
  return out;
}

/** grid cell → its row in the file (its index in `cells`, the land hexes). */
export const cellIndex = (cells) => new Map(cells.map((c, k) => [c, k]));

/** hacienda_cien_municipios.json by county index: {county, gasto: {id: €}, ingreso, spending, income, residents}. */
export function municipalIndex(mdoc) {
  const cols = mdoc.columns;
  const out = new Map();
  for (const r of mdoc.rows) {
    const town = { gasto: {}, ingreso: {} };
    cols.forEach((c, j) => {
      const [side, id] = c.split(".");
      if (id) town[side][id] = r[j] == null ? null : r[j] / 100;
      else town[c] = r[j];
    });
    out.set(town.county, town);
  }
  return out;
}

/** The municipalities of a grid cell, most residents first: [{county, residents, town (null without a
 *  liquidation)}]; [] off the land. */
export function cellTowns(doc, index, towns, cell) {
  const k = index.get(cell);
  if (k == null) return [];
  return doc.parts[k].map(([county, residents]) => ({ county, residents, town: towns.get(county) ?? null }));
}

/** A town hall's rows of one side, largest first: {id, name, value, spain}. */
export function townRows(doc, town, side) {
  return doc.sides[side].slices.map((s) => ({ id: s.id, name: s.name, value: town[side][s.id], spain: doc.spain[side][s.id] }))
    .sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity));
}

/** Lower case without accents or punctuation: «Alcalá de Henares» and «alcala de henares» are the same name. */
export const normalize = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
  .replace(/[^a-z0-9ñ]+/g, " ").trim();

/** County indices whose name matches the query, at most `n`: those that start with it first, then those with a word
 *  that does, then the rest; within each, most residents first (`residents(k)`, when given), then alphabetically. */
export function search(counties, query, n = RESULTS, residents = () => 0) {
  const q = normalize(query);
  if (!q) return [];
  const hits = [];
  counties.forEach((c, k) => {
    const name = normalize(c.name);
    const at = name.startsWith(q) ? 0 : name.split(" ").some((w) => w.startsWith(q)) ? 1 : name.includes(q) ? 2 : -1;
    if (at >= 0) hits.push([at, -(residents(k) ?? 0), name, k]);
  });
  hits.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2].localeCompare(b[2]));
  return hits.slice(0, n).map((h) => h[3]);
}

/** The «ayto» key of a link: a municipality's INE code → its county index, or null. */
export function parseTown(v, counties) {
  if (!/^\d{5}$/.test(String(v ?? ""))) return null;
  const k = counties.findIndex((c) => c.geoid === v);
  return k >= 0 ? k : null;
}
