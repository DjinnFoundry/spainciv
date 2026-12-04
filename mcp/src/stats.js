// Plain statistics over lists of numbers, with no data of spainciv's: the BI tools (bi.js) compose them. Every
// function takes finite numbers only; the callers drop nulls first and say how many they dropped.

/** Σ w·x ÷ Σ w over the pairs whose weight is above 0; null when no weight is. */
export function weightedMean(xs, ws) {
  let s = 0, w = 0;
  for (let k = 0; k < xs.length; k++) if (ws[k] > 0) { s += xs[k] * ws[k]; w += ws[k]; }
  return w > 0 ? s / w : null;
}

export const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
export const sum = (xs) => xs.reduce((a, b) => a + b, 0);

/** The most common value of `xs` (on a tie, the one that got there first); null for none. */
export function mode(xs) {
  const counts = new Map();
  let best = null, top = 0;
  for (const x of xs) {
    const c = (counts.get(x) || 0) + 1;
    counts.set(x, c);
    if (c > top) { top = c; best = x; }
  }
  return best;
}

/** The q-quantile (0..1) by linear interpolation between order statistics (type 7, R's default). */
export function quantile(sorted, q) {
  if (!sorted.length) return null;
  const h = (sorted.length - 1) * q, lo = Math.floor(h), hi = Math.ceil(h);
  return sorted[lo] + (h - lo) * (sorted[hi] - sorted[lo]);
}

const asc = (xs) => [...xs].sort((a, b) => a - b);

/** min, p10, p25, median, p75, p90, max and the mean of `xs`. */
export function summary(xs) {
  if (!xs.length) return { n: 0 };
  const s = asc(xs);
  return { n: s.length, min: s[0], p10: quantile(s, 0.1), p25: quantile(s, 0.25), median: quantile(s, 0.5),
           p75: quantile(s, 0.75), p90: quantile(s, 0.9), max: s.at(-1), mean: mean(s) };
}

/** The share of `xs` at or below `x` (0..1): where `x` stands among them. */
export function percentileOf(xs, x) {
  if (!xs.length || x == null) return null;
  let below = 0, equal = 0;
  for (const v of xs) { if (v < x) below++; else if (v === x) equal++; }
  return (below + equal / 2) / xs.length;
}

/** Pearson's r of paired lists; null with fewer than 3 pairs or no spread. */
export function pearson(xs, ys) {
  const n = xs.length;
  if (n < 3) return null;
  const mx = mean(xs), my = mean(ys);
  let sxy = 0, sxx = 0, syy = 0;
  for (let k = 0; k < n; k++) {
    const dx = xs[k] - mx, dy = ys[k] - my;
    sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
  }
  return sxx > 0 && syy > 0 ? sxy / Math.sqrt(sxx * syy) : null;
}

/** Ranks 1..n, ties sharing their mean rank. */
export function ranks(xs) {
  const order = xs.map((x, k) => [x, k]).sort((a, b) => a[0] - b[0]);
  const out = new Array(xs.length);
  for (let i = 0; i < order.length;) {
    let j = i;
    while (j + 1 < order.length && order[j + 1][0] === order[i][0]) j++;
    const r = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) out[order[k][1]] = r;
    i = j + 1;
  }
  return out;
}

/** Spearman's ρ: Pearson's r of the ranks, so a monotone relation scores 1 whatever its shape. */
export const spearman = (xs, ys) => pearson(ranks(xs), ranks(ys));

/** Least-squares line y = a + b·x: {intercept, slope, r2}; null without spread in x. */
export function linearFit(xs, ys) {
  const n = xs.length;
  if (n < 3) return null;
  const mx = mean(xs), my = mean(ys);
  let sxy = 0, sxx = 0;
  for (let k = 0; k < n; k++) { sxy += (xs[k] - mx) * (ys[k] - my); sxx += (xs[k] - mx) ** 2; }
  if (!(sxx > 0)) return null;
  const slope = sxy / sxx, intercept = my - slope * mx, r = pearson(xs, ys);
  return { intercept, slope, r2: r == null ? null : r * r };
}

/** Round to `d` significant digits, keeping integers whole: numbers an agent reads, not float noise. */
export function round(x, d = 4) {
  if (x == null || !Number.isFinite(x)) return x ?? null;
  if (Number.isInteger(x)) return x;
  if (x === 0) return 0;
  const p = Math.max(0, d - 1 - Math.floor(Math.log10(Math.abs(x))));
  return Number(x.toFixed(Math.min(p, 12)));
}
