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
//
// The places on the map (index.js draws them as pills over the areas; DECISIONS A116, A117, E339, E340):
//   anchor       the hex of an area's footprint nearest the mean of its hex centres (the mean itself can fall between
//                two hexes or in the sea); ties go to the area's own hex, then to the lower cell; only the hexes the area
//                paints count (cellOwners: another area's own hex in its footprint is left out); none gives its own hex
//   badge rows   the whole tie groups ranked 1 to 10, never part of one; a group that would take the pills past MAX is
//                dropped and reported as cut (numbering 10 of 47 equal areas would single them out for no reason)
//   placement    greedy in rank order: a pill takes its anchor, or a spot of rings 1 to 4 around it, in steps of the
//                widest pill plus the gap, trying right, left, below, below-right, below-left, above-right, above-left
//                and above (a city's banner hangs above its hex); a pill wider than its area's footprint skips the
//                anchor, so its own colour stays in sight. It takes the first spot clear of the obstacles (the city
//                banners) and of the pills placed before it; with none, the spot that overlaps the obstacles least, then
//                the pills least. It reads offsets from the anchors only, so a pan moves the pills without moving them
//                apart
import { dollars, fixed, int, pct } from "../../format.js";
import { t } from "../../i18n.js";
import { formatDuration } from "../../ui/lenses.js";

export const WEIGHTS = [0, 1, 2, 3];
const TOKEN = /^([a-z]+)(-?)([1-3])$/;

/** The lenses whose values the criteria read at each area's cell (null without a file): criterionValues needs them in. */
export const criterionLenses = (doc) => (doc?.criteria ? [...new Set(doc.criteria.filter((c) => !c.values && !c.field).map((c) => c.lens))] : null);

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

/** Each area's anchor in world km, in mudarte.json's order: {x, y, cell}, or null for an area cities.json lacks;
 *  owners is cellOwners' map. */
export function anchors(doc, cities, grid, owners) {
  const byId = new Map(cities.map((c) => [c.id, c]));
  return doc.cities.map((id, k) => {
    const a = byId.get(id);
    if (!a) return null;
    const cells = (a.footprint ?? []).filter((c) => owners[c] === k);
    let best = a.cell;
    if (cells.length) {
      const mx = cells.reduce((s, c) => s + grid.cx(c), 0) / cells.length;
      const my = cells.reduce((s, c) => s + grid.cy(c), 0) / cells.length;
      const d2 = (c) => (grid.cx(c) - mx) ** 2 + (grid.cy(c) - my) ** 2;
      // Nearest first; equal distances (to a rounding) prefer the own hex, then the lower cell.
      const before = (c, b) => {
        const dc = d2(c), db = d2(b);
        if (Math.abs(dc - db) > 1e-9) return dc < db;
        return c === a.cell || (b !== a.cell && c < b);
      };
      best = cells.reduce((b, c) => (before(c, b) ? c : b));
    }
    return { x: grid.cx(best), y: grid.cy(best), cell: best };
  });
}

/** The rows that get a number on the map: {rows: a prefix of ranked, cut: null | {rank, n}}; see the header. */
export function badgeRows(ranked, top = 10, max = 15) {
  let end = 0;
  while (end < ranked.length && ranked[end].rank <= top) end++;
  if (end <= max) return { rows: ranked.slice(0, end), cut: null };
  // One drop is enough: what is left ranks below the dropped group, so it holds at most top − 1 rows.
  const rank = ranked[end - 1].rank;
  let start = end;
  while (start > 0 && ranked[start - 1].rank === rank) start--;
  return { rows: ranked.slice(0, start), cut: { rank, n: end - start } };
}

/** "=" before a shared place, as the panel and the pills write it. */
export const tiePrefix = (r) => (r.tied ? "=" : "");

/** A pill's text: "1", "=3", "10". */
export const badgeLabel = (r) => `${tiePrefix(r)}${r.rank}`;

const AROUND = [[1, 0], [-1, 0], [0, 1], [1, 1], [-1, 1], [1, -1], [-1, -1], [0, -1]];
const RINGS = 4;

/** Offsets of the pills off their anchors: items [{k, x, y, w, h, small}] in rank order (centres in px, relative to
 *  any origin; small: the pill is wider than its area) and obstacles [{x, y, w, h}] in the same frame → [{k, dx, dy}]
 *  in the same order; see the header. */
export function placeBadges(items, { gap = 3, obstacles = [] } = {}) {
  const sx = Math.max(0, ...items.map((i) => i.w)) + gap, sy = Math.max(0, ...items.map((i) => i.h)) + gap;
  const ring = [];
  for (let r = 1; r <= RINGS; r++) for (const [ux, uy] of AROUND) ring.push([ux * r * sx, uy * r * sy]);
  const placed = [];
  const overlap = (rects, x, y, w, h) => rects.reduce((s, p) => s
    + Math.max(0, (w + p.w) / 2 + gap - Math.abs(x - p.x)) * Math.max(0, (h + p.h) / 2 + gap - Math.abs(y - p.y)), 0);
  return items.map((it) => {
    let best = null, least = [Infinity, Infinity];
    for (const [dx, dy] of it.small ? ring : [[0, 0], ...ring]) {
      const x = it.x + dx, y = it.y + dy;
      const o = [overlap(obstacles, x, y, it.w, it.h), overlap(placed, x, y, it.w, it.h)];
      if (o[0] < least[0] || (o[0] === least[0] && o[1] < least[1])) { least = o; best = [dx, dy]; }
      if (!o[0] && !o[1]) break;
    }
    placed.push({ x: it.x + best[0], y: it.y + best[1], w: it.w, h: it.h });
    return { k: it.k, dx: best[0], dy: best[1] };
  });
}

/** The area under (x, y) among pills [{k, x, y, w, h}] (screen centres) grown by pad px, or -1; the first in rank
 *  order wins where two overlap. */
export function hitBadge(placed, x, y, pad = 0) {
  const p = placed.find((b) => Math.abs(x - b.x) <= b.w / 2 + pad && Math.abs(y - b.y) <= b.h / 2 + pad);
  return p ? p.k : -1;
}
