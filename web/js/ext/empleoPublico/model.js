// The public employees lens's rules, without the DOM (ext/empleoPublico/index.js draws them; tests/test_empleo_publico_js.py
// runs them in node): which view a link names, the hex values of a view, the province list by name, the stacked bars
// by group and Spain's sentences. empleo_publico.json (pipeline/build/spain_empleo_publico.py) holds per province and
// for Spain the residents, the people by group, function and staff type and the rates, total and by group; the rates
// are computed there and only shown here, the bars drawn from them (DECISIONS A265).
import { t } from "../../i18n.js";
import { approx, deMillions } from "../../approx.js";

export { cellIndex } from "../covid/series.js";

// One slate blue (OKLCH hue about 265), no alarm colour and no good-or-bad reading: lightness rises evenly from dark to
// light, the most weight on the highest rates. No other lens of the map uses this hue. DECISIONS E564.
export const RAMP = ["#262f48", "#303b59", "#3b486b", "#48577e", "#576892", "#6a7ca7", "#8193bd"];
// The stacked bar's segments: the three groups with a view, and the universities hatched (the bulletin puts each one
// whole in one province).
export const GROUP_COLORS = { estado: "#8193bd", comunidad: "#c9b37e", local: "#86aeb0", universidades: "#9a948a" };
export const hatch = (color) => `repeating-linear-gradient(135deg,${color} 0 3px,transparent 3px 6px)`;
export const DEFAULT_VIEW = "todas";
export const GROUPS = ["estado", "comunidad", "local", "universidades"];

/** A view a link names, if the file has it, else null. */
export const parseView = (v, doc) => (doc.views.includes(v) ? v : null);

/** The hash value of a view: null for the default. */
export const hashOf = (view) => (view === DEFAULT_VIEW ? null : view);

/** A province's (or Spain's, code "ES") rate in a view; null where the view has no figure (Ceuta and Melilla have no
 *  local tier). */
export function rateOf(doc, code, view) {
  const b = code === "ES" ? doc.spain : doc.provinces[code];
  return view === DEFAULT_VIEW ? b.rate : b.rates[view];
}

/** The lens values of a view: each hex takes its province's rate, null outside every province. A fresh array, so a
 *  view switch replaces the lens's `values`. */
export function hexValues(doc, view, cells, codes) {
  const rates = codes.map((c) => rateOf(doc, c, view));
  return Array.from(cells, (j) => (j < 0 ? null : rates[j]));
}

/** The province codes by name only (`names` code → name), never by figure (E565). */
export function byName(doc, names, locale) {
  const name = (c) => names.get(c) ?? c;
  return Object.keys(doc.provinces).sort((a, b) => name(a).localeCompare(name(b), locale));
}

/** A block's stacked bar: [{group, value, width}] with each group's rate from the file (people per 1,000 residents; a
 *  missing tier is 0 wide) and its share of `top` (the axis's end, in per 1,000) as a percentage. */
export function segments(block, top) {
  return GROUPS.map((g) => {
    const value = block.rates[g] ?? 0;
    return { group: g, value, width: top > 0 ? 100 * value / top : 0 };
  });
}

/** The axis of the province bars: the highest total rate. */
export const barTop = (doc) => Math.max(...Object.values(doc.provinces).map((p) => p.rate)) || 1;

/** The edition's month as the locale writes it: «enero de 2026», "January 2026". */
export const editionMonth = (doc, locale) => new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" })
  .format(new Date(`${doc.edition}-01T00:00:00Z`));

/** The largest group of Spain's staff. */
export const largest = (doc) => GROUPS.reduce((a, b) => (doc.spain.groups[b] > doc.spain.groups[a] ? b : a));

/** Whether health and school teaching hold most of the communities' staff. */
export const healthEducationMost = (doc) => {
  const f = doc.spain.functions;
  return f.sanidad + f.docencia > doc.spain.groups.comunidad / 2;
};

const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/** Spain's three sentences, one rounded figure each (approx.js, DECISIONS A128/A129): the people, the rate and the
 *  largest group's share (pipeline's game_copy.share_words, in the file). No sentence names a province. */
export function prose(doc, lang, locale) {
  const [year, month] = doc.edition.split("-").map(Number);
  const monthName = new Intl.DateTimeFormat(locale, { month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(year, month - 1, 1)));
  const people = deMillions(t("empleo.prose.total", { year, month: monthName,
    fig: approx(doc.spain.total, lang, { feminine: true }) }));
  const rate = t("empleo.prose.rate", { fig: approx(doc.spain.rate, lang, { feminine: true }) });
  const g = largest(doc);
  const most = g === "comunidad" && healthEducationMost(doc) ? t("empleo.prose.most") : "";
  const share = t(`empleo.prose.share.${g}`, { share: capital(doc.share_words[g]), most });
  return [people, rate, share];
}

/** A picked province's sentence: «En Soria trabajan para las administraciones más de noventa personas por cada mil
 *  habitantes.» */
export function provinceProse(doc, code, name, lang) {
  return t("empleo.prose.province", { name, fig: approx(doc.provinces[code].rate, lang, { feminine: true }) });
}

/** The rows of a block's exact figures: each group with its people and its functions with theirs. */
export function groupRows(doc, block) {
  return GROUPS.map((g) => ({ group: g, n: block.groups[g],
    functions: doc.functions[g].length > 1 ? doc.functions[g].map((f) => ({ key: f, n: block.functions[f] })) : [] }));
}
