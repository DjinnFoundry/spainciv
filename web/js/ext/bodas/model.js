// The rules of «Bodas del mes», without the DOM (ext/bodas/index.js draws them; tests/test_bodas_js.py runs them in
// node): the index of a month, the hex values, the month strip's bars, the provinces at either end, the panel's
// sentences and the URL's form. bodas.json (pipeline/build/spain_bodas.py) holds counts only: the index is computed
// here and nowhere else (DECISIONS E552).
import { t } from "../../i18n.js";
import { approxPct } from "../../approx.js";
import { monthName } from "../month.js";

export const FORMS = ["total", "civil", "religious"];
// The form in the URL (#bodas=religiosas); the default, all weddings, is left out.
const HASH = { civil: "civiles", religious: "religiosas" };

/** A link's form ("civiles", "religiosas") or "total" for anything else. */
export const parseForm = (v) => Object.keys(HASH).find((f) => HASH[f] === v) ?? "total";
/** The URL value of a form: null for all weddings. */
export const formHash = (form) => HASH[form] ?? null;

const sum = (xs) => xs.reduce((a, b) => a + b, 0);

/** Weddings per day of `month` (1-12) over the year's mean per day: (n_m / days_m) / (Σn / Σdays). null for a year
 *  without weddings. 1 is a mean day; 1.5, half as many again per day. */
export function index(counts, days, month) {
  const year = sum(counts);
  if (!year) return null;
  return (counts[month - 1] / days[month - 1]) / (year / sum(days));
}

/** Too few weddings of the form in the year for one month to say much (E553): no colour. */
export const few = (doc, counts) => sum(counts) < doc.min_year;

/** Each hex's value for a form and month: its province's index, null outside the provinces and for a province with
 *  few weddings. `codes[i]` is hex i's province code or null. A fresh array, so a switch replaces the lens's values. */
export function hexValues(doc, form, month, codes) {
  const byCode = new Map(Object.entries(doc.provinces).map(([c, p]) => [c, few(doc, p[form]) ? null : index(p[form], doc.days, month)]));
  return Array.from(codes, (c) => (c == null ? null : byCode.get(c) ?? null));
}

/** The month strip for Spain and a form: each month's weddings per day as a share of the highest month, and "down" for
 *  the months under the year's mean per day. */
export function stripBars(doc, form) {
  const counts = doc.nation[form];
  const perDay = counts.map((n, k) => n / doc.days[k]);
  const top = Math.max(...perDay) || 1;
  return perDay.map((v, k) => ({ bar: v / top, tone: index(counts, doc.days, k + 1) < 1 ? "down" : null }));
}

/** The k provinces where the month weighs most and least for a form, among those with enough weddings: [{code, value}]
 *  each, the highest index first in `top` and the lowest first in `bottom`, ties by name (`names` code → name). */
export function extremes(doc, form, month, names, locale = "es-ES", k = 3) {
  const name = (c) => names.get(c) ?? c;
  const rows = Object.entries(doc.provinces).filter(([, p]) => !few(doc, p[form]))
    .map(([code, p]) => ({ code, value: index(p[form], doc.days, month) }));
  const byName = (a, b) => name(a.code).localeCompare(name(b.code), locale);
  return {
    top: [...rows].sort((a, b) => b.value - a.value || byName(a, b)).slice(0, k),
    bottom: [...rows].sort((a, b) => a.value - b.value || byName(a, b)).slice(0, k),
  };
}

/** The provinces with enough weddings of a form whose `month` passes the year's mean per day. */
export const aboveMean = (doc, form, month) =>
  Object.values(doc.provinces).filter((p) => !few(doc, p[form]) && index(p[form], doc.days, month) > 1).length;

/** The panel's sentences for a form and month, one rounded figure each (approx.js, DECISIONS A128, A129, A253): the
 *  month's share of the year, whether a day of it beats a mean day, in how many provinces, and, for religious
 *  weddings, their share of the month's weddings. No sentence ranks provinces. */
export function prose(doc, form, month, lang, locale) {
  const counts = doc.nation[form], m = monthName(month, locale), what = t(`bodas.what.${form}`);
  const i = index(counts, doc.days, month), n = aboveMean(doc, form, month);
  const Month = m[0].toUpperCase() + m.slice(1);
  const out = [
    t("bodas.prose.share", { month: m, year: doc.year, what, pct: approxPct(counts[month - 1] / sum(counts), lang) }),
    t(`bodas.prose.day.${i > 1 ? "more" : i < 1 ? "less" : "same"}`, { month: m, what }),
    n ? t("bodas.prose.provinces", { Month, n }) : t("bodas.prose.provinces.none", { Month }),
  ];
  if (form === "religious") {
    out.push(t("bodas.prose.religious", { month: m, pct: approxPct(doc.nation.religious[month - 1] / doc.nation.total[month - 1], lang) }));
  }
  return out;
}

/** A province's counts for the tooltip: {n, share of its year, religious share of its month weddings, few}. */
export function facts(doc, form, month, code) {
  const p = doc.provinces[code];
  if (!p) return null;
  const counts = p[form], all = p.total[month - 1];
  return { n: counts[month - 1], share: sum(counts) ? counts[month - 1] / sum(counts) : null,
           religious: all ? p.religious[month - 1] / all : null, few: few(doc, counts), year: sum(counts) };
}
