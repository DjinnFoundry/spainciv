// The months of trabajo.json and its year files (docs/DATA_CONTRACTS.md): a month is an index into `months`, which
// runs without a gap from January 2006 to the latest, so twelve indices are a year. No DOM, so
// tests/test_trabajo_js.py runs it in node.

const MONTH = /^(\d{4})-(0[1-9]|1[0-2])$/;
export const PARO_SCALE = 10; // the year files keep the unemployment rate × 10 as integers

/** Is v a month written YYYY-MM ("2013-02"; not "2013-2" or "2013-13")? */
export const isMonth = (v) => MONTH.test(String(v ?? ""));

/** The index of a month in the series, or null outside it. */
export function monthIndex(months, v) {
  if (!isMonth(v) || !months.length) return null;
  const [y0, m0] = months[0].split("-").map(Number);
  const [y, m] = String(v).split("-").map(Number);
  const i = (y - y0) * 12 + (m - m0);
  return i >= 0 && i < months.length ? i : null;
}

/** The month a URL's `periodo` names, or the latest for anything that is not a month of the series. */
export const parsePeriod = (v, months) => monthIndex(months, v) ?? months.length - 1;

/** The data file (without .json) that holds a month: trabajo_2013 for "2013-02". */
export const yearFile = (month) => `trabajo_${month.slice(0, 4)}`;

const clamp = (i, n) => Math.max(0, Math.min(n - 1, i));
/** A month on or back, kept in the series. */
export const stepMonth = (i, d, n) => clamp(i + d, n);
/** The same month a year on or back; past either end, the first or the last month. */
export const stepYear = (i, d, n) => clamp(i + 12 * d, n);

/** The months a play steps through: the same month of each year, from month i's year to the last (from the first
 *  year when i is already in the last), so the seasons do not drive what changes. */
export function playFrom(i, n) {
  const start = i + 12 < n ? i : i % 12;
  const out = [];
  for (let k = start; k < n; k += 12) out.push(k);
  return out;
}

/** Month i against the same month a year earlier in a series of counts: {now, before, diff, share}, or null when
 *  either is missing. */
export function yearOnYear(series, i) {
  const now = series[i], before = i >= 12 ? series[i - 12] : null;
  if (now == null || before == null || !before) return null;
  return { now, before, diff: now - before, share: (now - before) / before };
}

/** A year file's row as the lens reads it: the unemployment rate back from × 10. */
export const decode = (lens, row) =>
  lens === "registered_unemployment" ? row.map((v) => (v == null ? null : v / PARO_SCALE)) : row;

/** A row of values on `cells` (land hexes) spread on a grid of n hexes, null elsewhere. */
export function hexValues(cells, row, n) {
  const out = new Array(n).fill(null);
  cells.forEach((c, k) => {
    if (c < n) out[c] = row[k] ?? null;
  });
  return out;
}

/** "octubre de 2026", "October 2026": a month written out in the page's locale. */
export function monthText(month, locale) {
  const [y, m] = month.split("-").map(Number);
  return new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(y, m - 1, 1)));
}

/** Counts per month ÷ the residents aged 15–64 of each month's year ({"2013": n}), per 100; null where either is
 *  missing. Spain's (doc.residents.nation) or a province's (doc.residents.provinces[code]). */
export function rates(counts, residents, months) {
  return counts.map((v, i) => {
    const r = residents?.[months[i].slice(0, 4)];
    return v == null || !r ? null : (100 * v) / r;
  });
}

/** A chart axis on round numbers: {lo, hi, ticks} with ticks every 1, 2, 2.5 or 5 × a power of ten, about `n` steps
 *  from lo (0 when `zero`, else the step below the least value) to the step above the greatest. */
export function niceAxis(values, zero, n = 3) {
  const vs = values.filter((v) => v != null);
  const max = Math.max(...vs), min = zero ? 0 : Math.min(...vs);
  const raw = (max - min || Math.abs(max) || 1) / n, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => s >= raw * 0.999);
  const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step || step;
  const ticks = [];
  for (let k = 0; lo + k * step <= hi + step / 1e6; k++) ticks.push(+(lo + k * step).toPrecision(12));
  return { lo, hi, ticks };
}
