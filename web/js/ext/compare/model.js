// The comparative legend's arithmetic, without the DOM (runs in node; tests/test_compare_js.py): where a hex's value
// ranks among the land hexes or their residents, a category's share, and which words name Spain's figure.

const SAME_SHOWN = 0.1; // "(un 30 % tiene lo mismo)" from this share up: count lenses are full of zeros

const sortCache = new WeakMap(); // lens values → Map(weights | "hex" → sorted)

/**
 * The land hexes' values of a lens in order, with the running weight before each: {vals, cum, total}. cum[k] is the
 * weight of vals[0..k-1] (each hex 1, or weights[cell]). Cached by the values array and the weights, so a lens whose
 * values are replaced (the fiesta calendar's month) is sorted again.
 */
export function sortedFor(lens, owner, weights = null) {
  let byWeights = sortCache.get(lens.values);
  if (!byWeights) sortCache.set(lens.values, (byWeights = new Map()));
  const key = weights || "hex";
  const hit = byWeights.get(key);
  if (hit) return hit;
  const pairs = [];
  for (let i = 0; i < lens.values.length; i++) {
    const v = lens.values[i];
    if (v == null || owner[i] < 0 || !Number.isFinite(v)) continue;
    const w = weights ? weights[i] || 0 : 1;
    pairs.push([v, w]);
  }
  pairs.sort((a, b) => a[0] - b[0]);
  const vals = new Float64Array(pairs.length), cum = new Float64Array(pairs.length + 1);
  pairs.forEach(([v, w], k) => {
    vals[k] = v;
    cum[k + 1] = cum[k] + w;
  });
  const out = { vals, cum, total: cum[pairs.length] };
  byWeights.set(key, out);
  return out;
}

// The first index whose value is >= v (strict: > v).
function bound(vals, v, strict) {
  let lo = 0, hi = vals.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (strict ? vals[mid] <= v : vals[mid] < v) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/** The share of the weight strictly below v, and the share at exactly v: {below, same}, each 0..1. */
export function rankOf(sorted, v) {
  if (!sorted.total) return { below: 0, same: 0 };
  const lo = bound(sorted.vals, v, false), hi = bound(sorted.vals, v, true);
  return { below: sorted.cum[lo] / sorted.total, same: (sorted.cum[hi] - sorted.cum[lo]) / sorted.total };
}

/** The share of the land hexes (or of their weight) whose category is k. Hexes without a category count in the whole:
 *  "12 % de los hexágonos" means of all of them, not of those the lens colours (the month's fiestas leave most blank). */
export function weightedShare(lens, owner, weights, k) {
  let part = 0, all = 0;
  for (let i = 0; i < lens.values.length; i++) {
    if (owner[i] < 0) continue;
    const v = lens.values[i];
    const w = weights ? weights[i] || 0 : 1;
    all += w;
    if (v != null && Math.round(v) === k) part += w;
  }
  return all ? part / all : 0;
}

/** The i18n key that says how Spain's figure was arrived at, or null when it is the source's own (basis "source"). */
export function basisKey(lens) {
  const basis = lens?.national_basis ?? "source";
  return basis === "residents" ? "compare.basis.residents" : basis === "hexes" ? "compare.basis.hexes" : null;
}

/**
 * What the caption says, as i18n keys and their numbers (index.js writes them with t() and the lens's formats):
 *   here:   null (no hex hovered or off land) | {noData: true} | {v, below, same|null} for a continuous lens
 *           | {k, share, sharePeople|null} for a categorical one
 *   nation: null (no figure) | {v, basisKey}
 * `rank` is rankOf's for the hovered value; `same` is shown only from SAME_SHOWN up.
 */
export function captionParts({ lens, v, hovered, rank = null, categorical = false, share = null, sharePeople = null }) {
  let here = null;
  if (hovered) {
    if (v == null || !Number.isFinite(v)) here = { noData: true };
    else if (categorical) here = { k: Math.round(v), share, sharePeople };
    else here = { v, below: rank.below, same: rank.same >= SAME_SHOWN ? rank.same : null };
  }
  const nation = !categorical && Number.isFinite(lens?.national) ? { v: lens.national, basisKey: basisKey(lens) } : null;
  return { here, nation };
}
