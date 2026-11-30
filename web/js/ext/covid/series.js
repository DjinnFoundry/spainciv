// The weekly series of covid.json (docs/DATA_CONTRACTS.md): rates, the 14-day indicator, Spain's figure, the provinces
// in order and the hex values. No DOM, so tests/test_covid_js.py runs it in node. A week is an index into `weeks`
// (Mondays, ascending); a measure is "cases", "hosp" or "deaths". The file stores counts and denominators only: every
// rate is computed here, once.

export const MEASURES = ["cases", "hosp", "deaths"];
export const PER = 100000;
export const SPAIN = "ES";
const DAY_MS = 86400e3;

/** The Padrón year of week k: its Monday's. */
export const yearOf = (doc, k) => doc.weeks[k].slice(0, 4);

/** The ISO Sunday that closes week k. */
export const weekEnd = (doc, k) => new Date(Date.parse(doc.weeks[k] + "T00:00:00Z") + 6 * DAY_MS).toISOString().slice(0, 10);

/** count ÷ population × 100,000, or null without a count. */
export const rate = (n, pop) => (n == null || !pop ? null : (n / pop) * PER);

/** The count of province `code` (or SPAIN: Σ provinces + the records with no province) in week k, null where the
 *  measure is not reported (cases after cases_until). */
export function count(doc, measure, k, code = SPAIN) {
  if (code !== SPAIN) return doc.provinces[code]?.[measure][k] ?? null;
  const u = doc.unknown[measure][k];
  if (u == null) return null;
  let s = u;
  for (const p of Object.values(doc.provinces)) s += p[measure][k];
  return s;
}

/** {count, rate} of a province or of Spain in week k. */
export function figure(doc, measure, k, code = SPAIN) {
  const n = count(doc, measure, k, code);
  return { count: n, rate: rate(n, doc.pop[yearOf(doc, k)][code]) };
}

/** The Ministry's "incidencia acumulada a 14 días": cases of week k and week k-1 ÷ the population of week k's year ×
 *  100,000. Null in the first week (the week before it is not in the series) and where cases are not reported. */
export function incidence14(doc, k, code = SPAIN) {
  if (k < 1) return null;
  const a = count(doc, "cases", k, code), b = count(doc, "cases", k - 1, code);
  return a == null || b == null ? null : rate(a + b, doc.pop[yearOf(doc, k)][code]);
}

/** Spain's weekly rate of a measure over the whole series (null where it is not reported). */
export const nationalLine = (doc, measure) => doc.weeks.map((_, k) => figure(doc, measure, k).rate);

/** The week of Spain's highest count of a measure (the first on a tie). */
export function peak(doc, measure) {
  let best = null, top = -Infinity;
  doc.weeks.forEach((_, k) => {
    const n = count(doc, measure, k);
    if (n != null && n > top) { top = n; best = k; }
  });
  return best;
}

/** The province codes from the highest rate in week k to the lowest; equal rates in code order, nulls last. */
export function ranking(doc, measure, k) {
  return Object.keys(doc.provinces).map((code) => [code, figure(doc, measure, k, code).rate])
    .sort((a, b) => (a[1] == null) - (b[1] == null) || (b[1] ?? 0) - (a[1] ?? 0) || (a[0] < b[0] ? -1 : 1))
    .map(([code]) => code);
}

/** For each hex, the index of its province in `codes` (-1 for none): `province(i)` gives a hex's INE code or null. */
export function cellIndex(n, province, codes) {
  const at = new Map(codes.map((c, j) => [c, j]));
  const out = new Int16Array(n).fill(-1);
  for (let i = 0; i < n; i++) {
    const c = province(i);
    if (c != null && at.has(c)) out[i] = at.get(c);
  }
  return out;
}

/** The lens values of week k: each hex takes its province's rate, null for a hex outside every province. */
export function hexValues(doc, measure, k, cells, codes, out = new Array(cells.length)) {
  const rates = codes.map((c) => figure(doc, measure, k, c).rate);
  for (let i = 0; i < cells.length; i++) out[i] = cells[i] < 0 ? null : rates[cells[i]];
  return out;
}

/** The weeks of `doc` with a value of a measure: all of them but cases after cases_until. */
export const reported = (doc, measure, k) => measure !== "cases" || k <= doc.cases_until;
