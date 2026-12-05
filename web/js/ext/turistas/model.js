// The rules of «Turistas del mes», without the DOM (ext/turistas/index.js draws them; tests/test_turistas_js.py runs
// them in node): the tourists per resident of a month and tab on each hex, the tooltip's figures, a hex's peak month,
// the month strip's bars, the panel's sentences and the URL's tab. turistas.json (pipeline/build/spain_turistas.py)
// holds counts and residents only: the ratio is computed here and nowhere else (DECISIONS A379, E690).
import { t } from "../../i18n.js";
import { approx, approxPct, deMillions } from "../../approx.js";
import { monthName } from "../month.js";

export const TABS = ["all", "domestic", "foreign"];
// The tab in the URL (#turistas=extranjero); the default, all tourists, is left out (A381).
const HASH = { domestic: "otras", foreign: "extranjero" };

/** A link's tab ("otras", "extranjero") or "all" for anything else. */
export const parseTab = (v) => Object.keys(HASH).find((k) => HASH[k] === v) ?? "all";
/** The URL value of a tab: null for all tourists. */
export const formatTab = (tab) => HASH[tab] ?? null;

const parts = (tab) => (tab === "all" ? ["domestic", "foreign"] : [tab]);

/** hex → its row j in the file, for the hexes with residents. `cells` are the file's rows, the land hexes (hex.js
 *  landCells, DECISIONS A467); a row without residents has no ratio. */
export const rowsOf = (doc, cells) => new Map(cells.flatMap((c, j) => (doc.residents[j] ? [[c, j]] : [])));

/** The trips of month `m` (1-12) in row j of the file for a tab. */
export const count = (doc, tab, m, j) => parts(tab).reduce((s, c) => s + doc[c][m - 1][j], 0);

/** Spain's trips (INE's national figures) of month `m` for a tab. */
export const nation = (doc, tab, m) => parts(tab).reduce((s, c) => s + doc.nation[c][m - 1], 0);

/** Each hex's tourists per resident in month `m` for a tab: null off `rows` (rowsOf). A fresh array, so a switch
 *  replaces the lens's values. `n` is the number of hexes on the map. */
export function hexValues(doc, rows, tab, m, n) {
  const out = new Array(n).fill(null);
  for (const [cell, j] of rows) out[cell] = count(doc, tab, m, j) / doc.residents[j];
  return out;
}

/** The month (1-12) with the most trips of a tab in row j; the earliest on a tie, null with none all year. */
export function peakMonth(doc, tab, j) {
  let best = null, top = 0;
  for (let m = 1; m <= 12; m++) {
    const c = count(doc, tab, m, j);
    if (c > top) [best, top] = [m, c];
  }
  return best;
}

/** The tooltip's figures for row j: {value: tourists per resident, domestic and foreign shares of the month's trips
 *  (null with none), peak: the peak month of the tab shown}. */
export function facts(doc, tab, m, j) {
  const d = doc.domestic[m - 1][j], f = doc.foreign[m - 1][j];
  return { value: count(doc, tab, m, j) / doc.residents[j], domestic: d + f ? d / (d + f) : null,
           foreign: d + f ? f / (d + f) : null, peak: peakMonth(doc, tab, j) };
}

/** Spain's trips per day of each month for a tab, as a share of the highest month (the month strip's bars). */
export function stripBars(doc, tab) {
  const perDay = doc.days.map((d, k) => nation(doc, tab, k + 1) / d);
  const top = Math.max(...perDay) || 1;
  return perDay.map((v) => v / top);
}

/** Spain's trips per day of month `m` over its average day of the year, for a tab. */
export function dayIndex(doc, tab, m) {
  const year = doc.days.reduce((s, d, k) => s + nation(doc, tab, k + 1), 0);
  const days = doc.days.reduce((s, d) => s + d, 0);
  return (nation(doc, tab, m) / doc.days[m - 1]) / (year / days);
}

/** How the day sentence reads a day index: "times" from 1.95 up ("casi dos veces"), "more" or "less" by a rounded
 *  percentage beyond 5 %, "same" within it. */
export const dayLevel = (i) => (i >= 1.95 ? "times" : i >= 1.05 ? "more" : i > 0.95 ? "same" : "less");

/** The share each tab's second sentence gives: foreign visitors among all the month's trips on «Todos», the tab's own
 *  trips among them on the other two. Both over the same denominator, which the sentence names. */
export const share = (doc, tab, m) => nation(doc, tab === "all" ? "foreign" : tab, m) / nation(doc, "all", m);

/** The panel's sentences for a tab and month, one rounded figure each (approx.js, DECISIONS A128, A129, A380): Spain's
 *  trips of the month and what they cover, the share of the tab (foreign visitors when all are shown), how a day of
 *  the month compares with an average day, and, in the Easter month only, the date fact. No cause is given for any of
 *  them. */
export function prose(doc, tab, m, lang, locale) {
  const month = monthName(m, locale);
  const out = [deMillions(t(`turistas.prose.trips.${tab}`, { month, year: doc.year, n: approx(nation(doc, tab, m), lang) }))];
  out.push(t(tab === "all" ? "turistas.prose.share.all" : "turistas.prose.share.part", { pct: approxPct(share(doc, tab, m), lang) }));
  const i = dayIndex(doc, tab, m), l = dayLevel(i);
  out.push(t(`turistas.prose.day.${l}`, { month, x: l === "times" ? approx(i, lang) : null,
    pct: l === "more" ? approxPct(i - 1, lang) : l === "less" ? approxPct(1 - i, lang) : null }));
  if (m === doc.easter_month) out.push(t("turistas.prose.easter", { year: doc.year, month }));
  return out;
}

/** The month's five municipalities with the most tourists per resident of a tab (the build ranks them): each row with
 *  its `value`, and `passage` ("border", "road") for a border crossing or motorway service area (E691). */
export const top = (doc, tab, m) => (doc.top?.[tab]?.[m - 1] ?? []).map((r) => ({
  ...r, value: parts(tab).reduce((s, c) => s + r[c], 0) / r.residents }));

/** The month's trips INE hides for a component: {n, share of Spain's}. */
export const hidden = (doc, comp, m) => ({ n: doc.hidden[comp][m - 1], share: doc.hidden[comp][m - 1] / doc.nation[comp][m - 1] });
