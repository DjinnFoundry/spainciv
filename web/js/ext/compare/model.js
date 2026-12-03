// The comparative legend's arithmetic, without the DOM (runs in node; tests/test_compare_js.py): where a hex's value
// ranks among the land hexes or their residents, a category's share, and which words name Spain's figure.

const SAME_SHOWN = 0.1; // "(un 30 % tiene lo mismo)" from this share up: count lenses are full of zeros
const FEW = 0.01; // under 1 % below, the caption counts the hexes (or residents) below instead of a share
const EPS = 1e-9;

const sortCache = new WeakMap(); // lens values → Map(weights | "hex" → sorted)
const shareCache = new WeakMap(); // lens values → Map(weights | "hex" → shares by category)

// One cache entry per (values array, weights): a lens whose values are replaced (the fiesta calendar's month) is
// worked out again, and switching between hexes and residents keeps both.
function memo(cache, values, weights, make) {
  let byWeights = cache.get(values);
  if (!byWeights) cache.set(values, (byWeights = new Map()));
  const key = weights || "hex";
  if (!byWeights.has(key)) byWeights.set(key, make());
  return byWeights.get(key);
}

/**
 * The land hexes' values of a lens in order, with the running weight before each: {vals, cum, total}. cum[k] is the
 * weight of vals[0..k-1] (each hex 1, or weights[cell]).
 */
export function sortedFor(lens, owner, weights = null) {
  return memo(sortCache, lens.values, weights, () => {
    const pairs = [];
    for (let i = 0; i < lens.values.length; i++) {
      const v = lens.values[i];
      if (v == null || owner[i] < 0 || !Number.isFinite(v)) continue;
      pairs.push([v, weights ? weights[i] || 0 : 1]);
    }
    pairs.sort((a, b) => a[0] - b[0]);
    const vals = new Float64Array(pairs.length), cum = new Float64Array(pairs.length + 1);
    pairs.forEach(([v, w], k) => {
      vals[k] = v;
      cum[k + 1] = cum[k] + w;
    });
    return { vals, cum, total: cum[pairs.length] };
  });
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

/** The share of the weight strictly below v, the share at exactly v, each 0..1, and the weight below: {below, same, n}. */
export function rankOf(sorted, v) {
  if (!sorted.total) return { below: 0, same: 0, n: 0 };
  const lo = bound(sorted.vals, v, false), hi = bound(sorted.vals, v, true);
  return { below: sorted.cum[lo] / sorted.total, same: (sorted.cum[hi] - sorted.cum[lo]) / sorted.total, n: sorted.cum[lo] };
}

/**
 * Each category's share of the land hexes (or of their weight), by category index. On a lens with a `null_label`
 * an empty hex means "none" (no fiesta that month, no crime type) and counts in the whole: "12 % de los hexágonos"
 * means of all of them. Without one, an empty hex has no data and is left out of both.
 */
export function categoryShares(lens, owner, weights = null) {
  return memo(shareCache, lens.values, weights, () => {
    const parts = [];
    let all = 0;
    for (let i = 0; i < lens.values.length; i++) {
      if (owner[i] < 0) continue;
      const v = lens.values[i];
      const empty = v == null || !Number.isFinite(v);
      if (empty && lens.null_label == null) continue;
      const w = weights ? weights[i] || 0 : 1;
      all += w;
      if (!empty) parts[Math.round(v)] = (parts[Math.round(v)] || 0) + w;
    }
    return Array.from(parts, (p) => (all && p ? p / all : 0));
  });
}

/** The share of category k (categoryShares). */
export const weightedShare = (lens, owner, weights, k) => categoryShares(lens, owner, weights)[k] ?? 0;

/**
 * A share as the caption writes it: {x, op}. Whole percents, but a share that is neither none nor all never reads
 * as 0 % or 100 %: "<1 %" and ">99 %" (op "<" or ">"). With `floor` it is rounded down, so "por encima del 99 %" is
 * true of a hex with 99,7 % of the hexes below it.
 */
export function shownShare(x, { floor = false } = {}) {
  if (x > EPS && x < 0.01) return { x: 0.01, op: "<" };
  if (!floor && x < 1 - EPS && x > 0.99) return { x: 0.99, op: ">" };
  return { x: floor ? Math.floor(x * 100 + EPS) / 100 : x, op: "" };
}

/** The i18n key that says how Spain's figure was arrived at, or null when it is the source's own (basis "source"). */
export function basisKey(lens) {
  const key = { residents: "compare.basis.residents", hexes: "compare.basis.hexes", hexes_land: "compare.basis.hexesLand",
                hexes_covered: "compare.basis.hexesCovered", provinces_area: "compare.basis.provincesArea" };
  return key[lens?.national_basis] ?? null;
}

/** A count lens ("museos", "fiestas de interés turístico"): whole things per hex, whose unit names them. */
export const isCount = (lens) => lens?.format === "int" && !!lens.unit && !/km²/.test(lens.unit);

/**
 * What the caption says, as i18n keys and their numbers (index.js writes them with t() and the lens's formats):
 *   here:   null (no hex hovered or off land) | {noData: true}
 *           | {v, rank, below, n, same|null} for a continuous lens, rank being
 *               "bottom" (nothing below: "el valor más bajo"), "top" (nothing above: "el valor más alto"),
 *               "few" (under 1 % below: n, the hexes or residents below) or "share" (below, rounded down)
 *           | {k, share, sharePeople|null} for a categorical one, each a shownShare
 *   nation: null (no figure) | {v, basisKey}
 * `rank` is rankOf's for the hovered value; `same` is shown only from SAME_SHOWN up.
 */
export function captionParts({ lens, v, hovered, rank = null, categorical = false, share = null, sharePeople = null }) {
  let here = null;
  if (hovered) {
    if (v == null || !Number.isFinite(v)) here = { noData: true };
    else if (categorical) {
      here = { k: Math.round(v), share: shownShare(share ?? 0), sharePeople: sharePeople == null ? null : shownShare(sharePeople) };
    } else {
      const { below, same } = rank;
      const kind = below <= EPS ? "bottom" : below + same >= 1 - EPS ? "top" : below < FEW ? "few" : "share";
      here = { v, rank: kind, below: shownShare(below, { floor: true }), n: rank.n,
               same: same >= SAME_SHOWN ? shownShare(same) : null };
    }
  }
  const nation = !categorical && Number.isFinite(lens?.national) ? { v: lens.national, basisKey: basisKey(lens) } : null;
  return { here, nation };
}
