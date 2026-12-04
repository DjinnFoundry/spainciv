// The rules of the lens and panel «Accidentes con animales» (web/js/ext/choques/index.js) on choques_animales.json
// (pipeline/build/spain_choques.py, docs/DATA_CONTRACTS.md): one entry per DGT accident («crash» in the code), in columns. A filter is
// {sp, month, hour}, each null for all (sp: an index of doc.species; month 1-12; hour 0-23). Pure functions, tested in
// node (tests/test_choques_js.py).
import { t } from "../../i18n.js";
import { approx, approxPct } from "../../approx.js";

export const TOP_ROADS = 5; // the panel's list of roads
export const DOMAIN_PCT = 0.98; // the scale's top: this percentile of the hexes with a crash
export const ALL = Object.freeze({ sp: null, month: null, hour: null });

/** True when crash k passes the filter, leaving out the keys of `skip` (the strips count every value of their own). */
export function passes(doc, k, f, skip = "") {
  const c = doc.crashes;
  return (f.sp == null || c.sp[k] === f.sp) && (skip === "month" || f.month == null || c.month[k] === f.month)
    && (skip === "hour" || f.hour == null || c.hour[k] === f.hour);
}

/** Crashes of the filter per hex: 0 on every land hex of a published province, null on `out_cells` and off the land. */
export function cellValues(doc, owner, f) {
  const out = owner.map((o) => (o >= 0 ? 0 : null));
  for (const i of doc.out_cells) out[i] = null;
  const cells = doc.crashes.cell;
  for (let k = 0; k < cells.length; k++) if (cells[k] >= 0 && passes(doc, k, f)) out[cells[k]]++;
  return out;
}

/** The lens's scale (square root): [0, the DOMAIN_PCT percentile of the hexes above 0], at least [0, 2]. It starts at
 *  0, so a hex with none keeps the bottom colour to itself and a hex with one already rises off it. */
export function domain(values) {
  const v = values.filter((x) => x > 0).sort((a, b) => a - b);
  if (!v.length) return [0, 2];
  return [0, Math.max(2, v[Math.min(v.length - 1, Math.floor(DOMAIN_PCT * (v.length - 1)))])];
}

/** Every crash of the filter, placed or not, by month (12) and by hour (24), for Spain or province `prov` (an owner
 *  index); each strip ignores its own key, so its bars stay to click. */
export function strips(doc, f, prov = null) {
  const c = doc.crashes, months = new Array(12).fill(0), hours = new Array(24).fill(0);
  for (let k = 0; k < c.cell.length; k++) {
    if (prov != null && c.prov[k] !== prov) continue;
    if (passes(doc, k, f, "month")) months[c.month[k] - 1]++;
    if (passes(doc, k, f, "hour")) hours[c.hour[k]]++;
  }
  return { months, hours };
}

/** Crashes of the filter for Spain or `prov`: {total, placed, bySp: [n per species]}. */
export function totals(doc, f, prov = null) {
  const c = doc.crashes, bySp = doc.species.map(() => 0);
  let total = 0, placed = 0;
  for (let k = 0; k < c.cell.length; k++) {
    if ((prov != null && c.prov[k] !== prov) || !passes(doc, k, { ...f, sp: null })) continue;
    bySp[c.sp[k]]++;
    if (f.sp != null && c.sp[k] !== f.sp) continue;
    total++;
    if (c.cell[k] >= 0) placed++;
  }
  return { total, placed, bySp };
}

/** The roads with the most crashes of the filter, [{road, prov, n, cell}] (a road counts once per province; `cell` is
 *  its hex with the most), most first, then by name. Only roads with a crash on the map: the list flies to a place, and
 *  a road none of whose crashes could be placed is often a DGT code with no posts (OU-P-0000, C.S.D.). */
export function topRoads(doc, f, prov = null, n = TOP_ROADS) {
  const c = doc.crashes, by = new Map();
  for (let k = 0; k < c.cell.length; k++) {
    if (c.road[k] < 0 || (prov != null && c.prov[k] !== prov) || !passes(doc, k, f)) continue;
    const key = c.road[k] * 100 + c.prov[k];
    let e = by.get(key);
    if (!e) by.set(key, (e = { road: c.road[k], prov: c.prov[k], n: 0, cells: new Map() }));
    e.n++;
    if (c.cell[k] >= 0) e.cells.set(c.cell[k], (e.cells.get(c.cell[k]) || 0) + 1);
  }
  const best = (m) => [...m].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0]?.[0] ?? -1;
  return [...by.values()].filter((e) => e.cells.size).sort((a, b) => b.n - a.n || doc.roads[a.road].localeCompare(doc.roads[b.road]) || a.prov - b.prov)
    .slice(0, n).map((e) => ({ road: doc.roads[e.road], prov: e.prov, n: e.n, cell: best(e.cells) }));
}

/** What hex `cell` holds for the filter: {n, sp (index with the most, or null), road (name), from, to (its km)}. */
export function cellInfo(doc, cell, f) {
  const c = doc.crashes, sp = new Map(), roads = new Map();
  let n = 0;
  for (let k = 0; k < c.cell.length; k++) {
    if (c.cell[k] !== cell || !passes(doc, k, f)) continue;
    n++;
    sp.set(c.sp[k], (sp.get(c.sp[k]) || 0) + 1);
    if (c.road[k] < 0) continue;
    const r = roads.get(c.road[k]) || { n: 0, from: Infinity, to: -Infinity };
    r.n++;
    r.from = Math.min(r.from, c.km[k]);
    r.to = Math.max(r.to, c.km[k]);
    roads.set(c.road[k], r);
  }
  const top = (m, val) => [...m].sort((a, b) => val(b[1]) - val(a[1]) || a[0] - b[0])[0];
  const s = top(sp, (v) => v), r = top(roads, (v) => v.n);
  return { n, sp: s ? s[0] : null, road: r ? doc.roads[r[0]] : null, from: r?.[1].from, to: r?.[1].to };
}

/** Crashes of the filter left unplaced in province `prov`. */
export function unplaced(doc, f, prov) {
  const c = doc.crashes;
  let n = 0;
  for (let k = 0; k < c.cell.length; k++) if (c.prov[k] === prov && c.cell[k] < 0 && passes(doc, k, f)) n++;
  return n;
}

/** The filter a link names ({sp: "jabali", month: "11", hour: "20"}, strings, each optional), or null when a value
 *  is not one the file has (an animal without a button is not one). */
export function parseFilter(doc, raw) {
  const out = { ...ALL };
  if (raw.sp != null) {
    const k = doc.species.findIndex((s) => s.id === raw.sp && s.kind !== "unknown");
    if (k < 0) return null;
    out.sp = k;
  }
  for (const [key, lo, hi] of [["month", 1, 12], ["hour", 0, 23]]) {
    if (raw[key] == null) continue;
    if (!/^\d{1,2}$/.test(raw[key]) || +raw[key] < lo || +raw[key] > hi) return null;
    out[key] = +raw[key];
  }
  return out;
}

/** The link's values of a filter: strings, null for all. */
export const hashOf = (doc, f) => ({ sp: f.sp == null ? null : doc.species[f.sp].id, month: f.month == null ? null : String(f.month),
  hour: f.hour == null ? null : String(f.hour) });

const speciesWord = (doc, sp) => t(`choques.the.${doc.species[sp].id}`);

/** The hex's tooltip lines: the animal with the most crashes and the road with the most, with its km; for a hex with
 *  none, the crashes of its province the map could not place. */
export function tipLines(doc, cell, f, prov) {
  const info = cellInfo(doc, cell, f);
  if (!info.n) {
    const left = prov == null ? 0 : unplaced(doc, f, prov);
    return left ? [t(left === 1 ? "choques.tip.unplaced1" : "choques.tip.unplaced", { n: left })] : [];
  }
  const out = [];
  if (f.sp == null && info.sp != null) out.push(t("choques.tip.species", { animal: speciesWord(doc, info.sp) }));
  if (info.road) out.push(t(info.from === info.to ? "choques.tip.roadKm" : "choques.tip.road",
    { road: info.road, from: info.from, to: info.to }));
  return out;
}

/** " de noviembre a esa hora": the month and hour of the filter for a share line, so a share of November's crashes
 *  never reads as one of the year's; "" without them. */
function scope(f) {
  const parts = [];
  if (f.month != null) parts.push(t("choques.scope.month", { month: t(`choques.monthMid.${f.month}`) }));
  if (f.hour != null) parts.push(t("choques.scope.hour"));
  return parts.length ? ` ${parts.join(" ")}` : "";
}

/** The panel's lines for the filter in Spain or province `prov`, one rounded figure each (A128, A129): the animal with
 *  the most crashes (never the unidentified ones, which are no animal) or the picked animal's share, each naming the
 *  filter's month and hour; the month and the hour with the most. Patterns only, never why. */
export function lines(doc, f, prov, lang) {
  const all = totals(doc, { ...f, sp: null }, prov), sel = totals(doc, f, prov);
  if (!sel.total) return [t("choques.line.none")];
  const out = [], within = scope(f);
  if (f.sp == null) {
    const named = doc.species.map((s, k) => k).filter((k) => doc.species[k].kind !== "unknown");
    const k = named.reduce((a, b) => (all.bySp[b] > all.bySp[a] ? b : a));
    if (all.bySp[k]) out.push(t("choques.line.top", { scope: within, animal: speciesWord(doc, k), pct: approxPct(all.bySp[k] / all.total, lang) }));
  } else {
    out.push(t("choques.line.share", { scope: within, animal: speciesWord(doc, f.sp), pct: approxPct(sel.total / all.total, lang) }));
  }
  const { months, hours } = strips(doc, f, prov);
  if (f.month == null) {
    const m = months.indexOf(Math.max(...months));
    out.push(t("choques.line.month", { month: t(`choques.month.${m + 1}`), n: approx(months[m], lang) }));
  }
  if (f.hour == null) out.push(t("choques.line.hour", { time: `${hours.indexOf(Math.max(...hours))}:00` }));
  return out.map((s) => s.charAt(0).toUpperCase() + s.slice(1));
}
