// The rules of «¿Dónde te mudarías?» without the DOM (ext/mudarte/index.js draws them; tests/test_mudarte_js.py runs
// them in node). mudarte.json (pipeline/build/spain_mudarte.py) lists the criteria; each names where its 86 values
// are: a field of cities.json, a lens of lenses.json at the area's hex, or its own list.
//
//   percentile   among the areas with a value: (areas worse + ½ × the others tied) ÷ (N − 1), in the direction chosen;
//                with null_rank "high" (the train) a null counts as more than any value, every null tied
//   score        round(100 × Σ weight × percentile ÷ Σ weight) over the chosen criteria (weights 1 to 3); an area with
//                a null in a chosen criterion without null_rank has no score and is listed apart
//   rank         1 + the areas with a higher score; equal scores share it and keep cities.json's order (population)
//   link         mudarte=alquiler-3.invierno2: one token per chosen criterion, its id, "-" for "less" (none for "more")
//                and its weight; in the file's order
import { dollars, fixed, int, pct } from "../../format.js";
import { t } from "../../i18n.js";
import { formatDuration } from "../../ui/lenses.js";

export const WEIGHTS = [0, 1, 2, 3];
const TOKEN = /^([a-z]+)(-?)([1-3])$/;

/** id → the 86 values of each criterion, in mudarte.json's city order (null where an area has none). */
export function criterionValues(doc, cities, lensById) {
  const byId = new Map(cities.map((c) => [c.id, c]));
  const areas = doc.cities.map((id) => byId.get(id));
  const out = new Map();
  for (const c of doc.criteria) {
    let vals;
    if (c.values) vals = c.values;
    else if (c.field) vals = areas.map((a) => a?.[c.field] ?? null);
    else {
      const lens = lensById.get(c.lens);
      vals = areas.map((a) => (a && lens?.values ? lens.values[a.cell] ?? null : null));
    }
    out.set(c.id, vals.map((v) => (Number.isFinite(v) ? v : null)));
  }
  return out;
}

/** Each value's percentile (0 to 1) among the values in direction `dir` ("more": higher is better); null for a null
 *  unless nullRank is "high", where it is above every value. */
export function percentiles(vals, dir, nullRank) {
  const key = vals.map((v) => (v == null ? (nullRank === "high" ? Infinity : null) : v));
  const held = key.filter((k) => k != null).sort((a, b) => a - b);
  const n = held.length;
  const below = (k) => { // values strictly lower than k
    let lo = 0, hi = n;
    while (lo < hi) { const m = (lo + hi) >> 1; if (held[m] < k) lo = m + 1; else hi = m; }
    return lo;
  };
  const upTo = (k) => {
    let lo = 0, hi = n;
    while (lo < hi) { const m = (lo + hi) >> 1; if (held[m] <= k) lo = m + 1; else hi = m; }
    return lo;
  };
  return key.map((k) => {
    if (k == null) return null;
    if (n < 2) return 1;
    const lower = below(k), same = upTo(k) - lower, higher = n - lower - same;
    const worse = dir === "less" ? higher : lower;
    return (worse + 0.5 * (same - 1)) / (n - 1);
  });
}

/** The chosen criteria in the file's order: [{id, dir, w}] for each with a weight of 1 to 3. */
export const chosen = (doc, choice) => doc.criteria.filter((c) => choice[c.id]?.w > 0)
  .map((c) => ({ id: c.id, dir: choice[c.id].dir ?? c.dir, w: choice[c.id].w }));

/** {score: [0-100 | null] per area, p: id → percentiles, missing: [ids of the chosen criteria an area lacks]}. */
export function scores(doc, values, choice) {
  const picks = chosen(doc, choice), n = doc.cities.length;
  const byId = new Map(doc.criteria.map((c) => [c.id, c]));
  const p = new Map(picks.map((c) => [c.id, percentiles(values.get(c.id), c.dir, byId.get(c.id).null_rank)]));
  const missing = Array.from({ length: n }, (_, k) => picks.filter((c) => p.get(c.id)[k] == null).map((c) => c.id));
  const total = picks.reduce((s, c) => s + c.w, 0);
  const score = missing.map((m, k) => (!picks.length || m.length ? null
    : Math.round(100 * picks.reduce((s, c) => s + c.w * p.get(c.id)[k], 0) / total)));
  return { score, p, missing };
}

/** The areas with a score, best first: [{k, score, rank, tied}]; ties keep the file's order (population). */
export function ranking(score) {
  const rows = score.map((s, k) => ({ k, score: s })).filter((r) => r.score != null);
  rows.sort((a, b) => b.score - a.score || a.k - b.k);
  const count = new Map();
  for (const r of rows) count.set(r.score, (count.get(r.score) ?? 0) + 1);
  let higher = 0;
  return rows.map((r, i) => {
    if (i && rows[i - 1].score !== r.score) higher = i;
    return { ...r, rank: higher + 1, tied: count.get(r.score) > 1 };
  });
}

/** A link's choice: {id: {dir, w}}; unknown ids, bad tokens and a repeated id (after its first) are left out. */
export function parseChoice(str, doc) {
  const known = new Set(doc.criteria.map((c) => c.id)), out = {};
  for (const tok of String(str ?? "").split(".")) {
    const m = TOKEN.exec(tok);
    if (!m || !known.has(m[1]) || out[m[1]]) continue;
    out[m[1]] = { dir: m[2] ? "less" : "more", w: +m[3] };
  }
  return out;
}

/** The link of a choice in the file's order, or null when nothing is chosen. */
export function formatChoice(choice, doc) {
  const s = chosen(doc, choice).map((c) => `${c.id}${c.dir === "less" ? "-" : ""}${c.w}`).join(".");
  return s || null;
}

/** cell → the area (index in the file) that paints it, -1 for none: every footprint, then each area's own hex over
 *  them (an area's hex can sit in a bigger neighbour's footprint). */
export function cellOwners(doc, cities, n) {
  const byId = new Map(cities.map((c) => [c.id, c]));
  const areas = doc.cities.map((id) => byId.get(id));
  const out = new Int32Array(n).fill(-1);
  areas.forEach((a, k) => { for (const c of a?.footprint ?? []) out[c] = k; });
  areas.forEach((a, k) => { if (a && a.cell >= 0) out[a.cell] = k; });
  return out;
}

/** The lens's values: each painted hex takes its area's score (null without one). Always a fresh array. */
export function lensValues(n, owners, score) {
  const out = new Array(n).fill(null);
  for (let c = 0; c < n; c++) if (owners[c] >= 0) out[c] = score?.[owners[c]] ?? null;
  return out;
}

/** A criterion's value as the panel writes it: "823 €/mes", "1 h 21 min", "9,7 °C", "42,8 %", "43,0 años". */
export function formatValue(c, v) {
  if (v == null) return "–";
  switch (c.format) {
    case "eur": return dollars(v) + (c.per ? "/" + c.per : "");
    case "pct": return pct(v, c.decimals ?? 1);
    case "duration": return formatDuration(v);
    case "years": return t("core.lens.years", { n: fixed(v, c.decimals ?? 1) });
    case "float": return `${fixed(v, c.decimals ?? 1)} ${c.unit}`;
    default: return `${int(v)} ${Math.round(v) === 1 && c.unit_one ? c.unit_one : c.unit}`;
  }
}
