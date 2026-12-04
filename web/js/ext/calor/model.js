// The rules of the heat-attributed deaths lens (DECISIONS E704-E706, A394), with no DOM, so tests/test_calor_js.py runs
// them in node. `doc` is calor.json (pipeline/build/spain_calor.py); a day is an index into doc.dates, the window days
// of every summer, ascending.
//
//   prepare(doc)                      adds doc.cum: per province and for Spain, the deaths from the summer's first day
//                                     to each day (the running sum restarts every 16 May)
//   summerOf(doc, k), summerSpan(doc, k)   the summer (index into doc.summers) of day k, and its [first, last] days
//   figures(doc, k, code)             {total, day, rate, pop}: to day k, on day k, per 100,000 (code "ES" is Spain)
//   hexValues(doc, k, cells, codes, out)   each hex's province rate to day k (null off the land)
//   warning(doc, k, code)             AEMET's heat warnings that day: {state, o, r, of}; state none, part, all, red-part,
//                                     red-all, gap or noarchive (null figures outside the archive)
//   provisional(doc, k)               true from provisional_from on: MoMo still corrects those days
//   summerTotals(doc)                 Spain's total of each summer, for the bars
//   provinceOptions(names, locale)    [code, name] in alphabetical order, Spain first
//   sentence(kind, x, lang)           the one-figure phrase of a count (A128/A129, approx.js): zero, under one, about one
//                                     or a rounded figure, as {key, n}, where key picks the i18n string
import { about, approx, word } from "../../approx.js";

export const SPAIN = "ES";
export const PER = 100_000;

/** The running sums of each summer, restarting on each summer's first day. */
export function prepare(doc) {
  if (doc.cum) return doc;
  const starts = new Set(doc.starts);
  const run = (s) => {
    const out = new Array(s.length);
    let acc = 0;
    for (let k = 0; k < s.length; k++) {
      if (starts.has(k)) acc = 0;
      acc += s[k];
      out[k] = acc;
    }
    return out;
  };
  doc.cum = { [SPAIN]: run(doc.spain) };
  for (const [code, s] of Object.entries(doc.provinces)) doc.cum[code] = run(s);
  return doc;
}

/** The index into doc.summers of day k. */
export function summerOf(doc, k) {
  let lo = 0, hi = doc.starts.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (doc.starts[mid] <= k) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/** [first, last] day indices of day k's summer. */
export function summerSpan(doc, k) {
  const s = summerOf(doc, k);
  return [doc.starts[s], (doc.starts[s + 1] ?? doc.dates.length) - 1];
}

const series = (doc, code) => (code === SPAIN ? doc.spain : doc.provinces[code]);

/** To day k of its summer, on day k, and the rate per 100,000 to day k, for a province or Spain. */
export function figures(doc, k, code = SPAIN) {
  prepare(doc);
  const year = doc.summers[summerOf(doc, k)];
  const pop = doc.pop[year]?.[code] ?? null;
  const total = doc.cum[code]?.[k] ?? null;
  return { total, day: series(doc, code)?.[k] ?? null, pop, rate: total == null || !pop ? null : (total / pop) * PER };
}

/** Each hex's province rate to day k, written into `out` (cells: hex → index into codes, -1 off the land). */
export function hexValues(doc, k, cells, codes, out) {
  const rates = codes.map((c) => figures(doc, k, c).rate);
  for (let i = 0; i < cells.length; i++) out[i] = cells[i] >= 0 ? rates[cells[i]] : null;
  return out;
}

/** hex → index into codes (-1 for no province), from provinceOf(i). */
export function cellIndex(n, provinceOf, codes) {
  const at = new Map(codes.map((c, j) => [c, j]));
  return Int16Array.from({ length: n }, (_, i) => at.get(provinceOf(i)) ?? -1);
}

const find = (rows, k) => {
  let lo = 0, hi = rows.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (rows[mid][0] === k) return rows[mid];
    if (rows[mid][0] < k) lo = mid + 1;
    else hi = mid - 1;
  }
  return null;
};

/** AEMET's orange and red heat warnings on day k for a province or Spain ("ES": every land zone). */
export function warning(doc, k, code = SPAIN) {
  const av = doc.avisos, iso = doc.dates[k];
  const of = code === SPAIN ? Object.values(av.zones).reduce((a, b) => a + b, 0) : av.zones[code] ?? 0;
  if (iso < av.first || iso > av.last) return { state: "noarchive", o: null, r: null, of };
  const row = find(code === SPAIN ? av.spain : av.provinces[code] ?? [], k);
  const o = row ? row[1] : 0, r = row ? row[2] : 0;
  const gap = av.gaps.some(([a, b]) => a <= iso && iso <= b);
  let state = "none";
  if (r) state = r >= of ? "red-all" : "red-part";
  else if (o) state = o >= of ? "all" : "part";
  else if (gap) state = "gap";
  return { state, o, r, of };
}

export const provisional = (doc, k) => doc.dates[k] >= doc.provisional_from;

/** Spain's total of each summer: [{year, total}]. */
export function summerTotals(doc) {
  prepare(doc);
  return doc.summers.map((year, s) => ({ year, total: doc.cum[SPAIN][(doc.starts[s + 1] ?? doc.dates.length) - 1] }));
}

/** The province picker's options: Spain first, then the provinces by name in the locale's alphabetical order. */
export function provinceOptions(names, locale, spainName) {
  const coll = new Intl.Collator(locale);
  const list = [...names].sort((a, b) => coll.compare(a[1], b[1]));
  return [[SPAIN, spainName], ...list];
}

/** The phrase of a count of deaths with one figure: {key, n}. key is "zero", "under", "one" (singular noun) or "many";
 *  n is the figure in words or digits ("unas 230", "casi una"). */
export function sentence(x, lang) {
  if (!(x > 0)) return { key: "zero", n: "" };
  if (x < 1) return { key: "under", n: "" };
  if (about(x) === 1) return one(x, lang);
  return { key: "many", n: approx(x, lang, { feminine: true }) };
}

/** About one, with the word that keeps it true: "una", "casi una", "más de una" ("one", "almost one", "over one"). */
function one(x, lang) {
  const w = word(1, x, lang, true);
  const near = w === "" || /^(unas?|about) $/.test(w);
  return { key: "one", n: (near ? "" : w) + (lang === "es" ? "una" : "one") };
}

/** The phrase of a rate per 100,000: as sentence(), but under one it keeps its first decimal ("0,3"), as approx.js
 *  says a small figure; under 0.05, which that decimal would print as 0,0, it is "under" (the panel says nothing). */
export function rateSentence(x, lang) {
  if (x > 0 && x < 0.05) return { key: "under", n: "" };
  if (x > 0 && x < 0.95) return { key: "many", n: approx(x, lang) };
  return x > 0 && x < 1 ? one(x, lang) : sentence(x, lang);
}

/** The tooltip's lines for a province on day k (the panel puts the province's name above them): the deaths to that day, those of the day itself, AEMET's warning and,
 *  for a day MoMo still corrects, the provisional note. Each line holds one rounded figure at most. tr(key, vars) is
 *  the i18n t(). */
export function tipLines(doc, k, code, lang, tr) {
  const f = figures(doc, k, code);
  if (f.total == null) return [];
  const total = sentence(f.total, lang), day = sentence(f.day, lang);
  const lines = [tr(`calor.total.${total.key}`, { n: total.n }), tr(`calor.day.${day.key}`, { n: day.n }),
    tr(`calor.aviso.${warning(doc, k, code).state}`)];
  if (provisional(doc, k)) lines.push(tr("calor.provisional"));
  return lines;
}

/** Spain's warning sentences on day k (zones in orange or red, then in red), or the province-style state sentence when
 *  there is none or no archive. */
export function spainWarningLines(doc, k, tr) {
  const w = warning(doc, k, SPAIN);
  if (!w.o) return [tr(`calor.aviso.${w.state}`)];
  const lines = [w.o === 1 ? tr("calor.avisoES.one") : tr("calor.avisoES.many", { n: String(w.o) })];
  if (w.r) lines.push(tr("calor.avisoES.red", { n: String(w.r) }));
  return lines;
}

/** The share of a summer's day count for the chart's strip (0…1). */
export const share = (o, of) => (of ? Math.min(1, o / of) : 0);
