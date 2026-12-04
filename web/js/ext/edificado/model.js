// The rules of «Cómo creció tu pueblo» that need no canvas (ext/edificado/index.js draws; tests/test_edificado_js.py
// runs this in node). edificado.json is described in docs/DATA_CONTRACTS.md (DECISIONS A377, E686-E688, E710-E712).
//
// Every year rule lives here and nowhere else: what stood by the end of a year (the cumulative footprint of the
// buildings standing today dated in it or before; the first year holds everything older), the year half of today's
// dated footprint stood, what was added in a year or a decade, and Spain's share.
import { approxPct } from "../../approx.js";
import { t } from "../../i18n.js";
import { fixed, int } from "../../format.js";

import { yearOf } from "../railHistory/model.js";

export { next, prev, yearOf } from "../railHistory/model.js";

export const MIN_DATED = 20; // fewer dated buildings in a hex and the half year is not said (a convention, E687)
const HA = 1e4; // m² in a hectare

/** A year from the URL within the data's span: an earlier one is the first year («1900 o antes» holds it), a later
 * one the last; null when it is no four-digit year. */
export function clampYear(v, P) {
  const y = yearOf(v);
  return y == null ? null : Math.min(P.to, Math.max(P.from, y));
}

/** The file in typed arrays: P.cum[r * P.n + k] the cumulative footprint of row r by the end of from + k (units of
 * unit_m2), P.cells[r] its hex, P.dated[r] its dated buildings; P.noData the hexes under the coverage rule; P.partial
 * hex → the dated share of a Gipuzkoa hex kept with its dated part only (E711); P.row the row of a hex. Rows end where the file trimmed their trailing zeros: the rest repeats the last cumulative. */
export function pack(doc) {
  const n = doc.to - doc.from + 1, rows = doc.cells, cum = new Float64Array(rows.length * n);
  const cells = new Int32Array(rows.length), dated = new Int32Array(rows.length), row = new Map();
  rows.forEach((r, i) => {
    cells[i] = r[0];
    dated[i] = r[1];
    row.set(r[0], i);
    let s = 0;
    for (let k = 0; k < n; k++) {
      s += r[2 + k] ?? 0;
      cum[i * n + k] = s;
    }
  });
  const partial = new Map(Object.entries(doc.partial ?? {}).map(([c, s]) => [+c, s]));
  return { doc, from: doc.from, to: doc.to, n, unit: doc.unit_m2, cum, cells, dated, row, noData: new Set(doc.no_data), partial };
}

/** A row's cumulative by the end of year y, in the file's units (0 before the first year, the last after it). */
const at = (P, i, y) => (y < P.from ? 0 : P.cum[i * P.n + (Math.min(P.to, y) - P.from)]);
const toHa = (P, units) => (units * P.unit) / HA;
/** Hectares a row had built by the end of year y. */
export const haAt = (P, i, y) => toHa(P, at(P, i, y));
/** Hectares a row has today (the last year). */
export const haNow = (P, i) => haAt(P, i, P.to);

/** The lens values of year y: hectares built by its end on each land hex with data, 0 on land with nothing built,
 * null at sea, abroad and on the no_data hexes (`owner`: world.json's, < 0 off land). */
export function valuesAt(P, y, owner) {
  const values = new Array(owner.length).fill(null);
  for (let c = 0; c < owner.length; c++) if (owner[c] >= 0 && !P.noData.has(c)) values[c] = 0;
  for (let i = 0; i < P.cells.length; i++) values[P.cells[i]] = haAt(P, i, y);
  return values;
}

/** The fixed domain of the year lens, the same in every year so the colours compare: from the 2nd percentile of the
 * hexes' hectares today (the map's p2 convention, as the density lens; a hex below it, and every hex in an early year
 * with less, takes the first colour) to the largest today. */
export function domain(P, low = 0.02) {
  const now = [];
  for (let i = 0; i < P.cells.length; i++) if (haNow(P, i) > 0) now.push(haNow(P, i));
  if (!now.length) return null;
  now.sort((a, b) => a - b);
  return [now[Math.floor(low * now.length)], now[now.length - 1]];
}

/** The first year by whose end half of a row's footprint today stood, or null for a hex with fewer than `min` dated
 * buildings; values over the land hexes as valuesAt (null where there is nothing to say). */
export function halfYear(P, owner, min = MIN_DATED) {
  const values = new Array(owner.length).fill(null);
  for (let i = 0; i < P.cells.length; i++) {
    if (P.dated[i] < min) continue;
    const half = at(P, i, P.to) / 2;
    for (let k = 0; k < P.n; k++) {
      if (P.cum[i * P.n + k] >= half) { values[P.cells[i]] = P.from + k; break; }
    }
  }
  return values;
}

/** The period a step shows around year y: the year itself, or its decade, within the data's span. */
export function period(P, y, step) {
  if (step === 1) return [y, y];
  const a = Math.floor(y / step) * step;
  return [Math.max(P.from, a), Math.min(P.to, a + step - 1)];
}

/** The k hexes that added the most hectares in the period of year y and the step: [{cell, ha}], most first; the
 * first year counts everything older. */
export function topAdded(P, y, step, k) {
  const [a, b] = period(P, y, step), out = [];
  for (let i = 0; i < P.cells.length; i++) {
    const units = at(P, i, b) - at(P, i, a - 1);
    if (units > 0) out.push({ cell: P.cells[i], ha: toHa(P, units) });
  }
  return out.sort((p, q) => q.ha - p.ha || p.cell - q.cell).slice(0, k);
}

/** Spain over the hexes with data: hectares by the end of y (residential and other), buildings dated by then, and the
 * share of today's footprint that stood. */
export function nationalAt(P, y) {
  const nat = P.doc.national, i = Math.min(P.to, Math.max(P.from, y)) - P.from;
  const sum = (xs, j) => xs.slice(0, j + 1).reduce((s, v) => s + v, 0);
  const res = sum(nat.res, i), other = sum(nat.other, i), total = sum(nat.res, P.n - 1) + sum(nat.other, P.n - 1);
  return { res, other, ha: res + other, n: sum(nat.n, i), share: total > 0 ? (res + other) / total : 0 };
}

const COMPASS = ["n", "ne", "e", "se", "s", "sw", "w", "nw"];
/** The names of a list's hexes, [{name, x, y}] in map km (y down): a name that appears more than once carries the
 * compass point of each hex seen from the mean of that name's hexes («Madrid (norte)»; game.dir.* are the words). */
export function namesApart(items) {
  const groups = new Map();
  for (const it of items) groups.set(it.name, [...(groups.get(it.name) || []), it]);
  return items.map((it) => {
    const g = groups.get(it.name);
    if (g.length < 2) return it.name;
    const east = it.x - g.reduce((s, o) => s + o.x, 0) / g.length, north = g.reduce((s, o) => s + o.y, 0) / g.length - it.y;
    if (!east && !north) return it.name;
    const dir = COMPASS[((Math.round(Math.atan2(east, north) / (Math.PI / 4)) % 8) + 8) % 8];
    return t("edificado.top.where", { name: it.name, dir: t(`game.dir.${dir}`) });
  });
}

// --- words ------------------------------------------------------------------------------------------------------
/** A year as the panel names it: the first one is «1900 o antes». */
export const yearLabel = (P, y) => (y <= P.from ? t("edificado.year.first", { year: P.from }) : String(y));

/** Hectares as the panel writes them: two decimals under 1, one under 10. */
export const haText = (ha) => t("edificado.ha", { ha: ha < 1 ? fixed(ha, 2) : ha < 10 ? fixed(ha, 1) : int(ha) });

/** The game-voice line of a year: one rounded share (approx.js, A129). */
export function summary(P, y, lang) {
  const { share } = nationalAt(P, y);
  if (y >= P.to) return t("edificado.summary.last", { year: y });
  if (!(share > 0)) return t("edificado.summary.none", { year: yearLabel(P, y) });
  return t(y <= P.from ? "edificado.summary.first" : "edificado.summary", { year: y, share: approxPct(share, lang) });
}

/** The tooltip line of a hex in year y (plain text), or null when the hex has nothing built today. */
export function hexTip(P, cell, y, name) {
  const i = P.row.get(cell);
  if (i == null) return null;
  const ha = haAt(P, i, y), now = haNow(P, i);
  if (!(ha > 0)) return null;
  return t("edificado.tip", { name, ha: haText(ha), year: yearLabel(P, y), pct: int((100 * ha) / now) }) + partialNote(P, cell);
}

/** A Gipuzkoa hex's note after its tooltip line: only the dated part of its footprint counts (E711). */
const partialNote = (P, cell) => (P.partial.has(cell) ? ` · ${t("edificado.partial", { pct: int(100 * P.partial.get(cell)) })}` : "");

/** The half lens's tooltip line: how many buildings carry a year and how much stands today. */
export function halfTip(P, cell) {
  const i = P.row.get(cell);
  if (i == null) return null;
  return t("edificado.half.tip", { n: P.dated[i], count: int(P.dated[i]), ha: haText(haNow(P, i)) }) + partialNote(P, cell);
}
