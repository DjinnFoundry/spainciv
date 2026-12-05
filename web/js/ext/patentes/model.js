// The inventions lens's rules, without the DOM (ext/patentes/index.js draws them; tests/test_patentes_js.py runs them
// in node): which year and measure a link names, the year steps, the hex values of a year and measure, the province
// list's order, Spain's sentence, the year under way against the same months of the year before, and the Knowledge
// advisor's bars. patentes.json (pipeline/build/spain_patentes.py) holds per province, community and for Spain the
// applications, residents and rates of every complete year; the rates are computed there and only shown here
// (DECISIONS A280, E580).
import { t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { fixed, int } from "../../format.js";

export { parseYear } from "../avisos/model.js";
export { stateIndexByCell as cellIndex } from "../../world.js";

// One ochre hue, from dark brown to light gold, lighter with the rate, so the most weight goes to the highest figures;
// no other year-by-year lens uses it (strikes are petrol blue, COVID-19 purple, the warnings orange). The lens and the
// Knowledge advisor's section share it (E580, E582).
export const RAMP = ["#3d3220", "#55442a", "#6e5833", "#886c3b", "#a38242", "#bf9948", "#dbb14e"];
export const BAR = RAMP[5];
export const SPAIN_BAR = "#e9dcc0";
export const BOTH = "invenciones";
export const MEASURES = [BOTH, "patentes", "modelos_utilidad"];
const FEMININE = { invenciones: true, patentes: true, modelos_utilidad: false }; // «unas ocho patentes», «unos cinco modelos»

/** A link's measure: one of MEASURES, else null. */
export const parseMeasure = (v) => (MEASURES.includes(v) ? v : null);

/** The hash values: null for the file's default year and for both kinds together. */
export const hashOf = (doc, year) => (year === doc.default_year ? null : String(year));
export const measureHash = (m) => (m === BOTH ? null : m);

/** The year before or after `year` (step -1 or 1), or null past either end. */
export function step(doc, year, by) {
  const k = doc.years.indexOf(year) + by;
  return k >= 0 && k < doc.years.length ? doc.years[k] : null;
}

/** The lens values of a year and measure: each hex takes its province's rate, null outside every province. A fresh
 *  array, so a switch replaces the lens's `values`. */
export function hexValues(doc, year, measure, cells, codes) {
  const k = doc.years.indexOf(year);
  const rates = codes.map((c) => doc.provinces[c].rate[measure][k]);
  return Array.from(cells, (j) => (j < 0 ? null : rates[j]));
}

/** {patentes, modelos_utilidad, invenciones, residents, rate} of a province (or "ES", Spain) in a year; `rate` is the
 *  measure's. */
export function figure(doc, year, code, measure = BOTH) {
  const k = doc.years.indexOf(year), r = code === "ES" ? doc.spain : doc.provinces[code];
  const patentes = r.patentes[k], modelos = r.modelos_utilidad[k];
  return { patentes, modelos_utilidad: modelos, invenciones: patentes + modelos, residents: r.residents[k],
           rate: r.rate[measure][k] };
}

/** The two counts as words, each with its own plural: ["1 solicitud de patente", "20 solicitudes de modelo de
 *  utilidad"]. The tooltip and the exact figures share them. */
export const countLines = (patentes, modelos) => [
  t("patentes.count.patentes", { n: patentes, count: int(patentes) }),
  t("patentes.count.modelos", { n: modelos, count: int(modelos) })];

/** An exact-figures row: both counts, the residents and the measure's rate with the measure's own unit, so the rate
 *  never reads as that of the two counts before it. */
export const exactRow = (f, measure) => [...countLines(f.patentes, f.modelos_utilidad),
  t("patentes.count.residents", { count: int(f.residents) }),
  t("patentes.exact.rate", { rate: fixed(f.rate, 2), unit: t(`patentes.unit.${measure}`) })].join(" · ");

/** The province codes in list order: by the measure's rate, highest first (ties by name), or by name. */
export function order(doc, year, measure, by, names, locale) {
  const k = doc.years.indexOf(year);
  const name = (c) => names.get(c) ?? c;
  const byName = (a, b) => name(a).localeCompare(name(b), locale);
  const rate = (c) => doc.provinces[c].rate[measure][k];
  return Object.keys(doc.provinces).sort(by === "name" ? byName : (a, b) => rate(b) - rate(a) || byName(a, b));
}

/** Spain's sentence for a year and measure, one rounded figure (approx.js, DECISIONS A128/A129): «En 2025 se pidieron
 *  unas ocho invenciones por cada 100.000 habitantes en España.» No province is named (E580). */
export function prose(doc, year, measure, lang) {
  const fig = approx(figure(doc, year, "ES", measure).rate, lang, { feminine: FEMININE[measure] });
  return t(`patentes.prose.${measure}`, { year, fig });
}

/** The year under way, Spain only: {year, to, provisional, rows: [{year, value, partial}]} with the measure's
 *  applications so far and those of the same months of the year before (when the file has them); null without a
 *  partial year. Counts only: a partial year has no rate (E580). */
export function samePeriod(doc, measure) {
  const [year] = Object.keys(doc.partial || {});
  if (year == null) return null;
  const p = doc.partial[year];
  const count = (o) => (measure === BOTH ? o.patentes + o.modelos_utilidad : o[measure]);
  const rows = [{ year: +year, value: count(p), partial: true },
    ...(p.previous ? [{ year: p.previous.year, value: count(p.previous), partial: false }] : [])];
  return { year: +year, to: p.to, provisional: p.provisional, rows };
}

/** The months of the year under way by name, in `locale`: {from, to}. */
export function partialMonths(year, to, locale) {
  const name = (m) => new Intl.DateTimeFormat(locale, { month: "long", timeZone: "UTC" })
    .format(new Date(Date.UTC(year, m - 1, 1)));
  return { from: name(1), to: name(to) };
}

/** The Knowledge advisor's bars (E582): each community's rate over the trait's years pooled (both kinds, residents),
 *  as patentes.json `trait` gives it (spain_patentes.trait computes it; nothing is recomputed here), in reading order
 *  (no ranking), Spain first; `trait` marks the communities that carry the Unciv trait. {years, science, spain,
 *  rows: [{code, name, rate, trait}]} */
export function communityRates(doc) {
  const { years, science, spain_rate: spain, communities } = doc.trait;
  const above = new Set(doc.trait.above);
  return {
    years, science, spain,
    // by code, the communities' reading order (an object's integer-like keys, "10" to "19", would come first)
    rows: Object.keys(communities).sort().map((code) => ({
      code, name: doc.communities[code]?.name ?? code, rate: communities[code].rate, trait: above.has(code) })),
  };
}
