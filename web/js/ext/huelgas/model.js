// The strikes lens's rules, without the DOM (ext/huelgas/index.js draws them; tests/test_huelgas_js.py runs them in
// node): which year a link names, the year steps and labels, the hex values of a year, the province list's order, the
// bars and Spain's sentence. huelgas.json (pipeline/build/spain_huelgas.py) holds per province and for Spain the days,
// employees and rate of every year; the rates are computed there and only shown here (DECISIONS A155).
import { t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { playOrder as fromNext } from "../avisos/model.js";

// The same rules as the warnings' years (parseYear: a link's year the file has, else null) and COVID-19's provinces
// (cellIndex: hex → index of its province).
export { parseYear } from "../avisos/model.js";
export { cellIndex } from "../covid/series.js";

// One petrol blue (OKLCH hue 205), no alarm colour: lightness rises evenly from 0.38 to 0.80 and chroma from 0.045 to
// 0.11, so the most weight goes to the highest rates, and a rate under the domain's floor still takes a dark teal that
// reads as Spain with data, not as the grey land outside it; the light end stays darker than the map's labels. No
// other year-by-year rate lens uses this hue (COVID-19 is purple, the warnings orange). DECISIONS E421. The lens and
// the Economy advisor's section share it.
export const RAMP = ["#22494e", "#2a5e64", "#33747b", "#3c8b93", "#44a2ac", "#4dbac5", "#56d2df"];
export const BAR = RAMP[5];
/** A hatched fill of `color`: the bars of an incomplete year. */
export const hatch = (color) => `repeating-linear-gradient(135deg,${color} 0 3px,transparent 3px 6px)`;

/** The years play steps through: from the one after `from` to the last, or the whole series when fewer than two would
 *  be left (the default year is the last complete one, so play from it shows every year). */
export function playOrder(years, from) {
  const rest = fromNext(years, from);
  return rest.length < 2 ? [...years] : rest;
}

/** The hash value of a year: null for the file's default. */
export const hashOf = (doc, year) => (year === doc.default_year ? null : String(year));

/** The year before or after `year` (step -1 or 1), or null past either end. */
export function step(doc, year, by) {
  const k = doc.years.indexOf(year) + by;
  return k >= 0 && k < doc.years.length ? doc.years[k] : null;
}

export const isPartial = (doc, year) => !!doc.partial?.[year];
/** A complete year whose December release still has provisional data. */
export const isProvisional = (doc, year) => !!doc.provisional?.[year];

/** A month "YYYY-MM" by name in `locale` ("octubre", "October"). */
const monthName = (ym, locale) => new Intl.DateTimeFormat(locale, { month: "long", timeZone: "UTC" })
  .format(new Date(`${ym}-01T00:00:00Z`));

/** The months a partial year covers, by name: {from, to, one}, `one` when it is January alone. */
export function partialMonths(doc, year, locale) {
  const p = doc.partial[year];
  return { from: monthName(p.from, locale), to: monthName(p.to, locale), one: p.from === p.to };
}

/** The key of a partial year's string: its one-month variant («2027 (enero, provisional)») for January alone. */
const partialKey = (key, months) => (months.one ? `${key}One` : key);

/** A year as the picker and the title say it: "2025", "2025 (provisional)", "2026 (enero–octubre, provisional)" or
 *  "2027 (enero, provisional)". */
export function yearLabel(doc, year, locale) {
  if (isPartial(doc, year)) {
    const m = partialMonths(doc, year, locale);
    return t(partialKey("huelgas.partialYear", m), { year, ...m });
  }
  return isProvisional(doc, year) ? t("huelgas.provisionalYear", { year }) : String(year);
}

/** A year as a bar's label: "2025", "2025 (provisional)" or "2026 (parcial)". */
export function shortLabel(doc, year) {
  if (isPartial(doc, year)) return t("huelgas.partialShort", { year });
  return isProvisional(doc, year) ? t("huelgas.provisionalYear", { year }) : String(year);
}

/** The lens values of a year: each hex takes its province's rate, null outside every province. A fresh array, so a
 *  year switch replaces the lens's `values`. */
export function hexValues(doc, year, cells, codes) {
  const k = doc.years.indexOf(year);
  const rates = codes.map((c) => doc.provinces[c].rate[k]);
  return Array.from(cells, (j) => (j < 0 ? null : rates[j]));
}

/** {days, employees, rate} of a province (or "ES", Spain) in a year. */
export function figure(doc, year, code) {
  const k = doc.years.indexOf(year), r = code === "ES" ? doc.spain : doc.provinces[code];
  return { days: r.days[k], employees: r.employees[k], rate: r.rate[k] };
}

/** The province codes in list order: by rate, highest first (ties by name), or by name (`names` code → name). */
export function order(doc, year, by, names, locale) {
  const k = doc.years.indexOf(year);
  const name = (c) => names.get(c) ?? c;
  const byName = (a, b) => name(a).localeCompare(name(b), locale);
  return Object.keys(doc.provinces).sort(by === "name" ? byName
    : (a, b) => doc.provinces[b].rate[k] - doc.provinces[a].rate[k] || byName(a, b));
}

/** The bars of the complete years: [{year, spain, province}] with the province's rate when `code` is given (null
 *  otherwise), and the top of their shared axis. The partial year is left out: it has its own bars (samePeriod). */
export function bars(doc, code = null) {
  const rows = doc.years.flatMap((year, k) => (isPartial(doc, year) ? []
    : [{ year, spain: doc.spain.rate[k], province: code ? doc.provinces[code].rate[k] : null }]));
  return { rows, top: Math.max(...rows.flatMap((r) => [r.spain, r.province ?? 0])) || 1 };
}

/** The partial year's own bars, so the only comparison drawn is between the same months: Spain in the partial year,
 *  Spain in the same months of the year before (huelgas.json `partial.previous`, when the file has it) and the picked
 *  province in the partial year. null without a partial year. {year, months, rows: [{key, year, value, partial}], top} */
export function samePeriod(doc, code = null, locale = "es-ES") {
  const year = doc.years.find((y) => isPartial(doc, y));
  if (year == null) return null;
  const k = doc.years.indexOf(year), prev = doc.partial[year].previous;
  const rows = [{ key: "ES", year, value: doc.spain.rate[k], partial: true },
    ...(prev ? [{ key: "ES", year: prev.year, value: prev.rate, partial: false }] : []),
    ...(code ? [{ key: code, year, value: doc.provinces[code].rate[k], partial: true }] : [])];
  return { year, months: partialMonths(doc, year, locale), rows, top: Math.max(...rows.map((r) => r.value)) || 1 };
}

/** Spain's sentence for a year, one rounded figure (approx.js, DECISIONS A128/A129): «En 2025 se dejaron sin trabajar
 *  más de cuarenta jornadas por huelga por cada mil asalariados en España.» */
export function prose(doc, year, lang, locale) {
  const fig = approx(figure(doc, year, "ES").rate, lang, { feminine: true });
  if (!isPartial(doc, year)) return t("huelgas.prose.full", { year, fig });
  const m = partialMonths(doc, year, locale);
  return t(partialKey("huelgas.prose.partial", m), { year, fig, ...m });
}
